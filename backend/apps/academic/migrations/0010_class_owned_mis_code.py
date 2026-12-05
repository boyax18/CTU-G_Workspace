"""MT-05 (4 Dec 2026): the MIS code belongs to the class record, not to the reusable Subject.

Until now a class (``academic_subject_offerings``) without its own code displayed its Subject's code
(AC-V03/AC-V05). This migration makes every displayed code the class's own, so a Subject can be reused with
a different MIS code in every section, semester and School Year, and enrollment history keeps the code it
showed. Categories (counted before anything changes):

* explicit  - the class already has its own code: preserved exactly, never touched;
* inherited - the class has no code and its Subject has one: copied onto the class (same column type and
  collation, so the copy is byte-exact: leading zeros and letter case kept);
* missing   - neither has a code: stays NULL (never fabricated; readiness reports it to the School Admin).

Forward, in this order (nothing changes before every check passes):

1. Refuse when a copy would collide with UNIQUE(semester_id, mis_code) (academic.0006): two classes of one
   semester inheriting the same code, or an inherited code equal to another class's own code in that semester.
   The comparison uses the column collation, exactly like the constraint. The refusal names the semester,
   code and class IDs; such conflicting evidence needs an owner decision and is never overwritten.
2. Copy the inherited codes in one UPDATE, then re-check: no inherited class may remain without a code, every
   copied value must equal its Subject's code byte for byte, and every explicit code must be unchanged.
3. ``academic_subjects.mis_code`` stays as a retired, read-only legacy column (no API reads or writes it);
   removing it is a later, separately approved migration. The model change (``editable=False``) has no SQL.

Reverse: the codes stay on their classes. The earlier code reads a class's own code first, so nothing it
displays changes; no data is removed.
"""

from django.db import migrations, models


class MisCodeReconciliationRefused(Exception):
    """academic.0010 found conflicting MIS codes; the data needs an owner decision first."""


INHERITED = ("FROM academic_subject_offerings o JOIN academic_subjects s ON s.subject_id = o.subject_id "
             "WHERE o.mis_code IS NULL AND s.mis_code IS NOT NULL")


def _rows(cursor, sql, params=()):
    cursor.execute(sql, params)
    return [tuple(row) for row in cursor.fetchall()]


def class_owned_mis_codes(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        explicit = _rows(cursor, "SELECT offering_id, BINARY mis_code FROM academic_subject_offerings "
                                 "WHERE mis_code IS NOT NULL ORDER BY offering_id")
        inherited = [row[0] for row in _rows(cursor, "SELECT o.offering_id " + INHERITED + " ORDER BY o.offering_id")]
        shared = _rows(cursor, "SELECT o.semester_id, s.mis_code, GROUP_CONCAT(o.offering_id ORDER BY o.offering_id) "
                               + INHERITED + " GROUP BY o.semester_id, s.mis_code HAVING COUNT(*) > 1 "
                               "ORDER BY o.semester_id, MIN(o.offering_id)")
        taken = _rows(cursor, "SELECT o.semester_id, s.mis_code, o.offering_id, e.offering_id "
                              "FROM academic_subject_offerings o JOIN academic_subjects s ON s.subject_id = o.subject_id "
                              "JOIN academic_subject_offerings e ON e.semester_id = o.semester_id "
                              "AND e.mis_code IS NOT NULL AND e.mis_code = s.mis_code "
                              "WHERE o.mis_code IS NULL AND s.mis_code IS NOT NULL ORDER BY o.offering_id, e.offering_id")
        if shared or taken:
            raise MisCodeReconciliationRefused(
                "academic.0010 refused before any change: copying the Subject MIS codes onto their classes would "
                "give two classes of one semester the same MIS code. Shared inherited codes (semester_id, code, "
                f"offering_ids): {shared[:20]}; inherited codes already used by another class (semester_id, code, "
                f"class, other class): {taken[:20]}. Nothing was changed. Decide the correct class codes under an "
                "owner decision, then run the migration again.")
        if not inherited:
            return  # every class already owns its code (or has none to inherit): nothing to copy
        cursor.execute("UPDATE academic_subject_offerings o JOIN academic_subjects s ON s.subject_id = o.subject_id "
                       "SET o.mis_code = s.mis_code WHERE o.mis_code IS NULL AND s.mis_code IS NOT NULL")
        remaining = _rows(cursor, "SELECT COUNT(*) " + INHERITED)[0][0]
        marks = ", ".join(["%s"] * len(inherited))
        inexact = _rows(cursor, "SELECT COUNT(*) FROM academic_subject_offerings o JOIN academic_subjects s "
                                "ON s.subject_id = o.subject_id WHERE o.offering_id IN (" + marks + ") "
                                "AND NOT (BINARY o.mis_code <=> BINARY s.mis_code)", inherited)[0][0]
        kept = _rows(cursor, "SELECT offering_id, BINARY mis_code FROM academic_subject_offerings "
                             "WHERE offering_id NOT IN (" + marks + ") AND mis_code IS NOT NULL ORDER BY offering_id",
                     inherited)
        if remaining or inexact or kept != explicit:
            raise MisCodeReconciliationRefused(
                f"academic.0010 stopped: {remaining} inherited class(es) still without a code, {inexact} inexact "
                f"copies, explicit codes {'changed' if kept != explicit else 'unchanged'}. The transaction is "
                "rolled back.")


class Migration(migrations.Migration):

    dependencies = [
        ("academic", "0009_subject_units"),
    ]

    operations = [
        migrations.RunPython(class_owned_mis_codes, migrations.RunPython.noop, elidable=False),
        migrations.AlterField(
            model_name="subject",
            name="mis_code",
            field=models.CharField(blank=True, editable=False, max_length=20, null=True),
        ),
    ]
