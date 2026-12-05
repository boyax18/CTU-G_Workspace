# MT-03 final functional completion: consolidated approval package (catalogue v2.6)

3 December 2026. **Status: APPROVED by the project owner for local development only** (owner record
[MT03_V2_6_Owner_Local_Development_Authorization_2026-12-03.md](MT03_V2_6_Owner_Local_Development_Authorization_2026-12-03.md));
**provisioned on `ctug_workspace` on 4 December 2026** exactly as in §7 (see the Migration Log). Independent catalogue
review (v2.1 to v2.6) stays **OPEN**; this package is not an independent review, a production approval or a Human
Approval.

One decision covers everything below. Approving it authorizes local-development use only: recording the owner
authorization for the pinned v2.6 bytes, then one maintenance window on `ctug_workspace` (backup, independent restore,
rehearsal, integrity checks, the exact provisioning in §7, fail-closed checks, LOCAL restart, read-only smoke).

## Why it is needed

Live today (catalogue v2.5): the Technical Super Admin may grant or revoke exactly `clearance.signatures.self.manage`
on active custom roles. Every other role-permission change and every Allow or Deny override is refused by the server,
because the reviewed policy names no predefined role and only one code. That is the cause of every unavailable
Role-permission and Account-override action that is not intentionally protected (see §9).

## 1. Permission codes

Delegable (six ordinary codes, all already stored on `ctug_workspace` in active services):

| Service | Code | Runtime authorization also requires |
| --- | --- | --- |
| academic | `academic.catalogue.read` | any active role |
| academic | `academic.profile.self.read` | a genuine Student role |
| academic | `academic.semester_onboarding.self.submit` | a genuine Student role |
| clearance | `clearance.signatures.self.manage` | an eligible approved account |
| clearance | `clearance.assignments.self.read` | a genuine Instructor role |
| clearance | `clearance.requests.assigned.read` | a genuine Instructor role |

Delegation authority: `access_control.delegate.clearance` (live since v2.5) and `access_control.delegate.academic`
(new on `ctug_workspace`; definition unchanged since catalogue v2.0, GOV, readiness F).

## 2. Bindings

One new binding: Technical Super Admin → `access_control.delegate.academic`. No other binding is created, changed or
removed by provisioning. No `access_control.delegate.finance` (or any other delegate code) is created.

## 3. Per-service scopes (server policy, configuration only)

```
clearance: authority access_control.delegate.clearance
           codes   clearance.signatures.self.manage, clearance.assignments.self.read, clearance.requests.assigned.read
           roles   Student, Instructor   (assignments/requests: Instructor only)
academic:  authority access_control.delegate.academic
           codes   academic.catalogue.read, academic.profile.self.read, academic.semester_onboarding.self.submit
           roles   Student, Instructor   (profile/onboarding: Student only)
```

Exactly `validation_v2_6.policy_as_settings()`, set by `config/review_local_settings.py` only when the launcher sets
`CTUG_MT03_DELEGATION_V26_LOCAL_ACK=LOCAL_V26_ORDINARY_DELEGATION` together with the v2.5 marker. Per-code role lists
(`code_role_names`) can only narrow the service list. No finance scope.

## 4. Eligible roles and the delegation matrix

"Grant/Revoke allowed" covers role bindings and account overrides (role-scoped Allow, Deny, removal of either).
Active custom roles may hold every delegable code (owner decision 3, 2 December 2026).

| Service | Permission code | Eligible roles | Grant allowed | Revoke allowed | Restrictions |
| --- | --- | --- | --- | --- | --- |
| academic | `academic.catalogue.read` | Student, Instructor, custom roles | Yes | Yes | Instructor binding refused while the acting Technical Super Admin holds Instructor (own role; true for the live account). Override targets: accounts whose roles are only Student/Instructor plus custom roles. |
| academic | `academic.profile.self.read` | Student, custom roles | Yes | Yes | Effective only for genuine Students. Revoking the Student binding removes it from every Student. |
| academic | `academic.semester_onboarding.self.submit` | Student, custom roles | Yes | Yes | As above; revoking the Student binding stops onboarding for every Student. |
| clearance | `clearance.signatures.self.manage` | Student, Instructor, custom roles | Yes | Yes | A Student-role grant gives every Student My signature (no signing route exists). Instructor binding own-role protected live. Admin and Treasurer defaults never change. |
| clearance | `clearance.assignments.self.read` | Instructor, custom roles | Yes | Yes | Effective only for genuine Instructors (class lists). Own-role protected live. |
| clearance | `clearance.requests.assigned.read` | Instructor, custom roles | Yes | Yes | As above. |
| academic | `courses.manage`, `sections.manage`, `periods.manage`, `enrollment_verifications.record`, `historical_participation.correct` | None | No | No | School Admin-structural: the service also requires the reserved Admin role. |
| clearance | `subjects.manage`, `teaching_assignments.manage` | None | No | No | School Admin-structural. |
| finance | `finance.fee_schedule.manage` | None | No | No | School Admin-structural and Admin-grant only. |
| accounts | all six `accounts.*` codes | None | No | No | Governance namespace. |
| access_control | all `access_control.*` codes | None | No | No | Governance namespace. |

## 5. Allowed operations

Through the existing Access Control Management tabs only, one change per confirmation, fixed audit reason codes,
reauthorized inside the locked mutation services:

- **Role permissions.** Grant or revoke a delegable code on an eligible predefined role or an active custom role.
- **Allow.** Grant a delegable code to one account, scoped to an eligible role the account holds.
- **Deny and revoke.** Deny a delegable code for one account; remove that Deny; revoke an individual Allow.

## 6. Exclusions

- No wildcard, no blanket grant, no permission definition creation, editing or deletion.
- Never a governance code, a reserved role (Admin, Technical Super Admin) or the acting account's own role.
- Treasurer and SSG Advisor are not named: their bindings never change, and accounts holding them are never override
  targets (D-100 appointment evidence unchanged; ordinary-role assignment stays behind its own D-100/D-110/D-111 gates).
- Never the acting account itself, an Admin or Technical Super Admin holder, a framework account or an unapproved
  account.
- Unregistered services (group_rating, announcements, notifications, reports): no rows, no policy.
- Technical Super Admin is still granted or revoked only by the Django framework superuser procedure.
- No clearance signing route; MT-04 unchanged.

## 7. Catalogue and database changes

| Item | Exact content |
| --- | --- |
| Catalogue | v2.6 candidate 1: one `add_default_binding` (Technical Super Admin, `access_control.delegate.academic`) on top of v2.5. Delta SHA-256 `77a36dd62ef0c581e3202189a47d8ebfd5752897b053dbd57002cb28adcd835a`, addendum SHA-256 `921b044d3452db61b6aab2123e4e656eea36ed24360d9229ee7bc58f719ba5e0`, effective digest `49f167b79518d32d644670309517df6551f6f7df47b4d8eb3f2ae120b159a91c`. Validator `catalogue/validation_v2_6.py`. 99 definitions, 112 default bindings. |
| Database (`ctug_workspace`) | +1 `permissions` row, +1 `role_permissions` row, +2 append-only `access_audit_logs` receipts (`workspace.v26.permission.create`, `workspace.v26.role_binding.activate`, reason `permission_change`). No migration. Nothing else may change (the command compares a full snapshot of services, roles, permissions, bindings, role assignments and overrides). |
| Command | `provision_access_control_v2_6_delegation_local_dev --actor-account-id <Admin without Technical Super Admin> --apply --confirm ctug_workspace:CATALOGUE-V2.6:ORDINARY-SELF-SERVICE-DELEGATION`. Refuses without the owner record, without verified MT-03, MT-04 and v2.5, with any switch or policy on, or with the protected writer on. |
| Launcher | Feature `mt03.ordinary_delegation_v26` (LOCAL only; requires `mt03.custom_role_delegation`; R1 check `v26_ordinary_delegation`). When the check fails, the v2.5 policy stays in force. |
| Framework allowlist | `AUTHORIZED_EXTRA_BINDINGS` gains `access_control.delegate.academic` → `catalogue-v2.6`, accepted only while the v2.6 owner record validates. |

## 8. Security implications

- **Escalation.** None beyond the six self-service codes: no governance, administration, finance or appointment
  authority can be delegated, granted to a reserved role or given to an administrator account.
- **Availability.** A role-wide revoke on Student (profile, onboarding, catalogue) affects every Student at once. Each
  change needs a confirmation and a fixed reason, is audited, and is reversible by the opposite change.
- **Explicit Deny** still wins over every grant, including custom-role and role-scoped Allow grants.
- **Readiness.** MT-04's R1 check now accepts a Student or Instructor signature binding that differs from the
  catalogue defaults only when the latest audited delegated change explains it. Unaudited differences still switch
  MT-04 off at the next launch.
- **Session.** Permission changes take effect on the next request (fresh server evaluation). Role assignment changes
  still end the account's earlier sessions.
- **Scope.** Local development only. LAN, production and the protected executor remain refused.

## 9. Cause of every unavailable action (inspection, 3 December 2026)

| Action | Cause | Classification |
| --- | --- | --- |
| Change any Admin or Technical Super Admin binding | Reserved roles | Intentional protection |
| Change a binding of a role the acting account holds | Own-role rule (WF-03.02) | Intentional protection |
| Delegate any `accounts.*` or `access_control.*` code | Governance namespace | Intentional protection |
| Grant or revoke Technical Super Admin in the UI | Framework superuser only (FR-ADM-03) | Intentional protection |
| Assign Treasurer or SSG Advisor | D-100 gates not enabled; no `role_assignments.ordinary.manage` row; SSG Advisor role not stored | Awaiting separate D-100 authorization (unchanged) |
| Student/Instructor binding changes; other codes on custom roles | v2.5 policy: one code, no predefined role | Awaiting this approval (missing delegation authority) |
| Any Allow or Deny override | v2.5 policy names no role, so no account is eligible | Awaiting this approval |
| School Admin-structural and finance codes | Service also requires the reserved Admin role | Intentional protection (not delegable) |
| Unavailable actions shown only as "Read only" | Frontend lacked the server's reason | Frontend defect: fixed (server-computed `restriction` reasons on every tab) |

## 10. Evidence (disposable MySQL)

- `apps.access_control.test_v26_ordinary_delegation` (18 tests) and the updated launcher and readiness suites.
- `scripts/verify_mt03_v26_live.py`: the 10-step Technical Super Admin workflow on the real stack (real Vite, real
  Django, headless Edge) under exactly the v2.6 policy. Screenshots: `docs/testing/evidence/2026-12-03-mt03-final/`.
- Mutation probe: disabling per-code narrowing made three v2.6 tests fail.

## Decision requested

Approve catalogue v2.6 candidate 1 (§7 pins) and the scope in §1 to §8 for **local development only**, or reject or
narrow it (for example: Instructor only for the signature code, or no role-wide Student changes). After approval, the
owner record `docs/security/MT03_V2_6_Owner_Local_Development_Authorization_2026-12-03.md` is written with exactly
these pins, and the window runs as described above.
