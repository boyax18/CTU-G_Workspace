"""WF-03.03 role-bound individual Grant API — isolated review profiles only.

A read hint is never authorization. The durable writer locks all actor,
target, role, permission and governance state inside a single transaction.
"""
from django.conf import settings
from django.db import DatabaseError
from rest_framework import exceptions
from rest_framework.response import Response

from apps.accounts.models import Account
from apps.accounts.registration_review_api import (
    RegistrationReviewAPI, ReviewAPIUnavailable, ReviewBurstThrottle,
    ReviewListThrottle, _full_name,
)
from .delegation import (
    ACCOUNT_PERMISSION_MANAGE, DelegationPolicyUnavailable,
    PermissionManagementDenied, PermissionManagementValidationError,
    delegation_scope_or_reason, is_framework_only_role, is_reserved_role, ordinary_management_enabled,
    ordinary_mode_or_none, requires_role,
)
from .executor.client import enabled as executor_enabled
from .models import (
    AccountPermission, AccountPermissionRoleScope, AccountRole, Permission, Role, RolePermission,
)
from .mutations import AccountGrantStateConflict, grant_account_permission_for_role
from .ordinary_role_runtime import (
    ORDINARY_ROLE_NAMES, runtime_enforcement_enabled, verified_ordinary_roles_for,
)
from .technical_admin import has_technical_authority
from .writer_boundary import WriterBoundaryUnavailable
from .audit import AUDIT_REASON_CODES
from .custom_roles import custom_delegation_enabled, custom_role_may_hold, is_custom_role

MAX_ID = 2_147_483_647
MAX_PERMISSIONS = 1024


def _custom_names(names):
    """MT-03: custom role names a target may hold while remaining an ordinary target (reviewed switch only)."""
    if not custom_delegation_enabled():
        return set()
    return {name for name in names if is_custom_role(Role(role_name=name))}


def _directory(actor):
    """Approved, active, non-framework accounts; the actor too under catalogue v2.7 (self-overrides of ordinary codes)."""
    accounts = Account.objects.filter(request_status="Approved", is_active=True, is_staff=False, is_superuser=False)
    return accounts if ordinary_mode_or_none() else accounts.exclude(pk=actor.pk)


def _eligible_target(actor, account_id):
    if type(account_id) is not int or not 1 <= account_id <= MAX_ID:
        raise exceptions.NotFound()
    target = _directory(actor).filter(pk=account_id).select_related("profile").first()
    if target is None:
        raise exceptions.NotFound()
    return target


def _role_names_and_instances(target):
    return list(Role.objects.filter(
        account_assignments__account=target, is_active=True,
    ).order_by("role_name", "role_id"))


def _appointment_missing(target, role):
    return role.role_name in ORDINARY_ROLE_NAMES and (
        not runtime_enforcement_enabled() or role.role_name not in verified_ordinary_roles_for(target.pk))


def _grant_state(actor, target, role, permission, target_all_role_names, ordinary=None):
    """UI hint only: (allowed, restriction reason) for an Allow of ``permission`` scoped to ``role``."""
    if ordinary is None:
        ordinary = ordinary_mode_or_none()
    if ordinary:
        # Catalogue v2.7: any active role of the target except the framework-only roles; appointment evidence
        # is still required for Treasurer and SSG Advisor scopes.
        if role is None or is_framework_only_role(role.role_name):
            return False, "framework_role"
        scope, reason = delegation_scope_or_reason(actor, permission, ACCOUNT_PERMISSION_MANAGE)
        if scope is None:
            return False, reason
        if is_custom_role(role) and not custom_role_may_hold(role, permission):
            return False, "custom_boundary"
        if _appointment_missing(target, role):
            return False, "appointment_required"
        return True, None
    if role is None or is_reserved_role(role.role_name):
        return False, "reserved_role"
    scope, reason = delegation_scope_or_reason(actor, permission, ACCOUNT_PERMISSION_MANAGE)
    if scope is None:
        return False, reason
    custom = _custom_names(target_all_role_names)
    if (not target_all_role_names - custom or not target_all_role_names <= (scope.role_names | custom)):
        return False, "account_not_eligible"
    if role.role_name not in scope.role_names and not custom_role_may_hold(role, permission):
        return False, "role_not_eligible"
    if _appointment_missing(target, role):
        return False, "appointment_required"
    return True, None


def _grant_allowed(actor, target, role, permission, target_all_role_names):
    return _grant_state(actor, target, role, permission, target_all_role_names)[0]


def _row_restriction(actor, target, active_roles, permission, all_names, can_write, ordinary=None):
    """The first reason no Allow can be offered for this permission (display only)."""
    if not can_write:
        return [], "mutations_off"
    if not active_roles:
        return [], "account_not_eligible"
    allowed, reasons = [], []
    for role in active_roles:
        ok, why = _grant_state(actor, target, role, permission, all_names, ordinary)
        if ok:
            allowed.append(role.pk)
        else:
            reasons.append(why)
    if allowed:
        return allowed, None
    order = ("service_inactive", "governance", "blocked", "unclassified", "not_delegated", "no_authority",
             "account_not_eligible", "appointment_required", "role_not_eligible", "custom_boundary",
             "framework_role", "reserved_role")
    return [], next((r for r in order if r in reasons), "role_not_eligible")


class AccountGrantAPI(RegistrationReviewAPI):
    def review_gate_open(self):
        return getattr(settings, "WORKSPACE_WF0303_ACCOUNT_GRANTS_ENABLED", False) is True

    def initial(self, request, *args, **kwargs):
        # No account-permission protocols for the protected executor/profile.
        if (executor_enabled() and
                getattr(settings, "WORKSPACE_WF03_EXECUTOR_ACCOUNT_WRITES_ENABLED", False) is not True):
            raise ReviewAPIUnavailable()
        return super().initial(request, *args, **kwargs)

    def require_technical(self, request):
        actor = self.require_actor(request, ACCOUNT_PERMISSION_MANAGE)
        if not has_technical_authority(actor, ACCOUNT_PERMISSION_MANAGE):
            raise exceptions.PermissionDenied("Technical Super Admin authority required.")
        return actor

    def handle_exception(self, exc):
        if isinstance(exc, AccountGrantStateConflict):
            return Response({"error": {"code": "state_changed",
                                       "message": "Account permissions changed; reload first."}}, status=409)
        if isinstance(exc, (DelegationPolicyUnavailable, WriterBoundaryUnavailable, DatabaseError)):
            exc = ReviewAPIUnavailable()
        elif isinstance(exc, PermissionManagementDenied):
            exc = exceptions.PermissionDenied()
        elif isinstance(exc, PermissionManagementValidationError):
            exc = exceptions.ValidationError("Invalid account permission change.")
        return super().handle_exception(exc)


class AccountGrantSearchView(AccountGrantAPI):
    http_method_names = ["get", "head", "options"]
    throttle_classes = [ReviewListThrottle]

    def get(self, request):
        actor = self.require_technical(request)
        if set(request.query_params) != {"q"}:
            raise exceptions.ValidationError("Search by CTU-G ID.")
        q = request.query_params.get("q", "")
        if type(q) is not str or not 3 <= len(q.strip()) <= 64 or q != q.strip():
            raise exceptions.ValidationError("Provide a CTU-G ID prefix (3-64 characters).")
        # Protected, bounded directory; never expose pending/disabled/framework accounts.
        accounts = list(_directory(actor).filter(school_id__istartswith=q)
                        .select_related("profile").order_by("school_id", "account_id")[:21])
        return Response({"accounts": [
            {"account_id": a.pk, "ctug_id": a.school_id, "full_name": _full_name(a) or "Name unavailable"}
            for a in accounts[:20]
        ], "has_next": len(accounts) > 20})


class AccountGrantDetailView(AccountGrantAPI):
    http_method_names = ["get", "head", "options"]
    throttle_classes = [ReviewListThrottle]

    def get(self, request, account_id):
        actor = self.require_technical(request)
        if request.query_params:
            raise exceptions.ValidationError("Unsupported query fields.")
        target = _eligible_target(actor, account_id)
        active_roles = _role_names_and_instances(target)
        all_names = set(AccountRole.objects.filter(account=target).values_list("role__role_name", flat=True))
        roles = [{"role_id": role.pk, "role_name": role.role_name} for role in active_roles]
        permissions = list(Permission.objects.select_related("service").order_by(
            "permission_code", "permission_id",
        )[:MAX_PERMISSIONS + 1])
        if len(permissions) > MAX_PERMISSIONS:
            raise ReviewAPIUnavailable()
        active = {item.permission_id: item for item in AccountPermission.objects.filter(
            account=target, is_active=True,
        )}
        # Scope table existence is required BEFORE the API can be switched on;
        # the missing-migration condition is converted into 503, not a bypass.
        scopes = dict(AccountPermissionRoleScope.objects.filter(
            account_permission__account=target,
        ).values_list("account_permission_id", "role_id"))
        can_write = (getattr(settings, "WORKSPACE_WF0303_ACCOUNT_GRANT_MUTATIONS_ENABLED", False) is True
                     and getattr(settings, "WORKSPACE_WF0303_SCOPED_GRANT_EVALUATION_ENABLED", False) is True)
        ordinary = ordinary_mode_or_none()
        # Display only (ACM-04 effective-result explanation): the held active roles whose active bindings carry
        # each permission. Runtime authorization stays in the evaluator (role context, appointments, Explicit Deny).
        inherited = {}
        for permission_id, role_id in RolePermission.objects.filter(
                role__in=active_roles, is_active=True).order_by("role__role_name", "role_id").values_list(
                "permission_id", "role_id"):
            inherited.setdefault(permission_id, []).append(role_id)
        rows = []
        for permission in permissions:
            binding = active.get(permission.pk)
            scope_role_id = scopes.get(binding.pk) if binding is not None else None
            allowed_role_ids, restriction = ([], None) if binding is not None else _row_restriction(
                actor, target, active_roles, permission, all_names, can_write, ordinary)
            rows.append({
                "permission_id": permission.pk,
                "permission_code": permission.permission_code,
                "permission_name": permission.permission_name,
                "service_code": permission.service.service_code,
                "effect": binding.effect if binding is not None else None,
                "scope_role_id": scope_role_id,
                "grant_role_ids": allowed_role_ids,
                "inherited_role_ids": inherited.get(permission.pk, []),
                "requires_role": requires_role(permission),
                "restriction": restriction,
            })
        return Response({"account": {
            "account_id": target.pk, "ctug_id": target.school_id,
            "full_name": _full_name(target) or "Name unavailable", "roles": roles,
        }, "permissions": rows})


class AccountGrantChangeView(AccountGrantAPI):
    http_method_names = ["post", "options"]
    throttle_classes = [ReviewBurstThrottle]

    def post(self, request, account_id, permission_id):
        actor = self.require_technical(request)
        if (getattr(settings, "WORKSPACE_WF0303_ACCOUNT_GRANT_MUTATIONS_ENABLED", False) is not True
                or getattr(settings, "WORKSPACE_WF0303_SCOPED_GRANT_EVALUATION_ENABLED", False) is not True):
            raise ReviewAPIUnavailable()
        body = request.data
        if (type(body) is not dict or set(body) not in ({"role_id", "expected_active"}, {"role_id", "expected_active", "reason"})
                or type(body["role_id"]) is not int or not 1 <= body["role_id"] <= MAX_ID
                or body["expected_active"] is not False
                or ("reason" in body and (type(body["reason"]) is not str or body["reason"] not in AUDIT_REASON_CODES))):
            raise exceptions.ValidationError("Provide the selected role and an inactive expected state.")
        ordinary_management_enabled()  # a configured but unavailable v2.7 policy refuses as unavailable (503)
        target = _eligible_target(actor, account_id)
        permission = Permission.objects.select_related("service").filter(pk=permission_id).first()
        role = Role.objects.filter(pk=body["role_id"], is_active=True).first()
        if permission is None or role is None or type(permission_id) is not int or not 1 <= permission_id <= MAX_ID:
            raise exceptions.NotFound()
        all_names = set(AccountRole.objects.filter(account=target).values_list("role__role_name", flat=True))
        if (not AccountRole.objects.filter(account=target, role=role).exists()
                or not _grant_allowed(actor, target, role, permission, all_names)):
            raise exceptions.PermissionDenied()
        changed = grant_account_permission_for_role(
            actor=actor, target=target, role=role,
            permission=permission, expected_active=body["expected_active"],
            reason=body.get("reason", "permission_change"),
        )
        return Response({"account_id": target.pk, "permission_id": permission.pk,
                         "role_id": role.pk, "effect": "Grant", "changed": bool(changed)})
