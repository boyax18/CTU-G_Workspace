from apps.access_control.catalogue.validation_v2_7 import (
    CatalogueV27ValidationError,
    validate_catalogue,
)


def canonical_configuration():
    try:
        data = validate_catalogue().data
    except CatalogueV27ValidationError as exc:
        raise RuntimeError("The canonical catalogue v2.7 configuration is not valid.") from exc

    services = tuple(dict(service) for service in data["services"])
    roles = tuple(dict(role) for role in data["roles"])
    permissions = tuple(dict(permission) for permission in data["permissions"])
    role_permissions = tuple(dict(binding) for binding in data["default_bindings"])
    if len(permissions) != 99 or len(role_permissions) != 112:
        raise RuntimeError("The canonical catalogue totals no longer match the supported v2.7 configuration.")
    return {
        "roles": roles,
        "services": services,
        "permissions": permissions,
        "role_permissions": role_permissions,
    }
