"""AC-R06: academic readiness of one semester, per section (read-only presentation).

The summary separates three different questions so that one MIS-coded offering is never read as
"every section is ready":

* ``activation``: the unchanged global activation eligibility (services.activation_readiness; the
  WF-11.01 policy itself is not changed and gains no per-section requirement);
* ``fee``: the semester's approved organizational fee readiness (apps.finance.fees.fee_readiness);
* ``sections``: for every Active section of an Active course, the prescribed subjects of its curriculum
  version for the semester term compared with its actual offerings: valid offerings (every
  relationship re-validated AND an official MIS code) and offerings with a current ELIGIBLE instructor
  (counted per offering, not per instructor account).

The Workspace does not record which sections run in a given semester. A section without any offering is
therefore reported ``not_configured`` and counted separately from ``incomplete``; it is never called
ready, and ``participation_recorded`` is False so the UI does not claim campus-wide readiness.
Counts come only from stored records; nothing is estimated.
"""

from django.db import DEFAULT_DB_ALIAS

from . import configuration, services
from .models import (
    CurriculumStatus, CurriculumSubject, CurriculumVersion, DefinitionStatus, Section, Semester, SemesterStatus,
    SubjectOffering,
)

DB = DEFAULT_DB_ALIAS
READY, INCOMPLETE, NOT_CONFIGURED = "ready", "incomplete", "not_configured"
REASONS = ("no_curriculum", "ambiguous_curriculum", "no_offerings", "version_mixing", "curriculum_term_empty",
           "missing_offerings", "subject_unavailable", "mis_code_missing", "instructor_unassigned",
           "instructor_ineligible")
MAX_CODES = 20


def _published_by_course():
    by_course = {}
    for curriculum in (CurriculumVersion.objects.using(DB).filter(status=CurriculumStatus.PUBLISHED)
                       .order_by("label", "curriculum_id")):
        by_course.setdefault(curriculum.course_id, []).append(curriculum)
    return by_course


def _reason(reasons, key, code=None):
    entry = reasons.setdefault(key, [])
    if code is not None and code not in entry and len(entry) < MAX_CODES:
        entry.append(code)


def _section_row(semester, section, published, valid_ids):
    from .teaching import current_assignment, instructor_eligible
    offerings = list(SubjectOffering.objects.using(DB).select_related("subject", "curriculum_subject__curriculum")
                     .filter(semester=semester, section=section))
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
            required = CurriculumSubject.objects.using(DB).filter(
                curriculum=curriculum, year_level=section.year_level, term=semester.term).count()
            _reason(reasons, "no_offerings")
        return _payload(section, NOT_CONFIGURED, curriculum, required, 0, 0, reasons)

    versions = {o.curriculum_subject.curriculum_id for o in offerings}
    if len(versions) > 1:
        _reason(reasons, "version_mixing")
        return _payload(section, INCOMPLETE, None, None, 0, 0, reasons)
    curriculum = offerings[0].curriculum_subject.curriculum
    expected = list(CurriculumSubject.objects.using(DB).select_related("subject")
                    .filter(curriculum=curriculum, year_level=section.year_level, term=semester.term)
                    .order_by("subject__code"))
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
        if not offering.mis_code:
            _reason(reasons, "mis_code_missing", code)
            continue
        valid += 1
        assignment = current_assignment(offering)
        if assignment is None:
            _reason(reasons, "instructor_unassigned", offering.mis_code)
        elif not instructor_eligible(assignment.instructor_id):
            _reason(reasons, "instructor_ineligible", offering.mis_code)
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


def academic_readiness(*, actor, semester_id):
    configuration.authorize_read(actor, "offerings")
    semester = (Semester.objects.using(DB).select_related("school_year")
                .filter(pk=configuration.parse_id(semester_id, "semester_id")).first())
    if semester is None:
        raise services.AcademicPeriodNotFound()
    published = _published_by_course()
    valid_ids = set(configuration.valid_offerings(semester.pk).values_list("pk", flat=True))
    sections = (Section.objects.using(DB).select_related("course")
                .filter(status=DefinitionStatus.ACTIVE, course__status=DefinitionStatus.ACTIVE)
                .order_by("course__code", "year_level", "section_letter", "section_id"))
    rows = [_section_row(semester, section, published, valid_ids) for section in sections[:300]]
    counts = {key: sum(1 for r in rows if r["status"] == key) for key in (READY, INCOMPLETE, NOT_CONFIGURED)}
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
            "fee": fee, "counts": {**counts, "total": len(rows)}, "sections": rows,
            "participation_recorded": False, "warnings": warnings}
