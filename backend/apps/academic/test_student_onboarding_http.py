"""WF-05.05 / WF-11 HTTP contract and the integrated isolated end-to-end scenario through config.urls.

Run: python manage.py test apps.academic.test_student_onboarding_http --settings=config.test_settings --noinput
Disposable MySQL only; synthetic data. Every request goes through the real routes, session, CSRF and HDAC.
"""

from django.core.cache import cache
from django.test import TestCase, override_settings

from apps.accounts.active_role_context import SESSION_ROLE_KEY
from apps.clearance.models import ClearanceRequirement, SemesterClearance
from apps.finance.models import FeeObligation

from .instructor_access import ASSIGNMENTS_CODE, STUDENTS_CODE
from .models import EnrollmentEvidence, SemesterOnboarding, SemesterParticipation
from .test_student_onboarding import (
    ONBOARD, OnboardingBase, OnboardingWorld, approve_fee, build_catalogue, open_semester, record, record_counts, ZERO,
)
from .test_wf1101_http import ROLE_CONTEXT, TOKEN, post, signed_in

ON = "/api/v1/academic/onboarding/"
VER = "/api/v1/academic/verification/"
CFG = "/api/v1/academic/config/"
TEACH = "/api/v1/academic/teaching/"
ROOT = "/api/v1/academic/"
FULL = dict(ONBOARD, WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED=True)


def ok(test, reply, status=200):
    test.assertEqual(reply.status_code, status, reply.content)
    return reply.json()


def regular_over_http(test, client, cat, section="1-A", year=1):
    state = ok(test, post(client, ON + "type/", {"student_type": "Regular"}))
    state = ok(test, post(client, ON + "academic-info/", {"course_id": cat["courses"]["BSIT"], "year_level": year,
                                                          "section_id": cat["sections"][section],
                                                          "expected_version": state["onboarding"]["version"]}))
    options = ok(test, client.get(ON + "subject-options/"))
    test.assertTrue(options["complete"], options)
    state = ok(test, post(client, ON + "subjects/", {"offering_ids": [o["offering_id"] for o in options["options"]],
                                                     "expected_version": state["onboarding"]["version"]}))
    test.assertEqual(state["onboarding"]["next_step"], 4)
    return ok(test, client.get(ON + "review/"))


def confirm(client, review, **overrides):
    return post(client, ON + "finalize/", {"expected_version": review["onboarding"]["version"],
                                           "expected_fee_revision_id": review["fee"]["revision_id"],
                                           "expected_semester_id": review["semester"]["semester_id"],
                                           "expected_offering_ids": review["expected_offering_ids"],
                                           "confirmed": True, **overrides})


@override_settings(**ONBOARD)
class OnboardingHTTPTests(OnboardingBase):
    def setUp(self):
        cache.clear()
        self.sem = open_semester(self.w, self.cat)["semester_id"]
        self.student = signed_in(self.w.student)

    def test_gates_session_csrf_and_strict_bodies(self):
        with override_settings(WORKSPACE_STUDENT_ONBOARDING_ENABLED=False):
            reply = self.student.get(ON + "status/")
            self.assertEqual((reply.status_code, reply.json()["error"]["code"]), (503, "student_onboarding_unavailable"))
        with override_settings(WORKSPACE_ENROLLMENT_VERIFICATION_ENABLED=False):
            self.assertEqual(signed_in(self.w.admin).get(VER + "students/").status_code, 503)
        anonymous = signed_in(self.w.student)
        anonymous.logout()
        self.assertEqual(anonymous.get(ON + "status/").status_code, 401)
        reply = self.student.get(ON + "status/")
        self.assertEqual((reply.status_code, reply.json()["state"]), (200, "onboarding"))
        self.assertIn("no-store", reply["Cache-Control"])
        missing_csrf = post(self.student, ON + "type/", {"student_type": "Regular"}, csrf=False)
        self.assertEqual((missing_csrf.status_code, missing_csrf.json()["error"]["code"]), (403, "csrf_failed"))
        for body in ({"student_type": "Regular", "student_account_id": self.w.student2.pk}, {}, ["Regular"]):
            with self.subTest(body=body):
                self.assertEqual(post(self.student, ON + "type/", body).status_code, 400)
        bad = post(self.student, ON + "type/", {"student_type": "regular"})
        self.assertEqual(bad.json()["error"]["fields"], {"student_type": ["Choose Regular or Irregular."]})
        self.assertEqual(self.student.get(ON + "subject-options/", {"course_id": "1"}).status_code, 400)  # retired query
        self.assertEqual(self.student.get(ON + "course/").status_code, 404)  # the old Step 3 route is gone
        self.assertEqual(self.student.delete(ON + "status/", HTTP_X_CSRFTOKEN=TOKEN).status_code, 405)
        self.assertEqual(SemesterOnboarding.objects.count(), 0)

    def test_backend_dashboard_gate_and_error_mapping(self):
        reply = self.student.get(ON + "my-semester/")
        self.assertEqual((reply.status_code, reply.json()["error"]["code"], reply.json()["error"]["state"]),
                         (409, "onboarding_required", "onboarding"))
        self.assertEqual(self.student.get(ON + "my-history/").json(), {"results": []})
        reply = self.student.get(ON + "review/")
        self.assertEqual((reply.status_code, reply.json()["error"]["reason"]), (409, "type_required"))
        reply = signed_in(self.w.instructor).get(ON + "status/")
        self.assertEqual((reply.status_code, reply.json()["error"]["code"]), (403, "access_denied"))

    def test_self_confirmed_submission_completes_over_http_without_any_verification(self):
        review = regular_over_http(self, self.student, self.cat)
        self.assertEqual((review["verification_basis"], review["can_confirm"], review["subject_count"]),
                         ("student_confirmed", True, 2))
        missing = confirm(self.student, review, confirmed=False)
        self.assertEqual(missing.json()["error"]["reason"], "confirmation_required")
        done = ok(self, confirm(self.student, review))
        self.assertEqual((done["outcome"], done["dashboard_route"], done["result"]["verification_basis"]),
                         ("completed", "dashboard", "student_confirmed"))
        self.assertFalse(EnrollmentEvidence.objects.exists())
        mine = ok(self, self.student.get(ON + "my-semester/"))
        self.assertEqual((mine["result"]["fee"]["amount"], mine["result"]["clearance"]["status"],
                          [s["mis_code"] is not None for s in mine["result"]["subjects"]]), ("1500.00", "Uncleared", [True, True]))
        again = ok(self, confirm(self.student, review))  # idempotent retry
        self.assertEqual(again["result"]["participation_id"], done["result"]["participation_id"])
        admin = signed_in(self.w.admin)
        record_view = ok(self, admin.get(f"{VER}students/{self.w.student.pk}/"))
        self.assertEqual((record_view["periods"][0]["clearance_status"],
                          record_view["periods"][0]["participation"]["verification_basis"]), ("Uncleared", "student_confirmed"))

    def test_conflicts_map_to_messages(self):
        steps = ok(self, post(self.student, ON + "type/", {"student_type": "Regular"}))
        reply = post(self.student, ON + "academic-info/", {"course_id": self.cat["courses"]["BSIT"], "year_level": 1,
                                                            "expected_version": steps["onboarding"]["version"]})
        self.assertEqual((reply.status_code, reply.json()["error"]["reason"], reply.json()["error"]["message"]),
                         (409, "section_required", "Regular students must choose their section."))
        reply = post(self.student, ON + "subjects/", {"offering_ids": [999_999],
                                                       "expected_version": steps["onboarding"]["version"]})
        self.assertEqual((reply.status_code, reply.json()["error"]["code"], reply.json()["error"]["reason"]),
                         (409, "onboarding_conflict", "academic_info_required"))
        body = {"expected_version": 1, "expected_fee_revision_id": 1, "expected_semester_id": 1,
                "expected_offering_ids": [1], "confirmed": True}
        self.assertEqual(post(self.student, ON + "finalize/", {k: v for k, v in body.items()
                                                                if k != "expected_offering_ids"}).status_code, 400)
        with override_settings(WORKSPACE_STUDENT_ONBOARDING_FINALIZATION_ENABLED=False):
            reply = post(self.student, ON + "finalize/", body)
            self.assertEqual((reply.status_code, reply.json()["error"]["code"]), (503, "feature_disabled"))


@override_settings(**ONBOARD)
class OnboardingRoleContextHTTPTests(OnboardingBase):
    def setUp(self):
        cache.clear()
        open_semester(self.w, self.cat)
        self.dual = self.w.account("WF0505-HDUAL", "Student", "Treasurer")

    def client_for(self, role_name):
        client = signed_in(self.dual)
        session = client.session
        session[SESSION_ROLE_KEY] = self.w.roles[role_name].pk
        session.save()
        return client

    @override_settings(**ROLE_CONTEXT)
    def test_treasurer_context_of_the_same_account_cannot_reach_student_onboarding(self):
        treasurer = self.client_for("Treasurer")
        for reply in (treasurer.get(ON + "status/"), post(treasurer, ON + "type/", {"student_type": "Regular"})):
            self.assertEqual((reply.status_code, reply.json()["error"]["reason"]), (403, "student_context_required"))
        student = self.client_for("Student")
        self.assertEqual(student.get(ON + "status/").json()["state"], "onboarding")
        self.assertEqual(post(student, ON + "type/", {"student_type": "Regular"}).status_code, 200)
        self.assertEqual(SemesterOnboarding.objects.get().student_id, self.dual.pk)


@override_settings(**FULL)
class IntegratedEndToEndTests(TestCase):
    """§33: School Admin configures everything over HTTP; a Regular and an Irregular Student onboard; an
    Instructor sees only their own offerings and students; School Admin reads the created records."""

    def test_full_academic_configuration_and_semester_onboarding(self):
        cache.clear()
        w = OnboardingWorld()
        w.grant_admin_fee()
        w._perm(w.clearance, ASSIGNMENTS_CODE, "Instructor")  # pinned v2.0 Instructor defaults
        w._perm(w.clearance, STUDENTS_CODE, "Instructor")
        irregular = w.account("WF0505-IRR1", "Student")
        admin = signed_in(w.admin)
        # School Admin: course, lecture-only / laboratory-only / no-unit subjects.
        course = ok(self, post(admin, CFG + "courses/", {"code": "BSIT", "name": "Bachelor of Science in Information Technology"}), 201)
        subjects = {}
        for code, lec, lab in (("CC 101", "3", None), ("CC 102", "3", None), ("CC 102L", None, "1"), ("GE 01", "3", None),
                               ("NSTP 1", None, None), ("CC 103", "3", None)):
            body = {"code": code, "title": f"{code} description", "lecture_units": lec, "lab_units": lab}
            subjects[code] = ok(self, post(admin, CFG + "subjects/", body), 201)["subject_id"]
        both = post(admin, CFG + "subjects/", {"code": "CC 199", "title": "Both", "lecture_units": "3", "lab_units": "1"})
        self.assertEqual((both.status_code, both.json()["error"]["fields"]["lab_units"]),
                         (400, ["Choose lecture units or laboratory units, not both."]))
        # Sections BSIT - 1A and 1B; one reusable curriculum created directly from 1A.
        sections = {letter: ok(self, post(admin, CFG + "sections/", {"course_id": course["course_id"], "year_level": 1,
                                                                     "section_letter": letter}), 201)
                    for letter in ("A", "B")}
        self.assertEqual([s["name"] for s in sections.values()], ["BSIT - 1A", "BSIT - 1B"])
        first = [subjects[c] for c in ("CC 101", "CC 102", "CC 102L", "GE 01", "NSTP 1")]
        curriculum = ok(self, post(admin, CFG + "curricula/", {"section_id": sections["A"]["section_id"],
                                                               "label": "BSIT Curriculum 2026", "first_term_subject_ids": first,
                                                               "second_term_subject_ids": [subjects["CC 103"]]}), 201)
        self.assertEqual((curriculum["status"], curriculum["first_count"], len(curriculum["applicable_sections"])),
                         ("Published", 5, 2))
        # School year, dates, and offerings generated with distinct MIS codes for both sections.
        year = ok(self, post(admin, ROOT + "school-years/", {"start_year": 2026}), 201)
        sem = year["semesters"][0]["semester_id"]
        ok(self, post(admin, f"{ROOT}semesters/{sem}/dates/", {"start_date": "2026-08-10", "end_date": "2026-12-18",
                                                               "expected_version": 1}))
        mis = iter(range(10021, 10100))
        for letter in ("A", "B"):
            preview = ok(self, admin.get(CFG + "offerings/preview/", {"semester_id": sem, "section_id": sections[letter]["section_id"],
                                                                     "curriculum_id": curriculum["curriculum_id"]}))
            rows = [{"curriculum_subject_id": r["curriculum_subject_id"], "mis_code": f"{next(mis):05d}"} for r in preview["rows"]]
            generated = ok(self, post(admin, CFG + "offerings/generate/", {"semester_id": sem,
                                                                          "section_id": sections[letter]["section_id"],
                                                                          "curriculum_id": curriculum["curriculum_id"],
                                                                          "rows": rows}))
            self.assertEqual(generated["created"], 5)
        listing = ok(self, admin.get(CFG + "offerings/", {"semester_id": sem}))
        self.assertEqual(listing["counts"], {"total": 10, "assigned": 0, "unassigned": 10})
        by_section = {}
        for o in listing["results"]:
            by_section.setdefault(o["section"]["name"], []).append(o["offering_id"])
        # Bulk assignment: Instructor A teaches all of 1A, Instructor B all of 1B.
        for teacher, name in ((w.instructor, "BSIT - 1A"), (w.instructor2, "BSIT - 1B")):
            assigned = ok(self, post(admin, CFG + "assignments/", {"instructor_account_id": teacher.pk, "semester_id": sem,
                                                                   "offering_ids": by_section[name]}), 201)
            self.assertEqual(assigned["assigned"], 5)
        workloads = ok(self, admin.get(CFG + "assignments/", {"semester_id": sem}))["results"]
        self.assertEqual({r["ctug_id"]: (r["offering_count"], r["subject_count"]) for r in workloads if r["offering_count"]},
                         {"WF1101-INST1": (5, 5), "WF1101-INST2": (5, 5)})
        # Semester fee approved and the semester activated through the protected lifecycle.
        from apps.finance import fees
        fees.save_draft(actor=w.admin, semester_id=sem, amount="1500.00", expected_draft_version=None)
        approve_fee(w, sem)
        preview = ok(self, admin.get(f"{ROOT}semesters/{sem}/activation/"))
        self.assertEqual(preview["blockers"], [])
        ok(self, post(admin, f"{ROOT}semesters/{sem}/activation/", {"confirmed": True, "expected_version": preview["semester"]["version"],
                                                                   "expected_active_semester_id": None,
                                                                   "acknowledged_warnings": preview["warnings"]}))
        self.assertEqual(record_counts(), ZERO)
        # Regular Student: the full prescribed plan of 1A, immediate completion, dashboard unlocked.
        student = signed_in(w.student)
        self.assertEqual(ok(self, student.get(ON + "status/"))["dashboard_route"], "onboarding")
        cat = {"courses": {"BSIT": course["course_id"]}, "sections": {"1-A": sections["A"]["section_id"]}}
        review = regular_over_http(self, student, cat)
        self.assertEqual((review["subject_count"], review["units"]["unknown_count"], review["fee"]["amount"]), (5, 1, "1500.00"))
        done = ok(self, confirm(student, review))
        self.assertEqual((done["outcome"], len(done["result"]["subjects"])), ("completed", 5))
        self.assertEqual(ok(self, student.get(ON + "status/"))["dashboard_route"], "dashboard")
        # Irregular Student: offerings from both sections; one replaced before submission.
        other = signed_in(irregular)
        state = ok(self, post(other, ON + "type/", {"student_type": "Irregular"}))
        state = ok(self, post(other, ON + "academic-info/", {"course_id": course["course_id"], "year_level": 1,
                                                             "expected_version": state["onboarding"]["version"]}))
        options = ok(self, other.get(ON + "subject-options/", {"q": "CC 10"}))["options"]
        pick = {(o["subject"]["code"], o["section"]["name"]): o["offering_id"] for o in options}
        chosen = [pick[("CC 101", "BSIT - 1A")], pick[("CC 102", "BSIT - 1B")], pick[("CC 102L", "BSIT - 1A")]]
        state = ok(self, post(other, ON + "subjects/", {"offering_ids": chosen, "expected_version": state["onboarding"]["version"]}))
        chosen[2] = pick[("CC 102L", "BSIT - 1B")]  # replace one selection
        state = ok(self, post(other, ON + "subjects/", {"offering_ids": chosen, "expected_version": state["onboarding"]["version"]}))
        review = ok(self, other.get(ON + "review/"))
        self.assertEqual(sorted(s["section"]["name"] for s in review["onboarding"]["subjects"]),
                         ["BSIT - 1A", "BSIT - 1B", "BSIT - 1B"])
        self.assertEqual(ok(self, confirm(other, review))["outcome"], "completed")
        self.assertEqual(record_counts(), {"participations": 2, "subjects": 8, "clearances": 2, "requirements": 12,
                                           "obligations": 2})
        # Instructor A: only their own offerings and the students enrolled in them.
        teacher = signed_in(w.instructor)
        mine = ok(self, teacher.get(TEACH + "my-offerings/"))["results"]
        self.assertEqual(sorted(o["section"]["name"] for o in mine), ["BSIT - 1A"] * 5)
        cc101 = next(o for o in mine if o["subject"]["code"] == "CC 101")
        roster = ok(self, teacher.get(f"{TEACH}my-offerings/{cc101['offering_id']}/students/"))
        self.assertEqual(sorted((s["ctug_id"], s["requirement"]["status"], s["requirement"]["signatory_is_you"])
                                for s in roster["students"]),
                         [("WF0505-IRR1", "Pending", True), ("WF0505-STU1", "Pending", True)])
        foreign = by_section["BSIT - 1B"][0]
        self.assertEqual(teacher.get(f"{TEACH}my-offerings/{foreign}/students/").status_code, 404)  # not theirs
        self.assertEqual(signed_in(w.student).get(TEACH + "my-offerings/").status_code, 403)
        # School Admin reads the created clearance and fee records through the existing verification view.
        view = ok(self, signed_in(w.admin).get(f"{VER}students/{irregular.pk}/"))
        self.assertEqual((view["periods"][0]["clearance_status"], view["periods"][0]["fee"]["status"]), ("Uncleared", "Unpaid"))
        self.assertEqual((SemesterClearance.objects.count(), FeeObligation.objects.filter(status="Unpaid").count(),
                          ClearanceRequirement.objects.filter(kind="treasurer_fee").count()), (2, 2, 2))
        self.assertEqual(SemesterParticipation.objects.filter(verification_basis="student_confirmed").count(), 2)
        # Treasurer: no obligation-reading route exists yet (later WF-07 slices); access stays refused.
        self.assertEqual(signed_in(w.treasurer).get(TEACH + "my-offerings/").status_code, 403)
        self.assertTrue(TOKEN)
