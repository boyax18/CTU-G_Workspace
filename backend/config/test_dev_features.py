"""Development launcher registry contract; no database required.

Run: python -m unittest config.test_dev_features
"""
import re
import unittest
from pathlib import Path

from config import dev_features as registry
from config.lan_role_context import LAN_ACK, validate_lan_dev_role_context

REPO = Path(__file__).resolve().parents[2]
KEY = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="  # 32 bytes, test-only


class ModeEnvironmentTests(unittest.TestCase):
    def test_lan_mode_uses_normal_settings_and_option_a_for_detected_ip(self):
        result = registry.mode_environment("lan", lan_ip="192.168.7.20", env={"CTUG_ROLE_CONTEXT_LAN_DEV_IPS": "10.0.0.9"})
        backend = result["backend_env"]
        self.assertEqual(backend["DJANGO_SETTINGS_MODULE"], "config.settings")
        self.assertEqual(backend["CTUG_ROLE_CONTEXT_LAN_DEV_ACK"], LAN_ACK)
        self.assertEqual(backend["CTUG_ROLE_CONTEXT_LAN_DEV_IPS"], "192.168.7.20")
        self.assertEqual(backend["CTUG_ROLE_CONTEXT_NORMAL_DEV_ACK"], "")
        self.assertEqual(result["url"], "http://192.168.7.20:5173")
        self.assertNotIn("DB_NAME", backend)  # the database always comes from backend/.env
        # The produced environment satisfies the unchanged Option A gate for ctug_workspace.
        hosts = backend["WORKSPACE_ALLOWED_HOSTS"].split(",")
        origins = backend["WORKSPACE_CSRF_TRUSTED_ORIGINS"].split(",")
        self.assertEqual(validate_lan_dev_role_context(
            {**backend, "WORKSPACE_DEPLOYMENT_PROFILE": "local"}, debug=True, allowed_hosts=hosts,
            database={"ENGINE": "django.db.backends.mysql", "NAME": "ctug_workspace", "HOST": "127.0.0.1"},
            csrf_origins=origins, session_secure=False, csrf_secure=False), "192.168.7.20")

    def test_lan_mode_never_offers_decisions(self):
        result = registry.mode_environment("lan", lan_ip="192.168.7.20", env={"WORKSPACE_OUTBOX_KEK_V1_B64": KEY})
        flags = result["frontend_env"]
        self.assertEqual(flags["VITE_WORKSPACE_REGISTRATION_REVIEW_LIST_ENABLED"], "1")
        self.assertEqual(flags["VITE_WORKSPACE_ACCOUNT_DIRECTORY_ENABLED"], "1")
        for name in ("VITE_WORKSPACE_REGISTRATION_APPROVAL_ENABLED", "VITE_WORKSPACE_BULK_REGISTRATION_REVIEW_ENABLED",
                     "VITE_WORKSPACE_ACCOUNT_STATUS_ENABLED", "VITE_WORKSPACE_ROLE_ASSIGNMENT_ENABLED"):
            self.assertEqual(flags[name], "0", name)
        self.assertNotIn("WORKSPACE_BULK_REGISTRATION_REVIEW_ENABLED", result["backend_env"])

    def test_local_mode_uses_existing_loopback_decision_profile(self):
        result = registry.mode_environment("local", env={"WORKSPACE_OUTBOX_KEK_V1_B64": KEY})
        backend = result["backend_env"]
        self.assertEqual(backend["DJANGO_SETTINGS_MODULE"], "config.review_decision_local_settings")
        self.assertEqual(backend["CTUG_REVIEW_LOCAL_ACK"], "LOCAL_REVIEW_ONLY")
        self.assertEqual(backend["CTUG_ROLE_CONTEXT_LAN_DEV_ACK"], "")
        self.assertEqual(backend["WORKSPACE_ALLOWED_HOSTS"], "localhost,127.0.0.1,[::1]")
        self.assertEqual(backend["WORKSPACE_BULK_REGISTRATION_REVIEW_ENABLED"], "1")
        self.assertEqual(result["frontend_env"]["VITE_WORKSPACE_BULK_REGISTRATION_REVIEW_ENABLED"], "1")
        self.assertIn("127.0.0.1", result["frontend_args"])

    def test_missing_outbox_key_blocks_decisions_and_dependents(self):
        result = registry.mode_environment("local", env={})
        status = {f["key"]: f["status"] for f in result["features"]}
        self.assertEqual(status["wf02.applicant_decisions"], "blocked")
        self.assertEqual(status["wf02.bulk_decisions"], "blocked")
        self.assertEqual(result["frontend_env"]["VITE_WORKSPACE_REGISTRATION_APPROVAL_ENABLED"], "0")
        self.assertNotIn("WORKSPACE_BULK_REGISTRATION_REVIEW_ENABLED", result["backend_env"])

    def test_instructor_class_lists_are_loopback_only(self):
        local = registry.mode_environment("local", env={}, database={"cl02_clearance_requirements": []})
        lan = registry.mode_environment("lan", lan_ip="192.168.7.20", env={})
        switch = "WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED"
        self.assertEqual(local["backend_env"][switch], "1")
        self.assertEqual(local["frontend_env"][f"VITE_{switch}"], "1")
        self.assertNotIn(switch, lan["backend_env"])
        self.assertEqual(lan["frontend_env"][f"VITE_{switch}"], "0")

    def test_invalid_mode_or_ip_refused(self):
        with self.assertRaises(ValueError):
            registry.mode_environment("production")
        for raw in ("8.8.8.8", "169.254.1.1", "0.0.0.0", "", "host"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                registry.mode_environment("lan", lan_ip=raw, env={})


class DatabasePrerequisiteTests(unittest.TestCase):
    """R1 (owner-authorized 3 Dec 2026): database prerequisites are fail-closed."""

    GATED = {"mt03.access_control_management": ("CTUG_MT03_LOCAL_ACK", "VITE_WORKSPACE_CUSTOM_ROLES_ENABLED"),
             "wf05.student_onboarding": ("WORKSPACE_STUDENT_ONBOARDING_ENABLED", "VITE_WORKSPACE_STUDENT_ONBOARDING_ENABLED"),
             "mt04.signatures": ("WORKSPACE_SIGNATURES_ENABLED", "VITE_WORKSPACE_SIGNATURES_ENABLED"),
             "mt03.custom_role_delegation": ("CTUG_MT03_DELEGATION_LOCAL_ACK", None),
             "mt03.ordinary_delegation_v26": ("CTUG_MT03_DELEGATION_V26_LOCAL_ACK", None),
             "mt03.ordinary_management_v27": ("CTUG_MT03_ORDINARY_MANAGEMENT_V27_LOCAL_ACK", None)}
    READY = {"mt03_access_control": [], "cl02_clearance_requirements": [], "mt04_signatures": [], "v25_clearance_delegation": [],
             "v26_ordinary_delegation": [], "v27_ordinary_management": []}

    def launch(self, database):
        result = registry.mode_environment("local", env={"WORKSPACE_OUTBOX_KEK_V1_B64": KEY}, database=database)
        return result, {f["key"]: f for f in result["features"]}

    def assert_off(self, result, features, key, reason_fragment):
        switch, flag = self.GATED[key]
        self.assertEqual(features[key]["status"], "blocked", key)
        self.assertTrue(any(reason_fragment in r for r in features[key]["reasons"]), features[key]["reasons"])
        self.assertNotIn(switch, result["backend_env"], key)
        if flag:
            self.assertEqual(result["frontend_env"][flag], "0", key)

    def test_declared_checks_and_local_only(self):
        self.assertEqual(registry.database_prerequisite_names("local"),
                         ("mt03_access_control", "cl02_clearance_requirements", "mt04_signatures",
                          "cl01_departmental_appointments", "fin_financial_operations", "fin_cash_payments",
                          "fin_expenses", "fin_revenue", "fin_corrections", "fin_student_fees",
                          "fin_reports", "cl_phase3_clearance", "v25_clearance_delegation",
                          "v26_ordinary_delegation", "v27_ordinary_management"))
        self.assertEqual(registry.database_prerequisite_names("lan"), ())
        lan = registry.mode_environment("lan", lan_ip="192.168.7.20", env={}, database=self.READY)
        for key, (switch, flag) in self.GATED.items():
            self.assertNotIn(switch, lan["backend_env"], key)  # LAN never, even with every check passing
            if flag:
                self.assertEqual(lan["frontend_env"][flag], "0")

    def test_int05_switches_require_local_readiness(self):
        features = [feature for feature in registry.FEATURES if feature.key.startswith(("wf06.", "wf07."))
                    and feature.key != "wf06.instructor_class_lists"]
        self.assertEqual(len(features), 13)
        self.assertEqual(sum(len(feature.backend_env) for feature in features), 14)
        ready = {name: [] for name in registry.database_prerequisite_names("local")}
        local, _ = self.launch(ready)
        unchecked, _ = self.launch(None)
        lan = registry.mode_environment("lan", lan_ip="192.168.7.20", env={}, database=ready)
        for feature in features:
            with self.subTest(feature=feature.key):
                for switch, value in feature.backend_env.items():
                    self.assertEqual(local["backend_env"].get(switch), value)
                    self.assertNotIn(switch, unchecked["backend_env"])
                    self.assertNotIn(switch, lan["backend_env"])
                for flag in feature.frontend_flags:
                    self.assertEqual(local["frontend_env"][flag], "1")
                    self.assertEqual(unchecked["frontend_env"][flag], "0")
                    self.assertEqual(lan["frontend_env"][flag], "0")

    def test_unverified_is_off(self):
        for database in (None, {}, "ready", {"mt03_access_control": None}, {"mt03_access_control": [""]},
                         {"mt03_access_control": "", "mt04_signatures": [], "v25_clearance_delegation": []}):
            with self.subTest(database=database):
                result, features = self.launch(database)
                self.assert_off(result, features, "mt03.access_control_management", "not verified")
                for marker in ("CTUG_ACCESS_CONTROL_LOCAL_ROUTES_ACK", "CTUG_WF0302_LOCAL_MUTATION_ACK",
                               "CTUG_WF0303_LOCAL_MUTATION_ACK", "CTUG_WF0304_LOCAL_MUTATION_ACK"):
                    self.assertNotIn(marker, result["backend_env"])
                self.assertEqual(features["mt03.custom_role_delegation"]["status"], "blocked")
                self.assertEqual(features["mt03.ordinary_delegation_v26"]["status"], "blocked")
                self.assertEqual(features["mt03.ordinary_management_v27"]["status"], "blocked")
        result, features = self.launch(None)
        self.assert_off(result, features, "mt04.signatures", "not verified")
        self.assertEqual(features["wf02.applicant_reviews"]["status"], "available")  # unrelated features unaffected

    def test_missing_incomplete_or_invalid_prerequisites_keep_the_feature_off_with_reasons(self):
        cases = {"mt04_signatures": ["migration signatures.0001_signatures is not applied"],
                 "cl02_clearance_requirements": ["migration clearance.0005_reconcile_legacy_final_requirements is not applied"],
                 "mt03_access_control": ["permission access_control.roles.custom.manage is not provisioned"],
                 "v25_clearance_delegation": ["permission access_control.delegate.clearance differs from the catalogue "
                                              "definition"],
                 "v26_ordinary_delegation": ["catalogue v2.6 or the owner's local-development authorization does not "
                                             "validate"],
                 "v27_ordinary_management": ["the configured ordinary-management policy is not exactly the reviewed "
                                             "v2.7 policy"]}
        for name, reasons in cases.items():
            with self.subTest(name=name):
                result, features = self.launch({**self.READY, name: reasons})
                key = {"mt03_access_control": "mt03.access_control_management", "mt04_signatures": "mt04.signatures",
                       "cl02_clearance_requirements": "wf05.student_onboarding",
                       "v25_clearance_delegation": "mt03.custom_role_delegation",
                       "v26_ordinary_delegation": "mt03.ordinary_delegation_v26",
                       "v27_ordinary_management": "mt03.ordinary_management_v27"}[name]
                self.assert_off(result, features, key, f"{name}: {reasons[0]}")
        result, features = self.launch({**self.READY, "cl02_clearance_requirements": ["migration missing"]})
        self.assertEqual(features["wf05.student_onboarding_finalization"]["status"], "blocked")
        self.assertNotIn("WORKSPACE_HISTORICAL_PARTICIPATION_CORRECTION_ENABLED", result["backend_env"])
        self.assertNotIn("WORKSPACE_DEPARTMENTAL_APPOINTMENTS_ENABLED", result["backend_env"])
        # Requirements cascade: delegation never outlives MT-03 or MT-04.
        result, features = self.launch({**self.READY, "mt04_signatures": ["x"]})
        self.assertIn("requires mt04.signatures", features["mt03.custom_role_delegation"]["reasons"])
        self.assertNotIn("CTUG_MT03_DELEGATION_LOCAL_ACK", result["backend_env"])
        self.assertEqual(features["mt03.access_control_management"]["status"], "available")
        # v2.6 never outlives v2.5, and a failing v2.6 check leaves the v2.5 policy in force.
        result, features = self.launch({**self.READY, "v25_clearance_delegation": ["x"]})
        self.assertIn("requires mt03.custom_role_delegation", features["mt03.ordinary_delegation_v26"]["reasons"])
        self.assertNotIn("CTUG_MT03_DELEGATION_V26_LOCAL_ACK", result["backend_env"])
        result, features = self.launch({**self.READY, "v26_ordinary_delegation": ["x"]})
        self.assertEqual(result["backend_env"]["CTUG_MT03_DELEGATION_LOCAL_ACK"], "LOCAL_V25_CLEARANCE_CUSTOM_ROLES")
        self.assertNotIn("CTUG_MT03_DELEGATION_V26_LOCAL_ACK", result["backend_env"])
        # v2.7 never outlives v2.6, and a failing v2.7 check leaves the v2.6 policy in force.
        self.assertIn("requires mt03.ordinary_delegation_v26", features["mt03.ordinary_management_v27"]["reasons"])
        self.assertNotIn("CTUG_MT03_ORDINARY_MANAGEMENT_V27_LOCAL_ACK", result["backend_env"])
        result, features = self.launch({**self.READY, "v27_ordinary_management": ["x"]})
        self.assertEqual(result["backend_env"]["CTUG_MT03_DELEGATION_V26_LOCAL_ACK"], "LOCAL_V26_ORDINARY_DELEGATION")
        self.assertNotIn("CTUG_MT03_ORDINARY_MANAGEMENT_V27_LOCAL_ACK", result["backend_env"])

    def test_complete_prerequisites_enable_exactly_the_feature(self):
        result, features = self.launch(self.READY)
        for key, (switch, flag) in self.GATED.items():
            self.assertEqual(features[key]["status"], "available", key)
            self.assertIn(switch, result["backend_env"])
            if flag:
                self.assertEqual(result["frontend_env"][flag], "1")
        self.assertEqual(result["backend_env"]["CTUG_MT03_DELEGATION_LOCAL_ACK"], "LOCAL_V25_CLEARANCE_CUSTOM_ROLES")
        self.assertEqual(result["backend_env"]["CTUG_MT03_DELEGATION_V26_LOCAL_ACK"], "LOCAL_V26_ORDINARY_DELEGATION")
        self.assertEqual(result["backend_env"]["CTUG_MT03_ORDINARY_MANAGEMENT_V27_LOCAL_ACK"],
                         "LOCAL_V27_ORDINARY_MANAGEMENT")

    def test_settings_candidate_is_never_the_default(self):
        candidate = registry.mode_environment("local", env={}, database=registry.SETTINGS_CHECK_CANDIDATE)
        self.assertIn("CTUG_MT03_LOCAL_ACK", candidate["backend_env"])
        default = registry.mode_environment("local", env={})
        self.assertNotIn("CTUG_MT03_LOCAL_ACK", default["backend_env"])
        preflight = (REPO / "backend" / "scripts" / "ctug_dev_preflight.py").read_text(encoding="utf-8")
        # The candidate only loads settings; the reported environment is recomputed from the verified results.
        self.assertEqual(preflight.count("SETTINGS_CHECK_CANDIDATE"), 1)
        self.assertIn("database=results", preflight)
        self.assertNotIn("report.update(candidate", preflight)


class RegistryTests(unittest.TestCase):
    def test_flags_exist_in_frontend_and_requirements_known(self):
        source = "\n".join(p.read_text(encoding="utf-8") for p in (REPO / "frontend" / "src").rglob("*.ts"))
        keys = [f.key for f in registry.FEATURES]
        self.assertEqual(len(keys), len(set(keys)))
        readiness = (REPO / "backend" / "apps" / "access_control" / "activation_readiness.py").read_text(encoding="utf-8")
        CHECKS = set(re.findall(r'^    "([a-z0-9_]+)": check_', readiness, re.MULTILINE))  # no Django setup here
        for item in registry.FEATURES:
            self.assertTrue(set(item.requires) <= set(keys[:keys.index(item.key)]), item.key)
            self.assertTrue(item.modes <= registry.MODES)
            self.assertTrue(set(item.database_prerequisites) <= set(CHECKS), item.key)
            for flag in item.frontend_flags:
                self.assertIn(flag, source)

    def test_launcher_is_feature_agnostic_and_ascii(self):
        text = (REPO / "Start-CTUG-LAN.ps1").read_text(encoding="utf-8")
        self.assertTrue(text.isascii(), "Windows PowerShell 5.1 reads BOM-less scripts as ANSI")
        for pattern in (r"VITE_WORKSPACE_", r"WORKSPACE_\w+_ENABLED", r"\bWF-?\d", r"registration-requests",
                        r"synthetic", r"ctug_lan", r"migrate"):
            with self.subTest(pattern=pattern):
                self.assertIsNone(re.search(pattern, text, re.IGNORECASE))


if __name__ == "__main__":
    unittest.main()
