"""Academic Configuration (WF-11): courses, subjects, sections, curricula and the internal class records.

Owner-authorized restricted local development (25 Nov 2026; revised 30 Nov 2026). These are
CTU-G Workspace's own configuration records, used by semester activation and Student Semester
Onboarding. They never claim to change, or to prove, institutional CTU enrollment.

Authorization: every call goes through apps.academic.services.authorize with the area's EXACT
catalogue code (pinned v2.0 codes; the v2.3 clarifications are under independent review):

=========  ========================================  =====================================
Area       Code                                      Scope basis
=========  ========================================  =====================================
courses    academic.courses.manage                   "Maintain approved course definitions"
subjects   clearance.subjects.manage                 "Maintain subjects and lecture/lab units" (one Units value)
sections   academic.sections.manage                  "course/year/section definitions"
curricula  academic.courses.manage  (v2.3 clarified) course curriculum definitions
offerings  academic.periods.manage  (v2.3 clarified) semester lookup, readiness (read-only)
teaching   clearance.teaching_assignments.manage     "subject/period/section" instructors
=========  ========================================  =====================================

Curricula and teaching assignments keep their own default-off write switch
(``write_setting``). Writes re-authorize under the shared academic locks and commit with an
append-only AcademicConfigurationAuditLog row; a referenced record is retired, never deleted.

Revision (30 Nov 2026):
* Subjects: classification is retired from the API. AC-V06 (2 Dec 2026) replaced the mutually exclusive
  lecture and laboratory units with one optional, unclassified ``units`` value (0.0-30.0, one decimal place).
* Sections: course + year level + canonical letter A-D; the name is derived ("BSIT - 1A").
* Curricula: created directly (Published) from a section, for that section's course and year level,
  with First and Second semester subject lists in one transaction. Reusable by every section of the
  same course and year level. A referenced version is protected: create a replacement version.

Revision AC-V03 / AC-V05 (1 Dec 2026): Subject Offerings are no longer a mini-feature. There is no
standalone offering write (generation, individual creation, MIS-code editing and cancellation were
removed so nothing bypasses the assignment workflow). The internal SubjectOffering class records are
created automatically by Instructor Subject Assignments (apps.academic.teaching.assign_subjects) and
keep their natural key (semester, section, subject).

Revision MT-05 (4 Dec 2026): the MIS code belongs to the CLASS, never to the reusable Subject. Subjects hold
only code, title / description and optional units; the class record's own ``mis_code`` (``offering_mis_code``)
is entered in the assignment batch, reused for another instructor of the same class, and fixed once any
Student record references the class (apps.academic.teaching.correct_mis_code). academic.0010 copied the
former Subject codes onto the classes that displayed them.
"""

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction
from django.db.models import Count, F, Q
from django.db.models.functions import Collate

from apps.accounts.fields import CurrentTimestamp

from . import services
from .models import (
    MAX_UNITS, MAX_YEAR_LEVEL, MIN_YEAR_LEVEL, SECTION_LETTERS, AcademicConfigurationAuditLog, Course,
    CurriculumStatus, CurriculumSubject, CurriculumVersion, DefinitionStatus, Section, Semester, SemesterStatus,
    SemesterTerm, Subject, SubjectOffering,
)
from .periods import term_key

CONFIG_SETTING = "WORKSPACE_ACADEMIC_CONFIGURATION_ENABLED"
PAGE_SIZE = 50
MAX_PLAN_SUBJECTS = 30
MAX_ID = services.MAX_ID
DB = DEFAULT_DB_ALIAS
UNSET = object()


@dataclass(frozen=True)
class Area:
    key: str
    permission_code: str
    write_setting: str | None
    exact_scope: bool


AREAS = {
    "courses": Area("courses", "academic.courses.manage", None, True),
    "subjects": Area("subjects", "clearance.subjects.manage", None, True),
    "sections": Area("sections", "academic.sections.manage", None, True),
    "curricula": Area("curricula", "academic.courses.manage", "WORKSPACE_ACADEMIC_CURRICULUM_WRITES_ENABLED", False),
    "offerings": Area("offerings", "academic.periods.manage", "WORKSPACE_ACADEMIC_OFFERING_WRITES_ENABLED", False),
    "teaching": Area("teaching", "clearance.teaching_assignments.manage",
                     "WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED", True),
}


class ConfigurationConflict(Exception):
    """A fixed, non-sensitive refusal (409); nothing changed. ``details`` are record codes only."""

    REASONS = frozenset({
        "code_exists", "label_exists", "section_exists", "entry_exists", "offering_exists", "stale_version",
        "in_use", "invalid_transition", "not_available", "not_draft", "not_published", "curriculum_empty",
        "period_closed", "period_not_draft", "reference_mismatch", "offering_in_use", "assignment_changed",
        "no_change", "instructor_ineligible", "constraint_conflict", "mis_code_exists", "version_mixing",
        "not_applicable", "already_assigned", "cross_semester", "legacy_curriculum", "incomplete_batch",
        "unresolved_requirements", "no_curriculum", "ambiguous_curriculum", "not_in_curriculum",
        "mis_code_missing", "period_mismatch", "mis_code_recorded", "mis_code_locked",
    })

    def __init__(self, reason, details=()):
        self.reason = reason if reason in self.REASONS else "constraint_conflict"
        self.details = tuple(str(d)[:40] for d in details)[:30]
        super().__init__("The academic configuration could not be changed.")


# ---- Gates and authorization ----------------------------------------------------------------

def configuration_enabled():
    return getattr(settings, CONFIG_SETTING, False) is True


def write_enabled(area):
    return configuration_enabled() and (area.write_setting is None or getattr(settings, area.write_setting, False) is True)


def feature_flags():
    """Server switch state for the UI (never authorization)."""
    return {"curriculum_writes": write_enabled(AREAS["curricula"]), "teaching_assignments": write_enabled(AREAS["teaching"])}


def authorize_read(actor, area_key):
    return services.authorize(actor, AREAS[area_key].permission_code, gate=configuration_enabled)


def write(actor, area_key, fn):
    """Pre-check, then lock + re-authorize + run ``fn(auth)`` + audit in ONE durable transaction."""
    area = AREAS[area_key]
    if not configuration_enabled():
        raise services.AcademicPeriodUnavailable("Academic configuration is not activated.")
    if not write_enabled(area):
        raise services.AcademicPeriodFeatureDisabled("This academic-configuration change is not enabled.")
    def gate():
        return write_enabled(area)
    services.authorize(actor, area.permission_code, gate=gate)
    try:
        with transaction.atomic(using=DB, durable=True):
            auth = services.lock_and_authorize(actor, area.permission_code, gate=gate)
            return fn(auth)
    except IntegrityError as exc:
        # Natural keys are checked under the lock first; this is the database backstop.
        raise ConfigurationConflict("constraint_conflict") from exc


def audit(auth, action, entity_type, entity_id, old=None, new=None, reason="configuration_change"):
    if not transaction.get_connection(DB).in_atomic_block:
        raise services.AcademicPeriodUnavailable("Audit requires the change's transaction.")
    AcademicConfigurationAuditLog.objects.using(DB).create(
        actor_account=auth.account, acting_role_id=auth.acting_role_id, action=action, entity_type=entity_type,
        entity_id=entity_id, old_value=old, new_value=new, reason=reason)


# ---- Input normalization (fixed field codes; submitted values are never echoed) ----------------

_CODE = re.compile(r"[A-Z0-9](?:[A-Z0-9 .\-/]{0,18}[A-Z0-9])?", re.ASCII)
# Workspace format, pending institutional confirmation. Use Unicode White_Space (as in the frontend)
# at the edges only. MySQL uses the column collation for identity, separately from this input rule.
_MIS_WHITESPACE = "\t\n\v\f\r \x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"
_MIS = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,18}[A-Za-z0-9])?")
_MIS_FRAGMENT = re.compile(r"[A-Za-z0-9-]{1,20}")
# Subject units: plain decimal notation only (no sign, exponent or inner spaces).
_UNITS = re.compile(r"\d{1,3}(?:\.\d{1,6})?", re.ASCII)
UNITS_STEP = Decimal("0.1")


def _invalid(field, code="invalid"):
    raise services.AcademicPeriodInvalid({field: code})


def normalize_code(raw, field):
    if type(raw) is not str:
        _invalid(field)
    text = " ".join(unicodedata.normalize("NFKC", raw).split()).upper()
    if not _CODE.fullmatch(text):
        _invalid(field)
    return text


def valid_mis_code(value):
    """Check a stored code without rewriting a historical value."""
    return isinstance(value, str) and _MIS.fullmatch(value) is not None


def parse_mis_code(raw, field="mis_code", *, required=True):
    """Trim surrounding whitespace and validate the preserved identifier."""
    if raw is None and not required:
        return None
    if type(raw) is not str:
        _invalid(field, "required" if raw is None else "invalid")
    text = raw.strip(_MIS_WHITESPACE)
    if not text:
        if required:
            _invalid(field, "required")
        return None
    if not valid_mis_code(text):
        _invalid(field)
    return text


def clean_text(raw, field, max_len, required=True):
    if raw is None and not required:
        return None
    if type(raw) is not str:
        _invalid(field)
    text = " ".join(unicodedata.normalize("NFKC", raw).split())
    if not text:
        if required:
            _invalid(field, "required")
        return None
    if len(text) > max_len or any(unicodedata.category(ch).startswith("C") for ch in text):
        _invalid(field)
    return text


def parse_units(raw, field="units"):
    """Optional subject units: None or "" -> NULL (never zero). Otherwise 0 to MAX_UNITS with at most
    one significant decimal place (column DECIMAL(3,1), CHECK academic_subjects_units_range). Excess
    precision is REFUSED, never rounded ("3.10" is the value 3.1), because MySQL would silently round it.
    Zero is a recorded value, distinct from NULL."""
    if raw is None:
        return None
    if type(raw) not in (int, float, str):  # bool is excluded by the exact type test
        _invalid(field)
    text = str(raw).strip()
    if type(raw) is str and not text:
        return None
    if not _UNITS.fullmatch(text):
        _invalid(field, "out_of_range" if text.startswith("-") else "invalid")
    value = Decimal(text)
    if value > MAX_UNITS:
        _invalid(field, "out_of_range")
    if value != value.quantize(UNITS_STEP):
        _invalid(field, "precision")
    return value.quantize(UNITS_STEP)


def parse_year_level(raw, field="year_level"):
    if type(raw) is not int or not MIN_YEAR_LEVEL <= raw <= MAX_YEAR_LEVEL:
        _invalid(field)
    return raw


def parse_letter(raw, field="section_letter"):
    if type(raw) is not str or raw.strip().upper() not in SECTION_LETTERS:
        _invalid(field)
    return raw.strip().upper()


def parse_term(raw):
    terms = {"first": SemesterTerm.FIRST, "second": SemesterTerm.SECOND}
    if type(raw) is not str or raw not in terms:
        _invalid("term")
    return terms[raw]


def parse_id(raw, field):
    if type(raw) is not int or not 1 <= raw <= MAX_ID:
        _invalid(field)
    return raw


def parse_id_list(raw, field, max_items, allow_empty=True):
    if (type(raw) is not list or len(raw) > max_items or (not allow_empty and not raw)
            or any(type(i) is not int or not 1 <= i <= MAX_ID for i in raw)):
        _invalid(field)
    if len(set(raw)) != len(raw):
        _invalid(field, "duplicate")
    return list(raw)


def parse_version(raw):
    return parse_id(raw, "expected_version")


def parse_status(raw):
    if type(raw) is not str or raw not in DefinitionStatus.values:
        _invalid("status")
    return raw


def parse_page(raw):
    if type(raw) is not int or not 1 <= raw <= 500:
        _invalid("page")
    return raw


def parse_search(raw):
    if raw is None:
        return None
    if type(raw) is not str:
        _invalid("q")
    text = " ".join(raw.split())
    if not text:
        return None
    if len(text) > 50 or not all(" " <= ch <= "~" for ch in text):
        _invalid("q")
    return text


def mis_search_terms(raw, fields=("mis_code",)):
    """Keep the general search and match MIS fragments with the identifier's own trim rule.

    The default matches a class (offering) queryset by its own MIS code (MT-05); the returned Q is empty
    (falsy) when the text cannot be part of a MIS code."""
    text = parse_search(raw)
    fragment = raw.strip(_MIS_WHITESPACE) if text else ""
    if not _MIS_FRAGMENT.fullmatch(fragment):
        return text, Q()
    match = Q()
    for field in fields:
        match |= Q(**{f"{field}__icontains": fragment})
    return text, match


offering_search_terms = mis_search_terms


def _iso(value):
    return value.isoformat() if value is not None and hasattr(value, "isoformat") else None


def _units(value):
    return None if value is None else str(value)


def _page(qs, page):
    start = (page - 1) * PAGE_SIZE
    rows = list(qs[start:start + PAGE_SIZE + 1])
    return rows[:PAGE_SIZE], len(rows) > PAGE_SIZE


def _listing(qs, page, payload, **extra):
    rows, has_next = _page(qs, page)
    return {"results": [payload(r) for r in rows], "page": page, "page_size": PAGE_SIZE, "has_next": has_next,
            "total": qs.count(), **extra}


def _locked(model, pk):
    row = model.objects.using(DB).select_for_update().filter(pk=pk).first()
    if row is None:
        raise services.AcademicPeriodNotFound()
    return row


def _check_version(row, expected):
    if row.version != expected:
        raise ConfigurationConflict("stale_version")


_STATUS_TRANSITIONS = {
    DefinitionStatus.ACTIVE: {DefinitionStatus.INACTIVE, DefinitionStatus.RETIRED},
    DefinitionStatus.INACTIVE: {DefinitionStatus.ACTIVE, DefinitionStatus.RETIRED},
    DefinitionStatus.RETIRED: set(),  # terminal: retired definitions are preserved, never reused
}


def _bump(model, row, **changes):
    model.objects.using(DB).filter(pk=row.pk, version=row.version).update(
        version=row.version + 1, updated_at=CurrentTimestamp(), **changes)
    row.refresh_from_db()
    return row


def _set_status(auth, model, row, status, expected_version, entity_type):
    _check_version(row, expected_version)
    if status == row.status:
        raise ConfigurationConflict("no_change")
    if status not in _STATUS_TRANSITIONS[row.status]:
        raise ConfigurationConflict("invalid_transition")
    before = row.status
    _bump(model, row, status=status)
    audit(auth, f"academic.{entity_type}.status", entity_type, row.pk, {"status": before, "version": expected_version},
          {"status": status, "version": row.version})
    return row


def _delete(auth, model, row, expected_version, entity_type, snapshot, references):
    """Hard-delete a never-referenced definition (audit keeps the snapshot); otherwise ``in_use``."""
    _check_version(row, expected_version)
    if any(references.values()):
        raise ConfigurationConflict("in_use")
    pk = row.pk
    row.delete(using=DB)  # PROTECT foreign keys are the database backstop
    audit(auth, f"academic.{entity_type}.delete", entity_type, pk, snapshot, None)
    return pk


def _ref_counts(**querysets):
    return {name: qs.count() for name, qs in querysets.items()}


# ---- Courses (academic.courses.manage) --------------------------------------------------------

def course_references(course):
    from .models import EnrollmentEvidence, SemesterOnboarding, SemesterParticipation
    return _ref_counts(
        curricula=CurriculumVersion.objects.using(DB).filter(course=course),
        sections=Section.objects.using(DB).filter(course=course),
        offerings=SubjectOffering.objects.using(DB).filter(section__course=course),
        onboardings=SemesterOnboarding.objects.using(DB).filter(course=course),
        participations=SemesterParticipation.objects.using(DB).filter(course=course),
        evidence=EnrollmentEvidence.objects.using(DB).filter(course=course))


def course_in_use(course):
    return (CurriculumVersion.objects.using(DB).filter(course=course).exclude(status=CurriculumStatus.DRAFT).exists()
            or SubjectOffering.objects.using(DB).filter(section__course=course).exists())


def course_payload(course):
    references = course_references(course)
    return {"course_id": course.pk, "code": course.code, "name": course.name, "status": course.status,
            "version": course.version, "in_use": course_in_use(course),
            "references": {k: references[k] for k in ("curricula", "sections", "offerings")},
            "can_delete": not any(references.values()),
            "created_at": _iso(course.created_at), "updated_at": _iso(course.updated_at)}


def list_courses(*, actor, q=None, status=None, page=1):
    authorize_read(actor, "courses")
    q, page = parse_search(q), parse_page(page)
    qs = Course.objects.using(DB).order_by("code", "course_id")
    if status is not None:
        qs = qs.filter(status=parse_status(status))
    if q:
        qs = qs.filter(Q(code__icontains=q) | Q(name__icontains=q))
    return _listing(qs, page, course_payload)


def create_course(*, actor, code, name):
    code, name = normalize_code(code, "code"), clean_text(name, "name", 150)

    def apply(auth):
        if Course.objects.using(DB).filter(code=code).exists():
            raise ConfigurationConflict("code_exists")
        course = Course.objects.using(DB).create(code=code, name=name, created_by=auth.account)
        audit(auth, "academic.course.create", "course", course.pk, None, {"code": code, "name": name})
        return course.pk
    return course_payload(Course.objects.using(DB).get(pk=write(actor, "courses", apply)))


def update_course(*, actor, course_id, code, name, expected_version):
    course_id, expected_version = parse_id(course_id, "course_id"), parse_version(expected_version)
    code, name = normalize_code(code, "code"), clean_text(name, "name", 150)

    def apply(auth):
        course = _locked(Course, course_id)
        _check_version(course, expected_version)
        if (course.code, course.name) == (code, name):
            raise ConfigurationConflict("no_change")
        if code != course.code:
            if course_in_use(course):
                raise ConfigurationConflict("in_use")  # historical records keep their course code
            if Course.objects.using(DB).filter(code=code).exclude(pk=course.pk).exists():
                raise ConfigurationConflict("code_exists")
        before = {"code": course.code, "name": course.name, "version": course.version}
        _bump(Course, course, code=code, name=name)
        audit(auth, "academic.course.update", "course", course.pk, before,
              {"code": code, "name": name, "version": course.version})
        return course.pk
    return course_payload(Course.objects.using(DB).get(pk=write(actor, "courses", apply)))


def set_course_status(*, actor, course_id, status, expected_version):
    course_id, status, expected_version = parse_id(course_id, "course_id"), parse_status(status), parse_version(expected_version)

    def apply(auth):
        return _set_status(auth, Course, _locked(Course, course_id), status, expected_version, "course").pk
    return course_payload(Course.objects.using(DB).get(pk=write(actor, "courses", apply)))


def delete_course(*, actor, course_id, expected_version):
    course_id, expected_version = parse_id(course_id, "course_id"), parse_version(expected_version)

    def apply(auth):
        course = _locked(Course, course_id)
        return _delete(auth, Course, course, expected_version, "course", {"code": course.code, "name": course.name},
                       course_references(course))
    return {"deleted": True, "course_id": write(actor, "courses", apply)}


# ---- Subjects (clearance.subjects.manage) -----------------------------------------------------

def subject_references(subject):
    from apps.clearance.models import ClearanceRequirement
    from .models import EnrollmentEvidenceSubject, ParticipationSubject, SemesterOnboardingSubject
    return _ref_counts(
        curriculum_entries=CurriculumSubject.objects.using(DB).filter(subject=subject),
        offerings=SubjectOffering.objects.using(DB).filter(subject=subject),
        evidence=EnrollmentEvidenceSubject.objects.using(DB).filter(subject=subject),
        onboarding=SemesterOnboardingSubject.objects.using(DB).filter(subject=subject),
        participations=ParticipationSubject.objects.using(DB).filter(subject=subject),
        requirements=ClearanceRequirement.objects.using(DB).filter(subject=subject))


def subject_in_use(subject):
    return (CurriculumSubject.objects.using(DB).filter(subject=subject).exists()
            or SubjectOffering.objects.using(DB).filter(subject=subject).exists())


def subject_ref(subject):
    return {"subject_id": subject.pk, "code": subject.code, "title": subject.title,
            "units": _units(subject.units), "status": subject.status}


def subject_payload(subject):
    references = subject_references(subject)
    return {**subject_ref(subject), "version": subject.version,
            "in_use": references["curriculum_entries"] > 0 or references["offerings"] > 0,
            "references": {k: references[k] for k in ("curriculum_entries", "offerings")},
            "can_delete": not any(references.values()),
            "created_at": _iso(subject.created_at), "updated_at": _iso(subject.updated_at)}


def list_subjects(*, actor, q=None, status=None, page=1):
    authorize_read(actor, "subjects")
    q, page = parse_search(q), parse_page(page)
    qs = Subject.objects.using(DB).order_by("code", "subject_id")
    if status is not None:
        qs = qs.filter(status=parse_status(status))
    if q:
        qs = qs.filter(Q(code__icontains=q) | Q(title__icontains=q))
    return _listing(qs, page, subject_payload)


def create_subject(*, actor, code, title, units=None):
    """A reusable Subject: code, title / description and optional units only (no MIS code since MT-05)."""
    code, title = normalize_code(code, "code"), clean_text(title, "title", 200)
    units = parse_units(units)

    def apply(auth):
        if Subject.objects.using(DB).filter(code=code).exists():
            raise ConfigurationConflict("code_exists")
        subject = Subject.objects.using(DB).create(code=code, title=title, units=units, created_by=auth.account)
        audit(auth, "academic.subject.create", "subject", subject.pk, None,
              {"code": code, "title": title, "units": _units(units)})
        return subject.pk
    return subject_payload(Subject.objects.using(DB).get(pk=write(actor, "subjects", apply)))


def update_subject(*, actor, subject_id, expected_version, code=UNSET, title=UNSET, units=UNSET):
    """Partial update: an omitted field keeps its stored value; ``units=None`` clears the units.

    A Subject has no MIS code (MT-05): the code of each class is kept on the class record, so editing a
    Subject never changes a class or its history. A referenced Subject's definition stays protected
    (``in_use``); the conditional UPDATE on the version refuses a concurrent change (``stale_version``).
    """
    subject_id, expected_version = parse_id(subject_id, "subject_id"), parse_version(expected_version)
    given = {"code": UNSET if code is UNSET else normalize_code(code, "code"),
             "title": UNSET if title is UNSET else clean_text(title, "title", 200),
             "units": UNSET if units is UNSET else parse_units(units)}

    def apply(auth):
        subject = _locked(Subject, subject_id)
        _check_version(subject, expected_version)
        current = {"code": subject.code, "title": subject.title, "units": subject.units}
        final = {field: current[field] if value is UNSET else value for field, value in given.items()}
        if final == current:
            raise ConfigurationConflict("no_change")
        if subject_in_use(subject):
            raise ConfigurationConflict("in_use")
        if final["code"] != subject.code and Subject.objects.using(DB).filter(code=final["code"]).exclude(
                pk=subject.pk).exists():
            raise ConfigurationConflict("code_exists")
        before = {**current, "units": _units(current["units"]), "version": subject.version}
        changed = Subject.objects.using(DB).filter(pk=subject.pk, version=subject.version).update(
            version=subject.version + 1, updated_at=CurrentTimestamp(), **final)
        if changed != 1:
            raise ConfigurationConflict("stale_version")
        subject.refresh_from_db()
        audit(auth, "academic.subject.update", "subject", subject.pk, before,
              {**final, "units": _units(final["units"]), "version": subject.version})
        return subject.pk
    return subject_payload(Subject.objects.using(DB).get(pk=write(actor, "subjects", apply)))


def set_subject_status(*, actor, subject_id, status, expected_version):
    subject_id, status, expected_version = parse_id(subject_id, "subject_id"), parse_status(status), parse_version(expected_version)

    def apply(auth):
        return _set_status(auth, Subject, _locked(Subject, subject_id), status, expected_version, "subject").pk
    return subject_payload(Subject.objects.using(DB).get(pk=write(actor, "subjects", apply)))


def delete_subject(*, actor, subject_id, expected_version):
    subject_id, expected_version = parse_id(subject_id, "subject_id"), parse_version(expected_version)

    def apply(auth):
        subject = _locked(Subject, subject_id)
        return _delete(auth, Subject, subject, expected_version, "subject",
                       {"code": subject.code, "title": subject.title, "units": _units(subject.units)},
                       subject_references(subject))
    return {"deleted": True, "subject_id": write(actor, "subjects", apply)}


# ---- Sections (academic.sections.manage) ------------------------------------------------------

def section_ref(section):
    return {"section_id": section.pk, "name": section.display_name, "short_name": section.short_name,
            "year_level": section.year_level, "section_letter": section.section_letter,
            "course_id": section.course_id, "course_code": section.course.code}


def section_references(section):
    from .models import SemesterOnboarding, SemesterParticipation
    return _ref_counts(offerings=SubjectOffering.objects.using(DB).filter(section=section),
                       onboardings=SemesterOnboarding.objects.using(DB).filter(section=section),
                       participations=SemesterParticipation.objects.using(DB).filter(section=section))


def section_payload(section):
    from .teaching import instructor_ref

    references = section_references(section)
    return {**section_ref(section), "course": {"course_id": section.course_id, "code": section.course.code,
                                               "name": section.course.name},
            "adviser": instructor_ref(section.adviser) if section.adviser_id is not None else None,
            "legacy_name": section.legacy_name, "status": section.status, "version": section.version,
            "in_use": any(references.values()), "references": references, "can_delete": not any(references.values()),
            "created_at": _iso(section.created_at), "updated_at": _iso(section.updated_at)}


_SECTION_QUERY = re.compile(r"(?P<code>[A-Z0-9./]*?)-?(?P<year>[1-6])(?P<letter>[A-D])?")


def _section_search(qs, q):
    """'BSIT - 1A', 'BSIT 1', '1A' or a course code/name fragment."""
    compact = re.sub(r"\s+", "", q).upper()
    match = _SECTION_QUERY.fullmatch(compact)
    if match:
        if match.group("code"):
            qs = qs.filter(course__code__istartswith=match.group("code"))
        qs = qs.filter(year_level=int(match.group("year")))
        return qs.filter(section_letter=match.group("letter")) if match.group("letter") else qs
    return qs.filter(Q(course__code__icontains=q) | Q(course__name__icontains=q))


def _sections_qs():
    return Section.objects.using(DB).select_related("course", "adviser__profile")


def list_sections(*, actor, q=None, course_id=None, year_level=None, status=None, page=1):
    authorize_read(actor, "sections")
    q, page = parse_search(q), parse_page(page)
    qs = _sections_qs().order_by("course__code", "year_level", "section_letter", "section_id")
    if course_id is not None:
        qs = qs.filter(course_id=parse_id(course_id, "course_id"))
    if year_level is not None:
        qs = qs.filter(year_level=parse_year_level(year_level))
    if status is not None:
        qs = qs.filter(status=parse_status(status))
    if q:
        qs = _section_search(qs, q)
    return _listing(qs, page, section_payload)


def _section_snapshot(section):
    return {"course_id": section.course_id, "year_level": section.year_level, "section_letter": section.section_letter,
            "adviser_account_id": section.adviser_id}


def _validate_adviser(adviser_id):
    from .teaching import lock_eligible_instructor

    if adviser_id is not None:
        try:
            lock_eligible_instructor(adviser_id)
        except (services.AcademicPeriodNotFound, ConfigurationConflict):
            _invalid("adviser_account_id")


def create_section(*, actor, course_id, year_level, section_letter, adviser_account_id=None):
    course_id, year_level = parse_id(course_id, "course_id"), parse_year_level(year_level)
    letter = parse_letter(section_letter)
    if adviser_account_id is not None:
        adviser_account_id = parse_id(adviser_account_id, "adviser_account_id")

    def apply(auth):
        course = Course.objects.using(DB).select_for_update().filter(pk=course_id).first()
        if course is None:
            raise services.AcademicPeriodNotFound()
        if course.status != DefinitionStatus.ACTIVE:
            raise ConfigurationConflict("not_available")
        if Section.objects.using(DB).filter(course=course, year_level=year_level, section_letter=letter).exists():
            raise ConfigurationConflict("section_exists")
        _validate_adviser(adviser_account_id)
        section = Section.objects.using(DB).create(course=course, year_level=year_level, section_letter=letter,
                                                   adviser_id=adviser_account_id, created_by=auth.account)
        audit(auth, "academic.section.create", "section", section.pk, None, _section_snapshot(section))
        return section.pk
    return section_payload(_sections_qs().get(pk=write(actor, "sections", apply)))


def update_section(*, actor, section_id, year_level, section_letter, expected_version, adviser_account_id=UNSET):
    section_id, expected_version = parse_id(section_id, "section_id"), parse_version(expected_version)
    year_level, letter = parse_year_level(year_level), parse_letter(section_letter)
    if adviser_account_id is not UNSET and adviser_account_id is not None:
        adviser_account_id = parse_id(adviser_account_id, "adviser_account_id")

    def apply(auth):
        section = _locked(Section, section_id)
        _check_version(section, expected_version)
        identity_changed = (section.year_level, section.section_letter) != (year_level, letter)
        adviser_changed = adviser_account_id is not UNSET and adviser_account_id != section.adviser_id
        if not identity_changed and not adviser_changed:
            raise ConfigurationConflict("no_change")
        if identity_changed:
            if any(section_references(section).values()):
                raise ConfigurationConflict("in_use")  # preserves the section identity used by offerings and students
            if Section.objects.using(DB).filter(course_id=section.course_id, year_level=year_level,
                                                section_letter=letter).exclude(pk=section.pk).exists():
                raise ConfigurationConflict("section_exists")
        changes = {"year_level": year_level, "section_letter": letter}
        if adviser_changed:
            _validate_adviser(adviser_account_id)
            changes["adviser_id"] = adviser_account_id
        before = {**_section_snapshot(section), "version": section.version}
        previous_adviser_id = section.adviser_id
        _bump(Section, section, **changes)
        audit(auth, "academic.section.update", "section", section.pk, before,
              {**_section_snapshot(section), "version": section.version})
        if adviser_changed:
            # Business rule 19: the section's unfinished Class Adviser requirements follow the new adviser (audited).
            from apps.clearance.services import transfer_class_adviser_requirements
            transfer_class_adviser_requirements(section_id=section.pk, previous_adviser_id=previous_adviser_id,
                                                new_adviser_id=section.adviser_id, changed_by_id=auth.account.pk,
                                                changed_role_id=auth.acting_role_id)
        return section.pk
    return section_payload(_sections_qs().get(pk=write(actor, "sections", apply)))


def set_section_status(*, actor, section_id, status, expected_version):
    section_id, status, expected_version = parse_id(section_id, "section_id"), parse_status(status), parse_version(expected_version)

    def apply(auth):
        return _set_status(auth, Section, _locked(Section, section_id), status, expected_version, "section").pk
    return section_payload(_sections_qs().get(pk=write(actor, "sections", apply)))


def delete_section(*, actor, section_id, expected_version):
    section_id, expected_version = parse_id(section_id, "section_id"), parse_version(expected_version)

    def apply(auth):
        section = _locked(Section, section_id)
        return _delete(auth, Section, section, expected_version, "section", _section_snapshot(section),
                       section_references(section))
    return {"deleted": True, "section_id": write(actor, "sections", apply)}


# ---- Curricula (academic.courses.manage; curriculum write switch) ------------------------------

def entry_payload(entry):
    return {"curriculum_subject_id": entry.pk, "year_level": entry.year_level, "term": term_key(entry.term),
            "subject": subject_ref(entry.subject)}


def _plan_counts(curriculum):
    rows = (CurriculumSubject.objects.using(DB).filter(curriculum=curriculum).values("year_level", "term")
            .annotate(n=Count("pk")).order_by("year_level", "term"))
    plans = {}
    for row in rows:
        plan = plans.setdefault(row["year_level"], {"year_level": row["year_level"], "first_count": 0, "second_count": 0})
        plan["first_count" if row["term"] == SemesterTerm.FIRST else "second_count"] = row["n"]
    return list(plans.values())


def applies_to(curriculum, year_level):
    if curriculum.year_level is not None:
        return curriculum.year_level == year_level
    return CurriculumSubject.objects.using(DB).filter(curriculum=curriculum, year_level=year_level).exists()


def curriculum_payload(curriculum, entries=False):
    offerings = SubjectOffering.objects.using(DB).filter(curriculum_subject__curriculum=curriculum).count()
    plans = _plan_counts(curriculum)
    years = [curriculum.year_level] if curriculum.year_level is not None else [p["year_level"] for p in plans]
    sections = (Section.objects.using(DB).select_related("course")
                .filter(course_id=curriculum.course_id, year_level__in=years).order_by("year_level", "section_letter"))
    plan = next((p for p in plans if p["year_level"] == curriculum.year_level), None)
    legacy = curriculum.year_level is None
    payload = {"curriculum_id": curriculum.pk,
               "course": {"course_id": curriculum.course_id, "code": curriculum.course.code,
                          "name": curriculum.course.name},
               "year_level": curriculum.year_level, "label": curriculum.label,
               "effective_start_year": curriculum.effective_start_year, "status": curriculum.status,
               "version": curriculum.version, "legacy_course_wide": legacy, "plans": plans,
               "first_count": plan["first_count"] if plan else 0, "second_count": plan["second_count"] if plan else 0,
               "entry_count": sum(p["first_count"] + p["second_count"] for p in plans),
               "applicable_sections": [{"section_id": s.pk, "name": s.display_name, "status": s.status} for s in sections],
               "offering_count": offerings,
               "can_edit": not legacy and offerings == 0 and curriculum.status != CurriculumStatus.SUPERSEDED,
               "can_delete": offerings == 0,
               "can_retire": curriculum.status == CurriculumStatus.PUBLISHED,
               "can_publish": curriculum.status == CurriculumStatus.DRAFT,
               "published_at": _iso(curriculum.published_at), "superseded_at": _iso(curriculum.superseded_at),
               "created_at": _iso(curriculum.created_at), "updated_at": _iso(curriculum.updated_at)}
    if entries:
        rows = (CurriculumSubject.objects.using(DB).filter(curriculum=curriculum).select_related("subject")
                .order_by("year_level", "term", "subject__code"))
        payload["entries"] = [entry_payload(e) for e in rows]
    return payload


def _load_curriculum(pk):
    return CurriculumVersion.objects.using(DB).select_related("course").get(pk=pk)


def list_curricula(*, actor, q=None, course_id=None, year_level=None, status=None, page=1):
    authorize_read(actor, "curricula")
    q, page = parse_search(q), parse_page(page)
    qs = CurriculumVersion.objects.using(DB).select_related("course").order_by(
        "course__code", F("year_level").asc(nulls_last=True), "label", "-curriculum_id")
    if course_id is not None:
        qs = qs.filter(course_id=parse_id(course_id, "course_id"))
    if year_level is not None:
        level = parse_year_level(year_level)
        qs = qs.filter(Q(year_level=level) | Q(year_level__isnull=True, entries__year_level=level)).distinct()
    if status is not None:
        if type(status) is not str or status not in CurriculumStatus.values:
            _invalid("status")
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(Q(label__icontains=q) | Q(course__code__icontains=q))
    return _listing(qs, page, curriculum_payload, features=feature_flags())


def get_curriculum(*, actor, curriculum_id):
    authorize_read(actor, "curricula")
    curriculum = CurriculumVersion.objects.using(DB).select_related("course").filter(
        pk=parse_id(curriculum_id, "curriculum_id")).first()
    if curriculum is None:
        raise services.AcademicPeriodNotFound()
    return {**curriculum_payload(curriculum, entries=True), "features": feature_flags()}




def _plan_subjects(first_ids, second_ids):
    """AC-R02: a curriculum plan needs at least one subject in EACH semester (creation and edits)."""
    first = parse_id_list(first_ids, "first_term_subject_ids", MAX_PLAN_SUBJECTS)
    second = parse_id_list(second_ids, "second_term_subject_ids", MAX_PLAN_SUBJECTS)
    missing = {name: "required" for name, ids in (("first_term_subject_ids", first),
                                                   ("second_term_subject_ids", second)) if not ids}
    if missing:
        raise services.AcademicPeriodInvalid(missing)
    return first, second


def _locked_active_subjects(ids):
    subjects = {s.pk: s for s in Subject.objects.using(DB).select_for_update().filter(pk__in=ids).order_by("subject_id")}
    missing = [i for i in ids if i not in subjects]
    if missing:
        raise services.AcademicPeriodNotFound()
    inactive = [s.code for s in subjects.values() if s.status != DefinitionStatus.ACTIVE]
    if inactive:
        raise ConfigurationConflict("not_available", inactive)
    return subjects


def _label_taken(course_id, year_level, label, exclude=None):
    qs = CurriculumVersion.objects.using(DB).filter(course_id=course_id, label__iexact=label).filter(
        Q(year_level=year_level) | Q(year_level__isnull=True))
    return qs.exclude(pk=exclude).exists() if exclude else qs.exists()


def _write_plan(curriculum, year_level, first, second):
    for term, ids in ((SemesterTerm.FIRST, first), (SemesterTerm.SECOND, second)):
        for subject_id in ids:
            CurriculumSubject.objects.using(DB).create(curriculum=curriculum, subject_id=subject_id,
                                                       year_level=year_level, term=term)


def create_curriculum(*, actor, section_id, label, first_term_subject_ids, second_term_subject_ids):
    """Direct creation: the version and every selected subject commit together, Published (usable
    immediately). The section only identifies the course and year level; every section of that
    course and year level reuses the version."""
    section_id, label = parse_id(section_id, "section_id"), clean_text(label, "label", 40)
    first, second = _plan_subjects(first_term_subject_ids, second_term_subject_ids)

    def apply(auth):
        section = Section.objects.using(DB).select_related("course").filter(pk=section_id).first()
        if section is None:
            raise services.AcademicPeriodNotFound()
        course = Course.objects.using(DB).select_for_update().get(pk=section.course_id)
        if course.status != DefinitionStatus.ACTIVE or section.status != DefinitionStatus.ACTIVE:
            raise ConfigurationConflict("not_available")
        if _label_taken(course.pk, section.year_level, label):
            raise ConfigurationConflict("label_exists")
        _locked_active_subjects(first + second)
        curriculum = CurriculumVersion.objects.using(DB).create(
            course=course, year_level=section.year_level, label=label, status=CurriculumStatus.PUBLISHED,
            published_at=CurrentTimestamp(), created_by=auth.account)
        _write_plan(curriculum, section.year_level, first, second)
        audit(auth, "academic.curriculum.create", "curriculum", curriculum.pk, None,
              {"course_id": course.pk, "year_level": section.year_level, "label": label, "status": "Published",
               "from_section_id": section.pk, "first_term_subject_ids": first, "second_term_subject_ids": second})
        return curriculum.pk
    return curriculum_payload(_load_curriculum(write(actor, "curricula", apply)), entries=True)


def update_curriculum(*, actor, curriculum_id, label, first_term_subject_ids, second_term_subject_ids,
                      expected_version):
    """Replace an UNREFERENCED year-level version's label and plan atomically. A version used by any
    offering is protected (``in_use``): create a replacement version instead."""
    curriculum_id, expected_version = parse_id(curriculum_id, "curriculum_id"), parse_version(expected_version)
    label = clean_text(label, "label", 40)
    first, second = _plan_subjects(first_term_subject_ids, second_term_subject_ids)

    def apply(auth):
        curriculum = _locked(CurriculumVersion, curriculum_id)
        _check_version(curriculum, expected_version)
        if curriculum.year_level is None:
            raise ConfigurationConflict("legacy_curriculum")
        if curriculum.status == CurriculumStatus.SUPERSEDED:
            raise ConfigurationConflict("invalid_transition")
        if SubjectOffering.objects.using(DB).filter(curriculum_subject__curriculum=curriculum).exists():
            raise ConfigurationConflict("in_use")
        entries = CurriculumSubject.objects.using(DB).filter(curriculum=curriculum)
        before_first = sorted(entries.filter(term=SemesterTerm.FIRST).values_list("subject_id", flat=True))
        before_second = sorted(entries.filter(term=SemesterTerm.SECOND).values_list("subject_id", flat=True))
        if (curriculum.label, before_first, before_second) == (label, sorted(first), sorted(second)):
            raise ConfigurationConflict("no_change")
        if _label_taken(curriculum.course_id, curriculum.year_level, label, exclude=curriculum.pk):
            raise ConfigurationConflict("label_exists")
        _locked_active_subjects(first + second)
        entries.delete()  # unreferenced plan rows only (offerings PROTECT referenced ones)
        _write_plan(curriculum, curriculum.year_level, first, second)
        before = {"label": curriculum.label, "first_term_subject_ids": before_first,
                  "second_term_subject_ids": before_second, "version": curriculum.version}
        _bump(CurriculumVersion, curriculum, label=label)
        audit(auth, "academic.curriculum.update", "curriculum", curriculum.pk, before,
              {"label": label, "first_term_subject_ids": first, "second_term_subject_ids": second,
               "version": curriculum.version})
        return curriculum.pk
    return curriculum_payload(_load_curriculum(write(actor, "curricula", apply)), entries=True)


def _confirm(confirmed):
    if confirmed is not True:
        _invalid("confirmed", "required")


def publish_curriculum(*, actor, curriculum_id, expected_version, confirmed):
    """Compatibility path for a pre-0005 Draft version (new versions are created Published)."""
    curriculum_id, expected_version = parse_id(curriculum_id, "curriculum_id"), parse_version(expected_version)
    _confirm(confirmed)

    def apply(auth):
        curriculum = _locked(CurriculumVersion, curriculum_id)
        _check_version(curriculum, expected_version)
        if curriculum.status != CurriculumStatus.DRAFT:
            raise ConfigurationConflict("not_draft")
        course = Course.objects.using(DB).select_for_update().get(pk=curriculum.course_id)
        if course.status != DefinitionStatus.ACTIVE:
            raise ConfigurationConflict("not_available")
        entries = CurriculumSubject.objects.using(DB).filter(curriculum=curriculum)
        if not entries.exists():
            raise ConfigurationConflict("curriculum_empty")
        if entries.exclude(subject__status=DefinitionStatus.ACTIVE).exists():
            raise ConfigurationConflict("not_available")
        _bump(CurriculumVersion, curriculum, status=CurriculumStatus.PUBLISHED, published_at=CurrentTimestamp())
        audit(auth, "academic.curriculum.publish", "curriculum", curriculum.pk,
              {"status": "Draft", "version": expected_version},
              {"status": "Published", "version": curriculum.version, "entry_count": entries.count()})
        return curriculum.pk
    return curriculum_payload(_load_curriculum(write(actor, "curricula", apply)), entries=True)


def retire_curriculum(*, actor, curriculum_id, expected_version, confirmed):
    """Published -> Superseded: preserved for history; no new offerings. Existing offerings stay."""
    curriculum_id, expected_version = parse_id(curriculum_id, "curriculum_id"), parse_version(expected_version)
    _confirm(confirmed)

    def apply(auth):
        curriculum = _locked(CurriculumVersion, curriculum_id)
        _check_version(curriculum, expected_version)
        if curriculum.status != CurriculumStatus.PUBLISHED:
            raise ConfigurationConflict("not_published")
        _bump(CurriculumVersion, curriculum, status=CurriculumStatus.SUPERSEDED, superseded_at=CurrentTimestamp())
        audit(auth, "academic.curriculum.supersede", "curriculum", curriculum.pk,
              {"status": "Published", "version": expected_version},
              {"status": "Superseded", "version": curriculum.version})
        return curriculum.pk
    return curriculum_payload(_load_curriculum(write(actor, "curricula", apply)), entries=True)


supersede_curriculum = retire_curriculum  # compatibility name


def delete_curriculum(*, actor, curriculum_id, expected_version):
    """Delete a version that no offering ever used (any status); its audit history is kept."""
    curriculum_id, expected_version = parse_id(curriculum_id, "curriculum_id"), parse_version(expected_version)

    def apply(auth):
        curriculum = _locked(CurriculumVersion, curriculum_id)
        _check_version(curriculum, expected_version)
        if SubjectOffering.objects.using(DB).filter(curriculum_subject__curriculum=curriculum).exists():
            raise ConfigurationConflict("in_use")
        entries = CurriculumSubject.objects.using(DB).filter(curriculum=curriculum)
        snapshot = {"course_id": curriculum.course_id, "year_level": curriculum.year_level, "label": curriculum.label,
                    "status": curriculum.status, "subject_ids": list(entries.values_list("subject_id", flat=True))[:100],
                    "version": curriculum.version}
        entries.delete()
        curriculum.delete(using=DB)
        audit(auth, "academic.curriculum.delete", "curriculum", curriculum_id, snapshot, None)
        return curriculum_id
    return {"deleted": True, "curriculum_id": write(actor, "curricula", apply)}


delete_draft_curriculum = delete_curriculum  # compatibility name


# ---- Internal class records (read side; academic.periods.manage) -------------------------------

# Semesters whose class records and instructor assignments may still change. AC-V04: a Deactivated
# semester is a reversible pause, so its configuration can be repaired before reactivation.
OPEN_FOR_OFFERINGS = (SemesterStatus.DRAFT, SemesterStatus.ACTIVE, SemesterStatus.DEACTIVATED)
OPEN_FOR_ASSIGNMENTS = OPEN_FOR_OFFERINGS
ASSIGNMENT_FILTERS = ("assigned", "unassigned")


def semester_ref(semester):
    return {"semester_id": semester.pk, "term": term_key(semester.term), "label": semester.label,
            "status": semester.status, "school_year_id": semester.school_year_id,
            "school_year_label": semester.school_year.label}


def list_semesters(*, actor):
    """Lookup for offerings and assignments: newest school years first (bounded)."""
    authorize_read(actor, "offerings")
    rows = (Semester.objects.using(DB).select_related("school_year")
            .order_by("-school_year__start_year", "term")[:40])
    return {"results": [semester_ref(s) for s in rows], "features": feature_flags()}


def valid_offerings(semester_id):
    """Offerings that are valid for THIS semester: every relationship re-validated (activation evidence)."""
    return (SubjectOffering.objects.using(DB)
            .filter(semester_id=semester_id, semester__term=F("curriculum_subject__term"),
                    subject_id=F("curriculum_subject__subject_id"),
                    section__course_id=F("curriculum_subject__curriculum__course_id"),
                    section__year_level=F("curriculum_subject__year_level"),
                    curriculum_subject__curriculum__status__in=(CurriculumStatus.PUBLISHED, CurriculumStatus.SUPERSEDED),
                    subject__status=DefinitionStatus.ACTIVE, section__status=DefinitionStatus.ACTIVE))


def offering_mis_code(offering):
    """The MIS code of a class: the class record's own code (MT-05), never the reusable Subject's."""
    return offering.mis_code


def onboarding_ready_offerings(semester_id):
    """Valid offerings whose own MIS code is in the supported format."""
    # Use a case-sensitive text collation for format validation. Identity comparisons still use
    # the field collation. ICU's \A and \z anchor to the entire value, including trailing newlines.
    return (valid_offerings(semester_id)
            .alias(mis_code_format=Collate("mis_code", "utf8mb4_bin"))
            .filter(mis_code_format__regex=rf"\A{_MIS.pattern}\z"))


def offering_student_referenced(offering_id):
    """True once any Student record references the class: an Enrollment Verification selection, a finalized
    enrollment subject or a clearance requirement. Its MIS code is then fixed for good (MT-05)."""
    from apps.clearance.models import ClearanceRequirement
    from .models import ParticipationSubject, SemesterOnboardingSubject
    return (SemesterOnboardingSubject.objects.using(DB).filter(offering_id=offering_id).exists()
            or ParticipationSubject.objects.using(DB).filter(offering_id=offering_id).exists()
            or ClearanceRequirement.objects.using(DB).filter(offering_id=offering_id).exists())


def offering_references(offering):
    from apps.clearance.models import ClearanceRequirement
    from .models import ParticipationSubject, SemesterOnboardingSubject, TeachingAssignment
    return _ref_counts(assignments=TeachingAssignment.objects.using(DB).filter(offering=offering),
                       onboardings=SemesterOnboardingSubject.objects.using(DB).filter(offering=offering),
                       participations=ParticipationSubject.objects.using(DB).filter(offering=offering),
                       requirements=ClearanceRequirement.objects.using(DB).filter(offering=offering))


def offering_payload(offering, assignment=UNSET, eligible=None):
    from apps.clearance.services import unresolved_requirement_count
    from . import teaching
    if assignment is UNSET:
        assignment = teaching.current_assignment(offering)
    current = teaching.assignment_payload(assignment, eligible) if assignment is not None else None
    status = "unassigned" if current is None else "assigned" if current["eligible"] else "ineligible"
    mis_code = offering_mis_code(offering)
    return {"offering_id": offering.pk, "mis_code": mis_code, "semester": semester_ref(offering.semester),
            "section": section_ref(offering.section), "subject": subject_ref(offering.subject),
            "curriculum": {"curriculum_id": offering.curriculum_subject.curriculum_id,
                           "label": offering.curriculum_subject.curriculum.label},
            "assignment": current, "assignment_status": status,
            # AC-R05: pending clearance requirements bound to this offering (a count, no Student data);
            # while non-zero the instructor cannot be revoked or replaced by someone else.
            "unresolved_requirements": unresolved_requirement_count(offering.pk),
            # WF-05.05 contract: a Student may confirm this offering only when this is true.
            "ready_for_confirmation": bool(valid_mis_code(mis_code) and current and current["eligible"]),
            "can_change_assignment": offering.semester.status in OPEN_FOR_ASSIGNMENTS,
            # MT-05: the class MIS code can be entered or corrected only while no Student record references it.
            "mis_code_editable": (offering.semester.status in OPEN_FOR_ASSIGNMENTS
                                  and not offering_student_referenced(offering.pk)),
            "created_at": _iso(offering.created_at)}


def _offerings_qs():
    return SubjectOffering.objects.using(DB).select_related(
        "semester__school_year", "section__course", "subject", "curriculum_subject__curriculum")


def _assignment_filter(qs, assignment):
    from .models import AssignmentStatus, TeachingAssignment
    active = TeachingAssignment.objects.using(DB).filter(status=AssignmentStatus.ACTIVE).values("offering_id")
    return qs.filter(pk__in=active) if assignment == "assigned" else qs.exclude(pk__in=active)


def list_offerings(*, actor, semester_id, section_id=None, q=None, assignment=None, page=1):
    authorize_read(actor, "offerings")
    semester_id, page = parse_id(semester_id, "semester_id"), parse_page(page)
    q, mis_match = offering_search_terms(q)
    if assignment is not None and assignment not in ASSIGNMENT_FILTERS:
        _invalid("assignment")
    semester = Semester.objects.using(DB).select_related("school_year").filter(pk=semester_id).first()
    if semester is None:
        raise services.AcademicPeriodNotFound()
    base = _offerings_qs().filter(semester=semester)
    if section_id is not None:
        base = base.filter(section_id=parse_id(section_id, "section_id"))
    if q:
        from .models import AssignmentStatus
        base = base.filter(mis_match | Q(subject__code__icontains=q) | Q(subject__title__icontains=q)
                           | Q(section__course__code__icontains=q)
                           | Q(pk__in=_teacher_matches(q, AssignmentStatus.ACTIVE)))
    counts = {"total": base.count(), "assigned": _assignment_filter(base, "assigned").count()}
    counts["unassigned"] = counts["total"] - counts["assigned"]
    qs = _assignment_filter(base, assignment) if assignment else base
    qs = qs.order_by("section__course__code", "section__year_level", "section__section_letter", "subject__code",
                     "offering_id")
    body = _listing(qs, page, offering_payload, semester=semester_ref(semester), counts=counts,
                    valid_offering_count=valid_offerings(semester.pk).count(), features=feature_flags())
    return body


def _teacher_matches(q, status):
    from .models import TeachingAssignment
    return (TeachingAssignment.objects.using(DB).filter(status=status)
            .filter(Q(instructor__school_id__icontains=q) | Q(instructor__profile__first_name__icontains=q)
                    | Q(instructor__profile__last_name__icontains=q)).values("offering_id"))


def get_offering(*, actor, offering_id):
    authorize_read(actor, "offerings")
    offering = _offerings_qs().filter(pk=parse_id(offering_id, "offering_id")).first()
    if offering is None:
        raise services.AcademicPeriodNotFound()
    return offering_payload(offering)


def _plan_entries(curriculum, section, semester):
    return (CurriculumSubject.objects.using(DB).select_related("subject", "curriculum")
            .filter(curriculum=curriculum, year_level=section.year_level, term=semester.term)
            .order_by("subject__code", "curriculum_subject_id"))


def resolve_curriculum(semester, section, *, lock=False):
    """The ONE curriculum version whose subjects a class section takes in a semester (AC-V05).

    A section's classes in one semester never mix versions: once any class exists, its version is the
    section's version for that semester (it must still be Published to receive new classes). Otherwise
    exactly one Published version of the section's course must apply to its year level. Refusals are
    fixed reasons: ``version_mixing``, ``not_published``, ``no_curriculum``, ``ambiguous_curriculum``.
    """
    used = set(SubjectOffering.objects.using(DB).filter(semester=semester, section=section)
               .values_list("curriculum_subject__curriculum_id", flat=True))
    qs = CurriculumVersion.objects.using(DB).select_related("course")
    if lock:
        qs = qs.select_for_update()
    if len(used) > 1:
        raise ConfigurationConflict("version_mixing")
    if used:
        curriculum = qs.get(pk=used.pop())
        if curriculum.status != CurriculumStatus.PUBLISHED:
            raise ConfigurationConflict("not_published")
        return curriculum
    applicable = [c for c in qs.filter(course_id=section.course_id, status=CurriculumStatus.PUBLISHED)
                  .order_by("curriculum_id") if applies_to(c, section.year_level)]
    if not applicable:
        raise ConfigurationConflict("no_curriculum")
    if len(applicable) > 1:
        raise ConfigurationConflict("ambiguous_curriculum")
    return applicable[0]


def configuration_history(*, actor, area_key, entity_type, entity_id):
    """Minimized audit history of one configuration record (fixed fields; no account identifiers)."""
    auth = authorize_read(actor, area_key)
    rows = (AcademicConfigurationAuditLog.objects.using(DB)
            .filter(entity_type=entity_type, entity_id=parse_id(entity_id, "entity_id"))
            .order_by("-academic_configuration_audit_log_id")
            .values("action", "actor_account_id", "old_value", "new_value", "reason", "created_at")[:50])
    return {"results": [{"event": r["action"], "occurred_at": _iso(r["created_at"]),
                         "actor": "You" if r["actor_account_id"] == auth.account.pk else "An administrator",
                         "before": r["old_value"], "after": r["new_value"]} for r in rows]}
