from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.access_control.catalogue.canonical import canonical_configuration


def sql_string(value):
    if value is None:
        return "NULL"
    return "'" + str(value).replace("\\", "\\\\").replace("'", "''") + "'"


class Command(BaseCommand):
    help = "Regenerate scripts/sql/workspace_seed.sql from the validated canonical catalogue."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            default=str(Path(settings.BASE_DIR).parent / "scripts" / "sql" / "workspace_seed.sql"),
        )

    def handle(self, *args, **options):
        canonical = canonical_configuration()
        lines = [
            "-- CTU-G Workspace development bootstrap seed",
            "-- Generated from the validated catalogue v2.7 canonical definitions and the owner-approved",
            "-- canonical default bindings (apps/access_control/catalogue/canonical_default_bindings.json).",
            "-- MySQL 8.4 compatible. Run only after Django migrations.",
            "-- Repeatable: metadata is reconciled; existing inactive roles, services and grants stay inactive.",
            "-- Existing custom roles, account overrides and unrelated rows are preserved.",
            "-- Protected role elevation is intentionally completed with bootstrap_workspace",
            "-- because the existing framework-superuser governance mechanism must remain in force.",
            "START TRANSACTION;",
            "SET NAMES utf8mb4;",
        ]

        for role in canonical["roles"]:
            lines.append(
                "INSERT INTO roles (role_name, description, is_active) VALUES "
                f"({sql_string(role['role_name'])}, {sql_string(role['description'])}, TRUE) "
                "ON DUPLICATE KEY UPDATE description = VALUES(description);"
            )

        for service in canonical["services"]:
            lines.append(
                "INSERT INTO services (service_name, service_code, description, is_active) VALUES "
                f"({sql_string(service['service_name'])}, {sql_string(service['service_code'])}, "
                f"{sql_string(service['description'])}, TRUE) "
                "ON DUPLICATE KEY UPDATE service_name = VALUES(service_name), "
                "description = VALUES(description);"
            )

        for permission in canonical["permissions"]:
            lines.extend([
                "INSERT INTO permissions "
                "(service_id, permission_code, permission_name, module_name, action_name, description) "
                "SELECT service_id, "
                f"{sql_string(permission['permission_code'])}, {sql_string(permission['permission_name'])}, "
                f"{sql_string(permission['module_name'])}, {sql_string(permission['action_name'])}, "
                f"{sql_string(permission['description'])} "
                f"FROM services WHERE service_code = {sql_string(permission['service_code'])} "
                "ON DUPLICATE KEY UPDATE "
                "service_id = VALUES(service_id), permission_name = VALUES(permission_name), "
                "module_name = VALUES(module_name), action_name = VALUES(action_name), "
                "description = VALUES(description);"
            ])

        for binding in canonical["role_permissions"]:
            lines.append(
                "INSERT INTO role_permissions (role_id, permission_id, is_active) "
                "SELECT r.role_id, p.permission_id, TRUE "
                f"FROM roles r CROSS JOIN permissions p "
                f"WHERE r.role_name = {sql_string(binding['role_name'])} AND r.is_active = TRUE "
                f"AND p.permission_code = {sql_string(binding['permission_code'])} "
                "ON DUPLICATE KEY UPDATE role_id = VALUES(role_id);"
            )

        lines.extend([
            "COMMIT;",
            "",
            "-- Technical Super Admin elevation:",
            "-- 1. Register and approve a teammate Instructor account.",
            "-- 2. Set WORKSPACE_ROLE_CONFIGURATION_OPERATORS in the PowerShell process only.",
            "-- 3. Run: python manage.py bootstrap_workspace --technical-super-admin-id <database-account-id>",
            "-- 4. Authenticate the designated framework operator and follow the exact confirmation prompt.",
            "-- The database account ID is accounts.account_id, never the public accounts.school_id (CTU-G ID).",
        ])

        output = Path(options["output"])
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        except OSError as exc:
            raise CommandError(f"Could not write SQL seed: {exc}") from exc
        self.stdout.write(
            self.style.SUCCESS(
                f"Generated {output} with {len(canonical['roles'])} roles, "
                f"{len(canonical['services'])} services, {len(canonical['permissions'])} permissions "
                f"and {len(canonical['role_permissions'])} mappings."
            )
        )
