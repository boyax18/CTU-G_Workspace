from django import forms
from django.contrib import admin
from django.utils import timezone

from apps.academic import services as academic_services
from apps.academic.models import Semester
from config.admin_models import AttributedAdmin, EvidenceAdmin, WorkspaceModelAdmin

from . import fees
from .models import (CollectionSetting, FeeObligation, FeePayment, FeePaymentReversal, FeeReceipt, FinanceAuditLog,
                     FinanceEvidence, FinanceExpense, FinanceExpenseReversal, FinanceRevenue, FinanceRevenueReversal,
                     RevisionStatus, SemesterFeeRevision, SemesterFeeSchedule)


@admin.register(SemesterFeeSchedule)
class SemesterFeeScheduleAdmin(AttributedAdmin):
    list_display = ("semester", "current_approved_revision", "version", "updated_at")
    list_filter = ("semester__status",)
    search_fields = ("=semester__school_year__start_year",)
    autocomplete_fields = ("semester",)
    readonly_fields = (*AttributedAdmin.readonly_fields, "current_approved_revision")
    ordering = ("-semester__school_year__start_year", "semester__term")

    def save_model(self, request, obj, form, change):
        ids = {obj.semester_id, form.initial.get("semester", obj.semester_id)}
        semesters = list(Semester.objects.select_for_update().filter(pk__in=ids).order_by("pk"))
        if any(row.status not in fees.EDITABLE_PERIODS for row in semesters):
            raise forms.ValidationError("Only open semesters can have their fee schedule configured.")
        if change:
            current = SemesterFeeSchedule.objects.select_for_update().get(pk=obj.pk)
            if current.semester_id != obj.semester_id and current.revisions.exists():
                raise forms.ValidationError("Once a schedule has revisions it stays with its original semester.")
        super().save_model(request, obj, form, change)


@admin.register(SemesterFeeRevision)
class SemesterFeeRevisionAdmin(WorkspaceModelAdmin):
    list_display = ("schedule", "revision_number", "amount", "currency", "status", "configured_by")
    list_filter = ("status", "schedule__semester__status")
    search_fields = ("=schedule__semester__school_year__start_year", "=revision_number")
    autocomplete_fields = ("schedule",)
    ordering = ("-schedule_id", "-revision_number")
    readonly_fields = ("revision_number", "currency", "status", "version", "configured_by", "configured_at", "updated_at",
                       "approved_by", "approved_at", "superseded_at", "withdrawn_at")
    actions = ("approve_selected", "withdraw_selected")

    def get_readonly_fields(self, request, obj=None):
        return (*self.readonly_fields, "schedule") if obj else self.readonly_fields

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (obj is None or obj.status == RevisionStatus.DRAFT)

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and (obj is None or obj.status == RevisionStatus.DRAFT)

    def _period(self, obj):
        try:
            semester, schedule, revisions = fees._locked_period(obj.schedule.semester_id)
        except (fees.FeeConflict, academic_services.AcademicPeriodNotFound) as exc:
            raise forms.ValidationError("The semester is closed or no longer available.") from exc
        if not schedule or schedule.pk != obj.schedule_id:
            raise forms.ValidationError("The fee schedule has changed.")
        draft = next((row for row in revisions if row.status == RevisionStatus.DRAFT), None)
        current = next((row for row in revisions if row.status == RevisionStatus.APPROVED), None)
        if obj.pk and (draft is None or draft.pk != obj.pk or draft.version != obj.version):
            raise forms.ValidationError("The selected draft changed or was already decided.")
        return semester, schedule, revisions, draft, current

    def save_model(self, request, obj, form, change):
        semester, schedule, revisions, draft, current = self._period(obj)
        if not change and draft:
            raise forms.ValidationError("The schedule already has an open draft.")
        try:
            obj.change_reason = fees.clean_reason(obj.change_reason, required=current is not None)
        except (fees.FeeConflict, academic_services.AcademicPeriodInvalid) as exc:
            raise forms.ValidationError("Enter a change reason of 10 to 500 characters for a revised rate.") from exc
        if current and obj.amount == current.amount:
            raise forms.ValidationError("The new rate must differ from the current approved amount.")
        if not change:
            obj.revision_number = max((row.revision_number for row in revisions), default=0) + 1
            obj.configured_by, obj.draft_slot = request.user, 1
        else:
            obj.version = draft.version + 1
        obj.updated_at = timezone.now()
        obj.full_clean()
        super().save_model(request, obj, form, change)
        SemesterFeeSchedule.objects.filter(pk=schedule.pk).update(version=schedule.version + 1, updated_at=obj.updated_at)
        fees._audit(
            academic_services.Authorization(request.user, None),
            "finance.semester_fee.draft.update" if change else "finance.semester_fee.draft.create",
            "fee_revision", obj.pk, semester.pk,
            old={"amount": str(draft.amount)} if draft else None, new={"amount": str(obj.amount), "version": obj.version},
            reason="fee_draft",
        )

    def delete_model(self, request, obj):
        semester, schedule, _, draft, _ = self._period(obj)
        fees._audit(academic_services.Authorization(request.user, None), "finance.semester_fee.draft.delete",
                    "fee_revision", draft.pk, semester.pk, old={"amount": str(draft.amount)}, reason="fee_draft")
        super().delete_model(request, draft)
        SemesterFeeSchedule.objects.filter(pk=schedule.pk).update(version=schedule.version + 1, updated_at=timezone.now())

    def delete_queryset(self, request, queryset):
        for row in queryset.order_by("schedule__semester_id", "pk"):
            self.delete_model(request, row)

    @admin.action(permissions=["change"], description="Approve selected draft fee revisions (including zero amounts)")
    def approve_selected(self, request, queryset):
        for row in queryset.order_by("schedule__semester_id", "pk"):
            semester, schedule, _, draft, current = self._period(row)
            if schedule.current_approved_revision_id != (current.pk if current else None):
                raise forms.ValidationError("The current rate is inconsistent. Review the schedule.")
            blocker = fees._impact_blocker(fees.obligation_impact(semester, current))
            if blocker:
                raise forms.ValidationError("Approval cannot change a rate with existing obligations or unknown impact.")
            fees.apply_locked_approval(
                academic_services.Authorization(request.user, None), semester, schedule, draft, current,
                fees._warnings(semester, draft, current),
            )
            self.log_change(request, row, "Approved fee revision.")

    @admin.action(permissions=["change"], description="Withdraw selected draft fee revisions")
    def withdraw_selected(self, request, queryset):
        for row in queryset.order_by("schedule__semester_id", "pk"):
            semester, schedule, _, draft, _ = self._period(row)
            now = timezone.now()
            SemesterFeeRevision.objects.filter(pk=draft.pk).update(
                status=RevisionStatus.WITHDRAWN, draft_slot=None, withdrawn_at=now, version=draft.version + 1, updated_at=now,
            )
            SemesterFeeSchedule.objects.filter(pk=schedule.pk).update(version=schedule.version + 1, updated_at=now)
            fees._audit(academic_services.Authorization(request.user, None), "finance.semester_fee.draft.withdraw",
                        "fee_revision", draft.pk, semester.pk, old={"status": "Draft"},
                        new={"status": "Withdrawn"}, reason="fee_draft")
            self.log_change(request, row, "Withdrew fee revision.")


@admin.register(FeeObligation)
class FeeObligationAdmin(EvidenceAdmin):
    list_display = ("student", "semester", "fee_revision", "amount", "currency", "status", "paid_amount")
    list_filter = ("semester", "status")
    search_fields = ("student__school_id",)
    fields = readonly_fields = (*list_display, "settled_at", "participation", "created_at")
    ordering = ("-created_at",)


@admin.register(CollectionSetting)
class CollectionSettingAdmin(EvidenceAdmin):
    """FIN-01: view only. Treasurers change the collection start through the audited, versioned service."""
    list_display = ("semester", "collection_start_date", "version", "updated_by", "updated_at")
    search_fields = ("=semester__school_year__start_year", "updated_by__school_id")
    fields = readonly_fields = (*list_display, "updated_role", "created_at")
    ordering = ("-updated_at",)


@admin.register(FeePayment)
class FeePaymentAdmin(EvidenceAdmin):
    """FIN-03: view only. Cash payments are posted by Treasurers through the atomic payment service."""
    list_display = ("reference", "student", "semester", "amount", "balance_after", "method", "processed_by", "recorded_at")
    list_filter = ("semester", "method")
    search_fields = ("=reference", "student__school_id", "processed_by__school_id")
    fields = readonly_fields = (*list_display, "obligation", "sequence", "balance_before", "currency", "acting_role",
                                "corrects")
    ordering = ("-recorded_at",)


@admin.register(FeeReceipt)
class FeeReceiptAdmin(EvidenceAdmin):
    """FIN-03: view only. The printed snapshot and signature reference never change after issue."""
    list_display = ("receipt_number", "payment", "issued_by", "issued_at", "signature")
    search_fields = ("receipt_number", "=payment__reference", "issued_by__school_id")
    fields = readonly_fields = (*list_display, "content", "content_sha256", "signature_sha256")
    ordering = ("-issued_at",)


@admin.register(FinanceExpense)
class FinanceExpenseAdmin(EvidenceAdmin):
    """FIN-04: view only. Treasurers record expenses through the atomic ledger service."""
    list_display = ("reference", "semester", "category", "amount", "expense_date", "recorded_by", "recorded_at")
    list_filter = ("semester", "category")
    search_fields = ("=reference", "description", "recorded_by__school_id")
    fields = readonly_fields = (*list_display, "description", "currency", "evidence", "acting_role", "corrects")
    ordering = ("-recorded_at",)


@admin.register(FinanceRevenue)
class FinanceRevenueAdmin(EvidenceAdmin):
    """FIN-05: view only. Treasurers record other revenue through the atomic ledger service."""
    list_display = ("reference", "semester", "source", "amount", "revenue_date", "recorded_by", "recorded_at")
    list_filter = ("semester",)
    search_fields = ("=reference", "source", "description", "recorded_by__school_id")
    fields = readonly_fields = (*list_display, "description", "currency", "evidence", "acting_role", "corrects")
    ordering = ("-recorded_at",)


@admin.register(FinanceEvidence)
class FinanceEvidenceAdmin(EvidenceAdmin):
    """FIN-04/05: metadata only; the private bytes are never shown or editable here."""
    list_display = ("evidence_id", "file_type", "byte_size", "uploaded_by", "uploaded_at")
    list_filter = ("file_type",)
    search_fields = ("=sha256", "uploaded_by__school_id")
    fields = readonly_fields = (*list_display, "sha256", "width", "height", "acting_role")
    ordering = ("-uploaded_at",)

    def get_queryset(self, request):
        return super().get_queryset(request).defer("content")


@admin.register(FinanceAuditLog)
class FinanceAuditAdmin(EvidenceAdmin):
    list_display = ("action", "entity_type", "entity_id", "actor_account", "created_at")
    list_filter = ("entity_type", "action")
    search_fields = ("action", "actor_account__school_id", "=entity_id", "=semester_id")
    fields = readonly_fields = (*list_display, "semester_id", "reason", "old_value", "new_value")
    ordering = ("-created_at",)


@admin.register(FeePaymentReversal)
class FeePaymentReversalAdmin(EvidenceAdmin):
    """FIN-06: view only. Treasurers reverse payments through the atomic correction service."""
    list_display = ("reference", "payment", "semester", "amount", "paid_before", "paid_after", "reversed_by",
                    "reversed_at")
    list_filter = ("semester",)
    search_fields = ("=reference", "=payment__reference", "reversed_by__school_id")
    fields = readonly_fields = (*list_display, "obligation", "reason", "currency", "acting_role")
    ordering = ("-reversed_at",)


@admin.register(FinanceExpenseReversal)
class FinanceExpenseReversalAdmin(EvidenceAdmin):
    """FIN-06: view only."""
    list_display = ("reference", "expense", "semester", "amount", "reversed_by", "reversed_at")
    list_filter = ("semester",)
    search_fields = ("=reference", "=expense__reference", "reversed_by__school_id")
    fields = readonly_fields = (*list_display, "reason", "currency", "acting_role")
    ordering = ("-reversed_at",)


@admin.register(FinanceRevenueReversal)
class FinanceRevenueReversalAdmin(EvidenceAdmin):
    """FIN-06: view only."""
    list_display = ("reference", "revenue", "semester", "amount", "reversed_by", "reversed_at")
    list_filter = ("semester",)
    search_fields = ("=reference", "=revenue__reference", "reversed_by__school_id")
    fields = readonly_fields = (*list_display, "reason", "currency", "acting_role")
    ordering = ("-reversed_at",)
