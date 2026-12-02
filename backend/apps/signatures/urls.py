"""MT-04 own-signature routes (default-off WORKSPACE_SIGNATURES_ENABLED; 503 while off)."""

from django.urls import path

from .api import DeactivateSignatureView, MySignatureImageView, MySignatureView

urlpatterns = [
    path("me/", MySignatureView.as_view(), name="signatures-me"),
    path("me/<int:signature_id>/image/", MySignatureImageView.as_view(), name="signatures-me-image"),
    path("me/deactivate/", DeactivateSignatureView.as_view(), name="signatures-me-deactivate"),
]
