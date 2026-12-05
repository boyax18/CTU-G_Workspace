# CTU-G Workspace — System Bootstrap and Superuser Completion Report

**Inspected:** 2026-12-04 22:43 +08:00
**Repository:** `boyax18/CTU-G_Workspace`
**Report scope:** Current committed implementation, current local worktree, available test evidence, and a read-only inventory of the configured local development database. The older `docs/setup/SYSTEM_BOOTSTRAP_COMPLETION_REPORT.md` was not used as the current implementation baseline.

## Executive summary

- **System Bootstrap implementation: COMPLETE — 100% locally.** Django and SQL initialization are implemented, the SQL seed was run through the MySQL CLI, and complete canonical row snapshots matched on two separately migrated disposable MySQL databases.
- **Teammate delivery: PARTIALLY COMPLETE.** The local `ronald` branch is 43 commits ahead of its `origin/ronald` tracking ref. The latest implementation commit is local and has not been published; a fresh GitHub clone cannot yet retrieve this exact HEAD. This report-only task does not push it.
- **Django Superuser Authority Restoration: NOT STARTED — 0%.** Django Admin remains deliberately read-only for Workspace and access-control models. A framework superuser can inspect those records and change their own password; full Admin CRUD is not implemented.
- The owner's configured `ctug_workspace` database was inspected with read-only queries. It is not currently at the canonical bootstrap state; the differences are recorded below. No database rows were changed for this report.
- The report is new and uncommitted. No application source files were changed while producing it.

## 1. Repository status

| Item | Inspected state |
|---|---|
| Current branch | `ronald` |
| Latest local commit | `bbb6dc43cb0cb3cd1d65b7d5d6e01a1aa2268031` — `Complete workspace bootstrap initialization` |
| Upstream relationship | `ronald` is ahead of `origin/ronald` by 43 commits; no push or merge was performed. |
| Worktree before this report | Dirty only with `frontend/index.html` modified, `frontend/src/assets/favicon-round.png` untracked, and the older setup completion report untracked. |
| Worktree after this report | Those same unrelated changes remain, and this new report is untracked. No bootstrap implementation changes are pending. |

### Relevant commits

| Commit | Relevance |
|---|---|
| `bbb6dc43cb0cb3cd1d65b7d5d6e01a1aa2268031` | Completes the bootstrap, local feature provisioning path, reconciliation, SQL seed and setup guide. |
| `ee19497d6eeb83acef4756f9b73926bbeee15c19` | Introduced the reusable workspace bootstrap and SQL seed. |
| `2e38b93573adbe4a9b1f22568bc6483159168f77` | Introduced read-only Django framework-superuser administration. |
| `d34d80add3f519cbca557af3e9828bd45a7158d9` | Password strength policy; does not add Admin CRUD authority. |
| `0f94c410cc8a9d68e7774de1b3a83caf7fd2f464` | Password visibility controls; does not add Admin CRUD authority. |

### Bootstrap files modified by the latest implementation commit

| File | Change | Purpose |
|---|---|---|
| `backend/.env.example` | Modified | Enables the one-time first-Admin bootstrap in the local example profile. |
| `backend/apps/access_control/catalogue/canonical.py` | Modified | Defines full canonical configuration and the staged local foundation. |
| `backend/apps/access_control/framework_roles.py` | Modified | Validates authorized Technical Super Admin default bindings. |
| `backend/apps/access_control/management/commands/bootstrap_workspace.py` | Modified | Adds foundation, audited local provisioning, instructor listing, and protected elevation entry points. |
| `backend/apps/access_control/management/commands/generate_workspace_seed.py` | Modified | Generates SQL that reconciles metadata without reactivating inactive records. |
| `backend/apps/access_control/test_bootstrap_workspace.py` | Modified | Covers canonical initialization, parity, repeatability, rollback, local provisioning and role membership. |
| `backend/config/settings.py` | Modified | Gates first-Admin bootstrap to local DEBUG configuration. |
| `docs/setup/DEVELOPMENT_SETUP.md` | Modified | Documents fresh-clone setup, both initialization options and protected administrator flows. |
| `scripts/sql/workspace_seed.sql` | Modified/generated | MySQL seed generated from the canonical catalogue. |

### Existing files relevant to Django Admin authority

These are unchanged by the latest bootstrap commit and remain read-only:

- `backend/apps/accounts/framework_admin_readonly.py`
- `backend/apps/accounts/admin.py`
- `backend/apps/access_control/admin.py`
- `backend/apps/accounts/models.py`
- `backend/apps/accounts/test_framework_admin_readonly.py`
- `backend/apps/accounts/test_superuser_integration.py`

### Report artifact

`docs/reports/SYSTEM_BOOTSTRAP_AND_SUPERUSER_COMPLETION_REPORT.md` was created for this reporting task. It is untracked and was not committed.

### Bootstrap work-item status

| ID | Task | Status |
|---|---|---|
| SB-01 | Local feature activation | COMPLETE |
| SB-02 | First Admin initialization | COMPLETE |
| SB-03 | Technical Super Admin initialization | COMPLETE |
| SB-04 | Django and SQL equivalence | COMPLETE |
| SB-05 | SQL execution compatibility | COMPLETE |
| SB-06 | Development setup documentation | PARTIALLY COMPLETE (guide is complete; latest code is not available from the remote clone source) |
| SB-07 | Final verification | COMPLETE, with evidence limits listed in §7 |

## 2. System Bootstrap and Initialization

| ID | Status and implementation | Evidence | Remaining limitations |
|---|---|---|---|
| **SB-01 — Local feature activation** | **COMPLETE.** `bootstrap_workspace --provision-local-development --actor-account-id …` invokes the existing actor-attributed local provisioners, verifies their audit/readiness results, then the full seed supplies canonical definitions and mappings. | `test_local_development_foundation_and_audited_feature_provisioning` verifies readiness and feature-registry availability for applicant review/decisions, Account Directory, access control, academic configuration, enrollment verification, Instructor class lists, signatures, and v2.5–v2.7 role-management features. This test passed in the final 11-test focused run. | This is local-development activation, not production or LAN enablement. The audited provisioner requires a created Workspace Admin actor. Feature registry availability still depends on each feature's readiness checks and local environment prerequisites. |
| **SB-02 — First Admin initialization** | **COMPLETE.** Local DEBUG configuration can opt into the one-time `bootstrap_workspace_admin --apply` command. It authenticates an active, approved Django framework superuser and atomically creates a distinct approved Workspace Admin plus audit record. | The bootstrap integration test creates the Admin using the service, then verifies an Admin role assignment and preserved separation from the framework operator. `apps/accounts/test_admin_bootstrap.py` also contains isolated success/refusal/rollback cases. | It is one-time, local-only, disabled outside the example local opt-in, requires interactive operator authentication and cannot promote/reuse an existing applicant. |
| **SB-03 — Technical Super Admin initialization** | **COMPLETE.** The command lists eligible active, approved Instructors; protected elevation keeps Instructor, adds Admin if needed, and grants Technical Super Admin through the existing framework-operator mechanism. | The focused bootstrap integration test verifies the target's exact roles are Instructor, Admin and Technical Super Admin. It validates approved Technical Super Admin permission metadata/bindings from canonical catalogue data. | Elevation is not performed by SQL or by Django Admin. A designated framework operator, process-only allowlist, re-authentication and exact confirmation remain required. |
| **SB-04 — Django and SQL equivalence** | **COMPLETE.** Both initializers use the shared canonical catalogue. Metadata is reconciled; inactive roles/services/grants are not silently reactivated; custom roles and account override rows are outside the seed write set. | Two separately migrated disposable MySQL databases were initialized independently (Django vs. MySQL CLI seed). Ordered snapshots of role, service, permission and mapping identifiers/metadata matched byte-for-byte after canonical serialization. See §7. | Equivalence covers canonical catalogue rows; it does not claim that the SQL seed creates accounts, audit receipts, or protected role assignments. |
| **SB-05 — SQL execution compatibility** | **COMPLETE.** `scripts/sql/workspace_seed.sql` is MySQL 8.4 compatible, repeatable and transactional. Windows PowerShell instructions delegate `<` to `cmd.exe`; Workbench execution steps are documented. | MySQL CLI 8.4.13 executed the seed against a fresh migrated disposable DB with no SQL error. A repeat execution is covered by the bootstrap test. | The Workbench GUI instructions were documented but not manually exercised in the Workbench application. |
| **SB-06 — Development setup documentation** | **PARTIALLY COMPLETE.** The guide covers Windows, Python 3.13, MySQL 8.4, Node/Vite requirements, dependencies, environment configuration, migrations, initialization alternatives, first Admin, Instructor approval, Technical Super Admin and startup. | Documentation reviewed against the current commands and frontend lockfile engine requirement. | The guide is accurate for this local HEAD, but the commit is not on `origin/ronald` (local branch is ahead by 43 commits), so a fresh clone cannot obtain this exact implementation until it is shared. A clean-machine install was not observed. |
| **SB-07 — Final verification** | **COMPLETE.** Bootstrap, role-context and broader targeted regression evidence is available; Django system checks passed; SQL/Django snapshots matched. | Exact focused command and result are recorded in §7. A prior execution summary records 208 passing targeted tests, but its full command/output was not retained. | No full project test suite or clean-machine teammate installation is claimed. Superuser CRUD is not part of this bootstrap verification and remains unimplemented. |

## 3. Canonical system configuration

The current canonical adapter validates a fixed catalogue of six roles, ten services, 99 permission definitions and 112 default role-permission mappings. The identifier column below uses the stable canonical role/service/permission codes rather than database auto-increment IDs.

### System and optional catalogue roles

| Role identifier / display name | Description | Classification | Protected status | Default mappings |
| --- | --- | --- | --- | --- |
| Student | System role for student accounts. | Canonical system role | System-defined; not creatable/redefinable as a custom role | 19 |
| Instructor | System role for instructor accounts. | Canonical system role | System-defined; not creatable/redefinable as a custom role | 17 |
| Treasurer | Restricted system role for treasury accounts. | Canonical system role | System-defined; not creatable/redefinable as a custom role | 22 |
| Admin | Restricted system role for administrator accounts. | Canonical system role | Reserved/protected from ordinary role-management workflows | 35 |
| Technical Super Admin | Proposed technical governance operator; no automatic academic or financial access. | Canonical system role | Reserved/protected from ordinary role-management workflows | 16 |
| SSG Advisor | Optional Instructor responsibility for scoped read-only financial overview, approved reports and transaction history; Finance Monitor is the same responsibility. | Optional catalogue system role | System-defined; not creatable/redefinable as a custom role | 3 |

### System services

| Service identifier | Display name | Description | Permission definitions |
| --- | --- | --- | --- |
| accounts | Accounts and Profiles | Account identity, personal profiles and controlled school-account administration. | 12 |
| access_control | Access Control and Governance | Custom permission evaluation, delegated management, technical governance and security audit access. | 27 |
| academic | Academic Administration | Courses, school years, periods, sections, academic profiles and class advisers. | 11 |
| finance | SSG Finance | Organization fee schedules, payments, receipts, funds, expenses and exemptions. | 15 |
| clearance | School Clearance | Subject assignments, signatories, clearance requests, signatures and student clearance communication. | 13 |
| group_rating | Group Rating | Assigned rating sheets, criteria, leader invitations, groups, submissions and scores. | 10 |
| announcements | Campus Announcements | Official campus announcements with controlled authorship. | 3 |
| notifications | Announcement Read Tracking | Per-user announcement read state without a new generic notification store. | 2 |
| reports | Financial Reports | Draft generation and controlled access to period-based financial reports. | 6 |
| support | Public Help and Contact | Existing public help/contact content without a support-ticket or impersonation system. | 0 |

### Complete permission catalogue and default role access

Every canonical permission definition is listed below, including permissions with no default role assignment. The `Default roles` column shows the canonical mapping set for that permission.

| Permission identifier | Service | Definition/name | Permission description | Default roles |
| --- | --- | --- | --- | --- |
| academic.advisees.read | academic | Read assigned advisees | Read minimal student academic data only for sections currently assigned to the actor as class adviser. | Instructor |
| academic.advisers.manage | academic | Assign class advisers | Assign eligible approved instructors to sections; validate the unique section/adviser relationship. | Admin |
| academic.catalogue.read | academic | Read academic catalogue | Read courses, school years, periods and section definitions without student rosters. | Admin, Instructor, Student, Treasurer |
| academic.courses.manage | academic | Manage course definitions | Maintain approved course definitions and versioned curricula; published curriculum versions are immutable; preserve referenced historical records. | Admin |
| academic.enrollment_verifications.record | academic | Record official enrollment verification | Record or revoke official in-person enrollment evidence and verified historical gaps; no self-verification or Student onboarding confirmation. | Admin |
| academic.historical_participation.correct | academic | Correct missing historical participation | Create one missing evidenced Closed/Archived-semester participation with original fee and pending clearance; never by the evidence recorder; no rewriting existing records or reopening periods. | Admin |
| academic.periods.manage | academic | Manage school years and periods | Maintain school-year/semester dates, activation and section subject offerings with consistency and historical-data checks; instructor assignments require their separate permission. | Admin |
| academic.profile.self.read | academic | Read own academic profile | Read only the actor's user-linked academic_profile and its course/year/section/period context. | Student |
| academic.profiles.manage | academic | Manage student academic profiles | Maintain approved student academic status and section/year references; no role or credential changes. | Admin |
| academic.sections.manage | academic | Manage year and section definitions | Maintain course/year/section definitions without silently moving historical students or assignments. | Admin |
| academic.semester_onboarding.self.submit | academic | Submit own semester onboarding | Save and confirm own Active-semester onboarding; internal atomic participation, clearance and fee snapshots only; no signing or fee management. | Student |
| access_control.account_permissions.manage | access_control | Manage ordinary account overrides | Invoke trusted Grant/Deny/deactivation services only with separate approved service delegation and eligible targets. | Technical Super Admin |
| access_control.admin_assignments.manage | access_control | Manage school Admin assignments | Promote or remove another eligible Normal Admin through protected review, actor-impact and last-effective-operator safeguards. | Technical Super Admin |
| access_control.audit.read | access_control | Read access-control audit | Read security-change attribution and allowlisted snapshots; do not treat this as business-ledger or credential access. | Technical Super Admin |
| access_control.audit.school.read | access_control | Read school access audit | Read scoped ordinary school-account/assignment security changes; exclude protected governance detail and unrelated personal data. | Technical Super Admin |
| access_control.catalogue.initialize | access_control | Initialize reviewed catalogue | Reserved future command authority; separate initial attribution and exact approved manifest are prerequisites. | None |
| access_control.catalogue.read | access_control | Read permission catalogue | Read service/permission definitions and readiness metadata without exposing business records or secrets. | Technical Super Admin |
| access_control.delegate.academic | access_control | Delegate approved academic scope | Separately approved academic permission/recipient allowlist; no blanket access or automatic grant to X. | Technical Super Admin |
| access_control.delegate.announcements | access_control | Delegate approved announcement scope | Separately approved scope only; public-reader versus School Admin author roles must not be conflated. | None |
| access_control.delegate.clearance | access_control | Delegate approved clearance scope | Reserved service delegation; mixed signatory/student recipient policy is not representable as a broad current scope. | Technical Super Admin |
| access_control.delegate.finance | access_control | Delegate approved finance scope | Separately approved finance permission/recipient allowlist; no financial-record read authority. | None |
| access_control.delegate.group_rating | access_control | Delegate approved rating scope | Separately approved teaching-only subset; no automatic assessment or student-leader authority. | None |
| access_control.delegate.notifications | access_control | Delegate approved read-state scope | Separately approved own-read-state scope; does not authorize viewing another user's read state. | None |
| access_control.delegate.reports | access_control | Delegate approved report scope | Separately approved Treasurer draft-report subset; no finalization or unrestricted financial disclosure. | None |
| access_control.diagnostics.read | access_control | Read redacted technical diagnostics | Future read-only health/configuration checks with no passwords, tokens, request bodies or business-record dumps. | Technical Super Admin |
| access_control.effective_permissions.inspect | access_control | Inspect effective permissions | Inspect attributable account/role/permission identifiers and outcomes; exclude profile, finance and assessment bodies. | Technical Super Admin |
| access_control.governance_assignments.manage | access_control | Manage governance assignments | Reserved independently approved application Super Admin elevation/removal; no self-assignment or ordinary-role shortcut. | None |
| access_control.governance_grants.manage | access_control | Change protected governance grants | Reserved independently approved governance changes; never route through ordinary delegation services. | None |
| access_control.policy_settings.manage | access_control | Manage reviewed governance policy | Reserved versioned allowlisted access-policy changes; never arbitrary settings files, secret configuration or unreviewed service activation. | None |
| access_control.recovery.authorize | access_control | Authorize governed access recovery | Reserved independently verified in-band recovery approval; unavailable-operator recovery still requires a separate institutional ceremony. | None |
| access_control.role_assignments.ordinary.manage | access_control | Manage ordinary extra roles | Attach or remove approved Treasurer/SSG Advisor responsibilities for eligible other accounts; never assign Admin, governance or framework privilege. | Technical Super Admin |
| access_control.role_permissions.manage | access_control | Manage ordinary role permissions | Invoke trusted role-grant/revoke services only with separate approved service delegation and eligible targets. | Technical Super Admin |
| access_control.role_templates.protected.manage | access_control | Manage protected role templates | Reserved exact-delta changes to protected or actor-assigned templates with independent review and effective-operator checks. | None |
| access_control.roles.custom.manage | access_control | Manage custom ordinary roles | Create, edit, activate or deactivate custom ordinary roles and assign or revoke them for eligible other accounts; never system, protected or governance roles or permissions. | Technical Super Admin |
| access_control.school_access.inspect | access_control | Inspect school account access | Inspect eligible ordinary accounts' roles and permitted capability summaries; exclude protected technical records and secrets. | Technical Super Admin |
| access_control.services.activation.manage | access_control | Control service activation | Reserved activation/deactivation with outage and grant-impact review; ordinary permission mutation does not change Services. | None |
| access_control.technical_accounts.provision | access_control | Provision application governance operator | Reserved creation of a real named application governance operator through independently approved provisioning; never assign Django staff or superuser flags. | None |
| access_control.technical_accounts.recover | access_control | Recover application governance operator | Reserved independently verified recovery of an application governance operator under the protected recovery contract; never recover Django framework privileges. | None |
| accounts.authentication_events.governance.read | accounts | Read governance authentication events | Read approved redacted privileged authentication/security events; no credential, token, request-body or business-record access. | Technical Super Admin |
| accounts.authentication_events.school.read | accounts | Read school authentication events | Read redacted events for eligible school-account activity under an approved event-source and privacy contract. | Admin |
| accounts.profile.self.read | accounts | Read own profile | Read only the actor's identity/profile fields; never password hashes, reset tokens or sessions. | Admin, Instructor, Student, Technical Super Admin, Treasurer |
| accounts.profile.self.update | accounts | Update own personal names | Update own first, middle, last and suffix names; exclude school ID, roles, account status and credential changes. | Admin, Instructor, Student, Technical Super Admin, Treasurer |
| accounts.registration_requests.approve | accounts | Approve school registration | Approve another eligible Student/Instructor request through a future atomic approval/assignment service. | Admin |
| accounts.registration_requests.read | accounts | Review registration requests | Read Student/Instructor requests needed for school review; exclude privileged provisioning and secrets. | Admin |
| accounts.registration_requests.reject | accounts | Reject school registration | Reject another pending Student/Instructor request with bounded, appropriate review attribution. | Admin |
| accounts.school_accounts.activate | accounts | Reactivate approved school account | Reactivate another already Approved Student/Instructor account; never approve a Pending request implicitly. | Admin |
| accounts.school_accounts.provision | accounts | Provision restricted school operator | Reserved restricted Treasurer/School Admin provisioning; requires separate governance and attribution policy. | None |
| accounts.school_accounts.read | accounts | Read eligible school accounts | List approved school-account fields for authorized school duties; exclude credentials, governance operators and unrelated confidential records. | Admin |
| accounts.school_accounts.recover | accounts | Recover school account access | Reserved identity-verified recovery; no credential/token disclosure or bypass of privileged recovery. | None |
| accounts.school_accounts.suspend | accounts | Suspend ordinary school account | Suspend another Student/Instructor account; exclude reserved administrators and restricted provisioning. | Admin |
| announcements.create | announcements | Create official announcement | Create an attributable official school announcement; no invented Draft/audience/approval fields. | Admin |
| announcements.read | announcements | Read campus announcements | Read authorized official announcements; public publication is a separate explicit policy, not inferred from this grant. | Admin, Instructor, Student, Treasurer |
| announcements.update | announcements | Update official announcement | Correct official content under an approved authorship/history policy; preserve poster attribution. | Admin |
| clearance.assignments.self.read | clearance | Read own signatory assignments | Read only teaching, adviser and fixed/dynamic signatory assignments resolved to the actor. | Admin, Instructor, Treasurer |
| clearance.messages.self.read | clearance | Read own clearance messages | Read only messages for the actor's user_id; no inferred instructor-wide thread access. | Student |
| clearance.messages.send | clearance | Send routed clearance message | Reserved until recipient/thread/period privacy semantics can be enforced with the approved schema. | None |
| clearance.organization_requests.sign | clearance | Sign authorized organization clearance | Sign only for the actor's resolved fixed/adviser/Treasurer responsibility; deny vacant or ambiguous assignments. | Admin, Instructor, Treasurer |
| clearance.progress.read | clearance | Read school clearance progress | Read school operational clearance status summaries without signing, bypassing signatories or exposing signature images. | Admin |
| clearance.requests.assigned.read | clearance | Read assigned clearance requests | Read only students/requests for the actor's resolved current teaching or authorized signatory responsibility. | Admin, Instructor, Treasurer |
| clearance.requests.self.read | clearance | Read own clearance requests | Read only organization/subject requests belonging to the actor's user_id. | Student |
| clearance.requests.self.submit | clearance | Submit own clearance requests | Submit own eligible subject/signatory requests for a consistent active period; no duplicate or cross-section requests. | Student |
| clearance.signatories.manage | clearance | Manage signatory appointments | Maintain fixed/adviser appointments under the ERD's position rules; do not assign Treasurer roles implicitly. | Admin |
| clearance.signatures.self.manage | clearance | Manage own signing signature | Manage only the actor's active signature after signatory eligibility is established; never expose others' signature_data. | Admin, Instructor, Treasurer |
| clearance.subject_requests.sign | clearance | Sign assigned subject clearance | Sign only requests whose subject_teachers resolves to the actor and matches the student's section/period. | Instructor |
| clearance.subjects.manage | clearance | Manage subject catalogue | Maintain subjects and lecture/lab units; preserve referenced assignments and clearance history. | Admin |
| clearance.teaching_assignments.manage | clearance | Manage teaching assignments | Assign eligible instructors to subject/period/section combinations using the approved unique key. | Admin |
| finance.exemptions.manage | finance | Manage approved fee exemptions | Manage justified exemptions for other eligible students with explicit school approval and no self-benefit. | Admin |
| finance.expense_images.attach | finance | Attach expense evidence | Attach authorized evidence to an expense; require reviewed upload/storage/content controls. | Treasurer |
| finance.expenses.record | finance | Record expense | Record attributable expenses for an approved period under financial validation and retention rules. | Treasurer |
| finance.fee_schedule.manage | finance | Manage organization fee schedule | Maintain period fee amounts under approved rules; do not rewrite amounts used by historical payments. | Admin |
| finance.fee_schedule.read | finance | Read organization fee schedule | Read applicable period fee amounts without access to other students' payment records. | Admin, Student, Treasurer |
| finance.funds.record | finance | Record other funds | Record attributable non-fee funds for an approved period; preserve financial history. | Treasurer |
| finance.ledger.read | finance | Read finance working ledger | Read Treasurer payment/fund/expense detail needed for reconciliation, without granting mutation authority. | Treasurer |
| finance.monitoring.overview.read | finance | View financial monitoring overview | Read approved period aggregates for a valid Advisor appointment without identifying individual payer data or finance write access. | SSG Advisor |
| finance.monitoring.transactions.read | finance | View monitoring transaction history | Read approved redacted transaction-history fields for the Advisor period; exclude identifying detail, raw receipts/images and mutation rights. | SSG Advisor |
| finance.payments.read | finance | Read payment ledger | Read school organization-fee payments needed for Treasurer duties; exclude credentials and unrelated personal data. | Treasurer |
| finance.payments.record | finance | Record organization payment | Record attributable valid payments with amount/status/period invariants; no silent edit, void or deletion. | Treasurer |
| finance.payments.self.read | finance | Read own payments | Read only org_fee_payments linked to the actor's user_id and applicable receipt details. | Student |
| finance.receipts.issue | finance | Issue payment receipt | Issue a unique receipt for a valid payment with issuer attribution and duplicate-issuance policy. | Treasurer |
| finance.receipts.self.read | finance | Read own receipts | Read receipts only through payments belonging to the actor's user_id. | Student |
| finance.summary.read | finance | Read financial summary | Read approved period aggregates; do not expose student payment rows or raw receipt/signature images. | Admin, Treasurer |
| group_rating.criteria.manage | group_rating | Manage owned sheet criteria | Maintain criteria only for an owned eligible sheet, with stable ordering and scoring consistency. | Instructor |
| group_rating.groups.manage | group_rating | Manage own accepted leader group | Manage a group only through the actor's accepted leader invitation for the same sheet. | Student |
| group_rating.invitations.manage | group_rating | Manage leader invitations | Invite eligible students only to an owned sheet's class/period; enforce unique invitation and response rules. | Instructor |
| group_rating.invitations.self.respond | group_rating | Respond to own leader invitation | Read/respond only to invitations addressed to the actor's user_id; do not create an assignment by choosing a role label. | Student |
| group_rating.members.manage | group_rating | Manage own group members | Manage only an authorized leader's group roster; enforce same-sheet eligibility, unique membership and leader invariants. | Student |
| group_rating.results.assigned.read | group_rating | Read assigned class rating results | Read assessment results only for sheets owned through the actor's teaching assignment and approved assessment privacy rules. | Instructor |
| group_rating.results.self.read | group_rating | Read own rating result | Read the actor's approved own-result aggregate without disclosing co-rater identities or other students' results. | Student |
| group_rating.sheets.assigned.read | group_rating | Read assigned rating sheets | Read sheets only for the actor's actual subject_teachers assignments and permitted periods. | Instructor |
| group_rating.sheets.manage | group_rating | Manage assigned rating sheets | Create/change sheet Draft/Open/Closed state only for the actor's teaching assignment; enforce submission immutability. | Instructor |
| group_rating.submissions.self.manage | group_rating | Manage own rating submission | Draft/submit only as the actor's group_member rater; enforce group/sheet/criteria alignment, deadlines and no self-rating. | Student |
| notifications.read_state.self.mark | notifications | Mark own announcement read | Mark only the actor's own accessible announcement read, preserving the composite user/announcement primary key. | Admin, Instructor, Student, Treasurer |
| notifications.read_state.self.read | notifications | Read own announcement read state | Read only announcement-read rows for the actor's user_id and announcements the actor may access. | Admin, Instructor, Student, Treasurer |
| reports.financial.drafts.read | reports | Read finance draft reports | Read working Draft reports for Treasurer reconciliation without granting finalization. | Treasurer |
| reports.financial.export | reports | Export approved financial report | Reserved until report-content minimization, disclosure, export and retention policies are approved. | None |
| reports.financial.final.read | reports | Read finalized financial reports | Read approved Final report aggregates and authorized report content; no raw student payment or signature-image access. | Admin, Treasurer |
| reports.financial.finalize | reports | Finalize financial report | Reserved until maker/checker, attributable finalization, immutable source snapshot and retention rules are approved. | None |
| reports.financial.generate | reports | Generate finance draft report | Generate attributable Draft reports with validated period totals and Expense/Fund references. | Treasurer |
| reports.monitoring.financial.read | reports | View monitoring financial reports | Read a minimized approved Final-report projection for the Advisor appointment; exclude Draft, generation, finalization and export. | SSG Advisor |

### Complete default role-permission mapping list

This table enumerates all canonical `(role, permission)` pairs (112 rows).

| Role identifier | Permission identifier |
| --- | --- |
| Admin | academic.advisers.manage |
| Admin | academic.catalogue.read |
| Admin | academic.courses.manage |
| Admin | academic.enrollment_verifications.record |
| Admin | academic.historical_participation.correct |
| Admin | academic.periods.manage |
| Admin | academic.profiles.manage |
| Admin | academic.sections.manage |
| Admin | accounts.authentication_events.school.read |
| Admin | accounts.profile.self.read |
| Admin | accounts.profile.self.update |
| Admin | accounts.registration_requests.approve |
| Admin | accounts.registration_requests.read |
| Admin | accounts.registration_requests.reject |
| Admin | accounts.school_accounts.activate |
| Admin | accounts.school_accounts.read |
| Admin | accounts.school_accounts.suspend |
| Admin | announcements.create |
| Admin | announcements.read |
| Admin | announcements.update |
| Admin | clearance.assignments.self.read |
| Admin | clearance.organization_requests.sign |
| Admin | clearance.progress.read |
| Admin | clearance.requests.assigned.read |
| Admin | clearance.signatories.manage |
| Admin | clearance.signatures.self.manage |
| Admin | clearance.subjects.manage |
| Admin | clearance.teaching_assignments.manage |
| Admin | finance.exemptions.manage |
| Admin | finance.fee_schedule.manage |
| Admin | finance.fee_schedule.read |
| Admin | finance.summary.read |
| Admin | notifications.read_state.self.mark |
| Admin | notifications.read_state.self.read |
| Admin | reports.financial.final.read |
| Instructor | academic.advisees.read |
| Instructor | academic.catalogue.read |
| Instructor | accounts.profile.self.read |
| Instructor | accounts.profile.self.update |
| Instructor | announcements.read |
| Instructor | clearance.assignments.self.read |
| Instructor | clearance.organization_requests.sign |
| Instructor | clearance.requests.assigned.read |
| Instructor | clearance.signatures.self.manage |
| Instructor | clearance.subject_requests.sign |
| Instructor | group_rating.criteria.manage |
| Instructor | group_rating.invitations.manage |
| Instructor | group_rating.results.assigned.read |
| Instructor | group_rating.sheets.assigned.read |
| Instructor | group_rating.sheets.manage |
| Instructor | notifications.read_state.self.mark |
| Instructor | notifications.read_state.self.read |
| SSG Advisor | finance.monitoring.overview.read |
| SSG Advisor | finance.monitoring.transactions.read |
| SSG Advisor | reports.monitoring.financial.read |
| Student | academic.catalogue.read |
| Student | academic.profile.self.read |
| Student | academic.semester_onboarding.self.submit |
| Student | accounts.profile.self.read |
| Student | accounts.profile.self.update |
| Student | announcements.read |
| Student | clearance.messages.self.read |
| Student | clearance.requests.self.read |
| Student | clearance.requests.self.submit |
| Student | finance.fee_schedule.read |
| Student | finance.payments.self.read |
| Student | finance.receipts.self.read |
| Student | group_rating.groups.manage |
| Student | group_rating.invitations.self.respond |
| Student | group_rating.members.manage |
| Student | group_rating.results.self.read |
| Student | group_rating.submissions.self.manage |
| Student | notifications.read_state.self.mark |
| Student | notifications.read_state.self.read |
| Technical Super Admin | access_control.account_permissions.manage |
| Technical Super Admin | access_control.admin_assignments.manage |
| Technical Super Admin | access_control.audit.read |
| Technical Super Admin | access_control.audit.school.read |
| Technical Super Admin | access_control.catalogue.read |
| Technical Super Admin | access_control.delegate.academic |
| Technical Super Admin | access_control.delegate.clearance |
| Technical Super Admin | access_control.diagnostics.read |
| Technical Super Admin | access_control.effective_permissions.inspect |
| Technical Super Admin | access_control.role_assignments.ordinary.manage |
| Technical Super Admin | access_control.role_permissions.manage |
| Technical Super Admin | access_control.roles.custom.manage |
| Technical Super Admin | access_control.school_access.inspect |
| Technical Super Admin | accounts.authentication_events.governance.read |
| Technical Super Admin | accounts.profile.self.read |
| Technical Super Admin | accounts.profile.self.update |
| Treasurer | academic.catalogue.read |
| Treasurer | accounts.profile.self.read |
| Treasurer | accounts.profile.self.update |
| Treasurer | announcements.read |
| Treasurer | clearance.assignments.self.read |
| Treasurer | clearance.organization_requests.sign |
| Treasurer | clearance.requests.assigned.read |
| Treasurer | clearance.signatures.self.manage |
| Treasurer | finance.expense_images.attach |
| Treasurer | finance.expenses.record |
| Treasurer | finance.fee_schedule.read |
| Treasurer | finance.funds.record |
| Treasurer | finance.ledger.read |
| Treasurer | finance.payments.read |
| Treasurer | finance.payments.record |
| Treasurer | finance.receipts.issue |
| Treasurer | finance.summary.read |
| Treasurer | notifications.read_state.self.mark |
| Treasurer | notifications.read_state.self.read |
| Treasurer | reports.financial.drafts.read |
| Treasurer | reports.financial.final.read |
| Treasurer | reports.financial.generate |

### Technical Super Admin default permissions

These are the 16 canonical default permissions bound to Technical Super Admin; protected configuration validates their metadata and exact role bindings.

| Permission identifier | Service | Definition/name | Description |
| --- | --- | --- | --- |
| access_control.account_permissions.manage | access_control | Manage ordinary account overrides | Invoke trusted Grant/Deny/deactivation services only with separate approved service delegation and eligible targets. |
| access_control.admin_assignments.manage | access_control | Manage school Admin assignments | Promote or remove another eligible Normal Admin through protected review, actor-impact and last-effective-operator safeguards. |
| access_control.audit.read | access_control | Read access-control audit | Read security-change attribution and allowlisted snapshots; do not treat this as business-ledger or credential access. |
| access_control.audit.school.read | access_control | Read school access audit | Read scoped ordinary school-account/assignment security changes; exclude protected governance detail and unrelated personal data. |
| access_control.catalogue.read | access_control | Read permission catalogue | Read service/permission definitions and readiness metadata without exposing business records or secrets. |
| access_control.delegate.academic | access_control | Delegate approved academic scope | Separately approved academic permission/recipient allowlist; no blanket access or automatic grant to X. |
| access_control.delegate.clearance | access_control | Delegate approved clearance scope | Reserved service delegation; mixed signatory/student recipient policy is not representable as a broad current scope. |
| access_control.diagnostics.read | access_control | Read redacted technical diagnostics | Future read-only health/configuration checks with no passwords, tokens, request bodies or business-record dumps. |
| access_control.effective_permissions.inspect | access_control | Inspect effective permissions | Inspect attributable account/role/permission identifiers and outcomes; exclude profile, finance and assessment bodies. |
| access_control.role_assignments.ordinary.manage | access_control | Manage ordinary extra roles | Attach or remove approved Treasurer/SSG Advisor responsibilities for eligible other accounts; never assign Admin, governance or framework privilege. |
| access_control.role_permissions.manage | access_control | Manage ordinary role permissions | Invoke trusted role-grant/revoke services only with separate approved service delegation and eligible targets. |
| access_control.roles.custom.manage | access_control | Manage custom ordinary roles | Create, edit, activate or deactivate custom ordinary roles and assign or revoke them for eligible other accounts; never system, protected or governance roles or permissions. |
| access_control.school_access.inspect | access_control | Inspect school account access | Inspect eligible ordinary accounts' roles and permitted capability summaries; exclude protected technical records and secrets. |
| accounts.authentication_events.governance.read | accounts | Read governance authentication events | Read approved redacted privileged authentication/security events; no credential, token, request-body or business-record access. |
| accounts.profile.self.read | accounts | Read own profile | Read only the actor's identity/profile fields; never password hashes, reset tokens or sessions. |
| accounts.profile.self.update | accounts | Update own personal names | Update own first, middle, last and suffix names; exclude school ID, roles, account status and credential changes. |

### Difference from the owner's current local development database

A read-only query of the configured `ctug_workspace` database found the following snapshot. These are differences from the canonical catalogue, not changes made by this report.

| Catalogue aspect | Current local database | Canonical | Difference |
|---|---:|---:|---|
| Canonical roles | 6 present (all active), plus custom `OJT` | 6 | No missing canonical role; custom role is preserved. |
| Services | 5 present | 10 | Missing `announcements`, `group_rating`, `notifications`, `reports`, and `support`. |
| Permission definitions | 30 present | 99 | 69 canonical definitions missing; no extra permission definitions or metadata mismatches were found. |
| Canonical active role-permission pairs | 35 present | 112 | 77 expected pairs missing. |
| Additional active mappings | 4 | 0 canonical extras | Two noncanonical pairs on Student (`clearance.assignments.self.read`, `clearance.signatures.self.manage`) plus two custom `OJT` mappings (`academic.catalogue.read`, `academic.profile.self.read`). |
| Inactive canonical roles/services/grants | None found | Preserved if present | No inactive canonical row was observed in this snapshot. |
| Canonical role/service/permission metadata | No mismatches found among present definitions | Canonical metadata | Existing present metadata matches. |

The bootstrap does not reconcile by deleting the `OJT` role or its assignments, and does not remove/overwrite account-specific Allow/Deny overrides. The SQL and Django initialization paths touch catalogue definitions and role-permission defaults only.

## 4. Django Superuser Authority Restoration

### Status: NOT STARTED — 0%

No commit through the current HEAD removes the read-only Django Admin policy or adds full framework-superuser CRUD. The current implementation is intentionally a **read-only inspection interface**, not a restored full-authority Django Admin.

#### Current authority and behavior

- `FrameworkSuperuserReadOnlyAdmin` allows model viewing only when the account is authenticated, active, staff and a Django framework superuser. Its add, change and delete methods always return `False`, and its bulk actions are disabled.
- `Account.has_perm()` delegates to the Workspace HDAC evaluator even when `is_superuser=True`; object-specific permissions return `False`. `Account.has_module_perms()` always returns `False`. A Django framework superuser therefore does not receive an implicit Workspace permission bypass.
- The nine Workspace/access-control model admins expose read-only fields. Account secrets/password hashes, reset tokens and audit JSON/reason fields are not exposed in those Admin forms.
- The Django built-in `auth.Group` admin is registered by Django but does not acquire Workspace permissions through `Account.has_module_perms()`.
- Password change is available to the authenticated framework operator for their own framework account through Django Admin's password-change view and the Workspace password policy. This is not a general account-password reset/edit facility.
- `createsuperuser`, `bootstrap_workspace_admin`, `configure_workspace_roles` and `bootstrap_workspace` remain distinct management-command workflows. Role/permission governance continues to use the protected, audited command/services; it is not editable through Django Admin.
- A framework superuser is not a Workspace Technical Super Admin. First-Admin bootstrap creates a separate account; Technical Super Admin elevation targets an eligible Instructor and the role-management implementation rejects framework superuser targets.
- Ordinary Workspace authorization remains HDAC-based: selected-role scope is enforced and explicit Deny continues to override effective access.

#### Django Admin model-by-model CRUD capability

`R` means read/view. `C`, `U`, and `D` mean create/add, update/change, and delete. The Workspace model rows below are restricted by the custom read-only admin base; `auth.Group` uses Django's built-in admin and receives no module/model permission from this custom Account backend.

| Registered model | Create | Read | Update | Delete | Current Admin notes |
|---|---:|---:|---:|---:|---|
| `accounts.Account` | No | Yes, for active framework superuser | No | No | Account identifier and selected non-secret fields only; all displayed fields are read-only. |
| `accounts.UserProfile` | No | Yes, for active framework superuser | No | No | All registered fields are read-only. |
| `access_control.Role` | No | Yes, for active framework superuser | No | No | Canonical/custom role metadata is inspection-only here. |
| `access_control.AccountRole` | No | Yes, for active framework superuser | No | No | Assignment fields are read-only; use protected role workflows. |
| `access_control.Service` | No | Yes, for active framework superuser | No | No | Service metadata is inspection-only. |
| `access_control.Permission` | No | Yes, for active framework superuser | No | No | Permission definitions are inspection-only. |
| `access_control.RolePermission` | No | Yes, for active framework superuser | No | No | Default grants are inspection-only. |
| `access_control.AccountPermission` | No | Yes, for active framework superuser | No | No | Account-specific override rows are inspection-only in Admin. |
| `access_control.AccessAuditLog` | No | Yes, for active framework superuser | No | No | Read-only; sensitive JSON old/new values and free-form reason are omitted. |
| `auth.Group` | No | No | No | No | Django built-in registration; Workspace `Account.has_module_perms()` returns false and no Django Group CRUD authority is supplied. |

Thus **all registered Workspace model records/fields remain read-only in Django Admin**. Account creation/editing, another account's password management, role/permission CRUD, and Technical Super Admin grant/revocation are not provided as Django Admin CRUD operations. Separate approved endpoints/commands may perform their own scoped operations.

#### Evidence for this status

- `accounts/test_framework_admin_readonly.py` contains assertions that the framework superuser cannot add/change/delete the nine registered Workspace models. This is source-level test evidence; execution of that test file is **not recorded** in the available final test output.
- `accounts/test_superuser_integration.py` contains tests for framework login, self-password change, no Workspace-role inheritance and denial of ordinary account access to `/admin/`. Its execution is **not recorded** in the available final test output.
- No CRUD-success test or implementation was found. Consequently, this report does not claim Superuser CRUD restoration.

## 5. Teammate setup — Option A (Django bootstrap)

The following sequence reflects the current setup guide. Use a **new local development database**, not a database containing operational data. **Distribution caveat:** the exact HEAD documented here is local-only (`ronald` is ahead of `origin/ronald` by 43 commits). A fresh clone from GitHub will not receive this exact implementation until the commit is made available; no push is performed by this report.

### Clone and install

```powershell
git clone https://github.com/boyax18/CTU-G_Workspace.git
cd CTU-G_Workspace
git switch ronald
git pull --ff-only

cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r requirements-security.txt
python -m pip install -r requirements-registration.txt
python -m pip install -r requirements-outbox.txt
Copy-Item .env.example .env
```

Requirements documented in the repository: Windows 10/11, Python 3.13, MySQL 8.4, Node.js 22.12+ (Vite engine range `^20.19.0 || >=22.12.0`), npm 11, React/Vite from the lockfile. Generate a private Django secret and a separate 32-byte outbox key, then set them and local database connection values in `backend\.env`. Do not commit credentials.

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
python -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
```

Install the frontend dependencies:

```powershell
cd ..\frontend
npm ci
npm run build
```

### Create a fresh local MySQL database

Run in MySQL Workbench or as a local MySQL administrator; substitute a private local password:

```sql
CREATE DATABASE ctug_workspace
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
CREATE USER 'ctug_dev'@'localhost' IDENTIFIED BY 'replace-with-a-private-local-password';
GRANT ALL PRIVILEGES ON ctug_workspace.* TO 'ctug_dev'@'localhost';
FLUSH PRIVILEGES;
```

Set `DB_NAME=ctug_workspace`, `DB_USER=ctug_dev`, `DB_PASSWORD`, `DB_HOST=127.0.0.1`, and `DB_PORT=3306` in `backend\.env`. The local `.env.example` sets `WORKSPACE_FIRST_ADMIN_BOOTSTRAP_ENABLED=1`; the setting only enables the guarded first-Admin operation in local DEBUG.

### Migrate, initialize, and create the first Admin

```powershell
cd ..\backend
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --local-development-foundation
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py bootstrap_workspace_admin --apply
```

At the last command, authenticate as the framework superuser, enter a **new** Workspace Admin CTU-G ID/email/password and confirm the exact phrase. The framework superuser remains separate and has no Workspace role.

### Activate local features and finish the catalogue

Use the new Admin account's numeric database `account_id`:

```powershell
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --provision-local-development --actor-account-id <admin-database-account-id>
.\.venv\Scripts\python.exe manage.py bootstrap_workspace
```

The first command runs local audited provisioners; the second installs/reconciles the complete canonical catalogue.

### Register and elevate an Instructor

From the repository root, start the local app in a separate PowerShell window:

```powershell
.\Start-CTUG-LAN.ps1 -Local
```

Register an Instructor through the application and approve that registration through the normal Admin review workflow. In another backend PowerShell window:

```powershell
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --list-eligible-instructors
```

Use the approved Instructor's numeric `account_id`, not the public CTU-G ID, for protected elevation:

```powershell
$env:WORKSPACE_ROLE_CONFIGURATION_OPERATORS = "<framework-superuser-CTU-G-ID>"
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --technical-super-admin-id <instructor-database-account-id>
Remove-Item Env:\WORKSPACE_ROLE_CONFIGURATION_OPERATORS
```

The designated framework operator re-authenticates and confirms the operation. Instructor is retained; Admin is added if needed; Technical Super Admin is granted. The allowlist is process-only and must not be stored in `.env`.

### Verify and start

From the repository root:

```powershell
.\Start-CTUG-LAN.ps1 -Local -CheckOnly
.\Start-CTUG-LAN.ps1 -Local
```

`Start-CTUG-LAN.ps1 -Local` is loopback-only local mode. SMTP is optional and disabled by default; real email delivery requires the teammate's own credentials and explicit configuration.

## 6. Teammate setup — Option B (MySQL SQL seed)

Use the same clone, dependency, environment, new-database, migration, foundation, framework-superuser and first-Admin steps in §5. The SQL option replaces the final Django catalogue command; it does **not** replace audited feature provisioning, account creation or protected role elevation.

Run actor-attributed local feature provisioning first:

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --provision-local-development --actor-account-id <admin-database-account-id>
```

### MySQL Workbench

1. Open `scripts/sql/workspace_seed.sql`.
2. Select `ctug_workspace` as the default schema.
3. Execute the complete script and confirm that it finishes without SQL errors.

### MySQL CLI from Windows PowerShell

PowerShell does not use Bash-style `<` redirection for native commands. From the repository root, use `cmd.exe`:

```powershell
cmd.exe /c "mysql --user=ctug_dev --password ctug_workspace < scripts\sql\workspace_seed.sql"
```

Enter the local MySQL password when prompted. The same seed can be executed in MySQL Workbench. After SQL initialization, use the same Instructor registration/approval, `--list-eligible-instructors`, protected Technical Super Admin command and `Start-CTUG-LAN.ps1 -Local` steps in §5.

Regenerate the seed after canonical definitions change:

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py generate_workspace_seed
```

### Equivalence statement

The two methods produce identical canonical role/service/permission/mapping rows when applied to separately migrated fresh databases. This was verified by comparing full ordered row snapshots, not only counts. They produce equivalent supported local feature environments **when both use the same audited Django feature-provisioning prerequisites**. The SQL file alone is not standalone: it does not run migrations, create an Admin account, provision actor-attributed feature receipts, assign an application role to an account, or elevate Technical Super Admin.

## 7. Testing evidence

### Exact final focused test invocation

Executed from `backend` against `config.test_settings`, whose test runner creates a uniquely named disposable MySQL database:

```powershell
.\.venv\Scripts\python.exe manage.py test apps.access_control.test_bootstrap_workspace apps.access_control.test_wf0301_d113_role_context --settings=config.test_settings --verbosity=2
```

Result:

```text
Found 11 test(s).
Ran 11 tests in 9.533s
OK
System check identified no issues (0 silenced).
```

The 11 passing tests covered bootstrap completeness/repeatability/custom-role retention, local foundation and audited feature provisioning, canonical metadata reconciliation without reactivation, injected Django/SQL rollback, SQL/Django row equality in the test database, canonical totals, selected-role isolation and explicit-Deny precedence. There were **11 passed, 0 failed, 0 skipped**.

### Other available executed evidence

| Check | Command/evidence | Result and limits |
|---|---|---|
| Broader targeted regression run | A prior execution summary records 208 passing tests, covering bootstrap, first-Admin, Technical Super Admin, authorization/Deny, mutation, v2.5–v2.7 and feature-registry regressions. | **208 passed** is recorded. The exact full command and per-module output were not retained in the available execution record; no failure/skip breakdown is claimed here. |
| Django system check | `.\.venv\Scripts\python.exe manage.py check` | `System check identified no issues (0 silenced).` |
| SQL generation | `.\.venv\Scripts\python.exe manage.py generate_workspace_seed` | Output: `Generated ...\scripts\sql\workspace_seed.sql with 6 roles, 10 services, 99 permissions and 112 mappings.` |
| Fresh SQL/Django comparison | Two separately migrated disposable MySQL 8.4 databases; full ordered snapshots included role descriptions/activity, service metadata/activity, permission code/service/name/module/action/description and role-permission activity/granter. Seed was executed using MySQL CLI. | Exact canonical snapshot SHA-256 equality: `cec33f8d1c4193c92a599a24398618780f2c3ae9e4ac8c0b171d2795fa5dc531`; 6 roles, 10 services, 99 permissions, 112 mappings. CLI execution passed. Disposable comparison databases were removed. |
| MySQL server queried through CLI | `mysql --execute="SELECT VERSION()"` | Server reported `8.4.13`. |
| Owner database comparison | Django ORM `SELECT` queries only, against `ctug_workspace`. | Read-only; current differences are summarized in §3. |

### Evidence not established

- The 208-test run's exact shell invocation and raw output are unavailable; it is reported as prior session execution evidence, not as a newly rerun suite.
- `accounts/test_framework_admin_readonly.py` and `accounts/test_superuser_integration.py` were inspected but their execution is not in the retained final test output. The former asserts that superuser add/change/delete are denied; neither demonstrates successful CRUD restoration.
- The MySQL Workbench GUI was not directly exercised. The MySQL CLI was.
- A clean-machine clone/startup and complete interactive teammate onboarding were not run as an end-to-end deployment test.
- No Django framework-superuser CRUD operation was executed; the current implementation denies these writes.

## 8. Data integrity

| Claim | Evidence/status |
|---|---|
| Owner's `ctug_workspace` remained unchanged during testing | **Confirmed for this implementation/testing work.** The owner database was queried read-only for the report. Fresh SQL/Django parity and automated integration tests used disposable databases. |
| Existing accounts and personal records were preserved | Seed generation and bootstrap write only role, service, permission and role-permission catalogue tables; the SQL seed contains no account/profile/password data. First-Admin tests use synthetic disposable test accounts. |
| Credentials/secrets excluded from seed | **Confirmed by source inspection.** No credentials, account passwords/hashes, reset tokens or personal records are seeded. |
| Custom roles preserved | **Tested.** Bootstrap integration tests preserve a custom `OJT`/test role; current local `OJT` role and its two mappings remain present. |
| Account-specific overrides preserved | The seed/bootstrap write set does not modify `AccountPermission` override rows. The role-context regression tests exercise explicit Deny behavior; a separate snapshot test of every owner override was not performed. |
| Ordinary Workspace authorization preserved | The focused selected-role and explicit-Deny tests passed; the account permission methods still delegate to HDAC rather than bypassing it for framework superusers. |
| Production/LAN configuration unchanged | Latest bootstrap commit adds only a local DEBUG-gated first-Admin setting and local-only initialization gates; no production/LAN activation rule or migration was changed by that commit. |
| Database schema/migrations unchanged | Latest bootstrap commit contains no migration files or schema changes. |
| Unrelated repository changes preserved | `frontend/index.html`, the untracked favicon and the older setup report were left untouched and uncommitted. |

## 9. Final completion summary

| Task ID | Task title | Completion status | Supporting evidence | Remaining genuine blockers/limits |
|---|---|---|---|---|
| SB-01 | Local feature activation | COMPLETE | Audited local provisioners; readiness checks and available-feature assertions in the passing bootstrap integration test. | Requires local approved Admin actor and each feature's readiness prerequisites. |
| SB-02 | First Admin initialization | COMPLETE | One-time local command and atomic audit-backed service; covered in integration test. | Local DEBUG opt-in, distinct framework operator, and one-time-only semantics. |
| SB-03 | Technical Super Admin initialization | COMPLETE | Eligible-Instructor command and protected elevation; integration test verifies Instructor + Admin + Technical Super Admin. | Requires approved Instructor and designated framework operator; not an Admin CRUD operation. |
| SB-04 | Django/SQL equivalence | COMPLETE | Separate fresh MySQL databases; exact ordered snapshot hash match. | Catalogue parity does not imply SQL alone performs provisioning/account workflows. |
| SB-05 | SQL execution compatibility | COMPLETE | SQL seed executed through MySQL 8.4.13 CLI; Windows PowerShell command documented. | Workbench UI was not manually tested. |
| SB-06 | Development setup documentation | PARTIALLY COMPLETE | Updated setup guide at `docs/setup/DEVELOPMENT_SETUP.md`; commands align with the local implementation. | Current implementation commit is not on `origin/ronald`; a fresh remote clone cannot yet install this exact HEAD. |
| SB-07 | Final verification | COMPLETE | 11/11 final focused tests, recorded broader 208-pass run, clean Django system check, MySQL parity evidence. | Broad test command/output not retained; no full project suite claim. |
| SA-01 | Restore full Django Superuser CRUD authority | NOT STARTED | Current source explicitly denies Admin add/change/delete; no implementation commit or successful CRUD test found. | Full Admin authority restoration remains unimplemented. |

### Separate verdicts

The percentages below measure implementation state; the verdict also accounts for whether a teammate can obtain the implementation from the documented fresh-clone source.

1. **System Bootstrap and Initialization — 100% implemented locally; PARTIALLY COMPLETE for teammate delivery.** Both catalogue initialization methods work and have exact row-level parity evidence; first-Admin and protected Technical Super Admin workflows and local feature provisioning are implemented and covered by available tests. The owner’s local DB remains noncanonical until the documented initialization/provisioning sequence is run; it was intentionally not modified. The latest code is not yet available from the remote clone source.
2. **Django Superuser Authority Restoration — NOT STARTED (0%).** Django Admin remains a read-only inspection surface for Workspace models. Framework superuser self-password change and protected management commands exist, but general Account/Role/Permission CRUD, arbitrary password management, and Admin-based Technical Super Admin grant/revocation are not implemented or verified.

**Report file:** `docs/reports/SYSTEM_BOOTSTRAP_AND_SUPERUSER_COMPLETION_REPORT.md`
**Report is uncommitted. No source code or database records were changed while creating it.**

