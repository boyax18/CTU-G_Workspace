"""Instructor Subject Assignments (clearance.teaching_assignments.manage; AC-V05, 1 Dec 2026).

Eligibility is evaluated from the existing role-assignment services every time, never cached
across requests: an instructor must be a persisted, active, Approved, non-framework account whose
CURRENT eligible roles (apps.accounts.active_role_context.available_roles) include Instructor. No
separate instructor identity exists. An assignment whose instructor later becomes ineligible is never
auto-ended; it is reported ``eligible: false`` and the offering is not ready for Student onboarding
until a School Admin reassigns it.

Relationship rules: one subject has many class records (one per section and semester, natural key
semester/section/subject; never identified by a MIS code); one instructor teaches many subjects,
including the same subject in several sections; a class has AT MOST ONE current instructor (UNIQUE
offering/active_slot). Rows are never overwritten or deleted: reassignment ends the
current row and creates a new one in the same transaction; revocation ends it. Assignments are
refused for Closed/Archived semesters (a Deactivated semester can still be repaired). Existing clearance requirements keep the signatory resolved
at onboarding finalization (historical signed decisions are untouched; see docs for the pending
signatory reconciliation policy). This is NOT a section adviser appointment.

Subject assignment (``assign_subjects``, AC-V03/AC-V05, MT-05): the School Admin chooses an Instructor, a
School Year and Semester, a Class Section and several SUBJECTS of the section's curriculum for that
semester's term, each with the MIS CODE OF ITS CLASS. No offering is created by hand: under the section and
semester locks the service resolves the section's curriculum version, validates every subject (curriculum
membership, Active) and every class code, then reuses or creates each internal class record and creates the
teaching assignments in ONE transaction. An existing class keeps and reuses its recorded code (a different
code is refused, never applied); a new class, or a legacy class without a code, needs one. Codes are unique
per semester (UNIQUE(semester, mis_code), the column collation) and stored exactly as entered. Any invalid,
unavailable or already-assigned subject or any code conflict refuses the whole batch, leaving no class record,
code or assignment behind (nothing is silently reassigned). Writes need
WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED in addition to the base switch.

Class MIS code correction (``correct_mis_code``, MT-05): a School Admin may enter or correct the code of one
class while its semester is open and no Student record references it; afterwards the code is fixed
(``mis_code_locked``) so enrollment history and clearance records keep showing the original code. Replacing
or revoking an instructor never changes the class code.
"""

from django.db import DEFAULT_DB_ALIAS
from django.db.models import Count, Q

from apps.access_control.models import AccountRole
from apps.accounts.active_role_context import available_roles
from apps.accounts.fields import CurrentTimestamp
from apps.accounts.models import Account

from . import configuration, services
from .configuration import ConfigurationConflict, parse_id, parse_page, parse_search
from .models import (
    AssignmentStatus, DefinitionStatus, Section, Semester, Subject, SubjectOffering, TeachingAssignment,
)

DB = DEFAULT_DB_ALIAS
END_REASONS = frozenset({"instructor_unavailable", "assignment_error", "schedule_change"})
MAX_RESULTS = 20
MAX_BATCH = 30


def _full_name(account):
    profile = getattr(account, "profile", None)
    if profile is None:
        return None
    parts = [getattr(profile, f, None) for f in ("first_name", "middle_name", "last_name", "suffix")]
    name = " ".join(p.strip() for p in parts if isinstance(p, str) and p.strip())
    return name or None


def instructor_eligible(account_id):
    if type(account_id) is not int or account_id <= 0:
        return False
    account = Account.objects.using(DB).filter(pk=account_id).first()
    if (account is None or account.is_staff or account.is_superuser or not account.is_active
            or account.request_status != "Approved"):
        return False
    return any(role["role_name"] == "Instructor" for role in available_roles(account_id))


def instructor_ref(account):
    return {"account_id": account.pk, "ctug_id": account.school_id, "full_name": _full_name(account)}


def current_assignment(offering):
    return (TeachingAssignment.objects.using(DB).select_related("instructor__profile")
            .filter(offering=offering, status=AssignmentStatus.ACTIVE).first())


def assignment_payload(assignment, eligible=None):
    if eligible is None:
        eligible = instructor_eligible(assignment.instructor_id)
    return {"assignment_id": assignment.pk, "status": assignment.status,
            "instructor": instructor_ref(assignment.instructor), "eligible": eligible,
            "assigned_at": configuration._iso(assignment.assigned_at), "ended_at": configuration._iso(assignment.ended_at),
            "end_reason": assignment.end_reason}


def offering_ready_for_confirmation(offering):
    """WF-05.05 contract: True only with a MIS code and a current assignment whose instructor is eligible NOW."""
    assignment = current_assignment(offering)
    return (configuration.valid_mis_code(configuration.offering_mis_code(offering)) and assignment is not None
            and instructor_eligible(assignment.instructor_id))


def _semester(semester_id):
    semester = Semester.objects.using(DB).select_related("school_year").filter(pk=semester_id).first()
    if semester is None:
        raise services.AcademicPeriodNotFound()
    return semester


def workload(instructor_id, semester_id):
    rows = TeachingAssignment.objects.using(DB).filter(instructor_id=instructor_id, status=AssignmentStatus.ACTIVE,
                                                       offering__semester_id=semester_id)
    return {"offering_count": rows.count(),
            "subject_count": rows.values("offering__subject_id").distinct().count()}


def _instructor_accounts(q):
    qs = (Account.objects.using(DB).select_related("profile")
          .filter(is_active=True, request_status="Approved", is_staff=False, is_superuser=False,
                  pk__in=AccountRole.objects.using(DB).filter(role__role_name="Instructor", role__is_active=True)
                  .values("account_id"))
          .order_by("school_id", "pk"))
    if q:
        qs = qs.filter(Q(school_id__icontains=q) | Q(profile__first_name__icontains=q)
                       | Q(profile__last_name__icontains=q))
    return qs


def eligible_instructors(*, actor, q=None, semester_id=None):
    """Existing approved, active, eligible Instructor accounts (search by name or CTU-G ID)."""
    configuration.authorize_read(actor, "teaching")
    return _eligible_instructor_results(q, semester_id)


def eligible_advisers(*, actor, q=None):
    configuration.authorize_read(actor, "sections")
    return _eligible_instructor_results(q)


def _eligible_instructor_results(q, semester_id=None):
    q = parse_search(q)
    if semester_id is not None:
        semester_id = parse_id(semester_id, "semester_id")
    results = []
    for account in _instructor_accounts(q)[:MAX_RESULTS * 2]:
        if not instructor_eligible(account.pk):
            continue
        row = instructor_ref(account)
        if semester_id is not None:
            row["workload"] = workload(account.pk, semester_id)
        results.append(row)
        if len(results) == MAX_RESULTS:
            break
    return {"results": results}


def instructor_workloads(*, actor, semester_id, q=None, page=1):
    """Instructor list for one semester: eligible instructors and anyone currently assigned there."""
    configuration.authorize_read(actor, "teaching")
    semester = _semester(parse_id(semester_id, "semester_id"))
    q, page = parse_search(q), parse_page(page)
    assigned = (TeachingAssignment.objects.using(DB).filter(status=AssignmentStatus.ACTIVE, offering__semester=semester)
                .values("instructor_id").annotate(offerings=Count("pk"),
                                                  subjects=Count("offering__subject_id", distinct=True)))
    counts = {row["instructor_id"]: row for row in assigned}
    qs = (Account.objects.using(DB).select_related("profile")
          .filter(Q(pk__in=counts.keys()) | Q(pk__in=AccountRole.objects.using(DB).filter(
              role__role_name="Instructor", role__is_active=True).values("account_id")))
          .filter(is_staff=False, is_superuser=False).order_by("school_id", "pk"))
    if q:
        qs = qs.filter(Q(school_id__icontains=q) | Q(profile__first_name__icontains=q)
                       | Q(profile__last_name__icontains=q))

    def payload(account):
        row = counts.get(account.pk, {"offerings": 0, "subjects": 0})
        return {**instructor_ref(account), "eligible": instructor_eligible(account.pk),
                "offering_count": row["offerings"], "subject_count": row["subjects"]}
    rows = [a for a in qs if a.pk in counts or instructor_eligible(a.pk)]
    start = (page - 1) * configuration.PAGE_SIZE
    window = rows[start:start + configuration.PAGE_SIZE]
    return {"semester": configuration.semester_ref(semester), "results": [payload(a) for a in window], "page": page,
            "page_size": configuration.PAGE_SIZE, "has_next": len(rows) > start + configuration.PAGE_SIZE,
            "total": len(rows), "features": configuration.feature_flags()}


def instructor_offerings(*, actor, semester_id, instructor_account_id):
    """The current assignments of one instructor in one semester (both interfaces read these rows)."""
    configuration.authorize_read(actor, "teaching")
    semester = _semester(parse_id(semester_id, "semester_id"))
    instructor = Account.objects.using(DB).select_related("profile").filter(
        pk=parse_id(instructor_account_id, "instructor_account_id")).first()
    if instructor is None:
        raise services.AcademicPeriodNotFound()
    offerings = (configuration._offerings_qs().filter(
        semester=semester, teaching_assignments__status=AssignmentStatus.ACTIVE,
        teaching_assignments__instructor=instructor)
        .order_by("subject__code", "section__year_level", "section__section_letter"))
    eligible = instructor_eligible(instructor.pk)
    return {"semester": configuration.semester_ref(semester), "instructor": {**instructor_ref(instructor),
                                                                             "eligible": eligible,
                                                                             **workload(instructor.pk, semester.pk)},
            "results": [configuration.offering_payload(o, eligible=eligible) for o in offerings]}


def _locked_offering(offering_id):
    offering = SubjectOffering.objects.using(DB).select_for_update().select_related("semester").filter(
        pk=offering_id).first()
    if offering is None:
        raise services.AcademicPeriodNotFound()
    if offering.semester.status not in configuration.OPEN_FOR_ASSIGNMENTS:
        raise ConfigurationConflict("period_closed")  # historical teaching history is preserved as is
    active = list(TeachingAssignment.objects.using(DB).select_for_update()
                  .filter(offering=offering, status=AssignmentStatus.ACTIVE).order_by("assignment_id"))
    return offering, (active[0] if active else None)


def _end(auth, assignment, reason):
    TeachingAssignment.objects.using(DB).filter(pk=assignment.pk, status=AssignmentStatus.ACTIVE).update(
        status=AssignmentStatus.ENDED, active_slot=None, ended_at=CurrentTimestamp(), ended_by=auth.account,
        end_reason=reason)


def _guard_requirements(offering, next_instructor_id):
    """AC-R05 fail-closed guard. The clearance model has no audited responsibility-transfer mechanism,
    so an assignment change is refused while any unresolved subject-instructor requirement of the
    offering would be left with a signatory who is not the offering's (next) active instructor. A
    reassignment back to that signatory, or a change after every requirement is Signed, is allowed;
    signatory IDs are never rewritten. Revocation (``next_instructor_id`` None) leaves nobody, so it
    is refused while any unresolved requirement exists. Locks follow the offering/assignment locks."""
    from apps.clearance.services import unresolved_instructor_requirements
    rows = unresolved_instructor_requirements(offering.pk, lock=True)
    stranded = [r for r in rows if r["signatory_id"] != next_instructor_id]
    if stranded:
        raise ConfigurationConflict("unresolved_requirements",
                                    [configuration.offering_mis_code(offering) or offering.subject.code,
                                     str(len(stranded))])


def lock_eligible_instructor(instructor_id):
    if not Account.objects.using(DB).select_for_update().filter(pk=instructor_id).exists():
        raise services.AcademicPeriodNotFound()
    if not instructor_eligible(instructor_id):
        raise ConfigurationConflict("instructor_ineligible")


def _label(offering):
    return configuration.offering_mis_code(offering) or offering.subject.code


def parse_subject_items(raw):
    """``subjects``: 1-30 objects ``{"subject_id": int, "mis_code": str | null}``; each subject once. A blank or
    null ``mis_code`` means "use the class's recorded code" (refused later when the class has none)."""
    if type(raw) is not list or not 1 <= len(raw) <= MAX_BATCH:
        configuration._invalid("subjects")
    items = []
    for item in raw:
        if type(item) is not dict or set(item) != {"subject_id", "mis_code"}:
            configuration._invalid("subjects")
        subject_id = item["subject_id"]
        if type(subject_id) is not int or not 1 <= subject_id <= configuration.MAX_ID:
            configuration._invalid("subjects")
        items.append((subject_id, configuration.parse_mis_code(item["mis_code"], required=False)))
    if len({subject_id for subject_id, _ in items}) != len(items):
        configuration._invalid("subjects", "duplicate")
    return items


def _locked_section(section_id):
    section = Section.objects.using(DB).select_for_update().select_related("course").filter(pk=section_id).first()
    if section is None:
        raise services.AcademicPeriodNotFound()
    if section.status != DefinitionStatus.ACTIVE or section.course.status != DefinitionStatus.ACTIVE:
        raise ConfigurationConflict("not_available")
    return section


def assign_subjects(*, actor, instructor_account_id, school_year_id, semester_id, section_id, subjects):
    """AC-V05 / MT-05: assign several curriculum SUBJECTS of one class section to one eligible Instructor,
    each with the MIS code of its class.

    All or nothing: the section (then semester, instructor, curriculum, subjects and class records) is
    locked, every subject and class code is validated, and only then are the missing internal class records
    created (with their codes), legacy classes without a code completed, and the assignments written.
    Concurrent requests for the same section serialize on the section lock and every class write of one
    semester on the semester lock; the natural key, UNIQUE(semester, mis_code) and UNIQUE(offering,
    active_slot) remain the database backstop."""
    instructor_id = parse_id(instructor_account_id, "instructor_account_id")
    school_year_id = parse_id(school_year_id, "school_year_id")
    semester_id = parse_id(semester_id, "semester_id")
    section_id = parse_id(section_id, "section_id")
    items = parse_subject_items(subjects)
    subject_ids = [subject_id for subject_id, _ in items]
    given_codes = dict(items)

    def apply(auth):
        section = _locked_section(section_id)
        semester = Semester.objects.using(DB).select_for_update().filter(pk=semester_id).first()
        if semester is None:
            raise services.AcademicPeriodNotFound()
        if semester.school_year_id != school_year_id:
            raise ConfigurationConflict("period_mismatch")
        if semester.status not in configuration.OPEN_FOR_ASSIGNMENTS:
            raise ConfigurationConflict("period_closed")
        lock_eligible_instructor(instructor_id)
        curriculum = configuration.resolve_curriculum(semester, section, lock=True)
        subjects = {s.pk: s for s in Subject.objects.using(DB).select_for_update().filter(pk__in=subject_ids)
                    .order_by("subject_id")}
        if len(subjects) != len(subject_ids):
            raise services.AcademicPeriodNotFound()
        entries = {e.subject_id: e for e in configuration._plan_entries(curriculum, section, semester)}
        outside = [subjects[i].code for i in subject_ids if i not in entries]
        if outside:
            raise ConfigurationConflict("not_in_curriculum", outside)
        inactive = [subjects[i].code for i in subject_ids if subjects[i].status != DefinitionStatus.ACTIVE]
        if inactive:
            raise ConfigurationConflict("not_available", inactive)
        existing = {o.subject_id: o for o in SubjectOffering.objects.using(DB).select_for_update()
                    .select_related("subject").filter(semester=semester, section=section, subject_id__in=subject_ids)
                    .order_by("offering_id")}
        taken = list(TeachingAssignment.objects.using(DB).select_for_update().select_related("offering__subject")
                     .filter(offering__in=list(existing.values()), status=AssignmentStatus.ACTIVE)
                     .order_by("assignment_id"))
        if taken:
            raise ConfigurationConflict("already_assigned", [_label(t.offering) for t in taken])
        new_codes = _class_codes(semester, subjects, subject_ids, existing, given_codes)
        for offering in existing.values():
            _guard_requirements(offering, instructor_id)
        created = []
        for subject_id in subject_ids:
            offering = existing.get(subject_id)
            if offering is None:
                entry = entries[subject_id]
                offering = SubjectOffering.objects.using(DB).create(
                    semester=semester, section=section, curriculum_subject=entry, subject_id=subject_id,
                    mis_code=new_codes[subject_id], created_by=auth.account)
                configuration.audit(auth, "academic.offering.create", "offering", offering.pk, None,
                                    {"semester_id": semester.pk, "section_id": section.pk,
                                     "curriculum_subject_id": entry.pk, "subject_id": subject_id,
                                     "mis_code": offering.mis_code, "source": "instructor_subject_assignment",
                                     "semester_status": semester.status})
            elif subject_id in new_codes:  # a legacy class without a code: its code is entered once
                _store_code(auth, offering, new_codes[subject_id])
            row = TeachingAssignment.objects.using(DB).create(offering=offering, instructor_id=instructor_id,
                                                              active_slot=1, assigned_by=auth.account)
            configuration.audit(auth, "academic.teaching.assign", "offering", offering.pk, None,
                                {"assignment_id": row.pk, "instructor_account_id": instructor_id,
                                 "subject_id": subject_id, "batch": True})
            created.append(offering.pk)
        return created
    ids = configuration.write(actor, "teaching", apply)
    rows = {o.pk: o for o in configuration._offerings_qs().filter(pk__in=ids)}
    return {"assigned": len(ids), "results": [configuration.offering_payload(rows[i]) for i in ids]}


def _class_codes(semester, subjects, subject_ids, existing, given_codes):
    """MT-05: decide the code of every class in the batch (all checks before any write).

    An existing class with a code keeps it (an omitted or identical code reuses it; a different one is refused
    with ``mis_code_recorded``). A new class, or a legacy class without a code, needs a code
    (``mis_code_missing``); a legacy class referenced by a Student record cannot receive one
    (``mis_code_locked``). New codes must differ from each other and from every class code of the semester,
    compared with the column collation like UNIQUE(semester, mis_code) (``mis_code_exists``). Returns
    ``{subject_id: code}`` for the classes whose code is written now."""
    missing, recorded, locked, new_codes = [], [], [], {}
    for subject_id in subject_ids:
        offering, given = existing.get(subject_id), given_codes[subject_id]
        code = subjects[subject_id].code
        if offering is not None and offering.mis_code is not None:
            if given is not None and given != offering.mis_code:
                recorded.append(code)
        elif given is None:
            missing.append(code)
        elif offering is not None and configuration.offering_student_referenced(offering.pk):
            locked.append(code)
        else:
            new_codes[subject_id] = given
    for reason, codes in (("mis_code_recorded", recorded), ("mis_code_missing", missing), ("mis_code_locked", locked)):
        if codes:
            raise ConfigurationConflict(reason, codes)
    folded = {}
    for value in new_codes.values():
        folded.setdefault(value.casefold(), []).append(value)
    repeated = [values[0] for values in folded.values() if len(values) > 1]
    if repeated:
        raise ConfigurationConflict("mis_code_exists", repeated)
    used = list(SubjectOffering.objects.using(DB).filter(semester=semester, mis_code__in=list(new_codes.values()))
                .order_by("mis_code").values_list("mis_code", flat=True))
    if used:
        raise ConfigurationConflict("mis_code_exists", used)
    return new_codes


def _store_code(auth, offering, code):
    """Write a class's MIS code (the caller holds the class and semester locks and checked every rule)."""
    before = offering.mis_code
    changed = SubjectOffering.objects.using(DB).filter(
        pk=offering.pk, **({"mis_code__isnull": True} if before is None else {"mis_code": before})).update(mis_code=code)
    if changed != 1:
        raise ConfigurationConflict("assignment_changed")
    offering.mis_code = code
    configuration.audit(auth, "academic.offering.mis_code", "offering", offering.pk, {"mis_code": before},
                        {"mis_code": code})


def correct_mis_code(*, actor, offering_id, mis_code, expected_mis_code):
    """MT-05: enter or correct the MIS code of ONE class while no Student record references it.

    ``expected_mis_code`` is the code the School Admin saw (None when it was missing); if the class changed
    meanwhile nothing happens (``assignment_changed``). Refused for Closed/Archived semesters
    (``period_closed``), once any Enrollment Verification selection, finalized enrollment or clearance
    requirement references the class (``mis_code_locked``), and when another class of the semester uses the
    code (``mis_code_exists``, column collation). Instructor assignments are not touched."""
    offering_id = parse_id(offering_id, "offering_id")
    code = configuration.parse_mis_code(mis_code)
    if expected_mis_code is not None and (type(expected_mis_code) is not str or not 1 <= len(expected_mis_code) <= 20):
        configuration._invalid("expected_mis_code")

    def apply(auth):
        offering, _current = _locked_offering(offering_id)
        if offering.mis_code != expected_mis_code:
            raise ConfigurationConflict("assignment_changed")
        if offering.mis_code == code:
            raise ConfigurationConflict("no_change")
        if configuration.offering_student_referenced(offering.pk):
            raise ConfigurationConflict("mis_code_locked")
        if SubjectOffering.objects.using(DB).filter(semester_id=offering.semester_id, mis_code=code).exclude(
                pk=offering.pk).exists():
            raise ConfigurationConflict("mis_code_exists", [code])
        _store_code(auth, offering, code)
        return offering.pk
    pk = configuration.write(actor, "teaching", apply)
    return configuration.offering_payload(configuration._offerings_qs().get(pk=pk))


def _semester_and_section(semester_id, section_id):
    semester = _semester(parse_id(semester_id, "semester_id"))
    section = Section.objects.using(DB).select_related("course").filter(pk=parse_id(section_id, "section_id")).first()
    if section is None:
        raise services.AcademicPeriodNotFound()
    return semester, section


def subject_options(*, actor, semester_id, section_id, q=None):
    """The section's curriculum subjects for the semester's term, searchable by subject code, title or the MIS
    code of an existing class, each with its current state: ``available``, ``assigned`` (with the instructor)
    or ``unavailable`` (inactive subject). ``mis_code`` is the class's recorded code when the class already
    exists (reused, read-only) and null otherwise (entered in the batch); ``mis_code_locked`` marks a legacy
    class without a code that Student records already reference. ``blocker`` explains an empty choice."""
    configuration.authorize_read(actor, "teaching")
    semester, section = _semester_and_section(semester_id, section_id)
    q, mis_match = configuration.mis_search_terms(q)
    body = {"semester": configuration.semester_ref(semester), "section": configuration.section_ref(section),
            "curriculum": None, "blocker": None, "results": [], "features": configuration.feature_flags()}
    if semester.status not in configuration.OPEN_FOR_ASSIGNMENTS:
        body["blocker"] = "period_closed"
    elif section.status != DefinitionStatus.ACTIVE or section.course.status != DefinitionStatus.ACTIVE:
        body["blocker"] = "not_available"
    try:
        curriculum = configuration.resolve_curriculum(semester, section)
    except ConfigurationConflict as exc:
        body["blocker"] = body["blocker"] or exc.reason
        return body
    body["curriculum"] = {"curriculum_id": curriculum.pk, "label": curriculum.label}
    entries = configuration._plan_entries(curriculum, section, semester)
    section_classes = SubjectOffering.objects.using(DB).filter(semester=semester, section=section)
    if q:
        match = Q(subject__code__icontains=q) | Q(subject__title__icontains=q)
        if mis_match:
            match |= Q(subject_id__in=section_classes.filter(mis_match).values("subject_id"))
        entries = entries.filter(match)
    classes = {o.subject_id: o for o in section_classes}
    active = {a.offering_id: a for a in TeachingAssignment.objects.using(DB).select_related("instructor__profile")
              .filter(offering__in=list(classes.values()), status=AssignmentStatus.ACTIVE)}
    for entry in entries:
        subject = entry.subject
        offering = classes.get(subject.pk)
        assignment = active.get(offering.pk) if offering is not None else None
        problem = "inactive" if subject.status != DefinitionStatus.ACTIVE else None
        if (problem is None and offering is not None and offering.mis_code is None
                and configuration.offering_student_referenced(offering.pk)):
            problem = "mis_code_locked"
        state = "assigned" if assignment is not None else "unavailable" if problem else "available"
        body["results"].append({**configuration.subject_ref(subject),
                                "mis_code": offering.mis_code if offering is not None else None,
                                "curriculum_subject_id": entry.pk, "state": state, "problem": problem,
                                "offering_id": offering.pk if offering is not None else None,
                                "instructor": instructor_ref(assignment.instructor) if assignment else None})
    return body


def assignment_sections(*, actor, q=None):
    """Searchable Active class sections of Active courses for the assignment form (names only)."""
    configuration.authorize_read(actor, "teaching")
    q = parse_search(q)
    qs = (Section.objects.using(DB).select_related("course")
          .filter(status=DefinitionStatus.ACTIVE, course__status=DefinitionStatus.ACTIVE)
          .order_by("course__code", "year_level", "section_letter", "section_id"))
    if q:
        qs = configuration._section_search(qs, q)
    return {"results": [configuration.section_ref(s) for s in qs[:MAX_RESULTS * 2]]}


def list_subject_assignments(*, actor, semester_id, section_id=None, q=None, assignment=None, page=1):
    """The Instructor Subject Assignments table: one row per class of the semester (Instructor, MIS code,
    subject code, title, class section). Search covers the class MIS code, subject code, title, course code and
    instructor name or CTU-G ID; ``assignment`` filters assigned / unassigned classes."""
    configuration.authorize_read(actor, "teaching")
    semester = _semester(parse_id(semester_id, "semester_id"))
    page = parse_page(page)
    q, mis_match = configuration.mis_search_terms(q)
    if assignment is not None and assignment not in configuration.ASSIGNMENT_FILTERS:
        configuration._invalid("assignment")
    base = configuration._offerings_qs().filter(semester=semester)
    if section_id is not None:
        base = base.filter(section_id=parse_id(section_id, "section_id"))
    if q:
        base = base.filter(mis_match | Q(subject__code__icontains=q) | Q(subject__title__icontains=q)
                           | Q(section__course__code__icontains=q)
                           | Q(pk__in=configuration._teacher_matches(q, AssignmentStatus.ACTIVE)))
    counts = {"total": base.count(), "assigned": configuration._assignment_filter(base, "assigned").count()}
    counts["unassigned"] = counts["total"] - counts["assigned"]
    qs = configuration._assignment_filter(base, assignment) if assignment else base
    qs = qs.order_by("section__course__code", "section__year_level", "section__section_letter", "subject__code",
                     "offering_id")
    return configuration._listing(qs, page, configuration.offering_payload, semester=configuration.semester_ref(semester),
                                  counts=counts, features=configuration.feature_flags())


def assign_instructor(*, actor, offering_id, instructor_account_id, expected_assignment_id):
    """Assign or REASSIGN one offering's instructor. ``expected_assignment_id`` is the current
    assignment the School Admin saw (None when none); if it changed, nothing happens."""
    offering_id = parse_id(offering_id, "offering_id")
    instructor_id = parse_id(instructor_account_id, "instructor_account_id")
    if expected_assignment_id is not None:
        expected_assignment_id = parse_id(expected_assignment_id, "expected_assignment_id")

    def apply(auth):
        offering, current = _locked_offering(offering_id)
        if (current.pk if current else None) != expected_assignment_id:
            raise ConfigurationConflict("assignment_changed")
        if current is not None and current.instructor_id == instructor_id:
            raise ConfigurationConflict("no_change")
        lock_eligible_instructor(instructor_id)
        _guard_requirements(offering, instructor_id)
        if current is not None:
            _end(auth, current, "replaced")
        created = TeachingAssignment.objects.using(DB).create(
            offering=offering, instructor_id=instructor_id, active_slot=1, assigned_by=auth.account)
        configuration.audit(auth, "academic.teaching.assign", "offering", offering.pk,
                            {"assignment_id": current.pk, "instructor_account_id": current.instructor_id}
                            if current else None,
                            {"assignment_id": created.pk, "instructor_account_id": instructor_id})
        return offering.pk
    pk = configuration.write(actor, "teaching", apply)
    return configuration.offering_payload(configuration._offerings_qs().get(pk=pk))


def end_assignment(*, actor, offering_id, expected_assignment_id, reason_code):
    """Revoke the current assignment (kept as Ended history)."""
    offering_id = parse_id(offering_id, "offering_id")
    expected_assignment_id = parse_id(expected_assignment_id, "expected_assignment_id")
    if type(reason_code) is not str or reason_code not in END_REASONS:
        raise services.AcademicPeriodInvalid({"reason_code": "invalid"})

    def apply(auth):
        offering, current = _locked_offering(offering_id)
        if current is None or current.pk != expected_assignment_id:
            raise ConfigurationConflict("assignment_changed")
        _guard_requirements(offering, None)
        _end(auth, current, reason_code)
        configuration.audit(auth, "academic.teaching.end", "offering", offering.pk,
                            {"assignment_id": current.pk, "instructor_account_id": current.instructor_id},
                            {"assignment_id": current.pk, "status": "Ended", "end_reason": reason_code})
        return offering.pk
    pk = configuration.write(actor, "teaching", apply)
    return configuration.offering_payload(configuration._offerings_qs().get(pk=pk))


def assignment_history(*, actor, offering_id):
    configuration.authorize_read(actor, "teaching")
    offering = SubjectOffering.objects.using(DB).filter(pk=parse_id(offering_id, "offering_id")).first()
    if offering is None:
        raise services.AcademicPeriodNotFound()
    rows = (TeachingAssignment.objects.using(DB).select_related("instructor__profile")
            .filter(offering=offering).order_by("-assignment_id")[:50])
    return {"offering_id": offering.pk, "results": [assignment_payload(a) for a in rows]}
