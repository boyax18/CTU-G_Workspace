"""Read-only launcher readiness checks for MT-03, MT-04 and the catalogue v2.5/v2.6 delegations (R1).

Owner-authorized correction (3 Dec 2026): scripts/ctug_dev_preflight.py calls evaluate() after Django setup, and
config.dev_features keeps every feature whose check reports a failure, or cannot run, OFF (backend switches unset,
frontend flags "0"), listing the reasons in the launcher diagnostics.

Each check verifies, for its feature:
- the database migrations (no pending migration of the feature's apps, and the managed tables exist);
- the permission catalogue (the pinned catalogue revision validates, and every stored definition is exactly the
  catalogue definition in an active service);
- the required role bindings (every catalogue default binding is active; no binding to any other predefined role);
- the local-development authorization and activation (the owner's authorization record for the pinned revision,
  and the append-only receipts that the local provisioning command writes).

Nothing here writes, locks, creates, repairs or grants: plain SELECTs, the migration graph and table
introspection. It is not an authorization decision; Django still decides every request.
"""

from django.apps import apps
from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, connections

from .catalogue import validation_v2_4 as v24
from .catalogue import validation_v2_5 as v25
from .catalogue import validation_v2_6 as v26
from .catalogue.validation_v2 import validate_manifest
from .custom_roles import CUSTOM_ROLES_CODE, is_custom_role
from .models import AccessAuditLog, Permission, Role, RolePermission

TECHNICAL = "Technical Super Admin"
SIGNATURE_CODE = "clearance.signatures.self.manage"
PROVISIONING_REASON = "permission_change"


def _pending_migrations(app_labels):
    from django.db.migrations.executor import MigrationExecutor
    executor = MigrationExecutor(connections[DEFAULT_DB_ALIAS])
    plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
    return [f"{migration.app_label}.{migration.name}" for migration, _backwards in plan
            if migration.app_label in app_labels]


def _migration_failures(app_labels):
    pending = _pending_migrations(app_labels)
    if pending:
        return [f"migration {name} is not applied" for name in pending]
    tables = set(connections[DEFAULT_DB_ALIAS].introspection.table_names())
    wanted = {model._meta.db_table for label in app_labels
              for model in apps.get_app_config(label).get_models(include_auto_created=True) if model._meta.managed}
    return [f"table {name} is missing" for name in sorted(wanted - tables)]


def _catalogue(module, error, label):
    try:
        module.require_local_development_authorization()
        return module.validate_catalogue().data, []
    except error:
        return None, [f"catalogue {label} or the owner's local-development authorization does not validate"]


def _definition_failures(data, code):
    """The stored row and the failures of its definition against the validated catalogue."""
    definition = next((p for p in data["permissions"] if p["permission_code"] == code), None)
    if definition is None:
        return None, [f"{code} is not defined by the validated catalogue"]
    row = Permission.objects.using(DEFAULT_DB_ALIAS).select_related("service").filter(permission_code=code).first()
    if row is None:
        return None, [f"permission {code} is not provisioned"]
    stored = (row.service.service_code, row.permission_name, row.module_name, row.action_name, row.description)
    expected = tuple(definition[key] for key in ("service_code", "permission_name", "module_name", "action_name",
                                                 "description"))
    failures = [] if stored == expected else [f"permission {code} differs from the catalogue definition"]
    if not row.service.is_active:
        failures.append(f"service {row.service.service_code} is inactive")
    return row, failures


DELEGATED_GRANT, DELEGATED_REVOKE = "role_permission.grant", "role_permission.revoke"


def _delegated_changes(row, role_names):
    """{role name: last delegated action} of the audited delegated role-permission changes of ``row`` (v2.6)."""
    if not role_names:
        return {}
    latest = {}
    for name, action in (AccessAuditLog.objects.using(DEFAULT_DB_ALIAS)
                         .filter(permission=row, role__role_name__in=role_names,
                                 action__in=(DELEGATED_GRANT, DELEGATED_REVOKE))
                         .order_by("pk").values_list("role__role_name", "action")):
        latest[name] = action
    return latest


def _binding_failures(data, row, *, custom_roles_allowed, delegated_roles=frozenset()):
    """Every catalogue default binding active; no binding to another predefined role (custom roles only when the
    reviewed delegation may legitimately have created them). A predefined role the reviewed v2.6 policy names for
    this code may differ from the defaults only when its last audited delegated change explains the difference."""
    code = row.permission_code
    expected = {b["role_name"] for b in data["default_bindings"] if b["permission_code"] == code}
    bindings = list(RolePermission.objects.using(DEFAULT_DB_ALIAS).select_related("role").filter(permission=row))
    active = {b.role.role_name for b in bindings if b.is_active and b.role.is_active}
    delegated = _delegated_changes(row, delegated_roles)
    failures = [f"{code} is not actively bound to {name}" for name in sorted(expected - active)
                if delegated.get(name) != DELEGATED_REVOKE]
    foreign = sorted({b.role.role_name for b in bindings if b.role.role_name not in expected
                      and not (custom_roles_allowed and is_custom_role(b.role))
                      and not (b.role.role_name in delegated_roles and delegated.get(b.role.role_name) == DELEGATED_GRANT)})
    failures += [f"{code} is bound to a role outside the catalogue defaults ({name})" for name in foreign]
    return expected, failures


def _receipt_failures(row, roles, permission_event, binding_event):
    """The append-only receipts written by the authorized local provisioning command."""
    receipts = set(AccessAuditLog.objects.using(DEFAULT_DB_ALIAS)
                   .filter(permission=row, action__in=(permission_event, binding_event), reason=PROVISIONING_REASON)
                   .values_list("action", "role__role_name"))
    expected = {(permission_event, None)} | {(binding_event, name) for name in roles}
    if not expected <= receipts:
        return [f"the provisioning receipts for {row.permission_code} are incomplete (not provisioned by the "
                "authorized local command)"]
    return []


def _technical_profile_failures(extra_codes):
    """The composite Technical Super Admin profile: active role holding the six core codes and the extras."""
    role = Role.objects.using(DEFAULT_DB_ALIAS).filter(role_name=TECHNICAL).first()
    if role is None or not role.is_active:
        return [f"the {TECHNICAL} role is missing or inactive"]
    held = set(RolePermission.objects.using(DEFAULT_DB_ALIAS)
               .filter(role=role, is_active=True, permission__service__is_active=True)
               .values_list("permission__permission_code", flat=True))
    core = tuple(validate_manifest().data["composition"]["application_super_admin"]["required_effective_permissions"])
    return [f"{TECHNICAL} does not hold {code}" for code in (*core, *extra_codes) if code not in held]


def check_mt03_access_control():
    from .management.commands import provision_access_control_mt03_mt04_local_dev as provision
    failures = _migration_failures(("accounts", "access_control"))
    data, catalogue = _catalogue(v24, v24.CatalogueV24ValidationError, "v2.4")
    if catalogue:
        return failures + catalogue
    row, problems = _definition_failures(data, CUSTOM_ROLES_CODE)
    failures += problems
    if row is not None:
        roles, problems = _binding_failures(data, row, custom_roles_allowed=False)  # governance: never a custom role
        failures += problems
        failures += _receipt_failures(row, roles, provision.PERMISSION_EVENT, provision.BINDING_EVENT)
    return failures + _technical_profile_failures((CUSTOM_ROLES_CODE,))


def check_mt04_signatures():
    from .management.commands import provision_access_control_mt03_mt04_local_dev as provision
    failures = _migration_failures(("signatures", "clearance"))
    data, catalogue = _catalogue(v24, v24.CatalogueV24ValidationError, "v2.4")
    if catalogue:
        return failures + catalogue
    row, problems = _definition_failures(data, SIGNATURE_CODE)
    failures += problems
    if row is not None:
        # Custom roles may hold it only through the reviewed v2.5 delegation (custom roles only); a binding to any
        # other predefined role (for example Student) is outside the authorized state.
        # Catalogue v2.6: an Instructor binding may differ only through an audited delegated change.
        roles, problems = _binding_failures(data, row, custom_roles_allowed=True,
                                            delegated_roles=v26.delegable_roles(SIGNATURE_CODE))
        failures += problems
        failures += _receipt_failures(row, roles, provision.PERMISSION_EVENT, provision.BINDING_EVENT)
    return failures


def v25_provisioning_failures():
    """The stored v2.5 state only (definition, binding, receipts, profile); no configuration is consulted."""
    from .management.commands import provision_access_control_v2_5_delegation_local_dev as provision
    data, failures = _catalogue(v25, v25.CatalogueV25ValidationError, "v2.5")
    if failures:
        return failures
    row, failures = _definition_failures(data, v25.DELEGATE_CLEARANCE_CODE)
    if row is not None:
        roles, problems = _binding_failures(data, row, custom_roles_allowed=False)
        failures += problems
        failures += _receipt_failures(row, roles, provision.PERMISSION_EVENT, provision.BINDING_EVENT)
    return failures + _technical_profile_failures((CUSTOM_ROLES_CODE, v25.DELEGATE_CLEARANCE_CODE))


def check_v25_clearance_delegation():
    from .delegation import DelegationPolicyUnavailable, approved_scope
    failures = v25_provisioning_failures()
    if any(reason.startswith("catalogue ") for reason in failures):
        return failures
    # The running configuration must be exactly the reviewed custom-roles-only policy (the preflight loads the
    # candidate settings, so this verifies what the server will run).
    try:
        configured = getattr(settings, "ACCESS_CONTROL_DELEGATION_POLICY", {})
        reviewed = v25.policy_as_settings()
        if configured == v26.policy_as_settings():
            return failures  # the v2.6 superset; check_v26_ordinary_delegation verifies it and its provisioning
        scope = approved_scope("clearance")
        if (configured != reviewed or scope.role_names or scope.permission_codes != frozenset({SIGNATURE_CODE})
                or getattr(settings, "ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED", False) is not True):
            failures.append("the configured delegation policy is not exactly the reviewed custom-roles-only policy")
    except DelegationPolicyUnavailable:
        failures.append("the reviewed delegation policy is not configured")
    return failures


def check_v26_ordinary_delegation():
    from .management.commands import provision_access_control_v2_6_delegation_local_dev as provision
    from .delegation import DelegationPolicyUnavailable, approved_scope
    data, failures = _catalogue(v26, v26.CatalogueV26ValidationError, "v2.6")
    if failures:
        return failures
    row, failures = _definition_failures(data, v26.DELEGATE_ACADEMIC_CODE)
    if row is not None:
        roles, problems = _binding_failures(data, row, custom_roles_allowed=False)
        failures += problems
        failures += _receipt_failures(row, roles, provision.PERMISSION_EVENT, provision.BINDING_EVENT)
    failures += _technical_profile_failures((CUSTOM_ROLES_CODE, v25.DELEGATE_CLEARANCE_CODE, v26.DELEGATE_ACADEMIC_CODE))
    # Every delegable code must be stored, in its active service; the running policy must be exactly the reviewed one.
    for service, codes in v26.CODE_ROLES.items():
        for code in codes:
            _row, problems = _definition_failures(data, code)
            failures += problems
    try:
        configured = getattr(settings, "ACCESS_CONTROL_DELEGATION_POLICY", {})
        narrowed = {code: approved_scope(service, code).role_names
                    for service, codes in v26.CODE_ROLES.items() for code in codes}
        if (configured != v26.policy_as_settings()
                or narrowed != {code: frozenset(roles) for codes in v26.CODE_ROLES.values() for code, roles in codes.items()}
                or getattr(settings, "ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED", False) is not True):
            failures.append("the configured delegation policy is not exactly the reviewed v2.6 policy")
    except DelegationPolicyUnavailable:
        failures.append("the reviewed v2.6 delegation policy is not configured")
    return failures


CHECKS = {
    "mt03_access_control": check_mt03_access_control,
    "mt04_signatures": check_mt04_signatures,
    "v25_clearance_delegation": check_v25_clearance_delegation,
    "v26_ordinary_delegation": check_v26_ordinary_delegation,
}


def check(name):
    """Failure reasons of one named check; an unknown name or an error is a failure (fail closed)."""
    function = CHECKS.get(name)
    if function is None:
        return ["unknown database prerequisite (kept off)"]
    try:
        return [str(reason) for reason in function()]
    except Exception as exc:  # noqa: BLE001 -- any error means "cannot be verified": the feature stays off
        return [f"could not be verified ({exc.__class__.__name__}); kept off"]


def evaluate(names):
    """{name: [failure reasons]} for the preflight; an empty list means the prerequisite is verified."""
    return {name: check(name) for name in names}
