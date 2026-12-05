"""MT-03 custom ordinary roles: definitions, status and assignment (owner decisions, 2 December 2026).

Authority is the catalogue v2.4 candidate code ``access_control.roles.custom.manage``, exercised only through
the composite Technical Super Admin profile (``has_technical_authority``: active Admin and Technical Super
Admin roles plus the exact effective permission; an account Deny wins). Reads also accept
``access_control.catalogue.read``. Nothing here is mounted by ``config.urls``.

Rules:
- A custom role is any role outside the six catalogue system roles (Student, Instructor, Treasurer, Admin,
  Technical Super Admin, SSG Advisor). System and reserved names (normalized: case, accents, spaces and
  punctuation ignored) can never be created, renamed into, edited, deactivated or assigned here.
- A new role receives NO permission. Its name can change only while nothing references it; its description and
  status can change at any time. Deletion (owner decision 4 Dec 2026) only of a custom role that NOTHING references:
  no assignment, permission binding, override scope, clearance or registration row and no audit receipt. Historical
  records are never rewritten, so a role with any audit history (every role created here has its creation receipt)
  is kept and can only be deactivated.
- Assignment (owner decision 2): no appointment evidence; a fixed audit reason code is required. The target
  must be another eligible approved account holding an active base role (Student or Instructor) and no
  Admin or Technical Super Admin assignment (active or dormant). D-100 stays unchanged for Treasurer and SSG
  Advisor (``role_assignment``).
- Permission boundary (owner decision 3): ``custom_role_may_hold`` admits only ordinary (``ORD``) codes that
  the effective catalogue binds by default to Student or Instructor, and only while the reviewed switch
  ``ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED`` is on. The delegated mutation services keep every other
  check (delegation scope, governance namespace, protected writer, Explicit Deny).
- Catalogue v2.7 (owner-authorized 4 Dec 2026, local development only): while the reviewed ordinary-management
  policy is configured (``delegation.ordinary_management_enabled``), a custom role may hold every permission the
  catalogue classifies as ordinary (never governance, blocked or unclassified), and the acting account and School
  Admin / Technical Super Admin holders become eligible assignment targets (still approved, active, non-framework
  accounts holding an active base role). A self-assignment ends the actor's own earlier sessions too (D-83).

Every change: one ``writer_atomic`` READ COMMITTED transaction with the WF-02.03/02.05 lock order, authority
re-checked inside the lock, one append-only audit receipt with a fixed reason code, and a session-revocation
advance for every account whose privileges change. Refused while the protected writer is enabled.
"""

from functools import lru_cache
import re
import unicodedata

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, IntegrityError

from apps.accounts import session_revocation
from apps.accounts.models import Account

from .audit import AUDIT_REASON_CODES, record_access_audit_receipt
from .delegation import (
    DelegationPolicyUnavailable, is_governance_permission, is_reserved_role, ordinary_management_enabled,
    permission_class,
)
from .models import AccountRole, Role, RolePermission
from .role_management import (
    ADMIN, ASSIGN_ACTION, REVOKE_ACTION, TECHNICAL, RoleChangeConflict, RoleChangeDenied, RoleChangeUnavailable,
    is_eligible_account, lock_state, refuse_while_protected_writer_enabled, require_mysql_read_committed, snapshot,
)
from .technical_admin import has_technical_authority
from .writer_boundary import writer_atomic

CUSTOM_ROLES_CODE = "access_control.roles.custom.manage"
CATALOGUE_READ_CODE = "access_control.catalogue.read"
GATE_SETTING = "WORKSPACE_CUSTOM_ROLES_ENABLED"
MUTATION_SETTING = "WORKSPACE_CUSTOM_ROLE_MUTATIONS_ENABLED"
DELEGATION_SETTING = "ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED"
SYSTEM_ROLE_NAMES = frozenset(("Student", "Instructor", "Treasurer", "Admin", "Technical Super Admin", "SSG Advisor"))
BASE_ROLE_NAMES = frozenset(("Student", "Instructor"))
PROTECTED_HOLDER_ROLES = frozenset((ADMIN, TECHNICAL))
# Names that could impersonate an administrative or framework authority, besides the system roles.
_RESERVED_EXTRA = frozenset(("administrator", "schooladmin", "superuser", "superadmin", "root", "system",
                             "systemadmin", "governance", "technicaladmin"))
CREATE_ACTION = "role.custom.create"
UPDATE_ACTION = "role.custom.update"
ACTIVATE_ACTION = "role.custom.activate"
DEACTIVATE_ACTION = "role.custom.deactivate"
DELETE_ACTION = "role.custom.delete"
NAME_MIN, NAME_MAX, DESCRIPTION_MIN, DESCRIPTION_MAX = 2, 50, 3, 255
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9 '&()/-]*[A-Za-z0-9)]")
MAX_ID = 2_147_483_647


class CustomRoleConflict(Exception):
    """A fixed, data-free reason for a request the actor may make."""

    REASONS = frozenset({"role_exists", "reserved_name", "state_changed", "not_custom", "role_inactive", "no_change",
                         "role_in_use", "not_eligible", "protected_account", "role_active", "has_history"})

    def __init__(self, reason):
        self.reason = reason if reason in self.REASONS else "state_changed"
        super().__init__("The custom role could not be changed.")


class CustomRoleInvalid(Exception):
    """Field validation errors: {field: code}; never the submitted value."""

    def __init__(self, fields):
        self.fields = dict(fields)
        super().__init__("Check the custom role details.")


# ---- Classification and the permission boundary ------------------------------------------------------

def normalized(name):
    text = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", "", text.casefold())


_SYSTEM_KEYS = frozenset(normalized(n) for n in SYSTEM_ROLE_NAMES) | _RESERVED_EXTRA


def is_system_role(role):
    return role.role_name in SYSTEM_ROLE_NAMES or is_reserved_role(role.role_name) or normalized(role.role_name) in _SYSTEM_KEYS


def is_custom_role(role):
    return isinstance(role, Role) and not is_system_role(role)


def gate_open():
    return getattr(settings, GATE_SETTING, False) is True


def mutations_open():
    return gate_open() and getattr(settings, MUTATION_SETTING, False) is True


def custom_delegation_enabled():
    return getattr(settings, DELEGATION_SETTING, False) is True


@lru_cache(maxsize=1)
def _eligible_codes():
    from .catalogue import validation_v2_4 as v24
    data = v24.validate_catalogue().data
    base_bound = {b["permission_code"] for b in data["default_bindings"] if b["role_name"] in BASE_ROLE_NAMES}
    return frozenset(p["permission_code"] for p in data["permissions"]
                     if p["grant_protection"] == "ORD" and p["permission_code"] in base_bound)


def custom_role_eligible_codes():
    """Ordinary codes the effective catalogue binds by default to Student or Instructor; empty on any failure."""
    try:
        return _eligible_codes()
    except Exception:  # an unvalidated catalogue admits nothing (fail closed)
        return frozenset()


def _ordinary_mode():
    try:
        return ordinary_management_enabled()
    except DelegationPolicyUnavailable:
        return None  # a configured but unavailable v2.7 policy admits nothing


def custom_role_eligible(permission):
    """Whether a custom role may hold ``permission``: v2.7 classified ordinary codes, else the v2.4 base-role set."""
    mode = _ordinary_mode()
    if mode is None:
        return False
    if mode:
        return permission_class(permission) == "ordinary"
    if is_governance_permission(permission):
        return False
    return permission.permission_code in custom_role_eligible_codes()


def custom_role_may_hold(role, permission):
    """Owner decision 3: the ONLY way a custom role becomes a delegation target for a permission."""
    return (custom_delegation_enabled() and is_custom_role(role) and role.is_active
            and custom_role_eligible(permission))


def ordinary_assignment_mode():
    """Catalogue v2.7: the actor and School Admin / Technical Super Admin holders are eligible assignment targets."""
    return _ordinary_mode() is True


# ---- Input validation ---------------------------------------------------------------------------------

def _clean_name(raw):
    if type(raw) is not str:
        raise CustomRoleInvalid({"role_name": "required"})
    name = re.sub(r"\s+", " ", raw.strip())
    if not NAME_MIN <= len(name) <= NAME_MAX or not name.isascii() or not _NAME.fullmatch(name):
        raise CustomRoleInvalid({"role_name": "invalid"})
    return name


def _clean_description(raw):
    if type(raw) is not str:
        raise CustomRoleInvalid({"description": "required"})
    text = re.sub(r"\s+", " ", raw.strip())
    if not DESCRIPTION_MIN <= len(text) <= DESCRIPTION_MAX or any(unicodedata.category(c).startswith("C") for c in text):
        raise CustomRoleInvalid({"description": "invalid"})
    return text


def clean_reason(raw):
    if type(raw) is not str or raw not in AUDIT_REASON_CODES:
        raise CustomRoleInvalid({"reason": "invalid"})
    return raw


def _id(raw, field):
    if type(raw) is not int or not 1 <= raw <= MAX_ID:
        raise CustomRoleInvalid({field: "invalid"})
    return raw


# ---- Authorization ------------------------------------------------------------------------------------

def _precheck(actor, *, write):
    if not (mutations_open() if write else gate_open()):
        raise RoleChangeUnavailable("Custom role management is not activated.")
    refuse_while_protected_writer_enabled()
    if not is_eligible_account(actor) or actor._state.adding or actor._state.db != DEFAULT_DB_ALIAS:
        raise RoleChangeDenied("An eligible Workspace administrator is required.")


def can_read(actor):
    """Reads: the composite Technical Super Admin profile with catalogue read or custom-role authority."""
    return has_technical_authority(actor, CATALOGUE_READ_CODE) or has_technical_authority(actor, CUSTOM_ROLES_CODE)


def require_reader(actor):
    _precheck(actor, write=False)
    if not can_read(actor):
        raise RoleChangeDenied("Technical Super Admin authority is required.")
    return actor


def _locked_authority(actor, extra_ids=()):
    require_mysql_read_committed()
    _, accounts, assignments, held = lock_state([actor.pk, *extra_ids], authority_for=actor.pk)
    reviewer = accounts[actor.pk]
    if not is_eligible_account(reviewer) or not PROTECTED_HOLDER_ROLES <= held[actor.pk]:
        raise RoleChangeDenied("The composite Technical Super Admin profile is required.")
    if not has_technical_authority(reviewer, CUSTOM_ROLES_CODE):
        raise RoleChangeDenied("The exact custom-role governance permission is required.")
    return reviewer, accounts, assignments, held


def _locked_role(role_id):
    role = Role.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(pk=role_id).first()
    if role is None:
        raise RoleChangeDenied("The role does not exist.")
    return role


def _role_state(role):
    return {"role_id": role.pk, "is_active": role.is_active}


def _check_name_available(name, *, excluding=None):
    key = normalized(name)
    if key in _SYSTEM_KEYS or is_reserved_role(name):
        raise CustomRoleConflict("reserved_name")
    # Every role row is locked (small table) so two administrators cannot create look-alike names together.
    for role in Role.objects.using(DEFAULT_DB_ALIAS).select_for_update().order_by("role_id"):
        if role.pk != excluding and normalized(role.role_name) == key:
            raise CustomRoleConflict("role_exists")


def role_referenced(role):
    return (AccountRole.objects.using(DEFAULT_DB_ALIAS).filter(role=role).exists()
            or RolePermission.objects.using(DEFAULT_DB_ALIAS).filter(role=role).exists())


def role_has_references(role):
    """Whether ANY stored row references the role: every reverse relation of Role (assignments, bindings, override
    scopes, audit receipts, clearance and registration rows, and any relation added later). Fails closed."""
    for relation in Role._meta.related_objects:
        manager = relation.related_model._base_manager.using(DEFAULT_DB_ALIAS)
        if manager.filter(**{relation.field.name: role.pk}).exists():
            return True
    return False


# ---- Definitions --------------------------------------------------------------------------------------

def create_custom_role(*, actor, role_name, description, reason):
    """Create one active custom role with NO permission (owner decision 1)."""
    name, text, reason = _clean_name(role_name), _clean_description(description), clean_reason(reason)
    _precheck(actor, write=True)
    try:
        with writer_atomic():
            reviewer, *_ = _locked_authority(actor)
            _check_name_available(name)
            role = Role.objects.using(DEFAULT_DB_ALIAS).create(role_name=name, description=text, is_active=True)
            record_access_audit_receipt(actor=reviewer, role=role, action=CREATE_ACTION, old_value=None,
                                        new_value=_role_state(role), reason=reason)
    except IntegrityError as exc:  # the UNIQUE(role_name) backstop
        raise CustomRoleConflict("role_exists") from exc
    return role.pk


def update_custom_role(*, actor, role_id, expected_role_name, expected_description, reason, role_name=None,
                       description=None):
    """Edit a custom role's description, or its name while nothing references it."""
    role_id, reason = _id(role_id, "role_id"), clean_reason(reason)
    name = None if role_name is None else _clean_name(role_name)
    text = None if description is None else _clean_description(description)
    if type(expected_role_name) is not str or (expected_description is not None and type(expected_description) is not str):
        raise CustomRoleInvalid({"expected_role_name": "invalid"})
    _precheck(actor, write=True)
    try:
        with writer_atomic():
            reviewer, *_ = _locked_authority(actor)
            role = _locked_role(role_id)
            if not is_custom_role(role):
                raise CustomRoleConflict("not_custom")
            if role.role_name != expected_role_name or (role.description or None) != (expected_description or None):
                raise CustomRoleConflict("state_changed")
            changes = {}
            if name is not None and name != role.role_name:
                if role_referenced(role):
                    raise CustomRoleConflict("role_in_use")  # a referenced role keeps its name
                _check_name_available(name, excluding=role.pk)
                changes["role_name"] = name
            if text is not None and text != role.description:
                changes["description"] = text
            if not changes:
                raise CustomRoleConflict("no_change")
            Role.objects.using(DEFAULT_DB_ALIAS).filter(pk=role.pk).update(**changes)
            role.refresh_from_db(using=DEFAULT_DB_ALIAS)
            record_access_audit_receipt(actor=reviewer, role=role, action=UPDATE_ACTION, old_value=_role_state(role),
                                        new_value=_role_state(role), reason=reason)
    except IntegrityError as exc:
        raise CustomRoleConflict("role_exists") from exc
    return role.pk


def set_custom_role_status(*, actor, role_id, active, expected_active, reason):
    """Activate or deactivate a custom role. Deactivation removes its permissions on the next request and ends
    every holder's earlier sessions (D-83); the assignments themselves are kept."""
    role_id, reason = _id(role_id, "role_id"), clean_reason(reason)
    if type(active) is not bool or type(expected_active) is not bool:
        raise CustomRoleInvalid({"active": "invalid"})
    _precheck(actor, write=True)
    with writer_atomic():
        reviewer, *_ = _locked_authority(actor)
        role = _locked_role(role_id)
        if not is_custom_role(role):
            raise CustomRoleConflict("not_custom")
        if role.is_active is not expected_active:
            raise CustomRoleConflict("state_changed")
        if role.is_active is active:
            raise CustomRoleConflict("no_change")
        holders = list(Account.objects.using(DEFAULT_DB_ALIAS).select_for_update()
                       .filter(pk__in=AccountRole.objects.using(DEFAULT_DB_ALIAS).filter(role=role).values("account_id"))
                       .order_by("account_id").values_list("pk", flat=True))
        old = _role_state(role)
        Role.objects.using(DEFAULT_DB_ALIAS).filter(pk=role.pk).update(is_active=active)
        role.refresh_from_db(using=DEFAULT_DB_ALIAS)
        record_access_audit_receipt(actor=reviewer, role=role, action=ACTIVATE_ACTION if active else DEACTIVATE_ACTION,
                                    old_value=old, new_value=_role_state(role), reason=reason)
        for account_id in holders:
            session_revocation.advance(account_id)
    return role.pk


def delete_custom_role(*, actor, role_id, expected_role_name, reason):
    """Delete an inactive custom role that nothing references (no history is ever rewritten)."""
    role_id, reason = _id(role_id, "role_id"), clean_reason(reason)
    if type(expected_role_name) is not str:
        raise CustomRoleInvalid({"expected_role_name": "invalid"})
    _precheck(actor, write=True)
    with writer_atomic():
        reviewer, *_ = _locked_authority(actor)
        role = _locked_role(role_id)
        if not is_custom_role(role):
            raise CustomRoleConflict("not_custom")
        if role.role_name != expected_role_name:
            raise CustomRoleConflict("state_changed")
        if role.is_active:
            raise CustomRoleConflict("role_active")  # deactivate first
        if role_has_references(role):
            raise CustomRoleConflict("has_history")
        old = _role_state(role)
        deleted, _ = Role.objects.using(DEFAULT_DB_ALIAS).filter(pk=role.pk, is_active=False).delete()
        if deleted != 1:
            raise RoleChangeUnavailable("The role could not be deleted.")
        record_access_audit_receipt(actor=reviewer, action=DELETE_ACTION, old_value=old, new_value=None, reason=reason)
    return role_id


# ---- Assignment ---------------------------------------------------------------------------------------

def _change_assignment(*, actor, target_id, role_id, assign, expected_present, reason):
    target_id, role_id, reason = _id(target_id, "account_id"), _id(role_id, "role_id"), clean_reason(reason)
    if type(expected_present) is not bool or expected_present is assign:
        raise RoleChangeConflict("state_changed")  # assigning confirms absence; revoking confirms presence
    _precheck(actor, write=True)
    ordinary = ordinary_assignment_mode()
    if actor.pk == target_id and not ordinary:
        raise RoleChangeConflict("protected_account")  # never the actor's own roles (before catalogue v2.7)
    with writer_atomic():
        reviewer, accounts, assignments, held = _locked_authority(actor, (target_id,))
        target = accounts[target_id]
        if not is_eligible_account(target):
            raise RoleChangeDenied("The account is not an eligible school account.")
        role = _locked_role(role_id)
        if not is_custom_role(role):
            raise CustomRoleConflict("not_custom")
        # Dormant assignments count too: a disabled Admin role is still a protected profile.
        persisted = set(Role.objects.using(DEFAULT_DB_ALIAS).filter(
            pk__in={a.role_id for a in assignments if a.account_id == target_id}).values_list("role_name", flat=True))
        if persisted & PROTECTED_HOLDER_ROLES and not ordinary:
            raise CustomRoleConflict("protected_account")
        if not held[target_id] & BASE_ROLE_NAMES:
            raise CustomRoleConflict("not_eligible")
        current = next((a for a in assignments if a.account_id == target_id and a.role_id == role.pk), None)
        if (current is not None) is not expected_present:
            raise RoleChangeConflict("state_changed")
        if assign:
            if not role.is_active:
                raise CustomRoleConflict("role_inactive")
            row = AccountRole.objects.using(DEFAULT_DB_ALIAS).create(account=target, role=role, assigned_by=reviewer)
            record_access_audit_receipt(actor=reviewer, target=target, role=role, action=ASSIGN_ACTION, old_value=None,
                                        new_value=snapshot(target_id, role, row.pk), reason=reason)
        else:
            removed = current.pk
            deleted, _ = AccountRole.objects.using(DEFAULT_DB_ALIAS).filter(
                pk=removed, account_id=target_id, role_id=role.pk).delete()
            if deleted != 1:
                raise RoleChangeUnavailable("The role assignment could not be changed.")
            record_access_audit_receipt(actor=reviewer, target=target, role=role, action=REVOKE_ACTION,
                                        old_value=snapshot(target_id, role, removed), new_value=None, reason=reason)
        session_revocation.advance(target_id)  # D-83: privilege changes end every earlier session
    return {"account_id": target_id, "role_id": role.pk, "assigned": assign}


def assign_custom_role(*, actor, target_id, role_id, reason, expected_present=False):
    return _change_assignment(actor=actor, target_id=target_id, role_id=role_id, assign=True,
                              expected_present=expected_present, reason=reason)


def revoke_custom_role(*, actor, target_id, role_id, reason, expected_present=True):
    return _change_assignment(actor=actor, target_id=target_id, role_id=role_id, assign=False,
                              expected_present=expected_present, reason=reason)
