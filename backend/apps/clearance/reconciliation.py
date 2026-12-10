"""INT-02 payment reversal and clearance reconciliation (no URL; called inside the FIN-06 reversal transaction).

A payment reversal is a bookkeeping correction, never a refund. When it leaves the organizational fee unsettled,
everything whose CURRENT validity rested on that settlement is withdrawn in the reversal's own durable transaction,
so no committed state ever shows a reversed settlement next to a valid clearance:

1. the Treasurer approval loses its current slot and the Treasurer requirement returns to Pending (its resolved
   Treasurer is cleared: the settlement rule names one again only after a new valid settlement);
2. for a completed (Cleared) clearance, also the Department Chairperson approval (slot retired, requirement Pending),
   its Approved request attempt (slot retired, ``invalidated_at``) and the valid completion (``valid_slot`` retired,
   ``invalidated_at``); the clearance returns to Uncleared (``cleared_at`` and ``final_signoff`` cleared), which every
   consumer reads as "not cleared": enrollment eligibility, My clearance, monitoring and the document;
3. one ``ClearanceReconciliation`` names the reversal and each withdrawn record, and lists the Student's enrollments
   already finalized in later periods (INT-03), which stay exactly as finalized.

Nothing is deleted or rewritten: the original receipt and payment, every approval row (signer, role context, exact
signature version and SHA-256, evidence), every request attempt, the completed-document snapshot and the completion
row stay, and the Student's, subject Instructors' and departmental approvals keep their current slots. Pending request
attempts stay Pending; every decision revalidates the settlement under its locks, so none can be approved while the
fee is unsettled.

Recovery is the ordinary workflow, never an automatic restoration: a corrected payment (FIN-03) settles the fee again,
CL-04 signs the Treasurer requirement as the approved rule resolves it from VALID payments only (one valid full payment:
its processing Treasurer; several, or an approved zero fee: the Default Organization Treasurer; nobody substituted;
the resolved Treasurer's role, signature and consent are revalidated), the next Department Chairperson attempt is
created automatically, and only the Chairperson's new explicit approval completes the clearance again (a new
completion; the earlier one stays as invalidated history).

Locks: the caller holds the shared services, the permission rows, the actor's account, the semester, the obligation
and the payment (FIN-06 order). This module continues the shared clearance order: clearance -> requirements ->
requests -> approvals -> completion. Every clearance writer (requests, decisions, automatic runs, finalization) takes
the shared service rows first, so none interleaves with a reversal. Idempotent: a repeated call finds nothing current
to withdraw; UNIQUE(clearance, payment_reversal) is the database guard. Archived periods never reach here (FIN-06
refuses their reversals); Closed periods are reconciled like open ones.
"""

from django.db import DEFAULT_DB_ALIAS
from django.db.models import Q

from apps.accounts.fields import CurrentTimestamp

from . import progress
from .models import (
    ClearanceCompletion, ClearanceReconciliation, ClearanceRequest, ClearanceRequirement, ClearanceStatus,
    RequestStatus, RequirementKind, RequirementSignoff, RequirementStatus, SemesterClearance,
)

DB = DEFAULT_DB_ALIAS
K = RequirementKind


class ReconciliationConflict(Exception):
    """The clearance records disagree with each other: the reversal is refused and nothing is written."""


def _retire_signoff(signoff):
    if RequirementSignoff.objects.using(DB).filter(pk=signoff.pk, current_slot=1).update(current_slot=None) != 1:
        raise ReconciliationConflict("signoff_changed")


def _reopen(requirement, **extra):
    changed = ClearanceRequirement.objects.using(DB).filter(pk=requirement.pk, status=RequirementStatus.SIGNED).update(
        status=RequirementStatus.PENDING, signed_at=None, **extra)
    if changed != 1:
        raise ReconciliationConflict("requirement_changed")


def later_participations(clearance):
    """The Student's participations in periods after this clearance's (school year, then term), oldest first."""
    from apps.academic.models import SemesterParticipation
    semester = clearance.semester
    year, term = semester.school_year.start_year, semester.term
    rows = (SemesterParticipation.objects.using(DB).filter(student_id=clearance.student_id)
            .filter(Q(semester__school_year__start_year__gt=year)
                    | Q(semester__school_year__start_year=year, semester__term__gt=term))
            .order_by("semester__school_year__start_year", "semester__term", "pk")
            .values("participation_id", "semester_id", "source", "created_at"))
    return [{"participation_id": row["participation_id"], "semester_id": row["semester_id"], "source": row["source"],
             "finalized_at": progress.iso(row["created_at"])} for row in rows]


def after_payment_reversal(reversal):
    """Withdraw what depended on the settlement ``reversal`` removed. Returns the reconciliation, or None."""
    from apps.finance.models import FeeObligation, ObligationStatus
    obligation = FeeObligation.objects.using(DB).filter(pk=reversal.obligation_id).values(
        "status", "participation_id").first()  # the caller's locked, already updated row
    if obligation is None or obligation["status"] == ObligationStatus.PAID:
        return None
    clearance = (SemesterClearance.objects.using(DB).select_related("semester__school_year").select_for_update(of=("self",))
                 .filter(participation_id=obligation["participation_id"]).first())
    if clearance is None:
        return None
    requirements, requests = progress.load(clearance, lock=True)
    counted = [r for r in requirements if progress.counted(r)]
    treasurer = next((r for r in counted if r.kind == K.TREASURER_FEE), None)
    final = next((r for r in counted if r.kind == progress.FINAL_KIND), None)
    signoffs = {row.requirement_id: row for row in RequirementSignoff.objects.using(DB).select_for_update().filter(
        requirement_id__in=[r.pk for r in (treasurer, final) if r is not None], current_slot=1).order_by("pk")}
    completion = (ClearanceCompletion.objects.using(DB).select_for_update()
                  .filter(clearance=clearance, valid_slot=1).first())
    cleared = clearance.status == ClearanceStatus.CLEARED
    treasurer_signed = treasurer is not None and treasurer.status == RequirementStatus.SIGNED
    if not cleared and not treasurer_signed:
        return None  # nothing current rested on the settlement
    treasurer_signoff = signoffs.get(treasurer.pk) if treasurer_signed else None
    if treasurer_signed:
        if treasurer_signoff is None:
            raise ReconciliationConflict("treasurer_approval_missing")
        _retire_signoff(treasurer_signoff)
        _reopen(treasurer, signatory=None)
    final_signoff = final_request = None
    if cleared:
        if completion is None:
            raise ReconciliationConflict("completion_missing")
        if final is not None and final.status == RequirementStatus.SIGNED:
            final_signoff = signoffs.get(final.pk)
            if final_signoff is None:
                raise ReconciliationConflict("final_approval_missing")
            _retire_signoff(final_signoff)
            _reopen(final)
            final_request = next((q for q in requests if q.pk == final_signoff.request_id
                                  and q.status == RequestStatus.APPROVED and q.current_slot == 1), None)
            if final_request is not None and ClearanceRequest.objects.using(DB).filter(
                    pk=final_request.pk, status=RequestStatus.APPROVED, current_slot=1).update(
                    current_slot=None, invalidated_at=CurrentTimestamp()) != 1:
                raise ReconciliationConflict("final_request_changed")
        if SemesterClearance.objects.using(DB).filter(pk=clearance.pk, status=ClearanceStatus.CLEARED).update(
                status=ClearanceStatus.UNCLEARED, cleared_at=None, final_signoff=None) != 1:
            raise ReconciliationConflict("clearance_changed")
        if ClearanceCompletion.objects.using(DB).filter(pk=completion.pk, valid_slot=1).update(
                valid_slot=None, invalidated_at=CurrentTimestamp()) != 1:
            raise ReconciliationConflict("completion_changed")
    return ClearanceReconciliation.objects.using(DB).create(
        clearance=clearance, payment_reversal_id=reversal.pk, previous_status=clearance.status,
        treasurer_signoff=treasurer_signoff, final_signoff=final_signoff, final_request=final_request,
        completion=completion if cleared else None, subsequent_participations=later_participations(clearance))


# ---- Read side (My clearance, monitoring, onboarding and eligibility explanations) -------------------------------

def was_invalidated(clearance_id):
    """A completion of this clearance was invalidated by a payment reversal (whatever its status is now)."""
    return ClearanceReconciliation.objects.using(DB).filter(clearance_id=clearance_id,
                                                            previous_status=ClearanceStatus.CLEARED).exists()


def correction_state(clearance):
    """Whether a completed clearance was invalidated and is not complete again: {required, since, reversal}."""
    if clearance is None or clearance.status == ClearanceStatus.CLEARED:
        return {"required": False, "since": None, "reversal_reference": None}
    row = (ClearanceReconciliation.objects.using(DB).select_related("payment_reversal")
           .filter(clearance_id=clearance.pk, previous_status=ClearanceStatus.CLEARED)
           .order_by("-reconciliation_id").first())
    if row is None:
        return {"required": False, "since": None, "reversal_reference": None}
    return {"required": True, "since": progress.iso(row.recorded_at),
            "reversal_reference": row.payment_reversal.reference}


def reconciliation_rows(clearance):
    """Every reconciliation of one clearance, newest first (no reason text, account or receipt)."""
    rows = (ClearanceReconciliation.objects.using(DB).select_related("payment_reversal")
            .filter(clearance_id=clearance.pk).order_by("-reconciliation_id"))
    return [{"recorded_at": progress.iso(row.recorded_at), "previous_status": row.previous_status,
             "reversal_reference": row.payment_reversal.reference,
             "treasurer_approval_withdrawn": row.treasurer_signoff_id is not None,
             "final_approval_withdrawn": row.final_signoff_id is not None,
             "completion_invalidated": row.completion_id is not None,
             "later_enrollments": len(row.subsequent_participations or [])} for row in rows]


def completion_rows(clearance):
    """Every completion of one clearance, newest first."""
    rows = ClearanceCompletion.objects.using(DB).filter(clearance_id=clearance.pk).order_by("-sequence")
    return [{"sequence": row.sequence, "cleared_at": progress.iso(row.cleared_at), "valid": row.valid_slot == 1,
             "invalidated_at": progress.iso(row.invalidated_at), "source": row.source} for row in rows]


def available():
    """Whether clearance.0008 is applied (its tables exist). Read paths that stay live on a database still awaiting
    the WF-06 migrations (onboarding and enrollment eligibility) use this; every INT-02 writer runs only where the
    readiness checks have verified every clearance migration."""
    from django.db import connections
    connection = connections[DB]
    with connection.cursor() as cursor:
        return ClearanceReconciliation._meta.db_table in connection.introspection.table_names(cursor)
