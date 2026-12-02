"""Permission Catalogue v2.4 overlay validation (MT-03 custom roles), standard library only.

Chain: the unchanged validation_v2_3.validate_catalogue() runs first and must produce the reviewed v2.3
digest. The v2.4 candidate delta and addendum (review_only/access_control_v2_4) must match their pinned
SHA-256 bytes. Exactly two operations are accepted (one added access_control GOV permission and its single
Technical Super Admin default binding); every other guarantee of the previous revisions is re-checked on the
result. No Django setup, ORM or database. Validation alone confers no authority.

INDEPENDENT_APPROVAL stays None until a separately authorized change records an independent reviewer's
completed sign-off for exactly these pins; require_independent_approval() refuses until then and production
release always requires it. OWNER_LOCAL_AUTHORIZATION records the project owner's authorization of LOCAL
DEVELOPMENT use only (2 December 2026); it never satisfies require_independent_approval().
"""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from types import MappingProxyType

from . import validation_v2 as v2
from . import validation_v2_1 as v21
from . import validation_v2_2 as v22
from . import validation_v2_3 as v23

ROOT = v2.ROOT
DELTA = "review_only/access_control_v2_4/v2_4_delta.json"
ADDENDUM = "review_only/access_control_v2_4/ADDENDUM_PROPOSED.md"
# Candidate pins (code constants; never read from the files they protect).
DELTA_SHA256 = "e11523dc997f8dc11def59851e205cfa028ff4943c043f2b306ddedbb7d24856"
ADDENDUM_SHA256 = "2d1b4fa2775a4922a49c29703ec7d6dd3ff651a189632cfb4888c8ef62b1f75b"
BASE_MANIFEST_VERSION = "catalogue-v2.3"
BASE_EFFECTIVE_DIGEST = "32df12b862697a665e4f4083dffec1a529ea0821ede2940eb5f75e0600caa6e2"
BASE_ADDENDUM_SHA256 = "e9c3d4f094a465cf946c7ab89167b84a367a9d122957c71a7f130914a315e552"
DELTA_SCHEMA = "catalogue-delta-v2.4"
RESULT_VERSIONS = {"schema_version": "static-catalogue-v2.4", "manifest_version": "catalogue-v2.4",
                   "source_revision": "v2.4-candidate-1"}
CUSTOM_ROLES_CODE = "access_control.roles.custom.manage"
TECHNICAL = "Technical Super Admin"
EXPECTED_TOTALS = {"permissions": 99, "default_bindings": 110}
INDEPENDENT_APPROVAL = None
SIGN_OFF_ROOT = ROOT
SIGN_OFF_DIRECTORY = "docs/security/"
SIGN_OFF_DECISIONS = ("v2.1 decision: APPROVED", "v2.2 decision: APPROVED", "v2.3 decision: APPROVED",
                      "v2.4 decision: APPROVED")
OWNER_LOCAL_AUTHORIZATION = {
    "delta_sha256": "e11523dc997f8dc11def59851e205cfa028ff4943c043f2b306ddedbb7d24856",
    "addendum_sha256": "2d1b4fa2775a4922a49c29703ec7d6dd3ff651a189632cfb4888c8ef62b1f75b",
    "record": "docs/security/MT03_MT04_Owner_Local_Development_Authorization_2026-12-02.md",
}
OWNER_LOCAL_LINES = ("Owner local-development authorization: catalogue v2.4",
                     "Scope: local development only", "Independent approval: OPEN")


class CatalogueV24ValidationError(ValueError):
    """No data is substituted or repaired after a validation failure."""


def _require(condition, message):
    if not condition:
        raise CatalogueV24ValidationError(message)


def _read(relative):
    try:
        return (ROOT / relative).read_bytes()
    except OSError as exc:
        raise CatalogueV24ValidationError("A pinned v2.4 file is unavailable.") from exc


def _check_guarantees(before, data):
    codes = [p["permission_code"] for p in data["permissions"]]
    pairs = [(b["role_name"], b["permission_code"]) for b in data["default_bindings"]]
    old_codes = {p["permission_code"] for p in before["permissions"]}
    old_pairs = [(b["role_name"], b["permission_code"]) for b in before["default_bindings"]]
    _require(len(codes) == len(set(codes)) == EXPECTED_TOTALS["permissions"]
             and len(pairs) == len(set(pairs)) == EXPECTED_TOTALS["default_bindings"], "v2.4 counts or uniqueness differ.")
    for key in before.keys() - {"permissions", "default_bindings"}:
        _require(data[key] == before[key], f"Unexpected v2.4 change: {key}")
    added = [p for p in data["permissions"] if p["permission_code"] not in old_codes]
    _require(len(added) == 1 and added[0]["permission_code"] == CUSTOM_ROLES_CODE
             and (added[0]["service_code"], added[0]["scope"], added[0]["grant_protection"], added[0]["readiness"],
                  added[0]["origin"]) == ("access_control", "GOV", "GOV", "P", "ADD"),
             "v2.4 may add exactly the custom-role governance permission.")
    _require([p for p in data["permissions"] if p["permission_code"] in old_codes] == before["permissions"],
             "Existing v2.3 definitions must be unchanged.")
    _require(pairs[:len(old_pairs)] == old_pairs and pairs[len(old_pairs):] == [(TECHNICAL, CUSTOM_ROLES_CODE)],
             "v2.4 may add exactly one Technical Super Admin default binding.")
    _require(not any(role == "Admin" and code.startswith("access_control.") for role, code in pairs),
             "School Admin governance expansion is prohibited.")
    _require(not any(code.startswith("access_control.delegate.") for _, code in pairs), "Delegation authority cannot have defaults.")
    blocked = {b["permission_code"] for b in data["blocked_permissions"]}
    _require(CUSTOM_ROLES_CODE not in blocked, "The new code is blocked.")
    return Counter(role for role, _ in pairs)


@dataclass(frozen=True)
class ValidatedCatalogueV24:
    data: MappingProxyType
    counts: MappingProxyType
    base_digest: str
    digest: str


def validate_catalogue(*, delta_bytes=None, addendum_bytes=None):
    """Validate the unchanged v2.3 chain and the exact pinned v2.4 delta; return the effective v2.4."""
    try:
        base_result = v23.validate_catalogue()
    except v23.CatalogueV23ValidationError as exc:
        raise CatalogueV24ValidationError("The base v2.3 catalogue does not validate.") from exc
    _require(v23.ADDENDUM_SHA256 == BASE_ADDENDUM_SHA256 and base_result.digest == BASE_EFFECTIVE_DIGEST,
             "The v2.3 base differs from the reviewed base.")
    addendum = _read(ADDENDUM) if addendum_bytes is None else addendum_bytes
    _require(sha256(addendum).hexdigest() == ADDENDUM_SHA256, "Pinned v2.4 addendum digest mismatch; revision review required.")
    raw = _read(DELTA) if delta_bytes is None else delta_bytes
    _require(sha256(raw).hexdigest() == DELTA_SHA256, "Pinned v2.4 delta digest mismatch; revision review required.")
    try:
        delta = v2._json(raw)
    except v2.CatalogueV2ValidationError as exc:
        raise CatalogueV24ValidationError("Invalid v2.4 delta JSON.") from exc
    _require(type(delta) is dict and set(delta) == {"schema_version", "base", "addendum", "result", "operations",
                                                     "independent_review"}, "v2.4 delta: invalid structure.")
    _require(delta["schema_version"] == DELTA_SCHEMA and delta["result"] == RESULT_VERSIONS
             and delta["base"] == {"manifest_version": BASE_MANIFEST_VERSION, "effective_digest": BASE_EFFECTIVE_DIGEST,
                                   "addendum_sha256": BASE_ADDENDUM_SHA256}
             and delta["addendum"] == {"path": ADDENDUM, "sha256": ADDENDUM_SHA256}, "v2.4 delta envelope differs.")
    operations = delta["operations"]
    _require(type(operations) is list and [op.get("op") if type(op) is dict else None for op in operations]
             == ["add_permission", "add_default_binding"], "v2.4 accepts exactly one added permission and one binding.")
    before = v22._thaw(base_result.data)
    try:
        data = v23._apply(before, operations)
    except v23.CatalogueV23ValidationError as exc:
        raise CatalogueV24ValidationError("A v2.4 operation precondition differs.") from exc
    counts = _check_guarantees(before, data)
    data.update(RESULT_VERSIONS)
    data["revision"] = {"base_manifest_version": BASE_MANIFEST_VERSION, "base_effective_digest": BASE_EFFECTIVE_DIGEST,
                        "addendum": dict(delta["addendum"]), "operations": [dict(op) for op in operations],
                        "previous_revision": dict(before["revision"])}
    return ValidatedCatalogueV24(v2._freeze(data), MappingProxyType(dict(counts)), base_result.digest,
                                 v21.effective_digest(data))


def require_independent_approval():
    """Refuse unless a completed independent sign-off (v2.1 to v2.4) is recorded for these pins."""
    record = INDEPENDENT_APPROVAL
    _require(type(record) is dict and set(record) == {"delta_sha256", "addendum_sha256", "sign_off"},
             "Catalogue v2.4 independent approval has not been recorded.")
    _require(record["delta_sha256"] == DELTA_SHA256 and record["addendum_sha256"] == ADDENDUM_SHA256,
             "The recorded approval does not cover the pinned v2.4 bytes.")
    path = record["sign_off"]
    _require(type(path) is str and path.startswith(SIGN_OFF_DIRECTORY) and path.endswith(".md")
             and ".." not in path and "\\" not in path, "The sign-off record path is invalid.")
    try:
        text = (SIGN_OFF_ROOT / path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise CatalogueV24ValidationError("The sign-off record is unavailable.") from exc
    lines = {line.strip() for line in text.splitlines()}
    _require(DELTA_SHA256 in text and ADDENDUM_SHA256 in text and all(d in lines for d in SIGN_OFF_DECISIONS),
             "The sign-off record does not approve v2.1 to v2.4 for these pins.")
    return record


def require_local_development_authorization():
    """Refuse unless the owner's LOCAL DEVELOPMENT authorization is recorded for exactly these pins."""
    record = OWNER_LOCAL_AUTHORIZATION
    _require(type(record) is dict and set(record) == {"delta_sha256", "addendum_sha256", "record"},
             "The owner's local-development authorization is not recorded.")
    _require(record["delta_sha256"] == DELTA_SHA256 and record["addendum_sha256"] == ADDENDUM_SHA256,
             "The owner's authorization does not cover the pinned v2.4 bytes.")
    path = record["record"]
    _require(type(path) is str and path.startswith(SIGN_OFF_DIRECTORY) and path.endswith(".md")
             and ".." not in path and "\\" not in path, "The authorization record path is invalid.")
    try:
        text = (SIGN_OFF_ROOT / path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise CatalogueV24ValidationError("The authorization record is unavailable.") from exc
    lines = {line.strip() for line in text.splitlines()}
    _require(DELTA_SHA256 in text and ADDENDUM_SHA256 in text and all(line in lines for line in OWNER_LOCAL_LINES),
             "The authorization record does not cover these pins for local development.")
    _require(not any(decision in lines for decision in SIGN_OFF_DECISIONS),
             "An owner authorization record cannot carry independent review decisions.")
    v23.require_local_development_authorization()  # the chain it extends must be locally authorized too
    return record
