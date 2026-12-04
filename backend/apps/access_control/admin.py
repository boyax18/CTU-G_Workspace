import re

from django import forms
from django.contrib import admin
from django.utils import timezone

from config.admin_models import EvidenceAdmin, WorkspaceModelAdmin

from . import admin_roles
from .audit import record_access_audit_receipt
from .models import (
    AccessAuditLog, AccountPermission, AccountPermissionRoleScope, AccountRole, OrdinaryAppointment,
    Permission, Role, RolePermission, Service,
)
from .role_management import ADMIN, INSTRUCTOR, TECHNICAL


@admin.register(Role)
class RoleAdmin(WorkspaceModelAdmin):
    list_display = ("role_name", "description", "is_active")
    list_filter = ("is_active",)
    search_fields = ("role_name",)
    ordering = ("role_name",)

    def save_model(self, request, obj, form, change):
        if change:
            current = Role.objects.select_for_update().get(pk=obj.pk)
            changing_name = current.role_name != obj.role_name
            elevation_names = {INSTRUCTOR, ADMIN, TECHNICAL}
            if changing_name and {current.role_name, obj.role_name} & elevation_names and current.account_assignments.exists():
                raise forms.ValidationError("Revoke the existing assignments before changing an elevation role's name.")
            if current.is_active and not obj.is_active and current.role_name in (INSTRUCTOR, ADMIN):
                elevated = AccountRole.objects.filter(
                    role__role_name=TECHNICAL, role__is_active=True,
                    account_id__in=current.account_assignments.values("account_id"),
                )
                if elevated.exists():
                    raise forms.ValidationError("Revoke Technical Super Admin from affected accounts before deactivating this role.")
        super().save_model(request, obj, form, change)


@admin.register(AccountRole)
class AccountRoleAdmin(WorkspaceModelAdmin):
    list_display = ("account", "role", "assigned_by", "assigned_at")
    list_filter = ("role",)
    search_fields = ("account__school_id", "role__role_name")
    autocomplete_fields = ("account", "role")
    readonly_fields = ("assigned_by", "assigned_at")
    ordering = ("-assigned_at", "-pk")

    def save_model(self, request, obj, form, change):
        admin_roles.save_assignment(actor=request.user, assignment=obj,
                                    previous_account_id=form.initial.get("account") if change else None)

    def delete_model(self, request, obj):
        admin_roles.delete_assignments(actor=request.user, assignments=[obj])

    def delete_queryset(self, request, queryset):
        admin_roles.delete_assignments(actor=request.user, assignments=list(queryset))


@admin.register(Service)
class ServiceAdmin(WorkspaceModelAdmin):
    list_display = ("service_code", "service_name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("service_code", "service_name")
    ordering = ("service_code",)


@admin.register(Permission)
class PermissionAdmin(WorkspaceModelAdmin):
    list_display = ("permission_code", "permission_name", "service", "module_name", "action_name")
    list_filter = ("service",)
    search_fields = ("permission_code", "permission_name")
    autocomplete_fields = ("service",)
    readonly_fields = ("created_at",)
    ordering = ("permission_code",)


@admin.register(RolePermission)
class RolePermissionAdmin(WorkspaceModelAdmin):
    list_display = ("role", "permission", "is_active", "granted_by")
    list_filter = ("role", "is_active")
    search_fields = ("role__role_name", "permission__permission_code")
    autocomplete_fields = ("role", "permission")
    readonly_fields = ("granted_by", "granted_at")
    ordering = ("role__role_name", "permission__permission_code")

    def save_model(self, request, obj, form, change):
        obj.granted_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(AccountPermission)
class AccountPermissionAdmin(WorkspaceModelAdmin):
    list_display = ("account", "permission", "effect", "is_active", "updated_at")
    list_filter = ("effect", "is_active")
    search_fields = ("account__school_id", "permission__permission_code")
    autocomplete_fields = ("account", "permission")
    readonly_fields = ("assigned_by", "created_at", "updated_at")
    ordering = ("account__school_id", "permission__permission_code")

    def save_model(self, request, obj, form, change):
        if change:
            AccountPermission.objects.select_for_update().get(pk=obj.pk)
            if obj.effect == "Deny" and hasattr(obj, "role_scope"):
                obj.role_scope.delete()
            obj.updated_at = timezone.now()
        obj.assigned_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(AccountPermissionRoleScope)
class AccountPermissionRoleScopeAdmin(WorkspaceModelAdmin):
    list_display = ("account_permission", "role")
    list_filter = ("role",)
    search_fields = ("account_permission__account__school_id", "account_permission__permission__permission_code", "role__role_name")
    autocomplete_fields = ("account_permission", "role")
    ordering = ("account_permission__account__school_id", "role__role_name")

    def get_readonly_fields(self, request, obj=None):
        return ("account_permission",) if obj else ()

    def save_model(self, request, obj, form, change):
        override = AccountPermission.objects.select_for_update().get(pk=obj.account_permission_id)
        if override.effect != "Grant":
            raise forms.ValidationError("Only a Grant can be limited to a role. Deny applies to all role contexts.")
        super().save_model(request, obj, form, change)


@admin.register(AccessAuditLog)
class AccessAuditLogAdmin(EvidenceAdmin):
    list_display = ("pk", "action", "actor_account", "target_account", "created_at")
    list_filter = ("action",)
    search_fields = ("action", "actor_account__school_id", "target_account__school_id")
    fields = readonly_fields = (*list_display, "role", "permission")
    ordering = ("-created_at", "-pk")


class AppointmentForm(forms.ModelForm):
    def clean_document_sha256(self):
        digest = self.cleaned_data["document_sha256"].lower()
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise forms.ValidationError("Enter a 64-character hexadecimal SHA-256 digest.")
        return digest

    def clean(self):
        data = super().clean()
        start, end = data.get("valid_from"), data.get("valid_until")
        if start and end and start >= end:
            self.add_error("valid_until", "The appointment must end after it starts.")
        return data


@admin.register(OrdinaryAppointment)
class OrdinaryAppointmentAdmin(WorkspaceModelAdmin):
    form = AppointmentForm
    list_display = ("account", "role_name", "status", "valid_from", "valid_until")
    list_filter = ("role_name", "status")
    search_fields = ("account__school_id", "document_sha256")
    autocomplete_fields = ("account",)
    ordering = ("-submitted_at", "-pk")
    readonly_fields = ("submitted_by", "submitted_at", "reviewed_by", "reviewed_at", "revoked_by", "revoked_at",
                       "submission_receipt", "review_receipt", "revocation_receipt")

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.status != "Submitted":
            return (*self.readonly_fields, "account", "role_name", "document_sha256", "valid_from", "valid_until")
        return self.readonly_fields

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and (obj is None or obj.status == "Submitted")

    def save_model(self, request, obj, form, change):
        account_ids = {obj.account_id, form.initial.get("account", obj.account_id)}
        admin_roles._lock_accounts(request.user, account_ids)
        role = Role.objects.select_for_update().filter(role_name=obj.role_name).first()
        current = OrdinaryAppointment.objects.select_for_update().get(pk=obj.pk) if change else None
        previous = current.status if current else "Submitted"
        transitions = {"Submitted": {"Submitted", "Verified", "Rejected"}, "Verified": {"Verified", "Revoked"},
                       "Rejected": {"Rejected"}, "Revoked": {"Revoked"}}
        if obj.status not in transitions[previous]:
            raise forms.ValidationError("That appointment status transition is invalid.")
        if current and previous != "Submitted":
            for field in ("account_id", "role_name", "document_sha256", "valid_from", "valid_until"):
                setattr(obj, field, getattr(current, field))
        if not change:
            obj.submitted_by = request.user
        if role is None:
            raise forms.ValidationError("The appointment role must exist in the Workspace catalogue.")
        if not current or (previous == "Submitted" and {"account", "role_name", "document_sha256"} & set(form.changed_data)):
            obj.submission_receipt_id = record_access_audit_receipt(
                actor=request.user, target=obj.account, role=role, action="account.appointment.submit",
                new_value={"is_active": False}, reason="assignment_change",
            )
            obj.submitted_by = request.user
        if previous == "Submitted" and obj.status in {"Verified", "Rejected"}:
            if obj.status == "Verified" and OrdinaryAppointment.objects.filter(
                account=obj.account, role_name=obj.role_name, status="Verified", valid_until__gt=timezone.now(),
            ).exclude(pk=obj.pk).exists():
                raise forms.ValidationError("There is already a current verified appointment for this role.")
            obj.reviewed_by, obj.reviewed_at = request.user, timezone.now()
            action = "verify" if obj.status == "Verified" else "reject"
            obj.review_receipt_id = record_access_audit_receipt(
                actor=request.user, target=obj.account, role=role, action=f"account.appointment.{action}",
                old_value={"is_active": False}, new_value={"is_active": obj.status == "Verified"},
                reason="assignment_change",
            )
        if previous == "Verified" and obj.status == "Revoked":
            obj.revoked_by, obj.revoked_at = request.user, timezone.now()
            obj.revocation_receipt_id = record_access_audit_receipt(
                actor=request.user, target=obj.account, role=role, action="account.appointment.revoke",
                old_value={"is_active": True}, new_value={"is_active": False}, reason="assignment_change",
            )
        super().save_model(request, obj, form, change)

    def delete_queryset(self, request, queryset):
        rows = list(queryset.select_for_update())
        if any(row.status != "Submitted" for row in rows):
            raise forms.ValidationError("Reviewed appointment evidence is retained.")
        super().delete_queryset(request, queryset)

    def delete_model(self, request, obj):
        self.delete_queryset(request, OrdinaryAppointment.objects.filter(pk=obj.pk))
