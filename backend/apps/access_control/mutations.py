"""Internal permission mutations; no endpoints, provisioning, or role assignment.

Every operation owns a durable primary-database transaction. The existing
access_control Service is a conservative management mutex; it is never created.
"""

from contextlib import contextmanager
from dataclasses import dataclass

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, transaction

from apps.accounts.fields import CurrentTimestamp
from apps.accounts.models import Account

from . import audit
from .delegation import (
    ACCOUNT_PERMISSION_MANAGE, GOVERNANCE_SERVICE, ROLE_PERMISSION_MANAGE,
    DelegationPolicyUnavailable, PermissionManagementDenied,
    PermissionManagementValidationError, approved_scope, is_framework_only_role, is_protected_permission,
    is_reserved_role, ordinary_management_enabled, ordinary_scope, require_delegation, require_governance_authority,
)
from .models import AccountPermission, AccountPermissionRoleScope, AccountRole, Permission, Role, RolePermission, Service
from .writer_boundary import WriterBoundaryUnavailable, require_verified_writer, writer_atomic


def _pk(value, model):
    if (not isinstance(value, model) or value._state.adding or value._state.db != DEFAULT_DB_ALIAS
            or type(value.pk) is not int or not 1 <= value.pk <= 2_147_483_647):
        raise PermissionManagementValidationError("Use existing persisted primary-database references.")
    return value.pk


def _reason(value):
    if value is not None and (type(value) is not str or value not in audit.AUDIT_REASON_CODES):
        raise PermissionManagementValidationError("Use a supported non-sensitive audit reason code.")


@dataclass(frozen=True)
class _Context:
    actor: Account
    permission: Permission
    role: Role | None
    target: Account | None


@contextmanager
def _management_context(actor, permission, management_code, *, role=None, target=None):
    # P3C6A: fail closed before ORM validation or acquiring a transaction.
    if management_code == ROLE_PERMISSION_MANAGE:
        require_verified_writer("role_permission.change")
    elif management_code == ACCOUNT_PERMISSION_MANAGE:
        require_verified_writer("account_permission.change")
    else:
        require_verified_writer(None)  # Invalid management codes always fail.
    actor_id, permission_id = _pk(actor, Account), _pk(permission, Permission)
    role_id = _pk(role, Role) if role is not None else None
    target_id = _pk(target, Account) if target is not None else None
    # Catalogue v2.7: ordinary-permission management by classification (owner-authorized, local development only).
    # Self-targeted overrides of ordinary codes and changes to the actor's own roles are then allowed; governance,
    # blocked and unclassified codes and the framework-only Technical Super Admin role never are.
    ordinary = ordinary_management_enabled()
    if target_id == actor_id and not ordinary:
        raise PermissionManagementDenied("Self-targeted permission mutations are prohibited.")

    with writer_atomic():
        connection = transaction.get_connection(DEFAULT_DB_ALIAS)
        if connection.vendor != "mysql" or connection.isolation_level != "read committed":
            raise DelegationPolicyUnavailable("Trusted mutations require primary MySQL READ COMMITTED isolation.")
        initial = Permission.objects.using(DEFAULT_DB_ALIAS).select_related("service").filter(pk=permission_id).first()
        if initial is None:
            raise PermissionManagementValidationError("The referenced permission does not exist.")
        if is_protected_permission(initial, ordinary):
            raise PermissionManagementDenied("Governance permissions cannot be changed through ordinary services.")
        scope = (ordinary_scope(initial, management_code) if ordinary
                 else approved_scope(initial.service.service_code, initial.permission_code))
        governance = Service.objects.using(DEFAULT_DB_ALIAS).filter(service_code=GOVERNANCE_SERVICE).first()
        if governance is None or governance.service_code != GOVERNANCE_SERVICE:
            raise PermissionManagementDenied("The governance catalogue is unavailable.")

        # All service-managed writes share the governance mutex. Parent locks
        # also serialize absent-row creation; unique constraints remain the final
        # protection against writers that do not follow this protocol.
        service_ids = {initial.service_id, governance.pk}
        services = {row.pk: row for row in Service.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(pk__in=service_ids).order_by("service_id")}
        service = services.get(initial.service_id)
        if service is None or not service.is_active or not services[governance.pk].is_active or service.service_code != scope.service_code:
            raise PermissionManagementDenied("Active unchanged services are required.")
        permissions = list(Permission.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(
            pk=permission_id,
        ).order_by("permission_id"))
        if not permissions or permissions[0].service_id != service.pk:
            raise PermissionManagementDenied("Permission scope changed; reevaluate the operation.")
        current_permission = permissions[0]
        current_permission.service = service
        if is_protected_permission(current_permission, ordinary):
            raise PermissionManagementDenied("Governance permissions are protected.")
        # Lock catalogue definitions of both authority checks, not just their grants.
        list(Permission.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(
            permission_code__in=[management_code, scope.authority_permission],
        ).order_by("permission_id").values_list("pk", flat=True))

        account_ids = {actor_id} | ({target_id} if target_id is not None else set())
        accounts = {row.pk: row for row in Account.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(
            pk__in=account_ids,
        ).only("account_id", "is_active", "request_status", "is_staff", "is_superuser").order_by("account_id")}
        if set(accounts) != account_ids:
            raise PermissionManagementValidationError("An account reference no longer exists.")
        locked_actor = accounts[actor_id]
        assignments = list(AccountRole.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(
            account_id__in=account_ids,
        ).order_by("account_role_id"))
        role_ids = {row.role_id for row in assignments} | ({role_id} if role_id is not None else set())
        roles = {row.pk: row for row in Role.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(pk__in=role_ids).order_by("role_id")}
        actor_role_ids = {row.role_id for row in assignments if row.account_id == actor_id}
        list(RolePermission.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(
            role_id__in=actor_role_ids,
        ).order_by("role_permission_id").values_list("pk", flat=True))
        list(AccountPermission.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(
            account_id=actor_id,
        ).order_by("account_permission_id").values_list("pk", flat=True))

        require_governance_authority(locked_actor, management_code)
        checked_scope = require_delegation(locked_actor, current_permission, management_code)
        if checked_scope != scope:
            raise PermissionManagementDenied("Delegation policy changed; reevaluate the operation.")
        locked_role, locked_target = None, None
        if role_id is not None:
            locked_role = roles.get(role_id)
            if locked_role is None:
                raise PermissionManagementValidationError("The role reference no longer exists.")
            # MT-03 (owner decision 3): a custom role is a delegation target ONLY for base-role ordinary codes
            # while the reviewed custom-role switch is on; every other check here still applies.
            from .custom_roles import custom_role_may_hold, is_custom_role
            if ordinary:
                # v2.7: every active role except the framework-only roles, including the actor's own roles; a
                # custom role holds only classified ordinary codes (custom_role_may_hold).
                eligible = (locked_role.is_active and not is_framework_only_role(locked_role.role_name)
                            and (not is_custom_role(locked_role)
                                 or custom_role_may_hold(locked_role, current_permission)))
            else:
                in_scope = (locked_role.role_name in scope.role_names
                            or custom_role_may_hold(locked_role, current_permission))
                eligible = not (not locked_role.is_active or is_reserved_role(locked_role.role_name) or not in_scope
                                or (management_code == ROLE_PERMISSION_MANAGE and role_id in actor_role_ids))
            if not eligible:
                raise PermissionManagementDenied("The role is not an eligible independent delegation target.")
        if target_id is not None:
            locked_target = accounts[target_id]
            target_roles = [roles[row.role_id] for row in assignments if row.account_id == target_id]
            active_names = {row.role_name for row in target_roles if row.is_active}
            # MT-03: an account holding custom roles stays an ordinary target (its base role must be in scope).
            from .custom_roles import custom_delegation_enabled, is_custom_role
            custom_names = ({row.role_name for row in target_roles if row.is_active and is_custom_role(row)}
                            if custom_delegation_enabled() else set())
            if ordinary:
                # v2.7: any approved, active, non-framework account holding an active role, the actor included.
                refused = (not locked_target.is_active or locked_target.request_status != "Approved"
                           or locked_target.is_staff or locked_target.is_superuser or not active_names)
            else:
                refused = (not locked_target.is_active or locked_target.request_status != "Approved" or not active_names
                           or not active_names - custom_names or not active_names <= (scope.role_names | custom_names)
                           or any(is_reserved_role(row.role_name) for row in target_roles))
            if refused:
                raise PermissionManagementDenied("The account is not an eligible ordinary delegation target.")
        yield _Context(locked_actor, current_permission, locked_role, locked_target)


class RolePermissionStateConflict(Exception):
    """The selected role-permission binding changed since the caller read it."""


def _role_snapshot(row):
    return {"role_permission_id": row.pk, "role_id": row.role_id,
            "permission_id": row.permission_id, "is_active": row.is_active}


def _change_role_permission(*, actor, role, permission, enable, reason, expected_active=None):
    # A browser's previous observation is only a concurrency precondition, not
    # authorization. Recheck it after acquiring the role-permission row lock.
    if expected_active is not None and type(expected_active) is not bool:
        raise PermissionManagementValidationError("expected_active must be a boolean.")
    from .executor.client import LOCAL, remote_call
    # Do not discard the browser's locked-state precondition at the mTLS
    # boundary. The executor rechecks it after taking the database row lock.
    wire = {"actor_id": _pk(actor, Account), "role_id": _pk(role, Role),
            "permission_id": _pk(permission, Permission), "reason": reason}
    if expected_active is not None:
        wire["expected_active"] = expected_active
    remote = remote_call("role_permission.grant" if enable else "role_permission.revoke", wire)
    if remote is not LOCAL:
        return remote
    with _management_context(actor, permission, ROLE_PERMISSION_MANAGE, role=role) as context:
        _reason(reason)
        row = RolePermission.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(role=context.role, permission=context.permission).first()
        if expected_active is not None and bool(row is not None and row.is_active) != expected_active:
            raise RolePermissionStateConflict("The role permission changed; reload before continuing.")
        if row is None and not enable or row is not None and row.is_active == enable:
            changed = False
        else:
            old = _role_snapshot(row) if row is not None else None
            if row is None:
                row = RolePermission.objects.using(DEFAULT_DB_ALIAS).create(
                    role=context.role, permission=context.permission, is_active=True, granted_by=context.actor,
                )
            else:
                row.is_active = enable
                fields = ["is_active"]
                if enable:
                    row.granted_by, row.granted_at = context.actor, CurrentTimestamp()
                    fields += ["granted_by", "granted_at"]
                row.save(using=DEFAULT_DB_ALIAS, update_fields=fields)
            audit.record_access_audit(actor=context.actor, role=context.role, permission=context.permission,
                action="role_permission.grant" if enable else "role_permission.revoke",
                old_value=old, new_value=_role_snapshot(row), reason=reason)
            changed = True
    return changed


def grant_role_permission(*, actor, role, permission, reason="permission_change", expected_active=None):
    """Create/enable one approved ordinary role grant; return changed after commit."""
    _pk(role, Role)
    return _change_role_permission(actor=actor, role=role, permission=permission, enable=True, reason=reason, expected_active=expected_active)


def revoke_role_permission(*, actor, role, permission, reason="permission_change", expected_active=None):
    """Disable an existing role grant; never insert an inactive placeholder."""
    _pk(role, Role)
    return _change_role_permission(actor=actor, role=role, permission=permission, enable=False, reason=reason, expected_active=expected_active)


def _override_snapshot(row):
    return {"account_permission_id": row.pk, "account_id": row.account_id,
            "permission_id": row.permission_id, "effect": row.effect, "is_active": row.is_active}


def _change_account_override(*, actor, target, permission, effect, deactivate, reason):
    from .executor.client import LOCAL, remote_call
    operation = "account_permission.deactivate" if deactivate else "account_permission." + str(effect).lower()
    remote = remote_call(operation, {"actor_id": _pk(actor, Account), "target_id": _pk(target, Account),
                                   "permission_id": _pk(permission, Permission), "reason": reason})
    if remote is not LOCAL:
        return remote
    if effect not in {"Grant", "Deny", None} or (not deactivate and effect is None):
        raise PermissionManagementValidationError("Use the Grant or Deny operation.")
    with _management_context(actor, permission, ACCOUNT_PERMISSION_MANAGE, target=target) as context:
        _reason(reason)
        row = AccountPermission.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(account=context.target, permission=context.permission).first()
        if (deactivate and (row is None or not row.is_active)) or (not deactivate and row is not None and row.is_active and row.effect == effect):
            changed = False
        else:
            old = _override_snapshot(row) if row is not None else None
            if row is None:
                row = AccountPermission.objects.using(DEFAULT_DB_ALIAS).create(
                    account=context.target, permission=context.permission, effect=effect, is_active=True, assigned_by=context.actor,
                )
            else:
                row.is_active = not deactivate
                row.updated_at = CurrentTimestamp()
                fields = ["is_active", "updated_at"]
                if not deactivate:
                    row.effect, row.assigned_by = effect, context.actor
                    fields += ["effect", "assigned_by"]
                row.save(using=DEFAULT_DB_ALIAS, update_fields=fields)
            action = (f"account_permission.{row.effect.lower()}.deactivate" if deactivate else f"account_permission.{effect.lower()}")
            audit.record_access_audit(actor=context.actor, target=context.target, permission=context.permission,
                action=action, old_value=old, new_value=_override_snapshot(row), reason=reason)
            changed = True
    return changed


def grant_account_permission(*, actor, target, permission, reason="permission_change"):
    """Create/enable Grant, including a reviewed change from Deny to Grant."""
    _pk(target, Account)
    return _change_account_override(actor=actor, target=target, permission=permission, effect="Grant", deactivate=False, reason=reason)


def deny_account_permission(*, actor, target, permission, reason="permission_change"):
    """Create/enable an explicit Deny; this is distinct from revoking a role grant."""
    _pk(target, Account)
    return _change_account_override(actor=actor, target=target, permission=permission, effect="Deny", deactivate=False, reason=reason)


def deactivate_account_override(*, actor, target, permission, reason="permission_change"):
    """Disable Grant or Deny. Disabling Deny can increase access and is fully gated."""
    _pk(target, Account)
    return _change_account_override(actor=actor, target=target, permission=permission, effect=None, deactivate=True, reason=reason)


class AccountGrantStateConflict(Exception):
    """A direct Grant was changed since its last loaded snapshot."""


def grant_account_permission_for_role(*, actor, target, role, permission,
                                      expected_active=False, reason="permission_change"):
    """WF-03.03: a single explicitly role-scoped individual Grant.

    Uses the existing governance/approved-delegation locks and append-only
    audit. NEVER uses an unscoped legacy Grant as authority in role-context
    mode. The auxiliary scope row and permission override commit atomically.
    """
    if type(expected_active) is not bool or expected_active is not False:
        raise PermissionManagementValidationError("Require an inactive expected state.")
    if (getattr(settings, "WORKSPACE_WF0303_ACCOUNT_GRANT_MUTATIONS_ENABLED", False) is not True
            or getattr(settings, "WORKSPACE_WF0303_SCOPED_GRANT_EVALUATION_ENABLED", False) is not True):
        raise DelegationPolicyUnavailable("Individual role-scoped Grants are not enabled.")
    from apps.accounts.active_role_context import context_enabled
    from .executor.client import enabled as executor_enabled
    from .ordinary_role_runtime import (
        ORDINARY_ROLE_NAMES, runtime_enforcement_enabled, verified_ordinary_roles_for,
    )
    if not context_enabled():
        raise WriterBoundaryUnavailable("An active role context is required for scoped Grants.")
    if executor_enabled():
        from .executor.runtime import active_operation
        operation = "account_permission.scoped_grant"
        if active_operation() != operation:
            if getattr(settings, "WORKSPACE_WF03_EXECUTOR_ACCOUNT_WRITES_ENABLED", False) is not True:
                raise WriterBoundaryUnavailable("Scoped Grant executor integration is disabled.")
            from apps.accounts.active_role_context import selected_scope
            from .executor.client import LOCAL, remote_call
            selected = selected_scope()
            actor_id = _pk(actor, Account)
            if selected is None or selected.account_id != actor_id or type(selected.role_id) is not int:
                raise WriterBoundaryUnavailable("An authenticated role context is required.")
            remote = remote_call(operation, {
                "actor_id": actor_id, "target_id": _pk(target, Account),
                "role_id": _pk(role, Role), "permission_id": _pk(permission, Permission),
                "reason": reason, "selected_role_id": selected.role_id,
                "expected_active": expected_active,
            })
            if remote is not LOCAL:
                return remote
    # On the executor, the role scope is rechecked and bound by the dispatcher
    # inside the signed, ledger-owned transaction before this local body runs.
    _pk(target, Account)
    _pk(role, Role)
    with _management_context(actor, permission, ACCOUNT_PERMISSION_MANAGE,
                             role=role, target=target) as context:
        _reason(reason)
        assigned = AccountRole.objects.using(DEFAULT_DB_ALIAS).filter(
            account=context.target, role=context.role, role__is_active=True,
        ).exists()
        if not assigned:
            raise PermissionManagementDenied("The specified target role is not assigned and active.")
        if context.role.role_name in ORDINARY_ROLE_NAMES and (
            not runtime_enforcement_enabled()
            or context.role.role_name not in verified_ordinary_roles_for(context.target.pk)
        ):
            raise PermissionManagementDenied("The ordinary-role appointment is not verified.")
        current = AccountPermission.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(
            account=context.target, permission=context.permission,
        ).first()
        if current is not None and current.is_active:
            raise AccountGrantStateConflict("The account override changed; reload first.")
        previous = _override_snapshot(current) if current is not None else None
        if current is None:
            current = AccountPermission.objects.using(DEFAULT_DB_ALIAS).create(
                account=context.target, permission=context.permission,
                effect="Grant", is_active=True, assigned_by=context.actor,
            )
        else:
            current.effect = "Grant"
            current.is_active = True
            current.assigned_by = context.actor
            current.updated_at = CurrentTimestamp()
            current.save(using=DEFAULT_DB_ALIAS, update_fields=[
                "effect", "is_active", "assigned_by", "updated_at",
            ])
        scope_row = AccountPermissionRoleScope.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(
            account_permission=current,
        ).first()
        if scope_row is None:
            AccountPermissionRoleScope.objects.using(DEFAULT_DB_ALIAS).create(
                account_permission=current, role=context.role,
            )
        else:
            scope_row.role = context.role
            scope_row.save(using=DEFAULT_DB_ALIAS, update_fields=["role"])
        # The role FK records the new bound context without modifying the
        # separately pinned audit snapshot field allowlist.
        audit.record_access_audit(
            actor=context.actor, target=context.target, role=context.role,
            permission=context.permission, action="account_permission.grant",
            old_value=previous, new_value=_override_snapshot(current), reason=reason,
        )
    return True


class AccountRestrictionStateConflict(Exception):
    """The observed override or role scope changed before a locked write."""


def change_account_restriction(*, actor, target, permission, action,
                               expected_effect, expected_scope_role_id,
                               reason="permission_change"):
    """WF-03.04: Deny, revoke a direct Grant, or remove an explicit Deny.

    Denies are account-wide under the existing evaluator, even if a person
    switches roles. Removing a Grant or a Deny deactivates the same override,
    NOT a role permission. Only approved delegated, non-governance codes and
    ordinary targets may be changed. A scoped-Grant's mapping is cleared in
    the same durable MySQL transaction; the old role is retained on the audit
    receipt. This function never silently enables an existing Grant.
    """
    if type(action) is not str or action not in {"deny", "revoke_grant", "remove_deny"}:
        raise PermissionManagementValidationError("Unsupported restriction action.")
    if (expected_effect is not None and
            (type(expected_effect) is not str or expected_effect not in {"Grant", "Deny"})):
        raise PermissionManagementValidationError("Invalid expected override effect.")
    if (expected_scope_role_id is not None and
            (type(expected_scope_role_id) is not int or not 1 <= expected_scope_role_id <= 2_147_483_647)):
        raise PermissionManagementValidationError("Invalid expected role scope.")
    if (getattr(settings, "WORKSPACE_WF0304_ACCOUNT_RESTRICTION_MUTATIONS_ENABLED", False) is not True
            or getattr(settings, "WORKSPACE_WF0303_SCOPED_GRANT_EVALUATION_ENABLED", False) is not True):
        raise DelegationPolicyUnavailable("Account restrictions are not enabled.")
    from apps.accounts.active_role_context import context_enabled
    from .executor.client import enabled as executor_enabled
    if not context_enabled():
        raise WriterBoundaryUnavailable("An active role context is required for restrictions.")
    if executor_enabled():
        from .executor.runtime import active_operation
        operation = "account_permission.restrict"
        if active_operation() != operation:
            if getattr(settings, "WORKSPACE_WF03_EXECUTOR_ACCOUNT_WRITES_ENABLED", False) is not True:
                raise WriterBoundaryUnavailable("Restriction executor integration is disabled.")
            from apps.accounts.active_role_context import selected_scope
            from .executor.client import LOCAL, remote_call
            selected = selected_scope()
            actor_id = _pk(actor, Account)
            if selected is None or selected.account_id != actor_id or type(selected.role_id) is not int:
                raise WriterBoundaryUnavailable("An authenticated role context is required.")
            remote = remote_call(operation, {
                "actor_id": actor_id, "target_id": _pk(target, Account),
                "permission_id": _pk(permission, Permission), "reason": reason,
                "selected_role_id": selected.role_id, "action": action,
                "expected_effect": expected_effect,
                "expected_scope_role_id": expected_scope_role_id,
            })
            if remote is not LOCAL:
                return remote
    _pk(target, Account)
    # _management_context rechecks exact actor authority, delegation and
    # approved target state *while holding the governance transaction lock*.
    with _management_context(actor, permission, ACCOUNT_PERMISSION_MANAGE, target=target) as context:
        _reason(reason)
        row = AccountPermission.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(
            account=context.target, permission=context.permission,
        ).first()
        mapping = None
        if row is not None:
            mapping = AccountPermissionRoleScope.objects.using(DEFAULT_DB_ALIAS).select_for_update().filter(
                account_permission=row,
            ).first()
        actual_effect = row.effect if row is not None and row.is_active else None
        actual_role_id = mapping.role_id if actual_effect == "Grant" and mapping is not None else None
        if actual_effect != expected_effect or actual_role_id != expected_scope_role_id:
            raise AccountRestrictionStateConflict("The override changed; reload before continuing.")
        if (action == "deny" and actual_effect == "Deny") or (
            action == "revoke_grant" and actual_effect != "Grant"
        ) or (action == "remove_deny" and actual_effect != "Deny"):
            raise AccountRestrictionStateConflict("The selected action is no longer available.")
        old = _override_snapshot(row) if row is not None else None
        old_role = Role.objects.using(DEFAULT_DB_ALIAS).filter(pk=actual_role_id).first() if actual_role_id else None
        if row is None:
            # Only the explicit Deny operation may create an override.
            if action != "deny":
                raise AccountRestrictionStateConflict("No active override exists.")
            row = AccountPermission.objects.using(DEFAULT_DB_ALIAS).create(
                account=context.target, permission=context.permission,
                effect="Deny", is_active=True, assigned_by=context.actor,
            )
        else:
            row.is_active = action == "deny"
            row.updated_at = CurrentTimestamp()
            update_fields = ["is_active", "updated_at"]
            if action == "deny":
                row.effect, row.assigned_by = "Deny", context.actor
                update_fields += ["effect", "assigned_by"]
            row.save(using=DEFAULT_DB_ALIAS, update_fields=update_fields)
        if mapping is not None:
            # Role-scoped grant data must NOT outlive its Grant as a stale
            # authorization hint. Removal is transactional with the audit.
            mapping.delete(using=DEFAULT_DB_ALIAS)
        audit_action = {
            "deny": "account_permission.deny",
            "revoke_grant": "account_permission.grant.deactivate",
            "remove_deny": "account_permission.deny.deactivate",
        }[action]
        audit.record_access_audit(
            actor=context.actor, target=context.target, role=old_role,
            permission=context.permission, action=audit_action,
            old_value=old, new_value=_override_snapshot(row), reason=reason,
        )
    return True
