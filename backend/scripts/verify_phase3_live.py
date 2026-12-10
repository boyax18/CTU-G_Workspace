"""Exercise WF-06 Phase 3 (CL-03 to CL-08) through React, Django, and a disposable MySQL database.

The consolidated Phase 3 real-stack check, through the production React build with real sign-in, role contexts, CSRF
and POSTs. The Treasurer gives the Treasurer signing consent; a payment then signs the Organization Treasurer line
automatically. The Student gives the Student signing consent (their line is signed at once), requests clearance in one
action and previews the in-progress document. The Instructor approves one subject and rejects the other with remarks;
the Student requests it again; the Instructor approves it in a batch. After the departmental and advisory approvals,
the Department Chairperson's automatically created final request is approved in the browser, which clears the
clearance. The Student then views, downloads and prints the completed DEPARTMENTAL CLEARANCE (both copies, every
recorded signature). The School Admin monitors it read only. Ownership, authority and switch refusals are checked
against the live API, and every write is checked in the database. Finally (Phase 3 targeted remediation, 10 Dec 2026)
the Student's name and CTU-G ID, the course code, every signatory's name, the departmental appointments, the class
adviser and every signature are changed, and the Student downloads and prints the completed document again: the record,
the signature versions, the preview and print text, the download name and the PDF page images must be identical.

Synthetic accounts only (the Phase3World fixture of apps.clearance.test_phase3_clearance, with blue synthetic
signatures so their ink can be found in the PDF). The Student acts with the default canonical permissions only,
including the owner-approved Student binding of clearance.signatures.self.manage; no grant is injected. The script
refuses any database that is not the disposable test runner's, and the browser driver refuses a backend whose probe
does not match this run. Nothing here touches the owner's database, settings or credentials, and no feature is
activated outside this run.

Run from backend/:  python scripts/verify_phase3_live.py [evidence-directory]
"""

import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import zlib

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

from apps.academic.test_wf1101_periods import PASSWORD
from apps.clearance import student as own
from apps.academic.models import Course
from apps.access_control.models import AccountPermission
from apps.accounts.models import Account, UserProfile
from apps.clearance.models import (
    ClearanceDocumentSnapshot, ClearanceRequest, ClearanceRequirement, DepartmentalPosition as Position,
    RequirementAssignmentChange, RequirementKind as K, RequirementSignoff, SemesterClearance,
)
from apps.clearance.test_phase3_clearance import P3, Phase3World, STUDENT_PURPOSE, TREASURER_PURPOSE
from apps.clearance.test_phase3_remediation import change_adviser
from apps.finance.models import FeePayment, FeeReceipt
from apps.finance.test_cash_payments import TODAY_PATCHES, pay
from apps.finance.test_financial_operations import TODAY
from apps.signatures import png
from apps.signatures.models import Signature, SigningConsent
from config.test_runner import IsolatedMySQLRunner

RUN = secrets.token_hex(16)
REPO = Path(__file__).resolve().parents[2]
ENV_ALLOWLIST = {
    "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
    "PATHEXT", "COMSPEC", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "HOMEDRIVE",
    "HOMEPATH", "PLAYWRIGHT_EXECUTABLE_PATH", "CTUG_TEST_BROWSER_CHANNEL",
}
RECORDS = (SemesterClearance, ClearanceRequirement, ClearanceRequest, RequirementSignoff, SigningConsent, Signature,
           FeePayment, FeeReceipt)


def database_identity():
    name = settings.REGISTRATION_TEST_DATABASE
    if not re.fullmatch(r"test_ctug_registration_[0-9a-f]{16}", name):
        raise ImproperlyConfigured("The Phase 3 checkpoint requires the disposable test runner.")
    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE()")
        if cursor.fetchone()[0] != name:
            raise ImproperlyConfigured("The Phase 3 checkpoint refused an unexpected database.")
    return name


def probe(_request):
    return JsonResponse({"database": database_identity(), "run_id": RUN})


def counts():
    return {model.__name__: model.objects.count() for model in RECORDS}


def blue_png(width=300, height=100):
    """A synthetic signature: a thick blue stroke on a transparent background (validated like an upload)."""
    rows = bytearray()
    for y in range(height):
        rows.append(0)  # filter: none
        for x in range(width):
            on = 15 <= x <= width - 15 and abs(y - height // 2 - int(height / 5 * math.sin(x / 17))) <= 6
            rows += bytes((0, 40, 220, 255)) if on else bytes((255, 255, 255, 0))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b""))
    assert png.validate(data) == (width, height)
    return data


def add_blue_signature(account, width=300):
    data = blue_png(width)
    current = Signature.objects.filter(account=account, is_active=True).first()
    version = 1
    if current is not None:
        Signature.objects.filter(pk=current.pk).update(is_active=False, active_slot=None, deactivated_at=timezone.now())
        version = current.version + 1
    return Signature.objects.create(account=account, version=version, image=data, sha256=hashlib.sha256(data).hexdigest(),
                                    byte_size=len(data), width=width, height=100, source="drawn", is_active=True,
                                    active_slot=1)


urlpatterns = [path("__phase3__/probe/", probe), path("", include("config.urls"))]


@override_settings(**(P3 | {"ROOT_URLCONF": __name__, "CSRF_COOKIE_SECURE": False, "SESSION_COOKIE_SECURE": False}))
class Phase3LiveAcceptance(LiveServerTestCase):
    host = "127.0.0.1"

    def setUp(self):
        # The fixture's campus date (inside its first semester) for the server thread as well.
        for target in TODAY_PATCHES + ("apps.finance.corrections.campus_today",):
            today = patch(target, return_value=TODAY)
            today.start()
            self.addCleanup(today.stop)
        build = TemporaryDirectory(prefix="ctug-phase3-frontend-")
        self.addCleanup(build.cleanup)
        self.build_directory = build.name  # built once, served by each phase

    def browser(self, phase, context):
        # Login and write throttles are per run, never shared with a real environment (as in verify_mt03_v27_live):
        # each phase signs in once, and eleven sign-ins can fall within the 8-per-minute address budget.
        cache.clear()
        environment = {key: val for key, val in os.environ.items() if key.upper() in ENV_ALLOWLIST}
        environment.update(P3_LIVE_BACKEND=self.live_server_url, P3_LIVE_DATABASE=database_identity(),
                           P3_LIVE_RUN=RUN, P3_LIVE_MODE=phase, P3_LIVE_PASSWORD=PASSWORD,
                           P3_LIVE_FIXTURE=json.dumps(context), P3_LIVE_VITE_OUT=self.build_directory)
        if len(sys.argv) > 1:
            environment["P3_LIVE_EVIDENCE"] = str(Path(sys.argv[1]).resolve())
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node is required for the real browser checkpoint.")
        outcome = subprocess.run([node, "tests/browser/phase3-live.mjs"], cwd=REPO / "frontend", env=environment,
                                 capture_output=True, encoding="utf-8", errors="replace", timeout=900)
        lines = outcome.stdout.strip().splitlines()
        print("\n".join(line if len(line) < 1500 else line[:1500] + " ..." for line in lines), flush=True)
        self.assertEqual(outcome.returncode, 0, outcome.stderr[-6500:])
        return json.loads(lines[-1])

    def signoff(self, requirement):
        return RequirementSignoff.objects.filter(requirement=requirement, decision="Approved").order_by("-pk").first()

    def test_consent_automatic_signatures_requests_reviews_final_approval_document_and_monitoring(self):
        database_identity()
        cache.clear()
        p = Phase3World()
        f, w = p.f, p.w
        for account in (w.student, f.treasurer, w.instructor, w.instructor2, p.lab, p.chair):
            add_blue_signature(account)
        clearance = p.enroll(w.student)
        other = p.enroll(w.student2, section="1-B")

        def requirement(kind, subject=None):
            return ClearanceRequirement.objects.get(clearance=clearance, kind=kind,
                                                    **({"subject__code": subject} if subject else {}))
        self.assertEqual(requirement(K.STUDENT_SIGNATURE).status, "Pending")  # no consent yet: nothing is signed
        with p.scope(w.student, "Student"):
            document = own.document(actor=w.student, clearance_id=clearance.pk)
        context = {
            "student": w.student.school_id, "treasurer": f.treasurer.school_id, "instructor": w.instructor.school_id,
            "chair": p.chair.school_id, "admin": w.admin.school_id, "clearance": clearance.pk, "other": other.pk,
            "period": f.semester_id, "term": document["term"], "academic_year": document["academic_year"],
            "subjects": [row["code"] for row in document["subjects"]], "name": document["student"]["name"],
            "ctug_id": document["student"]["id_number"],
        }
        self.assertFalse(AccountPermission.objects.filter(account=w.student).exists())  # default permissions only
        self.assertEqual(context["subjects"], ["IT 101", "MATH 101"])

        # CL-04 Treasurer consent in the browser; a single valid full payment then signs the Treasurer line.
        self.browser("treasurer", context)
        treasurer_consent = SigningConsent.objects.get(account=f.treasurer, purpose=TREASURER_PURPOSE, active_slot=1)
        self.assertEqual(treasurer_consent.granted_role_id, w.roles["Treasurer"].pk)
        # The Treasurer also signs the receipt (FIN-03, separate from the clearance consent): the browser then loads
        # that private signature image through the real Transactions view.
        payment = pay(f, f.treasurer, p.obligation(w.student), "300.00", "OR-P3/0001", sign=True)
        line = self.signoff(requirement(K.TREASURER_FEE))
        self.assertIsNotNone(line, "the single full payment signs the Treasurer line")
        self.assertEqual((line.signer_id, line.method, line.purpose, line.consent_id),
                         (f.treasurer.pk, "automatic", TREASURER_PURPOSE, treasurer_consent.pk))
        self.assertEqual(line.evidence.get("rule"), "processing_treasurer")
        self.assertEqual(payment["receipt"]["receipt_number"], "OR-P3/0001")
        print("Database verified: Treasurer consent (Treasurer role); the single full payment signed the Organization "
              "Treasurer line automatically as its processing Treasurer, with the consent recorded.", flush=True)
        receipt = FeeReceipt.objects.get(receipt_number="OR-P3/0001")
        self.assertEqual(receipt.signature_id, Signature.objects.get(account=f.treasurer, is_active=True).pk)
        context["receipt"], context["receipt_bytes"] = receipt.pk, len(Signature.objects.get(pk=receipt.signature_id).image)
        self.browser("treasurer-receipt", context)

        # CL-04/05 Student consent (signs at once), Request clearance, in-progress preview, refusals.
        self.browser("student", context)
        student_consent = SigningConsent.objects.get(account=w.student, purpose=STUDENT_PURPOSE, active_slot=1)
        line = self.signoff(requirement(K.STUDENT_SIGNATURE))
        self.assertEqual((line.signer_id, line.method, line.consent_id), (w.student.pk, "automatic", student_consent.pk))
        requests = ClearanceRequest.objects.filter(clearance=clearance, current_slot=1, status="Pending")
        self.assertEqual(sorted(requests.values_list("requirement__kind", flat=True)),
                         sorted([K.SUBJECT_INSTRUCTOR, K.SUBJECT_INSTRUCTOR, K.COMPUTER_LAB, K.ORGANIZATION_ADVISER,
                                 K.CLASS_ADVISER]))
        self.assertTrue(all(r.origin == "student" and r.submitted_by_id == w.student.pk for r in requests))
        self.assertFalse(ClearanceRequest.objects.filter(clearance=other).exists())
        print("Database verified: Student consent signed the Student's line at once; one Request clearance submitted "
              "the five manual requirements (two subjects, Computer Lab, Organization Adviser, Class Adviser).", flush=True)

        # CL-06 Subject reviews: approve IT 101, reject MATH 101 with remarks (and a request assigned to someone else).
        context["lab_request"] = p.pending(clearance, K.COMPUTER_LAB).pk
        self.browser("instructor", context)
        it101, math101 = requirement(K.SUBJECT_INSTRUCTOR, "IT 101"), requirement(K.SUBJECT_INSTRUCTOR, "MATH 101")
        approved = self.signoff(it101)
        self.assertEqual((approved.signer_id, approved.method), (w.instructor.pk, "manual"))
        rejected = ClearanceRequest.objects.get(requirement=math101, status="Rejected")
        self.assertEqual((rejected.remarks, rejected.decided_by_id, rejected.current_slot),
                         ("Laboratory manual not returned.", w.instructor.pk, None))

        # CL-05 Request again, then CL-06 batch approval of the explicitly selected request.
        self.browser("student-again", context)
        again = ClearanceRequest.objects.get(requirement=math101, current_slot=1)
        self.assertEqual((again.attempt, again.status, again.origin), (2, "Pending", "student"))
        self.assertEqual(self.signoff(it101).pk, approved.pk, "an unrelated approval is preserved")
        self.browser("instructor-batch", context)
        self.assertEqual(self.signoff(math101).signer_id, w.instructor.pk)
        print("Database verified: IT 101 approved and MATH 101 rejected with remarks by the Instructor; the Student's "
              "second attempt was approved in a batch; the IT 101 approval was untouched.", flush=True)

        # Departmental and advisory approvals (service layer), then the automatic final request.
        for kind, account in ((K.COMPUTER_LAB, p.lab), (K.ORGANIZATION_ADVISER, p.lab), (K.CLASS_ADVISER, w.instructor2)):
            p.decide(account, "Instructor", p.pending(clearance, kind).pk)
        final = p.pending(clearance, K.DEPARTMENT_CHAIRPERSON)
        self.assertEqual((final.origin, final.submitted_by_id, final.signatory_id), ("automatic", None, p.chair.pk))
        context["final"] = final.pk

        # CL-07 Department Chairperson final approval in the browser: approval, Cleared and the document at once.
        self.browser("chair", context)
        clearance.refresh_from_db()
        final_line = self.signoff(requirement(K.DEPARTMENT_CHAIRPERSON))
        self.assertEqual((clearance.status, clearance.final_signoff_id, final_line.signer_id),
                         ("Cleared", final_line.pk, p.chair.pk))
        print("Database verified: the Department Chairperson's automatic final request was approved in the browser; "
              "the clearance is Cleared with that sign-off as its final approval.", flush=True)

        # CL-03 completed document (view, PDF, print) and CL-08 monitoring: reads only.
        before = counts()
        first = self.browser("student-document", context)
        self.browser("admin", context)
        with override_settings(WORKSPACE_CLEARANCE_STUDENT_ENABLED=False):
            cache.clear()
            self.browser("student-disabled", context)
        self.assertEqual(counts(), before, "viewing, downloading, printing and monitoring write nothing")
        print("Database verified: the Student's document view, PDF and print, the School Admin's monitoring and the "
              "switched-off checks changed no clearance, signature, consent or finance record.", flush=True)

        # Historical integrity: later changes never alter the completed document, its PDF or its print.
        snapshot = ClearanceDocumentSnapshot.objects.get(clearance=clearance)
        self.assertEqual((snapshot.source, snapshot.student_name, snapshot.ctug_id),
                         ("completion", context["name"], context["ctug_id"]))
        with p.scope(w.student, "Student"):
            recorded = own.document(actor=w.student, clearance_id=clearance.pk)
        self.assertEqual(first["rendered"]["record"], json.loads(json.dumps(recorded)))
        replacement = p.person("P3-LIVE-NEW", "Nadia", "Newcomer")
        UserProfile.objects.filter(account=w.student).update(first_name="Mariel", last_name="Reyes")
        Account.objects.filter(pk=w.student.pk).update(school_id="P3-LIVE-RENUMBERED")
        Course.objects.filter(code="BSIT").update(code="BSINFOTECH")
        UserProfile.objects.filter(account__in=[f.treasurer, w.instructor, w.instructor2, p.lab, p.chair]).update(
            first_name="Changed")
        p.assign(Position.COMPUTER_LAB, replacement)
        p.assign(Position.DEPARTMENT_CHAIRPERSON, replacement)
        change_adviser(p, "1-A", replacement)
        for account in (w.student, f.treasurer, w.instructor, w.instructor2, p.lab, p.chair):
            add_blue_signature(account, width=320)
        w.student.refresh_from_db()
        with p.scope(w.student, "Student"):
            self.assertEqual(own.document(actor=w.student, clearance_id=clearance.pk), recorded)
        self.assertFalse(RequirementAssignmentChange.objects.filter(requirement__clearance=clearance).exists())
        context.update(student_login="P3-LIVE-RENUMBERED", rendered=first["rendered"],
                       later=["Mariel", "MARIEL", "REYES", "P3-LIVE-RENUMBERED", "BSINFOTECH", "Changed", "Nadia"])
        before = counts()
        self.browser("student-document-history", context)
        self.assertEqual(counts(), before, "viewing, downloading and printing the historical document write nothing")
        print("Database verified: after the later changes the completed document record, its signature versions, its "
              "preview and print text, its download name and its PDF page images are unchanged; no transfer touched "
              "the completed clearance.", flush=True)


if __name__ == "__main__":
    failures = IsolatedMySQLRunner(interactive=False, verbosity=2).run_tests(["__main__.Phase3LiveAcceptance"])
    sys.exit(bool(failures))
