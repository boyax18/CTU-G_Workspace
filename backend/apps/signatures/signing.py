"""MT-04 reusable clearance signing integration (no URL; WF-06.03 provides the decision workflow).

``sign_requirement`` records ONE approval of ONE clearance requirement when, and only when:
1. the actor is an authenticated, active, Approved, non-framework account;
2. its effective permissions (selected role context, Explicit Deny) authorize the existing subject path;
3. it is the requirement's own assigned signatory (``ClearanceRequirement.signatory``); a requirement without a
   resolved signatory is refused (``signatory_unresolved``); permissions or roles never make anyone a signatory;
4. it has an active signature; having a signature never grants approval authority;
5. the caller explicitly confirms the approval (``confirmed=True``).

One durable MySQL transaction locks academic writes before the semester, requirement, account, and active signature.
Signature saves lock the account and then the signature. The sign-off stores the requirement, actual signer, role context,
decision, time, exact signature version and its SHA-256 snapshot; replacing the signature later never alters it.
Default-off (WORKSPACE_CLEARANCE_SIGNING_ENABLED) and deliberately not mounted.

The future decision and automatic signing workflows authorize their own requirement types. Preparing a departmental
or Student requirement does not authorize this path to sign it.

WF-06 Phase 3: ``create_signoff`` is the one writer of approval evidence. ``sign_requirement`` (this MT-04 path, subject
requirements only, still unmounted), the CL-06/07 decisions (apps.clearance.reviews) and the CL-04 automatic Student and
Treasurer signatures (apps.clearance.automatic) all call it AFTER doing their own authorization, assignment,
confirmation or consent checks under their locks. It refuses a requirement that is not Pending or already has a current
approval, snapshots the signer's printed name, binds the exact signature version and its SHA-256, and records the
method, purpose, consent, request, appointment, trigger and structured evidence (clearance.0006).
"""

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, IntegrityError, transaction

from apps.access_control.models import Service
from apps.access_control.services import has_permission
from apps.academic.models import Semester, SemesterStatus
from apps.academic.services import SERVICE_CODE as ACADEMIC_SERVICE
from apps.accounts.fields import CurrentTimestamp
from apps.accounts.models import Account
from apps.clearance.models import (
    ClearanceRequirement, ClearanceStatus, RequirementKind, RequirementSignoff, RequirementStatus, SignoffDecision,
    SignoffMethod,
)

from .models import Signature, SigningConsent
from .services import acting_role_id

DB = DEFAULT_DB_ALIAS
GATE_SETTING = "WORKSPACE_CLEARANCE_SIGNING_ENABLED"
KIND_PERMISSIONS = {
    RequirementKind.SUBJECT_INSTRUCTOR: "clearance.subject_requests.sign",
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


def signer_name(account):
    from apps.academic.teaching import _full_name
    return (_full_name(account) or account.school_id)[:200]


def create_signoff(*, requirement, signer, acting_role_id, signature, method=SignoffMethod.MANUAL, purpose=None,
                   consent=None, request=None, appointment=None, evidence=None, triggered_by=None,
                   record_signatory=False):
    """Write one approval. The caller holds the requirement, signer account and signature locks and has authorized
    the signer for this requirement; nothing here grants authority."""
    if (requirement.status != RequirementStatus.PENDING
            or RequirementSignoff.objects.using(DB).filter(requirement=requirement, current_slot=1).exists()):
        raise SigningRefused("already_decided")
    if signature is None or signature.account_id != signer.pk or not signature.is_active:
        raise SigningRefused("signature_required")
    if method == SignoffMethod.AUTOMATIC and (not isinstance(consent, SigningConsent) or consent.account_id != signer.pk
                                              or consent.active_slot != 1 or consent.purpose != purpose):
        raise SigningRefused("not_authorized")
    signoff = RequirementSignoff.objects.using(DB).create(
        requirement=requirement, signer=signer, acting_role_id=acting_role_id, decision=SignoffDecision.APPROVED,
        signature=signature, signature_sha256=signature.sha256, method=method, purpose=purpose, consent=consent,
        request=request, appointment=appointment, signer_name=signer_name(signer), triggered_by=triggered_by,
        evidence=evidence)
    updates = {"status": RequirementStatus.SIGNED, "signed_at": CurrentTimestamp()}
    if record_signatory:  # CL-04 Treasurer: the requirement records the Treasurer the settlement rule resolved
        updates["signatory_id"] = signer.pk
    changed = ClearanceRequirement.objects.using(DB).filter(
        pk=requirement.pk, status=RequirementStatus.PENDING).update(**updates)
    if changed != 1:
        raise SigningRefused("already_decided")
    return signoff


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
            # Academic writes lock the same service before a semester or candidate account.
            list(Service.objects.using(DB).select_for_update().filter(service_code=ACADEMIC_SERVICE)
                 .values_list("pk", flat=True))
            semester_id = (ClearanceRequirement.objects.using(DB).filter(pk=requirement_id)
                           .values_list("clearance__semester_id", flat=True).first())
            if semester_id is None:
                raise SigningRefused("not_found")
            semester = Semester.objects.using(DB).select_for_update().get(pk=semester_id)
            requirement = (ClearanceRequirement.objects.using(DB).select_related("clearance").select_for_update()
                           .filter(pk=requirement_id, clearance__semester=semester).first())
            if requirement is None:
                raise SigningRefused("not_found")
            if semester.status == SemesterStatus.ARCHIVED or requirement.clearance.status != ClearanceStatus.UNCLEARED:
                raise SigningRefused("not_authorized")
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
            permission = KIND_PERMISSIONS.get(requirement.kind)
            if permission is None or not has_permission(account, permission):
                raise SigningRefused("not_authorized")
            signature = (Signature.objects.using(DB).select_for_update().defer("image")
                         .filter(account=account, is_active=True).first())
            if signature is None:
                raise SigningRefused("signature_required")
            signoff = create_signoff(requirement=requirement, signer=account, acting_role_id=acting_role_id(account),
                                     signature=signature)
    except IntegrityError as exc:  # UNIQUE(requirement, current_slot): a concurrent decision won
        raise SigningRefused("already_decided") from exc
    return signoff.pk


def signoff_signature_image(signoff):
    """The exact signature version an approval used, for an AUTHORIZED document renderer (WF-06.05)."""
    row = Signature.objects.using(DB).get(pk=signoff.signature_id)
    if row.sha256 != signoff.signature_sha256:
        raise SigningRefused("not_authorized")  # never render a different image than the one approved
    return bytes(row.image)
