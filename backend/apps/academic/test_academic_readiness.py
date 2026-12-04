"""AC-R06: per-section academic readiness of a semester (read-only), distinct from activation eligibility.

Run: python manage.py test apps.academic.test_academic_readiness --settings=config.test_settings --noinput
Disposable MySQL only; synthetic catalogue from test_student_onboarding (real services).
"""

from django.core.cache import cache
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext

from apps.access_control.models import AccountRole

from . import configuration as cfg
from . import onboarding, readiness, services, teaching
from .models import Course, Section, Semester, Subject, SubjectOffering
from .test_student_onboarding import ONBOARD, OnboardingBase, open_semester, prepare_semester, regular_steps
from .test_wf1101_http import signed_in


def by_name(summary):
    return {row["section"]["name"]: row for row in summary["sections"]}


@override_settings(**ONBOARD)
class AcademicReadinessTests(OnboardingBase):
    def summary(self, semester_id, actor=None, page=1):
        return readiness.academic_readiness(actor=actor or self.w.admin, semester_id=semester_id, page=page)

    def test_zero_active_sections(self):
        sem = prepare_semester(self.w, self.cat)["semester_id"]
        Section.objects.update(status="Retired")
        summary = self.summary(sem, page=2)
        self.assertEqual(summary["counts"], {"ready": 0, "incomplete": 0, "not_configured": 0, "total": 0})
        self.assertEqual((summary["sections"], summary["page"], summary["has_next"]), ([], 1, False))

    def test_global_totals_and_order_across_the_old_300_section_boundary(self):
        prepared = prepare_semester(self.w, self.cat)
        sem = prepared["semester_id"]
        invalid_offering = prepared["offerings"][("2-A", "IT 201")]
        SubjectOffering.objects.filter(pk=invalid_offering).update(mis_code="K-201")  # historical value
        with CaptureQueriesContext(connection) as small_queries:
            self.assertEqual(self.summary(sem)["counts"]["total"], 4)

        def extra_sections(start, end):
            codes = [f"AA{n:04d}" for n in range(start, end)]
            Course.objects.bulk_create([Course(code=code, name=code, created_by=self.w.admin) for code in codes])
            courses = Course.objects.in_bulk(codes, field_name="code")
            Section.objects.bulk_create([Section(course=courses[code], year_level=1, section_letter="A",
                                                  created_by=self.w.admin) for code in codes])

        extra_sections(0, 296)
        boundary = self.summary(sem, page=6)
        self.assertEqual((boundary["counts"]["total"], len(boundary["sections"]), boundary["has_next"]), (300, 50, False))
        extra_sections(296, 297)
        last = self.summary(sem, page=7)
        self.assertEqual(last["counts"], {"ready": 3, "incomplete": 1, "not_configured": 297, "total": 301})
        self.assertEqual([row["section"]["name"] for row in last["sections"]], ["BSIT - 2A"])
        self.assertEqual(last["sections"][0]["reasons"], [{"reason": "mis_code_invalid", "subjects": ["IT 201"]}])
        self.assertFalse(last["has_next"])

        extra_sections(297, 516)
        with CaptureQueriesContext(connection) as large_queries:
            first = self.summary(sem)
        self.assertLessEqual(len(large_queries), len(small_queries) + 1)
        self.assertLessEqual(len(large_queries), 50)
        counts = {"ready": 3, "incomplete": 1, "not_configured": 516, "total": 520}
        seen = []
        for page in range(1, 12):
            result = first if page == 1 else self.summary(sem, page=page)
            self.assertEqual(result["counts"], counts)
            self.assertEqual((result["page"], result["page_size"], result["has_next"]), (page, 50, page < 11))
            self.assertFalse(result["participation_recorded"])
            seen.extend(r["section"]["section_id"] for r in result["sections"])
        self.assertEqual(seen, list(Section.objects.order_by("course__code", "year_level", "section_letter", "pk")
                                   .values_list("pk", flat=True)))
        self.assertEqual(self.summary(sem, page=1000)["page"], 11)
        self.assertEqual(SubjectOffering.objects.get(pk=invalid_offering).mis_code, "K-201")

    def test_complete_sections_are_ready_and_counts_come_from_records(self):
        prepared = prepare_semester(self.w, self.cat)
        summary = self.summary(prepared["semester_id"])
        rows = by_name(summary)
        self.assertEqual({name: (r["status"], r["required_subjects"], r["valid_offerings"], r["assigned_offerings"])
                          for name, r in rows.items()},
                         {"BSCS - 1A": ("ready", 1, 1, 1), "BSIT - 1A": ("ready", 2, 2, 2),
                          "BSIT - 1B": ("ready", 2, 2, 2), "BSIT - 2A": ("ready", 1, 1, 1)})
        self.assertEqual(summary["counts"], {"ready": 4, "incomplete": 0, "not_configured": 0, "total": 4})
        self.assertFalse(summary["participation_recorded"])  # never a campus-wide claim
        self.assertEqual(summary["fee"]["status"], "ready")
        self.assertEqual((summary["activation"]["available"], summary["activation"]["missing"]), (True, []))
        self.assertEqual(summary["warnings"], [])

    def test_each_gap_is_identified_and_never_inflates_the_counts(self):
        prepared = prepare_semester(self.w, self.cat, skip={("1-B", "IT 101")})
        sem = prepared["semester_id"]
        off = prepared["offerings"]
        # CHANGED EXPECTATION (AC-V05): the class MIS code is the Subject's; a Subject without one is a gap.
        Subject.objects.filter(pk=self.cat["subjects"]["IT 201"]).update(mis_code=None)
        current = teaching.current_assignment(cfg._offerings_qs().get(pk=off[("CS1-A", "CS 101")]))
        teaching.end_assignment(actor=self.w.admin, offering_id=off[("CS1-A", "CS 101")],
                                expected_assignment_id=current.pk, reason_code="schedule_change")
        AccountRole.objects.filter(account=self.w.instructor2).delete()  # 1-B instructor no longer eligible
        bscs = self.cat["courses"]["BSCS"]
        c1 = cfg.create_section(actor=self.w.admin, course_id=self.cat["courses"]["BSIT"], year_level=1,
                                section_letter="C")  # same curriculum, no offerings this semester
        cs2 = cfg.create_section(actor=self.w.admin, course_id=bscs, year_level=2, section_letter="A")  # no curriculum
        rows = by_name(self.summary(sem))
        expect = {
            "BSIT - 1A": ("ready", 2, 2, 2, []),
            "BSIT - 1B": ("incomplete", 2, 1, 0, [("missing_offerings", ["IT 101"]),
                                                 ("instructor_ineligible", [cfg.offering_mis_code(
                                                     cfg._offerings_qs().get(pk=off[("1-B", "MATH 101")]))])]),
            "BSIT - 2A": ("incomplete", 1, 0, 0, [("mis_code_missing", ["IT 201"])]),
            "BSCS - 1A": ("incomplete", 1, 1, 0, [("instructor_unassigned", [cfg.offering_mis_code(
                cfg._offerings_qs().get(pk=off[("CS1-A", "CS 101")]))])]),
            "BSIT - 1C": ("not_configured", 2, 0, 0, [("no_offerings", [])]),
            "BSCS - 2A": ("not_configured", None, 0, 0, [("no_curriculum", [])]),
        }
        self.assertEqual({name: (r["status"], r["required_subjects"], r["valid_offerings"], r["assigned_offerings"],
                                 [(x["reason"], x["subjects"]) for x in r["reasons"]]) for name, r in rows.items()},
                         expect)
        self.assertEqual(rows["BSIT - 1C"]["section"]["section_id"], c1["section_id"])
        self.assertEqual(rows["BSCS - 2A"]["section"]["section_id"], cs2["section_id"])
        summary = self.summary(sem)
        self.assertEqual(summary["counts"], {"ready": 1, "incomplete": 3, "not_configured": 2, "total": 6})
        # Global activation eligibility is a separate answer: one valid MIS-coded offering still suffices, and
        # the summary warns that some sections are incomplete instead of changing the policy.
        self.assertTrue(summary["activation"]["available"])
        self.assertEqual(summary["warnings"], ["incomplete_sections", "unconfigured_sections"])

    def test_retired_and_inactive_records_do_not_count(self):
        prepared = prepare_semester(self.w, self.cat)
        sem = prepared["semester_id"]
        cfg.set_subject_status(actor=self.w.admin, subject_id=self.cat["subjects"]["IT 101"], status="Inactive",
                               expected_version=1)
        section = Section.objects.get(pk=self.cat["sections"]["CS1-A"])
        cfg.set_section_status(actor=self.w.admin, section_id=section.pk, status="Inactive", expected_version=section.version)
        rows = by_name(self.summary(sem))
        self.assertNotIn("BSCS - 1A", rows)  # inactive sections are not offered for onboarding at all
        self.assertEqual((rows["BSIT - 1A"]["status"], rows["BSIT - 1A"]["valid_offerings"],
                          rows["BSIT - 1A"]["assigned_offerings"], rows["BSIT - 1A"]["reasons"]),
                         ("incomplete", 1, 1, [{"reason": "subject_unavailable", "subjects": ["IT 101"]}]))

    def test_activation_policy_is_unchanged_and_incomplete_sections_still_block_their_students(self):
        prepared = open_semester(self.w, self.cat, skip={("1-B", "IT 101")})  # activation succeeds as before
        sem = prepared["semester_id"]
        self.assertEqual(Semester.objects.get(pk=sem).status, "Active")
        summary = self.summary(sem)
        self.assertEqual((summary["activation"]["status"], summary["warnings"]), ("Active", ["incomplete_sections"]))
        state = onboarding.save_student_type(actor=self.w.student, student_type="Regular")
        onboarding.save_academic_info(actor=self.w.student, course_id=self.cat["courses"]["BSIT"], year_level=1,
                                      section_id=self.cat["sections"]["1-B"], expected_version=state["onboarding"]["version"])
        options = onboarding.subject_options(actor=self.w.student)
        self.assertIn(("missing_offerings", "IT 101"), [(p["reason"], p["subject_code"]) for p in options["problems"]])
        self.assertFalse(options["complete"])
        regular_steps(self.w.student2, self.cat, section="1-A")  # the complete section still onboards
        self.assertTrue(onboarding.review(actor=self.w.student2)["blockers"] == [])

    def test_read_authorization_and_http_contract(self):
        sem = prepare_semester(self.w, self.cat)["semester_id"]
        for actor in (self.w.student, self.w.instructor):
            with self.subTest(actor=actor.school_id), self.assertRaises(services.AcademicPeriodDenied):
                self.summary(sem, actor=actor)
        with self.assertRaises(services.AcademicPeriodNotFound):
            self.summary(999_999)
        cache.clear()
        client = signed_in(self.w.admin)
        reply = client.get(f"/api/v1/academic/config/readiness/?semester_id={sem}")
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertIn("no-store", reply["Cache-Control"])
        body = reply.json()
        self.assertEqual(set(body), {"semester", "activation", "fee", "counts", "sections", "participation_recorded",
                                     "warnings", "page", "page_size", "has_next"})
        self.assertEqual((body["page"], body["page_size"], body["has_next"]), (1, 50, False))
        self.assertEqual(set(body["sections"][0]), {"section", "status", "curriculum", "required_subjects",
                                                    "valid_offerings", "assigned_offerings", "reasons"})
        self.assertEqual(client.get("/api/v1/academic/config/readiness/").status_code, 400)
        self.assertEqual(client.get(f"/api/v1/academic/config/readiness/?semester_id={sem}&page=0").status_code, 400)
        self.assertEqual(signed_in(self.w.student).get(f"/api/v1/academic/config/readiness/?semester_id={sem}").status_code,
                         403)
        self.w.deny(self.w.admin, "academic.periods.manage")  # explicit Deny wins over the role grant
        self.assertEqual(signed_in(self.w.admin).get(f"/api/v1/academic/config/readiness/?semester_id={sem}").status_code,
                         403)
