"""WF-03.02 staged role-permission management API (isolated review modes ONLY).

This API is deliberately NOT mounted by config.urls. Display does not imply
mutation authorization; existing delegated mutation services are the sole
write path, with their transaction, actor, policy, writer, and audit guards.
"""

from django.conf import settings
from django.db import DatabaseError
from rest_framework import exceptions
from rest_framework.response import Response

from apps.accounts.registration_review_api import (
    RegistrationReviewAPI, ReviewAPIUnavailable, ReviewBurstThrottle, ReviewListThrottle,
)
from .delegation import (
    ROLE_PERMISSION_MANAGE, DelegationPolicyUnavailable, PermissionManagementDenied,
    PermissionManagementValidationError, is_framework_only_role, is_governance_permission,
    delegation_scope_or_reason, is_reserved_role, ordinary_management_enabled, ordinary_mode_or_none,
    permission_class, requires_role,
)
from .executor.client import enabled as executor_enabled
from .models import AccountRole, Permission, Role, RolePermission
from .mutations import RolePermissionStateConflict, grant_role_permission, revoke_role_permission
from .technical_admin import has_technical_authority
from .writer_boundary import WriterBoundaryUnavailable
from .audit import AUDIT_REASON_CODES
from .custom_roles import custom_role_may_hold, is_custom_role

MAX_ROLES = 128
MAX_PERMISSIONS = 1024
MAX_ID = 2_147_483_647


def _get_role(role_id):
    if type(role_id) is not int or not 1 <= role_id <= MAX_ID:
        raise exceptions.NotFound()
    role = Role.objects.filter(pk=role_id).first()
    if role is None:
        raise exceptions.NotFound()
    return role


def _get_permission(permission_id):
    if type(permission_id) is not int or not 1 <= permission_id <= MAX_ID:
        raise exceptions.NotFound()
    permission = Permission.objects.select_related('service').filter(pk=permission_id).first()
    if permission is None:
        raise exceptions.NotFound()
    return permission


def _change_state(actor, role, permission, actor_role_ids, allow_mutation, ordinary=None):
    """UI hint only: (change_allowed, restriction reason). The mutation service reauthorizes inside its locks."""
    if not allow_mutation:
        return False, 'mutations_off'
    if ordinary is None:
        ordinary = ordinary_mode_or_none()
    if ordinary:
        # Catalogue v2.7: every active role except the framework-only roles, the actor's own roles included.
        if is_framework_only_role(role.role_name):
            return False, 'framework_role'
        if not role.is_active:
            return False, 'inactive_role'
        scope, reason = delegation_scope_or_reason(actor, permission, ROLE_PERMISSION_MANAGE)
        if scope is None:
            return False, reason
        if is_custom_role(role) and not custom_role_may_hold(role, permission):
            return False, 'custom_boundary'
        return True, None
    if is_reserved_role(role.role_name):
        return False, 'reserved_role'
    if not role.is_active:
        return False, 'inactive_role'
    if role.pk in actor_role_ids:
        return False, 'own_role'
    scope, reason = delegation_scope_or_reason(actor, permission, ROLE_PERMISSION_MANAGE)
    if scope is None:
        return False, reason
    # MT-03: a custom role is eligible only for base-role ordinary codes under the reviewed switch.
    if role.role_name in scope.role_names or custom_role_may_hold(role, permission):
        return True, None
    return False, 'custom_boundary' if is_custom_role(role) else 'role_not_eligible'


def _change_allowed(actor, role, permission, actor_role_ids, allow_mutation):
    return _change_state(actor, role, permission, actor_role_ids, allow_mutation)[0]


def _classification(permission, ordinary):
    """The permission's management class (display only): v2.7 classification, else the legacy namespaces."""
    if ordinary:
        return permission_class(permission)
    return 'governance' if is_governance_permission(permission) else 'ordinary'


def _protection(role, permission, change_allowed, classification='ordinary'):
    """Why a permission cannot be changed for this role (display only; the service decides)."""
    if classification != 'ordinary':
        return classification  # governance, blocked or unclassified: never manageable
    if is_custom_role(role) and not custom_role_may_hold(role, permission):
        return 'custom_boundary'
    return None if change_allowed else 'restricted'


class RolePermissionAPI(RegistrationReviewAPI):
    """Inherit explicit CSRF, safe JSON parser, rate limits and no-store headers."""

    def review_gate_open(self):
        return getattr(settings, 'WORKSPACE_WF0302_ROLE_PERMISSIONS_ENABLED', False) is True

    def initial(self, request, *args, **kwargs):
        # The executor's current role-permission contract has not been approved
        # for this new browser API. Refuse reads AND writes under that profile.
        if executor_enabled():
            raise ReviewAPIUnavailable()
        return super().initial(request, *args, **kwargs)

    def require_technical(self, request):
        actor = self.require_actor(request, ROLE_PERMISSION_MANAGE)
        if not has_technical_authority(actor, ROLE_PERMISSION_MANAGE):
            raise exceptions.PermissionDenied('Technical Super Admin authority required.')
        return actor

    def handle_exception(self, exc):
        if isinstance(exc, RolePermissionStateConflict):
            return Response({'error': {'code': 'state_changed',
                                       'message': 'Reload permission assignments before changing them.'}}, status=409)
        if isinstance(exc, DelegationPolicyUnavailable):
            exc = ReviewAPIUnavailable()
        elif isinstance(exc, PermissionManagementDenied):
            exc = exceptions.PermissionDenied()
        elif isinstance(exc, PermissionManagementValidationError):
            exc = exceptions.ValidationError('Invalid permission change.')
        elif isinstance(exc, (WriterBoundaryUnavailable, DatabaseError)):
            exc = ReviewAPIUnavailable()
        return super().handle_exception(exc)


class RolePermissionRolesView(RolePermissionAPI):
    http_method_names = ['get', 'head', 'options']
    throttle_classes = [ReviewListThrottle]

    def get(self, request):
        self.require_technical(request)
        if request.query_params:
            raise exceptions.ValidationError('Unsupported query fields.')
        roles = list(Role.objects.order_by('role_name', 'role_id')[:MAX_ROLES + 1])
        if len(roles) > MAX_ROLES:
            raise ReviewAPIUnavailable()
        # Catalogue v2.7: only the framework-only roles stay protected (read only) here.
        protected = is_framework_only_role if ordinary_mode_or_none() else is_reserved_role
        return Response({'roles': [
            {'role_id': role.pk, 'role_name': role.role_name, 'is_active': role.is_active,
             'protected': protected(role.role_name),
             'kind': 'custom' if is_custom_role(role) else 'system'} for role in roles
        ]})


class RolePermissionListView(RolePermissionAPI):
    http_method_names = ['get', 'head', 'options']
    throttle_classes = [ReviewListThrottle]

    def get(self, request, role_id):
        actor = self.require_technical(request)
        if request.query_params:
            raise exceptions.ValidationError('Unsupported query fields.')
        role = _get_role(role_id)
        all_permissions = list(Permission.objects.select_related('service')
                               .order_by('permission_code', 'permission_id')[:MAX_PERMISSIONS + 1])
        if len(all_permissions) > MAX_PERMISSIONS:
            raise ReviewAPIUnavailable()
        bound_ids = set(RolePermission.objects.filter(role=role, is_active=True)
                        .values_list('permission_id', flat=True))
        actor_role_ids = set(AccountRole.objects.filter(account=actor).values_list('role_id', flat=True))
        allow_mutation = getattr(settings, 'WORKSPACE_WF0302_ROLE_PERMISSION_MUTATIONS_ENABLED', False) is True
        ordinary = ordinary_mode_or_none()
        results = []
        for permission in all_permissions:
            allowed, restriction = _change_state(actor, role, permission, actor_role_ids, allow_mutation, ordinary)
            classification = _classification(permission, ordinary)
            results.append({
                'permission_id': permission.pk, 'permission_code': permission.permission_code,
                'permission_name': permission.permission_name, 'service_code': permission.service.service_code,
                'service_name': permission.service.service_name, 'description': permission.description or None,
                'assigned': permission.pk in bound_ids, 'change_allowed': allowed,
                'classification': classification, 'requires_role': requires_role(permission),
                'protection': _protection(role, permission, allowed, classification), 'restriction': restriction})
        # Accounts whose effective access a role-wide change affects (display only; shown before confirmation).
        holders = (AccountRole.objects.filter(role=role, account__is_active=True)
                   .values('account_id').distinct().count())
        return Response({'role_id': role.pk, 'role_name': role.role_name, 'holder_count': holders,
                         'model': 'ordinary_classification' if ordinary else 'per_service',
                         'permissions': results})


class RolePermissionChangeView(RolePermissionAPI):
    http_method_names = ['post', 'options']
    throttle_classes = [ReviewBurstThrottle]

    def post(self, request, role_id, permission_id, action):
        actor = self.require_technical(request)
        if getattr(settings, 'WORKSPACE_WF0302_ROLE_PERMISSION_MUTATIONS_ENABLED', False) is not True:
            raise ReviewAPIUnavailable()
        if action not in ('grant', 'revoke'):
            raise exceptions.NotFound()
        body = request.data
        # MT-03: an optional fixed audit reason code (never free text); the default keeps the WF-03.02 contract.
        if (type(body) is not dict or set(body) not in ({'expected_active'}, {'expected_active', 'reason'})
                or type(body['expected_active']) is not bool
                or ('reason' in body and (type(body['reason']) is not str or body['reason'] not in AUDIT_REASON_CODES))):
            raise exceptions.ValidationError('Provide expected_active as a boolean and an optional reason code.')
        reason = body.get('reason', 'permission_change')
        ordinary_management_enabled()  # a configured but unavailable v2.7 policy refuses as unavailable (503)
        role = _get_role(role_id)
        permission = _get_permission(permission_id)
        # These fast checks are only an early refusal. The existing mutation
        # service repeats the authoritative checks after locking DB state.
        actor_role_ids = set(AccountRole.objects.filter(account=actor).values_list('role_id', flat=True))
        if not _change_allowed(actor, role, permission, actor_role_ids, True):
            raise exceptions.PermissionDenied('Permission assignment not allowed.')
        present = RolePermission.objects.filter(role=role, permission=permission, is_active=True).exists()
        if present is not body['expected_active'] or present is (action == 'grant'):
            return Response({'error': {'code': 'state_changed',
                                       'message': 'Reload permission assignments before changing them.'}}, status=409)
        if action == 'grant':
            changed = grant_role_permission(actor=actor, role=role, permission=permission, reason=reason,
                                            expected_active=body['expected_active'])
        else:
            changed = revoke_role_permission(actor=actor, role=role, permission=permission, reason=reason,
                                             expected_active=body['expected_active'])
        return Response({'role_id': role.pk, 'permission_id': permission.pk,
                         'active': action == 'grant', 'changed': bool(changed)})
