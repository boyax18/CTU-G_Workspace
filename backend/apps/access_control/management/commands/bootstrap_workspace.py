import getpass
import sys

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, DatabaseError, transaction

from apps.accounts.models import Account
from apps.access_control.catalogue.canonical import (
    canonical_configuration,
    local_development_foundation,
)
from apps.access_control.catalogue.validation_v2_7 import validate_catalogue
from apps.access_control.framework_roles import configure_role, confirmation_for
from apps.access_control.models import AccountRole, Permission, Role, RolePermission, Service
from apps.access_control.role_management import RoleChangeDenied, RoleChangeConflict, RoleChangeUnavailable


LOCAL_FEATURE_PROVISIONERS = (
    ("apps.access_control.management.commands.provision_access_control_mt03_mt04_local_dev",
     "provision_access_control_mt03_mt04_local_dev"),
    ("apps.access_control.management.commands.provision_access_control_v2_5_delegation_local_dev",
     "provision_access_control_v2_5_delegation_local_dev"),
    ("apps.access_control.management.commands.provision_access_control_v2_6_delegation_local_dev",
     "provision_access_control_v2_6_delegation_local_dev"),
    ("apps.access_control.management.commands.provision_access_control_v2_7_local_dev",
     "provision_access_control_v2_7_local_dev"),
)


class Command(BaseCommand):
    help = "Initialize the canonical CTU-G Workspace roles, services, catalogue and default role permissions."

    def add_arguments(self, parser):
        parser.add_argument("--database", default=DEFAULT_DB_ALIAS)
        parser.add_argument("--dry-run", action="store_true")
        modes = parser.add_mutually_exclusive_group()
        modes.add_argument("--technical-super-admin-id", type=int)
        modes.add_argument(
            "--local-development-foundation",
            action="store_true",
            help="Create the canonical local baseline before actor-attributed feature provisioning.",
        )
        modes.add_argument(
            "--provision-local-development",
            action="store_true",
            help="Create the audited local feature prerequisites using an approved Admin actor.",
        )
        parser.add_argument("--actor-account-id", type=int)
        parser.add_argument("--list-eligible-instructors", action="store_true")

    def _require_local_target(self, database):
        if database != DEFAULT_DB_ALIAS:
            raise CommandError("Local-development initialization only supports the default database.")
        module = settings.SETTINGS_MODULE
        if module == "config.test_settings":
            test_database = getattr(settings, "REGISTRATION_TEST_DATABASE", "")
            if not test_database.startswith("test_ctug_registration_"):
                raise CommandError("Local-development initialization requires an isolated disposable test database.")
            return
        connection = transaction.get_connection(database)
        config = connection.settings_dict
        if (module != "config.settings" or settings.DEBUG is not True
                or getattr(settings, "WORKSPACE_DEPLOYMENT_PROFILE", None) != "local"
                or connection.vendor != "mysql"
                or config.get("NAME") != "ctug_workspace"
                or config.get("HOST") not in {"localhost", "127.0.0.1", "::1"}):
            raise CommandError("Local-development initialization requires the loopback local ctug_workspace profile.")

    def _seed(self, canonical, database, *, foundation=False):
        source = local_development_foundation(canonical) if foundation else canonical
        results = {"roles": 0, "services": 0, "permissions": 0, "role_permissions": 0}
        with transaction.atomic(using=database):
            for definition in source["roles"]:
                role, created = Role.objects.using(database).get_or_create(
                    role_name=definition["role_name"],
                    defaults={
                        "description": definition["description"],
                        "is_active": True,
                    },
                )
                if created:
                    results["roles"] += 1
                elif role.description != definition["description"]:
                    role.description = definition["description"]
                    role.save(using=database, update_fields=["description"])

            for definition in source["services"]:
                service, created = Service.objects.using(database).get_or_create(
                    service_code=definition["service_code"],
                    defaults={
                        "service_name": definition["service_name"],
                        "description": definition["description"],
                        "is_active": True,
                    },
                )
                if created:
                    results["services"] += 1
                else:
                    changed = []
                    for field in ("service_name", "description"):
                        value = definition[field]
                        if getattr(service, field) != value:
                            setattr(service, field, value)
                            changed.append(field)
                    if changed:
                        service.save(using=database, update_fields=changed)

            for definition in source["permissions"]:
                service = Service.objects.using(database).get(service_code=definition["service_code"])
                permission, created = Permission.objects.using(database).get_or_create(
                    permission_code=definition["permission_code"],
                    defaults={
                        "service": service,
                        "permission_name": definition["permission_name"],
                        "module_name": definition["module_name"],
                        "action_name": definition["action_name"],
                        "description": definition["description"],
                    },
                )
                if not created:
                    changed = []
                    for field, value in (
                        ("service", service),
                        ("permission_name", definition["permission_name"]),
                        ("module_name", definition["module_name"]),
                        ("action_name", definition["action_name"]),
                        ("description", definition["description"]),
                    ):
                        current = getattr(permission, field + "_id" if field == "service" else field)
                        expected = value.pk if field == "service" else value
                        if current != expected:
                            setattr(permission, field, value)
                            changed.append(field)
                    if changed:
                        permission.save(using=database, update_fields=changed)
                if created:
                    results["permissions"] += 1

            for definition in source["role_permissions"]:
                role = Role.objects.using(database).filter(role_name=definition["role_name"]).first()
                permission = Permission.objects.using(database).filter(
                    permission_code=definition["permission_code"]
                ).first()
                if role is None or permission is None:
                    raise CommandError(
                        f"Cannot initialize mapping {definition['role_name']} -> "
                        f"{definition['permission_code']}: canonical role or permission missing."
                    )
                if not role.is_active:
                    continue
                _binding, created = RolePermission.objects.using(database).get_or_create(
                    role=role,
                    permission=permission,
                    defaults={"is_active": True, "granted_by": None},
                )
                if created:
                    results["role_permissions"] += 1
        return results

    def _provision_local_features(self, actor_account_id):
        if type(actor_account_id) is not int or actor_account_id <= 0:
            raise CommandError("--provision-local-development requires a positive --actor-account-id.")
        for module_name, command_name in LOCAL_FEATURE_PROVISIONERS:
            module = __import__(module_name, fromlist=["Command"])
            confirmation = (
                module.TEST_CONFIRM
                if settings.SETTINGS_MODULE == "config.test_settings"
                else module.DEV_CONFIRM
            )
            module.Command().handle(
                actor_account_id=actor_account_id,
                apply=True,
                confirm=confirmation,
            )
        from apps.access_control import activation_readiness

        checks = (
            activation_readiness.check_mt03_access_control,
            activation_readiness.check_mt04_signatures,
            activation_readiness.v25_provisioning_failures,
            activation_readiness.v26_provisioning_failures,
            lambda: activation_readiness.v27_provisioning_failures(validate_catalogue().data),
        )
        failures = [reason for check in checks for reason in check()]
        if failures:
            raise CommandError("Local feature provisioning did not verify: " + "; ".join(failures))

    def _eligible_instructors(self, database):
        return list(
            Account.objects.using(database)
            .filter(
                account_id__gt=0,
                is_active=True,
                request_status="Approved",
                role_assignments__role__role_name="Instructor",
                role_assignments__role__is_active=True,
            )
            .exclude(is_staff=True)
            .exclude(is_superuser=True)
            .distinct()
            .order_by("account_id")
        )

    def handle(self, *args, **options):
        database = options["database"]
        if options["list_eligible_instructors"]:
            accounts = self._eligible_instructors(database)
            for account in accounts:
                self.stdout.write(f"{account.pk}: {account.school_id}")
            if not accounts:
                self.stdout.write("No eligible Instructor accounts found.")
            return

        try:
            if options["local_development_foundation"] or options["provision_local_development"]:
                self._require_local_target(database)
                if options["provision_local_development"]:
                    self._provision_local_features(options["actor_account_id"])
                    return

            canonical = canonical_configuration()
            if options["technical_super_admin_id"]:
                target_id = options["technical_super_admin_id"]
                target = Account.objects.using(database).filter(pk=target_id).first()
                if target is None:
                    raise CommandError(
                        f"Account ID {target_id} does not exist. Use the numeric database account ID, "
                        "not the public CTU-G ID."
                    )
            else:
                target = None

            if options["dry_run"]:
                source = (
                    local_development_foundation(canonical)
                    if options["local_development_foundation"]
                    else canonical
                )
                counts = tuple(len(source[key]) for key in ("roles", "services", "permissions", "role_permissions"))
                self.stdout.write(
                    "Dry run: would initialize "
                    f"{counts[0]} roles, {counts[1]} services, {counts[2]} permissions "
                    f"and {counts[3]} role-permission mappings."
                )
                return

            results = self._seed(
                canonical,
                database,
                foundation=options["local_development_foundation"],
            )

            self.stdout.write(
                self.style.SUCCESS(
                    "Workspace bootstrap complete: "
                    f"{results['roles']} roles, {results['services']} services, "
                    f"{results['permissions']} permissions and "
                    f"{results['role_permissions']} mappings created."
                )
            )

            if target is not None:
                if not sys.stdin.isatty():
                    raise CommandError(
                        "Technical Super Admin elevation requires an interactive terminal "
                        "(database account ID supplied, operator credentials prompted securely)."
                    )
                eligible = target.role_assignments.filter(
                    role__role_name="Instructor", role__is_active=True
                ).exists()
                if (not eligible or not target.is_active or target.request_status != "Approved"
                        or target.is_staff or target.is_superuser):
                    raise CommandError(
                        "The target must be an active, Approved Instructor account "
                        "and must not be a Django framework superuser."
                    )
                operator_id = input("Designated framework operator CTU-G ID: ").strip()
                operator_password = getpass.getpass("Operator password: ")
                try:
                    result = configure_role(
                        operation="grant-technical-super-admin",
                        operator_school_id=operator_id,
                        operator_password=operator_password,
                        target_id=target.pk,
                        confirmation=confirmation_for("grant-technical-super-admin", target.pk),
                    )
                except (RoleChangeConflict, RoleChangeDenied, RoleChangeUnavailable) as exc:
                    raise CommandError(f"Technical Super Admin elevation refused: {exc}") from exc
                finally:
                    operator_password = None
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Technical Super Admin granted to account ID {result['account_id']}; "
                        "Admin and Instructor memberships are preserved."
                    )
                )
        except DatabaseError as exc:
            raise CommandError("Workspace bootstrap failed; database changes were rolled back.") from exc
