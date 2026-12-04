from django.core.management import call_command
from django.test import TransactionTestCase
from django.db import connection
from pathlib import Path

from apps.access_control.models import Permission, Role, RolePermission, Service


class BootstrapWorkspaceTests(TransactionTestCase):
    reset_sequences = True

    def test_bootstrap_is_complete_repeatable_and_preserves_custom_roles(self):
        custom = Role.objects.create(role_name="Test Custom Role", description="Unrelated test role")

        call_command("bootstrap_workspace", database="default")
        call_command("bootstrap_workspace", database="default")

        canonical_names = {
            "Student",
            "Instructor",
            "Treasurer",
            "Admin",
            "Technical Super Admin",
        }
        self.assertTrue(canonical_names.issubset(set(Role.objects.values_list("role_name", flat=True))))
        self.assertTrue(Role.objects.filter(pk=custom.pk, role_name="Test Custom Role").exists())
        self.assertEqual(Service.objects.count(), 10)
        self.assertEqual(Permission.objects.count(), 99)
        self.assertEqual(RolePermission.objects.filter(is_active=True).count(), 112)

    def test_sql_seed_has_equivalent_canonical_totals(self):
        seed = Path(__file__).resolve().parents[3] / "scripts" / "sql" / "workspace_seed.sql"
        statements = []
        for line in seed.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("--"):
                continue
            if line.endswith(";"):
                statements.append(line)

        with connection.cursor() as cursor:
            for _ in range(2):
                for statement in statements:
                    cursor.execute(statement)

        self.assertEqual(Role.objects.filter(
            role_name__in=[
                "Student",
                "Instructor",
                "Treasurer",
                "Admin",
                "Technical Super Admin",
                "SSG Advisor",
            ]
        ).count(), 6)
        self.assertEqual(Service.objects.count(), 10)
        self.assertEqual(Permission.objects.count(), 99)
        self.assertEqual(RolePermission.objects.filter(is_active=True).count(), 112)
