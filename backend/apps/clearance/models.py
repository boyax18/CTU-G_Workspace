"""WF-06 semester clearances, requirement assignments and historical approval evidence."""

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.accounts.fields import CurrentTimestamp, MySQLEnumField, MySQLTimestampField


class DepartmentalPosition(models.TextChoices):
    DEFAULT_TREASURER = "default_treasurer", "Default Organization Treasurer"
    COMPUTER_LAB = "computer_lab", "Computer Lab In-charge"
    ORGANIZATION_ADVISER = "organization_adviser", "Organization Adviser"
    DEPARTMENT_CHAIRPERSON = "department_chairperson", "Department Chairperson"


class DepartmentalAppointment(models.Model):
    """One campus-wide position per semester, with a row for each appointment."""

    appointment_id = models.AutoField(primary_key=True)
    semester = models.ForeignKey("academic.Semester", on_delete=models.PROTECT, related_name="departmental_appointments")
    position = models.CharField(max_length=24, choices=DepartmentalPosition.choices)
    account = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="departmental_appointments")
    appointed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="departmental_appointments_made")
    appointed_role = models.ForeignKey("access_control.Role", on_delete=models.PROTECT, related_name="departmental_appointments_made")
    appointed_at = MySQLTimestampField(db_default=CurrentTimestamp())
    # MySQL permits multiple NULLs in the unique key for replaced rows.
    active_slot = models.PositiveSmallIntegerField(default=1, null=True, editable=False)
    ended_at = MySQLTimestampField(null=True)
    ended_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT,
                                 related_name="departmental_appointments_ended")
    ended_role = models.ForeignKey("access_control.Role", null=True, on_delete=models.PROTECT,
                                   related_name="departmental_appointments_ended")
    copied_from = models.ForeignKey("self", null=True, on_delete=models.PROTECT, related_name="copies")

    class Meta:
        db_table = "clearance_departmental_appointments"
        indexes = [models.Index(fields=["semester", "-appointment_id"], name="cl_appointment_history_idx")]
        constraints = [
            models.UniqueConstraint(fields=["semester", "position", "active_slot"], name="cl_appointment_one_current"),
            models.CheckConstraint(condition=Q(position__in=DepartmentalPosition.values), name="cl_appointment_position_valid"),
            models.CheckConstraint(
                condition=(Q(active_slot__isnull=False, active_slot=1, ended_at__isnull=True,
                             ended_by__isnull=True, ended_role__isnull=True)
                           | Q(active_slot__isnull=True, ended_at__isnull=False,
                               ended_by__isnull=False, ended_role__isnull=False)),
                name="cl_appointment_state_valid",
            ),
        ]


class ClearanceStatus(models.TextChoices):
    UNCLEARED = "Uncleared", "Uncleared"
    CLEARED = "Cleared", "Cleared"


class RequirementKind(models.TextChoices):
    SUBJECT_INSTRUCTOR = "subject_instructor", "Subject instructor"
    TREASURER_FEE = "treasurer_fee", "Treasurer organizational-fee sign-off"
    SCHOOL_ADMIN_FINAL = "school_admin_final", "School Admin final approval"
    COMPUTER_LAB = "computer_lab", "Computer Lab In-charge"
    ORGANIZATION_ADVISER = "organization_adviser", "Organization Adviser"
    CLASS_ADVISER = "class_adviser", "Class Adviser"
    DEPARTMENT_CHAIRPERSON = "department_chairperson", "Department Chairperson"
    STUDENT_SIGNATURE = "student_signature", "Student signature"


DEPARTMENTAL_REQUIREMENTS = {
    DepartmentalPosition.COMPUTER_LAB: RequirementKind.COMPUTER_LAB,
    DepartmentalPosition.ORGANIZATION_ADVISER: RequirementKind.ORGANIZATION_ADVISER,
    DepartmentalPosition.DEPARTMENT_CHAIRPERSON: RequirementKind.DEPARTMENT_CHAIRPERSON,
}


class RequirementStatus(models.TextChoices):
    PENDING = "Pending", "Pending"
    SIGNED = "Signed", "Signed"
    SUPERSEDED = "Superseded", "Superseded"


class SemesterClearance(models.Model):
    clearance_id = models.AutoField(primary_key=True)
    participation = models.OneToOneField("academic.SemesterParticipation", db_column="participation_id",
                                         on_delete=models.PROTECT, related_name="clearance")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="student_account_id", on_delete=models.PROTECT,
                                related_name="semester_clearances")
    semester = models.ForeignKey("academic.Semester", db_column="semester_id", on_delete=models.PROTECT,
                                 related_name="clearances")
    status = MySQLEnumField(max_length=9, choices=ClearanceStatus.choices, default=ClearanceStatus.UNCLEARED,
                            db_default=ClearanceStatus.UNCLEARED)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    cleared_at = MySQLTimestampField(null=True, blank=True, editable=False)
    # CL-07 (clearance.0006): the Department Chairperson approval that completed the clearance. NULL for records
    # cleared before 0006 (for example evidenced historical participation); never authority on its own.
    final_signoff = models.OneToOneField("RequirementSignoff", db_column="final_signoff_id", on_delete=models.PROTECT,
                                         null=True, blank=True, related_name="completed_clearance", editable=False)

    class Meta:
        db_table = "clearance_semester_clearances"
        constraints = [
            models.UniqueConstraint(fields=["student", "semester"], name="clearance_one_per_student_semester"),
            models.CheckConstraint(
                condition=(Q(status=ClearanceStatus.UNCLEARED, cleared_at__isnull=True)
                           | Q(status=ClearanceStatus.CLEARED, cleared_at__isnull=False)),
                name="clearance_status_consistent"),
        ]


    def __str__(self):
        return f"{self.student} — {self.semester}"


class ClearanceRequirement(models.Model):
    requirement_id = models.AutoField(primary_key=True)
    clearance = models.ForeignKey(SemesterClearance, db_column="clearance_id", on_delete=models.PROTECT,
                                  related_name="requirements")
    # "subject:<subject_id>" or the non-subject kind: a NOT NULL natural key (MySQL
    # treats NULLs as distinct, so (clearance, kind, subject) alone would not prevent duplicates).
    requirement_key = models.CharField(max_length=40)
    kind = MySQLEnumField(max_length=24, choices=RequirementKind.choices)
    subject = models.ForeignKey("academic.Subject", db_column="subject_id", on_delete=models.PROTECT, null=True,
                                blank=True, related_name="+")
    offering = models.ForeignKey("academic.SubjectOffering", db_column="offering_id", on_delete=models.PROTECT,
                                 null=True, blank=True, related_name="+")
    signatory = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="signatory_account_id", on_delete=models.PROTECT,
                                  null=True, blank=True, related_name="clearance_requirements")
    appointment = models.ForeignKey(DepartmentalAppointment, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="requirements", editable=False)
    status = MySQLEnumField(max_length=10, choices=RequirementStatus.choices, default=RequirementStatus.PENDING,
                            db_default=RequirementStatus.PENDING)
    signed_at = MySQLTimestampField(null=True, blank=True, editable=False)
    superseded_at = MySQLTimestampField(null=True, editable=False)
    superseded_by = models.OneToOneField("self", on_delete=models.PROTECT, null=True, editable=False,
                                        related_name="supersedes_legacy_final")

    class Meta:
        db_table = "clearance_requirements"
        constraints = [
            models.UniqueConstraint(fields=["clearance", "requirement_key"], name="clearance_requirement_unique"),
            models.CheckConstraint(
                condition=(Q(kind=RequirementKind.SUBJECT_INSTRUCTOR, subject__isnull=False, offering__isnull=False,
                             appointment__isnull=True)
                           | (Q(subject__isnull=True, offering__isnull=True) & (
                               Q(kind=RequirementKind.SCHOOL_ADMIN_FINAL, signatory__isnull=True, appointment__isnull=True)
                               | Q(kind=RequirementKind.TREASURER_FEE, appointment__isnull=True)
                               | Q(kind=RequirementKind.CLASS_ADVISER, appointment__isnull=True, requirement_key=F("kind"))
                               | Q(kind=RequirementKind.STUDENT_SIGNATURE, signatory__isnull=False,
                                   appointment__isnull=True, requirement_key=F("kind"))
                               | (Q(kind__in=list(DEPARTMENTAL_REQUIREMENTS.values()), requirement_key=F("kind")) & (
                                   Q(signatory__isnull=True, appointment__isnull=True)
                                   | Q(signatory__isnull=False, appointment__isnull=False)))))),
                name="clearance_requirement_shape_v2"),
            models.CheckConstraint(
                condition=(Q(status=RequirementStatus.PENDING, signed_at__isnull=True,
                             superseded_at__isnull=True, superseded_by__isnull=True)
                           | Q(status=RequirementStatus.SIGNED, signed_at__isnull=False,
                               superseded_at__isnull=True, superseded_by__isnull=True)
                           | Q(status=RequirementStatus.SUPERSEDED, kind=RequirementKind.SCHOOL_ADMIN_FINAL,
                               signed_at__isnull=True, superseded_at__isnull=False, superseded_by__isnull=False)),
                name="clearance_requirement_state_v2"),
        ]


class ClassAdviserChange(models.Model):
    """Audited change of a class section's adviser that moved unfinished clearance work (clearance.0007).

    The section's adviser is the authoritative Class Adviser assignment. Every adviser assignment, replacement or
    clearing of a section is audited by Academic Configuration (``academic.section.update``); when the change moves at
    least one unfinished Class Adviser requirement, this append-only row is written in the same transaction (Academic
    Configuration or the framework administration): the previous adviser, the replacement (NULL when cleared to Not
    assigned), the actor, the role context it acted in and the time. ``RequirementAssignmentChange`` rows link each
    requirement it transferred and the Pending request carried over.
    """

    change_id = models.AutoField(primary_key=True)
    section = models.ForeignKey("academic.Section", db_column="section_id", on_delete=models.PROTECT,
                                related_name="+", editable=False)
    previous_adviser = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="previous_adviser_account_id",
                                         on_delete=models.PROTECT, null=True, related_name="+", editable=False)
    new_adviser = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="new_adviser_account_id",
                                    on_delete=models.PROTECT, null=True, related_name="+", editable=False)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="changed_by_account_id",
                                   on_delete=models.PROTECT, related_name="+", editable=False)
    changed_role = models.ForeignKey("access_control.Role", db_column="changed_role_id", on_delete=models.PROTECT,
                                     null=True, related_name="+", editable=False)
    changed_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "clearance_class_adviser_changes"
        indexes = [models.Index(fields=["section", "-change_id"], name="cl_adviser_change_history_idx")]
        constraints = [
            # Explicit NULL branches: MySQL accepts a CHECK that evaluates to NULL.
            models.CheckConstraint(
                condition=(Q(previous_adviser__isnull=True, new_adviser__isnull=False)
                           | Q(previous_adviser__isnull=False, new_adviser__isnull=True)
                           | (Q(previous_adviser__isnull=False, new_adviser__isnull=False)
                              & ~Q(previous_adviser=F("new_adviser")))),
                name="cl_adviser_change_differs"),
        ]


class RequirementAssignmentChange(models.Model):
    """One audited transfer of a pending requirement to another signatory.

    Departmental transfers use the new appointment's recorded actor, role and time; Class Adviser transfers (clearance.0007)
    use the ``ClassAdviserChange`` that caused them. ``request`` is the requirement's Pending request attempt carried over
    to the new signatory (the same row: never a duplicate request), or NULL when nothing was awaiting a decision.
    """

    requirement = models.ForeignKey(ClearanceRequirement, on_delete=models.PROTECT, related_name="assignment_changes")
    previous_signatory = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    new_signatory = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+")
    previous_appointment = models.ForeignKey(DepartmentalAppointment, on_delete=models.PROTECT, null=True, related_name="+")
    new_appointment = models.ForeignKey(DepartmentalAppointment, on_delete=models.PROTECT, null=True,
                                        related_name="requirement_transfers")
    adviser_change = models.ForeignKey(ClassAdviserChange, on_delete=models.PROTECT, null=True, editable=False,
                                       related_name="requirement_transfers")
    request = models.ForeignKey("ClearanceRequest", on_delete=models.PROTECT, null=True, editable=False,
                                related_name="transfers")

    class Meta:
        db_table = "clearance_requirement_assignment_changes"
        constraints = [
            models.UniqueConstraint(fields=["requirement", "new_appointment"], name="cl_transfer_one_per_appointment"),
            models.UniqueConstraint(fields=["requirement", "adviser_change"], name="cl_transfer_one_per_adviser_change"),
            models.CheckConstraint(
                condition=(Q(new_appointment__isnull=False, adviser_change__isnull=True)
                           | Q(new_appointment__isnull=True, previous_appointment__isnull=True,
                               adviser_change__isnull=False)),
                name="cl_transfer_cause_valid"),
        ]


class SignoffDecision(models.TextChoices):
    APPROVED = "approved", "Approved"


class SignoffMethod(models.TextChoices):
    MANUAL = "manual", "Approved by the signatory"
    AUTOMATIC = "automatic", "Applied automatically with the signer's consent"


class RequirementSignoff(models.Model):
    """Approval evidence with at most one current approval per requirement.

    Preserves the requirement, the account that actually approved, the role context it acted in, the decision,
    the time and the EXACT signature version used (plus its SHA-256 snapshot). A later signature replacement,
    reassignment or role change never alters it: the signature row is immutable and PROTECTed. Created only by
    apps.signatures.signing (MT-04 ``sign_requirement``, the CL-06/07 decisions and the CL-04 automatic signing).

    clearance.0006 (CL-04 to CL-07, additive): ``method`` (manual approval by the signatory, or automatic
    application under the signer's own purpose consent), the consent and purpose of an automatic signature, the
    request a manual approval decided, the departmental appointment the signer acted under, the signer's printed
    name at signing time and the structured evidence (enrollment, settlement rule and payment, appointment, the
    account that triggered an automatic run). Rows created before 0006 keep ``manual`` and NULL evidence.
    """

    signoff_id = models.AutoField(primary_key=True)
    requirement = models.ForeignKey(ClearanceRequirement, db_column="requirement_id", on_delete=models.PROTECT,
                                    related_name="signoffs", editable=False)
    # A later audited reconciliation may retire the slot while keeping the evidence row.
    current_slot = models.PositiveSmallIntegerField(null=True, default=1, db_default=1, editable=False)
    signer = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="signer_account_id", on_delete=models.PROTECT,
                               related_name="clearance_signoffs", editable=False)
    acting_role = models.ForeignKey("access_control.Role", db_column="acting_role_id", on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="+", editable=False)
    decision = MySQLEnumField(max_length=8, choices=SignoffDecision.choices, editable=False)
    signature = models.ForeignKey("signatures.Signature", db_column="signature_id", on_delete=models.PROTECT,
                                  related_name="clearance_signoffs", editable=False)
    signature_sha256 = models.CharField(max_length=64, editable=False)
    signed_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    method = MySQLEnumField(max_length=9, choices=SignoffMethod.choices, default=SignoffMethod.MANUAL,
                            db_default=SignoffMethod.MANUAL, editable=False)
    purpose = models.CharField(max_length=32, null=True, blank=True, editable=False)
    consent = models.ForeignKey("signatures.SigningConsent", db_column="consent_id", on_delete=models.PROTECT,
                                null=True, blank=True, related_name="clearance_signoffs", editable=False)
    request = models.OneToOneField("ClearanceRequest", db_column="request_id", on_delete=models.PROTECT, null=True,
                                   blank=True, related_name="signoff", editable=False)
    appointment = models.ForeignKey(DepartmentalAppointment, db_column="appointment_id", on_delete=models.PROTECT,
                                    null=True, blank=True, related_name="signoffs", editable=False)
    signer_name = models.CharField(max_length=200, null=True, blank=True, editable=False)
    triggered_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="triggered_by_account_id",
                                     on_delete=models.PROTECT, null=True, blank=True, related_name="+", editable=False)
    evidence = models.JSONField(null=True, blank=True, editable=False)

    class Meta:
        db_table = "clearance_requirement_signoffs"
        constraints = [
            models.CheckConstraint(condition=Q(decision=SignoffDecision.APPROVED), name="clearance_signoff_decision_valid"),
            models.UniqueConstraint(fields=["requirement", "current_slot"], name="cl_signoff_one_current"),
            models.CheckConstraint(condition=Q(current_slot=1) | Q(current_slot__isnull=True), name="cl_signoff_slot_valid"),
            models.CheckConstraint(
                condition=(Q(method=SignoffMethod.MANUAL, consent__isnull=True, purpose__isnull=True)
                           | Q(method=SignoffMethod.AUTOMATIC, consent__isnull=False, purpose__isnull=False,
                               request__isnull=True)),
                name="cl_signoff_method_valid"),
        ]


class SnapshotSource(models.TextChoices):
    COMPLETION = "completion", "Captured with the final approval that completed the clearance"
    UPGRADE = "upgrade", "Captured by clearance.0007 from the records current at that upgrade"


class ClearanceDocumentSnapshot(models.Model):
    """The printed identity of a completed clearance document, captured once and never changed (clearance.0007).

    Only what no other immutable record preserves: the Student's printed name and CTU-G ID (editable account and profile
    fields), the course, year and section line (a referenced section keeps its identity, but a course code referenced
    only through participations can still change) and the printed names of lines whose approval stores no signer name
    (approvals made before clearance.0006, keyed by requirement id, or by kind for a line without a requirement). Subject
    codes and titles (locked once a class uses them), signer names of later approvals and the exact signature versions
    stay in their own immutable records. ``source`` tells whether the values were captured at completion or, for a
    clearance completed before this migration, from the records current at the upgrade (never presented as more).
    """

    clearance = models.OneToOneField(SemesterClearance, db_column="clearance_id", primary_key=True,
                                     on_delete=models.PROTECT, related_name="document_snapshot", editable=False)
    source = MySQLEnumField(max_length=10, choices=SnapshotSource.choices, editable=False)
    captured_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    student_name = models.CharField(max_length=200, editable=False)
    ctug_id = models.CharField(max_length=50, editable=False)
    course_year_section = models.CharField(max_length=60, editable=False)
    printed_names = models.JSONField(default=dict, editable=False)

    class Meta:
        db_table = "clearance_document_snapshots"
        constraints = [
            models.CheckConstraint(condition=Q(source__in=SnapshotSource.values), name="cl_snapshot_source_valid"),
        ]


class RequestStatus(models.TextChoices):
    PENDING = "Pending", "Pending"
    APPROVED = "Approved", "Approved"
    REJECTED = "Rejected", "Rejected"


class RequestOrigin(models.TextChoices):
    STUDENT = "student", "Requested by the Student"
    AUTOMATIC = "automatic", "Created automatically when the final signature became due"


class ClearanceRequest(models.Model):
    """CL-05 to CL-07 durable request and decision history of one requirement (append-only attempts).

    One row per attempt. A Pending or Approved attempt holds the requirement's single ``current_slot`` (1); a
    Rejected attempt releases it (NULL) and keeps its remarks, so only a rejected requirement can be requested again
    and never twice at once: UNIQUE(requirement, current_slot) and UNIQUE(requirement, attempt) are the database
    guards when two submissions race. ``signatory`` is the assigned signatory when the attempt was submitted
    (history only; every decision revalidates the requirement's CURRENT assignment). Student and Treasurer
    signatures are automatic and never requested; the Department Chairperson request is created automatically
    (``origin`` automatic, no submitter) once every other requirement is signed. The state CHECK names
    ``current_slot IS NOT NULL`` explicitly because MySQL accepts a CHECK that evaluates to NULL.

    INT-02 (clearance.0008): a payment reversal that invalidates a completed clearance retires the Approved final
    attempt (``current_slot`` NULL, ``invalidated_at`` set) and keeps its decision, decider and time; the next attempt
    is created automatically once every other requirement is signed again. An invalidated attempt is never current.
    """

    request_id = models.AutoField(primary_key=True)
    clearance = models.ForeignKey(SemesterClearance, db_column="clearance_id", on_delete=models.PROTECT,
                                  related_name="requests", editable=False)
    requirement = models.ForeignKey(ClearanceRequirement, db_column="requirement_id", on_delete=models.PROTECT,
                                    related_name="requests", editable=False)
    attempt = models.PositiveSmallIntegerField(editable=False)
    origin = MySQLEnumField(max_length=9, choices=RequestOrigin.choices, editable=False)
    status = MySQLEnumField(max_length=8, choices=RequestStatus.choices, default=RequestStatus.PENDING,
                            db_default=RequestStatus.PENDING)
    current_slot = models.PositiveSmallIntegerField(null=True, blank=True, default=1, editable=False)
    signatory = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="signatory_account_id", on_delete=models.PROTECT,
                                  null=True, blank=True, related_name="+", editable=False)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="submitted_by_account_id",
                                     on_delete=models.PROTECT, null=True, blank=True, related_name="+", editable=False)
    submitted_role = models.ForeignKey("access_control.Role", db_column="submitted_role_id", on_delete=models.PROTECT,
                                       null=True, blank=True, related_name="+", editable=False)
    submitted_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="decided_by_account_id",
                                   on_delete=models.PROTECT, null=True, blank=True, related_name="+", editable=False)
    decided_role = models.ForeignKey("access_control.Role", db_column="decided_role_id", on_delete=models.PROTECT,
                                     null=True, blank=True, related_name="+", editable=False)
    decided_at = MySQLTimestampField(null=True, blank=True, editable=False)
    remarks = models.CharField(max_length=500, null=True, blank=True, editable=False)
    invalidated_at = MySQLTimestampField(null=True, blank=True, editable=False)

    class Meta:
        db_table = "clearance_requests"
        indexes = [models.Index(fields=["clearance", "status"], name="cl_request_clearance_idx"),
                   models.Index(fields=["decided_by", "-decided_at"], name="cl_request_decided_idx")]
        constraints = [
            models.UniqueConstraint(fields=["requirement", "current_slot"], name="cl_request_one_current"),
            models.UniqueConstraint(fields=["requirement", "attempt"], name="cl_request_attempt_unique"),
            models.CheckConstraint(condition=Q(attempt__gte=1), name="cl_request_attempt_positive"),
            models.CheckConstraint(
                condition=(Q(origin=RequestOrigin.STUDENT, submitted_by__isnull=False)
                           | Q(origin=RequestOrigin.AUTOMATIC, submitted_by__isnull=True)),
                name="cl_request_origin_valid"),
            models.CheckConstraint(
                condition=(Q(status=RequestStatus.PENDING, current_slot__isnull=False, current_slot=1,
                             decided_by__isnull=True, decided_at__isnull=True, remarks__isnull=True,
                             invalidated_at__isnull=True)
                           | Q(status=RequestStatus.APPROVED, current_slot__isnull=False, current_slot=1,
                               decided_by__isnull=False, decided_at__isnull=False, invalidated_at__isnull=True)
                           | Q(status=RequestStatus.APPROVED, current_slot__isnull=True, decided_by__isnull=False,
                               decided_at__isnull=False, invalidated_at__isnull=False)
                           | (Q(status=RequestStatus.REJECTED, current_slot__isnull=True, decided_by__isnull=False,
                                decided_at__isnull=False, remarks__isnull=False, invalidated_at__isnull=True)
                              & ~Q(remarks=""))),
                name="cl_request_state_v2"),
        ]


class ClearanceCompletion(models.Model):
    """INT-02 (clearance.0008): every completion of a clearance, kept after a later invalidation.

    One row per completion (``sequence`` 1, 2, ...): the final approval that completed it, the completion time, the
    exact approval of every counted requirement at that moment ({requirement_id: signoff_id}) and the printed identity
    captured with it (the fields of ``ClearanceDocumentSnapshot``, which keeps the first completion only). At most one
    completion is currently valid (``valid_slot`` 1, UNIQUE(clearance, valid_slot)); a payment reversal that
    invalidates the clearance releases the slot and sets ``invalidated_at`` (its ``ClearanceReconciliation`` names
    this row). Nothing else is ever rewritten: an earlier completion's document stays retrievable as historical
    evidence, marked not valid. Clearances already Cleared before this migration were backfilled once from the
    clearance and its clearance.0007 snapshot (``source`` and ``captured_at`` copied from that snapshot).
    """

    completion_id = models.AutoField(primary_key=True)
    clearance = models.ForeignKey(SemesterClearance, db_column="clearance_id", on_delete=models.PROTECT,
                                  related_name="completions", editable=False)
    sequence = models.PositiveSmallIntegerField(editable=False)
    source = MySQLEnumField(max_length=10, choices=SnapshotSource.choices, editable=False)
    final_signoff = models.OneToOneField(RequirementSignoff, db_column="final_signoff_id", on_delete=models.PROTECT,
                                         null=True, blank=True, related_name="completion", editable=False)
    cleared_at = MySQLTimestampField(editable=False)
    signoffs = models.JSONField(default=dict, editable=False)
    captured_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    student_name = models.CharField(max_length=200, editable=False)
    ctug_id = models.CharField(max_length=50, editable=False)
    course_year_section = models.CharField(max_length=60, editable=False)
    printed_names = models.JSONField(default=dict, editable=False)
    valid_slot = models.PositiveSmallIntegerField(null=True, blank=True, default=1, editable=False)
    invalidated_at = MySQLTimestampField(null=True, blank=True, editable=False)

    class Meta:
        db_table = "clearance_completions"
        constraints = [
            models.UniqueConstraint(fields=["clearance", "sequence"], name="cl_completion_sequence_unique"),
            models.UniqueConstraint(fields=["clearance", "valid_slot"], name="cl_completion_one_valid"),
            models.CheckConstraint(condition=Q(sequence__gte=1), name="cl_completion_sequence_positive"),
            models.CheckConstraint(condition=Q(source__in=SnapshotSource.values), name="cl_completion_source_valid"),
            models.CheckConstraint(
                condition=(Q(valid_slot__isnull=False, valid_slot=1, invalidated_at__isnull=True)
                           | Q(valid_slot__isnull=True, invalidated_at__isnull=False)),
                name="cl_completion_validity"),
        ]


class ClearanceReconciliation(models.Model):
    """INT-02 (clearance.0008): what one payment reversal changed in one clearance (append-only evidence).

    Written in the reversal's own transaction when the reversal leaves the fee unsettled and the clearance held a
    current Treasurer approval or was completed. It names the reversal (through it: the reference, reason, amount,
    responsible account, role context and time), the clearance status before, and every record whose CURRENT validity
    was withdrawn: the Treasurer approval, the Department Chairperson approval, its Approved request attempt and the
    completion. Those rows are never deleted or rewritten; they only lose their current slot. INT-03: the Student's
    enrollments already finalized in later periods at that moment are listed (and left unchanged).
    UNIQUE(clearance, payment_reversal) makes a repeated reconciliation of the same reversal impossible.
    """

    reconciliation_id = models.AutoField(primary_key=True)
    clearance = models.ForeignKey(SemesterClearance, db_column="clearance_id", on_delete=models.PROTECT,
                                  related_name="reconciliations", editable=False)
    payment_reversal = models.ForeignKey("finance.FeePaymentReversal", db_column="payment_reversal_id",
                                         on_delete=models.PROTECT, related_name="clearance_reconciliations",
                                         editable=False)
    previous_status = MySQLEnumField(max_length=9, choices=ClearanceStatus.choices, editable=False)
    treasurer_signoff = models.OneToOneField(RequirementSignoff, db_column="treasurer_signoff_id",
                                             on_delete=models.PROTECT, null=True, blank=True,
                                             related_name="treasurer_reconciliation", editable=False)
    final_signoff = models.OneToOneField(RequirementSignoff, db_column="final_signoff_id", on_delete=models.PROTECT,
                                         null=True, blank=True, related_name="final_reconciliation", editable=False)
    final_request = models.OneToOneField(ClearanceRequest, db_column="final_request_id", on_delete=models.PROTECT,
                                         null=True, blank=True, related_name="reconciliation", editable=False)
    completion = models.OneToOneField(ClearanceCompletion, db_column="completion_id", on_delete=models.PROTECT,
                                      null=True, blank=True, related_name="invalidation", editable=False)
    subsequent_participations = models.JSONField(default=list, editable=False)
    recorded_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "clearance_reconciliations"
        indexes = [models.Index(fields=["clearance", "-reconciliation_id"], name="cl_reconciliation_history_idx")]
        constraints = [
            models.UniqueConstraint(fields=["clearance", "payment_reversal"], name="cl_reconciliation_once"),
            models.CheckConstraint(condition=Q(previous_status__in=ClearanceStatus.values),
                                   name="cl_reconciliation_status_valid"),
            models.CheckConstraint(
                condition=(Q(previous_status=ClearanceStatus.CLEARED, completion__isnull=False)
                           | Q(previous_status=ClearanceStatus.UNCLEARED, completion__isnull=True,
                               final_signoff__isnull=True, final_request__isnull=True,
                               treasurer_signoff__isnull=False)),
                name="cl_reconciliation_shape"),
        ]
