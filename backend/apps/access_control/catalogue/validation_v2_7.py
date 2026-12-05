"""Permission Catalogue v2.7 overlay validation (MT-03 ordinary-permission management by classification), stdlib only.

Chain: the unchanged validation_v2_6.validate_catalogue() runs first and must produce the reviewed v2.6 digest.
The v2.7 candidate delta and addendum (review_only/access_control_v2_7, candidate 2) must match their pinned
SHA-256 bytes. Exactly these THREE operations are accepted, in order:

1. set_ordinary_management_model: adds the reviewed ``ordinary_management`` section (MODEL), marks per-service
   delegation as no longer required and allows ordinary changes on roles the actor holds;
2. reclassify_ordinary_permissions: the nine reviewed ordinary school account-management codes (RECLASSIFIED,
   service ``accounts``, readiness P, own/school scope, never blocked) change grant protection GOV -> ORD;
3. set_appointment_eligibility: the Treasurer and SSG Advisor eligibility text records the owner-approved
   appointment process (APPOINTMENT_ELIGIBILITY).

No other definition, binding, role, service, blocker, gate or ``delegation`` entry changes. No Django setup, ORM
or database. Validation alone confers no authority.

classify() is the single classification every ordinary-permission management check uses (delegation.py):
"governance" for GOV or any code in a root governance namespace (GOVERNANCE_NAMESPACES: access control,
authentication, authorization, security, governance, admin); "ordinary" only for a catalogue definition with grant
protection ORD, readiness P, no blocked entry, under the same service; "blocked" for every other definition;
"unclassified" for a code the catalogue does not define, a service mismatch or a catalogue that does not validate.
Only "ordinary" is ever manageable.

INDEPENDENT_APPROVAL stays None until a separately authorized change records an independent reviewer's completed
sign-off. OWNER_LOCAL_AUTHORIZATION records the project owner's authorization of the v2.7 policy for LOCAL
DEVELOPMENT only (4 December 2026); it never satisfies require_independent_approval().
"""

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from types import MappingProxyType
import re
import unicodedata

from . import validation_v2 as v2
from . import validation_v2_1 as v21
from . import validation_v2_2 as v22
from . import validation_v2_6 as v26

ROOT = v2.ROOT
DELTA = "review_only/access_control_v2_7/v2_7_delta.json"
ADDENDUM = "review_only/access_control_v2_7/ADDENDUM_PROPOSED.md"
# Candidate pins (code constants; never read from the files they protect).
DELTA_SHA256 = "a60d64e5a68b14e7d11c3c24082f004488d3ffd309a74d77843de96875d0f283"
ADDENDUM_SHA256 = "d2090f9bde01a96e7b8a6c4eca76741228f5ca1cf0c1c9879ad4f4f141755e44"
BASE_MANIFEST_VERSION = "catalogue-v2.6"
BASE_EFFECTIVE_DIGEST = "49f167b79518d32d644670309517df6551f6f7df47b4d8eb3f2ae120b159a91c"
BASE_ADDENDUM_SHA256 = "921b044d3452db61b6aab2123e4e656eea36ed24360d9229ee7bc58f719ba5e0"
DELTA_SCHEMA = "catalogue-delta-v2.7"
RESULT_VERSIONS = {"schema_version": "static-catalogue-v2.7", "manifest_version": "catalogue-v2.7",
                   "source_revision": "v2.7-candidate-2"}
TECHNICAL = "Technical Super Admin"
ROLE_PERMISSION_MANAGE = "access_control.role_permissions.manage"
ACCOUNT_PERMISSION_MANAGE = "access_control.account_permissions.manage"
ORDINARY_ASSIGNMENT_CODE = "access_control.role_assignments.ordinary.manage"
APPOINTMENT_DECISION_ACTION = "account.appointment.decide"
# Root governance namespaces: a code here is governance whatever its stored or catalogue data says (backstop).
# ``accounts`` is deliberately absent: its codes are classified one by one by the catalogue (operation 2).
GOVERNANCE_NAMESPACES = ("access_control", "admin", "auth", "authentication", "authorization", "governance",
                         "security")
# Ordinary school account-management codes (owner decision 4 Dec 2026, "Final Access Control Management
# Simplification"): self profile, registration review, school account status and school sign-in events. Root,
# governance-event, provisioning and recovery codes of ``accounts`` stay GOV.
RECLASSIFIED = (
    "accounts.authentication_events.school.read",
    "accounts.profile.self.read",
    "accounts.profile.self.update",
    "accounts.registration_requests.approve",
    "accounts.registration_requests.read",
    "accounts.registration_requests.reject",
    "accounts.school_accounts.activate",
    "accounts.school_accounts.read",
    "accounts.school_accounts.suspend",
)
RECLASSIFIABLE_SCOPES = frozenset({"OWN", "SCHOOL", "EVENT_SCHOOL"})
APPOINTMENT_ELIGIBILITY = {
    "Treasurer": "Eligible Student plus a Treasurer appointment: independently verified D-110 evidence, or (catalogue "
                 "v2.7, local development) an explicit Technical Super Admin appointment decision with confirmation, "
                 "fixed reason code and audit receipt; retain Student.",
    "SSG Advisor": "Eligible active Instructor plus a monitoring-responsibility appointment: independently verified "
                   "D-110 evidence, or (catalogue v2.7, local development) an explicit Technical Super Admin "
                   "appointment decision with confirmation, fixed reason code and audit receipt.",
}
APPOINTMENT = {
    "roles": {"Treasurer": "Student", "SSG Advisor": "Instructor"},
    "method": "technical_super_admin_decision",
    "authority": ORDINARY_ASSIGNMENT_CODE,
    "decision_action": APPOINTMENT_DECISION_ACTION,
    "confirmation_required": True,
    "fixed_reason_code_required": True,
    "self_appointment_allowed": False,
    "independent_evidence_accepted": True,
    "independent_verification_required": False,
    "validity": "until_revoked",
}
EXPECTED_TOTALS = {"permissions": 99, "default_bindings": 112}
EXPECTED_CLASSES = {"ordinary": 66, "governance": 30, "blocked": 3}
ORDINARY, GOVERNANCE, BLOCKED, UNCLASSIFIED = "ordinary", "governance", "blocked", "unclassified"

# The reviewed model, exactly as the delta must carry it (code constant; never read from the file it protects).
MODEL = MappingProxyType({
    "model": "ordinary_catalogue_classification",
    "authority": {"role_permissions": ROLE_PERMISSION_MANAGE, "account_overrides": ACCOUNT_PERMISSION_MANAGE},
    "ordinary": {"grant_protection": "ORD", "readiness": "P", "blocked": False, "governance_namespace": False,
                 "stored_service_must_match": True},
    "protected": ["GOV", "GOVERNANCE_NAMESPACE", "BLOCKED", "UNCLASSIFIED"],
    "governance_namespaces": list(GOVERNANCE_NAMESPACES),
    "framework_only_roles": [TECHNICAL],
    "own_role_restriction": False,
    "self_overrides_allowed": True,
    "framework_accounts_eligible": False,
    "appointment_evidence_roles": ["Treasurer", "SSG Advisor"],
    "appointment": APPOINTMENT,
    "explicit_deny_precedence": True,
    "fixed_reason_codes_required": True,
    "per_code_allowlist": False,
})
OPERATION = {"op": "set_ordinary_management_model", "per_service_delegation_required": False,
             "self_and_assigned_role_ordinary_mutations_allowed": True, "ordinary_management": dict(MODEL)}
RECLASSIFY_OPERATION = {"op": "reclassify_ordinary_permissions", "service_code": "accounts",
                        "grant_protection": {"from": "GOV", "to": "ORD"}, "permission_codes": list(RECLASSIFIED)}
ELIGIBILITY_OPERATION = {"op": "set_appointment_eligibility", "role_eligibility": dict(APPOINTMENT_ELIGIBILITY)}
OPERATIONS = [OPERATION, RECLASSIFY_OPERATION, ELIGIBILITY_OPERATION]

INDEPENDENT_APPROVAL = None
OWNER_LOCAL_AUTHORIZATION = {
    "delta_sha256": "a60d64e5a68b14e7d11c3c24082f004488d3ffd309a74d77843de96875d0f283",
    "addendum_sha256": "d2090f9bde01a96e7b8a6c4eca76741228f5ca1cf0c1c9879ad4f4f141755e44",
    "record": "docs/security/MT03_V2_7_Owner_Local_Development_Authorization_2026-12-04.md",
}
SIGN_OFF_ROOT = ROOT
SIGN_OFF_DIRECTORY = "docs/security/"
SIGN_OFF_DECISIONS = v26.SIGN_OFF_DECISIONS + ("v2.7 decision: APPROVED",)
OWNER_LOCAL_LINES = ("Owner local-development authorization: catalogue v2.7",
                     "Scope: local development only", "Independent approval: OPEN")


class CatalogueV27ValidationError(ValueError):
    """No data is substituted or repaired after a validation failure."""


def _require(condition, message):
    if not condition:
        raise CatalogueV27ValidationError(message)


def _read(relative):
    try:
        return (ROOT / relative).read_bytes()
    except OSError as exc:
        raise CatalogueV27ValidationError("A pinned v2.7 file is unavailable.") from exc


def policy_as_settings():
    """The reviewed server policy in the plain form Django settings use (ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY)."""
    return {"revision": RESULT_VERSIONS["manifest_version"], "model": MODEL["model"],
            "framework_only_roles": list(MODEL["framework_only_roles"])}


def _namespace(value):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKD", value).casefold())


def in_governance_namespace(*values):
    """Whether any of the given service, module or code-prefix values names a root governance namespace."""
    reserved = {_namespace(name) for name in GOVERNANCE_NAMESPACES}
    return any(type(value) is str and _namespace(value) in reserved for value in values)


def _reclassify(data, blocked):
    by_code = {p["permission_code"]: p for p in data["permissions"]}
    _require(len(RECLASSIFIED) == len(set(RECLASSIFIED)), "Duplicate v2.7 reclassification.")
    for code in RECLASSIFIED:
        p = by_code.get(code)
        _require(p is not None and p["service_code"] == "accounts" and code.split(".", 1)[0] == "accounts"
                 and not in_governance_namespace(p["service_code"], p["module_name"], code.split(".", 1)[0])
                 and p["grant_protection"] == "GOV" and p["readiness"] == "P"
                 and p["scope"] in RECLASSIFIABLE_SCOPES and code not in blocked,
                 f"v2.7 cannot reclassify {code}.")
        p["grant_protection"] = "ORD"


def _set_eligibility(data):
    entries = {e["role_name"]: e for e in data["role_eligibility"]}
    _require(set(APPOINTMENT_ELIGIBILITY) <= set(entries), "The v2.7 appointment roles differ from the catalogue.")
    for name, text in APPOINTMENT_ELIGIBILITY.items():
        entries[name]["requirement"] = text


def _check_guarantees(before, data):
    codes = [p["permission_code"] for p in data["permissions"]]
    pairs = [(b["role_name"], b["permission_code"]) for b in data["default_bindings"]]
    _require(len(codes) == len(set(codes)) == EXPECTED_TOTALS["permissions"]
             and len(pairs) == len(set(pairs)) == EXPECTED_TOTALS["default_bindings"], "v2.7 counts or uniqueness differ.")
    for key in before.keys() - {"composition", "permissions", "role_eligibility"}:
        _require(data[key] == before[key], f"Unexpected v2.7 change: {key}")
    _require(data["ordinary_management"] == dict(MODEL), "The v2.7 management model differs.")
    composition = deepcopy(data["composition"])
    composition["application_super_admin"]["per_service_delegation_required"] = True
    composition["authorization"]["self_and_assigned_role_ordinary_mutations_allowed"] = False
    _require(composition == before["composition"], "v2.7 changed composition beyond the reviewed flags.")
    # Only grant_protection of the reviewed codes changes; every other definition is byte-for-byte the v2.6 one.
    restored = deepcopy(data["permissions"])
    for p in restored:
        if p["permission_code"] in RECLASSIFIED:
            p["grant_protection"] = "GOV"
    _require(restored == before["permissions"], "v2.7 may change only the reviewed grant protections.")
    eligibility = deepcopy(data["role_eligibility"])
    original = {e["role_name"]: e["requirement"] for e in before["role_eligibility"]}
    for e in eligibility:
        if e["role_name"] in APPOINTMENT_ELIGIBILITY:
            e["requirement"] = original[e["role_name"]]
    _require(eligibility == before["role_eligibility"], "v2.7 may change only the appointment eligibility text.")
    for p in data["permissions"]:
        if p["grant_protection"] == "ORD":
            _require(not in_governance_namespace(p["service_code"], p["module_name"], p["permission_code"].split(".", 1)[0]),
                     "An ordinary definition lies in a root governance namespace.")
    governance_core = set(data["composition"]["application_super_admin"]["required_effective_permissions"])
    _require(not governance_core & set(RECLASSIFIED), "A Technical Super Admin core code cannot become ordinary.")
    roles = {role["role_name"] for role in data["roles"]}
    _require(set(MODEL["framework_only_roles"]) == {TECHNICAL} <= roles
             and set(MODEL["appointment_evidence_roles"]) == set(APPOINTMENT["roles"]) <= roles,
             "The v2.7 role names differ from the catalogue.")
    definitions = {p["permission_code"]: p for p in data["permissions"]}
    for code in (*MODEL["authority"].values(), APPOINTMENT["authority"]):
        definition = definitions.get(code)
        _require(definition is not None and definition["service_code"] == "access_control"
                 and definition["grant_protection"] == "GOV" and (TECHNICAL, code) in pairs,
                 "A v2.7 management authority is not a Technical Super Admin governance code.")
    _require(not any(role == "Admin" and code.startswith("access_control.") for role, code in pairs),
             "School Admin governance expansion is prohibited.")
    _require(data["delegation"]["status"] == "OFF" and data["delegation"]["wildcards_allowed"] is False,
             "The catalogue never enables per-service delegation itself.")
    _require(Counter(kind for _, kind in classes_of(data).values()) == EXPECTED_CLASSES,
             "The v2.7 classification counts differ from the reviewed counts.")
    return Counter(role for role, _ in pairs)


@dataclass(frozen=True)
class ValidatedCatalogueV27:
    data: MappingProxyType
    counts: MappingProxyType
    base_digest: str
    digest: str


def validate_catalogue(*, delta_bytes=None, addendum_bytes=None):
    """Validate the unchanged v2.6 chain and the exact pinned v2.7 delta; return the effective v2.7."""
    try:
        base_result = v26.validate_catalogue()
    except v26.CatalogueV26ValidationError as exc:
        raise CatalogueV27ValidationError("The base v2.6 catalogue does not validate.") from exc
    _require(v26.ADDENDUM_SHA256 == BASE_ADDENDUM_SHA256 and base_result.digest == BASE_EFFECTIVE_DIGEST,
             "The v2.6 base differs from the reviewed base.")
    addendum = _read(ADDENDUM) if addendum_bytes is None else addendum_bytes
    _require(sha256(addendum).hexdigest() == ADDENDUM_SHA256, "Pinned v2.7 addendum digest mismatch; revision review required.")
    raw = _read(DELTA) if delta_bytes is None else delta_bytes
    _require(sha256(raw).hexdigest() == DELTA_SHA256, "Pinned v2.7 delta digest mismatch; revision review required.")
    try:
        delta = v2._json(raw)
    except v2.CatalogueV2ValidationError as exc:
        raise CatalogueV27ValidationError("Invalid v2.7 delta JSON.") from exc
    _require(type(delta) is dict and set(delta) == {"schema_version", "base", "addendum", "result", "operations",
                                                     "independent_review"}, "v2.7 delta: invalid structure.")
    _require(delta["schema_version"] == DELTA_SCHEMA and delta["result"] == RESULT_VERSIONS
             and delta["base"] == {"manifest_version": BASE_MANIFEST_VERSION, "effective_digest": BASE_EFFECTIVE_DIGEST,
                                   "addendum_sha256": BASE_ADDENDUM_SHA256}
             and delta["addendum"] == {"path": ADDENDUM, "sha256": ADDENDUM_SHA256}, "v2.7 delta envelope differs.")
    _require(type(delta["independent_review"]) is dict and delta["independent_review"].get("status") == "OPEN",
             "The v2.7 delta cannot carry an independent review decision.")
    operations = delta["operations"]
    _require(operations == OPERATIONS, "v2.7 accepts exactly the three reviewed operations, in order.")
    before = v22._thaw(base_result.data)
    _require("ordinary_management" not in before
             and before["composition"]["application_super_admin"]["per_service_delegation_required"] is True
             and before["composition"]["authorization"]["self_and_assigned_role_ordinary_mutations_allowed"] is False,
             "A v2.7 operation precondition differs.")
    data = deepcopy(before)
    data["ordinary_management"] = deepcopy(OPERATION["ordinary_management"])
    data["composition"]["application_super_admin"]["per_service_delegation_required"] = False
    data["composition"]["authorization"]["self_and_assigned_role_ordinary_mutations_allowed"] = True
    _reclassify(data, {b["permission_code"] for b in before["blocked_permissions"]})
    _set_eligibility(data)
    counts = _check_guarantees(before, data)
    data.update(RESULT_VERSIONS)
    data["revision"] = {"base_manifest_version": BASE_MANIFEST_VERSION, "base_effective_digest": BASE_EFFECTIVE_DIGEST,
                        "addendum": dict(delta["addendum"]), "operations": [deepcopy(op) for op in operations],
                        "previous_revision": dict(before["revision"])}
    return ValidatedCatalogueV27(v2._freeze(data), MappingProxyType(dict(counts)), base_result.digest,
                                 v21.effective_digest(data))


def classes_of(data):
    """{permission code: (service code, class)} for every definition of a validated effective catalogue."""
    blocked = {b["permission_code"] for b in data["blocked_permissions"]}
    result = {}
    for p in data["permissions"]:
        if p["grant_protection"] == "GOV" or in_governance_namespace(
                p["service_code"], p["module_name"], p["permission_code"].split(".", 1)[0]):
            kind = GOVERNANCE
        elif p["grant_protection"] == "ORD" and p["readiness"] == "P" and p["permission_code"] not in blocked:
            kind = ORDINARY
        else:
            kind = BLOCKED
        result[p["permission_code"]] = (p["service_code"], kind)
    return MappingProxyType(result)


@lru_cache(maxsize=1)
def _classes():
    return classes_of(validate_catalogue().data)


def classify(permission_code, service_code):
    """"ordinary", "governance", "blocked" or "unclassified" (unknown code, other service, or no valid catalogue)."""
    try:
        classes = _classes()
    except Exception:  # an unvalidated catalogue classifies nothing (fail closed)
        return UNCLASSIFIED
    entry = classes.get(permission_code) if type(permission_code) is str else None
    if entry is None or type(service_code) is not str or entry[0] != service_code:
        return UNCLASSIFIED
    return entry[1]


def _record_text(path, error):
    _require(type(path) is str and path.startswith(SIGN_OFF_DIRECTORY) and path.endswith(".md")
             and ".." not in path and "\\" not in path, error)
    try:
        return (SIGN_OFF_ROOT / path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise CatalogueV27ValidationError("The record is unavailable.") from exc


def require_independent_approval():
    """Refuse unless a completed independent sign-off (v2.1 to v2.7) is recorded for these pins."""
    record = INDEPENDENT_APPROVAL
    _require(type(record) is dict and set(record) == {"delta_sha256", "addendum_sha256", "sign_off"},
             "Catalogue v2.7 independent approval has not been recorded.")
    _require(record["delta_sha256"] == DELTA_SHA256 and record["addendum_sha256"] == ADDENDUM_SHA256,
             "The recorded approval does not cover the pinned v2.7 bytes.")
    text = _record_text(record["sign_off"], "The sign-off record path is invalid.")
    lines = {line.strip() for line in text.splitlines()}
    _require(DELTA_SHA256 in text and ADDENDUM_SHA256 in text and all(d in lines for d in SIGN_OFF_DECISIONS),
             "The sign-off record does not approve v2.1 to v2.7 for these pins.")
    return record


def require_local_development_authorization(record=None):
    """Refuse unless the owner's LOCAL DEVELOPMENT authorization is recorded for exactly these pins."""
    record = OWNER_LOCAL_AUTHORIZATION if record is None else record
    _require(type(record) is dict and set(record) == {"delta_sha256", "addendum_sha256", "record"},
             "The owner's v2.7 local-development authorization is not recorded.")
    _require(record["delta_sha256"] == DELTA_SHA256 and record["addendum_sha256"] == ADDENDUM_SHA256,
             "The owner's authorization does not cover the pinned v2.7 bytes.")
    text = _record_text(record["record"], "The authorization record path is invalid.")
    lines = {line.strip() for line in text.splitlines()}
    _require(DELTA_SHA256 in text and ADDENDUM_SHA256 in text and all(line in lines for line in OWNER_LOCAL_LINES),
             "The authorization record does not cover these pins for local development.")
    _require(not any(decision in lines for decision in SIGN_OFF_DECISIONS),
             "An owner authorization record cannot carry independent review decisions.")
    try:
        v26.require_local_development_authorization()  # the chain it extends must be locally authorized too
    except v26.CatalogueV26ValidationError as exc:
        raise CatalogueV27ValidationError("The v2.6 base is not locally authorized.") from exc
    return record


_VERIFIED_RECORDS = set()  # only successful verifications are remembered; a failure is re-checked every time


def runtime_authorized():
    """Request-time check: the catalogue validates and the owner's v2.7 record covers these pins.

    The launcher's read-only readiness check performs the full uncached verification before it sets the marker;
    within one server process a verified record is remembered (records change only with a new commit and restart).
    """
    record = OWNER_LOCAL_AUTHORIZATION
    if type(record) is not dict or not all(type(v) is str for v in record.values()):
        return False
    key = tuple(sorted(record.items()))
    if key in _VERIFIED_RECORDS:
        return True
    try:
        require_local_development_authorization(dict(key))
        _classes()
    except Exception:  # noqa: BLE001 -- anything unverifiable is unauthorized (fail closed)
        return False
    _VERIFIED_RECORDS.add(key)
    return True
