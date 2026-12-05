from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm


class WorkspaceAdminAuthenticationForm(AdminAuthenticationForm):
    error_messages = {
        **AdminAuthenticationForm.error_messages,
        "invalid_login": AdminAuthenticationForm.error_messages["invalid_login"] % {"username": "CTU-G ID"},
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "CTU-G ID"

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise self.get_invalid_login_error()


class WorkspaceAdminSite(AdminSite):
    login_form = WorkspaceAdminAuthenticationForm
    password_change_template = "accounts/admin_password_change.html"

    def has_permission(self, request):
        return super().has_permission(request) and request.user.is_superuser
