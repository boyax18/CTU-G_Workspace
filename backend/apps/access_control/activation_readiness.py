"""Read-only launcher readiness checks for MT-03, MT-04, the catalogue v2.5/v2.6 delegations and the catalogue v2.7
ordinary-permission management (R1).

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
from .catalogue import validation_v2_7 as v27
from .catalogue.canonical import amended_roles
from .catalogue.validation_v2 import validate_manifest
from .custom_roles import CUSTOM_ROLES_CODE, is_custom_role
from .models import AccessAuditLog, Permission, Role, RolePermission, Service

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


def _binding_failures(data, row, *, custom_roles_allowed, delegated_roles=frozenset(), optional_roles=frozenset()):
    """Every catalogue default binding active; no binding to another predefined role (custom roles only when the
    reviewed delegation may legitimately have created them). A predefined role the reviewed v2.6 policy names for
    this code may differ from the defaults only when its last audited delegated change explains the difference.
    ``optional_roles`` (the owner-approved canonical default bindings outside the pinned catalogue revision) may hold
    the code without an audited change, and need not."""
    code = row.permission_code
    expected = {b["role_name"] for b in data["default_bindings"] if b["permission_code"] == code}
    bindings = list(RolePermission.objects.using(DEFAULT_DB_ALIAS).select_related("role").filter(permission=row))
    active = {b.role.role_name for b in bindings if b.is_active and b.role.is_active}
    delegated = _delegated_changes(row, delegated_roles)
    failures = [f"{code} is not actively bound to {name}" for name in sorted(expected - active)
                if delegated.get(name) != DELEGATED_REVOKE]
    foreign = sorted({b.role.role_name for b in bindings if b.role.role_name not in expected
                      and b.role.role_name not in optional_roles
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


def _v27_managed_roles():
    """Catalogue v2.7, when locally authorized: every predefined role except the framework-only roles may differ from
    the catalogue defaults through an audited change (the latest audited change must explain the difference)."""
    try:
        v27.require_local_development_authorization()
        data = v27.validate_catalogue().data
    except v27.CatalogueV27ValidationError:
        return frozenset()
    framework_only = set(data["ordinary_management"]["framework_only_roles"])
    return frozenset(r["role_name"] for r in data["roles"] if r["role_name"] not in framework_only)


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
        # Catalogue v2.7: any non-framework predefined role, again only through an audited change.
        # Canonical default bindings (owner approval, 10 Dec 2026): the Student binding is canonical, so it is allowed
        # without an audited change; MT-04 (signatories) does not require it.
        roles, problems = _binding_failures(data, row, custom_roles_allowed=True,
                                            delegated_roles=v26.delegable_roles(SIGNATURE_CODE) | _v27_managed_roles(),
                                            optional_roles=amended_roles(SIGNATURE_CODE))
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


def v26_provisioning_failures():
    """The stored v2.6 state only (definition, binding, receipts, profile, delegable codes stored); no configuration."""
    from .management.commands import provision_access_control_v2_6_delegation_local_dev as provision
    data, failures = _catalogue(v26, v26.CatalogueV26ValidationError, "v2.6")
    if failures:
        return failures
    row, failures = _definition_failures(data, v26.DELEGATE_ACADEMIC_CODE)
    if row is not None:
        roles, problems = _binding_failures(data, row, custom_roles_allowed=False)
        failures += problems
        failures += _receipt_failures(row, roles, provision.PERMISSION_EVENT, provision.BINDING_EVENT)
    failures += _technical_profile_failures((CUSTOM_ROLES_CODE, v25.DELEGATE_CLEARANCE_CODE, v26.DELEGATE_ACADEMIC_CODE))
    # Every delegable code must be stored, in its active service.
    for service, codes in v26.CODE_ROLES.items():
        for code in codes:
            _row, problems = _definition_failures(data, code)
            failures += problems
    return failures


def check_v26_ordinary_delegation():
    from .delegation import DelegationPolicyUnavailable, approved_scope
    failures = v26_provisioning_failures()
    if any(reason.startswith("catalogue ") for reason in failures):
        return failures
    # The running policy must be exactly the reviewed one.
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


def v27_provisioning_failures(data):
    """The stored v2.7 state: the appointment authority (definition, single Technical Super Admin binding, receipts)
    and the SSG Advisor system role created by the authorized local command."""
    from .management.commands import provision_access_control_v2_7_local_dev as provision
    row, failures = _definition_failures(data, v27.ORDINARY_ASSIGNMENT_CODE)
    if row is not None:
        roles, problems = _binding_failures(data, row, custom_roles_allowed=False)
        failures += problems
        failures += _receipt_failures(row, roles, provision.PERMISSION_EVENT, provision.BINDING_EVENT)
    advisor = next((r for r in data["roles"] if r["role_name"] == provision.ADVISOR), None)
    stored = Role.objects.using(DEFAULT_DB_ALIAS).filter(role_name=provision.ADVISOR).first()
    if advisor is None or stored is None or not stored.is_active or stored.description != advisor["description"]:
        failures.append(f"the {provision.ADVISOR} role is not provisioned as the catalogue defines it")
    elif not AccessAuditLog.objects.using(DEFAULT_DB_ALIAS).filter(
            action=provision.ROLE_EVENT, role=stored, reason=PROVISIONING_REASON).exists():
        failures.append(f"the {provision.ADVISOR} role was not provisioned by the authorized local command")
    return failures


def check_v27_ordinary_management():
    """Catalogue v2.7: the validated, owner-authorized revision; the unchanged v2.5/v2.6 provisioning; the v2.7
    provisioning (appointment authority, SSG Advisor role); the Technical Super Admin profile holding both management
    codes and the appointment authority; and the running policy and appointment gates exactly the reviewed ones."""
    from .delegation import (
        ACCOUNT_PERMISSION_MANAGE, ORDINARY_MANAGEMENT_SETTING, ROLE_PERMISSION_MANAGE, DelegationPolicyUnavailable,
        ordinary_management_enabled,
    )
    from .ordinary_role_runtime import runtime_enforcement_enabled
    data, failures = _catalogue(v27, v27.CatalogueV27ValidationError, "v2.7")
    if failures:
        return failures
    # The base it extends must still be exactly the verified v2.5 and v2.6 state (definitions, bindings, receipts).
    failures += v25_provisioning_failures()
    failures += v26_provisioning_failures()
    failures += v27_provisioning_failures(data)
    failures += _technical_profile_failures((CUSTOM_ROLES_CODE, v25.DELEGATE_CLEARANCE_CODE, v26.DELEGATE_ACADEMIC_CODE,
                                             ROLE_PERMISSION_MANAGE, ACCOUNT_PERMISSION_MANAGE,
                                             v27.ORDINARY_ASSIGNMENT_CODE))
    for code in (ROLE_PERMISSION_MANAGE, ACCOUNT_PERMISSION_MANAGE):
        _row, problems = _definition_failures(data, code)
        failures += problems
    configured = getattr(settings, ORDINARY_MANAGEMENT_SETTING, None)
    if configured != v27.policy_as_settings():
        failures.append("the configured ordinary-management policy is not exactly the reviewed v2.7 policy")
    elif getattr(settings, "ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED", False) is not True:
        failures.append("the reviewed custom-role switch is off")
    elif (getattr(settings, "WORKSPACE_ORDINARY_ROLE_ASSIGNMENT_ENABLED", False) is not True
          or not runtime_enforcement_enabled()):
        failures.append("the v2.7 appointment gates (ordinary assignment with runtime enforcement) are not both on")
    else:
        try:
            if ordinary_management_enabled() is not True:
                failures.append("the v2.7 ordinary-management policy is not in effect")
        except DelegationPolicyUnavailable:
            failures.append("the v2.7 ordinary-management policy is unavailable")
    return failures


def check_cl01_departmental_appointments():
    from apps.clearance.appointments import MANAGE_CODE

    failures = _migration_failures({"academic", "clearance", "access_control"})
    if failures:
        return failures
    _, failures = _definition_failures(v27.validate_catalogue().data, MANAGE_CODE)
    if not Service.objects.using(DEFAULT_DB_ALIAS).filter(service_code="academic", is_active=True).exists():
        failures.append("service academic is inactive")
    return failures


def check_cl02_clearance_requirements():
    return _migration_failures({"clearance"})


FINANCE_OPERATION_CODES = {
    # code: the responsibility role whose stored default binding the operation needs (FIN-01/02)
    "finance.summary.read": "Treasurer", "finance.payments.record": "Treasurer", "finance.payments.read": "Treasurer",
}


def check_fin_financial_operations():
    """WF-07 FIN-01/02: finance.0003 applied, the reused v2.7 definitions and Treasurer bindings present.

    The SSG Advisor monitoring binding is optional here: without it the overview simply stays Treasurer-only."""
    failures = _migration_failures({"academic", "clearance", "finance"})
    if failures:
        return failures
    data = v27.validate_catalogue().data
    for code, role_name in FINANCE_OPERATION_CODES.items():
        row, problems = _definition_failures(data, code)
        failures += problems
        if row is not None and not RolePermission.objects.using(DEFAULT_DB_ALIAS).filter(
                permission=row, role__role_name=role_name, role__is_active=True, is_active=True).exists():
            failures.append(f"{code} is not actively bound to {role_name}")
    if not Service.objects.using(DEFAULT_DB_ALIAS).filter(service_code="academic", is_active=True).exists():
        failures.append("service academic is inactive")
    return failures


CASH_PAYMENT_CODES = {
    # code: the responsibility role whose stored default binding FIN-03 needs
    "finance.payments.record": "Treasurer", "finance.receipts.issue": "Treasurer", "finance.payments.read": "Treasurer",
}


def check_fin_cash_payments():
    """WF-07 FIN-03: everything FIN-01/02 needs, finance.0004 and signatures.0001 applied, and the reused v2.7
    record, issue and read definitions actively bound to the Treasurer role."""
    failures = check_fin_financial_operations() + _migration_failures({"signatures"})
    if failures:
        return failures
    data = v27.validate_catalogue().data
    for code, role_name in CASH_PAYMENT_CODES.items():
        row, problems = _definition_failures(data, code)
        failures += problems
        if row is not None and not RolePermission.objects.using(DEFAULT_DB_ALIAS).filter(
                permission=row, role__role_name=role_name, role__is_active=True, is_active=True).exists():
            failures.append(f"{code} is not actively bound to {role_name}")
    return failures


EXPENSE_CODES = {
    # code: the responsibility role whose stored default binding FIN-04 needs
    "finance.expenses.record": "Treasurer", "finance.expense_images.attach": "Treasurer",
    "finance.ledger.read": "Treasurer",
}


def _bound_codes(codes):
    failures = []
    data = v27.validate_catalogue().data
    for code, role_name in codes.items():
        row, problems = _definition_failures(data, code)
        failures += problems
        if row is not None and not RolePermission.objects.using(DEFAULT_DB_ALIAS).filter(
                permission=row, role__role_name=role_name, role__is_active=True, is_active=True).exists():
            failures.append(f"{code} is not actively bound to {role_name}")
    return failures


REVENUE_CODES = {
    # code: the responsibility role whose stored default binding FIN-05 needs
    "finance.funds.record": "Treasurer", "finance.ledger.read": "Treasurer",
}


def check_fin_revenue():
    """WF-07 FIN-05: everything FIN-01 needs, finance.0006 applied, and the reused v2.7 funds-record and
    ledger-read definitions actively bound to the Treasurer role."""
    failures = check_fin_financial_operations()
    return failures or _bound_codes(REVENUE_CODES)


CORRECTION_CODES = {
    # code: the responsibility role whose stored default binding FIN-06 needs (payment reversals; expense and revenue
    # reversals reuse the FIN-04/05 codes, checked by their own features)
    "finance.payments.record": "Treasurer",
}


def check_fin_corrections():
    """WF-07 FIN-06: everything FIN-01 needs, finance.0007 applied, the payment-reversal code bound to the Treasurer
    and the finance.monitoring.transactions.read definition present. The SSG Advisor binding of that code is optional
    here: without it the redacted summaries simply stay unavailable to the Advisor."""
    failures = check_fin_financial_operations()
    if failures:
        return failures
    failures = _bound_codes(CORRECTION_CODES)
    _, problems = _definition_failures(v27.validate_catalogue().data, "finance.monitoring.transactions.read")
    return failures + problems


STUDENT_FEE_CODES = {
    # code: the role whose stored default binding FIN-07 needs (the Student's own records)
    "finance.payments.self.read": "Student", "finance.receipts.self.read": "Student",
}


def check_fin_student_fees():
    """WF-07 FIN-07: everything FIN-03 needs and the reused v2.7 own-payment and own-receipt definitions actively
    bound to the Student role. FIN-07 adds no migration."""
    failures = check_fin_cash_payments()
    return failures or _bound_codes(STUDENT_FEE_CODES)


PHASE3_CLEARANCE_CODES = (
    "clearance.requests.self.read", "clearance.requests.self.submit", "clearance.requests.assigned.read",
    "clearance.subject_requests.sign", "clearance.organization_requests.sign", "clearance.signatures.self.manage",
    "clearance.progress.read",
)


def check_cl_phase3_clearance():
    """WF-06 CL-03 to CL-08: clearance.0007 and signatures.0002 applied (with every academic, clearance, signatures
    and finance migration), the reused v2.7 clearance definitions present and the academic service active. Bindings
    are the canonical ones, including the owner-approved Student binding of clearance.signatures.self.manage (canonical
    default bindings, 10 Dec 2026); its absence only leaves the Student's automatic-signing consent unavailable, so it
    is not a prerequisite here."""
    failures = _migration_failures({"academic", "clearance", "signatures", "finance"})
    if failures:
        return failures
    data = v27.validate_catalogue().data
    for code in PHASE3_CLEARANCE_CODES:
        _, problems = _definition_failures(data, code)
        failures += problems
    if not Service.objects.using(DEFAULT_DB_ALIAS).filter(service_code="academic", is_active=True).exists():
        failures.append("service academic is inactive")
    return failures


def check_fin_expenses():
    """WF-07 FIN-04: everything FIN-01 needs, finance.0005 applied, and the reused v2.7 expense, evidence and
    ledger-read definitions actively bound to the Treasurer role."""
    failures = check_fin_financial_operations()
    return failures or _bound_codes(EXPENSE_CODES)


REPORT_CODES = {
    # code: the responsibility role whose stored default binding FIN-08 needs (Treasurer reports; the record read codes
    # are checked by the FIN-01 to FIN-06 features this one requires)
    "reports.financial.generate": "Treasurer",
}


def check_fin_reports():
    """WF-07 FIN-08: everything FIN-03 to FIN-06 need, reports.financial.generate bound to the Treasurer, the
    reports.monitoring.financial.read definition present and the reports service active. The SSG Advisor binding is
    optional here: without it the reports simply stay Treasurer-only. FIN-08 adds no migration."""
    failures = check_fin_cash_payments() or check_fin_expenses() or check_fin_revenue() or check_fin_corrections()
    if failures:
        return failures
    failures = _bound_codes(REPORT_CODES)
    _, problems = _definition_failures(v27.validate_catalogue().data, "reports.monitoring.financial.read")
    return list(dict.fromkeys(failures + problems))  # both codes name an inactive reports service once


CHECKS = {
    "mt03_access_control": check_mt03_access_control,
    "mt04_signatures": check_mt04_signatures,
    "v25_clearance_delegation": check_v25_clearance_delegation,
    "v26_ordinary_delegation": check_v26_ordinary_delegation,
    "v27_ordinary_management": check_v27_ordinary_management,
    "cl01_departmental_appointments": check_cl01_departmental_appointments,
    "cl02_clearance_requirements": check_cl02_clearance_requirements,
    "fin_financial_operations": check_fin_financial_operations,
    "fin_cash_payments": check_fin_cash_payments,
    "fin_expenses": check_fin_expenses,
    "fin_revenue": check_fin_revenue,
    "fin_student_fees": check_fin_student_fees,
    "fin_corrections": check_fin_corrections,
    "fin_reports": check_fin_reports,
    "cl_phase3_clearance": check_cl_phase3_clearance,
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
