"""CL-06 Clearance reviews and CL-07 Department Chairperson final signing (signatory side).

Three destinations, each showing only requests whose requirement is CURRENTLY assigned to the caller:

* ``subject``      - subject Instructor requirements of the classes the caller currently teaches (the class's active
                     teaching assignment), i.e. Students actually enrolled through a finalized participation, with the
                     class MIS code;
* ``departmental`` - Computer Lab In-charge, Organization Adviser and Department Chairperson requirements under the
                     caller's current appointment (the Chairperson request exists only once every other requirement is
                     signed; apps.clearance.automatic creates it);
* ``advisory``     - Class Adviser requirements of the section the caller currently advises.

History (signed and rejected) lists the decisions the caller made. Reading needs WORKSPACE_CLEARANCE_REVIEWS_ENABLED and
``clearance.requests.assigned.read``; every decision also needs WORKSPACE_CLEARANCE_DECISIONS_ENABLED and the kind's
exact code (``clearance.subject_requests.sign`` for subjects, ``clearance.organization_requests.sign`` otherwise), in the
selected role context, with Explicit Deny precedence.

``decide`` runs in one durable MySQL transaction in the shared lock order and, immediately before writing, revalidates:
the switches and permissions; that the request is the requirement's current Pending attempt; that the caller is the
requirement's signatory AND still holds the underlying assignment (teaching assignment, appointment or section
advisership) and is eligible; the valid settlement (reversed payments never count); and, for an approval, the caller's
active signature (and, for the Chairperson, that every other requirement is signed). Approval binds the exact signature
version through apps.signatures.signing.create_signoff with the request, appointment and evidence; rejection needs
remarks and releases the requirement for a later resubmission. The Chairperson's approval and the clearance's Cleared
state (with ``final_signoff`` and the completed document's ``ClearanceDocumentSnapshot``) are written atomically;
School Admin approval is never required or accepted, and legacy
School Admin evidence is history only. Batch approval decides each explicitly selected request in its own transaction
and reports each outcome, so a stale selection never affects another request. Completed approvals are never changed by
a later appointment or assignment change.
"""

from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction
from django.db.models import Q

from apps.academic.configuration import semester_ref
from apps.academic.models import AssignmentStatus, Semester, SemesterParticipation, SemesterStatus
from apps.accounts.fields import CurrentTimestamp
from apps.signatures.models import Signature
from apps.signatures.signing import SigningRefused, create_signoff

from . import access, automatic, progress
from .access import ClearanceConflict, ClearanceInvalid, ClearanceNotFound
from .models import (
    ClearanceRequest, ClearanceStatus, RequestStatus, RequirementKind, RequirementStatus, SemesterClearance,
)
from .student import capture_document_snapshot, course_year_section, parse_id, parse_ids

DB = DEFAULT_DB_ALIAS
K = RequirementKind
PAGE_SIZE = 25
MAX_BATCH = 40
MAX_REMARKS = 500
STATUSES = ("pending", "signed", "rejected")
DECISION_CODES = {K.SUBJECT_INSTRUCTOR: access.SUBJECT_SIGN, K.COMPUTER_LAB: access.ORGANIZATION_SIGN,
                  K.ORGANIZATION_ADVISER: access.ORGANIZATION_SIGN, K.CLASS_ADVISER: access.ORGANIZATION_SIGN,
                  K.DEPARTMENT_CHAIRPERSON: access.ORGANIZATION_SIGN}


def _reviewer(actor):
    return access.authorize(actor, (access.ASSIGNED_READ,), gate=access.reviews_enabled)


def _queue(raw):
    if type(raw) is not str or raw not in progress.QUEUES:
        raise ClearanceInvalid({"queue": "invalid"})
    return raw


def _status(raw):
    if raw is None:
        return "pending"
    if type(raw) is not str or raw not in STATUSES:
        raise ClearanceInvalid({"status": "invalid"})
    return raw


def _page(raw):
    if raw is None:
        return 1
    page = parse_id(raw, "page")
    if page > 10_000:
        raise ClearanceInvalid({"page": "invalid"})
    return page


def _search(raw):
    if raw is None or raw == "":
        return None
    if type(raw) is not str or len(raw) > 60:
        raise ClearanceInvalid({"q": "invalid"})
    return raw.strip() or None


def assigned(rows, queue, account):
    """Pending requests whose requirement the account CURRENTLY holds (signatory plus underlying assignment)."""
    rows = rows.filter(requirement__signatory=account)
    if queue == "subject":
        return rows.filter(requirement__offering__teaching_assignments__instructor=account,
                           requirement__offering__teaching_assignments__status=AssignmentStatus.ACTIVE)
    if queue == "advisory":
        return rows.filter(clearance__participation__section__adviser=account)
    return rows.filter(requirement__appointment__active_slot=1, requirement__appointment__account=account)


def periods(*, actor):
    _reviewer(actor)
    rows = (Semester.objects.using(DB).select_related("school_year").exclude(status=SemesterStatus.DRAFT)
            .order_by("-school_year__start_year", "-term")[:40])
    return {"results": [semester_ref(row) for row in rows]}


def _filters(queue, account, semester_id):
    """Class (subject), section (advisory) or position (departmental) choices for the caller's own assignments."""
    from apps.academic.models import Section, SubjectOffering
    from .models import DepartmentalAppointment
    if queue == "subject":
        offerings = (SubjectOffering.objects.using(DB).select_related("subject", "section__course")
                     .filter(teaching_assignments__instructor=account, teaching_assignments__status=AssignmentStatus.ACTIVE))
        if semester_id:
            offerings = offerings.filter(semester_id=semester_id)
        return [{"value": row.pk, "label": f"{row.mis_code or '—'} · {row.subject.code} · {row.section.display_name}"}
                for row in offerings.order_by("subject__code", "pk").distinct()[:100]]
    if queue == "advisory":
        return [{"value": row.pk, "label": row.display_name} for row in
                Section.objects.using(DB).select_related("course").filter(adviser=account).order_by("pk")[:50]]
    from .models import DEPARTMENTAL_REQUIREMENTS
    appointments = DepartmentalAppointment.objects.using(DB).filter(account=account, active_slot=1)
    if semester_id:
        appointments = appointments.filter(semester_id=semester_id)
    kinds = sorted({DEPARTMENTAL_REQUIREMENTS[p] for p in appointments.values_list("position", flat=True)
                    if p in DEPARTMENTAL_REQUIREMENTS})
    return [{"value": kind, "label": progress.LABELS[kind]} for kind in kinds]


def _blocker(request, settle_cache):
    """Why a pending request cannot be approved now (display only; ``decide`` revalidates under locks)."""
    clearance = request.clearance
    requirement = request.requirement
    if clearance.semester.status == SemesterStatus.ARCHIVED:
        return "period_archived"
    if clearance.status != ClearanceStatus.UNCLEARED:
        return "already_cleared"
    if clearance.pk not in settle_cache:
        settle_cache[clearance.pk] = progress.settlement(clearance)["valid"]
    if not settle_cache[clearance.pk]:
        return "settlement_required"
    problem = progress.assignment_problem(requirement, clearance, clearance.participation)
    if problem:
        return problem
    if requirement.kind == progress.FINAL_KIND:
        requirements, _ = progress.load(clearance)
        if not progress.others_complete(requirements):
            return "prerequisites_incomplete"
    return None


def _row(request, *, pending, settle_cache, can_decide):
    clearance = request.clearance
    requirement = request.requirement
    participation = clearance.participation
    student = clearance.student
    blocker = _blocker(request, settle_cache) if pending else None
    return {
        **progress.request_payload(request), "requirement_id": requirement.pk, "kind": requirement.kind,
        "label": progress.LABELS.get(requirement.kind), "semester": semester_ref(clearance.semester),
        "student": {"ctug_id": student.school_id, "full_name": progress.person(student)},
        "course_year_section": course_year_section(participation),
        "subject": {"code": requirement.subject.code, "title": requirement.subject.title,
                    "mis_code": requirement.offering.mis_code if requirement.offering_id else None}
        if requirement.subject_id else None,
        "blocker": blocker, "can_decide": bool(pending and can_decide.get(requirement.kind) and blocker is None),
    }


def _decision_hints(actor):
    if not access.decisions_enabled():
        return {}
    hints = {}
    for kind, code in DECISION_CODES.items():
        hints[kind] = access.allowed(access.authorize, actor, (access.ASSIGNED_READ, code), gate=access.decisions_enabled)
    return hints


JOINS = ("clearance__semester__school_year", "clearance__student__profile", "clearance__participation__course",
         "clearance__participation__section__course", "requirement__subject", "requirement__offering",
         "requirement__appointment", "decided_by__profile")


def queue(*, actor, queue, semester_id=None, status=None, q=None, filter=None, page=None):
    auth = _reviewer(actor)
    queue, status, page, q = _queue(queue), _status(status), _page(page), _search(q)
    semester_id = parse_id(semester_id, "semester_id") if semester_id not in (None, "") else None
    rows = ClearanceRequest.objects.using(DB).select_related(*JOINS).filter(
        requirement__kind__in=progress.QUEUES[queue])
    if status == "pending":
        rows = assigned(rows.filter(status=RequestStatus.PENDING, current_slot=1), queue, auth.account)
    else:
        rows = rows.filter(status=RequestStatus.APPROVED if status == "signed" else RequestStatus.REJECTED,
                           decided_by=auth.account)
    if semester_id:
        rows = rows.filter(clearance__semester_id=semester_id)
    if filter not in (None, ""):
        if queue == "subject":
            rows = rows.filter(requirement__offering_id=parse_id(filter, "filter"))
        elif queue == "advisory":
            rows = rows.filter(clearance__participation__section_id=parse_id(filter, "filter"))
        elif filter in progress.DEPARTMENTAL_KINDS:
            rows = rows.filter(requirement__kind=filter)
        else:
            raise ClearanceInvalid({"filter": "invalid"})
    if q:
        for word in q.split()[:6]:
            rows = rows.filter(Q(clearance__student__school_id__icontains=word)
                               | Q(clearance__student__profile__first_name__icontains=word)
                               | Q(clearance__student__profile__last_name__icontains=word)
                               | Q(requirement__subject__code__icontains=word)
                               | Q(requirement__offering__mis_code__icontains=word))
    rows = rows.distinct().order_by("submitted_at", "pk") if status == "pending" else \
        rows.distinct().order_by("-decided_at", "-pk")
    total = rows.count()
    start = (page - 1) * PAGE_SIZE
    hints = _decision_hints(actor) if status == "pending" else {}
    cache = {}
    return {
        "queue": queue, "status": status, "page": page, "page_size": PAGE_SIZE, "total": total,
        "decisions_enabled": access.decisions_enabled(),
        "has_signature": Signature.objects.using(DB).filter(account=auth.account, is_active=True).exists(),
        "filters": _filters(queue, auth.account, semester_id),
        "results": [_row(row, pending=status == "pending", settle_cache=cache, can_decide=hints)
                    for row in rows[start:start + PAGE_SIZE]],
    }


def request_detail(*, actor, request_id):
    auth = _reviewer(actor)
    request = (ClearanceRequest.objects.using(DB).select_related(*JOINS)
               .filter(pk=parse_id(request_id, "request_id")).first())
    if request is None or (request.requirement.signatory_id != auth.account.pk and request.decided_by_id != auth.account.pk):
        raise ClearanceNotFound()
    clearance = request.clearance
    pending = request.status == RequestStatus.PENDING and request.current_slot == 1 and \
        request.requirement.signatory_id == auth.account.pk
    row = _row(request, pending=pending, settle_cache={}, can_decide=_decision_hints(actor) if pending else {})
    requirements, requests = progress.load(clearance)
    settle = progress.settlement(clearance)
    states = progress.evaluate(clearance, requirements=requirements, requests=requests, settled=settle["valid"],
                               participation=clearance.participation,
                               archived=clearance.semester.status == SemesterStatus.ARCHIVED)
    history = [progress.request_payload(q, include_people=True) for q in
               sorted((q for q in requests if q.requirement_id == request.requirement_id), key=lambda q: q.attempt)]
    show_all = request.requirement.kind == progress.FINAL_KIND
    return {
        "request": row, "history": history,
        "settlement": {"state": settle["state"], "valid": settle["valid"]},
        "clearance": {"clearance_id": clearance.pk, "status": clearance.status,
                      "progress": progress.progress_counts(requirements, states),
                      # The Chairperson sees every requirement it finalizes (kinds and states, no signature images).
                      "requirements": [{"kind": r.kind, "label": progress.LABELS.get(r.kind),
                                        "subject": r.subject.code if r.subject_id else None,
                                        "state": states[r.pk][0]}
                                       for r in sorted(requirements, key=progress.sort_key)
                                       if progress.counted(r)] if show_all else None},
    }


def _remarks(raw, decision):
    if decision == "approve":
        if raw not in (None, ""):
            raise ClearanceInvalid({"remarks": "not_allowed"})
        return None
    if type(raw) is not str or not raw.strip():
        raise ClearanceInvalid({"remarks": "required"})
    value = raw.strip()
    if len(value) > MAX_REMARKS or any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise ClearanceInvalid({"remarks": "invalid"})
    return value


def _assignment_evidence(requirement, participation):
    if requirement.kind == K.SUBJECT_INSTRUCTOR:
        from apps.academic.teaching import current_assignment
        assignment = current_assignment(requirement.offering)
        return {"teaching_assignment_id": assignment.pk if assignment else None, "offering_id": requirement.offering_id,
                "mis_code": requirement.offering.mis_code}
    if requirement.kind == K.CLASS_ADVISER:
        return {"section_id": participation.section_id}
    return {"appointment_id": requirement.appointment_id}


def decide(*, actor, request_id, decision, remarks=None, confirmed=None):
    request_id = parse_id(request_id, "request_id")
    if decision not in ("approve", "reject"):
        raise ClearanceInvalid({"decision": "invalid"})
    if confirmed is not True:
        raise ClearanceInvalid({"confirmed": "required"})
    remarks = _remarks(remarks, decision)
    peek = (ClearanceRequest.objects.using(DB).filter(pk=request_id)
            .values("requirement__kind", "clearance_id", "clearance__semester_id", "clearance__participation_id",
                    "requirement__signatory_id").first())
    if peek is None or peek["requirement__kind"] not in DECISION_CODES:
        raise ClearanceNotFound()
    codes = (access.ASSIGNED_READ, DECISION_CODES[peek["requirement__kind"]])
    auth = access.authorize(actor, codes, gate=access.decisions_enabled)
    if peek["requirement__signatory_id"] != auth.account.pk:
        raise ClearanceNotFound()
    obligation_id = automatic._obligation_id(peek["clearance__participation_id"])
    from apps.finance.models import FeeObligation
    try:
        with transaction.atomic(using=DB, durable=True):
            auth = access.lock_and_authorize(actor, codes, gate=access.decisions_enabled)
            semester = Semester.objects.using(DB).select_for_update().get(pk=peek["clearance__semester_id"])
            obligation = (FeeObligation.objects.using(DB).select_for_update().filter(pk=obligation_id).first()
                          if obligation_id else None)
            clearance = SemesterClearance.objects.using(DB).select_for_update().get(pk=peek["clearance_id"])
            requirements, requests = progress.load(clearance, lock=True)
            request = next((q for q in requests if q.pk == request_id), None)
            requirement = next((r for r in requirements if request and r.pk == request.requirement_id), None)
            if request is None or requirement is None or requirement.signatory_id != auth.account.pk:
                raise ClearanceNotFound()
            if semester.status == SemesterStatus.ARCHIVED:
                raise ClearanceConflict("period_archived")
            if (clearance.status != ClearanceStatus.UNCLEARED or request.status != RequestStatus.PENDING
                    or request.current_slot != 1 or requirement.status != RequirementStatus.PENDING):
                raise ClearanceConflict("already_decided")
            participation = SemesterParticipation.objects.using(DB).select_related("section").get(
                pk=clearance.participation_id)
            problem = progress.assignment_problem(requirement, clearance, participation)
            if problem:
                raise ClearanceConflict("assignment_changed", problem=problem)
            if decision == "reject":  # a rejection needs remarks, not a settlement or a signature
                changed = ClearanceRequest.objects.using(DB).filter(pk=request.pk, status=RequestStatus.PENDING).update(
                    status=RequestStatus.REJECTED, current_slot=None, decided_by=auth.account,
                    decided_role_id=auth.acting_role_id, decided_at=CurrentTimestamp(), remarks=remarks)
                if changed != 1:
                    raise ClearanceConflict("already_decided")
                return {"request_id": request.pk, "outcome": "rejected", "cleared": False}
            settle = progress.settlement(clearance, obligation)
            if not settle["valid"]:
                raise ClearanceConflict("settlement_required")
            final = requirement.kind == progress.FINAL_KIND
            if final and not progress.others_complete(requirements):
                raise ClearanceConflict("prerequisites_incomplete")
            signature = (Signature.objects.using(DB).select_for_update().defer("image")
                         .filter(account=auth.account, is_active=True).first())
            if signature is None:
                raise ClearanceConflict("signature_required")
            evidence = {"queue": progress.QUEUE_OF.get(requirement.kind), "request_id": request.pk,
                        "attempt": request.attempt, "origin": request.origin,
                        "assignment": _assignment_evidence(requirement, participation),
                        "settlement": {"obligation_id": settle["obligation_id"], "rule": settle["rule"],
                                       "settled_at": settle["settled_at"]},
                        "signature_version": signature.version}
            signoff = create_signoff(
                requirement=requirement, signer=auth.account, acting_role_id=auth.acting_role_id, signature=signature,
                request=request, appointment=requirement.appointment if requirement.appointment_id else None,
                evidence=evidence)
            requirement.status = RequirementStatus.SIGNED
            changed = ClearanceRequest.objects.using(DB).filter(pk=request.pk, status=RequestStatus.PENDING).update(
                status=RequestStatus.APPROVED, decided_by=auth.account, decided_role_id=auth.acting_role_id,
                decided_at=CurrentTimestamp())
            if changed != 1:
                raise ClearanceConflict("already_decided")
            cleared = False
            if final:
                if not progress.all_complete(requirements):
                    raise ClearanceConflict("prerequisites_incomplete")
                cleared = SemesterClearance.objects.using(DB).filter(
                    pk=clearance.pk, status=ClearanceStatus.UNCLEARED).update(
                    status=ClearanceStatus.CLEARED, cleared_at=CurrentTimestamp(), final_signoff=signoff) == 1
                if not cleared:
                    raise ClearanceConflict("state_changed")
                capture_document_snapshot(clearance)  # the completed document's identity, atomically
            else:
                automatic.ensure_final_request(clearance, requirements, requests, True, participation)
            return {"request_id": request.pk, "outcome": "approved", "signoff_id": signoff.pk, "cleared": cleared}
    except IntegrityError as exc:  # UNIQUE sign-off or request slot: a concurrent decision won
        raise ClearanceConflict("already_decided") from exc
    except SigningRefused as exc:
        raise ClearanceConflict("signature_required" if exc.reason == "signature_required" else "already_decided") from exc


def decide_many(*, actor, request_ids, confirmed=None):
    """Batch approval of explicitly selected requests: one transaction per request, one outcome per request."""
    ids = parse_ids(request_ids, "request_ids")
    if ids is None:
        raise ClearanceInvalid({"request_ids": "invalid"})
    if confirmed is not True:
        raise ClearanceInvalid({"confirmed": "required"})
    _reviewer(actor)
    if not access.decisions_enabled():
        raise access.ClearanceUnavailable("Clearance decisions are not activated.")
    results = []
    for request_id in ids:
        try:
            outcome = decide(actor=actor, request_id=request_id, decision="approve", confirmed=True)
            results.append({"request_id": request_id, "outcome": "approved", "cleared": outcome["cleared"]})
        except ClearanceConflict as exc:
            results.append({"request_id": request_id, "outcome": "refused", "reason": exc.reason})
        except ClearanceNotFound:
            results.append({"request_id": request_id, "outcome": "refused", "reason": "not_found"})
        except access.ClearanceDenied:
            results.append({"request_id": request_id, "outcome": "refused", "reason": "not_authorized"})
    return {"approved": sum(1 for r in results if r["outcome"] == "approved"), "results": results}
