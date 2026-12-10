"""WF-06 Phase 3 (CL-03 to CL-08) authorization: Hybrid Dynamic Access Control v2.7, no new permission code.

Reused exact catalogue codes (canonical v2.7 default bindings in brackets):

* ``clearance.requests.self.read`` [Student]            - CL-03 My clearance, its history and the completed document.
* ``clearance.requests.self.submit`` [Student]          - CL-05 Request clearance and resubmission; CL-04 also requires
                                                          it, in the Student's own role scope, before the Student's
                                                          consented signature is applied automatically.
* ``clearance.requests.assigned.read`` [Admin, Instructor, Treasurer] - CL-06 review queues, details and history.
* ``clearance.subject_requests.sign`` [Instructor]      - CL-06 subject decisions.
* ``clearance.organization_requests.sign`` [Admin, Instructor, Treasurer] - CL-06/07 Computer Lab In-charge,
                                                          Organization Adviser, Class Adviser and Department Chairperson
                                                          decisions; CL-04 requires it, in the Treasurer's own role
                                                          scope, before a consented Treasurer signature is applied.
* ``clearance.signatures.self.manage`` [Admin, Instructor, Treasurer; Student] - signature management and the CL-04
                                                          consent grant and revocation (with the purpose's own code).
                                                          The Student binding is the owner-approved canonical default
                                                          binding (canonical_default_bindings.json, 10 Dec 2026): the
                                                          pinned v2.7 catalogue is unchanged, and a Student manages
                                                          only their own signature and Student-purpose consent, in the
                                                          selected Student context, with Explicit Deny precedence.
* ``clearance.progress.read`` [Admin]                   - CL-08 monitoring (read only; no signing authority and no
                                                          signature images).

Every call, fresh: the operation's default-off switch; the protected executor off; a persisted, active, Approved,
non-framework account; when role context is enforced, a SELECTED context that is one of the account's eligible roles
(``available_roles``: an ordinary Treasurer role counts only with its verified appointment provenance) and, for the
Student's own operations, a genuine Student role; active academic and clearance services; every exact effective
permission in that context (account-specific Deny wins). Assignment (signatory, teaching assignment, appointment,
section adviser) and ownership are decided by the services from stored records, never from the client. Frontend
visibility is never authority.

Writes call ``lock_and_authorize`` inside one durable MySQL transaction. Shared lock order for every Phase 3 write:
academic, clearance and finance service rows (service_id order) -> permission rows (permission_id order) -> account
rows (account_id order: the actor and, for automatic signatures, the signers) -> semester -> fee obligation ->
semester clearance -> requirements (requirement_id order) -> requests -> signatures -> signing consents. This matches
Enrollment Verification finalization, FIN-03 payments and FIN-06 reversals (account, then semester, then obligation)
and signature saves (account, then signature).
"""

from dataclasses import dataclass

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, transaction

from apps.academic import services as academic
from apps.academic.student_access import lock_shared_services
from apps.access_control.models import AccountRole, Permission, Service
from apps.access_control.services import has_permission
from apps.accounts.active_role_context import (
    allowed_role_ids, available_roles, bind_role_scope, context_enabled, selected_scope,
)
from apps.accounts.models import Account

DB = DEFAULT_DB_ALIAS
STUDENT = "Student"
SELF_READ = "clearance.requests.self.read"
SELF_SUBMIT = "clearance.requests.self.submit"
ASSIGNED_READ = "clearance.requests.assigned.read"
SUBJECT_SIGN = "clearance.subject_requests.sign"
ORGANIZATION_SIGN = "clearance.organization_requests.sign"
SIGNATURE_MANAGE = "clearance.signatures.self.manage"
PROGRESS_READ = "clearance.progress.read"

STUDENT_GATE = "WORKSPACE_CLEARANCE_STUDENT_ENABLED"
AUTOMATIC_GATE = "WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED"
REVIEWS_GATE = "WORKSPACE_CLEARANCE_REVIEWS_ENABLED"
DECISIONS_GATE = "WORKSPACE_CLEARANCE_DECISIONS_ENABLED"
MONITORING_GATE = "WORKSPACE_CLEARANCE_MONITORING_ENABLED"
SERVICES = ("academic", "clearance")


class ClearanceUnavailable(Exception):
    """Switch off, protected writer active, services inactive or not a primary MySQL transaction (503)."""


class ClearanceDenied(Exception):
    REASONS = frozenset({"access_denied", "student_context_required", "role_context_required"})

    def __init__(self, reason="access_denied"):
        self.reason = reason if reason in self.REASONS else "access_denied"
        super().__init__("You cannot use this clearance feature.")


class ClearanceNotFound(Exception):
    """Unknown, or not the caller's own / assigned record (404, non-enumerating)."""


class ClearanceInvalid(Exception):
    def __init__(self, fields):
        self.fields = dict(fields)
        super().__init__("Check the submitted clearance details.")


class ClearanceConflict(Exception):
    REASONS = frozenset({
        "period_archived", "already_cleared", "settlement_required", "nothing_to_request", "already_decided",
        "state_changed", "not_signatory", "assignment_changed", "signature_required", "prerequisites_incomplete",
        "signatory_unresolved", "signatory_conflict", "not_requestable", "consent_exists", "no_consent",
        "purpose_not_authorized",
    })

    def __init__(self, reason, **details):
        self.reason = reason if reason in self.REASONS else "state_changed"
        self.details = details
        super().__init__("The clearance record could not be changed.")


def _flag(name):
    return getattr(settings, name, False) is True


def student_enabled():
    return _flag(STUDENT_GATE)


def automatic_enabled():
    return _flag(AUTOMATIC_GATE)


def reviews_enabled():
    return _flag(REVIEWS_GATE)


def decisions_enabled():
    """CL-06/07 approvals and rejections need the review queues as well as their own switch."""
    return _flag(DECISIONS_GATE) and reviews_enabled()


def monitoring_enabled():
    return _flag(MONITORING_GATE)


@dataclass(frozen=True)
class ClearanceAuthorization:
    account: Account
    acting_role_id: int | None


def eligible_account(account):
    return (isinstance(account, Account) and not account._state.adding and account._state.db == DB
            and type(account.pk) is int and 1 <= account.pk <= academic.MAX_ID and account.is_active
            and account.request_status == "Approved" and not account.is_staff and not account.is_superuser)


def _account(actor):
    if not eligible_account(actor):
        raise ClearanceDenied()
    account = Account.objects.using(DB).filter(pk=actor.pk).first()
    if not eligible_account(account):
        raise ClearanceDenied()
    return account


def student_role_ids(account_id):
    return frozenset(AccountRole.objects.using(DB).filter(
        account_id=account_id, role__role_name=STUDENT, role__is_active=True).values_list("role_id", flat=True))


def authorize(actor, codes, *, gate, student=False):
    """Fresh HDAC decision for one operation (see the module docstring)."""
    if not gate():
        raise ClearanceUnavailable("This clearance feature is not activated.")
    if academic._executor_enabled():
        raise ClearanceUnavailable("The protected writer has no clearance operation.")
    account = _account(actor)
    eligible = (student_role_ids(account.pk) if student
                else frozenset(r["role_id"] for r in available_roles(account.pk)))
    if not eligible:
        raise ClearanceDenied()
    acting = None
    if context_enabled():
        scope = selected_scope()
        if (scope is None or scope.account_id != account.pk or scope.role_id is None
                or not allowed_role_ids(account.pk, scope.role_id) & eligible):
            raise ClearanceDenied("student_context_required" if student else "role_context_required")
        acting = scope.role_id
    active = set(Service.objects.using(DB).filter(service_code__in=SERVICES, is_active=True)
                 .values_list("service_code", flat=True))
    if active != set(SERVICES):
        raise ClearanceUnavailable("The academic and clearance services must be active.")
    for code in codes:
        if not has_permission(account, code):
            raise ClearanceDenied()
    return ClearanceAuthorization(account, acting)


def allowed(check, *args, **kwargs):
    """True when an authorization check passes (display hints only; every request authorizes again)."""
    try:
        check(*args, **kwargs)
    except (ClearanceDenied, ClearanceUnavailable):
        return False
    return True


def require_transaction():
    connection = transaction.get_connection(DB)
    if connection.vendor != "mysql" or not connection.in_atomic_block:
        raise ClearanceUnavailable("Clearance writes require a primary MySQL transaction.")


def lock_services():
    require_transaction()
    try:
        lock_shared_services()
    except academic.AcademicPeriodUnavailable as exc:
        raise ClearanceUnavailable(str(exc)) from exc


def lock_accounts(account_ids):
    ids = sorted({pk for pk in account_ids if type(pk) is int and pk > 0})
    return {row.pk: row for row in Account.objects.using(DB).select_for_update().filter(pk__in=ids).order_by("pk")}


def lock_and_authorize(actor, codes, *, gate, student=False, extra_accounts=()):
    """Inside the caller's durable transaction: services -> permissions -> accounts, then re-authorize."""
    lock_services()
    rows = list(Permission.objects.using(DB).select_for_update().filter(permission_code__in=codes)
                .order_by("permission_id"))
    if len(rows) != len(set(codes)):
        raise ClearanceUnavailable("Clearance authority is not provisioned.")
    lock_accounts([getattr(actor, "pk", None), *extra_accounts])
    return authorize(actor, codes, gate=gate, student=student)


def role_holding(account, role_name, code):
    """The id of one of ``account``'s eligible ``role_name`` roles whose scope holds ``code`` (or None).

    Used for a signer who is NOT the current requester (CL-04 automatic signatures): the signer's own role scope is
    evaluated, so the requester's context never lends authority and Explicit Deny still wins. Without role context
    the account's combined effective permissions decide and the matching role is recorded."""
    if not eligible_account(account):
        return None
    roles = [r["role_id"] for r in available_roles(account.pk) if r["role_name"] == role_name]
    for role_id in roles:
        if context_enabled():
            with bind_role_scope(account.pk, role_id):
                if has_permission(account, code):
                    return role_id
        elif has_permission(account, code):
            return role_id
    return None


def capabilities(account):
    """Point-in-time navigation hints for the session payload in the SELECTED role context (never authority: every
    request authorizes again). Each key appears only while its switch is on; an empty result adds nothing."""
    from django.db import DatabaseError

    def holds(codes, gate, student=False):
        try:
            authorize(account, codes, gate=gate, student=student)
        except (ClearanceDenied, ClearanceUnavailable, DatabaseError):
            return False
        return True

    result = {}
    if student_enabled():
        result["my_clearance"] = holds((SELF_READ,), student_enabled, student=True)
    if reviews_enabled():
        result["reviews"] = holds((ASSIGNED_READ,), reviews_enabled)
    if monitoring_enabled():
        result["monitoring"] = holds((PROGRESS_READ,), monitoring_enabled)
    return result if any(result.values()) else {}
