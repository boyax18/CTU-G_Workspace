"""MT-03 final Access Control Management (catalogue v2.7): the twelve acceptance scenarios on the real stack.

Run from backend (blank LAN role-context variables, like every isolated run):
    .venv/Scripts/python.exe scripts/verify_mt03_v27_live.py [evidence-directory]

Real Django live server (the isolated review URLconf), real Vite, headless Edge and the guarded IsolatedMySQLRunner
database (test_ctug_registration_<16 hex>, created and destroyed for this run). Every account is synthetic. The server
policies are exactly the reviewed ones: the v2.6 delegation policy (validation_v2_6.policy_as_settings()), the v2.7
ordinary-management policy (validation_v2_7.policy_as_settings()) and the v2.7 appointment gates (ordinary-role
assignment with D-111 runtime enforcement), as config.review_local_settings sets them behind the v2.7 marker. The
stored codes and default bindings follow the effective v2.7 catalogue. The browser phases
(frontend/tests/browser/mt03-v27-live.mjs) use only the real UI and real API requests; the database and the real
permission evaluator are checked between phases. Nothing touches ctug_workspace.

Scenarios (owner instruction of 4 December 2026, section 9):
 1  create and edit an OJT Coordinator custom role                                 tsa-roles
 2  grant ordinary permissions from several services (clearance, finance, academic) tsa-roles, member-access
 3  assign and revoke custom roles (another account and the acting account)       tsa-assign, tsa-cleanup
 4  manage Instructor while holding it                                             tsa-roles
 5  manage other predefined roles (Student, Admin)                                 tsa-roles
 6  overrides on the acting account                                                tsa-self, tsa-restore
 7  Allow and Deny for eligible accounts, including a School Admin holder          tsa-overrides
 8  Explicit Deny precedence                                                       tsa-overrides, member-denied
 9  inherited access restored                                                      tsa-restore, member-restored
 10 a newly registered ordinary permission is manageable without configuration    tsa-new
 11 Treasurer and SSG Advisor appointment decisions                                tsa-appoint, tsa-cleanup
 12 protected root operations refused                                              tsa-protected
Also: Signature Management (My signature, member phases) and the Account Directory (the acting account's School Admin
context: Explicit Deny, then restored). The Accounts services keep their object-level rule (the actor must hold School
Admin), so the reclassified account-management codes take effect only in that role; the driver does not pretend otherwise.
Academic Configuration and Enrollment Verification have their own real-stack drivers (verify_academic_onboarding_live,
verify_mt01_mt02_live), run unchanged in the same regression.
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
from apps.access_control.catalogue import validation_v2_7 as v27  # noqa: E402
from apps.access_control.delegation import ordinary_management_enabled, permission_class  # noqa: E402
from apps.access_control.models import AccessAuditLog, AccountPermission, AccountRole, Permission, Role, RolePermission, Service  # noqa: E402
from apps.access_control.services import has_permission  # noqa: E402
from apps.access_control.test_mt03_access_control_management import ISOLATED  # noqa: E402
from apps.accounts.active_role_context import bind_role_scope  # noqa: E402
from apps.accounts.models import Account, UserProfile  # noqa: E402

PASSWORD = "V27-live-" + secrets.token_urlsafe(12) + "!a7"
TECHNICAL = v27.TECHNICAL
LIVE = dict(ISOLATED, ROOT_URLCONF=__name__, CSRF_COOKIE_SECURE=False, SESSION_COOKIE_SECURE=False,
            WORKSPACE_ROLE_ASSIGNMENT_ENABLED=True, WORKSPACE_SIGNATURES_ENABLED=True,
            WORKSPACE_ACCOUNT_DIRECTORY_ENABLED=True,
            ACCESS_CONTROL_DELEGATION_POLICY=v26.policy_as_settings(), ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED=True,
            ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY=v27.policy_as_settings(),
            WORKSPACE_ORDINARY_ROLE_ASSIGNMENT_ENABLED=True, WORKSPACE_ORDINARY_APPOINTMENT_RUNTIME_ENFORCEMENT_ENABLED=True)
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
EVIDENCE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
GOVERNANCE = ["access_control.catalogue.read", cr.CUSTOM_ROLES_CODE, "access_control.role_permissions.manage",
              "access_control.account_permissions.manage", "access_control.admin_assignments.manage",
              "access_control.effective_permissions.inspect", "access_control.delegate.clearance",
              v26.DELEGATE_ACADEMIC_CODE, v27.ORDINARY_ASSIGNMENT_CODE]
SIGNATURE = "clearance.signatures.self.manage"      # Signature Management (My signature)
DIRECTORY = "accounts.school_accounts.read"         # Account Directory (reclassified ordinary by v2.7)
FEES = "finance.fee_schedule.read"
MESSAGES = "clearance.messages.self.read"
CATALOGUE = "academic.catalogue.read"
ASSIGNMENTS = "clearance.assignments.self.read"
PAYMENTS = "finance.payments.record"                # a Treasurer default binding
MONITORING = "finance.monitoring.overview.read"     # an SSG Advisor default binding
BLOCKED = "clearance.messages.send"                 # catalogue: blocked
NEW = "announcements.read"                          # registered mid-run (scenario 10)
ORDINARY = [SIGNATURE, DIRECTORY, FEES, MESSAGES, CATALOGUE, ASSIGNMENTS, PAYMENTS, MONITORING,
            "academic.profile.self.read", "accounts.profile.self.read", "accounts.profile.self.update"]
CUSTOM_ROLE = "OJT Coordinator"
ROLE_NAMES = ("Student", "Instructor", "Treasurer", "Admin", TECHNICAL, "SSG Advisor")


@override_settings(**LIVE)
class OrdinaryManagementLiveAcceptance(LiveServerTestCase):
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
        result = subprocess.run([node, "tests/browser/mt03-v27-live.mjs"], cwd=FRONTEND, env=environment,
                                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                                check=False)
        sys.stdout.write(f"\n--- phase {name} (exit {result.returncode}) ---\n{result.stdout[-3000:]}\n")
        self.assertEqual(result.returncode, 0, result.stdout[-6000:] + result.stderr[-6000:])
        return json.loads(result.stdout.strip().splitlines()[-1])

    def seed(self):
        catalogue = v27.validate_catalogue().data
        self.definitions = {p["permission_code"]: p for p in catalogue["permissions"]}
        self.bindings = catalogue["default_bindings"]
        self.services = {}
        for code, name in (("accounts", "Accounts"), ("access_control", "Access Control"), ("academic", "Academic"),
                           ("clearance", "Clearance Management"), ("finance", "SSG Finance")):
            self.services[code] = Service.objects.get_or_create(service_code=code, defaults={"service_name": name})[0]
        roles = {name: Role.objects.get_or_create(role_name=name)[0] for name in ROLE_NAMES}
        advisor = next(r for r in catalogue["roles"] if r["role_name"] == "SSG Advisor")
        Role.objects.filter(pk=roles["SSG Advisor"].pk).update(description=advisor["description"])
        for code in GOVERNANCE + ORDINARY + [BLOCKED]:
            self.register(code, roles, technical_only=code in GOVERNANCE)

        def account(school_id, first, last, *names):
            created = Account.objects.create_user(school_id=school_id, password=PASSWORD)
            Account.objects.filter(pk=created.pk).update(request_status="Approved", is_active=True)
            for name in names:
                AccountRole.objects.create(account=created, role=roles[name])
            UserProfile.objects.create(account=created, first_name=first, last_name=last)
            return Account.objects.get(pk=created.pk)

        people = {
            "technical": account("V27-TSA-01", "Tess", "Technical", "Instructor", "Admin", TECHNICAL),
            "member": account("V27-STU-01", "Lia", "Member", "Student"),
            "candidate": account("V27-STU-02", "Ada", "Candidate", "Student"),
            "instructor": account("V27-INS-01", "Ian", "Instructor", "Instructor"),
            "school_admin": account("V27-ADM-01", "Sam", "Admin", "Admin"),
        }
        return roles, people

    def register(self, code, roles, technical_only=False):
        """Store one catalogue definition with its default bindings to the stored roles (the governed shape)."""
        d = self.definitions[code]
        service = self.services.get(d["service_code"])
        if service is None:
            service = self.services[d["service_code"]] = Service.objects.create(
                service_code=d["service_code"], service_name=d["service_code"].replace("_", " ").title())
        permission = Permission.objects.create(
            service=service, permission_code=code, permission_name=d["permission_name"],
            module_name=d["module_name"], action_name=d["action_name"], description=d["description"])
        holders = {TECHNICAL} if technical_only else {
            b["role_name"] for b in self.bindings if b["permission_code"] == code}
        for holder in holders & set(roles):
            RolePermission.objects.create(role=roles[holder], permission=permission)
        return permission

    def has(self, account, role, code):
        with bind_role_scope(account.pk, role.pk):
            return has_permission(Account.objects.get(pk=account.pk), code)

    def active(self, role):
        return set(RolePermission.objects.filter(role=role, is_active=True).values_list("permission__permission_code", flat=True))

    def overrides(self, account):
        return set(AccountPermission.objects.filter(account=account, is_active=True)
                   .values_list("permission__permission_code", "effect"))

    def test_twelve_v27_scenarios(self):
        self.assertEqual(_database(), settings.REGISTRATION_TEST_DATABASE)
        roles, people = self.seed()
        tsa, member, candidate = people["technical"], people["member"], people["candidate"]
        instructor, school_admin = people["instructor"], people["school_admin"]
        self.assertIsNotNone(ordinary_management_enabled())  # the exact v2.7 policy is in effect
        data = {key: person.school_id for key, person in people.items()}
        data.update({"roles": {name: role.pk for name, role in roles.items()}, "custom_role": CUSTOM_ROLE,
                     "codes": {"signature": SIGNATURE, "directory": DIRECTORY, "fees": FEES, "messages": MESSAGES,
                               "catalogue": CATALOGUE, "assignments": ASSIGNMENTS, "blocked": BLOCKED, "new": NEW,
                               "governance": "access_control.catalogue.read",
                               "role_manage": "access_control.role_permissions.manage"},
                     "ids": {key: person.pk for key, person in people.items()},
                     "permission_ids": dict(Permission.objects.values_list("permission_code", "pk"))})
        report, start = {}, AccessAuditLog.objects.count()
        predefined = {name: self.active(role) for name, role in roles.items()}
        governance_bindings = set(RolePermission.objects.filter(permission__permission_code__in=GOVERNANCE)
                                  .values_list("role_id", "permission_id", "is_active"))
        technical_holders = set(AccountRole.objects.filter(role=roles[TECHNICAL]).values_list("account_id", flat=True))

        # Scenarios 1, 2, 4, 5: the custom role; ordinary permissions of three services; held and other predefined roles.
        report["tsa-roles"] = self.phase("tsa-roles", data)
        ojt = Role.objects.get(role_name=CUSTOM_ROLE)
        self.assertTrue(cr.is_custom_role(ojt) and ojt.is_active)
        self.assertEqual(ojt.description, "On-the-job training coordination (synthetic v2.7 acceptance role)")
        self.assertEqual(self.active(ojt), {SIGNATURE, FEES, CATALOGUE})
        self.assertEqual({p.service.service_code for p in Permission.objects.filter(permission_code__in=self.active(ojt))},
                         {"clearance", "finance", "academic"})
        for name in ("Student", "Instructor", "Admin"):  # granted, then revoked again through the UI
            self.assertEqual(self.active(roles[name]), predefined[name], name)
        grants = AccessAuditLog.objects.filter(action="role_permission.grant").values_list("role_id", flat=True)
        self.assertTrue({roles["Instructor"].pk, roles["Student"].pk, roles["Admin"].pk} <= set(grants))
        data["custom_role_id"] = ojt.pk
        roles[CUSTOM_ROLE] = ojt
        data["roles"][CUSTOM_ROLE] = ojt.pk

        # Scenario 3 (assign): another account and the acting account itself.
        report["tsa-assign"] = self.phase("tsa-assign", data)
        self.assertTrue(AccountRole.objects.filter(account=member, role=ojt).exists())
        self.assertTrue(AccountRole.objects.filter(account=tsa, role=ojt).exists())
        self.assertTrue(self.has(tsa, ojt, SIGNATURE) and self.has(member, ojt, CATALOGUE) and self.has(member, ojt, FEES))
        self.assertFalse(self.has(member, roles["Student"], SIGNATURE))  # role context still applies
        report["member-access"] = self.phase("member-access", data)

        # Scenario 6: overrides on the acting account.
        report["tsa-self"] = self.phase("tsa-self", data)
        self.assertEqual(self.overrides(tsa), {(MESSAGES, "Grant"), (DIRECTORY, "Deny")})
        self.assertTrue(self.has(tsa, roles["Instructor"], MESSAGES))
        self.assertFalse(self.has(tsa, roles["Admin"], MESSAGES))           # role-scoped Allow
        self.assertFalse(self.has(tsa, roles["Admin"], DIRECTORY))          # Explicit Deny over the Admin binding
        self.assertTrue(self.has(tsa, roles[TECHNICAL], "access_control.role_permissions.manage"))

        # Scenarios 7 and 8: Allow for a School Admin holder and a Student; Explicit Deny over a role grant.
        report["tsa-overrides"] = self.phase("tsa-overrides", data)
        self.assertEqual(self.overrides(school_admin), {(MESSAGES, "Grant")})
        self.assertTrue(self.has(school_admin, roles["Admin"], MESSAGES))
        self.assertEqual(self.overrides(member), {(ASSIGNMENTS, "Grant"), (SIGNATURE, "Deny")})
        self.assertTrue(self.has(member, roles["Student"], ASSIGNMENTS))
        self.assertFalse(self.has(member, ojt, SIGNATURE))                  # the custom role's grant is overridden
        report["member-denied"] = self.phase("member-denied", data)

        # Scenario 9 (and the end of 6): every override removed, inherited access back.
        report["tsa-restore"] = self.phase("tsa-restore", data)
        self.assertEqual(self.overrides(member) | self.overrides(tsa), set())
        self.assertTrue(self.has(member, ojt, SIGNATURE))
        self.assertFalse(self.has(member, roles["Student"], ASSIGNMENTS))
        self.assertTrue(self.has(tsa, roles["Admin"], DIRECTORY))
        self.assertFalse(self.has(tsa, roles["Instructor"], MESSAGES))
        report["member-restored"] = self.phase("member-restored", data)

        # Scenario 10: a newly registered ordinary permission (a new service, no configuration change).
        self.assertEqual(self.definitions[NEW]["service_code"], "announcements")
        new = self.register(NEW, {CUSTOM_ROLE: ojt})  # its catalogue default bindings name predefined roles only
        self.assertFalse(RolePermission.objects.filter(permission=new).exists())
        self.assertEqual(permission_class(new), "ordinary")
        data["permission_ids"][NEW] = new.pk
        report["tsa-new"] = self.phase("tsa-new", data)
        self.assertEqual(self.active(ojt), {SIGNATURE, FEES, CATALOGUE, NEW})
        self.assertTrue(self.has(member, ojt, NEW))

        # Scenario 11: Treasurer and SSG Advisor appointment decisions; the Treasurer role is managed like any other.
        report["tsa-appoint"] = self.phase("tsa-appoint", data)
        for person, role_name, code in ((candidate, "Treasurer", PAYMENTS), (instructor, "SSG Advisor", MONITORING)):
            assignment = AccountRole.objects.get(account=person, role=roles[role_name])
            decision = AccessAuditLog.objects.get(action=v27.APPOINTMENT_DECISION_ACTION, target_account=person)
            self.assertEqual((decision.actor_account_id, decision.new_value["account_role_id"], decision.reason),
                             (tsa.pk, assignment.pk, "assignment_change"))
            self.assertTrue(self.has(person, roles[role_name], code), role_name)
        self.assertEqual(self.active(roles["Treasurer"]), predefined["Treasurer"] | {MESSAGES})
        self.assertTrue(self.has(candidate, roles["Treasurer"], MESSAGES))

        # Scenario 12: protected root operations refused (API and UI); nothing governance-related changed.
        report["tsa-protected"] = self.phase("tsa-protected", data)
        self.assertEqual(set(RolePermission.objects.filter(permission__permission_code__in=GOVERNANCE)
                             .values_list("role_id", "permission_id", "is_active")), governance_bindings)
        self.assertEqual(set(AccountRole.objects.filter(role=roles[TECHNICAL]).values_list("account_id", flat=True)),
                         technical_holders)
        self.assertEqual(self.active(roles[TECHNICAL]), predefined[TECHNICAL])
        self.assertFalse(AccountPermission.objects.filter(permission__permission_code__in=GOVERNANCE + [BLOCKED]).exists())
        self.assertFalse(RolePermission.objects.filter(permission__permission_code=BLOCKED, is_active=True)
                         .exclude(role__in=[r for n, r in roles.items() if BLOCKED in predefined.get(n, set())]).exists())
        self.assertFalse(AccountRole.objects.filter(account=tsa, role__role_name__in=("Treasurer", "SSG Advisor")).exists())

        # Scenario 3 (revoke) and the end of 11.
        report["tsa-cleanup"] = self.phase("tsa-cleanup", data)
        self.assertFalse(AccountRole.objects.filter(account=member, role=ojt).exists())
        self.assertFalse(AccountRole.objects.filter(account=candidate, role=roles["Treasurer"]).exists())
        self.assertTrue(AccountRole.objects.filter(account=candidate, role=roles["Student"]).exists())  # base role kept
        self.assertFalse(self.has(candidate, roles["Student"], PAYMENTS))
        report["member-gone"] = self.phase("member-gone", data)

        audits = list(AccessAuditLog.objects.order_by("pk")[start:].values_list("action", "reason"))
        self.assertTrue(all(reason in AUDIT_REASON_CODES for _action, reason in audits), audits)
        actions = [action for action, _ in audits]
        for expected in ("role.custom.create", "role.custom.update", "role_permission.grant", "role_permission.revoke",
                         "account.role.assign", "account.role.revoke", v27.APPOINTMENT_DECISION_ACTION):
            self.assertIn(expected, actions)
        self.assertGreaterEqual(sum(a.startswith("account_permission.") for a in actions), 8)
        sys.stdout.write("\nV27_LIVE_REPORT " + json.dumps({"phases": report, "audit": audits}) + "\n")


if __name__ == "__main__":
    failures = IsolatedMySQLRunner(interactive=False, verbosity=1).run_tests([
        "__main__.OrdinaryManagementLiveAcceptance",
    ])
    sys.exit(bool(failures))
