"""Provision the canonical WF-06/WF-07 defaults in a coordinated LOCAL maintenance window."""

from dataclasses import asdict, dataclass
import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, DatabaseError, transaction

from apps.access_control import activation_readiness as readiness
from apps.access_control.audit import record_access_audit_receipt
from apps.access_control.catalogue import canonical, validation_v2_7 as v27
from apps.access_control.management.commands import provision_academic_settings_phase1_local_dev as phase1
from apps.access_control.management.commands import provision_access_control_mt03_mt04_local_dev as mt0304
from apps.access_control.management.commands import provision_access_control_v2_7_local_dev as v27cmd
from apps.access_control.models import (
    AccessAuditLog, AccountPermission, AccountPermissionRoleScope, AccountRole, Permission, Role, RolePermission, Service,
)
from apps.access_control.writer_boundary import WriterBoundaryUnavailable

CODES = frozenset({
    "clearance.assignments.self.read", "clearance.organization_requests.sign", "clearance.progress.read",
    "clearance.requests.assigned.read", "clearance.requests.self.read", "clearance.requests.self.submit",
    "clearance.signatories.manage", "clearance.signatures.self.manage", "clearance.subject_requests.sign",
    "finance.expense_images.attach", "finance.expenses.record", "finance.funds.record", "finance.ledger.read",
    "finance.monitoring.overview.read", "finance.monitoring.transactions.read", "finance.payments.read",
    "finance.payments.record", "finance.payments.self.read", "finance.receipts.issue", "finance.receipts.self.read",
    "finance.summary.read", "reports.financial.generate", "reports.monitoring.financial.read",
})
ROLES = frozenset({"Admin", "Instructor", "SSG Advisor", "Student", "Treasurer"})
SWITCHES = tuple(f"WORKSPACE_{feature}_ENABLED" for feature in (
    "DEPARTMENTAL_APPOINTMENTS", "FINANCIAL_OVERVIEW", "FINANCE_ENROLLED_STUDENTS", "FINANCE_PAYMENTS",
    "FINANCE_EXPENSES", "FINANCE_REVENUE", "FINANCE_CORRECTIONS", "FINANCE_STUDENT_FEES", "FINANCE_REPORTS",
    "CLEARANCE_STUDENT", "CLEARANCE_AUTOMATIC_SIGNING", "CLEARANCE_REVIEWS", "CLEARANCE_DECISIONS",
    "CLEARANCE_MONITORING",
))
DEV_CONFIRM = "ctug_workspace:WF-06-WF-07:CANONICAL-PROVISIONING"
TEST_CONFIRM = "WF-06-WF-07:DISPOSABLE-TEST:CANONICAL-PROVISIONING"
SERVICE_EVENT = "workspace.wf0607.service.create"
PERMISSION_EVENT = "workspace.wf0607.permission.create"
BINDING_EVENT = "workspace.wf0607.role_binding.activate"
EVENTS = (SERVICE_EVENT, PERMISSION_EVENT, BINDING_EVENT)
SNAPSHOT_MODELS = (Service, Role, Permission, RolePermission, AccountRole, AccountPermission,
                   AccountPermissionRoleScope, AccessAuditLog)


class ProvisionRefused(RuntimeError):
    """The target or inventory is outside the agreed scope."""


@dataclass(frozen=True)
class Plan:
    services: tuple[str, ...]
    permissions: tuple[str, ...]
    bindings: tuple[tuple[str, str], ...]
    preserved_revocations: tuple[tuple[str, str], ...]

    @property
    def pending(self):
        return bool(self.services or self.permissions or self.bindings)


def definitions():
    v27.require_local_development_authorization()
    data = v27.validate_catalogue().data
    config = canonical.canonical_configuration()
    permissions = {p["permission_code"]: p for p in config["permissions"] if p["permission_code"] in CODES}
    service_codes = {p["service_code"] for p in permissions.values()}
    services = {s["service_code"]: s for s in config["services"] if s["service_code"] in service_codes}
    bindings = {(b["role_name"], b["permission_code"]) for b in config["role_permissions"]
                if b["permission_code"] in CODES}
    if (permissions.keys() != CODES or service_codes != {"clearance", "finance", "reports"}
            or services.keys() != service_codes or len(bindings) != 33 or {role for role, _ in bindings} != ROLES
            or any((p["grant_protection"], p["readiness"]) != ("ORD", "P") for p in permissions.values())
            or CODES.intersection(b["permission_code"] for b in data["blocked_permissions"])):
        raise ProvisionRefused("The canonical catalogue differs from the agreed WF-06/WF-07 scope.")
    return data, services, permissions, bindings


def _target(apply, confirmation):
    module = settings.SETTINGS_MODULE
    if module not in ("config.settings", "config.test_settings"):
        raise ProvisionRefused("Only the local development or disposable test configuration is allowed.")
    if apply and confirmation != (TEST_CONFIRM if module == "config.test_settings" else DEV_CONFIRM):
        raise ProvisionRefused("The exact local confirmation is required.")
    if any(getattr(settings, name, False) is not False for name in SWITCHES):
        raise ProvisionRefused("Every WF-06/WF-07 switch must be off while provisioning.")
    if any(getattr(settings, name, None) is not None for name in
           ("WORKSPACE_ROLE_CONTEXT_LAN_DEV_IP", "WORKSPACE_ROLE_CONTEXT_HTTPS_LAN_IPS")):
        raise ProvisionRefused("LAN role context must be off while provisioning.")
    return v27cmd._target(False, None)


def _prerequisites(data):
    failures = readiness._migration_failures({"academic", "clearance", "signatures", "finance"})
    if failures:
        raise ProvisionRefused("Apply and verify the migrations first. " + "; ".join(failures))
    failures = (readiness.check("mt03_access_control") + readiness.check("mt04_signatures")
                + readiness.v25_provisioning_failures() + readiness.v26_provisioning_failures()
                + readiness.v27_provisioning_failures(data))
    if failures:
        raise ProvisionRefused("Verify the existing access-control prerequisites first. " + "; ".join(failures))


def inventory(service_definitions, permission_definitions, expected_bindings, *, lock=False):
    """Calculate the exact delta. The read-only preflight can use the same checks before migration."""
    def ordered(model):
        rows = model.objects.order_by("pk")
        return rows.select_for_update() if lock else rows

    services = {row.service_code: row for row in ordered(Service)}
    roles = {row.role_name: row for row in ordered(Role)}
    stored = {row.permission_code: row for row in ordered(Permission)}
    bound = {(row.role_id, row.permission_id): row for row in ordered(RolePermission)}
    latest = {}
    for receipt in ordered(AccessAuditLog).filter(
            action__in=(readiness.DELEGATED_GRANT, readiness.DELEGATED_REVOKE)):
        latest[receipt.role_id, receipt.permission_id] = receipt.action

    for code, definition in service_definitions.items():
        if code in services and not phase1._matches_service(services[code], definition, True):
            raise ProvisionRefused(f"Service {code} differs from the active catalogue service.")
    if not {"clearance", "finance"} <= services.keys():
        raise ProvisionRefused("The existing clearance and finance services are required.")
    for name in sorted(ROLES):
        if name not in roles or not roles[name].is_active:
            raise ProvisionRefused(f"Role {name} is missing or inactive.")
    for code, definition in permission_definitions.items():
        if code in stored and (definition["service_code"] not in services or not phase1._matches_permission(
                stored[code], definition, services[definition["service_code"]])):
            raise ProvisionRefused(f"Permission {code} differs from the catalogue definition.")

    missing, revoked = [], []
    for name, code in sorted(expected_bindings):
        pair = (name, code)
        key = (roles[name].pk, stored[code].pk if code in stored else None)
        if key in bound:
            if not bound[key].is_active:
                raise ProvisionRefused(f"Binding {name} / {code} is inactive and requires review.")
        elif latest.get(key) == readiness.DELEGATED_REVOKE:
            revoked.append(pair)
        else:
            missing.append(pair)
    plan = Plan(tuple(sorted(service_definitions.keys() - services.keys())),
                tuple(sorted(permission_definitions.keys() - stored.keys())), tuple(missing), tuple(revoked))
    return plan, services, roles, stored


def _snapshot(exclude):
    return tuple(tuple(model.objects.exclude(pk__in=exclude.get(model, ())).order_by("pk").values_list())
                 for model in SNAPSHOT_MODELS)


def _apply(plan, services, roles, stored, service_definitions, permission_definitions, actor):
    created = {model: [] for model in (Service, Permission, RolePermission, AccessAuditLog)}
    receipt_values = {}

    def record(action, row, *, role=None, permission=None, value):
        created[type(row)].append(row.pk)
        receipt_id = record_access_audit_receipt(actor=actor, action=action, role=role, permission=permission,
                                                 new_value=value, reason="permission_change")
        created[AccessAuditLog].append(receipt_id)
        receipt_values[receipt_id] = (action, getattr(role, "pk", None), getattr(permission, "pk", None), value)

    for code in plan.services:
        definition = service_definitions[code]
        row = services[code] = Service.objects.create(service_code=code, service_name=definition["service_name"],
                                                      description=definition["description"], is_active=True)
        record(SERVICE_EVENT, row, value={"service_id": row.pk, "is_active": True})
    for code in plan.permissions:
        definition = permission_definitions[code]
        fields = {name: definition[name] for name in ("permission_name", "module_name", "action_name", "description")}
        row = stored[code] = Permission.objects.create(permission_code=code,
                                                      service=services[definition["service_code"]], **fields)
        record(PERMISSION_EVENT, row, permission=row, value={"permission_id": row.pk, "service_id": row.service_id})
    for name, code in plan.bindings:
        role, permission = roles[name], stored[code]
        row = RolePermission.objects.create(role=role, permission=permission, granted_by=actor, is_active=True)
        record(BINDING_EVENT, row, role=role, permission=permission,
               value={"role_id": role.pk, "permission_id": permission.pk, "role_permission_id": row.pk,
                      "is_active": True})
    receipts = AccessAuditLog.objects.filter(pk__in=created[AccessAuditLog])
    if (len(receipt_values) != sum(map(len, (plan.services, plan.permissions, plan.bindings)))
            or {r.pk: (r.action, r.role_id, r.permission_id, r.new_value) for r in receipts} != receipt_values
            or any(not phase1._plain(r, actor) or r.old_value is not None for r in receipts)):
        raise ProvisionRefused("Provisioning audit receipts could not be verified.")
    return created


def run(*, actor_account_id, apply=False, confirmation=None):
    db = _target(apply, confirmation)
    data, service_definitions, permission_definitions, bindings = definitions()
    with db.cursor() as cursor:
        cursor.execute("SELECT GET_LOCK(%s, 0)", [phase1.LOCK_NAME])
        if cursor.fetchone()[0] != 1:
            raise ProvisionRefused("Another governance operation is running.")
    try:
        with transaction.atomic(using=DEFAULT_DB_ALIAS, durable=True):
            plan, services, roles, stored = inventory(service_definitions, permission_definitions, bindings, lock=True)
            actor = mt0304._actor(actor_account_id)
            _prerequisites(data)
            if not apply or not plan.pending:
                return ("PENDING" if plan.pending else ("ALREADY_COMPLETE" if apply else "VERIFIED")), plan
            before = _snapshot({})
            created = _apply(plan, services, roles, stored, service_definitions, permission_definitions, actor)
            remaining, *_ = inventory(service_definitions, permission_definitions, bindings)
            if (remaining.pending or remaining.preserved_revocations != plan.preserved_revocations
                    or before != _snapshot(created)):
                raise ProvisionRefused("The resulting inventory differs from the agreed additions.")
        return "ACTIVATED", plan
    finally:
        with db.cursor() as cursor:
            cursor.execute("SELECT RELEASE_LOCK(%s)", [phase1.LOCK_NAME])


class Command(BaseCommand):
    help = "Verify or provision only the canonical WF-06/WF-07 permissions and default bindings in local development."

    def add_arguments(self, parser):
        parser.add_argument("--actor-account-id", type=int, required=True)
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--confirm", default="")

    def handle(self, *args, **options):
        try:
            status, plan = run(actor_account_id=options["actor_account_id"], apply=options["apply"],
                               confirmation=options["confirm"])
        except (ProvisionRefused, v27cmd.ProvisionRefused, mt0304.ProvisionRefused, phase1.AcademicPhase1Refused,
                phase1.p1.MetadataRefused, v27.CatalogueV27ValidationError, canonical.CanonicalAmendmentError,
                WriterBoundaryUnavailable) as exc:
            raise CommandError(str(exc)) from exc
        except DatabaseError as exc:
            raise CommandError("Database operation failed. Verify the inventory before retrying.") from exc
        self.stdout.write(json.dumps({"status": status, **asdict(plan), "counts": {
            name: len(rows) for name, rows in asdict(plan).items()
        }}, sort_keys=True))
