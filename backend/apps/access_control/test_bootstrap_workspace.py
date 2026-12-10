import base64
from unittest.mock import patch
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TransactionTestCase
from django.db import DatabaseError, IntegrityError, connection
from pathlib import Path

from django.test import override_settings

from apps.accounts.admin_bootstrap import provision_first_workspace_admin
from apps.accounts.models import Account
from apps.access_control.catalogue.canonical import canonical_configuration, local_development_foundation
from apps.access_control import activation_readiness
from apps.access_control.models import AccountRole, Permission, Role, RolePermission, Service
from apps.access_control.catalogue.validation_v2_7 import validate_catalogue
from config.dev_features import mode_environment


def student_signature_binding():
    """The owner-approved canonical Student binding of the existing code (canonical_default_bindings.json)."""
    return list(RolePermission.objects.filter(role__role_name="Student",
                                              permission__permission_code="clearance.signatures.self.manage")
                .values_list("role__role_name", "is_active", "granted_by_id"))


class BootstrapWorkspaceTests(TransactionTestCase):
    reset_sequences = True
    operator_password = "Framework-Owner!1258"
    admin_password = "New-Workspace-Admin!3481"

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
        self.assertEqual(RolePermission.objects.filter(is_active=True).count(), 113)
        self.assertEqual(student_signature_binding(), [("Student", True, None)])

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
        self.assertEqual(RolePermission.objects.filter(is_active=True).count(), 113)
        self.assertEqual(student_signature_binding(), [("Student", True, None)])

    def test_sql_and_django_reconcile_identical_canonical_rows(self):
        seed = Path(__file__).resolve().parents[3] / "scripts" / "sql" / "workspace_seed.sql"
        statements = [
            line.strip()
            for line in seed.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("--") and line.strip().endswith(";")
        ]

        def snapshot():
            return (
                tuple(Role.objects.order_by("role_name").values_list("role_name", "description", "is_active")),
                tuple(Service.objects.order_by("service_code").values_list(
                    "service_code", "service_name", "description", "is_active"
                )),
                tuple(Permission.objects.order_by("permission_code").values_list(
                    "permission_code", "service__service_code", "permission_name",
                    "module_name", "action_name", "description"
                )),
                tuple(RolePermission.objects.order_by("role__role_name", "permission__permission_code").values_list(
                    "role__role_name", "permission__permission_code", "is_active", "granted_by_id"
                )),
            )

        for statement in statements:
            with connection.cursor() as cursor:
                cursor.execute(statement)
        sql_rows = snapshot()

        RolePermission.objects.all().delete()
        Permission.objects.all().delete()
        Service.objects.all().delete()
        Role.objects.all().delete()
        call_command("bootstrap_workspace")
        self.assertEqual(snapshot(), sql_rows)

    def test_reconciliation_updates_metadata_but_preserves_disabled_state(self):
        canonical = canonical_configuration()
        role_definition = next(item for item in canonical["roles"] if item["role_name"] == "Student")
        service_definition = next(item for item in canonical["services"] if item["service_code"] == "accounts")
        permission_definition = next(
            item for item in canonical["permissions"] if item["service_code"] == "accounts"
        )
        role = Role.objects.create(
            role_name="Student", description="Old role metadata", is_active=False
        )
        service = Service.objects.create(
            service_code="accounts", service_name="Old service name",
            description="Old service metadata", is_active=False,
        )
        permission = Permission.objects.create(
            service=service,
            permission_code=permission_definition["permission_code"],
            permission_name="Old permission name",
            module_name="Old module",
            action_name="Old action",
            description="Old permission metadata",
        )
        binding = RolePermission.objects.create(role=role, permission=permission, is_active=False)

        call_command("bootstrap_workspace")
        role.refresh_from_db()
        service.refresh_from_db()
        permission.refresh_from_db()
        binding.refresh_from_db()
        self.assertEqual(role.description, role_definition["description"])
        self.assertFalse(role.is_active)
        self.assertEqual(service.service_name, service_definition["service_name"])
        self.assertEqual(service.description, service_definition["description"])
        self.assertFalse(service.is_active)
        self.assertEqual(permission.permission_name, permission_definition["permission_name"])
        self.assertEqual(permission.module_name, permission_definition["module_name"])
        self.assertEqual(permission.action_name, permission_definition["action_name"])
        self.assertEqual(permission.description, permission_definition["description"])
        self.assertFalse(binding.is_active)

        seed = Path(__file__).resolve().parents[3] / "scripts" / "sql" / "workspace_seed.sql"
        with connection.cursor() as cursor:
            for line in seed.read_text(encoding="utf-8").splitlines():
                statement = line.strip()
                if statement and not statement.startswith("--") and statement.endswith(";"):
                    cursor.execute(statement)
        role.refresh_from_db()
        service.refresh_from_db()
        binding.refresh_from_db()
        self.assertFalse(role.is_active)
        self.assertFalse(service.is_active)
        self.assertFalse(binding.is_active)

    def test_seed_failures_roll_back_django_and_sql_initialization(self):
        with patch(
            "apps.access_control.management.commands.bootstrap_workspace.RolePermission.objects"
        ) as role_permission_manager:
            role_permission_manager.using.return_value.get_or_create.side_effect = IntegrityError(
                "injected disposable-test failure"
            )
            with self.assertRaises(CommandError):
                call_command("bootstrap_workspace")
        self.assertEqual(Role.objects.count(), 0)
        self.assertEqual(Service.objects.count(), 0)
        self.assertEqual(Permission.objects.count(), 0)

        seed = Path(__file__).resolve().parents[3] / "scripts" / "sql" / "workspace_seed.sql"
        statements = [
            line.strip()
            for line in seed.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("--") and line.strip().endswith(";")
        ]
        statements[5] = "INSERT INTO table_that_does_not_exist VALUES (1);"
        with connection.cursor() as cursor:
            try:
                for statement in statements:
                    cursor.execute(statement)
            except DatabaseError:
                cursor.execute("ROLLBACK")
            else:
                self.fail("The injected SQL error did not fail.")
        self.assertEqual(Role.objects.count(), 0)
        self.assertEqual(Service.objects.count(), 0)
        self.assertEqual(Permission.objects.count(), 0)

    def test_local_development_foundation_and_audited_feature_provisioning(self):
        custom = Role.objects.create(role_name="OJT", description="Keep teammate roles")
        foundation = local_development_foundation()
        call_command("bootstrap_workspace", local_development_foundation=True)
        self.assertEqual(Role.objects.count(), len(foundation["roles"]) + 1)
        self.assertTrue(Role.objects.filter(pk=custom.pk).exists())
        self.assertEqual(Service.objects.count(), 10)
        self.assertEqual(Permission.objects.count(), len(foundation["permissions"]))
        self.assertFalse(Role.objects.filter(role_name="SSG Advisor").exists())

        operator = Account.objects.create_superuser(
            school_id="FRAMEWORK-ROOT",
            email="operator@example.edu.ph",
            password=self.operator_password,
        )
        with override_settings(WORKSPACE_FIRST_ADMIN_BOOTSTRAP_ENABLED=True):
            admin_id = provision_first_workspace_admin(
                operator_school_id=operator.school_id,
                operator_password=self.operator_password,
                new_school_id="WORKSPACE-ADMIN-001",
                new_email="admin@example.edu.ph",
                new_password=self.admin_password,
            )

        call_command(
            "bootstrap_workspace",
            provision_local_development=True,
            actor_account_id=admin_id,
        )
        call_command("bootstrap_workspace")

        self.assertEqual(Role.objects.count(), 7)
        self.assertEqual(Service.objects.count(), 10)
        self.assertEqual(Permission.objects.count(), 99)
        self.assertEqual(RolePermission.objects.filter(is_active=True).count(), 113)
        self.assertTrue(Role.objects.filter(pk=custom.pk, role_name="OJT").exists())
        self.assertTrue(AccountRole.objects.filter(account_id=admin_id, role__role_name="Admin").exists())

        database_readiness = {
            "cl02_clearance_requirements": activation_readiness.check_cl02_clearance_requirements(),
            "mt03_access_control": activation_readiness.check_mt03_access_control(),
            "mt04_signatures": activation_readiness.check_mt04_signatures(),
            "v25_clearance_delegation": activation_readiness.v25_provisioning_failures(),
            "v26_ordinary_delegation": activation_readiness.v26_provisioning_failures(),
            "v27_ordinary_management": activation_readiness.v27_provisioning_failures(
                validate_catalogue().data
            ),
        }
        self.assertEqual(database_readiness, {name: [] for name in database_readiness})
        local = mode_environment(
            "local",
            env={"WORKSPACE_OUTBOX_KEK_V1_B64": base64.b64encode(b"x" * 32).decode("ascii")},
            database=database_readiness,
        )
        available = {feature["key"] for feature in local["features"] if feature["status"] == "available"}
        self.assertTrue({
            "wf02.applicant_reviews",
            "wf02.account_directory",
            "wf02.applicant_decisions",
            "wf02.bulk_decisions",
            "mt03.access_control_management",
            "wf11.academic_configuration",
            "wf05.enrollment_verification",
            "wf06.instructor_class_lists",
            "mt04.signatures",
            "mt03.custom_role_delegation",
            "mt03.ordinary_delegation_v26",
            "mt03.ordinary_management_v27",
        }.issubset(available))

        before_sql_repeat = (
            tuple(Role.objects.order_by("role_name").values_list("role_name", "description", "is_active")),
            tuple(Service.objects.order_by("service_code").values_list(
                "service_code", "service_name", "description", "is_active"
            )),
            tuple(Permission.objects.order_by("permission_code").values_list(
                "permission_code", "service__service_code", "permission_name",
                "module_name", "action_name", "description"
            )),
            tuple(RolePermission.objects.order_by("role__role_name", "permission__permission_code").values_list(
                "role__role_name", "permission__permission_code", "is_active", "granted_by_id"
            )),
        )
        seed = Path(__file__).resolve().parents[3] / "scripts" / "sql" / "workspace_seed.sql"
        with connection.cursor() as cursor:
            for line in seed.read_text(encoding="utf-8").splitlines():
                statement = line.strip()
                if statement and not statement.startswith("--") and statement.endswith(";"):
                    cursor.execute(statement)
        after_sql_repeat = (
            tuple(Role.objects.order_by("role_name").values_list("role_name", "description", "is_active")),
            tuple(Service.objects.order_by("service_code").values_list(
                "service_code", "service_name", "description", "is_active"
            )),
            tuple(Permission.objects.order_by("permission_code").values_list(
                "permission_code", "service__service_code", "permission_name",
                "module_name", "action_name", "description"
            )),
            tuple(RolePermission.objects.order_by("role__role_name", "permission__permission_code").values_list(
                "role__role_name", "permission__permission_code", "is_active", "granted_by_id"
            )),
        )
        self.assertEqual(after_sql_repeat, before_sql_repeat)

        instructor_role = Role.objects.get(role_name="Instructor")
        instructor = Account.objects.create_user(
            school_id="INSTRUCTOR-001",
            email="instructor@example.edu.ph",
            password="Instructor-Account!123",
            requested_role=instructor_role,
        )
        instructor.is_active = True
        instructor.request_status = "Approved"
        instructor.save(update_fields=["is_active", "request_status"])
        AccountRole.objects.create(account=instructor, role=instructor_role)

        with override_settings(WORKSPACE_ROLE_CONFIGURATION_OPERATORS=(operator.school_id,)):
            with patch("sys.stdin.isatty", return_value=True), \
                    patch("builtins.input", return_value=operator.school_id), \
                    patch("getpass.getpass", return_value=self.operator_password):
                call_command("bootstrap_workspace", technical_super_admin_id=instructor.pk)

        self.assertEqual(
            set(AccountRole.objects.filter(account=instructor).values_list("role__role_name", flat=True)),
            {"Instructor", "Admin", "Technical Super Admin"},
        )
