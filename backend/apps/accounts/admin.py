from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import AdminPasswordChangeForm, BaseUserCreationForm, UsernameField
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from config.admin_models import EvidenceAdmin, WorkspaceModelAdmin

from . import session_revocation
from .email_identity import normalize_account_email
from .models import Account, StudentRegistrationStage, UserProfile
from .outbox_models import RegistrationNotificationOutbox
from .security_mail_models import AccountEmailVerification, SecurityMailOutbox


ACCOUNT_FIELDS = ("school_id", "email", "requested_role", "request_status", "is_active", "is_staff", "is_superuser")
SECURITY_FIELDS = ("password_reset_token", "password_reset_token_expires")


class AccountFormMixin:
    def clean_email(self):
        return normalize_account_email(self.cleaned_data["email"])

    def clean(self):
        data = super().clean()
        if data.get("is_superuser") and not data.get("is_staff"):
            self.add_error("is_staff", "A framework superuser must also be staff.")
        if (self.instance.pk and (data.get("is_staff") or data.get("is_superuser"))
                and self.instance.role_assignments.exists()):
            raise forms.ValidationError("Revoke Workspace roles before promoting this account to framework staff.")
        return data


class AccountCreationForm(AccountFormMixin, BaseUserCreationForm):
    class Meta:
        model = Account
        fields = ACCOUNT_FIELDS
        field_classes = {"school_id": UsernameField}
        labels = {"school_id": "CTU-G ID"}


class AccountChangeForm(AccountFormMixin, forms.ModelForm):
    class Meta(AccountCreationForm.Meta):
        pass


class AccountPasswordChangeForm(AdminPasswordChangeForm):
    def save(self, commit=True):
        account = super().save(commit=False)
        if commit:
            with transaction.atomic():
                Account.objects.select_for_update().get(pk=account.pk)
                account.password_reset_token = account.password_reset_token_expires = None
                account.save(update_fields=["password", *SECURITY_FIELDS])
                AccountEmailVerification.objects.filter(account=account, purpose=AccountEmailVerification.PURPOSE_ASSISTED).delete()
                session_revocation.advance(account.pk)
                account.refresh_from_db(fields=["session_revocation_version"])
        return account


@admin.register(Account)
class AccountAdmin(UserAdmin, WorkspaceModelAdmin):
    add_form = AccountCreationForm
    form = AccountChangeForm
    change_password_form = AccountPasswordChangeForm
    list_display = ("account_identifier", "email", "request_status", "is_active", "is_staff", "is_superuser")
    list_filter = ("request_status", "is_active", "is_staff", "is_superuser")
    search_fields = ("school_id", "email")
    ordering = ("school_id",)
    filter_horizontal = ()
    autocomplete_fields = ("requested_role",)
    readonly_fields = ("created_at", "reviewed_by", "reviewed_at", "email_verified_at", "workspace_roles", "password_link")
    fieldsets = (
        (None, {"fields": ("school_id", "email", "password_link", "email_verified_at")}),
        ("Account status", {"fields": (*ACCOUNT_FIELDS[2:], "reviewed_by", "reviewed_at", "created_at", "workspace_roles")}),
    )
    add_fieldsets = ((None, {"fields": (*ACCOUNT_FIELDS, "password1", "password2")}),)
    actions = ("grant_admin", "revoke_admin", "grant_technical", "revoke_technical")

    @admin.display(description="CTU-G ID", ordering="school_id")
    def account_identifier(self, obj):
        return obj.school_id

    @admin.display(description="Password")
    def password_link(self, obj):
        return format_html('<a href="{}">Change password</a>', reverse("admin:auth_user_password_change", args=[obj.pk]))

    def user_change_password(self, request, id, form_url=""):
        return self._write(request, super().user_change_password, id, form_url)

    @admin.display(description="Workspace roles")
    def workspace_roles(self, obj):
        url = reverse("admin:access_control_accountrole_changelist")
        names = ", ".join(obj.role_assignments.order_by("role__role_name").values_list("role__role_name", flat=True))
        return format_html('<a href="{}?account__account_id__exact={}">{}</a>', url, obj.pk, names or "Manage assignments")

    def save_model(self, request, obj, form, change):
        status_fields = {"request_status", "is_active", "is_staff", "is_superuser"}
        if not change:
            if obj.request_status != "Pending":
                obj.reviewed_by, obj.reviewed_at = request.user, timezone.now()
            super().save_model(request, obj, form, change)
            return

        current = Account.objects.select_for_update().get(pk=obj.pk)
        changed = set(form.changed_data) & set(ACCOUNT_FIELDS)
        if (changed & {"is_staff", "is_superuser"} and (obj.is_staff or obj.is_superuser)
                and current.role_assignments.exists()):
            raise forms.ValidationError("Revoke Workspace roles before promoting this account to framework staff.")
        fields = {name for name in changed if getattr(obj, name) != getattr(current, name)}
        if "request_status" in fields:
            obj.reviewed_by, obj.reviewed_at = request.user, timezone.now()
            obj.rejection_reason = None
            fields.update(("reviewed_by", "reviewed_at", "rejection_reason"))
        if "email" in fields:
            obj.email_verified_at = obj.email_verified_address = None
            fields.update(("email_verified_at", "email_verified_address"))
        if fields & (status_fields | {"email", "school_id"}):
            obj.password_reset_token = obj.password_reset_token_expires = None
            fields.update(SECURITY_FIELDS)
            AccountEmailVerification.objects.filter(account=obj).delete()
            session_revocation.advance(obj.pk)
        if fields:
            obj.save(update_fields=fields)

    def _change_role(self, request, queryset, role_name, *, grant):
        from apps.access_control.admin_roles import apply_role_action

        count = apply_role_action(actor=request.user, account_ids=list(queryset.values_list("pk", flat=True)),
                                  role_name=role_name, grant=grant)
        self.message_user(request, f"Updated {count} account(s).")

    @admin.action(permissions=["change"], description="Assign Admin")
    def grant_admin(self, request, queryset):
        self._change_role(request, queryset, "Admin", grant=True)

    @admin.action(permissions=["change"], description="Revoke Admin")
    def revoke_admin(self, request, queryset):
        self._change_role(request, queryset, "Admin", grant=False)

    @admin.action(permissions=["change"], description="Assign Technical Super Admin")
    def grant_technical(self, request, queryset):
        self._change_role(request, queryset, "Technical Super Admin", grant=True)

    @admin.action(permissions=["change"], description="Revoke Technical Super Admin")
    def revoke_technical(self, request, queryset):
        self._change_role(request, queryset, "Technical Super Admin", grant=False)


@admin.register(UserProfile)
class UserProfileAdmin(WorkspaceModelAdmin):
    list_display = ("account", "first_name", "middle_name", "last_name", "suffix")
    search_fields = ("account__school_id", "first_name", "last_name")
    autocomplete_fields = ("account",)
    ordering = ("last_name", "first_name")


@admin.register(StudentRegistrationStage)
class RegistrationStageAdmin(EvidenceAdmin):
    list_display = ("pk", "created_at", "expires_at", "attempt_count", "resend_count", "email_verified_at")
    search_fields = ("=pk",)
    fields = readonly_fields = list_display
    ordering = ("-created_at",)


@admin.register(RegistrationNotificationOutbox)
class RegistrationNotificationAdmin(EvidenceAdmin):
    list_display = ("pk", "template_code", "delivery_status", "attempt_count", "created_at", "delivered_at")
    fields = readonly_fields = (*list_display, "decision_audit_log", "recipient_erased_at", "last_failure_code")
    list_filter = ("delivery_status", "template_code")
    search_fields = ("=pk",)
    ordering = ("-created_at",)


@admin.register(SecurityMailOutbox)
class SecurityMailAdmin(EvidenceAdmin):
    list_display = ("pk", "account", "kind", "status", "attempt_count", "created_at")
    fields = readonly_fields = (*list_display, "accepted_at", "secret_erased_at", "last_failure_code")
    list_filter = ("kind", "status")
    search_fields = ("account__school_id", "=pk")
    ordering = ("-created_at",)


@admin.register(AccountEmailVerification)
class EmailVerificationAdmin(EvidenceAdmin):
    list_display = ("account", "purpose", "attempts", "sends", "locked")
    fields = readonly_fields = list_display
    list_filter = ("purpose", "locked")
    search_fields = ("account__school_id",)
