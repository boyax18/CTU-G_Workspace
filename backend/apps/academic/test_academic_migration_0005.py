"""academic.0005 / academic.0006 migration tests on disposable MySQL (upgrade, legacy data, refusal).

Run: python manage.py test apps.academic.test_academic_migration_0005 --settings=config.test_settings --noinput

A fresh install is exercised by every isolated run (the runner migrates the empty database to the
latest state). These tests roll the academic app back to the 0004 baseline, write representative historical
rows with the 0004 schema, and migrate forward again:

* legacy data is preserved (primary keys, foreign keys, classification values, original section
  names), unambiguous section names are normalized, PendingVerification returns to an editable
  Draft, existing participations are ``verified_evidence``, and no MIS code is invented;
* blocking conflicts refuse BEFORE any schema change (MySQL DDL is not transactional), leaving the
  database exactly at 0004, and the read-only preflight command reports them;
* the new constraints are enforced afterwards.
"""

from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DataError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder
from django.test import TransactionTestCase

from . import legacy
from .test_wf1101_periods import World

BASELINE = [("academic", "0004_student_semester_onboarding")]
LATEST = [("academic", "0010_class_owned_mis_code")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(targets)


def migrate_latest():
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())


def columns(table):
    with connection.cursor() as cursor:
        cursor.execute("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                       "AND TABLE_NAME = %s", [table])
        return {row[0] for row in cursor.fetchall()}


def foreign_keys():
    with connection.cursor() as cursor:
        cursor.execute("SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME "
                       "FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA = DATABASE() "
                       "AND REFERENCED_TABLE_NAME IS NOT NULL AND TABLE_NAME LIKE 'academic\\_%%'")
        return set(cursor.fetchall())


def sql(statement, params=()):
    with connection.cursor() as cursor:
        cursor.execute(statement, list(params))
        return cursor.lastrowid


def rows(statement, params=()):
    with connection.cursor() as cursor:
        cursor.execute(statement, list(params))
        return cursor.fetchall()


def applied():
    return set(MigrationRecorder(connection).applied_migrations())


class AcademicMigration0005Tests(TransactionTestCase):
    def setUp(self):
        migrate(BASELINE)
        self.assertNotIn("section_letter", columns("academic_sections"))
        w = World()
        self.admin, self.student, self.teacher = w.admin, w.account("MIG-STU", "Student"), w.account("MIG-INST", "Instructor")

    def tearDown(self):
        """Always leave the disposable database at the latest state, even after a failed assertion."""
        try:
            migrate_latest()
        except legacy.LegacyConflict:
            sql("UPDATE academic_subjects SET lab_units = NULL WHERE lecture_units IS NOT NULL")
            if legacy.preflight(connection)["blocking"]:
                # The invalid-name test only creates unreferenced sections.
                sql("DELETE FROM academic_sections")
            migrate_latest()

    # ---- representative 0004 data (raw SQL against the 0004 schema) ---------------------------

    def legacy_world(self, section_names=("1-A", "BSIT - 1B"), both_units=False):
        a = self.admin.pk
        course = sql("INSERT INTO academic_courses (code, name, status, version, created_by) VALUES "
                     "('BSIT', 'Information Technology', 'Active', 1, %s)", [a])
        subject = sql("INSERT INTO academic_subjects (code, title, classification, lecture_units, lab_units, status, version, "
                      "created_by) VALUES ('CC 101', 'Introduction to Computing', 'Major', 3.0, %s, 'Active', 1, %s)",
                      [1.0 if both_units else None, a])
        lab = sql("INSERT INTO academic_subjects (code, title, lecture_units, lab_units, status, version, created_by) "
                  "VALUES ('CC 102L', 'Programming Laboratory', NULL, 1.0, 'Active', 1, %s)", [a])
        sections = [sql("INSERT INTO academic_sections (course_id, year_level, name, status, version, created_by) "
                        "VALUES (%s, %s, %s, 'Active', 1, %s)", [course, year, name, a])
                    for name, year in ((n, 2 if n.startswith("2") else 1) for n in section_names)]
        curriculum = sql("INSERT INTO academic_curriculum_versions (course_id, label, effective_start_year, status, version, "
                         "published_at, created_by) VALUES (%s, '2018', 2018, 'Published', 2, CURRENT_TIMESTAMP, %s)", [course, a])
        entry = sql("INSERT INTO academic_curriculum_subjects (curriculum_id, subject_id, year_level, term) "
                    "VALUES (%s, %s, 1, 1)", [curriculum, subject])
        year = sql("INSERT INTO school_years (start_year, created_by) VALUES (2025, %s)", [a])
        semester = sql("INSERT INTO semesters (school_year_id, term, status, version) VALUES (%s, 1, 'Draft', 1)", [year])
        sql("INSERT INTO semesters (school_year_id, term, status, version) VALUES (%s, 2, 'Draft', 1)", [year])
        offering = sql("INSERT INTO academic_subject_offerings (semester_id, section_id, curriculum_subject_id, subject_id, "
                       "created_by) VALUES (%s, %s, %s, %s, %s)", [semester, sections[0], entry, subject, a])
        sql("INSERT INTO academic_teaching_assignments (offering_id, instructor_account_id, status, active_slot, assigned_by) "
            "VALUES (%s, %s, 'Active', 1, %s)", [offering, self.teacher.pk, a])
        evidence = sql("INSERT INTO academic_enrollment_evidence (student_account_id, semester_id, source_type, "
                       "source_reference, entry_classification, course_id, year_level, status, active_slot, verified_by, "
                       "version) VALUES (%s, %s, 'in_person', 'CTU-1', 'continuing', %s, 1, 'Verified', 1, %s, 1)",
                       [self.student.pk, semester, course, a])
        participation = sql("INSERT INTO academic_semester_participations (student_account_id, semester_id, evidence_id, "
                            "source, student_type, course_id, year_level, created_by) VALUES (%s, %s, %s, "
                            "'historical_correction', 'Regular', %s, 1, %s)", [self.student.pk, semester, evidence, course, a])
        sql("INSERT INTO academic_participation_subjects (participation_id, subject_id, offering_id, instructor_account_id) "
            "VALUES (%s, %s, %s, %s)", [participation, subject, offering, self.teacher.pk])
        pending = sql("INSERT INTO academic_semester_onboardings (student_account_id, semester_id, status, student_type, "
                      "course_id, year_level, subjects_confirmed, course_confirmed, version) VALUES (%s, %s, "
                      "'PendingVerification', 'Regular', %s, 1, 1, 1, 3)", [self.teacher.pk, semester, course])
        sql("INSERT INTO academic_semester_onboarding_subjects (onboarding_id, offering_id, subject_id) VALUES (%s, %s, %s)",
            [pending, offering, subject])
        return dict(course=course, subject=subject, lab=lab, sections=sections, curriculum=curriculum, entry=entry,
                    semester=semester, offering=offering, evidence=evidence, participation=participation, pending=pending)

    # ---- tests ----------------------------------------------------------------------------------

    def test_upgrade_with_historical_data_preserves_records_and_normalizes_safely(self):
        world = self.legacy_world(section_names=("1-A", "BSIT - 1B", "2A"))
        fks_before = foreign_keys()
        migrate(LATEST)
        self.assertLessEqual(fks_before, foreign_keys())  # every pre-existing foreign key still exists
        self.assertEqual(rows("SELECT section_id, section_letter, name, year_level FROM academic_sections ORDER BY section_id"),
                         ((world["sections"][0], "A", "1-A", 1), (world["sections"][1], "B", "BSIT - 1B", 1),
                          (world["sections"][2], "A", "2A", 2)))  # same primary keys; original names kept
        self.assertEqual(rows("SELECT classification FROM academic_subjects WHERE subject_id = %s", [world["subject"]]),
                         (("Major",),))  # retired column keeps its legacy value
        self.assertEqual(rows("SELECT offering_id, mis_code, section_id FROM academic_subject_offerings"),
                         ((world["offering"], None, world["sections"][0]),))  # no MIS code invented
        self.assertEqual(rows("SELECT verification_basis, evidence_id, section_id FROM academic_semester_participations"),
                         (("verified_evidence", world["evidence"], None),))
        self.assertEqual(rows("SELECT status, course_confirmed, subjects_confirmed, version FROM academic_semester_onboardings"),
                         (("Draft", 0, 0, 4),))  # editable again; fresh confirmation required
        self.assertEqual(rows("SELECT COUNT(*) FROM academic_semester_onboarding_subjects"), ((1,),))  # nothing deleted
        self.assertEqual(rows("SELECT year_level FROM academic_curriculum_versions"), ((None,),))  # course-wide legacy
        self.assertEqual(rows("SELECT COUNT(*) FROM clearance_semester_clearances"), ((0,),))  # nothing created
        self.assertEqual(rows("SELECT COUNT(*) FROM finance_fee_obligations"), ((0,),))
        from .models import Section, Subject
        self.assertEqual(Section.objects.select_related("course").get(pk=world["sections"][1]).display_name, "BSIT - 1B")
        # AC-V06 (academic.0009): the lecture-only and laboratory-only values became the single Units value.
        self.assertEqual(rows("SELECT subject_id, units FROM academic_subjects ORDER BY subject_id"),
                         ((world["subject"], Decimal("3.0")), (world["lab"], Decimal("1.0"))))
        with self.assertRaises(IntegrityError), transaction.atomic():  # the units range CHECK is enforced
            Subject.objects.filter(pk=world["subject"]).update(units=31)
        with self.assertRaises(DataError), transaction.atomic():  # the ENUM no longer has the waiting state
            sql("UPDATE academic_semester_onboardings SET status = 'PendingVerification'")
        with self.assertRaises(IntegrityError), transaction.atomic():
            sql("INSERT INTO academic_sections (course_id, year_level, section_letter, status, version, created_by) "
                "VALUES (%s, 1, 'A', 'Active', 1, %s)", [world["course"], self.admin.pk])
        with self.assertRaises(IntegrityError), transaction.atomic():
            sql("UPDATE academic_semester_participations SET verification_basis = 'student_confirmed'")

    def test_subject_with_both_units_refuses_before_any_schema_change(self):
        world = self.legacy_world(both_units=True)
        report = legacy.preflight(connection)
        self.assertEqual((report["subject_units_conflicts"], report["blocking"], report["pending_verification_onboardings"],
                          report["offerings_without_mis_code"]), ([world["subject"]], True, 1, 1))
        with self.assertRaises(legacy.LegacyConflict):
            migrate(LATEST)
        self.assertNotIn(("academic", "0005_configuration_revision_and_onboarding_provenance"), applied())
        self.assertNotIn("section_letter", columns("academic_sections"))  # nothing was altered
        self.assertNotIn("mis_code", columns("academic_subject_offerings"))
        self.assertEqual(rows("SELECT lecture_units, lab_units FROM academic_subjects WHERE subject_id = %s", [world["subject"]]),
                         ((3, 1),))  # neither value discarded
        out = StringIO()
        with self.assertRaises(CommandError):
            call_command("academic_legacy_preflight", stdout=out)
        self.assertIn(f'"subject_units_conflicts": [\n    {world["subject"]}', out.getvalue())
        # The authorized School Admin decides which record keeps which unit; then the migration proceeds.
        sql("UPDATE academic_subjects SET lab_units = NULL WHERE subject_id = %s", [world["subject"]])
        migrate(LATEST)
        self.assertIn("section_letter", columns("academic_sections"))

    def test_invalid_ambiguous_and_duplicate_section_names_refuse(self):
        for names, key in ((("1-E",), "section_name_invalid_letter"), (("Section One",), "section_name_ambiguous"),
                           (("2-A",), "section_name_ambiguous"), (("1-A", "1A"), "section_canonical_duplicates")):
            with self.subTest(names=names):
                sql("DELETE FROM academic_sections")
                course = rows("SELECT course_id FROM academic_courses WHERE code = 'BSIT'")
                course = course[0][0] if course else sql(
                    "INSERT INTO academic_courses (code, name, status, version, created_by) VALUES "
                    "('BSIT', 'IT', 'Active', 1, %s)", [self.admin.pk])
                for name in names:
                    sql("INSERT INTO academic_sections (course_id, year_level, name, status, version, created_by) "
                        "VALUES (%s, 1, %s, 'Active', 1, %s)", [course, name, self.admin.pk])
                report = legacy.preflight(connection)
                self.assertTrue(report[key], report)
                with self.assertRaises(legacy.LegacyConflict):
                    migrate(LATEST)
                self.assertNotIn("section_letter", columns("academic_sections"))  # never merged or renamed
        sql("DELETE FROM academic_sections")
        migrate(LATEST)

    def test_read_only_preflight_on_a_clean_baseline(self):
        out = StringIO()
        call_command("academic_legacy_preflight", stdout=out)
        self.assertIn('"blocking": false', out.getvalue())
        self.assertIn('"schema": "pre_0005"', out.getvalue())
        self.assertIn(connection.settings_dict["NAME"], out.getvalue())  # the inspected database is named
        self.assertTrue(connection.settings_dict["NAME"].startswith("test_ctug_registration_"))
