"""CL-01 campus-wide appointment history and authorized semester configuration."""

from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, DatabaseError, IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.academic import configuration, services
from apps.academic.models import Semester, SemesterStatus
from apps.academic.teaching import instructor_ref
from apps.access_control.models import AccountRole
from apps.access_control.technical_admin import TECHNICAL_ROLE
from apps.accounts.active_role_context import available_roles
from apps.accounts.models import Account

from . import services as requirements
from .models import DEPARTMENTAL_REQUIREMENTS, DepartmentalAppointment, DepartmentalPosition

DB = DEFAULT_DB_ALIAS
MANAGE_CODE = "clearance.signatories.manage"
GATE_SETTING = "WORKSPACE_DEPARTMENTAL_APPOINTMENTS_ENABLED"
OPEN_STATUSES = frozenset({SemesterStatus.DRAFT, SemesterStatus.ACTIVE, SemesterStatus.DEACTIVATED})
PAGE_SIZE = 20


class AppointmentConflict(Exception):
    def __init__(self, reason):
        self.reason = reason
        super().__init__("The departmental appointment could not be changed.")


def gate_open():
    return getattr(settings, GATE_SETTING, False) is True


def _require_technical_context(auth):
    # Academic authorization has already checked approval, the real Admin
    # assignment, selected-role HDAC and the exact permission (including Deny).
    if auth.acting_role_id is None or not AccountRole.objects.using(DB).filter(
            account=auth.account, role_id=auth.acting_role_id, role__is_active=True,
            role__role_name=TECHNICAL_ROLE).exists():
        raise services.AcademicPeriodDenied("admin_context_required")
    return auth


def authorize(actor):
    return _require_technical_context(services.authorize(actor, MANAGE_CODE, gate=gate_open))


def can_configure(actor):
    """Point-in-time navigation hint. API calls always authorize independently."""
    try:
        authorize(actor)
    except (services.AcademicPeriodDenied, services.AcademicPeriodUnavailable, DatabaseError):
        return False
    return True


def _write(actor, operation):
    authorize(actor)
    try:
        with transaction.atomic(using=DB, durable=True):
            auth = _require_technical_context(services.lock_and_authorize(actor, MANAGE_CODE, gate=gate_open))
            return operation(auth)
    except IntegrityError as exc:
        raise AppointmentConflict("state_changed") from exc


def _period(semester_id, *, lock=False, allowed_statuses=OPEN_STATUSES):
    semester_id = configuration.parse_id(semester_id, "semester_id")
    periods = Semester.objects.using(DB).select_related("school_year")
    if lock:
        periods = periods.select_for_update()
    period = periods.filter(pk=semester_id).first()
    if period is None:
        raise services.AcademicPeriodNotFound()
    if lock and period.status not in allowed_statuses:
        raise AppointmentConflict("period_closed")
    return period


def periods(*, actor):
    authorize(actor)
    return {"results": [configuration.semester_ref(period) for period in Semester.objects.using(DB)
                        .select_related("school_year").order_by("-school_year__start_year", "-term")]}


def _position(raw):
    if type(raw) is not str or raw not in DepartmentalPosition.values:
        raise services.AcademicPeriodInvalid({"position": "invalid"})
    return DepartmentalPosition(raw)


def _role_for(position):
    return "Treasurer" if position == DepartmentalPosition.DEFAULT_TREASURER else "Instructor"


def _eligible(account, position):
    if account is None or not account.is_active or account.request_status != "Approved" or account.is_staff or account.is_superuser:
        return False
    # The shared role evaluator checks persisted active assignments, including
    # Treasurer appointment provenance when v2.7 enforcement is enabled.
    return any(role["role_name"] == _role_for(position) for role in available_roles(account.pk))


def _current(period):
    return {row.position: row for row in DepartmentalAppointment.objects.using(DB)
            .select_related("account__profile").filter(semester=period, active_slot=1)}


def _previous(period):
    start_year = period.school_year.start_year
    return (Semester.objects.using(DB).select_related("school_year")
            .filter(Q(school_year__start_year__lt=start_year)
                    | Q(school_year_id=period.school_year_id, term__lt=period.term))
            .order_by("-school_year__start_year", "-term").first())


def _copy_options(target, source):
    options = []
    for position in DepartmentalPosition:
        original = source.get(position)
        if position in target:
            state = "occupied"
        elif original is None:
            state = "unassigned"
        elif not _eligible(original.account, position):
            state = "ineligible"
        else:
            state = "available"
        options.append({"position": position.value, "state": state,
                        "appointment_id": original.pk if original else None,
                        "account": instructor_ref(original.account) if original else None})
    return options


def _configuration(period):
    current = _current(period)
    previous = _previous(period)
    recoverable = []
    if period.status == SemesterStatus.CLOSED:
        recoverable = [position for position in DEPARTMENTAL_REQUIREMENTS
                       if requirements.transferable_requirements(period.pk, position, current.get(position)).exists()]
    return {
        "semester": configuration.semester_ref(period), "editable": period.status in OPEN_STATUSES,
        "recoverable_positions": recoverable,
        "positions": [
            {"position": position.value, "appointment_id": row.pk if row else None,
             "account": instructor_ref(row.account) if row else None,
             "eligible": _eligible(row.account, position) if row else None}
            for position in DepartmentalPosition for row in [current.get(position)]
        ],
        "previous": ({"semester": configuration.semester_ref(previous), "positions": _copy_options(current, _current(previous))}
                     if previous else None),
    }


def configuration_for(*, actor, semester_id):
    authorize(actor)
    return _configuration(_period(semester_id))


def search(*, actor, semester_id, position, query):
    authorize(actor)
    _period(semester_id)
    position = _position(position)
    query = configuration.clean_text(query, "q", 50, required=False)
    if query is None:
        return {"results": []}
    role_accounts = AccountRole.objects.using(DB).filter(role__role_name=_role_for(position), role__is_active=True)
    accounts = Account.objects.using(DB).select_related("profile").filter(
        pk__in=role_accounts.values("account_id"), is_active=True, request_status="Approved",
        is_staff=False, is_superuser=False,
    ).order_by("school_id", "pk")
    for word in query.split():
        accounts = accounts.filter(Q(school_id__icontains=word) | Q(profile__first_name__icontains=word)
                                   | Q(profile__middle_name__icontains=word) | Q(profile__last_name__icontains=word))
    results = []
    for account in accounts.iterator(chunk_size=PAGE_SIZE):
        if _eligible(account, position):
            results.append(instructor_ref(account))
            if len(results) == PAGE_SIZE:
                break
    return {"results": results}


def history(*, actor, semester_id, page):
    authorize(actor)
    period = _period(semester_id)
    page = configuration.parse_page(page)
    rows = DepartmentalAppointment.objects.using(DB).filter(semester=period).select_related(
        "account__profile", "appointed_by__profile", "ended_by__profile", "copied_from__semester__school_year",
    ).order_by("-appointment_id")
    offset = (page - 1) * PAGE_SIZE
    return {"page": page, "page_size": PAGE_SIZE, "total": rows.count(), "results": [
        {"appointment_id": row.pk, "position": row.position, "account": instructor_ref(row.account),
         "appointed_by": instructor_ref(row.appointed_by), "appointed_at": services._iso(row.appointed_at),
         "ended_at": services._iso(row.ended_at), "ended_by": instructor_ref(row.ended_by) if row.ended_by else None,
         "copied_from": configuration.semester_ref(row.copied_from.semester) if row.copied_from else None}
        for row in rows[offset:offset + PAGE_SIZE]
    ]}


def _append(period, position, account_id, auth, now, *, copied_from=None):
    appointment = DepartmentalAppointment.objects.using(DB).create(
        semester=period, position=position, account_id=account_id, appointed_by=auth.account,
        appointed_role_id=auth.acting_role_id, appointed_at=now, copied_from=copied_from,
    )
    return appointment


def assign(*, actor, semester_id, position, account_id, expected_appointment_id, recovery=False):
    def operation(auth):
        target = _period(semester_id, lock=True, allowed_statuses={SemesterStatus.CLOSED} if recovery else OPEN_STATUSES)
        selected_position = _position(position)
        target_account_id = configuration.parse_id(account_id, "account_id")
        expected = (configuration.parse_id(expected_appointment_id, "expected_appointment_id")
                    if expected_appointment_id is not None else None)
        current = _current(target).get(selected_position)
        if expected != (current.pk if current else None):
            raise AppointmentConflict("state_changed")
        candidate = Account.objects.using(DB).select_for_update().filter(pk=target_account_id).first()
        if not _eligible(candidate, selected_position):
            raise AppointmentConflict("account_ineligible")
        if recovery and (selected_position not in DEPARTMENTAL_REQUIREMENTS
                         or not requirements.transferable_requirements(target.pk, selected_position, current)
                         .exclude(clearance__student_id=target_account_id).exists()):
            raise AppointmentConflict("no_pending_requirements")
        if current and current.account_id == target_account_id:
            raise AppointmentConflict("no_change")
        now = timezone.now()
        if current:
            DepartmentalAppointment.objects.using(DB).filter(pk=current.pk).update(
                active_slot=None, ended_at=now, ended_by=auth.account, ended_role_id=auth.acting_role_id,
            )
        appointment = _append(target, selected_position, target_account_id, auth, now)
        requirements.transfer_departmental_requirements(current, appointment)
        return _configuration(target)

    result = _write(actor, operation)
    _after_commit(semester_id, [position], actor)
    return result


def _after_commit(semester_id, positions, actor):
    """CL-04/07: an appointment can make automatic Treasurer signatures or a final request due (best effort)."""
    from . import automatic
    try:
        semester = configuration.parse_id(semester_id, "semester_id")
        for position in positions:
            automatic.after_appointment(semester, position, actor)
    except Exception:  # noqa: BLE001 - the committed appointment stands; the next run retries
        automatic.LOG.exception("Clearance reconciliation after an appointment change failed")


def copy_previous(*, actor, semester_id, source_semester_id, expected_appointment_ids):
    def operation(auth):
        target = _period(semester_id, lock=True)
        source_id = configuration.parse_id(source_semester_id, "source_semester_id")
        expected = configuration.parse_id_list(expected_appointment_ids, "expected_appointment_ids", len(DepartmentalPosition))
        previous = _previous(target)
        if previous is None or previous.pk != source_id:
            raise AppointmentConflict("state_changed")
        target_rows, source_rows = _current(target), _current(previous)
        # All CL-01 mutations and academic period changes take the shared
        # service lock. Lock the candidates too before revalidating their roles.
        candidates = {row.account_id for position, row in source_rows.items() if position not in target_rows}
        locked = {row.pk: row for row in Account.objects.using(DB).select_for_update().filter(pk__in=candidates).order_by("pk")}
        for row in source_rows.values():
            if row.account_id in locked:
                row.account = locked[row.account_id]
        options = _copy_options(target_rows, source_rows)
        available = [source_rows[option["position"]] for option in options if option["state"] == "available"]
        if sorted(expected) != sorted(row.pk for row in available):
            raise AppointmentConflict("copy_changed")
        if not available:
            raise AppointmentConflict("nothing_to_copy")
        now = timezone.now()
        for row in available:
            appointment = _append(target, row.position, row.account_id, auth, now, copied_from=row)
            requirements.transfer_departmental_requirements(None, appointment)
        return _configuration(target)

    result = _write(actor, operation)
    _after_commit(semester_id, list(DepartmentalPosition.values), actor)
    return result
