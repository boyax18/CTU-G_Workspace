# Owner local-development authorization: Permission Catalogue v2.4 (MT-03) and MT-04 signature provisioning

**Date:** 2 December 2026. **Authority:** the project owner, within project-level governance.
**Recorded by:** the implementing agent (Claude Opus 5.5), transcribing the owner's decisions of this date in the
MT-03/MT-04 implementation session. The owner may countersign below.

**This is not an independent security approval.**

## Owner decisions (2 December 2026)

1. Custom roles use a new governance permission, `access_control.roles.custom.manage`, bound only to Technical
   Super Admin and introduced through a pinned catalogue delta (v2.4) and a local-only provisioning command.
2. Custom roles are assigned by the Technical Super Admin with a fixed audit reason code; no appointment evidence
   is required for custom roles. D-100 evidence stays required for Treasurer and SSG Advisor.
3. A custom role may receive only ordinary permissions that the catalogue binds by default to Student or
   Instructor, inside the reviewed delegation scope; enabled by one reviewed policy switch.
4. Changes record fixed audit reason codes, never free text.
5. MT-04 reuses the existing catalogue code `clearance.signatures.self.manage` (no new signature permission). Its
   local provisioning creates that existing definition and its catalogue default bindings only.

## Scope

- Local development and disposable isolated test databases only. Production release still requires independent
  HDAC approval (`validation_v2_4.require_independent_approval()`), which stays OPEN.
- **Provisioning on `ctug_workspace` is NOT authorized by this record.** Running the local provisioning command
  against `ctug_workspace` needs the owner's separate, explicit instruction.

## Runtime record

`validation_v2_4.require_local_development_authorization()` reads this file. Only the local-only
`provision_access_control_mt03_mt04_local_dev` command accepts it; it never satisfies
`require_independent_approval()`.

Owner local-development authorization: catalogue v2.4
Scope: local development only
Independent approval: OPEN

| Pinned artifact | SHA-256 |
| --- | --- |
| `review_only/access_control_v2_4/v2_4_delta.json` | `e11523dc997f8dc11def59851e205cfa028ff4943c043f2b306ddedbb7d24856` |
| `review_only/access_control_v2_4/ADDENDUM_PROPOSED.md` | `2d1b4fa2775a4922a49c29703ec7d6dd3ff651a189632cfb4888c8ef62b1f75b` |

Base: catalogue v2.3, effective digest `32df12b862697a665e4f4083dffec1a529ea0821ede2940eb5f75e0600caa6e2`
([v2.3 owner local-development authorization](WF11_Owner_Local_Development_Authorization_2026-11-27.md)).

Owner countersignature (optional): ____________________
