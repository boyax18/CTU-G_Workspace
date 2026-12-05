"""Transactional role changes for the authenticated Django Admin surface."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.accounts import session_revocation
from apps.accounts.models import Account

from .models import AccountRole, Role, Service
from .role_management import ADMIN, INSTRUCTOR, TECHNICAL, framework_assignment_receipt, is_eligible_account


def _lock_accounts(actor, account_ids):
    # Match the Workspace service lock order without requiring its catalogue or HDAC grants.
    list(Service.objects.select_for_update().filter(service_code__in=("accounts", "access_control"))
         .order_by("pk").values_list("pk", flat=True))
    accounts = Account.objects.select_for_update().filter(pk__in={actor.pk, *account_ids}).order_by("pk").in_bulk()
    current_actor = accounts.get(actor.pk)
    if not (current_actor and current_actor.is_active and current_actor.is_staff and current_actor.is_superuser):
        raise PermissionDenied
    if set(account_ids) - accounts.keys():
        raise ValidationError("A selected account no longer exists.")
    return accounts


def _assignments(account_ids):
    return list(AccountRole.objects.select_for_update().filter(account_id__in=account_ids).order_by("pk"))


def _roles(rows, *, selected_id=None, selected_name=None):
    from django.db.models import Q

    return Role.objects.select_for_update().filter(
        Q(pk__in={row.role_id for row in rows}) | Q(pk=selected_id)
        | Q(role_name__in=[ADMIN, INSTRUCTOR, TECHNICAL, selected_name])
    ).order_by("pk").in_bulk()


def _role_names(rows, roles, *, active_only=False):
    return {roles[row.role_id].role_name for row in rows if not active_only or roles[row.role_id].is_active}


def _grant(actor, account, role, held, roles):
    if account.is_staff or account.is_superuser:
        raise ValidationError("Workspace roles are assigned to Workspace accounts.")
    if role.role_name in (ADMIN, TECHNICAL):
        if not is_eligible_account(account) or INSTRUCTOR not in _role_names(held, roles, active_only=True):
            raise ValidationError("Elevation requires an active, approved Workspace Instructor.")
        if not role.is_active:
            raise ValidationError("The selected elevation role is inactive.")
        if role.role_name == TECHNICAL and ADMIN not in _role_names(held, roles, active_only=True):
            admin_role = next((item for item in roles.values() if item.role_name == ADMIN and item.is_active), None)
            if admin_role is None:
                raise ValidationError("An active Admin role is required for Technical Super Admin.")
            return admin_role
    return None


def _guard_revocation(role, remaining, roles):
    held = _role_names(remaining, roles)
    if role.role_name == INSTRUCTOR and held & {ADMIN, TECHNICAL}:
        raise ValidationError("Revoke the elevation roles before revoking Instructor.")
    if role.role_name == ADMIN and TECHNICAL in held:
        raise ValidationError("Revoke Technical Super Admin before revoking Admin.")


def _create(actor, account, role):
    assignment = AccountRole.objects.create(account=account, role=role, assigned_by=actor)
    framework_assignment_receipt(actor, assignment, grant=True)
    return assignment


def _remove(actor, row):
    framework_assignment_receipt(actor, row, grant=False)
    row.delete()


@transaction.atomic
def apply_role_action(*, actor, account_ids, role_name, grant):
    accounts = _lock_accounts(actor, account_ids)
    rows = _assignments(account_ids)
    roles = _roles(rows, selected_name=role_name)
    role = next((item for item in roles.values() if item.role_name == role_name), None)
    if role is None:
        raise ValidationError(f"Create the {role_name} role in Django Admin or initialize the Workspace catalogue.")
    by_account = {pk: [] for pk in account_ids}
    for row in rows:
        by_account[row.account_id].append(row)
    count = 0
    for pk in sorted(by_account):
        held = by_account[pk]
        existing = next((row for row in held if row.role_id == role.pk), None)
        if grant and not existing:
            companion = _grant(actor, accounts[pk], role, held, roles)
            if companion:
                _create(actor, accounts[pk], companion)
            _create(actor, accounts[pk], role)
        elif not grant and existing:
            _guard_revocation(role, [row for row in held if row.pk != existing.pk], roles)
            _remove(actor, existing)
        else:
            continue
        session_revocation.advance(pk)
        count += 1
    return count


@transaction.atomic
def save_assignment(*, actor, assignment, previous_account_id=None):
    ids = {assignment.account_id}
    if previous_account_id is not None:
        ids.add(previous_account_id)
    accounts = _lock_accounts(actor, ids)
    rows = _assignments(ids)
    roles = _roles(rows, selected_id=assignment.role_id)
    role = roles.get(assignment.role_id)
    previous = next((row for row in rows if row.pk == assignment.pk), None)
    if role is None or (previous_account_id is not None and previous is None):
        raise ValidationError("The selected assignment or role has changed. Reload the form.")
    if previous and (previous.account_id, previous.role_id) == (assignment.account_id, assignment.role_id):
        return
    remaining = [row for row in rows if row.pk != assignment.pk]
    if previous:
        previous_role = roles[previous.role_id]
        _guard_revocation(previous_role, [row for row in remaining if row.account_id == previous.account_id], roles)
        framework_assignment_receipt(actor, previous, grant=False)
    companion = _grant(actor, accounts[assignment.account_id], role,
                       [row for row in remaining if row.account_id == assignment.account_id], roles)
    assignment.assigned_by = actor
    assignment.save(update_fields=("account", "role", "assigned_by") if previous else None)
    if companion:
        _create(actor, accounts[assignment.account_id], companion)
    framework_assignment_receipt(actor, assignment, grant=True)
    for pk in sorted(ids):
        session_revocation.advance(pk)


@transaction.atomic
def delete_assignments(*, actor, assignments):
    ids = {row.pk for row in assignments}
    account_ids = {row.account_id for row in assignments}
    _lock_accounts(actor, account_ids)
    rows = _assignments(account_ids)
    if ids - {row.pk for row in rows}:
        raise ValidationError("The selected assignments have changed. Reload the list.")
    roles = _roles(rows)
    remaining = [row for row in rows if row.pk not in ids]
    for row in rows:
        if row.pk in ids:
            _guard_revocation(roles[row.role_id], [item for item in remaining if item.account_id == row.account_id], roles)
            _remove(actor, row)
    for pk in sorted(account_ids):
        session_revocation.advance(pk)
