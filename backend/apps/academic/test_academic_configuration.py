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
    """Course, subjects with units, section BSIT - 1A, a direct Published year-1 curriculum and a
    Draft School Year, all through the real services."""
    course = cfg.create_course(actor=w.admin, code="bsit", name="Bachelor of Science in Information Technology")
    math = cfg.create_subject(actor=w.admin, code="math 101", title="Mathematics in the Modern World", units=3)
    prog = cfg.create_subject(actor=w.admin, code="IT 102", title="Computer Programming 1", units=2)
    prog_lab = cfg.create_subject(actor=w.admin, code="IT 102L", title="Computer Programming 1 Laboratory", units=1)
    section = cfg.create_section(actor=w.admin, course_id=course["course_id"], year_level=1, section_letter="a")
    curriculum = cfg.create_curriculum(actor=w.admin, section_id=section["section_id"], label="2024 Revised",
                                       first_term_subject_ids=[math["subject_id"]],
                                       second_term_subject_ids=[prog["subject_id"], prog_lab["subject_id"]])
    year = services.create_school_year(actor=w.admin, start_year=start)
    first, second = (s["semester_id"] for s in year["semesters"])
    entries = {e["subject"]["code"]: e["curriculum_subject_id"] for e in curriculum["entries"]}
    return dict(course=course, math=math, prog=prog, prog_lab=prog_lab, curriculum=curriculum, section=section,
                first=first, second=second, year=year, entries=entries)


def add_class(w, p, semester_id, subject="MATH 101", mis_code="10024"):
    """Fixture for suites that only need ONE valid class record (activation prerequisites, fees, catalogue).

    AC-V03: there is no standalone offering service any more; Instructor Subject Assignments create class
    records (covered by SubjectAssignmentTests). This stores the same row those services would create, with
    the class's own MIS code (MT-05), without needing an instructor."""
    entry = CurriculumSubject.objects.select_related("subject").get(pk=p["entries"][subject])
    return SubjectOffering.objects.create(semester_id=semester_id, section_id=p["section"]["section_id"],
                                          curriculum_subject=entry, subject_id=entry.subject_id, mis_code=mis_code,
                                          created_by=w.admin)


def assign_class(w, semester_id, section_id, subject_id, mis_code="10024", instructor=None):
    """The revised workflow (MT-05): assign the Subject to the class section through Instructor Subject
    Assignments with the MIS code of that class, which creates the internal class record."""
    semester = Semester.objects.get(pk=semester_id)
    return teaching.assign_subjects(actor=w.admin, instructor_account_id=(instructor or w.instructor).pk,
                                    school_year_id=semester.school_year_id, semester_id=semester_id,
                                    section_id=section_id,
                                    subjects=[{"subject_id": subject_id, "mis_code": mis_code}])["results"][0]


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
        assign_class(self.w, plan["first"], plan["section"]["section_id"], plan["math"]["subject_id"])
        self.conflict("in_use", cfg.update_course, actor=self.w.admin, course_id=cid, code="BSIT2", name="X",
                      expected_version=1)
        self.conflict("in_use", cfg.delete_course, actor=self.w.admin, course_id=cid, expected_version=1)
        with self.assertRaises(Exception), transaction.atomic():
            Course.objects.filter(pk=cid).delete()  # PROTECT foreign keys are the database backstop


# ---- Subjects -------------------------------------------------------------------------------------

@override_settings(**CONFIG)
class SubjectTests(Base):
    def test_units_are_one_optional_unclassified_decimal(self):
        """AC-V06: a single Units value replaces lecture and laboratory units (no classification)."""
        lecture = cfg.create_subject(actor=self.w.admin, code="cc 101", title="Introduction to Computing", units="3")
        lab = cfg.create_subject(actor=self.w.admin, code="CC 102L", title="Computer Programming 1 Laboratory", units=1)
        none = cfg.create_subject(actor=self.w.admin, code="NSTP 1", title="National Service Training Program 1")
        half = cfg.create_subject(actor=self.w.admin, code="GE 09", title="Rizal", units="1.5")
        zero = cfg.create_subject(actor=self.w.admin, code="GE 10", title="Orientation", units="0")
        self.assertEqual([(s["code"], s["units"]) for s in (lecture, lab, none, half, zero)],
                         [("CC 101", "3.0"), ("CC 102L", "1.0"), ("NSTP 1", None), ("GE 09", "1.5"), ("GE 10", "0.0")])
        for payload in (lecture, lab, none):
            for retired in ("classification", "lecture_units", "lab_units"):
                self.assertNotIn(retired, payload)
            self.assertNotIn("mis_code", payload)  # MT-05: the MIS code belongs to the class, never the Subject
        # NULL (not recorded) and 0.0 (recorded zero) stay distinct in MySQL.
        self.assertEqual(list(Subject.objects.filter(code__in=["NSTP 1", "GE 10"]).order_by("code").values_list("units", flat=True)),
                         [Decimal("0.0"), None])
        for retired in ({"lecture_units": 3}, {"lab_units": 1}, {"mis_code": "010001"}):
            with self.subTest(retired=retired), self.assertRaises(TypeError):
                cfg.create_subject(actor=self.w.admin, code="GE 98", title="T", **retired)
        with self.assertRaises(IntegrityError), transaction.atomic():  # database CHECK backstop: 0.0-30.0
            Subject.objects.filter(pk=lab["subject_id"]).update(units=Decimal("30.1"))
        with self.assertRaises(IntegrityError), transaction.atomic():
            Subject.objects.filter(pk=lab["subject_id"]).update(units=Decimal("-0.1"))
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT COLUMN_TYPE, IS_NULLABLE, NUMERIC_PRECISION, NUMERIC_SCALE FROM information_schema.COLUMNS "
                           "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'academic_subjects' AND COLUMN_NAME = 'units'")
            self.assertEqual(cursor.fetchone(), ("decimal(3,1)", "YES", 3, 1))
            cursor.execute("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                           "AND TABLE_NAME = 'academic_subjects' AND COLUMN_NAME IN ('lecture_units', 'lab_units')")
            self.assertEqual(cursor.fetchone()[0], 0)  # obsolete columns removed
        self.conflict("code_exists", cfg.create_subject, actor=self.w.admin, code="CC 101", title="Copy")
        with self.assertRaises(TypeError):
            cfg.create_subject(actor=self.w.admin, code="GE 5", title="X", classification="General")  # retired field

    def test_partial_updates_keep_or_clear_units(self):
        made = cfg.create_subject(actor=self.w.admin, code="CC 103L", title="Programming 2 Laboratory", units=1)
        sid = made["subject_id"]
        updated = cfg.update_subject(actor=self.w.admin, subject_id=sid, title="Programming 2 Lab", expected_version=1)
        self.assertEqual((updated["code"], updated["title"], updated["units"], updated["version"]),
                         ("CC 103L", "Programming 2 Lab", "1.0", 2))  # omitted fields keep their values
        changed = cfg.update_subject(actor=self.w.admin, subject_id=sid, units="2.5", expected_version=2)
        self.assertEqual(changed["units"], "2.5")
        cleared = cfg.update_subject(actor=self.w.admin, subject_id=sid, units=None, expected_version=3)
        self.assertEqual(cleared["units"], None)  # cleared to NULL, never zero
        self.conflict("no_change", cfg.update_subject, actor=self.w.admin, subject_id=sid, units="", expected_version=4)
        self.conflict("stale_version", cfg.update_subject, actor=self.w.admin, subject_id=sid, title="X",
                      expected_version=1)
        audit = AcademicConfigurationAuditLog.objects.filter(entity_type="subject", entity_id=sid).order_by("pk").last()
        self.assertEqual((audit.old_value["units"], audit.new_value["units"]), ("2.5", None))
        self.assertNotIn("lecture_units", audit.new_value)

    def test_units_policy_refuses_instead_of_rounding(self):
        """Units are 0.0-30.0 with one decimal place (DECIMAL(3,1) + CHECK academic_subjects_units_range). MySQL
        would round extra digits, so the service refuses them: nothing is rounded, truncated or narrowed."""
        accepted = {"3": "3.0", 3: "3.0", "1.0": "1.0", "1.5": "1.5", 1.5: "1.5", "2.0": "2.0", "2.5": "2.5", "0": "0.0",
                    0: "0.0", "0.0": "0.0", "30": "30.0", "30.0": "30.0", " 2.5 ": "2.5", "3.10": "3.1", "0.5": "0.5",
                    "12.5": "12.5"}
        for n, (raw, stored) in enumerate(accepted.items()):
            with self.subTest(raw=raw):
                made = cfg.create_subject(actor=self.w.admin, code=f"UNIT {n}", title="T", units=raw)
                self.assertEqual(made["units"], stored)
                self.assertEqual(Subject.objects.get(pk=made["subject_id"]).units, Decimal(stored))
        refused = {"3.15": "precision", 3.15: "precision", "0.05": "precision", "2.55": "precision", "30.1": "out_of_range",
                   "31": "out_of_range", 100: "out_of_range", "-1": "out_of_range", -0.5: "out_of_range",
                   "-0": "out_of_range", "abc": "invalid", "1e1": "invalid", "+3": "invalid", "3 .5": "invalid",
                   "3,5": "invalid", ".5": "invalid", "5.": "invalid", True: "invalid", float("nan"): "invalid"}
        for raw, code in refused.items():
            with self.subTest(raw=raw):
                error = self.invalid("units", cfg.create_subject, actor=self.w.admin, code="UNIT X", title="T", units=raw)
                self.assertEqual(error.fields, {"units": code})
        self.invalid("units", cfg.create_subject, actor=self.w.admin, code="UNIT X", title="T", units=[3])
        self.assertFalse(Subject.objects.filter(code="UNIT X").exists())
        empty = cfg.create_subject(actor=self.w.admin, code="UNIT E", title="T", units="  ")
        self.assertEqual(empty["units"], None)  # empty -> NULL, never zero
        self.assertTrue(Subject.objects.filter(code="UNIT E", units__isnull=True).exists())
        zero = Subject.objects.get(code="UNIT 7")
        self.assertEqual(zero.units, Decimal("0.0"))  # a recorded zero
        # Legitimate existing values are preserved by unrelated edits (no rounding, no rewrite).
        kept = cfg.update_subject(actor=self.w.admin, subject_id=Subject.objects.get(code="UNIT 14").pk, title="Kept",
                                  expected_version=1)
        self.assertEqual((kept["title"], kept["units"]), ("Kept", "0.5"))

    def test_referenced_subjects_keep_their_definition_and_cannot_be_deleted(self):
        plan = build_plan(self.w)
        sid = plan["math"]["subject_id"]
        self.conflict("in_use", cfg.update_subject, actor=self.w.admin, subject_id=sid, title="Renamed", expected_version=1)
        self.conflict("in_use", cfg.update_subject, actor=self.w.admin, subject_id=sid, units=4,
                      expected_version=1)
        self.conflict("in_use", cfg.delete_subject, actor=self.w.admin, subject_id=sid, expected_version=1)
        free = cfg.create_subject(actor=self.w.admin, code="GE 02", title="Readings in Philippine History", units=3)
        self.assertTrue(free["can_delete"])
        cfg.delete_subject(actor=self.w.admin, subject_id=free["subject_id"], expected_version=1)
        self.assertFalse(Subject.objects.filter(pk=free["subject_id"]).exists())
        retired = cfg.set_subject_status(actor=self.w.admin, subject_id=sid, status="Retired", expected_version=1)
        self.assertEqual(retired["status"], "Retired")
        self.assertEqual([s["code"] for s in cfg.list_subjects(actor=self.w.admin, q="laboratory")["results"]], ["IT 102L"])
        self.assertEqual([s["code"] for s in cfg.list_subjects(actor=self.w.admin, q="102")["results"]], ["IT 102", "IT 102L"])

    def test_a_subject_has_no_mis_code_and_its_classes_keep_their_own(self):
        """MT-05: a Subject is reusable (code, title / description, optional units only); the MIS code belongs to
        each class, so nothing done to the Subject can change a class's code."""
        plan = build_plan(self.w)
        subject_id = plan["math"]["subject_id"]
        offering = assign_class(self.w, plan["first"], plan["section"]["section_id"], subject_id, mis_code="0aB-021")
        self.assertEqual(offering["mis_code"], "0aB-021")  # stored exactly: leading zero and letter case kept
        with self.assertRaises(TypeError):  # the Subject service has no MIS code parameter
            cfg.update_subject(actor=self.w.admin, subject_id=subject_id, mis_code="099999", expected_version=1)
        self.conflict("in_use", cfg.update_subject, actor=self.w.admin, subject_id=subject_id, expected_version=1,
                      title="Would alter the definition")
        self.conflict("in_use", cfg.delete_subject, actor=self.w.admin, subject_id=subject_id, expected_version=1)
        row = Subject.objects.get(pk=subject_id)
        self.assertEqual((row.mis_code, row.version), (None, 1))  # the retired legacy column is never written
        self.assertEqual(cfg.get_offering(actor=self.w.admin, offering_id=offering["offering_id"]), offering)
        self.assertEqual(cfg.list_subjects(actor=self.w.admin, q="0aB-021")["results"], [])  # MIS is not a Subject field
        self.assertNotIn("mis_code", cfg.list_subjects(actor=self.w.admin, q="MATH")["results"][0])
        self.assertFalse(AcademicConfigurationAuditLog.objects.filter(action="academic.subject.update",
                                                                      entity_id=subject_id).exists())

    def test_a_subject_without_mis_code_is_reused_by_curricula_and_stays_editable(self):
        """MT-05 scenarios 1-2: a Subject is created without any MIS code and added to a reusable Curriculum."""
        made = cfg.create_subject(actor=self.w.admin, code="GE 20", title="Ethics", units=3)
        self.assertEqual(set(made) & {"mis_code", "classification"}, set())
        audit = AcademicConfigurationAuditLog.objects.get(action="academic.subject.create", entity_id=made["subject_id"])
        self.assertNotIn("mis_code", audit.new_value)
        renamed = cfg.update_subject(actor=self.w.admin, subject_id=made["subject_id"], title="Ethics and Values",
                                     code="GE 21", units="2.5", expected_version=1)
        self.assertEqual((renamed["code"], renamed["title"], renamed["units"], renamed["version"]),
                         ("GE 21", "Ethics and Values", "2.5", 2))
        self.conflict("no_change", cfg.update_subject, actor=self.w.admin, subject_id=made["subject_id"], title="Ethics and Values",
                      expected_version=2)
        course = cfg.create_course(actor=self.w.admin, code="BSIT", name="Information Technology")
        section = cfg.create_section(actor=self.w.admin, course_id=course["course_id"], year_level=3, section_letter="A")
        other = cfg.create_subject(actor=self.w.admin, code="GE 22", title="Logic")
        curriculum = cfg.create_curriculum(actor=self.w.admin, section_id=section["section_id"], label="2026",
                                           first_term_subject_ids=[made["subject_id"]],
                                           second_term_subject_ids=[other["subject_id"]])
        self.assertEqual(sorted((e["subject"]["code"], e["term"]) for e in curriculum["entries"]),
                         [("GE 21", "first"), ("GE 22", "second")])
        self.assertTrue(all("mis_code" not in e and "mis_code" not in e["subject"] for e in curriculum["entries"]))
        self.assertIsNone(Subject.objects.get(pk=made["subject_id"]).mis_code)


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
        assign_class(self.w, plan["first"], sid, plan["math"]["subject_id"])
        self.conflict("in_use", cfg.update_section, actor=self.w.admin, section_id=sid, year_level=1, section_letter="B",
                      expected_version=1)
        self.conflict("in_use", cfg.delete_section, actor=self.w.admin, section_id=sid, expected_version=1)
        self.assertEqual(cfg.set_section_status(actor=self.w.admin, section_id=sid, status="Retired",
                                                expected_version=1)["status"], "Retired")

    def test_adviser_can_change_on_a_referenced_section_without_affecting_its_history(self):
        plan = build_plan(self.w)
        sid = plan["section"]["section_id"]
        offering = assign_class(self.w, plan["first"], sid, plan["math"]["subject_id"])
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
        spec = {"CC 101": 3, "CC 102": 3, "CC 102L": 1, "GE 01": 3, "NSTP 1": None, "CC 103": 3, "CC 103L": 1,
                "GE 02": 3, "IT 201": 3}
        self.s = {code: cfg.create_subject(actor=self.w.admin, code=code, title=f"{code} title",
                                           units=units)["subject_id"] for code, units in spec.items()}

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
        self.assertEqual([e["subject"]["units"] for e in lab], ["3.0", "1.0"])  # each subject is selected separately
        year = services.create_school_year(actor=self.w.admin, start_year=2026)
        first = year["semesters"][0]["semester_id"]
        for section in (self.s1a, self.s1b):  # immediately usable for subject assignment, no publication step
            options = teaching.subject_options(actor=self.w.admin, semester_id=first, section_id=section["section_id"])
            self.assertEqual((options["curriculum"]["curriculum_id"], [o["code"] for o in options["results"]]),
                             (cur["curriculum_id"], ["CC 101", "CC 102", "CC 102L", "GE 01", "NSTP 1"]))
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
        offering = assign_class(self.w, first, self.s1a["section_id"], self.s["CC 101"])
        self.conflict("in_use", cfg.update_curriculum, actor=self.w.admin, curriculum_id=cid, label="X",
                      first_term_subject_ids=self.ids("CC 101"), second_term_subject_ids=self.ids("CC 103"), expected_version=1)
        self.conflict("in_use", cfg.delete_curriculum, actor=self.w.admin, curriculum_id=cid, expected_version=1)
        retired = cfg.retire_curriculum(actor=self.w.admin, curriculum_id=cid, expected_version=1, confirmed=True)
        self.assertEqual((retired["status"], retired["can_edit"], retired["offering_count"]), ("Superseded", False, 1))
        self.assertTrue(SubjectOffering.objects.filter(pk=offering["offering_id"]).exists())  # history preserved
        replacement = self.create(label="BSIT Curriculum 2027", first=("CC 101", "CC 102"))
        self.assertEqual(replacement["status"], "Published")
        # The retired version keeps its classes but receives no new ones; other sections use the replacement.
        old = teaching.subject_options(actor=self.w.admin, semester_id=first, section_id=self.s1a["section_id"])
        self.assertEqual((old["blocker"], old["curriculum"]), ("not_published", None))
        self.conflict("not_published", assign_class, self.w, first, self.s1a["section_id"], self.s["CC 102"])
        new = teaching.subject_options(actor=self.w.admin, semester_id=first, section_id=self.s1b["section_id"])
        self.assertEqual(new["curriculum"]["label"], "BSIT Curriculum 2027")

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
        first = services.create_school_year(actor=self.w.admin, start_year=2026)["semesters"][0]["semester_id"]
        for section in (self.s1a, self.s2a):
            options = teaching.subject_options(actor=self.w.admin, semester_id=first, section_id=section["section_id"])
            self.assertEqual(options["curriculum"]["label"], "2018")


# ---- Instructor Subject Assignments (AC-V03 / AC-V05) ------------------------------------------------

@override_settings(**CONFIG)
class SubjectAssignmentTests(Base):
    """Subjects are assigned to instructors directly; the internal class records are created by it."""

    MIS = {"math": "010024", "prog": "010021", "prog_lab": "010022"}

    def setUp(self):
        self.p = build_plan(self.w)
        self.sid = self.p["section"]["section_id"]
        self.year_id = self.p["year"]["school_year_id"]
        self.labels = {self.sid: None}

    def section(self, letter, year_level=1):
        made = cfg.create_section(actor=self.w.admin, course_id=self.p["course"]["course_id"], year_level=year_level,
                                  section_letter=letter)["section_id"]
        self.labels[made] = f"{year_level}{letter}"
        return made

    def code(self, key, section=None):
        """MT-05: every class has its own MIS code; BSIT - 1A uses the base code, another section a suffixed one."""
        label = self.labels.get(section or self.sid)
        return self.MIS[key] if label is None else f"{self.MIS[key]}-{label}"

    def assign(self, instructor, *keys, section=None, semester=None, school_year=None, codes=None):
        codes = codes or {}
        return teaching.assign_subjects(actor=self.w.admin, instructor_account_id=instructor.pk,
                                        school_year_id=school_year or self.year_id,
                                        semester_id=semester or self.p["second"], section_id=section or self.sid,
                                        subjects=[{"subject_id": self.p[k]["subject_id"],
                                                   "mis_code": codes[k] if k in codes else self.code(k, section)}
                                                  for k in keys])

    def table(self, **query):
        return [(r["assignment"]["instructor"]["ctug_id"] if r["assignment"] else None, r["mis_code"], r["subject"]["code"],
                 r["subject"]["title"], r["section"]["name"])
                for r in teaching.list_subject_assignments(actor=self.w.admin, semester_id=self.p["second"],
                                                           **query)["results"]]

    def test_direct_assignment_creates_the_internal_classes_atomically(self):
        others = other_table_counts()
        result = self.assign(self.w.instructor, "prog", "prog_lab")
        self.assertEqual(result["assigned"], 2)
        self.assertEqual([(r["mis_code"], r["subject"]["code"], r["subject"]["title"], r["section"]["name"],
                           r["assignment"]["instructor"]["ctug_id"], r["ready_for_confirmation"]) for r in result["results"]],
                         [("010021", "IT 102", "Computer Programming 1", "BSIT - 1A", "WF1101-INST1", True),
                          ("010022", "IT 102L", "Computer Programming 1 Laboratory", "BSIT - 1A", "WF1101-INST1", True)])
        classes = SubjectOffering.objects.filter(semester_id=self.p["second"]).order_by("subject__code")
        self.assertEqual([(c.mis_code, c.curriculum_subject_id) for c in classes],
                         [("010021", self.p["entries"]["IT 102"]), ("010022", self.p["entries"]["IT 102L"])])
        self.assertFalse(Subject.objects.filter(mis_code__isnull=False).exists())  # MT-05: stored on the class only
        actions = list(AcademicConfigurationAuditLog.objects.order_by("pk").values_list("action", flat=True))
        self.assertEqual(actions[-4:], ["academic.offering.create", "academic.teaching.assign"] * 2)
        created = AcademicConfigurationAuditLog.objects.filter(action="academic.offering.create").first()
        self.assertEqual((created.new_value["source"], created.new_value["mis_code"]),
                         ("instructor_subject_assignment", "010021"))
        self.assertEqual(other_table_counts(), others)  # no clearance, signatory or student record touched
        options = teaching.subject_options(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid)
        self.assertEqual((options["curriculum"]["label"], options["blocker"]), ("2024 Revised", None))
        self.assertEqual([(o["code"], o["state"], o["instructor"]["ctug_id"]) for o in options["results"]],
                         [("IT 102", "assigned", "WF1101-INST1"), ("IT 102L", "assigned", "WF1101-INST1")])
        first = teaching.subject_options(actor=self.w.admin, semester_id=self.p["first"], section_id=self.sid)
        self.assertEqual([(o["code"], o["state"]) for o in first["results"]], [("MATH 101", "available")])  # per term

    def test_any_invalid_subject_refuses_the_whole_batch(self):
        error = self.conflict("not_in_curriculum", self.assign, self.w.instructor, "prog", "math")
        self.assertEqual(error.details, ("MATH 101",))  # a First semester subject in the Second semester
        outsider = cfg.create_subject(actor=self.w.admin, code="GE 1", title="Outside the plan")
        call = dict(actor=self.w.admin, instructor_account_id=self.w.instructor.pk, school_year_id=self.year_id,
                    semester_id=self.p["second"], section_id=self.sid)
        self.conflict("not_in_curriculum", teaching.assign_subjects, **call,
                      subjects=[{"subject_id": self.p["prog"]["subject_id"], "mis_code": "010021"},
                                {"subject_id": outsider["subject_id"], "mis_code": "010099"}])
        for missing in (None, "", " \u2003 "):  # MT-05: every new class needs its own MIS code
            with self.subTest(missing=missing):
                error = self.conflict("mis_code_missing", self.assign, self.w.instructor, "prog", "prog_lab",
                                      codes={"prog_lab": missing})
                self.assertEqual(error.details, ("IT 102L",))
        for bad in ("\uff29\uff34-1", "-GT61", "GT 61", "A" * 21, 61):
            with self.subTest(bad=bad):
                self.invalid("mis_code", self.assign, self.w.instructor, "prog", codes={"prog": bad})
        error = self.conflict("mis_code_exists", self.assign, self.w.instructor, "prog", "prog_lab",
                              codes={"prog": "GT61", "prog_lab": "gt61"})  # one code for two classes (any case)
        self.assertEqual(error.details, ("GT61",))
        lab = Subject.objects.filter(pk=self.p["prog_lab"]["subject_id"])
        lab.update(status="Inactive")
        self.conflict("not_available", self.assign, self.w.instructor, "prog", "prog_lab")
        lab.update(status="Active")
        self.conflict("instructor_ineligible", self.assign, self.w.account("WF1101-STUA", "Student"), "prog")
        later = services.create_school_year(actor=self.w.admin, start_year=2027)
        self.conflict("period_mismatch", self.assign, self.w.instructor, "prog", school_year=later["school_year_id"])
        item = {"subject_id": 1, "mis_code": "A1"}
        for bad in ([], [1], ["1"], None, {"subject_id": 1, "mis_code": "A1"}, [{"subject_id": 1}],
                    [{**item, "units": 3}], [{**item, "subject_id": "1"}], [{**item, "subject_id": True}],
                    [{**item, "subject_id": 0}], [item, {**item, "mis_code": "B1"}],
                    [{"subject_id": n, "mis_code": f"A{n}"} for n in range(1, 32)]):
            with self.subTest(subjects=bad):
                self.invalid("subjects", teaching.assign_subjects, **call, subjects=bad)
        with self.assertRaises(services.AcademicPeriodNotFound):
            teaching.assign_subjects(**call, subjects=[{"subject_id": 999_999, "mis_code": "A1"}])
        self.assertEqual((SubjectOffering.objects.count(), TeachingAssignment.objects.count()), (0, 0))  # nothing partial
        self.assertEqual(self.assign(self.w.instructor, "prog", "prog_lab")["assigned"], 2)

    def test_same_subject_across_sections_and_duplicate_prevention(self):
        b, c = self.section("B"), self.section("C")
        self.assign(self.w.instructor, "prog", "prog_lab")               # Instructor A, BSIT - 1A
        self.assign(self.w.instructor2, "prog", "prog_lab", section=b)   # Instructor B, BSIT - 1B
        self.assign(self.w.instructor, "prog", section=c)                # Instructor A also teaches 1C
        error = self.conflict("already_assigned", self.assign, self.w.instructor2, "prog_lab", "prog", section=c)
        self.assertEqual(error.details, ("010021-1C",))
        self.assertFalse(SubjectOffering.objects.filter(section_id=c, subject_id=self.p["prog_lab"]["subject_id"]).exists())
        self.conflict("already_assigned", self.assign, self.w.instructor, "prog")  # the same class again
        self.assertEqual(self.table(), [
            ("WF1101-INST1", "010021", "IT 102", "Computer Programming 1", "BSIT - 1A"),
            ("WF1101-INST1", "010022", "IT 102L", "Computer Programming 1 Laboratory", "BSIT - 1A"),
            ("WF1101-INST2", "010021-1B", "IT 102", "Computer Programming 1", "BSIT - 1B"),
            ("WF1101-INST2", "010022-1B", "IT 102L", "Computer Programming 1 Laboratory", "BSIT - 1B"),
            ("WF1101-INST1", "010021-1C", "IT 102", "Computer Programming 1", "BSIT - 1C")])
        # MT-05: another class of the semester can never reuse a code (compared like the UNIQUE index: any case).
        d = self.section("D")
        error = self.conflict("mis_code_exists", self.assign, self.w.instructor2, "prog", section=d,
                              codes={"prog": "010021-1b"})
        self.assertEqual(error.details, ("010021-1B",))
        workloads = {r["ctug_id"]: (r["offering_count"], r["subject_count"]) for r in
                     teaching.instructor_workloads(actor=self.w.admin, semester_id=self.p["second"])["results"]}
        self.assertEqual(workloads, {"WF1101-INST1": (3, 2), "WF1101-INST2": (2, 2)})
        mine = teaching.instructor_offerings(actor=self.w.admin, semester_id=self.p["second"],
                                             instructor_account_id=self.w.instructor.pk)
        self.assertEqual(sorted((o["subject"]["code"], o["section"]["name"]) for o in mine["results"]),
                         [("IT 102", "BSIT - 1A"), ("IT 102", "BSIT - 1C"), ("IT 102L", "BSIT - 1A")])
        with self.assertRaises(IntegrityError), transaction.atomic():  # one current instructor per class
            TeachingAssignment.objects.create(offering=SubjectOffering.objects.get(section_id=c), instructor=self.w.instructor2,
                                              active_slot=1, assigned_by=self.w.admin)

    def test_revoked_class_is_reused_and_history_kept(self):
        made = self.assign(self.w.instructor, "prog")["results"][0]
        teaching.end_assignment(actor=self.w.admin, offering_id=made["offering_id"],
                                expected_assignment_id=made["assignment"]["assignment_id"], reason_code="schedule_change")
        self.assertEqual(self.table(assignment="unassigned"), [(None, "010021", "IT 102", "Computer Programming 1",
                                                                "BSIT - 1A")])
        options = teaching.subject_options(actor=self.w.admin, semester_id=self.p["second"], section_id=self.sid)
        self.assertEqual(options["results"][0]["state"], "available")
        error = self.conflict("mis_code_recorded", self.assign, self.w.instructor2, "prog", codes={"prog": "GT99"})
        self.assertEqual(error.details, ("IT 102",))  # MT-05: an existing class keeps its recorded code
        again = self.assign(self.w.instructor2, "prog", codes={"prog": None})["results"][0]  # omitted: reused
        self.assertEqual(again["offering_id"], made["offering_id"])  # the class record is reused, never duplicated
        self.assertEqual(again["mis_code"], "010021")
        self.assertEqual(SubjectOffering.objects.count(), 1)
        history = teaching.assignment_history(actor=self.w.admin, offering_id=made["offering_id"])["results"]
        self.assertEqual([(h["instructor"]["ctug_id"], h["status"]) for h in history],
                         [("WF1101-INST2", "Active"), ("WF1101-INST1", "Ended")])
        self.assertEqual(AcademicConfigurationAuditLog.objects.filter(action="academic.offering.create").count(), 1)

    def test_curriculum_resolution_rules(self):
        s2a = self.section("A", year_level=2)
        self.conflict("no_curriculum", self.assign, self.w.instructor, "prog", section=s2a)
        blocked = teaching.subject_options(actor=self.w.admin, semester_id=self.p["second"], section_id=s2a)
        self.assertEqual((blocked["blocker"], blocked["curriculum"], blocked["results"]), ("no_curriculum", None, []))
        math, lab = self.p["math"]["subject_id"], self.p["prog_lab"]["subject_id"]
        newer = cfg.create_curriculum(actor=self.w.admin, section_id=self.sid, label="2027",
                                      first_term_subject_ids=[math], second_term_subject_ids=[lab])
        self.conflict("ambiguous_curriculum", self.assign, self.w.instructor, "prog_lab")
        self.assertEqual(teaching.subject_options(actor=self.w.admin, semester_id=self.p["second"],
                                                  section_id=self.sid)["blocker"], "ambiguous_curriculum")
        cfg.retire_curriculum(actor=self.w.admin, curriculum_id=newer["curriculum_id"], expected_version=newer["version"],
                              confirmed=True)
        self.assign(self.w.instructor, "prog")
        # Once the section has classes this semester, its version is fixed: they never mix versions.
        cfg.create_curriculum(actor=self.w.admin, section_id=self.sid, label="2028", first_term_subject_ids=[math],
                              second_term_subject_ids=[lab])
        made = self.assign(self.w.instructor, "prog_lab")["results"][0]
        self.assertEqual(made["curriculum"]["label"], "2024 Revised")
        original = CurriculumVersion.objects.get(pk=self.p["curriculum"]["curriculum_id"])
        self.assertEqual(cfg.get_curriculum(actor=self.w.admin, curriculum_id=original.pk)["can_edit"], False)  # in use

    def test_each_class_has_its_own_mis_code_across_sections_and_school_years(self):
        """MT-05 scenarios 3-5 and 7: one Subject with a different MIS code in every class section and School Year
        (BSIT - 1A GT61, BSIT - 1B GT81, next year BSIT - 1A GT85); a later year never changes an earlier class,
        and the code is stored exactly as entered (leading zeros and letter case)."""
        prog = self.p["prog"]["subject_id"]
        b = self.section("B")
        first = self.assign(self.w.instructor, "prog", codes={"prog": "GT61"})["results"][0]
        second = self.assign(self.w.instructor2, "prog", section=b, codes={"prog": "GT81"})["results"][0]
        later = services.create_school_year(actor=self.w.admin, start_year=2027)
        later_second = next(s["semester_id"] for s in later["semesters"] if s["term"] == "second")
        next_year = self.assign(self.w.instructor, "prog", semester=later_second, school_year=later["school_year_id"],
                                codes={"prog": "GT85"})["results"][0]
        self.assertEqual([(r["mis_code"], r["subject"]["code"], r["section"]["name"]) for r in (first, second, next_year)],
                         [("GT61", "IT 102", "BSIT - 1A"), ("GT81", "IT 102", "BSIT - 1B"), ("GT85", "IT 102", "BSIT - 1A")])
        self.assertEqual(len({first["offering_id"], second["offering_id"], next_year["offering_id"]}), 3)
        self.assertEqual(cfg.get_offering(actor=self.w.admin, offering_id=first["offering_id"])["mis_code"], "GT61")
        self.assertEqual(SubjectOffering.objects.filter(subject_id=prog).count(), 3)  # one Subject, three classes
        reused = self.assign(self.w.instructor2, "prog_lab", semester=later_second, school_year=later["school_year_id"],
                             codes={"prog_lab": "GT61"})["results"][0]  # a code of ANOTHER semester may recur
        self.assertEqual(reused["mis_code"], "GT61")
        c = self.section("C")
        exact = self.assign(self.w.instructor, "prog", section=c, codes={"prog": " 0010-aB\u3000"})["results"][0]
        self.assertEqual((exact["mis_code"], SubjectOffering.objects.get(pk=exact["offering_id"]).mis_code),
                         ("0010-aB", "0010-aB"))  # trimmed only; zeros and case kept
        self.assertIsNone(Subject.objects.get(pk=prog).mis_code)
        self.assertEqual(CurriculumVersion.objects.count(), 1)  # new codes never need a new Curriculum
        with self.assertRaises(IntegrityError), transaction.atomic():  # identity: (semester, section, subject)
            SubjectOffering.objects.create(semester_id=self.p["second"], section_id=self.sid, subject_id=prog,
                                           curriculum_subject_id=self.p["entries"]["IT 102"], created_by=self.w.admin)
        with self.assertRaises(IntegrityError), transaction.atomic():  # UNIQUE(semester, mis_code), any letter case
            SubjectOffering.objects.filter(pk=second["offering_id"]).update(mis_code="gt61")
        self.assertEqual(cfg.get_offering(actor=self.w.admin, offering_id=second["offering_id"])["mis_code"], "GT81")
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT DATABASE()")
            self.assertEqual(cursor.fetchone()[0], settings.REGISTRATION_TEST_DATABASE)
            cursor.execute("SELECT CHARACTER_SET_NAME, COLLATION_NAME, COLUMN_TYPE, IS_NULLABLE "
                           "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                           "AND TABLE_NAME = 'academic_subject_offerings' AND COLUMN_NAME = 'mis_code'")
            self.assertEqual(cursor.fetchone(), ("utf8mb4", "utf8mb4_unicode_ci", "varchar(20)", "YES"))
            cursor.execute("SELECT INDEX_NAME, NON_UNIQUE, GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX) "
                           "FROM information_schema.STATISTICS WHERE TABLE_SCHEMA = DATABASE() "
                           "AND TABLE_NAME = 'academic_subject_offerings' AND INDEX_NAME IN "
                           "('academic_offerings_semester_mis_unique', 'academic_offerings_natural_key') "
                           "GROUP BY INDEX_NAME, NON_UNIQUE ORDER BY INDEX_NAME")
            self.assertEqual(cursor.fetchall(), (("academic_offerings_natural_key", 0, "semester_id,section_id,subject_id"),
                                                 ("academic_offerings_semester_mis_unique", 0, "semester_id,mis_code")))

    def test_table_search_filters_and_subject_option_search(self):
        b = self.section("B")
        self.assign(self.w.instructor, "prog", "prog_lab")
        made = self.assign(self.w.instructor2, "prog", section=b)["results"][0]
        teaching.end_assignment(actor=self.w.admin, offering_id=made["offering_id"],
                                expected_assignment_id=made["assignment"]["assignment_id"], reason_code="schedule_change")
        codes = lambda **q: [(row[1], row[4]) for row in self.table(**q)]  # noqa: E731
        self.assertEqual(codes(q="010021"), [("010021", "BSIT - 1A"), ("010021-1B", "BSIT - 1B")])
        self.assertEqual(len(codes(q="\x8501002\u3000")), 3)  # MIS fragment with the identifier's own trim rule
        self.assertEqual(codes(q="IT 102L"), [("010022", "BSIT - 1A")])
        self.assertEqual(codes(q="laboratory"), [("010022", "BSIT - 1A")])
        self.assertEqual(codes(q="WF1101-INST1"), [("010021", "BSIT - 1A"), ("010022", "BSIT - 1A")])
        self.assertEqual(codes(assignment="unassigned"), [("010021-1B", "BSIT - 1B")])
        self.assertEqual(codes(section_id=b), [("010021-1B", "BSIT - 1B")])
        listing = teaching.list_subject_assignments(actor=self.w.admin, semester_id=self.p["second"])
        self.assertEqual(listing["counts"], {"total": 3, "assigned": 2, "unassigned": 1})
        self.invalid("assignment", teaching.list_subject_assignments, actor=self.w.admin, semester_id=self.p["second"],
                     assignment="all")
        option = lambda q: [o["code"] for o in teaching.subject_options(  # noqa: E731
            actor=self.w.admin, semester_id=self.p["second"], section_id=b, q=q)["results"]]
        # MT-05: the MIS search matches THIS section's classes only (1A's 010022 is another class).
        self.assertEqual((option("010021-1b"), option("010022"), option("programming 1 lab"), option("it 102")),
                         (["IT 102"], [], ["IT 102L"], ["IT 102", "IT 102L"]))
        rows = teaching.subject_options(actor=self.w.admin, semester_id=self.p["second"], section_id=b)["results"]
        self.assertEqual([(o["code"], o["state"], o["problem"], o["mis_code"]) for o in rows],
                         [("IT 102", "available", None, "010021-1B"),  # existing class: its code is reused
                          ("IT 102L", "available", None, None)])  # no class yet: the code is entered in the batch
        found = teaching.assignment_sections(actor=self.w.admin, q="BSIT - 1B")["results"]
        self.assertEqual([s["section_id"] for s in found], [b])

    def test_activation_needs_a_class_with_a_valid_mis_code(self):
        services.update_semester_dates(actor=self.w.admin, semester_id=self.p["first"], start_date="2026-08-10",
                                       end_date="2026-12-18", expected_version=1)
        legacy = SubjectOffering.objects.create(semester_id=self.p["first"], section_id=self.sid,
                                                curriculum_subject_id=self.p["entries"]["MATH 101"],
                                                subject_id=self.p["math"]["subject_id"], created_by=self.w.admin)

        def offerings_check():
            return lifecycle.activation_preview(actor=self.w.admin, semester_id=self.p["first"])["prerequisites"][2]
        self.assertEqual(offerings_check(), {"key": "academic_offerings", "status": "missing", "reason": "no_valid_offerings"})
        Subject.objects.filter(pk=self.p["math"]["subject_id"]).update(mis_code="10024")
        self.assertEqual(offerings_check()["status"], "missing")  # MT-05: a legacy Subject code is never the class's
        SubjectOffering.objects.filter(pk=legacy.pk).update(mis_code="10024")
        self.assertEqual(offerings_check()["status"], "ready")  # the class's own code
        SubjectOffering.objects.filter(pk=legacy.pk).update(mis_code="\uff29\uff34-1")
        self.assertEqual(offerings_check()["status"], "missing")  # outside the MIS format
        SubjectOffering.objects.filter(pk=legacy.pk).update(mis_code="10024")
        cfg.set_section_status(actor=self.w.admin, section_id=self.sid, status="Inactive", expected_version=1)
        self.assertEqual(offerings_check()["status"], "missing")  # re-validated, never assumed

    def test_deactivated_semesters_can_be_repaired_closed_ones_cannot(self):
        made = self.assign(self.w.instructor, "math", semester=self.p["first"])["results"][0]
        Semester.objects.filter(pk=self.p["first"]).update(status="Deactivated", activated_at=timezone.now(),
                                                           start_date="2026-08-10", end_date="2026-12-18")
        moved = teaching.assign_instructor(actor=self.w.admin, offering_id=made["offering_id"],
                                           instructor_account_id=self.w.instructor2.pk,
                                           expected_assignment_id=made["assignment"]["assignment_id"])
        b = self.section("B")
        self.assign(self.w.instructor, "math", semester=self.p["first"], section=b)
        Semester.objects.filter(pk=self.p["first"]).update(status="Closed", closed_at=timezone.now())
        self.conflict("period_closed", self.assign, self.w.instructor, "math", semester=self.p["first"],
                      section=self.section("C"))
        self.conflict("period_closed", teaching.end_assignment, actor=self.w.admin, offering_id=made["offering_id"],
                      expected_assignment_id=moved["assignment"]["assignment_id"], reason_code="schedule_change")
        closed = teaching.subject_options(actor=self.w.admin, semester_id=self.p["first"], section_id=self.sid)
        self.assertEqual(closed["blocker"], "period_closed")


# ---- Reassignment, revocation and eligibility of one class -----------------------------------------

@override_settings(**CONFIG)
class TeachingAssignmentTests(Base):
    def setUp(self):
        self.p = build_plan(self.w)
        self.oid = add_class(self.w, self.p, self.p["first"]).pk  # an unassigned class (for example after revocation)

    def assign(self, account, expected=None):
        return teaching.assign_instructor(actor=self.w.admin, offering_id=self.oid, instructor_account_id=account.pk,
                                          expected_assignment_id=expected)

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

    def test_replacing_the_instructor_keeps_the_class_mis_code(self):
        """MT-05 scenario 6: the MIS code belongs to the class, so an instructor replacement never changes it."""
        first = self.assign(self.w.instructor)
        second = self.assign(self.w.instructor2, first["assignment"]["assignment_id"])
        self.assertEqual((first["mis_code"], second["mis_code"]), ("10024", "10024"))
        self.assertEqual(second["assignment"]["instructor"]["ctug_id"], "WF1101-INST2")
        self.assertEqual(SubjectOffering.objects.get(pk=self.oid).mis_code, "10024")
        self.assertFalse(AcademicConfigurationAuditLog.objects.filter(action="academic.offering.mis_code").exists())

    def test_a_class_mis_code_is_entered_or_corrected_only_while_unreferenced(self):
        """MT-05: ``correct_mis_code`` changes ONE class's code under the semester's uniqueness rule; a stale view,
        an unchanged or invalid code, a code another class uses and a Closed semester are refused."""
        payload = cfg.get_offering(actor=self.w.admin, offering_id=self.oid)
        self.assertEqual((payload["mis_code"], payload["mis_code_editable"]), ("10024", True))
        call = dict(actor=self.w.admin, offering_id=self.oid)
        self.conflict("no_change", teaching.correct_mis_code, **call, mis_code=" 10024 ", expected_mis_code="10024")
        self.conflict("assignment_changed", teaching.correct_mis_code, **call, mis_code="GT61", expected_mis_code="99999")
        self.conflict("assignment_changed", teaching.correct_mis_code, **call, mis_code="GT61", expected_mis_code=None)
        for bad in ("GT 61", "-GT61", "", None, 61):
            with self.subTest(bad=bad):
                self.invalid("mis_code", teaching.correct_mis_code, **call, mis_code=bad, expected_mis_code="10024")
        self.invalid("expected_mis_code", teaching.correct_mis_code, **call, mis_code="GT61", expected_mis_code=10024)
        add_class(self.w, self.p, self.p["first"], subject="IT 102", mis_code="GT70")
        error = self.conflict("mis_code_exists", teaching.correct_mis_code, **call, mis_code="gt70",
                              expected_mis_code="10024")
        self.assertEqual(error.details, ("gt70",))
        corrected = teaching.correct_mis_code(**call, mis_code=" 0gT-61 ", expected_mis_code="10024")
        self.assertEqual((corrected["mis_code"], corrected["mis_code_editable"]), ("0gT-61", True))
        audit = AcademicConfigurationAuditLog.objects.filter(action="academic.offering.mis_code").get()
        self.assertEqual((audit.entity_id, audit.old_value, audit.new_value),
                         (self.oid, {"mis_code": "10024"}, {"mis_code": "0gT-61"}))
        legacy = add_class(self.w, self.p, self.p["first"], subject="IT 102L", mis_code=None)  # a legacy class
        entered = teaching.correct_mis_code(actor=self.w.admin, offering_id=legacy.pk, mis_code="GT71",
                                            expected_mis_code=None)
        self.assertEqual(entered["mis_code"], "GT71")
        Semester.objects.filter(pk=self.p["first"]).update(status="Closed", activated_at=timezone.now(),
                                                           closed_at=timezone.now(), start_date="2026-08-10",
                                                           end_date="2026-12-18")
        self.assertFalse(cfg.get_offering(actor=self.w.admin, offering_id=self.oid)["mis_code_editable"])
        self.conflict("period_closed", teaching.correct_mis_code, **call, mis_code="GT72", expected_mis_code="0gT-61")
        self.assertEqual(SubjectOffering.objects.get(pk=self.oid).mis_code, "0gT-61")

    def test_closed_periods_keep_their_teaching_history(self):
        current = self.assign(self.w.instructor)["assignment"]
        Semester.objects.filter(pk=self.p["first"]).update(status="Closed", activated_at=timezone.now(),
                                                           closed_at=timezone.now(), start_date="2026-08-10",
                                                           end_date="2026-12-18")
        self.conflict("period_closed", self.assign, self.w.instructor2, current["assignment_id"])
        self.conflict("period_closed", teaching.end_assignment, actor=self.w.admin, offering_id=self.oid,
                      expected_assignment_id=current["assignment_id"], reason_code="schedule_change")
        self.conflict("period_closed", teaching.assign_subjects, actor=self.w.admin,
                      instructor_account_id=self.w.instructor2.pk, school_year_id=self.p["year"]["school_year_id"],
                      semester_id=self.p["first"], section_id=self.p["section"]["section_id"],
                      subjects=[{"subject_id": self.p["math"]["subject_id"], "mis_code": "010024"}])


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
                               (teaching.assign_subjects, dict(instructor_account_id=1, school_year_id=1, semester_id=1,
                                                               section_id=1,
                                                               subjects=[{"subject_id": 1, "mis_code": "A1"}])),
                               (teaching.list_subject_assignments, dict(semester_id=1)),
                               (teaching.subject_options, dict(semester_id=1, section_id=1)),
                               (teaching.assignment_sections, {})):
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
                ("WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED", teaching.assign_instructor,
                 dict(offering_id=1, instructor_account_id=1, expected_assignment_id=None)),
                ("WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED", teaching.assign_subjects,
                 dict(instructor_account_id=1, school_year_id=1, semester_id=1, section_id=1,
                      subjects=[{"subject_id": 1, "mis_code": "A1"}]))):
            with self.subTest(setting=setting, fn=fn.__name__), override_settings(**{setting: False}), \
                    self.assertRaises(services.AcademicPeriodFeatureDisabled):
                fn(actor=self.w.admin, **kwargs)
        self.assertFalse(lifecycle.transitions_enabled())  # configuration switches never enable transitions
        # AC-V03: no standalone offering write remains to bypass Instructor Subject Assignments.
        for removed in ("create_offering", "generate_offerings", "update_offering", "remove_offering",
                        "generation_preview", "offering_candidates", "applicable_curricula"):
            self.assertFalse(hasattr(cfg, removed), removed)
        self.assertFalse(hasattr(teaching, "assign_offerings"))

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
        offering = {"offering_id": add_class(w, p, p["first"]).pk}
        results = self.race(*[
            (lambda inst=inst: teaching.assign_instructor(actor=w.admin, offering_id=offering["offering_id"],
                                                          instructor_account_id=inst.pk, expected_assignment_id=None))
            for inst in (w.instructor, w.instructor2)])
        self.assertEqual(sum(r[0] == "ok" for r in results), 1, results)
        self.assertTrue(all(isinstance(r[1], cfg.ConfigurationConflict) and r[1].reason == "assignment_changed"
                            for r in results if r[0] == "error"))
        self.assertEqual(TeachingAssignment.objects.filter(status="Active").count(), 1)

    def subject_world(self):
        w = ConfigWorld()
        return w, build_plan(w)

    @staticmethod
    def assign(w, p, instructor, keys, section_id=None, codes=None):
        codes = codes or {"prog": "010021", "prog_lab": "010022"}
        return lambda: teaching.assign_subjects(actor=w.admin, instructor_account_id=instructor.pk,
                                                school_year_id=p["year"]["school_year_id"], semester_id=p["second"],
                                                section_id=section_id or p["section"]["section_id"],
                                                subjects=[{"subject_id": p[k]["subject_id"], "mis_code": codes[k]}
                                                          for k in keys])

    @override_settings(**CONFIG)
    def test_overlapping_subject_assignments_never_double_assign(self):
        w, p = self.subject_world()
        results = self.race(self.assign(w, p, w.instructor, ("prog", "prog_lab")),
                            self.assign(w, p, w.instructor2, ("prog_lab",)))
        self.assertEqual(sum(r[0] == "ok" for r in results), 1, results)
        loser = next(r[1] for r in results if r[0] == "error")
        self.assertEqual((type(loser), loser.reason), (cfg.ConfigurationConflict, "already_assigned"))
        active = TeachingAssignment.objects.filter(status="Active")
        self.assertEqual(active.values("instructor_id").distinct().count(), 1)  # the winner's batch only
        self.assertEqual(SubjectOffering.objects.count(), active.count())  # no orphaned class record

    @override_settings(**CONFIG)
    def test_concurrent_assignments_in_one_section_never_duplicate_a_class(self):
        w, p = self.subject_world()
        results = self.race(self.assign(w, p, w.instructor, ("prog",)), self.assign(w, p, w.instructor2, ("prog_lab",)),
                            self.assign(w, p, w.instructor2, ("prog",)))
        self.assertEqual(sorted(r[0] for r in results), ["error", "ok", "ok"], results)
        self.assertEqual(next(r[1] for r in results if r[0] == "error").reason, "already_assigned")
        self.assertEqual(SubjectOffering.objects.count(), 2)
        self.assertEqual(TeachingAssignment.objects.filter(status="Active").count(), 2)

    @override_settings(**CONFIG)
    def test_the_same_subject_in_two_sections_concurrently_gets_two_class_codes(self):
        w, p = self.subject_world()
        other = cfg.create_section(actor=w.admin, course_id=p["course"]["course_id"], year_level=1, section_letter="B")
        results = self.race(self.assign(w, p, w.instructor, ("prog",), codes={"prog": "GT61"}),
                            self.assign(w, p, w.instructor2, ("prog",), other["section_id"], codes={"prog": "GT81"}))
        self.assertEqual([r[0] for r in results], ["ok", "ok"], results)
        self.assertEqual(sorted(r[1]["results"][0]["mis_code"] for r in results), ["GT61", "GT81"])
        self.assertEqual(SubjectOffering.objects.values("section_id").distinct().count(), 2)

    @override_settings(**CONFIG)
    def test_two_sections_racing_for_one_mis_code_record_it_once(self):
        """MT-05: two batches giving different classes of one semester the same code (any case): exactly one wins;
        the other is refused whole (``mis_code_exists`` or the UNIQUE index) and leaves nothing partial."""
        w, p = self.subject_world()
        other = cfg.create_section(actor=w.admin, course_id=p["course"]["course_id"], year_level=1, section_letter="B")
        results = self.race(self.assign(w, p, w.instructor, ("prog", "prog_lab"),
                                        codes={"prog": "GT61", "prog_lab": "GT62"}),
                            self.assign(w, p, w.instructor2, ("prog",), other["section_id"], codes={"prog": "gt61"}))
        self.assertEqual(sorted(r[0] for r in results), ["error", "ok"], results)
        loser = next(r[1] for r in results if r[0] == "error")
        self.assertTrue(isinstance(loser, cfg.ConfigurationConflict) and loser.reason in ("mis_code_exists",
                                                                                          "constraint_conflict"), results)
        self.assertEqual(SubjectOffering.objects.filter(mis_code="GT61").count(), 1)
        self.assertEqual(SubjectOffering.objects.count(), TeachingAssignment.objects.filter(status="Active").count())

    @override_settings(**CONFIG)
    def test_concurrent_mis_code_corrections_record_exactly_one_code(self):
        """MT-05: administrators correcting one class's code at once never overwrite each other."""
        w = ConfigWorld()
        p = build_plan(w)
        offering = add_class(w, p, p["first"], mis_code="030-0")
        results = self.race(*[(lambda code=code: teaching.correct_mis_code(
            actor=w.admin, offering_id=offering.pk, mis_code=code, expected_mis_code="030-0"))
            for code in ("030-A", "030-B", "030-C")])
        self.assertEqual(sum(r[0] == "ok" for r in results), 1, results)
        self.assertTrue(all(isinstance(r[1], cfg.ConfigurationConflict) and r[1].reason == "assignment_changed"
                            for r in results if r[0] == "error"), results)
        winner = next(r[1]["mis_code"] for r in results if r[0] == "ok")
        self.assertEqual(SubjectOffering.objects.get(pk=offering.pk).mis_code, winner)
        self.assertEqual(AcademicConfigurationAuditLog.objects.filter(action="academic.offering.mis_code").count(), 1)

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
