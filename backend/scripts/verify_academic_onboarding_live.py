"""Academic Configuration and onboarding real-stack acceptance on disposable MySQL.

Run from backend (blank LAN role-context variables, like every isolated run):
    .venv/Scripts/python.exe scripts/verify_academic_onboarding_live.py [evidence-directory]

Uses the guarded IsolatedMySQLRunner (a test_ctug_registration_<16 hex> database created and destroyed for
this run), the installed Node/Edge and the frontend dependencies. Every account and record is synthetic.
The browser phases (frontend/tests/browser/academic-onboarding-live.mjs) use only the real UI and real
API requests; this script seeds the HDAC world (roles, pinned permission bindings, synthetic accounts and
a Draft school year) and verifies the database between phases. The only test-only routes live in this
script's URLconf (never config.urls): an identity probe and a one-shot finalization failure switch.
Nothing touches ctug_workspace, no catalogue is changed and no permission is granted beyond the
pinned defaults the isolated test suites already use.
"""

import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from unittest.mock import patch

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
from django.views.decorators.csrf import csrf_exempt

from config.test_runner import IsolatedMySQLRunner

if not re.fullmatch(r"test_ctug_registration_[0-9a-f]{16}", settings.REGISTRATION_TEST_DATABASE):
    raise ImproperlyConfigured("Live acceptance requires guarded disposable settings.")

RUN_ID = secrets.token_hex(16)
FAIL_NEXT = {"armed": False, "fired": 0}


def _database():
    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE()")
        name = cursor.fetchone()[0]
    if name != settings.REGISTRATION_TEST_DATABASE:
        raise ImproperlyConfigured("Refusing live acceptance against an unexpected database.")
    return name


def probe(request):
    return JsonResponse({"database": _database(), "run_id": RUN_ID})


@csrf_exempt
def fail_next(request):
    """TEST ONLY (this URLconf only): the next finalization fails at its fee-obligation step."""
    _database()
    if request.method != "POST" or request.headers.get("X-Acr-Run") != RUN_ID:
        return JsonResponse({"error": "refused"}, status=403)
    FAIL_NEXT["armed"] = True
    return JsonResponse({"armed": True})


urlpatterns = [
    path("__acr__/probe/", probe),
    path("__acr__/fail-next/", fail_next),
    path("", include("config.urls")),
]


def _failing(step):
    if step == "obligation" and FAIL_NEXT["armed"]:
        FAIL_NEXT["armed"] = False
        FAIL_NEXT["fired"] += 1
        raise RuntimeError("injected failure (live acceptance)")


from apps.academic import dependencies, instructor_access as ia, services, teaching  # noqa: E402
from apps.academic.models import (  # noqa: E402
    MAX_YEAR_LEVEL, SECTION_LETTERS, AcademicConfigurationAuditLog, AcademicPeriodAuditLog, Course, ParticipationSubject,
    Section, Semester, SemesterOnboarding, SemesterParticipation, Subject, SubjectOffering, TeachingAssignment,
)
from apps.academic.test_academic_configuration import CONFIG  # noqa: E402
from apps.academic.test_student_onboarding import ONBOARD, OnboardingWorld, approve_fee  # noqa: E402
from apps.academic.test_wf1101_periods import PASSWORD, activate, close  # noqa: E402
from apps.clearance.models import ClearanceRequirement, SemesterClearance  # noqa: E402
from apps.finance import fees  # noqa: E402
from apps.finance.models import FeeObligation  # noqa: E402

LIVE = dict(ONBOARD, **CONFIG, WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED=True, WORKSPACE_ACADEMIC_CATALOGUE_ENABLED=True,
            ROOT_URLCONF=__name__,
            CSRF_COOKIE_SECURE=False, SESSION_COOKIE_SECURE=False)
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
EVIDENCE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None


@override_settings(**LIVE)
class AcademicOnboardingLiveAcceptance(LiveServerTestCase):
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
        result = subprocess.run([node, "tests/browser/academic-onboarding-live.mjs"], cwd=FRONTEND, env=environment,
                                capture_output=True, text=True, timeout=600, check=False)
        sys.stdout.write(f"\n--- phase {name} (exit {result.returncode}) ---\n{result.stdout[-4000:]}\n")
        self.assertEqual(result.returncode, 0, result.stdout[-6000:] + result.stderr[-6000:])
        return json.loads(result.stdout.strip().splitlines()[-1])

    def test_real_stack_academic_configuration_and_onboarding(self):
        self.assertEqual(_database(), settings.REGISTRATION_TEST_DATABASE)
        w = OnboardingWorld()
        w._perm(w.clearance, ia.ASSIGNMENTS_CODE, "Instructor")
        w._perm(w.clearance, ia.STUDENTS_CODE, "Instructor")
        student3 = w.account("WF0505-STU3", "Student")
        from apps.accounts.models import UserProfile  # synthetic names, like every approved registration has
        for account, (first_name, last_name) in ((w.admin, ("Sample", "Administrator")), (w.student, ("Ana", "Regular")),
                                                 (w.student2, ("Ben", "Irregular")), (student3, ("Cora", "Waiting")),
                                                 (w.instructor, ("Maria", "Santos")), (w.instructor2, ("Jose", "Reyes"))):
            UserProfile.objects.update_or_create(account=account, defaults={"first_name": first_name, "last_name": last_name})
        year = services.create_school_year(actor=w.admin, start_year=2026)
        first, second = (s["semester_id"] for s in year["semesters"])
        # Two synthetic courses contribute 48 active section definitions with unknown participation.
        # The three sections configured in the UI make this a two-page readiness result.
        for code in ("ZZREADY1", "ZZREADY2"):
            course = Course.objects.create(code=code, name="Readiness fixture", created_by=w.admin)
            Section.objects.bulk_create([Section(course=course, year_level=level, section_letter=letter, created_by=w.admin)
                for level in range(1, MAX_YEAR_LEVEL + 1) for letter in SECTION_LETTERS])
        accounts = {"admin": w.admin.school_id, "student": w.student.school_id, "student2": w.student2.school_id,
                    "student3": student3.school_id, "instructor": w.instructor.school_id,
                    "instructor2": w.instructor2.school_id}
        data = {"accounts": accounts, "semester_id": first}

        # ---- Phase 1: School Admin configuration through the real UI --------------------------------
        admin = self.phase("admin", data)
        # The separate activation phase has its own isolated cache window, like each live phase.
        activation = self.phase("activation", data)
        subjects = {s.code: s for s in Subject.objects.all()}
        # AC-V06: one unclassified Units value; NULL (not recorded) and 0.0 stay distinct.
        self.assertEqual({c: (str(s.units) if s.units is not None else None) for c, s in subjects.items()},
                         {"CC 101": "3.0", "CC 102": "3.0", "CC 102L": "1.0", "GE 01": "1.5", "NSTP 1": None,
                          "CC 103": "3.0", "GE 00": "0.0"})
        # MT-05: a reusable Subject has no MIS code (the retired legacy column was never written).
        self.assertEqual({c: s.mis_code for c, s in subjects.items()}, dict.fromkeys(subjects))
        self.assertEqual(dict(Section.objects.filter(course__code="BSIT").values_list("section_letter", "adviser_id")),
                         {"A": w.instructor2.pk, "B": None, "C": None})
        # AC-V03: no offering was created by hand; Instructor Subject Assignments created every class record.
        offerings = SubjectOffering.objects.filter(semester_id=first)
        self.assertEqual(offerings.count(), 14)  # 1A and 1B: five subjects each; 1C: four (NSTP 1 not yet assigned)
        # MT-05: every class has its own MIS code, stored exactly as entered (spaces trimmed; leading zeros and letter
        # case kept). The same Subject has a different code in each section; 1C's laboratory code was corrected once.
        class_codes = {(o.section.section_letter, o.subject.code): o.mis_code
                       for o in offerings.select_related("section", "subject")}
        self.assertEqual(class_codes, {
            ("A", "CC 101"): "010021", ("A", "CC 102"): "010022", ("A", "CC 102L"): "010023", ("A", "GE 01"): "010024",
            ("A", "NSTP 1"): "010025",
            ("B", "CC 101"): "010031", ("B", "CC 102"): "010032", ("B", "CC 102L"): "010033", ("B", "GE 01"): "010034",
            ("B", "NSTP 1"): "010035",
            ("C", "CC 101"): "0aB-41", ("C", "CC 102"): "010042", ("C", "CC 102L"): "0Lb-43", ("C", "GE 01"): "010044"})
        corrections = AcademicConfigurationAuditLog.objects.filter(action="academic.offering.mis_code")
        self.assertEqual([(a.old_value, a.new_value) for a in corrections], [({"mis_code": "010043"}, {"mis_code": "0Lb-43"})])
        self.assertEqual(offerings.filter(subject__code="CC 101").values("section_id").distinct().count(), 3)
        self.assertEqual(TeachingAssignment.objects.filter(status="Active").count(), 14)
        self.assertEqual(set(TeachingAssignment.objects.filter(offering__section__section_letter="A")
                             .values_list("instructor_id", flat=True)), {w.instructor.pk})
        self.assertFalse(offerings.filter(teaching_assignments__isnull=True).exists())  # refused requests left nothing
        # AC-V04: the UI deactivated and reactivated the semester; nothing else changed.
        self.assertEqual(Semester.objects.get(pk=first).status, "Active")
        self.assertEqual(list(AcademicPeriodAuditLog.objects.filter(semester_id=first).order_by("pk")
                              .values_list("action", flat=True))[-3:],
                         ["academic.semester.activate", "academic.semester.deactivate", "academic.semester.reactivate"])

        # ---- Phase 2: Regular, Irregular and blocked Students ---------------------------------------------
        with patch("apps.academic.onboarding._fail", side_effect=_failing):
            students = self.phase("students", {**data, **activation})
        self.assertEqual(FAIL_NEXT["fired"], 1)  # the injected failure really happened and rolled back
        regular = SemesterParticipation.objects.get(student=w.student, semester_id=first)
        irregular = SemesterParticipation.objects.get(student=w.student2, semester_id=first)
        for participation, kind, count in ((regular, "Regular", 5), (irregular, "Irregular", 5)):
            self.assertEqual((participation.student_type, participation.verification_basis, participation.evidence_id),
                             (kind, "student_confirmed", None))
            self.assertEqual(ParticipationSubject.objects.filter(participation=participation).count(), count)
            clearance = SemesterClearance.objects.get(participation=participation)
            self.assertEqual((clearance.status, ClearanceRequirement.objects.filter(clearance=clearance).count()),
                             ("Uncleared", count + 2))
            obligation = FeeObligation.objects.get(participation=participation)
            self.assertEqual(str(obligation.amount), "1500.00")
        self.assertEqual(SemesterParticipation.objects.count(), 2)  # duplicate submission created nothing
        self.assertEqual(FeeObligation.objects.count(), 2)
        self.assertEqual(SemesterOnboarding.objects.get(student=w.student).status, "Completed")
        self.assertEqual(SemesterOnboarding.objects.get(student=student3).status, "Draft")  # blocked, nothing created
        self.assertFalse(SemesterParticipation.objects.filter(student=student3).exists())
        sections = {row.offering.section.display_name for row in ParticipationSubject.objects.select_related(
            "offering__section__course").filter(participation=irregular)}
        self.assertEqual(sections, {"BSIT - 1A", "BSIT - 1B"})  # offerings from two sections
        # MT-05: the Students' records reference the actual classes and show those classes' own codes.
        self.assertEqual(sorted(ParticipationSubject.objects.filter(participation=irregular)
                                .values_list("offering__mis_code", flat=True)),
                         ["010021", "010024", "010032", "010033", "010035"])
        self.assertEqual(sorted(ParticipationSubject.objects.filter(participation=regular)
                                .values_list("offering__mis_code", flat=True)),
                         ["010021", "010022", "010023", "010024", "010025"])

        # ---- Phase 3: Instructor visibility and the reassignment guard ------------------------------------
        reassign = self.phase("instructor", {**data, **activation, **students})
        target = SubjectOffering.objects.get(pk=reassign["guarded_offering_id"])
        self.assertEqual(teaching.current_assignment(target).instructor_id, w.instructor.pk)  # refused: unchanged
        pending = ClearanceRequirement.objects.filter(offering=target)
        self.assertTrue(pending.exists())
        self.assertEqual(set(pending.values_list("signatory_id", flat=True)), {w.instructor.pk})
        # Fixture standing in for the future WF-06 signing workflow: the instructor signs every requirement of
        # this one offering. Only then may it change hands; the signed decisions must stay untouched.
        pending.update(status="Signed", signed_at=timezone.now())
        decisions = list(pending.order_by("pk").values("pk", "signatory_id", "status", "signed_at"))
        moved = self.phase("reassign", {**data, **activation, **students, **reassign})
        self.assertEqual(teaching.current_assignment(target).instructor_id, w.instructor2.pk)
        self.assertEqual(list(ClearanceRequirement.objects.filter(offering=target).order_by("pk")
                              .values("pk", "signatory_id", "status", "signed_at")), decisions)
        self.assertEqual(TeachingAssignment.objects.filter(offering=target).count(), 2)  # history kept
        target.refresh_from_db()
        self.assertEqual(target.mis_code, "010021")  # MT-05: replacing the instructor never changes the class code
        first_codes = dict(SubjectOffering.objects.filter(semester_id=first).values_list("offering_id", "mis_code"))

        # ---- Phase 4: the next semester refuses a Student whose previous clearance is uncleared -----------
        close(w.admin, first, source=dependencies.DEFAULT_BUNDLE)
        services.update_semester_dates(actor=w.admin, semester_id=second, start_date="2027-01-12", end_date="2027-05-29",
                                       expected_version=Semester.objects.get(pk=second).version)
        section_1a = Section.objects.get(course__code="BSIT", year_level=1, section_letter="A").pk
        teaching.assign_subjects(actor=w.admin, instructor_account_id=w.instructor.pk,
                                 school_year_id=Semester.objects.get(pk=second).school_year_id, semester_id=second,
                                 section_id=section_1a, subjects=[{"subject_id": subjects["CC 103"].pk, "mis_code": "010026"}])
        fees.save_draft(actor=w.admin, semester_id=second, amount="1500.00", expected_draft_version=None)
        approve_fee(w, second)
        activate(w.admin, second, source=dependencies.DEFAULT_BUNDLE)
        blocked = self.phase("next-semester", data)
        self.assertFalse(SemesterParticipation.objects.filter(semester_id=second).exists())
        # MT-05: the new semester's class has its own code; the closed semester's classes keep their original codes.
        self.assertEqual(SubjectOffering.objects.get(semester_id=second, section_id=section_1a).mis_code, "010026")
        self.assertEqual(dict(SubjectOffering.objects.filter(semester_id=first).values_list("offering_id", "mis_code")),
                         first_codes)
        print(json.dumps({"database": settings.REGISTRATION_TEST_DATABASE, "admin": admin, "activation": activation, "students": students,
                          "instructor": reassign, "reassign": moved, "next_semester": blocked}, indent=1))


if __name__ == "__main__":
    failures = IsolatedMySQLRunner(interactive=False, verbosity=1).run_tests([
        "__main__.AcademicOnboardingLiveAcceptance",
    ])
    sys.exit(bool(failures))
