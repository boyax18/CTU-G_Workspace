from unittest.mock import patch

from django.apps import apps
from django.contrib import admin
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.contrib.admin.models import LogEntry
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.access_control.models import (
    AccessAuditLog, AccountPermission, AccountPermissionRoleScope, AccountRole, Permission, Role, RolePermission, Service,
)
from apps.access_control.services import has_permission
from apps.academic.models import Course, EnrollmentEvidence, EnrollmentGapException, SchoolYear, Semester
from apps.finance.models import SemesterFeeRevision, SemesterFeeSchedule
from apps.signatures.models import Signature, SignatureAuditLog
from apps.signatures.test_mt04_signatures import make_png
from .models import Account, UserProfile


def admin_url(model, action, obj=None):
    return reverse(f"admin:{model._meta.app_label}_{model._meta.model_name}_{action}", args=[obj.pk] if obj else None)


class FrameworkAdminTests(TestCase):
    password = "Framework-Owner!2985"

    @classmethod
    def setUpTestData(cls):
        cls.operator = Account.objects.create_superuser("FRAMEWORK-OP", password=cls.password)

    def setUp(self):
        self.client.force_login(self.operator)

    def create(self, model, data, **lookup):
        response = self.client.post(admin_url(model, "add"), data)
        self.assertEqual(response.status_code, 302, response.context["adminform"].form.errors if response.context else "")
        return model.objects.get(**lookup)

    def action(self, model, action, *objects, **extra):
        return self.client.post(admin_url(model, "changelist"), {
            "action": action, ACTION_CHECKBOX_NAME: [obj.pk for obj in objects], "index": "0", **extra,
        })

    def test_all_implemented_models_are_registered_and_visible(self):
        for app in apps.get_app_configs():
            if not app.name.startswith("apps."):
                continue
            for model in app.get_models():
                with self.subTest(model=model):
                    self.assertTrue(admin.site.is_registered(model))
                    self.assertEqual(self.client.get(admin_url(model, "changelist")).status_code, 200)
                    registered = admin.site._registry[model]
                    request = self.client.get(reverse("admin:index")).wsgi_request
                    self.assertTrue(registered.has_view_permission(request))
                    if registered.has_add_permission(request):
                        self.assertEqual(self.client.get(admin_url(model, "add")).status_code, 200)

    def test_crud_and_bulk_delete_without_workspace_roles_or_grants(self):
        self.assertFalse(self.operator.role_assignments.exists())
        self.assertFalse(self.operator.permission_overrides.exists())
        service = self.create(Service, {"service_name": "Local service", "service_code": "test", "is_active": "on"},
                              service_code="test")
        self.assertContains(self.client.get(admin_url(Service, "change", service)), 'name="service_name"')
        result = self.client.post(admin_url(Service, "change", service),
                                  {"service_name": "Updated service", "service_code": "test", "is_active": "on"})
        self.assertEqual(result.status_code, 302)
        service.refresh_from_db()
        self.assertEqual(service.service_name, "Updated service")
        self.assertEqual(self.action(Service, "delete_selected", service).status_code, 200)
        self.assertEqual(self.action(Service, "delete_selected", service, post="yes").status_code, 302)
        self.assertFalse(Service.objects.filter(pk=service.pk).exists())

    @override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True)
    def test_admin_ignores_explicit_deny_and_missing_role_context(self):
        service = Service.objects.create(service_code="acl", service_name="ACL")
        permission = Permission.objects.create(service=service, permission_code="access_control.change_role",
                                               permission_name="Fixture", module_name="roles", action_name="change")
        AccountPermission.objects.create(account=self.operator, permission=permission, effect="Deny")
        self.assertFalse(has_permission(self.operator, permission.permission_code))
        self.assertFalse(has_permission(self.operator, "access_control.roles.manage"))
        self.assertTrue(self.operator.has_perm("access_control.change_role"))
        role = self.create(Role, {"role_name": "Custom", "is_active": "on"}, role_name="Custom")
        response = self.client.post(admin_url(Role, "change", role), {"role_name": "Custom", "description": "Editable", "is_active": "on"})
        self.assertEqual(response.status_code, 302)
        role.refresh_from_db()
        self.assertEqual(role.description, "Editable")

    def test_account_admin_credentials_status_profile_and_deletion(self):
        fields = {"school_id": "ADDED", "email": "New@Example.invalid", "request_status": "Approved", "is_active": "on",
                  "password1": "password", "password2": "password"}
        response = self.client.post(admin_url(Account, "add"), fields)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["adminform"].form.errors)
        self.assertFalse(Account.objects.filter(school_id="ADDED").exists())
        account = self.create(Account, {**fields, "password1": self.password, "password2": self.password}, school_id="ADDED")
        self.assertEqual(account.email, "new@example.invalid")
        self.assertTrue(account.check_password(self.password))
        self.assertNotEqual(account.password, self.password)
        profile = self.create(UserProfile, {"account": account.pk, "first_name": "New"}, account=account)
        self.assertEqual(profile.first_name, "New")
        self.assertContains(self.client.get(admin_url(Account, "change", account)), "Change password")
        self.assertNotContains(self.client.get(admin_url(Account, "change", account)), account.password)
        linked = admin_url(AccountRole, "changelist") + f"?account__account_id__exact={account.pk}"
        self.assertEqual(self.client.get(linked).status_code, 200)

        target_client = Client()
        self.assertTrue(target_client.login(school_id=account.school_id, password=self.password))
        url = reverse("admin:auth_user_password_change", args=[account.pk])
        invalid = self.client.post(url, {"password1": "password", "password2": "password", "usable_password": "true"})
        self.assertEqual(invalid.status_code, 200)
        response = self.client.post(url, {"password1": "58372046", "password2": "58372046", "usable_password": "true"})
        self.assertEqual(response.status_code, 302)
        account.refresh_from_db()
        self.assertTrue(account.check_password("58372046"))
        self.assertEqual(account.session_revocation_version, 1)
        target_client.get(reverse("admin:index"))
        self.assertNotIn("_auth_user_id", target_client.session)

        base = {"school_id": account.school_id, "email": account.email, "request_status": "Approved"}
        self.client.post(admin_url(Account, "change", account), {**base, "request_status": "Rejected"})
        account.refresh_from_db()
        self.assertEqual(account.request_status, "Rejected")
        self.assertFalse(account.is_active)
        self.assertEqual(account.reviewed_by_id, self.operator.pk)
        self.client.post(admin_url(Account, "change", account), {**base, "is_active": "on"})
        account.refresh_from_db()
        self.assertTrue(account.is_active)
        self.assertEqual(account.session_revocation_version, 3)
        self.assertContains(self.client.get(admin_url(Account, "delete", account)), "protected")
        self.client.post(admin_url(UserProfile, "delete", profile), {"post": "yes"})
        self.client.post(admin_url(Account, "delete", account), {"post": "yes"})
        self.assertFalse(Account.objects.filter(pk=account.pk).exists())

        extra = self.create(Account, {**fields, "school_id": "ADDED-FRAMEWORK", "email": "",
                                     "password1": self.password, "password2": self.password,
                                     "is_staff": "on", "is_superuser": "on"}, school_id="ADDED-FRAMEWORK")
        other = Client()
        self.assertTrue(other.login(school_id=extra.school_id, password=self.password))
        self.assertEqual(other.get(reverse("admin:index")).status_code, 200)
        self.assertFalse(extra.role_assignments.exists())

    def test_access_control_configuration_and_scope(self):
        role = Role.objects.create(role_name="Custom")
        service = Service.objects.create(service_name="Local", service_code="local")
        permission = self.create(Permission, {"service": service.pk, "permission_code": "local.records.manage",
                                             "permission_name": "Manage local", "module_name": "records", "action_name": "manage"},
                                 permission_code="local.records.manage")
        binding = self.create(RolePermission, {"role": role.pk, "permission": permission.pk, "is_active": "on"},
                              role=role, permission=permission)
        self.assertEqual(binding.granted_by_id, self.operator.pk)
        override = self.create(AccountPermission, {"account": self.operator.pk, "permission": permission.pk,
                                                  "effect": "Grant", "is_active": "on"}, permission=permission)
        scope = self.create(AccountPermissionRoleScope, {"account_permission": override.pk, "role": role.pk}, role=role)
        self.assertEqual(scope.account_permission_id, override.pk)
        self.client.post(admin_url(AccountPermission, "change", override),
                         {"account": self.operator.pk, "permission": permission.pk, "effect": "Deny", "is_active": "on"})
        override.refresh_from_db()
        self.assertEqual(override.effect, "Deny")
        self.assertFalse(AccountPermissionRoleScope.objects.filter(pk=scope.pk).exists())
        with self.assertRaises(IntegrityError), transaction.atomic():
            RolePermission.objects.create(role=role, permission=permission)
        with self.assertRaises(IntegrityError), transaction.atomic():
            AccountRole.objects.create(account_id=2_147_483_647, role=role)

    def test_assignment_crud_and_elevation_actions_are_audited(self):
        target = Account.objects.create_user("INSTRUCTOR", password=self.password)
        Account.objects.filter(pk=target.pk).update(is_active=True, request_status="Approved")
        roles = {name: Role.objects.create(role_name=name) for name in (
            "Instructor", "Admin", "Technical Super Admin", "Student", "Treasurer", "SSG Advisor", "Custom",
        )}
        for name in ("Student", "Treasurer", "SSG Advisor", "Custom"):
            assignment = self.create(AccountRole, {"account": target.pk, "role": roles[name].pk},
                                     account=target, role=roles[name])
            self.assertEqual(assignment.assigned_by_id, self.operator.pk)
            self.assertEqual(self.client.post(admin_url(AccountRole, "delete", assignment), {"post": "yes"}).status_code, 302)
            self.assertFalse(AccountRole.objects.filter(pk=assignment.pk).exists())
        self.create(AccountRole, {"account": target.pk, "role": roles["Instructor"].pk},
                    account=target, role=roles["Instructor"])
        signed_in = Client()
        self.assertTrue(signed_in.login(school_id=target.school_id, password=self.password))
        for operation, expected in (
            ("grant_admin", {"Instructor", "Admin"}),
            ("revoke_admin", {"Instructor"}),
            ("grant_technical", {"Instructor", "Admin", "Technical Super Admin"}),
            ("revoke_admin", {"Instructor", "Admin", "Technical Super Admin"}),
            ("revoke_technical", {"Instructor", "Admin"}),
            ("revoke_admin", {"Instructor"}),
        ):
            self.assertEqual(self.action(Account, operation, target).status_code, 302)
            self.assertEqual(set(target.role_assignments.values_list("role__role_name", flat=True)), expected)
        target.refresh_from_db()
        self.assertEqual(target.session_revocation_version, 14)
        self.assertFalse(target.is_staff)
        self.assertFalse(target.is_superuser)
        signed_in.get(reverse("admin:index"))
        self.assertNotIn("_auth_user_id", signed_in.session)
        self.assertTrue(AccessAuditLog.objects.filter(actor_account=self.operator, target_account=target,
                                                     action="framework.role.assign").exists())
        student = self.create(AccountRole, {"account": target.pk, "role": roles["Student"].pk},
                              account=target, role=roles["Student"])
        response = self.client.post(admin_url(AccountRole, "change", student),
                                    {"account": target.pk, "role": roles["Custom"].pk})
        self.assertEqual(response.status_code, 302)
        student.refresh_from_db()
        self.assertEqual(student.role_id, roles["Custom"].pk)

    def test_role_mutations_roll_back_with_session_counter_and_audit(self):
        target = Account.objects.create_user("INSTRUCTOR", password=self.password)
        Account.objects.filter(pk=target.pk).update(is_active=True, request_status="Approved")
        instructor = Role.objects.create(role_name="Instructor")
        role = Role.objects.create(role_name="Admin")
        AccountRole.objects.create(account=target, role=instructor)
        with patch("apps.access_control.admin_roles.session_revocation.advance", side_effect=IntegrityError("fixture")):
            self.assertEqual(self.action(Account, "grant_admin", target).status_code, 302)
        self.assertFalse(target.role_assignments.filter(role=role).exists())
        self.assertFalse(AccessAuditLog.objects.filter(target_account=target).exists())
        target.refresh_from_db()
        self.assertEqual(target.session_revocation_version, 0)

    def test_non_framework_accounts_and_csrf_are_rejected(self):
        for staff in (False, True):
            account = Account.objects.create_user(f"WORKSPACE-{staff}", password=self.password)
            Account.objects.filter(pk=account.pk).update(is_active=True, request_status="Approved", is_staff=staff)
            other = Client()
            self.assertTrue(other.login(school_id=account.school_id, password=self.password))
            self.assertEqual(other.get(admin_url(Role, "add")).status_code, 302)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.operator)
        self.assertEqual(strict.post(admin_url(Role, "add"), {"role_name": "Rejected"}).status_code, 403)

    def test_year_and_semester_dates_use_pair_integrity(self):
        year = self.create(SchoolYear, {"start_year": 2030}, start_year=2030)
        first, second = year.semesters.order_by("term")
        response = self.client.post(admin_url(Semester, "change", first),
                                    {"status": "Draft", "start_date": "2030-08-15", "end_date": "2030-12-15"})
        self.assertEqual(response.status_code, 302)
        first.refresh_from_db()
        self.assertEqual(str(first.start_date), "2030-08-15")
        self.client.post(admin_url(Semester, "change", second),
                         {"status": "Draft", "start_date": "2030-12-01", "end_date": "2031-03-17"})
        second.refresh_from_db()
        self.assertIsNone(second.start_date)
        self.client.post(admin_url(SchoolYear, "delete", year), {"post": "yes"})
        self.assertFalse(SchoolYear.objects.filter(pk=year.pk).exists())
        self.assertFalse(Semester.objects.filter(school_year_id=year.pk).exists())

    def test_fee_draft_approval_and_history(self):
        year = self.create(SchoolYear, {"start_year": 2030}, start_year=2030)
        semester = year.semesters.get(term=1)
        schedule = self.create(SemesterFeeSchedule, {"semester": semester.pk}, semester=semester)
        draft = self.create(SemesterFeeRevision, {"schedule": schedule.pk, "amount": "1500.25"}, schedule=schedule)
        self.assertEqual(draft.draft_slot, 1)
        self.assertEqual(self.action(SemesterFeeRevision, "approve_selected", draft).status_code, 302)
        draft.refresh_from_db()
        schedule.refresh_from_db()
        self.assertEqual(draft.status, "Approved")
        self.assertEqual(schedule.current_approved_revision_id, draft.pk)
        self.assertEqual(self.client.post(admin_url(SemesterFeeRevision, "delete", draft), {"post": "yes"}).status_code, 403)
        self.assertTrue(SemesterFeeRevision.objects.filter(pk=draft.pk, status="Approved").exists())

    def test_enrollment_verification_slots_provenance_and_revocation(self):
        student = Account.objects.create_user("STUDENT", password=self.password)
        Account.objects.filter(pk=student.pk).update(is_active=True, request_status="Approved")
        student_role = Role.objects.create(role_name="Student")
        AccountRole.objects.create(account=student, role=student_role)
        year = self.create(SchoolYear, {"start_year": 2030}, start_year=2030)
        semester = year.semesters.get(term=1)
        course = self.create(Course, {"code": "BSIT", "name": "Information Technology", "status": "Active"}, code="BSIT")
        base = {"student": student.pk, "semester": semester.pk, "source_reference": "Enrollment record 123",
                "status": "Verified"}
        evidence_fields = {**base, "entry_classification": "returning", "course": course.pk, "year_level": 2}
        evidence = self.create(EnrollmentEvidence, evidence_fields, student=student, semester=semester)
        self.assertEqual(evidence.verified_by_id, self.operator.pk)
        self.assertEqual(evidence.active_slot, 1)
        self.client.post(admin_url(EnrollmentEvidence, "add"), evidence_fields)
        self.assertEqual(EnrollmentEvidence.objects.count(), 1)
        self.client.post(admin_url(EnrollmentEvidence, "change", evidence),
                         {**evidence_fields, "status": "Revoked", "revoke_reason": "recorded_in_error"})
        evidence.refresh_from_db()
        self.assertIsNone(evidence.active_slot)
        self.assertEqual(evidence.revoked_by_id, self.operator.pk)
        self.assertIsNotNone(evidence.revoked_at)
        gap = self.create(EnrollmentGapException, {**base, "semester": year.semesters.get(term=2).pk}, student=student)
        self.assertEqual(gap.verified_by_id, self.operator.pk)
        self.assertEqual(self.client.post(admin_url(EnrollmentGapException, "delete", gap), {"post": "yes"}).status_code, 302)
        self.assertFalse(EnrollmentGapException.objects.filter(pk=gap.pk).exists())

    def test_signature_replacement_and_deactivation_keep_historical_bytes(self):
        owner = Account.objects.create_user("SIGNER", password=self.password)
        images = [make_png(width=width) for width in (300, 320)]
        first = self.create(Signature, {"owner": owner.pk, "png_file": SimpleUploadedFile("first.png", images[0])},
                            account=owner, version=1)
        second = self.create(Signature, {"owner": owner.pk, "png_file": SimpleUploadedFile("second.png", images[1])},
                             account=owner, version=2)
        first.refresh_from_db()
        self.assertFalse(first.is_active)
        self.assertEqual(bytes(first.image), images[0])
        self.assertEqual(self.action(Signature, "deactivate_selected", second).status_code, 302)
        second.refresh_from_db()
        self.assertFalse(second.is_active)
        self.assertEqual(bytes(second.image), images[1])
        self.assertTrue(SignatureAuditLog.objects.filter(actor=self.operator, account=owner, action="replaced").exists())

    def test_audit_secrets_are_not_shown_and_history_is_view_only(self):
        self.assertEqual(admin.site.login_form().fields["username"].label, "CTU-G ID")
        audit = admin.site._registry[AccessAuditLog]
        self.assertFalse({"old_value", "new_value", "reason"} & set(audit.fields))
        self.assertEqual(self.client.get(admin_url(AccessAuditLog, "add")).status_code, 403)
        self.assertNotIn("image", admin.site._registry[Signature].readonly_fields)
        self.assertTrue(LogEntry.objects.count() == 0)
