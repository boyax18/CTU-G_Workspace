"""Owner-authorized loopback development provisioning for the two Instructor class-list reads."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, DatabaseError, transaction

from apps.academic.instructor_access import SETTING
from apps.access_control.audit import record_access_audit_receipt
from apps.access_control.catalogue.validation_v2_3 import CatalogueV23ValidationError, validate_catalogue
from apps.access_control.management.commands import provision_academic_settings_phase1_local_dev as phase1
from apps.access_control.management.commands import provision_academic_settings_phase2_local_dev as phase2
from apps.access_control.models import AccessAuditLog, AccountPermission, AccountRole, Permission, Role, RolePermission, Service
from apps.access_control.role_management import INSTRUCTOR, refuse_while_protected_writer_enabled
from apps.access_control.writer_boundary import WriterBoundaryUnavailable

CODES = ("clearance.assignments.self.read", "clearance.requests.assigned.read")
SERVICE = "clearance"
PERMISSION_EVENT = "workspace.class_lists.permission.create"
BINDING_EVENT = "workspace.class_lists.role_binding.activate"
DEV_CONFIRM = "ctug_workspace:WF-06:INSTRUCTOR-CLASS-LISTS"
TEST_CONFIRM = "WF-06:DISPOSABLE-TEST:INSTRUCTOR-CLASS-LISTS"


class ProvisionRefused(RuntimeError):
    """The existing state or requested execution is outside the approved local scope."""


def _definitions():
    data = validate_catalogue().data
    definitions = {p["permission_code"]: p for p in data["permissions"] if p["permission_code"] in CODES}
    defaults = {b["permission_code"] for b in data["default_bindings"] if b["role_name"] == INSTRUCTOR}
    blocked = {p["permission_code"] for p in data["blocked_permissions"]}
    if (set(definitions) != set(CODES) or not set(CODES) <= defaults or blocked.intersection(CODES)
            or any((p["service_code"], p["readiness"], p["origin"], p["grant_protection"], p["scope"])
                   != (SERVICE, "P", "KEEP", "ORD", "ASSIGNED") for p in definitions.values())):
        raise ProvisionRefused("The pinned catalogue no longer supports these ordinary Instructor bindings.")
    return definitions


def _target(apply, confirmation):
    test = settings.SETTINGS_MODULE == "config.test_settings"
    if apply and confirmation != (TEST_CONFIRM if test else DEV_CONFIRM):
        raise ProvisionRefused("The exact local confirmation is required.")
    if (getattr(settings, SETTING, False) is not False
            or getattr(settings, "WORKSPACE_ROLE_CONTEXT_LAN_DEV_IP", None) is not None
            or getattr(settings, "WORKSPACE_ROLE_CONTEXT_HTTPS_LAN_IPS", None) is not None):
        raise ProvisionRefused("Use local provisioning settings with the class-list switch off.")
    refuse_while_protected_writer_enabled()
    confirms = phase1.TEST_CONFIRM if test else phase1.DEV_CONFIRM
    return phase1._target("metadata", confirms["metadata"])


def _receipt_values(permission, binding):
    return (
        (PERMISSION_EVENT, None, {"permission_id": permission.pk, "service_id": permission.service_id}),
        (BINDING_EVENT, binding.role_id, {"role_id": binding.role_id, "permission_id": permission.pk,
                                         "role_permission_id": binding.pk, "is_active": True}),
    )


def _verify(permissions, bindings, receipts, definitions, service, role, actor):
    if set(permissions) != set(CODES) or any(
            not phase1._matches_permission(p, definitions[code], service) for code, p in permissions.items()):
        raise ProvisionRefused("The stored class-list definitions are incomplete or differ from the catalogue.")
    by_permission = {b.permission_id: b for b in bindings}
    if (len(bindings) != len(CODES) or set(by_permission) != {p.pk for p in permissions.values()}
            or any((b.role_id, b.granted_by_id, b.is_active) != (role.pk, actor.pk, True) for b in bindings)):
        raise ProvisionRefused("The class-list bindings are incomplete, foreign, or unattributed.")
    expected = {(event, p.pk): (role_id, value) for p in permissions.values()
                for event, role_id, value in _receipt_values(p, by_permission[p.pk])}
    if (len(receipts) != len(expected)
            or {(r.action, r.permission_id): (r.role_id, r.new_value) for r in receipts} != expected
            or any(not phase1._plain(r, actor) or r.old_value is not None for r in receipts)):
        raise ProvisionRefused("The class-list audit receipts are incomplete or differ from the stored rows.")


def run(*, actor_account_id, apply=False, confirmation=None):
    db = _target(apply, confirmation)
    definitions = _definitions()
    with db.cursor() as cursor:
        cursor.execute("SELECT GET_LOCK(%s, 0)", [phase1.LOCK_NAME])
        if cursor.fetchone()[0] != 1:
            raise ProvisionRefused("Another governance operation is running.")
    try:
        with transaction.atomic(using=DEFAULT_DB_ALIAS, durable=True):
            list(Service.objects.select_for_update().order_by("pk"))
            actor = phase1.p1._actor(actor_account_id)
            try:
                role = Role.objects.select_for_update().get(role_name=INSTRUCTOR, is_active=True)
            except Role.DoesNotExist as exc:
                raise ProvisionRefused("An active Instructor role is required.") from exc
            if role.role_name != INSTRUCTOR or AccountRole.objects.filter(account=actor, role=role).exists():
                raise ProvisionRefused("Use the established academic provisioning actor without an Instructor assignment.")
            services, _ = phase2._phase_one_complete(actor)
            service = services[SERVICE]
            receipts = AccessAuditLog.objects.select_for_update().filter(action__in=(PERMISSION_EVENT, BINDING_EVENT))
            permissions = {p.permission_code: p for p in Permission.objects.select_for_update()
                           .filter(permission_code__in=CODES)}
            ids = [p.pk for p in permissions.values()]
            if AccountPermission.objects.filter(permission_id__in=ids, effect="Grant").exists():
                raise ProvisionRefused("Account-level class-list Grants are outside the approved scope.")
            if permissions or receipts.exists():
                bindings = list(RolePermission.objects.select_for_update().filter(permission_id__in=ids))
                _verify(permissions, bindings, list(receipts), definitions, service, role, actor)
                return "ALREADY_COMPLETE" if apply else "VERIFIED"
            if not apply:
                return "NOT_STARTED"

            before = phase1._snapshot_outside_scope([], [], role.pk)
            bindings = []
            for code, definition in definitions.items():
                permission = Permission.objects.create(
                    service=service, permission_code=code, permission_name=definition["permission_name"],
                    module_name=definition["module_name"], action_name=definition["action_name"],
                    description=definition["description"])
                binding = RolePermission.objects.create(role=role, permission=permission, granted_by=actor, is_active=True)
                for event, role_id, value in _receipt_values(permission, binding):
                    record_access_audit_receipt(actor=actor, action=event, permission=permission,
                                                role=role if role_id is not None else None, old_value=None,
                                                new_value=value, reason="permission_change")
                permissions[code] = permission
                bindings.append(binding)
            _verify(permissions, bindings, list(receipts), _definitions(), service, role, actor)
            if before != phase1._snapshot_outside_scope([], [p.pk for p in permissions.values()], role.pk):
                raise ProvisionRefused("State outside the approved class-list bindings changed.")
        return "ACTIVATED"
    finally:
        with db.cursor() as cursor:
            cursor.execute("SELECT RELEASE_LOCK(%s)", [phase1.LOCK_NAME])


class Command(BaseCommand):
    help = "Verify or provision the two owner-authorized Instructor class-list reads in local development."

    def add_arguments(self, parser):
        parser.add_argument("--actor-account-id", type=int, required=True)
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--confirm", default="")

    def handle(self, *args, **options):
        try:
            result = run(actor_account_id=options["actor_account_id"], apply=options["apply"],
                         confirmation=options["confirm"])
        except (ProvisionRefused, phase1.AcademicPhase1Refused, phase2.AcademicPhase2Refused,
                phase1.p1.MetadataRefused, CatalogueV23ValidationError, WriterBoundaryUnavailable) as exc:
            raise CommandError(str(exc)) from exc
        except DatabaseError as exc:
            raise CommandError("The local database operation did not report success. Verify the state before retrying.") from exc
        self.stdout.write(f"Instructor class-list provisioning: {result}")
