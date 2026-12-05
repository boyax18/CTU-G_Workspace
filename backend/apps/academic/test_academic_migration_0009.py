"""academic.0008 -> 0009 (AC-V06): lecture and laboratory units become one Units value, on disposable MySQL."""

import importlib
from decimal import Decimal

from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, override_settings

from .models import Subject
from .test_academic_configuration import CONFIG
from .test_academic_migration_0005 import LATEST, applied, columns, foreign_keys, migrate, rows, sql
from .test_student_onboarding import (
    ONBOARD, OnboardingWorld, build_catalogue, finalize, open_semester, record, record_counts, regular_steps,
)

BASELINE = [("academic", "0008_semester_deactivated_status")]
TARGET = [("academic", "0009_subject_units")]  # LATEST (cleanup) is now academic.0010
MIGRATION = importlib.import_module("apps.academic.migrations.0009_subject_units")
# The conversion table of the AC-V06 specification, plus boundary values.
CASES = {"CC 0901": ("3.0", None), "CC 0902L": (None, "1.0"), "CC 0903": ("2.5", None), "CC 0904": (None, None),
         "CC 0905": ("0.0", None), "CC 0906L": (None, "30.0"), "CC 0907": ("0.5", None), "CC 0908L": (None, "0.0")}


def constraints(table):
    with connection.cursor() as cursor:
        cursor.execute("SELECT tc.CONSTRAINT_NAME, cc.CHECK_CLAUSE FROM information_schema.TABLE_CONSTRAINTS tc "
                       "JOIN information_schema.CHECK_CONSTRAINTS cc ON cc.CONSTRAINT_SCHEMA = tc.CONSTRAINT_SCHEMA "
                       "AND cc.CONSTRAINT_NAME = tc.CONSTRAINT_NAME WHERE tc.TABLE_SCHEMA = DATABASE() "
                       "AND tc.TABLE_NAME = %s AND tc.CONSTRAINT_TYPE = 'CHECK'", [table])
        return dict(cursor.fetchall())


@override_settings(**(CONFIG | ONBOARD))
class AcademicMigration0009Tests(TransactionTestCase):
    def setUp(self):
        self.addCleanup(migrate, LATEST)
        self.world = OnboardingWorld()
        self.catalogue = build_catalogue(self.world)
        semester_id = open_semester(self.world, self.catalogue)["semester_id"]
        record(self.world, self.world.student, semester_id, self.catalogue, ["MATH 101", "IT 101"])
        self.assertEqual(finalize(self.world.student, regular_steps(self.world.student, self.catalogue))["outcome"],
                         "completed")  # participation, clearance and fee obligation exist before the upgrade
        migrate(BASELINE)
        self.assertEqual({"lecture_units", "lab_units"} & columns("academic_subjects"), {"lecture_units", "lab_units"})
        self.assertNotIn("units", columns("academic_subjects"))
        a = self.world.admin.pk
        for code, (lecture, lab) in CASES.items():  # raw SQL against the 0008 schema
            sql("INSERT INTO academic_subjects (code, title, mis_code, lecture_units, lab_units, status, version, created_by) "
                "VALUES (%s, %s, %s, %s, %s, 'Active', 3, %s)", [code, f"{code} title", f"0{code[-3:]}", lecture, lab, a])

    def old_models(self):
        loader = MigrationExecutor(connection).loader
        targets = [node for node in loader.graph.leaf_nodes() if node[0] != "academic"] + BASELINE
        old_apps = loader.project_state(targets).apps
        return old_apps, [model for label in ("academic", "accounts", "access_control", "clearance", "finance")
                          for model in old_apps.get_app_config(label).get_models() if model._meta.managed]

    def test_upgrade_converts_every_value_exactly_and_preserves_every_record(self):
        _apps, models = self.old_models()
        before_migrations, before_keys, before_counts = applied(), foreign_keys(), record_counts()

        def snapshot(model):
            kept = [f.attname for f in model._meta.concrete_fields if f.column not in ("lecture_units", "lab_units")]
            return list(model._base_manager.order_by("pk").values(*kept))

        before = [(model, snapshot(model)) for model in models]
        subjects_before = rows("SELECT subject_id, code, lecture_units, lab_units FROM academic_subjects ORDER BY subject_id")
        migrate(TARGET)

        self.assertEqual(applied(), before_migrations | set(TARGET))
        self.assertLessEqual(before_keys, foreign_keys())
        for model, data in before:  # Subject IDs, versions and timestamps included; only the unit columns changed
            with self.subTest(table=model._meta.db_table):
                self.assertTrue(snapshot(model) == data, "pre-existing rows changed")
        self.assertEqual(record_counts(), before_counts)
        converted = dict(rows("SELECT subject_id, units FROM academic_subjects"))
        for subject_id, code, lecture, lab in subjects_before:
            with self.subTest(code=code):
                expected = lecture if lecture is not None else lab
                self.assertEqual(converted[subject_id], expected)  # exact Decimal, NULL stays NULL
                if expected is not None:
                    self.assertEqual(str(converted[subject_id]), str(expected))  # no rounding or truncation
        by_code = {s.code: s.units for s in Subject.objects.filter(code__in=CASES)}
        self.assertEqual(by_code, {code: None if (lecture or lab) is None else Decimal(lecture or lab)
                                   for code, (lecture, lab) in CASES.items()})
        self.assertIsNone(by_code["CC 0904"])
        self.assertEqual(by_code["CC 0905"], Decimal("0.0"))  # 0.0 is kept, distinct from NULL
        self.assertEqual(by_code["CC 0908L"], Decimal("0.0"))
        # Obsolete columns and CHECKs are gone; the one-column range CHECK is enforced.
        self.assertFalse({"lecture_units", "lab_units"} & columns("academic_subjects"))
        checks = constraints("academic_subjects")
        self.assertNotIn("academic_subjects_units_exclusive", checks)
        self.assertIn("`units`", checks["academic_subjects_units_range"])
        self.assertNotIn("lecture_units", checks["academic_subjects_units_range"])
        with self.assertRaises(IntegrityError), transaction.atomic():
            sql("UPDATE academic_subjects SET units = 30.1 WHERE code = 'CC 0901'")
        with self.assertRaises(IntegrityError), transaction.atomic():
            sql("UPDATE academic_subjects SET units = -0.1 WHERE code = 'CC 0901'")

    def test_a_subject_with_both_units_refuses_before_any_schema_change(self):
        old_apps, _models = self.old_models()
        exclusive = next(c for c in old_apps.get_model("academic", "Subject")._meta.constraints
                         if c.name == "academic_subjects_units_exclusive")
        # Simulate legacy corruption that the 0005 CHECK should have prevented.
        sql("ALTER TABLE academic_subjects DROP CHECK academic_subjects_units_exclusive")
        sql("UPDATE academic_subjects SET lab_units = 1.0 WHERE code = 'CC 0901'")
        conflict = rows("SELECT subject_id FROM academic_subjects WHERE code = 'CC 0901'")[0][0]
        before = rows("SELECT subject_id, lecture_units, lab_units FROM academic_subjects ORDER BY subject_id")
        with self.assertRaises(MIGRATION.UnitsConversionRefused) as caught:
            migrate(TARGET)
        self.assertIn(str(conflict), str(caught.exception))
        self.assertNotIn(TARGET[0], applied())
        self.assertNotIn("units", columns("academic_subjects"))  # nothing was converted or dropped
        self.assertEqual(rows("SELECT subject_id, lecture_units, lab_units FROM academic_subjects ORDER BY subject_id"),
                         before)  # neither value discarded or guessed
        # After the owner's decision the data is corrected, the CHECK restored, and the migration proceeds.
        sql("UPDATE academic_subjects SET lab_units = NULL WHERE subject_id = %s", [conflict])
        with connection.schema_editor() as editor:
            editor.add_constraint(old_apps.get_model("academic", "Subject"), exclusive)
        migrate(TARGET)
        self.assertEqual(Subject.objects.get(pk=conflict).units, Decimal("3.0"))

    def test_reverse_keeps_every_value_in_lecture_units(self):
        migrate(TARGET)
        migrate(BASELINE)  # rollback rehearsal: the classification cannot be recovered, the values are
        restored = {code: (lecture, lab) for code, lecture, lab in
                    rows("SELECT code, lecture_units, lab_units FROM academic_subjects WHERE code LIKE 'CC 09%%'")}
        self.assertEqual(restored, {code: (None if (lecture or lab) is None else Decimal(lecture or lab), None)
                                    for code, (lecture, lab) in CASES.items()})
