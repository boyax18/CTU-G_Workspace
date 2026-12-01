"""WF-11 Academic Configuration: courses, subjects, sections, curricula, subject offerings, instructors.

Run: python manage.py test apps.academic.test_academic_configuration --settings=config.test_settings --noinput
Disposable MySQL only; synthetic accounts and definitions (illustrative codes, not CTU records).
Permissions mirror the pinned v2.0 defaults: every code below is bound to Admin only.
"""

import threading
from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from django.db import IntegrityError, connections, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from apps.access_control.models import AccountPermission, AccountRole, Permission, RolePermission, Service
from apps.accounts.active_role_context import bind_role_scope
from apps.accounts.models import Account

from . import configuration as cfg
from . import dependencies, lifecycle, services, teaching
from .models import (
    AcademicConfigurationAuditLog, Course, CurriculumSubject, CurriculumVersion, Section, Semester, Subject,
    SubjectOffering, TeachingAssignment,
)
from .test_wf1101_periods import GATE, World, activate, bundle, close, other_table_counts

CONFIG = dict(GATE, WORKSPACE_ACADEMIC_CONFIGURATION_ENABLED=True, WORKSPACE_ACADEMIC_CURRICULUM_WRITES_ENABLED=True,
              WORKSPACE_ACADEMIC_OFFERING_WRITES_ENABLED=True, WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED=True)
CODES = {"academic": ("academic.courses.manage", "academic.sections.manage"),
         "clearance": ("clearance.subjects.manage", "clearance.teaching_assignments.manage")}


class ConfigWorld(World):
    """World + the pinned v2.0 Admin defaults for courses, sections, subjects and teaching assignments."""

    def __init__(self):
        super().__init__()
        self.clearance = Service.objects.create(service_code="clearance", service_name="Clearance")
        self.perms = {CODE: self.perm for CODE in ("academic.periods.manage",)}
        for service, codes in CODES.items():
            for code in codes:
                perm = Permission.objects.create(service=self.service if service == "academic" else self.clearance,
                                                 permission_code=code, permission_name=code, module_name="m",
                                                 action_name="manage")
                RolePermission.objects.create(role=self.roles["Admin"], permission=perm)
                self.perms[code] = perm
        self.instructor = self.account("WF1101-INST1", "Instructor")
        self.instructor2 = self.account("WF1101-INST2", "Instructor")

    def deny_code(self, account, code):
        return AccountPermission.objects.create(account=account, permission=self.perms[code], effect="Deny")


def build_plan(w, start=2026):
    """Course, lecture/laboratory subjects, section BSIT - 1A, a direct Published year-1 curriculum and a
    Draft School Year, all through the real services."""
    course = cfg.create_course(actor=w.admin, code="bsit", name="Bachelor of Science in Information Technology")
    math = cfg.create_subject(actor=w.admin, code="math 101", title="Mathematics in the Modern World", lecture_units=3)
    prog = cfg.create_subject(actor=w.admin, code="IT 102", title="Computer Programming 1", lecture_units=2)
    prog_lab = cfg.create_subject(actor=w.admin, code="IT 102L", title="Computer Programming 1 Laboratory", lab_units=1)
    section = cfg.create_section(actor=w.admin, course_id=course["course_id"], year_level=1, section_letter="a")
    curriculum = cfg.create_curriculum(actor=w.admin, section_id=section["section_id"], label="2024 Revised",
                                       first_term_subject_ids=[math["subject_id"]],
                                       second_term_subject_ids=[prog["subject_id"], prog_lab["subject_id"]])
    year = services.create_school_year(actor=w.admin, start_year=start)
    first, second = (s["semester_id"] for s in year["semesters"])
    entries = {e["subject"]["code"]: e["curriculum_subject_id"] for e in curriculum["entries"]}
    return dict(course=course, math=math, prog=prog, prog_lab=prog_lab, curriculum=curriculum, section=section,
                first=first, second=second, year=year, entries=entries)


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = ConfigWorld()

    def conflict(self, reason, fn, *args, **kwargs):
        before = (AcademicConfigurationAuditLog.objects.count(), SubjectOffering.objects.count(),
                  CurriculumSubject.objects.count(), TeachingAssignment.objects.count())
        with self.assertRaises(cfg.ConfigurationConflict) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.reason, reason)
        self.assertEqual(before, (AcademicConfigurationAuditLog.objects.count(), SubjectOffering.objects.count(),
                                  CurriculumSubject.objects.count(), TeachingAssignment.objects.count()))
        return caught.exception

    def invalid(self, field, fn, *args, **kwargs):
        with self.assertRaises(services.AcademicPeriodInvalid) as caught:
            fn(*args, **kwargs)
        self.assertIn(field, caught.exception.fields)
        return caught.exception


# ---- Courses --------------------------------------------------------------------------------------

@override_settings(**CONFIG)
class CourseTests(Base):
    def test_course_codes_are_normalized_unique_and_audited(self):
        course = cfg.create_course(actor=self.w.admin, code="  bs   it ", name="  Information   Technology ")
        self.assertEqual((course["code"], course["name"], course["status"], course["in_use"], course["can_delete"]),
                         ("BS IT", "Information Technology", "Active", False, True))
        self.conflict("code_exists", cfg.create_course, actor=self.w.admin, code="BS IT", name="Duplicate")
        self.conflict("code_exists", cfg.create_course, actor=self.w.admin, code="bs it", name="Duplicate")
        for code in ("", "-BSIT", "BS_IT", "B" * 21, "ＢＳＩＴ!", 12, None):
            with self.subTest(code=code):
                self.invalid("code", cfg.create_course, actor=self.w.admin, code=code, name="X")
        self.invalid("name", cfg.create_course, actor=self.w.admin, code="BSED", name="   ")
        audit = AcademicConfigurationAuditLog.objects.get(action="academic.course.create")
        self.assertEqual((audit.actor_account_id, audit.entity_id, audit.new_value["code"]),
                         (self.w.admin.pk, course["course_id"], "BS IT"))

    def test_edit_search_retire_and_delete_only_unreferenced_courses(self):
        course = cfg.create_course(actor=self.w.admin, code="BSED", name="Education")
        cid = course["course_id"]
        course = cfg.update_course(actor=self.w.admin, course_id=cid, code="BSED", name="Secondary Education",
                                   expected_version=1)
        self.assertEqual((course["name"], course["version"]), ("Secondary Education", 2))
        self.conflict("stale_version", cfg.update_course, actor=self.w.admin, course_id=cid, code="BSED", name="X",
                      expected_version=1)
        self.conflict("no_change", cfg.update_course, actor=self.w.admin, course_id=cid, code="BSED",
                      name="Secondary Education", expected_version=2)
        cfg.create_course(actor=self.w.admin, code="BSIT", name="Information Technology")
        self.assertEqual([c["code"] for c in cfg.list_courses(actor=self.w.admin, q="second")["results"]], ["BSED"])
        self.assertEqual(cfg.list_courses(actor=self.w.admin, q="bs")["total"], 2)
        section = cfg.create_section(actor=self.w.admin, course_id=cid, year_level=1, section_letter="A")
        self.assertFalse(cfg.list_courses(actor=self.w.admin, q="BSED")["results"][0]["can_delete"])
        self.conflict("in_use", cfg.delete_course, actor=self.w.admin, course_id=cid, expected_version=2)
        cfg.delete_section(actor=self.w.admin, section_id=section["section_id"], expected_version=1)
        course = cfg.set_course_status(actor=self.w.admin, course_id=cid, status="Retired", expected_version=2)
        self.conflict("invalid_transition", cfg.set_course_status, actor=self.w.admin, course_id=cid, status="Active",
                      expected_version=3)
        self.conflict("not_available", cfg.create_section, actor=self.w.admin, course_id=cid, year_level=1,
                      section_letter="A")
        self.assertEqual(cfg.delete_course(actor=self.w.admin, course_id=cid, expected_version=3),
                         {"deleted": True, "course_id": cid})
        self.assertFalse(Course.objects.filter(pk=cid).exists())
        self.assertEqual(AcademicConfigurationAuditLog.objects.filter(entity_type="course", entity_id=cid,
                                                                      action="academic.course.delete").count(), 1)

    def test_referenced_course_cannot_be_deleted_or_recoded(self):
        plan = build_plan(self.w)
        cid = plan["course"]["course_id"]
        cfg.create_offering(actor=self.w.admin, semester_id=plan["first"], section_id=plan["section"]["section_id"],
                            curriculum_subject_id=plan["entries"]["MATH 101"], mis_code="10024")
        self.conflict("in_use", cfg.update_course, actor=self.w.admin, course_id=cid, code="BSIT2", name="X",
                      expected_version=1)
        self.conflict("in_use", cfg.delete_course, actor=self.w.admin, course_id=cid, expected_version=1)
        with self.assertRaises(Exception), transaction.atomic():
            Course.objects.filter(pk=cid).delete()  # PROTECT foreign keys are the database backstop


# ---- Subjects -------------------------------------------------------------------------------------

@override_settings(**CONFIG)
class SubjectTests(Base):
    def test_units_are_optional_and_mutually_exclusive(self):
        lecture = cfg.create_subject(actor=self.w.admin, code="cc 101", title="Introduction to Computing", lecture_units="3")
        lab = cfg.create_subject(actor=self.w.admin, code="CC 102L", title="Computer Programming 1 Laboratory", lab_units=1)
        none = cfg.create_subject(actor=self.w.admin, code="NSTP 1", title="National Service Training Program 1")
        half = cfg.create_subject(actor=self.w.admin, code="GE 09", title="Rizal", lecture_units="1.5")
        self.assertEqual([(s["code"], s["lecture_units"], s["lab_units"]) for s in (lecture, lab, none, half)],
                         [("CC 101", "3.0", None), ("CC 102L", None, "1.0"), ("NSTP 1", None, None), ("GE 09", "1.5", None)])
        for payload in (lecture, lab, none):
            self.assertNotIn("classification", payload)
            self.assertIsNone(payload["mis_code"])  # optional subject identifier
        error = self.invalid("lecture_units", cfg.create_subject, actor=self.w.admin, code="CC 102", title="Both",
                             lecture_units=3, lab_units=1)
        self.assertEqual(error.fields, {"lecture_units": "exclusive", "lab_units": "exclusive"})
        self.assertFalse(Subject.objects.filter(code="CC 102").exists())
        for units in (31, -1, "1.25", True, "abc", [3], float("nan")):
            with self.subTest(units=units):
                self.invalid("lecture_units", cfg.create_subject, actor=self.w.admin, code="GE 99", title="T",
                             lecture_units=units)
        with self.assertRaises(IntegrityError), transaction.atomic():  # database CHECK backstop
            Subject.objects.filter(pk=lecture["subject_id"]).update(lab_units=Decimal("1.0"))
        with self.assertRaises(IntegrityError), transaction.atomic():
            Subject.objects.filter(pk=lab["subject_id"]).update(lab_units=Decimal("45.0"))
        self.conflict("code_exists", cfg.create_subject, actor=self.w.admin, code="CC 101", title="Copy")
        with self.assertRaises(TypeError):
            cfg.create_subject(actor=self.w.admin, code="GE 5", title="X", classification="General")  # retired field

    def test_partial_updates_validate_the_effective_final_values(self):
        lab = cfg.create_subject(actor=self.w.admin, code="CC 103L", title="Programming 2 Laboratory", lab_units=1)
        sid = lab["subject_id"]
        error = self.invalid("lab_units", cfg.update_subject, actor=self.w.admin, subject_id=sid, lecture_units=3,
                             expected_version=1)  # the stored lab unit would remain: both -> refused
        self.assertEqual(error.fields["lecture_units"], "exclusive")
        updated = cfg.update_subject(actor=self.w.admin, subject_id=sid, title="Programming 2 Lab", expected_version=1)
        self.assertEqual((updated["code"], updated["title"], updated["lab_units"], updated["version"]),
                         ("CC 103L", "Programming 2 Lab", "1.0", 2))  # omitted fields keep their values
        switched = cfg.update_subject(actor=self.w.admin, subject_id=sid, lecture_units="2.5", lab_units=None,
                                      expected_version=2)
        self.assertEqual((switched["lecture_units"], switched["lab_units"]), ("2.5", None))
        cleared = cfg.update_subject(actor=self.w.admin, subject_id=sid, lecture_units=None, expected_version=3)
        self.assertEqual((cleared["lecture_units"], cleared["lab_units"]), (None, None))
        self.conflict("no_change", cfg.update_subject, actor=self.w.admin, subject_id=sid, expected_version=4)
        self.conflict("stale_version", cfg.update_subject, actor=self.w.admin, subject_id=sid, title="X",
                      expected_version=1)
        audit = AcademicConfigurationAuditLog.objects.filter(entity_type="subject", entity_id=sid).order_by("pk").last()
        self.assertEqual((audit.old_value["lecture_units"], audit.new_value["lecture_units"]), ("2.5", None))

    def test_ac_r01_one_numeric_unit_policy_without_rounding(self):
        """AC-R01: the numeric inputs send text; the backend domain is 0-30 with one decimal place
        (DECIMAL(3,1) + CHECK academic_subjects_units_range). Nothing is rounded or narrowed."""
        accepted = {"3": "3.0", 3: "3.0", "1.5": "1.5", 1.5: "1.5", "0": "0.0", 0: "0.0", "30": "30.0",
                    " 2.5 ": "2.5", "3.10": "3.1", "0.5": "0.5", "12.5": "12.5"}
        for n, (raw, stored) in enumerate(accepted.items()):
            with self.subTest(raw=raw):
                made = cfg.create_subject(actor=self.w.admin, code=f"UNIT {n}", title="T", lecture_units=raw)
                self.assertEqual((made["lecture_units"], made["lab_units"]), (stored, None))
        refused = {"3.15": "precision", 3.15: "precision", "0.05": "precision", "30.1": "out_of_range",
                   "31": "out_of_range", 100: "out_of_range", "-1": "out_of_range", -0.5: "out_of_range",
                   "-0": "out_of_range", "abc": "invalid", "1e1": "invalid", "+3": "invalid", "3 .5": "invalid",
                   "3,5": "invalid", ".5": "invalid", "5.": "invalid", True: "invalid"}
        for raw, code in refused.items():
            with self.subTest(raw=raw):
                error = self.invalid("lab_units", cfg.create_subject, actor=self.w.admin, code="UNIT X", title="T",
                                     lab_units=raw)
                self.assertEqual(error.fields, {"lab_units": code})
        self.invalid("lab_units", cfg.create_subject, actor=self.w.admin, code="UNIT X", title="T", lab_units=[3])
        self.assertFalse(Subject.objects.filter(code="UNIT X").exists())
        empty = cfg.create_subject(actor=self.w.admin, code="UNIT E", title="T", lecture_units="", lab_units="  ")
        self.assertEqual((empty["lecture_units"], empty["lab_units"]), (None, None))  # empty -> NULL, never zero
        self.assertTrue(Subject.objects.filter(code="UNIT E", lecture_units__isnull=True, lab_units__isnull=True).exists())
        # Zero is a recorded value, so it still excludes the other component.
        error = self.invalid("lecture_units", cfg.create_subject, actor=self.w.admin, code="UNIT Z", title="T",
                             lecture_units="0", lab_units="1")
        self.assertEqual(error.fields, {"lecture_units": "exclusive", "lab_units": "exclusive"})
        zero = Subject.objects.get(code="UNIT 4")
        self.assertEqual(zero.lecture_units, Decimal("0.0"))
        self.invalid("lab_units", cfg.update_subject, actor=self.w.admin, subject_id=zero.pk, lab_units="1",
                     expected_version=1)  # partial update: the stored 0.0 lecture units remain -> both
        # Legitimate existing values are preserved by unrelated edits (no rounding, no rewrite).
        kept = cfg.update_subject(actor=self.w.admin, subject_id=Subject.objects.get(code="UNIT 9").pk, title="Kept",
                                  expected_version=1)
        self.assertEqual((kept["title"], kept["lecture_units"]), ("Kept", "0.5"))

    def test_referenced_subjects_keep_their_definition_and_cannot_be_deleted(self):
        plan = build_plan(self.w)
        sid = plan["math"]["subject_id"]
        self.conflict("in_use", cfg.update_subject, actor=self.w.admin, subject_id=sid, title="Renamed", expected_version=1)
        self.conflict("in_use", cfg.update_subject, actor=self.w.admin, subject_id=sid, lecture_units=4,
                      expected_version=1)
        self.conflict("in_use", cfg.delete_subject, actor=self.w.admin, subject_id=sid, expected_version=1)
        free = cfg.create_subject(actor=self.w.admin, code="GE 02", title="Readings in Philippine History", lecture_units=3)
        self.assertTrue(free["can_delete"])
        cfg.delete_subject(actor=self.w.admin, subject_id=free["subject_id"], expected_version=1)
        self.assertFalse(Subject.objects.filter(pk=free["subject_id"]).exists())
        retired = cfg.set_subject_status(actor=self.w.admin, subject_id=sid, status="Retired", expected_version=1)
        self.assertEqual(retired["status"], "Retired")
        self.assertEqual([s["code"] for s in cfg.list_subjects(actor=self.w.admin, q="laboratory")["results"]], ["IT 102L"])
        self.assertEqual([s["code"] for s in cfg.list_subjects(actor=self.w.admin, q="102")["results"]], ["IT 102", "IT 102L"])

    def test_referenced_subject_mis_edit_is_audited_and_independent_of_offerings(self):
        plan = build_plan(self.w)
        subject_id = plan["math"]["subject_id"]
        offering = cfg.create_offering(actor=self.w.admin, semester_id=plan["first"],
                                       section_id=plan["section"]["section_id"],
                                       curriculum_subject_id=plan["entries"]["MATH 101"], mis_code="010021")
        edited = cfg.update_subject(actor=self.w.admin, subject_id=subject_id, mis_code="00aB-01", expected_version=1)
        self.assertEqual((edited["mis_code"], edited["version"], edited["lecture_units"]), ("00aB-01", 2, "3.0"))
        self.conflict("in_use", cfg.update_subject, actor=self.w.admin, subject_id=subject_id, expected_version=2,
                      title="Would alter the definition", mis_code="Could-Not-Save")
        self.conflict("stale_version", cfg.update_subject, actor=self.w.admin, subject_id=subject_id, expected_version=1,
                      mis_code="Stale")
        self.assertEqual(Subject.objects.get(pk=subject_id).mis_code, "00aB-01")
        self.assertEqual(cfg.get_offering(actor=self.w.admin, offering_id=offering["offering_id"]), offering)
        audit = AcademicConfigurationAuditLog.objects.get(action="academic.subject.update", entity_id=subject_id)
        self.assertEqual((audit.old_value["mis_code"], audit.new_value["mis_code"]), (None, "00aB-01"))


# ---- Sections -------------------------------------------------------------------------------------

@override_settings(**CONFIG)
class SectionTests(Base):
    def test_canonical_letter_derived_name_and_uniqueness(self):
        course = cfg.create_course(actor=self.w.admin, code="BSIT", name="Information Technology")
        cid = course["course_id"]
        made = [cfg.create_section(actor=self.w.admin, course_id=cid, year_level=year, section_letter=letter)
                for year, letter in ((1, "A"), (1, "b"), (2, "A"), (3, "C"), (4, "D"))]
        self.assertEqual([s["name"] for s in made], ["BSIT - 1A", "BSIT - 1B", "BSIT - 2A", "BSIT - 3C", "BSIT - 4D"])
        self.assertEqual((made[1]["section_letter"], made[1]["short_name"], made[1]["legacy_name"]), ("B", "1B", None))
        self.conflict("section_exists", cfg.create_section, actor=self.w.admin, course_id=cid, year_level=1,
                      section_letter="a")
        for letter in ("E", "", "AB", "1", 1, None, "Z"):
            with self.subTest(letter=letter):
                self.invalid("section_letter", cfg.create_section, actor=self.w.admin, course_id=cid, year_level=1,
                             section_letter=letter)
        for level in (0, 7, "1", True):
            with self.subTest(level=level):
                self.invalid("year_level", cfg.create_section, actor=self.w.admin, course_id=cid, year_level=level,
                             section_letter="A")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Section.objects.create(course_id=cid, year_level=1, section_letter="A", created_by=self.w.admin)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Section.objects.create(course_id=cid, year_level=5, section_letter="E", created_by=self.w.admin)
        with self.assertRaises(services.AcademicPeriodNotFound):
            cfg.create_section(actor=self.w.admin, course_id=999_999, year_level=1, section_letter="A")

    def test_search_filters_edit_and_protection(self):
        it = cfg.create_course(actor=self.w.admin, code="BSIT", name="Information Technology")
        ed = cfg.create_course(actor=self.w.admin, code="BSED", name="Education")
        for course, year, letter in ((it, 1, "A"), (it, 1, "B"), (it, 2, "A"), (ed, 1, "A")):
            cfg.create_section(actor=self.w.admin, course_id=course["course_id"], year_level=year, section_letter=letter)
        names = lambda **q: [s["name"] for s in cfg.list_sections(actor=self.w.admin, **q)["results"]]  # noqa: E731
        self.assertEqual(names(q="BSIT - 1A"), ["BSIT - 1A"])
        self.assertEqual(names(q="1a"), ["BSED - 1A", "BSIT - 1A"])
        self.assertEqual(names(q="BSIT 1"), ["BSIT - 1A", "BSIT - 1B"])
        self.assertEqual(names(q="education"), ["BSED - 1A"])
        self.assertEqual(names(course_id=it["course_id"], year_level=2), ["BSIT - 2A"])
        target = cfg.list_sections(actor=self.w.admin, q="BSIT - 1B")["results"][0]
        moved = cfg.update_section(actor=self.w.admin, section_id=target["section_id"], year_level=1, section_letter="C",
                                   expected_version=1)
        self.assertEqual((moved["name"], moved["section_id"]), ("BSIT - 1C", target["section_id"]))
        self.conflict("section_exists", cfg.update_section, actor=self.w.admin, section_id=target["section_id"],
                      year_level=1, section_letter="A", expected_version=2)

    def test_used_sections_are_protected(self):
        plan = build_plan(self.w)
        sid = plan["section"]["section_id"]
        self.assertEqual(plan["section"]["name"], "BSIT - 1A")
        cfg.create_offering(actor=self.w.admin, semester_id=plan["first"], section_id=sid,
                            curriculum_subject_id=plan["entries"]["MATH 101"], mis_code="10024")
        self.conflict("in_use", cfg.update_section, actor=self.w.admin, section_id=sid, year_level=1, section_letter="B",
                      expected_version=1)
        self.conflict("in_use", cfg.delete_section, actor=self.w.admin, section_id=sid, expected_version=1)
        self.assertEqual(cfg.set_section_status(actor=self.w.admin, section_id=sid, status="Retired",
                                                expected_version=1)["status"], "Retired")

    def test_adviser_can_change_on_a_referenced_section_without_affecting_its_history(self):
        plan = build_plan(self.w)
        sid = plan["section"]["section_id"]
        offering = cfg.create_offering(actor=self.w.admin, semester_id=plan["first"], section_id=sid,
                                       curriculum_subject_id=plan["entries"]["MATH 101"], mis_code="10024")
        teaching.assign_instructor(actor=self.w.admin, offering_id=offering["offering_id"],
                                   instructor_account_id=self.w.instructor.pk, expected_assignment_id=None)
        before = cfg.get_offering(actor=self.w.admin, offering_id=offering["offering_id"])
        edited = cfg.update_section(actor=self.w.admin, section_id=sid, year_level=1, section_letter="A",
                                    adviser_account_id=self.w.instructor2.pk, expected_version=1)
        self.assertEqual((edited["name"], edited["adviser"]["account_id"], edited["version"], edited["can_delete"]),
                         ("BSIT - 1A", self.w.instructor2.pk, 2, False))
        self.conflict("stale_version", cfg.update_section, actor=self.w.admin, section_id=sid, year_level=1,
                      section_letter="A", adviser_account_id=None, expected_version=1)
        self.conflict("in_use", cfg.update_section, actor=self.w.admin, section_id=sid, year_level=1,
                      section_letter="B", adviser_account_id=None, expected_version=2)
        self.conflict("in_use", cfg.delete_section, actor=self.w.admin, section_id=sid, expected_version=2)
        self.assertEqual(cfg.get_offering(actor=self.w.admin, offering_id=offering["offering_id"]), before)
        self.assertEqual(Section.objects.get(pk=sid).adviser_id, self.w.instructor2.pk)
        audit = AcademicConfigurationAuditLog.objects.get(action="academic.section.update", entity_id=sid)
        self.assertEqual((audit.old_value["adviser_account_id"], audit.new_value["adviser_account_id"]),
                         (None, self.w.instructor2.pk))

    def test_deleting_the_adviser_account_keeps_the_class_section_and_its_audit(self):
        plan = build_plan(self.w)
        sid = plan["section"]["section_id"]
        cfg.update_section(actor=self.w.admin, section_id=sid, year_level=1, section_letter="A",
                           adviser_account_id=self.w.instructor2.pk, expected_version=1)
        adviser_id = self.w.instructor2.pk
        with self.assertRaises(IntegrityError), transaction.atomic():
            Section.objects.filter(pk=sid).update(adviser_id=cfg.MAX_ID)
        with self.assertRaises(ProtectedError):
            Account.objects.get(pk=adviser_id).delete()  # the existing role relationship still protects the account
        AccountRole.objects.filter(account_id=adviser_id).delete()
        Account.objects.get(pk=adviser_id).delete()
        self.assertIsNone(Section.objects.get(pk=sid).adviser_id)
        audit = AcademicConfigurationAuditLog.objects.get(action="academic.section.update", entity_id=sid)
        self.assertEqual(audit.new_value["adviser_account_id"], adviser_id)


# ---- Curricula ------------------------------------------------------------------------------------

@override_settings(**CONFIG)
class CurriculumTests(Base):
    def setUp(self):
        self.course = cfg.create_course(actor=self.w.admin, code="BSIT", name="Information Technology")
        cid = self.course["course_id"]
        self.s1a = cfg.create_section(actor=self.w.admin, course_id=cid, year_level=1, section_letter="A")
        self.s1b = cfg.create_section(actor=self.w.admin, course_id=cid, year_level=1, section_letter="B")
        self.s2a = cfg.create_section(actor=self.w.admin, course_id=cid, year_level=2, section_letter="A")
        spec = {"CC 101": (3, None), "CC 102": (3, None), "CC 102L": (None, 1), "GE 01": (3, None), "NSTP 1": (None, None),
                "CC 103": (3, None), "CC 103L": (None, 1), "GE 02": (3, None), "IT 201": (3, None)}
        self.s = {code: cfg.create_subject(actor=self.w.admin, code=code, title=f"{code} title", lecture_units=lec,
                                           lab_units=lab)["subject_id"] for code, (lec, lab) in spec.items()}

    def ids(self, *codes):
        return [self.s[c] for c in codes]

    def create(self, section=None, label="BSIT Curriculum 2026", first=("CC 101", "CC 102", "CC 102L", "GE 01", "NSTP 1"),
               second=("CC 103", "CC 103L", "GE 02")):
        return cfg.create_curriculum(actor=self.w.admin, section_id=(section or self.s1a)["section_id"], label=label,
                                     first_term_subject_ids=self.ids(*first), second_term_subject_ids=self.ids(*second))

    def test_direct_creation_is_published_usable_and_reusable_by_equivalent_sections(self):
        cur = self.create()
        self.assertEqual((cur["status"], cur["year_level"], cur["course"]["code"], cur["first_count"], cur["second_count"],
                          cur["legacy_course_wide"], cur["effective_start_year"]),
                         ("Published", 1, "BSIT", 5, 3, False, None))
        self.assertTrue(cur["published_at"])
        self.assertEqual([s["name"] for s in cur["applicable_sections"]], ["BSIT - 1A", "BSIT - 1B"])  # reused, not copied
        lab = [e for e in cur["entries"] if e["subject"]["code"] in ("CC 102", "CC 102L")]
        self.assertEqual([(e["subject"]["lecture_units"], e["subject"]["lab_units"]) for e in lab],
                         [("3.0", None), (None, "1.0")])  # lecture and laboratory independently selected
        year = services.create_school_year(actor=self.w.admin, start_year=2026)
        first = year["semesters"][0]["semester_id"]
        for section in (self.s1a, self.s1b):  # immediately usable, no publication step
            preview = cfg.generation_preview(actor=self.w.admin, semester_id=first, section_id=section["section_id"],
                                             curriculum_id=cur["curriculum_id"])
            self.assertEqual([r["subject"]["code"] for r in preview["rows"]], ["CC 101", "CC 102", "CC 102L", "GE 01",
                                                                               "NSTP 1"])
        self.assertEqual(CurriculumVersion.objects.count(), 1)
        audit = AcademicConfigurationAuditLog.objects.get(action="academic.curriculum.create")
        self.assertEqual((audit.new_value["year_level"], audit.new_value["status"]), (1, "Published"))

    def test_invalid_entries_roll_back_the_whole_curriculum(self):
        cfg.set_subject_status(actor=self.w.admin, subject_id=self.s["GE 02"], status="Inactive", expected_version=1)
        before = (CurriculumVersion.objects.count(), CurriculumSubject.objects.count())
        error = self.conflict("not_available", self.create)
        self.assertEqual(error.details, ("GE 02",))
        self.invalid("first_term_subject_ids", cfg.create_curriculum, actor=self.w.admin, section_id=self.s1a["section_id"],
                     label="X", first_term_subject_ids=self.ids("CC 101", "CC 101"), second_term_subject_ids=self.ids("CC 103"))
        self.invalid("first_term_subject_ids", cfg.create_curriculum, actor=self.w.admin, section_id=self.s1a["section_id"],
                     label="X", first_term_subject_ids=[], second_term_subject_ids=[])
        with self.assertRaises(services.AcademicPeriodNotFound):
            cfg.create_curriculum(actor=self.w.admin, section_id=self.s1a["section_id"], label="X",
                                  first_term_subject_ids=[self.s["CC 101"], 999_999],
                                  second_term_subject_ids=self.ids("CC 103"))
        self.assertEqual(before, (CurriculumVersion.objects.count(), CurriculumSubject.objects.count()))
        with patch.object(cfg, "audit", side_effect=RuntimeError("audit down")), self.assertRaises(RuntimeError):
            self.create(second=("CC 103",))
        self.assertEqual(before, (CurriculumVersion.objects.count(), CurriculumSubject.objects.count()))

    def test_ac_r02_every_plan_needs_both_semesters(self):
        before = (CurriculumVersion.objects.count(), CurriculumSubject.objects.count())
        for first, second, missing in ((("CC 101",), (), {"second_term_subject_ids"}),
                                       ((), ("CC 103",), {"first_term_subject_ids"}),
                                       ((), (), {"first_term_subject_ids", "second_term_subject_ids"})):
            with self.subTest(first=first, second=second):
                error = self.invalid(sorted(missing)[0], self.create, first=first, second=second)
                self.assertEqual(set(error.fields), missing)
                self.assertEqual(set(error.fields.values()), {"required"})
        self.assertEqual(before, (CurriculumVersion.objects.count(), CurriculumSubject.objects.count()))  # nothing partial
        cur = self.create(first=("CC 101",), second=("CC 103",))
        self.assertEqual((cur["first_count"], cur["second_count"]), (1, 1))
        other_year = self.create(section=self.s2a, first=("IT 201",), second=("GE 02",))
        self.invalid("second_term_subject_ids", cfg.update_curriculum, actor=self.w.admin,
                     curriculum_id=cur["curriculum_id"], label="Edited", first_term_subject_ids=self.ids("CC 101"),
                     second_term_subject_ids=[], expected_version=1)  # editing applies the same rule
        self.assertEqual(cfg.get_curriculum(actor=self.w.admin, curriculum_id=cur["curriculum_id"])["version"], 1)
        refreshed = cfg.get_curriculum(actor=self.w.admin, curriculum_id=other_year["curriculum_id"])
        self.assertEqual((refreshed["first_count"], refreshed["second_count"], refreshed["version"]), (1, 1, 1))
        # An existing one-semester plan (created before AC-R02) is kept and still listed, never rewritten.
        legacy = CurriculumVersion.objects.create(course_id=self.course["course_id"], year_level=1, label="Legacy one term",
                                                  status="Published", published_at=timezone.now(), created_by=self.w.admin)
        CurriculumSubject.objects.create(curriculum=legacy, subject_id=self.s["CC 101"], year_level=1, term=1)
        listed = cfg.get_curriculum(actor=self.w.admin, curriculum_id=legacy.pk)
        self.assertEqual((listed["first_count"], listed["second_count"], listed["status"]), (1, 0, "Published"))
        self.assertEqual(CurriculumSubject.objects.filter(curriculum=legacy).count(), 1)

    def test_year_level_plans_are_separate_and_labels_unique_per_course_and_year(self):
        year1 = self.create()
        self.conflict("label_exists", self.create, label="bsit curriculum 2026")
        self.conflict("label_exists", self.create, section=self.s1b, label="BSIT Curriculum 2026")  # same year level
        year2 = self.create(section=self.s2a, first=("IT 201",), second=("GE 02",))  # AC-R02: both semesters
        self.assertEqual((year2["year_level"], year2["label"], year2["first_count"]), (2, "BSIT Curriculum 2026", 1))
        refreshed = cfg.get_curriculum(actor=self.w.admin, curriculum_id=year1["curriculum_id"])
        self.assertEqual((refreshed["first_count"], refreshed["second_count"], refreshed["version"]), (5, 3, 1))
        listing = cfg.list_curricula(actor=self.w.admin, year_level=2)["results"]
        self.assertEqual([(c["label"], c["year_level"]) for c in listing], [("BSIT Curriculum 2026", 2)])

    def test_same_subject_in_another_semester_plan_and_database_uniqueness(self):
        cur = self.create(first=("NSTP 1",), second=("NSTP 1",))
        self.assertEqual((cur["first_count"], cur["second_count"]), (1, 1))
        with self.assertRaises(IntegrityError), transaction.atomic():
            CurriculumSubject.objects.create(curriculum_id=cur["curriculum_id"], subject_id=self.s["NSTP 1"],
                                             year_level=1, term=1)

    def test_unreferenced_curricula_can_be_edited_and_deleted(self):
        cur = self.create()
        cid = cur["curriculum_id"]
        edited = cfg.update_curriculum(actor=self.w.admin, curriculum_id=cid, label="BSIT Curriculum 2026 Rev",
                                       first_term_subject_ids=self.ids("CC 101", "GE 01"),
                                       second_term_subject_ids=self.ids("CC 103"), expected_version=1)
        self.assertEqual((edited["label"], edited["first_count"], edited["second_count"], edited["version"]),
                         ("BSIT Curriculum 2026 Rev", 2, 1, 2))
        self.conflict("stale_version", cfg.update_curriculum, actor=self.w.admin, curriculum_id=cid, label="X",
                      first_term_subject_ids=self.ids("CC 101"), second_term_subject_ids=self.ids("CC 103"), expected_version=1)
        self.conflict("no_change", cfg.update_curriculum, actor=self.w.admin, curriculum_id=cid,
                      label="BSIT Curriculum 2026 Rev", first_term_subject_ids=self.ids("GE 01", "CC 101"),
                      second_term_subject_ids=self.ids("CC 103"), expected_version=2)
        self.assertEqual(cfg.delete_curriculum(actor=self.w.admin, curriculum_id=cid, expected_version=2),
                         {"deleted": True, "curriculum_id": cid})
        self.assertFalse(CurriculumSubject.objects.filter(curriculum_id=cid).exists())
        self.assertEqual(list(AcademicConfigurationAuditLog.objects.filter(entity_type="curriculum", entity_id=cid)
                              .order_by("pk").values_list("action", flat=True)),
                         ["academic.curriculum.create", "academic.curriculum.update", "academic.curriculum.delete"])

    def test_referenced_curricula_are_protected_and_replaced_by_a_new_version(self):
        cur = self.create()
        cid = cur["curriculum_id"]
        year = services.create_school_year(actor=self.w.admin, start_year=2026)
        first = year["semesters"][0]["semester_id"]
        entry = next(e for e in cur["entries"] if e["subject"]["code"] == "CC 101")
        offering = cfg.create_offering(actor=self.w.admin, semester_id=first, section_id=self.s1a["section_id"],
                                       curriculum_subject_id=entry["curriculum_subject_id"], mis_code="10024")
        self.conflict("in_use", cfg.update_curriculum, actor=self.w.admin, curriculum_id=cid, label="X",
                      first_term_subject_ids=self.ids("CC 101"), second_term_subject_ids=self.ids("CC 103"), expected_version=1)
        self.conflict("in_use", cfg.delete_curriculum, actor=self.w.admin, curriculum_id=cid, expected_version=1)
        retired = cfg.retire_curriculum(actor=self.w.admin, curriculum_id=cid, expected_version=1, confirmed=True)
        self.assertEqual((retired["status"], retired["can_edit"], retired["offering_count"]), ("Superseded", False, 1))
        self.assertTrue(SubjectOffering.objects.filter(pk=offering["offering_id"]).exists())  # history preserved
        replacement = self.create(label="BSIT Curriculum 2027", first=("CC 101", "CC 102"))
        self.assertEqual(replacement["status"], "Published")
        with self.assertRaises(cfg.ConfigurationConflict) as caught:
            cfg.generation_preview(actor=self.w.admin, semester_id=first, section_id=self.s1b["section_id"],
                                   curriculum_id=cid)
        self.assertEqual(caught.exception.reason, "not_published")
        self.assertEqual([c["label"] for c in cfg.applicable_curricula(actor=self.w.admin,
                                                                       section_id=self.s1b["section_id"])["results"]],
                         ["BSIT Curriculum 2027"])

    def test_legacy_course_wide_versions_keep_working_but_are_never_edited_in_place(self):
        legacy = CurriculumVersion.objects.create(course_id=self.course["course_id"], label="2018", status="Draft",
                                                  effective_start_year=2018, created_by=self.w.admin)
        CurriculumSubject.objects.create(curriculum=legacy, subject_id=self.s["CC 101"], year_level=1, term=1)
        CurriculumSubject.objects.create(curriculum=legacy, subject_id=self.s["IT 201"], year_level=2, term=1)
        CurriculumSubject.objects.create(curriculum=legacy, subject_id=self.s["CC 101"], year_level=2, term=2)  # 0005
        published = cfg.publish_curriculum(actor=self.w.admin, curriculum_id=legacy.pk, expected_version=1, confirmed=True)
        self.assertEqual((published["status"], published["legacy_course_wide"], published["effective_start_year"],
                          [p["year_level"] for p in published["plans"]]), ("Published", True, 2018, [1, 2]))
        self.conflict("legacy_curriculum", cfg.update_curriculum, actor=self.w.admin, curriculum_id=legacy.pk, label="X",
                      first_term_subject_ids=self.ids("CC 101"), second_term_subject_ids=self.ids("CC 103"), expected_version=2)
        self.conflict("label_exists", self.create, label="2018")  # never ambiguous with a course-wide label
        for section in (self.s1a, self.s2a):
            self.assertEqual([c["label"] for c in cfg.applicable_curricula(actor=self.w.admin,
                                                                           section_id=section["section_id"])["results"]],
                             ["2018"])


# ---- Subject offerings ----------------------------------------------------------------------------

@override_settings(**CONFIG)
class OfferingTests(Base):
    def setUp(self):
        self.p = build_plan(self.w)
        self.sid = self.p["section"]["section_id"]
        self.cid = self.p["curriculum"]["curriculum_id"]

    def generate(self, rows, semester=None, section=None, curriculum=None):
        return cfg.generate_offerings(actor=self.w.admin, semester_id=semester or self.p["second"],
                                      section_id=section or self.sid, curriculum_id=curriculum or self.cid, rows=rows)

    def rows(self, *pairs):
        return [{"curriculum_subject_id": self.p["entries"][code], "mis_code": mis} for code, mis in pairs]

    def test_preview_and_atomic_generation_preserve_mis_codes(self):
        preview = cfg.generation_preview(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid,
                                         curriculum_id=self.cid)
        self.assertEqual(([r["subject"]["code"] for r in preview["rows"]], preview["pending_count"], preview["can_generate"]),
                         (["IT 102", "IT 102L"], 2, True))
        first = cfg.generation_preview(actor=self.w.admin, semester_id=self.p["first"], section_id=self.sid,
                                       curriculum_id=self.cid)
        self.assertEqual([r["subject"]["code"] for r in first["rows"]], ["MATH 101"])  # semester-specific subjects
        result = self.generate(self.rows(("IT 102", "0010021"), ("IT 102L", "10027")))
        self.assertEqual(result["created"], 2)
        self.assertEqual(sorted(SubjectOffering.objects.values_list("mis_code", flat=True)), ["0010021", "10027"])
        again = cfg.generation_preview(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid,
                                       curriculum_id=self.cid)
        self.assertEqual((again["pending_count"], again["rows"][0]["existing_offering"]["mis_code"]), (0, "0010021"))
        self.conflict("offering_exists", self.generate, self.rows(("IT 102", "20021")))
        self.assertEqual(AcademicConfigurationAuditLog.objects.filter(action="academic.offering.create").count(), 2)

    def test_any_invalid_row_refuses_the_whole_batch(self):
        before = SubjectOffering.objects.count()
        error = self.invalid("rows.1.mis_code", self.generate, self.rows(("IT 102", "10021"), ("IT 102L", "bad code!")))
        self.assertNotIn("rows.0.mis_code", error.fields)
        self.invalid("rows.0.mis_code", self.generate, self.rows(("IT 102", "  "), ("IT 102L", "10027")))
        self.invalid("rows", self.generate, self.rows(("IT 102", "10021"), ("IT 102L", "10021")))
        self.invalid("rows", self.generate, [])
        self.conflict("reference_mismatch", self.generate, self.rows(("IT 102", "10021"), ("MATH 101", "10022")))
        self.assertEqual(SubjectOffering.objects.count(), before)
        cfg.create_offering(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid,
                            curriculum_subject_id=self.p["entries"]["IT 102"], mis_code="10021")
        other = cfg.create_section(actor=self.w.admin, course_id=self.p["course"]["course_id"], year_level=1,
                                   section_letter="B")
        error = self.conflict("mis_code_exists", self.generate, self.rows(("IT 102", "10022"), ("IT 102L", "10021")),
                              section=other["section_id"])
        self.assertEqual(error.details, ("10021",))
        self.assertEqual(SubjectOffering.objects.filter(section_id=other["section_id"]).count(), 0)  # nothing partial
        with self.assertRaises(IntegrityError), transaction.atomic():  # proposed per-semester MIS uniqueness
            SubjectOffering.objects.create(semester_id=self.p["second"], section_id=other["section_id"],
                                           curriculum_subject_id=self.p["entries"]["IT 102L"],
                                           subject_id=self.p["prog_lab"]["subject_id"], mis_code="10021",
                                           created_by=self.w.admin)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SubjectOffering.objects.create(semester_id=self.p["second"], section_id=other["section_id"],
                                           curriculum_subject_id=self.p["entries"]["IT 102L"],
                                           subject_id=self.p["prog_lab"]["subject_id"], mis_code="",
                                           created_by=self.w.admin)
        later = services.create_school_year(actor=self.w.admin, start_year=2027)["semesters"][1]["semester_id"]
        self.assertEqual(self.generate(self.rows(("IT 102", "10021"), ("IT 102L", "10027")), semester=later)["created"],
                         2)  # the same MIS code in another semester (proposed per-semester scope)

    def test_ac_r03_generation_covers_exactly_the_missing_prescribed_set(self):
        # Partially configured section: IT 102 already exists (individual creation stays available).
        existing = cfg.create_offering(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid,
                                       curriculum_subject_id=self.p["entries"]["IT 102"], mis_code="10024")
        preview = cfg.generation_preview(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid,
                                         curriculum_id=self.cid)
        self.assertEqual([(r["subject"]["code"], r["status"]) for r in preview["rows"]],
                         [("IT 102", "existing"), ("IT 102L", "missing")])
        self.assertEqual((preview["prescribed_count"], preview["pending_count"], preview["complete"],
                          preview["existing_without_instructor"], preview["can_generate"]), (2, 1, False, 1, True))
        self.assertEqual(preview["rows"][0]["existing_offering"]["mis_code"], "10024")
        # A client subset, an already generated subject or an empty batch never generates anything.
        self.conflict("offering_exists", self.generate, self.rows(("IT 102", "20024"), ("IT 102L", "10027")))
        other = cfg.create_section(actor=self.w.admin, course_id=self.p["course"]["course_id"], year_level=1,
                                   section_letter="B")
        error = self.conflict("incomplete_batch", self.generate, self.rows(("IT 102", "10031")),
                              section=other["section_id"])
        self.assertEqual(error.details, ("IT 102L",))
        self.invalid("rows", self.generate, [])
        made = self.generate(self.rows(("IT 102L", "10027")))
        self.assertEqual(made["created"], 1)
        self.assertEqual(SubjectOffering.objects.get(pk=existing["offering_id"]).mis_code, "10024")  # untouched
        done = cfg.generation_preview(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid,
                                      curriculum_id=self.cid)
        self.assertEqual((done["complete"], done["pending_count"], done["can_generate"]), (True, 0, False))
        self.assertEqual(done["existing_without_instructor"], 2)  # complete is NOT onboarding readiness
        self.conflict("offering_exists", self.generate, self.rows(("IT 102L", "10099")))  # no duplicates
        # A complete new section generates every prescribed subject in one batch.
        full = self.generate(self.rows(("IT 102", "10031"), ("IT 102L", "10032")), section=other["section_id"])
        self.assertEqual(full["created"], 2)
        self.assertEqual(SubjectOffering.objects.filter(semester_id=self.p["second"]).count(), 4)

    def test_ac_r03_stale_preview_and_retired_subjects_refuse_the_batch(self):
        preview = cfg.generation_preview(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid,
                                         curriculum_id=self.cid)
        rows = [{"curriculum_subject_id": r["curriculum_subject_id"], "mis_code": f"1004{n}"}
                for n, r in enumerate(preview["rows"])]
        cfg.create_offering(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid,  # someone else
                            curriculum_subject_id=self.p["entries"]["IT 102L"], mis_code="10050")
        self.conflict("offering_exists", self.generate, rows)  # the stale preview creates nothing
        cfg.set_subject_status(actor=self.w.admin, subject_id=self.p["prog"]["subject_id"], status="Inactive",
                               expected_version=1)
        blocked = cfg.generation_preview(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid,
                                         curriculum_id=self.cid)
        self.assertEqual((blocked["blockers"], blocked["unavailable_subjects"], blocked["can_generate"]),
                         (["not_available"], ["IT 102"], False))
        self.conflict("not_available", self.generate, self.rows(("IT 102", "10051")))

    def test_ac_r04_mis_codes_are_kept_as_entered_and_compared_case_insensitively(self):
        made = cfg.create_offering(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid,
                                   curriculum_subject_id=self.p["entries"]["IT 102"], mis_code="  0010-ab  ")
        self.assertEqual(made["mis_code"], "0010-ab")  # leading zeros and case kept; outer spaces removed
        other = cfg.create_section(actor=self.w.admin, course_id=self.p["course"]["course_id"], year_level=1,
                                   section_letter="B")
        error = self.conflict("mis_code_exists", self.generate, self.rows(("IT 102", "0010-AB"), ("IT 102L", "1")),
                              section=other["section_id"])
        self.assertEqual(error.details, ("0010-ab",))
        with self.assertRaises(IntegrityError), transaction.atomic():  # utf8mb4_unicode_ci UNIQUE(semester, mis_code)
            SubjectOffering.objects.create(semester_id=self.p["second"], section_id=other["section_id"],
                                           curriculum_subject_id=self.p["entries"]["IT 102"],
                                           subject_id=self.p["prog"]["subject_id"], mis_code="0010-AB",
                                           created_by=self.w.admin)
        self.invalid("rows", self.generate, self.rows(("IT 102", "x-1"), ("IT 102L", "X-1")), section=other["section_id"])
        for bad in ("10 021", "-10021", "10021-", "1002_1", "10021\u200b", "\uff2d10021\u00e9", "x" * 21, "", "   "):
            with self.subTest(bad=bad):
                self.invalid("mis_code", cfg.create_offering, actor=self.w.admin, semester_id=self.p["second"],
                             section_id=other["section_id"], curriculum_subject_id=self.p["entries"]["IT 102L"],
                             mis_code=bad)
        later = services.create_school_year(actor=self.w.admin, start_year=2027)["semesters"][1]["semester_id"]
        reused = self.generate(self.rows(("IT 102", "0010-ab"), ("IT 102L", "10027")), semester=later)
        self.assertEqual(reused["created"], 2)  # proposed per-semester scope: reuse in another semester
        self.assertEqual(SubjectOffering.objects.filter(mis_code="0010-ab").count(), 2)
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                           "AND TABLE_NAME = 'academic_subject_offerings' AND COLUMN_NAME = 'mis_code'")
            self.assertEqual(cursor.fetchone()[0], "utf8mb4_unicode_ci")

    def test_mis_input_policy_is_shared_by_bulk_individual_edit_and_search(self):
        second, first = self.p["second"], self.p["first"]
        for bad in ("１０２", "K-102", "áb-102", "ab‐102", "\ufeffab-102", "ab-102\u200b", "ab\n102", 102):
            with self.subTest(bad=bad):
                self.invalid("rows.0.mis_code", self.generate, self.rows(("IT 102", bad), ("IT 102L", "ab-103")))
                self.invalid("mis_code", cfg.create_offering, actor=self.w.admin, semester_id=first, section_id=self.sid,
                             curriculum_subject_id=self.p["entries"]["MATH 101"], mis_code=bad)
        made = self.generate(self.rows(("IT 102", "\x85ab-102\u3000"), ("IT 102L", "\xa0010021\u202f")))
        self.assertEqual([row["mis_code"] for row in made["results"]], ["ab-102", "010021"])
        individual = cfg.create_offering(actor=self.w.admin, semester_id=first, section_id=self.sid,
                                        curriculum_subject_id=self.p["entries"]["MATH 101"], mis_code="  AB-102  ")
        self.assertEqual(individual["mis_code"], "AB-102")  # same school year, different semester
        self.assertEqual(cfg.list_offerings(actor=self.w.admin, semester_id=second, q="\x85AB-102\u3000")["results"][0]["mis_code"],
                         "ab-102")
        self.invalid("q", cfg.list_offerings, actor=self.w.admin, semester_id=second, q="ＡＢ-１０２")

        legacy = SubjectOffering.objects.get(pk=made["results"][1]["offering_id"])
        for old in (None, " K-102 "):
            with self.subTest(old=old):
                SubjectOffering.objects.filter(pk=legacy.pk).update(mis_code=old)
                edit = dict(actor=self.w.admin, offering_id=legacy.pk, expected_mis_code=old)
                self.invalid("mis_code", cfg.update_offering, **edit, mis_code="ＮＥＷ-1")
                self.conflict("mis_code_exists", cfg.update_offering, **edit, mis_code=" AB-102 ")
                self.assertEqual(SubjectOffering.objects.get(pk=legacy.pk).mis_code, old)
                repaired = cfg.update_offering(**edit, mis_code="\u2003Ab-103\u00a0")
                self.assertEqual(repaired["mis_code"], "Ab-103")
        self.conflict("stale_version", cfg.update_offering, actor=self.w.admin, offering_id=legacy.pk,
                      mis_code="ab-104", expected_mis_code="AB-103")

    def test_mysql_mis_column_and_unique_index_define_identity(self):
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT DATABASE()")
            self.assertEqual(cursor.fetchone()[0], settings.REGISTRATION_TEST_DATABASE)
            cursor.execute("SELECT CHARACTER_SET_NAME, COLLATION_NAME, COLUMN_TYPE, IS_NULLABLE "
                           "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                           "AND TABLE_NAME = 'academic_subject_offerings' AND COLUMN_NAME = 'mis_code'")
            self.assertEqual(cursor.fetchone(), ("utf8mb4", "utf8mb4_unicode_ci", "varchar(20)", "YES"))
            cursor.execute("SELECT NON_UNIQUE, COLUMN_NAME, SUB_PART FROM information_schema.STATISTICS "
                           "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'academic_subject_offerings' "
                           "AND INDEX_NAME = 'academic_offerings_semester_mis_unique' ORDER BY SEQ_IN_INDEX")
            self.assertEqual(cursor.fetchall(), ((0, "semester_id", None), (0, "mis_code", None)))

        semester = self.p["second"]
        cfg.create_offering(actor=self.w.admin, semester_id=semester, section_id=self.sid,
                            curriculum_subject_id=self.p["entries"]["IT 102"], mis_code="ab-102")
        other = cfg.create_section(actor=self.w.admin, course_id=self.p["course"]["course_id"], year_level=1, section_letter="B")
        raw = dict(semester_id=semester, section_id=other["section_id"], curriculum_subject_id=self.p["entries"]["IT 102"],
                   subject_id=self.p["prog"]["subject_id"], created_by=self.w.admin)
        for equivalent in ("AB-102", "áb-102", "ａｂ-１０２", "ab-102 "):
            with self.subTest(equivalent=equivalent):
                self.assertTrue(SubjectOffering.objects.filter(semester_id=semester, mis_code=equivalent).exists())
                with self.assertRaises(IntegrityError), transaction.atomic():
                    SubjectOffering.objects.create(**raw, mis_code=equivalent)
        for distinct in (" ab-102", "ab102", "ab--102", "ab-0102", "ab‐102"):
            with self.subTest(distinct=distinct):
                made = SubjectOffering.objects.create(**raw, mis_code=distinct)
                self.assertEqual(SubjectOffering.objects.get(pk=made.pk).mis_code, distinct)
                made.delete()

        self.conflict("mis_code_exists", cfg.create_offering, actor=self.w.admin, semester_id=semester,
                      section_id=other["section_id"], curriculum_subject_id=raw["curriculum_subject_id"], mis_code="AB-102")
        error = self.conflict("mis_code_exists", cfg.write, self.w.admin, "offerings",
                              lambda _auth: SubjectOffering.objects.create(**raw, mis_code="AB-102"))
        self.assertIsInstance(error.__cause__, IntegrityError)  # real index error translated after rollback
        self.assertEqual(SubjectOffering.objects.count(), 1)

    def test_applicability_and_no_version_mixing(self):
        course = self.p["course"]["course_id"]
        s2a = cfg.create_section(actor=self.w.admin, course_id=course, year_level=2, section_letter="A")
        self.conflict("not_applicable", self.generate, self.rows(("IT 102", "10021")), section=s2a["section_id"])
        # CHANGED EXPECTATION (AC-R03): a client subset is no longer a generation; the individual action remains.
        cfg.create_offering(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid,
                            curriculum_subject_id=self.p["entries"]["IT 102"], mis_code="10021")
        newer = cfg.create_curriculum(actor=self.w.admin, section_id=self.sid, label="2027",
                                      first_term_subject_ids=[self.p["math"]["subject_id"]],
                                      second_term_subject_ids=[self.p["prog_lab"]["subject_id"]])
        lab_entry = next(e["curriculum_subject_id"] for e in newer["entries"] if e["subject"]["code"] == "IT 102L")
        self.conflict("version_mixing", cfg.generate_offerings, actor=self.w.admin, semester_id=self.p["second"],
                      section_id=self.sid, curriculum_id=newer["curriculum_id"],
                      rows=[{"curriculum_subject_id": lab_entry, "mis_code": "10027"}])
        self.conflict("version_mixing", cfg.create_offering, actor=self.w.admin, semester_id=self.p["second"],
                      section_id=self.sid, curriculum_subject_id=lab_entry, mis_code="10027")
        s1b = cfg.create_section(actor=self.w.admin, course_id=course, year_level=1, section_letter="B")
        self.assertEqual(cfg.generate_offerings(actor=self.w.admin, semester_id=self.p["second"], section_id=s1b["section_id"],
                                                curriculum_id=newer["curriculum_id"],
                                                rows=[{"curriculum_subject_id": lab_entry, "mis_code": "10028"}])["created"], 1)
        self.assertEqual([c["subject"]["code"] for c in cfg.offering_candidates(
            actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid)["results"]], ["IT 102L"])

    def test_individual_creation_edit_and_cancellation(self):
        self.invalid("mis_code", cfg.create_offering, actor=self.w.admin, semester_id=self.p["first"], section_id=self.sid,
                     curriculum_subject_id=self.p["entries"]["MATH 101"], mis_code=None)
        offering = cfg.create_offering(actor=self.w.admin, semester_id=self.p["first"], section_id=self.sid,
                                       curriculum_subject_id=self.p["entries"]["MATH 101"], mis_code="010024")
        oid = offering["offering_id"]
        self.assertEqual((offering["mis_code"], offering["assignment_status"], offering["ready_for_confirmation"],
                          offering["can_remove"], offering["section"]["name"]),
                         ("010024", "unassigned", False, True, "BSIT - 1A"))
        self.conflict("reference_mismatch", cfg.create_offering, actor=self.w.admin, semester_id=self.p["first"],
                      section_id=self.sid, curriculum_subject_id=self.p["entries"]["IT 102"], mis_code="1")
        edited = cfg.update_offering(actor=self.w.admin, offering_id=oid, mis_code="10024", expected_mis_code="010024")
        self.assertEqual(edited["mis_code"], "10024")
        self.conflict("stale_version", cfg.update_offering, actor=self.w.admin, offering_id=oid, mis_code="1",
                      expected_mis_code="010024")
        teaching.assign_instructor(actor=self.w.admin, offering_id=oid, instructor_account_id=self.w.instructor.pk,
                                   expected_assignment_id=None)
        self.conflict("offering_in_use", cfg.remove_offering, actor=self.w.admin, offering_id=oid)  # history kept
        other = cfg.create_section(actor=self.w.admin, course_id=self.p["course"]["course_id"], year_level=1,
                                   section_letter="B")
        spare = cfg.create_offering(actor=self.w.admin, semester_id=self.p["first"], section_id=other["section_id"],
                                    curriculum_subject_id=self.p["entries"]["MATH 101"], mis_code="10025")
        self.assertTrue(cfg.remove_offering(actor=self.w.admin, offering_id=spare["offering_id"])["deleted"])
        services.update_semester_dates(actor=self.w.admin, semester_id=self.p["first"], start_date="2026-08-10",
                                       end_date="2026-12-18", expected_version=1)
        with override_settings(WORKSPACE_ACADEMIC_PERIOD_TRANSITIONS_ENABLED=True):
            activate(self.w.admin, self.p["first"], source=bundle(offerings=dependencies.READY))
            close(self.w.admin, self.p["first"])
        self.conflict("period_closed", cfg.update_offering, actor=self.w.admin, offering_id=oid, mis_code="2",
                      expected_mis_code="10024")
        self.conflict("period_closed", cfg.create_offering, actor=self.w.admin, semester_id=self.p["first"],
                      section_id=other["section_id"], curriculum_subject_id=self.p["entries"]["MATH 101"], mis_code="3")

    def test_listing_search_filters_and_assignment_counts(self):
        self.generate(self.rows(("IT 102", "10021"), ("IT 102L", "10027")))
        it102 = SubjectOffering.objects.get(mis_code="10021")
        teaching.assign_instructor(actor=self.w.admin, offering_id=it102.pk, instructor_account_id=self.w.instructor.pk,
                                   expected_assignment_id=None)
        listing = cfg.list_offerings(actor=self.w.admin, semester_id=self.p["second"])
        self.assertEqual(listing["counts"], {"total": 2, "assigned": 1, "unassigned": 1})
        codes = lambda **q: [o["mis_code"] for o in cfg.list_offerings(  # noqa: E731
            actor=self.w.admin, semester_id=self.p["second"], **q)["results"]]
        self.assertEqual(codes(q="10027"), ["10027"])
        self.assertEqual(codes(q="laboratory"), ["10027"])
        self.assertEqual(codes(q="IT 102"), ["10021", "10027"])
        self.assertEqual(codes(q="WF1101-INST1"), ["10021"])  # instructor CTU-G ID
        self.assertEqual(codes(assignment="unassigned"), ["10027"])
        self.assertEqual(codes(section_id=self.sid, assignment="assigned"), ["10021"])
        self.invalid("assignment", cfg.list_offerings, actor=self.w.admin, semester_id=self.p["second"], assignment="all")

    def test_activation_needs_valid_mis_coded_offerings(self):
        services.update_semester_dates(actor=self.w.admin, semester_id=self.p["first"], start_date="2026-08-10",
                                       end_date="2026-12-18", expected_version=1)
        legacy = SubjectOffering.objects.create(semester_id=self.p["first"], section_id=self.sid,
                                                curriculum_subject_id=self.p["entries"]["MATH 101"],
                                                subject_id=self.p["math"]["subject_id"], created_by=self.w.admin)
        preview = lifecycle.activation_preview(actor=self.w.admin, semester_id=self.p["first"])
        self.assertEqual(preview["prerequisites"][2], {"key": "academic_offerings", "status": "missing",
                                                       "reason": "no_valid_offerings"})  # no MIS code: never usable
        SubjectOffering.objects.filter(pk=legacy.pk).update(mis_code="10024")
        preview = lifecycle.activation_preview(actor=self.w.admin, semester_id=self.p["first"])
        self.assertEqual([(c["key"], c["status"]) for c in preview["prerequisites"]],
                         [("valid_dates", "ready"), ("approved_fee", "unavailable"), ("academic_offerings", "ready")])
        cfg.set_section_status(actor=self.w.admin, section_id=self.sid, status="Inactive", expected_version=1)
        self.assertEqual(lifecycle.activation_preview(actor=self.w.admin, semester_id=self.p["first"])
                         ["prerequisites"][2]["status"], "missing")  # re-validated, never assumed


# ---- Instructor assignments -----------------------------------------------------------------------

@override_settings(**CONFIG)
class TeachingAssignmentTests(Base):
    def setUp(self):
        self.p = build_plan(self.w)
        self.offering = cfg.create_offering(actor=self.w.admin, semester_id=self.p["first"],
                                            section_id=self.p["section"]["section_id"],
                                            curriculum_subject_id=self.p["entries"]["MATH 101"], mis_code="10024")
        self.oid = self.offering["offering_id"]

    def assign(self, account, expected=None):
        return teaching.assign_instructor(actor=self.w.admin, offering_id=self.oid, instructor_account_id=account.pk,
                                          expected_assignment_id=expected)

    def sections(self, *letters):
        made = [cfg.create_section(actor=self.w.admin, course_id=self.p["course"]["course_id"], year_level=1,
                                   section_letter=letter)["section_id"] for letter in letters]
        return [cfg.create_offering(actor=self.w.admin, semester_id=self.p["first"], section_id=sid,
                                    curriculum_subject_id=self.p["entries"]["MATH 101"],
                                    mis_code=f"1002{n}")["offering_id"] for n, sid in enumerate(made, start=5)]

    def test_eligible_instructor_assignment_and_reassignment_keep_history(self):
        others = other_table_counts()
        first = self.assign(self.w.instructor)
        current = first["assignment"]
        self.assertEqual((current["instructor"]["ctug_id"], current["eligible"], first["ready_for_confirmation"]),
                         ("WF1101-INST1", True, True))
        self.conflict("assignment_changed", self.assign, self.w.instructor2, None)
        self.conflict("no_change", self.assign, self.w.instructor, current["assignment_id"])
        second = self.assign(self.w.instructor2, current["assignment_id"])
        history = teaching.assignment_history(actor=self.w.admin, offering_id=self.oid)["results"]
        self.assertEqual([(h["instructor"]["ctug_id"], h["status"], h["end_reason"]) for h in history],
                         [("WF1101-INST2", "Active", None), ("WF1101-INST1", "Ended", "replaced")])
        self.assertEqual(second["assignment"]["instructor"]["ctug_id"], "WF1101-INST2")
        with self.assertRaises(IntegrityError), transaction.atomic():
            TeachingAssignment.objects.create(offering_id=self.oid, instructor=self.w.instructor, active_slot=1,
                                              assigned_by=self.w.admin)
        self.assertEqual(other_table_counts(), others)  # no clearance, signatory or student record touched
        found = teaching.eligible_instructors(actor=self.w.admin, semester_id=self.p["first"])["results"]
        self.assertEqual([(a["ctug_id"], a["workload"]["offering_count"]) for a in found],
                         [("WF1101-INST1", 0), ("WF1101-INST2", 1)])
        self.assertEqual([a["ctug_id"] for a in teaching.eligible_instructors(actor=self.w.admin, q="inst2")["results"]],
                         ["WF1101-INST2"])

    def test_bulk_assignment_is_atomic_and_never_silently_reassigns(self):
        b, c = self.sections("B", "C")
        result = teaching.assign_offerings(actor=self.w.admin, instructor_account_id=self.w.instructor.pk,
                                           semester_id=self.p["first"], offering_ids=[self.oid, c])
        self.assertEqual(result["assigned"], 2)  # the same subject in different sections, one instructor
        self.conflict("already_assigned", teaching.assign_offerings, actor=self.w.admin,
                      instructor_account_id=self.w.instructor2.pk, semester_id=self.p["first"], offering_ids=[b, c])
        self.assertFalse(TeachingAssignment.objects.filter(offering_id=b).exists())  # rolled back
        other = cfg.create_offering(actor=self.w.admin, semester_id=self.p["second"],
                                    section_id=self.p["section"]["section_id"],
                                    curriculum_subject_id=self.p["entries"]["IT 102"], mis_code="10021")
        self.conflict("cross_semester", teaching.assign_offerings, actor=self.w.admin,
                      instructor_account_id=self.w.instructor2.pk, semester_id=self.p["first"],
                      offering_ids=[b, other["offering_id"]])
        self.invalid("offering_ids", teaching.assign_offerings, actor=self.w.admin,
                     instructor_account_id=self.w.instructor2.pk, semester_id=self.p["first"], offering_ids=[b, b])
        self.invalid("offering_ids", teaching.assign_offerings, actor=self.w.admin,
                     instructor_account_id=self.w.instructor2.pk, semester_id=self.p["first"], offering_ids=[])
        student = self.w.account("WF1101-STUA", "Student")
        self.conflict("instructor_ineligible", teaching.assign_offerings, actor=self.w.admin,
                      instructor_account_id=student.pk, semester_id=self.p["first"], offering_ids=[b])
        teaching.assign_offerings(actor=self.w.admin, instructor_account_id=self.w.instructor2.pk,
                                  semester_id=self.p["first"], offering_ids=[b])  # distinct MIS code, other instructor
        workloads = {r["ctug_id"]: (r["offering_count"], r["subject_count"]) for r in
                     teaching.instructor_workloads(actor=self.w.admin, semester_id=self.p["first"])["results"]}
        self.assertEqual(workloads, {"WF1101-INST1": (2, 1), "WF1101-INST2": (1, 1)})
        mine = teaching.instructor_offerings(actor=self.w.admin, semester_id=self.p["first"],
                                             instructor_account_id=self.w.instructor.pk)
        listing = {o["offering_id"]: o["assignment"]["assignment_id"] for o in
                   cfg.list_offerings(actor=self.w.admin, semester_id=self.p["first"], assignment="assigned")["results"]}
        self.assertEqual({o["offering_id"]: o["assignment"]["assignment_id"] for o in mine["results"]},
                         {k: v for k, v in listing.items() if k in (self.oid, c)})  # one source of truth
        self.assertEqual(AcademicConfigurationAuditLog.objects.filter(action="academic.teaching.assign").count(), 3)

    def test_ineligible_accounts_are_refused(self):
        cases = [self.w.account("WF1101-STUD", "Student"), self.w.account("WF1101-PEND", "Instructor", status="Pending"),
                 self.w.account("WF1101-SUSP", "Instructor", active=False),
                 self.w.account("WF1101-STAF", "Instructor", is_staff=True), self.w.account("WF1101-NONE")]
        for account in cases:
            with self.subTest(account=account.school_id):
                self.conflict("instructor_ineligible", self.assign, account)
        with self.assertRaises(services.AcademicPeriodNotFound):
            teaching.assign_instructor(actor=self.w.admin, offering_id=self.oid, instructor_account_id=999_999,
                                       expected_assignment_id=None)

    def test_revoked_eligibility_is_reported_and_blocks_onboarding_without_auto_changes(self):
        current = self.assign(self.w.instructor)["assignment"]
        AccountRole.objects.filter(account=self.w.instructor, role=self.w.roles["Instructor"]).delete()
        listing = cfg.list_offerings(actor=self.w.admin, semester_id=self.p["first"])["results"][0]
        self.assertEqual((listing["assignment"]["eligible"], listing["assignment_status"], listing["ready_for_confirmation"]),
                         (False, "ineligible", False))
        self.assertFalse(teaching.offering_ready_for_confirmation(SubjectOffering.objects.get(pk=self.oid)))
        self.assertEqual(TeachingAssignment.objects.get(pk=current["assignment_id"]).status, "Active")  # never auto-ended
        Account.objects.filter(pk=self.w.instructor2.pk).update(is_active=False)
        self.conflict("instructor_ineligible", self.assign, self.w.instructor2, current["assignment_id"])
        ended = teaching.end_assignment(actor=self.w.admin, offering_id=self.oid,
                                        expected_assignment_id=current["assignment_id"], reason_code="instructor_unavailable")
        self.assertIsNone(ended["assignment"])
        with self.assertRaises(services.AcademicPeriodInvalid):
            teaching.end_assignment(actor=self.w.admin, offering_id=self.oid, expected_assignment_id=current["assignment_id"],
                                    reason_code="because")

    def test_closed_periods_keep_their_teaching_history(self):
        current = self.assign(self.w.instructor)["assignment"]
        Semester.objects.filter(pk=self.p["first"]).update(status="Closed", activated_at=timezone.now(),
                                                           closed_at=timezone.now(), start_date="2026-08-10",
                                                           end_date="2026-12-18")
        self.conflict("period_closed", self.assign, self.w.instructor2, current["assignment_id"])
        self.conflict("period_closed", teaching.end_assignment, actor=self.w.admin, offering_id=self.oid,
                      expected_assignment_id=current["assignment_id"], reason_code="schedule_change")
        self.conflict("period_closed", teaching.assign_offerings, actor=self.w.admin,
                      instructor_account_id=self.w.instructor2.pk, semester_id=self.p["first"], offering_ids=[self.oid])


# ---- Authorization --------------------------------------------------------------------------------

@override_settings(**CONFIG)
class ConfigurationAuthorizationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.w = ConfigWorld()

    def denied(self, fn, reason="access_denied", **kwargs):
        before = AcademicConfigurationAuditLog.objects.count()
        with self.assertRaises(services.AcademicPeriodDenied) as caught:
            fn(**kwargs)
        self.assertEqual(caught.exception.reason, reason)
        self.assertEqual(AcademicConfigurationAuditLog.objects.count(), before)

    def test_student_instructor_and_treasurer_cannot_configure_anything(self):
        for role in ("Student", "Instructor", "Treasurer"):
            actor = self.w.account(f"WF1101-K{role[:3].upper()}", role)
            for fn, kwargs in ((cfg.create_course, dict(code="X1", name="X")), (cfg.list_courses, {}),
                               (cfg.create_subject, dict(code="X1", title="X")), (cfg.list_sections, {}),
                               (cfg.list_curricula, {}), (cfg.list_semesters, {}),
                               (teaching.eligible_instructors, {}),
                               (teaching.assign_offerings, dict(instructor_account_id=1, semester_id=1, offering_ids=[1])),
                               (cfg.generate_offerings, dict(semester_id=1, section_id=1, curriculum_id=1,
                                                             rows=[{"curriculum_subject_id": 1, "mis_code": "1"}]))):
                with self.subTest(role=role, fn=fn.__name__):
                    self.denied(fn, actor=actor, **kwargs)

    def test_each_area_uses_its_exact_code_and_deny_wins(self):
        self.w.deny_code(self.w.admin, "academic.courses.manage")
        self.denied(cfg.create_course, actor=self.w.admin, code="BSIT", name="IT")
        self.denied(cfg.list_curricula, actor=self.w.admin)  # curricula use the courses code
        subject = cfg.create_subject(actor=self.w.admin, code="GE 1", title="Self")  # a different exact code
        self.assertEqual(subject["code"], "GE 1")
        RolePermission.objects.filter(permission=self.w.perms["clearance.subjects.manage"]).delete()
        self.denied(cfg.create_subject, actor=self.w.admin, code="GE 2", title="Readings")
        Service.objects.filter(pk=self.w.clearance.pk).update(is_active=False)
        with self.assertRaises(services.AcademicPeriodDenied):  # inactive service => no effective permission
            teaching.eligible_instructors(actor=self.w.admin)
        RolePermission.objects.filter(permission=self.w.perms["clearance.teaching_assignments.manage"]).delete()
        Service.objects.filter(pk=self.w.clearance.pk).update(is_active=True)
        advisers = Permission.objects.create(service=self.w.service, permission_code="academic.advisers.manage",
                                             permission_name="a", module_name="m", action_name="manage")
        RolePermission.objects.create(role=self.w.roles["Admin"], permission=advisers)
        self.denied(teaching.eligible_instructors, actor=self.w.admin)  # never the adviser code

    def test_technical_super_admin_and_framework_accounts_have_no_implicit_access(self):
        tsa = self.w.account("WF1101-KTSA", "Technical Super Admin")
        for code in self.w.perms:
            RolePermission.objects.get_or_create(role=self.w.roles["Technical Super Admin"], permission=self.w.perms[code])
        self.denied(cfg.create_course, actor=tsa, code="BSIT", name="IT")
        AccountRole.objects.create(account=tsa, role=self.w.roles["Admin"])
        self.assertEqual(cfg.create_course(actor=tsa, code="BSIT", name="IT")["code"], "BSIT")
        staff = self.w.account("WF1101-KSTF", "Admin", is_staff=True)
        self.denied(cfg.list_courses, actor=staff)

    @override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True)
    def test_selected_role_context_and_cross_account_scope(self):
        dual = self.w.account("WF1101-KDUA", "Student", "Admin")
        with bind_role_scope(dual.pk, self.w.roles["Student"].pk):
            self.denied(cfg.create_course, reason="admin_context_required", actor=dual, code="BSIT", name="IT")
        with bind_role_scope(self.w.admin.pk, self.w.roles["Admin"].pk):
            self.denied(cfg.create_course, reason="admin_context_required", actor=dual, code="BSIT", name="IT")
        with bind_role_scope(dual.pk, self.w.roles["Admin"].pk):
            cfg.create_course(actor=dual, code="BSIT", name="IT")
        self.assertEqual(AcademicConfigurationAuditLog.objects.get().acting_role_id, self.w.roles["Admin"].pk)

    def test_feature_gates_are_independent_and_default_off(self):
        import config.settings as base
        for name in ("WORKSPACE_ACADEMIC_CONFIGURATION_ENABLED", "WORKSPACE_ACADEMIC_CURRICULUM_WRITES_ENABLED",
                     "WORKSPACE_ACADEMIC_OFFERING_WRITES_ENABLED", "WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED"):
            self.assertIs(getattr(base, name), False, name)
        course = cfg.create_course(actor=self.w.admin, code="BSIT", name="IT")
        section = cfg.create_section(actor=self.w.admin, course_id=course["course_id"], year_level=1, section_letter="A")
        with override_settings(WORKSPACE_ACADEMIC_CONFIGURATION_ENABLED=False):
            for fn, kwargs in ((cfg.list_courses, {}), (cfg.create_course, dict(code="X", name="X"))):
                with self.assertRaises(services.AcademicPeriodUnavailable):
                    fn(actor=self.w.admin, **kwargs)
        with override_settings(WORKSPACE_ACADEMIC_CURRICULUM_WRITES_ENABLED=False):
            self.assertEqual(cfg.list_curricula(actor=self.w.admin)["features"]["curriculum_writes"], False)
            with self.assertRaises(services.AcademicPeriodFeatureDisabled):
                cfg.create_curriculum(actor=self.w.admin, section_id=section["section_id"], label="2024",
                                      first_term_subject_ids=[1], second_term_subject_ids=[1])
        for setting, fn, kwargs in (
                ("WORKSPACE_ACADEMIC_OFFERING_WRITES_ENABLED", cfg.create_offering,
                 dict(semester_id=1, section_id=1, curriculum_subject_id=1, mis_code="1")),
                ("WORKSPACE_ACADEMIC_OFFERING_WRITES_ENABLED", cfg.generate_offerings,
                 dict(semester_id=1, section_id=1, curriculum_id=1, rows=[{"curriculum_subject_id": 1, "mis_code": "1"}])),
                ("WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED", teaching.assign_instructor,
                 dict(offering_id=1, instructor_account_id=1, expected_assignment_id=None)),
                ("WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED", teaching.assign_offerings,
                 dict(instructor_account_id=1, semester_id=1, offering_ids=[1]))):
            with self.subTest(setting=setting, fn=fn.__name__), override_settings(**{setting: False}), \
                    self.assertRaises(services.AcademicPeriodFeatureDisabled):
                fn(actor=self.w.admin, **kwargs)
        self.assertFalse(lifecycle.transitions_enabled())  # configuration switches never enable transitions

    def test_authorization_is_rechecked_under_lock_and_failures_roll_back(self):
        real = services.authorize
        calls = []

        def deny_after_precheck(actor, *args, **kwargs):
            result = real(actor, *args, **kwargs)
            calls.append(1)
            if len(calls) == 1:
                self.w.deny_code(self.w.admin, "academic.courses.manage")
            return result

        with patch.object(services, "authorize", side_effect=deny_after_precheck):
            self.denied(cfg.create_course, actor=self.w.admin, code="BSIT", name="IT")
        self.assertFalse(Course.objects.exists())
        AccountPermission.objects.all().delete()
        with patch.object(cfg, "audit", side_effect=RuntimeError("audit down")), self.assertRaises(RuntimeError):
            cfg.create_course(actor=self.w.admin, code="BSIT", name="IT")
        self.assertFalse(Course.objects.exists())  # the change and its audit commit together or not at all


# ---- MySQL concurrency ----------------------------------------------------------------------------

class ConfigurationConcurrencyTests(TransactionTestCase):
    def tearDown(self):
        connections.close_all()

    def race(self, *calls):
        barrier = threading.Barrier(len(calls))
        results = [None] * len(calls)

        def run(index, fn):
            try:
                barrier.wait(5)
                results[index] = ("ok", fn())
            except Exception as exc:  # noqa: BLE001 - reported to the test
                results[index] = ("error", exc)
            finally:
                connections.close_all()

        threads = [threading.Thread(target=run, args=(i, fn)) for i, fn in enumerate(calls)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        return results

    @override_settings(**CONFIG)
    def test_concurrent_duplicate_course_codes_create_one_course(self):
        w = ConfigWorld()
        results = self.race(*[lambda: cfg.create_course(actor=w.admin, code="BSIT", name="IT")] * 3)
        self.assertEqual(sum(r[0] == "ok" for r in results), 1, results)
        self.assertTrue(all(isinstance(r[1], cfg.ConfigurationConflict) and r[1].reason == "code_exists"
                            for r in results if r[0] == "error"))
        self.assertEqual((Course.objects.count(), AcademicConfigurationAuditLog.objects.count()), (1, 1))

    @override_settings(**CONFIG)
    def test_concurrent_instructor_assignments_leave_one_active(self):
        w = ConfigWorld()
        p = build_plan(w)
        offering = cfg.create_offering(actor=w.admin, semester_id=p["first"], section_id=p["section"]["section_id"],
                                       curriculum_subject_id=p["entries"]["MATH 101"], mis_code="10024")
        results = self.race(*[
            (lambda inst=inst: teaching.assign_instructor(actor=w.admin, offering_id=offering["offering_id"],
                                                          instructor_account_id=inst.pk, expected_assignment_id=None))
            for inst in (w.instructor, w.instructor2)])
        self.assertEqual(sum(r[0] == "ok" for r in results), 1, results)
        self.assertTrue(all(isinstance(r[1], cfg.ConfigurationConflict) and r[1].reason == "assignment_changed"
                            for r in results if r[0] == "error"))
        self.assertEqual(TeachingAssignment.objects.filter(status="Active").count(), 1)

    @override_settings(**CONFIG)
    def test_overlapping_bulk_assignments_never_double_assign(self):
        w = ConfigWorld()
        p = build_plan(w)
        ids = [cfg.create_offering(actor=w.admin, semester_id=p["first"], section_id=sid,
                                   curriculum_subject_id=p["entries"]["MATH 101"], mis_code=f"1002{n}")["offering_id"]
               for n, sid in enumerate([p["section"]["section_id"]] + [
                   cfg.create_section(actor=w.admin, course_id=p["course"]["course_id"], year_level=1,
                                      section_letter=letter)["section_id"] for letter in ("B", "C")])]
        results = self.race(
            lambda: teaching.assign_offerings(actor=w.admin, instructor_account_id=w.instructor.pk,
                                              semester_id=p["first"], offering_ids=ids[:2]),
            lambda: teaching.assign_offerings(actor=w.admin, instructor_account_id=w.instructor2.pk,
                                              semester_id=p["first"], offering_ids=ids[1:]))
        self.assertEqual(sum(r[0] == "ok" for r in results), 1, results)
        loser = next(r[1] for r in results if r[0] == "error")
        self.assertEqual((type(loser), loser.reason), (cfg.ConfigurationConflict, "already_assigned"))
        self.assertEqual(TeachingAssignment.objects.filter(status="Active").count(), 2)  # the winner's batch only
        self.assertEqual(TeachingAssignment.objects.filter(status="Active").values("instructor_id").distinct().count(), 1)

    @override_settings(**CONFIG)
    def test_concurrent_generation_with_the_same_mis_code_creates_one_batch(self):
        w = ConfigWorld()
        p = build_plan(w)
        other = cfg.create_section(actor=w.admin, course_id=p["course"]["course_id"], year_level=1, section_letter="B")
        results = self.race(*[
            (lambda sid=sid, n=n: cfg.generate_offerings(actor=w.admin, semester_id=p["second"], section_id=sid,
                                                         curriculum_id=p["curriculum"]["curriculum_id"],
                                                         rows=[{"curriculum_subject_id": p["entries"]["IT 102"],
                                                                "mis_code": "10021"},
                                                               {"curriculum_subject_id": p["entries"]["IT 102L"],
                                                                "mis_code": f"3000{n}"}]))
            for n, sid in enumerate((p["section"]["section_id"], other["section_id"]))])
        self.assertEqual(sum(r[0] == "ok" for r in results), 1, results)
        error = next(r[1] for r in results if r[0] == "error")
        self.assertIsInstance(error, cfg.ConfigurationConflict)
        self.assertEqual(error.reason, "mis_code_exists")
        self.assertEqual(SubjectOffering.objects.count(), 2)  # never a partial second batch
        self.assertEqual(SubjectOffering.objects.values("section_id").distinct().count(), 1)

    @override_settings(**CONFIG)
    def test_mis_index_arbitrates_concurrent_individual_inserts(self):
        w = ConfigWorld()
        p = build_plan(w)
        other = cfg.create_section(actor=w.admin, course_id=p["course"]["course_id"], year_level=1, section_letter="B")

        def insert(section, code):
            with transaction.atomic():
                return SubjectOffering.objects.create(semester_id=p["second"], section_id=section, mis_code=code,
                    curriculum_subject_id=p["entries"]["IT 102"], subject_id=p["prog"]["subject_id"], created_by=w.admin)

        results = self.race(lambda: insert(p["section"]["section_id"], "aB-001"),
                            lambda: insert(other["section_id"], "Ab-001"))
        self.assertCountEqual([result for result, _ in results], ["ok", "error"])
        self.assertIsInstance(next(value for result, value in results if result == "error"), IntegrityError)
        winner = next(value for result, value in results if result == "ok")
        self.assertEqual(list(SubjectOffering.objects.values_list("mis_code", flat=True)), [winner.mis_code])
