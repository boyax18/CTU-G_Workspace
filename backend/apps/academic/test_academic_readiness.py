"""AC-R06: per-section academic readiness of a semester (read-only), distinct from activation eligibility.

Run: python manage.py test apps.academic.test_academic_readiness --settings=config.test_settings --noinput
Disposable MySQL only; synthetic catalogue from test_student_onboarding (real services).
"""

from django.core.cache import cache
from django.test import override_settings

from apps.access_control.models import AccountRole

from . import configuration as cfg
from . import onboarding, readiness, services, teaching
from .models import Section, Semester, SubjectOffering
from .test_student_onboarding import ONBOARD, OnboardingBase, open_semester, prepare_semester, regular_steps
from .test_wf1101_http import signed_in


def by_name(summary):
    return {row["section"]["name"]: row for row in summary["sections"]}


@override_settings(**ONBOARD)
class AcademicReadinessTests(OnboardingBase):
    def summary(self, semester_id, actor=None):
        return readiness.academic_readiness(actor=actor or self.w.admin, semester_id=semester_id)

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
        SubjectOffering.objects.filter(pk=off[("2-A", "IT 201")]).update(mis_code=None)  # legacy: no official code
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
                                                 ("instructor_ineligible", [SubjectOffering.objects.get(
                                                     pk=off[("1-B", "MATH 101")]).mis_code])]),
            "BSIT - 2A": ("incomplete", 1, 0, 0, [("mis_code_missing", ["IT 201"])]),
            "BSCS - 1A": ("incomplete", 1, 1, 0, [("instructor_unassigned", [SubjectOffering.objects.get(
                pk=off[("CS1-A", "CS 101")]).mis_code])]),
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
                                     "warnings"})
        self.assertEqual(set(body["sections"][0]), {"section", "status", "curriculum", "required_subjects",
                                                    "valid_offerings", "assigned_offerings", "reasons"})
        self.assertEqual(client.get("/api/v1/academic/config/readiness/").status_code, 400)
        self.assertEqual(signed_in(self.w.student).get(f"/api/v1/academic/config/readiness/?semester_id={sem}").status_code,
                         403)
        self.w.deny(self.w.admin, "academic.periods.manage")  # explicit Deny wins over the role grant
        self.assertEqual(signed_in(self.w.admin).get(f"/api/v1/academic/config/readiness/?semester_id={sem}").status_code,
                         403)
