"""WF-06 Phase 3 (CL-03 to CL-08) on disposable MySQL with synthetic accounts only.

The world reuses the FIN-03 payment fixture (apps.finance.test_cash_payments) and adds the REAL canonical definitions
and default bindings of the seven reused clearance codes (catalogue v2.7 unchanged, plus the owner-approved canonical
Student binding of ``clearance.signatures.self.manage``), CL-01 appointments made through the real appointment service,
and signatures and consents through the real services. No test injects an account or role grant: Students act with
their default canonical permissions only.

Run: python manage.py test apps.clearance.test_phase3_clearance --settings=config.test_settings --noinput
"""

import json
import threading
import uuid
from unittest.mock import patch

from django.core.cache import cache
from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings

from apps.academic import student_gate
from apps.academic.models import Section
from apps.academic.test_wf1101_http import post
from apps.access_control.catalogue.canonical import canonical_configuration
from apps.access_control.models import AccountPermission, Permission, RolePermission
from apps.accounts.active_role_context import bind_role_scope
from apps.accounts.models import UserProfile
from apps.finance import corrections
from apps.finance.models import FeeObligation, FeePayment
from apps.finance.test_cash_payments import PAY, TODAY_PATCHES, add_signature, pay, payment_world
from apps.finance.test_financial_operations import TODAY
from apps.signatures import consent as consents
from apps.signatures import services as signature_services
from apps.signatures.models import ConsentPurpose, Signature, SigningConsent
from apps.signatures.services import SignatureDenied, SignatureInvalid

from . import access, appointments, automatic, monitoring, reviews
from . import student as own
from .access import ClearanceConflict, ClearanceDenied, ClearanceInvalid, ClearanceNotFound, ClearanceUnavailable
from .models import (
    ClearanceRequest, ClearanceRequirement, DepartmentalAppointment, DepartmentalPosition as Position, RequirementKind as K,
    RequirementSignoff, SemesterClearance,
)
from .test_departmental_appointments import client_for

TECHNICAL = "Technical Super Admin"
CODES = (access.SELF_READ, access.SELF_SUBMIT, access.ASSIGNED_READ, access.SUBJECT_SIGN, access.ORGANIZATION_SIGN,
         access.SIGNATURE_MANAGE, access.PROGRESS_READ)
P3 = PAY | {"WORKSPACE_SIGNATURES_ENABLED": True, "WORKSPACE_CLEARANCE_STUDENT_ENABLED": True,
            "WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED": True, "WORKSPACE_CLEARANCE_REVIEWS_ENABLED": True,
            "WORKSPACE_CLEARANCE_DECISIONS_ENABLED": True, "WORKSPACE_CLEARANCE_MONITORING_ENABLED": True}
CORRECTIONS = {"WORKSPACE_FINANCE_CORRECTIONS_ENABLED": True}
STUDENT_PURPOSE, TREASURER_PURPOSE = ConsentPurpose.CLEARANCE_STUDENT, ConsentPurpose.CLEARANCE_TREASURER
ROOT = "/api/v1/clearance/"
MANUAL = {K.SUBJECT_INSTRUCTOR, K.COMPUTER_LAB, K.ORGANIZATION_ADVISER, K.CLASS_ADVISER}


def provision_clearance(w):
    """The real canonical v2.7 definitions and default bindings of the reused clearance codes."""
    canonical = canonical_configuration()
    perms = {}
    for code in CODES:
        definition = next(p for p in canonical["permissions"] if p["permission_code"] == code)
        bound = {b["role_name"] for b in canonical["role_permissions"] if b["permission_code"] == code}
        perm = Permission.objects.filter(permission_code=code).first() or Permission.objects.create(
            service=w.clearance, **{key: definition[key] for key in ("permission_code", "permission_name",
                                                                     "module_name", "action_name", "description")})
        for role_name in sorted(bound):
            RolePermission.objects.get_or_create(role=w.roles[role_name], permission=perm)
        perms[code] = perm
    return perms


class Phase3World:
    def __init__(self, fee="300.00"):
        self.f = f = payment_world(fee)
        self.w = w = f.w
        self.perms = provision_clearance(w)
        self.lab = self.person("P3-LAB", "Lara", "Labrador")
        self.chair = self.person("P3-CHAIR", "Carlo", "Chair")
        for account, first, last in ((w.instructor, "Ivan", "Instructor"), (w.instructor2, "Ines", "Adviser"),
                                     (w.admin, "Ada", "Admin")):
            UserProfile.objects.get_or_create(account=account, defaults={"first_name": first, "last_name": last})
        Section.objects.filter(pk=f.cat["sections"]["1-A"]).update(adviser=w.instructor2)
        self.assign(Position.DEFAULT_TREASURER, f.treasurer2)
        self.assign(Position.COMPUTER_LAB, self.lab)
        self.assign(Position.ORGANIZATION_ADVISER, self.lab)  # one account, two independent positions
        self.assign(Position.DEPARTMENT_CHAIRPERSON, self.chair)

    def person(self, school_id, first, last):
        account = self.w.account(school_id, "Instructor")
        UserProfile.objects.create(account=account, first_name=first, last_name=last)
        return account

    def assign(self, position, account):
        current = DepartmentalAppointment.objects.filter(semester_id=self.f.semester_id, position=position,
                                                         active_slot=1).first()
        with bind_role_scope(self.f.technical.pk, self.w.roles[TECHNICAL].pk):
            appointments.assign(actor=self.f.technical, semester_id=self.f.semester_id, position=position.value,
                                account_id=account.pk, expected_appointment_id=current.pk if current else None)

    def scope(self, account, role):
        return bind_role_scope(account.pk, self.w.roles[role].pk)

    def enroll(self, account, section="1-A", course="BSIT"):
        self.f.finish(account, section=section, course=course)
        return SemesterClearance.objects.get(student=account, semester_id=self.f.semester_id)

    def obligation(self, account):
        return FeeObligation.objects.get(student=account, semester_id=self.f.semester_id)

    def pay(self, account, amount, number, treasurer=None):
        return pay(self.f, treasurer or self.f.treasurer, self.obligation(account), amount, number)

    def consent(self, account, purpose, role):
        with self.scope(account, role):
            return consents.grant(actor=account, purpose=purpose, statement_version=consents.STATEMENT_VERSION,
                                  confirmed=True)

    def mine(self, account, **kwargs):
        with self.scope(account, "Student"):
            return own.my_clearance(actor=account, **kwargs)

    def request(self, account, clearance, ids=None):
        with self.scope(account, "Student"):
            return own.request_clearance(actor=account, clearance_id=clearance.pk, requirement_ids=ids)

    def queue(self, account, role, name, **kwargs):
        with self.scope(account, role):
            return reviews.queue(actor=account, queue=name, **kwargs)

    def decide(self, account, role, request_id, decision="approve", remarks=None):
        with self.scope(account, role):
            return reviews.decide(actor=account, request_id=request_id, decision=decision, remarks=remarks,
                                  confirmed=True)

    def pending(self, clearance, kind, subject=None):
        rows = ClearanceRequest.objects.filter(clearance=clearance, requirement__kind=kind, current_slot=1,
                                               status="Pending")
        if subject:
            rows = rows.filter(requirement__subject__code=subject)
        return rows.get()

    def requirement(self, clearance, kind):
        return ClearanceRequirement.objects.get(clearance=clearance, kind=kind)


def states(data):
    return {(row["kind"], (row["subject"] or {}).get("code")): (row["state"], row["reason"])
            for row in data["clearance"]["requirements"]}


@override_settings(**P3)
class Phase3TestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.p = Phase3World()

    def setUp(self):
        cache.clear()
        for target in TODAY_PATCHES + ("apps.finance.corrections.campus_today",):
            today = patch(target, return_value=TODAY)
            today.start()
            self.addCleanup(today.stop)

    def conflict(self, reason, fn, *args, **kwargs):
        with self.assertRaises(ClearanceConflict) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.reason, reason)

    def settle_and_request(self, account=None, section="1-A"):
        p = self.p
        account = account or p.w.student
        clearance = p.enroll(account, section=section)
        p.pay(account, "300.00", f"P3-{account.pk}")
        p.request(account, clearance)
        return clearance


# ---- CL-03 My clearance -----------------------------------------------------------------------------------------

class MyClearanceTests(Phase3TestCase):
    def test_available_after_finalized_enrollment_regardless_of_settlement(self):
        p, w = self.p, self.p.w
        before = p.mine(w.student)
        self.assertEqual((before["clearance"], before["periods"], before["active_finalized"]), (None, [], False))
        clearance = p.enroll(w.student)
        data = p.mine(w.student)
        detail = data["clearance"]
        self.assertTrue(data["active_finalized"])
        self.assertEqual([row["clearance_id"] for row in data["periods"]], [clearance.pk])
        self.assertEqual((detail["status"], detail["settlement"]["state"], detail["settlement"]["valid"]),
                         ("Uncleared", "unpaid", False))
        found = states(data)
        self.assertEqual(found[(K.SUBJECT_INSTRUCTOR, "IT 101")], ("Locked", "settlement_required"))
        self.assertEqual(found[(K.TREASURER_FEE, None)], ("Locked", "settlement_required"))
        self.assertEqual(found[(K.DEPARTMENT_CHAIRPERSON, None)], ("Locked", "settlement_required"))
        self.assertEqual(found[(K.STUDENT_SIGNATURE, None)], ("Locked", "awaiting_automatic_signature"))
        self.assertEqual(detail["progress"]["total"], 8)
        self.assertFalse(detail["request"]["allowed"])
        self.assertFalse(detail["document"]["downloadable"])
        self.assertEqual(detail["student"]["ctug_id"], w.student.school_id)
        self.assertEqual(detail["student"]["course_year_section"], "BSIT - 1A")
        self.assertNotIn("evidence", detail["settlement"])  # no raw ledger rows in the Student payload
        mis = {row["subject"]["code"]: row["subject"]["mis_code"] for row in detail["requirements"] if row["subject"]}
        self.assertTrue(all(mis.values()), mis)

    def test_ownership_permissions_context_and_gate(self):
        p, w = self.p, self.p.w
        p.enroll(w.student)
        other = p.enroll(w.student2, section="1-B")
        with p.scope(w.student, "Student"):
            for fn in (lambda: own.my_clearance(actor=w.student, clearance_id=other.pk),
                       lambda: own.document(actor=w.student, clearance_id=other.pk),
                       lambda: own.request_clearance(actor=w.student, clearance_id=other.pk),
                       lambda: own.recover(actor=w.student, clearance_id=other.pk)):
                with self.subTest(fn=fn), self.assertRaises(ClearanceNotFound):
                    fn()
        with p.scope(w.instructor, "Instructor"), self.assertRaises(ClearanceDenied):
            own.my_clearance(actor=w.instructor)
        deny = AccountPermission.objects.create(account=w.student, permission=p.perms[access.SELF_READ], effect="Deny")
        with self.assertRaises(ClearanceDenied):
            p.mine(w.student)
        deny.delete()
        with override_settings(WORKSPACE_CLEARANCE_STUDENT_ENABLED=False), self.assertRaises(ClearanceUnavailable):
            p.mine(w.student)
        with self.assertRaises(ClearanceInvalid):
            p.mine(w.student, clearance_id="abc")


# ---- CL-04 consent and automatic signatures ---------------------------------------------------------------------

class AutomaticSigningTests(Phase3TestCase):
    def test_consent_is_explicit_owner_granted_purpose_specific_and_revocable(self):
        p, f = self.p, self.p.f
        with p.scope(f.treasurer, "Treasurer"):
            with self.assertRaises(consents.ConsentConflict) as caught:
                consents.grant(actor=f.treasurer, purpose=TREASURER_PURPOSE,
                               statement_version=consents.STATEMENT_VERSION, confirmed=True)
            self.assertEqual(caught.exception.reason, "signature_required")
            add_signature(f.treasurer)  # a signature alone is not consent
            self.assertIsNone(next(row for row in consents.overview(actor=f.treasurer)["purposes"]
                                   if row["purpose"] == TREASURER_PURPOSE)["active"])
            with self.assertRaises(SignatureInvalid):
                consents.grant(actor=f.treasurer, purpose=TREASURER_PURPOSE,
                               statement_version=consents.STATEMENT_VERSION, confirmed=False)
            with self.assertRaises(consents.ConsentConflict):
                consents.grant(actor=f.treasurer, purpose=TREASURER_PURPOSE, statement_version="old",
                               confirmed=True)
            with self.assertRaises(SignatureDenied):  # the Student purpose needs the Student context
                consents.grant(actor=f.treasurer, purpose=STUDENT_PURPOSE,
                               statement_version=consents.STATEMENT_VERSION, confirmed=True)
        granted = p.consent(f.treasurer, TREASURER_PURPOSE, "Treasurer")["consent"]
        row = SigningConsent.objects.get(pk=granted["consent_id"])
        self.assertEqual((row.account_id, row.purpose, row.granted_role_id, row.active_slot, row.statement_version),
                         (f.treasurer.pk, TREASURER_PURPOSE, p.w.roles["Treasurer"].pk, 1, consents.STATEMENT_VERSION))
        self.assertEqual(row.statement_sha256, consents.statement_sha256(TREASURER_PURPOSE))
        self.assertEqual(row.granted_signature_id, Signature.objects.get(account=f.treasurer, is_active=True).pk)
        with self.assertRaises(consents.ConsentConflict):
            p.consent(f.treasurer, TREASURER_PURPOSE, "Treasurer")
        with p.scope(f.treasurer, "Student"), self.assertRaises(SignatureDenied):  # Student context of a Treasurer
            consents.grant(actor=f.treasurer, purpose=TREASURER_PURPOSE,
                           statement_version=consents.STATEMENT_VERSION, confirmed=True)
        with p.scope(f.treasurer, "Treasurer"):
            with self.assertRaises(consents.ConsentConflict):
                consents.revoke(actor=f.treasurer, purpose=TREASURER_PURPOSE, expected_consent_id=row.pk + 99)
            consents.revoke(actor=f.treasurer, purpose=TREASURER_PURPOSE, expected_consent_id=row.pk)
        row.refresh_from_db()
        self.assertEqual((row.active_slot, row.revoked_role_id is not None, row.revoked_at is not None), (None, True, True))
        self.assertEqual(SigningConsent.objects.filter(account=f.treasurer).count(), 1)  # history kept

    def test_student_signature_after_finalization_with_retry_safe_recovery(self):
        p, w = self.p, self.p.w
        add_signature(w.student)
        clearance = p.enroll(w.student)
        requirement = p.requirement(clearance, K.STUDENT_SIGNATURE)
        self.assertEqual(requirement.status, "Pending")  # signature without consent: nothing applied
        result = p.consent(w.student, STUDENT_PURPOSE, "Student")
        self.assertEqual(result["recovery"]["signed"], 1)  # the already-finalized enrollment is reconciled
        signoff = RequirementSignoff.objects.get(requirement=requirement)
        signature = Signature.objects.get(account=w.student, is_active=True)
        self.assertEqual((signoff.signer_id, signoff.method, signoff.purpose, signoff.consent_id, signoff.signature_id,
                          signoff.signature_sha256, signoff.acting_role_id, signoff.triggered_by_id),
                         (w.student.pk, "automatic", STUDENT_PURPOSE, result["consent"]["consent_id"], signature.pk,
                          signature.sha256, w.roles["Student"].pk, w.student.pk))
        self.assertEqual(signoff.evidence["rule"], "finalized_enrollment")
        self.assertEqual(signoff.evidence["participation_id"], clearance.participation_id)
        self.assertIsNone(signoff.request_id)
        self.assertEqual(automatic.reconcile(clearance.pk)["student"], "signed")  # idempotent
        self.assertEqual(RequirementSignoff.objects.filter(requirement=requirement).count(), 1)

    def test_consent_before_finalization_signs_at_finalization(self):
        p, w = self.p, self.p.w
        add_signature(w.student2)
        self.assertEqual(p.consent(w.student2, STUDENT_PURPOSE, "Student")["recovery"]["attempted"], 0)
        clearance = p.enroll(w.student2, section="1-B")
        self.assertEqual(p.requirement(clearance, K.STUDENT_SIGNATURE).status, "Signed")
        self.assertEqual(p.requirement(clearance, K.TREASURER_FEE).status, "Pending")  # nothing paid yet

    def test_single_payment_signs_as_processing_treasurer_without_substitution(self):
        p, f, w = self.p, self.p.f, self.p.w
        add_signature(f.treasurer2)
        p.consent(f.treasurer2, TREASURER_PURPOSE, "Treasurer")  # the Default Treasurer is never a substitute
        clearance = p.enroll(w.student)
        p.pay(w.student, "300.00", "P3-SINGLE")  # processed by FIN-T1, who has neither signature nor consent
        fee = p.requirement(clearance, K.TREASURER_FEE)
        self.assertEqual((fee.status, fee.signatory_id), ("Pending", None))
        self.assertEqual(FeePayment.objects.filter(obligation__student=w.student).count(), 1)  # payment stands
        add_signature(f.treasurer)
        result = p.consent(f.treasurer, TREASURER_PURPOSE, "Treasurer")
        self.assertEqual(result["recovery"]["signed"], 1)
        fee.refresh_from_db()
        signoff = RequirementSignoff.objects.get(requirement=fee)
        payment = FeePayment.objects.get(obligation__student=w.student)
        self.assertEqual((fee.status, fee.signatory_id, signoff.signer_id, signoff.acting_role_id, signoff.appointment_id),
                         ("Signed", f.treasurer.pk, f.treasurer.pk, w.roles["Treasurer"].pk, None))
        self.assertEqual((signoff.evidence["rule"], signoff.evidence["payment_id"], signoff.evidence["receipt_number"]),
                         ("processing_treasurer", payment.pk, "P3-SINGLE"))

    def test_multiple_payments_use_the_default_treasurer(self):
        p, f, w = self.p, self.p.f, self.p.w
        for account in (f.treasurer, f.treasurer2):
            add_signature(account)
            p.consent(account, TREASURER_PURPOSE, "Treasurer")
        clearance = p.enroll(w.student)
        p.pay(w.student, "100.00", "P3-M1")
        self.assertEqual(p.requirement(clearance, K.TREASURER_FEE).status, "Pending")  # outstanding balance
        p.pay(w.student, "200.00", "P3-M2")  # the same Treasurer twice: still several payments
        signoff = RequirementSignoff.objects.get(requirement__clearance=clearance, requirement__kind=K.TREASURER_FEE)
        appointment = DepartmentalAppointment.objects.get(position=Position.DEFAULT_TREASURER, active_slot=1)
        self.assertEqual((signoff.signer_id, signoff.appointment_id, signoff.evidence["rule"]),
                         (f.treasurer2.pk, appointment.pk, "default_treasurer"))
        self.assertEqual(len(signoff.evidence["valid_payment_ids"]), 2)
        self.assertEqual(signoff.triggered_by_id, f.treasurer.pk)  # the trigger is recorded, never the signer

    def test_missing_signature_keeps_the_payment_and_save_recovers(self):
        p, f, w = self.p, self.p.f, self.p.w
        add_signature(f.treasurer)
        p.consent(f.treasurer, TREASURER_PURPOSE, "Treasurer")
        current = Signature.objects.get(account=f.treasurer, is_active=True)
        with p.scope(f.treasurer, "Treasurer"):
            signature_services.deactivate(actor=f.treasurer, expected_current_id=current.pk)
        clearance = p.enroll(w.student)
        p.pay(w.student, "300.00", "P3-NOSIG")
        self.assertEqual(p.obligation(w.student).status, "Paid")
        self.assertEqual(p.requirement(clearance, K.TREASURER_FEE).status, "Pending")
        self.assertEqual(automatic.reconcile(clearance.pk)["treasurer"], "signature_required")
        from apps.signatures.test_mt04_signatures import data_url, make_png
        with p.scope(f.treasurer, "Treasurer"):
            signature_services.save(actor=f.treasurer, image=data_url(make_png()), source="drawn",
                                    expected_current_id=None)
        self.assertEqual(p.requirement(clearance, K.TREASURER_FEE).status, "Signed")

    def test_revocation_is_prospective_only(self):
        p, f, w = self.p, self.p.f, self.p.w
        add_signature(f.treasurer)
        granted = p.consent(f.treasurer, TREASURER_PURPOSE, "Treasurer")["consent"]
        first = p.enroll(w.student)
        p.pay(w.student, "300.00", "P3-R1")
        before = RequirementSignoff.objects.values().get(requirement__clearance=first, requirement__kind=K.TREASURER_FEE)
        with p.scope(f.treasurer, "Treasurer"):
            consents.revoke(actor=f.treasurer, purpose=TREASURER_PURPOSE, expected_consent_id=granted["consent_id"])
        second = p.enroll(w.student2, section="1-B")
        p.pay(w.student2, "300.00", "P3-R2")
        self.assertEqual(p.requirement(second, K.TREASURER_FEE).status, "Pending")
        self.assertEqual(automatic.reconcile(second.pk)["treasurer"], "consent_required")
        self.assertEqual(RequirementSignoff.objects.values().get(pk=before["signoff_id"]), before)

    @override_settings(**CORRECTIONS)
    def test_reversed_payments_never_count(self):
        p, f, w = self.p, self.p.f, self.p.w
        clearance = p.enroll(w.student)
        p.pay(w.student, "100.00", "P3-V1")
        second = p.pay(w.student, "200.00", "P3-V2")
        with p.scope(f.treasurer, "Treasurer"):
            corrections.reverse_payment(actor=f.treasurer, payment_id=second["payment"]["payment_id"],
                                        reason="Recorded against the wrong student.", idempotency_key=str(uuid.uuid4()))
        add_signature(f.treasurer2)
        p.consent(f.treasurer2, TREASURER_PURPOSE, "Treasurer")
        self.assertEqual(p.requirement(clearance, K.TREASURER_FEE).status, "Pending")
        self.assertEqual(automatic.reconcile(clearance.pk)["treasurer"], "settlement_required")
        self.conflict("settlement_required", p.request, w.student, clearance)
        self.assertFalse(p.mine(w.student)["clearance"]["settlement"]["valid"])


@override_settings(**P3)
class ZeroFeeTests(Phase3TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.p = Phase3World(fee="0.00")

    def test_zero_fee_is_signed_by_the_default_treasurer_without_any_payment(self):
        p, f, w = self.p, self.p.f, self.p.w
        add_signature(f.treasurer2)
        p.consent(f.treasurer2, TREASURER_PURPOSE, "Treasurer")
        clearance = p.enroll(w.student)
        signoff = RequirementSignoff.objects.get(requirement__clearance=clearance, requirement__kind=K.TREASURER_FEE)
        self.assertEqual((signoff.signer_id, signoff.evidence["rule"], signoff.evidence["zero_fee"]),
                         (f.treasurer2.pk, "default_treasurer", True))
        self.assertFalse(FeePayment.objects.exists())  # nothing fabricated


# ---- CL-05 Request clearance -------------------------------------------------------------------------------------

class RequestTests(Phase3TestCase):
    def test_one_request_submits_every_eligible_manual_requirement(self):
        p, w = self.p, self.p.w
        clearance = p.enroll(w.student)
        self.conflict("settlement_required", p.request, w.student, clearance)
        p.pay(w.student, "300.00", "P3-REQ")
        result = p.request(w.student, clearance)
        rows = ClearanceRequest.objects.filter(clearance=clearance).select_related("requirement")
        self.assertEqual(sorted(r.requirement.kind for r in rows),
                         sorted([K.SUBJECT_INSTRUCTOR, K.SUBJECT_INSTRUCTOR, K.COMPUTER_LAB, K.ORGANIZATION_ADVISER,
                                 K.CLASS_ADVISER]))
        self.assertEqual(len(result["submitted"]), 5)
        for row in rows:
            self.assertEqual((row.attempt, row.origin, row.status, row.submitted_by_id, row.submitted_role_id,
                              row.signatory_id), (1, "student", "Pending", w.student.pk, w.roles["Student"].pk,
                                                  row.requirement.signatory_id))
        found = states(p.mine(w.student))
        self.assertEqual(found[(K.COMPUTER_LAB, None)], ("Pending", None))
        self.assertEqual(found[(K.DEPARTMENT_CHAIRPERSON, None)], ("Locked", "awaiting_signatures"))
        self.assertEqual(found[(K.TREASURER_FEE, None)][0], "Locked")  # automatic, never requested
        self.conflict("nothing_to_request", p.request, w.student, clearance)
        lab = p.requirement(clearance, K.COMPUTER_LAB)
        self.conflict("not_requestable", p.request, w.student, clearance, [lab.pk])
        chair = p.requirement(clearance, K.DEPARTMENT_CHAIRPERSON)
        self.conflict("not_requestable", p.request, w.student, clearance, [chair.pk])
        self.assertEqual(ClearanceRequest.objects.filter(clearance=clearance).count(), 5)
        with self.assertRaises(ClearanceInvalid):
            p.request(w.student, clearance, [lab.pk, lab.pk])

    def test_unresolved_signatory_is_locked_and_skipped(self):
        p = self.p
        student3 = p.f.student3
        clearance = p.enroll(student3, section="CS1-A", course="BSCS")  # CS1-A has no class adviser
        p.pay(student3, "300.00", "P3-CS")
        p.request(student3, clearance)
        found = states(p.mine(student3))
        self.assertEqual(found[(K.CLASS_ADVISER, None)], ("Locked", "signatory_unresolved"))
        self.assertFalse(ClearanceRequest.objects.filter(requirement__kind=K.CLASS_ADVISER).exists())

    def test_closed_semester_stays_actionable_and_archived_is_protected(self):
        p, w = self.p, self.p.w
        clearance = p.enroll(w.student)
        p.pay(w.student, "300.00", "P3-CLOSED")
        p.f.close()
        self.assertEqual(len(p.request(w.student, clearance)["submitted"]), 5)
        request = p.pending(clearance, K.SUBJECT_INSTRUCTOR, "IT 101")
        add_signature(w.instructor)
        self.assertEqual(p.decide(w.instructor, "Instructor", request.pk)["outcome"], "approved")
        with p.f.admin_scope():
            from apps.academic.test_wf1101_periods import close
            close(w.admin, p.f.semester_id, archive=True)
        detail = p.mine(w.student)["clearance"]  # still readable
        self.assertEqual(detail["semester"]["status"], "Archived")
        self.conflict("period_archived", p.decide, w.instructor, "Instructor",
                      p.pending(clearance, K.SUBJECT_INSTRUCTOR, "MATH 101").pk)
        self.assertEqual(automatic.reconcile(clearance.pk), {"outcome": "not_applicable"})


# ---- CL-06 reviews -----------------------------------------------------------------------------------------------

class ReviewTests(Phase3TestCase):
    def test_queues_show_only_current_assignments(self):
        p, w = self.p, self.p.w
        self.settle_and_request()
        subject = p.queue(w.instructor, "Instructor", "subject")
        self.assertEqual(sorted(r["subject"]["code"] for r in subject["results"]), ["IT 101", "MATH 101"])
        self.assertTrue(all(r["subject"]["mis_code"] for r in subject["results"]))
        self.assertTrue(all(r["blocker"] is None for r in subject["results"]))
        self.assertEqual(p.queue(w.instructor2, "Instructor", "subject")["total"], 0)
        advisory = p.queue(w.instructor2, "Instructor", "advisory")
        self.assertEqual([r["kind"] for r in advisory["results"]], [K.CLASS_ADVISER])
        departmental = p.queue(p.lab, "Instructor", "departmental")
        self.assertEqual(sorted(r["kind"] for r in departmental["results"]), [K.COMPUTER_LAB, K.ORGANIZATION_ADVISER])
        self.assertEqual(p.queue(p.chair, "Instructor", "departmental")["total"], 0)  # no final request yet
        self.assertEqual(p.queue(p.f.treasurer, "Treasurer", "departmental")["total"], 0)
        with p.scope(w.student, "Student"), self.assertRaises(ClearanceDenied):
            reviews.queue(actor=w.student, queue="subject")
        with self.assertRaises(ClearanceInvalid):
            p.queue(w.instructor, "Instructor", "library")
        searched = p.queue(w.instructor, "Instructor", "subject", q="IT 101")
        self.assertEqual([r["subject"]["code"] for r in searched["results"]], ["IT 101"])

    def test_approve_reject_resubmit_and_preserve_unrelated_approvals(self):
        p, w = self.p, self.p.w
        clearance = self.settle_and_request()
        it101 = p.pending(clearance, K.SUBJECT_INSTRUCTOR, "IT 101")
        math = p.pending(clearance, K.SUBJECT_INSTRUCTOR, "MATH 101")
        self.conflict("signature_required", p.decide, w.instructor, "Instructor", it101.pk)
        signature = add_signature(w.instructor)
        approved = p.decide(w.instructor, "Instructor", it101.pk)
        signoff = RequirementSignoff.objects.get(pk=approved["signoff_id"])
        self.assertEqual((signoff.method, signoff.request_id, signoff.signer_id, signoff.signature_id,
                          signoff.acting_role_id, signoff.signer_name),
                         ("manual", it101.pk, w.instructor.pk, signature.pk, w.roles["Instructor"].pk, "Ivan Instructor"))
        self.assertEqual(signoff.evidence["assignment"]["mis_code"], it101.requirement.offering.mis_code)
        it101.refresh_from_db()
        self.assertEqual((it101.status, it101.decided_by_id), ("Approved", w.instructor.pk))
        with self.assertRaises(ClearanceInvalid):
            p.decide(w.instructor, "Instructor", math.pk, "reject")
        p.decide(w.instructor, "Instructor", math.pk, "reject", "Submit the final project first.")
        math.refresh_from_db()
        self.assertEqual((math.status, math.current_slot, math.remarks), ("Rejected", None, "Submit the final project first."))
        found = states(p.mine(w.student))
        self.assertEqual(found[(K.SUBJECT_INSTRUCTOR, "MATH 101")], ("Rejected", None))
        self.assertEqual(found[(K.SUBJECT_INSTRUCTOR, "IT 101")], ("Signed", None))
        self.assertEqual(found[(K.COMPUTER_LAB, None)], ("Pending", None))
        resubmitted = p.request(w.student, clearance)
        self.assertEqual(resubmitted["submitted"], [math.requirement_id])  # only the rejected one
        again = p.pending(clearance, K.SUBJECT_INSTRUCTOR, "MATH 101")
        self.assertEqual((again.attempt, again.origin), (2, "student"))
        self.assertEqual(RequirementSignoff.objects.get(pk=signoff.pk).request_id, it101.pk)  # untouched
        self.conflict("already_decided", p.decide, w.instructor, "Instructor", it101.pk)
        with self.assertRaises(ClearanceNotFound):  # not the signatory: reported like an unknown request
            p.decide(w.instructor2, "Instructor", again.pk)
        deny = AccountPermission.objects.create(account=w.instructor, permission=p.perms[access.SUBJECT_SIGN],
                                                effect="Deny")
        with self.assertRaises(ClearanceDenied):
            p.decide(w.instructor, "Instructor", again.pk)
        deny.delete()
        with override_settings(WORKSPACE_CLEARANCE_DECISIONS_ENABLED=False), self.assertRaises(ClearanceUnavailable):
            p.decide(w.instructor, "Instructor", again.pk)
        history = p.queue(w.instructor, "Instructor", "subject", status="rejected")
        self.assertEqual([r["remarks"] for r in history["results"]], ["Submit the final project first."])

    def test_multiple_positions_are_independent_and_batch_reports_stale_items(self):
        p = self.p
        clearance = self.settle_and_request()
        lab = p.pending(clearance, K.COMPUTER_LAB)
        adviser = p.pending(clearance, K.ORGANIZATION_ADVISER)
        add_signature(p.lab)
        p.decide(p.lab, "Instructor", lab.pk)
        self.assertEqual(p.requirement(clearance, K.ORGANIZATION_ADVISER).status, "Pending")  # nothing auto-approved
        with p.scope(p.lab, "Instructor"):
            result = reviews.decide_many(actor=p.lab, request_ids=[lab.pk, adviser.pk], confirmed=True)
            with self.assertRaises(ClearanceInvalid):
                reviews.decide_many(actor=p.lab, request_ids=[adviser.pk], confirmed=False)
        self.assertEqual(result["results"], [
            {"request_id": lab.pk, "outcome": "refused", "reason": "already_decided"},
            {"request_id": adviser.pk, "outcome": "approved", "cleared": False}])
        signoffs = RequirementSignoff.objects.filter(requirement__clearance=clearance, signer=p.lab)
        self.assertEqual(signoffs.count(), 2)
        self.assertEqual(len({row.appointment_id for row in signoffs}), 2)  # separate evidence per position

    @override_settings(**CORRECTIONS)
    def test_decisions_revalidate_settlement_and_assignment(self):
        p, f, w = self.p, self.p.f, self.p.w
        clearance = p.enroll(w.student)
        payment = p.pay(w.student, "300.00", "P3-REVAL")
        p.request(w.student, clearance)
        add_signature(p.lab)
        adviser = p.pending(clearance, K.ORGANIZATION_ADVISER)
        p.decide(p.lab, "Instructor", adviser.pk)
        with p.scope(f.treasurer, "Treasurer"):
            corrections.reverse_payment(actor=f.treasurer, payment_id=payment["payment"]["payment_id"],
                                        reason="Wrong amount recorded.", idempotency_key=str(uuid.uuid4()))
        lab = p.pending(clearance, K.COMPUTER_LAB)
        self.conflict("settlement_required", p.decide, p.lab, "Instructor", lab.pk)
        p.pay(w.student, "300.00", "P3-REVAL2", treasurer=f.treasurer2)
        p.assign(Position.COMPUTER_LAB, w.instructor2)  # the pending requirement follows the new appointment
        with self.assertRaises(ClearanceNotFound):
            p.decide(p.lab, "Instructor", lab.pk)
        self.assertEqual([r["request_id"] for r in p.queue(w.instructor2, "Instructor", "departmental")["results"]],
                         [lab.pk])
        add_signature(w.instructor2)
        self.assertEqual(p.decide(w.instructor2, "Instructor", lab.pk)["outcome"], "approved")
        self.assertEqual(RequirementSignoff.objects.get(requirement__clearance=clearance,
                                                        requirement__kind=K.ORGANIZATION_ADVISER).signer_id, p.lab.pk)
        lab.refresh_from_db()
        self.assertEqual(lab.signatory_id, p.lab.pk)  # the request keeps the signatory it was submitted to


# ---- CL-07 Department Chairperson final signing and the document -------------------------------------------------

class FinalSigningTests(Phase3TestCase):
    def complete_all_but_final(self):
        p, f, w = self.p, self.p.f, self.p.w
        for account, purpose, role in ((w.student, STUDENT_PURPOSE, "Student"), (f.treasurer, TREASURER_PURPOSE, "Treasurer")):
            add_signature(account)
            p.consent(account, purpose, role)
        clearance = p.enroll(w.student)
        p.pay(w.student, "300.00", "P3-FINAL")
        self.assertEqual(p.requirement(clearance, K.STUDENT_SIGNATURE).status, "Signed")
        self.assertEqual(p.requirement(clearance, K.TREASURER_FEE).status, "Signed")
        p.request(w.student, clearance)
        for account in (w.instructor, w.instructor2, p.lab):
            add_signature(account)
        for kind, subject, account in ((K.SUBJECT_INSTRUCTOR, "IT 101", w.instructor),
                                       (K.SUBJECT_INSTRUCTOR, "MATH 101", w.instructor),
                                       (K.COMPUTER_LAB, None, p.lab), (K.ORGANIZATION_ADVISER, None, p.lab)):
            p.decide(account, "Instructor", p.pending(clearance, kind, subject).pk)
            self.assertFalse(ClearanceRequest.objects.filter(requirement__kind=K.DEPARTMENT_CHAIRPERSON).exists())
        self.assertEqual(states(p.mine(w.student))[(K.DEPARTMENT_CHAIRPERSON, None)], ("Locked", "awaiting_signatures"))
        p.decide(w.instructor2, "Instructor", p.pending(clearance, K.CLASS_ADVISER).pk)
        return clearance

    def test_final_request_is_automatic_and_final_approval_clears_atomically(self):
        p, w = self.p, self.p.w
        clearance = self.complete_all_but_final()
        final = p.pending(clearance, K.DEPARTMENT_CHAIRPERSON)
        self.assertEqual((final.origin, final.submitted_by_id, final.attempt, final.signatory_id),
                         ("automatic", None, 1, p.chair.pk))
        # A legacy School Admin final requirement is history only: never a prerequisite or authority.
        ClearanceRequirement.objects.create(clearance=clearance, kind=K.SCHOOL_ADMIN_FINAL,
                                            requirement_key=K.SCHOOL_ADMIN_FINAL)
        self.assertEqual(p.queue(p.chair, "Instructor", "departmental")["total"], 1)
        with p.scope(w.admin, "Admin"), self.assertRaises(ClearanceNotFound):
            reviews.decide(actor=w.admin, request_id=final.pk, decision="approve", confirmed=True)
        self.conflict("signature_required", p.decide, p.chair, "Instructor", final.pk)
        clearance.refresh_from_db()
        self.assertEqual(clearance.status, "Uncleared")
        chair_signature = add_signature(p.chair)
        detail = None
        with p.scope(p.chair, "Instructor"):
            detail = reviews.request_detail(actor=p.chair, request_id=final.pk)
        self.assertEqual(detail["clearance"]["progress"]["signed"], 7)
        result = p.decide(p.chair, "Instructor", final.pk)
        self.assertTrue(result["cleared"])
        clearance.refresh_from_db()
        self.assertEqual((clearance.status, clearance.final_signoff_id, clearance.cleared_at is not None),
                         ("Cleared", result["signoff_id"], True))
        data = p.mine(w.student)["clearance"]
        self.assertTrue(data["document"]["downloadable"])
        self.assertEqual((data["progress"]["signed"], data["progress"]["total"]), (8, 8))
        self.assertEqual([row["state"] for row in data["history"]], ["Legacy"])
        self.conflict("already_cleared", p.request, w.student, clearance)
        # The document renders from the record and the stored evidence only.
        with p.scope(w.student, "Student"):
            document = own.document(actor=w.student, clearance_id=clearance.pk)
        self.assertEqual((document["title"], document["campus"], document["minimum_rows"], document["downloadable"]),
                         ("DEPARTMENTAL CLEARANCE", "GINATILAN CAMPUS", 9, True))
        self.assertEqual([row["code"] for row in document["subjects"]], ["IT 101", "MATH 101"])
        self.assertTrue(all(row["signoff_id"] and row["name"] == "Ivan Instructor" for row in document["subjects"]))
        self.assertEqual([b["role"] for b in document["left"]],
                         ["ORGANIZATION TREASURER", "COMPUTER LAB IN-CHARGE", "CLASS ADVISER"])
        self.assertEqual([b["role"] for b in document["right"]],
                         ["STUDENT'S SIGNATURE", "ORGANIZATION ADVISER", "DEPARTMENT CHAIRPERSON"])
        self.assertTrue(all(b["signoff_id"] for b in document["left"] + document["right"]))
        self.assertEqual(document["right"][2]["name"], "Carlo Chair")
        UserProfile.objects.filter(account=p.chair).update(first_name="Renamed")
        add_signature(p.chair, width=320)  # a later replacement never changes the completed document
        with p.scope(w.student, "Student"):
            again = own.document(actor=w.student, clearance_id=clearance.pk)
            image, digest = own.document_signature(actor=w.student, clearance_id=clearance.pk,
                                                   signoff_id=document["right"][2]["signoff_id"])
        self.assertEqual(again["right"][2]["name"], "Carlo Chair")
        self.assertEqual((image, digest), (bytes(chair_signature.image), chair_signature.sha256))
        other = p.enroll(w.student2, section="1-B")
        with p.scope(w.student2, "Student"), self.assertRaises(ClearanceNotFound):
            own.document_signature(actor=w.student2, clearance_id=other.pk, signoff_id=document["right"][2]["signoff_id"])
        self.conflict("already_decided", p.decide, p.chair, "Instructor", final.pk)


# ---- CL-08 monitoring -------------------------------------------------------------------------------------------

class MonitoringTests(Phase3TestCase):
    def test_school_admin_monitors_without_authority_or_images(self):
        p, w = self.p, self.p.w
        clearance = self.settle_and_request()
        p.enroll(w.student2, section="1-B")
        with p.scope(w.admin, "Admin"):
            listed = monitoring.clearances(actor=w.admin, semester_id=p.f.semester_id)
            self.assertEqual((listed["total"], listed["summary"]["clearances"], listed["summary"]["cleared"]), (2, 2, 0))
            mine = next(r for r in listed["results"] if r["clearance_id"] == clearance.pk)
            self.assertEqual((mine["pending"], mine["rejected"], mine["progress"]["total"], mine["settlement"]["status"]),
                             (5, 0, 8, "Paid"))
            unsettled = monitoring.clearances(actor=w.admin, semester_id=p.f.semester_id, status="unsettled")
            self.assertEqual([r["student"]["ctug_id"] for r in unsettled["results"]], [w.student2.school_id])
            pending = monitoring.clearances(actor=w.admin, semester_id=p.f.semester_id, status="pending",
                                            section_id=p.f.cat["sections"]["1-A"])
            self.assertEqual(pending["total"], 1)
            detail = monitoring.clearance_detail(actor=w.admin, clearance_id=clearance.pk)
            options = monitoring.options(actor=w.admin)
            with self.assertRaises(ClearanceInvalid):
                monitoring.clearances(actor=w.admin, semester_id=p.f.semester_id, status="everything")
            with self.assertRaises(ClearanceNotFound):  # monitoring never makes the Admin a signatory
                reviews.decide(actor=w.admin, request_id=p.pending(clearance, K.COMPUTER_LAB).pk, decision="approve",
                               confirmed=True)
        self.assertIn(p.f.semester_id, [s["semester_id"] for s in options["semesters"]])
        text = json.dumps(detail)
        self.assertNotIn("image", text)
        self.assertNotIn("data:image", text)
        lab = next(r for r in detail["requirements"] if r["kind"] == K.COMPUTER_LAB)
        self.assertEqual((lab["state"], lab["assigned"], lab["evidence"]), ("Pending", "Lara Labrador", None))
        for account, role in ((w.instructor, "Instructor"), (w.student, "Student")):
            with p.scope(account, role), self.assertRaises(ClearanceDenied):
                monitoring.clearances(actor=account, semester_id=p.f.semester_id)


    def test_session_hints_follow_the_selected_context_and_switches(self):
        p, w = self.p, self.p.w
        p.enroll(w.student)
        expected = ((w.student, "Student", {"my_clearance": True, "reviews": False, "monitoring": False}),
                    (w.instructor, "Instructor", {"my_clearance": False, "reviews": True, "monitoring": False}),
                    (w.admin, "Admin", {"my_clearance": False, "reviews": True, "monitoring": True}))
        for account, role, hints in expected:
            with self.subTest(role), p.scope(account, role):
                self.assertEqual(access.capabilities(account), hints)
        with override_settings(WORKSPACE_CLEARANCE_REVIEWS_ENABLED=False, WORKSPACE_CLEARANCE_MONITORING_ENABLED=False):
            with p.scope(w.student, "Student"):
                self.assertEqual(access.capabilities(w.student), {"my_clearance": True})  # only switched-on keys appear
            with p.scope(w.instructor, "Instructor"):
                self.assertEqual(access.capabilities(w.instructor), {})  # nothing true: nothing is advertised
        with override_settings(WORKSPACE_CLEARANCE_STUDENT_ENABLED=False, WORKSPACE_CLEARANCE_REVIEWS_ENABLED=False,
                               WORKSPACE_CLEARANCE_MONITORING_ENABLED=False), p.scope(w.admin, "Admin"):
            self.assertEqual(access.capabilities(w.admin), {})


# ---- HTTP, routes and gates ---------------------------------------------------------------------------------------

class Phase3HTTPTests(Phase3TestCase):
    def test_routes_are_classified_gated_and_csrf_protected(self):
        p, w = self.p, self.p.w
        names = ("clearance-my-clearance", "clearance-my-request", "clearance-my-recover", "clearance-my-document",
                 "clearance-my-document-signature")
        for name in names:
            self.assertEqual(student_gate.route_class(name), student_gate.HISTORICAL, name)
        for name in ("clearance-reviews-periods", "clearance-reviews-queue", "clearance-reviews-request",
                     "clearance-reviews-decision", "clearance-reviews-batch", "clearance-monitoring-options",
                     "clearance-monitoring-list", "clearance-monitoring-detail"):
            self.assertEqual(student_gate.route_class(name), student_gate.STAFF, name)
        for name in ("signatures-consents", "signatures-consents-grant", "signatures-consents-revoke"):
            self.assertEqual(student_gate.route_class(name), student_gate.ACCOUNT, name)
        clearance = p.enroll(w.student)
        p.pay(w.student, "300.00", "P3-HTTP")
        client = client_for(w.student, w.roles["Student"])
        response = client.get(ROOT + "my-clearance/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["clearance"]["clearance_id"], clearance.pk)
        self.assertEqual(client.get(ROOT + "my-clearance/", {"other": "1"}).status_code, 400)
        refused = post(client, f"{ROOT}my-clearance/{clearance.pk}/request/", json.dumps({}), csrf=False)
        self.assertEqual(refused.status_code, 403)
        submitted = post(client, f"{ROOT}my-clearance/{clearance.pk}/request/", json.dumps({}))
        self.assertEqual(submitted.status_code, 201, submitted.content)
        again = post(client, f"{ROOT}my-clearance/{clearance.pk}/request/", json.dumps({}))
        self.assertEqual((again.status_code, again.json()["error"]["reason"]), (409, "nothing_to_request"))
        self.assertEqual(client.get(ROOT + "reviews/subject/").status_code, 403)  # Student context
        self.assertEqual(client.get(ROOT + "monitoring/", {"semester_id": p.f.semester_id}).status_code, 403)
        instructor = client_for(w.instructor, w.roles["Instructor"])
        queue = instructor.get(ROOT + "reviews/subject/")
        self.assertEqual((queue.status_code, queue.json()["total"]), (200, 2))
        request_id = queue.json()["results"][0]["request_id"]
        detail = instructor.get(f"{ROOT}reviews/requests/{request_id}/")
        self.assertEqual(detail.status_code, 200)
        add_signature(w.instructor)
        decision = post(instructor, f"{ROOT}reviews/requests/{request_id}/decision/",
                        json.dumps({"decision": "approve", "confirmed": True}))
        self.assertEqual(decision.status_code, 200, decision.content)
        unconfirmed = post(instructor, f"{ROOT}reviews/requests/{request_id}/decision/",
                           json.dumps({"decision": "approve", "confirmed": False}))
        self.assertEqual(unconfirmed.status_code, 400)
        document = client.get(f"{ROOT}my-clearance/{clearance.pk}/document/").json()
        signoff_id = next(row["signoff_id"] for row in document["subjects"] if row["signoff_id"])
        # The browser asks for the image's own type (Accept: image/png); that must not be refused with 406.
        image = client.get(f"{ROOT}my-clearance/{clearance.pk}/document/signatures/{signoff_id}/",
                           HTTP_ACCEPT="image/png")
        self.assertEqual((image.status_code, image["Content-Type"], image["Cache-Control"]),
                         (200, "image/png", "no-store"))
        self.assertEqual(client.get(f"{ROOT}my-clearance/{clearance.pk}/document/signatures/{signoff_id}/")
                         .content, image.content)
        foreign = client_for(w.student2, w.roles["Student"]).get(
            f"{ROOT}my-clearance/{clearance.pk}/document/signatures/{signoff_id}/", HTTP_ACCEPT="image/png")
        self.assertEqual((foreign.status_code, foreign["Content-Type"], foreign.json()["error"]["code"]),
                         (404, "application/json", "not_found"))
        admin = client_for(w.admin, w.roles["Admin"])
        self.assertEqual(admin.get(ROOT + "monitoring/", {"semester_id": p.f.semester_id}).status_code, 200)
        self.assertEqual(admin.get(ROOT + "monitoring/").status_code, 400)
        with override_settings(WORKSPACE_CLEARANCE_STUDENT_ENABLED=False, WORKSPACE_CLEARANCE_REVIEWS_ENABLED=False,
                               WORKSPACE_CLEARANCE_MONITORING_ENABLED=False):
            self.assertEqual(client.get(ROOT + "my-clearance/").status_code, 503)
            self.assertEqual(instructor.get(ROOT + "reviews/subject/").status_code, 503)
            self.assertEqual(admin.get(ROOT + "monitoring/options/").status_code, 503)
        with override_settings(WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED=False):
            self.assertEqual(client_for(p.f.treasurer, w.roles["Treasurer"]).get("/api/v1/signatures/consents/")
                             .status_code, 503)
        treasurer = client_for(p.f.treasurer, w.roles["Treasurer"])
        consents_page = treasurer.get("/api/v1/signatures/consents/")
        self.assertEqual(consents_page.status_code, 200)
        purposes = {row["purpose"]: row["available"] for row in consents_page.json()["purposes"]}
        self.assertEqual(purposes, {STUDENT_PURPOSE: False, TREASURER_PURPOSE: True})


# ---- Concurrency ------------------------------------------------------------------------------------------------

@override_settings(**P3)
class Phase3ConcurrencyTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        for target in TODAY_PATCHES:
            today = patch(target, return_value=TODAY)
            today.start()
            self.addCleanup(today.stop)

    def tearDown(self):
        connections.close_all()

    def race(self, *calls):
        barrier = threading.Barrier(len(calls))
        results = [None] * len(calls)

        def run(index, fn):
            try:
                barrier.wait(5)
                results[index] = ("ok", fn())
            except Exception as exc:  # noqa: BLE001 - reported to the test
                results[index] = ("error", exc)
            finally:
                connections.close_all()

        threads = [threading.Thread(target=run, args=(i, fn)) for i, fn in enumerate(calls)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        return results

    def test_requests_decisions_and_automatic_runs_never_duplicate(self):
        p = Phase3World()
        w, f = p.w, p.f
        add_signature(w.student)
        clearance = p.enroll(w.student)
        p.pay(w.student, "300.00", "P3-RACE")
        SigningConsent.objects.create(account=w.student, purpose=STUDENT_PURPOSE,
                                      statement_version=consents.STATEMENT_VERSION,
                                      statement_sha256=consents.statement_sha256(STUDENT_PURPOSE),
                                      granted_role=w.roles["Student"],
                                      granted_signature=Signature.objects.get(account=w.student, is_active=True))
        results = self.race(lambda: automatic.reconcile(clearance.pk), lambda: automatic.reconcile(clearance.pk))
        self.assertTrue(all(r[0] == "ok" for r in results), results)
        self.assertEqual(RequirementSignoff.objects.filter(requirement__kind=K.STUDENT_SIGNATURE).count(), 1)

        def submit():
            with p.scope(w.student, "Student"):
                return own.request_clearance(actor=w.student, clearance_id=clearance.pk)

        results = self.race(submit, submit)
        self.assertEqual(sorted(r[0] for r in results), ["error", "ok"], results)
        error = next(r[1] for r in results if r[0] == "error")
        self.assertIsInstance(error, ClearanceConflict)
        self.assertIn(error.reason, ("nothing_to_request", "state_changed"))
        self.assertEqual(ClearanceRequest.objects.filter(clearance=clearance).count(), 5)
        add_signature(w.instructor)
        request = ClearanceRequest.objects.get(requirement__subject__code="IT 101")

        def approve():
            with p.scope(w.instructor, "Instructor"):
                return reviews.decide(actor=w.instructor, request_id=request.pk, decision="approve", confirmed=True)

        results = self.race(approve, approve)
        self.assertEqual(sorted(r[0] for r in results), ["error", "ok"], results)
        self.assertEqual(next(r[1] for r in results if r[0] == "error").reason, "already_decided")
        self.assertEqual(RequirementSignoff.objects.filter(requirement_id=request.requirement_id).count(), 1)
        self.assertEqual(f.treasurer.pk, FeePayment.objects.get().processed_by_id)
