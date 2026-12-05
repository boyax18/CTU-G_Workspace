from django import forms
from django.contrib import admin
from .models import ClearanceItem

<<<<<<< HEAD

@admin.register(ClearanceItem)
class ClearanceItemAdmin(admin.ModelAdmin):
    list_display = ("student", "office", "status", "remarks", "updated_at")
    list_filter = ("status", "office")
    search_fields = ("student__school_id", "office")
=======
from apps.academic.models import SemesterParticipation
from apps.academic.teaching import current_assignment, instructor_eligible
from config.admin_models import EvidenceAdmin, WorkspaceModelAdmin

from .models import ClearanceRequirement, ClearanceStatus, RequirementKind, RequirementSignoff, RequirementStatus, SemesterClearance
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
        participation = SemesterParticipation.objects.select_for_update().get(pk=obj.participation_id)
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
        return super().has_delete_permission(request, obj) and (obj is None or obj.status == ClearanceStatus.UNCLEARED)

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
        return obj.status == RequirementStatus.PENDING and obj.clearance.status == ClearanceStatus.UNCLEARED

    def save_model(self, request, obj, form, change):
        clearance = SemesterClearance.objects.select_for_update().get(pk=obj.clearance_id)
        if clearance.status != ClearanceStatus.UNCLEARED:
            raise forms.ValidationError("Cleared records retain their original requirements.")
        if change:
            existing = ClearanceRequirement.objects.select_for_update().get(pk=obj.pk)
            if not self._pending(existing):
                raise forms.ValidationError("Signed or cleared requirements cannot be rewritten.")
        if obj.kind == RequirementKind.SUBJECT_INSTRUCTOR:
            if not (obj.offering_id and obj.subject_id and obj.signatory_id):
                raise forms.ValidationError("Select a subject, class and instructor for a subject requirement.")
            assigned = current_assignment(obj.offering)
            if not (clearance.participation.subjects.filter(offering=obj.offering, subject=obj.subject).exists()
                    and assigned and assigned.instructor_id == obj.signatory_id
                    and obj.signatory_id != clearance.student_id and instructor_eligible(obj.signatory_id)):
                raise forms.ValidationError("The requirement must match the enrolled subject and its current instructor.")
            obj.requirement_key = f"subject:{obj.subject_id}"
        else:
            obj.requirement_key = obj.kind
        obj.full_clean()
        super().save_model(request, obj, form, change)

    def delete_queryset(self, request, queryset):
        if any(not self._pending(row) for row in queryset.select_for_update()):
            raise forms.ValidationError("Signed or cleared requirements are retained.")
        super().delete_queryset(request, queryset)

    def delete_model(self, request, obj):
        self.delete_queryset(request, ClearanceRequirement.objects.filter(pk=obj.pk))


@admin.register(RequirementSignoff)
class RequirementSignoffAdmin(EvidenceAdmin):
    list_display = ("requirement", "signer", "acting_role", "decision", "signature", "signed_at")
    list_filter = ("decision",)
    search_fields = ("signer__school_id", "requirement__clearance__student__school_id", "signature_sha256")
    fields = readonly_fields = (*list_display, "signature_sha256")
    ordering = ("-signed_at", "-pk")
>>>>>>> origin/main
