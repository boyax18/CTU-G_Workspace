# Owner local-development authorization: Permission Catalogue v2.5 (MT-03 clearance delegation, custom roles only)

**Date:** 3 December 2026. **Authority:** the project owner, within project-level governance.
**Recorded by:** the implementing agent (Claude Opus 5.5), transcribing the owner's decisions of this date in the
MT-03/MT-04 final activation preparation session. The owner may countersign below.

**This is not an independent security approval.**

## Owner decisions (3 December 2026)

1. Prepare the proposed `access_control.delegate.clearance` permission for Technical Super Admin (catalogue v2.5
   candidate: one `add_default_binding` on top of v2.4).
2. Restrict delegation to `clearance.signatures.self.manage` for eligible **custom roles only**. The predefined
   Student and Instructor role bindings must not become modifiable; the reviewed policy therefore names no
   predefined role (`role_names: []`), which also refuses Allow and Deny account overrides of this code through
   delegation.
3. Preserve Explicit Deny, protected permissions, D-100, fixed audit reason codes, active role context and the
   mandatory independent reviews.
4. Update the framework superuser governance allowlist only for this explicitly authorized, validated addition.
5. Record this local-development authorization for the final v2.5 pins.

## Scope

- Local development and disposable isolated test databases only. Production release still requires independent
  HDAC approval (`validation_v2_5.require_independent_approval()`), which stays OPEN.
- **Provisioning on `ctug_workspace` is NOT authorized by this record.** Running
  `provision_access_control_v2_5_delegation_local_dev` against `ctug_workspace` needs the owner's separate, explicit
  instruction and a coordinated maintenance window.

## Runtime record

`validation_v2_5.require_local_development_authorization()` reads this file. The local-only
`provision_access_control_v2_5_delegation_local_dev` command, the framework superuser allowlist check and the
launcher readiness check accept it; it never satisfies `require_independent_approval()`.

Owner local-development authorization: catalogue v2.5
Scope: local development only
Independent approval: OPEN

| Pinned artifact | SHA-256 |
| --- | --- |
| `review_only/access_control_v2_5/v2_5_delta.json` | `a0a6d8075c518e75abfc53b4d3dca4d5db8f1ed4f6d3568c77234348340a8299` |
| `review_only/access_control_v2_5/ADDENDUM_PROPOSED.md` | `0c0e015cdd286fba64ecf21c4f8b36a9d3c2323274a52cd32df295f7b3ebb982` |

Base: catalogue v2.4, effective digest `a0e54f066a3180c21a00759dbc5d23f959a26cd272ee03a911ddd173d05db177`
([v2.4 owner local-development authorization](MT03_MT04_Owner_Local_Development_Authorization_2026-12-02.md)).

Owner countersignature (optional): ____________________
