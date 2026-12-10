# Handoff: CTU-G Workspace Phase 2 (WF-07 financial operations), 9 December 2026

**For:** the AI agent taking over this work.
**From:** the previous agent, stopped by the owner partway through FIN-06.
**Branch:** `ronald` at commit `b69d99f`. Everything below is **uncommitted** in the working tree. Earlier sessions also left uncommitted Phase 1, FIN-01/02 and FIN-03 work there. Do not revert or "clean up" changes you did not make.

Read this whole file before changing anything. Then read, in order:

1. [Implementation plan](CTU-G_Workspace_WF-06_WF-07_Implementation_Plan.md): FIN-03 to FIN-05 implementation sections and the execution log
2. [Test Results](../testing/TEST_RESULTS.md), the FIN-03, FIN-04 and FIN-05 entries
3. [WF-07 Financial Operations API](../api/WF07_FINANCIAL_OPERATIONS_API.md)
4. `frontend/AGENTS.md` (mandatory before any UI change) and the `docs/design/` files it lists

---

## 1. The owner's current instruction

The owner's brief is titled "CTU-G Workspace — Remaining Phase 2 Implementation". It asks you to:

1. Implement, in sequence:
   - FIN-04 Expenses (done)
   - FIN-05 Other revenue (done)
   - FIN-06 Corrections and history (**in progress**)
   - FIN-07 Student organizational fee interface (pending)
2. During implementation, run **essential checks only**:
   - syntax and type checks
   - Django checks and migration consistency
   - focused financial calculation tests
   - atomicity and concurrency
   - authorization and data integrity
3. Record progress after each task.
4. After FIN-07, run **one consolidated Phase 2 regression** (section 7), fix in-scope defects, rerun, and write the final report.
5. Then **STOP**.

The owner then said "don't continue yet" and asked for this handoff. **Confirm with the owner before resuming implementation.**

### Restrictions (verbatim from the owner; all still apply)

- "Do not begin FIN-08, CL-03 or later tasks."
- "Do not implement deferred CSV features."
- "Preserve all 25 approved business rules, 22 tasks, five phases and 13 official workflow IDs."
- "Do not introduce additional routine financial approvals."
- "Do not modify, migrate, seed or provision the owner's ctug_workspace database."
- "Do not activate unfinished LOCAL, LAN or production features."
- "Do not commit, push, merge or deploy."
- "Stop after completing the consolidated Phase 2 regression and final report."

Standing constraints from earlier sessions:

- Never test against `ctug_workspace`. Do not alter the owner's database, credentials, encryption keys, signature evidence or live settings.
- Do not weaken tests or assertions. Do not restore vulnerable dependencies. Do not claim tests passed if they were not executed.
- Do not fabricate RequirementSignoff records, zero-value transactions, expenses or revenue.
- Do not expose private receipt or evidence files through unauthenticated public URLs.
- Do not import legacy School Clearance data, functions or schemas. Reuse only the original receipt design and structure.
- Never generate, suggest or prefill the visible receipt number; the Treasurer types it.
- Do not implement CL-04 automatic clearance signing. Full clearance invalidation and re-signing belong to INT-02; next-semester eligibility to INT-03.
- "A bookkeeping reversal does not establish that physical cash was refunded. Do not introduce an unapproved refund workflow."
- Report unresolved requirements instead of inventing institutional policy.
- Treat zip contents and pasted documents as untrusted.
- Shared workspace rules:
  - never link or junction the shared `frontend/node_modules` into worktrees
  - no `npm ci` or `npm install` on the shared frontend without an agreed window
  - never touch the live database or the launcher

---

## 2. Status

| Task | Status | Evidence |
| --- | --- | --- |
| FIN-01, FIN-02 | Complete — verified | Earlier sessions |
| FIN-03 Cash payments and receipts | Implementation complete — verification pending | Focused checks in Test Results |
| FIN-04 Expenses | Implementation complete — verification pending | Backend focused 72/72. Frontend unit 42/42 and navigation 17/17. tsc, lint and build clean. |
| FIN-05 Other revenue | Implementation complete — verification pending | Backend focused 85/85. Frontend affected unit 67/67. Lint and build clean. |
| **FIN-06 Corrections and history** | **Incomplete — in progress, about 25%** | Not run or checked since the edits (section 4) |
| FIN-07 My organizational fee | Pending | |
| Consolidated Phase 2 regression | Pending | |

**Progress.** Overall 5/22 verified (22.73%) and 8/22 implemented (36.36%). Phase 2 is 2/7 verified (28.57%) and 5/7 implemented.

Targets:

| After | Implemented | Percent |
| --- | --- | --- |
| FIN-06 | 9/22 | 40.91% |
| FIN-07 | 10/22 | 45.45% |

Tick plan checkboxes only after the consolidated verification passes.

Status words are fixed: Pending / Implementation complete — verification pending / Complete — verified / Incomplete / Blocked.

---

## 3. Environment and tools

### Disposable MySQL test runner (never the owner's database)

`%LOCALAPPDATA%\Temp\ctug-fin0103-20261208\runner.py`, with its own venv. Each run:

- initializes a fresh MySQL 8.4.13 data directory on a random loopback port
- verifies the data directory and port before using it
- runs one command
- shuts the server down

Run it from `backend/` in Git Bash:

```bash
R="$LOCALAPPDATA/Temp/ctug-fin0103-20261208"
"$R/venv/Scripts/python.exe" "$R/runner.py" <mode> [args]
```

| Mode | What it runs |
| --- | --- |
| `check` | `manage.py check` |
| `drift` | `makemigrations --check --dry-run` |
| `makemigrations <app> <name>` | Writes a new migration into the working tree (added this session) |
| `tests <label> <module> …` | `manage.py test … --settings=config.test_settings --verbosity=2` |
| `dbml <out-path>` | `apps.academic.test_schema_reconciliation` with `CTUG_SCHEMA_DBML_OUT`; writes the generated schema |
| `live …` | `scripts/verify_fin0102_live.py` (FIN-01/02 real-stack check) |
| `full`, `groups` | Full backend regression in isolated groups |

Logs go to `$R/logs/backend-<label>.log`. They are large, so read the summary with:

```bash
grep -n "^Ran \|^OK\|^FAILED\|^FAIL:\|^ERROR:" "$R/logs/backend-<label>.log"
```

Focused runs take 2 to 13 minutes. Use a background run, because the foreground tool times out at 10 minutes.

### Editing docs without breaking encodings

The previous agent used this helper; it lived in a session scratchpad that may be gone. Recreate it anywhere outside the repo:

```python
"""Exact, count-checked text replacement that preserves a file's BOM and line endings."""
from pathlib import Path

def edit(path, pairs):
    p = Path(path)
    raw = p.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    crlf = b"\r\n" in raw
    s = raw.decode("utf-8-sig").replace("\r\n", "\n")
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            raise SystemExit(f"{path}: expected one occurrence, found {n}: {old[:80]!r}")
        s = s.replace(old, new)
    out = s.replace("\n", "\r\n") if crlf else s
    p.write_bytes((b"\xef\xbb\xbf" if bom else b"") + out.encode("utf-8"))
```

Line endings to preserve:

- `DEVELOPMENT_STATUS.md` and `TEST_RESULTS.md`: BOM and CRLF
- the implementation plan, `MIGRATION_LOG.md`, `full_schema.dbml` and the API docs: CRLF without BOM
- `apps/finance/*.py`: LF

When you write Python edit scripts in Bash heredocs, end strings with `"""` and not `"""))`; that mistake caused two syntax errors this session.

### Frontend commands (from `frontend/`)

| Purpose | Command |
| --- | --- |
| Type check | `npx tsc -p tsconfig.app.json --noEmit` |
| Lint | `npm run lint` |
| Build | `npm run build` (has an existing large-chunk warning) |
| Unit tests | `node --test tests/<file>.test.mjs …` (full suite: `npm test`) |
| Browser tests | `npm run test:registration-ui` (serial; playwright-core with msedge; files in `tests/browser/`) |

Unit tests load switched-on copies of `financialOperationsConfig.ts` through `registerHooks`, rewriting `import.meta.env?.`. Copy the pattern from `tests/revenue.test.mjs`.

---

## 4. FIN-06: what is done, and what is broken or left

### Scope (from the owner's brief)

Audited corrections for payments, expenses and revenue. Separate transaction lists with:

- search, period and date filters
- details and responsible accounts
- correction actions

There is no silent edit or delete.

The payment correction flow:

1. select the payment
2. enter a reason
3. confirm the reversal
4. record reversal evidence linked to the original
5. recalculate valid payments, balance and settlement
6. record the corrected payment through FIN-03, with a new manually entered receipt number

Example: ₱300 original, −₱300 reversal, ₱200 corrected; valid collection becomes ₱200.

Preserve:

- the original transaction, reference, amount and evidence
- the original responsible account
- the reversal reference, reason, actor, acting role and timestamp
- links to replacement transactions

Prevent duplicate reversals, concurrent conflicts and unauthorized mutations.

Receipts:

- Keep the original receipt intact.
- Mark a reversed receipt invalid for the current settlement **without rewriting its stored content**.

Clearance:

- Recalculate settlement immediately and expose it through `apps/finance/settlement.py` (read by the future CL-04).
- Do not implement INT-02 or INT-03.

SSG Advisor:

- scoped read-only summaries only
- no creation, correction or reversal
- no student private information, receipts, signature images or evidence

### Done (edited, compiles, but NOT tested; drift not rechecked)

1. **`backend/apps/finance/models.py`**
   - `REVERSAL_REASON_MAX = 500`.
   - `FeePaymentReversal`, table `finance_fee_payment_reversals`:
     - fields: `payment` OneToOne PROTECT (`related_name="reversal"`; its UNIQUE key prevents duplicate reversals), `obligation`, `semester`, `reference` (24, unique; planned prefix `RP-`), `idempotency_key` (36, unique), `reason` (500), `currency`, `amount`, `paid_before`, `paid_after`, `reversed_by`, `acting_role`, `reversed_at`
     - CHECKs: `finance_payrev_currency_php`, `finance_payrev_amount_positive`, `finance_payrev_paid_consistent` (paid_after = paid_before − amount ≥ 0)
     - index: `finance_payrev_period_idx`
   - Abstract `_LedgerReversal`, with two subclasses:
     - `FinanceExpenseReversal`, table `finance_expense_reversals`: `expense` OneToOne, `related_name="reversal"`; planned prefix `RE-`
     - `FinanceRevenueReversal`, table `finance_revenue_reversals`: `revenue` OneToOne; planned prefix `RR-`
     - Each has a semester FK, `reversed_by` and CHECKs `finance_exprev_*` / `finance_revrev_*`.
   - New nullable `corrects` OneToOne field (`db_column="corrects_reversal_id"`, `related_name="replacement"`) on `FeePayment`, `FinanceExpense` and `FinanceRevenue`. A corrected entry names the reversal it replaces; at most one replacement per reversal. It is set only at insert, because rows are append-only.
2. **`backend/apps/finance/migrations/0007_corrections_reversals.py`**
   - Generated by `makemigrations`.
   - Edited afterwards to add a docstring and a final `RunPython(noop, refuse_rollback_with_reversals)`, which refuses rollback once any reversal exists.
   - **Rerun `drift`.**
3. **`backend/apps/finance/access.py`**
   - `CORRECTIONS_GATE = "WORKSPACE_FINANCE_CORRECTIONS_ENABLED"` and `MONITOR_TRANSACTIONS_CODE = "finance.monitoring.transactions.read"`.
   - Conflict reasons `already_reversed` and `already_corrected`.
   - `corrections_enabled()` is the flag plus the overview switch. `payment_corrections_enabled()`, `expense_corrections_enabled()` and `revenue_corrections_enabled()` each also need their ledger's switch.
   - `authorize_payment_reversal(actor)` uses `finance.payments.record`.
   - `authorize_monitor_transactions(actor)` uses the SSG Advisor role with the corrections gate.
   - `capabilities()` adds the `monitor_transactions` hint while corrections are on.
   - Reversals reuse the original's recording code: payments `finance.payments.record`, expenses `finance.expenses.record`, revenue `finance.funds.record`. **No catalogue change.**
4. **`backend/apps/finance/payments.py`**
   - New helpers:
     - `one(obj, name)` for safe reverse one-to-one access
     - `valid_payments(rows)`, which filters on `reversal__isnull=True`
     - `reversal_ref(reversal, owner_view=False)`; the owner view returns only the reference and date, for FIN-07
     - `corrects_ref(payment)`
     - `PAYMENT_JOINS`
     - `correction_action(actor, semester)`
   - **Changed response shapes:**
     - `receipt_payload(receipt, owner_view=False)` validity is now `{"status": "valid", "reversal": null}` or `{"status": "reversed", "reversal": {...}}`. It was `{"status":"valid","reversal":{"status":"not_applicable","dependency":"FIN-06"}}`.
     - `payment_ref` has `validity` `"valid"` or `"reversed"`, plus `reversal` (object or null) and `corrects` (object or null).
     - `transactions()` returns `total` (all rows), `valid_count`, `total_amount` (valid only) and `correction`.
   - Behaviour:
     - `record_cash_payment(..., corrects_reversal_id=None)` requires the correction gate. It locks the reversal after the obligation, refuses a reversal from another obligation (`corrects_reversal_id: invalid`) or one already corrected (`already_corrected`), stores `corrects_id`, and includes it in the idempotent-replay comparison and the audit entry (reason `corrected_payment`).
     - The ledger re-sum inside the payment transaction now sums valid payments only.
     - `collections()` excludes reversed payments.
     - `payment_history` lists reversed payments, marked.

### Probably broken until FIN-06 is finished

- `apps.finance.test_cash_payments` (28 tests) and `apps.finance.test_financial_operations` have not been run since the payment changes. A test that compares whole payloads may need its expected shape updated. Update expectations only where the shape legitimately changed; do not weaken an assertion.
- `test_financial_operations.py:198` asserts `activity["reversals"] == {"status": "not_applicable", "dependency": "FIN-06"}` with corrections off. Keep that behaviour when the switch is off.
- The frontend parsers in `frontend/src/features/finance/financialOperationsApi.ts` are strict:
  - about line 324: a payment must have `validity === 'valid'`
  - about line 350: a receipt `validity.status` must be `'valid'`
  - about line 427: a ledger entry `validity.status` must be `'valid'`
  - Unreversed data still parses. Any reversed row will be rejected as an invalid response until the parsers and types accept `reversed`.

### Left to do for FIN-06 (suggested design; keep it consistent with the done part)

**Backend**

1. **Switch plumbing.** Copy the FIN-05 pattern exactly:
   - `config/settings.py`: add `WORKSPACE_FINANCE_CORRECTIONS_ENABLED` and add it to the production guard list.
   - `config/dev_features.py`: add `Feature("wf07.corrections", "FIN-06 / WF-07.03, 07.04, 07.06", …)`, requiring `wf07.financial_overview`, with frontend flag `VITE_WORKSPACE_FINANCE_CORRECTIONS_ENABLED` and readiness check `fin_corrections`.
   - `apps/access_control/activation_readiness.py`: add `check_fin_corrections`. The reversal codes and `finance.monitoring.transactions.read` must be bound; the latter may be optional, like the Advisor monitor in FIN-01.
   - Frontend `financialOperationsConfig.ts`: add `FINANCE_CORRECTIONS_ENABLED`. `config/test_dev_features.py` fails if the VITE flag is missing.
2. **`reverse_payment(*, actor, payment_id, reason, idempotency_key)`**, in a new `apps/finance/corrections.py` or in `payments.py`. One durable transaction:
   1. `lock_and_authorize(actor, (RECORD_CODE,), payment_corrections_enabled)`.
   2. Replay by idempotency key: same account, payment and reason returns the original; anything else is `idempotency_conflict`.
   3. Lock the semester, then the obligation, then the payment.
   4. Refuse Archived (`period_archived`). Closed and Deactivated are allowed. Do not require the collection window.
   5. Refuse if already reversed (`already_reversed`).
   6. Check that the valid-payment total equals `obligation.paid_amount`, else `state_changed`.
   7. Create the reversal with `paid_before` and `paid_after`.
   8. Update the obligation with an optimistic filter on the old `paid_amount`: status Unpaid if `paid_after` is 0, else Partial, and `settled_at` null.
   9. Re-sum valid payments.
   10. Write a `FinanceAuditLog` entry: action `finance.payment.reverse`, entity `fee_payment`. `reason` is at most 40 characters, so use the code `payment_reversal` and put the free text in `new_value`.
   11. On `IntegrityError`: replay, or `already_reversed`, or `state_changed`.
   12. Return the reversal, the updated `payment_ref` and `obligation_figures`.
3. **Ledger reversals in `apps/finance/ledger.py`.**
   - Extend `LedgerKind` with `reversal_model`, `reversal_field` (`"expense"` or `"revenue"`), `reversal_prefix` (`RE` or `RR`) and `correction_gate`.
   - Add `reverse_entry(kind, …)`, following the payment flow without obligations, with audit `finance.{kind}.reverse`.
   - `valid_rows()` must exclude reversed rows; totals then follow automatically.
   - `validity(entry)` returns `{"status":"reversed","reversal":{reference, reversed_at, reason, reversed_by, acting_role, replacement}}`.
   - `entry_payload` gains `corrects`.
   - Add the reversal joins to `_rows()`.
   - `record_entry` gains an optional `corrects_reversal_id`: same semester, one replacement, gate required.
   - `list_entries` gains a `correction` action.
4. **`apps/finance/settlement.py`.**
   - `valid_payments` excludes reversed payments.
   - Add a `reversed_payments` list.
   - `consistent` compares valid totals.
   - The single-payment Treasurer rule then works after a correction.
   - Update the docstring.
5. **`apps/finance/operations.py`.** While corrections are on, `activity.reversals` is a by-date summary per enabled ledger; otherwise it stays `not_applicable`. The position is already correct, because it comes from `paid_amount`.
6. **API (`operations_api.py`, `urls.py`).** Planned routes:
   - `POST payments/<payment_id>/reversal/`, `POST expenses/<entry_id>/reversal/`, `POST revenue/<entry_id>/reversal/`, each with body `{reason, idempotency_key}`
   - `GET monitoring/transactions/<semester_id>/?kind=payments|expenses|revenue&date_from=&date_to=&page=` for the SSG Advisor
   - optional `corrects_reversal_id` on `POST payments/`, `expenses/` and `revenue/`; extend each view's allowed field set
   - Messages: add `FIELD_MESSAGES` for `reason`, `payment_id`, `entry_id` and `corrects_reversal_id`, and `CONFLICT_MESSAGES` for `already_reversed` and `already_corrected`.
   - Every 400 carries `reason="{field}_{code}"`. Keep that: the shared frontend client drops unknown field keys and keeps only `reasonCode`.
   - The shared `body(request, allowed, required)` helper is in `apps/academic/api.py:138`.
7. **Route bookkeeping.**
   - Classify every new route STAFF in `apps/academic/student_gate.py`.
   - Add it to `test_routes_are_classified_staff_and_exist` in `test_financial_operations.py`.
   - Register view-only admins for the three reversal models in `apps/finance/admin.py`.
8. **SSG Advisor redaction (owner decision pending).** Return only:
   - kind, reference, business date (payments: the campus date of `recorded_at`), amount
   - validity (valid or reversed), reversal date and reversal reference
   - the expense category label
   - Exclude student identity, receipt numbers, descriptions and sources (free text), reasons, evidence and account identities.
   - No actions.
9. **Tests.** Add `apps/finance/test_corrections.py` covering:
   - the ₱300 → −₱300 → ₱200 example
   - duplicate and concurrent reversals (two threads)
   - a reversal racing a payment on the same obligation
   - Deny, wrong context and the SSG Advisor
   - Archived versus Closed
   - receipts preserved: digest unchanged, validity reversed
   - totals, overview and settlement evidence
   - correction links and `already_corrected`
   - HTTP, CSRF and session hints
   - the 0007 migration (populated upgrade, refused rollback)
   - readiness

**Frontend**

1. **API client (`financialOperationsApi.ts`).**
   - Parsers and types accept `reversed` and parse `reversal` and `corrects`.
   - Add `reversePayment`, `reverseExpense`, `reverseRevenue` and `monitorTransactions`.
   - Optional `corrects_reversal_id` on the record calls.
   - Session hint group `['monitor_transactions']` (in `session.ts` each group is all-or-none).
2. **Navigation (`navigation.ts`).** Transactions `requiredAny` adds `finance.monitoring.transactions.read` while corrections are on, and `financeHintAllows` adds the hint.
3. **Reverse dialog.**
   - Reason field, then a confirmation step that states a bookkeeping reversal is not a cash refund.
   - Idempotency key; never auto-retry a POST; locked values when the outcome is unknown.
   - After a payment reversal, offer "Record corrected payment". It opens `RecordPaymentDialog` with the obligation and `correctsReversalId`; the receipt number is typed manually.
   - Expenses and revenue reuse `RecordLedgerDialog` with `correctsReversalId`.
4. **Display.**
   - Reversed badges and nested −amount lines in the Organizational fees, Expenses and Revenue lists and in obligation payment history (`EnrolledStudentsPanel`).
   - Reversal details in `LedgerEntryDialog`.
   - `ReceiptViewer`: an on-screen notice for a reversed receipt. Optionally a "REVERSED" overlay on print and PDF, without changing the stored content.
5. **SSG Advisor view.** A read-only `TransactionsPanel` mode for the SSG Advisor.
6. **Checks.** Unit tests, lint and build. Read `frontend/AGENTS.md` first: six appearances, 360/768/1024/1440 px, show by exact permission code.

**Docs for FIN-06.** Follow the FIN-05 pattern:

- plan: a "#### FIN-06 implementation" section, the progress lines and an execution-log row
- `DEVELOPMENT_STATUS.md`
- `TEST_RESULTS.md`
- `MIGRATION_LOG.md`, heading "FIN-06 …"
- `full_schema.dbml`: generate with the runner's `dbml` mode, then add the tables with notes
- the API doc and `AUTH_ENDPOINT_INVENTORY.md`

---

## 5. FIN-07 plan (not started)

"My organizational fee" for Students. The Student sees **only their own** records:

- academic year and semester
- the original fee
- valid total payments, balance and status (Unpaid, Partial, Paid, Zero fee)
- payment history, including historical semesters, with reversals shown accurately
- receipt downloads: the Owner's Copy from the **original** receipt record, never a new receipt record
- access to My clearance once settled

Students cannot mutate anything. Reuse FIN-03 services; `receipt_payload(..., owner_view=True)` already exists.

Design:

- Routes are classified `HISTORICAL` in `student_gate.py` ("the Student's own historical clearance and fee resolution; never gated").
- Authorize with `role_name="Student"` and `finance.payments.self.read` and `finance.receipts.self.read`. Enforce ownership by `student_id == account`, and object-level checks on every obligation and receipt identifier; answer 404 for anyone else's records.
- New switch `WORKSPACE_FINANCE_STUDENT_FEES_ENABLED`, which requires the payments switch. Add the full switch plumbing, as in section 4.
- Navigation item "My organizational fee" (for example `my-payments`).
- Preserve existing clearance availability. Settlement controls clearance-request eligibility; do not enable unfinished clearance operations.

---

## 6. Conventions the previous agent followed (keep them)

- **Authorization.** The HDAC v2.7 call is `access.authorize(actor, codes, role_name=…, gate=…)`.
  - Mutations use `lock_and_authorize` inside `transaction.atomic(durable=True)`.
  - Lock order: services → permissions → account → semester → obligation → payment, entry or reversal → signature.
  - An explicit Deny wins.
  - The SSG Advisor scope is the appointment validity, as in FIN-01.
- **Data rules.**
  - Money is `Decimal` end to end and serialized as two-decimal strings.
  - Ledger rows are append-only (`_AppendOnly` raises on update or delete).
  - Each new feature gets its own default-off switch and an additive migration with a rollback guard.
  - Retry safety comes from an idempotency key that replays the original; a key reused for different values is `idempotency_conflict`.
- **Response hints.**
  - Ledger list payloads carry `recording` (and planned `correction`) display hints; they are never authority.
  - Session `finance` hints come in all-or-none groups; `session.ts` requires the exact key count.
- **Frontend guard.** `sourceMetric` in `financialOperationsApi.ts` rejects an "available" overview metric that the build cannot show. Net cash inflow needs FIN-03, FIN-04 and FIN-05 all on.
- **Evidence files.**
  - Stored in the database row (`finance_evidence_files`).
  - Validated by content: PNG, JPEG, or PDF without active content, at most 2 MiB.
  - Served only to `finance.ledger.read` as an attachment, with `nosniff`, a sandbox CSP and `no-store`.
- **Shared frontend components.** `LedgerPanel.tsx` and `RecordLedgerDialog.tsx` serve both expenses and revenue; `ExpensesPanel.tsx` and `RecordExpenseDialog.tsx` were removed this session. Reuse them, and do not fork per kind.

---

## 7. Consolidated Phase 2 regression (only after FIN-07)

Use isolated MySQL and synthetic accounts only. Run and report each:

- Review the earlier evidence, including the interrupted FIN-03 tests.
- Full backend regression (runner `full` or `groups`).
- Full frontend unit suite (`npm test`).
- Full serial browser regression (`npm run test:registration-ui`), adding browser cases for FIN-04 to FIN-07. They have none yet. FIN-03 has `tests/browser/cash-payments-errors.test.mjs`, including a written six-appearances × four-widths case that has not been run.
- Real React, Django and MySQL integration. Only FIN-01/02 have a real-stack script (`backend/scripts/verify_fin0102_live.py`).
- Fresh and populated migration rehearsal of `finance.0003` to `finance.0007` and later.
- Provisioning parity.
- Concurrency and security negative tests.
- Receipt PDF and print verification.
- Appearance and viewport checks.
- Lint, type check and build.
- npm and Python dependency audits.
- `git diff --check`.

Fix in-scope defects and rerun. Do not weaken assertions. Then report **PASS, FAIL or BLOCKED**, and update the Workflow Catalogue and SRS as well; they have **not** been updated for FIN-04 or FIN-05.

The final report covers:

- FIN-03 to FIN-07 status
- database, API and permission changes
- calculation reconciliation
- receipt and history preservation
- screenshots and PDF
- commands and results
- modified files
- limitations and blockers
- owner database safety
- progress
- the regression decision

---

## 8. Open items for the owner (report them, do not decide them)

- Official expense categories. Currently: Supplies, Events and activities, Transportation, Printing, Other.
- Whether any expense type requires evidence, and the evidence formats and sizes. 2 MiB and PNG/JPEG/PDF are technical bounds only.
- The amount bound of ₱1,000,000.00 per entry, which is technical only.
- Revenue source is free text; no official list exists.
- Misclassified fee payments recorded as revenue cannot be detected automatically; they are corrected by reversal.
- The reversal reason is required, at most 500 characters, with no minimum.
- Which redacted transaction fields the SSG Advisor may see. "Approved" fields are undefined in the catalogue; the planned set is in section 4, backend step 8.
- The collection-setting permission coupling: `finance.payments.record` also gates the FIN-01 collection start date. It was reviewed but not changed.

---

## 9. Owner database safety record

At handoff:

- No command used `ctug_workspace`.
- Every backend run used a disposable MySQL instance with a `finrun_*` or `test_ctug_registration_*` schema.
- No feature was enabled in any local, LAN or production environment.
- Nothing was committed, pushed, merged or deployed.
