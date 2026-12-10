"""WF-06 Phase 3 targeted remediation (10 Dec 2026) on disposable MySQL with synthetic accounts only.

1. The owner-approved canonical Student binding of ``clearance.signatures.self.manage``: Students manage their own
   signature and automatic-signing consent with their DEFAULT permissions (no account or role grant is injected), and
   Explicit Deny, the selected role context and ownership still apply.
2. Audited Class Adviser reassignment: a section's unfinished Class Adviser requirements and their Pending requests
   follow the replacement; completed approvals and history stay; Closed semesters continue and Archived ones are
   protected; concurrent decisions, requests and changes never duplicate or approve under the wrong adviser.
3. Historical clearance integrity: a completed document (both copies, the PDF and the print render one payload) is
   unchanged by later changes to the Student's name and CTU-G ID, the course, year and section, subjects, signatory
   names and assignments, and signature versions.

Run: python manage.py test apps.clearance.test_phase3_remediation --settings=config.test_settings --noinput
"""

import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib import admin as django_admin
from django.core.cache import cache
from django.db import IntegrityError, connections, transaction
from django.test import RequestFactory, TransactionTestCase, override_settings

from apps.academic import configuration
from apps.academic.configuration import ConfigurationConflict
from apps.academic.models import AcademicConfigurationAuditLog, Course, Section, Subject
from apps.academic.test_wf1101_periods import close
from apps.access_control.catalogue.canonical import APPROVED_DEFAULT_BINDINGS, canonical_configuration
from apps.access_control.catalogue.validation_v2_7 import validate_catalogue
from apps.access_control.models import AccountPermission, RolePermission
from apps.accounts.models import Account, UserProfile
from apps.finance.test_cash_payments import TODAY_PATCHES, add_signature
from apps.finance.test_financial_operations import TODAY
from apps.signatures import consent as consents
from apps.signatures import services as signature_services
from apps.signatures.models import Signature, SigningConsent
from apps.signatures.services import SignatureDenied, SignatureNotFound
from apps.signatures.test_mt04_signatures import data_url, make_png

from . import access, reviews, services
from . import student as own
from .access import ClearanceConflict, ClearanceNotFound
from .models import (
    ClassAdviserChange, ClearanceDocumentSnapshot, ClearanceRequest, ClearanceRequirement,
    DepartmentalPosition as Position, RequirementAssignmentChange, RequirementKind as K, RequirementSignoff,
)
from .test_phase3_clearance import P3, STUDENT_PURPOSE, TREASURER_PURPOSE, Phase3TestCase, Phase3World

SEED = Path(__file__).resolve().parents[3] / "scripts" / "sql" / "workspace_seed.sql"


def new_student(p, school_id, first, last):
    account = p.w.account(school_id, "Student")
    UserProfile.objects.create(account=account, first_name=first, last_name=last)
    return account


def change_adviser(p, section_name, account):
    """The School Admin's Academic Configuration change of a section's adviser (None clears it)."""
    section = Section.objects.get(pk=p.f.cat["sections"][section_name])
    with p.f.admin_scope():
        return configuration.update_section(actor=p.w.admin, section_id=section.pk, year_level=section.year_level,
                                            section_letter=section.section_letter, expected_version=section.version,
                                            adviser_account_id=account.pk if account else None)


def complete_clearance(p, *, legacy_lab=False, receipt="P3-HIST"):
    """Every requirement of the Student's clearance through the real services, ending with the Chairperson's approval.
    ``legacy_lab`` clears the Computer Lab approval's stored signer name, as an approval recorded before
    clearance.0006 has none."""
    w, f = p.w, p.f
    for account, purpose, role in ((w.student, STUDENT_PURPOSE, "Student"), (f.treasurer, TREASURER_PURPOSE, "Treasurer")):
        add_signature(account)
        p.consent(account, purpose, role)
    clearance = p.enroll(w.student)
    p.pay(w.student, "300.00", receipt)
    p.request(w.student, clearance)
    for account in (w.instructor, w.instructor2, p.lab, p.chair):
        add_signature(account)
    for kind, subject, account in ((K.SUBJECT_INSTRUCTOR, "IT 101", w.instructor),
                                   (K.SUBJECT_INSTRUCTOR, "MATH 101", w.instructor), (K.COMPUTER_LAB, None, p.lab),
                                   (K.ORGANIZATION_ADVISER, None, p.lab), (K.CLASS_ADVISER, None, w.instructor2)):
        p.decide(account, "Instructor", p.pending(clearance, kind, subject).pk)
    if legacy_lab:
        RequirementSignoff.objects.filter(requirement=p.requirement(clearance, K.COMPUTER_LAB)).update(signer_name=None)
    assert p.decide(p.chair, "Instructor", p.pending(clearance, K.DEPARTMENT_CHAIRPERSON).pk)["cleared"]
    clearance.refresh_from_db()
    return clearance


# ---- 1. Student default binding of clearance.signatures.self.manage ----------------------------------------------

class StudentDefaultBindingTests(Phase3TestCase):
    def test_canonical_django_and_sql_provisioning_bind_the_existing_code_to_student(self):
        canonical = canonical_configuration()
        catalogue = validate_catalogue().data
        self.assertEqual(APPROVED_DEFAULT_BINDINGS, {("Student", access.SIGNATURE_MANAGE)})
        self.assertIn({"role_name": "Student", "permission_code": access.SIGNATURE_MANAGE}, canonical["role_permissions"])
        self.assertEqual((len(canonical["permissions"]), len(canonical["role_permissions"])), (99, 113))
        # No new permission code and no definition change: the pinned v2.7 catalogue is reused unchanged.
        self.assertEqual(canonical["permissions"], tuple(dict(p) for p in catalogue["permissions"]))
        self.assertNotIn(("Student", access.SIGNATURE_MANAGE),
                         {(b["role_name"], b["permission_code"]) for b in catalogue["default_bindings"]})
        self.assertEqual({b["role_name"] for b in canonical["role_permissions"]
                          if b["permission_code"] == access.SIGNATURE_MANAGE},
                         {"Student", "Instructor", "Treasurer", "Admin"})
        self.assertIn("WHERE r.role_name = 'Student' AND r.is_active = TRUE AND p.permission_code = "
                      "'clearance.signatures.self.manage'", SEED.read_text(encoding="utf-8"))
        # The fixture provisions exactly the canonical bindings; no account-level grant exists for any Student.
        self.assertTrue(RolePermission.objects.filter(role=self.p.w.roles["Student"], is_active=True,
                                                      permission__permission_code=access.SIGNATURE_MANAGE).exists())
        self.assertFalse(AccountPermission.objects.filter(account__in=[self.p.w.student, self.p.w.student2]).exists())

    def test_student_manages_own_signature_and_consent_with_default_permissions(self):
        p, w = self.p, self.p.w
        self.assertFalse(AccountPermission.objects.filter(account=w.student).exists())
        with p.scope(w.student, "Student"):
            first = signature_services.save(actor=w.student, image=data_url(make_png()), source="drawn",
                                            expected_current_id=None)
            overview = consents.overview(actor=w.student)
        available = {row["purpose"]: row["available"] for row in overview["purposes"]}
        self.assertEqual(available, {STUDENT_PURPOSE: True, TREASURER_PURPOSE: False})
        granted = p.consent(w.student, STUDENT_PURPOSE, "Student")["consent"]
        clearance = p.enroll(w.student)  # finalization applies the consented Student signature at once
        signoff = RequirementSignoff.objects.get(requirement=p.requirement(clearance, K.STUDENT_SIGNATURE))
        self.assertEqual((signoff.signer_id, signoff.method, signoff.signature_id, signoff.acting_role_id),
                         (w.student.pk, "automatic", first["signature_id"], w.roles["Student"].pk))
        with p.scope(w.student, "Student"):
            second = signature_services.save(actor=w.student, image=data_url(make_png(width=320)), source="uploaded",
                                             expected_current_id=first["signature_id"])
            consents.revoke(actor=w.student, purpose=STUDENT_PURPOSE, expected_consent_id=granted["consent_id"])
            history = signature_services.overview(actor=w.student)
        self.assertEqual((second["version"], [row["version"] for row in history["history"]]), (2, [2, 1]))
        self.assertEqual(Signature.objects.get(pk=first["signature_id"]).is_active, False)  # kept, inactive
        signoff.refresh_from_db()
        self.assertEqual(signoff.signature_id, first["signature_id"])  # the approval keeps the version it used
        self.assertEqual(SigningConsent.objects.get(pk=granted["consent_id"]).active_slot, None)

    def test_explicit_deny_selected_context_and_ownership_still_apply(self):
        p, w = self.p, self.p.w
        image = data_url(make_png())
        deny = AccountPermission.objects.create(account=w.student, permission=p.perms[access.SIGNATURE_MANAGE],
                                                effect="Deny")
        with p.scope(w.student, "Student"):
            for call in (lambda: signature_services.save(actor=w.student, image=image, source="drawn",
                                                         expected_current_id=None),
                         lambda: signature_services.overview(actor=w.student),
                         lambda: consents.overview(actor=w.student)):
                with self.subTest(call=call), self.assertRaises(SignatureDenied):
                    call()
        deny.delete()
        # A role the account does not hold is never a usable context, and a context without the code grants nothing.
        with p.scope(w.student, "Instructor"), self.assertRaises(SignatureDenied):
            signature_services.overview(actor=w.student)
        with p.scope(w.student, "Student"):
            mine = signature_services.save(actor=w.student, image=image, source="drawn", expected_current_id=None)
            with self.assertRaises(SignatureDenied):  # the Treasurer purpose needs the Treasurer context and code
                consents.grant(actor=w.student, purpose=TREASURER_PURPOSE, statement_version=consents.STATEMENT_VERSION,
                               confirmed=True)
        other = add_signature(w.student2)
        with p.scope(w.student, "Student"):
            with self.assertRaises(SignatureNotFound):  # another account's signature is never readable
                signature_services.image_for_owner(actor=w.student, signature_id=other.pk)
            self.assertEqual(signature_services.image_for_owner(actor=w.student, signature_id=mine["signature_id"])[0],
                             bytes(Signature.objects.get(pk=mine["signature_id"]).image))
        theirs = p.consent(w.student2, STUDENT_PURPOSE, "Student")["consent"]
        with p.scope(w.student, "Student"), self.assertRaises(consents.ConsentConflict):
            consents.revoke(actor=w.student, purpose=STUDENT_PURPOSE, expected_consent_id=theirs["consent_id"])
        self.assertEqual(SigningConsent.objects.get(pk=theirs["consent_id"]).active_slot, 1)
        # The Student role scope never lends signing authority: a Student cannot decide a clearance request.
        clearance = self.settle_and_request()
        with p.scope(w.student, "Student"), self.assertRaises(access.ClearanceDenied):
            reviews.decide(actor=w.student, request_id=p.pending(clearance, K.CLASS_ADVISER).pk, decision="approve",
                           confirmed=True)


# ---- 2. Class Adviser reassignment ------------------------------------------------------------------------------

class ClassAdviserReassignmentTests(Phase3TestCase):
    def section(self):
        return Section.objects.get(pk=self.p.f.cat["sections"]["1-A"])

    def test_replacement_transfers_unfinished_work_with_audit_and_preserves_approvals(self):
        p, w = self.p, self.p.w
        replacement = p.person("P3-ADV2", "Andrea", "Replacement")
        for account in (w.instructor2, replacement):
            add_signature(account)
        waiting = self.settle_and_request()  # a Pending Class Adviser request
        s4 = new_student(p, "P3-S4", "Ben", "Signed")
        signed = p.enroll(s4)
        p.pay(s4, "300.00", "P3-S4")
        p.request(s4, signed)
        p.decide(w.instructor2, "Instructor", p.pending(signed, K.CLASS_ADVISER).pk)  # completed before the change
        s5 = new_student(p, "P3-S5", "Cara", "Available")
        available = p.enroll(s5)
        p.pay(s5, "300.00", "P3-S5")  # requestable, not requested yet
        other = p.enroll(w.student2, section="1-B")  # another section: untouched
        request = p.pending(waiting, K.CLASS_ADVISER)
        waiting_req, signed_req, available_req = (p.requirement(c, K.CLASS_ADVISER) for c in (waiting, signed, available))
        evidence = RequirementSignoff.objects.filter(requirement=signed_req).values().get()
        counts = (ClearanceRequirement.objects.count(), ClearanceRequest.objects.count())

        change_adviser(p, "1-A", replacement)

        change = ClassAdviserChange.objects.get()
        self.assertEqual((change.section_id, change.previous_adviser_id, change.new_adviser_id, change.changed_by_id,
                          change.changed_role_id, change.changed_at is not None),
                         (self.section().pk, w.instructor2.pk, replacement.pk, w.admin.pk, w.roles["Admin"].pk, True))
        self.assertEqual({t.requirement_id: (t.previous_signatory_id, t.new_signatory_id, t.request_id,
                                             t.new_appointment_id, t.previous_appointment_id)
                          for t in RequirementAssignmentChange.objects.filter(adviser_change=change)},
                         {waiting_req.pk: (w.instructor2.pk, replacement.pk, request.pk, None, None),
                          available_req.pk: (w.instructor2.pk, replacement.pk, None, None, None)})
        for requirement, signatory in ((waiting_req, replacement), (available_req, replacement),
                                       (signed_req, w.instructor2)):
            requirement.refresh_from_db()
            self.assertEqual(requirement.signatory_id, signatory.pk)
        self.assertEqual((signed_req.status, RequirementSignoff.objects.filter(requirement=signed_req).values().get()),
                         ("Signed", evidence))  # completed approval and signer evidence unchanged
        self.assertIsNone(p.requirement(other, K.CLASS_ADVISER).signatory_id)
        self.assertEqual((ClearanceRequirement.objects.count(), ClearanceRequest.objects.count()), counts)
        request.refresh_from_db()  # the same Pending attempt now awaits the replacement (no duplicate request)
        self.assertEqual((request.status, request.current_slot, request.attempt, request.signatory_id),
                         ("Pending", 1, 1, w.instructor2.pk))
        self.assertTrue(AcademicConfigurationAuditLog.objects.filter(action="academic.section.update",
                                                                     entity_id=self.section().pk).exists())

        # The previous adviser can no longer see or approve the transferred requirement.
        self.assertEqual(p.queue(w.instructor2, "Instructor", "advisory")["total"], 0)
        with self.assertRaises(ClearanceNotFound):
            p.decide(w.instructor2, "Instructor", request.pk)
        self.assertEqual(p.queue(replacement, "Instructor", "advisory")["results"][0]["request_id"], request.pk)
        self.assertEqual(p.decide(replacement, "Instructor", request.pk)["outcome"], "approved")
        signoff = RequirementSignoff.objects.get(requirement=waiting_req)
        self.assertEqual((signoff.signer_id, signoff.signer_name, signoff.evidence["assignment"]["section_id"]),
                         (replacement.pk, "Andrea Replacement", self.section().pk))
        p.request(s5, available)  # a later request goes to the replacement directly
        self.assertEqual(p.pending(available, K.CLASS_ADVISER).signatory_id, replacement.pk)
        self.assertEqual(ClearanceRequest.objects.filter(requirement=signed_req).get().decided_by_id, w.instructor2.pk)

    def test_clearing_vacates_the_work_and_the_next_adviser_receives_it(self):
        p, w = self.p, self.p.w
        replacement = p.person("P3-ADV3", "Dario", "Next")
        add_signature(replacement)
        clearance = self.settle_and_request()
        request = p.pending(clearance, K.CLASS_ADVISER)
        change_adviser(p, "1-A", None)
        requirement = p.requirement(clearance, K.CLASS_ADVISER)
        self.assertIsNone(requirement.signatory_id)
        cleared = ClassAdviserChange.objects.get()
        self.assertEqual((cleared.previous_adviser_id, cleared.new_adviser_id), (w.instructor2.pk, None))
        self.assertEqual(RequirementAssignmentChange.objects.filter(adviser_change=cleared).values_list(
            "previous_signatory_id", "new_signatory_id", "request_id").get(), (w.instructor2.pk, None, request.pk))
        with self.assertRaises(ClearanceNotFound):
            p.decide(w.instructor2, "Instructor", request.pk)
        change_adviser(p, "1-A", replacement)
        assigned = ClassAdviserChange.objects.order_by("-pk").first()
        self.assertEqual((assigned.previous_adviser_id, assigned.new_adviser_id), (None, replacement.pk))
        self.assertEqual(RequirementAssignmentChange.objects.filter(adviser_change=assigned).values_list(
            "previous_signatory_id", "new_signatory_id", "request_id").get(), (None, replacement.pk, request.pk))
        self.assertEqual(p.decide(replacement, "Instructor", request.pk)["outcome"], "approved")
        self.assertEqual(ClearanceRequest.objects.filter(requirement=requirement).count(), 1)

    def test_closed_semester_continues_and_archived_semester_is_protected(self):
        p, w = self.p, self.p.w
        replacement = p.person("P3-ADV4", "Elsa", "Closed")
        add_signature(replacement)
        clearance = self.settle_and_request()
        p.f.close()
        change_adviser(p, "1-A", replacement)  # a Closed semester's unfinished clearance continues
        requirement = p.requirement(clearance, K.CLASS_ADVISER)
        self.assertEqual(requirement.signatory_id, replacement.pk)
        with p.f.admin_scope():
            close(w.admin, p.f.semester_id, archive=True)
        audits = AcademicConfigurationAuditLog.objects.filter(action="academic.section.update").count()
        change_adviser(p, "1-A", w.instructor2)  # the section changes, but Archived records are never transferred
        self.assertEqual(AcademicConfigurationAuditLog.objects.filter(action="academic.section.update").count(),
                         audits + 1)
        self.assertEqual(ClassAdviserChange.objects.count(), 1)  # only the Closed-semester transfer moved work
        self.assertEqual(RequirementAssignmentChange.objects.filter(adviser_change__isnull=False).count(), 1)
        requirement.refresh_from_db()
        self.assertEqual(requirement.signatory_id, replacement.pk)
        self.conflict("period_archived", p.decide, replacement, "Instructor", p.pending(clearance, K.CLASS_ADVISER).pk)

    def test_framework_administration_change_uses_the_same_audited_transfer(self):
        p, w = self.p, self.p.w
        replacement = p.person("P3-ADV5", "Faye", "Framework")
        clearance = self.settle_and_request()
        root = Account.objects.create_superuser(school_id="P3-ROOT", email="root@example.invalid",
                                                password="Framework-Owner!1258")
        section = self.section()
        section.adviser = replacement
        request = RequestFactory().post("/admin/")
        request.user = root
        with transaction.atomic():
            django_admin.site._registry[Section].save_model(request, section, SimpleNamespace(changed_data=["adviser"]),
                                                            True)
        change = ClassAdviserChange.objects.get()
        self.assertEqual((change.previous_adviser_id, change.new_adviser_id, change.changed_by_id, change.changed_role_id),
                         (w.instructor2.pk, replacement.pk, root.pk, None))
        self.assertEqual(p.requirement(clearance, K.CLASS_ADVISER).signatory_id, replacement.pk)

    def test_service_guards_conflicts_no_change_and_duplicates(self):
        p, w = self.p, self.p.w
        clearance = self.settle_and_request()
        section_id = self.section().pk
        with transaction.atomic():
            self.assertEqual(services.transfer_class_adviser_requirements(
                section_id=section_id, previous_adviser_id=w.instructor2.pk, new_adviser_id=w.instructor2.pk,
                changed_by_id=w.admin.pk), (None, 0))
            # A replacement who is the clearance's own Student never signs it: the requirement becomes vacant.
            change, moved = services.transfer_class_adviser_requirements(
                section_id=section_id, previous_adviser_id=w.instructor2.pk, new_adviser_id=w.student.pk,
                changed_by_id=w.admin.pk)
        self.assertEqual(moved, 1)
        self.assertIsNone(p.requirement(clearance, K.CLASS_ADVISER).signatory_id)
        transfer = RequirementAssignmentChange.objects.get(adviser_change=change)
        with self.assertRaises(IntegrityError), transaction.atomic():  # one transfer per requirement and change
            RequirementAssignmentChange.objects.create(requirement=transfer.requirement, adviser_change=change)
        with self.assertRaises(IntegrityError), transaction.atomic():  # an appointment OR an adviser change
            RequirementAssignmentChange.objects.create(requirement=transfer.requirement, adviser_change=change,
                                                       new_appointment=transfer.requirement.clearance.requirements
                                                       .exclude(appointment=None).first().appointment)
        with self.assertRaises(IntegrityError), transaction.atomic():  # previous and new adviser must differ
            ClassAdviserChange.objects.create(section_id=section_id, previous_adviser=w.instructor2,
                                              new_adviser=w.instructor2, changed_by=w.admin)


# ---- 2b. Class Adviser reassignment under concurrency -------------------------------------------------------------

@override_settings(**P3)
class ClassAdviserConcurrencyTests(TransactionTestCase):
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

    def test_adviser_changes_race_decisions_requests_and_each_other(self):
        p = Phase3World()
        w = p.w
        replacement = p.person("P3-RACE-1", "Rafa", "Race")
        other = p.person("P3-RACE-2", "Rita", "Race")
        for account in (w.instructor2, replacement, other):
            add_signature(account)
        section_id = p.f.cat["sections"]["1-A"]
        clearance = p.enroll(w.student)
        p.pay(w.student, "300.00", "P3-RACE-A")
        p.request(w.student, clearance)
        request = p.pending(clearance, K.CLASS_ADVISER)
        requirement = p.requirement(clearance, K.CLASS_ADVISER)

        def to(account):
            def change():
                section = Section.objects.get(pk=section_id)
                with p.f.admin_scope():
                    return configuration.update_section(
                        actor=w.admin, section_id=section_id, year_level=section.year_level,
                        section_letter=section.section_letter, expected_version=version,
                        adviser_account_id=account.pk)
            version = Section.objects.get(pk=section_id).version
            return change

        def approve():
            with p.scope(w.instructor2, "Instructor"):
                return reviews.decide(actor=w.instructor2, request_id=request.pk, decision="approve", confirmed=True)

        # 1. The previous adviser's approval against the replacement: exactly one serial outcome.
        decision, change = self.race(approve, to(replacement))
        self.assertEqual(change[0], "ok", change)
        requirement.refresh_from_db()
        signoffs = list(RequirementSignoff.objects.filter(requirement=requirement))
        transfers = list(RequirementAssignmentChange.objects.filter(requirement=requirement))
        if decision[0] == "ok":  # approved first: the completed approval stays, nothing to transfer
            self.assertEqual(([s.signer_id for s in signoffs], requirement.status, requirement.signatory_id, transfers),
                             ([w.instructor2.pk], "Signed", w.instructor2.pk, []))
        else:  # transferred first: the previous adviser cannot approve it
            self.assertTrue(isinstance(decision[1], ClearanceNotFound)
                            or (isinstance(decision[1], ClearanceConflict) and decision[1].reason == "assignment_changed"),
                            decision)
            self.assertEqual((signoffs, requirement.status, requirement.signatory_id),
                             ([], "Pending", replacement.pk))
            self.assertEqual([(t.new_signatory_id, t.request_id) for t in transfers], [(replacement.pk, request.pk)])
        self.assertEqual(ClearanceRequest.objects.filter(requirement=requirement).count(), 1)

        # 2. Two School Admin changes from the same version: one wins, the other is refused as stale.
        changes = ClassAdviserChange.objects.count()
        audits = AcademicConfigurationAuditLog.objects.filter(action="academic.section.update").count()
        results = self.race(to(other), to(w.instructor2))
        self.assertEqual(sorted(r[0] for r in results), ["error", "ok"], results)
        error = next(r[1] for r in results if r[0] == "error")
        self.assertEqual((type(error), error.reason), (ConfigurationConflict, "stale_version"))
        self.assertEqual(AcademicConfigurationAuditLog.objects.filter(action="academic.section.update").count(),
                         audits + 1)
        self.assertLessEqual(ClassAdviserChange.objects.count(), changes + 1)
        requirement.refresh_from_db()
        if requirement.status == "Pending":  # the winner received the unfinished requirement exactly once
            self.assertEqual(requirement.signatory_id, Section.objects.get(pk=section_id).adviser_id)
        self.assertTrue(all(c.requirement_transfers.exists() for c in ClassAdviserChange.objects.all()))

        # 3. A Student's request against an adviser change: one Pending request, owned by the current adviser.
        s4 = new_student(p, "P3-RACE-S4", "Gil", "Race")
        late = p.enroll(s4)
        p.pay(s4, "300.00", "P3-RACE-B")
        current = Section.objects.get(pk=section_id).adviser
        target = replacement if current.pk != replacement.pk else other

        def submit():
            with p.scope(s4, "Student"):
                return own.request_clearance(actor=s4, clearance_id=late.pk)

        submitted, changed = self.race(submit, to(target))
        self.assertEqual((submitted[0], changed[0]), ("ok", "ok"), (submitted, changed))
        adviser_requirement = p.requirement(late, K.CLASS_ADVISER)
        self.assertEqual(adviser_requirement.signatory_id, Section.objects.get(pk=section_id).adviser_id)
        pending = ClearanceRequest.objects.filter(requirement=adviser_requirement)
        self.assertEqual(pending.count(), 1)
        moved = RequirementAssignmentChange.objects.filter(requirement=adviser_requirement).get()  # one transfer
        if moved.request_id is not None:  # requested first: the same request moved with the requirement
            self.assertEqual((moved.request_id, pending.get().signatory_id), (pending.get().pk, current.pk))
        else:  # changed first: the request went to the new adviser directly
            self.assertEqual(pending.get().signatory_id, target.pk)
        self.assertEqual(moved.new_signatory_id, target.pk)

    def test_transfer_runs_only_inside_the_section_change_transaction(self):
        p = Phase3World()
        w = p.w
        with self.assertRaises(RuntimeError):
            services.transfer_class_adviser_requirements(
                section_id=p.f.cat["sections"]["1-A"], previous_adviser_id=w.instructor2.pk,
                new_adviser_id=w.instructor.pk, changed_by_id=w.admin.pk)
        self.assertFalse(ClassAdviserChange.objects.exists())


# ---- 3. Historical clearance integrity --------------------------------------------------------------------------

class HistoricalDocumentTests(Phase3TestCase):
    def rendered(self, clearance):
        """What the Student's browser renders both copies, the PDF and the print from, plus every bound image."""
        p, w = self.p, self.p.w
        with p.scope(w.student, "Student"):
            document = own.document(actor=w.student, clearance_id=clearance.pk)
            detail = own.my_clearance(actor=w.student, clearance_id=clearance.pk)["clearance"]
            ids = [line["signoff_id"] for line in document["subjects"] + document["left"] + document["right"]]
            images = {i: own.document_signature(actor=w.student, clearance_id=clearance.pk, signoff_id=i) for i in ids}
        rows = [(r["requirement_id"], r["kind"], r["state"], r["signatory"], r["subject"]) for r in detail["requirements"]]
        return document, detail["student"], rows, images

    def test_completion_captures_the_printed_identity_once(self):
        p, w = self.p, self.p.w
        clearance = complete_clearance(p)
        snapshot = ClearanceDocumentSnapshot.objects.get(clearance=clearance)
        self.assertEqual((snapshot.source, snapshot.student_name, snapshot.ctug_id, snapshot.course_year_section,
                          snapshot.printed_names),
                         ("completion", "DELA CRUZ, MARIA", w.student.school_id, "BSIT - 1A", {}))
        document, student, _rows, images = self.rendered(clearance)
        self.assertEqual(document["record"]["source"], "completion")
        self.assertEqual(student, {"name": "DELA CRUZ, MARIA", "ctug_id": w.student.school_id,
                                   "course_year_section": "BSIT - 1A"})
        self.assertEqual(len(images), 8)  # two subjects and six signatory blocks, each with its bound version
        self.assertEqual(ClearanceDocumentSnapshot.objects.count(), 1)

    def test_in_progress_document_follows_current_records_until_completion(self):
        p, w = self.p, self.p.w
        clearance = p.enroll(w.student)
        UserProfile.objects.filter(account=w.student).update(first_name="Mariel")
        with p.scope(w.student, "Student"):
            document = own.document(actor=w.student, clearance_id=clearance.pk)
        self.assertEqual((document["student"]["name"], document["record"], document["downloadable"]),
                         ("DELA CRUZ, MARIEL", None, False))
        self.assertFalse(ClearanceDocumentSnapshot.objects.exists())

    def test_completed_document_is_unchanged_by_every_later_change(self):
        p, w, f = self.p, self.p.w, self.p.f
        clearance = complete_clearance(p, legacy_lab=True)
        lab_requirement = p.requirement(clearance, K.COMPUTER_LAB)
        self.assertEqual(ClearanceDocumentSnapshot.objects.get(clearance=clearance).printed_names,
                         {str(lab_requirement.pk): "Lara Labrador"})  # the one line without a stored signer name
        original_id = w.student.school_id
        before = self.rendered(clearance)
        signoffs = list(RequirementSignoff.objects.filter(requirement__clearance=clearance).order_by("pk").values())
        replacement = p.person("P3-HIST-ADV", "Hana", "Later")

        # Student name and CTU-G ID.
        UserProfile.objects.filter(account=w.student).update(first_name="Mariel", middle_name="Q", last_name="Reyes")
        Account.objects.filter(pk=w.student.pk).update(school_id="P3-RENUMBERED")
        # Course, year and section: Academic Configuration keeps referenced identities, and even a course code changed
        # outside it (the course guard does not count participations) leaves the completed document unchanged.
        section = Section.objects.get(pk=f.cat["sections"]["1-A"])
        subject = Subject.objects.get(code="IT 101")
        with f.admin_scope():
            with self.assertRaises(ConfigurationConflict) as refused:
                configuration.update_section(actor=w.admin, section_id=section.pk, year_level=2, section_letter="C",
                                             expected_version=section.version)
            self.assertEqual(refused.exception.reason, "in_use")
            # Subject code and description: locked once a class uses them.
            with self.assertRaises(ConfigurationConflict) as refused:
                configuration.update_subject(actor=w.admin, subject_id=subject.pk, expected_version=subject.version,
                                             code="IT 101X", title="Renamed subject")
            self.assertEqual(refused.exception.reason, "in_use")
        Course.objects.filter(pk=section.course_id).update(code="BSINFOTECH")
        # Instructor and other signatory names.
        UserProfile.objects.filter(account__in=[w.instructor, w.instructor2, p.lab, p.chair, f.treasurer]).update(
            first_name="Changed")
        # Signatory assignments: departmental appointments and the class section's adviser.
        p.assign(Position.COMPUTER_LAB, replacement)
        p.assign(Position.DEPARTMENT_CHAIRPERSON, replacement)
        change_adviser(p, "1-A", replacement)
        # Signature versions: every signer replaces their signature.
        for account in (w.student, f.treasurer, w.instructor, w.instructor2, p.lab, p.chair):
            add_signature(account, width=330)

        after = self.rendered(clearance)
        self.assertEqual(after[0], before[0])  # the document payload: both copies, the PDF and the print
        self.assertEqual(after[1:], before[1:])  # the Cleared header, requirement rows and bound signature images
        self.assertEqual(list(RequirementSignoff.objects.filter(requirement__clearance=clearance).order_by("pk")
                              .values()), signoffs)
        self.assertFalse(RequirementAssignmentChange.objects.filter(requirement__clearance=clearance).exists())
        self.assertEqual(after[0]["student"], {"name": "DELA CRUZ, MARIA", "course_year_section": "BSIT - 1A",
                                               "id_number": original_id})
        lab_line = next(b for b in after[0]["left"] if b["kind"] == K.COMPUTER_LAB)
        self.assertEqual(lab_line["name"], "Lara Labrador")
