"""Local-development provisioning for the catalogue v2.5 clearance delegation (owner decisions, 3 Dec 2026).

Creates ONLY the existing catalogue v2.0 definition access_control.delegate.clearance (unchanged) and its single
v2.5 default binding to Technical Super Admin, from the validated v2.5 chain. The delegation itself is server
configuration (the reviewed custom-roles-only policy in config.review_local_settings, behind its own launcher
marker); this command creates no policy, no custom role and no permission of any custom role.

Refuses unless: the owner's v2.5 local-development authorization record matches the pinned bytes; MT-03 and MT-04
are already provisioned and verified (apps.access_control.activation_readiness); the settings are the local
development or disposable test configuration with every MT-03/MT-04 switch and the delegation policy off; the
protected writer is off; the exact confirmation is given; the actor is an active approved Workspace Admin who does
NOT hold Technical Super Admin (no self-expansion of governance authority). The definition and the binding each get
an append-only audit receipt; nothing outside this scope may change. Never satisfies the independent review, which
stays OPEN.

**Running it against ctug_workspace needs the owner's separate, explicit instruction** and a coordinated
maintenance window (the authorization record covers local development but does not itself authorize this change).
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, DatabaseError, transaction

from apps.access_control.audit import record_access_audit_receipt
from apps.access_control.catalogue import validation_v2_5 as v25
from apps.access_control.management.commands import provision_academic_settings_phase1_local_dev as phase1
from apps.access_control.management.commands import provision_access_control_mt03_mt04_local_dev as mt0304
from apps.access_control.models import AccessAuditLog, AccountPermission, Permission, Role, RolePermission, Service
from apps.access_control.role_management import refuse_while_protected_writer_enabled
from apps.access_control.writer_boundary import WriterBoundaryUnavailable

CODE = v25.DELEGATE_CLEARANCE_CODE
TECHNICAL = v25.TECHNICAL
PERMISSION_EVENT = "workspace.v25.permission.create"
BINDING_EVENT = "workspace.v25.role_binding.activate"
DEV_CONFIRM = "ctug_workspace:CATALOGUE-V2.5:CLEARANCE-DELEGATION-CUSTOM-ROLES"
TEST_CONFIRM = "CATALOGUE-V2.5:DISPOSABLE-TEST:CLEARANCE-DELEGATION-CUSTOM-ROLES"


class ProvisionRefused(RuntimeError):
    """The state or the requested execution is outside the approved local scope."""


def definition():
    """The exact definition and its single default binding from the validated, owner-authorized v2.5 chain."""
    try:
        v25.require_local_development_authorization()
        data = v25.validate_catalogue().data
    except v25.CatalogueV25ValidationError as exc:
        raise ProvisionRefused(str(exc)) from exc
    found = [p for p in data["permissions"] if p["permission_code"] == CODE]
    roles = {b["role_name"] for b in data["default_bindings"] if b["permission_code"] == CODE}
    if (len(found) != 1 or roles != {TECHNICAL} or found[0]["service_code"] != "access_control"
            or found[0]["grant_protection"] != "GOV"):
        raise ProvisionRefused("The pinned catalogue no longer defines the authorized delegation binding.")
    return found[0]


def _target(apply, confirmation):
    module = settings.SETTINGS_MODULE
    if module not in ("config.settings", "config.test_settings"):
        raise ProvisionRefused("Only the local development or disposable test configuration is allowed.")
    if apply and confirmation != (TEST_CONFIRM if module == "config.test_settings" else DEV_CONFIRM):
        raise ProvisionRefused("The exact local confirmation is required.")
    if (any(getattr(settings, name, False) is not False for name in mt0304.SWITCHES)
            or getattr(settings, "ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED", False) is not False
            or getattr(settings, "ACCESS_CONTROL_DELEGATION_POLICY", {})):
        raise ProvisionRefused("Every MT-03/MT-04 switch and the delegation policy must be off while provisioning.")
    if getattr(settings, "WORKSPACE_DEPLOYMENT_PROFILE", "local") != "local":
        raise ProvisionRefused("Only the local deployment profile is allowed.")
    refuse_while_protected_writer_enabled()
    confirms = phase1.TEST_CONFIRM if module == "config.test_settings" else phase1.DEV_CONFIRM
    return phase1._target("metadata", confirms["metadata"])


def _prerequisites():
    from apps.access_control import activation_readiness as readiness
    failures = readiness.check("mt03_access_control") + readiness.check("mt04_signatures")
    if failures:
        raise ProvisionRefused("MT-03 and MT-04 must be provisioned and verified first: " + "; ".join(failures))


def _verify(permission, bindings, receipts, found, service, technical, actor):
    if permission is None or not phase1._matches_permission(permission, found, service):
        raise ProvisionRefused("The stored definition is missing or differs from the catalogue.")
    if ([(b.role_id, b.granted_by_id, b.is_active) for b in bindings] != [(technical.pk, actor.pk, True)]):
        raise ProvisionRefused("The binding is incomplete, foreign or unattributed.")
    expected = {(PERMISSION_EVENT, permission.pk, None), (BINDING_EVENT, permission.pk, technical.pk)}
    if ({(r.action, r.permission_id, r.role_id) for r in receipts} != expected or len(receipts) != len(expected)
            or any(not phase1._plain(r, actor) or r.old_value is not None for r in receipts)):
        raise ProvisionRefused("The audit receipts are incomplete or differ from the stored rows.")


def run(*, actor_account_id, apply=False, confirmation=None):
    db = _target(apply, confirmation)
    found = definition()
    _prerequisites()
    with db.cursor() as cursor:
        cursor.execute("SELECT GET_LOCK(%s, 0)", [phase1.LOCK_NAME])
        if cursor.fetchone()[0] != 1:
            raise ProvisionRefused("Another governance operation is running.")
    try:
        with transaction.atomic(using=DEFAULT_DB_ALIAS, durable=True):
            list(Service.objects.select_for_update().order_by("pk"))
            actor = mt0304._actor(actor_account_id)
            service = Service.objects.filter(service_code=found["service_code"], is_active=True).first()
            technical = Role.objects.select_for_update().filter(role_name=TECHNICAL, is_active=True).first()
            if service is None or technical is None:
                raise ProvisionRefused("The active access_control service and Technical Super Admin role are required.")
            receipts = AccessAuditLog.objects.select_for_update().filter(action__in=(PERMISSION_EVENT, BINDING_EVENT))
            permission = Permission.objects.select_for_update().filter(permission_code=CODE).first()
            if permission is not None and AccountPermission.objects.filter(permission=permission).exists():
                raise ProvisionRefused("Account-level overrides of this code are outside the approved scope.")
            if permission is not None or receipts.exists():
                bindings = (list(RolePermission.objects.select_for_update().filter(permission=permission)
                                 .order_by("pk")) if permission is not None else [])
                _verify(permission, bindings, list(receipts), found, service, technical, actor)
                return "ALREADY_COMPLETE" if apply else "VERIFIED"
            if not apply:
                return "NOT_STARTED"
            before = mt0304._outside([])
            permission = Permission.objects.create(
                service=service, permission_code=CODE, permission_name=found["permission_name"],
                module_name=found["module_name"], action_name=found["action_name"], description=found["description"])
            record_access_audit_receipt(actor=actor, action=PERMISSION_EVENT, permission=permission, old_value=None,
                                        new_value={"permission_id": permission.pk, "service_id": permission.service_id},
                                        reason="permission_change")
            binding = RolePermission.objects.create(role=technical, permission=permission, granted_by=actor, is_active=True)
            record_access_audit_receipt(actor=actor, action=BINDING_EVENT, permission=permission, role=technical,
                                        old_value=None, new_value={"role_id": binding.role_id, "permission_id": permission.pk,
                                                                   "role_permission_id": binding.pk, "is_active": True},
                                        reason="permission_change")
            _verify(permission, [binding], list(receipts), found, service, technical, actor)
            if before != mt0304._outside([permission.pk]):  # the new rows did not exist before
                raise ProvisionRefused("State outside the approved definition changed.")
        return "ACTIVATED"
    finally:
        with db.cursor() as cursor:
            cursor.execute("SELECT RELEASE_LOCK(%s)", [phase1.LOCK_NAME])


class Command(BaseCommand):
    help = "Verify or provision the catalogue v2.5 clearance delegation authority in local development only."

    def add_arguments(self, parser):
        parser.add_argument("--actor-account-id", type=int, required=True)
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--confirm", default="")

    def handle(self, *args, **options):
        try:
            result = run(actor_account_id=options["actor_account_id"], apply=options["apply"],
                         confirmation=options["confirm"])
        except (ProvisionRefused, mt0304.ProvisionRefused, phase1.AcademicPhase1Refused, phase1.p1.MetadataRefused,
                WriterBoundaryUnavailable) as exc:
            raise CommandError(str(exc)) from exc
        except DatabaseError as exc:
            raise CommandError("The local database operation did not report success. Verify the state before retrying.") from exc
        self.stdout.write(f"Catalogue v2.5 clearance delegation provisioning: {result}")
