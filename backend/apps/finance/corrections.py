"""WF-07 FIN-06 audited corrections and transaction history (default-off).

There is no silent edit or delete. A correction appends an attributable REVERSAL that references the original; the
original transaction, its reference, amount, evidence and receipt and the original responsible account stay exactly
as recorded. A bookkeeping reversal does not establish that physical cash was refunded, and no refund workflow exists.

Payment correction workflow (Treasurer): select the payment -> enter a reason -> confirm the reversal ->
``reverse_payment`` -> record the corrected payment through FIN-03 with a new, manually entered receipt number that
names this reversal (``payments.record_cash_payment(corrects_reversal_id=...)``). Example: ₱300 original, -₱300
reversal, ₱200 corrected payment: the valid collection is ₱200.

``reverse_payment`` runs in ONE durable MySQL transaction:

1. lock shared services, the permission rows and the actor's account, then re-authorize ``finance.payments.record``
   (the collection responsibility that recorded the payment; selected Treasurer context; Explicit Deny wins);
2. return the earlier result for a repeated ``idempotency_key`` and refuse a key reused for different details;
3. lock the semester, then the obligation, then the payment (the FIN-03 lock order); refuse Archived periods (a
   controlled correction is required there); Closed and Deactivated periods accept corrections;
4. refuse a payment already reversed (UNIQUE payment is the database guard) and a ledger that no longer matches the
   obligation's settlement projection;
5. append the reversal with the valid total before and after, update the projection with an optimistic filter
   (Unpaid when nothing valid remains, otherwise Partial; ``settled_at`` cleared), re-sum the valid ledger and refuse
   a mismatch, and write the finance audit entry.

Settlement is recalculated immediately: ``apps.finance.settlement`` reads valid payments only, so CL-04 sees the
corrected state. INT-02: in the same transaction, after step 5, ``apps.clearance.reconciliation.after_payment_reversal``
withdraws the current validity of whatever rested on the removed settlement (the Treasurer approval and, for a
completed clearance, the Department Chairperson approval, its request attempt and the completion) and records a
``ClearanceReconciliation``; nothing is deleted, and a disagreement between the clearance records refuses the
reversal (``state_changed``) with nothing written. Re-signing after a corrected payment is the ordinary CL-04/CL-07
workflow, and next-semester eligibility (INT-03) reads the clearance's current status.

Expense and other-revenue reversals follow the same steps without an obligation (``reverse_entry``); each reuses the
recording code of its ledger (``finance.expenses.record`` / ``finance.funds.record``). No routine approval is added.

``monitor_transactions`` is the SSG Advisor's read-only, redacted transaction summary
(``finance.monitoring.transactions.read``): kind, reference, business date, amount, validity and reversal reference
and date, plus the expense category. No student identity, receipt number, free text, reason, evidence, signature or
account identity, and no action.
"""

import secrets

from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction
from django.db.models import Count, Sum

from apps.academic.lifecycle import CAMPUS_TZ, campus_today
from apps.academic.models import SemesterStatus
from apps.clearance import reconciliation as clearance_reconciliation

from . import access, ledger, operations, payments
from .access import FinanceConflict, FinanceInvalid, FinanceNotFound
from .models import (
    REVERSAL_REASON_MAX, ExpenseCategory, FeeObligation, FeePayment, FeePaymentReversal, FinanceAuditLog,
    ObligationStatus,
)

DB = DEFAULT_DB_ALIAS
ZERO = payments.ZERO
PAYMENT_REVERSAL_PREFIX = "RP"
MONITOR_PAGE_SIZE = 25


def parse_reason(raw):
    """Required free text, at most 500 characters (no minimum: the owner has set no policy)."""
    return ledger.parse_text(raw, "reason", REVERSAL_REASON_MAX)


def _new_reference(prefix):
    return f"{prefix}-{campus_today():%Y%m%d}-{secrets.token_hex(4).upper()}"


# ---- Payments ------------------------------------------------------------------------------------------

def _payment_replay(existing, account_id, payment_id, reason):
    if existing.reversed_by_id != account_id or existing.payment_id != payment_id or existing.reason != reason:
        raise FinanceConflict("idempotency_conflict")
    return existing


def _payment_result(actor, reversal, *, replayed):
    payment = FeePayment.objects.using(DB).select_related(*payments.PAYMENT_JOINS).get(pk=reversal.payment_id)
    obligation = FeeObligation.objects.using(DB).select_related("semester").get(pk=payment.obligation_id)
    collection = operations.collection_state(obligation.semester)
    return {"replayed": replayed, "payment": payments.payment_ref(payment),
            "obligation": operations.obligation_figures(obligation),
            "actions": {"record_payment": payments.record_payment_action(actor, collection)}}


def reverse_payment(*, actor, payment_id, reason, idempotency_key):
    payment_id = operations.parse_id(payment_id, "payment_id")
    reason = parse_reason(reason)
    idempotency_key = payments.parse_idempotency_key(idempotency_key)
    access.authorize_payment_reversal(actor)  # fast refusal; re-checked under the locks below
    try:
        with transaction.atomic(using=DB, durable=True):
            auth = access.lock_and_authorize(actor, (access.RECORD_CODE,), access.payment_corrections_enabled)
            existing = (FeePaymentReversal.objects.using(DB).select_for_update()
                        .filter(idempotency_key=idempotency_key).first())
            if existing is not None:
                reversal = _payment_replay(existing, auth.account.pk, payment_id, reason)
                return _payment_result(actor, reversal, replayed=True)
            peek = FeePayment.objects.using(DB).filter(pk=payment_id).values("semester_id", "obligation_id").first()
            if peek is None:
                raise FinanceNotFound()
            semester = operations.load_semester(peek["semester_id"], lock=True)
            obligation = FeeObligation.objects.using(DB).select_for_update().get(pk=peek["obligation_id"])
            payment = FeePayment.objects.using(DB).select_for_update().get(pk=payment_id)
            if semester.status == SemesterStatus.ARCHIVED:
                raise FinanceConflict("period_archived")
            if FeePaymentReversal.objects.using(DB).filter(payment=payment).exists():
                raise FinanceConflict("already_reversed")
            rows = FeePayment.objects.using(DB).filter(obligation=obligation)
            paid_before = payments.valid_payments(rows).aggregate(total=Sum("amount"))["total"] or ZERO
            if paid_before != obligation.paid_amount:
                raise FinanceConflict("state_changed")
            paid_after = paid_before - payment.amount
            reversal = FeePaymentReversal.objects.using(DB).create(
                payment=payment, obligation=obligation, semester=semester,
                reference=_new_reference(PAYMENT_REVERSAL_PREFIX), idempotency_key=idempotency_key, reason=reason,
                amount=payment.amount, paid_before=paid_before, paid_after=paid_after, reversed_by=auth.account,
                acting_role_id=auth.acting_role_id)
            status = ObligationStatus.UNPAID if paid_after == ZERO else ObligationStatus.PARTIAL
            changed = (FeeObligation.objects.using(DB).filter(pk=obligation.pk, paid_amount=obligation.paid_amount)
                       .update(paid_amount=paid_after, status=status, settled_at=None))
            ledger_total = payments.valid_payments(rows).aggregate(total=Sum("amount"))["total"] or ZERO
            if changed != 1 or ledger_total != paid_after:
                raise FinanceConflict("state_changed")
            try:
                reconciled = clearance_reconciliation.after_payment_reversal(reversal)
            except clearance_reconciliation.ReconciliationConflict as exc:
                raise FinanceConflict("state_changed") from exc
            FinanceAuditLog.objects.using(DB).create(
                actor_account=auth.account, acting_role_id=auth.acting_role_id, action="finance.payment.reverse",
                entity_type="fee_payment", entity_id=payment.pk, semester_id=semester.pk,
                old_value={"reference": payment.reference, "amount": operations.money(payment.amount),
                           "validity": "valid", "obligation_id": obligation.pk,
                           "paid_amount": operations.money(paid_before), "status": obligation.status},
                new_value={"validity": "reversed", "reversal_id": reversal.pk, "reversal_reference": reversal.reference,
                           "reason": reason, "paid_amount": operations.money(paid_after), "status": status,
                           "clearance_reconciliation_id": reconciled.pk if reconciled is not None else None},
                reason="payment_reversal")
    except IntegrityError as exc:
        # A concurrent duplicate: the same confirmation, a second reversal of the same payment, or a rare reference
        # collision. Nothing was written by this request (the transaction rolled back).
        existing = FeePaymentReversal.objects.using(DB).filter(idempotency_key=idempotency_key).first()
        if existing is not None:
            reversal = _payment_replay(existing, getattr(actor, "pk", None), payment_id, reason)
            access.authorize_payment_reversal(actor)
            return _payment_result(actor, reversal, replayed=True)
        if FeePaymentReversal.objects.using(DB).filter(payment_id=payment_id).exists():
            raise FinanceConflict("already_reversed") from exc
        raise FinanceConflict("state_changed") from exc
    return _payment_result(actor, reversal, replayed=False)


# ---- Expenses and other revenue ------------------------------------------------------------------------

def _entry_replay(kind, existing, account_id, entry_id, reason):
    if (existing.reversed_by_id != account_id or getattr(existing, f"{kind.reversal_field}_id") != entry_id
            or existing.reason != reason):
        raise FinanceConflict("idempotency_conflict")
    return existing


def reverse_entry(kind, *, actor, entry_id, reason, idempotency_key):
    entry_id = operations.parse_id(entry_id, "entry_id")
    reason = parse_reason(reason)
    idempotency_key = payments.parse_idempotency_key(idempotency_key)
    codes = kind.record_codes(False)
    access.authorize(actor, codes, gate=kind.correction_gate)  # fast refusal; re-checked under the locks below
    reversals = kind.reversal_model.objects.using(DB)
    replayed = False
    try:
        with transaction.atomic(using=DB, durable=True):
            auth = access.lock_and_authorize(actor, codes, kind.correction_gate)
            existing = reversals.select_for_update().filter(idempotency_key=idempotency_key).first()
            if existing is not None:
                reversal, replayed = _entry_replay(kind, existing, auth.account.pk, entry_id, reason), True
            else:
                peek = kind.model.objects.using(DB).filter(pk=entry_id).values("semester_id").first()
                if peek is None:
                    raise FinanceNotFound()
                semester = operations.load_semester(peek["semester_id"], lock=True)
                entry = kind.model.objects.using(DB).select_for_update().get(pk=entry_id)
                if semester.status == SemesterStatus.ARCHIVED:
                    raise FinanceConflict("period_archived")
                if reversals.filter(**{kind.reversal_field: entry}).exists():
                    raise FinanceConflict("already_reversed")
                reversal = reversals.create(
                    **{kind.reversal_field: entry}, semester=semester, reference=_new_reference(kind.reversal_prefix),
                    idempotency_key=idempotency_key, reason=reason, amount=entry.amount, reversed_by=auth.account,
                    acting_role_id=auth.acting_role_id)
                FinanceAuditLog.objects.using(DB).create(
                    actor_account=auth.account, acting_role_id=auth.acting_role_id,
                    action=f"finance.{kind.name}.reverse", entity_type=f"finance_{kind.name}", entity_id=entry.pk,
                    semester_id=semester.pk,
                    old_value={"reference": entry.reference, "amount": operations.money(entry.amount),
                               "validity": "valid"},
                    new_value={"validity": "reversed", "reversal_id": reversal.pk,
                               "reversal_reference": reversal.reference, "reason": reason},
                    reason=f"{kind.name}_reversal")
    except IntegrityError as exc:
        existing = reversals.filter(idempotency_key=idempotency_key).first()
        if existing is not None:
            reversal, replayed = _entry_replay(kind, existing, getattr(actor, "pk", None), entry_id, reason), True
            access.authorize(actor, codes, gate=kind.correction_gate)
        elif reversals.filter(**{f"{kind.reversal_field}_id": entry_id}).exists():
            raise FinanceConflict("already_reversed") from exc
        else:
            raise FinanceConflict("state_changed") from exc
    row = ledger._rows(kind).get(pk=getattr(reversal, f"{kind.reversal_field}_id"))
    return {"replayed": replayed, "entry": ledger.entry_payload(kind, row)}


def reverse_expense(*, actor, entry_id, reason, idempotency_key):
    return reverse_entry(ledger.EXPENSE, actor=actor, entry_id=entry_id, reason=reason, idempotency_key=idempotency_key)


def reverse_revenue(*, actor, entry_id, reason, idempotency_key):
    return reverse_entry(ledger.REVENUE, actor=actor, entry_id=entry_id, reason=reason, idempotency_key=idempotency_key)


# ---- Overview ------------------------------------------------------------------------------------------

def reversal_activity(semester, start, end):
    """FIN-01 activity: reversals posted in the selected campus dates, per enabled ledger (information only; every
    valid total already excludes reversed transactions)."""
    if not access.corrections_enabled():
        return {"status": "not_applicable", "dependency": "FIN-06"}
    lower, upper = operations._utc_bounds(start, end)
    result = {"status": "available", "basis": "reversed_at"}
    sources = (("payments", access.payments_enabled, FeePaymentReversal, "FIN-03"),
               ("expenses", access.expenses_enabled, ledger.EXPENSE.reversal_model, "FIN-04"),
               ("other_revenue", access.revenue_enabled, ledger.REVENUE.reversal_model, "FIN-05"))
    for key, enabled, model, dependency in sources:
        if not enabled():
            result[key] = operations._unavailable(dependency)
            continue
        rows = model.objects.using(DB).filter(semester=semester)
        if lower:
            rows = rows.filter(reversed_at__gte=lower)
        if upper:
            rows = rows.filter(reversed_at__lt=upper)
        agg = rows.aggregate(total=Sum("amount"), count=Count("pk"))
        result[key] = {"status": "available", "amount": operations.money(agg["total"] or ZERO), "count": agg["count"]}
    return result


# ---- SSG Advisor monitoring ------------------------------------------------------------------------------

MONITOR_KINDS = {"payments": access.payments_enabled, "expenses": access.expenses_enabled,
                 "revenue": access.revenue_enabled}


def _campus_date(value):
    return value.astimezone(CAMPUS_TZ).date().isoformat()


def _monitor_reversal(reversal):
    return None if reversal is None else {"reference": reversal.reference, "reversed_on": _campus_date(reversal.reversed_at)}


def _monitor_payments(semester, start, end):
    rows = FeePayment.objects.using(DB).filter(semester=semester).select_related("reversal")
    lower, upper = operations._utc_bounds(start, end)
    if lower:
        rows = rows.filter(recorded_at__gte=lower)
    if upper:
        rows = rows.filter(recorded_at__lt=upper)

    def item(row):
        reversal = payments.one(row, "reversal")
        return {"kind": "payment", "reference": row.reference, "date": _campus_date(row.recorded_at),
                "amount": operations.money(row.amount), "validity": "valid" if reversal is None else "reversed",
                "reversal": _monitor_reversal(reversal)}
    return rows, payments.valid_payments(rows), rows.order_by("-recorded_at", "-payment_id"), item


def _monitor_ledger(kind, semester, start, end):
    rows = kind.model.objects.using(DB).filter(semester=semester).select_related("reversal")
    if start:
        rows = rows.filter(**{f"{kind.date_field}__gte": start})
    if end:
        rows = rows.filter(**{f"{kind.date_field}__lte": end})

    def item(row):
        reversal = payments.one(row, "reversal")
        payload = {"kind": kind.name, "reference": row.reference,
                   "date": getattr(row, kind.date_field).isoformat(), "amount": operations.money(row.amount),
                   "validity": "valid" if reversal is None else "reversed", "reversal": _monitor_reversal(reversal)}
        if kind is ledger.EXPENSE:
            payload["category_label"] = ExpenseCategory(row.category).label
        return payload
    return rows, ledger.valid_rows(kind, rows), rows.order_by(f"-{kind.date_field}", "-recorded_at", "-pk"), item


def monitor_transactions(*, actor, semester_id, kind=None, date_from=None, date_to=None, page=None):
    auth = access.authorize_monitor_transactions(actor)
    semester = operations.load_semester(semester_id)
    if kind is None:
        raise FinanceInvalid({"kind": "required"})
    if kind not in MONITOR_KINDS or not MONITOR_KINDS[kind]():
        raise FinanceInvalid({"kind": "invalid"})
    page = operations.parse_page(page)
    start, end = operations.parse_range(date_from, date_to)
    if kind == "payments":
        rows, valid, ordered, item = _monitor_payments(semester, start, end)
    else:
        rows, valid, ordered, item = _monitor_ledger(ledger.EXPENSE if kind == "expenses" else ledger.REVENUE,
                                                     semester, start, end)
    totals = valid.aggregate(total=Sum("amount"), count=Count("pk"))
    offset = (page - 1) * MONITOR_PAGE_SIZE
    return {"semester": operations.period_ref(semester), "viewer": {"mode": auth.mode}, "kind": kind,
            "kinds": [name for name, enabled in MONITOR_KINDS.items() if enabled()],
            "filters": {"date_from": operations.iso(start), "date_to": operations.iso(end)},
            "page": page, "page_size": MONITOR_PAGE_SIZE, "total": rows.count(), "valid_count": totals["count"],
            "total_amount": operations.money(totals["total"] or ZERO),
            "results": [item(row) for row in ordered[offset:offset + MONITOR_PAGE_SIZE]]}
