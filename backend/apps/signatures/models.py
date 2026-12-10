"""MT-04 account signatures (planned ERD table ``signatures``, implemented with versions).

A signature belongs to an ACCOUNT, never to a role: an account holding several roles keeps one current
signature. Every save creates a new immutable version (the image bytes, their SHA-256 and dimensions never
change after insert); replacing deactivates the previous version, which stays stored for the approvals that
reference it. At most one active version per account: ``active_slot`` is 1 while active and NULL otherwise, and
UNIQUE(account, active_slot) enforces it in MySQL (no partial indexes). The image is stored in the private
database row, never as a public media file, and is served only to its owner (or to an authorized document
renderer) through checked services. Ownership cannot change and every foreign key is PROTECT.
Django Admin exposes metadata, attributed uploads and deactivation without editing existing image bytes.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.accounts.fields import CurrentTimestamp, MySQLEnumField, MySQLTimestampField

from .png import MAX_BYTES, MAX_HEIGHT, MAX_WIDTH, MIN_HEIGHT, MIN_WIDTH


class SignatureSource(models.TextChoices):
    DRAWN = "drawn", "Drawn"
    UPLOADED = "uploaded", "Uploaded"


class Signature(models.Model):
    signature_id = models.AutoField(primary_key=True)
    account = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="account_id", on_delete=models.PROTECT,
                                related_name="signatures", editable=False)
    version = models.PositiveIntegerField(editable=False)
    image = models.BinaryField(editable=False)  # private PNG bytes
    content_type = models.CharField(max_length=20, default="image/png", editable=False)
    sha256 = models.CharField(max_length=64, editable=False)
    byte_size = models.PositiveIntegerField(editable=False)
    width = models.PositiveSmallIntegerField(editable=False)
    height = models.PositiveSmallIntegerField(editable=False)
    source = MySQLEnumField(max_length=8, choices=SignatureSource.choices, editable=False)
    is_active = models.BooleanField(default=True)
    active_slot = models.PositiveSmallIntegerField(null=True, blank=True, editable=False)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    deactivated_at = MySQLTimestampField(null=True, blank=True, editable=False)

    class Meta:
        db_table = "signatures"
        constraints = [
            models.UniqueConstraint(fields=["account", "version"], name="signatures_account_version_unique"),
            models.UniqueConstraint(fields=["account", "active_slot"], name="signatures_one_active_per_account"),
            models.CheckConstraint(condition=Q(version__gte=1), name="signatures_version_positive"),
            models.CheckConstraint(condition=Q(content_type="image/png"), name="signatures_png_only"),
            models.CheckConstraint(condition=Q(byte_size__gte=1, byte_size__lte=MAX_BYTES), name="signatures_size_range"),
            models.CheckConstraint(condition=Q(width__gte=MIN_WIDTH, width__lte=MAX_WIDTH, height__gte=MIN_HEIGHT,
                                               height__lte=MAX_HEIGHT), name="signatures_dimension_range"),
            models.CheckConstraint(
                condition=(Q(is_active=True, active_slot=1, deactivated_at__isnull=True)
                           | Q(is_active=False, active_slot__isnull=True, deactivated_at__isnull=False)),
                name="signatures_active_state_consistent"),
        ]


class SignatureAuditAction(models.TextChoices):
    CREATE = "created", "Signature created"
    REPLACE = "replaced", "Signature replaced"
    DEACTIVATE = "deactivated", "Signature deactivated"


class SignatureAuditLog(models.Model):
    """Append-only. Records who did what to which version; never image bytes or authentication data."""

    signature_audit_log_id = models.AutoField(primary_key=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="actor_account_id", on_delete=models.PROTECT,
                              related_name="+", editable=False)
    account = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="account_id", on_delete=models.PROTECT,
                                related_name="+", editable=False)
    signature = models.ForeignKey(Signature, db_column="signature_id", on_delete=models.PROTECT, related_name="+",
                                  editable=False)
    previous_signature = models.ForeignKey(Signature, db_column="previous_signature_id", on_delete=models.PROTECT,
                                           null=True, blank=True, related_name="+", editable=False)
    action = MySQLEnumField(max_length=11, choices=SignatureAuditAction.choices, editable=False)
    version = models.PositiveIntegerField(editable=False)
    sha256 = models.CharField(max_length=64, editable=False)
    acting_role_id = models.PositiveIntegerField(null=True, blank=True, editable=False)
    created_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)

    class Meta:
        db_table = "signature_audit_logs"


class ConsentPurpose(models.TextChoices):
    """CL-04 purposes for which an owner may let the Workspace apply their current signature automatically."""
    CLEARANCE_STUDENT = "clearance_student_signature", "Student signature on my semester clearance"
    CLEARANCE_TREASURER = "clearance_treasurer_signature", "Organization Treasurer signature on settled clearances"


class SigningConsent(models.Model):
    """CL-04 explicit, purpose-specific, owner-granted consent to automatic signature use (append-only evidence).

    Uploading or drawing a signature is never consent, and consent for one purpose never covers another or the
    FIN-03 receipt signature (which the Treasurer still requests per receipt). A consent row is created only by its
    owner in the matching selected role context and records who granted it, in which role, when, under which
    statement wording and which signature version was current at that moment. Revocation only stops FUTURE
    automatic use: ``revoked_at``/``revoked_role`` are filled and the slot is released; earlier automatic approvals
    keep referencing this row. At most one active consent per account and purpose: ``active_slot`` is 1 while active
    and NULL afterwards, and UNIQUE(account, purpose, active_slot) enforces it in MySQL (no partial indexes). The
    state CHECK names ``active_slot IS NOT NULL`` explicitly: MySQL accepts a CHECK that evaluates to NULL, so
    ``active_slot = 1`` alone would let a row with neither a slot nor a revocation through.
    """

    consent_id = models.AutoField(primary_key=True)
    account = models.ForeignKey(settings.AUTH_USER_MODEL, db_column="account_id", on_delete=models.PROTECT,
                                related_name="signing_consents", editable=False)
    purpose = MySQLEnumField(max_length=32, choices=ConsentPurpose.choices, editable=False)
    statement_version = models.CharField(max_length=16, editable=False)
    statement_sha256 = models.CharField(max_length=64, editable=False)
    granted_role = models.ForeignKey("access_control.Role", db_column="granted_role_id", on_delete=models.PROTECT,
                                     null=True, blank=True, related_name="+", editable=False)
    granted_signature = models.ForeignKey(Signature, db_column="granted_signature_id", on_delete=models.PROTECT,
                                          related_name="+", editable=False)
    granted_at = MySQLTimestampField(db_default=CurrentTimestamp(), editable=False)
    active_slot = models.PositiveSmallIntegerField(null=True, blank=True, default=1, editable=False)
    revoked_at = MySQLTimestampField(null=True, blank=True, editable=False)
    revoked_role = models.ForeignKey("access_control.Role", db_column="revoked_role_id", on_delete=models.PROTECT,
                                     null=True, blank=True, related_name="+", editable=False)

    class Meta:
        db_table = "signature_signing_consents"
        indexes = [models.Index(fields=["account", "purpose", "-consent_id"], name="sig_consent_history_idx")]
        constraints = [
            models.UniqueConstraint(fields=["account", "purpose", "active_slot"], name="sig_consent_one_active"),
            models.CheckConstraint(condition=Q(purpose__in=ConsentPurpose.values), name="sig_consent_purpose_valid"),
            models.CheckConstraint(
                condition=(Q(active_slot__isnull=False, active_slot=1, revoked_at__isnull=True,
                             revoked_role__isnull=True)
                           | Q(active_slot__isnull=True, revoked_at__isnull=False)),
                name="sig_consent_state_valid"),
        ]
