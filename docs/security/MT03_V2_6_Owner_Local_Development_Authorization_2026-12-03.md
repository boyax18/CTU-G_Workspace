# Owner local-development authorization: Permission Catalogue v2.6 (MT-03 ordinary self-service delegation)

**Date:** 3 December 2026. **Authority:** the project owner, within project-level governance.
**Recorded by:** the implementing agent (Claude Opus 5.5), transcribing the owner's instruction of this date
("MT-03 Final v2.6 Activation"). The owner may countersign below.

**This is not an independent security approval.**

## Owner decision (3 December 2026)

The owner approved local-development activation of the consolidated delegation scope documented in
[MT03_V2_6_Consolidated_Approval_Package_2026-12-03.md](MT03_V2_6_Consolidated_Approval_Package_2026-12-03.md),
after the agent confirmed that the package matches this scope and contains no broader authority:

1. Six eligible self-service codes: `academic.catalogue.read`, `academic.profile.self.read`,
   `academic.semester_onboarding.self.submit`, `clearance.signatures.self.manage`, `clearance.assignments.self.read`,
   `clearance.requests.assigned.read`.
2. Eligible Student, Instructor and active custom roles, per code as in the package's delegation matrix.
3. Role-permission grant and revocation; role-scoped account Allow and Deny overrides; revocation of either override.
4. No modification of protected roles (Admin, Technical Super Admin), governance permissions (`accounts.*`,
   `access_control.*`), the acting account's own role bindings, Treasurer or SSG Advisor. Technical Super Admin is
   still granted or revoked only by the Django framework superuser procedure.
5. Provisioning on `ctug_workspace` is authorized through the established controlled maintenance procedure (backup,
   independent restore, rehearsal, integrity checks, exact provisioning, fail-closed checks, LOCAL restart, read-only
   smoke). No migration.

## Scope

- Local development and disposable isolated test databases only. LAN, production and the protected executor stay
  refused. Production release still requires independent HDAC approval
  (`validation_v2_6.require_independent_approval()`), which stays OPEN.

## Runtime record

`validation_v2_6.require_local_development_authorization()` reads this file. The local-only
`provision_access_control_v2_6_delegation_local_dev` command, the framework superuser allowlist check and the
launcher readiness check (`v26_ordinary_delegation`) accept it; it never satisfies `require_independent_approval()`.

Owner local-development authorization: catalogue v2.6
Scope: local development only
Independent approval: OPEN

| Pinned artifact | SHA-256 |
| --- | --- |
| `review_only/access_control_v2_6/v2_6_delta.json` | `77a36dd62ef0c581e3202189a47d8ebfd5752897b053dbd57002cb28adcd835a` |
| `review_only/access_control_v2_6/ADDENDUM_PROPOSED.md` | `921b044d3452db61b6aab2123e4e656eea36ed24360d9229ee7bc58f719ba5e0` |

Effective v2.6 digest: `49f167b79518d32d644670309517df6551f6f7df47b4d8eb3f2ae120b159a91c`.
Base: catalogue v2.5 ([v2.5 owner local-development authorization](MT03_V2_5_Owner_Local_Development_Authorization_2026-12-03.md)).

Owner countersignature (optional): ____________________
