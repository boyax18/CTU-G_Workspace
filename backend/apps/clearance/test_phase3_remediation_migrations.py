"""clearance.0007 (Class Adviser reassignment and completed-document snapshots) migration rehearsals on disposable MySQL.

Run: python manage.py test apps.clearance.test_phase3_remediation_migrations --settings=config.test_settings --noinput

A fresh install is exercised by every isolated run (the runner migrates the empty database to the latest state); the
first test inspects the new schema and proves MySQL itself enforces the new invariants. The second populates the
database through the real services, including a clearance completed with an approval that stores no signer name (as
before clearance.0006), removes its snapshot to stand for a clearance completed before 0007, rolls 0007 back and
forward, and proves the upgrade snapshot reproduces the same document while no pre-existing row changes. The rollback
refuses BEFORE any DDL while Class Adviser changes, adviser or request-linked transfers, or completion snapshots exist.
"""

import importlib
from unittest.mock import patch

from django.core.cache import cache
from django.db import DataError, IntegrityError, connections, transaction
from django.test import TransactionTestCase, override_settings

from apps.academic.test_academic_migration_0005 import applied, columns, rows, sql
from apps.academic.test_academic_migration_0009 import constraints
from apps.finance.test_cash_payments import TODAY_PATCHES
from apps.finance.test_financial_operations import TODAY
from apps.signatures.test_mt04_migrations import migrate, migrate_latest, references, tables, unique_indexes

from . import student as own
from .models import (
    ClassAdviserChange, ClearanceDocumentSnapshot, DepartmentalPosition as Position, RequirementAssignmentChange,
    RequirementKind as K,
)
from .test_phase3_clearance import P3, Phase3World
from .test_phase3_remediation import change_adviser, complete_clearance, new_student

TARGET = ("clearance", "0007_adviser_reassignment_document_snapshots")
BEFORE = [("clearance", "0006_clearance_requests")]
MIGRATION = importlib.import_module("apps.clearance.migrations.0007_adviser_reassignment_document_snapshots")
NEW_TABLES = {"clearance_class_adviser_changes", "clearance_document_snapshots"}
PRESERVED = ("clearance_semester_clearances", "clearance_requirements", "clearance_requirement_signoffs",
             "clearance_requests", "clearance_departmental_appointments", "academic_sections",
             "academic_semester_participations", "signatures", "finance_fee_payments")
TRANSFER_COLUMNS = ("id, requirement_id, previous_signatory_id, new_signatory_id, previous_appointment_id, "
                    "new_appointment_id")


# clearance.0008 (INT-02) later adds clearance_requests.invalidated_at; compare the columns that existed before 0007.
REQUEST_COLUMNS = ("request_id, clearance_id, requirement_id, attempt, origin, status, current_slot, signatory_account_id, "
                   "submitted_by_account_id, submitted_role_id, submitted_at, decided_by_account_id, decided_role_id, "
                   "decided_at, remarks")


def snapshot():
    """Every pre-existing record, on the columns that existed before clearance.0007."""
    columns = {"clearance_requests": REQUEST_COLUMNS}
    existing = {table: rows(f"SELECT {columns.get(table, '*')} FROM {table} ORDER BY 1") for table in PRESERVED}
    existing["clearance_requirement_assignment_changes"] = rows(
        f"SELECT {TRANSFER_COLUMNS} FROM clearance_requirement_assignment_changes ORDER BY 1")
    return existing


@override_settings(**P3)
class AdviserSnapshotMigrationTests(TransactionTestCase):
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

    def document(self, p, clearance):
        with p.scope(p.w.student, "Student"):
            return own.document(actor=p.w.student, clearance_id=clearance.pk)

    def test_fresh_install_creates_the_tables_keys_and_enforced_constraints(self):
        self.assertIn(TARGET, applied())
        self.assertLessEqual(NEW_TABLES, tables())
        self.assertEqual(columns("clearance_class_adviser_changes"), {
            "change_id", "section_id", "previous_adviser_account_id", "new_adviser_account_id", "changed_by_account_id",
            "changed_role_id", "changed_at"})
        self.assertEqual(columns("clearance_document_snapshots"), {
            "clearance_id", "source", "captured_at", "student_name", "ctug_id", "course_year_section", "printed_names"})
        self.assertLessEqual({"adviser_change_id", "request_id"}, columns("clearance_requirement_assignment_changes"))
        self.assertEqual(references("clearance_class_adviser_changes"), {
            ("section_id", "academic_sections", "section_id"), ("changed_role_id", "roles", "role_id"),
            ("previous_adviser_account_id", "accounts", "account_id"),
            ("new_adviser_account_id", "accounts", "account_id"), ("changed_by_account_id", "accounts", "account_id")})
        self.assertEqual(references("clearance_document_snapshots"),
                         {("clearance_id", "clearance_semester_clearances", "clearance_id")})
        self.assertLessEqual({("adviser_change_id", "clearance_class_adviser_changes", "change_id"),
                              ("request_id", "clearance_requests", "request_id")},
                             references("clearance_requirement_assignment_changes"))
        self.assertEqual(unique_indexes("clearance_requirement_assignment_changes")
                         ["cl_transfer_one_per_adviser_change"], ("requirement_id", "adviser_change_id"))
        self.assertIn("cl_adviser_change_differs", constraints("clearance_class_adviser_changes"))
        self.assertIn("cl_snapshot_source_valid", constraints("clearance_document_snapshots"))
        self.assertIn("cl_transfer_cause_valid", constraints("clearance_requirement_assignment_changes"))
        self.assertEqual(rows("SELECT IS_NULLABLE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                              "AND TABLE_NAME = 'clearance_requirement_assignment_changes' "
                              "AND COLUMN_NAME = 'new_appointment_id'"), (("YES",),))

        # MySQL itself enforces the invariants, not only the services.
        p = Phase3World()
        w = p.w
        clearance = p.enroll(w.student)
        requirement = p.requirement(clearance, K.CLASS_ADVISER)
        appointment = p.requirement(clearance, K.COMPUTER_LAB).appointment
        section_id = p.f.cat["sections"]["1-A"]
        change = ClassAdviserChange.objects.create(section_id=section_id, previous_adviser=w.instructor2,
                                                   new_adviser=None, changed_by=w.admin)
        self.assert_refused("same previous and new adviser", lambda: ClassAdviserChange.objects.create(
            section_id=section_id, previous_adviser=w.instructor2, new_adviser=w.instructor2, changed_by=w.admin))
        self.assert_refused("neither adviser", lambda: ClassAdviserChange.objects.create(
            section_id=section_id, previous_adviser=None, new_adviser=None, changed_by=w.admin))
        RequirementAssignmentChange.objects.create(requirement=requirement, previous_signatory=w.instructor2,
                                                   adviser_change=change)
        self.assert_refused("second transfer for the same change", lambda: RequirementAssignmentChange.objects.create(
            requirement=requirement, adviser_change=change))
        self.assert_refused("both causes", lambda: RequirementAssignmentChange.objects.create(
            requirement=requirement, new_appointment=appointment, adviser_change=ClassAdviserChange.objects.create(
                section_id=section_id, previous_adviser=None, new_adviser=w.instructor2, changed_by=w.admin)))
        self.assert_refused("no cause", lambda: RequirementAssignmentChange.objects.create(requirement=requirement))
        self.assert_refused("adviser transfer naming an appointment", lambda: RequirementAssignmentChange.objects.create(
            requirement=requirement, previous_appointment=appointment, adviser_change=change))
        ClearanceDocumentSnapshot.objects.create(clearance=clearance, source="upgrade", student_name="X", ctug_id="Y",
                                                 course_year_section="Z", printed_names={})
        self.assert_refused("second snapshot of one clearance", lambda: ClearanceDocumentSnapshot.objects.create(
            clearance=clearance, source="completion", student_name="X", ctug_id="Y", course_year_section="Z"))
        self.assert_refused("unknown source", lambda: sql(
            "UPDATE clearance_document_snapshots SET source = 'manual' WHERE clearance_id = %s", [clearance.pk]),
            error=DataError)

    def test_populated_upgrade_snapshots_completed_clearances_and_rollback_never_discards_evidence(self):
        p = Phase3World()
        w = p.w
        clearance = complete_clearance(p, legacy_lab=True, receipt="P3-MIG7")
        lab = p.requirement(clearance, K.COMPUTER_LAB)
        # A clearance completed before clearance.0007 has no snapshot (disposable database only).
        ClearanceDocumentSnapshot.objects.filter(clearance=clearance).delete()
        s4 = new_student(p, "P3-MIG-S4", "Hugo", "Upgrade")
        open_clearance = p.enroll(s4)
        p.assign(Position.COMPUTER_LAB, p.person("P3-MIG-LAB", "Ivo", "Lab"))  # a departmental transfer, no request
        rendered = self.document(p, clearance)
        before = snapshot()
        self.assertTrue(before["clearance_requirement_assignment_changes"])

        # Rollback with no 0007 evidence reverses cleanly; nothing else changes.
        migrate(BEFORE)
        self.assertNotIn(TARGET, applied())
        self.assertFalse(NEW_TABLES & tables())
        self.assertEqual(snapshot(), before)

        # A database still awaiting 0007 (as ctug_workspace before INT-05) keeps the earlier behaviour: the active
        # Academic Configuration changes the adviser without failing on the missing columns and moves nothing.
        change_adviser(p, "1-A", p.lab)
        self.assertEqual(p.requirement(open_clearance, K.CLASS_ADVISER).signatory_id, w.instructor2.pk)
        before = snapshot()

        # Forward on the populated database: every Cleared clearance gets an upgrade snapshot of today's values.
        migrate_latest()
        self.assertIn(TARGET, applied())
        self.assertEqual(snapshot(), before)
        captured = ClearanceDocumentSnapshot.objects.get()
        self.assertEqual((captured.clearance_id, captured.source, captured.student_name, captured.ctug_id,
                          captured.course_year_section, captured.printed_names),
                         (clearance.pk, "upgrade", "DELA CRUZ, MARIA", w.student.school_id, "BSIT - 1A",
                          {str(lab.pk): "Lara Labrador"}))
        upgraded = self.document(p, clearance)
        self.assertEqual(upgraded["record"]["source"], "upgrade")
        self.assertEqual({k: v for k, v in upgraded.items() if k != "record"},
                         {k: v for k, v in rendered.items() if k != "record"})
        self.assertFalse(RequirementAssignmentChange.objects.filter(adviser_change__isnull=False).exists())

        # An adviser change is evidence: the rollback refuses before any DDL. Once 0007 is applied, the next change
        # also moves the requirement the earlier one left with the former adviser.
        change_adviser(p, "1-A", None)
        moved = RequirementAssignmentChange.objects.get(requirement=p.requirement(open_clearance, K.CLASS_ADVISER),
                                                        adviser_change__isnull=False)
        self.assertEqual((moved.previous_signatory_id, moved.new_signatory_id, moved.adviser_change.previous_adviser_id),
                         (w.instructor2.pk, None, p.lab.pk))
        with self.assertRaises(MIGRATION.AdviserRollbackRefused):
            migrate(BEFORE)
        self.assertIn(TARGET, applied())
        self.assertLessEqual(NEW_TABLES, tables())
        self.assertEqual(ClassAdviserChange.objects.count(), 1)

        # ... and so is a completion snapshot, once the adviser evidence is removed (disposable database only).
        sql("DELETE FROM clearance_requirement_assignment_changes WHERE adviser_change_id IS NOT NULL")
        sql("DELETE FROM clearance_class_adviser_changes")
        sql("UPDATE clearance_document_snapshots SET source = 'completion'")
        with self.assertRaises(MIGRATION.AdviserRollbackRefused):
            migrate(BEFORE)
        self.assertIn(TARGET, applied())
        self.assertEqual(ClearanceDocumentSnapshot.objects.count(), 1)
