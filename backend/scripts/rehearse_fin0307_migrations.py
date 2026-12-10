"""Rehearse the WF-07 Phase 2 finance migrations as one deployment: finance.0002 -> 0007 on a populated database.

The committed baseline is finance.0002. This rehearsal populates a disposable database through the real onboarding
service (synthetic accounts, the FinanceWorld fixture), returns it to the 0002 shape with obligations in place, then
applies 0003 to 0007 in one step, checks that every existing row is preserved and that the Phase 2 services work on
the upgraded schema, and finally checks that the rollback is refused, without any change, once Phase 2 records exist.
It never uses the owner's database: the isolated test runner creates and drops its own schema.

Run from backend/:  python scripts/rehearse_fin0307_migrations.py
"""

import os
from pathlib import Path
import sys
import uuid
from decimal import Decimal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.test_settings"

import django

django.setup()

from django.core.cache import cache
from django.db.migrations.recorder import MigrationRecorder
from django.db import connection
from django.test import TransactionTestCase, override_settings

from apps.academic.test_academic_migration_0005 import migrate, migrate_latest, rows
from apps.finance import ledger, operations, student_fees
from apps.finance.models import FeeObligation, FeePaymentReversal
from apps.finance.test_cash_payments import pay
from apps.finance.test_corrections import correct, reverse, start_patches
from apps.finance.test_student_fees import STUDENT_FEES, student_fees_world
from config.test_runner import IsolatedMySQLRunner

BASELINE = [("finance", "0002_fee_obligation")]
PHASE2 = ["0003_collection_settings_settlement", "0004_cash_payments_receipts", "0005_expenses_evidence",
          "0006_other_revenue", "0007_corrections_reversals"]
TABLES = {"finance_collection_settings", "finance_fee_payments", "finance_fee_receipts", "finance_evidence_files",
          "finance_expenses", "finance_other_revenue", "finance_fee_payment_reversals", "finance_expense_reversals",
          "finance_revenue_reversals"}
OBLIGATIONS = ("SELECT obligation_id, participation_id, student_account_id, semester_id, fee_revision_id, amount, "
               "currency, created_at FROM finance_fee_obligations ORDER BY obligation_id")


def tables():
    return {row[0] for row in rows("SHOW TABLES")}


def finance_applied():
    return {name for app, name in MigrationRecorder(connection).applied_migrations() if app == "finance"}


@override_settings(**STUDENT_FEES)
class FinancePhase2MigrationRehearsal(TransactionTestCase):
    def setUp(self):
        cache.clear()
        start_patches(self)
        self.addCleanup(migrate_latest)

    def test_0002_to_0007_upgrade_preserves_rows_serves_phase2_and_guards_rollback(self):
        f = student_fees_world()
        zero, positive, third = f.enroll_all()
        migrate(BASELINE)
        self.assertFalse(TABLES & tables(), "the 0002 shape has no Phase 2 table")
        self.assertFalse(set(PHASE2) & finance_applied())
        # A pre-Phase 2 obligation with an approved PHP 0.00 snapshot (the 0002 shape allowed only Unpaid).
        with connection.cursor() as cursor:
            cursor.execute("UPDATE finance_fee_obligations SET amount = 0 WHERE obligation_id = %s", [zero.pk])
        before = rows(OBLIGATIONS)
        self.assertEqual(len(before), 3)

        migrate_latest()  # 0003 to 0007 in one deployment step
        self.assertTrue(set(PHASE2) <= finance_applied())
        self.assertTrue(TABLES <= tables())
        self.assertEqual(rows(OBLIGATIONS), before, "every 0002 column of every obligation is preserved")
        self.assertEqual(FeeObligation.objects.get(pk=zero.pk).status, "Paid")  # settled without a payment
        self.assertEqual([FeeObligation.objects.get(pk=o.pk).status for o in (positive, third)], ["Unpaid", "Unpaid"])

        # The Phase 2 services on the upgraded schema: collection setting, payment, reversal and correction, ledgers.
        with f.scope(f.treasurer):
            operations.update_collection_settings(actor=f.treasurer, semester_id=f.semester_id,
                                                  collection_start_date="2026-08-20", expected_version=None)
        first = pay(f, f.treasurer, positive, "300.00", "OR-REH/0001")
        reversal = reverse(f, f.treasurer2, first["payment"]["payment_id"])["payment"]["reversal"]
        correct(f, f.treasurer, FeeObligation.objects.get(pk=positive.pk), "200.00", "OR-REH/0002",
                reversal["reversal_id"])
        with f.scope(f.treasurer):
            ledger.record_expense(actor=f.treasurer, semester_id=f.semester_id, category="supplies", description="Paper",
                                  amount="50.00", expense_date="2026-08-31", idempotency_key=str(uuid.uuid4()),
                                  evidence=None)
            ledger.record_revenue(actor=f.treasurer, semester_id=f.semester_id, source="Donation", description="Gift",
                                  amount="75.00", revenue_date="2026-08-31", idempotency_key=str(uuid.uuid4()))
        owner = positive.student
        with f.scope(owner, "Student"):
            own = student_fees.my_fees(actor=owner)["results"][0]
        self.assertEqual((own["paid"], own["status"], [p["validity"] for p in own["payments"]]),
                         (str(FeeObligation.objects.get(pk=positive.pk).paid_amount), "Partial", ["reversed", "valid"]))
        self.assertEqual(FeeObligation.objects.get(pk=positive.pk).paid_amount, Decimal("200.00"))

        # Once Phase 2 records exist the rollback is refused before any change.
        snapshot = [rows(statement) for statement in (
            OBLIGATIONS, "SELECT payment_id, reference, amount FROM finance_fee_payments ORDER BY payment_id",
            "SELECT receipt_id, content_sha256 FROM finance_fee_receipts ORDER BY receipt_id",
            "SELECT reversal_id, reference FROM finance_fee_payment_reversals ORDER BY reversal_id")]
        with self.assertRaisesMessage(RuntimeError, "rollback refused"):
            migrate(BASELINE)
        self.assertTrue(TABLES <= tables())
        self.assertTrue(set(PHASE2) <= finance_applied())
        self.assertEqual([rows(statement) for statement in (
            OBLIGATIONS, "SELECT payment_id, reference, amount FROM finance_fee_payments ORDER BY payment_id",
            "SELECT receipt_id, content_sha256 FROM finance_fee_receipts ORDER BY receipt_id",
            "SELECT reversal_id, reference FROM finance_fee_payment_reversals ORDER BY reversal_id")], snapshot)
        self.assertEqual(FeePaymentReversal.objects.count(), 1)
        print("Rehearsal verified: finance.0002 -> 0007 in one step preserved 3 obligations (one PHP 0.00 settled), "
              "served every Phase 2 operation, and refused the rollback without change.", flush=True)


if __name__ == "__main__":
    failures = IsolatedMySQLRunner(interactive=False, verbosity=2).run_tests(
        ["__main__.FinancePhase2MigrationRehearsal"])
    sys.exit(bool(failures))
