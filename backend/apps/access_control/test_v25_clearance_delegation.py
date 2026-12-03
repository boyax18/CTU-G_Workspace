"""Catalogue v2.5 clearance delegation, custom roles only (owner decisions, 3 Dec 2026).

Run: python manage.py test apps.access_control.test_v25_clearance_delegation --settings=config.test_settings --noinput

Disposable MySQL only. Covers:
- the pinned v2.5 catalogue (exactly one Technical Super Admin delegation binding; owner local-development
  authorization recorded; independent approval OPEN);
- the reviewed custom-roles-only policy through the real HTTP routes: the Technical Super Admin may grant or revoke
  exactly clearance.signatures.self.manage on active custom roles; predefined role bindings and account Allow/Deny
  overrides are refused; an existing Explicit Deny still wins; fixed reason codes; active role context and the
  composite profile are still required;
- the local-only v2.5 provisioning command and the framework superuser allowlist entry.
"""

import json
from io import StringIO
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.core.management import CommandError, call_command
from django.test import Client, SimpleTestCase, TestCase, override_settings

from apps.accounts.active_role_context import SESSION_ROLE_KEY, bind_role_scope

from . import framework_roles
from .catalogue import validation_v2_4 as v24
from .catalogue import validation_v2_5 as v25
from .delegation import DelegationPolicyUnavailable, approved_scope
from .management.commands import provision_access_control_v2_5_delegation_local_dev as provision
from .models import AccessAuditLog, AccountPermission, AccountRole, Permission, Role, RolePermission
from .role_management import RoleChangeUnavailable
from .services import has_permission
from .test_mt03_access_control_management import ISOLATED, ROOT, TOKEN, World
from .test_mt03_activation_readiness import build_world, run_command
from .test_wf0301_role_assignment import GATES, configure, roles_of, state

if (not getattr(settings, "REGISTRATION_TEST_DATABASE", "").startswith("test_ctug_registration_")
        or settings.TEST_RUNNER != "config.test_runner.IsolatedMySQLRunner"):
    raise ImproperlyConfigured("v2.5 tests require isolated config.test_settings.")

SIGNATURE = v25.SIGNATURE_CODE
DELEGATE = v25.DELEGATE_CLEARANCE_CODE
TECHNICAL = "Technical Super Admin"
CUSTOM_ONLY = dict(ISOLATED, ACCESS_CONTROL_DELEGATION_POLICY=v25.policy_as_settings(),
                   ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED=True)


class CatalogueV25Tests(SimpleTestCase):
    def test_v25_adds_exactly_the_technical_super_admin_clearance_delegation_binding(self):
        result = v25.validate_catalogue()
        data = result.data
        self.assertEqual(result.base_digest, v24.validate_catalogue().digest)
        self.assertEqual(result.digest, "8b34f74e8c4798438e2952ec9e58d01624907e04eefafc51131dc8da322d4f82")
        self.assertEqual([b["role_name"] for b in data["default_bindings"] if b["permission_code"] == DELEGATE], [TECHNICAL])
        self.assertEqual(dict(result.counts)[TECHNICAL], 15)
        self.assertEqual((len(data["permissions"]), len(data["default_bindings"])), (99, 111))
        others = [b for b in data["default_bindings"]
                  if b["permission_code"].startswith("access_control.delegate.") and b["permission_code"] != DELEGATE]
        self.assertEqual(others, [])
        self.assertEqual(data["delegation"]["status"], "OFF")  # the catalogue never enables delegation itself
        self.assertEqual(v25.require_local_development_authorization()["record"], v25.OWNER_LOCAL_AUTHORIZATION["record"])
        with self.assertRaises(v25.CatalogueV25ValidationError):
            v25.require_independent_approval()  # stays OPEN

    def test_tampered_or_broader_candidates_are_refused(self):
        raw = (v25.ROOT / v25.DELTA).read_bytes()
        for delta, addendum in ((raw.replace(b"Technical Super Admin", b"Admin"), None), (None, b"tampered"),
                                (raw.replace(b"delegate.clearance", b"delegate.finance"), None)):
            with self.subTest(delta=bool(delta)), self.assertRaises(v25.CatalogueV25ValidationError):
                v25.validate_catalogue(delta_bytes=delta, addendum_bytes=addendum)
        with patch.object(v24, "require_local_development_authorization", side_effect=v24.CatalogueV24ValidationError("x")):
            with self.assertRaises(v25.CatalogueV25ValidationError):
                v25.require_local_development_authorization()  # the v2.4 chain must be authorized too

    def test_reviewed_policy_names_no_predefined_role(self):
        self.assertEqual(v25.policy_as_settings(), {"clearance": {"authority_permission": DELEGATE,
                                                                  "permission_codes": [SIGNATURE], "role_names": []}})
        addendum = (v25.ROOT / v25.ADDENDUM).read_text(encoding="utf-8")
        self.assertIn('"role_names": []', addendum)
        self.assertNotIn('"role_names": ["Student", "Instructor"]', addendum)
        with override_settings(ACCESS_CONTROL_DELEGATION_POLICY=v25.policy_as_settings()):
            scope = approved_scope("clearance")
            self.assertEqual((scope.permission_codes, scope.role_names), (frozenset({SIGNATURE}), frozenset()))
        # The empty list only narrows: malformed or reserved entries still fail closed.
        for bad in ({"clearance": {**v25.policy_as_settings()["clearance"], "permission_codes": []}},
                    {"clearance": {**v25.policy_as_settings()["clearance"], "role_names": ["Admin"]}},
                    {"clearance": {**v25.policy_as_settings()["clearance"], "role_names": None}}):
            with self.subTest(policy=bad), override_settings(ACCESS_CONTROL_DELEGATION_POLICY=bad):
                with self.assertRaises(DelegationPolicyUnavailable):
                    approved_scope("clearance")


@override_settings(**CUSTOM_ONLY)
class CustomRoleOnlyDelegationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = World()  # Technical Super Admin holds access_control.delegate.clearance (and .finance)
        RolePermission.objects.create(role=cls.w.roles["Instructor"], permission=cls.w.perms[SIGNATURE])

    def setUp(self):
        cache.clear()
        self.client = self.signed_in(self.w.technical, TECHNICAL)

    def signed_in(self, account, role_name):
        client = Client(enforce_csrf_checks=True)
        client.force_login(account)
        session = client.session
        session[SESSION_ROLE_KEY] = self.w.roles[role_name].pk
        session.save()
        client.cookies[settings.CSRF_COOKIE_NAME] = TOKEN
        return client

    def post(self, path, body, client=None):
        return (client or self.client).post(ROOT + path, data=json.dumps(body), content_type="application/json",
                                            HTTP_X_CSRFTOKEN=TOKEN)

    def custom_role(self, name="Library Clerk"):
        reply = self.post("access-control/roles/", {"role_name": name, "description": "Library clearance desk",
                                                    "reason": "permission_change"})
        self.assertEqual(reply.status_code, 201, reply.content)
        return Role.objects.get(pk=reply.json()["role_id"])

    def role_change(self, role, code, action="grant", expected=False, reason="permission_change", client=None):
        return self.post(f"role-permissions/roles/{role.pk}/permissions/{self.w.perms[code].pk}/{action}/",
                         {"expected_active": expected, "reason": reason}, client)

    def bindings(self):
        return set(RolePermission.objects.filter(is_active=True, permission__service__service_code="clearance")
                   .values_list("role__role_name", "permission__permission_code"))

    def test_custom_role_receives_exactly_the_signature_code(self):
        clerk = self.custom_role()
        granted = self.role_change(clerk, SIGNATURE)
        self.assertEqual(granted.status_code, 200, granted.content)
        audit = AccessAuditLog.objects.latest("pk")
        self.assertEqual((audit.action, audit.role_id, audit.reason), ("role_permission.grant", clerk.pk, "permission_change"))
        # Custom-role eligible under owner decision 3, but outside the reviewed v2.5 scope.
        for code in ("clearance.organization_requests.sign", "clearance.subject_requests.sign",
                     "clearance.signatories.manage", "finance.payments.record"):
            with self.subTest(code=code):
                self.assertEqual(self.role_change(clerk, code).status_code, 403)
        self.assertEqual(self.role_change(clerk, "access_control.catalogue.read").status_code, 403)  # governance
        revoked = self.role_change(clerk, SIGNATURE, "revoke", True, "access_review")
        self.assertEqual(revoked.status_code, 200, revoked.content)
        self.assertEqual(AccessAuditLog.objects.latest("pk").reason, "access_review")
        self.assertEqual(self.role_change(clerk, SIGNATURE, reason="because I said so").status_code, 400)  # fixed codes
        self.assertFalse(RolePermission.objects.filter(role=clerk, is_active=True).exists())

    def test_predefined_role_bindings_cannot_be_changed(self):
        before = self.bindings()
        for name, action, expected in (("Student", "grant", False), ("Instructor", "revoke", True),
                                       ("Treasurer", "grant", False), ("Admin", "grant", False),
                                       ("SSG Advisor", "grant", False), (TECHNICAL, "grant", False)):
            with self.subTest(role=name):
                reply = self.role_change(self.w.roles[name], SIGNATURE, action, expected)
                self.assertEqual(reply.status_code, 403, reply.content)
        self.assertEqual(self.bindings(), before)  # every Instructor keeps the catalogue default

    def test_account_overrides_are_refused_and_an_existing_explicit_deny_still_wins(self):
        clerk = self.custom_role()
        self.assertEqual(self.role_change(clerk, SIGNATURE).status_code, 200)
        self.assertEqual(self.post(f"access-control/custom-role-assignments/{self.w.student.pk}/{clerk.pk}/assign/",
                                   {"expected_present": False, "reason": "assignment_change"}).status_code, 200)
        permission = self.w.perms[SIGNATURE]
        allow = self.post(f"account-grants/accounts/{self.w.student.pk}/grants/{permission.pk}/",
                          {"role_id": clerk.pk, "expected_active": False, "reason": "permission_change"})
        deny = self.post(f"account-restrictions/accounts/{self.w.student.pk}/overrides/{permission.pk}/",
                         {"action": "deny", "expected_effect": None, "expected_scope_role_id": None,
                          "reason": "policy_enforcement"})
        self.assertEqual((allow.status_code, deny.status_code), (403, 403))
        self.assertFalse(AccountPermission.objects.filter(permission=permission).exists())
        with bind_role_scope(self.w.student.pk, clerk.pk):
            self.assertTrue(has_permission(self.w.student, SIGNATURE))  # through the custom role only
        with bind_role_scope(self.w.student.pk, self.w.roles["Student"].pk):
            self.assertFalse(has_permission(self.w.student, SIGNATURE))  # never as a Student
        # An Explicit Deny recorded earlier (outside delegation) still overrides the custom-role grant.
        AccountPermission.objects.create(account=self.w.student, permission=permission, effect="Deny")
        with bind_role_scope(self.w.student.pk, clerk.pk):
            self.assertFalse(has_permission(self.w.student, SIGNATURE))

    def test_composite_profile_and_active_role_context_are_still_required(self):
        clerk = self.custom_role()
        as_instructor = self.signed_in(self.w.technical, "Instructor")
        self.assertEqual(self.role_change(clerk, SIGNATURE, client=as_instructor).status_code, 403)
        school_admin = self.signed_in(self.w.school_admin, "Admin")
        self.assertEqual(self.role_change(clerk, SIGNATURE, client=school_admin).status_code, 403)
        RolePermission.objects.filter(role=self.w.roles[TECHNICAL], permission=self.w.perms[DELEGATE]).update(is_active=False)
        self.assertEqual(self.role_change(clerk, SIGNATURE).status_code, 403)  # no delegation authority, no grant
        self.assertFalse(RolePermission.objects.filter(role=clerk).exists())
        with override_settings(ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED=False):
            RolePermission.objects.filter(permission=self.w.perms[DELEGATE]).update(is_active=True)
            self.assertEqual(self.role_change(clerk, SIGNATURE).status_code, 403)  # the reviewed switch is required


class ProvisioningV25Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = build_world()  # real Technical Super Admin, phase one and MT-03/MT-04 provisioning

    def provision(self, actor=None, confirm=None):
        return run_command("provision_access_control_v2_5_delegation_local_dev", actor or self.w.actor, confirm)

    def test_exact_definition_binding_receipts_idempotency_and_refusals(self):
        with self.assertRaisesMessage(CommandError, "exact local confirmation"):
            self.provision(confirm="wrong")
        with self.assertRaisesMessage(CommandError, "no self-expansion"):
            self.provision(actor=self.w.technical_holder, confirm=provision.TEST_CONFIRM)
        for name, value in (("ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED", True),
                            ("ACCESS_CONTROL_DELEGATION_POLICY", v25.policy_as_settings()),
                            ("WORKSPACE_SIGNATURES_ENABLED", True)):
            with self.subTest(switch=name), patch.object(settings, name, value, create=True):
                with self.assertRaisesMessage(CommandError, "must be off while provisioning"):
                    self.provision(confirm=provision.TEST_CONFIRM)
        with patch.object(v25, "require_local_development_authorization",
                          side_effect=v25.CatalogueV25ValidationError("not recorded")):
            with self.assertRaisesMessage(CommandError, "not recorded"):
                self.provision(confirm=provision.TEST_CONFIRM)
        rows = (Permission.objects.count(), RolePermission.objects.count(), AccessAuditLog.objects.count())
        self.assertEqual(self.provision(), "NOT_STARTED")
        self.assertEqual(self.provision(confirm=provision.TEST_CONFIRM), "ACTIVATED")
        self.assertEqual(self.provision(), "VERIFIED")
        self.assertEqual(self.provision(confirm=provision.TEST_CONFIRM), "ALREADY_COMPLETE")
        self.assertEqual((Permission.objects.count(), RolePermission.objects.count(), AccessAuditLog.objects.count()),
                         (rows[0] + 1, rows[1] + 1, rows[2] + 2))
        permission = Permission.objects.get(permission_code=DELEGATE)
        self.assertEqual(list(RolePermission.objects.filter(permission=permission).values_list("role__role_name", flat=True)),
                         [TECHNICAL])
        self.assertEqual(set(AccessAuditLog.objects.filter(permission=permission).values_list("action", "reason")),
                         {(provision.PERMISSION_EVENT, "permission_change"), (provision.BINDING_EVENT, "permission_change")})
        self.assertFalse(Permission.objects.filter(permission_code__startswith="access_control.delegate.")
                         .exclude(pk=permission.pk).exists())  # no other delegation authority

    def test_existing_account_override_or_foreign_binding_is_refused(self):
        self.assertEqual(self.provision(confirm=provision.TEST_CONFIRM), "ACTIVATED")
        permission = Permission.objects.get(permission_code=DELEGATE)
        foreign = RolePermission.objects.create(role=Role.objects.get(role_name="Admin"), permission=permission)
        with self.assertRaisesMessage(CommandError, "incomplete, foreign or unattributed"):
            self.provision()
        foreign.delete()
        AccountPermission.objects.create(account=self.w.actor, permission=permission, effect="Deny")
        with self.assertRaisesMessage(CommandError, "Account-level overrides"):
            self.provision()


class FrameworkAllowlistV25Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = build_world()
        cls.second = cls.w.account("0031002", "Instructor")
        cls.third = cls.w.account("0031003", "Instructor")

    @staticmethod
    def configure(operation, target):
        # The framework gates are test settings; the provisioning command must run WITHOUT override_settings
        # (it verifies settings.SETTINGS_MODULE, which override_settings hides).
        with override_settings(**GATES):
            return configure(operation, target)

    def test_the_v25_binding_is_accepted_only_with_its_authorized_catalogue(self):
        self.assertEqual(framework_roles.AUTHORIZED_EXTRA_BINDINGS[DELEGATE], "catalogue-v2.5")
        # Before v2.5 provisioning, a failing v2.5 catalogue does not affect the v2.4 binding.
        with patch.object(v25, "require_local_development_authorization",
                          side_effect=v25.CatalogueV25ValidationError("x")):
            self.configure("grant-technical-super-admin", self.second)
        self.configure("revoke-technical-super-admin", self.second)
        self.assertEqual(run_command("provision_access_control_v2_5_delegation_local_dev", self.w.actor,
                                     provision.TEST_CONFIRM), "ACTIVATED")
        self.configure("grant-technical-super-admin", self.second)  # verified, never recreated
        self.assertIn(TECHNICAL, roles_of(self.second))
        before = state()
        with patch.object(v25, "require_local_development_authorization",
                          side_effect=v25.CatalogueV25ValidationError("x")):
            with self.assertRaises(RoleChangeUnavailable):
                self.configure("grant-technical-super-admin", self.third)
        self.assertEqual(state(), before)
        Permission.objects.filter(permission_code=DELEGATE).update(description="Changed outside governance")
        with self.assertRaises(RoleChangeUnavailable):
            self.configure("grant-technical-super-admin", self.third)
        self.assertFalse(AccountRole.objects.filter(account=self.third, role__role_name=TECHNICAL).exists())
