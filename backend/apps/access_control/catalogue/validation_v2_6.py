"""Permission Catalogue v2.6 overlay validation (MT-03 per-code delegation of ordinary self-service codes), stdlib only.

Chain: the unchanged validation_v2_5.validate_catalogue() runs first and must produce the reviewed v2.5 digest.
The v2.6 candidate delta and addendum (review_only/access_control_v2_6, candidate 1) must match their pinned
SHA-256 bytes. Exactly ONE operation is accepted: the Technical Super Admin default binding of the existing
access_control.delegate.academic definition. Every other guarantee of the previous revisions is re-checked on the
result. No Django setup, ORM or database. Validation alone confers no authority.

DELEGATION_POLICY is the reviewed server policy the addendum documents: explicit codes in the academic and clearance
services, explicit predefined roles per code (code_role_names only narrows), no wildcard, no governance code, no
reserved or appointment role, no code whose runtime authorization also requires the School Admin role.
config.review_local_settings sets exactly this value behind its own process-only marker; the launcher readiness
check compares the running settings against it.

INDEPENDENT_APPROVAL stays None until a separately authorized change records an independent reviewer's completed
sign-off. OWNER_LOCAL_AUTHORIZATION records the project owner's approval of the consolidated v2.6 scope for LOCAL
DEVELOPMENT only (3 December 2026); it never satisfies require_independent_approval().
"""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from types import MappingProxyType

from . import validation_v2 as v2
from . import validation_v2_1 as v21
from . import validation_v2_2 as v22
from . import validation_v2_3 as v23
from . import validation_v2_5 as v25

ROOT = v2.ROOT
DELTA = "review_only/access_control_v2_6/v2_6_delta.json"
ADDENDUM = "review_only/access_control_v2_6/ADDENDUM_PROPOSED.md"
# Candidate pins (code constants; never read from the files they protect).
DELTA_SHA256 = "77a36dd62ef0c581e3202189a47d8ebfd5752897b053dbd57002cb28adcd835a"
ADDENDUM_SHA256 = "921b044d3452db61b6aab2123e4e656eea36ed24360d9229ee7bc58f719ba5e0"
BASE_MANIFEST_VERSION = "catalogue-v2.5"
BASE_EFFECTIVE_DIGEST = "8b34f74e8c4798438e2952ec9e58d01624907e04eefafc51131dc8da322d4f82"
BASE_ADDENDUM_SHA256 = "0c0e015cdd286fba64ecf21c4f8b36a9d3c2323274a52cd32df295f7b3ebb982"
DELTA_SCHEMA = "catalogue-delta-v2.6"
RESULT_VERSIONS = {"schema_version": "static-catalogue-v2.6", "manifest_version": "catalogue-v2.6",
                   "source_revision": "v2.6-candidate-1"}
DELEGATE_ACADEMIC_CODE = "access_control.delegate.academic"
DELEGATE_CLEARANCE_CODE = v25.DELEGATE_CLEARANCE_CODE
SIGNATURE_CODE = v25.SIGNATURE_CODE
TECHNICAL = "Technical Super Admin"
STUDENT, INSTRUCTOR = "Student", "Instructor"
EXPECTED_TOTALS = {"permissions": 99, "default_bindings": 112}

# The reviewed server policy. Never read from request data. Each code lists the predefined roles eligible for it;
# active custom roles may also hold every listed code (custom_roles.custom_role_may_hold).
CODE_ROLES = MappingProxyType({
    "clearance": MappingProxyType({
        SIGNATURE_CODE: (STUDENT, INSTRUCTOR),
        "clearance.assignments.self.read": (INSTRUCTOR,),
        "clearance.requests.assigned.read": (INSTRUCTOR,),
    }),
    "academic": MappingProxyType({
        "academic.catalogue.read": (STUDENT, INSTRUCTOR),
        "academic.profile.self.read": (STUDENT,),
        "academic.semester_onboarding.self.submit": (STUDENT,),
    }),
})
SERVICE_ROLES = MappingProxyType({"clearance": (STUDENT, INSTRUCTOR), "academic": (STUDENT, INSTRUCTOR)})
# Ordinary codes deliberately NOT delegable: runtime authorization also requires the reserved School Admin role.
ADMIN_STRUCTURAL_EXCLUSIONS = frozenset((
    "academic.courses.manage", "academic.sections.manage", "academic.periods.manage",
    "academic.enrollment_verifications.record", "academic.historical_participation.correct",
    "clearance.subjects.manage", "clearance.teaching_assignments.manage", "finance.fee_schedule.manage",
))
PROHIBITED_ROLES = frozenset(("Admin", TECHNICAL, "Treasurer", "SSG Advisor"))

INDEPENDENT_APPROVAL = None
OWNER_LOCAL_AUTHORIZATION = {
    "delta_sha256": "77a36dd62ef0c581e3202189a47d8ebfd5752897b053dbd57002cb28adcd835a",
    "addendum_sha256": "921b044d3452db61b6aab2123e4e656eea36ed24360d9229ee7bc58f719ba5e0",
    "record": "docs/security/MT03_V2_6_Owner_Local_Development_Authorization_2026-12-03.md",
}
SIGN_OFF_ROOT = ROOT
SIGN_OFF_DIRECTORY = "docs/security/"
SIGN_OFF_DECISIONS = v25.SIGN_OFF_DECISIONS + ("v2.6 decision: APPROVED",)
OWNER_LOCAL_LINES = ("Owner local-development authorization: catalogue v2.6",
                     "Scope: local development only", "Independent approval: OPEN")


class CatalogueV26ValidationError(ValueError):
    """No data is substituted or repaired after a validation failure."""


def _require(condition, message):
    if not condition:
        raise CatalogueV26ValidationError(message)


def _read(relative):
    try:
        return (ROOT / relative).read_bytes()
    except OSError as exc:
        raise CatalogueV26ValidationError("A pinned v2.6 file is unavailable.") from exc


def policy_as_settings():
    """The reviewed policy in the plain form Django settings use (delegation.approved_scope input)."""
    policy = {}
    for service, codes in CODE_ROLES.items():
        roles = list(SERVICE_ROLES[service])
        narrowed = {code: list(names) for code, names in codes.items() if list(names) != roles}
        policy[service] = {"authority_permission": f"access_control.delegate.{service}",
                           "permission_codes": list(codes), "role_names": roles,
                           **({"code_role_names": narrowed} if narrowed else {})}
    return policy


def delegable_roles(code):
    """The predefined roles the reviewed policy names for ``code`` (empty when not delegable)."""
    for codes in CODE_ROLES.values():
        if code in codes:
            return frozenset(codes[code])
    return frozenset()


def _check_policy(data):
    """The reviewed policy against the effective catalogue: explicit ordinary codes only, no prohibited role."""
    definitions = {p["permission_code"]: p for p in data["permissions"]}
    blocked = {b["permission_code"] for b in data["blocked_permissions"]}
    defaults = {}
    for b in data["default_bindings"]:
        defaults.setdefault(b["permission_code"], set()).add(b["role_name"])
    for service, codes in CODE_ROLES.items():
        _require(f"access_control.delegate.{service}" in definitions, f"No delegation authority for {service}.")
        _require(set(SERVICE_ROLES[service]) == {r for names in codes.values() for r in names},
                 f"The {service} service roles must be exactly the union of its per-code roles.")
        for code, roles in codes.items():
            definition = definitions.get(code)
            _require(definition is not None and definition["service_code"] == service
                     and definition["grant_protection"] == "ORD" and code not in blocked
                     and code not in ADMIN_STRUCTURAL_EXCLUSIONS, f"{code} is not a delegable ordinary code.")
            _require(roles and len(set(roles)) == len(roles) and not set(roles) & PROHIBITED_ROLES
                     and set(roles) <= {STUDENT, INSTRUCTOR}, f"{code} names a prohibited role.")
            _require(defaults.get(code, set()) & {STUDENT, INSTRUCTOR},
                     f"{code} is not a base-role code (custom-role boundary).")


def _check_guarantees(before, data):
    codes = [p["permission_code"] for p in data["permissions"]]
    pairs = [(b["role_name"], b["permission_code"]) for b in data["default_bindings"]]
    old_pairs = [(b["role_name"], b["permission_code"]) for b in before["default_bindings"]]
    _require(len(codes) == len(set(codes)) == EXPECTED_TOTALS["permissions"]
             and len(pairs) == len(set(pairs)) == EXPECTED_TOTALS["default_bindings"], "v2.6 counts or uniqueness differ.")
    for key in before.keys() - {"default_bindings"}:
        _require(data[key] == before[key], f"Unexpected v2.6 change: {key}")  # definitions, roles, delegation, gates
    _require(pairs[:len(old_pairs)] == old_pairs and pairs[len(old_pairs):] == [(TECHNICAL, DELEGATE_ACADEMIC_CODE)],
             "v2.6 may add exactly the Technical Super Admin academic delegation binding.")
    definition = next(p for p in data["permissions"] if p["permission_code"] == DELEGATE_ACADEMIC_CODE)
    _require((definition["service_code"], definition["scope"], definition["grant_protection"])
             == ("access_control", "GOV", "GOV"), "The academic delegation definition differs.")
    allowed = {DELEGATE_ACADEMIC_CODE, DELEGATE_CLEARANCE_CODE}
    _require(not any(code.startswith("access_control.delegate.") and code not in allowed for _, code in pairs),
             "Every other delegation authority must keep no default binding.")
    for code in allowed:
        _require([role for role, c in pairs if c == code] == [TECHNICAL],
                 "A delegation authority may be bound only to Technical Super Admin.")
    _require(not any(role == "Admin" and code.startswith("access_control.") for role, code in pairs),
             "School Admin governance expansion is prohibited.")
    _require(data["delegation"]["status"] == "OFF" and data["delegation"]["enabled_scopes"] == []
             and data["delegation"]["wildcards_allowed"] is False,
             "The catalogue never enables delegation itself; the reviewed server policy does.")
    _check_policy(data)
    return Counter(role for role, _ in pairs)


@dataclass(frozen=True)
class ValidatedCatalogueV26:
    data: MappingProxyType
    counts: MappingProxyType
    base_digest: str
    digest: str


def validate_catalogue(*, delta_bytes=None, addendum_bytes=None):
    """Validate the unchanged v2.5 chain and the exact pinned v2.6 delta; return the effective v2.6."""
    try:
        base_result = v25.validate_catalogue()
    except v25.CatalogueV25ValidationError as exc:
        raise CatalogueV26ValidationError("The base v2.5 catalogue does not validate.") from exc
    _require(v25.ADDENDUM_SHA256 == BASE_ADDENDUM_SHA256 and base_result.digest == BASE_EFFECTIVE_DIGEST,
             "The v2.5 base differs from the reviewed base.")
    addendum = _read(ADDENDUM) if addendum_bytes is None else addendum_bytes
    _require(sha256(addendum).hexdigest() == ADDENDUM_SHA256, "Pinned v2.6 addendum digest mismatch; revision review required.")
    raw = _read(DELTA) if delta_bytes is None else delta_bytes
    _require(sha256(raw).hexdigest() == DELTA_SHA256, "Pinned v2.6 delta digest mismatch; revision review required.")
    try:
        delta = v2._json(raw)
    except v2.CatalogueV2ValidationError as exc:
        raise CatalogueV26ValidationError("Invalid v2.6 delta JSON.") from exc
    _require(type(delta) is dict and set(delta) == {"schema_version", "base", "addendum", "result", "operations",
                                                     "independent_review"}, "v2.6 delta: invalid structure.")
    _require(delta["schema_version"] == DELTA_SCHEMA and delta["result"] == RESULT_VERSIONS
             and delta["base"] == {"manifest_version": BASE_MANIFEST_VERSION, "effective_digest": BASE_EFFECTIVE_DIGEST,
                                   "addendum_sha256": BASE_ADDENDUM_SHA256}
             and delta["addendum"] == {"path": ADDENDUM, "sha256": ADDENDUM_SHA256}, "v2.6 delta envelope differs.")
    _require(type(delta["independent_review"]) is dict and delta["independent_review"].get("status") == "OPEN",
             "The v2.6 delta cannot carry an independent review decision.")
    operations = delta["operations"]
    _require(operations == [{"op": "add_default_binding", "role_name": TECHNICAL, "permission_code": DELEGATE_ACADEMIC_CODE}],
             "v2.6 accepts exactly one Technical Super Admin academic delegation binding.")
    before = v22._thaw(base_result.data)
    try:
        data = v23._apply(before, operations)
    except v23.CatalogueV23ValidationError as exc:
        raise CatalogueV26ValidationError("A v2.6 operation precondition differs.") from exc
    counts = _check_guarantees(before, data)
    data.update(RESULT_VERSIONS)
    data["revision"] = {"base_manifest_version": BASE_MANIFEST_VERSION, "base_effective_digest": BASE_EFFECTIVE_DIGEST,
                        "addendum": dict(delta["addendum"]), "operations": [dict(op) for op in operations],
                        "previous_revision": dict(before["revision"])}
    return ValidatedCatalogueV26(v2._freeze(data), MappingProxyType(dict(counts)), base_result.digest,
                                 v21.effective_digest(data))


def _record_text(path, error):
    _require(type(path) is str and path.startswith(SIGN_OFF_DIRECTORY) and path.endswith(".md")
             and ".." not in path and "\\" not in path, error)
    try:
        return (SIGN_OFF_ROOT / path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise CatalogueV26ValidationError("The record is unavailable.") from exc


def require_independent_approval():
    """Refuse unless a completed independent sign-off (v2.1 to v2.6) is recorded for these pins."""
    record = INDEPENDENT_APPROVAL
    _require(type(record) is dict and set(record) == {"delta_sha256", "addendum_sha256", "sign_off"},
             "Catalogue v2.6 independent approval has not been recorded.")
    _require(record["delta_sha256"] == DELTA_SHA256 and record["addendum_sha256"] == ADDENDUM_SHA256,
             "The recorded approval does not cover the pinned v2.6 bytes.")
    text = _record_text(record["sign_off"], "The sign-off record path is invalid.")
    lines = {line.strip() for line in text.splitlines()}
    _require(DELTA_SHA256 in text and ADDENDUM_SHA256 in text and all(d in lines for d in SIGN_OFF_DECISIONS),
             "The sign-off record does not approve v2.1 to v2.6 for these pins.")
    return record


def require_local_development_authorization(record=None):
    """Refuse unless the owner's LOCAL DEVELOPMENT authorization is recorded for exactly these pins."""
    record = OWNER_LOCAL_AUTHORIZATION if record is None else record
    _require(type(record) is dict and set(record) == {"delta_sha256", "addendum_sha256", "record"},
             "The owner's v2.6 local-development authorization is not recorded.")
    _require(record["delta_sha256"] == DELTA_SHA256 and record["addendum_sha256"] == ADDENDUM_SHA256,
             "The owner's authorization does not cover the pinned v2.6 bytes.")
    text = _record_text(record["record"], "The authorization record path is invalid.")
    lines = {line.strip() for line in text.splitlines()}
    _require(DELTA_SHA256 in text and ADDENDUM_SHA256 in text and all(line in lines for line in OWNER_LOCAL_LINES),
             "The authorization record does not cover these pins for local development.")
    _require(not any(decision in lines for decision in SIGN_OFF_DECISIONS),
             "An owner authorization record cannot carry independent review decisions.")
    try:
        v25.require_local_development_authorization()  # the chain it extends must be locally authorized too
    except v25.CatalogueV25ValidationError as exc:
        raise CatalogueV26ValidationError("The v2.5 base is not locally authorized.") from exc
    return record
