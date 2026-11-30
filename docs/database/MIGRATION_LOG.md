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
migrations (no applied migration was edited). **Not applied to `ctug_workspace`**: the only contact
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

Branch `ronald` from `3a77a45`. Correction commit: [[FIX_SHA]]. **No new migration**: the corrections fit the
existing columns and constraints (`academic.0005`/`0006` are established history and were not edited).
**`ctug_workspace` remains unmigrated** (still `schema: pre_0005`); its only contact was the read-only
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
