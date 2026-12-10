"""WF-05.05 Student Semester Onboarding: four steps and one automatic atomic finalization.

MT-01 (2 Dec 2026): the user-facing name is **Enrollment Verification**. Internal identifiers, routes,
database names and permission codes keep the onboarding names. After finalization the Student's own
finalized records are shown by School Year (``my_enrollments``); there is still no separate post-submission
administrative verification.

Owner-authorized restricted local development (26 Nov 2026; revised 30 Nov 2026). Default off:
WORKSPACE_STUDENT_ONBOARDING_ENABLED (status, steps, review, own records) and
WORKSPACE_STUDENT_ONBOARDING_FINALIZATION_ENABLED (the finalization), both on top of the base
academic-period switch, both refused in production.

The main CTU system remains the official enrollment authority. CTU-G Workspace records the
Student's semester participation from the Student's own explicit confirmation of their current
academic information; it never claims to be, or to replace, institutional enrollment.

Authorization (apps.academic.student_access): genuine Student assignment, selected Student context
when enforced, exact effective permission (account-specific Deny wins). Reads use the pinned Student
default ``academic.profile.self.read``; step writes and finalization use
``academic.semester_onboarding.self.submit``. No student identifier is accepted from the client.

Steps (School Year and Semester are read-only from the Active semester):
  1. Student classification: Regular (the prescribed curriculum of one section) or Irregular (a
     different combination of offerings, possibly across sections of the course). Freshman,
     transferee and returning are eligibility categories, never a classification choice.
  2. Academic information: course and year level (both required); section required for Regular,
     optional for Irregular. Only existing Active sections are offered (never fabricated).
  3. Enrolled subjects. Regular: the WHOLE expected curriculum plan of the section's version for the
     year level and term must be offered with a MIS code and an eligible instructor; otherwise the
     step is refused with an academic configuration error (the Student is never switched to
     Irregular). Irregular: searchable selection of valid, MIS-coded, instructed offerings of the
     course, one offering per subject.
  4. Review and submit, with the explicit accuracy confirmation and the approved fee (read only).

A change of classification, course, year level or section clears incompatible subject selections;
every change advances the Draft version, so a confirmation reviewed against an older state, an older
fee revision, another semester or other offerings is refused (stale).

Eligibility is resolved BEFORE the wizard (apps.academic.eligibility): an uncleared previous
clearance, unverified gaps or missing first-time evidence block onboarding with remediation
guidance. There is no post-submission verification queue: an eligible Student's valid confirmation
finalizes immediately. With a Verified CTU record for the semester the participation is
``verified_evidence`` and the record must agree with the submission (a contradiction is an actionable
refusal, never ignored); otherwise it is ``student_confirmed`` - no evidence row is fabricated and it
is never labelled independently verified.

Finalization is ONE durable transaction with the shared lock order: services (academic, clearance,
finance by service_id) -> permission -> account -> Active semester -> fee schedule -> onboarding ->
evidence -> selected offerings. Everything is revalidated under those locks; participation, enrolled
offerings, the clearance with its requirements, the fee obligation snapshot, the audit rows and the
Completed state commit together or not at all. A repeated or concurrent confirmation returns the
existing records.
"""

from decimal import Decimal

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction
from django.db.models import Q

from apps.accounts.fields import CurrentTimestamp

from . import eligibility, services
from .models import (
    MAX_YEAR_LEVEL, MIN_YEAR_LEVEL, Course, CurriculumSubject, DefinitionStatus, OnboardingStatus, ParticipationSource,
    ParticipationSubject, Section, Semester, SemesterOnboarding, SemesterOnboardingSubject, SemesterParticipation,
    SemesterStatus, SemesterTerm, StudentType, SubjectOffering, VerificationBasis,
)
from .student_access import authorize_student, lock_and_authorize_student

DB = DEFAULT_DB_ALIAS
READ_CODE = "academic.profile.self.read"
WRITE_CODE = "academic.semester_onboarding.self.submit"
ONBOARDING_SETTING = "WORKSPACE_STUDENT_ONBOARDING_ENABLED"
FINALIZATION_SETTING = "WORKSPACE_STUDENT_ONBOARDING_FINALIZATION_ENABLED"
MAX_SUBJECTS = 20
MAX_OPTIONS = 200
FINALIZE_ACTION = "academic.onboarding.finalize"
CONFIRMATION_TEXT = ("I confirm that my academic information and enrolled subject offerings are accurate and match my "
                     "official enrolled subjects.")
CONFIRMATION_KEY = "student_accuracy_confirmation_v1"
CORRECTION_INSTRUCTIONS = (
    "If a subject, section, instructor or MIS code is missing or incorrect, the School Admin must correct the "
    "academic configuration. Visit the School Admin office with your official CTU enrollment record, then return "
    "here. Your saved progress is kept.")


class OnboardingConflict(Exception):
    REASONS = frozenset({
        "no_active_semester", "semester_changed", "already_completed", "stale_version", "type_required",
        "academic_info_required", "subjects_required", "subjects_changed", "subject_unavailable",
        "instructor_unassigned", "duplicate_subject", "section_mismatch", "section_required", "course_unavailable",
        "fee_unavailable", "fee_changed", "eligibility_blocked", "confirmation_required", "finalization_conflict",
        "instructor_conflict", "mis_code_missing", "mis_code_invalid", "missing_offerings", "ambiguous_curriculum", "no_offerings",
        "evidence_mismatch",
    })

    def __init__(self, reason, details=()):
        self.reason = reason if reason in self.REASONS else "finalization_conflict"
        self.details = tuple(details)
        super().__init__("The onboarding step could not be saved.")


class OnboardingRequired(Exception):
    """Backend dashboard gate: current-semester Student data needs a finalized onboarding."""

    def __init__(self, state):
        self.state = state
        self.route = dashboard_route(state)
        super().__init__("Complete Enrollment Verification first.")


def dashboard_route(state):
    """Server-decided Student dashboard routing (WF11-D17): where the dashboard must open."""
    return {"completed": "dashboard", "no_active_semester": "period_unavailable",
            "clearance_required": "clearance_required", "onboarding": "onboarding"}.get(state, "verification_required")


def onboarding_enabled():
    return services.gate_open() and getattr(settings, ONBOARDING_SETTING, False) is True


def finalization_enabled():
    return onboarding_enabled() and getattr(settings, FINALIZATION_SETTING, False) is True


def _invalid(field, code="invalid"):
    raise services.AcademicPeriodInvalid({field: code})


def _id(raw, field):
    if type(raw) is not int or not 1 <= raw <= services.MAX_ID:
        _invalid(field)
    return raw


def _version(raw):
    if raw is None:
        return None
    return _id(raw, "expected_version")


def _year_level(raw):
    if type(raw) is not int or not MIN_YEAR_LEVEL <= raw <= MAX_YEAR_LEVEL:
        _invalid("year_level")
    return raw


def _offering_ids(raw, field="offering_ids"):
    if (type(raw) is not list or not 1 <= len(raw) <= MAX_SUBJECTS or len(set(raw)) != len(raw)
            or any(type(i) is not int or not 1 <= i <= services.MAX_ID for i in raw)):
        _invalid(field)
    return list(raw)


def active_semester(lock=False):
    qs = Semester.objects.using(DB).select_related("school_year").filter(status=SemesterStatus.ACTIVE)
    return (qs.select_for_update() if lock else qs).first()


def semester_ref(semester):
    return {"semester_id": semester.pk, "label": semester.label, "status": semester.status,
            "school_year_label": semester.school_year.label,
            "start_date": semester.start_date.isoformat() if semester.start_date else None,
            "end_date": semester.end_date.isoformat() if semester.end_date else None}


def _student_ref(account):
    from .teaching import _full_name
    account = type(account).objects.using(DB).select_related("profile").get(pk=account.pk)
    return {"ctug_id": account.school_id, "full_name": _full_name(account)}


def _units(value):
    return None if value is None else f"{value}"


# ---- Offerings a Student may confirm -----------------------------------------------------------

def _valid(semester):
    from .configuration import valid_offerings
    return valid_offerings(semester.pk).select_related("subject", "section__course", "curriculum_subject__curriculum")


def _instructor(offering):
    """The eligible current instructor of the offering, or None (never a substitute)."""
    from .teaching import current_assignment, instructor_eligible
    assignment = current_assignment(offering)
    if assignment is None or not instructor_eligible(assignment.instructor_id):
        return None
    return assignment.instructor


def _offering_option(offering, student=None, instructor=False):
    """Presentation of one offering; ``ready_for_confirmation`` needs a MIS code and an eligible
    instructor who is not the Student (nobody signs their own clearance requirement)."""
    from .configuration import offering_mis_code, valid_mis_code
    from .teaching import _full_name
    teacher = _instructor(offering) if instructor is False else instructor
    subject = offering.subject
    mis_code = offering_mis_code(offering)
    self_taught = teacher is not None and student is not None and teacher.pk == student.pk
    problem = None
    if not mis_code:
        problem = "mis_code_missing"
    elif not valid_mis_code(mis_code):
        problem = "mis_code_invalid"
    elif teacher is None:
        problem = "instructor_unassigned"
    elif self_taught:
        problem = "instructor_conflict"
    return {"offering_id": offering.pk, "mis_code": mis_code,
            "subject": {"subject_id": subject.pk, "code": subject.code, "title": subject.title,
                        "units": _units(subject.units)},
            "section": {"section_id": offering.section_id, "name": offering.section.display_name,
                        "year_level": offering.section.year_level, "course_code": offering.section.course.code},
            "instructor": _full_name(teacher) if teacher is not None else None,
            "instructor_assigned": teacher is not None,
            "ready_for_confirmation": problem is None, "problem": problem}


def _context_options(semester):
    """Existing Active courses with their Active sections (never fabricated from letters)."""
    from .configuration import onboarding_ready_offerings
    ready = set(onboarding_ready_offerings(semester.pk).values_list("section_id", flat=True))
    courses = {}
    sections = (Section.objects.using(DB).select_related("course")
                .filter(status=DefinitionStatus.ACTIVE, course__status=DefinitionStatus.ACTIVE)
                .order_by("course__code", "year_level", "section_letter"))
    for section in sections:
        course = section.course
        entry = courses.setdefault(course.pk, {"course_id": course.pk, "code": course.code, "name": course.name,
                                               "sections": []})
        entry["sections"].append({"section_id": section.pk, "name": section.display_name,
                                  "short_name": section.short_name, "year_level": section.year_level,
                                  "has_offerings": section.pk in ready})
    return [{**c, "year_levels": sorted({s["year_level"] for s in c["sections"]})} for c in courses.values()]


def regular_plan(semester, section, student=None):
    """The section's complete expected plan for this semester.

    Returns ``(rows, problems)``: ``rows`` pairs every expected curriculum subject with its offering;
    ``problems`` lists (reason, subject code) for anything that prevents completion. Compares the
    ENTIRE curriculum plan of the section's version (year level + term) with the actual offerings.
    """
    offerings = list(SubjectOffering.objects.using(DB).select_related("curriculum_subject__curriculum", "subject",
                                                                       "section__course")
                     .filter(semester=semester, section=section))
    versions = {o.curriculum_subject.curriculum_id for o in offerings}
    if not versions:
        return [], [("no_offerings", section.display_name)]
    if len(versions) > 1:
        return [], [("ambiguous_curriculum", section.display_name)]
    curriculum_id = versions.pop()
    expected = list(CurriculumSubject.objects.using(DB).select_related("subject")
                    .filter(curriculum_id=curriculum_id, year_level=section.year_level, term=semester.term)
                    .order_by("subject__code"))
    valid_ids = set(_valid(semester).filter(section=section).values_list("pk", flat=True))
    by_entry = {o.curriculum_subject_id: o for o in offerings}
    rows, problems = [], []
    for entry in expected:
        offering = by_entry.pop(entry.pk, None)
        if offering is None:
            problems.append(("missing_offerings", entry.subject.code))
            rows.append({"entry": entry, "offering": None})
            continue
        if offering.pk not in valid_ids:
            problems.append(("subject_unavailable", entry.subject.code))
        option = _offering_option(offering, student)
        if option["problem"]:
            problems.append((option["problem"], entry.subject.code))
        rows.append({"entry": entry, "offering": offering, "option": option})
    for stray in by_entry.values():  # an offering outside the plan (never created by the services)
        problems.append(("subject_unavailable", stray.subject.code))
    if not expected:
        problems.append(("missing_offerings", section.display_name))
    return rows, problems


def _raise_first(problems):
    reason = problems[0][0]
    raise OnboardingConflict(reason, [code for r, code in problems if r == reason][:20])


def _validated_regular(semester, section, offering_ids, student):
    rows, problems = regular_plan(semester, section, student)
    if problems:
        _raise_first(problems)
    prescribed = [r["offering"] for r in rows]
    if {o.pk for o in prescribed} != set(offering_ids):
        raise OnboardingConflict("subjects_changed")  # Regular students confirm the whole prescribed list
    return prescribed, {r["offering"].pk: _instructor(r["offering"]) for r in rows}


def _validated_irregular(semester, course_id, offering_ids, student):
    offerings = {o.pk: o for o in _valid(semester).filter(pk__in=offering_ids)}
    if len(offerings) != len(offering_ids):
        raise OnboardingConflict("subject_unavailable")
    rows = [offerings[i] for i in offering_ids]
    if len({o.subject_id for o in rows}) != len(rows):
        raise OnboardingConflict("duplicate_subject")
    if any(o.section.course_id != course_id for o in rows):
        raise OnboardingConflict("section_mismatch")  # outside the Student's authorized course
    instructors = {}
    for offering in rows:
        option = _offering_option(offering, student)
        if option["problem"]:
            raise OnboardingConflict(option["problem"], [offering.subject.code])
        instructors[offering.pk] = _instructor(offering)
    return rows, instructors


def _validated_selection(semester, onboarding, offering_ids, student):
    if onboarding.student_type == StudentType.REGULAR:
        if onboarding.section_id is None:
            raise OnboardingConflict("section_required")
        section = Section.objects.using(DB).select_related("course").get(pk=onboarding.section_id)
        return _validated_regular(semester, section, offering_ids, student)
    return _validated_irregular(semester, onboarding.course_id, offering_ids, student)


# ---- State ----------------------------------------------------------------------------------------

def _evidence(student, semester, lock=False):
    from .verification import current_evidence
    return current_evidence(student.pk, semester.pk, lock=lock)


def _draft(student, semester, lock=False):
    qs = SemesterOnboarding.objects.using(DB).select_related("course", "section__course").filter(
        student=student, semester=semester)
    return (qs.select_for_update() if lock else qs).first()


def _draft_subjects(onboarding):
    return list(SemesterOnboardingSubject.objects.using(DB)
                .select_related("offering__subject", "offering__section__course", "subject")
                .filter(onboarding=onboarding).order_by("subject__code"))


def evidence_conflicts(evidence, course_id, year_level, subject_ids):
    """Fields where a Verified CTU record contradicts the Student's submission ([] when it agrees)."""
    if evidence is None:
        return []
    mismatched = []
    if evidence.course_id != course_id:
        mismatched.append("course")
    if evidence.year_level != year_level:
        mismatched.append("year_level")
    if set(evidence.subjects.using(DB).values_list("subject_id", flat=True)) != set(subject_ids):
        mismatched.append("subjects")
    return mismatched


def _next_step(onboarding):
    if onboarding is None or onboarding.student_type is None:
        return 1
    if not onboarding.course_confirmed:
        return 2
    if not onboarding.subjects_confirmed:
        return 3
    return 4


def _section_payload(section):
    if section is None:
        return None
    return {"section_id": section.pk, "name": section.display_name, "short_name": section.short_name,
            "year_level": section.year_level}


def _onboarding_payload(onboarding, student=None):
    if onboarding is None:
        return {"status": None, "student_type": None, "course": None, "year_level": None, "section": None,
                "subjects": [], "subjects_confirmed": False, "course_confirmed": False, "version": None,
                "next_step": 1}
    return {"status": onboarding.status, "student_type": onboarding.student_type,
            "course": {"course_id": onboarding.course_id, "code": onboarding.course.code, "name": onboarding.course.name}
            if onboarding.course_id else None,
            "year_level": onboarding.year_level, "section": _section_payload(onboarding.section),
            "subjects": [_offering_option(row.offering, student) for row in _draft_subjects(onboarding)],
            "subjects_confirmed": onboarding.subjects_confirmed, "course_confirmed": onboarding.course_confirmed,
            "version": onboarding.version, "next_step": _next_step(onboarding)}


def _prefill(student, semester, evidence):
    """Academic context the Student may start Step 2 from: a Verified record, else the last participation."""
    if evidence is not None:
        return {"course_id": evidence.course_id, "year_level": evidence.year_level, "section_id": None,
                "source": "verified_record"}
    last = (SemesterParticipation.objects.using(DB).filter(student=student).exclude(semester=semester)
            .order_by("-semester__school_year__start_year", "-semester__term").first())
    if last is not None:
        return {"course_id": last.course_id, "year_level": last.year_level, "section_id": None,
                "source": "previous_semester"}
    return None


def unit_totals(subjects):
    """Recorded units only (AC-V06: one unclassified value per subject); a subject without units is
    counted as unknown, never as zero."""
    total, unknown = Decimal("0"), 0
    for s in subjects:
        if s.units is None:
            unknown += 1
        else:
            total += s.units
    return {"total": f"{total:.1f}", "unknown_count": unknown}


def _participation_result(participation):
    from apps.clearance.services import clearance_summary
    from apps.finance.obligations import obligation_summary
    from .configuration import offering_mis_code
    from .teaching import _full_name
    rows = list(ParticipationSubject.objects.using(DB).select_related("subject", "offering__subject",
                                                                       "offering__section__course",
                                                                       "instructor__profile")
                .filter(participation=participation).order_by("subject__code"))
    return {"participation_id": participation.pk, "source": participation.source,
            "verification_basis": participation.verification_basis,
            "student_type": participation.student_type,
            "course": {"course_id": participation.course_id, "code": participation.course.code,
                       "name": participation.course.name},
            "year_level": participation.year_level,
            "section": _section_payload(participation.section) if participation.section_id else None,
            "subjects": [{"subject_id": r.subject_id, "code": r.subject.code, "title": r.subject.title,
                          "mis_code": offering_mis_code(r.offering), "units": _units(r.subject.units),
                          "section": r.offering.section.display_name,
                          "instructor": _full_name(r.instructor)} for r in rows],
            "subject_count": len(rows), "units": unit_totals([r.subject for r in rows]),
            "clearance": clearance_summary(getattr(participation, "clearance", None)),
            "fee": obligation_summary(getattr(participation, "fee_obligation", None)),
            "completed_at": participation.created_at.isoformat() if hasattr(participation.created_at, "isoformat") else None}


def _participation(student, semester):
    return (SemesterParticipation.objects.using(DB).select_related("course", "clearance", "fee_obligation",
                                                                    "section__course")
            .filter(student=student, semester=semester).first())


def _previous_clearance(student, eligible):
    from apps.clearance.services import clearance_summary
    from apps.finance.obligations import obligation_summary
    previous = eligible.get("previous_semester")
    if previous is None:
        return None
    participation = _participation(student, Semester.objects.using(DB).get(pk=previous["semester_id"]))
    if participation is None:
        return None
    return {"semester": previous, "clearance": clearance_summary(getattr(participation, "clearance", None)),
            "fee": obligation_summary(getattr(participation, "fee_obligation", None))}


def state_for(student, semester):
    """The Student's onboarding state for the Active semester (read-only), with its dashboard route.

    Always evaluated against the CURRENT Active semester: a participation in an earlier semester never
    counts as completion for a newly activated one (WF11-D17).
    """
    body = _state_for(student, semester)
    body["dashboard_route"] = dashboard_route(body["state"])
    return body


def _state_for(student, semester):
    if semester is None:
        return {"state": "no_active_semester", "semester": None, "dashboard_unlocked": False}
    participation = _participation(student, semester)
    if participation is not None:
        return {"state": "completed", "semester": semester_ref(semester), "dashboard_unlocked": True,
                "result": _participation_result(participation)}
    evidence = _evidence(student, semester)
    eligible = eligibility.evaluate(student, semester, evidence)
    body = {"semester": semester_ref(semester), "dashboard_unlocked": False, "eligibility": eligible,
            "correction_instructions": CORRECTION_INSTRUCTIONS}
    if eligible["status"] in eligibility.BLOCKING:
        if eligible["status"] == "clearance_required":
            body["previous_clearance"] = _previous_clearance(student, eligible)
        return {"state": eligible["status"], **body}
    return {"state": "onboarding", **body, "onboarding": _onboarding_payload(_draft(student, semester), student),
            "prefill": _prefill(student, semester, evidence), "verified_record_available": evidence is not None}


def _read(actor):
    return authorize_student(actor, READ_CODE, onboarding_enabled)


def status(*, actor):
    auth = _read(actor)
    body = state_for(auth.account, active_semester())
    body["student"] = _student_ref(auth.account)
    body["features"] = {"finalization_enabled": finalization_enabled()}
    return body


def context_options(*, actor):
    _read(actor)
    semester = active_semester()
    if semester is None:
        raise OnboardingConflict("no_active_semester")
    return {"semester": semester_ref(semester), "courses": _context_options(semester)}


def _search(qs, q, mis_match):
    if not q:
        return qs
    from .configuration import _section_search
    sections = _section_search(Section.objects.using(DB), q).values("pk")
    return qs.filter(mis_match | Q(subject__code__icontains=q) | Q(subject__title__icontains=q)
                     | Q(section_id__in=sections))


def subject_options(*, actor, q=None):
    """Step 3 choices for the saved Step 2 context. Regular: the complete prescribed plan with any
    configuration problem. Irregular: searchable valid offerings of the course (read only)."""
    from .configuration import offering_search_terms
    auth = _read(actor)
    q, mis_match = offering_search_terms(q)
    semester = active_semester()
    if semester is None:
        raise OnboardingConflict("no_active_semester")
    student = auth.account
    onboarding = _draft(student, semester)
    if onboarding is None or onboarding.student_type is None:
        raise OnboardingConflict("type_required")
    if not onboarding.course_confirmed:
        raise OnboardingConflict("academic_info_required")
    body = {"semester": semester_ref(semester), "student_type": onboarding.student_type,
            "correction_instructions": CORRECTION_INSTRUCTIONS}
    if onboarding.student_type == StudentType.REGULAR:
        rows, problems = regular_plan(semester, onboarding.section, student)
        body["section"] = _section_payload(onboarding.section)
        body["plan"] = [{"subject": {"code": r["entry"].subject.code, "title": r["entry"].subject.title},
                         "option": r.get("option")} for r in rows]
        body["options"] = [r["option"] for r in rows if r.get("option")]
        body["problems"] = [{"reason": reason, "subject_code": code} for reason, code in problems]
        body["complete"] = not problems and bool(rows)
        return body
    qs = _search(_valid(semester).filter(section__course_id=onboarding.course_id), q, mis_match).order_by(
        "subject__code", "section__year_level", "section__section_letter", "offering_id")
    body["options"] = [_offering_option(o, student) for o in qs[:MAX_OPTIONS]]
    body["problems"], body["complete"] = [], True
    return body


# ---- Step writes ----------------------------------------------------------------------------------

def _draft_write(actor, fn):
    if not onboarding_enabled():
        raise services.AcademicPeriodUnavailable("Enrollment Verification is not activated.")
    authorize_student(actor, WRITE_CODE, onboarding_enabled)
    try:
        with transaction.atomic(using=DB, durable=True):
            auth = lock_and_authorize_student(actor, WRITE_CODE, onboarding_enabled)
            semester = active_semester(lock=True)
            if semester is None:
                raise OnboardingConflict("no_active_semester")
            student = auth.account
            if _participation(student, semester) is not None:
                raise OnboardingConflict("already_completed")
            eligible = eligibility.evaluate(student, semester, _evidence(student, semester))
            if eligible["status"] in eligibility.BLOCKING:
                raise OnboardingConflict("eligibility_blocked", [eligible["status"]])
            onboarding = _draft(student, semester, lock=True)
            fn(student, semester, onboarding)
    except IntegrityError as exc:
        raise OnboardingConflict("stale_version") from exc
    return status(actor=actor)


def _check_version(onboarding, expected_version):
    if (onboarding.version if onboarding else None) != expected_version:
        raise OnboardingConflict("stale_version")


def _touch(onboarding, **changes):
    """Every change advances the version: any review confirmed earlier becomes stale."""
    changed = SemesterOnboarding.objects.using(DB).filter(pk=onboarding.pk, version=onboarding.version).update(
        version=onboarding.version + 1, updated_at=CurrentTimestamp(), **changes)
    if changed != 1:
        raise OnboardingConflict("stale_version")


def _clear_subjects(onboarding):
    SemesterOnboardingSubject.objects.using(DB).filter(onboarding=onboarding).delete()


def save_student_type(*, actor, student_type, expected_version=None):
    """Step 1. A changed classification clears the subject selections (their meaning differs) and, for
    Regular without a section, the academic information."""
    if type(student_type) is not str or student_type not in StudentType.values:
        _invalid("student_type")
    expected_version = _version(expected_version)

    def apply(student, semester, onboarding):
        _check_version(onboarding, expected_version)
        if onboarding is None:
            SemesterOnboarding.objects.using(DB).create(student=student, semester=semester, student_type=student_type)
            return
        if onboarding.student_type == student_type:
            return _touch(onboarding)
        _clear_subjects(onboarding)
        keep_info = onboarding.course_confirmed and (student_type == StudentType.IRREGULAR
                                                     or onboarding.section_id is not None)
        _touch(onboarding, student_type=student_type, subjects_confirmed=False, course_confirmed=keep_info)
    return _draft_write(actor, apply)


def save_academic_info(*, actor, course_id, year_level, section_id=None, expected_version):
    """Step 2: course and year level; the section is required for Regular and optional for Irregular."""
    course_id, year_level = _id(course_id, "course_id"), _year_level(year_level)
    if section_id is not None:
        section_id = _id(section_id, "section_id")
    expected_version = _id(expected_version, "expected_version")

    def apply(student, semester, onboarding):
        if onboarding is None or onboarding.student_type is None:
            raise OnboardingConflict("type_required")
        _check_version(onboarding, expected_version)
        if not Course.objects.using(DB).filter(pk=course_id, status=DefinitionStatus.ACTIVE).exists():
            raise OnboardingConflict("course_unavailable")
        if section_id is None and onboarding.student_type == StudentType.REGULAR:
            raise OnboardingConflict("section_required")
        if section_id is not None and not Section.objects.using(DB).filter(
                pk=section_id, course_id=course_id, year_level=year_level, status=DefinitionStatus.ACTIVE).exists():
            raise OnboardingConflict("section_mismatch")
        changed = (onboarding.course_id, onboarding.year_level, onboarding.section_id) != (course_id, year_level,
                                                                                            section_id)
        if changed:
            _clear_subjects(onboarding)
        _touch(onboarding, course_id=course_id, year_level=year_level, section_id=section_id, course_confirmed=True,
               subjects_confirmed=onboarding.subjects_confirmed and not changed)
    return _draft_write(actor, apply)


def confirm_subjects(*, actor, offering_ids, expected_version):
    """Step 3: store the enrolled offerings. Regular must equal the complete prescribed plan."""
    offering_ids, expected_version = _offering_ids(offering_ids), _id(expected_version, "expected_version")

    def apply(student, semester, onboarding):
        if onboarding is None or onboarding.student_type is None:
            raise OnboardingConflict("type_required")
        _check_version(onboarding, expected_version)
        if not onboarding.course_confirmed:
            raise OnboardingConflict("academic_info_required")
        rows, _instructors = _validated_selection(semester, onboarding, offering_ids, student)
        _clear_subjects(onboarding)
        for offering in rows:
            SemesterOnboardingSubject.objects.using(DB).create(onboarding=onboarding, offering=offering,
                                                               subject_id=offering.subject_id)
        _touch(onboarding, subjects_confirmed=True)
    return _draft_write(actor, apply)


# ---- Step 4: review and finalization ----------------------------------------------------------------

def _fee(semester):
    """(approved revision, readiness result) from the real fee contract; no client amount is ever used."""
    from apps.finance.fees import _validated_current, fee_readiness
    from apps.finance.models import SemesterFeeSchedule
    readiness = fee_readiness(semester)
    if readiness.status != "ready":
        return None, readiness
    schedule = (SemesterFeeSchedule.objects.using(DB).select_related("current_approved_revision")
                .filter(semester_id=semester.pk).first())
    return (_validated_current(schedule) if schedule else None), readiness


def review(*, actor):
    auth = _read(actor)
    semester = active_semester()
    if semester is None:
        raise OnboardingConflict("no_active_semester")
    student = auth.account
    participation = _participation(student, semester)
    if participation is not None:
        return {"state": "completed", "semester": semester_ref(semester), "result": _participation_result(participation)}
    onboarding = _draft(student, semester)
    step = _next_step(onboarding)
    if step != 4:
        raise OnboardingConflict({1: "type_required", 2: "academic_info_required"}.get(step, "subjects_required"))
    rows = _draft_subjects(onboarding)
    evidence = _evidence(student, semester)
    eligible = eligibility.evaluate(student, semester, evidence)
    revision, readiness = _fee(semester)
    blockers, problem_details = [], []
    if eligible["status"] in eligibility.BLOCKING:
        blockers.append("eligibility_blocked")
    if revision is None:
        blockers.append("fee_unavailable")
    try:
        _validated_selection(semester, onboarding, [r.offering_id for r in rows], student)
    except OnboardingConflict as exc:
        blockers.append(exc.reason)
        problem_details = list(exc.details)
    mismatched = evidence_conflicts(evidence, onboarding.course_id, onboarding.year_level, [r.subject_id for r in rows])
    if mismatched:
        blockers.append("evidence_mismatch")
    if not finalization_enabled():
        blockers.append("feature_disabled")
    payload = _onboarding_payload(onboarding, student)
    return {"state": "review", "semester": semester_ref(semester), "student": _student_ref(student),
            "onboarding": payload, "subject_count": len(rows),
            "units": unit_totals([r.offering.subject for r in rows]),
            "expected_offering_ids": [r.offering_id for r in rows],
            "fee": {"revision_id": revision.pk, "amount": f"{revision.amount:.2f}", "currency": revision.currency}
            if revision else None,
            "fee_status": readiness.reason or readiness.status,
            "verification_basis": (VerificationBasis.VERIFIED_EVIDENCE if evidence is not None and not mismatched
                                   else VerificationBasis.STUDENT_CONFIRMED),
            "mismatched": mismatched, "problem_details": problem_details[:20],
            "eligibility": eligible, "blockers": blockers, "can_confirm": not blockers,
            "confirmation_text": CONFIRMATION_TEXT, "correction_instructions": CORRECTION_INSTRUCTIONS}


def _fail(step):
    """Failure-injection seam for isolated tests (a no-op in normal operation)."""


def _lock_offerings(offering_ids):
    """Lock the selected offering rows (id order) so a concurrent reassignment waits for this decision."""
    from .models import AssignmentStatus, TeachingAssignment
    list(SubjectOffering.objects.using(DB).select_for_update().filter(pk__in=offering_ids).order_by("offering_id"))
    list(TeachingAssignment.objects.using(DB).select_for_update()
         .filter(offering_id__in=offering_ids, status=AssignmentStatus.ACTIVE).order_by("assignment_id"))


def _finalize_locked(auth, expected_version, expected_fee_revision_id, expected_semester_id, expected_offering_ids):
    from apps.clearance.services import ClearanceCreationRefused, create_semester_clearance
    from apps.finance.fees import _audit as finance_audit
    from apps.finance.obligations import ObligationRefused, create_fee_obligation, locked_approved_revision
    student = auth.account
    semester = active_semester(lock=True)
    if semester is None:
        raise OnboardingConflict("no_active_semester")
    existing = _participation(student, semester)
    if existing is not None and semester.pk == expected_semester_id:
        return existing  # a repeated confirmation returns the existing records
    if semester.pk != expected_semester_id:
        raise OnboardingConflict("semester_changed")
    revision = locked_approved_revision(semester)
    onboarding = _draft(student, semester, lock=True)
    if onboarding is None:
        raise OnboardingConflict("type_required")
    if onboarding.version != expected_version:
        raise OnboardingConflict("stale_version")
    step = _next_step(onboarding)
    if step != 4:
        raise OnboardingConflict({1: "type_required", 2: "academic_info_required"}.get(step, "subjects_required"))
    evidence = _evidence(student, semester, lock=True)
    eligible = eligibility.evaluate(student, semester, evidence, lock=True)  # INT-03: revalidated under locks
    if eligible["status"] in eligibility.BLOCKING:
        raise OnboardingConflict("eligibility_blocked", [eligible["status"]])
    rows = _draft_subjects(onboarding)
    selected = [r.offering_id for r in rows]
    if sorted(selected) != sorted(expected_offering_ids):
        raise OnboardingConflict("subjects_changed")  # confirmation is bound to the offerings reviewed
    _lock_offerings(selected)
    if not Course.objects.using(DB).filter(pk=onboarding.course_id, status=DefinitionStatus.ACTIVE).exists():
        raise OnboardingConflict("course_unavailable")
    offerings, instructors = _validated_selection(semester, onboarding, selected, student)
    if revision is None:
        raise OnboardingConflict("fee_unavailable")
    if revision.pk != expected_fee_revision_id:
        raise OnboardingConflict("fee_changed")  # the Student confirms the amount shown, nothing else
    mismatched = evidence_conflicts(evidence, onboarding.course_id, onboarding.year_level,
                                    [o.subject_id for o in offerings])
    if mismatched:
        raise OnboardingConflict("evidence_mismatch", mismatched)  # trusted evidence is never ignored
    basis = VerificationBasis.VERIFIED_EVIDENCE if evidence is not None else VerificationBasis.STUDENT_CONFIRMED
    _fail("participation")
    participation = SemesterParticipation.objects.using(DB).create(
        student=student, semester=semester, onboarding=onboarding, evidence=evidence, verification_basis=basis,
        source=ParticipationSource.ONBOARDING, student_type=onboarding.student_type, course_id=onboarding.course_id,
        year_level=onboarding.year_level, section_id=onboarding.section_id, created_by=student)
    _fail("subjects")
    subject_rows = [ParticipationSubject.objects.using(DB).create(
        participation=participation, subject_id=o.subject_id, offering=o, instructor=instructors[o.pk]) for o in offerings]
    _fail("clearance")
    try:
        clearance = create_semester_clearance(participation, subject_rows)
        _fail("obligation")
        obligation = create_fee_obligation(participation, revision)
    except (ClearanceCreationRefused, ObligationRefused) as exc:
        raise OnboardingConflict("fee_unavailable" if exc.reason == "fee_unavailable"
                                 else "instructor_conflict" if exc.reason == "signatory_conflict"
                                 else "finalization_conflict") from exc
    _fail("audit")
    services.write_audit(auth, action=FINALIZE_ACTION, school_year_id=semester.school_year_id, semester_id=semester.pk,
                         new_value={"participation_id": participation.pk, "onboarding_id": onboarding.pk,
                                    "verification_basis": basis, "confirmation": CONFIRMATION_KEY,
                                    "evidence_id": evidence.pk if evidence else None,
                                    "evidence_source": evidence.source_type if evidence else None,
                                    "student_type": onboarding.student_type, "course_id": onboarding.course_id,
                                    "year_level": onboarding.year_level, "section_id": onboarding.section_id,
                                    "offering_ids": sorted(o.pk for o in offerings),
                                    "subject_ids": sorted(o.subject_id for o in offerings),
                                    "fee_revision_id": revision.pk, "onboarding_version": expected_version,
                                    "clearance_id": clearance.pk, "obligation_id": obligation.pk,
                                    "eligibility_basis": eligible["basis"],
                                    "older_uncleared": [s["semester_id"] for s in eligible["older_uncleared"]]},
                         reason="student_semester_onboarding")
    finance_audit(auth, "finance.fee_obligation.create", "fee_obligation", obligation.pk, semester.pk,
                  new={"participation_id": participation.pk, "fee_revision_id": revision.pk,
                       "amount": f"{obligation.amount:.2f}", "currency": obligation.currency, "status": obligation.status},
                  reason="onboarding_finalization")
    _fail("completion")
    changed = SemesterOnboarding.objects.using(DB).filter(pk=onboarding.pk, version=expected_version).update(
        status=OnboardingStatus.COMPLETED, completed_at=CurrentTimestamp(), version=expected_version + 1,
        updated_at=CurrentTimestamp())
    if changed != 1:
        raise OnboardingConflict("finalization_conflict")
    return participation


def finalize(*, actor, expected_version, expected_fee_revision_id, expected_semester_id, expected_offering_ids,
             confirmed):
    """Step 4 submission: automatic validation and atomic finalization (no post-submission approval)."""
    if not finalization_enabled():
        if not onboarding_enabled():
            raise services.AcademicPeriodUnavailable("Enrollment Verification is not activated.")
        raise services.AcademicPeriodFeatureDisabled("Onboarding finalization is not enabled.")
    if confirmed is not True:
        raise OnboardingConflict("confirmation_required")
    expected_version = _id(expected_version, "expected_version")
    expected_fee_revision_id = _id(expected_fee_revision_id, "expected_fee_revision_id")
    expected_semester_id = _id(expected_semester_id, "expected_semester_id")
    expected_offering_ids = _offering_ids(expected_offering_ids, "expected_offering_ids")
    authorize_student(actor, WRITE_CODE, finalization_enabled)
    try:
        with transaction.atomic(using=DB, durable=True):
            auth = lock_and_authorize_student(actor, WRITE_CODE, finalization_enabled)
            participation = _finalize_locked(auth, expected_version, expected_fee_revision_id, expected_semester_id,
                                             expected_offering_ids)
    except IntegrityError as exc:
        # A concurrent confirmation that won the unique constraints: return its records, never a duplicate.
        semester = active_semester()
        participation = _participation(actor, semester) if semester is not None and semester.pk == expected_semester_id else None
        if participation is None:
            raise OnboardingConflict("finalization_conflict") from exc
    participation = _participation(participation.student, participation.semester)
    from apps.clearance.automatic import after_finalization
    after_finalization(participation, actor)  # CL-04: consented Student signature, after commit; never undoes it
    return {"outcome": "completed", "state": "completed", "semester": semester_ref(participation.semester),
            "result": _participation_result(participation), "dashboard_unlocked": True, "dashboard_route": "dashboard"}


# ---- Own records (backend dashboard gate) -------------------------------------------------------------

def require_completed(student, semester):
    """Raise OnboardingRequired unless the Student finalized onboarding for the Active semester."""
    if semester is None or _participation(student, semester) is None:
        state = state_for(student, semester)["state"] if semester is not None else "no_active_semester"
        raise OnboardingRequired(state)


def my_semester(*, actor):
    """Current-semester Student dashboard data: available ONLY after a committed finalization."""
    auth = _read(actor)
    semester = active_semester()
    require_completed(auth.account, semester)
    participation = _participation(auth.account, semester)
    return {"semester": semester_ref(semester), "student": _student_ref(auth.account),
            "result": _participation_result(participation)}


ENROLLMENT_STATUS = "Verified"  # MT-01: a finalized participation is a completed Enrollment Verification
MAX_HISTORY_PARTICIPATIONS = 40  # 20 school years of two semesters


def _history_subject(row):
    from .configuration import offering_mis_code
    from .teaching import _full_name
    return {"subject_id": row.subject_id, "mis_code": offering_mis_code(row.offering), "code": row.subject.code,
            "title": row.subject.title, "units": _units(row.subject.units),
            "section": row.offering.section.display_name, "instructor": _full_name(row.instructor)}


def _history_enrollment(participation, rows):
    """One finalized semester, read only from that participation and its own enrolled-subject rows."""
    return {"participation_id": participation.pk, "status": ENROLLMENT_STATUS,
            "verification_basis": participation.verification_basis, "source": participation.source,
            "semester": semester_ref(participation.semester),
            "student_type": participation.student_type,
            "course": {"course_id": participation.course_id, "code": participation.course.code,
                       "name": participation.course.name},
            "year_level": participation.year_level,
            "section": _section_payload(participation.section) if participation.section_id else None,
            "subjects": [_history_subject(r) for r in rows], "subject_count": len(rows),
            "units": unit_totals([r.subject for r in rows])}


def my_enrollments(*, actor):
    """MT-01: the Student's own finalized enrollment records grouped by School Year (read only).

    Available once the CURRENT Active semester's Enrollment Verification is finalized, or while no semester
    is Active (completed history stays readable); otherwise ``OnboardingRequired``. Every value comes from
    the finalized participation and its enrolled-subject rows (historical classification, year level, Class
    Section and the instructor recorded at finalization), never from the current curriculum, instructor
    assignments or Class Section configuration. Only School Years with a finalized participation appear,
    and a semester without one is reported as not enrolled (null), never fabricated.
    """
    auth = _read(actor)
    student = auth.account
    semester = active_semester()
    if semester is not None and _participation(student, semester) is None:
        raise OnboardingRequired(state_for(student, semester)["state"])
    participations = list(SemesterParticipation.objects.using(DB)
                          .select_related("semester__school_year", "course", "section__course")
                          .filter(student=student)
                          .order_by("-semester__school_year__start_year", "-semester__term")[:MAX_HISTORY_PARTICIPATIONS])
    rows = {}
    for row in (ParticipationSubject.objects.using(DB)
                .select_related("subject", "offering__subject", "offering__section__course", "instructor__profile")
                .filter(participation_id__in=[p.pk for p in participations])
                .order_by("participation_id", "subject__code")):
        rows.setdefault(row.participation_id, []).append(row)
    years = {}
    for p in sorted(participations, key=lambda p: (p.semester.school_year.start_year, p.semester.term)):
        year = p.semester.school_year
        entry = years.setdefault(year.pk, {"school_year_id": year.pk, "label": year.label,
                                           "start_year": year.start_year, "terms": {}})
        entry["terms"][p.semester.term] = _history_enrollment(p, rows.get(p.pk, []))
    return {"current_school_year_id": semester.school_year_id if semester is not None else None,
            "school_years": [{"school_year_id": y["school_year_id"], "label": y["label"], "start_year": y["start_year"],
                              "semesters": [{"term": term, "label": SemesterTerm(term).label,
                                             "enrollment": y["terms"].get(term)} for term in (1, 2)]}
                             for y in years.values()]}


def my_history(*, actor):
    """Own historical clearance and fee status (WF11-D17: available even while onboarding is required)."""
    auth = _read(actor)
    rows = (SemesterParticipation.objects.using(DB).select_related("semester__school_year", "course", "clearance",
                                                                    "fee_obligation")
            .filter(student=auth.account).order_by("-semester__school_year__start_year", "-semester__term")[:20])
    from apps.clearance.services import clearance_summary
    from apps.finance.obligations import obligation_summary
    return {"results": [{"semester": semester_ref(p.semester), "source": p.source, "year_level": p.year_level,
                         "course_code": p.course.code, "verification_basis": p.verification_basis,
                         "clearance": clearance_summary(getattr(p, "clearance", None)),
                         "fee": obligation_summary(getattr(p, "fee_obligation", None))} for p in rows]}
