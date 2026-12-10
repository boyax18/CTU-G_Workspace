"""WF-07 FIN-03 settlement evidence for the future CL-04 Treasurer requirement (read-only; no URL, no signing).

``settlement_evidence`` reports, from the authoritative ledger, whether a fee obligation is settled and which
Treasurer the approved rule names for the clearance Treasurer requirement:

* exactly one valid payment that settled the full fee: the actual processing Treasurer of that payment;
* several valid payments (even by the same Treasurer): the semester's configured Default Organization Treasurer;
* an approved ₱0.00 fee: the configured Default Organization Treasurer, with no payment (none is fabricated).

It never signs a clearance requirement, never marks a Student Cleared and never changes a record. CL-04 owns the
signing workflow, its own authorization and the signature authorization check; a missing Treasurer signature
does not change the financial settlement reported here.

FIN-06: a reversed payment is never valid. ``valid_payments`` lists only payments without a reversal and
``reversed_payments`` lists the reversed ones with their reversal reference, so the settlement is recalculated as soon
as a reversal commits. After a correction, the single-payment rule applies to the remaining valid payments: one valid
payment that settled the full fee names its processing Treasurer; several valid payments name the Default
Organization Treasurer. Withdrawing an existing clearance approval after a reversal is INT-02
(apps.clearance.reconciliation, inside the reversal's transaction), never done here.
"""

from decimal import Decimal

from django.db import DEFAULT_DB_ALIAS

from apps.clearance.models import DepartmentalAppointment, DepartmentalPosition

from .models import FeeObligation, FeePayment, ObligationStatus

DB = DEFAULT_DB_ALIAS
ZERO = Decimal("0.00")
PROCESSING_TREASURER = "processing_treasurer"
DEFAULT_TREASURER = "default_treasurer"


def _default_treasurer(semester_id):
    row = (DepartmentalAppointment.objects.using(DB)
           .filter(semester_id=semester_id, position=DepartmentalPosition.DEFAULT_TREASURER, active_slot=1)
           .values("appointment_id", "account_id").first())
    return row


def settlement_evidence(obligation_id):
    obligation = FeeObligation.objects.using(DB).filter(pk=obligation_id).first()
    if obligation is None:
        return None
    rows = FeePayment.objects.using(DB).filter(obligation=obligation).order_by("sequence")
    fields = ("payment_id", "reference", "amount", "balance_before", "balance_after", "processed_by_id", "recorded_at",
              "receipt__receipt_id", "receipt__receipt_number")
    payments = list(rows.filter(reversal__isnull=True).values(*fields))
    reversed_payments = list(rows.filter(reversal__isnull=False)
                             .values(*fields, "reversal__reversal_id", "reversal__reference", "reversal__reversed_at"))
    ledger_total = sum((row["amount"] for row in payments), ZERO)
    settled = obligation.status == ObligationStatus.PAID
    evidence = {
        "obligation_id": obligation.pk, "student_account_id": obligation.student_id, "semester_id": obligation.semester_id,
        "fee": obligation.amount, "paid": obligation.paid_amount, "ledger_total": ledger_total,
        "consistent": ledger_total == obligation.paid_amount, "settled": settled, "zero_fee": obligation.amount == ZERO,
        "settled_at": obligation.settled_at, "valid_payments": payments, "reversed_payments": reversed_payments,
        "treasurer": None,
    }
    if not settled or not evidence["consistent"]:
        return evidence
    single = (len(payments) == 1 and payments[0]["balance_before"] == obligation.amount
              and payments[0]["balance_after"] == ZERO)
    if single:
        evidence["treasurer"] = {"rule": PROCESSING_TREASURER, "account_id": payments[0]["processed_by_id"],
                                 "payment_id": payments[0]["payment_id"]}
    else:
        default = _default_treasurer(obligation.semester_id)
        evidence["treasurer"] = {"rule": DEFAULT_TREASURER, "account_id": default["account_id"] if default else None,
                                 "appointment_id": default["appointment_id"] if default else None}
    return evidence
