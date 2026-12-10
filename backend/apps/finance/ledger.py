"""WF-07 FIN-04 expenses and FIN-05 other revenue: the append-only Treasurer ledgers (each default-off).

An authorized Treasurer records an expense or other revenue directly: no additional routine approval.
``record_entry`` runs in ONE durable MySQL transaction:

1. lock shared services, the permission rows and the actor's account, then re-authorize the exact codes
   (expenses: ``finance.expenses.record``, with evidence also ``finance.expense_images.attach``; other revenue:
   ``finance.funds.record``), selected Treasurer context, Explicit Deny wins;
2. return the earlier result for a repeated ``idempotency_key`` (the same confirmation retried) and refuse a key
   reused for different details;
3. lock the semester; refuse Archived (protected) and Draft (not started) periods; Active, Deactivated and Closed
   periods accept entries; the business date must not be in the future and must fall within the school year;
4. store the validated evidence file privately, append the entry and write the finance audit entry.

Every value is server-resolved except the Treasurer's own description, category or source, amount, business date
and evidence: the reference, the recording account and selected role, and the time. Neither ledger references a
student, fee obligation, payment or receipt, so neither can change a balance or a settlement, and other revenue is
never counted as a fee collection (FIN-03 payments are the only collections). Amounts are exact Decimals (two places). Entries are
never edited or deleted.

FIN-06: a correction appends a reversal (apps.finance.corrections) that references the original without changing it;
a reversed entry stays listed, marked, and no longer counts in any valid total. A corrected entry is an ordinary entry
of the same kind and semester that also names the reversal it replaces (``corrects_reversal_id``; at most one
replacement per reversal), recorded through ``record_entry`` while the corrections switch is on.
"""

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Callable

from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction
from django.db.models import Count, Q, Sum

from apps.academic import configuration
from apps.academic import services as academic_services
from apps.academic.lifecycle import campus_today
from apps.academic.models import SemesterStatus

from . import access, evidence, operations
from .access import FinanceConflict, FinanceInvalid, FinanceNotFound
from .models import (
    MAX_LEDGER_AMOUNT, ExpenseCategory, FinanceAuditLog, FinanceExpense, FinanceExpenseReversal, FinanceRevenue,
    FinanceRevenueReversal,
)
from .payments import one, parse_idempotency_key

DB = DEFAULT_DB_ALIAS
ZERO = Decimal("0.00")
PAGE_SIZE = 25
OPEN_STATUSES = frozenset({SemesterStatus.ACTIVE, SemesterStatus.DEACTIVATED, SemesterStatus.CLOSED})
LEDGER_AMOUNT = re.compile(r"(?:0|[1-9]\d{0,6})(?:\.\d{1,2})?", re.ASCII)


@dataclass(frozen=True)
class LedgerKind:
    name: str
    model: type
    prefix: str
    date_field: str
    gate: Callable[[], bool]
    record_codes: Callable[[bool], tuple]
    text_fields: tuple  # (field, max length) the Treasurer supplies, besides amount, date and evidence
    search_fields: tuple
    audit_reason: str
    # FIN-06: the append-only reversal table, its link to the original, its reference prefix and its switch.
    reversal_model: type
    reversal_field: str
    reversal_prefix: str
    correction_gate: Callable[[], bool]


EXPENSE = LedgerKind(
    name="expense", model=FinanceExpense, prefix="EX", date_field="expense_date", gate=access.expenses_enabled,
    record_codes=access.expense_record_codes, text_fields=(("description", 300),),
    search_fields=("reference", "description"), audit_reason="expense",
    reversal_model=FinanceExpenseReversal, reversal_field="expense", reversal_prefix="RE",
    correction_gate=access.expense_corrections_enabled)
REVENUE = LedgerKind(
    name="revenue", model=FinanceRevenue, prefix="RV", date_field="revenue_date", gate=access.revenue_enabled,
    record_codes=access.revenue_record_codes, text_fields=(("source", 120), ("description", 300)),
    search_fields=("reference", "source", "description"), audit_reason="other revenue",
    reversal_model=FinanceRevenueReversal, reversal_field="revenue", reversal_prefix="RR",
    correction_gate=access.revenue_corrections_enabled)
KINDS = {EXPENSE.name: EXPENSE, REVENUE.name: REVENUE}


# ---- Parsing ---------------------------------------------------------------------------------------------

def parse_amount(raw):
    if type(raw) is not str or not LEDGER_AMOUNT.fullmatch(raw):
        raise FinanceInvalid({"amount": "invalid"})
    try:
        value = Decimal(raw).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise FinanceInvalid({"amount": "invalid"}) from None
    if value <= ZERO:
        raise FinanceInvalid({"amount": "invalid"})
    if value > MAX_LEDGER_AMOUNT:
        raise FinanceInvalid({"amount": "too_large"})
    return value


def parse_text(raw, field, max_len):
    try:
        value = configuration.clean_text(raw, field, max_len)
    except academic_services.AcademicPeriodInvalid:
        if raw is None or (type(raw) is str and not raw.strip()):
            raise FinanceInvalid({field: "required"}) from None
        raise FinanceInvalid({field: "invalid"}) from None
    return value


def parse_category(raw):
    if type(raw) is not str or raw not in ExpenseCategory.values:
        raise FinanceInvalid({"category": "invalid"})
    return raw


def _new_reference(prefix, today):
    return f"{prefix}-{today:%Y%m%d}-{secrets.token_hex(4).upper()}"


def check_business_date(value, field, semester, today):
    """Not in the future (campus calendar) and within the semester's school year (Jan 1 to Dec 31 next year)."""
    if value > today:
        raise FinanceInvalid({field: "future"})
    start_year = semester.school_year.start_year
    if not date(start_year, 1, 1) <= value <= date(start_year + 1, 12, 31):
        raise FinanceInvalid({field: "outside_period"})


def check_open_period(semester):
    if semester.status == SemesterStatus.ARCHIVED:
        raise FinanceConflict("period_archived")
    if semester.status not in OPEN_STATUSES:
        raise FinanceConflict("period_not_open")


# ---- Payloads --------------------------------------------------------------------------------------------

def _role(entry):
    role = entry.acting_role
    return None if role is None else {"role_id": role.pk, "role_name": role.role_name}


def reversal_payload(reversal):
    """FIN-06: the attributable reversal of one entry, with the replacement entry when one was recorded."""
    replacement = one(reversal, "replacement")
    return {"reversal_id": reversal.pk, "reference": reversal.reference, "reversed_at": operations.iso(reversal.reversed_at),
            "reason": reversal.reason, "amount": operations.money(reversal.amount),
            "reversed_by": operations.student_ref(reversal.reversed_by), "acting_role": _role(reversal),
            "replacement": None if replacement is None else {"entry_id": replacement.pk,
                                                             "reference": replacement.reference}}


def validity(entry):
    """Valid entries keep the FIN-04/05 shape; a reversed entry stays listed with its reversal (FIN-06)."""
    reversal = one(entry, "reversal")
    if reversal is None:
        return {"status": "valid"}
    return {"status": "reversed", "reversal": reversal_payload(reversal)}


def corrects_payload(kind, entry):
    corrected = entry.corrects
    if corrected is None:
        return None
    original = getattr(corrected, kind.reversal_field)
    return {"reversal_id": corrected.pk, "reversal_reference": corrected.reference, "original_entry_id": original.pk,
            "original_reference": original.reference}


def entry_payload(kind, entry):
    payload = {
        "kind": kind.name, "entry_id": entry.pk, "reference": entry.reference, "semester_id": entry.semester_id,
        "currency": entry.currency, "amount": operations.money(entry.amount),
        "date": operations.iso(getattr(entry, kind.date_field)), "recorded_at": operations.iso(entry.recorded_at),
        "recorded_by": operations.student_ref(entry.recorded_by), "acting_role": _role(entry),
        "evidence": (evidence.summary(entry.evidence_id, entry.evidence.file_type, entry.evidence.byte_size)
                     if entry.evidence_id else None),
        "validity": validity(entry), "corrects": corrects_payload(kind, entry),
    }
    for field, _ in kind.text_fields:
        payload[field] = getattr(entry, field)
    if kind is EXPENSE:
        payload["category"] = entry.category
        payload["category_label"] = ExpenseCategory(entry.category).label
    return payload


def _rows(kind):
    return (kind.model.objects.using(DB)
            .select_related("recorded_by__profile", "acting_role", "evidence", "reversal__reversed_by__profile",
                            "reversal__acting_role", "reversal__replacement", f"corrects__{kind.reversal_field}")
            .defer("evidence__content"))


# ---- Recording -------------------------------------------------------------------------------------------

def _replay(kind, existing, account_id, values, evidence_sha):
    same = (existing.recorded_by_id == account_id and existing.semester_id == values["semester_id"]
            and all(getattr(existing, name) == value for name, value in values.items() if name != "semester_id")
            and (existing.evidence.sha256 if existing.evidence_id else None) == evidence_sha)
    if not same:
        raise FinanceConflict("idempotency_conflict")
    return existing


def record_entry(kind, *, actor, semester_id, amount, idempotency_key, evidence_file=None, corrects_reversal_id=None,
                 **fields):
    """Shared recorder: ``fields`` holds the kind's text fields, its business date and (expenses) the category.
    ``corrects_reversal_id`` (FIN-06) names the reversal of the same kind and semester this entry replaces."""
    semester_id = operations.parse_id(semester_id, "semester_id")
    corrects_id = None
    if corrects_reversal_id is not None:
        corrects_id = operations.parse_id(corrects_reversal_id, "corrects_reversal_id")
        if not kind.correction_gate():
            raise access.FinanceUnavailable("Financial corrections are not activated.")
    amount = parse_amount(amount)
    business_date = operations.parse_date(fields.pop(kind.date_field, None), kind.date_field, required=True)
    values = {"semester_id": semester_id, "amount": amount, kind.date_field: business_date}
    for field, max_len in kind.text_fields:
        values[field] = parse_text(fields.pop(field, None), field, max_len)
    if kind is EXPENSE:
        values["category"] = parse_category(fields.pop("category", None))
    if fields:
        raise FinanceInvalid({name: "invalid" for name in fields})
    values["corrects_id"] = corrects_id
    idempotency_key = parse_idempotency_key(idempotency_key)
    decoded = evidence.decode(evidence_file)
    evidence_sha = None
    if decoded is not None:
        evidence_sha = hashlib.sha256(decoded[0]).hexdigest()
    codes = kind.record_codes(decoded is not None)
    access.authorize(actor, codes, gate=kind.gate)  # fast refusal; re-checked under the locks below
    replayed = False
    try:
        with transaction.atomic(using=DB, durable=True):
            auth = access.lock_and_authorize(actor, codes, kind.gate)
            existing = kind.model.objects.using(DB).select_for_update().filter(idempotency_key=idempotency_key).first()
            if existing is not None:
                entry, replayed = _replay(kind, existing, auth.account.pk, values, evidence_sha), True
            else:
                semester = operations.load_semester(semester_id, lock=True)
                check_open_period(semester)
                check_business_date(business_date, kind.date_field, semester, campus_today())
                if corrects_id is not None:  # lock order: ... semester -> reversal
                    corrected = (kind.reversal_model.objects.using(DB).select_for_update()
                                 .filter(pk=corrects_id).first())
                    if corrected is None or corrected.semester_id != semester.pk:
                        raise FinanceInvalid({"corrects_reversal_id": "invalid"})
                    if kind.model.objects.using(DB).filter(corrects=corrected).exists():
                        raise FinanceConflict("already_corrected")
                stored = evidence.store(decoded, auth) if decoded is not None else None
                entry = kind.model.objects.using(DB).create(
                    reference=_new_reference(kind.prefix, campus_today()), idempotency_key=idempotency_key,
                    recorded_by=auth.account, acting_role_id=auth.acting_role_id, evidence=stored, **values)
                FinanceAuditLog.objects.using(DB).create(
                    actor_account=auth.account, acting_role_id=auth.acting_role_id,
                    action=f"finance.{kind.name}.record", entity_type=f"finance_{kind.name}", entity_id=entry.pk,
                    semester_id=semester.pk, old_value=None,
                    new_value={"reference": entry.reference, "amount": operations.money(amount),
                               kind.date_field: business_date.isoformat(),
                               **{name: values[name] for name in values if name not in ("semester_id", "amount",
                                                                                         kind.date_field, "corrects_id")},
                               "evidence_id": stored.pk if stored else None,
                               "evidence_sha256": stored.sha256 if stored else None,
                               "corrects_reversal_id": corrects_id},
                    reason=f"corrected {kind.audit_reason}" if corrects_id else kind.audit_reason)
    except IntegrityError as exc:
        # A concurrent duplicate of the same confirmation, a second replacement for one reversal, or a rare reference
        # collision; nothing was written.
        existing = kind.model.objects.using(DB).filter(idempotency_key=idempotency_key).first()
        if existing is None:
            if corrects_id is not None and kind.model.objects.using(DB).filter(corrects_id=corrects_id).exists():
                raise FinanceConflict("already_corrected") from exc
            raise FinanceConflict("state_changed") from exc
        entry, replayed = _replay(kind, existing, getattr(actor, "pk", None), values, evidence_sha), True
        access.authorize(actor, codes, gate=kind.gate)
    return {"replayed": replayed, "entry": entry_payload(kind, _rows(kind).get(pk=entry.pk))}


def record_expense(*, actor, semester_id, category, description, amount, expense_date, idempotency_key,
                   evidence=None, corrects_reversal_id=None):
    return record_entry(EXPENSE, actor=actor, semester_id=semester_id, amount=amount, idempotency_key=idempotency_key,
                        evidence_file=evidence, corrects_reversal_id=corrects_reversal_id, category=category,
                        description=description, expense_date=expense_date)


def record_revenue(*, actor, semester_id, source, description, amount, revenue_date, idempotency_key, evidence=None,
                   corrects_reversal_id=None):
    return record_entry(REVENUE, actor=actor, semester_id=semester_id, amount=amount, idempotency_key=idempotency_key,
                        evidence_file=evidence, corrects_reversal_id=corrects_reversal_id, source=source,
                        description=description, revenue_date=revenue_date)


# ---- Reads -----------------------------------------------------------------------------------------------

def _filtered(kind, semester, start, end, q=None, category=None):
    rows = _rows(kind).filter(semester=semester)
    if start:
        rows = rows.filter(**{f"{kind.date_field}__gte": start})
    if end:
        rows = rows.filter(**{f"{kind.date_field}__lte": end})
    if category:
        rows = rows.filter(category=category)
    for word in (q.split()[:6] if q else ()):
        condition = (Q(recorded_by__school_id__icontains=word) | Q(recorded_by__profile__first_name__icontains=word)
                     | Q(recorded_by__profile__last_name__icontains=word))
        for field in kind.search_fields:
            condition |= Q(**{f"{field}__icontains": word})
        rows = rows.filter(condition)
    return rows


def valid_rows(kind, rows):
    """Entries that count toward totals: every entry without a FIN-06 reversal."""
    return rows.filter(reversal__isnull=True)


def list_entries(kind, *, actor, semester_id, q=None, category=None, date_from=None, date_to=None, page=None):
    auth = access.authorize_ledger_reads(actor, kind.gate)
    semester = operations.load_semester(semester_id)
    q, page = operations.parse_search(q), operations.parse_page(page)
    start, end = operations.parse_range(date_from, date_to)
    if category is not None:
        if kind is not EXPENSE:  # only expenses have categories
            raise FinanceInvalid({"category": "invalid"})
        category = parse_category(category)
    rows = _filtered(kind, semester, start, end, q, category)
    totals = valid_rows(kind, rows).aggregate(total=Sum("amount"), count=Count("pk"))
    offset = (page - 1) * PAGE_SIZE
    ordered = rows.order_by(f"-{kind.date_field}", "-recorded_at", "-pk")[offset:offset + PAGE_SIZE]
    return {"semester": operations.period_ref(semester), "viewer": {"mode": auth.mode},
            "filters": {"date_from": operations.iso(start), "date_to": operations.iso(end)},
            "page": page, "page_size": PAGE_SIZE, "total": rows.count(), "valid_count": totals["count"],
            "total_amount": operations.money(totals["total"] or ZERO),
            "results": [entry_payload(kind, row) for row in ordered],
            "recording": record_action(kind, actor, semester), **correction_hint(kind, actor, semester)}


def record_action(kind, actor, semester):
    """Display hint for the Record button (the POST re-authorizes everything)."""
    try:
        access.authorize(actor, kind.record_codes(False), gate=kind.gate)
    except (access.FinanceDenied, access.FinanceUnavailable):
        return {"status": "unavailable", "reason": "not_authorized"}
    if semester.status == SemesterStatus.ARCHIVED:
        return {"status": "unavailable", "reason": "period_archived"}
    if semester.status not in OPEN_STATUSES:
        return {"status": "unavailable", "reason": "period_not_open"}
    can_attach = True
    if kind.record_codes(True) != kind.record_codes(False):
        try:
            access.authorize(actor, kind.record_codes(True), gate=kind.gate)
        except (access.FinanceDenied, access.FinanceUnavailable):
            can_attach = False
    return {"status": "available", "can_attach_evidence": can_attach}


def correction_hint(kind, actor, semester):
    """FIN-06 ``correction`` hint, present only with the corrections switch (FIN-04/05 payloads unchanged)."""
    return {"correction": correction_action(kind, actor, semester)} if kind.correction_gate() else {}


def correction_action(kind, actor, semester):
    """FIN-06 display hint for the Reverse action (the POST re-authorizes everything)."""
    try:
        access.authorize(actor, kind.record_codes(False), gate=kind.correction_gate)
    except (access.FinanceDenied, access.FinanceUnavailable):
        return {"status": "unavailable", "reason": "not_authorized"}
    if semester.status == SemesterStatus.ARCHIVED:
        return {"status": "unavailable", "reason": "period_archived"}
    return {"status": "available"}


def entry_detail(kind, *, actor, entry_id):
    access.authorize_ledger_reads(actor, kind.gate)
    row = _rows(kind).select_related("semester__school_year").filter(pk=operations.parse_id(entry_id)).first()
    if row is None:
        raise FinanceNotFound()
    return {**entry_payload(kind, row), "semester": operations.period_ref(row.semester),
            **correction_hint(kind, actor, row.semester)}


def evidence_file(*, actor, evidence_id):
    """The private evidence bytes of one ledger entry, for an authorized Treasurer ledger reader."""
    evidence_id = operations.parse_id(evidence_id)
    for kind in KINDS.values():
        owner = kind.model.objects.using(DB).filter(evidence_id=evidence_id).values("reference").first()
        if owner is not None:
            access.authorize_ledger_reads(actor, kind.gate)
            data, file_type, sha = evidence.read(evidence_id)
            return data, file_type, sha, f"{owner['reference']}-evidence.{evidence.EXTENSIONS[file_type]}"
    # Unknown or unattached: authorize against any enabled ledger first so the answer reveals nothing.
    gates = [kind.gate for kind in KINDS.values() if kind.gate()]
    if not gates:
        raise access.FinanceUnavailable("This financial feature is not activated.")
    access.authorize_ledger_reads(actor, gates[0])
    raise FinanceNotFound()


def totals(kind, semester, start=None, end=None):
    """Valid entries of the semester within campus business dates: (Decimal total, count)."""
    rows = valid_rows(kind, _filtered(kind, semester, start, end))
    agg = rows.aggregate(total=Sum("amount"), count=Count("pk"))
    return agg["total"] or ZERO, agg["count"]
