"""WF-07 FIN-03 cash payments and automatic receipts (eligible Treasurer context; default-off).

Workflow: search student -> select obligation -> review balance -> enter cash amount -> enter receipt number ->
confirm -> record payment -> update settlement -> generate receipt. ``record_cash_payment`` does the last three in
ONE durable MySQL transaction:

1. lock shared services, the permission rows and the actor's account, then re-authorize
   (``finance.payments.record`` and ``finance.receipts.issue``, selected Treasurer context, Explicit Deny wins);
2. return the earlier result for a repeated ``idempotency_key`` (the same confirmation retried), and refuse a key
   reused for different details;
3. lock the semester, then the obligation; refuse Archived periods, periods not open for collection, settled
   obligations, a balance different from the one the Treasurer reviewed, overpayment and a receipt number already
   issued (case-insensitive, across all receipts: the original SSG Finance ``uq_receipt_number`` scope);
4. append the payment, update the obligation's settlement projection, re-sum the ledger and refuse a mismatch,
   append the receipt with its immutable printed snapshot, and write the finance audit entry.

UNIQUE keys on the idempotency key, the receipt number key, the reference and (obligation, sequence), and the
CHECK constraints on balances and settlement, are the database-level guards when two requests race.

Receipt numbers are entered by the Treasurer; nothing here generates, suggests or pre-fills one. The format
check is technical only (see ``RECEIPT_NUMBER``); no institutional numbering policy is assumed.

A receipt is signed only when the processing Treasurer explicitly asks for it on that receipt and has an active
signature at that moment; the exact version and its SHA-256 are stored, so a later replacement never changes
the receipt. A missing or declined signature leaves the receipt unsigned with the printed name and line; it never
blocks or invalidates the payment. Clearance-signing approval is never reused here.

An approved ₱0.00 fee is settled at creation and accepts no payment, so no payment or receipt is fabricated.

FIN-06: a reversed payment stays in the ledger with its receipt, but no longer counts: every valid total, the ledger
re-sum, collections and settlement evidence use ``valid_payments`` (no reversal). A corrected payment is an ordinary
FIN-03 payment with a new, manually entered receipt number that also names the reversal it replaces
(``corrects_reversal_id``, same obligation, at most one replacement per reversal). Student receipt access is FIN-07.
"""

import hashlib
import json
import re
import secrets
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ObjectDoesNotExist
from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction
from django.db.models import Count, Q, Sum

from apps.academic.lifecycle import CAMPUS_TZ, campus_today
from apps.academic.models import SemesterStatus
from apps.accounts.models import UserProfile
from apps.signatures.models import Signature

from . import access, operations
from .access import FinanceConflict, FinanceInvalid, FinanceNotFound
from .models import (
    MAX_FEE_AMOUNT, FeeObligation, FeePayment, FeePaymentReversal, FeeReceipt, FinanceAuditLog, ObligationStatus,
)

DB = DEFAULT_DB_ALIAS
ZERO = Decimal("0.00")
RECEIPT_LAYOUT = "ssg-treasurer-acknowledgement-v1"
# Technical format only (owner policy unresolved): 1-50 characters, ASCII letters and digits with single inner
# hyphens, slashes or periods; starts and ends with a letter or digit. Leading zeros and case are kept as entered.
RECEIPT_NUMBER = re.compile(r"[A-Za-z0-9]+(?:[-/.][A-Za-z0-9]+)*", re.ASCII)
RECEIPT_NUMBER_MAX = 50
AMOUNT = re.compile(r"(?:0|[1-9]\d{0,5})(?:\.\d{1,2})?", re.ASCII)
IDEMPOTENCY_KEY = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.ASCII)
TERMS = {1: "1st Semester", 2: "2nd Semester"}
TRANSACTIONS_PAGE_SIZE = 25

_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
         "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


# ---- Receipt text (the original SSG Finance receipt wording) ------------------------------------------------

def _say(n):
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else "")
    if n < 1000:
        return _ONES[n // 100] + " Hundred" + (" " + _say(n % 100) if n % 100 else "")
    if n < 1_000_000:
        return _say(n // 1000) + " Thousand" + (" " + _say(n % 1000) if n % 1000 else "")
    return _say(n // 1_000_000) + " Million" + (" " + _say(n % 1_000_000) if n % 1_000_000 else "")


def amount_in_words(amount):
    """Exact pesos and centavos, e.g. 250.50 -> "Two Hundred Fifty Pesos and Fifty Centavos Only"."""
    amount = Decimal(amount).quantize(Decimal("0.01"))
    if amount < 0:
        raise ValueError("A receipt amount is never negative.")
    pesos = int(amount)
    centavos = int((amount - pesos) * 100)
    if pesos == 0 and centavos == 0:
        return "Zero Pesos Only"
    parts = []
    if pesos:
        parts.append(f"{_say(pesos)} Peso{'' if pesos == 1 else 's'}")
    if centavos:
        parts.append(f"{_say(centavos)} Centavo{'' if centavos == 1 else 's'}")
    return " and ".join(parts) + " Only"


def _profile(account):
    return UserProfile.objects.using(DB).filter(account=account).first()


def receipt_student_name(account):
    """Original receipt format: "LAST, FIRST" in capitals (no middle name)."""
    profile = _profile(account)
    first = (profile.first_name or "").strip() if profile else ""
    last = (profile.last_name or "").strip() if profile else ""
    if first and last:
        return f"{last}, {first}".upper()
    return (first or last or account.school_id).upper()


def receipt_treasurer_name(account):
    """Original "Received by" format: "FIRST LAST" in capitals."""
    profile = _profile(account)
    name = " ".join(part for part in ((profile.first_name or "").strip() if profile else "",
                                      (profile.last_name or "").strip() if profile else "") if part)
    return (name or account.school_id).upper()


def course_year_section(participation):
    if participation.section_id:
        return participation.section.display_name  # e.g. "BSIT - 1A", the original course + year/section format
    return f"{participation.course.code} - {participation.year_level}"


def school_year_semester(semester):
    return f"{semester.school_year.label} - {TERMS.get(semester.term, semester.label)}"


def digest(content):
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# ---- Parsing ---------------------------------------------------------------------------------------------

def parse_amount(raw, field, *, allow_zero=False):
    if type(raw) is not str or not AMOUNT.fullmatch(raw):
        raise FinanceInvalid({field: "invalid"})
    try:
        value = Decimal(raw).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise FinanceInvalid({field: "invalid"}) from None
    if value > MAX_FEE_AMOUNT or (value <= ZERO and not (allow_zero and value == ZERO)):
        raise FinanceInvalid({field: "invalid"})
    return value


def parse_receipt_number(raw):
    if raw is None or (type(raw) is str and not raw.strip()):
        raise FinanceInvalid({"receipt_number": "required"})
    if type(raw) is not str:
        raise FinanceInvalid({"receipt_number": "invalid"})
    value = raw.strip()
    if len(value) > RECEIPT_NUMBER_MAX or not RECEIPT_NUMBER.fullmatch(value):
        raise FinanceInvalid({"receipt_number": "invalid"})
    return value, value.upper()


def parse_idempotency_key(raw):
    if type(raw) is not str or not IDEMPOTENCY_KEY.fullmatch(raw):
        raise FinanceInvalid({"idempotency_key": "invalid"})
    return raw


def _new_reference(today):
    return f"FP-{today:%Y%m%d}-{secrets.token_hex(4).upper()}"


# ---- Payloads ---------------------------------------------------------------------------------------------

def one(obj, name):
    """A one-to-one relation that may be absent (reverse accessors raise instead of returning None)."""
    try:
        return getattr(obj, name)
    except ObjectDoesNotExist:
        return None


def valid_payments(rows):
    """Payments that count toward settlement and totals: every posted payment without a FIN-06 reversal."""
    return rows.filter(reversal__isnull=True)


def reversal_ref(reversal, *, owner_view=False):
    """A payment reversal for Treasurer readers; the Student owner (FIN-07) sees only the reference and date."""
    if reversal is None:
        return None
    payload = {"reference": reversal.reference, "reversed_at": operations.iso(reversal.reversed_at)}
    if owner_view:
        return payload
    replacement = one(reversal, "replacement")
    role = reversal.acting_role
    return {**payload, "reversal_id": reversal.pk, "reason": reversal.reason, "amount": operations.money(reversal.amount),
            "paid_before": operations.money(reversal.paid_before), "paid_after": operations.money(reversal.paid_after),
            "reversed_by": operations.student_ref(reversal.reversed_by),
            "acting_role": None if role is None else {"role_id": role.pk, "role_name": role.role_name},
            "replacement": None if replacement is None else {"payment_id": replacement.pk,
                                                             "reference": replacement.reference}}


def receipt_payload(receipt, *, owner_view=False):
    payment = receipt.payment
    reversal = one(payment, "reversal")
    return {
        "receipt_id": receipt.pk, "receipt_number": receipt.receipt_number, "payment_reference": payment.reference,
        "payment_id": payment.pk, "obligation_id": payment.obligation_id, "issued_at": operations.iso(receipt.issued_at),
        "content": receipt.content, "content_sha256": receipt.content_sha256,
        "signature": {"status": "signed" if receipt.signature_id else "unsigned"},
        # FIN-06: a reversed payment's receipt keeps its printed snapshot but is not valid for the current settlement.
        "validity": ({"status": "valid", "reversal": None} if reversal is None
                     else {"status": "reversed", "reversal": reversal_ref(reversal, owner_view=owner_view)}),
    }


def corrects_ref(payment):
    corrected = payment.corrects
    if corrected is None:
        return None
    return {"reversal_id": corrected.pk, "reversal_reference": corrected.reference,
            "original_payment_id": corrected.payment_id, "original_reference": corrected.payment.reference}


def payment_ref(payment):
    receipt = getattr(payment, "receipt", None)
    reversal = one(payment, "reversal")
    return {
        "payment_id": payment.pk, "obligation_id": payment.obligation_id, "reference": payment.reference,
        "sequence": payment.sequence, "amount": operations.money(payment.amount), "balance_before": operations.money(payment.balance_before),
        "balance_after": operations.money(payment.balance_after),
        "status_after": ObligationStatus.PAID if payment.balance_after == ZERO else ObligationStatus.PARTIAL,
        "method": payment.method, "recorded_at": operations.iso(payment.recorded_at),
        "processed_by": operations.student_ref(payment.processed_by),
        "receipt": None if receipt is None else {"receipt_id": receipt.pk, "receipt_number": receipt.receipt_number,
                                                 "signed": receipt.signature_id is not None},
        "validity": "valid" if reversal is None else "reversed",
        "reversal": reversal_ref(reversal), "corrects": corrects_ref(payment),
    }


def _result(payment, receipt, *, replayed, signature_requested):
    obligation = FeeObligation.objects.using(DB).get(pk=payment.obligation_id)
    return {
        "replayed": replayed, "payment": payment_ref(payment), "receipt": receipt_payload(receipt),
        "obligation": operations.obligation_figures(obligation),
        "signature": {"requested": signature_requested, "applied": receipt.signature_id is not None},
    }


# ---- Recording --------------------------------------------------------------------------------------------

def _replay(existing, account_id, obligation_id, amount, number_key, corrects_id=None):
    """The same confirmation retried returns its original payment; any other use of the key is refused."""
    receipt = existing.receipt
    if (existing.processed_by_id != account_id or existing.obligation_id != obligation_id
            or existing.amount != amount or receipt.receipt_number_key != number_key
            or existing.corrects_id != corrects_id):
        raise FinanceConflict("idempotency_conflict")
    return existing, receipt


PAYMENT_JOINS = ("receipt", "processed_by__profile", "reversal__reversed_by__profile", "reversal__acting_role",
                 "reversal__replacement", "corrects__payment")


def _load_payment(idempotency_key, *, lock=False):
    rows = FeePayment.objects.using(DB).select_related("receipt", "processed_by")
    if lock:
        rows = rows.select_for_update()
    return rows.filter(idempotency_key=idempotency_key).first()


def record_cash_payment(*, actor, obligation_id, amount, receipt_number, expected_balance, idempotency_key,
                        sign_receipt, corrects_reversal_id=None):
    obligation_id = operations.parse_id(obligation_id, "obligation_id")
    corrects_id = None
    if corrects_reversal_id is not None:  # FIN-06 corrected payment
        corrects_id = operations.parse_id(corrects_reversal_id, "corrects_reversal_id")
        if not access.payment_corrections_enabled():
            raise access.FinanceUnavailable("Financial corrections are not activated.")
    amount = parse_amount(amount, "amount")
    expected = parse_amount(expected_balance, "expected_balance", allow_zero=True)
    number, number_key = parse_receipt_number(receipt_number)
    idempotency_key = parse_idempotency_key(idempotency_key)
    if type(sign_receipt) is not bool:
        raise FinanceInvalid({"sign_receipt": "invalid"})
    access.authorize_record(actor)  # fast refusal; re-checked under the locks below
    try:
        with transaction.atomic(using=DB, durable=True):
            auth = access.lock_and_authorize(actor, (access.RECORD_CODE, access.ISSUE_CODE), access.payments_enabled)
            existing = _load_payment(idempotency_key, lock=True)
            if existing is not None:
                payment, receipt = _replay(existing, auth.account.pk, obligation_id, amount, number_key, corrects_id)
                return _result(payment, receipt, replayed=True, signature_requested=sign_receipt)
            peek = FeeObligation.objects.using(DB).filter(pk=obligation_id).values("semester_id").first()
            if peek is None:
                raise FinanceInvalid({"obligation_id": "invalid"})
            semester = operations.load_semester(peek["semester_id"], lock=True)
            obligation = (FeeObligation.objects.using(DB).select_for_update()
                          .select_related("student", "participation__section__course", "participation__course")
                          .get(pk=obligation_id))
            if semester.status == SemesterStatus.ARCHIVED:
                raise FinanceConflict("period_archived")
            collection = operations.collection_state(semester)
            if not collection["can_collect"]:
                raise FinanceConflict("collection_not_open", state=collection["state"])
            balance = obligation.amount - obligation.paid_amount
            if balance == ZERO:
                raise FinanceConflict("already_settled")
            if expected != balance:
                raise FinanceConflict("balance_changed")
            if amount > balance:
                raise FinanceInvalid({"amount": "exceeds_balance"})
            if FeeReceipt.objects.using(DB).filter(receipt_number_key=number_key).exists():
                raise FinanceConflict("receipt_number_taken")
            if corrects_id is not None:  # lock order: ... obligation -> reversal
                corrected = FeePaymentReversal.objects.using(DB).select_for_update().filter(pk=corrects_id).first()
                if corrected is None or corrected.obligation_id != obligation.pk:
                    raise FinanceInvalid({"corrects_reversal_id": "invalid"})
                if FeePayment.objects.using(DB).filter(corrects=corrected).exists():
                    raise FinanceConflict("already_corrected")
            signature = None
            if sign_receipt:  # account row is already locked; signature saves lock account, then signature
                signature = (Signature.objects.using(DB).select_for_update()
                             .filter(account=auth.account, is_active=True).first())
            sequence = FeePayment.objects.using(DB).filter(obligation=obligation).count() + 1
            payment = FeePayment.objects.using(DB).create(
                obligation=obligation, student_id=obligation.student_id, semester=semester, sequence=sequence,
                reference=_new_reference(campus_today()), idempotency_key=idempotency_key, amount=amount,
                balance_before=balance, balance_after=balance - amount, processed_by=auth.account,
                acting_role_id=auth.acting_role_id, corrects_id=corrects_id)
            payment.refresh_from_db(fields=["recorded_at"])
            paid_after = obligation.paid_amount + amount
            status = ObligationStatus.PAID if paid_after == obligation.amount else ObligationStatus.PARTIAL
            changed = FeeObligation.objects.using(DB).filter(pk=obligation.pk, paid_amount=obligation.paid_amount).update(
                paid_amount=paid_after, status=status,
                settled_at=payment.recorded_at if status == ObligationStatus.PAID else None)
            ledger = valid_payments(FeePayment.objects.using(DB).filter(obligation=obligation)).aggregate(
                total=Sum("amount"))["total"]
            if changed != 1 or ledger != paid_after:
                raise FinanceConflict("state_changed")
            content = {
                "layout": RECEIPT_LAYOUT, "receipt_number": number,
                "date": payment.recorded_at.astimezone(CAMPUS_TZ).date().isoformat(),
                "name": receipt_student_name(obligation.student), "id_number": obligation.student.school_id,
                "course_year_section": course_year_section(obligation.participation),
                "school_year_semester": school_year_semester(semester), "currency": obligation.currency,
                "amount": operations.money(amount), "amount_in_words": amount_in_words(amount), "status": status,
                "received_by": receipt_treasurer_name(auth.account), "signed": signature is not None,
            }
            receipt = FeeReceipt.objects.using(DB).create(
                payment=payment, receipt_number=number, receipt_number_key=number_key, issued_by=auth.account,
                content=content, content_sha256=digest(content), signature=signature,
                signature_sha256=signature.sha256 if signature else None)
            FinanceAuditLog.objects.using(DB).create(
                actor_account=auth.account, acting_role_id=auth.acting_role_id, action="finance.payment.record",
                entity_type="fee_payment", entity_id=payment.pk, semester_id=semester.pk,
                old_value={"obligation_id": obligation.pk, "paid_amount": operations.money(obligation.paid_amount),
                           "status": obligation.status},
                new_value={"reference": payment.reference, "receipt_id": receipt.pk, "receipt_number": number,
                           "amount": operations.money(amount), "paid_amount": operations.money(paid_after),
                           "status": status, "signed": signature is not None, "corrects_reversal_id": corrects_id},
                reason="corrected_payment" if corrects_id else "cash_payment")
    except IntegrityError as exc:
        # A concurrent duplicate: the same confirmation, an already issued receipt number, or a rare reference
        # collision. Nothing was written by this request (the transaction rolled back).
        existing = _load_payment(idempotency_key)
        if existing is not None:
            payment, receipt = _replay(existing, getattr(actor, "pk", None), obligation_id, amount, number_key,
                                       corrects_id)
            access.authorize_record(actor)
            return _result(payment, receipt, replayed=True, signature_requested=sign_receipt)
        if FeeReceipt.objects.using(DB).filter(receipt_number_key=number_key).exists():
            raise FinanceConflict("receipt_number_taken") from exc
        if corrects_id is not None and FeePayment.objects.using(DB).filter(corrects_id=corrects_id).exists():
            raise FinanceConflict("already_corrected") from exc
        raise FinanceConflict("state_changed") from exc
    from apps.clearance.automatic import after_payment
    after_payment(obligation_id, auth.account)  # CL-04: due Treasurer signature after commit; the payment stands
    return _result(payment, receipt, replayed=False, signature_requested=sign_receipt)


# ---- Reads ------------------------------------------------------------------------------------------------

def can_sign(account):
    return Signature.objects.using(DB).filter(account=account, is_active=True).exists()


def record_payment_action(actor, collection):
    """Row action state for the FIN-02 table and obligation detail (display only; the POST re-authorizes)."""
    if not access.payments_enabled():
        return {"status": "unavailable", "dependency": "FIN-03"}
    try:
        auth = access.authorize_record(actor)
    except (access.FinanceDenied, access.FinanceUnavailable):
        return {"status": "unavailable", "reason": "not_authorized"}
    if not collection["can_collect"]:
        return {"status": "unavailable", "reason": "collection_not_open"}
    return {"status": "available", "can_sign": can_sign(auth.account)}


def payment_history(obligation):
    """Every posted payment, oldest first, reversed ones included and marked (history is never hidden)."""
    rows = (FeePayment.objects.using(DB).filter(obligation=obligation)
            .select_related(*PAYMENT_JOINS).order_by("sequence"))
    return {"status": "available", "results": [payment_ref(row) for row in rows]}


def _receipt(receipt_id, *, owner=None):
    """One receipt, its snapshot verified. ``owner`` (FIN-07) limits it to that Student's own payments, so another
    account's receipt is reported exactly like an unknown one."""
    rows = (FeeReceipt.objects.using(DB)
            .select_related("payment__reversal__reversed_by__profile", "payment__reversal__acting_role",
                            "payment__reversal__replacement")
            .filter(pk=operations.parse_id(receipt_id)))
    if owner is not None:
        rows = rows.filter(payment__student=owner)
    receipt = rows.first()
    if receipt is None:
        raise FinanceNotFound()
    if digest(receipt.content) != receipt.content_sha256:
        raise access.FinanceUnavailable("Receipt evidence failed verification.")
    return receipt


def receipt_detail(*, actor, receipt_id):
    access.authorize_payment_reads(actor)
    return receipt_payload(_receipt(receipt_id))


def receipt_signature(*, actor, receipt_id):
    """The exact signature version stored with the receipt (private bytes; never a public file URL)."""
    access.authorize_payment_reads(actor)
    return signature_bytes(_receipt(receipt_id))


def signature_bytes(receipt):
    """The stored signature image of one receipt, verified against the digest pinned at issue."""
    if receipt.signature_id is None:
        raise FinanceNotFound()
    row = Signature.objects.using(DB).filter(pk=receipt.signature_id).values("image", "sha256").first()
    data = bytes(row["image"]) if row else b""
    if (row is None or row["sha256"] != receipt.signature_sha256
            or hashlib.sha256(data).hexdigest() != receipt.signature_sha256):
        raise access.FinanceUnavailable("Signature evidence failed verification.")
    return data, receipt.signature_sha256


def transactions(*, actor, semester_id, q=None, date_from=None, date_to=None, page=None):
    """Transactions -> Organizational fees: the semester's cash payments, newest first, reversed ones included and
    marked; totals count valid payments only (FIN-06)."""
    auth = access.authorize_payment_reads(actor)
    semester = operations.load_semester(semester_id)
    q, page = operations.parse_search(q), operations.parse_page(page)
    start, end = operations.parse_range(date_from, date_to)
    rows = (FeePayment.objects.using(DB).filter(semester=semester)
            .select_related(*PAYMENT_JOINS, "student__profile"))
    lower, upper = operations._utc_bounds(start, end)
    if lower:
        rows = rows.filter(recorded_at__gte=lower)
    if upper:
        rows = rows.filter(recorded_at__lt=upper)
    for word in (q.split()[:6] if q else ()):
        rows = rows.filter(Q(student__school_id__icontains=word) | Q(student__profile__first_name__icontains=word)
                           | Q(student__profile__last_name__icontains=word) | Q(reference__icontains=word)
                           | Q(receipt__receipt_number__icontains=word))
    totals = valid_payments(rows).aggregate(total=Sum("amount"), count=Count("pk"))
    offset = (page - 1) * TRANSACTIONS_PAGE_SIZE
    results = [{**payment_ref(row), "student": operations.student_ref(row.student)}
               for row in rows.order_by("-recorded_at", "-payment_id")[offset:offset + TRANSACTIONS_PAGE_SIZE]]
    payload = {"semester": operations.period_ref(semester), "viewer": {"mode": auth.mode},
               "filters": {"date_from": operations.iso(start), "date_to": operations.iso(end)},
               "page": page, "page_size": TRANSACTIONS_PAGE_SIZE, "total": rows.count(), "valid_count": totals["count"],
               "total_amount": operations.money(totals["total"] or ZERO), "results": results}
    if access.payment_corrections_enabled():  # FIN-06 hint only with its switch (FIN-03 payload unchanged)
        payload["correction"] = correction_action(actor, semester)
    return payload


def correction_action(actor, semester):
    """FIN-06 display hint for the Reverse action (the POST re-authorizes everything)."""
    try:
        access.authorize_payment_reversal(actor)
    except (access.FinanceDenied, access.FinanceUnavailable):
        return {"status": "unavailable", "reason": "not_authorized"}
    if semester.status == SemesterStatus.ARCHIVED:
        return {"status": "unavailable", "reason": "period_archived"}
    return {"status": "available"}


def collections(semester, start=None, end=None):
    """Valid-payment totals for FIN-01 activity and the daily collections chart (campus calendar days); reversed
    payments are excluded (net of reversals)."""
    lower, upper = operations._utc_bounds(start, end)
    rows = valid_payments(FeePayment.objects.using(DB).filter(semester=semester))
    if lower:
        rows = rows.filter(recorded_at__gte=lower)
    if upper:
        rows = rows.filter(recorded_at__lt=upper)
    total, count, daily = ZERO, 0, {}
    # Campus-day buckets in Python: no dependency on MySQL time zone tables (CONVERT_TZ with named zones).
    for recorded_at, amount in rows.values_list("recorded_at", "amount").iterator():
        day = recorded_at.astimezone(CAMPUS_TZ).date()
        bucket = daily.setdefault(day, {"amount": ZERO, "count": 0})
        bucket["amount"] += amount
        bucket["count"] += 1
        total += amount
        count += 1
    return total, count, daily
