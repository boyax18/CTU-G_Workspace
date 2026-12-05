"""WF-02.05 account directory, read-only detail and status changes (stage 1).

Reads are mounted directly in config.urls behind an independent default-off directory gate.
The isolated account_status_urls additionally mounts separately gated status writes.
Every view subclasses RegistrationReviewAPI on purpose: it reuses the explicit CSRF check, the
bounded JSON parser, no-store headers, the Admin-assignment pre-check and error mapping, and the
existing P1/P3C release safeguard already refuses any mounted RegistrationReviewAPI route that is
not an approved read route (D-69). Its own default-off gate WORKSPACE_ACCOUNT_STATUS_ENABLED.

MT-02 (2 Dec 2026): the list accepts ``category=student|instructor`` for the two Account Directory
tables. The eligible population, authorization and actions are unchanged; a category only narrows it
by the account's actual assigned roles. Roles and the Student's active-semester Class Section are
read for the whole page in constant queries (no N+1). Without ``category`` the response is the original
WF-02.05 contract.

MT-02.01 (4 Dec 2026): directory VISIBILITY is separated from mutation AUTHORITY. Every read (list, detail,
history) covers every Approved, non-framework account, including accounts that also hold Admin, Technical
Super Admin or other governance roles, and the signed-in reviewer's own account. Visibility never grants a
change: the suspend/activate and assisted-recovery services still refuse administrator, governance,
framework and own accounts inside their locks (D-71), and the detail view reports such an account as
``protection`` and advertises no status action for it.
"""

import re

from django.conf import settings
from django.db.models import Exists, OuterRef, Q
from rest_framework import exceptions
from rest_framework.response import Response

from apps.access_control.audit import APPROVAL_ACTION
from apps.access_control.models import AccessAuditLog, AccountRole

from .account_status import (
    ACTIVATE_ACTION, ACTIVATE_CODE, READ_CODE, SUSPEND_ACTION, SUSPEND_CODE, AccountStatusConflict,
    activate_account, gate_open, is_reserved_role, suspend_account,
)
from .models import Account
from .registration_review_api import (
    MAX_ACCOUNT_ID, NAME_FIELDS, PAGE_SIZE, RegistrationReviewAPI, ReviewBurstThrottle, ReviewListThrottle,
    _clean, _full_name, _profile_or_none, _search_terms, _single,
)

QUERY_FIELDS = frozenset({"page", "q", "status", "category"})
STATUSES = {"active": True, "inactive": False}
# MT-02: the two Account Directory tables. Categorized ONLY by the account's actual assigned roles (never
# by the signed-in reviewer's or the target's selected role context); an account holding both appears in
# both tables as the same record, once per table. Every other assigned role (Admin, Technical Super Admin,
# Treasurer, SSG Advisor, custom roles) is shown in the Roles column, never as a category or an exclusion
# (MT-02.01).
CATEGORIES = {"student": "Student", "instructor": "Instructor"}
_SECTION_QUERY = re.compile(r"(?P<code>[A-Z0-9./]*?)-?(?P<year>[1-6])(?P<letter>[A-D])?")
_COURSE_CODE = re.compile(r"[A-Z0-9./]{2,20}")


def directory_accounts():
    """MT-02.01: the Account Directory's READ population: every Approved, non-framework account, whatever
    other roles it holds (Admin, Technical Super Admin, Treasurer, custom roles) and including the reviewer.
    Pending and Rejected accounts are never listed. Visibility only: it never decides a change (D-71 is
    enforced by the mutation services inside their locks; see ``protection``)."""
    return Account.objects.filter(request_status="Approved", is_staff=False, is_superuser=False)


def protection(actor, account):
    """D-71 as a read-only hint for one visible account: ``own_account``, ``privileged_account`` (any assigned
    administrator or governance role, active or not, or a framework account) or None. Never authorizes:
    the suspend/activate and assisted-recovery services re-check the same rules inside their locks."""
    if account.pk == actor.pk:
        return "own_account"
    if account.is_staff or account.is_superuser or any(
            is_reserved_role(name) for name in AccountRole.objects.filter(account_id=account.pk)
            .values_list("role__role_name", flat=True)):
        return "privileged_account"
    return None


def _roles(account):
    return sorted(set(AccountRole.objects.filter(account_id=account.pk, role__is_active=True)
                      .values_list("role__role_name", flat=True)))


def _roles_by_account(account_ids):
    """Every page row's actual assigned roles in ONE query (no per-row lookups)."""
    roles = {}
    for account_id, name in (AccountRole.objects.filter(account_id__in=account_ids, role__is_active=True)
                             .values_list("account_id", "role__role_name")):
        roles.setdefault(account_id, set()).add(name)
    return {account_id: sorted(names) for account_id, names in roles.items()}


def _holds(role_name):
    return Exists(AccountRole.objects.filter(account_id=OuterRef("pk"), role__role_name=role_name, role__is_active=True))


def _current_semester():
    from apps.academic.models import Semester, SemesterStatus
    return Semester.objects.select_related("school_year").filter(status=SemesterStatus.ACTIVE).first()


def _section_filter(raw):
    """A Class Section search ('BSIT - 3A', '3A', 'BSIT') on the participation's own section, or None."""
    if raw is None:
        return None
    compact = re.sub(r"\s+", "", raw).upper()
    match = _SECTION_QUERY.fullmatch(compact)
    if match:
        found = Q(section__year_level=int(match.group("year")))
        if match.group("code"):
            found &= Q(section__course__code__istartswith=match.group("code"))
        if match.group("letter"):
            found &= Q(section__section_letter=match.group("letter"))
        return found
    return Q(section__course__code__istartswith=compact) if _COURSE_CODE.fullmatch(compact) else None


def _class_sections(semester, account_ids):
    """MT-02: each Student's Class Section from their FINALIZED participation in the Active semester only.

    One query for the page. ``enrolled`` (the participation's section), ``no_section`` (a finalized
    participation without a section, permitted for Irregular students), ``not_enrolled`` (no finalized
    participation this semester) or ``unavailable`` (no Active semester: earlier enrollments are never
    presented as current). Never inferred from the name, CTU-G ID or year level; never editable here.
    """
    if semester is None:
        return {account_id: {"state": "unavailable", "name": None} for account_id in account_ids}
    from apps.academic.models import SemesterParticipation
    found = {p.student_id: p for p in SemesterParticipation.objects.select_related("section__course")
             .filter(semester=semester, student_id__in=account_ids)}
    sections = {}
    for account_id in account_ids:
        participation = found.get(account_id)
        if participation is None:
            sections[account_id] = {"state": "not_enrolled", "name": None}
        elif participation.section_id is None:
            sections[account_id] = {"state": "no_section", "name": None}
        else:
            sections[account_id] = {"state": "enrolled", "name": participation.section.display_name}
    return sections


def _id_label(account):
    return "CTU-G ID"


# WF-02.06 D-74 (owner-approved 18 Nov 2026): the ONLY audit events a school-account reader may see,
# each reduced to a fixed event type, a fixed description, its time and a server-made actor label.
# Raw audit JSON, reasons, approval attestations, IDs and identities are never returned (D-73, D-77).
HISTORY_EVENTS = {
    APPROVAL_ACTION: ("registration_approved", "Registration approved"),
    SUSPEND_ACTION: ("account_deactivated", "Account deactivated"),
    ACTIVATE_ACTION: ("account_reactivated", "Account reactivated"),
}
STATUS_ACTIONS = (SUSPEND_ACTION, ACTIVATE_ACTION)
# What each status event must record (old is_active, new is_active); anything else is not shown.
_STATUS_STATES = {SUSPEND_ACTION: (True, False), ACTIVATE_ACTION: (False, True)}
HISTORY_QUERY_FIELDS = frozenset({"page"})
_HISTORY_COLUMNS = ("action", "actor_account_id", "old_value", "new_value", "created_at")


def _history_rows(account_id, actions):
    """Deterministic newest first (the append-only primary key); only the columns needed."""
    return (AccessAuditLog.objects.filter(target_account_id=account_id, action__in=actions)
            .order_by("-access_audit_log_id").values(*_HISTORY_COLUMNS))


def _actor_label(actor_id, viewer):
    # D-73: generated from the trusted session identity; never a name, e-mail, School ID or ID.
    return "You" if type(actor_id) is int and actor_id == viewer.pk else "An administrator"


def _recorded_state(value):
    state = value.get("is_active") if isinstance(value, dict) else None
    return state if type(state) is bool else None


def _history_entry(row, viewer):
    event, description = HISTORY_EVENTS[row["action"]]
    entry = {"event": event, "description": description,
             "occurred_at": row["created_at"].isoformat(), "actor": _actor_label(row["actor_account_id"], viewer)}
    if row["action"] in _STATUS_STATES:
        # Only states the audit row itself recorded, and only when they match the event; never inferred.
        recorded = (_recorded_state(row["old_value"]), _recorded_state(row["new_value"]))
        previous, new = recorded if recorded == _STATUS_STATES[row["action"]] else (None, None)
        entry.update(previous_is_active=previous, new_is_active=new)
    return entry


def _approved_at(account):
    """D-75: the append-only approval audit time (written with the decision); otherwise the account's
    own reviewed_at (legacy rows); otherwise None ("Not recorded"). A date is never inferred."""
    audited = (AccessAuditLog.objects.filter(target_account_id=account.pk, action=APPROVAL_ACTION)
               .order_by("-access_audit_log_id").values_list("created_at", flat=True).first())
    moment = audited or account.reviewed_at
    return moment.isoformat() if moment else None


def _page(params):
    page_text = _single(params, "page", "1")
    if not page_text.isascii() or not page_text.isdecimal() or not 1 <= int(page_text) <= 10000:
        raise exceptions.ValidationError("Invalid page.")
    return int(page_text)


class AccountStatusAPI(RegistrationReviewAPI):
    def review_gate_open(self):
        return gate_open()

    def handle_exception(self, exc):
        if isinstance(exc, AccountStatusConflict):
            return Response({"error": {
                "code": "account_status_conflict", "reason": exc.reason,
                "message": "The account status could not be changed.",
            }}, status=409)
        return super().handle_exception(exc)


class SchoolAccountReadAPI(AccountStatusAPI):
    def review_gate_open(self):
        return getattr(settings, "WORKSPACE_ACCOUNT_DIRECTORY_ENABLED", False) is True or gate_open()


class SchoolAccountListView(SchoolAccountReadAPI):
    http_method_names = ["get", "head", "options"]
    throttle_classes = [ReviewListThrottle]

    def get(self, request):
        self.require_actor(request, READ_CODE)
        params = request.query_params
        if set(params) - QUERY_FIELDS:
            raise exceptions.ValidationError("Unsupported query fields.")
        page_text = _single(params, "page", "1")
        if not page_text.isascii() or not page_text.isdecimal() or not 1 <= int(page_text) <= 10000:
            raise exceptions.ValidationError("Invalid page.")
        page = int(page_text)
        status_value = _single(params, "status")
        if status_value is not None and status_value not in STATUSES:
            raise exceptions.ValidationError("Invalid status.")
        category = _single(params, "category")
        if category is not None and category not in CATEGORIES:
            raise exceptions.ValidationError("Invalid category.")
        eligible = directory_accounts()
        qs = eligible
        if category is not None:
            qs = qs.filter(_holds(CATEGORIES[category]))
        if status_value is not None:
            qs = qs.filter(is_active=STATUSES[status_value])
        raw_query = _single(params, "q")
        terms = _search_terms(raw_query)
        semester = _current_semester() if category == "student" else None
        identity = Q()
        for term in terms:
            match = Q(school_id__istartswith=term)
            for field in NAME_FIELDS:
                match |= Q(**{f"profile__{field}__icontains": term})
            identity &= match
        section = _section_filter(raw_query) if terms and semester is not None else None
        if section is not None:
            # MT-02: Student search also matches the CURRENT Class Section (finalized, Active semester only).
            from apps.academic.models import SemesterParticipation
            enrolled = SemesterParticipation.objects.filter(semester=semester, section__isnull=False).filter(section)
            qs = qs.filter(identity | Q(pk__in=enrolled.values("student_id")))
        elif terms:
            qs = qs.filter(identity)
        qs = qs.select_related("requested_role", "profile").order_by("school_id", "account_id")
        start = (page - 1) * PAGE_SIZE
        fetched = list(qs[start:start + PAGE_SIZE + 1])
        rows, has_next = fetched[:PAGE_SIZE], len(fetched) > PAGE_SIZE
        ids = [account.pk for account in rows]
        roles = _roles_by_account(ids)
        # Minimized fields: no email, credentials, review data, sessions or permission detail.
        results = [{
            "account_id": account.pk, "school_id": account.school_id, "id_label": _id_label(account),
            "full_name": _full_name(account), "roles": roles.get(account.pk, []), "is_active": account.is_active,
        } for account in rows]
        body = {"results": results, "page": page, "page_size": PAGE_SIZE, "has_next": has_next}
        if category is None:
            return Response(body)  # the original WF-02.05 contract, unchanged
        if category == "student":
            sections = _class_sections(semester, ids)
            for item in results:
                item["class_section"] = sections[item["account_id"]]
            body["current_semester"] = ({"label": semester.label, "school_year_label": semester.school_year.label}
                                        if semester is not None else None)
        # Never a silent exclusion: listed accounts holding neither table's role are counted (no third table).
        body["category"] = category
        body["unclassified_count"] = eligible.exclude(_holds("Student")).exclude(_holds("Instructor")).count()
        return Response(body)


class SchoolAccountDetailView(SchoolAccountReadAPI):
    http_method_names = ["get", "head", "options"]
    throttle_classes = [ReviewListThrottle]

    def get(self, request, account_id):
        actor = self.require_actor(request, READ_CODE)
        if request.query_params:
            raise exceptions.ValidationError("Unsupported query fields.")
        if not 1 <= account_id <= MAX_ACCOUNT_ID:
            raise exceptions.NotFound()
        account = directory_accounts().select_related("requested_role", "profile").filter(pk=account_id).first()
        if account is None:
            raise exceptions.NotFound()
        profile = _profile_or_none(account)
        roles = _roles(account)
        protected = protection(actor, account)
        response = Response({
            "account_id": account.pk, "school_id": account.school_id, "id_label": _id_label(account),
            "name": {field: _clean(getattr(profile, f"{field}_name" if field != "suffix" else "suffix", None))
                     for field in ("first", "middle", "last", "suffix")},
            # Current state comes from the account row only (D-75); history never decides it.
            "full_name": _full_name(account), "roles": roles, "is_active": account.is_active,
            "request_status": account.request_status, "created_at": account.created_at.isoformat(),
            # A hint only: the service re-checks it inside the lock (D-63).
            "can_reactivate": bool(roles),
            # MT-02.01: visible is not changeable. A hint only; the services re-check D-71 inside their locks.
            "protection": protected,
            # WF-02.06 D-75/D-76: status dates; None means "Not recorded".
            "approved_at": _approved_at(account),
            "last_status_change": next(
                (_history_entry(row, actor) for row in _history_rows(account.pk, STATUS_ACTIONS)[:1]), None),
        })
        from .management_availability import attach_available_actions
        # A protected account is readable but never offered a status change.
        return attach_available_actions(response, actor, account.pk, "status" if protected is None else "none")


class SchoolAccountHistoryView(SchoolAccountReadAPI):
    """WF-02.06 D-76: read-only, paginated status history of ONE eligible account.

    Same gate, session, Admin-assignment, service and exact-permission checks as the WF-02.05 detail
    (accounts.school_accounts.read; account-level Deny wins), the same directory population (MT-02.01)
    and the same non-enumerating 404. Only the D-74 allowlisted events are read; nothing is written.
    """

    http_method_names = ["get", "head", "options"]
    throttle_classes = [ReviewListThrottle]

    def get(self, request, account_id):
        actor = self.require_actor(request, READ_CODE)
        params = request.query_params
        if set(params) - HISTORY_QUERY_FIELDS:
            raise exceptions.ValidationError("Unsupported query fields.")
        page = _page(params)
        if not 1 <= account_id <= MAX_ACCOUNT_ID:
            raise exceptions.NotFound()
        if not directory_accounts().filter(pk=account_id).exists():
            raise exceptions.NotFound()
        start = (page - 1) * PAGE_SIZE
        rows = list(_history_rows(account_id, tuple(HISTORY_EVENTS))[start:start + PAGE_SIZE + 1])
        return Response({"results": [_history_entry(row, actor) for row in rows[:PAGE_SIZE]],
                         "page": page, "page_size": PAGE_SIZE, "has_next": len(rows) > PAGE_SIZE})


class _StatusChangeView(AccountStatusAPI):
    http_method_names = ["post", "options"]
    throttle_classes = [ReviewBurstThrottle]
    code = None
    change = None

    def post(self, request, account_id):
        actor = self.require_actor(request, self.code)
        data = request.data
        if not isinstance(data, dict) or set(data) != {"expected_active"} or type(data["expected_active"]) is not bool:
            raise exceptions.ValidationError("Provide exactly the confirmed expected_active state.")
        if not 1 <= account_id <= MAX_ACCOUNT_ID:
            raise exceptions.NotFound()
        result = type(self).change(actor=actor, target_id=account_id, expected_active=data["expected_active"])
        return Response(result)


class SuspendSchoolAccountView(_StatusChangeView):
    code = SUSPEND_CODE
    change = staticmethod(suspend_account)


class ActivateSchoolAccountView(_StatusChangeView):
    code = ACTIVATE_CODE
    change = staticmethod(activate_account)
