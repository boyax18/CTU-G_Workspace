"""Fixtures for migration rehearsals that start with a pre-CL-02 clearance."""

from django.db import connection

from .models import ClearanceRequirement, RequirementKind


LEGACY_REQUIREMENT_FIELDS = (
    "requirement_id", "clearance_id", "kind", "requirement_key", "status", "subject_id",
    "offering_id", "signatory_id", "signed_at",
)
# The pre-CL-07 columns of a semester clearance (clearance.0006 adds final_signoff_id).
LEGACY_CLEARANCE_FIELDS = (
    "clearance_id", "participation_id", "student_id", "semester_id", "status", "created_at", "cleared_at",
)
LEGACY_SIGNOFF_FIELDS = (
    "signoff_id", "requirement_id", "signer_id", "acting_role_id", "signature_id",
    "signature_sha256", "decision", "signed_at",
)


def use_legacy_requirements(clearance=None):
    if not connection.settings_dict["NAME"].startswith("test_ctug_registration_"):
        raise RuntimeError("Legacy fixtures require the disposable test database.")
    rows = ClearanceRequirement.objects.all()
    if clearance is not None:
        rows = rows.filter(clearance=clearance)
    rows.exclude(kind__in=(RequirementKind.SUBJECT_INSTRUCTOR, RequirementKind.TREASURER_FEE)).delete()
