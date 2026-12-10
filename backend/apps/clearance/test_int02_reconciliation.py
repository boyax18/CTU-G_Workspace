"""INT-02 payment reversal and clearance reconciliation, and INT-03 next-semester eligibility, on disposable MySQL.

Synthetic accounts only. Everything happens through the real services: FIN-03 payments, FIN-06 reversals, CL-04
automatic signatures, CL-05 requests, CL-06/07 decisions, CL-08 monitoring, the WF-06.05 document and the WF-11
onboarding and eligibility evaluator. No test writes a clearance state directly.

Run: python manage.py test apps.clearance.test_int02_reconciliation --settings=config.test_settings --noinput
"""

import uuid
from decimal import Decimal

from django.db import connections
from django.test import TransactionTestCase, override_settings

from apps.academic import eligibility, onboarding
from apps.academic.models import ParticipationSubject, Semester, SemesterParticipation
from apps.academic.test_student_onboarding import open_semester, regular_steps, submission
from apps.finance import corrections
from apps.finance.models import FeeObligation, FeePayment, FeePaymentReversal, FeeReceipt, FinanceAuditLog
from apps.finance.test_cash_payments import add_signature
from apps.signatures.models import SigningConsent

from . import automatic, monitoring, reconciliation
from . import student as own
from .access import ClearanceConflict
from .models import (
    ClearanceCompletion, ClearanceDocumentSnapshot, ClearanceReconciliation, ClearanceRequest, RequirementKind as K,
    RequirementSignoff, SemesterClearance,
)
from . import test_phase3_clearance as phase3
from .test_phase3_clearance import (
    CORRECTIONS, P3, STUDENT_PURPOSE, TREASURER_PURPOSE, Phase3TestCase, Phase3World, states,
)

SETTINGS = {**P3, **CORRECTIONS}
LINES = ((K.SUBJECT_INSTRUCTOR, "IT 101"), (K.SUBJECT_INSTRUCTOR, "MATH 101"), (K.COMPUTER_LAB, None),
         (K.ORGANIZATION_ADVISER, None), (K.CLASS_ADVISER, None))


def signed_once(account):
    if not account.signatures.filter(is_active=True).exists():
        add_signature(account)


def consented(p, account, purpose, role):
    signed_once(account)
    if not SigningConsent.objects.filter(account=account, purpose=purpose, active_slot=1).exists():
        p.consent(account, purpose, role)


def approve_all(p, clearance, *, final=True):
    """Every manual line through the real decisions, then (``final``) the Chairperson's explicit approval."""
    w = p.w
    signers = {K.SUBJECT_INSTRUCTOR: w.instructor, K.COMPUTER_LAB: p.lab, K.ORGANIZATION_ADVISER: p.lab,
               K.CLASS_ADVISER: w.instructor2}
    for account in (*signers.values(), p.chair):
        signed_once(account)
    for kind, subject in LINES:
        rows = ClearanceRequest.objects.filter(clearance=clearance, requirement__kind=kind, current_slot=1,
                                               status="Pending")
        if subject:
            rows = rows.filter(requirement__subject__code=subject)
        row = rows.first()
        if row is not None:
            p.decide(signers[kind], "Instructor", row.pk)
    if final:
        result = p.decide(p.chair, "Instructor", p.pending(clearance, K.DEPARTMENT_CHAIRPERSON).pk)
        assert result["cleared"], result
    clearance.refresh_from_db()
    return clearance


def complete(p, account, receipt, treasurer=None):
    """A clearance completed through the real workflow: one valid full payment by ``treasurer``."""
    f = p.f
    treasurer = treasurer or f.treasurer
    consented(p, account, STUDENT_PURPOSE, "Student")
    consented(p, treasurer, TREASURER_PURPOSE, "Treasurer")
    clearance = p.enroll(account)
    payment = p.pay(account, "300.00", receipt, treasurer=treasurer)
    p.request(account, clearance)
    return approve_all(p, clearance), payment["payment"]["payment_id"]


def reverse(p, payment_id, key=None, reason="Recorded against the wrong student."):
    f = p.f
    with p.scope(f.treasurer, "Treasurer"):
        return corrections.reverse_payment(actor=f.treasurer, payment_id=payment_id, reason=reason,
                                           idempotency_key=key or str(uuid.uuid4()))


def row_values(model, **filters):
    return list(model.objects.filter(**filters).order_by("pk").values())


@override_settings(**SETTINGS)
class ReversalReconciliationTests(Phase3TestCase):
    def setUp(self):
        super().setUp()

    def test_reversal_before_any_treasurer_approval_changes_no_clearance_record(self):
        p, w = self.p, self.p.w
        clearance = p.enroll(w.student)
        payment = p.pay(w.student, "300.00", "I2-BEFORE")  # no Treasurer consent: nothing is signed
        treasurer = p.requirement(clearance, K.TREASURER_FEE)
        self.assertEqual(treasurer.status, "Pending")
        before = (row_values(SemesterClearance, pk=clearance.pk), row_values(RequirementSignoff))
        reverse(p, payment["payment"]["payment_id"])
        self.assertFalse(ClearanceReconciliation.objects.exists())
        self.assertEqual((row_values(SemesterClearance, pk=clearance.pk), row_values(RequirementSignoff)), before)
        self.assertEqual(p.obligation(w.student).status, "Unpaid")
        self.assertEqual(states(p.mine(w.student))[(K.TREASURER_FEE, None)], ("Locked", "settlement_required"))

    def test_reversal_withdraws_the_treasurer_approval_and_keeps_every_other_approval(self):
        p, f, w = self.p, self.p.f, self.p.w
        consented(p, w.student, STUDENT_PURPOSE, "Student")
        consented(p, f.treasurer, TREASURER_PURPOSE, "Treasurer")
        clearance = p.enroll(w.student)
        paid = p.pay(w.student, "300.00", "I2-UNCL")
        payment_id = paid["payment"]["payment_id"]
        p.request(w.student, clearance)
        signed_once(w.instructor)
        p.decide(w.instructor, "Instructor", p.pending(clearance, K.SUBJECT_INSTRUCTOR, "IT 101").pk)
        treasurer_signoff = RequirementSignoff.objects.get(requirement__clearance=clearance,
                                                           requirement__kind=K.TREASURER_FEE)
        self.assertEqual((treasurer_signoff.signer_id, treasurer_signoff.evidence["rule"]),
                         (f.treasurer.pk, "processing_treasurer"))
        kept = row_values(RequirementSignoff, requirement__clearance=clearance)
        payment_row = row_values(FeePayment, pk=payment_id)
        receipt_row = row_values(FeeReceipt, payment_id=payment_id)
        key = str(uuid.uuid4())

        reverse(p, payment_id, key)

        row = ClearanceReconciliation.objects.get()
        reversal = FeePaymentReversal.objects.get(payment_id=payment_id)
        self.assertEqual((row.clearance_id, row.payment_reversal_id, row.previous_status, row.treasurer_signoff_id,
                          row.final_signoff_id, row.final_request_id, row.completion_id, row.subsequent_participations),
                         (clearance.pk, reversal.pk, "Uncleared", treasurer_signoff.pk, None, None, None, []))
        # The approval row is kept exactly; only its current slot is released.
        after = {r["signoff_id"]: r for r in row_values(RequirementSignoff, requirement__clearance=clearance)}
        for original in kept:
            expected = {**original, "current_slot": None} if original["signoff_id"] == treasurer_signoff.pk else original
            self.assertEqual(after[original["signoff_id"]], expected)
        requirement = p.requirement(clearance, K.TREASURER_FEE)
        self.assertEqual((requirement.status, requirement.signed_at, requirement.signatory_id), ("Pending", None, None))
        self.assertEqual(p.requirement(clearance, K.STUDENT_SIGNATURE).status, "Signed")
        self.assertEqual((row_values(FeePayment, pk=payment_id), row_values(FeeReceipt, payment_id=payment_id)),
                         (payment_row, receipt_row))  # the original payment and receipt are untouched
        audit = FinanceAuditLog.objects.get(action="finance.payment.reverse")
        self.assertEqual(audit.new_value["clearance_reconciliation_id"], row.pk)
        # New dependent signing and requests are blocked while the fee is unsettled.
        self.conflict("settlement_required", p.decide, w.instructor, "Instructor",
                      p.pending(clearance, K.SUBJECT_INSTRUCTOR, "MATH 101").pk)
        self.conflict("settlement_required", p.request, w.student, clearance)
        self.assertEqual(automatic.reconcile(clearance.pk)["treasurer"], "settlement_required")
        data = p.mine(w.student)["clearance"]
        self.assertEqual(states({"clearance": data})[(K.TREASURER_FEE, None)], ("Locked", "settlement_required"))
        self.assertEqual(data["correction"]["required"], False)  # it was never completed
        # A repeated confirmation is the same reversal: no second reconciliation; a repeated call finds nothing.
        self.assertTrue(reverse(p, payment_id, key)["replayed"])
        self.assertEqual(ClearanceReconciliation.objects.count(), 1)
        self.assertIsNone(reconciliation.after_payment_reversal(reversal))

    def test_reversal_after_completion_invalidates_it_and_recovery_needs_a_new_final_approval(self):
        p, f, w = self.p, self.p.f, self.p.w
        clearance, payment_id = complete(p, w.student, "I2-DONE")
        first_final = clearance.final_signoff_id
        completion = ClearanceCompletion.objects.get(clearance=clearance)
        self.assertEqual((completion.sequence, completion.valid_slot, completion.final_signoff_id, completion.source),
                         (1, 1, first_final, "completion"))
        snapshot = row_values(ClearanceDocumentSnapshot, clearance_id=clearance.pk)
        with p.scope(w.student, "Student"):
            issued = own.document(actor=w.student, clearance_id=clearance.pk)
        final_request = ClearanceRequest.objects.get(requirement__kind=K.DEPARTMENT_CHAIRPERSON)
        self.assertEqual(eligibility.evaluate(w.student, Semester.objects.get(pk=f.second_id))["basis"],
                         "previous_cleared")

        reverse(p, payment_id, reason="Duplicate entry.")

        clearance.refresh_from_db()
        self.assertEqual((clearance.status, clearance.cleared_at, clearance.final_signoff_id), ("Uncleared", None, None))
        row = ClearanceReconciliation.objects.get()
        self.assertEqual((row.previous_status, row.final_signoff_id, row.final_request_id, row.completion_id),
                         ("Cleared", first_final, final_request.pk, completion.pk))
        retired = RequirementSignoff.objects.get(pk=first_final)
        final_request.refresh_from_db()
        completion.refresh_from_db()
        self.assertEqual((retired.current_slot, retired.signer_id), (None, p.chair.pk))
        self.assertEqual((final_request.status, final_request.current_slot, final_request.invalidated_at is not None,
                          final_request.decided_by_id), ("Approved", None, True, p.chair.pk))
        self.assertEqual((completion.valid_slot, completion.invalidated_at is not None), (None, True))
        self.assertEqual(row_values(ClearanceDocumentSnapshot, clearance_id=clearance.pk), snapshot)
        self.assertEqual(p.requirement(clearance, K.DEPARTMENT_CHAIRPERSON).status, "Pending")
        for kind in (K.SUBJECT_INSTRUCTOR, K.COMPUTER_LAB, K.ORGANIZATION_ADVISER, K.CLASS_ADVISER,
                     K.STUDENT_SIGNATURE):
            self.assertTrue(all(r.status == "Signed" for r in clearance.requirements.filter(kind=kind)), kind)
        # Every consumer reads the current state: not cleared, flagged for correction, no valid document.
        data = p.mine(w.student)["clearance"]
        reversal = FeePaymentReversal.objects.get(payment_id=payment_id)
        self.assertEqual((data["status"], data["correction"]["required"], data["correction"]["reversal_reference"]),
                         ("Uncleared", True, reversal.reference))
        self.assertEqual([(c["sequence"], c["valid"]) for c in data["completions"]], [(1, False)])
        self.assertFalse(data["document"]["downloadable"])
        self.assertEqual(states({"clearance": data})[(K.DEPARTMENT_CHAIRPERSON, None)], ("Locked", "settlement_required"))
        final_row = next(r for r in data["requirements"] if r["kind"] == K.DEPARTMENT_CHAIRPERSON)
        self.assertIsNotNone(final_row["requests"][0]["invalidated_at"])
        result = eligibility.evaluate(w.student, Semester.objects.get(pk=f.second_id))
        self.assertEqual((result["status"], result["basis"]), ("clearance_required", "previous_correction_required"))
        with p.scope(w.student, "Student"):
            current = own.document(actor=w.student, clearance_id=clearance.pk)
            historical = own.document(actor=w.student, clearance_id=clearance.pk, completion=1)
            image, digest = own.document_signature(actor=w.student, clearance_id=clearance.pk, signoff_id=first_final)
        self.assertEqual((current["downloadable"], current["validity"]["valid"]), (False, False))
        self.assertEqual((current["left"][0]["signoff_id"], current["right"][2]["signoff_id"]), (None, None))
        # The earlier completion stays retrievable as historical evidence, never as current evidence.
        self.assertEqual((historical["downloadable"], historical["validity"]["valid"], historical["validity"]["completion"]),
                         (False, False, 1))
        self.assertIsNotNone(historical["validity"]["invalidated_at"])
        lines = ("subjects", "left", "right")
        self.assertEqual({k: historical[k] for k in (*lines, "student")}, {k: issued[k] for k in (*lines, "student")})
        self.assertEqual(digest, retired.signature_sha256)
        self.assertTrue(image)
        with p.scope(w.admin, "Admin"):
            listed = monitoring.clearances(actor=w.admin, semester_id=f.semester_id, status="correction")
            detail = monitoring.clearance_detail(actor=w.admin, clearance_id=clearance.pk)
        self.assertEqual([(r["clearance_id"], r["correction_required"]) for r in listed["results"]],
                         [(clearance.pk, True)])
        self.assertEqual(listed["summary"]["correction_required"], 1)
        self.assertEqual([(r["reversal_reference"], r["completion_invalidated"]) for r in detail["reconciliations"]],
                         [(reversal.reference, True)])
        self.assertNotIn("reason", detail["reconciliations"][0])

        # Recovery: one valid full corrected payment by another Treasurer names THAT Treasurer; without its signature
        # and consent nothing is signed and nobody is substituted (f.treasurer could sign), but the payment stands.
        p.pay(w.student, "300.00", "I2-DONE-2", treasurer=f.treasurer2)
        self.assertEqual(p.obligation(w.student).status, "Paid")
        self.assertEqual(p.requirement(clearance, K.TREASURER_FEE).status, "Pending")
        self.assertEqual(automatic.reconcile(clearance.pk)["treasurer"], "signature_required")
        add_signature(f.treasurer2)
        self.assertEqual(automatic.reconcile(clearance.pk)["treasurer"], "consent_required")
        consented(p, f.treasurer2, TREASURER_PURPOSE, "Treasurer")
        signoff = RequirementSignoff.objects.get(requirement__clearance=clearance, requirement__kind=K.TREASURER_FEE,
                                                 current_slot=1)
        self.assertEqual((signoff.signer_id, signoff.evidence["rule"], signoff.evidence["reversed_payment_ids"]),
                         (f.treasurer2.pk, "processing_treasurer", [payment_id]))
        attempt = p.pending(clearance, K.DEPARTMENT_CHAIRPERSON)
        self.assertEqual((attempt.attempt, attempt.origin), (2, "automatic"))
        clearance.refresh_from_db()
        self.assertEqual(clearance.status, "Uncleared")  # never restored silently
        self.assertTrue(p.decide(p.chair, "Instructor", attempt.pk)["cleared"])
        clearance.refresh_from_db()
        completions = list(ClearanceCompletion.objects.filter(clearance=clearance).order_by("sequence"))
        self.assertEqual([(c.sequence, c.valid_slot) for c in completions], [(1, None), (2, 1)])
        self.assertEqual(completions[1].final_signoff_id, clearance.final_signoff_id)
        self.assertNotEqual(clearance.final_signoff_id, first_final)
        data = p.mine(w.student)["clearance"]
        self.assertEqual((data["status"], data["correction"]["required"], data["document"]["downloadable"]),
                         ("Cleared", False, True))
        with p.scope(w.student, "Student"):
            renewed = own.document(actor=w.student, clearance_id=clearance.pk)
            again = own.document(actor=w.student, clearance_id=clearance.pk, completion=1)
        self.assertEqual((renewed["validity"]["valid"], renewed["right"][2]["signoff_id"], renewed["left"][0]["name"]),
                         (True, clearance.final_signoff_id, "Tomas Treasurer"))
        self.assertEqual({k: again[k] for k in lines}, {k: issued[k] for k in lines})
        self.assertEqual(eligibility.evaluate(w.student, Semester.objects.get(pk=f.second_id))["basis"],
                         "previous_cleared")
        self.assertEqual(RequirementSignoff.objects.filter(requirement__clearance=clearance).count(), 10)

    def test_multiple_valid_payments_after_a_reversal_are_signed_by_the_default_treasurer(self):
        p, f, w = self.p, self.p.f, self.p.w
        consented(p, f.treasurer2, TREASURER_PURPOSE, "Treasurer")  # the semester's Default Organization Treasurer
        clearance, payment_id = complete(p, w.student, "I2-MULTI")
        reverse(p, payment_id)
        p.pay(w.student, "100.00", "I2-MULTI-2")
        self.assertEqual(p.requirement(clearance, K.TREASURER_FEE).status, "Pending")
        p.pay(w.student, "200.00", "I2-MULTI-3")  # several valid payments, even by the same Treasurer
        signoff = RequirementSignoff.objects.get(requirement__clearance=clearance, requirement__kind=K.TREASURER_FEE,
                                                 current_slot=1)
        self.assertEqual((signoff.signer_id, signoff.evidence["rule"], len(signoff.evidence["valid_payment_ids"])),
                         (f.treasurer2.pk, "default_treasurer", 2))
        self.assertEqual(p.pending(clearance, K.DEPARTMENT_CHAIRPERSON).attempt, 2)

    def test_reversal_while_the_final_request_is_pending_blocks_final_approval(self):
        p, w = self.p, self.p.w
        consented(p, w.student, STUDENT_PURPOSE, "Student")
        consented(p, p.f.treasurer, TREASURER_PURPOSE, "Treasurer")
        clearance = p.enroll(w.student)
        payment = p.pay(w.student, "300.00", "I2-PEND")
        p.request(w.student, clearance)
        approve_all(p, clearance, final=False)
        final = p.pending(clearance, K.DEPARTMENT_CHAIRPERSON)
        reverse(p, payment["payment"]["payment_id"])
        self.conflict("settlement_required", p.decide, p.chair, "Instructor", final.pk)
        queue = p.queue(p.chair, "Instructor", "departmental")
        self.assertEqual([(r["request_id"], r["blocker"], r["can_decide"]) for r in queue["results"]],
                         [(final.pk, "settlement_required", False)])
        row = ClearanceReconciliation.objects.get()
        self.assertEqual((row.previous_status, row.final_request_id), ("Uncleared", None))
        final.refresh_from_db()
        self.assertEqual((final.status, final.current_slot), ("Pending", 1))  # the same attempt, decided later
        p.pay(w.student, "300.00", "I2-PEND-2")
        self.assertTrue(p.decide(p.chair, "Instructor", final.pk)["cleared"])
        self.assertEqual(ClearanceCompletion.objects.get(clearance=clearance).sequence, 1)

    def test_closed_semester_is_reconciled_like_an_open_one(self):
        p, w = self.p, self.p.w
        clearance, payment_id = complete(p, w.student, "I2-CLOSED")
        p.f.close()
        reverse(p, payment_id)
        clearance.refresh_from_db()
        self.assertEqual(clearance.status, "Uncleared")
        self.assertEqual(ClearanceReconciliation.objects.get().previous_status, "Cleared")


@override_settings(**SETTINGS)
class NextSemesterEligibilityTests(Phase3TestCase):
    def open_second(self):
        p = self.p
        with p.f.admin_scope():
            return open_semester(p.w, p.f.cat, 2026, 2, fee="300.00")["semester_id"]

    def onboard(self, account):
        with self.p.scope(account, "Student"):
            regular_steps(account, self.p.f.cat)
            return onboarding.finalize(actor=account, **submission(account))

    def test_reversal_after_a_later_enrollment_keeps_it_and_records_it(self):
        p, w = self.p, self.p.w
        clearance, payment_id = complete(p, w.student, "I3-LATER")
        second = self.open_second()
        self.assertEqual(self.onboard(w.student)["outcome"], "completed")
        later = SemesterParticipation.objects.get(student=w.student, semester_id=second)
        kept = (row_values(SemesterParticipation, pk=later.pk), row_values(ParticipationSubject, participation=later),
                row_values(FeeObligation, participation=later), row_values(SemesterClearance, participation=later))
        self.assertEqual(Semester.objects.get(pk=p.f.semester_id).status, "Closed")
        reverse(p, payment_id)
        row = ClearanceReconciliation.objects.get()
        self.assertEqual([(r["participation_id"], r["semester_id"]) for r in row.subsequent_participations],
                         [(later.pk, second)])
        self.assertEqual((row_values(SemesterParticipation, pk=later.pk), row_values(ParticipationSubject, participation=later),
                          row_values(FeeObligation, participation=later),
                          row_values(SemesterClearance, participation=later)), kept)
        clearance.refresh_from_db()
        self.assertEqual(clearance.status, "Uncleared")
        with p.scope(w.student, "Student"):
            state = onboarding.status(actor=w.student)
        self.assertEqual(state["state"], "completed")  # the finalized enrollment stands

    def test_finalization_revalidates_and_refuses_a_clearance_invalidated_meanwhile(self):
        p, w = self.p, self.p.w
        clearance, payment_id = complete(p, w.student, "I3-REVAL")
        self.open_second()
        with p.scope(w.student, "Student"):
            regular_steps(w.student, p.f.cat)
            body = submission(w.student)
        reverse(p, payment_id)
        with p.scope(w.student, "Student"), self.assertRaises(onboarding.OnboardingConflict) as caught:
            onboarding.finalize(actor=w.student, **body)
        self.assertEqual(caught.exception.reason, "eligibility_blocked")
        self.assertFalse(SemesterParticipation.objects.filter(student=w.student).exclude(
            semester_id=p.f.semester_id).exists())
        with p.scope(w.student, "Student"):
            state = onboarding.status(actor=w.student)
        self.assertEqual((state["state"], state["eligibility"]["basis"]),
                         ("clearance_required", "previous_correction_required"))
        self.assertTrue(state["previous_clearance"]["clearance"]["correction_required"])
        # A settled fee alone is not a completed clearance; the new explicit final approval is.
        p.pay(w.student, "300.00", "I3-REVAL-2")
        consented(p, p.f.treasurer, TREASURER_PURPOSE, "Treasurer")
        with p.scope(w.student, "Student"):
            self.assertEqual(onboarding.status(actor=w.student)["state"], "clearance_required")
        self.assertTrue(p.decide(p.chair, "Instructor", p.pending(clearance, K.DEPARTMENT_CHAIRPERSON).pk)["cleared"])
        with p.scope(w.student, "Student"):
            self.assertEqual(onboarding.finalize(actor=w.student, **submission(w.student))["outcome"], "completed")


@override_settings(**SETTINGS)
class ReconciliationConcurrencyTests(TransactionTestCase):
    setUp = phase3.Phase3ConcurrencyTests.setUp
    tearDown = phase3.Phase3ConcurrencyTests.tearDown
    race = phase3.Phase3ConcurrencyTests.race

    def test_reversal_racing_the_final_approval_never_leaves_a_valid_clearance(self):
        p = Phase3World()
        w, f = p.w, p.f
        consented(p, w.student, STUDENT_PURPOSE, "Student")
        consented(p, f.treasurer, TREASURER_PURPOSE, "Treasurer")
        clearance = p.enroll(w.student)
        payment = p.pay(w.student, "300.00", "I2-RACE")
        p.request(w.student, clearance)
        approve_all(p, clearance, final=False)
        final = p.pending(clearance, K.DEPARTMENT_CHAIRPERSON)

        def approve():
            return p.decide(p.chair, "Instructor", final.pk)

        def reversal():
            return reverse(p, payment["payment"]["payment_id"])

        results = self.race(approve, reversal)
        self.assertEqual(results[1][0], "ok", results)  # the reversal always succeeds
        if results[0][0] == "error":
            self.assertIsInstance(results[0][1], ClearanceConflict)
            self.assertEqual(results[0][1].reason, "settlement_required")
        clearance.refresh_from_db()
        self.assertEqual((clearance.status, clearance.final_signoff_id), ("Uncleared", None))
        self.assertFalse(ClearanceCompletion.objects.filter(clearance=clearance, valid_slot=1).exists())
        self.assertFalse(RequirementSignoff.objects.filter(requirement__clearance=clearance,
                                                           requirement__kind=K.TREASURER_FEE, current_slot=1).exists())
        self.assertEqual(ClearanceReconciliation.objects.count(), 1)

    def test_duplicate_reversals_and_recovery_runs_never_duplicate(self):
        p = Phase3World()
        w, f = p.w, p.f
        clearance, payment_id = complete(p, w.student, "I2-DUP")
        results = self.race(lambda: reverse(p, payment_id), lambda: reverse(p, payment_id))
        self.assertEqual(sorted(r[0] for r in results), ["error", "ok"], results)
        self.assertEqual(next(r[1] for r in results if r[0] == "error").reason, "already_reversed")
        self.assertEqual(ClearanceReconciliation.objects.count(), 1)
        p.pay(w.student, "300.00", "I2-DUP-2")
        results = self.race(lambda: automatic.reconcile(clearance.pk), lambda: automatic.reconcile(clearance.pk))
        self.assertTrue(all(r[0] == "ok" for r in results), results)
        self.assertEqual(RequirementSignoff.objects.filter(requirement__clearance=clearance,
                                                           requirement__kind=K.TREASURER_FEE).count(), 2)
        self.assertEqual(ClearanceRequest.objects.filter(clearance=clearance,
                                                         requirement__kind=K.DEPARTMENT_CHAIRPERSON).count(), 2)
        self.assertEqual(FeeObligation.objects.get(student=w.student).paid_amount, Decimal("300.00"))
        connections.close_all()
