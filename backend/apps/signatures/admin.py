from django import forms
from django.contrib import admin

from apps.accounts.models import Account
from config.admin_models import EvidenceAdmin, WorkspaceModelAdmin

from . import png, services
from .models import Signature, SignatureAuditAction, SignatureAuditLog, SignatureSource, SigningConsent


class SignatureUploadForm(forms.ModelForm):
    png_file = forms.FileField(label="Signature PNG")

    class Meta:
        model = Signature
        fields = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "owner" in self.fields:
            self.fields["owner"].queryset = Account.objects.order_by("school_id")

    owner = forms.ModelChoiceField(queryset=Account.objects.none(), label="Account")

    def clean_png_file(self):
        uploaded = self.cleaned_data["png_file"]
        if uploaded.size > png.MAX_BYTES:
            raise forms.ValidationError("The PNG exceeds the signature size limit.")
        data = uploaded.read(png.MAX_BYTES + 1)
        try:
            width, height = png.validate(data)
        except png.PNGRejected as exc:
            raise forms.ValidationError("The signature PNG is invalid (%(reason)s).", params={"reason": exc.reason}) from exc
        return data, width, height


@admin.register(Signature)
class SignatureAdmin(WorkspaceModelAdmin):
    list_display = ("account", "version", "source", "is_active", "created_at", "deactivated_at")
    list_filter = ("source", "is_active")
    search_fields = ("account__school_id", "sha256")
    ordering = ("-created_at", "-pk")
    actions = ("deactivate_selected",)
    readonly_fields = (*list_display, "content_type", "sha256", "byte_size", "width", "height")

    def get_queryset(self, request):
        return super().get_queryset(request).defer("image")

    def get_form(self, request, obj=None, **kwargs):
        if obj is None:
            kwargs["form"] = SignatureUploadForm
        return super().get_form(request, obj, **kwargs)

    def get_fields(self, request, obj=None):
        return ("owner", "png_file") if obj is None else self.readonly_fields

    def has_change_permission(self, request, obj=None):
        return obj is None and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        account = Account.objects.select_for_update().get(pk=form.cleaned_data["owner"].pk)
        current = Signature.objects.select_for_update().defer("image").filter(account=account, is_active=True).first()
        data, width, height = form.cleaned_data["png_file"]
        created = services.append_locked_signature(
            actor=request.user, account=account, current=current, data=data, width=width, height=height,
            source=SignatureSource.UPLOADED,
        )
        obj.pk, obj.account, obj.version = created.pk, account, created.version
        obj._state.adding, obj._state.db = False, created._state.db

    @admin.action(permissions=["change"], description="Deactivate selected signature versions")
    def deactivate_selected(self, request, queryset):
        for row in queryset.order_by("account_id", "pk"):
            Account.objects.select_for_update().get(pk=row.account_id)
            current = Signature.objects.select_for_update().defer("image").get(pk=row.pk)
            if not current.is_active:
                continue
            services._deactivate(current)
            SignatureAuditLog.objects.create(
                actor=request.user, account_id=current.account_id, signature=current,
                action=SignatureAuditAction.DEACTIVATE, version=current.version, sha256=current.sha256,
            )
            self.log_change(request, current, "Deactivated signature version.")


@admin.register(SignatureAuditLog)
class SignatureAuditAdmin(EvidenceAdmin):
    list_display = ("action", "account", "actor", "signature", "version", "created_at")
    list_filter = ("action",)
    search_fields = ("account__school_id", "actor__school_id", "sha256")
    fields = readonly_fields = (*list_display, "previous_signature", "acting_role_id", "sha256")
    ordering = ("-created_at", "-pk")


@admin.register(SigningConsent)
class SigningConsentAdmin(EvidenceAdmin):
    """CL-04 consent evidence (signatures.0002): read only; only the owner grants or revokes, in My signature."""
    list_display = ("account", "purpose", "statement_version", "granted_at", "revoked_at", "active_slot")
    list_filter = ("purpose",)
    search_fields = ("account__school_id", "statement_sha256")
    fields = readonly_fields = (*list_display, "statement_sha256", "granted_role", "granted_signature", "revoked_role")
    ordering = ("-granted_at", "-pk")
