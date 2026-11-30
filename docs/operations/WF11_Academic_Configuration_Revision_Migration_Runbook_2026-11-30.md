# Academic Configuration revision and onboarding provenance: migration runbook

Prepared 30 November 2026 for `academic.0005_configuration_revision_and_onboarding_provenance` and
`academic.0006_offering_mis_code_semester_unique`. Both migrations were applied to local `ctug_workspace`
on 30 November 2026 under the owner's authorization. The backup, rehearsal, verification and current
activation evidence are recorded in the [Migration Log](../database/MIGRATION_LOG.md#local-academic-migration-and-loopback-activation).

## 1. What the migrations change

| Migration | Tables | Change |
| --- | --- | --- |
| 0005 | `academic_subjects` | CHECK `academic_subjects_units_exclusive` (lecture XOR laboratory). `classification` kept with its values (retired from the API only). |
| 0005 | `academic_sections` | New `section_letter` (backfilled from the legacy name, NOT NULL, CHECK A–D), UNIQUE (`course_id`, `year_level`, `section_letter`) replaces UNIQUE (`course_id`, `year_level`, `name`); `name` becomes nullable and keeps the original text. Primary keys unchanged. |
| 0005 | `academic_curriculum_versions` | New nullable `year_level` (NULL = earlier course-wide version) with range CHECK; UNIQUE (`course_id`, `year_level`, `label`) replaces UNIQUE (`course_id`, `label`). |
| 0005 | `academic_curriculum_subjects` | UNIQUE (`curriculum_id`, `year_level`, `term`, `subject_id`) replaces UNIQUE (`curriculum_id`, `subject_id`). |
| 0005 | `academic_subject_offerings` | New nullable `mis_code` varchar(20) with a not-blank CHECK. Existing offerings keep NULL: no MIS code is invented, and such offerings can never be used for new onboarding. |
| 0005 | `academic_semester_onboardings` | New nullable `section_id` FK; every `PendingVerification` row returns to an editable Draft (`course_confirmed` and `subjects_confirmed` cleared, version advanced; nothing else created); the status ENUM drops `PendingVerification`. |
| 0005 | `academic_semester_participations` | New `verification_basis` ENUM (existing rows `verified_evidence`: each has evidence), `evidence_id` nullable, new nullable `section_id` FK, CHECK `academic_participation_basis_consistent`. |
| 0006 | `academic_subject_offerings` | UNIQUE (`semester_id`, `mis_code`). Workspace policy approved provisionally for local development. Institutional confirmation remains pending. |

## 2. Preflight (read-only)

```powershell
cd backend
.venv\Scripts\python.exe manage.py academic_legacy_preflight
```

It runs inside `START TRANSACTION READ ONLY` and always rolls back. It prints counts and record IDs
only, plus the database it inspected, and exits with status 1 when a blocking conflict exists.
Blocking conflicts: subjects with both lecture and laboratory units, section names that cannot be
normalized to A–D for their own course and year level, and two sections normalizing to the same
course/year/letter. Resolve each deliberately through the School Admin interface (never by script);
lecture and laboratory components become separate subject records.

Informational (never blocking): `curriculum_plans_missing_a_semester` lists existing year-level plans with subjects
in only one semester (AC-R02: new and edited plans need both semesters; existing ones are kept and reconciled
deliberately through the Curriculum interface).

Read-only result on `ctug_workspace`, 30 November 2026 (schema `pre_0005`): **no blocking conflict**;
`curriculum_plans_missing_a_semester`: one plan (curriculum 1, year 1);
`pending_verification_onboardings` 0; `offerings_without_mis_code` 1; `draft_curricula` 1;
`subjects_with_classification` 1. Ordinary MIS correction is available on eligible Draft or Active offerings.
The actual legacy offering was subsequently verified as Archived. The referenced Published curriculum needs
an authorized replacement based on official information. [Legacy findings](../database/MIGRATION_LOG.md#legacy-academic-reconciliation)

## 3. Local owner authorization

The owner authorized both exact migration targets in a local maintenance window and accepted semester-scoped
MIS uniqueness for development. CTU still needs to confirm the institutional convention before a release.
Keep the application's academic writers stopped while applying and verifying these migrations.

## 4. Backup and restoration

MySQL DDL is not transactional: a failure part-way through 0005 can leave some operations applied.
The preflight runs first precisely so that the known data conflicts stop the migration before any DDL.

1. Stop the application, worker and administration writers.
2. Use `mysqldump` with a consistent InnoDB snapshot, routines, triggers, events and `--hex-blob`.
   Capture the dump in memory, encrypt it with Windows CurrentUser DPAPI and retain its ciphertext SHA-256
   in the owner-protected vault. Verify the server UUID, data directory and named pipe of a separate
   disposable MySQL instance with networking and events off. Restore the decrypted stream with the MySQL
   client to that instance's empty `ctug_workspace` schema. Compare table counts, row hashes, schema and
   migration history. The actual restoration used this procedure. [Backup evidence](../database/MIGRATION_LOG.md#local-academic-migration-and-loopback-activation)
3. Rehearse on a restored copy: `manage.py migrate academic 0005` then `manage.py migrate academic 0006`
   (if approved), each with `--plan` first; compare the resulting schema with
   `apps.academic.test_schema_reconciliation` expectations.
4. Apply on the live database in the same order, one target at a time, and verify with
   `manage.py showmigrations academic` and the preflight (schema `post_0005`).
5. If a step fails, keep writers stopped and inspect the actual schema and ledger. Restore the verified
   backup into an empty database of the same name on a separate server and compare it with the protected
   baseline. Confirm the pre-change ledger ends at academic.0004 before an owner-authorized recovery or
   cutover. [Partial-failure recovery](WF11_Migration_and_Activation_Runbook_2026-11-26.md#5-partial-failure-recovery)

Reverse migration (`migrate academic 0004`) is possible only while no row uses the new columns in a
way the 0004 schema cannot hold (a NULL section name, a student-confirmed participation without
evidence, a curriculum subject repeated in another plan); restoring the backup is the supported rollback.

## 5. Verification evidence (disposable MySQL only)

`apps.academic.test_academic_migration_0005` (4 tests) migrates a disposable database back to 0004,
writes representative historical rows and migrates forward: primary and foreign keys, original section
names and the classification value are preserved; `1-A`, `BSIT - 1B` and `2A` normalize; a pending
onboarding becomes an editable Draft; nothing is created in clearance or finance; the new constraints
are enforced. A subject with both units, an invalid letter, an ambiguous name and a canonical duplicate
each refuse **before** any schema change (the database stays at 0004 with no new column), and the
preflight command reports them. `apps.academic.test_schema_reconciliation` compares every implemented
academic, clearance and finance model with the migrated MySQL schema.

## 6. Corrections of 30 November 2026 (AC-R01–AC-R06)

No migration was added and nothing here changes. After 0005/0006 are applied: MIS codes are stored exactly as entered
(no capitalization; `utf8mb4_unicode_ci` compares them case-insensitively, so the 0006 uniqueness treats `ab-1` and
`AB-1` as the same code); an instructor assignment cannot be revoked or moved to another instructor while students'
clearance requirements for that offering are still pending with the current instructor (there is no audited
responsibility-transfer mechanism yet); the Subject offerings interface shows per-section academic readiness.

## 7. MIS code and readiness maintenance (30 November 2026)

The Workspace accepts 1 to 20 ASCII letters, digits or internal hyphens. A code begins and ends with a letter or digit.
Input handling removes surrounding Unicode White_Space and preserves the remaining characters and case. The MIS code
belongs to the actual offering. Isolated MySQL verified the nullable `varchar(20)` field and the unique index on
`(semester_id, mis_code)`. The column's `utf8mb4_unicode_ci` collation treats the tested case, accent and full-width
variants as equivalent and ignores trailing ASCII spaces for equality. New input rejects accented and full-width
letters and digits. Legacy NULLs are retained, and authorized correction remains available for eligible offerings.

The institutional format and uniqueness scope still need confirmation from CTU. See the
[isolated maintenance verification](../testing/TEST_RESULTS.md#30-november-2026--maintenance-tasks-26) and
[authorized local execution](../database/MIGRATION_LOG.md#local-academic-migration-and-loopback-activation).
