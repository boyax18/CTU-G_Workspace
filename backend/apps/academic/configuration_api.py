"""Academic Configuration API under ``api/v1/academic/config/`` (all default-off).

Reuses the academic API conventions (session, explicit CSRF on POST, bounded duplicate-key-
refusing JSON, no-store, fixed error codes). Every view answers 503 unless
WORKSPACE_ACADEMIC_CONFIGURATION_ENABLED is exactly True; curriculum, offering and teaching
writes additionally answer 503 ``feature_disabled`` unless their own switch is on. Authorization is
decided only by apps.academic.configuration / teaching (exact code per area, HDAC, locked re-check).
Not a RegistrationReviewAPI subclass: the WF-02 release safeguard is unaffected.

Six mini-features share these routes: courses, subjects, sections, curricula, subject offerings and
instructor assignments (offerings and assignments read and write the SAME teaching-assignment rows).
"""

import re

from rest_framework import exceptions
from rest_framework.response import Response

from apps.accounts.session_auth import WorkspaceSessionAPI

from . import configuration as cfg
from . import readiness, services, teaching
from .api import AcademicPeriodAPI, AcademicPeriodsUnavailable, _AccountThrottle, _error

FIELD_MESSAGES = {
    "code": "Use 1 to 20 letters, digits, spaces, dots, hyphens or slashes.",
    "name": "Enter a name of up to 150 characters.",
    "title": "Enter a title or description of up to 200 characters.",
    "lecture_units": "Enter lecture units as a number from 0 to 30, or leave it empty.",
    "lab_units": "Enter laboratory units as a number from 0 to 30, or leave it empty.",
    "label": "Enter a version label of up to 40 characters.",
    "year_level": "Choose a year level from 1 to 6.",
    "section_letter": "Choose section A, B, C or D.",
    "term": "Choose the First or Second semester.",
    "status": "Choose a valid status.",
    "expected_version": "Reload and try again.",
    "expected_mis_code": "Reload and try again.",
    "confirmed": "Confirm the change to continue.",
    "reason_code": "Choose a reason.",
    "q": "Use up to 50 plain characters.",
    "page": "Invalid page.",
    "assignment": "Choose assigned or unassigned.",
    "mis_code": "Use 1 to 20 ASCII letters, digits or internal hyphens for the official MIS code.",
    "rows": "Review the generated offerings and try again.",
    "first_term_subject_ids": "Choose up to 30 different subjects.",
    "second_term_subject_ids": "Choose up to 30 different subjects.",
    "offering_ids": "Choose 1 to 30 different offerings.",
}
for _ref in ("course_id", "subject_id", "section_id", "semester_id", "curriculum_id", "curriculum_subject_id",
             "offering_id", "instructor_account_id", "expected_assignment_id"):
    FIELD_MESSAGES[_ref] = "Choose a valid item."
REQUIRED = {"name": "Enter a name.", "title": "Enter a title or description.", "label": "Enter a version label.",
            "confirmed": "Confirm the change to continue.", "mis_code": "Enter the official MIS code.",
            "first_term_subject_ids": "Choose at least one First semester subject.",
            "second_term_subject_ids": "Choose at least one Second semester subject."}
CODE_MESSAGES = {
    "exclusive": "Choose lecture units or laboratory units, not both.",
    "duplicate": "Each item can be chosen only once.",
    "duplicate_mis_code": "Each offering needs a different MIS code.",
    "precision": "Use at most one decimal place, for example 1.5.",
    "out_of_range": "Enter a value from 0 to 30.",
}
_ROW_FIELD = re.compile(r"rows\.(\d{1,2})\.mis_code")
CONFLICT_MESSAGES = {
    "code_exists": "This code is already used.",
    "label_exists": "This course and year level already have a curriculum with that version label.",
    "section_exists": "This section already exists for the course and year level.",
    "entry_exists": "This subject is already in the curriculum.",
    "offering_exists": "This subject is already offered to the section this semester.",
    "stale_version": "This record was changed by someone else. Reload and try again.",
    "in_use": "This record is already used, so it can only be retired, not changed or deleted.",
    "invalid_transition": "This status change is not allowed.",
    "not_available": "An inactive or retired definition cannot be used here.",
    "not_draft": "Only an unpublished curriculum can be published.",
    "not_published": "Only a published curriculum can be used for this.",
    "curriculum_empty": "Add at least one subject first.",
    "period_closed": "Closed and Archived semesters cannot be changed.",
    "period_not_draft": "Offerings can be cancelled only while the semester is Draft or Active.",
    "reference_mismatch": "The curriculum subject does not match the section's course, year level or the semester.",
    "offering_in_use": "This offering already has assignment or student history, so it cannot be changed this way.",
    "assignment_changed": "The instructor assignment changed. Reload and try again.",
    "no_change": "Nothing changed.",
    "instructor_ineligible": "This account is not an eligible Instructor.",
    "constraint_conflict": "The change conflicts with existing records. Reload and try again.",
    "mis_code_exists": "This MIS code is already used by another offering this semester.",
    "version_mixing": "This section already has offerings from a different curriculum version this semester.",
    "not_applicable": "This curriculum does not apply to the section's course and year level.",
    "already_assigned": "An offering already has an instructor. Use Reassign for that offering.",
    "cross_semester": "Every offering must belong to the selected semester.",
    "legacy_curriculum": "This earlier course-wide curriculum cannot be edited. Create a replacement version.",
    "incomplete_batch": "Every missing prescribed subject must be generated together. Reload the preview and enter a MIS code for each.",
    "unresolved_requirements": "Students' clearance requirements for this offering are still pending with the current instructor, so the assignment cannot change yet.",
}


class ConfigReadThrottle(_AccountThrottle):
    scope = "workspace_academic_config_read"
    rate = "120/min"


class ConfigWriteThrottle(_AccountThrottle):
    scope = "workspace_academic_config_write"
    rate = "60/min"


def field_message(name, code):
    if code == "required" and name in REQUIRED:
        return REQUIRED[name]
    return CODE_MESSAGES.get(code, FIELD_MESSAGES.get(name, FIELD_MESSAGES["mis_code"]))


class ConfigurationAPI(AcademicPeriodAPI):
    def initial(self, request, *args, **kwargs):
        if not cfg.configuration_enabled():
            raise AcademicPeriodsUnavailable()
        WorkspaceSessionAPI.initial(self, request, *args, **kwargs)  # skip the period gate, keep CSRF/throttles

    def get_throttles(self):
        return [ConfigReadThrottle()] if self.request.method in ("GET", "HEAD", "OPTIONS") else [ConfigWriteThrottle()]

    @staticmethod
    def respond(payload, status=200):
        return Response(payload, status=status)

    def handle_exception(self, exc):
        if isinstance(exc, cfg.ConfigurationConflict):
            return _error("configuration_conflict", CONFLICT_MESSAGES[exc.reason], 409, reason=exc.reason,
                          details=list(exc.details))
        if isinstance(exc, services.AcademicPeriodInvalid):
            fields = {name: [field_message(name, code)] for name, code in exc.fields.items()
                      if name in FIELD_MESSAGES or _ROW_FIELD.fullmatch(name)}
            return _error("invalid_request", "Check the submitted details.", 400, fields=fields)
        if isinstance(exc, services.AcademicPeriodFeatureDisabled):
            return _error("feature_disabled", "This academic-configuration change is not enabled.", 503)
        if isinstance(exc, services.AcademicPeriodUnavailable) or isinstance(exc, AcademicPeriodsUnavailable):
            return _error("academic_configuration_unavailable", "Academic configuration is unavailable.", 503)
        if isinstance(exc, services.AcademicPeriodNotFound):
            return _error("not_found", "The requested record is unavailable.", 404)
        return super().handle_exception(exc)

    @staticmethod
    def query(request, allowed, ints=()):
        params = request.query_params
        if set(params) - set(allowed) or any(len(params.getlist(k)) > 1 for k in params):
            raise exceptions.ValidationError("Unsupported query fields.")
        values = {}
        for key in allowed:
            if key not in params:
                continue
            raw = params[key]
            if key in ints:
                if not raw.isascii() or not raw.isdecimal() or len(raw) > 10:
                    raise services.AcademicPeriodInvalid({key: "invalid"})
                values[key] = int(raw)
            else:
                values[key] = raw
        return values


def _view(name, methods, get=None, post=None, fields=(), required=None, query=(), ints=()):
    """Build a small view class: ``get(actor, **url_kwargs, **query)`` / ``post(actor, data, **url_kwargs)``."""
    fields, required = frozenset(fields), frozenset(fields if required is None else required)

    def do_get(self, request, **kwargs):
        actor = self.actor(request)
        return self.respond(get(actor, **kwargs, **self.query(request, query, ints)))

    def do_post(self, request, **kwargs):
        actor = self.actor(request)
        data = self.body(request, fields, required)
        return self.respond(post(actor, data, **kwargs), status=201 if name.endswith("Collection") else 200)

    attrs = {"http_method_names": methods, "__module__": __name__}
    if get is not None:
        attrs["get"] = do_get
    if post is not None:
        attrs["post"] = do_post
    return type(name, (ConfigurationAPI,), attrs)


READ = ["get", "head", "options"]
WRITE = ["post", "options"]
BOTH = ["get", "post", "head", "options"]
STATUS_FIELDS = ("status", "expected_version")
LIST_QUERY = ("q", "status", "page")


def _present(data, *names):
    return {name: data[name] for name in names if name in data}


# ---- Courses ------------------------------------------------------------------------------------
CourseCollection = _view(
    "CourseCollection", BOTH,
    get=lambda a, **q: cfg.list_courses(actor=a, **q), query=LIST_QUERY, ints=("page",),
    post=lambda a, d: cfg.create_course(actor=a, code=d["code"], name=d["name"]), fields=("code", "name"))
CourseDetail = _view(
    "CourseDetail", WRITE, fields=("code", "name", "expected_version"),
    post=lambda a, d, course_id: cfg.update_course(actor=a, course_id=course_id, code=d["code"], name=d["name"],
                                                   expected_version=d["expected_version"]))
CourseStatus = _view(
    "CourseStatus", WRITE, fields=STATUS_FIELDS,
    post=lambda a, d, course_id: cfg.set_course_status(actor=a, course_id=course_id, status=d["status"],
                                                       expected_version=d["expected_version"]))
CourseDelete = _view(
    "CourseDelete", WRITE, fields=("expected_version",),
    post=lambda a, d, course_id: cfg.delete_course(actor=a, course_id=course_id, expected_version=d["expected_version"]))

# ---- Subjects (no classification; lecture XOR laboratory units; partial updates) -------------------
SUBJECT_FIELDS = ("code", "title", "lecture_units", "lab_units")
SubjectCollection = _view(
    "SubjectCollection", BOTH,
    get=lambda a, **q: cfg.list_subjects(actor=a, **q), query=LIST_QUERY, ints=("page",),
    fields=SUBJECT_FIELDS, required=("code", "title"),
    post=lambda a, d: cfg.create_subject(actor=a, code=d["code"], title=d["title"],
                                         lecture_units=d.get("lecture_units"), lab_units=d.get("lab_units")))
SubjectDetail = _view(
    "SubjectDetail", WRITE, fields=SUBJECT_FIELDS + ("expected_version",), required=("expected_version",),
    post=lambda a, d, subject_id: cfg.update_subject(actor=a, subject_id=subject_id, expected_version=d["expected_version"],
                                                     **_present(d, *SUBJECT_FIELDS)))
SubjectStatus = _view(
    "SubjectStatus", WRITE, fields=STATUS_FIELDS,
    post=lambda a, d, subject_id: cfg.set_subject_status(actor=a, subject_id=subject_id, status=d["status"],
                                                         expected_version=d["expected_version"]))
SubjectDelete = _view(
    "SubjectDelete", WRITE, fields=("expected_version",),
    post=lambda a, d, subject_id: cfg.delete_subject(actor=a, subject_id=subject_id,
                                                     expected_version=d["expected_version"]))

# ---- Sections (course + year level + letter A-D; derived name) -------------------------------------
SectionCollection = _view(
    "SectionCollection", BOTH,
    get=lambda a, **q: cfg.list_sections(actor=a, **q), query=("q", "course_id", "year_level", "status", "page"),
    ints=("course_id", "year_level", "page"), fields=("course_id", "year_level", "section_letter"),
    post=lambda a, d: cfg.create_section(actor=a, course_id=d["course_id"], year_level=d["year_level"],
                                         section_letter=d["section_letter"]))
SectionDetail = _view(
    "SectionDetail", WRITE, fields=("year_level", "section_letter", "expected_version"),
    post=lambda a, d, section_id: cfg.update_section(actor=a, section_id=section_id, year_level=d["year_level"],
                                                     section_letter=d["section_letter"],
                                                     expected_version=d["expected_version"]))
SectionStatus = _view(
    "SectionStatus", WRITE, fields=STATUS_FIELDS,
    post=lambda a, d, section_id: cfg.set_section_status(actor=a, section_id=section_id, status=d["status"],
                                                         expected_version=d["expected_version"]))
SectionDelete = _view(
    "SectionDelete", WRITE, fields=("expected_version",),
    post=lambda a, d, section_id: cfg.delete_section(actor=a, section_id=section_id,
                                                     expected_version=d["expected_version"]))

# ---- Curricula (direct creation, reusable per course and year level) ------------------------------
PLAN_FIELDS = ("label", "first_term_subject_ids", "second_term_subject_ids")
CurriculumCollection = _view(
    "CurriculumCollection", BOTH,
    get=lambda a, **q: cfg.list_curricula(actor=a, **q), query=("q", "course_id", "year_level", "status", "page"),
    ints=("course_id", "year_level", "page"), fields=("section_id",) + PLAN_FIELDS,
    post=lambda a, d: cfg.create_curriculum(actor=a, section_id=d["section_id"], label=d["label"],
                                            first_term_subject_ids=d["first_term_subject_ids"],
                                            second_term_subject_ids=d["second_term_subject_ids"]))
CurriculumDetail = _view(
    "CurriculumDetail", BOTH, get=lambda a, curriculum_id: cfg.get_curriculum(actor=a, curriculum_id=curriculum_id),
    fields=PLAN_FIELDS + ("expected_version",),
    post=lambda a, d, curriculum_id: cfg.update_curriculum(
        actor=a, curriculum_id=curriculum_id, label=d["label"], first_term_subject_ids=d["first_term_subject_ids"],
        second_term_subject_ids=d["second_term_subject_ids"], expected_version=d["expected_version"]))
CurriculumPublish = _view(
    "CurriculumPublish", WRITE, fields=("expected_version", "confirmed"),
    post=lambda a, d, curriculum_id: cfg.publish_curriculum(
        actor=a, curriculum_id=curriculum_id, expected_version=d["expected_version"], confirmed=d["confirmed"]))
CurriculumRetire = _view(
    "CurriculumRetire", WRITE, fields=("expected_version", "confirmed"),
    post=lambda a, d, curriculum_id: cfg.retire_curriculum(
        actor=a, curriculum_id=curriculum_id, expected_version=d["expected_version"], confirmed=d["confirmed"]))
CurriculumDelete = _view(
    "CurriculumDelete", WRITE, fields=("expected_version",),
    post=lambda a, d, curriculum_id: cfg.delete_curriculum(
        actor=a, curriculum_id=curriculum_id, expected_version=d["expected_version"]))

# ---- Subject offerings ------------------------------------------------------------------------------
SemesterLookup = _view("SemesterLookup", READ, get=lambda a: cfg.list_semesters(actor=a))
OfferingCollection = _view(
    "OfferingCollection", BOTH,
    get=lambda a, **q: cfg.list_offerings(actor=a, semester_id=q.get("semester_id"), section_id=q.get("section_id"),
                                          q=q.get("q"), assignment=q.get("assignment"), page=q.get("page", 1)),
    query=("semester_id", "section_id", "q", "assignment", "page"), ints=("semester_id", "section_id", "page"),
    fields=("semester_id", "section_id", "curriculum_subject_id", "mis_code"),
    post=lambda a, d: cfg.create_offering(actor=a, semester_id=d["semester_id"], section_id=d["section_id"],
                                          curriculum_subject_id=d["curriculum_subject_id"], mis_code=d["mis_code"]))
OfferingCurricula = _view(
    "OfferingCurricula", READ, query=("section_id",), ints=("section_id",),
    get=lambda a, **q: cfg.applicable_curricula(actor=a, section_id=q.get("section_id")))
OfferingPreview = _view(
    "OfferingPreview", READ, query=("semester_id", "section_id", "curriculum_id"),
    ints=("semester_id", "section_id", "curriculum_id"),
    get=lambda a, **q: cfg.generation_preview(actor=a, semester_id=q.get("semester_id"), section_id=q.get("section_id"),
                                              curriculum_id=q.get("curriculum_id")))
AcademicReadiness = _view(
    "AcademicReadiness", READ, query=("semester_id", "page"), ints=("semester_id", "page"),
    get=lambda a, **q: readiness.academic_readiness(actor=a, semester_id=q.get("semester_id"), page=q.get("page", 1)))
OfferingGenerate = _view(
    "OfferingGenerate", WRITE, fields=("semester_id", "section_id", "curriculum_id", "rows"),
    post=lambda a, d: cfg.generate_offerings(actor=a, semester_id=d["semester_id"], section_id=d["section_id"],
                                             curriculum_id=d["curriculum_id"], rows=d["rows"]))
OfferingCandidates = _view(
    "OfferingCandidates", READ, query=("semester_id", "section_id"), ints=("semester_id", "section_id"),
    get=lambda a, **q: cfg.offering_candidates(actor=a, semester_id=q.get("semester_id"), section_id=q.get("section_id")))
OfferingDetail = _view(
    "OfferingDetail", BOTH, get=lambda a, offering_id: cfg.get_offering(actor=a, offering_id=offering_id),
    fields=("mis_code", "expected_mis_code"),
    post=lambda a, d, offering_id: cfg.update_offering(actor=a, offering_id=offering_id, mis_code=d["mis_code"],
                                                       expected_mis_code=d["expected_mis_code"]))
OfferingRemove = _view(
    "OfferingRemove", WRITE, fields=(),
    post=lambda a, d, offering_id: cfg.remove_offering(actor=a, offering_id=offering_id))

# ---- Instructor assignments (the same TeachingAssignment rows) ------------------------------------
InstructorLookup = _view("InstructorLookup", READ, query=("q", "semester_id"), ints=("semester_id",),
                         get=lambda a, **q: teaching.eligible_instructors(actor=a, q=q.get("q"),
                                                                          semester_id=q.get("semester_id")))
AssignmentCollection = _view(
    "AssignmentCollection", BOTH,
    get=lambda a, **q: teaching.instructor_workloads(actor=a, semester_id=q.get("semester_id"), q=q.get("q"),
                                                     page=q.get("page", 1)),
    query=("semester_id", "q", "page"), ints=("semester_id", "page"),
    fields=("instructor_account_id", "semester_id", "offering_ids"),
    post=lambda a, d: teaching.assign_offerings(actor=a, instructor_account_id=d["instructor_account_id"],
                                                semester_id=d["semester_id"], offering_ids=d["offering_ids"]))
InstructorOfferings = _view(
    "InstructorOfferings", READ, query=("semester_id",), ints=("semester_id",),
    get=lambda a, instructor_account_id, **q: teaching.instructor_offerings(
        actor=a, semester_id=q.get("semester_id"), instructor_account_id=instructor_account_id))
OfferingInstructor = _view(
    "OfferingInstructor", WRITE, fields=("instructor_account_id", "expected_assignment_id"),
    post=lambda a, d, offering_id: teaching.assign_instructor(
        actor=a, offering_id=offering_id, instructor_account_id=d["instructor_account_id"],
        expected_assignment_id=d["expected_assignment_id"]))
OfferingInstructorEnd = _view(
    "OfferingInstructorEnd", WRITE, fields=("expected_assignment_id", "reason_code"),
    post=lambda a, d, offering_id: teaching.end_assignment(
        actor=a, offering_id=offering_id, expected_assignment_id=d["expected_assignment_id"],
        reason_code=d["reason_code"]))
OfferingInstructorHistory = _view(
    "OfferingInstructorHistory", READ, get=lambda a, offering_id: teaching.assignment_history(actor=a, offering_id=offering_id))

_HISTORY_AREAS = {"courses": ("courses", "course"), "subjects": ("subjects", "subject"),
                  "sections": ("sections", "section"), "curricula": ("curricula", "curriculum"),
                  "offerings": ("offerings", "offering")}


def _history(actor, kind, entity_id):
    if kind not in _HISTORY_AREAS:
        raise services.AcademicPeriodNotFound()
    area, entity = _HISTORY_AREAS[kind]
    return cfg.configuration_history(actor=actor, area_key=area, entity_type=entity, entity_id=entity_id)


RecordHistory = _view("RecordHistory", READ, get=lambda a, kind, entity_id: _history(a, kind, entity_id))
