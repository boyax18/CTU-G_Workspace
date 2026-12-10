"""WF-07 FIN-01 to FIN-07 authorization (Hybrid Dynamic Access Control v2.7; no new permission or binding).

Reused exact catalogue codes (canonical v2.7 default bindings in brackets):

* ``finance.summary.read`` [Treasurer, Admin]          - FIN-01 overview aggregates (Treasurer responsibility).
* ``finance.monitoring.overview.read`` [SSG Advisor]   - FIN-01 read-only monitoring aggregates.
* ``finance.payments.record`` [Treasurer]              - FIN-01 collection start adjustment (the collection
                                                         responsibility) and FIN-03 cash payments.
* ``finance.receipts.issue`` [Treasurer]               - FIN-03: every payment issues its receipt in the same
                                                         transaction, so recording requires both codes.
* ``finance.payments.read`` [Treasurer]                - FIN-02 enrolled students and fee obligation detail;
                                                         FIN-03 payment history, transactions and receipts.
* ``finance.expenses.record`` [Treasurer]              - FIN-04 record an expense (no routine approval).
* ``finance.expense_images.attach`` [Treasurer]        - FIN-04: an expense recorded WITH supporting evidence needs
                                                         this code as well (a Deny of either refuses).
* ``finance.funds.record`` [Treasurer]                 - FIN-05 record other revenue ("attributable non-fee funds"),
                                                         with or without supporting evidence (no routine approval).
* ``finance.ledger.read`` [Treasurer]                  - FIN-04/05 expense and revenue lists, details and evidence
                                                         files.
* FIN-06 reversals reuse the recording responsibility of the original: payments ``finance.payments.record``, expenses
  ``finance.expenses.record``, other revenue ``finance.funds.record`` (no new code, no routine approval).
* ``finance.monitoring.transactions.read`` [SSG Advisor] - FIN-06 read-only redacted transaction summaries (no
                                                         student identity, receipts, evidence or mutation).
* ``finance.payments.self.read`` [Student]             - FIN-07 the Student's own obligations and payment history.
* ``finance.receipts.self.read`` [Student]             - FIN-07 the Student's own receipts and their stored signature.
                                                         Ownership is decided by the server (another account's record
                                                         is reported exactly like an unknown one).
* ``reports.financial.generate`` [Treasurer]           - FIN-08 generate a financial report, together with the read
                                                         code of its records (``REPORT_TREASURER_CODES``).
* ``reports.monitoring.financial.read`` [SSG Advisor]  - FIN-08 read-only aggregate and redacted reports, together
                                                         with the Advisor's monitoring code (``REPORT_ADVISOR_CODES``);
                                                         no Student payment history.
  ``reports.financial.export`` and ``reports.financial.finalize`` stay unbound and unused: reports are generated on
  request, never finalized, and the PDF is the client rendering of the authorized report.

Every call, fresh: the operation's default-off switch; the protected executor off; a persisted, active,
Approved, non-framework account; an ELIGIBLE role (Treasurer, SSG Advisor for monitoring, Student for FIN-07),
taken from ``available_roles`` so a Treasurer or Advisor assignment counts only with its verified appointment
provenance when the v2.7 ordinary-role runtime is enforced; when role context is enforced, the SELECTED context
must be that role (a Student, Instructor or Admin context of the same account never reaches these operations);
active academic and finance services; and every exact effective permission (account-specific Deny wins).
Admin keeps its canonical ``finance.summary.read`` binding for later monitoring and reports; it does not open
these Treasurer operations. Frontend visibility is never authority.

Mutations call ``lock_and_authorize`` inside one durable MySQL transaction: academic, clearance and finance
service rows (service_id order), the permission rows (permission_id order) and the actor's account row are
locked before re-authorizing, matching the academic and onboarding lock order.
"""

from dataclasses import dataclass

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, DatabaseError, transaction

from apps.academic import services as academic
from apps.academic.student_access import lock_shared_services
from apps.access_control.models import Permission, Service
from apps.access_control.services import has_permission
from apps.accounts.active_role_context import allowed_role_ids, available_roles, context_enabled, selected_scope
from apps.accounts.models import Account

DB = DEFAULT_DB_ALIAS
TREASURER, ADVISOR, STUDENT = "Treasurer", "SSG Advisor", "Student"
SUMMARY_CODE = "finance.summary.read"
MONITOR_CODE = "finance.monitoring.overview.read"
RECORD_CODE = "finance.payments.record"
READ_CODE = "finance.payments.read"
OVERVIEW_GATE = "WORKSPACE_FINANCIAL_OVERVIEW_ENABLED"
STUDENTS_GATE = "WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED"
PAYMENTS_GATE = "WORKSPACE_FINANCE_PAYMENTS_ENABLED"
ISSUE_CODE = "finance.receipts.issue"
EXPENSES_GATE = "WORKSPACE_FINANCE_EXPENSES_ENABLED"
EXPENSE_CODE = "finance.expenses.record"
EXPENSE_EVIDENCE_CODE = "finance.expense_images.attach"
LEDGER_CODE = "finance.ledger.read"
REVENUE_GATE = "WORKSPACE_FINANCE_REVENUE_ENABLED"
REVENUE_CODE = "finance.funds.record"
CORRECTIONS_GATE = "WORKSPACE_FINANCE_CORRECTIONS_ENABLED"
MONITOR_TRANSACTIONS_CODE = "finance.monitoring.transactions.read"
STUDENT_FEES_GATE = "WORKSPACE_FINANCE_STUDENT_FEES_ENABLED"
SELF_PAYMENTS_CODE = "finance.payments.self.read"
SELF_RECEIPTS_CODE = "finance.receipts.self.read"
REPORTS_GATE = "WORKSPACE_FINANCE_REPORTS_ENABLED"
REPORT_GENERATE_CODE = "reports.financial.generate"
REPORT_MONITOR_CODE = "reports.monitoring.financial.read"
REPORT_SERVICES = ("academic", "finance", "reports")  # the report codes belong to the reports service
# FIN-08: the read codes of each report's underlying records (a Deny of any refuses that report).
REPORT_TREASURER_CODES = {
    "collection": (READ_CODE,), "student_history": (READ_CODE,), "expenses": (LEDGER_CODE,),
    "revenue": (LEDGER_CODE,), "transactions": (READ_CODE, LEDGER_CODE), "summary": (SUMMARY_CODE,),
}
REPORT_ADVISOR_CODES = {
    "collection": (MONITOR_CODE,), "summary": (MONITOR_CODE,), "expenses": (MONITOR_TRANSACTIONS_CODE,),
    "revenue": (MONITOR_TRANSACTIONS_CODE,), "transactions": (MONITOR_TRANSACTIONS_CODE,),
}
TREASURER_MODE, MONITOR_MODE, OWNER_MODE = "treasurer", "monitor", "owner"
CONTEXT_REASONS = {TREASURER: "treasurer_context_required", ADVISOR: "advisor_context_required",
                   STUDENT: "student_context_required"}
MODES = {TREASURER: TREASURER_MODE, ADVISOR: MONITOR_MODE, STUDENT: OWNER_MODE}


class FinanceUnavailable(Exception):
    """Switch off, protected executor enabled, services or permission rows unavailable (503)."""


class FinanceDenied(Exception):
    REASONS = frozenset({"access_denied", "treasurer_context_required", "advisor_context_required",
                         "student_context_required"})

    def __init__(self, reason="access_denied"):
        self.reason = reason if reason in self.REASONS else "access_denied"
        super().__init__("This financial operation is not permitted.")


class FinanceNotFound(Exception):
    """Unknown semester or obligation (404)."""


class FinanceInvalid(Exception):
    def __init__(self, fields):
        self.fields = dict(fields)
        super().__init__("Check the submitted financial details.")


class FinanceConflict(Exception):
    REASONS = frozenset({"stale_version", "no_change", "period_closed", "period_archived", "state_changed",
                         "collection_not_open", "already_settled", "balance_changed", "receipt_number_taken",
                         "idempotency_conflict", "period_not_open", "already_reversed", "already_corrected"})

    def __init__(self, reason, **details):
        self.reason = reason if reason in self.REASONS else "state_changed"
        self.details = details
        super().__init__("The financial operation could not be completed.")


def _flag(name):
    return getattr(settings, name, False) is True


def overview_enabled():
    return _flag(OVERVIEW_GATE)


def students_enabled():
    return _flag(STUDENTS_GATE)


def payments_enabled():
    """FIN-03 lives inside the FIN-02 student list, so it needs that switch as well as its own."""
    return _flag(PAYMENTS_GATE) and students_enabled()


def expenses_enabled():
    """FIN-04 uses the FIN-01 period picker and overview, so it needs that switch as well as its own."""
    return _flag(EXPENSES_GATE) and overview_enabled()


def revenue_enabled():
    """FIN-05 uses the FIN-01 period picker and overview, so it needs that switch as well as its own."""
    return _flag(REVENUE_GATE) and overview_enabled()


def corrections_enabled():
    """FIN-06 reversals and the Advisor's redacted summaries; each reversal kind also needs its ledger's switch."""
    return _flag(CORRECTIONS_GATE) and overview_enabled()


def payment_corrections_enabled():
    return corrections_enabled() and payments_enabled()


def expense_corrections_enabled():
    return corrections_enabled() and expenses_enabled()


def revenue_corrections_enabled():
    return corrections_enabled() and revenue_enabled()


def student_fees_enabled():
    """FIN-07 shows FIN-03 payments and receipts, so it needs that switch (and FIN-02's) as well as its own."""
    return _flag(STUDENT_FEES_GATE) and payments_enabled()


def reports_enabled():
    """FIN-08 reports read every FIN-01 to FIN-06 ledger, so they need all of those switches as well as their own."""
    return (_flag(REPORTS_GATE) and overview_enabled() and payments_enabled() and expenses_enabled()
            and revenue_enabled() and corrections_enabled())


@dataclass(frozen=True)
class FinanceAuthorization:
    account: Account
    acting_role_id: int | None
    mode: str


def _eligible_role_ids(account_id, role_name):
    return frozenset(r["role_id"] for r in available_roles(account_id) if r["role_name"] == role_name)


def _account(actor):
    if (not isinstance(actor, Account) or actor._state.adding or actor._state.db != DB
            or type(actor.pk) is not int or not 1 <= actor.pk <= academic.MAX_ID):
        raise FinanceDenied()
    account = Account.objects.using(DB).filter(pk=actor.pk).first()
    if (account is None or account.is_staff or account.is_superuser or not account.is_active
            or account.request_status != "Approved"):
        raise FinanceDenied()
    return account


def authorize(actor, codes, *, role_name=TREASURER, gate=overview_enabled, services=("academic", "finance")):
    if not gate():
        raise FinanceUnavailable("This financial feature is not activated.")
    if academic._executor_enabled():
        raise FinanceUnavailable("The protected writer has no financial operation.")
    account = _account(actor)
    role_ids = _eligible_role_ids(account.pk, role_name)
    if not role_ids:
        raise FinanceDenied()
    acting = None
    if context_enabled():
        scope = selected_scope()
        if (scope is None or scope.account_id != account.pk or scope.role_id is None
                or not allowed_role_ids(account.pk, scope.role_id) & role_ids):
            raise FinanceDenied(CONTEXT_REASONS[role_name])
        acting = scope.role_id
    active = set(Service.objects.using(DB).filter(service_code__in=services, is_active=True)
                 .values_list("service_code", flat=True))
    if active != set(services):
        raise FinanceUnavailable("The academic and finance services must be active.")
    for code in codes:
        if not has_permission(account, code):
            raise FinanceDenied()
    return FinanceAuthorization(account, acting, MODES[role_name])


def authorize_overview(actor):
    """Treasurer aggregates (finance.summary.read) or SSG Advisor read-only monitoring."""
    try:
        return authorize(actor, (SUMMARY_CODE,))
    except FinanceDenied as treasurer_refusal:
        try:
            return authorize(actor, (MONITOR_CODE,), role_name=ADVISOR)
        except FinanceDenied as advisor_refusal:
            # An appointed Advisor in another context is told to switch to the Advisor context.
            specific = advisor_refusal if (treasurer_refusal.reason == "access_denied"
                                           and advisor_refusal.reason == "advisor_context_required") else treasurer_refusal
            raise specific from None


def authorize_settings(actor):
    return authorize(actor, (SUMMARY_CODE, RECORD_CODE))


def authorize_students(actor):
    return authorize(actor, (READ_CODE,), gate=students_enabled)


def authorize_record(actor):
    """FIN-03: record a cash payment and issue its receipt (both codes; a Deny of either refuses)."""
    return authorize(actor, (RECORD_CODE, ISSUE_CODE), gate=payments_enabled)


def authorize_payment_reads(actor):
    """FIN-03: payment history, organizational fee transactions and receipts (Treasurer)."""
    return authorize(actor, (READ_CODE,), gate=payments_enabled)


def expense_record_codes(evidence):
    return (EXPENSE_CODE, EXPENSE_EVIDENCE_CODE) if evidence else (EXPENSE_CODE,)


def authorize_expense_record(actor, *, evidence=False):
    """FIN-04: record an expense; with supporting evidence also ``finance.expense_images.attach``."""
    return authorize(actor, expense_record_codes(evidence), gate=expenses_enabled)


def revenue_record_codes(evidence):
    """FIN-05: the catalogue has no separate revenue-evidence code; ``finance.funds.record`` covers the entry and
    its supporting evidence."""
    return (REVENUE_CODE,)


def authorize_revenue_record(actor):
    return authorize(actor, revenue_record_codes(False), gate=revenue_enabled)


def authorize_payment_reversal(actor):
    """FIN-06: reverse a posted cash payment (the collection responsibility, ``finance.payments.record``)."""
    return authorize(actor, (RECORD_CODE,), gate=payment_corrections_enabled)


def authorize_monitor_transactions(actor):
    """FIN-06: the SSG Advisor's read-only redacted transaction summaries (appointment period scope)."""
    return authorize(actor, (MONITOR_TRANSACTIONS_CODE,), role_name=ADVISOR, gate=corrections_enabled)


def authorize_own_fees(actor):
    """FIN-07: the Student's own obligations and payment history (selected Student context)."""
    return authorize(actor, (SELF_PAYMENTS_CODE,), role_name=STUDENT, gate=student_fees_enabled)


def authorize_own_receipts(actor):
    """FIN-07: the Student's own receipts and the signature stored with each (selected Student context)."""
    return authorize(actor, (SELF_RECEIPTS_CODE,), role_name=STUDENT, gate=student_fees_enabled)


def authorize_ledger_reads(actor, gate):
    """FIN-04/05: Treasurer expense and revenue lists, details and evidence files (``finance.ledger.read``)."""
    return authorize(actor, (LEDGER_CODE,), gate=gate)


def authorize_report(actor, report_type):
    """FIN-08: a Treasurer report (generate + record read codes) or an SSG Advisor monitoring report (read only)."""
    try:
        return authorize(actor, (REPORT_GENERATE_CODE, *REPORT_TREASURER_CODES[report_type]), gate=reports_enabled,
                         services=REPORT_SERVICES)
    except FinanceDenied as treasurer_refusal:
        advisor_codes = REPORT_ADVISOR_CODES.get(report_type)
        if advisor_codes is None:
            raise
        try:
            return authorize(actor, (REPORT_MONITOR_CODE, *advisor_codes), role_name=ADVISOR, gate=reports_enabled,
                             services=REPORT_SERVICES)
        except FinanceDenied as advisor_refusal:
            specific = advisor_refusal if (treasurer_refusal.reason == "access_denied"
                                           and advisor_refusal.reason == "advisor_context_required") else treasurer_refusal
            raise specific from None


def allowed_report_types(actor):
    """The FIN-08 report types this actor may generate now (a display hint; each request authorizes again)."""
    allowed = []
    for report_type in REPORT_TREASURER_CODES:
        try:
            authorize_report(actor, report_type)
        except (FinanceDenied, FinanceUnavailable, DatabaseError):
            continue
        allowed.append(report_type)
    return allowed


def lock_and_authorize(actor, codes, gate):
    connection = transaction.get_connection(DB)
    if connection.vendor != "mysql" or not connection.in_atomic_block:
        raise FinanceUnavailable("Financial writes require a primary MySQL transaction.")
    try:
        lock_shared_services()
    except academic.AcademicPeriodUnavailable as exc:
        raise FinanceUnavailable(str(exc)) from exc
    rows = list(Permission.objects.using(DB).select_for_update().filter(permission_code__in=codes)
                .order_by("permission_id"))
    if len(rows) != len(set(codes)):
        raise FinanceUnavailable("Financial authority is not provisioned.")
    list(Account.objects.using(DB).select_for_update().filter(pk=getattr(actor, "pk", None)))
    return authorize(actor, codes, gate=gate)


def capabilities(account):
    """Point-in-time navigation hints for the session payload; every API call authorizes again."""
    def allowed(check):
        try:
            check(account)
        except (FinanceDenied, FinanceUnavailable, DatabaseError):
            return False
        return True

    if not (overview_enabled() or students_enabled()):
        return {}
    overview = overview_enabled() and allowed(authorize_overview)
    students = students_enabled() and allowed(authorize_students)
    result = {
        "overview": overview,
        "collection_settings": overview and allowed(authorize_settings),
        "enrolled_students": students,
    }
    if payments_enabled():  # FIN-03 hints appear only with its switch, so the FIN-01/02 payload is unchanged
        result["transactions"] = allowed(authorize_payment_reads)
        result["record_payment"] = students and allowed(authorize_record)
    if expenses_enabled():  # FIN-04 hints appear only with its switch
        result["expenses"] = allowed(lambda a: authorize_ledger_reads(a, expenses_enabled))
        result["record_expense"] = result["expenses"] and allowed(authorize_expense_record)
    if revenue_enabled():  # FIN-05 hints appear only with its switch
        result["revenue"] = allowed(lambda a: authorize_ledger_reads(a, revenue_enabled))
        result["record_revenue"] = result["revenue"] and allowed(authorize_revenue_record)
    if corrections_enabled():  # FIN-06 hint: the Advisor's read-only transaction summaries
        result["monitor_transactions"] = allowed(authorize_monitor_transactions)
    if student_fees_enabled():  # FIN-07 hints: the Student's own organizational fee and receipts
        result["my_fees"] = allowed(authorize_own_fees)
        result["my_receipts"] = result["my_fees"] and allowed(authorize_own_receipts)
    if reports_enabled():  # FIN-08 hint: any report type this account may generate
        result["reports"] = bool(allowed_report_types(account))
    return result if any(result.values()) else {}
