"""MT-03 Access Control Management API: Roles, custom-role assignment and the Permission Catalogue.

Isolated review modes ONLY (config.review_local_urls and config.review_sandbox_urls), like every WF-03 route;
never config.urls. Default-off switches: WORKSPACE_CUSTOM_ROLES_ENABLED (roles and assignment reads),
WORKSPACE_CUSTOM_ROLE_MUTATIONS_ENABLED (writes) and WORKSPACE_PERMISSION_CATALOGUE_ENABLED (catalogue reads).
Every view inherits the WF-02/WF-03 API base (explicit CSRF, bounded duplicate-key-refusing JSON, throttles,
no-store, Admin-assignment pre-check) and refuses while the protected writer is enabled. Authorization is
decided by the services and the composite Technical Super Admin profile on every request; responses carry no
email, credentials or audit data.
"""

from django.conf import settings
from django.db.models import Count, Exists, OuterRef, Q
from rest_framework import exceptions
from rest_framework.response import Response

from apps.accounts.models import Account
from apps.accounts.registration_review_api import (
    NAME_FIELDS, PAGE_SIZE, RegistrationReviewAPI, ReviewAPIUnavailable, ReviewBurstThrottle, ReviewListThrottle,
    _full_name, _search_terms, _single,
)

from . import custom_roles as cr
from .delegation import (
    DelegationPolicyUnavailable, PermissionManagementDenied, approved_scope, is_framework_only_role,
    is_governance_permission, ordinary_mode_or_none, permission_class,
)
from .executor.client import enabled as executor_enabled
from .models import AccountRole, Permission, Role, RolePermission, Service
from .role_management import RoleChangeConflict, RoleChangeDenied, RoleChangeUnavailable
from .technical_admin import has_technical_authority

MAX_ROWS = 1024
CATALOGUE_GATE = "WORKSPACE_PERMISSION_CATALOGUE_ENABLED"
FIELD_MESSAGES = {
    "role_name": "Use 2 to 50 letters, digits, spaces or ' & ( ) / -, starting with a letter.",
    "description": "Enter a description of 3 to 255 characters.",
    "reason": "Choose a reason.",
    "role_id": "Choose a valid role.",
    "account_id": "Choose a valid account.",
    "expected_role_name": "Reload the role and try again.",
    "active": "Choose Active or Inactive.",
}


class _ManagementAPI(RegistrationReviewAPI):
    def initial(self, request, *args, **kwargs):
        if executor_enabled():  # the protected executor has no MT-03 operation: refuse reads and writes
            raise ReviewAPIUnavailable()
        return super().initial(request, *args, **kwargs)

    def review_gate_open(self):
        return cr.gate_open()

    def require_reader(self, request):
        """Composite Technical Super Admin with catalogue read or custom-role authority (403 otherwise)."""
        try:
            actor = self.require_actor(request, cr.CATALOGUE_READ_CODE)
        except exceptions.PermissionDenied:
            actor = self.require_actor(request, cr.CUSTOM_ROLES_CODE)
        if not cr.can_read(actor):
            raise exceptions.PermissionDenied("The Technical Super Admin profile is required.")
        return actor

    def require_manager(self, request):
        actor = self.require_actor(request, cr.CUSTOM_ROLES_CODE)
        if not has_technical_authority(actor, cr.CUSTOM_ROLES_CODE):
            raise exceptions.PermissionDenied("The Technical Super Admin profile is required.")
        if not cr.mutations_open():
            raise ReviewAPIUnavailable()
        return actor

    def handle_exception(self, exc):
        if isinstance(exc, (cr.CustomRoleConflict, RoleChangeConflict)):
            return Response({"error": {"code": "access_control_conflict", "reason": exc.reason,
                                       "message": "The change could not be made."}}, status=409)
        if isinstance(exc, cr.CustomRoleInvalid):
            return Response({"error": {"code": "invalid_request", "message": "Check the submitted details.",
                                       "fields": {name: [FIELD_MESSAGES[name]] for name in exc.fields if name in FIELD_MESSAGES}}},
                            status=400)
        if isinstance(exc, RoleChangeDenied):
            exc = exceptions.NotFound()  # stale and inaccessible targets look the same
        elif isinstance(exc, RoleChangeUnavailable):
            exc = ReviewAPIUnavailable()
        return super().handle_exception(exc)

    @staticmethod
    def body(request, allowed, required=()):
        data = request.data
        if type(data) is not dict or set(data) - set(allowed) or set(required) - set(data):
            raise exceptions.ValidationError("Unsupported or missing fields.")
        return data

    @staticmethod
    def page(params):
        text = _single(params, "page", "1")
        if not text.isascii() or not text.isdecimal() or not 1 <= int(text) <= 10000:
            raise exceptions.ValidationError("Invalid page.")
        return int(text)


def role_payload(role, assigned=None, granted=None):
    custom = cr.is_custom_role(role)
    return {"role_id": role.pk, "role_name": role.role_name, "description": role.description or None,
            "is_active": role.is_active, "kind": "custom" if custom else "system", "protected": not custom,
            "assigned_accounts": assigned if assigned is not None else AccountRole.objects.filter(role=role).count(),
            "active_permissions": granted if granted is not None else
            RolePermission.objects.filter(role=role, is_active=True).count(),
            "can_rename": custom and not cr.role_referenced(role),
            # Display hint: deletable only when inactive and nothing (not even audit history) references it.
            "deletable": custom and not role.is_active and not cr.role_has_references(role)}


# ---- Roles -----------------------------------------------------------------------------------------------

class RoleCollectionView(_ManagementAPI):
    http_method_names = ["get", "post", "head", "options"]
    QUERY = frozenset({"q", "status", "kind"})

    def get_throttles(self):
        return [ReviewListThrottle()] if self.request.method in ("GET", "HEAD", "OPTIONS") else [ReviewBurstThrottle()]

    def get(self, request):
        actor = self.require_reader(request)
        params = request.query_params
        if set(params) - self.QUERY:
            raise exceptions.ValidationError("Unsupported query fields.")
        status, kind = _single(params, "status"), _single(params, "kind")
        if status not in (None, "active", "inactive") or kind not in (None, "system", "custom"):
            raise exceptions.ValidationError("Invalid filter.")
        roles = (Role.objects.annotate(assigned=Count("account_assignments", distinct=True),
                                       granted=Count("permission_grants", filter=Q(permission_grants__is_active=True),
                                                     distinct=True))
                 .order_by("role_name", "role_id"))
        if status is not None:
            roles = roles.filter(is_active=status == "active")
        for term in _search_terms(_single(params, "q")):
            roles = roles.filter(Q(role_name__icontains=term) | Q(description__icontains=term))
        rows = list(roles[:MAX_ROWS + 1])
        if len(rows) > MAX_ROWS:
            raise ReviewAPIUnavailable()
        referenced = set(AccountRole.objects.filter(role_id__in=[r.pk for r in rows]).values_list("role_id", flat=True)) | set(
            RolePermission.objects.filter(role_id__in=[r.pk for r in rows]).values_list("role_id", flat=True))
        results = []
        for role in rows:
            payload = role_payload(role, role.assigned, role.granted)
            payload["can_rename"] = payload["kind"] == "custom" and role.pk not in referenced
            if kind is None or payload["kind"] == kind:
                results.append(payload)
        # A display hint only: every write re-checks authority inside its lock.
        return Response({"results": results,
                         "can_manage": cr.mutations_open() and has_technical_authority(actor, cr.CUSTOM_ROLES_CODE)})

    def post(self, request):
        actor = self.require_manager(request)
        data = self.body(request, {"role_name", "description", "reason"}, {"role_name", "description", "reason"})
        role_id = cr.create_custom_role(actor=actor, role_name=data["role_name"], description=data["description"],
                                        reason=data["reason"])
        return Response(role_payload(Role.objects.get(pk=role_id)), status=201)


MAX_DETAIL_ROWS = 200


class RoleDetailView(_ManagementAPI):
    http_method_names = ["get", "head", "post", "options"]

    def get_throttles(self):
        return [ReviewListThrottle()] if self.request.method in ("GET", "HEAD", "OPTIONS") else [ReviewBurstThrottle()]

    def get(self, request, role_id):
        """Read only: the role, the accounts holding it and its active permissions (names first, codes second)."""
        self.require_reader(request)
        if request.query_params:
            raise exceptions.ValidationError("Unsupported query fields.")
        role = Role.objects.filter(pk=role_id).first()
        if role is None:
            raise exceptions.NotFound()
        holders = list(Account.objects.filter(role_assignments__role=role).select_related("profile").distinct()
                       .order_by("school_id", "account_id")[:MAX_DETAIL_ROWS + 1])
        bindings = list(RolePermission.objects.filter(role=role, is_active=True).select_related("permission__service")
                        .order_by("permission__service__service_name", "permission__permission_name",
                                  "permission__permission_code")[:MAX_DETAIL_ROWS + 1])
        payload = role_payload(role)
        payload["accounts"] = [{"account_id": a.pk, "school_id": a.school_id, "full_name": _full_name(a),
                                "is_active": a.is_active} for a in holders[:MAX_DETAIL_ROWS]]
        payload["permissions"] = [{"permission_id": b.permission_id, "permission_code": b.permission.permission_code,
                                   "permission_name": b.permission.permission_name,
                                   "service_name": b.permission.service.service_name} for b in bindings[:MAX_DETAIL_ROWS]]
        payload["truncated"] = len(holders) > MAX_DETAIL_ROWS or len(bindings) > MAX_DETAIL_ROWS
        return Response(payload)

    def post(self, request, role_id):
        actor = self.require_manager(request)
        data = self.body(request, {"role_name", "description", "expected_role_name", "expected_description", "reason"},
                         {"expected_role_name", "expected_description", "reason"})
        cr.update_custom_role(actor=actor, role_id=role_id, role_name=data.get("role_name"),
                              description=data.get("description"), expected_role_name=data["expected_role_name"],
                              expected_description=data["expected_description"], reason=data["reason"])
        return Response(role_payload(Role.objects.get(pk=role_id)))


class RoleDeleteView(_ManagementAPI):
    http_method_names = ["post", "options"]

    def post(self, request, role_id):
        actor = self.require_manager(request)
        data = self.body(request, {"expected_role_name", "reason"}, {"expected_role_name", "reason"})
        deleted = cr.delete_custom_role(actor=actor, role_id=role_id, expected_role_name=data["expected_role_name"],
                                        reason=data["reason"])
        return Response({"role_id": deleted, "deleted": True})


class RoleStatusView(_ManagementAPI):
    http_method_names = ["post", "options"]

    def post(self, request, role_id):
        actor = self.require_manager(request)
        data = self.body(request, {"active", "expected_active", "reason"}, {"active", "expected_active", "reason"})
        cr.set_custom_role_status(actor=actor, role_id=role_id, active=data["active"],
                                  expected_active=data["expected_active"], reason=data["reason"])
        return Response(role_payload(Role.objects.get(pk=role_id)))


# ---- Custom-role assignment ------------------------------------------------------------------------------

def _assignment_row(account, roles_by_account, protected_ids, actor_id=None):
    roles = roles_by_account.get(account.pk, [])
    names = {r["role_name"] for r in roles if r["is_active"]}
    restriction = ("protected_account" if account.pk in protected_ids
                   else None if names & cr.BASE_ROLE_NAMES else "no_base_role")
    return {"account_id": account.pk, "school_id": account.school_id, "full_name": _full_name(account),
            "is_self": account.pk == actor_id,
            "is_active": account.is_active, "roles": sorted(r["role_name"] for r in roles if r["is_active"]),
            "custom_roles": sorted(({"role_id": r["role_id"], "role_name": r["role_name"], "is_active": r["is_active"]}
                                    for r in roles if r["custom"]), key=lambda r: r["role_name"]),
            "manageable": restriction is None, "restriction": restriction}


class CustomRoleAssignmentListView(_ManagementAPI):
    http_method_names = ["get", "head", "options"]
    throttle_classes = [ReviewListThrottle]
    QUERY = frozenset({"q", "page"})

    def get(self, request):
        actor = self.require_reader(request)
        params = request.query_params
        if set(params) - self.QUERY:
            raise exceptions.ValidationError("Unsupported query fields.")
        page = self.page(params)
        # Catalogue v2.7: the actor and School Admin / Technical Super Admin holders are eligible too.
        ordinary = cr.ordinary_assignment_mode()
        qs = (Account.objects.filter(request_status="Approved", is_staff=False, is_superuser=False)
              .filter(Exists(AccountRole.objects.filter(account_id=OuterRef("pk")))))
        if not ordinary:
            qs = qs.exclude(pk=actor.pk)
        for term in _search_terms(_single(params, "q")):
            match = Q(school_id__istartswith=term)
            for field in NAME_FIELDS:
                match |= Q(**{f"profile__{field}__icontains": term})
            qs = qs.filter(match)
        rows = list(qs.select_related("profile").order_by("school_id", "account_id")[(page - 1) * PAGE_SIZE:page * PAGE_SIZE + 1])
        ids = [a.pk for a in rows[:PAGE_SIZE]]
        roles_by_account, protected_ids = {}, set()
        for account_id, role_id, name, active in (AccountRole.objects.filter(account_id__in=ids)
                                                  .values_list("account_id", "role_id", "role__role_name", "role__is_active")):
            role = Role(pk=role_id, role_name=name, is_active=active)
            roles_by_account.setdefault(account_id, []).append(
                {"role_id": role_id, "role_name": name, "is_active": active, "custom": cr.is_custom_role(role)})
            if name in cr.PROTECTED_HOLDER_ROLES and not ordinary:
                protected_ids.add(account_id)  # dormant Admin assignments are protected too
        return Response({"results": [_assignment_row(a, roles_by_account, protected_ids, actor.pk) for a in rows[:PAGE_SIZE]],
                         "page": page, "page_size": PAGE_SIZE, "has_next": len(rows) > PAGE_SIZE})


class CustomRoleAssignmentChangeView(_ManagementAPI):
    http_method_names = ["post", "options"]

    def post(self, request, account_id, role_id, action):
        actor = self.require_manager(request)
        if action not in ("assign", "revoke"):
            raise exceptions.NotFound()
        data = self.body(request, {"expected_present", "reason"}, {"expected_present", "reason"})
        change = cr.assign_custom_role if action == "assign" else cr.revoke_custom_role
        return Response(change(actor=actor, target_id=account_id, role_id=role_id,
                               expected_present=data["expected_present"], reason=data["reason"]))


# ---- Permission Catalogue (read only) ----------------------------------------------------------------------

def _catalogue_definitions(ordinary=False):
    """(definitions, blocked codes, version) of the catalogue in force: v2.7 under ordinary management, else v2.4."""
    try:
        if ordinary:
            from .catalogue import validation_v2_7 as module
        else:
            from .catalogue import validation_v2_4 as module
        data = module.validate_catalogue().data
    except Exception:
        return None, frozenset(), None
    definitions = {p["permission_code"]: p for p in data["permissions"]}
    blocked = frozenset(b["permission_code"] for b in data["blocked_permissions"])
    return definitions, blocked, data["manifest_version"]


def _not_delegable(reason, model):
    return {"delegable": False, "roles": [], "custom_roles": False, "reason": reason, "model": model}


def _delegation(permission, protection, custom_eligible, ordinary=False, manageable_roles=()):
    """The running reviewed policy for one code (configuration only, never the viewer's authority)."""
    model = "ordinary_classification" if ordinary else "per_service"
    if not permission.service.is_active:
        return _not_delegable("service_inactive", model)
    if protection == "governance":
        return _not_delegable("governance", model)
    if ordinary:
        # Catalogue v2.7: the classification decides; every active role except the framework-only roles.
        if protection != "ordinary":
            return _not_delegable(protection if protection in ("blocked", "unclassified") else "unclassified", model)
        return {"delegable": True, "roles": sorted(manageable_roles), "model": model,
                "custom_roles": custom_eligible and cr.custom_delegation_enabled(), "reason": None}
    try:
        scope = approved_scope(permission.service.service_code, permission.permission_code)
    except (DelegationPolicyUnavailable, PermissionManagementDenied):
        return _not_delegable("not_delegated", model)
    custom = custom_eligible and cr.custom_delegation_enabled()
    return {"delegable": True, "roles": sorted(scope.role_names), "custom_roles": custom, "reason": None,
            "model": model}


class PermissionCatalogueView(_ManagementAPI):
    http_method_names = ["get", "head", "options"]
    throttle_classes = [ReviewListThrottle]
    QUERY = frozenset({"q", "service", "status"})

    def review_gate_open(self):
        return getattr(settings, CATALOGUE_GATE, False) is True

    def get(self, request):
        actor = self.require_actor(request, cr.CATALOGUE_READ_CODE)
        if not has_technical_authority(actor, cr.CATALOGUE_READ_CODE):
            raise exceptions.PermissionDenied("The Technical Super Admin profile is required.")
        params = request.query_params
        if set(params) - self.QUERY:
            raise exceptions.ValidationError("Unsupported query fields.")
        status, service = _single(params, "status"), _single(params, "service")
        if status not in (None, "active", "inactive") or (service is not None and not (1 <= len(service) <= 100)):
            raise exceptions.ValidationError("Invalid filter.")
        qs = Permission.objects.select_related("service").order_by("permission_code", "permission_id")
        if status is not None:
            qs = qs.filter(service__is_active=status == "active")
        if service is not None:
            qs = qs.filter(service__service_code=service)
        for term in _search_terms(_single(params, "q")):
            qs = qs.filter(Q(permission_code__icontains=term) | Q(permission_name__icontains=term)
                           | Q(description__icontains=term))
        rows = list(qs[:MAX_ROWS + 1])
        if len(rows) > MAX_ROWS:
            raise ReviewAPIUnavailable()
        bound = {}
        for permission_id, name in (RolePermission.objects.filter(permission_id__in=[p.pk for p in rows], is_active=True)
                                    .values_list("permission_id", "role__role_name")):
            bound.setdefault(permission_id, []).append(name)
        ordinary = ordinary_mode_or_none() is True
        definitions, blocked, version = _catalogue_definitions(ordinary)
        manageable_roles = (sorted(r.role_name for r in Role.objects.filter(is_active=True)
                                   if not cr.is_custom_role(r) and not is_framework_only_role(r.role_name))
                            if ordinary else ())
        results = []
        for p in rows:
            definition = (definitions or {}).get(p.permission_code)
            governance = is_governance_permission(p)
            if ordinary:
                protection = permission_class(p)  # ordinary, governance, blocked or unclassified (fails closed)
            else:
                protection = ("governance" if governance or (definition and definition["grant_protection"] == "GOV")
                              else "unclassified" if definition is None or definition["service_code"] != p.service.service_code
                              else "blocked" if p.permission_code in blocked else "ordinary")
            custom_eligible = cr.custom_role_eligible(p)
            results.append({
                "permission_id": p.pk, "permission_code": p.permission_code, "permission_name": p.permission_name,
                "description": p.description or None, "module_name": p.module_name, "action_name": p.action_name,
                "service_code": p.service.service_code, "service_name": p.service.service_name,
                "status": "Active" if p.service.is_active else "Inactive", "roles": sorted(bound.get(p.pk, [])),
                "protection": protection, "custom_role_eligible": custom_eligible,
                "delegation": _delegation(p, protection, custom_eligible, ordinary, manageable_roles),
                "catalogue": None if definition is None else {"readiness": definition["readiness"],
                                                              "scope": definition["scope"],
                                                              "grant_protection": definition["grant_protection"]},
            })
        services = Service.objects.order_by("service_name").values_list("service_code", "service_name", "is_active")
        return Response({"results": results, "total": len(results),
                         "catalogue_version": version,
                         "services": [{"service_code": c, "service_name": n, "is_active": a} for c, n, a in services]})
