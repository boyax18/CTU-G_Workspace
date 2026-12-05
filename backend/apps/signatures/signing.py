"""MT-04 reusable clearance signing integration (no URL; WF-06.03 provides the decision workflow).

``sign_requirement`` records ONE approval of ONE clearance requirement when, and only when:
1. the actor is an authenticated, active, Approved, non-framework account;
2. its effective permissions (selected role context, Explicit Deny) authorize that requirement kind
   (subject -> clearance.subject_requests.sign; organization -> clearance.organization_requests.sign);
3. it is the requirement's own assigned signatory (``ClearanceRequirement.signatory``); a requirement without a
   resolved signatory is refused (``signatory_unresolved``); permissions or roles never make anyone a signatory;
4. it has an active signature; having a signature never grants approval authority;
5. the caller explicitly confirms the approval (``confirmed=True``).

One durable MySQL transaction, lock order requirement -> account -> active signature (signature saves lock
account -> signature, so the orders agree). The sign-off stores the requirement, actual signer, role context,
decision, time, exact signature version and its SHA-256 snapshot; replacing the signature later never alters it.
Default-off (WORKSPACE_CLEARANCE_SIGNING_ENABLED) and deliberately not mounted.

Remaining WF-06 dependency (not implemented here): the WF-06.03 decision workflow and its UI/endpoint, rejection
decisions, signatory resolution for the Treasurer fee and School Admin final requirements (their ``signatory``
is NULL today), dynamic custom requirement configuration, clearance completion, and WF-06.05 document rendering
(which will read ``signoff_signature_image``).
"""

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction

from apps.access_control.services import has_permission
from apps.accounts.fields import CurrentTimestamp
from apps.accounts.models import Account
from apps.clearance.models import ClearanceRequirement, RequirementKind, RequirementSignoff, RequirementStatus, SignoffDecision

from .models import Signature
from .services import acting_role_id

DB = DEFAULT_DB_ALIAS
GATE_SETTING = "WORKSPACE_CLEARANCE_SIGNING_ENABLED"
KIND_PERMISSIONS = {
    RequirementKind.SUBJECT_INSTRUCTOR: "clearance.subject_requests.sign",
    RequirementKind.TREASURER_FEE: "clearance.organization_requests.sign",
    RequirementKind.SCHOOL_ADMIN_FINAL: "clearance.organization_requests.sign",
}


class SigningRefused(Exception):
    REASONS = frozenset({"not_enabled", "not_eligible", "not_found", "already_decided", "signatory_unresolved",
                         "not_signatory", "not_authorized", "signature_required", "confirmation_required"})

    def __init__(self, reason):
        self.reason = reason if reason in self.REASONS else "not_authorized"
        super().__init__("The clearance requirement could not be signed.")


def gate_open():
    return getattr(settings, GATE_SETTING, False) is True


def _eligible(account):
    return (isinstance(account, Account) and account.is_active and account.request_status == "Approved"
            and not account.is_staff and not account.is_superuser)


def sign_requirement(*, actor, requirement_id, confirmed):
    """Approve and sign one assigned requirement with the actor's current signature version."""
    if not gate_open():
        raise SigningRefused("not_enabled")
    if confirmed is not True:
        raise SigningRefused("confirmation_required")
    if (not isinstance(actor, Account) or actor._state.adding or actor._state.db != DB or type(actor.pk) is not int
            or type(requirement_id) is not int or not 1 <= requirement_id <= 2_147_483_647):
        raise SigningRefused("not_eligible")
    try:
        with transaction.atomic(using=DB, durable=True):
            connection = transaction.get_connection(DB)
            if connection.vendor != "mysql":
                raise SigningRefused("not_enabled")
            requirement = ClearanceRequirement.objects.using(DB).select_for_update().filter(pk=requirement_id).first()
            if requirement is None:
                raise SigningRefused("not_found")
            account = Account.objects.using(DB).select_for_update().filter(pk=actor.pk).first()
            if not _eligible(account):
                raise SigningRefused("not_eligible")
            if (requirement.status != RequirementStatus.PENDING
                    or RequirementSignoff.objects.using(DB).filter(requirement=requirement).exists()):
                raise SigningRefused("already_decided")
            if requirement.signatory_id is None:
                raise SigningRefused("signatory_unresolved")
            if requirement.signatory_id != account.pk:
                raise SigningRefused("not_signatory")
            if not has_permission(account, KIND_PERMISSIONS[requirement.kind]):
                raise SigningRefused("not_authorized")
            signature = (Signature.objects.using(DB).select_for_update().defer("image")
                         .filter(account=account, is_active=True).first())
            if signature is None:
                raise SigningRefused("signature_required")
            signoff = RequirementSignoff.objects.using(DB).create(
                requirement=requirement, signer=account, acting_role_id=acting_role_id(account),
                decision=SignoffDecision.APPROVED, signature=signature, signature_sha256=signature.sha256)
            changed = ClearanceRequirement.objects.using(DB).filter(
                pk=requirement.pk, status=RequirementStatus.PENDING).update(
                status=RequirementStatus.SIGNED, signed_at=CurrentTimestamp())
            if changed != 1:
                raise SigningRefused("already_decided")
    except IntegrityError as exc:  # UNIQUE(requirement): a concurrent decision won
        raise SigningRefused("already_decided") from exc
    return signoff.pk


def signoff_signature_image(signoff):
    """The exact signature version an approval used, for an AUTHORIZED document renderer (WF-06.05)."""
    row = Signature.objects.using(DB).get(pk=signoff.signature_id)
    if row.sha256 != signoff.signature_sha256:
        raise SigningRefused("not_authorized")  # never render a different image than the one approved
    return bytes(row.image)
