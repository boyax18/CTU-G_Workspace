"""WF-05.05 Student Semester Onboarding, WF-05.04 minimum verification, WF-06.01/06.02 clearance creation and
WF-07.02 fee obligation: eligibility, verification lanes, Steps 1-4, the atomic finalization, failure
injection, HDAC and multi-role isolation.

Run: python manage.py test apps.academic.test_student_onboarding --settings=config.test_settings --noinput
Disposable MySQL only (IsolatedMySQLRunner); synthetic accounts and records. Permissions mirror the pinned
catalogue v2.3 defaults (Student -> academic.profile.self.read and academic.semester_onboarding.self.submit;
Admin -> academic.enrollment_verifications.record and academic.historical_participation.correct). The fee success path uses the throwaway-database-only Admin fee binding of
apps.finance.test_semester_fees.FeeWorld.grant_admin_fee (never an application grant). "CTU integration"
evidence rows are created directly in the throwaway database: no runtime writer for that lane exists.
"""

from decimal import Decimal
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings

from apps.access_control.models import AccountPermission, AccountRole, Permission, RolePermission, Service
from apps.accounts.active_role_context import bind_role_scope
from apps.clearance.models import ClearanceRequirement, SemesterClearance
from apps.finance import fees
from apps.finance.models import FeeObligation, FinanceAuditLog
from apps.finance.test_semester_fees import FEES, FeeWorld

from . import configuration as cfg
from . import dependencies, eligibility, onboarding, services, teaching, verification
from .historical_participation import CORRECTION_CODE as HISTORY
from .models import (
    AcademicPeriodAuditLog, EnrollmentEvidence, EnrollmentEvidenceSubject, EnrollmentGapException, OnboardingStatus,
    ParticipationSubject, Semester, SemesterOnboarding, SemesterOnboardingSubject, SemesterParticipation, SemesterStatus,
    SubjectOffering,
)
from .test_wf1101_periods import activate, close

ONBOARD = dict(FEES, WORKSPACE_ACADEMIC_PERIOD_TRANSITIONS_ENABLED=True, WORKSPACE_ACADEMIC_PERIOD_CORRECTIONS_ENABLED=True,
               WORKSPACE_STUDENT_ONBOARDING_ENABLED=True, WORKSPACE_STUDENT_ONBOARDING_FINALIZATION_ENABLED=True,
               WORKSPACE_ENROLLMENT_VERIFICATION_ENABLED=True, WORKSPACE_HISTORICAL_PARTICIPATION_CORRECTION_ENABLED=True)
READ, WRITE, VERIFY = onboarding.READ_CODE, onboarding.WRITE_CODE, verification.VERIFY_CODE
REFERENCE = "CTU-REG 2026-0001"


class OnboardingWorld(FeeWorld):
    """FeeWorld + the pinned Student self-service defaults and the Admin verification default."""

    def __init__(self):
        super().__init__()
        self.grant_admin_fee()
        self.read = self._perm(self.service, READ, "Student")
        self.write = self._perm(self.service, WRITE, "Student")  # v2.3: an academic-service code
        self.verify = self._perm(self.service, VERIFY, "Admin")
        self.history = self._perm(self.service, HISTORY, "Admin")  # v2.3: dual-controlled correction
        self.student = self.account("WF0505-STU1", "Student")
        self.student2 = self.account("WF0505-STU2", "Student")

    def _perm(self, service, code, role):
        perm = Permission.objects.create(service=service, permission_code=code, permission_name=code, module_name="m",
                                         action_name="a")
        RolePermission.objects.create(role=self.roles[role], permission=perm)
        self.perms[code] = perm
        return perm

    def deny(self, account, code):
        return AccountPermission.objects.create(account=account, permission=self.perms[code], effect="Deny")


SUBJECT_CODES = ("MATH 101", "IT 101", "IT 102", "IT 201", "IT 202", "CS 101", "CS 102")
EXTRA_FIRST_TERM_CODES = ("IT 103", "IT 104", "IT 105", "IT 106", "IT 107")
SECTION_NAMES = ("1-A", "1-B", "2-A", "CS1-A")


def class_code(start, term, section, subject):
    """MT-05: the MIS code of ONE class (School Year, semester, section, subject), as text with a leading zero
    (e.g. 2026 First, 1-A, IT 101 -> "026112"). Unique per semester, different in every section and year."""
    subject_number = (SUBJECT_CODES + EXTRA_FIRST_TERM_CODES).index(subject) + 1
    return f"0{start % 100:02d}{term}{SECTION_NAMES.index(section) + 1}{subject_number}"


def build_catalogue(w, *, seven_first_term_subjects=False):
    """BSIT year 1: two First-semester subjects and one Second-semester subject; BSIT year 2 and BSCS
    year 1: one subject per semester (AC-R02: every plan has both semesters). Curricula are created
    directly from a section and reused by every section of the same course and year level (real services)."""
    course = cfg.create_course(actor=w.admin, code="BSIT", name="Bachelor of Science in Information Technology")
    other = cfg.create_course(actor=w.admin, code="BSCS", name="Bachelor of Science in Computer Science")
    # MT-05: a Subject has no MIS code; each class gets its own code when it is assigned (prepare_semester).
    extra = EXTRA_FIRST_TERM_CODES if seven_first_term_subjects else ()
    subjects = {code: cfg.create_subject(actor=w.admin, code=code, title=f"{code} title", units=3)["subject_id"]
                for code in SUBJECT_CODES + extra}
    courses = {"BSIT": course["course_id"], "BSCS": other["course_id"]}
    section_course = {"1-A": ("BSIT", 1), "1-B": ("BSIT", 1), "2-A": ("BSIT", 2), "CS1-A": ("BSCS", 1)}
    sections = {name: cfg.create_section(actor=w.admin, course_id=courses[code], year_level=year,
                                         section_letter=name[-1])["section_id"]
                for name, (code, year) in section_course.items()}
    plans = {"1-A": (["MATH 101", "IT 101", *extra], ["IT 102"]), "2-A": (["IT 201"], ["IT 202"]),
             "CS1-A": (["CS 101"], ["CS 102"])}
    entries, curricula = {}, {}
    for section, (first, second) in plans.items():
        curriculum = cfg.create_curriculum(actor=w.admin, section_id=sections[section], label="2024",
                                           first_term_subject_ids=[subjects[c] for c in first],
                                           second_term_subject_ids=[subjects[c] for c in second])
        curricula[section_course[section]] = curriculum["curriculum_id"]
        for e in curriculum["entries"]:
            entries[e["subject"]["code"]] = (e["curriculum_subject_id"], e["year_level"], e["term"])
    return {"courses": courses, "subjects": subjects, "entries": entries, "sections": sections,
            "section_course": section_course, "curricula": curricula, "years": {}}


def _year(w, cat, start):
    if start not in cat["years"]:
        year = services.create_school_year(actor=w.admin, start_year=start)
        cat["years"][start] = {1 if s["term"] == "first" else 2: s["semester_id"] for s in year["semesters"]}
    return cat["years"][start]


def prepare_semester(w, cat, start=2026, term=1, fee="1500.00", assign=True, approve=True, skip=()):
    """School Admin configuration through the real services: dates, Instructor Subject Assignments (which
    create the internal class records with their own MIS codes, MT-05: ``class_code``) and the fee.
    ``assign=False`` leaves every class without a current instructor by revoking the assignment through the
    real service (history is kept)."""
    semester_id = _year(w, cat, start)[term]
    semester = Semester.objects.select_related("school_year").get(pk=semester_id)
    dates = ((f"{start}-08-10", f"{start}-12-18") if term == 1 else (f"{start + 1}-01-12", f"{start + 1}-05-29"))
    services.update_semester_dates(actor=w.admin, semester_id=semester_id, start_date=dates[0], end_date=dates[1],
                                   expected_version=semester.version)
    term_name = "first" if term == 1 else "second"
    offerings = {}
    for section, (course, year) in cat["section_course"].items():
        chosen = []
        for subject, (_entry_id, entry_year, entry_term) in cat["entries"].items():
            course_of = "BSCS" if subject.startswith("CS") else "BSIT"
            if course_of != course or entry_year != year or entry_term != term_name or (section, subject) in skip:
                continue
            chosen.append(subject)
        if not chosen:
            continue
        instructor = w.instructor if section in ("1-A", "2-A", "CS1-A") else w.instructor2
        result = teaching.assign_subjects(actor=w.admin, instructor_account_id=instructor.pk,
                                          school_year_id=semester.school_year_id, semester_id=semester_id,
                                          section_id=cat["sections"][section],
                                          subjects=[{"subject_id": cat["subjects"][c],
                                                     "mis_code": class_code(start, term, section, c)} for c in chosen])
        for row in result["results"]:
            offerings[(section, row["subject"]["code"])] = row["offering_id"]
            if not assign:
                teaching.end_assignment(actor=w.admin, offering_id=row["offering_id"],
                                        expected_assignment_id=row["assignment"]["assignment_id"],
                                        reason_code="schedule_change")
    if fee is not None:
        fees.save_draft(actor=w.admin, semester_id=semester_id, amount=fee, expected_draft_version=None)
        if approve:
            approve_fee(w, semester_id)
    return {"semester_id": semester_id, "offerings": offerings}


def approve_fee(w, semester_id):
    preview = fees.approval_preview(actor=w.admin, semester_id=semester_id)
    current = preview["current_approved"]
    return fees.approve(actor=w.admin, semester_id=semester_id, revision_id=preview["proposed"]["revision_id"],
                        expected_version=preview["proposed"]["version"],
                        expected_current_approved_revision_id=current["revision_id"] if current else None,
                        acknowledged_warnings=preview["warnings"], confirmed=True,
                        confirm_zero_amount=preview["proposed"]["amount"] == "0.00")


def open_semester(w, cat, start=2026, term=1, **kwargs):
    """Prepare, then activate through the REAL prerequisites (approved fee + valid MIS-coded offerings)."""
    prepared = prepare_semester(w, cat, start, term, **kwargs)
    activate(w.admin, prepared["semester_id"], source=dependencies.DEFAULT_BUNDLE)
    return prepared


def record(w, student, semester_id, cat, subjects, classification="continuing", course="BSIT", year=1, expected=None,
           actor=None):
    return verification.record_evidence(
        actor=actor or w.admin, student_account_id=student.pk, semester_id=semester_id,
        entry_classification=classification, course_id=cat["courses"][course], year_level=year,
        subject_ids=[cat["subjects"][s] for s in subjects], source_reference=REFERENCE, expected_evidence_id=expected)


def regular_steps(student, cat, section="1-A", course="BSIT", year=1):
    """Steps 1-3 for a Regular Student through the real service; returns the Draft version."""
    state = onboarding.save_student_type(actor=student, student_type="Regular")
    state = onboarding.save_academic_info(actor=student, course_id=cat["courses"][course], year_level=year,
                                          section_id=cat["sections"][section],
                                          expected_version=state["onboarding"]["version"])
    options = onboarding.subject_options(actor=student)
    state = onboarding.confirm_subjects(actor=student, offering_ids=[o["offering_id"] for o in options["options"]],
                                        expected_version=state["onboarding"]["version"])
    return state["onboarding"]["version"]


def irregular_steps(student, cat, offering_ids, course="BSIT", year=1, section=None):
    state = onboarding.save_student_type(actor=student, student_type="Irregular")
    state = onboarding.save_academic_info(actor=student, course_id=cat["courses"][course], year_level=year,
                                          section_id=cat["sections"][section] if section else None,
                                          expected_version=state["onboarding"]["version"])
    state = onboarding.confirm_subjects(actor=student, offering_ids=offering_ids,
                                        expected_version=state["onboarding"]["version"])
    return state["onboarding"]["version"]


def submission(student, **overrides):
    """The exact Step 4 confirmation the Student reviewed (version, fee revision, semester, offerings)."""
    review = onboarding.review(actor=student)
    body = {"expected_version": review["onboarding"]["version"],
            "expected_fee_revision_id": review["fee"]["revision_id"] if review["fee"] else 1,
            "expected_semester_id": review["semester"]["semester_id"],
            "expected_offering_ids": review["expected_offering_ids"], "confirmed": True}
    return {**body, **overrides}


def finalize(student, version=None, **overrides):
    body = submission(student, **overrides)
    if version is not None:
        body["expected_version"] = version
    return onboarding.finalize(actor=student, **body)


def record_counts():
    return {"participations": SemesterParticipation.objects.count(), "subjects": ParticipationSubject.objects.count(),
            "clearances": SemesterClearance.objects.count(), "requirements": ClearanceRequirement.objects.count(),
            "obligations": FeeObligation.objects.count()}


ZERO = {"participations": 0, "subjects": 0, "clearances": 0, "requirements": 0, "obligations": 0}


class OnboardingBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = OnboardingWorld()
        cls.cat = build_catalogue(cls.w)

    def conflict(self, reason, fn, *args, **kwargs):
        before = record_counts()
        with self.assertRaises(onboarding.OnboardingConflict) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.reason, reason)
        self.assertEqual(record_counts(), before)
        return caught.exception

    def invalid(self, field, fn, *args, **kwargs):
        with self.assertRaises(services.AcademicPeriodInvalid) as caught:
            fn(*args, **kwargs)
        self.assertIn(field, caught.exception.fields)


# ---- Eligibility (WF11-D15/16, WF-06.02 steps 1-3, WF-07.08) -----------------------------------------

@override_settings(**ONBOARD)
class EligibilityTests(OnboardingBase):
    """Read-only evaluator over real activated periods; participations are created by the real finalization."""

    def onboard(self, student, semester_id, subjects=("MATH 101", "IT 101"), classification="continuing"):
        record(self.w, student, semester_id, self.cat, subjects, classification=classification)
        regular_steps(student, self.cat)
        return finalize(student)

    def evaluate(self, student, semester_id):
        semester = Semester.objects.get(pk=semester_id)
        return eligibility.evaluate(student, semester, verification.current_evidence(student.pk, semester_id))

    def sign_all(self, student, semester_id):
        """TEST ONLY: mark a clearance Cleared directly (no signing workflow exists yet)."""
        from django.utils import timezone
        clearance = SemesterClearance.objects.get(student=student, semester_id=semester_id)
        ClearanceRequirement.objects.filter(clearance=clearance).update(status="Signed", signed_at=timezone.now())
        SemesterClearance.objects.filter(pk=clearance.pk).update(status="Cleared", cleared_at=timezone.now())

    def test_first_workspace_period_is_eligible_and_draft_semesters_never_count(self):
        first = open_semester(self.w, self.cat, 2026, 1)["semester_id"]
        _year(self.w, self.cat, 2025)  # S.Y. 2025 semesters exist but were never Active
        result = self.evaluate(self.w.student, first)
        self.assertEqual((result["status"], result["basis"], result["previous_semester"]), ("eligible", "no_prior_period", None))

    def test_previous_clearance_must_be_cleared_and_payment_alone_is_not_clearance(self):
        first = open_semester(self.w, self.cat, 2026, 1)["semester_id"]
        self.onboard(self.w.student, first)
        second = open_semester(self.w, self.cat, 2026, 2, fee="1600.00")["semester_id"]
        result = self.evaluate(self.w.student, second)
        self.assertEqual((result["status"], result["basis"], result["previous_semester"]["semester_id"]),
                         ("clearance_required", "previous_uncleared", first))
        state = onboarding.status(actor=self.w.student)
        self.assertEqual(state["state"], "clearance_required")
        self.assertEqual(state["previous_clearance"]["clearance"]["status"], "Uncleared")
        self.assertEqual(state["previous_clearance"]["clearance"]["pending_count"], 8)  # 2 subjects + 6 positions
        self.assertEqual(state["previous_clearance"]["fee"]["status"], "Unpaid")
        self.conflict("eligibility_blocked", onboarding.save_student_type, actor=self.w.student, student_type="Regular")
        self.sign_all(self.w.student, first)
        self.assertEqual(self.evaluate(self.w.student, second)["basis"], "previous_cleared")

    def test_verified_gap_lets_a_returning_student_proceed_and_preserves_old_records(self):
        first = open_semester(self.w, self.cat, 2025, 1)["semester_id"]
        self.onboard(self.w.student, first)
        skipped = open_semester(self.w, self.cat, 2025, 2)["semester_id"]
        target = open_semester(self.w, self.cat, 2026, 1)["semester_id"]
        result = self.evaluate(self.w.student, target)
        self.assertEqual((result["status"], [g["semester_id"] for g in result["missing_gaps"]]),
                         ("gap_verification_required", [skipped]))
        self.assertEqual(onboarding.status(actor=self.w.student)["state"], "gap_verification_required")
        gap = verification.record_gap(actor=self.w.admin, student_account_id=self.w.student.pk, semester_id=skipped,
                                      source_reference="CTU-LOA 2025-77")
        result = self.evaluate(self.w.student, target)
        self.assertEqual((result["status"], result["basis"], [s["semester_id"] for s in result["older_uncleared"]]),
                         ("eligible", "verified_gap", [first]))
        old = SemesterClearance.objects.get(student=self.w.student, semester_id=first)
        self.assertEqual(old.status, "Uncleared")  # never cleared or waived by the exception
        self.assertEqual(FeeObligation.objects.get(student=self.w.student, semester_id=first).status, "Unpaid")
        self.assertFalse(SemesterClearance.objects.filter(semester_id=skipped).exists())  # no clearance for the gap
        verification.revoke_gap(actor=self.w.admin, gap_id=gap["gap_id"], expected_version=gap["version"])
        self.assertEqual(self.evaluate(self.w.student, target)["status"], "gap_verification_required")

    def test_missing_records_never_prove_first_time_or_non_enrollment(self):
        open_semester(self.w, self.cat, 2025, 2)
        target = open_semester(self.w, self.cat, 2026, 1)["semester_id"]
        result = self.evaluate(self.w.student, target)
        self.assertEqual((result["status"], result["basis"]), ("verification_required", "no_workspace_history"))
        # CHANGED EXPECTATION: verification_required is now a pre-onboarding blocker (no Draft, no pending queue).
        self.assertEqual(onboarding.status(actor=self.w.student)["state"], "verification_required")
        self.conflict("eligibility_blocked", onboarding.save_student_type, actor=self.w.student, student_type="Regular")
        record(self.w, self.w.student, target, self.cat, ["MATH 101", "IT 101"], classification="continuing")
        result = self.evaluate(self.w.student, target)
        self.assertEqual(result["status"], "history_unverified")
        for kind in ("newcomer", "transferee"):
            with self.subTest(kind=kind):
                current = verification.current_evidence(self.w.student.pk, target)
                record(self.w, self.w.student, target, self.cat, ["MATH 101", "IT 101"], classification=kind,
                       expected=current.pk)
                self.assertEqual(self.evaluate(self.w.student, target)["basis"], "first_time_evidence")

    def test_cleared_continuing_student_onboards_with_no_evidence_and_uncleared_one_cannot(self):
        first = open_semester(self.w, self.cat, 2026, 1)["semester_id"]
        for student in (self.w.student, self.w.student2):
            regular_steps(student, self.cat)
            finalize(student)  # first Workspace period: no prior clearance and no evidence needed
        self.sign_all(self.w.student, first)
        open_semester(self.w, self.cat, 2026, 2, fee="1600.00")
        self.assertEqual(onboarding.status(actor=self.w.student2)["state"], "clearance_required")
        self.conflict("eligibility_blocked", onboarding.save_student_type, actor=self.w.student2, student_type="Irregular")
        version = irregular_steps(self.w.student, self.cat, [
            o["offering_id"] for o in cfg.list_offerings(actor=self.w.admin, semester_id=_year(self.w, self.cat, 2026)[2],
                                                         q="IT 102")["results"][:1]])
        result = finalize(self.w.student, version)
        self.assertEqual((result["outcome"], result["result"]["verification_basis"]), ("completed", "student_confirmed"))
        self.assertFalse(EnrollmentEvidence.objects.exists())
        old = FeeObligation.objects.get(student=self.w.student2, semester_id=first)
        self.assertEqual(old.status, "Unpaid")  # historical debts unchanged

    def test_first_time_evidence_contradicted_by_history_is_a_conflict(self):
        first = open_semester(self.w, self.cat, 2026, 1)["semester_id"]
        self.onboard(self.w.student, first)
        self.sign_all(self.w.student, first)
        second = open_semester(self.w, self.cat, 2026, 2)["semester_id"]
        record(self.w, self.w.student, second, self.cat, ["IT 102"], classification="newcomer")
        self.assertEqual(self.evaluate(self.w.student, second)["status"], "evidence_conflict")


# ---- Official verification (R-02 lanes; WF-05.04 minimum) ---------------------------------------------

@override_settings(**ONBOARD)
class VerificationTests(OnboardingBase):
    def setUp(self):
        self.sem = open_semester(self.w, self.cat)["semester_id"]

    def verification_conflict(self, reason, fn, **kwargs):
        before = (EnrollmentEvidence.objects.count(), EnrollmentGapException.objects.count(),
                  AcademicPeriodAuditLog.objects.count())
        with self.assertRaises(verification.VerificationConflict) as caught:
            fn(**kwargs)
        self.assertEqual(caught.exception.reason, reason)
        self.assertEqual(before, (EnrollmentEvidence.objects.count(), EnrollmentGapException.objects.count(),
                                  AcademicPeriodAuditLog.objects.count()))

    def test_in_person_evidence_is_attributed_audited_and_minimized(self):
        payload = record(self.w, self.w.student, self.sem, self.cat, ["IT 101", "MATH 101"])
        self.assertEqual((payload["source_type"], payload["status"], payload["year_level"], payload["verified_by"]),
                         ("in_person", "Verified", 1, "A School Admin"))
        self.assertEqual([s["code"] for s in payload["subjects"]], ["IT 101", "MATH 101"])
        self.assertNotIn("source_reference", payload)
        evidence = EnrollmentEvidence.objects.get()
        self.assertEqual((evidence.verified_by_id, evidence.source_reference), (self.w.admin.pk, REFERENCE))
        audit = AcademicPeriodAuditLog.objects.filter(action="academic.enrollment_evidence.record").get()
        self.assertEqual((audit.actor_account_id, audit.semester_id), (self.w.admin.pk, self.sem))
        self.assertTrue(audit.new_value["source_reference_recorded"])
        self.assertNotIn(REFERENCE, str(audit.new_value))  # the reference itself never reaches the audit
        self.assertEqual(record_counts(), ZERO)  # verification alone creates no participation, clearance or fee

    def test_superseding_needs_the_reviewed_record_and_keeps_history(self):
        first = record(self.w, self.w.student, self.sem, self.cat, ["MATH 101"])
        self.verification_conflict("evidence_changed", record, w=self.w, student=self.w.student, semester_id=self.sem,
                                   cat=self.cat, subjects=["IT 101"])
        second = record(self.w, self.w.student, self.sem, self.cat, ["MATH 101", "IT 101"], expected=first["evidence_id"])
        old = EnrollmentEvidence.objects.get(pk=first["evidence_id"])
        self.assertEqual((old.status, old.revoke_reason, old.active_slot), ("Revoked", "superseded", None))
        self.assertEqual(verification.current_evidence(self.w.student.pk, self.sem).pk, second["evidence_id"])
        with self.assertRaises(IntegrityError), transaction.atomic():
            EnrollmentEvidence.objects.create(student=self.w.student, semester_id=self.sem, source_type="in_person",
                                              source_reference="X-1", entry_classification="continuing",
                                              course_id=self.cat["courses"]["BSIT"], year_level=1, active_slot=1,
                                              verified_by=self.w.admin)  # one Verified record per Student + semester

    def test_validation_and_period_rules(self):
        base = dict(actor=self.w.admin, student_account_id=self.w.student.pk, semester_id=self.sem,
                    entry_classification="continuing", course_id=self.cat["courses"]["BSIT"], year_level=1,
                    subject_ids=[self.cat["subjects"]["MATH 101"]], source_reference=REFERENCE)
        for field, bad in (("source_reference", "x"), ("source_reference", "<script>"), ("source_reference", "a" * 81),
                           ("entry_classification", "irregular"), ("year_level", 7), ("subject_ids", []),
                           ("subject_ids", [1, 1]), ("source_as_of", "2999-01-01"), ("course_id", "1")):
            with self.subTest(field=field, bad=bad):
                self.invalid(field, verification.record_evidence, **{**base, field: bad})
        draft = _year(self.w, self.cat, 2027)[1]
        self.verification_conflict("period_not_open", verification.record_evidence, **{**base, "semester_id": draft})
        with self.assertRaises(services.AcademicPeriodNotFound):
            verification.record_evidence(**{**base, "student_account_id": self.w.instructor.pk})  # not a Student
        self.verification_conflict("period_not_historical", verification.record_gap, actor=self.w.admin,
                                   student_account_id=self.w.student.pk, semester_id=self.sem, source_reference=REFERENCE)

    def test_gap_and_evidence_are_mutually_exclusive_and_revocation_is_guarded(self):
        close(self.w.admin, self.sem, source=dependencies.DEFAULT_BUNDLE)
        evidence = record(self.w, self.w.student, self.sem, self.cat, ["MATH 101"])
        self.verification_conflict("evidence_conflict", verification.record_gap, actor=self.w.admin,
                                   student_account_id=self.w.student.pk, semester_id=self.sem, source_reference=REFERENCE)
        verification.revoke_evidence(actor=self.w.admin, evidence_id=evidence["evidence_id"], expected_version=1,
                                     reason_code="recorded_in_error")
        self.verification_conflict("already_revoked", verification.revoke_evidence, actor=self.w.admin,
                                   evidence_id=evidence["evidence_id"], expected_version=2, reason_code="recorded_in_error")
        gap = verification.record_gap(actor=self.w.admin, student_account_id=self.w.student.pk, semester_id=self.sem,
                                      source_reference=REFERENCE)
        self.verification_conflict("gap_conflict", record, w=self.w, student=self.w.student, semester_id=self.sem,
                                   cat=self.cat, subjects=["MATH 101"])
        self.verification_conflict("stale_version", verification.revoke_gap, actor=self.w.admin, gap_id=gap["gap_id"],
                                   expected_version=9)
        for code in ("bogus", None):
            with self.subTest(code=code):
                self.invalid("reason_code", verification.revoke_evidence, actor=self.w.admin, evidence_id=1,
                             expected_version=1, reason_code=code)

    def test_evidence_supporting_a_participation_cannot_be_revoked_or_rewritten(self):
        evidence = record(self.w, self.w.student, self.sem, self.cat, ["MATH 101", "IT 101"])
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        self.verification_conflict("evidence_in_use", verification.revoke_evidence, actor=self.w.admin,
                                   evidence_id=evidence["evidence_id"], expected_version=1, reason_code="recorded_in_error")
        self.verification_conflict("participation_exists", record, w=self.w, student=self.w.student, semester_id=self.sem,
                                   cat=self.cat, subjects=["MATH 101"], expected=evidence["evidence_id"])

    def test_school_admin_hdac_self_dealing_and_switches(self):
        for actor in (self.w.student, self.w.instructor, self.w.treasurer):
            with self.subTest(actor=actor.school_id), self.assertRaises(services.AcademicPeriodDenied):
                record(self.w, self.w.student2, self.sem, self.cat, ["MATH 101"], actor=actor)
        dual = self.w.account("WF0505-ADMSTU", "Admin", "Student")
        self.verification_conflict("self_verification", record, w=self.w, student=dual, semester_id=self.sem,
                                   cat=self.cat, subjects=["MATH 101"], actor=dual)
        self.w.deny(self.w.admin, VERIFY)
        with self.assertRaises(services.AcademicPeriodDenied):
            verification.search_students(actor=self.w.admin)
        AccountPermission.objects.filter(account=self.w.admin).delete()
        with override_settings(WORKSPACE_ENROLLMENT_VERIFICATION_ENABLED=False), \
                self.assertRaises(services.AcademicPeriodUnavailable):
            record(self.w, self.w.student, self.sem, self.cat, ["MATH 101"])
        with override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True):
            with bind_role_scope(dual.pk, self.w.roles["Student"].pk), self.assertRaises(services.AcademicPeriodDenied):
                verification.search_students(actor=dual)
            with bind_role_scope(dual.pk, self.w.roles["Admin"].pk):
                found = verification.search_students(actor=dual, q="WF0505-STU")
        self.assertEqual({r["ctug_id"] for r in found["results"]}, {"WF0505-STU1", "WF0505-STU2"})
        self.assertEqual(set(found["results"][0]), {"account_id", "ctug_id", "full_name"})

    def test_student_record_lists_each_period_for_the_counter(self):
        record(self.w, self.w.student, self.sem, self.cat, ["MATH 101", "IT 101"])
        row = verification.student_record(actor=self.w.admin, student_account_id=self.w.student.pk)["periods"][0]
        self.assertEqual((row["semester"]["semester_id"], row["evidence"]["status"], row["participation"], row["fee"]),
                         (self.sem, "Verified", None, None))


# ---- Steps 1-4 ---------------------------------------------------------------------------------------------

@override_settings(**ONBOARD)
class OnboardingStepTests(OnboardingBase):
    def setUp(self):
        self.prepared = open_semester(self.w, self.cat)
        self.sem = self.prepared["semester_id"]
        self.off = self.prepared["offerings"]

    def test_status_reports_read_only_period_and_account_and_creates_nothing(self):
        state = onboarding.status(actor=self.w.student)
        self.assertEqual((state["state"], state["semester"]["semester_id"], state["semester"]["status"],
                          state["student"]["ctug_id"], state["dashboard_unlocked"], state["onboarding"]["next_step"]),
                         ("onboarding", self.sem, "Active", "WF0505-STU1", False, 1))
        self.assertIn("School Admin", state["correction_instructions"])
        self.assertEqual(SemesterOnboarding.objects.count(), 0)  # a status read never writes
        with self.assertRaises(onboarding.OnboardingRequired) as caught:
            onboarding.my_semester(actor=self.w.student)
        self.assertEqual(caught.exception.state, "onboarding")
        self.assertEqual(onboarding.my_history(actor=self.w.student), {"results": []})  # always available
        courses = {c["code"]: c for c in onboarding.context_options(actor=self.w.student)["courses"]}
        self.assertEqual({code: c["year_levels"] for code, c in courses.items()}, {"BSCS": [1], "BSIT": [1, 2]})
        self.assertEqual([s["name"] for s in courses["BSIT"]["sections"]], ["BSIT - 1A", "BSIT - 1B", "BSIT - 2A"])
        self.assertTrue(all(s["has_offerings"] for s in courses["BSIT"]["sections"]))  # real sections, never fabricated

    def test_regular_flow_retrieves_the_complete_prescribed_plan_automatically(self):
        state = onboarding.save_student_type(actor=self.w.student, student_type="Regular")
        self.assertEqual((state["onboarding"]["status"], state["onboarding"]["next_step"]), ("Draft", 2))
        bsit, version = self.cat["courses"]["BSIT"], state["onboarding"]["version"]
        self.conflict("academic_info_required", onboarding.subject_options, actor=self.w.student)
        self.conflict("section_required", onboarding.save_academic_info, actor=self.w.student, course_id=bsit,
                      year_level=1, expected_version=version)
        self.conflict("section_mismatch", onboarding.save_academic_info, actor=self.w.student, course_id=bsit,
                      year_level=1, section_id=self.cat["sections"]["2-A"], expected_version=version)
        self.conflict("section_mismatch", onboarding.save_academic_info, actor=self.w.student, course_id=bsit,
                      year_level=1, section_id=self.cat["sections"]["CS1-A"], expected_version=version)
        state = onboarding.save_academic_info(actor=self.w.student, course_id=bsit, year_level=1,
                                              section_id=self.cat["sections"]["1-A"], expected_version=version)
        self.assertEqual((state["onboarding"]["next_step"], state["onboarding"]["section"]["name"]), (3, "BSIT - 1A"))
        options = onboarding.subject_options(actor=self.w.student)
        self.assertEqual((options["complete"], options["problems"]), (True, []))
        # MT-05 scenario 9: the prescribed subjects resolve to the section's classes and their own MIS codes.
        self.assertEqual([(o["subject"]["code"], o["section"]["name"], o["instructor_assigned"], o["mis_code"])
                          for o in options["options"]],
                         [("IT 101", "BSIT - 1A", True, "026112"), ("MATH 101", "BSIT - 1A", True, "026111")])
        version = state["onboarding"]["version"]
        full = [o["offering_id"] for o in options["options"]]
        self.conflict("subjects_changed", onboarding.confirm_subjects, actor=self.w.student, offering_ids=full[:1],
                      expected_version=version)  # Regular students cannot remove prescribed subjects
        self.conflict("subjects_changed", onboarding.confirm_subjects, actor=self.w.student,
                      offering_ids=[self.off[("1-B", "MATH 101")], self.off[("1-B", "IT 101")]], expected_version=version)
        self.conflict("stale_version", onboarding.confirm_subjects, actor=self.w.student, offering_ids=full,
                      expected_version=version + 5)
        state = onboarding.confirm_subjects(actor=self.w.student, offering_ids=full, expected_version=version)
        self.assertEqual((state["onboarding"]["subjects_confirmed"], state["onboarding"]["next_step"]), (True, 4))
        review = onboarding.review(actor=self.w.student)
        self.assertEqual((review["fee"]["amount"], review["verification_basis"], review["blockers"], review["can_confirm"],
                          review["subject_count"], review["units"]),
                         ("1500.00", "student_confirmed", [], True, 2,
                          {"total": "6.0", "unknown_count": 0}))  # AC-V06: one unclassified total
        self.assertEqual((review["student"]["ctug_id"], review["confirmation_text"]),
                         ("WF0505-STU1", onboarding.CONFIRMATION_TEXT))
        self.assertEqual(sorted(review["expected_offering_ids"]), sorted(full))
        self.assertEqual(record_counts(), ZERO)  # steps and review never create records

    def test_earlier_selection_changes_invalidate_stale_subjects(self):
        version = regular_steps(self.w.student, self.cat)
        reviewed = submission(self.w.student)
        state = onboarding.save_academic_info(actor=self.w.student, course_id=self.cat["courses"]["BSIT"], year_level=2,
                                              section_id=self.cat["sections"]["2-A"], expected_version=version)
        self.assertEqual((state["onboarding"]["subjects"], state["onboarding"]["next_step"]), ([], 3))
        self.conflict("subjects_required", onboarding.review, actor=self.w.student)
        self.conflict("stale_version", onboarding.finalize, actor=self.w.student, **reviewed)  # the earlier review is stale
        options = onboarding.subject_options(actor=self.w.student)
        state = onboarding.confirm_subjects(actor=self.w.student, offering_ids=[o["offering_id"] for o in options["options"]],
                                            expected_version=state["onboarding"]["version"])
        self.assertEqual([s["subject"]["code"] for s in state["onboarding"]["subjects"]], ["IT 201"])
        state = onboarding.save_student_type(actor=self.w.student, student_type="Irregular",
                                             expected_version=state["onboarding"]["version"])
        self.assertEqual((state["onboarding"]["subjects"], state["onboarding"]["next_step"],
                          state["onboarding"]["section"]["name"]), ([], 3, "BSIT - 2A"))  # section kept, subjects cleared

    def test_irregular_selects_offerings_across_sections_once_each(self):
        state = onboarding.save_student_type(actor=self.w.student, student_type="Irregular")
        bsit = self.cat["courses"]["BSIT"]
        state = onboarding.save_academic_info(actor=self.w.student, course_id=bsit, year_level=2,
                                              expected_version=state["onboarding"]["version"])  # section optional
        self.assertIsNone(state["onboarding"]["section"])
        options = onboarding.subject_options(actor=self.w.student)["options"]
        self.assertEqual(len(options), 5)  # 1-A x2, 1-B x2, 2-A x1; never BSCS
        codes = lambda q: sorted((o["subject"]["code"], o["section"]["name"]) for o in  # noqa: E731
                                 onboarding.subject_options(actor=self.w.student, q=q)["options"])
        self.assertEqual(codes("math"), [("MATH 101", "BSIT - 1A"), ("MATH 101", "BSIT - 1B")])
        # MT-05 scenario 10: an Irregular Student searches the actual classes by their own MIS codes.
        self.assertEqual(codes("026121"), [("MATH 101", "BSIT - 1B")])
        self.assertEqual(codes("02611"), [("IT 101", "BSIT - 1A"), ("MATH 101", "BSIT - 1A")])
        self.assertEqual(codes("BSIT - 1B"), [("IT 101", "BSIT - 1B"), ("MATH 101", "BSIT - 1B")])
        SubjectOffering.objects.filter(pk=self.off[("2-A", "IT 201")]).update(mis_code="0Ab-201")
        self.assertEqual(codes("\x850aB-201\u3000"), [("IT 201", "BSIT - 2A")])
        self.invalid("q", onboarding.subject_options, actor=self.w.student, q="０ＡＢ-２０１")
        version = state["onboarding"]["version"]
        unselectable = self.off[("1-A", "IT 101")]
        SubjectOffering.objects.filter(pk=unselectable).update(mis_code="ＩＴ-101")
        legacy = next(o for o in onboarding.subject_options(actor=self.w.student)["options"] if o["offering_id"] == unselectable)
        self.assertEqual((legacy["mis_code"], legacy["problem"], legacy["ready_for_confirmation"]),
                         ("ＩＴ-101", "mis_code_invalid", False))
        self.conflict("mis_code_invalid", onboarding.confirm_subjects, actor=self.w.student,
                      offering_ids=[unselectable], expected_version=version)
        self.conflict("duplicate_subject", onboarding.confirm_subjects, actor=self.w.student,
                      offering_ids=[self.off[("1-A", "MATH 101")], self.off[("1-B", "MATH 101")]], expected_version=version)
        self.conflict("section_mismatch", onboarding.confirm_subjects, actor=self.w.student,
                      offering_ids=[self.off[("CS1-A", "CS 101")]], expected_version=version)
        state = onboarding.confirm_subjects(actor=self.w.student, expected_version=version,
                                            offering_ids=[self.off[("1-B", "MATH 101")], self.off[("2-A", "IT 201")]])
        self.assertEqual(state["onboarding"]["next_step"], 4)
        self.assertEqual({s["section"]["name"] for s in state["onboarding"]["subjects"]}, {"BSIT - 1B", "BSIT - 2A"})
        state = onboarding.save_academic_info(actor=self.w.student, course_id=self.cat["courses"]["BSCS"], year_level=1,
                                              expected_version=state["onboarding"]["version"])
        self.assertEqual((state["onboarding"]["subjects_confirmed"], state["onboarding"]["subjects"]), (False, []))
        state = onboarding.save_student_type(actor=self.w.student, student_type="Regular",
                                             expected_version=state["onboarding"]["version"])
        self.assertEqual((state["onboarding"]["student_type"], state["onboarding"]["next_step"]), ("Regular", 2))

    def test_incomplete_configuration_refuses_regular_completion_and_never_switches_to_irregular(self):
        bsit = self.cat["courses"]["BSIT"]
        empty = cfg.create_section(actor=self.w.admin, course_id=bsit, year_level=1, section_letter="C")["section_id"]

        def regular_options(section_id):
            SemesterOnboarding.objects.filter(student=self.w.student).delete()
            state = onboarding.save_student_type(actor=self.w.student, student_type="Regular")
            state = onboarding.save_academic_info(actor=self.w.student, course_id=bsit, year_level=1, section_id=section_id,
                                                  expected_version=state["onboarding"]["version"])
            return state["onboarding"]["version"], onboarding.subject_options(actor=self.w.student)

        version, options = regular_options(empty)
        self.assertEqual((options["complete"], options["problems"]),
                         (False, [{"reason": "no_offerings", "subject_code": "BSIT - 1C"}]))
        semester = Semester.objects.get(pk=self.sem)
        offering = teaching.assign_subjects(  # AC-V05: one of the two prescribed subjects assigned
            actor=self.w.admin, instructor_account_id=self.w.instructor.pk, school_year_id=semester.school_year_id,
            semester_id=self.sem, section_id=empty,
            subjects=[{"subject_id": self.cat["subjects"]["MATH 101"], "mis_code": "0C-MATH"}])["results"][0]
        version, options = regular_options(empty)
        self.assertEqual(options["problems"], [{"reason": "missing_offerings", "subject_code": "IT 101"}])
        error = self.conflict("missing_offerings", onboarding.confirm_subjects, actor=self.w.student,
                              offering_ids=[offering["offering_id"]], expected_version=version)
        self.assertEqual(error.details, ("IT 101",))  # four of five (here one of two) offered is never enough
        # MT-05: the MIS code is the class's own; a legacy class without one (never fabricated) blocks it.
        it101 = self.off[("1-A", "IT 101")]
        SubjectOffering.objects.filter(pk=it101).update(mis_code=None)
        version, options = regular_options(self.cat["sections"]["1-A"])
        self.assertEqual(options["problems"], [{"reason": "mis_code_missing", "subject_code": "IT 101"}])
        self.conflict("mis_code_missing", onboarding.confirm_subjects, actor=self.w.student,
                      offering_ids=[o["offering_id"] for o in options["options"]], expected_version=version)
        SubjectOffering.objects.filter(pk=self.off[("1-A", "IT 101")]).update(mis_code="ＩＴ-101")
        options = onboarding.subject_options(actor=self.w.student)
        self.assertEqual(options["problems"], [{"reason": "mis_code_invalid", "subject_code": "IT 101"}])
        self.conflict("mis_code_invalid", onboarding.confirm_subjects, actor=self.w.student,
                      offering_ids=[o["offering_id"] for o in options["options"]], expected_version=version)
        self.assertEqual(SubjectOffering.objects.get(pk=self.off[("1-B", "IT 101")]).mis_code,
                         class_code(2026, 1, "1-B", "IT 101"))  # another section's class keeps its own code
        assignment = teaching.current_assignment(cfg._offerings_qs().get(pk=self.off[("1-B", "IT 101")]))
        teaching.end_assignment(actor=self.w.admin, offering_id=self.off[("1-B", "IT 101")],
                                expected_assignment_id=assignment.pk, reason_code="instructor_unavailable")
        version, options = regular_options(self.cat["sections"]["1-B"])
        self.assertEqual(options["problems"], [{"reason": "instructor_unassigned", "subject_code": "IT 101"}])
        error = self.conflict("instructor_unassigned", onboarding.confirm_subjects, actor=self.w.student,
                              offering_ids=[o["offering_id"] for o in options["options"]], expected_version=version)
        self.assertEqual(error.details, ("IT 101",))
        AccountRole.objects.filter(account=self.w.instructor2).delete()  # 1-B instructor loses the Instructor role
        self.assertEqual({p["reason"] for p in onboarding.subject_options(actor=self.w.student)["problems"]},
                         {"instructor_unassigned"})
        self.assertEqual(SemesterOnboarding.objects.get(student=self.w.student).student_type, "Regular")  # never switched

    def test_a_class_selected_by_a_student_keeps_its_mis_code(self):
        """MT-05: once an Enrollment Verification selection references a class, its MIS code is fixed; the
        School Admin may still correct an unreferenced class, and a Student never writes a code."""
        regular_steps(self.w.student, self.cat)  # Draft selection of BSIT - 1A's two classes (not finalized)
        selected, free = self.off[("1-A", "IT 101")], self.off[("1-B", "IT 101")]
        self.assertFalse(cfg.get_offering(actor=self.w.admin, offering_id=selected)["mis_code_editable"])
        with self.assertRaises(cfg.ConfigurationConflict) as caught:
            teaching.correct_mis_code(actor=self.w.admin, offering_id=selected, mis_code="GT99", expected_mis_code="026112")
        self.assertEqual(caught.exception.reason, "mis_code_locked")
        with self.assertRaises(services.AcademicPeriodDenied):  # Students have no configuration authority
            teaching.correct_mis_code(actor=self.w.student, offering_id=free, mis_code="GT99", expected_mis_code="026122")
        corrected = teaching.correct_mis_code(actor=self.w.admin, offering_id=free, mis_code="GT99",
                                              expected_mis_code="026122")
        self.assertEqual((corrected["mis_code"], corrected["mis_code_editable"]), ("GT99", True))
        self.assertEqual(SubjectOffering.objects.get(pk=selected).mis_code, "026112")

    def test_ambiguous_curriculum_applicability_is_refused(self):
        bsit = self.cat["courses"]["BSIT"]
        newer = cfg.create_curriculum(actor=self.w.admin, section_id=self.cat["sections"]["1-A"], label="2026",
                                      first_term_subject_ids=[self.cat["subjects"]["IT 102"]],
                                      second_term_subject_ids=[self.cat["subjects"]["IT 101"]])
        entry = next(e for e in newer["entries"] if e["subject"]["code"] == "IT 102")
        SubjectOffering.objects.create(  # legacy data mixing two versions (the services refuse this)
            semester_id=self.sem, section_id=self.cat["sections"]["1-A"], subject_id=self.cat["subjects"]["IT 102"],
            curriculum_subject_id=entry["curriculum_subject_id"], mis_code="88001", created_by=self.w.admin)
        state = onboarding.save_student_type(actor=self.w.student, student_type="Regular")
        onboarding.save_academic_info(actor=self.w.student, course_id=bsit, year_level=1,
                                      section_id=self.cat["sections"]["1-A"], expected_version=state["onboarding"]["version"])
        self.assertEqual(onboarding.subject_options(actor=self.w.student)["problems"],
                         [{"reason": "ambiguous_curriculum", "subject_code": "BSIT - 1A"}])

    def test_input_validation(self):
        for bad in ("regular", "", None, 1):
            with self.subTest(student_type=bad):
                self.invalid("student_type", onboarding.save_student_type, actor=self.w.student, student_type=bad)
        onboarding.save_student_type(actor=self.w.student, student_type="Irregular")
        for bad in ([], [1, 1], ["1"], list(range(1, 22)), None):
            with self.subTest(offering_ids=bad):
                self.invalid("offering_ids", onboarding.confirm_subjects, actor=self.w.student, offering_ids=bad,
                             expected_version=1)
        self.invalid("year_level", onboarding.save_academic_info, actor=self.w.student, course_id=1, year_level=0,
                     expected_version=1)
        self.invalid("section_id", onboarding.save_academic_info, actor=self.w.student, course_id=1, year_level=1,
                     section_id="1", expected_version=1)
        self.conflict("course_unavailable", onboarding.save_academic_info, actor=self.w.student, course_id=999_999,
                      year_level=1, expected_version=1)
        self.conflict("academic_info_required", onboarding.confirm_subjects, actor=self.w.student, offering_ids=[1],
                      expected_version=1)

    def test_no_active_semester_holds_safely(self):
        close(self.w.admin, self.sem, source=dependencies.DEFAULT_BUNDLE)
        self.assertEqual(onboarding.status(actor=self.w.student)["state"], "no_active_semester")
        self.conflict("no_active_semester", onboarding.save_student_type, actor=self.w.student, student_type="Regular")
        with self.assertRaises(onboarding.OnboardingRequired):
            onboarding.my_semester(actor=self.w.student)


# ---- Finalization: automatic, atomic, no post-submission verification ------------------------------------

@override_settings(**ONBOARD)
class FinalizationTests(OnboardingBase):
    def setUp(self):
        self.prepared = open_semester(self.w, self.cat)
        self.sem = self.prepared["semester_id"]

    def test_ac_v04_deactivation_and_reactivation_keep_and_never_duplicate_student_records(self):
        """AC-V04: deactivation pauses new onboarding only; reactivation creates and duplicates nothing."""
        from .test_wf1101_lifecycle import deactivate, reactivate
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        done = record_counts()
        participation = SemesterParticipation.objects.get(student=self.w.student, semester_id=self.sem)
        late = self.w.account("WF0505-DEACT", "Student")
        regular_steps(late, self.cat)  # a Draft in progress when the semester is deactivated
        reviewed = submission(late)
        deactivate(self.w.admin, self.sem, source=dependencies.DEFAULT_BUNDLE)
        self.assertEqual(record_counts(), done)  # participation, clearance and fee obligations kept
        self.assertEqual(onboarding.status(actor=late)["state"], "no_active_semester")
        self.conflict("no_active_semester", onboarding.finalize, actor=late, **reviewed)
        self.assertEqual(SemesterOnboarding.objects.get(student=late).status, "Draft")  # the Draft is kept
        reactivate(self.w.admin, self.sem, source=dependencies.DEFAULT_BUNDLE)
        self.assertEqual(record_counts(), done)  # reactivation itself creates nothing
        self.assertEqual(SemesterParticipation.objects.get(student=self.w.student, semester_id=self.sem).pk,
                         participation.pk)
        self.assertEqual(onboarding.status(actor=self.w.student)["state"], "completed")  # never a second one
        onboarding.finalize(actor=late, **reviewed)  # the reviewed Draft completes once reactivated
        self.assertEqual(record_counts()["participations"], done["participations"] + 1)

    def test_valid_self_confirmed_onboarding_finalizes_immediately_without_evidence(self):
        """CHANGED EXPECTATION (30 Nov 2026): previously this held as PendingVerification with nothing created.
        Post-submission enrollment verification was removed: an eligible Student's confirmation now
        completes at once, honestly recorded as student-confirmed (no evidence row is fabricated)."""
        version = regular_steps(self.w.student, self.cat)
        result = finalize(self.w.student, version)
        self.assertEqual((result["outcome"], result["state"], result["dashboard_route"]), ("completed", "completed", "dashboard"))
        self.assertEqual(record_counts(), {"participations": 1, "subjects": 2, "clearances": 1, "requirements": 8,
                                           "obligations": 1})
        participation = SemesterParticipation.objects.get()
        self.assertEqual((participation.verification_basis, participation.evidence_id, participation.section_id),
                         ("student_confirmed", None, self.cat["sections"]["1-A"]))
        self.assertFalse(EnrollmentEvidence.objects.exists())  # never fabricated
        self.assertEqual(result["result"]["verification_basis"], "student_confirmed")  # never labelled verified
        audit = AcademicPeriodAuditLog.objects.get(action=onboarding.FINALIZE_ACTION)
        self.assertEqual((audit.new_value["verification_basis"], audit.new_value["confirmation"], audit.new_value["evidence_id"]),
                         ("student_confirmed", onboarding.CONFIRMATION_KEY, None))
        self.assertEqual(SemesterOnboarding.objects.get().status, OnboardingStatus.COMPLETED)
        mine = onboarding.my_semester(actor=self.w.student)["result"]
        self.assertEqual((mine["subject_count"], mine["section"]["name"], [s["mis_code"] for s in mine["subjects"]]),
                         (2, "BSIT - 1A", ["026112", "026111"]))

    def test_contradicting_verified_evidence_is_an_actionable_refusal(self):
        """CHANGED EXPECTATION: a mismatch formerly recorded PendingVerification; trusted evidence is never
        ignored, so it is now refused with the differing fields and nothing is created."""
        record(self.w, self.w.student, self.sem, self.cat, ["MATH 101"], year=2)
        regular_steps(self.w.student, self.cat)
        review = onboarding.review(actor=self.w.student)
        self.assertEqual((review["mismatched"], review["can_confirm"]), (["year_level", "subjects"], False))
        self.assertIn("evidence_mismatch", review["blockers"])
        error = self.conflict("evidence_mismatch", finalize, self.w.student)
        self.assertEqual(error.details, ("year_level", "subjects"))
        self.assertEqual(SemesterOnboarding.objects.get().status, OnboardingStatus.DRAFT)  # editable, no waiting state
        self.assertEqual(onboarding.status(actor=self.w.student)["state"], "onboarding")

    def test_completed_finalization_with_matching_evidence_is_verified_and_creates_every_record_once(self):
        record(self.w, self.w.student, self.sem, self.cat, ["MATH 101", "IT 101"])
        version = regular_steps(self.w.student, self.cat)
        result = finalize(self.w.student, version)
        self.assertEqual((result["outcome"], result["dashboard_unlocked"]), ("completed", True))
        self.assertEqual(record_counts(), {"participations": 1, "subjects": 2, "clearances": 1, "requirements": 8,
                                           "obligations": 1})
        participation = SemesterParticipation.objects.get()
        self.assertEqual((participation.source, participation.student_type, participation.year_level,
                          participation.created_by_id, participation.verification_basis),
                         ("onboarding", "Regular", 1, self.w.student.pk, "verified_evidence"))
        clearance = SemesterClearance.objects.get()
        self.assertEqual((clearance.status, clearance.cleared_at), ("Uncleared", None))
        requirements = {r.requirement_key: r for r in ClearanceRequirement.objects.all()}
        self.assertTrue(all(r.status == "Pending" and r.signed_at is None for r in requirements.values()))
        subject = requirements[f"subject:{self.cat['subjects']['MATH 101']}"]
        self.assertEqual(subject.signatory_id, self.w.instructor.pk)  # the REAL assigned instructor
        self.assertEqual((requirements["treasurer_fee"].signatory_id, requirements["department_chairperson"].signatory_id),
                         (None, None))  # role requirements: no person invented
        self.assertEqual(requirements["student_signature"].signatory_id, self.w.student.pk)
        self.assertNotIn("school_admin_final", requirements)
        obligation = FeeObligation.objects.get()
        self.assertEqual((obligation.amount, obligation.currency, obligation.status), (Decimal("1500.00"), "PHP", "Unpaid"))
        onboarding_row = SemesterOnboarding.objects.get()
        self.assertEqual((onboarding_row.status, onboarding_row.version), (OnboardingStatus.COMPLETED, version + 1))
        audit = AcademicPeriodAuditLog.objects.get(action=onboarding.FINALIZE_ACTION)
        self.assertEqual((audit.actor_account_id, audit.new_value["participation_id"], audit.new_value["evidence_source"]),
                         (self.w.student.pk, participation.pk, "in_person"))
        self.assertEqual(FinanceAuditLog.objects.get(action="finance.fee_obligation.create").new_value["amount"], "1500.00")
        mine = onboarding.my_semester(actor=self.w.student)
        self.assertEqual((mine["result"]["clearance"]["status"], mine["result"]["fee"]["status"],
                          mine["result"]["clearance"]["pending_count"]), ("Uncleared", "Unpaid", 8))
        self.assertEqual(onboarding.status(actor=self.w.student)["state"], "completed")

    def test_irregular_offerings_from_several_sections_finalize_with_their_own_instructors(self):
        version = irregular_steps(self.w.student, self.cat, [self.prepared["offerings"][("1-B", "MATH 101")],
                                                             self.prepared["offerings"][("1-A", "IT 101")]])
        finalize(self.w.student, version)
        signatories = {r.subject_id: r.signatory_id for r in ClearanceRequirement.objects.filter(kind="subject_instructor")}
        self.assertEqual(signatories, {self.cat["subjects"]["MATH 101"]: self.w.instructor2.pk,
                                       self.cat["subjects"]["IT 101"]: self.w.instructor.pk})
        participation = SemesterParticipation.objects.get()
        self.assertEqual((participation.student_type, participation.section_id), ("Irregular", None))

    def test_repeated_confirmation_returns_the_existing_records(self):
        version = regular_steps(self.w.student, self.cat)
        body = submission(self.w.student)
        first = onboarding.finalize(actor=self.w.student, **body)
        counts, audits = record_counts(), AcademicPeriodAuditLog.objects.count()
        again = onboarding.finalize(actor=self.w.student, **body)
        self.assertEqual(again["result"]["participation_id"], first["result"]["participation_id"])
        self.assertEqual((record_counts(), AcademicPeriodAuditLog.objects.count()), (counts, audits))
        self.assertEqual(body["expected_version"], version)
        self.conflict("already_completed", onboarding.save_student_type, actor=self.w.student, student_type="Irregular")

    def test_confirmation_is_bound_to_the_reviewed_semester_offerings_fee_and_version(self):
        regular_steps(self.w.student, self.cat)
        body = submission(self.w.student)
        self.conflict("fee_changed", onboarding.finalize, actor=self.w.student,
                      **{**body, "expected_fee_revision_id": body["expected_fee_revision_id"] + 50})
        self.conflict("confirmation_required", onboarding.finalize, actor=self.w.student, **{**body, "confirmed": "yes"})
        self.conflict("semester_changed", onboarding.finalize, actor=self.w.student,
                      **{**body, "expected_semester_id": body["expected_semester_id"] + 1})
        self.conflict("subjects_changed", onboarding.finalize, actor=self.w.student,
                      **{**body, "expected_offering_ids": body["expected_offering_ids"][:1]})
        self.conflict("stale_version", onboarding.finalize, actor=self.w.student,
                      **{**body, "expected_version": body["expected_version"] + 1})
        self.invalid("expected_offering_ids", onboarding.finalize, actor=self.w.student, **{**body, "expected_offering_ids": []})
        onboarding.finalize(actor=self.w.student, **body)
        fees.save_draft(actor=self.w.admin, semester_id=self.sem, amount="1800.00", expected_draft_version=None,
                        change_reason="Student council resolution revised the semester fee.")
        preview = fees.approval_preview(actor=self.w.admin, semester_id=self.sem)
        self.assertEqual((preview["impact"]["status"], preview["impact"]["count"]), ("evaluated", 1))
        self.assertIn("obligations_assessed", preview["blockers"])
        with self.assertRaises(fees.FeeConflict) as caught:
            approve_fee(self.w, self.sem)
        self.assertEqual(caught.exception.reason, "obligations_assessed")
        self.assertEqual(FeeObligation.objects.get().amount, Decimal("1500.00"))  # snapshot unchanged

    def test_lane_one_ctu_integration_evidence_finalizes_without_admin_action(self):
        evidence = EnrollmentEvidence.objects.create(  # TEST ONLY: no runtime writer for this lane exists
            student=self.w.student, semester_id=self.sem, source_type="ctu_integration", source_reference="FIXTURE-1",
            entry_classification="newcomer", course_id=self.cat["courses"]["BSIT"], year_level=1, active_slot=1)
        for code in ("MATH 101", "IT 101"):
            EnrollmentEvidenceSubject.objects.create(evidence=evidence, subject_id=self.cat["subjects"][code])
        regular_steps(self.w.student, self.cat)
        self.assertEqual(finalize(self.w.student)["outcome"], "completed")
        self.assertEqual((SemesterParticipation.objects.get().evidence_id,
                          SemesterParticipation.objects.get().verification_basis), (evidence.pk, "verified_evidence"))

    def test_everything_is_revalidated_at_the_transaction_boundary(self):
        version = regular_steps(self.w.student, self.cat)
        body = submission(self.w.student)
        offering = self.prepared["offerings"][("1-A", "IT 101")]
        assignment = teaching.current_assignment(cfg._offerings_qs().get(pk=offering))
        teaching.end_assignment(actor=self.w.admin, offering_id=offering, expected_assignment_id=assignment.pk,
                                reason_code="instructor_unavailable")
        self.conflict("instructor_unassigned", onboarding.finalize, actor=self.w.student, **body)
        teaching.assign_instructor(actor=self.w.admin, offering_id=offering, instructor_account_id=self.w.instructor2.pk,
                                   expected_assignment_id=None)
        result = onboarding.finalize(actor=self.w.student, **body)
        requirement = ClearanceRequirement.objects.get(requirement_key=f"subject:{self.cat['subjects']['IT 101']}")
        self.assertEqual((result["outcome"], requirement.signatory_id, body["expected_version"]),
                         ("completed", self.w.instructor2.pk, version))

    def test_reassignment_after_finalization_never_orphans_a_pending_requirement(self):
        """CHANGED EXPECTATION (AC-R05): previously the reassignment succeeded and left the Pending
        requirement with the former instructor, who could no longer reach it. The clearance model has no
        audited responsibility transfer, so reassignment and revocation now refuse (fail closed) while an
        unresolved requirement would be stranded; signatory IDs are never rewritten."""
        from django.utils import timezone
        from .models import AcademicConfigurationAuditLog, TeachingAssignment
        offering = self.prepared["offerings"][("1-A", "IT 101")]
        assignment = teaching.current_assignment(cfg._offerings_qs().get(pk=offering))
        self.assertEqual(cfg.get_offering(actor=self.w.admin, offering_id=offering)["unresolved_requirements"], 0)
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        requirement = ClearanceRequirement.objects.get(requirement_key=f"subject:{self.cat['subjects']['IT 101']}")
        self.assertEqual(cfg.get_offering(actor=self.w.admin, offering_id=offering)["unresolved_requirements"], 1)
        audits = AcademicConfigurationAuditLog.objects.count()
        for attempt in (lambda: teaching.assign_instructor(actor=self.w.admin, offering_id=offering,
                                                           instructor_account_id=self.w.instructor2.pk,
                                                           expected_assignment_id=assignment.pk),
                        lambda: teaching.end_assignment(actor=self.w.admin, offering_id=offering,
                                                        expected_assignment_id=assignment.pk, reason_code="assignment_error")):
            with self.subTest(attempt=attempt), self.assertRaises(cfg.ConfigurationConflict) as caught:
                attempt()
            self.assertEqual(caught.exception.reason, "unresolved_requirements")
            self.assertEqual(caught.exception.details[1], "1")
        self.assertEqual(AcademicConfigurationAuditLog.objects.count(), audits)  # nothing changed, nothing audited
        self.assertEqual(TeachingAssignment.objects.get(pk=assignment.pk).status, "Active")
        requirement.refresh_from_db()
        self.assertEqual((requirement.signatory_id, requirement.status), (self.w.instructor.pk, "Pending"))
        # A signed decision is final: afterwards the offering may change hands and the decision stays intact.
        signed_at = timezone.now().replace(microsecond=0)
        ClearanceRequirement.objects.filter(pk=requirement.pk).update(status="Signed", signed_at=signed_at)
        teaching.assign_instructor(actor=self.w.admin, offering_id=offering, instructor_account_id=self.w.instructor2.pk,
                                   expected_assignment_id=assignment.pk)
        requirement.refresh_from_db()
        self.assertEqual((requirement.signatory_id, requirement.status), (self.w.instructor.pk, "Signed"))
        self.assertEqual(TeachingAssignment.objects.get(pk=assignment.pk).status, "Ended")  # history kept
        # New onboarding binds the NEW active instructor.
        regular_steps(self.w.student2, self.cat)
        finalize(self.w.student2)
        fresh = ClearanceRequirement.objects.get(clearance__student=self.w.student2,
                                                 requirement_key=f"subject:{self.cat['subjects']['IT 101']}")
        self.assertEqual((fresh.signatory_id, fresh.status), (self.w.instructor2.pk, "Pending"))

    def test_assignment_changes_that_keep_the_signatory_or_touch_other_offerings_are_allowed(self):
        """AC-R05 is per offering and per signatory: offerings without pending requirements change freely,
        and a stranded legacy requirement can be repaired by reassigning to its own signatory."""
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        free = self.prepared["offerings"][("1-B", "IT 101")]  # nobody onboarded to BSIT - 1B
        current = teaching.current_assignment(cfg._offerings_qs().get(pk=free))
        moved = teaching.assign_instructor(actor=self.w.admin, offering_id=free, instructor_account_id=self.w.instructor.pk,
                                           expected_assignment_id=current.pk)
        self.assertEqual(moved["assignment"]["instructor"]["ctug_id"], self.w.instructor.school_id)
        # Legacy state from before AC-R05: the requirement's signatory is no longer the active instructor.
        offering = self.prepared["offerings"][("1-A", "IT 101")]
        from .models import AssignmentStatus, TeachingAssignment
        from apps.accounts.fields import CurrentTimestamp
        TeachingAssignment.objects.filter(offering_id=offering, status=AssignmentStatus.ACTIVE).update(
            status=AssignmentStatus.ENDED, active_slot=None, ended_at=CurrentTimestamp(), ended_by=self.w.admin,
            end_reason="assignment_error")
        stranded = TeachingAssignment.objects.create(offering_id=offering, instructor=self.w.instructor2, active_slot=1,
                                                     assigned_by=self.w.admin)
        with self.assertRaises(cfg.ConfigurationConflict):  # never moved to a third person either
            teaching.end_assignment(actor=self.w.admin, offering_id=offering, expected_assignment_id=stranded.pk,
                                    reason_code="assignment_error")
        repaired = teaching.assign_instructor(actor=self.w.admin, offering_id=offering,
                                              instructor_account_id=self.w.instructor.pk,
                                              expected_assignment_id=stranded.pk)
        self.assertEqual(repaired["assignment"]["instructor"]["ctug_id"], self.w.instructor.school_id)

    def test_no_records_from_activation_login_steps_or_verification_alone(self):
        self.assertEqual(record_counts(), ZERO)  # activation
        onboarding.status(actor=self.w.student)  # "login"
        record(self.w, self.w.student, self.sem, self.cat, ["MATH 101", "IT 101"])
        self.assertEqual(record_counts(), ZERO)  # verification
        with override_settings(WORKSPACE_STUDENT_ONBOARDING_FINALIZATION_ENABLED=False):
            regular_steps(self.w.student, self.cat)
            self.assertEqual(record_counts(), ZERO)
            review = onboarding.review(actor=self.w.student)
            self.assertIn("feature_disabled", review["blockers"])
            with self.assertRaises(services.AcademicPeriodFeatureDisabled):
                finalize(self.w.student)
        self.assertEqual(record_counts(), ZERO)

    def test_an_unapproved_or_unavailable_fee_holds_finalization(self):
        regular_steps(self.w.student, self.cat)
        body = submission(self.w.student)
        with override_settings(WORKSPACE_SEMESTER_FEE_CONFIGURATION_ENABLED=False):
            self.assertEqual(onboarding.review(actor=self.w.student)["blockers"], ["fee_unavailable"])
            self.conflict("fee_unavailable", onboarding.finalize, actor=self.w.student, **body)

    def test_the_active_semester_switch_is_detected(self):
        regular_steps(self.w.student, self.cat)
        body = submission(self.w.student)
        open_semester(self.w, self.cat, 2026, 2)  # activation closes the semester being onboarded
        self.conflict("semester_changed", onboarding.finalize, actor=self.w.student, **body)


# ---- Failure injection: every creation step rolls the whole finalization back ----------------------------

@override_settings(**ONBOARD)
class FailureInjectionTests(OnboardingBase):
    def setUp(self):
        self.sem = open_semester(self.w, self.cat)["semester_id"]
        regular_steps(self.w.student, self.cat)
        self.body = submission(self.w.student)

    def snapshot(self):
        row = SemesterOnboarding.objects.get()
        return (record_counts(), (row.status, row.version, row.completed_at),
                AcademicPeriodAuditLog.objects.filter(action=onboarding.FINALIZE_ACTION).count(),
                FinanceAuditLog.objects.filter(action="finance.fee_obligation.create").count())

    def attempt(self):
        return onboarding.finalize(actor=self.w.student, **self.body)

    def test_failure_at_each_step_leaves_nothing_behind_and_a_retry_succeeds(self):
        before = self.snapshot()
        for step in ("participation", "subjects", "clearance", "obligation", "audit", "completion"):
            def fail(name, step=step):
                if name == step:
                    raise RuntimeError(f"injected failure at {step}")
            with self.subTest(step=step), patch.object(onboarding, "_fail", side_effect=fail), \
                    self.assertRaises(RuntimeError):
                self.attempt()
            self.assertEqual(self.snapshot(), before)
            self.assertEqual(onboarding.status(actor=self.w.student)["dashboard_unlocked"], False)  # still restricted
        self.assertEqual(self.attempt()["outcome"], "completed")

    def test_requirement_obligation_and_audit_write_failures_roll_back(self):
        before = self.snapshot()
        queryset_class = type(ClearanceRequirement.objects.all())
        original = queryset_class.bulk_create

        def requirement_write_fails(queryset, *args, **kwargs):
            result = original(queryset, *args, **kwargs)
            if queryset.model is ClearanceRequirement:
                raise IntegrityError("injected requirement write failure")
            return result

        cases = (
            patch.object(queryset_class, "bulk_create", requirement_write_fails),
            patch.object(FeeObligation, "save", side_effect=IntegrityError("injected obligation failure")),
            patch.object(services, "write_audit", side_effect=RuntimeError("injected audit failure")),
            patch("apps.finance.fees._audit", side_effect=RuntimeError("injected finance audit failure")),
        )
        for case in cases:
            with self.subTest(case=str(case)), case, self.assertRaises((IntegrityError, RuntimeError,
                                                                         onboarding.OnboardingConflict)):
                self.attempt()
            self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.attempt()["outcome"], "completed")

    def test_database_constraints_back_the_uniqueness_and_provenance_rules(self):
        self.attempt()
        participation = SemesterParticipation.objects.get()
        clearance = SemesterClearance.objects.get(participation=participation)
        revision = FeeObligation.objects.get().fee_revision
        evidence = record(self.w, self.w.student2, self.sem, self.cat, ["MATH 101", "IT 101"])
        base = dict(semester_id=self.sem, student_type="Regular", course_id=participation.course_id, year_level=1,
                    created_by=self.w.admin)
        for create in (
            lambda: SemesterParticipation.objects.create(student=self.w.student, source="historical_correction",
                                                         verification_basis="verified_evidence",
                                                         evidence_id=evidence["evidence_id"], **base),
            # Provenance must be honest: verified needs evidence; student-confirmed has none and is onboarding only.
            lambda: SemesterParticipation.objects.create(student=self.w.student2, source="historical_correction",
                                                         verification_basis="student_confirmed", **base),
            lambda: SemesterParticipation.objects.create(student=self.w.student2, source="historical_correction",
                                                         verification_basis="verified_evidence", **base),
            lambda: SemesterParticipation.objects.filter(pk=participation.pk).update(evidence_id=evidence["evidence_id"]),
            lambda: SemesterClearance.objects.create(participation=participation, student=self.w.student,
                                                     semester_id=self.sem),
            lambda: FeeObligation.objects.create(participation=participation, student=self.w.student, semester_id=self.sem,
                                                 fee_revision=revision, amount=Decimal("1.00")),
            lambda: ClearanceRequirement.objects.create(clearance=clearance, requirement_key="treasurer_fee",
                                                        kind="treasurer_fee"),
            lambda: ClearanceRequirement.objects.create(clearance=clearance, requirement_key="subject:x",
                                                        kind="subject_instructor"),  # subject kind needs its signatory
            lambda: SemesterClearance.objects.filter(pk=clearance.pk).update(status="Cleared"),
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                create()


# ---- HDAC and multi-role isolation -------------------------------------------------------------------------

@override_settings(**ONBOARD)
class StudentAuthorizationTests(OnboardingBase):
    def setUp(self):
        self.sem = open_semester(self.w, self.cat)["semester_id"]

    def denied(self, actor, fn=onboarding.status, reason="access_denied", **kwargs):
        with self.assertRaises(services.AcademicPeriodDenied) as caught:
            fn(actor=actor, **kwargs)
        self.assertEqual(caught.exception.reason, reason)

    def test_only_genuine_eligible_students_with_the_exact_permission(self):
        for actor in (self.w.admin, self.w.instructor, self.w.treasurer):
            with self.subTest(actor=actor.school_id):
                self.denied(actor)
        for n, flags in enumerate(({"is_staff": True}, {"status": "Pending"}, {"active": False}, {"is_superuser": True})):
            with self.subTest(flags=list(flags)):
                self.denied(self.w.account(f"WF0505-X{n}", "Student", **flags))
        self.w.deny(self.w.student, READ)
        self.denied(self.w.student)
        self.w.deny(self.w.student2, WRITE)
        self.assertEqual(onboarding.status(actor=self.w.student2)["state"], "onboarding")
        self.denied(self.w.student2, onboarding.save_student_type, student_type="Regular")
        RolePermission.objects.filter(permission=self.w.write).delete()
        self.denied(self.w.account("WF0505-NOGRANT", "Student"), onboarding.save_student_type, student_type="Regular")

    def test_selected_student_context_is_required_and_other_roles_cannot_bypass_it(self):
        dual = self.w.account("WF0505-DUAL", "Student", "Instructor")
        with override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True):
            for role_id in (self.w.roles["Instructor"].pk, None, 999_999, self.w.roles["Admin"].pk):
                with self.subTest(role_id=role_id), bind_role_scope(dual.pk, role_id):
                    self.denied(dual, reason="student_context_required")
            with bind_role_scope(self.w.student.pk, self.w.roles["Student"].pk):
                self.denied(dual, reason="student_context_required")  # another account's scope
            self.denied(dual, reason="student_context_required")  # no scope at all
            with bind_role_scope(dual.pk, self.w.roles["Student"].pk):
                self.assertEqual(onboarding.status(actor=dual)["state"], "onboarding")
                onboarding.save_student_type(actor=dual, student_type="Regular")
            with bind_role_scope(dual.pk, self.w.roles["Instructor"].pk):
                self.denied(dual, onboarding.save_student_type, reason="student_context_required", student_type="Irregular")
        self.assertEqual(SemesterOnboarding.objects.get(student=dual).student_type, "Regular")

    def test_switches_services_and_protected_writer_fail_closed(self):
        with override_settings(WORKSPACE_STUDENT_ONBOARDING_ENABLED=False), \
                self.assertRaises(services.AcademicPeriodUnavailable):
            onboarding.status(actor=self.w.student)
        with override_settings(WORKSPACE_ACADEMIC_PERIODS_ENABLED=False), \
                self.assertRaises(services.AcademicPeriodUnavailable):
            onboarding.status(actor=self.w.student)
        with patch.object(services, "_executor_enabled", return_value=True), \
                self.assertRaises(services.AcademicPeriodUnavailable):
            onboarding.status(actor=self.w.student)
        regular_steps(self.w.student, self.cat)
        body = submission(self.w.student)
        for code in ("clearance", "finance", "academic"):
            with self.subTest(service=code):
                Service.objects.filter(service_code=code).update(is_active=False)
                with self.assertRaises(services.AcademicPeriodUnavailable):
                    onboarding.finalize(actor=self.w.student, **body)
                Service.objects.filter(service_code=code).update(is_active=True)
        self.assertEqual(record_counts(), ZERO)
        import config.settings as base
        for name in (onboarding.ONBOARDING_SETTING, onboarding.FINALIZATION_SETTING, verification.VERIFY_SETTING,
                     "WORKSPACE_HISTORICAL_PARTICIPATION_CORRECTION_ENABLED", "WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED"):
            self.assertIs(getattr(base, name), False, name)

    def test_permission_revoked_during_finalization_refuses_and_rolls_back(self):
        regular_steps(self.w.student, self.cat)
        body = submission(self.w.student)
        real = onboarding.lock_and_authorize_student

        def revoke_then_lock(actor, code, gate):
            self.w.deny(self.w.student, WRITE)  # eligibility changes between the pre-check and the locks
            return real(actor, code, gate)
        with patch.object(onboarding, "lock_and_authorize_student", side_effect=revoke_then_lock), \
                self.assertRaises(services.AcademicPeriodDenied):
            onboarding.finalize(actor=self.w.student, **body)
        self.assertEqual(record_counts(), ZERO)

    def test_objects_are_always_the_actors_own(self):
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        self.assertEqual(onboarding.status(actor=self.w.student2)["state"], "onboarding")
        with self.assertRaises(onboarding.OnboardingRequired):
            onboarding.my_semester(actor=self.w.student2)
        self.assertEqual(onboarding.my_history(actor=self.w.student2), {"results": []})
        self.assertEqual(len(onboarding.my_history(actor=self.w.student)["results"]), 1)
