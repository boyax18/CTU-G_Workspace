"""WF-06.01/02 requirements inside finalization and audited departmental and Class Adviser reassignment."""

from django.db import DEFAULT_DB_ALIAS, transaction
from django.db.models import Exists, OuterRef, Q

from .models import (
    DEPARTMENTAL_REQUIREMENTS, ClassAdviserChange, ClearanceRequest, ClearanceRequirement, ClearanceStatus,
    DepartmentalAppointment, RequestStatus, RequirementAssignmentChange, RequirementKind, RequirementSignoff,
    RequirementStatus, SemesterClearance,
)

DB = DEFAULT_DB_ALIAS


class ClearanceCreationRefused(Exception):
    REASONS = frozenset({"subject_mismatch", "no_subjects", "clearance_exists", "transaction_required",
                         "invalid_participation", "signatory_conflict"})

    def __init__(self, reason):
        self.reason = reason if reason in self.REASONS else "subject_mismatch"
        super().__init__("The semester clearance could not be created.")


def create_semester_clearance(participation, subject_rows):
    """Build one clearance for the finalized participation inside its existing transaction."""
    from apps.academic.models import SemesterParticipation
    from apps.academic.teaching import current_assignment, instructor_eligible
    if not transaction.get_connection(DB).in_atomic_block:
        raise ClearanceCreationRefused("transaction_required")
    if (participation._state.adding or not SemesterParticipation.objects.using(DB).filter(
            pk=participation.pk, student_id=participation.student_id, semester_id=participation.semester_id).exists()):
        raise ClearanceCreationRefused("invalid_participation")
    existing = SemesterClearance.objects.using(DB).filter(student_id=participation.student_id,
                                                           semester_id=participation.semester_id).first()
    if existing is not None:
        if existing.participation_id != participation.pk:
            raise ClearanceCreationRefused("clearance_exists")
        return existing
    if not subject_rows:
        raise ClearanceCreationRefused("no_subjects")
    subjects = []
    for row in subject_rows:
        if (row.participation_id != participation.pk or row.offering.subject_id != row.subject_id
                or row.offering.semester_id != participation.semester_id):
            raise ClearanceCreationRefused("subject_mismatch")
        if row.instructor_id == participation.student_id:
            raise ClearanceCreationRefused("signatory_conflict")
        assignment = current_assignment(row.offering)
        signatory = (row.instructor_id if assignment and assignment.instructor_id == row.instructor_id
                     and instructor_eligible(row.instructor_id) else None)
        subjects.append(ClearanceRequirement(requirement_key=f"subject:{row.subject_id}",
                                             kind=RequirementKind.SUBJECT_INSTRUCTOR, subject_id=row.subject_id,
                                             offering_id=row.offering_id, signatory_id=signatory))
    if len({row.subject_id for row in subjects}) != len(subjects):
        raise ClearanceCreationRefused("subject_mismatch")
    clearance, created = SemesterClearance.objects.using(DB).get_or_create(
        student_id=participation.student_id, semester_id=participation.semester_id,
        defaults={"participation": participation})
    if clearance.participation_id != participation.pk:
        raise ClearanceCreationRefused("clearance_exists")
    if created:
        requirements = subjects + _additional_requirements(participation)
        for requirement in requirements:
            requirement.clearance = clearance
        ClearanceRequirement.objects.using(DB).bulk_create(requirements)
    return clearance


def _additional_requirements(participation):
    from apps.academic.teaching import instructor_eligible

    def eligible(instructor_id):
        return instructor_id != participation.student_id and instructor_eligible(instructor_id)

    adviser_id = participation.section.adviser_id if participation.section_id else None
    # A fee obligation does not select the Treasurer. CL-04 resolves it from valid settlement evidence.
    requirements = [
        ClearanceRequirement(kind=RequirementKind.TREASURER_FEE, requirement_key=RequirementKind.TREASURER_FEE),
        ClearanceRequirement(kind=RequirementKind.CLASS_ADVISER, requirement_key=RequirementKind.CLASS_ADVISER,
                             signatory_id=adviser_id if eligible(adviser_id) else None),
        ClearanceRequirement(kind=RequirementKind.STUDENT_SIGNATURE, requirement_key=RequirementKind.STUDENT_SIGNATURE,
                             signatory_id=participation.student_id),
    ]
    current = {row.position: row for row in DepartmentalAppointment.objects.using(DB).filter(
        semester_id=participation.semester_id, active_slot=1, position__in=DEPARTMENTAL_REQUIREMENTS)}
    for position, kind in DEPARTMENTAL_REQUIREMENTS.items():
        appointment = current.get(position)
        if appointment and not eligible(appointment.account_id):
            appointment = None
        requirements.append(ClearanceRequirement(kind=kind, requirement_key=kind, appointment=appointment,
                                                 signatory_id=appointment.account_id if appointment else None))
    return requirements


def pending_departmental_requirements(semester_id):
    """Only pending, canonical requirements without a current approval.

    INT-02: a Department Chairperson requirement reopened by a payment reversal keeps its withdrawn approval as
    history (slot retired); it is pending again and follows the current appointment like any other pending one."""
    return (ClearanceRequirement.objects.using(DB).filter(
        clearance__semester_id=semester_id, clearance__status=ClearanceStatus.UNCLEARED,
        kind__in=DEPARTMENTAL_REQUIREMENTS.values(), status=RequirementStatus.PENDING,
    ).filter(~Exists(RequirementSignoff.objects.using(DB).filter(requirement_id=OuterRef("pk"), current_slot=1))))


def transferable_requirements(semester_id, position, previous):
    assignment = Q(appointment__isnull=True, signatory__isnull=True)
    if previous:
        assignment |= Q(appointment_id=previous.pk)
    return pending_departmental_requirements(semester_id).filter(assignment, kind=DEPARTMENTAL_REQUIREMENTS[position])


def _pending_requests(requirement_ids):
    """{requirement_id: its Pending request attempt}; read after the requirement rows are locked."""
    return {row.requirement_id: row for row in ClearanceRequest.objects.using(DB).filter(
        requirement_id__in=list(requirement_ids), current_slot=1, status=RequestStatus.PENDING)}


def transfer_departmental_requirements(previous, appointment):
    """Called under the same academic/clearance and semester locks as the appointment write."""
    if appointment.position not in DEPARTMENTAL_REQUIREMENTS:
        return
    rows = transferable_requirements(appointment.semester_id, appointment.position, previous)
    rows = list(rows.select_related("clearance").select_for_update().order_by("pk"))
    pending = _pending_requests(row.pk for row in rows)
    events, updates = [], []
    for row in rows:
        signatory = appointment.account_id if row.clearance.student_id != appointment.account_id else None
        if signatory is None and row.signatory_id is None:
            continue  # A vacant requirement cannot be assigned to the Student whose clearance this is.
        events.append(RequirementAssignmentChange(requirement=row, previous_signatory_id=row.signatory_id,
                                                  new_signatory_id=signatory, previous_appointment_id=row.appointment_id,
                                                  new_appointment=appointment, request=pending.get(row.pk)))
        row.signatory_id = signatory
        row.appointment = appointment if signatory is not None else None
        updates.append(row)
    if events:
        RequirementAssignmentChange.objects.using(DB).bulk_create(events)
        ClearanceRequirement.objects.using(DB).bulk_update(updates, ["signatory", "appointment"])


# ---- Class Adviser replacement (business rule 19) ---------------------------------------------------------------

def class_adviser_requirements(section_id):
    """Unfinished Class Adviser requirements of the Students enrolled in a section: Pending, without any approval
    evidence, in an Uncleared clearance of a semester that is not Archived (a Closed semester's unfinished clearance
    continues; Archived records are protected)."""
    from apps.academic.models import SemesterStatus
    return (ClearanceRequirement.objects.using(DB)
            .filter(kind=RequirementKind.CLASS_ADVISER, status=RequirementStatus.PENDING,
                    clearance__status=ClearanceStatus.UNCLEARED, clearance__participation__section_id=section_id)
            .exclude(clearance__semester__status__in=(SemesterStatus.ARCHIVED, SemesterStatus.DRAFT))
            .filter(~Exists(RequirementSignoff.objects.using(DB).filter(requirement_id=OuterRef("pk")))))


def adviser_transfer_available():
    """Whether clearance.0007 is applied (its adviser-change table exists), checked on every change.

    A database still awaiting the WF-06 migrations (for example ctug_workspace before INT-05) keeps the earlier
    behaviour: the section change succeeds and moves nothing, exactly as before this feature, instead of failing an
    already active Academic Configuration on the missing clearance columns. The clearance features that act on these
    requirements stay off there until their migrations are verified (readiness check cl_phase3_clearance)."""
    from django.db import connections
    connection = connections[DB]
    with connection.cursor() as cursor:
        return ClassAdviserChange._meta.db_table in connection.introspection.table_names(cursor)


def lock_for_adviser_change():
    """The framework administration's entry lock: the academic service row that every academic and clearance write
    locks first, so a section change and a clearance request or decision are serialized (no other lock is held)."""
    from apps.access_control.models import Service
    list(Service.objects.using(DB).select_for_update().filter(service_code="academic"))


def transfer_class_adviser_requirements(*, section_id, previous_adviser_id, new_adviser_id, changed_by_id,
                                        changed_role_id=None):
    """Record the section's adviser change and move its unfinished Class Adviser requirements to the replacement.

    Called inside the section change's own transaction, after the academic service and section rows are locked (the
    same first lock every clearance request, decision and automatic run takes) and after the replacement was validated
    as an eligible Instructor. The replacement comes from the authoritative section record (``new_adviser_id`` is the
    value being stored on it; None clears it to Not assigned). For each requirement, under its row lock: the signatory
    becomes the replacement (or vacant when cleared, or when the replacement is that clearance's own Student); its
    Pending request attempt, if any, stays the same row and is now decided by the replacement only, since every queue
    and decision requires the requirement's current signatory and the section's current adviser. Signed requirements,
    approvals, signature versions and decided requests are never touched. When at least one requirement moves, one
    ``ClassAdviserChange`` (previous adviser, replacement, actor, role, time) and one ``RequirementAssignmentChange`` per
    moved requirement are recorded; UNIQUE(requirement, adviser_change) and the in-place update prevent duplicate
    requirements and requests. A change that moves nothing is audited by Academic Configuration alone, so an account
    that was only ever a section adviser stays deletable as before.
    """
    if not transaction.get_connection(DB).in_atomic_block:
        raise RuntimeError("A Class Adviser change requires the section change's transaction.")
    if previous_adviser_id == new_adviser_id or not adviser_transfer_available():
        return None, 0
    rows = list(class_adviser_requirements(section_id).select_related("clearance")
                .select_for_update(of=("self",)).order_by("pk"))
    moves = []
    for row in rows:
        signatory = new_adviser_id if new_adviser_id is not None and new_adviser_id != row.clearance.student_id else None
        if signatory != row.signatory_id:
            moves.append((row, signatory))
    if not moves:  # the section change itself is audited by Academic Configuration; no clearance work moved
        return None, 0
    pending = _pending_requests(row.pk for row, _signatory in moves)
    change = ClassAdviserChange.objects.using(DB).create(
        section_id=section_id, previous_adviser_id=previous_adviser_id, new_adviser_id=new_adviser_id,
        changed_by_id=changed_by_id, changed_role_id=changed_role_id)
    events = [RequirementAssignmentChange(requirement=row, previous_signatory_id=row.signatory_id,
                                          new_signatory_id=signatory, adviser_change=change, request=pending.get(row.pk))
              for row, signatory in moves]
    for row, signatory in moves:
        row.signatory_id = signatory
    RequirementAssignmentChange.objects.using(DB).bulk_create(events)
    ClearanceRequirement.objects.using(DB).bulk_update([row for row, _signatory in moves], ["signatory"])
    return change, len(moves)


def clearance_summary(clearance):
    """Own-record presentation: requirement kinds and Pending/Signed state, never other Students' data."""
    if clearance is None:
        return None
    rows = list(ClearanceRequirement.objects.using(DB).select_related("subject", "signatory__profile")
                .filter(clearance=clearance).exclude(status=RequirementStatus.SUPERSEDED).order_by("kind", "requirement_key"))
    from apps.academic.teaching import _full_name
    return {"clearance_id": clearance.pk, "status": clearance.status,
            "requirements": [{"kind": r.kind, "status": r.status,
                              "unresolved": r.status == RequirementStatus.PENDING and r.signatory_id is None,
                              "subject": {"subject_id": r.subject_id, "code": r.subject.code, "title": r.subject.title}
                              if r.subject_id else None,
                              "signatory": _full_name(r.signatory) if r.signatory_id else None}
                             for r in rows],
            "pending_count": sum(1 for r in rows if r.status == RequirementStatus.PENDING),
            "reconciliation_required": clearance.status == ClearanceStatus.UNCLEARED
            and clearance.semester.status != "Archived" and any(r.kind == RequirementKind.SCHOOL_ADMIN_FINAL for r in rows),
            "correction_required": _correction_required(clearance)}


def _correction_required(clearance):
    """INT-02: completed, invalidated by a payment reversal, not complete again (False before clearance.0008)."""
    if clearance.status != ClearanceStatus.UNCLEARED:
        return False
    from . import reconciliation
    return reconciliation.available() and reconciliation.correction_state(clearance)["required"]


# ---- AC-R05: unresolved instructor requirements of one offering -----------------------------
# Signed is the only terminal requirement state; every other (current or future) state is unresolved.
TERMINAL_REQUIREMENT_STATUSES = frozenset({RequirementStatus.SIGNED})


def unresolved_instructor_requirements(offering_id, lock=False):
    """Unresolved subject-instructor requirements bound to an offering (requirement id + signatory
    only, never Student data). ``lock`` takes row locks (requirement-id order) inside the caller's
    transaction, after the caller has locked the offering and its assignment rows. There is no audited
    responsibility-transfer mechanism in this model, so callers must refuse (fail closed) any
    assignment change that would leave one of these with a signatory who is no longer assigned."""
    qs = (ClearanceRequirement.objects.using(DB)
          .filter(offering_id=offering_id, kind=RequirementKind.SUBJECT_INSTRUCTOR)
          .exclude(status__in=TERMINAL_REQUIREMENT_STATUSES).order_by("requirement_id"))
    if lock:
        qs = qs.select_for_update()
    return list(qs.values("requirement_id", "signatory_id"))


def unresolved_requirement_count(offering_id):
    return (ClearanceRequirement.objects.using(DB)
            .filter(offering_id=offering_id, kind=RequirementKind.SUBJECT_INSTRUCTOR)
            .exclude(status__in=TERMINAL_REQUIREMENT_STATUSES).count())


# ---- WF-11.01 dependency adapters (read-only counts for one semester) -------------------------

def pending_requirement_count(semester):
    return ClearanceRequirement.objects.using(DB).filter(clearance__semester_id=semester.pk,
                                                         status=RequirementStatus.PENDING).count()


def clearance_count(semester):
    return SemesterClearance.objects.using(DB).filter(semester_id=semester.pk).count()
