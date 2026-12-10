"""WF-07 FIN-08 financial reports in the existing Reports module (read only; default-off).

Six reports, generated on request and never persisted (no draft, finalization or routine approval):

* ``collection``      - fee obligations (current position), collections in the selected dates and outstanding balances;
* ``expenses``        - expenses with their categories;
* ``revenue``         - other organizational income (never fee payments);
* ``transactions``    - the chronological journal of payments, expenses and revenue, their reversals and corrections;
* ``summary``         - collections, other revenue, expenses and net cash inflow, with the current fee position;
* ``student_history`` - one Student's obligations, payments and receipts (Treasurer only).

Calculation rules (the FIN-01 to FIN-06 ledger architecture, reused, never re-implemented differently):

1. Exact ``Decimal`` arithmetic; money is serialized as fixed two-decimal strings.
2. Activity is dated by its business date: a payment by its recording time in campus (Asia/Manila) days, an expense by
   ``expense_date`` and other revenue by ``revenue_date``. Date filters scope ACTIVITY only.
3. Reversals are applied as known at generation time: an entry reversed at any time (even after the selected dates)
   is excluded from every valid total, exactly like the FIN-01 overview. ``gross`` is every entry recorded in the
   dates, ``reversed`` the part of it that is now reversed, ``net`` (= gross - reversed) the valid total.
4. Reversal EVENTS are listed by their own date (``reversed_at``) for information only; they are never subtracted a
   second time. A corrected (replacement) entry is an ordinary entry and counts once, on its own date.
5. Collections = valid organizational-fee payments; other revenue = valid non-fee income; expenses = valid
   expenditures. Net cash inflow = collections + other revenue - expenses: there is no opening balance, so it is
   NOT cash on hand.
6. The fee position (assessed fees, amount paid, outstanding = fee - valid payments, settlement counts) is the CURRENT
   obligation state at generation time, whatever the dates; it is never mixed with date-filtered activity. Each
   report verifies the settlement projection against the valid ledger and reports any mismatch.

Authorization (apps.finance.access.authorize_report): Treasurers need ``reports.financial.generate`` and the read code
of the underlying records (Explicit Deny of either refuses); SSG Advisors need ``reports.monitoring.financial.read``
and their monitoring code, and receive aggregate or redacted projections only (no student identity, receipt number,
free text, reason, account, signature or evidence). Every request authorizes again; the PDF is rendered by the
client from this authorized response, and a download first re-requests the report and compares its fingerprint.
"""

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal

from django.db import DEFAULT_DB_ALIAS
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.academic.lifecycle import CAMPUS_TZ
from apps.academic.models import Course, SchoolYear, Section, Semester, SemesterParticipation
from apps.academic.teaching import _full_name
from apps.accounts.models import Account

from . import access, ledger, operations, payments
from .access import FinanceInvalid
from .models import ExpenseCategory, FeeObligation, FeePayment, FeePaymentReversal, ObligationStatus

DB = DEFAULT_DB_ALIAS
ZERO = Decimal("0.00")
MAX_ROWS = 1500  # a larger report is refused (narrow the filters), never truncated
LOOKUP_LIMIT = 20
MAX_SCHOOL_YEARS = 20
TITLES = {
    "collection": "Collection report",
    "expenses": "Expense report",
    "revenue": "Revenue report",
    "transactions": "Transaction report",
    "summary": "Financial summary",
    "student_history": "Student payment history",
}
_COMMON = frozenset({"semester_id", "school_year_id", "date_from", "date_to"})
FILTERS = {
    "collection": _COMMON | {"course_id", "section_id", "status"},
    "expenses": _COMMON | {"category"},
    "revenue": _COMMON,
    "transactions": _COMMON | {"kind", "category", "course_id", "section_id"},
    "summary": _COMMON,
    "student_history": _COMMON | {"student_id"},
}
QUERY_FIELDS = tuple(sorted(set().union(*FILTERS.values())))
TRANSACTION_KINDS = ("all", "payments", "expenses", "revenue")
BASIS = {
    "activity": "Activity is dated by business date (payments: recording time in campus days; expenses and revenue: "
                "their entry dates).",
    "reversals": "Entries reversed at any time up to generation are excluded from valid totals; reversal events are "
                 "listed by their own date for information only.",
    "position": "Assessed fees, amounts paid and outstanding balances are the current position at generation time.",
    "net_cash_inflow": "Net cash inflow = collections + other revenue - expenses. It excludes any opening balance and "
                       "is not cash on hand.",
}
m = operations.money


@dataclass(frozen=True)
class Scope:
    kind: str  # semester | school_year | all_periods
    semesters: tuple | None
    school_year: SchoolYear | None

    def filter(self, rows, field="semester"):
        return rows if self.semesters is None else rows.filter(**{f"{field}__in": [s.pk for s in self.semesters]})

    def payload(self):
        semester = self.semesters[0] if self.kind == "semester" else None
        return {"kind": self.kind,
                "semester": operations.period_ref(semester) if semester else None,
                "school_year": (None if self.school_year is None
                                else {"school_year_id": self.school_year.pk, "label": self.school_year.label}),
                "semesters": [operations.period_ref(s) for s in self.semesters] if self.semesters is not None else None}


@dataclass(frozen=True)
class Filters:
    start: object = None
    end: object = None
    course: Course | None = None
    section: Section | None = None
    status: str | None = None
    category: str | None = None
    kind: str | None = None
    student: Account | None = None

    def payload(self):
        return {
            "date_from": operations.iso(self.start), "date_to": operations.iso(self.end),
            "course": None if self.course is None else {"course_id": self.course.pk, "code": self.course.code},
            "section": operations.section_label(self.section),
            "status": self.status, "category": self.category,
            "category_label": ExpenseCategory(self.category).label if self.category else None,
            "kind": self.kind,
            "student": None if self.student is None else operations.student_ref(self.student),
        }


# ---- Parsing ---------------------------------------------------------------------------------------------

def _scope(semester_id, school_year_id, *, optional):
    semester_id = operations.parse_query_id(semester_id, "semester_id")
    school_year_id = operations.parse_query_id(school_year_id, "school_year_id")
    if semester_id and school_year_id:
        raise FinanceInvalid({"school_year_id": "choose_one"})
    if semester_id:
        semester = Semester.objects.using(DB).select_related("school_year").filter(pk=semester_id).first()
        if semester is None:
            raise FinanceInvalid({"semester_id": "invalid"})
        return Scope("semester", (semester,), semester.school_year)
    if school_year_id:
        year = SchoolYear.objects.using(DB).filter(pk=school_year_id).first()
        if year is None:
            raise FinanceInvalid({"school_year_id": "invalid"})
        return Scope("school_year", tuple(Semester.objects.using(DB).select_related("school_year")
                                          .filter(school_year=year).order_by("term")), year)
    if optional:
        return Scope("all_periods", None, None)
    raise FinanceInvalid({"semester_id": "required"})


def _filters(report_type, auth, raw):
    supplied = {name for name, value in raw.items() if value is not None}
    extra = sorted(supplied - FILTERS[report_type])
    if extra:
        raise FinanceInvalid({extra[0]: "not_applicable"})
    advisor = auth.mode == access.MONITOR_MODE
    start, end = operations.parse_range(raw.get("date_from"), raw.get("date_to"))
    course = section = student = None
    course_id = operations.parse_query_id(raw.get("course_id"), "course_id")
    if course_id:
        course = Course.objects.using(DB).filter(pk=course_id).first()
        if course is None:
            raise FinanceInvalid({"course_id": "invalid"})
    section_id = operations.parse_query_id(raw.get("section_id"), "section_id")
    if section_id:
        section = Section.objects.using(DB).select_related("course").filter(pk=section_id).first()
        if section is None or (course is not None and section.course_id != course.pk):
            raise FinanceInvalid({"section_id": "invalid"})
    status = raw.get("status")
    if status is not None and status not in operations.STATUS_FILTERS:
        raise FinanceInvalid({"status": "invalid"})
    kind = raw.get("kind")
    if kind is not None and kind not in TRANSACTION_KINDS:
        raise FinanceInvalid({"kind": "invalid"})
    if report_type == "transactions":
        kind = kind or "all"
    category = raw.get("category")
    if category is not None:
        category = ledger.parse_category(category)
    if report_type == "transactions":
        if category is not None and kind != "expenses":
            raise FinanceInvalid({"category": "not_applicable"})  # only expenses have categories
        if (course or section) and kind != "payments":
            raise FinanceInvalid({"course_id" if course else "section_id": "not_applicable"})  # fees only
    if report_type == "student_history":
        if advisor:
            raise FinanceInvalid({"student_id": "not_applicable"})
        student_id = operations.parse_query_id(raw.get("student_id"), "student_id")
        if student_id is None:
            raise FinanceInvalid({"student_id": "required"})
        student = (Account.objects.using(DB).select_related("profile")
                   .filter(pk=student_id, fee_obligations__isnull=False).distinct().first())
        if student is None:
            raise FinanceInvalid({"student_id": "invalid"})
    return Filters(start, end, course, section, status, category, kind, student)


def _bound(count):
    if count > MAX_ROWS:
        raise FinanceInvalid({"report": "too_many_rows"})


# ---- Shared ledger queries --------------------------------------------------------------------------------

def _in_campus_days(rows, field, start, end):
    lower, upper = operations._utc_bounds(start, end)
    if lower:
        rows = rows.filter(**{f"{field}__gte": lower})
    if upper:
        rows = rows.filter(**{f"{field}__lt": upper})
    return rows


def _payments(scope, f, *, participations=None):
    rows = _in_campus_days(scope.filter(FeePayment.objects.using(DB)), "recorded_at", f.start, f.end)
    if f.course:
        rows = rows.filter(obligation__participation__course=f.course)
    if f.section:
        rows = rows.filter(obligation__participation__section=f.section)
    if f.student:
        rows = rows.filter(student=f.student)
    if participations is not None:
        rows = rows.filter(obligation__participation__in=participations)
    return rows


def _payment_reversals(scope, f):
    rows = _in_campus_days(scope.filter(FeePaymentReversal.objects.using(DB)), "reversed_at", f.start, f.end)
    if f.course:
        rows = rows.filter(obligation__participation__course=f.course)
    if f.section:
        rows = rows.filter(obligation__participation__section=f.section)
    return rows


def _entries(kind, scope, f):
    rows = scope.filter(kind.model.objects.using(DB))
    if f.start:
        rows = rows.filter(**{f"{kind.date_field}__gte": f.start})
    if f.end:
        rows = rows.filter(**{f"{kind.date_field}__lte": f.end})
    if f.category and kind is ledger.EXPENSE:
        rows = rows.filter(category=f.category)
    return rows


def _entry_reversals(kind, scope, f):
    rows = _in_campus_days(scope.filter(kind.reversal_model.objects.using(DB)), "reversed_at", f.start, f.end)
    if f.category and kind is ledger.EXPENSE:
        rows = rows.filter(expense__category=f.category)
    return rows


def _split(rows):
    """Gross recorded, reversed (as known now) and net valid amounts of original entries: nothing counted twice."""
    agg = rows.aggregate(gross=Sum("amount"), count=Count("pk"),
                         reversed=Sum("amount", filter=Q(reversal__isnull=False)),
                         reversed_count=Count("pk", filter=Q(reversal__isnull=False)))
    gross, rev = agg["gross"] or ZERO, agg["reversed"] or ZERO
    return {"gross": m(gross), "gross_count": agg["count"], "reversed": m(rev), "reversed_count": agg["reversed_count"],
            "net": m(gross - rev), "net_count": agg["count"] - agg["reversed_count"]}


def _events(rows):
    agg = rows.aggregate(total=Sum("amount"), count=Count("pk"))
    return {"amount": m(agg["total"] or ZERO), "count": agg["count"]}


def _categories(rows):
    found = {row["category"]: row for row in (ledger.valid_rows(ledger.EXPENSE, rows).order_by()
                                               .values("category").annotate(total=Sum("amount"), count=Count("pk")))}
    return [{"category": value, "label": label, "amount": m(found.get(value, {}).get("total") or ZERO),
             "count": found.get(value, {}).get("count", 0)} for value, label in ExpenseCategory.choices]


def _net_inflow(collections, revenue, expenses):
    amount = Decimal(collections["net"]) + Decimal(revenue["net"]) - Decimal(expenses["net"])
    return {"amount": m(amount), "basis": "collections_plus_revenue_minus_expenses", "excludes": ["opening_balance"],
            "is_cash_on_hand": False}


def _position(obligations, participations):
    agg = obligations.aggregate(
        count=Count("pk"), fee=Sum("amount"), paid=Sum("paid_amount"),
        paid_count=Count("pk", filter=Q(status=ObligationStatus.PAID)),
        partial_count=Count("pk", filter=Q(status=ObligationStatus.PARTIAL)),
        unpaid_count=Count("pk", filter=Q(status=ObligationStatus.UNPAID)),
        zero_fee_count=Count("pk", filter=Q(amount=ZERO)))
    fee, paid = agg["fee"] or ZERO, agg["paid"] or ZERO
    return {"scope": "current", "total_obligations": m(fee), "collected": m(paid), "outstanding": m(fee - paid),
            "obligation_count": agg["count"], "paid_count": agg["paid_count"], "partial_count": agg["partial_count"],
            "unpaid_count": agg["unpaid_count"], "zero_fee_count": agg["zero_fee_count"],
            "participation_count": participations.count(),
            "missing_obligation_count": participations.filter(fee_obligation__isnull=True).count()}


def _integrity(obligations):
    """Settlement projection versus the valid payment ledger (the FIN-03/06 write-time invariant, re-checked)."""
    sums = dict(payments.valid_payments(FeePayment.objects.using(DB).filter(obligation__in=obligations.values("pk")))
                .order_by().values("obligation_id").annotate(total=Sum("amount")).values_list("obligation_id", "total"))
    mismatches = sum(1 for pk, paid in obligations.values_list("pk", "paid_amount").iterator()
                     if (sums.get(pk) or ZERO) != paid)
    return {"consistent": mismatches == 0, "mismatch_count": mismatches}


def _campus_date(value):
    return value.astimezone(CAMPUS_TZ).date().isoformat()


def _name(account):
    return _full_name(account) or account.school_id


# ---- Collection report ------------------------------------------------------------------------------------

def _collection(auth, scope, f):
    advisor = auth.mode == access.MONITOR_MODE
    parts = scope.filter(SemesterParticipation.objects.using(DB))
    if f.course:
        parts = parts.filter(course=f.course)
    if f.section:
        parts = parts.filter(section=f.section)
    if f.status == "missing":
        parts = parts.filter(fee_obligation__isnull=True)
    elif f.status:
        parts = parts.filter(fee_obligation__status=operations.STATUS_FILTERS[f.status])
    if not advisor:
        _bound(parts.count())
    obligations = FeeObligation.objects.using(DB).filter(participation__in=parts.values("pk"))
    in_range = _payments(scope, f, participations=parts.values("pk"))
    by_obligation = {row["obligation_id"]: row for row in (
        in_range.order_by().values("obligation_id")
        .annotate(gross=Sum("amount"), reversed=Sum("amount", filter=Q(reversal__isnull=False))))}
    dated = bool(f.start or f.end)
    semesters = {s.pk: s for s in (scope.semesters or ())}
    groups, rows = {}, []
    ordered = (parts.select_related("student__profile", "semester__school_year", "course", "section__course",
                                    "fee_obligation")
               .order_by("semester__school_year__start_year", "semester__term", "course__code", "year_level",
                         "section__section_letter", "student__profile__last_name", "student__profile__first_name",
                         "student__school_id", "pk"))
    for p in ordered.iterator():
        semesters.setdefault(p.semester_id, p.semester)
        obligation = getattr(p, "fee_obligation", None)
        figures = operations.obligation_figures(obligation)
        activity = by_obligation.get(obligation.pk) if obligation is not None else None
        collected = (activity["gross"] - (activity["reversed"] or ZERO)) if activity else ZERO
        key = (p.semester_id, p.course.code, p.year_level, p.section_id)
        group = groups.setdefault(key, {
            "semester_id": p.semester_id, "semester_label": f"{p.semester.label}, {p.semester.school_year.label}",
            "course_code": p.course.code, "year_level": p.year_level, "section": operations.section_label(p.section),
            "student_count": 0, "missing_obligation_count": 0, "paid_count": 0, "partial_count": 0, "unpaid_count": 0,
            "zero_fee_count": 0, "fee": ZERO, "paid": ZERO, "collected_in_range": ZERO})
        group["student_count"] += 1
        if obligation is None:
            group["missing_obligation_count"] += 1
        else:
            group[{"Paid": "paid_count", "Partial": "partial_count", "Unpaid": "unpaid_count"}[obligation.status]] += 1
            group["zero_fee_count"] += obligation.amount == ZERO
            group["fee"] += obligation.amount
            group["paid"] += obligation.paid_amount
            group["collected_in_range"] += collected
        if not advisor:
            rows.append({"participation_id": p.pk, "student": operations.student_ref(p.student),
                         "semester_label": group["semester_label"], "course_code": p.course.code,
                         "year_level": p.year_level, "section": operations.section_label(p.section),
                         "fee": figures["fee"], "paid": figures["paid"], "balance": figures["balance"],
                         "status": figures["status"], "zero_fee": figures["zero_fee"],
                         "collected_in_range": m(collected) if dated and obligation is not None else None})
    group_rows = []
    for group in groups.values():
        fee, paid = group.pop("fee"), group.pop("paid")
        in_dates = group.pop("collected_in_range")
        group_rows.append({**group, "fee": m(fee), "paid": m(paid), "outstanding": m(fee - paid),
                           "collected_in_range": m(in_dates) if dated else None})
    return {"position": _position(obligations, parts), "activity": {"collections": _split(in_range)},
            "groups": group_rows, "records": None if advisor else rows, "integrity": _integrity(obligations),
            "record_count": len(rows) if not advisor else len(group_rows)}


# ---- Expense and revenue reports ---------------------------------------------------------------------------

def _entry_row(kind, entry, advisor):
    reversal = payments.one(entry, "reversal")
    row = {"reference": entry.reference, "date": operations.iso(getattr(entry, kind.date_field)),
           "amount": m(entry.amount), "validity": "valid" if reversal is None else "reversed",
           "reversal": None if reversal is None else {"reference": reversal.reference,
                                                      "reversed_on": _campus_date(reversal.reversed_at)}}
    if kind is ledger.EXPENSE:
        row["category"] = entry.category
        row["category_label"] = ExpenseCategory(entry.category).label
    if advisor:
        return row
    if reversal is not None:
        row["reversal"].update({"reason": reversal.reason, "reversed_by": _name(reversal.reversed_by),
                                "reversed_at": operations.iso(reversal.reversed_at)})
    corrected = entry.corrects
    row.update({"description": entry.description, "recorded_by": _name(entry.recorded_by),
                "recorded_at": operations.iso(entry.recorded_at), "has_evidence": entry.evidence_id is not None,
                "corrects": None if corrected is None else getattr(corrected, kind.reversal_field).reference})
    if kind is ledger.REVENUE:
        row["source"] = entry.source
    return row


def _ledger_report(kind, auth, scope, f):
    advisor = auth.mode == access.MONITOR_MODE
    rows = _entries(kind, scope, f)
    _bound(rows.count())
    ordered = (rows.select_related("recorded_by__profile", "reversal__reversed_by__profile",
                                   f"corrects__{kind.reversal_field}")
               .order_by(kind.date_field, "recorded_at", "pk"))
    result = {"activity": {"entries": _split(rows), "reversal_events": _events(_entry_reversals(kind, scope, f))},
              "records": [_entry_row(kind, entry, advisor) for entry in ordered.iterator()]}
    if kind is ledger.EXPENSE:
        result["categories"] = _categories(rows)
    result["record_count"] = len(result["records"])
    return result


# ---- Transaction report -----------------------------------------------------------------------------------

def _payment_event(row, advisor):
    reversal = payments.one(row, "reversal")
    event = {"entry": "transaction", "kind": "payment", "reference": row.reference,
             "date": _campus_date(row.recorded_at), "amount": m(row.amount),
             "validity": "valid" if reversal is None else "reversed",
             "reversal_reference": None if reversal is None else reversal.reference, "original_reference": None,
             "category_label": None, "_at": row.recorded_at}
    if not advisor:
        receipt = payments.one(row, "receipt")
        event.update({"time": operations.iso(row.recorded_at),
                      "details": f"Organizational fee: {_name(row.student)} ({row.student.school_id})",
                      "receipt_number": None if receipt is None else receipt.receipt_number,
                      "recorded_by": _name(row.processed_by),
                      "corrects": None if row.corrects is None else row.corrects.payment.reference})
    return event


def _payment_reversal_event(row, advisor):
    event = {"entry": "reversal", "kind": "payment", "reference": row.reference, "date": _campus_date(row.reversed_at),
             "amount": m(row.amount), "validity": None, "reversal_reference": None,
             "original_reference": row.payment.reference, "category_label": None, "_at": row.reversed_at}
    if not advisor:
        event.update({"time": operations.iso(row.reversed_at), "details": f"Reversal: {row.reason}",
                      "receipt_number": None, "recorded_by": _name(row.reversed_by), "corrects": None})
    return event


def _entry_event(kind):
    def build(row, advisor):
        reversal = payments.one(row, "reversal")
        event = {"entry": "transaction", "kind": kind.name, "reference": row.reference,
                 "date": operations.iso(getattr(row, kind.date_field)), "amount": m(row.amount),
                 "validity": "valid" if reversal is None else "reversed",
                 "reversal_reference": None if reversal is None else reversal.reference, "original_reference": None,
                 "category_label": ExpenseCategory(row.category).label if kind is ledger.EXPENSE else None,
                 "_at": row.recorded_at, "_date": getattr(row, kind.date_field)}
        if not advisor:
            text = (f"{ExpenseCategory(row.category).label}: {row.description}" if kind is ledger.EXPENSE
                    else f"{row.source}: {row.description}")
            corrected = row.corrects
            event.update({"time": operations.iso(row.recorded_at), "details": text, "receipt_number": None,
                          "recorded_by": _name(row.recorded_by),
                          "corrects": None if corrected is None else getattr(corrected, kind.reversal_field).reference})
        return event
    return build


def _entry_reversal_event(kind):
    def build(row, advisor):
        original = getattr(row, kind.reversal_field)
        event = {"entry": "reversal", "kind": kind.name, "reference": row.reference,
                 "date": _campus_date(row.reversed_at), "amount": m(row.amount), "validity": None,
                 "reversal_reference": None, "original_reference": original.reference,
                 "category_label": ExpenseCategory(original.category).label if kind is ledger.EXPENSE else None,
                 "_at": row.reversed_at}
        if not advisor:
            event.update({"time": operations.iso(row.reversed_at), "details": f"Reversal: {row.reason}",
                          "receipt_number": None, "recorded_by": _name(row.reversed_by), "corrects": None})
        return event
    return build


def _transactions(auth, scope, f):
    advisor = auth.mode == access.MONITOR_MODE
    kinds = ("payments", "revenue", "expenses") if f.kind == "all" else (f.kind,)
    sources = []
    if "payments" in kinds:
        sources.append(("collections", _payments(scope, f).select_related(
            "student__profile", "receipt", "processed_by__profile", "reversal", "corrects__payment"),
            _payment_reversals(scope, f).select_related("payment", "reversed_by__profile"),
            _payment_event, _payment_reversal_event))
    for name, kind in (("revenue", ledger.REVENUE), ("expenses", ledger.EXPENSE)):
        if name in kinds:
            sources.append((name if name == "expenses" else "other_revenue",
                            _entries(kind, scope, f).select_related("recorded_by__profile", "reversal",
                                                                    f"corrects__{kind.reversal_field}"),
                            _entry_reversals(kind, scope, f).select_related(kind.reversal_field, "reversed_by__profile"),
                            _entry_event(kind), _entry_reversal_event(kind)))
    _bound(sum(originals.count() + reversals.count() for _, originals, reversals, _, _ in sources))
    events, totals = [], {}
    for key, originals, reversals, build, build_reversal in sources:
        totals[key] = {**_split(originals), "reversal_events": _events(reversals)}
        events.extend(build(row, advisor) for row in originals.iterator())
        events.extend(build_reversal(row, advisor) for row in reversals.iterator())
    events.sort(key=lambda e: (e["date"], e["_at"], e["entry"] == "reversal", e["reference"]))
    for event in events:
        event.pop("_at", None)
        event.pop("_date", None)
    result = {"activity": totals, "records": events, "record_count": len(events)}
    if f.kind == "all":
        result["net_cash_inflow"] = _net_inflow(totals["collections"], totals["other_revenue"], totals["expenses"])
    return result


# ---- Financial summary ------------------------------------------------------------------------------------

def _period_summary(scope, f):
    collections = _split(_payments(scope, f))
    revenue = _split(_entries(ledger.REVENUE, scope, f))
    expenses = _split(_entries(ledger.EXPENSE, scope, f))
    return {"collections": collections, "other_revenue": revenue, "expenses": expenses,
            "net_cash_inflow": _net_inflow(collections, revenue, expenses)}


def _summary(auth, scope, f):
    parts = scope.filter(SemesterParticipation.objects.using(DB))
    obligations = scope.filter(FeeObligation.objects.using(DB))
    activity = _period_summary(scope, f)
    activity["reversal_events"] = {"payments": _events(_payment_reversals(scope, f)),
                                   "other_revenue": _events(_entry_reversals(ledger.REVENUE, scope, f)),
                                   "expenses": _events(_entry_reversals(ledger.EXPENSE, scope, f))}
    periods = []
    for semester in scope.semesters:  # the summary always has a semester or school-year scope
        one = Scope("semester", (semester,), semester.school_year)
        periods.append({"semester": operations.period_ref(semester), **_period_summary(one, f),
                        "position": _position(one.filter(FeeObligation.objects.using(DB)),
                                              one.filter(SemesterParticipation.objects.using(DB)))})
    return {"activity": activity, "categories": _categories(_entries(ledger.EXPENSE, scope, f)),
            "position": _position(obligations, parts), "periods": periods, "integrity": _integrity(obligations),
            "record_count": len(periods)}


# ---- Student payment history ------------------------------------------------------------------------------

def _student_history(auth, scope, f):
    obligations = scope.filter(FeeObligation.objects.using(DB).filter(student=f.student))
    rows = _payments(scope, f).filter(obligation__in=obligations.values("pk"))
    _bound(obligations.count() + rows.count())
    history = {}
    for payment in (rows.select_related(*payments.PAYMENT_JOINS).order_by("obligation_id", "sequence").iterator()):
        receipt = payments.one(payment, "receipt")
        reversal = payments.one(payment, "reversal")
        history.setdefault(payment.obligation_id, []).append({
            "reference": payment.reference, "recorded_at": operations.iso(payment.recorded_at),
            "date": _campus_date(payment.recorded_at), "amount": m(payment.amount),
            "balance_before": m(payment.balance_before), "balance_after": m(payment.balance_after),
            "method": payment.method, "processed_by": _name(payment.processed_by),
            "receipt_number": None if receipt is None else receipt.receipt_number,
            "validity": "valid" if reversal is None else "reversed",
            "reversal": None if reversal is None else {
                "reference": reversal.reference, "reversed_at": operations.iso(reversal.reversed_at),
                "reason": reversal.reason, "reversed_by": _name(reversal.reversed_by)},
            "corrects": None if payment.corrects is None else payment.corrects.payment.reference})
    results = []
    for obligation in (obligations.select_related("semester__school_year", "participation__course",
                                                  "participation__section__course")
                       .order_by("semester__school_year__start_year", "semester__term")):
        participation = obligation.participation
        results.append({**operations.obligation_figures(obligation),
                        "semester": operations.period_ref(obligation.semester),
                        "course_code": participation.course.code, "year_level": participation.year_level,
                        "section": operations.section_label(participation.section),
                        "settled_at": operations.iso(obligation.settled_at),
                        "payments": history.get(obligation.pk, [])})
    position = _position(obligations, scope.filter(SemesterParticipation.objects.using(DB).filter(student=f.student)))
    return {"position": position, "activity": {"payments": _split(rows)}, "obligations": results,
            "integrity": _integrity(obligations), "record_count": sum(len(r["payments"]) for r in results) + len(results)}


BUILDERS = {
    "collection": _collection,
    "expenses": lambda auth, scope, f: _ledger_report(ledger.EXPENSE, auth, scope, f),
    "revenue": lambda auth, scope, f: _ledger_report(ledger.REVENUE, auth, scope, f),
    "transactions": _transactions,
    "summary": _summary,
    "student_history": _student_history,
}


# ---- Entry points -------------------------------------------------------------------------------------------

def fingerprint(body):
    """SHA-256 of the report content (everything except the generation time), for the download re-check."""
    content = {key: value for key, value in body.items() if key != "generated"}
    raw = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate(*, actor, report_type, **raw):
    """One authorized report: metadata, filters, records and totals (never persisted)."""
    if report_type not in TITLES:
        raise access.FinanceNotFound()
    auth = access.authorize_report(actor, report_type)
    scope = _scope(raw.get("semester_id"), raw.get("school_year_id"), optional=report_type == "student_history")
    filters = _filters(report_type, auth, raw)
    data = BUILDERS[report_type](auth, scope, filters)
    body = {
        "report": {"type": report_type, "title": TITLES[report_type], "currency": "PHP",
                   "redacted": auth.mode == access.MONITOR_MODE},
        "viewer": {"mode": auth.mode},
        "scope": scope.payload(), "filters": filters.payload(), "basis": BASIS, **data,
    }
    body["fingerprint"] = fingerprint(body)
    body["generated"] = {"at": operations.iso(timezone.now()),
                         "by": {"full_name": _name(auth.account), "ctug_id": auth.account.school_id},
                         "role": access.ADVISOR if auth.mode == access.MONITOR_MODE else access.TREASURER}
    return body


def options(*, actor, semester_id=None, school_year_id=None):
    """Report filter choices for the authorized viewer: report types, periods, categories and, for a selected
    period, the courses and class sections that have finalized participations there."""
    allowed = access.allowed_report_types(actor)
    if not allowed:
        access.authorize_report(actor, "summary")  # raises the specific refusal
    scope = _scope(semester_id, school_year_id, optional=True)
    years = list(SchoolYear.objects.using(DB).order_by("-start_year")[:MAX_SCHOOL_YEARS])
    semesters = (Semester.objects.using(DB).select_related("school_year")
                 .filter(school_year__in=years).order_by("-school_year__start_year", "-term"))
    by_year = {}
    for semester in semesters:
        by_year.setdefault(semester.school_year_id, []).append(operations.period_ref(semester))
    parts = scope.filter(SemesterParticipation.objects.using(DB)) if scope.semesters is not None else None
    courses = sections = []
    if parts is not None:
        courses = [{"course_id": c.pk, "code": c.code, "name": c.name} for c in
                   Course.objects.using(DB).filter(pk__in=parts.values("course_id")).order_by("code")]
        sections = [operations.section_label(s) | {"course_id": s.course_id} for s in
                    Section.objects.using(DB).select_related("course").filter(pk__in=parts.values("section_id"))
                    .order_by("course__code", "year_level", "section_letter")]
    return {"types": [{"type": t, "title": TITLES[t]} for t in TITLES if t in allowed],
            "school_years": [{"school_year_id": y.pk, "label": y.label, "semesters": by_year.get(y.pk, [])}
                             for y in years],
            "categories": [{"category": value, "label": label} for value, label in ExpenseCategory.choices],
            "statuses": list(operations.STATUS_FILTERS), "kinds": list(TRANSACTION_KINDS),
            "courses": courses, "sections": sections, "max_rows": MAX_ROWS}


def students(*, actor, q=None):
    """Student lookup for the payment history report (Treasurer only): accounts with a fee obligation."""
    access.authorize_report(actor, "student_history")
    q = operations.parse_search(q)
    if not q or len(q) < 2:
        raise FinanceInvalid({"q": "required"})
    rows = Account.objects.using(DB).select_related("profile").filter(fee_obligations__isnull=False)
    for word in q.split()[:6]:
        rows = rows.filter(Q(school_id__icontains=word) | Q(profile__first_name__icontains=word)
                           | Q(profile__last_name__icontains=word))
    rows = rows.distinct().order_by("school_id")[:LOOKUP_LIMIT]
    return {"results": [operations.student_ref(row) for row in rows]}
