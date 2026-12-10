"""Exercise WF-07 FIN-01 and FIN-02 through React, Django, and a disposable MySQL database.

Synthetic accounts only (the FinanceWorld fixture of apps.finance.test_financial_operations). The script refuses
any database that is not the disposable test runner's, and the browser driver refuses a backend whose probe does
not match this run. Nothing here touches the owner's database, settings or credentials.

Run from backend/:  python scripts/verify_fin0102_live.py [screenshot-directory]
"""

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

from apps.academic.test_wf1101_periods import PASSWORD, close
from apps.access_control.models import AccountPermission
from apps.accounts.models import UserProfile
from apps.finance import access
from apps.finance.models import CollectionSetting, FeeObligation, FinanceAuditLog
from apps.finance.test_financial_operations import FIN, FinanceWorld, period_snapshot, settle_for_test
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
        raise ImproperlyConfigured("The FIN-01/02 checkpoint requires the disposable test runner.")
    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE()")
        if cursor.fetchone()[0] != name:
            raise ImproperlyConfigured("The FIN-01/02 checkpoint refused an unexpected database.")
    return name


def probe(_request):
    return JsonResponse({"database": database_identity(), "run_id": RUN})


urlpatterns = [path("__fin0102__/probe/", probe), path("", include("config.urls"))]


@override_settings(**(FIN | {"ROOT_URLCONF": __name__, "CSRF_COOKIE_SECURE": False, "SESSION_COOKIE_SECURE": False}))
class Fin0102LiveAcceptance(LiveServerTestCase):
    host = "127.0.0.1"

    def browser(self, phase, context):
        environment = {key: val for key, val in os.environ.items() if key.upper() in ENV_ALLOWLIST}
        environment.update(FIN_LIVE_BACKEND=self.live_server_url, FIN_LIVE_DATABASE=database_identity(),
                           FIN_LIVE_RUN=RUN, FIN_LIVE_MODE=phase, FIN_LIVE_PASSWORD=PASSWORD,
                           FIN_LIVE_FIXTURE=json.dumps(context))
        if len(sys.argv) > 1:
            environment["FIN_LIVE_EVIDENCE"] = str(Path(sys.argv[1]).resolve())
        node = shutil.which("node")
        self.assertIsNotNone(node, "Node is required for the real browser checkpoint.")
        with TemporaryDirectory(prefix="ctug-fin0102-frontend-") as build_directory:
            environment["FIN_LIVE_VITE_OUT"] = build_directory
            outcome = subprocess.run([node, "tests/browser/fin0102-live.mjs"], cwd=REPO / "frontend", env=environment,
                                     capture_output=True, encoding="utf-8", errors="replace", timeout=600)
        print(outcome.stdout.strip(), flush=True)
        self.assertEqual(outcome.returncode, 0, outcome.stderr[-6500:])

    def test_treasurer_advisor_admin_and_period_states(self):
        database_identity()
        cache.clear()
        f = FinanceWorld()
        w = f.w
        UserProfile.objects.update_or_create(account=w.admin, defaults={"first_name": "Synthetic", "last_name": "Administrator"})
        first, second = f.finish(w.student), f.finish(w.student2, section="1-B")
        settle_for_test(second, "500.00")  # TEST ONLY projection state (no payment, receipt or transaction)
        context = {"treasurer": f.treasurer.school_id, "treasurer2": f.treasurer2.school_id, "advisor": f.advisor.school_id,
                   "admin": w.admin.school_id, "period": f.semester_id, "partial": w.student2.school_id,
                   "unpaid": w.student.school_id, "obligation": first.pk}
        before = period_snapshot(f.semester_id)

        with override_settings(WORKSPACE_FINANCIAL_OVERVIEW_ENABLED=False, WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED=False):
            self.browser("disabled", context)
        self.assertFalse(CollectionSetting.objects.exists())
        cache.clear()

        self.browser("active", context)
        setting = CollectionSetting.objects.get()
        self.assertEqual((setting.semester_id, str(setting.collection_start_date), setting.version, setting.updated_by_id),
                         (f.semester_id, "2026-08-03", 1, f.treasurer.pk))
        self.assertEqual(setting.updated_role_id, w.roles["Treasurer"].pk)
        self.assertEqual(FinanceAuditLog.objects.filter(entity_type="collection_setting").count(), 1)
        self.assertEqual(period_snapshot(f.semester_id), before)  # dates, fee schedule, revisions, obligations

        deny = AccountPermission.objects.create(account=f.treasurer, permission=f.perms[access.READ_CODE], effect="Deny")
        cache.clear()
        self.browser("deny", context)
        deny.delete()

        f.close()
        cache.clear()
        self.browser("closed", context)
        with f.admin_scope():  # already Closed above: archive only
            close(w.admin, f.semester_id, archive=True)
        cache.clear()
        self.browser("archived", context)
        self.assertEqual(CollectionSetting.objects.get().version, 1)
        self.assertEqual(list(FeeObligation.objects.values().order_by("pk")), before[3])
        print("Database verified: 1 audited collection setting by FIN-T1; semester dates, fee and obligations unchanged.",
              flush=True)


if __name__ == "__main__":
    failures = IsolatedMySQLRunner(interactive=False, verbosity=2).run_tests(["__main__.Fin0102LiveAcceptance"])
    sys.exit(bool(failures))
