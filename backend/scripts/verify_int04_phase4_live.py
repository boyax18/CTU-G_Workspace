"""INT-04 ISSUE-05: connected Phase 4 reversal, document, and eligibility acceptance.

Run through .local/int04-handoff/runner.py script so Django and MySQL are disposable. The browser test uses real
React, Django, and MySQL, with independent Student, Treasurer, and Chairperson sessions. Synthetic accounts only.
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

from apps.academic import eligibility, onboarding
from apps.academic.models import ParticipationSubject, SchoolYear, Semester, SemesterParticipation
from apps.academic.test_student_onboarding import open_semester, regular_steps, submission
from apps.academic.test_wf1101_periods import PASSWORD
from apps.finance import access as finance_access
from apps.clearance.models import (
    ClearanceCompletion, ClearanceDocumentSnapshot, ClearanceReconciliation, ClearanceRequest, RequirementSignoff,
    SemesterClearance,
)
from apps.clearance import student as own_clearance
from apps.clearance.test_int02_reconciliation import approve_all, consented
from apps.clearance.test_phase3_clearance import (
    CORRECTIONS, P3, STUDENT_PURPOSE, TREASURER_PURPOSE, Phase3World,
)
from apps.finance.models import FeeObligation, FeePayment, FeePaymentReversal, FeeReceipt
from apps.finance.test_cash_payments import TODAY_PATCHES
from apps.finance.test_financial_operations import TODAY
from apps.finance.test_expenses import provision_codes
from apps.finance.test_reports import REPORTS, provision_reports
from apps.signatures import png
from apps.signatures.models import Signature
from config.test_runner import IsolatedMySQLRunner

RUN = secrets.token_hex(16)
REPO = Path(__file__).resolve().parents[2]
ENV_ALLOWLIST = {
    "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
    "PATHEXT", "COMSPEC", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "HOMEDRIVE",
    "HOMEPATH", "PLAYWRIGHT_EXECUTABLE_PATH", "CTUG_TEST_BROWSER_CHANNEL",
}
SETTINGS = P3 | CORRECTIONS | REPORTS | {"WORKSPACE_FINANCE_STUDENT_FEES_ENABLED": True}


def database_identity():
    name = settings.REGISTRATION_TEST_DATABASE
    if not re.fullmatch(r"test_ctug_registration_[0-9a-f]{16}", name):
        raise ImproperlyConfigured("INT-04 requires the isolated disposable MySQL test runner.")
    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE()")
        if cursor.fetchone()[0] != name:
            raise ImproperlyConfigured("INT-04 refused an unexpected database.")
    return name


def probe(_request):
    return JsonResponse({"database": database_identity(), "run_id": RUN})


urlpatterns = [path("__int04_phase4__/probe/", probe), path("", include("config.urls"))]


def blue_png(width=300, height=100):
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            on = 15 <= x <= width - 15 and abs(y - height // 2 - int(height / 5 * math.sin(x / 17))) <= 6
            rows += bytes((0, 40, 220, 255)) if on else bytes((255, 255, 255, 0))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b""))
    assert png.validate(data) == (width, height)
    return data


def add_blue_signature(account):
    data = blue_png()
    current = Signature.objects.filter(account=account, is_active=True).first()
    version = 1
    if current is not None:
        Signature.objects.filter(pk=current.pk).update(is_active=False, active_slot=None, deactivated_at=timezone.now())
        version = current.version + 1
    return Signature.objects.create(account=account, version=version, image=data,
                                    sha256=hashlib.sha256(data).hexdigest(), byte_size=len(data), width=300, height=100,
                                    source="drawn", is_active=True, active_slot=1)


def record_rows(model, **filters):
    return list(model.objects.filter(**filters).order_by("pk").values())


@override_settings(**(SETTINGS | {"ROOT_URLCONF": __name__, "CSRF_COOKIE_SECURE": False,
                                  "SESSION_COOKIE_SECURE": False}))
class Int04Phase4LiveAcceptance(LiveServerTestCase):
    host = "127.0.0.1"

    def setUp(self):
        for target in TODAY_PATCHES + ("apps.finance.corrections.campus_today",):
            today = patch(target, return_value=TODAY)
            today.start()
            self.addCleanup(today.stop)
        build = TemporaryDirectory(prefix="ctug-int04-frontend-")
        self.addCleanup(build.cleanup)
        self.build_directory = build.name

    def browser(self, context, mode):
        environment = {key: val for key, val in os.environ.items() if key.upper() in ENV_ALLOWLIST}
        environment.update(INT04_LIVE_BACKEND=self.live_server_url, INT04_LIVE_DATABASE=database_identity(),
                           INT04_LIVE_RUN=RUN, INT04_LIVE_MODE=mode, INT04_LIVE_PASSWORD=PASSWORD,
                           INT04_LIVE_FIXTURE=json.dumps(context), INT04_LIVE_VITE_OUT=self.build_directory)
        if len(sys.argv) > 1:
            environment["INT04_LIVE_EVIDENCE"] = str(Path(sys.argv[1]).resolve())
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node is required for the real-stack browser scenario.")
        outcome = subprocess.run([node, "tests/browser/phase4-live.mjs"], cwd=REPO / "frontend", env=environment,
                                 capture_output=True, encoding="utf-8", errors="replace", timeout=1200)
        print(outcome.stdout.strip(), flush=True)
        self.assertEqual(outcome.returncode, 0, outcome.stderr[-9000:])
        return json.loads(outcome.stdout.strip().splitlines()[-1])

    def test_connected_cross_session_reversal_and_recovery(self):
        database_identity()
        cache.clear()
        p = Phase3World()
        f, w = p.f, p.w
        clearance = p.enroll(w.student)
        provision_codes(f, (finance_access.SELF_PAYMENTS_CODE, finance_access.SELF_RECEIPTS_CODE))
        provision_reports(f)
        for account in (w.student, f.treasurer, w.instructor, w.instructor2, p.lab, p.chair):
            add_blue_signature(account)
        consented(p, w.student, STUDENT_PURPOSE, "Student")
        consented(p, f.treasurer, TREASURER_PURPOSE, "Treasurer")

        context = {
            "student": w.student.school_id, "treasurer": f.treasurer.school_id, "chair": p.chair.school_id,
            "period": f.semester_id, "school_year": SchoolYear.objects.get(semesters__pk=f.semester_id).pk,
            "clearance": clearance.pk, "receipt_number": "INT04-OR-0001",
        }
        # The real Treasurer browser records the payment. The other approvals are then prepared with the same
        # authorized services used by Phase 3; this allows a finalized next-semester enrollment to predate reversal.
        payment_browser = self.browser(context, "payment")
        payment = FeePayment.objects.get(obligation__student=w.student, receipt__receipt_number="INT04-OR-0001")
        self.assertEqual(str(payment.amount), "300.00")
        p.request(w.student, clearance)
        approve_all(p, clearance)

        with f.admin_scope():
            second = open_semester(w, f.cat, 2026, 2, fee="300.00")["semester_id"]
        with p.scope(w.student, "Student"):
            regular_steps(w.student, f.cat)
            finalized = onboarding.finalize(actor=w.student, **submission(w.student))
        self.assertEqual(finalized["outcome"], "completed")
        later = SemesterParticipation.objects.get(student=w.student, semester_id=second)
        later_rows = {
            "participation": record_rows(SemesterParticipation, pk=later.pk),
            "subjects": record_rows(ParticipationSubject, participation=later),
            "obligation": record_rows(FeeObligation, participation=later),
            "clearance": record_rows(SemesterClearance, participation=later),
        }
        self.assertEqual(eligibility.evaluate(w.student, Semester.objects.get(pk=second))["status"], "eligible")

        clearance.refresh_from_db()
        receipt = FeeReceipt.objects.get(payment=payment)
        completion = ClearanceCompletion.objects.get(clearance=clearance, sequence=1)
        original_payment = record_rows(FeePayment, pk=payment.pk)
        original_receipt = record_rows(FeeReceipt, pk=receipt.pk)
        original_signoffs = record_rows(RequirementSignoff, requirement__clearance=clearance)
        original_snapshots = record_rows(ClearanceDocumentSnapshot, clearance=clearance)
        original_request_ids = set(ClearanceRequest.objects.filter(clearance=clearance).values_list("pk", flat=True))
        first_final = clearance.final_signoff_id
        with p.scope(w.student, "Student"):
            first_document = own_clearance.document(actor=w.student, clearance_id=clearance.pk)
        self.assertEqual((clearance.status, completion.valid_slot, completion.sequence), ("Cleared", 1, 1))
        self.assertEqual((str(payment.amount), payment.receipt.receipt_number), ("300.00", "INT04-OR-0001"))
        self.assertEqual((receipt.content["status"], receipt.content["receipt_number"]), ("Paid", "INT04-OR-0001"))
        self.assertIsNotNone(receipt.signature_id, "original receipt signature evidence is preserved")

        reversal_browser = self.browser(context, "reversal")

        clearance.refresh_from_db()
        reversal = FeePaymentReversal.objects.get(payment=payment)
        self.assertEqual((reversal.amount, reversal.reversed_by_id, reversal.acting_role_id),
                         (payment.amount, f.treasurer.pk, w.roles["Treasurer"].pk))
        clearance.refresh_from_db()
        completion.refresh_from_db()
        self.assertEqual((clearance.status, clearance.cleared_at, completion.valid_slot),
                         ("Uncleared", None, None))
        self.assertIsNotNone(completion.invalidated_at)
        self.assertEqual(record_rows(FeePayment, pk=payment.pk), original_payment)
        self.assertEqual(record_rows(FeeReceipt, pk=receipt.pk), original_receipt)
        self.assertEqual(record_rows(ClearanceDocumentSnapshot, clearance=clearance), original_snapshots)
        with p.scope(w.student, "Student"):
            historical_document = own_clearance.document(actor=w.student, clearance_id=clearance.pk, completion=1)
        for field in ("student", "subjects", "left", "right"):
            self.assertEqual(historical_document[field], first_document[field], f"historical clearance {field} is preserved")
        self.assertEqual((historical_document["downloadable"], historical_document["validity"]["valid"]),
                         (False, False))
        remaining_signoffs = {row["signoff_id"]: row for row in
                              record_rows(RequirementSignoff, requirement__clearance=clearance)}
        self.assertEqual(set(remaining_signoffs), {row["signoff_id"] for row in original_signoffs})
        self.assertTrue(original_request_ids.issubset(set(ClearanceRequest.objects.filter(clearance=clearance)
                                                          .values_list("pk", flat=True))))
        self.assertEqual(ClearanceReconciliation.objects.filter(clearance=clearance).count(), 1)
        self.assertEqual(eligibility.evaluate(w.student, Semester.objects.get(pk=second))["basis"],
                         "previous_correction_required")
        self.assertEqual({
            "participation": record_rows(SemesterParticipation, pk=later.pk),
            "subjects": record_rows(ParticipationSubject, participation=later),
            "obligation": record_rows(FeeObligation, participation=later),
            "clearance": record_rows(SemesterClearance, participation=later),
        }, later_rows)
        print("Database verified: browser Treasurer reversal preserved the original payment, receipt, academic signoffs, "
              "completion snapshot, and finalized subsequent enrollment; next-semester eligibility requires correction.",
              flush=True)

        recovery_browser = self.browser(context, "recovery")
        latest_payment = FeePayment.objects.get(obligation__student=w.student, receipt__receipt_number="INT04-OR-0002")
        self.assertEqual((latest_payment.amount, latest_payment.corrects_id, latest_payment.receipt.signature_id is not None),
                         (payment.amount, reversal.pk, True))
        clearance.refresh_from_db()
        treasurer_line = clearance.requirements.get(kind="treasurer_fee")
        self.assertEqual((treasurer_line.status, treasurer_line.signatory_id), ("Signed", f.treasurer.pk))
        treasurer_signoff = RequirementSignoff.objects.get(requirement=treasurer_line, current_slot=1, decision="Approved")
        treasurer_consent = f.treasurer.signing_consents.get(purpose=TREASURER_PURPOSE, active_slot=1)
        self.assertEqual((treasurer_signoff.signer_id, treasurer_signoff.method, treasurer_signoff.purpose,
                          treasurer_signoff.consent_id, treasurer_signoff.evidence.get("rule")),
                         (f.treasurer.pk, "automatic", TREASURER_PURPOSE, treasurer_consent.pk, "processing_treasurer"))
        self.assertEqual(clearance.requirements.get(kind="department_chairperson").status, "Signed")
        clearance.refresh_from_db()
        completions = list(ClearanceCompletion.objects.filter(clearance=clearance).order_by("sequence"))
        self.assertEqual([(row.sequence, row.valid_slot is not None) for row in completions], [(1, False), (2, True)])
        self.assertEqual(clearance.status, "Cleared")
        self.assertNotEqual(completions[1].final_signoff_id, first_final)
        self.assertEqual(completions[1].final_signoff.signer_id, p.chair.pk)
        restored = eligibility.evaluate(w.student, Semester.objects.get(pk=second))
        self.assertEqual((restored["status"], restored["basis"]), ("eligible", "previous_cleared"))
        self.assertEqual({
            "participation": record_rows(SemesterParticipation, pk=later.pk),
            "subjects": record_rows(ParticipationSubject, participation=later),
            "obligation": record_rows(FeeObligation, participation=later),
            "clearance": record_rows(SemesterClearance, participation=later),
        }, later_rows)
        self.assertEqual(record_rows(ClearanceDocumentSnapshot, clearance=clearance), original_snapshots)
        historical = ClearanceCompletion.objects.get(clearance=clearance, sequence=1)
        self.assertEqual((historical.valid_slot, historical.invalidated_at is not None), (None, True))
        self.assertEqual(receipt.content["receipt_number"], "INT04-OR-0001")

        print("ISSUE-05 browser evidence: " + json.dumps(
            {"payment": payment_browser, "reversal": reversal_browser, "recovery": recovery_browser}, sort_keys=True), flush=True)
        print("Database verified: corrected payment named the reversal; Treasurer auto-signing and new Chairperson approval "
              "restored completion sequence 2 and next-semester eligibility without changing the later enrollment.", flush=True)

if __name__ == "__main__":
    failures = IsolatedMySQLRunner(interactive=False, verbosity=2).run_tests(
        ["__main__.Int04Phase4LiveAcceptance"])
    sys.exit(bool(failures))
