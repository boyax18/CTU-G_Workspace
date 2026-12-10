# Hybrid Dynamic Access Control — Release Gates

**Current checkpoint:** WF-02 dashboard and isolated bulk-route integration, 24 November 2026, as described below. Historical catalogue proposals and local approvals do not authorize production operations.
**Last planner run referenced:** 2026-11-08; pinned SHA-256 `56ccd699a127ac7a734bd53a2cb7d4a30a1d3953413e4c423897b4a9c9398b78`.

## Development launcher — 24 November 2026

`Start-CTUG-LAN.ps1` adds no settings profile, permission, route or bypass. LAN mode runs `config.settings` with the existing Option A gate (unchanged: `ctug_workspace`, loopback Django behind Vite, protected-writer flags refused) and opens only the default-off applicant and directory read gates. `-Local` runs the existing loopback decision profile. Feature selection is centralized in `backend/config/dev_features.py`; account-status writes and WF-03 governance are registered but not enabled in either mode. Every request still requires session, CSRF, an active Admin assignment, exact effective permission, Active Role scope and active services. A synthetic-database variant tried earlier the same day was removed; no grants, migrations or records were created in `ctug_workspace`.

## WF-02 operational access — 23 November 2026

| Actor/context | Operational access | Required authority and limitations |
| --- | --- | --- |
| School Admin (`Admin`) | Applicant list/detail, eligible school-account directory/detail/history | Approved/active Workspace identity, active stored Admin assignment, both required services active, exact `accounts.registration_requests.read` or `accounts.school_accounts.read`, read gate enabled |
| Technical Super Admin active context | Same shared operational module without switching to School Admin | Inherits only stored grants from an actually assigned active Admin role, validated afresh by `allowed_role_ids`; no governance-role shortcut and no unrestricted protected-identity inventory |
| Student or Instructor active context | Account Management denied, including on a multi-role administrative account selecting Instructor | Current server-selected role restricts permissions; account-wide Deny wins. Ordinary direct Grants do not replace the mandatory Admin assignment |
| Django framework operator | No Workspace Account Management authority through framework flags | Active staff superusers administer records at `/admin/` using Django model permissions |

SA-01 authorizes Django Admin CRUD independently of Workspace role context and
HDAC. Workspace grants and denials still apply to the dashboard and API.
Database privileges, foreign keys and immutable evidence still govern writes.
See the [Django Admin walkthrough](../setup/DEVELOPMENT_SETUP.md#administer-workspace-data-in-django-admin).

Approval, rejection, suspension and activation require their exact `accounts.registration_requests.approve`, `.reject`, `accounts.school_accounts.suspend`, `.activate` permissions. Normal routes mount none of these writes. Isolated review gates, locked target/state checks, CSRF and transaction/audit controls remain authoritative. Approval does not provision Technical Super Admin; status management excludes administrator/governance/framework targets and the actor. Rejection preserves durable delivery intent across deletion and never reactivates rejected registrations.

Bulk applicant approval/rejection introduces no bulk permission or role-name bypass: it requires the same exact action permission and active Admin assignment as the corresponding individual decision, rechecked for each explicit applicant ID. The bounded endpoint is mounted only through isolated local-review/sandbox URLconfs; the narrower decision-local profile omits account-status and WF-03 mutation routes. It remains absent from normal URL configuration and default-off. Each successful item uses an independent locked transaction with its own audit and encrypted outbox row; an uncertain result stops the batch without automatic replay. Since 24 November 2026 a development outbox key (v1) is provisioned in the git-ignored `backend/.env`, so the loopback decision profile (`Start-CTUG-LAN.ps1 -Local`) offers individual and bulk decisions to the exact-permission holders; LAN mode still mounts no decision route. Outbox queueing does not itself authorize a decision or prove email delivery; SMTP worker delivery is separately gated.

`WORKSPACE_ACCOUNT_DIRECTORY_ENABLED` independently opens read-only school-account APIs; `WORKSPACE_REGISTRATION_REVIEW_LIST_ENABLED` opens applicant reads. Both default off. Frontend read flags control integration only. Action controls also require `X-Workspace-Available-Actions` from the authorized detail response, effective permission hints and separate mutation build flags; the server advertises no actions for absent routes, disabled gates or an enabled protected executor. Availability hints are not transaction authorization.

The provisioning/release safeguard now tolerates only the five exact read paths/classes/names, with no write handlers or initialization overrides, no duplicate mount and no orphan detail/history. Both normal read gates must remain off during provisioning. Approval/rejection/status writes and disguised, moved or duplicated review routes remain refused. No metadata initializer, grant command, service activation or privileged executor operation was executed for this task.

WF-03 governance retains its separate permissions, active-role rules, URL configuration and protected executor boundaries. No access-control route, grant, role binding, permission catalogue pin, administrator identity or migration is activated by WF-02 integration. Shared unencrypted HTTP is not approved for real applicant information or sensitive account operations. Network isolation/HTTPS, target-database permission readiness and explicit release decisions remain prerequisites. Automated synthetic tests do not replace human approval.

See `../testing/TEST_RESULTS.md` for current test evidence. The November 8 planner snapshot and dated decisions below remain historical records, not a statement that later catalogue or local-provisioning work never occurred.

## Catalogue planner snapshot (historical, 8 November 2026)

- Proposed: 10 services, 95 permissions, 106 role-permission bindings, 6 roles, 1 retired definition tombstone.
- Existing role matches: Student, Instructor, Treasurer, Admin.
- Deferred roles: Technical Super Admin, SSG Advisor.
- Outcomes: 105 CREATE (definitions/services only), 4 MATCH, 108 DEFER, 0 CONFLICT.
- MySQL planner performed a read-only consistent snapshot; no writes or grants.

## Required decisions before activation

The original planner marked the following concerns blocked; see the source manifest and reviewer notes for the full V2-01–V2-10 wording:

1. Explicit approval of 95 codes, tombstone, metadata changes, six role definitions, and 106 proposed default pairs; changes require versioned recomputation.
2. Role eligibility and protected extra-role assignment/removal rules; SSG Advisor design and duration.
3. Scope/minimization of finance monitoring views and coexistence rules.
4. Separation of ordinary role administration, governance grant/template changes, identity creation, and recovery.
5. Independence of reviewers/executors, binding to exact reviewed state, expiry, replay prevention, source-of-authority and self-benefit checks.
6. Effective last-operator protection, quorum/availability, simultaneous revocation races, recovery ordering.
7. First-real-operator proof and independent institutional approval, first initialization serialization, audit event contract.
8. Authentication/audit source definitions, retention/access, unknown-subject failure events, and session revocation or step-up design.
9. Framework flags/admin-site restrictions and recovery boundaries (schema changes handled separately).
10. Business-specific finance, signatures, ratings, messaging, reports, privacy, settings readiness, and service activation.

**Owner amendment (27 Nov 2026, project governance):** local development activation of the prepared
catalogue v2.1, v2.2 and v2.3 changes may proceed under explicit project-owner authorization
([record](WF11_Owner_Local_Development_Authorization_2026-11-27.md)). Independent approval (item 5) remains
mandatory for production release, its records stay OPEN, and owner-authorized local activation is never
represented as independent security approval.

**Additionally blocked by planner:** initialization, grants, service activation, live mutations, administrator provisioning (for the catalogue workflow), first-operator attribution, independent review evidence, effective-last-operator, object authorization, session revocation, authentication events, and Django superuser changes.

## Minimum registration-review capability (PROPOSED, NOT ACTIVE)

| Permission | Intended role | Mandatory scope |
| --- | --- | --- |
| `accounts.registration_requests.read` | Admin | Eligible requests only; protect sensitive fields |
| `accounts.registration_requests.approve` | Admin | Pending eligible Student/Instructor requests; no self-approval; audited |
| `accounts.registration_requests.reject` | Admin | Pending eligible Student/Instructor requests; no self-review; audited |
| `accounts.profile.self.read` | Admin | Authenticated account's own profile only |

A smaller activation scope would require an explicit, versioned, approved catalogue revision, not cherry-picked silent inserts into the database.

## Policy enforcement checklist

- [ ] Service and permission definitions reviewed and versioned
- [ ] Effective permission evaluator and Deny precedence tested at backend boundary
- [ ] Object-level authorization and cross-account protections approved/tested
- [ ] Role default binding approval evidence recorded
- [ ] Audited, transactional, idempotent/controlled activation implementation
- [ ] Independent review and protected-governance rules resolved
- [ ] Revocation/session invalidation behavior tested
- [ ] Negative-path security tests and regression suite passing
- [ ] Rollback/recovery runbook reviewed
- [ ] Architecture/SRS/ERD/API/phase documents updated

**Do not mark the catalogue live until the actual implementation and approvals satisfy these gates.**

## 18 November 2026 owner-directed Django Superuser role-authority amendment (review-only)

The target model: an approved Instructor may acquire School Admin (`Admin`) through an authorized Technical Super Admin or Django Superuser; only Django Superuser can grant/revoke the Technical Super Admin role. Django Superuser may configure system data and any role, **but only through reviewed, authenticated, audited and protected configuration operations**. School Admin cannot manage role assignments. Technical Super Admin has `Instructor + Admin + Technical Super Admin`, with exact access-control permissions, and cannot elevate another Technical Super Admin. No public privileged registration.

**Historical WF-03.01 release assessment:** The two-Admin, three-signer protected executor/bootstrap and the integrity-pinned catalogue encoded older policy. The open release items covered catalogue pins, the protected writer, `wex-1`, P3B/P4 compensation, last-operator and recovery policy, session epochs, and Superuser provisioning. See WF-03.01 D-79/D-91/D-92, editable SRS §3.5 and ADR-004. SA-01 later restored the separate Django Admin surface.

## 18 November 2026 — WF-03.01 staged implementation (local development only)

Implemented behind default-off gates and NOT activated: the protected Django-Superuser role command (disposable test database only; `DEVELOPMENT_DATABASE_APPROVED = False`; designated operators unset), the Technical Super Admin School Admin assignment service and its isolated, unmounted API (`WORKSPACE_ROLE_ASSIGNMENT_ENABLED` unset), the role-change session epoch, and the Role assignments page (`VITE_WORKSPACE_ROLE_ASSIGNMENT_ENABLED` unset). Every catalogue v2 operational gate stays BLOCKED, the writer boundary stays `RELEASE_STATUS = "BLOCKED"`, both new paths refuse while the protected writer is enabled, and no governance permission or role exists in `ctug_workspace`. Creating the Technical Super Admin governance rows would make P4 compensation refuse (verified in the disposable database), so D-85 must be approved before any development-database use.

**D-85 (18 November 2026, local development only):** the protected P3B snapshot now recognizes only the exact governance profile (six catalogue v2 codes on access_control, six active bindings on the active Technical Super Admin role and nothing else, 1 + 6 + 6 field-exact receipts from one framework operator after the registration P4 activation) and refuses any other, missing, altered or unproven row. P4 compensation keeps its scope and refuses, under row locks serialized with the superuser procedure, while the governance profile exists (an effective holder, a non-effective assignment, or the profile alone). No gate was opened; nothing changed in `ctug_workspace`; development-database use still needs D-93/D-95.

**D-89 (19 November 2026, local development only):** Permission Catalogue v2.1 exists as a validated, versioned specification overlay. Validation runs the unchanged v2 validator first, checks the v2 manifest and the AR-3B2A v2.1 addendum against independently maintained pins, and accepts only the authorized delta: `access_control.role_assignments.ordinary.manage` moves from Admin to Technical Super Admin. School Admin therefore holds no access-control management default under v2.1. Every v2 guarantee is unchanged: governance codes bound only to Technical Super Admin, Deny precedence, no role-name or Django Superuser bypass, delegation OFF and all operational gates BLOCKED. **Availability is not provisioning:** no permission, binding or role was created in any real database, no consumer reads v2.1 yet, and independent review or signing of the addendum pin is OPEN.

**D-103 (19 November 2026, local development only):** Permission Catalogue v2.2 is a second validated overlay. It validates v2.0 and v2.1 unchanged first and pins the effective v2.1 digest and the v2.2 addendum. Its only change moves `access_control.school_access.inspect` and `access_control.audit.school.read` from Admin to Technical Super Admin, so School Admin holds no `access_control.*` default and keeps its WF-02 `accounts.*` permissions. Every guarantee is unchanged, and no route, navigation item or audit screen is added (WF-12 must define any audit view). Nothing is provisioned. P3B/P4 are unchanged and still refuse any extra governance row until D-102. Independent review of both addendum pins is OPEN (D-101).

**D-101 F-1 and D-104 (19 November 2026, local development only):** The v2.1 validator now parses the v2.0 base only from the bytes it has hashed and validated (commit `9e259e7`; pins and effective digests unchanged). Owner direction D-104 makes Permission Catalogue v2.2 the current target specification, with v2.1 only as its verified dependency. Every gate stays BLOCKED, and no runtime consumer reads v2.1 or v2.2. Before any consumer switch or provisioning: D-101 independent sign-off of v2.1 and then v2.2, D-102 (exact requirements in `docs/security/WF-03.01_PROTECTED_PROVISIONING_READINESS.md`), D-93/D-95 and a separate owner authorization. Any future security or audit interface must authorize with `has_technical_authority`, because an account-specific Grant reaches `has_permission` (D-101 F-5; WF-12).

**D-102 design approved, implementation blocked (19 November 2026):** The owner approved OD-1 to OD-7. P3B, P3D and P4 will accept only the governance states S0 (6 codes) and S1 (6 codes plus `access_control.school_access.inspect`, `access_control.role_assignments.ordinary.manage` and `access_control.audit.school.read`), each verified field by field with exact receipts and one operator per receipt block. Any other state, including a partial extension or a partial base, is refused and never repaired. S0 becomes S1 only through the explicit Superuser-only `extend-technical-governance` operation. A target's own Deny on any provisioned code refuses the grant. C-1 (owner approved): an S0-to-S1 extension may proceed despite an existing holder's Deny, which stays unchanged and keeps precedence. The extension never removes, modifies or overrides a Deny; it reports affected holders to the operator and records them in deny-preservation receipts. `access_control.diagnostics.read` and Technical Super Admin's `accounts.*` defaults are not provisioned. D-85 compensation refusal and the P4 rollback scope are unchanged. Every gate stays BLOCKED: the protected code is unchanged and still reads v2.0 until the D-101 independent sign-off and a separate implementation authorization. R-1 (the lock-order inversion between the snapshot and the role procedures) was corrected on 19 November 2026 for K-1, K-2, K-3 and K-5: every protected snapshot and Superuser role change now locks the shared service rows first. K-4 and K-6 were corrected the same day for the tested scenarios: the P1, P2 and WF-02.05 initializers now also lock the service rows first. As defence in depth they must still not be rerun concurrently with role changes, P3D or P4 until the owner decides otherwise. R-2 remains open. Contract: `docs/security/WF-03.01_PROTECTED_PROVISIONING_READINESS.md` section 3.

**R-2 Option D phase 1 (19 November 2026; verified on disposable databases, NOT applied):** SR-1 (confirmed, activation blocker): the session epoch is the account's latest suspension or role-change receipt ID, so deleting that receipt moves the epoch backwards, and a session signed in before the change and not used since (not yet flushed) becomes valid again within its idle/absolute lifetime. Its permissions still follow the current roles. Exploiting it needs database write access. This is an activation blocker for real grants. A least-privilege runtime account (no UPDATE, DELETE or DDL on `access_audit_logs`, no trigger or user rights), a separate migration account and a read-only external-checkpoint prototype (`report_access_audit_checkpoint`) are designed and tested. None is applied to `ctug_workspace`, whose application still connects as `root`. Decisions: D-105.

**SR-1 Stage A (19 November 2026; implemented and tested in isolation, NOT activated):** SR-1 Stage A (19 Nov 2026): the session hash now binds the persistent accounts.session_revocation_version counter (v2 domain, no fallback) instead of the receipt-derived status_epoch; every approved session-ending event advances it once in the same transaction, so deleting, changing or forging receipts no longer revives a session. Migration 0006 is authored but NOT applied to ctug_workspace (still at 0005; the branch's application therefore fails closed there with MySQL 1054 until a controlled deployment is authorized); the trigger was tested only on disposable databases and is NOT installed; the authoritative ERD is NOT updated; restricted MySQL accounts, external checkpoints and the restore procedure are NOT activated. SR-1a (CSRF polling keeps a revoked session row alive) is confirmed and left unchanged pending approval. Decision: D-106. Update 19 November 2026 (Stage B Gate 2): migration 0006 is applied to the local `ctug_workspace` and all 5 existing sessions were cleared; the owner's real-account login test (Test A) passed (TC-042); the trigger, restricted accounts and ERD remain NOT applied.

**MT-03 / MT-04 (2 December 2026, local development only; NOT activated).**
- **Catalogue v2.4.** A third validated overlay (`review_only/access_control_v2_4/`, validator
  `catalogue/validation_v2_4.py`).
  - It validates v2.0–v2.3 unchanged first and pins the v2.3 effective digest, the delta (`e11523dc…7d24856`) and the
    addendum (`2d1b4fa2…f1b75b`).
  - It accepts exactly one new GOV code, `access_control.roles.custom.manage`, default-bound to Technical Super
    Admin: 99 permissions and 110 bindings, v2.4 digest `a0e54f06…db177`.
  - Owner local-development authorization: `MT03_MT04_Owner_Local_Development_Authorization_2026-12-02.md`.
    `INDEPENDENT_APPROVAL = None` and `require_independent_approval()` refuses, so independent review stays **OPEN**.
- **Owner decisions.**
  - Technical Super Admin assigns custom roles with a fixed reason code and no appointment evidence. D-100 is
    unchanged for Treasurer and SSG Advisor.
  - A custom role may hold only ORD codes that the catalogue default-binds to Student or Instructor, behind
    `ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED`.
  - Audit reasons are fixed codes.
- **No privilege reproduction.** Custom roles are never assigned to Admin or Technical Super Admin holders (dormant
  assignments included) or to the actor. Only the Django Superuser manages Technical Super Admin. No custom role or
  override can therefore reproduce a protected privilege.
- **Default-off switches:** `WORKSPACE_CUSTOM_ROLES_ENABLED`, `WORKSPACE_CUSTOM_ROLE_MUTATIONS_ENABLED`,
  `WORKSPACE_PERMISSION_CATALOGUE_ENABLED`, `WORKSPACE_SIGNATURES_ENABLED` and `WORKSPACE_CLEARANCE_SIGNING_ENABLED`
  (a service only, with no route). Every MT-03 route is isolated (review URLconfs only) and refused while the protected
  executor is enabled.
- **MT-04** reuses the existing catalogue code `clearance.signatures.self.manage`; the catalogue does not change.
- **Provisioning.** The local-only command `provision_access_control_mt03_mt04_local_dev` (confirmation
  `ctug_workspace:MT-03-MT-04:CUSTOM-ROLES-AND-SIGNATURES`) binds the new code to Technical Super Admin and
  `clearance.signatures.self.manage` to Instructor, Treasurer and Admin. It refuses for a Technical Super Admin actor,
  with any switch on, or outside local settings.
- **Local activation (3 Dec 2026, owner-authorized window).** On `ctug_workspace` only: migrations `signatures.0001`
  and `clearance.0002` applied; the command above run with Admin actor 3 (no Technical Super Admin); catalogue v2.5
  provisioned. Rehearsed first on an independently restored copy of a fresh encrypted backup.
- **Launcher gate (R1, fail-closed).** `Start-CTUG-LAN.ps1 -Local` sets the MT-03, MT-04 and delegation markers only
  when read-only checks pass: migrations applied, catalogue revision valid and authorized, exact definitions,
  bindings and receipts, the composite Technical Super Admin profile and (delegation) the exact configured policy.
  Unverifiable or failing checks keep them off. LAN mode never sets them.

**Catalogue v2.5 candidate 2 (3 December 2026, local development; provisioned on `ctug_workspace`).**
- One validated overlay on v2.4 (`review_only/access_control_v2_5/`, validator `catalogue/validation_v2_5.py`, delta
  `a0a6d807…a8299`, addendum `0c0e015c…bb982`, effective digest `8b34f74e…d4f82`): exactly one new default binding,
  Technical Super Admin → `access_control.delegate.clearance` (99 permissions, 111 bindings).
- Policy (LOCAL profile only, marker `CTUG_MT03_DELEGATION_LOCAL_ACK=LOCAL_V25_CLEARANCE_CUSTOM_ROLES`):
  `{"clearance": {"authority_permission": "access_control.delegate.clearance", "permission_codes":
  ["clearance.signatures.self.manage"], "role_names": []}}` with `ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED`.
  Empty `role_names` names no predefined role and no account: only custom-role bindings of that one code can change.
- The framework superuser profile accepts the code only as verified against v2.5 and its authorization record.
- Explicit Deny, protected boundaries, D-100, active role context and fixed audit reason codes are unchanged.
  Owner record `MT03_V2_5_Owner_Local_Development_Authorization_2026-12-03.md`; `require_independent_approval()`
  still refuses, so independent review of v2.1–v2.5 stays **OPEN**. Test policies in the isolated suites
  (`ISOLATED`, candidate-1 probes) are test-only and differ from this local policy.

**Catalogue v2.6 candidate 1 (owner-authorized 3 December 2026 for local development; provisioned on
`ctug_workspace` 4 December 2026).**
- One validated overlay on v2.5 (`review_only/access_control_v2_6/`, validator `catalogue/validation_v2_6.py`, delta
  `77a36dd6…cd835a`, addendum `921b044d…ba5e0`, effective digest `49f167b7…9a91c`): exactly one new default binding,
  Technical Super Admin → `access_control.delegate.academic` (99 permissions, 112 bindings).
- Policy (LOCAL profile only, marker `CTUG_MT03_DELEGATION_V26_LOCAL_ACK=LOCAL_V26_ORDINARY_DELEGATION`, honoured only
  with the v2.5 marker): six ordinary self-service codes in academic and clearance, explicit predefined roles per code
  (`code_role_names` only narrows), custom roles, Allow and Deny overrides for Student/Instructor accounts. Launcher
  feature `mt03.ordinary_delegation_v26` (R1 check `v26_ordinary_delegation`); while it fails, v2.5 stays in force.
- Owner record `MT03_V2_6_Owner_Local_Development_Authorization_2026-12-03.md` (pins above). The provisioning command
  ran in the 4 December window (+1 permission, +1 binding, +2 receipts; no migration); the launcher enables the
  feature in LOCAL mode only when its R1 check passes. `require_independent_approval()` still refuses: independent
  review of v2.1–v2.6 stays **OPEN**. Scope, matrix and implications:
  `MT03_V2_6_Consolidated_Approval_Package_2026-12-03.md`.
- Every management tab now shows the server's reason for an unavailable action (`restriction`); display only.

**Catalogue v2.7 candidate 2 (owner-authorized 4 December 2026 for local development; provisioned on
`ctug_workspace` 4 December 2026).**
- One validated overlay on v2.6 (`review_only/access_control_v2_7/`, validator `catalogue/validation_v2_7.py`, delta
  `a60d64e5…5d0f283`, addendum `d2090f9b…55e44`, effective digest `142fcb13…64b243`): the catalogue classification
  replaces the per-service, per-code delegation allowlist. Classification: 66 ordinary, 30 governance, 3 blocked
  (nine school account-management codes reclassified to ordinary). New definitions: the GOV code
  `access_control.role_assignments.ordinary.manage` (default-bound to Technical Super Admin) and the SSG Advisor role.
- Policy (LOCAL profile only, marker `CTUG_MT03_ORDINARY_MANAGEMENT_V27_LOCAL_ACK=LOCAL_V27_ORDINARY_MANAGEMENT`,
  honoured only with the v2.6 marker; launcher feature `mt03.ordinary_management_v27`, R1 check
  `v27_ordinary_management`; while it fails, v2.6 stays in force). The Technical Super Admin manages every stored
  ordinary permission, in every registered service and every future one that the catalogue classifies as ordinary:
  on Student, Instructor, Admin, Treasurer, SSG Advisor and active custom roles (its own roles included), through
  role-scoped Allow and account-wide Deny overrides on eligible accounts (its own account and School Admin holders
  included), and through custom-role assignments (self and School Admin holders included). This supersedes the v2.4
  to v2.6 limits above (Student/Instructor-only eligibility, own-role and self restrictions, per-code allowlists).
- Never managed: governance (`GOV` and the root governance namespaces, including every `access_control` code),
  blocked, unclassified or mismatched permissions (fail closed), and the Technical Super Admin role's bindings. Only
  the Django framework superuser grants or revokes Technical Super Admin. Explicit Deny precedence, active role
  context, account eligibility, object-level service rules (the Accounts registration and directory services still
  require the active School Admin role), the last-Technical-Super-Admin protection and fixed audit reason codes are
  unchanged. Role-assignment changes end the affected sessions; role-permission and override changes take effect on
  the next request.
- D-100 (local development only): Treasurer and SSG Advisor appointments are explicit Technical Super Admin decisions
  (eligibility checks, confirmation, fixed reason code, `account.appointment.decide` receipt). A decision is never
  recorded or counted as independent verification; self-appointment is refused.
- Owner record `MT03_V2_7_Owner_Local_Development_Authorization_2026-12-04.md`. The provisioning command
  (`provision_access_control_v2_7_local_dev`) ran in the 4 December window after the owner approved the six records
  (+1 permission, +1 binding, +1 role, +3 receipts; no migration); the launcher enables the feature in LOCAL mode only
  when its R1 check passes.
  `require_independent_approval()` still refuses: independent review of v2.1–v2.7 stays **OPEN**.

**Canonical default binding: Student → `clearance.signatures.self.manage` (owner-approved 10 December 2026; WF-06
Phase 3 targeted remediation; implemented and tested on disposable databases only, NOT provisioned on
`ctug_workspace`).**
- The owner approved a Student default binding of the existing ordinary code `clearance.signatures.self.manage`. Students
  manage their own signature and their own automatic-signing consent (CL-04). No permission code, definition, role,
  service, blocker or gate is added or changed.
- HDAC v2.7 is preserved byte for byte: the pinned v2.7 delta, addendum, effective digest
  (`142fcb13…b243`, 99 permissions, 112 catalogue bindings) and owner authorization record are unchanged.
- The binding is a separate, pinned canonical amendment:
  - the file `backend/apps/access_control/catalogue/canonical_default_bindings.json`, pinned by the SHA-256 of its
    LF-normalized bytes (`5257b632…53f3`);
  - the code constant `APPROVED_DEFAULT_BINDINGS`;
  - its validation in `catalogue/canonical.py`: it must extend the validated v2.7 digest; each binding must use an
    existing ordinary v2.7 code (ORD, readiness P, not blocked, outside the governance namespaces) and a predefined,
    non-framework role; and the binding must be new.
- `canonical_configuration()` is therefore 99 permissions and **113** default bindings. Both provisioning paths use it:
  `bootstrap_workspace` (Django) and `scripts/sql/workspace_seed.sql` (regenerated by `generate_workspace_seed`; one
  added statement). Parity is tested by `apps.access_control.test_bootstrap_workspace`.
- The local-development foundation (`bootstrap_workspace --local-development-foundation`) still defers this code to
  the receipted MT-03/MT-04 provisioning, which keeps binding Instructor, Treasurer and Admin only. The Student binding
  reaches a local database through the full canonical `bootstrap_workspace`, the SQL seed, or an audited v2.7
  role-permission grant by the Technical Super Admin.
- Readiness: `check_mt04_signatures` accepts the canonical Student binding without an audited change and does not
  require it. `provision_access_control_mt03_mt04_local_dev` neither requires nor rejects it. A binding to any other
  predefined role outside the defaults is still reported (for example, Technical Super Admin).
- Unchanged:
  - Explicit Deny precedence: an account Deny of the code refuses signature and consent operations;
  - the selected role context: the Student purpose needs the Student context, and the Treasurer purpose needs the
    Treasurer context and `clearance.organization_requests.sign`;
  - ownership: only the account's own signature versions and consents; another account's version is 404, and its
    consent cannot be revoked;
  - signing authority: the binding never lets a Student decide a clearance request.
- Applying the binding to `ctug_workspace` is part of the owner's separately authorized INT-05 activation.
