"""Upgrade academic.0006 with a populated, disposable MySQL database."""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, override_settings

from apps.clearance.test_support import use_legacy_requirements

from .models import Section, Subject
from .test_academic_configuration import CONFIG
from .test_academic_migration_0005 import LATEST, applied, columns, foreign_keys, migrate, migrate_latest
from .test_student_onboarding import ONBOARD, OnboardingWorld, build_catalogue, finalize, open_semester, record, regular_steps

BASELINE = [("academic", "0006_offering_mis_code_semester_unique")]
TARGET = [("academic", "0007_subject_mis_code_section_adviser")]


@override_settings(**(CONFIG | ONBOARD))
class AcademicMigration0007Tests(TransactionTestCase):
    def test_additive_upgrade_preserves_populated_0006_schema(self):
        world = OnboardingWorld()
        catalogue = build_catalogue(world)
        semester_id = open_semester(world, catalogue)["semester_id"]
        record(world, world.student, semester_id, catalogue, ["MATH 101", "IT 101"])
        self.assertEqual(finalize(world.student, regular_steps(world.student, catalogue))["outcome"], "completed")

        # Build representative history with the normal services, then capture it at the 0006 schema.
        self.addCleanup(migrate_latest)
        use_legacy_requirements()
        migrate(BASELINE)
        self.assertNotIn("mis_code", columns("academic_subjects"))
        self.assertNotIn("adviser_account_id", columns("academic_sections"))
        before_migrations, before_keys = applied(), foreign_keys()
        loader = MigrationExecutor(connection).loader
        old_apps = loader.project_state(list(loader.applied_migrations)).apps
        # Use the 0006 academic models for both reads so every pre-existing column can be compared.
        models = [model for label in ("academic", "accounts", "access_control", "clearance", "finance")
                  for model in old_apps.get_app_config(label).get_models() if model._meta.managed]

        def snapshot(model):
            return list(model._base_manager.order_by("pk").values())

        before = [(model, snapshot(model)) for model in models]
        migrate(TARGET)  # compare at 0007 itself; later migrations (for example 0009) change other columns

        self.assertEqual(applied(), before_migrations | set(TARGET))
        self.assertLessEqual(before_keys, foreign_keys())
        for model, rows in before:
            with self.subTest(table=model._meta.db_table):
                self.assertTrue(snapshot(model) == rows, "pre-existing rows changed")
        migrate(LATEST)
        self.assertEqual(Subject.objects.filter(mis_code__isnull=True).count(), len(catalogue["subjects"]))
        self.assertEqual(Section.objects.filter(adviser__isnull=True).count(), len(catalogue["sections"]))
