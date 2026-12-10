"""WF-07 FIN-05 other revenue on disposable MySQL.

Synthetic accounts only (the FinanceWorld fixture), with the REAL canonical v2.7 definitions and default bindings of
the reused codes added (no catalogue change). Synthetic evidence files are generated in memory.

Run: python manage.py test apps.finance.test_revenue --settings=config.test_settings --noinput
"""

import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.core.cache import cache
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase, override_settings

from apps.academic.test_academic_migration_0005 import migrate, migrate_latest, rows
from apps.academic.test_wf1101_http import TOKEN, post
from apps.academic.test_wf1101_periods import close
from apps.access_control import activation_readiness
from apps.access_control.models import AccountPermission, RolePermission
from apps.clearance.test_departmental_appointments import client_for
from apps.signatures.test_mt04_signatures import make_png

from . import access, ledger, operations, payments
from .access import FinanceConflict, FinanceDenied, FinanceInvalid, FinanceNotFound, FinanceUnavailable
from .models import FeeObligation, FeePayment, FinanceAuditLog, FinanceEvidence, FinanceExpense, FinanceRevenue
from .test_cash_payments import pay
from .test_expenses import EXPENSE_CODES, EXPENSES, TODAY_PATCHES, data_url, expense_world, make_jpeg, make_pdf, \
    provision_codes
from .test_financial_operations import ROOT, TODAY

REVENUE = EXPENSES | {"WORKSPACE_FINANCE_REVENUE_ENABLED": True}
REVENUE_CODES = (access.REVENUE_CODE, access.LEDGER_CODE)


def revenue_world(fee="300.00"):
    return provision_codes(expense_world(fee), REVENUE_CODES)


@override_settings(**REVENUE)
class RevenueTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = revenue_world()

    def setUp(self):
        cache.clear()
        for target in TODAY_PATCHES:
            today = patch(target, return_value=TODAY)
            today.start()
            self.addCleanup(today.stop)

    def record(self, account=None, *, role="Treasurer", key=None, semester_id=None, **changes):
        f = self.f
        account = account or f.treasurer
        values = {"source": "Fundraising", "description": "Bake sale proceeds", "amount": "1250.75",
                  "revenue_date": "2026-08-29", "evidence": None} | changes
        with f.scope(account, role):
            return ledger.record_revenue(actor=account, semester_id=semester_id or f.semester_id,
                                         idempotency_key=key or str(uuid.uuid4()), **values)

    def expense(self, amount, **changes):
        f = self.f
        values = {"category": "supplies", "description": "Supplies", "amount": amount, "expense_date": "2026-08-30",
                  "idempotency_key": str(uuid.uuid4())} | changes
        with f.scope(f.treasurer):
            return ledger.record_expense(actor=f.treasurer, semester_id=f.semester_id, **values)


class RecordRevenueTests(RevenueTestCase):
    def test_recorded_directly_separate_from_fee_payments(self):
        f = self.f
        obligation = f.finish(f.w.student)
        jpeg = make_jpeg()
        result = self.record(evidence=data_url(jpeg, "image/jpeg"))
        self.assertFalse(result["replayed"])
        entry = result["entry"]
        row = FinanceRevenue.objects.get()
        self.assertEqual({k: entry[k] for k in ("kind", "source", "description", "amount", "date", "currency")},
                         {"kind": "revenue", "source": "Fundraising", "description": "Bake sale proceeds",
                          "amount": "1250.75", "date": "2026-08-29", "currency": "PHP"})
        self.assertNotIn("category", entry)
        self.assertRegex(entry["reference"], r"^RV-20260901-[0-9A-F]{8}$")
        self.assertEqual((row.recorded_by_id, row.acting_role_id, row.amount),
                         (f.treasurer.pk, f.w.roles["Treasurer"].pk, Decimal("1250.75")))
        self.assertEqual(entry["evidence"], {"evidence_id": row.evidence_id, "file_type": "jpeg",
                                             "content_type": "image/jpeg", "byte_size": len(jpeg)})
        self.assertEqual(bytes(FinanceEvidence.objects.get().content), jpeg)
        audit = FinanceAuditLog.objects.get(action="finance.revenue.record")
        self.assertEqual((audit.entity_type, audit.entity_id, audit.new_value["source"], audit.reason),
                         ("finance_revenue", row.pk, "Fundraising", "other revenue"))
        # Other revenue never settles an obligation and is never a fee payment or receipt.
        self.assertEqual((FeeObligation.objects.get(pk=obligation.pk).status, FeePayment.objects.count()), ("Unpaid", 0))
        with self.assertRaises(RuntimeError):
            row.save()
        with self.assertRaises(RuntimeError):
            row.delete()

    def test_retry_returns_the_original_and_a_reused_key_is_refused(self):
        key = str(uuid.uuid4())
        first = self.record(key=key, evidence=data_url(make_pdf()))
        again = self.record(key=key, evidence=data_url(make_pdf()))
        self.assertEqual((again["replayed"], again["entry"]), (True, first["entry"]))
        for change in ({"amount": "1250.70"}, {"source": "Donation"}, {"description": "Other"},
                       {"revenue_date": "2026-08-28"}, {"evidence": None}):
            with self.subTest(change=change), self.assertRaises(FinanceConflict) as caught:
                self.record(key=key, **({"evidence": data_url(make_pdf())} | change))
            self.assertEqual(caught.exception.reason, "idempotency_conflict")
        with self.assertRaises(FinanceConflict):
            self.record(self.f.treasurer2, key=key, evidence=data_url(make_pdf()))
        self.assertEqual((FinanceRevenue.objects.count(), FinanceEvidence.objects.count()), (1, 1))

    def test_invalid_inputs_change_nothing(self):
        for change, fields in (({"amount": "0"}, {"amount": "invalid"}), ({"amount": "12.345"}, {"amount": "invalid"}),
                               ({"amount": "1000000.01"}, {"amount": "too_large"}),
                               ({"source": " "}, {"source": "required"}), ({"source": None}, {"source": "required"}),
                               ({"source": "x" * 121}, {"source": "invalid"}),
                               ({"description": ""}, {"description": "required"}),
                               ({"revenue_date": None}, {"revenue_date": "required"}),
                               ({"revenue_date": "2026-09-02"}, {"revenue_date": "future"}),
                               ({"revenue_date": "2025-12-31"}, {"revenue_date": "outside_period"}),
                               ({"evidence": data_url(make_pdf(b"<< /OpenAction 3 0 R >>\n"))},
                                {"evidence": "active_content"})):
            with self.subTest(change=str(change)[:60]), self.assertRaises(FinanceInvalid) as caught:
                self.record(**change)
            self.assertEqual(caught.exception.fields, fields)
        self.assertEqual(self.record(source="x" * 120)["entry"]["source"], "x" * 120)
        with self.assertRaises(FinanceNotFound):
            self.record(semester_id=999999)
        self.assertEqual((FinanceRevenue.objects.count(), FinanceEvidence.objects.count()), (1, 0))

    def test_period_states(self):
        f = self.f
        with self.assertRaises(FinanceConflict) as caught:
            self.record(semester_id=f.second_id)  # Draft: not started
        self.assertEqual(caught.exception.reason, "period_not_open")
        f.close()
        self.record(description="Closed period")
        with f.admin_scope():
            close(f.w.admin, f.semester_id, archive=True)
        with self.assertRaises(FinanceConflict) as caught:
            self.record(description="Archived period")
        self.assertEqual(caught.exception.reason, "period_archived")
        self.assertEqual(list(FinanceRevenue.objects.values_list("description", flat=True)), ["Closed period"])
        with f.scope(f.treasurer):
            page = ledger.list_entries(ledger.REVENUE, actor=f.treasurer, semester_id=f.semester_id)
        self.assertEqual(page["recording"], {"status": "unavailable", "reason": "period_archived"})


class RevenueAuthorizationTests(RevenueTestCase):
    def test_only_an_eligible_treasurer_context_with_funds_record(self):
        f = self.f
        for account, role, reason in ((f.advisor, "SSG Advisor", "access_denied"),
                                      (f.treasurer, "Student", "treasurer_context_required"),
                                      (f.w.admin, "Admin", "access_denied"), (f.w.student, "Student", "access_denied")):
            with self.subTest(account=account.school_id, role=role), self.assertRaises(FinanceDenied) as caught:
                self.record(account, role=role)
            self.assertEqual(caught.exception.reason, reason)
        # The expense codes do not authorize revenue, and a Deny of funds.record refuses even with evidence.
        deny = AccountPermission.objects.create(account=f.treasurer, permission=f.perms[access.REVENUE_CODE],
                                                effect="Deny")
        for evidence_file in (None, data_url(make_pdf())):
            with self.subTest(evidence=bool(evidence_file)), self.assertRaises(FinanceDenied):
                self.record(evidence=evidence_file)
        with f.scope(f.treasurer):
            page = ledger.list_entries(ledger.REVENUE, actor=f.treasurer, semester_id=f.semester_id)
            hints = access.capabilities(f.treasurer)
        self.assertEqual(page["recording"], {"status": "unavailable", "reason": "not_authorized"})
        self.assertEqual((hints["revenue"], hints["record_revenue"], hints["record_expense"]), (True, False, True))
        deny.delete()
        # Evidence needs no further code (the catalogue has none for revenue): the expense attach Deny is irrelevant.
        AccountPermission.objects.create(account=f.treasurer, permission=f.perms[access.EXPENSE_EVIDENCE_CODE],
                                         effect="Deny")
        self.assertIsNotNone(self.record(evidence=data_url(make_pdf()))["entry"]["evidence"])
        with override_settings(WORKSPACE_FINANCE_REVENUE_ENABLED=False), self.assertRaises(FinanceUnavailable):
            self.record()
        with override_settings(WORKSPACE_FINANCIAL_OVERVIEW_ENABLED=False), self.assertRaises(FinanceUnavailable):
            self.record()
        self.assertEqual(FinanceRevenue.objects.count(), 1)

    def test_reads_need_the_ledger_code_and_evidence_is_never_public(self):
        f = self.f
        entry = self.record(evidence=data_url(make_png(), "image/png"))["entry"]
        evidence_id = entry["evidence"]["evidence_id"]
        with f.scope(f.treasurer2):
            data, file_type, _, name = ledger.evidence_file(actor=f.treasurer2, evidence_id=evidence_id)
            self.assertEqual((data, file_type, name), (make_png(), "png", f"{entry['reference']}-evidence.png"))
            detail = ledger.entry_detail(ledger.REVENUE, actor=f.treasurer2, entry_id=entry["entry_id"])
            self.assertEqual((detail["source"], detail["semester"]["semester_id"]), ("Fundraising", f.semester_id))
            with self.assertRaises(FinanceNotFound):  # unknown entry
                ledger.entry_detail(ledger.REVENUE, actor=f.treasurer2, entry_id=entry["entry_id"] + 1000)
        for account, role in ((f.advisor, "SSG Advisor"), (f.w.admin, "Admin"), (f.w.student, "Student"),
                              (f.treasurer, "Student")):
            with self.subTest(account=account.school_id, role=role), f.scope(account, role):
                with self.assertRaises(FinanceDenied):
                    ledger.evidence_file(actor=account, evidence_id=evidence_id)
                with self.assertRaises(FinanceDenied):
                    ledger.list_entries(ledger.REVENUE, actor=account, semester_id=f.semester_id)
        AccountPermission.objects.create(account=f.treasurer, permission=f.perms[access.LEDGER_CODE], effect="Deny")
        with f.scope(f.treasurer), self.assertRaises(FinanceDenied):
            ledger.evidence_file(actor=f.treasurer, evidence_id=evidence_id)
        with override_settings(WORKSPACE_FINANCE_EXPENSES_ENABLED=False), f.scope(f.treasurer2):
            # Revenue evidence stays readable with only the revenue switch on.
            self.assertEqual(ledger.evidence_file(actor=f.treasurer2, evidence_id=evidence_id)[1], "png")


class RevenueReadTests(RevenueTestCase):
    def test_list_search_filters_totals_and_overview_without_double_counting(self):
        f = self.f
        first, _, _ = f.enroll_all()
        pay(f, f.treasurer, first, "300.00", "0001")
        self.record(source="Fundraising", description="Bake sale", amount="1250.75", revenue_date="2026-08-20")
        self.record(f.treasurer2, source="Donation", description="Alumni donation", amount="1000.00",
                    revenue_date="2026-08-29")
        self.record(source="Event proceeds", description="Acquaintance party tickets", amount="900.00",
                    revenue_date="2026-09-01")
        self.expense("500.00")
        with f.scope(f.treasurer):
            page = ledger.list_entries(ledger.REVENUE, actor=f.treasurer, semester_id=f.semester_id)
            dated = ledger.list_entries(ledger.REVENUE, actor=f.treasurer, semester_id=f.semester_id,
                                        date_from="2026-08-25", date_to="2026-08-31")
            by_source = ledger.list_entries(ledger.REVENUE, actor=f.treasurer, semester_id=f.semester_id, q="donation")
            by_recorder = ledger.list_entries(ledger.REVENUE, actor=f.treasurer, semester_id=f.semester_id, q="tomas")
            data = operations.overview(actor=f.treasurer, semester_id=f.semester_id)
            filtered = operations.overview(actor=f.treasurer, semester_id=f.semester_id, date_from="2026-08-25",
                                           date_to="2026-08-31")
            hints = access.capabilities(f.treasurer)
        self.assertEqual([r["source"] for r in page["results"]], ["Event proceeds", "Donation", "Fundraising"])
        self.assertEqual((page["total"], page["valid_count"], page["total_amount"]), (3, 3, "3150.75"))
        self.assertEqual(page["recording"], {"status": "available", "can_attach_evidence": True})
        self.assertEqual((dated["total"], dated["total_amount"]), (1, "1000.00"))
        self.assertEqual([r["description"] for r in by_source["results"]], ["Alumni donation"])
        self.assertEqual([r["description"] for r in by_recorder["results"]], ["Alumni donation"])
        activity = data["activity"]
        self.assertEqual(activity["other_revenue"], {"status": "available", "amount": "3150.75", "count": 3})
        self.assertEqual(activity["organizational_fees_collected"], {"status": "available", "amount": "300.00",
                                                                      "count": 1})
        # Net cash inflow = collections + other revenue - expenses = 300.00 + 3150.75 - 500.00.
        self.assertEqual(activity["net_cash_inflow"],
                         {"status": "available", "amount": "2950.75", "basis": "collections_plus_revenue_minus_expenses",
                          "excludes": ["opening_balance"], "is_cash_on_hand": False})
        # Fee position comes from obligations and payments only: revenue never counts as collected.
        self.assertEqual((data["position"]["collected"], data["position"]["outstanding"],
                          data["position"]["collection_progress_percent"]), ("300.00", "600.00", "33.33"))
        self.assertEqual(payments.collections(operations.load_semester(f.semester_id))[:2], (Decimal("300.00"), 1))
        self.assertEqual(filtered["activity"]["other_revenue"], {"status": "available", "amount": "1000.00", "count": 1})
        self.assertEqual((hints["revenue"], hints["record_revenue"]), (True, True))
        with override_settings(WORKSPACE_FINANCE_EXPENSES_ENABLED=False), f.scope(f.treasurer):
            partial = operations.overview(actor=f.treasurer, semester_id=f.semester_id)
        self.assertEqual(partial["activity"]["net_cash_inflow"], {"status": "unavailable", "amount": None,
                                                                  "dependency": "FIN-04"})
        with override_settings(WORKSPACE_FINANCE_REVENUE_ENABLED=False), f.scope(f.treasurer):
            off = operations.overview(actor=f.treasurer, semester_id=f.semester_id)
            self.assertNotIn("revenue", access.capabilities(f.treasurer))
        self.assertEqual(off["activity"]["other_revenue"], {"status": "unavailable", "amount": None,
                                                            "dependency": "FIN-05"})
        with f.scope(f.advisor, "SSG Advisor"):
            monitor = operations.overview(actor=f.advisor, semester_id=f.semester_id)
        self.assertEqual(monitor["activity"]["other_revenue"]["amount"], "3150.75")
        for bad in ({"category": "supplies"}, {"date_from": "2026-09-02", "date_to": "2026-09-01"}, {"page": "0"}):
            with self.subTest(bad=bad), f.scope(f.treasurer), self.assertRaises(FinanceInvalid):
                ledger.list_entries(ledger.REVENUE, actor=f.treasurer, semester_id=f.semester_id, **bad)

    def test_zero_entries_are_a_verified_zero_not_unavailable(self):
        f = self.f
        with f.scope(f.treasurer):
            data = operations.overview(actor=f.treasurer, semester_id=f.semester_id)
            page = ledger.list_entries(ledger.REVENUE, actor=f.treasurer, semester_id=f.semester_id)
        self.assertEqual(data["activity"]["other_revenue"], {"status": "available", "amount": "0.00", "count": 0})
        self.assertEqual(data["activity"]["net_cash_inflow"]["amount"], "0.00")
        self.assertEqual((page["total"], page["total_amount"], page["results"]), (0, "0.00", []))


class RevenueHTTPTests(RevenueTestCase):
    def client_as(self, account, role="Treasurer"):
        return client_for(account, self.f.w.roles[role])

    def body(self, **changes):
        return {"semester_id": self.f.semester_id, "source": "Donation", "description": "Faculty club donation",
                "amount": "2000.00", "revenue_date": "2026-08-30", "idempotency_key": str(uuid.uuid4())} | changes

    def test_record_replay_reads_and_evidence_download(self):
        f = self.f
        client = self.client_as(f.treasurer)
        path = f"{ROOT}revenue/"
        pdf = make_pdf()
        body = self.body(evidence=data_url(pdf))
        self.assertEqual(post(client, path, body, csrf=False).status_code, 403)
        created = post(client, path, body)
        self.assertEqual(created.status_code, 201, created.content[:300])
        replay = post(client, path, body)
        self.assertEqual((replay.status_code, replay.json()["replayed"]), (200, True))
        entry = created.json()["entry"]
        missing = post(client, path, self.body(source="  "))
        self.assertEqual((missing.status_code, missing.json()["error"]["fields"]), (400, {"source": ["Enter the source."]}))
        self.assertEqual(missing.json()["error"]["reason"], "source_required")
        future = post(client, path, self.body(revenue_date="2026-12-01"))
        self.assertEqual(future.json()["error"]["fields"], {"revenue_date": ["The date received cannot be in the future."]})
        for bad_body in ({**self.body(), "category": "other"}, {**self.body(), "obligation_id": 1},
                         {**self.body(), "student_id": 1}, {k: v for k, v in self.body().items() if k != "source"}):
            with self.subTest(bad=sorted(bad_body)):
                self.assertEqual(post(client, path, bad_body).status_code, 400)
        self.assertEqual(FinanceRevenue.objects.count(), 1)
        listed = client.get(f"{ROOT}revenue/semester/{f.semester_id}/", {"q": "faculty"})
        self.assertEqual((listed.status_code, listed.json()["total"], listed.json()["total_amount"]), (200, 1, "2000.00"))
        self.assertEqual(client.get(f"{ROOT}revenue/semester/{f.semester_id}/", {"category": "other"}).status_code, 400)
        self.assertEqual(client.get(f"{ROOT}revenue/{entry['entry_id']}/").json()["reference"], entry["reference"])
        download = client.get(f"{ROOT}evidence/{entry['evidence']['evidence_id']}/", HTTP_ACCEPT="application/pdf")
        self.assertEqual((download.status_code, download.content), (200, pdf))
        self.assertEqual(download["Content-Disposition"], f'attachment; filename="{entry["reference"]}-evidence.pdf"')
        for other in (self.client_as(f.advisor, "SSG Advisor"), self.client_as(f.w.student, "Student"), Client()):
            with self.subTest(client=other):
                self.assertIn(other.get(f"{ROOT}evidence/{entry['evidence']['evidence_id']}/").status_code, (401, 403))
                self.assertIn(other.get(f"{ROOT}revenue/semester/{f.semester_id}/").status_code, (401, 403))
                self.assertIn(post(other, path, self.body()).status_code, (401, 403))
        self.assertEqual(client.get(path).status_code, 405)
        self.assertEqual(client.put(path, HTTP_X_CSRFTOKEN=TOKEN).status_code, 405)

    def test_switch_off_answers_503_and_session_hints(self):
        f = self.f
        client = self.client_as(f.treasurer)
        session = client.get("/api/v1/auth/session/").json()
        self.assertEqual((session["finance"]["revenue"], session["finance"]["record_revenue"]), (True, True))
        with override_settings(WORKSPACE_FINANCE_REVENUE_ENABLED=False):
            for path in (f"revenue/semester/{f.semester_id}/", "revenue/1/"):
                with self.subTest(path=path):
                    self.assertEqual(client.get(ROOT + path).status_code, 503)
            self.assertEqual(post(client, f"{ROOT}revenue/", {}).status_code, 503)
            self.assertNotIn("revenue", client.get("/api/v1/auth/session/").json()["finance"])
        with override_settings(WORKSPACE_FINANCE_REVENUE_ENABLED=False, WORKSPACE_FINANCE_EXPENSES_ENABLED=False):
            self.assertEqual(client.get(f"{ROOT}evidence/1/").status_code, 503)


@override_settings(**REVENUE)
class RevenueConcurrencyTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        self.f = revenue_world()
        for target in TODAY_PATCHES:
            today = patch(target, return_value=TODAY)
            today.start()
            self.addCleanup(today.stop)

    def test_identical_retries_post_once_and_two_treasurers_both_record(self):
        f = self.f
        key = str(uuid.uuid4())
        barrier = Barrier(2)

        def run(args):
            account, idempotency_key = args
            try:
                with f.scope(account):
                    barrier.wait(timeout=10)
                    result = ledger.record_revenue(actor=account, semester_id=f.semester_id, source="Donation",
                                                   description="Same confirmation", amount="10.00",
                                                   revenue_date="2026-08-31", idempotency_key=idempotency_key,
                                                   evidence=data_url(make_pdf()))
                return "replayed" if result["replayed"] else "recorded"
            except FinanceConflict as exc:
                return exc.reason
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            same = list(pool.map(run, [(f.treasurer, key), (f.treasurer, key)], timeout=60))
        self.assertCountEqual(same, ["recorded", "replayed"])
        barrier.reset()
        with ThreadPoolExecutor(max_workers=2) as pool:
            both = list(pool.map(run, [(f.treasurer, str(uuid.uuid4())), (f.treasurer2, str(uuid.uuid4()))],
                                 timeout=60))
        self.assertEqual(both, ["recorded", "recorded"])
        self.assertEqual((FinanceRevenue.objects.count(), FinanceEvidence.objects.count()), (3, 3))


@override_settings(**REVENUE)
class FinanceMigration0006Tests(TransactionTestCase):
    BASELINE = [("finance", "0005_expenses_evidence")]

    def setUp(self):
        cache.clear()
        self.addCleanup(migrate_latest)
        self.f = revenue_world()

    def tables(self):
        return {row[0] for row in rows("SHOW TABLES")}

    def test_populated_upgrade_is_additive_and_rollback_is_guarded(self):
        f = self.f
        with patch("apps.finance.ledger.campus_today", return_value=TODAY), f.scope(f.treasurer):
            ledger.record_expense(actor=f.treasurer, semester_id=f.semester_id, category="other", description="Kept",
                                  amount="5.00", expense_date="2026-08-31", idempotency_key=str(uuid.uuid4()),
                                  evidence=data_url(make_pdf()))
        before = (rows("SELECT * FROM finance_expenses ORDER BY expense_id"),
                  rows("SELECT evidence_id, sha256 FROM finance_evidence_files ORDER BY evidence_id"))
        migrate(self.BASELINE)
        self.assertNotIn("finance_other_revenue", self.tables())
        migrate_latest()
        self.assertIn("finance_other_revenue", self.tables())
        self.assertEqual((rows("SELECT * FROM finance_expenses ORDER BY expense_id"),
                          rows("SELECT evidence_id, sha256 FROM finance_evidence_files ORDER BY evidence_id")), before)
        with patch("apps.finance.ledger.campus_today", return_value=TODAY), f.scope(f.treasurer):
            ledger.record_revenue(actor=f.treasurer, semester_id=f.semester_id, source="Donation", description="Kept",
                                  amount="5.00", revenue_date="2026-08-31", idempotency_key=str(uuid.uuid4()))
        with self.assertRaisesMessage(RuntimeError, "finance.0006 rollback refused"):
            migrate(self.BASELINE)
        self.assertIn("finance_other_revenue", self.tables())
        self.assertEqual((FinanceRevenue.objects.count(), FinanceExpense.objects.count()), (1, 1))


@override_settings(**REVENUE)
class RevenueReadinessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = revenue_world()

    def test_check_passes_with_canonical_bindings_and_names_each_gap(self):
        self.assertEqual(activation_readiness.check("fin_revenue"), [])
        RolePermission.objects.filter(role=self.f.w.roles["Treasurer"],
                                      permission=self.f.perms[access.REVENUE_CODE]).delete()
        self.assertEqual(activation_readiness.check("fin_revenue"),
                         ["finance.funds.record is not actively bound to Treasurer"])
        self.assertEqual(activation_readiness.check("fin_expenses"), [])  # FIN-04 is independent
