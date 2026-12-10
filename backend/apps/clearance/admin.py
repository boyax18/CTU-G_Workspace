from django import forms
from django.contrib import admin

from apps.access_control.models import Service
from apps.academic.models import Semester, SemesterParticipation, SemesterStatus
from apps.academic.services import SERVICE_CODE as ACADEMIC_SERVICE
from apps.academic.teaching import current_assignment, instructor_eligible
from config.admin_models import EvidenceAdmin, WorkspaceModelAdmin

from .models import (
    ClassAdviserChange, ClearanceCompletion, ClearanceDocumentSnapshot, ClearanceReconciliation, ClearanceRequest,
    ClearanceRequirement, ClearanceStatus,
    DepartmentalAppointment, RequirementAssignmentChange, RequirementKind, RequirementSignoff, RequirementStatus,
    SemesterClearance,
)
from .services import ClearanceCreationRefused, create_semester_clearance


@admin.register(SemesterClearance)
class SemesterClearanceAdmin(WorkspaceModelAdmin):
    list_display = ("student", "semester", "status", "created_at", "cleared_at")
    list_filter = ("status", "semester")
    search_fields = ("student__school_id", "=semester__school_year__start_year")
    autocomplete_fields = ("participation",)
    readonly_fields = ("student", "semester", "status", "created_at", "cleared_at")
    ordering = ("-semester_id", "student__school_id")

    def get_readonly_fields(self, request, obj=None):
        return (*self.readonly_fields, "participation") if obj else self.readonly_fields

    def save_model(self, request, obj, form, change):
        if change:
            return  # Status and timestamps come from signing, never from a manual field edit.
        list(Service.objects.select_for_update().filter(service_code=ACADEMIC_SERVICE).values_list("pk", flat=True))
        semester_id = SemesterParticipation.objects.values_list("semester_id", flat=True).get(pk=obj.participation_id)
        semester = Semester.objects.select_for_update().get(pk=semester_id)
        participation = SemesterParticipation.objects.select_for_update().get(pk=obj.participation_id)
        if semester.status == SemesterStatus.ARCHIVED:
            raise forms.ValidationError("Archived clearances can only be created through historical participation correction.")
        try:
            created = create_semester_clearance(participation, list(participation.subjects.all()))
        except ClearanceCreationRefused as exc:
            raise forms.ValidationError("Check the persisted participation and its assigned instructors before generating clearance.") from exc
        obj.pk, obj.student_id, obj.semester_id = created.pk, created.student_id, created.semester_id
        obj._state.adding, obj._state.db = False, created._state.db

    def has_change_permission(self, request, obj=None):
        # The header is generated from participation; pending requirements have their own edit forms.
        return False

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and (
            obj is None or (obj.status == ClearanceStatus.UNCLEARED and obj.semester.status != SemesterStatus.ARCHIVED))

@admin.register(ClearanceRequirement)
class ClearanceRequirementAdmin(WorkspaceModelAdmin):
    list_display = ("clearance", "kind", "subject", "signatory", "status")
    list_filter = ("kind", "status", "clearance__semester")
    search_fields = ("clearance__student__school_id", "subject__code", "signatory__school_id")
    autocomplete_fields = ("clearance", "subject", "offering", "signatory")
    readonly_fields = ("requirement_key", "status", "signed_at")
    ordering = ("clearance_id", "kind", "subject__code")

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (obj is None or self._pending(obj))

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and (obj is None or self._pending(obj))

    @staticmethod
    def _pending(obj):
        return (obj.status == RequirementStatus.PENDING and obj.clearance.status == ClearanceStatus.UNCLEARED
                and obj.clearance.semester.status != SemesterStatus.ARCHIVED
                and obj.kind in (RequirementKind.SUBJECT_INSTRUCTOR, RequirementKind.TREASURER_FEE)
                and not obj.signoffs.exists())

    def save_model(self, request, obj, form, change):
        list(Service.objects.select_for_update().filter(service_code=ACADEMIC_SERVICE).values_list("pk", flat=True))
        clearance = SemesterClearance.objects.select_for_update().get(pk=obj.clearance_id)
        if clearance.status != ClearanceStatus.UNCLEARED or clearance.semester.status == SemesterStatus.ARCHIVED:
            raise forms.ValidationError("Cleared and Archived records retain their original requirements.")
        if change:
            existing = ClearanceRequirement.objects.select_for_update().get(pk=obj.pk)
            if not self._pending(existing):
                raise forms.ValidationError("Signed or cleared requirements cannot be rewritten.")
            if obj.clearance_id != existing.clearance_id or obj.kind != existing.kind:
                raise forms.ValidationError("A repair keeps the original clearance and requirement kind.")
        if obj.kind == RequirementKind.SUBJECT_INSTRUCTOR:
            if not (obj.offering_id and obj.subject_id and obj.signatory_id):
                raise forms.ValidationError("Select a subject, class and instructor for a subject requirement.")
            assigned = current_assignment(obj.offering)
            if not (clearance.participation.subjects.filter(offering=obj.offering, subject=obj.subject).exists()
                    and assigned and assigned.instructor_id == obj.signatory_id
                    and obj.signatory_id != clearance.student_id and instructor_eligible(obj.signatory_id)):
                raise forms.ValidationError("The requirement must match the enrolled subject and its current instructor.")
            obj.requirement_key = f"subject:{obj.subject_id}"
        elif obj.kind == RequirementKind.TREASURER_FEE and obj.signatory_id is None:
            obj.requirement_key = obj.kind
        else:
            raise forms.ValidationError("This requirement is managed through the clearance workflow.")
        obj.full_clean()
        super().save_model(request, obj, form, change)

    def delete_queryset(self, request, queryset):
        list(Service.objects.select_for_update().filter(service_code=ACADEMIC_SERVICE).values_list("pk", flat=True))
        if any(not self._pending(row) for row in queryset.select_for_update()):
            raise forms.ValidationError("Signed or cleared requirements are retained.")
        super().delete_queryset(request, queryset)

    def delete_model(self, request, obj):
        self.delete_queryset(request, ClearanceRequirement.objects.filter(pk=obj.pk))


@admin.register(RequirementSignoff)
class RequirementSignoffAdmin(EvidenceAdmin):
    list_display = ("requirement", "signer", "acting_role", "decision", "method", "signature", "signed_at")
    list_filter = ("decision", "method")
    search_fields = ("signer__school_id", "requirement__clearance__student__school_id", "signature_sha256")
    # CL-04 to CL-07 evidence (clearance.0006): read only, like every other sign-off field.
    fields = readonly_fields = (*list_display, "signature_sha256", "signer_name", "purpose", "consent", "request",
                                "appointment", "triggered_by", "evidence")
    ordering = ("-signed_at", "-pk")


@admin.register(ClearanceRequest)
class ClearanceRequestAdmin(EvidenceAdmin):
    """CL-05 to CL-07 request and decision history (clearance.0006): read only; decisions happen in the workflow."""
    list_display = ("clearance", "requirement", "attempt", "origin", "status", "signatory", "submitted_at", "decided_at")
    list_filter = ("status", "origin")
    search_fields = ("clearance__student__school_id", "signatory__school_id")
    fields = readonly_fields = (*list_display, "current_slot", "submitted_by", "submitted_role", "decided_by",
                                "decided_role", "remarks", "invalidated_at")
    ordering = ("-submitted_at", "-pk")


@admin.register(DepartmentalAppointment)
class DepartmentalAppointmentAdmin(EvidenceAdmin):
    list_display = ("semester", "position", "account", "appointed_by", "appointed_at", "ended_at")
    list_filter = ("position", "semester")
    fields = readonly_fields = (*list_display, "appointed_role", "ended_by", "ended_role", "copied_from")
    ordering = ("-pk",)


@admin.register(RequirementAssignmentChange)
class RequirementAssignmentChangeAdmin(EvidenceAdmin):
    list_display = ("requirement", "previous_signatory", "new_signatory", "new_appointment", "adviser_change")
    fields = readonly_fields = (*list_display, "previous_appointment", "request")
    ordering = ("-pk",)


@admin.register(ClassAdviserChange)
class ClassAdviserChangeAdmin(EvidenceAdmin):
    # Written only with the section change that caused it (Academic Configuration or the Section admin).
    list_display = ("section", "previous_adviser", "new_adviser", "changed_by", "changed_at")
    search_fields = ("previous_adviser__school_id", "new_adviser__school_id", "changed_by__school_id")
    fields = readonly_fields = (*list_display, "changed_role")
    ordering = ("-pk",)


@admin.register(ClearanceDocumentSnapshot)
class ClearanceDocumentSnapshotAdmin(EvidenceAdmin):
    # Captured once by the final approval (or the clearance.0007 upgrade); never edited.
    list_display = ("clearance", "source", "captured_at", "ctug_id", "student_name")
    search_fields = ("ctug_id", "clearance__student__school_id")
    fields = readonly_fields = (*list_display, "course_year_section", "printed_names")
    ordering = ("-captured_at",)


@admin.register(ClearanceCompletion)
class ClearanceCompletionAdmin(EvidenceAdmin):
    # INT-02 (clearance.0008): written by the final approval (or backfilled once); only a payment reversal's
    # reconciliation releases the valid slot. Never edited here.
    list_display = ("clearance", "sequence", "source", "cleared_at", "valid_slot", "invalidated_at")
    list_filter = ("source",)
    search_fields = ("ctug_id", "clearance__student__school_id")
    fields = readonly_fields = (*list_display, "final_signoff", "signoffs", "captured_at", "student_name", "ctug_id",
                                "course_year_section", "printed_names")
    ordering = ("-pk",)


@admin.register(ClearanceReconciliation)
class ClearanceReconciliationAdmin(EvidenceAdmin):
    # INT-02 (clearance.0008): written only inside a payment reversal's transaction. Never edited here.
    list_display = ("clearance", "payment_reversal", "previous_status", "recorded_at")
    list_filter = ("previous_status",)
    search_fields = ("clearance__student__school_id", "payment_reversal__reference")
    fields = readonly_fields = (*list_display, "treasurer_signoff", "final_signoff", "final_request", "completion",
                                "subsequent_participations")
    ordering = ("-pk",)
