"""Instructor read access to their OWN current teaching offerings and enrolled students (read only).

Reuses two pinned catalogue v2.0 Instructor defaults; no permission is added or changed:

* ``clearance.assignments.self.read`` - "Read only teaching, adviser and fixed/dynamic signatory
  assignments resolved to the actor": the Active semester offerings currently assigned to the actor.
* ``clearance.requests.assigned.read`` - "Read only students/requests for the actor's resolved
  current teaching or authorized signatory responsibility": the students enrolled (finalized
  participation) in ONE of those offerings, with that subject's clearance requirement status.

Every call, fresh: switch WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED (default off, refused in
production) on top of the base academic-period switch; protected executor off; a persisted, active,
Approved, non-framework account with a GENUINE active Instructor assignment; the selected Instructor
context when role context is enforced; active academic and clearance services; the exact effective
permission (account-specific Deny wins). An offering the actor does not CURRENTLY teach answers
404 exactly like a missing one, so unrelated offerings and students are never revealed. Nothing
here signs, approves or changes a clearance requirement.
"""

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS

from apps.access_control.models import AccountRole, Service
from apps.access_control.services import has_permission
from apps.accounts.active_role_context import allowed_role_ids, context_enabled, selected_scope
from apps.accounts.models import Account

from . import services
from .models import AssignmentStatus, ParticipationSubject, SemesterStatus, SubjectOffering

DB = DEFAULT_DB_ALIAS
SETTING = "WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED"
ASSIGNMENTS_CODE = "clearance.assignments.self.read"
STUDENTS_CODE = "clearance.requests.assigned.read"
MAX_STUDENTS = 200


def enabled():
    return services.gate_open() and getattr(settings, SETTING, False) is True


def authorize_instructor(actor, permission_code):
    if not enabled():
        raise services.AcademicPeriodUnavailable("Instructor class lists are not activated.")
    if services._executor_enabled():
        raise services.AcademicPeriodUnavailable("The protected writer has no class-list operation.")
    if (not isinstance(actor, Account) or actor._state.adding or actor._state.db != DB
            or type(actor.pk) is not int or not 1 <= actor.pk <= services.MAX_ID):
        raise services.AcademicPeriodDenied()
    account = Account.objects.using(DB).filter(pk=actor.pk).first()
    if (account is None or account.is_staff or account.is_superuser or not account.is_active
            or account.request_status != "Approved"):
        raise services.AcademicPeriodDenied()
    roles = frozenset(AccountRole.objects.using(DB).filter(
        account_id=account.pk, role__role_name="Instructor", role__is_active=True).values_list("role_id", flat=True))
    if not roles:
        raise services.AcademicPeriodDenied()
    if context_enabled():
        scope = selected_scope()
        if (scope is None or scope.account_id != account.pk or scope.role_id is None
                or not allowed_role_ids(account.pk, scope.role_id) & roles):
            raise services.AcademicPeriodDenied("instructor_context_required")
    active = set(Service.objects.using(DB).filter(service_code__in=(services.SERVICE_CODE, "clearance"),
                                                  is_active=True).values_list("service_code", flat=True))
    if active != {services.SERVICE_CODE, "clearance"}:
        raise services.AcademicPeriodUnavailable("The academic and clearance services must be active.")
    if not has_permission(account, permission_code):
        raise services.AcademicPeriodDenied()
    return account


def _mine(account):
    """Offerings of the Active semester whose CURRENT assignment is this instructor."""
    return (SubjectOffering.objects.using(DB).select_related("semester__school_year", "section__course", "subject")
            .filter(semester__status=SemesterStatus.ACTIVE, teaching_assignments__status=AssignmentStatus.ACTIVE,
                    teaching_assignments__instructor_id=account.pk))


def _offering(offering, students=None):
    from .configuration import offering_mis_code, section_ref, semester_ref, subject_ref
    body = {"offering_id": offering.pk, "mis_code": offering_mis_code(offering), "semester": semester_ref(offering.semester),
            "section": section_ref(offering.section), "subject": subject_ref(offering.subject),
            "student_count": ParticipationSubject.objects.using(DB).filter(offering=offering).count()}
    if students is not None:
        body["students"] = students
    return body


def my_offerings(*, actor):
    account = authorize_instructor(actor, ASSIGNMENTS_CODE)
    rows = _mine(account).order_by("subject__code", "section__year_level", "section__section_letter", "offering_id")
    return {"results": [_offering(o) for o in rows]}


def offering_students(*, actor, offering_id):
    from apps.clearance.models import ClearanceRequirement
    from .teaching import _full_name
    if type(offering_id) is not int or not 1 <= offering_id <= services.MAX_ID:
        raise services.AcademicPeriodNotFound()
    account = authorize_instructor(actor, STUDENTS_CODE)
    offering = _mine(account).filter(pk=offering_id).first()
    if offering is None:
        raise services.AcademicPeriodNotFound()  # not currently theirs: indistinguishable from missing
    rows = (ParticipationSubject.objects.using(DB)
            .select_related("participation__student__profile", "participation__clearance")
            .filter(offering=offering).order_by("participation__student__school_id")[:MAX_STUDENTS])
    students = []
    for row in rows:
        participation = row.participation
        clearance = getattr(participation, "clearance", None)
        requirement = (ClearanceRequirement.objects.using(DB)
                       .filter(clearance=clearance, requirement_key=f"subject:{row.subject_id}").first()
                       if clearance is not None else None)
        students.append({"ctug_id": participation.student.school_id, "full_name": _full_name(participation.student),
                         "student_type": participation.student_type, "year_level": participation.year_level,
                         "requirement": {"status": requirement.status,
                                         "signatory_is_you": requirement.signatory_id == account.pk}
                         if requirement else None})
    return _offering(offering, students)
