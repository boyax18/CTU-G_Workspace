"""MT-03 final functional completion: the 10-step Technical Super Admin workflow on the real stack (catalogue v2.6).

Run from backend (blank LAN role-context variables, like every isolated run):
    .venv/Scripts/python.exe scripts/verify_mt03_v26_live.py [evidence-directory]

Real Django live server (the isolated review URLconf), real Vite, headless Edge and the guarded IsolatedMySQLRunner
database (test_ctug_registration_<16 hex>, created and destroyed for this run). Every account is synthetic. The
delegation policy is exactly the reviewed v2.6 policy (validation_v2_6.policy_as_settings()); the stored codes and
default bindings follow the effective catalogue. The browser phases (frontend/tests/browser/mt03-v26-live.mjs) use
only the real UI and real API requests; the database is checked between phases. Nothing touches ctug_workspace.

Steps:
 1  tsa-setup:       create a custom role (fixed reason; no permissions)
 2  tsa-setup:       configure its permissions (grant clearance.signatures.self.manage); every unavailable action
                     shows the server's reason (governance, outside scope, not eligible for this role, reserved role)
 3  tsa-setup:       assign it to a Student account
 4  member-access:   the account reaches My signature through the custom role
 5  tsa-deny:        Explicit Deny override for that account
 6  member-denied:   access refused (menu, page and API)
 7  tsa-remove-deny: the Deny is removed
 8  member-restored: access restored
 9  tsa-revoke:      the role permission is revoked
 10 member-gone:     the capability is gone
"""

import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.test_settings"

import django

django.setup()

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.db import connection
from django.http import JsonResponse
from django.test import LiveServerTestCase, override_settings
from django.urls import include, path

from config.test_runner import IsolatedMySQLRunner

if not re.fullmatch(r"test_ctug_registration_[0-9a-f]{16}", settings.REGISTRATION_TEST_DATABASE):
    raise ImproperlyConfigured("Live acceptance requires guarded disposable settings.")

RUN_ID = secrets.token_hex(16)


def _database():
    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE()")
        name = cursor.fetchone()[0]
    if name != settings.REGISTRATION_TEST_DATABASE:
        raise ImproperlyConfigured("Refusing live acceptance against an unexpected database.")
    return name


def probe(request):
    return JsonResponse({"database": _database(), "run_id": RUN_ID})


urlpatterns = [path("__acr__/probe/", probe), path("", include("config.review_local_urls"))]

from apps.access_control import custom_roles as cr  # noqa: E402
from apps.access_control.audit import AUDIT_REASON_CODES  # noqa: E402
from apps.access_control.catalogue import validation_v2_6 as v26  # noqa: E402
from apps.access_control.models import AccessAuditLog, AccountPermission, AccountRole, Permission, Role, RolePermission, Service  # noqa: E402
from apps.access_control.test_mt03_access_control_management import ISOLATED  # noqa: E402
from apps.accounts.active_role_context import bind_role_scope  # noqa: E402
from apps.accounts.models import Account, UserProfile  # noqa: E402
from apps.access_control.services import has_permission  # noqa: E402

PASSWORD = "V26-live-" + secrets.token_urlsafe(12) + "!a7"
LIVE = dict(ISOLATED, ROOT_URLCONF=__name__, CSRF_COOKIE_SECURE=False, SESSION_COOKIE_SECURE=False,
            WORKSPACE_ROLE_ASSIGNMENT_ENABLED=True, WORKSPACE_SIGNATURES_ENABLED=True,
            ACCESS_CONTROL_DELEGATION_POLICY=v26.policy_as_settings(), ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED=True)
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
EVIDENCE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
GOVERNANCE = ["access_control.catalogue.read", cr.CUSTOM_ROLES_CODE, "access_control.role_permissions.manage",
              "access_control.account_permissions.manage", "access_control.admin_assignments.manage",
              "access_control.effective_permissions.inspect", "access_control.delegate.clearance",
              v26.DELEGATE_ACADEMIC_CODE]
MANAGE = v26.SIGNATURE_CODE
CUSTOM_ROLE = "Records Desk"
# Ordinary codes: the six delegable ones plus School Admin-structural and finance codes that must stay refused.
ORDINARY = [code for codes in v26.CODE_ROLES.values() for code in codes] + [
    "academic.courses.manage", "clearance.subjects.manage", "finance.fee_schedule.manage"]


@override_settings(**LIVE)
class OrdinaryDelegationLiveAcceptance(LiveServerTestCase):
    host = "127.0.0.1"

    def phase(self, name, data):
        cache.clear()  # login and write throttles are per run, never shared with a real environment
        node = shutil.which("node")
        if node is None:
            raise ImproperlyConfigured("Installed Node is required for real browser acceptance.")
        environment = {key: value for key, value in os.environ.items() if key.upper() in {
            "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "PATHEXT", "COMSPEC",
            "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "HOMEDRIVE", "HOMEPATH", "PLAYWRIGHT_EXECUTABLE_PATH",
            "CTUG_TEST_BROWSER_CHANNEL"}}  # no database, SMTP or application secret reaches the browser processes
        environment.update({"CTUG_ACR_BACKEND": self.live_server_url, "CTUG_ACR_DATABASE": settings.REGISTRATION_TEST_DATABASE,
                            "CTUG_ACR_RUN": RUN_ID, "CTUG_ACR_PHASE": name, "CTUG_ACR_PASSWORD": PASSWORD,
                            "CTUG_ACR_DATA": json.dumps(data)})
        if EVIDENCE:
            environment["CTUG_ACR_EVIDENCE"] = str(EVIDENCE)
        result = subprocess.run([node, "tests/browser/mt03-v26-live.mjs"], cwd=FRONTEND, env=environment,
                                capture_output=True, text=True, timeout=600, check=False)
        sys.stdout.write(f"\n--- phase {name} (exit {result.returncode}) ---\n{result.stdout[-3000:]}\n")
        self.assertEqual(result.returncode, 0, result.stdout[-6000:] + result.stderr[-6000:])
        return json.loads(result.stdout.strip().splitlines()[-1])

    def seed(self):
        catalogue = v26.validate_catalogue().data
        definitions = {p["permission_code"]: p for p in catalogue["permissions"]}
        services = {}
        for code, name in (("accounts", "Accounts"), ("access_control", "Access Control"), ("academic", "Academic"),
                           ("clearance", "Clearance Management"), ("finance", "SSG Finance")):
            services[code] = Service.objects.get_or_create(service_code=code, defaults={"service_name": name})[0]
        roles = {name: Role.objects.get_or_create(role_name=name)[0]
                 for name in ("Student", "Instructor", "Treasurer", "Admin", "Technical Super Admin", "SSG Advisor")}
        for code in GOVERNANCE + ORDINARY:
            d = definitions[code]
            permission = Permission.objects.create(
                service=services[d["service_code"]], permission_code=code, permission_name=d["permission_name"],
                module_name=d["module_name"], action_name=d["action_name"], description=d["description"])
            holders = {b["role_name"] for b in catalogue["default_bindings"] if b["permission_code"] == code}
            if code in GOVERNANCE:
                holders = {"Technical Super Admin"}
            for holder in holders & set(roles):
                RolePermission.objects.create(role=roles[holder], permission=permission)

        def account(school_id, first, last, *names):
            created = Account.objects.create_user(school_id=school_id, password=PASSWORD)
            Account.objects.filter(pk=created.pk).update(request_status="Approved", is_active=True)
            for name in names:
                AccountRole.objects.create(account=created, role=roles[name])
            UserProfile.objects.create(account=created, first_name=first, last_name=last)
            return Account.objects.get(pk=created.pk)

        technical = account("V26-TSA-01", "Tess", "Technical", "Instructor", "Admin", "Technical Super Admin")
        member = account("V26-STU-01", "Lia", "Member", "Student")
        other = account("V26-STU-02", "Ada", "Other", "Student")
        return roles, technical, member, other

    def member_has(self, member, role):
        with bind_role_scope(member.pk, role.pk):
            return has_permission(Account.objects.get(pk=member.pk), MANAGE)

    def test_ten_step_technical_super_admin_workflow(self):
        self.assertEqual(_database(), settings.REGISTRATION_TEST_DATABASE)
        roles, technical, member, other = self.seed()
        data = {"technical": technical.school_id, "member": member.school_id, "member_id": member.pk,
                "custom_role": CUSTOM_ROLE, "manage": MANAGE, "student_role_id": roles["Student"].pk}
        report, start = {}, AccessAuditLog.objects.count()
        bindings_before = set(RolePermission.objects.exclude(role__role_name=CUSTOM_ROLE)
                              .values_list("role_id", "permission_id", "is_active"))

        # Steps 1-3
        report["tsa-setup"] = self.phase("tsa-setup", data)
        desk = Role.objects.get(role_name=CUSTOM_ROLE)
        self.assertTrue(cr.is_custom_role(desk) and desk.is_active)
        self.assertEqual(set(RolePermission.objects.filter(role=desk, is_active=True)
                             .values_list("permission__permission_code", flat=True)), {MANAGE})
        self.assertTrue(AccountRole.objects.filter(account=member, role=desk).exists())
        data["custom_role_id"] = desk.pk
        # Step 4
        report["member-access"] = self.phase("member-access", data)
        self.assertTrue(self.member_has(member, desk))
        self.assertFalse(self.member_has(member, roles["Student"]))
        # Steps 5-6
        report["tsa-deny"] = self.phase("tsa-deny", data)
        self.assertEqual(list(AccountPermission.objects.filter(account=member, is_active=True)
                              .values_list("permission__permission_code", "effect")), [(MANAGE, "Deny")])
        self.assertFalse(self.member_has(member, desk))
        report["member-denied"] = self.phase("member-denied", data)
        # Steps 7-8
        report["tsa-remove-deny"] = self.phase("tsa-remove-deny", data)
        self.assertFalse(AccountPermission.objects.filter(account=member, is_active=True).exists())
        self.assertTrue(self.member_has(member, desk))
        report["member-restored"] = self.phase("member-restored", data)
        # Steps 9-10
        report["tsa-revoke"] = self.phase("tsa-revoke", data)
        self.assertFalse(RolePermission.objects.filter(role=desk, is_active=True).exists())
        self.assertFalse(self.member_has(member, desk))
        report["member-gone"] = self.phase("member-gone", data)

        # Nothing broader changed: no predefined binding, no other account, fixed reason codes only.
        self.assertEqual(set(RolePermission.objects.exclude(role__role_name=CUSTOM_ROLE)
                             .values_list("role_id", "permission_id", "is_active")), bindings_before)
        self.assertFalse(AccountPermission.objects.filter(account=other).exists())
        self.assertFalse(AccountRole.objects.filter(account=other, role=desk).exists())
        audits = list(AccessAuditLog.objects.order_by("pk")[start:].values_list("action", "reason"))
        self.assertTrue(all(reason in AUDIT_REASON_CODES for _action, reason in audits), audits)
        actions = [action for action, _ in audits]
        for expected in ("role.custom.create", "role_permission.grant", "account.role.assign",
                         "role_permission.revoke"):
            self.assertIn(expected, actions)
        self.assertGreaterEqual(sum(a.startswith("account_permission.") for a in actions), 2)  # Deny, then removal
        sys.stdout.write("\nV26_LIVE_REPORT " + json.dumps({"phases": report, "audit": audits}) + "\n")


if __name__ == "__main__":
    failures = IsolatedMySQLRunner(interactive=False, verbosity=1).run_tests([
        "__main__.OrdinaryDelegationLiveAcceptance",
    ])
    sys.exit(bool(failures))
