"""Focused provisioning checks on disposable MySQL."""

from io import StringIO
from unittest.mock import patch

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from apps.access_control.management.commands import provision_academic_settings_phase1_local_dev as phase1
from apps.access_control.management.commands import provision_instructor_class_lists_local_dev as provision
from apps.access_control.models import AccessAuditLog, AccountPermission, AccountRole, Permission, Role, RolePermission
from apps.access_control.services import has_permission
from apps.accounts.active_role_context import bind_role_scope
from apps.accounts.models import Account


class InstructorClassListsProvisioningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin_role = Role.objects.create(role_name="Admin")
        cls.instructor_role = Role.objects.create(role_name="Instructor")
        cls.actor = Account.objects.create(school_id="CL-ADMIN", request_status="Approved", is_active=True)
        cls.instructor = Account.objects.create(school_id="CL-INSTRUCTOR", request_status="Approved", is_active=True)
        AccountRole.objects.create(account=cls.actor, role=cls.admin_role)
        AccountRole.objects.create(account=cls.instructor, role=cls.admin_role)
        AccountRole.objects.create(account=cls.instructor, role=cls.instructor_role)
        for phase, confirmation in phase1.TEST_CONFIRM.items():
            phase1.run(phase=phase, actor_account_id=cls.actor.pk, confirmation=confirmation, apply=True)

    def provision(self, **kwargs):
        stdout = StringIO()
        call_command("provision_instructor_class_lists_local_dev", actor_account_id=self.actor.pk,
                     stdout=stdout, **kwargs)
        return stdout.getvalue().strip().split()[-1]

    def test_exact_instructor_only_bindings_with_receipts_and_deny_precedence(self):
        count = AccessAuditLog.objects.count()
        self.assertEqual(self.provision(), "NOT_STARTED")
        self.assertEqual(AccessAuditLog.objects.count(), count)
        self.assertEqual(self.provision(apply=True, confirm=provision.TEST_CONFIRM), "ACTIVATED")
        self.assertEqual(self.provision(), "VERIFIED")
        self.assertEqual(self.provision(apply=True, confirm=provision.TEST_CONFIRM), "ALREADY_COMPLETE")
        bindings = RolePermission.objects.filter(permission__permission_code__in=provision.CODES)
        self.assertEqual(bindings.count(), 2)
        self.assertEqual(set(bindings.values_list("role_id", "granted_by_id", "is_active")),
                         {(self.instructor_role.pk, self.actor.pk, True)})
        self.assertEqual(AccessAuditLog.objects.count(), count + 4)
        with override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True):
            with bind_role_scope(self.instructor.pk, self.admin_role.pk):
                self.assertFalse(any(has_permission(self.instructor, code) for code in provision.CODES))
            with bind_role_scope(self.instructor.pk, self.instructor_role.pk):
                self.assertTrue(all(has_permission(self.instructor, code) for code in provision.CODES))
                denied_code = provision.CODES[1]
                denial = AccountPermission.objects.create(
                    account=self.instructor, permission=Permission.objects.get(permission_code=denied_code), effect="Deny")
                self.assertFalse(has_permission(self.instructor, denied_code))
        self.assertEqual(self.provision(), "VERIFIED")
        denial.refresh_from_db()
        self.assertTrue(denial.is_active)

    def test_refuses_wrong_scope_or_an_actor_with_the_instructor_role(self):
        count = AccessAuditLog.objects.count()
        with self.assertRaisesRegex(CommandError, "exact local confirmation"):
            self.provision(apply=True, confirm=provision.DEV_CONFIRM)
        for flag, value, reason in (
            ("WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED", True, "class-list switch off"),
            ("WORKSPACE_ROLE_CONTEXT_LAN_DEV_IP", "192.168.7.20", "Use local provisioning settings"),
            ("WORKSPACE_P3C6_REQUIRE_VERIFIED_WRITER", True, "protected writer"),
        ):
            with self.subTest(flag=flag), override_settings(SETTINGS_MODULE="config.test_settings", **{flag: value}):
                with self.assertRaisesRegex(CommandError, reason):
                    self.provision(apply=True, confirm=provision.TEST_CONFIRM)
        AccountRole.objects.create(account=self.actor, role=self.instructor_role)
        with self.assertRaisesRegex(CommandError, "without an Instructor assignment"):
            self.provision(apply=True, confirm=provision.TEST_CONFIRM)
        self.assertFalse(Permission.objects.filter(permission_code__in=provision.CODES).exists())
        self.assertEqual(AccessAuditLog.objects.count(), count)

    def test_audit_failure_rolls_back_both_definitions_and_bindings(self):
        count = AccessAuditLog.objects.count()
        receipt = provision.record_access_audit_receipt

        def record_first_then_refuse(**changes):
            if changes["action"] == provision.PERMISSION_EVENT:
                return receipt(**changes)
            raise provision.ProvisionRefused("Receipt refused")

        with patch.object(provision, "record_access_audit_receipt", side_effect=record_first_then_refuse):
            with self.assertRaisesRegex(CommandError, "Receipt refused"):
                self.provision(apply=True, confirm=provision.TEST_CONFIRM)
        self.assertFalse(Permission.objects.filter(permission_code__in=provision.CODES).exists())
        self.assertFalse(RolePermission.objects.filter(permission__permission_code__in=provision.CODES).exists())
        self.assertEqual(AccessAuditLog.objects.count(), count)
        self.assertEqual(self.provision(), "NOT_STARTED")

    def test_refuses_an_existing_unreceipted_scope(self):
        self.assertEqual(self.provision(apply=True, confirm=provision.TEST_CONFIRM), "ACTIVATED")
        AccessAuditLog.objects.filter(action=provision.BINDING_EVENT).first().delete()
        with self.assertRaisesRegex(CommandError, "receipts are incomplete"):
            self.provision(apply=True, confirm=provision.TEST_CONFIRM)
        self.assertEqual(RolePermission.objects.filter(permission__permission_code__in=provision.CODES).count(), 2)
