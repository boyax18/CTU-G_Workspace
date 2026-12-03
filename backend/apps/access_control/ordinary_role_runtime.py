"""WF-03.01 D-111: per-request ordinary-role appointment gate (STAGED).

This is not a separate role grant. It validates persisted assignment provenance
against independently reviewed appointment receipts at the permission boundary.
If storage, evidence or reviewer provenance is unavailable, ordinary-role
privileges are excluded while unrelated base-role privileges remain usable.

Catalogue v2.7 (owner decision 4 Dec 2026, local development only): while the reviewed ordinary-management policy
is enabled, an assignment is also valid when the Technical Super Admin who made it recorded an explicit appointment
decision for exactly that assignment (one ``account.appointment.decide`` receipt naming its account_role_id). A
decision is never an independent verification and never satisfies appointment_verified_for().
"""

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, DatabaseError

from .models import AccessAuditLog, AccountRole
from .ordinary_appointment_evidence import appointment_verified_for

ORDINARY_ROLE_NAMES = frozenset(("Treasurer", "SSG Advisor"))
# Keep the ordinary-role runtime in lockstep with D-100 grant eligibility.
# This is a constraint, never a new role grant or role-name permission bypass.
ORDINARY_BASE_ROLES = {"Treasurer": "Student", "SSG Advisor": "Instructor"}
ORDINARY_CONFLICT_ROLES = frozenset((
    "Student", "Instructor", "Treasurer", "SSG Advisor", "Admin", "Technical Super Admin",
))
RUNTIME_GATE_SETTING = "WORKSPACE_ORDINARY_APPOINTMENT_RUNTIME_ENFORCEMENT_ENABLED"
DECISION_ACTION = "account.appointment.decide"


def runtime_enforcement_enabled():
    return getattr(settings, RUNTIME_GATE_SETTING, False) is True


def decisions_enabled():
    """Catalogue v2.7: Technical Super Admin appointment decisions count only under the verified v2.7 policy."""
    from .delegation import DelegationPolicyUnavailable, ordinary_management_enabled
    try:
        return ordinary_management_enabled() is True
    except DelegationPolicyUnavailable:
        return False  # a configured but unavailable policy accepts no decision (fail closed)


def decision_recorded_for(*, account_id, role_name, assigning_account_id, account_role_id):
    """Exactly one decision receipt by the assigning account for exactly this persisted assignment."""
    if not all(type(value) is int and value > 0 for value in (account_id, assigning_account_id, account_role_id)):
        return False
    if type(role_name) is not str or role_name not in ORDINARY_ROLE_NAMES:
        return False
    rows = AccessAuditLog.objects.using(DEFAULT_DB_ALIAS).filter(
        action=DECISION_ACTION, actor_account_id=assigning_account_id, target_account_id=account_id,
        role__role_name=role_name, old_value__isnull=True, new_value__account_role_id=account_role_id,
        new_value__account_id=account_id,
    ).values_list("pk", flat=True)[:2]
    return len(list(rows)) == 1


def verified_ordinary_roles_for(account_id):
    """Recheck each ordinary appointment AND role eligibility on every evaluation.

    A verified document alone is insufficient: the account must still hold its
    current active Student/Instructor base role and no conflicting protected or
    ordinary assignment, even if the conflicting role has since been disabled.
    The persisted assignment is not deleted by this read-only guard. Any
    database/evidence failure denies *all ordinary* roles, leaving other base
    permissions to the ordinary effective-permission evaluator.
    """
    if type(account_id) is not int or account_id <= 0:
        return frozenset()
    try:
        # Include disabled role assignments solely to detect dormant conflicts.
        # Only active assignments are eligible to supply the required base role.
        assignments = tuple(AccountRole.objects.using(DEFAULT_DB_ALIAS).filter(
            account_id=account_id, account__is_active=True,
            account__request_status="Approved", account__is_staff=False,
            account__is_superuser=False,
        ).values_list("role__role_name", "role__is_active", "assigned_by_id", "pk"))
        assigned_names = {name for name, _, _, _ in assignments}
        active_names = {name for name, active, _, _ in assignments if active is True}
        verified = set()
        decisions = None
        for role_name, active, assigner_id, assignment_id in assignments:
            if role_name not in ORDINARY_ROLE_NAMES or active is not True:
                continue
            base_role = ORDINARY_BASE_ROLES[role_name]
            if base_role not in active_names:
                continue
            forbidden = ORDINARY_CONFLICT_ROLES - {base_role, role_name}
            if assigned_names.intersection(forbidden):
                continue
            if not (type(assigner_id) is int and assigner_id > 0):
                continue
            if appointment_verified_for(
                    target_account_id=account_id, role_name=role_name,
                    assigning_account_id=assigner_id,
            ) is True:
                verified.add(role_name)
                continue
            if decisions is None:
                decisions = decisions_enabled()
            if decisions and decision_recorded_for(
                    account_id=account_id, role_name=role_name,
                    assigning_account_id=assigner_id, account_role_id=assignment_id):
                verified.add(role_name)
        return frozenset(verified)
    except DatabaseError:
        # Missing appointment migration, unavailable DB or corrupted ledger:
        # deny ordinary privileges; never fall back to an unverified role.
        return frozenset()
