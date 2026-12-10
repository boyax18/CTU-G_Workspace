"""WF-07 FIN-04 expenses and private supporting evidence on disposable MySQL.

Synthetic accounts only (the FinanceWorld fixture), with the REAL canonical v2.7 definitions and default bindings of
the reused codes added (no catalogue change). Synthetic evidence files are generated in memory.

Run: python manage.py test apps.finance.test_expenses --settings=config.test_settings --noinput
"""

import base64
import struct
import uuid
import zlib
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext

from apps.academic.test_academic_migration_0005 import migrate, migrate_latest, rows
from apps.academic.test_wf1101_http import TOKEN, post
from apps.academic.test_wf1101_lifecycle import deactivate, reactivate
from apps.academic.test_wf1101_periods import close
from apps.access_control import activation_readiness
from apps.access_control.catalogue.canonical import canonical_configuration
from apps.access_control.models import AccountPermission, Permission, RolePermission
from apps.clearance.test_departmental_appointments import client_for
from apps.signatures.test_mt04_signatures import make_png

from . import access, evidence, ledger, operations
from .access import FinanceConflict, FinanceDenied, FinanceInvalid, FinanceNotFound, FinanceUnavailable
from .models import FeeObligation, FinanceAuditLog, FinanceEvidence, FinanceExpense
from .test_cash_payments import PAY, pay, provision_issue
from .test_financial_operations import ROOT, TODAY, FinanceWorld

EXPENSES = PAY | {"WORKSPACE_FINANCE_EXPENSES_ENABLED": True}
TODAY_PATCHES = ("apps.finance.operations.campus_today", "apps.finance.payments.campus_today",
                 "apps.finance.ledger.campus_today")
EXPENSE_CODES = (access.EXPENSE_CODE, access.EXPENSE_EVIDENCE_CODE, access.LEDGER_CODE)


def provision_codes(f, codes):
    """The real canonical v2.7 definitions and default bindings of further reused finance codes."""
    canonical = canonical_configuration()
    for code in codes:
        if code in f.perms:
            continue
        definition = next(p for p in canonical["permissions"] if p["permission_code"] == code)
        perm = Permission.objects.create(service=f.w.finance, **{
            key: definition[key] for key in ("permission_code", "permission_name", "module_name", "action_name",
                                             "description")})
        for role_name in sorted({b["role_name"] for b in canonical["role_permissions"] if b["permission_code"] == code}):
            RolePermission.objects.create(role=f.w.roles[role_name], permission=perm)
        f.perms[code] = perm
    return f


def expense_world(fee="300.00"):
    return provision_codes(provision_issue(FinanceWorld(fee=fee)), EXPENSE_CODES)


# ---- Synthetic evidence files ------------------------------------------------------------------------------

def make_jpeg(width=40, height=30, *, eoi=True):
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, height, width, 1) + b"\x01\x11\x00"
    sos = b"\xff\xda" + struct.pack(">HB", 8, 1) + b"\x01\x00\x00\x3f\x00"
    return b"\xff\xd8" + app0 + sof + sos + b"\x12\x34\x56" + (b"\xff\xd9" if eoi else b"")


def make_pdf(body=b"", *, padding=0):
    head = (b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
            b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n")
    pad = b"".join(b"%" + b"A" * 98 + b"\n" for _ in range(padding // 100))
    return head + body + pad + b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"


def data_url(data, kind="application/pdf"):
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"


class EvidenceValidationTests(TestCase):
    def test_accepts_png_jpeg_and_plain_pdf_by_content(self):
        self.assertEqual(evidence.validate(make_png(), "png"), ("png", 300, 100))
        self.assertEqual(evidence.validate(make_jpeg(), "jpeg"), ("jpeg", 40, 30))
        self.assertEqual(evidence.validate(make_pdf(), "pdf"), ("pdf", None, None))
        binary = bytes(range(256)) * 8 + b"/JS /AA " + bytes(range(255, -1, -1)) * 8  # image samples are not names
        self.assertEqual(evidence.validate(make_pdf(b"3 0 obj\n<< /Length 4352 >>\nstream\n" + binary
                                                    + b"\nendstream\nendobj\n"), "pdf")[0], "pdf")
        decoded = evidence.decode(data_url(make_jpeg(), "image/jpeg"))
        self.assertEqual(decoded[1:], ("jpeg", 40, 30))

    def test_refusals_have_fixed_reasons(self):
        hidden = zlib.compress(b"1 0 obj << /S /JavaScript /JS (app.alert(1)) >> endobj")
        cases = {
            "unsupported": [(b"GIF89a" + b"\x00" * 40, "png"), (make_png(), "jpeg"), (make_pdf(), "png"),
                            (b"<html><script>1</script></html>", "pdf")],
            "corrupt": [(make_png()[:-5], "png"), (make_png()[:40] + b"\x00" + make_png()[41:], "png"),
                        (make_png() + b"trailing", "png"), (make_jpeg(eoi=False), "jpeg"), (b"\xff\xd8\xff", "jpeg"),
                        (make_pdf()[:-7], "pdf"), (b"%PDF-9.9\n%%EOF", "pdf")],
            "dimensions": [(make_png(width=10, height=100), "png"), (make_jpeg(width=12000, height=20), "jpeg"),
                           (make_jpeg(width=8000, height=8000), "jpeg")],
            "active_content": [(make_pdf(b"3 0 obj << /S /JavaScript /JS (x) >> endobj\n"), "pdf"),
                               (make_pdf(b"3 0 obj << /S /Java#53cript /J#53 (x) >> endobj\n"), "pdf"),
                               (make_pdf(b"<< /OpenAction 3 0 R >>\n"), "pdf"),
                               (make_pdf(b"<< /Type /EmbeddedFile >>\n"), "pdf"),
                               (make_pdf(b"<< /Encrypt 9 0 R >>\n"), "pdf"),
                               (make_pdf(b"4 0 obj << /Type /ObjStm /Filter /FlateDecode >>\nstream\n" + hidden
                                         + b"\nendstream\nendobj\n"), "pdf")],
        }
        for reason, files in cases.items():
            for data, declared in files:
                with self.subTest(reason=reason, head=data[:12]), self.assertRaises(evidence.EvidenceRejected) as caught:
                    evidence.validate(data, declared)
                self.assertEqual(caught.exception.reason, reason)
        with self.assertRaises(evidence.EvidenceRejected) as caught:
            evidence.validate(make_pdf(padding=evidence.MAX_EVIDENCE_BYTES), "pdf")
        self.assertEqual(caught.exception.reason, "too_large")
        for raw, reason in ((7, "unsupported"), ("data:image/gif;base64,AAAA", "unsupported"),
                            ("data:application/pdf;base64,***", "corrupt"), ("x" * (evidence.MAX_ENCODED + 1), "too_large"),
                            (data_url(make_png(), "image/jpeg"), "unsupported")):
            with self.subTest(raw=str(raw)[:30]), self.assertRaises(FinanceInvalid) as caught:
                evidence.decode(raw)
            self.assertEqual(caught.exception.fields, {"evidence": reason})
        self.assertIsNone(evidence.decode(None))


@override_settings(**EXPENSES)
class ExpenseTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = expense_world()

    def setUp(self):
        cache.clear()
        for target in TODAY_PATCHES:
            today = patch(target, return_value=TODAY)
            today.start()
            self.addCleanup(today.stop)

    def record(self, account=None, *, role="Treasurer", key=None, semester_id=None, **changes):
        f = self.f
        account = account or f.treasurer
        values = {"category": "supplies", "description": "Bond paper and markers", "amount": "250.50",
                  "expense_date": "2026-08-28", "evidence": None} | changes
        with f.scope(account, role):
            return ledger.record_expense(actor=account, semester_id=semester_id or f.semester_id,
                                         idempotency_key=key or str(uuid.uuid4()), **values)


class RecordExpenseTests(ExpenseTestCase):
    def test_recorded_directly_with_server_resolved_attribution_and_private_evidence(self):
        f = self.f
        obligation = f.finish(f.w.student)
        pdf = make_pdf()
        result = self.record(evidence=data_url(pdf))
        self.assertFalse(result["replayed"])
        entry = result["entry"]
        row = FinanceExpense.objects.get()
        self.assertEqual({k: entry[k] for k in ("kind", "category", "category_label", "description", "amount", "date",
                                                "currency")},
                         {"kind": "expense", "category": "supplies", "category_label": "Supplies",
                          "description": "Bond paper and markers", "amount": "250.50", "date": "2026-08-28",
                          "currency": "PHP"})
        self.assertRegex(entry["reference"], r"^EX-20260901-[0-9A-F]{8}$")
        self.assertEqual((entry["recorded_by"]["ctug_id"], row.recorded_by_id, row.acting_role_id),
                         (f.treasurer.school_id, f.treasurer.pk, f.w.roles["Treasurer"].pk))
        self.assertEqual(entry["acting_role"], {"role_id": f.w.roles["Treasurer"].pk, "role_name": "Treasurer"})
        self.assertEqual(row.amount, Decimal("250.50"))
        self.assertEqual(entry["evidence"], {"evidence_id": row.evidence_id, "file_type": "pdf",
                                             "content_type": "application/pdf", "byte_size": len(pdf)})
        stored = FinanceEvidence.objects.get()
        self.assertEqual((bytes(stored.content), stored.uploaded_by_id), (pdf, f.treasurer.pk))
        self.assertEqual(entry["validity"], {"status": "valid"})
        audit = FinanceAuditLog.objects.get(action="finance.expense.record")
        self.assertEqual((audit.entity_id, audit.new_value["amount"], audit.new_value["evidence_sha256"]),
                         (row.pk, "250.50", stored.sha256))
        # Expenses never touch fee obligations or settlement.
        self.assertEqual(FeeObligation.objects.get(pk=obligation.pk).status, "Unpaid")
        for model_row in (row, stored):
            with self.subTest(model=type(model_row).__name__):
                with self.assertRaises(RuntimeError):
                    model_row.save()
                with self.assertRaises(RuntimeError):
                    model_row.delete()

    def test_retry_returns_the_original_and_a_reused_key_is_refused(self):
        key = str(uuid.uuid4())
        first = self.record(key=key, evidence=data_url(make_jpeg(), "image/jpeg"))
        again = self.record(key=key, evidence=data_url(make_jpeg(), "image/jpeg"))
        self.assertTrue(again["replayed"])
        self.assertEqual(again["entry"], first["entry"])
        for change in ({"amount": "250.51"}, {"description": "Other"}, {"category": "printing"},
                       {"expense_date": "2026-08-27"}, {"evidence": None}):
            with self.subTest(change=change), self.assertRaises(FinanceConflict) as caught:
                self.record(key=key, **({"evidence": data_url(make_jpeg(), "image/jpeg")} | change))
            self.assertEqual(caught.exception.reason, "idempotency_conflict")
        with self.assertRaises(FinanceConflict):
            self.record(self.f.treasurer2, key=key, evidence=data_url(make_jpeg(), "image/jpeg"))
        self.assertEqual((FinanceExpense.objects.count(), FinanceEvidence.objects.count()), (1, 1))

    def test_invalid_inputs_change_nothing(self):
        for change, fields in (({"amount": "0.00"}, {"amount": "invalid"}), ({"amount": "-5"}, {"amount": "invalid"}),
                               ({"amount": "1.005"}, {"amount": "invalid"}), ({"amount": 5}, {"amount": "invalid"}),
                               ({"amount": "1000000.01"}, {"amount": "too_large"}),
                               ({"category": "food"}, {"category": "invalid"}),
                               ({"description": "  "}, {"description": "required"}),
                               ({"description": "x" * 301}, {"description": "invalid"}),
                               ({"description": "a\u0000b"}, {"description": "invalid"}),
                               ({"expense_date": None}, {"expense_date": "required"}),
                               ({"expense_date": "2026-9-1"}, {"expense_date": "invalid"}),
                               ({"expense_date": "2026-09-02"}, {"expense_date": "future"}),
                               ({"expense_date": "2025-12-31"}, {"expense_date": "outside_period"}),
                               ({"evidence": "data:text/plain;base64,QQ=="}, {"evidence": "unsupported"})):
            with self.subTest(change=change), self.assertRaises(FinanceInvalid) as caught:
                self.record(**change)
            self.assertEqual(caught.exception.fields, fields)
        self.assertEqual(self.record(amount="1000000.00")["entry"]["amount"], "1000000.00")
        with self.assertRaises(FinanceInvalid):
            self.record(semester_id="1")
        with self.assertRaises(FinanceNotFound):
            self.record(semester_id=999999)
        self.assertEqual((FinanceExpense.objects.count(), FinanceEvidence.objects.count()), (1, 0))

    def test_period_states(self):
        f = self.f
        with self.assertRaises(FinanceConflict) as caught:
            self.record(semester_id=f.second_id)  # Draft: not started
        self.assertEqual(caught.exception.reason, "period_not_open")
        with f.admin_scope():
            deactivate(f.w.admin, f.semester_id)
        self.record(description="Deactivated period")
        with f.admin_scope():
            reactivate(f.w.admin, f.semester_id)
        f.close()
        self.record(description="Closed period")
        with f.admin_scope():
            close(f.w.admin, f.semester_id, archive=True)
        with self.assertRaises(FinanceConflict) as caught:
            self.record(description="Archived period", evidence=data_url(make_pdf()))
        self.assertEqual(caught.exception.reason, "period_archived")
        self.assertEqual(list(FinanceExpense.objects.order_by("pk").values_list("description", flat=True)),
                         ["Deactivated period", "Closed period"])
        self.assertFalse(FinanceEvidence.objects.exists())


class ExpenseAuthorizationTests(ExpenseTestCase):
    def test_only_an_eligible_treasurer_context_with_the_exact_codes_records(self):
        f = self.f
        for account, role, reason in ((f.advisor, "SSG Advisor", "access_denied"),
                                      (f.treasurer, "Student", "treasurer_context_required"),
                                      (f.w.admin, "Admin", "access_denied"), (f.w.student, "Student", "access_denied")):
            with self.subTest(account=account.school_id, role=role), self.assertRaises(FinanceDenied) as caught:
                self.record(account, role=role)
            self.assertEqual(caught.exception.reason, reason)
        deny = AccountPermission.objects.create(account=f.treasurer, permission=f.perms[access.EXPENSE_EVIDENCE_CODE],
                                                effect="Deny")
        with self.assertRaises(FinanceDenied):
            self.record(evidence=data_url(make_pdf()))
        self.assertEqual(self.record()["entry"]["evidence"], None)  # without evidence the attach code is not needed
        with f.scope(f.treasurer):
            page = ledger.list_entries(ledger.EXPENSE, actor=f.treasurer, semester_id=f.semester_id)
        self.assertEqual(page["recording"], {"status": "available", "can_attach_evidence": False})
        deny.delete()
        deny = AccountPermission.objects.create(account=f.treasurer, permission=f.perms[access.EXPENSE_CODE], effect="Deny")
        with self.assertRaises(FinanceDenied):
            self.record()
        deny.delete()
        with override_settings(WORKSPACE_FINANCE_EXPENSES_ENABLED=False), self.assertRaises(FinanceUnavailable):
            self.record()
        with override_settings(WORKSPACE_FINANCIAL_OVERVIEW_ENABLED=False), self.assertRaises(FinanceUnavailable):
            self.record()
        self.assertEqual(FinanceExpense.objects.count(), 1)

    def test_reads_need_the_ledger_code_and_evidence_is_never_public(self):
        f = self.f
        entry = self.record(evidence=data_url(make_png(), "image/png"))["entry"]
        evidence_id = entry["evidence"]["evidence_id"]
        with f.scope(f.treasurer2):  # any eligible Treasurer reads the school ledger
            data, file_type, _, name = ledger.evidence_file(actor=f.treasurer2, evidence_id=evidence_id)
            self.assertEqual((data, file_type, name), (make_png(), "png", f"{entry['reference']}-evidence.png"))
            self.assertEqual(ledger.entry_detail(ledger.EXPENSE, actor=f.treasurer2, entry_id=entry["entry_id"])["amount"],
                             "250.50")
        for account, role in ((f.advisor, "SSG Advisor"), (f.w.admin, "Admin"), (f.w.student, "Student"),
                              (f.treasurer, "Student")):
            with self.subTest(account=account.school_id, role=role), f.scope(account, role):
                with self.assertRaises(FinanceDenied):
                    ledger.evidence_file(actor=account, evidence_id=evidence_id)
                with self.assertRaises(FinanceDenied):
                    ledger.list_entries(ledger.EXPENSE, actor=account, semester_id=f.semester_id)
        deny = AccountPermission.objects.create(account=f.treasurer, permission=f.perms[access.LEDGER_CODE], effect="Deny")
        with f.scope(f.treasurer), self.assertRaises(FinanceDenied):
            ledger.evidence_file(actor=f.treasurer, evidence_id=evidence_id)
        deny.delete()
        with f.scope(f.treasurer), self.assertRaises(FinanceNotFound):
            ledger.evidence_file(actor=f.treasurer, evidence_id=evidence_id + 100)
        FinanceEvidence.objects.filter(pk=evidence_id).update(sha256="0" * 64)  # tampered evidence is never served
        with f.scope(f.treasurer), self.assertRaises(FinanceUnavailable):
            ledger.evidence_file(actor=f.treasurer, evidence_id=evidence_id)


class ExpenseReadTests(ExpenseTestCase):
    def test_list_search_filters_totals_and_overview(self):
        f = self.f
        first, _, _ = f.enroll_all()
        pay(f, f.treasurer, first, "300.00", "0001")
        self.record(description="Bond paper", amount="100.00", expense_date="2026-08-20")
        self.record(f.treasurer2, category="transportation", description="Jeepney fare", amount="45.25",
                    expense_date="2026-08-29")
        self.record(category="events", description="Acquaintance party sound system", amount="1500.00",
                    expense_date="2026-09-01")
        with f.scope(f.treasurer):
            page = ledger.list_entries(ledger.EXPENSE, actor=f.treasurer, semester_id=f.semester_id)
            dated = ledger.list_entries(ledger.EXPENSE, actor=f.treasurer, semester_id=f.semester_id,
                                        date_from="2026-08-25", date_to="2026-08-31")
            found = ledger.list_entries(ledger.EXPENSE, actor=f.treasurer, semester_id=f.semester_id, q="tomas")
            category = ledger.list_entries(ledger.EXPENSE, actor=f.treasurer, semester_id=f.semester_id, category="events")
            data = operations.overview(actor=f.treasurer, semester_id=f.semester_id)
            filtered = operations.overview(actor=f.treasurer, semester_id=f.semester_id, date_from="2026-08-25",
                                           date_to="2026-08-31")
        self.assertEqual([r["description"] for r in page["results"]],
                         ["Acquaintance party sound system", "Jeepney fare", "Bond paper"])
        self.assertEqual((page["total"], page["valid_count"], page["total_amount"]), (3, 3, "1645.25"))
        self.assertEqual(page["recording"], {"status": "available", "can_attach_evidence": True})
        self.assertEqual((dated["total"], dated["total_amount"]), (1, "45.25"))
        self.assertEqual([r["description"] for r in found["results"]], ["Jeepney fare"])
        self.assertEqual([r["category_label"] for r in category["results"]], ["Events and activities"])
        self.assertEqual(data["activity"]["expenses"], {"status": "available", "amount": "1645.25", "count": 3})
        self.assertEqual(filtered["activity"]["expenses"], {"status": "available", "amount": "45.25", "count": 1})
        self.assertEqual(data["activity"]["net_cash_inflow"], {"status": "unavailable", "amount": None,
                                                               "dependency": "FIN-05"})
        self.assertEqual((data["position"]["collected"], data["position"]["outstanding"]), ("300.00", "600.00"))
        with f.scope(f.advisor, "SSG Advisor"):
            monitor = operations.overview(actor=f.advisor, semester_id=f.semester_id)
        self.assertEqual(monitor["activity"]["expenses"]["amount"], "1645.25")
        with f.scope(f.treasurer):
            hints = access.capabilities(f.treasurer)
        self.assertEqual((hints["expenses"], hints["record_expense"]), (True, True))
        with override_settings(WORKSPACE_FINANCE_EXPENSES_ENABLED=False), f.scope(f.treasurer):
            off = operations.overview(actor=f.treasurer, semester_id=f.semester_id)
            self.assertNotIn("expenses", access.capabilities(f.treasurer))
        self.assertEqual(off["activity"]["expenses"], {"status": "unavailable", "amount": None, "dependency": "FIN-04"})
        for bad in ({"category": "food"}, {"date_from": "2026-09-02", "date_to": "2026-09-01"}, {"page": "0"}):
            with self.subTest(bad=bad), f.scope(f.treasurer), self.assertRaises(FinanceInvalid):
                ledger.list_entries(ledger.EXPENSE, actor=f.treasurer, semester_id=f.semester_id, **bad)

    def test_queries_do_not_grow_with_rows_and_never_load_evidence_bytes(self):
        f = self.f

        def measured():
            with f.scope(f.treasurer), CaptureQueriesContext(connection) as queries:
                page = ledger.list_entries(ledger.EXPENSE, actor=f.treasurer, semester_id=f.semester_id)
            self.assertFalse(any("`finance_evidence_files`.`content`" in q["sql"] for q in queries.captured_queries))
            return len(page["results"]), len(queries)

        for index in range(3):
            self.record(description=f"Item {index}", amount="1.00", evidence=data_url(make_jpeg(), "image/jpeg"))
        few, few_queries = measured()
        for index in range(3, 30):
            self.record(description=f"Item {index}", amount="1.00", evidence=data_url(make_jpeg(), "image/jpeg"))
        many, many_queries = measured()
        self.assertEqual((few, many), (3, 25))
        self.assertEqual(many_queries, few_queries)


class ExpenseHTTPTests(ExpenseTestCase):
    def client_as(self, account, role="Treasurer"):
        return client_for(account, self.f.w.roles[role])

    def body(self, **changes):
        return {"semester_id": self.f.semester_id, "category": "printing", "description": "Tarpaulin printing",
                "amount": "780.00", "expense_date": "2026-08-30", "idempotency_key": str(uuid.uuid4())} | changes

    def test_record_replay_reads_and_evidence_download(self):
        f = self.f
        client = self.client_as(f.treasurer)
        path = f"{ROOT}expenses/"
        large = make_pdf(padding=evidence.MAX_EVIDENCE_BYTES - 400)
        self.assertLessEqual(len(large), evidence.MAX_EVIDENCE_BYTES)
        body = self.body(evidence=data_url(large))
        self.assertEqual(post(client, path, body, csrf=False).status_code, 403)
        created = post(client, path, body)
        self.assertEqual(created.status_code, 201, created.content[:300])
        self.assertIn("no-store", created["Cache-Control"])
        replay = post(client, path, body)
        self.assertEqual((replay.status_code, replay.json()["replayed"]), (200, True))
        entry = created.json()["entry"]
        self.assertEqual(set(entry["evidence"]), {"evidence_id", "file_type", "content_type", "byte_size"})
        self.assertNotIn(base64.b64encode(large[:60]).decode()[:40], created.content.decode())  # never the bytes
        bad = post(client, path, self.body(amount="0", evidence=data_url(b"%PDF-1.4 /JS", "application/pdf")))
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.json()["error"]["codes"]["amount"], "invalid")
        future = post(client, path, self.body(expense_date="2026-12-01"))
        self.assertEqual(future.json()["error"]["fields"], {"expense_date": ["The expense date cannot be in the future."]})
        active = post(client, path, self.body(evidence=data_url(make_pdf(b"<< /S /JavaScript >>\n"))))
        self.assertIn("scripts", active.json()["error"]["fields"]["evidence"][0])
        for bad_body in ({**self.body(), "extra": 1}, {k: v for k, v in self.body().items() if k != "category"}, [], "x"):
            with self.subTest(bad=str(bad_body)[:40]):
                self.assertEqual(post(client, path, bad_body).status_code, 400)
        too_big = post(client, path, self.body(evidence="data:application/pdf;base64," + "A" * (evidence.MAX_ENCODED + 9000)))
        self.assertEqual(too_big.status_code, 400)
        self.assertEqual(FinanceExpense.objects.count(), 1)
        listed = client.get(f"{ROOT}expenses/semester/{f.semester_id}/", {"q": "tarpaulin", "category": "printing"})
        self.assertEqual((listed.status_code, listed.json()["total"]), (200, 1))
        self.assertEqual(client.get(f"{ROOT}expenses/{entry['entry_id']}/").json()["reference"], entry["reference"])
        # The browser asks for the evidence's own type (Accept: application/pdf); that must not be refused with 406.
        download = client.get(f"{ROOT}evidence/{entry['evidence']['evidence_id']}/", HTTP_ACCEPT="application/pdf")
        self.assertEqual((download.status_code, download["Content-Type"], download.content),
                         (200, "application/pdf", large))
        self.assertEqual(download["Content-Disposition"], f'attachment; filename="{entry["reference"]}-evidence.pdf"')
        for header, value in (("X-Content-Type-Options", "nosniff"), ("Cross-Origin-Resource-Policy", "same-origin"),
                              ("Cache-Control", "no-store")):
            self.assertEqual(download[header], value)
        self.assertIn("sandbox", download["Content-Security-Policy"])
        for other in (self.client_as(f.advisor, "SSG Advisor"), self.client_as(f.w.student, "Student"), Client()):
            with self.subTest(client=other):
                self.assertIn(other.get(f"{ROOT}evidence/{entry['evidence']['evidence_id']}/").status_code, (401, 403))
                self.assertIn(other.get(f"{ROOT}expenses/semester/{f.semester_id}/").status_code, (401, 403))
                self.assertIn(post(other, path, self.body()).status_code, (401, 403))
        self.assertEqual(client.get(path).status_code, 405)
        self.assertEqual(client.put(path, HTTP_X_CSRFTOKEN=TOKEN).status_code, 405)

    def test_switch_off_answers_503_and_session_hints(self):
        f = self.f
        client = self.client_as(f.treasurer)
        session = client.get("/api/v1/auth/session/").json()
        self.assertEqual((session["finance"]["expenses"], session["finance"]["record_expense"]), (True, True))
        with override_settings(WORKSPACE_FINANCE_EXPENSES_ENABLED=False):
            for path in (f"expenses/semester/{f.semester_id}/", "expenses/1/", "evidence/1/"):
                with self.subTest(path=path):
                    self.assertEqual(client.get(ROOT + path).status_code, 503)
            self.assertEqual(post(client, f"{ROOT}expenses/", {}).status_code, 503)
            self.assertNotIn("expenses", client.get("/api/v1/auth/session/").json()["finance"])


@override_settings(**EXPENSES)
class ExpenseConcurrencyTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        self.f = expense_world()
        for target in TODAY_PATCHES:
            today = patch(target, return_value=TODAY)
            today.start()
            self.addCleanup(today.stop)

    def test_identical_retries_post_once(self):
        f = self.f
        key = str(uuid.uuid4())
        barrier = Barrier(2)

        def run(account):
            try:
                with f.scope(account):
                    barrier.wait(timeout=10)
                    result = ledger.record_expense(actor=account, semester_id=f.semester_id, category="other",
                                                   description="Same confirmation", amount="10.00",
                                                   expense_date="2026-08-31", idempotency_key=key,
                                                   evidence=data_url(make_pdf()))
                return "replayed" if result["replayed"] else "recorded"
            except FinanceConflict as exc:
                return exc.reason
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run, [f.treasurer, f.treasurer], timeout=60))
        self.assertCountEqual(results, ["recorded", "replayed"])
        self.assertEqual((FinanceExpense.objects.count(), FinanceEvidence.objects.count()), (1, 1))


@override_settings(**EXPENSES)
class FinanceMigration0005Tests(TransactionTestCase):
    BASELINE = [("finance", "0004_cash_payments_receipts")]

    def setUp(self):
        cache.clear()
        self.addCleanup(migrate_latest)
        self.f = expense_world()

    def tables(self):
        return {row[0] for row in rows("SHOW TABLES")}

    def test_populated_upgrade_is_additive_and_rollback_is_guarded(self):
        f = self.f
        obligation = f.finish(f.w.student)
        with patch("apps.finance.operations.campus_today", return_value=TODAY):
            pay(f, f.treasurer, obligation, "100.00", "M-1")
        before = (rows("SELECT * FROM finance_fee_obligations ORDER BY obligation_id"),
                  rows("SELECT * FROM finance_fee_payments ORDER BY payment_id"))
        migrate(self.BASELINE)
        self.assertFalse({"finance_expenses", "finance_evidence_files"} & self.tables())
        migrate_latest()
        self.assertLessEqual({"finance_expenses", "finance_evidence_files"}, self.tables())
        self.assertEqual((rows("SELECT * FROM finance_fee_obligations ORDER BY obligation_id"),
                          rows("SELECT * FROM finance_fee_payments ORDER BY payment_id")), before)
        with patch("apps.finance.ledger.campus_today", return_value=TODAY), f.scope(f.treasurer):
            ledger.record_expense(actor=f.treasurer, semester_id=f.semester_id, category="other", description="Kept",
                                  amount="5.00", expense_date="2026-08-31", idempotency_key=str(uuid.uuid4()))
        with self.assertRaisesMessage(RuntimeError, "rollback refused"):
            migrate(self.BASELINE)
        self.assertLessEqual({"finance_expenses", "finance_evidence_files"}, self.tables())
        self.assertEqual(FinanceExpense.objects.count(), 1)


@override_settings(**EXPENSES)
class ExpenseReadinessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = expense_world()

    def test_check_passes_with_canonical_bindings_and_names_each_gap(self):
        self.assertEqual(activation_readiness.check("fin_expenses"), [])
        RolePermission.objects.filter(role=self.f.w.roles["Treasurer"],
                                      permission=self.f.perms[access.LEDGER_CODE]).delete()
        self.assertEqual(activation_readiness.check("fin_expenses"),
                         ["finance.ledger.read is not actively bound to Treasurer"])
