"""academic.0009 -> 0010 (MT-05): the MIS code moves from the reusable Subject to the class record, on disposable MySQL.

The pre-MT-05 shape is rebuilt at the 0009 schema with raw SQL: a class without its own code displayed its Subject's
code (``COALESCE(offering, subject)``). The upgrade must make every displayed code the class's own, byte for byte
(explicit codes untouched, inherited codes copied, missing codes left NULL, finalized enrollment and clearance records
still showing the same code), refuse conflicting evidence before any change, and alter no schema.
"""

import importlib

from django.core.cache import cache
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, override_settings

from apps.clearance.models import ClearanceRequirement
from apps.clearance.test_support import use_legacy_requirements

from .models import ParticipationSubject, Subject, SubjectOffering
from .test_academic_configuration import CONFIG
from .test_academic_migration_0005 import LATEST, applied, foreign_keys, migrate, migrate_latest, rows, sql
from .test_student_onboarding import (
    ONBOARD, OnboardingWorld, build_catalogue, class_code, finalize, open_semester, record_counts, regular_steps,
)
from .test_wf1101_http import signed_in

BASELINE = [("academic", "0009_subject_units")]
MIGRATION = importlib.import_module("apps.academic.migrations.0010_class_owned_mis_code")
HISTORY = "/api/v1/academic/onboarding/my-enrollments/"


def displayed():
    """What the pre-MT-05 code displayed for every class: its own code, otherwise its Subject's (byte-exact)."""
    return dict(rows("SELECT o.offering_id, BINARY COALESCE(o.mis_code, s.mis_code) FROM academic_subject_offerings o "
                     "JOIN academic_subjects s ON s.subject_id = o.subject_id"))


def own_codes():
    return dict(rows("SELECT offering_id, BINARY mis_code FROM academic_subject_offerings"))


def table_ddl(table):
    return rows(f"SHOW CREATE TABLE `{table}`")[0][1]


@override_settings(**(CONFIG | ONBOARD))
class AcademicMigration0010Tests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(migrate_latest)
        self.world = OnboardingWorld()
        self.cat = build_catalogue(self.world)
        prepared = open_semester(self.world, self.cat)
        self.sem, self.off = prepared["semester_id"], prepared["offerings"]
        self.assertEqual(finalize(self.world.student, regular_steps(self.world.student, self.cat))["outcome"],
                         "completed")  # BSIT - 1A: participation, clearance requirements and fee obligation exist
        use_legacy_requirements()
        migrate(BASELINE)
        # The pre-MT-05 shape (raw SQL against the 0009 schema): BSIT - 1A's classes, already referenced by the
        # finalized enrollment and its clearance, have no code of their own and display their Subjects' codes.
        subject = self.cat["subjects"]
        sql("UPDATE academic_subjects SET mis_code = %s WHERE subject_id = %s", ["0Ab-101", subject["IT 101"]])
        sql("UPDATE academic_subjects SET mis_code = %s WHERE subject_id = %s", ["010001", subject["MATH 101"]])
        for key in (("1-A", "IT 101"), ("1-A", "MATH 101"), ("2-A", "IT 201")):
            sql("UPDATE academic_subject_offerings SET mis_code = NULL WHERE offering_id = %s", [self.off[key]])

    def old_models(self):
        loader = MigrationExecutor(connection).loader
        old_apps = loader.project_state(list(loader.applied_migrations)).apps
        return [model for label in ("academic", "accounts", "access_control", "clearance", "finance")
                for model in old_apps.get_app_config(label).get_models() if model._meta.managed]

    def test_upgrade_makes_every_displayed_code_the_class_own_and_changes_nothing_else(self):
        models = self.old_models()

        def snapshot(model):
            kept = [f.attname for f in model._meta.concrete_fields
                    if not (model._meta.db_table == "academic_subject_offerings" and f.column == "mis_code")]
            return list(model._base_manager.order_by("pk").values(*kept))

        before = [(model, snapshot(model)) for model in models]
        shown, explicit = displayed(), {k: v for k, v in own_codes().items() if v is not None}
        before_migrations, before_keys, before_counts = applied(), foreign_keys(), record_counts()
        ddl = {t: table_ddl(t) for t in ("academic_subject_offerings", "academic_subjects")}
        subject_codes = rows("SELECT subject_id, BINARY mis_code FROM academic_subjects ORDER BY subject_id")
        self.assertEqual((shown[self.off[("1-A", "IT 101")]], shown[self.off[("1-B", "IT 101")]]),
                         (b"0Ab-101", class_code(2026, 1, "1-B", "IT 101").encode()))  # explicit wins over Subject

        migrate(LATEST)

        self.assertEqual(applied(), before_migrations | set(LATEST))  # exactly one ledger entry
        self.assertLessEqual(before_keys, foreign_keys())
        self.assertEqual({t: table_ddl(t) for t in ddl}, ddl)  # no schema change: data migration only
        self.assertEqual(record_counts(), before_counts)
        for model, data in before:  # every other column of every table unchanged
            with self.subTest(table=model._meta.db_table):
                self.assertTrue(snapshot(model) == data, "pre-existing rows changed")
        after = own_codes()
        self.assertEqual(after, shown)  # every class now owns exactly the code it displayed (bytes: case, zeros)
        self.assertEqual({k: after[k] for k in explicit}, explicit)  # explicit codes untouched
        self.assertEqual((after[self.off[("1-A", "IT 101")]], after[self.off[("1-A", "MATH 101")]]),
                         (b"0Ab-101", b"010001"))  # inherited, now explicit
        self.assertIsNone(after[self.off[("2-A", "IT 201")]])  # missing: never fabricated
        self.assertEqual(rows("SELECT subject_id, BINARY mis_code FROM academic_subjects ORDER BY subject_id"),
                         subject_codes)  # the retired legacy column is kept as it was
        # Historical records: the finalized enrollment and its clearance requirements show the same codes.
        referenced = set(ParticipationSubject.objects.values_list("offering_id", flat=True))
        self.assertEqual(referenced, {self.off[("1-A", "IT 101")], self.off[("1-A", "MATH 101")]})
        self.assertTrue(set(ClearanceRequirement.objects.exclude(offering__isnull=True)
                            .values_list("offering_id", flat=True)) <= referenced)
        migrate_latest()  # Exercise the current HTTP read path against its supported schema.
        history = signed_in(self.world.student).get(HISTORY)
        self.assertEqual(history.status_code, 200, history.content)
        enrollment = history.json()["school_years"][0]["semesters"][0]["enrollment"]
        self.assertEqual([(s["code"], s["mis_code"]) for s in enrollment["subjects"]],
                         [("IT 101", "0Ab-101"), ("MATH 101", "010001")])
        self.assertEqual(Subject.objects.get(pk=self.cat["subjects"]["IT 101"]).mis_code, "0Ab-101")  # legacy, unread

    def test_conflicting_codes_refuse_before_any_change_until_an_owner_decision(self):
        subject = self.cat["subjects"]
        # Shared: two classes of one semester would inherit "GT61". Taken: "gt70" equals another class's code
        # under the column collation.
        sql("UPDATE academic_subjects SET mis_code = 'GT61' WHERE subject_id = %s", [subject["IT 101"]])
        sql("UPDATE academic_subject_offerings SET mis_code = NULL WHERE offering_id = %s", [self.off[("1-B", "IT 101")]])
        sql("UPDATE academic_subject_offerings SET mis_code = 'GT70' WHERE offering_id = %s",
            [self.off[("CS1-A", "CS 101")]])
        sql("UPDATE academic_subjects SET mis_code = 'gt70' WHERE subject_id = %s", [subject["MATH 101"]])
        before, subjects = own_codes(), rows("SELECT subject_id, BINARY mis_code FROM academic_subjects")
        with self.assertRaises(MIGRATION.MisCodeReconciliationRefused) as caught:
            migrate(LATEST)
        message = str(caught.exception)
        for offering_id in (self.off[("1-A", "IT 101")], self.off[("1-B", "IT 101")], self.off[("1-A", "MATH 101")],
                            self.off[("CS1-A", "CS 101")]):
            self.assertIn(str(offering_id), message)
        self.assertIn("Nothing was changed", message)
        self.assertNotIn(LATEST[0], applied())
        self.assertEqual(own_codes(), before)  # no code copied, overwritten or invented
        self.assertEqual(rows("SELECT subject_id, BINARY mis_code FROM academic_subjects"), subjects)
        # The owner decides the codes of the conflicting classes; the migration then completes.
        sql("UPDATE academic_subject_offerings SET mis_code = 'GT81' WHERE offering_id = %s", [self.off[("1-B", "IT 101")]])
        sql("UPDATE academic_subjects SET mis_code = 'GT71' WHERE subject_id = %s", [subject["MATH 101"]])
        migrate(LATEST)
        after = own_codes()
        self.assertEqual((after[self.off[("1-A", "IT 101")]], after[self.off[("1-B", "IT 101")]],
                          after[self.off[("1-A", "MATH 101")]], after[self.off[("CS1-A", "CS 101")]]),
                         (b"GT61", b"GT81", b"GT71", b"GT70"))

    def test_reverse_keeps_the_codes_and_reapplying_changes_nothing(self):
        migrate(LATEST)
        upgraded = own_codes()
        migrate(BASELINE)  # rollback rehearsal: nothing is removed; the earlier code reads the class code first
        self.assertEqual(own_codes(), upgraded)
        self.assertEqual(displayed(), upgraded)
        migrate(LATEST)  # every remaining code is explicit: nothing to copy
        self.assertEqual(own_codes(), upgraded)
        self.assertEqual(SubjectOffering.objects.filter(mis_code__isnull=True).count(), 1)  # BSIT - 2A IT 201
