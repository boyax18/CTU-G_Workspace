from apps.access_control.catalogue.validation_v2_7 import (
    CatalogueV27ValidationError,
    validate_catalogue,
)

LOCAL_PROVISIONED_PERMISSION_CODES = frozenset({
    "access_control.roles.custom.manage",
    "clearance.signatures.self.manage",
    "access_control.delegate.clearance",
    "access_control.delegate.academic",
    "access_control.role_assignments.ordinary.manage",
})
LOCAL_PROVISIONED_ROLE_NAMES = frozenset({"SSG Advisor"})


def canonical_configuration():
    try:
        data = validate_catalogue().data
    except CatalogueV27ValidationError as exc:
        raise RuntimeError("The canonical catalogue v2.7 configuration is not valid.") from exc

    services = tuple(dict(service) for service in data["services"])
    roles = tuple(dict(role) for role in data["roles"])
    permissions = tuple(dict(permission) for permission in data["permissions"])
    role_permissions = tuple(dict(binding) for binding in data["default_bindings"])
    if len(roles) != 6 or len(permissions) != 99 or len(role_permissions) != 112:
        raise RuntimeError("The canonical catalogue totals no longer match the supported v2.7 configuration.")
    return {
        "roles": roles,
        "services": services,
        "permissions": permissions,
        "role_permissions": role_permissions,
    }


def local_development_foundation(canonical=None):
    """Canonical baseline minus records that need actor-attributed local provisioning receipts."""
    canonical = canonical or canonical_configuration()
    deferred = LOCAL_PROVISIONED_PERMISSION_CODES
    return {
        "roles": tuple(role for role in canonical["roles"]
                       if role["role_name"] not in LOCAL_PROVISIONED_ROLE_NAMES),
        "services": canonical["services"],
        "permissions": tuple(permission for permission in canonical["permissions"]
                             if permission["permission_code"] not in deferred),
        "role_permissions": tuple(
            binding for binding in canonical["role_permissions"]
            if binding["role_name"] not in LOCAL_PROVISIONED_ROLE_NAMES
            and binding["permission_code"] not in deferred
        ),
    }
