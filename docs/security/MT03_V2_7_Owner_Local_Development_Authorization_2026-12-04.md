# Owner local-development authorization: Permission Catalogue v2.7 (MT-03 ordinary-permission management)

**Date:** 4 December 2026. **Authority:** the project owner, within project-level governance.
**Recorded by:** the implementing agent (Claude Opus 5.5), transcribing the owner's instructions of this date
("CTU-G Workspace — Full Technical Super Admin Authority" and "CTU-G Workspace — Final Access Control Management
Simplification"). The owner may countersign below.

**This is not an independent security approval.**

## Owner decisions (4 December 2026)

The owner's words: "I authorize the broad ordinary-permission management policy described above, including removal
of the ordinary own-role restriction." Then: "I approve the following application-level authority" (ordinary
permissions across all registered services, on predefined and custom roles including the actor's own; ordinary
Allow and Deny overrides including on the acting account and School Admin holders; custom roles for the acting
account and School Admin holders), "Ordinary academic, account management, clearance, finance, signature and future
Group Rating capabilities should be manageable by Technical Super Admin when implemented and registered", "I approve
simplifying D-100 into an application-supported appointment process, with Technical Super Admin recording an
explicit appointment decision, applicable eligibility checks, confirmation, reason code and audit receipt" and "I
authorize the controlled LOCAL activation of the approved v2.7 ordinary-permission architecture."

The authorized policy, as implemented and pinned below (candidate 2):

1. The per-service, per-code delegation allowlist (catalogue v2.5/v2.6) is replaced by the catalogue's own
   classification. Every stored permission that the validated catalogue classifies as ordinary (grant protection
   `ORD`, readiness `P`, not blocked, outside the root governance namespaces, same service as its definition) is
   manageable, in every existing and future registered service, without another per-code delegation revision.
2. Nine ordinary school account-management codes (own profile, registration review, school account directory and
   status, school sign-in events) are reclassified from governance to ordinary. Every `access_control` code, the
   governance sign-in events and account provisioning and recovery stay protected. Classification: 66 ordinary,
   30 governance, 3 blocked.
3. The Technical Super Admin may grant and revoke ordinary permissions on Student, Instructor, Admin, Treasurer,
   SSG Advisor and active custom roles, including roles the acting account holds (the own-role restriction is
   removed), and may create and remove role-scoped Allow and Deny overrides of ordinary permissions for eligible
   accounts, including the acting account and School Admin holders.
4. Treasurer and SSG Advisor appointments (D-100): the Technical Super Admin records an explicit appointment decision
   (eligibility checks, confirmation, fixed reason code, `account.appointment.decide` receipt naming the new
   assignment). This replaces the three-person independent evidence requirement **for local development only**; a
   decision is never recorded or counted as independent verification, and verified D-110 evidence stays accepted.
5. Routine permission management needs no separate owner approval; each change still needs a confirmation, a fixed
   audit reason code and backend authorization inside the locked mutation services.
6. Preserved: only the Django framework superuser grants or revokes Technical Super Admin, and the Technical Super
   Admin role's bindings are never changed by management; governance (`GOV`, root governance namespaces), blocked and
   unclassified permissions are never granted, revoked, overridden or held by custom roles; the Technical Super Admin
   cannot change the governance authority that defines its own privileges; Explicit Deny precedence; active role
   context; account eligibility; object-level authorization; the immutable audit; the last-Technical-Super-Admin
   protection.
7. Provisioning on `ctug_workspace` (through the established controlled maintenance procedure: backup, independent
   restore, rehearsal, integrity checks, fail-closed checks, LOCAL restart, read-only smoke) is limited to the
   catalogue definitions `access_control.role_assignments.ordinary.manage` (with its single default binding to
   Technical Super Admin) and the SSG Advisor role (with its default bindings of codes already stored). No migration.

## Scope

- Local development and disposable isolated test databases only. LAN, production and the protected executor stay
  refused. Production release still requires independent HDAC approval
  (`validation_v2_7.require_independent_approval()`), which stays OPEN.

## Runtime record

`validation_v2_7.require_local_development_authorization()` reads this file. The launcher readiness check
(`v27_ordinary_management`) and the request-time policy check (`delegation.ordinary_management_enabled`) accept it;
it never satisfies `require_independent_approval()`.

Owner local-development authorization: catalogue v2.7
Scope: local development only
Independent approval: OPEN

| Pinned artifact | SHA-256 |
| --- | --- |
| `review_only/access_control_v2_7/v2_7_delta.json` | `a60d64e5a68b14e7d11c3c24082f004488d3ffd309a74d77843de96875d0f283` |
| `review_only/access_control_v2_7/ADDENDUM_PROPOSED.md` | `d2090f9bde01a96e7b8a6c4eca76741228f5ca1cf0c1c9879ad4f4f141755e44` |

Effective v2.7 digest: `142fcb13c7b9b4d622feccdc6069e309c9ec356a6f1c897b93d6e1c20164b243`.
Base: catalogue v2.6 ([v2.6 owner local-development authorization](MT03_V2_6_Owner_Local_Development_Authorization_2026-12-03.md)).

Owner countersignature (optional): ____________________
