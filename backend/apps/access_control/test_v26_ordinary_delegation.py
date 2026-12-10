"""Catalogue v2.6 per-code delegation of ordinary self-service codes (MT-03 final functional completion).

Run: python manage.py test apps.access_control.test_v26_ordinary_delegation --settings=config.test_settings --noinput

Disposable MySQL only. Covers:
- the pinned v2.6 catalogue (exactly one Technical Super Admin academic delegation binding; the owner's
  local-development authorization is recorded for exactly these pins; without it provisioning and the launcher
  feature refuse; independent approval OPEN);
- per-code narrowing in delegation.approved_scope (only narrows; malformed, broader or reserved entries fail closed);
- the reviewed v2.6 policy through the real HTTP routes: predefined Student/Instructor bindings per code, custom roles,
  role-scoped Allow and Deny overrides, Explicit Deny wins, removal restores access, and the server-computed
  restriction reasons the UI shows (reserved role, own role, governance, not delegated, role or account not eligible);
- reserved, appointment and School Admin-structural boundaries; Technical Super Admin protection;
- the v2.6 readiness check, the MT-04 tolerance of audited delegated changes, and the local-only provisioning command.
"""

import json
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.core.management import CommandError
from django.db import transaction
from django.test import Client, SimpleTestCase, TestCase, override_settings

from apps.accounts.active_role_context import SESSION_ROLE_KEY, bind_role_scope

from . import activation_readiness as readiness
from . import framework_roles
from .audit import record_access_audit_receipt
from .catalogue import validation_v2_5 as v25
from .catalogue import validation_v2_6 as v26
from .delegation import DelegationPolicyUnavailable, PermissionManagementDenied, approved_scope
from .management.commands import provision_access_control_v2_5_delegation_local_dev as provision_v25
from .management.commands import provision_access_control_v2_6_delegation_local_dev as provision
from .models import AccessAuditLog, AccountPermission, AccountRole, Permission, Role, RolePermission, Service
from .services import has_permission
from .test_mt03_access_control_management import ISOLATED, ROOT, TOKEN, World
from .test_mt03_activation_readiness import build_world, run_command

if (not getattr(settings, "REGISTRATION_TEST_DATABASE", "").startswith("test_ctug_registration_")
        or settings.TEST_RUNNER != "config.test_runner.IsolatedMySQLRunner"):
    raise ImproperlyConfigured("v2.6 tests require isolated config.test_settings.")

TECHNICAL = "Technical Super Admin"
SIGNATURE = v26.SIGNATURE_CODE
CATALOGUE = "academic.catalogue.read"
PROFILE = "academic.profile.self.read"
ONBOARDING = "academic.semester_onboarding.self.submit"
ASSIGNMENTS = "clearance.assignments.self.read"
STUDENTS = "clearance.requests.assigned.read"
COURSES = "academic.courses.manage"  # School Admin-structural: never delegable
DELEGATE_ACADEMIC = v26.DELEGATE_ACADEMIC_CODE
V26 = dict(ISOLATED, ACCESS_CONTROL_DELEGATION_POLICY=v26.policy_as_settings(),
           ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED=True)
AUTHORIZED = {"delta_sha256": v26.DELTA_SHA256, "addendum_sha256": v26.ADDENDUM_SHA256, "record": "docs/security/x.md"}


def owner_approved():
    """Test stand-in for the owner's v2.6 local-development authorization (independent of the recorded file)."""
    return patch.object(v26, "require_local_development_authorization", return_value=AUTHORIZED)


class CatalogueV26Tests(SimpleTestCase):
    def test_v26_adds_exactly_the_technical_super_admin_academic_delegation_binding(self):
        result = v26.validate_catalogue()
        data = result.data
        self.assertEqual(result.base_digest, v25.validate_catalogue().digest)
        self.assertEqual(result.digest, "49f167b79518d32d644670309517df6551f6f7df47b4d8eb3f2ae120b159a91c")
        self.assertEqual((len(data["permissions"]), len(data["default_bindings"])), (99, 112))
        self.assertEqual(dict(result.counts)[TECHNICAL], 16)
        bound = {b["permission_code"] for b in data["default_bindings"]
                 if b["permission_code"].startswith("access_control.delegate.")}
        self.assertEqual(bound, {v25.DELEGATE_CLEARANCE_CODE, DELEGATE_ACADEMIC})  # finance and others stay unbound
        self.assertEqual((data["delegation"]["status"], data["delegation"]["wildcards_allowed"]), ("OFF", False))
        self.assertFalse(any(b["role_name"] == "Admin" and b["permission_code"].startswith("access_control.")
                             for b in data["default_bindings"]))

    def test_owner_local_authorization_is_recorded_and_independent_approval_stays_open(self):
        self.assertEqual(v26.require_local_development_authorization()["record"],
                         v26.OWNER_LOCAL_AUTHORIZATION["record"])
        with self.assertRaises(v26.CatalogueV26ValidationError):
            v26.require_independent_approval()
        with patch.object(v26, "OWNER_LOCAL_AUTHORIZATION", None), \
                self.assertRaises(v26.CatalogueV26ValidationError):
            v26.require_local_development_authorization()
        # A record must cover exactly these pins.
        with self.assertRaises(v26.CatalogueV26ValidationError):
            v26.require_local_development_authorization({**AUTHORIZED, "delta_sha256": "0" * 64})

    def test_tampered_or_broader_candidates_are_refused(self):
        raw = (v26.ROOT / v26.DELTA).read_bytes()
        for delta, addendum in ((raw.replace(b"Technical Super Admin", b"Admin"), None), (None, b"tampered"),
                                (raw.replace(b"delegate.academic", b"delegate.finance"), None)):
            with self.subTest(delta=bool(delta)), self.assertRaises(v26.CatalogueV26ValidationError):
                v26.validate_catalogue(delta_bytes=delta, addendum_bytes=addendum)

    def test_policy_lists_explicit_ordinary_codes_and_roles_only(self):
        policy = v26.policy_as_settings()
        self.assertEqual(set(policy), {"clearance", "academic"})  # no finance, no governance service
        codes = {c for entry in policy.values() for c in entry["permission_codes"]}
        self.assertEqual(codes, {SIGNATURE, ASSIGNMENTS, STUDENTS, CATALOGUE, PROFILE, ONBOARDING})
        self.assertFalse(codes & v26.ADMIN_STRUCTURAL_EXCLUSIONS)
        names = {n for entry in policy.values() for n in entry["role_names"]}
        self.assertEqual(names, {"Student", "Instructor"})
        self.assertNotIn("*", json.dumps(policy))
        for broader in ({**v26.CODE_ROLES, "academic": {**v26.CODE_ROLES["academic"], COURSES: ("Student",)}},
                        {**v26.CODE_ROLES, "clearance": {**v26.CODE_ROLES["clearance"], SIGNATURE: ("Treasurer",)}},
                        {**v26.CODE_ROLES, "academic": {**v26.CODE_ROLES["academic"], "academic.advisees.read": ("Admin",)}}):
            with self.subTest(policy=broader), patch.object(v26, "CODE_ROLES", broader):
                with self.assertRaises(v26.CatalogueV26ValidationError):
                    v26.validate_catalogue()

    def test_approved_scope_narrows_per_code_and_fails_closed(self):
        with override_settings(ACCESS_CONTROL_DELEGATION_POLICY=v26.policy_as_settings()):
            self.assertEqual(approved_scope("academic").role_names, frozenset({"Student", "Instructor"}))
            self.assertEqual(approved_scope("academic", PROFILE).role_names, frozenset({"Student"}))
            self.assertEqual(approved_scope("academic", CATALOGUE).role_names, frozenset({"Student", "Instructor"}))
            self.assertEqual(approved_scope("clearance", SIGNATURE).role_names, frozenset({"Student", "Instructor"}))
            self.assertEqual(approved_scope("clearance", ASSIGNMENTS).role_names, frozenset({"Instructor"}))
            with self.assertRaises(PermissionManagementDenied):
                approved_scope("academic", COURSES)
            with self.assertRaises(DelegationPolicyUnavailable):
                approved_scope("finance", "finance.fee_schedule.manage")
        academic = v26.policy_as_settings()["academic"]
        for bad in ({**academic, "code_role_names": {COURSES: ["Student"]}},       # key not a listed code
                    {**academic, "code_role_names": {PROFILE: ["Treasurer"]}},     # broader than role_names
                    {**academic, "code_role_names": {PROFILE: ["Admin"]}},         # reserved
                    {**academic, "code_role_names": {}},                           # empty mapping
                    {**academic, "code_role_names": [PROFILE]},                    # wrong type
                    {**academic, "role_names": ["Technical Super Admin"]},
                    {**academic, "extra": True}):
            with self.subTest(entry=bad), override_settings(ACCESS_CONTROL_DELEGATION_POLICY={"academic": bad}):
                with self.assertRaises(DelegationPolicyUnavailable):
                    approved_scope("academic", PROFILE)

    def test_framework_allowlist_names_the_v26_authority_with_its_own_revision(self):
        self.assertEqual(framework_roles.AUTHORIZED_EXTRA_BINDINGS[DELEGATE_ACADEMIC], "catalogue-v2.6")
        self.assertNotIn("access_control.delegate.finance", framework_roles.AUTHORIZED_EXTRA_BINDINGS)
        with patch.object(v26, "OWNER_LOCAL_AUTHORIZATION", None):  # without the owner's record: refused
            self.assertNotIn(DELEGATE_ACADEMIC, framework_roles._authorized_extra_definitions(frozenset()))
        self.assertIn(DELEGATE_ACADEMIC, framework_roles._authorized_extra_definitions(frozenset()))  # recorded


class V26World(World):
    """The MT-03 world plus the academic service, the six delegable codes and their catalogue default bindings."""

    def __init__(self):
        super().__init__()
        self.academic = Service.objects.create(service_code="academic", service_name="Academic")
        technical = self.roles[TECHNICAL]
        self.perms[DELEGATE_ACADEMIC] = Permission.objects.create(
            service=self.access, permission_code=DELEGATE_ACADEMIC, permission_name=DELEGATE_ACADEMIC,
            module_name="access_control", action_name="manage")
        RolePermission.objects.create(role=technical, permission=self.perms[DELEGATE_ACADEMIC])
        for code, service in ((CATALOGUE, self.academic), (PROFILE, self.academic), (ONBOARDING, self.academic),
                              (COURSES, self.academic), (ASSIGNMENTS, self.clearance), (STUDENTS, self.clearance)):
            self.perms[code] = Permission.objects.create(service=service, permission_code=code, permission_name=code,
                                                         module_name=service.service_code, action_name="act")
        for role, codes in (("Student", (CATALOGUE, PROFILE, ONBOARDING)),
                            ("Instructor", (CATALOGUE, SIGNATURE, ASSIGNMENTS, STUDENTS)),
                            ("Admin", (CATALOGUE, COURSES, SIGNATURE)), ("Treasurer", (CATALOGUE, SIGNATURE))):
            for code in codes:
                RolePermission.objects.create(role=self.roles[role], permission=self.perms[code])
        # A composite Technical Super Admin WITHOUT the Instructor role, so Instructor bindings are not its own.
        self.technical_only = self.account("V26-TSA", "Admin", TECHNICAL)
        self.second_student = self.account("V26-STU2", "Student", name=("Ada", "Student"))
        self.treasurer = self.account("V26-TREAS", "Student", "Treasurer", name=("Tia", "Treasurer"))


@override_settings(**V26)
class OrdinaryDelegationV26Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = V26World()

    def setUp(self):
        cache.clear()
        self.client = self.signed_in(self.w.technical, TECHNICAL)

    def signed_in(self, account, role_name):
        client = Client(enforce_csrf_checks=True)
        client.force_login(account)
        session = client.session
        session[SESSION_ROLE_KEY] = self.w.roles[role_name].pk
        session.save()
        client.cookies[settings.CSRF_COOKIE_NAME] = TOKEN
        return client

    def post(self, path, body, client=None):
        return (client or self.client).post(ROOT + path, data=json.dumps(body), content_type="application/json",
                                            HTTP_X_CSRFTOKEN=TOKEN)

    def role_change(self, role, code, action="grant", expected=False, reason="permission_change", client=None):
        return self.post(f"role-permissions/roles/{role.pk}/permissions/{self.w.perms[code].pk}/{action}/",
                         {"expected_active": expected, "reason": reason}, client)

    def listing(self, role, client=None):
        reply = (client or self.client).get(ROOT + f"role-permissions/roles/{role.pk}/permissions/")
        self.assertEqual(reply.status_code, 200, reply.content)
        return {p["permission_code"]: p for p in reply.json()["permissions"]}

    def deny(self, account, code, action="deny", expected=None, scope=None, reason="policy_enforcement"):
        return self.post(f"account-restrictions/accounts/{account.pk}/overrides/{self.w.perms[code].pk}/",
                         {"action": action, "expected_effect": expected, "expected_scope_role_id": scope,
                          "reason": reason})

    def allow(self, account, code, role, reason="permission_change"):
        return self.post(f"account-grants/accounts/{account.pk}/grants/{self.w.perms[code].pk}/",
                         {"role_id": role.pk, "expected_active": False, "reason": reason})

    def has(self, account, role_name, code):
        with bind_role_scope(account.pk, self.w.roles[role_name].pk):
            return has_permission(account, code)

    def test_role_permission_listing_explains_every_unavailable_action(self):
        student = self.listing(self.w.roles["Student"])
        self.assertEqual((student[PROFILE]["change_allowed"], student[PROFILE]["restriction"]), (True, None))
        self.assertEqual((student[CATALOGUE]["change_allowed"], student[CATALOGUE]["restriction"]), (True, None))
        self.assertEqual(student[SIGNATURE]["restriction"], None)                     # Student and Instructor
        self.assertEqual(student[ASSIGNMENTS]["restriction"], "role_not_eligible")
        self.assertEqual(student[COURSES]["restriction"], "not_delegated")            # School Admin-structural
        self.assertEqual(student["finance.payments.record"]["restriction"], "not_delegated")  # no v2.6 finance scope
        self.assertEqual(student["access_control.catalogue.read"]["restriction"], "governance")
        self.assertEqual(self.listing(self.w.roles["Admin"])[CATALOGUE]["restriction"], "reserved_role")
        self.assertEqual(self.listing(self.w.roles[TECHNICAL])[CATALOGUE]["restriction"], "reserved_role")
        self.assertEqual(self.listing(self.w.roles["Treasurer"])[CATALOGUE]["restriction"], "role_not_eligible")  # D-100
        self.assertEqual(self.listing(self.w.roles["Instructor"])[SIGNATURE]["restriction"], "own_role")
        Role.objects.filter(pk=self.w.roles["Student"].pk).update(is_active=False)
        self.assertEqual(self.listing(self.w.roles["Student"])[PROFILE]["restriction"], "inactive_role")
        Role.objects.filter(pk=self.w.roles["Student"].pk).update(is_active=True)
        with override_settings(WORKSPACE_WF0302_ROLE_PERMISSION_MUTATIONS_ENABLED=False):
            self.assertEqual(self.listing(self.w.roles["Student"])[PROFILE]["restriction"], "mutations_off")

    def test_permission_catalogue_shows_the_running_delegation_restriction(self):
        reply = self.client.get(ROOT + "access-control/permission-catalogue/")
        self.assertEqual(reply.status_code, 200, reply.content)
        rows = {p["permission_code"]: p["delegation"] for p in reply.json()["results"]}
        self.assertEqual(rows[PROFILE], {"delegable": True, "roles": ["Student"], "custom_roles": True, "reason": None,
                                         "model": "per_service"})
        self.assertEqual(rows[SIGNATURE], {"delegable": True, "roles": ["Instructor", "Student"], "custom_roles": True,
                                           "reason": None, "model": "per_service"})
        self.assertEqual(rows[ASSIGNMENTS]["roles"], ["Instructor"])
        self.assertEqual(rows[COURSES]["reason"], "not_delegated")
        self.assertEqual(rows["finance.payments.record"]["reason"], "not_delegated")
        self.assertEqual(rows[DELEGATE_ACADEMIC]["reason"], "governance")
        with override_settings(ACCESS_CONTROL_DELEGATION_POLICY=v25.policy_as_settings()):
            rows = {p["permission_code"]: p["delegation"]
                    for p in self.client.get(ROOT + "access-control/permission-catalogue/").json()["results"]}
        self.assertEqual(rows[SIGNATURE], {"delegable": True, "roles": [], "custom_roles": True, "reason": None,
                                           "model": "per_service"})
        self.assertEqual(rows[PROFILE]["reason"], "not_delegated")  # v2.5: clearance signature only

    def test_predefined_role_bindings_change_per_code_with_fixed_reasons(self):
        student, before = self.w.roles["Student"], AccessAuditLog.objects.count()
        self.assertTrue(self.has(self.w.student, "Student", ONBOARDING))
        self.assertEqual(self.role_change(student, ONBOARDING, "revoke", True, "access_review").status_code, 200)
        self.assertFalse(self.has(self.w.student, "Student", ONBOARDING))             # capability gone
        self.assertEqual(self.role_change(student, ONBOARDING, "grant", False, "correction").status_code, 200)
        self.assertTrue(self.has(self.w.student, "Student", ONBOARDING))              # restored
        audit = list(AccessAuditLog.objects.filter(pk__gt=0).order_by("-pk")[:2].values_list("action", "reason", "role_id"))
        self.assertEqual(audit, [("role_permission.grant", "correction", student.pk),
                                 ("role_permission.revoke", "access_review", student.pk)])
        self.assertEqual(AccessAuditLog.objects.count(), before + 2)
        self.assertEqual(self.role_change(student, ONBOARDING, "revoke", True, "free text").status_code, 400)
        # Outside the per-code roles, the reviewed scope or the delegable services.
        for role, code, action, expected in (("Student", ASSIGNMENTS, "grant", False), ("Instructor", PROFILE, "grant", False),
                                             ("Student", COURSES, "grant", False), ("Admin", CATALOGUE, "revoke", True),
                                             ("Treasurer", CATALOGUE, "revoke", True), (TECHNICAL, CATALOGUE, "grant", False),
                                             ("SSG Advisor", CATALOGUE, "grant", False),
                                             ("Student", "access_control.catalogue.read", "grant", False),
                                             ("Instructor", SIGNATURE, "revoke", True)):  # the actor's own role
            with self.subTest(role=role, code=code):
                self.assertEqual(self.role_change(self.w.roles[role], code, action, expected).status_code, 403)

    def test_instructor_bindings_change_only_for_a_technical_super_admin_who_is_not_an_instructor(self):
        other = self.signed_in(self.w.technical_only, TECHNICAL)
        instructor = self.w.roles["Instructor"]
        self.assertIsNone(self.listing(instructor, other)[SIGNATURE]["restriction"])
        self.assertEqual(self.role_change(instructor, SIGNATURE, "revoke", True, client=other).status_code, 200)
        self.assertFalse(self.has(self.w.instructor, "Instructor", SIGNATURE))
        self.assertEqual(self.role_change(instructor, SIGNATURE, "grant", False, client=other).status_code, 200)
        self.assertTrue(self.has(self.w.instructor, "Instructor", SIGNATURE))

    def test_custom_roles_receive_listed_codes_and_reach_their_holders(self):
        reply = self.post("access-control/roles/", {"role_name": "Class Desk", "description": "Class list desk",
                                                    "reason": "permission_change"})
        self.assertEqual(reply.status_code, 201, reply.content)
        desk = Role.objects.get(pk=reply.json()["role_id"])
        for code in (SIGNATURE, CATALOGUE):
            self.assertEqual(self.role_change(desk, code).status_code, 200, code)
        self.assertEqual(self.role_change(desk, COURSES).status_code, 403)
        self.assertEqual(self.role_change(desk, "finance.payments.record").status_code, 403)
        self.assertEqual(self.post(f"access-control/custom-role-assignments/{self.w.second_student.pk}/{desk.pk}/assign/",
                                   {"expected_present": False, "reason": "assignment_change"}).status_code, 200)
        self.assertTrue(self.has(self.w.second_student, "Student", CATALOGUE))
        with bind_role_scope(self.w.second_student.pk, desk.pk):
            self.assertTrue(has_permission(self.w.second_student, SIGNATURE))         # MT-04 My signature
        self.assertFalse(self.has(self.w.second_student, "Student", SIGNATURE))       # never as a Student

    def test_deny_override_wins_and_its_removal_restores_access(self):
        self.assertTrue(self.has(self.w.student, "Student", CATALOGUE))
        reply = self.deny(self.w.student, CATALOGUE)
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertFalse(self.has(self.w.student, "Student", CATALOGUE))              # Explicit Deny wins
        self.assertTrue(self.has(self.w.second_student, "Student", CATALOGUE))        # nobody else affected
        detail = self.client.get(ROOT + f"account-restrictions/accounts/{self.w.student.pk}/overrides/").json()
        row = next(p for p in detail["permissions"] if p["permission_code"] == CATALOGUE)
        self.assertEqual((row["effect"], row["can_remove_deny"], row["restriction"]), ("Deny", True, None))
        self.assertEqual(self.deny(self.w.student, CATALOGUE, "remove_deny", "Deny", reason="correction").status_code, 200)
        self.assertTrue(self.has(self.w.student, "Student", CATALOGUE))               # restored
        self.assertEqual(AccessAuditLog.objects.latest("pk").reason, "correction")

    def test_role_scoped_allow_after_a_role_revoke_and_deny_still_wins(self):
        student = self.w.roles["Student"]
        self.assertEqual(self.role_change(student, PROFILE, "revoke", True).status_code, 200)
        self.assertFalse(self.has(self.w.student, "Student", PROFILE))
        detail = self.client.get(ROOT + f"account-grants/accounts/{self.w.student.pk}/grants/").json()
        row = next(p for p in detail["permissions"] if p["permission_code"] == PROFILE)
        self.assertEqual((row["grant_role_ids"], row["restriction"]), ([student.pk], None))
        self.assertEqual(self.allow(self.w.student, PROFILE, student).status_code, 200)
        self.assertTrue(self.has(self.w.student, "Student", PROFILE))                 # this account only
        self.assertFalse(self.has(self.w.second_student, "Student", PROFILE))
        self.assertEqual(self.deny(self.w.student, PROFILE, expected="Grant", scope=student.pk).status_code, 200)
        self.assertFalse(self.has(self.w.student, "Student", PROFILE))                # Deny replaces and wins
        self.assertEqual(AccountPermission.objects.filter(account=self.w.student, is_active=True).count(), 1)

    def test_override_targets_respect_eligibility_reserved_and_appointment_roles(self):
        def restriction(account, code, kind="restrictions"):
            path = f"account-{kind}/accounts/{account.pk}/{'overrides' if kind == 'restrictions' else 'grants'}/"
            reply = self.client.get(ROOT + path)
            if reply.status_code != 200:
                return reply.status_code
            return next(p for p in reply.json()["permissions"] if p["permission_code"] == code)["restriction"]

        self.assertEqual(restriction(self.w.instructor, PROFILE), "account_not_eligible")   # Student-only code
        self.assertIsNone(restriction(self.w.instructor, SIGNATURE))
        self.assertEqual(restriction(self.w.school_admin, CATALOGUE), "account_not_eligible")  # holds Admin
        self.assertEqual(restriction(self.w.technical_only, CATALOGUE), "account_not_eligible")
        self.assertEqual(restriction(self.w.treasurer, CATALOGUE), "account_not_eligible")    # D-100 role
        self.assertEqual(restriction(self.w.student, COURSES), "not_delegated")
        self.assertEqual(restriction(self.w.student, "access_control.catalogue.read"), "governance")
        self.assertEqual(restriction(self.w.technical, CATALOGUE), 404)                      # never self
        self.assertEqual(restriction(self.w.instructor, PROFILE, "grants"), "account_not_eligible")
        for account, code in ((self.w.school_admin, CATALOGUE), (self.w.treasurer, CATALOGUE),
                              (self.w.instructor, PROFILE), (self.w.student, COURSES)):
            with self.subTest(account=account.school_id, code=code):
                self.assertEqual(self.deny(account, code).status_code, 403)
        self.assertEqual(self.allow(self.w.treasurer, CATALOGUE, self.w.roles["Treasurer"]).status_code, 403)
        self.assertFalse(AccountPermission.objects.exists())

    def test_technical_super_admin_and_composite_profile_protections_hold(self):
        # TSA authority is never assignable here: system names are refused as custom roles and cannot be assigned.
        reply = self.post("access-control/roles/", {"role_name": "technical super-admin", "description": "x" * 5,
                                                    "reason": "permission_change"})
        self.assertIn(reply.status_code, (400, 409))
        assign = self.post(f"access-control/custom-role-assignments/{self.w.student.pk}/{self.w.roles[TECHNICAL].pk}/assign/",
                           {"expected_present": False, "reason": "assignment_change"})
        self.assertIn(assign.status_code, (403, 409))
        self.assertFalse(AccountRole.objects.filter(account=self.w.student, role__role_name=TECHNICAL).exists())
        # The composite profile and active role context are still required for every delegated change.
        as_instructor = self.signed_in(self.w.technical, "Instructor")
        self.assertEqual(self.role_change(self.w.roles["Student"], PROFILE, "revoke", True, client=as_instructor).status_code, 403)
        RolePermission.objects.filter(permission=self.w.perms[DELEGATE_ACADEMIC]).update(is_active=False)
        self.assertEqual(self.role_change(self.w.roles["Student"], PROFILE, "revoke", True).status_code, 403)
        self.assertEqual(self.listing(self.w.roles["Student"])[PROFILE]["restriction"], "not_delegated")


class ReadinessAndProvisioningV26Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = build_world()  # real Technical Super Admin, phase one and MT-03/MT-04 provisioning
        data = v26.validate_catalogue().data
        for code in [c for codes in v26.CODE_ROLES.values() for c in codes]:
            if Permission.objects.filter(permission_code=code).exists():
                continue
            definition = next(p for p in data["permissions"] if p["permission_code"] == code)
            service, _ = Service.objects.get_or_create(service_code=definition["service_code"],
                                                       defaults={"service_name": definition["service_code"].title()})
            Permission.objects.create(service=service, permission_code=code, permission_name=definition["permission_name"],
                                      module_name=definition["module_name"], action_name=definition["action_name"],
                                      description=definition["description"])

    def provision(self, actor=None, confirm=None):
        return run_command("provision_access_control_v2_6_delegation_local_dev", actor or self.w.actor, confirm)

    def test_provisioning_refuses_until_the_owner_approves_and_v25_is_verified(self):
        with patch.object(v26, "OWNER_LOCAL_AUTHORIZATION", None), \
                self.assertRaisesMessage(CommandError, "not recorded"):
            self.provision(confirm=provision.TEST_CONFIRM)
        with owner_approved():
            with self.assertRaisesMessage(CommandError, "v2.5 must be provisioned and verified first"):
                self.provision(confirm=provision.TEST_CONFIRM)
        self.assertFalse(Permission.objects.filter(permission_code=DELEGATE_ACADEMIC).exists())

    def test_exact_definition_binding_receipts_idempotency_and_refusals(self):
        self.assertEqual(run_command("provision_access_control_v2_5_delegation_local_dev", self.w.actor,
                                     provision_v25.TEST_CONFIRM), "ACTIVATED")
        with owner_approved():
            with self.assertRaisesMessage(CommandError, "exact local confirmation"):
                self.provision(confirm="wrong")
            with self.assertRaisesMessage(CommandError, "no self-expansion"):
                self.provision(actor=self.w.technical_holder, confirm=provision.TEST_CONFIRM)
            with patch.object(settings, "ACCESS_CONTROL_DELEGATION_POLICY", v26.policy_as_settings(), create=True):
                with self.assertRaisesMessage(CommandError, "must be off while provisioning"):
                    self.provision(confirm=provision.TEST_CONFIRM)
            rows = (Permission.objects.count(), RolePermission.objects.count(), AccessAuditLog.objects.count())
            self.assertEqual(self.provision(), "NOT_STARTED")
            self.assertEqual(self.provision(confirm=provision.TEST_CONFIRM), "ACTIVATED")
            self.assertEqual(self.provision(), "VERIFIED")
            self.assertEqual(self.provision(confirm=provision.TEST_CONFIRM), "ALREADY_COMPLETE")
            self.assertEqual((Permission.objects.count(), RolePermission.objects.count(), AccessAuditLog.objects.count()),
                             (rows[0] + 1, rows[1] + 1, rows[2] + 2))
            permission = Permission.objects.get(permission_code=DELEGATE_ACADEMIC)
            self.assertEqual(list(RolePermission.objects.filter(permission=permission)
                                  .values_list("role__role_name", flat=True)), [TECHNICAL])
            self.assertFalse(Permission.objects.filter(permission_code="access_control.delegate.finance").exists())
            foreign = RolePermission.objects.create(role=Role.objects.get(role_name="Admin"), permission=permission)
            with self.assertRaisesMessage(CommandError, "incomplete, foreign or unattributed"):
                self.provision()
            foreign.delete()

            # Readiness: the v2.6 check passes only with exactly the reviewed policy; v2.5 accepts the v2.6 superset.
            self.assertTrue(readiness.check("v26_ordinary_delegation"))
            with override_settings(ACCESS_CONTROL_DELEGATION_POLICY=v26.policy_as_settings(),
                                   ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED=True):
                self.assertEqual(readiness.check("v26_ordinary_delegation"), [])
                self.assertEqual(readiness.check("v25_clearance_delegation"), [])
            broader = v26.policy_as_settings()
            broader["academic"]["code_role_names"] = {"academic.profile.self.read": ["Student", "Instructor"]}
            with override_settings(ACCESS_CONTROL_DELEGATION_POLICY=broader,
                                   ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED=True):
                self.assertIn("the configured delegation policy is not exactly the reviewed v2.6 policy",
                              readiness.check("v26_ordinary_delegation"))
        with patch.object(v26, "OWNER_LOCAL_AUTHORIZATION", None), \
                override_settings(ACCESS_CONTROL_DELEGATION_POLICY=v26.policy_as_settings(),
                                  ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED=True):
            self.assertIn("catalogue v2.6 or the owner's local-development authorization does not validate",
                          readiness.check("v26_ordinary_delegation"))  # without the owner's record: off

    def test_mt04_tolerates_only_audited_delegated_instructor_changes(self):
        binding = RolePermission.objects.get(permission__permission_code=SIGNATURE, role__role_name="Instructor")
        binding.is_active = False
        binding.save(update_fields=["is_active"])
        self.assertEqual(readiness.check("mt04_signatures"), [f"{SIGNATURE} is not actively bound to Instructor"])
        with transaction.atomic():
            record_access_audit_receipt(actor=self.w.technical_holder, action="role_permission.revoke",
                                        permission=binding.permission, role=binding.role,
                                        old_value={"is_active": True}, new_value={"is_active": False},
                                        reason="access_review")
        self.assertEqual(readiness.check("mt04_signatures"), [])
        student = Role.objects.get(role_name="Student")
        # The Student binding is the owner-approved canonical default (canonical_default_bindings.json, 10 Dec
        # 2026): accepted without an audited change, and an audited grant of it changes nothing.
        RolePermission.objects.create(role=student, permission=binding.permission)
        self.assertEqual(readiness.check("mt04_signatures"), [])
        with transaction.atomic():
            record_access_audit_receipt(actor=self.w.technical_holder, action="role_permission.grant",
                                        permission=binding.permission, role=student,
                                        old_value=None, new_value={"is_active": True}, reason="permission_change")
        self.assertEqual(readiness.check("mt04_signatures"), [])
        RolePermission.objects.create(role=Role.objects.get_or_create(role_name="SSG Advisor")[0],
                                      permission=binding.permission)  # never delegable: always refused
        self.assertEqual(readiness.check("mt04_signatures"),
                         [f"{SIGNATURE} is bound to a role outside the catalogue defaults (SSG Advisor)"])
