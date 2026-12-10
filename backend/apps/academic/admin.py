from django import forms
from django.contrib import admin
from django.utils import timezone

from config.admin_models import AttributedAdmin, EvidenceAdmin, WorkspaceModelAdmin

from . import configuration, periods, services, teaching
from .models import (
    AcademicConfigurationAuditLog, AcademicPeriodAuditLog, AssignmentStatus, Course, CurriculumStatus,
    CurriculumSubject, CurriculumVersion, EnrollmentEvidence, EnrollmentEvidenceSubject, EnrollmentGapException,
    EvidenceSource, OnboardingStatus, ParticipationSubject, SchoolYear, Section, Semester, SemesterOnboarding,
    SemesterOnboardingSubject, SemesterParticipation, SemesterStatus, SemesterTerm, Subject, SubjectOffering,
    TeachingAssignment, VerificationStatus,
)


@admin.register(SchoolYear)
class SchoolYearAdmin(AttributedAdmin):
    list_display = ("start_year", "end_year", "created_by", "updated_at")
    search_fields = ("=start_year",)
    ordering = ("-start_year",)
    readonly_fields = ("created_by", "created_at", "updated_at")

    def save_model(self, request, obj, form, change):
        before = None
        if change:
            previous = SchoolYear.objects.select_for_update().get(pk=obj.pk)
            semesters = list(previous.semesters.select_for_update().order_by("term"))
            if services.deletion_blocker(previous, semesters):
                raise forms.ValidationError("Only an unused draft school year can be renumbered.")
            if any(periods.range_problem(row.start_date, row.end_date, obj.start_year) for row in semesters):
                raise forms.ValidationError("One or more semester dates would fall outside the new school year.")
            before = {"start_year": previous.start_year}
        super().save_model(request, obj, form, change)
        if not change:
            Semester.objects.bulk_create([Semester(school_year=obj, term=term) for term in SemesterTerm.values])
        services.write_audit(
            services.Authorization(request.user, None), action="academic.school_year.admin_save",
            school_year_id=obj.pk, old_value=before, new_value={"start_year": obj.start_year}, reason="framework_admin",
        )

    def get_deleted_objects(self, objs, request):
        deleted, counts, perms, protected = super().get_deleted_objects(objs, request)
        # The Admin deletes the two unused draft children together with their year.
        for year in objs:
            pair = list(year.semesters.all())
            if services.deletion_blocker(year, pair) is None:
                children, child_counts, child_perms, child_protected = super().get_deleted_objects(pair, request)
                protected = [item for item in protected if item not in children]
                deleted.extend(children)
                # Semester deletion belongs to the pair operation, not its individual Admin page.
                perms.discard(Semester._meta.verbose_name)
                perms.update(child_perms - {Semester._meta.verbose_name})
                protected.extend(child_protected)
                for name, count in child_counts.items():
                    counts[name] = counts.get(name, 0) + count
        return deleted, counts, perms, protected

    def delete_model(self, request, obj):
        year = SchoolYear.objects.select_for_update().get(pk=obj.pk)
        pair = list(year.semesters.select_for_update().order_by("term"))
        if services.deletion_blocker(year, pair):
            raise forms.ValidationError("Only an unused draft school year and its two semesters can be deleted.")
        services.write_audit(
            services.Authorization(request.user, None), action=services.DELETE_ACTION,
            school_year_id=year.pk, old_value={"start_year": year.start_year,
                                              "semesters": [services.semester_snapshot(row) for row in pair]},
            reason=services.REASON_DELETE,
        )
        year.semesters.all().delete()
        year.delete()

    def delete_queryset(self, request, queryset):
        for year in queryset.order_by("pk"):
            self.delete_model(request, year)


@admin.register(Semester)
class SemesterAdmin(WorkspaceModelAdmin):
    list_display = ("school_year", "term", "status", "start_date", "end_date")
    list_filter = ("status", "term", "school_year")
    search_fields = ("=school_year__start_year",)
    ordering = ("-school_year__start_year", "term")
    readonly_fields = ("school_year", "term", "version", "activated_at", "closed_at", "archived_at", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False  # created with the SchoolYear pair

    def has_delete_permission(self, request, obj=None):
        return False  # deleted with the unused SchoolYear pair

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.status in (SemesterStatus.CLOSED, SemesterStatus.ARCHIVED):
            return (*self.readonly_fields, "start_date", "end_date")
        return self.readonly_fields

    def save_model(self, request, obj, form, change):
        year = SchoolYear.objects.select_for_update().get(pk=obj.school_year_id)
        pair = list(year.semesters.select_for_update().order_by("pk"))
        current = next(row for row in pair if row.pk == obj.pk)
        sibling = next((row for row in pair if row.pk != obj.pk), None)
        if sibling is None:
            raise forms.ValidationError("The school year is missing its other semester.")
        before = services.semester_snapshot(current)
        transitions = {
            SemesterStatus.DRAFT: {SemesterStatus.ACTIVE},
            SemesterStatus.ACTIVE: {SemesterStatus.DEACTIVATED, SemesterStatus.CLOSED},
            SemesterStatus.DEACTIVATED: {SemesterStatus.ACTIVE},
            SemesterStatus.CLOSED: {SemesterStatus.ARCHIVED},
            SemesterStatus.ARCHIVED: set(),
        }
        if obj.status != current.status and obj.status not in transitions[current.status]:
            raise forms.ValidationError("That semester status transition is invalid.")
        if current.status in (SemesterStatus.CLOSED, SemesterStatus.ARCHIVED):
            obj.start_date, obj.end_date = current.start_date, current.end_date
        first, second = (obj, sibling) if obj.term == SemesterTerm.FIRST else (sibling, obj)
        if periods.range_problem(obj.start_date, obj.end_date, year.start_year) or periods.terms_overlap(
            (first.start_date, first.end_date), (second.start_date, second.end_date),
        ):
            raise forms.ValidationError("Dates must be in the school year and the first semester must precede the second.")
        now = timezone.now()
        obj.active_slot = 1 if obj.status == SemesterStatus.ACTIVE else None
        obj.activated_at, obj.closed_at, obj.archived_at = current.activated_at, current.closed_at, current.archived_at
        if obj.status == SemesterStatus.ACTIVE and current.status != obj.status:
            missing = services.activation_missing(obj)
            if missing:
                raise forms.ValidationError("Semester activation prerequisites are incomplete: " + ", ".join(missing))
            obj.activated_at = obj.activated_at or now
        if obj.status == SemesterStatus.CLOSED and current.status != obj.status:
            obj.closed_at = now
        if obj.status == SemesterStatus.ARCHIVED and current.status != obj.status:
            obj.archived_at = now
        obj.version, obj.updated_at = current.version + 1, now
        obj.full_clean()
        obj.save()
        SchoolYear.objects.filter(pk=year.pk).update(updated_at=now)
        services.write_audit(
            services.Authorization(request.user, None), action="academic.semester.admin_change",
            school_year_id=year.pk, semester_id=obj.pk, old_value=before,
            new_value=services.semester_snapshot(obj), reason="framework_admin",
        )


class AcademicCodeForm(forms.ModelForm):
    def clean_code(self):
        try:
            return configuration.normalize_code(self.cleaned_data["code"], "code")
        except services.AcademicPeriodInvalid as exc:
            raise forms.ValidationError("Enter a valid academic code.") from exc


@admin.register(Course)
class CourseAdmin(AttributedAdmin):
    form = AcademicCodeForm
    list_display = ("code", "name", "status")
    list_filter = ("status",)
    search_fields = ("code", "name")
    ordering = ("code",)

    def save_model(self, request, obj, form, change):
        if change and "code" in form.changed_data:
            current = Course.objects.select_for_update().get(pk=obj.pk)
            if current.code != obj.code and configuration.course_in_use(current):
                raise forms.ValidationError("The course code is used in published records.")
        super().save_model(request, obj, form, change)


@admin.register(Subject)
class SubjectAdmin(AttributedAdmin):
    form = AcademicCodeForm
    list_display = ("code", "title", "units", "status")
    list_filter = ("status",)
    search_fields = ("code", "title")
    ordering = ("code",)

    def save_model(self, request, obj, form, change):
        if change and {"code", "title", "units"} & set(form.changed_data):
            current = Subject.objects.select_for_update().get(pk=obj.pk)
            if configuration.subject_in_use(current):
                raise forms.ValidationError("This subject definition is used in a curriculum or class.")
        super().save_model(request, obj, form, change)


@admin.register(Section)
class SectionAdmin(AttributedAdmin):
    list_display = ("display_name", "adviser", "status")
    list_filter = ("course", "year_level", "status")
    search_fields = ("course__code", "adviser__school_id")
    autocomplete_fields = ("course", "adviser")
    ordering = ("course__code", "year_level", "section_letter")

    def save_model(self, request, obj, form, change):
        from apps.clearance.services import lock_for_adviser_change, transfer_class_adviser_requirements

        adviser_changed = change and "adviser" in form.changed_data
        previous_adviser_id = None
        if adviser_changed:
            lock_for_adviser_change()  # the same first lock as every clearance request and decision
            previous_adviser_id = Section.objects.select_for_update().get(pk=obj.pk).adviser_id
        if change and {"course", "year_level", "section_letter"} & set(form.changed_data):
            current = Section.objects.select_for_update().get(pk=obj.pk)
            if any(configuration.section_references(current).values()):
                raise forms.ValidationError("This section identity is used by classes or student records.")
        if obj.adviser_id and (not change or "adviser" in form.changed_data):
            try:
                teaching.lock_eligible_instructor(obj.adviser_id)
            except (services.AcademicPeriodNotFound, configuration.ConfigurationConflict) as exc:
                raise forms.ValidationError("Choose an eligible Instructor for the section adviser.") from exc
        super().save_model(request, obj, form, change)
        if adviser_changed:
            # Business rule 19, as in Academic Configuration: audited transfer of the unfinished Class Adviser work.
            transfer_class_adviser_requirements(section_id=obj.pk, previous_adviser_id=previous_adviser_id,
                                                new_adviser_id=obj.adviser_id, changed_by_id=request.user.pk)


@admin.register(CurriculumVersion)
class CurriculumVersionAdmin(AttributedAdmin):
    list_display = ("course", "label", "year_level", "status")
    list_filter = ("status", "course", "year_level")
    search_fields = ("course__code", "label")
    autocomplete_fields = ("course",)
    ordering = ("course__code", "year_level", "label")
    readonly_fields = (*AttributedAdmin.readonly_fields, "published_at", "superseded_at")

    def save_model(self, request, obj, form, change):
        previous = CurriculumVersion.objects.select_for_update().get(pk=obj.pk) if change else None
        if previous and previous.entries.filter(offerings__isnull=False).exists():
            if {"course", "year_level", "label", "effective_start_year"} & set(form.changed_data):
                raise forms.ValidationError("Create a new curriculum version when a class uses this plan.")
        if previous and previous.status != CurriculumStatus.DRAFT and obj.status == CurriculumStatus.DRAFT:
            raise forms.ValidationError("A published or superseded curriculum cannot return to draft.")
        if previous and previous.status == CurriculumStatus.SUPERSEDED and obj.status != previous.status:
            raise forms.ValidationError("The superseded curriculum is historical.")
        if obj.status in (CurriculumStatus.PUBLISHED, CurriculumStatus.SUPERSEDED):
            obj.published_at = (previous.published_at if previous else None) or timezone.now()
        if obj.status == CurriculumStatus.SUPERSEDED:
            obj.superseded_at = (previous.superseded_at if previous else None) or timezone.now()
        super().save_model(request, obj, form, change)


@admin.register(CurriculumSubject)
class CurriculumSubjectAdmin(WorkspaceModelAdmin):
    list_display = ("curriculum", "subject", "year_level", "term")
    list_filter = ("term", "year_level")
    search_fields = ("curriculum__label", "subject__code", "subject__title")
    autocomplete_fields = ("curriculum", "subject")
    ordering = ("curriculum_id", "year_level", "term", "subject__code")

    def save_model(self, request, obj, form, change):
        if change and CurriculumSubject.objects.select_for_update().get(pk=obj.pk).offerings.exists():
            raise forms.ValidationError("A class uses this curriculum entry. Create a new plan version to change it.")
        if obj.curriculum.year_level and obj.curriculum.year_level != obj.year_level:
            raise forms.ValidationError("The subject year level must match the curriculum.")
        super().save_model(request, obj, form, change)


@admin.register(SubjectOffering)
class SubjectOfferingAdmin(AttributedAdmin):
    list_display = ("mis_code", "semester", "section", "subject")
    list_filter = ("semester", "section__course")
    search_fields = ("mis_code", "subject__code", "subject__title")
    autocomplete_fields = ("semester", "section", "curriculum_subject")
    readonly_fields = ("subject", "created_by", "created_at")
    ordering = ("-semester_id", "mis_code")

    def save_model(self, request, obj, form, change):
        if obj.semester.status in (SemesterStatus.CLOSED, SemesterStatus.ARCHIVED):
            raise forms.ValidationError("The class belongs to a historical semester.")
        if change:
            current = SubjectOffering.objects.select_for_update().get(pk=obj.pk)
            if (current.semester.status in (SemesterStatus.CLOSED, SemesterStatus.ARCHIVED)
                    or configuration.offering_student_referenced(current.pk)
                    or ({"semester", "section", "curriculum_subject"} & set(form.changed_data)
                        and current.teaching_assignments.exists())):
                raise forms.ValidationError("This class is already in use or belongs to a historical semester.")
        entry = obj.curriculum_subject
        if (entry.curriculum.course_id, entry.year_level, entry.term) != (obj.section.course_id, obj.section.year_level, obj.semester.term):
            raise forms.ValidationError("The curriculum entry must match the course, year level and semester term.")
        try:
            obj.mis_code = configuration.parse_mis_code(obj.mis_code)
        except services.AcademicPeriodInvalid as exc:
            raise forms.ValidationError("Enter a valid class MIS code.") from exc
        obj.subject = entry.subject
        obj.validate_constraints()
        super().save_model(request, obj, form, change)


@admin.register(TeachingAssignment)
class TeachingAssignmentAdmin(AttributedAdmin):
    list_display = ("offering", "instructor", "status", "assigned_at")
    list_filter = ("status", "offering__semester")
    search_fields = ("offering__mis_code", "offering__subject__code", "instructor__school_id")
    autocomplete_fields = ("offering", "instructor")
    actor_field = "assigned_by"
    readonly_fields = ("assigned_by", "assigned_at", "ended_by", "ended_at")
    ordering = ("-assigned_at", "-pk")

    def get_readonly_fields(self, request, obj=None):
        return (*self.readonly_fields, "offering", "instructor") if obj else self.readonly_fields

    def save_model(self, request, obj, form, change):
        SubjectOffering.objects.select_for_update().get(pk=obj.offering_id)
        if change:
            current = TeachingAssignment.objects.select_for_update().get(pk=obj.pk)
            if current.status == AssignmentStatus.ENDED:
                raise forms.ValidationError("An ended assignment is historical.")
            if obj.status == AssignmentStatus.ENDED:
                self._check_unresolved(current)
                obj.ended_by, obj.ended_at = request.user, timezone.now()
        elif obj.status != AssignmentStatus.ACTIVE or not teaching.instructor_eligible(obj.instructor_id):
            raise forms.ValidationError("A new assignment requires an eligible active Instructor.")
        obj.active_slot = 1 if obj.status == AssignmentStatus.ACTIVE else None
        super().save_model(request, obj, form, change)

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and (obj is None or obj.status == AssignmentStatus.ACTIVE)

    def delete_queryset(self, request, queryset):
        list(SubjectOffering.objects.select_for_update().filter(
            pk__in=queryset.values("offering_id"),
        ).order_by("pk").values_list("pk", flat=True))
        for row in queryset.select_for_update():
            if row.status != AssignmentStatus.ACTIVE or ParticipationSubject.objects.filter(offering=row.offering).exists():
                raise forms.ValidationError("Historical or used teaching assignments are retained.")
            self._check_unresolved(row)
        super().delete_queryset(request, queryset)

    @staticmethod
    def _check_unresolved(row):
        from apps.clearance.services import unresolved_instructor_requirements

        if unresolved_instructor_requirements(row.offering_id, lock=True):
            raise forms.ValidationError("Reassign the outstanding clearance requirements before removing this instructor.")

    def delete_model(self, request, obj):
        self.delete_queryset(request, TeachingAssignment.objects.filter(pk=obj.pk))


class EnrollmentVerificationAdmin(WorkspaceModelAdmin):
    list_display = ("student", "semester", "source_reference", "status", "verified_at")
    list_filter = ("status", "semester")
    search_fields = ("student__school_id", "source_reference")
    autocomplete_fields = ("student", "semester")
    ordering = ("-verified_at", "-pk")
    readonly_fields = ("verified_by", "verified_at", "revoked_by", "revoked_at", "version")

    def save_model(self, request, obj, form, change):
        from apps.accounts.models import Account

        student = Account.objects.select_for_update().get(pk=obj.student_id)
        if change:
            previous = self.model.objects.select_for_update().get(pk=obj.pk)
            if previous.status == VerificationStatus.REVOKED:
                raise forms.ValidationError("Revoked enrollment evidence is historical.")
            if self.in_use(previous) and set(form.changed_data) - {"status", "revoke_reason"}:
                raise forms.ValidationError("Evidence used for participation cannot be rewritten.")
            obj.version = previous.version + 1
        elif obj.status != VerificationStatus.VERIFIED:
            raise forms.ValidationError("Create verification evidence with Verified status.")
        else:
            if (not student.is_active or student.request_status != "Approved" or student.is_staff
                    or not student.role_assignments.filter(role__role_name="Student", role__is_active=True).exists()):
                raise forms.ValidationError("Enrollment verification requires an active, approved Workspace student.")
            obj.verified_by = request.user
        if obj.status == VerificationStatus.REVOKED:
            obj.revoked_by, obj.revoked_at = request.user, timezone.now()
        obj.active_slot = 1 if obj.status == VerificationStatus.VERIFIED else None
        obj.full_clean()
        super().save_model(request, obj, form, change)

    def in_use(self, obj):
        return False

    def delete_queryset(self, request, queryset):
        if any(row.status == VerificationStatus.REVOKED or self.in_use(row) for row in queryset.select_for_update()):
            raise forms.ValidationError("Revoked evidence or evidence used for participation is retained.")
        super().delete_queryset(request, queryset)

    def delete_model(self, request, obj):
        self.delete_queryset(request, self.model.objects.filter(pk=obj.pk))


@admin.register(EnrollmentEvidence)
class EnrollmentEvidenceAdmin(EnrollmentVerificationAdmin):
    autocomplete_fields = (*EnrollmentVerificationAdmin.autocomplete_fields, "course")
    readonly_fields = (*EnrollmentVerificationAdmin.readonly_fields, "source_type")

    def in_use(self, obj):
        return obj.participations.exists()

    def save_model(self, request, obj, form, change):
        if not change:
            obj.source_type = EvidenceSource.IN_PERSON
        super().save_model(request, obj, form, change)


@admin.register(EnrollmentGapException)
class EnrollmentGapAdmin(EnrollmentVerificationAdmin):
    pass


@admin.register(EnrollmentEvidenceSubject)
class EnrollmentEvidenceSubjectAdmin(WorkspaceModelAdmin):
    list_display = ("evidence", "subject")
    search_fields = ("evidence__student__school_id", "subject__code", "subject__title")
    autocomplete_fields = ("evidence", "subject")
    ordering = ("evidence_id", "subject__code")

    def _lock_editable(self, ids):
        for evidence in EnrollmentEvidence.objects.select_for_update().filter(pk__in=ids).order_by("pk"):
            if evidence.status == VerificationStatus.REVOKED or evidence.participations.exists():
                raise forms.ValidationError("The subject list is part of historical verification evidence.")

    def save_model(self, request, obj, form, change):
        self._lock_editable({obj.evidence_id, form.initial.get("evidence", obj.evidence_id)})
        super().save_model(request, obj, form, change)

    def delete_queryset(self, request, queryset):
        self._lock_editable(set(queryset.values_list("evidence_id", flat=True)))
        super().delete_queryset(request, queryset)

    def delete_model(self, request, obj):
        self.delete_queryset(request, EnrollmentEvidenceSubject.objects.filter(pk=obj.pk))


@admin.register(SemesterOnboarding)
class SemesterOnboardingAdmin(WorkspaceModelAdmin):
    list_display = ("student", "semester", "student_type", "status", "updated_at")
    list_filter = ("status", "semester", "student_type")
    search_fields = ("student__school_id", "course__code")
    autocomplete_fields = ("student", "semester", "course", "section")
    readonly_fields = ("status", "course_confirmed", "subjects_confirmed", "version", "created_at", "updated_at", "completed_at")
    ordering = ("-updated_at",)

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (obj is None or obj.status == OnboardingStatus.DRAFT)

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and (obj is None or obj.status == OnboardingStatus.DRAFT)

    def save_model(self, request, obj, form, change):
        if obj.section and (obj.course_id, obj.year_level) != (obj.section.course_id, obj.section.year_level):
            raise forms.ValidationError("The section must match the chosen course and year level.")
        if change:
            current = SemesterOnboarding.objects.select_for_update().get(pk=obj.pk)
            if current.status != OnboardingStatus.DRAFT:
                raise forms.ValidationError("The onboarding has already completed.")
            if {"student", "semester", "student_type", "course", "year_level", "section"} & set(form.changed_data):
                current.subjects.all().delete()
                obj.course_confirmed = obj.subjects_confirmed = False
            obj.version = current.version + 1
        obj.updated_at = timezone.now()
        super().save_model(request, obj, form, change)

    def delete_queryset(self, request, queryset):
        if any(row.status != OnboardingStatus.DRAFT for row in queryset.select_for_update()):
            raise forms.ValidationError("Completed onboarding evidence is retained.")
        super().delete_queryset(request, queryset)

    def delete_model(self, request, obj):
        self.delete_queryset(request, SemesterOnboarding.objects.filter(pk=obj.pk))


@admin.register(SemesterOnboardingSubject)
class SemesterOnboardingSubjectAdmin(WorkspaceModelAdmin):
    list_display = ("onboarding", "offering", "subject")
    search_fields = ("onboarding__student__school_id", "offering__mis_code", "subject__code")
    autocomplete_fields = ("onboarding", "offering")
    readonly_fields = ("subject",)
    ordering = ("onboarding_id", "subject__code")

    def _lock_drafts(self, ids):
        drafts = list(SemesterOnboarding.objects.select_for_update().filter(pk__in=ids).order_by("pk"))
        if any(draft.status != OnboardingStatus.DRAFT for draft in drafts):
            raise forms.ValidationError("Completed onboarding evidence is retained.")
        for draft in drafts:
            SemesterOnboarding.objects.filter(pk=draft.pk).update(
                subjects_confirmed=False, version=draft.version + 1, updated_at=timezone.now(),
            )

    def save_model(self, request, obj, form, change):
        self._lock_drafts({obj.onboarding_id, form.initial.get("onboarding", obj.onboarding_id)})
        if obj.onboarding.semester_id != obj.offering.semester_id:
            raise forms.ValidationError("Select a class from the onboarding semester.")
        obj.subject_id = obj.offering.subject_id
        obj.validate_constraints()
        super().save_model(request, obj, form, change)

    def delete_queryset(self, request, queryset):
        self._lock_drafts(set(queryset.values_list("onboarding_id", flat=True)))
        super().delete_queryset(request, queryset)

    def delete_model(self, request, obj):
        self.delete_queryset(request, SemesterOnboardingSubject.objects.filter(pk=obj.pk))


@admin.register(SemesterParticipation)
class SemesterParticipationAdmin(EvidenceAdmin):
    list_display = ("student", "semester", "course", "year_level", "verification_basis")
    list_filter = ("semester", "verification_basis", "source")
    search_fields = ("student__school_id", "course__code")
    ordering = ("-created_at",)
    fields = readonly_fields = (*list_display, "onboarding", "evidence", "source", "student_type", "section", "created_by", "created_at")


@admin.register(ParticipationSubject)
class ParticipationSubjectAdmin(EvidenceAdmin):
    list_display = ("participation", "subject", "offering", "instructor")
    search_fields = ("participation__student__school_id", "subject__code", "offering__mis_code", "instructor__school_id")
    fields = readonly_fields = list_display
    ordering = ("participation_id", "subject__code")


@admin.register(AcademicPeriodAuditLog)
class AcademicPeriodAuditAdmin(EvidenceAdmin):
    list_display = ("action", "school_year_id", "semester_id", "actor_account", "created_at")
    search_fields = ("action", "actor_account__school_id", "=school_year_id", "=semester_id")
    list_filter = ("action",)
    fields = readonly_fields = (*list_display, "reason", "reason_note", "old_value", "new_value")
    ordering = ("-created_at", "-pk")


@admin.register(AcademicConfigurationAuditLog)
class AcademicConfigurationAuditAdmin(EvidenceAdmin):
    list_display = ("action", "entity_type", "entity_id", "actor_account", "created_at")
    search_fields = ("action", "actor_account__school_id", "=entity_id")
    list_filter = ("entity_type", "action")
    fields = readonly_fields = (*list_display, "reason", "old_value", "new_value")
    ordering = ("-created_at", "-pk")
