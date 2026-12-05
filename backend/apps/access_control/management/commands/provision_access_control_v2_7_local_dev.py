"""Local-development provisioning for catalogue v2.7 (MT-03 final Access Control Management simplification).

Creates ONLY, from the validated, owner-authorized v2.7 chain:

- the existing catalogue definition access_control.role_assignments.ordinary.manage (unchanged since v2.0) and its
  single default binding to Technical Super Admin, the authority for Treasurer and SSG Advisor appointment decisions;
- the catalogue system role SSG Advisor (name and description exactly as the catalogue defines them). Its default
  bindings name finance and report monitoring codes that are not registered, so no binding is created; once the
  role exists the Technical Super Admin manages its ordinary permissions like any other eligible role.

The ordinary-management policy itself is server configuration (config.review_local_settings, behind the v2.7 launcher
marker). This command creates no policy, no migration, no account role, no other permission or binding and no
account override, and changes nothing that exists: existing roles, custom roles, assignments, bindings and overrides
are preserved (verified before and after).

Refuses unless: the owner's v2.7 local-development authorization record matches the pinned bytes; MT-03, MT-04, v2.5
and v2.6 are provisioned and verified (apps.access_control.activation_readiness); the settings are the local
development or disposable test configuration with every MT-03/MT-04 switch, the delegation policies and the v2.7
policy off; the protected writer is off; the exact confirmation is given; the actor is an active approved Workspace
Admin who does NOT hold Technical Super Admin (no self-expansion of governance authority). Each created row gets an
append-only audit receipt. Never satisfies the independent review, which stays OPEN.

Running it against ctug_workspace needs the owner's authorization of the v2.7 LOCAL activation (given 4 Dec 2026)
and a coordinated maintenance window.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, DatabaseError, transaction

from apps.access_control.audit import record_access_audit_receipt
from apps.access_control.catalogue import validation_v2_7 as v27
from apps.access_control.management.commands import provision_academic_settings_phase1_local_dev as phase1
from apps.access_control.management.commands import provision_access_control_mt03_mt04_local_dev as mt0304
from apps.access_control.management.commands import provision_access_control_v2_5_delegation_local_dev as v25cmd
from apps.access_control.models import (
    AccessAuditLog, AccountPermission, AccountRole, Permission, Role, RolePermission, Service,
)
from apps.access_control.writer_boundary import WriterBoundaryUnavailable

CODE = v27.ORDINARY_ASSIGNMENT_CODE
TECHNICAL = v27.TECHNICAL
ADVISOR = "SSG Advisor"
PERMISSION_EVENT = "workspace.v27.permission.create"
BINDING_EVENT = "workspace.v27.role_binding.activate"
ROLE_EVENT = "workspace.v27.role.create"
EVENTS = (PERMISSION_EVENT, BINDING_EVENT, ROLE_EVENT)
DEV_CONFIRM = "ctug_workspace:CATALOGUE-V2.7:ORDINARY-MANAGEMENT"
TEST_CONFIRM = "CATALOGUE-V2.7:DISPOSABLE-TEST:ORDINARY-MANAGEMENT"


class ProvisionRefused(RuntimeError):
    """The state or the requested execution is outside the approved local scope."""


def definitions():
    """(permission definition, SSG Advisor role definition) from the validated, owner-authorized v2.7 chain."""
    try:
        v27.require_local_development_authorization()
        data = v27.validate_catalogue().data
    except v27.CatalogueV27ValidationError as exc:
        raise ProvisionRefused(str(exc)) from exc
    found = [p for p in data["permissions"] if p["permission_code"] == CODE]
    roles = {b["role_name"] for b in data["default_bindings"] if b["permission_code"] == CODE}
    if (len(found) != 1 or roles != {TECHNICAL} or found[0]["service_code"] != "access_control"
            or found[0]["grant_protection"] != "GOV" or data["ordinary_management"]["appointment"]["authority"] != CODE):
        raise ProvisionRefused("The pinned catalogue no longer defines the authorized appointment authority.")
    advisor = [r for r in data["roles"] if r["role_name"] == ADVISOR]
    if len(advisor) != 1 or not advisor[0]["description"] or len(advisor[0]["description"]) > 255:
        raise ProvisionRefused("The pinned catalogue no longer defines the SSG Advisor role.")
    return found[0], advisor[0]


def _prerequisites():
    from apps.access_control import activation_readiness as readiness
    failures = (readiness.check("mt03_access_control") + readiness.check("mt04_signatures")
                + readiness.v25_provisioning_failures() + readiness.v26_provisioning_failures())
    if failures:
        raise ProvisionRefused("MT-03, MT-04, v2.5 and v2.6 must be provisioned and verified first: "
                               + "; ".join(failures))


def _target(apply, confirmation):
    module = settings.SETTINGS_MODULE
    if module not in ("config.settings", "config.test_settings"):
        raise ProvisionRefused("Only the local development or disposable test configuration is allowed.")
    if apply and confirmation != (TEST_CONFIRM if module == "config.test_settings" else DEV_CONFIRM):
        raise ProvisionRefused("The exact local confirmation is required.")
    if getattr(settings, "ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY", None):
        raise ProvisionRefused("The v2.7 policy must be off while provisioning.")
    try:
        # Same switch, policy, profile and protected-writer refusals as v2.5; its confirmation is not reused.
        return v25cmd._target(False, None)
    except v25cmd.ProvisionRefused as exc:
        raise ProvisionRefused(str(exc)) from exc


def _outside(permission_ids, role_ids):
    """Everything this command must leave unchanged (the rows it creates excluded)."""
    return (tuple(Service.objects.order_by("pk").values_list("pk", "service_code", "is_active")),
            tuple(Role.objects.exclude(pk__in=role_ids).order_by("pk")
                  .values_list("pk", "role_name", "description", "is_active")),
            tuple(Permission.objects.exclude(pk__in=permission_ids).order_by("pk").values_list("pk", "permission_code")),
            tuple(RolePermission.objects.exclude(permission_id__in=permission_ids).exclude(role_id__in=role_ids)
                  .order_by("pk").values_list("pk", "role_id", "permission_id", "is_active")),
            tuple(AccountRole.objects.order_by("pk").values_list("pk", "account_id", "role_id")),
            tuple(AccountPermission.objects.order_by("pk").values_list("pk", "account_id", "permission_id", "effect",
                                                                       "is_active")))


def _verify(permission, bindings, advisor, receipts, found, role_definition, service, technical, actor):
    if permission is None or not phase1._matches_permission(permission, found, service):
        raise ProvisionRefused("The stored definition is missing or differs from the catalogue.")
    if [(b.role_id, b.granted_by_id, b.is_active) for b in bindings] != [(technical.pk, actor.pk, True)]:
        raise ProvisionRefused("The binding is incomplete, foreign or unattributed.")
    if advisor is None or advisor.description != role_definition["description"]:
        raise ProvisionRefused("The SSG Advisor role is missing or differs from the catalogue.")
    expected = {(PERMISSION_EVENT, permission.pk, None), (BINDING_EVENT, permission.pk, technical.pk),
                (ROLE_EVENT, None, advisor.pk)}
    if ({(r.action, r.permission_id, r.role_id) for r in receipts} != expected or len(receipts) != len(expected)
            or any(not phase1._plain(r, actor) or r.old_value is not None for r in receipts)):
        raise ProvisionRefused("The audit receipts are incomplete or differ from the stored rows.")


def run(*, actor_account_id, apply=False, confirmation=None):
    db = _target(apply, confirmation)
    found, role_definition = definitions()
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
            receipts = list(AccessAuditLog.objects.select_for_update().filter(action__in=EVENTS).order_by("pk"))
            permission = Permission.objects.select_for_update().filter(permission_code=CODE).first()
            advisor = Role.objects.select_for_update().filter(role_name=ADVISOR).first()
            if permission is not None and AccountPermission.objects.filter(permission=permission).exists():
                raise ProvisionRefused("Account-level overrides of this code are outside the approved scope.")
            if permission is not None or advisor is not None or receipts:
                bindings = (list(RolePermission.objects.select_for_update().filter(permission=permission)
                                 .order_by("pk")) if permission is not None else [])
                if advisor is not None and not advisor.is_active:
                    raise ProvisionRefused("The SSG Advisor role is inactive; manual review is required.")
                _verify(permission, bindings, advisor, receipts, found, role_definition, service, technical, actor)
                return "ALREADY_COMPLETE" if apply else "VERIFIED"
            if not apply:
                return "NOT_STARTED"
            before = _outside([], [])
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
            advisor = Role.objects.create(role_name=ADVISOR, description=role_definition["description"], is_active=True)
            record_access_audit_receipt(actor=actor, action=ROLE_EVENT, role=advisor, old_value=None,
                                        new_value={"role_id": advisor.pk, "is_active": True}, reason="permission_change")
            receipts = list(AccessAuditLog.objects.filter(action__in=EVENTS).order_by("pk"))
            _verify(permission, [binding], advisor, receipts, found, role_definition, service, technical, actor)
            if before != _outside([permission.pk], [advisor.pk]):  # the new rows did not exist before
                raise ProvisionRefused("State outside the approved definition changed.")
        return "ACTIVATED"
    finally:
        with db.cursor() as cursor:
            cursor.execute("SELECT RELEASE_LOCK(%s)", [phase1.LOCK_NAME])


class Command(BaseCommand):
    help = "Verify or provision the catalogue v2.7 appointment authority and SSG Advisor role in local development only."

    def add_arguments(self, parser):
        parser.add_argument("--actor-account-id", type=int, required=True)
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--confirm", default="")

    def handle(self, *args, **options):
        try:
            result = run(actor_account_id=options["actor_account_id"], apply=options["apply"],
                         confirmation=options["confirm"])
        except (ProvisionRefused, v25cmd.ProvisionRefused, mt0304.ProvisionRefused, phase1.AcademicPhase1Refused,
                phase1.p1.MetadataRefused, WriterBoundaryUnavailable) as exc:
            raise CommandError(str(exc)) from exc
        except DatabaseError as exc:
            raise CommandError("The local database operation did not report success. Verify the state before retrying.") from exc
        self.stdout.write(f"Catalogue v2.7 provisioning: {result}")
