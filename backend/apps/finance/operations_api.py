"""WF-07 FIN-01 to FIN-07 Workspace session API under ``api/v1/finance/`` (all default-off).

Reuses the Workspace API conventions: direct Django session, explicit CSRF on POST, the bounded
duplicate-key-refusing JSON parser, no-store responses, fixed error codes and per-account throttles.
Authorization, validation and every financial value are decided by apps.finance.access and operations;
nothing submitted by the client (amount owed, balance, role, status or time) is trusted. FIN-03 payment, receipt
and transaction routes are closed unless WORKSPACE_FINANCE_PAYMENTS_ENABLED (and the FIN-02 switch) are on; the
client's ``expected_balance`` is only compared with the locked balance, never used as one. FIN-04 expense routes
are closed unless WORKSPACE_FINANCE_EXPENSES_ENABLED (and the FIN-01 switch) are on; their POST accepts one optional
evidence file as a base64 data URL through a separately bounded parser (``EvidenceJSONParser``). FIN-05 revenue routes
need WORKSPACE_FINANCE_REVENUE_ENABLED. FIN-06 reversal routes need WORKSPACE_FINANCE_CORRECTIONS_ENABLED and the
switch of the reversed ledger; the SSG Advisor's redacted transaction summaries need the corrections switch. A
corrected payment, expense or revenue entry is posted to the ordinary record route with ``corrects_reversal_id``.
FIN-07 ``my-fees/`` routes are the Student's own read-only view and need WORKSPACE_FINANCE_STUDENT_FEES_ENABLED (and
the FIN-03 switches).
"""

import json

from django.db import DatabaseError
from django.http import HttpResponse
from rest_framework import exceptions
from rest_framework.parsers import BaseParser
from rest_framework.response import Response

from apps.academic.api import AcademicPeriodAPI, _AccountThrottle, _error
from apps.accounts.session_auth import FileResponseNegotiation, WorkspaceSessionAPI

from . import access, corrections, evidence, ledger, operations, payments, reports, student_fees

FIELD_MESSAGES = {
    "collection_start_date": "Enter a valid collection start date within this school year and semester.",
    "expected_version": "Reload the collection settings and try again.",
    "date_from": "Enter a valid start date.",
    "date_to": "Enter a valid end date, on or after the start date, within 400 days.",
    "page": "Invalid page.",
    "q": "Search with up to 60 characters.",
    "section_id": "Choose a class section from the list.",
    "status": "Choose a payment status from the list.",
    "obligation_id": "Choose a student fee obligation from the list.",
    "amount": "Enter an amount greater than ₱0.00 with up to two decimal places.",
    "expected_balance": "Reload the student's balance and try again.",
    "receipt_number": "Enter the receipt code or number: up to 50 letters and digits, optionally separated by single "
                      "hyphens, slashes or periods.",
    "idempotency_key": "Reload the page and try again.",
    "sign_receipt": "Choose whether to sign this receipt.",
    "semester_id": "Choose an academic period from the list.",
    "category": "Choose a category from the list.",
    "description": "Enter a description of up to 300 characters.",
    "expense_date": "Enter the expense date.",
    "source": "Enter the source of up to 120 characters.",
    "revenue_date": "Enter the date received.",
    "evidence": "Use a PNG or JPEG image or a PDF document of at most 2 MB.",
    "reason": "Enter the reason for the reversal, up to 500 characters.",
    "payment_id": "Choose a payment from the list.",
    "entry_id": "Choose an entry from the list.",
    "corrects_reversal_id": "Reload the reversed transaction and try again.",
    "kind": "Choose payments, expenses or revenue.",
    "school_year_id": "Choose a school year from the list.",
    "course_id": "Choose a course from the list.",
    "student_id": "Choose a student from the search results.",
    "report": "This report has more than 1,500 records. Narrow the period, dates or filters.",
}
FIELD_CODE_MESSAGES = {
    ("amount", "exceeds_balance"): "The amount is more than the student's balance. Overpayment is not allowed.",
    ("receipt_number", "required"): "Enter the receipt code or number.",
    ("amount", "too_large"): "Enter an amount of at most ₱1,000,000.00.",
    ("description", "required"): "Enter a description.",
    ("expense_date", "required"): "Enter the expense date.",
    ("expense_date", "future"): "The expense date cannot be in the future.",
    ("expense_date", "outside_period"): "Use a date within this school year.",
    ("source", "required"): "Enter the source.",
    ("revenue_date", "required"): "Enter the date received.",
    ("revenue_date", "future"): "The date received cannot be in the future.",
    ("revenue_date", "outside_period"): "Use a date within this school year.",
    ("reason", "required"): "Enter the reason for the reversal.",
    ("evidence", "too_large"): "Use a file of at most 2 MB.",
    ("evidence", "unsupported"): "Use a PNG or JPEG image or a PDF document.",
    ("evidence", "corrupt"): "The file could not be read. Choose another file.",
    ("evidence", "dimensions"): "Images must be 16 to 10,000 pixels on each side and at most 40 megapixels.",
    ("school_year_id", "choose_one"): "Choose either a semester or a whole school year.",
    ("semester_id", "required"): "Choose a semester or a school year.",
    ("student_id", "required"): "Choose a student.",
    ("q", "required"): "Enter at least 2 characters.",
    ("category", "not_applicable"): "A category applies only to expenses.",
    ("course_id", "not_applicable"): "Course and section filters apply only to fee payments.",
    ("section_id", "not_applicable"): "Course and section filters apply only to fee payments.",
    ("kind", "not_applicable"): "This filter does not apply to this report.",
    ("status", "not_applicable"): "This filter does not apply to this report.",
    ("student_id", "not_applicable"): "This filter does not apply to this report.",
    ("evidence", "active_content"):"PDFs with scripts, attachments or automatic actions are not accepted. Save or "
                                    "scan the document as a plain PDF.",
}
CONFLICT_MESSAGES = {
    "stale_version": "The collection settings changed. Reload and try again.",
    "no_change": "The collection start date is unchanged.",
    "period_closed": "Closed semesters keep their collection settings. Outstanding fees remain collectible.",
    "period_archived": "Archived semesters are protected from ordinary changes. A controlled correction is required.",
    "state_changed": "The record changed. Reload and try again.",
    "collection_not_open": "Collection is not open for this semester.",
    "already_settled": "This fee is already fully paid.",
    "balance_changed": "The balance changed after you reviewed it. Review the current balance and try again.",
    "receipt_number_taken": "This receipt number has already been used. Enter a different one.",
    "idempotency_conflict": "This confirmation was already used for different details. Reload and try again.",
    "period_not_open": "This semester has not started. Choose an active, deactivated or closed semester.",
    "already_reversed": "This transaction has already been reversed.",
    "already_corrected": "A corrected entry has already been recorded for this reversal.",
}
DENIED = {
    "treasurer_context_required": "Switch to your Treasurer role to use financial management.",
    "advisor_context_required": "Switch to your SSG Advisor role to view financial monitoring.",
    "student_context_required": "Switch to your Student role to view your organizational fee.",
}


class EvidenceJSONParser(BaseParser):
    """Bounded, duplicate-key-refusing JSON for routes that accept one evidence data URL (about 2.8 MB encoded)."""
    media_type = "application/json"
    max_body = evidence.MAX_ENCODED + 8192

    def parse(self, stream, media_type=None, parser_context=None):
        raw = stream.read(self.max_body + 1) if stream is not None else b""
        if len(raw) > self.max_body:
            raise exceptions.ParseError("Request body is too large.")

        def pairs(items):
            result = {}
            for key, value in items:
                if key in result:
                    raise ValueError("Duplicate JSON key")
                result[key] = value
            return result

        def constant(value):
            raise ValueError("Invalid JSON constant")

        try:
            return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise exceptions.ParseError("Provide a valid JSON object.") from exc


class ReadThrottle(_AccountThrottle):
    scope = "workspace_finance_ops_read"
    rate = "180/min"


class WriteThrottle(_AccountThrottle):
    scope = "workspace_finance_ops_write"
    rate = "40/min"


class FinanceOperationsAPI(AcademicPeriodAPI):
    gate = staticmethod(access.overview_enabled)

    def initial(self, request, *args, **kwargs):
        if not self.gate():
            raise access.FinanceUnavailable()
        WorkspaceSessionAPI.initial(self, request, *args, **kwargs)  # skip the academic-period gate; keep CSRF

    def get_throttles(self):
        return [WriteThrottle()] if self.request.method == "POST" else [ReadThrottle()]

    def handle_exception(self, exc):
        if isinstance(exc, (access.FinanceUnavailable, DatabaseError)):
            return _error("finance_unavailable", "Financial management is unavailable.", 503)
        if isinstance(exc, access.FinanceDenied):
            return _error("access_denied", DENIED.get(exc.reason, "You cannot use this financial feature."), 403,
                          reason=exc.reason)
        if isinstance(exc, access.FinanceNotFound):
            return _error("not_found", "The requested financial record is unavailable.", 404)
        if isinstance(exc, access.FinanceInvalid):
            fields = {name: [FIELD_CODE_MESSAGES.get((name, code)) or FIELD_MESSAGES.get(name, "Check this value.")]
                      for name, code in exc.fields.items()}
            # ``reason``: the first refusal as one fixed "field_code" token (the shared client keeps only reasons).
            first = next(((name, code) for name, code in exc.fields.items() if name in FIELD_MESSAGES), None)
            return _error("invalid_request", "Check the submitted financial details.", 400, fields=fields,
                          codes={name: code for name, code in exc.fields.items() if name in FIELD_MESSAGES},
                          reason=f"{first[0]}_{first[1]}"[:40] if first else "invalid")
        if isinstance(exc, access.FinanceConflict):
            return _error("finance_conflict", CONFLICT_MESSAGES[exc.reason], 409, reason=exc.reason, **exc.details)
        if isinstance(exc, (exceptions.ValidationError, exceptions.ParseError)):
            return _error("invalid_request", "Check the submitted financial details.", 400)
        return super().handle_exception(exc)

    @staticmethod
    def query(request, *fields):
        params = request.query_params
        if set(params) - set(fields) or any(len(values) != 1 for _, values in params.lists()):
            raise exceptions.ValidationError("Unsupported query fields.")
        return {name: params.get(name) for name in fields}


class AnyFinanceAPI(FinanceOperationsAPI):
    gate = staticmethod(lambda: access.overview_enabled() or access.students_enabled())


class StudentsAPI(FinanceOperationsAPI):
    gate = staticmethod(access.students_enabled)


class Periods(AnyFinanceAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        self.query(request)
        return Response(operations.periods(actor=self.actor(request)))


class Overview(FinanceOperationsAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, semester_id):
        q = self.query(request, "date_from", "date_to")
        return Response(operations.overview(actor=self.actor(request), semester_id=semester_id, **q))


class CollectionSettings(FinanceOperationsAPI):
    http_method_names = ["post", "options"]

    def post(self, request, semester_id):
        self.query(request)
        body = self.body(request, frozenset({"collection_start_date", "expected_version"}))
        return Response(operations.update_collection_settings(actor=self.actor(request), semester_id=semester_id,
                                                              **body))


class EnrolledStudents(StudentsAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, semester_id):
        q = self.query(request, "q", "section_id", "status", "page")
        return Response(operations.enrolled_students(actor=self.actor(request), semester_id=semester_id, **q))


class ObligationDetail(StudentsAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, obligation_id):
        self.query(request)
        return Response(operations.obligation_detail(actor=self.actor(request), obligation_id=obligation_id))


class PaymentsAPI(FinanceOperationsAPI):
    gate = staticmethod(access.payments_enabled)


class RecordPayment(PaymentsAPI):
    """FIN-03: one confirmed cash payment and its receipt. Replays return the original (200, replayed: true)."""
    http_method_names = ["post", "options"]

    def post(self, request):
        self.query(request)
        fields = frozenset({"obligation_id", "amount", "receipt_number", "expected_balance", "idempotency_key",
                            "sign_receipt"})
        body = self.body(request, fields | {"corrects_reversal_id"}, fields)  # FIN-06 correction link is optional
        result = payments.record_cash_payment(actor=self.actor(request), **body)
        return Response(result, status=200 if result["replayed"] else 201)


class Transactions(PaymentsAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, semester_id):
        q = self.query(request, "q", "date_from", "date_to", "page")
        return Response(payments.transactions(actor=self.actor(request), semester_id=semester_id, **q))


class ReceiptDetail(PaymentsAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, receipt_id):
        self.query(request)
        return Response(payments.receipt_detail(actor=self.actor(request), receipt_id=receipt_id))


class ReceiptSignature(PaymentsAPI):
    """The exact signature version stored with one receipt (private PNG; authorized reads only)."""
    http_method_names = ["get", "head", "options"]
    content_negotiation_class = FileResponseNegotiation

    def get(self, request, receipt_id):
        self.query(request)
        return _signature_response(*payments.receipt_signature(actor=self.actor(request), receipt_id=receipt_id))


def _signature_response(data, digest):
    response = HttpResponse(data, content_type="image/png")
    response["Content-Disposition"] = "inline"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response["Cross-Origin-Resource-Policy"] = "same-origin"
    response["Cache-Control"] = "no-store"
    response["ETag"] = f'"{digest}"'
    return response


def _file_response(data, content_type, digest, filename):
    response = HttpResponse(data, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response["Cross-Origin-Resource-Policy"] = "same-origin"
    response["Cache-Control"] = "no-store"
    response["ETag"] = f'"{digest}"'
    return response


class ExpensesAPI(FinanceOperationsAPI):
    gate = staticmethod(access.expenses_enabled)


class RecordExpense(ExpensesAPI):
    """FIN-04: one confirmed expense (optional evidence). Replays return the original (200, replayed: true)."""
    http_method_names = ["post", "options"]
    parser_classes = [EvidenceJSONParser]
    FIELDS = frozenset({"semester_id", "category", "description", "amount", "expense_date", "idempotency_key"})

    def post(self, request):
        self.query(request)
        body = self.body(request, self.FIELDS | {"evidence", "corrects_reversal_id"}, self.FIELDS)
        result = ledger.record_expense(actor=self.actor(request), **body)
        return Response(result, status=200 if result["replayed"] else 201)


class ExpenseList(ExpensesAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, semester_id):
        q = self.query(request, "q", "category", "date_from", "date_to", "page")
        return Response(ledger.list_entries(ledger.EXPENSE, actor=self.actor(request), semester_id=semester_id, **q))


class ExpenseDetail(ExpensesAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, entry_id):
        self.query(request)
        return Response(ledger.entry_detail(ledger.EXPENSE, actor=self.actor(request), entry_id=entry_id))


class RevenueAPI(FinanceOperationsAPI):
    gate = staticmethod(access.revenue_enabled)


class RecordRevenue(RevenueAPI):
    """FIN-05: one confirmed other-revenue entry (optional evidence). Replays return the original (200)."""
    http_method_names = ["post", "options"]
    parser_classes = [EvidenceJSONParser]
    FIELDS = frozenset({"semester_id", "source", "description", "amount", "revenue_date", "idempotency_key"})

    def post(self, request):
        self.query(request)
        body = self.body(request, self.FIELDS | {"evidence", "corrects_reversal_id"}, self.FIELDS)
        result = ledger.record_revenue(actor=self.actor(request), **body)
        return Response(result, status=200 if result["replayed"] else 201)


class RevenueList(RevenueAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, semester_id):
        q = self.query(request, "q", "date_from", "date_to", "page")
        return Response(ledger.list_entries(ledger.REVENUE, actor=self.actor(request), semester_id=semester_id, **q))


class RevenueDetail(RevenueAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, entry_id):
        self.query(request)
        return Response(ledger.entry_detail(ledger.REVENUE, actor=self.actor(request), entry_id=entry_id))


class EvidenceFile(FinanceOperationsAPI):
    """The private evidence file of one expense or revenue entry (authorized Treasurer ledger reads only)."""
    http_method_names = ["get", "head", "options"]
    content_negotiation_class = FileResponseNegotiation
    gate = staticmethod(lambda: any(kind.gate() for kind in ledger.KINDS.values()))

    def get(self, request, evidence_id):
        self.query(request)
        data, file_type, digest, filename = ledger.evidence_file(actor=self.actor(request), evidence_id=evidence_id)
        return _file_response(data, evidence.CONTENT_TYPES[file_type], digest, filename)


# ---- FIN-06 corrections ----------------------------------------------------------------------------------

REVERSAL_FIELDS = frozenset({"reason", "idempotency_key"})


class ReversePayment(FinanceOperationsAPI):
    """FIN-06: reverse one posted cash payment (reason required). Replays return the original (200, replayed: true)."""
    http_method_names = ["post", "options"]
    gate = staticmethod(access.payment_corrections_enabled)

    def post(self, request, payment_id):
        self.query(request)
        body = self.body(request, REVERSAL_FIELDS)
        result = corrections.reverse_payment(actor=self.actor(request), payment_id=payment_id, **body)
        return Response(result, status=200 if result["replayed"] else 201)


class ReverseExpense(FinanceOperationsAPI):
    http_method_names = ["post", "options"]
    gate = staticmethod(access.expense_corrections_enabled)

    def post(self, request, entry_id):
        self.query(request)
        body = self.body(request, REVERSAL_FIELDS)
        result = corrections.reverse_expense(actor=self.actor(request), entry_id=entry_id, **body)
        return Response(result, status=200 if result["replayed"] else 201)


class ReverseRevenue(FinanceOperationsAPI):
    http_method_names = ["post", "options"]
    gate = staticmethod(access.revenue_corrections_enabled)

    def post(self, request, entry_id):
        self.query(request)
        body = self.body(request, REVERSAL_FIELDS)
        result = corrections.reverse_revenue(actor=self.actor(request), entry_id=entry_id, **body)
        return Response(result, status=200 if result["replayed"] else 201)


class MonitorTransactions(FinanceOperationsAPI):
    """FIN-06: the SSG Advisor's read-only, redacted transaction summaries (no student, receipt or evidence data)."""
    http_method_names = ["get", "head", "options"]
    gate = staticmethod(access.corrections_enabled)

    def get(self, request, semester_id):
        q = self.query(request, "kind", "date_from", "date_to", "page")
        return Response(corrections.monitor_transactions(actor=self.actor(request), semester_id=semester_id, **q))


class StudentFeesAPI(FinanceOperationsAPI):
    """FIN-07: the Student's own organizational fee (read only; selected Student context)."""
    gate = staticmethod(access.student_fees_enabled)
    http_method_names = ["get", "head", "options"]


class MyFees(StudentFeesAPI):
    def get(self, request):
        self.query(request)
        return Response(student_fees.my_fees(actor=self.actor(request)))


class MyReceipt(StudentFeesAPI):
    def get(self, request, receipt_id):
        self.query(request)
        return Response(student_fees.my_receipt(actor=self.actor(request), receipt_id=receipt_id))


class MyReceiptSignature(StudentFeesAPI):
    """The exact signature version stored with one own receipt (private PNG)."""
    content_negotiation_class = FileResponseNegotiation

    def get(self, request, receipt_id):
        self.query(request)
        return _signature_response(*student_fees.my_receipt_signature(actor=self.actor(request), receipt_id=receipt_id))


# ---- FIN-08 financial reports ----------------------------------------------------------------------------

class ReportThrottle(_AccountThrottle):
    """Report generation reads whole ledgers: a separate, lower per-account rate."""
    scope = "workspace_finance_reports"
    rate = "30/min"


class ReportsAPI(FinanceOperationsAPI):
    """FIN-08: read-only reports (WORKSPACE_FINANCE_REPORTS_ENABLED and every FIN-01 to FIN-06 switch)."""
    gate = staticmethod(access.reports_enabled)
    http_method_names = ["get", "head", "options"]


class ReportOptions(ReportsAPI):
    def get(self, request):
        q = self.query(request, "semester_id", "school_year_id")
        return Response(reports.options(actor=self.actor(request), **q))


class ReportStudents(ReportsAPI):
    def get(self, request):
        q = self.query(request, "q")
        return Response(reports.students(actor=self.actor(request), **q))


class Report(ReportsAPI):
    """One generated report (never persisted). The client renders its preview, PDF and print copy from this response;
    a download re-requests it and compares ``fingerprint``."""

    def get_throttles(self):
        return [ReportThrottle()]

    def get(self, request, report_type):
        q = self.query(request, *reports.QUERY_FIELDS)
        return Response(reports.generate(actor=self.actor(request), report_type=report_type, **q))
