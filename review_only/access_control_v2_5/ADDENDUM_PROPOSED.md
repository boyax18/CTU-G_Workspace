# Access Control Management v2.5 candidate addendum (MT-03 delegation, candidate 2)

3 December 2026. **PROPOSED; owner local-development authorization recorded separately; independent review
OPEN; provisioning on `ctug_workspace` NOT performed (it needs the owner's separate instruction and a maintenance
window).** This is review evidence, not a protected catalogue pin or an institutional approval. The v2.0 to v2.4
manifests, source pins and validators remain authoritative and unchanged.

Candidate 2 replaces candidate 1. The owner decided (3 December 2026) that delegation is for **custom roles only**:
the predefined Student and Instructor role bindings must not become modifiable, so the reviewed policy names no
predefined role.

Base: `catalogue-v2.4`, effective digest
`a0e54f066a3180c21a00759dbc5d23f959a26cd272ee03a911ddd173d05db177`;
v2.4 addendum SHA-256 `2d1b4fa2775a4922a49c29703ec7d6dd3ff651a189632cfb4888c8ef62b1f75b`.
The candidate keeps the delta envelope (`base`, `addendum`, `result`, `operations`, `independent_review`) and uses
only the existing `add_default_binding` operation type.

| Candidate operation | Authorization interpretation |
| --- | --- |
| Bind the existing `access_control.delegate.clearance` (catalogue v2.0, `GOV`, readiness F, unchanged definition) to Technical Super Admin | The delegation authority for the **clearance** service only. Exercised only through the composite Technical Super Admin profile (active Admin and Technical Super Admin roles plus the exact effective permission; an account Deny wins), and only inside the reviewed per-service policy below. It grants no permission by itself. |

**Reviewed delegation policy** (server configuration, `ACCESS_CONTROL_DELEGATION_POLICY`; loopback local profile
only, behind its own process-only marker):

```python
{"clearance": {"authority_permission": "access_control.delegate.clearance",
               "permission_codes": ["clearance.signatures.self.manage"],
               "role_names": []}}
```

with `ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED = True`. The empty `role_names` list means that no predefined
role and no account is a delegation target:

- the Technical Super Admin may grant or revoke `clearance.signatures.self.manage` only on **active custom roles**,
  which may hold it because the catalogue default-binds it to a base role (owner decision 3, 2 December 2026);
- the predefined Student, Instructor, Treasurer, SSG Advisor, Admin and Technical Super Admin bindings cannot be
  changed through delegation;
- Allow and Deny account overrides of this code are refused through delegation; an existing Explicit Deny still
  wins at evaluation;
- every other code and service stays refused.

The catalogue definition calls this code a reserved delegation whose broad mixed signatory and Student scope is not
representable; this candidate therefore delegates exactly one ordinary code to custom roles only, which is
representable and reviewable.

Owner decisions this candidate relies on: MT-03 decisions 1–4 (2 December 2026), the 3 December 2026 request for
functional Access Control Management with Technical Super Admin able to grant Signature Management to a custom role
through the established HDAC rules, and the 3 December 2026 decision to restrict that delegation to custom roles.

Guarantees a v2.5 validator must check before any provisioning:

- exactly one added default binding (Technical Super Admin, `access_control.delegate.clearance`) and no added,
  removed or altered permission definition, role, service, blocker, gate or catalogue delegation setting;
- every other `access_control.delegate.*` code keeps no default binding; School Admin receives no `access_control`
  default;
- the base, addendum and delta bytes match their pins, and the v2.0 to v2.4 chain validates unchanged first.
