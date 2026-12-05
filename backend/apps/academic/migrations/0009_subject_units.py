"""AC-V06 (2 Dec 2026): one unclassified ``academic_subjects.units`` value replaces lecture and laboratory units.

Forward, in this order (MySQL DDL is not transactional, so nothing changes before the integrity check):

1. Refuse, before any schema change, if any subject has BOTH ``lecture_units`` and ``lab_units``. The
   mutual-exclusion CHECK (academic.0005) should make this impossible; if it happens anyway, the conversion
   would have to guess, so the migration stops and names the subject IDs. Nothing is converted.
2. Add ``units`` DECIMAL(3,1) NULL.
3. Copy ``units = COALESCE(lecture_units, lab_units)`` inside MySQL. Both columns have the same DECIMAL(3,1)
   type, so every value is copied exactly (no rounding or truncation); NULL stays NULL and 0.0 stays 0.0.
   Every row is then re-checked and any mismatch stops the migration before a column is dropped.
4. Only then drop the obsolete CHECKs (``academic_subjects_units_exclusive`` and the two-column
   ``academic_subjects_units_range``), add the one-column ``academic_subjects_units_range`` (0.0-30.0), and
   drop ``lecture_units`` and ``lab_units``. Subject IDs, versions and timestamps are not touched.

Reverse (for rollback rehearsal only): the lecture/laboratory classification cannot be recovered, so every
``units`` value returns to ``lecture_units`` and ``lab_units`` stays NULL. Values are kept exactly.
"""

from django.db import migrations, models
from django.db.models import Q


class UnitsConversionRefused(Exception):
    """academic.0009 found subjects with both unit values; the data needs an owner decision first."""


def refuse_ambiguous_units(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT subject_id FROM academic_subjects WHERE lecture_units IS NOT NULL "
                       "AND lab_units IS NOT NULL ORDER BY subject_id")
        conflicts = [row[0] for row in cursor.fetchall()]
    if conflicts:
        raise UnitsConversionRefused(
            "academic.0009 refused before any schema change: these academic_subjects rows have BOTH lecture_units "
            f"and lab_units, so a single Units value cannot be chosen without guessing (subject_id {conflicts[:50]}). "
            "Nothing was changed. Resolve these subjects under an owner decision, then run the migration again.")


def copy_units(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("UPDATE academic_subjects SET units = COALESCE(lecture_units, lab_units)")
        cursor.execute("SELECT COUNT(*) FROM academic_subjects WHERE NOT (units <=> COALESCE(lecture_units, lab_units))")
        mismatched = cursor.fetchone()[0]
    if mismatched:
        raise UnitsConversionRefused(f"academic.0009 stopped: {mismatched} subject(s) did not convert exactly. "
                                     "The old columns were kept.")


def restore_units(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("UPDATE academic_subjects SET lecture_units = units, lab_units = NULL")


class Migration(migrations.Migration):

    dependencies = [
        ("academic", "0008_semester_deactivated_status"),
    ]

    operations = [
        migrations.RunPython(refuse_ambiguous_units, migrations.RunPython.noop, elidable=False),
        migrations.AddField(
            model_name="subject",
            name="units",
            field=models.DecimalField(blank=True, decimal_places=1, max_digits=3, null=True),
        ),
        migrations.RunPython(copy_units, restore_units, elidable=False),
        migrations.RemoveConstraint(model_name="subject", name="academic_subjects_units_exclusive"),
        migrations.RemoveConstraint(model_name="subject", name="academic_subjects_units_range"),
        migrations.AddConstraint(
            model_name="subject",
            constraint=models.CheckConstraint(condition=Q(units__isnull=True) | Q(units__gte=0, units__lte=30),
                                              name="academic_subjects_units_range"),
        ),
        migrations.RemoveField(model_name="subject", name="lecture_units"),
        migrations.RemoveField(model_name="subject", name="lab_units"),
    ]
