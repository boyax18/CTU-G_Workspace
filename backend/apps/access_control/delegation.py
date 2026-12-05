"""Explicit proposed delegation contracts; absent approval always denies.

ACCESS_CONTROL_DELEGATION_POLICY is server configuration, never request data.
No policy or catalogue rows are installed by importing or using this module.

Catalogue v2.7 (owner-authorized 4 Dec 2026, local development only, independent review OPEN): when
ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY equals validation_v2_7.policy_as_settings(), the per-service allowlist is
replaced by the catalogue classification (validation_v2_7.classify): every stored permission classified "ordinary"
is manageable with the exact management permission (access_control.role_permissions.manage or
access_control.account_permissions.manage) through the composite Technical Super Admin profile. Governance, blocked
and unclassified permissions and the framework-only Technical Super Admin role are never manageable. Absent policy:
the legacy per-service scopes apply unchanged; any other value refuses (never a silent fallback).
"""

from dataclasses import dataclass
import re
import unicodedata

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DEFAULT_DB_ALIAS

from apps.accounts.models import Account

from .models import Permission
from .technical_admin import has_technical_authority

ROLE_PERMISSION_MANAGE = "access_control.role_permissions.manage"
ACCOUNT_PERMISSION_MANAGE = "access_control.account_permissions.manage"
MANAGEMENT_CODES = frozenset((ROLE_PERMISSION_MANAGE, ACCOUNT_PERMISSION_MANAGE))
GOVERNANCE_SERVICE = "access_control"
ORDINARY_MANAGEMENT_SETTING = "ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY"


class PermissionManagementDenied(PermissionDenied):
    pass


class DelegationPolicyUnavailable(PermissionManagementDenied):
    pass


class PermissionManagementValidationError(ValidationError):
    pass


def _normalized(value):
    text = "".join(char for char in unicodedata.normalize("NFKD", value) if not unicodedata.combining(char))
    return re.sub(r"[\W_]+", "", text.casefold())


def is_reserved_role(role_name):
    return _normalized(role_name) in {"admin", "superadmin", "technicalsuperadmin"}


def is_framework_only_role(role_name):
    """Catalogue v2.7: roles only the Django framework superuser procedure grants, revokes or configures."""
    return _normalized(role_name) in {"superadmin", "technicalsuperadmin"}


def is_governance_permission(permission):
    """Legacy (v2.5/v2.6) namespace protection: every accounts and access-control code. Catalogue v2.7 uses
    permission_class instead, which keeps only the root governance namespaces as a backstop."""
    reserved = {"accesscontrol", "accounts", "auth", "authentication", "authorization", "security", "governance", "admin"}
    return any(_normalized(value) in reserved for value in (
        permission.service.service_code,
        permission.module_name,
        permission.permission_code.split(".", 1)[0],
    ))


@dataclass(frozen=True)
class ApprovedDelegationScope:
    service_code: str
    authority_permission: str
    permission_codes: frozenset[str]
    role_names: frozenset[str]
    # None for the service-wide scope; the exact code when approved_scope narrowed it (catalogue v2.6).
    permission_code: str | None = None
    # Catalogue v2.7: True for a classification scope (authority_permission is then the exact management code).
    ordinary: bool = False


def _policy_error():
    raise DelegationPolicyUnavailable("An explicit reviewed delegation scope is required.")


def _strings(value, limit, max_length, *, allow_empty=False):
    if type(value) not in (list, tuple, frozenset) or not (0 if allow_empty else 1) <= len(value) <= limit:
        _policy_error()
    if any(type(item) is not str or not item.strip() or len(item) > max_length for item in value):
        _policy_error()
    if len(frozenset(value)) != len(value):
        _policy_error()
    return frozenset(value)


def approved_scope(service_code, permission_code=None):
    """Validate reviewed configuration and return an immutable service scope.

    Required entry: authority_permission, permission_codes, role_names; optional: code_role_names.
    A catalogue row or permission possession alone never creates a scope.

    An EMPTY role_names list (catalogue v2.5, owner decision 3 Dec 2026: custom roles only) names no predefined
    role and therefore makes no predefined role binding and no account an eligible target; only an active custom
    role may then receive a listed code, through custom_roles.custom_role_may_hold. It only narrows a scope.

    code_role_names (catalogue v2.6) maps a listed code to the SUBSET of role_names that is eligible for that code
    (for example a code whose service also requires the Instructor role). It can only narrow: every key must be a
    listed code and every name must be in role_names. With ``permission_code`` the returned scope carries the
    narrowed role names of exactly that code; without it, the service-wide names.
    """
    registry = getattr(settings, "ACCESS_CONTROL_DELEGATION_POLICY", {})
    if type(registry) is not dict or not registry or len(registry) > 128:
        _policy_error()
    result = None
    for code, entry in registry.items():
        if type(code) is not str or len(code) > 100 or not re.fullmatch(r"[a-z][a-z0-9_]*", code):
            _policy_error()
        required = {"authority_permission", "permission_codes", "role_names"}
        if type(entry) is not dict or set(entry) not in (required, required | {"code_role_names"}):
            _policy_error()
        authority = entry["authority_permission"]
        if type(authority) is not str or authority != f"access_control.delegate.{code}" or len(authority) > 150:
            _policy_error()
        permissions = _strings(entry["permission_codes"], 1024, 150)
        roles = _strings(entry["role_names"], 100, 50, allow_empty=True)
        if any(not re.fullmatch(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+", item) for item in permissions):
            _policy_error()
        if any(is_reserved_role(name) for name in roles):
            _policy_error()
        narrowed = {}
        if "code_role_names" in entry:
            per_code = entry["code_role_names"]
            if type(per_code) is not dict or not 1 <= len(per_code) <= len(permissions):
                _policy_error()
            for listed, names in per_code.items():
                if type(listed) is not str or listed not in permissions:
                    _policy_error()
                names = _strings(names, 100, 50, allow_empty=True)
                if not names <= roles:
                    _policy_error()
                narrowed[listed] = names
        if code == service_code:
            if permission_code is None:
                result = ApprovedDelegationScope(code, authority, permissions, roles)
            elif type(permission_code) is str and permission_code in permissions:
                result = ApprovedDelegationScope(code, authority, permissions, narrowed.get(permission_code, roles),
                                                 permission_code)
            else:
                raise PermissionManagementDenied("The permission is outside the reviewed delegation scope.")
    if result is None:
        _policy_error()
    return result


def ordinary_management_enabled():
    """Catalogue v2.7 ordinary-permission management is configured and verified.

    False when the setting is absent or empty (the legacy per-service scopes apply). A configured value that is not
    exactly the reviewed policy, an unvalidated catalogue or owner authorization, or the protected executor raises
    DelegationPolicyUnavailable: every ordinary change is then refused, never widened or silently narrowed.
    """
    configured = getattr(settings, ORDINARY_MANAGEMENT_SETTING, None)
    if configured is None or configured == {}:
        return False
    from .catalogue import validation_v2_7 as v27
    if type(configured) is not dict or configured != v27.policy_as_settings() or not v27.runtime_authorized():
        raise DelegationPolicyUnavailable("The reviewed ordinary-permission management policy is unavailable.")
    from .executor.client import enabled as executor_enabled
    if executor_enabled():
        raise DelegationPolicyUnavailable("Ordinary-permission management is not available to the protected executor.")
    return True


def permission_class(permission):
    """"ordinary", "governance", "blocked" or "unclassified" for a stored permission (v2.7 classification).

    A stored service, module or code prefix in a root governance namespace is governance whatever the catalogue says
    (backstop); otherwise the validated catalogue's classification of the exact code under the stored service.
    """
    from .catalogue import validation_v2_7 as v27
    if v27.in_governance_namespace(permission.service.service_code, permission.module_name,
                                   permission.permission_code.split(".", 1)[0]):
        return "governance"
    return v27.classify(permission.permission_code, permission.service.service_code)


def is_protected_permission(permission, ordinary):
    """Never manageable in the given mode: v2.7 anything not classified ordinary, else the legacy namespaces."""
    return permission_class(permission) != "ordinary" if ordinary else is_governance_permission(permission)


def ordinary_scope(permission, management_code):
    """The v2.7 scope of one classified ordinary permission (no actor authority is checked here)."""
    if management_code not in MANAGEMENT_CODES:
        raise PermissionManagementDenied("An explicit management permission is required.")
    if permission_class(permission) != "ordinary":
        raise PermissionManagementDenied("Only permissions the catalogue classifies as ordinary can be managed.")
    return ApprovedDelegationScope(permission.service.service_code, management_code,
                                   frozenset({permission.permission_code}), frozenset(), permission.permission_code,
                                   ordinary=True)


def management_scope(permission, management_code=None):
    """The scope one change is checked against: the v2.7 classification when enabled, else the legacy policy."""
    if ordinary_management_enabled():
        return ordinary_scope(permission, management_code)
    return approved_scope(permission.service.service_code, permission.permission_code)


def require_governance_authority(actor, permission_code):
    """Use the existing evaluator and require the proposed catalogue placement."""
    entry = Permission.objects.using(DEFAULT_DB_ALIAS).select_related("service").filter(permission_code=permission_code).first()
    if (
        entry is None or entry.permission_code != permission_code
        or entry.service.service_code != GOVERNANCE_SERVICE
        or not entry.service.is_active or not has_technical_authority(actor, permission_code)
    ):
        raise PermissionManagementDenied("Explicit active management/delegation authority is required.")


def require_delegation(actor, permission, management_code=None):
    """Deny-by-default check for one actual permission and its approved service.

    Mutation services must additionally lock authorization state and validate
    recipients. This read-only check alone is not permission to perform writes.
    Under catalogue v2.7 the authority is ``management_code`` itself (required; any other value refuses).
    """
    for value, model in ((actor, Account), (permission, Permission)):
        if not isinstance(value, model) or value._state.adding or value._state.db != DEFAULT_DB_ALIAS or type(value.pk) is not int:
            raise PermissionManagementDenied("Trusted persisted references are required.")
    current = Permission.objects.using(DEFAULT_DB_ALIAS).select_related("service").filter(pk=permission.pk).first()
    ordinary = ordinary_management_enabled()
    if current is None or not current.service.is_active or is_protected_permission(current, ordinary):
        raise PermissionManagementDenied("The permission is not eligible for ordinary delegation.")
    scope = management_scope(current, management_code)
    require_governance_authority(actor, scope.authority_permission)
    return scope


# Display only: ordinary account-management codes whose Accounts services ALSO require the actor to hold the active
# School Admin (Admin) role (apps.accounts.registration_review_api.RegistrationReviewAPI.require_actor, inherited by the
# account directory and status views). A grant to another role is stored and audited but has no effect there; the UI
# says so instead of presenting it as working. The service rule itself is unchanged (object-level authorization).
SCHOOL_ADMIN_SERVICE_CODES = frozenset((
    "accounts.registration_requests.read", "accounts.registration_requests.approve",
    "accounts.registration_requests.reject", "accounts.school_accounts.read", "accounts.school_accounts.suspend",
    "accounts.school_accounts.activate",
))


def requires_role(permission):
    """The role a service's object-level rule additionally requires for this permission (display only), or None."""
    return "Admin" if permission.permission_code in SCHOOL_ADMIN_SERVICE_CODES else None


# Display-only explanations (never authorization; the locked mutation services decide every write).
RESTRICTION_REASONS = frozenset({
    "mutations_off", "service_inactive", "governance", "not_delegated", "reserved_role", "inactive_role",
    "own_role", "role_not_eligible", "custom_boundary", "account_not_eligible", "appointment_required",
    # Catalogue v2.7 ordinary-permission management.
    "framework_role", "blocked", "unclassified", "no_authority",
})


def ordinary_mode_or_none():
    """Display helper: True/False for the configured mode, None when a configured v2.7 policy is unavailable."""
    try:
        return ordinary_management_enabled()
    except DelegationPolicyUnavailable:
        return None


def delegation_scope_or_reason(actor, permission, management_code=None):
    """(scope, None) when ``actor`` may delegate ``permission`` under the reviewed policy, else (None, reason)."""
    if not permission.service.is_active:
        return None, "service_inactive"
    ordinary = ordinary_mode_or_none()
    if not ordinary and is_governance_permission(permission):
        return None, "governance"
    if ordinary is None:
        return None, "not_delegated"
    if ordinary:
        kind = permission_class(permission)
        if kind != "ordinary":
            return None, kind if kind in ("governance", "blocked") else "unclassified"
    try:
        return require_delegation(actor, permission, management_code), None
    except (PermissionManagementDenied, PermissionManagementValidationError):
        return None, "no_authority" if ordinary else "not_delegated"
