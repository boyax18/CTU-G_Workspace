"""Loopback-only WF-02 decision routes plus normal read-only application routes."""

from django.conf import settings
from django.urls import include, path

from apps.accounts.assisted_recovery import AssistedRecoveryStartView

from .urls import urlpatterns as normal_patterns

urlpatterns = [
    path(
        "api/v1/admin/registration-requests/",
        include("apps.accounts.registration_review_urls"),
    ),
    # 25 Nov 2026: operator step of assisted recovery (loopback -Local only). Inert unless
    # WORKSPACE_ASSISTED_RECOVERY_ENABLED and the exact permission is provisioned and granted.
    path(
        "api/v1/admin/school-accounts/<int:account_id>/assisted-recovery/",
        AssistedRecoveryStartView.as_view(),
        name="school-accounts-assisted-recovery",
    ),
    *normal_patterns,
]

# MT-03 (owner-authorized local activation, 3 Dec 2026): Access Control Management, mounted only with the
# launcher's exact marker (settings.WORKSPACE_LOCAL_ACCESS_CONTROL_ROUTES). The same isolated route modules as
# config.review_local_urls; WF-03.05/03.06, ordinary-role (D-100) and appointment routes keep their own OFF gates.
if getattr(settings, "WORKSPACE_LOCAL_ACCESS_CONTROL_ROUTES", False) is True:
    urlpatterns += [
        path("api/v1/admin/role-assignments/", include("apps.access_control.role_assignment_urls")),
        path("api/v1/admin/role-permissions/", include("apps.access_control.role_permission_urls")),
        path("api/v1/admin/account-grants/", include("apps.access_control.account_grant_urls")),
        path("api/v1/admin/account-restrictions/", include("apps.access_control.account_restriction_urls")),
        path("api/v1/admin/access-control/", include("apps.access_control.access_control_management_urls")),
    ]
