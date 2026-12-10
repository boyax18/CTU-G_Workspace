"""WF-07 FIN-03 cash payments and automatic receipts on disposable MySQL.

Synthetic accounts only (the FinanceWorld fixture of apps.finance.test_financial_operations), with the REAL
canonical v2.7 definition and Treasurer binding of finance.receipts.issue added (no catalogue change).

Run: python manage.py test apps.finance.test_cash_payments --settings=config.test_settings --noinput
"""

import hashlib
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.core.cache import cache
from django.db import IntegrityError, connections, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from apps.academic.lifecycle import CAMPUS_TZ
from apps.academic.test_academic_migration_0005 import migrate, migrate_latest, rows
from apps.academic.test_wf1101_http import TOKEN, post
from apps.academic.test_wf1101_lifecycle import deactivate, reactivate
from apps.academic.test_wf1101_periods import close
from apps.access_control import activation_readiness
from apps.access_control.catalogue.canonical import canonical_configuration
from apps.access_control.models import AccountPermission, Permission, RolePermission
from apps.clearance.models import DepartmentalAppointment, DepartmentalPosition
from apps.clearance.test_departmental_appointments import client_for
from apps.signatures.models import Signature
from apps.signatures.test_mt04_signatures import make_png

from . import access, operations, payments, settlement
from .access import FinanceConflict, FinanceDenied, FinanceInvalid, FinanceNotFound, FinanceUnavailable
from .models import FeeObligation, FeePayment, FeeReceipt, FinanceAuditLog
from .test_financial_operations import FIN, ROOT, TODAY, FinanceWorld

PAY = FIN | {"WORKSPACE_FINANCE_PAYMENTS_ENABLED": True}
TODAY_PATCHES = ("apps.finance.operations.campus_today", "apps.finance.payments.campus_today")


def provision_issue(f):
    canonical = canonical_configuration()
    code = access.ISSUE_CODE
    definition = next(p for p in canonical["permissions"] if p["permission_code"] == code)
    bound = {b["role_name"] for b in canonical["role_permissions"] if b["permission_code"] == code}
    assert bound == {"Treasurer"}, bound
    perm = Permission.objects.create(service=f.w.finance, **{
        key: definition[key] for key in ("permission_code", "permission_name", "module_name", "action_name",
                                         "description")})
    RolePermission.objects.create(role=f.w.roles["Treasurer"], permission=perm)
    f.perms[code] = perm
    return f


def payment_world(fee="300.00"):
    return provision_issue(FinanceWorld(fee=fee))


def balance(obligation):
    row = FeeObligation.objects.get(pk=obligation.pk)
    return f"{row.amount - row.paid_amount:.2f}"


def pay(f, account, obligation, amount, number, *, expected=None, key=None, sign=False, role="Treasurer"):
    with f.scope(account, role):
        return payments.record_cash_payment(
            actor=account, obligation_id=obligation.pk, amount=amount, receipt_number=number,
            expected_balance=balance(obligation) if expected is None else expected,
            idempotency_key=key or str(uuid.uuid4()), sign_receipt=sign)


def add_signature(account, *, width=300):
    """A synthetic active signature version; an earlier active version is deactivated first."""
    data = make_png(width=width)
    current = Signature.objects.filter(account=account, is_active=True).first()
    version = 1
    if current is not None:
        Signature.objects.filter(pk=current.pk).update(is_active=False, active_slot=None, deactivated_at=timezone.now())
        version = current.version + 1
    return Signature.objects.create(account=account, version=version, image=data, sha256=hashlib.sha256(data).hexdigest(),
                                    byte_size=len(data), width=width, height=100, source="drawn", is_active=True,
                                    active_slot=1)


@override_settings(**PAY)
class PaymentTestCase(TestCase):
    FEE = "300.00"

    @classmethod
    def setUpTestData(cls):
        cls.f = payment_world(cls.FEE)

    def setUp(self):
        cache.clear()
        for target in TODAY_PATCHES:
            today = patch(target, return_value=TODAY)
            today.start()
            self.addCleanup(today.stop)


class ReceiptTextTests(TestCase):
    def test_amount_in_words_is_exact_for_pesos_and_centavos(self):
        cases = {"100.00": "One Hundred Pesos Only", "200.00": "Two Hundred Pesos Only", "1.00": "One Peso Only",
                 "250.50": "Two Hundred Fifty Pesos and Fifty Centavos Only", "0.01": "One Centavo Only",
                 "1500.75": "One Thousand Five Hundred Pesos and Seventy Five Centavos Only",
                 "100000.00": "One Hundred Thousand Pesos Only", "21.21": "Twenty One Pesos and Twenty One Centavos Only",
                 "0.00": "Zero Pesos Only"}
        for amount, words in cases.items():
            with self.subTest(amount=amount):
                self.assertEqual(payments.amount_in_words(Decimal(amount)), words)

    def test_receipt_number_is_entered_validated_and_kept_as_entered(self):
        for raw, kept in (("0001", "0001"), ("OR-2026-001", "OR-2026-001"), (" or-07 ", "or-07"), ("A1/B2.C3", "A1/B2.C3"),
                          ("9" * 50, "9" * 50)):
            with self.subTest(raw=raw):
                self.assertEqual(payments.parse_receipt_number(raw), (kept, kept.upper()))
        for raw, code in ((None, "required"), ("", "required"), ("   ", "required"), (7, "invalid"), ("9" * 51, "invalid"),
                          ("OR 001", "invalid"), ("-001", "invalid"), ("001-", "invalid"), ("OR--1", "invalid"),
                          ("№1", "invalid"), ("<b>1</b>", "invalid"), ("1\u0000", "invalid")):
            with self.subTest(raw=raw), self.assertRaises(FinanceInvalid) as caught:
                payments.parse_receipt_number(raw)
            self.assertEqual(caught.exception.fields, {"receipt_number": code})

    def test_amounts_are_exact_positive_decimal_strings(self):
        self.assertEqual(payments.parse_amount("100", "amount"), Decimal("100.00"))
        self.assertEqual(payments.parse_amount("0.5", "amount"), Decimal("0.50"))
        for bad in ("0", "0.00", "-1", "1.005", "1e2", "01", "100000.01", 100, 100.0, " 1", "1,000", "", None):
            with self.subTest(bad=bad), self.assertRaises(FinanceInvalid):
                payments.parse_amount(bad, "amount")
        self.assertEqual(payments.parse_amount("0.00", "expected_balance", allow_zero=True), Decimal("0.00"))


class RecordPaymentTests(PaymentTestCase):
    def test_partial_then_final_payment_issue_individual_receipts(self):
        """The approved ₱300 example: ₱100 (Partial), then ₱200 (Paid); the first receipt never changes."""
        f = self.f
        obligation = f.finish(f.w.student)
        first = pay(f, f.treasurer, obligation, "100.00", "0001")
        self.assertFalse(first["replayed"])
        self.assertEqual(first["obligation"]["status"], "Partial")
        content = first["receipt"]["content"]
        self.assertEqual({k: content[k] for k in ("receipt_number", "name", "id_number", "course_year_section",
                                                   "school_year_semester", "amount", "amount_in_words", "status",
                                                   "received_by", "signed")},
                         {"receipt_number": "0001", "name": "DELA CRUZ, MARIA", "id_number": f.w.student.school_id,
                          "course_year_section": "BSIT - 1A", "school_year_semester": "2026–2027 - 1st Semester",
                          "amount": "100.00", "amount_in_words": "One Hundred Pesos Only", "status": "Partial",
                          "received_by": "TESSA TREASURER", "signed": False})
        payment = FeePayment.objects.get()
        self.assertEqual(content["date"], payment.recorded_at.astimezone(CAMPUS_TZ).date().isoformat())
        frozen = FeeReceipt.objects.get().content

        second = pay(f, f.treasurer, obligation, "200.00", "0002")
        self.assertEqual(second["receipt"]["content"]["status"], "Paid")
        self.assertEqual(second["receipt"]["content"]["amount"], "200.00")
        row = FeeObligation.objects.get(pk=obligation.pk)
        self.assertEqual((row.status, row.paid_amount), ("Paid", Decimal("300.00")))
        self.assertEqual(row.settled_at, FeePayment.objects.get(sequence=2).recorded_at)
        self.assertEqual(FeeReceipt.objects.get(receipt_number="0001").content, frozen)
        self.assertEqual(list(FeePayment.objects.order_by("sequence").values_list("balance_before", "amount", "balance_after")),
                         [(Decimal("300.00"), Decimal("100.00"), Decimal("200.00")),
                          (Decimal("200.00"), Decimal("200.00"), Decimal("0.00"))])
        self.assertEqual(FinanceAuditLog.objects.filter(action="finance.payment.record").count(), 2)
        for receipt in FeeReceipt.objects.all():
            self.assertEqual(payments.digest(receipt.content), receipt.content_sha256)
        with self.assertRaises(FinanceConflict) as caught:
            pay(f, f.treasurer, obligation, "1.00", "0003", expected="0.00")
        self.assertEqual(caught.exception.reason, "already_settled")

    def test_multiple_treasurers_are_each_attributed(self):
        f = self.f
        obligation = f.finish(f.w.student)
        pay(f, f.treasurer, obligation, "100.00", "T1-001")
        pay(f, f.treasurer2, obligation, "200.00", "T2-001")
        received = dict(FeeReceipt.objects.values_list("receipt_number", "content__received_by"))
        self.assertEqual(received, {"T1-001": "TESSA TREASURER", "T2-001": "TOMAS TREASURER"})
        self.assertEqual(list(FeePayment.objects.order_by("sequence").values_list("processed_by_id", "acting_role_id")),
                         [(f.treasurer.pk, f.w.roles["Treasurer"].pk), (f.treasurer2.pk, f.w.roles["Treasurer"].pk)])
        self.assertEqual(list(FeeReceipt.objects.order_by("pk").values_list("issued_by_id", flat=True)),
                         [f.treasurer.pk, f.treasurer2.pk])

    def test_retry_returns_the_original_and_a_reused_key_is_refused(self):
        f = self.f
        obligation = f.finish(f.w.student)
        key = str(uuid.uuid4())
        first = pay(f, f.treasurer, obligation, "100.00", "0001", key=key)
        again = pay(f, f.treasurer, obligation, "100.00", "0001", key=key, expected="300.00")
        self.assertTrue(again["replayed"])
        self.assertEqual(again["receipt"], first["receipt"])
        self.assertEqual((FeePayment.objects.count(), FeeReceipt.objects.count()), (1, 1))
        for change in ({"amount": "50.00"}, {"number": "0009"}):
            with self.subTest(change=change), self.assertRaises(FinanceConflict) as caught:
                pay(f, f.treasurer, obligation, change.get("amount", "100.00"), change.get("number", "0001"), key=key)
            self.assertEqual(caught.exception.reason, "idempotency_conflict")
        with self.assertRaises(FinanceConflict):  # another Treasurer cannot replay someone else's confirmation
            pay(f, f.treasurer2, obligation, "100.00", "0001", key=key)
        self.assertEqual(FeePayment.objects.count(), 1)

    def test_duplicate_receipt_numbers_are_refused_case_insensitively(self):
        f = self.f
        first, second = f.finish(f.w.student), f.finish(f.w.student2, section="1-B")
        pay(f, f.treasurer, first, "100.00", "OR-2026-001")
        for number in ("OR-2026-001", "or-2026-001"):
            with self.subTest(number=number), self.assertRaises(FinanceConflict) as caught:
                pay(f, f.treasurer2, second, "100.00", number)
            self.assertEqual(caught.exception.reason, "receipt_number_taken")
        self.assertEqual((FeePayment.objects.count(), FeeReceipt.objects.count()), (1, 1))
        self.assertEqual(FeeObligation.objects.get(pk=second.pk).status, "Unpaid")
        kept = pay(f, f.treasurer2, second, "100.00", "00042")
        self.assertEqual(kept["receipt"]["receipt_number"], "00042")
        with self.assertRaises(IntegrityError), transaction.atomic():  # the database key is the last guard
            FeeReceipt.objects.create(payment=FeePayment.objects.get(receipt__receipt_number="00042"),
                                      receipt_number="X", receipt_number_key="OR-2026-001", issued_by=f.treasurer,
                                      content={}, content_sha256="0" * 64)

    def test_overpayment_stale_balance_and_invalid_inputs_change_nothing(self):
        f = self.f
        obligation = f.finish(f.w.student)
        with self.assertRaises(FinanceInvalid) as caught:
            pay(f, f.treasurer, obligation, "300.01", "0001")
        self.assertEqual(caught.exception.fields, {"amount": "exceeds_balance"})
        with self.assertRaises(FinanceConflict) as caught:
            pay(f, f.treasurer, obligation, "100.00", "0001", expected="250.00")
        self.assertEqual(caught.exception.reason, "balance_changed")
        bad_calls = (dict(obligation_id=0), dict(obligation_id="1"), dict(obligation_id=999999), dict(sign_receipt="yes"),
                     dict(idempotency_key="not-a-key"), dict(expected_balance=300), dict(receipt_number=""))
        for bad in bad_calls:
            arguments = dict(actor=f.treasurer, obligation_id=obligation.pk, amount="100.00", receipt_number="0001",
                             expected_balance="300.00", idempotency_key=str(uuid.uuid4()), sign_receipt=False) | bad
            with self.subTest(bad=bad), f.scope(f.treasurer), self.assertRaises(FinanceInvalid):
                payments.record_cash_payment(**arguments)
        self.assertFalse(FeePayment.objects.exists())
        self.assertEqual(FeeObligation.objects.get(pk=obligation.pk).status, "Unpaid")

    def test_period_states(self):
        f = self.f
        obligation = f.finish(f.w.student)
        with patch("apps.finance.operations.campus_today", return_value=TODAY.replace(month=8, day=1)):
            with self.assertRaises(FinanceConflict) as caught:
                pay(f, f.treasurer, obligation, "100.00", "0001")
        self.assertEqual((caught.exception.reason, caught.exception.details), ("collection_not_open", {"state": "scheduled"}))
        with f.admin_scope():
            deactivate(f.w.admin, f.semester_id)  # Deactivated (reversible pause): outstanding fees stay collectible
        result = pay(f, f.treasurer, obligation, "100.00", "0001")
        self.assertEqual(result["obligation"]["status"], "Partial")
        with f.admin_scope():
            reactivate(f.w.admin, f.semester_id)
        f.close()  # Closed: outstanding fees stay collectible
        result = pay(f, f.treasurer, obligation, "100.00", "0002")
        self.assertEqual(result["obligation"]["paid"], "200.00")
        with f.admin_scope():
            close(f.w.admin, f.semester_id, archive=True)
        with self.assertRaises(FinanceConflict) as caught:
            pay(f, f.treasurer, obligation, "100.00", "0003")
        self.assertEqual(caught.exception.reason, "period_archived")
        self.assertEqual(FeePayment.objects.count(), 2)


class ZeroFeePaymentTests(PaymentTestCase):
    FEE = "0.00"

    def test_zero_fee_accepts_no_payment_and_no_receipt_is_fabricated(self):
        f = self.f
        obligation = f.finish(f.w.student)
        self.assertEqual(FeeObligation.objects.get(pk=obligation.pk).status, "Paid")
        with self.assertRaises(FinanceConflict) as caught:
            pay(f, f.treasurer, obligation, "0.01", "0001", expected="0.00")
        self.assertEqual(caught.exception.reason, "already_settled")
        self.assertEqual((FeePayment.objects.count(), FeeReceipt.objects.count()), (0, 0))
        with f.scope(f.treasurer):
            detail = operations.obligation_detail(actor=f.treasurer, obligation_id=obligation.pk)
        self.assertTrue(detail["settled_without_payment"])
        self.assertEqual(detail["payment_history"], {"status": "available", "results": []})
        evidence = settlement.settlement_evidence(obligation.pk)
        self.assertEqual((evidence["settled"], evidence["zero_fee"], evidence["valid_payments"]), (True, True, []))
        self.assertEqual(evidence["treasurer"]["rule"], settlement.DEFAULT_TREASURER)


class AuthorizationTests(PaymentTestCase):
    def test_only_an_eligible_treasurer_context_with_both_codes_records(self):
        f = self.f
        obligation = f.finish(f.w.student)
        for account, role, reason in ((f.advisor, "SSG Advisor", "access_denied"), (f.treasurer, "Student", "treasurer_context_required"),
                                      (f.w.admin, "Admin", "access_denied"), (f.w.student, "Student", "access_denied")):
            with self.subTest(account=account.school_id, role=role), self.assertRaises(FinanceDenied) as caught:
                pay(f, account, obligation, "100.00", "0001", role=role)
            self.assertEqual(caught.exception.reason, reason)
        for code in (access.RECORD_CODE, access.ISSUE_CODE):
            deny = AccountPermission.objects.create(account=f.treasurer, permission=f.perms[code], effect="Deny")
            with self.subTest(code=code), self.assertRaises(FinanceDenied):
                pay(f, f.treasurer, obligation, "100.00", "0001")
            deny.delete()
        with override_settings(WORKSPACE_FINANCE_PAYMENTS_ENABLED=False), self.assertRaises(FinanceUnavailable):
            pay(f, f.treasurer, obligation, "100.00", "0001")
        with override_settings(WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED=False), self.assertRaises(FinanceUnavailable):
            pay(f, f.treasurer, obligation, "100.00", "0001")
        self.assertFalse(FeePayment.objects.exists())

    def test_receipt_reads_require_the_treasurer_read_code(self):
        f = self.f
        obligation = f.finish(f.w.student)
        receipt_id = pay(f, f.treasurer, obligation, "100.00", "0001")["receipt"]["receipt_id"]
        with f.scope(f.treasurer2):  # any eligible Treasurer may reprint a school organizational-fee receipt
            self.assertEqual(payments.receipt_detail(actor=f.treasurer2, receipt_id=receipt_id)["receipt_number"], "0001")
        for account, role in ((f.advisor, "SSG Advisor"), (f.w.student, "Student"), (f.w.admin, "Admin")):
            with self.subTest(account=account.school_id), f.scope(account, role), self.assertRaises(FinanceDenied):
                payments.receipt_detail(actor=account, receipt_id=receipt_id)
        deny = AccountPermission.objects.create(account=f.treasurer2, permission=f.perms[access.READ_CODE], effect="Deny")
        with f.scope(f.treasurer2), self.assertRaises(FinanceDenied):
            payments.receipt_detail(actor=f.treasurer2, receipt_id=receipt_id)
        deny.delete()
        with f.scope(f.treasurer), self.assertRaises(FinanceNotFound):
            payments.receipt_detail(actor=f.treasurer, receipt_id=receipt_id + 1000)

    def test_tampered_receipt_evidence_is_refused(self):
        f = self.f
        obligation = f.finish(f.w.student)
        receipt_id = pay(f, f.treasurer, obligation, "100.00", "0001")["receipt"]["receipt_id"]
        FeeReceipt.objects.filter(pk=receipt_id).update(content={**FeeReceipt.objects.get(pk=receipt_id).content,
                                                                 "amount": "300.00"})
        with f.scope(f.treasurer), self.assertRaises(FinanceUnavailable):
            payments.receipt_detail(actor=f.treasurer, receipt_id=receipt_id)

    def test_posted_evidence_is_append_only(self):
        f = self.f
        pay(f, f.treasurer, f.finish(f.w.student), "100.00", "0001")
        for row in (FeePayment.objects.get(), FeeReceipt.objects.get()):
            with self.subTest(model=type(row).__name__):
                with self.assertRaises(RuntimeError):
                    row.save()
                with self.assertRaises(RuntimeError):
                    row.delete()


class SignatureTests(PaymentTestCase):
    def test_signed_only_when_authorized_for_that_receipt_and_history_is_preserved(self):
        f = self.f
        obligation = f.finish(f.w.student)
        unsigned = pay(f, f.treasurer, obligation, "50.00", "0001", sign=True)  # no signature yet: still recorded
        self.assertEqual(unsigned["signature"], {"requested": True, "applied": False})
        self.assertEqual(unsigned["receipt"]["signature"], {"status": "unsigned"})
        first = add_signature(f.treasurer)
        declined = pay(f, f.treasurer, obligation, "50.00", "0002", sign=False)
        self.assertEqual(declined["receipt"]["signature"], {"status": "unsigned"})
        signed = pay(f, f.treasurer, obligation, "50.00", "0003", sign=True)
        self.assertEqual(signed["receipt"]["signature"], {"status": "signed"})
        self.assertTrue(signed["receipt"]["content"]["signed"])
        replacement = add_signature(f.treasurer, width=320)
        later = pay(f, f.treasurer, obligation, "50.00", "0004", sign=True)
        with f.scope(f.treasurer2):
            old_bytes, old_digest = payments.receipt_signature(actor=f.treasurer2, receipt_id=signed["receipt"]["receipt_id"])
            new_bytes, _ = payments.receipt_signature(actor=f.treasurer2, receipt_id=later["receipt"]["receipt_id"])
            with self.assertRaises(FinanceNotFound):
                payments.receipt_signature(actor=f.treasurer2, receipt_id=declined["receipt"]["receipt_id"])
        self.assertEqual((old_bytes, old_digest), (bytes(first.image), first.sha256))
        self.assertEqual(new_bytes, bytes(replacement.image))
        self.assertNotEqual(old_bytes, new_bytes)
        self.assertEqual(FeeReceipt.objects.get(receipt_number="0003").signature_id, first.pk)
        Signature.objects.filter(pk=first.pk).update(sha256="f" * 64)  # evidence mismatch is never served
        with f.scope(f.treasurer), self.assertRaises(FinanceUnavailable):
            payments.receipt_signature(actor=f.treasurer, receipt_id=signed["receipt"]["receipt_id"])

    def test_record_action_reports_signature_availability(self):
        f = self.f
        f.finish(f.w.student)
        with f.scope(f.treasurer):
            page = operations.enrolled_students(actor=f.treasurer, semester_id=f.semester_id)
        self.assertEqual(page["actions"]["record_payment"], {"status": "available", "can_sign": False})
        add_signature(f.treasurer)
        with f.scope(f.treasurer):
            page = operations.enrolled_students(actor=f.treasurer, semester_id=f.semester_id)
        self.assertEqual(page["actions"]["record_payment"], {"status": "available", "can_sign": True})
        with override_settings(WORKSPACE_FINANCE_PAYMENTS_ENABLED=False), f.scope(f.treasurer):
            page = operations.enrolled_students(actor=f.treasurer, semester_id=f.semester_id)
        self.assertEqual(page["actions"]["record_payment"], {"status": "unavailable", "dependency": "FIN-03"})


class IntegrationTests(PaymentTestCase):
    def test_overview_students_history_and_transactions_use_the_ledger(self):
        f = self.f
        first, second, _ = f.enroll_all()
        pay(f, f.treasurer, first, "300.00", "0001")
        pay(f, f.treasurer2, second, "100.00", "0002")
        day = FeePayment.objects.first().recorded_at.astimezone(CAMPUS_TZ).date()
        with f.scope(f.treasurer):
            data = operations.overview(actor=f.treasurer, semester_id=f.semester_id,
                                       date_from=(day - timedelta(days=1)).isoformat(), date_to=day.isoformat())
        self.assertEqual({k: data["position"][k] for k in ("total_obligations", "collected", "outstanding", "paid_count",
                                                            "partial_count", "unpaid_count", "collection_progress_percent")},
                         {"total_obligations": "900.00", "collected": "400.00", "outstanding": "500.00", "paid_count": 1,
                          "partial_count": 1, "unpaid_count": 1, "collection_progress_percent": "44.44"})
        self.assertEqual(data["position"]["payment_recording"], {"status": "available"})
        self.assertEqual(data["activity"]["organizational_fees_collected"], {"status": "available", "amount": "400.00", "count": 2})
        self.assertEqual(data["activity"]["net_cash_inflow"]["dependency"], "FIN-04/FIN-05")
        self.assertEqual(data["activity"]["expenses"]["status"], "unavailable")
        self.assertEqual(data["charts"]["daily_collections"]["days"],
                         [{"date": (day - timedelta(days=1)).isoformat(), "amount": "0.00", "count": 0},
                          {"date": day.isoformat(), "amount": "400.00", "count": 2}])
        with f.scope(f.advisor, "SSG Advisor"):  # aggregate monitoring sees totals, never payer rows
            monitor = operations.overview(actor=f.advisor, semester_id=f.semester_id)
        self.assertEqual(monitor["position"]["collected"], "400.00")
        self.assertNotIn("results", monitor["charts"]["daily_collections"])
        with f.scope(f.treasurer):
            page = operations.enrolled_students(actor=f.treasurer, semester_id=f.semester_id, status="partial")
            detail = operations.obligation_detail(actor=f.treasurer, obligation_id=second.pk)
            listed = payments.transactions(actor=f.treasurer, semester_id=f.semester_id)
            found = payments.transactions(actor=f.treasurer, semester_id=f.semester_id, q="0002")
        self.assertEqual([(r["student"]["ctug_id"], r["paid"], r["balance"]) for r in page["results"]],
                         [(f.w.student2.school_id, "100.00", "200.00")])
        history = detail["payment_history"]["results"]
        self.assertEqual([(h["amount"], h["status_after"], h["receipt"]["receipt_number"], h["processed_by"]["ctug_id"])
                          for h in history], [("100.00", "Partial", "0002", f.treasurer2.school_id)])
        self.assertEqual((listed["total"], listed["total_amount"]), (2, "400.00"))
        self.assertEqual([r["receipt"]["receipt_number"] for r in found["results"]], ["0002"])
        with f.scope(f.advisor, "SSG Advisor"), self.assertRaises(FinanceDenied):
            payments.transactions(actor=f.advisor, semester_id=f.semester_id)

    def test_switch_off_keeps_the_fin01_fin02_shapes(self):
        f = self.f
        first = f.finish(f.w.student)
        pay(f, f.treasurer, first, "100.00", "0001")
        with override_settings(WORKSPACE_FINANCE_PAYMENTS_ENABLED=False), f.scope(f.treasurer):
            data = operations.overview(actor=f.treasurer, semester_id=f.semester_id)
            detail = operations.obligation_detail(actor=f.treasurer, obligation_id=first.pk)
            hints = access.capabilities(f.treasurer)
        self.assertEqual(data["activity"]["organizational_fees_collected"]["status"], "unavailable")
        self.assertEqual(data["charts"]["daily_collections"], {"status": "unavailable", "dependency": "FIN-03"})
        self.assertEqual(detail["payment_history"], {"status": "unavailable", "dependency": "FIN-03"})
        self.assertEqual(hints, {"overview": True, "collection_settings": True, "enrolled_students": True})
        with f.scope(f.treasurer):
            self.assertEqual(access.capabilities(f.treasurer), {"overview": True, "collection_settings": True,
                                                                "enrolled_students": True, "transactions": True,
                                                                "record_payment": True})

    def test_settlement_evidence_names_the_treasurer_by_the_approved_rule(self):
        f = self.f
        single, several, unpaid = f.enroll_all()
        pay(f, f.treasurer2, single, "300.00", "S-1")
        pay(f, f.treasurer, several, "100.00", "M-1")
        pay(f, f.treasurer, several, "200.00", "M-2")
        evidence = settlement.settlement_evidence(single.pk)
        self.assertEqual((evidence["settled"], evidence["consistent"], evidence["treasurer"]["rule"],
                          evidence["treasurer"]["account_id"]), (True, True, settlement.PROCESSING_TREASURER, f.treasurer2.pk))
        self.assertEqual(settlement.settlement_evidence(several.pk)["treasurer"],
                         {"rule": settlement.DEFAULT_TREASURER, "account_id": None, "appointment_id": None})
        appointment = DepartmentalAppointment.objects.create(
            semester_id=f.semester_id, position=DepartmentalPosition.DEFAULT_TREASURER, account=f.treasurer2,
            appointed_by=f.technical, appointed_role=f.w.roles["Admin"])
        self.assertEqual(settlement.settlement_evidence(several.pk)["treasurer"],
                         {"rule": settlement.DEFAULT_TREASURER, "account_id": f.treasurer2.pk,
                          "appointment_id": appointment.pk})
        self.assertIsNone(settlement.settlement_evidence(unpaid.pk)["treasurer"])
        self.assertFalse(settlement.settlement_evidence(unpaid.pk)["settled"])


class PaymentHTTPTests(PaymentTestCase):
    def client_as(self, account, role="Treasurer"):
        return client_for(account, self.f.w.roles[role])

    def body(self, obligation, **changes):
        return {"obligation_id": obligation.pk, "amount": "100.00", "receipt_number": "0001", "expected_balance": "300.00",
                "idempotency_key": str(uuid.uuid4()), "sign_receipt": False} | changes

    def test_record_replay_strict_inputs_and_receipt_reads(self):
        f = self.f
        obligation = f.finish(f.w.student)
        client = self.client_as(f.treasurer)
        path = f"{ROOT}payments/"
        body = self.body(obligation)
        self.assertEqual(post(client, path, body, csrf=False).status_code, 403)
        self.assertFalse(FeePayment.objects.exists())
        created = post(client, path, body)
        self.assertEqual(created.status_code, 201)
        self.assertIn("no-store", created["Cache-Control"])
        replay = post(client, path, body)
        self.assertEqual((replay.status_code, replay.json()["replayed"]), (200, True))
        self.assertEqual(replay.json()["receipt"], created.json()["receipt"])
        taken = post(client, path, self.body(obligation, expected_balance="200.00", receipt_number="0001"))
        self.assertEqual((taken.status_code, taken.json()["error"]["reason"]), (409, "receipt_number_taken"))
        over = post(client, path, self.body(obligation, expected_balance="200.00", amount="250.00", receipt_number="0002"))
        self.assertEqual(over.status_code, 400)
        self.assertEqual(over.json()["error"]["codes"], {"amount": "exceeds_balance"})
        self.assertIn("Overpayment", over.json()["error"]["fields"]["amount"][0])
        missing = post(client, path, self.body(obligation, receipt_number="  "))
        self.assertEqual(missing.json()["error"]["fields"], {"receipt_number": ["Enter the receipt code or number."]})
        for bad in ({**body, "extra": 1}, {k: v for k, v in body.items() if k != "sign_receipt"}, [], "x"):
            with self.subTest(bad=bad):
                self.assertEqual(post(client, path, bad).status_code, 400)
        self.assertEqual(FeePayment.objects.count(), 1)
        receipt_id = created.json()["receipt"]["receipt_id"]
        detail = client.get(f"{ROOT}receipts/{receipt_id}/")
        self.assertEqual((detail.status_code, detail.json()["content"]["status"]), (200, "Partial"))
        self.assertEqual(client.get(f"{ROOT}receipts/{receipt_id}/signature/").status_code, 404)
        self.assertEqual(client.get(f"{ROOT}receipts/{receipt_id}/", {"x": "1"}).status_code, 400)
        self.assertEqual(client.get(f"{ROOT}transactions/{f.semester_id}/", {"q": "0001"}).json()["total"], 1)
        self.assertEqual(client.put(path, HTTP_X_CSRFTOKEN=TOKEN).status_code, 405)
        self.assertEqual(client.get(path).status_code, 405)

    def test_signature_image_response_and_refusals(self):
        f = self.f
        obligation = f.finish(f.w.student)
        signature = add_signature(f.treasurer)
        client = self.client_as(f.treasurer)
        receipt_id = post(client, f"{ROOT}payments/", self.body(obligation, sign_receipt=True)).json()["receipt"]["receipt_id"]
        image = client.get(f"{ROOT}receipts/{receipt_id}/signature/", HTTP_ACCEPT="image/png")  # what the browser sends
        self.assertEqual((image.status_code, image["Content-Type"], image.content), (200, "image/png", bytes(signature.image)))
        for header, value in (("X-Content-Type-Options", "nosniff"), ("Cross-Origin-Resource-Policy", "same-origin"),
                              ("Cache-Control", "no-store")):
            self.assertEqual(image[header], value)
        self.assertIn("default-src 'none'", image["Content-Security-Policy"])
        advisor = self.client_as(f.advisor, "SSG Advisor")
        student = self.client_as(f.w.student, "Student")
        for other in (advisor, student, Client()):
            with self.subTest(client=other):
                self.assertIn(other.get(f"{ROOT}receipts/{receipt_id}/signature/").status_code, (401, 403))
                self.assertIn(other.get(f"{ROOT}receipts/{receipt_id}/").status_code, (401, 403))
        self.assertEqual(post(advisor, f"{ROOT}payments/", self.body(obligation, expected_balance="200.00",
                                                                     receipt_number="0002")).status_code, 403)

    def test_switch_off_answers_503_and_session_hints(self):
        f = self.f
        client = self.client_as(f.treasurer)
        session = client.get("/api/v1/auth/session/").json()
        self.assertEqual(session["finance"], {"overview": True, "collection_settings": True, "enrolled_students": True,
                                              "transactions": True, "record_payment": True})
        with override_settings(WORKSPACE_FINANCE_PAYMENTS_ENABLED=False):
            for path in (f"transactions/{f.semester_id}/", "receipts/1/", "receipts/1/signature/"):
                with self.subTest(path=path):
                    self.assertEqual(client.get(ROOT + path).status_code, 503)
            self.assertEqual(post(client, f"{ROOT}payments/", {}).status_code, 503)


@override_settings(**PAY)
class PaymentConcurrencyTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        self.f = payment_world()

    def race(self, calls):
        barrier = Barrier(len(calls))

        def run(call):
            account, obligation, amount, number, key = call
            try:
                with self.f.scope(account):
                    barrier.wait(timeout=10)
                    result = payments.record_cash_payment(
                        actor=account, obligation_id=obligation.pk, amount=amount, receipt_number=number,
                        expected_balance="300.00", idempotency_key=key, sign_receipt=False)
                return "replayed" if result["replayed"] else "recorded"
            except FinanceConflict as exc:
                return exc.reason
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            return list(pool.map(run, calls, timeout=60))

    def test_two_treasurers_paying_the_same_balance_post_once(self):
        f = self.f
        obligation = f.finish(f.w.student)
        results = self.race([(f.treasurer, obligation, "300.00", "C-1", str(uuid.uuid4())),
                             (f.treasurer2, obligation, "300.00", "C-2", str(uuid.uuid4()))])
        self.assertEqual(results.count("recorded"), 1, results)
        self.assertTrue(set(results) - {"recorded"} <= {"balance_changed", "already_settled"}, results)
        row = FeeObligation.objects.get(pk=obligation.pk)
        self.assertEqual((row.status, row.paid_amount, FeePayment.objects.count(), FeeReceipt.objects.count()),
                         ("Paid", Decimal("300.00"), 1, 1))

    def test_identical_retries_post_once(self):
        f = self.f
        obligation = f.finish(f.w.student)
        key = str(uuid.uuid4())
        results = self.race([(f.treasurer, obligation, "100.00", "R-1", key)] * 2)
        self.assertCountEqual(results, ["recorded", "replayed"])
        self.assertEqual((FeePayment.objects.count(), FeeReceipt.objects.count()), (1, 1))
        self.assertEqual(FeeObligation.objects.get(pk=obligation.pk).paid_amount, Decimal("100.00"))

    def test_one_receipt_number_is_issued_once_across_students(self):
        f = self.f
        first, second = f.finish(f.w.student), f.finish(f.w.student2, section="1-B")
        results = self.race([(f.treasurer, first, "100.00", "DUP-1", str(uuid.uuid4())),
                             (f.treasurer2, second, "100.00", "dup-1", str(uuid.uuid4()))])
        self.assertCountEqual(results, ["recorded", "receipt_number_taken"])
        self.assertEqual((FeePayment.objects.count(), FeeReceipt.objects.count()), (1, 1))
        self.assertEqual(sorted(FeeObligation.objects.filter(pk__in=[first.pk, second.pk]).values_list("status", flat=True)),
                         ["Partial", "Unpaid"])


@override_settings(**PAY)
class FinanceMigration0004Tests(TransactionTestCase):
    BASELINE = [("finance", "0003_collection_settings_settlement")]

    def setUp(self):
        cache.clear()
        self.addCleanup(migrate_latest)
        self.f = payment_world()
        self.first, self.second, _ = self.f.enroll_all()

    def tables(self):
        return {row[0] for row in rows("SHOW TABLES")}

    def test_populated_upgrade_is_additive_and_empty_rollback_is_clean(self):
        before = rows("SELECT * FROM finance_fee_obligations ORDER BY obligation_id")
        migrate(self.BASELINE)
        self.assertFalse({"finance_fee_payments", "finance_fee_receipts"} & self.tables())
        self.assertEqual(rows("SELECT * FROM finance_fee_obligations ORDER BY obligation_id"), before)
        migrate_latest()
        self.assertLessEqual({"finance_fee_payments", "finance_fee_receipts"}, self.tables())
        self.assertEqual(rows("SELECT * FROM finance_fee_obligations ORDER BY obligation_id"), before)

    def test_rollback_is_refused_before_any_change_once_payments_exist(self):
        with patch("apps.finance.operations.campus_today", return_value=TODAY):
            pay(self.f, self.f.treasurer, self.first, "100.00", "M-1")
        with self.assertRaisesMessage(RuntimeError, "rollback refused"):
            migrate(self.BASELINE)
        self.assertLessEqual({"finance_fee_payments", "finance_fee_receipts"}, self.tables())
        self.assertEqual((FeePayment.objects.count(), FeeReceipt.objects.count()), (1, 1))


@override_settings(**PAY)
class CashPaymentReadinessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = payment_world()

    def test_check_passes_with_canonical_bindings_and_names_each_gap(self):
        self.assertEqual(activation_readiness.check("fin_cash_payments"), [])
        RolePermission.objects.filter(role=self.f.w.roles["Treasurer"], permission=self.f.perms[access.ISSUE_CODE]).delete()
        self.assertEqual(activation_readiness.check("fin_cash_payments"),
                         ["finance.receipts.issue is not actively bound to Treasurer"])
