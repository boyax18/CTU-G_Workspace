"""MT-04 own-signature routes (default-off WORKSPACE_SIGNATURES_ENABLED; 503 while off)."""

from django.urls import path

from .api import (
    DeactivateSignatureView, GrantConsentView, MyConsentsView, MySignatureImageView, MySignatureView, RevokeConsentView,
)

urlpatterns = [
    path("me/", MySignatureView.as_view(), name="signatures-me"),
    path("me/<int:signature_id>/image/", MySignatureImageView.as_view(), name="signatures-me-image"),
    path("me/deactivate/", DeactivateSignatureView.as_view(), name="signatures-me-deactivate"),
    # CL-04 own signing consents (default off: also WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED).
    path("consents/", MyConsentsView.as_view(), name="signatures-consents"),
    path("consents/grant/", GrantConsentView.as_view(), name="signatures-consents-grant"),
    path("consents/revoke/", RevokeConsentView.as_view(), name="signatures-consents-revoke"),
]
