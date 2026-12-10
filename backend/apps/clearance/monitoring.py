"""CL-08 Clearance monitoring: the School Admin's read-only view of clearance progress (WF-06.04/06.05, WF-07.06).

Needs the default-off WORKSPACE_CLEARANCE_MONITORING_ENABLED and ``clearance.progress.read`` (canonical v2.7 Admin
binding) in the selected role context. It lists every Student's clearance of one semester with the settlement state,
signed and outstanding requirements, pending and rejected requests, progress and history, filtered by school year,
semester, course, class section and status. Monitoring grants NO signing or decision authority, never returns signature
images or receipt files, and changes nothing: Closed semesters stay actionable through the ordinary workflows and
Archived records stay protected. Signed lines show the historical personnel evidence stored with each approval (printed
name at signing time, role context, method, time, appointment), never the current assignment.

INT-02: ``correction`` lists clearances a payment reversal returned from Cleared to Uncleared that are not complete
again (``correction_required`` on each row); the detail adds the reconciliation history (reversal reference, what was
withdrawn, the count of later enrollments left unchanged) and every completion with its validity. No reversal reason,
responsible account or receipt is shown here.
"""

from django.db import DEFAULT_DB_ALIAS
from django.db.models import Count, Exists, IntegerField, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce

from apps.academic.configuration import semester_ref
from apps.academic.models import Course, SchoolYear, Section, Semester, SemesterStatus

from . import access, progress, reconciliation
from .access import ClearanceInvalid, ClearanceNotFound
from .models import (
    ClearanceReconciliation, ClearanceRequest, ClearanceRequirement, ClearanceStatus, RequestStatus, RequirementKind,
    RequirementSignoff, RequirementStatus, SemesterClearance,
)
from .student import course_year_section, parse_id

DB = DEFAULT_DB_ALIAS
PAGE_SIZE = 25
STATUSES = ("cleared", "uncleared", "pending", "rejected", "unsettled", "correction")


def _monitor(actor):
    return access.authorize(actor, (access.PROGRESS_READ,), gate=access.monitoring_enabled)


def options(*, actor):
    _monitor(actor)
    years = SchoolYear.objects.using(DB).order_by("-start_year")[:20]
    semesters = (Semester.objects.using(DB).select_related("school_year").exclude(status=SemesterStatus.DRAFT)
                 .order_by("-school_year__start_year", "-term")[:40])
    return {
        "school_years": [{"school_year_id": y.pk, "label": y.label} for y in years],
        "semesters": [semester_ref(s) for s in semesters],
        "courses": [{"course_id": c.pk, "code": c.code, "name": c.name}
                    for c in Course.objects.using(DB).order_by("code")[:100]],
        "sections": [{"section_id": s.pk, "course_id": s.course_id, "name": s.display_name}
                     for s in Section.objects.using(DB).select_related("course").order_by("course__code", "year_level",
                                                                                          "section_letter")[:300]],
        "statuses": list(STATUSES),
    }


def _counted():
    return ~Q(requirements__kind=RequirementKind.SCHOOL_ADMIN_FINAL) & ~Q(requirements__status=RequirementStatus.SUPERSEDED)


def _rejected_outstanding():
    rejected = ClearanceRequest.objects.using(DB).filter(requirement=OuterRef("pk"), status=RequestStatus.REJECTED)
    current = ClearanceRequest.objects.using(DB).filter(requirement=OuterRef("pk"), current_slot=1)
    rows = (ClearanceRequirement.objects.using(DB).filter(clearance=OuterRef("pk"), status=RequirementStatus.PENDING)
            .filter(Exists(rejected)).exclude(Exists(current)).order_by().values("clearance")
            .annotate(c=Count("pk")).values("c"))
    return Coalesce(Subquery(rows, output_field=IntegerField()), Value(0))


def _correction_required():
    return Exists(ClearanceReconciliation.objects.using(DB).filter(clearance=OuterRef("pk"),
                                                                    previous_status=ClearanceStatus.CLEARED))


def _pending_requests():
    rows = (ClearanceRequest.objects.using(DB).filter(clearance=OuterRef("pk"), status=RequestStatus.PENDING)
            .order_by().values("clearance").annotate(c=Count("pk")).values("c"))
    return Coalesce(Subquery(rows, output_field=IntegerField()), Value(0))


def clearances(*, actor, semester_id, school_year_id=None, course_id=None, section_id=None, status=None, q=None,
               page=None):
    _monitor(actor)
    semester = Semester.objects.using(DB).select_related("school_year").filter(
        pk=parse_id(semester_id, "semester_id")).first()
    if semester is None:
        raise ClearanceNotFound()
    if school_year_id not in (None, "") and parse_id(school_year_id, "school_year_id") != semester.school_year_id:
        raise ClearanceInvalid({"school_year_id": "invalid"})
    if status not in (None, "") and status not in STATUSES:
        raise ClearanceInvalid({"status": "invalid"})
    if q not in (None, "") and (type(q) is not str or len(q) > 60):
        raise ClearanceInvalid({"q": "invalid"})
    page = 1 if page in (None, "") else parse_id(page, "page")
    rows = (SemesterClearance.objects.using(DB)
            .select_related("student__profile", "participation__course", "participation__section__course",
                            "participation__fee_obligation")
            .filter(semester=semester)
            .annotate(total=Count("requirements", filter=_counted(), distinct=True),
                      signed=Count("requirements", filter=_counted() & Q(requirements__status=RequirementStatus.SIGNED),
                                   distinct=True),
                      pending=_pending_requests(), rejected=_rejected_outstanding(),
                      reconciled=_correction_required()))
    if course_id not in (None, ""):
        rows = rows.filter(participation__course_id=parse_id(course_id, "course_id"))
    if section_id not in (None, ""):
        rows = rows.filter(participation__section_id=parse_id(section_id, "section_id"))
    if status == "cleared":
        rows = rows.filter(status=ClearanceStatus.CLEARED)
    elif status == "uncleared":
        rows = rows.filter(status=ClearanceStatus.UNCLEARED)
    elif status == "pending":
        rows = rows.filter(pending__gt=0)
    elif status == "rejected":
        rows = rows.filter(rejected__gt=0)
    elif status == "unsettled":
        rows = rows.exclude(participation__fee_obligation__status="Paid")
    elif status == "correction":
        rows = rows.filter(status=ClearanceStatus.UNCLEARED, reconciled=True)
    if q:
        for word in q.split()[:6]:
            rows = rows.filter(Q(student__school_id__icontains=word) | Q(student__profile__first_name__icontains=word)
                               | Q(student__profile__last_name__icontains=word))
    totals = SemesterClearance.objects.using(DB).filter(semester=semester).aggregate(
        all=Count("pk"), cleared=Count("pk", filter=Q(status=ClearanceStatus.CLEARED)))
    corrections = (SemesterClearance.objects.using(DB).filter(semester=semester, status=ClearanceStatus.UNCLEARED)
                   .filter(_correction_required()).count())
    total = rows.count()
    start = (page - 1) * PAGE_SIZE
    results = []
    for row in rows.order_by("student__profile__last_name", "student__profile__first_name", "pk")[start:start + PAGE_SIZE]:
        obligation = getattr(row.participation, "fee_obligation", None)
        results.append({
            "clearance_id": row.pk, "status": row.status, "cleared_at": progress.iso(row.cleared_at),
            "student": {"ctug_id": row.student.school_id, "full_name": progress.person(row.student)},
            "course_year_section": course_year_section(row.participation),
            "settlement": {"status": obligation.status if obligation else "missing",
                           "fee": progress.money(obligation.amount) if obligation else None,
                           "paid": progress.money(obligation.paid_amount) if obligation else None},
            "progress": {"signed": row.signed, "total": row.total}, "pending": row.pending, "rejected": row.rejected,
            "correction_required": bool(row.reconciled and row.status == ClearanceStatus.UNCLEARED),
        })
    return {"semester": semester_ref(semester), "page": page, "page_size": PAGE_SIZE, "total": total,
            "summary": {"clearances": totals["all"], "cleared": totals["cleared"],
                        "uncleared": totals["all"] - totals["cleared"], "correction_required": corrections},
            "results": results}


def _evidence(signoff):
    if signoff is None:
        return None
    from apps.access_control.models import Role
    role = Role.objects.using(DB).filter(pk=signoff.acting_role_id).values_list("role_name", flat=True).first() \
        if signoff.acting_role_id else None
    data = signoff.evidence or {}
    return {"signer": progress.person(signoff.signer, signoff.signer_name), "role": role, "method": signoff.method,
            "signed_at": progress.iso(signoff.signed_at), "purpose": signoff.purpose,
            "appointment_id": signoff.appointment_id, "rule": (data.get("settlement") or {}).get("rule") or data.get("rule"),
            "signature_version": data.get("signature_version")}


def clearance_detail(*, actor, clearance_id):
    _monitor(actor)
    clearance = (SemesterClearance.objects.using(DB)
                 .select_related("semester__school_year", "student__profile", "participation__course",
                                 "participation__section__course", "final_signoff")
                 .filter(pk=parse_id(clearance_id, "clearance_id")).first())
    if clearance is None:
        raise ClearanceNotFound()
    requirements, requests = progress.load(clearance)
    settle = progress.settlement(clearance)
    archived = clearance.semester.status == SemesterStatus.ARCHIVED
    states = progress.evaluate(clearance, requirements=requirements, requests=requests, settled=settle["valid"],
                               participation=clearance.participation, archived=archived)
    signoffs = progress.current_signoffs(r.pk for r in requirements)
    rows = progress.requirement_rows(clearance, requirements=requirements, requests=requests, states=states,
                                     signoffs=signoffs, include_people=True)
    by_id = {r.pk: r for r in requirements}
    for row in rows:
        row["evidence"] = _evidence(signoffs.get(row["requirement_id"]))
        requirement = by_id[row["requirement_id"]]
        row["assigned"] = progress.person(requirement.signatory) if requirement.signatory_id else None
    legacy = (RequirementSignoff.objects.using(DB).filter(requirement__clearance=clearance,
                                                          requirement__kind=RequirementKind.SCHOOL_ADMIN_FINAL).count())
    return {
        "clearance_id": clearance.pk, "status": clearance.status, "cleared_at": progress.iso(clearance.cleared_at),
        "semester": semester_ref(clearance.semester), "archived": archived,
        "student": {"ctug_id": clearance.student.school_id, "full_name": progress.person(clearance.student)},
        "course_year_section": course_year_section(clearance.participation),
        "settlement": {k: v for k, v in settle.items() if k != "evidence"},
        "progress": progress.progress_counts(requirements, states),
        "requirements": rows,
        "final_signoff": _evidence(clearance.final_signoff) if clearance.final_signoff_id else None,
        "legacy_school_admin_signoffs": legacy,
        "correction": reconciliation.correction_state(clearance),
        "completions": reconciliation.completion_rows(clearance),
        "reconciliations": reconciliation.reconciliation_rows(clearance),
    }
