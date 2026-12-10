"""clearance.0008 (INT-02 completions, reconciliations, invalidated request attempts) migration rehearsals.

Run on disposable MySQL with synthetic accounts only:
python manage.py test apps.clearance.test_int02_migrations --settings=config.test_settings --noinput

A fresh install is exercised by every isolated run (the runner migrates the empty database to the latest state); the
first test inspects the new schema and proves MySQL itself enforces the new invariants. The second populates the
database through the real services, removes the completion row to stand for a clearance completed before 0008, rolls
0008 back and forward, and proves the backfilled completion copies the clearance and its 0007 snapshot exactly while
no pre-existing row changes. The rollback refuses BEFORE any DDL once a reversal reconciled a clearance.
"""

import importlib
from unittest.mock import patch

from django.core.cache import cache
from django.db import IntegrityError, connections, transaction
from django.test import TransactionTestCase, override_settings

from apps.academic.test_academic_migration_0005 import applied, columns, rows, sql
from apps.academic.test_academic_migration_0009 import constraints
from apps.finance.test_cash_payments import TODAY_PATCHES
from apps.finance.test_financial_operations import TODAY
from apps.signatures.test_mt04_migrations import migrate, migrate_latest, references, tables, unique_indexes

from . import student as own
from .models import ClearanceCompletion, ClearanceDocumentSnapshot, ClearanceReconciliation, RequirementKind as K
from .test_int02_reconciliation import SETTINGS, complete, reverse
from .test_phase3_clearance import Phase3World

TARGET = ("clearance", "0008_payment_reversal_reconciliation")
BEFORE = [("clearance", "0007_adviser_reassignment_document_snapshots")]
MIGRATION = importlib.import_module("apps.clearance.migrations.0008_payment_reversal_reconciliation")
NEW_TABLES = {"clearance_completions", "clearance_reconciliations"}
PRESERVED = ("clearance_semester_clearances", "clearance_requirements", "clearance_requirement_signoffs",
             "clearance_document_snapshots", "clearance_departmental_appointments", "finance_fee_payments",
             "finance_fee_obligations", "finance_fee_receipts", "signatures")
REQUEST_COLUMNS = ("request_id, clearance_id, requirement_id, attempt, origin, status, current_slot, signatory_account_id,"
                   " submitted_by_account_id, submitted_role_id, submitted_at, decided_by_account_id, decided_role_id,"
                   " decided_at, remarks")


def snapshot():
    """Every pre-existing record, on the columns that existed before clearance.0008."""
    existing = {table: rows(f"SELECT * FROM {table} ORDER BY 1") for table in PRESERVED}
    existing["clearance_requests"] = rows(f"SELECT {REQUEST_COLUMNS} FROM clearance_requests ORDER BY 1")
    return existing


@override_settings(**SETTINGS)
class ReconciliationMigrationTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        for target in TODAY_PATCHES + ("apps.finance.corrections.campus_today",):
            today = patch(target, return_value=TODAY)
            today.start()
            self.addCleanup(today.stop)
        self.addCleanup(migrate_latest)  # always leave the disposable database at the latest state

    def tearDown(self):
        connections.close_all()

    def assert_refused(self, label, changes, error=IntegrityError):
        with self.subTest(label), self.assertRaises(error), transaction.atomic():
            changes()

    def document(self, p, clearance, **kwargs):
        with p.scope(p.w.student, "Student"):
            return own.document(actor=p.w.student, clearance_id=clearance.pk, **kwargs)

    def test_fresh_install_creates_the_tables_keys_and_enforced_constraints(self):
        self.assertIn(TARGET, applied())
        self.assertLessEqual(NEW_TABLES, tables())
        self.assertEqual(columns("clearance_completions"), {
            "completion_id", "clearance_id", "sequence", "source", "final_signoff_id", "cleared_at", "signoffs",
            "captured_at", "student_name", "ctug_id", "course_year_section", "printed_names", "valid_slot",
            "invalidated_at"})
        self.assertEqual(columns("clearance_reconciliations"), {
            "reconciliation_id", "clearance_id", "payment_reversal_id", "previous_status", "treasurer_signoff_id",
            "final_signoff_id", "final_request_id", "completion_id", "subsequent_participations", "recorded_at"})
        self.assertIn("invalidated_at", columns("clearance_requests"))
        self.assertEqual(references("clearance_reconciliations"), {
            ("clearance_id", "clearance_semester_clearances", "clearance_id"),
            ("payment_reversal_id", "finance_fee_payment_reversals", "reversal_id"),
            ("treasurer_signoff_id", "clearance_requirement_signoffs", "signoff_id"),
            ("final_signoff_id", "clearance_requirement_signoffs", "signoff_id"),
            ("final_request_id", "clearance_requests", "request_id"),
            ("completion_id", "clearance_completions", "completion_id")})
        self.assertEqual(references("clearance_completions"), {
            ("clearance_id", "clearance_semester_clearances", "clearance_id"),
            ("final_signoff_id", "clearance_requirement_signoffs", "signoff_id")})
        uniques = unique_indexes("clearance_completions")
        self.assertEqual((uniques["cl_completion_sequence_unique"], uniques["cl_completion_one_valid"]),
                         (("clearance_id", "sequence"), ("clearance_id", "valid_slot")))
        self.assertEqual(unique_indexes("clearance_reconciliations")["cl_reconciliation_once"],
                         ("clearance_id", "payment_reversal_id"))
        self.assertLessEqual({"cl_completion_validity", "cl_completion_sequence_positive", "cl_completion_source_valid"},
                             set(constraints("clearance_completions")))
        self.assertLessEqual({"cl_reconciliation_shape", "cl_reconciliation_status_valid"},
                             set(constraints("clearance_reconciliations")))
        found = constraints("clearance_requests")
        self.assertIn("cl_request_state_v2", found)
        self.assertNotIn("cl_request_state_valid", found)

        # MySQL itself enforces the invariants, not only the services.
        p = Phase3World()
        w = p.w
        clearance, payment_id = complete(p, w.student, "I2-MIG-FRESH")
        completion = ClearanceCompletion.objects.get(clearance=clearance)
        final = clearance.final_signoff
        request_id = final.request_id
        self.assert_refused("Approved attempt without a slot and without invalidation", lambda: sql(
            "UPDATE clearance_requests SET current_slot = NULL WHERE request_id = %s", [request_id]))
        self.assert_refused("current Approved attempt marked invalidated", lambda: sql(
            "UPDATE clearance_requests SET invalidated_at = NOW(6) WHERE request_id = %s", [request_id]))
        self.assert_refused("valid completion marked invalidated", lambda: sql(
            "UPDATE clearance_completions SET invalidated_at = NOW(6) WHERE completion_id = %s", [completion.pk]))
        self.assert_refused("second valid completion", lambda: ClearanceCompletion.objects.create(
            clearance=clearance, sequence=2, source="completion", cleared_at=clearance.cleared_at, student_name="X",
            ctug_id="Y", course_year_section="Z"))
        self.assert_refused("sequence zero", lambda: sql(
            "UPDATE clearance_completions SET sequence = 0 WHERE completion_id = %s", [completion.pk]))
        reverse(p, payment_id)
        row = ClearanceReconciliation.objects.get()
        self.assert_refused("second reconciliation of the same reversal", lambda: ClearanceReconciliation.objects.create(
            clearance=clearance, payment_reversal_id=row.payment_reversal_id, previous_status="Cleared",
            completion=ClearanceCompletion.objects.create(
                clearance=clearance, sequence=2, source="completion", cleared_at=clearance.cleared_at or row.recorded_at,
                student_name="X", ctug_id="Y", course_year_section="Z")))
        self.assert_refused("Cleared reconciliation without its completion", lambda: sql(
            "UPDATE clearance_reconciliations SET completion_id = NULL WHERE reconciliation_id = %s", [row.pk]))
        self.assert_refused("Uncleared reconciliation without a Treasurer approval", lambda: sql(
            "UPDATE clearance_reconciliations SET previous_status = 'Uncleared', completion_id = NULL, "
            "final_signoff_id = NULL, final_request_id = NULL, treasurer_signoff_id = NULL "
            "WHERE reconciliation_id = %s", [row.pk]))

    def test_populated_upgrade_backfills_completions_and_rollback_never_discards_evidence(self):
        p = Phase3World()
        w = p.w
        clearance, payment_id = complete(p, w.student, "I2-MIG-POP")
        open_clearance = p.enroll(w.student2, section="1-B")
        recorded = ClearanceCompletion.objects.values().get(clearance=clearance)
        rendered = self.document(p, clearance)
        # A clearance completed before clearance.0008 has no completion row (disposable database only).
        sql("DELETE FROM clearance_completions")
        before = snapshot()

        migrate(BEFORE)
        self.assertNotIn(TARGET, applied())
        self.assertFalse(NEW_TABLES & tables())
        self.assertNotIn("invalidated_at", columns("clearance_requests"))
        self.assertIn("cl_request_state_valid", constraints("clearance_requests"))
        self.assertEqual(snapshot(), before)

        migrate_latest()
        self.assertIn(TARGET, applied())
        self.assertEqual(snapshot(), before)
        backfilled = ClearanceCompletion.objects.values().get()
        snapshot_row = ClearanceDocumentSnapshot.objects.get(clearance=clearance)
        ignored = ("completion_id",)
        self.assertEqual({k: v for k, v in backfilled.items() if k not in ignored},
                         {**{k: v for k, v in recorded.items() if k not in ignored},
                          "captured_at": snapshot_row.captured_at})
        self.assertEqual(backfilled["source"], snapshot_row.source)
        self.assertFalse(ClearanceCompletion.objects.filter(clearance=open_clearance).exists())
        upgraded = self.document(p, clearance)
        self.assertEqual({k: v for k, v in upgraded.items() if k != "record"},
                         {k: v for k, v in rendered.items() if k != "record"})
        self.assertEqual(upgraded["record"]["source"], rendered["record"]["source"])
        self.assertEqual(p.requirement(clearance, K.TREASURER_FEE).status, "Signed")

        # A reconciliation is evidence: the rollback refuses before any DDL.
        reverse(p, payment_id)
        with self.assertRaises(MIGRATION.ReconciliationRollbackRefused):
            migrate(BEFORE)
        self.assertIn(TARGET, applied())
        self.assertLessEqual(NEW_TABLES, tables())
        self.assertEqual(ClearanceReconciliation.objects.count(), 1)
        historical = self.document(p, clearance, completion=1)
        self.assertEqual((historical["validity"]["valid"], historical["subjects"]), (False, rendered["subjects"]))
