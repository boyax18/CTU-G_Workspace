"""WF-06 Phase 3 shared clearance evaluation (read side only; nothing here writes or authorizes).

Requirement states are stored as Pending, Signed and (legacy School Admin final only) Superseded; request attempts
as Pending, Approved and Rejected. The display state shown to the Student, the signatories and the School Admin is
DERIVED here from those records, the requirement's current assignment and the authoritative settlement evidence:

* ``Signed``    - the requirement has its current approval (manual or automatic);
* ``Pending``   - a current request attempt awaits the signatory's decision;
* ``Rejected``  - the latest attempt was rejected (remarks kept); requestable again once nothing blocks it;
                  (an Approved attempt that a payment reversal invalidated (INT-02) is history: the requirement is
                  Pending again and derives Locked or Available like one never requested);
* ``Available`` - a manual requirement that the Student may request now;
* ``Locked``    - not actionable yet, with a fixed reason: ``period_archived``, ``settlement_required``,
                  ``awaiting_signatures`` (the Department Chairperson waits for every other signature),
                  ``signatory_unresolved``, ``signatory_conflict``, ``assignment_changed``, ``signatory_ineligible``,
                  or ``automatic`` (Student and Treasurer signatures are applied automatically, never requested).

Legacy ``school_admin_final`` requirements are history only: never a prerequisite, never authority, never counted.
Settlement comes from apps.finance.settlement.settlement_evidence (valid, non-reversed payments only).
"""

from django.db import DEFAULT_DB_ALIAS

from apps.academic.teaching import _full_name, current_assignment, instructor_eligible

from .models import (
    DEPARTMENTAL_REQUIREMENTS, ClearanceRequest, ClearanceRequirement, ClearanceStatus, RequestStatus,
    RequirementKind, RequirementSignoff, RequirementStatus,
)

DB = DEFAULT_DB_ALIAS
K = RequirementKind
MANUAL_KINDS = frozenset({K.SUBJECT_INSTRUCTOR, K.COMPUTER_LAB, K.ORGANIZATION_ADVISER, K.CLASS_ADVISER})
AUTOMATIC_KINDS = frozenset({K.STUDENT_SIGNATURE, K.TREASURER_FEE})
FINAL_KIND = K.DEPARTMENT_CHAIRPERSON
DEPARTMENTAL_KINDS = frozenset(DEPARTMENTAL_REQUIREMENTS.values())
REQUESTABLE_KINDS = MANUAL_KINDS | {FINAL_KIND}
QUEUES = {"subject": frozenset({K.SUBJECT_INSTRUCTOR}), "departmental": DEPARTMENTAL_KINDS,
          "advisory": frozenset({K.CLASS_ADVISER})}
QUEUE_OF = {kind: queue for queue, kinds in QUEUES.items() for kind in kinds}
LOCKED, AVAILABLE, PENDING, REJECTED, SIGNED, SUPERSEDED, LEGACY = (
    "Locked", "Available", "Pending", "Rejected", "Signed", "Superseded", "Legacy")
LABELS = {
    K.SUBJECT_INSTRUCTOR: "Subject instructor", K.TREASURER_FEE: "Organization Treasurer",
    K.COMPUTER_LAB: "Computer Lab In-charge", K.ORGANIZATION_ADVISER: "Organization Adviser",
    K.CLASS_ADVISER: "Class Adviser", K.DEPARTMENT_CHAIRPERSON: "Department Chairperson",
    K.STUDENT_SIGNATURE: "Student signature", K.SCHOOL_ADMIN_FINAL: "School Admin final approval (legacy)",
}
# Display order of the non-subject requirements (the document's signatory blocks).
ORDER = {K.SUBJECT_INSTRUCTOR: 0, K.TREASURER_FEE: 1, K.COMPUTER_LAB: 2, K.CLASS_ADVISER: 3, K.STUDENT_SIGNATURE: 4,
         K.ORGANIZATION_ADVISER: 5, K.DEPARTMENT_CHAIRPERSON: 6, K.SCHOOL_ADMIN_FINAL: 7}


def iso(value):
    return value.isoformat() if value else None


def counted(requirement):
    """Requirements that decide completion (legacy School Admin finals never do)."""
    return requirement.kind != K.SCHOOL_ADMIN_FINAL and requirement.status != RequirementStatus.SUPERSEDED


def obligation_for(clearance):
    from apps.finance.models import FeeObligation
    return FeeObligation.objects.using(DB).filter(participation_id=clearance.participation_id).first()


def money(value):
    return None if value is None else f"{value:.2f}"


def settlement(clearance, obligation=None):
    """The clearance's financial prerequisite from the ledger (never from the client or a cached flag)."""
    from apps.finance.settlement import settlement_evidence
    if obligation is None:
        obligation = obligation_for(clearance)
    if obligation is None:
        return {"valid": False, "state": "missing", "obligation_id": None, "fee": None, "paid": None, "balance": None,
                "valid_payments": 0, "reversed_payments": 0, "settled_at": None, "rule": None, "evidence": None}
    evidence = settlement_evidence(obligation.pk)
    valid = bool(evidence["settled"] and evidence["consistent"])
    if not evidence["consistent"]:
        state = "inconsistent"
    elif valid:
        state = "zero_fee" if evidence["zero_fee"] else "paid"
    else:
        state = "partial" if evidence["paid"] > 0 else "unpaid"
    treasurer = evidence["treasurer"]
    return {"valid": valid, "state": state, "obligation_id": obligation.pk, "fee": money(evidence["fee"]),
            "paid": money(evidence["paid"]), "balance": money(evidence["fee"] - evidence["paid"]),
            "valid_payments": len(evidence["valid_payments"]), "reversed_payments": len(evidence["reversed_payments"]),
            "settled_at": iso(evidence["settled_at"]), "rule": treasurer["rule"] if treasurer else None,
            "evidence": evidence}


def assignment_problem(requirement, clearance, participation):
    """Why the requirement's assigned signatory cannot decide it now (None when the assignment is valid)."""
    signatory_id = requirement.signatory_id
    if signatory_id is None:
        return "signatory_unresolved"
    if signatory_id == clearance.student_id:
        return "signatory_conflict"
    kind = requirement.kind
    if kind == K.SUBJECT_INSTRUCTOR:
        assignment = current_assignment(requirement.offering) if requirement.offering_id else None
        if assignment is None or assignment.instructor_id != signatory_id:
            return "assignment_changed"
    elif kind in DEPARTMENTAL_KINDS:
        appointment = requirement.appointment if requirement.appointment_id else None
        if appointment is None or appointment.active_slot != 1 or appointment.account_id != signatory_id:
            return "assignment_changed"
    elif kind == K.CLASS_ADVISER:
        section = participation.section if participation.section_id else None
        if section is None or section.adviser_id != signatory_id:
            return "assignment_changed"
    else:
        return None
    if not instructor_eligible(signatory_id):
        return "signatory_ineligible"
    return None


def others_complete(requirements):
    """Every counted requirement except the Department Chairperson's is signed."""
    rows = [r for r in requirements if counted(r) and r.kind != FINAL_KIND]
    return bool(rows) and all(r.status == RequirementStatus.SIGNED for r in rows)


def all_complete(requirements):
    rows = [r for r in requirements if counted(r)]
    return (any(r.kind == FINAL_KIND for r in rows) and all(r.status == RequirementStatus.SIGNED for r in rows))


def evaluate(clearance, *, requirements, requests, settled, participation, archived):
    """One derived state per requirement: {requirement_id: (state, reason, requestable)}."""
    by_requirement = {}
    for row in sorted(requests, key=lambda q: (q.requirement_id, q.attempt)):
        by_requirement.setdefault(row.requirement_id, []).append(row)
    complete_before_final = others_complete(requirements)
    result = {}
    for requirement in requirements:
        history = by_requirement.get(requirement.pk, [])
        current = next((q for q in history if q.current_slot == 1), None)
        last = history[-1] if history else None
        if requirement.status == RequirementStatus.SUPERSEDED:
            result[requirement.pk] = (SUPERSEDED, None, False)
            continue
        if requirement.kind == K.SCHOOL_ADMIN_FINAL:
            result[requirement.pk] = (LEGACY, "legacy_not_authority", False)
            continue
        if requirement.status == RequirementStatus.SIGNED:
            result[requirement.pk] = (SIGNED, None, False)
            continue
        if requirement.kind in AUTOMATIC_KINDS:
            reason = ("period_archived" if archived else
                      "settlement_required" if requirement.kind == K.TREASURER_FEE and not settled else "automatic")
            result[requirement.pk] = (LOCKED, reason, False)
            continue
        if current is not None and current.status == RequestStatus.PENDING:
            result[requirement.pk] = (PENDING, None, False)
            continue
        if archived:
            blocker = "period_archived"
        elif clearance.status != ClearanceStatus.UNCLEARED:
            blocker = "already_cleared"
        elif not settled:
            blocker = "settlement_required"
        elif requirement.kind == FINAL_KIND and not complete_before_final:
            blocker = "awaiting_signatures"
        else:
            blocker = assignment_problem(requirement, clearance, participation)
        if last is not None and last.status == RequestStatus.REJECTED:
            result[requirement.pk] = (REJECTED, blocker, blocker is None)
        elif blocker is not None:
            result[requirement.pk] = (LOCKED, blocker, False)
        else:
            result[requirement.pk] = (AVAILABLE, None, True)
    return result


def load(clearance, *, lock=False):
    """Requirements (requirement_id order) and request attempts of one clearance."""
    requirements = (ClearanceRequirement.objects.using(DB)
                    .select_related("subject", "offering", "signatory__profile", "appointment")
                    .filter(clearance=clearance).order_by("pk"))
    requests = ClearanceRequest.objects.using(DB).filter(clearance=clearance).order_by("pk")
    if lock:
        requirements = requirements.select_for_update(of=("self",))
        requests = requests.select_for_update()
    return list(requirements), list(requests)


def current_signoffs(requirement_ids):
    return {row.requirement_id: row for row in RequirementSignoff.objects.using(DB)
            .select_related("signer__profile").filter(requirement_id__in=list(requirement_ids), current_slot=1)}


def person(account, snapshot=None):
    if snapshot:
        return snapshot
    if account is None:
        return None
    return _full_name(account) or account.school_id


def request_payload(row, *, include_people=False):
    data = {"request_id": row.pk, "attempt": row.attempt, "status": row.status, "origin": row.origin,
            "submitted_at": iso(row.submitted_at), "decided_at": iso(row.decided_at), "remarks": row.remarks,
            "invalidated_at": iso(row.invalidated_at)}
    if include_people:
        data["decided_by"] = person(row.decided_by) if row.decided_by_id else None
    return data


def sort_key(requirement):
    subject = requirement.subject.code if requirement.subject_id else ""
    return (ORDER.get(requirement.kind, 9), subject, requirement.pk)


def requirement_rows(clearance, *, requirements, requests, states, signoffs, include_people=False, names=None):
    """``names``: a completed document's captured printed names ({str(requirement_id): name}), which replace the live
    name of a line whose approval stores no signer name."""
    names = names or {}
    by_requirement = {}
    for row in requests:
        by_requirement.setdefault(row.requirement_id, []).append(row)
    rows = []
    for requirement in sorted(requirements, key=sort_key):
        state, reason, requestable = states[requirement.pk]
        signoff = signoffs.get(requirement.pk)
        subject = None
        if requirement.subject_id:
            subject = {"subject_id": requirement.subject_id, "code": requirement.subject.code,
                       "title": requirement.subject.title,
                       "mis_code": requirement.offering.mis_code if requirement.offering_id else None}
        name = (person(signoff.signer, signoff.signer_name) if signoff is not None
                else person(requirement.signatory) if requirement.signatory_id else None)
        if str(requirement.pk) in names:
            name = names[str(requirement.pk)]
        rows.append({
            "requirement_id": requirement.pk, "kind": requirement.kind, "label": LABELS.get(requirement.kind),
            "queue": QUEUE_OF.get(requirement.kind), "state": state, "reason": reason, "requestable": requestable,
            "subject": subject, "signatory": name, "signed_at": iso(requirement.signed_at),
            "method": signoff.method if signoff is not None else None,
            "requests": [request_payload(q, include_people=include_people)
                         for q in sorted(by_requirement.get(requirement.pk, []), key=lambda q: q.attempt)],
        })
    return rows


def progress_counts(requirements, states):
    counted_rows = [r for r in requirements if counted(r)]
    values = [states[r.pk][0] for r in counted_rows]
    return {"signed": values.count(SIGNED), "total": len(counted_rows), "pending": values.count(PENDING),
            "rejected": values.count(REJECTED), "available": values.count(AVAILABLE), "locked": values.count(LOCKED)}
