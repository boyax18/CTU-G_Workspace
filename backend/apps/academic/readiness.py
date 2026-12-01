"""AC-R06: academic readiness of one semester, per section (read-only presentation).

The summary separates three different questions so that one MIS-coded offering is never read as
"every section is ready":

* ``activation``: the unchanged global activation eligibility (services.activation_readiness; the
  WF-11.01 policy itself is not changed and gains no per-section requirement);
* ``fee``: the semester's approved organizational fee readiness (apps.finance.fees.fee_readiness);
* ``sections``: for every Active section of an Active course, the prescribed subjects of its curriculum
  version for the semester term compared with its class records, which Instructor Subject Assignments
  create (AC-V05): valid classes (every relationship re-validated AND a valid effective MIS code, the
  Subject's) and classes with a current ELIGIBLE instructor (counted per class, not per instructor).
  ``missing_offerings`` therefore means "prescribed subject not yet assigned to an instructor".

The Workspace does not record which sections run in a given semester. A section without any offering is
therefore reported ``not_configured`` and counted separately from ``incomplete``; it is never called
ready, and ``participation_recorded`` is False so the UI does not claim campus-wide readiness.
Rows are paginated in section order and counts cover the complete assessed population.
"""

from collections import defaultdict

from django.db import DEFAULT_DB_ALIAS

from . import configuration, services, teaching
from .models import (
    AssignmentStatus, CurriculumStatus, CurriculumSubject, CurriculumVersion, DefinitionStatus, Section, Semester,
    SemesterStatus, SubjectOffering, TeachingAssignment,
)

DB = DEFAULT_DB_ALIAS
READY, INCOMPLETE, NOT_CONFIGURED = "ready", "incomplete", "not_configured"
REASONS = ("no_curriculum", "ambiguous_curriculum", "no_offerings", "version_mixing", "curriculum_term_empty",
           "missing_offerings", "subject_unavailable", "mis_code_missing", "mis_code_invalid", "instructor_unassigned",
           "instructor_ineligible")
MAX_CODES = 20


def _published_by_course():
    by_course = {}
    for curriculum in (CurriculumVersion.objects.using(DB).filter(status=CurriculumStatus.PUBLISHED,
                                                                  course__status=DefinitionStatus.ACTIVE)
                       .order_by("label", "curriculum_id")):
        by_course.setdefault(curriculum.course_id, []).append(curriculum)
    return by_course


def _reason(reasons, key, code=None):
    entry = reasons.setdefault(key, [])
    if code is not None and code not in entry and len(entry) < MAX_CODES:
        entry.append(code)


def _section_row(section, offerings, published, plans, valid_ids, assignment_gaps):
    reasons, required, curriculum = {}, None, None
    if not offerings:
        applicable = [c for c in published.get(section.course_id, [])
                      if configuration.applies_to(c, section.year_level)]
        if not applicable:
            _reason(reasons, "no_curriculum")
        elif len(applicable) > 1:
            _reason(reasons, "ambiguous_curriculum")
        else:
            curriculum = applicable[0]
            required = len(plans.get((curriculum.pk, section.year_level), ()))
            _reason(reasons, "no_offerings")
            if required == 0:
                _reason(reasons, "curriculum_term_empty")
        return _payload(section, NOT_CONFIGURED, curriculum, required, 0, 0, reasons)

    versions = {o.curriculum_subject.curriculum_id for o in offerings}
    if len(versions) > 1:
        _reason(reasons, "version_mixing")
        return _payload(section, INCOMPLETE, None, None, 0, 0, reasons)
    curriculum = offerings[0].curriculum_subject.curriculum
    expected = plans.get((curriculum.pk, section.year_level), ())
    by_subject = {o.subject_id: o for o in offerings}
    valid = assigned = 0
    for entry in expected:
        offering = by_subject.pop(entry.subject_id, None)
        code = entry.subject.code
        if offering is None:
            _reason(reasons, "missing_offerings", code)
            continue
        if offering.pk not in valid_ids:
            _reason(reasons, "subject_unavailable", code)
            continue
        mis_code = configuration.offering_mis_code(offering)
        if not mis_code:
            _reason(reasons, "mis_code_missing", code)
            continue
        if not configuration.valid_mis_code(mis_code):
            _reason(reasons, "mis_code_invalid", code)
            continue
        valid += 1
        gap = assignment_gaps.get(offering.pk, "instructor_unassigned")
        if gap:
            _reason(reasons, gap, mis_code)
        else:
            assigned += 1
    for stray in by_subject.values():  # an offering outside the plan never counts
        _reason(reasons, "subject_unavailable", stray.subject.code)
    if not expected:
        _reason(reasons, "curriculum_term_empty")
    status = READY if not reasons else INCOMPLETE
    return _payload(section, status, curriculum, len(expected), valid, assigned, reasons)


def _payload(section, status, curriculum, required, valid, assigned, reasons):
    return {"section": configuration.section_ref(section), "status": status,
            "curriculum": {"curriculum_id": curriculum.pk, "label": curriculum.label} if curriculum else None,
            "required_subjects": required, "valid_offerings": valid, "assigned_offerings": assigned,
            "reasons": [{"reason": key, "subjects": reasons[key]} for key in REASONS if key in reasons]}


def academic_readiness(*, actor, semester_id, page=1):
    configuration.authorize_read(actor, "offerings")
    page = configuration.parse_id(page, "page")
    semester = (Semester.objects.using(DB).select_related("school_year")
                .filter(pk=configuration.parse_id(semester_id, "semester_id")).first())
    if semester is None:
        raise services.AcademicPeriodNotFound()
    active = Section.objects.using(DB).filter(status=DefinitionStatus.ACTIVE, course__status=DefinitionStatus.ACTIVE)
    sections = list(active.select_related("course").order_by("course__code", "year_level", "section_letter", "section_id"))
    published = _published_by_course()
    curricula = {c.pk for versions in published.values() for c in versions}
    scoped_offerings = SubjectOffering.objects.using(DB).filter(semester=semester, section__in=active)
    by_section = defaultdict(list)
    for offering in scoped_offerings.select_related("subject", "curriculum_subject__curriculum"):
        by_section[offering.section_id].append(offering)
        curricula.add(offering.curriculum_subject.curriculum_id)
    plans = defaultdict(list)
    entries = (CurriculumSubject.objects.using(DB).select_related("subject")
               .filter(curriculum_id__in=curricula, term=semester.term).order_by("subject__code", "pk"))
    for entry in entries:
        plans[entry.curriculum_id, entry.year_level].append(entry)
    valid_ids = set(configuration.valid_offerings(semester.pk).values_list("pk", flat=True))
    assignments = list(TeachingAssignment.objects.using(DB).filter(offering__in=scoped_offerings,
        status=AssignmentStatus.ACTIVE).values_list("offering_id", "instructor_id"))
    eligibility = {i: teaching.instructor_eligible(i) for i in {instructor_id for _, instructor_id in assignments}}
    assignment_gaps = {offering_id: None if eligibility[instructor_id] else "instructor_ineligible"
                       for offering_id, instructor_id in assignments}

    size, total = configuration.PAGE_SIZE, len(sections)
    page = min(page, max(1, (total + size - 1) // size))
    start, end = (page - 1) * size, page * size
    counts = {key: 0 for key in (READY, INCOMPLETE, NOT_CONFIGURED)}
    rows = []
    for index, section in enumerate(sections):
        row = _section_row(section, by_section.get(section.pk, ()), published, plans, valid_ids, assignment_gaps)
        counts[row["status"]] += 1
        if start <= index < end:
            rows.append(row)
    activation = services.activation_readiness(semester)
    fee = next((c for c in activation["checks"] if c["key"] == "approved_fee"), None)
    activatable = activation["available"] or semester.status == SemesterStatus.ACTIVE
    warnings = []
    if activatable and counts[INCOMPLETE]:
        warnings.append("incomplete_sections")
    if activatable and counts[NOT_CONFIGURED]:
        warnings.append("unconfigured_sections")
    return {"semester": configuration.semester_ref(semester),
            "activation": {"available": activation["available"], "missing": activation["missing"],
                           "status": semester.status},
            "fee": fee, "counts": {**counts, "total": total}, "sections": rows,
            "page": page, "page_size": size, "has_next": end < total,
            "participation_recorded": False, "warnings": warnings}
