"""WF-07 FIN-07 My organizational fee (the Student's own obligations, payments and receipts) on disposable MySQL.

Synthetic accounts only (the FinanceWorld fixture), with the REAL canonical v2.7 definitions and default Student
bindings of finance.payments.self.read and finance.receipts.self.read added (no catalogue change).

Run: python manage.py test apps.finance.test_student_fees --settings=config.test_settings --noinput
"""

from django.core.cache import cache
from django.db import connections
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from apps.academic import student_gate
from apps.access_control import activation_readiness
from apps.academic.test_wf1101_http import post
from apps.access_control.models import AccountPermission, RolePermission

from . import access, student_fees
from .access import FinanceDenied, FinanceNotFound, FinanceUnavailable
from .models import FeeObligation, FeePayment, FeePaymentReversal, FeeReceipt
from .test_cash_payments import add_signature, pay
from .test_corrections import CORRECTIONS, correct, corrections_world, reverse, start_patches
from apps.clearance.test_departmental_appointments import client_for
from .test_expenses import provision_codes

STUDENT_FEES = CORRECTIONS | {"WORKSPACE_FINANCE_STUDENT_FEES_ENABLED": True}
MY = "/api/v1/finance/my-fees/"
PAYMENT_KEYS = {"payment_id", "reference", "sequence", "amount", "balance_after", "status_after", "method",
                "recorded_at", "receipt", "validity", "reversal", "corrects"}


def student_fees_world():
    return provision_codes(corrections_world(), (access.SELF_PAYMENTS_CODE, access.SELF_RECEIPTS_CODE))


@override_settings(**STUDENT_FEES)
class StudentFeesTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = student_fees_world()

    def setUp(self):
        cache.clear()
        start_patches(self)

    def mine(self, account=None, role="Student"):
        account = account or self.f.w.student
        with self.f.scope(account, role):
            return student_fees.my_fees(actor=account)

    def receipt(self, receipt_id, account=None, role="Student"):
        account = account or self.f.w.student
        with self.f.scope(account, role):
            return student_fees.my_receipt(actor=account, receipt_id=receipt_id)


class OwnFeeTests(StudentFeesTestCase):
    def test_a_student_sees_only_their_own_obligation_payments_and_receipts(self):
        f = self.f
        own, other, _ = f.enroll_all()
        first = pay(f, f.treasurer, own, "100.00", "OR-0001")
        second = pay(f, f.treasurer2, own, "200.00", "OR-0002")
        foreign = pay(f, f.treasurer, other, "300.00", "OR-0003")
        data = self.mine()
        self.assertEqual(data["viewer"], {"mode": "owner"})
        self.assertEqual(len(data["results"]), 1)
        row = data["results"][0]
        self.assertEqual({k: row[k] for k in ("obligation_id", "fee", "paid", "balance", "status", "zero_fee",
                                              "course_code", "year_level", "section", "settled_without_payment")},
                         {"obligation_id": own.pk, "fee": "300.00", "paid": "300.00", "balance": "0.00",
                          "status": "Paid", "zero_fee": False, "course_code": "BSIT", "year_level": 1,
                          "section": row["section"], "settled_without_payment": False})
        self.assertEqual((row["semester"]["semester_id"], row["currency"]), (f.semester_id, "PHP"))
        self.assertIsNotNone(row["settled_at"])
        self.assertEqual([(p["sequence"], p["amount"], p["balance_after"], p["status_after"], p["validity"],
                           p["receipt"]["receipt_number"]) for p in row["payments"]],
                         [(1, "100.00", "200.00", "Partial", "valid", "OR-0001"),
                          (2, "200.00", "0.00", "Paid", "valid", "OR-0002")])
        # Only the owner's fields: no processing account, student identity or balance-before bookkeeping.
        for entry in row["payments"]:
            self.assertEqual(set(entry), PAYMENT_KEYS)
        self.assertNotIn(foreign["payment"]["reference"], str(data))
        # Own receipt: the verified stored snapshot; another account's receipt is reported like an unknown one.
        detail = self.receipt(first["receipt"]["receipt_id"])
        stored = FeeReceipt.objects.get(pk=first["receipt"]["receipt_id"])
        self.assertEqual((detail["content"], detail["content_sha256"], detail["validity"]),
                         (stored.content, stored.content_sha256, {"status": "valid", "reversal": None}))
        self.assertEqual(detail["payment_reference"], first["payment"]["reference"])
        for receipt_id in (foreign["receipt"]["receipt_id"], second["receipt"]["receipt_id"] + 1000):
            with self.subTest(receipt_id=receipt_id), self.assertRaises(FinanceNotFound):
                self.receipt(receipt_id)
        with self.assertRaises(FinanceNotFound):
            self.receipt(first["receipt"]["receipt_id"], account=f.w.student2)

    def test_a_reversed_payment_is_shown_reversed_and_no_longer_counts(self):
        f = self.f
        own = f.finish(f.w.student)
        original = pay(f, f.treasurer, own, "300.00", "OR-0001")
        reversal = reverse(f, f.treasurer2, original["payment"]["payment_id"])["payment"]["reversal"]
        corrected = correct(f, f.treasurer, FeeObligation.objects.get(pk=own.pk), "200.00", "OR-0002",
                            reversal["reversal_id"])
        row = self.mine()["results"][0]
        self.assertEqual((row["paid"], row["balance"], row["status"], row["settled_at"]),
                         ("200.00", "100.00", "Partial", None))
        reversed_entry, replacement = row["payments"]
        self.assertEqual((reversed_entry["validity"], reversed_entry["reversal"]),
                         ("reversed", {"reference": reversal["reference"], "reversed_at": reversal["reversed_at"]}))
        self.assertEqual((replacement["validity"], replacement["corrects"]),
                         ("valid", {"original_reference": original["payment"]["reference"]}))
        self.assertEqual(replacement["reference"], corrected["payment"]["reference"])
        # The Treasurer's reason and the reversing account are staff bookkeeping, not part of the Student's view.
        self.assertNotIn(reversal["reason"], str(row))
        detail = self.receipt(original["receipt"]["receipt_id"])
        self.assertEqual(detail["validity"], {"status": "reversed", "reversal": {
            "reference": reversal["reference"], "reversed_at": reversal["reversed_at"]}})
        self.assertEqual(detail["content"], FeeReceipt.objects.get(pk=original["receipt"]["receipt_id"]).content)

    def test_every_period_stays_readable_and_no_onboarding_is_required(self):
        f = self.f
        own = f.finish(f.w.student)
        self.assertEqual(self.mine()["results"][0]["payments"], [])  # unpaid: an empty history, never fabricated
        pay(f, f.treasurer, own, "120.00", "OR-0001")
        f.close(archive=True)
        row = self.mine()["results"][0]
        self.assertEqual((row["semester"]["status"], row["status"], row["paid"]), ("Archived", "Partial", "120.00"))
        # A Student without any finalized participation gets an empty record, not an onboarding refusal.
        self.assertEqual(self.mine(f.student3)["results"], [])
        self.assertEqual(student_gate.route_class("finance-my-fees"), student_gate.HISTORICAL)
        self.assertEqual(student_gate.route_class("finance-my-receipt"), student_gate.HISTORICAL)
        self.assertEqual(student_gate.route_class("finance-my-receipt-signature"), student_gate.HISTORICAL)

    def test_the_stored_signature_of_an_own_signed_receipt_only(self):
        f = self.f
        own, other, _ = f.enroll_all()
        version = add_signature(f.treasurer)
        signed = pay(f, f.treasurer, own, "100.00", "OR-0001", sign=True)
        unsigned = pay(f, f.treasurer, own, "100.00", "OR-0002")
        foreign = pay(f, f.treasurer, other, "100.00", "OR-0003", sign=True)
        with f.scope(f.w.student, "Student"):
            data, digest = student_fees.my_receipt_signature(actor=f.w.student,
                                                             receipt_id=signed["receipt"]["receipt_id"])
            self.assertEqual((data, digest), (bytes(version.image), version.sha256))
            for receipt_id in (unsigned["receipt"]["receipt_id"], foreign["receipt"]["receipt_id"]):
                with self.subTest(receipt_id=receipt_id), self.assertRaises(FinanceNotFound):
                    student_fees.my_receipt_signature(actor=f.w.student, receipt_id=receipt_id)

    def test_the_listing_query_count_does_not_grow_with_payments(self):
        f = self.f
        own = f.finish(f.w.student)
        pay(f, f.treasurer, own, "10.00", "OR-0001")
        self.mine()  # warm any per-process memo so both captures compare only the listing itself
        with CaptureQueriesContext(connections["default"]) as one:
            self.mine()
        for number in range(2, 7):
            pay(f, f.treasurer, FeeObligation.objects.get(pk=own.pk), "10.00", f"OR-000{number}")
        with CaptureQueriesContext(connections["default"]) as six:
            self.assertEqual(len(self.mine()["results"][0]["payments"]), 6)
        self.assertEqual(len(six.captured_queries), len(one.captured_queries))


class OwnFeeAuthorizationTests(StudentFeesTestCase):
    def test_only_the_selected_student_context_with_the_exact_code_reads(self):
        f = self.f
        own = f.finish(f.w.student)
        receipt_id = pay(f, f.treasurer, own, "100.00", "OR-0001")["receipt"]["receipt_id"]
        for account, role, reason in ((f.treasurer, "Treasurer", "student_context_required"),
                                      (f.advisor, "SSG Advisor", "access_denied"),
                                      (f.w.admin, "Admin", "access_denied")):
            with self.subTest(account=account.school_id, role=role), self.assertRaises(FinanceDenied) as caught:
                self.mine(account, role)
            self.assertEqual(caught.exception.reason, reason)
        # A Treasurer's own Student context reads that Treasurer's own (empty) record, never the Treasurer views.
        self.assertEqual(self.mine(f.treasurer)["results"], [])
        deny = AccountPermission.objects.create(account=f.w.student, permission=f.perms[access.SELF_RECEIPTS_CODE],
                                                effect="Deny")
        self.assertEqual(len(self.mine()["results"]), 1)  # the list needs only the payments code
        with self.assertRaises(FinanceDenied):
            self.receipt(receipt_id)
        deny.delete()
        AccountPermission.objects.create(account=f.w.student, permission=f.perms[access.SELF_PAYMENTS_CODE],
                                         effect="Deny")
        with self.assertRaises(FinanceDenied):
            self.mine()
        self.assertEqual(self.receipt(receipt_id)["receipt_id"], receipt_id)  # the receipt needs only its own code
        for setting in ("WORKSPACE_FINANCE_STUDENT_FEES_ENABLED", "WORKSPACE_FINANCE_PAYMENTS_ENABLED",
                        "WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED"):
            with self.subTest(off=setting), override_settings(**{setting: False}), self.assertRaises(FinanceUnavailable):
                self.receipt(receipt_id)

    def test_session_hints_follow_the_switch_and_the_context(self):
        f = self.f
        with f.scope(f.w.student, "Student"):
            self.assertEqual(access.capabilities(f.w.student),
                             {"overview": False, "collection_settings": False, "enrolled_students": False,
                              "transactions": False, "record_payment": False, "expenses": False,
                              "record_expense": False, "revenue": False, "record_revenue": False,
                              "monitor_transactions": False, "my_fees": True, "my_receipts": True})
            with override_settings(WORKSPACE_FINANCE_STUDENT_FEES_ENABLED=False):
                self.assertEqual(access.capabilities(f.w.student), {})
        with f.scope(f.treasurer):
            hints = access.capabilities(f.treasurer)
        self.assertEqual((hints["my_fees"], hints["my_receipts"], hints["transactions"]), (False, False, True))

    def test_nothing_is_written(self):
        f = self.f
        own = f.finish(f.w.student)
        pay(f, f.treasurer, own, "100.00", "OR-0001")
        counts = (FeePayment.objects.count(), FeeReceipt.objects.count(), FeePaymentReversal.objects.count())
        obligation = FeeObligation.objects.values().get(pk=own.pk)
        self.mine()
        self.assertEqual((FeePayment.objects.count(), FeeReceipt.objects.count(), FeePaymentReversal.objects.count()),
                         counts)
        self.assertEqual(FeeObligation.objects.values().get(pk=own.pk), obligation)


class StudentFeesHTTPTests(StudentFeesTestCase):
    def client_as(self, account, role="Student"):
        return client_for(account, self.f.w.roles[role])

    def test_own_fee_and_receipt_over_http(self):
        f = self.f
        own, other, _ = f.enroll_all()
        add_signature(f.treasurer)
        mine = pay(f, f.treasurer, own, "100.00", "OR-0001", sign=True)
        foreign = pay(f, f.treasurer, other, "100.00", "OR-0002")
        client = self.client_as(f.w.student)
        listed = client.get(MY)
        self.assertEqual((listed.status_code, listed["Cache-Control"].count("no-store")), (200, 1))
        self.assertEqual(listed.json()["results"][0]["payments"][0]["reference"], mine["payment"]["reference"])
        self.assertEqual(client.get(MY, {"page": "1"}).status_code, 400)  # no query fields
        self.assertEqual(post(client, MY, {}).status_code, 405)  # read only (a CSRF-valid POST is still refused)
        path = f"{MY}receipts/{mine['receipt']['receipt_id']}/"
        self.assertEqual(client.get(path).json()["receipt_number"], "OR-0001")
        image = client.get(path + "signature/", HTTP_ACCEPT="image/png")  # what the browser sends
        self.assertEqual((image.status_code, image["Content-Type"], image["X-Content-Type-Options"],
                          image["Cache-Control"]), (200, "image/png", "nosniff", "no-store"))
        missing = client.get(f"{MY}receipts/{foreign['receipt']['receipt_id']}/")
        self.assertEqual((missing.status_code, missing.json()["error"]["code"]), (404, "not_found"))
        refused = client.get(f"{MY}receipts/{foreign['receipt']['receipt_id']}/signature/", HTTP_ACCEPT="image/png")
        self.assertEqual((refused.status_code, refused["Content-Type"], refused.json()["error"]["code"]),
                         (404, "application/json", "not_found"))
        session = client.get("/api/v1/auth/session/").json()["finance"]
        self.assertEqual((session["my_fees"], session["my_receipts"]), (True, True))
        treasurer = self.client_as(f.treasurer, "Treasurer")
        refused = treasurer.get(MY)
        self.assertEqual((refused.status_code, refused.json()["error"]["reason"]), (403, "student_context_required"))
        self.assertIn(Client().get(MY).status_code, (401, 403))
        with override_settings(WORKSPACE_FINANCE_STUDENT_FEES_ENABLED=False):
            self.assertEqual(client.get(MY).status_code, 503)
            self.assertEqual(client.get(path).status_code, 503)


@override_settings(**STUDENT_FEES)
class StudentFeesReadinessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = student_fees_world()

    def test_check_passes_with_canonical_bindings_and_names_each_gap(self):
        f = self.f
        self.assertEqual(activation_readiness.check("fin_student_fees"), [])
        RolePermission.objects.filter(role=f.w.roles["Student"], permission=f.perms[access.SELF_RECEIPTS_CODE]).delete()
        self.assertEqual(activation_readiness.check("fin_student_fees"),
                         ["finance.receipts.self.read is not actively bound to Student"])
