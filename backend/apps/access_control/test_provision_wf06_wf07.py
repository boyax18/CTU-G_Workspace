import json
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, transaction
from django.test import TestCase, override_settings

from apps.accounts.active_role_context import bind_role_scope

from . import activation_readiness as readiness, test_v27_ordinary_management as v27_tests
from .audit import record_access_audit_receipt
from .catalogue import validation_v2_6 as v26
from .catalogue.canonical import canonical_configuration
from .management.commands import provision_access_control_v2_5_delegation_local_dev as v25cmd
from .management.commands import provision_access_control_v2_6_delegation_local_dev as v26cmd
from .management.commands import provision_access_control_v2_7_local_dev as v27cmd
from .management.commands import provision_wf06_wf07_local_dev as provision
from .models import (
    AccessAuditLog, AccountPermission, AccountPermissionRoleScope, AccountRole, Permission, Role, RolePermission, Service,
)
from .services import has_permission
from .test_mt03_activation_readiness import SIGNATURE, build_world, run_command

ASSIGNED = "clearance.requests.assigned.read"
CLASS_LIST = "clearance.assignments.self.read"


def catalogue_permission(code):
    config = canonical_configuration()
    definition = next(p for p in config["permissions"] if p["permission_code"] == code)
    service = next(s for s in config["services"] if s["service_code"] == definition["service_code"])
    service_row, _ = Service.objects.get_or_create(service_code=service["service_code"], defaults={
        "service_name": service["service_name"], "description": service["description"],
    })
    permission, _ = Permission.objects.get_or_create(permission_code=code, defaults={"service": service_row, **{
        key: definition[key] for key in ("permission_name", "module_name", "action_name", "description")
    }})
    return permission


def build_provisioning_world():
    w = build_world()
    for code in {code for codes in v26.CODE_ROLES.values() for code in codes} | {"finance.fee_schedule.manage"}:
        catalogue_permission(code)
    for command in (v25cmd, v26cmd, v27cmd):
        assert run_command(command.__name__.rsplit(".", 1)[-1], w.actor, command.TEST_CONFIRM) == "ACTIVATED"
    for role, code in (("Instructor", CLASS_LIST), ("Instructor", ASSIGNED), ("Student", SIGNATURE)):
        RolePermission.objects.create(role=w.roles[role], permission=catalogue_permission(code), granted_by=w.actor)
    return w


def invoke(actor, *, apply=False, confirmation=provision.TEST_CONFIRM):
    out = StringIO()
    call_command("provision_wf06_wf07_local_dev", actor_account_id=actor.pk, apply=apply, confirm=confirmation, stdout=out)
    return json.loads(out.getvalue())


class WF0607ProvisioningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = build_provisioning_world()

    def assert_unchanged(self, before):
        self.assertEqual(provision._snapshot({}), before)

    def test_exact_delta_receipts_idempotence_and_readiness(self):
        before = provision._snapshot({})
        dry_run = invoke(self.w.actor)
        self.assertEqual(dry_run["status"], "PENDING")
        self.assertEqual(dry_run["counts"], {"services": 1, "permissions": 20, "bindings": 27,
                                             "preserved_revocations": 0})
        self.assertEqual(dry_run["services"], ["reports"])
        self.assert_unchanged(before)
        applied = invoke(self.w.actor, apply=True)
        self.assertEqual(applied, {**dry_run, "status": "ACTIVATED"})
        receipts = AccessAuditLog.objects.filter(action__in=provision.EVENTS)
        self.assertEqual(receipts.count(), 48)
        self.assertEqual(set(receipts.values_list("actor_account_id", "reason")), {(self.w.actor.pk, "permission_change")})
        self.assertEqual(set(RolePermission.objects.filter(permission__permission_code__in=provision.CODES)
                             .values_list("role__role_name", "permission__permission_code")), provision.definitions()[3])
        after = provision._snapshot({})
        self.assertEqual(invoke(self.w.actor, apply=True)["status"], "ALREADY_COMPLETE")
        self.assertEqual(invoke(self.w.actor)["status"], "VERIFIED")
        self.assert_unchanged(after)
        with override_settings(**v27_tests.ReadinessV27Tests.CONFIGURED):
            self.assertEqual(readiness.evaluate(readiness.CHECKS), dict.fromkeys(readiness.CHECKS, []))

    def test_preserves_explicit_deny_scoped_grant_custom_binding_and_existing_receipts(self):
        student = self.w.account("INT04-DENY", "Student")
        instructor = self.w.account("INT04-GRANT", "Instructor")
        assigned = Permission.objects.get(permission_code=ASSIGNED)
        own_requests = catalogue_permission("clearance.requests.self.read")
        receipts = catalogue_permission("finance.receipts.self.read")
        custom = Role.objects.create(role_name="INT04 Custom")
        custom_binding = RolePermission.objects.create(role=custom, permission=assigned, granted_by=self.w.actor)
        deny = AccountPermission.objects.create(account=student, permission=own_requests, effect="Deny")
        grant = AccountPermission.objects.create(account=instructor, permission=receipts, effect="Grant")
        scope = AccountPermissionRoleScope.objects.create(account_permission=grant, role=self.w.roles["Instructor"])
        before = [list(type(row).objects.filter(pk=row.pk).values()) for row in (custom_binding, deny, grant, scope)]
        self.assertEqual(invoke(self.w.actor, apply=True)["status"], "ACTIVATED")
        self.assertEqual([list(type(row).objects.filter(pk=row.pk).values()) for row in
                          (custom_binding, deny, grant, scope)], before)
        self.assertTrue(RolePermission.objects.filter(role=self.w.roles["Student"], permission=own_requests).exists())
        with override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True,
                               WORKSPACE_WF0303_SCOPED_GRANT_EVALUATION_ENABLED=True):
            with bind_role_scope(student.pk, self.w.roles["Student"].pk):
                self.assertFalse(has_permission(student, own_requests.permission_code))
                self.assertTrue(has_permission(student, SIGNATURE))
            with bind_role_scope(instructor.pk, self.w.roles["Instructor"].pk):
                self.assertTrue(has_permission(instructor, receipts.permission_code))

    def test_preserves_latest_delegated_revoke(self):
        code = "reports.monitoring.financial.read"
        permission = catalogue_permission(code)
        advisor = Role.objects.get(role_name="SSG Advisor")
        with transaction.atomic():
            for action in (readiness.DELEGATED_GRANT, readiness.DELEGATED_REVOKE):
                record_access_audit_receipt(actor=self.w.technical_holder, action=action, role=advisor,
                                            permission=permission, reason="permission_change")
        for expected in ("ACTIVATED", "ALREADY_COMPLETE"):
            result = invoke(self.w.actor, apply=True)
            self.assertEqual((result["status"], result["preserved_revocations"]), (expected, [[advisor.role_name, code]]))
            self.assertFalse(RolePermission.objects.filter(role=advisor, permission=permission).exists())

    def test_refuses_unsafe_target_or_actor(self):
        before = provision._snapshot({})
        with self.assertRaisesMessage(CommandError, "exact local confirmation"):
            invoke(self.w.actor, apply=True, confirmation=provision.DEV_CONFIRM)
        for name, value, message in (
            ("WORKSPACE_FINANCE_REPORTS_ENABLED", True, "WF-06/WF-07 switch"),
            ("WORKSPACE_ROLE_CONTEXT_LAN_DEV_IP", "192.0.2.1", "LAN role context"),
            ("WORKSPACE_ROLE_CONTEXT_HTTPS_LAN_IPS", ("192.0.2.1",), "LAN role context"),
        ):
            with self.subTest(setting=name), override_settings(SETTINGS_MODULE="config.test_settings", **{name: value}), \
                    self.assertRaisesMessage(CommandError, message):
                invoke(self.w.actor, apply=True)
        self.assert_unchanged(before)
        AccountRole.objects.get_or_create(account=self.w.technical_holder, role=self.w.roles["Admin"])
        before = provision._snapshot({})
        with self.assertRaisesMessage(CommandError, "without Technical Super Admin"):
            invoke(self.w.technical_holder, apply=True)
        self.assert_unchanged(before)

    def test_refuses_differing_definition_and_inactive_binding(self):
        permission = Permission.objects.get(permission_code=CLASS_LIST)
        description = permission.description
        Permission.objects.filter(pk=permission.pk).update(description="different")
        before = provision._snapshot({})
        with self.assertRaisesMessage(CommandError, "differs from the catalogue"):
            invoke(self.w.actor, apply=True)
        self.assert_unchanged(before)
        Permission.objects.filter(pk=permission.pk).update(description=description)
        RolePermission.objects.filter(permission=permission, role=self.w.roles["Instructor"]).update(is_active=False)
        before = provision._snapshot({})
        with self.assertRaisesMessage(CommandError, "is inactive and requires review"):
            invoke(self.w.actor, apply=True)
        self.assert_unchanged(before)

    def test_pending_migrations_refuse_before_any_creation(self):
        before = provision._snapshot({})
        with patch.object(readiness, "_pending_migrations", return_value=["clearance.0008"]), \
                self.assertRaisesMessage(CommandError, "Apply and verify the migrations first"):
            invoke(self.w.actor, apply=True)
        self.assert_unchanged(before)

    def test_audit_failure_rolls_back_all_additions(self):
        before = provision._snapshot({})

        def receipt(**kwargs):
            if kwargs["action"] == provision.BINDING_EVENT:
                raise DatabaseError("injected audit failure")
            return record_access_audit_receipt(**kwargs)

        with patch.object(provision, "record_access_audit_receipt", side_effect=receipt), \
                self.assertRaisesMessage(CommandError, "Database operation failed"):
            invoke(self.w.actor, apply=True)
        self.assert_unchanged(before)
        self.assertEqual(invoke(self.w.actor, apply=True)["status"], "ACTIVATED")
