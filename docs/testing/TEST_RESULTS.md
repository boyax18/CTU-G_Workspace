# Test Results and Evidence — CTU-G Workspace

**As of 11 December 2026.** Each dated entry records the evidence for that change. Earlier entries retain their historical results.

## 11 December 2026 — INT-05 LOCAL activation verification

**PASS · 21/22 complete (95.45%).** The existing LOCAL launcher started Django, Vite and its existing email
delivery worker on the reconciled runtime. INT-04 remains the evidence for writes and the full regression suite.
Focused checks exercised the actual launcher and the existing records after activation.

| Check | Result |
| --- | --- |
| Dependency consistency and audits | `pip check` and `npm ls --all` passed. PyPI audit covered 17 Python packages with zero findings and zero skips. Full and production-only npm audits each reported zero findings. |
| Launcher gates and assets | `python -m unittest config.test_dev_features` passed 14/14. LOCAL enables 14 backend and 13 frontend switches only after readiness checks. The TypeScript/Vite build passed with the existing password-strength bundle warning. |
| Database and provisioning | TLS loopback MySQL 8.4.13, consistent migration ledger, 12 applied and zero pending, 66/66 tables checked, zero Django system issues and zero drift. Narrow provisioning added 1/20/27 with 48 receipts. Repeat dry run returned `VERIFIED` with zero additions. |
| Browser and role navigation | Headless Edge reached the actual LOCAL frontend. The root page, CSRF and session responded HTTP 200. All 11 protected anonymous requests returned 401. The navigation code served by Vite evaluated payloads from 11 existing eligible role contexts. |
| Finance and Clearance services | MySQL-enforced read-only checks used the same selected-role authorization as the application. The existing Treasurer read Finance overview and enrolled students, generated the Financial summary in memory and passed the payment reversal authorization check. Admin monitoring, assigned review access and Technical Super Admin signatory access were checked. |
| Student access and eligibility | Three existing Student contexts could read their own signature management and consent settings, fees and clearance. All three were refused another student's clearance or signature and Treasurer Finance and Reports access. The two prior Uncleared records blocked eligibility for the next Draft semester. |
| LAN | Read-only preflight found the same database and zero migrations pending, with all 14 new backend and 13 frontend flags off. Connection probes from the host to its Wi-Fi address on ports 5173 and 8000 failed. |

No browser sessions or business records were created for the role checks. Existing live data had zero Explicit Denies,
zero departmental appointments, zero signing consents and no eligible SSG Advisor context. The archived INT-04
evidence covers Explicit Deny precedence and the reversal, consent and signing write paths. Logs are under
`.local/int05-activation/`. [Activation and recovery record](../operations/INT05_Local_Activation_2026-12-11.md)

## 11 December 2026 — WF-06/WF-07 stale-document remediation

**INT-04 decision: PASS.** The dedicated ISSUE-05 connected cross-session real-stack scenario passed on isolated
MySQL 8.4.13 with actual React, Django, and independently authenticated Student, Treasurer, and Chairperson browser
contexts. The full regressions and other acceptance evidence recorded below also remain valid: this final step changed
only the retained test drivers and documentation, not production behavior. Verified progress is **20/22 (90.91%)**.

Root causes and corrections:
- **Clearance export.** `ClearanceViewer` exported the last React-rendered print copy without a fresh document read.
  PDF and print now re-fetch the own-clearance document, current clearance status and completion identity, re-fetch
  its authorized signatory images, refresh changed previews, and refuse export on network, authorization or validity
  failure. A current completion change or historical-completion change is displayed and requires a second explicit
  attempt. Concurrent PDF/print actions share one busy state.
- **Receipt export.** `ReceiptViewer` loaded a list/detail snapshot and could export after an external reversal.
  It now performs a fresh authorized receipt read before PDF and print, re-fetches the signature image and replaces
  the preview when receipt or reversal status changes. Reversed output and historical evidence remain unchanged.
- **Monitoring layout.** The monitoring detail summary now uses a 1/2/3-column responsive summary grid so settlement
  status and timestamps wrap rather than clip.
- **Mobile readability.** Receipt and clearance preview stages now use bounded scrolling and zoom out/zoom in/reset
  controls. These controls affect only the preview; printable and PDF dimensions remain unchanged.

Checks completed for this remediation:
- `npm test` — pass, exit 0 (full frontend unit suite).
- `npm run lint` — pass, exit 0.
- `npm run build` — pass, exit 0 (`tsc -b` and Vite).
- `git diff --check` — pass, exit 0.
- Serial browser: `node --test --test-concurrency=1 tests/browser/clearance-phase3-errors.test.mjs tests/browser/cash-payments-errors.test.mjs tests/browser/financial-reports-errors.test.mjs` — **28/28 pass**, exit 0.

### 11 December 2026 — Final ISSUE-05 connected Phase 4 acceptance

**Result: PASS (1/1 Django integration test, exit 0; 64.592 seconds).** Executed from `backend/` with the isolated
handoff runner:

`.venv\Scripts\python.exe ..\.local\int04-handoff\runner.py script int04-phase4-live scripts\verify_int04_phase4_live.py <evidence-directory>`

The runner created disposable database `test_ctug_registration_43a1ffb57b0db0ad` on temporary MySQL 8.4.13. No owner
database, launcher environment, feature switch, or canonical permission catalogue was changed. The scenario seeded
synthetic enrollment and approvals, recorded the original payment through the Treasurer's React UI, and opened the
Student's receipt and completed-clearance viewers in an independently authenticated browser context before reversal.

| Acceptance point | Observed result |
| --- | --- |
| Treasurer reversal from another authenticated session | React transaction UI returned HTTP 201 and reversal reference `RP-20260901-0521DC40`. |
| Financial report correction | Authorized Financial summary UI/API returned HTTP 200; collection gross **₱300.00**, reversed **₱300.00**, net **₱0.00**, integrity consistent. |
| Already-open Student viewers | Clearance PDF and Print attempts both revalidated, refreshed, and produced no export. Receipt revalidation refreshed the status; its PDF and print output showed the REVERSED mark on both copies, including reference, timestamp, and validity explanation. |
| Preserved history and enrollment | Original receipt number, amount, processor/signature evidence, payment row, clearance snapshot, academic signoff records, and finalized subsequent participation, subjects, obligation, and clearance remained preserved. |
| Eligibility after reversal | The subsequent semester's eligibility basis became `previous_correction_required`; the already-finalized enrollment remained unchanged. |
| Recovery | Treasurer recorded signed corrected receipt `INT04-OR-0002`, which named the reversal and automatically restored the Treasurer approval with the existing purpose-specific consent. The independently authenticated Chairperson approved the new final request. |
| Restored document and eligibility | Clearance completion sequence 2 became current; its Legal PDF and print checks passed with two copies and signature evidence. Eligibility returned to `eligible` / `previous_cleared`. |

Retained executable drivers: `backend/scripts/verify_int04_phase4_live.py` and
`frontend/tests/browser/phase4-live.mjs`. Actual output is in `.local/int04-handoff/evidence/backend-int04-phase4-live.log`
and `.local/int04-handoff/evidence/phase4-connected-2026-12-11/phase4/`, including separate reversal/recovery JSON,
financial-summary JSON, screenshots, reversed-receipt PDF/print, and restored-clearance PDF/print.
Before/after screenshots: `student-open-valid-clearance.png`, `student-clearance-export-refused.png`,
`student-reversed-receipt.png`, and `student-restored-clearance.png`.

**Limitations:** A document downloaded before a reversal cannot be retroactively invalidated. Client revalidation
immediately before PDF generation or printing narrows the stale-data window but cannot guarantee protection from a
concurrent server-side change after validation.

### 11 December 2026 final consolidated rerun

| Check | Command/result |
| --- | --- |
| Full backend regression | `runner.py full`: **2,935/2,935 tests**, 186 modules, eight isolated disposable MySQL groups, exit 0. Group totals: 409, 313, 394, 390, 425, 382, 342 and 280. |
| Full frontend unit regression | `npm test`: **415/415**, exit 0. |
| Clean serial browser regression | `npm run test:registration-ui`: **309/309**, exit 0, no cancelled or skipped cases. |
| Phase 3 real stack | `runner.py live03 ...`: **1/1**, exit 0. React, Django and disposable MySQL verified completion, document PDF/print and historical snapshot preservation. |
| Finance real stack | `runner.py live0307 ...`: **1/1**, exit 0. Reversed/corrected payments, reversed receipts and reporting behavior passed. |
| Migration/backup/provisioning rehearsal | `runner.py script int04-rehearse ...`: **1/1**, exit 0. The 12 pending migrations, 49-table baseline snapshot, DPAPI synthetic backup restore, schema and row checks, 1/20/27 provisioning, idempotency and rollback refusal passed. |
| Frontend lint/build/type-check | `npm run lint`; `npm run build`: exit 0. |
| Whitespace/diff validation | `git diff --check`: exit 0. |
| npm dependency audit | `npm audit --json`: exit 0, 0 vulnerabilities. |
| Launcher Python audit | Existing launcher environment was not modified or re-audited by this run. Prior evidence reports it vulnerable and requiring an INT-05 refresh prerequisite. |

The clean serial browser run covered completed clearance PDF/print, reversal and invalid-completion UI, receipt
PDF/print, financial reports, six appearance combinations and the existing narrow/desktop appearance matrix. The
dedicated connected cross-session reversal was then executed separately above; it is not represented as a browser-suite
test or combined from partial runs.

## WF-06/WF-07 INT-04 consolidated verification

INT-04 resumed on 10 December 2026 on `ronald` at `b69d99f` and continued on 11 December, Manila time. All write tests use disposable MySQL 8.4.13 schemas and synthetic data. The shared `ctug_workspace` inventory was taken in a session with MySQL read-only transactions enforced.

### Recovered backend regression

The handoff runner's `full` mode invoked `manage.py test <explicit module labels> --settings=config.test_settings --noinput --verbosity=2` in eight groups. The recovered command lines cover all 185 original modules. The worktree changes since the run began add one provisioning command and one test module to the backend. The recovered logs, module labels and SHA-256 digests are in `.local/int04-handoff/evidence/`.

| Group | Modules | Tests passed | Test result | Wrapper exit |
| --- | ---: | ---: | --- | ---: |
| `accounts-1` | 23 | 409 | OK | 0 |
| `accounts-2` | 22 | 313 | OK | 0 |
| `access-1` | 21 | 424 | OK | 0 |
| `access-2` | 20 | 410 | OK | 0 |
| `access-3` | 20 | 398 | OK | 0 |
| `access-4` | 20 | 352 | OK | 0 |
| `other-1` | 30 | 342 | OK | Missing |
| `other-2` | 29 | 280 | OK | 0 |
| **Total** | **185** | **2,928** | **0 failures, errors or test skips** | |

`other-1` was still active on resume. It finished all 342 discovered tests, printed Django's `OK`, reported teardown of its disposable schema and then lost the wrapper status line. Process inspection confirmed the prior test process had exited. The completed Django evidence was retained. The `access-3` log records the separate named-pipe production checkpoint as `NOT_RUN`; this is outside INT-04.

### Read-only owner inventory and canonical delta

MySQL 8.4.13, 49 base tables and a consistent migration ledger. The installed baseline is academic `0010`, accounts `0008`, access control `0005`, signatures `0001`, clearance `0002` and finance `0002`. The 12 pending migrations are finance `0003`–`0007`, signatures `0002` and clearance `0003`–`0008`. The snapshot contained one Active and one Draft semester, two participations, two Uncleared clearances with 18 Pending requirements, two signatures, zero signoffs and two Unpaid obligations.

The owner inventory has five active services, 30 permissions, 39 active role bindings, three active bindings outside the canonical defaults, two account Grants and zero account Denies. The scoped existing services `clearance` and `finance` match their full canonical definitions. There were no inactive bindings or audited delegated revocations in the scoped plan. The stored canonical defaults already include both Instructor class-list reads and the Student, Instructor, Treasurer and Admin signature bindings. The pinned v2.7 catalogue supplies 32 scoped defaults, and the canonical Student signature amendment supplies the 33rd.

| Addition | Exact proposed scope |
| --- | --- |
| 1 service | `reports` with the canonical Financial Reports name and description |
| 6 clearance definitions | `clearance.organization_requests.sign`, `clearance.progress.read`, `clearance.requests.self.read`, `clearance.requests.self.submit`, `clearance.signatories.manage`, `clearance.subject_requests.sign` |
| 12 finance definitions | `finance.expense_images.attach`, `finance.expenses.record`, `finance.funds.record`, `finance.ledger.read`, `finance.monitoring.overview.read`, `finance.monitoring.transactions.read`, `finance.payments.read`, `finance.payments.record`, `finance.payments.self.read`, `finance.receipts.issue`, `finance.receipts.self.read`, `finance.summary.read` |
| 2 report definitions | `reports.financial.generate`, `reports.monitoring.financial.read` |
| 27 role bindings | Admin 6, Instructor 2, SSG Advisor 3, Student 4, Treasurer 12. Full role/code pairs are in `.local/int04-handoff/owner-services-resume.json`. |

The same code validates the read-only inventory and the command's provisioning plan. The 23 scoped definitions are all ordinary and provisionable in v2.7. Evaluating both launcher modes in memory confirmed that they select `ctug_workspace` and keep all 14 new backend switches and their frontend flags off. The procedure uses one migration and one provisioning apply. [Shared-database procedure](../wf-6,wf-7_clearance%26finance/CTU-G_Workspace_WF-06_WF-07_Implementation_Plan.md#86-int-04-shared-database-migration-and-provisioning-procedure)

### Consolidated checks

The runner started each MySQL instance on a separate loopback port with a temporary data directory and generated credential. Exact `manage.py` test arguments and terminal results are in the corresponding `backend-*.log` files under `.local/int04-handoff/evidence/`.

| Check | Command and result |
| --- | --- |
| Narrow provisioning | `runner.py tests int04-provision-final apps.access_control.test_provision_wf06_wf07`. **7/7**, exit 0. An exact 1/20/27 delta produced 48 actor-attributed receipts. Reapply and verify returned zero additions. Explicit Deny precedence, a scoped Grant, existing bindings and a custom-role binding were preserved. An audited delegated revoke remained absent. Wrong confirmation, on switches, LAN role context, a Technical Super Admin actor, metadata mismatch, inactive binding and pending migrations were refused. Injected audit failure rolled back the entire addition. |
| Bootstrap and seed parity | `apps.access_control.test_bootstrap_workspace` passed **6/6**, including Django/SQL row parity and preservation of intentional grants. `runner.py manage int04-seed generate_workspace_seed --output <temporary file> --settings=config.settings` exited 0. The regenerated seed matched `scripts/sql/workspace_seed.sql` after line-ending normalization, with 6 roles, 10 services, 99 permissions and 113 bindings. |
| Audited Python runtime compatibility | `runner.py tests int04-pinned-compat <10 explicit modules>` passed **148/148**, exit 0, on the 17-package pinned runtime. Covered Student and Instructor registration OTP, outbox and worker, executor receipts, TLS, FIN-08 HTTP and INT-02 migration and concurrency. This repeats selected cases from the consolidated backend scope. |
| Finance migration rehearsal | `runner.py rehearse0307` ran `scripts/rehearse_fin0307_migrations.py`, **1/1**, exit 0. A single finance `0002` → `0007` upgrade preserved three obligations, settled the PHP 0.00 obligation without a payment and refused rollback after evidence was created. |
| Frontend unit tests | `npm test`, **415/415**, no skips, exit 0. |
| Serial browser regression | `npm run test:registration-ui`, **308/309** on the first run, no skips, exit 1. The closed-semester finance overview notice exceeded the 30-second wait. `node --test --test-concurrency=1 tests/browser/financial-management-errors.test.mjs` then passed **11/11**, exit 0, without source changes. All **309 distinct cases** passed across the two runs. FIN-08 coverage included the report's 216 × 330 mm print layout, live recheck, authorization and stale-preview handling. |
| Real-stack clearance | `runner.py live03 <evidence directory>` ran `scripts/verify_phase3_live.py` with a React build, disposable Django/MySQL backend and Edge. **1/1**, exit 0, 11 browser phases. Verified consent and signature handling, assigned approvals, Chairperson completion, role refusals and Legal PDF/print. Later identity, appointment and signature changes kept the rendered historical document and PDF page images identical. |
| Real-stack finance | `runner.py live0307 <evidence directory>` ran `scripts/verify_fin0307_live.py` on the same isolated stack. **1/1**, exit 0, four browser phases. Verified attributable payment and expense reversals and corrections, revenue and exact totals, redacted Advisor access, Student ownership, receipt PDF/print and reversed-receipt history. |
| Static and schema checks | `npm run lint`, `npm run build` (`tsc -b` and Vite), `runner.py check`, and `runner.py drift` all exited 0. Vite reported a chunk-size warning for the password-strength bundle. Django reported no issues and no model-to-migration drift. |

The new seven-test module brings distinct backend regression coverage to **2,935 tests across 186 modules**. A first attempt at the provisioning tests identified an unsupported audit snapshot key and a test settings override that masked the requested refusal. The command now uses the existing audit-field allowlist, and the test exercises the intended settings gates. The corrected tests passed in a fresh isolated run.

### Dependency audits

`npm audit --json` and `npm audit --omit=dev --json` both exited 0 with zero findings. All 222 lockfile entries resolve to the official npm registry. `pip-audit --vulnerability-service pypi --no-deps --disable-pip -r <pip freeze --all>` found zero vulnerabilities and zero skips in the 17-package disposable pinned runtime (`cryptography==51.0.1`, `pip==26.3`). `pip check` passed in both Python environments. Registry queries used public dependency names and versions with owner authorization.

The existing launcher uses `backend/.venv`. Its audit exited 1 with 13 entries covering seven distinct advisories in `cryptography==46.0.4`. That installed version differs from the three repository requirement pins at `51.0.1`. No dependency pins or installed launcher packages were changed during INT-04. Activation requires the launcher runtime to match the verified pins and pass a fresh audit.

| Advisory | Reported fixed release |
| --- | --- |
| PYSEC-2026-2141 / CVE-2026-26007 [GHSA-r6ph-v2qm-q3c2](https://github.com/advisories/GHSA-r6ph-v2qm-q3c2) | 46.0.5 |
| PYSEC-2026-35 / CVE-2026-34073 [GHSA-m959-cc7f-wv43](https://github.com/advisories/GHSA-m959-cc7f-wv43) | 46.0.6 |
| PYSEC-2026-36 / CVE-2026-39892 [GHSA-p423-j2cm-9vmq](https://github.com/advisories/GHSA-p423-j2cm-9vmq) | 46.0.7 |
| Bundled OpenSSL [GHSA-537c-gmf6-5ccf](https://github.com/advisories/GHSA-537c-gmf6-5ccf) | 48.0.1 |
| PYSEC-2026-3554 / CVE-2026-69248 [GHSA-m2h6-j472-rp4c](https://github.com/advisories/GHSA-m2h6-j472-rp4c) | 49.0.0 |
| PYSEC-2026-3553 / CVE-2026-69249 [GHSA-jwv3-5hgf-82ww](https://github.com/advisories/GHSA-jwv3-5hgf-82ww) | 49.0.0 |
| PYSEC-2026-3552 / CVE-2026-69247 [GHSA-g6cj-pr64-35w5](https://github.com/advisories/GHSA-g6cj-pr64-35w5) | 50.0.0 |

## WF-06/WF-07 INT-02 and INT-03 implementation checks, 10 December 2026

**Status: Implementation complete. Consolidated verification is deferred to INT-04.**
- INT-02 reconciles a clearance when a payment reversal leaves the fee unpaid:
  - the Treasurer approval is withdrawn;
  - for a completed clearance, the final approval and the completion are also withdrawn;
  - history is kept, completions are recorded, and earlier documents carry their validity;
  - recovery needs a new Chairperson approval.
- INT-03 makes next-semester eligibility count only the previous clearance's current status. It re-checks under a row lock at finalization and never changes a finalized enrollment.

The work is uncommitted and default-off. It adds the additive migration `clearance.0008_payment_reversal_reconciliation` and no permission. [Plan §8.4–8.5](../wf-6,wf-7_clearance%26finance/CTU-G_Workspace_WF-06_WF-07_Implementation_Plan.md#84-int-02-implementation) · [Migration log](../database/MIGRATION_LOG.md#int-02-payment-reversal-reconciliation-clearance0008--10-december-2026)

Only the essential checks were run, as the testing schedule requires. Every backend check used a disposable MySQL 8.4.13 instance and synthetic accounts. The owner's `ctug_workspace` database, settings, credentials and keys were not used.

| Check | Command | Result |
| --- | --- | --- |
| Migration | `makemigrations clearance payment_reversal_reconciliation`, then hand-edited (backfill, refused rollback, operation order) | Generated |
| System check and migration drift (final code) | `manage.py check`; `makemigrations --check --dry-run` | No issues; no changes detected |
| `test_int02_reconciliation`, first run | `manage.py test apps.clearance.test_int02_reconciliation` | 11 run: 1 failure, 1 error, both in the test code (below) |
| `test_int02_reconciliation`, after the corrections | same | **10/10 passed** in 46 s |
| Affected backend suites | `manage.py test` with the 16 modules: `apps.clearance` (`test_clearance_requirements`, `test_departmental_appointments`, `test_int02_reconciliation`, `test_phase3_clearance`, `test_phase3_migrations`, `test_phase3_remediation`, `test_phase3_remediation_migrations`); `apps.finance` (`test_corrections`, `test_cash_payments`, `test_student_fees`, `test_reports`, `test_financial_operations`); `apps.academic` (`test_student_onboarding`, `test_student_dashboard_boundary`); `apps.signatures` (`test_mt04_migrations`, `test_mt04_signatures`) | 242 run in 819 s: **240 passed, 2 failed**. Both failures were Phase 3 migration tests that pinned the pre-0008 `clearance_requests` schema (below). No application test failed. |
| Migration tests after the correction | `manage.py test apps.clearance.test_int02_migrations apps.clearance.test_phase3_migrations apps.clearance.test_phase3_remediation_migrations` | **6/6 passed** in 77 s, including the two new `ReconciliationMigrationTests` |
| Schema and DBML | `apps.academic.test_schema_reconciliation` with `CTUG_SCHEMA_DBML_OUT` | 2/2 passed. The model and MySQL schemas match (44 tables). `full_schema.dbml` §8 is regenerated; its only differences are the two new tables, `invalidated_at` and `cl_request_state_v2`. |
| Type check, lint and build | `tsc -b`; `npm run lint`; `npm run build` | Clean; clean; passed with the existing large-chunk warning |
| Affected frontend unit files | `node --test tests/clearance-phase3.test.mjs tests/student-onboarding.test.mjs tests/student-fees.test.mjs tests/corrections.test.mjs tests/dashboard-navigation.test.mjs tests/session.test.mjs tests/financial-reports.test.mjs` | **86/86 passed**, including the four new INT-02 parser cases. The first run of the new clearance cases had one failure from an over-broad assertion in the test (below). |
| Clearance browser file | `node --test --test-concurrency=1 tests/browser/clearance-phase3-errors.test.mjs` | First run 12/14: two failures in the new test code (below). After the corrections, **14/14 passed on two consecutive runs**, including the four INT-02 cases. |
| Other affected browser files | `node --test --test-concurrency=1 tests/browser/finance-ledgers-errors.test.mjs tests/browser/student-onboarding-errors.test.mjs tests/browser/student-dashboard-boundary-errors.test.mjs` | **28/28 passed** |
| Whitespace | `git diff --check` on the changed paths; trailing-space search of the new files | Clean (Git printed line-ending notices only); clean |

`test_int02_reconciliation` covers:
- **Reconciliation:**
  - a reversal before any Treasurer approval changes no clearance;
  - a reversal after the Treasurer approval withdraws only that approval. Student, subject and departmental approvals, the receipt and the payment are kept, and replaying the same idempotency key changes nothing;
  - a reversal after completion withdraws the Treasurer and final approvals and the approved final request, returns the clearance to Uncleared and marks completion 1 invalid. The current document is not downloadable; the completion 1 document renders from its own approvals with `valid` false;
  - a pending final request is kept, but its approval is refused with `settlement_required` (also the queue blocker) until the fee is settled again;
  - Closed semesters reconcile like Active ones.
- **Recovery:**
  - The processing Treasurer is resolved again. A missing signature (`signature_required`), then missing consent (`consent_required`), leaves the payment recorded with no other Treasurer substituted.
  - A corrected single payment by another Treasurer is signed by that Treasurer.
  - Several valid payments resolve to the Default Treasurer.
  - A new final request (attempt 2) needs an explicit Chairperson approval and records completion 2. Completion 1 stays invalid and readable.
- **INT-03:**
  - A reversal after a later enrollment keeps that enrollment, its subjects and fee snapshot. It records the later participation and flags the clearance (`previous_correction_required`).
  - Finalization re-evaluates and refuses when the previous clearance was invalidated after the wizard started.
- **Concurrency (real threads on MySQL):**
  - A reversal racing the final approval always succeeds and never leaves a valid clearance or completion behind. The approval either commits first and is withdrawn, or is refused with `settlement_required`.
  - Two concurrent reversals of one payment give one reversal and one `already_reversed`. Concurrent recovery runs never duplicate a sign-off.

`test_int02_migrations` covers:
- the fresh install: every new column, foreign key, UNIQUE and CHECK constraint, each refused by MySQL itself;
- the populated upgrade: rollback to 0007 and forward with no pre-existing row changed, a backfilled completion identical to the one the service records, and the same rendered document;
- the rollback refused before any DDL once a reversal is reconciled.

The frontend cases cover:
- **Parsers:** the correction and completion fields, rejected when inconsistent; an historical document whose `downloadable` must equal `valid`; the monitoring correction fields without reasons; and the onboarding `correction_required` flag, refused on a Cleared clearance.
- **My clearance in the browser:**
  - "Correction required" and the notice with the reversal reference;
  - the completion history, and the completion 1 viewer with two `aria-hidden` NOT VALID marks in the receipt's red on white, outside the approved document;
  - Download PDF and Print disabled, no print copy, and focus returned on Escape;
  - only the completion's own approvals fetched, and nothing sent.
- **My organizational fee** explains the reversal and opens My clearance.
- **Monitoring:**
  - the `correction` filter, the row badge and the count;
  - the read-only detail with the reversal reference and completions, no images and no actions.
- **Appearances:** the invalid completion viewer in six appearances × four widths, with AA contrast and the mark's colours unchanged.

### Defects found and corrected

| Defect | Correction |
| --- | --- |
| A recovery test expected `consent_required`, but the replacement Treasurer had no saved signature, so the server correctly answered `signature_required`. | The test now expects `signature_required`, adds the signature, then expects `consent_required`. |
| A test read the onboarding status without the Student's selected-role context. | It reads it in the Student scope. |
| Importing `Phase3ConcurrencyTests` by name made the runner discover and run it a second time. | The test module is imported instead. |
| `Phase3MigrationTests` and `AdviserSnapshotMigrationTests` pinned the pre-0008 `clearance_requests` schema: the column set, the constraint name, and `SELECT *` snapshots compared across a rollback. | The column set adds `invalidated_at` and the constraint is `cl_request_state_v2`. The snapshot names the columns that existed before 0007, as its docstring states. Every other assertion is unchanged. |
| A frontend unit assertion searched the whole serialized body for `reason"`, which legitimately appears in requirement rows. | It checks that no reconciliation record has a `reason` field, which was its intent. |
| The new browser fee case opened `view=my-fees`; the view is `my-payments`. Adding the reversed row to the shared synthetic monitoring server changed the existing CL-08 case's totals. | The case uses `my-payments`. The reversed row is opt-in for the INT-02 case only, so the CL-08 case sees its original data. |

No application defect was found. The following are deferred to INT-04 and not claimed here:
- the full backend, frontend unit and browser suites;
- real-stack verification;
- the complete migration rehearsal (`signatures.0002`, `clearance.0003`–`0008`, `finance.0003`–`0007`);
- backup and restoration;
- security and dependency audits;
- physical printing.

## WF-07 FIN-08 implementation checks, 10 December 2026

**Status: Implementation complete. Consolidated verification is deferred to INT-04.** FIN-08 adds Reports → Financial reports: the Collection, Expense, Revenue and Transaction reports, the Financial summary and Student payment history, each with a preview, a PDF download and printing. The work is uncommitted and default-off. It is controlled by `WORKSPACE_FINANCE_REPORTS_ENABLED`, which also needs the FIN-03 to FIN-06 switches.

Only the essential checks were run, as the testing schedule requires. Every backend check used a disposable MySQL 8.4.13 instance and synthetic accounts. The owner's `ctug_workspace` database, settings, credentials and keys were not used. FIN-08 has no migration.

| Check | Command | Result |
| --- | --- | --- |
| System check and migration drift | `manage.py check`; `makemigrations --check --dry-run` | No issues; no changes detected |
| `test_reports`, first run | `manage.py test apps.finance.test_reports …test_routes_are_classified_staff_and_exist` | 19 of 20 passed. One failure was in the test code; it is corrected below. |
| Focused backend tests | `manage.py test apps.finance.test_reports apps.finance.test_financial_operations.FinanceHTTPTests.test_routes_are_classified_staff_and_exist apps.academic.test_student_dashboard_boundary` | **33/33 passed** in 73 s: `test_reports` 20, route classification 1, `test_student_dashboard_boundary` 12 |
| Contract fixture | `test_reports.ReportsHTTPTests.test_http_bodies_for_the_frontend_contract_fixture` with `CTUG_REPORT_CONTRACT_OUT` | Passed. It wrote `frontend/tests/fixtures/financial-reports.json`, the real HTTP bodies for both modes (synthetic accounts only). |
| Type check and lint | `tsc -b`; `npm run lint` | Clean. Lint was clean after one correction (below). |
| Build | `npm run build` | Passed, with the existing large-chunk warning. No frontend `.env` file exists, so every switch stays off in the build. |
| New frontend unit file | `node --test tests/financial-reports.test.mjs` | **12/12 passed.** The first run had one failure, a wrong query-order expectation in the test. |
| Affected frontend unit files | `node --test tests/financial-reports.test.mjs tests/clearance-phase3.test.mjs tests/dashboard-navigation.test.mjs tests/session.test.mjs tests/corrections.test.mjs tests/financial-operations.test.mjs tests/cash-payments.test.mjs tests/student-fees.test.mjs` | **89/89 passed**, including the new `reports` session-hint case |
| New browser file | `node --test --test-concurrency=1 tests/browser/financial-reports-errors.test.mjs` | **7/7 passed on three consecutive runs** after the corrections below |
| Whitespace | `git diff --check` on the changed paths; trailing-space search of the new files | Clean; clean |

`test_reports` covers:
- **Calculations** (synthetic ledger: one payment reversed and corrected, one expense reversed and corrected, one revenue entry reversed):
  - collections net ₱400.00, other revenue ₱1,000.00, expenses ₱495.25 and net cash inflow ₱904.75, each counted once;
  - a school-year scope that matches the semester scope;
  - dates that change activity but never the current position (₱900.00 assessed, ₱400.00 paid, ₱500.00 outstanding);
  - collection groups, rows, filters and the ledger check;
  - reversed entries listed with their reversal;
  - an 11-row chronological journal that matches the summary;
  - Student payment history with every receipt;
  - a stable content fingerprint;
  - strict per-report filters;
  - oversized reports refused, not truncated;
  - nothing written.
- **Authorization:**
  - the Advisor's aggregate and redacted projection;
  - eligible contexts only, with every required code;
  - Explicit Deny of any required code refuses the report;
  - the switches and the `reports` service fail closed;
  - options and the student lookup.
- **HTTP:**
  - 200 with `no-store`;
  - 400 for any filter a report does not accept;
  - 404 for an unknown report;
  - 405 for a CSRF-valid POST;
  - the session hint;
  - the Advisor refused Student payment history and the lookup;
  - Student, Admin and anonymous clients refused;
  - 503 with the switch off;
  - `report_too_many_rows` as a field error.
- **Readiness:** `fin_reports` passes with the canonical bindings and names each gap.

`financial-reports.test.mjs` parses every real body for its type and mode. It also covers:
- refusal of a body for another type, and of any private field in an Advisor body;
- refusal of totals that do not reconcile and of a "cash on hand" inflow;
- acceptance of a negative net cash inflow;
- per-report query filters;
- no request while the switch is off;
- the navigation gate;
- exact signed pesos;
- pagination of 200 random reports (every row exactly once, headers repeated, totals kept with the last rows, no page overfilled);
- the bounded 216 × 330 mm PDF writer.

The browser file uses the real report bodies. It covers:
- the Treasurer summary: preview, a PDF of 216 × 330 mm pages, and one re-request before export;
- a 1,200-record journal split over pages: every record once and in order, nothing clipped, one PDF page per report page;
- printing only the report pages on the named page;
- a report that changed after its preview is replaced rather than downloaded;
- the Advisor's redacted reports;
- error and validation states;
- six appearances × four widths for the form and the viewer, with WCAG AA text contrast and white paper.

### Defects found and corrected

| Defect | Correction |
| --- | --- |
| The route test sent a POST without a JSON body and received 415, not the 405 it checks. | It now uses the shared CSRF-valid `post()` helper. |
| `ReportDocument.tsx` exported helpers and a hook beside its components (lint `react-refresh/only-export-components`). | The text helpers moved to `reportText.ts`, and the layout hook became the `ReportMeasure` component. |
| Closing the viewer left focus on the page body: the Generate button is disabled while a report is generated, so it was not focused when the dialog opened. | The viewer now returns focus to the Generate button (`returnFocus`), and the form sets `aria-busy` while generating. |
| The PDF file name repeated the title ("Financial-report-Financial-summary-…"). | The name is now "<report title>-<period>-<date>.pdf". |
| Browser test timing: the report tabs were read before the options loaded, and one locator matched two elements. | The tests wait for the tabs and scope the locator. |

### Browser runs not counted

- One run failed two cases with `net::ERR_NETWORK_CHANGED` on `127.0.0.1` module loads, a Windows network change during the run.
- One appearance check read 1.64 contrast on a tab label. The pointer, left at an earlier click position, hovered the tab after a viewport resize, and the probe read a colour mid-transition. The sweep now parks the pointer before each measurement. The contrast assertion is unchanged.
- Neither run is counted. The three runs counted above passed completely.

No unresolved defect was found. The following are deferred to INT-04 and not claimed here:
- the full backend, frontend unit and browser suites;
- real-stack verification;
- migration rehearsals;
- security and dependency audits;
- physical printing.

## WF-06 Phase 3 targeted remediation, 10 December 2026

**Result: PASS.** The owner directed three corrections before Phase 4. All three are implemented and verified:
- the Student default binding of `clearance.signatures.self.manage`;
- audited Class Adviser reassignment;
- historical clearance integrity.

The Phase 3 regression was repeated on the corrected code: backend, frontend, browser, real-stack, migration, PDF and print, audits and diff checks. Progress stays at 16/22 (72.73%), and Phase 4 has not started.

Every backend, migration and real-stack check used a disposable MySQL 8.4.13 instance. Each had its own data directory, port and generated credential, and the runner verified each one before use. `ctug_workspace` was not read, migrated, provisioned or seeded. Accounts are synthetic. Nothing was committed, pushed, merged, deployed or activated. The owner's local launcher stayed running throughout and was not touched: Django `runserver` with its reloader processes, Vite on 5173 and the outbox worker.

### Corrections

| Item | Implementation |
| --- | --- |
| **1. Student signature permission** | The owner-approved Student default binding of the existing ordinary code `clearance.signatures.self.manage`:<br>• a pinned canonical amendment, `catalogue/canonical_default_bindings.json`, with its SHA-256 and binding set fixed in code and validated in `catalogue/canonical.py`;<br>• the pinned HDAC v2.7 catalogue, its digest and the owner's authorization record are unchanged, and no permission code is added;<br>• `canonical_configuration()` gives 99 permissions and 113 bindings; `bootstrap_workspace` and `scripts/sql/workspace_seed.sql` (regenerated, +1 statement) provision the same rows;<br>• MT-04 readiness and the MT-03/MT-04 provisioner accept the canonical Student binding without requiring it. |
| **2. Class Adviser reassignment** | A section adviser change moves that section's unfinished Class Adviser requirements, and their Pending requests, to the replacement in the same transaction. This applies in Academic Configuration and in the Django Superuser administration.<br>• **Replacement:** taken from the section record. Clearing the adviser leaves the work unassigned. If the replacement is the clearance's own Student, that requirement stays unassigned.<br>• **Scope:** Closed semesters move; Archived semesters never do. Signed requirements, approvals, signer names, signature versions and decided requests are never touched.<br>• **Audit:** each change that moves work records `clearance_class_adviser_changes` (previous adviser, replacement, actor, role context, time). It also records one transfer row per requirement naming the request carried over.<br>• **Reuse:** the departmental transfer architecture is reused; departmental transfers now record the carried-over request too.<br>• **Serialization:** the academic service lock serializes adviser changes with clearance requests and decisions. UNIQUE(requirement, adviser_change) and in-place updates prevent duplicates.<br>• **Unmigrated databases:** the transfer is dormant on a database without `clearance.0007`, such as `ctug_workspace` today, so the active Academic Configuration keeps working there. |
| **3. Historical clearance integrity** | Inspection of `clearance/student.py` and the models found:<br>• **Already immutable:** subject codes and titles (locked once a class uses them, including in the framework administration); a referenced section's identity; signer names of approvals since `clearance.0006`; bound signature versions with their SHA-256. Completed clearances are never transferred.<br>• **Mutable:** the Student's name and CTU-G ID (account and profile administration); a course code referenced only through participations (`course_in_use` does not count participations); signer names of approvals before `clearance.0006`.<br>• **Correction:** the completing final approval captures `clearance_document_snapshots` with only those values, atomically. Cleared documents and the Cleared My clearance header render from it.<br>• **Earlier completions:** clearances completed before `clearance.0007` get an `upgrade` snapshot, labelled as such. No evidence is fabricated or overwritten. |

### Checks

| Check | Command | Result |
| --- | --- | --- |
| Focused permission and provisioning | `apps.clearance.test_phase3_remediation.StudentDefaultBindingTests`, `apps.access_control.test_bootstrap_workspace`, `test_mt03_activation_readiness`, `test_v26_ordinary_delegation` | Passed in the focused runs and in the final full run. Default Student permissions only: no account or role grant is injected (the Phase 3 tests' `grant_student_manage` was removed). |
| Provisioning parity | `test_bootstrap_workspace` (6 tests) | Django and SQL provisioning reconcile identical rows: 99 permissions and 113 bindings, with the Student binding `(Student, active, granted_by NULL)` in both. The local-development foundation is unchanged at 94 permissions and 102 bindings. |
| Class Adviser reassignment | `ClassAdviserReassignmentTests` (5) | Transfer with audit; completed approval and evidence unchanged; previous adviser refused (404) and removed from the queue; the replacement approves; clearing and reassigning; Closed moves and Archived is protected; the framework administration path; service guards and database uniqueness. |
| Class Adviser concurrency | `ClassAdviserConcurrencyTests` (2) | Previous adviser's approval against a replacement (one serial outcome, never both); two changes from one version (one wins, the other `stale_version`); a Student request against a change (exactly one Pending request, owned by the current adviser). |
| Historical preservation | `HistoricalDocumentTests` (3) | After changes to the name, CTU-G ID, course code, signatory names, departmental appointments, class adviser and every signature, the document payload, Cleared header, requirement rows and every bound signature image are identical. Section and subject edits are refused `in_use`. An in-progress document still follows current records. |
| Migrations, fresh and populated | `apps.clearance.test_phase3_remediation_migrations` (2), `apps.clearance.test_phase3_migrations` (2) | **Fresh:** tables, keys and every new CHECK and UNIQUE constraint enforced by MySQL.<br>**Populated:** rollback and forward with no pre-existing row changed; the upgrade snapshot reproduces the same document; an adviser change on the 0006 schema succeeds and moves nothing; rollback refused before DDL while adviser changes or completion snapshots exist. |
| Phase 2 migration rehearsal | `python scripts/rehearse_fin0307_migrations.py` | **Passed** in 21.9 s: `finance.0002` → `0007` preserved three obligations and refused the rollback |
| Full backend regression | `manage.py test` in eight isolated groups (182 modules) | **First run:** 2,895/2,896. The one failure, `test_v26_ordinary_delegation`, expected a Student binding to be foreign; it was updated for the approved binding, and that group reran 410/410.<br>**Final run, on the final code:** **2,896/2,896 passed**, none skipped: other-1 368, other-2 222, accounts-1 409, accounts-2 313, access-1 424, access-2 410, access-3 398, access-4 352. |
| Migration drift and system check | `makemigrations --check --dry-run`; `manage.py check` | No changes after `clearance.0007`; no issues (both on the final code) |
| Schema DBML | `apps.academic.test_schema_reconciliation` with `CTUG_SCHEMA_DBML_OUT` | 2/2 passed. `full_schema.dbml` §8 regenerated: 42 implemented tables, adding `clearance_class_adviser_changes` and `clearance_document_snapshots`. |
| Frontend unit suite | `npm test` | **398/398 passed** |
| Lint, type check and build | `npm run lint`; `npm run build -- --outDir <scratch>` (`tsc -b && vite build`) | Clean. The build passed with the existing large-chunk warning; the shared `dist/` was not touched. |
| Phase 3 browser cases (PDF and print) | `node --test tests/browser/clearance-phase3-errors.test.mjs` | **11/11 passed** in 57.6 s. 5, 9 and 16 subjects: identical copies, Legal PDF within 3 mm margins, print on Legal. Evidence: `evidence/2026-12-10-phase3-remediation/browser/`. |
| Full browser suite, serial | `npm run test:registration-ui` (35 files) | **299/299 passed in one complete run** (1,140 s), with none failed, cancelled or skipped. See *Browser timeouts*. |
| Real stack, Phase 3 | `python scripts/verify_phase3_live.py <evidence>` | **1 test, eleven phases passed** in 103.8 s on the final code (78.7 s on the first passing run). The ten phases of the Phase 3 regression pass unchanged, with the Student acting on default permissions only. An eleventh phase repeats the completed document after later changes; see *PDF and print consistency*. |
| Real stack, Phase 2 | `python scripts/verify_fin0307_live.py` | **1 test, four phases passed** in 40.3 s. Payment, expense and revenue corrections are unchanged, and no receipt changed after the Student's previews, PDFs and prints. |
| npm audit | `npm audit --json`; `npm audit --omit=dev --json` | Zero advisories at every severity, 222 dependencies |
| Python audit | `pip-audit --no-deps --disable-pip -r <pip freeze --all of the isolated runtime>`; `pip check` | Zero known vulnerabilities across 17 packages, with no skips; no broken requirements |
| Whitespace | `git diff --check`; trailing-whitespace and conflict-marker scan of the new files | Clean |

**PDF and print consistency.** The real-stack check now ends with an eleventh phase, after the historical changes. The Student signs in with the changed CTU-G ID, then views, downloads and prints the completed clearance again. Compared with the first rendering:
- the document record (the one response both copies, the PDF and the print render from) is identical;
- every bound signature image is identical (SHA-256);
- the preview and print text are identical, contain the captured name and CTU-G ID, and contain none of the later values;
- the download name, the PDF page images (SHA-256), the signature ink of all 16 drawings and the two copies' ink are identical.

The downloaded PDF and the print screenshot are byte-identical files. The browser's print PDF differs only in its creation and modification timestamps (4 to 6 bytes, depending on the run). Evidence: `evidence/2026-12-10-phase3-remediation/real-stack/` (`p3-live-document-*` and `p3-live-document-history-*`).

### Browser timeouts

The four earlier failures (Phase 3 regression, 10 December):
- each was a mid-file test using the shared `scene()` harness;
- each timed out at its first 30-second wait for an element that renders at once, with no Vite error;
- they ran with 2.6 GB free memory and the user's browser open.

During this remediation's backend regression, free memory fell to 0.4 GB, which shows how much the parallel MySQL and Django runs load this machine. The earlier logs had no page-side diagnostics, so their cause could not be proven.

Investigation:
- **Diagnostics added.** `scene()` (`registrationHarness.mjs`) now attaches page errors, console errors, failed and still-pending requests, renderer crashes, elapsed time and the URL to a failing test. The real-stack driver's sign-in does the same. No assertion, wait or timeout changed.
- **Controlled run.** The browser suite ran alone. No other test process was running (checked: only the owner's launcher, the MySQL services and an unrelated desktop application's Node runtime), and the backend regression had finished. Free memory was 2.4 GB at the start and 1.9 GB at the end.
- **Result.** One complete run passed 299/299. The four earlier failures took 1.1–14.0 s each. No timeout recurred.
- **Conclusion.** Not reproduced under controlled conditions. The evidence is consistent with machine load, not an application defect, but the cause remains unproven. No separate runs were combined: the result is a single complete run.

The diagnostics did find a different, deterministic failure in the Phase 3 real-stack check: the ninth sign-in (the School Admin's) was refused `429 too_many_attempts` by the per-address budget of 8 sign-ins per minute. The run is faster now and signs in eleven times. The script now resets the in-process throttles before each phase, as `verify_mt03_v27_live.py` already does ("throttles are per run, never shared with a real environment"). The production throttle is unchanged.

### Defects found and corrected

| Defect | Cause | Correction |
| --- | --- | --- |
| **Remediation design: an adviser-only account could no longer be deleted.** `test_academic_configuration` (`test_deleting_the_adviser_account_keeps_the_class_section_and_its_audit`) failed with `ProtectedError`. | The first design recorded every adviser change with `PROTECT` foreign keys, even when no clearance work moved. | `clearance_class_adviser_changes` is written only when work moves. Every section change stays audited by Academic Configuration. |
| **Remediation design: the active local Academic Configuration would fail on `ctug_workspace`.** | That database has `clearance.0002` only. The transfer query reads Phase 1 to 3 columns and tables it does not have. | The transfer is dormant until `clearance.0007`'s table exists. Shown on a database rolled back to 0006. |
| Readiness tests treated the Student binding as foreign | `test_mt03_activation_readiness` and `test_v26_ordinary_delegation` used Student as their example of a foreign binding. | Updated for the approved canonical binding. The foreign-binding refusal is still tested with Technical Super Admin and SSG Advisor. |
| Real-stack sign-in throttled (test environment) | See *Browser timeouts* | Per-phase throttle reset in the script |
| Test-side errors in the new tests | A `TestCase` always runs inside a transaction (so its outside-transaction guard moved to a `TransactionTestCase`); a race branch read the wrong field; diagnostics appended to `message` were not printed | Each corrected without weakening an assertion |

### Limits and items for the owner

- **Owner's database.** `ctug_workspace` does not have `clearance.0003` to `0007`, `finance.0003` to `0007` or `signatures.0002`. Migrating it is the owner's INT-05 step. Provisioning the canonical Student binding there is part of the same step, through one of:
  - the full canonical `bootstrap_workspace`;
  - the SQL seed;
  - an audited v2.7 role-permission grant by the Technical Super Admin.
- **Owner's launcher.** The owner's running local launcher uses this working tree. Phase 1 to 3 code that needs those migrations was not tested against `ctug_workspace`.
- **Live views.** Monitoring and the review queues identify the Student by current records. Only the completed document and the Cleared My clearance header are historical.
- **Upgrade snapshots** capture the records current at the upgrade, not at completion. They are labelled `upgrade`.
- **Independent review.** The canonical amendment is the owner's approval. Independent review of the catalogue (v2.1 to v2.7) stays OPEN.
- **Evidence.** The new evidence folder is 12 MB. Whether to commit it is the owner's choice.
- **Physical printing.** Physical printer verification remains an INT-06 manual acceptance item.
- **Phase 4 not started.** Payment reversal and completed-clearance reconciliation (INT-02), FIN-08 and INT-03 are untouched.

## WF-06 Phase 3 consolidated regression, 10 December 2026

**Result: PASS, with one qualification.** Neither complete run of the full browser suite finished without a timeout. Each timeout was in an unchanged Phase 1 or Phase 2 test, and none repeated (see *Browser timeouts*). CL-03 to CL-08 passed the consolidated regression that the Phase 3 testing schedule deferred to this point, as did the existing Phase 1 and Phase 2 functionality. Every task had essential checks only at implementation.

Every backend and real-stack check used disposable MySQL 8.4.13 instances. Each instance had its own data directory, port, generated credential and `test_` or `finrun_` database, and was verified before use. `ctug_workspace` was not read, migrated, provisioned or seeded. Accounts are synthetic. Nothing was committed, pushed or activated.

The real-stack check found one **application defect** in the Phase 2 file routes, described below. It is corrected, and every check in the table ran on the corrected code.

| Check | Command | Result |
| --- | --- | --- |
| Full backend regression | `manage.py test` in eight isolated groups (180 modules) | **2,881/2,881 passed** on the final code, none skipped:<br>other-1 355, other-2 220, accounts-1 409, accounts-2 313, access-1 424, access-2 410, access-3 398, access-4 352.<br>The first run (below) is recorded with its failures. |
| Corrected file routes | `apps.clearance.test_phase3_clearance`, `apps.finance.test_cash_payments`, `test_student_fees`, `test_expenses`, `test_revenue`, `apps.signatures.test_mt04_signatures` | **99/99 passed** in 849 s. With the correction disabled, the same modules failed **7 tests, each with `406 not_acceptable`**, one or more per file route. |
| Full frontend unit suite | `npm test` | **398/398 passed** |
| Lint, type check and build | `npm run lint`; `npm run build` (`tsc -b && vite build`) | Clean. The build passed with the existing large-chunk warning. |
| Phase 3 browser cases | `node --test tests/browser/clearance-phase3-errors.test.mjs` | **11/11 passed** in 91 s. See *Phase 3 browser cases* below. Evidence is in `evidence/2026-12-10-phase3/browser/`. |
| Full browser suite, serial | `npm run test:registration-ui` (35 files) | Two complete runs on the final code:<br>• **298/299** in 1,172 s;<br>• **296/299** in 1,309 s.<br>None were cancelled or skipped. The four failures do not overlap, so **every one of the 299 tests passed in at least one complete run**. Every file with a failure then passed alone. Every Phase 3 and finance case passed in both runs. |
| Real stack, Phase 3 | `python scripts/verify_phase3_live.py docs/testing/evidence/2026-12-10-phase3/real-stack` | **1 test, ten phases passed** in 103 s, through the production build, Django and a disposable database. See *Real-stack phases* below. |
| Real stack, Phase 2 | `python scripts/verify_fin0307_live.py` | **1 test, four phases passed** on the final code. The payment was reversed and corrected, the expense reversed and corrected, and revenue recorded. The SSG Advisor and Student phases changed no finance record, and every stored receipt is unchanged after the Student's previews, PDFs and prints. Phase 2 behaviour is preserved. |
| Migration rehearsal, Phase 3 | `apps.clearance.test_phase3_migrations` (in the full run) | **2/2 passed.** See *Phase 3 migration tests* below. |
| Migration rehearsal, Phase 2 | `python scripts/rehearse_fin0307_migrations.py` | **Passed** with the Phase 3 migrations present. `finance.0002` → `0007` in one step preserved three obligations (one settled at ₱0.00) and served every Phase 2 operation. The rollback was refused without change. |
| Migration drift and system check | `makemigrations --check --dry-run`; `manage.py check` | No changes after `clearance.0006` and `signatures.0002`; no issues |
| Schema DBML | `apps.academic.test_schema_reconciliation` with `CTUG_SCHEMA_DBML_OUT` | 2/2 passed. `docs/database/full_schema.dbml` §8 regenerated: 40 implemented tables, now including `clearance_requests` and `signature_signing_consents`. |
| Provisioning parity | `apps.access_control.test_bootstrap_workspace` (in the full run) | Django and SQL provisioning reconcile identical canonical rows: 99 permissions and 112 bindings, unchanged from Phase 2. Phase 3 reuses canonical v2.7 codes and adds none. |
| Concurrency | `Phase3ConcurrencyTests` and the Phase 2 concurrency tests (in the full run) | Simultaneous requests, decisions and automatic signing runs never duplicate. Payments, reversals and corrections post once. |
| Security | Phase 3 HTTP tests; the real-stack refusals; static review | See *Security* below. |
| npm audit | `npm audit --json`; `npm audit --omit=dev --json` | Zero advisories at every severity, 222 dependencies |
| Python audit | `pip-audit --no-deps --disable-pip -r <pip freeze --all of the isolated runtime>`; `pip check` | Zero known vulnerabilities across 17 packages, with no skips; no broken requirements |
| Whitespace | `git diff --check`; a trailing-whitespace and conflict-marker scan of the 113 untracked text files | Clean |

**Phase 3 browser cases.** The 11 tests cover:

- **My clearance:** Request clearance, Request again for one rejected requirement, the in-progress preview, archived periods, and the unsettled fee linking to My organizational fee and back.
- **CL-03 documents (5, 9 and 16 long subjects):** see *Rendered documents* below.
- **Consent, reviews and monitoring:** CL-04 consent; the CL-06 Subject queue with stale batch items; the CL-06/07 Departmental and Advisory queues and the Chairperson's final approval; reviews without decisions or without a saved signature; CL-08 monitoring.
- **Appearances:** six appearances × 360, 768, 1024 and 1440 px, with AA contrast and no overflow.

**Real-stack phases.** The ten phases, in order:

1. **Treasurer:** consent given in My signature. A single valid full payment signed the Treasurer line as the processing Treasurer.
2. **Treasurer:** the signed receipt OR-P3/0001 shows the stored signature on both copies (`Accept: image/png` 200).
3. **Student:**
   - consent signed the Student line at once;
   - one Request clearance submitted five manual requirements;
   - the in-progress preview shows two signatures and offers no PDF or print;
   - refusals: another Student's clearance, document and request 404; no CSRF 403; monitoring, reviews and decisions 403.
4. **Instructor:** MATH 101 rejected with remarks (Reject is disabled until remarks are entered); IT 101 approved; another signatory's request 404.
5. **Student:** requested MATH 101 again; only that requirement was sent.
6. **Instructor:** the second attempt approved in an explicit one-item batch.
7. **Department Chairperson:** approved the automatic final request; the clearance is Cleared with that approval as its final sign-off. A repeated approval returns 409.
8. **Student:** the completed document, with eight recorded signatures on both copies; the PDF on one Legal page within 3 mm margins; print on Legal.
9. **School Admin:** monitoring with no images or actions. A decision returns 404; the Student's document returns 403.
10. **My clearance switch off:** 503, and the view is hidden.

The database checks confirm every outcome above. The read-only phases changed no clearance, signature, consent or finance record.

**Phase 3 migration tests.** The two tests cover:

- a fresh install, with the tables, keys and enforced constraints of `signatures.0002` and `clearance.0006`;
- a populated upgrade of real Phase 1 and 2 records, through the Phase 3 services. Every rollback is refused while consent, request or approval evidence exists. The records are preserved.

**Security.** These checks passed:

- every route is classified and gated; POST without CSRF is 403;
- another Student's clearance, document, signature image or request is 404;
- wrong role contexts are refused;
- School Admin monitoring has no decision route and returns no images;
- file responses are `no-store`, `nosniff`, sandboxed and same-origin.

No Phase 3 view is CSRF-exempt or overrides authentication. The clearance client uses no browser storage and no raw HTML.

### First runs

- **Full backend, first run:** 2,879/2,881 tests passed. The two failures were subtests of `apps.accounts.test_framework_admin` (`test_all_implemented_models_are_registered_and_visible`), one for `ClearanceRequest` and one for `SigningConsent`. They are corrected (see the defects table). Every group was then rerun on the final code: 2,881/2,881.
- **Full browser suite:** both complete runs used the final code; see the table and *Browser timeouts*.

### Browser timeouts

Each failure timed out at the first wait of its test, before any action. In each case, an element that normally renders immediately never appeared:

| Run | Test (file) | Waiting for |
| --- | --- | --- |
| 1 | bulk approval confirms the selected count… (`applicant-approval-errors`) | the applicant table |
| 2 | hero and login entrances run once… (`appearance-layout-errors`) | the entrance animations to end (149 s in total) |
| 2 | six appearances and four viewport widths… (`financial-management-errors`) | the "Semester position" heading |
| 2 | another tab switches to Sign in required… (`logout-errors`) | the Sign out button |

The same tests passed in the other run, and their files passed alone: `applicant-approval-errors` 18/18 three times, `appearance-layout-errors` 6/6, `financial-management-errors` 11/11 and `logout-errors` 8/8.

The failing tests cover the public home page, registration review, the financial overview and sign-out.

Phase 3's changes to shared frontend code are:

- navigation and session wiring for its new views;
- the `clearance.css` import, scoped to `.ctug-clearance`, its viewer and its print root, with global rules only in print. `receipt.css` came with Phase 2.

The Vite log records no error at any of the four failures. The only module fetch error in both logs is deliberate: the test "a failed deferred route reports recovery…" forces it, and it passed.

The machine had about 2.6 GB of 15.7 GB memory free, with the user's own browser open. Phase 2 recorded the same kind of stall under load. No test was changed to obtain these results.

### Rendered documents (CL-03)

Each check renders the preview and the print output, and parses the downloaded PDF's pages and images. Evidence for each case is in `evidence/2026-12-10-phase3/browser/`: `-download.pdf`, `-print.pdf`, `-print.png` and `-check.json`.

| Subjects | Download PDF | Browser print | Checks |
| --- | --- | --- | --- |
| 5 | 1 Legal page (612 × 1008 pt) | 1 page | Sheet 911.7 px of 1,321.9 px capacity. Nine rows, five filled. |
| 9 | 1 Legal page | 1 page | Nine rows, all filled |
| 16, with long titles and names | 2 Legal pages | 2 pages | The page cut falls on a row boundary; no row or signatory block is split. |

Every case also confirmed that:

- the two copies are identical, from one record;
- the geometry matches the specification: 8.5 pt Times New Roman, 4 mm padding, columns 13/50/22/15 %, white paper;
- nothing is clipped, and the preview and print heights match;
- every signature is drawn in both copies, with no stray ink outside the images;
- the copies' ink matches within 3 % (observed within 1 %);
- every page lies within the 3 mm margins;
- print uses the named `@page clearance-legal` (Legal, 3 mm) and hides the dashboard.

The real-stack PDF (2 subjects) is one Legal page with all 16 signature images drawn.

Observations, not defects:

- The downloaded PDF does not repeat the subject table header on page 2; browser print does.
- Signature images overlay the printed names, as in the original form.

### Defects found and corrected

| Defect | Cause | Correction |
| --- | --- | --- |
| **Application (Phase 2, latent): file routes refused the browser.** Signature images on receipts and in the clearance document, and ledger evidence files, never loaded in the browser. Each route answered `406 not_acceptable`. The receipt and document then showed the printed name with a "could not be loaded" note. | The five file views inherit `renderer_classes = [JSONRenderer]` from `WorkspaceSessionAPI`. DRF's content negotiation therefore rejected the client's `Accept: image/png`, `image/jpeg` or `application/pdf` before the view ran. Backend tests sent no `Accept` header; the browser tests used simulated servers; and the Phase 2 real-stack check never signed a receipt or opened evidence. | `FileResponseNegotiation` (`apps/accounts/session_auth.py`) on the five file views ignores the `Accept` header. The file is returned as before, and errors keep the JSON body. Authorization, headers and bodies are unchanged. Tests now send the browser's `Accept` header on success and refusal. The real-stack check now signs its receipt and loads it through Transactions. |
| **Application: Dark mode darkened the clearance paper.** The dashboard's table background and cell typography matched the paper's tables, giving contrast 1.65:1 and changed row heights. | `.dashboard-app table`, `th` and `td` rules are not scoped away from documents | `css/clearance.css` resets the paper's tables (transparent background; cells inherit the paper's type). Documented in COMPONENTS.md §8d. The receipt has no tables and is unaffected. |
| **Application: new models missing from Django Superuser administration.** The first full run failed `apps.accounts.test_framework_admin` twice, once for `ClearanceRequest` and once for `SigningConsent`. Every implemented model must be registered and viewable there. | The Phase 3 models were added without admin registration. | Both are registered with the existing read-only `EvidenceAdmin`: no add, change, delete or actions, since decisions and consent happen only in the workflow. The sign-off admin now also shows the new evidence columns, read only. The framework admin tests pass 13/13. |
| Test-side errors | Ambiguous locators, waits on badge text instead of the status sentence, a print-size string (`legal` vs `legal portrait`), `page.pdf()` called after screen media was restored, a requirement status named `Unsigned` instead of `Pending`, and `[role="dialog"]` used for a native `<dialog>` | Each corrected without weakening the assertion |

### Limits and items for the owner

- All checks used synthetic data on disposable databases. Applying `signatures.0002` and `clearance.0006` to `ctug_workspace`, provisioning, and enabling any switch are separate owner-authorized steps.
- A Student's consent to automatic signing also needs `clearance.signatures.self.manage` on the Student role. That is an audited v2.7 binding change and an owner decision.
- No mechanism transfers pending Class Adviser work when a section's adviser changes.
- The evidence folder is 9.6 MB, mostly the downloaded PDFs (JPEG pages). Whether to commit it is the owner's choice.
- Physical printer verification remains an INT-06 manual acceptance item.

## WF-07 FIN-06 reversed receipt indicator, 9 December 2026

**Result: PASS. Accepted by the owner on 9 December 2026, with the wording and placement below.** This closes the FIN-06 receipt-validity item left open by the consolidated Phase 2 regression. A reversed payment's receipt showed its reversal on screen only. Its printed and downloaded copies looked like a valid receipt. The change is frontend only, uncommitted, and default-off with FIN-06. No backend code, API, migration, permission or switch changed. The owner's `ctug_workspace` database was not used.

**Change.**
- `ReceiptDocument` now takes the server's existing validity answer (`validity.reversal`), which both the Treasurer route and the Student's own-receipt route already return. For a reversed receipt, each copy (Treasurer's and Owner's) carries a REVERSED mark. The mark shows the reversal reference, its date and time (Asia/Manila) and "Not valid for the current settlement".
- `ReceiptViewer` passes the validity answer to both renderings. One is the on-screen preview. The other is the printable copy that Print and Download PDF use.
- The mark sits in the empty space left of the signature block, so no field moves and each copy keeps its height. The PDF page scale and the one-page print are therefore unchanged.
  - A first placement under the header added 74 px to each copy. The PDF image then became taller than the page box and would have been scaled to 91%. It was moved before verification.
- The mark is a plain box in the receipt's existing red (#cc0000, 5.9:1 on white) with a 2 px solid border, no rotation and no transparency. These are the only properties the in-browser PDF painter reproduces.
- Nothing stored changes: the receipt snapshot, the typed receipt number, the content and signature digests, and the payment and reversal records stay as they were. A valid receipt renders exactly as before, with no mark.
- The mark records a bookkeeping reversal only. It does not say that cash was refunded.

| Check | Command | Result |
| --- | --- | --- |
| Shared receipt check (new) | `tests/browser/receiptValidity.mjs`, used by the three files below | For each receipt opened, the check runs on three renderings. **Preview and printable copy:** both copies show the stored receipt number. A reversed receipt has exactly one mark per copy, with its text, reference, red colour, solid border, no transform and full opacity. A valid receipt has none. **Download PDF:** the file is opened, its JPEG is decoded in the page, and strong-red pixels are counted inside each mark and everywhere else. **Print:** under print media only the receipt is shown, the marks are displayed, and a screenshot of the printed receipt is counted the same way. |
| FIN-04 to FIN-07 browser cases | `node --test tests/browser/finance-ledgers-errors.test.mjs` | **6/6 passed.** **Treasurer:** the corrected receipt OR-2026/0002 is valid and unmarked. The reversed OR-2026/0001 is marked on both copies in the preview, the print and the PDF, and its fields are unchanged (₱300.00, Partial). Previewing, downloading and printing sent no write. **Student:** the same results for their own receipts, using only the owner GET routes. **Geometry:** reversed and valid receipts measure the same: copies 442 px, PDF image 1860 × 2763, print 620 × 917. **Appearances:** in six appearances at four widths, with the reversed receipt open, the mark is present and red, nothing is clipped or overflows, and every text passes 4.5:1. |
| FIN-03 browser cases | `node --test tests/browser/cash-payments-errors.test.mjs` | **7/7 passed.** Valid receipts, unsigned and signed (with the signature image), show no mark. Their PDF and print have no red outside the receipt number and the signature. |
| Other finance browser files | `node --test --test-concurrency=1` over the two files above plus `financial-management`, `semester-fees` and `student-dashboard-boundary` | **40/40 passed** in 183 s |
| Real stack, FIN-03 to FIN-07 | `scripts/verify_fin0307_live.py <evidence directory>` through the disposable runner | **1 test, four phases passed** (production build, real sign-in, Django, disposable MySQL 8.4.13). **Treasurer:** OR-LIVE/0002 is valid and unmarked. The reversed OR-LIVE/0001 is marked on both copies in the preview, the print and the PDF. Its snapshot is shown unchanged (₱300.00, Paid), with the same geometry as the valid receipt. **Student:** their own reversed OR-LIVE/0001 is marked and their own valid OR-LIVE/0002 is not, with the same geometry. The existing ownership and refusal checks still pass. **Database:** the original receipt keeps OR-LIVE/0001 and ₱300.00, and its digest verifies. The obligation has two receipts: the reversal, previews, PDFs and prints issued none. Every stored receipt (number, snapshot, content and signature digests, issue time) is identical before and after the SSG Advisor and Student phases. |
| Finance backend | `manage.py test` on the seven `apps.finance` test modules (cash payments, corrections, student fees, expenses, revenue, financial operations, semester fees) | **142/142 passed** in 512 s. These include the existing check that a reversal keeps the receipt's content, digest and number, and reports it as reversed. |
| Frontend unit suite | `npm test` | **388/388 passed** |
| Lint, type check and build | `npm run lint`; `npm run build` | Clean; passed with the existing large-chunk warning |
| System check and whitespace | `manage.py check`; `git diff --check`, plus a trailing-space scan of the changed untracked files | Clean |

**Measured ink.** The real stack gave the same figures for the Treasurer and the Student:
- **PDF (3×):** the word REVERSED is 6,627 red pixels on each copy. The whole marks are 28,022 and 27,330. There are 0 red pixels outside the receipt number and the marks.
- **Print (1×):** 730 red pixels per word, 2,725 and 2,518 per mark, 0 outside.
- **Valid receipts:** no mark and 0 red pixels outside the receipt number.

**Evidence** in `docs/testing/evidence/2026-12-09-fin06-reversed-receipt/`, from the real-stack run:
- `live-student-reversed-download.pdf`: the Student's downloaded PDF.
- `live-student-reversed-print.pdf` and `live-student-valid-print.pdf`: Chromium's print output, reversed and valid.
- `live-treasurer-reversed-print.png`: the printed receipt under print media.
- `fin06-student-reversed-receipt.jpg`: the on-screen preview.
- `live-*-ink.json`: the four pixel counts.

### Limits and items for the owner

- Copies printed or downloaded before this change carry no mark and cannot be recalled. Every copy printed or downloaded from now on carries it.
- The PDF is still an image of the receipt, as in the original design, so the mark's text cannot be selected there. Browser print keeps selectable text.
- Printing was verified with Chromium's print-media emulation and Chromium's PDF printer, not with a physical printer or other browsers' print dialogs. The owner recorded physical printer verification as an INT-06 manual acceptance item ([plan §12](../wf-6,wf-7_clearance%26finance/CTU-G_Workspace_WF-06_WF-07_Implementation_Plan.md#12-final-acceptance-checklist)).
- The mark's wording ("REVERSED", the reference, date and time, "Not valid for the current settlement") reuses the on-screen notice. The owner accepted it on 9 December 2026.

## WF-07 Phase 2 consolidated regression, 9 December 2026

**Result: PASS.** FIN-01 to FIN-07 and the existing Phase 1 functionality passed the consolidated regression that the owner's testing schedule of 8 December 2026 deferred to this point. Every backend and real-stack check used disposable MySQL 8.4.13 instances, each with its own data directory, port, generated credential and `test_ctug_registration_*` or `finrun_*` schema. The owner's `ctug_workspace` database, settings, credentials, encryption keys and signature evidence were not used, no migration was applied outside those instances, and no feature was activated. All Phase 2 work remains uncommitted and default-off.

| Check | Command | Result |
| --- | --- | --- |
| Full backend regression | `manage.py test` in eight isolated groups (178 modules) | **2,856/2,856 passed**, none skipped: other-1 332, other-2 218, accounts-1 409, accounts-2 313, access-1 424, access-2 410, access-3 398, access-4 352 |
| Full frontend unit suite | `npm test` | **388/388 passed** |
| Lint, type check and build | `npm run lint`; `npm run build` (`tsc -b && vite build`) | Clean; passed with the existing large-chunk warning |
| New FIN-04 to FIN-07 browser cases | `node --test tests/browser/finance-ledgers-errors.test.mjs` | **6/6 passed**. Payment reversal (reason required, one confirmed POST with a key), then the corrected payment naming the reversal with an empty, manually typed receipt number; a lost reversal answer retried with the same key and recorded once; an expense recorded, reversed from its details and corrected, and other revenue recorded; the SSG Advisor's redacted summaries with no names, ID numbers, receipt numbers, reasons, descriptions or actions; the Student's own fee with the reversed payment listed and not counted and only the owner routes requested; six appearances × four widths on Transactions → Organizational fees, Expenses and My organizational fee (72 measurements, AA contrast, no overflow). |
| Full browser suite, serial | `npm run test:registration-ui` (34 files) | **288/288 passed** in 959 s, none failed, cancelled or skipped. The first run (below) is recorded with its failures. |
| Real stack, Phase 2 | `python scripts/verify_fin0307_live.py docs/testing/evidence/2026-12-09-phase2/real-stack` | **1 test, four phases passed** through the production build, Django and a disposable database. Treasurer: ₱300.00 payment with receipt OR-LIVE/0001, reversed with its reason and corrected by ₱200.00 with OR-LIVE/0002, the reversed receipt kept and marked; ₱500.00 expense reversed and corrected by ₱450.00; ₱1,000.00 revenue; overview ₱200.00 collected, ₱450.00 expenses, ₱1,000.00 revenue, ₱750.00 net inflow. Database: attribution to FIN-T1 and the Treasurer role, links, receipt snapshots unchanged, one audit row per write. SSG Advisor: redacted summaries only; Treasurer ledgers and well-formed writes refused with 403. Student: own fee ₱300.00, paid ₱200.00, balance ₱100.00, own receipt as PDF; another student's receipt 404; staff ledger and well-formed staff writes 403; POST to the own record 405. FIN-07 switch off: 503 and the view hidden. The SSG Advisor and Student phases changed no finance record. Six screenshots are in [`evidence/2026-12-09-phase2/real-stack`](evidence/2026-12-09-phase2/real-stack/). |
| Real stack, FIN-01 and FIN-02 | covered by the Phase 1 record of 8 December 2026 | Not re-run; the full backend and browser suites cover both. |
| Migration rehearsal | `python scripts/rehearse_fin0307_migrations.py` | **Passed.** A database populated through the real onboarding service was returned to `finance.0002` (no Phase 2 table) with three obligations, one set to an approved ₱0.00 snapshot. `0003` to `0007` were then applied in one step: every 0002 column of every obligation was preserved, the ₱0.00 obligation settled without a payment, and collection settings, payments, a reversal and correction, an expense, revenue and the Student view worked on the upgraded schema. The rollback to 0002 was then refused before any change, with schema, rows, receipt digests and the reversal intact. Each migration's own populated-upgrade and rollback-guard test also passed in the full backend run. |
| Migration drift and system check | `makemigrations --check --dry-run`; `manage.py check` | No changes after `finance.0007`; no issues |
| Provisioning parity | `apps.access_control.test_bootstrap_workspace` (in the full run) | Django and SQL provisioning reconcile identical canonical rows: 99 permissions and 112 bindings. Phase 2 reuses canonical v2.7 codes and adds none. |
| Concurrency and security | the Phase 2 test modules in the full run; static review | Concurrent payments, reversals and corrections post once; CSRF, Explicit Deny, role context and switches are enforced on every route. No finance view is CSRF-exempt or anonymous; file responses are `no-store` and `nosniff`; evidence is stored in the database and has no public URL. Input format is checked before authorization, but authorization precedes any record lookup, so a refused request reveals nothing about existing records. |
| npm audit | `npm audit --json`; `npm audit --omit=dev --json` | Zero advisories at every severity, 222 dependencies |
| Python audit | `pip-audit --no-deps --disable-pip -r <pip freeze --all of the isolated runtime>`; `pip check` | Zero known vulnerabilities across 17 packages; no broken requirements |
| Whitespace | `git diff --check` | Clean |

### Defects found and corrected

No application defect was found. Each failure below was in test code, and each correction keeps the original assertion.

| Failure | Cause | Correction |
| --- | --- | --- |
| FIN-03 receipt sweep (first execution; it had been deferred): the dialog-fit check failed at one width, a different combination on each run (system solid 360 px, then dark glass 360 px). | Measured mid-transition just after resizing from 1440 to 360 px: the receipt's content was briefly 636 px wide inside its 342 px box; 600 ms later it was 342 px and the dialog's right edge (352 px) was always inside the 360 px viewport. | The sweep now waits for running CSS transitions and two animation frames before measuring. Passed three consecutive runs. |
| New FIN-04 to FIN-07 sweep: "Expenses" measured 1.09:1 in Light, solid, 360 px. | Measured mid-transition: Chromium reports the tab's intermediate background as `oklab(...)`, which the contrast probe does not parse. Settled, the background is white and every text passes. | The same settle wait before measuring. |
| New browser case, expense confirmation pattern | The pattern assumed description before amount. | Pattern follows the screen order. |
| Real-stack script (four test-side errors on early runs) | A table name, an audit check that also counted the fixture's own setup rows, an expected total that left out the extra synthetic payment added for the ownership check, and refused writes sent with empty bodies (answered 400 by input checks instead of reaching authorization). | Corrected; refused writes are now well-formed, so 403 is the authorization decision itself. |

**First full browser run.** It ran while the full backend suite and the real-stack check were using the same machine: 285/288 in 4,607 s. Three tests failed:
- the FIN-03 receipt sweep above;
- two `student-onboarding-errors` appearance tests, which timed out waiting for a heading after one test stalled for 59 minutes.

The onboarding file then passed 12/12 alone in 8 s, unchanged. The suite run on the quiet machine is the one in the table.

### Limits and items for the owner

- The rehearsal used synthetic data. A copy of the owner's database was not used, by instruction. Applying `finance.0003` to `0007` to `ctug_workspace`, and activating any switch, remain owner-approved steps.
- The receipt's print and PDF output had no "REVERSED" mark; the reversal was shown on screen only. Resolved the same day: see [WF-07 FIN-06 reversed receipt indicator](#wf-07-fin-06-reversed-receipt-indicator-9-december-2026).
- These owner decisions are still open:
  - the expense category list, evidence requirements and amount bounds;
  - free-text revenue sources;
  - the reversal reason policy (required, up to 500 characters, no minimum or fixed list);
  - the SSG Advisor's redacted field set;
  - how the collection-setting permission is coupled;
  - FIN-07's payment guidance, which names no office, schedule or deadline.
- The *Open My clearance* link appears only once Phase 3 makes My clearance live.
- **Correction, 10 December 2026.** Against the real backend, signed-receipt signature images and expense and revenue evidence files did not load: their routes answered `406` to the browser's `Accept` header. This regression covered them only with simulated servers, and its real-stack check signed no receipt. The routes are corrected and verified in the [Phase 3 consolidated regression](#wf-06-phase-3-consolidated-regression-10-december-2026).

## WF-07 FIN-07 implementation checks, 9 December 2026

**Status: Implementation complete — verification pending.** FIN-07 covers My organizational fee: a Student's own fee, payments and receipts for every semester, read only, in the selected Student context. It is uncommitted and default-off (`WORKSPACE_FINANCE_STUDENT_FEES_ENABLED`, which also needs the payments switch). Essential checks only; every backend check used a disposable MySQL 8.4.13 instance and synthetic accounts. The owner's `ctug_workspace` database, settings, credentials and keys were not used, and no feature was activated. FIN-07 adds no migration.

| Check | Command | Result |
| --- | --- | --- |
| Migration drift and system check | `makemigrations --check --dry-run`; `manage.py check` | No changes after `finance.0007`; no issues |
| `test_student_fees`, first run | `manage.py test apps.finance.test_student_fees` | 8 of 10 passed. One failure and one class-setup error, both in the test code; corrected below. |
| `test_student_fees` re-run | the same label | **10/10 passed** |
| Focused backend tests | `manage.py test apps.finance.test_student_fees apps.finance.test_cash_payments apps.finance.test_corrections apps.finance.test_financial_operations apps.finance.test_expenses apps.finance.test_revenue config.test_dev_features apps.academic.test_student_dashboard_boundary` | **143/143 passed** in 408 s: `test_student_fees` 10, `test_cash_payments` 28, `test_corrections` 20, `test_financial_operations` 32, `test_expenses` 15, `test_revenue` 13, `test_dev_features` 13, `test_student_dashboard_boundary` 12 |
| Type check and lint | `tsc -p tsconfig.app.json --noEmit`; `npm run lint` | Clean; clean after one correction (below) |
| Build | `npm run build` | Passed with the existing large-chunk warning |
| Affected frontend unit files | `node --test tests/student-fees.test.mjs tests/session.test.mjs tests/cash-payments.test.mjs tests/corrections.test.mjs` | **39/39 passed.** The new `student-fees.test.mjs` (5) covers the switch, every period with its history, a reversed payment listed and not counted, the replacement naming the payment it replaces, a zero fee settled without a payment, refusal of staff fields, inconsistent figures, a duplicate semester and any viewer other than the owner, the owner receipt and signature routes, and navigation. `session.test.mjs` adds the rule that `my_fees` and `my_receipts` arrive together or not at all. |
| Full frontend unit suite | `npm test` | **388/388 passed** |
| FIN-03 browser fixtures | `node --test --test-concurrency=1 --test-skip-pattern="six appearances" tests/browser/cash-payments-errors.test.mjs` | **6/6 passed** after the fixtures gained the FIN-06 payment and receipt fields (`obligation_id`, `reversal`, `corrects`, receipt validity, `valid_count`). The six-appearance case runs in the consolidated regression. |
| Whitespace | `git diff --check`; trailing-space search of the new FIN-07 files | Clean; clean |

`test_student_fees` covers:
- a Student sees only their own obligations, payments and receipts, and another account's receipt or signature answers 404
- a reversed payment is listed with its reversal reference and is not counted
- every period (Active, Closed, Archived) is shown, without an onboarding requirement
- the three routes are classified as historical for the Student dashboard boundary
- a constant number of queries
- selected-context and Explicit Deny checks for each code, and the switches
- the capability hints
- nothing is written
- HTTP: 200 with `no-store`, 400 on a query string, 405 on a CSRF-valid POST, receipt and signature headers, 404 for another Student's receipt, the session hints, 403 `student_context_required` from a Treasurer context, unauthenticated requests refused, and 503 with the switch off
- readiness

### Defects found and corrected

| Defect | Correction |
| --- | --- |
| The readiness test class built its synthetic world without the FIN-07 settings, so the period lookup failed in class setup. | The class now uses the same `override_settings` as the other FIN-07 classes. |
| The HTTP test sent a POST without a CSRF token and received 403, not the 405 it checks. | It now uses the shared CSRF-valid `post()` helper, so the 405 is the method refusal itself. |
| `ReceiptViewer.tsx` exported the receipt sources beside the component (lint `react-refresh/only-export-components`). | The sources moved to `receiptSources.ts`. |
| The test imported `client_for` from the wrong test module. | The import names `apps.clearance.test_departmental_appointments`. |

No unresolved defect was found. Deferred to the consolidated Phase 2 regression and not claimed: the full backend and browser suites, the FIN-04 to FIN-07 browser cases, real-stack verification, the populated migration rehearsal and the security and dependency audits.

## WF-07 FIN-06 implementation checks, 9 December 2026

**Status: Implementation complete — verification pending.** FIN-06 covers reversals of payments, expenses and other revenue, corrected entries, validity and correction history in every list and detail, and the SSG Advisor's redacted transaction summaries. It is uncommitted and default-off (`WORKSPACE_FINANCE_CORRECTIONS_ENABLED`). Essential checks only; every backend check used a disposable MySQL 8.4.13 instance and synthetic accounts. The owner's `ctug_workspace` database, settings, credentials and keys were not used, and no feature was activated.

| Check | Command | Result |
| --- | --- | --- |
| Migration drift and system check | `makemigrations --check --dry-run`; `manage.py check` | No changes after `finance.0007`; no issues |
| Focused backend tests, first run | `manage.py test apps.finance.test_corrections apps.finance.test_cash_payments apps.finance.test_financial_operations apps.finance.test_expenses apps.finance.test_revenue config.test_dev_features apps.academic.test_student_dashboard_boundary` | 132/133. One test-side failure, corrected below. |
| `test_corrections` re-run | `manage.py test apps.finance.test_corrections` | **20/20 passed** |
| Focused backend tests, final run | the same seven labels, after the frontend and payload changes | **133/133 passed**: `test_corrections` 20, `test_cash_payments` 28, `test_financial_operations` 32, `test_expenses` 15, `test_revenue` 13, `test_dev_features` 13, `test_student_dashboard_boundary` 12. The run also named a nonexistent label, `apps.access_control.test_activation_readiness`, which gave one import error and ran no test; FIN-06 readiness is covered inside `test_corrections`. |
| Schema document | `apps.academic.test_schema_reconciliation` with `CTUG_SCHEMA_DBML_OUT` | 2/2. The three reversal tables, the three `corrects_reversal_id` columns and 17 references were added to [`full_schema.dbml`](../database/full_schema.dbml); all 13 finance tables match the generated schema. |
| Type check and lint | `tsc -p tsconfig.app.json --noEmit`; `npm run lint` | Clean; clean |
| Build | `npm run build` | Passed with the existing large-chunk warning |
| Affected frontend unit files | `node --test tests/corrections.test.mjs tests/cash-payments.test.mjs tests/expenses.test.mjs tests/revenue.test.mjs tests/session.test.mjs` | **48/48 passed** after one fixture correction (below). The new `corrections.test.mjs` (7) covers the switch, reversed rows accepted in every build, refusal of malformed validity, reversals and correction links, the reversal request sent once and never retried, outcome-unknown answers, local reason checks, a corrected entry and its link, the Advisor's redacted fields only, and navigation. |
| Full frontend unit suite | `npm test` | **382/382 passed** |
| Whitespace | `git diff --check` | Clean |

`test_corrections` covers the owner's example (₱300 payment, −₱300 reversal, ₱200 corrected payment, valid collection ₱200), the receipt snapshot kept and reported as reversed, and attribution to the reversing Treasurer. It also covers resettlement to Partial or Unpaid, one reversal per entry, one replacement per reversal, and retries and reused keys. Other cases: period states (Closed allowed, Archived refused; Deactivated is not tested separately), permissions, Deny and context, valid-only totals and Overview reversals, and the Advisor's redacted summaries. It ends with HTTP and CSRF, concurrent reversals and corrections, the migration with its rollback guard, and readiness.

### Defects found and corrected

| Defect | Correction |
| --- | --- |
| The migration test compared a database row list with `[(0,)]`; the helper returns tuples. | The expected value is now `((0,),)`; the assertion is equally strict. |
| `MonitorTransactionsPanel` returned a row object where the table expects a numeric key (type check). | The key is the row's position in the page. |
| A FIN-03 frontend fixture lacked `valid_count`, which the Transactions response now always includes. | Added to the fixture; the parser still requires the field. |

No unresolved defect was found. Deferred to the consolidated Phase 2 regression and not claimed: the full backend and browser suites, a FIN-06 browser case, real-stack verification, the populated migration rehearsal and the security and dependency audits.

## WF-07 FIN-05 implementation checks, 8 December 2026

**Status: Implementation complete — verification pending.** FIN-05 covers other revenue and Transactions → Revenue. It is uncommitted and default-off (`WORKSPACE_FINANCE_REVENUE_ENABLED`). Essential checks only; every backend check used a disposable MySQL 8.4.13 instance and synthetic accounts. The owner's `ctug_workspace` database, settings, credentials and keys were not used, and no feature was activated.

| Check | Command | Result |
| --- | --- | --- |
| Migration drift and system check | `makemigrations --check --dry-run`; `manage.py check` | No changes; no issues |
| Focused backend tests | `manage.py test apps.finance.test_revenue apps.finance.test_expenses apps.finance.test_financial_operations config.test_dev_features apps.academic.test_student_dashboard_boundary` | **85/85 passed** (the new `test_revenue` 13; the FIN-04 set 72 unchanged). `test_revenue` covers attribution to the actual Treasurer and role, no effect on obligations, payments or receipts, retries and reused keys, invalid sources, descriptions, amounts, dates and evidence, period states, `finance.funds.record` with and without evidence, Deny, the switches, ledger reads and private evidence, search by source and recorder, date filters, Overview other revenue and net cash inflow (₱300.00 collected + ₱3,150.75 revenue − ₱500.00 expenses = ₱2,950.75), fee position unchanged by revenue, a verified zero, HTTP and CSRF, unknown fields such as `category`, `obligation_id` and `student_id` refused, session hints, concurrency, the migration and readiness. |
| Type check, lint and build | `npm run build` (`tsc -b && vite build`); `npm run lint` | Clean; build passed with the existing large-chunk warning |
| Affected frontend unit files | `node --test tests/revenue.test.mjs tests/expenses.test.mjs tests/session.test.mjs tests/cash-payments.test.mjs tests/financial-operations.test.mjs tests/dashboard-navigation.test.mjs` | **67/67 passed.** The new `revenue.test.mjs` (7) covers the switch, the Overview guards (revenue and net inflow are accepted only in a build that can show every source), the record request, local refusal, outcome-unknown responses, strict list and detail parsing (a category or a fee reference is refused), evidence in a revenue-only build, form checks and navigation. |

Two FIN-03/FIN-04 source-pattern assertions on navigation were updated to the three-ledger condition; their intent is unchanged. No defect was found. Deferred to the consolidated Phase 2 regression and not claimed: the full suites, a FIN-05 browser case, real-stack verification, the populated migration rehearsal and the security and dependency audits.

## WF-07 FIN-04 implementation checks, 8 December 2026

**Status: Implementation complete — verification pending.** FIN-04 covers expenses, private supporting evidence and Transactions → Expenses. It is uncommitted and default-off (`WORKSPACE_FINANCE_EXPENSES_ENABLED`). Under the amended schedule it received essential checks only; the consolidated Phase 2 regression runs after FIN-07. Every backend check used a disposable MySQL 8.4.13 instance and a `test_ctug_registration_*` schema. The owner's `ctug_workspace` database, settings, credentials and keys were not used, and no feature was activated.

### Essential checks executed

| Check | Command | Result |
| --- | --- | --- |
| Focused backend tests, first run | `manage.py test apps.finance.test_expenses apps.finance.test_cash_payments apps.finance.test_financial_operations config.test_dev_features apps.academic.test_student_dashboard_boundary` | 96/100. `test_cash_payments` (28) passed unchanged. Four failures, corrected below. |
| Focused backend tests, re-run | the same labels without `test_cash_payments` | **72/72 passed**: `test_expenses` 15, `test_financial_operations` 32, `test_dev_features` 13, `test_student_dashboard_boundary` 12. `test_expenses` covers evidence validation by content (PNG CRC and trailing data, JPEG structure, PDF header and end marker, PDF active content including hex-escaped names and compressed streams, size and dimension limits), attribution to the actual Treasurer and server-resolved role, retries and reused keys, invalid amounts, categories, descriptions and dates, period states (Draft refused, Active, Deactivated and Closed allowed, Archived refused), permissions and Deny, search, category and date filters, totals in the Overview, a query count that does not grow with rows and never loads evidence bytes, HTTP and CSRF, a near-2 MB upload, download headers (attachment, `nosniff`, sandbox CSP, `no-store`), concurrent recording, the migration and readiness. |
| Migration drift and system check | `makemigrations --check --dry-run`; `manage.py check` | No changes; no issues |
| Type check and lint | `tsc -p tsconfig.app.json --noEmit`; `npm run lint` | Clean; clean |
| Build | `npm run build` | Passed with the existing large-chunk warning |
| Affected frontend unit files | `node --test tests/expenses.test.mjs tests/session.test.mjs tests/cash-payments.test.mjs tests/financial-operations.test.mjs`; `node --test tests/dashboard-navigation.test.mjs` | 42/42; 17/17. The new `expenses.test.mjs` (8) covers the parsers, local validation, server reason mapping, evidence preparation limits, the switch and navigation. |

### Defects found and corrected

| Defect | Correction |
| --- | --- |
| An HTTP test asserted that the list payload had no `content` key by substring, which also matched `content_type`. | The test now compares the exact evidence key set and checks the evidence bytes are absent. |
| The query-bound test used a fixed ceiling of 40 queries; the authorization checks alone use more. | The test now requires the same query count for 3 and 30 rows and that no evidence bytes are read. |
| The route classification test did not yet list the four FIN-04 routes. | Added; each is classified STAFF. |
| The development-switch registry could not find `VITE_WORKSPACE_FINANCE_EXPENSES_ENABLED` in the frontend. | Added `FINANCE_EXPENSES_ENABLED` to `financialOperationsConfig.ts`. |

No unresolved defect was found. Deferred to the consolidated Phase 2 regression and not claimed: the full backend, frontend and browser suites, a FIN-04 browser case, real-stack verification, the populated migration rehearsal and the security and dependency audits.

## WF-07 FIN-03 implementation checks and testing schedule, 8 December 2026

**Status: Implementation complete — verification pending.** FIN-03 covers cash payments, automatic receipts and Transactions → Organizational fees. It is implemented on `ronald` at `b69d99f`, uncommitted and default-off. On 8 December 2026 the owner amended the testing schedule. Complete regression and integrated acceptance testing will run once, after all seven Phase 2 tasks, covering FIN-01 to FIN-07 and existing Phase 1 functionality. Until then each task receives only essential implementation checks: syntax, type checking, migration consistency and focused financial integrity tests. FIN-03 is therefore not marked complete, and Phase 2 remains 2/7 verified. Every backend check used a disposable MySQL 8.4.13 instance and a `test_ctug_registration_*` schema. The owner's `ctug_workspace` database, settings, credentials and keys were not used, and nothing was migrated, provisioned or seeded against them. No feature was activated in a local, LAN or production environment.

### Regression in progress when the amendment arrived

None was running. A process check found no Django, test-runner or browser test process; the last run had finished at 17:21. Its logs and earlier evidence are preserved in the run folder and in `docs/testing/evidence/`. The last FIN-01/02-scope backend run (86 tests) had one failure: the development-switch registry could not find `VITE_WORKSPACE_FINANCE_PAYMENTS_ENABLED` in the frontend. The switch was added, and the test passed in the focused run below.

### Essential checks executed

| Check | Command | Result |
| --- | --- | --- |
| FIN-03 backend tests | `python manage.py test apps.finance.test_cash_payments --settings=config.test_settings` | 28/28. Covers the ₱300 partial-then-final example, exact amount in words, multiple Treasurers, retries and reused keys, case-insensitive duplicate receipt numbers, overpayment and stale balance, and period states. Scheduled is refused; Deactivated and Closed are collectible; Archived is refused. Also covers the zero fee with no payment or receipt fabricated, permissions and Deny, receipt reads, tampered evidence, append-only rows, and per-receipt signing with version history. It then covers ledger integration (overview, students, history, transactions), the switch off, CL-04 settlement evidence, HTTP and CSRF, concurrency (two Treasurers, identical retries, one receipt number across students), the migration rollback guard and readiness. |
| Focused finance and switch tests | `apps.finance.test_cash_payments apps.finance.test_financial_operations config.test_dev_features` | 73/73 passed. The run label also named a nonexistent module, `apps.access_control.test_activation_readiness`, which produced one import error and no test; FIN-03 readiness is covered inside `test_cash_payments`. The earlier development-switch failure passed. |
| Migration drift and system check | `makemigrations --check --dry-run`; `manage.py check` | No changes; no issues |
| Schema document | `apps.academic.test_schema_reconciliation` with `CTUG_SCHEMA_DBML_OUT` | 2/2. The generated `finance_fee_payments` and `finance_fee_receipts` tables and eight references were added to [`full_schema.dbml`](../database/full_schema.dbml). |
| Type check and lint | `tsc -p tsconfig.app.json --noEmit`; `npm run lint` | Clean; clean |
| Build | `npm run build` (`tsc -b && vite build`) | Passed with the existing large-chunk warning |
| Affected frontend unit files | `node --test tests/cash-payments.test.mjs tests/financial-operations.test.mjs tests/session.test.mjs tests/dashboard-navigation.test.mjs tests/semester-fees.test.mjs` | 57/57. The new `cash-payments.test.mjs` (13) covers the parsers, local refusal, the receipt field never prefilled, the PDF writer's page size, margin, aspect and cross-reference table, the signature-ink filter, receipt text and navigation. |
| FIN-03 browser test, synthetic API | `node --test --test-concurrency=1 --test-skip-pattern="six appearances" tests/browser/cash-payments-errors.test.mjs` | 6/6 functional cases. They cover the record flow with one confirmed POST, a lost response retried with the same key and recorded once, and a used receipt number. They check overpayment and malformed numbers locally, a signed receipt with a long name, and history, Transactions and the daily chart. |
| Whitespace | `git diff --check` | Clean |

The browser test downloaded the receipt PDF and printed the receipt with `page.pdf` under print media. The downloaded file is PDF 1.4 with one 612.283 × 935.433 pt (216 × 330 mm) page, holding a 1860 px wide JPEG placed inside the 8 mm margin. Its image was extracted and inspected. It shows both copies, the cut line, the red receipt number, the MM/DD/YY date, `₱ 300.00`, the italic status and the right-aligned signature block, with the signature in the original red ink. The 90-character name wraps without clipping. In the print output only the receipt is visible: the dashboard and the viewer are hidden, the papers lose their border, and the text stays selectable. Neither the download nor printing sent another payment request.

Output (synthetic data): [downloaded PDF](evidence/2026-12-08-fin03/fin03-receipt-download.pdf) · [signed receipt with a long name](evidence/2026-12-08-fin03/fin03-receipt-signed-long-name.pdf) · [print output](evidence/2026-12-08-fin03/fin03-receipt-print.pdf)

### Defects found and corrected

| Defect | Correction |
| --- | --- |
| The development-switch registry test failed: `VITE_WORKSPACE_FINANCE_PAYMENTS_ENABLED` was not yet in the frontend. | Added `FINANCE_PAYMENTS_ENABLED` to `financialOperationsConfig.ts`; the test passed. |
| The client accepted the amount `100001` (six digits match the amount pattern) and would have sent it; the server refuses it. | The client now also requires 0 < amount ≤ 100000.00 before any request. A unit assertion covers it. |
| No payment test exercised a Deactivated semester. | `test_period_states` now records a payment in a Deactivated semester, reactivates it, records again after closing, and is refused after archiving. |

No unresolved defect was found.

### Deferred to the consolidated Phase 2 regression (not executed)

These were not run for FIN-03 and are not claimed as passed:

* the full backend regression (eight isolated groups);
* the full frontend unit suite (`npm test`);
* the full serial browser suite (`npm run test:registration-ui`), including the written FIN-03 case for six appearances × four widths (`six appearances and four widths: the receipt paper stays white…`);
* real React, Django and MySQL verification of FIN-03 (no FIN-03 real-stack script exists yet);
* the complete migration rehearsal of `finance.0004` against a populated database copy;
* the comprehensive security verification;
* the final npm and Python dependency audits (FIN-03 added no dependency).

## WF-07 FIN-01 and FIN-02, 8 December 2026

FIN-01 (Overview and collection settings) and FIN-02 (Enrolled students and fee obligations) were verified on `ronald` at `b69d99f`, with the Phase 1 work in the worktree. Every backend check used a disposable MySQL 8.4.13 instance. The test runner started each one on its own port and data directory, with a generated credential and a `test_ctug_registration_*` schema. The owner's `ctug_workspace` database, settings, credentials and keys were not used, and no migration, provisioning or seed ran against them. `WORKSPACE_FINANCIAL_OVERVIEW_ENABLED`, `WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED` and the matching `VITE_` switches stay off by default. They were on only inside isolated tests and the temporary preview build. Phase 2 is 2/7 and overall progress is 5/22 (22.73%). FIN-03 has not started.

### Commands and results

| Check | Command | Result |
| --- | --- | --- |
| Finance and admin suites | `python manage.py test apps.finance.test_financial_operations apps.finance.test_semester_fees apps.accounts.test_framework_admin --settings=config.test_settings` | 69/69 in 179.8 s. Rerun after the search correction below. |
| Full backend regression | `manage.py test` in eight isolated groups | 2,770 tests: other-1 253, other-2 211, accounts-1 409, accounts-2 313, access-1 424, access-2 410, access-3 398, access-4 352. The first run failed one admin test; see the defects table. The rerun passed 313/313. |
| Development switches and local activation | `config.test_dev_features`, `config.test_mt03_mt04_local_activation` | 17/17 |
| Migration drift and system check | `makemigrations --check --dry-run`, `manage.py check` | No changes; no issues |
| Schema document | `apps.academic.test_schema_reconciliation` with `CTUG_SCHEMA_DBML_OUT` | Generated finance tables and references match [`full_schema.dbml`](../database/full_schema.dbml) |
| Frontend unit | `npm test` | 343/343, including 10 in `financial-operations.test.mjs` |
| Lint and build | `npm run lint`; `npm run build` (`tsc -b && vite build`) with both switches off, then on | Lint clean. Type-check and both builds passed with the existing password-strength chunk warning. |
| Finance browser test, synthetic API | `node --test tests/browser/financial-management-errors.test.mjs` | 11/11, including six appearances at 360, 768, 1024 and 1440 px |
| Full browser suite, serial | `npm run test:registration-ui` | 275/275 across 32 files in 974 s, none failed, cancelled or skipped |
| Real stack | `python scripts/verify_fin0102_live.py docs/testing/evidence/2026-12-08-fin0102/real-stack` | 1 test, five modes passed in 65.5 s. A rerun on the final code passed in 59.0 s. |
| npm audit | `npm audit --json`; `npm audit --omit=dev --json` | Zero advisories, 222 dependencies |
| Python audit | `pip_audit` against `pip freeze --all` from the isolated runtime; `pip check` | Zero advisories across 17 packages, after updating the disposable runtime's own pip from 25.2 to 26.3. No broken requirements. |
| Whitespace | `git diff --check` | Clean |

### Real-stack modes

The script serves the production React build through `vite preview` against a Django live server and a disposable database. The browser driver stops unless the backend probe reports that run's own database and run ID.

| Mode | Verified |
| --- | --- |
| Disabled | Both backend switches off: the API returns 503 and the React views stay hidden. |
| Active | Treasurer three-level navigation, exact semester position and progress, and FIN-03, FIN-04 and FIN-05 metrics shown as unavailable. A POST without CSRF is refused. The collection start is saved once through the dialog and focus returns. Status filter and name search run on the server. Record payment is disabled, the payment ledger shows as unavailable, and an invalid page returns 400. 64 view, appearance and viewport checks found no overflow or contrast failure. A second Treasurer sees the shared setting, and a stale version is refused with 409. The SSG Advisor overview is read-only; student records, obligation detail and settings return 403. A School Admin context sees no finance views and receives 403. |
| Deny | An Explicit Deny of `finance.payments.read` hides Enrolled students and the API refuses it. The overview remains. |
| Closed | Fees remain collectible; a settings change returns 409 `period_closed`. |
| Archived | The semester is protected; a settings change returns 409 `period_archived`. |

Afterwards the database held one collection setting and one finance audit entry. The setting starts collection on 3 August 2026, is version 1, and was saved by the synthetic Treasurer FIN-T1 in the Treasurer role. Semester dates, the fee schedule, revisions and obligations were unchanged.

Screenshots: [overview](evidence/2026-12-08-fin0102/real-stack/fin01-overview.jpg) · [mobile](evidence/2026-12-08-fin0102/real-stack/fin01-mobile.jpg) · [Advisor monitoring](evidence/2026-12-08-fin0102/real-stack/fin01-advisor-monitoring.jpg) · [Closed semester](evidence/2026-12-08-fin0102/real-stack/fin01-closed-semester.jpg) · [Enrolled students](evidence/2026-12-08-fin0102/real-stack/fin02-enrolled-students.jpg) · [payment history](evidence/2026-12-08-fin0102/real-stack/fin02-payment-history.jpg)

### Defects corrected during verification

| Defect | Correction |
| --- | --- |
| `CollectionSetting` had no Django admin registration, so `test_all_implemented_models_are_registered_and_visible` failed. | Registered view-only. Changes go through the audited, versioned service. |
| The Overview navigation item required `finance.payments.read`, but Django serves the Treasurer overview with `finance.summary.read`. The real-stack Deny mode found it. | While the switch is on, the item also accepts `finance.summary.read`. A Deny of `finance.payments.read` now hides only Enrolled students. |
| Searching for a class section as displayed, such as `BSIT - 1A`, returned no rows because the lone hyphen was searched as its own word. | Spaces around a hyphen are removed before the search splits words. A regression assertion covers it. |

Two harness errors were also corrected: the archived mode tried to close a semester that was already closed, and full-page screenshots caught the sidebar mid-transition. Screenshots now use reduced motion.

### Limits

- Cash payment recording, receipts, the daily collections chart and payment history belong to FIN-03. They appear as unavailable, never as zero. The Transactions tab is marked Soon.
- The real-stack check used headless Microsoft Edge only.
- The search correction came after the full backend regression. The finance and admin suites, the full browser suite and the real-stack check ran on the final code. The screenshots come from the first real-stack run; the rerun took none.
- `finance.0003` has not been applied to `ctug_workspace`. See the [migration log](../database/MIGRATION_LOG.md) for the operator steps.

## WF-06/WF-07 Phase 1 security remediation and final regression, 8 December 2026

The remediation uses `ronald` at `b69d99f72ebcd67131416cae4cb7bd5784497f72` with the existing Phase 1 implementation in the worktree. The staging area was empty at inspection. The 25 approved rules match the original plan, and the tracker retains 22 tasks, five phases and all 13 official workflow IDs. Phase 1 implementation is 3/3 and overall progress is 3/22 (13.64%). FIN-01 awaits owner review.

### Dependencies and compatibility

| Component | Before | After | Verification |
| --- | --- | --- | --- |
| `cross-spawn` | 7.0.6 | 7.1.2 | Development-only dependency introduced by one package, `eslint`. ESLint accepts the existing upstream `^7.0.6` range, so the lockfile selects a patched release without an override. `npm ls cross-spawn --all` and `npm explain cross-spawn` confirm the resolved path. |
| ESLint and TypeScript ESLint | 10.13.0 and 8.72.0 | 10.16.0 and 8.75.0 | Compatible upstream updates move all three `minimatch` paths from 10.2.6 to 11.0.11. The paths are ESLint, ESLint via `@eslint/config-array`, and TypeScript ESLint via `@typescript-eslint/typescript-estree`. Node 26.7.0 and npm 11.19.0 accepted clean `npm ci` installs. |
| `cryptography` | 46.0.4, bundled OpenSSL 3.5.5 | 51.0.1, bundled OpenSSL 4.1.1 | Updated the registration, outbox and security pins together. The Windows wheel installed on CPython 3.13.7. The wheel resolver also selected a compatible `manylinux_2_34_x86_64` wheel for CPython 3.13. Linux runtime and source-build OpenSSL pairing require deployment verification. [Release notes](https://cryptography.io/en/51.0.1/changelog/) · [Platform support](https://cryptography.io/en/51.0.1/installation/) |

The Windows launcher uses fixed Node/Vite arguments and reviewed configuration. Workspace application code has no `cross-spawn` call site. PowerShell parsing passed. `Start-CTUG-LAN.ps1 -Local -CheckOnly` exited 0 against a freshly migrated, disposable MySQL instance. The profile requires a schema named `ctug_workspace`. The temporary instance used that schema name on its own verified port and data directory with a generated credential. The preflight reported 16 of 21 local features available and refused the five with absent provisioning in the test fixture. Check-only started no application servers. Existing local `frontend/node_modules` and `backend/.venv` still contain the previous versions. A separate refresh of those installations is required before using them with the updated source.

Workspace uses AES-GCM and Ed25519 in the reviewed paths. The release notes were checked for API and bundled-library changes. Synthetic evidence generated with 46.0.4 decrypted and verified with 51.0.1, and the reverse check also passed. The checks exercised registration staging data, the outbox recipient envelope, a sealed password-recovery OTP, and the executor's persisted Ed25519 evidence and result verification. A synthetic certificate and trusted loopback TLS 1.3 exchange passed using CPython `ssl`, which reports its own OpenSSL 3.0.16. Production TLS configuration, SMTP delivery and negative certificate-path behavior were outside the runtime test. The compatibility test used disposable keys and evidence.

| Component | Advisory and severity | First patched release on the tested upgrade path |
| --- | --- | --- |
| `cross-spawn` | Critical, CVE-2026-137199. [GHSA-ghv9-86vm-4v8m](https://github.com/advisories/GHSA-ghv9-86vm-4v8m) | 7.1.0 |
| `cross-spawn` | High, CVE-2026-137198. [GHSA-m6qr-m48x-3xhh](https://github.com/advisories/GHSA-m6qr-m48x-3xhh) | 7.1.0 |
| `cross-spawn` | High, CVE-2026-137197. [GHSA-w3gc-668g-rf8f](https://github.com/advisories/GHSA-w3gc-668g-rf8f) | 7.1.1 |
| `minimatch` | Moderate, CVE-2026-118764. [GHSA-g3hv-75wg-m249](https://github.com/advisories/GHSA-g3hv-75wg-m249) | 11.0.1 |
| `minimatch` | Moderate, CVE-2026-140006. [GHSA-c859-jr93-m5j4](https://github.com/advisories/GHSA-c859-jr93-m5j4) | 11.0.8 |
| `cryptography` | High, PYSEC-2026-2141 / CVE-2026-26007. [GHSA-r6ph-v2qm-q3c2](https://github.com/advisories/GHSA-r6ph-v2qm-q3c2) | 46.0.5 |
| `cryptography` | Low, PYSEC-2026-35 / CVE-2026-34073. [GHSA-m959-cc7f-wv43](https://github.com/advisories/GHSA-m959-cc7f-wv43) | 46.0.6 |
| `cryptography` | Moderate, PYSEC-2026-36 / CVE-2026-39892. [GHSA-p423-j2cm-9vmq](https://github.com/advisories/GHSA-p423-j2cm-9vmq) | 46.0.7 |
| `cryptography` | High, bundled OpenSSL. [GHSA-537c-gmf6-5ccf](https://github.com/advisories/GHSA-537c-gmf6-5ccf) | 48.0.1 |
| `cryptography` | Moderate, PYSEC-2026-3554 / CVE-2026-69248. [GHSA-m2h6-j472-rp4c](https://github.com/advisories/GHSA-m2h6-j472-rp4c) | 49.0.0 |
| `cryptography` | High, PYSEC-2026-3553 / CVE-2026-69249. [GHSA-jwv3-5hgf-82ww](https://github.com/advisories/GHSA-jwv3-5hgf-82ww) | 49.0.0 |
| `cryptography` | High, PYSEC-2026-3552 / CVE-2026-69247. [GHSA-g6cj-pr64-35w5](https://github.com/advisories/GHSA-g6cj-pr64-35w5) | 50.0.0 |

The earlier full npm audit recorded one Critical package finding and nine Moderate package findings, including affected parent tools. The earlier runtime-only npm audit reported zero. The prior Python audit listed 13 entries across the seven distinct advisories in the table.

| Audit command | Result on the remediated environment |
| --- | --- |
| `npm audit --json` | Exit 0, zero advisories at all severities. |
| `npm audit --omit=dev --json` | Exit 0, zero advisories at all severities. |
| `npm ls cross-spawn minimatch --all` and `npm explain cross-spawn` | Only 7.1.2 for `cross-spawn` and 11.0.11 for `minimatch`. |
| `python -m pip_audit --no-deps --disable-pip -r audit-freeze-all.txt --format json` | Exit 0, zero advisories and zero skips across 17 installed packages, including pip 26.3. The file came from `python -m pip freeze --all` in the isolated runtime. A separate environment supplied `pip_audit`. |
| `python -m pip check` | No broken requirements. |

### Defensive verification scope

| Surface | Coverage and limits |
| --- | --- |
| SQL and search | Source inspection covered clearance candidate and history filtering, Student clearance scoping, and the reviewed account-review and academic legacy raw-query paths. ORM search terms are passed as values and reviewed raw calls pass their values separately from the query. The candidate HTTP regression exercised apostrophe, literal wildcard characters and ampersand in a synthetic name, an adjacent candidate, duplicate and unknown parameters, fixed error text and absence of appointment writes. |
| Browser rendering and URLs | The synthetic candidate test checks that harmless formatting markup is displayed literally, that the browser creates no corresponding element, and that ampersand, plus and hash remain in one encoded query value. The signature upload checks image metadata handling. Existing error tests check fixed public copy and discarded internal details. Reviewed React application source has no raw HTML assignment at the tested sinks. |
| Authorization and private evidence | Isolated tests exercise cross-account reads, endpoint classification, CSRF, selected-role context, direct API access, Explicit Deny, default-off feature gates, signature image ownership and protected historical versions. Signature images have fixed response metadata, a restrictive content policy and MIME handling checks. |
| Exclusions | Coverage is limited to the inspected code and identified cases. Later CSV and PDF exports and financial receipt generation have no implemented acceptance paths in this phase. Production browser policy, deployment privileges and external network services require separate verification. |

### Browser failure investigation

| Observation | Disposition |
| --- | --- |
| Earlier three-worker run, 253/263 | Eight navigations and one locator exceeded the existing 30-second limit. The tenth failure checked the signature panel before its deactivated state had rendered. The historical serial rerun passed 263/263. |
| Controlled replay of the ten original cases | All ten passed at three workers with the original harness on a clean Windows source mirror. All ten also passed with per-worker Vite caches. The earlier navigation failures did not reproduce case for case. The initial new candidate assertion selected only the name, while the accessible label also contained the account ID. The corrected assertion and the signature upload test both passed in a focused serial run. |
| Broader three-worker diagnostic run | An Academic Configuration appearance case and an applicant-rejection dialog appearance case failed while concurrent backend and browser workloads were running. The diagnostic run stopped after those failures. Both cases passed serially. Synthetic browser suites intercept API requests and create fresh browser contexts, so they had no shared database writes. Source inspection identified shared Vite optimizer files in the earlier harness. The available evidence leaves the precise causes of the historical timeouts undetermined. |
| First serial mirror | The font and directory tests reproduced a missing local Clash Grotesk font. Git ignores the supplied font and license files, so a mirror based on Git file inventory omitted them. The run stopped after confirming the omission. The private test mirror now contains byte-matched copies of the local font and license. |
| Serial run with both fonts installed | 263 of 264 cases passed. The typography test confirmed that both fonts loaded, but the DevTools glyph query returned zero faces for a sample that the test had just appended. The sample now scrolls into view and has a rendering opportunity before the glyph query. The assertion still requires a single custom Geist Mono face for the peso symbol and digits. |
| Serial run after the typography correction | 263 of 264 cases passed, including the typography case. The Roles and Catalogue appearance test found the rendered table, then timed out waiting for network inactivity. It now waits for the expected table cell and font readiness, with reduced motion set for consistent measurements. The focused rerun passed every layout and contrast assertion. |
| Supported browser command | `npm run test:registration-ui` runs one worker, with a separate Vite cache, loopback listener and fresh browser contexts for each suite. Test Vite servers ignore local `.env` files, run without file watching or HMR and close on teardown. Navigation and assertion time budgets retain their original values. |

### Regression and integration results

| Suite or check | Result |
| --- | --- |
| Complete Django inventory | 2,738/2,738 across 172 module labels. Eight disposable MySQL 8.4.13 runs passed with 431, 386, 410, 398, 352, 385, 313 and 63 cases. They include the additional candidate HTTP case. Each run used `python manage.py test <labels> --settings=config.test_settings --noinput --verbosity=2`; the last run included the ten `tests.py` modules and the new case. |
| React unit and contract suite | `npm test` passed 333/333. The first source mirror lacked the tracked catalogue reference files used by the navigation tests. The complete mirror rerun found all tests and passed. |
| Synthetic-response browser suite | `node --test --test-reporter=tap --test-concurrency=1 tests/browser/*-errors.test.mjs` passed 264/264 across 31 files. The run used the same inventory and concurrency as `npm run test:registration-ui`. Zero failures, cancellations, or skips. |
| Frontend tooling | `npm run lint` and `npm run build` passed. The final build contains both expected font bundles. The existing 820.33 kB minified password-strength chunk still triggers Vite's size warning. |
| Database and provisioning | Fresh migration checks, populated Closed and Archived clearance upgrades, preserved academic records and fee snapshots, and protected history passed. `python manage.py makemigrations --check --dry-run --settings=config.settings` found no drift on the disposable instance. Django and SQL provisioning parity passed for the canonical 6 roles, 10 services, 99 permissions and 112 bindings. The local foundation tests verified 5 roles, 10 services, 94 permissions and 102 bindings and the separately attributed additions. |
| Real-stack isolated browser | `python scripts/verify_phase1_live.py <screenshot-directory>` passed all five modes with React, Django, MySQL and Edge. The first mirror was missing a tracked catalogue reference. The complete mirror, including the supplied font, passed in 78.2 seconds. Existing screenshot evidence remains linked below. |

| Real-stack mode | Observed result |
| --- | --- |
| Disabled | Direct backend access returned 503 and the React route was unavailable. |
| Active | Technical Super Admin role selection and four positions worked. Legacy Admin, Student direct access and writes lacking CSRF were refused. A Student selected seven offerings and saw 13 requirements, the unresolved Treasurer and adviser and the original fee snapshot. The run passed 32 appearance and viewport checks, including keyboard focus and responsive navigation. |
| Closed | Ordinary changes were refused. The dedicated recovery action created one attributable pending transfer. |
| Explicit Deny | The selected administrator's HTTP request and direct frontend route were blocked. |
| Archived | Recovery was refused and its controls were absent. Isolated MySQL confirmed 13 requirements, one audited transfer, the original sign-off and the original fee. |

### Checkpoint acceptance and environment

**PASS for the isolated Phase 1 checkpoint.** The final functional and integration suites passed and the remediated dependencies returned zero advisories. No unresolved Critical or High application defect was found in the verified scope. The separate hardening and release items below remain open. The owner database, live settings, credentials, encryption keys and signatures stayed outside the test environment. The disposable MySQL instances and application and browser processes stopped. The isolated installs, test logs, and screenshot evidence remain available for review. Three earlier stopped database folders and the caches from interrupted browser runs remain on disk. No files were staged, committed, pushed or merged.

### Separate security hardening and release dependencies

| Open item | Scope |
| --- | --- |
| MFA for privileged accounts | Pending owner review of privileged sign-in and recovery policy. |
| Application-wide Content Security Policy | Pending application-wide review and rollout. The existing signature image response retains its restrictive policy. |
| Production database privileges | Verify least-privilege grants for the runtime, migration, worker and any executor identities in the target environment. |
| Central security monitoring | Verify collection, alert routing, retention and protected audit storage. |
| Encryption at rest | Verify production database volumes, snapshots and backups. Application envelope evidence covers only the tested encrypted fields. |
| Activation and remaining implementation | Independent HDAC v2.7 review and owner-controlled activation remain separate. FIN-01 is the next implementation task after owner review. CL-03 retains rendered PDF and print acceptance using the verified original form. |

## WF-06/WF-07 Phase 1 regression checkpoint, 7–8 December 2026

Baseline `ronald` at `b69d99f72ebcd67131416cae4cb7bd5784497f72`, with no staged files and the prior Phase 1 edits in the worktree. The checkpoint retains the 25 approved rules, 22 task IDs, five phases, and 13 official WF-06/WF-07 IDs. Implementation progress remains 3/22 (13.64%). FIN-01 remains pending.

| Changed surface | Regression risk reviewed |
| --- | --- |
| MySQL migrations 0003–0005 | Four semester positions, active-slot uniqueness, nullable unresolved assignments, protected supersession and transfer links, and one current sign-off per requirement. Populated upgrade assertions compare legacy requirement and sign-off identities, academic references, fee snapshots and clearance state. |
| Clearance APIs | Seven appointment endpoints, session capability hint, and Student clearance summary fields for unresolved assignments and historical reconciliation. Candidate lookup and all writes remain permission-gated. Closed recovery uses its own endpoint. |
| Feature readiness | Onboarding reads and historical correction require the clearance schema to be current. Departmental configuration remains a separately registered default-off feature and validates exact effective authority. |
| Workspace frontend | The existing shell adds the gated clearance destination and consumes either summary shape. The new parser accepts the maximum supported curriculum plus six positions. The tests cover when the feature is hidden and when the server refuses a direct request. |

### Test inventory and commands

| Area | Command or inventory |
| --- | --- |
| Backend | `python manage.py test <modules> --settings=config.test_settings --noinput --verbosity=2` from `backend/`. The seven runs collectively cover all 172 discovered module labels under `apps`, `config` and `scripts`, with no duplicate labels or exclusions. Bare discovery skips the application modules under the `apps` namespace. Each run's log records its literal labels. |
| React unit, API contracts, and build | `npm test`, `npm run lint`, and `npm run build` from `frontend/`. |
| Browser with synthetic API responses | `node --test --test-concurrency=1` over all 31 sorted `tests/browser/*-errors.test.mjs` files. The initial concurrency-three run found navigation timeouts under parallel load. |
| Real browser | `python scripts/verify_phase1_live.py <evidence-directory>` from `backend/`. The script verifies the disposable database identity before fixture setup and rejects a Vite target whose probe does not match its run. |
| Migration drift | `python manage.py makemigrations --check --dry-run --settings=config.settings` on a verified isolated empty database returned no changes. |
| Dependency audits | `npm audit --json`, `npm audit --omit=dev --json`, and `python -m pip_audit --no-deps --disable-pip -r <frozen-environment-inventory> --format json`. The Python auditor was installed in a separate temporary virtual environment. |
| Git and approved baseline | `git diff --check`, staged and untracked inventory, and direct comparison of plan business rules, tracker IDs, phase headings, and Workflow Catalogue IDs with HEAD. |

The backend verification uses synthetic accounts and separate loopback MySQL 8.4.13 instances. `IsolatedMySQLRunner` creates a fresh unpredictable database for each run. The historical migration tests build populated predecessor states on that instance. The registry and provisioning checks use isolated records. The owner's database, persistent feature settings and credentials are outside this checkpoint.

| Final backend run | Discovered | Passed | Failures | Errors | Skips |
| --- | ---: | ---: | ---: | ---: | ---: |
| Academic, clearance, finance, signatures, launcher, scripts, and app inventory | 431 | 431 | 0 | 0 | 0 |
| Access control, runs 1–4 | 1,584 | 1,584 | 0 | 0 | 0 |
| Accounts, runs 1–2 | 722 | 722 | 0 | 0 | 0 |
| **Total** | **2,737** | **2,737** | **0** | **0** | **0** |

The four access-control runs had 424, 410, 398 and 352 tests. The two accounts runs had 409 and 313. The final runs used the generated isolation key described below. Django system checks reported no issues. No disposable test database was kept for reuse. The initial bare-discovery attempt found 112 tests and surfaced classification and import failures. The final count comes from the complete explicit-label runs, after the corrections.

| Final frontend run | Result |
| --- | --- |
| `npm test` | 333 passed, zero failures and skips. |
| 31 browser suites with synthetic API responses | 263 passed, zero failures, cancellations and skips. The earlier concurrency-three run passed 253 and returned 10 failures under test load. The serial rerun re-exercised all 263 cases. |
| `npm run lint` and `npm run build` | Both exited 0. The build retained the password-strength chunk warning described below. |

| Provisioning profile | Source inventory and test boundary |
| --- | --- |
| Full canonical v2.7 | 6 roles, 10 services, 99 permissions, 112 default bindings. The pinned delta and addendum hashes match the owner authorization. |
| Local foundation | 5 roles, 10 services, 94 permissions, 102 bindings. The profile deliberately delays SSG Advisor and five actor-attributed permission definitions with their associated default bindings. |
| Selected and attributed provisioning | Backend tests compare exact permitted role and permission sets, required audit receipts, default bindings, repeatability, unauthorized mode refusal and fail-closed readiness. |
| Fully provisioned synthetic system | Bootstrap tests compare Django and generated SQL rows, repeat both seed paths, and preserve custom roles, explicit overrides, and protected state as applicable. Isolated catalogue tests exercise HDAC with populated data. |

### Real browser results

The real-stack test passed its five phases on 8 December. Chromium-based Edge ran the built React app through the Vite preview proxy with Django session authentication and disposable MySQL. Every core request reached Django.

| Phase | Evidence |
| --- | --- |
| Disabled | Signed-in Technical Super Admin received HTTP 503, and the frontend refused the direct route. |
| Active | A real role switch selected Technical Super Admin. School Admin and Student requests received 403. A write without a CSRF header received 403. The operator assigned the same eligible Instructor to two distinct positions. A Student submitted seven offerings and saw 13 unsigned requirements, unresolved Treasurer and adviser rows, and a ₱1,500.00 fee. [Configuration](evidence/2026-12-08-phase1/real-stack/phase1-configuration.jpg) · [Student record](evidence/2026-12-08-phase1/real-stack/phase1-enrollment.jpg) |
| Closed | Ordinary appointment changes received 409. The separate browser recovery action transferred one lab requirement and recorded the old and new assignments with the Technical Super Admin actor and role. The organization assignment, signed subject approval, and fee snapshot stayed intact. [Closed recovery](evidence/2026-12-08-phase1/real-stack/phase1-closed-recovery.jpg) |
| Explicit Deny | The same selected Technical Super Admin context received 403 and could not open the direct frontend route. |
| Archived | Recovery received 409 and its buttons were absent. The isolated database confirmed one transfer, thirteen requirements, the original sign-off, and the original fee. |
| Dashboard UI | The clearance view passed 32 combinations of color and surface settings at 360, 768, 1024, and 1440px, including System under both OS schemes. The probe checked visible dashboard text contrast and document overflow. Browser checks also covered desktop sidebar collapse, the mobile drawer, keyboard interaction and focus return. The phase fixture leaves the separately gated academic catalogue unavailable for its accounts, so the screenshots show the header's fallback. [Mobile](evidence/2026-12-08-phase1/real-stack/phase1-mobile.jpg) |

### Scope and security boundaries

| Area | Evidence boundary |
| --- | --- |
| HDAC | Effective permission and selected-role tests, Explicit Deny, custom roles, inactive accounts and services, protected governance, own-record boundaries, staff route classification, and separate authority for Closed recovery. |
| Authentication | Password policy and hashing, OTP limits and expiration, recovery, login limits, session rotation and invalidation, CSRF and trusted-origin tests. Production TLS termination and actual network controls require deployment verification. |
| Query and output safety | The changed clearance actions use Django ORM filters and bound lookups. React renders response values through text elements. Review of these paths and malformed-input tests do not establish a system-wide finding about SQL injection or cross-site scripting. |
| Private evidence | The signature tests cover ownership, file validation, redacted errors, signed-version preservation and disabled signing. Signature image responses carry a restrictive CSP. The workspace has no application-wide CSP in the reviewed settings. |
| Deployment and governance | Privileged-account MFA was not found in the reviewed application. Central monitoring, encryption at rest, production database-role privileges and production CSP remain deployment or security-review items. Independent v2.7 approval remains open. |
| Pending workflows | Treasurer settlement and signing, requests and queues, Chairperson completion, ledger operations, and rendered clearance PDF/print acceptance remain later tasks. |

The populated migration fixture for the Closed semester starts with four synthetic clearances, one legacy sign-off, and four fee obligations. It asserts all four clearance and fee rows match after migration and checks every legacy requirement other than the deliberately superseded row against its original fields. The original unsigned row remains with a protected link to the new pending Chairperson row. The other three records represent a signed but uncleared approval, an already Cleared record and a conflict retained for review. An independent Archived fixture compares its full legacy requirement projection. The reverse-path assertions refuse rollback once protected appointment, sign-off or supersession evidence would be discarded.

The frontend build emits an 820.33 kB minified password-strength chunk (398.37 kB gzip). The chunk contains the existing `zxcvbn` implementation used by password inputs. No optimization or password-policy change was made.

### Open security and release findings

| Severity | Evidence and scope | Proposed remediation and retest |
| --- | --- | --- |
| Critical advisory | `npm audit` flags development-only `cross-spawn@7.0.6` on Windows. The production npm tree returned zero advisories. Exposure through Workspace inputs was not established. [GitHub advisory](https://github.com/advisories/GHSA-ghv9-86vm-4v8m) | Review the parent development-tool dependency and apply a compatible patched version in a separate change. Repeat the full and production audits and Windows launcher and build checks. |
| High advisories | `pip-audit` reports 13 entries across seven distinct IDs for `cryptography==46.0.4`. The version is pinned in the security, registration, and outbox requirement files. The reviewed application uses AES-GCM and Ed25519. Reachability of each advisory and production wheel configuration remain unverified. [Elliptic-curve advisory](https://github.com/advisories/GHSA-r6ph-v2qm-q3c2) · [OpenSSL wheel advisory](https://github.com/advisories/GHSA-537c-gmf6-5ccf) | Update the three pins together after compatibility review. Re-audit the resolved install and rerun registration and outbox encryption, executor receipts, and TLS tests. |
| Medium advisories | The full npm audit reports nine moderate entries in the ESLint and TypeScript ESLint toolchain, including `minimatch`. | Update the affected tooling in the dependency-maintenance change. Repeat the audit and lint. |
| High hardening gap | Privileged-account MFA is absent from the reviewed Workspace login implementation. The existing password, throttling, and session controls still apply. | Review a privileged MFA and recovery policy separately. Verify enrolment, recovery, removal and enforcement before rollout. |
| Medium / deployment-dependent | Application-wide CSP was absent from reviewed code. Central monitoring, protected audit retention, volume and backup encryption, and least-privilege production MySQL access were outside the isolated runtime. | Validate these controls in a separate deployment review, including CSP report-only evaluation before enforcement. |

### Defects corrected during the checkpoint

| Severity | Reproduction and correction |
| --- | --- |
| Medium | The Student dashboard route inventory found all seven CL-01/02 API routes unclassified. All seven now have the existing staff route class. The endpoint still independently requires the selected Technical Super Admin context and effective permission. |
| Medium | The direct clearance creation regression found that invalid participation input could reach an integrity error and that the service no longer explicitly refused a self-signatory. The service validates the stored participation and rejects a self-signing subject. The regression exercises the boundary with persisted synthetic enrollment evidence. Ordinary missing assignments still remain unresolved. |
| Low | The MT-03/04 profile guard test matched adjacency in source and failed when CL-01 joined the existing local-only guard. The check now inspects the guard expression and verifies the departmental switch defaults off. |
| Low | The standalone registration profile test could not import its sibling CLI during package discovery. It now supports both package-based and direct invocation. |
| Medium | The framework-admin model inventory found no browser for appointment and reassignment history. Both are registered through the existing framework-only evidence admin, with view access and no add, edit, delete, or bulk actions. |
| Low | Older regression fixtures assumed onboarding required no schema readiness result and treated the reviewed framework v2.7 binding allowlist as an exposed authorization route. The updated tests supply the verified CL-02 prerequisite and still reject runtime references outside the two exact reviewed allowlist entries. |
| Test environment | Isolated recovery tests had no synthetic outbox encryption key. The rerun sets a newly generated process-only key so those tests can verify durable messages using in-memory mail. |

### Acceptance and environment

**FAIL.** The checkpoint requires all applicable tests and no unresolved Critical or High findings. The dependency audits found an unresolved Critical advisory in the Windows development tree and High advisories in the pinned Python dependency. The audit found no advisories in the production npm tree. The package findings remain open even when the tested functional paths pass.

The completed final runs destroyed their disposable databases and shut down their separate MySQL and application processes. The two older CL-02 folders were verified as disposable MySQL directories. Neither contained a `ctug_workspace` directory or a reparse point, and neither had a running MySQL process. Automatic tool policy blocked recursive cleanup, so both folders remain. An interrupted preliminary run also left its stopped MySQL data directory, with only system and disposable schemas. The temporary audit environment and evidence logs remain. The owner database, live credentials, environment files, provisioning policies and feature activation stayed outside the checkpoint.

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
