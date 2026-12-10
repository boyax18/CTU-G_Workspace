"""Exercise Phase 1 through React, Django, and disposable MySQL."""

import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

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

from apps.academic.test_wf1101_periods import PASSWORD
from apps.access_control.models import AccountPermission
from apps.accounts.active_role_context import bind_role_scope
from apps.accounts.models import UserProfile
from apps.clearance.models import DepartmentalAppointment, DepartmentalPosition as Position
from apps.clearance.models import RequirementKind as Kind
from apps.clearance.test_clearance_requirements import CONFIG, ClearanceWorld
from apps.clearance.test_departmental_appointments import TECHNICAL
from apps.finance.models import FeeObligation
from apps.signatures import services as signatures, signing
from apps.signatures.test_mt04_signatures import data_url, make_png
from config.test_runner import IsolatedMySQLRunner

RUN = secrets.token_hex(16)
REPO = Path(__file__).resolve().parents[2]
ENV_ALLOWLIST = {
    "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
    "PATHEXT", "COMSPEC", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "HOMEDRIVE",
    "HOMEPATH", "PLAYWRIGHT_EXECUTABLE_PATH", "CTUG_TEST_BROWSER_CHANNEL",
}


def database_identity():
    name = settings.REGISTRATION_TEST_DATABASE
    if not re.fullmatch(r"test_ctug_registration_[0-9a-f]{16}", name):
        raise ImproperlyConfigured("Phase 1 requires the disposable test runner.")
    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE()")
        if cursor.fetchone()[0] != name:
            raise ImproperlyConfigured("Phase 1 refused an unexpected database.")
    return name


def probe(_request):
    return JsonResponse({"database": database_identity(), "run_id": RUN})


urlpatterns = [path("__phase1__/probe/", probe), path("", include("config.urls"))]


@override_settings(**(CONFIG | {"ROOT_URLCONF": __name__, "CSRF_COOKIE_SECURE": False,
                              "SESSION_COOKIE_SECURE": False}))
class Phase1LiveAcceptance(LiveServerTestCase):
    host = "127.0.0.1"

    def browser(self, phase, context):
        environment = {key: val for key, val in os.environ.items() if key.upper() in ENV_ALLOWLIST}
        environment.update(PHASE1_BACKEND=self.live_server_url, PHASE1_DATABASE=database_identity(),
                           PHASE1_RUN=RUN, PHASE1_MODE=phase, PHASE1_TEST_PASSWORD=PASSWORD,
                           PHASE1_FIXTURE=json.dumps(context))
        if len(sys.argv) > 1:
            environment["PHASE1_EVIDENCE"] = str(Path(sys.argv[1]).resolve())
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node is required for the real browser checkpoint.")
        with TemporaryDirectory(prefix="ctug-phase1-frontend-") as build_directory:
            environment["PHASE1_VITE_OUT"] = build_directory
            outcome = subprocess.run([node, "tests/browser/phase1-live.mjs"], cwd=REPO / "frontend", env=environment,
                                     capture_output=True, encoding="utf-8", errors="replace", timeout=420)
        print(outcome.stdout.strip(), flush=True)
        self.assertEqual(outcome.returncode, 0, outcome.stderr[-6500:])

    def test_browser_enrollment_scoped_reassignment_and_archived_protection(self):
        database_identity()
        cache.clear()
        f = ClearanceWorld(seven=True)
        w = f.w
        for account, label in ((f.actor, "Operator"), (w.student, "Student"), (w.admin, "Administrator"),
                               (w.instructor, "Instructor One"), (w.instructor2, "Instructor Two")):
            UserProfile.objects.update_or_create(account=account, defaults={"first_name": "Synthetic", "last_name": label})
        context = {"operator": f.actor.school_id, "student": w.student.school_id, "admin": w.admin.school_id,
                   "instructor": w.instructor.school_id, "replacement": w.instructor2.school_id, "period": f.semester_id}
        with override_settings(WORKSPACE_DEPARTMENTAL_APPOINTMENTS_ENABLED=False):
            self.browser("disabled", context)
        self.assertFalse(DepartmentalAppointment.objects.exists())
        cache.clear()
        self.browser("active", context)
        from apps.clearance.models import SemesterClearance
        clearance = SemesterClearance.objects.get(student=w.student, semester_id=f.semester_id)
        self.assertEqual(clearance.requirements.count(), 13)
        before_fee = FeeObligation.objects.values().get()
        subject = clearance.requirements.filter(kind=Kind.SUBJECT_INSTRUCTOR).first()
        self.assertEqual(subject.signatory_id, w.instructor.pk)
        with bind_role_scope(w.instructor.pk, w.roles["Instructor"].pk):
            signatures.save(actor=w.instructor, image=data_url(make_png()), source="drawn", expected_current_id=None)
            signing.sign_requirement(actor=w.instructor, requirement_id=subject.pk, confirmed=True)
        original_signoff = subject.signoffs.values().get()
        f.close()
        cache.clear()
        self.browser("closed", context)
        lab = clearance.requirements.get(kind=Kind.COMPUTER_LAB)
        department = clearance.requirements.get(kind=Kind.ORGANIZATION_ADVISER)
        change = lab.assignment_changes.select_related("new_appointment").get()
        self.assertEqual((lab.signatory_id, change.previous_signatory_id, change.new_signatory_id,
                          change.new_appointment.appointed_by_id, change.new_appointment.appointed_role_id),
                         (w.instructor2.pk, w.instructor.pk, w.instructor2.pk, f.actor.pk, w.roles[TECHNICAL].pk))
        self.assertEqual(department.signatory_id, w.instructor.pk)
        self.assertEqual(subject.signoffs.values().get(), original_signoff)
        self.assertEqual(FeeObligation.objects.values().get(), before_fee)
        f.close(archive=True)
        deny = AccountPermission.objects.create(account=f.actor, permission=f.permission, effect="Deny")
        cache.clear()
        self.browser("deny", context)
        deny.delete()
        cache.clear()
        self.browser("archived", context)
        self.assertEqual(lab.assignment_changes.count(), 1)
        self.assertEqual(subject.signoffs.values().get(), original_signoff)
        self.assertEqual(FeeObligation.objects.values().get(), before_fee)
        self.assertEqual(clearance.requirements.count(), 13)
        print("Database verified: 13 requirements, 1 audited transfer, original sign-off and fee unchanged.", flush=True)


if __name__ == "__main__":
    failures = IsolatedMySQLRunner(interactive=False, verbosity=2).run_tests(["__main__.Phase1LiveAcceptance"])
    sys.exit(bool(failures))
