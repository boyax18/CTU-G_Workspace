"""WF-07 FIN-07: My organizational fee, the Student's own obligations, payments and receipts (read only).

Authorization (apps.finance.access): the default-off WORKSPACE_FINANCE_STUDENT_FEES_ENABLED together with the FIN-03
payments switch; the selected, eligible Student context; ``finance.payments.self.read`` for the obligations and payment
history and ``finance.receipts.self.read`` for a receipt and the signature stored with it (canonical v2.7 Student
bindings; no catalogue change). Ownership is decided by the server from the authenticated account: a receipt of
another account is reported exactly like an unknown one (404). Nothing here writes. A Student never records, reverses
or corrects a payment.

The routes are classified ``historical`` (apps.academic.student_gate): every period of the Student's own record stays
readable, including previous School Years and while onboarding for the Active semester is incomplete.

FIN-06 reversals are shown as they are. A reversed payment stays listed, is marked reversed with the reversal reference
and time, and no longer counts toward the paid amount. A corrected payment names the reference of the payment it
replaces. The Treasurer's reason, the reversing account and the amounts before and after are staff bookkeeping and
are not part of the Student's view.
"""

from django.db import DEFAULT_DB_ALIAS

from . import access, operations, payments
from .models import FeeObligation, FeePayment, ObligationStatus

DB = DEFAULT_DB_ALIAS
ZERO = payments.ZERO
MAX_OBLIGATIONS = 40  # one obligation per finalized semester; far more than a Student's record can hold


def owner_payment(payment):
    """One payment as its Student sees it (no internal staff fields)."""
    receipt = payments.one(payment, "receipt")
    reversal = payments.one(payment, "reversal")
    corrected = payment.corrects
    return {
        "payment_id": payment.pk, "reference": payment.reference, "sequence": payment.sequence,
        "amount": operations.money(payment.amount), "balance_after": operations.money(payment.balance_after),
        "status_after": ObligationStatus.PAID if payment.balance_after == ZERO else ObligationStatus.PARTIAL,
        "method": payment.method, "recorded_at": operations.iso(payment.recorded_at),
        "receipt": None if receipt is None else {"receipt_id": receipt.pk, "receipt_number": receipt.receipt_number,
                                                 "signed": receipt.signature_id is not None},
        "validity": "valid" if reversal is None else "reversed",
        "reversal": payments.reversal_ref(reversal, owner_view=True),
        "corrects": None if corrected is None else {"original_reference": corrected.payment.reference},
    }


def _owner_obligation(obligation, rows):
    participation = obligation.participation
    figures = operations.obligation_figures(obligation)
    return {
        **figures, "semester": operations.period_ref(obligation.semester), "course_code": participation.course.code,
        "year_level": participation.year_level, "section": operations.section_label(participation.section),
        "currency": obligation.currency, "assessed_at": operations.iso(obligation.created_at),
        "settled_at": operations.iso(obligation.settled_at),
        "settled_without_payment": figures["zero_fee"] and obligation.status == ObligationStatus.PAID,
        "payments": rows,
    }


def my_fees(*, actor):
    """Every own fee obligation, newest period first, each with its full payment history (oldest first)."""
    auth = access.authorize_own_fees(actor)
    obligations = list(FeeObligation.objects.using(DB)
                       .select_related("semester__school_year", "participation__course", "participation__section__course")
                       .filter(student=auth.account)
                       .order_by("-semester__school_year__start_year", "-semester__term")[:MAX_OBLIGATIONS])
    history = {}
    for payment in (FeePayment.objects.using(DB)
                    .select_related("receipt", "reversal", "corrects__payment")
                    .filter(student=auth.account, obligation_id__in=[row.pk for row in obligations])
                    .order_by("obligation_id", "sequence")):
        history.setdefault(payment.obligation_id, []).append(owner_payment(payment))
    return {"viewer": {"mode": auth.mode},
            "results": [_owner_obligation(row, history.get(row.pk, [])) for row in obligations]}


def my_receipt(*, actor, receipt_id):
    """One own receipt: the stored printed snapshot, verified, with its validity (FIN-06)."""
    auth = access.authorize_own_receipts(actor)
    return payments.receipt_payload(payments._receipt(receipt_id, owner=auth.account), owner_view=True)


def my_receipt_signature(*, actor, receipt_id):
    """The signature version stored with one own receipt (private bytes; never a public file URL)."""
    auth = access.authorize_own_receipts(actor)
    return payments.signature_bytes(payments._receipt(receipt_id, owner=auth.account))
