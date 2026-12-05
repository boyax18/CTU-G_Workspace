"""Permission Catalogue v2.5 overlay validation (MT-03 clearance delegation, custom roles only), stdlib only.

Chain: the unchanged validation_v2_4.validate_catalogue() runs first and must produce the reviewed v2.4 digest.
The v2.5 candidate delta and addendum (review_only/access_control_v2_5, candidate 2) must match their pinned
SHA-256 bytes. Exactly ONE operation is accepted: the Technical Super Admin default binding of the existing
access_control.delegate.clearance definition. Every other guarantee of the previous revisions is re-checked on the
result. No Django setup, ORM or database. Validation alone confers no authority.

DELEGATION_POLICY is the reviewed server policy the addendum documents (owner decision 3 Dec 2026: custom roles
only, so no predefined role is named). config.review_local_settings sets exactly this value behind its own
process-only marker; the launcher readiness check compares the running settings against it.

INDEPENDENT_APPROVAL stays None until a separately authorized change records an independent reviewer's completed
sign-off for exactly these pins; require_independent_approval() refuses until then and production release always
requires it. OWNER_LOCAL_AUTHORIZATION records the project owner's authorization of LOCAL DEVELOPMENT use only
(3 December 2026); it never satisfies require_independent_approval() and does not itself authorize provisioning
ctug_workspace.
"""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from types import MappingProxyType

from . import validation_v2 as v2
from . import validation_v2_1 as v21
from . import validation_v2_2 as v22
from . import validation_v2_3 as v23
from . import validation_v2_4 as v24

ROOT = v2.ROOT
DELTA = "review_only/access_control_v2_5/v2_5_delta.json"
ADDENDUM = "review_only/access_control_v2_5/ADDENDUM_PROPOSED.md"
# Candidate pins (code constants; never read from the files they protect).
DELTA_SHA256 = "a0a6d8075c518e75abfc53b4d3dca4d5db8f1ed4f6d3568c77234348340a8299"
ADDENDUM_SHA256 = "0c0e015cdd286fba64ecf21c4f8b36a9d3c2323274a52cd32df295f7b3ebb982"
BASE_MANIFEST_VERSION = "catalogue-v2.4"
BASE_EFFECTIVE_DIGEST = "a0e54f066a3180c21a00759dbc5d23f959a26cd272ee03a911ddd173d05db177"
BASE_ADDENDUM_SHA256 = "2d1b4fa2775a4922a49c29703ec7d6dd3ff651a189632cfb4888c8ef62b1f75b"
DELTA_SCHEMA = "catalogue-delta-v2.5"
RESULT_VERSIONS = {"schema_version": "static-catalogue-v2.5", "manifest_version": "catalogue-v2.5",
                   "source_revision": "v2.5-candidate-2"}
DELEGATE_CLEARANCE_CODE = "access_control.delegate.clearance"
SIGNATURE_CODE = "clearance.signatures.self.manage"
TECHNICAL = "Technical Super Admin"
EXPECTED_TOTALS = {"permissions": 99, "default_bindings": 111}
# The reviewed server policy (custom roles only). Never read from request data.
DELEGATION_POLICY = MappingProxyType({"clearance": MappingProxyType({
    "authority_permission": DELEGATE_CLEARANCE_CODE,
    "permission_codes": (SIGNATURE_CODE,),
    "role_names": (),
})})
INDEPENDENT_APPROVAL = None
SIGN_OFF_ROOT = ROOT
SIGN_OFF_DIRECTORY = "docs/security/"
SIGN_OFF_DECISIONS = ("v2.1 decision: APPROVED", "v2.2 decision: APPROVED", "v2.3 decision: APPROVED",
                      "v2.4 decision: APPROVED", "v2.5 decision: APPROVED")
OWNER_LOCAL_AUTHORIZATION = {
    "delta_sha256": "a0a6d8075c518e75abfc53b4d3dca4d5db8f1ed4f6d3568c77234348340a8299",
    "addendum_sha256": "0c0e015cdd286fba64ecf21c4f8b36a9d3c2323274a52cd32df295f7b3ebb982",
    "record": "docs/security/MT03_V2_5_Owner_Local_Development_Authorization_2026-12-03.md",
}
OWNER_LOCAL_LINES = ("Owner local-development authorization: catalogue v2.5",
                     "Scope: local development only", "Independent approval: OPEN")


class CatalogueV25ValidationError(ValueError):
    """No data is substituted or repaired after a validation failure."""


def _require(condition, message):
    if not condition:
        raise CatalogueV25ValidationError(message)


def _read(relative):
    try:
        return (ROOT / relative).read_bytes()
    except OSError as exc:
        raise CatalogueV25ValidationError("A pinned v2.5 file is unavailable.") from exc


def policy_as_settings():
    """The reviewed policy in the plain list form Django settings use (delegation.approved_scope input)."""
    return {code: {"authority_permission": entry["authority_permission"],
                   "permission_codes": list(entry["permission_codes"]), "role_names": list(entry["role_names"])}
            for code, entry in DELEGATION_POLICY.items()}


def _check_guarantees(before, data):
    codes = [p["permission_code"] for p in data["permissions"]]
    pairs = [(b["role_name"], b["permission_code"]) for b in data["default_bindings"]]
    old_pairs = [(b["role_name"], b["permission_code"]) for b in before["default_bindings"]]
    _require(len(codes) == len(set(codes)) == EXPECTED_TOTALS["permissions"]
             and len(pairs) == len(set(pairs)) == EXPECTED_TOTALS["default_bindings"], "v2.5 counts or uniqueness differ.")
    for key in before.keys() - {"default_bindings"}:
        _require(data[key] == before[key], f"Unexpected v2.5 change: {key}")  # definitions, roles, delegation, gates
    _require(pairs[:len(old_pairs)] == old_pairs and pairs[len(old_pairs):] == [(TECHNICAL, DELEGATE_CLEARANCE_CODE)],
             "v2.5 may add exactly the Technical Super Admin clearance delegation binding.")
    definition = next(p for p in data["permissions"] if p["permission_code"] == DELEGATE_CLEARANCE_CODE)
    _require((definition["service_code"], definition["scope"], definition["grant_protection"])
             == ("access_control", "GOV", "GOV"), "The clearance delegation definition differs.")
    _require(not any(code.startswith("access_control.delegate.") and code != DELEGATE_CLEARANCE_CODE for _, code in pairs),
             "Every other delegation authority must keep no default binding.")
    _require([role for role, code in pairs if code == DELEGATE_CLEARANCE_CODE] == [TECHNICAL],
             "The clearance delegation authority may be bound only to Technical Super Admin.")
    _require(not any(role == "Admin" and code.startswith("access_control.") for role, code in pairs),
             "School Admin governance expansion is prohibited.")
    blocked = {b["permission_code"] for b in data["blocked_permissions"]}
    _require(DELEGATE_CLEARANCE_CODE not in blocked and SIGNATURE_CODE not in blocked, "A v2.5 code is blocked.")
    signature = next(p for p in data["permissions"] if p["permission_code"] == SIGNATURE_CODE)
    _require(signature["grant_protection"] == "ORD", "The delegated code must stay ordinary.")
    _require(data["delegation"]["status"] == "OFF" and data["delegation"]["enabled_scopes"] == [],
             "The catalogue never enables delegation itself; the reviewed server policy does.")
    return Counter(role for role, _ in pairs)


@dataclass(frozen=True)
class ValidatedCatalogueV25:
    data: MappingProxyType
    counts: MappingProxyType
    base_digest: str
    digest: str


def validate_catalogue(*, delta_bytes=None, addendum_bytes=None):
    """Validate the unchanged v2.4 chain and the exact pinned v2.5 delta; return the effective v2.5."""
    try:
        base_result = v24.validate_catalogue()
    except v24.CatalogueV24ValidationError as exc:
        raise CatalogueV25ValidationError("The base v2.4 catalogue does not validate.") from exc
    _require(v24.ADDENDUM_SHA256 == BASE_ADDENDUM_SHA256 and base_result.digest == BASE_EFFECTIVE_DIGEST,
             "The v2.4 base differs from the reviewed base.")
    addendum = _read(ADDENDUM) if addendum_bytes is None else addendum_bytes
    _require(sha256(addendum).hexdigest() == ADDENDUM_SHA256, "Pinned v2.5 addendum digest mismatch; revision review required.")
    raw = _read(DELTA) if delta_bytes is None else delta_bytes
    _require(sha256(raw).hexdigest() == DELTA_SHA256, "Pinned v2.5 delta digest mismatch; revision review required.")
    try:
        delta = v2._json(raw)
    except v2.CatalogueV2ValidationError as exc:
        raise CatalogueV25ValidationError("Invalid v2.5 delta JSON.") from exc
    _require(type(delta) is dict and set(delta) == {"schema_version", "base", "addendum", "result", "operations",
                                                     "independent_review"}, "v2.5 delta: invalid structure.")
    _require(delta["schema_version"] == DELTA_SCHEMA and delta["result"] == RESULT_VERSIONS
             and delta["base"] == {"manifest_version": BASE_MANIFEST_VERSION, "effective_digest": BASE_EFFECTIVE_DIGEST,
                                   "addendum_sha256": BASE_ADDENDUM_SHA256}
             and delta["addendum"] == {"path": ADDENDUM, "sha256": ADDENDUM_SHA256}, "v2.5 delta envelope differs.")
    _require(type(delta["independent_review"]) is dict and delta["independent_review"].get("status") == "OPEN",
             "The v2.5 delta cannot carry an independent review decision.")
    operations = delta["operations"]
    _require(operations == [{"op": "add_default_binding", "role_name": TECHNICAL, "permission_code": DELEGATE_CLEARANCE_CODE}],
             "v2.5 accepts exactly one Technical Super Admin clearance delegation binding.")
    before = v22._thaw(base_result.data)
    try:
        data = v23._apply(before, operations)
    except v23.CatalogueV23ValidationError as exc:
        raise CatalogueV25ValidationError("A v2.5 operation precondition differs.") from exc
    counts = _check_guarantees(before, data)
    data.update(RESULT_VERSIONS)
    data["revision"] = {"base_manifest_version": BASE_MANIFEST_VERSION, "base_effective_digest": BASE_EFFECTIVE_DIGEST,
                        "addendum": dict(delta["addendum"]), "operations": [dict(op) for op in operations],
                        "previous_revision": dict(before["revision"])}
    return ValidatedCatalogueV25(v2._freeze(data), MappingProxyType(dict(counts)), base_result.digest,
                                 v21.effective_digest(data))


def require_independent_approval():
    """Refuse unless a completed independent sign-off (v2.1 to v2.5) is recorded for these pins."""
    record = INDEPENDENT_APPROVAL
    _require(type(record) is dict and set(record) == {"delta_sha256", "addendum_sha256", "sign_off"},
             "Catalogue v2.5 independent approval has not been recorded.")
    _require(record["delta_sha256"] == DELTA_SHA256 and record["addendum_sha256"] == ADDENDUM_SHA256,
             "The recorded approval does not cover the pinned v2.5 bytes.")
    path = record["sign_off"]
    _require(type(path) is str and path.startswith(SIGN_OFF_DIRECTORY) and path.endswith(".md")
             and ".." not in path and "\\" not in path, "The sign-off record path is invalid.")
    try:
        text = (SIGN_OFF_ROOT / path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise CatalogueV25ValidationError("The sign-off record is unavailable.") from exc
    lines = {line.strip() for line in text.splitlines()}
    _require(DELTA_SHA256 in text and ADDENDUM_SHA256 in text and all(d in lines for d in SIGN_OFF_DECISIONS),
             "The sign-off record does not approve v2.1 to v2.5 for these pins.")
    return record


def require_local_development_authorization():
    """Refuse unless the owner's LOCAL DEVELOPMENT authorization is recorded for exactly these pins."""
    record = OWNER_LOCAL_AUTHORIZATION
    _require(type(record) is dict and set(record) == {"delta_sha256", "addendum_sha256", "record"},
             "The owner's local-development authorization is not recorded.")
    _require(record["delta_sha256"] == DELTA_SHA256 and record["addendum_sha256"] == ADDENDUM_SHA256,
             "The owner's authorization does not cover the pinned v2.5 bytes.")
    path = record["record"]
    _require(type(path) is str and path.startswith(SIGN_OFF_DIRECTORY) and path.endswith(".md")
             and ".." not in path and "\\" not in path, "The authorization record path is invalid.")
    try:
        text = (SIGN_OFF_ROOT / path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise CatalogueV25ValidationError("The authorization record is unavailable.") from exc
    lines = {line.strip() for line in text.splitlines()}
    _require(DELTA_SHA256 in text and ADDENDUM_SHA256 in text and all(line in lines for line in OWNER_LOCAL_LINES),
             "The authorization record does not cover these pins for local development.")
    _require(not any(decision in lines for decision in SIGN_OFF_DECISIONS),
             "An owner authorization record cannot carry independent review decisions.")
    try:
        v24.require_local_development_authorization()  # the chain it extends must be locally authorized too
    except v24.CatalogueV24ValidationError as exc:
        raise CatalogueV25ValidationError("The v2.4 base is not locally authorized.") from exc
    return record
