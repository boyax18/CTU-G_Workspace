"""R1 launcher readiness checks (owner-authorized 3 Dec 2026): missing, incomplete, invalid and complete states.

Run: python manage.py test apps.access_control.test_mt03_activation_readiness --settings=config.test_settings --noinput

Disposable MySQL only. The real Technical Super Admin procedure, the real Academic Settings phase-one provisioning
and the real MT-03/MT-04 and catalogue v2.5 provisioning commands build the state; activation_readiness must report
every gap (and config.dev_features must then keep the feature, its backend switches and its frontend flags OFF), and
report nothing once the authorized state is complete. Nothing here touches ctug_workspace.
"""

from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db import DatabaseError, connection
from django.test import TestCase, override_settings

from apps.signatures.models import Signature
from config import dev_features as registry

from . import activation_readiness as readiness
from .catalogue import validation_v2_4 as v24
from .catalogue import validation_v2_5 as v25
from .custom_roles import CUSTOM_ROLES_CODE
from .management.commands import provision_academic_settings_phase1_local_dev as phase1
from .management.commands import provision_access_control_mt03_mt04_local_dev as mt0304
from .management.commands import provision_access_control_v2_5_delegation_local_dev as provision_v25
from .models import Permission, Role, RolePermission, Service
from .test_wf0301_role_assignment import GATES, World, configure

if (not getattr(settings, "REGISTRATION_TEST_DATABASE", "").startswith("test_ctug_registration_")
        or settings.TEST_RUNNER != "config.test_runner.IsolatedMySQLRunner"):
    raise ImproperlyConfigured("Readiness tests require isolated config.test_settings.")

SIGNATURE = "clearance.signatures.self.manage"
DELEGATE = v25.DELEGATE_CLEARANCE_CODE
NAMES = ("mt03_access_control", "mt04_signatures", "v25_clearance_delegation")
DELEGATION_ON = dict(ACCESS_CONTROL_DELEGATION_POLICY=v25.policy_as_settings(),
                     ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED=True)


def build_world(*, provision=True):
    """The real procedures, exactly as the framework governance tests use them."""
    w = World()
    w.technical_holder = w.account("0031001", "Instructor")
    w.actor = w.account("R1-PROV", "Admin")  # provisioning actor: Admin without Technical Super Admin
    with override_settings(**GATES):
        configure("grant-technical-super-admin", w.technical_holder)  # the six-code profile
    for phase, confirmation in phase1.TEST_CONFIRM.items():
        phase1.run(phase=phase, actor_account_id=w.actor.pk, confirmation=confirmation, apply=True)
    if provision:
        assert run_command("provision_access_control_mt03_mt04_local_dev", w.actor, mt0304.TEST_CONFIRM) == "ACTIVATED"
    return w


def run_command(name, actor, confirmation=None):
    stdout = StringIO()
    options = {"apply": True, "confirm": confirmation} if confirmation else {}
    call_command(name, actor_account_id=actor.pk, stdout=stdout, **options)
    return stdout.getvalue().strip().split()[-1]


def launch(results):
    result = registry.mode_environment("local", env={}, database=results)
    return result, {f["key"]: f for f in result["features"]}


class UnprovisionedReadinessTests(TestCase):
    """MISSING: migrations applied, but nothing of MT-03/MT-04/v2.5 provisioned."""

    @classmethod
    def setUpTestData(cls):
        cls.w = build_world(provision=False)

    def test_missing_provisioning_blocks_every_feature_with_reasons(self):
        results = readiness.evaluate(NAMES)
        self.assertIn(f"permission {CUSTOM_ROLES_CODE} is not provisioned", results["mt03_access_control"])
        self.assertIn(f"Technical Super Admin does not hold {CUSTOM_ROLES_CODE}", results["mt03_access_control"])
        self.assertEqual(results["mt04_signatures"], [f"permission {SIGNATURE} is not provisioned"])
        self.assertIn(f"permission {DELEGATE} is not provisioned", results["v25_clearance_delegation"])
        self.assertIn("the reviewed delegation policy is not configured", results["v25_clearance_delegation"])
        result, features = launch(results)
        for key in ("mt03.access_control_management", "mt04.signatures", "mt03.custom_role_delegation"):
            self.assertEqual(features[key]["status"], "blocked", key)
        for name in ("CTUG_ACCESS_CONTROL_LOCAL_ROUTES_ACK", "CTUG_MT03_LOCAL_ACK", "WORKSPACE_SIGNATURES_ENABLED",
                     "CTUG_MT03_DELEGATION_LOCAL_ACK"):
            self.assertNotIn(name, result["backend_env"], name)
        for flag in ("VITE_WORKSPACE_CUSTOM_ROLES_ENABLED", "VITE_WORKSPACE_ROLE_ASSIGNMENT_ENABLED",
                     "VITE_WORKSPACE_SIGNATURES_ENABLED"):
            self.assertEqual(result["frontend_env"][flag], "0", flag)
        self.assertTrue(any(f"mt04_signatures: permission {SIGNATURE} is not provisioned" in reason
                            for reason in features["mt04.signatures"]["reasons"]))

    def test_rows_created_outside_the_authorized_command_are_refused(self):
        # INVALID: an exact definition and its default bindings, but no provisioning receipts.
        data = v24.validate_catalogue().data
        definition = next(p for p in data["permissions"] if p["permission_code"] == SIGNATURE)
        permission = Permission.objects.create(
            service=Service.objects.get(service_code="clearance"), permission_code=SIGNATURE,
            permission_name=definition["permission_name"], module_name=definition["module_name"],
            action_name=definition["action_name"], description=definition["description"])
        for name in ("Instructor", "Treasurer", "Admin"):
            RolePermission.objects.create(role=Role.objects.get(role_name=name), permission=permission)
        self.assertEqual(readiness.check("mt04_signatures"),
                         [f"the provisioning receipts for {SIGNATURE} are incomplete (not provisioned by the authorized "
                          "local command)"])

    def test_v25_provisioning_requires_verified_mt03_and_mt04(self):
        with self.assertRaisesMessage(Exception, "MT-03 and MT-04 must be provisioned and verified first"):
            run_command("provision_access_control_v2_5_delegation_local_dev", self.w.actor, provision_v25.TEST_CONFIRM)
        self.assertFalse(Permission.objects.filter(permission_code=DELEGATE).exists())


class ProvisionedReadinessTests(TestCase):
    """COMPLETE after the real MT-03/MT-04 command; INCOMPLETE and INVALID by targeted changes."""

    @classmethod
    def setUpTestData(cls):
        cls.w = build_world()

    def test_complete_mt03_and_mt04_are_ready_and_enabled(self):
        results = readiness.evaluate(NAMES)
        self.assertEqual((results["mt03_access_control"], results["mt04_signatures"]), ([], []))
        self.assertTrue(results["v25_clearance_delegation"])  # v2.5 not provisioned: delegation stays off
        result, features = launch(results)
        self.assertEqual(features["mt03.access_control_management"]["status"], "available")
        self.assertEqual(features["mt04.signatures"]["status"], "available")
        self.assertEqual(features["mt03.custom_role_delegation"]["status"], "blocked")
        self.assertEqual(result["backend_env"]["WORKSPACE_SIGNATURES_ENABLED"], "1")
        self.assertEqual(result["frontend_env"]["VITE_WORKSPACE_CUSTOM_ROLES_ENABLED"], "1")
        self.assertNotIn("CTUG_MT03_DELEGATION_LOCAL_ACK", result["backend_env"])

    def test_incomplete_bindings_block(self):
        RolePermission.objects.filter(permission__permission_code=SIGNATURE, role__role_name="Instructor").update(is_active=False)
        self.assertEqual(readiness.check("mt04_signatures"), [f"{SIGNATURE} is not actively bound to Instructor"])
        RolePermission.objects.filter(permission__permission_code=CUSTOM_ROLES_CODE).update(is_active=False)
        failures = readiness.check("mt03_access_control")
        self.assertIn(f"{CUSTOM_ROLES_CODE} is not actively bound to Technical Super Admin", failures)
        self.assertIn(f"Technical Super Admin does not hold {CUSTOM_ROLES_CODE}", failures)
        Role.objects.filter(role_name="Technical Super Admin").update(is_active=False)
        self.assertIn("the Technical Super Admin role is missing or inactive", readiness.check("mt03_access_control"))

    def test_invalid_definitions_bindings_and_services_block(self):
        Permission.objects.filter(permission_code=SIGNATURE).update(description="Changed outside governance")
        self.assertEqual(readiness.check("mt04_signatures"), [f"permission {SIGNATURE} differs from the catalogue definition"])
        Permission.objects.filter(permission_code=SIGNATURE).update(
            description=next(p for p in v24.validate_catalogue().data["permissions"]
                             if p["permission_code"] == SIGNATURE)["description"])
        self.assertEqual(readiness.check("mt04_signatures"), [])
        # The Student binding is an owner-approved canonical default (canonical_default_bindings.json, 10 Dec 2026):
        # allowed without an audited change, and not required by MT-04.
        student = RolePermission.objects.create(role=Role.objects.get(role_name="Student"),
                                                permission=Permission.objects.get(permission_code=SIGNATURE))
        self.assertEqual(readiness.check("mt04_signatures"), [])
        student.delete()
        self.assertEqual(readiness.check("mt04_signatures"), [])
        technical = RolePermission.objects.create(role=Role.objects.get(role_name="Technical Super Admin"),
                                                  permission=Permission.objects.get(permission_code=SIGNATURE))
        self.assertEqual(readiness.check("mt04_signatures"),
                         [f"{SIGNATURE} is bound to a role outside the catalogue defaults (Technical Super Admin)"])
        technical.delete()
        # A custom role may hold the signature code (only through the reviewed delegation), never a governance code.
        clerk = Role.objects.create(role_name="Library Clerk")
        RolePermission.objects.create(role=clerk, permission=Permission.objects.get(permission_code=SIGNATURE))
        self.assertEqual(readiness.check("mt04_signatures"), [])
        RolePermission.objects.create(role=clerk, permission=Permission.objects.get(permission_code=CUSTOM_ROLES_CODE))
        self.assertIn(f"{CUSTOM_ROLES_CODE} is bound to a role outside the catalogue defaults (Library Clerk)",
                      readiness.check("mt03_access_control"))
        Service.objects.filter(service_code="clearance").update(is_active=False)
        self.assertIn("service clearance is inactive", readiness.check("mt04_signatures"))

    def test_invalid_catalogue_or_authorization_blocks(self):
        refusal = v24.CatalogueV24ValidationError("not authorized")
        for target in ("require_local_development_authorization", "validate_catalogue"):
            with self.subTest(target=target), patch.object(v24, target, side_effect=refusal):
                for name in ("mt03_access_control", "mt04_signatures"):
                    self.assertEqual(readiness.check(name),
                                     ["catalogue v2.4 or the owner's local-development authorization does not validate"])
                self.assertEqual(readiness.check("v25_clearance_delegation"),
                                 ["catalogue v2.5 or the owner's local-development authorization does not validate"])

    def test_pending_migrations_and_missing_tables_block(self):
        plan = [(SimpleNamespace(app_label="signatures", name="0001_signatures"), False),
                (SimpleNamespace(app_label="clearance", name="0002_requirement_signoffs"), False),
                (SimpleNamespace(app_label="finance", name="0099_unrelated"), False)]
        with patch("django.db.migrations.executor.MigrationExecutor.migration_plan", return_value=plan):
            self.assertEqual(readiness.check("mt04_signatures")[:2],
                             ["migration signatures.0001_signatures is not applied",
                              "migration clearance.0002_requirement_signoffs is not applied"])
            self.assertEqual(readiness.check("mt03_access_control"), [])  # unrelated apps do not block MT-03
        real = connection.introspection.table_names
        with patch.object(connection.introspection, "table_names",
                          side_effect=lambda *a, **k: [t for t in real(*a, **k) if t != Signature._meta.db_table]):
            self.assertEqual(readiness.check("mt04_signatures"), [f"table {Signature._meta.db_table} is missing"])

    def test_unverifiable_or_unknown_checks_fail_closed(self):
        with patch.object(readiness, "_definition_failures", side_effect=DatabaseError("connection lost")):
            self.assertEqual(readiness.check("mt04_signatures"), ["could not be verified (DatabaseError); kept off"])
        self.assertEqual(readiness.check("not_a_check"), ["unknown database prerequisite (kept off)"])
        with patch.object(readiness, "_migration_failures", side_effect=RuntimeError("boom")):
            result, features = launch(readiness.evaluate(NAMES))
        self.assertEqual(features["mt03.access_control_management"]["status"], "blocked")
        self.assertNotIn("CTUG_MT03_LOCAL_ACK", result["backend_env"])

    def test_v25_delegation_ready_only_when_provisioned_and_exactly_configured(self):
        self.assertEqual(run_command("provision_access_control_v2_5_delegation_local_dev", self.w.actor,
                                     provision_v25.TEST_CONFIRM), "ACTIVATED")
        self.assertEqual(readiness.check("v25_clearance_delegation"),
                         ["the reviewed delegation policy is not configured"])  # marker off: still OFF
        with override_settings(**DELEGATION_ON):
            self.assertEqual(readiness.check("v25_clearance_delegation"), [])
            result, features = launch(readiness.evaluate(NAMES))
            self.assertEqual(features["mt03.custom_role_delegation"]["status"], "available")
            self.assertEqual(result["backend_env"]["CTUG_MT03_DELEGATION_LOCAL_ACK"], "LOCAL_V25_CLEARANCE_CUSTOM_ROLES")
        broader = {"clearance": {**v25.policy_as_settings()["clearance"], "role_names": ["Student", "Instructor"]}}
        with override_settings(**{**DELEGATION_ON, "ACCESS_CONTROL_DELEGATION_POLICY": broader}):
            self.assertEqual(readiness.check("v25_clearance_delegation"),
                             ["the configured delegation policy is not exactly the reviewed custom-roles-only policy"])
        with override_settings(**DELEGATION_ON):
            RolePermission.objects.create(role=Role.objects.get(role_name="Admin"),
                                          permission=Permission.objects.get(permission_code=DELEGATE))
            self.assertEqual(readiness.check("v25_clearance_delegation"),
                             [f"{DELEGATE} is bound to a role outside the catalogue defaults (Admin)"])
