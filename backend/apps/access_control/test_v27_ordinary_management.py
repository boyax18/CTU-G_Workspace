"""Catalogue v2.7 ordinary-permission management by catalogue classification ("Full Technical Super Admin Authority"
and "Final Access Control Management Simplification").

Run: python manage.py test apps.access_control.test_v27_ordinary_management --settings=config.test_settings --noinput

Disposable MySQL only. Covers:
- the pinned v2.7 catalogue (exactly the three reviewed operations: the management model, the nine ordinary account
  codes and the appointment eligibility; nothing else changes), the classification (ordinary, governance, blocked,
  unclassified: fail closed; root governance namespaces as a backstop), the owner's local-development record and the
  still-OPEN independent approval;
- the server policy switch: absent = legacy v2.6 behaviour unchanged; exact = v2.7; anything else or the protected
  executor refuses every change;
- through the real HTTP routes: own-role (Instructor) bindings, Admin, Treasurer, SSG Advisor and custom roles, every
  service, Allow and Deny overrides including the acting account, a newly registered ordinary permission without any
  delegation change, the Permission Catalogue and the server-computed reasons;
- the protections that stay: the framework-only Technical Super Admin role, governance/blocked/unclassified codes,
  custom roles never holding governance codes, Explicit Deny precedence, active role context, appointment evidence,
  framework and unapproved accounts, unauthorized actors, fixed reason codes and the audit;
- Treasurer and SSG Advisor appointment decisions (eligibility, confirmation, reason codes, receipts, sessions, the
  per-request re-check, never independent verification) and the narrowed D-111 override guard;
- custom-role deletion only without any reference (audit history included);
- the v2.7 provisioning command, the readiness check and the MT-04 tolerance of audited changes.
"""

from hashlib import sha256
import inspect
import json
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.test import Client, SimpleTestCase, TestCase, override_settings

from apps.accounts.active_role_context import SESSION_ROLE_KEY, bind_role_scope
from apps.accounts.models import Account

from . import activation_readiness as readiness
from . import delegation
from .audit import record_access_audit_receipt
from .catalogue import validation_v2_6 as v26
from .catalogue import validation_v2_7 as v27
from .catalogue.validation_v2_2 import _thaw as v22_thaw
from .delegation import DelegationPolicyUnavailable, ordinary_management_enabled
from .management.commands import provision_access_control_v2_5_delegation_local_dev as provision_v25
from .management.commands import provision_access_control_v2_6_delegation_local_dev as provision_v26
from .management.commands import provision_access_control_v2_7_local_dev as provision_v27
from .models import (
    AccessAuditLog, AccountPermission, AccountRole, OrdinaryAppointment, Permission, Role, RolePermission, Service,
)
from .ordinary_role_runtime import verified_ordinary_roles_for
from .services import has_permission
from .test_mt03_access_control_management import ROOT, TOKEN, counter
from .test_mt03_activation_readiness import build_world, run_command
from .test_v26_ordinary_delegation import (
    ASSIGNMENTS, CATALOGUE, COURSES, ONBOARDING, PROFILE, SIGNATURE, TECHNICAL, V26, V26World,
)

if (not getattr(settings, "REGISTRATION_TEST_DATABASE", "").startswith("test_ctug_registration_")
        or settings.TEST_RUNNER != "config.test_runner.IsolatedMySQLRunner"):
    raise ImproperlyConfigured("v2.7 tests require isolated config.test_settings.")

V27 = dict(V26, ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=v27.policy_as_settings())
PAYMENTS = "finance.payments.record"
GOV_READ = "access_control.catalogue.read"
ROLE_MANAGE = "access_control.role_permissions.manage"
ACCOUNT_MANAGE = "access_control.account_permissions.manage"
BLOCKED = "clearance.messages.send"          # catalogue: ORD, readiness B, blocked
UNKNOWN = "clearance.unregistered.thing"     # stored, but no catalogue definition
MISPLACED = "academic.advisees.read"         # catalogue service academic, stored under clearance
NEW = "announcements.read"                   # catalogue ORD P in a service the world has not registered yet
APPROVE = "accounts.registration_requests.approve"           # reclassified ordinary school account management
SUSPEND = "accounts.school_accounts.suspend"
GOV_EVENTS = "accounts.authentication_events.governance.read"  # stays governance
ORDINARY_ASSIGN = v27.ORDINARY_ASSIGNMENT_CODE
APPOINTMENTS = dict(WORKSPACE_ROLE_ASSIGNMENT_ENABLED=True, WORKSPACE_ORDINARY_ROLE_ASSIGNMENT_ENABLED=True,
                    WORKSPACE_ORDINARY_APPOINTMENT_RUNTIME_ENFORCEMENT_ENABLED=True)


def mutated(change):
    """The pinned delta re-serialized after ``change(delta)`` (same formatting as the pinned file)."""
    delta = json.loads((v27.ROOT / v27.DELTA).read_bytes())
    change(delta)
    return (json.dumps(delta, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


class CatalogueV27Tests(SimpleTestCase):
    def test_v27_applies_exactly_the_three_reviewed_operations(self):
        result, base = v27.validate_catalogue(), v26.validate_catalogue()
        data, before = result.data, base.data
        self.assertEqual(result.base_digest, base.digest)
        self.assertEqual(result.digest, "142fcb13c7b9b4d622feccdc6069e309c9ec356a6f1c897b93d6e1c20164b243")
        self.assertEqual((len(data["permissions"]), len(data["default_bindings"])), (99, 112))
        changed = {key for key in data if key not in before or data[key] != before[key]}
        self.assertEqual(changed, {"ordinary_management", "composition", "permissions", "role_eligibility",
                                   "schema_version", "manifest_version", "source_revision", "revision"})
        old = {p["permission_code"]: p for p in before["permissions"]}
        differing = {p["permission_code"] for p in data["permissions"] if dict(p) != dict(old[p["permission_code"]])}
        self.assertEqual(differing, set(v27.RECLASSIFIED))
        self.assertTrue(all(p["grant_protection"] == "ORD" and p["service_code"] == "accounts"
                            for p in data["permissions"] if p["permission_code"] in v27.RECLASSIFIED))
        self.assertFalse(any(code.startswith("access_control.") for code in v27.RECLASSIFIED))
        eligibility = {e["role_name"]: e["requirement"] for e in data["role_eligibility"]}
        self.assertEqual({name: eligibility[name] for name in ("Treasurer", "SSG Advisor")}, v27.APPOINTMENT_ELIGIBILITY)
        self.assertIs(data["composition"]["authorization"]["self_and_assigned_role_ordinary_mutations_allowed"], True)
        appointment = data["ordinary_management"]["appointment"]
        self.assertEqual((appointment["method"], appointment["authority"], appointment["self_appointment_allowed"],
                          appointment["independent_verification_required"]),
                         ("technical_super_admin_decision", ORDINARY_ASSIGN, False, False))
        self.assertEqual(dict(data["ordinary_management"]["authority"]),
                         {"role_permissions": ROLE_MANAGE, "account_overrides": ACCOUNT_MANAGE})
        self.assertEqual(list(data["ordinary_management"]["framework_only_roles"]), [TECHNICAL])
        self.assertIs(data["composition"]["application_super_admin"]["per_service_delegation_required"], False)
        self.assertEqual((data["delegation"]["status"], data["delegation"]["wildcards_allowed"]), ("OFF", False))

    def test_classification_is_exact_and_fails_closed(self):
        classes = v27.classes_of(v27.validate_catalogue().data)
        counts = {}
        for _service, kind in classes.values():
            counts[kind] = counts.get(kind, 0) + 1
        self.assertEqual(counts, {"ordinary": 66, "governance": 30, "blocked": 3})
        for code, service, expected in ((CATALOGUE, "academic", "ordinary"), (PAYMENTS, "finance", "ordinary"),
                                        (APPROVE, "accounts", "ordinary"), (SUSPEND, "accounts", "ordinary"),
                                        ("accounts.profile.self.update", "accounts", "ordinary"),
                                        (GOV_EVENTS, "accounts", "governance"),
                                        ("accounts.school_accounts.recover", "accounts", "governance"),
                                        (ORDINARY_ASSIGN, "access_control", "governance"),
                                        ("access_control.roles.custom.manage", "access_control", "governance"),
                                        (APPROVE, "access_control", "unclassified"),
                                        (COURSES, "academic", "ordinary"), (NEW, "announcements", "ordinary"),
                                        (GOV_READ, "access_control", "governance"),
                                        ("accounts.school_accounts.provision", "accounts", "governance"),
                                        (BLOCKED, "clearance", "blocked"), ("reports.financial.export", "reports", "blocked"),
                                        (UNKNOWN, "clearance", "unclassified"), (MISPLACED, "clearance", "unclassified"),
                                        (None, "clearance", "unclassified"), (CATALOGUE, None, "unclassified")):
            with self.subTest(code=code, service=service):
                self.assertEqual(v27.classify(code, service), expected)
        with patch.object(v27, "_classes", side_effect=v27.CatalogueV27ValidationError("x")):
            self.assertEqual(v27.classify(CATALOGUE, "academic"), "unclassified")  # no valid catalogue: nothing
        # Backstop: an ORD definition in a root governance namespace is still governance.
        data = json.loads(json.dumps(v22_thaw(v27.validate_catalogue().data)))
        data["permissions"].append({**data["permissions"][0], "permission_code": "security.keys.rotate",
                                    "service_code": "security", "module_name": "keys", "grant_protection": "ORD",
                                    "readiness": "P"})
        self.assertEqual(v27.classes_of(data)["security.keys.rotate"], ("security", "governance"))
        for value in ("access_control", "Access Control", "AUTHENTICATION", "admin"):
            self.assertTrue(v27.in_governance_namespace(value))
        self.assertFalse(v27.in_governance_namespace("accounts"))

    def test_tampered_or_broader_candidates_are_refused(self):
        raw = (v27.ROOT / v27.DELTA).read_bytes()
        self.assertEqual(mutated(lambda d: None), raw)  # the helper reproduces the pinned bytes exactly
        for delta, addendum in ((raw.replace(b'"own_role_restriction": false', b'"own_role_restriction": true'), None),
                                (None, b"tampered")):
            with self.subTest(delta=bool(delta)), self.assertRaises(v27.CatalogueV27ValidationError):
                v27.validate_catalogue(delta_bytes=delta, addendum_bytes=addendum)

        def model(key, value):
            return lambda d: d["operations"][0]["ordinary_management"].__setitem__(key, value)

        def codes(*extra):
            return lambda d: d["operations"][1]["permission_codes"].extend(extra)
        # Even with matching pins, only the exact reviewed operations are accepted (never a broader one).
        for name, change in (("framework roles", model("framework_only_roles", [])),
                             ("protected", model("protected", ["GOV"])),
                             ("allowlist", model("per_code_allowlist", True)),
                             ("namespaces", model("governance_namespaces", ["admin"])),
                             ("self appointment", lambda d: d["operations"][0]["ordinary_management"]["appointment"]
                              .__setitem__("self_appointment_allowed", True)),
                             ("root code", codes("access_control.catalogue.read")),
                             ("blocked code", codes("accounts.school_accounts.provision")),
                             ("governance events", codes(GOV_EVENTS)),
                             ("fewer codes", lambda d: d["operations"][1]["permission_codes"].pop()),
                             ("admin eligibility", lambda d: d["operations"][2]["role_eligibility"].__setitem__("Admin", "x")),
                             ("order", lambda d: d["operations"].reverse()),
                             ("dropped operation", lambda d: d["operations"].pop())):
            broader = mutated(change)
            self.assertNotEqual(broader, raw)
            with self.subTest(change=name), patch.object(v27, "DELTA_SHA256", sha256(broader).hexdigest()), \
                    self.assertRaises(v27.CatalogueV27ValidationError):
                v27.validate_catalogue(delta_bytes=broader)
        # Matching code constants cannot widen it either: the reviewed invariants hold whatever the list says.
        for code in ("access_control.catalogue.read", "accounts.school_accounts.provision", GOV_EVENTS):
            with self.subTest(constant=code), patch.object(v27, "RECLASSIFIED", (*v27.RECLASSIFIED, code)), \
                    patch.object(v27, "OPERATIONS", [v27.OPERATION, {**v27.RECLASSIFY_OPERATION, "permission_codes": [
                        *v27.RECLASSIFIED, code]}, v27.ELIGIBILITY_OPERATION]), \
                    patch.object(v27, "DELTA_SHA256", sha256(mutated(codes(code))).hexdigest()), \
                    self.assertRaises(v27.CatalogueV27ValidationError):
                v27.validate_catalogue(delta_bytes=mutated(codes(code)))

    def test_owner_local_authorization_is_recorded_and_independent_approval_stays_open(self):
        self.assertEqual(v27.require_local_development_authorization()["record"], v27.OWNER_LOCAL_AUTHORIZATION["record"])
        self.assertTrue(v27.runtime_authorized())
        with self.assertRaises(v27.CatalogueV27ValidationError):
            v27.require_independent_approval()
        with patch.object(v27, "OWNER_LOCAL_AUTHORIZATION", None):
            self.assertFalse(v27.runtime_authorized())
            with self.assertRaises(v27.CatalogueV27ValidationError):
                v27.require_local_development_authorization()
        with self.assertRaises(v27.CatalogueV27ValidationError):
            v27.require_local_development_authorization({**v27.OWNER_LOCAL_AUTHORIZATION, "delta_sha256": "0" * 64})
        with patch.object(v26, "OWNER_LOCAL_AUTHORIZATION", None), self.assertRaises(v27.CatalogueV27ValidationError):
            v27.require_local_development_authorization()  # the chain it extends must be authorized too

    def test_policy_switch_is_exact_and_fails_closed(self):
        self.assertEqual(v27.policy_as_settings(), {"revision": "catalogue-v2.7",
                                                    "model": "ordinary_catalogue_classification",
                                                    "framework_only_roles": [TECHNICAL]})
        with override_settings(ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=None):
            self.assertIs(ordinary_management_enabled(), False)             # absent: legacy scopes unchanged
        with override_settings(ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY={}):
            self.assertIs(ordinary_management_enabled(), False)
        with override_settings(ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=v27.policy_as_settings(),
                               WORKSPACE_P3C6_REQUIRE_VERIFIED_WRITER=False):
            self.assertIs(ordinary_management_enabled(), True)
        bad = ({**v27.policy_as_settings(), "framework_only_roles": []}, {"revision": "catalogue-v2.7"}, "on", True,
               {**v27.policy_as_settings(), "extra": 1})
        for value in bad:
            with self.subTest(value=value), override_settings(ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=value), \
                    self.assertRaises(DelegationPolicyUnavailable):
                ordinary_management_enabled()
        with override_settings(ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=v27.policy_as_settings(),
                               WORKSPACE_P3C6_REQUIRE_VERIFIED_WRITER=True), self.assertRaises(DelegationPolicyUnavailable):
            ordinary_management_enabled()                                      # never the protected executor
        with override_settings(ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=v27.policy_as_settings(),
                               WORKSPACE_P3C6_REQUIRE_VERIFIED_WRITER=False), \
                patch.object(v27, "runtime_authorized", return_value=False), self.assertRaises(DelegationPolicyUnavailable):
            ordinary_management_enabled()                                      # never without the owner's record
        self.assertTrue(delegation.is_framework_only_role("technical super-admin"))
        self.assertTrue(delegation.is_framework_only_role("Super Admin"))
        self.assertFalse(delegation.is_framework_only_role("Admin"))


class V27World(V26World):
    """The v2.6 world plus a blocked, an unknown and a misplaced stored code and framework/unapproved accounts."""

    def __init__(self):
        super().__init__()
        for code in (BLOCKED, UNKNOWN, MISPLACED):
            self.perms[code] = Permission.objects.create(service=self.clearance, permission_code=code,
                                                         permission_name=code, module_name="clearance", action_name="act")
        self.advisor = self.account("V27-ADV", "Instructor", "SSG Advisor", name=("Ari", "Advisor"))
        self.framework = Account.objects.create(school_id="V27-STAFF", request_status="Approved", is_active=True,
                                                is_staff=True)
        AccountRole.objects.create(account=self.framework, role=self.roles["Student"])
        self.pending = self.account("V27-PEND", "Student")
        Account.objects.filter(pk=self.pending.pk).update(request_status="Pending")
        accounts = Service.objects.get(service_code="accounts")
        for code, module in ((APPROVE, "registration_requests"), (SUSPEND, "school_accounts"),
                             (GOV_EVENTS, "authentication_events")):
            self.perms[code] = Permission.objects.create(service=accounts, permission_code=code, permission_name=code,
                                                         module_name=module, action_name=code.rsplit(".", 1)[1])
        for code in (APPROVE, SUSPEND):
            RolePermission.objects.create(role=self.roles["Admin"], permission=self.perms[code])
        self.perms[ORDINARY_ASSIGN] = Permission.objects.create(
            service=self.access, permission_code=ORDINARY_ASSIGN, permission_name="Manage ordinary extra roles",
            module_name="ordinary_role_assignments", action_name="manage")
        RolePermission.objects.create(role=self.roles[TECHNICAL], permission=self.perms[ORDINARY_ASSIGN])


@override_settings(**V27)
class OrdinaryManagementV27Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = V27World()

    def setUp(self):
        cache.clear()
        self.client = self.signed_in(self.w.technical, TECHNICAL)

    # ---- helpers (the real HTTP routes) ----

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

    def role_change(self, role, code, action="grant", expected=False, reason="permission_change", client=None):
        return self.post(f"role-permissions/roles/{role.pk}/permissions/{self.w.perms[code].pk}/{action}/",
                         {"expected_active": expected, "reason": reason}, client)

    def listing(self, role, client=None):
        reply = (client or self.client).get(ROOT + f"role-permissions/roles/{role.pk}/permissions/")
        self.assertEqual(reply.status_code, 200, reply.content)
        return {p["permission_code"]: p for p in reply.json()["permissions"]}

    def restrict(self, account, code, action="deny", expected=None, scope=None, reason="policy_enforcement"):
        return self.post(f"account-restrictions/accounts/{account.pk}/overrides/{self.w.perms[code].pk}/",
                         {"action": action, "expected_effect": expected, "expected_scope_role_id": scope,
                          "reason": reason})

    def allow(self, account, code, role, reason="permission_change"):
        return self.post(f"account-grants/accounts/{account.pk}/grants/{self.w.perms[code].pk}/",
                         {"role_id": role.pk, "expected_active": False, "reason": reason})

    def row(self, account, code, kind="restrictions"):
        path = f"account-{kind}/accounts/{account.pk}/{'overrides' if kind == 'restrictions' else 'grants'}/"
        reply = self.client.get(ROOT + path)
        if reply.status_code != 200:
            return reply.status_code
        return next(p for p in reply.json()["permissions"] if p["permission_code"] == code)

    def has(self, account, role_name, code):
        with bind_role_scope(account.pk, self.w.roles[role_name].pk):
            return has_permission(account, code)

    def bound(self, role_name, code):
        return RolePermission.objects.filter(role=self.w.roles[role_name], permission=self.w.perms[code],
                                             is_active=True).exists()

    # ---- role permissions ----

    def test_own_instructor_role_is_manageable_while_holding_it(self):
        instructor = self.w.roles["Instructor"]
        self.assertTrue(AccountRole.objects.filter(account=self.w.technical, role=instructor).exists())
        rows = self.listing(instructor)
        self.assertEqual((rows[SIGNATURE]["change_allowed"], rows[SIGNATURE]["restriction"]), (True, None))
        before = AccessAuditLog.objects.count()
        self.assertEqual(self.role_change(instructor, SIGNATURE, "revoke", True, "access_review").status_code, 200)
        self.assertFalse(self.has(self.w.instructor, "Instructor", SIGNATURE))
        self.assertFalse(self.has(self.w.technical, "Instructor", SIGNATURE))      # the actor's own access too
        self.assertEqual(self.role_change(instructor, SIGNATURE, "grant", False, "correction").status_code, 200)
        self.assertTrue(self.has(self.w.technical, "Instructor", SIGNATURE))
        audit = list(AccessAuditLog.objects.order_by("-pk")[:2].values_list("action", "reason", "role_id", "actor_account_id"))
        self.assertEqual(audit, [("role_permission.grant", "correction", instructor.pk, self.w.technical.pk),
                                 ("role_permission.revoke", "access_review", instructor.pk, self.w.technical.pk)])
        self.assertEqual(AccessAuditLog.objects.count(), before + 2)
        self.assertEqual(self.role_change(instructor, SIGNATURE, "revoke", True, "free text").status_code, 400)

    def test_admin_treasurer_advisor_and_custom_roles_across_services(self):
        for role_name, code, action, expected in (("Admin", CATALOGUE, "revoke", True), ("Admin", CATALOGUE, "grant", False),
                                                   ("Admin", PAYMENTS, "grant", False),
                                                   ("Treasurer", PROFILE, "grant", False),
                                                   ("SSG Advisor", ASSIGNMENTS, "grant", False),
                                                   ("Student", PAYMENTS, "grant", False),
                                                   ("Instructor", COURSES, "grant", False),
                                                   ("Student", ONBOARDING, "revoke", True)):
            with self.subTest(role=role_name, code=code, action=action):
                reply = self.role_change(self.w.roles[role_name], code, action, expected)
                self.assertEqual(reply.status_code, 200, reply.content)
                self.assertIs(self.bound(role_name, code), action == "grant")
        created = self.post("access-control/roles/", {"role_name": "Finance Clerk", "description": "Finance helpers",
                                                      "reason": "permission_change"})
        self.assertEqual(created.status_code, 201, created.content)
        clerk = Role.objects.get(pk=created.json()["role_id"])
        self.assertEqual(self.listing(clerk)[PAYMENTS]["restriction"], None)         # not only base-role codes now
        self.assertEqual(self.role_change(clerk, PAYMENTS).status_code, 200)
        self.assertEqual(self.role_change(clerk, CATALOGUE).status_code, 200)
        Role.objects.filter(pk=clerk.pk).update(is_active=False)
        self.assertEqual(self.listing(clerk)[SIGNATURE]["restriction"], "inactive_role")
        self.assertEqual(self.role_change(clerk, SIGNATURE).status_code, 403)

    def test_protected_roles_and_permissions_stay_refused(self):
        technical = self.w.roles[TECHNICAL]
        rows = self.listing(technical)
        self.assertTrue(all(r["restriction"] == "framework_role" and not r["change_allowed"] for r in rows.values()))
        roles = {r["role_name"]: r["protected"] for r in self.client.get(ROOT + "role-permissions/roles/").json()["roles"]}
        self.assertEqual({name for name, protected in roles.items() if protected}, {TECHNICAL})
        student, admin = self.listing(self.w.roles["Student"]), self.listing(self.w.roles["Admin"])
        for code, reason in ((GOV_READ, "governance"), (ROLE_MANAGE, "governance"), (BLOCKED, "blocked"),
                             (UNKNOWN, "unclassified"), (MISPLACED, "unclassified")):
            with self.subTest(code=code):
                self.assertEqual((student[code]["change_allowed"], student[code]["restriction"]), (False, reason))
                self.assertEqual(admin[code]["restriction"], reason)
        bindings = RolePermission.objects.count()
        for role_name, code, action, expected in ((TECHNICAL, CATALOGUE, "grant", False), (TECHNICAL, ROLE_MANAGE, "revoke", True),
                                                   ("Admin", GOV_READ, "grant", False), ("Student", GOV_READ, "grant", False),
                                                   ("Student", BLOCKED, "grant", False), ("Student", UNKNOWN, "grant", False),
                                                   ("Student", MISPLACED, "grant", False)):
            with self.subTest(role=role_name, code=code):
                self.assertEqual(self.role_change(self.w.roles[role_name], code, action, expected).status_code, 403)
        self.assertEqual(RolePermission.objects.count(), bindings)
        self.assertTrue(self.bound(TECHNICAL, ROLE_MANAGE))                          # its own authority is untouched

    def test_newly_registered_ordinary_permission_is_manageable_without_delegation_changes(self):
        policy = (dict(settings.ACCESS_CONTROL_DELEGATION_POLICY), dict(settings.ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY))
        service = Service.objects.create(service_code="announcements", service_name="Announcements")
        self.w.perms[NEW] = Permission.objects.create(service=service, permission_code=NEW, permission_name="Read",
                                                      module_name="announcements", action_name="read")
        self.assertEqual(self.listing(self.w.roles["Student"])[NEW]["restriction"], None)
        self.assertEqual(self.role_change(self.w.roles["Student"], NEW).status_code, 200)
        self.assertTrue(self.has(self.w.student, "Student", NEW))
        self.assertEqual(self.allow(self.w.instructor, NEW, self.w.roles["Instructor"]).status_code, 200)
        self.assertTrue(self.has(self.w.instructor, "Instructor", NEW))
        self.assertEqual(policy, (dict(settings.ACCESS_CONTROL_DELEGATION_POLICY),
                                  dict(settings.ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY)))  # nothing widened
        Service.objects.filter(pk=service.pk).update(is_active=False)
        self.assertEqual(self.listing(self.w.roles["Student"])[NEW]["restriction"], "service_inactive")
        self.assertEqual(self.role_change(self.w.roles["Student"], NEW, "revoke", True).status_code, 403)

    # ---- account overrides ----

    def test_allow_and_deny_on_the_acting_account(self):
        me = self.w.technical
        self.assertTrue(self.has(me, "Instructor", CATALOGUE))
        self.assertEqual(self.row(me, CATALOGUE)["restriction"], None)              # self is listed now
        self.assertEqual(self.restrict(me, CATALOGUE).status_code, 200)
        self.assertFalse(self.has(me, "Instructor", CATALOGUE))                     # Explicit Deny wins, own access
        self.assertFalse(self.has(me, "Admin", CATALOGUE))
        self.assertEqual(self.restrict(me, CATALOGUE, "remove_deny", "Deny", reason="correction").status_code, 200)
        self.assertTrue(self.has(me, "Instructor", CATALOGUE))
        instructor = self.w.roles["Instructor"]
        grants = self.row(me, PROFILE, "grants")
        self.assertIn(instructor.pk, grants["grant_role_ids"])
        self.assertNotIn(self.w.roles[TECHNICAL].pk, grants["grant_role_ids"])     # never a framework-only scope
        self.assertNotIn(instructor.pk, grants["inherited_role_ids"])               # the effective result is explained
        self.assertIn(instructor.pk, self.row(me, CATALOGUE, "grants")["inherited_role_ids"])
        self.assertEqual(self.allow(me, PROFILE, instructor).status_code, 200)
        self.assertTrue(self.has(me, "Instructor", PROFILE))
        self.assertFalse(self.has(me, "Admin", PROFILE))                            # role-scoped
        self.assertEqual(self.restrict(me, PROFILE, "revoke_grant", "Grant", instructor.pk).status_code, 200)
        self.assertFalse(self.has(me, "Instructor", PROFILE))
        self.assertEqual(self.allow(me, PROFILE, self.w.roles[TECHNICAL]).status_code, 403)
        # The governance authority that defines the profile can never be overridden, not even by its holder.
        for code in (ROLE_MANAGE, ACCOUNT_MANAGE, GOV_READ):
            with self.subTest(code=code):
                self.assertEqual(self.row(me, code)["restriction"], "governance")
                self.assertEqual(self.restrict(me, code).status_code, 403)
                self.assertEqual(self.allow(me, code, self.w.roles["Admin"]).status_code, 403)
        self.assertFalse(AccountPermission.objects.filter(account=me, is_active=True).exists())
        receipts = list(AccessAuditLog.objects.filter(target_account=me).order_by("pk").values_list("action", "reason"))
        self.assertEqual(receipts, [("account_permission.deny", "policy_enforcement"),
                                    ("account_permission.deny.deactivate", "correction"),
                                    ("account_permission.grant", "permission_change"),
                                    ("account_permission.grant.deactivate", "policy_enforcement")])

    def test_override_targets_and_appointment_evidence(self):
        for account in (self.w.school_admin, self.w.technical_only, self.w.treasurer, self.w.advisor):
            with self.subTest(account=account.school_id):
                self.assertEqual(self.restrict(account, CATALOGUE).status_code, 200)
                self.assertEqual(self.restrict(account, CATALOGUE, "remove_deny", "Deny").status_code, 200)
        treasurer = self.row(self.w.treasurer, PAYMENTS, "grants")
        self.assertEqual(treasurer["grant_role_ids"], [self.w.roles["Student"].pk])  # Treasurer scope: no evidence
        self.assertEqual(self.allow(self.w.treasurer, PAYMENTS, self.w.roles["Treasurer"]).status_code, 403)
        self.assertEqual(self.allow(self.w.advisor, PAYMENTS, self.w.roles["SSG Advisor"]).status_code, 403)
        self.assertEqual(self.allow(self.w.treasurer, PAYMENTS, self.w.roles["Student"]).status_code, 200)
        self.assertEqual(self.allow(self.w.school_admin, PAYMENTS, self.w.roles["Admin"]).status_code, 200)
        # Framework, unapproved and role-less accounts are never targets.
        for account in (self.w.framework, self.w.pending):
            with self.subTest(account=account.school_id):
                self.assertEqual(self.row(account, CATALOGUE), 404)
                self.assertEqual(self.restrict(account, CATALOGUE).status_code, 404)
        self.assertEqual(self.row(self.w.no_role, CATALOGUE)["restriction"], "account_not_eligible")
        self.assertEqual(self.restrict(self.w.no_role, CATALOGUE).status_code, 403)
        search = self.client.get(ROOT + "account-restrictions/accounts/", {"q": "V27"}).json()["accounts"]
        self.assertEqual({a["ctug_id"] for a in search}, {"V27-ADV"})              # no framework or pending account
        self.assertIn("MT03-TSA", {a["ctug_id"] for a in self.client.get(
            ROOT + "account-grants/accounts/", {"q": "MT03"}).json()["accounts"]})  # the actor itself

    def test_explicit_deny_still_wins_over_every_grant(self):
        self.assertEqual(self.restrict(self.w.student, PAYMENTS).status_code, 200)
        self.assertEqual(self.role_change(self.w.roles["Student"], PAYMENTS).status_code, 200)
        self.assertFalse(self.has(self.w.student, "Student", PAYMENTS))
        self.assertTrue(self.has(self.w.second_student, "Student", PAYMENTS))

    # ---- authority, context and escalation ----

    def test_unauthorized_requests_and_context_are_refused(self):
        student = self.w.roles["Student"]
        for client in (self.signed_in(self.w.technical, "Instructor"), self.signed_in(self.w.school_admin, "Admin"),
                       self.signed_in(self.w.student, "Student")):
            self.assertEqual(self.role_change(student, PAYMENTS, client=client).status_code, 403)
            self.assertEqual(self.post(f"account-restrictions/accounts/{self.w.student.pk}/overrides/"
                                       f"{self.w.perms[PAYMENTS].pk}/", {"action": "deny", "expected_effect": None,
                                                                         "expected_scope_role_id": None}, client).status_code, 403)
        RolePermission.objects.filter(role=self.w.roles[TECHNICAL], permission=self.w.perms[ROLE_MANAGE]).update(is_active=False)
        self.assertEqual(self.role_change(student, PAYMENTS).status_code, 403)
        self.assertFalse(self.bound("Student", PAYMENTS))
        AccountPermission.objects.create(account=self.w.technical, permission=self.w.perms[ACCOUNT_MANAGE], effect="Deny")
        self.assertEqual(self.restrict(self.w.student, PAYMENTS).status_code, 403)    # an account Deny wins over TSA
        self.assertFalse(AccountPermission.objects.filter(account=self.w.student).exists())

    def test_misconfigured_policy_refuses_every_change(self):
        with override_settings(ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY={**v27.policy_as_settings(), "framework_only_roles": []}):
            self.assertEqual(self.role_change(self.w.roles["Student"], PAYMENTS).status_code, 503)
            self.assertEqual(self.restrict(self.w.student, PAYMENTS).status_code, 503)
            self.assertEqual(self.listing(self.w.roles["Student"])[PAYMENTS]["restriction"], "not_delegated")
        with patch.object(v27, "runtime_authorized", return_value=False):
            self.assertEqual(self.role_change(self.w.roles["Student"], PAYMENTS).status_code, 503)
        self.assertFalse(self.bound("Student", PAYMENTS))
        self.assertFalse(AccountPermission.objects.exists())

    def test_no_indirect_root_or_governance_escalation(self):
        created = self.post("access-control/roles/", {"role_name": "Helpers", "description": "Ordinary helpers",
                                                      "reason": "permission_change"})
        helpers = Role.objects.get(pk=created.json()["role_id"])
        for code in (GOV_READ, ROLE_MANAGE, BLOCKED, UNKNOWN):
            with self.subTest(code=code):
                self.assertEqual(self.role_change(helpers, code).status_code, 403)    # never governance/blocked
        for name in ("Technical Super Admin", "technical super-admin", "Super Admin", "Admin", "Administrator"):
            with self.subTest(name=name):
                reply = self.post("access-control/roles/", {"role_name": name, "description": "x" * 5,
                                                            "reason": "permission_change"})
                self.assertIn(reply.status_code, (400, 409))
        for role in (self.w.roles[TECHNICAL], self.w.roles["Admin"], self.w.roles["Treasurer"]):
            with self.subTest(role=role.role_name):
                reply = self.post(f"access-control/custom-role-assignments/{self.w.student.pk}/{role.pk}/assign/",
                                  {"expected_present": False, "reason": "assignment_change"})
                self.assertIn(reply.status_code, (403, 404, 409))
        self.assertFalse(AccountRole.objects.filter(account=self.w.student, role__role_name__in=(TECHNICAL, "Admin")).exists())
        # The custom role may be given to the actor itself now; it still carries ordinary codes only.
        epoch = counter(self.w.technical)
        reply = self.post(f"access-control/custom-role-assignments/{self.w.technical.pk}/{helpers.pk}/assign/",
                          {"expected_present": False, "reason": "assignment_change"})
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertEqual(counter(self.w.technical), epoch + 1)                     # D-83: its own sessions end too
        self.assertFalse(RolePermission.objects.filter(role=helpers, permission__service__service_code="access_control").exists())

    def test_custom_role_assignment_to_school_admin_holders(self):
        created = self.post("access-control/roles/", {"role_name": "Event Crew", "description": "Event helpers",
                                                      "reason": "permission_change"})
        crew = created.json()["role_id"]
        rows = {r["school_id"]: r for r in self.client.get(ROOT + "access-control/custom-role-assignments/",
                                                           {"q": "MT03"}).json()["results"]}
        self.assertEqual((rows["MT03-ADMIN"]["manageable"], rows["MT03-ADMIN"]["restriction"]), (True, None))
        self.assertEqual((rows["MT03-TSA"]["is_self"], rows["MT03-TSA"]["manageable"]), (True, True))
        reply = self.post(f"access-control/custom-role-assignments/{self.w.school_admin.pk}/{crew}/assign/",
                          {"expected_present": False, "reason": "assignment_change"})
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertEqual(self.post(f"access-control/custom-role-assignments/{self.w.no_role.pk}/{crew}/assign/",
                                   {"expected_present": False, "reason": "assignment_change"}).status_code, 409)

    def test_permission_catalogue_reports_the_classification(self):
        reply = self.client.get(ROOT + "access-control/permission-catalogue/")
        self.assertEqual(reply.status_code, 200, reply.content)
        body = reply.json()
        self.assertEqual(body["catalogue_version"], "catalogue-v2.7")
        rows = {p["permission_code"]: p for p in body["results"]}
        managed = ["Admin", "Instructor", "SSG Advisor", "Student", "Treasurer"]
        self.assertEqual(rows[PAYMENTS]["delegation"], {"delegable": True, "roles": managed, "custom_roles": True,
                                                        "reason": None, "model": "ordinary_classification"})
        self.assertTrue(rows[PAYMENTS]["custom_role_eligible"])
        for code, protection in ((GOV_READ, "governance"), (BLOCKED, "blocked"), (UNKNOWN, "unclassified"),
                                 (MISPLACED, "unclassified"), (CATALOGUE, "ordinary")):
            with self.subTest(code=code):
                self.assertEqual(rows[code]["protection"], protection)
                if protection != "ordinary":
                    self.assertEqual((rows[code]["delegation"]["delegable"], rows[code]["delegation"]["reason"]),
                                     (False, protection))
                    self.assertFalse(rows[code]["custom_role_eligible"])

    # ---- final simplification: classification, listing details, appointments, deletion ----

    def test_reclassified_account_management_codes_are_ordinary(self):
        admin = self.w.roles["Admin"]
        rows = self.listing(admin)
        self.assertEqual((rows[APPROVE]["classification"], rows[APPROVE]["change_allowed"]), ("ordinary", True))
        self.assertEqual((rows[GOV_EVENTS]["classification"], rows[GOV_EVENTS]["protection"],
                          rows[GOV_EVENTS]["change_allowed"]), ("governance", "governance", False))
        self.assertEqual(self.role_change(admin, SUSPEND, "revoke", True, "access_review").status_code, 200)
        self.assertFalse(self.has(self.w.school_admin, "Admin", SUSPEND))
        self.assertEqual(self.role_change(admin, SUSPEND, "grant", False, "correction").status_code, 200)
        self.assertEqual(self.role_change(admin, GOV_EVENTS).status_code, 403)
        self.assertEqual(self.restrict(self.w.school_admin, APPROVE).status_code, 200)   # ordinary Deny
        self.assertFalse(self.has(self.w.school_admin, "Admin", APPROVE))
        self.assertEqual(self.restrict(self.w.school_admin, GOV_EVENTS).status_code, 403)
        created = self.post("access-control/roles/", {"role_name": "Registrar Aides", "description": "Registration help",
                                                      "reason": "permission_change"})
        aides = Role.objects.get(pk=created.json()["role_id"])
        self.assertEqual(self.role_change(aides, APPROVE).status_code, 200)              # a custom role may hold it
        self.assertEqual(self.role_change(aides, GOV_EVENTS).status_code, 403)
        self.assertEqual(self.role_change(aides, ORDINARY_ASSIGN).status_code, 403)      # never root authority
        with override_settings(ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=None):         # legacy: still governance
            self.assertEqual(self.listing(self.w.roles["Student"])[APPROVE]["restriction"], "governance")
        # The Accounts services keep their own rule (the actor must hold School Admin); the listings say so.
        self.assertEqual((rows[APPROVE]["requires_role"], rows[GOV_EVENTS]["requires_role"]), ("Admin", None))
        self.assertEqual(self.row(self.w.technical, APPROVE, "grants")["requires_role"], "Admin")

    def test_school_admin_service_rule_codes_match_the_accounts_services(self):
        from apps.accounts import account_status, registration_review_api
        from .delegation import SCHOOL_ADMIN_SERVICE_CODES
        self.assertEqual(SCHOOL_ADMIN_SERVICE_CODES, {
            registration_review_api.READ_CODE, registration_review_api.APPROVE_CODE, registration_review_api.REJECT_CODE,
            account_status.READ_CODE, account_status.SUSPEND_CODE, account_status.ACTIVATE_CODE})
        source = inspect.getsource(registration_review_api.RegistrationReviewAPI.require_actor)
        self.assertIn('role__role_name="Admin"', source)
        self.assertTrue(SCHOOL_ADMIN_SERVICE_CODES <= set(v27.RECLASSIFIED))

    def test_role_permission_listing_reports_classification_and_affected_accounts(self):
        reply = self.client.get(ROOT + f"role-permissions/roles/{self.w.roles['Student'].pk}/permissions/").json()
        holders = AccountRole.objects.filter(role=self.w.roles["Student"], account__is_active=True)
        self.assertEqual(reply["holder_count"], holders.values("account_id").distinct().count())
        self.assertEqual(reply["model"], "ordinary_classification")
        rows = {p["permission_code"]: p for p in reply["permissions"]}
        self.assertEqual({rows[c]["classification"] for c in (BLOCKED, UNKNOWN, GOV_READ, PAYMENTS)},
                         {"blocked", "unclassified", "governance", "ordinary"})
        self.assertEqual(rows[BLOCKED]["protection"], "blocked")
        self.assertEqual(rows[UNKNOWN]["protection"], "unclassified")

    def appoint(self, account, slug, decision=True, reason="assignment_change", action="assign", expected=False,
                client=None):
        body = {"expected_present": expected}
        if decision is not None:
            body.update(appointment_confirmed=decision, reason=reason)
        return self.post(f"role-assignments/{account.pk}/ordinary/{slug}/{action}/", body, client)

    @override_settings(**APPOINTMENTS)
    def test_appointment_decisions_for_treasurer_and_ssg_advisor(self):
        listing = self.client.get(ROOT + "role-assignments/ordinary/").json()
        self.assertEqual(listing["appointment"], "decision")
        rows = {r["school_id"]: r for r in listing["results"]}
        self.assertEqual((rows["V26-STU2"]["treasurer_action"], rows["MT03-INST"]["advisor_action"]), ("assign", "assign"))
        self.assertNotIn("MT03-TSA", rows)                                                # never the actor itself
        self.assertNotIn("MT03-ADMIN", rows)                                              # Admin holders conflict
        target, epoch, before = self.w.second_student, counter(self.w.second_student), AccessAuditLog.objects.count()
        self.assertEqual(self.appoint(target, "treasurer", decision=None).status_code, 503)  # no evidence, no decision
        self.assertEqual(self.appoint(target, "treasurer", decision=False).status_code, 404)  # not confirmed
        self.assertEqual(self.appoint(target, "treasurer", reason="free text").status_code, 404)
        self.assertEqual(self.appoint(target, "treasurer", reason="permission_change").status_code, 404)
        self.assertEqual(AccessAuditLog.objects.count(), before)
        reply = self.appoint(target, "treasurer", reason="access_review")
        self.assertEqual(reply.status_code, 200, reply.content)
        row = AccountRole.objects.get(account=target, role=self.w.roles["Treasurer"])
        receipts = list(AccessAuditLog.objects.filter(pk__gt=0).order_by("-pk")[:2].values_list(
            "action", "reason", "actor_account_id", "target_account_id", "new_value"))
        snapshot = {"account_id": target.pk, "role_id": self.w.roles["Treasurer"].pk, "account_role_id": row.pk}
        self.assertEqual(receipts, [("account.role.assign", "assignment_change", self.w.technical.pk, target.pk, snapshot),
                                    ("account.appointment.decide", "access_review", self.w.technical.pk, target.pk, snapshot)])
        self.assertEqual(counter(target), epoch + 1)                                      # D-83: sessions end
        self.assertEqual(verified_ordinary_roles_for(target.pk), frozenset({"Treasurer"}))
        self.assertTrue(self.has(target, "Treasurer", SIGNATURE))                         # Treasurer bindings apply
        self.assertFalse(self.has(target, "Student", SIGNATURE))
        # The pre-existing Treasurer has no decision or evidence: its Treasurer privileges stay excluded.
        self.assertNotIn("Treasurer", verified_ordinary_roles_for(self.w.treasurer.pk))
        self.assertFalse(self.has(self.w.treasurer, "Treasurer", SIGNATURE))
        # SSG Advisor for an eligible Instructor; never for the actor, an Admin holder or the wrong base role.
        self.assertEqual(self.appoint(self.w.instructor, "ssg-advisor").status_code, 200)
        self.assertEqual(verified_ordinary_roles_for(self.w.instructor.pk), frozenset({"SSG Advisor"}))
        for account, slug in ((self.w.technical, "ssg-advisor"), (self.w.school_admin, "ssg-advisor"),
                              (self.w.student, "ssg-advisor"), (self.w.instructor, "treasurer")):
            with self.subTest(account=account.school_id, slug=slug):
                self.assertEqual(self.appoint(account, slug).status_code, 409)
        # A role-scoped Allow under the appointed Treasurer is now possible; an unappointed one stays refused.
        self.assertEqual(self.allow(target, PAYMENTS, self.w.roles["Treasurer"]).status_code, 200)
        self.assertTrue(self.has(target, "Treasurer", PAYMENTS))
        self.assertEqual(self.allow(self.w.treasurer, PAYMENTS, self.w.roles["Treasurer"]).status_code, 403)
        # Revocation removes the assignment; a later assignment needs a new decision (the old one names the old row).
        self.assertEqual(self.appoint(target, "treasurer", decision=None, action="revoke", expected=True).status_code, 200)
        self.assertFalse(self.has(target, "Treasurer", PAYMENTS))
        AccountRole.objects.create(account=target, role=self.w.roles["Treasurer"], assigned_by=self.w.technical)
        self.assertNotIn("Treasurer", verified_ordinary_roles_for(target.pk))
        # Without the verified v2.7 policy no decision is accepted, and recorded decisions stop counting.
        with override_settings(ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=None):
            self.assertEqual(verified_ordinary_roles_for(self.w.instructor.pk), frozenset())
            AccountRole.objects.filter(account=target, role=self.w.roles["Treasurer"]).delete()
            self.assertEqual(self.appoint(target, "treasurer").status_code, 503)
        self.assertFalse(OrdinaryAppointment.objects.exists())                         # never recorded as evidence

    @override_settings(**APPOINTMENTS)
    def test_decision_receipts_cannot_be_forged_or_reused(self):
        target = self.w.second_student
        role = AccountRole.objects.create(account=target, role=self.w.roles["Treasurer"], assigned_by=self.w.technical)
        with transaction.atomic():
            record_access_audit_receipt(actor=self.w.technical_only, action="account.appointment.decide", target=target,
                                        role=self.w.roles["Treasurer"], old_value=None, reason="assignment_change",
                                        new_value={"account_id": target.pk, "role_id": self.w.roles["Treasurer"].pk,
                                                   "account_role_id": role.pk})
        self.assertEqual(verified_ordinary_roles_for(target.pk), frozenset())          # another actor's receipt
        with transaction.atomic():
            record_access_audit_receipt(actor=self.w.technical, action="account.appointment.decide", target=target,
                                        role=self.w.roles["Treasurer"], old_value=None, reason="assignment_change",
                                        new_value={"account_id": target.pk, "role_id": self.w.roles["Treasurer"].pk,
                                                   "account_role_id": role.pk + 1000})
        self.assertEqual(verified_ordinary_roles_for(target.pk), frozenset())          # another assignment
        with transaction.atomic():
            for _ in range(2):  # a duplicate decision is an integrity anomaly, never a second chance
                record_access_audit_receipt(actor=self.w.technical, action="account.appointment.decide", target=target,
                                            role=self.w.roles["Treasurer"], old_value=None, reason="assignment_change",
                                            new_value={"account_id": target.pk, "role_id": self.w.roles["Treasurer"].pk,
                                                       "account_role_id": role.pk})
        self.assertEqual(verified_ordinary_roles_for(target.pk), frozenset())

    @override_settings(**APPOINTMENTS)
    def test_runtime_guard_no_longer_blocks_allows_scoped_to_other_roles(self):
        # SIGNATURE is also bound to Treasurer; an Allow scoped to Student is not a route around an appointment.
        self.assertEqual(self.allow(self.w.second_student, SIGNATURE, self.w.roles["Student"]).status_code, 200)
        self.assertTrue(self.has(self.w.second_student, "Student", SIGNATURE))
        self.assertFalse(self.has(self.w.second_student, "Instructor", SIGNATURE))
        with override_settings(ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=None):
            self.assertFalse(self.has(self.w.second_student, "Student", SIGNATURE))  # legacy D-111 guard unchanged

    def test_custom_role_deletion_only_without_any_reference(self):
        created = self.post("access-control/roles/", {"role_name": "Short Lived", "description": "Temporary role",
                                                      "reason": "permission_change"}).json()
        body = {"expected_role_name": "Short Lived", "reason": "correction"}
        self.assertEqual(self.post(f"access-control/roles/{created['role_id']}/delete/", body).json()["error"]["reason"],
                         "role_active")
        status = self.post(f"access-control/roles/{created['role_id']}/status/",
                           {"active": False, "expected_active": True, "reason": "correction"}).json()
        self.assertIs(status["deletable"], False)                                          # its creation receipt
        reply = self.post(f"access-control/roles/{created['role_id']}/delete/", body)
        self.assertEqual((reply.status_code, reply.json()["error"]["reason"]), (409, "has_history"))
        legacy = Role.objects.create(role_name="Unused Legacy", is_active=False)            # no reference at all
        roles = {r["role_name"]: r for r in self.client.get(ROOT + "access-control/roles/").json()["results"]}
        self.assertEqual((roles["Unused Legacy"]["deletable"], roles["Short Lived"]["deletable"]), (True, False))
        self.assertFalse(any(r["deletable"] for name, r in roles.items() if name != "Unused Legacy"))
        reply = self.post(f"access-control/roles/{legacy.pk}/delete/", {"expected_role_name": "Unused Legacy",
                                                                       "reason": "correction"})
        self.assertEqual(reply.json(), {"role_id": legacy.pk, "deleted": True})
        self.assertFalse(Role.objects.filter(pk=legacy.pk).exists())
        receipt = AccessAuditLog.objects.order_by("-pk").first()
        self.assertEqual((receipt.action, receipt.role_id, receipt.old_value, receipt.new_value, receipt.reason),
                         ("role.custom.delete", None, {"role_id": legacy.pk, "is_active": False}, None, "correction"))
        self.assertEqual(self.post(f"access-control/roles/{self.w.roles['Student'].pk}/delete/",
                                   {"expected_role_name": "Student", "reason": "correction"}).status_code, 409)

    def test_legacy_v26_behaviour_is_unchanged_without_the_v27_policy(self):
        with override_settings(ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=None):
            self.assertEqual(self.listing(self.w.roles["Instructor"])[SIGNATURE]["restriction"], "own_role")
            self.assertEqual(self.listing(self.w.roles["Admin"])[CATALOGUE]["restriction"], "reserved_role")
            self.assertEqual(self.role_change(self.w.roles["Student"], PAYMENTS).status_code, 403)
            self.assertEqual(self.row(self.w.technical, CATALOGUE), 404)
            self.assertEqual(self.restrict(self.w.school_admin, CATALOGUE).status_code, 403)
            reply = self.post(f"access-control/custom-role-assignments/{self.w.technical.pk}/"
                              f"{self.w.roles['Student'].pk}/assign/", {"expected_present": False, "reason": "assignment_change"})
            self.assertEqual(reply.status_code, 409)
        self.assertFalse(self.bound("Student", PAYMENTS))


class ReadinessV27Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = build_world()  # real Technical Super Admin, phase one and MT-03/MT-04 provisioning
        data = v26.validate_catalogue().data
        for code in [c for codes in v26.CODE_ROLES.values() for c in codes]:
            if Permission.objects.filter(permission_code=code).exists():
                continue
            definition = next(p for p in data["permissions"] if p["permission_code"] == code)
            service, _ = Service.objects.get_or_create(service_code=definition["service_code"],
                                                       defaults={"service_name": definition["service_code"].title()})
            Permission.objects.create(service=service, permission_code=code, permission_name=definition["permission_name"],
                                      module_name=definition["module_name"], action_name=definition["action_name"],
                                      description=definition["description"])
        assert run_command("provision_access_control_v2_5_delegation_local_dev", cls.w.actor,
                           provision_v25.TEST_CONFIRM) == "ACTIVATED"
        assert run_command("provision_access_control_v2_6_delegation_local_dev", cls.w.actor,
                           provision_v26.TEST_CONFIRM) == "ACTIVATED"
        cls.before_v27 = provision_v27._outside([], [])
        assert run_command("provision_access_control_v2_7_local_dev", cls.w.actor, provision_v27.TEST_CONFIRM) == "ACTIVATED"

    CONFIGURED = dict(ACCESS_CONTROL_DELEGATION_POLICY=v26.policy_as_settings(),
                      ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED=True,
                      ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=v27.policy_as_settings(),
                      WORKSPACE_P3C6_REQUIRE_VERIFIED_WRITER=False, **APPOINTMENTS)

    def test_v27_provisioning_is_exact_idempotent_and_preserves_existing_state(self):
        permission = Permission.objects.get(permission_code=ORDINARY_ASSIGN)
        self.assertEqual(list(RolePermission.objects.filter(permission=permission).values_list(
            "role__role_name", "is_active", "granted_by_id")), [(TECHNICAL, True, self.w.actor.pk)])
        advisor = Role.objects.get(role_name="SSG Advisor")
        definition = next(r for r in v27.validate_catalogue().data["roles"] if r["role_name"] == "SSG Advisor")
        self.assertEqual((advisor.description, advisor.is_active, advisor.permission_grants.count()),
                         (definition["description"], True, 0))
        self.assertEqual(set(AccessAuditLog.objects.filter(action__in=provision_v27.EVENTS).values_list("action", flat=True)),
                         set(provision_v27.EVENTS))
        self.assertEqual(provision_v27._outside([permission.pk], [advisor.pk]), self.before_v27)  # nothing else changed
        self.assertEqual(run_command("provision_access_control_v2_7_local_dev", self.w.actor,
                                     provision_v27.TEST_CONFIRM), "ALREADY_COMPLETE")
        refusals = (provision_v27.ProvisionRefused, provision_v27.mt0304.ProvisionRefused,
                    provision_v27.phase1.p1.MetadataRefused, provision_v27.phase1.AcademicPhase1Refused)
        with self.assertRaises(refusals):
            provision_v27.run(actor_account_id=self.w.technical_holder.pk)            # never a self-expansion
        with override_settings(ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=v27.policy_as_settings()), \
                self.assertRaises(provision_v27.ProvisionRefused):
            provision_v27.run(actor_account_id=self.w.actor.pk)                       # never with the policy on
        from . import framework_roles
        self.assertIn(ORDINARY_ASSIGN, framework_roles._authorized_extra_definitions(set()))

    def test_v27_check_verifies_catalogue_record_base_and_exact_policy(self):
        with override_settings(**self.CONFIGURED):
            self.assertEqual(readiness.check("v27_ordinary_management"), [])
            self.assertEqual(readiness.check("v26_ordinary_delegation"), [])        # the base stays verified
        with override_settings(**{**self.CONFIGURED, "WORKSPACE_ORDINARY_APPOINTMENT_RUNTIME_ENFORCEMENT_ENABLED": False}):
            self.assertIn("the v2.7 appointment gates (ordinary assignment with runtime enforcement) are not both on",
                          readiness.check("v27_ordinary_management"))
        with override_settings(**{**self.CONFIGURED, "ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY": None}):
            self.assertIn("the configured ordinary-management policy is not exactly the reviewed v2.7 policy",
                          readiness.check("v27_ordinary_management"))
        with override_settings(**{**self.CONFIGURED, "ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED": False}):
            self.assertIn("the reviewed custom-role switch is off", readiness.check("v27_ordinary_management"))
        with override_settings(**self.CONFIGURED), patch.object(v27, "OWNER_LOCAL_AUTHORIZATION", None):
            self.assertEqual(readiness.check("v27_ordinary_management"),
                             ["catalogue v2.7 or the owner's local-development authorization does not validate"])
        RolePermission.objects.filter(role__role_name=TECHNICAL,
                                      permission__permission_code=ACCOUNT_MANAGE).update(is_active=False)
        with override_settings(**self.CONFIGURED):
            self.assertIn(f"{TECHNICAL} does not hold {ACCOUNT_MANAGE}", readiness.check("v27_ordinary_management"))
        Role.objects.filter(role_name="SSG Advisor").update(description="changed")
        with override_settings(**self.CONFIGURED):
            self.assertIn("the SSG Advisor role is not provisioned as the catalogue defines it",
                          readiness.check("v27_ordinary_management"))

    def test_mt04_tolerates_audited_changes_on_any_non_framework_role(self):
        binding = RolePermission.objects.get(permission__permission_code=SIGNATURE, role__role_name="Admin")
        binding.is_active = False
        binding.save(update_fields=["is_active"])
        self.assertEqual(readiness.check("mt04_signatures"), [f"{SIGNATURE} is not actively bound to Admin"])
        with transaction.atomic():
            record_access_audit_receipt(actor=self.w.technical_holder, action="role_permission.revoke",
                                        permission=binding.permission, role=binding.role,
                                        old_value={"is_active": True}, new_value={"is_active": False},
                                        reason="access_review")
        self.assertEqual(readiness.check("mt04_signatures"), [])                   # audited v2.7 change
        advisor, _ = Role.objects.get_or_create(role_name="SSG Advisor")
        RolePermission.objects.create(role=advisor, permission=binding.permission)  # unaudited: refused
        self.assertEqual(readiness.check("mt04_signatures"),
                         [f"{SIGNATURE} is bound to a role outside the catalogue defaults (SSG Advisor)"])
        with transaction.atomic():
            record_access_audit_receipt(actor=self.w.technical_holder, action="role_permission.grant",
                                        permission=binding.permission, role=advisor,
                                        old_value=None, new_value={"is_active": True}, reason="permission_change")
        self.assertEqual(readiness.check("mt04_signatures"), [])
        technical = Role.objects.get(role_name=TECHNICAL)
        RolePermission.objects.create(role=technical, permission=binding.permission)
        with transaction.atomic():
            record_access_audit_receipt(actor=self.w.technical_holder, action="role_permission.grant",
                                        permission=binding.permission, role=technical,
                                        old_value=None, new_value={"is_active": True}, reason="permission_change")
        self.assertEqual(readiness.check("mt04_signatures"),                       # framework-only: never tolerated
                         [f"{SIGNATURE} is bound to a role outside the catalogue defaults ({TECHNICAL})"])
        with patch.object(v27, "OWNER_LOCAL_AUTHORIZATION", None):
            self.assertIn(f"{SIGNATURE} is bound to a role outside the catalogue defaults (SSG Advisor)",
                          readiness.check("mt04_signatures"))                     # without v2.7: v2.6 rules only
