"""signatures.0002 / clearance.0006 (CL-04 to CL-07) migration rehearsals on disposable MySQL.

Run: python manage.py test apps.clearance.test_phase3_migrations --settings=config.test_settings --noinput

A fresh install is exercised by every isolated run (the runner migrates the empty database to the latest state);
the first test inspects that schema and proves MySQL itself enforces the new invariants. The second populates the
database through the real services (finalized enrollment, fee obligation, cash payment), rolls both new migrations
back, migrates forward again and proves no pre-existing row changed. A rollback never discards request, decision,
automatic-signature or consent evidence: each reverse refuses BEFORE any DDL while such rows exist.
"""

import importlib
from unittest.mock import patch

from django.core.cache import cache
from django.db import DataError, IntegrityError, connections, transaction
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from apps.academic.test_academic_migration_0005 import applied, columns, rows, sql
from apps.academic.test_academic_migration_0009 import constraints
from apps.finance.test_cash_payments import TODAY_PATCHES, add_signature
from apps.finance.test_financial_operations import TODAY
from apps.signatures.models import Signature, SigningConsent
from apps.signatures.test_mt04_migrations import migrate, migrate_latest, references, tables, unique_indexes

from .models import ClearanceRequest, ClearanceRequirement, RequirementKind as K, RequirementSignoff
from .test_phase3_clearance import P3, STUDENT_PURPOSE, Phase3World
from .test_support import LEGACY_REQUIREMENT_FIELDS

CONSENTS = ("signatures", "0002_signing_consents")
REQUESTS = ("clearance", "0006_clearance_requests")
BEFORE = [("clearance", "0005_reconcile_legacy_final_requirements"), ("signatures", "0001_signatures")]
CONSENTS_MIGRATION = importlib.import_module("apps.signatures.migrations.0002_signing_consents")
REQUESTS_MIGRATION = importlib.import_module("apps.clearance.migrations.0006_clearance_requests")
NEW_TABLES = {"signature_signing_consents", "clearance_requests"}
CLEARANCE_COLUMNS = "clearance_id, participation_id, student_account_id, semester_id, status, created_at, cleared_at"
SIGNOFF_COLUMNS = ("signoff_id, requirement_id, signer_account_id, acting_role_id, decision, signature_id, "
                   "signature_sha256, signed_at, current_slot")


def snapshot():
    """Every pre-existing record, compared on the columns that existed before signatures.0002/clearance.0006."""
    existing = {table: rows(f"SELECT * FROM {table} ORDER BY 1") for table in (
        "accounts", "account_roles", "role_permissions", "academic_semester_participations", "signatures",
        "signature_audit_logs", "finance_fee_obligations", "finance_fee_payments", "clearance_departmental_appointments")}
    fields = {field.attname: field.column for field in ClearanceRequirement._meta.concrete_fields}
    projection = ", ".join(fields[name] for name in LEGACY_REQUIREMENT_FIELDS)
    existing["clearance_requirements"] = rows(f"SELECT {projection} FROM clearance_requirements ORDER BY 1")
    existing["clearance_semester_clearances"] = rows(
        f"SELECT {CLEARANCE_COLUMNS} FROM clearance_semester_clearances ORDER BY 1")
    existing["clearance_requirement_signoffs"] = rows(
        f"SELECT {SIGNOFF_COLUMNS} FROM clearance_requirement_signoffs ORDER BY 1")
    return existing


@override_settings(**P3)
class Phase3MigrationTests(TransactionTestCase):
    def setUp(self):
        cache.clear()
        for target in TODAY_PATCHES:
            today = patch(target, return_value=TODAY)
            today.start()
            self.addCleanup(today.stop)
        self.addCleanup(migrate_latest)  # always leave the disposable database at the latest state

    def tearDown(self):
        connections.close_all()

    def assert_refused(self, label, changes, error=IntegrityError):
        with self.subTest(label), self.assertRaises(error), transaction.atomic():
            changes()

    def test_fresh_install_creates_the_tables_keys_and_enforced_constraints(self):
        self.assertLessEqual({CONSENTS, REQUESTS}, applied())
        self.assertLessEqual(NEW_TABLES, tables())
        self.assertEqual(columns("signature_signing_consents"), {
            "consent_id", "account_id", "purpose", "statement_version", "statement_sha256", "granted_role_id",
            "granted_signature_id", "granted_at", "active_slot", "revoked_at", "revoked_role_id"})
        self.assertEqual(columns("clearance_requests"), {
            "request_id", "clearance_id", "requirement_id", "attempt", "origin", "status", "current_slot",
            "signatory_account_id", "submitted_by_account_id", "submitted_role_id", "submitted_at",
            "decided_by_account_id", "decided_role_id", "decided_at", "remarks",
            "invalidated_at"})  # added by INT-02 (clearance.0008)
        self.assertIn("final_signoff_id", columns("clearance_semester_clearances"))
        self.assertEqual(references("signature_signing_consents"), {
            ("account_id", "accounts", "account_id"), ("granted_role_id", "roles", "role_id"),
            ("revoked_role_id", "roles", "role_id"), ("granted_signature_id", "signatures", "signature_id")})
        self.assertEqual(references("clearance_requests"), {
            ("clearance_id", "clearance_semester_clearances", "clearance_id"),
            ("requirement_id", "clearance_requirements", "requirement_id"),
            ("signatory_account_id", "accounts", "account_id"), ("submitted_by_account_id", "accounts", "account_id"),
            ("submitted_role_id", "roles", "role_id"), ("decided_by_account_id", "accounts", "account_id"),
            ("decided_role_id", "roles", "role_id")})
        self.assertIn(("final_signoff_id", "clearance_requirement_signoffs", "signoff_id"),
                      references("clearance_semester_clearances"))
        self.assertEqual(unique_indexes("signature_signing_consents")["sig_consent_one_active"],
                         ("account_id", "purpose", "active_slot"))
        request_uniques = unique_indexes("clearance_requests")
        self.assertEqual(request_uniques["cl_request_one_current"], ("requirement_id", "current_slot"))
        self.assertEqual(request_uniques["cl_request_attempt_unique"], ("requirement_id", "attempt"))
        self.assertIn(("final_signoff_id",), unique_indexes("clearance_semester_clearances").values())
        self.assertIn(("request_id",), unique_indexes("clearance_requirement_signoffs").values())
        self.assertLessEqual({"sig_consent_purpose_valid", "sig_consent_state_valid"},
                             set(constraints("signature_signing_consents")))
        # INT-02 (clearance.0008) replaces cl_request_state_valid with cl_request_state_v2 (an invalidated approval).
        self.assertLessEqual({"cl_request_attempt_positive", "cl_request_origin_valid", "cl_request_state_v2"},
                             set(constraints("clearance_requests")))
        self.assertIn("cl_signoff_method_valid", constraints("clearance_requirement_signoffs"))

        # MySQL itself enforces the invariants, not only the services.
        p = Phase3World()
        w = p.w
        add_signature(w.student)
        signature = Signature.objects.get(account=w.student, is_active=True)
        clearance = p.enroll(w.student)
        requirement = p.requirement(clearance, K.CLASS_ADVISER)
        student_role = w.roles["Student"]
        consent = dict(account=w.student, purpose=STUDENT_PURPOSE, statement_version="cl04-v1",
                       statement_sha256="0" * 64, granted_role=student_role, granted_signature=signature)
        SigningConsent.objects.create(**consent)
        self.assert_refused("second active consent", lambda: SigningConsent.objects.create(**consent))
        self.assert_refused("released slot without revocation",
                            lambda: SigningConsent.objects.create(**dict(consent, active_slot=None)))
        # The ENUM column refuses an unknown purpose as a DataError (strict mode); every other case is a constraint.
        self.assert_refused("unknown purpose", lambda: sql(
            "INSERT INTO signature_signing_consents (account_id, purpose, statement_version, statement_sha256, "
            "granted_signature_id, active_slot, revoked_at) VALUES (%s, 'receipt', 'cl04-v1', %s, %s, NULL, NOW())",
            [w.student.pk, "0" * 64, signature.pk]), error=DataError)
        request = dict(clearance=clearance, requirement=requirement, attempt=1, origin="student",
                       submitted_by=w.student, submitted_role=student_role)
        ClearanceRequest.objects.create(**request)
        # Each refused row below is otherwise a valid rejected attempt, so it isolates the one invariant it breaks.
        rejected = dict(request, status="Rejected", current_slot=None, decided_by=w.instructor2,
                        decided_at=timezone.now(), remarks="Incomplete laboratory clearance.")
        self.assert_refused("second current request", lambda: ClearanceRequest.objects.create(**dict(request, attempt=2)))
        self.assert_refused("repeated attempt", lambda: ClearanceRequest.objects.create(**rejected))
        self.assert_refused("attempt zero", lambda: ClearanceRequest.objects.create(**dict(rejected, attempt=0)))
        self.assert_refused("student origin without submitter",
                            lambda: ClearanceRequest.objects.create(**dict(rejected, attempt=3, submitted_by=None)))
        self.assert_refused("rejection without remarks",
                            lambda: ClearanceRequest.objects.create(**dict(rejected, attempt=4, remarks="")))
        self.assert_refused("rejection keeping the slot",
                            lambda: ClearanceRequest.objects.create(**dict(rejected, attempt=4, current_slot=1)))
        self.assert_refused("pending without the slot",
                            lambda: ClearanceRequest.objects.create(**dict(request, attempt=4, current_slot=None)))
        self.assert_refused("approval without the slot", lambda: ClearanceRequest.objects.create(**dict(
            rejected, attempt=4, status="Approved", remarks=None)))
        ClearanceRequest.objects.create(**dict(rejected, attempt=5))  # the same rejected attempt, valid, is accepted
        self.assert_refused("automatic sign-off without consent", lambda: RequirementSignoff.objects.create(
            requirement=p.requirement(clearance, K.STUDENT_SIGNATURE), signer=w.student, acting_role=student_role,
            decision="Approved", signature=signature, signature_sha256=signature.sha256, method="automatic",
            purpose=STUDENT_PURPOSE))
        self.assertEqual(ClearanceRequest.objects.count(), 2)
        self.assertEqual(SigningConsent.objects.count(), 1)

    def test_populated_upgrade_preserves_records_and_rollback_never_discards_evidence(self):
        p = Phase3World()
        w = p.w
        add_signature(w.instructor)
        clearance = p.enroll(w.student)
        p.pay(w.student, "300.00", "P3-MIG-1")
        self.assertFalse(ClearanceRequest.objects.exists() or SigningConsent.objects.exists())
        before = snapshot()
        self.assertTrue(before["finance_fee_payments"] and before["clearance_requirements"])

        # Rollback rehearsal with no Phase 3 evidence: both migrations reverse cleanly, nothing else changes.
        migrate(BEFORE)
        self.assertFalse({CONSENTS, REQUESTS} & applied())
        self.assertFalse(NEW_TABLES & tables())
        self.assertNotIn("final_signoff_id", columns("clearance_semester_clearances"))
        self.assertEqual(snapshot(), before)

        # Forward on the populated database: pre-existing sign-offs read as manual, no evidence is inferred.
        migrate_latest()
        self.assertLessEqual({CONSENTS, REQUESTS}, applied())
        self.assertEqual(snapshot(), before)
        self.assertFalse(RequirementSignoff.objects.exclude(method="manual").exists())
        self.assertEqual(rows("SELECT COUNT(*) FROM clearance_semester_clearances WHERE final_signoff_id IS NOT NULL"),
                         ((0,),))

        # The new tables work with the pre-existing records: a real Student request on the migrated clearance.
        self.assertGreater(len(p.request(w.student, clearance)["submitted"]), 0)
        recorded = ClearanceRequest.objects.count()

        # A rollback refuses before any DDL while request evidence exists ...
        with self.assertRaises(REQUESTS_MIGRATION.RequestRollbackRefused):
            migrate(BEFORE)
        self.assertLessEqual({CONSENTS, REQUESTS}, applied())
        self.assertLessEqual(NEW_TABLES, tables())
        self.assertEqual(ClearanceRequest.objects.count(), recorded)

        # ... and, with the requests removed (disposable database only), while consent history exists.
        sql("DELETE FROM clearance_requests")
        add_signature(w.student)
        SigningConsent.objects.create(account=w.student, purpose=STUDENT_PURPOSE, statement_version="cl04-v1",
                                      statement_sha256="0" * 64, granted_role=w.roles["Student"],
                                      granted_signature=Signature.objects.get(account=w.student, is_active=True))
        with self.assertRaises(CONSENTS_MIGRATION.ConsentRollbackRefused):
            migrate(BEFORE)
        self.assertIn(CONSENTS, applied())
        self.assertNotIn(REQUESTS, applied())  # the empty request schema was reversed; the consent was kept
        self.assertEqual(SigningConsent.objects.filter(account=w.student).count(), 1)
