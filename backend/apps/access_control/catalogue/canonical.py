"""The canonical Workspace configuration: the validated catalogue v2.7 plus the owner-approved default bindings.

``canonical_configuration()`` is the single source for ``bootstrap_workspace`` (Django provisioning) and
``generate_workspace_seed`` (``scripts/sql/workspace_seed.sql``), so both provision identical rows.

The pinned v2.7 catalogue is used unchanged (same bytes, digest and HDAC rules: Explicit Deny precedence, the
selected role context, ordinary-management classification). ``canonical_default_bindings.json`` adds only default
role bindings of EXISTING v2.7 permission codes, each approved by the project owner and validated here: the code must
be an ordinary v2.7 definition (grant protection ORD, readiness P, not blocked, outside the governance namespaces), the
role a predefined non-framework v2.7 role, and the binding new. The file is pinned (SHA-256 of its LF-normalized
bytes) together with the exact binding set, so it cannot widen grants silently.
"""

import json
from hashlib import sha256
from pathlib import Path

from apps.access_control.catalogue.validation_v2_7 import (
    CatalogueV27ValidationError,
    ORDINARY,
    classes_of,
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

AMENDMENT_PATH = Path(__file__).with_name("canonical_default_bindings.json")
AMENDMENT_SCHEMA = "canonical-default-bindings-v1"
# Code pins, never read from the file they protect (owner approval, Phase 3 targeted remediation, 10 Dec 2026).
AMENDMENT_SHA256 = "5257b6325f47813de890a014e4815041e8c7fb73f9f078fc256435ccd46853f3"
APPROVED_DEFAULT_BINDINGS = frozenset({("Student", "clearance.signatures.self.manage")})
CATALOGUE_TOTALS = {"roles": 6, "permissions": 99, "default_bindings": 112}
CANONICAL_TOTALS = {"roles": 6, "permissions": 99, "role_permissions": 113}


class CanonicalAmendmentError(RuntimeError):
    """The canonical default-binding amendment is missing, altered or outside its approved scope."""


def _require(condition, message):
    if not condition:
        raise CanonicalAmendmentError(message)


def amendment_bindings(data):
    """The approved additional default bindings, validated against the effective v2.7 catalogue ``data``."""
    try:
        raw = AMENDMENT_PATH.read_bytes()
    except OSError as exc:
        raise CanonicalAmendmentError("The canonical default-binding amendment is unavailable.") from exc
    _require(sha256(raw.replace(b"\r\n", b"\n")).hexdigest() == AMENDMENT_SHA256,
             "Pinned canonical default-binding amendment digest mismatch; owner approval required.")
    try:
        amendment = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError) as exc:
        raise CanonicalAmendmentError("Invalid canonical default-binding amendment JSON.") from exc
    _require(type(amendment) is dict and set(amendment) == {"schema_version", "catalogue", "approval", "default_bindings"}
             and amendment["schema_version"] == AMENDMENT_SCHEMA, "Invalid canonical amendment structure.")
    _require(amendment["catalogue"] == {"manifest_version": data["manifest_version"],
                                        "effective_digest": validate_catalogue().digest},
             "The amendment does not extend the validated catalogue v2.7.")
    rows = amendment["default_bindings"]
    _require(type(rows) is list and all(type(row) is dict and set(row) == {"role_name", "permission_code", "purpose"}
                                        for row in rows), "Invalid canonical amendment bindings.")
    pairs = [(row["role_name"], row["permission_code"]) for row in rows]
    _require(len(set(pairs)) == len(pairs) and set(pairs) == APPROVED_DEFAULT_BINDINGS,
             "The amendment bindings differ from the owner-approved bindings.")
    classes = classes_of(data)
    definitions = {p["permission_code"]: p for p in data["permissions"]}
    framework_only = set(data["ordinary_management"]["framework_only_roles"])
    roles = {r["role_name"] for r in data["roles"]}
    existing = {(b["role_name"], b["permission_code"]) for b in data["default_bindings"]}
    for role_name, code in pairs:
        _require(code in definitions and classes[code][1] == ORDINARY,
                 "An amended binding must use an existing ordinary catalogue v2.7 code.")
        _require(role_name in roles and role_name not in framework_only,
                 "An amended binding must name a predefined, non-framework catalogue role.")
        _require((role_name, code) not in existing, "An amended binding must be new.")
    return tuple({"role_name": role_name, "permission_code": code} for role_name, code in pairs)


def canonical_configuration():
    try:
        data = validate_catalogue().data
    except CatalogueV27ValidationError as exc:
        raise RuntimeError("The canonical catalogue v2.7 configuration is not valid.") from exc

    services = tuple(dict(service) for service in data["services"])
    roles = tuple(dict(role) for role in data["roles"])
    permissions = tuple(dict(permission) for permission in data["permissions"])
    catalogue_bindings = tuple(dict(binding) for binding in data["default_bindings"])
    if (len(roles), len(permissions), len(catalogue_bindings)) != tuple(CATALOGUE_TOTALS.values()):
        raise RuntimeError("The canonical catalogue totals no longer match the supported v2.7 configuration.")
    try:
        added = amendment_bindings(data)
    except CanonicalAmendmentError as exc:
        raise RuntimeError("The canonical default-binding amendment is not valid.") from exc
    role_permissions = catalogue_bindings + added
    if (len(roles), len(permissions), len(role_permissions)) != tuple(CANONICAL_TOTALS.values()):
        raise RuntimeError("The canonical totals no longer match the supported configuration.")
    return {
        "roles": roles,
        "services": services,
        "permissions": permissions,
        "role_permissions": role_permissions,
    }


def amended_roles(permission_code):
    """Predefined roles the owner-approved amendment binds to ``permission_code`` by default (empty when none)."""
    return frozenset(role for role, code in APPROVED_DEFAULT_BINDINGS if code == permission_code)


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
