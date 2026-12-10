"""MT-03 / MT-04 local activation wiring (owner-authorized 3 Dec 2026). No database required.

Run: python manage.py test config.test_mt03_mt04_local_activation --settings=config.test_settings --noinput

- The launcher's LOCAL mode sets exactly the Access Control Management markers and the signature switch; LAN sets none.
- The loopback decision URLconf mounts the WF-03.01-03.04 and MT-03 routes only with the exact marker, and every
  mounted API route is classified by the Student dashboard gate. config.urls never mounts them.
- Every marker and switch is default OFF, the signature switch is refused outside the local profile, and the
  unfinished clearance signing switch is never read from the environment.
"""

import ast
import importlib
import re
from itertools import takewhile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.urls import Resolver404, URLPattern, URLResolver, clear_url_caches, get_resolver, resolve

from apps.academic import student_gate
from config import dev_features as registry

MARKERS = {
    "CTUG_ACCESS_CONTROL_LOCAL_ROUTES_ACK": "LOCAL_MT03_WF0301_WF0304",
    "CTUG_ROLE_ASSIGNMENT_LOCAL_ACK": "LOCAL_WF0301_D87",
    "CTUG_WF0302_LOCAL_ACK": "LOCAL_WF0302", "CTUG_WF0302_LOCAL_MUTATION_ACK": "LOCAL_WF0302_MUTATIONS",
    "CTUG_WF0303_LOCAL_ACK": "LOCAL_WF0303", "CTUG_WF0303_LOCAL_MUTATION_ACK": "LOCAL_WF0303_MUTATIONS",
    "CTUG_WF0303_LOCAL_EVALUATION_ACK": "LOCAL_WF0303_EVALUATION",
    "CTUG_WF0304_LOCAL_ACK": "LOCAL_WF0304", "CTUG_WF0304_LOCAL_MUTATION_ACK": "LOCAL_WF0304_MUTATIONS",
    "CTUG_MT03_LOCAL_ACK": "LOCAL_MT03_CUSTOM_ROLES", "CTUG_MT03_LOCAL_MUTATION_ACK": "LOCAL_MT03_CUSTOM_ROLE_MUTATIONS",
    "CTUG_MT03_CATALOGUE_LOCAL_ACK": "LOCAL_MT03_PERMISSION_CATALOGUE",
}
NOT_ACTIVATED = ("CTUG_ORDINARY_ROLE_ASSIGNMENT_LOCAL_ACK", "CTUG_APPOINTMENT_REGISTRY_LOCAL_ACK",
                 "CTUG_APPOINTMENT_RUNTIME_LOCAL_ACK", "CTUG_WF0305_LOCAL_INSPECT_ACK", "CTUG_WF0306_AUDIT_LOCAL_ACK",
                 "WORKSPACE_CLEARANCE_SIGNING_ENABLED", "WORKSPACE_P3C6_REQUIRE_VERIFIED_WRITER",
                 "ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED")
FLAGS = ("VITE_WORKSPACE_ROLE_ASSIGNMENT_ENABLED", "VITE_WORKSPACE_WF0302_ROLE_PERMISSIONS_ENABLED",
         "VITE_WORKSPACE_WF0303_ACCOUNT_GRANTS_ENABLED", "VITE_WORKSPACE_WF0304_ACCOUNT_RESTRICTIONS_ENABLED",
         "VITE_WORKSPACE_CUSTOM_ROLES_ENABLED", "VITE_WORKSPACE_PERMISSION_CATALOGUE_ENABLED",
         "VITE_WORKSPACE_SIGNATURES_ENABLED")
ROUTES = ("/api/v1/admin/role-assignments/", "/api/v1/admin/role-permissions/roles/", "/api/v1/admin/account-grants/accounts/",
          "/api/v1/admin/account-restrictions/accounts/", "/api/v1/admin/access-control/roles/",
          "/api/v1/admin/access-control/permission-catalogue/")
CONFIG = Path(settings.BASE_DIR) / "config"


def api_routes(urlconf):
    def walk(patterns, prefix=""):
        for entry in patterns:
            if isinstance(entry, URLResolver):
                yield from walk(entry.url_patterns, prefix + str(entry.pattern))
            elif isinstance(entry, URLPattern) and (prefix + str(entry.pattern)).startswith("api/"):
                yield prefix + str(entry.pattern), entry.name
    return list(walk(get_resolver(urlconf).url_patterns))


READY = {"mt03_access_control": [], "mt04_signatures": [], "v25_clearance_delegation": []}


class LauncherRegistryTests(SimpleTestCase):
    def test_without_verified_database_prerequisites_nothing_is_set(self):
        local = registry.mode_environment("local", env={})  # R1: unverified -> fail closed
        status = {f["key"]: f["status"] for f in local["features"]}
        self.assertEqual((status["mt03.access_control_management"], status["mt04.signatures"],
                          status["mt03.custom_role_delegation"]), ("blocked", "blocked", "blocked"))
        for name in (*MARKERS, "WORKSPACE_SIGNATURES_ENABLED", "CTUG_MT03_DELEGATION_LOCAL_ACK"):
            self.assertNotIn(name, local["backend_env"], name)
        for flag in FLAGS:
            self.assertEqual(local["frontend_env"][flag], "0", flag)

    def test_local_mode_sets_exactly_the_authorized_markers_and_lan_sets_none(self):
        local = registry.mode_environment("local", env={}, database={**READY, "v25_clearance_delegation": ["x"]})
        lan = registry.mode_environment("lan", lan_ip="192.168.7.20", env={}, database=READY)
        status = {f["key"]: f["status"] for f in local["features"]}
        self.assertEqual((status["mt03.access_control_management"], status["mt04.signatures"]), ("available", "available"))
        self.assertEqual(status["mt03.custom_role_delegation"], "blocked")
        self.assertNotIn("CTUG_MT03_DELEGATION_LOCAL_ACK", local["backend_env"])
        for name, value in MARKERS.items():
            self.assertEqual(local["backend_env"].get(name), value, name)
            self.assertNotIn(name, lan["backend_env"], name)
        self.assertEqual(local["backend_env"]["WORKSPACE_SIGNATURES_ENABLED"], "1")
        self.assertNotIn("WORKSPACE_SIGNATURES_ENABLED", lan["backend_env"])
        for name in NOT_ACTIVATED:
            self.assertNotIn(name, local["backend_env"], name)
        for flag in FLAGS:
            self.assertEqual((local["frontend_env"][flag], lan["frontend_env"][flag]), ("1", "0"), flag)
        for flag in ("VITE_WORKSPACE_ORDINARY_ROLE_ASSIGNMENT_ENABLED", "VITE_WORKSPACE_APPOINTMENT_MANAGEMENT_ENABLED",
                     "VITE_WORKSPACE_WF0305_EFFECTIVE_ACCESS_INSPECT_ENABLED", "VITE_WORKSPACE_WF0306_AUDIT_HISTORY_ENABLED"):
            self.assertEqual(local["frontend_env"][flag], "0", flag)  # still separately gated
        self.assertEqual(sum(f.key == "mt03.access_control_management" for f in registry.FEATURES), 1)
        all_flags = [flag for f in registry.FEATURES for flag in f.frontend_flags]
        self.assertEqual(len(all_flags), len(set(all_flags)), "a frontend flag belongs to one feature only")


class DefaultsTests(SimpleTestCase):
    def test_switches_default_off_and_are_process_markers_only(self):
        source = (CONFIG / "review_local_settings.py").read_text(encoding="utf-8")
        for setting, marker in (("WORKSPACE_CUSTOM_ROLES_ENABLED", "CTUG_MT03_LOCAL_ACK"),
                                ("WORKSPACE_CUSTOM_ROLE_MUTATIONS_ENABLED", "CTUG_MT03_LOCAL_MUTATION_ACK"),
                                ("WORKSPACE_PERMISSION_CATALOGUE_ENABLED", "CTUG_MT03_CATALOGUE_LOCAL_ACK")):
            self.assertRegex(source, rf'{setting} = \(?\s*os\.environ\.get\("{marker}"\) == "LOCAL_MT03_[A-Z_]+"', setting)
        # v2.5 delegation (custom roles only): its own process-only marker; OFF and an empty policy by default.
        self.assertIn('os.environ.get("CTUG_MT03_DELEGATION_LOCAL_ACK") == "LOCAL_V25_CLEARANCE_CUSTOM_ROLES"', source)
        self.assertIn("ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED = _V25_CLEARANCE_DELEGATION", source)
        self.assertIn("} if _V25_CLEARANCE_DELEGATION else {}", source)
        self.assertEqual(source.count("ACCESS_CONTROL_DELEGATION_POLICY ="), 2)
        from apps.access_control.catalogue import validation_v2_5 as v25
        from apps.access_control.catalogue import validation_v2_6 as v26
        policy = re.search(r"ACCESS_CONTROL_DELEGATION_POLICY = (\{.*?\}) if _V25", source, re.DOTALL).group(1)
        self.assertEqual(ast.literal_eval(policy), v25.policy_as_settings())  # exactly the reviewed policy
        # v2.6: its own marker, honoured only together with the v2.5 marker; exactly the reviewed v2.6 policy.
        self.assertIn("_V26_ORDINARY_DELEGATION = _V25_CLEARANCE_DELEGATION and (", source)
        self.assertIn('os.environ.get("CTUG_MT03_DELEGATION_V26_LOCAL_ACK") == "LOCAL_V26_ORDINARY_DELEGATION"', source)
        policy = re.search(r"if _V26_ORDINARY_DELEGATION:\n    ACCESS_CONTROL_DELEGATION_POLICY = (\{.*?\n    \})\n",
                           source.replace("\r\n", "\n"), re.DOTALL).group(1)
        self.assertEqual(ast.literal_eval(policy), v26.policy_as_settings())
        # v2.7: its own marker, honoured only together with the v2.6 marker; exactly the reviewed v2.7 policy.
        from apps.access_control.catalogue import validation_v2_7 as v27
        self.assertIn("_V27_ORDINARY_MANAGEMENT = _V26_ORDINARY_DELEGATION and (", source)
        self.assertIn('os.environ.get("CTUG_MT03_ORDINARY_MANAGEMENT_V27_LOCAL_ACK") == "LOCAL_V27_ORDINARY_MANAGEMENT"',
                      source)
        self.assertEqual(source.count("ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY ="), 1)
        policy = re.search(r"if _V27_ORDINARY_MANAGEMENT:\n    ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY = (\{.*?\n    \})\n",
                           source.replace("\r\n", "\n"), re.DOTALL).group(1)
        self.assertEqual(ast.literal_eval(policy), v27.policy_as_settings())
        # The v2.7 appointment decisions need both the assignment route and D-111 enforcement, only under v2.7.
        v27_lines = source.replace("\r\n", "\n").split("if _V27_ORDINARY_MANAGEMENT:\n", 1)[1].split("\n")
        v27_block = "\n".join(takewhile(lambda line: not line or line.startswith(" "), v27_lines))
        self.assertIn("    WORKSPACE_ORDINARY_ROLE_ASSIGNMENT_ENABLED = True", v27_block)
        self.assertIn("    WORKSPACE_ORDINARY_APPOINTMENT_RUNTIME_ENFORCEMENT_ENABLED = True", v27_block)
        self.assertEqual(source.count("WORKSPACE_ORDINARY_APPOINTMENT_RUNTIME_ENFORCEMENT_ENABLED = True"), 1)
        import config.settings as normal_settings
        self.assertIsNone(getattr(normal_settings, "ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY", None))
        decision =(CONFIG / "review_decision_local_settings.py").read_text(encoding="utf-8")
        self.assertIn('os.environ.get("CTUG_ACCESS_CONTROL_LOCAL_ROUTES_ACK") == "LOCAL_MT03_WF0301_WF0304"', decision)
        base = (CONFIG / "settings.py").read_text(encoding="utf-8")
        self.assertIn('WORKSPACE_SIGNATURES_ENABLED = _flag("WORKSPACE_SIGNATURES_ENABLED")', base)
        profile_guards = [node for node in ast.parse(base).body if isinstance(node, ast.If)
                          and "WORKSPACE_DEPLOYMENT_PROFILE != 'local'" in ast.unparse(node.test)]
        self.assertTrue(any(
            {"WORKSPACE_SIGNATURES_ENABLED", "WORKSPACE_DEPARTMENTAL_APPOINTMENTS_ENABLED"} <= {
                child.id for child in ast.walk(guard.test) if isinstance(child, ast.Name)
            } for guard in profile_guards
        ))
        self.assertNotIn("WORKSPACE_CLEARANCE_SIGNING_ENABLED", re.sub(r"#.*", "", base))  # signing: no switch, no route
        import config.settings as normal
        self.assertIs(getattr(normal, "WORKSPACE_CUSTOM_ROLES_ENABLED", False), False)
        self.assertIs(getattr(normal, "WORKSPACE_LOCAL_ACCESS_CONTROL_ROUTES", False), False)
        self.assertIs(normal.WORKSPACE_DEPARTMENTAL_APPOINTMENTS_ENABLED, False)


class DecisionRoutesTests(SimpleTestCase):
    def reload(self):
        import config.review_decision_local_urls as module
        clear_url_caches()
        return importlib.reload(module)

    def tearDown(self):
        self.reload()  # restore the default (unmounted) route table
        clear_url_caches()

    def test_routes_are_mounted_only_with_the_marker_and_never_in_config_urls(self):
        self.reload()
        for route in ROUTES:
            with self.subTest(route=route), self.assertRaises(Resolver404):
                resolve(route, "config.review_decision_local_urls")
        with override_settings(WORKSPACE_LOCAL_ACCESS_CONTROL_ROUTES=True):
            self.reload()
            for route in ROUTES:
                with self.subTest(route=route):
                    resolve(route, "config.review_decision_local_urls")
            names = []
            for route, name in api_routes("config.review_decision_local_urls"):
                with self.subTest(route=route):
                    self.assertIn(student_gate.route_class(name), student_gate.CLASSES, f"unclassified route {route}")
                names.append(name)
            for name in ("access-control-roles", "wf0302-roles", "wf0303-grant-change", "wf0304-change",
                         "role-assignments-assign-school-admin"):
                self.assertIn(name, names)
                self.assertEqual(student_gate.route_class(name), student_gate.STAFF)
            self.assertNotIn("effective-access", " ".join(r for r, _ in api_routes("config.review_decision_local_urls")))
        for route in ROUTES:
            with self.subTest(route=route), self.assertRaises(Resolver404):
                resolve(route, "config.urls")
