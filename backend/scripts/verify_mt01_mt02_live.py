"""MT-01 Enrollment Verification and MT-02 Account Directory real-stack acceptance on disposable MySQL.

Run from backend (blank LAN role-context variables, like every isolated run):
    .venv/Scripts/python.exe scripts/verify_mt01_mt02_live.py [evidence-directory]

Real Django live server, real Vite, headless Edge and the guarded IsolatedMySQLRunner database
(test_ctug_registration_<16 hex>, created and destroyed for this run). Every account and record is synthetic.
This script seeds the HDAC world and the earlier School Year through the real services (activation,
Instructor Subject Assignments, the four steps and the atomic finalization); the browser phases
(frontend/tests/browser/mt01-mt02-live.mjs) use only the real UI and real API requests and the database is
verified between phases. Clearances of earlier semesters are marked Cleared directly (no signing workflow
exists yet), exactly as the isolated eligibility tests do. The only test-only route is the identity probe
in this script's URLconf (never config.urls). Nothing touches ctug_workspace.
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
from django.utils import timezone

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


urlpatterns = [path("__acr__/probe/", probe), path("", include("config.urls"))]

from apps.academic import dependencies  # noqa: E402
from apps.academic.models import ParticipationSubject, Semester, SemesterParticipation, SubjectOffering  # noqa: E402
from apps.academic.test_academic_configuration import CONFIG  # noqa: E402
from apps.academic.test_student_onboarding import (  # noqa: E402
    ONBOARD, OnboardingWorld, build_catalogue, finalize, irregular_steps, open_semester, record, regular_steps,
)
from apps.academic.test_wf1101_lifecycle import deactivate, reactivate  # noqa: E402
from apps.academic.test_wf1101_periods import PASSWORD  # noqa: E402
from apps.access_control.models import AccountRole, Permission, Role, RolePermission, Service  # noqa: E402
from apps.accounts.models import UserProfile  # noqa: E402
from apps.clearance.models import ClearanceRequirement, SemesterClearance  # noqa: E402
from apps.finance.models import FeeObligation  # noqa: E402

LIVE = dict(ONBOARD, **CONFIG, WORKSPACE_ACCOUNT_DIRECTORY_ENABLED=True, WORKSPACE_ACCOUNT_STATUS_ENABLED=False,
            ROOT_URLCONF=__name__, CSRF_COOKIE_SECURE=False, SESSION_COOKIE_SECURE=False)
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
EVIDENCE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None


def clear(student, semester_id):
    """TEST ONLY (as EligibilityTests.sign_all): no signing workflow exists yet."""
    clearance = SemesterClearance.objects.get(student=student, semester_id=semester_id)
    ClearanceRequirement.objects.filter(clearance=clearance).update(status="Signed", signed_at=timezone.now())
    SemesterClearance.objects.filter(pk=clearance.pk).update(status="Cleared", cleared_at=timezone.now())


@override_settings(**LIVE)
class EnrollmentVerificationDirectoryLiveAcceptance(LiveServerTestCase):
    host = "127.0.0.1"

    def phase(self, name, data=None):
        cache.clear()  # login throttles are per run, never shared with a real environment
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
        result = subprocess.run([node, "tests/browser/mt01-mt02-live.mjs"], cwd=FRONTEND, env=environment,
                                capture_output=True, text=True, timeout=600, check=False)
        sys.stdout.write(f"\n--- phase {name} (exit {result.returncode}) ---\n{result.stdout[-4000:]}\n")
        self.assertEqual(result.returncode, 0, result.stdout[-6000:] + result.stderr[-6000:])
        return json.loads(result.stdout.strip().splitlines()[-1])

    def test_real_stack_enrollment_verification_and_account_directory(self):
        self.assertEqual(_database(), settings.REGISTRATION_TEST_DATABASE)
        w = OnboardingWorld()
        cat = build_catalogue(w)
        accounts = Service.objects.create(service_code="accounts", service_name="Accounts")
        Service.objects.create(service_code="access_control", service_name="Access Control")
        read = Permission.objects.create(service=accounts, permission_code="accounts.school_accounts.read",
                                         permission_name="read", module_name="school_accounts", action_name="read")
        RolePermission.objects.create(role=w.roles["Admin"], permission=read)  # the pinned School Admin read binding
        first_timer = w.account("MT02-STU4", "Student", "Treasurer")
        AccountRole.objects.create(account=w.instructor2, role=Role.objects.create(role_name="Org Moderator"))
        for account, (first, last) in {w.admin: ("Sample", "Administrator"), w.student: ("Ana", "Returning"),
                                       w.student2: ("Ben", "Irregular"), first_timer: ("Cora", "Firsttime"),
                                       w.instructor: ("Maria", "Santos"), w.instructor2: ("Jose", "Reyes"),
                                       w.treasurer: ("Tomas", "Treasurer")}.items():
            UserProfile.objects.update_or_create(account=account, defaults={"first_name": first, "last_name": last})

        # ---- S.Y. 2025-2026 through the real services (finalized, then cleared) -----------------------------
        y25s1 = open_semester(w, cat, 2025, 1)["semester_id"]
        regular_steps(w.student, cat)  # Regular, year 1, BSIT - 1A
        finalize(w.student)
        regular_steps(w.student2, cat, section="1-B")
        finalize(w.student2)
        for student in (w.student, w.student2):
            clear(student, y25s1)
        y25s2 = open_semester(w, cat, 2025, 2)["semester_id"]
        offering = SubjectOffering.objects.get(semester_id=y25s2, section_id=cat["sections"]["1-B"])
        irregular_steps(w.student, cat, [offering.pk])  # Irregular without a Class Section of their own
        finalize(w.student)
        regular_steps(w.student2, cat)
        finalize(w.student2)
        for student in (w.student, w.student2):
            clear(student, y25s2)
        # ---- S.Y. 2026-2027 First semester: the Active semester of the browser phases ----------------------
        y26s1 = open_semester(w, cat, 2026, 1)["semester_id"]
        second_year = SubjectOffering.objects.get(semester_id=y26s1, section_id=cat["sections"]["2-A"])
        irregular_steps(w.student2, cat, [second_year.pk], year=2)  # finalized without a Class Section
        finalize(w.student2)
        record(w, first_timer, y26s1, cat, ["MATH 101", "IT 101"], classification="newcomer")  # first-time evidence
        # MT-05: history shows each class's own MIS code, so the expected codes come from the actual class records.
        older = sorted(ParticipationSubject.objects.filter(participation__student=w.student,
                                                           participation__semester__school_year__start_year=2025)
                       .values_list("offering__mis_code", flat=True))
        self.assertEqual(len(older), 3)
        self.assertTrue(all(older) and second_year.mis_code)
        data = {"codes": {"current": second_year.mis_code, "older": older}, "accounts": {"admin": w.admin.school_id, "returning": w.student.school_id, "irregular": w.student2.school_id,
                             "first_time": first_timer.school_id, "instructor": w.instructor.school_id,
                             "instructor2": w.instructor2.school_id, "treasurer": w.treasurer.school_id},
                "returning_id": w.student.pk}
        before = SemesterParticipation.objects.filter(student=w.student).count()

        directory_before = self.phase("admin-before", data)
        students = self.phase("students", data)
        mine = SemesterParticipation.objects.select_related("section__course").get(student=w.student, semester_id=y26s1)
        self.assertEqual((mine.student_type, mine.year_level, mine.section.display_name, mine.verification_basis),
                         ("Regular", 2, "BSIT - 2A", "student_confirmed"))
        self.assertEqual(SemesterParticipation.objects.filter(student=w.student).count(), before + 1)
        self.assertEqual(ParticipationSubject.objects.filter(participation=mine).count(), 1)
        clearance = SemesterClearance.objects.get(participation=mine)
        self.assertEqual((clearance.status, ClearanceRequirement.objects.filter(clearance=clearance).count()), ("Uncleared", 3))
        self.assertEqual(str(FeeObligation.objects.get(participation=mine).amount), "1500.00")
        self.assertFalse(SemesterParticipation.objects.filter(student=first_timer).exists())  # four steps shown, nothing created
        directory_after = self.phase("admin-after", data)

        # ---- No Active semester, then reactivation without a second Enrollment Verification ----------------
        deactivate(w.admin, y26s1, source=dependencies.DEFAULT_BUNDLE)
        idle = self.phase("idle", data)
        counts = (SemesterParticipation.objects.count(), SemesterClearance.objects.count(), FeeObligation.objects.count())
        reactivate(w.admin, y26s1, source=dependencies.DEFAULT_BUNDLE)
        reactivated = self.phase("reactivated", data)
        self.assertEqual((SemesterParticipation.objects.count(), SemesterClearance.objects.count(), FeeObligation.objects.count()),
                         counts)  # no duplicate participation, clearance or fee obligation
        # ---- A new applicable semester needs its own Enrollment Verification -------------------------------
        for student in (w.student, w.student2):
            clear(student, y26s1)
        y26s2 = open_semester(w, cat, 2026, 2)["semester_id"]
        self.assertEqual(Semester.objects.get(pk=y26s1).status, "Closed")
        new_semester = self.phase("new-semester", data)
        self.assertFalse(SemesterParticipation.objects.filter(semester_id=y26s2).exists())
        self.assertEqual(SemesterParticipation.objects.filter(student=w.student).count(), 3)  # history kept, nothing new
        print(json.dumps({"database": settings.REGISTRATION_TEST_DATABASE, "admin_before": directory_before,
                          "students": students, "admin_after": directory_after, "idle": idle, "reactivated": reactivated,
                          "new_semester": new_semester}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    failures = IsolatedMySQLRunner(interactive=False, verbosity=1).run_tests([
        "__main__.EnrollmentVerificationDirectoryLiveAcceptance",
    ])
    sys.exit(bool(failures))
