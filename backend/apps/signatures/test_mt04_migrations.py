"""signatures.0001 / clearance.0002 (MT-04) migration tests on disposable MySQL (fresh, populated, rollback guard).

Run: python manage.py test apps.signatures.test_mt04_migrations --settings=config.test_settings --noinput

A fresh install is exercised by every isolated run (the runner migrates the empty database to the latest state);
the first test inspects that schema. The second populates the database through the real services (an Enrollment
Verification finalization creates clearance requirements and a fee obligation), rolls both new migrations back,
migrates forward again and proves that no pre-existing row changed. A rollback never discards signature history
or recorded approvals: each reverse refuses BEFORE any DDL while such rows exist.
"""

import importlib

from django.db import DataError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, override_settings

from apps.academic.test_academic_migration_0005 import applied, columns, rows, sql
from apps.academic.test_academic_migration_0009 import constraints
from apps.academic.test_student_onboarding import ONBOARD, finalize, open_semester, record_counts, regular_steps
from apps.clearance.models import ClearanceRequirement, RequirementKind, RequirementSignoff
from apps.clearance.test_support import LEGACY_REQUIREMENT_FIELDS, use_legacy_requirements

from . import services, signing
from .models import Signature
from .test_mt04_signatures import SIGN, SignatureWorld, data_url, make_png

SIGNATURES = ("signatures", "0001_signatures")
SIGNOFFS = ("clearance", "0002_requirement_signoffs")
SIGNATURES_MIGRATION = importlib.import_module("apps.signatures.migrations.0001_signatures")
SIGNOFFS_MIGRATION = importlib.import_module("apps.clearance.migrations.0002_requirement_signoffs")
NEW_TABLES = {"signatures", "signature_audit_logs", "clearance_requirement_signoffs"}
# Columns and keys the CL-04/CL-07 migration (clearance.0006) later adds to the MT-04 sign-off table.
PHASE3_SIGNOFF_COLUMNS = {"method", "purpose", "consent_id", "request_id", "appointment_id", "signer_name",
                          "triggered_by_account_id", "evidence"}
PHASE3_SIGNOFF_REFERENCES = {
    ("consent_id", "signature_signing_consents", "consent_id"), ("request_id", "clearance_requests", "request_id"),
    ("appointment_id", "clearance_departmental_appointments", "appointment_id"),
    ("triggered_by_account_id", "accounts", "account_id")}
# The columns of a semester clearance that existed before MT-04 (clearance.0006 adds final_signoff_id).
CLEARANCE_COLUMNS = "clearance_id, participation_id, student_account_id, semester_id, status, created_at, cleared_at"
SETTINGS = dict(ONBOARD, **SIGN, WORKSPACE_CLEARANCE_SIGNING_ENABLED=True)


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(targets)


def migrate_latest():
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())


def tables():
    return {row[0] for row in rows("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()")}


def references(table):
    return set(rows("SELECT COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME FROM "
                    "information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s "
                    "AND REFERENCED_TABLE_NAME IS NOT NULL", [table]))


def unique_indexes(table):
    found = {}
    for name, column in rows("SELECT INDEX_NAME, COLUMN_NAME FROM information_schema.STATISTICS WHERE "
                             "TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND NON_UNIQUE = 0 "
                             "ORDER BY INDEX_NAME, SEQ_IN_INDEX", [table]):
        found.setdefault(name, []).append(column)
    return {name: tuple(cols) for name, cols in found.items()}


def snapshot():
    """Compare every column supported before MT-04."""
    existing = {table: rows(f"SELECT * FROM {table} ORDER BY 1") for table in (
        "accounts", "roles", "account_roles", "permissions", "role_permissions", "account_permissions",
        "academic_semester_participations", "finance_fee_obligations")}
    existing["clearance_semester_clearances"] = rows(
        f"SELECT {CLEARANCE_COLUMNS} FROM clearance_semester_clearances ORDER BY 1")
    fields = {field.attname: field.column for field in ClearanceRequirement._meta.concrete_fields}
    projection = ", ".join(fields[name] for name in LEGACY_REQUIREMENT_FIELDS)
    existing["clearance_requirements"] = rows(f"SELECT {projection} FROM clearance_requirements ORDER BY 1")
    return existing


@override_settings(**SETTINGS)
class SignatureMigrationTests(TransactionTestCase):
    def setUp(self):
        self.addCleanup(migrate_latest)  # always leave the disposable database at the latest state

    def test_fresh_install_creates_the_tables_keys_and_enforced_constraints(self):
        self.assertLessEqual({SIGNATURES, SIGNOFFS}, applied())
        self.assertLessEqual(NEW_TABLES, tables())
        self.assertEqual(columns("signatures"), {
            "signature_id", "account_id", "version", "image", "content_type", "sha256", "byte_size", "width", "height",
            "source", "is_active", "active_slot", "created_at", "deactivated_at"})
        self.assertEqual(columns("clearance_requirement_signoffs"), {
            "signoff_id", "requirement_id", "signer_account_id", "acting_role_id", "decision", "signature_id",
            "signature_sha256", "signed_at", "current_slot"} | PHASE3_SIGNOFF_COLUMNS)
        self.assertEqual(references("signatures"), {("account_id", "accounts", "account_id")})
        self.assertEqual(references("signature_audit_logs"), {
            ("actor_account_id", "accounts", "account_id"), ("account_id", "accounts", "account_id"),
            ("signature_id", "signatures", "signature_id"), ("previous_signature_id", "signatures", "signature_id")})
        self.assertEqual(references("clearance_requirement_signoffs"), {
            ("requirement_id", "clearance_requirements", "requirement_id"),
            ("signer_account_id", "accounts", "account_id"), ("acting_role_id", "roles", "role_id"),
            ("signature_id", "signatures", "signature_id")} | PHASE3_SIGNOFF_REFERENCES)
        uniques = unique_indexes("signatures")
        self.assertEqual(uniques["signatures_one_active_per_account"], ("account_id", "active_slot"))
        self.assertEqual(uniques["signatures_account_version_unique"], ("account_id", "version"))
        self.assertEqual(unique_indexes("clearance_requirement_signoffs").get("cl_signoff_one_current"),
                         ("requirement_id", "current_slot"))
        self.assertLessEqual({  # plus MySQL's auto-named unsigned CHECKs of the positive integer columns
            "signatures_version_positive", "signatures_png_only", "signatures_size_range",
            "signatures_dimension_range", "signatures_active_state_consistent"}, set(constraints("signatures")))
        self.assertIn("clearance_signoff_decision_valid", constraints("clearance_requirement_signoffs"))
        self.assertEqual(rows("SELECT DATA_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                              "AND TABLE_NAME = 'signatures' AND COLUMN_NAME = 'image'")[0][0], "longblob")

        # The database itself enforces the invariants, not only the services.
        s = SignatureWorld()
        account = s.w.instructor
        current = services.save(actor=account, image=data_url(make_png()), source="drawn", expected_current_id=None)
        stored = Signature.objects.get(pk=current["signature_id"])
        insert = ("INSERT INTO signatures (account_id, version, image, content_type, sha256, byte_size, width, height, "
                  "source, is_active, active_slot, deactivated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)")
        valid = [account.pk, 2, stored.image, "image/png", stored.sha256, stored.byte_size, 300, 100, "drawn", 0, None,
                 "2026-12-02 00:00:00"]
        violations = {
            "second active version": {1: 2, 9: 1, 10: 1, 11: None},
            "duplicate version": {1: 1},
            "version zero": {1: 0},
            "not png": {3: "image/jpeg"},
            "too large": {5: 300_001},
            "too narrow": {6: 59},
            "too tall": {7: 401},
            "inactive with slot": {10: 1},
            "inactive without timestamp": {11: None},
            "unknown source": {8: "scanned"},
        }
        for label, changes in violations.items():
            values = [changes.get(index, value) for index, value in enumerate(valid)]
            # The ENUM column refuses an unknown source as a DataError (strict mode), every other case is a constraint.
            with self.subTest(label), self.assertRaises(DataError if label == "unknown source" else IntegrityError),                     transaction.atomic():
                sql(insert, values)
        sql(insert, valid)  # an inactive historical version with the same data is accepted
        self.assertEqual(Signature.objects.filter(account=account, is_active=True).count(), 1)

    def test_populated_upgrade_preserves_records_and_rollback_never_discards_history(self):
        s = SignatureWorld(catalogue=True)
        open_semester(s.w, s.cat)
        regular_steps(s.w.student, s.cat)
        self.assertEqual(finalize(s.w.student)["outcome"], "completed")
        use_legacy_requirements()
        counts, before = record_counts(), snapshot()
        self.assertGreater(counts["requirements"], 0)

        # Rollback rehearsal with no signature data: both migrations reverse cleanly, nothing else changes.
        migrate([("signatures", None)])
        self.assertFalse({SIGNATURES, SIGNOFFS} & applied())
        self.assertFalse(NEW_TABLES & tables())
        self.assertEqual((record_counts(), snapshot()), (counts, before))

        # Forward on the populated database.
        migrate_latest()
        self.assertLessEqual({SIGNATURES, SIGNOFFS}, applied())
        self.assertLessEqual(NEW_TABLES, tables())
        self.assertEqual((record_counts(), snapshot()), (counts, before))

        # The new tables work with the pre-existing records: sign a real requirement.
        requirement = ClearanceRequirement.objects.filter(kind=RequirementKind.SUBJECT_INSTRUCTOR).first()
        signer = requirement.signatory
        services.save(actor=signer, image=data_url(make_png()), source="drawn", expected_current_id=None)
        signoff_id = signing.sign_requirement(actor=signer, requirement_id=requirement.pk, confirmed=True)
        signoff = RequirementSignoff.objects.get(pk=signoff_id)

        # A rollback refuses before any DDL while approvals exist ...
        with self.assertRaises(SIGNOFFS_MIGRATION.SignoffRollbackRefused):
            migrate([("signatures", None)])
        self.assertLessEqual({SIGNATURES, SIGNOFFS}, applied())
        self.assertLessEqual(NEW_TABLES, tables())
        self.assertEqual(RequirementSignoff.objects.values_list("signature_sha256", flat=True).get(pk=signoff_id),
                         signoff.signature_sha256)

        # ... and, with the approval removed (disposable database only), while signature history exists.
        sql("DELETE FROM clearance_requirement_signoffs")
        with self.assertRaises(SIGNATURES_MIGRATION.SignatureRollbackRefused):
            migrate([("signatures", None)])
        self.assertIn(SIGNATURES, applied())
        self.assertNotIn(SIGNOFFS, applied())  # the empty sign-off table was reversed; the history was kept
        self.assertEqual(Signature.objects.filter(account=signer).count(), 1)
        self.assertEqual(rows("SELECT COUNT(*) FROM signature_audit_logs")[0][0], 1)
