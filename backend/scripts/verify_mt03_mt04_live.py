"""MT-03 Access Control Management and MT-04 signatures: real-stack acceptance on disposable MySQL.

Run from backend (blank LAN role-context variables, like every isolated run):
    .venv/Scripts/python.exe scripts/verify_mt03_mt04_live.py [evidence-directory]

Real Django live server (the isolated review URLconf, as every WF-03 route requires), real Vite, headless Edge
and the guarded IsolatedMySQLRunner database (test_ctug_registration_<16 hex>, created and destroyed for this run).
Every account and record is synthetic. The seeded world uses real catalogue codes; the browser phases
(frontend/tests/browser/mt03-mt04-live.mjs) use only the real UI and real API requests, and the database is checked
between phases. Clearance signing has no HTTP route yet (WF-06.03), so this driver calls the reusable signing
service directly with an explicit role scope, exactly as WF-06 will. Nothing touches ctug_workspace.

Steps (MT-03/MT-04 specification, real-stack integration):
 1-5  tsa:            Technical Super Admin, five mini-features, custom role, permission, assignment, effective access
 6-8  member:         the test account configures and replaces its signature; history preserved
 8    instructor-*:   an approval keeps the exact version after the signer replaces the signature
 9    tsa-deny/denied: Explicit Deny and unauthorized access refused
 10   (this driver):  signing integration boundaries (service refusals, no HTTP signing route)
"""

import hashlib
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

from apps.academic.test_student_onboarding import ONBOARD, OnboardingWorld, build_catalogue, finalize, open_semester, regular_steps  # noqa: E402
from apps.academic.test_wf1101_periods import PASSWORD  # noqa: E402
from apps.access_control import custom_roles as cr  # noqa: E402
from apps.access_control.audit import AUDIT_REASON_CODES  # noqa: E402
from apps.access_control.models import AccessAuditLog, AccountPermission, AccountRole, Permission, Role, RolePermission, Service  # noqa: E402
from apps.access_control.test_mt03_access_control_management import ISOLATED  # noqa: E402
from apps.accounts.active_role_context import bind_role_scope  # noqa: E402
from apps.accounts.models import Account, UserProfile  # noqa: E402
from apps.clearance.models import ClearanceRequirement, RequirementKind, RequirementSignoff  # noqa: E402
from apps.signatures import signing  # noqa: E402
from apps.signatures.models import Signature, SignatureAuditLog  # noqa: E402

LIVE = dict(ONBOARD, **{**ISOLATED, "ROOT_URLCONF": __name__}, CSRF_COOKIE_SECURE=False, SESSION_COOKIE_SECURE=False,
            WORKSPACE_ROLE_ASSIGNMENT_ENABLED=True, WORKSPACE_WF0305_EFFECTIVE_ACCESS_INSPECT_ENABLED=True,
            WORKSPACE_SIGNATURES_ENABLED=True, WORKSPACE_CLEARANCE_SIGNING_ENABLED=True)
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
EVIDENCE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
GOVERNANCE = ["access_control.catalogue.read", cr.CUSTOM_ROLES_CODE, "access_control.role_permissions.manage",
              "access_control.account_permissions.manage", "access_control.admin_assignments.manage",
              "access_control.effective_permissions.inspect", "access_control.delegate.clearance",
              "access_control.delegate.finance"]
# Real catalogue codes and their pinned default bindings (catalogue v2.0, unchanged by v2.4).
CLEARANCE = {"clearance.signatures.self.manage": ["Instructor", "Treasurer", "Admin"],
             "clearance.subject_requests.sign": ["Instructor"],
             "clearance.organization_requests.sign": [],
             "clearance.signatories.manage": []}
MANAGE = "clearance.signatures.self.manage"


def refusal(**kwargs):
    try:
        signing.sign_requirement(**kwargs)
    except signing.SigningRefused as exc:
        return exc.reason
    return "signed"


@override_settings(**LIVE)
class AccessControlSignaturesLiveAcceptance(LiveServerTestCase):
    host = "127.0.0.1"

    def phase(self, name, data=None):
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
                            "CTUG_ACR_DATA": json.dumps(data or {})})
        if EVIDENCE:
            environment["CTUG_ACR_EVIDENCE"] = str(EVIDENCE)
        result = subprocess.run([node, "tests/browser/mt03-mt04-live.mjs"], cwd=FRONTEND, env=environment,
                                capture_output=True, text=True, timeout=600, check=False)
        sys.stdout.write(f"\n--- phase {name} (exit {result.returncode}) ---\n{result.stdout[-4000:]}\n")
        self.assertEqual(result.returncode, 0, result.stdout[-6000:] + result.stderr[-6000:])
        return json.loads(result.stdout.strip().splitlines()[-1])

    def seed(self):
        # The academic world is seeded by the real services exactly as the isolated tests do (no role-context scope);
        # every browser phase then runs with the active role context on.
        with override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=False):
            return self._seed()

    def _seed(self):
        w = OnboardingWorld()
        cat = build_catalogue(w)
        Service.objects.get_or_create(service_code="accounts", defaults={"service_name": "Accounts"})
        access = Service.objects.get_or_create(service_code="access_control", defaults={"service_name": "Access Control"})[0]
        clearance = Service.objects.get(service_code="clearance")
        Role.objects.get_or_create(role_name="Technical Super Admin")
        roles = {r.role_name: r for r in Role.objects.all()}
        for code in GOVERNANCE:
            permission = Permission.objects.create(service=access, permission_code=code, permission_name=code,
                                                   module_name="access_control", action_name="manage")
            RolePermission.objects.create(role=roles["Technical Super Admin"], permission=permission)
        finance = Service.objects.get_or_create(service_code="finance", defaults={"service_name": "SSG Finance"})[0]
        Permission.objects.get_or_create(permission_code="finance.payments.record", defaults={  # the delegation policy's code
            "service": finance, "permission_name": "Record payments", "module_name": "payments", "action_name": "record"})
        for code, holders in CLEARANCE.items():
            permission = Permission.objects.get_or_create(
                permission_code=code, defaults={"service": clearance, "permission_name": code, "module_name": "clearance",
                                                "action_name": "act"})[0]
            for holder in holders:
                RolePermission.objects.get_or_create(role=roles[holder], permission=permission)
        technical = w.account("MT03-TSA", "Instructor", "Admin", "Technical Super Admin")
        member = w.account("MT03-LIB", "Student")
        names = {technical: ("Tess", "Technical"), member: ("Lia", "Clerk"), w.admin: ("Sample", "Administrator"),
                 w.instructor: ("Maria", "Santos"), w.student: ("Ana", "Student")}
        for account, (first, last) in names.items():
            UserProfile.objects.update_or_create(account=account, defaults={"first_name": first, "last_name": last})
        open_semester(w, cat)
        regular_steps(w.student, cat)
        self.assertEqual(finalize(w.student)["outcome"], "completed")  # clearance requirements exist before signing
        return w, technical, member

    def test_real_stack_access_control_and_signatures(self):
        self.assertEqual(_database(), settings.REGISTRATION_TEST_DATABASE)
        w, technical, member = self.seed()
        subject = ClearanceRequirement.objects.filter(kind=RequirementKind.SUBJECT_INSTRUCTOR, signatory=w.instructor).first()
        fee = ClearanceRequirement.objects.filter(kind=RequirementKind.TREASURER_FEE).first()
        data = {"accounts": {"technical": technical.school_id, "member": member.school_id, "admin": w.admin.school_id,
                             "instructor": w.instructor.school_id},
                "member_id": member.pk, "requirement_id": subject.pk, "custom_role": "Library Clerk", "manage": MANAGE}
        report = {}

        # ---- Steps 1-5: Technical Super Admin --------------------------------------------------------------------
        before_audit = AccessAuditLog.objects.count()
        member_version = Account.objects.get(pk=member.pk).session_revocation_version
        report["tsa"] = self.phase("tsa", data)
        clerk = Role.objects.get(role_name="Library Clerk")
        self.assertTrue(cr.is_custom_role(clerk) and clerk.is_active)
        self.assertEqual(set(RolePermission.objects.filter(role=clerk, is_active=True).values_list("permission__permission_code", flat=True)),
                         {MANAGE})  # exactly the one permitted ordinary code, no governance code
        self.assertTrue(AccountRole.objects.filter(account=member, role=clerk).exists())
        self.assertGreater(Account.objects.get(pk=member.pk).session_revocation_version, member_version)
        audits = list(AccessAuditLog.objects.order_by("pk")[before_audit:].values_list("action", "reason"))
        self.assertIn(("role.custom.create", "assignment_change"), audits)
        self.assertTrue(all(reason in AUDIT_REASON_CODES for _action, reason in audits), audits)  # fixed codes only
        data["custom_role_id"] = clerk.pk

        # ---- Steps 6-8: the test account's own signature (draw, replace, history) ----------------------------
        report["member"] = self.phase("member", data)
        versions = list(Signature.objects.filter(account=member).order_by("version"))
        self.assertEqual([(v.version, v.source, v.is_active) for v in versions], [(1, "drawn", False), (2, "uploaded", True)])
        for version in versions:  # the stored bytes are exactly what was validated and hashed, before and after
            self.assertEqual(hashlib.sha256(bytes(version.image)).hexdigest(), version.sha256)
        self.assertEqual(list(SignatureAuditLog.objects.filter(account=member).order_by("pk").values_list("action", flat=True)),
                         ["created", "replaced"])
        data["member_signature_id"] = versions[0].pk
        # Step 10 (on a pending requirement): a custom-role holder with an active signature still cannot sign a
        # requirement it is not the assigned signatory of, and holds no subject signing authority.
        with bind_role_scope(member.pk, clerk.pk):
            member_refusal = refusal(actor=member, requirement_id=subject.pk, confirmed=True)

        # ---- Step 8: an approval keeps the exact version after the signer replaces the signature -------------
        report["instructor_save"] = self.phase("instructor-save", data)
        first = Signature.objects.get(account=w.instructor, is_active=True)
        with bind_role_scope(w.instructor.pk, Role.objects.get(role_name="Instructor").pk):
            self.assertEqual(refusal(actor=w.instructor, requirement_id=subject.pk, confirmed=False), "confirmation_required")
            signoff_id = signing.sign_requirement(actor=w.instructor, requirement_id=subject.pk, confirmed=True)
        report["instructor_replace"] = self.phase("instructor-replace", data)
        signoff = RequirementSignoff.objects.get(pk=signoff_id)
        replaced = Signature.objects.get(pk=first.pk)
        self.assertEqual((signoff.signature_id, signoff.signature_sha256, replaced.is_active), (first.pk, first.sha256, False))
        self.assertEqual(hashlib.sha256(bytes(signing.signoff_signature_image(signoff))).hexdigest(), first.sha256)
        self.assertEqual(signoff.acting_role.role_name, "Instructor")
        self.assertEqual(Signature.objects.filter(account=w.instructor).count(), 2)

        # ---- Step 9: Explicit Deny through Account overrides, then refused access -------------------------------
        report["tsa_deny"] = self.phase("tsa-deny", data)
        deny = AccountPermission.objects.get(account=member, permission__permission_code=MANAGE, is_active=True)
        self.assertEqual(deny.effect, "Deny")
        report["denied"] = self.phase("denied", data)
        self.assertEqual(Signature.objects.filter(account=member).count(), 2)  # nothing changed or deleted by the denial

        # ---- Step 10: signing integration boundaries (service; no HTTP route until WF-06.03) ----------------------
        with bind_role_scope(w.instructor.pk, Role.objects.get(role_name="Instructor").pk):
            boundaries = {"already_decided": refusal(actor=w.instructor, requirement_id=subject.pk, confirmed=True),
                          "unresolved_fee_signatory": refusal(actor=w.instructor, requirement_id=fee.pk, confirmed=True),
                          "unknown_requirement": refusal(actor=w.instructor, requirement_id=999_999, confirmed=True)}
            with override_settings(WORKSPACE_CLEARANCE_SIGNING_ENABLED=False):
                boundaries["switch_off"] = refusal(actor=w.instructor, requirement_id=subject.pk, confirmed=True)
        boundaries["custom_role_member"] = member_refusal
        self.assertEqual(boundaries, {"already_decided": "already_decided", "unresolved_fee_signatory": "signatory_unresolved",
                                      "unknown_requirement": "not_found", "switch_off": "not_enabled",
                                      "custom_role_member": boundaries["custom_role_member"]})
        self.assertIn(member_refusal, {"not_signatory", "not_authorized"})  # never signs: not the assigned signatory
        self.assertEqual(RequirementSignoff.objects.count(), 1)
        report["signing_boundaries"] = boundaries
        print(json.dumps({"database": settings.REGISTRATION_TEST_DATABASE, **report}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    failures = IsolatedMySQLRunner(interactive=False, verbosity=1).run_tests([
        "__main__.AccessControlSignaturesLiveAcceptance",
    ])
    sys.exit(bool(failures))
