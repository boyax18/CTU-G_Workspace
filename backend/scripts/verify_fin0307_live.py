"""Exercise WF-07 FIN-03 to FIN-07 through React, Django, and a disposable MySQL database.

The consolidated Phase 2 real-stack check. A Treasurer records a cash payment, reverses it and records the corrected
payment; records, reverses and corrects an expense; and records other revenue, all through the production React build.
The SSG Advisor then reads the redacted summaries and the Student their own fee and receipts. Synthetic accounts only
(the FinanceWorld fixture with the FIN-07 codes of apps.finance.test_student_fees). The script refuses any database that
is not the disposable test runner's, and the browser driver refuses a backend whose probe does not match this run.
Nothing here touches the owner's database, settings or credentials, and no feature is activated outside this run.

Run from backend/:  python scripts/verify_fin0307_live.py [screenshot-directory]
"""

from collections import Counter
import json
import os
from decimal import Decimal
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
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

from apps.academic.test_wf1101_periods import PASSWORD
from apps.finance.models import (
    FeeObligation, FeePayment, FeePaymentReversal, FeeReceipt, FinanceAuditLog, FinanceExpense, FinanceExpenseReversal,
    FinanceRevenue, FinanceRevenueReversal,
)
from apps.finance.payments import digest
from apps.finance.test_cash_payments import pay
from apps.finance.test_corrections import PATCHES
from apps.finance.test_financial_operations import TODAY
from apps.finance.test_student_fees import STUDENT_FEES, student_fees_world
from config.test_runner import IsolatedMySQLRunner

RUN = secrets.token_hex(16)
REPO = Path(__file__).resolve().parents[2]
ENV_ALLOWLIST = {
    "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
    "PATHEXT", "COMSPEC", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "HOMEDRIVE",
    "HOMEPATH", "PLAYWRIGHT_EXECUTABLE_PATH", "CTUG_TEST_BROWSER_CHANNEL",
}
LEDGER_MODELS = (FeePayment, FeePaymentReversal, FeeReceipt, FinanceExpense, FinanceExpenseReversal, FinanceRevenue,
                 FinanceRevenueReversal, FinanceAuditLog)


def database_identity():
    name = settings.REGISTRATION_TEST_DATABASE
    if not re.fullmatch(r"test_ctug_registration_[0-9a-f]{16}", name):
        raise ImproperlyConfigured("The FIN-03 to FIN-07 checkpoint requires the disposable test runner.")
    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE()")
        if cursor.fetchone()[0] != name:
            raise ImproperlyConfigured("The FIN-03 to FIN-07 checkpoint refused an unexpected database.")
    return name


def probe(_request):
    return JsonResponse({"database": database_identity(), "run_id": RUN})


def counts():
    return {model.__name__: model.objects.count() for model in LEDGER_MODELS}


def receipts():
    """Every stored receipt as issued: number, snapshot, digests (FIN-06 historical evidence)."""
    return list(FeeReceipt.objects.order_by("pk").values_list("pk", "payment_id", "receipt_number", "content", "content_sha256",
                                                               "signature_sha256", "issued_at"))


urlpatterns = [path("__fin0307__/probe/", probe), path("", include("config.urls"))]


@override_settings(**(STUDENT_FEES | {"ROOT_URLCONF": __name__, "CSRF_COOKIE_SECURE": False,
                                      "SESSION_COOKIE_SECURE": False}))
class Fin0307LiveAcceptance(LiveServerTestCase):
    host = "127.0.0.1"

    def setUp(self):
        # The fixture's campus date (1 September 2026, inside its first semester) for the server thread as well.
        for target in PATCHES:
            today = patch(target, return_value=TODAY)
            today.start()
            self.addCleanup(today.stop)
        build = TemporaryDirectory(prefix="ctug-fin0307-frontend-")
        self.addCleanup(build.cleanup)
        self.build_directory = build.name  # built once, served by each phase

    def browser(self, phase, context):
        environment = {key: val for key, val in os.environ.items() if key.upper() in ENV_ALLOWLIST}
        environment.update(FIN_LIVE_BACKEND=self.live_server_url, FIN_LIVE_DATABASE=database_identity(),
                           FIN_LIVE_RUN=RUN, FIN_LIVE_MODE=phase, FIN_LIVE_PASSWORD=PASSWORD,
                           FIN_LIVE_FIXTURE=json.dumps(context), FIN_LIVE_VITE_OUT=self.build_directory)
        if len(sys.argv) > 1:
            environment["FIN_LIVE_EVIDENCE"] = str(Path(sys.argv[1]).resolve())
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node is required for the real browser checkpoint.")
        outcome = subprocess.run([node, "tests/browser/fin0307-live.mjs"], cwd=REPO / "frontend", env=environment,
                                 capture_output=True, encoding="utf-8", errors="replace", timeout=900)
        print(outcome.stdout.strip(), flush=True)
        self.assertEqual(outcome.returncode, 0, outcome.stderr[-6500:])

    def test_treasurer_corrections_advisor_summaries_and_student_record(self):
        database_identity()
        cache.clear()
        f = student_fees_world()
        w = f.w
        own = f.finish(w.student)
        other = f.finish(w.student2, section="1-B")
        context = {"treasurer": f.treasurer.school_id, "advisor": f.advisor.school_id, "student": w.student.school_id,
                   "period": f.semester_id}

        self.browser("treasurer", context)
        own.refresh_from_db()
        self.assertEqual((own.amount, own.paid_amount), (Decimal("300.00"), Decimal("200.00")))
        original, replacement = FeePayment.objects.filter(obligation=own).order_by("sequence")
        reversal = FeePaymentReversal.objects.get()
        self.assertEqual((original.amount, original.receipt.receipt_number), (Decimal("300.00"), "OR-LIVE/0001"))
        self.assertEqual((reversal.payment_id, reversal.reversed_by_id, reversal.acting_role_id, reversal.reason),
                         (original.pk, f.treasurer.pk, w.roles["Treasurer"].pk, "Amount entered incorrectly"))
        self.assertEqual((reversal.amount, reversal.paid_before, reversal.paid_after),
                         (Decimal("300.00"), Decimal("300.00"), Decimal("0.00")))
        self.assertEqual((replacement.amount, replacement.corrects_id, replacement.receipt.receipt_number),
                         (Decimal("200.00"), reversal.pk, "OR-LIVE/0002"))
        self.assertEqual(original.receipt.content["status"], "Paid")  # the issued snapshot is never rewritten
        # FIN-06 historical evidence: the reversed payment's receipt keeps its typed number, amount and verified digest,
        # and the reversal, previews, PDFs and prints issued no further receipt.
        self.assertEqual(FeeReceipt.objects.filter(payment__obligation=own).count(), 2)
        for receipt, number, amount in ((original.receipt, "OR-LIVE/0001", "300.00"), (replacement.receipt, "OR-LIVE/0002", "200.00")):
            self.assertEqual((receipt.receipt_number, receipt.content["receipt_number"], receipt.content["amount"]),
                             (number, number, amount))
            self.assertEqual(digest(receipt.content), receipt.content_sha256)
        first, corrected = FinanceExpense.objects.order_by("pk")
        expense_reversal = FinanceExpenseReversal.objects.get()
        self.assertEqual((first.amount, expense_reversal.expense_id, corrected.amount, corrected.corrects_id),
                         (Decimal("500.00"), first.pk, Decimal("450.00"), expense_reversal.pk))
        revenue = FinanceRevenue.objects.get()
        self.assertEqual((revenue.amount, revenue.source), (Decimal("1000.00"), "Alumni association"))
        self.assertFalse(FinanceRevenueReversal.objects.exists())
        phase2 = ("finance.payment.record", "finance.payment.reverse", "finance.expense.record",
                  "finance.expense.reverse", "finance.revenue.record", "finance.revenue.reverse")
        audit = Counter(FinanceAuditLog.objects.filter(action__in=phase2).values_list("action", flat=True))
        self.assertEqual(audit, Counter({"finance.payment.record": 2, "finance.payment.reverse": 1,
                                         "finance.expense.record": 2, "finance.expense.reverse": 1,
                                         "finance.revenue.record": 1}))  # one audit row per write, none missing
        print("Database verified: payment 300.00 reversed by FIN-T1 and corrected by 200.00 (paid 200.00 of 300.00); "
              "expense 500.00 reversed and corrected by 450.00; revenue 1,000.00; originals and receipts kept.", flush=True)

        # Another student's receipt, for the ownership check (recorded outside the browser, synthetic).
        foreign = pay(f, f.treasurer2, other, "100.00", "OR-LIVE/0003")
        context["foreign_receipt"] = foreign["receipt"]["receipt_id"]
        context["payment"] = replacement.pk  # a valid payment, for the refused write attempts
        before, issued = counts(), receipts()
        self.browser("advisor", context)
        self.browser("student", context)
        with override_settings(WORKSPACE_FINANCE_STUDENT_FEES_ENABLED=False):
            cache.clear()
            self.browser("student-disabled", context)
        self.assertEqual(counts(), before, "the Advisor and Student phases write nothing")
        self.assertEqual(receipts(), issued, "viewing, downloading and printing receipts change no stored receipt")
        print("Database verified: the SSG Advisor and Student phases changed no finance record; every stored receipt "
              "(number, snapshot, digests) is unchanged after the Student's reversed and valid receipt previews, PDFs "
              "and prints.", flush=True)


if __name__ == "__main__":
    failures = IsolatedMySQLRunner(interactive=False, verbosity=2).run_tests(["__main__.Fin0307LiveAcceptance"])
    sys.exit(bool(failures))
