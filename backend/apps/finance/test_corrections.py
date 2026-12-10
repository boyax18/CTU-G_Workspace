"""WF-07 FIN-06 corrections (reversals) and transaction history on disposable MySQL.

Synthetic accounts only (the FinanceWorld fixture), with the REAL canonical v2.7 definitions and default bindings of
the reused codes added (no catalogue change). Synthetic evidence files are generated in memory.

Run: python manage.py test apps.finance.test_corrections --settings=config.test_settings --noinput
"""

import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.core.cache import cache
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase, override_settings

from apps.academic.test_academic_migration_0005 import migrate, migrate_latest, rows
from apps.academic.test_wf1101_http import post
from apps.academic.test_wf1101_periods import close
from apps.access_control import activation_readiness
from apps.access_control.models import AccountPermission, RolePermission
from apps.clearance.test_departmental_appointments import client_for

from . import access, corrections, ledger, operations, payments, settlement
from .access import FinanceConflict, FinanceDenied, FinanceInvalid, FinanceNotFound, FinanceUnavailable
from .models import (
    FeeObligation, FeePayment, FeePaymentReversal, FeeReceipt, FinanceAuditLog, FinanceExpense, FinanceExpenseReversal,
    FinanceRevenueReversal,
)
from .test_cash_payments import balance, pay
from .test_expenses import TODAY_PATCHES, data_url, make_pdf, provision_codes
from .test_financial_operations import ROOT, TODAY
from .test_revenue import REVENUE, revenue_world

CORRECTIONS = REVENUE | {"WORKSPACE_FINANCE_CORRECTIONS_ENABLED": True}
PATCHES = TODAY_PATCHES + ("apps.finance.corrections.campus_today",)
REASON = "Amount entered incorrectly; the student paid less."


def corrections_world(fee="300.00"):
    return provision_codes(revenue_world(fee), (access.MONITOR_TRANSACTIONS_CODE,))


def reverse(f, account, payment_id, reason=REASON, *, key=None, role="Treasurer"):
    with f.scope(account, role):
        return corrections.reverse_payment(actor=account, payment_id=payment_id, reason=reason,
                                           idempotency_key=key or str(uuid.uuid4()))


def correct(f, account, obligation, amount, number, reversal_id, *, key=None):
    """The corrected payment: an ordinary FIN-03 payment with a new, manually entered receipt number."""
    with f.scope(account):
        return payments.record_cash_payment(
            actor=account, obligation_id=obligation.pk, amount=amount, receipt_number=number,
            expected_balance=balance(obligation), idempotency_key=key or str(uuid.uuid4()), sign_receipt=False,
            corrects_reversal_id=reversal_id)


def start_patches(test):
    for target in PATCHES:
        today = patch(target, return_value=TODAY)
        today.start()
        test.addCleanup(today.stop)


@override_settings(**CORRECTIONS)
class CorrectionsTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = corrections_world()

    def setUp(self):
        cache.clear()
        start_patches(self)

    def expense(self, amount="500.00", account=None, **changes):
        f = self.f
        account = account or f.treasurer
        values = {"category": "supplies", "description": "Bond paper", "amount": amount, "expense_date": "2026-08-30",
                  "idempotency_key": str(uuid.uuid4())} | changes
        with f.scope(account):
            return ledger.record_expense(actor=account, semester_id=f.semester_id, **values)["entry"]

    def revenue(self, amount="1000.00", **changes):
        f = self.f
        values = {"source": "Donation", "description": "Alumni donation", "amount": amount,
                  "revenue_date": "2026-08-29", "idempotency_key": str(uuid.uuid4())} | changes
        with f.scope(f.treasurer):
            return ledger.record_revenue(actor=f.treasurer, semester_id=f.semester_id, **values)["entry"]

    def reverse_entry(self, kind, entry_id, account=None, reason="Recorded twice", *, key=None, role="Treasurer"):
        account = account or self.f.treasurer
        with self.f.scope(account, role):
            return corrections.reverse_entry(kind, actor=account, entry_id=entry_id, reason=reason,
                                             idempotency_key=key or str(uuid.uuid4()))

    def overview(self, account=None, role="Treasurer"):
        account = account or self.f.treasurer
        with self.f.scope(account, role):
            return operations.overview(actor=account, semester_id=self.f.semester_id)


class PaymentReversalTests(CorrectionsTestCase):
    def test_owner_example_300_reversed_then_200_corrected(self):
        """₱300 original, -₱300 reversal, ₱200 corrected payment: the valid collection is ₱200."""
        f = self.f
        obligation = f.finish(f.w.student)
        original = pay(f, f.treasurer, obligation, "300.00", "OR-0001")
        payment_id = original["payment"]["payment_id"]
        receipt = FeeReceipt.objects.get(payment_id=payment_id)
        printed = (receipt.content, receipt.content_sha256, receipt.receipt_number)
        self.assertTrue(settlement.settlement_evidence(obligation.pk)["settled"])

        result = reverse(f, f.treasurer2, payment_id)
        self.assertFalse(result["replayed"])
        entry = result["payment"]
        reversal = entry["reversal"]
        self.assertEqual(entry["validity"], "reversed")
        self.assertRegex(reversal["reference"], r"^RP-20260901-[0-9A-F]{8}$")
        self.assertEqual({k: reversal[k] for k in ("reason", "amount", "paid_before", "paid_after", "replacement")},
                         {"reason": REASON, "amount": "300.00", "paid_before": "300.00", "paid_after": "0.00",
                          "replacement": None})
        # The original responsible account, reference and amount are preserved; the reverser is recorded separately.
        self.assertEqual((entry["processed_by"]["account_id"], reversal["reversed_by"]["account_id"],
                          reversal["acting_role"]["role_name"], entry["reference"], entry["amount"]),
                         (f.treasurer.pk, f.treasurer2.pk, "Treasurer", original["payment"]["reference"], "300.00"))
        self.assertEqual(result["obligation"], {"obligation_id": obligation.pk, "fee": "300.00", "paid": "0.00",
                                                "balance": "300.00", "status": "Unpaid", "zero_fee": False})
        self.assertEqual(result["actions"]["record_payment"]["status"], "available")
        row = FeeObligation.objects.get(pk=obligation.pk)
        self.assertEqual((row.paid_amount, row.status, row.settled_at), (Decimal("0.00"), "Unpaid", None))
        # The receipt keeps its printed snapshot and is reported as reversed (not valid for the settlement).
        receipt.refresh_from_db()
        self.assertEqual((receipt.content, receipt.content_sha256, receipt.receipt_number), printed)
        with f.scope(f.treasurer):
            detail = payments.receipt_detail(actor=f.treasurer, receipt_id=receipt.pk)
        self.assertEqual((detail["validity"]["status"], detail["validity"]["reversal"]["reference"],
                          detail["content"]), ("reversed", reversal["reference"], printed[0]))
        evidence = settlement.settlement_evidence(obligation.pk)
        self.assertEqual((evidence["settled"], evidence["consistent"], evidence["valid_payments"], evidence["treasurer"]),
                         (False, True, [], None))
        self.assertEqual([(r["payment_id"], r["reversal__reference"]) for r in evidence["reversed_payments"]],
                         [(payment_id, reversal["reference"])])
        audit = FinanceAuditLog.objects.get(action="finance.payment.reverse")
        self.assertEqual((audit.entity_type, audit.entity_id, audit.reason, audit.new_value["reason"],
                          audit.actor_account_id), ("fee_payment", payment_id, "payment_reversal", REASON, f.treasurer2.pk))
        stored = FeePaymentReversal.objects.get()
        with self.assertRaises(RuntimeError):
            stored.save()
        with self.assertRaises(RuntimeError):
            stored.delete()

        corrected = correct(f, f.treasurer, obligation, "200.00", "OR-0002", reversal["reversal_id"])
        self.assertEqual(corrected["payment"]["corrects"],
                         {"reversal_id": reversal["reversal_id"], "reversal_reference": reversal["reference"],
                          "original_payment_id": payment_id, "original_reference": entry["reference"]})
        self.assertEqual((corrected["obligation"]["paid"], corrected["obligation"]["status"]), ("200.00", "Partial"))
        self.assertEqual(corrected["receipt"]["validity"], {"status": "valid", "reversal": None})
        self.assertEqual(FinanceAuditLog.objects.get(action="finance.payment.record", entity_id=corrected["payment"]
                                                     ["payment_id"]).reason, "corrected_payment")
        with f.scope(f.treasurer):
            page = payments.transactions(actor=f.treasurer, semester_id=f.semester_id)
            history = operations.obligation_detail(actor=f.treasurer, obligation_id=obligation.pk)["payment_history"]
        self.assertEqual((page["total"], page["valid_count"], page["total_amount"], page["correction"]),
                         (2, 1, "200.00", {"status": "available"}))
        self.assertEqual([(r["receipt"]["receipt_number"], r["validity"]) for r in page["results"]],
                         [("OR-0002", "valid"), ("OR-0001", "reversed")])
        self.assertEqual(page["results"][1]["reversal"]["replacement"],
                         {"payment_id": corrected["payment"]["payment_id"], "reference": corrected["payment"]["reference"]})
        self.assertEqual([r["validity"] for r in history["results"]], ["reversed", "valid"])
        self.assertEqual(history["correction"], {"status": "available"})
        data = self.overview()
        self.assertEqual((data["position"]["collected"], data["position"]["outstanding"]), ("200.00", "100.00"))
        self.assertEqual(data["activity"]["organizational_fees_collected"], {"status": "available", "amount": "200.00",
                                                                             "count": 1})
        self.assertEqual(data["activity"]["reversals"]["payments"], {"status": "available", "amount": "300.00",
                                                                     "count": 1})
        self.assertEqual(payments.collections(operations.load_semester(f.semester_id))[:2], (Decimal("200.00"), 1))

        # The remaining ₱100 settles the fee with two valid payments: the Default Organization Treasurer rule.
        pay(f, f.treasurer2, obligation, "100.00", "OR-0003")
        evidence = settlement.settlement_evidence(obligation.pk)
        self.assertEqual((evidence["settled"], evidence["consistent"], evidence["paid"], evidence["ledger_total"],
                          len(evidence["valid_payments"]), evidence["treasurer"]["rule"]),
                         (True, True, Decimal("300.00"), Decimal("300.00"), 2, settlement.DEFAULT_TREASURER))

    def test_a_single_corrected_payment_names_its_processing_treasurer(self):
        f = self.f
        obligation = f.finish(f.w.student)
        original = pay(f, f.treasurer, obligation, "300.00", "0001")
        reversal = reverse(f, f.treasurer, original["payment"]["payment_id"])["payment"]["reversal"]
        corrected = correct(f, f.treasurer2, obligation, "300.00", "0002", reversal["reversal_id"])
        evidence = settlement.settlement_evidence(obligation.pk)
        self.assertEqual(evidence["treasurer"], {"rule": settlement.PROCESSING_TREASURER, "account_id": f.treasurer2.pk,
                                                 "payment_id": corrected["payment"]["payment_id"]})
        self.assertEqual(FeeObligation.objects.get(pk=obligation.pk).status, "Paid")

    def test_partial_reversal_keeps_the_other_valid_payment(self):
        f = self.f
        obligation = f.finish(f.w.student)
        first = pay(f, f.treasurer, obligation, "100.00", "0001")
        pay(f, f.treasurer, obligation, "200.00", "0002")
        result = reverse(f, f.treasurer, first["payment"]["payment_id"])
        self.assertEqual((result["payment"]["reversal"]["paid_before"], result["payment"]["reversal"]["paid_after"]),
                         ("300.00", "200.00"))
        self.assertEqual((result["obligation"]["status"], result["obligation"]["balance"]), ("Partial", "100.00"))
        self.assertIsNone(FeeObligation.objects.get(pk=obligation.pk).settled_at)

    def test_retries_duplicates_and_invalid_input(self):
        f = self.f
        obligation = f.finish(f.w.student)
        other = f.finish(f.w.student2, section="1-B")
        payment_id = pay(f, f.treasurer, obligation, "300.00", "0001")["payment"]["payment_id"]
        key = str(uuid.uuid4())
        first = reverse(f, f.treasurer, payment_id, key=key)
        again = reverse(f, f.treasurer, payment_id, key=key)
        self.assertEqual((again["replayed"], again["payment"]), (True, first["payment"]))
        for account, reason in ((f.treasurer, "A different reason"), (f.treasurer2, REASON)):
            with self.subTest(account=account.school_id), self.assertRaises(FinanceConflict) as caught:
                reverse(f, account, payment_id, reason, key=key)
            self.assertEqual(caught.exception.reason, "idempotency_conflict")
        with self.assertRaises(FinanceConflict) as caught:
            reverse(f, f.treasurer2, payment_id)
        self.assertEqual(caught.exception.reason, "already_reversed")
        for reason, code in (("", "required"), ("   ", "required"), (None, "required"), ("x" * 501, "invalid"),
                             ("bad\u0000", "invalid"), (7, "invalid")):
            with self.subTest(reason=str(reason)[:10]), self.assertRaises(FinanceInvalid) as caught:
                reverse(f, f.treasurer, payment_id, reason)
            self.assertEqual(caught.exception.fields, {"reason": code})
        with self.assertRaises(FinanceInvalid):
            reverse(f, f.treasurer, payment_id, key="not-a-key")
        with self.assertRaises(FinanceNotFound):
            reverse(f, f.treasurer, payment_id + 1000)
        reversal_id = first["payment"]["reversal"]["reversal_id"]
        # One replacement per reversal, and only on the reversed payment's own obligation.
        with self.assertRaises(FinanceInvalid) as caught:
            correct(f, f.treasurer, other, "100.00", "0002", reversal_id)
        self.assertEqual(caught.exception.fields, {"corrects_reversal_id": "invalid"})
        with self.assertRaises(FinanceInvalid):
            correct(f, f.treasurer, obligation, "100.00", "0002", reversal_id + 1000)
        correct(f, f.treasurer, obligation, "100.00", "0003", reversal_id)
        with self.assertRaises(FinanceConflict) as caught:
            correct(f, f.treasurer, obligation, "100.00", "0004", reversal_id)
        self.assertEqual(caught.exception.reason, "already_corrected")
        self.assertEqual((FeePaymentReversal.objects.count(), FeePayment.objects.count(),
                          FeePayment.objects.filter(corrects__isnull=False).count()), (1, 2, 1))

    def test_closed_periods_accept_corrections_archived_periods_refuse(self):
        f = self.f
        obligation = f.finish(f.w.student)
        first = pay(f, f.treasurer, obligation, "100.00", "0001")
        second = pay(f, f.treasurer, obligation, "100.00", "0002")
        f.close()
        reverse(f, f.treasurer, first["payment"]["payment_id"])
        with f.admin_scope():
            close(f.w.admin, f.semester_id, archive=True)
        with self.assertRaises(FinanceConflict) as caught:
            reverse(f, f.treasurer, second["payment"]["payment_id"])
        self.assertEqual(caught.exception.reason, "period_archived")
        with f.scope(f.treasurer):
            page = payments.transactions(actor=f.treasurer, semester_id=f.semester_id)
        self.assertEqual(page["correction"], {"status": "unavailable", "reason": "period_archived"})
        self.assertEqual(FeePaymentReversal.objects.count(), 1)


class CorrectionAuthorizationTests(CorrectionsTestCase):
    def test_only_an_eligible_treasurer_with_the_recording_code_reverses(self):
        f = self.f
        obligation = f.finish(f.w.student)
        payment_id = pay(f, f.treasurer, obligation, "300.00", "0001")["payment"]["payment_id"]
        for account, role, reason in ((f.advisor, "SSG Advisor", "access_denied"),
                                      (f.treasurer, "Student", "treasurer_context_required"),
                                      (f.w.admin, "Admin", "access_denied"), (f.w.student, "Student", "access_denied")):
            with self.subTest(account=account.school_id, role=role), self.assertRaises(FinanceDenied) as caught:
                reverse(f, account, payment_id, role=role)
            self.assertEqual(caught.exception.reason, reason)
        deny = AccountPermission.objects.create(account=f.treasurer, permission=f.perms[access.RECORD_CODE],
                                                effect="Deny")
        with self.assertRaises(FinanceDenied):
            reverse(f, f.treasurer, payment_id)
        with f.scope(f.treasurer):
            page = payments.transactions(actor=f.treasurer, semester_id=f.semester_id)
        self.assertEqual(page["correction"], {"status": "unavailable", "reason": "not_authorized"})
        deny.delete()
        for setting in ("WORKSPACE_FINANCE_CORRECTIONS_ENABLED", "WORKSPACE_FINANCE_PAYMENTS_ENABLED",
                        "WORKSPACE_FINANCIAL_OVERVIEW_ENABLED"):
            with self.subTest(off=setting), override_settings(**{setting: False}), self.assertRaises(FinanceUnavailable):
                reverse(f, f.treasurer, payment_id)
        self.assertEqual((FeePaymentReversal.objects.count(), FeeObligation.objects.get(pk=obligation.pk).status),
                         (0, "Paid"))
        # The receipt-issue code is not a reversal code: its Deny does not stop a reversal.
        AccountPermission.objects.create(account=f.treasurer, permission=f.perms[access.ISSUE_CODE], effect="Deny")
        reversal_id = reverse(f, f.treasurer, payment_id)["payment"]["reversal"]["reversal_id"]
        with override_settings(WORKSPACE_FINANCE_CORRECTIONS_ENABLED=False), self.assertRaises(FinanceUnavailable):
            correct(f, f.treasurer2, obligation, "300.00", "0002", reversal_id)

    def test_hints_appear_only_with_the_switch(self):
        f = self.f
        obligation = f.finish(f.w.student)
        pay(f, f.treasurer, obligation, "300.00", "0001")
        with f.scope(f.advisor, "SSG Advisor"):
            self.assertTrue(access.capabilities(f.advisor)["monitor_transactions"])
        with f.scope(f.treasurer):
            self.assertFalse(access.capabilities(f.treasurer)["monitor_transactions"])
        with override_settings(WORKSPACE_FINANCE_CORRECTIONS_ENABLED=False), f.scope(f.treasurer):
            self.assertNotIn("monitor_transactions", access.capabilities(f.treasurer))
            page = payments.transactions(actor=f.treasurer, semester_id=f.semester_id)
            detail = operations.obligation_detail(actor=f.treasurer, obligation_id=obligation.pk)
            expenses = ledger.list_entries(ledger.EXPENSE, actor=f.treasurer, semester_id=f.semester_id)
            data = operations.overview(actor=f.treasurer, semester_id=f.semester_id)
        self.assertNotIn("correction", page)
        self.assertNotIn("correction", detail["payment_history"])
        self.assertNotIn("correction", expenses)
        self.assertEqual(data["activity"]["reversals"], {"status": "not_applicable", "dependency": "FIN-06"})


class LedgerReversalTests(CorrectionsTestCase):
    def test_expense_reversal_correction_and_totals(self):
        f = self.f
        original = self.expense("500.00")
        result = self.reverse_entry(ledger.EXPENSE, original["entry_id"], f.treasurer2)
        entry = result["entry"]
        reversal = entry["validity"]["reversal"]
        self.assertEqual(entry["validity"]["status"], "reversed")
        self.assertRegex(reversal["reference"], r"^RE-20260901-[0-9A-F]{8}$")
        self.assertEqual((reversal["amount"], reversal["reason"], reversal["reversed_by"]["account_id"],
                          entry["recorded_by"]["account_id"], entry["description"], entry["amount"]),
                         ("500.00", "Recorded twice", f.treasurer2.pk, f.treasurer.pk, "Bond paper", "500.00"))
        audit = FinanceAuditLog.objects.get(action="finance.expense.reverse")
        self.assertEqual((audit.entity_type, audit.entity_id, audit.reason), ("finance_expense", original["entry_id"],
                                                                              "expense_reversal"))
        with f.scope(f.treasurer):
            corrected = ledger.record_expense(
                actor=f.treasurer, semester_id=f.semester_id, category="supplies", description="Bond paper",
                amount="450.00", expense_date="2026-08-30", idempotency_key=str(uuid.uuid4()),
                corrects_reversal_id=reversal["reversal_id"])["entry"]
        self.assertEqual(corrected["corrects"], {"reversal_id": reversal["reversal_id"],
                                                 "reversal_reference": reversal["reference"],
                                                 "original_entry_id": original["entry_id"],
                                                 "original_reference": original["reference"]})
        self.assertEqual(FinanceAuditLog.objects.get(action="finance.expense.record", entity_id=corrected["entry_id"])
                         .reason, "corrected expense")
        with f.scope(f.treasurer), self.assertRaises(FinanceConflict) as caught:
            ledger.record_expense(actor=f.treasurer, semester_id=f.semester_id, category="supplies",
                                  description="Again", amount="1.00", expense_date="2026-08-30",
                                  idempotency_key=str(uuid.uuid4()), corrects_reversal_id=reversal["reversal_id"])
        self.assertEqual(caught.exception.reason, "already_corrected")
        with f.scope(f.treasurer):
            page = ledger.list_entries(ledger.EXPENSE, actor=f.treasurer, semester_id=f.semester_id)
            detail = ledger.entry_detail(ledger.EXPENSE, actor=f.treasurer, entry_id=original["entry_id"])
        self.assertEqual((page["total"], page["valid_count"], page["total_amount"], page["correction"]),
                         (2, 1, "450.00", {"status": "available"}))
        self.assertEqual(detail["validity"]["reversal"]["replacement"],
                         {"entry_id": corrected["entry_id"], "reference": corrected["reference"]})
        self.assertEqual(detail["correction"], {"status": "available"})
        with self.assertRaises(FinanceConflict) as caught:
            self.reverse_entry(ledger.EXPENSE, original["entry_id"])
        self.assertEqual(caught.exception.reason, "already_reversed")
        activity = self.overview()["activity"]
        self.assertEqual(activity["expenses"], {"status": "available", "amount": "450.00", "count": 1})
        self.assertEqual(activity["reversals"]["expenses"], {"status": "available", "amount": "500.00", "count": 1})
        self.assertEqual(ledger.totals(ledger.EXPENSE, operations.load_semester(f.semester_id)), (Decimal("450.00"), 1))
        self.assertEqual(FinanceExpense.objects.get(pk=original["entry_id"]).amount, Decimal("500.00"))

    def test_revenue_reversal_and_net_inflow(self):
        f = self.f
        obligation = f.finish(f.w.student)
        pay(f, f.treasurer, obligation, "300.00", "0001")
        kept = self.revenue("1000.00")
        wrong = self.revenue("250.00", source="Fundraising")
        self.expense("100.00")
        entry = self.reverse_entry(ledger.REVENUE, wrong["entry_id"])["entry"]
        self.assertRegex(entry["validity"]["reversal"]["reference"], r"^RR-20260901-[0-9A-F]{8}$")
        activity = self.overview()["activity"]
        self.assertEqual(activity["other_revenue"], {"status": "available", "amount": "1000.00", "count": 1})
        self.assertEqual(activity["net_cash_inflow"]["amount"], "1200.00")  # 300.00 + 1000.00 - 100.00
        self.assertEqual(activity["reversals"]["other_revenue"], {"status": "available", "amount": "250.00", "count": 1})
        with f.scope(f.treasurer):
            page = ledger.list_entries(ledger.REVENUE, actor=f.treasurer, semester_id=f.semester_id)
        self.assertEqual([(r["entry_id"], r["validity"]["status"]) for r in page["results"]],
                         [(wrong["entry_id"], "reversed"), (kept["entry_id"], "valid")])
        self.assertEqual(FinanceRevenueReversal.objects.get().revenue_id, wrong["entry_id"])

    def test_each_ledger_reversal_needs_its_own_recording_code_and_switch(self):
        f = self.f
        expense = self.expense()
        revenue = self.revenue()
        deny = AccountPermission.objects.create(account=f.treasurer, permission=f.perms[access.REVENUE_CODE],
                                                effect="Deny")
        with self.assertRaises(FinanceDenied):
            self.reverse_entry(ledger.REVENUE, revenue["entry_id"])
        self.reverse_entry(ledger.EXPENSE, expense["entry_id"])  # expenses.record still allows expense reversals
        deny.delete()
        for account, role in ((f.advisor, "SSG Advisor"), (f.treasurer, "Student"), (f.w.admin, "Admin")):
            with self.subTest(account=account.school_id, role=role), self.assertRaises(FinanceDenied):
                self.reverse_entry(ledger.REVENUE, revenue["entry_id"], account, role=role)
        with override_settings(WORKSPACE_FINANCE_REVENUE_ENABLED=False), self.assertRaises(FinanceUnavailable):
            self.reverse_entry(ledger.REVENUE, revenue["entry_id"])
        with self.assertRaises(FinanceNotFound):
            self.reverse_entry(ledger.REVENUE, revenue["entry_id"] + 1000)
        f.close(archive=True)
        with self.assertRaises(FinanceConflict) as caught:
            self.reverse_entry(ledger.REVENUE, revenue["entry_id"])
        self.assertEqual(caught.exception.reason, "period_archived")
        self.assertEqual((FinanceExpenseReversal.objects.count(), FinanceRevenueReversal.objects.count()), (1, 0))

    def test_correction_link_must_name_a_reversal_of_the_same_semester(self):
        f = self.f
        revenue = self.revenue()
        reversal_id = self.reverse_entry(ledger.REVENUE, revenue["entry_id"])["entry"]["validity"]["reversal"]["reversal_id"]
        with f.scope(f.treasurer), self.assertRaises(FinanceInvalid) as caught:
            ledger.record_revenue(actor=f.treasurer, semester_id=f.semester_id, source="Donation", description="x",
                                  amount="1.00", revenue_date="2026-08-29", idempotency_key=str(uuid.uuid4()),
                                  corrects_reversal_id=reversal_id + 1000)
        self.assertEqual(caught.exception.fields, {"corrects_reversal_id": "invalid"})
        key = str(uuid.uuid4())
        values = {"source": "Donation", "description": "Corrected", "amount": "900.00", "revenue_date": "2026-08-29",
                  "idempotency_key": key}
        with f.scope(f.treasurer):
            first = ledger.record_revenue(actor=f.treasurer, semester_id=f.semester_id, corrects_reversal_id=reversal_id,
                                          **values)
            again = ledger.record_revenue(actor=f.treasurer, semester_id=f.semester_id, corrects_reversal_id=reversal_id,
                                          **values)
            with self.assertRaises(FinanceConflict) as caught:  # the same key without the link is different details
                ledger.record_revenue(actor=f.treasurer, semester_id=f.semester_id, **values)
        self.assertEqual((again["replayed"], again["entry"]), (True, first["entry"]))
        self.assertEqual(caught.exception.reason, "idempotency_conflict")


class MonitorTransactionsTests(CorrectionsTestCase):
    def monitor(self, kind, account=None, role="SSG Advisor", **filters):
        account = account or self.f.advisor
        with self.f.scope(account, role):
            return corrections.monitor_transactions(actor=account, semester_id=self.f.semester_id, kind=kind, **filters)

    def test_advisor_sees_redacted_summaries_only(self):
        f = self.f
        obligation = f.finish(f.w.student)
        first = pay(f, f.treasurer, obligation, "100.00", "OR-0001")
        pay(f, f.treasurer, obligation, "50.00", "OR-0002")
        reversal = reverse(f, f.treasurer, first["payment"]["payment_id"])["payment"]["reversal"]
        self.expense("75.00", description="Private supplier details")
        self.revenue("20.00", source="Named donor", description="Private note")
        page = self.monitor("payments")
        self.assertEqual((page["viewer"], page["kind"], page["kinds"], page["total"], page["valid_count"],
                          page["total_amount"]), ({"mode": "monitor"}, "payments", ["payments", "expenses", "revenue"],
                                                  2, 1, "50.00"))
        reversed_row = page["results"][1]
        self.assertEqual(set(reversed_row), {"kind", "reference", "date", "amount", "validity", "reversal"})
        self.assertEqual((reversed_row["validity"], reversed_row["reversal"]["reference"], set(reversed_row["reversal"])),
                         ("reversed", reversal["reference"], {"reference", "reversed_on"}))
        text = str(page)
        for private in (f.w.student.school_id, "Dela Cruz", "OR-0001", REASON, f.treasurer.school_id, "Tessa"):
            with self.subTest(private=private):
                self.assertNotIn(private, text)
        expenses = self.monitor("expenses")
        self.assertEqual(expenses["results"], [{"kind": "expense", "reference": expenses["results"][0]["reference"],
                                                "date": "2026-08-30", "amount": "75.00", "validity": "valid",
                                                "reversal": None, "category_label": "Supplies"}])
        revenue = self.monitor("revenue")
        self.assertNotIn("Named donor", str(revenue))
        self.assertNotIn("Private", str(revenue) + str(expenses))
        self.assertEqual(self.monitor("expenses", date_from="2026-08-31")["total"], 0)
        for bad in ({"kind": None}, {"kind": "receipts"}):
            with self.subTest(bad=bad), self.assertRaises(FinanceInvalid):
                self.monitor(bad["kind"])
        with override_settings(WORKSPACE_FINANCE_PAYMENTS_ENABLED=False), self.assertRaises(FinanceInvalid):
            self.monitor("payments")

    def test_only_the_advisor_monitoring_code_reads_summaries(self):
        f = self.f
        for account, role in ((f.treasurer, "Treasurer"), (f.w.admin, "Admin"), (f.w.student, "Student"),
                              (f.advisor, "Student")):
            with self.subTest(account=account.school_id, role=role), self.assertRaises(FinanceDenied):
                self.monitor("payments", account, role)
        AccountPermission.objects.create(account=f.advisor, permission=f.perms[access.MONITOR_TRANSACTIONS_CODE],
                                         effect="Deny")
        with self.assertRaises(FinanceDenied):
            self.monitor("payments")
        with override_settings(WORKSPACE_FINANCE_CORRECTIONS_ENABLED=False), self.assertRaises(FinanceUnavailable):
            self.monitor("payments", f.treasurer, "Treasurer")


class CorrectionsHTTPTests(CorrectionsTestCase):
    def client_as(self, account, role="Treasurer"):
        return client_for(account, self.f.w.roles[role])

    def test_reverse_correct_and_monitor_over_http(self):
        f = self.f
        obligation = f.finish(f.w.student)
        client = self.client_as(f.treasurer)
        payment_id = pay(f, f.treasurer, obligation, "300.00", "0001")["payment"]["payment_id"]
        path = f"{ROOT}payments/{payment_id}/reversal/"
        body = {"reason": REASON, "idempotency_key": str(uuid.uuid4())}
        self.assertEqual(post(client, path, body, csrf=False).status_code, 403)
        missing = post(client, path, {**body, "reason": " "})
        self.assertEqual((missing.status_code, missing.json()["error"]["reason"],
                          missing.json()["error"]["fields"]), (400, "reason_required",
                                                               {"reason": ["Enter the reason for the reversal."]}))
        for bad_body in ({**body, "amount": "1.00"}, {"reason": REASON}):
            with self.subTest(bad=sorted(bad_body)):
                self.assertEqual(post(client, path, bad_body).status_code, 400)
        created = post(client, path, body)
        self.assertEqual(created.status_code, 201, created.content[:300])
        replay = post(client, path, body)
        self.assertEqual((replay.status_code, replay.json()["replayed"]), (200, True))
        twice = post(client, path, {**body, "idempotency_key": str(uuid.uuid4())})
        self.assertEqual((twice.status_code, twice.json()["error"]["reason"]), (409, "already_reversed"))
        self.assertEqual(post(client, f"{ROOT}payments/{payment_id + 1000}/reversal/", body | {
            "idempotency_key": str(uuid.uuid4())}).status_code, 404)
        reversal_id = created.json()["payment"]["reversal"]["reversal_id"]
        corrected = post(client, f"{ROOT}payments/", {
            "obligation_id": obligation.pk, "amount": "200.00", "receipt_number": "0002", "expected_balance": "300.00",
            "idempotency_key": str(uuid.uuid4()), "sign_receipt": False, "corrects_reversal_id": reversal_id})
        self.assertEqual(corrected.status_code, 201, corrected.content[:300])
        self.assertEqual(corrected.json()["payment"]["corrects"]["reversal_id"], reversal_id)
        expense = self.expense()
        revenue = self.revenue()
        for kind, entry in (("expenses", expense), ("revenue", revenue)):
            with self.subTest(kind=kind):
                response = post(client, f"{ROOT}{kind}/{entry['entry_id']}/reversal/",
                                {"reason": "Duplicate entry", "idempotency_key": str(uuid.uuid4())})
                self.assertEqual((response.status_code, response.json()["entry"]["validity"]["status"]),
                                 (201, "reversed"))
        monitor_path = f"{ROOT}monitoring/transactions/{f.semester_id}/"
        advisor = self.client_as(f.advisor, "SSG Advisor")
        listed = advisor.get(monitor_path, {"kind": "payments"})
        self.assertEqual((listed.status_code, listed.json()["total"], listed.json()["total_amount"]), (200, 2, "200.00"))
        self.assertEqual(advisor.get(monitor_path, {"kind": "students"}).status_code, 400)
        self.assertEqual(advisor.get(monitor_path, {"kind": "payments", "q": "x"}).status_code, 400)
        self.assertTrue(advisor.get("/api/v1/auth/session/").json()["finance"]["monitor_transactions"])
        self.assertEqual(post(advisor, path, {**body, "idempotency_key": str(uuid.uuid4())}).status_code, 403)
        for other in (client, self.client_as(f.w.student, "Student"), Client()):
            with self.subTest(client=other):
                self.assertIn(other.get(monitor_path, {"kind": "payments"}).status_code, (401, 403))
        self.assertEqual(client.get(path).status_code, 405)

    def test_switch_off_answers_503(self):
        f = self.f
        client = self.client_as(f.treasurer)
        body = {"reason": REASON, "idempotency_key": str(uuid.uuid4())}
        with override_settings(WORKSPACE_FINANCE_CORRECTIONS_ENABLED=False):
            for path in ("payments/1/reversal/", "expenses/1/reversal/", "revenue/1/reversal/"):
                with self.subTest(path=path):
                    self.assertEqual(post(client, ROOT + path, body).status_code, 503)
            self.assertEqual(client.get(f"{ROOT}monitoring/transactions/{f.semester_id}/", {"kind": "payments"})
                             .status_code, 503)
        with override_settings(WORKSPACE_FINANCE_EXPENSES_ENABLED=False):
            self.assertEqual(post(client, f"{ROOT}expenses/1/reversal/", body).status_code, 503)


@override_settings(**CORRECTIONS)
class CorrectionsConcurrencyTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        self.f = corrections_world()
        start_patches(self)

    def run_pair(self, calls):
        barrier = Barrier(len(calls))

        def run(call):
            account, function = call
            try:
                with self.f.scope(account):
                    barrier.wait(timeout=10)
                    result = function()
                return "replayed" if result["replayed"] else "done"
            except FinanceConflict as exc:
                return exc.reason
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            return list(pool.map(run, calls, timeout=60))

    def test_concurrent_reversals_of_one_payment_post_once(self):
        f = self.f
        obligation = f.finish(f.w.student)
        payment_id = pay(f, f.treasurer, obligation, "300.00", "0001")["payment"]["payment_id"]
        key = str(uuid.uuid4())

        def same(account):
            return lambda: corrections.reverse_payment(actor=account, payment_id=payment_id, reason=REASON,
                                                       idempotency_key=key)

        self.assertCountEqual(self.run_pair([(f.treasurer, same(f.treasurer)), (f.treasurer, same(f.treasurer))]),
                              ["done", "replayed"])
        obligation2 = f.finish(f.w.student2, section="1-B")
        payment2 = pay(f, f.treasurer, obligation2, "300.00", "0002")["payment"]["payment_id"]

        def fresh(account):
            return lambda: corrections.reverse_payment(actor=account, payment_id=payment2, reason=REASON,
                                                       idempotency_key=str(uuid.uuid4()))

        self.assertCountEqual(self.run_pair([(f.treasurer, fresh(f.treasurer)), (f.treasurer2, fresh(f.treasurer2))]),
                              ["done", "already_reversed"])
        self.assertEqual(FeePaymentReversal.objects.count(), 2)
        for row in FeeObligation.objects.filter(pk__in=(obligation.pk, obligation2.pk)):
            self.assertEqual((row.paid_amount, row.status), (Decimal("0.00"), "Unpaid"))

    def test_a_reversal_racing_a_payment_keeps_the_ledger_consistent(self):
        f = self.f
        obligation = f.finish(f.w.student)
        first = pay(f, f.treasurer, obligation, "100.00", "0001")["payment"]["payment_id"]
        outcomes = self.run_pair([
            (f.treasurer, lambda: corrections.reverse_payment(actor=f.treasurer, payment_id=first, reason=REASON,
                                                              idempotency_key=str(uuid.uuid4()))),
            (f.treasurer2, lambda: payments.record_cash_payment(
                actor=f.treasurer2, obligation_id=obligation.pk, amount="100.00", receipt_number="0002",
                expected_balance="200.00", idempotency_key=str(uuid.uuid4()), sign_receipt=False)),
        ])
        self.assertEqual(outcomes[0], "done")
        self.assertIn(outcomes[1], ("done", "balance_changed"))
        row = FeeObligation.objects.get(pk=obligation.pk)
        valid = payments.valid_payments(FeePayment.objects.filter(obligation=obligation))
        self.assertEqual(row.paid_amount, sum((p.amount for p in valid), Decimal("0.00")))
        self.assertTrue(settlement.settlement_evidence(obligation.pk)["consistent"])

    def test_one_replacement_per_reversal_under_concurrency(self):
        f = self.f
        with f.scope(f.treasurer):
            entry = ledger.record_expense(actor=f.treasurer, semester_id=f.semester_id, category="other",
                                          description="Wrong", amount="10.00", expense_date="2026-08-30",
                                          idempotency_key=str(uuid.uuid4()))["entry"]
            reversal = corrections.reverse_expense(actor=f.treasurer, entry_id=entry["entry_id"], reason="Wrong amount",
                                                   idempotency_key=str(uuid.uuid4()))
        reversal_id = reversal["entry"]["validity"]["reversal"]["reversal_id"]

        def replacement(account):
            return lambda: ledger.record_expense(
                actor=account, semester_id=f.semester_id, category="other", description="Right", amount="9.00",
                expense_date="2026-08-30", idempotency_key=str(uuid.uuid4()), corrects_reversal_id=reversal_id)

        self.assertCountEqual(self.run_pair([(f.treasurer, replacement(f.treasurer)),
                                             (f.treasurer2, replacement(f.treasurer2))]), ["done", "already_corrected"])
        self.assertEqual(FinanceExpense.objects.filter(corrects_id=reversal_id).count(), 1)


@override_settings(**CORRECTIONS)
class FinanceMigration0007Tests(TransactionTestCase):
    BASELINE = [("finance", "0006_other_revenue")]
    TABLES = {"finance_fee_payment_reversals", "finance_expense_reversals", "finance_revenue_reversals"}

    def setUp(self):
        cache.clear()
        self.addCleanup(migrate_latest)
        self.f = corrections_world()
        start_patches(self)

    def tables(self):
        return {row[0] for row in rows("SHOW TABLES")}

    def test_populated_upgrade_is_additive_and_rollback_is_guarded(self):
        f = self.f
        obligation = f.finish(f.w.student)
        payment_id = pay(f, f.treasurer, obligation, "300.00", "0001")["payment"]["payment_id"]
        with f.scope(f.treasurer):
            ledger.record_expense(actor=f.treasurer, semester_id=f.semester_id, category="other", description="Kept",
                                  amount="5.00", expense_date="2026-08-31", idempotency_key=str(uuid.uuid4()),
                                  evidence=data_url(make_pdf()))
            ledger.record_revenue(actor=f.treasurer, semester_id=f.semester_id, source="Donation", description="Kept",
                                  amount="5.00", revenue_date="2026-08-31", idempotency_key=str(uuid.uuid4()))
        snapshot = ("SELECT payment_id, reference, amount FROM finance_fee_payments",
                    "SELECT receipt_id, content_sha256 FROM finance_fee_receipts",
                    "SELECT expense_id, reference, amount FROM finance_expenses",
                    "SELECT revenue_id, reference, amount FROM finance_other_revenue",
                    "SELECT obligation_id, paid_amount, status FROM finance_fee_obligations")
        before = [rows(sql) for sql in snapshot]
        migrate(self.BASELINE)
        self.assertFalse(self.TABLES & self.tables())
        self.assertEqual([rows(sql) for sql in snapshot], before)
        migrate_latest()
        self.assertTrue(self.TABLES <= self.tables())
        self.assertEqual([rows(sql) for sql in snapshot], before)
        self.assertEqual(rows("SELECT COUNT(*) FROM finance_fee_payments WHERE corrects_reversal_id IS NOT NULL"),
                         ((0,),))
        reverse(f, f.treasurer, payment_id)
        with self.assertRaisesMessage(RuntimeError, "finance.0007 rollback refused"):
            migrate(self.BASELINE)
        self.assertTrue(self.TABLES <= self.tables())
        self.assertEqual(FeePaymentReversal.objects.count(), 1)


@override_settings(**CORRECTIONS)
class CorrectionsReadinessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = corrections_world()

    def test_check_passes_with_canonical_bindings_and_names_each_gap(self):
        f = self.f
        self.assertEqual(activation_readiness.check("fin_corrections"), [])
        # The Advisor monitoring binding is optional (the summaries then stay unavailable to the Advisor).
        RolePermission.objects.filter(role=f.w.roles["SSG Advisor"],
                                      permission=f.perms[access.MONITOR_TRANSACTIONS_CODE]).delete()
        self.assertEqual(activation_readiness.check("fin_corrections"), [])
        RolePermission.objects.filter(role=f.w.roles["Treasurer"], permission=f.perms[access.RECORD_CODE]).delete()
        self.assertEqual(activation_readiness.check("fin_corrections"),
                         ["finance.payments.record is not actively bound to Treasurer"])
