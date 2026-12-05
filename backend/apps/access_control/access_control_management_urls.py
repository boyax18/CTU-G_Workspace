"""MT-03 isolated URLconf, mounted at api/v1/admin/access-control/ ONLY by the local-review and sandbox URLconfs
(config.review_local_urls, config.review_sandbox_urls), like every WF-03 route. Never include it in config.urls."""

from django.urls import path

from . import access_control_management_api as api

urlpatterns = [
    path("roles/", api.RoleCollectionView.as_view(), name="access-control-roles"),
    path("roles/<int:role_id>/", api.RoleDetailView.as_view(), name="access-control-role"),
    path("roles/<int:role_id>/status/", api.RoleStatusView.as_view(), name="access-control-role-status"),
    path("roles/<int:role_id>/delete/", api.RoleDeleteView.as_view(), name="access-control-role-delete"),
    path("custom-role-assignments/", api.CustomRoleAssignmentListView.as_view(), name="access-control-custom-assignments"),
    path("custom-role-assignments/<int:account_id>/<int:role_id>/<str:action>/",
         api.CustomRoleAssignmentChangeView.as_view(), name="access-control-custom-assignment-change"),
    path("permission-catalogue/", api.PermissionCatalogueView.as_view(), name="access-control-permission-catalogue"),
]
