"""WF-07 FIN-08 financial reports on disposable MySQL.

Synthetic accounts only (the FinanceWorld fixture), with the REAL canonical v2.7 definitions and default bindings of the
reused report codes added under a synthetic ``reports`` service (no catalogue change).

Ledger used by every test (fee ₱300.00 per student):

* payments: Maria ₱300.00 (OR-R1); Juan ₱100.00 (OR-R2), reversed, then corrected ₱100.00 (OR-R3); Liza unpaid;
* expenses: ₱500.00 supplies (30 Aug), reversed and corrected by ₱450.00 supplies (31 Aug); ₱45.25 transportation
  (31 Aug);
* other revenue: ₱1,000.00 (29 Aug); ₱200.00 (30 Aug), reversed.

Run: python manage.py test apps.finance.test_reports --settings=config.test_settings --noinput
"""

import json
import os
import uuid
from contextlib import ExitStack
from unittest.mock import patch

from django.core.cache import cache
from django.test import Client, TestCase, override_settings

from apps.academic.lifecycle import CAMPUS_TZ
from apps.academic.test_wf1101_http import post
from apps.academic.models import Course
from apps.access_control import activation_readiness
from apps.access_control.catalogue.canonical import canonical_configuration
from apps.access_control.models import AccountPermission, Permission, RolePermission, Service
from apps.clearance.test_departmental_appointments import client_for

from . import access, corrections, ledger, reports
from .access import FinanceDenied, FinanceInvalid, FinanceNotFound, FinanceUnavailable
from .models import FeeObligation, FeePayment
from .test_cash_payments import pay
from .test_corrections import CORRECTIONS, PATCHES, REASON, correct, corrections_world, reverse
from .test_financial_operations import ROOT, TODAY

REPORTS = CORRECTIONS | {"WORKSPACE_FINANCE_REPORTS_ENABLED": True}
REPORT_CODES = {access.REPORT_GENERATE_CODE: {"Treasurer"}, access.REPORT_MONITOR_CODE: {"SSG Advisor"}}
EXPENSE_REASON = "Wrong amount on the supplier invoice"
REVENUE_REASON = "Pledge not received"


def provision_reports(f):
    """The reports service and the real canonical definitions and default bindings of the two report codes."""
    f.reports_service = Service.objects.create(service_code="reports", service_name="Financial Reports")
    canonical = canonical_configuration()
    for code, expected in REPORT_CODES.items():
        definition = next(p for p in canonical["permissions"] if p["permission_code"] == code)
        bound = {b["role_name"] for b in canonical["role_permissions"] if b["permission_code"] == code}
        assert bound == expected, (code, bound)
        perm = Permission.objects.create(service=f.reports_service, **{
            key: definition[key] for key in ("permission_code", "permission_name", "module_name", "action_name",
                                             "description")})
        for role_name in sorted(bound):
            RolePermission.objects.create(role=f.w.roles[role_name], permission=perm)
        f.perms[code] = perm
    return f


def build_ledger(f):
    with ExitStack() as stack:
        for target in PATCHES:
            stack.enter_context(patch(target, return_value=TODAY))
        f.maria, f.juan, f.liza = f.enroll_all()
        pay(f, f.treasurer, f.maria, "300.00", "OR-R1")
        first = pay(f, f.treasurer, f.juan, "100.00", "OR-R2")
        reversal = reverse(f, f.treasurer2, first["payment"]["payment_id"])["payment"]["reversal"]
        correct(f, f.treasurer2, f.juan, "100.00", "OR-R3", reversal["reversal_id"])

        def record_expense(**values):
            with f.scope(f.treasurer):
                return ledger.record_expense(actor=f.treasurer, semester_id=f.semester_id,
                                             idempotency_key=str(uuid.uuid4()), **values)["entry"]

        def record_revenue(**values):
            with f.scope(f.treasurer):
                return ledger.record_revenue(actor=f.treasurer, semester_id=f.semester_id,
                                             idempotency_key=str(uuid.uuid4()), **values)["entry"]

        def reverse_entry(kind, entry, reason):
            with f.scope(f.treasurer):
                return corrections.reverse_entry(kind, actor=f.treasurer, entry_id=entry["entry_id"], reason=reason,
                                                 idempotency_key=str(uuid.uuid4()))["entry"]

        wrong = record_expense(category="supplies", description="Bond paper", amount="500.00", expense_date="2026-08-30")
        reversed_expense = reverse_entry(ledger.EXPENSE, wrong, EXPENSE_REASON)
        record_expense(category="supplies", description="Bond paper (corrected)", amount="450.00",
                       expense_date="2026-08-31", corrects_reversal_id=reversed_expense["validity"]["reversal"]["reversal_id"])
        record_expense(category="transportation", description="Jeepney fare", amount="45.25", expense_date="2026-08-31")
        record_revenue(source="Donation", description="Alumni donation", amount="1000.00", revenue_date="2026-08-29")
        pledge = record_revenue(source="Pledge", description="Sponsor pledge", amount="200.00", revenue_date="2026-08-30")
        reverse_entry(ledger.REVENUE, pledge, REVENUE_REASON)
    return f


def reports_world():
    return build_ledger(provision_reports(corrections_world()))


@override_settings(**REPORTS)
class ReportsTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = reports_world()

    def setUp(self):
        cache.clear()

    def report(self, report_type, account=None, role="Treasurer", **filters):
        account = account or self.f.treasurer
        filters.setdefault("semester_id", str(self.f.semester_id))
        with self.f.scope(account, role):
            return reports.generate(actor=account, report_type=report_type, **filters)

    def advisor(self, report_type, **filters):
        return self.report(report_type, self.f.advisor, "SSG Advisor", **filters)


class CalculationTests(ReportsTestCase):
    def test_summary_nets_reversals_once_and_reports_net_cash_inflow(self):
        summary = self.report("summary")
        activity = summary["activity"]
        self.assertEqual(activity["collections"], {"gross": "500.00", "gross_count": 3, "reversed": "100.00",
                                                   "reversed_count": 1, "net": "400.00", "net_count": 2})
        self.assertEqual(activity["other_revenue"], {"gross": "1200.00", "gross_count": 2, "reversed": "200.00",
                                                     "reversed_count": 1, "net": "1000.00", "net_count": 1})
        self.assertEqual(activity["expenses"], {"gross": "995.25", "gross_count": 3, "reversed": "500.00",
                                                "reversed_count": 1, "net": "495.25", "net_count": 2})
        self.assertEqual(activity["net_cash_inflow"], {"amount": "904.75",
                                                       "basis": "collections_plus_revenue_minus_expenses",
                                                       "excludes": ["opening_balance"], "is_cash_on_hand": False})
        # Reversal events are information only: listed by their own date, never subtracted a second time.
        self.assertEqual(activity["reversal_events"], {"payments": {"amount": "100.00", "count": 1},
                                                       "other_revenue": {"amount": "200.00", "count": 1},
                                                       "expenses": {"amount": "500.00", "count": 1}})
        position = summary["position"]
        self.assertEqual({k: position[k] for k in ("total_obligations", "collected", "outstanding", "paid_count",
                                                   "partial_count", "unpaid_count", "missing_obligation_count")},
                         {"total_obligations": "900.00", "collected": "400.00", "outstanding": "500.00",
                          "paid_count": 1, "partial_count": 1, "unpaid_count": 1, "missing_obligation_count": 0})
        self.assertEqual(summary["integrity"], {"consistent": True, "mismatch_count": 0})
        categories = {c["category"]: (c["amount"], c["count"]) for c in summary["categories"]}
        self.assertEqual((categories["supplies"], categories["transportation"], categories["events"]),
                         (("450.00", 1), ("45.25", 1), ("0.00", 0)))
        # One semester in scope: its breakdown equals the totals (nothing counted twice across periods).
        self.assertEqual(len(summary["periods"]), 1)
        self.assertEqual(summary["periods"][0]["net_cash_inflow"]["amount"], "904.75")
        self.assertEqual(summary["periods"][0]["position"]["outstanding"], "500.00")

    def test_school_year_scope_matches_the_semester_scope(self):
        f = self.f
        by_semester = self.report("summary")
        school_year_id = FeeObligation.objects.get(pk=f.maria.pk).semester.school_year_id
        by_year = self.report("summary", semester_id=None, school_year_id=str(school_year_id))
        self.assertEqual(by_year["scope"]["kind"], "school_year")
        self.assertEqual(by_year["activity"], by_semester["activity"])
        self.assertEqual(by_year["position"], by_semester["position"])
        self.assertEqual(len(by_year["periods"]), len(by_year["scope"]["semesters"]))

    def test_dates_scope_activity_but_never_the_current_position(self):
        day = self.report("summary", date_from="2026-08-30", date_to="2026-08-30")
        self.assertEqual(day["filters"]["date_from"], "2026-08-30")
        activity = day["activity"]
        self.assertEqual((activity["other_revenue"]["gross"], activity["other_revenue"]["net"]), ("200.00", "0.00"))
        self.assertEqual((activity["expenses"]["gross"], activity["expenses"]["net"]), ("500.00", "0.00"))
        # No valid revenue or expense that day: the net cash inflow is that day's net collections.
        self.assertEqual(activity["net_cash_inflow"]["amount"], activity["collections"]["net"])
        self.assertEqual(day["position"]["outstanding"], "500.00")  # the current position, whatever the dates
        paid_on = FeePayment.objects.order_by("pk").first().recorded_at.astimezone(CAMPUS_TZ).date().isoformat()
        payments_day = self.report("collection", date_from=paid_on, date_to=paid_on)
        self.assertEqual(payments_day["activity"]["collections"]["net"], "400.00")
        maria = next(r for r in payments_day["records"] if r["student"]["full_name"] == "Maria Dela Cruz")
        self.assertEqual((maria["collected_in_range"], maria["paid"], maria["balance"]), ("300.00", "300.00", "0.00"))
        self.assertIsNone(self.report("collection")["records"][0]["collected_in_range"])  # undated: position only

    def test_collection_rows_groups_filters_and_integrity(self):
        f = self.f
        report = self.report("collection")
        self.assertEqual(report["record_count"], 3)
        self.assertEqual([(r["student"]["full_name"], r["fee"], r["paid"], r["balance"], r["status"])
                          for r in report["records"]],
                         [("Liza Reyes", "300.00", "0.00", "300.00", "Unpaid"),  # BSCS sorts before BSIT
                          ("Maria Dela Cruz", "300.00", "300.00", "0.00", "Paid"),
                          ("Juan Santos", "300.00", "100.00", "200.00", "Partial")])
        self.assertEqual(sum(g["student_count"] for g in report["groups"]), 3)
        self.assertEqual(report["activity"]["collections"]["net"], "400.00")
        bscs = Course.objects.get(code="BSCS")
        only = self.report("collection", course_id=str(bscs.pk))
        self.assertEqual(([r["student"]["full_name"] for r in only["records"]], only["position"]["outstanding"],
                          only["activity"]["collections"]["gross"]), (["Liza Reyes"], "300.00", "0.00"))
        partial = self.report("collection", status="partial")
        self.assertEqual([r["student"]["full_name"] for r in partial["records"]], ["Juan Santos"])
        # A settlement projection that no longer matches the valid ledger is reported, never hidden.
        FeeObligation.objects.filter(pk=f.liza.pk).update(paid_amount="50.00", status="Partial")
        self.assertEqual(self.report("collection")["integrity"], {"consistent": False, "mismatch_count": 1})

    def test_expense_and_revenue_reports_keep_reversed_entries_with_their_reversal(self):
        expenses = self.report("expenses")
        self.assertEqual(expenses["activity"]["entries"]["net"], "495.25")
        self.assertEqual(expenses["activity"]["reversal_events"], {"amount": "500.00", "count": 1})
        self.assertEqual([(r["date"], r["amount"], r["validity"]) for r in expenses["records"]],
                         [("2026-08-30", "500.00", "reversed"), ("2026-08-31", "450.00", "valid"),
                          ("2026-08-31", "45.25", "valid")])
        wrong, corrected = expenses["records"][0], expenses["records"][1]
        self.assertEqual((wrong["reversal"]["reason"], corrected["corrects"]), (EXPENSE_REASON, wrong["reference"]))
        transport = self.report("expenses", category="transportation")
        self.assertEqual((transport["record_count"], transport["activity"]["entries"]["net"]), (1, "45.25"))
        revenue = self.report("revenue")
        self.assertEqual((revenue["activity"]["entries"]["net"], [r["source"] for r in revenue["records"]]),
                         ("1000.00", ["Donation", "Pledge"]))

    def test_transaction_journal_is_chronological_and_matches_the_summary(self):
        journal = self.report("transactions")
        summary = self.report("summary")["activity"]
        self.assertEqual(journal["record_count"], 11)  # 8 original entries + 3 reversal events
        for key in ("collections", "other_revenue", "expenses"):
            totals = {k: v for k, v in journal["activity"][key].items() if k != "reversal_events"}
            self.assertEqual(totals, summary[key], key)
        self.assertEqual(journal["net_cash_inflow"]["amount"], "904.75")
        dates = [r["date"] for r in journal["records"]]
        self.assertEqual(dates, sorted(dates))
        reversal_rows = [r for r in journal["records"] if r["entry"] == "reversal"]
        self.assertEqual(sorted(r["kind"] for r in reversal_rows), ["expense", "payment", "revenue"])
        self.assertTrue(all(r["original_reference"] for r in reversal_rows))
        replacement = next(r for r in journal["records"] if r["kind"] == "payment" and r["corrects"])
        self.assertEqual(replacement["receipt_number"], "OR-R3")
        payments_only = self.report("transactions", kind="payments")
        self.assertEqual((payments_only["record_count"], "net_cash_inflow" in payments_only), (4, False))

    def test_student_history_lists_every_payment_and_receipt(self):
        f = self.f
        history = self.report("student_history", semester_id=None, student_id=str(f.w.student2.pk))
        self.assertEqual(history["scope"]["kind"], "all_periods")
        self.assertEqual(history["filters"]["student"]["full_name"], "Juan Santos")
        [obligation] = history["obligations"]
        self.assertEqual([(p["receipt_number"], p["amount"], p["validity"]) for p in obligation["payments"]],
                         [("OR-R2", "100.00", "reversed"), ("OR-R3", "100.00", "valid")])
        self.assertEqual((obligation["payments"][0]["reversal"]["reason"], obligation["payments"][1]["corrects"]),
                         (REASON, obligation["payments"][0]["reference"]))
        self.assertEqual((obligation["paid"], obligation["balance"], history["activity"]["payments"]["net"]),
                         ("100.00", "200.00", "100.00"))

    def test_fingerprint_is_stable_and_changes_with_the_content(self):
        first, second = self.report("summary"), self.report("summary")
        self.assertEqual(first["fingerprint"], second["fingerprint"])
        self.assertEqual(first["generated"]["by"]["ctug_id"], "FIN-T1")
        self.assertEqual(first["generated"]["role"], "Treasurer")
        self.assertNotEqual(first["fingerprint"], self.report("summary", date_from="2026-08-29")["fingerprint"])

    def test_filters_are_strict_per_report(self):
        f = self.f
        bsit = str(Course.objects.get(code="BSIT").pk)
        cases = (
            ("collection", {"category": "supplies"}, "category", "not_applicable"),
            ("summary", {"course_id": "1"}, "course_id", "not_applicable"),
            ("transactions", {"category": "supplies"}, "category", "not_applicable"),
            ("transactions", {"kind": "expenses", "course_id": bsit}, "course_id", "not_applicable"),
            ("transactions", {"kind": "refunds"}, "kind", "invalid"),
            ("summary", {"school_year_id": "1"}, "school_year_id", "choose_one"),
            ("summary", {"semester_id": None}, "semester_id", "required"),
            ("summary", {"semester_id": "999999"}, "semester_id", "invalid"),
            ("summary", {"date_from": "2026-09-02", "date_to": "2026-09-01"}, "date_to", "before_start"),
            ("collection", {"status": "settled"}, "status", "invalid"),
            ("expenses", {"category": "refunds"}, "category", "invalid"),
            ("student_history", {"semester_id": None}, "student_id", "required"),
            ("student_history", {"semester_id": None, "student_id": str(f.treasurer.pk)}, "student_id", "invalid"),
        )
        for report_type, filters, field, code in cases:
            with self.subTest(report_type=report_type, filters=filters), self.assertRaises(FinanceInvalid) as caught:
                self.report(report_type, **filters)
            self.assertEqual(caught.exception.fields, {field: code})
        with self.assertRaises(FinanceNotFound):
            self.report("refunds")

    def test_oversized_reports_are_refused_not_truncated(self):
        with patch.object(reports, "MAX_ROWS", 2):
            for report_type in ("collection", "expenses", "transactions"):
                with self.subTest(report_type=report_type), self.assertRaises(FinanceInvalid) as caught:
                    self.report(report_type)
                self.assertEqual(caught.exception.fields, {"report": "too_many_rows"})
            self.assertEqual(self.report("revenue")["record_count"], 2)

    def test_reports_never_write(self):
        before = (FeePayment.objects.count(), list(FeeObligation.objects.values().order_by("pk")))
        for report_type in ("collection", "expenses", "revenue", "transactions", "summary"):
            self.report(report_type)
        self.assertEqual((FeePayment.objects.count(), list(FeeObligation.objects.values().order_by("pk"))), before)


class AuthorizationTests(ReportsTestCase):
    def test_advisor_reports_are_aggregate_or_redacted(self):
        f = self.f
        private = ("Maria", "Juan", "Liza", "FIN-STU", "OR-R", REASON, EXPENSE_REASON, REVENUE_REASON, "Bond paper",
                   "Alumni", "Tessa", "Tomas")
        for report_type in ("collection", "expenses", "revenue", "transactions", "summary"):
            with self.subTest(report_type=report_type):
                report = self.advisor(report_type)
                self.assertEqual((report["viewer"]["mode"], report["report"]["redacted"], report["generated"]["role"]),
                                 ("monitor", True, "SSG Advisor"))
                dump = json.dumps({k: v for k, v in report.items() if k != "generated"})
                for text in private:
                    self.assertNotIn(text, dump)
        collection = self.advisor("collection")
        self.assertIsNone(collection["records"])
        self.assertEqual(collection["position"]["outstanding"], "500.00")
        self.assertEqual(self.advisor("summary")["activity"], self.report("summary")["activity"])
        with self.assertRaises(FinanceDenied):
            self.advisor("student_history", semester_id=None, student_id=str(f.w.student.pk))

    def test_only_eligible_contexts_with_every_code(self):
        f = self.f
        for account, role, reason in ((f.w.admin, "Admin", "access_denied"), (f.w.student, "Student", "access_denied"),
                                      (f.treasurer, "Student", "treasurer_context_required"),
                                      (f.advisor, "Instructor", "advisor_context_required")):
            with self.subTest(account=account.school_id, role=role), self.assertRaises(FinanceDenied) as caught:
                self.report("summary", account, role)
            self.assertEqual(caught.exception.reason, reason)

    def test_explicit_deny_of_any_required_code_refuses(self):
        f = self.f
        AccountPermission.objects.create(account=f.treasurer2, permission=f.perms[access.READ_CODE], effect="Deny")
        with self.assertRaises(FinanceDenied):
            self.report("collection", f.treasurer2)
        with self.assertRaises(FinanceDenied):
            self.report("transactions", f.treasurer2)
        self.assertEqual(self.report("summary", f.treasurer2)["activity"]["collections"]["net"], "400.00")
        with f.scope(f.treasurer2):
            self.assertEqual(access.allowed_report_types(f.treasurer2), ["expenses", "revenue", "summary"])
        AccountPermission.objects.create(account=f.treasurer2, permission=f.perms[access.REPORT_GENERATE_CODE],
                                         effect="Deny")
        with self.assertRaises(FinanceDenied):
            self.report("summary", f.treasurer2)
        self.assertEqual(self.report("summary")["viewer"]["mode"], "treasurer")  # another Treasurer is unaffected
        AccountPermission.objects.create(account=f.advisor, permission=f.perms[access.REPORT_MONITOR_CODE],
                                         effect="Deny")
        with self.assertRaises(FinanceDenied):
            self.advisor("summary")

    def test_switches_and_reports_service_fail_closed(self):
        for flag in ("WORKSPACE_FINANCE_REPORTS_ENABLED", "WORKSPACE_FINANCE_EXPENSES_ENABLED",
                     "WORKSPACE_FINANCE_CORRECTIONS_ENABLED"):
            with self.subTest(flag=flag), override_settings(**{flag: False}), self.assertRaises(FinanceUnavailable):
                self.report("summary")
        Service.objects.filter(pk=self.f.reports_service.pk).update(is_active=False)
        with self.assertRaises(FinanceUnavailable):
            self.report("summary")

    def test_options_and_student_lookup(self):
        f = self.f
        with f.scope(f.treasurer):
            options = reports.options(actor=f.treasurer, semester_id=str(f.semester_id))
            self.assertEqual([t["type"] for t in options["types"]], list(reports.TITLES))
            self.assertEqual(sorted(c["code"] for c in options["courses"]), ["BSCS", "BSIT"])
            found = reports.students(actor=f.treasurer, q="Santos")["results"]
            self.assertEqual([r["full_name"] for r in found], ["Juan Santos"])
        with f.scope(f.advisor, "SSG Advisor"):
            self.assertNotIn("student_history", [t["type"] for t in reports.options(actor=f.advisor)["types"]])
            with self.assertRaises(FinanceDenied):
                reports.students(actor=f.advisor, q="Santos")


@override_settings(**REPORTS)
class ReportsHTTPTests(ReportsTestCase):
    def client_as(self, account, role="Treasurer"):
        return client_for(account, self.f.w.roles[role])

    def test_routes_methods_and_roles(self):
        f = self.f
        path = f"{ROOT}reports/summary/"
        client = self.client_as(f.treasurer)
        first = client.get(path, {"semester_id": f.semester_id})
        self.assertEqual(first.status_code, 200)
        self.assertIn("no-store", first["Cache-Control"])
        self.assertEqual(client.get(path, {"semester_id": f.semester_id}).json()["fingerprint"],
                         first.json()["fingerprint"])
        self.assertEqual(client.get(path, {"semester_id": f.semester_id, "q": "x"}).status_code, 400)
        self.assertEqual(client.get(path, {"semester_id": f.semester_id, "category": "supplies"}).status_code, 400)
        self.assertEqual(client.get(f"{ROOT}reports/refunds/", {"semester_id": f.semester_id}).status_code, 404)
        self.assertEqual(post(client, path, {}).status_code, 405)
        self.assertEqual(client.get(f"{ROOT}reports/options/").json()["max_rows"], reports.MAX_ROWS)
        self.assertTrue(client.get("/api/v1/auth/session/").json()["finance"]["reports"])
        advisor = self.client_as(f.advisor, "SSG Advisor")
        self.assertEqual(advisor.get(path, {"semester_id": f.semester_id}).status_code, 200)
        self.assertEqual(advisor.get(f"{ROOT}reports/student_history/", {"student_id": f.w.student.pk}).status_code, 403)
        self.assertEqual(advisor.get(f"{ROOT}reports/students/", {"q": "Santos"}).status_code, 403)
        for other in (self.client_as(f.w.student, "Student"), self.client_as(f.w.admin, "Admin"), Client()):
            with self.subTest(client=other):
                self.assertIn(other.get(path, {"semester_id": f.semester_id}).status_code, (401, 403))
        with override_settings(WORKSPACE_FINANCE_REPORTS_ENABLED=False):
            response = client.get(path, {"semester_id": f.semester_id})
            self.assertEqual((response.status_code, response.json()["error"]["code"]), (503, "finance_unavailable"))
            self.assertNotIn("reports", client.get("/api/v1/auth/session/").json().get("finance", {}))

    def test_http_bodies_for_the_frontend_contract_fixture(self):
        """Every report as served over HTTP, to both modes, with JSON-safe bodies.

        With CTUG_REPORT_CONTRACT_OUT set, the bodies are written there: the frontend parser tests read the copy at
        frontend/tests/fixtures/financial-reports.json, so they check the parsers against real responses."""
        f = self.f
        semester = {"semester_id": f.semester_id}
        requests = {
            "treasurer": (self.client_as(f.treasurer), {
                "collection": semester, "collection_dated": {**semester, "date_from": "2026-08-29"},
                "expenses": semester, "revenue": semester, "transactions": semester,
                "transactions_payments": {**semester, "kind": "payments"}, "summary": semester,
                "student_history": {"student_id": f.w.student2.pk}}),
            "advisor": (self.client_as(f.advisor, "SSG Advisor"), {
                "collection": semester, "expenses": semester, "revenue": semester, "transactions": semester,
                "summary": semester}),
        }
        bodies = {"options": self.client_as(f.treasurer).get(f"{ROOT}reports/options/").json(),
                  "options_advisor": self.client_as(f.advisor, "SSG Advisor").get(f"{ROOT}reports/options/").json(),
                  "students": self.client_as(f.treasurer).get(f"{ROOT}reports/students/", {"q": "Santos"}).json()}
        for mode, (client, reports_) in requests.items():
            for name, query in reports_.items():
                report_type = name.split("_dated")[0].replace("transactions_payments", "transactions")
                response = client.get(f"{ROOT}reports/{report_type}/", query)
                self.assertEqual(response.status_code, 200, (mode, name, response.content[:300]))
                bodies[f"{mode}:{name}"] = response.json()
        self.assertEqual(json.loads(json.dumps(bodies)), bodies)
        out = os.environ.get("CTUG_REPORT_CONTRACT_OUT")
        if out:
            with open(out, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(bodies, handle, ensure_ascii=False, indent=1, sort_keys=True)
                handle.write("\n")

    def test_too_many_rows_is_a_field_error(self):
        f = self.f
        with patch.object(reports, "MAX_ROWS", 1):
            response = self.client_as(f.treasurer).get(f"{ROOT}reports/collection/", {"semester_id": f.semester_id})
        self.assertEqual((response.status_code, response.json()["error"]["reason"]), (400, "report_too_many_rows"))


@override_settings(**REPORTS)
class ReportsReadinessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = provision_reports(corrections_world())

    def test_check_passes_with_canonical_bindings_and_names_each_gap(self):
        f = self.f
        self.assertEqual(activation_readiness.check("fin_reports"), [])
        RolePermission.objects.filter(role=f.w.roles["SSG Advisor"], permission=f.perms[access.REPORT_MONITOR_CODE]).delete()
        self.assertEqual(activation_readiness.check("fin_reports"), [])  # the Advisor binding is optional
        RolePermission.objects.filter(role=f.w.roles["Treasurer"], permission=f.perms[access.REPORT_GENERATE_CODE]).delete()
        self.assertEqual(activation_readiness.check("fin_reports"),
                         ["reports.financial.generate is not actively bound to Treasurer"])
        RolePermission.objects.create(role=f.w.roles["Treasurer"], permission=f.perms[access.REPORT_GENERATE_CODE])
        Service.objects.filter(pk=f.reports_service.pk).update(is_active=False)
        self.assertEqual(activation_readiness.check("fin_reports"), ["service reports is inactive"])
