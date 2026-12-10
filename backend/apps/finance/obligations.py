"""WF-07.02 minimum: the full semester organizational-fee obligation created at onboarding finalization.

``create_fee_obligation`` is called ONLY from the atomic finalization in apps.academic.onboarding (or
the evidenced WF11-D14 correction), after the caller has locked the shared services, the semester and
the semester's fee schedule. It re-reads the CURRENT approved revision from the locked schedule,
re-validates it (apps.finance.fees._validated_current) and snapshots its amount. The amount is never
taken from the client and a later revision never changes an existing obligation.

No payment or receipt is created here: payment is the separate Treasurer cash workflow (FIN-03, not yet
implemented). A positive obligation starts ``Unpaid``. An approved ₱0.00 fee is financially
settled without any payment transaction (approved rule 22): it is stored ``Paid`` with ``settled_at`` and
no ledger entry. A missing approved fee is never treated as zero. Count helpers are the WF-11.01
dependency adapters.
"""

from decimal import Decimal

from django.db import DEFAULT_DB_ALIAS, transaction
from django.utils import timezone

from .fees import _finance_service_active, _validated_current, configuration_enabled
from .models import FeeObligation, ObligationStatus, SemesterFeeSchedule

DB = DEFAULT_DB_ALIAS


class ObligationRefused(Exception):
    REASONS = frozenset({"fee_unavailable", "obligation_exists", "transaction_required", "fee_changed"})

    def __init__(self, reason):
        self.reason = reason if reason in self.REASONS else "fee_unavailable"
        super().__init__("The organizational fee obligation could not be created.")


def locked_approved_revision(semester):
    """Lock the semester's schedule and return its validated current approved revision (or None).

    None as well when the fee source itself is unavailable (configuration switch off or finance
    service inactive): an obligation is never assessed from a source the Workspace has switched off.
    """
    if not configuration_enabled() or not _finance_service_active():
        return None
    schedule = (SemesterFeeSchedule.objects.using(DB).select_for_update()
                .select_related("current_approved_revision").filter(semester_id=semester.pk).first())
    if schedule is None:
        return None
    return _validated_current(schedule)


def create_fee_obligation(participation, revision):
    """Snapshot ``revision`` (already validated under the schedule lock) for this participation."""
    if not transaction.get_connection(DB).in_atomic_block:
        raise ObligationRefused("transaction_required")
    if revision is None:
        raise ObligationRefused("fee_unavailable")
    if revision.schedule.semester_id != participation.semester_id:
        raise ObligationRefused("fee_changed")
    if FeeObligation.objects.using(DB).filter(student_id=participation.student_id,
                                               semester_id=participation.semester_id).exists():
        raise ObligationRefused("obligation_exists")
    zero = revision.amount == Decimal("0.00")
    return FeeObligation.objects.using(DB).create(
        participation=participation, student_id=participation.student_id, semester_id=participation.semester_id,
        fee_revision=revision, currency=revision.currency, amount=revision.amount,
        status=ObligationStatus.PAID if zero else ObligationStatus.UNPAID,
        settled_at=timezone.now().replace(microsecond=0) if zero else None)


def obligation_summary(obligation):
    if obligation is None:
        return None
    return {"obligation_id": obligation.pk, "amount": f"{obligation.amount:.2f}", "currency": obligation.currency,
            "status": obligation.status}


# ---- WF-11.01 dependency adapters (read-only counts for one semester) -------------------------

def unpaid_obligation_count(semester):
    """Obligations with an outstanding balance (Unpaid or Partial); settled ones, including ₱0.00, excluded."""
    return (FeeObligation.objects.using(DB).filter(semester_id=semester.pk)
            .exclude(status=ObligationStatus.PAID).count())


def obligation_count(semester):
    return FeeObligation.objects.using(DB).filter(semester_id=semester.pk).count()
