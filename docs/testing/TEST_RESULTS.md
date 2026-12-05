# Test Results and Evidence — CTU-G Workspace

**As of 4 December 2026.** Each dated entry records the evidence for that change. Earlier entries retain their historical results.

## 4 December 2026 — MT-02.01 Account Directory visibility correction

The administrative-role exclusion is removed from the Account Directory. The Student and Instructor tables now list every
Approved, non-framework account holding that role, including accounts that also hold Admin, Technical Super Admin,
Treasurer, SSG Advisor or custom roles, and the signed-in account. Accounts are categorized by assigned roles only and
appear once per table. Visibility is separate from authority: the detail of an administrator, governance or own account
is readable, reports `protection` (`privileged_account` / `own_account`) and offers no status action. The page shows a
read-only note instead of Deactivate/Reactivate or assisted recovery. The suspend/activate and assisted-recovery services
are unchanged and still refuse these accounts inside their locks (D-71). No migration, catalogue revision or provisioning.

| Check | Result | Exit |
| --- | --- | --- |
| Backend focused: `test_mt02_account_directory`, `test_wf0205_account_status`, `test_wf0206_account_history`, `test_wf02_dashboard_integration` (disposable MySQL) | 51/51 | 0 |
| Backend regression: all 44 `apps.accounts` test modules + access-control `test_wf0201_release_safeguard`, `test_wf0205_p3b_compatibility`, `test_wf0205_school_accounts_provisioning`, `test_v27_ordinary_management`, `test_wf0301_d85_p3b_compatibility` + `config.test_dev_features` | 792/792 | 0 |
| Frontend `npm run lint`, `npm run build` (type-check + build) | Clean / built | 0 |
| Frontend unit tests (`npm test`) | 330/330 | 0 |
| Browser: `account-directory-errors`, `account-management-readonly-errors` (incl. 360–1440 px, three themes, AA contrast) | 20/20 | 0 |
| Real stack: `scripts/verify_mt01_mt02_live.py` (live Django, Vite, headless Edge, disposable MySQL) | All phases passed | 0 |
| LOCAL read-only verification on `ctug_workspace` (LOCAL-mode settings, `READ ONLY` MySQL session, in-memory sessions) | 63/63 checks; 0 write statements | 0 |

**LOCAL result.** As each of the three School Admins (#3, #9, #13), the Instructor table now lists #9 (Admin,
Instructor, Technical Super Admin) and #13 (Admin, Instructor). Before the correction both were hidden. #9 and #13 each
see their own row once. The Student table is unchanged (#6, #15, #16). #3 (Admin only) is counted as holding neither
role. The framework superuser #2 stays hidden (404). Every protected detail returned `protection` and no actions, and
every status history read returned 200. The tests ran in an isolated worktree containing only this change, because
the shared checkout held unrelated uncommitted work (password policy). That work also stopped the LOCAL launcher's
runserver (`zxcvbn` not installed), so the check above used the real views in-process instead of the running launcher.

## 4 December 2026 — MT-05 MIS Code Architecture and local activation

The MIS code now belongs to the class record (semester + class section + subject) instead of the reusable Subject.
Commits are on `mt05-mis-code-architecture`, branched from `ronald` at `00139d9`: `253843d` (code and tests), `7f07d63` (MT-01/MT-02 driver, test only), `b51721c` (count wording) and
this record. `ronald` was fast-forwarded to `f3355f3` inside the authorized window.
- **`academic.0010` was applied to `ctug_workspace`** at 13:36:00 +08:00 in the owner-authorized window (table below;
  [Migration Log](../database/MIGRATION_LOG.md#owner-authorized-execution-on-ctug_workspace--4-december-2026)).
  Before the window it received only read-only inspections (READ ONLY transactions, write counters unchanged).
- **Mutating checks** ran on disposable MySQL 8.4.13 (`test_ctug_registration_<16 hex>`).

| Check | Result | Exit / retries |
| --- | --- | --- |
| Backend full suite (162 modules: the 161 before, plus `test_academic_migration_0010`), disposable MySQL | 2,646/2,646 in 1,234.1 s (code at `7f07d63`; `b51721c` changes frontend text only) | 0 |
| Backend focused (academic configuration, onboarding, history, readiness, migrations `0005`–`0010`) | All pass after the test rewrites (two fixture errors fixed: a Closed-semester fixture and one expected code) | 0 |
| Model/migration drift | None | 0 |
| Fresh database → `academic.0010`, generated Full Schema section 8 (`CTUG_SCHEMA_DBML_OUT`) | Byte-identical to the documented section: no DDL | 0 |
| Frontend `tsc -b`, ESLint, `npm test`, `npm run build` | tsc 0; lint 0; unit 330/330; build 0 | All 0 |
| Mocked browser `npm run test:registration-ui` files, `--test-concurrency=2` | 237/237 | 0. A first run in the new worktree gave 233/237: the gitignored licensed `ClashGrotesk-Variable.woff2` was missing from the worktree (font probes failed), and two readiness tests timed out under load (4/4 alone). After copying the font (not committed), the full rerun passed. Font probe on the baseline `00139d9` sources without the font: the same failure |
| After `b51721c`: `tsc -b`, ESLint, build, unit; mocked Academic Settings and readiness files | 0; 0; 0; 330/330; 18/18 (screenshots in `…/2026-12-04-mt05/mocked/`) | All 0 |
| Real stack `verify_academic_onboarding_live.py` (rewritten for MT-05; real Vite, Django, Edge, 6 phases) | Pass; 16 screenshots in `docs/testing/evidence/2026-12-04-mt05/real-stack/` (final run, with the licensed font present) | 0 on the first run, and 0 on the final run after `b51721c`. One rerun under full backend-suite load timed out at a sign-in navigation (phase 5); the next run on a quiet machine passed |
| Real stack `verify_mt01_mt02_live.py` | Pass after the test-only `7f07d63` | First run 1: it still expected the former Subject code `010004`. Then 0 |
| Real stack `verify_instructor_registration_live.py` | Pass | 0 |
| Real stack `verify_mt03_mt04_live.py`, `verify_mt03_v26_live.py`, `verify_mt03_v27_live.py` (Access Control, catalogue v2.6/v2.7) | Pass | 0 each (first run) |
| Live `ctug_workspace` inspection (read only) | 8 classes inherit 8 distinct Subject codes; 0 explicit, 0 missing, 0 conflicting; write counters unchanged | 0 |

**Changes during this verification:** `b51721c` shows "1 class" instead of "1 classes" in the assignment count (re-verified as above). Test-only: the real-stack MT-01/MT-02 driver
now takes its expected history codes from the actual class records. The shared onboarding fixture now gives every
class its own code, so the old Subject codes `010001`–`010004` no longer apply.

**Owner scenarios (§11).**

| # | Scenario | Evidence |
| --- | --- | --- |
| 1 | A Subject without a MIS code | `test_a_subject_has_no_mis_code_and_its_classes_keep_their_own`; HTTP `test_subjects_have_no_mis_field_and_class_codes_are_validated_over_http` (a `mis_code` field gives 400); mocked "MT-05: Subjects have no MIS code field…"; real stack admin phase (7 Subjects created without MIS, legacy column NULL) |
| 2 | That Subject in a Curriculum | `test_a_subject_without_mis_code_is_reused_by_curricula_and_stays_editable`; real stack curriculum phase |
| 3 | Different sections, different codes | `test_each_class_has_its_own_mis_code_across_sections_and_school_years` (GT61 / GT81); real stack CC 101 = `010021` (1A), `010031` (1B), `0aB-41` (1C) |
| 4 | Same Subject and Instructor later with a new code | Same test: 2027–2028 BSIT-1A GT85 |
| 5 | Previous year's code unchanged | Same test; real stack: the closed first semester's 14 class codes are identical after the second semester's class (`010026`) was created |
| 6 | Instructor replacement keeps the code | `test_replacing_the_instructor_keeps_the_class_mis_code`; real stack reassign phase (`010021` kept, two assignment rows, signed decisions untouched) |
| 7 | Leading zeros and letter case | Real stack ` 0aB-41 ` stored as `0aB-41`, correction to `0Lb-43`; mocked `0GT60`, `gT-062`, `0gT-62` |
| 8 | Invalid duplicates prevented | Client: batch duplicate (any case); server: `010021` reused in 1B refused (nothing assigned), API `0AB-41` refused as `mis_code_exists`; concurrency tests `test_two_sections_racing_for_one_mis_code_record_it_once`, `test_concurrent_mis_code_corrections_record_exactly_one_code` |
| 9 | Regular Student retrieves class codes | Real stack Regular step 3 shows `010021`–`010025` (1A) and not 1B's codes; participation subjects reference those classes |
| 10 | Irregular Student selects actual classes | Real stack: `010021`, `010032`, `010024`, `010035`, `010033` across 1A/1B; other classes of a chosen Subject disabled ("Subject already chosen") |
| 11 | Finalized enrollment and clearance references preserved | `test_a_class_selected_by_a_student_keeps_its_mis_code`; real stack `mis_code_locked` and no Correct action after selection; migration test snapshot of participation, clearance and fee rows |
| 12 | Atomic enrollment, clearance and fee | Real stack injected failure rolled back, then 2 participations, 2 clearances (5 + 2 requirements each) and 2 PHP 1,500.00 obligations; duplicate submission created nothing |
| 13 | History shows original codes | `test_recorded_mis_codes_shown_in_history_can_never_be_rewritten`; migration test history API shows `0Ab-101`, `010001` |
| 14 | v2.7 and Access Control operational | Backend full suite; real stack `verify_mt03_v27_live.py`, `verify_mt03_v26_live.py`, `verify_mt03_mt04_live.py` |
| 15 | DB integrity after migration | `test_academic_migration_0010` (SHOW CREATE TABLE and every other row unchanged, refusal before change, reverse); fresh database → `0010` DBML byte-identical to Full Schema section 8; drift none |

**Live activation (owner-authorized, 4 December 2026; `ctug_workspace`).**

| Step | Result | Exit |
| --- | --- | --- |
| Read-only inspection (launcher running), then formal `inspect` at `f3355f3` | 8 inherited, 0 explicit, 0 missing, 0 conflicting; plan exactly `academic.0010`, no SQL | 0, 0 |
| Stop the verified launcher; fast-forward `ronald` `00139d9` → `f3355f3` | Stopped cleanly, record removed, ports free; checkout clean | 0 |
| Fresh backup `wf11-mt05-20261204-133529-77d8a455` | 207,686 bytes; 0 integrity violations; no source writes | 0 |
| Independent restore and rehearsal (disposable `mysqld`) | Restore equal to the baseline; migration, preservation checks and read smoke passed on the first attempt | 0 |
| Apply `academic.0010` | Applied 13:36:00, verified 13:36:01; identical to the rehearsal; ledger 46; 0 violations | 0 |
| Restart `Start-CTUG-LAN.ps1 -Local`; read-only `check` | Loopback only; 13 GETs 200; eight codes exact, offerings 2–8 locked, history original | 0 |
| Read-only operational views | Student Enrollment Verification, history and enrollments show `GT60`–`GT66`; both instructors' class lists; both curricula; current period. All 200 | 0 |
| Access-control provisioning (verify only) | v2.5, v2.6, v2.7 `VERIFIED`. The MT-03/MT-04 one-time verifier refuses because of an in-app grant made before the window (binding 39, receipt 123); see the Migration Log | 0 (v2.5–v2.7) |

**Not claimed:** Human Approval and LAN acceptance. LAN mode and production remain off. Nothing was pushed.

## 4 December 2026 — Access Control Management simplification and catalogue v2.7 local activation

Commits: `b2cf812`, `afcace3` on `mt03-tsa-ordinary-authority`, merged into `ronald` as `a58a640`, then this record.
Mutating checks used disposable MySQL (`test_ctug_registration_<16 hex>`) or an independently restored copy;
`ctug_workspace` received only the six approved v2.7 records (Migration Log, 4 Dec) and read-only checks. The isolated
v2.7 suites and the real-stack driver use the exact v2.7 policy (`validation_v2_7.policy_as_settings()` with the v2.6
policy and both appointment gates); the rehearsal smoke and `ctug_workspace` use the launcher's actual LOCAL settings.

| Check | Result | Exit / retries |
| --- | --- | --- |
| Backend full suite (161 modules), disposable MySQL | 2,639/2,639 in 1,563.9 s | 0 |
| Backend focused: v2.7 suite; related Access Control regression; launcher and settings tests | 28/28; 616/616; 17/17 | 0 each |
| Model/migration drift | None | 0 |
| Frontend `tsc -b`, ESLint, `npm test`, `vite build` | tsc 0; lint 0; unit 330/330; build 0 | All 0 |
| Mocked browser `npm run test:registration-ui` files, `--test-concurrency=2`, no backend tests running | 236/237: `design-foundation` ("peso and digits use the same face", a font probe on the public Create Account page) | 1. That file alone: failed again; that test alone, 3 more runs: 2 passed, 1 failed (intermittent). No file it covers changed. Not counted as a complete pass |
| Mocked browser, Access Control management file | 9/9 | 0 |
| Real stack `verify_mt03_v27_live.py` (13 phases covering the 12 owner scenarios; real Vite, Django, Edge) | Pass; 19 screenshots in `docs/testing/evidence/2026-12-04-mt03-v27/real-stack/` | 0 |
| Real stack `verify_academic_onboarding_live.py`, `verify_mt01_mt02_live.py`, `verify_instructor_registration_live.py` | Pass | 0 each |
| Real stack `verify_mt03_mt04_live.py`, `verify_mt03_v26_live.py` | Pass after aligning their assertions with the v2.7 UI (`afcace3`: protected section, notice and catalogue wording) | First run 1 each (selector timeouts); 0 each after |
| Window rehearsal on the restored fresh backup (v2.7 provisioning, integrity, readiness, the real Technical Super Admin's authorization matrix, 24-step functional HTTP smoke under the actual LOCAL settings) | Pass | 0 (first attempt) |
| Live apply on `ctug_workspace` | Identical to the rehearsal (+1 permission, +1 binding, +1 role, +3 receipts); integrity 0 violations; drift clean | 0 |
| Launcher `-Local -CheckOnly`, then `-Local` | 22 of 22 LOCAL features, including `mt03.ordinary_management_v27`; servers on 127.0.0.1 only | 0 |
| Read-only live smoke (no sign-in, no writes) | 16 anonymous probes: Access Control reads 401, writes 403, signing routes 404; provisioning VERIFIED ×4; readiness clean; insert/update/delete counters unchanged | 0 |

**Product code** did not change after `b2cf812`. The browser failure touches no Access Control code path.

**Pending, not claimed:** Human Approval; independent review of catalogue v2.1–v2.7, including the local D-100
simplification; physical campus LAN acceptance. LAN mode and production remain off.

## 4 December 2026 — MT-03 final functional completion and catalogue v2.6 local activation

Commits: `ef90045`, `4562f20`, `7c43cba`, `4be4908`, `7304978` on `mt03-final-completion`, merged into `ronald` as
`74c1f49`, then this record. Mutating checks used disposable MySQL (`test_ctug_registration_<16 hex>`) or an
independently restored copy; `ctug_workspace` received only the authorized v2.6 provisioning (Migration Log, 4 Dec) and
read-only checks. The isolated suites use the exact v2.6 policy (`validation_v2_6.policy_as_settings()`); the
rehearsal smoke and `ctug_workspace` use the launcher's actual LOCAL settings with that policy.

| Check | Result | Exit / retries |
| --- | --- | --- |
| Backend full suite (before the owner record), disposable MySQL | 2,656/2,656 in 1,173.1 s | 0. An earlier run had 1 failure (a `test_mutations` assertion expecting the service-wide scope; the per-code scope is intended); fixed in the test |
| Backend focused after recording the owner authorization (v2.6, launcher features, activation, v2.5, readiness, mutations, management; framework governance and WF-03.01 suites) | 127/127 and 153/153 | 0. The first focused run had 3 failures: tests asserting the pre-approval state; they now patch the record away |
| Model/migration drift | None | 0 |
| Frontend `tsc -b`, ESLint, `npm test`, `vite build` | tsc 0; lint 0; unit 324/324; build 0 | All 0 |
| Mocked browser `npm run test:registration-ui` (default concurrency 7) | 220/237; 17 failures, all the first `page.goto` timing out at 30 s (each file starts its own Vite server) | 1. Earlier full run during heavy load: 216/237; its 21 failing tests passed alone (4/4, 16/16, 3/3) |
| Mocked browser, same files, `--test-concurrency=2`, no backend tests running | 235/237: `design-foundation` (a font-face probe ran before the web font loaded) and `role-assignments` (a navigation reset the page during an evaluation) | 1; both files re-run alone: 2/2 and 6/6 (0) |
| Real stack `verify_mt03_v26_live.py` (10 steps, real Vite, Django, Edge; v2.6 policy) | Pass (45.1 s on `ronald`); 12 screenshots in `docs/testing/evidence/2026-12-03-mt03-final/real-stack/` | 0 |
| Real stack `verify_mt03_mt04_live.py`, `verify_mt01_mt02_live.py`, `verify_academic_onboarding_live.py`, `verify_instructor_registration_live.py` (run on `4be4908`, before the owner record) | Pass | 0 each |
| Window rehearsal on the restored fresh backup (v2.6 provisioning, integrity, readiness, the real Technical Super Admin's authorization matrix, 23-step functional HTTP smoke under the actual LOCAL settings) | Pass | Attempts 1–2 stopped in the new smoke at its own status lists (the server refused with 409 `not_custom` and 404 for an ineligible account); both are refusals; attempt 3 passed. Each attempt used a new disposable restore |
| Live apply on `ctug_workspace` | Identical to the rehearsal (+1 permission, +1 binding, +2 receipts); integrity 0 violations; drift clean | 0 |
| Launcher `-Local -CheckOnly`, then `-Local` | 21 of 21 LOCAL features, including `mt03.ordinary_delegation_v26` | 0 |
| Read-only live smoke (no sign-in, no writes) | Anonymous Access Control APIs 401, anonymous write 403, signing routes 404; provisioning VERIFIED ×3; readiness clean; real Technical Super Admin authorized as in the matrix; insert/update/delete counters unchanged | 0 |

**Product code** did not change after `7304978`. The browser timeouts touch no Access Control code path and pass in
isolation.

**Pending, not claimed:** Human Approval; independent review of catalogue v2.1–v2.6; physical campus LAN acceptance.
LAN mode and production remain off.

## 3 December 2026 — Final UI/UX (UI-11, UI-12) and MT-03/MT-04 local activation

Commits on `ronald`: `02754a6` (UI-11/UI-12), `086ed0d` (merge of `mt03-mt04-activation`: R1 fail-closed launcher
prerequisites and catalogue v2.5 custom-role delegation), then this record. Mutating checks used disposable MySQL
(`test_ctug_registration_<16 hex>`) or an independently restored copy; `ctug_workspace` received only the authorized
migrations and provisioning (Migration Log, 3 Dec) and read-only smoke checks. Delegation policies differ by
context: the isolated suites and `verify_mt03_mt04_live.py` use **test-only** policies (`ISOLATED` and focused
fixtures); the rehearsal smoke and `ctug_workspace` use the **actual local v2.5 policy** (custom roles only, one code).

| Check | Result | Exit / retries |
| --- | --- | --- |
| Frontend before the merge (UI-12): `tsc -b`, ESLint, `npm test`, mocked browser, `vite build` | tsc 0; lint 0; unit 323/323; browser 237/237; build 0 (entry 339.94 kB, gzip 102.69) | All 0; no retries |
| Backend focused after the merge (R1, activation, readiness, v2.5) | 37/37 | 0 |
| Backend full suite, 161 modules, disposable MySQL | 2,639 run in 1,392.6 s: 2,638 passed, 1 error | 1. The error was the harness: `scripts.test_registration_review_profile` imports its sibling script by plain name and cannot load as a package module; run from `backend/scripts` as written it passes 10/10 |
| Model/migration drift | None | 0 |
| Frontend after the merge: tsc, ESLint, unit, build, `npm ls --all` | tsc 0; lint 0; unit 323/323; build 0 with byte-identical bundle hashes (the merge changed no frontend file); dependency tree valid | All 0 |
| Mocked browser after the merge | 235/237; the two failures were the first `page.goto` of `applicant-detail-errors` and `applicant-rejection-errors` timing out at 30 s while the full backend suite ran concurrently | 1; re-run of both files alone 19/19 (0) |
| Real stack `verify_mt03_mt04_live.py` (six phases) | Pass, 13 screenshots in `docs/testing/evidence/2026-12-03-final-mt03-mt04/real-stack/` | Attempts 1–2 failed in the driver (stale non-exact tablist name now also matching the UI-09 module navigation; no wait for the lazily loaded panel); fixed in the driver; attempt 3 passed (73.4 s); attempt 4 passed (48.7 s) after capturing evidence with reduced motion |
| Real stack `verify_mt01_mt02_live.py` (six phases) | Pass (61.3 s) | 0, first attempt |
| Real stack `verify_academic_onboarding_live.py` (six phases) | Pass (92.4 s) | Attempts 1–2 failed on a stale assertion counting every tab on the page (UI-09 adds the module navigation and sibling features); fixed in the driver; attempt 3 passed |
| Real stack `verify_instructor_registration_live.py` | Pass (13.1 s) | Attempt 1 failed on a stale pending-row field set (D-32 as amended 24 Nov adds `full_name`, `email`, `email_verified`, already asserted by the unit suites); aligned; attempt 2 passed |
| Window rehearsal on the restored fresh backup (migrations, both provisionings, integrity, readiness, real-stack smoke under the actual LOCAL settings and v2.5 policy) | Pass | Attempts 1–2 stopped in the new smoke script (nonexistent `Permission.is_active` filter; non-exact tablist match); product code unchanged; attempt 3 passed. Each attempt used a new disposable restore |
| Live apply on `ctug_workspace` | Identical to the rehearsal; integrity 0 violations; drift clean | 0 |
| Read-only live smoke (no sign-in, no writes) | Anonymous module and signature APIs 401; signing routes 404; provisioning VERIFIED ×2; readiness clean; effective access correct; new tables empty; global insert/update/delete counters unchanged | 0 (one probe retry: the root page needs `Accept: text/html`) |

**Product code** did not change after `02754a6` except by the reviewed merge. The driver fixes above touch test
drivers only (`mt03-mt04-live.mjs`, `academic-onboarding-live.mjs`, `verify_instructor_registration_live.py`).

**Screenshots.** The full-page captures re-run the sidebar width transition (UI-08); a viewport capture and the
mocked shell probe measured the sidebar at 252 px at 900–1450 px heights, so this affects captures only. Evidence is
taken with reduced motion. The fixed header appears where the viewport ended, as in full-page captures generally.

**Pending, not claimed:** Human Approval; independent review of catalogue v2.1–v2.5; physical campus LAN acceptance
(AUDIT A-27). LAN mode and production remain off.

## 2 December 2026 — MT-03 Access Control Management and MT-04 signatures

The starting point was `ronald` at `fa46cb1b0f4b4429f2389d10df833aaec3c60bc0`. The code is in two local commits:
`6ad8d03` (MT-03) and `72a9eb8` (MT-04). Every database-backed check used a disposable
`test_ctug_registration_<16 hex>` database, and no SMTP was used. `ctug_workspace` was only read, in one read-only
inspection. No migration was applied there, no permission was provisioned there, and no account role changed.

**Implemented** (local; every switch default-off; routes only in the isolated review URLconfs, except the account's own
signature routes, which are in `config.urls` behind `WORKSPACE_SIGNATURES_ENABLED`):
- **MT-03.** One Access control management item with five mini-features and sub-tabs, custom roles, custom-role
  assignment, the revised Role permissions view, fixed audit reasons on every write, and the read-only Permission
  catalogue. It includes the pinned catalogue v2.4 delta for `access_control.roles.custom.manage` and a local-only
  provisioning command.
- **MT-04.** "My signature" (draw, upload, preview, save, replace, deactivate, history) on two new tables, plus a
  reusable signing service and the `clearance_requirement_signoffs` table.

**Awaiting provisioning or WF-06:**
- On `ctug_workspace`: migrations `signatures.0001` and `clearance.0002` are not applied. The provisioning command
  has not run, so neither `access_control.roles.custom.manage` nor `clearance.signatures.self.manage` is bound there.
  Both need separate owner approval.
- Catalogue v2.4 independent review is OPEN.
- The WF-06.03 signing endpoint and screen do not exist yet.

| Check | Result | Exit |
| --- | --- | --- |
| Read-only inspection of `ctug_workspace` (before implementation) | 25 permissions; `clearance.signatures.self.manage` absent; no signature tables. Roles: Student 2, Instructor 2, Treasurer 0, Admin 2, Technical Super Admin 1. The six `access_control` codes are bound to Technical Super Admin only; no account overrides | 0 |
| Full Django regression (155 modules: every `apps/*/test_*.py`, `apps/*/tests.py` and `config/test_*.py`) | **2,559 of 2,559** on `test_ctug_registration_7fe91dd825cce8de` in 1,214.807 s, first run | 0 |
| MT-03 backend (`apps.access_control.test_mt03_access_control_management`, new) | 15 of 15 | 0 |
| MT-04 backend (`apps.signatures.test_mt04_signatures`, new) | 9 of 9 | 0 |
| MT-04 migrations, fresh and populated MySQL (`apps.signatures.test_mt04_migrations`, new) | 2 of 2 (focused run of the three suites: 26 of 26 on `test_ctug_registration_dd47cd69fff6d985`) | 0 |
| Schema reconciliation (now also the `signatures` app) | 2 of 2; Full Schema section 8 regenerated from it | 0 |
| Model/migration drift (`isolated_check.py --drift`) | None | 0 |
| Frontend unit tests (`npm test`) | **320 of 320** | 0 |
| Mocked browser regression (`--test-concurrency=2`, headless Edge) | **220 of 220**, first run, 417 s | 0 |
| TypeScript (`tsc -b --pretty false`) | No errors | 0 |
| ESLint (`npm run lint`) | 0 errors, 0 warnings | 0 |
| Production build (`npm run build`) | Built. Main chunk 642.21 kB (165.06 kB gzip); Vite's existing 500 kB chunk-size warning applies | 0 |
| Existing real-stack acceptance (`verify_academic_onboarding_live.py`) | 1 of 1 on `test_ctug_registration_d9c38e263e1a948d` in 154.332 s; six phases exited 0 | 0 |
| Existing real-stack acceptance (`verify_mt01_mt02_live.py`) | 1 of 1 on `test_ctug_registration_d5818eeddf19b6c8` in 92.877 s; six phases exited 0 | 0 |
| MT-03/MT-04 real-stack acceptance (`verify_mt03_mt04_live.py`, new), final run | 1 of 1 on `test_ctug_registration_4f2c2927f07b5ded` in 94.250 s; six phases exited 0 | 0 |
| MT-03/MT-04 real-stack, development attempts | The first two attempts failed in the new driver before or after the browser phases (a duplicated `ROOT_URLCONF` keyword; seeding with role context on). The third failed one driver assertion that checked the custom-role holder's refusal after the requirement was already signed (`already_decided`); the check moved before signing. Product code did not change between attempts. The fourth attempt (`test_ctug_registration_828887c9f07313d1`) and the final run passed | 1, 1, 1, 0 |
| MT-03 commit on its own (worktree at `6ad8d03`) | TypeScript and ESLint clean; unit 316 of 316; `config.test_dev_features` 8 of 8 | 0 |

**Environment note.** During the standalone check of the MT-03 commit, removing a temporary worktree followed its
`node_modules` junction and deleted packages from `frontend/node_modules`. `npm install` restored them: all 173
packages match `package-lock.json`, which, like `package.json`, is unchanged. The production bundle hash is identical
before and after. The frontend unit, TypeScript, ESLint, build and browser results above were all taken after the
restoration.

**MT-03 coverage.**
- **Roles.** A custom role is created with no permissions, listed with assigned and permission counts, and audited
  with its reason. Duplicates (ignoring case, spaces and punctuation) and reserved or system-like names are refused.
  System roles are never edited. Rename is refused while the role is referenced. Activation and deactivation advance
  the holders' session revocation. Nothing is ever deleted.
- **Assignment.** Only Student or Instructor holders are eligible. Admin, Technical Super Admin (dormant included),
  the actor and accounts without a base role are refused. Expected-state conflicts are detected. Only a composite
  Technical Super Admin with the exact code may assign or revoke; School Admin, Student and anonymous requests are
  refused through the direct API.
- **Permission boundary.** A custom role may hold only ORD codes that the v2.4 catalogue default-binds to Student or
  Instructor. Governance and other codes are refused in role permissions, Grants and restrictions, including by
  direct API. An Explicit Deny beats a custom-role Grant.
- **Catalogue v2.4.** Pins, chain validation and the refused independent approval.
- **Provisioning.** Refusals, idempotence and the outside-scope invariant.
- **Route surface.** Isolated URLconfs only; refusal while the protected executor is enabled.
- **Frontend.** One sidebar item, five tabs, sub-tabs and legacy links. Required fixed reasons, fixed refusal copy and
  the uncertain-outcome pause. Grouped role permissions with protection markers. The read-only catalogue. AA contrast
  and no overflow at 360–1440 px in three themes.

**MT-04 coverage.**
- **PNG validator.** All five filters. Refuses a JPEG body, oversize, a bad CRC, metadata chunks, 16-bit, interlace,
  out-of-range dimensions, an empty image, a filled image and a decompression bomb.
- **Versions.** Create, replace and deactivate keep exact versions and audit rows. Stale expected versions are
  refused (409 `state_changed`).
- **Ownership.** Another account's image is 404. Authorization uses the permission, never a role name: a custom role
  works, and an Explicit Deny wins. The image response is `no-store`, `nosniff`, sandboxed and same-origin.
- **Signing.** Refused without confirmation, signature, assignment as signatory or authority, or with the switch off.
  A resolved signatory signs once (`already_decided` afterwards). The sign-off binds the exact version and SHA-256,
  and a later replacement leaves it unchanged. A used version cannot be deleted (PROTECT). The role context is
  recorded and enforced.
- **Concurrency.** Three simultaneous saves leave exactly one active version. Signing racing a replacement binds a
  consistent, preserved version.
- **Migrations.** See the Migration Log.
- **Frontend.** The menu item depends on the exact code. Drawing (pointer) and JPEG upload are re-encoded to a PNG
  whose chunks the server accepts. Exact request bodies, fixed refusal copy, history, deactivation, and AA contrast at
  360–1440 px in three themes with white signature paper.

**Real-stack phases** (`verify_mt03_mt04_live.py`; real Django with the isolated review URLconf, real Vite, headless
Edge, disposable MySQL; specification steps in brackets):
1. **tsa [1–5].**
   - A composite Technical Super Admin signs in and switches to that role. The sidebar has one Access control
     management item and the five tabs, each loading real data.
   - Creates "Library Clerk" through the UI with a reason. Direct API: a near-duplicate name gives 409
     `role_exists`, and "School-Admin" gives 409 `reserved_name`.
   - Grants `clearance.signatures.self.manage` to the role. Governance codes are read only, and a direct governance
     grant is refused.
   - Assigns the role to a Student account through Custom roles (table CTU-G ID, Full Name, Assigned Roles, Status,
     Actions). A repeat assignment is refused (409).
   - The WF-03.05 inspector reports exactly `clearance.signatures.self.manage` as effective for that role.
   - Database: only that binding; the assignment exists; the member's sessions ended; audit rows use fixed reasons.
2. **member [6–8].**
   - As Student, `signatures/me/` is 403. In the Library Clerk context, "My signature" appears in the account menu.
   - Draws and saves (v1), then uploads a JPEG and replaces it (v2). History shows both versions.
   - The v1 image is 200 `image/png`, `no-store`, sandbox CSP. MT-03 APIs are 403.
   - Database: versions (1, drawn, inactive) and (2, uploaded, active); the stored bytes hash to their SHA-256;
     audit is created then replaced.
3. **instructor-save / instructor-replace [8, 10].**
   - The assigned Instructor saves a signature. Another account's image is 404, and no HTTP signing route exists
     (404/405).
   - The driver signs the subject requirement through the service with the Instructor role scope.
   - The Instructor then replaces the signature. The sign-off still references v1 with its SHA-256, the v1 bytes are
     unchanged, and the acting role is Instructor.
4. **tsa-deny [9].** Through Account overrides → Deny and revoke, with reason `policy_enforcement`, the Technical
   Super Admin denies `clearance.signatures.self.manage` to the member.
5. **denied [9].**
   - In the Library Clerk context the menu item is gone, the page shows "This section is unavailable", and the API
     is 403 for read and deactivate. No signature was changed or deleted.
   - A School Admin cannot open Access control management (UI), and its API is 403.
   - Anonymous requests get 401.
6. **Signing boundaries [10]** (service): `already_decided`, `signatory_unresolved` (Treasurer fee),
   `not_found`, `not_enabled` (switch off) and `not_signatory` (custom-role holder with an active signature).

| Screenshot | Shows |
| --- | --- |
| [Roles](evidence/2026-12-02-mt03-mt04/real-stack/mt03-01-roles.jpg) | Five mini-features; system roles protected |
| [Role assignments](evidence/2026-12-02-mt03-mt04/real-stack/mt03-02-role-assignments.jpg) | Sub-tabs School Admin and Custom roles |
| [Role permissions](evidence/2026-12-02-mt03-mt04/real-stack/mt03-03-role-permissions.jpg) | Searchable role selector, service grouping |
| [Account overrides](evidence/2026-12-02-mt03-mt04/real-stack/mt03-04-account-overrides.jpg) | Allow (Grant) and Deny and revoke |
| [Permission catalogue](evidence/2026-12-02-mt03-mt04/real-stack/mt03-05-permission-catalogue.jpg) | Read-only catalogue v2.4 with protection and associated roles |
| [Custom role created](evidence/2026-12-02-mt03-mt04/real-stack/mt03-06-custom-role-created.jpg) | Library Clerk created with no permissions |
| [Permission granted](evidence/2026-12-02-mt03-mt04/real-stack/mt03-07-permission-granted.jpg) | One eligible permission granted; governance codes protected |
| [Custom role assigned](evidence/2026-12-02-mt03-mt04/real-stack/mt03-08-custom-role-assigned.jpg) | Assignment table and confirmation |
| [Explicit Deny](evidence/2026-12-02-mt03-mt04/real-stack/mt03-09-explicit-deny.jpg) | Deny recorded for the member |
| [Signature saved](evidence/2026-12-02-mt03-mt04/real-stack/mt04-01-signature-saved.jpg) | First version saved under the custom role |
| [Replaced with history](evidence/2026-12-02-mt03-mt04/real-stack/mt04-02-signature-replaced-history.jpg) | v2 active, v1 kept |
| [Signer replaced after approval](evidence/2026-12-02-mt03-mt04/real-stack/mt04-03-signer-replaced-after-approval.jpg) | The approval keeps v1 |
| [Denied](evidence/2026-12-02-mt03-mt04/real-stack/mt04-04-denied.jpg) | Explicit Deny wins over the custom role |

**Changed expectations** (existing tests updated for the single Access control management item):
- `wf03-six-subflow-wiring`: WF-03.01–03.04 are tabs with legacy links.
- `role-assignment` and `role-permissions`: the navigation item became `access-control`.
- `account-grants`: the Allow sub-tab is gated.
- `dashboard-navigation`: the v2.4 code is a catalogue code.
- `dashboard-shell-errors`: the Soon link is "Access control management".
- `role-assignments-errors`: the embedded heading is "School Admin assignments".
- `role-context-permissions-errors`: the role selector is a searchable select.

### Commands

From the repository root:

```powershell
& $python .local/final-maintenance/isolated_check.py --drift
& $python .local/final-maintenance/isolated_check.py manage.py test @modules --noinput
& $python .local/final-maintenance/isolated_check.py scripts/verify_academic_onboarding_live.py
& $python .local/final-maintenance/isolated_check.py scripts/verify_mt01_mt02_live.py
& $python .local/final-maintenance/isolated_check.py scripts/verify_mt03_mt04_live.py (Join-Path (Get-Location) 'docs/testing/evidence/2026-12-02-mt03-mt04/real-stack')
```

From `frontend`: `npm.cmd test`, `node --test --test-concurrency=2 tests/browser/*-errors.test.mjs`,
`.\node_modules\.bin\tsc.cmd -b --pretty false`, `npm.cmd run lint`, `npm.cmd run build`.

## 2 December 2026 — MT-01 and MT-02 final corrections (MIS Code policy, Finance compatibility)

The starting point was `ronald` at `9e49ffba668a05c63657e9b97536084cff0f9562`. There was no schema change and no
migration, and `ctug_workspace` was not accessed. Every database-backed check used a disposable
`test_ctug_registration_<16 hex>` database.

**Changes.**
- **MIS Code policy.** A Subject MIS code is optional at creation and may be entered once when missing. A recorded
  code is never changed or removed (`mis_code_immutable`, HTTP 409). The check runs under the row lock after the
  version check, with an UPDATE conditional on the stored code. The Subject form shows a recorded code read only
  and never resends it.
- **Finance.** `semesterFeesApi.ts` recognizes the AC-V04 `Deactivated` status (display only).
- **Owner decisions** on the Verified status, the shared Enrollment verification label and administrator account
  visibility are recorded in the Workflow Catalogue and SRS. They needed no code change.

| Check | Result | Exit |
| --- | --- | --- |
| Focused backend: academic configuration (services, HTTP, concurrency), enrollment history, onboarding (services, HTTP, concurrency), readiness, instructor access, dashboard boundary, WF-11 HTTP, MT-02 directory, account status, history and dashboard integration, semester fees | 230 of 231 on `test_ctug_registration_53b294797bed3172`. `test_mis_identity_is_the_subject_code_without_semester_conflicts` expected a Subject MIS-code edit to change its classes. It now expects `mis_code_immutable`, with both class codes unchanged (`CHANGED EXPECTATION`). That module then passed 48 of 48. | 1, then 0 |
| Full Django regression | **2,533 of 2,533** on `test_ctug_registration_f1e92aa12e56575e` in 2,422.397 s (first run of the final tree) | 0 |
| Model/migration drift | None | 0 |
| Frontend unit tests (`npm test`) | 307 of 307 | 0 |
| Mocked browser regression, first run | 205 of 206. The "Irregular" onboarding test read the Step 4 page text before the review data loaded (passes 3 of 3 alone). The Regular and Irregular Step 4 reads now wait for the review table; assertions are unchanged. | 1 |
| Mocked browser regression, rerun | **206 of 206** | 0 |
| TypeScript, ESLint | No errors; 0 errors and 0 warnings | 0 |
| Production build | Built. The main chunk is 550.94 kB (145.17 kB gzip). | 0 |
| Real-stack acceptance (`verify_academic_onboarding_live.py`) | 1 of 1 on `test_ctug_registration_16c8d1728780f23a`; all six phases exited 0 | 0 |
| MT-01/MT-02 real-stack acceptance (`verify_mt01_mt02_live.py`) | 1 of 1 on `test_ctug_registration_95e9b89d5bdf5396`; all six phases exited 0 | 0 |

**Coverage.**
- **Initial assignment.**
  - A Subject created without a code receives one later; the input is trimmed and case preserved.
  - The audit records `None` to the new code.
  - Blank input on a Subject without a code is `no_change`.
- **Immutability.** Changing case, changing the value, `None`, `""` and Unicode-space input are all refused for both
  referenced and unreferenced Subjects, including a code recorded at creation. Other policy cases:
  - A refusal also rejects other fields sent with it; nothing is saved.
  - Resending the same code is accepted, and other permitted fields stay editable.
  - A referenced Subject still refuses definition edits and deletion (`in_use`); an unreferenced one can still be
    deleted.
- **Concurrency (MySQL threads).**
  - Three administrators entering a missing code at once: exactly one is recorded and the others get
    `stale_version`, with one audit row.
  - Concurrent change and removal attempts on a recorded code are refused, and the code never moves.
- **HTTP.** 409 `mis_code_immutable` for change, removal and resend with other fields; initial entry and later title
  edits succeed.
- **Historical integrity.** After finalization, change and removal of a referenced Subject's code are refused. The
  Student's School Year history is byte-identical (MIS codes `010002`, `010001`), and no current class record
  received a frozen code.
- **Historical class codes.** The historical code `H-0001` and UNIQUE(semester, mis_code) are preserved.
- **Required valid codes.** Assignments and Enrollment Verification still require valid codes (`mis_code_missing`
  tests unchanged and passing).
- **Frontend.** The fixed refusal copy, the form's no-resend rule, and the browser flow: a recorded code is disabled
  with its hint and title edits send no `mis_code`; a missing code is entered once, then disabled.
- **Real stack.** CC 103's recorded `010026` is read only in the UI. GE 00's missing code was entered once (`00aB-12`)
  and an API rewrite was refused with 409. The database check confirms both codes.
- **Finance.** A `Deactivated` semester parses and displays; unknown statuses are still refused. The 24 semester fee
  backend tests are unchanged.
- **Authorization.** MT-01 and MT-02 authorization tests are unchanged and passing (Student context only, own
  records, School Admin directory boundaries, administrator accounts hidden).

**Changed expectations** (marked in the tests):
- The two tests that expected Subject MIS-code edits to succeed now expect refusals.
- The mocked browser scenario and the real-stack script now verify the read-only field and initial entry.

**Superseded limitation:** the MT-01 entry below listed later Subject MIS-code edits as able to change historical MIS
codes. That is no longer possible.

## 2 December 2026 — MT-01 Enrollment Verification and MT-02 Account Directory

The starting point was clean `ronald` at `a1edea7` (latest academic migration `academic.0009_subject_units`, confirmed
read-only on `ctug_workspace`). No model, migration or table changed, and nothing was applied to `ctug_workspace`.
Every database-backed check used a disposable `test_ctug_registration_<16 hex>` database, and no SMTP was used.

| Check | Result | Exit |
| --- | --- | --- |
| Read-only aggregate inspection of `ctug_workspace` (`START TRANSACTION READ ONLY`, counts only) | Latest academic migration `0009_subject_units`. 3 directory-eligible accounts: 2 Student, 1 Instructor, 0 holding neither role, so there is no classification blocker. 1 Active semester. | 0 |
| Full Django regression, first run (152 modules) | 2,529 of 2,530 passed on `test_ctug_registration_0bfad8015a38a496` in 1,238.233 s. `apps.academic.test_wf1101_http` `test_exact_onboarding_and_verification_routes` failed: it pins the exact onboarding route surface, and MT-01 adds `my-enrollments/`. The new route was added to the expectation (marked `CHANGED EXPECTATION`), and that module then passed 13 of 13. | 1 |
| Full Django regression, clean rerun | **2,530 of 2,530** passed on `test_ctug_registration_0146a81768748e67` in 958.391 s, across every `apps/*/test_*.py`, `apps/*/tests.py` and `config/test_*.py` module | 0 |
| MT-01 backend (`apps.academic.test_enrollment_history`, new) | 9 of 9 | 0 |
| MT-02 backend (`apps.accounts.test_mt02_account_directory`, new) | 7 of 7 | 0 |
| Model/migration drift (`isolated_check.py --drift`) | None. No migration file changed. | 0 |
| Frontend unit tests (`npm test`) | 305 of 305 | 0 |
| Mocked browser regression (`--test-concurrency=2`, headless Edge), first run | 204 of 206. (1) The new MT-01 scenario read the Step 3 headers before the table rendered; the test now waits for the table. (2) `school-periods-lifecycle-errors` "Closed and Archived" called the non-waiting `isVisible()` before the semester cards loaded. This run overlapped the backend regression. | 1 |
| Mocked browser regression, reruns on an idle machine | 205 of 206: the same lifecycle file failed again, in "Reactivate and Deactivate stay visible", at its first non-waiting `isVisible()` right after `open()`. Both lifecycle tests pass 3 of 3 alone. The two checks now wait for the card button first; the assertions are unchanged (marked "test stabilization"), and the School years panel was not changed. Final rerun: **206 of 206**. | 1, then 0 |
| TypeScript (`tsc -b --pretty false`) | Completed without errors | 0 |
| ESLint (`npm run lint`) | 0 errors and 0 warnings | 0 |
| Production build (`npm run build`) | Built. The main chunk is 550.69 kB (145.07 kB gzip). | 0 |
| Existing real-stack acceptance (`verify_academic_onboarding_live.py`) | 1 of 1 on `test_ctug_registration_39d589853bba4666` in 69.382 s; all six phases exited 0 (headings updated to the new names) | 0 |
| MT-01/MT-02 real-stack acceptance (`verify_mt01_mt02_live.py`, new) | 1 of 1 on `test_ctug_registration_a93e2e985afc4f72` in 45.334 s; all six phases exited 0 | 0 |

**MT-01 coverage.**
- Backend: the history route is classified `enrollment_history`. It is refused (`409 onboarding_required`, state
  `onboarding`) before finalization and after a saved Step 4, and readable while no semester is Active.
- One School Year with both semesters, the second reported as `null` (not enrolled). Three semesters across two
  School Years each keep their own classification, year level and Class Section.
- The instructor recorded at finalization survives a later reassignment of the current class.
- Deactivation keeps the history readable. Reactivation returns `completed`; a repeated finalization returns the
  same participation, with no new participation, clearance or fee obligation.
- An uncleared previous clearance keeps the history hidden. Own records only: a `student_account_id` query is
  refused with 400.
- School Admin, Instructor, the Admin context of a dual account, the switch off and an account Deny are refused.
- The query count is identical for 1 and 3 semesters.
- Frontend: the sidebar label and copy, the strict history parser (only years with records; Verified status; AC-V06
  Units; Deactivated periods accepted), School Year buttons hidden before completion and generated from records,
  default and keyboard selection, the six-column subject tables, and AA contrast at 360–1440 px in three themes.

**MT-02 coverage.**
- Both tables have exact item fields. A Student + Instructor account appears in both. Student + Treasurer and a
  custom role appear in the Roles column.
- Administrator accounts and the reviewer are never listed. A Treasurer-only account is counted
  (`unclassified_count`) and stays reachable by its detail URL.
- Without `category` the original contract is unchanged.
- Class Section states: `enrolled` with its name, `no_section`, `not_enrolled` (a saved Draft is not enrollment) and
  `unavailable` with no Active semester. A new semester never shows the previous section.
- Section search accepts `BSIT - 1A`, `bsit-1a`, `1A` and `BSIT`, plus name and CTU-G ID search; the Instructor table
  has no section search. Status filter and pagination (20 + 6) stay within the category; invalid categories are
  refused (400).
- Constant query count for small and large pages. Student, Instructor, Treasurer and anonymous access are refused,
  the switch off gives 503, and the target's selected role context does not change its category.
- Frontend: exact headers, Class Section texts, the neither-role notice, search, status and table switching, the
  existing detail and Back, and AA contrast at 360–1440 px in three themes.

**Real-stack phases** (`verify_mt01_mt02_live.py`; S.Y. 2025–2026 seeded through the real services; earlier
clearances marked Cleared directly as in the eligibility tests):
1. **School Admin before.** Student and Instructor buttons only, with exact columns. A Student + Treasurer row, an
   "Instructor, Org Moderator" custom role, "Enrolled · no class section" and "Not enrolled" appear, with the
   neither-role notice. `my-enrollments/` returns 403 and `category=admin` returns 400.
2. **Students.**
   - A first-time Student with newcomer evidence sees the four steps and no School Year buttons.
   - The returning Student is routed to Enrollment verification, sees the four steps and no buttons. History
     returns 409, the directory API returns 403, and an identifier query returns 400.
   - The returning Student completes Regular BSIT - 2A through the UI. School Year buttons `S.Y. 2025–2026` and
     `S.Y. 2026–2027` appear, the current year selected; switching shows the earlier Regular 1A and Irregular semesters.
   - Database: participation (Regular, year 2, BSIT - 2A, student-confirmed), clearance with 3 requirements and a
     ₱1,500.00 fee obligation.
3. **School Admin after.** The Student's Class Section is BSIT - 2A, and the search "BSIT - 2A" returns exactly that
   Student.
4. **Deactivated.** The Student sees "No active semester" with the history still available; the directory shows
   "No active semester".
5. **Reactivated.** The Student sees the completed records with no steps, and the participation, clearance and
   obligation counts are unchanged.
6. **Next semester.** The Student sees Step 1 again, no buttons, and history returns 409. The directory shows
   "Not enrolled" for the Second semester.

| Screenshot | Shows |
| --- | --- |
| [Before completion](evidence/2026-12-02-mt01-mt02/real-stack/mt01-01-before-completion.jpg) | Four steps in the existing shell; no School Year buttons |
| [After completion](evidence/2026-12-02-mt01-mt02/real-stack/mt01-02-after-completion.jpg) | School Year buttons; current year's First semester record; Second semester Not enrolled |
| [School Year switched](evidence/2026-12-02-mt01-mt02/real-stack/mt01-03-school-year-switched.jpg) | S.Y. 2025–2026: Regular BSIT - 1A, then Irregular without a Class Section |
| [No active semester](evidence/2026-12-02-mt01-mt02/real-stack/mt01-04-no-active-semester.jpg) | Read-only history while the semester is deactivated |
| [New semester](evidence/2026-12-02-mt01-mt02/real-stack/mt01-05-new-semester.jpg) | Verification required again; history hidden |
| [Student table](evidence/2026-12-02-mt01-mt02/real-stack/mt02-01-student-table.jpg) | Student table, roles, Class Section states, neither-role notice |
| [Instructor table](evidence/2026-12-02-mt01-mt02/real-stack/mt02-02-instructor-table.jpg) | Instructor table with a custom role |
| [Class Section search](evidence/2026-12-02-mt01-mt02/real-stack/mt02-03-class-section-search.jpg) | Class Section after enrollment, found by search |

**Changed expectations** (each marked `CHANGED EXPECTATION` in the tests):
- Semester onboarding copy became Enrollment verification.
- The route surface includes `my-enrollments/`.
- The Account Directory list became two tables; the read-only integration test now answers the Student category.

**Known limitations, not fixed:**
- **Historical MIS codes.** AC-V05 class records keep `mis_code` NULL, and a Subject's MIS code stays editable while
  in use. A later Subject MIS-code edit therefore changes the MIS code shown in enrollment history.
- **Current names.** Instructor and course names come from the current profile and definition.
- **Finance parser.** `semesterFeesApi.ts` still rejects the AC-V04 `Deactivated` status. It is Finance scope and was
  not changed.

### Commands

From the repository root (the guarded `IsolatedMySQLRunner` launcher):

```powershell
& $python .local/final-maintenance/isolated_check.py --drift
& $python .local/final-maintenance/isolated_check.py manage.py test @modules --settings=config.test_settings --noinput -v 2
& $python .local/final-maintenance/isolated_check.py scripts/verify_academic_onboarding_live.py
& $python .local/final-maintenance/isolated_check.py scripts/verify_mt01_mt02_live.py (Join-Path (Get-Location) 'docs/testing/evidence/2026-12-02-mt01-mt02/real-stack')
```

From `frontend`: `npm.cmd test`, `node --test --test-concurrency=2 tests/browser/*-errors.test.mjs`,
`.\node_modules\.bin\tsc.cmd -b --pretty false`, `npm.cmd run lint`, `npm.cmd run build`.

## 2 December 2026 — Academic configuration runtime failure: academic.0008 and academic.0009 applied

**Symptom.** Subjects showed "Academic configuration is unavailable. Academic configuration is not available right
now." `GET /api/v1/academic/config/subjects/` returned 503 (`academic_configuration_unavailable`) because MySQL
raised `OperationalError` 1054, "Unknown column 'academic_subjects.units'".

**Root cause.** `ctug_workspace` was still at `academic.0007` while the code at `d98e273` expects `0008` and `0009`.
The correction was the owner-authorized application of both migrations; the procedure and evidence are in the
[Migration Log](../database/MIGRATION_LOG.md#owner-authorized-local-application-of-academic0008-and-academic0009).

| Check | Result | Exit |
| --- | --- | --- |
| Read-only preflight on `ctug_workspace` | The plan was exactly `0008` then `0009`. The DDL and migration-file hashes matched review, no Subject was ambiguous, and the ledger held 41 entries. | 0 |
| Encrypted backup and independent restoration | 46 tables, row hashes and 41 ledger entries matched on MySQL `46693779-edbb-11f1-993e-36d6d7d82b35` over a named pipe | 0 |
| Rehearsal on the restored copy | Both migrations applied. The 43 tables outside the two migrated tables and the ledger were identical. The 7 Subjects' Units equal `COALESCE(lecture_units, lab_units)`, and the 2 semester rows are unchanged. Integrity had 0 violations; `check` and drift were clean. | 0 |
| Isolated browser smoke (real Vite, Django and Edge on the restored copy) | All six interfaces loaded with every main request at 200 and no unavailable message. 15 of 15 read endpoints returned 200. Units 2.55 was refused, a Subject was created at 2.5, found by MIS code and edited to 1.5, and MySQL stored `1.5`. | 0 |
| Live application on `ctug_workspace` | Matched the rehearsal. The ledger went from 41 to 43, with 0 pending. `showmigrations`, `check` and `makemigrations --check` passed. | 0 |
| Live read check after the launcher restart | 20 of 20 real GET views returned 200 as an existing School Admin, in a READ ONLY MySQL session with no sign-in. Anonymous requests through Vite returned 401, not 503. No unapplied-migration warning and no 5xx appeared in the backend log. | 0 |
| Focused backend regression | 234 of 234 passed on disposable `test_ctug_registration_815052e0b5723668` in 199.578 s: migrations `0005`, `0007`, `0008` and `0009`, schema reconciliation, configuration services and HTTP, onboarding (services, HTTP, concurrency), readiness, instructor access, dashboard boundary, periods, semester lifecycle and HTTP, and `config.test_dev_features` | 0 |
| Model/migration drift (`isolated_check.py --drift`) | None | 0 |

No application code changed. The launcher runs on the migrated `ctug_workspace`; WF-11.01 Human Approval remains pending.

## 2 December 2026 — Academic Configuration AC-V06

The starting point was clean `ronald` at `d4dd6b3dfc548b5ac18f88e76c9c1a17a11a7b8c`. AC-V06 replaces Lecture Units and
Laboratory Units with one optional Units decimal (migration `academic.0009_subject_units`).

| Check | Result | Exit |
| --- | --- | --- |
| Full Django regression (150 modules) | 2,514 of 2,514 passed on the first run, on disposable `test_ctug_registration_09a078309e033f5d`, in 1,237.716 s | 0 |
| Focused modules within that run | 133 passed. Academic configuration 46, including Subject tests 5: one unclassified decimal, partial updates and clearing, refusal instead of rounding. HTTP 9. Migrations 0005 4, 0007 1, 0008 1, **0009 3**. Schema 2. Onboarding 43, HTTP 6, concurrency 8. Readiness 7. Instructor access 3. | 0 |
| Django migration autodetector and Full Schema | Zero model drift. Full Schema section 8 was regenerated: `units decimal(3,1)` replaces both columns, and `academic_subjects_units_exclusive` is gone. | 0 |
| Full frontend unit tests (`npm test`) | 299 of 299 | 0 |
| Full mocked browser regression (`--test-concurrency=2`) | 203 of 203 on the first run | 0 |
| TypeScript (`tsc -b --pretty false`) | Completed without errors | 0 |
| ESLint (`npm run lint`) | 0 errors and 0 warnings | 0 |
| Production build (`npm run build`) | Built. The main chunk is 541.77 kB before gzip, with the existing chunk-size warning. | 0 |
| Real-stack browser and database acceptance | 1 passed of 1 on disposable `test_ctug_registration_05c398f30af287c9` in 72.260 s. All six phases exited 0. | 0 |

**Data-preservation evidence** (`apps.academic.test_academic_migration_0009`, MySQL 8.4.13). Subjects were
inserted at `academic.0008` with the specification's conversion table plus boundary values:

| Lecture Units | Laboratory Units | Units |
| --- | --- | --- |
| 3.0 | NULL | 3.0 |
| NULL | 1.0 | 1.0 |
| 2.5 | NULL | 2.5 |
| NULL | NULL | NULL |
| 0.0 | NULL | 0.0 |
| NULL | 30.0 | 30.0 |
| 0.5 | NULL | 0.5 |
| NULL | 0.0 | 0.0 |

The test also created a participation, clearance and fee obligation by a real onboarding finalization. After
`0009`:
- Every value equals its expected Decimal and its exact text.
- NULL and 0.0 stay distinct.
- Subject IDs, versions, timestamps and every other row of the academic, account, access-control, clearance and
  finance tables are unchanged.
- `lecture_units`, `lab_units` and the exclusivity CHECK are gone, and `units` values of 30.1 and -0.1 are
  refused.
- A Subject with both values refused the migration before any schema change; `0009` was not recorded, no
  `units` column was added and both values were kept. After the correction, the migration succeeded.
- The reverse rehearsal kept every value, in `lecture_units`.

**Real-stack coverage.**
- The Subjects form has one Units input, refusing 3.25, -1 and 30.1 inline and refusing 2.55 or 30.5 through
  the API. The retired fields are refused.
- Subjects were saved with 3, 1, 1.5, 0 and empty Units, and the runner verified 3.0, 1.0, 1.5, 0.0 and NULL in
  MySQL.
- The Units column shows 3.0, 1.5, 0.0 and "—".
- The curriculum, Instructor Subject Assignments, readiness, activation, Regular and Irregular onboarding
  (review total **8.5 units**, one subject without units), instructor class lists, reassignment and
  next-semester phases are unchanged and passed.

| Screenshot | Shows |
| --- | --- |
| [Subject form](evidence/2026-12-02-ac-v06/real-stack/live-ac-v06-subject-form.jpg) | One Units input (0.0–30.0, one decimal place) |
| [Subject table](evidence/2026-12-02-ac-v06/real-stack/live-ac-v06-subject-table.jpg) | One Units column: 3.0, 1.0, 1.5, 0.0 and "—" |
| [Invalid Units](evidence/2026-12-02-ac-v06/real-stack/live-02a-subject-invalid-units.jpg) | Refused inline, never rounded |
| [Onboarding review](evidence/2026-12-02-ac-v06/real-stack/live-07b-regular-review.jpg) | Units per subject and the 8.5-unit total |

**Changed expectations** (marked in the tests):
- The lecture/laboratory exclusivity tests were replaced by single-Units tests.
- `formatUnits` keeps one decimal place: "3.0" stays "3.0".
- The onboarding unit totals are `{total, unknown_count}`.
- The `0007` and `0008` upgrade tests compare rows at their own target migration before moving to the latest.

**Environment incident and restoration (2 Dec 2026).** While removing a temporary verification worktree after
the AC-V03–AC-V05 commits, `git worktree remove` followed a `node_modules` junction and deleted `.bin` and 41
packages of `frontend/node_modules`. A running Vite dev server of the local launcher had a native file locked,
and a first `npm ci` stopped on the same lock. With owner authorization, only the CTU-G Workspace launcher
processes were stopped: Vite PID 28604, the Django runservers and the registration-outbox watchers. The
dependencies were then restored with `npm ci` from the unchanged `package-lock.json`: 169 of 169 required
packages matched their locked versions. `package.json`, `package-lock.json`, source and environment files
were not changed. The earlier AC-V03–AC-V05 results were recorded before the incident. The launcher stays
stopped until `academic.0008` and `0009` are authorized and applied to `ctug_workspace`.

`academic.0009` was not applied to `ctug_workspace` at this point. **Superseded:** `0008` and `0009` were applied
with owner authorization later on 2 December 2026; see the entry above.

## 1 December 2026 — Academic Configuration AC-V03, AC-V04 and AC-V05

The starting point was clean `ronald` at `7af7d28893769b2b59b2e53443da7cf38bbee7fd` (latest applied academic
migration `0007`). Owner decisions taken during implementation:

- AC-V04 introduces a reversible **Deactivated** semester status: Active → Deactivated → Active. Closed and
  Archived stay permanent.
- AC-V05 requires a valid Subject MIS code before a Subject can be assigned.

| Check | Result | Exit |
| --- | --- | --- |
| Full Django regression, first run | 2,510 of 2,511 passed on disposable `test_ctug_registration_fc5d173641b728ce` in 1,384.3 s. `config.test_dev_features` failed: the frontend had dropped `VITE_WORKSPACE_ACADEMIC_OFFERING_WRITES_ENABLED`, which the owner-approved launcher registry still lists. The constant was restored as inert, and a unit test now proves no component reads it. That module then passed 8 of 8. | 1 |
| Full Django regression, clean rerun after the fix | 2,511 of 2,511 passed across every `apps/*/test_*.py`, `apps/*/tests.py` and `config/test_*.py` module on disposable `test_ctug_registration_871292f5ff5bb164` in 2,196.979 s | 0 |
| Focused academic modules within that clean run | 182 passed. Academic configuration 46, including `SubjectAssignmentTests` 9 and three MySQL concurrency races. HTTP 9. Lifecycle 32, including `DeactivationTests` 4, the route test and a reactivation-versus-activation race. Migrations 0005 4, 0007 1, 0008 1. Schema 2. Onboarding 43, HTTP 6, concurrency 8. Readiness 7. Instructor access 3. WF-11 HTTP 13. Catalogue 7. | 0 |
| Django migration autodetector and Full Schema | Zero model drift. Full Schema section 8 was regenerated from disposable MySQL. The only change is the `semesters.status` ENUM value `Deactivated`. | 0 |
| Full frontend unit tests (`npm test`) | 299 of 299 | 0 |
| Full mocked browser regression (`--test-concurrency=2`, headless Edge) | 203 of 203 passed on the first run. No retries were needed. | 0 |
| TypeScript (`tsc -b --pretty false`) | Completed without errors | 0 |
| ESLint (`npm run lint`) | 0 errors and 0 warnings | 0 |
| Production build (`npm run build`) | Built. The main chunk is 543.49 kB before gzip, with the existing chunk-size warning. | 0 |
| Real-stack browser and database acceptance | 1 passed of 1 on disposable `test_ctug_registration_98b92da5c915a237` in 148.751 s. All six phases exited 0: admin, activation, students, instructor, reassign and next semester. | 0 |
| AC-V04 commit `fb03c12` verified alone (separate worktree) | Zero drift. 234 focused backend tests passed on disposable `test_ctug_registration_ed37b807d8957e01` in 386.504 s: lifecycle, periods, HTTP, migrations 0005/0007/0008, schema, configuration, onboarding, readiness, catalogue, fees and dev features. TypeScript 0, ESLint 0, frontend unit 299 of 299. | 0 |

**Real-stack coverage** (actual Django, Vite, headless Edge and disposable MySQL):

1. School year and semester.
2. Course, and six Subjects with MIS codes (leading zeros kept).
3. Class Sections 1A–1C with Advisers.
4. Curriculum.
5. Direct subject assignment through the UI, with subject search by MIS code, subject code and title.
   - Instructor A was assigned all five 1A subjects, and Instructor B all five 1B subjects and four 1C subjects.
   - Offering IDs were refused (400).
   - A non-curriculum subject was refused with `not_in_curriculum`, and an already assigned subject with
     `already_assigned`. Neither left a record behind.
   - The removed offering routes answer 404 or 405.
6. The assignment table showed its column order, a separate Title / Description column, and MIS search across
   three class sections.
7. Academic Readiness showed 2 ready, 1 incomplete (`NSTP 1` not yet assigned) and 48 not configured across
   two pages.
8. Fee approval and activation.
9. Persistent Reactivate and Deactivate actions.
   - Active: Deactivate enabled.
   - Draft: both disabled.
   - The UI deactivated and then reactivated the semester. The database shows the activate, deactivate and
     reactivate audit rows, and the semester is Active again.
10. Regular and Irregular onboarding. The Irregular Student chose the same MIS code in different class sections
    by section and instructor, and the run included an injected finalization failure with rollback.
11. Participation, clearance and fee-obligation records were verified, as was a Regular Student blocked by
    the incomplete 1C class section.
12. Instructor class lists, the reassignment guard and reassignment after signing, and the next semester's
    previous-clearance check.

The runner asserts that every class record has `mis_code = NULL`: the code shown is the Subject's.

**Actual application screenshots** (synthetic accounts and records):

| Revision | Screenshots |
| --- | --- |
| AC-V03 | [Academic Configuration tabs without Subject offerings](evidence/2026-12-01-ac-v03-v05/real-stack/live-ac-v03-academic-configuration-tabs.jpg) |
| AC-V04 | [Active semester: Reactivate disabled, Deactivate enabled; Draft: both disabled with reasons](evidence/2026-12-01-ac-v03-v05/real-stack/live-ac-v04-active-semester-actions.jpg) · [Deactivated semester: Reactivate enabled, Deactivate disabled](evidence/2026-12-01-ac-v03-v05/real-stack/live-ac-v04-deactivated-semester-actions.jpg) |
| AC-V05 form | [Instructor, School Year, Semester, Class Section and Subjects](evidence/2026-12-01-ac-v03-v05/real-stack/live-ac-v05-assignment-form.jpg) · [Selected subjects with Remove](evidence/2026-12-01-ac-v03-v05/real-stack/live-ac-v05-assignment-form-selected-subjects.jpg) |
| AC-V05 table | [Instructor, MIS Code, Subject Code, Title / Description, Class Section, Actions](evidence/2026-12-01-ac-v03-v05/real-stack/live-ac-v05-assignment-table.jpg) · [MIS code search across three class sections](evidence/2026-12-01-ac-v03-v05/real-stack/live-ac-v05-assignment-table-mis-search.jpg) |
| Integrations | [Irregular onboarding distinguishes class sections and instructors](evidence/2026-12-01-ac-v03-v05/real-stack/live-08a-irregular-step-3.jpg) · [Instructor class list](evidence/2026-12-01-ac-v03-v05/real-stack/live-10-instructor-class-list.jpg) |

**Changed expectations** (each marked `CHANGED EXPECTATION` where it lives in a test):

- The tabs are now five: Subject offerings was removed and Instructor assignments renamed.
- A class's MIS code follows its Subject. A missing class code now comes from a Subject without one.
- Readiness and onboarding wording refers to subjects not yet assigned to an instructor.
- The obsolete offering write switch is inert.
- Tests of the removed offering generation, individual creation, MIS-code editing and cancellation were
  replaced by Instructor Subject Assignment tests.
- Fixtures that need classes now create them through `teaching.assign_subjects`, or through the documented
  `add_class` record helper for prerequisite-only suites.

### Commands

From the repository root, the Django runs used `.local/final-maintenance/isolated_check.py`, which runs the
guarded `IsolatedMySQLRunner` preflight:

```powershell
& $python $launcher --drift
& $python $launcher manage.py test @modules --settings=config.test_settings --noinput -v 2
& $python $launcher scripts/verify_academic_onboarding_live.py (Join-Path (Get-Location) '.local/ac-v03-v05/real-stack')
```

From `frontend`:

```powershell
npm.cmd test
node --test --test-concurrency=2 tests/browser/*-errors.test.mjs
.\node_modules\.bin\tsc.cmd -b --pretty false
npm.cmd run lint
npm.cmd run build
```

Commits on `ronald` (local, not pushed): `fb03c12` AC-V04 and `5fd4117` AC-V03/AC-V05. The final tree of `5fd4117` is the
tree verified by the full regression above. `academic.0008` was not applied to `ctug_workspace` at this point
(applied with owner authorization on 2 December 2026, together with `0009`).

## 1 December 2026 — Academic Configuration AC-V01 and AC-V02

The starting point was clean `ronald` at `5ef87e2acd44e05908eff6d9891217a20e6c7607`.

| Check | Result | Exit |
| --- | --- | --- |
| Django Academic Configuration, HTTP, HDAC fixtures, migrations and schema | 77 passed of 77 on disposable MySQL 8.4.13 | 0 |
| Full Django regression | 2,505 passed of 2,505 across 148 modules in 1,162.755 seconds on disposable MySQL | 0 |
| Django migration autodetector and generated Full Schema | Zero model drift. The committed DBML section 8 matches the schema exported from disposable MySQL. | 0 |
| Academic Configuration Node unit tests | 15 passed of 15 | 0 |
| Full frontend unit tests | 298 passed of 298 | 0 |
| Full mocked browser regression | 200 passed of 201, including all 13 Academic Configuration scenarios. The current-period header check timed out. | 1 |
| Isolated Academic Readiness browser retry | 4 passed of 4, including the current-period header check. Every distinct mocked browser case passed across the full run and retry. | 0 |
| TypeScript | `tsc -b --pretty false` completed successfully | 0 |
| ESLint | 0 errors and 0 warnings | 0 |
| Production build | Vite built the application. The main JavaScript chunk was 564.65 kB before gzip. An earlier successful build emitted the chunk-size warning. | 0 |
| Real-stack browser and database acceptance | 1 passed of 1 in 122.488 seconds. All six browser phases exited 0. | 0 |

The Django suites used `config.test_settings` with `IsolatedMySQLRunner`. The loopback launcher
checked the randomized target before schema creation and proved no database was selected during
that preflight. The populated upgrade test compared the `0006` rows before and after `0007`,
including existing enrollment, clearance, fee and audit data. MySQL and Django both verified the
new adviser relationship. Subject units, Class Section uniqueness and the offering MIS code key
were exercised against the database. `0007` awaits authorization for `ctug_workspace`.

The live test used the application UI and real HTTP endpoints for Subject MIS code creation,
search and edit, as well as Class Section Adviser selection, replacement and clearing. It checked
the resulting rows, then exercised curriculum, offerings, readiness, semester activation, Regular
and Irregular onboarding, instructor class lists, automatic clearance and fee creation, and the
following semester's previous-clearance check. The synthetic browser phases shared the disposable
database and used separate test cache windows. The test asserted rollback after an injected fee
creation failure.

An earlier mocked run passed 199 of 201 and exited 1. The enrollment-verification fixture now
includes the nullable Subject MIS code from the API, and the rejection-dialog layout check passed
on the next full run. The later serial attempt stopped during the session pause before producing
a full summary. Mocked browser runs used synthetic API responses.

**Actual application screenshots** from headless Edge, Vite, Django and disposable MySQL. All
accounts and records shown are synthetic.

| Interface | Create | Edit | List |
| --- | --- | --- | --- |
| Subjects | [Subject form](evidence/2026-12-01-ac-v01-v02/real-stack/live-ac-v01-subject-form.jpg) | [Subject edit](evidence/2026-12-01-ac-v01-v02/real-stack/live-ac-v01-subject-edit.jpg) | [Subject table filtered by MIS code](evidence/2026-12-01-ac-v01-v02/real-stack/live-ac-v01-subject-table.jpg) |
| Class sections | [Class section form](evidence/2026-12-01-ac-v01-v02/real-stack/live-ac-v02-class-section-form.jpg) | [Class section edit](evidence/2026-12-01-ac-v01-v02/real-stack/live-ac-v02-class-section-edit.jpg) | [Class section table](evidence/2026-12-01-ac-v01-v02/real-stack/live-ac-v02-class-section-table.jpg) |

### Commands

From the repository root, the Django runs used the existing `.local/final-maintenance/isolated_check.py`
launcher. `CTUG_SCHEMA_DBML_OUT` was set to a scratch file for the focused run to regenerate the Full Schema.

```powershell
$python = '.\backend\.venv\Scripts\python.exe'
$launcher = '.local/final-maintenance/isolated_check.py'
& $python $launcher --drift
$focused = @(
    'apps.academic.test_academic_configuration',
    'apps.academic.test_academic_configuration_http',
    'apps.academic.test_academic_migration_0005',
    'apps.academic.test_academic_migration_0007',
    'apps.academic.test_schema_reconciliation',
    'apps.access_control.test_academic_phase1_provisioning',
    'apps.access_control.test_academic_phase2_provisioning',
    'apps.access_control.test_academic_v2_3_provisioning'
)
& $python $launcher manage.py test @focused --settings=config.test_settings --noinput -v 2
$backendRoot = (Resolve-Path -LiteralPath 'backend').Path
$modules = @(Get-ChildItem -Path 'backend/apps/*/test_*.py','backend/apps/*/tests.py','backend/config/test_*.py' -File |
    Sort-Object FullName | ForEach-Object { ($_.FullName.Substring($backendRoot.Length + 1) -replace '\.py$','') -replace '[\\/]','.' })
& $python $launcher manage.py test @modules --settings=config.test_settings --noinput -v 2
$evidence = Join-Path (Get-Location) '.local/ac-v01-v02/real-stack'
& $python $launcher scripts/verify_academic_onboarding_live.py $evidence
```

From `frontend`.

```powershell
node --test tests/academic-configuration.test.mjs
npm.cmd test
node --test --test-concurrency=2 tests/browser/*-errors.test.mjs
node --test tests/browser/academic-readiness-errors.test.mjs
.\node_modules\.bin\tsc.cmd -b --pretty false
npm.cmd run build
npm.cmd run lint
```

### Changed files

- Backend application under `backend/apps/academic/` includes `configuration.py`, `configuration_api.py`, `models.py`, `teaching.py`, `urls.py` and `migrations/0007_subject_mis_code_section_adviser.py`.
- Frontend application under `frontend/src/features/` includes `academic/AcademicSettingsPanel.tsx`, `academic/academicConfigurationApi.ts`, `academic/config/DefinitionTabs.tsx`, `academic/config/configHelpers.ts`, `academic/config/configUi.tsx` and `dashboard/navigation.ts`.
- Django verification under `backend/apps/academic/` includes `test_academic_configuration.py`, `test_academic_configuration_http.py`, `test_academic_migration_0005.py`, `test_academic_migration_0007.py` and `test_schema_reconciliation.py`. The live runner is `backend/scripts/verify_academic_onboarding_live.py`.
- Frontend verification includes `frontend/tests/academic-configuration.test.mjs` and the browser suites `academic-settings-errors.test.mjs`, `academic-onboarding-live.mjs` and `student-onboarding-errors.test.mjs`.
- Documentation includes the Workflow Catalogue, Full Schema, Migration Log, SRS, Academic Configuration traceability, component reference and this test record. The six linked app screenshots are under `docs/testing/evidence/2026-12-01-ac-v01-v02/real-stack/`.

## 30 November 2026 — maintenance tasks 2–6

The starting point was clean `ronald` at `00e877f`, five commits ahead of `origin/ronald`. The frontend-only
maintenance commit is `46a74b6fba6674454f6b73fe27cdb0044e4fab22`.

| Task | Reproduced finding | Correction and regression coverage |
| --- | --- | --- |
| 2 | `dashboard-navigation.test.mjs:36` failed on `appointment-evidence: access_control.appointments.record`. Its inventory assumed every item used a catalogue permission, but D-112 stages Appointment evidence with two codes defined in the D-110/D-112 policy. | The test checks those two exact codes only for Appointment evidence. It still checks every other permission against the catalogue and checks the planned state, default role restrictions and exact grants. The application registry and catalogues are unchanged. |
| 3 | `RoleContextSwitcher.tsx:16:19` and `:19:16` raised `react-hooks/set-state-in-effect` when synchronizing selection to the confirmed role and resetting it after a refusal. | Selection is derived from the request in flight and the confirmed role. The browser test holds a request open, refuses it, and verifies one POST and restoration of the confirmed role. |
| 3 | `RolePermissionsPanel.tsx:52:5` raised `react-hooks/set-state-in-effect` because the directory effect synchronously reset loading and cleared the old role's state. | The initial role response and role-selection event now start loading and clear stale state. The browser test verifies the old directory disappears until the requested role's response arrives. |
| 4 | `configuration.py` applied NFKC while `configHelpers.ts` trimmed whitespace. A full-width identifier could reach the API and be converted before validation. Browser input length enforcement could also truncate a pasted code before validation. | `configuration.py` and `misCode.ts` trim Unicode White_Space from the edges and validate the remaining ASCII identifier. All offering writes use the same rule. Search preserves the fragment and uses MySQL substring comparison. Legacy values remain readable, and missing or invalid codes block new onboarding. |
| 5 | `readiness.py` sliced the assessed sections at 300 and computed totals from that slice. The frontend parser also capped the table at 300. | The API and `OfferingTools.tsx` page through the full assessment, 50 rows at a time. Counts cover all active section definitions of active courses. Tests cover 0, 4, 300, 301 and 520 sections, every page in order, actionable reasons, access refusal, the activation boundary and the separate Student guard. The 520-section case checks a maximum of 50 queries and at most one query more than the four-section case with the same configured offerings. |
| 6 | Migration `academic.0006`, `SubjectOffering` and Full Schema already use the same semester-scoped unique index. A duplicate caught only at the database boundary previously returned a generic configuration conflict. | The service maps a violation of the MIS index to `mis_code_exists`. Tests exercise individual, bulk and edit conflicts, concurrent MySQL inserts, reuse in another semester or school year, and exact representation in storage. The fresh and upgrade suites cover the existing migrations. |

MySQL 8.4.13 reported `utf8mb4`, `utf8mb4_unicode_ci`, `varchar(20)` and nullable for `academic_subject_offerings.mis_code`.
Its unique index `academic_offerings_semester_mis_unique` has the full `semester_id` and `mis_code` columns in that order.
Case, accent, full-width and trailing ASCII space variants compared equal in the tested pairs. A leading space, leading zero,
hyphen position and the tested Unicode hyphen could distinguish raw database values. New application input accepts only ASCII
letters, digits and internal hyphens. A code starts and ends with a letter or digit and has 1 to 20 characters after trimming.

The format and semester scope are Workspace rules. Institutional requirements remain unconfirmed after reviewing the project's
academic references and CTU's public Registrar and enrollment materials. The owner needs authoritative confirmation of allowed
characters and maximum length, whether case and leading zeros distinguish codes, and the scope for uniqueness and reuse across
terms and school years. [CTU Ginatilan Registrar](https://www.ctu.edu.ph/ginatilan/student-life/registrar/) · [CTU Citizen’s Charter](https://www.ctu.edu.ph/wp-content/uploads/2025/04/CEBU-TECHNOLOGICAL-UNIVERSITY-CITIZENS-CHARTER-1ST-EDITION-2025.pdf)

| Executed check | Results |
| --- | --- |
| Baseline `node --test tests/dashboard-navigation.test.mjs` | 13 run, 12 passed, 1 failed, 0 errors or skips, exit 1. After the correction, 14 passed and exit 0. |
| Baseline and final `npm.cmd run lint` | Baseline exit 1 with 3 errors and 0 warnings. Final exit 0 with 0 errors and 0 warnings. |
| Final `npm.cmd test` | 297 run, 297 passed, 0 failed, 0 cancelled, 0 skipped, exit 0. |
| `.\node_modules\.bin\tsc.cmd -b` and `npm.cmd run build` | Type-check and Vite production build each exited 0. |
| `node --test --test-concurrency=3 tests/browser/*-errors.test.mjs` | Headless Edge with mocked APIs, 200 run, 200 passed, 0 failed, 0 cancelled, 0 skipped, exit 0. |
| Focused Django run listed below | Disposable `test_ctug_registration_bba1bb55a598ee1b`, 91 run, 90 passed, 0 failed, 1 errored, 0 skipped, exit 1. The schema assertion's test module lacked an import for Django settings. The corrected assertion passed in the full run. |
| Focused schema and concurrency rerun listed below | Disposable `test_ctug_registration_aa272d84aa5a1050`, 14 run, 14 passed, 0 failed, 0 errors, 0 skipped, exit 0. Includes the corrected schema test, independent concurrent inserts, atomic bulk conflicts, and the existing onboarding and instructor concurrency checks. |
| Full backend regression, 146 explicit Django modules | Disposable `test_ctug_registration_60b390544aae82c0`, 2,493 run, 2,493 passed, 0 failed, 0 errors, 0 skipped, exit 0. Runtime 1,248.229 seconds. Includes the existing `academic.0004` → `0005`/`0006` upgrade, fresh-schema comparisons, and HDAC, CSRF, audit and transaction regression tests. |
| Read-only MySQL collation probe using `CONVERT(... USING utf8mb4) COLLATE utf8mb4_unicode_ci` with equality and substring comparisons | Verified the synthetic comparison pairs above on MySQL 8.4.13, exit 0. No database was selected and the preflight name `test_ctug_registration_680fe9ff83cc6491` was unused. |
| Django migration autodetector, comparing the migration graph state with the application model state | No drift, exit 0. The read-only preflight for this command reserved `test_ctug_registration_f298767fe1e8709e` and did not create it. |
| `scripts/verify_academic_onboarding_live.py` with optional screenshot output under `.local/final-maintenance/real-stack` | Disposable `test_ctug_registration_651ff74617e5a731`, 1 run, 1 passed, 0 failed, 0 errors, 0 skipped, exit 0. Admin, Students, Instructor, reassignment and next-semester phases each exited 0 in real Django, Vite and headless Edge, with 28 local screenshots. The readiness pages both reported 2 Ready, 1 Incomplete and 48 Not configured out of 51 assessed. Regular and Irregular participation, clearance and fee records were verified, including rollback of an injected finalization failure, exact mixed-case and zero-padded codes, and instructor reassignment safeguards. |

Commands ran from `frontend` or `backend` as applicable. For every MySQL run, a process-local launcher cleared the normal and LAN
role-context acknowledgments, selected `config.test_settings`, checked for the existing `IsolatedMySQLRunner` and validated the
random database name on the configured local MySQL connection before database creation. The preflight queried MySQL without a
selected database. The guarded runner created and removed each test database, and the real-stack script verified the identity
in its test and browser probe. `ctug_workspace` was untouched. No migration file or schema change was required. The pinned
catalogues, production feature defaults and the four account-test corrections at `00e877f` were preserved.

The full regression command used 146 explicit Django modules. From `backend`, the process-local preflight launcher was
invoked with the following arguments.

```powershell
$modules = @(rg --files apps config -g 'test*.py' | Sort-Object | ForEach-Object { ($_ -replace '\.py$','') -replace '[\\/]', '.' })
.\.venv\Scripts\python.exe ..\.local\final-maintenance\isolated_check.py manage.py test @modules --settings=config.test_settings --noinput -v 2
```

The expanded focused backend command used these labels with `manage.py test --settings=config.test_settings --noinput -v 2`.

```text
apps.academic.test_academic_configuration.OfferingTests
apps.academic.test_academic_configuration.ConfigurationConcurrencyTests
apps.academic.test_academic_readiness
apps.academic.test_student_onboarding
apps.academic.test_student_onboarding_concurrency
apps.academic.test_student_onboarding_http
apps.academic.test_academic_configuration_http
apps.academic.test_academic_migration_0005
apps.academic.test_schema_reconciliation
```

The focused rerun used the same test flags with the following labels.

```text
apps.academic.test_academic_configuration.OfferingTests.test_mysql_mis_column_and_unique_index_define_identity
apps.academic.test_academic_configuration.ConfigurationConcurrencyTests
apps.academic.test_student_onboarding_concurrency
```

## 30 November 2026 — four stale account tests corrected (test-only)

The four `apps.accounts` failures reported since 24 November (and reproduced at `466da16`) were stale test
expectations, not product defects. Only the three test files changed; no application, API or permission code.

| Test | Cause | Correction |
| --- | --- | --- |
| `test_wf0201_pending_list` `test_authorized_admin_lists_with_exact_envelope_and_no_store`, `test_response_never_contains_email_secrets_or_reviewer_data`; `test_wf0202_applicant_detail` `test_no_secrets_reviewer_or_session_data_in_the_body` | Commit `bac9967` (owner-amended D-32) deliberately added the applicant's `email` on file to each pending-list item; these tests still expected it never to appear | Exact item keys now include `email`; each applicant's own address is checked (null when none is recorded); envelope, values and `no-store` assertions kept; verification-evidence address, password hash, reset/OTP token, rejection reason, session/CSRF and reviewer data still refused |
| `test_registration_review_p3c_authenticated_boundary` `test_valid_admin_approval_is_atomic_and_audited_in_test_database` | Since WF-02.03 an approval needs the durable outbox (`approval_notification_ready`); the class disables it, so approval answered 503 `review_unavailable` | Only this test enables the outbox with a fresh random test key; it also checks that exactly one `registration.approved` notice is queued Pending with an encrypted recipient. The class keeps the outbox off for its refusal tests |

| Check | Result |
| --- | --- |
| The three modules | 63/63 OK |
| Full backend regression | 146 explicit modules on disposable `test_ctug_registration_688f50b3ba30dfe6`: 2488 run, 2488 passed, 0 failed, 0 errors, 0 skipped; exit 0. Academic 220, access_control 1488, accounts 700, finance 24, config 56 |

## 30 November 2026 — post-implementation corrections AC-R01–AC-R06

Branch `ronald` after `3a77a45`; correction commit `93e7e63` (local, not pushed). Requirement-level
traceability: `docs/traceability/AC-R01-R06_Correction_Traceability_2026-11-30.md`. Screenshots:
`docs/testing/evidence/2026-11-30-academic-corrections/` (`real-stack/`, `mocked-ui/`).

| Check | Result |
| --- | --- |
| Focused academic suites (configuration, configuration HTTP, readiness, instructor access, onboarding finalization, onboarding concurrency) | 77/77 after the fixes (first pass 137 run: 5 failures, 2 errors, all test-fixture or allowlist issues fixed and re-run) |
| Full backend regression | `manage.py test <146 explicit modules> --settings=config.test_settings --noinput -v 2`, LAN variables blank. Disposable `test_ctug_registration_98fa6b3e33c3e275`. 2488 run in 1763.3 s: 2484 passed, 4 failed, 0 errors, 0 skipped; exit 1. By app: academic 220/220, access_control 1488/1488, accounts 696/700, finance 24/24, config 56/56 |
| Pre-existing failures | The same 4 stale `apps.accounts` tests as before (`test_wf0201_pending_list` ×2, `test_wf0202_applicant_detail` ×1, `test_registration_review_p3c_authenticated_boundary` ×1), reproduced at `466da16`. No account-module change was made |
| Real-stack acceptance | `backend/scripts/verify_academic_onboarding_live.py docs/testing/evidence/2026-11-30-academic-corrections/real-stack`: real Django live server + real Vite + headless Edge + disposable `test_ctug_registration_5f7be201659bf27b`; phases admin, students, instructor, reassign, next-semester with database checks between them; 1 test OK, exit 0, 27 screenshots |
| Migration drift / schema | Autodetector: no changes; `test_academic_migration_0005` 4/4 and `test_schema_reconciliation` 2/2 within the full run; no migration added |
| Frontend unit | `npm test`: 295 run, 294 passed, 1 failed (pre-existing `dashboard-navigation` permission registry) |
| Frontend browser (mocked API) | `node --test --test-concurrency=3 tests/browser/*-errors.test.mjs`: 197/197, exit 0. The default `npm run test:registration-ui` (all files at once) gave 196/197 and, in a run overlapping the backend regression, 195/197: each failure was the first page load of a file timing out under load (`dashboard-shell`, `account-management-readonly`, `academic-settings`); each file passes alone |
| Type-check, build, lint | `tsc -b` exit 0; `vite build` passes; `eslint .` 3 pre-existing errors in `RoleContextSwitcher.tsx` (2) and `RolePermissionsPanel.tsx` (1) |
| Real data | `ctug_workspace` read only: `academic_legacy_preflight` (`schema: pre_0005`, no blocking conflict, `curriculum_plans_missing_a_semester`: curriculum 1 / year 1) and `information_schema` (`utf8mb4_unicode_ci`). Not migrated |

## 30 November 2026 — Academic Configuration revision and automatic semester onboarding

Branch `ronald`, implementation commit `53a9a65` on top of `466da16` (local, not pushed); the tests
below ran on that commit's code (only documentation changed after the runs). Requirement-level traceability:
`docs/traceability/WF11_WF0505_Revision_Traceability_2026-11-30.md`.

| Check | Result |
| --- | --- |
| Full backend regression | `manage.py test <145 explicit modules: apps/*/test_*.py, apps/*/tests.py, config/test_*.py> --settings=config.test_settings --noinput -v 2` with `CTUG_ROLE_CONTEXT_LAN_DEV_ACK`/`_IPS` blank. Disposable MySQL 8.4 `test_ctug_registration_4c86cfb9907cfa67` (created and destroyed by `IsolatedMySQLRunner`). 2476 run in 2074.6 s: 2472 passed, 4 failed, 0 errors, 0 skipped; exit 1. By app: academic 208/208, access_control 1488/1488, accounts 696/700, finance 24/24, config 56/56 |
| Pre-existing failures | The 4 failures are `apps.accounts.test_wf0201_pending_list` (`test_authorized_admin_lists_with_exact_envelope_and_no_store`, `test_response_never_contains_email_secrets_or_reviewer_data`), `test_wf0202_applicant_detail` (`test_no_secrets_reviewer_or_session_data_in_the_body`) and `test_registration_review_p3c_authenticated_boundary` (`test_valid_admin_approval_is_atomic_and_audited_in_test_database`). Reproduced identically at baseline `466da16` in a detached worktree (same 3 modules: 63 run, same 4 failures; disposable `test_ctug_registration_87c9f0e1eaa90e5a`). Outside this change; no test was removed or weakened |
| Revision modules | Configuration 37, configuration HTTP 6, onboarding 41, onboarding HTTP 6 (incl. integrated end-to-end), onboarding concurrency 7, dashboard boundary 12, migration 0005 upgrade/refusal 4, instructor access 3, schema reconciliation 2, WF-11.01 catalogue/HTTP/lifecycle/periods/residual 90, finance semester fees 24: all passed |
| Migration drift | Autodetector against the migration graph: no changes |
| Frontend unit | `npm test`: 291 run, 290 passed, 1 failed (`dashboard-navigation` "every permission code in the registry exists in the implemented catalogue"); identical failure at `466da16` (286 run, 285 passed) |
| Frontend browser (mocked API, headless Edge) | `npm run test:registration-ui`: 194/194, exit 0. Includes the six Academic configuration interfaces and the four-step onboarding at 360/768/1024/1440 px in three themes with AA contrast probes |
| Type-check, build, lint | `tsc -b` exit 0; `vite build` passes; `eslint .` 3 errors, all pre-existing in `RoleContextSwitcher.tsx` (2) and `RolePermissionsPanel.tsx` (1), files not touched |
| Not run | Real-stack browser end-to-end (real Django + Vite + disposable MySQL); live SMTP (not relevant) |
| Real data | `ctug_workspace` only read through `academic_legacy_preflight` (READ ONLY transaction, rolled back): `schema: pre_0005`, no blocking conflict. academic.0005/0006 **not applied** |

## 25 November 2026 — email verification and assisted recovery for existing accounts

| Check | Result |
| --- | --- |
| `test_assisted_recovery` (disposable MySQL, locmem) | 14/14. Covers: full path (operator start → code to the current address, audit with no snapshot, operator never sees the code → wrong code refused → correct code records proof only → D-21 eligible → password set with the existing ticket → replay refused → password-changed notice queued); Admin and Technical Super Admin refused at the boundary with nothing sent; own account; permission, attestation, unauthenticated and gate checks; unprovisioned permission fails closed; already verified and inactive; byte-identical public failures; throttle; codes never cross between signed-in and assisted steps; email change invalidates; expired code refused and never mailed; lockout and resend wait; a second operator's resend replaces the code; a target that becomes privileged before redemption is refused |
| `test_security_mail` | 17/17 (adds: pending-code status, expired and locked states) |
| Email suites (security mail, reset, assisted, design) | 65/65 |
| Browser (mocked API) | `password-reset-errors` + `instructor-registration-errors` 29/29, including 2 new assisted-recovery tests; account directory, account management, dashboard shell, registration 45/45 |
| Real-UI end-to-end | 24/24 against real Django + worker + Vite on a disposable synthetic replica with file-only mail. Covers: phone-width My profile verification; honest copy; focus and countdown; refresh keeps the pending state; a simulated first SMTP failure is retried and delivered by the separate worker process; wrong and correct codes; Forgot Password passes D-21; ticket replay refused; old password fails and new password works; operator assisted recovery with attestation, queued notice and resend wait; privileged account hidden from the directory and refused by the API (409 `privileged_account`); holder redeems the code on Forgot Password, sets a password, signs in Verified |
| Frontend | type-check and build pass; eslint clean on changed files (3 errors remain in 2 untouched files); unit 243/244 (existing `access_control.appointments.record` inventory failure) |
| Live SMTP | Not run (no approval for live email in this step) |
| Real data | `ctug_workspace` untouched; migration 0008 not applied; applicant #11 notification `Pending` |

## 24 November 2026 — durable security mail, email verification, diagnostics

| Check | Result |
| --- | --- |
| `test_security_mail` (disposable MySQL, locmem) | 16/16. Covers: code sealed at rest and absent from logs; Message-ID recorded; temporary failure → Retry → recovery; pending row survives a restart; superseded and expired codes never sent; dead-letter after 5 attempts with erasure; permanent 550 → Dead; live lease blocks a second worker and a stale lease cannot finish; ineligible request neutral with no row. Verification: unauthenticated 401; proof recorded only after the correct code, with no other account field changed; reset eligibility after verification; audit row without snapshot; lockout; resend wait and superseded code; cross-account code and email change rejected; queued code superseded once verified. Watch worker: a missing security table warns once and decision delivery continues |
| Email suites (security mail, reset, Student/Instructor OTP, outbox worker, local delivery, design, registry) | 128/128; `test_password_reset` 26/26 with its delivery tests rewritten for the durable outbox |
| Accounts suite + `config.test_dev_features` | 649/653. 4 pre-existing stale tests, outside this change: 3 assert the pending list has no `email` field (changed by `bac9967`); 1 p3c test disables the outbox, which approval has required since WF-02.03 |
| Frontend | eslint clean on changed files; `npm run build` passes |
| Live SMTP | Not run (requires owner authorization) |
| Real data | `ctug_workspace` untouched; migration 0007 not applied; applicant #11 notification `Pending` |

## 24 November 2026 — branded HTML email design

| Check | Result |
| --- | --- |
| Design tests (`test_email_design`) | 8/8: OTP as one unbroken selectable run (38 px), never in href/src or preheader, expiry shown; plain-text wording kept (test regexes unchanged); recovery emails have no links; escaping of name/reason/URL; no scripts, fonts or remote resources, viewport meta + 600 px card + media query; approval/rejection content and links; MIME `alternative(text/plain, related(text/html, image/png cid=<ctug-logo> inline))`; plain messages stay single-part |
| Regression (disposable MySQL) | 255/255 across student/instructor OTP, password reset, outbox worker, decision notifications, WF-02.04 rejection/outbox erasure/release settings, WF-02.03 approval, reapplication, local delivery, bulk, audit corrections, public API errors |
| Rendering | Headless Edge, 6 templates at 680 px and 375 px: all fit, no horizontal overflow |
| Live SMTP | 6 `[Design preview]` messages (Student OTP, Instructor OTP, reset OTP, approved, rejected, password changed) ACCEPTED by Gmail SMTP for `juls16125+design-*` aliases only; no database records used |
| Real data | Applicant #11 notification `Pending`, 0 attempts |

## 24 November 2026 — local email delivery (live Gmail SMTP)

| Check | Result |
| --- | --- |
| SMTP settings (`-Local` + opt-in) | `smtp.gmail.com:587`, TLS on, username/App Password present; password recovery enabled; outbox + v2 template on; worker gates pass; decision link `http://localhost:5173/`. Without opt-in: locmem, reset off (unchanged) |
| Registration OTP | Student and Instructor: HTTP 202, Gmail SMTP accepted 1 message each; no Account before verification |
| Password recovery OTP | Neutral 202; Gmail SMTP accepted 1 message, sent on the background thread by design; unknown address: same 202 and no message |
| Decisions to notifications | Approve, reject (registration deleted), bulk approve 2 and bulk reject 2 (Technical Super Admin context): 6 separate outbox rows (3 approved, 3 rejected) |
| Outbox worker (real `--watch 5` process) | `delivered=6, retry=0, dead=0`; every row `Delivered` after 1 attempt; encrypted recipients erased; pre-existing queued row left `Pending`/0 attempts ("1 earlier queued notification(s) are left for a manual --deliver") |
| Safety | Every message checked to be addressed to the approved inbox (+aliases) before sending; no codes, bodies or credentials printed; anonymous decision refused; replica dropped |
| Automated (disposable MySQL, locmem) | 99/99 across `test_local_email_delivery` (watermark, held-back rows, watch fail-closed, dev-link rules), outbox worker, notifications, bulk, password reset and instructor OTP; 28/28 re-run after final edits; registry/gate contracts OK |
| Real data | `ctug_workspace` fingerprint unchanged; applicant #11 rejection notification `Pending`, 0 attempts |
| Inbox arrival | Not observable by the assistant; for the owner to confirm in the approved inbox (9 messages expected) |

## 24 November 2026 — Applicant Reviews automatic filtering

| Check | Result |
| --- | --- |
| Real browser (headless Edge, real frontend + real loopback decision profile, disposable replica, 28 pending incl. three "Janrey" across role/proof) | 19/19: no Apply button; typing "Janrey" (6 keys) sent 1 request `?page=1&status=Pending&q=Janrey`; role, email proof (verified and no-proof) and sort applied immediately; combined `q=Janrey&role=Student&sort=-submitted` ordered newest first; ID prefix search; clearing search restores 20 Students newest first; no-match empty state; Clear filters; page 2 keeps filters; filter change returns to page 1 and clears selection; Approve All on a filtered view approved exactly the 2 rows shown with filters kept; Technical Super Admin context filtering and controls. Replica dropped |
| Mocked browser | `pending-applications-errors` + `applicant-approval-errors`: 26/26 (debounced single request, immediate dropdowns, combined query, Enter, cleared search, invalid text without request, empty states, page reset, keyboard, responsive/AA) |
| Unit / lint / build | 47/47; ESLint on changed files clean; build passed |
| Real data | `ctug_workspace` fingerprint identical to baseline |

## 24 November 2026 — Applicant Reviews selection and decision controls

| Check | Result |
| --- | --- |
| Runtime cause | Owner's session was LAN mode (`config.settings`): list response advertises no actions; decision routes unmounted (by design). `-Local` profile readiness unchanged and correct |
| Real browser (headless Edge, real frontend, real `review_decision_local_settings`, disposable replica of `ctug_workspace` schema, 15 test accounts, 10 pending) | 16/16: header order `[select]` CTU-G ID, Name, Requested role, Submitted, Email proof, Status, Actions; toolbar hidden with no selection; one selection shows Approve, Reject, Select All on Current Page and Unselect All; individual approve (confirm, result, row removed) and reject (School Admin); "queued; delivery not confirmed" wording; detail page not "read-only" with decisions available; 2 selected keep Approve/Reject; TSA bulk approve 2 in default context; all rows selected show Approve All/Reject All and hide Select All; Unselect All hides toolbar; Reject All of 6 in TSA context empties the list; Student/Instructor/Treasurer no controls, API 403 |
| Replica database | 3 approved (active, Student role, reviewer); 7 rejected and deleted with profiles; 10 outbox rows (3 approved, 7 rejected) `Pending`, none delivered, key v1, plaintext address absent, 10/10 decrypt; one audit per decision; rejected ID/email re-creatable. Replica dropped |
| Mocked browser | `applicant-approval-errors` + `pending-applications-errors`: 25/25, including new single-approval (individual endpoint body), uncertain-single (unconfirmed, one POST), All-label and hidden-toolbar tests, responsive/AA checks |
| Unit | `registration-review-bulk`, `registration-review-approval`, `registration-review-api-contract`: 47/47 |
| Lint / build | ESLint on changed files clean; `npm run build` passed |
| Real data | `ctug_workspace` counts + `CHECKSUM TABLE` identical to baseline; no existing applicant decided |
| Not performed | Owner sign-in at `127.0.0.1:5173` (owner's LAN launcher was running; credentials not used) |

## 24 November 2026 — WF-02 decisions in `-Local` mode

| Check | Result |
| --- | --- |
| Prerequisites (read-only) | `ctug_workspace`: approve/reject permissions bound to Admin, both services active, 0 outbox rows, no key in process/user/machine/.env. After provisioning: key decodes to 32 bytes; decision gates open; approval/rejection notification ready; approve/reject/bulk resolve to their views; executor off; status writes off; mail locmem |
| Real browser (headless Edge, real frontend + real `review_decision_local_settings`, disposable replica of the exact `ctug_workspace` schema, 13 test accounts) | 19/19: bulk buttons shown and disabled with no selection; School Admin sees Approve and Reject; approve confirmation dialog then success, applicant leaves Pending and appears in Account Directory; reject confirmation then "rejection email has been queued", applicant leaves Pending; Technical Super Admin role switch; Select All on Current Page; Clear Selection; Bulk Approve 2 and Bulk Reject 2 with result summaries and list refresh; Student/Instructor/Treasurer no controls, API 403 |
| Replica database effects | 10/10: approved accounts Approved/active with Student role and reviewer; rejected accounts and profiles deleted; 6 outbox rows (3 approved, 3 rejected), all `Pending`, none delivered, key v1, no plaintext address; 6/6 decrypt with the stored key; one audit row per decision; rejected ID and email re-creatable; untouched applicants intact. Replica dropped |
| Real `-Local` app on `ctug_workspace` (no sign-in) | Ready 4/4 features; anonymous reads 401; approve/reject/bulk GET 405 (mounted); anonymous POST 403; suspend and role-assignments 404; LAN address unreachable; decision build flags `1` |
| Focused tests (disposable MySQL) | `test_wf0203_approval`, `test_registration_bulk`, `test_wf02_dashboard_integration`, `test_registration_review_notifications`, `test_registration_review_routing`: 82/82; with `.env` key loaded and `test_registration_outbox`: 83/83; launcher/Option A contracts OK |
| Launcher ownership | Second start while a launcher runs: refused, listeners unchanged (2→2). Owner window killed: next start stopped the 2 recorded server trees, record removed |
| Real data | `ctug_workspace` counts + `CHECKSUM TABLE` (11 tables) identical before/after; the four existing applicants not decided |
| Not performed | Decisions by the owner on real applicants (owner's choice in the app); SMTP delivery |

## 24 November 2026 — synthetic setup removal and `ctug_workspace` startup

| Check | Result |
| --- | --- |
| Database integrity | Read-only `COUNT(*)` + `CHECKSUM TABLE` on `accounts`, `roles`, `account_roles`, `services`, `permissions`, `role_permissions`, `account_permissions`, `access_audit_logs`, `registration_notification_outbox`, `django_migrations`: identical before cleanup and after a live LAN run (8 accounts, 4 pending applicants) |
| Settings | `config.settings` (LAN/Option A) and `config.review_decision_local_settings` (`-Local`) both load; preflight confirms the connected schema is `ctug_workspace`; role context enabled in both |
| Launcher | `-CheckOnly` passes in both modes; LAN run on `http://192.168.100.46:5173` printed Running only after page 200, proxied session, anonymous 401 and direct-Django refusal |
| Live read-only probes | Page 200; CSRF 200; session `authenticated=false`; anonymous applicant/directory 401; Django returns 404 for approve/bulk in LAN mode (unmounted; Vite answers bare OPTIONS itself with 204); direct `:8000` from LAN refused; build flags list/directory `1`, decision/status/governance `0` |
| WF-01 (disposable MySQL) | `test_session_auth`, `test_password_reset`, `test_instructor_registration_otp`: 68/68 |
| WF-02/WF-03 (disposable MySQL) | `test_wf02_dashboard_integration`, `test_registration_review_routing`, `test_wf0301_option_a_proxy`, `test_registration_bulk`, `test_wf0203_approval`, `test_registration_review_notifications`, `test_registration_outbox`, `test_wf0301_d113_role_context`: 103/103 |
| Contracts | `config.test_dev_features` + `config.test_wf0301_lan_dev_gate`: 43/43 (restored Option A gate accepts `ctug_workspace`; launcher feature-agnostic and ASCII) |
| Not performed | Sign-in with the owner's existing accounts (credentials not used by the assistant); no real-data decisions; no migrations; no SMTP |

## 24 November 2026 — permanent one-command LAN development system (superseded; synthetic variant removed)

| Check | Result |
| --- | --- |
| LAN IP detection | `-CheckOnly` selected Wi-Fi `192.168.100.46`; ZeroTier (APIPA default gateway), Tailscale, WSL/Hyper-V and Bluetooth adapters excluded; public/APIPA/CGNAT `CTUG_DEV_LAN_IP` values refused |
| Synthetic initialization | Schema created with marker; all migrations applied to `ctug_lan_synthetic` only; seeded 6 roles, 2 services, 8 accounts, 24 pending applicants, 4 catalogue permissions, 4 audited Admin bindings; second run created 0 rows (idempotent) |
| Startup | Launcher printed the success block for `http://192.168.100.46:5173` only after page 200, proxied session `authenticated=false`, anonymous directory 401 and direct `:8000` LAN connection refused |
| Live end-to-end (`manage.py ctug_lan verify --mutate-synthetic`) | 34/34: frontend and registry build flags (WF-02 `1`, governance `0`); proxy; marked synthetic DB; Option A refuses `ctug_workspace`; anonymous 401; loopback-only Django; School Admin sign-in with role context and 4 WF-02 permissions; pending list, search/filter, detail and server-advertised approve/reject/bulk actions; directory list/detail/history; suspend route 404; Technical Super Admin role switch and inherited WF-02 in its own context; governance routes 404; Student, Instructor and Treasurer denied (403, including a reject POST); approval (Approved/active, role, audit, encrypted Pending outbox row); duplicate approval 404; rejection (account and profile deleted, encrypted outbox row retained); bulk approve 2/2; bulk reject skipping an already-decided ID; 21-ID bulk 400; outbox row count exact; sign-out |
| Rate limits | Running the verifier twice within a minute returns HTTP 429 from the existing login (8/min) and bulk (3/min) throttles. These were left unchanged; one run per minute passes |
| Refusals | `ctug_lan initialize/preflight` under `config.settings` refused before any write; Option A with `ctug_workspace` raises `ImproperlyConfigured` |
| Shutdown | Ctrl+C keypress: exit 0, ports 8000/5173 free, 0 server processes. Console Ctrl+C signal: same. Frontend killed: launcher stopped the backend tree (exit 1). Abruptly closed launcher: next start stopped only the 2 recorded process trees and the record was removed |
| Unit/contract | `python -m unittest config.test_dev_lan_profile config.test_wf0301_lan_dev_gate config.test_wf0301_https_lan_gate`: 66/66, including launcher feature-agnostic and ASCII guards |
| Regression (disposable MySQL) | `manage.py test --settings=config.test_settings` for `test_wf02_dashboard_integration`, `test_registration_review_routing`, `test_wf0301_option_a_proxy`, `test_registration_bulk`, `test_wf0203_approval`, `test_registration_review_notifications`, `test_registration_outbox`: 98/98; database destroyed |
| Not verified | Access from a second physical device: Windows reports the Wi-Fi as a Public network. SMTP delivery is intentionally off |

## 24 November 2026 — isolated bulk route integration

| Check | Result |
| --- | --- |
| Review-route resolution | 11/11 passed; `/bulk/` resolves in local-review, decision-local and sandbox URLconfs, remains absent from normal `config.urls`, and decision-local omits status-write routes |
| Bulk decision and release safeguard | 50/50 passed across `test_registration_bulk` and `test_wf0201_release_safeguard`; disposable test database destroyed |
| Frontend bulk/API contract | 36/36 passed across the bulk and applicant-review API contract tests |
| Decision-local profile | Django system check clean; account-status writes disabled, SMTP disabled, applicant/directory reads enabled |
| Runtime database | Read-only `ctug_workspace` count: 4 eligible Pending applicants, 1 eligible ordinary directory account; outbox status count zero; no personal fields selected |
| Local services / browser | Django and Vite both bound to `127.0.0.1`; browser renders sign-in page; session `authenticated=false`; CSRF 200; applicant and directory APIs 401 unauthenticated; bulk OPTIONS 200 |
| Runtime outbox readiness | No valid active wrapping key found in process, user, machine, or project `.env` configuration; decisions remain fail-closed |
| Real records / email | No account decisions, migrations, SMTP authentication, or SMTP delivery performed |
| Activation | Local backend bulk/read gates and frontend WF-02 flags are enabled only in the current localhost processes. The route is mounted only in isolated local-review/decision-local/sandbox URLconfs; the active key is absent, so no decision controls are advertised. SMTP worker/delivery remains separately gated and off |

The routing and bulk suites ran with `config.test_settings` against disposable MySQL test databases. Environment and outbox checks queried only key-format presence and aggregate status counts; no key contents or personal fields were printed. Live authenticated School Admin/Technical Super Admin access and role-level Student/Instructor denial were not browser-verified because no credentials were supplied; existing authorization tests remain the evidence for those paths.

## 23 November 2026 — WF-02.03/02.04 durable notifications and bulk decisions

| Check | Result |
| --- | --- |
| Backend decision/bulk API | 78/78 passed across `test_registration_review_api`, `test_wf0203_approval`, and `test_registration_bulk`; isolated disposable MySQL database destroyed |
| Backend notification/outbox/review | 36/36 passed across `test_registration_review_notifications`, `test_registration_outbox`, and `test_registration_review`; separate isolated disposable MySQL database destroyed |
| Dashboard action availability | 6/6 passed in `test_wf02_dashboard_integration`; a third isolated disposable MySQL database destroyed |
| Outbox availability | Bulk action hints are omitted when the outbox gate or active wrapping key is unavailable; decision services fail closed before writes |
| Frontend decision/bulk contracts | 47/47 passed across the pending API contract, approval, and bulk tests |
| Applicant-review browser checks | 22/22 passed across pending-applicant and approval suites, including active-gate approval/rejection confirmations and disabled controls when gates are off |
| Production build | `npm.cmd run build` passed (TypeScript and Vite) |
| Real database / delivery | No records or migrations changed in `ctug_workspace`; no SMTP delivery attempted |
| Activation | Bulk URLconf and approval/rejection mutation routes remain unmounted from the normal application; default-off decision gates were not enabled |
| Live authenticated decision | Not verified. Browser tests use synthetic fixtures and mocked APIs; they do not prove authenticated live decisions or mail delivery |

Test targets from `backend/`. They were invoked with the existing virtual environment and a process-local runner that loads `.env` without printing values, clears the three role-context acknowledgements only for the test process, and runs each target under `config.test_settings`. No environment file was changed:

```powershell
python manage.py test apps.accounts.test_registration_review_api apps.accounts.test_wf0203_approval apps.accounts.test_registration_bulk --settings=config.test_settings --noinput
python manage.py test apps.accounts.test_registration_review_notifications apps.accounts.test_registration_outbox apps.accounts.test_registration_review --settings=config.test_settings --noinput
python manage.py test apps.accounts.test_wf02_dashboard_integration --settings=config.test_settings --noinput
```

Commands from `frontend/`:

```powershell
node --test tests/registration-review-bulk.test.mjs tests/registration-review-api-contract.test.mjs tests/registration-review-approval.test.mjs
node --test tests/browser/pending-applications-errors.test.mjs tests/browser/applicant-approval-errors.test.mjs
npm.cmd run build
```

## 23 November 2026 — Temporary localhost-only runtime activation

The earlier pre-activation inspection is retained below in the development-status history. This checkpoint reflects the current running processes; the read flags were set in process environments only, not persisted in `.env`.

| Check | Observed result |
| --- | --- |
| Bindings and proxy | Django `127.0.0.1:8000`; Vite `127.0.0.1:5173`; no LAN listener on these ports. Vite `/api` proxy targets the local Django server |
| Local role context | Normal localhost-only role-context acknowledgement loaded; conflicting LAN/HTTPS acknowledgements cleared in the Django process after loading existing `.env`. No configuration files changed |
| Read flags | Backend applicant list and account directory on; matching Vite flags on. Status, approval, rejection, outbox, SMTP and protected executor writes off |
| Browser/app smoke | `http://127.0.0.1:5173/` returned 200 and rendered the real sign-in screen; CSRF endpoint 200; session endpoint 200 with unauthenticated state |
| API auth/gates | Applicant and directory reads returned 401 through the Vite proxy (not 503), confirming enabled read gates with authentication still enforced |
| Mutation protection | Applicant approve/reject and account activate/suspend paths returned 404 |
| Frontend gate inspection | Vite-transformed applicant/directory modules report enabled read flags; approval/rejection/status flags report disabled |
| Database | Existing local MySQL `ctug_workspace`; prior read-only check found 3 eligible Pending Student applications and 1 eligible ordinary Approved directory account before viewer exclusion. Services and Admin read grants are active. No database changes or personal fields were accessed in this smoke check |
| Authenticated outcome | Not yet verified: the browser has no signed-in session and no credentials were supplied. No live applicant/account payload or role-specific browser access is claimed |

Both servers are currently running in attached tool sessions. Their flags are temporary and revert to the unchanged `.env` defaults if the processes stop. One user action remains: sign in at `http://127.0.0.1:5173` using an existing approved Admin or Technical Super Admin account, then open Applicant Reviews and Account Directory. Existing synthetic browser tests and the prior database-backed role permission check remain supporting evidence, not a substitute for this live authenticated step.

## 23 November 2026 — Pre-activation local runtime inspection

This read-only inspection preceded the localhost-only process activation. It did not expose or record personal fields, change `.env`, alter the real database, or claim live authenticated browser verification.

| Check | Observed result |
| --- | --- |
| Feature gates | Backend and frontend read flags were unset/default-off; normal read probes returned 503 |
| Network safety | Vite was bound to a private LAN interface over plain HTTP; localhost was unavailable. Real-data flags were not enabled |
| Startup configuration | A fresh settings import was refused because the existing uncommitted LAN role-context acknowledgement conflicted with normal localhost role context. The uncommitted LAN/HTTPS implementation was preserved |
| Focused verification | Isolated backend 86/86; frontend/browser 60/60; build passed. An expanded selector had 72/73 pass, reproducing the existing appointment-permission/frozen-catalogue mismatch documented in the historical checkpoint |

The browser tests use synthetic fixtures/mocked APIs and do **not** prove live integration. No database writes, migrations or applicant/account personal-data access occurred in that inspection.

## 23 November 2026 — WF-02 dashboard integration

Source baseline: branch `ronald`, parent `d9b58da`; pre-existing LAN/settings/script changes left outside this implementation commit. These are source, synthetic database and mocked-browser checks, not live release or human approval evidence.

| Check | Observed result |
| --- | --- |
| Final backend integration/regression | 250/250 passed, 0 failed/errors/skipped across 15 selected modules; fresh disposable MySQL database destroyed after the run |
| Backend status/outbox/release supplement | 46/46 passed in 3 additional modules; separate fresh disposable MySQL database destroyed |
| Focused frontend contracts/clients and role context | 73/73 passed, 0 failed/skipped |
| Six existing WF-02/dashboard browser suites | 62/62 passed, 0 failed/skipped |
| Independent read-only directory build/browser suite | 3/3 passed, 0 failed/skipped; School Admin and Technical Super Admin access with only the directory read build flag; no status controls/POST; Student denied |
| Full frontend unit suite | 238 tests: 237 passed, 1 existing failure (`dashboard-navigation.test.mjs`: appointment permission absent from frozen v2.0 inventory) |
| Changed/new frontend source and tests lint | Passed, 0 problems |
| Full frontend lint | 3 existing `react-hooks/set-state-in-effect` errors: `RoleContextSwitcher.tsx` lines 16 and 19, `RolePermissionsPanel.tsx` line 52; these files are unchanged by this task |
| `npm.cmd run build` | Passed: TypeScript and Vite production bundle |
| Django system checks | No issues during isolated test setup; all three normal WF-02 backend flags observed unset/default-off |
| Schema/migrations | No model/migration/DBML change; no migration applied to `ctug_workspace` |
| Git diff validation | `git diff --check` passed; source comparison confirmed every original catalogue approval/checklist line unchanged and all six existing WF-02 sections updated |

Backend coverage includes the real normal read URLconf, exact permissions and Admin assignment, Technical Super Admin inheritance in its own selected context, actual role-context switch to Instructor and subsequent denial, Student/Instructor/anonymous denials, Deny precedence, revoked inherited assignment, protected-target exclusion, search/status filtering, default-off read gates, no mounted normal writes/governance, no-store responses and server action hints under isolated mutation gates. Existing approval/rejection/status/history suites retain transaction, proof, deletion/outbox, conflict, audit and revocation coverage. Release-guard tests cover exact read mounts and refusal of moved/renamed/overridden/subclassed/duplicate mounts, status writes and provisioning while the new read gate is on.

Browser suites use fresh headless Edge profiles, localhost-only Vite and synthetic/mocked APIs. They cover read content, search/filter/pagination, unavailable/expired/forbidden/error/empty states, confirmations, uncertain-write handling with no replay, hidden disabled actions, keyboard/focus behavior and 360/768/1024/1440px layouts in Light, System-dark and Dark with contrast checks. Backend behavior is established separately by isolated MySQL tests; browser mocks are not live API E2E evidence. The 250-case backend run and 46-case supplement used 18 distinct selected modules in separate databases. The 73 focused frontend tests overlap the full 238 and must not be added as unique cases. The 62 and 3 browser cases ran separately.

Commands from `frontend/`:

```powershell
npm.cmd test
node --test tests/account-status.test.mjs tests/registration-review-api-contract.test.mjs tests/registration-review-approval.test.mjs tests/registration-review-rejection.test.mjs tests/role-context-immediate-selection.test.mjs tests/role-context-normal-app.test.mjs tests/role-context-switching.test.mjs
node --test tests/browser/pending-applications-errors.test.mjs tests/browser/applicant-detail-errors.test.mjs tests/browser/applicant-approval-errors.test.mjs tests/browser/applicant-rejection-errors.test.mjs tests/browser/account-directory-errors.test.mjs tests/browser/dashboard-shell-errors.test.mjs
node --test tests/browser/account-management-readonly-errors.test.mjs
npm.cmd run lint
npm.cmd run build
```

Changed-file lint used the frontend-relative paths from `git diff --name-only --relative`, plus `src/features/admin/managementAvailability.ts` and `tests/browser/account-management-readonly-errors.test.mjs`. `npm.cmd` avoids this machine's PowerShell script execution restriction; it does not change execution policy.

Backend command from `backend/` (existing local virtual environment). The preamble loads local credentials without printing them and clears only three process-local development acknowledgements; existing `.env`/settings files are not edited:

```powershell
@'
from dotenv import load_dotenv
load_dotenv('.env')
import os, sys, runpy
for key in ('CTUG_ROLE_CONTEXT_NORMAL_DEV_ACK', 'CTUG_ROLE_CONTEXT_LAN_DEV_ACK', 'CTUG_ROLE_CONTEXT_HTTPS_LAN_DEV_ACK'):
    os.environ[key] = ''
modules = [
    'apps.accounts.test_wf02_dashboard_integration',
    'apps.accounts.test_wf0201_pending_list',
    'apps.accounts.test_wf0202_applicant_detail',
    'apps.accounts.test_wf0203_approval',
    'apps.accounts.test_wf0204_rejection',
    'apps.accounts.test_wf0205_account_status',
    'apps.accounts.test_wf0206_account_history',
    'apps.access_control.test_wf0201_release_safeguard',
    'apps.access_control.test_wf0301_d113_role_context',
    'apps.accounts.test_registration_review_routing',
    'apps.accounts.test_registration_review_api',
    'apps.accounts.test_review_sandbox_boundary',
    'apps.access_control.test_registration_review_metadata_local_dev',
    'apps.access_control.test_registration_review_operational_gate_p3c',
    'apps.access_control.test_registration_review_local_release_p4',
]
sys.argv = ['manage.py', 'test', *modules, '--settings=config.test_settings', '--noinput']
runpy.run_path('manage.py', run_name='__main__')
'@ | .\.venv\Scripts\python.exe -
```

The 46-case supplement used the same backend wrapper with `modules = ['apps.accounts.test_wf0205_stage2', 'apps.accounts.test_wf0204_outbox_erasure', 'apps.accounts.test_wf0204_release_settings']`.

`config.test_settings`/`IsolatedMySQLRunner` selects a fresh unpredictable `test_ctug_registration_<16 hex>` database, refuses reuse/cloning and verifies the connected database before fixtures. Test migrations are disposable setup; no development-database migration or account mutation is authorized by this command. Final database teardown is recorded with the final result above.

Intermediate outcomes are retained honestly: the first backend command stopped at the existing LAN startup guard before database access. The first 177-case regression then had 176 successes and one error in the new action-hint fixture because its temporary URLconf omitted applicant detail; the fixture was corrected and the final expanded run is reported above. The first frontend run also exposed a missing-header compatibility issue in older mocks; the client now fails closed for absent headers, with regression coverage. Full frontend test/lint blockers persist independently of these fixes: the frozen-inventory mismatch exists in the original navigation, and all three lint findings are in unchanged files. The initial 46-case supplement hit two stale assertions within the old no-normal-routes test; it was updated to verify mounted reads return 503 by default and status writes remain unmounted. Its rerun passed all 46 cases. The expected audit-writer failure simulation can log a safe RuntimeError; the legacy date fixture emits a naive-datetime warning.

Remaining unverified: real applicant data over approved HTTPS, live permission/service readiness, live SMTP delivery, shared-LAN safety, production deployment, pending protected WF-03 activation/migrations and full backend repository regression outside the selected suites. No new Human Approval, grant/provisioning, protected executor activation or push is inferred from passing tests.

## 1. Frontend Verification

| Area | Verification | Result |
|---|---|---|
| React production build | `npm run build` | Passed |
| Frontend automated tests | `npm test` | 25/25 passed |
| Browser end-to-end authentication | Manual browser verification | Pending |
| Permission-aware dashboard | Role-based navigation and access tests | Pending |

The successful frontend build confirms TypeScript compilation and Vite bundling. It does not independently establish end-to-end authentication or authorization correctness.

## 2. Backend Test Results

| Phase | Test Suite | Observed Result |
|---|---|---|
| AR-5A — Session Authentication | Session and registration regression | 44/44 passed |
| AR-6A1 — Registration Review Service | Registration approval/rejection service | 17/17 passed |
| AR-6A2 — First Admin Bootstrap | Initial Admin provisioning and security tests | 15/15 passed |
| AR-6C1 — Registration Review API | Session, CSRF, permissions, review actions, audit | 18/18 passed |
| AR-6C1 — Regression Verification | Registration review and session authentication | 31/31 passed |
| AR-6C2 — Routing Safety Verification | Routing safety plus registration-review API | 25/25 passed (7 routing + 18 API) |
| Django System Check | `python manage.py check` and checks during test setup | Passed; 0 issues |

**AR-6C1 final verification date:** November 8, 2026.

The AR-6C1 API suite initially recorded 17 passes and one failure caused by an incomplete CSRF-cookie setup in the test fixture. After correcting the fixture, all 18 tests passed.

The subsequent 31 regression tests also passed.

**Combined AR-6C1 test executions:** 49 successful test executions across two separate test commands. These are execution counts, not 49 unique test cases.

The tests ran using isolated temporary MySQL databases, which were destroyed after execution.

### AR-6C2 Final Routing Verification

**Date verified:** November 8, 2026

**Command (from `backend/`):**

```powershell
python manage.py test apps.accounts.test_registration_review_routing apps.accounts.test_registration_review_api --settings=config.test_settings --noinput --verbosity 2
```

- **Discovered:** 25 tests.
- **Passed:** 25/25 (7 routing safety tests and 18 API tests).
- **Failed:** 0.
- **Database:** Temporary isolated MySQL test database, successfully destroyed after the run.
- **Scope:** Routes remain absent from the live root URL configuration; feature flags still default to OFF.

The 18 API tests were rerun in AR-6C2; they are not 18 additional, distinct test cases. A logged `RuntimeError` during the intentional audit-writer failure simulation is expected; the corresponding negative test passed.

## 3. Database and Security Verification

| Verification | Observed Result |
|---|---|
| Initial Workspace Admin bootstrap | Successfully provisioned and audited |
| Post-bootstrap preflight | 1 Admin assignment and 1 bootstrap event |
| Permission catalogue V2 planner | Completed in read-only mode |
| Catalogue conflicts | 0 |
| Proposed services | 10 |
| Proposed permission definitions | 95 |
| Proposed role-permission bindings | 106 |
| AR-6B1 static catalogue inspection | Passed |
| Registration-review permission definitions | All 3 verified |
| Registration-review permission scope | `SCHOOL` |
| Live permission catalogue activation | Not performed |
| AR-6C1/AR-6C2 live URL integration | Not performed |
| AR-6C3 registration review integration | Source-based assessment documented; no live integration or new Django test run |
| ADR-003 protected ERD SHA-256 | Both locally matched approved Option A pins on November 8, 2026 |

### Catalogue Planner Classifications

- CREATE: 105
- MATCH: 4
- DEFER: 108
- CONFLICT: 0

The planner did not perform database modifications, permission grants, or service activation.

**Security restriction:** AR-6B1 verification confirms that proposed permission definitions exist in the manifest. The `SCHOOL` scope and three Admin registration-review permissions remain **proposals**, not approved grants or an authorization to activate services.

## 4. AR-6C1 and AR-6C2 Security Test Coverage

The API and routing tests cover:

- Anonymous and authenticated requests.
- Session authentication requirements.
- CSRF and invalid-origin rejection.
- Django Superuser separation from Workspace Admin.
- Effective permission evaluation and individual Deny overrides.
- Inactive services and disabled feature flags.
- Registration listing and pagination validation.
- Registration approval and rejection.
- Self-review prevention and previously reviewed account refusal.
- Permission revocation after session creation.
- Transactional rollback when audit writing fails.
- Explicit confirmation that review routes are not present in the live URL configuration.
- Explicit confirmation that isolated candidate routes resolve without publishing them.
- Preservation of the existing session endpoint.

**Results:** AR-6C1 18/18; AR-6C2 combined 25/25.

The API implementation remains isolated from the live root URL configuration. Its security-related feature gates remain disabled.

## 5. Regression Commands

Run these commands from the appropriate project directories.

### Frontend

```powershell
cd frontend
npm run build
npm test
```

### Backend

```powershell
cd backend
python manage.py check
python manage.py test apps.accounts.test_session_auth apps.accounts.test_registration --settings=config.test_settings --noinput
python manage.py test apps.accounts.test_registration_review apps.accounts.test_admin_bootstrap --settings=config.test_settings --noinput
python manage.py test apps.accounts.test_registration_review_api --settings=config.test_settings --noinput --verbosity 2
python manage.py test apps.accounts.test_registration_review_routing apps.accounts.test_registration_review_api --settings=config.test_settings --noinput --verbosity 2
```

### Read-Only Permission Catalogue Verification

From the backend directory:

```powershell
python manage.py plan_permission_catalogue_v2
python scripts/check_registration_review_catalogue.py
```

These commands must not activate services or grant permissions.

## 6. Evidence Quality Rules

- Passing automated tests does not establish production readiness.
- Keep sanitized terminal logs or CI results as evidence for future runs.
- Never publish passwords, tokens, `.env` contents, personal account information, or private database credentials.
- Verify the configured database before any database-changing operation.
- Test successful authorization alongside explicit denial cases.
- Verify transaction rollback and audit consistency.
- Record the difference between proposed, implemented, tested, approved, and activated functionality.

## 7. Next Verification Requirements

1. Complete the open AR-6C3 release gates after the documented source-based readiness assessment: registration-review object/field scope, API contract and security policy approvals.
2. Approve the minimal registration-review permission definitions and any necessary service/role grants **separately** from ADR-003.
3. Re-run the patched integrity verifier in the approved local read-only environment, with no database mutations.
4. After explicit authorization, test controlled catalogue initialization, grant activation, auditing and rollback.
5. Complete object-level authorization, session revocation, concurrency and transactional audit tests.
6. Conduct browser authentication and registration-review integration tests and verify permission-aware Admin dashboard navigation.
7. Demonstrate registration, authorized approval, login, dashboard and logout end to end only after approved activation.
8. Complete final regression and release-readiness review. Do not infer production readiness from isolated passes.

## 8. ADR-003 Integrity and AR-6C3 Assessment Evidence

**Option A scope:** The owner approved the existing `accounts.is_staff` and `accounts.is_superuser` columns in both protected DBML files. The checks below do **not** activate registration review.

| Evidence | Observed result | Source |
|---|---|---|
| `docs/database/full_schema.dbml` SHA-256 | `e4362be913280ab6c23d5c66af249fc1923fccb1acd7b6c2696f7ee95c19d4a0` — matched | Owner's Windows `Get-FileHash` output, November 8, 2026 |
| `docs/database/schema.dbml` SHA-256 | `3bc2060ae35fce16725d6ca5b90272e819039b8dce855ffe305b654140f77313` — matched | Owner's Windows `Get-FileHash` output, November 8, 2026 |
| Historical pin reconciliation | Removing only the two framework-flag lines **in memory** reproduced both prior recorded fingerprints | Earlier offline ZIP inspection |
| Updated `verify_catalogue_plan.py` Python syntax | Passed for the prepared patch; no local owner result reported | Earlier offline patch inspection |
| AR-6C3 review | Source-based readiness assessment recorded; **not** a new automated integration test run | `docs/implementation/authentication/ar-6c3-integration-readiness-assessment.md` |

**Still pending:** The owner has not supplied a successful execution log for the complete updated read-only Django/MySQL integrity verifier, new Django integration tests, any catalogue activation, or full browser E2E. ADR-003 design approval is **not** permission-catalogue or API activation approval.

## 9. Current Testing Status

**AR-6C1:** Implementation and automated testing verified.

**AR-6C2:** Routing safety and API regression testing verified (25/25). The review API remains inactive.

**AR-6C3:** Source-based readiness assessment recorded. ADR-003 ERD option approved; both local protected-ERD fingerprints confirmed. No new Django integration tests or live registration-review activation are claimed.

**Outstanding:** Registration-review scope and API contract approval, controlled catalogue activation, local verifier execution, live URL integration, full browser testing, and deployment readiness.

**Overall assessment:** Development verification is progressing successfully. The registration-review API is not approved for live operation.
