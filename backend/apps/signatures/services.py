"""MT-04 permission-based signature management (own signature only).

Authorization on every call, fresh: switch WORKSPACE_SIGNATURES_ENABLED on; protected writer off; a persisted,
active, Approved, non-framework account; the exact effective permission ``clearance.signatures.self.manage``
(catalogue v2.0, reused; no role name decides anything). In role-context mode the permission must come from the
SELECTED role context (the effective evaluator already scopes it), while the signature itself belongs to the
account across all of its roles. No account identifier is ever accepted from the client.

Writes run in one durable MySQL transaction: lock the account row, then its current active version (the same
order the signing service uses after locking the requirement), re-authorize, check the caller's observed
current version (stale -> ``state_changed``), then append a new immutable version and an audit row. The old
version is deactivated but kept forever.
"""

import base64
import binascii
from hashlib import sha256

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction
from django.db.models import Max

from apps.access_control.services import has_permission
from apps.accounts.fields import CurrentTimestamp
from apps.accounts.models import Account

from . import png
from .models import Signature, SignatureAuditAction, SignatureAuditLog, SignatureSource

DB = DEFAULT_DB_ALIAS
MANAGE_CODE = "clearance.signatures.self.manage"
GATE_SETTING = "WORKSPACE_SIGNATURES_ENABLED"
HISTORY_LIMIT = 20
DATA_URL_PREFIX = "data:image/png;base64,"
MAX_ENCODED = len(DATA_URL_PREFIX) + 4 * ((png.MAX_BYTES + 2) // 3)


class SignatureUnavailable(Exception):
    """Switch off, protected writer active or prerequisites unavailable (503)."""


class SignatureDenied(Exception):
    """Not an eligible account or no effective signature permission in this context (403)."""


class SignatureNotFound(Exception):
    """Not the caller's own signature version (404, non-enumerating)."""


class SignatureConflict(Exception):
    REASONS = frozenset({"state_changed", "no_signature"})

    def __init__(self, reason):
        self.reason = reason if reason in self.REASONS else "state_changed"
        super().__init__("The signature could not be changed.")


class SignatureInvalid(Exception):
    """{field: code}; image codes come from png.PNGRejected (never the submitted content)."""

    def __init__(self, fields):
        self.fields = dict(fields)
        super().__init__("Check the signature.")


def gate_open():
    return getattr(settings, GATE_SETTING, False) is True


def _eligible(account):
    return (isinstance(account, Account) and not account._state.adding and account._state.db == DB
            and type(account.pk) is int and account.pk > 0 and account.is_active
            and account.request_status == "Approved" and not account.is_staff and not account.is_superuser)


def acting_role_id(account):
    from apps.accounts.active_role_context import context_enabled, selected_scope
    if not context_enabled():
        return None
    scope = selected_scope()
    return scope.role_id if scope is not None and scope.account_id == account.pk else None


def authorize(actor):
    if not gate_open():
        raise SignatureUnavailable()
    from apps.access_control.executor.client import enabled as executor_enabled
    if executor_enabled():  # the protected executor has no signature operation
        raise SignatureUnavailable()
    if not _eligible(actor):
        raise SignatureDenied()
    account = Account.objects.using(DB).filter(pk=actor.pk).first()
    if not _eligible(account) or not has_permission(account, MANAGE_CODE):
        raise SignatureDenied()
    return account


def _meta(row):
    return {"signature_id": row.signature_id, "version": row.version, "source": row.source, "is_active": row.is_active,
            "width": row.width, "height": row.height, "byte_size": row.byte_size,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "deactivated_at": row.deactivated_at.isoformat() if row.deactivated_at else None}


def overview(*, actor):
    account = authorize(actor)
    rows = list(Signature.objects.using(DB).filter(account=account).defer("image")
                .order_by("-version")[:HISTORY_LIMIT])
    current = next((r for r in rows if r.is_active), None)
    return {"current": _meta(current) if current else None, "history": [_meta(r) for r in rows],
            "limits": {"max_bytes": png.MAX_BYTES, "min_width": png.MIN_WIDTH, "max_width": png.MAX_WIDTH,
                       "min_height": png.MIN_HEIGHT, "max_height": png.MAX_HEIGHT}}


def image_for_owner(*, actor, signature_id):
    """Bytes of one of the caller's OWN versions (current or historical); anything else is not found."""
    account = authorize(actor)
    if type(signature_id) is not int or not 1 <= signature_id <= 2_147_483_647:
        raise SignatureNotFound()
    row = Signature.objects.using(DB).filter(pk=signature_id, account=account).first()
    if row is None:
        raise SignatureNotFound()
    return bytes(row.image), row.sha256


def decode_data_url(raw):
    if type(raw) is not str or not raw.startswith(DATA_URL_PREFIX) or len(raw) > MAX_ENCODED:
        raise SignatureInvalid({"image": "too_large" if type(raw) is str and len(raw) > MAX_ENCODED else "not_png"})
    try:
        data = base64.b64decode(raw[len(DATA_URL_PREFIX):], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise SignatureInvalid({"image": "corrupt"}) from exc
    try:
        width, height = png.validate(data)
    except png.PNGRejected as exc:
        raise SignatureInvalid({"image": exc.reason}) from exc
    return data, width, height


def _expected(raw):
    if raw is not None and (type(raw) is not int or not 1 <= raw <= 2_147_483_647):
        raise SignatureInvalid({"expected_current_id": "invalid"})
    return raw


def _locked_current(actor):
    connection = transaction.get_connection(DB)
    if connection.vendor != "mysql" or not connection.in_atomic_block:
        raise SignatureUnavailable()
    account = Account.objects.using(DB).select_for_update().filter(pk=actor.pk).first()
    account = authorize(account) if account is not None else None  # re-authorize under the lock
    current = (Signature.objects.using(DB).select_for_update().defer("image")
               .filter(account=account, is_active=True).first())
    return account, current


def _deactivate(row):
    changed = Signature.objects.using(DB).filter(pk=row.pk, is_active=True).update(
        is_active=False, active_slot=None, deactivated_at=CurrentTimestamp())
    if changed != 1:
        raise SignatureConflict("state_changed")


def append_locked_signature(*, actor, account, current, data, width, height, source, role_id=None):
    """Append a signature version and attribute it to the operator in the caller's transaction."""
    digest = sha256(data).hexdigest()
    version = (Signature.objects.using(DB).filter(account=account).aggregate(v=Max("version"))["v"] or 0) + 1
    if current is not None:
        _deactivate(current)
    row = Signature.objects.using(DB).create(
        account=account, version=version, image=data, content_type="image/png", sha256=digest,
        byte_size=len(data), width=width, height=height, source=source, is_active=True, active_slot=1)
    SignatureAuditLog.objects.using(DB).create(
        actor=actor, account=account, signature=row, previous_signature=current,
        action=SignatureAuditAction.REPLACE if current else SignatureAuditAction.CREATE, version=version,
        sha256=digest, acting_role_id=role_id)
    return row


def save(*, actor, image, source, expected_current_id):
    """Create the first version or replace the current one (the previous version is kept, inactive)."""
    if type(source) is not str or source not in SignatureSource.values:
        raise SignatureInvalid({"source": "invalid"})
    expected = _expected(expected_current_id)
    authorize(actor)  # refuse early, before decoding a large body
    data, width, height = decode_data_url(image)
    try:
        with transaction.atomic(using=DB, durable=True):
            account, current = _locked_current(actor)
            if (current.pk if current else None) != expected:
                raise SignatureConflict("state_changed")
            row = append_locked_signature(actor=account, account=account, current=current, data=data,
                                          width=width, height=height, source=source, role_id=acting_role_id(account))
    except IntegrityError as exc:  # UNIQUE(account, version|active_slot): a concurrent save won
        raise SignatureConflict("state_changed") from exc
    from apps.clearance.automatic import after_signature_save
    after_signature_save(account)  # CL-04 recovery for consented purposes; separate transactions, never undoes the save
    return _meta(Signature.objects.using(DB).defer("image").get(pk=row.pk))


def deactivate(*, actor, expected_current_id):
    """Stop future use of the current version; it stays stored for every approval that used it."""
    expected = _expected(expected_current_id)
    if expected is None:
        raise SignatureInvalid({"expected_current_id": "invalid"})
    authorize(actor)
    with transaction.atomic(using=DB, durable=True):
        account, current = _locked_current(actor)
        if current is None:
            raise SignatureConflict("no_signature")
        if current.pk != expected:
            raise SignatureConflict("state_changed")
        _deactivate(current)
        SignatureAuditLog.objects.using(DB).create(
            actor=account, account=account, signature=current, previous_signature=None,
            action=SignatureAuditAction.DEACTIVATE, version=current.version, sha256=current.sha256,
            acting_role_id=acting_role_id(account))
    return {"deactivated": True, "signature_id": expected}
