"""Academic Configuration HTTP contract through the real config.urls (AC-V03/AC-V05 revised workflow).

Run: python manage.py test apps.academic.test_academic_configuration_http --settings=config.test_settings --noinput
"""

from django.core.cache import cache
from django.test import Client, TestCase, override_settings

from apps.access_control.management.commands import init_registration_review_metadata_local_dev as p1
from apps.access_control.models import AccountPermission, AccountRole, RolePermission
from apps.access_control.services import get_effective_permissions
from apps.accounts.models import UserProfile

from . import configuration as cfg
from . import services
from .models import AcademicConfigurationAuditLog, Course, Section, Subject, SubjectOffering, TeachingAssignment
from .test_academic_configuration import CONFIG, ConfigWorld
from .test_wf1101_http import TOKEN, post, signed_in

ROOT = "/api/v1/academic/config/"
ASSIGN_BODY = {"instructor_account_id": 1, "school_year_id": 1, "semester_id": 1, "section_id": 1,
               "subjects": [{"subject_id": 1, "mis_code": "A1"}]}


@override_settings(**CONFIG)
class ConfigurationHTTPTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = ConfigWorld()

    def setUp(self):
        cache.clear()
        self.client = signed_in(self.w.admin)

    def ok(self, reply, status=200):
        self.assertEqual(reply.status_code, status, reply.content)
        self.assertIn("no-store", reply["Cache-Control"])
        return reply.json()

    def test_end_to_end_direct_instructor_subject_assignments(self):
        """AC-V03/AC-V05/MT-05: Subjects -> Class Section -> Curriculum -> assign SUBJECTS directly, each with the
        MIS code of its class. No offering is created by hand; the class records are created by the assignment."""
        course = self.ok(post(self.client, ROOT + "courses/", {"code": "bsit", "name": "Information Technology"}), 201)
        lecture = self.ok(post(self.client, ROOT + "subjects/", {"code": "CC 102", "title": "Computer Programming 1",
                                                                 "units": "3"}), 201)
        lab = self.ok(post(self.client, ROOT + "subjects/", {"code": "CC 102L", "title": "Computer Programming 1 Laboratory",
                                                             "units": "1"}), 201)
        other = self.ok(post(self.client, ROOT + "subjects/", {"code": "GE 1", "title": "Not in the curriculum"}), 201)
        self.assertNotIn("mis_code", lecture)
        self.assertEqual((lecture["units"], lab["units"]), ("3.0", "1.0"))
        self.assertNotIn("lecture_units", lecture)
        self.assertNotIn("classification", lecture)
        partial = self.ok(post(self.client, f"{ROOT}subjects/{lab['subject_id']}/",
                               {"title": "Programming 1 Laboratory", "expected_version": 1}))  # partial update
        self.assertEqual((partial["title"], partial["units"]), ("Programming 1 Laboratory", "1.0"))
        retired = post(self.client, f"{ROOT}subjects/{lab['subject_id']}/", {"lecture_units": "2", "expected_version": 2})
        self.assertEqual(retired.status_code, 400)  # AC-V06: the retired fields are refused
        precise = post(self.client, f"{ROOT}subjects/{lab['subject_id']}/", {"units": "2.55", "expected_version": 2})
        self.assertEqual((precise.status_code, precise.json()["error"]["fields"]["units"]),
                         (400, ["Use at most one decimal place, for example 1.5."]))
        large = post(self.client, f"{ROOT}subjects/{lab['subject_id']}/", {"units": "30.5", "expected_version": 2})
        self.assertEqual(large.json()["error"]["fields"]["units"], ["Enter a value from 0 to 30."])
        section = self.ok(post(self.client, ROOT + "sections/", {"course_id": course["course_id"], "year_level": 1,
                                                                 "section_letter": "A"}), 201)
        section_b = self.ok(post(self.client, ROOT + "sections/", {"course_id": course["course_id"], "year_level": 1,
                                                                   "section_letter": "B"}), 201)
        self.assertEqual(section["name"], "BSIT - 1A")
        cur = self.ok(post(self.client, ROOT + "curricula/", {
            "section_id": section["section_id"], "label": "BSIT Curriculum 2026",
            "first_term_subject_ids": [lecture["subject_id"], lab["subject_id"]],
            "second_term_subject_ids": [lecture["subject_id"]]}), 201)  # AC-R02: both semesters
        self.assertEqual((cur["status"], cur["first_count"], cur["year_level"]), ("Published", 2, 1))
        detail = self.ok(self.client.get(f"{ROOT}curricula/{cur['curriculum_id']}/"))
        self.assertEqual(detail["features"], {"curriculum_writes": True, "teaching_assignments": True})
        year = services.create_school_year(actor=self.w.admin, start_year=2026)
        first = year["semesters"][0]["semester_id"]

        found = self.ok(self.client.get(ROOT + "assignments/sections/", {"q": "BSIT - 1A"}))["results"]
        self.assertEqual([s["section_id"] for s in found], [section["section_id"]])
        options = self.ok(self.client.get(ROOT + "assignments/subject-options/",
                                          {"semester_id": first, "section_id": section["section_id"]}))
        self.assertEqual((options["curriculum"]["label"], options["blocker"]), ("BSIT Curriculum 2026", None))
        self.assertEqual([(o["mis_code"], o["code"], o["title"], o["state"]) for o in options["results"]],
                         [(None, "CC 102", "Computer Programming 1", "available"),  # no class yet: code entered below
                          (None, "CC 102L", "Programming 1 Laboratory", "available")])
        searches = [("010022", []), ("cc 102", ["CC 102", "CC 102L"]), ("laboratory", ["CC 102L"])]
        for q, codes in searches:
            searched = self.ok(self.client.get(ROOT + "assignments/subject-options/",
                                               {"semester_id": first, "section_id": section["section_id"], "q": q}))
            self.assertEqual([o["code"] for o in searched["results"]], codes, q)
        instructors = self.ok(self.client.get(ROOT + "instructors/", {"q": "INST1", "semester_id": first}))["results"]
        self.assertEqual(set(instructors[0]), {"account_id", "ctug_id", "full_name", "workload"})  # minimized
        body = {"instructor_account_id": instructors[0]["account_id"], "school_year_id": year["school_year_id"],
                "semester_id": first, "section_id": section["section_id"]}
        item = lambda subject, code: {"subject_id": subject["subject_id"], "mis_code": code}  # noqa: E731
        bad = post(self.client, ROOT + "assignments/", {**body, "subjects": [item(lecture, "010021"), item(other, "010099")]})
        self.assertEqual((bad.status_code, bad.json()["error"]["reason"], bad.json()["error"]["details"]),
                         (409, "not_in_curriculum", ["GE 1"]))
        self.assertEqual((SubjectOffering.objects.count(), TeachingAssignment.objects.count()), (0, 0))  # nothing partial
        old_contract = post(self.client, ROOT + "assignments/", {"instructor_account_id": 1, "semester_id": first,
                                                                 "offering_ids": [1]})
        self.assertEqual(old_contract.status_code, 400)  # Offering IDs are no longer accepted
        missing = post(self.client, ROOT + "assignments/", {**body, "subjects": [item(lecture, "010021"), item(lab, None)]})
        self.assertEqual((missing.status_code, missing.json()["error"]["reason"], missing.json()["error"]["details"],
                          missing.json()["error"]["message"]),
                         (409, "mis_code_missing", ["CC 102L"], "Enter the MIS code of each new class."))
        twice = post(self.client, ROOT + "assignments/", {**body, "subjects": [item(lecture, "GT61"), item(lab, "gt61")]})
        self.assertEqual((twice.status_code, twice.json()["error"]["reason"]), (409, "mis_code_exists"))
        assigned = self.ok(post(self.client, ROOT + "assignments/",
                                {**body, "subjects": [item(lecture, "010021"), item(lab, "010022")]}), 201)
        self.assertEqual((assigned["assigned"], [o["mis_code"] for o in assigned["results"]]), (2, ["010021", "010022"]))
        self.assertEqual(list(SubjectOffering.objects.order_by("mis_code").values_list("mis_code", flat=True)),
                         ["010021", "010022"])  # MT-05: stored on the class records
        taken = post(self.client, ROOT + "assignments/", {**body, "instructor_account_id": self.w.instructor2.pk,
                                                          "section_id": section_b["section_id"],
                                                          "subjects": [item(lecture, "010021")]})
        self.assertEqual((taken.status_code, taken.json()["error"]["reason"], taken.json()["error"]["details"]),
                         (409, "mis_code_exists", ["010021"]))  # another class of the semester has this code
        cross = self.ok(post(self.client, ROOT + "assignments/", {**body, "instructor_account_id": self.w.instructor2.pk,
                                                                  "section_id": section_b["section_id"],
                                                                  "subjects": [item(lecture, "010031")]}), 201)
        self.assertEqual((cross["results"][0]["section"]["name"], cross["results"][0]["mis_code"]),
                         ("BSIT - 1B", "010031"))  # same subject, another section, its own code
        again = post(self.client, ROOT + "assignments/", {**body, "instructor_account_id": self.w.instructor2.pk,
                                                          "subjects": [item(lecture, None)]})
        self.assertEqual((again.status_code, again.json()["error"]["reason"], again.json()["error"]["details"]),
                         (409, "already_assigned", ["010021"]))
        table = self.ok(self.client.get(ROOT + "assignments/subjects/", {"semester_id": first}))
        self.assertEqual([(r["assignment"]["instructor"]["ctug_id"], r["mis_code"], r["subject"]["code"],
                           r["subject"]["title"], r["section"]["name"]) for r in table["results"]],
                         [("WF1101-INST1", "010021", "CC 102", "Computer Programming 1", "BSIT - 1A"),
                          ("WF1101-INST1", "010022", "CC 102L", "Programming 1 Laboratory", "BSIT - 1A"),
                          ("WF1101-INST2", "010031", "CC 102", "Computer Programming 1", "BSIT - 1B")])
        self.assertEqual(table["counts"], {"total": 3, "assigned": 3, "unassigned": 0})
        searched = self.ok(self.client.get(ROOT + "assignments/subjects/", {"semester_id": first, "q": "0100"}))
        self.assertEqual([r["mis_code"] for r in searched["results"]], ["010021", "010022", "010031"])
        searched = self.ok(self.client.get(ROOT + "assignments/subjects/", {"semester_id": first, "q": "010031"}))
        self.assertEqual([r["section"]["name"] for r in searched["results"]], ["BSIT - 1B"])
        found = self.ok(self.client.get(ROOT + "assignments/subject-options/",
                                        {"semester_id": first, "section_id": section["section_id"], "q": "010022"}))
        self.assertEqual([(o["code"], o["mis_code"]) for o in found["results"]], [("CC 102L", "010022")])
        workloads = self.ok(self.client.get(ROOT + "assignments/", {"semester_id": first}))["results"]
        self.assertEqual([(w["ctug_id"], w["offering_count"], w["subject_count"]) for w in workloads if w["offering_count"]],
                         [("WF1101-INST1", 2, 2), ("WF1101-INST2", 1, 1)])
        mine = self.ok(self.client.get(f"{ROOT}assignments/instructors/{instructors[0]['account_id']}/",
                                       {"semester_id": first}))
        self.assertEqual(len(mine["results"]), 2)
        offering = mine["results"][0]
        reassigned = self.ok(post(self.client, f"{ROOT}offerings/{offering['offering_id']}/instructor/", {
            "instructor_account_id": self.w.instructor2.pk, "expected_assignment_id": offering["assignment"]["assignment_id"]}))
        self.assertEqual(reassigned["assignment"]["instructor"]["ctug_id"], "WF1101-INST2")
        self.assertEqual(reassigned["mis_code"], offering["mis_code"])  # MT-05: a replacement keeps the class code
        history = self.ok(self.client.get(f"{ROOT}offerings/{offering['offering_id']}/instructor/history/"))
        self.assertEqual([h["status"] for h in history["results"]], ["Active", "Ended"])
        record = self.ok(self.client.get(f"{ROOT}history/courses/{course['course_id']}/"))
        self.assertEqual((record["results"][0]["event"], record["results"][0]["actor"]), ("academic.course.create", "You"))
        self.assertNotIn(self.w.admin.school_id, str(record))
        self.assertEqual(self.client.get(f"{ROOT}history/accounts/1/").status_code, 404)
        self.assertEqual(TeachingAssignment.objects.count(), 4)
        # AC-V03: the standalone Subject Offerings write routes no longer exist.
        for path in ("offerings/generate/", "offerings/candidates/", "offerings/preview/", "offerings/curricula/",
                     f"offerings/{offering['offering_id']}/remove/"):
            self.assertEqual(post(self.client, ROOT + path, {}).status_code, 404, path)
        self.assertEqual(post(self.client, ROOT + "offerings/", {"semester_id": first}).status_code, 405)
        self.assertEqual(post(self.client, f"{ROOT}offerings/{offering['offering_id']}/",
                              {"mis_code": "1", "expected_mis_code": None}).status_code, 405)

    def test_errors_are_fixed_and_minimized(self):
        reply = post(self.client, ROOT + "courses/", {"code": "<script>", "name": "X"})
        self.assertEqual(reply.status_code, 400)
        self.assertEqual(reply.json()["error"]["fields"],
                         {"code": ["Use 1 to 20 letters, digits, spaces, dots, hyphens or slashes."]})
        self.assertNotIn("<script>", reply.content.decode())
        self.assertEqual(post(self.client, ROOT + "courses/", {"code": "BSIT", "name": "IT", "status": "Active"}).status_code, 400)
        self.assertEqual(post(self.client, ROOT + "subjects/", {"code": "GE 1", "title": "Self",
                                                                "classification": "GE"}).status_code, 400)  # retired field
        self.ok(post(self.client, ROOT + "courses/", {"code": "BSIT", "name": "IT"}), 201)
        reply = post(self.client, ROOT + "courses/", {"code": "bsit", "name": "Again"})
        self.assertEqual((reply.status_code, reply.json()["error"]["reason"]), (409, "code_exists"))
        self.assertEqual(self.client.get(ROOT + "courses/", {"page": "x"}).status_code, 400)
        self.assertEqual(self.client.get(ROOT + "courses/", {"sort": "code"}).status_code, 400)
        self.assertEqual(self.client.get(ROOT + "offerings/").status_code, 400)  # a semester is required
        self.assertEqual(self.client.get(ROOT + "assignments/subjects/").status_code, 400)  # a semester is required
        self.assertEqual(post(self.client, ROOT + "sections/", {"course_id": 1, "year_level": 1, "name": "1-A"}).status_code, 400)
        self.assertEqual(self.client.get(ROOT + "curricula/1/entries/").status_code, 404)  # Draft entry editing removed

    def test_subjects_have_no_mis_field_and_class_codes_are_validated_over_http(self):
        """MT-05: the Subject API has no MIS code field; a class's code is entered in the assignment batch and
        corrected per class (trimmed, leading zeros and letter case kept) with fixed field messages."""
        made = self.ok(post(self.client, ROOT + "subjects/", {"code": "CC-212", "title": "Computer Programming",
                                                              "units": "3"}), 201)
        self.assertNotIn("mis_code", made)
        self.assertEqual(post(self.client, ROOT + "subjects/", {"code": "CC-213", "title": "X",
                                                                "mis_code": "010021"}).status_code, 400)
        subject_url = f"{ROOT}subjects/{made['subject_id']}/"
        self.assertEqual(post(self.client, subject_url, {"mis_code": "010021", "expected_version": 1}).status_code, 400)
        second = cfg.create_subject(actor=self.w.admin, code="CC-214", title="Second semester subject")
        course = cfg.create_course(actor=self.w.admin, code="BSIT", name="Information Technology")
        section = cfg.create_section(actor=self.w.admin, course_id=course["course_id"], year_level=1, section_letter="A")
        cfg.create_curriculum(actor=self.w.admin, section_id=section["section_id"], label="2026",
                              first_term_subject_ids=[made["subject_id"]], second_term_subject_ids=[second["subject_id"]])
        year = services.create_school_year(actor=self.w.admin, start_year=2026)
        first = year["semesters"][0]["semester_id"]
        body = {"instructor_account_id": self.w.instructor.pk, "school_year_id": year["school_year_id"],
                "semester_id": first, "section_id": section["section_id"]}
        batch = lambda code: {**body, "subjects": [{"subject_id": made["subject_id"], "mis_code": code}]}  # noqa: E731
        for invalid in (10021, True, "０１００２１", "AB‐12", "-ABC", "0_21", "\ufeff010021", "A" * 21):
            with self.subTest(invalid=invalid):
                response = post(self.client, ROOT + "assignments/", batch(invalid))
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"]["fields"],
                                 {"mis_code": ["Use 1 to 20 ASCII letters, digits or internal hyphens for the official "
                                               "MIS code."]})
        for shape in ([{"subject_id": made["subject_id"]}], [{"subject_id": made["subject_id"], "mis_code": "A1"}] * 2,
                      "A1", [made["subject_id"]]):
            with self.subTest(shape=shape):
                response = post(self.client, ROOT + "assignments/", {**body, "subjects": shape})
                self.assertEqual((response.status_code, set(response.json()["error"]["fields"])), (400, {"subjects"}))
        for blank in ("\u2003", None):
            response = post(self.client, ROOT + "assignments/", batch(blank))
            self.assertEqual((response.status_code, response.json()["error"]["reason"]), (409, "mis_code_missing"))
        self.assertEqual(SubjectOffering.objects.count(), 0)
        offering = self.ok(post(self.client, ROOT + "assignments/", batch("\u0085 0aB-21\u3000")), 201)["results"][0]
        self.assertEqual((offering["mis_code"], offering["mis_code_editable"]), ("0aB-21", True))
        url = f"{ROOT}offerings/{offering['offering_id']}/mis-code/"
        stale = post(self.client, url, {"mis_code": "GT61", "expected_mis_code": "0AB-21"})  # exact text only
        self.assertEqual((stale.status_code, stale.json()["error"]["reason"]), (409, "assignment_changed"))
        invalid = post(self.client, url, {"mis_code": "GT 61", "expected_mis_code": "0aB-21"})
        self.assertEqual((invalid.status_code, set(invalid.json()["error"]["fields"])), (400, {"mis_code"}))
        self.assertEqual(post(self.client, url, {"mis_code": "GT61"}).status_code, 400)  # both fields required
        csrf = post(self.client, url, {"mis_code": "GT61", "expected_mis_code": "0aB-21"}, csrf=False)
        self.assertEqual(csrf.status_code, 403)
        refused = post(signed_in(self.w.instructor), url, {"mis_code": "GT61", "expected_mis_code": "0aB-21"})
        self.assertEqual(refused.status_code, 403)
        corrected = self.ok(post(self.client, url, {"mis_code": " GT61 ", "expected_mis_code": "0aB-21"}))
        self.assertEqual((corrected["offering_id"], corrected["mis_code"]), (offering["offering_id"], "GT61"))
        listing = self.ok(self.client.get(ROOT + "assignments/subjects/", {"semester_id": first, "q": "gt6"}))
        self.assertEqual([r["mis_code"] for r in listing["results"]], ["GT61"])
        self.assertEqual(self.ok(self.client.get(ROOT + "subjects/", {"q": "GT61"}))["results"], [])
        self.assertIsNone(Subject.objects.get(pk=made["subject_id"]).mis_code)
        self.assertEqual(AcademicConfigurationAuditLog.objects.filter(action="academic.offering.mis_code").count(), 1)

    def test_adviser_directory_and_writes_require_section_authority_and_add_no_access(self):
        # Section authority allows adviser lookup independently of the teaching directory.
        RolePermission.objects.filter(permission=self.w.perms["clearance.teaching_assignments.manage"]).delete()
        course = cfg.create_course(actor=self.w.admin, code="BSIT", name="Information Technology")
        instructor = self.w.instructor
        UserProfile.objects.create(account=instructor, first_name="Sample", last_name="Instructor")
        inactive = self.w.account("WF1101-ADV-STOP", "Instructor", active=False)
        perms = get_effective_permissions(instructor)
        authority_counts = (AccountRole.objects.count(), AccountPermission.objects.count(), RolePermission.objects.count())
        legacy = cfg.create_section(actor=self.w.admin, course_id=course["course_id"], year_level=1, section_letter="B")
        self.assertIsNone(legacy["adviser"])
        directory = ROOT + "sections/advisers/"
        identity = {"account_id": instructor.pk, "ctug_id": instructor.school_id, "full_name": "Sample Instructor"}
        with override_settings(WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED=False):
            for q in ("Sample", instructor.school_id):
                self.assertEqual(self.ok(self.client.get(directory, {"q": q})), {"results": [identity]})
        self.assertEqual(self.ok(self.client.get(directory, {"q": inactive.school_id})), {"results": []})
        self.assertEqual(self.client.get(ROOT + "instructors/").status_code, 403)
        self.assertEqual(self.client.get(directory, {"semester_id": 1}).status_code, 400)

        definition = {"course_id": course["course_id"], "year_level": 1, "section_letter": "A"}
        created = self.ok(post(self.client, ROOT + "sections/", {**definition, "adviser_account_id": instructor.pk}), 201)
        self.assertEqual((created["name"], created["adviser"]), ("BSIT - 1A", identity))
        listed = self.ok(self.client.get(ROOT + "sections/"))["results"]
        self.assertEqual([s["adviser"] for s in listed], [identity, None])
        url = f"{ROOT}sections/{created['section_id']}/"
        edit = {"year_level": 1, "section_letter": "A", "expected_version": 1}
        for invalid in (str(instructor.pk), True, 0, cfg.MAX_ID, inactive.pk, self.w.admin.pk):
            with self.subTest(invalid=invalid):
                response = post(self.client, url, {**edit, "adviser_account_id": invalid})
                self.assertEqual((response.status_code, response.json()["error"]["fields"]),
                                 (400, {"adviser_account_id": ["Choose an eligible Instructor."]}))
        self.assertEqual(post(self.client, ROOT + "sections/", {
            **definition, "section_letter": "C", "adviser_account_id": inactive.pk,
        }).status_code, 400)
        edited = self.ok(post(self.client, url, {**edit, "adviser_account_id": self.w.instructor2.pk}))
        self.assertEqual(edited["adviser"]["account_id"], self.w.instructor2.pk)
        self.assertEqual(Section.objects.get(pk=created["section_id"]).adviser_id, self.w.instructor2.pk)
        preserved = self.ok(post(self.client, url, {"year_level": 2, "section_letter": "A", "expected_version": 2}))
        self.assertEqual(preserved["adviser"], edited["adviser"])
        cleared = self.ok(post(self.client, url, {"year_level": 2, "section_letter": "A", "expected_version": 3,
                                                "adviser_account_id": None}))
        self.assertIsNone(cleared["adviser"])
        self.assertEqual(get_effective_permissions(instructor), perms)
        self.assertEqual((AccountRole.objects.count(), AccountPermission.objects.count(), RolePermission.objects.count()),
                         authority_counts)
        self.assertFalse(TeachingAssignment.objects.exists())

    def test_subject_and_adviser_writes_enforce_deny_and_csrf(self):
        course = cfg.create_course(actor=self.w.admin, code="BSIT", name="Information Technology")
        section = cfg.create_section(actor=self.w.admin, course_id=course["course_id"], year_level=1, section_letter="A")
        subject = cfg.create_subject(actor=self.w.admin, code="CC-212", title="Computer Programming")
        subject_url = f"{ROOT}subjects/{subject['subject_id']}/"
        section_url = f"{ROOT}sections/{section['section_id']}/"
        subject_edit = {"expected_version": 1, "title": "Renamed"}
        section_edit = {"expected_version": 1, "year_level": 1, "section_letter": "A",
                        "adviser_account_id": self.w.instructor.pk}
        audit_count = AcademicConfigurationAuditLog.objects.count()
        for url, body in ((subject_url, subject_edit), (section_url, section_edit)):
            csrf = post(self.client, url, body, csrf=False)
            self.assertEqual((csrf.status_code, csrf.json()["error"]["code"]), (403, "csrf_failed"))
            self.assertEqual(post(signed_in(self.w.instructor), url, body).status_code, 403)
        self.w.deny_code(self.w.admin, "academic.sections.manage")
        self.w.deny_code(self.w.admin, "clearance.subjects.manage")
        self.assertEqual(self.client.get(ROOT + "sections/advisers/").status_code, 403)
        self.assertEqual(self.client.get(ROOT + "instructors/").status_code, 200)
        self.assertEqual(post(self.client, subject_url, subject_edit).status_code, 403)
        self.assertEqual(post(self.client, section_url, section_edit).status_code, 403)
        self.assertEqual(Subject.objects.get(pk=subject["subject_id"]).title, "Computer Programming")
        self.assertIsNone(Section.objects.get(pk=section["section_id"]).adviser_id)
        self.assertEqual(AcademicConfigurationAuditLog.objects.count(), audit_count)

    def test_unauthenticated_csrf_and_role_refusals_change_nothing(self):
        anonymous = Client(enforce_csrf_checks=True)
        self.assertEqual(anonymous.get(ROOT + "courses/").status_code, 401)
        reply = post(self.client, ROOT + "courses/", {"code": "BSIT", "name": "IT"}, csrf=False)
        self.assertEqual((reply.status_code, reply.json()["error"]["code"]), (403, "csrf_failed"))
        for role in ("Student", "Instructor", "Treasurer"):
            client = signed_in(self.w.account(f"WF1101-H{role[:3].upper()}", role))
            for path in ("courses/", "subjects/", "sections/", "sections/advisers/", "curricula/", "semesters/", "instructors/",
                         "assignments/?semester_id=1", "assignments/subjects/?semester_id=1", "assignments/sections/",
                         "assignments/subject-options/?semester_id=1&section_id=1"):
                with self.subTest(role=role, path=path):
                    self.assertEqual(client.get(ROOT + path).status_code, 403)
            self.assertEqual(post(client, ROOT + "courses/", {"code": "BSIT", "name": "IT"}).status_code, 403)
            self.assertEqual(post(client, ROOT + "assignments/", ASSIGN_BODY).status_code, 403)
            self.assertEqual(post(client, ROOT + "offerings/1/mis-code/",
                                  {"mis_code": "A1", "expected_mis_code": None}).status_code, 403)
        self.assertEqual((Course.objects.count(), AcademicConfigurationAuditLog.objects.count()), (0, 0))

    def test_area_write_switches_answer_feature_disabled_while_reads_work(self):
        with override_settings(WORKSPACE_ACADEMIC_CURRICULUM_WRITES_ENABLED=False,
                               WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED=False):
            listing = self.ok(self.client.get(ROOT + "curricula/"))
            self.assertEqual(listing["features"], {"curriculum_writes": False, "teaching_assignments": False})
            for path, body in (
                    ("curricula/", {"section_id": 1, "label": "2024", "first_term_subject_ids": [1],
                                    "second_term_subject_ids": [1]}),
                    ("assignments/", ASSIGN_BODY),
                    ("offerings/1/mis-code/", {"mis_code": "A1", "expected_mis_code": None}),
                    ("offerings/1/instructor/", {"instructor_account_id": 1, "expected_assignment_id": None})):
                reply = post(self.client, ROOT + path, body)
                self.assertEqual((reply.status_code, reply.json()["error"]["code"]), (503, "feature_disabled"), path)
        self.assertEqual(SubjectOffering.objects.count(), 0)


class ConfigurationDefaultOffTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = ConfigWorld()

    def test_every_configuration_route_is_unavailable_by_default(self):
        cache.clear()
        client = signed_in(self.w.admin)
        gets = ("courses/", "subjects/", "sections/", "sections/advisers/", "curricula/", "curricula/1/", "semesters/",
                "offerings/?semester_id=1", "offerings/1/", "readiness/?semester_id=1", "instructors/",
                "assignments/?semester_id=1", "assignments/instructors/1/?semester_id=1",
                "assignments/subjects/?semester_id=1", "assignments/sections/",
                "assignments/subject-options/?semester_id=1&section_id=1",
                "offerings/1/instructor/history/", "history/courses/1/")
        posts = ("courses/", "courses/1/", "courses/1/status/", "courses/1/delete/", "subjects/", "subjects/1/delete/",
                 "sections/", "sections/1/delete/", "curricula/", "curricula/1/", "curricula/1/publish/",
                 "curricula/1/retire/", "curricula/1/delete/", "assignments/", "offerings/1/instructor/",
                 "offerings/1/instructor/end/", "offerings/1/mis-code/")
        with override_settings(WORKSPACE_ACADEMIC_PERIODS_ENABLED=True):  # the period switch enables none of this
            for path in gets:
                reply = client.get(ROOT + path)
                self.assertEqual((reply.status_code, reply.json()["error"]["code"]),
                                 (503, "academic_configuration_unavailable"), path)
            for path in posts:
                reply = post(client, ROOT + path, {})
                self.assertEqual(reply.status_code, 503, path)
        self.assertEqual(Course.objects.count(), 0)

    def test_release_safeguard_still_holds(self):
        self.assertEqual(p1.unexpected_review_routes("config.urls"), [])
        self.assertTrue(TOKEN)
