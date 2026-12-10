# Migration log

Centralized record of Django migrations added from 25 November 2026 onward. Earlier migrations
(`accounts` 0001–0008, `access_control` 0001–0005) predate this log; their history is in Git and
the workflow evidence that introduced them. Append new entries; never rewrite earlier ones.

**Applied to `ctug_workspace`** means independently confirmed on the development database. The
original implementation sessions did not connect to `ctug_workspace` for migrations or tests;
later explicitly owner-authorized maintenance is recorded separately below. Original isolated
test results come from disposable MySQL databases named `test_ctug_registration_<16 hex>`
(created and destroyed by `config.test_runner.IsolatedMySQLRunner`).

The implementation table preserves its original observations. The [live Academic Settings
application record](#authorized-academic-settings-migrations-26-november-2026) gives the current
status for all seven targets.

| App / migration | Slice | Tables and columns | Depends on | Isolated test result | Applied to `ctug_workspace` | Commit |
| --- | --- | --- | --- | --- | --- | --- |
| `academic.0001_initial` | WF-11.01 Draft School Year and semester foundation | New `school_years`, `semesters` (status, `active_slot`, dates, version, lifecycle timestamps; UNIQUE and CHECK constraints), `academic_period_audit_logs` | `accounts` (AUTH_USER_MODEL) | Applied on every isolated run; `test_wf1101_periods`, `test_wf1101_http` passed (see WF-11.01 evidence) | **No**: not applied by this work; not checked (no connection made) | `49e600c` |
| `academic.0002_audit_reason_note` | WF-11.01 lifecycle, controlled edits, historical corrections | `academic_period_audit_logs.reason_note` (VARCHAR 500, NULL) | `academic.0001` | Applied on every isolated run; `test_wf1101_lifecycle` passed | **No**: not applied by this work; not checked | `73257f9` |
| `academic.0003_academic_configuration` | Academic configuration foundation (courses, subjects, sections, curricula, offerings, teaching assignments) | New `academic_courses`, `academic_subjects` (units CHECK), `academic_sections` (UNIQUE course/year/name), `academic_curriculum_versions` (UNIQUE course/label; lifecycle CHECK), `academic_curriculum_subjects` (UNIQUE curriculum/subject; plan index), `academic_subject_offerings` (UNIQUE semester/section/subject), `academic_teaching_assignments` (UNIQUE offering/`active_slot`; lifecycle CHECK), `academic_configuration_audit_logs`. All foreign keys PROTECT | `academic.0002`, `accounts` | Applied on every isolated run; `test_academic_configuration` 25/25, `test_academic_configuration_http` 6/6, WF-11.01 suites 74/74 | **No**: not applied by this work; not checked | `d8fe6d1` |
| `finance.0001_semester_fee_configuration` | Semester organizational fee configuration and approval (WF-11.01 activation prerequisite; WF-07.02 rate source) | New `finance_semester_fee_schedules` (UNIQUE `semester_id`; UNIQUE `current_approved_revision_id`), `finance_semester_fee_revisions` (`amount` DECIMAL(9,2) CHECK 0.00–100000.00, `currency` CHECK PHP; UNIQUE schedule/revision_number, schedule/`approved_slot`, schedule/`draft_slot`; lifecycle CHECK), `finance_audit_logs`. All foreign keys PROTECT | `academic.0003`, `accounts` | Applied on every isolated run; `apps.finance.test_semester_fees` 24/24 | **No**: not applied by this work; not checked | `fbc8b31` |
| `academic.0004_student_semester_onboarding` | WF-05.05 Student Semester Onboarding, WF-05.04 minimum verification (R-02 lanes), WF11-D15/16 verified gaps, WF11-D14 historical participation | New `academic_enrollment_evidence` (UNIQUE student/semester/`active_slot`; lifecycle and in-person attribution CHECKs; controlled reference only), `academic_enrollment_evidence_subjects`, `academic_enrollment_gap_exceptions` (UNIQUE student/semester/`active_slot`; lifecycle CHECK), `academic_semester_onboardings` (UNIQUE student/semester; Completed-consistency CHECK), `academic_semester_onboarding_subjects`, `academic_semester_participations` (UNIQUE student/semester; onboarding-link CHECK), `academic_participation_subjects` (UNIQUE participation/subject; instructor required). All foreign keys PROTECT | `academic.0003`, `accounts` | Applied on every isolated run; `test_student_onboarding` 36/36, `test_student_onboarding_concurrency` 6/6, `test_student_onboarding_http` 6/6, `test_wf1101_residual` 7/7; full backend regression 2423 run, 4 known pre-existing `apps.accounts` failures | **No**: not applied by this work; not checked (no connection made) | `f8cf1d6` |
| `clearance.0001_semester_clearance` | WF-06.01 minimum clearance created at onboarding finalization; WF-06.02 requirements | New `clearance_semester_clearances` (UNIQUE student/semester; OneToOne participation; status CHECK), `clearance_requirements` (UNIQUE clearance/`requirement_key`; shape CHECK: subject requirements need subject, offering and signatory, role requirements have none; status CHECK). All foreign keys PROTECT | `academic.0004`, `accounts` | Applied on every isolated run (same suites as `academic.0004`) | **No**: not applied by this work; not checked | `f8cf1d6` |
| `finance.0002_fee_obligation` | WF-07.02 full organizational-fee obligation snapshot created at onboarding finalization | New `finance_fee_obligations` (UNIQUE student/semester; OneToOne participation; `amount` DECIMAL(9,2) CHECK 0.00–100000.00; `currency` CHECK PHP; status Unpaid only). No payment, receipt or balance table | `academic.0004`, `finance.0001`, `accounts` | Applied on every isolated run (same suites as `academic.0004`); `apps.finance.test_semester_fees` 24/24 | **No**: not applied by this work; not checked | `f8cf1d6` |

## Applying to `ctug_workspace` (owner decision; not done here)

Applying any of the rows above requires a separate owner decision. After applying, record it in
this table with the date, the operator and how it was verified (for example
`manage.py showmigrations academic` output). The academic switches stay off until their own approvals.

## Pending permission inventory dependency, 26 November 2026

| App / migration | Schema effect | Direct dependency | Local evidence |
| --- | --- | --- | --- |
| `access_control.0004_ordinary_appointments` | Creates `ordinary_appointments` with account and audit-receipt foreign keys, document uniqueness and status indexes | `access_control.0003_remaining_access_control`, `accounts.0001_initial` | Ledger entry and table both absent on local MySQL. Applied on the isolated restore with zero new business rows. |
| `access_control.0005_account_permission_role_scopes` | Creates `account_permission_role_scopes` with a one-to-one link to an account override and a foreign key to a role | `access_control.0004_ordinary_appointments` | Ledger entry and table both absent on local MySQL. Applied after `0004` on the isolated restore with zero new scope rows. |

The recorded prerequisites were present on the verified live database. The isolated forward plan
added exactly the two entries above and ended with 31 ledger rows. The live ledger remained at 29.
All seven Academic Settings targets listed earlier were absent from the live ledger, along with
their 24 expected tables. [Read-only verification and isolated rehearsal](../operations/WF11_Migration_and_Activation_Runbook_2026-11-26.md#authorized-ledger-check-and-isolated-restore-rehearsal).

## Authorized access-control maintenance, 26 November 2026

Continued from `7d9624f` on `ronald`. Named operator **Ronald**, owner-confirmed current-session
maintenance window; writers stopped through final verification at **20:20:55 Asia/Manila**.
The fresh encrypted full backup passed restoration and data/schema comparison before live work.

| Migration | Applied to actual `ctug_workspace` | Verification |
| --- | --- | --- |
| `access_control.0004_ordinary_appointments` | **Yes**, 26 November 2026, Ronald | Exact single-target forward plan and rehearsed DDL; ledger present once; empty table; PK, document uniqueness, lookup/expiry indexes and seven FKs match rehearsal. |
| `access_control.0005_account_permission_role_scopes` | **Yes**, immediately after `0004`, Ronald | Exact single-target forward plan and rehearsed DDL; ledger present once; empty table; one-to-one PK and two FKs match rehearsal; current leaf plan empty. |

Actual database: **22 tables / 31 migration rows**. All 17 existing application tables retain
their schema and row hashes; Django added only two ledger rows, two content types and eight
framework permissions. All 35 FK and 42 unique-key checks passed; nine CHECK constraints are
enforced. No HDAC permission, role binding, account override or business row was provisioned.

The seven Academic Settings migrations were rehearsed in the runbook's exact order on an isolated
restore: **24 tables / 224 columns verified, 90 prepared integrity queries passed**, no existing
application data changed. They remain **unapplied to the actual database**, with all seven ledger
entries and all 24 tables absent. All feature switches remain OFF; v2.3 is inactive and independent
governance review stays OPEN. [Backup, recovery and execution evidence](../operations/WF11_Migration_and_Activation_Runbook_2026-11-26.md#authorized-local-maintenance-execution-26-november-2026).

## Authorized Academic Settings migrations, 26 November 2026

Ronald applied all seven targets to local MySQL 8.4.13 `ctug_workspace`, starting from `b1cda20`
on `ronald`. In the owner-confirmed maintenance window, live application began at **20:29:52**
and verification finished at **20:30:04 Asia/Manila**. Application, worker and administration
writers were stopped throughout.

The fresh full backup captured at **20:29:32** restored successfully to a separate MySQL instance
with TCP, MySQL X and events disabled. Schema metadata, row hashes and all 31 ledger entries
matched across the 22 baseline tables. The instance was stopped and its disposable data removed.
The encrypted backup is in the owner-protected `.local/wf11-inventory-private/` vault as
`wf11-academic-20261126-202931-0cf7a799.sql.dpapi`. Its ciphertext SHA-256 is
`3ea438e8c10eb463b7f06645446cdd9c77936520a1d49807aed4b8df82f7a772`.
[Runbook recovery procedure](../operations/WF11_Migration_and_Activation_Runbook_2026-11-26.md#5-partial-failure-recovery).

Each target's forward plan contained only that target, and its SQL matched the completed
rehearsal. The live ledger records each of the following exactly once, in execution order.

1. `academic.0001_initial`
2. `academic.0002_audit_reason_note`
3. `academic.0003_academic_configuration`
4. `finance.0001_semester_fee_configuration`
5. `academic.0004_student_semester_onboarding`
6. `clearance.0001_semester_clearance`
7. `finance.0002_fee_obligation`

The live database now has **46 tables and 38 migration entries**. All **24 new tables and 224
columns** match the rehearsed schema, including native types, defaults, indexes and constraints.
The new tables are empty. All 90 prepared integrity queries, 101 foreign-key checks and 94
unique-key checks passed, and all 72 CHECK constraints are enforced. Django database checks
passed and the Academic Settings leaf plans are empty.

All **19 existing application tables** retain their schema, row counts and row hashes. The only
additions outside the new tables were the seven ledger entries, 24 Django content types and 96
Django framework permissions. The protected vault also holds the encrypted schema and integrity
evidence. Six default-off read endpoints returned HTTP 503.

All Academic Settings switches are **OFF** and v2.3 is **inactive**. Independent governance
review remains **OPEN**. Phase one still requires separate approval and provisioning for two
services, five existing v2.2 permission definitions and five Admin bindings, followed by the
launcher and operational acceptance gates. Existing phase-specific policy decisions still apply.
[School Admin phase-one minimum](../operations/WF11_Migration_and_Activation_Runbook_2026-11-26.md#reviewed-minimum-for-phase-1).

## Academic Configuration revision and onboarding provenance, 30 November 2026

Branch `ronald` from `466da16`. Implementation commit: `53a9a65a93bffbcf3d70900d0448e9104ce2e094`. Forward-only, hand-written
migrations (no applied migration was edited). **Staged status at this checkpoint.** The only contact
with that database was the read-only `academic_legacy_preflight` (READ ONLY transaction, rolled back),
which reported `schema: pre_0005` and no blocking conflict.

| App / migration | Tables and columns | Constraints | Legacy handling | Depends on | Isolated result | Applied to `ctug_workspace` |
| --- | --- | --- | --- | --- | --- | --- |
| `academic.0005_configuration_revision_and_onboarding_provenance` | `academic_subjects` (no column change; `classification` retired from the API, kept); `academic_sections` + `section_letter` varchar(1) NOT NULL, `name` nullable (legacy text); `academic_curriculum_versions` + `year_level` nullable; `academic_subject_offerings` + `mis_code` varchar(20) nullable; `academic_semester_onboardings` + `section_id` FK, status ENUM `Draft`/`Completed`; `academic_semester_participations` + `verification_basis` ENUM, + `section_id` FK, `evidence_id` nullable | Added: CHECK `academic_subjects_units_exclusive`, UNIQUE `academic_sections_canonical_unique`, CHECK `academic_sections_letter_valid`, CHECK `academic_curricula_year_level_range`, UNIQUE `academic_curricula_plan_label_unique`, UNIQUE `academic_curriculum_plan_subject_unique`, CHECK `academic_offerings_mis_code_not_blank`, CHECK `academic_participation_basis_consistent`. Replaced: `academic_sections_unique`, `academic_curricula_course_label_unique`, `academic_curriculum_subject_unique` (new unique indexes are created before the old ones are dropped, so the course/curriculum foreign keys stay indexed). All new FKs PROTECT | Read-only preflight first (`apps.academic.legacy`): subjects with both units, invalid/ambiguous section names and canonical duplicates refuse **before any DDL**. Section letters backfilled from unambiguous legacy names (same primary keys). PendingVerification onboardings → editable Draft with Step 2/3 cleared and version advanced; nothing else created. Existing participations → `verified_evidence` (each has evidence). No MIS code invented | `academic.0004` | Applied on every isolated run (fresh install); upgrade, refusal and enforcement tests 4/4 passed (`apps.academic.test_academic_migration_0005`) | **No** |
| `academic.0006_offering_mis_code_semester_unique` | `academic_subject_offerings` | UNIQUE `academic_offerings_semester_mis_unique` (`semester_id`, `mis_code`) — **PROPOSED, unconfirmed MIS-code policy** | Legacy NULL MIS codes never collide | `academic.0005` | Applied on every isolated run | **No** — needs owner confirmation of the MIS rule first |

Isolated MySQL 8.4 results: full backend regression on disposable MySQL 8.4 `test_ctug_registration_4c86cfb9907cfa67` (145 explicit modules): 2476 run, 2472 passed, 4 failed, 0 errors, 0 skipped (exit 1). The 4 failures are the pre-existing stale `apps.accounts` tests (`test_wf0201_pending_list` ×2, `test_wf0202_applicant_detail` ×1, `test_registration_review_p3c_authenticated_boundary` ×1), reproduced identically at baseline `466da16`. Academic 208/208 (configuration 37, configuration HTTP 6, onboarding 41, onboarding HTTP 6, onboarding concurrency 7, dashboard boundary 12, migration 4, instructor access 3, schema reconciliation 2), finance 24/24.. Schema reconciliation: Django models ↔ migrations (autodetector: no
changes), models ↔ migrated MySQL (`apps.academic.test_schema_reconciliation`, every academic, clearance and
finance table: columns, nullability, named UNIQUE/CHECK constraints, foreign keys), and `full_schema.dbml`
section 8 regenerated from the migrated schema; superseded design tables are marked and planned modules kept.
No global parity is claimed for planned or unrelated modules.

Read-only preflight of `ctug_workspace` (30 Nov 2026): `pending_verification_onboardings` 0,
`offerings_without_mis_code` 1, `draft_curricula` 1, `subjects_with_classification` 1, every blocking list
empty. Backup, rehearsal, application order and restoration:
[migration runbook](../operations/WF11_Academic_Configuration_Revision_Migration_Runbook_2026-11-30.md).
Until 0005 is applied, the revised academic pages answer "unavailable" against the 0004 development
database; the academic switches stay as provisioned and production activation is not authorized.

## Academic configuration and onboarding corrections (AC-R01–AC-R06), 30 November 2026

Branch `ronald` from `3a77a45`. Correction commit: `93e7e63`. **No new migration**: the corrections fit the
existing columns and constraints (`academic.0005`/`0006` are established history and were not edited).
At this correction checkpoint, `ctug_workspace` still reported `schema: pre_0005`. Its only contact was the read-only
`academic_legacy_preflight` (READ ONLY transaction, rolled back) and a read-only `information_schema` query.

| Area | Database effect | Legacy implication |
| --- | --- | --- |
| AC-R01 subject units | None. The policy is the existing DECIMAL(3,1) + CHECK `academic_subjects_units_range` (0–30) + CHECK `academic_subjects_units_exclusive`; the service now refuses non-plain notation and reports `invalid` / `out_of_range` / `precision` | Stored values are never rewritten or rounded |
| AC-R02 curriculum semesters | None (service rule) | Existing one-semester plans are kept; the preflight now lists them (`curriculum_plans_missing_a_semester`, informational): `ctug_workspace` has one, curriculum 1 / year 1, to reconcile deliberately |
| AC-R03 offering generation | None | Existing offerings are never recreated or overwritten |
| AC-R04 MIS codes | None. Codes are no longer converted to capitals; `utf8mb4_unicode_ci` (test databases and `ctug_workspace`) keeps UNIQUE(`semester_id`, `mis_code`) case-insensitive | Codes stored by earlier builds were capitalized by the service; `ctug_workspace` has none (its one legacy offering has no MIS code) |
| AC-R05 reassignment guard | None (row locks on `clearance_requirements` inside the existing assignment transaction) | No signatory is rewritten |
| AC-R06 readiness | None (read-only query) | — |

Isolated MySQL 8.4 verification: full backend regression on disposable MySQL 8.4 `test_ctug_registration_98fa6b3e33c3e275` (146 explicit modules): 2488 run, 2484 passed, 4 failed, 0 errors, 0 skipped (exit 1). The 4 failures are the pre-existing stale `apps.accounts` tests (`test_wf0201_pending_list` ×2, `test_wf0202_applicant_detail` ×1, `test_registration_review_p3c_authenticated_boundary` ×1), identical at baseline `466da16`. Academic 220/220 (configuration 42, configuration HTTP 6, readiness 5, onboarding 42, onboarding concurrency 8, onboarding HTTP 6, instructor access 3, dashboard boundary 12, migration 0005 4, schema reconciliation 2, WF-11.01 90), finance 24/24; real-stack acceptance `backend/scripts/verify_academic_onboarding_live.py` (real Django live server, real Vite, headless Edge, disposable `test_ctug_registration_5f7be201659bf27b`): 1 test, 5 browser phases, OK, exit 0; 27 screenshots in `docs/testing/evidence/2026-11-30-academic-corrections/real-stack/`. Model ↔ migration drift: no changes;
`apps.academic.test_schema_reconciliation` unchanged and passing, so `full_schema.dbml` needs no change. Restoration:
unchanged from the [migration runbook](../operations/WF11_Academic_Configuration_Revision_Migration_Runbook_2026-11-30.md)
(the corrections add no DDL).

## Local academic migration and loopback activation

30 November 2026, Asia/Manila. Owner-authorized local maintenance ran from clean `ronald` at
`e1c626fb14c634bfa8697ce8ec994d9ebfad979b`. Django's `config.settings` connected over TLS to
`ctug_workspace` at `127.0.0.1:3306`, MySQL Community Server 8.4.13, server UUID
`572f22ac-f59d-11f0-9fed-47ab84955e15`. All 46 tables used InnoDB and the database default was
`utf8mb4_unicode_ci`. Read-only preflight found exactly the two authorized forward targets, no
blocking legacy conflicts, no open InnoDB transactions, and sufficient free storage. Django, Vite,
and the existing outbox worker were stopped before taking the snapshot. No other database client
was connected during the maintenance checks.

| Evidence | Actual result |
| --- | --- |
| Encrypted full backup | `.local/wf11-inventory-private/wf11-academic-revision-20261130-164159-0a6af92c.sql.dpapi`, created at 16:41:59, 157,238 bytes. Ciphertext SHA-256 `923244a474d1e2a6e92a1ab559d1576f95ec2b240d8fe82aa8af80d64e0b7bab`. |
| Consistency and protection | `mysqldump` ran with `--single-transaction`, triggers, routines, events and binary-safe data options. The source snapshot and write counters matched before and after. The owner-only vault stores the archive under Windows CurrentUser DPAPI. No plaintext dump was written. |
| Actual restoration | Decrypted and restored the archive through the MySQL client to the empty schema on independent instance `0dad5ef5-ec9a-11f1-aef0-36d6d7d82b35`. Named pipe, with TCP, MySQL X and events disabled. All 46 tables, complete migration history, column and key metadata, and every table's row count and canonical data hash matched. 35 redundant column character-set spellings were normalized in the DDL text comparison. |
| Rehearsal | Both reviewed migrations applied in order on the restored data. Legacy rows and relationships were preserved. Rolled-back probes verified mixed case and leading zeros in storage, same-semester case-equivalent duplicate refusal, reuse in another semester, blank MIS refusal and the lecture/lab mutual exclusion check. The isolated server shut down and its data directory was removed. |
| Live migration | `academic.0005_configuration_revision_and_onboarding_provenance` at 21:14:00, then `academic.0006_offering_mis_code_semester_unique` at 21:14:01. For each target, Django's plan contained exactly that forward step and its `sqlmigrate` output matched the rehearsal. |
| Live schema and integrity | 46 tables and 40 migration entries. The seven affected tables agree with Full Schema and the 24 Academic, Clearance and Finance tables agree with the Django models. 103 foreign-key checks, 95 unique-index checks and 78 enforced CHECK constraints, with zero violations and zero MIS duplicate groups. `showmigrations`, `check` and `makemigrations --check --dry-run` passed. No pending migration or model drift remained. |
| Difference investigated before restart | One existing `semester_id` index appeared in a different position in the `SHOW CREATE TABLE` output for `academic_semester_participations`. A read-only recheck confirmed identical index and foreign-key metadata and identical remaining DDL. The live schema and preserved row hashes were verified at 21:15:49. |

The section retained its original name and acquired its canonical letter. Subject units remained nullable
`DECIMAL(3,1)` with their stored values and the mutual exclusion check. Legacy curricula stayed course-wide,
offering 1 kept its NULL code, and the two provenance options and nullable section/evidence references are
now present. The MIS index is unique on `(semester_id, mis_code)` under `utf8mb4_unicode_ci`, with a nullable
`varchar(20)` field. There were zero PendingVerification rows to convert and zero historical participation
rows to backfill. Table row counts and the original values of all business rows matched the backup. The
ledger gained only the two authorized entries. [Verified recovery procedure](../operations/WF11_Academic_Configuration_Revision_Migration_Runbook_2026-11-30.md#4-backup-and-restoration)

| Record counts at the migration boundary | Before | After |
| --- | ---: | ---: |
| Database tables / migration entries | 46 / 38 | 46 / 40 |
| Accounts / role assignments / role permissions / account overrides | 6 / 7 / 26 / 0 | 6 / 7 / 26 / 0 |
| Courses / subjects / sections | 2 / 1 / 1 | 2 / 1 / 1 |
| Curriculum versions / entries | 2 / 1 | 2 / 1 |
| Offerings / teaching assignments / NULL MIS codes | 1 / 1 / 1 | 1 / 1 / 1 |
| School years / semesters / enrollment evidence | 1 / 2 / 1 | 1 / 2 / 1 |
| Onboarding states / participations / participation subjects | 0 / 0 / 0 | 0 / 0 / 0 |
| Semester clearances / clearance requirements / fee obligations | 0 / 0 / 0 | 0 / 0 / 0 |
| Fee schedules / fee revisions / access audit rows | 2 / 2 / 94 | 2 / 2 / 94 |

### Loopback smoke and access

The existing `Start-CTUG-LAN.ps1 -Local` launcher started Django at `http://127.0.0.1:8000` and Vite
at `http://127.0.0.1:5173` using `config.review_decision_local_settings`. Session and CSRF returned
HTTP 200 through Vite. The CSRF response included the expected token and local cookie. Anonymous
configuration, readiness, lifecycle, fee and onboarding requests returned 401. The Instructor class-list
endpoint returned 503. Listeners were loopback only. This launch uses in-memory mail with the delivery worker
off through process-local settings. The `.env` file and production and LAN settings were preserved.

The table shows existing local switch values before and after restart. The matching Vite names add `VITE_`
to the listed backend names. Authorized reads were exercised in a read-only transaction using exact stored
permissions and existing role contexts. Interactive sign-in, role switching and authenticated UI navigation
remain unverified. Windows Computer Use stopped when it could not verify the browser URL.

| Feature | Backend switch | Before → after | Access evidence |
| --- | --- | --- | --- |
| Academic Settings, courses, subjects, sections and readiness | `WORKSPACE_ACADEMIC_CONFIGURATION_ENABLED` | On → On | School Admin and authorized Technical Super Admin service reads passed. |
| Curriculum | `WORKSPACE_ACADEMIC_CURRICULUM_WRITES_ENABLED` | On → On | Two existing versions loaded by authorized service. |
| Subject offerings | `WORKSPACE_ACADEMIC_OFFERING_WRITES_ENABLED` | On → On | The archived offering loaded and its legacy NULL was retained. |
| Instructor assignments | `WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED` | On → On | Authorized workload read passed. |
| School years and semesters | `WORKSPACE_ACADEMIC_PERIODS_ENABLED` | On → On | One school year and two semesters loaded. |
| Semester lifecycle and corrections | `WORKSPACE_ACADEMIC_PERIOD_TRANSITIONS_ENABLED`, `WORKSPACE_ACADEMIC_PERIOD_CORRECTIONS_ENABLED` | On → On | Draft activation preview passed. |
| Fee configuration and approval | `WORKSPACE_SEMESTER_FEE_CONFIGURATION_ENABLED`, `WORKSPACE_SEMESTER_FEE_APPROVAL_ENABLED` | On → On | Authorized fee read passed. |
| Current period | `WORKSPACE_ACADEMIC_CATALOGUE_ENABLED` | On → On | Authorized role metadata includes `academic.catalogue.read`. |
| Student Semester Onboarding | `WORKSPACE_STUDENT_ONBOARDING_ENABLED` | On → On | Both eligible Student contexts returned `no_active_semester`. First semester is Archived and Second semester is Draft. |
| Finalization, clearance creation and fee-obligation creation | `WORKSPACE_STUDENT_ONBOARDING_FINALIZATION_ENABLED` | On → On | These share the finalization gate. No Student was eligible to reach finalization in development. |
| Instructor class lists | `WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED` | Off → Off | At this smoke check, both definitions and Instructor bindings were absent. [Later local activation](#owner-authorized-instructor-class-list-activation) |

Both eligible School Admins had the required exact academic codes. The Technical Super Admin inherited
those codes through its stored Admin assignment. Instructor and Student contexts were refused academic
configuration reads. Readiness returned zero assessed active sections, and page 2 resolved to page 1 with
the same totals. The larger pagination and atomic onboarding tests are from the previous disposable run.
No academic write, semester activation, real clearance, fee obligation or permission change was performed
for smoke testing. [Previous isolated verification](../testing/TEST_RESULTS.md#30-november-2026--maintenance-tasks-26)

### Legacy academic reconciliation

| Record | Observed state | Authorized resolution | Status |
| --- | --- | --- | --- |
| Curriculum 1, BSIT year 1, `2026 Revised` | Published course-wide legacy version. The First semester contains `CC-212` Computer Programming. The Second semester has no entries. Offering 1 references the existing version. | Preserve the published version. Reconciliation requires the official BSIT year 1 Second semester subjects and a properly scoped replacement curriculum. | Deferred by owner |
| Offering 1, BSIT - 1A, `CC-212` Computer Programming | First semester of S.Y. 2026–2027, semester 1 is Archived. MIS is NULL. Teaching assignment 1 is recorded as Active. No onboarding, participation or clearance requirement references. | Keep the archived record and its assignment history. Reconciliation requires the official MIS code and an approved historical correction path. | Deferred by owner |

No authoritative curriculum or offering identifier was found in the available project and campus references.
Both records, their relationships and assignment history remain intact. [CTU Ginatilan Registrar](https://www.ctu.edu.ph/ginatilan/student-life/registrar/)

### Owner-authorized Instructor class-list activation

On 30 November 2026 the owner accepted the backup, restoration verification and both applied migrations
and authorized the two pending Instructor reads for loopback development. The validated catalogue v2.3
chain retains both v2.0 definitions as ordinary, assignment-scoped reads and includes both Instructor
defaults. The academic provisioning operator, application Admin account 3, has no Instructor assignment.

At 21:51 Asia/Manila, `provision_instructor_class_lists_local_dev` verified the starting state, then
created `clearance.assignments.self.read` and `clearance.requests.assigned.read` and their two active
Instructor bindings in one transaction. It appended four attributable receipts. Read-only verification
returned `VERIFIED`. Row counts changed from 23 to 25 in `permissions`, 26 to 28 in `role_permissions`,
and 94 to 98 in `access_audit_logs`. Every prior row in those three tables and all other 43 tables
matched their pre-change snapshots. The database still has 40 migration entries and zero account
overrides. [Local provisioning procedure](../operations/WF11_Academic_Configuration_Revision_Migration_Runbook_2026-11-30.md#8-local-instructor-class-list-activation-30-november-2026)

The loopback launcher enabled the Django and Vite class-list switches. Both eligible Instructor
contexts passed the live service check and received empty current class lists. Requests for the archived
roster and a missing roster produced the same not-found result. Admin, Technical Super Admin and Student
contexts were refused class-list access. Authorized School Admin and Technical Super Admin contexts
passed configuration, teaching workload, readiness, fee and lifecycle reads. Both class-list routes
and the other probed academic routes returned HTTP 401 to anonymous requests. Session and CSRF
initialization returned 200 through Vite and Django.

Onboarding and finalization are enabled. Both eligible Student contexts returned `no_active_semester`.
School Admin will configure and activate the appropriate semester. The owner approved keeping curriculum
1 and archived offering 1, including its NULL MIS code and assignment history, until official information
is available. That reconciliation is deferred and local academic features are available.

Focused checks passed on disposable MySQL (13 tests), in the launcher registry (8 tests) and in the
onboarding frontend suite (11 tests). These cover the audited provisioning, rollback and retry behavior,
Explicit Deny, selected role, assignment-scoped reads and onboarding through the application routes.
The browser access host was unavailable for live interactive verification. Workflow Human Approval awaits
user acceptance testing. Independent governance review remains open.

## Academic Configuration data reset assessment

**30 November 2026, 22:12–22:13 Asia/Manila. Verdict BLOCKED.** The owner authorized a data-only
reset on `ronald` at `6796ffa3d6c2cdca8394749734c59378eb27bcbc`, subject to retaining Academic
Configuration records referenced by protected data. The verified target was `ctug_workspace` on
loopback MySQL 8.4.13, port 3306, server UUID `572f22ac-f59d-11f0-9fed-47ab84955e15`. The
operator connected over TLS with foreign-key checks enabled. Django models, the applied migration
ledger, Full Schema and live MySQL agreed on the nine in-scope tables and their 29 incoming foreign
keys. All 29 use MySQL `NO ACTION` and Django `PROTECT`.

| In-scope table | Before | After | Protected reference |
| --- | ---: | ---: | --- |
| `school_years` | 1 | 1 | Year 1 is referenced by both retained semesters and `academic_period_audit_logs.school_year_id`. |
| `semesters` | 2 | 2 | `finance_semester_fee_schedules.semester_id` references both. `academic_enrollment_evidence.semester_id` also references semester 1. |
| `academic_courses` | 2 | 2 | `academic_enrollment_evidence.course_id` references course 1. Configuration audit entity IDs reference both courses. |
| `academic_subjects` | 1 | 1 | `academic_enrollment_evidence_subjects.subject_id` references subject 1. |
| `academic_sections` | 1 | 1 | Configuration audit entity IDs and the offering creation audit payload reference section 1. |
| `academic_curriculum_versions` | 2 | 2 | `academic_configuration_audit_logs.entity_id` references versions 1 and 3 as curriculum entities. |
| `academic_curriculum_subjects` | 1 | 1 | Configuration audit payloads record `curriculum_subject_id=2`. The retained offering also references it. |
| `academic_subject_offerings` | 1 | 1 | Configuration audit entity IDs reference archived offering 1. |
| `academic_teaching_assignments` | 1 | 1 | The protected teaching audit payload records `new_value.assignment_id=1`. |

The reset's protected-reference rule was applied to explicit academic IDs in audit fields and payloads.
All 12 rows had a protected reference. The operation deleted zero rows.

### Fresh encrypted backup and integrity

The loopback app was quiesced for backup and final comparison. The fresh consistent backup was
captured at 22:12:14 in the owner-protected Windows DPAPI vault
`.local/wf11-inventory-private/wf11-academic-reset-20261130-221214-44924607.sql.dpapi` (150,086 bytes).
Ciphertext SHA-256 `2cae9eba398aad143542448b9465db460621ce181affe16d92aae2139b8a43c8`.
All 46 table counts and row hashes are recorded in the companion encrypted baseline.

Restoration was verified at 22:12:53 on independent MySQL instance
`1e51df8e-ecc8-11f1-8eb9-36d6d7d82b35`, using a named pipe with TCP, MySQL X and scheduled events off.
The restore installed foreign keys with checks enabled and matched all table counts, row hashes,
schema metadata and 40 migration entries. The comparison normalized 36 equivalent character-set
spellings in DDL text. The disposable instance was shut down and its working directory was removed.

At 22:13:09, all 46 live tables matched their baseline contents, row counts, schema and
auto-increment values. This included the 6 accounts, 7 role assignments, 28 permission bindings,
both Instructor class-list permissions and bindings, audit trails, enrollment evidence, clearance,
finances, notifications and sessions. The migration ledger still contained 40 entries. Django checks
confirmed no pending migrations or model drift. Both source and restore passed 103 foreign-key checks,
95 unique-index checks and validation of 78 enforced CHECK constraints, with zero violations.

### Application verification

`Start-CTUG-LAN.ps1 -Local` restarted Django and Vite on `127.0.0.1:8000` and `127.0.0.1:5173`.
All 19 feature entries matched the previous launch. CSRF and anonymous session initialization returned 200.
Ten anonymous Academic Settings, class-list, onboarding and Account Management requests returned 401.
Live read-only checks confirmed that both School Admin contexts and the Technical Super Admin context
could read the existing academic setup. The Technical Super Admin context retained its six effective
governance codes. Both eligible Instructors could be selected for assignments and had empty current
class lists. Both Student contexts returned `no_active_semester`.

An isolated copy of the verified backup passed normal School Admin sign-in, active-role session
selection and ten authenticated route checks for Academic Settings and Account Management. The
synthetic test account rolled back and the disposable instance was removed. The retained configuration
is still visible in development, so a blank Academic Configuration setup could not be verified there.

## Academic Configuration reset under the owner amendment

**1 December 2026, 08:43 Asia/Manila. Partially reset.** The owner authorized a one-time cleanup
from `0a5343e6085bb78adfc627d2f5f46c09c0f8650f` on `ronald`. The database was the verified
loopback `ctug_workspace` MySQL 8.4.13 instance on port 3306. The amended assessment treats
plain audit entity IDs and payload IDs as historical information. Actual foreign keys and the
retention of Archived periods, offerings and teaching history governed the result. [WF-11.01](../workflows/CTU-G_Workspace_System_Workflow_Catalogue.md#wf-1101--manage-authorized-academic-period-settings)

The previous backup checksum and restoration proof verified successfully. Its contents differed from
the current fee schedules, revisions, finance audit log and session table. A fresh encrypted backup
was captured at 08:42:48 in
`.local/wf11-inventory-private/wf11-academic-reset-20261201-084248-f227ab58.sql.dpapi`. Its ciphertext
SHA-256 is `696ad4b1a97a8dcc7e5317fa03b20ee942f5590d7d5568e77087cf7baf1163ec`.
At 08:43:03, an independent named-pipe-only MySQL restore under UUID
`26be5329-ed20-11f1-b9a0-36d6d7d82b35` matched all 46 tables and 40 migration entries. The live
snapshot still matched the verified backup immediately before deletion.

The transaction deleted draft curriculum 3, then course 2 (`BIT-CT`), using only their
primary keys. The deletion order followed the verified foreign-key graph.

| Table | Before | After | Result |
| --- | ---: | ---: | --- |
| `academic_teaching_assignments` | 1 | 1 | Assignment 1 retained as Archived-period teaching history. |
| `academic_subject_offerings` | 1 | 1 | Offering 1 retained as Archived-period offering and assignment history. |
| `academic_curriculum_subjects` | 1 | 1 | Entry 2 is referenced by offering 1. |
| `academic_curriculum_versions` | 2 | 1 | Draft version 3 deleted. Entry 2 references retained version 1. |
| `academic_sections` | 1 | 1 | Section 1 is referenced by offering 1. |
| `academic_subjects` | 1 | 1 | Subject 1 is referenced by enrollment evidence and the retained offering and entry. |
| `academic_courses` | 2 | 1 | Course 2 deleted. Course 1 is referenced by evidence, section and curriculum. |
| `semesters` | 2 | 2 | Both have fee schedules. Semester 1 is Archived and has enrollment evidence. |
| `school_years` | 1 | 1 | Year 1 is referenced by both retained semesters. |

`finance_semester_fee_schedules` has two rows. Schedule 1 belongs to Archived semester 1 and points
to Approved revision 1. Schedule 2 belongs to Draft semester 2 and points to Approved revision 2.
It also has Draft revision 3. There are three rows in `finance_semester_fee_revisions` and five
associated audit rows (two for schedule 1's revision and three for schedule 2's revisions).
`academic_enrollment_evidence` row 1 is Verified and links semester 1 to course 1. Its one
`academic_enrollment_evidence_subjects` row, ID 1, links it to subject 1. Its verification audit
event was preserved. There are zero associated participation, onboarding, clearance or fee-obligation
rows. This local schema has no implemented payment, receivable or expense tables.

The verified change was limited to two rows. All retained rows matched their baseline hashes,
including 129 access, academic and finance audit entries. Tables, schema, indexes, constraints and
auto-increment counters matched. Foreign-key checks stayed enabled. All 103 foreign-key checks,
95 unique-index checks and 78 enforced CHECK constraints passed. The database retained its 40
migration entries, with no pending migrations or model drift.

The loopback restart retained all 19 launch feature entries. Session and CSRF checks returned 200.
Anonymous Academic Configuration and Instructor class-list requests returned 401. Authorized
School Admin and Technical Super Admin service reads returned one course and one curriculum.
Student onboarding still reports no active semester. Further deletion involving Finance or
Enrollment Verification requires separate owner authorization. Archived-period and teaching
history remain subject to WF-11.01 retention.

## Academic Configuration reset completion

**1 December 2026, 08:51 Asia/Manila. Complete.** The owner explicitly authorized the remaining
17 rows in the local development database from `16981ecdeb5ab0a84f2951ee94b220c98750772c` on
`ronald`. The operation targeted `ctug_workspace` on loopback MySQL 8.4.13 (port 3306, UUID
`572f22ac-f59d-11f0-9fed-47ab84955e15`) over TLS. This was one-time database maintenance. The
normal WF-11.01 archival and deletion rules continue to apply in the application.

The previous archive passed checksum and restoration-proof checks. Since it preceded the deletion
of draft curriculum 3 and course 2, a fresh Windows DPAPI archive was captured at 08:50:59.
Its path is `.local/wf11-inventory-private/wf11-academic-reset-20261201-085059-f61f2f78.sql.dpapi`
and its ciphertext SHA-256 is `ba4d343e717661b905d81c38d89e450a0d1ed61255de596be909f4ef84ce0e0b`.
At 08:51:13 an independent named-pipe restore (UUID `4b207d09-ed21-11f1-86d2-36d6d7d82b35`)
matched all 46 tables and 40 migration entries. The exact 17-row transaction passed on that
isolated instance before its working directory was removed.

The preflight found 34 inbound foreign keys, including 17 from outside the deletion scope with
zero referencing rows. There were zero participation, onboarding, clearance and fee-obligation
rows. The schema had no payment, receivable or expense tables. Inside one transaction, the
operator cleared the two nullable approved-revision pointers on schedules 1 and 2, then followed
the child-first foreign-key order. Both schedules were deleted in that transaction. Foreign-key
enforcement remained enabled and the row and schema comparisons passed before commit.

| Table | Deleted IDs | Before | After |
| --- | --- | ---: | ---: |
| `finance_semester_fee_revisions` | 1, 2, 3 | 3 | 0 |
| `finance_semester_fee_schedules` | 1, 2 | 2 | 0 |
| `academic_enrollment_evidence_subjects` | 1 | 1 | 0 |
| `academic_enrollment_evidence` | 1 | 1 | 0 |
| `academic_teaching_assignments` | 1 | 1 | 0 |
| `academic_subject_offerings` | 1 | 1 | 0 |
| `academic_curriculum_subjects` | 2 | 1 | 0 |
| `academic_curriculum_versions` | 1 | 1 | 0 |
| `academic_sections` | 1 | 1 | 0 |
| `academic_subjects` | 1 | 1 | 0 |
| `academic_courses` | 1 | 1 | 0 |
| `semesters` | 1, 2 | 2 | 0 |
| `school_years` | 1 | 1 | 0 |

The final snapshot at 08:51:24 matched all 33 out-of-scope table hashes, including accounts,
profiles, roles, permissions, sessions and the 129 audit records with their original payloads.
Schema, constraints, indexes and auto-increment values matched across all 46 tables. Integrity
checks passed for 103 foreign keys, 95 unique indexes and 78 enforced CHECK constraints. All 40
migration entries matched, and there were no pending migrations or model drift.

The loopback application restarted with all 19 launcher feature entries preserved. Session and
CSRF initialization returned HTTP 200. Anonymous protected requests returned 401. In the actual
database, authorized School Admin and Technical Super Admin reads returned empty school-year,
course, subject, section, curriculum and fee lists. Both Instructor accounts remained eligible
for future assignments and had empty class lists. Both Student contexts reported
`no_active_semester`.

Two isolated browser render checks passed with synthetic empty API responses. They covered
School years and all six Academic Configuration tabs, including the period prerequisite in
Subject offerings and Instructor assignments.

### Owner acceptance

The owner accepted the Academic Configuration reset and its recorded verification results as complete
at commit `0cceca41fc0ecaf2f9a2c40df80139cc9e097d70` on `ronald`. The loopback application is
running for manual user acceptance testing. The owner will rebuild the academic configuration
through the School Admin interfaces. Workflow Human Approval remains pending that testing.

## Academic Configuration AC-V01 and AC-V02 — 1 December 2026

`academic.0007_subject_mis_code_section_adviser` follows `academic.0006_offering_mis_code_semester_unique`
and depends on the configured account model. It adds `academic_subjects.mis_code` as nullable
`varchar(20)` and `academic_sections.adviser_account_id` as a nullable foreign key to
`accounts.account_id`. The migration leaves both values `NULL` for pre-existing rows. The Django
relationship uses `SET_NULL` when an account can be deleted. MySQL enforces the foreign key without
cascading section deletion.

MySQL 8.4.13 verified a fresh installation and a populated `0006` upgrade. The upgrade test
compared pre-existing column values across academic, account, access-control, clearance and finance
tables, including their audit and historical relationships. The Subject unit checks, the Class
Section natural key and the offering MIS code constraints remained enforced. Full Schema section 8
was regenerated from the disposable schema, and the Django autodetector reported zero drift.
[Full Schema](full_schema.dbml) · [Test Results](../testing/TEST_RESULTS.md#1-december-2026--academic-configuration-ac-v01-and-ac-v02)

At implementation handoff, application to `ctug_workspace` awaited separate owner authorization.

### Owner-authorized local application of academic.0007

On 1 December 2026, the owner authorized `academic.0007_subject_mis_code_section_adviser` on
`ctug_workspace`. The preflight ran from clean `ronald` at
`16506add8137065fc8e5d894c6ce96fa494d0e4e`. Django connected over TLS to MySQL 8.4.13 at
`127.0.0.1:3306`, server UUID `572f22ac-f59d-11f0-9fed-47ab84955e15`. The migration graph
contained exactly one pending forward step and the source ledger held 40 entries. The operator
stopped the launcher's Django, Vite and outbox worker process trees before the backup and live verification.

| Check | Execution evidence, Asia/Manila |
| --- | --- |
| Fresh encrypted backup | Captured at 19:37:16 as `.local/wf11-inventory-private/wf11-ac-v01-v02-20261201-193716-5ba495c6.sql.dpapi` using Windows CurrentUser DPAPI. The 151,910-byte ciphertext has SHA-256 `98bacc2f130b97b4e026920b231b8897e5d1a6d424b03fc26e833be5a38f77cb`. The consistent InnoDB dump stayed in memory before encryption. Source write counters and snapshots matched across the backup. |
| Verified restoration | At 19:37:27 the independent MySQL instance `9158cc3f-ed7b-11f1-a47c-36d6d7d82b35` matched all 46 tables, row hashes, column and key metadata, and 40 migration entries. Restoration used a named pipe with TCP, MySQL X and events off. MySQL validated the restored foreign keys when they were installed. The DDL comparison normalized 36 equivalent character-set spellings. |
| Rehearsal | Django applied the single target on the restored copy. Its generated DDL SHA-256 was `7410de0f3f27cd4e4658c1271e6721d79e0675248d4d775145e8932b49cc6545`. The existing rows and migration history matched the backup. The isolated browser signed in normally and passed both workflows. The isolated server shut down and its directory was removed. |
| Local application | Django applied `0007` at 19:44:51 using the same generated DDL. At 19:44:52 all pre-existing row hashes matched across the 46 tables, projecting the original columns on Subjects and Class Sections. The 40 original ledger rows, including their timestamps, matched, and the one added entry was `0007`. `showmigrations`, the Django system check and the migration drift check passed. |
| New columns and integrity | MySQL reported nullable `academic_subjects.mis_code` as `varchar(20)` and nullable `academic_sections.adviser_account_id` as `int`. The latter references `accounts.account_id` with `NO ACTION` for deletion and update. The one existing Class Section retained its identity and read back with a `NULL` Adviser. There were zero existing Subjects. The 104 foreign-key and 95 unique-index checks found zero violations. All 78 CHECK constraints were enforced. |

The verified snapshots cover accounts, permissions, sessions, audits, academic and enrollment
records, and clearance and finance tables. Subject offerings and Instructor assignments each
contained zero rows both before and after, and their schema, relationships and constraints matched.

The existing `Start-CTUG-LAN.ps1 -Local` launcher restarted Django and Vite on loopback, with the
19-entry feature registry reporting Ready and Active Role switching on. The verification launch
used process-local in-memory mail with the delivery worker off. At 19:45:03, the dashboard, session
and CSRF routes returned HTTP 200. The five protected endpoints checked returned HTTP 401 for an
anonymous client. Read-only School Admin checks found one Class Section and two eligible Instructor
candidates. The source smoke checks performed zero writes.

The isolated browser used the real Vite and Django application on the migrated restore. It verified
Subject MIS code creation, editing, listing and search, with case and leading zeros in MySQL. It
verified the Class sections wording and Adviser lookup by name and CTU-G ID, assignment,
replacement and clearing. The source database contains the owner's records for manual acceptance.
WF-11.01 Human Approval remains pending.

## Academic Configuration AC-V03, AC-V04 and AC-V05 — 1 December 2026

`academic.0008_semester_deactivated_status` follows `academic.0007_subject_mis_code_section_adviser`.
It implements the owner-approved AC-V04 lifecycle (1 December 2026).

- It appends `Deactivated` to the `semesters.status` ENUM, widening the Django field from 8 to 11
  characters. Existing stored values keep their meaning, and the default stays `Draft`.
- It replaces the CHECK `semesters_lifecycle_consistent` with one that adds a Deactivated branch:
  activated, not closed or archived, and complete dates.
- `semesters_active_slot_matches_status` is unchanged, so a Deactivated row can never hold the
  single Active slot.
- No row is rewritten, and no table, column, index or foreign key is dropped.
- Reversing it requires that no semester is Deactivated, because MySQL refuses the narrower ENUM and
  the older CHECK for such a row.

**AC-V03/AC-V05 need no schema change.** Instructor Subject Assignments create the internal
`academic_subject_offerings` class records with `mis_code = NULL`. Each record still points to its
curriculum entry, and the natural key `(semester_id, section_id, subject_id)` identifies it. The
effective MIS code is the Subject's (`academic_subjects.mis_code`), unless a historical offering
recorded its own code, which is preserved and takes precedence.

`UNIQUE(semester_id, mis_code)` from `academic.0006` therefore no longer conflicts with assigning
one Subject to several class sections, because MySQL NULLs never collide. It now constrains only
historical offering codes. The existing natural key and `academic_teaching_one_active` prevent
duplicate classes and conflicting assignments. No MIS code is fabricated or suffixed, and no global
Subject MIS uniqueness is introduced.

**Verification.** MySQL 8.4.13 verified the following:
- A fresh installation, through the schema reconciliation and the full suite.
- A populated `0007` → `0008` upgrade (`apps.academic.test_academic_migration_0008`) with
  participation, clearance, fee and audit rows. It compared every pre-existing row and then
  performed a deactivation and reactivation on the upgraded database.
- The earlier `0005` and `0007` upgrade tests, now ending at `0008`.

Full Schema section 8 was regenerated from the disposable schema, and the Django autodetector
reported zero drift.
[Full Schema](full_schema.dbml) · [Test Results](../testing/TEST_RESULTS.md#1-december-2026--academic-configuration-ac-v03-ac-v04-and-ac-v05)

`academic.0008` has **not** been applied to `ctug_workspace`. Applying it requires separate owner
authorization, a verified backup and the usual rehearsal. Until then the local development database
remains at `academic.0007`, and code from this change must not run against it: the new status
cannot be stored there.

**Open owner decisions.**
- Whether a class's MIS code should be frozen at onboarding finalization, or keep following later
  Subject MIS edits (current behavior). Historical offering codes are already frozen.
- Whether the proposed `UNIQUE(semester_id, mis_code)` policy for historical offering codes should
  be kept, confirmed or retired.

## Academic Configuration AC-V06 — 2 December 2026

`academic.0009_subject_units` follows `academic.0008_semester_deactivated_status`. It replaces
`academic_subjects.lecture_units` and `lab_units` with one `units` DECIMAL(3,1) NULL column
(Django `DecimalField(max_digits=3, decimal_places=1, null=True, blank=True)`). Because MySQL DDL is not
transactional, the operations run in this order:

1. **Integrity check before any schema change.** If any Subject has both `lecture_units` and `lab_units`, the
   migration raises `UnitsConversionRefused`, names the `subject_id` values and changes nothing. The previous
   CHECK `academic_subjects_units_exclusive` should make this impossible; the check proves it instead of
   assuming it.
2. Add `units`.
3. **Exact copy inside MySQL.** `units = COALESCE(lecture_units, lab_units)` copies between columns of the
   same DECIMAL(3,1) type, so values are copied without rounding or truncation. NULL stays NULL and 0.0 stays
   0.0. Every row is then compared with the null-safe `<=>`, and any mismatch stops the migration before a
   column is dropped.
4. Only after a successful conversion: drop CHECK `academic_subjects_units_exclusive` and the two-column CHECK
   `academic_subjects_units_range`, add the one-column CHECK `academic_subjects_units_range` (0.0–30.0), then
   drop `lecture_units` and `lab_units`.

Subject IDs, codes, MIS codes, versions and timestamps are not touched, and no other table changes.

| Lecture Units | Laboratory Units | Units |
| --- | --- | --- |
| 3.0 | NULL | 3.0 |
| NULL | 1.0 | 1.0 |
| 2.5 | NULL | 2.5 |
| NULL | NULL | NULL |
| 0.0 | NULL | 0.0 |

**Reverse (rollback rehearsal only).** The lecture/laboratory classification cannot be recovered, so every
`units` value returns to `lecture_units` and `lab_units` stays NULL. Values are kept exactly.

**Verification.** MySQL 8.4.13 verified the following (`apps.academic.test_academic_migration_0009`):
- The specification's conversion table, plus 30.0, 0.5 and laboratory 0.0, converted exactly.
- Subject IDs and every pre-existing row of the academic, account, access-control, clearance and finance
  tables were unchanged apart from the unit columns, including participation, clearance, fee and audit
  rows created by a real onboarding finalization.
- The obsolete columns and the exclusivity CHECK are gone, and the new range CHECK is enforced.
- A Subject with both values refused the migration before any DDL, with both values preserved.
- The reverse kept every value.

The `0005` and `0007`/`0008` upgrade tests and the fresh-schema reconciliation also pass. Full Schema
section 8 was regenerated, and the Django autodetector reported zero drift.

**Database precision.** DECIMAL(3,1) stores one decimal place and the CHECK enforces 0.0–30.0. MySQL rounds a
value with more decimal places rather than rejecting it, so the frontend and the services refuse extra
precision before any value reaches the database.

`academic.0009` had **not** been applied to `ctug_workspace` when AC-V06 was committed, so the database remained at
`academic.0007` while the code expected both migrations. **Superseded on 2 December 2026:** both migrations were
applied with owner authorization; see the next section.

### Owner-authorized local application of academic.0008 and academic.0009

**Incident.** After the launcher was restarted on the AC-V06 code (`d98e273`), the Subjects interface showed
"Academic configuration is unavailable. Academic configuration is not available right now."

- **Root cause.** `ctug_workspace` was still at `academic.0007`, and Django reported 2 unapplied migrations at startup.
  The Subject model selects `academic_subjects.units`, which `0009` creates.
- **Failing request.** `GET /api/v1/academic/config/subjects/` failed with MySQL `OperationalError` 1054
  ("Unknown column 'academic_subjects.units' in 'field list'"). The configuration API maps a database error to HTTP
  503 `academic_configuration_unavailable`, and the frontend shows that code as the message above.
- **Affected.** Every query that loads a Subject failed in the same way: Curriculum detail and subject pickers,
  Instructor Subject Assignments, Academic Readiness and the onboarding subject options. Deactivating a semester
  would also have failed, because the `semesters.status` ENUM lacked `Deactivated` (`0008`).
- **Not affected.** Courses, Class sections, the Curriculum list and School years & semesters still returned 200
  for the same session, so HDAC and the feature switches were not the cause.

The correction was the pending schema, not a code change. No safeguard was relaxed.

**Execution.** The owner authorized `0008` and `0009` under the `0007` safeguards. The preflight ran from clean
`ronald` at `d98e2731414041ca2a402e4d4b6043c144cbb3bb`. Django connected over TLS to MySQL 8.4.13 at
`127.0.0.1:3306`, server UUID `572f22ac-f59d-11f0-9fed-47ab84955e15`.

- **Plan.** The migration graph held exactly two forward steps, `0008` then `0009`, and the ledger held 41 entries.
- **Pinned code.** The generated DDL, the operation types and the SHA-256 of both migration files matched the
  reviewed versions.
- **No refusal possible.** No Subject had both lecture and laboratory units. All 7 Subjects had neither, and the
  semesters were 1 Draft and 1 Active.
- **Quiet database.** The CTU-G launcher's Django, Vite and outbox-worker process trees were stopped after their
  launcher ownership was verified. The owner closed an idle MySQL Workbench connection, so the database was quiet.

| Check | Execution evidence, Asia/Manila |
| --- | --- |
| Fresh encrypted backup | Captured at 03:13:12 as `.local/wf11-inventory-private/wf11-ac-v06-20261202-031312-f8b08583.sql.dpapi` using Windows CurrentUser DPAPI. The 164,118-byte ciphertext has SHA-256 `2d8efdfda6846fc71e66a4990151858fd7b48c9b69c44de5988c2c6a39d4e4c2`. Snapshots, constraint rules, per-Subject unit values and source write counters matched before and after the dump. |
| Verified restoration | At 03:13:29 the independent MySQL instance `46693779-edbb-11f1-993e-36d6d7d82b35` matched all 46 tables, row hashes, column and key metadata, and 41 migration entries. Restoration used a named pipe with TCP, MySQL X and events off. The DDL comparison normalized 36 equivalent character-set spellings. |
| Rehearsal | Django applied `0008` and `0009` on the restored copy. The generated DDL SHA-256 was `e7dc80d93bd908c03e3fa974ad6ed5691e5073d40eb36760189d67183139c93a`. The checks below held, and `showmigrations`, the system check and the drift check passed. The isolated server shut down and its directory was removed. |
| Isolated browser smoke | Real Vite and Django on the migrated restore, headless Edge, with every request outside the Vite origin aborted. A synthetic School Admin signed in normally. School years & semesters, Courses, Subjects, Class sections, Curriculum and Instructor subject assignments each loaded: the main request returned 200, no academic request failed, and no unavailable message appeared. 15 read endpoints returned 200, including curriculum detail, readiness and assignment subject options. Units 2.55 was refused inline; a Subject was created with 2.5, found by MIS code, then edited to 1.5 with a new MIS code. MySQL stored `1.5`. |
| Local application | Django applied both migrations at 03:13:58 using the same generated DDL. At 03:13:59 the result matched the rehearsal: the Subject and semester results, the CHECK changes, the integrity counts, the protected row counts and 43 ledger entries. The 41 original ledger rows, including their timestamps, matched, and the two added entries were `0008` and `0009`. `showmigrations`, the Django system check and `makemigrations --check` passed. |
| Data preservation | The 43 tables other than `semesters`, `academic_subjects` and the `django_migrations` ledger were identical in definition and row hash. `semesters`: 2 rows with unchanged data; only the ENUM gained `Deactivated` and the lifecycle CHECK gained the Deactivated branch. `academic_subjects`: 7 rows, and every non-unit column hashed the same. `units` equals `COALESCE(lecture_units, lab_units)` for every Subject (here NULL for all 7), with the same DECIMAL(3,1) NULL type. `lecture_units`, `lab_units` and `academic_subjects_units_exclusive` are gone, and `academic_subjects_units_range` now reads `((units is null) or ((units >= 0) and (units <= 30)))`. The 104 foreign-key and 95 unique-index checks found zero violations, and all 77 remaining CHECK constraints are enforced. |

**Restart and verification.**

- **Launcher.** At 03:14:25, `Start-CTUG-LAN.ps1 -Local` restarted Django and Vite on loopback, with the 19-entry
  feature registry Ready. It used the owner's existing `.env` email settings, SMTP with its delivery worker; the one
  earlier queued notification is not sent automatically. The backend log no longer reports unapplied migrations,
  and no 5xx response was logged.
- **Live read check at 03:14:45.** It ran in a MySQL session set to READ ONLY, with an unsaved in-memory session and
  no sign-in. The real GET views were dispatched through Django's URL resolver as an existing School Admin, and all
  20 returned 200: school years, courses, subjects (list and search), class sections and advisers, the curriculum
  list and detail, semesters, and assignments, assignment subjects, instructors, readiness and subject options for
  both semesters. The Subjects API returns `units` (NULL for the 7 Subjects) and none of the retired fields.
- **Anonymous HTTP through Vite.** The dashboard views, session and CSRF routes returned 200. The six protected list
  endpoints returned 401, not 503.

`ctug_workspace` is at `academic.0009`, with no pending migrations. WF-11.01 Human Approval remains pending.

## MT-04 Signature Management — 2 December 2026

Two new forward migrations, created after inspecting the existing schema (the planned ERD table `signatures` did not
exist; `clearance_requirements` had no sign-off record). Neither changes an existing table.

| App / migration | Slice | Tables and columns | Depends on | Isolated test result | Applied to `ctug_workspace` |
| --- | --- | --- | --- | --- | --- |
| `signatures.0001_signatures` | MT-04 account signatures with versions | New `signatures` (`account_id` FK PROTECT; `version`; private `image` LONGBLOB; `content_type` CHECK `image/png`; `sha256`; `byte_size` CHECK 1–300000; `width` 60–1000 and `height` 20–400 CHECK; `source` ENUM drawn/uploaded; `is_active`, `active_slot`, `deactivated_at` with a state-consistency CHECK; UNIQUE (`account_id`, `version`) and UNIQUE (`account_id`, `active_slot`) = at most one active version). New append-only `signature_audit_logs` (actor, account, signature, previous signature, action ENUM created/replaced/deactivated, version, sha256, acting role). All foreign keys PROTECT | `accounts` (AUTH_USER_MODEL) | Applied on every isolated run; `apps.signatures.test_mt04_migrations` 2/2, `test_mt04_signatures` 9/9 | **Yes**, 3 Dec 2026 21:09:51 +08:00 (see below) |
| `clearance.0002_requirement_signoffs` | MT-04 signing integration (WF-06 dependency) | New `clearance_requirement_signoffs` (`requirement_id` OneToOne PROTECT; `signer_account_id`; nullable `acting_role_id` FK `roles`; `decision` ENUM `approved` with CHECK; `signature_id` FK PROTECT to the exact version used; `signature_sha256`; `signed_at`) | `clearance.0001`, `signatures.0001`, `access_control.0005` | Applied on every isolated run (same suites) | **Yes**, 3 Dec 2026 21:09:51 +08:00 (see below) |

**Rollback guard.** MySQL DDL is not transactional, so each migration ends with a `RunPython` whose reverse runs
first and refuses before any DDL: `clearance.0002` while any sign-off exists (`SignoffRollbackRefused`), and
`signatures.0001` while any signature version or audit row exists (`SignatureRollbackRefused`). A rollback can
never discard signature history or a recorded approval. Forward, both are pure table creation.

**Verification** (MySQL 8.4.13, `apps.signatures.test_mt04_migrations`):
- **Fresh install** (every isolated run migrates an empty database): the three tables, their columns, the five
  foreign-key targets, both UNIQUE indexes, the five named CHECKs, and `image` as LONGBLOB. Raw-SQL inserts prove
  the database itself refuses a second active version, a duplicate version, version 0, a non-PNG type, an oversized
  or out-of-range image, an inconsistent active state and an unknown source.
- **Populated upgrade**: a real Enrollment Verification finalization (participation, clearance requirements, fee
  obligation) is rolled back to `clearance.0001` with `signatures` unapplied, then migrated forward. The accounts,
  roles, assignments, permissions, bindings, overrides, participations, clearances, requirements and fee
  obligations are identical (every column) before, between and after. A real requirement is then signed.
- **Rollback refusal**: with a sign-off present the reverse refuses and nothing changes; with only signature
  history present the empty sign-off table reverses and `signatures.0001` refuses, keeping every version.

The schema reconciliation now also covers the `signatures` app, Full Schema was regenerated from it, and the
Django autodetector reports zero drift.

**Not applied (as of 2 Dec 2026).** Superseded by the 3 December maintenance window below.

## MT-03 / MT-04 activation on `ctug_workspace` — 3 December 2026

Owner-authorized local maintenance window (runbook `docs/operations/MT03_MT04_Activation_Runbook_2026-12-03.md`).
Only `signatures.0001_signatures` and `clearance.0002_requirement_signoffs` were authorized and applied; no reset, no
other migration, no change to existing rows. Code: `ronald` at `086ed0d` (merge of `mt03-mt04-activation`).

| Step | Result |
| --- | --- |
| Inspect (read-only) | MySQL 8.4.13, server `572f22ac…`, TLS; ledger 43, 46 tables; plan exactly the two migrations (file SHA-256 and operations pinned; DDL SHA-256 `4988f40f…64980`); nothing provisioned; actor account 3 = active approved Admin without Technical Super Admin; no other client, no open transaction |
| Stop writers | Verified launcher server trees stopped (Django, Vite, delivery worker); the launcher removed its record |
| Fresh backup | `wf11-mt0304-20261203-210620-1daa1e3b` (DPAPI, 169,638 bytes, SHA-256 `8691334a…231c5`); integrity 104 FKs, 95 unique indexes, 77 CHECKs, 0 violations; source write counters unchanged during the dump |
| Independent restore | Disposable named-pipe `mysqld` (UUID `ab9ebd92…`): snapshot equal to the baseline (46 tables, 43 ledger rows), 0 violations; directory removed afterwards |
| Rehearsal on the copy | Both migrations; both provisionings; preservation, integrity and relationship checks; launcher readiness; real-stack smoke under the actual LOCAL settings and v2.5 policy (synthetic accounts in the copy only) |
| Apply (live) | Applied 21:09:51 +08:00; verified 21:09:53. Results identical to the rehearsal |

**Verified on `ctug_workspace` after applying:**
- Ledger 43 → 45; tables 46 → 49 (`signatures`, `signature_audit_logs`, `clearance_requirement_signoffs`, all empty);
  9 new foreign keys and 13 new CHECK constraints, all on the new tables; every existing table's definition and rows
  unchanged; Django `post_migrate` appended 3 content types and 12 framework permissions without changing existing rows.
- Integrity after provisioning: 113 foreign keys, 101 unique indexes, 90 enforced CHECKs, 0 violations. `check` and
  `makemigrations --check` clean; no pending migrations.
- Provisioning (both commands NOT_STARTED → ACTIVATED → VERIFIED): MT-03/MT-04 +2 permissions, +4 bindings
  (Technical Super Admin → `access_control.roles.custom.manage`; Instructor, Treasurer, Admin →
  `clearance.signatures.self.manage`), +6 receipts; v2.5 +1 permission, +1 binding (Technical Super Admin →
  `access_control.delegate.clearance`), +2 receipts. Receipts use the fixed reason `permission_change`. No other row
  in `permissions`, `role_permissions` or `access_audit_logs` changed.

**Rollback.** Restore the fresh backup above (verified restorable), or use the guarded reverse migrations while the new
tables are empty. Both refuse once a signature or sign-off exists.

## MT-03 catalogue v2.6 provisioning on `ctug_workspace` — 4 December 2026

Owner-authorized local maintenance window for the consolidated v2.6 delegation scope
(`docs/security/MT03_V2_6_Consolidated_Approval_Package_2026-12-03.md`, owner record
`MT03_V2_6_Owner_Local_Development_Authorization_2026-12-03.md`). **No migration** (none pending or authorized; ledger
stays 45). Only `provision_access_control_v2_6_delegation_local_dev` ran. Code: `ronald` at `74c1f49` (merge of
`mt03-final-completion`).

| Step | Result |
| --- | --- |
| Inspect (read-only) | MySQL 8.4.13, server `572f22ac…`; ledger 45, 49 tables, empty plan; MT-03/MT-04 and v2.5 VERIFIED, v2.6 NOT_STARTED; actor account 3 = active approved Admin without Technical Super Admin; no other client, no open transaction |
| Stop writers | Verified launcher tree (`Start-CTUG-LAN.ps1 -L`, Django, Vite, delivery worker) stopped |
| Fresh backup | `wf11-mt03v26-20261204-001506-8eb0a584` (DPAPI, 203,734 bytes, SHA-256 `fc7ab35a…2384f`); integrity 113 FKs, 101 unique indexes, 90 CHECKs, 0 violations; source write counters unchanged during the dump |
| Independent restore | Disposable named-pipe `mysqld` (UUID `ef207e11…`): snapshot equal to the baseline (49 tables, 45 ledger rows), 0 violations; directory removed afterwards |
| Rehearsal on the copy | v2.6 provisioning; preservation and integrity checks; launcher readiness under the v2.6 policy; the real Technical Super Admin's server-side authorization matrix; a 23-step functional HTTP smoke under the actual LOCAL settings (synthetic accounts in the copy only) |
| Apply (live) | Applied 00:17:32 +08:00; verified 00:17:33. Results identical to the rehearsal |

**Verified on `ctug_workspace` after applying:**
- Provisioning NOT_STARTED → ACTIVATED → VERIFIED: +1 permission (`access_control.delegate.academic`, definition
  unchanged since catalogue v2.0), +1 binding (Technical Super Admin → `access_control.delegate.academic`), +2 receipts
  (`workspace.v26.permission.create`, `workspace.v26.role_binding.activate`, reason `permission_change`). Every
  pre-existing row of `permissions`, `role_permissions` and `access_audit_logs` hashes unchanged; every other table
  unchanged; MT-03/MT-04 and v2.5 still VERIFIED.
- Integrity: 113 foreign keys, 101 unique indexes, 90 enforced CHECKs, 0 violations. `check` and
  `makemigrations --check` clean; no pending migrations.

**Rollback.** Restore the fresh backup above (verified restorable).

## MT-03 catalogue v2.7 provisioning on `ctug_workspace` — 4 December 2026

Owner-authorized local maintenance window for the catalogue v2.7 ordinary-permission architecture (owner record
`MT03_V2_7_Owner_Local_Development_Authorization_2026-12-04.md`). The earlier status report expected no database change;
the implementation needs six records, which were reported first and approved by the owner on 4 December 2026. **No
migration** (none pending or authorized; ledger stays 45). Only `provision_access_control_v2_7_local_dev` ran. Code:
`ronald` at `a58a640` (merge of `mt03-tsa-ordinary-authority`).

| Step | Result |
| --- | --- |
| Inspect (read-only) | MySQL 8.4.13, server `572f22ac…`; ledger 45, 49 tables, empty plan; MT-03/MT-04, v2.5 and v2.6 VERIFIED, v2.7 NOT_STARTED; actor account 3 = active approved Admin without Technical Super Admin; no Treasurer or SSG Advisor holders; no open transaction |
| Stop writers | Not needed: the computer restarted at 10:37 (after the first inspection at 08:02) and no launcher process was running; the second inspection at 10:46 found no other client |
| Fresh backup | `wf11-mt03v27-20261204-104703-39512824` (DPAPI, 204,870 bytes, SHA-256 `e8bfc983…2eedbf8`); integrity 113 FKs, 101 unique indexes, 90 CHECKs, 0 violations; source write counters unchanged during the dump |
| Independent restore | Disposable named-pipe `mysqld` (UUID `004c2b12…`): snapshot equal to the baseline (49 tables, 45 ledger rows), 0 violations; directory removed afterwards |
| Rehearsal on the copy | v2.7 provisioning; preservation and integrity checks; no drift; launcher readiness under the v2.7 policy; the real Technical Super Admin's server-side authorization matrix; a 24-step functional HTTP smoke under the actual LOCAL settings (5 synthetic accounts and 17 receipts, on the copy only). Passed on the first attempt |
| Apply (live) | Applied 10:47:51 +08:00; verified 10:47:53. Results identical to the rehearsal |

**Verified on `ctug_workspace` after applying:**
- Provisioning NOT_STARTED → ACTIVATED → VERIFIED. The six approved records: +1 permission
  (`access_control.role_assignments.ordinary.manage`, governance), +1 binding (Technical Super Admin → that code), +1
  role (SSG Advisor, as the catalogue defines it, active; no binding added), +3 receipts
  (`workspace.v27.permission.create`, `workspace.v27.role.create`, `workspace.v27.role_binding.activate`, reason
  `permission_change`). Every pre-existing row of `permissions`, `role_permissions`, `roles` and `access_audit_logs`
  hashes unchanged; every other table unchanged; MT-03/MT-04, v2.5 and v2.6 still VERIFIED.
- Stored permissions classify as 20 ordinary and 10 governance (the catalogue defines 66 ordinary, 30 governance and 3
  blocked; definitions that no service has registered are not stored).
- Integrity: 113 foreign keys, 101 unique indexes, 90 enforced CHECKs, 0 violations. Drift clean; no pending
  migrations. The read-only `check` after the LOCAL restart: provisioning VERIFIED ×4; insert/update/delete counters
  unchanged.

**Rollback.** Restore the fresh backup above (verified restorable).

## MT-05 MIS Code Architecture — 4 December 2026 (`academic.0010`, applied to `ctug_workspace`)

`academic.0010_class_owned_mis_code` follows `academic.0009_subject_units`. It moves the MIS code from the reusable
Subject to the class record. The class record is the existing internal `academic_subject_offerings` row (semester +
class section + subject). Its `mis_code` column, UNIQUE(`semester_id`, `mis_code`) (`academic.0006`) and CHECK
`academic_offerings_mis_code_not_blank` already existed. **No table, column, index or constraint is created, altered
or dropped.** The `AlterField` only marks `academic_subjects.mis_code` `editable=False` and generates no SQL.

**Reconciliation.** Every class is counted in one category before anything changes.

| Category | Condition | Action |
| --- | --- | --- |
| Explicit | The class already has its own code | Preserved byte for byte and never touched |
| Inherited | The class has no code and its Subject has one | Copied onto the class in one `UPDATE … JOIN`. Both columns are VARCHAR(20) `utf8mb4_unicode_ci`, so leading zeros and letter case are kept |
| Missing | Neither has a code | Stays NULL and is never fabricated. Readiness reports "Class has no MIS code". A School Admin can enter it on that class while no Student record references it |
| Conflicting | A copy would give two classes of one semester the same code: two classes inherit one code (*shared*), or an inherited code equals another class's own code (*taken*), compared with the column collation like the UNIQUE key | **Refused before any change.** `MisCodeReconciliationRefused` names the semester, code and class IDs and states "Nothing was changed". An owner decision is needed; nothing is overwritten |
| Historical | The class is referenced by an onboarding selection, finalized participation or clearance requirement | Receives exactly the code it already displayed (the copy), then stays fixed (`mis_code_locked`). Enrollment history therefore shows the original code |

**Forward.** The migration runs the counts, then the conflict refusal, then the copy. After the copy it re-checks
three things: no inherited class is left without a code, every copy equals its Subject's code under `BINARY`
comparison, and the list of explicit codes is unchanged. Any failure raises and the RunPython transaction rolls back.
**Reverse** is a no-op. The codes stay on their classes; the earlier code reads a class's own code first, so it
displays the same values. `academic_subjects.mis_code` is a **retired, read-only legacy column**. Its data stays in
place, and no API reads or writes it. Dropping it needs a later, separately approved migration.

**Uniqueness (inspected, not changed).** UNIQUE(`semester_id`, `mis_code`) is kept as it was: one class per code per
semester, case-insensitive through the column collation. It was not made global and not weakened. The owner's
example fits this rule: PC 315 is GT61 in BSIT-3A and GT81 in BSIT-3B in 2026–2027 First, and GT85 in BSIT-3A in
2027–2028 First. Codes of other semesters are never compared or modified.

**Isolated verification (MySQL 8.4.13, `apps.academic.test_academic_migration_0010`).**
- **Upgrade from `0009`.** It used a real catalogue, an open semester and a finalized Regular Student. Before
  migrating, the setup gave the Subjects the codes `0Ab-101` and `010001` and cleared three classes. After the
  upgrade, every class's own code equals the previously displayed code byte for byte, and the missing code stays
  NULL. `SHOW CREATE TABLE` is unchanged, every other column and table is unchanged, the ledger gained exactly
  one row, and the history API shows `0Ab-101` and `010001`.
- **Conflicts.** A *shared* GT61 across two sections and a *taken* `gt70` versus `GT70` refuse with nothing
  changed. After the owner-style correction (GT81, GT71), the migration succeeds.
- **Reverse.** It keeps every code, and re-applying changes nothing.
- **Other upgrade tests.** The `0005`/`0007`/`0008`/`0009` upgrade tests now target `0010` or their own baseline
  and pass. Drift is clean.

### Live plan for `ctug_workspace` (prepared before authorization)

**Read-only inspection, 4 Dec 2026.** The session was a `START TRANSACTION READ ONLY` session, and the global
insert, update, delete and replace counters did not change. The server is MySQL 8.4.13 `572f22ac…`. The academic
ledger is at `0009` (45 rows in total). Semester 5 (2026–2027 First) is Active and semester 6 is Draft.

- **Subjects.** All 8 Subjects have codes, with no duplicates.
- **Classes.** There are 8 classes (offerings 2–9), all in semester 5 and all without their own code. The
  categories are 8 inherited, 0 explicit, 0 missing and **0 conflicting**.
- **References.** Offerings 2–8 are referenced by the one Completed onboarding and its participation: 7 onboarding
  subjects, 7 participation subjects and 9 clearance requirements in total. Offering 9 is unreferenced.

| Offering | Section | Subject | Code copied onto the class |
| --- | --- | --- | --- |
| 2 | 2 | CC 31 CC 316 | `GT66` |
| 3 | 2 | GEE-FE | `GT60` |
| 4 | 2 | PC 315 | `GT61` |
| 5 | 2 | PC 318 | `GT65` |
| 6 | 2 | PC 317 | `GT64` |
| 7 | 2 | PC 316 | `GT63` |
| 8 | 2 | PC 315L | `GT62` |
| 9 | 3 | SAMPLE | `Sample` |

**Expected effect.** Eight `academic_subject_offerings.mis_code` values change from NULL to the codes above, and one
`django_migrations` row (`academic.0010_class_owned_mis_code`) is added, giving 46 rows. Nothing else changes: no
DDL, and no change to Subjects (their legacy codes stay), participations, onboarding selections, clearances, fee
obligations, signatures, audit logs or access control. Afterwards offerings 2–8 are locked (Student-referenced) and
offering 9 stays correctable.

**Procedure, only after explicit authorization.**
1. Re-run the read-only inspection. Stop and report if any count, code or reference differs from the values above.
2. Stop only the verified CTU-G launcher process trees (Django, Vite, outbox worker) and confirm the database is quiet.
3. Fast-forward `ronald` to the MT-05 commits. This happens only now, with the launcher stopped, because its
   autoreloading `runserver` would otherwise run the new code against the unmigrated database. The window tooling
   runs from this exact clean checkout.
4. Take a fresh encrypted (DPAPI) full backup and record its integrity counts (FKs, unique keys, CHECKs, violations).
5. Restore it independently on a disposable `mysqld` and compare the snapshot (tables, row hashes, keys, ledger).
6. Rehearse on the restored copy:
   1. `manage.py migrate academic 0010_class_owned_mis_code`, after checking that the plan is exactly that one step
      and that the migration file's SHA-256 matches the reviewed file.
   2. Verify the 8 codes byte for byte, every other row hash, ledger 46, integrity, `makemigrations --check` and
      the system check.
   3. Run an API smoke: subjects without MIS, assignments, readiness, subject options and enrollment history
      showing the original codes.
7. Live: the same single-target `migrate`, then the same verification as the rehearsal. The results must be equal.
8. Restart the launcher with `-Local`. Then run a read-only verification of the Academic configuration and
   Enrollment Verification reads, and confirm the write counters.

**Rollback.** Restore the fresh backup. Rolling back the code alone is also safe: the earlier code reads a class's own
code first, so it displays the same values.

### Owner-authorized execution on `ctug_workspace` — 4 December 2026

The owner authorized the window on 4 December 2026: "I authorize the MT-05 live migration of `ctug_workspace` and
controlled LOCAL activation. Proceed with the reviewed migration `academic.0010`, including the exact eight
class-specific MIS code assignments." Only `academic.0010` ran. Code: `ronald` at `f3355f3`, fast-forwarded from
`00139d9` inside the window. The window tooling (`.local/mt05-window/`, not committed) reuses the WF-11/AC-V06
maintenance framework.

| Step | Result |
| --- | --- |
| Inspect (read-only) | 13:34:51, launcher still running: reconciliation equal to the plan above; write counters unchanged. 13:35:23, formal `inspect` on the clean `ronald` checkout at `f3355f3`: MySQL 8.4.13 `572f22ac…`, ledger 45, plan exactly `academic.0010` (one step, no SQL, migration file SHA-256 `bdfb791f…7c1f9be`), 8 inherited, 0 explicit, 0 missing, 0 conflicting, referenced offerings 2–8, no open transaction |
| Stop writers | Verified launcher tree (`Start-CTUG-LAN.ps1 -Local`; PIDs and start times equal to its server record) stopped. The Django tree was ended; the launcher then stopped Vite and the delivery worker and removed its record. Ports 8000 and 5173 free |
| Code | `ronald` fast-forwarded `00139d9` → `f3355f3`; checkout clean |
| Fresh backup | `wf11-mt05-20261204-133529-77d8a455` (DPAPI, 207,686 bytes, SHA-256 `b9205e9c…4debc01`); integrity 113 FKs, 101 unique indexes, 90 CHECKs, 0 violations; 49 tables, 45 ledger rows, 8 classes; source write counters unchanged during the dump |
| Independent restore | Disposable named-pipe `mysqld` (UUID `898dfb93…`): snapshot equal to the baseline (49 tables, 45 ledger rows), 0 violations; directory removed afterwards |
| Rehearsal on the copy | `academic.0010` applied; the 8 codes byte-exact; every other class value, the class table definition and every other table unchanged; ledger 46; 0 violations; system check and `makemigrations --check` clean; read smoke (13 GETs, all 200, READ ONLY session) passed. Passed on the first attempt |
| Apply (live) | Applied 13:36:00 +08:00; verified 13:36:01. Results identical to the rehearsal |
| LOCAL restart | 13:36:12: `Start-CTUG-LAN.ps1 -Local` started Django (`127.0.0.1:8000`), Vite (`127.0.0.1:5173`) and the delivery worker; the launcher's proxy and anonymous-access probes passed |
| Read-only checks | 13:36:33 `check`; 13:39:46 access-control provisioning (verify only); 13:39:55 operational views. Details below |

**Verified on `ctug_workspace` after applying:**
- `academic_subject_offerings.mis_code`: the eight values in the plan table changed from NULL to their codes, byte
  for byte (`BINARY` comparison). The retired `academic_subjects.mis_code` values are unchanged. Every other class
  column (row-hash projection), the table definition and AUTO_INCREMENT are unchanged.
- +1 `django_migrations` row (`academic.0010_class_owned_mis_code`; 45 → 46); existing ledger rows unchanged. Every
  other table equals the backup snapshot (row hashes), including Subjects, curricula, teaching assignments, the 7
  onboarding and 7 participation selections, the 9 clearance requirements, the fee obligation, the audit logs and
  access control.
- Integrity: 113 foreign keys, 101 unique indexes, 90 enforced CHECKs, 0 violations. Drift clean; no pending
  migrations.

**Read-only operational verification.** READ ONLY MySQL sessions (except where noted), unsaved in-memory sessions, no
sign-in; the global write counters were unchanged over each check.
- **Academic configuration** (`check`, as an existing School Admin): the Subjects list has no MIS field; Instructor
  Subject Assignments and every class detail show the eight codes; offerings 2–8 are locked and 9 stays editable;
  subject options and readiness load; enrollment-history values are the original codes. 13 GETs, all 200.
- **Student** (the existing Regular student): Enrollment Verification status, current semester, enrollment history
  and enrollments load (200) and show exactly the student's seven class codes, `GT60`–`GT66`.
- **Instructors** (both assignment holders): their class lists load (200) with their classes' own codes.
- **Curriculum:** both curricula list and open (200) and carry no MIS code. The current academic period loads (200).
- **Access control:** catalogue v2.5, v2.6 and v2.7 provisioning verify (`VERIFIED`; verify-only in an ordinary
  session, because MySQL refuses their locking reads in a READ ONLY one). v2.7's prerequisite activation-readiness
  checks for MT-03 and MT-04 pass.
- **Observation (not caused by MT-05):** the strict one-time MT-03/MT-04 provisioning verifier now refuses ("The
  bindings are incomplete, foreign or unattributed."). Role binding 39 (Student → `clearance.signatures.self.manage`)
  was granted in the application by account 9 at 12:39:18 +08:00 (receipt 123, `role_permission.grant`) under v2.7
  ordinary-permission management. That was before this window, and the backup contains it. Nothing was changed or
  reset.
- Normal use resumed after the restart: at 13:37:51 a Subject was created through the Subjects form (HTTP 201).

**Rollback.** Restore `wf11-mt05-20261204-133529-77d8a455` (verified restorable) and return `ronald` to `00139d9`;
changes made after 13:36 would be lost. Rolling back the code alone is also safe, as stated above.

## CL-01 departmental signatory configuration — 7 December 2026

`clearance.0003_departmental_appointments` adds `clearance_departmental_appointments`. It depends on
`clearance.0002`, `academic.0010`, `access_control.0005`, and the account model. The forward migration creates
the new table and its indexes and constraints. Existing academic participation, fee obligations, clearance
requirements, and sign-offs retain their data and relationships.

| Invariant | Implementation |
| --- | --- |
| Campus-wide semester scope | A protected semester reference and one of four validated position codes. The same account can hold multiple eligible positions. |
| One current appointment | Unique (`semester_id`, `position`, `active_slot`). The current row has slot `1`. Replaced rows keep a NULL slot, timestamps, and ending actor/role. A CHECK enforces both row shapes. |
| History and provenance | Protected links cover the appointee, appointment and replacement actors and roles, semester, and copied source row. Replacement closes the previous row and appends the next row in one transaction. |
| Upgrade and rollback | Additive schema. Reverse migration refuses while any appointment history exists. |
| Activation | Registered for separate authorization. Readiness checks the migration, active academic and clearance services, and the existing canonical permission definition. The owner's database was outside this change and verification. |

Isolated MySQL 8.4.13 verification covered fresh schema reconciliation, upgrade from `clearance.0002` with
existing enrollment, fee and completed sign-off evidence, atomic replacement, concurrent appointment writes,
and refusal to reverse the migration once appointment history exists.

## CL-02 clearance requirements and legacy reconciliation — 7 December 2026

Fresh schema reconciliation passed 2/2 on disposable MySQL 8.4.13, and the migration drift check reported
no changes. The populated rehearsal applied `0004` and `0005` over the CL-01 baseline. Synthetic records
exercised one eligible supersession, one retained approval requiring review, one retained conflicting
record, one retained completed record, and one retained Archived record. Applying the migrations to the
owner's `ctug_workspace` remains a separately authorized operation.

| Migration | Effect | Direct dependency |
| --- | --- | --- |
| `clearance.0004_expand_clearance_requirements` | Expands requirement ENUMs and shape/state CHECKs, adds protected appointment and supersession references, and creates the protected assignment-transfer table. Preserves the unique student/semester clearance, participation link and clearance/requirement key. The sign-off foreign key keeps existing approvals in current slot `1`, with a composite unique key and a CHECK for slot `1` or NULL. | `clearance.0003`, `academic.0010`, `access_control.0005`, `signatures.0001`, configured account model |
| `clearance.0005_reconcile_legacy_final_requirements` | Reconciles eligible pending unsigned legacy finals using stored enrollment evidence on non-Archived, uncleared records. Keeps the original row linked to its pending Chairperson successor. Aggregates counts for reconciled records, approvals and conflicts retained for review, and completed or Archived records preserved. | `clearance.0004` |

The reconciliation preserves finalized enrollment, existing subject and Treasurer requirements, fee snapshots,
historical approvals, and completed clearance state. The migration reports aggregate counts. An uncleared,
non-Archived record with a retained legacy final continues to show a review status in the owned summary.

`0005` refuses reversal once a superseded row exists. `0004` refuses before schema changes when the
expanded schema is in use, including additional kinds, supersession, recorded assignment history, unresolved
subject signers, an assigned Treasurer or retained inactive approval evidence. A populated reversal past those
boundaries requires a verified backup restore and coordinated code rollback. MySQL schema migration uses
non-transactional DDL. During an authorized migration window, stop writers and verify a restorable backup
before applying the schema. Verify the migration ledger, schema and reconciliation counts before restarting
the updated enrollment and clearance readers.

**Phase 1 regression checkpoint, 8 December 2026.** The final disposable MySQL 8.4.13 runs
applied the full migration chain and passed all 2,737 backend tests. The populated clearance
rehearsals retained legacy sign-off identities, fee snapshots, completed records and Archived
history. The rollback guards refused changes that would discard protected evidence. The model
drift check returned no changes. The owner database was outside the checkpoint.
[Regression evidence](../testing/TEST_RESULTS.md#wf-06wf-07-phase-1-regression-checkpoint-78-december-2026)

**Phase 1 security remediation, 8 December 2026.** A fresh MySQL 8.4.13 instance applied the
full migration chain. The 2,738-case backend inventory repeated fresh and populated migration,
HDAC, and provisioning checks with the updated Python dependencies. `makemigrations --check
--dry-run` reported no model drift. Django and SQL provisioning matched, and an isolated real-stack
run confirmed the historical sign-off and original fee snapshot survived pending recovery. The
owner's database was outside the test environment.
[Final regression evidence](../testing/TEST_RESULTS.md#wf-06wf-07-phase-1-security-remediation-and-final-regression-8-december-2026)

## FIN-01 and FIN-02 collection settings and obligation settlement — 8 December 2026

`finance.0003_collection_settings_settlement` is additive. It was applied on every disposable
MySQL 8.4.13 run. It has **not** been applied to `ctug_workspace`; that remains a separately
authorized operation. The cash payment ledger and receipts belong to FIN-03 and a later migration.

| Migration | Effect | Direct dependency |
| --- | --- | --- |
| `finance.0003_collection_settings_settlement` | Adds `finance_fee_obligations.paid_amount` DECIMAL(9,2) default `0.00` and nullable `settled_at`, and extends `status` to `Unpaid`, `Partial` and `Paid`. Marks existing approved ₱0.00 obligations `Paid` with `settled_at` set to their creation time, then adds CHECK `finance_obligation_paid_within_amount` and `finance_obligation_settlement_consistent`. Creates `finance_collection_settings`: one row per semester (unique `semester_id`), nullable `collection_start_date`, `version`, PROTECT references to the updating account and role, and timestamps. | `finance.0002`, `academic.0010`, `access_control.0005`, configured account model |

Existing obligations keep their participation, student, semester, revision, amount, currency and
creation time. The populated rehearsal compared those columns before and after the upgrade and found
them identical. A zero-fee obligation became `Paid` with no transaction; a positive obligation
stayed `Unpaid` with `0.00` paid. Without recorded decisions, reversal restored the `0002` shape.

The first reverse step refuses before any DDL once a collection setting exists or a positive
obligation carries settlement. The refused rehearsal left the table, columns and rows unchanged.
MySQL DDL is non-transactional: during an authorized migration window, stop writers and verify a
restorable backup first. After applying, verify the migration ledger, both CHECK constraints and the
zero-fee reconciliation count before enabling `WORKSPACE_FINANCIAL_OVERVIEW_ENABLED` or
`WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED`. The generated Full Schema finance tables and
references match the documented [schema](full_schema.dbml), and `makemigrations --check --dry-run`
reported no drift.
[FIN-01 and FIN-02 evidence](../testing/TEST_RESULTS.md#wf-07-fin-01-and-fin-02-8-december-2026)

## FIN-03 cash payments and receipts — 8 December 2026

`finance.0004_cash_payments_receipts` is additive. It was applied on disposable MySQL 8.4.13
databases only. It has **not** been applied to `ctug_workspace`; that remains a separately authorized
operation. FIN-03 implementation is complete and its verification is pending: the complete migration
rehearsal belongs to the consolidated Phase 2 regression after FIN-07.

| Migration | Effect | Direct dependency |
| --- | --- | --- |
| `finance.0004_cash_payments_receipts` | Creates `finance_fee_payments`, the append-only cash ledger. Each row records the obligation, student and semester (PROTECT), a per-obligation `sequence` (unique with the obligation), a unique internal `reference` (`FP-YYYYMMDD-XXXXXXXX`), a unique `idempotency_key`, PHP `currency`, `amount`, `balance_before` and `balance_after` (DECIMAL(9,2)), `method` `Cash`, the processing account and acting role, and `recorded_at`. CHECK constraints keep currency PHP and the method Cash, require a positive sequence and 0 < amount ≤ 100000.00, and enforce `balance_after = balance_before − amount ≥ 0`. It adds indexes `finance_payment_period_idx` and `finance_payment_processor_idx`. Creates `finance_fee_receipts`: one per payment, with the entered `receipt_number`, unique upper-case `receipt_number_key`, issuer, `issued_at`, JSON `content` snapshot and `content_sha256`. Nullable `signature_id` (PROTECT) and `signature_sha256` are set together, as CHECK `finance_receipt_signature_consistent` requires. | `finance.0003`, `academic.0010`, `access_control.0005`, `signatures.0001`, configured account model |

Existing obligations, settings and fee revisions are not changed by the upgrade; FIN-03 updates an
obligation's `paid_amount`, `status` and `settled_at` only when a payment is posted. The application
refuses updates and deletes of posted payments and receipts. The reverse step refuses before any DDL
once a payment exists ("finance.0004 rollback refused: cash payments exist"); an empty rollback
removes both tables cleanly. Both behaviours are covered by `FinanceMigration0004Tests` (fresh and
populated upgrade, refused rollback), which passed in isolation. MySQL DDL is non-transactional:
during an authorized migration window, stop writers and verify a restorable backup first. After
applying, verify the migration ledger, both tables' unique keys and CHECK constraints, and run the
`fin_cash_payments` readiness check before enabling `WORKSPACE_FINANCE_PAYMENTS_ENABLED`. The generated
schema for both tables matches the documented [schema](full_schema.dbml), and
`makemigrations --check --dry-run` reported no drift.
[FIN-03 checks](../testing/TEST_RESULTS.md#wf-07-fin-03-implementation-checks-and-testing-schedule-8-december-2026)

## FIN-04 expenses and private evidence — 8 December 2026

`finance.0005_expenses_evidence` is additive. It was applied on disposable MySQL 8.4.13 databases
only. It has **not** been applied to `ctug_workspace`; that remains a separately authorized
operation. FIN-04 implementation is complete and its verification is pending: the complete migration
rehearsal belongs to the consolidated Phase 2 regression after FIN-07.

| Migration | Effect | Direct dependency |
| --- | --- | --- |
| `finance.0005_expenses_evidence` | Creates `finance_evidence_files`: private supporting-evidence bytes in the database row (`content` LONGBLOB, never public media storage), `file_type` (`png`, `jpeg`, `pdf`), `byte_size`, `sha256`, nullable `width` and `height`, the uploading account and acting role (PROTECT) and `uploaded_at`. CHECK `finance_evidence_size_range` keeps 1 ≤ `byte_size` ≤ 2 097 152; CHECK `finance_evidence_dimensions_consistent` requires no dimensions for a PDF and positive dimensions for an image. Creates `finance_expenses`, the append-only expense ledger: semester (PROTECT), unique internal `reference` (`EX-YYYYMMDD-XXXXXXXX`), unique `idempotency_key`, `category` (`supplies`, `events`, `transportation`, `printing`, `other`), `description` (300), PHP `currency`, `amount` DECIMAL(9,2), `expense_date`, a nullable unique `evidence_id` (one file per transaction, PROTECT), the recording account and acting role (PROTECT) and `recorded_at`. CHECK constraints keep currency PHP and 0 < amount ≤ 1 000 000.00. Indexes `finance_expense_period_idx` (semester, expense date) and `finance_expense_recorder_idx`. Neither table references a fee obligation, so settlement is unaffected. | `finance.0004`, `academic.0010`, `access_control.0005`, configured account model |

No existing row or column changes. The application refuses updates and deletes of recorded expenses
and evidence files; FIN-06 corrects an expense by an audited reversal. The reverse step refuses
before any DDL once an expense or evidence file exists ("finance.0005 rollback refused"); an empty
rollback drops both tables. `FinanceMigration0005Tests` covers the populated upgrade (existing
obligations and payments unchanged) and the refused rollback. During an authorized migration
window, stop writers and verify a restorable backup first (MySQL DDL is non-transactional). After
applying, verify the migration ledger and both tables' keys and CHECK constraints, and run the
`fin_expenses` readiness check before enabling `WORKSPACE_FINANCE_EXPENSES_ENABLED`.
`makemigrations --check --dry-run` reported no drift.
[FIN-04 checks](../testing/TEST_RESULTS.md#wf-07-fin-04-implementation-checks-8-december-2026)

## FIN-05 other revenue — 8 December 2026

`finance.0006_other_revenue` is additive. It was applied on disposable MySQL 8.4.13 databases only. It
has **not** been applied to `ctug_workspace`; that remains a separately authorized operation. FIN-05
implementation is complete and its verification is pending.

| Migration | Effect | Direct dependency |
| --- | --- | --- |
| `finance.0006_other_revenue` | Creates `finance_other_revenue`, the append-only other-revenue ledger: semester (PROTECT), unique internal `reference` (`RV-YYYYMMDD-XXXXXXXX`), unique `idempotency_key`, `source` (120), `description` (300), PHP `currency`, `amount` DECIMAL(9,2), `revenue_date`, a nullable unique `evidence_id` into `finance_evidence_files` (PROTECT), the recording account and acting role (PROTECT) and `recorded_at`. CHECK constraints keep currency PHP and 0 < amount ≤ 1 000 000.00. Indexes `finance_revenue_period_idx` (semester, revenue date) and `finance_revenue_recorder_idx`. No student, obligation, payment or receipt column, so revenue cannot settle a fee or be counted as a collection. | `finance.0005`, `academic.0010`, `access_control.0005`, configured account model |

No existing row or column changes. The reverse step refuses before any DDL once a revenue entry
exists ("finance.0006 rollback refused"); an empty rollback drops the table. Rolling back past
`finance.0005` therefore first drops an empty `finance_other_revenue`, then stops at the `finance.0005`
guard if expenses or evidence exist. `FinanceMigration0006Tests` covers the populated upgrade
(existing expenses and evidence unchanged) and the refused rollback. Run the `fin_revenue` readiness
check before enabling `WORKSPACE_FINANCE_REVENUE_ENABLED`. `makemigrations --check --dry-run` reported
no drift.
[FIN-05 checks](../testing/TEST_RESULTS.md#wf-07-fin-05-implementation-checks-8-december-2026)

## FIN-06 corrections and transaction history — 9 December 2026

`finance.0007_corrections_reversals` is additive. It was applied on disposable MySQL 8.4.13 databases only.
It has **not** been applied to `ctug_workspace`; that remains a separately authorized operation. FIN-06
implementation is complete and its verification is pending.

| Migration | Effect | Direct dependency |
| --- | --- | --- |
| `finance.0007_corrections_reversals` | Creates three append-only reversal tables. `finance_fee_payment_reversals` has a unique `payment_id`, the obligation and semester, and `paid_before` / `paid_after` with CHECK `paid_after = paid_before − amount ≥ 0`; 0 < amount ≤ 100 000.00. `finance_expense_reversals` has a unique `expense_id` and `finance_revenue_reversals` a unique `revenue_id`, each with the semester; 0 < amount ≤ 1 000 000.00. Every reversal has a unique `reference` (`RP-`, `RE-` or `RR-YYYYMMDD-XXXXXXXX`), a unique `idempotency_key`, `reason` (500), PHP `currency` (CHECK), `amount` DECIMAL(9,2), the reversing account and acting role (PROTECT) and `reversed_at`, plus an index on (semester, reversed_at). Adds a nullable, unique `corrects_reversal_id` (PROTECT) to `finance_fee_payments`, `finance_expenses` and `finance_other_revenue`. | `finance.0006`, `academic.0010`, `access_control.0005`, configured account model |

No existing row changes; existing payments, expenses and revenue entries keep `corrects_reversal_id`
NULL. The reverse step refuses before any DDL once any reversal exists ("finance.0007 rollback
refused"), so correction history is never discarded by a rollback; an empty rollback drops the three
tables and columns. `FinanceMigration0007Tests` covers the populated upgrade (payments, receipts, obligations,
expenses and revenue unchanged across rollback and re-apply) and the refused rollback. Run the
`fin_corrections` readiness check before enabling `WORKSPACE_FINANCE_CORRECTIONS_ENABLED`.
`makemigrations --check --dry-run` reported no drift.
[FIN-06 checks](../testing/TEST_RESULTS.md#wf-07-fin-06-implementation-checks-9-december-2026)

## FIN-07 My organizational fee — 9 December 2026

FIN-07 adds **no migration** and changes no table. It reads `finance_fee_obligations`, `finance_fee_payments`,
`finance_fee_receipts` and `finance_fee_payment_reversals` (`finance.0007`). `makemigrations --check --dry-run`
reported no drift. Run the `fin_student_fees` readiness check before enabling
`WORKSPACE_FINANCE_STUDENT_FEES_ENABLED`.

## CL-03 to CL-08 clearance operations — 9–10 December 2026

Phase 3 adds two additive migrations. They were applied on disposable MySQL 8.4.13 databases only and have **not** been applied to `ctug_workspace`; that remains a separately authorized operation. CL-03 and CL-08 add no table of their own.

| Migration | Effect | Direct dependency |
| --- | --- | --- |
| `signatures.0002_signing_consents` (CL-04) | Creates `signature_signing_consents`. It records explicit, purpose-specific consent to automatic clearance signing. See the column list below. | `signatures.0001`, `access_control.0005`, configured account model |
| `clearance.0006_clearance_requests` (CL-04 to CL-07) | Creates `clearance_requests` (durable request and decision history) and adds nullable evidence columns to two existing tables. See the details below. | `clearance.0005`, `signatures.0002`, `access_control.0005`, configured account model |

**`signature_signing_consents` columns and rules**

- `purpose`: an ENUM, CHECK-limited to `clearance_student_signature` and `clearance_treasurer_signature`.
- `statement_version` and `statement_sha256`: the exact statement agreed to.
- The account, the role in which consent was given, and the signature version current at grant (all PROTECT).
- `granted_at`; `revoked_at` and the revoking role.
- `active_slot`: UNIQUE (`account_id`, `purpose`, `active_slot`) allows one active consent per purpose; revoked rows keep NULL.
- An index on (`account_id`, `purpose`, `-consent_id`) supports the history query.

**`clearance_requests`**

- `attempt`: UNIQUE per requirement, and CHECK ≥ 1.
- `origin`: `student` requires `submitted_by`; `automatic` (the Chairperson's final request) requires its absence (CHECK).
- `status`: Pending, Approved or Rejected.
- `current_slot`: UNIQUE (`requirement_id`, `current_slot`) allows one current request per requirement.
- The resolved signatory, the submitting and deciding accounts and roles (PROTECT), `submitted_at`, `decided_at` and `remarks` (500). A CHECK keeps the decision fields consistent with the status.
- Indexes on (clearance, status) and (decided_by, -decided_at).

**Columns added to existing tables**

- `clearance_requirement_signoffs`:
  - `method`: manual or automatic, database default `manual`;
  - `consent_id`, `purpose`, `request_id` (unique), `appointment_id` and `triggered_by_account_id`;
  - the `signer_name` snapshot and structured `evidence` JSON;
  - a CHECK: a manual sign-off has no consent or purpose, and an automatic one has both.
- `clearance_semester_clearances`: `final_signoff_id`, unique, linking the Chairperson's approval that completed the clearance.

**Upgrade and rollback**

No existing row changes:

- existing sign-offs become `manual` with NULL evidence;
- clearances keep a NULL `final_signoff_id`;
- one clearance per Student per semester remains enforced by the existing `clearance_one_per_student_semester` key.

Each reverse step refuses before any DDL while evidence exists:

- `signatures.0002`: any signing consent;
- `clearance.0006`: any request, automatic or request-linked sign-off, sign-off evidence, or completion link.

`Phase3MigrationTests` covers both cases:

- a fresh install, with tables, keys and enforced constraints;
- a populated upgrade of real Phase 1 and 2 records. That test runs the Phase 3 services, then checks that rollback is refused with evidence and that the records are preserved.

`makemigrations --check --dry-run` reported no drift. Run the `cl_phase3_clearance` readiness check before enabling any `WORKSPACE_CLEARANCE_*` switch.

## Phase 3 targeted remediation: `clearance.0007` — 10 December 2026

`clearance.0007_adviser_reassignment_document_snapshots` is additive. It was tested only on disposable MySQL 8.4.13
databases and is **not applied to `ctug_workspace`**. It depends on `academic.0010`, `access_control.0005`,
`accounts.0008` and `clearance.0006`.

**New tables**

- `clearance_class_adviser_changes`: one row for each change of a class section's adviser that moved unfinished Class
  Adviser work. It records the section, the previous adviser and the replacement (either may be NULL: assigned from
  Not assigned, or cleared), the actor, the role context and the time. Every foreign key is `PROTECT`. A CHECK
  (`cl_adviser_change_differs`) requires the two advisers to differ and at least one to be set; its NULL branches are
  explicit because MySQL accepts a CHECK that evaluates to NULL. Index on (section, -change_id).
- `clearance_document_snapshots`: one row per completed clearance (primary key `clearance_id`, `PROTECT`). It holds
  `source` (`completion` or `upgrade`, CHECK `cl_snapshot_source_valid`), `captured_at`, the printed `student_name`,
  `ctug_id` and `course_year_section`, and `printed_names` JSON. The JSON holds only lines whose approval stores no
  signer name.

**Columns added to `clearance_requirement_assignment_changes`**

- `adviser_change_id` (nullable FK): the adviser change that caused a transfer.
- `request_id` (nullable FK to `clearance_requests`): the Pending request carried over with the requirement.
- `new_appointment_id` becomes nullable. Every existing row keeps its appointment.
- `UNIQUE(requirement_id, adviser_change_id)` (`cl_transfer_one_per_adviser_change`).
- CHECK `cl_transfer_cause_valid`: a transfer has exactly one cause. It is either an appointment, or an adviser
  change with no previous appointment.

**Upgrade and rollback**

- No existing row changes. Each clearance already Cleared receives one `upgrade` snapshot of the values its document
  rendered at the upgrade, including the current signer names of approvals without a stored name. The snapshot is
  labelled as captured at the upgrade and is never presented as captured at completion.
- The reverse step refuses before any DDL while any of these exist: an adviser change, an adviser or request-linked
  transfer, or a `completion` snapshot. Without them, it drops the two tables (and any `upgrade` snapshots) and restores
  `new_appointment_id` to NOT NULL.

**Evidence (disposable databases).** The `AdviserSnapshotMigrationTests` (2/2) and `Phase3MigrationTests` (2/2) passed in
the final full backend run, 2,896/2,896. They cover:
- a fresh install, with every new key, foreign key, UNIQUE and CHECK constraint enforced by MySQL;
- a populated upgrade: rollback and forward with no pre-existing row changed, and an upgrade snapshot that reproduces the
  same document;
- an adviser change on the 0006 schema, which succeeds and moves nothing (the transfer stays dormant until 0007's table
  exists);
- the rollback, refused before any DDL while evidence exists.

`makemigrations --check --dry-run` reported no drift, and `manage.py check` no issues. The Phase 2 rehearsal
(`finance.0002` → `0007`) still passes with 0007 present. `docs/database/full_schema.dbml` §8 is regenerated (42
tables). [Results](../testing/TEST_RESULTS.md#wf-06-phase-3-targeted-remediation-10-december-2026)

## INT-02 payment reversal reconciliation: `clearance.0008` — 10 December 2026

`clearance.0008_payment_reversal_reconciliation` is additive. It was tested only on disposable MySQL 8.4.13 databases
and is **not applied to `ctug_workspace`**. It depends on `access_control.0005`, `clearance.0007`,
`finance.0007_corrections_reversals` and `accounts` (AUTH_USER_MODEL). Because the readiness checks require every
`clearance` migration, the Phase 2 and Phase 3 switches that check readiness now also require 0008.

**New tables**

- `clearance_completions`: one row per completion of a clearance. Columns:
  - `sequence` (UNIQUE with the clearance, `cl_completion_sequence_unique`; CHECK `cl_completion_sequence_positive`);
  - `source` (`completion` or `upgrade`, CHECK `cl_completion_source_valid`);
  - `final_signoff_id` (nullable, unique FK);
  - `cleared_at`, `captured_at`, `signoffs` JSON (requirement → sign-off current at that completion);
  - the printed `student_name`, `ctug_id`, `course_year_section` and `printed_names` JSON;
  - `valid_slot` (1 or NULL; UNIQUE with the clearance, `cl_completion_one_valid`) and `invalidated_at`. CHECK
    `cl_completion_validity`: valid with no `invalidated_at`, or invalidated with it.

  Foreign keys are `PROTECT`.
- `clearance_reconciliations`: one row per clearance and payment reversal (`cl_reconciliation_once`). Columns:
  - `payment_reversal_id` → `finance_fee_payment_reversals`;
  - `previous_status` (CHECK `cl_reconciliation_status_valid`);
  - nullable unique FKs to the withdrawn Treasurer sign-off, final sign-off, final request and the invalidated
    completion;
  - `subsequent_participations` JSON (later finalized enrollments, for INT-03);
  - `recorded_at`.

  CHECK `cl_reconciliation_shape`: a Cleared → Uncleared reconciliation names its completion. An Uncleared one names
  the Treasurer sign-off and no final approval or completion. Index on (clearance, -reconciliation_id).

**Changed table `clearance_requests`**

- New nullable `invalidated_at`.
- CHECK `cl_request_state_valid` is replaced by `cl_request_state_v2`. It adds exactly one state: an Approved attempt
  withdrawn by a reversal (no current slot, decision kept, `invalidated_at` set). Pending, current Approved and Rejected
  attempts are unchanged and must have `invalidated_at` NULL.

**Upgrade and rollback**

- No existing row changes. Each clearance already Cleared receives completion 1, copied from the clearance and its
  `clearance.0007` document snapshot (`source` and `captured_at` from the snapshot) with its current counted approvals.
  A Cleared clearance without a snapshot stops the migration (`CompletionBackfillRefused`) rather than being skipped.
- The reverse step refuses before any DDL (`ReconciliationRollbackRefused`) while any of these exist: a reconciliation,
  an invalidated request, a second completion, or an invalidated completion. Without them, it drops the two tables
  (completion 1 rows are copies of 0007 snapshots) and restores `cl_request_state_valid`.
- Rolling `finance` back past `0007` now unapplies `clearance.0008` first, so the same refusal applies.

**Evidence (disposable databases).** `ReconciliationMigrationTests` covers:
- the fresh install, with every new key and constraint enforced by MySQL;
- the populated upgrade: rollback and forward with no pre-existing row changed, a backfilled completion identical to
  the one the service records, and the same rendered document;
- the refused rollback after a reversal.

The Phase 3 migration tests were updated for the changed `clearance_requests` schema: the expected column set and
constraint name, and a snapshot projected on the columns that existed before 0007. Their assertions are otherwise
unchanged. [Results](../testing/TEST_RESULTS.md#wf-06wf-07-int-02-and-int-03-implementation-checks-10-december-2026)

## INT-05 controlled LOCAL migration — 11 December 2026

**Applied and verified on `ctug_workspace`.** The owner authorized one shared-database maintenance invocation.
The operator used the launcher Python environment with `config.settings` and TLS to MySQL 8.4.13 at
`127.0.0.1:3306`. The previously recorded School Admin actor was revalidated for the separate provisioning step.
Both launcher ports were reserved during maintenance, with no running application listeners or workers. MySQL
reported zero other connections, open transactions or enabled events in the target schema during preflight.

| Order | Applied migration |
| ---: | --- |
| 1 | `finance.0003_collection_settings_settlement` |
| 2 | `finance.0004_cash_payments_receipts` |
| 3 | `finance.0005_expenses_evidence` |
| 4 | `finance.0006_other_revenue` |
| 5 | `finance.0007_corrections_reversals` |
| 6 | `signatures.0002_signing_consents` |
| 7 | `clearance.0003_departmental_appointments` |
| 8 | `clearance.0004_expand_clearance_requirements` |
| 9 | `clearance.0005_reconcile_legacy_final_requirements` |
| 10 | `clearance.0006_clearance_requests` |
| 11 | `clearance.0007_adviser_reassignment_document_snapshots` |
| 12 | `clearance.0008_payment_reversal_reconciliation` |

The ledger grew from 46 to 58 migrations with zero pending and zero model drift. All 66 physical tables passed
`CHECK TABLE QUICK`. The comparison of all prior columns across the original 49 tables preserved existing business
records apart from the approved legacy requirement status updates. The two legacy final requirements remain as
Superseded with Chairperson replacements. The reconciliation added ten requirements across the two clearances.
Both participations, both clearances, both Unpaid obligation snapshots and both signatures were preserved.
Neither the historical completion nor the zero-fee settlement backfill had eligible records. Django generated
17 content types and 68 framework permissions for the 17 new models during its normal migration hooks.

The owner requested no additional backup. The most recent verified recovery evidence located was from MT-05
on 4 December and predated the current schema and data. The operator recorded this as a recovery exception and
preserved the existing backup and restore evidence. The INT-05 record comparisons are verification evidence.

The subsequent canonical provisioning added 1 service, 20 HDAC definitions and 27 role bindings with 48 audit
receipts. Verification found zero pending additions. LOCAL and LAN both point to this database. LOCAL activation
and the LAN exclusion were verified. [INT-05 activation record](../operations/INT05_Local_Activation_2026-12-11.md)
