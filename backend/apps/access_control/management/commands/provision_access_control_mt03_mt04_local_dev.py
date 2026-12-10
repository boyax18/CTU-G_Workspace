"""Local-development provisioning for MT-03 custom roles and MT-04 signatures (owner decisions, 2 Dec 2026).

Creates ONLY these catalogue definitions and their catalogue default bindings, from the validated v2.4 chain:
- access_control.roles.custom.manage (catalogue v2.4 candidate) -> Technical Super Admin
- clearance.signatures.self.manage (catalogue v2.0, unchanged) -> Instructor, Treasurer, Admin

Refuses unless: the owner's v2.4 local-development authorization record matches the pinned bytes; the
settings are the local development or disposable test configuration with the MT-03/MT-04 switches off; the
protected writer is off; the exact confirmation is given; the actor is an active approved Workspace Admin who
does NOT hold Technical Super Admin (no self-expansion of governance authority). Each definition and binding
gets an append-only audit receipt; nothing outside this scope may change. Never satisfies the independent
review, which stays OPEN.

**Running it against ctug_workspace needs the owner's separate, explicit instruction** (the authorization
record covers local development but does not itself authorize this database change).
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, DatabaseError, transaction

from apps.access_control.audit import record_access_audit_receipt
from apps.access_control.catalogue import validation_v2_4 as v24
from apps.access_control.catalogue.canonical import APPROVED_DEFAULT_BINDINGS
from apps.access_control.management.commands import provision_academic_settings_phase1_local_dev as phase1
from apps.access_control.models import AccessAuditLog, AccountPermission, AccountRole, Permission, Role, RolePermission, Service
from apps.access_control.role_management import refuse_while_protected_writer_enabled
from apps.access_control.writer_boundary import WriterBoundaryUnavailable

BINDINGS = {
    "access_control.roles.custom.manage": ("Technical Super Admin",),
    "clearance.signatures.self.manage": ("Instructor", "Treasurer", "Admin"),
}
PERMISSION_EVENT = "workspace.mt03_mt04.permission.create"
BINDING_EVENT = "workspace.mt03_mt04.role_binding.activate"
DEV_CONFIRM = "ctug_workspace:MT-03-MT-04:CUSTOM-ROLES-AND-SIGNATURES"
TEST_CONFIRM = "MT-03-MT-04:DISPOSABLE-TEST:CUSTOM-ROLES-AND-SIGNATURES"
SWITCHES = ("WORKSPACE_CUSTOM_ROLES_ENABLED", "WORKSPACE_CUSTOM_ROLE_MUTATIONS_ENABLED",
            "WORKSPACE_PERMISSION_CATALOGUE_ENABLED", "WORKSPACE_SIGNATURES_ENABLED", "WORKSPACE_CLEARANCE_SIGNING_ENABLED")


class ProvisionRefused(RuntimeError):
    """The state or the requested execution is outside the approved local scope."""


def definitions():
    """Exact definitions and default bindings from the validated v2.4 chain (owner-authorized locally)."""
    try:
        v24.require_local_development_authorization()
        data = v24.validate_catalogue().data
    except v24.CatalogueV24ValidationError as exc:
        raise ProvisionRefused(str(exc)) from exc
    found = {p["permission_code"]: p for p in data["permissions"] if p["permission_code"] in BINDINGS}
    defaults = {(b["role_name"], b["permission_code"]) for b in data["default_bindings"]}
    blocked = {b["permission_code"] for b in data["blocked_permissions"]}
    if set(found) != set(BINDINGS) or blocked.intersection(BINDINGS):
        raise ProvisionRefused("The pinned catalogue no longer defines these permissions.")
    for code, roles in BINDINGS.items():
        definition_roles = {role for role, c in defaults if c == code}
        if definition_roles != set(roles):
            raise ProvisionRefused("The catalogue default bindings differ from the authorized bindings.")
    if (found["access_control.roles.custom.manage"]["grant_protection"] != "GOV"
            or found["clearance.signatures.self.manage"]["grant_protection"] != "ORD"):
        raise ProvisionRefused("The catalogue protection classes differ from the authorized definitions.")
    return found


def _target(apply, confirmation):
    module = settings.SETTINGS_MODULE
    if module not in ("config.settings", "config.test_settings"):
        raise ProvisionRefused("Only the local development or disposable test configuration is allowed.")
    if apply and confirmation != (TEST_CONFIRM if module == "config.test_settings" else DEV_CONFIRM):
        raise ProvisionRefused("The exact local confirmation is required.")
    if any(getattr(settings, name, False) is not False for name in SWITCHES):
        raise ProvisionRefused("Every MT-03/MT-04 switch must be off while provisioning.")
    if getattr(settings, "WORKSPACE_DEPLOYMENT_PROFILE", "local") != "local":
        raise ProvisionRefused("Only the local deployment profile is allowed.")
    refuse_while_protected_writer_enabled()
    confirms = phase1.TEST_CONFIRM if module == "config.test_settings" else phase1.DEV_CONFIRM
    return phase1._target("metadata", confirms["metadata"])


def _actor(account_id):
    actor = phase1.p1._actor(account_id)
    if AccountRole.objects.filter(account=actor, role__role_name="Technical Super Admin").exists():
        raise ProvisionRefused("Use an Admin provisioning actor without Technical Super Admin (no self-expansion).")
    return actor


def _verify(permissions, bindings, receipts, found, services, roles, actor):
    # A canonical default binding the owner approved later (canonical_default_bindings.json, e.g. Student ->
    # clearance.signatures.self.manage) is provisioned by bootstrap_workspace or the SQL seed, never by this command;
    # it is neither required nor foreign here.
    bindings = [b for b in bindings if (b.role.role_name, b.permission.permission_code) not in APPROVED_DEFAULT_BINDINGS]
    if set(permissions) != set(BINDINGS) or any(
            not phase1._matches_permission(p, found[code], services[found[code]["service_code"]])
            for code, p in permissions.items()):
        raise ProvisionRefused("The stored definitions are incomplete or differ from the catalogue.")
    expected_pairs = {(roles[name].pk, permissions[code].pk) for code, names in BINDINGS.items() for name in names}
    if ({(b.role_id, b.permission_id) for b in bindings} != expected_pairs or len(bindings) != len(expected_pairs)
            or any((b.granted_by_id, b.is_active) != (actor.pk, True) for b in bindings)):
        raise ProvisionRefused("The bindings are incomplete, foreign or unattributed.")
    expected = {(PERMISSION_EVENT, p.pk, None) for p in permissions.values()} | {
        (BINDING_EVENT, b.permission_id, b.role_id) for b in bindings}
    if ({(r.action, r.permission_id, r.role_id) for r in receipts} != expected or len(receipts) != len(expected)
            or any(not phase1._plain(r, actor) or r.old_value is not None for r in receipts)):
        raise ProvisionRefused("The audit receipts are incomplete or differ from the stored rows.")


def _outside(permission_ids):
    return (tuple(Service.objects.order_by("pk").values_list("pk", "service_code", "is_active")),
            tuple(Role.objects.order_by("pk").values_list("pk", "role_name", "is_active")),
            tuple(Permission.objects.exclude(pk__in=permission_ids).order_by("pk").values_list("pk", "permission_code")),
            tuple(RolePermission.objects.exclude(permission_id__in=permission_ids).order_by("pk")
                  .values_list("pk", "role_id", "permission_id", "is_active")),
            tuple(AccountRole.objects.order_by("pk").values_list("pk", "account_id", "role_id")),
            tuple(AccountPermission.objects.order_by("pk").values_list("pk", "account_id", "permission_id", "effect", "is_active")))


def run(*, actor_account_id, apply=False, confirmation=None):
    db = _target(apply, confirmation)
    found = definitions()
    with db.cursor() as cursor:
        cursor.execute("SELECT GET_LOCK(%s, 0)", [phase1.LOCK_NAME])
        if cursor.fetchone()[0] != 1:
            raise ProvisionRefused("Another governance operation is running.")
    try:
        with transaction.atomic(using=DEFAULT_DB_ALIAS, durable=True):
            list(Service.objects.select_for_update().order_by("pk"))
            actor = _actor(actor_account_id)
            services = {s.service_code: s for s in Service.objects.filter(
                service_code__in={d["service_code"] for d in found.values()}, is_active=True)}
            role_names = {name for names in BINDINGS.values() for name in names}
            roles = {r.role_name: r for r in Role.objects.select_for_update().filter(role_name__in=role_names, is_active=True)}
            if set(services) != {d["service_code"] for d in found.values()} or set(roles) != role_names:
                raise ProvisionRefused("The active access_control and clearance services and system roles are required.")
            receipts = AccessAuditLog.objects.select_for_update().filter(action__in=(PERMISSION_EVENT, BINDING_EVENT))
            permissions = {p.permission_code: p for p in Permission.objects.select_for_update().filter(permission_code__in=BINDINGS)}
            ids = [p.pk for p in permissions.values()]
            if AccountPermission.objects.filter(permission_id__in=ids).exists():
                raise ProvisionRefused("Account-level overrides of these codes are outside the approved scope.")
            if permissions or receipts.exists():
                bindings = list(RolePermission.objects.select_for_update().filter(permission_id__in=ids))
                _verify(permissions, bindings, list(receipts), found, services, roles, actor)
                return "ALREADY_COMPLETE" if apply else "VERIFIED"
            if not apply:
                return "NOT_STARTED"
            before = _outside([])
            bindings = []
            for code, definition in found.items():
                permission = Permission.objects.create(
                    service=services[definition["service_code"]], permission_code=code,
                    permission_name=definition["permission_name"], module_name=definition["module_name"],
                    action_name=definition["action_name"], description=definition["description"])
                record_access_audit_receipt(actor=actor, action=PERMISSION_EVENT, permission=permission, old_value=None,
                                            new_value={"permission_id": permission.pk, "service_id": permission.service_id},
                                            reason="permission_change")
                for name in BINDINGS[code]:
                    binding = RolePermission.objects.create(role=roles[name], permission=permission, granted_by=actor,
                                                            is_active=True)
                    record_access_audit_receipt(actor=actor, action=BINDING_EVENT, permission=permission, role=roles[name],
                                                old_value=None, new_value={"role_id": binding.role_id,
                                                                           "permission_id": permission.pk,
                                                                           "role_permission_id": binding.pk, "is_active": True},
                                                reason="permission_change")
                    bindings.append(binding)
                permissions[code] = permission
            _verify(permissions, bindings, list(receipts), found, services, roles, actor)
            if before != _outside([p.pk for p in permissions.values()]):  # the new rows did not exist before
                raise ProvisionRefused("State outside the approved definitions changed.")
        return "ACTIVATED"
    finally:
        with db.cursor() as cursor:
            cursor.execute("SELECT RELEASE_LOCK(%s)", [phase1.LOCK_NAME])


class Command(BaseCommand):
    help = "Verify or provision the MT-03 custom-role and MT-04 signature permissions in local development only."

    def add_arguments(self, parser):
        parser.add_argument("--actor-account-id", type=int, required=True)
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--confirm", default="")

    def handle(self, *args, **options):
        try:
            result = run(actor_account_id=options["actor_account_id"], apply=options["apply"],
                         confirmation=options["confirm"])
        except (ProvisionRefused, phase1.AcademicPhase1Refused, phase1.p1.MetadataRefused, WriterBoundaryUnavailable) as exc:
            raise CommandError(str(exc)) from exc
        except DatabaseError as exc:
            raise CommandError("The local database operation did not report success. Verify the state before retrying.") from exc
        self.stdout.write(f"MT-03/MT-04 permission provisioning: {result}")
