"""WF-11.01 academic-period foundation: School Years, their two semesters and change history.

Owner-authorized restricted local development, 25 November 2026 (WF11-D01 to D13 scope only).

* A School Year is identified by its starting calendar year (``2026`` means S.Y. 2026-2027). It has
  no status column of its own: its status is derived from its two semesters (WF11-D09).
* Every School Year has exactly one First and one Second Semester, created together in one
  transaction by ``apps.academic.services.create_school_year`` (WF11-D01).
* Semester status is Draft, Active, Deactivated, Closed or Archived. Lifecycle timestamps and the
  database CHECK constraints below keep the states consistent: a Draft has never been activated, and a
  period never returns to Draft or Active once Closed (WF11-D02, D11, D12). Deactivated (AC-V04,
  owner-approved 1 Dec 2026) is a reversible pause of an activated semester: Active -> Deactivated ->
  Active. It keeps every record, never holds the single Active slot and is never Closed or Archived.
* MySQL has no partial unique index, so "at most one Active semester campus-wide" (WF11-D04) is a
  UNIQUE nullable ``active_slot`` that is 1 only while Active (NULLs never collide), tied to the
  status by a CHECK constraint. Transitions also serialize on a row lock (see lifecycle.py).
* Draft dates may be incomplete. A configured range must start before it ends; every non-Draft
  period must have both dates.
* The audit table references periods by plain integer IDs, not foreign keys, so deleting an unused
  Draft School Year never deletes or orphans its own creation history.

Workspace workflows write through the service layer and enforce Hybrid Dynamic Access Control.
Django Admin provides separate framework maintenance with the same period integrity constraints.
"""

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.accounts.fields import CurrentTimestamp, MySQLEnumField, MySQLTimestampField

MIN_START_YEAR = 2000
MAX_START_YEAR = 2100


class SemesterTerm(models.IntegerChoices):
    FIRST = 1, "First semester"
    SECOND = 2, "Second semester"


class SemesterStatus(models.TextChoices):
    DRAFT = "Draft", "Draft"
    ACTIVE = "Active", "Active"
    CLOSED = "Closed", "Closed"
    ARCHIVED = "Archived", "Archived"
    # AC-V04: reversible deactivation (appended last so the MySQL ENUM change keeps existing indexes).
    DEACTIVATED = "Deactivated", "Deactivated"


class SchoolYear(models.Model):
    school_year_id = models.AutoField(primary_key=True)
    start_year = models.PositiveSmallIntegerField(unique=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, db_column="created_by", on_delete=models.PROTECT,
        related_name="school_years_created", editable=False,
    )
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    updated_at = MySQLTimestampField(db_default=CurrentTimestamp())

    class Meta:
        db_table = "school_years"
        constraints = [
            models.CheckConstraint(
                condition=Q(start_year__gte=MIN_START_YEAR, start_year__lte=MAX_START_YEAR),
                name="school_years_start_year_range",
            ),
        ]

    @property
    def end_year(self):
        return self.start_year + 1

    @property
    def label(self):
        return f"{self.start_year}–{self.end_year}"

    def __str__(self):
        return f"S.Y. {self.label}"


class Semester(models.Model):
    semester_id = models.AutoField(primary_key=True)
    school_year = models.ForeignKey(
        SchoolYear, db_column="school_year_id", on_delete=models.PROTECT, related_name="semesters",
    )
    term = models.PositiveSmallIntegerField(choices=SemesterTerm.choices)
    status = MySQLEnumField(max_length=11, choices=SemesterStatus.choices, default=SemesterStatus.DRAFT,
                            db_default=SemesterStatus.DRAFT)
    # 1 while Active, otherwise NULL. UNIQUE: at most one Active semester campus-wide.
    active_slot = models.PositiveSmallIntegerField(null=True, blank=True, unique=True, editable=False)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    # Optimistic concurrency: every accepted change advances the version the caller confirmed.
    version = models.PositiveIntegerField(default=1, db_default=1)
    activated_at = MySQLTimestampField(null=True, blank=True, editable=False)
    closed_at = MySQLTimestampField(null=True, blank=True, editable=False)
    archived_at = MySQLTimestampField(null=True, blank=True, editable=False)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    updated_at = MySQLTimestampField(db_default=CurrentTimestamp())

    class Meta:
        db_table = "semesters"
        constraints = [
            models.UniqueConstraint(fields=["school_year", "term"], name="semesters_school_year_term_unique"),
            models.CheckConstraint(condition=Q(term__in=[1, 2]), name="semesters_term_valid"),
            models.CheckConstraint(
                condition=Q(start_date__isnull=True) | Q(end_date__isnull=True) | Q(start_date__lt=F("end_date")),
                name="semesters_start_before_end",
            ),
            # "IS NOT NULL" is explicit: SQL CHECK passes on NULL, and "active_slot = 1" alone is NULL
            # (not FALSE) for an Active row whose slot is missing.
            models.CheckConstraint(
                condition=(Q(status=SemesterStatus.ACTIVE, active_slot__isnull=False, active_slot=1)
                           | (~Q(status=SemesterStatus.ACTIVE) & Q(active_slot__isnull=True))),
                name="semesters_active_slot_matches_status",
            ),
            # Lifecycle consistency: Draft was never activated; Active and Deactivated were activated and
            # are not closed; Closed/Archived are never reopened; any non-Draft period has a complete
            # date range.
            models.CheckConstraint(
                condition=(
                    Q(status=SemesterStatus.DRAFT, activated_at__isnull=True, closed_at__isnull=True,
                      archived_at__isnull=True)
                    | Q(status=SemesterStatus.ACTIVE, activated_at__isnull=False, closed_at__isnull=True,
                        archived_at__isnull=True, start_date__isnull=False, end_date__isnull=False)
                    | Q(status=SemesterStatus.DEACTIVATED, activated_at__isnull=False, closed_at__isnull=True,
                        archived_at__isnull=True, start_date__isnull=False, end_date__isnull=False)
                    | Q(status=SemesterStatus.CLOSED, activated_at__isnull=False, closed_at__isnull=False,
                        archived_at__isnull=True, start_date__isnull=False, end_date__isnull=False)
                    | Q(status=SemesterStatus.ARCHIVED, activated_at__isnull=False, closed_at__isnull=False,
                        archived_at__isnull=False, start_date__isnull=False, end_date__isnull=False)
                ),
                name="semesters_lifecycle_consistent",
            ),
        ]

    @property
    def label(self):
        return SemesterTerm(self.term).label

    def __str__(self):
        return f"{self.label}, {self.school_year}"


class AcademicPeriodAuditLog(models.Model):
    """Append-only attributable history of academic-period changes.

    Written only by the service layer inside the same transaction as the change. School Year and
    semester references are plain integers so history survives a permitted Draft deletion.
    """

    academic_period_audit_log_id = models.AutoField(primary_key=True)
    actor_account = models.ForeignKey(
        settings.AUTH_USER_MODEL, db_column="actor_account_id", on_delete=models.PROTECT,
        related_name="academic_period_audit_actions",
    )
    # The selected role context the actor used, when role-context enforcement was in effect.
    acting_role_id = models.PositiveIntegerField(null=True, blank=True)
    action = models.CharField(max_length=60)
    school_year_id = models.PositiveIntegerField()
    semester_id = models.PositiveIntegerField(null=True, blank=True)
    old_value = models.JSONField(null=True, blank=True)
    new_value = models.JSONField(null=True, blank=True)
    reason = models.CharField(max_length=40)
    # WF11-D05/D06: the School Admin's explanation for an Active edit or historical correction.
    reason_note = models.CharField(max_length=500, null=True, blank=True)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "academic_period_audit_logs"
        indexes = [models.Index(fields=["school_year_id", "academic_period_audit_log_id"],
                                name="academic_audit_year_idx")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Academic-period audit entries are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Academic-period audit entries are append-only.")


# ---- Academic configuration foundation (restricted local development, 25 Nov 2026) ------------
# Course -> CurriculumVersion -> (year level, term) -> CurriculumSubject (planned requirement)
# School Year -> Semester -> SubjectOffering (internal class record for a section) -> TeachingAssignment
# Since AC-V03/AC-V05 (1 Dec 2026) offerings are created only by Instructor Subject Assignments
# (apps.academic.teaching.assign_subjects); there is no standalone offering management.
# Definitions are never hard-deleted once referenced: they are retired. Foreign keys are PROTECT.
# These are CTU-G Workspace configuration records; they are not CTU enrollment records.

MIN_YEAR_LEVEL, MAX_YEAR_LEVEL = 1, 6
MAX_UNITS = 30


class DefinitionStatus(models.TextChoices):
    ACTIVE = "Active", "Active"
    INACTIVE = "Inactive", "Inactive"
    RETIRED = "Retired", "Retired"


class CurriculumStatus(models.TextChoices):
    DRAFT = "Draft", "Draft"
    PUBLISHED = "Published", "Published"
    SUPERSEDED = "Superseded", "Superseded"


class AssignmentStatus(models.TextChoices):
    ACTIVE = "Active", "Active"
    ENDED = "Ended", "Ended"


def _status_field():
    return MySQLEnumField(max_length=8, choices=DefinitionStatus.choices, default=DefinitionStatus.ACTIVE,
                          db_default=DefinitionStatus.ACTIVE)


class Course(models.Model):
    """academic.courses.manage: an approved course/program definition (normalized unique code)."""

    course_id = models.AutoField(primary_key=True)
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    status = _status_field()
    version = models.PositiveIntegerField(default=1, db_default=1)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="created_by", on_delete=models.PROTECT,
                                   related_name="academic_courses_created", editable=False)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    updated_at = MySQLTimestampField(db_default=CurrentTimestamp())

    class Meta:
        db_table = "academic_courses"

    def __str__(self):
        return f"{self.code} — {self.name}"


MIS_CODE_MAX = 20


class Subject(models.Model):
    """clearance.subjects.manage: a reusable subject with one optional, unclassified ``units`` value.

    AC-V06 (2 Dec 2026, academic.0009): the former lecture and laboratory unit columns were merged into
    ``units`` (DECIMAL(3,1) NULL, CHECK 0.0-30.0). NULL means "not recorded" and is never zero; 0.0 is a
    recorded value. The column stores one decimal place; the services refuse more precision instead of
    letting MySQL round it. A Subject is reusable across class sections, instructors, semesters and School
    Years, so it has NO MIS code: MT-05 (4 Dec 2026) moved the MIS code to the class record
    (SubjectOffering.mis_code). ``mis_code`` and ``classification`` are retired legacy columns (academic.0010 and
    academic.0005): no API reads or writes them, and they are kept only so existing values are preserved until an
    approved removal. academic.0010 copied every subject code that a class displayed onto that class.
    """

    subject_id = models.AutoField(primary_key=True)
    code = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=200)
    mis_code = models.CharField(max_length=MIS_CODE_MAX, null=True, blank=True, editable=False)  # legacy, read-only
    classification = models.CharField(max_length=60, null=True, blank=True, editable=False)  # legacy, read-only
    units = models.DecimalField(max_digits=3, decimal_places=1, null=True, blank=True)
    status = _status_field()
    version = models.PositiveIntegerField(default=1, db_default=1)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="created_by", on_delete=models.PROTECT,
                                   related_name="academic_subjects_created", editable=False)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    updated_at = MySQLTimestampField(db_default=CurrentTimestamp())

    class Meta:
        db_table = "academic_subjects"
        constraints = [
            models.CheckConstraint(condition=Q(units__isnull=True) | Q(units__gte=0, units__lte=MAX_UNITS),
                                   name="academic_subjects_units_range"),
        ]


    def __str__(self):
        return f"{self.code} — {self.title}"


SECTION_LETTERS = ("A", "B", "C", "D")


class Section(models.Model):
    """academic.sections.manage: a reusable class section (BSIT - 1A), across school years.

    The canonical identity is (course, year level, section letter A-D); the display name is derived,
    never stored. ``legacy_name`` (physical column ``name``) keeps the original free-text name of a
    section created before academic.0005 and is NULL for newer sections.
    """

    section_id = models.AutoField(primary_key=True)
    course = models.ForeignKey(Course, db_column="course_id", on_delete=models.PROTECT, related_name="sections")
    year_level = models.PositiveSmallIntegerField()
    section_letter = models.CharField(max_length=1)
    adviser = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="adviser_account_id", on_delete=models.SET_NULL,
                                related_name="academic_sections_advised", null=True, blank=True)
    legacy_name = models.CharField(max_length=20, db_column="name", null=True, blank=True, editable=False)
    status = _status_field()
    version = models.PositiveIntegerField(default=1, db_default=1)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="created_by", on_delete=models.PROTECT,
                                   related_name="academic_sections_created", editable=False)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    updated_at = MySQLTimestampField(db_default=CurrentTimestamp())

    class Meta:
        db_table = "academic_sections"
        constraints = [
            models.UniqueConstraint(fields=["course", "year_level", "section_letter"],
                                    name="academic_sections_canonical_unique"),
            models.CheckConstraint(condition=Q(year_level__gte=MIN_YEAR_LEVEL, year_level__lte=MAX_YEAR_LEVEL),
                                   name="academic_sections_year_level_range"),
            models.CheckConstraint(condition=Q(section_letter__in=SECTION_LETTERS),
                                   name="academic_sections_letter_valid"),
        ]

    @property
    def short_name(self):
        return f"{self.year_level}{self.section_letter}"

    @property
    def display_name(self):
        return f"{self.course.code} - {self.short_name}"

    def __str__(self):
        return self.display_name


class CurriculumVersion(models.Model):
    """A versioned curriculum plan of one course.

    Since academic.0005 every new version belongs to one ``year_level`` and holds that year level's
    First and Second semester subjects; it is reusable by every section of the course and year level
    (BSIT - 1A ... 1D). Versions created earlier are course-wide (``year_level`` NULL) and keep their
    per-entry year levels. New versions are created Published in one transaction (no user-facing
    Draft); a referenced version is never edited in place: a replacement version is created instead.
    """

    curriculum_id = models.AutoField(primary_key=True)
    course = models.ForeignKey(Course, db_column="course_id", on_delete=models.PROTECT, related_name="curricula")
    year_level = models.PositiveSmallIntegerField(null=True, blank=True)
    label = models.CharField(max_length=40)
    # Historical metadata only (no longer entered in the interface).
    effective_start_year = models.PositiveSmallIntegerField(null=True, blank=True)
    status = MySQLEnumField(max_length=10, choices=CurriculumStatus.choices, default=CurriculumStatus.DRAFT,
                            db_default=CurriculumStatus.DRAFT)
    version = models.PositiveIntegerField(default=1, db_default=1)
    published_at = MySQLTimestampField(null=True, blank=True, editable=False)
    superseded_at = MySQLTimestampField(null=True, blank=True, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="created_by", on_delete=models.PROTECT,
                                   related_name="academic_curricula_created", editable=False)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    updated_at = MySQLTimestampField(db_default=CurrentTimestamp())

    class Meta:
        db_table = "academic_curriculum_versions"
        constraints = [
            models.UniqueConstraint(fields=["course", "year_level", "label"], name="academic_curricula_plan_label_unique"),
            models.CheckConstraint(condition=Q(year_level__isnull=True)
                                   | Q(year_level__gte=MIN_YEAR_LEVEL, year_level__lte=MAX_YEAR_LEVEL),
                                   name="academic_curricula_year_level_range"),
            models.CheckConstraint(
                condition=Q(effective_start_year__isnull=True)
                | Q(effective_start_year__gte=MIN_START_YEAR, effective_start_year__lte=MAX_START_YEAR),
                name="academic_curricula_start_year_range"),
            models.CheckConstraint(
                condition=(Q(status=CurriculumStatus.DRAFT, published_at__isnull=True, superseded_at__isnull=True)
                           | Q(status=CurriculumStatus.PUBLISHED, published_at__isnull=False, superseded_at__isnull=True)
                           | Q(status=CurriculumStatus.SUPERSEDED, published_at__isnull=False,
                               superseded_at__isnull=False)),
                name="academic_curricula_lifecycle_consistent"),
        ]


    def __str__(self):
        return f"{self.course.code} — {self.label}"


class CurriculumSubject(models.Model):
    """A planned requirement: this subject, in this curriculum, for this year level and term."""

    curriculum_subject_id = models.AutoField(primary_key=True)
    curriculum = models.ForeignKey(CurriculumVersion, db_column="curriculum_id", on_delete=models.PROTECT,
                                   related_name="entries")
    subject = models.ForeignKey(Subject, db_column="subject_id", on_delete=models.PROTECT,
                                related_name="curriculum_entries")
    year_level = models.PositiveSmallIntegerField()
    term = models.PositiveSmallIntegerField(choices=SemesterTerm.choices)

    class Meta:
        db_table = "academic_curriculum_subjects"
        constraints = [
            # One subject once per semester plan (year level + term) of a version; the same subject may
            # legitimately appear in another year level or semester plan.
            models.UniqueConstraint(fields=["curriculum", "year_level", "term", "subject"],
                                    name="academic_curriculum_plan_subject_unique"),
            models.CheckConstraint(condition=Q(year_level__gte=MIN_YEAR_LEVEL, year_level__lte=MAX_YEAR_LEVEL),
                                   name="academic_curriculum_year_level_range"),
            models.CheckConstraint(condition=Q(term__in=[1, 2]), name="academic_curriculum_term_valid"),
        ]
        indexes = [models.Index(fields=["curriculum", "year_level", "term"], name="academic_curriculum_plan_idx")]


    def __str__(self):
        return f"{self.curriculum} — {self.subject.code} ({SemesterTerm(self.term).label})"


class SubjectOffering(models.Model):
    """An actual class instance: one curriculum subject for one section in one semester (not the plan).

    The class identity is the natural key (semester, section, subject); a MIS code never identifies it.
    These internal records are created by Instructor Subject Assignments (AC-V03/AC-V05). MT-05 (4 Dec 2026):
    the MIS code BELONGS TO THE CLASS. ``mis_code`` is entered for each new class in the assignment batch,
    reused when another instructor is assigned to the same class, and stored exactly as entered (leading zeros
    and letter case). It is required for every newly configured class; a NULL value is a legacy class that
    never had a code (never fabricated) and is not ready for Student confirmation until a School Admin enters
    it. Once any Student record references the class (Enrollment Verification selection, finalized enrollment
    or clearance requirement) its code never changes, so history keeps showing the original code.
    UNIQUE(semester, mis_code) (academic.0006, the column collation) keeps one class per code per semester;
    MySQL NULLs never collide.
    """

    offering_id = models.AutoField(primary_key=True)
    semester = models.ForeignKey(Semester, db_column="semester_id", on_delete=models.PROTECT, related_name="offerings")
    section = models.ForeignKey(Section, db_column="section_id", on_delete=models.PROTECT, related_name="offerings")
    curriculum_subject = models.ForeignKey(CurriculumSubject, db_column="curriculum_subject_id",
                                           on_delete=models.PROTECT, related_name="offerings")
    # Denormalized from curriculum_subject so the natural key is enforced by the database.
    subject = models.ForeignKey(Subject, db_column="subject_id", on_delete=models.PROTECT, related_name="offerings")
    mis_code = models.CharField(max_length=MIS_CODE_MAX, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="created_by", on_delete=models.PROTECT,
                                   related_name="academic_offerings_created", editable=False)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "academic_subject_offerings"
        constraints = [
            models.UniqueConstraint(fields=["semester", "section", "subject"], name="academic_offerings_natural_key"),
            models.CheckConstraint(condition=Q(mis_code__isnull=True) | ~Q(mis_code=""),
                                   name="academic_offerings_mis_code_not_blank"),
            # Proposed policy (isolated implementation and testing only; see academic.0006).
            models.UniqueConstraint(fields=["semester", "mis_code"], name="academic_offerings_semester_mis_unique"),
        ]


    def __str__(self):
        return f"{self.mis_code or 'Uncoded class'} — {self.subject.code}, {self.section.short_name}"


class TeachingAssignment(models.Model):
    """clearance.teaching_assignments.manage: one instructor for one offering, with full history.

    Independent of the optional class section adviser. ``active_slot`` is 1 only while Active
    (UNIQUE with the offering): at most one current
    instructor per offering on MySQL. Ended rows are kept; nothing is ever overwritten.
    """

    assignment_id = models.AutoField(primary_key=True)
    offering = models.ForeignKey(SubjectOffering, db_column="offering_id", on_delete=models.PROTECT,
                                 related_name="teaching_assignments")
    instructor = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="instructor_account_id",
                                   on_delete=models.PROTECT, related_name="teaching_assignments")
    status = MySQLEnumField(max_length=6, choices=AssignmentStatus.choices, default=AssignmentStatus.ACTIVE,
                            db_default=AssignmentStatus.ACTIVE)
    active_slot = models.PositiveSmallIntegerField(null=True, blank=True, editable=False)
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="assigned_by", on_delete=models.PROTECT,
                                    related_name="teaching_assignments_made", editable=False)
    assigned_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    ended_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="ended_by", on_delete=models.PROTECT,
                                 related_name="teaching_assignments_ended", null=True, blank=True, editable=False)
    ended_at = MySQLTimestampField(null=True, blank=True, editable=False)
    end_reason = models.CharField(max_length=40, null=True, blank=True)

    class Meta:
        db_table = "academic_teaching_assignments"
        constraints = [
            models.UniqueConstraint(fields=["offering", "active_slot"], name="academic_teaching_one_active"),
            models.CheckConstraint(
                condition=(Q(status=AssignmentStatus.ACTIVE, active_slot__isnull=False, active_slot=1,
                             ended_at__isnull=True)
                           | Q(status=AssignmentStatus.ENDED, active_slot__isnull=True, ended_at__isnull=False,
                               ended_by__isnull=False)),
                name="academic_teaching_lifecycle_consistent"),
        ]


class AcademicConfigurationAuditLog(models.Model):
    """Append-only, attributable history of academic-configuration changes (plain entity IDs)."""

    academic_configuration_audit_log_id = models.AutoField(primary_key=True)
    actor_account = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="actor_account_id",
                                      on_delete=models.PROTECT, related_name="academic_configuration_audit_actions")
    acting_role_id = models.PositiveIntegerField(null=True, blank=True)
    action = models.CharField(max_length=60)
    entity_type = models.CharField(max_length=30)
    entity_id = models.PositiveIntegerField()
    old_value = models.JSONField(null=True, blank=True)
    new_value = models.JSONField(null=True, blank=True)
    reason = models.CharField(max_length=40)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "academic_configuration_audit_logs"
        indexes = [models.Index(fields=["entity_type", "entity_id", "academic_configuration_audit_log_id"],
                                name="academic_config_audit_idx")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Academic-configuration audit entries are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Academic-configuration audit entries are append-only.")


# ---- Student Semester Onboarding (WF-05.05) and official verification (WF-05.04 minimum) -------
# CTU's official enrollment system stays authoritative: EnrollmentEvidence records WHAT was verified
# (a controlled reference only, never a document), WHO verified it and WHEN. Participation exists only
# after the atomic finalization in apps.academic.onboarding (or the evidenced WF11-D14 correction).


class StudentType(models.TextChoices):
    REGULAR = "Regular", "Regular"
    IRREGULAR = "Irregular", "Irregular"


class EntryClassification(models.TextChoices):
    """WF-07.08 scenario recorded from official CTU records (no other student categories)."""

    CONTINUING = "continuing", "Continuing"
    RETURNING = "returning", "Returning"
    NEWCOMER = "newcomer", "Newcomer"
    TRANSFEREE = "transferee", "Transferee"


class EvidenceSource(models.TextChoices):
    IN_PERSON = "in_person", "In-person School Admin verification"     # R-02 lane 2
    CTU_INTEGRATION = "ctu_integration", "Approved CTU integration"     # R-02 lane 1: no runtime writer exists


class VerificationStatus(models.TextChoices):
    VERIFIED = "Verified", "Verified"
    REVOKED = "Revoked", "Revoked"


class EnrollmentEvidence(models.Model):
    evidence_id = models.AutoField(primary_key=True)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="student_account_id", on_delete=models.PROTECT,
                                related_name="enrollment_evidence")
    semester = models.ForeignKey(Semester, db_column="semester_id", on_delete=models.PROTECT, related_name="enrollment_evidence")
    source_type = MySQLEnumField(max_length=15, choices=EvidenceSource.choices)
    source_reference = models.CharField(max_length=80)  # controlled document/control number only
    source_as_of = models.DateField(null=True, blank=True)
    entry_classification = MySQLEnumField(max_length=10, choices=EntryClassification.choices)
    course = models.ForeignKey(Course, db_column="course_id", on_delete=models.PROTECT, related_name="enrollment_evidence")
    year_level = models.PositiveSmallIntegerField()
    status = MySQLEnumField(max_length=8, choices=VerificationStatus.choices, default=VerificationStatus.VERIFIED,
                            db_default=VerificationStatus.VERIFIED)
    active_slot = models.PositiveSmallIntegerField(null=True, blank=True, editable=False)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="verified_by", on_delete=models.PROTECT,
                                    related_name="enrollment_evidence_verified", null=True, blank=True)
    verified_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    revoked_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="revoked_by", on_delete=models.PROTECT,
                                   related_name="enrollment_evidence_revoked", null=True, blank=True)
    revoked_at = MySQLTimestampField(null=True, blank=True, editable=False)
    revoke_reason = models.CharField(max_length=40, null=True, blank=True)
    version = models.PositiveIntegerField(default=1, db_default=1)

    class Meta:
        db_table = "academic_enrollment_evidence"
        constraints = [
            models.UniqueConstraint(fields=["student", "semester", "active_slot"], name="academic_evidence_one_verified"),
            models.CheckConstraint(condition=Q(year_level__gte=MIN_YEAR_LEVEL, year_level__lte=MAX_YEAR_LEVEL),
                                   name="academic_evidence_year_level_range"),
            models.CheckConstraint(
                condition=(Q(status=VerificationStatus.VERIFIED, active_slot__isnull=False, active_slot=1,
                             revoked_at__isnull=True)
                           | Q(status=VerificationStatus.REVOKED, active_slot__isnull=True, revoked_at__isnull=False)),
                name="academic_evidence_lifecycle_consistent"),
            # In-person evidence is always attributable to the verifying School Admin.
            models.CheckConstraint(condition=~Q(source_type=EvidenceSource.IN_PERSON) | Q(verified_by__isnull=False),
                                   name="academic_evidence_in_person_attributed"),
        ]


    def __str__(self):
        return f"{self.student} — {self.source_reference}"


class EnrollmentEvidenceSubject(models.Model):
    evidence = models.ForeignKey(EnrollmentEvidence, db_column="evidence_id", on_delete=models.PROTECT, related_name="subjects")
    subject = models.ForeignKey(Subject, db_column="subject_id", on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = "academic_enrollment_evidence_subjects"
        constraints = [models.UniqueConstraint(fields=["evidence", "subject"], name="academic_evidence_subject_unique")]


class EnrollmentGapException(models.Model):
    """School Admin-verified, CTU-evidenced NON-enrollment of a Student in one past semester (WF11-D15/16).
    Lets a returning Student onboard despite an older Uncleared clearance; never clears or waives anything."""

    gap_id = models.AutoField(primary_key=True)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="student_account_id", on_delete=models.PROTECT,
                                related_name="enrollment_gaps")
    semester = models.ForeignKey(Semester, db_column="semester_id", on_delete=models.PROTECT, related_name="enrollment_gaps")
    source_reference = models.CharField(max_length=80)
    status = MySQLEnumField(max_length=8, choices=VerificationStatus.choices, default=VerificationStatus.VERIFIED,
                            db_default=VerificationStatus.VERIFIED)
    active_slot = models.PositiveSmallIntegerField(null=True, blank=True, editable=False)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="verified_by", on_delete=models.PROTECT,
                                    related_name="enrollment_gaps_verified")
    verified_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    revoked_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="revoked_by", on_delete=models.PROTECT,
                                   related_name="enrollment_gaps_revoked", null=True, blank=True)
    revoked_at = MySQLTimestampField(null=True, blank=True, editable=False)
    version = models.PositiveIntegerField(default=1, db_default=1)

    class Meta:
        db_table = "academic_enrollment_gap_exceptions"
        constraints = [
            models.UniqueConstraint(fields=["student", "semester", "active_slot"], name="academic_gap_one_verified"),
            models.CheckConstraint(
                condition=(Q(status=VerificationStatus.VERIFIED, active_slot__isnull=False, active_slot=1,
                             revoked_at__isnull=True)
                           | Q(status=VerificationStatus.REVOKED, active_slot__isnull=True, revoked_at__isnull=False)),
                name="academic_gap_lifecycle_consistent"),
        ]


class OnboardingStatus(models.TextChoices):
    """Draft until the atomic finalization completes it. The former ``PendingVerification`` waiting
    state was removed by academic.0005 (legacy rows were returned to an editable Draft)."""

    DRAFT = "Draft", "Draft"
    COMPLETED = "Completed", "Completed"


class SemesterOnboarding(models.Model):
    """The Student's recoverable wizard state for one semester. A Draft is never participation.

    Step 1 ``student_type``; Step 2 academic information (``course``, ``year_level``, ``section``;
    ``course_confirmed``); Step 3 enrolled offerings (``subjects_confirmed``); Step 4 review. Every
    change advances ``version``, so a review confirmed against an older state is refused.
    """

    onboarding_id = models.AutoField(primary_key=True)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="student_account_id", on_delete=models.PROTECT,
                                related_name="semester_onboardings")
    semester = models.ForeignKey(Semester, db_column="semester_id", on_delete=models.PROTECT, related_name="onboardings")
    status = MySQLEnumField(max_length=9, choices=OnboardingStatus.choices, default=OnboardingStatus.DRAFT,
                            db_default=OnboardingStatus.DRAFT)
    student_type = MySQLEnumField(max_length=9, choices=StudentType.choices, null=True, blank=True)
    course = models.ForeignKey(Course, db_column="course_id", on_delete=models.PROTECT, null=True, blank=True,
                               related_name="onboardings")
    year_level = models.PositiveSmallIntegerField(null=True, blank=True)
    section = models.ForeignKey(Section, db_column="section_id", on_delete=models.PROTECT, null=True, blank=True,
                                related_name="onboardings")
    subjects_confirmed = models.BooleanField(default=False, db_default=False)
    course_confirmed = models.BooleanField(default=False, db_default=False)
    version = models.PositiveIntegerField(default=1, db_default=1)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    updated_at = MySQLTimestampField(db_default=CurrentTimestamp())
    completed_at = MySQLTimestampField(null=True, blank=True, editable=False)

    class Meta:
        db_table = "academic_semester_onboardings"
        constraints = [
            models.UniqueConstraint(fields=["student", "semester"], name="academic_onboarding_unique"),
            models.CheckConstraint(condition=Q(year_level__isnull=True)
                                   | Q(year_level__gte=MIN_YEAR_LEVEL, year_level__lte=MAX_YEAR_LEVEL),
                                   name="academic_onboarding_year_level_range"),
            models.CheckConstraint(
                condition=~Q(status=OnboardingStatus.COMPLETED)
                | Q(completed_at__isnull=False, student_type__isnull=False, course__isnull=False, year_level__isnull=False,
                    subjects_confirmed=True, course_confirmed=True),
                name="academic_onboarding_completed_consistent"),
        ]


    def __str__(self):
        return f"{self.student} — {self.semester}"


class SemesterOnboardingSubject(models.Model):
    onboarding = models.ForeignKey(SemesterOnboarding, db_column="onboarding_id", on_delete=models.PROTECT, related_name="subjects")
    offering = models.ForeignKey(SubjectOffering, db_column="offering_id", on_delete=models.PROTECT, related_name="+")
    subject = models.ForeignKey(Subject, db_column="subject_id", on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = "academic_semester_onboarding_subjects"
        constraints = [models.UniqueConstraint(fields=["onboarding", "subject"], name="academic_onboarding_subject_unique")]


class ParticipationSource(models.TextChoices):
    ONBOARDING = "onboarding", "Student Semester Onboarding"
    HISTORICAL_CORRECTION = "historical_correction", "Evidenced historical correction"


class VerificationBasis(models.TextChoices):
    """Provenance of a participation's academic information (academic.0005).

    ``student_confirmed``: the Student's own explicit confirmation in onboarding, with no matching
    verified CTU record. It is never presented as independently verified, and no evidence row is
    created for it. ``verified_evidence``: backed by a Verified EnrollmentEvidence record (an approved
    CTU integration or an in-person School Admin verification), as every historical correction is.
    """

    STUDENT_CONFIRMED = "student_confirmed", "Student-confirmed"
    VERIFIED_EVIDENCE = "verified_evidence", "Independently verified"


class SemesterParticipation(models.Model):
    participation_id = models.AutoField(primary_key=True)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="student_account_id", on_delete=models.PROTECT,
                                related_name="semester_participations")
    semester = models.ForeignKey(Semester, db_column="semester_id", on_delete=models.PROTECT, related_name="participations")
    onboarding = models.OneToOneField(SemesterOnboarding, db_column="onboarding_id", on_delete=models.PROTECT, null=True,
                                      blank=True, related_name="participation")
    evidence = models.ForeignKey(EnrollmentEvidence, db_column="evidence_id", on_delete=models.PROTECT,
                                 related_name="participations", null=True, blank=True)
    verification_basis = MySQLEnumField(max_length=17, choices=VerificationBasis.choices)
    source = MySQLEnumField(max_length=21, choices=ParticipationSource.choices)
    student_type = MySQLEnumField(max_length=9, choices=StudentType.choices)
    course = models.ForeignKey(Course, db_column="course_id", on_delete=models.PROTECT, related_name="participations")
    year_level = models.PositiveSmallIntegerField()
    section = models.ForeignKey(Section, db_column="section_id", on_delete=models.PROTECT, null=True, blank=True,
                                related_name="participations")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="created_by", on_delete=models.PROTECT,
                                   related_name="participations_created")
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "academic_semester_participations"
        constraints = [
            models.UniqueConstraint(fields=["student", "semester"], name="academic_participation_unique"),
            models.CheckConstraint(condition=Q(year_level__gte=MIN_YEAR_LEVEL, year_level__lte=MAX_YEAR_LEVEL),
                                   name="academic_participation_year_level_range"),
            models.CheckConstraint(condition=~Q(source=ParticipationSource.ONBOARDING) | Q(onboarding__isnull=False),
                                   name="academic_participation_onboarding_link"),
            # Honest provenance: verified means a real evidence row; student-confirmed means none, and only
            # ordinary onboarding may be student-confirmed (a historical correction always needs evidence).
            models.CheckConstraint(
                condition=(Q(verification_basis=VerificationBasis.VERIFIED_EVIDENCE, evidence__isnull=False)
                           | Q(verification_basis=VerificationBasis.STUDENT_CONFIRMED, evidence__isnull=True,
                               source=ParticipationSource.ONBOARDING)),
                name="academic_participation_basis_consistent"),
        ]


    def __str__(self):
        return f"{self.student} — {self.semester}"


class ParticipationSubject(models.Model):
    participation = models.ForeignKey(SemesterParticipation, db_column="participation_id", on_delete=models.PROTECT,
                                      related_name="subjects")
    subject = models.ForeignKey(Subject, db_column="subject_id", on_delete=models.PROTECT, related_name="+")
    offering = models.ForeignKey(SubjectOffering, db_column="offering_id", on_delete=models.PROTECT, related_name="+")
    instructor = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="instructor_account_id", on_delete=models.PROTECT,
                                   related_name="+")

    class Meta:
        db_table = "academic_participation_subjects"
        constraints = [models.UniqueConstraint(fields=["participation", "subject"], name="academic_participation_subject_unique")]
