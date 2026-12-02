"""MT-03 Access Control Management: custom roles, assignment, permission boundary, overrides and catalogue.

Run: python manage.py test apps.access_control.test_mt03_access_control_management --settings=config.test_settings --noinput
Disposable MySQL only. Explicit test-only settings simulate the unprotected local writer (never the mTLS executor)
through the isolated review URLconf, exactly as test_wf03_isolated_write_integration does. Real catalogue codes are
used so the base-role boundary (owner decision 3) is exercised against the validated v2.4 catalogue.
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
from apps.accounts.models import Account, UserProfile

from . import custom_roles as cr
from .catalogue import validation_v2_4 as v24
from .management.commands import provision_access_control_mt03_mt04_local_dev as provision
from .management.commands import provision_academic_settings_phase1_local_dev as phase1
from .models import AccessAuditLog, AccountPermission, AccountRole, Permission, Role, RolePermission, Service
from .services import has_permission

if (not getattr(settings, "REGISTRATION_TEST_DATABASE", "").startswith("test_ctug_registration_")
        or settings.TEST_RUNNER != "config.test_runner.IsolatedMySQLRunner"):
    raise ImproperlyConfigured("MT-03 tests require isolated config.test_settings.")

CLEARANCE_CODES = ["clearance.organization_requests.sign", "clearance.signatures.self.manage",
                   "clearance.signatories.manage", "clearance.subject_requests.sign"]
FINANCE_CODES = ["finance.payments.record"]
POLICY = {
    "clearance": {"authority_permission": "access_control.delegate.clearance", "permission_codes": CLEARANCE_CODES,
                  "role_names": ["Student", "Instructor"]},
    "finance": {"authority_permission": "access_control.delegate.finance", "permission_codes": FINANCE_CODES,
                "role_names": ["Student", "Instructor"]},
}
ISOLATED = dict(
    ROOT_URLCONF="config.review_local_urls",
    MIDDLEWARE=[*settings.MIDDLEWARE, "apps.accounts.active_role_context.ActiveRoleContextMiddleware"],
    WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True,
    WORKSPACE_P3C6_REQUIRE_VERIFIED_WRITER=False,  # legacy local writer, disposable MySQL ONLY
    ACCESS_CONTROL_DELEGATION_POLICY=POLICY,
    ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED=True,
    WORKSPACE_CUSTOM_ROLES_ENABLED=True, WORKSPACE_CUSTOM_ROLE_MUTATIONS_ENABLED=True,
    WORKSPACE_PERMISSION_CATALOGUE_ENABLED=True,
    WORKSPACE_WF0302_ROLE_PERMISSIONS_ENABLED=True, WORKSPACE_WF0302_ROLE_PERMISSION_MUTATIONS_ENABLED=True,
    WORKSPACE_WF0303_ACCOUNT_GRANTS_ENABLED=True, WORKSPACE_WF0303_ACCOUNT_GRANT_MUTATIONS_ENABLED=True,
    WORKSPACE_WF0303_SCOPED_GRANT_EVALUATION_ENABLED=True,
    WORKSPACE_WF0304_ACCOUNT_RESTRICTIONS_ENABLED=True, WORKSPACE_WF0304_ACCOUNT_RESTRICTION_MUTATIONS_ENABLED=True,
)
ROOT = "/api/v1/admin/"
TOKEN = "m" * 32


class World:
    def __init__(self):
        self.access = Service.objects.create(service_code="access_control", service_name="Access Control")
        Service.objects.create(service_code="accounts", service_name="Accounts")
        self.clearance = Service.objects.create(service_code="clearance", service_name="Clearance Management")
        self.finance = Service.objects.create(service_code="finance", service_name="SSG Finance")
        self.roles = {n: Role.objects.create(role_name=n) for n in
                      ("Student", "Instructor", "Treasurer", "Admin", "Technical Super Admin", "SSG Advisor")}
        self.perms = {}
        governance = ["access_control.catalogue.read", cr.CUSTOM_ROLES_CODE, "access_control.role_permissions.manage",
                      "access_control.account_permissions.manage", "access_control.delegate.clearance",
                      "access_control.delegate.finance"]
        for code in governance:
            self.perms[code] = Permission.objects.create(service=self.access, permission_code=code, permission_name=code,
                                                         module_name="access_control", action_name="manage")
            RolePermission.objects.create(role=self.roles["Technical Super Admin"], permission=self.perms[code])
        for code in CLEARANCE_CODES:
            self.perms[code] = Permission.objects.create(service=self.clearance, permission_code=code, permission_name=code,
                                                         module_name="clearance", action_name="act",
                                                         description=f"{code} description")
        for code in FINANCE_CODES:
            self.perms[code] = Permission.objects.create(service=self.finance, permission_code=code, permission_name=code,
                                                         module_name="payments", action_name="record")
        self.technical = self.account("MT03-TSA", "Instructor", "Admin", "Technical Super Admin")
        self.school_admin = self.account("MT03-ADMIN", "Instructor", "Admin")
        self.instructor = self.account("MT03-INST", "Instructor", name=("Ina", "Instructor"))
        self.student = self.account("MT03-STU", "Student", name=("Sam", "Student"))
        self.no_role = self.account("MT03-NOROLE")

    def account(self, school_id, *roles, name=None):
        account = Account.objects.create(school_id=school_id, request_status="Approved", is_active=True)
        for role in roles:
            AccountRole.objects.create(account=account, role=self.roles[role])
        if name:
            UserProfile.objects.create(account=account, first_name=name[0], last_name=name[1])
        return account


def counter(account):
    return Account.objects.get(pk=account.pk).session_revocation_version


@override_settings(**ISOLATED)
class AccessControlManagementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = World()

    def setUp(self):
        cache.clear()  # per-test throttle budget (20 writes/min)
        self.client = self.signed_in(self.w.technical, "Technical Super Admin")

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

    def create(self, name="Librarian", description="Library clearance responsibilities", reason="permission_change"):
        return self.post("access-control/roles/", {"role_name": name, "description": description, "reason": reason})

    def librarian(self):
        reply = self.create()
        self.assertEqual(reply.status_code, 201, reply.content)
        return Role.objects.get(pk=reply.json()["role_id"])

    def assign(self, account, role, action="assign", expected=False, reason="assignment_change"):
        return self.post(f"access-control/custom-role-assignments/{account.pk}/{role.pk}/{action}/",
                         {"expected_present": expected, "reason": reason})

    # ---- MT-03.01 Roles -----------------------------------------------------------------------------------
    def test_create_custom_role_without_permissions_audited_and_listed_with_counts(self):
        before = AccessAuditLog.objects.count()
        reply = self.create()
        self.assertEqual(reply.status_code, 201, reply.content)
        body = reply.json()
        self.assertEqual((body["role_name"], body["kind"], body["protected"], body["is_active"], body["assigned_accounts"],
                          body["active_permissions"], body["can_rename"]), ("Librarian", "custom", False, True, 0, 0, True))
        role = Role.objects.get(pk=body["role_id"])
        self.assertFalse(RolePermission.objects.filter(role=role).exists())  # a new role receives NO permission
        audit = AccessAuditLog.objects.latest("pk")
        self.assertEqual((AccessAuditLog.objects.count(), audit.action, audit.role_id, audit.reason, audit.actor_account_id),
                         (before + 1, "role.custom.create", role.pk, "permission_change", self.w.technical.pk))
        listing = self.client.get(ROOT + "access-control/roles/").json()
        rows = {r["role_name"]: r for r in listing["results"]}
        self.assertTrue(listing["can_manage"])
        self.assertEqual((rows["Instructor"]["kind"], rows["Instructor"]["protected"], rows["Instructor"]["assigned_accounts"]),
                         ("system", True, 3))
        self.assertEqual(rows["Librarian"]["kind"], "custom")
        self.assertEqual([r["role_name"] for r in self.client.get(ROOT + "access-control/roles/", {"kind": "custom"}).json()["results"]],
                         ["Librarian"])
        self.assertEqual([r["role_name"] for r in self.client.get(ROOT + "access-control/roles/", {"q": "library"}).json()["results"]],
                         ["Librarian"])

    def test_duplicate_reserved_and_invalid_names_are_refused(self):
        self.librarian()
        for name in ("librarian", " LIBRARIAN ", "Li-brarian", "Librarian"):
            with self.subTest(name=name):
                reply = self.create(name)
                self.assertEqual((reply.status_code, reply.json()["error"]["reason"]), (409, "role_exists"))
        for name in ("Admin", "super admin", "Technical-Super-Admin", "School Admin", "student", "SSG Advisor", "Root"):
            with self.subTest(name=name):
                reply = self.create(name)
                self.assertEqual((reply.status_code, reply.json()["error"]["reason"]), (409, "reserved_name"))
        for body in ({"role_name": "1abc"}, {"role_name": "<b>"}, {"role_name": "x"}, {"description": "  "},
                     {"reason": "because I said so"}):
            with self.subTest(body=body):
                payload = {"role_name": "Guidance", "description": "Guidance office", "reason": "permission_change", **body}
                self.assertEqual(self.post("access-control/roles/", payload).status_code, 400)
        self.assertEqual(Role.objects.filter(role_name__icontains="librar").count(), 1)

    def test_system_roles_are_protected_and_referenced_custom_roles_keep_their_name(self):
        student = self.w.roles["Student"]
        for path, body in ((f"access-control/roles/{student.pk}/", {"description": "x" * 10, "expected_role_name": "Student",
                                                                     "expected_description": None, "reason": "correction"}),
                           (f"access-control/roles/{student.pk}/status/", {"active": False, "expected_active": True,
                                                                            "reason": "correction"})):
            reply = self.post(path, body)
            self.assertEqual((reply.status_code, reply.json()["error"]["reason"]), (409, "not_custom"))
        role = self.librarian()
        renamed = self.post(f"access-control/roles/{role.pk}/", {"role_name": "Library Officer", "expected_role_name": "Librarian",
                                                                 "expected_description": "Library clearance responsibilities",
                                                                 "reason": "correction"})
        self.assertEqual((renamed.status_code, renamed.json()["role_name"]), (200, "Library Officer"))
        self.assertEqual(self.assign(self.w.instructor, role).status_code, 200)
        in_use = self.post(f"access-control/roles/{role.pk}/", {"role_name": "Librarian", "expected_role_name": "Library Officer",
                                                               "expected_description": "Library clearance responsibilities",
                                                               "reason": "correction"})
        self.assertEqual(in_use.json()["error"]["reason"], "role_in_use")
        stale = self.post(f"access-control/roles/{role.pk}/", {"description": "Updated description", "expected_role_name": "Librarian",
                                                              "expected_description": None, "reason": "correction"})
        self.assertEqual(stale.json()["error"]["reason"], "state_changed")
        described = self.post(f"access-control/roles/{role.pk}/", {"description": "Library and archives", "expected_role_name":
                                                                  "Library Officer", "expected_description":
                                                                  "Library clearance responsibilities", "reason": "correction"})
        self.assertEqual((described.status_code, described.json()["description"]), (200, "Library and archives"))
        # Deactivation: holders lose the role's permissions and their earlier sessions end; nothing is deleted.
        holder_before = counter(self.w.instructor)
        off = self.post(f"access-control/roles/{role.pk}/status/", {"active": False, "expected_active": True,
                                                                     "reason": "policy_enforcement"})
        self.assertEqual((off.status_code, off.json()["is_active"]), (200, False))
        self.assertEqual(counter(self.w.instructor), holder_before + 1)
        self.assertTrue(AccountRole.objects.filter(account=self.w.instructor, role=role).exists())
        self.assertEqual(AccessAuditLog.objects.latest("pk").action, "role.custom.deactivate")
        refused = self.assign(self.w.student, role)
        self.assertEqual(refused.json()["error"]["reason"], "role_inactive")
        self.assertEqual(self.post(f"access-control/roles/{role.pk}/status/", {"active": True, "expected_active": False,
                                                                                "reason": "correction"}).status_code, 200)

    # ---- MT-03.02 Role Assignments -------------------------------------------------------------------------
    def test_assign_and_revoke_custom_roles_with_reason_audit_and_session_revocation(self):
        role = self.librarian()
        before = counter(self.w.instructor)
        reply = self.assign(self.w.instructor, role)
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertEqual(reply.json(), {"account_id": self.w.instructor.pk, "role_id": role.pk, "assigned": True})
        self.assertEqual(counter(self.w.instructor), before + 1)
        audit = AccessAuditLog.objects.latest("pk")
        self.assertEqual((audit.action, audit.target_account_id, audit.role_id, audit.reason),
                         ("account.role.assign", self.w.instructor.pk, role.pk, "assignment_change"))
        rows = {r["school_id"]: r for r in self.client.get(ROOT + "access-control/custom-role-assignments/").json()["results"]}
        self.assertEqual(rows["MT03-INST"]["roles"], ["Instructor", "Librarian"])
        self.assertEqual([c["role_name"] for c in rows["MT03-INST"]["custom_roles"]], ["Librarian"])
        self.assertEqual((rows["MT03-ADMIN"]["manageable"], rows["MT03-ADMIN"]["restriction"]), (False, "protected_account"))
        self.assertNotIn("MT03-TSA", rows)  # never the actor
        self.assertNotIn("MT03-NOROLE", rows)
        searched = self.client.get(ROOT + "access-control/custom-role-assignments/", {"q": "Ina"}).json()["results"]
        self.assertEqual([r["school_id"] for r in searched], ["MT03-INST"])
        self.assertEqual(self.assign(self.w.instructor, role).json()["error"]["reason"], "state_changed")  # already held
        self.assertEqual(self.assign(self.w.student, role).status_code, 200)  # multiple holders, any base role
        revoke = self.assign(self.w.instructor, role, "revoke", True, "access_review")
        self.assertEqual((revoke.status_code, revoke.json()["assigned"]), (200, False))
        self.assertEqual(AccessAuditLog.objects.latest("pk").action, "account.role.revoke")
        self.assertFalse(AccountRole.objects.filter(account=self.w.instructor, role=role).exists())

    def test_assignment_refuses_protected_self_system_ineligible_and_invalid(self):
        role = self.librarian()
        cases = ((self.w.school_admin, role, "protected_account"), (self.w.no_role, role, "not_eligible"),
                 (self.w.instructor, self.w.roles["Treasurer"], "not_custom"),
                 (self.w.instructor, self.w.roles["Admin"], "not_custom"),
                 (self.w.instructor, self.w.roles["Technical Super Admin"], "not_custom"))
        for account, target_role, reason in cases:
            with self.subTest(role=target_role.role_name, account=account.school_id):
                reply = self.assign(account, target_role)
                self.assertEqual((reply.status_code, reply.json()["error"]["reason"]), (409, reason))
        self.assertEqual(self.assign(self.w.technical, role).json()["error"]["reason"], "protected_account")  # never self
        self.assertEqual(self.assign(self.w.instructor, role, reason="free text").status_code, 400)
        self.assertEqual(self.post(f"access-control/custom-role-assignments/{self.w.instructor.pk}/{role.pk}/assign/",
                                   {"expected_present": False}).status_code, 400)  # the reason is mandatory
        self.assertEqual(self.post(f"access-control/custom-role-assignments/{self.w.instructor.pk}/999999/assign/",
                                   {"expected_present": False, "reason": "assignment_change"}).status_code, 404)
        self.assertFalse(AccountRole.objects.filter(role=role).exists())

    # ---- MT-03.03 Role Permissions: the base-role ordinary boundary ---------------------------------------
    def role_change(self, role, code, action="grant", expected=False, reason="permission_change"):
        return self.post(f"role-permissions/roles/{role.pk}/permissions/{self.w.perms[code].pk}/{action}/",
                         {"expected_active": expected, "reason": reason})

    def test_custom_roles_hold_only_base_role_ordinary_codes(self):
        role = self.librarian()
        granted = self.role_change(role, "clearance.organization_requests.sign", reason="access_review")
        self.assertEqual(granted.status_code, 200, granted.content)
        audit = AccessAuditLog.objects.latest("pk")
        self.assertEqual((audit.action, audit.role_id, audit.reason), ("role_permission.grant", role.pk, "access_review"))
        self.assertEqual(self.role_change(role, "clearance.signatures.self.manage").status_code, 200)
        for code in ("clearance.signatories.manage", "finance.payments.record"):  # Admin-only / Treasurer-only
            with self.subTest(code=code):
                self.assertEqual(self.role_change(role, code).status_code, 403)
        self.assertEqual(self.role_change(role, "access_control.catalogue.read").status_code, 403)  # governance
        listing = self.client.get(ROOT + f"role-permissions/roles/{role.pk}/permissions/").json()["permissions"]
        rows = {p["permission_code"]: p for p in listing}
        self.assertEqual((rows["clearance.organization_requests.sign"]["assigned"],
                          rows["clearance.organization_requests.sign"]["protection"]), (True, None))
        self.assertEqual(rows["clearance.signatories.manage"]["protection"], "custom_boundary")
        self.assertEqual(rows["finance.payments.record"]["protection"], "custom_boundary")
        self.assertEqual(rows["access_control.catalogue.read"]["protection"], "governance")
        self.assertEqual(rows["clearance.organization_requests.sign"]["service_name"], "Clearance Management")
        roles = {r["role_name"]: r for r in self.client.get(ROOT + "role-permissions/roles/").json()["roles"]}
        self.assertEqual((roles["Librarian"]["kind"], roles["Student"]["kind"]), ("custom", "system"))
        self.assertEqual(self.post(f"role-permissions/roles/{role.pk}/permissions/{self.w.perms['clearance.subject_requests.sign'].pk}/grant/",
                                   {"expected_active": False, "reason": "free text"}).status_code, 400)
        with override_settings(ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED=False):
            self.assertEqual(self.role_change(role, "clearance.subject_requests.sign").status_code, 403)  # switch off
        self.assertEqual(set(RolePermission.objects.filter(role=role).values_list("permission__permission_code", flat=True)),
                         {"clearance.organization_requests.sign", "clearance.signatures.self.manage"})

    def test_effective_permissions_follow_context_and_explicit_deny_wins(self):
        role = self.librarian()
        self.assertEqual(self.role_change(role, "clearance.organization_requests.sign").status_code, 200)
        self.assertEqual(self.assign(self.w.instructor, role).status_code, 200)
        code = "clearance.organization_requests.sign"
        with override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True):
            with bind_role_scope(self.w.instructor.pk, role.pk):
                self.assertTrue(has_permission(self.w.instructor, code))
            with bind_role_scope(self.w.instructor.pk, self.w.roles["Instructor"].pk):
                self.assertFalse(has_permission(self.w.instructor, code))  # only the selected context's grants
        deny = self.post(f"account-restrictions/accounts/{self.w.instructor.pk}/overrides/{self.w.perms[code].pk}/",
                         {"action": "deny", "expected_effect": None, "expected_scope_role_id": None,
                          "reason": "policy_enforcement"})
        self.assertEqual(deny.status_code, 200, deny.content)
        self.assertEqual(AccessAuditLog.objects.latest("pk").reason, "policy_enforcement")
        with override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True), bind_role_scope(self.w.instructor.pk, role.pk):
            self.assertFalse(has_permission(self.w.instructor, code))  # Explicit Deny wins over the role grant
        removed = self.post(f"account-restrictions/accounts/{self.w.instructor.pk}/overrides/{self.w.perms[code].pk}/",
                            {"action": "remove_deny", "expected_effect": "Deny", "expected_scope_role_id": None})
        self.assertEqual(removed.status_code, 200, removed.content)
        with override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True), bind_role_scope(self.w.instructor.pk, role.pk):
            self.assertTrue(has_permission(self.w.instructor, code))
        # Deactivating the role removes its permissions on the next evaluation.
        self.post(f"access-control/roles/{role.pk}/status/", {"active": False, "expected_active": True, "reason": "correction"})
        with override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True), bind_role_scope(self.w.instructor.pk, role.pk):
            self.assertFalse(has_permission(self.w.instructor, code))

    # ---- MT-03.04 Account Overrides scoped to a custom role ---------------------------------------------------
    def test_scoped_allow_overrides_respect_the_custom_role_boundary(self):
        role = self.librarian()
        self.assertEqual(self.assign(self.w.instructor, role).status_code, 200)
        ok = self.post(f"account-grants/accounts/{self.w.instructor.pk}/grants/{self.w.perms['clearance.signatures.self.manage'].pk}/",
                       {"role_id": role.pk, "expected_active": False, "reason": "permission_change"})
        self.assertEqual(ok.status_code, 200, ok.content)
        scope = AccountPermission.objects.get(account=self.w.instructor, permission=self.w.perms["clearance.signatures.self.manage"])
        self.assertEqual((scope.effect, scope.role_scope.role_id), ("Grant", role.pk))
        for code in ("clearance.signatories.manage", "finance.payments.record"):
            with self.subTest(code=code):
                refused = self.post(f"account-grants/accounts/{self.w.instructor.pk}/grants/{self.w.perms[code].pk}/",
                                    {"role_id": role.pk, "expected_active": False})
                self.assertEqual(refused.status_code, 403)
                self.assertFalse(AccountPermission.objects.filter(account=self.w.instructor, permission=self.w.perms[code]).exists())

    # ---- MT-03.05 Permission Catalogue ----------------------------------------------------------------------
    def test_permission_catalogue_lists_registered_codes_with_roles_and_protection(self):
        role = self.librarian()
        self.role_change(role, "clearance.organization_requests.sign")
        body = self.client.get(ROOT + "access-control/permission-catalogue/").json()
        rows = {r["permission_code"]: r for r in body["results"]}
        self.assertEqual(body["catalogue_version"], "catalogue-v2.4")
        self.assertEqual(set(rows), set(self.w.perms))
        sign = rows["clearance.organization_requests.sign"]
        self.assertEqual((sign["service_name"], sign["status"], sign["roles"], sign["protection"], sign["custom_role_eligible"],
                          sign["catalogue"]["grant_protection"]), ("Clearance Management", "Active", ["Librarian"], "ordinary", True, "ORD"))
        self.assertEqual((rows[cr.CUSTOM_ROLES_CODE]["protection"], rows[cr.CUSTOM_ROLES_CODE]["roles"]),
                         ("governance", ["Technical Super Admin"]))
        self.assertFalse(rows["finance.payments.record"]["custom_role_eligible"])
        filtered = self.client.get(ROOT + "access-control/permission-catalogue/", {"service": "finance"}).json()["results"]
        self.assertEqual([r["permission_code"] for r in filtered], ["finance.payments.record"])
        searched = self.client.get(ROOT + "access-control/permission-catalogue/", {"q": "signatures"}).json()["results"]
        self.assertEqual([r["permission_code"] for r in searched], ["clearance.signatures.self.manage"])
        Service.objects.filter(pk=self.w.finance.pk).update(is_active=False)
        inactive = self.client.get(ROOT + "access-control/permission-catalogue/", {"status": "inactive"}).json()["results"]
        self.assertEqual([r["permission_code"] for r in inactive], ["finance.payments.record"])
        self.assertEqual(self.client.get(ROOT + "access-control/permission-catalogue/", {"sort": "x"}).status_code, 400)

    # ---- Authorization boundaries (direct API requests) --------------------------------------------------------
    def test_unauthorized_contexts_denies_switches_and_protected_writer(self):
        role = self.librarian()
        admin = self.signed_in(self.w.school_admin, "Admin")
        for client in (admin, self.signed_in(self.w.student, "Student"), self.signed_in(self.w.technical, "Instructor")):
            self.assertEqual(client.get(ROOT + "access-control/roles/").status_code, 403)
            self.assertEqual(client.get(ROOT + "access-control/permission-catalogue/").status_code, 403)
            self.assertEqual(self.post("access-control/roles/", {"role_name": "Guidance", "description": "Guidance office",
                                                                 "reason": "correction"}, client).status_code, 403)
            self.assertEqual(self.post(f"access-control/custom-role-assignments/{self.w.instructor.pk}/{role.pk}/assign/",
                                       {"expected_present": False, "reason": "assignment_change"}, client).status_code, 403)
        self.assertEqual(Client().get(ROOT + "access-control/roles/").status_code, 401)
        # An account Deny on the custom-role code removes write authority; catalogue read still lists roles.
        AccountPermission.objects.create(account=self.w.technical, permission=self.w.perms[cr.CUSTOM_ROLES_CODE], effect="Deny")
        self.assertEqual(self.create("Guidance").status_code, 403)
        listing = self.client.get(ROOT + "access-control/roles/")
        self.assertEqual((listing.status_code, listing.json()["can_manage"]), (200, False))
        AccountPermission.objects.filter(account=self.w.technical).delete()
        with override_settings(WORKSPACE_CUSTOM_ROLE_MUTATIONS_ENABLED=False):
            self.assertEqual(self.create("Guidance").status_code, 503)
        with override_settings(WORKSPACE_CUSTOM_ROLES_ENABLED=False):
            self.assertEqual(self.client.get(ROOT + "access-control/roles/").status_code, 503)
        with override_settings(WORKSPACE_PERMISSION_CATALOGUE_ENABLED=False):
            self.assertEqual(self.client.get(ROOT + "access-control/permission-catalogue/").status_code, 503)
        with patch("apps.access_control.access_control_management_api.executor_enabled", return_value=True):
            self.assertEqual(self.client.get(ROOT + "access-control/roles/").status_code, 503)
        with patch("apps.access_control.executor.client.enabled", return_value=True), self.assertRaises(Exception):
            cr.create_custom_role(actor=self.w.technical, role_name="Guidance", description="Guidance office",
                                  reason="correction")  # the service refuses too, not just the view
        self.assertFalse(Role.objects.filter(role_name="Guidance").exists())
        no_csrf = self.client.post(ROOT + "access-control/roles/", data=json.dumps({"role_name": "Guidance",
                                   "description": "Guidance office", "reason": "correction"}), content_type="application/json")
        self.assertEqual(no_csrf.status_code, 403)


class RouteSurfaceTests(SimpleTestCase):
    def test_mt03_routes_exist_only_in_isolated_review_urlconfs(self):
        from django.urls import Resolver404, resolve
        for urlconf in ("config.review_local_urls", "config.review_sandbox_urls"):
            self.assertEqual(resolve("/api/v1/admin/access-control/roles/", urlconf).url_name, "access-control-roles")
        for urlconf in ("config.urls", "config.review_decision_local_urls"):
            with self.subTest(urlconf=urlconf), self.assertRaises(Resolver404):
                resolve("/api/v1/admin/access-control/roles/", urlconf)


class CatalogueV24Tests(SimpleTestCase):
    def test_v24_adds_exactly_one_governance_code_bound_to_technical_super_admin(self):
        result = v24.validate_catalogue()
        data = result.data
        self.assertEqual(result.digest, "a0e54f066a3180c21a00759dbc5d23f959a26cd272ee03a911ddd173d05db177")
        added = [p for p in data["permissions"] if p["permission_code"] == cr.CUSTOM_ROLES_CODE]
        self.assertEqual((len(added), added[0]["grant_protection"], added[0]["scope"]), (1, "GOV", "GOV"))
        self.assertEqual([b["role_name"] for b in data["default_bindings"] if b["permission_code"] == cr.CUSTOM_ROLES_CODE],
                         ["Technical Super Admin"])
        self.assertEqual(dict(result.counts)["Technical Super Admin"], 14)
        self.assertEqual(v24.require_local_development_authorization()["record"], v24.OWNER_LOCAL_AUTHORIZATION["record"])
        with self.assertRaises(v24.CatalogueV24ValidationError):
            v24.require_independent_approval()  # stays OPEN

    def test_tampered_delta_or_addendum_is_refused(self):
        raw = (v24.ROOT / v24.DELTA).read_bytes()
        for delta, addendum in ((raw.replace(b"Technical Super Admin", b"Admin"), None), (None, b"tampered")):
            with self.subTest(delta=bool(delta)), self.assertRaises(v24.CatalogueV24ValidationError):
                v24.validate_catalogue(delta_bytes=delta, addendum_bytes=addendum)

    def test_custom_role_boundary_is_derived_from_the_catalogue(self):
        codes = cr.custom_role_eligible_codes()
        self.assertIn("clearance.organization_requests.sign", codes)
        self.assertIn("clearance.signatures.self.manage", codes)
        for code in ("clearance.signatories.manage", "finance.payments.record", "finance.fee_schedule.manage",
                     "academic.courses.manage", cr.CUSTOM_ROLES_CODE, "access_control.catalogue.read"):
            self.assertNotIn(code, codes, code)


class ProvisioningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.roles = {n: Role.objects.create(role_name=n) for n in ("Admin", "Instructor", "Treasurer", "Technical Super Admin")}
        cls.actor = Account.objects.create(school_id="MT03-PROV", request_status="Approved", is_active=True)
        cls.technical = Account.objects.create(school_id="MT03-PROV-TSA", request_status="Approved", is_active=True)
        AccountRole.objects.create(account=cls.actor, role=cls.roles["Admin"])
        for name in ("Instructor", "Admin", "Technical Super Admin"):
            AccountRole.objects.create(account=cls.technical, role=cls.roles[name])
        for phase, confirmation in phase1.TEST_CONFIRM.items():
            phase1.run(phase=phase, actor_account_id=cls.actor.pk, confirmation=confirmation, apply=True)
        Service.objects.get_or_create(service_code="access_control", defaults={"service_name": "Access Control"})

    def provision(self, actor=None, **kwargs):
        stdout = StringIO()
        call_command("provision_access_control_mt03_mt04_local_dev", actor_account_id=(actor or self.actor).pk,
                     stdout=stdout, **kwargs)
        return stdout.getvalue().strip().split()[-1]

    def test_exact_bindings_receipts_idempotency_and_refusals(self):
        with self.assertRaises(CommandError):
            self.provision(apply=True, confirm="wrong")
        with self.assertRaises(CommandError):
            self.provision(actor=self.technical, apply=True, confirm=provision.TEST_CONFIRM)  # no self-expansion
        with override_settings(WORKSPACE_SIGNATURES_ENABLED=True), self.assertRaises(CommandError):
            self.provision(apply=True, confirm=provision.TEST_CONFIRM)  # switches must be off
        count = AccessAuditLog.objects.count()
        self.assertEqual(self.provision(), "NOT_STARTED")
        self.assertEqual(self.provision(apply=True, confirm=provision.TEST_CONFIRM), "ACTIVATED")
        self.assertEqual(self.provision(), "VERIFIED")
        self.assertEqual(self.provision(apply=True, confirm=provision.TEST_CONFIRM), "ALREADY_COMPLETE")
        pairs = set(RolePermission.objects.filter(permission__permission_code__in=provision.BINDINGS)
                    .values_list("role__role_name", "permission__permission_code"))
        self.assertEqual(pairs, {(r, c) for c, roles in provision.BINDINGS.items() for r in roles})
        self.assertEqual(AccessAuditLog.objects.count(), count + 2 + 4)  # 2 definitions + 4 bindings
        self.assertEqual(Permission.objects.get(permission_code=cr.CUSTOM_ROLES_CODE).service.service_code, "access_control")
