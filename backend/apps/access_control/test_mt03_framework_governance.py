"""MT-03 compatibility of the Django-Superuser Technical Super Admin procedure with authorized extra bindings.

Run: python manage.py test apps.access_control.test_mt03_framework_governance --settings=config.test_settings --noinput

Disposable MySQL only. After the real MT-03/MT-04 provisioning command binds access_control.roles.custom.manage to
Technical Super Admin (catalogue v2.4, owner-authorized for local development), the framework superuser must still
be able to grant and revoke Technical Super Admin. Every other extra, tampered, shared, inactive or unauthorized
binding must still be refused with nothing changed, and only the designated framework superuser may act.
"""

from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.access_control import framework_roles
from apps.access_control.catalogue import validation_v2_4 as v24
from apps.access_control.management.commands import provision_academic_settings_phase1_local_dev as phase1
from apps.access_control.management.commands import provision_access_control_mt03_mt04_local_dev as provision
from apps.access_control.models import AccessAuditLog, AccountRole, Permission, Role, RolePermission, Service
from apps.access_control.role_management import RoleChangeConflict, RoleChangeDenied, RoleChangeUnavailable
from apps.access_control.technical_admin import has_technical_authority

from .test_wf0301_role_assignment import GATES, GOVERNANCE, World, configure, roles_of, state

CUSTOM = v24.CUSTOM_ROLES_CODE
TECHNICAL = "Technical Super Admin"


class FrameworkGovernanceCompatibilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = World()
        cls.first = cls.w.account("0030201", "Instructor")
        cls.second = cls.w.account("0030202", "Instructor")
        cls.third = cls.w.account("0030203", "Instructor")
        cls.actor = cls.w.account("MT03-FW-PROV", "Admin")  # provisioning actor: Admin without Technical Super Admin
        with override_settings(**GATES):
            configure("grant-technical-super-admin", cls.first)  # creates the six-code profile
        # The provisioning commands verify settings.SETTINGS_MODULE, which override_settings hides: run them with
        # the plain disposable test settings (every MT-03/MT-04 switch off), as the provisioning tests do.
        for phase, confirmation in phase1.TEST_CONFIRM.items():
            phase1.run(phase=phase, actor_account_id=cls.actor.pk, confirmation=confirmation, apply=True)
        stdout = StringIO()
        call_command("provision_access_control_mt03_mt04_local_dev", actor_account_id=cls.actor.pk, apply=True,
                     confirm=provision.TEST_CONFIRM, stdout=stdout)
        assert stdout.getvalue().strip().endswith("ACTIVATED"), stdout.getvalue()

    def setUp(self):
        self.enterContext(override_settings(**GATES))

    def refused(self, exc_type, operation, target, **kwargs):
        before = state()
        with self.assertRaises(exc_type) as caught:
            configure(operation, target, **kwargs)
        self.assertEqual(state(), before)  # nothing created, assigned, bound or audited
        return caught.exception

    def technical_codes(self):
        return set(RolePermission.objects.filter(role__role_name=TECHNICAL)
                   .values_list("permission__permission_code", flat=True))

    def test_grant_and_revoke_work_with_the_authorized_extra_binding(self):
        self.assertEqual(self.technical_codes(), set(GOVERNANCE) | {CUSTOM})
        before = AccessAuditLog.objects.filter(action__startswith="framework.permission").count()
        configure("grant-technical-super-admin", self.second)
        self.assertEqual(roles_of(self.second), ["Admin", "Instructor", TECHNICAL])
        self.assertTrue(all(has_technical_authority(self.second, code) for code in (*GOVERNANCE, CUSTOM)))
        # The extra binding is verified, never recreated; the profile is unchanged.
        self.assertEqual(self.technical_codes(), set(GOVERNANCE) | {CUSTOM})
        self.assertEqual(AccessAuditLog.objects.filter(action__startswith="framework.permission").count(), before)
        configure("revoke-technical-super-admin", self.second)
        self.assertEqual(roles_of(self.second), ["Admin", "Instructor"])  # Admin and Instructor are kept
        self.assertFalse(has_technical_authority(self.second, CUSTOM))
        # The last effective Technical Super Admin is still protected.
        self.assertEqual(self.refused(RoleChangeConflict, "revoke-technical-super-admin", self.first).reason,
                         "last_technical_super_admin")

    def test_only_the_designated_framework_superuser_may_grant(self):
        technical = Role.objects.get(role_name=TECHNICAL)
        self.assertTrue(AccountRole.objects.filter(account=self.first, role=technical).exists())
        for kwargs in ({"operator": self.first.school_id}, {"operator": self.actor.school_id}, {"password": "wrong"}):
            with self.subTest(kwargs=kwargs):
                self.refused(RoleChangeDenied, "grant-technical-super-admin", self.second, **kwargs)
        with override_settings(WORKSPACE_ROLE_CONFIGURATION_OPERATORS=()):
            self.refused(RoleChangeDenied, "grant-technical-super-admin", self.second)

    def test_an_unauthorized_extra_binding_is_refused(self):
        # Catalogue-defined and default-bound to Technical Super Admin, but NOT authorized for this database.
        service = Service.objects.get(service_code="access_control")
        diagnostics = Permission.objects.create(service=service, permission_code="access_control.diagnostics.read",
                                                permission_name="Read diagnostics", module_name="diagnostics",
                                                action_name="read")
        RolePermission.objects.create(role=Role.objects.get(role_name=TECHNICAL), permission=diagnostics)
        self.refused(RoleChangeUnavailable, "grant-technical-super-admin", self.second)

    def test_a_tampered_shared_or_inactive_authorized_binding_is_refused(self):
        permission = Permission.objects.get(permission_code=CUSTOM)
        binding = RolePermission.objects.get(permission=permission, role__role_name=TECHNICAL)
        original = permission.description
        Permission.objects.filter(pk=permission.pk).update(description="Changed outside governance")
        self.refused(RoleChangeUnavailable, "grant-technical-super-admin", self.second)
        Permission.objects.filter(pk=permission.pk).update(description=original)
        shared = RolePermission.objects.create(role=Role.objects.get(role_name="Admin"), permission=permission)
        self.refused(RoleChangeUnavailable, "grant-technical-super-admin", self.second)
        shared.delete()
        RolePermission.objects.filter(pk=binding.pk).update(is_active=False)
        self.refused(RoleChangeUnavailable, "grant-technical-super-admin", self.second)
        RolePermission.objects.filter(pk=binding.pk).update(is_active=True)
        configure("grant-technical-super-admin", self.second)  # restored state is accepted again

    def test_without_the_valid_authorization_or_catalogue_the_extra_binding_is_refused(self):
        refusal = v24.CatalogueV24ValidationError("not authorized")
        with patch.object(v24, "require_local_development_authorization", side_effect=refusal):
            self.refused(RoleChangeUnavailable, "grant-technical-super-admin", self.second)
        with patch.object(v24, "validate_catalogue", side_effect=refusal):
            self.refused(RoleChangeUnavailable, "grant-technical-super-admin", self.third)
        with patch.object(framework_roles, "AUTHORIZED_EXTRA_BINDINGS", {}):
            self.refused(RoleChangeUnavailable, "grant-technical-super-admin", self.third)
        # Revocation never depended on the profile check and still works.
        configure("grant-technical-super-admin", self.second)
        configure("revoke-technical-super-admin", self.second)
