"""CL-04 signing consent: the owner's explicit, purpose-specific permission for automatic clearance signatures.

Only the signature's owner grants or revokes, for their own account, never another's. Each purpose has its own role
and exact permission, evaluated in the SELECTED role context together with ``clearance.signatures.self.manage``:

* ``clearance_student_signature``   - Student context; ``clearance.requests.self.submit`` (the Student's own clearance).
* ``clearance_treasurer_signature`` - Treasurer context; ``clearance.organization_requests.sign`` (Organization
                                      Treasurer requirement under the settlement rule).

Granting needs an active signature and an explicit confirmation of the exact statement shown
(``statement_version``); the row records the statement's SHA-256, the role context, the time and the signature version
current at that moment. Saving or drawing a signature is never consent, and FIN-03 receipt signing stays a separate,
per-receipt choice. Revocation is prospective only: it releases the active slot and records when and in which role;
earlier automatic approvals keep referencing the consent they used.

Lock order (shared with apps.clearance.access): service rows -> permission rows -> the owner's account -> active
signature -> consent. Default off: WORKSPACE_SIGNATURES_ENABLED and WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED.
"""

from hashlib import sha256

from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction

from apps.access_control.models import Permission
from apps.access_control.services import has_permission
from apps.accounts.active_role_context import allowed_role_ids, available_roles, context_enabled, selected_scope
from apps.accounts.fields import CurrentTimestamp

from . import services
from .models import ConsentPurpose, Signature, SigningConsent

DB = DEFAULT_DB_ALIAS
STATEMENT_VERSION = "cl04-v1"
HISTORY_LIMIT = 10
PURPOSES = {
    ConsentPurpose.CLEARANCE_STUDENT: {
        "role": "Student", "code": "clearance.requests.self.submit",
        "statement": "I allow CTU-G Workspace to place my current signature on the Student's signature line of my own "
                     "semester clearance after my Enrollment Verification is finalized. I can revoke this at any "
                     "time; revoking stops future use only.",
    },
    ConsentPurpose.CLEARANCE_TREASURER: {
        "role": "Treasurer", "code": "clearance.organization_requests.sign",
        "statement": "I allow CTU-G Workspace to place my current signature on the Organization Treasurer line of a "
                     "Student's semester clearance when the organizational fee is validly settled and the settlement "
                     "rule names me (my single full payment, or my appointment as Default Organization Treasurer). "
                     "This does not sign receipts. I can revoke this at any time; revoking stops future use only.",
    },
}


def statement_sha256(purpose):
    return sha256(f"{STATEMENT_VERSION}\n{PURPOSES[purpose]['statement']}".encode("utf-8")).hexdigest()


class ConsentConflict(Exception):
    REASONS = frozenset({"signature_required", "consent_exists", "no_consent", "state_changed", "statement_changed"})

    def __init__(self, reason):
        self.reason = reason if reason in self.REASONS else "state_changed"
        super().__init__("The signing consent could not be changed.")


def enabled():
    from apps.clearance.access import automatic_enabled
    return services.gate_open() and automatic_enabled()


def _purpose(raw):
    if not isinstance(raw, str) or raw not in ConsentPurpose.values:  # JSON gives str; callers may pass the enum
        raise services.SignatureInvalid({"purpose": "invalid"})
    return ConsentPurpose(raw)


def purpose_role_id(account, purpose):
    """The selected role, when it is an eligible role of the purpose's name holding the purpose code (else None)."""
    spec = PURPOSES[purpose]
    roles = frozenset(r["role_id"] for r in available_roles(account.pk) if r["role_name"] == spec["role"])
    if not roles:
        return None
    if context_enabled():
        scope = selected_scope()
        if (scope is None or scope.account_id != account.pk or scope.role_id is None
                or not allowed_role_ids(account.pk, scope.role_id) & roles):
            return None
        role_id = scope.role_id
    else:
        role_id = min(roles)
    return role_id if has_permission(account, spec["code"]) else None


def authorize(actor):
    if not enabled():
        raise services.SignatureUnavailable()
    return services.authorize(actor)


def _consent(row):
    return {"consent_id": row.pk, "purpose": row.purpose, "statement_version": row.statement_version,
            "granted_at": row.granted_at.isoformat() if row.granted_at else None,
            "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
            "active": row.active_slot == 1}


def overview(*, actor):
    account = authorize(actor)
    rows = list(SigningConsent.objects.using(DB).filter(account=account).order_by("-pk")[:HISTORY_LIMIT * 2])
    has_signature = Signature.objects.using(DB).filter(account=account, is_active=True).exists()
    purposes = []
    for purpose, spec in PURPOSES.items():
        mine = [r for r in rows if r.purpose == purpose]
        active = next((r for r in mine if r.active_slot == 1), None)
        purposes.append({
            "purpose": purpose, "label": ConsentPurpose(purpose).label, "role": spec["role"],
            "statement": spec["statement"], "statement_version": STATEMENT_VERSION,
            "available": purpose_role_id(account, purpose) is not None, "signature_ready": has_signature,
            "active": _consent(active) if active else None,
            "history": [_consent(r) for r in mine[:HISTORY_LIMIT]],
        })
    return {"purposes": purposes}


def _lock(actor, purpose):
    from apps.clearance.access import ClearanceUnavailable, lock_services
    try:
        lock_services()
    except ClearanceUnavailable as exc:
        raise services.SignatureUnavailable() from exc
    codes = sorted({services.MANAGE_CODE, PURPOSES[purpose]["code"]})
    if len(list(Permission.objects.using(DB).select_for_update().filter(permission_code__in=codes)
                .order_by("permission_id"))) != len(codes):
        raise services.SignatureUnavailable()
    account, current = services._locked_current(actor)  # account, then its active signature; re-authorized
    if not enabled():
        raise services.SignatureUnavailable()
    return account, current


def grant(*, actor, purpose, statement_version, confirmed):
    purpose = _purpose(purpose)
    if confirmed is not True:
        raise services.SignatureInvalid({"confirmed": "required"})
    if statement_version != STATEMENT_VERSION:
        raise ConsentConflict("statement_changed")
    account = authorize(actor)
    if purpose_role_id(account, purpose) is None:
        raise services.SignatureDenied()
    try:
        with transaction.atomic(using=DB, durable=True):
            account, current = _lock(actor, purpose)
            role_id = purpose_role_id(account, purpose)
            if role_id is None:
                raise services.SignatureDenied()
            if current is None:
                raise ConsentConflict("signature_required")
            active = (SigningConsent.objects.using(DB).select_for_update()
                      .filter(account=account, purpose=purpose, active_slot=1).first())
            if active is not None:
                raise ConsentConflict("consent_exists")
            row = SigningConsent.objects.using(DB).create(
                account=account, purpose=purpose, statement_version=STATEMENT_VERSION,
                statement_sha256=statement_sha256(purpose), granted_role_id=services.acting_role_id(account) or role_id,
                granted_signature=current, active_slot=1)
    except IntegrityError as exc:  # UNIQUE(account, purpose, active_slot): a concurrent grant won
        raise ConsentConflict("consent_exists") from exc
    from apps.clearance import automatic
    recovery = automatic.after_consent(account, purpose)  # separate transactions; never undoes the consent
    return {"consent": _consent(SigningConsent.objects.using(DB).get(pk=row.pk)), "recovery": recovery}


def revoke(*, actor, purpose, expected_consent_id):
    purpose = _purpose(purpose)
    if type(expected_consent_id) is not int or not 1 <= expected_consent_id <= 2_147_483_647:
        raise services.SignatureInvalid({"expected_consent_id": "invalid"})
    authorize(actor)
    with transaction.atomic(using=DB, durable=True):
        account, _current = _lock(actor, purpose)
        active = (SigningConsent.objects.using(DB).select_for_update()
                  .filter(account=account, purpose=purpose, active_slot=1).first())
        if active is None:
            raise ConsentConflict("no_consent")
        if active.pk != expected_consent_id:
            raise ConsentConflict("state_changed")
        changed = SigningConsent.objects.using(DB).filter(pk=active.pk, active_slot=1).update(
            active_slot=None, revoked_at=CurrentTimestamp(), revoked_role_id=services.acting_role_id(account))
        if changed != 1:
            raise ConsentConflict("state_changed")
    return {"consent": _consent(SigningConsent.objects.using(DB).get(pk=active.pk))}


def active_consent(account_id, purpose, *, lock=False):
    rows = SigningConsent.objects.using(DB).filter(account_id=account_id, purpose=purpose, active_slot=1)
    if lock:
        rows = rows.select_for_update()
    return rows.first()
