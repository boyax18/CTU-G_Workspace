"""Upgrade academic.0007 -> 0008 (AC-V04 reversible deactivation) with a populated, disposable MySQL database."""

from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, override_settings

from apps.clearance.test_support import use_legacy_requirements

from . import dependencies
from .models import Semester
from .test_academic_configuration import CONFIG
from .test_academic_migration_0005 import applied, foreign_keys, migrate, migrate_latest
from .test_student_onboarding import (
    ONBOARD, OnboardingWorld, build_catalogue, finalize, open_semester, record, record_counts, regular_steps,
)
from .test_wf1101_lifecycle import deactivate, reactivate

BASELINE = [("academic", "0007_subject_mis_code_section_adviser")]
TARGET = [("academic", "0008_semester_deactivated_status")]


def status_column():
    with connection.cursor() as cursor:
        cursor.execute("SELECT COLUMN_TYPE, COLUMN_DEFAULT FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                       "AND TABLE_NAME = 'semesters' AND COLUMN_NAME = 'status'")
        return cursor.fetchone()


def lifecycle_check():
    with connection.cursor() as cursor:
        cursor.execute("SELECT CHECK_CLAUSE FROM information_schema.CHECK_CONSTRAINTS WHERE CONSTRAINT_SCHEMA = DATABASE() "
                       "AND CONSTRAINT_NAME = 'semesters_lifecycle_consistent'")
        return cursor.fetchone()[0]


@override_settings(**(CONFIG | ONBOARD))
class AcademicMigration0008Tests(TransactionTestCase):
    def test_upgrade_preserves_populated_0007_rows_and_enables_reversible_deactivation(self):
        world = OnboardingWorld()
        catalogue = build_catalogue(world)
        semester_id = open_semester(world, catalogue)["semester_id"]
        record(world, world.student, semester_id, catalogue, ["MATH 101", "IT 101"])
        self.assertEqual(finalize(world.student, regular_steps(world.student, catalogue))["outcome"], "completed")

        self.addCleanup(migrate_latest)
        use_legacy_requirements()
        migrate(BASELINE)
        self.assertEqual(status_column(), ("enum('Draft','Active','Closed','Archived')", "Draft"))
        self.assertNotIn("Deactivated", lifecycle_check())
        before_migrations, before_keys = applied(), foreign_keys()
        loader = MigrationExecutor(connection).loader
        old_apps = loader.project_state(list(loader.applied_migrations)).apps
        models = [model for label in ("academic", "accounts", "access_control", "clearance", "finance")
                  for model in old_apps.get_app_config(label).get_models() if model._meta.managed]

        def snapshot(model):
            return list(model._base_manager.order_by("pk").values())

        before = [(model, snapshot(model)) for model in models]
        migrate(TARGET)  # compare at 0008 itself; academic.0009 later merges the subject unit columns

        self.assertEqual(applied(), before_migrations | set(TARGET))
        self.assertLessEqual(before_keys, foreign_keys())
        for model, rows in before:
            with self.subTest(table=model._meta.db_table):
                self.assertTrue(snapshot(model) == rows, "pre-existing rows changed")
        self.assertEqual(status_column(), ("enum('Draft','Active','Closed','Archived','Deactivated')", "Draft"))
        self.assertIn("Deactivated", lifecycle_check())

        # The upgraded database (now at the latest migration) supports the new transition and keeps every record.
        migrate_latest()
        counts = record_counts()
        deactivate(world.admin, semester_id, source=dependencies.DEFAULT_BUNDLE)
        self.assertEqual(Semester.objects.get(pk=semester_id).status, "Deactivated")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Semester.objects.filter(pk=semester_id).update(active_slot=1)
        reactivate(world.admin, semester_id, source=dependencies.DEFAULT_BUNDLE)
        self.assertEqual((Semester.objects.get(pk=semester_id).status, record_counts()), ("Active", counts))
