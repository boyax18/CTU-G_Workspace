"""MT-01 Enrollment Verification: the Student's own finalized enrollment records by School Year.

Run: python manage.py test apps.academic.test_enrollment_history --settings=config.test_settings --noinput
Disposable MySQL only (IsolatedMySQLRunner); synthetic accounts and records created through the real
services (school years, Instructor Subject Assignments, fee approval, activation, the four steps and the
atomic finalization). Covers the server-side boundary (the School Year history is refused until the Active
semester's Enrollment Verification is finalized and is readable while no semester is Active), historical
integrity (per-semester classification, year level and Class Section; the instructor recorded at
finalization survives a later reassignment), reactivation without duplicate verification, own-records-only
isolation and the constant query count.
"""

from django.core.cache import cache
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.accounts.active_role_context import SESSION_ROLE_KEY
from apps.clearance.models import ClearanceRequirement, SemesterClearance
from apps.finance.models import FeeObligation

from . import configuration as cfg
from . import dependencies, onboarding, student_gate, teaching
from . import student_api as st
from .models import ParticipationSubject, Semester, SemesterParticipation, Subject, SubjectOffering
from .test_student_onboarding import (
    ONBOARD, OnboardingBase, finalize, irregular_steps, open_semester, record_counts, regular_steps, submission,
)
from .test_wf1101_http import ROLE_CONTEXT, signed_in
from .test_wf1101_lifecycle import deactivate, reactivate

ON = "/api/v1/academic/onboarding/"
HISTORY = ON + "my-enrollments/"
ENROLLMENT_KEYS = {"participation_id", "status", "verification_basis", "source", "semester", "student_type", "course",
                   "year_level", "section", "subjects", "subject_count", "units"}
SUBJECT_KEYS = {"subject_id", "mis_code", "code", "title", "units", "section", "instructor"}


def clear(student, semester_id):
    """TEST ONLY: mark a clearance Cleared directly (no signing workflow exists yet), as EligibilityTests does."""
    clearance = SemesterClearance.objects.get(student=student, semester_id=semester_id)
    ClearanceRequirement.objects.filter(clearance=clearance).update(status="Signed", signed_at=timezone.now())
    SemesterClearance.objects.filter(pk=clearance.pk).update(status="Cleared", cleared_at=timezone.now())


@override_settings(**ONBOARD)
class EnrollmentHistoryTests(OnboardingBase):
    def setUp(self):
        cache.clear()

    def history(self, client, status=200):
        reply = client.get(HISTORY)
        self.assertEqual(reply.status_code, status, reply.content)
        return reply.json()

    def test_route_is_classified_and_never_semester_dependent(self):
        self.assertEqual(student_gate.route_class("academic-onboarding-my-enrollments"), student_gate.ENROLLMENT_HISTORY)
        self.assertIn(student_gate.ENROLLMENT_HISTORY, student_gate.CLASSES)
        self.assertNotEqual(student_gate.route_class("academic-onboarding-my-enrollments"), student_gate.SEMESTER_DEPENDENT)

    def test_hidden_until_finalized_then_one_school_year_with_both_semesters(self):
        first = open_semester(self.w, self.cat)["semester_id"]
        client = signed_in(self.w.student)
        refused = self.history(client, 409)["error"]
        self.assertEqual((refused["code"], refused["state"], refused["route"]), ("onboarding_required", "onboarding", "onboarding"))
        self.assertEqual(refused["message"], "Complete Enrollment Verification first.")
        version = regular_steps(self.w.student, self.cat)
        self.history(client, 409)  # a saved Step 4 is not a finalized Enrollment Verification
        finalize(self.w.student, version)
        body = self.history(client)
        year = Semester.objects.select_related("school_year").get(pk=first).school_year
        self.assertEqual(body["current_school_year_id"], year.pk)
        self.assertEqual([(y["school_year_id"], y["label"], y["start_year"]) for y in body["school_years"]],
                         [(year.pk, "2026–2027", 2026)])
        terms = body["school_years"][0]["semesters"]
        self.assertEqual([(t["term"], t["label"]) for t in terms], [(1, "First semester"), (2, "Second semester")])
        self.assertIsNone(terms[1]["enrollment"])  # not enrolled: never a placeholder record
        enrollment = terms[0]["enrollment"]
        self.assertEqual(set(enrollment), ENROLLMENT_KEYS)
        participation = SemesterParticipation.objects.get(student=self.w.student, semester_id=first)
        self.assertEqual((enrollment["participation_id"], enrollment["status"], enrollment["verification_basis"],
                          enrollment["student_type"], enrollment["course"]["code"], enrollment["year_level"],
                          enrollment["section"]["name"], enrollment["semester"]["label"]),
                         (participation.pk, "Verified", "student_confirmed", "Regular", "BSIT", 1, "BSIT - 1A",
                          "First semester"))
        self.assertEqual(enrollment["subject_count"], 2)
        self.assertEqual(enrollment["units"], {"total": "6.0", "unknown_count": 0})  # AC-V06 decimal total
        self.assertEqual([set(s) for s in enrollment["subjects"]], [SUBJECT_KEYS, SUBJECT_KEYS])
        self.assertEqual([(s["code"], s["mis_code"], s["units"], s["section"]) for s in enrollment["subjects"]],
                         [("IT 101", "026112", "3.0", "BSIT - 1A"), ("MATH 101", "026111", "3.0", "BSIT - 1A")])
        self.assertEqual({s["instructor"] for s in enrollment["subjects"]}, {None})  # no profile name: never invented

    def test_history_by_school_year_keeps_each_semesters_own_values_and_recorded_instructor(self):
        y25s1 = open_semester(self.w, self.cat, 2025, 1)["semester_id"]
        regular_steps(self.w.student, self.cat)  # year 1, Regular, BSIT - 1A
        finalize(self.w.student)
        clear(self.w.student, y25s1)
        y25s2 = open_semester(self.w, self.cat, 2025, 2)["semester_id"]  # activation closes 2025 First semester
        offering = SubjectOffering.objects.get(semester_id=y25s2, section_id=self.cat["sections"]["1-B"])
        irregular_steps(self.w.student, self.cat, [offering.pk])  # Irregular, no Class Section of their own
        finalize(self.w.student)
        clear(self.w.student, y25s2)
        y26s1 = open_semester(self.w, self.cat, 2026, 1)["semester_id"]
        client = signed_in(self.w.student)
        self.history(client, 409)  # a newly activated semester needs its own Enrollment Verification
        regular_steps(self.w.student, self.cat, section="2-A", year=2)
        finalize(self.w.student)
        before = ParticipationSubject.objects.get(participation__semester_id=y26s1, participation__student=self.w.student)
        # A later reassignment of the current class (after its requirement is signed) must not rewrite history.
        ClearanceRequirement.objects.filter(offering=before.offering).update(status="Signed", signed_at=timezone.now())
        current = teaching.current_assignment(before.offering)
        teaching.assign_instructor(actor=self.w.admin, offering_id=before.offering_id, instructor_account_id=self.w.instructor2.pk,
                                   expected_assignment_id=current.pk)
        self.assertEqual(teaching.current_assignment(before.offering).instructor_id, self.w.instructor2.pk)
        body = self.history(client)
        self.assertEqual([y["label"] for y in body["school_years"]], ["2025–2026", "2026–2027"])  # ascending, real years only
        self.assertEqual(body["current_school_year_id"], Semester.objects.get(pk=y26s1).school_year_id)
        rows = [(y["label"], t["term"], t["enrollment"] and (t["enrollment"]["student_type"], t["enrollment"]["year_level"],
                 t["enrollment"]["section"] and t["enrollment"]["section"]["name"],
                 [s["section"] for s in t["enrollment"]["subjects"]]))
                for y in body["school_years"] for t in y["semesters"]]
        self.assertEqual(rows, [
            ("2025–2026", 1, ("Regular", 1, "BSIT - 1A", ["BSIT - 1A", "BSIT - 1A"])),
            ("2025–2026", 2, ("Irregular", 1, None, ["BSIT - 1B"])),
            ("2026–2027", 1, ("Regular", 2, "BSIT - 2A", ["BSIT - 2A"])),
            ("2026–2027", 2, None),
        ])
        # MT-05: every enrollment shows the MIS codes of its own classes; a later year's new codes and the
        # instructor replacement leave them unchanged.
        codes = [(y["label"], t["term"], [s["mis_code"] for s in t["enrollment"]["subjects"]])
                 for y in body["school_years"] for t in y["semesters"] if t["enrollment"]]
        self.assertEqual(codes, [("2025–2026", 1, ["025112", "025111"]), ("2025–2026", 2, ["025223"]),
                                 ("2026–2027", 1, ["026134"])])
        self.assertEqual(SubjectOffering.objects.get(pk=before.offering_id).mis_code, "026134")
        self.assertEqual(before.instructor_id, self.w.instructor.pk)  # the instructor recorded at finalization
        self.assertEqual(ParticipationSubject.objects.get(pk=before.pk).instructor_id, self.w.instructor.pk)
        self.assertEqual(SemesterParticipation.objects.filter(student=self.w.student).count(), 3)

    def test_no_active_semester_keeps_completed_history_readable_and_reactivation_needs_no_second_verification(self):
        first = open_semester(self.w, self.cat)["semester_id"]
        regular_steps(self.w.student, self.cat)
        body = submission(self.w.student)
        onboarding.finalize(actor=self.w.student, **body)
        client = signed_in(self.w.student)
        completed = self.history(client)
        counts = record_counts()
        deactivate(self.w.admin, first, source=dependencies.DEFAULT_BUNDLE)
        self.assertEqual(client.get(ON + "status/").json()["state"], "no_active_semester")
        idle = self.history(client)  # read-only access while no semester is Active
        self.assertIsNone(idle["current_school_year_id"])
        enrollment = idle["school_years"][0]["semesters"][0]["enrollment"]
        self.assertEqual(enrollment["semester"]["status"], "Deactivated")  # the period's real current status
        enrollment["semester"]["status"] = "Active"
        self.assertEqual(idle["school_years"], completed["school_years"])  # every enrollment value unchanged
        reactivate(self.w.admin, first, source=dependencies.DEFAULT_BUNDLE)
        status = client.get(ON + "status/").json()
        self.assertEqual((status["state"], status["dashboard_route"]), ("completed", "dashboard"))
        self.assertEqual(self.history(client)["school_years"], completed["school_years"])
        again = onboarding.finalize(actor=self.w.student, **body)  # a repeated confirmation returns the existing records
        self.assertEqual(again["result"]["participation_id"], completed["school_years"][0]["semesters"][0]["enrollment"]["participation_id"])
        self.assertEqual(record_counts(), counts)  # no duplicate participation, clearance or fee obligation
        self.assertEqual(FeeObligation.objects.filter(participation__student=self.w.student).count(), 1)

    def test_recorded_mis_codes_shown_in_history_can_never_be_rewritten(self):
        """MT-05: a finalized record shows its classes' own MIS codes; once a Student record references a class its
        code is fixed (``mis_code_locked``), and a Subject has no MIS code that could rewrite it."""
        semester_id = open_semester(self.w, self.cat)["semester_id"]
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        client = signed_in(self.w.student)
        before = self.history(client)
        offering = SubjectOffering.objects.get(semester_id=semester_id, section_id=self.cat["sections"]["1-A"],
                                               subject_id=self.cat["subjects"]["IT 101"])
        for value in ("099999", "026112-X"):
            with self.subTest(value=value), self.assertRaises(cfg.ConfigurationConflict) as caught:
                teaching.correct_mis_code(actor=self.w.admin, offering_id=offering.pk, mis_code=value,
                                          expected_mis_code=offering.mis_code)
            self.assertEqual(caught.exception.reason, "mis_code_locked")
        subject = Subject.objects.get(pk=self.cat["subjects"]["IT 101"])
        with self.assertRaises(TypeError):  # the Subject service has no MIS code parameter any more
            cfg.update_subject(actor=self.w.admin, subject_id=subject.pk, mis_code="099999",
                               expected_version=subject.version)
        after = self.history(client)
        self.assertEqual(after, before)
        codes = [s["mis_code"] for s in after["school_years"][0]["semesters"][0]["enrollment"]["subjects"]]
        self.assertEqual(codes, ["026112", "026111"])
        self.assertEqual(SubjectOffering.objects.get(pk=offering.pk).mis_code, "026112")
        self.assertIsNone(Subject.objects.get(pk=subject.pk).mis_code)  # the legacy Subject column is never written

    def test_no_active_semester_without_any_enrollment_is_an_empty_history(self):
        client = signed_in(self.w.student)
        body = self.history(client)
        self.assertEqual(body, {"current_school_year_id": None, "school_years": []})

    def test_closed_previous_semester_with_uncleared_clearance_keeps_the_history_hidden(self):
        open_semester(self.w, self.cat)
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        open_semester(self.w, self.cat, 2026, 2)
        client = signed_in(self.w.student)
        refused = self.history(client, 409)["error"]
        self.assertEqual((refused["state"], refused["route"]), ("clearance_required", "clearance_required"))

    def test_students_read_only_their_own_records_and_no_identifier_is_accepted(self):
        open_semester(self.w, self.cat)
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        regular_steps(self.w.student2, self.cat, section="1-B")
        finalize(self.w.student2)
        own = self.history(signed_in(self.w.student2))
        ids = {t["enrollment"]["participation_id"] for y in own["school_years"] for t in y["semesters"] if t["enrollment"]}
        self.assertEqual(ids, set(SemesterParticipation.objects.filter(student=self.w.student2).values_list("pk", flat=True)))
        other = SemesterParticipation.objects.get(student=self.w.student).pk
        self.assertNotIn(other, ids)
        reply = signed_in(self.w.student2).get(HISTORY, {"student_account_id": self.w.student.pk})
        self.assertEqual(reply.status_code, 400)  # a student identifier is never accepted
        self.assertEqual(st.MyEnrollmentsView.http_method_names, ["get", "head", "options"])  # read only

    def test_other_contexts_switches_and_non_students_are_refused(self):
        open_semester(self.w, self.cat)
        self.assertEqual(signed_in(self.w.admin).get(HISTORY).status_code, 403)
        self.assertEqual(signed_in(self.w.instructor).get(HISTORY).status_code, 403)
        dual = self.w.account("MT01-DUAL", "Student", "Admin")
        with override_settings(**ROLE_CONTEXT):
            client = signed_in(dual)
            session = client.session
            session[SESSION_ROLE_KEY] = self.w.roles["Admin"].pk
            session.save()
            refused = client.get(HISTORY)
            self.assertEqual((refused.status_code, refused.json()["error"]["reason"]), (403, "student_context_required"))
        with override_settings(WORKSPACE_STUDENT_ONBOARDING_ENABLED=False):
            self.assertEqual(signed_in(self.w.student).get(HISTORY).status_code, 503)
        self.w.deny(self.w.student, onboarding.READ_CODE)
        self.assertEqual(signed_in(self.w.student).get(HISTORY).status_code, 403)  # account Deny wins

    def test_query_count_does_not_grow_with_the_number_of_semesters(self):
        y25s1 = open_semester(self.w, self.cat, 2025, 1)["semester_id"]
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        with CaptureQueriesContext(connection) as one:
            onboarding.my_enrollments(actor=self.w.student)
        clear(self.w.student, y25s1)
        y25s2 = open_semester(self.w, self.cat, 2025, 2)["semester_id"]
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        clear(self.w.student, y25s2)
        open_semester(self.w, self.cat, 2026, 1)
        regular_steps(self.w.student, self.cat, section="2-A", year=2)
        finalize(self.w.student)
        with CaptureQueriesContext(connection) as three:
            body = onboarding.my_enrollments(actor=self.w.student)
        self.assertEqual(sum(1 for y in body["school_years"] for t in y["semesters"] if t["enrollment"]), 3)
        self.assertEqual(len(three.captured_queries), len(one.captured_queries))  # no per-semester or per-subject query
