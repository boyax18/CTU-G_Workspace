import getpass
import sys

from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, DatabaseError, transaction

from apps.accounts.models import Account
from apps.access_control.catalogue.canonical import canonical_configuration
from apps.access_control.framework_roles import configure_role, confirmation_for
from apps.access_control.models import AccountRole, Permission, Role, RolePermission, Service
from apps.access_control.role_management import RoleChangeDenied, RoleChangeConflict, RoleChangeUnavailable


class Command(BaseCommand):
    help = "Initialize the canonical CTU-G Workspace roles, services, catalogue and default role permissions."

    def add_arguments(self, parser):
        parser.add_argument("--database", default=DEFAULT_DB_ALIAS)
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--technical-super-admin-id", type=int)
        parser.add_argument("--list-eligible-instructors", action="store_true")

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
                counts = (
                    len(canonical["roles"]),
                    len(canonical["services"]),
                    len(canonical["permissions"]),
                    len(canonical["role_permissions"]),
                )
                self.stdout.write(
                    "Dry run: would initialize "
                    f"{counts[0]} roles, {counts[1]} services, {counts[2]} permissions "
                    f"and {counts[3]} role-permission mappings."
                )
                return

            results = {"roles": 0, "services": 0, "permissions": 0, "role_permissions": 0}
            with transaction.atomic(using=database):
                for definition in canonical["roles"]:
                    role, created = Role.objects.using(database).get_or_create(
                        role_name=definition["role_name"],
                        defaults={
                            "description": definition["description"],
                            "is_active": True,
                        },
                    )
                    if created:
                        results["roles"] += 1

                for definition in canonical["services"]:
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

                for definition in canonical["permissions"]:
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
                        changed = False
                        for field, value in (
                            ("service", service),
                            ("permission_name", definition["permission_name"]),
                            ("module_name", definition["module_name"]),
                            ("action_name", definition["action_name"]),
                            ("description", definition["description"]),
                        ):
                            if getattr(permission, field + "_id" if field == "service" else field) != (
                                value.pk if field == "service" else value
                            ):
                                setattr(permission, field, value)
                                changed = True
                        if changed:
                            permission.save(
                                using=database,
                                update_fields=["service", "permission_name", "module_name", "action_name", "description"],
                            )
                    if created:
                        results["permissions"] += 1

                for definition in canonical["role_permissions"]:
                    role = Role.objects.using(database).filter(
                        role_name=definition["role_name"], is_active=True
                    ).first()
                    permission = Permission.objects.using(database).filter(
                        permission_code=definition["permission_code"]
                    ).first()
                    if role is None or permission is None:
                        raise CommandError(
                            f"Cannot initialize mapping {definition['role_name']} -> "
                            f"{definition['permission_code']}: canonical role or permission missing."
                        )
                    binding, created = RolePermission.objects.using(database).get_or_create(
                        role=role,
                        permission=permission,
                        defaults={"is_active": True, "granted_by": None},
                    )
                    if created:
                        results["role_permissions"] += 1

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
