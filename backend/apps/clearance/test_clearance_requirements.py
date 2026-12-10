"""CL-02 integration and populated upgrade checks on disposable MySQL."""

import importlib
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models.deletion import ProtectedError
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from apps.academic import configuration, onboarding
from apps.academic.models import Section
from apps.academic.test_student_onboarding import ONBOARD, build_catalogue, open_semester, regular_steps, submission
from apps.academic.test_wf1101_http import post
from apps.academic.test_wf1101_periods import close
from apps.access_control.models import AccessAuditLog, AccountPermission, AccountRole, RolePermission
from apps.access_control.ordinary_role_runtime import DECISION_ACTION
from apps.accounts.active_role_context import bind_role_scope
from apps.finance.models import FeeObligation
from apps.signatures import services as signatures, signing
from apps.signatures.models import Signature
from apps.signatures.test_mt04_migrations import migrate_latest
from apps.signatures.test_mt04_signatures import SIGN, SignatureWorld, data_url, make_png

from . import appointments
from .models import ClearanceRequirement, DepartmentalAppointment, DepartmentalPosition as Position
from .models import RequirementAssignmentChange, RequirementKind as Kind, RequirementSignoff, SemesterClearance
from .services import clearance_summary
from .test_departmental_appointments import ENABLED, ROOT, TECHNICAL, client_for, provision_test_permission
from .test_support import (
    LEGACY_CLEARANCE_FIELDS, LEGACY_REQUIREMENT_FIELDS, LEGACY_SIGNOFF_FIELDS, use_legacy_requirements,
)


CONFIG = ONBOARD | ENABLED | SIGN | {"WORKSPACE_CLEARANCE_SIGNING_ENABLED": True}
BASELINE = [("clearance", "0003_departmental_appointments")]
RECONCILIATION = importlib.import_module("apps.clearance.migrations.0005_reconcile_legacy_final_requirements")


class ClearanceWorld:
    def __init__(self, *, seven=False):
        self.signature_world = SignatureWorld()
        self.w = self.signature_world.w
        with self.admin_scope():
            self.catalogue = build_catalogue(self.w, seven_first_term_subjects=seven)
            self.semester_id = open_semester(self.w, self.catalogue)["semester_id"]
        self.actor = self.w.account("CL02-TECH", "Instructor", "Admin", TECHNICAL)
        self.permission = provision_test_permission(self.w)

    def finish(self, student, *, semester_id=None):
        with bind_role_scope(student.pk, self.w.roles["Student"].pk):
            regular_steps(student, self.catalogue)
            reviewed = submission(student)
            result = onboarding.finalize(actor=student, **reviewed)
        if result["outcome"] != "completed":
            raise AssertionError(result["outcome"])
        return SemesterClearance.objects.get(student=student, semester_id=semester_id or self.semester_id), reviewed

    def admin_scope(self):
        return bind_role_scope(self.w.admin.pk, self.w.roles["Admin"].pk)

    def close(self, *, archive=False):
        with self.admin_scope():
            close(self.w.admin, self.semester_id, archive=archive)

    def assign(self, position, account, *, expected=None, semester_id=None):
        with bind_role_scope(self.actor.pk, self.w.roles[TECHNICAL].pk):
            appointments.assign(actor=self.actor, semester_id=semester_id or self.semester_id, position=position.value,
                                account_id=account.pk, expected_appointment_id=expected)

    def treasurer(self, school_id):
        account = self.w.account(school_id, "Student")
        link = AccountRole.objects.create(account=account, role=self.w.roles["Treasurer"], assigned_by=self.actor)
        AccessAuditLog.objects.create(action=DECISION_ACTION, actor_account=self.actor, target_account=account,
                                      role=self.w.roles["Treasurer"], reason="assignment_change",
                                      new_value={"account_id": account.pk, "account_role_id": link.pk})
        return account


def historical_signoff(requirement, signer, role, *, signoff_model=RequirementSignoff):
    with bind_role_scope(signer.pk, role.pk):
        signature = signatures.save(actor=signer, image=data_url(make_png()), source="drawn", expected_current_id=None)
    stored = Signature.objects.get(pk=signature["signature_id"])
    return signoff_model.objects.create(requirement_id=requirement.pk, signer_id=signer.pk, acting_role_id=role.pk,
                                        signature_id=stored.pk, signature_sha256=stored.sha256, decision="approved",
                                        signed_at=timezone.now())


@override_settings(**CONFIG)
class ClearanceRequirementTests(TestCase):
    def setUp(self):
        cache.clear()

    @patch("apps.access_control.ordinary_role_runtime.decisions_enabled", return_value=True)
    def test_seven_offerings_create_thirteen_requirements_from_authoritative_sources(self, _policy):
        f = ClearanceWorld(seven=True)
        w = f.w
        section = Section.objects.get(pk=f.catalogue["sections"]["1-A"])
        with f.admin_scope():
            configuration.update_section(actor=w.admin, section_id=section.pk, year_level=1, section_letter="A",
                                         expected_version=section.version, adviser_account_id=w.instructor2.pk)
        treasurer = f.treasurer("CL02-T1")
        other = f.treasurer("CL02-T2")
        f.assign(Position.DEFAULT_TREASURER, treasurer)
        f.assign(Position.COMPUTER_LAB, w.instructor)
        f.assign(Position.ORGANIZATION_ADVISER, w.instructor)
        with bind_role_scope(f.actor.pk, w.roles[TECHNICAL].pk):
            candidates = appointments.search(actor=f.actor, semester_id=f.semester_id,
                                             position=Position.DEFAULT_TREASURER.value, query="CL02-T")
        self.assertEqual({row["account_id"] for row in candidates["results"]}, {treasurer.pk, other.pk})

        clearance, reviewed = f.finish(w.student)
        rows = {row.requirement_key: row for row in clearance.requirements.all()}
        self.assertEqual(len(rows), 13)
        enrolled = set(clearance.participation.subjects.values_list("subject_id", "offering_id", "instructor_id"))
        self.assertEqual(len(enrolled), 7)
        self.assertEqual({(r.subject_id, r.offering_id, r.signatory_id) for r in rows.values() if r.kind == Kind.SUBJECT_INSTRUCTOR},
                         enrolled)
        self.assertEqual(rows[Kind.CLASS_ADVISER].signatory_id, w.instructor2.pk)
        self.assertEqual(rows[Kind.STUDENT_SIGNATURE].signatory_id, w.student.pk)
        lab, adviser = rows[Kind.COMPUTER_LAB], rows[Kind.ORGANIZATION_ADVISER]
        self.assertEqual((lab.signatory_id, adviser.signatory_id), (w.instructor.pk, w.instructor.pk))
        self.assertNotEqual(lab.appointment_id, adviser.appointment_id)
        self.assertEqual({r.kind for r in rows.values() if r.signatory_id is None},
                         {Kind.DEPARTMENT_CHAIRPERSON, Kind.TREASURER_FEE})
        summary = clearance_summary(clearance)
        self.assertEqual(summary["pending_count"], 13)
        self.assertEqual({r["kind"] for r in summary["requirements"] if r["unresolved"]},
                         {Kind.DEPARTMENT_CHAIRPERSON, Kind.TREASURER_FEE})
        original_fee = FeeObligation.objects.values().get()
        self.assertEqual(original_fee["amount"], Decimal("1500.00"))
        with bind_role_scope(w.student.pk, w.roles["Student"].pk):
            self.assertEqual(onboarding.finalize(actor=w.student, **reviewed)["outcome"], "completed")
        self.assertEqual(set(clearance.requirements.values_list("pk", flat=True)), {row.pk for row in rows.values()})
        self.assertEqual(FeeObligation.objects.values().get(), original_fee)
        with bind_role_scope(w.instructor.pk, w.roles["Instructor"].pk), self.assertRaises(signing.SigningRefused) as denied:
            signing.sign_requirement(actor=w.instructor, requirement_id=lab.pk, confirmed=True)
        self.assertEqual(denied.exception.reason, "not_authorized")
        self.assertFalse(RequirementSignoff.objects.exists())

    def test_closed_recovery_preserves_completed_signature_and_enforces_scope(self):
        f = ClearanceWorld()
        w = f.w
        f.assign(Position.COMPUTER_LAB, w.instructor)
        f.assign(Position.ORGANIZATION_ADVISER, w.instructor)
        first, _ = f.finish(w.student)
        second, _ = f.finish(w.student2)
        self.assertEqual(first.requirements.count(), 8)
        self.assertIsNone(first.requirements.get(kind=Kind.CLASS_ADVISER).signatory_id)
        old = DepartmentalAppointment.objects.get(position=Position.COMPUTER_LAB)
        signed = first.requirements.get(kind=Kind.COMPUTER_LAB)
        evidence = historical_signoff(signed, w.instructor, w.roles["Instructor"])
        ClearanceRequirement.objects.filter(pk=signed.pk).update(status="Signed", signed_at=evidence.signed_at)
        saved_evidence = RequirementSignoff.objects.values().get(pk=evidence.pk)
        saved_requirement = ClearanceRequirement.objects.values().get(pk=signed.pk)
        fee_rows = list(FeeObligation.objects.values().order_by("pk"))
        f.close()

        client = client_for(f.actor, w.roles[TECHNICAL])
        endpoint = f"{ROOT}{f.semester_id}/"
        body = {"position": Position.COMPUTER_LAB.value, "account_id": w.instructor2.pk,
                "expected_appointment_id": old.pk}
        config = client.get(endpoint).json()
        self.assertFalse(config["editable"])
        self.assertNotIn(Position.DEFAULT_TREASURER, config["recoverable_positions"])
        self.assertIn(Position.COMPUTER_LAB, config["recoverable_positions"])
        self.assertEqual(post(client, endpoint + "assign/", body).status_code, 409)
        other_role = client_for(f.actor, w.roles["Admin"])
        self.assertEqual(post(other_role, endpoint + "recover-pending/", body).status_code, 403)
        deny = AccountPermission.objects.create(account=f.actor, permission=f.permission, effect="Deny")
        self.assertEqual(post(client, endpoint + "recover-pending/", body).status_code, 403)
        deny.delete()
        self.assertEqual(post(client, endpoint + "recover-pending/",
                              dict(body, expected_appointment_id=None)).json()["error"]["reason"], "state_changed")
        self.assertEqual(post(client, endpoint + "recover-pending/",
                              dict(body, position=Position.DEFAULT_TREASURER, expected_appointment_id=None,
                                   account_id=f.treasurer("CL02-CLOSED-T").pk)).status_code, 409)
        recovered = post(client, endpoint + "recover-pending/", body)
        self.assertEqual(recovered.status_code, 200, recovered.content)
        transferred = second.requirements.get(kind=Kind.COMPUTER_LAB)
        change = RequirementAssignmentChange.objects.select_related("new_appointment").get(requirement=transferred)
        self.assertEqual((change.previous_appointment_id, change.previous_signatory_id, change.new_signatory_id,
                          transferred.signatory_id), (old.pk, w.instructor.pk, w.instructor2.pk, w.instructor2.pk))
        old.refresh_from_db()
        source = change.new_appointment
        self.assertEqual((source.pk, source.appointed_by_id, source.appointed_role_id, source.appointed_at),
                         (transferred.appointment_id, f.actor.pk, w.roles[TECHNICAL].pk, old.ended_at))
        self.assertEqual(second.requirements.get(kind=Kind.ORGANIZATION_ADVISER).signatory_id, w.instructor.pk)
        self.assertEqual(RequirementSignoff.objects.values().get(pk=evidence.pk), saved_evidence)
        self.assertEqual(ClearanceRequirement.objects.values().get(pk=signed.pk), saved_requirement)
        self.assertEqual(list(FeeObligation.objects.values().order_by("pk")), fee_rows)
        with self.assertRaises(ProtectedError):
            transferred.delete()
        f.close(archive=True)
        response = post(client, endpoint + "recover-pending/",
                        dict(body, account_id=w.instructor.pk, expected_appointment_id=source.pk))
        self.assertEqual(response.json()["error"]["reason"], "period_closed")
        self.assertEqual(client.get(endpoint).json()["recoverable_positions"], [])

    def test_signoff_key_allows_retained_evidence_and_only_one_current_record(self):
        f = ClearanceWorld()
        clearance, _ = f.finish(f.w.student)
        row = clearance.requirements.filter(kind=Kind.SUBJECT_INSTRUCTOR).first()
        signed = historical_signoff(row, f.w.instructor, f.w.roles["Instructor"])
        attrs = {name: getattr(signed, name) for name in LEGACY_SIGNOFF_FIELDS if name != "signoff_id"}
        with self.assertRaises(IntegrityError), transaction.atomic():
            RequirementSignoff.objects.create(**attrs)
        with self.assertRaises(IntegrityError), transaction.atomic():
            RequirementSignoff.objects.create(**attrs, current_slot=2)
        RequirementSignoff.objects.create(**attrs, current_slot=None)
        RequirementSignoff.objects.create(**attrs, current_slot=None)
        self.assertEqual(row.signoffs.filter(current_slot=1).get().pk, signed.pk)
        self.assertEqual(row.signoffs.filter(current_slot__isnull=True).count(), 2)

    def test_copy_and_closed_recovery_keep_clearance_assignments_in_their_own_semesters(self):
        f = ClearanceWorld()
        w = f.w
        f.assign(Position.COMPUTER_LAB, w.instructor)
        old = DepartmentalAppointment.objects.get()
        completed, _ = f.finish(w.student)
        SemesterClearance.objects.filter(pk=completed.pk).update(status="Cleared", cleared_at=timezone.now())
        prior_pending, _ = f.finish(w.student2)
        f.close()
        with f.admin_scope():
            next_id = open_semester(w, f.catalogue, term=2)["semester_id"]
        next_clearance, _ = f.finish(w.student, semester_id=next_id)
        self.assertEqual(next_clearance.requirements.count(), 7)
        target = next_clearance.requirements.get(kind=Kind.COMPUTER_LAB)
        self.assertIsNone(target.signatory_id)

        with bind_role_scope(f.actor.pk, w.roles[TECHNICAL].pk):
            appointments.copy_previous(actor=f.actor, semester_id=next_id, source_semester_id=f.semester_id,
                                       expected_appointment_ids=[old.pk])
            appointments.assign(actor=f.actor, semester_id=f.semester_id, position=Position.COMPUTER_LAB.value,
                                account_id=w.instructor2.pk, expected_appointment_id=old.pk, recovery=True)
        target.refresh_from_db()
        change = target.assignment_changes.select_related("new_appointment").get()
        self.assertEqual((change.previous_appointment_id, change.new_appointment.copied_from_id,
                          change.new_appointment.semester_id, target.signatory_id),
                         (None, old.pk, next_id, w.instructor.pk))
        prior = prior_pending.requirements.get(kind=Kind.COMPUTER_LAB)
        self.assertEqual(prior.signatory_id, w.instructor2.pk)
        self.assertEqual(completed.requirements.get(kind=Kind.COMPUTER_LAB).appointment_id, old.pk)


@override_settings(**CONFIG)
class LegacyClearanceMigrationTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(migrate_latest)
        self.fixture = ClearanceWorld()

    @staticmethod
    def move_to_baseline():
        use_legacy_requirements()
        executor = MigrationExecutor(connection)
        executor.migrate(BASELINE)
        return executor.loader.project_state(BASELINE).apps

    def test_populated_closed_upgrade_retains_legacy_evidence_and_reconciles_only_safe_records(self):
        f = self.fixture
        w = f.w
        f.assign(Position.DEPARTMENT_CHAIRPERSON, w.instructor2)
        unsigned, _ = f.finish(w.student)
        approved, _ = f.finish(w.student2)
        completed, _ = f.finish(w.account("CL02-PAST-COMPLETE", "Student"))
        malformed, _ = f.finish(w.account("CL02-PAST-CONFLICT", "Student"))
        now = timezone.now()
        SemesterClearance.objects.filter(pk=completed.pk).update(status="Cleared", cleared_at=now)
        f.close()
        old_apps = self.move_to_baseline()
        old_req = old_apps.get_model("clearance", "ClearanceRequirement")
        old_signoff = old_apps.get_model("clearance", "RequirementSignoff")
        kind = Kind.SCHOOL_ADMIN_FINAL
        old_final = old_req.objects.create(clearance_id=unsigned.pk, kind=kind, requirement_key=kind)
        known_approval = old_req.objects.create(clearance_id=approved.pk, kind=kind, requirement_key=kind,
                                               status="Signed", signed_at=now)
        old_req.objects.create(clearance_id=completed.pk, kind=kind, requirement_key=kind,
                               status="Signed", signed_at=now)
        conflict = old_req.objects.create(clearance_id=malformed.pk, kind=kind, requirement_key="noncanonical")
        RolePermission.objects.create(role=w.roles["Admin"], permission=f.signature_world.manage)
        evidence = historical_signoff(known_approval, w.admin, w.roles["Admin"], signoff_model=old_signoff)
        recorded = list(old_signoff.objects.values(*LEGACY_SIGNOFF_FIELDS))
        tracked = list(old_req.objects.exclude(pk=old_final.pk).order_by("pk").values(*LEGACY_REQUIREMENT_FIELDS))
        clearances = list(SemesterClearance.objects.order_by("pk").values(*LEGACY_CLEARANCE_FIELDS))
        fees = list(FeeObligation.objects.order_by("pk").values())

        migrate_latest()

        self.assertEqual(list(RequirementSignoff.objects.values(*LEGACY_SIGNOFF_FIELDS)), recorded)
        self.assertEqual(RequirementSignoff.objects.get(pk=evidence.pk).current_slot, 1)
        self.assertEqual(list(ClearanceRequirement.objects.filter(pk__in=[r["requirement_id"] for r in tracked])
                              .order_by("pk").values(*LEGACY_REQUIREMENT_FIELDS)), tracked)
        self.assertEqual(list(SemesterClearance.objects.order_by("pk").values(*LEGACY_CLEARANCE_FIELDS)), clearances)
        self.assertFalse(SemesterClearance.objects.filter(final_signoff__isnull=False).exists())  # never inferred
        self.assertEqual(list(FeeObligation.objects.order_by("pk").values()), fees)
        old = ClearanceRequirement.objects.get(pk=old_final.pk)
        chair = old.superseded_by
        self.assertEqual((old.status, chair.kind, chair.status, chair.signatory_id),
                         ("Superseded", Kind.DEPARTMENT_CHAIRPERSON, "Pending", w.instructor2.pk))
        self.assertIsNotNone(old.superseded_at)
        self.assertFalse(chair.signoffs.exists())
        self.assertEqual(clearance_summary(unsigned)["pending_count"], 8)
        self.assertTrue(clearance_summary(approved)["reconciliation_required"])
        completed.refresh_from_db()
        self.assertFalse(clearance_summary(completed)["reconciliation_required"])
        self.assertEqual(ClearanceRequirement.objects.get(pk=conflict.pk).status, "Pending")
        self.assertTrue(clearance_summary(malformed)["reconciliation_required"])
        with self.assertRaises(RECONCILIATION.ReconciliationRollbackRefused):
            MigrationExecutor(connection).migrate(BASELINE)
        self.assertTrue(ClearanceRequirement.objects.filter(pk=chair.pk).exists())

    def test_archived_unsigned_requirement_is_unchanged(self):
        f = self.fixture
        clearance, _ = f.finish(f.w.student)
        f.close()
        f.close(archive=True)
        old_apps = self.move_to_baseline()
        old_req = old_apps.get_model("clearance", "ClearanceRequirement")
        old_final = old_req.objects.create(clearance_id=clearance.pk, kind=Kind.SCHOOL_ADMIN_FINAL,
                                           requirement_key=Kind.SCHOOL_ADMIN_FINAL)
        before = list(old_req.objects.order_by("pk").values(*LEGACY_REQUIREMENT_FIELDS))
        migrate_latest()
        self.assertEqual(list(ClearanceRequirement.objects.order_by("pk").values(*LEGACY_REQUIREMENT_FIELDS)), before)
        self.assertEqual(ClearanceRequirement.objects.get(pk=old_final.pk).status, "Pending")
        self.assertFalse(clearance_summary(clearance)["reconciliation_required"])
