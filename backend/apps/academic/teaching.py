"""Instructor assignments to actual subject offerings (clearance.teaching_assignments.manage).

Eligibility is evaluated from the existing role-assignment services every time, never cached
across requests: an instructor must be a persisted, active, Approved, non-framework account whose
CURRENT eligible roles (apps.accounts.active_role_context.available_roles) include Instructor. No
separate instructor identity exists. An assignment whose instructor later becomes ineligible is never
auto-ended; it is reported ``eligible: false`` and the offering is not ready for Student onboarding
until a School Admin reassigns it.

Relationship rules: one subject has many offerings (distinct MIS codes); one instructor teaches many
offerings, including the same subject in several sections; an offering has AT MOST ONE current
instructor (UNIQUE offering/active_slot). Rows are never overwritten or deleted: reassignment ends the
current row and creates a new one in the same transaction; revocation ends it. Assignments are
refused for Closed/Archived semesters. Existing clearance requirements keep the signatory resolved
at onboarding finalization (historical signed decisions are untouched; see docs for the pending
signatory reconciliation policy). This is NOT a section adviser appointment.

Bulk assignment (``assign_offerings``) locks every selected offering in id order and assigns only
offerings that are currently UNASSIGNED in the chosen semester: any invalid, unavailable,
cross-semester or already-assigned offering refuses the whole batch (nothing is silently reassigned).
Writes need WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED in addition to the base switch.
"""

from django.db import DEFAULT_DB_ALIAS
from django.db.models import Count, Q

from apps.access_control.models import AccountRole
from apps.accounts.active_role_context import available_roles
from apps.accounts.fields import CurrentTimestamp
from apps.accounts.models import Account

from . import configuration, services
from .configuration import ConfigurationConflict, parse_id, parse_id_list, parse_page, parse_search
from .models import AssignmentStatus, Semester, SemesterStatus, SubjectOffering, TeachingAssignment

DB = DEFAULT_DB_ALIAS
END_REASONS = frozenset({"instructor_unavailable", "assignment_error", "schedule_change"})
MAX_RESULTS = 20
MAX_BATCH = 30


def _full_name(account):
    profile = getattr(account, "profile", None)
    if profile is None:
        return None
    parts = [getattr(profile, f, None) for f in ("first_name", "middle_name", "last_name", "suffix")]
    name = " ".join(p.strip() for p in parts if isinstance(p, str) and p.strip())
    return name or None


def instructor_eligible(account_id):
    if type(account_id) is not int or account_id <= 0:
        return False
    account = Account.objects.using(DB).filter(pk=account_id).first()
    if (account is None or account.is_staff or account.is_superuser or not account.is_active
            or account.request_status != "Approved"):
        return False
    return any(role["role_name"] == "Instructor" for role in available_roles(account_id))


def instructor_ref(account):
    return {"account_id": account.pk, "ctug_id": account.school_id, "full_name": _full_name(account)}


def current_assignment(offering):
    return (TeachingAssignment.objects.using(DB).select_related("instructor__profile")
            .filter(offering=offering, status=AssignmentStatus.ACTIVE).first())


def assignment_payload(assignment, eligible=None):
    if eligible is None:
        eligible = instructor_eligible(assignment.instructor_id)
    return {"assignment_id": assignment.pk, "status": assignment.status,
            "instructor": instructor_ref(assignment.instructor), "eligible": eligible,
            "assigned_at": configuration._iso(assignment.assigned_at), "ended_at": configuration._iso(assignment.ended_at),
            "end_reason": assignment.end_reason}


def offering_ready_for_confirmation(offering):
    """WF-05.05 contract: True only with a MIS code and a current assignment whose instructor is eligible NOW."""
    assignment = current_assignment(offering)
    return configuration.valid_mis_code(offering.mis_code) and assignment is not None and instructor_eligible(assignment.instructor_id)


def _semester(semester_id):
    semester = Semester.objects.using(DB).select_related("school_year").filter(pk=semester_id).first()
    if semester is None:
        raise services.AcademicPeriodNotFound()
    return semester


def workload(instructor_id, semester_id):
    rows = TeachingAssignment.objects.using(DB).filter(instructor_id=instructor_id, status=AssignmentStatus.ACTIVE,
                                                       offering__semester_id=semester_id)
    return {"offering_count": rows.count(),
            "subject_count": rows.values("offering__subject_id").distinct().count()}


def _instructor_accounts(q):
    qs = (Account.objects.using(DB).select_related("profile")
          .filter(is_active=True, request_status="Approved", is_staff=False, is_superuser=False,
                  pk__in=AccountRole.objects.using(DB).filter(role__role_name="Instructor", role__is_active=True)
                  .values("account_id"))
          .order_by("school_id", "pk"))
    if q:
        qs = qs.filter(Q(school_id__icontains=q) | Q(profile__first_name__icontains=q)
                       | Q(profile__last_name__icontains=q))
    return qs


def eligible_instructors(*, actor, q=None, semester_id=None):
    """Existing approved, active, eligible Instructor accounts (search by name or CTU-G ID)."""
    configuration.authorize_read(actor, "teaching")
    return _eligible_instructor_results(q, semester_id)


def eligible_advisers(*, actor, q=None):
    configuration.authorize_read(actor, "sections")
    return _eligible_instructor_results(q)


def _eligible_instructor_results(q, semester_id=None):
    q = parse_search(q)
    if semester_id is not None:
        semester_id = parse_id(semester_id, "semester_id")
    results = []
    for account in _instructor_accounts(q)[:MAX_RESULTS * 2]:
        if not instructor_eligible(account.pk):
            continue
        row = instructor_ref(account)
        if semester_id is not None:
            row["workload"] = workload(account.pk, semester_id)
        results.append(row)
        if len(results) == MAX_RESULTS:
            break
    return {"results": results}


def instructor_workloads(*, actor, semester_id, q=None, page=1):
    """Instructor list for one semester: eligible instructors and anyone currently assigned there."""
    configuration.authorize_read(actor, "teaching")
    semester = _semester(parse_id(semester_id, "semester_id"))
    q, page = parse_search(q), parse_page(page)
    assigned = (TeachingAssignment.objects.using(DB).filter(status=AssignmentStatus.ACTIVE, offering__semester=semester)
                .values("instructor_id").annotate(offerings=Count("pk"),
                                                  subjects=Count("offering__subject_id", distinct=True)))
    counts = {row["instructor_id"]: row for row in assigned}
    qs = (Account.objects.using(DB).select_related("profile")
          .filter(Q(pk__in=counts.keys()) | Q(pk__in=AccountRole.objects.using(DB).filter(
              role__role_name="Instructor", role__is_active=True).values("account_id")))
          .filter(is_staff=False, is_superuser=False).order_by("school_id", "pk"))
    if q:
        qs = qs.filter(Q(school_id__icontains=q) | Q(profile__first_name__icontains=q)
                       | Q(profile__last_name__icontains=q))

    def payload(account):
        row = counts.get(account.pk, {"offerings": 0, "subjects": 0})
        return {**instructor_ref(account), "eligible": instructor_eligible(account.pk),
                "offering_count": row["offerings"], "subject_count": row["subjects"]}
    rows = [a for a in qs if a.pk in counts or instructor_eligible(a.pk)]
    start = (page - 1) * configuration.PAGE_SIZE
    window = rows[start:start + configuration.PAGE_SIZE]
    return {"semester": configuration.semester_ref(semester), "results": [payload(a) for a in window], "page": page,
            "page_size": configuration.PAGE_SIZE, "has_next": len(rows) > start + configuration.PAGE_SIZE,
            "total": len(rows), "features": configuration.feature_flags()}


def instructor_offerings(*, actor, semester_id, instructor_account_id):
    """The current assignments of one instructor in one semester (both interfaces read these rows)."""
    configuration.authorize_read(actor, "teaching")
    semester = _semester(parse_id(semester_id, "semester_id"))
    instructor = Account.objects.using(DB).select_related("profile").filter(
        pk=parse_id(instructor_account_id, "instructor_account_id")).first()
    if instructor is None:
        raise services.AcademicPeriodNotFound()
    offerings = (configuration._offerings_qs().filter(
        semester=semester, teaching_assignments__status=AssignmentStatus.ACTIVE,
        teaching_assignments__instructor=instructor)
        .order_by("subject__code", "section__year_level", "section__section_letter"))
    eligible = instructor_eligible(instructor.pk)
    return {"semester": configuration.semester_ref(semester), "instructor": {**instructor_ref(instructor),
                                                                             "eligible": eligible,
                                                                             **workload(instructor.pk, semester.pk)},
            "results": [configuration.offering_payload(o, eligible=eligible) for o in offerings]}


def _locked_offering(offering_id):
    offering = SubjectOffering.objects.using(DB).select_for_update().select_related("semester").filter(
        pk=offering_id).first()
    if offering is None:
        raise services.AcademicPeriodNotFound()
    if offering.semester.status not in (SemesterStatus.DRAFT, SemesterStatus.ACTIVE):
        raise ConfigurationConflict("period_closed")  # historical teaching history is preserved as is
    active = list(TeachingAssignment.objects.using(DB).select_for_update()
                  .filter(offering=offering, status=AssignmentStatus.ACTIVE).order_by("assignment_id"))
    return offering, (active[0] if active else None)


def _end(auth, assignment, reason):
    TeachingAssignment.objects.using(DB).filter(pk=assignment.pk, status=AssignmentStatus.ACTIVE).update(
        status=AssignmentStatus.ENDED, active_slot=None, ended_at=CurrentTimestamp(), ended_by=auth.account,
        end_reason=reason)


def _guard_requirements(offering, next_instructor_id):
    """AC-R05 fail-closed guard. The clearance model has no audited responsibility-transfer mechanism,
    so an assignment change is refused while any unresolved subject-instructor requirement of the
    offering would be left with a signatory who is not the offering's (next) active instructor. A
    reassignment back to that signatory, or a change after every requirement is Signed, is allowed;
    signatory IDs are never rewritten. Revocation (``next_instructor_id`` None) leaves nobody, so it
    is refused while any unresolved requirement exists. Locks follow the offering/assignment locks."""
    from apps.clearance.services import unresolved_instructor_requirements
    rows = unresolved_instructor_requirements(offering.pk, lock=True)
    stranded = [r for r in rows if r["signatory_id"] != next_instructor_id]
    if stranded:
        raise ConfigurationConflict("unresolved_requirements",
                                    [offering.mis_code or offering.subject.code, str(len(stranded))])


def lock_eligible_instructor(instructor_id):
    if not Account.objects.using(DB).select_for_update().filter(pk=instructor_id).exists():
        raise services.AcademicPeriodNotFound()
    if not instructor_eligible(instructor_id):
        raise ConfigurationConflict("instructor_ineligible")


def assign_offerings(*, actor, instructor_account_id, semester_id, offering_ids):
    """Atomic multiple-offering assignment of one eligible instructor to UNASSIGNED offerings."""
    instructor_id = parse_id(instructor_account_id, "instructor_account_id")
    semester_id = parse_id(semester_id, "semester_id")
    offering_ids = parse_id_list(offering_ids, "offering_ids", MAX_BATCH, allow_empty=False)

    def apply(auth):
        semester = Semester.objects.using(DB).select_for_update().filter(pk=semester_id).first()
        if semester is None:
            raise services.AcademicPeriodNotFound()
        if semester.status not in (SemesterStatus.DRAFT, SemesterStatus.ACTIVE):
            raise ConfigurationConflict("period_closed")
        offerings = list(SubjectOffering.objects.using(DB).select_for_update().select_related("subject", "section__course")
                         .filter(pk__in=offering_ids).order_by("offering_id"))
        if len(offerings) != len(offering_ids):
            raise services.AcademicPeriodNotFound()
        foreign = [o.mis_code or o.subject.code for o in offerings if o.semester_id != semester.pk]
        if foreign:
            raise ConfigurationConflict("cross_semester", foreign)
        lock_eligible_instructor(instructor_id)
        taken = list(TeachingAssignment.objects.using(DB).select_for_update().select_related("offering__subject")
                     .filter(offering_id__in=offering_ids, status=AssignmentStatus.ACTIVE).order_by("assignment_id"))
        if taken:
            raise ConfigurationConflict("already_assigned",
                                        [t.offering.mis_code or t.offering.subject.code for t in taken])
        for offering in offerings:
            _guard_requirements(offering, instructor_id)
        created = []
        for offering in offerings:
            row = TeachingAssignment.objects.using(DB).create(offering=offering, instructor_id=instructor_id,
                                                              active_slot=1, assigned_by=auth.account)
            configuration.audit(auth, "academic.teaching.assign", "offering", offering.pk, None,
                                {"assignment_id": row.pk, "instructor_account_id": instructor_id, "batch": True})
            created.append(offering.pk)
        return created
    ids = configuration.write(actor, "teaching", apply)
    return {"assigned": len(ids), "results": [configuration.offering_payload(o) for o in
                                              configuration._offerings_qs().filter(pk__in=ids).order_by("offering_id")]}


def assign_instructor(*, actor, offering_id, instructor_account_id, expected_assignment_id):
    """Assign or REASSIGN one offering's instructor. ``expected_assignment_id`` is the current
    assignment the School Admin saw (None when none); if it changed, nothing happens."""
    offering_id = parse_id(offering_id, "offering_id")
    instructor_id = parse_id(instructor_account_id, "instructor_account_id")
    if expected_assignment_id is not None:
        expected_assignment_id = parse_id(expected_assignment_id, "expected_assignment_id")

    def apply(auth):
        offering, current = _locked_offering(offering_id)
        if (current.pk if current else None) != expected_assignment_id:
            raise ConfigurationConflict("assignment_changed")
        if current is not None and current.instructor_id == instructor_id:
            raise ConfigurationConflict("no_change")
        lock_eligible_instructor(instructor_id)
        _guard_requirements(offering, instructor_id)
        if current is not None:
            _end(auth, current, "replaced")
        created = TeachingAssignment.objects.using(DB).create(
            offering=offering, instructor_id=instructor_id, active_slot=1, assigned_by=auth.account)
        configuration.audit(auth, "academic.teaching.assign", "offering", offering.pk,
                            {"assignment_id": current.pk, "instructor_account_id": current.instructor_id}
                            if current else None,
                            {"assignment_id": created.pk, "instructor_account_id": instructor_id})
        return offering.pk
    pk = configuration.write(actor, "teaching", apply)
    return configuration.offering_payload(configuration._offerings_qs().get(pk=pk))


def end_assignment(*, actor, offering_id, expected_assignment_id, reason_code):
    """Revoke the current assignment (kept as Ended history)."""
    offering_id = parse_id(offering_id, "offering_id")
    expected_assignment_id = parse_id(expected_assignment_id, "expected_assignment_id")
    if type(reason_code) is not str or reason_code not in END_REASONS:
        raise services.AcademicPeriodInvalid({"reason_code": "invalid"})

    def apply(auth):
        offering, current = _locked_offering(offering_id)
        if current is None or current.pk != expected_assignment_id:
            raise ConfigurationConflict("assignment_changed")
        _guard_requirements(offering, None)
        _end(auth, current, reason_code)
        configuration.audit(auth, "academic.teaching.end", "offering", offering.pk,
                            {"assignment_id": current.pk, "instructor_account_id": current.instructor_id},
                            {"assignment_id": current.pk, "status": "Ended", "end_reason": reason_code})
        return offering.pk
    pk = configuration.write(actor, "teaching", apply)
    return configuration.offering_payload(configuration._offerings_qs().get(pk=pk))


def assignment_history(*, actor, offering_id):
    configuration.authorize_read(actor, "teaching")
    offering = SubjectOffering.objects.using(DB).filter(pk=parse_id(offering_id, "offering_id")).first()
    if offering is None:
        raise services.AcademicPeriodNotFound()
    rows = (TeachingAssignment.objects.using(DB).select_related("instructor__profile")
            .filter(offering=offering).order_by("-assignment_id")[:50])
    return {"offering_id": offering.pk, "results": [assignment_payload(a) for a in rows]}
