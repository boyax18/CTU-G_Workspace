"""Instructor read access to their own current offerings and enrolled students (HDAC boundaries).

Run: python manage.py test apps.academic.test_instructor_access --settings=config.test_settings --noinput
Disposable MySQL only. Permissions mirror the pinned v2.0 Instructor defaults
(clearance.assignments.self.read, clearance.requests.assigned.read); nothing is added to a catalogue.
"""

from django.test import override_settings

from apps.accounts.active_role_context import bind_role_scope

from . import configuration as cfg
from . import instructor_access as ia
from . import services, teaching
from .test_student_onboarding import ONBOARD, OnboardingBase, finalize, open_semester, regular_steps

ON = dict(ONBOARD, WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED=True)


@override_settings(**ON)
class InstructorAccessTests(OnboardingBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.w._perm(cls.w.clearance, ia.ASSIGNMENTS_CODE, "Instructor")
        cls.w._perm(cls.w.clearance, ia.STUDENTS_CODE, "Instructor")

    def setUp(self):
        self.prepared = open_semester(self.w, self.cat)
        self.off = self.prepared["offerings"]
        regular_steps(self.w.student, self.cat)  # BSIT - 1A: taught by w.instructor
        finalize(self.w.student)

    def test_only_currently_assigned_offerings_and_their_students_are_visible(self):
        mine = ia.my_offerings(actor=self.w.instructor)["results"]
        self.assertEqual(sorted((o["subject"]["code"], o["section"]["name"]) for o in mine),
                         [("CS 101", "BSCS - 1A"), ("IT 101", "BSIT - 1A"), ("IT 201", "BSIT - 2A"), ("MATH 101", "BSIT - 1A")])
        roster = ia.offering_students(actor=self.w.instructor, offering_id=self.off[("1-A", "MATH 101")])
        self.assertEqual([(s["ctug_id"], s["requirement"]["status"], s["requirement"]["signatory_is_you"])
                          for s in roster["students"]], [("WF0505-STU1", "Pending", True)])
        self.assertEqual(set(roster["students"][0]), {"ctug_id", "full_name", "student_type", "year_level", "requirement"})
        with self.assertRaises(services.AcademicPeriodNotFound):  # another instructor's offering: indistinguishable
            ia.offering_students(actor=self.w.instructor, offering_id=self.off[("1-B", "MATH 101")])
        with self.assertRaises(services.AcademicPeriodNotFound):
            ia.offering_students(actor=self.w.instructor, offering_id=999_999)
        self.assertEqual(ia.offering_students(actor=self.w.instructor2, offering_id=self.off[("1-B", "MATH 101")])["students"], [])

    def test_reassignment_never_strands_a_pending_requirement(self):
        """CHANGED EXPECTATION (AC-R05): previously the reassignment succeeded and the replacement saw a
        Pending requirement whose signatory (the former instructor) could no longer reach it. With no
        audited responsibility-transfer mechanism, the change is refused (fail closed) until the
        requirement is resolved; the current instructor keeps the class list meanwhile."""
        offering = self.off[("1-A", "MATH 101")]
        current = teaching.current_assignment(cfg._offerings_qs().get(pk=offering))
        with self.assertRaises(cfg.ConfigurationConflict) as caught:
            teaching.assign_instructor(actor=self.w.admin, offering_id=offering,
                                       instructor_account_id=self.w.instructor2.pk, expected_assignment_id=current.pk)
        self.assertEqual(caught.exception.reason, "unresolved_requirements")
        roster = ia.offering_students(actor=self.w.instructor, offering_id=offering)
        self.assertEqual(roster["students"][0]["requirement"], {"status": "Pending", "signatory_is_you": True})
        with self.assertRaises(services.AcademicPeriodNotFound):  # the would-be replacement sees nothing
            ia.offering_students(actor=self.w.instructor2, offering_id=offering)
        # Once the requirement is Signed (fixture for the future WF-06 signing workflow) the change is allowed:
        # the replacement can read the class list, the former instructor cannot, the decision is unchanged.
        from django.utils import timezone
        from apps.clearance.models import ClearanceRequirement
        requirement = ClearanceRequirement.objects.get(offering_id=offering)
        ClearanceRequirement.objects.filter(pk=requirement.pk).update(status="Signed", signed_at=timezone.now())
        decision = ClearanceRequirement.objects.values("signatory_id", "status", "signed_at").get(pk=requirement.pk)
        teaching.assign_instructor(actor=self.w.admin, offering_id=offering, instructor_account_id=self.w.instructor2.pk,
                                   expected_assignment_id=current.pk)
        with self.assertRaises(services.AcademicPeriodNotFound):
            ia.offering_students(actor=self.w.instructor, offering_id=offering)
        roster = ia.offering_students(actor=self.w.instructor2, offering_id=offering)
        self.assertEqual(roster["students"][0]["requirement"], {"status": "Signed", "signatory_is_you": False})
        self.assertEqual(ClearanceRequirement.objects.values("signatory_id", "status", "signed_at").get(pk=requirement.pk),
                         decision)  # the signed decision is unchanged
        self.assertEqual(decision["signatory_id"], self.w.instructor.pk)

    def test_hdac_role_context_deny_and_switches(self):
        for actor in (self.w.student, self.w.admin, self.w.treasurer):
            with self.subTest(actor=actor.school_id), self.assertRaises(services.AcademicPeriodDenied):
                ia.my_offerings(actor=actor)
        self.w.deny(self.w.instructor, ia.STUDENTS_CODE)  # explicit Deny wins over the role grant
        self.assertTrue(ia.my_offerings(actor=self.w.instructor)["results"])
        with self.assertRaises(services.AcademicPeriodDenied):
            ia.offering_students(actor=self.w.instructor, offering_id=self.off[("1-A", "MATH 101")])
        dual = self.w.account("WF0505-IDUAL", "Student", "Instructor")
        with override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True):
            with bind_role_scope(dual.pk, self.w.roles["Student"].pk), self.assertRaises(services.AcademicPeriodDenied) as caught:
                ia.my_offerings(actor=dual)
            self.assertEqual(caught.exception.reason, "instructor_context_required")
            with bind_role_scope(dual.pk, self.w.roles["Instructor"].pk):
                self.assertEqual(ia.my_offerings(actor=dual)["results"], [])
        with override_settings(WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED=False), \
                self.assertRaises(services.AcademicPeriodUnavailable):
            ia.my_offerings(actor=self.w.instructor2)
        import config.settings as base
        self.assertIs(base.WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED, False)
