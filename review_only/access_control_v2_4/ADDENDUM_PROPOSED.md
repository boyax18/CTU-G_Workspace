# Access Control Management v2.4 candidate addendum (MT-03)

2 December 2026. **PROPOSED; independent review OPEN; provisioning on `ctug_workspace` NOT AUTHORIZED.**
This is review evidence, not a protected catalogue pin or an institutional approval. The v2.0 to v2.3
manifests, source pins and validators remain authoritative and unchanged.

Base: `catalogue-v2.3`, effective digest
`32df12b862697a665e4f4083dffec1a529ea0821ede2940eb5f75e0600caa6e2`;
v2.3 addendum SHA-256 `e9c3d4f094a465cf946c7ab89167b84a367a9d122957c71a7f130914a315e552`.
The candidate keeps the delta envelope (`base`, `addendum`, `result`, `operations`, `independent_review`) and
uses only the existing `add_permission` and `add_default_binding` operation types.

| Candidate operation | Authorization interpretation |
| --- | --- |
| Add `access_control.roles.custom.manage` | Create, edit, activate or deactivate **custom ordinary roles**, and assign or revoke them for eligible other accounts. Never a system role (Student, Instructor, Treasurer, Admin, Technical Super Admin, SSG Advisor), never a reserved administrator or governance name, never the actor's own roles. A new role receives no permission. |
| Bind it to Technical Super Admin | Exercised only through the composite Technical Super Admin profile (`has_technical_authority`: active Admin and Technical Super Admin roles plus the exact effective permission; account Deny wins). School Admin receives no `access_control` default. |

Owner decisions recorded with this candidate (2 December 2026):

1. **Authority.** Custom roles use this new governance code rather than widening
   `access_control.role_permissions.manage` or `access_control.role_assignments.ordinary.manage` (whose
   definition covers Treasurer and SSG Advisor only).
2. **Assignment evidence.** Custom roles are assigned by the Technical Super Admin with a fixed audit reason
   code, an append-only audit receipt and session revocation. D-100 appointment evidence stays required for
   Treasurer and SSG Advisor only.
3. **Permission boundary.** A custom role may receive only ordinary (`ORD`) permissions that the effective
   catalogue binds by default to a base role (Student or Instructor), still inside the reviewed per-service
   delegation scope, the protected writer and Explicit Deny. Governance codes, Admin-only school operations
   and Treasurer or SSG Advisor finance codes are excluded, so a custom role cannot reproduce protected or
   appointment-gated privileges. Active custom roles become eligible delegation targets only through one
   reviewed policy switch (`ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED`, default off).
4. **Reasons.** Changes record the existing fixed audit reason codes; no free text is stored.

Guarantees checked by the validator: exactly one added `GOV` permission in the `access_control` service and
exactly one added default binding (Technical Super Admin); every other definition, binding, role, service,
blocker and gate is unchanged; no Admin `access_control` default; no `access_control.delegate.*` default.
