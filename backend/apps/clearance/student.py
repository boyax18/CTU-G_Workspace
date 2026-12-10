"""CL-03 My clearance, CL-05 Request clearance and the WF-06.05 clearance document (the Student's own records).

Authorization (apps.clearance.access): the default-off WORKSPACE_CLEARANCE_STUDENT_ENABLED; the selected, genuine
Student context; ``clearance.requests.self.read`` to read (every period of the Student's own record, including Closed
and Archived semesters and earlier School Years) and ``clearance.requests.self.submit`` to request. Ownership is decided
from the authenticated account: another Student's clearance is reported exactly like an unknown one (404).

A clearance exists only after the Enrollment Verification is finalized (apps.academic.onboarding), so My clearance is
available from that moment regardless of settlement. Requesting needs the valid settlement as well.

Request clearance submits, in one durable transaction, every manual requirement whose derived state is Available or
Rejected-and-unblocked (subject Instructors, Computer Lab In-charge, Organization Adviser, Class Adviser), or exactly the
listed ones. Pending and Signed requirements are never duplicated (UNIQUE(requirement, current_slot)); Student and
Treasurer signatures are automatic; the Department Chairperson request is created automatically when everything before
it is signed (a rejected Chairperson request may be resubmitted). Archived semesters are protected; Closed semesters
stay actionable.

The document payload is the single record both printed copies, the downloaded PDF and the print render from: the
participation's course, year and section, the subject list of the clearance, and, for every signed line, the approval's
stored signer name and the exact signature version bound to that approval (never the signatory's current assignment or
current signature). Download and printing are offered only for a Cleared clearance.

Historical integrity (clearance.0007): the final approval that completes a clearance also captures, in the same
transaction, a ``ClearanceDocumentSnapshot`` of what no other immutable record preserves (the Student's printed name
and CTU-G ID, the course, year and section line, and the printed names of lines approved before clearance.0006). A
Cleared document and the Cleared My clearance header render from it, so later changes to the account, profile, course,
signatory assignments or signatures never change a completed document. Subject codes and titles stay locked by
Academic Configuration once a class uses them; signer names and signature versions stay in each approval.

INT-02 (clearance.0008): every completion is also recorded as a ``ClearanceCompletion`` (final approval, time, the
exact approval of each line, the captured identity). A payment reversal that unsettles the fee invalidates the
current completion and returns the clearance to Uncleared (apps.clearance.reconciliation); My clearance then reports
``correction.required`` with the reversal reference, and a new completion needs the ordinary workflow again. The
current document renders from the currently valid completion only; an earlier completion's document stays available
to its Student as historical evidence (``completion`` set, ``valid`` false, never downloadable as current evidence),
rendered from that completion's own approvals and identity.
"""

from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction

from apps.academic.configuration import semester_ref
from apps.academic.models import Semester, SemesterParticipation, SemesterStatus
from apps.academic.teaching import _full_name
from apps.signatures.models import ConsentPurpose, Signature, SigningConsent
from apps.signatures.signing import SigningRefused, signoff_signature_image

from . import access, automatic, progress
from .access import ClearanceConflict, ClearanceInvalid, ClearanceNotFound
from . import reconciliation
from .models import (
    ClearanceCompletion, ClearanceDocumentSnapshot, ClearanceRequest, ClearanceStatus, RequestOrigin, RequestStatus,
    RequirementKind, RequirementSignoff, RequirementStatus, SemesterClearance, SnapshotSource,
)

DB = DEFAULT_DB_ALIAS
K = RequirementKind
MAX_PERIODS = 40
MAX_IDS = 40
MINIMUM_ROWS = 9
TERMS = {1: "1st", 2: "2nd"}
LEFT_BLOCKS = ((K.TREASURER_FEE, "ORGANIZATION TREASURER"), (K.COMPUTER_LAB, "COMPUTER LAB IN-CHARGE"),
               (K.CLASS_ADVISER, "CLASS ADVISER"))
RIGHT_BLOCKS = ((K.STUDENT_SIGNATURE, "STUDENT'S SIGNATURE"), (K.ORGANIZATION_ADVISER, "ORGANIZATION ADVISER"),
                (K.DEPARTMENT_CHAIRPERSON, "DEPARTMENT CHAIRPERSON"))


def parse_id(raw, field):
    if type(raw) is str and raw.isascii() and raw.isdigit() and len(raw) <= 10:
        raw = int(raw)
    if type(raw) is not int or not 1 <= raw <= 2_147_483_647:
        raise ClearanceInvalid({field: "invalid"})
    return raw


def parse_ids(raw, field):
    if raw is None:
        return None
    if type(raw) is not list or not 1 <= len(raw) <= MAX_IDS:
        raise ClearanceInvalid({field: "invalid"})
    ids = [parse_id(value, field) for value in raw]
    if len(set(ids)) != len(ids):
        raise ClearanceInvalid({field: "invalid"})
    return ids


def _authorize_read(actor):
    return access.authorize(actor, (access.SELF_READ,), gate=access.student_enabled, student=True)


def _own(account, clearance_id):
    clearance = (SemesterClearance.objects.using(DB).select_related("semester__school_year")
                 .filter(pk=clearance_id, student=account).first())
    if clearance is None:
        raise ClearanceNotFound()
    return clearance


def _participation(clearance):
    return (SemesterParticipation.objects.using(DB).select_related("course", "section__course", "student__profile")
            .get(pk=clearance.participation_id))


def document_name(account):
    """The original clearance's "(Name of Student)" line: LAST, FIRST MIDDLE in capitals."""
    profile = getattr(account, "profile", None)
    if profile is None:
        return account.school_id
    first = " ".join(p.strip() for p in (profile.first_name, profile.middle_name) if isinstance(p, str) and p.strip())
    last = " ".join(p.strip() for p in (profile.last_name, profile.suffix) if isinstance(p, str) and p.strip())
    return (f"{last}, {first}" if first and last else (first or last or account.school_id)).upper()


def course_year_section(participation):
    if participation.section_id:
        return participation.section.display_name
    return f"{participation.course.code} - {participation.year_level}"


def _treasurer_reason(requirement, settle):
    if requirement.status == RequirementStatus.SIGNED:
        return None
    if not settle["valid"]:
        return "settlement_required"
    evidence = settle["evidence"]
    if not evidence or not evidence["treasurer"] or evidence["treasurer"]["account_id"] is None:
        return "signatory_unresolved"
    return "awaiting_automatic_signature"


def snapshot_of(clearance):
    """The currently valid completion's captured identity (None while Uncleared, or for a record without one).

    The completion row (clearance.0008) carries the identity captured with THAT completion; the first completion's
    ``ClearanceDocumentSnapshot`` is the fallback for a record completed before it was recorded."""
    if clearance.status != ClearanceStatus.CLEARED:
        return None
    return (ClearanceCompletion.objects.using(DB).filter(clearance_id=clearance.pk, valid_slot=1).first()
            or ClearanceDocumentSnapshot.objects.using(DB).filter(clearance_id=clearance.pk).first())


def _identity(participation, snapshot):
    if snapshot is not None:
        return {"name": snapshot.student_name, "ctug_id": snapshot.ctug_id,
                "course_year_section": snapshot.course_year_section}
    return {"name": document_name(participation.student), "ctug_id": participation.student.school_id,
            "course_year_section": course_year_section(participation)}


def _record(snapshot):
    return {"source": snapshot.source, "captured_at": progress.iso(snapshot.captured_at)} if snapshot else None


def detail(clearance, account, *, can_submit):
    semester = clearance.semester
    participation = _participation(clearance)
    snapshot = snapshot_of(clearance)
    requirements, requests = progress.load(clearance)
    settle = progress.settlement(clearance)
    archived = semester.status == SemesterStatus.ARCHIVED
    states = progress.evaluate(clearance, requirements=requirements, requests=requests, settled=settle["valid"],
                               participation=participation, archived=archived)
    signoffs = progress.current_signoffs(r.pk for r in requirements)
    rows = progress.requirement_rows(clearance, requirements=requirements, requests=requests, states=states,
                                     signoffs=signoffs, names=snapshot.printed_names if snapshot else None)
    identity = _identity(participation, snapshot)
    by_kind = {r.kind: r for r in requirements if progress.counted(r)}
    student_req, treasurer_req = by_kind.get(K.STUDENT_SIGNATURE), by_kind.get(K.TREASURER_FEE)
    for row in rows:
        if row["kind"] == K.TREASURER_FEE and treasurer_req is not None:
            row["reason"] = _treasurer_reason(treasurer_req, settle) if row["state"] != progress.SIGNED else None
        elif row["kind"] == K.STUDENT_SIGNATURE and row["state"] != progress.SIGNED:
            row["reason"] = "period_archived" if archived else "awaiting_automatic_signature"
    consent = SigningConsent.objects.using(DB).filter(account=account, purpose=ConsentPurpose.CLEARANCE_STUDENT,
                                                      active_slot=1).exists()
    signature = Signature.objects.using(DB).filter(account=account, is_active=True).exists()
    requestable = [row["requirement_id"] for row in rows if row["requestable"]]
    counted_rows = [row for row in rows if row["state"] not in (progress.SUPERSEDED, progress.LEGACY)]
    correction = reconciliation.correction_state(clearance)
    return {
        "clearance_id": clearance.pk, "status": clearance.status, "cleared_at": progress.iso(clearance.cleared_at),
        "created_at": progress.iso(clearance.created_at), "semester": semester_ref(semester),
        "student": identity, "record": _record(snapshot),
        "settlement": {k: v for k, v in settle.items() if k != "evidence"},
        "progress": progress.progress_counts(requirements, states),
        "requirements": rows,
        "outstanding": [row for row in counted_rows if row["state"] != progress.SIGNED],
        "history": [row for row in rows if row["state"] in (progress.SUPERSEDED, progress.LEGACY)],
        "request": {"allowed": can_submit and not archived and clearance.status == ClearanceStatus.UNCLEARED
                    and bool(requestable), "requirement_ids": requestable},
        "automatic": {
            "student": {"signed": bool(student_req and student_req.status == RequirementStatus.SIGNED),
                        "consent": consent, "signature": signature},
            "treasurer": {"signed": bool(treasurer_req and treasurer_req.status == RequirementStatus.SIGNED),
                          "reason": _treasurer_reason(treasurer_req, settle) if treasurer_req else None,
                          "rule": settle["rule"]},
        },
        "document": {"downloadable": clearance.status == ClearanceStatus.CLEARED},
        "correction": correction,
        "completions": reconciliation.completion_rows(clearance),
    }


def _period_row(clearance):
    return {"clearance_id": clearance.pk, "status": clearance.status, "semester": semester_ref(clearance.semester)}


def my_clearance(*, actor, clearance_id=None):
    auth = _authorize_read(actor)
    from apps.academic.onboarding import active_semester
    rows = list(SemesterClearance.objects.using(DB).select_related("semester__school_year")
                .filter(student=auth.account)
                .order_by("-semester__school_year__start_year", "-semester__term")[:MAX_PERIODS])
    active = active_semester()
    selected = None
    if clearance_id is not None:
        selected = _own(auth.account, parse_id(clearance_id, "clearance_id"))
    elif rows:
        selected = next((row for row in rows if active is not None and row.semester_id == active.pk), rows[0])
    can_submit = access.allowed(access.authorize, actor, (access.SELF_SUBMIT,), gate=access.student_enabled,
                                student=True)
    return {
        "periods": [_period_row(row) for row in rows],
        "active_semester": semester_ref(active) if active is not None else None,
        "active_finalized": bool(active is not None and any(row.semester_id == active.pk for row in rows)),
        "clearance": detail(selected, auth.account, can_submit=can_submit) if selected is not None else None,
    }


def request_clearance(*, actor, clearance_id, requirement_ids=None):
    """CL-05: one action submits every eligible manual requirement (or exactly the listed requestable ones)."""
    clearance_id = parse_id(clearance_id, "clearance_id")
    wanted = parse_ids(requirement_ids, "requirement_ids")
    codes = (access.SELF_READ, access.SELF_SUBMIT)
    auth = access.authorize(actor, codes, gate=access.student_enabled, student=True)
    peek = (SemesterClearance.objects.using(DB).filter(pk=clearance_id, student=auth.account)
            .values("semester_id", "participation_id").first())
    if peek is None:
        raise ClearanceNotFound()
    obligation_id = automatic._obligation_id(peek["participation_id"])
    from apps.finance.models import FeeObligation
    submitted = []
    try:
        with transaction.atomic(using=DB, durable=True):
            auth = access.lock_and_authorize(actor, codes, gate=access.student_enabled, student=True)
            semester = Semester.objects.using(DB).select_for_update().get(pk=peek["semester_id"])
            obligation = (FeeObligation.objects.using(DB).select_for_update().filter(pk=obligation_id).first()
                          if obligation_id else None)
            clearance = (SemesterClearance.objects.using(DB).select_for_update()
                         .filter(pk=clearance_id, student=auth.account).first())
            if clearance is None:
                raise ClearanceNotFound()
            if semester.status in (SemesterStatus.ARCHIVED, SemesterStatus.DRAFT):
                raise ClearanceConflict("period_archived")
            if clearance.status != ClearanceStatus.UNCLEARED:
                raise ClearanceConflict("already_cleared")
            requirements, requests = progress.load(clearance, lock=True)
            settle = progress.settlement(clearance, obligation)
            if not settle["valid"]:
                raise ClearanceConflict("settlement_required")
            participation = SemesterParticipation.objects.using(DB).select_related("section").get(
                pk=clearance.participation_id)
            states = progress.evaluate(clearance, requirements=requirements, requests=requests, settled=True,
                                       participation=participation, archived=False)
            eligible = [r for r in requirements if r.kind in progress.REQUESTABLE_KINDS and states[r.pk][2]]
            if wanted is not None:
                chosen = [r for r in requirements if r.pk in wanted]
                if len(chosen) != len(wanted) or any(r not in eligible for r in chosen):
                    raise ClearanceConflict("not_requestable")
            else:
                chosen = eligible
            if not chosen:
                raise ClearanceConflict("nothing_to_request")
            for requirement in chosen:
                history = sorted((q for q in requests if q.requirement_id == requirement.pk), key=lambda q: q.attempt)
                if requirement.kind == progress.FINAL_KIND and (not history or history[-1].status != RequestStatus.REJECTED):
                    # never requested, or its approval was invalidated by a payment reversal: the automatic attempt
                    if automatic.ensure_final_request(clearance, requirements, requests, True, participation) == "created":
                        submitted.append(requirement.pk)
                    continue
                row = ClearanceRequest.objects.using(DB).create(
                    clearance=clearance, requirement=requirement, attempt=max((q.attempt for q in history), default=0) + 1,
                    origin=RequestOrigin.STUDENT, signatory_id=requirement.signatory_id, submitted_by=auth.account,
                    submitted_role_id=auth.acting_role_id)
                requests.append(row)
                submitted.append(requirement.pk)
    except IntegrityError as exc:  # UNIQUE(requirement, current_slot | attempt): a concurrent submission won
        raise ClearanceConflict("state_changed") from exc
    automatic.safely(clearance_id, auth.account)  # recovery: due automatic signatures and the final request
    return {"submitted": submitted, "clearance": my_clearance(actor=actor, clearance_id=clearance_id)["clearance"]}


def recover(*, actor, clearance_id):
    """Idempotent recovery of the Student's own due automatic signatures (and the automatic final request)."""
    auth = _authorize_read(actor)
    clearance = _own(auth.account, parse_id(clearance_id, "clearance_id"))
    outcome = automatic.reconcile(clearance.pk, triggered_by=auth.account) or {}
    return {"outcome": outcome, "clearance": my_clearance(actor=actor, clearance_id=clearance.pk)["clearance"]}


# ---- WF-06.05 document ------------------------------------------------------------------------------------------

def _line(requirement, signoffs, fallback=None):
    if requirement is None:
        return {"name": fallback, "signoff_id": None}
    signoff = signoffs.get(requirement.pk)
    if signoff is not None:
        return {"name": progress.person(signoff.signer, signoff.signer_name), "signoff_id": signoff.pk}
    name = progress.person(requirement.signatory) if requirement.signatory_id else None
    return {"name": name or fallback, "signoff_id": None}


def line_key(kind, requirement):
    """The printed line's key in a snapshot: the requirement id, or the kind for a block without a requirement."""
    return str(requirement.pk) if requirement is not None else f"kind:{kind}"


def _layout(requirements, participation):
    """Every printed line in order: (kind, label, requirement or None, fallback name). Subjects first, then blocks."""
    counted = [r for r in requirements if progress.counted(r)]
    subjects = sorted((r for r in counted if r.kind == K.SUBJECT_INSTRUCTOR), key=lambda r: (r.subject.code, r.pk))
    by_kind = {r.kind: r for r in counted}
    student_name = _full_name(participation.student) or participation.student.school_id
    lines = [(K.SUBJECT_INSTRUCTOR, None, r, None) for r in subjects]
    for side in (LEFT_BLOCKS, RIGHT_BLOCKS):
        lines += [(kind, role, by_kind.get(kind), student_name if kind == K.STUDENT_SIGNATURE else None)
                  for kind, role in side]
    return lines


def capture_document_snapshot(clearance, *, source=SnapshotSource.COMPLETION):
    """Freeze the completed document's identity, in the transaction that completes the clearance (never replaced).

    Captures the Student's printed name, CTU-G ID and course, year and section line, and the printed name of every line
    whose current approval stores no signer name (approvals made before clearance.0006; a missing name stays missing).
    INT-02: records the completion (``ClearanceCompletion``: the final approval, the completion time and the exact
    approval of every counted line) every time; the first completion also keeps its ``ClearanceDocumentSnapshot``.
    The caller holds the clearance lock and has just set it Cleared.
    """
    participation = _participation(clearance)
    requirements, _requests = progress.load(clearance)
    signoffs = progress.current_signoffs(r.pk for r in requirements)
    printed = {}
    for kind, _label, requirement, fallback in _layout(requirements, participation):
        signoff = signoffs.get(requirement.pk) if requirement is not None else None
        if signoff is None or not signoff.signer_name:
            printed[line_key(kind, requirement)] = _line(requirement, signoffs, fallback)["name"]
    identity = _identity(participation, None)
    values = {"source": source, "student_name": identity["name"][:200], "ctug_id": identity["ctug_id"][:50],
              "course_year_section": identity["course_year_section"][:60], "printed_names": printed}
    snapshot = ClearanceDocumentSnapshot.objects.using(DB).filter(clearance_id=clearance.pk).first()
    if snapshot is None:
        snapshot = ClearanceDocumentSnapshot.objects.using(DB).create(clearance=clearance, **values)
    state = SemesterClearance.objects.using(DB).filter(pk=clearance.pk).values("status", "cleared_at",
                                                                               "final_signoff_id").get()
    if state["status"] != ClearanceStatus.CLEARED:
        raise ClearanceConflict("state_changed")
    last = (ClearanceCompletion.objects.using(DB).filter(clearance_id=clearance.pk).order_by("-sequence")
            .values_list("sequence", flat=True).first())
    counted = {r.pk for r in requirements if progress.counted(r)}
    ClearanceCompletion.objects.using(DB).create(
        clearance=clearance, sequence=(last or 0) + 1, final_signoff_id=state["final_signoff_id"],
        cleared_at=state["cleared_at"],
        signoffs={str(pk): signoffs[pk].pk for pk in sorted(signoffs) if pk in counted}, **values)
    return snapshot


def _completion_signoffs(completion, requirements):
    """The exact approvals a completion recorded ({requirement_id: sign-off}), current or since withdrawn."""
    recorded = {int(key): value for key, value in (completion.signoffs or {}).items()}
    rows = {row.pk: row for row in RequirementSignoff.objects.using(DB).select_related("signer__profile")
            .filter(pk__in=list(recorded.values()), requirement__in=[r.pk for r in requirements])}
    return {requirement_id: rows[pk] for requirement_id, pk in recorded.items() if pk in rows}


def document(*, actor, clearance_id, completion=None):
    """The clearance document: the current record, or (``completion`` = sequence) an earlier completion's document as
    historical evidence, rendered from that completion's own approvals and captured identity."""
    auth = _authorize_read(actor)
    clearance = _own(auth.account, parse_id(clearance_id, "clearance_id"))
    participation = _participation(clearance)
    requirements, _requests = progress.load(clearance)
    record = None
    if completion is not None:
        record = ClearanceCompletion.objects.using(DB).filter(
            clearance_id=clearance.pk, sequence=parse_id(completion, "completion")).first()
        if record is None:
            raise ClearanceNotFound()
        snapshot = record
        signoffs = _completion_signoffs(record, requirements)
    else:
        snapshot = snapshot_of(clearance)
        signoffs = progress.current_signoffs(r.pk for r in requirements)
    frozen = snapshot.printed_names if snapshot is not None else {}
    semester = clearance.semester
    identity = _identity(participation, snapshot)
    subjects, left, right = [], [], []
    left_kinds = {kind for kind, _role in LEFT_BLOCKS}
    for kind, role, requirement, fallback in _layout(requirements, participation):
        line = _line(requirement, signoffs, fallback)
        key = line_key(kind, requirement)
        if key in frozen:  # a completed document's line without a stored signer name keeps its captured name
            line["name"] = frozen[key]
        if role is None:
            subjects.append({"requirement_id": requirement.pk, "code": requirement.subject.code,
                             "title": requirement.subject.title, **line})
        else:
            (left if kind in left_kinds else right).append({"kind": kind, "role": role, **line})

    current_valid = clearance.status == ClearanceStatus.CLEARED and (record is None or record.valid_slot == 1)
    return {
        "clearance_id": clearance.pk, "status": clearance.status,
        "cleared_at": progress.iso(record.cleared_at if record is not None else clearance.cleared_at),
        "downloadable": current_valid,
        "validity": {"valid": current_valid, "completion": record.sequence if record is not None else None,
                     "invalidated_at": progress.iso(record.invalidated_at) if record is not None else None},
        "title": "DEPARTMENTAL CLEARANCE", "campus": "GINATILAN CAMPUS",
        "term": TERMS.get(semester.term, semester.label), "academic_year": semester.school_year.label,
        "student": {"name": identity["name"], "course_year_section": identity["course_year_section"],
                    "id_number": identity["ctug_id"]},
        "subjects": subjects,
        "minimum_rows": MINIMUM_ROWS,
        "left": left, "right": right, "record": _record(snapshot),
    }


def document_signature(*, actor, clearance_id, signoff_id):
    """The exact signature version bound to one approval of the Student's own clearance (private PNG): a current
    approval, or one a recorded completion of that clearance used (an earlier completion's historical document)."""
    auth = _authorize_read(actor)
    clearance = _own(auth.account, parse_id(clearance_id, "clearance_id"))
    signoff_id = parse_id(signoff_id, "signoff_id")
    signoff = (RequirementSignoff.objects.using(DB)
               .filter(pk=signoff_id, requirement__clearance=clearance).first())
    if signoff is not None and signoff.current_slot != 1 and not any(
            signoff_id in (row or {}).values() for row in ClearanceCompletion.objects.using(DB)
            .filter(clearance_id=clearance.pk).values_list("signoffs", flat=True)):
        signoff = None
    if signoff is None:
        raise ClearanceNotFound()
    try:
        return signoff_signature_image(signoff), signoff.signature_sha256
    except SigningRefused as exc:  # stored bytes no longer match the approval's hash: never render another image
        raise ClearanceNotFound() from exc
