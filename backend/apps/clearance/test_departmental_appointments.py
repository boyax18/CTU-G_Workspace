"""CL-01 service, HTTP authorization, concurrency and upgrade tests on disposable MySQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from unittest.mock import patch

from django.core.cache import cache
from django.db import IntegrityError, connection, connections, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models.deletion import ProtectedError
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from apps.academic import services as academic
from apps.academic.models import Semester, SemesterParticipation
from apps.academic.test_academic_configuration import ConfigWorld
from apps.academic.test_student_onboarding import ONBOARD, finalize, open_semester, regular_steps
from apps.academic.test_wf1101_http import ROLE_CONTEXT, post, signed_in
from apps.access_control.catalogue.canonical import canonical_configuration
from apps.access_control.models import AccessAuditLog, AccountPermission, AccountRole, Permission, RolePermission
from apps.access_control.ordinary_role_runtime import DECISION_ACTION, verified_ordinary_roles_for
from apps.accounts.active_role_context import SESSION_ROLE_KEY, bind_role_scope
from apps.accounts.models import UserProfile
from apps.finance.models import FeeObligation
from apps.signatures import services as signatures, signing
from apps.signatures.models import Signature
from apps.signatures.test_mt04_signatures import SignatureWorld, data_url, make_png

from . import appointments
from .models import ClearanceRequirement, DepartmentalAppointment, DepartmentalPosition as Position, RequirementKind, RequirementSignoff
from .test_support import LEGACY_REQUIREMENT_FIELDS, LEGACY_SIGNOFF_FIELDS, use_legacy_requirements

ROOT = "/api/v1/clearance/signatory-configuration/"
TECHNICAL = "Technical Super Admin"
ENABLED = dict(ROLE_CONTEXT, WORKSPACE_DEPARTMENTAL_APPOINTMENTS_ENABLED=True,
               WORKSPACE_ORDINARY_APPOINTMENT_RUNTIME_ENFORCEMENT_ENABLED=True)


def client_for(account, role):
    client = signed_in(account)
    session = client.session
    session[SESSION_ROLE_KEY] = role.pk
    session.save()
    return client


def provision_test_permission(world):
    """Use the real canonical definition and its existing Admin binding in the isolated database."""
    code = appointments.MANAGE_CODE
    canonical = canonical_configuration()
    definition = next(p for p in canonical["permissions"] if p["permission_code"] == code)
    assert [b["role_name"] for b in canonical["role_permissions"] if b["permission_code"] == code] == ["Admin"]
    permission = Permission.objects.create(service=world.clearance, **{
        key: definition[key] for key in ("permission_code", "permission_name", "module_name", "action_name", "description")
    })
    RolePermission.objects.create(role=world.roles["Admin"], permission=permission)
    return permission


class AppointmentWorld(ConfigWorld):
    def __init__(self):
        super().__init__()
        self.technical = self.account("CL01-TECH", "Instructor", "Admin", TECHNICAL)
        self.manage = provision_test_permission(self)
        with bind_role_scope(self.admin.pk, self.roles["Admin"].pk):
            year = academic.create_school_year(actor=self.admin, start_year=2026)
            next_year = academic.create_school_year(actor=self.admin, start_year=2027)
        self.first, self.second = [s["semester_id"] for s in year["semesters"]]
        self.next_year = next_year["semesters"][0]["semester_id"]

    def scope(self):
        return bind_role_scope(self.technical.pk, self.roles[TECHNICAL].pk)

    def treasurer(self, school_id, *, with_evidence=True):
        account = self.account(school_id, "Student")
        assignment = AccountRole.objects.create(account=account, role=self.roles["Treasurer"], assigned_by=self.technical)
        if with_evidence:
            AccessAuditLog.objects.create(action=DECISION_ACTION, actor_account=self.technical, target_account=account,
                                          role=self.roles["Treasurer"], reason="assignment_change",
                                          new_value={"account_id": account.pk, "account_role_id": assignment.pk})
        return account

    def assign(self, account, position=Position.COMPUTER_LAB, semester_id=None, expected=None):
        return appointments.assign(actor=self.technical, semester_id=semester_id or self.first, position=position.value,
                                   account_id=account.pk, expected_appointment_id=expected)


@override_settings(**ENABLED, WORKSPACE_ACADEMIC_PERIODS_ENABLED=True)
class AppointmentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = AppointmentWorld()

    def setUp(self):
        cache.clear()

    def test_default_off_context_and_deny_enforced_at_api_and_in_session(self):
        w = self.w
        technical = client_for(w.technical, w.roles[TECHNICAL])
        self.assertEqual(technical.get(ROOT).status_code, 200)
        self.assertTrue(technical.get("/api/v1/auth/session/").json()["can_configure_signatories"])
        for actor, role in ((w.admin, "Admin"), (w.technical, "Admin"), (w.technical, "Instructor"), (w.instructor, "Instructor")):
            with self.subTest(role=role, actor=actor.pk):
                client = client_for(actor, w.roles[role])
                self.assertEqual(client.get(ROOT).status_code, 403)
                self.assertNotIn("can_configure_signatories", client.get("/api/v1/auth/session/").json())
        with override_settings(WORKSPACE_DEPARTMENTAL_APPOINTMENTS_ENABLED=False):
            self.assertEqual(technical.get(ROOT).status_code, 503)
            self.assertNotIn("can_configure_signatories", technical.get("/api/v1/auth/session/").json())
        w.deny_code(w.technical, "academic.courses.manage")  # unrelated Deny stays scoped to that permission
        self.assertEqual(technical.get(ROOT).status_code, 200)
        AccountPermission.objects.create(account=w.technical, permission=w.manage, effect="Deny")
        self.assertEqual(technical.get(ROOT).status_code, 403)
        self.assertEqual(post(technical, f"{ROOT}{w.first}/assign/", {
            "position": Position.COMPUTER_LAB.value, "account_id": w.instructor.pk, "expected_appointment_id": None,
        }).status_code, 403)
        self.assertNotIn("can_configure_signatories", technical.get("/api/v1/auth/session/").json())

    def test_assignment_api_validates_and_records_replacement(self):
        w = self.w
        client = client_for(w.technical, w.roles[TECHNICAL])
        url = f"{ROOT}{w.first}/assign/"
        body = {"position": Position.COMPUTER_LAB.value, "account_id": w.instructor.pk, "expected_appointment_id": None}
        self.assertEqual(client.post(url, body, content_type="application/json").status_code, 403)
        self.assertEqual(post(client, url, dict(body, position="class_adviser")).status_code, 400)
        self.assertEqual(post(client, url, dict(body, account_id=True)).status_code, 400)
        self.assertEqual(client.get(f"{ROOT}2147483647/").status_code, 404)
        self.assertEqual(post(client, url, body).status_code, 200)
        original = DepartmentalAppointment.objects.get()
        self.assertEqual(post(client, url, body).json()["error"]["reason"], "state_changed")
        replaced = post(client, url, dict(body, account_id=w.instructor2.pk, expected_appointment_id=original.pk))
        self.assertEqual(replaced.status_code, 200, replaced.content)
        original.refresh_from_db()
        new = DepartmentalAppointment.objects.get(active_slot=1)
        self.assertEqual((original.account_id, original.ended_by_id, original.ended_role_id),
                         (w.instructor.pk, w.technical.pk, w.roles[TECHNICAL].pk))
        self.assertEqual((new.account_id, new.appointed_by_id, new.appointed_role_id),
                         (w.instructor2.pk, w.technical.pk, w.roles[TECHNICAL].pk))
        self.assertEqual(original.ended_at, new.appointed_at)
        self.assertEqual(client.get(f"{ROOT}{w.first}/history/").json()["total"], 2)
        self.assertTrue(all(slot["account"] is None for slot in client.get(f"{ROOT}{w.second}/").json()["positions"]))
        with self.assertRaises(ProtectedError):
            Semester.objects.get(pk=w.first).delete()
        with self.assertRaises(IntegrityError), transaction.atomic():
            DepartmentalAppointment.objects.create(semester_id=w.first, position=new.position, account=w.instructor,
                                                    appointed_by=w.technical, appointed_role=w.roles[TECHNICAL])

    def test_candidate_search_treats_punctuation_as_text_and_validates_query_fields(self):
        w = self.w
        client = client_for(w.technical, w.roles[TECHNICAL])
        candidate = UserProfile.objects.create(account=w.instructor, last_name="D'Angelo%_ & Sons")
        UserProfile.objects.create(account=w.instructor2, last_name="D'AngeloXY & Sons")
        url = f"{ROOT}{w.first}/candidates/"
        params = {"position": Position.COMPUTER_LAB.value, "q": candidate.last_name}

        response = client.get(url, params)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["account_id"] for row in response.json()["results"]], [w.instructor.pk])
        marker = "unused-regression-detail"
        for extra in ({"q": [candidate.last_name, marker]}, {"unknown": marker}):
            with self.subTest(extra=extra):
                response = client.get(url, params | extra)
                self.assertEqual(response.status_code, 400)
                self.assertNotIn(marker.encode(), response.content)
        self.assertFalse(DepartmentalAppointment.objects.exists())

    @patch("apps.access_control.ordinary_role_runtime.decisions_enabled", return_value=True)
    def test_eligible_accounts_multiple_treasurers_and_multiple_positions(self, _policy):
        w = self.w
        treasurer = w.treasurer("CL01-TREAS1")
        other = w.treasurer("CL01-TREAS2")
        unverified = w.treasurer("CL01-TREAS3", with_evidence=False)
        with w.scope():
            results = appointments.search(actor=w.technical, semester_id=w.first,
                                          position=Position.DEFAULT_TREASURER.value, query="CL01-TREAS")["results"]
            self.assertEqual({r["account_id"] for r in results}, {treasurer.pk, other.pk})
            for account, position in ((treasurer, Position.DEPARTMENT_CHAIRPERSON), (w.instructor, Position.DEFAULT_TREASURER),
                                      (unverified, Position.DEFAULT_TREASURER)):
                with self.assertRaisesMessage(appointments.AppointmentConflict, "appointment could not be changed") as caught:
                    w.assign(account, position)
                self.assertEqual(caught.exception.reason, "account_ineligible")
            before = list(AccountRole.objects.order_by("pk").values())
            w.assign(treasurer, Position.DEFAULT_TREASURER)
            w.assign(w.instructor, Position.COMPUTER_LAB)
            w.assign(w.instructor, Position.DEPARTMENT_CHAIRPERSON)
            self.assertEqual(list(AccountRole.objects.order_by("pk").values()), before)
        self.assertEqual(verified_ordinary_roles_for(other.pk), {"Treasurer"})
        self.assertEqual(DepartmentalAppointment.objects.filter(account=w.instructor).count(), 2)

    def test_copy_is_partitioned_and_revalidates_the_reviewed_selection(self):
        w = self.w
        with w.scope():
            w.assign(w.instructor)
            w.assign(w.instructor2, Position.DEPARTMENT_CHAIRPERSON)
            w.assign(w.instructor, Position.ORGANIZATION_ADVISER)
            w.assign(w.instructor, Position.ORGANIZATION_ADVISER, semester_id=w.second)
            client = client_for(w.technical, w.roles[TECHNICAL])
            previous = client.get(f"{ROOT}{w.second}/").json()["previous"]
            self.assertEqual(previous["semester"]["semester_id"], w.first)
            eligible_ids = [row["appointment_id"] for row in previous["positions"] if row["state"] == "available"]
            self.assertEqual(len(eligible_ids), 2)
            original = DepartmentalAppointment.objects.get(semester_id=w.second).pk
            AccountRole.objects.filter(account=w.instructor2, role=w.roles["Instructor"]).delete()
            body = {"source_semester_id": w.first, "expected_appointment_ids": eligible_ids}
            self.assertEqual(post(client, f"{ROOT}{w.second}/copy/", body).json()["error"]["reason"], "copy_changed")
            self.assertEqual(DepartmentalAppointment.objects.filter(semester_id=w.second).count(), 1)
            new_review = client.get(f"{ROOT}{w.second}/").json()["previous"]["positions"]
            self.assertEqual({row["state"] for row in new_review}, {"available", "ineligible", "occupied", "unassigned"})
            body["expected_appointment_ids"] = [row["appointment_id"] for row in new_review if row["state"] == "available"]
            self.assertEqual(post(client, f"{ROOT}{w.second}/copy/", body).status_code, 200)
            self.assertEqual(DepartmentalAppointment.objects.get(semester_id=w.second, copied_from=None).pk, original)
            copy = DepartmentalAppointment.objects.get(semester_id=w.second, position=Position.COMPUTER_LAB)
            self.assertEqual(copy.copied_from_id, body["expected_appointment_ids"][0])
            self.assertEqual(post(client, f"{ROOT}{w.second}/copy/", body).status_code, 409)
            self.assertEqual(DepartmentalAppointment.objects.filter(semester_id=w.next_year).count(), 0)

    def test_archived_and_closed_semesters_keep_history(self):
        w = self.w
        with w.scope():
            w.assign(w.instructor)
            stamp = timezone.now()
            period = Semester.objects.filter(pk=w.first)
            period.update(status="Closed", start_date=date(2026, 8, 1), end_date=date(2026, 12, 1),
                          activated_at=stamp, closed_at=stamp)
            for status in ("Closed", "Archived"):
                with self.subTest(status=status):
                    if status == "Archived":
                        period.update(status="Archived", archived_at=stamp)
                    config = appointments.configuration_for(actor=w.technical, semester_id=w.first)
                    self.assertFalse(config["editable"])
                    self.assertEqual(appointments.history(actor=w.technical, semester_id=w.first, page=1)["total"], 1)
                    with self.assertRaises(appointments.AppointmentConflict) as caught:
                        w.assign(w.instructor2)
                    self.assertEqual(caught.exception.reason, "period_closed")


@override_settings(**ENABLED, WORKSPACE_ACADEMIC_PERIODS_ENABLED=True)
class AppointmentConcurrencyTests(TransactionTestCase):
    def test_one_of_two_writers_can_fill_the_same_vacant_position(self):
        w = AppointmentWorld()
        barrier = Barrier(2)

        def assign(account):
            try:
                with w.scope():
                    barrier.wait(timeout=10)
                    w.assign(account)
                return "saved"
            except appointments.AppointmentConflict as exc:
                return exc.reason
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(assign, (w.instructor, w.instructor2), timeout=25))
        self.assertCountEqual(results, ["saved", "state_changed"])
        self.assertEqual(DepartmentalAppointment.objects.filter(semester_id=w.first, active_slot=1).count(), 1)


@override_settings(**ONBOARD, WORKSPACE_SIGNATURES_ENABLED=True, WORKSPACE_CLEARANCE_SIGNING_ENABLED=True)
class AppointmentUpgradeTests(TransactionTestCase):
    def test_additive_upgrade_and_replacement_keep_existing_signoff_and_finance_records(self):
        def migrate_latest():
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())

        self.addCleanup(migrate_latest)
        world = SignatureWorld(catalogue=True)
        w = world.w
        tech = w.account("CL01-TECH", "Instructor", "Admin", TECHNICAL)
        provision_test_permission(w)
        open_semester(w, world.cat)
        regular_steps(w.student, world.cat)
        finalize(w.student)
        use_legacy_requirements()
        requirement = ClearanceRequirement.objects.filter(kind=RequirementKind.SUBJECT_INSTRUCTOR).first()
        signature = signatures.save(actor=requirement.signatory, image=data_url(make_png()), source="drawn", expected_current_id=None)
        signing.sign_requirement(actor=requirement.signatory, requirement_id=requirement.pk, confirmed=True)
        tracked = {SemesterParticipation: (), FeeObligation: (), ClearanceRequirement: LEGACY_REQUIREMENT_FIELDS,
                   Signature: (), RequirementSignoff: LEGACY_SIGNOFF_FIELDS, AccountRole: ()}

        def snapshot():
            return [list(model.objects.order_by("pk").values(*fields)) for model, fields in tracked.items()]

        executor = MigrationExecutor(connection)
        executor.migrate([("clearance", "0002_requirement_signoffs")])
        try:
            before = snapshot()
            self.assertNotIn(DepartmentalAppointment._meta.db_table, connection.introspection.table_names())
        finally:
            migrate_latest()
        self.assertEqual(before, snapshot())
        self.assertFalse(DepartmentalAppointment.objects.exists())

        args = {"actor": tech, "semester_id": requirement.clearance.semester_id, "position": Position.COMPUTER_LAB.value}
        with override_settings(**ENABLED), bind_role_scope(tech.pk, w.roles[TECHNICAL].pk):
            appointments.assign(**args, account_id=requirement.signatory_id, expected_appointment_id=None)
            previous = DepartmentalAppointment.objects.get()
            appointments.assign(**args, account_id=w.instructor2.pk, expected_appointment_id=previous.pk)
        self.assertEqual(before, snapshot())
        self.assertEqual(RequirementSignoff.objects.get().signature_id, signature["signature_id"])
        with self.assertRaisesMessage(RuntimeError, "Departmental appointment history prevents reversing clearance.0003"):
            MigrationExecutor(connection).migrate([("clearance", "0002_requirement_signoffs")])
        self.assertEqual(DepartmentalAppointment.objects.count(), 2)
