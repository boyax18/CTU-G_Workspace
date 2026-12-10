"""CL-04 automatic Student and Treasurer signatures, and the CL-07 automatic Department Chairperson request.

``reconcile(clearance_id)`` is idempotent and retry-safe. In ONE durable MySQL transaction, in the shared lock order
(apps.clearance.access), it re-reads everything under locks and:

1. Student signature (switch WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED): applied once the Enrollment Verification
   is finalized (the clearance exists only then; settlement is not required), when the Student still holds an eligible
   Student role whose own scope grants ``clearance.requests.self.submit``, has an active signature and an ACTIVE
   ``clearance_student_signature`` consent.
2. Organization Treasurer signature (same switch): only when apps.finance.settlement.settlement_evidence reports a valid
   settlement (status Paid and the ledger of non-reversed payments consistent). The signer is exactly the Treasurer the
   approved rule names: one valid full payment -> its processing Treasurer; several valid payments (even by the same
   Treasurer) or an approved zero fee -> the semester's current Default Organization Treasurer. That Treasurer must hold
   an eligible Treasurer role whose own scope grants ``clearance.organization_requests.sign``, an active signature and an
   ACTIVE ``clearance_treasurer_signature`` consent. Nobody else is ever substituted; an outstanding balance, a reversed
   payment, a missing signature or a missing consent leaves the requirement outstanding.
3. Department Chairperson request (switch WORKSPACE_CLEARANCE_REVIEWS_ENABLED): created automatically, once, when every
   other counted requirement is signed, the settlement is valid and the Chairperson appointment is current and eligible.
   Approval itself is always the Chairperson's explicit decision (apps.clearance.reviews).

Every automatic approval stores the signer (never the account that triggered the run), the signer's role context, the
exact signature version and SHA-256, the purpose, the consent row, the time and structured evidence (enrollment, or the
settlement rule with its payment or appointment), plus the triggering account separately. Runs happen AFTER the
triggering transaction commits (finalization, payment, consent, signature save, appointment change, the Student's
request or explicit recovery), so a failure never undoes an enrollment or a payment: the requirement simply stays
outstanding until the next run. Revoking consent stops future runs only.

INT-02: a payment reversal that unsettles the fee withdraws the Treasurer approval (and a completion) inside the
reversal's own transaction (apps.clearance.reconciliation). Recovery is this module's ordinary run after the corrected
payment: the Treasurer is resolved again from VALID payments only and revalidated (role, signature, consent; nobody is
substituted), and after an invalidated Department Chairperson attempt the next attempt is created automatically once
every other requirement is signed again. The completion itself always needs the Chairperson's new explicit approval.
"""

import logging

from django.db import DEFAULT_DB_ALIAS, DatabaseError, IntegrityError, transaction

from apps.academic.models import Semester, SemesterParticipation, SemesterStatus
from apps.accounts.models import Account
from apps.signatures.consent import active_consent
from apps.signatures.models import ConsentPurpose, Signature
from apps.signatures.signing import SigningRefused, create_signoff

from . import access, progress
from .models import (
    ClearanceRequest, ClearanceRequirement, ClearanceStatus, DepartmentalAppointment, DepartmentalPosition,
    RequestOrigin, RequestStatus, RequirementKind, RequirementStatus, SemesterClearance, SignoffMethod,
)

DB = DEFAULT_DB_ALIAS
LOG = logging.getLogger("apps.clearance.automatic")
CLOSED = frozenset({SemesterStatus.ARCHIVED, SemesterStatus.DRAFT})
MAX_RECOVERY = 300  # clearances reconciled per recovery run; the rest wait for the next run


def _obligation_id(participation_id):
    from apps.finance.models import FeeObligation
    return FeeObligation.objects.using(DB).filter(participation_id=participation_id).values_list("pk", flat=True).first()


def _evidence(obligation_id):
    from apps.finance.settlement import settlement_evidence
    return settlement_evidence(obligation_id) if obligation_id else None


def _resolved_treasurer(evidence):
    if not evidence or not evidence["settled"] or not evidence["consistent"] or not evidence["treasurer"]:
        return None
    return evidence["treasurer"]


def _locked_signature(account):
    return Signature.objects.using(DB).select_for_update().defer("image").filter(account=account, is_active=True).first()


def _student(clearance, requirement, participation, accounts, triggered_by):
    if requirement is None:
        return "absent"
    if requirement.status != RequirementStatus.PENDING:
        return "signed"
    student = accounts.get(clearance.student_id)
    if student is None or requirement.signatory_id != clearance.student_id:
        return "signatory_conflict"
    role_id = access.role_holding(student, access.STUDENT, access.SELF_SUBMIT)
    if role_id is None:
        return "not_authorized"
    signature = _locked_signature(student)
    if signature is None:
        return "signature_required"
    consent = active_consent(student.pk, ConsentPurpose.CLEARANCE_STUDENT, lock=True)
    if consent is None:
        return "consent_required"
    create_signoff(
        requirement=requirement, signer=student, acting_role_id=role_id, signature=signature,
        method=SignoffMethod.AUTOMATIC, purpose=ConsentPurpose.CLEARANCE_STUDENT, consent=consent,
        triggered_by=triggered_by,
        evidence={"rule": "finalized_enrollment", "participation_id": participation.pk,
                  "semester_id": clearance.semester_id, "enrollment_finalized_at": progress.iso(participation.created_at),
                  "consent_id": consent.pk, "signature_version": signature.version})
    requirement.status = RequirementStatus.SIGNED
    return "signed_now"


def _treasurer(clearance, requirement, evidence, accounts, triggered_by):
    if requirement is None:
        return "absent"
    if requirement.status != RequirementStatus.PENDING:
        return "signed"
    rule = _resolved_treasurer(evidence)
    if rule is None:
        return "settlement_required" if not evidence or not evidence["settled"] or not evidence["consistent"] \
            else "signatory_unresolved"
    if rule["account_id"] is None:
        return "signatory_unresolved"
    if rule["account_id"] == clearance.student_id:
        return "signatory_conflict"
    appointment = None
    if rule["rule"] == "default_treasurer":
        appointment = DepartmentalAppointment.objects.using(DB).filter(
            pk=rule["appointment_id"], semester_id=clearance.semester_id, active_slot=1,
            position=DepartmentalPosition.DEFAULT_TREASURER, account_id=rule["account_id"]).first()
        if appointment is None:
            return "signatory_unresolved"
    signer = accounts.get(rule["account_id"])
    if signer is None:
        return "state_changed"
    role_id = access.role_holding(signer, "Treasurer", access.ORGANIZATION_SIGN)
    if role_id is None:
        return "not_authorized"
    signature = _locked_signature(signer)
    if signature is None:
        return "signature_required"
    consent = active_consent(signer.pk, ConsentPurpose.CLEARANCE_TREASURER, lock=True)
    if consent is None:
        return "consent_required"
    record = {"rule": rule["rule"], "obligation_id": evidence["obligation_id"], "fee": progress.money(evidence["fee"]),
              "paid": progress.money(evidence["paid"]), "settled_at": progress.iso(evidence["settled_at"]),
              "zero_fee": evidence["zero_fee"],
              "valid_payment_ids": [row["payment_id"] for row in evidence["valid_payments"]],
              "reversed_payment_ids": [row["payment_id"] for row in evidence["reversed_payments"]],
              "consent_id": consent.pk, "signature_version": signature.version}
    if rule["rule"] == "processing_treasurer":
        record["payment_id"] = rule["payment_id"]
        payment = evidence["valid_payments"][0]
        record["receipt_number"] = payment["receipt__receipt_number"]
    else:
        record["appointment_id"] = appointment.pk
    create_signoff(
        requirement=requirement, signer=signer, acting_role_id=role_id, signature=signature,
        method=SignoffMethod.AUTOMATIC, purpose=ConsentPurpose.CLEARANCE_TREASURER, consent=consent,
        appointment=appointment, triggered_by=triggered_by, evidence=record, record_signatory=True)
    requirement.status = RequirementStatus.SIGNED
    return "signed_now"


def ensure_final_request(clearance, requirements, requests, settled, participation):
    """CL-07: the Department Chairperson request, created automatically once (caller holds the locks)."""
    final = next((r for r in requirements if r.kind == progress.FINAL_KIND and progress.counted(r)), None)
    if final is None:
        return "absent"
    if final.status == RequirementStatus.SIGNED:
        return "signed"
    history = sorted((q for q in requests if q.requirement_id == final.pk), key=lambda q: q.attempt)
    if any(q.current_slot == 1 for q in history):
        return "exists"
    if history and history[-1].status == RequestStatus.REJECTED:
        return "rejected"  # the Student resubmits explicitly after a rejection
    if not settled:
        return "settlement_required"
    if not progress.others_complete(requirements):
        return "awaiting_signatures"
    problem = progress.assignment_problem(final, clearance, participation)
    if problem:
        return problem
    # attempt 1, or the next attempt after an approval a payment reversal invalidated (INT-02)
    row = ClearanceRequest.objects.using(DB).create(
        clearance=clearance, requirement=final, attempt=history[-1].attempt + 1 if history else 1,
        origin=RequestOrigin.AUTOMATIC, signatory_id=final.signatory_id)
    requests.append(row)
    return "created"


def reconcile(clearance_id, *, triggered_by=None):
    """Apply due automatic signatures and the final request for one clearance (idempotent)."""
    automatic, final = access.automatic_enabled(), access.reviews_enabled()
    if not (automatic or final):
        return None
    peek = (SemesterClearance.objects.using(DB).filter(pk=clearance_id)
            .values("student_id", "semester_id", "participation_id").first())
    if peek is None:
        return None
    obligation_id = _obligation_id(peek["participation_id"])
    expected = _resolved_treasurer(_evidence(obligation_id))
    treasurer_id = expected["account_id"] if expected else None
    trigger = triggered_by if isinstance(triggered_by, Account) and type(triggered_by.pk) is int else None
    from apps.finance.models import FeeObligation
    try:
        with transaction.atomic(using=DB, durable=True):
            access.lock_services()
            accounts = access.lock_accounts([peek["student_id"], treasurer_id])
            semester = Semester.objects.using(DB).select_for_update().get(pk=peek["semester_id"])
            if obligation_id:
                FeeObligation.objects.using(DB).select_for_update().filter(pk=obligation_id).first()
            clearance = SemesterClearance.objects.using(DB).select_for_update().get(pk=clearance_id)
            requirements, requests = progress.load(clearance, lock=True)
            if semester.status in CLOSED or clearance.status != ClearanceStatus.UNCLEARED:
                return {"outcome": "not_applicable"}
            participation = (SemesterParticipation.objects.using(DB).select_related("section")
                             .get(pk=clearance.participation_id))
            evidence = _evidence(obligation_id)
            outcome = {}
            if automatic:
                by_kind = {r.kind: r for r in requirements if progress.counted(r)}
                outcome["student"] = _student(clearance, by_kind.get(RequirementKind.STUDENT_SIGNATURE), participation,
                                              accounts, trigger)
                current = _resolved_treasurer(evidence)
                if (current["account_id"] if current else None) != treasurer_id:
                    outcome["treasurer"] = "state_changed"  # the rule changed after the peek; the next run decides
                else:
                    outcome["treasurer"] = _treasurer(clearance, by_kind.get(RequirementKind.TREASURER_FEE), evidence,
                                                      accounts, trigger)
            if final:
                settled = bool(evidence and evidence["settled"] and evidence["consistent"])
                outcome["final_request"] = ensure_final_request(clearance, requirements, requests, settled,
                                                                participation)
            return outcome
    except (IntegrityError, SigningRefused):
        return {"outcome": "retry"}  # a concurrent run or decision won; nothing was written by this one


def safely(clearance_id, triggered_by=None):
    """Post-commit hook wrapper: never raises into the operation that already committed."""
    try:
        return reconcile(clearance_id, triggered_by=triggered_by)
    except (DatabaseError, access.ClearanceUnavailable) as exc:
        LOG.warning("Clearance reconciliation deferred (%s) for clearance %s", type(exc).__name__, clearance_id)
    except Exception:  # noqa: BLE001 - the committed enrollment or payment must stand; logged for the operators
        LOG.exception("Clearance reconciliation failed for clearance %s", clearance_id)
    return None


def _enabled():
    return access.automatic_enabled() or access.reviews_enabled()


def after_finalization(participation, actor=None):
    if not _enabled():
        return None
    try:
        clearance_id = (SemesterClearance.objects.using(DB).filter(participation_id=getattr(participation, "pk", None))
                        .values_list("pk", flat=True).first())
    except DatabaseError:
        return None
    return safely(clearance_id, actor) if clearance_id else None


def after_payment(obligation_id, actor=None):
    if not _enabled():
        return None
    from apps.finance.models import FeeObligation
    try:
        participation_id = (FeeObligation.objects.using(DB).filter(pk=obligation_id)
                            .values_list("participation_id", flat=True).first())
        clearance_id = (SemesterClearance.objects.using(DB).filter(participation_id=participation_id)
                        .values_list("pk", flat=True).first()) if participation_id else None
    except DatabaseError:
        return None
    return safely(clearance_id, actor) if clearance_id else None


def _open(rows):
    return rows.filter(clearance__status=ClearanceStatus.UNCLEARED).exclude(clearance__semester__status__in=CLOSED)


def _treasurer_candidates(account_id=None, semester_id=None):
    from apps.finance.models import ObligationStatus
    rows = _open(ClearanceRequirement.objects.using(DB).filter(
        kind=RequirementKind.TREASURER_FEE, status=RequirementStatus.PENDING,
        clearance__participation__fee_obligation__status=ObligationStatus.PAID))
    if semester_id is not None:
        rows = rows.filter(clearance__semester_id=semester_id)
    ids = []
    for clearance_id, obligation_id in rows.values_list("clearance_id", "clearance__participation__fee_obligation")\
            .order_by("clearance_id")[:MAX_RECOVERY * 4]:
        rule = _resolved_treasurer(_evidence(obligation_id))
        if rule and (account_id is None or rule["account_id"] == account_id):
            ids.append(clearance_id)
        if len(ids) >= MAX_RECOVERY:
            break
    return ids


def _student_candidates(account_id):
    return list(_open(ClearanceRequirement.objects.using(DB).filter(
        kind=RequirementKind.STUDENT_SIGNATURE, status=RequirementStatus.PENDING, clearance__student_id=account_id))
        .order_by("clearance_id").values_list("clearance_id", flat=True)[:MAX_RECOVERY])


def _run(ids, actor):
    outcomes = [safely(pk, actor) for pk in ids]
    signed = sum(1 for o in outcomes if o and "signed_now" in (o.get("student"), o.get("treasurer")))
    return {"attempted": len(ids), "signed": signed, "complete": len(ids) < MAX_RECOVERY}


def after_consent(account, purpose):
    """Recovery for already-finalized enrollments and already-settled fees once the owner consents."""
    if not access.automatic_enabled():
        return {"attempted": 0, "signed": 0, "complete": True}
    try:
        if purpose == ConsentPurpose.CLEARANCE_STUDENT:
            return _run(_student_candidates(account.pk), account)
        return _run(_treasurer_candidates(account.pk), account)
    except DatabaseError:
        LOG.warning("Automatic signing recovery deferred after a consent or signature change")
        return {"attempted": 0, "signed": 0, "complete": False}


def after_signature_save(account):
    """A newly saved signature lets pending automatic signatures complete for purposes the owner consented to."""
    if not access.automatic_enabled() or not isinstance(account, Account):
        return None
    result = None
    try:
        purposes = [p for p in ConsentPurpose.values if active_consent(account.pk, p) is not None]
    except DatabaseError:
        return None
    for purpose in purposes:
        result = after_consent(account, purpose)
    return result


def after_appointment(semester_id, position, actor=None):
    """A Default Organization Treasurer or Department Chairperson appointment can make pending work due."""
    if position == DepartmentalPosition.DEFAULT_TREASURER and access.automatic_enabled():
        return _run(_treasurer_candidates(semester_id=semester_id), actor)
    if position == DepartmentalPosition.DEPARTMENT_CHAIRPERSON and access.reviews_enabled():
        ids = list(_open(ClearanceRequirement.objects.using(DB).filter(
            kind=RequirementKind.DEPARTMENT_CHAIRPERSON, status=RequirementStatus.PENDING,
            clearance__semester_id=semester_id)
            .exclude(requests__current_slot=1).distinct())  # none yet, or only rejected/invalidated attempts
            .order_by("clearance_id").values_list("clearance_id", flat=True)[:MAX_RECOVERY])
        return _run(ids, actor)
    return None
