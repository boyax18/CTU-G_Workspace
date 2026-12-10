"""WF-07 FIN-01 overview and collection settings, FIN-02 enrolled students and fee obligations, FIN-03 reads.

Population and sources (no second roster, no manually entered amounts):

* Students: finalized ``SemesterParticipation`` rows of the selected semester (participations exist only after
  Enrollment Verification finalization). A participation without its expected fee obligation is reported as an
  inconsistency (``missing_obligation``); no zero fee or substitute obligation is ever manufactured here.
* Assessed fee: the obligation's original snapshot ``amount`` (its approved revision is shown, never re-read
  from current fee settings).
* Amount paid, balance and settlement: the obligation's settlement projection (``paid_amount``, ``status``,
  ``settled_at``). An approved ₱0.00 fee is settled at creation without any transaction. Positive payments
  come only from the FIN-03 append-only cash ledger (apps.finance.payments), whose transaction updates the
  projection and re-sums the ledger before commit.

Money is Decimal end to end and serialized as fixed two-decimal strings. Ratios with a zero denominator are
reported as ``null`` with an explicit reason, never as 0 % or 100 %.

Semester-wide position versus date-filtered activity: obligation totals, outstanding balances and settlement
counts are always the semester's CURRENT position. Date filters scope ACTIVITY only. Activity sources are
listed in ``ACTIVITY_SOURCES``: fee assessments (obligations created in the selected campus dates) are
available; organizational-fee collections come from the FIN-03 ledger while its switch is on (otherwise
``unavailable``); expenses and other revenue come from the FIN-04 and FIN-05 ledgers (by business date) while
their switches are on, and are otherwise ``unavailable`` with their dependency (never a verified zero). Other revenue
is a separate ledger and never includes fee payments, so nothing is counted twice. Net cash inflow
(collections + other revenue - expenses; no opening balance, so it is not cash on hand) is reported only when every
one of its sources is available.

FIN-06: every valid total (collections, expenses, other revenue and the settlement projection) excludes reversed
transactions. While the corrections switch is on, ``activity.reversals`` reports the reversals posted in the selected
campus dates per enabled ledger (information only); otherwise it stays ``not_applicable``.
"""

import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction
from django.db.models import Count, Q, Sum

from apps.academic import services as academic_services

from apps.academic import configuration
from apps.academic.lifecycle import CAMPUS_TZ, campus_today
from apps.academic.models import Semester, SemesterParticipation, SemesterStatus, Section
from apps.academic.teaching import _full_name
from apps.accounts.fields import CurrentTimestamp

from . import access
from .access import FinanceConflict, FinanceInvalid, FinanceNotFound
from .models import CollectionSetting, FeeObligation, FinanceAuditLog, ObligationStatus

DB = DEFAULT_DB_ALIAS
MAX_ID = 2_147_483_647
PAGE_SIZE = 25
MAX_PAGE = 2000
MAX_RANGE_DAYS = 400
ZERO = Decimal("0.00")
COLLECTIBLE_STATUSES = frozenset({SemesterStatus.ACTIVE, SemesterStatus.DEACTIVATED, SemesterStatus.CLOSED})
SETTING_EDITABLE = frozenset({SemesterStatus.DRAFT, SemesterStatus.ACTIVE, SemesterStatus.DEACTIVATED})
STATUS_FILTERS = {"unpaid": ObligationStatus.UNPAID, "partial": ObligationStatus.PARTIAL,
                  "paid": ObligationStatus.PAID, "missing": None}
# Date-filtered activity sources, in display order. A source without an implementation is reported as
# unavailable with the task that will provide it; adding FIN-03/04/05 replaces the entry, not the shape.
ACTIVITY_SOURCES = (
    ("fees_assessed", None),
    ("organizational_fees_collected", "FIN-03"),
    ("other_revenue", "FIN-05"),
    ("expenses", "FIN-04"),
)
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_SECTION = re.compile(r"(?:([A-Za-z]{2,10})\s*-?\s*)?([1-9])([A-Da-d])", re.ASCII)


def money(value):
    return None if value is None else f"{Decimal(value):.2f}"


def iso(value):
    return value.isoformat() if value is not None else None


# ---- Parsing -------------------------------------------------------------------------------------

def parse_id(raw, field="id"):
    if type(raw) is not int or not 1 <= raw <= MAX_ID:
        raise FinanceNotFound() if field == "id" else FinanceInvalid({field: "invalid"})
    return raw


def parse_query_id(raw, field):
    if raw is None:
        return None
    if type(raw) is not str or not raw.isascii() or not raw.isdecimal() or len(raw) > 10 or int(raw) < 1 or int(raw) > MAX_ID:
        raise FinanceInvalid({field: "invalid"})
    return int(raw)


def parse_page(raw):
    if raw is None:
        return 1
    if type(raw) is not str or not raw.isascii() or not raw.isdecimal() or len(raw) > 4 or not 1 <= int(raw) <= MAX_PAGE:
        raise FinanceInvalid({"page": "invalid"})
    return int(raw)


def parse_date(raw, field, *, required=False):
    if raw is None:
        if required:
            raise FinanceInvalid({field: "required"})
        return None
    if type(raw) is not str or not _DATE.fullmatch(raw):
        raise FinanceInvalid({field: "invalid"})
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise FinanceInvalid({field: "invalid"}) from None


def parse_range(date_from, date_to):
    start, end = parse_date(date_from, "date_from"), parse_date(date_to, "date_to")
    if start and end and start > end:
        raise FinanceInvalid({"date_to": "before_start"})
    if start and end and (end - start).days >= MAX_RANGE_DAYS:
        raise FinanceInvalid({"date_to": "range_too_long"})
    return start, end


def parse_search(raw):
    if raw is None:
        return None
    try:
        return configuration.clean_text(raw, "q", 60, required=False)
    except academic_services.AcademicPeriodInvalid:
        raise FinanceInvalid({"q": "invalid"}) from None


def _utc_bounds(start, end):
    """Campus (Asia/Manila) calendar dates to an inclusive-exclusive UTC timestamp range."""
    lower = datetime.combine(start, time.min, CAMPUS_TZ) if start else None
    upper = datetime.combine(end + timedelta(days=1), time.min, CAMPUS_TZ) if end else None
    return lower, upper


# ---- Periods and collection availability ------------------------------------------------------------

def load_semester(semester_id, *, lock=False):
    rows = Semester.objects.using(DB).select_related("school_year")
    if lock:
        rows = rows.select_for_update()
    semester = rows.filter(pk=parse_id(semester_id)).first()
    if semester is None:
        raise FinanceNotFound()
    return semester


def period_ref(semester):
    return {**configuration.semester_ref(semester), "start_date": iso(semester.start_date),
            "end_date": iso(semester.end_date)}


def collection_state(semester, setting=None, today=None):
    """Whether ordinary cash collection is available now, and why. Shared by the overview and FIN-03.

    Opens on the official semester start (or the Treasurer-adjusted date) by campus calendar date. Active,
    Deactivated and Closed semesters keep outstanding fees collectible; Archived periods refuse ordinary
    mutation (controlled correction belongs to FIN-06); Draft periods have no finalized obligations yet.
    """
    if setting is False:
        setting = None
    elif setting is None:
        setting = CollectionSetting.objects.using(DB).filter(semester_id=semester.pk).first()
    override = setting.collection_start_date if setting is not None else None
    effective = override or semester.start_date
    today = today or campus_today()
    if semester.status == SemesterStatus.ARCHIVED:
        state = "archived"
    elif semester.status not in COLLECTIBLE_STATUSES:
        state = "not_available"
    elif effective is None:
        state = "no_start_date"
    elif today < effective:
        state = "scheduled"
    else:
        state = "open_closed_period" if semester.status == SemesterStatus.CLOSED else "open"
    return {
        "state": state, "can_collect": state in ("open", "open_closed_period"),
        "effective_start_date": iso(effective), "semester_start_date": iso(semester.start_date),
        "source": "treasurer_adjusted" if override else "semester_start",
        "adjusted_start_date": iso(override), "setting_version": setting.version if setting else None,
        "editable": semester.status in SETTING_EDITABLE, "today": iso(today),
    }


def authorize_any(actor):
    """Period picker: anyone authorized for the overview or the enrolled-student list."""
    try:
        return access.authorize_overview(actor)
    except (access.FinanceDenied, access.FinanceUnavailable) as first:
        try:
            return access.authorize_students(actor)
        except (access.FinanceDenied, access.FinanceUnavailable):
            raise first from None


def periods(*, actor):
    authorize_any(actor)
    rows = (Semester.objects.using(DB).select_related("school_year")
            .order_by("-school_year__start_year", "-term")[:40])
    return {"results": [period_ref(row) for row in rows]}


def _setting_payload(semester, setting, auth):
    state = collection_state(semester, setting if setting is not None else False)
    return {**state, "can_edit": auth.mode == access.TREASURER_MODE and state["editable"]
            and _can_edit_settings(auth.account)}


def _can_edit_settings(account):
    try:
        access.authorize_settings(account)
    except (access.FinanceDenied, access.FinanceUnavailable):
        return False
    return True


def update_collection_settings(*, actor, semester_id, collection_start_date, expected_version):
    """FIN-01: an eligible Treasurer sets (or clears, with null) the collection start date. No approval step."""
    semester_id = parse_id(semester_id)
    new_date = parse_date(collection_start_date, "collection_start_date") if collection_start_date is not None else None
    if expected_version is not None and (type(expected_version) is not int or not 1 <= expected_version <= MAX_ID):
        raise FinanceInvalid({"expected_version": "invalid"})
    access.authorize_settings(actor)
    try:
        with transaction.atomic(using=DB, durable=True):
            auth = access.lock_and_authorize(actor, (access.SUMMARY_CODE, access.RECORD_CODE), access.overview_enabled)
            semester = load_semester(semester_id, lock=True)
            if semester.status == SemesterStatus.ARCHIVED:
                raise FinanceConflict("period_archived")
            if semester.status not in SETTING_EDITABLE:
                raise FinanceConflict("period_closed")
            if new_date is not None:
                earliest = date(semester.school_year.start_year, 1, 1)
                latest = semester.end_date or date(semester.school_year.start_year + 1, 12, 31)
                if not earliest <= new_date <= latest:
                    raise FinanceInvalid({"collection_start_date": "outside_period"})
            setting = CollectionSetting.objects.using(DB).select_for_update().filter(semester=semester).first()
            if (setting.version if setting else None) != expected_version:
                raise FinanceConflict("stale_version")
            old_date = setting.collection_start_date if setting else None
            if old_date == new_date:
                raise FinanceConflict("no_change")
            old_effective = old_date or semester.start_date
            if setting is None:
                setting = CollectionSetting.objects.using(DB).create(
                    semester=semester, collection_start_date=new_date, updated_by=auth.account,
                    updated_role_id=auth.acting_role_id)
            else:
                changed = CollectionSetting.objects.using(DB).filter(pk=setting.pk, version=setting.version).update(
                    collection_start_date=new_date, version=setting.version + 1, updated_by=auth.account,
                    updated_role_id=auth.acting_role_id, updated_at=CurrentTimestamp())
                if changed != 1:
                    raise FinanceConflict("stale_version")
                setting.refresh_from_db()
            FinanceAuditLog.objects.using(DB).create(
                actor_account=auth.account, acting_role_id=auth.acting_role_id,
                action="finance.collection_settings.update", entity_type="collection_setting",
                entity_id=setting.pk, semester_id=semester.pk,
                old_value={"collection_start_date": iso(old_date), "effective_start_date": iso(old_effective)},
                new_value={"collection_start_date": iso(new_date),
                           "effective_start_date": iso(new_date or semester.start_date), "version": setting.version},
                reason="collection_settings")
    except IntegrityError as exc:
        raise FinanceConflict("stale_version") from exc
    return {"semester": period_ref(semester), "collection": _setting_payload(semester, setting, auth)}


# ---- FIN-01 overview --------------------------------------------------------------------------------

def _unavailable(dependency):
    return {"status": "unavailable", "amount": None, "dependency": dependency}


def _daily_series(collection, start, end, daily):
    """Dense campus-day series for the chart: from the start date (or collection start, or first payment) to the
    end date (or today), at most MAX_RANGE_DAYS days."""
    first = start or (date.fromisoformat(collection["effective_start_date"]) if collection["effective_start_date"]
                      else min(daily, default=None))
    last = end or campus_today()
    if first is None or first > last:
        return []
    first = max(first, last - timedelta(days=MAX_RANGE_DAYS - 1))
    days = []
    while first <= last:
        bucket = daily.get(first)
        days.append({"date": first.isoformat(), "amount": money(bucket["amount"] if bucket else ZERO),
                     "count": bucket["count"] if bucket else 0})
        first += timedelta(days=1)
    return days


def _net_inflow(metrics):
    parts = ("organizational_fees_collected", "other_revenue", "expenses")
    missing = [dependency for key, dependency in ACTIVITY_SOURCES if key in parts and metrics[key]["status"] != "available"]
    if missing:
        return _unavailable("/".join(sorted(missing)))
    amount = (Decimal(metrics["organizational_fees_collected"]["amount"]) + Decimal(metrics["other_revenue"]["amount"])
              - Decimal(metrics["expenses"]["amount"]))
    return {"status": "available", "amount": money(amount), "basis": "collections_plus_revenue_minus_expenses",
            "excludes": ["opening_balance"], "is_cash_on_hand": False}


def _ledgers(semester, start, end):
    """Valid FIN-04/05 totals per enabled ledger: {metric key: (total, count)}."""
    found = {}
    if access.expenses_enabled():
        from . import ledger
        found["expenses"] = ledger.totals(ledger.EXPENSE, semester, start, end)
    if access.revenue_enabled():
        from . import ledger
        found["other_revenue"] = ledger.totals(ledger.REVENUE, semester, start, end)
    return found


def _activity(semester, start, end, ledger=None, entries=None):
    lower, upper = _utc_bounds(start, end)
    assessed = FeeObligation.objects.using(DB).filter(semester=semester)
    if lower:
        assessed = assessed.filter(created_at__gte=lower)
    if upper:
        assessed = assessed.filter(created_at__lt=upper)
    agg = assessed.aggregate(total=Sum("amount"), count=Count("pk"), zero=Count("pk", filter=Q(amount=ZERO)))
    metrics = {}
    for key, dependency in ACTIVITY_SOURCES:
        if key == "fees_assessed":
            metrics[key] = {"status": "available", "amount": money(agg["total"] or ZERO), "count": agg["count"],
                            "zero_fee_count": agg["zero"]}
        elif key == "organizational_fees_collected" and ledger is not None:
            metrics[key] = {"status": "available", "amount": money(ledger[0]), "count": ledger[1]}
        elif entries and key in entries:
            metrics[key] = {"status": "available", "amount": money(entries[key][0]), "count": entries[key][1]}
        else:
            metrics[key] = _unavailable(dependency)
    metrics["net_cash_inflow"] = _net_inflow(metrics)
    if access.corrections_enabled():
        from . import corrections  # FIN-06 (local import: corrections imports this module)
        metrics["reversals"] = corrections.reversal_activity(semester, start, end)
    else:
        metrics["reversals"] = {"status": "not_applicable", "dependency": "FIN-06"}
    return metrics


def overview(*, actor, semester_id, date_from=None, date_to=None):
    """FIN-01 aggregates only: no student, payer or receipt rows (finance.summary.read and the Advisor's
    finance.monitoring.overview.read are aggregate permissions)."""
    auth = access.authorize_overview(actor)
    semester = load_semester(semester_id)
    start, end = parse_range(date_from, date_to)
    setting = CollectionSetting.objects.using(DB).filter(semester=semester).first()

    obligations = FeeObligation.objects.using(DB).filter(semester=semester)
    agg = obligations.aggregate(
        count=Count("pk"), total=Sum("amount"), paid=Sum("paid_amount"),
        unpaid=Count("pk", filter=Q(status=ObligationStatus.UNPAID)),
        partial=Count("pk", filter=Q(status=ObligationStatus.PARTIAL)),
        settled=Count("pk", filter=Q(status=ObligationStatus.PAID)),
        zero=Count("pk", filter=Q(amount=ZERO)))
    total = agg["total"] or ZERO
    collected = agg["paid"] or ZERO
    participations = SemesterParticipation.objects.using(DB).filter(semester=semester)
    missing = participations.filter(fee_obligation__isnull=True).count()
    progress = None if total == ZERO else f"{(collected / total * 100).quantize(Decimal('0.01'))}"
    collection = _setting_payload(semester, setting, auth)
    ledger = None
    if access.payments_enabled():
        from . import payments  # FIN-03 ledger (local import: payments imports this module)
        ledger = payments.collections(semester, start, end)
    return {
        "semester": period_ref(semester), "viewer": {"mode": auth.mode},
        "filters": {"date_from": iso(start), "date_to": iso(end)},
        "collection": collection,
        "position": {
            "scope": "semester_current",
            "total_obligations": money(total), "collected": money(collected), "outstanding": money(total - collected),
            "collected_source": "settlement_projection",
            "obligation_count": agg["count"], "paid_count": agg["settled"], "partial_count": agg["partial"],
            "unpaid_count": agg["unpaid"], "zero_fee_count": agg["zero"],
            "participation_count": participations.count(), "missing_obligation_count": missing,
            "collection_progress_percent": progress,
            "collection_progress_reason": "no_assessed_amount" if progress is None else None,
            "payment_recording": ({"status": "available"} if ledger is not None
                                  else {"status": "unavailable", "dependency": "FIN-03"}),
        },
        "activity": {"scope": "date_filtered" if (start or end) else "semester_to_date",
                     **_activity(semester, start, end, ledger, _ledgers(semester, start, end))},
        "charts": {
            "settlement": [{"status": "Paid", "count": agg["settled"]}, {"status": "Partial", "count": agg["partial"]},
                           {"status": "Unpaid", "count": agg["unpaid"]}],
            "position": [{"key": "collected", "amount": money(collected)},
                         {"key": "outstanding", "amount": money(total - collected)}],
            "daily_collections": ({"status": "available", "days": _daily_series(collection, start, end, ledger[2])}
                                  if ledger is not None else {"status": "unavailable", "dependency": "FIN-03"}),
        },
    }


# ---- FIN-02 enrolled students ---------------------------------------------------------------------

def student_ref(account):
    return {"account_id": account.pk, "ctug_id": account.school_id, "full_name": _full_name(account)}


def section_label(section):
    return None if section is None else {"section_id": section.pk, "name": section.display_name,
                                         "short_name": section.short_name}


def obligation_figures(obligation):
    if obligation is None:
        return {"obligation_id": None, "fee": None, "paid": None, "balance": None, "status": "missing_obligation",
                "zero_fee": False}
    return {"obligation_id": obligation.pk, "fee": money(obligation.amount), "paid": money(obligation.paid_amount),
            "balance": money(obligation.amount - obligation.paid_amount), "status": obligation.status,
            "zero_fee": obligation.amount == ZERO}


def _search(rows, q):
    for word in re.sub(r"\s*-\s*", "-", q).split()[:6]:  # "BSIT - 1A", as displayed, is one section token
        section = _SECTION.fullmatch(word)
        condition = (Q(student__school_id__icontains=word) | Q(student__profile__first_name__icontains=word)
                     | Q(student__profile__middle_name__icontains=word) | Q(student__profile__last_name__icontains=word)
                     | Q(course__code__icontains=word) | Q(course__name__icontains=word))
        if section:
            course, year, letter = section.groups()
            by_section = Q(section__year_level=int(year), section__section_letter=letter.upper())
            if course:
                by_section &= Q(section__course__code__iexact=course)
            condition |= by_section
        rows = rows.filter(condition)
    return rows


def enrolled_students(*, actor, semester_id, q=None, section_id=None, status=None, page=None):
    auth = access.authorize_students(actor)
    semester = load_semester(semester_id)
    q, section_id, page = parse_search(q), parse_query_id(section_id, "section_id"), parse_page(page)
    if status is not None and status not in STATUS_FILTERS:
        raise FinanceInvalid({"status": "invalid"})
    rows = (SemesterParticipation.objects.using(DB).filter(semester=semester)
            .select_related("student__profile", "section__course", "course", "fee_obligation"))
    if section_id:
        rows = rows.filter(section_id=section_id)
    if status == "missing":
        rows = rows.filter(fee_obligation__isnull=True)
    elif status:
        rows = rows.filter(fee_obligation__status=STATUS_FILTERS[status])
    if q:
        rows = _search(rows, q)
    rows = rows.order_by("student__school_id", "participation_id")
    total = rows.count()
    offset = (page - 1) * PAGE_SIZE
    sections = (Section.objects.using(DB).select_related("course")
                .filter(pk__in=SemesterParticipation.objects.using(DB).filter(semester=semester, section__isnull=False)
                        .values("section_id")).order_by("course__code", "year_level", "section_letter"))
    collection = collection_state(semester)
    actions = _actions(actor, collection)
    results = []
    for p in rows[offset:offset + PAGE_SIZE]:
        obligation = getattr(p, "fee_obligation", None)
        figures = obligation_figures(obligation)
        results.append({
            "participation_id": p.pk, "student": student_ref(p.student), "course_code": p.course.code,
            "year_level": p.year_level, "section": section_label(p.section), **figures,
        })
    return {"semester": period_ref(semester), "viewer": {"mode": auth.mode}, "page": page, "page_size": PAGE_SIZE,
            "total": total, "results": results, "sections": [section_label(s) for s in sections],
            "collection": collection, "actions": actions}


# Row actions of the FIN-02 table. Recording a payment is FIN-03: shown as unavailable while its switch is off.
ACTIONS = {"payment_history": {"status": "available"},
           "record_payment": {"status": "unavailable", "dependency": "FIN-03"}}


def _actions(actor, collection):
    if not access.payments_enabled():
        return ACTIONS
    from . import payments
    return {"payment_history": {"status": "available"},
            "record_payment": payments.record_payment_action(actor, collection)}


def obligation_detail(*, actor, obligation_id):
    """FIN-02 Payment history view of one obligation: the assessed snapshot and its settlement state.

    With the FIN-03 switch on, the cash ledger (reference, amount, method, processing Treasurer, time, receipt,
    validity) is listed; without it the history is reported as unavailable, never as a verified empty history.
    An approved ₱0.00 fee is shown settled without a payment."""
    access.authorize_students(actor)
    obligation = (FeeObligation.objects.using(DB)
                  .select_related("student__profile", "semester__school_year", "fee_revision",
                                  "participation__section__course", "participation__course")
                  .filter(pk=parse_id(obligation_id)).first())
    if obligation is None:
        raise FinanceNotFound()
    participation = obligation.participation
    figures = obligation_figures(obligation)
    collection = collection_state(obligation.semester)
    history = {"status": "unavailable", "dependency": "FIN-03"}
    if access.payments_enabled():
        from . import payments
        access.authorize_payment_reads(actor)
        history = payments.payment_history(obligation)
        if access.payment_corrections_enabled():  # FIN-06 hint only with its switch (FIN-03 payload unchanged)
            history["correction"] = payments.correction_action(actor, obligation.semester)
    return {
        "obligation_id": obligation.pk, "semester": period_ref(obligation.semester),
        "student": student_ref(obligation.student), "course_code": participation.course.code,
        "year_level": participation.year_level, "section": section_label(participation.section),
        "fee_revision_number": obligation.fee_revision.revision_number, "currency": obligation.currency,
        "assessed_at": iso(obligation.created_at), **figures, "settled_at": iso(obligation.settled_at),
        "settled_without_payment": figures["zero_fee"] and obligation.status == ObligationStatus.PAID,
        "payment_history": history, "collection": collection, "actions": _actions(actor, collection),
    }
