# CTU-G Workspace — System Bootstrap Completion Report

**Review basis:** committed source at HEAD `0083fbe`, the two bootstrap tests executed on a disposable MySQL test database, read-only inspection of the owner’s local `ctug_workspace`, and the repository’s catalogue and feature-registry source.

## 1. Implementation status

**Estimated completion: 65% — PARTIALLY COMPLETE.** The shared catalogue, Django command, SQL file and setup guide exist. The clean-database row counts were exercised, but several requirements—particularly feature activation, first-Admin readiness, protected elevation, exact Option A/Option B equivalence, and regression behavior—were not fully implemented or verified.

### Completed

- Added a canonical configuration adapter based on the validated catalogue v2.7.
- Added a repeatable `bootstrap_workspace` command and a SQL seed generated from that same adapter.
- Seeded canonical definitions and default role-permission mappings in disposable test-database runs.
- Added basic tests for initialization counts, repeat execution, and custom-role preservation.
- Added setup documentation and replaced example environment secrets with placeholders.
- Inspected the owner’s database read-only and compared its definitions with the catalogue.

### Partially completed

- Initialization creates **six catalogue roles**: the five requested roles plus SSG Advisor. The database model has no explicit `is_system` or `is_protected` field, so those classifications are not stored as role metadata.
- Local feature switches and launcher configuration are **not initialized** by either method.
- Technical Super Admin assignment calls the existing protected role mechanism, but this task did **not** test the grant path. The first-Admin procedure is documented but requires runtime conditions not established by the guide.
- Tests exercised both methods on the MySQL 8.4.13 test server, but did not compare every persisted definition and mapping from two separately created databases.
- Some existing-record conflict states can leave the methods with different results.

### Unimplemented or unverified requirements

- Automatic local-development feature activation and matching of the owner’s effective feature availability.
- Executed Technical Super Admin elevation, first-Admin bootstrap, Instructor/Admin/Technical membership verification, and failure/rollback scenarios.
- Executed regression tests for selected-role enforcement, Explicit Deny precedence, and existing authorization behavior.
- Exact row-by-row equivalence validation between SQL and Django on separate disposable databases.
- Comprehensive SQL failure/rollback behavior and direct MySQL CLI or Workbench execution.

### Current branch and worktree

- **Branch:** `ronald`
- **HEAD:** `0083fbe`
- **Ahead of `origin/ronald`:** 41 commits
- **Working tree:** not clean. Existing staged changes include `docs/design/COMPONENTS.md` and multiple frontend password-input files; `frontend/src/assets/favicon-round.png` is untracked. These are not part of the bootstrap implementation commit and were not altered for this report.

## 2. Created and modified files

| File | Change | Purpose |
|---|---|---|
| [README.md](../../README.md) | Modified | Links to the development setup guide. |
| [backend/.env.example](../../backend/.env.example) | Modified | Replaces owner-specific values with local placeholders and disables SMTP delivery by default. |
| [canonical.py](../../backend/apps/access_control/catalogue/canonical.py) | Created | Validates and exposes v2.7 roles, services, permissions and default mappings. |
| [bootstrap_workspace.py](../../backend/apps/access_control/management/commands/bootstrap_workspace.py) | Created | Django bootstrap, dry run, eligible-Instructor listing, and protected elevation entry point. |
| [generate_workspace_seed.py](../../backend/apps/access_control/management/commands/generate_workspace_seed.py) | Created | Generates the SQL seed from canonical catalogue data. |
| [test_bootstrap_workspace.py](../../backend/apps/access_control/test_bootstrap_workspace.py) | Created | Tests Django repeatability/custom-role retention and SQL-seed totals/repeatability. |
| [workspace_seed.sql](../../scripts/sql/workspace_seed.sql) | Created | MySQL seed generated from the canonical adapter. |
| [DEVELOPMENT_SETUP.md](DEVELOPMENT_SETUP.md) | Created | Setup, initialization, startup, verification and troubleshooting guide. |

**No migrations or database schema changes were added.** Implementation files were first committed in `ee19497`; subsequent commits normalized the SQL path and restored an unrelated script. Final HEAD is `0083fbe`.

## 3. Database initialization

The initializers touch these tables:

| Table | Purpose | Canonical records | Duplicate prevention / foreign keys |
|---|---|---:|---|
| `roles` | Canonical role names and descriptions | 6 | Django `get_or_create` by unique `role_name`; SQL unique-key upsert. Numeric IDs are auto-generated. |
| `services` | System service catalogue | 10 | Django `get_or_create` by unique `service_code`; SQL unique-key upsert. |
| `permissions` | Permission definitions | 99 | Django `get_or_create` by unique `permission_code`; SQL unique-key upsert. Service FK is found by `service_code`. |
| `role_permissions` | Default role grants | 112 | Unique role/permission constraint; Django `get_or_create`; SQL resolves by `role_name` and `permission_code`. |
| `account_roles` | Account role membership, only through protected elevation | Not seeded | Existing protected role-assignment code creates rows and audit evidence; no account IDs are copied into the SQL seed. |
| `access_audit_logs` | Protected role-change audit evidence | Not seeded by catalogue initialization | Existing protected mechanism records role-change receipts. The catalogue bootstrap and SQL seed do not create audit receipts for their seed rows. |

Neither method disables foreign keys. The SQL seed includes `START TRANSACTION` and `COMMIT`, uses canonical keys to resolve foreign keys, and contains no account or operational-history inserts.

## 4. System roles

The five requested role names are present in the canonical catalogue. SSG Advisor is also included because it is in catalogue v2.7.

| Owner-local `role_id` | Role name | Classification in catalogue/code | Protected status |
|---:|---|---|---|
| 1 | Student | Canonical role | Reserved role name; no explicit protection column. |
| 2 | Instructor | Canonical role | Reserved role name; no explicit protection column. |
| 3 | Treasurer | Canonical role | Reserved role name; role assignment is governed by existing role-assignment mechanisms. |
| 4 | Admin | Canonical role | Protected assignment path in existing role-management code. |
| 5 | Technical Super Admin | Canonical framework-only role | Assignment requires the protected Django-framework-superuser procedure. |
| 7 | SSG Advisor | Optional catalogue role | Ordinary appointment role; no explicit protection column. |
| 6 | OJT | Existing owner custom role | Not part of the canonical seed; preserved. |

These numeric IDs are from the owner’s database only. They are **not** embedded in the seed and will differ on other databases. The `Role` model stores `role_name`, `description` and `is_active`, not system/custom or protected flags. Protection is enforced in application code using canonical role names and protected procedures.

The test explicitly created a custom role, ran Django bootstrap twice, and verified the custom role remained. The owner’s existing OJT role was also present during read-only inspection. The SQL seed does not delete custom roles.

## 5. Complete permission catalogue

Canonical identifiers are `permission_code` strings; database `permission_id` values are generated locally. `Y` means a default mapping exists for that role; `-` means no default mapping. The table shows the five requested roles. SSG Advisor has three additional mappings: `finance.monitoring.overview.read`, `reports.monitoring.financial.read`, and `finance.monitoring.transactions.read`.

**Totals:** 99 permissions and 112 default mappings across all catalogue roles, including SSG Advisor.

| Permission identifier | Service | Description | Student | Instructor | Treasurer | Admin | Technical Super Admin |
|---|---|---|---:|---:|---:|---:|---:|
| `accounts.profile.self.read` | accounts | Read only the actor's identity/profile fields; never password hashes, reset tokens or sessions. | Y | Y | Y | Y | Y |
| `accounts.profile.self.update` | accounts | Update own first, middle, last and suffix names; exclude school ID, roles, account status and credential changes. | Y | Y | Y | Y | Y |
| `accounts.registration_requests.read` | accounts | Read Student/Instructor requests needed for school review; exclude privileged provisioning and secrets. | - | - | - | Y | - |
| `accounts.registration_requests.approve` | accounts | Approve another eligible Student/Instructor request through a future atomic approval/assignment service. | - | - | - | Y | - |
| `accounts.registration_requests.reject` | accounts | Reject another pending Student/Instructor request with bounded, appropriate review attribution. | - | - | - | Y | - |
| `accounts.school_accounts.suspend` | accounts | Suspend another Student/Instructor account; exclude reserved administrators and restricted provisioning. | - | - | - | Y | - |
| `accounts.school_accounts.activate` | accounts | Reactivate approved school account; never implicitly approve a pending request. | - | - | - | Y | - |
| `accounts.school_accounts.provision` | accounts | Reserved restricted Treasurer/School Admin provisioning; requires separate governance and attribution policy. | - | - | - | - | - |
| `accounts.school_accounts.recover` | accounts | Reserved identity-verified recovery; no credential/token disclosure or bypass of privileged recovery. | - | - | - | - | - |
| `access_control.catalogue.read` | access_control | Read service/permission definitions and readiness metadata without exposing business records or secrets. | - | - | - | - | Y |
| `access_control.role_permissions.manage` | access_control | Invoke trusted role-grant/revoke services only with separate approved service delegation and eligible targets. | - | - | - | - | Y |
| `access_control.account_permissions.manage` | access_control | Invoke trusted Grant/Deny/deactivation services only with separate approved service delegation and eligible targets. | - | - | - | - | Y |
| `access_control.effective_permissions.inspect` | access_control | Inspect attributable account/role/permission identifiers and outcomes; exclude profile, finance and assessment bodies. | - | - | - | - | Y |
| `access_control.audit.read` | access_control | Read security-change attribution and allowlisted snapshots; not business-ledger or credential access. | - | - | - | - | Y |
| `access_control.diagnostics.read` | access_control | Reserved read-only health/configuration checks with no passwords, tokens, request bodies or business-record dumps. | - | - | - | - | Y |
| `access_control.catalogue.initialize` | access_control | Reserved future command authority; separate initial attribution and approved manifest are prerequisites. | - | - | - | - | - |
| `access_control.services.activation.manage` | access_control | Reserved activation/deactivation with outage and grant-impact review; ordinary permission mutation does not change Services. | - | - | - | - | - |
| `access_control.governance_grants.manage` | access_control | Reserved independently approved governance changes; never through ordinary delegation services. | - | - | - | - | - |
| `access_control.technical_accounts.provision` | access_control | Reserved creation of a named application governance operator; never assign Django staff or superuser flags. | - | - | - | - | - |
| `access_control.technical_accounts.recover` | access_control | Reserved independently verified recovery of an application governance operator; never recover Django framework privileges. | - | - | - | - | - |
| `access_control.delegate.academic` | access_control | Separately approved academic permission/recipient allowlist; no blanket access or automatic grant. | - | - | - | - | Y |
| `access_control.delegate.finance` | access_control | Separately approved finance permission/recipient allowlist; no financial-record read authority. | - | - | - | - | - |
| `access_control.delegate.clearance` | access_control | Reserved service delegation; mixed signatory/student recipient policy is not representable as a broad current scope. | - | - | - | - | Y |
| `access_control.delegate.group_rating` | access_control | Separately approved teaching-only subset; no automatic assessment or student-leader authority. | - | - | - | - | - |
| `access_control.delegate.announcements` | access_control | Separately approved scope only; public-reader and School Admin author roles must not be conflated. | - | - | - | - | - |
| `access_control.delegate.notifications` | access_control | Separately approved own-read-state scope; does not authorize viewing another user's read state. | - | - | - | - | - |
| `access_control.delegate.reports` | access_control | Separately approved Treasurer draft-report subset; no finalization or unrestricted financial disclosure. | - | - | - | - | - |
| `academic.catalogue.read` | academic | Read courses, school years, periods and section definitions without student rosters. | Y | Y | Y | Y | - |
| `academic.profile.self.read` | academic | Read only the actor's user-linked academic profile and course/year/section/period context. | Y | - | - | - | - |
| `academic.advisees.read` | academic | Read minimal student academic data only for sections currently assigned to the actor as class adviser. | - | Y | - | - | - |
| `academic.courses.manage` | academic | Maintain approved course definitions and versioned curricula; preserve referenced historical records. | - | - | - | Y | - |
| `academic.periods.manage` | academic | Maintain school-year/semester dates, activation and offerings with consistency/history checks; instructor assignments need a separate permission. | - | - | - | Y | - |
| `academic.sections.manage` | academic | Maintain course/year/section definitions without silently moving historical students or assignments. | - | - | - | Y | - |
| `academic.profiles.manage` | academic | Maintain approved student academic status and section/year references; no role or credential changes. | - | - | - | Y | - |
| `academic.advisers.manage` | academic | Assign eligible approved instructors to sections; validate the unique section/adviser relationship. | - | - | - | Y | - |
| `finance.fee_schedule.read` | finance | Read applicable period fee amounts without access to other students' payment records. | Y | - | Y | Y | - |
| `finance.fee_schedule.manage` | finance | Maintain period fee amounts under approved rules; do not rewrite amounts used by historical payments. | - | - | - | Y | - |
| `finance.payments.self.read` | finance | Read only payments linked to the actor's user ID and applicable receipt details. | Y | - | - | - | - |
| `finance.payments.read` | finance | Read school organization-fee payments needed for Treasurer duties; exclude credentials and unrelated personal data. | - | - | Y | - | - |
| `finance.payments.record` | finance | Record attributable valid payments with amount/status/period invariants; no silent edit, void or deletion. | - | - | Y | - | - |
| `finance.receipts.self.read` | finance | Read receipts only through payments belonging to the actor. | Y | - | - | - | - |
| `finance.receipts.issue` | finance | Issue a unique receipt for a valid payment with issuer attribution and duplicate-issuance policy. | - | - | Y | - | - |
| `finance.funds.record` | finance | Record attributable non-fee funds for an approved period; preserve financial history. | - | - | Y | - | - |
| `finance.expenses.record` | finance | Record attributable expenses for an approved period under financial validation and retention rules. | - | - | Y | - | - |
| `finance.expense_images.attach` | finance | Attach authorized evidence to an expense; require reviewed upload/storage/content controls. | - | - | Y | - | - |
| `finance.ledger.read` | finance | Read Treasurer payment/fund/expense detail needed for reconciliation, without mutation authority. | - | - | Y | - | - |
| `finance.summary.read` | finance | Read approved period aggregates; do not expose student payment rows or raw receipt/signature images. | - | - | Y | Y | - |
| `finance.exemptions.manage` | finance | Manage justified exemptions for other eligible students with explicit school approval and no self-benefit. | - | - | - | Y | - |
| `clearance.subjects.manage` | clearance | Maintain subjects and lecture/lab units; preserve referenced assignments and clearance history. | - | - | - | Y | - |
| `clearance.teaching_assignments.manage` | clearance | Assign eligible instructors to subject/period/section combinations using the approved unique key. | - | - | - | Y | - |
| `clearance.signatories.manage` | clearance | Maintain fixed/adviser appointments under position rules; do not assign Treasurer roles implicitly. | - | - | - | Y | - |
| `clearance.assignments.self.read` | clearance | Read only teaching, adviser and fixed/dynamic signatory assignments resolved to the actor. | - | Y | Y | Y | - |
| `clearance.requests.self.read` | clearance | Read only organization/subject requests belonging to the actor. | Y | - | - | - | - |
| `clearance.requests.self.submit` | clearance | Submit own eligible subject/signatory requests for a consistent active period; no duplicate or cross-section requests. | Y | - | - | - | - |
| `clearance.requests.assigned.read` | clearance | Read only students/requests for the actor's resolved teaching or authorized signatory responsibility. | - | Y | Y | Y | - |
| `clearance.subject_requests.sign` | clearance | Sign only requests whose subject-teacher assignment resolves to the actor and matches the student's section/period. | - | Y | - | - | - |
| `clearance.organization_requests.sign` | clearance | Sign only for the actor's resolved fixed/adviser/Treasurer responsibility; deny vacant or ambiguous assignments. | - | Y | Y | Y | - |
| `clearance.signatures.self.manage` | clearance | Manage only the actor's active signature after eligibility is established; never expose others' signature data. | - | Y | Y | Y | - |
| `clearance.messages.self.read` | clearance | Read only messages for the actor; no inferred instructor-wide thread access. | Y | - | - | - | - |
| `clearance.messages.send` | clearance | Reserved until recipient/thread/period privacy semantics can be enforced with the approved schema. | - | - | - | - | - |
| `clearance.progress.read` | clearance | Read school operational clearance summaries without signing, bypassing signatories or exposing signature images. | - | - | - | Y | - |
| `group_rating.sheets.assigned.read` | group_rating | Read sheets only for the actor's actual teaching assignments and permitted periods. | - | Y | - | - | - |
| `group_rating.sheets.manage` | group_rating | Manage sheet Draft/Open/Closed state only for the actor's teaching assignment; enforce submission immutability. | - | Y | - | - | - |
| `group_rating.criteria.manage` | group_rating | Maintain criteria only for an owned eligible sheet, with stable ordering and scoring consistency. | - | Y | - | - | - |
| `group_rating.invitations.manage` | group_rating | Invite eligible students only to an owned sheet's class/period; enforce unique invitation and response rules. | - | Y | - | - | - |
| `group_rating.invitations.self.respond` | group_rating | Read/respond only to invitations addressed to the actor; do not create an assignment by choosing a role label. | Y | - | - | - | - |
| `group_rating.groups.manage` | group_rating | Manage a group only through the actor's accepted leader invitation for the same sheet. | Y | - | - | - | - |
| `group_rating.members.manage` | group_rating | Manage only an authorized leader's group roster; enforce same-sheet eligibility, unique membership and leader invariants. | Y | - | - | - | - |
| `group_rating.submissions.self.manage` | group_rating | Draft/submit only as the actor's group-member rater; enforce group/sheet/criteria alignment, deadlines and no self-rating. | Y | - | - | - | - |
| `group_rating.results.self.read` | group_rating | Read the actor's approved own-result aggregate without disclosing co-rater identities or other students' results. | Y | - | - | - | - |
| `group_rating.results.assigned.read` | group_rating | Read assessment results only for sheets owned through the actor's teaching assignment and approved privacy rules. | - | Y | - | - | - |
| `announcements.read` | announcements | Read authorized official announcements; public publication is a separate policy, not inferred from this grant. | Y | Y | Y | Y | - |
| `announcements.create` | announcements | Create an attributable official school announcement; no invented Draft/audience/approval fields. | - | - | - | Y | - |
| `announcements.update` | announcements | Correct official content under an approved authorship/history policy; preserve poster attribution. | - | - | - | Y | - |
| `notifications.read_state.self.read` | notifications | Read only announcement-read rows for the actor and announcements the actor may access. | Y | Y | Y | Y | - |
| `notifications.read_state.self.mark` | notifications | Mark only the actor's own accessible announcement as read, preserving the composite user/announcement key. | Y | Y | Y | Y | - |
| `reports.financial.drafts.read` | reports | Read working Draft reports for Treasurer reconciliation without granting finalization. | - | - | Y | - | - |
| `reports.financial.final.read` | reports | Read approved Final report content; no raw student payment or signature-image access. | - | - | Y | Y | - |
| `reports.financial.generate` | reports | Generate attributable Draft reports with validated period totals and Expense/Fund references. | - | - | Y | - | - |
| `reports.financial.finalize` | reports | Reserved until maker/checker, attributable finalization, immutable source snapshot and retention rules are approved. | - | - | - | - | - |
| `reports.financial.export` | reports | Reserved until report-content minimization, disclosure, export and retention policies are approved. | - | - | - | - | - |
| `accounts.school_accounts.read` | accounts | List approved school-account fields for authorized duties; exclude credentials, governance operators and unrelated confidential records. | - | - | - | Y | - |
| `access_control.school_access.inspect` | access_control | Inspect eligible ordinary accounts' roles and permitted capability summaries; exclude protected technical records and secrets. | - | - | - | - | Y |
| `access_control.role_assignments.ordinary.manage` | access_control | Attach/remove approved Treasurer/SSG Advisor responsibilities for eligible others; never assign Admin, governance or framework privilege. | - | - | - | - | Y |
| `access_control.admin_assignments.manage` | access_control | Promote/remove another eligible Admin through protected review, actor-impact and last-effective-operator safeguards. | - | - | - | - | Y |
| `access_control.governance_assignments.manage` | access_control | Reserved independently approved application Super Admin elevation/removal; no self-assignment or ordinary-role shortcut. | - | - | - | - | - |
| `access_control.role_templates.protected.manage` | access_control | Reserved exact-delta changes to protected or actor-assigned templates with independent review and effective-operator checks. | - | - | - | - | - |
| `access_control.policy_settings.manage` | access_control | Reserved versioned allowlisted access-policy changes; never arbitrary settings files, secrets or unreviewed activation. | - | - | - | - | - |
| `accounts.authentication_events.school.read` | accounts | Read redacted events for eligible school-account activity under an approved source and privacy contract. | - | - | - | Y | - |
| `accounts.authentication_events.governance.read` | accounts | Read approved redacted privileged security events; no credentials, tokens, request bodies or business-record dumps. | - | - | - | - | Y |
| `access_control.audit.school.read` | access_control | Read scoped ordinary school-account/assignment changes; exclude protected governance detail and unrelated personal data. | - | - | - | - | Y |
| `access_control.recovery.authorize` | access_control | Reserved independently verified in-band recovery approval; unavailable-operator recovery requires a separate ceremony. | - | - | - | - | - |
| `finance.monitoring.overview.read` | finance | Read approved period aggregates for a valid Advisor appointment without identifying payer data or finance write access. | - | - | - | - | - |
| `reports.monitoring.financial.read` | reports | Read a minimized approved Final-report projection for the Advisor; exclude Draft, generation, finalization and export. | - | - | - | - | - |
| `finance.monitoring.transactions.read` | finance | Read approved redacted transaction-history fields for the Advisor period; exclude identifying detail, images and mutation rights. | - | - | - | - | - |
| `academic.enrollment_verifications.record` | academic | Record/revoke official in-person enrollment evidence and verified historical gaps; no self-verification or Student onboarding confirmation. | - | - | - | Y | - |
| `academic.semester_onboarding.self.submit` | academic | Save and confirm own Active-semester onboarding; internal snapshots only; no signing or fee management. | Y | - | - | - | - |
| `academic.historical_participation.correct` | academic | Create one missing evidenced Closed/Archived-semester participation; no rewriting records or reopening periods. | - | - | - | Y | - |
| `access_control.roles.custom.manage` | access_control | Create/edit/activate/deactivate custom ordinary roles; never system, protected or governance roles or permissions. | - | - | - | - | Y |

### Difference from owner-local configuration

Read-only local inspection found 5 services, 30 permissions, and 39 active role-permission rows. Compared with the canonical catalogue:

- **5 services missing:** announcements, group_rating, notifications, reports, support.
- **69 permissions missing**, no extra permission codes, and no definition mismatches among the overlapping codes.
- **77 default role-permission pairs missing** and 4 extra pairs.
- The owner database also has existing OJT and SSG Advisor role rows; OJT is not part of the canonical seed and must remain custom.

## 6. Technical Super Admin initialization

### Protected assignment behavior

The bootstrap option takes a numeric `accounts.account_id`; the public CTU-G ID is `accounts.school_id`. `--list-eligible-instructors` lists active, Approved accounts with an active Instructor assignment and excludes Django staff/superusers.

With a valid target, `bootstrap_workspace` calls the existing `configure_role(operation="grant-technical-super-admin", ...)` mechanism. That mechanism rechecks eligibility within a transaction, requires an authenticated designated Django framework superuser, grants Admin if the target does not already have it, then grants Technical Super Admin. Instructor is retained. The protected code verifies the governance profile, writes audit receipts, and advances the session-revocation counter.

The Django framework superuser is an operator, **not** an application Technical Super Admin. The framework account must hold no Workspace roles. Application authorization remains separate.

The evaluator source restricts permission sources to the selected role when active-role context is enabled, and applies a `Deny` override filter before considering grants. These behaviors were **not regression-tested in this task**. See [services.py](../../backend/apps/access_control/services.py) and [framework_roles.py](../../backend/apps/access_control/framework_roles.py).

### First Admin and circular dependency

The repository has a separate `bootstrap_workspace_admin` command. It creates a new approved application Admin using a Django framework operator, rather than approving a pending Instructor as Admin. This is the intended way around the first-Admin review cycle.

However, the procedure requires `WORKSPACE_FIRST_ADMIN_BOOTSTRAP_ENABLED=True` and its protected writer/configuration prerequisites. The normal settings do not set that flag; the executor settings default it to false unless its configuration explicitly enables it. The setup guide does not establish this configuration. Therefore the fresh first-Admin sequence is **not verified as copy-and-paste-ready**.

### Commands

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py bootstrap_workspace
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --list-eligible-instructors
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --technical-super-admin-id <database-account-id>
```

For the last command, the target must already be an active, Approved Instructor. The command prompts for the framework operator ID and password. Elevation requires the protected local-development gate, including `WORKSPACE_ROLE_CONFIGURATION_OPERATORS` in the **process environment**, not `.env`.

For the SQL-seed route, the existing explicit protected command is:

```powershell
python manage.py configure_workspace_roles --operation grant-technical-super-admin --target-account-id <database-account-id>
```

It first prints a review-only confirmation. Applying requires `--apply`, the exact printed `--confirm` value and interactive operator reauthentication.

## 7. Option A — Django bootstrap

**Path:** [bootstrap_workspace.py](../../backend/apps/access_control/management/commands/bootstrap_workspace.py)

Supported arguments:

- `--database <alias>` (default `default`)
- `--dry-run`
- `--list-eligible-instructors`
- `--technical-super-admin-id <integer>`

Execution: run migrations, then `python manage.py bootstrap_workspace`. The command validates canonical definitions and performs role, service, permission and mapping inserts in a Django transaction.

On a clean migrated database, successful test output was:

```text
Workspace bootstrap complete: 6 roles, 10 services, 99 permissions and 112 mappings created.
Workspace bootstrap complete: 0 roles, 0 services, 0 permissions and 0 mappings created.
```

The second line is the repeated run.

**Conflict caveat:** existing roles and services found by canonical key are not checked/updated for description or active-state mismatches in Django bootstrap. Existing mismatched permission definitions are updated. Existing inactive role-permission rows are not reactivated by Django bootstrap. Missing/inactive canonical roles needed by mappings cause an error and transaction rollback. SQL, in contrast, upserts descriptions/active flags and reactivates mappings. Thus the two methods can diverge on non-clean or conflicting databases.

`--technical-super-admin-id` executes after the catalogue transaction commits. If the elevation attempt fails, the catalogue seed remains committed.

## 8. Option B — MySQL SQL seed

**Path:** [workspace_seed.sql](../../scripts/sql/workspace_seed.sql)  
**Generator:** [generate_workspace_seed.py](../../backend/apps/access_control/management/commands/generate_workspace_seed.py)

The seed targets MySQL 8.x and was executed through Django’s MySQL test connection on the local **MySQL 8.4.13** server. It was not run through the MySQL CLI or Workbench in this task.

From the repository root:

```powershell
mysql --user=<mysql-user> --password ctug_workspace < scripts\sql\workspace_seed.sql
```

In MySQL Workbench, open the SQL file, select the teammate’s `ctug_workspace` schema, and execute the whole script.

The SQL contains **no configurable account-ID variable**. It uses stable role names, service codes and permission codes to resolve foreign keys. MySQL auto-generates numeric IDs. It runs `START TRANSACTION` and `COMMIT`; it does not disable foreign-key checks. Unique keys and `ON DUPLICATE KEY UPDATE` make seed rows repeatable.

The seed does **not** create accounts or assign Technical Super Admin. That requires the protected Django role command above. It is standalone for canonical catalogue rows after migrations, but not for first Admin, Technical Super Admin assignment, or feature activation.

Regenerate after catalogue updates:

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py generate_workspace_seed
```

Generator terminal output:

```text
Generated ...\scripts\sql\workspace_seed.sql with 6 roles, 10 services, 99 permissions and 112 mappings.
```

## 9. Services and feature activation

The catalogue initializes these ten service records:

| Service code | Name | After either initializer |
|---|---|---|
| `accounts` | Accounts and Profiles | Provisioned; no feature switch changes. |
| `access_control` | Access Control and Governance | Provisioned; no activation receipts or launcher settings generated. |
| `academic` | Academic Administration | Provisioned; feature switches/readiness unchanged. |
| `finance` | SSG Finance | Provisioned; feature switches/readiness unchanged. |
| `clearance` | School Clearance | Provisioned; feature switches/readiness unchanged. |
| `group_rating` | Group Rating | Provisioned; feature switches/readiness unchanged. |
| `announcements` | Campus Announcements | Provisioned; feature switches/readiness unchanged. |
| `notifications` | Announcement Read Tracking | Provisioned; feature switches/readiness unchanged. |
| `reports` | Financial Reports | Provisioned; feature switches/readiness unchanged. |
| `support` | Public Help and Contact | Provisioned; feature switches/readiness unchanged. |

| Feature area | Owner registry status | After Django bootstrap | After SQL seed | Remaining configuration |
|---|---|---|---|---|
| Applicant list/account directory | Registered for LAN/local modes | Unchanged | Unchanged | Launcher prerequisites and per-request authorization. |
| Applicant decisions/bulk decisions | Local-mode gated; email/outbox prerequisites may apply | Unchanged | Unchanged | Local profile, key/config and feature prerequisites. |
| MT-03 access governance | Local-only and readiness/receipt gated | Unchanged; canonical rows do not create required provisioning receipts | Unchanged | Existing local activation and read-only readiness checks. |
| Academic, finance, clearance, signatures, onboarding | Local-only feature switches and dependencies | Unchanged | Unchanged | Feature migrations, prerequisites and launcher switches. |
| v2.5/v2.6/v2.7 delegation and ordinary management | Separate local markers and database readiness checks | Unchanged; seed does not create their specific authorized provisioning receipts | Unchanged | Existing local authorization, receipt and settings checks. |
| LAN policies | Existing LAN mode and gates | Unchanged | Unchanged | No LAN policy changes made by these commits. |

The feature registry is [dev_features.py](../../backend/config/dev_features.py). Neither initializer changes its settings, local process markers or activation-readiness results. Therefore **teammates are not guaranteed the same effective features as the owner merely by running either seed**.

## 10. Initialization equivalence

The tests establish equal **totals** on clean test runs, not exact equivalence of persisted definitions/mappings across separately migrated database instances.

| Measure | Django test run | SQL test run | Evidence |
|---|---:|---:|---|
| Catalogue roles | 6 | 6 | Count assertions; five requested roles plus SSG Advisor. |
| Services | 10 | 10 | Count assertions. |
| Permissions | 99 | 99 | Count assertions. |
| Active role-permission mappings | 112 | 112 | Count assertions. |
| Feature switches / readiness | Not changed | Not changed | Source inspection; no activation test. |
| Technical Super Admin assignment | Not tested | Not performed by SQL | Protected procedure is separate. |
| Exact row comparison | Not performed | Not performed | No content-by-content equivalence assertion. |

The SQL test runs the generated SQL twice using a Django cursor. The Django and SQL test cases run on a disposable MySQL test database with migrations; they are not two separately named database instances, and the test does not compare all definitions or mapping pairs. Existing inactive/conflicting rows can cause the methods to differ, as described above.

## 11. Testing evidence

Executed command:

```powershell
python manage.py test apps.access_control.test_bootstrap_workspace --settings=config.test_settings -v 0
```

The test process used the local environment configuration and cleared inherited LAN role-context variables. Final output:

```text
----------------------------------------------------------------------
Ran 2 tests in 3.198s

OK
System check identified no issues (0 silenced).
Workspace bootstrap complete: 6 roles, 10 services, 99 permissions and 112 mappings created.
Workspace bootstrap complete: 0 roles, 0 services, 0 permissions and 0 mappings created.
```

The Django test runner created a uniquely named disposable database and applied the migrations before running the tests. The SQL test executed the full generated seed twice against its test connection and asserted totals. This verifies MySQL execution through Django’s driver on the local MySQL 8.4.13 server, **not** Workbench/CLI execution.

| Requirement/test | Result |
|---|---|
| Fresh migrated test database | Passed as part of Django test-runner setup. |
| Django bootstrap | Passed. |
| SQL seed execution | Passed through Django MySQL cursor. |
| Repeated Django bootstrap | Passed; second run created zero rows. |
| Repeated SQL seed | Passed; executed twice and totals remained stable. |
| Custom-role preservation | Passed for a test-created custom role. |
| Technical Super Admin initialization | Not executed. |
| Instructor/Admin/Technical membership preservation | Not tested in this task. |
| Existing authorization behavior | Not tested in this task. |
| Selected-role enforcement | Not tested in this task. |
| Explicit Deny precedence | Not tested in this task. |
| Failure/transaction rollback behavior | Not tested in this task. |
| Direct `manage.py check` | Not run separately; Django system checks passed as part of the test command. |
| Broader regression suite | Not run. |

## 12. Teammate installation instructions

The setup guide is [DEVELOPMENT_SETUP.md](DEVELOPMENT_SETUP.md). The sequence below shows the actual initialization commands; review the first-Admin caveat after the commands.

```powershell
git clone https://github.com/boyax18/CTU-G_Workspace.git
cd CTU-G_Workspace
git switch ronald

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

Set a private `DJANGO_SECRET_KEY` and local `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST=127.0.0.1`, `DB_PORT=3306` in `backend/.env`. Create a local MySQL database named `ctug_workspace` using `utf8mb4`.

```powershell
# From backend
.\.venv\Scripts\python.exe manage.py migrate

# Option A
.\.venv\Scripts\python.exe manage.py bootstrap_workspace
```

Alternative, from the **repository root** after migrations:

```powershell
mysql --user=<mysql-user> --password ctug_workspace < scripts\sql\workspace_seed.sql
```

For either route, eligible-Instructor selection and protected elevation use:

```powershell
# From backend
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --list-eligible-instructors
.\.venv\Scripts\python.exe manage.py bootstrap_workspace --technical-super-admin-id <database-account-id>
```

Build and start:

```powershell
# From backend, install frontend dependencies/build
cd ..\frontend
npm ci
npm run build
cd ..

# From repository root
.\Start-CTUG-LAN.ps1 -Local
```

**First Admin limitation:** the guide documents `bootstrap_workspace_admin --apply`, but the operation depends on an explicitly enabled first-Admin setting and protected writer/operator prerequisites not configured by the documented fresh-clone sequence. That route was not tested and may refuse under default settings. A fresh teammate setup is not fully proven until those prerequisites are provided and validated.

The setup guide also says Node.js 22.19.0, while the inspected development environment reported Node.js `v26.7.0`; its exact supported-version statement needs correction/verification.

## 13. Data integrity

- **Owner database:** initialization and tests used a disposable test database; SQL generation wrote only the seed file. Read-only inspection after implementation still showed the owner database at 5 services, 30 permissions and 39 active mappings, compared with canonical 10/99/112. No initialization command was run against the owner database.
- **Personal accounts/password hashes:** not present in the seed; the seed touches only roles, services, permissions and role-permission mappings.
- **SMTP credentials/secrets:** not exported. `.env.example` now uses placeholders and SMTP is disabled by default.
- **Academic, clearance, financial or audit history:** not exported or seeded.
- **Authorization behavior:** no authorization implementation files were changed; however, existing behavior was not regression-tested in this task.
- **Production/LAN policies:** no feature registry, LAN gate, production policy, or route-setting code was changed. Activation remains separate from bootstrap.

## 14. Final verdict

**PARTIALLY COMPLETE —** both initialization implementations exist, share canonical v2.7 definitions, and passed focused disposable-MySQL tests for clean initialization totals and repeatability. The evidence does not establish exact row-by-row equivalence, working first-Admin or Technical Super Admin provisioning, feature parity with the owner’s local environment, or preservation of selected-role/Deny behavior under regression tests. Those are material parts of the requested completion criteria.
