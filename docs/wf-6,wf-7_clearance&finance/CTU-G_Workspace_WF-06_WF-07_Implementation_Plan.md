# CTU-G Workspace
## WF-06 Clearance Management and WF-07 Financial Management

**Version:** 1.0  
**Approved:** December 5, 2026  
**Status:** Business rules approved. Phases 1–4 are complete and verified. Phase 2 was accepted by the owner on 9 December 2026. INT-04 and controlled LOCAL activation (INT-05) passed on 11 December 2026. INT-06 manual acceptance remains pending. The worktree is uncommitted.\
**Campus:** Cebu Technological University – Ginatilan Campus

## 1. Implementation tracker

**Progress: 21/22 tasks completed (95.45%).** INT-05 passed after the shared database migration, narrow provisioning and focused LOCAL verification. The owner accepted Phase 2 at 7/7 on 9 December 2026. Phase 3 remediation was verified on 10 December 2026. [INT-05 activation record](../operations/INT05_Local_Activation_2026-12-11.md)

**Next step:** INT-06 awaits owner direction. The verified INT-05 runtime is LOCAL at `http://127.0.0.1:5173`.

**11 December 2026 issue remediation:** ISSUE-01 (stale clearance export), ISSUE-02 (stale receipt export),
ISSUE-03 (monitoring detail summary wrapping) and ISSUE-04 (mobile receipt/clearance preview controls) were corrected
in the worktree. Both document viewers now re-fetch their authorized server payload immediately before PDF or print,
refresh changed previews and refuse export on revalidation failure. ISSUE-05 passed on isolated MySQL with actual React
and Django and independent Student, Treasurer, and Chairperson sessions. The full regressions passed 2,935 backend
tests, 415 frontend unit tests and 309 serial browser cases; Phase 2/3 real-stack checks and the migration, backup,
restoration and provisioning rehearsals also passed. INT-04 is **PASS** and brought progress to **20/22 (90.91%)**. Detailed
commands and evidence are recorded in [TEST_RESULTS.md](../testing/TEST_RESULTS.md#11-december-2026--final-issue-05-connected-phase-4-acceptance).

**CL-03 to CL-08:** Complete and verified in the consolidated Phase 3 regression on 10 December 2026. Enabled through the LOCAL launcher in INT-05. [Results](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026)

**FIN-03 to FIN-07:** Complete and verified in the consolidated Phase 2 regression on 9 December 2026. Enabled through the LOCAL launcher in INT-05. [Implementation checks](../testing/TEST_RESULTS.md#wf-07-fin-03-implementation-checks-and-testing-schedule-8-december-2026)

**Testing schedule (owner amendment, 8 December 2026):** The complete regression and integrated acceptance testing run once, after all seven Phase 2 tasks are implemented. That consolidated run covers FIN-01 to FIN-07 and the existing Phase 1 functionality. Until FIN-07 is implemented, each task receives essential implementation checks only: syntax, type checking, migration consistency and focused financial integrity tests. Deferred: the full backend, frontend unit and browser regressions, comprehensive real-stack integration, full appearance and viewport verification, the complete migration rehearsal, comprehensive security verification and the final dependency audits. Task status distinguishes *Implementation complete — verification pending*, *Implementation and verification complete*, *Incomplete* and *Blocked*. A task is checked off, and counted in the totals, only after verification passes. Phase 2 is not declared complete, and Phase 3 does not begin, until the consolidated regression passes.

**FIN-01 and FIN-02:** Complete and verified in isolation on 8 December 2026. Enabled through the LOCAL launcher in INT-05. [Test evidence](../testing/TEST_RESULTS.md#wf-07-fin-01-and-fin-02-8-december-2026)

The tracker uses internal task IDs. The official Workflow Catalogue retains its existing workflow IDs.

### Phase 1 — Shared foundations (3/3, 100%)

- [x] **INT-01 — Inspect latest implementation and reconcile approved business rules.** Verify current HEAD, existing models, migrations, permissions, feature gates and official workflow entries. Evidence is recorded in §15.
- [x] **CL-01 — Departmental signatory configuration.** Implement four configurable positions, department/semester scope, previous-period copy, eligibility and appointment history.
- [x] **CL-02 — Clearance requirements and historical reconciliation.** Extend existing clearance requirements and reconcile obsolete School Admin final requirements without destroying historical evidence.

### Phase 2 — Financial operations (7/7, 100%)

- [x] **FIN-01 — Overview and collection settings.** Add financial statistics, filters and Treasurer-adjustable collection start date; wire real totals as transaction functionality becomes available. Collected, revenue, expense and net cash figures report their dependency until FIN-03 to FIN-05 provide sources.
- [x] **FIN-02 — Enrolled students and fee obligations.** Retrieve finalized participation and fee obligations, with search, filters and payment history. Record payment and the payment ledger depend on FIN-03.
- [x] **FIN-03 — Cash payments and automatic receipts.** Implement full/partial payments, unique references, settlement and automatic downloadable receipts. *Verified in the [consolidated Phase 2 regression](../testing/TEST_RESULTS.md#wf-07-phase-2-consolidated-regression-9-december-2026), 9 December 2026.*
- [x] **FIN-04 — Expenses.** Direct recording and optional supporting evidence, subject to institutional policy. *Verified in the [consolidated Phase 2 regression](../testing/TEST_RESULTS.md#wf-07-phase-2-consolidated-regression-9-december-2026), 9 December 2026.*
- [x] **FIN-05 — Revenue.** Direct recording of non-fee income. *Verified in the [consolidated Phase 2 regression](../testing/TEST_RESULTS.md#wf-07-phase-2-consolidated-regression-9-december-2026), 9 December 2026.*
- [x] **FIN-06 — Transaction corrections and history.** Audited reversals, corrected transactions and historical views. *Verified in the [consolidated Phase 2 regression](../testing/TEST_RESULTS.md#wf-07-phase-2-consolidated-regression-9-december-2026), 9 December 2026.*
- [x] **FIN-07 — Student organizational fee interface.** Own obligations, balances, payment history and receipt downloads. *Verified in the [consolidated Phase 2 regression](../testing/TEST_RESULTS.md#wf-07-phase-2-consolidated-regression-9-december-2026), 9 December 2026.*

### Phase 3 — Clearance operations (6/6)

- [x] **CL-03 — Student clearance interface and duplicated forms.** The exact original Clearance System design is verified from source in §7. Reproduce it and render both copies from one record, with expandable rows, a downloadable PDF and printing. Verify the rendered outputs during acceptance. *Verified in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026), 10 December 2026.*
- [x] **CL-04 — Automatic Student and Treasurer signatures.** Purpose-specific consent, deterministic Treasurer resolution, missing-signature handling and preserved evidence. *Verified in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026), 10 December 2026.*
- [x] **CL-05 — Combined signature requests.** One request action, eligibility checks, distribution, rejection remarks and targeted resubmission. *Verified in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026), 10 December 2026.*
- [x] **CL-06 — Instructor reviews and batch approvals.** Subject, departmental and advisory queues, individual decisions and explicitly selected batch signing. *Verified in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026), 10 December 2026.*
- [x] **CL-07 — Chairperson final signing.** Automatically route eligible final requests and complete clearance upon authorized approval. *Verified in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026), 10 December 2026.*
- [x] **CL-08 — Clearance monitoring and history.** Authorized monitoring, period/section filters and historical records. *Verified in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026), 10 December 2026.*

### Phase 4 — Reports and integration (3/3)

- [x] **FIN-08 — Financial reports and PDF exports.** Direct authorized reports in the existing Reports module. *Implemented 10 December 2026; essential checks passed ([results](../testing/TEST_RESULTS.md#wf-07-fin-08-implementation-checks-10-december-2026)); consolidated verification in INT-04.*
- [x] **INT-02 — Payment reversal and clearance reconciliation.** Reconcile financial requirements, signing eligibility, completion flags and historical evidence. *Implemented 10 December 2026; essential checks passed ([results](../testing/TEST_RESULTS.md#wf-06wf-07-int-02-and-int-03-implementation-checks-10-december-2026)); consolidated verification in INT-04. See §8.4.*
- [x] **INT-03 — Next-semester eligibility integration.** Reuse existing previous-clearance and verified non-enrollment exception rules. *Implemented 10 December 2026; essential checks passed ([results](../testing/TEST_RESULTS.md#wf-06wf-07-int-02-and-int-03-implementation-checks-10-december-2026)); consolidated verification in INT-04. See §8.5.*

### Phase 5 — Final verification and activation (2/3)

- [x] **INT-04 — Integrated regression and migration rehearsal.** Full regression and migration/restoration/provisioning rehearsals passed; the dedicated connected cross-session ISSUE-05 real-stack scenario passed 11 December 2026. [Results and evidence](../testing/TEST_RESULTS.md#11-december-2026--final-issue-05-connected-phase-4-acceptance).
- [x] **INT-05 — Controlled LOCAL activation.** **PASS**, 11 December 2026. Applied 12 shared-database migrations and provisioned 1 service, 20 definitions and 27 bindings. Validated LOCAL startup, access, record integrity and LAN mode exclusion. [Activation record](../operations/INT05_Local_Activation_2026-12-11.md)
- [ ] **INT-06 — Final manual acceptance and local commit.** Complete acceptance scenarios, update relevant documentation and workflow evidence, and record final local commit. No automatic push or merge. Manual acceptance includes the physical printer verification of receipts recorded in §12.

| Phase | Tasks | Completed | Status |
| --- | ---: | ---: | --- |
| Shared foundations | 3 | 3 | Complete |
| Financial operations | 7 | 7 | Complete; accepted by the owner 9 December 2026 |
| Clearance operations | 6 | 6 | Complete; verified 10 December 2026, awaiting owner review |
| Reports and integration | 3 | 3 | Implemented with essential checks; consolidated verification in INT-04 |
| Verification and activation | 3 | 2 | INT-04 and INT-05 passed. INT-06 pending. |
| **Total** | **22** | **21** | **In progress (95.45%)** |

Update checkboxes when each task's authorized work and applicable verification are complete. Record actual commits, tests and blockers in the execution log. Follow Inspect → Reconcile → Approve → Implement → Test → Commit, combining authorized work where practical. Avoid repetitive approvals and unrelated tasks. Approval of this plan is not authorization to start coding, modify the owner's database or deploy.

## 2. Purpose and scope

Complete the linked clearance and organizational finance workflows using existing Academic Configuration, Enrollment Verification, fee obligations, clearance requirements, Signature Management, class-owned MIS codes and Hybrid Dynamic Access Control (HDAC).

Prioritize convenient authorized operations, automation and minimal routine approvals, while retaining financial accuracy, signature consent, actual signing assignments, explicit Deny precedence and historical records.

In scope: cash payments, receipts, expenses, other revenue, reports, departmental appointments, signatures, clearance requests/reviews, duplicated clearance forms, historical records and next-semester eligibility.

Out of scope: online payment gateways, new routine approval hierarchies, unrelated redesigns, Group Rating implementation, and automatic LAN/production activation.

## 3. Approved business rules

All 25 decisions below were explicitly approved. Do not seek approval for them again unless a genuine technical or institutional conflict is discovered.

### A. Financial Management

| No. | Decision | Approved rule |
| ---: | --- | --- |
| 1 | Collection start | Automatically available from semester start date; adjustable by Treasurer. |
| 2 | Record payments | Search student, enter amount, confirm payment. |
| 3 | Receipts | Automatically generate a downloadable receipt after every recorded payment. |
| 4 | Incorrect payments | Audited reversal and recording of the correct payment. |
| 5 | Expenses | Treasurer records expenses directly without separate approval. |
| 6 | Expense evidence | Optional attachment unless institutional policy requires evidence. |
| 7 | Revenue | Treasurer records other revenue directly, separately from organizational fees. |
| 8 | Financial reports | Generate and download reports directly using academic-period and date filters. |
| 9 | SSG Advisor | Read-only financial monitoring, transaction summaries and reports. |
| 10 | Previous-semester fees | Allow outstanding payments for closed semesters; archived semesters require controlled correction. |

### B. Clearance Management

| No. | Decision | Approved rule |
| ---: | --- | --- |
| 11 | Clearance availability | Automatically available after Enrollment Verification. |
| 12 | Requests | One Request clearance button distributes all eligible signature requests. |
| 13 | Chairperson request | Automatically send final request once all preceding requirements are signed. |
| 14 | Rejection | Require rejection remarks; resubmit the affected requirement only. |
| 15 | Approval convenience | Individual and batch approval of explicitly selected eligible requests. |
| 16 | Automatic consent | One-time purpose-specific consent at signature setup, revocable for future use. |
| 17 | Missing signature | Save valid payment or enrollment; display missing requirement and complete signing once authorized. |
| 18 | Configuration scope | Per department and semester; previous configurations available to copy; campus-wide if only one department exists. |
| 19 | Personnel replacement | Reassign pending requirements with audit history; preserve completed signatures. |
| 20 | Closed semesters | Unfinished clearance continues; archived records remain protected. |
| 21 | Completed document | PDF download and printing automatically available after final approval. |

### C. Finance and Clearance integration

| No. | Decision | Approved rule |
| ---: | --- | --- |
| 22 | Zero fee | Financially settled without cash transaction; authorized default Treasurer signature. |
| 23 | Reversal after signing | Automatically reconcile financial requirement, preserve original evidence and flag affected clearance for correction. |
| 24 | Completion | Automatically mark Cleared and update next-semester eligibility. |
| 25 | Previous clearance exception | Reuse existing eligibility rules and verified non-enrollment exceptions. |

### Previously approved requirements retained

- Cash only; full and partial payments; multiple eligible Treasurers may collect payments.
- School Admin configures the semester organizational fee in Academic Configuration.
- Three transaction categories: organizational fees, expenses and other revenue.
- Full settlement is required before manual subject and departmental requests.
- Exactly one valid full-settlement transaction: actual processing Treasurer signs automatically. Multiple transactions: configured default Treasurer signs, even when the same Treasurer processed them.
- Student signature is automatic; subject, departmental and Class Adviser signatures require manual approval. Chairperson signs last; no subsequent School Admin approval.
- Technical Super Admin configures four departmental positions; subject and Class Adviser signatories resolve from academic assignments.
- One clearance per student per semester, displayed as two identical copies in one interface using the exact existing Clearance System design.
- Minimum nine subject rows per copy, blank unused rows and dynamic expansion for longer lists.
- Preserve historical personnel, signatures, financial and academic records.
- Retain HDAC v2.7 and the existing Workspace UI/UX.

## 4. Overall workflow

1. School Admin configures academic periods, curricula, class sections, instructors, MIS codes, advisers and organizational fee.
2. Technical Super Admin configures departmental signatories for the applicable semester and department.
3. Student finalizes Enrollment Verification. Existing atomic finalization creates or retrieves participation, fee obligation and clearance without duplicates.
4. Student signature is automatically applied when registered and authorized.
5. Treasurer records cash payments. Each valid payment generates a receipt and updates the balance.
6. Full settlement (or approved zero fee) triggers resolution and application of the authorized Treasurer signature.
7. Student requests clearance once. All eligible subject, departmental and advisory requests are distributed.
8. Assigned Instructors approve individually or in selected batches, or reject with remarks. Student resubmits only affected requirements.
9. When all preceding requirements are valid and complete, the final Chairperson request is automatically sent.
10. Chairperson signs. System marks Cleared, enables completed PDF/printing and re-evaluates next-semester eligibility.

```mermaid
flowchart TD
    A[Academic configuration] --> B[Signatory configuration]
    B --> C[Enrollment Verification]
    C --> D[Fee obligation]
    C --> E[Semester clearance and Student signature]
    D --> F[Cash payments and receipts]
    F --> G[Full settlement]
    G --> H[Automatic Treasurer signature]
    H --> I[Combined clearance request]
    E --> I
    I --> J[Subject, departmental and advisory approvals]
    J --> K[Department Chairperson final approval]
    K --> L[Cleared, PDF and next-semester eligibility]
```

Zero-fee obligations bypass cash payments, not signature authorization. Other revenue and expenses do not affect an individual fee obligation.

## 5. Navigation and user experience

Retain the existing three-level navigation hierarchy: primary sidebar modules, secondary in-page mini-features, tertiary sub-features. Actions are not navigation levels. Use sentence case, existing dashboard shell, responsive layout and Appearance settings.

### Clearance management

| Secondary mini-feature | Tertiary destinations / purpose | Default users |
| --- | --- | --- |
| My clearance | Current clearance, requests, semester history, PDF/print | Student |
| Clearance reviews | Subject signatories; Departmental signatories; Advisory signatories | Assigned or appointed Instructor |
| Clearance monitoring | Completion and historical monitoring | Authorized School Admin |
| Signatory configuration | Departmental appointments and previous-semester copy | Technical Super Admin |

### Financial management

| Secondary mini-feature | Tertiary destinations / purpose | Default users |
| --- | --- | --- |
| Overview | Statistics, filters, collection settings | Treasurer; scoped read-only monitoring for SSG Advisor |
| Enrolled students | Obligations, payments and histories | Treasurer |
| Transactions | Organizational fees; Expenses; Revenue | Treasurer |
| My organizational fee | Own balance, payment history and receipts | Student |

Financial reports use the existing **Reports** primary module, not a duplicate Reports mini-feature inside Financial Management. This follows the consolidated navigation plan. All destinations remain permission-based.

## 6. WF-07 Financial Management specifications

### FIN-01 — Overview and payment collection settings

Provide school-year, semester and date filters, collection status, paid/partial/unpaid counts, financial charts and Treasurer-adjustable payment start date.

| Metric | Definition |
| --- | --- |
| Total fee obligations | Sum of applicable semester obligations |
| Organizational fees collected | Valid payments net of reversals |
| Outstanding fees | Unsettled obligation balances |
| Other revenue | Non-fee income net of applicable corrections |
| Expenses | Expenses net of applicable corrections |
| Net cash inflow | Collections + other revenue − expenses; excludes opening balances |
| Collection progress | Collected amount / applicable obligations; handle zero denominator |

Collection becomes available automatically from semester start; Treasurer may adjust the start date without separate routine approval. Allow outstanding settlements for closed periods; archived periods require controlled correction. Collection settings do not alter official semester dates or approved fee amounts.

### FIN-02 — Enrolled students

Retrieve finalized semester participation and corresponding fee obligation. No manually maintained duplicate student list.

Search by CTU-G ID, name, course or class section. Filter by period, class section and payment status.

Table: CTU-G ID, student name, class section, fee, amount paid, balance, status and actions (Record payment, Payment history). Support paid, partial and unpaid states; zero fee is settled without a fabricated transaction.

#### FIN-01 implementation

The overview reads `GET /api/v1/finance/operations/overview/<semester_id>/` with optional `date_from` and `date_to` campus dates. The semester position is always the current total and ignores the dates. It reports total obligations, collected and outstanding amounts, Paid, Partial and Unpaid counts, approved zero-fee and missing-obligation counts, and collection progress. Progress is `null` with a stated reason when no amount is assessed. Amounts are exact decimal strings.

Date filters scope activity only, by Asia/Manila calendar date. Fees assessed is available now. Organizational fees collected (FIN-03), other revenue (FIN-05), expenses (FIN-04) and net cash inflow report `unavailable` with their dependency and never show zero. Reversals are not applicable until FIN-06. `ACTIVITY_SOURCES` in `apps/finance/operations.py` lists each source, so later tasks replace an entry without changing the response shape.

`finance_collection_settings` holds at most one shared setting per semester. Without a setting, collection opens on the official semester start. An eligible Treasurer can set or clear another start date without further approval through `POST /api/v1/finance/operations/collection-settings/<semester_id>/`. The date must fall between 1 January of the school year's start year and the semester end. Each write takes the shared service, permission and account locks in one durable MySQL transaction, checks `expected_version`, increments the version and records old and new values in `finance_audit_logs`. It never changes semester dates, the fee schedule, revisions or obligations.

| Semester status | Collection | Start-date setting |
| --- | --- | --- |
| Draft | Not available until obligations exist | Can be preset |
| Active or Deactivated | Open from the effective start date | Editable |
| Closed | Outstanding fees remain collectible | Read-only, 409 `period_closed` |
| Archived | Protected | Read-only, 409 `period_archived`; controlled correction belongs to FIN-06 |

Access reuses the canonical v2.7 codes without a catalogue change. The selected Treasurer context needs `finance.summary.read`, and the setting also needs `finance.payments.record`. The selected SSG Advisor context gets read-only monitoring through `finance.monitoring.overview.read`. An Admin context is refused; the School Admin keeps fee-setting authority in Semester fees. Treasurer and Advisor contexts count only with verified appointment provenance under the ordinary-role runtime. Account-specific Deny wins. The session returns navigation hints for the selected context; Django authorizes every request.

Financial management → Overview shows the period picker, the activity date filter, collection status with the Treasurer's **Adjust start date** dialog, position tiles, a progress meter, a settlement bar with a legend table, and activity tiles. Monitoring shows a read-only notice and no adjustment control. The daily collection chart appears once FIN-03 records payments.

#### FIN-02 implementation

`GET /api/v1/finance/operations/students/<semester_id>/` lists the finalized semester participations with their obligations. No separate roster exists. Parameters are `q` (CTU-G ID, name, course or class section, up to 60 characters), `section_id`, `status` (`unpaid`, `partial`, `paid` or `missing`) and `page` (25 rows, up to page 2000). One query set loads every row, so the query count does not grow with the page. Each row returns CTU-G ID, name, class section, fee, amount paid, balance, status and actions.

`finance.0003` adds the settlement projection to `finance_fee_obligations`: `paid_amount`, `settled_at` and the `Unpaid`, `Partial` and `Paid` statuses, guarded by two CHECK constraints. An approved ₱0.00 fee is `Paid` when created, without a transaction; the migration reconciles existing zero-fee obligations. A finalized participation without an obligation is reported as `missing_obligation` with empty amounts. It is an inconsistency, never a zero fee.

**Payment history** (`GET /api/v1/finance/operations/obligations/<obligation_id>/`) shows the assessed snapshot, approved revision number, assessment time and settlement. The cash ledger is reported `unavailable` until FIN-03, never as an empty verified history. **Record payment** is shown disabled with its FIN-03 dependency. Access needs the selected Treasurer context with `finance.payments.read`; Advisor and Admin contexts are refused.

#### FIN-01 and FIN-02 verification

All checks used disposable MySQL 8.4.13 databases, synthetic accounts and mocked or isolated browsers. The owner's `ctug_workspace` database, settings and credentials were not used.

| Check | Result |
| --- | --- |
| `apps.finance.test_financial_operations` (32 tests: aggregation, zero denominator, missing obligations, authorization, Deny, gates, collection setting, concurrency, search and filters, query count, zero fee, CHECK constraints, HTTP and CSRF, readiness, migration rehearsal) | Passed with the finance and admin suites, 69/69, rerun after the search correction |
| Full backend regression, eight isolated groups | 2,770 tests. One failure: the new model lacked its Django admin registration. Registered view-only; the group rerun passed 313/313 |
| Migration drift and `manage.py check` | No changes; no issues |
| Frontend unit, lint, type-check and build | 343/343, clean, clean, built with the existing password-strength chunk warning |
| Finance browser test with synthetic API responses | 11/11, including six appearances at 360, 768, 1024 and 1440 px |
| Full browser suite, serial (`npm run test:registration-ui`) | 275/275 across 32 files |
| Real stack (`python scripts/verify_fin0102_live.py`) | Disabled, active, Deny, Closed and Archived modes passed with 64 layout checks |
| npm and Python dependency audits | Zero advisories |

Three defects surfaced during verification and were corrected. `CollectionSetting` needed a view-only Django admin registration. Searching for a class section as displayed, such as `BSIT - 1A`, returned nothing until spaces around the hyphen were removed before splitting words. The Overview navigation item also required `finance.payments.read` even though Django serves the Treasurer overview with `finance.summary.read`. While the switch is on, the item now also accepts `finance.summary.read` and follows the session hint. An Explicit Deny of `finance.payments.read` hides only Enrolled students. [Commands and evidence](../testing/TEST_RESULTS.md#wf-07-fin-01-and-fin-02-8-december-2026)

### FIN-03 — Organizational fee transactions

| Field | Source |
| --- | --- |
| Student | Selected by Treasurer |
| Academic period | Selected obligation |
| Fee amount | Existing obligation snapshot |
| Outstanding balance | Calculated from valid ledger entries |
| Amount received | Treasurer input |
| Method | Cash |
| Transaction reference | System-generated unique reference |
| Processed by | Authenticated Treasurer account and acting role |
| Recorded timestamp | System-generated |

Workflow: select student → review balance → enter amount → confirm → record payment and receipt → update balance and clearance settlement.

Allow full/partial payments by multiple Treasurers. Validate positive amounts with exact decimal arithmetic; prevent overpayments, concurrent duplicate payments and duplicate receipts. Automatically generate an individual downloadable receipt for every recorded payment, including partial payments. Preserve receipt identity and attribution after reversal; do not represent reversed receipts as current proof of settlement.

#### Receipt clarification (owner, 8 December 2026)

This clarifies FIN-03; it adds no task. The receipt reuses the design and structure of the original SSG Finance Treasurer receipt from `SSG_Finance.zip` (`treasurer_dashboard.cshtml`), not its database, authorization or transaction architecture, and not the Student dashboard's single-copy receipt. One page holds the Treasurer's Copy, a dashed "✂ cut here" line and the Owner's Copy. The paper is 620 px wide, set in Arial, with the receipt number in red (`#c00`), bold underlined values, a bold italic status and a right-aligned signature block, and no logo or watermark. The fields are exactly Receipt No., Date, Name, ID Number, Course/Year/Section, S.Y.-Semester, Amount Paid, Amount in words, Status (cumulative after the payment), Received by (the processing Treasurer) and the signature. The receipt code or number is typed by the Treasurer: it is never generated, suggested or prefilled. The system keeps its own internal reference. The PDF is 216 × 330 mm with an 8 mm margin; print uses a 12 mm margin. The viewer's Preview, Download PDF, Print and Close controls sit outside the printable area. The paper stays white in all six appearances, and long values wrap instead of being clipped. A failed download never creates another payment or receipt. Signing needs receipt-specific authorization and never reuses clearance consent; an unsigned receipt keeps the printed name over the line and the payment stays valid.

#### FIN-03 implementation

**Status: Complete and verified** in the consolidated Phase 2 regression (9 December 2026). Default-off behind `WORKSPACE_FINANCE_PAYMENTS_ENABLED` and `VITE_WORKSPACE_FINANCE_PAYMENTS_ENABLED`; each requires the FIN-02 switch. Development feature `wf07.cash_payments` with readiness check `fin_cash_payments`.

* **Data.** `finance.0004` adds `finance_fee_payments`, the append-only cash ledger, and `finance_fee_receipts`, one per payment ([migration log](../database/MIGRATION_LOG.md#fin-03-cash-payments-and-receipts--8-december-2026)). Each payment stores the internal reference `FP-YYYYMMDD-XXXXXXXX`, a per-obligation sequence, exact `balance_before` and `balance_after`, the processing Treasurer, the acting role and `recorded_at`. Database CHECK constraints keep the method Cash, the currency PHP, 0 < amount ≤ 100000.00 and `balance_after = balance_before − amount ≥ 0`.
* **Recording** (`POST /api/v1/finance/operations/payments/`). A selected Treasurer context needs `finance.payments.record` and `finance.receipts.issue`. One durable transaction locks the permissions, account, semester, obligation and signature, then re-checks the period and the balance the Treasurer reviewed. It refuses overpayment, a used receipt number (case-insensitive, across every period) and a settled or ₱0.00 fee. It posts the payment and its receipt together, updates the obligation projection and re-sums the ledger, and writes the audit entry. An idempotency key per confirmation makes a retry return the original instead of recording twice. Multiple Treasurers may collect from the same student; each payment is attributed to its own Treasurer.
* **Periods.** Collection opens on the official or adjusted start date. Active, Deactivated and Closed semesters stay collectible; Archived semesters refuse payments (corrections belong to FIN-06).
* **Receipts.** The stored `content` snapshot and its SHA-256 are what both copies print; a mismatch is never served. `sign_receipt` applies the Treasurer's current signature to that receipt only, and the exact version and digest are kept, so a later signature change does not alter issued receipts. The signature image is served only through an authorized, no-store endpoint. The browser builds the PDF from the rendered receipt with no new dependency, and print shows only the receipt.
* **Interfaces.** Enrolled students → Record payment: amount, an empty receipt-number field and an optional signature, then a review and confirmation step, after which the receipt opens. Payment history lists each payment with Preview receipt. The new Transactions → Organizational fees view offers search, a date filter, totals and Preview receipt. The Overview takes collected fees, activity and the daily collections chart from the ledger.
* **CL-04 evidence.** `apps/finance/settlement.py` reports read-only settlement from the ledger. Exactly one payment that settled the full fee names its processing Treasurer. Several payments, or an approved ₱0.00 fee, name the semester's configured Default Organization Treasurer; no payment is fabricated. Nothing signs a clearance requirement or marks a Student Cleared.

**Decisions and open items for the owner.**

* *Receipt-number uniqueness.* The scope is global and case-insensitive (`OR-1` and `or-1` collide in any period), matching the original system's unique receipt number. Only a technical format is enforced: at most 50 characters, letters and digits optionally separated by `-`, `/` or `.`. The institution's receipt-booklet format and any per-year or per-semester scope remain unresolved institutional policy.
* *Collection settings permission.* The FIN-01 collection start date reuses `finance.payments.record`, so every Treasurer who can record payments can also change the shared start date. This matches the approved rule that Treasurers adjust it without further approval. If the institution wants these separated, a dedicated code (for example `finance.collection_settings.manage`) would need a catalogue change; none was made.
* *Receipt access.* Any eligible Treasurer may view and reprint any campus receipt. Admin and SSG Advisor contexts cannot read receipts or transactions. Student access belongs to FIN-07.
* *PDF.* As in the original, the downloaded PDF holds an image of the receipt, so its text is not selectable; printed output keeps selectable text. The image keeps its aspect ratio; the original stretched a tall receipt to fit the page.

### FIN-04 — Expenses

Treasurer records expenses directly without additional routine approval.

| Field | Requirement |
| --- | --- |
| Expense description | Required |
| Category | Proposed categories: Supplies, Events and activities, Transportation, Printing, Other |
| Amount | Required, positive |
| Expense date | Required |
| Supporting evidence | Optional unless institutional policy requires it |
| Academic period | Recorded |
| Responsible Treasurer, reference, timestamp | Recorded automatically |

Validate supporting receipt images/documents and protect attachment access. Preserve original history when correcting expenses. Categories and exact file constraints are illustrative technical details to reconcile.

#### FIN-04 implementation

**Status: Complete and verified** in the consolidated Phase 2 regression (9 December 2026). Default-off behind `WORKSPACE_FINANCE_EXPENSES_ENABLED` and `VITE_WORKSPACE_FINANCE_EXPENSES_ENABLED`; each requires the FIN-01 switch. Development feature `wf07.expenses` with readiness check `fin_expenses`.

* **Data.** `finance.0005` adds `finance_expenses`, the append-only expense ledger, and `finance_evidence_files`, private evidence bytes in the database row ([migration log](../database/MIGRATION_LOG.md#fin-04-expenses-and-private-evidence--8-december-2026)). Each expense stores the reference `EX-YYYYMMDD-XXXXXXXX`, category, description, exact amount (0 < amount ≤ 1,000,000.00), expense date, academic period, optional evidence, the recording Treasurer, the acting role and `recorded_at`. Expenses never reference fee obligations, so they cannot change a balance or settlement. Rollback is refused once an expense or evidence file exists.
* **Recording** (`POST /api/v1/finance/operations/expenses/`). A selected Treasurer context needs `finance.expenses.record`; attaching evidence also needs `finance.expense_images.attach`. There is no routine approval. One durable transaction locks the permissions, account and semester, refuses Archived (protected) and Draft (not started) periods, checks that the expense date is not in the future and falls within the school year, stores the evidence and writes the audit entry. An idempotency key makes a retried confirmation return the original.
* **Evidence.** PNG, JPEG or PDF, at most 2 MiB, recognised by content rather than the declared type. Image sides must be 16 to 10,000 px and at most 40 megapixels. PDFs must not be encrypted and must not contain JavaScript, launch or open actions, embedded files, form submission, rich media or XFA, in the raw file or in decoded text streams. Files are served only to authorized Treasurer ledger readers (`finance.ledger.read`) as no-store attachments with `nosniff`, a sandbox CSP and a digest check; there is no public URL. The browser reduces photos larger than 2 MB to JPEG at most 2000 px on the longer side, which also removes their metadata; PDFs are never altered.
* **Interfaces.** Transactions now has tabs: Organizational fees (FIN-03) and Expenses. Expenses offers search by reference, description or recording Treasurer, category and date filters, totals, pagination, a two-step Record expense dialog and a details view with evidence preview or download. The Overview reports expenses by expense date; net cash inflow stays unavailable until FIN-05 provides other revenue.

**Decisions and open items for the owner.**

* *Categories.* The proposed set (Supplies, Events and activities, Transportation, Printing, Other) is used as stored codes. The institution's official category list is unresolved.
* *Evidence.* Optional, as approved. Whether any expense type requires evidence, and the exact formats and size, remain institutional policy; 2 MiB and PNG/JPEG/PDF are technical bounds. Uploaded images keep their metadata unless the browser reduced them.
* *Amount bound.* 1,000,000.00 per expense is a technical sanity bound, not a policy amount.
* *Periods.* Expenses follow the collection rule: Active, Deactivated and Closed semesters accept entries; Draft and Archived do not.

### FIN-05 — Other revenue

Treasurer records non-fee income directly. Required: source, description, positive amount and revenue date. Optional supporting evidence; preserve academic period, responsible account, transaction reference and timestamp.

Examples: fundraising, donations and authorized event proceeds. Do not double-count organizational fees as other revenue.

#### FIN-05 implementation

**Status: Complete and verified** in the consolidated Phase 2 regression (9 December 2026). Default-off behind `WORKSPACE_FINANCE_REVENUE_ENABLED` and `VITE_WORKSPACE_FINANCE_REVENUE_ENABLED`; each requires the FIN-01 switch. Development feature `wf07.revenue` with readiness check `fin_revenue`.

* **Data.** `finance.0006` adds `finance_other_revenue`, an append-only ledger separate from fee payments ([migration log](../database/MIGRATION_LOG.md#fin-05-other-revenue--8-december-2026)). Each entry stores the reference `RV-YYYYMMDD-XXXXXXXX`, source (up to 120 characters), description, exact amount (0 < amount ≤ 1,000,000.00), date received, academic period, optional evidence in the FIN-04 private evidence table, the recording Treasurer, the acting role and `recorded_at`. Rollback is refused once a revenue entry exists.
* **Separation from fee payments.** A revenue entry has no student, obligation, payment or receipt reference, so it cannot settle an obligation, issue a receipt or be counted as a collection. Fee collections come only from FIN-03 payments. The Overview's collected, outstanding and progress figures are unchanged by revenue.
* **Recording** (`POST /api/v1/finance/operations/revenue/`). A selected Treasurer context needs `finance.funds.record` ("record attributable non-fee funds"), with or without evidence; the catalogue has no separate revenue-evidence code. There is no routine approval. The transaction, period rules, date checks, evidence validation, audit entry and retry safety are the same as FIN-04.
* **Interfaces.** Transactions gains a Revenue tab with search by reference, source, description or recording Treasurer, date filters, totals, pagination, a two-step Record revenue dialog and details with evidence. The Expenses and Revenue screens share one list panel and one record dialog. The Overview reports other revenue by date received, and net cash inflow (collections + other revenue − expenses; no opening balance, not cash on hand) once FIN-03, FIN-04 and FIN-05 are all on.

**Decisions and open items for the owner.**

* *Source.* Free text with examples, not a fixed list, because no official source list was approved.
* *Misclassified fee payments.* The system cannot tell whether a Treasurer typed a fee payment as revenue. The screens say that fee payments belong under Organizational fees, and FIN-06 corrects a mistaken entry by reversal. No keyword refusal was added, because it would invent policy.
* *Bounds and periods* follow FIN-04.

### FIN-06 — Corrections and transaction history

Provide separate transaction lists with search, date/period filters, details, responsible accounts and appropriate correction actions.

Incorrect payment: create an audited reversal referencing the original, with reason, actor and timestamp, then record the correct payment. No silent editing or deletion of posted payments. Preserve original evidence and link corrections. Expense and revenue corrections follow the same traceable-history principle; exact mechanics depend on existing schema.

Example: original erroneous ₱300 payment, −₱300 reversal, corrected ₱200 payment; valid collection becomes ₱200. A bookkeeping reversal alone is not proof that physical cash was refunded.

#### FIN-06 implementation

**Status: Complete and verified** in the consolidated Phase 2 regression (9 December 2026). Default-off behind `WORKSPACE_FINANCE_CORRECTIONS_ENABLED` and `VITE_WORKSPACE_FINANCE_CORRECTIONS_ENABLED`; each requires the FIN-01 switch. Reversing or correcting a kind also needs that kind's switch (FIN-03 payments, FIN-04 expenses, FIN-05 revenue). Development feature `wf07.corrections` with readiness check `fin_corrections`.

* **Data.** `finance.0007` adds three append-only reversal tables, `finance_fee_payment_reversals`, `finance_expense_reversals` and `finance_revenue_reversals`, and a nullable, unique `corrects_reversal_id` on `finance_fee_payments`, `finance_expenses` and `finance_other_revenue` ([migration log](../database/MIGRATION_LOG.md#fin-06-corrections-and-transaction-history--9-december-2026)). Each reversal names exactly one original (unique), and stores the reference (`RP-`, `RE-` or `RR-YYYYMMDD-XXXXXXXX`), the reason (required, up to 500 characters), the reversed amount, the reversing Treasurer, the acting role and `reversed_at`. Payment reversals also keep the obligation's valid paid total before and after. No original row is edited or deleted. Rollback is refused once any reversal exists.
* **Reversal** (`POST /api/v1/finance/operations/payments/{id}/reversal/`, `…/expenses/{id}/reversal/`, `…/revenue/{id}/reversal/`). A selected Treasurer context needs the kind's recording code (`finance.payments.record`, `finance.expenses.record` or `finance.funds.record`); the catalogue has no separate reversal code, and there is no routine approval. One durable transaction locks, in order, the semester, the obligation (payments), the original and the reversal. An entry can be reversed once. Archived semesters refuse reversals; Active, Deactivated and Closed semesters accept them, whether or not collection is open. For a payment, the obligation is resettled from its remaining valid payments: Partial if some remain, Unpaid if none, and the settlement time is cleared. The receipt stays on record and is shown as reversed. Each reversal writes an audit entry (`finance.payment.reverse`, `finance.expense.reverse` or `finance.revenue.reverse`). Retries with the same key return the original reversal; reusing a key with different details is refused.
* **Corrected entry.** The ordinary recording endpoints accept an optional `corrects_reversal_id`. A corrected payment must be for the reversed payment's obligation; a corrected expense or revenue entry must be of the same kind and semester. Each reversal has at most one replacement (`already_corrected`). The corrected entry follows the ordinary recording rules, so a corrected payment needs open collection and an outstanding balance. It gets a new reference and, for payments, a new receipt with a receipt number the Treasurer types. It is audited as a corrected entry.
* **Totals.** Reversed entries remain listed and marked, but every total counts valid entries only: obligation settlement, Transactions and ledger totals, daily collections, collected, expenses, other revenue and net cash inflow. When FIN-06 is on, the Overview reports reversals by reversal date for each kind that is on.
* **History views.** Organizational fees, Expenses and Revenue show each entry's validity, its reversal (reference, date, reason, responsible Treasurer) and correction links in both directions. Payment history under Enrolled students and the receipt view show the same. An SSG Advisor context with `finance.monitoring.transactions.read` gets a read-only Transactions view (`GET /api/v1/finance/operations/monitoring/transactions/{semester_id}/`). It is redacted: date, reference, amount, validity, reversal reference and date, and the expense category. It has no student identity, receipt number, description, reason, evidence or responsible account.
* **Interfaces.** Reverse is a two-step dialog: reason, then a confirmation that states the effect and that no refund is recorded. On success it offers Record corrected payment, expense or revenue, which opens the ordinary recording dialog linked to the reversal. Category, source, description and date are prefilled; amount, evidence and receipt number are not. Requests are never retried automatically; an unconfirmed outcome locks the dialog until the list is reloaded.

**Decisions and open items for the owner.**

* *Refunds.* A reversal is bookkeeping only. The screens and the confirmation step say that it does not record a cash refund. No refund workflow was added.
* *Reason policy.* Required, up to 500 characters, no minimum length or fixed reason list. The institution may want a fixed list.
* *Who reverses.* The Treasurer who records the kind. No second approval was added, as instructed.
* *Advisor field set.* The redacted summary fields above are a proposal for FIN-08 to confirm.
* *Printed receipts.* **Resolved 9 December 2026.** A reversed receipt shows the on-screen notice. Both copies also carry a REVERSED mark in the preview, the print and the downloaded PDF. The mark shows the reversal reference, its date and time, and "Not valid for the current settlement". It sits beside the signature block, so the approved layout and page size are unchanged. The stored receipt, including its typed number, snapshot and digests, is not changed, and a valid receipt shows no mark. Copies printed or downloaded earlier carry no mark. The owner accepted the correction, its wording and its placement on 9 December 2026. Physical printer verification belongs to INT-06 manual acceptance (§12). [Evidence](../testing/TEST_RESULTS.md#wf-07-fin-06-reversed-receipt-indicator-9-december-2026)

### FIN-07 — Student organizational fee

Students view only their own obligations, paid amounts, balances, statuses, payment history, period history and individual downloadable receipts. Provide access to My clearance once settled. Retain previous-school-year records. Students do not record their own cash payments.

#### FIN-07 implementation

**Status: Complete and verified** in the consolidated Phase 2 regression (9 December 2026). Default-off behind `WORKSPACE_FINANCE_STUDENT_FEES_ENABLED` and `VITE_WORKSPACE_FINANCE_STUDENT_FEES_ENABLED`; each requires the FIN-03 payments switches. Development feature `wf07.student_fees` with readiness check `fin_student_fees`. No migration.

* **Access.** The selected Student context needs `finance.payments.self.read` for the fee record and `finance.receipts.self.read` for a receipt and its stored signature. Both are existing canonical v2.7 Student bindings, so the catalogue is unchanged. The server takes ownership from the signed-in account. Another account's receipt is answered exactly like an unknown one (404). Any other selected context is refused: an account that also holds the Student role is asked to switch (`student_context_required`), and other accounts get `access_denied`. A Treasurer's own Student context sees only that account's own record.
* **Routes** (`GET /api/v1/finance/my-fees/`, `…/my-fees/receipts/{id}/`, `…/my-fees/receipts/{id}/signature/`). All read only and classified `historical`, so they stay available while onboarding for the Active semester is incomplete. Every period is listed, newest first, including Closed and Archived semesters of earlier School Years.
* **Content.** Each obligation shows the semester and its status, course, year and section, fee, amount paid, balance, settlement status and time, and a ₱0.00 fee settled without payment. Its full payment history lists reference, amount, balance after, receipt number, time and validity. The Student opens, downloads or prints each receipt with the FIN-03 viewer. Staff bookkeeping is left out: the processing account, balance before, reversal reason and reversing account.
* **Reversals.** A reversed payment stays listed, is marked reversed with its reversal reference and date, and no longer counts toward the amount paid. A corrected payment names the payment it replaces. The receipt of a reversed payment shows the on-screen reversal notice. The client refuses a record whose paid amount differs from the sum of its valid payments.
* **Interfaces.** The existing Student navigation item *My organizational fee* becomes live with the switch and the session hint `my_fees` (`my_receipts` for receipts). The page has no action that records, reverses or changes a payment.
* **My clearance.** A settled semester offers *Open My clearance* only when that page is live and open to the session. My clearance is still a planned Phase 3 page, so the link does not appear yet. The existing clearance and fee history under Enrollment verification is unchanged.

**Decisions and open items for the owner.**

* *Payment guidance.* The page says that payments are recorded by an SSG Treasurer when the Student pays in cash. It gives no office, schedule or deadline, because none was approved.
* *My clearance link.* It appears automatically once Phase 3 makes My clearance live. No clearance rule was added here.

### FIN-08 — Financial reports

Use the existing Reports module. Authorized users generate and download reports directly with period/date filters without another routine approval.

| Report | Content |
| --- | --- |
| Collection | Obligations, collections and outstanding balances |
| Expenses | Expenditures by date and category |
| Revenue | Other organizational income |
| Transactions | Combined chronological financial activity |
| Financial summary | Collections, other revenue, expenses and net cash inflow |
| Student payment history | Individual payments and receipts within authorized scope |

Support PDF exports. SSG Advisor accesses only scoped, read-only monitoring projections, transaction summaries and reports, with no mutation authority or unrestricted private payer data/raw evidence. Reconcile direct reporting with existing permissions and mandatory institutional requirements.

#### FIN-08 implementation

**Status: Implementation complete; essential checks passed (10 December 2026). Consolidated verification is part of INT-04.** Default-off behind `WORKSPACE_FINANCE_REPORTS_ENABLED` and `VITE_WORKSPACE_FINANCE_REPORTS_ENABLED`. Each also requires the FIN-03 payments, FIN-04 expenses, FIN-05 revenue and FIN-06 corrections switches. Development feature `wf07.financial_reports`, readiness check `fin_reports`. No migration, no catalogue change and no new permission.

* **Access.** Reports reuse two existing canonical v2.7 codes and their default bindings: `reports.financial.generate` (Treasurer) and `reports.monitoring.financial.read` (SSG Advisor). Each report also requires the FIN-01 to FIN-06 code it draws on, in the selected role context with Explicit Deny precedence, and the active `academic`, `finance` and `reports` services:
  * Collection report and Student payment history: `finance.payments.read`.
  * Expense report and Revenue report: `finance.ledger.read`.
  * Transaction report: both.
  * Financial summary: `finance.summary.read`.
  * The Advisor gets only the Collection report and the Financial summary (`finance.monitoring.overview.read`), and the Expense, Revenue and Transaction reports (`finance.monitoring.transactions.read`). Student payment history and the student lookup are refused.

  Reports are generated on request. They are never stored, drafted or approved, and no additional routine approval was introduced.
* **Routes** (all `GET`, classified staff, `Cache-Control: no-store`; report generation has its own limit of 30 per minute per account):
  * `GET /api/v1/finance/operations/reports/options/`: the allowed types, school years and semesters, categories, statuses, kinds, and the courses and sections of a period.
  * `GET …/reports/students/?q=`: Treasurer only. At least 2 characters; at most 20 accounts that have a fee obligation.
  * `GET …/reports/<type>/`
* **Filters.** Each report accepts only its own filters and refuses any other with a field error:
  * Every report: semester or whole school year (Student payment history may cover all periods) and optional from/to dates.
  * Collection report: course, class section and payment status.
  * Expense report: category.
  * Transaction report: kind; a category with expenses only; a course or section with payments only.
  * Student payment history: the student.

  The same filters drive the records, the totals and the PDF. A report of more than 1,500 records is refused with a request to narrow it, never truncated.
* **Calculation rules.** Every report reuses the FIN-03 to FIN-06 ledgers and their valid-only rules:
  * *Collections* are organizational fee payments net of reversals. *Other revenue* and *expenses* are their entries net of reversals. Amounts are exact `Decimal` and serialized as strings.
  * *Activity* is dated by business date: payments by their recording time in campus days (Asia/Manila), expenses and revenue by their entry dates. An entry reversed at any time up to generation is excluded from the valid totals and still listed, marked reversed with its reversal. Reversal events are listed by their own date for information only. Totals come from the original entries, so nothing is subtracted twice.
  * *Net cash inflow* = collections + other revenue − expenses. It is labelled "not cash on hand", excludes any opening balance and may be negative.
  * *Assessed fees, amount paid and outstanding balance* are the current position at generation time, scoped by period, course, section and status, never by the dates. *Outstanding* = applicable obligations − valid payments.
  * A ledger check compares each obligation's amount paid with its valid payment ledger and reports any mismatch.
* **Reports.**
  * *Collection report*: section groups, then per-student rows (fee, paid, balance, status, and amount collected in the dates when dated) with totals.
  * *Expense report* and *Revenue report*: entries with validity, reversal and correction links, plus the category breakdown for expenses.
  * *Transaction report*: a chronological journal of original entries and reversal events, with totals per kind and net cash inflow when all kinds are shown.
  * *Financial summary*: activity, reversal events, expense categories, the current position, a per-semester breakdown for a school year, and the ledger check.
  * *Student payment history*: each obligation with every payment, receipt number, processing account, validity, reversal and correction.
* **SSG Advisor projection.** Read only. The Collection report has section groups only, with no per-student rows. Expense, revenue and journal rows carry no student, receipt number, description, source, reason or account. Evidence and signatures are never included. The client refuses a redacted report that carries any of these fields.
* **Interfaces.** *Reports → Financial reports* is live with the switch and the session hint `reports`. The page offers one tab per allowed report and a filter form. *Generate report* opens the report viewer, which offers a preview, Download PDF and Print. Before a download or print, the report is requested again with the same filters, so it is authorized again. If the content fingerprint changed, the new report replaces the preview and the reader reviews it first.
* **PDF and paper.**
  * Pages are 216 × 330 mm (8.5 × 13 in) portrait with 12 mm margins and the clearance form's institutional header (CTU and Bagong Pilipinas logos, campus).
  * Page 1 shows the title, academic period, filters, generation time, responsible account and role. Later pages have a running header. Every page has a footer with the generation details and "Page X of N".
  * Tables have fixed column widths and are split between rows. Continuations repeat the heading and column header, the totals stay with the last rows, and every record appears exactly once.
  * The PDF reuses the FIN-03 JPEG-page writer (up to 150 pages). Printing uses the named page `financial-report`.
  * The receipt and clearance designs are unchanged. The paper is white in all six appearances.

**Decisions and open items for the owner.**

* *Advisor field set.* FIN-08 confirms the FIN-06 proposal: aggregate collection groups, and entry rows with reference, date, amount, validity, reversal reference and date, and expense category. Student identity, receipt numbers, free text, reasons, accounts, evidence and signatures are excluded.
* *Opening balance.* No opening or carried-over cash balance exists in the ledger, so net cash inflow is reported as inflow only. Adding a cash-on-hand figure would need an approved opening-balance record.
* *Report size.* At most 1,500 records per report. Larger periods must be narrowed by dates or filters.

## 7. WF-06 Clearance Management specifications

### CL-01 — Departmental signatory configuration

| Position | Resolution / eligibility |
| --- | --- |
| Default Organization Treasurer | Configured eligible Treasurer-role account |
| Computer Lab In-charge | Configured eligible Instructor-role account |
| Organization Adviser | Configured eligible Instructor-role account |
| Department Chairperson | Configured eligible Instructor-role account |
| Class Adviser | Automatically resolved from student's Class Section |
| Subject Instructor | Automatically resolved from actual enrolled class assignments |
| Student | Automatically resolved from finalized participation |

Technical Super Admin manages the four configured positions using eligible-account search by name or CTU-G ID. Scope is department and semester, or campus-wide per semester if there is only one department. Copy previous-semester configuration with eligibility revalidation. Do not assume a degree program is a department; inspect existing representation.

**Confirmed scope.** The owner confirmed one department for clearance at Ginatilan Campus, multiple eligible Treasurers, and existing class-section adviser assignments. Each semester has one campus-wide configuration. Class sections retain their own advisers.

An Instructor may hold multiple positions with independent approval evidence for each requirement. Reassign pending requirements with audit history; do not change completed signatures or historical personnel.

CL-01 stores each appointment as its own historical row. Replacements end the prior row and append the new appointment with actor, role context, and timestamps. Copy previews the immediately preceding academic semester and fills vacant positions using eligible accounts. Copy confirmation rechecks the source and destination and retains source appointment references. Draft, Active, and Deactivated configurations can be managed. Closed and Archived configurations are read-only and may serve as copy sources. The separate unfinished-clearance workflows retain their approved Closed-semester eligibility.

The API requires the existing effective `clearance.signatories.manage` permission and a selected, persisted Technical Super Admin assignment with the composite Admin profile. The canonical legacy Admin binding is retained. The explicit Technical Super Admin context condition applies to all CL-01 API reads and writes. The backend and frontend gates default off and are registered for separately authorized activation.

The original CL-01 checkpoint changed appointments and their history. CL-02 connects these appointments to pending clearance requirements and records each transfer under the same transaction. See the CL-02 scope below for the Closed-semester recovery action.

| Method | Route under `/api/v1/clearance/signatory-configuration/` | Purpose |
| --- | --- | --- |
| GET | `/` | List school years and semesters for the picker. |
| GET | `{semester_id}/` | Read four positions, editability, and previous-semester copy options. |
| GET | `{semester_id}/candidates/?position=…&q=…` | Search eligible accounts by name or CTU-G ID. |
| GET | `{semester_id}/history/?page=…` | Read appointment, replacement and copy history for the selected semester. |
| POST | `{semester_id}/assign/` | Assign or replace one position with the observed current appointment ID. |
| POST | `{semester_id}/copy/` | Confirm the reviewed source semester and eligible appointment IDs. |

The Workspace dashboard exposes Signatory configuration under Clearance after the server confirms the exact permission and selected-context authority. It uses the existing period picker, dialogs, status badges, dashboard styling and history table.

#### CL-01 verification

On 7 December 2026, the final backend run passed 74/74 tests on a separate loopback MySQL 8.4.13 instance with a fresh disposable database. It covered the seven CL-01 tests, schema reconciliation, signatures and sign-offs, enrollment HTTP, canonical bootstrap, HDAC v2.7, and feature readiness. The migration upgrade preserved populated academic, fee, and historical signature data. Concurrent assignment produced one current row and one stale-state refusal.

```text
python manage.py test apps.clearance.test_departmental_appointments apps.academic.test_schema_reconciliation apps.signatures.test_mt04_signatures apps.signatures.test_mt04_migrations apps.academic.test_student_onboarding_http apps.access_control.test_bootstrap_workspace apps.access_control.test_v27_ordinary_management config.test_dev_features --settings=config.test_settings --noinput --verbosity=2
```

Frontend `npm test` passed 332/332. `npm run lint` and `npm run build` passed. Vite reported a large-chunk warning. The following browser run passed 13/13 with synthetic API responses, including all six appearances at 360, 768, 1024, and 1440 px, keyboard interaction and focus return, copy and confirmation, archived read-only behavior, and permission-gated navigation.

```text
node --test tests/browser/signatory-configuration-errors.test.mjs tests/browser/role-context-permissions-errors.test.mjs tests/browser/semester-fees-errors.test.mjs
```

### CL-02 — Clearance creation and requirements

Finalization creates or retrieves one clearance per student and semester in the enrollment and fee-obligation transaction. MySQL retains the unique participation reference and the unique clearance and requirement key. The seven-subject case creates thirteen requirements. Blank rows in the CL-03 form are presentation only.

| Requirement | Assignment evidence |
| --- | --- |
| Subject Instructor, one per enrolled subject | Finalized subject and actual offering, with its eligible Instructor assignment |
| Class Adviser | Eligible adviser for the student's actual section |
| Student signature | Student on the finalized participation |
| Computer Lab In-charge, Organization Adviser, Department Chairperson | Separate protected links to the eligible current CL-01 appointments for the same semester |
| Organization Treasurer | Pending assignment until settlement evidence is implemented. One qualifying full payment selects its processing Treasurer. Multiple qualifying payments or approved zero fee use the configured default. Outstanding balances produce no automatic approval. |

The owned summaries show unresolved assignments and identify Treasurer assignment as dependent on settlement. Missing appointments, advisers and saved signatures leave requirements pending while enrollment remains valid. An assigned requirement grants no new signing authority. The existing signing service remains gated and its ordinary route remains unmounted.

| Legacy record state | Reconciliation |
| --- | --- |
| Pending unsigned School Admin final with consistent stored enrollment and fee-requirement evidence in a non-Archived semester | Keep its original row as `Superseded` and link it to the new pending Chairperson requirement. Create the other missing positions. Preserve the original subjects, fee requirement, participation and obligation. |
| Signed or evidence-bearing School Admin final on an uncleared record | Preserve the approval and original requirement. The owned non-Archived summary identifies the record for review. Conflicting or incomplete enrollment or requirement evidence also stays available for review. |
| Cleared historical or Archived clearance | Preserve its stored requirements and completion state. |

Each sign-off keeps its original signer, acting role, time, signature version and hash. The protected requirement foreign key allows retained historical sign-offs and at most one current slot. INT-02 still owns audited retirement, validity reconciliation and re-signing. See the [migration log](../database/MIGRATION_LOG.md#cl-02-clearance-requirements-and-legacy-reconciliation--7-december-2026).

Appointment replacement and copy update only unsigned pending requirements for their own semester and position. Each transfer retains the prior and new signatories and appointment references, with actor, role, time and any copy source on the new appointment. A separate Closed-semester action is available to the same authorized Technical Super Admin context when the selected position has transferable pending work and the candidate is eligible. Ordinary Closed configuration remains read-only. Archived periods offer no recovery action. The existing HDAC effective permission and Explicit Deny remain authoritative.

The Student enrollment, semester and history screens use the existing Workspace components and appearance system. Their validators accept both the expanded and legacy summary shapes. Separate activation still requires the current clearance migrations. See the [implemented schema](../database/full_schema.dbml).

#### CL-02 verification commands

The isolated suites use a new disposable database on a separate loopback MySQL 8.4.13 server. The browser suites use synthetic API responses in the existing dashboard.

The 232-test backend suite passed 231 tests. Its bootstrap test fixture omitted the new clearance schema readiness result. Adding the real readiness check to the fixture resolved the failure. The bootstrap and launcher rerun passed 19/19. The focused signature, concurrent finalization and cross-semester reassignment run passed 20/20. Fresh schema reconciliation passed 2/2 and the migration drift check reported no changes. The populated upgrade kept the original approvals and fee records and refused rollback after recording supersession.

Frontend unit tests passed 333/333 and browser tests passed 28/28. Lint, production build and Git diff validation passed.

```text
python manage.py test apps.clearance.test_clearance_requirements apps.clearance.test_departmental_appointments apps.academic.test_student_onboarding apps.academic.test_student_onboarding_http apps.academic.test_student_onboarding_concurrency apps.academic.test_wf1101_residual apps.academic.test_schema_reconciliation apps.academic.test_academic_configuration apps.academic.test_academic_migration_0005 apps.academic.test_academic_migration_0007 apps.academic.test_academic_migration_0008 apps.academic.test_academic_migration_0009 apps.academic.test_academic_migration_0010 apps.finance.test_semester_fees apps.signatures.test_mt04_signatures apps.signatures.test_mt04_migrations apps.access_control.test_bootstrap_workspace apps.access_control.test_instructor_class_lists_provisioning apps.access_control.test_v27_ordinary_management config.test_dev_features --settings=config.test_settings --noinput --verbosity=2
python manage.py test apps.access_control.test_bootstrap_workspace config.test_dev_features --settings=config.test_settings --noinput --verbosity=2
python manage.py test apps.clearance.test_clearance_requirements.ClearanceRequirementTests.test_copy_and_closed_recovery_keep_clearance_assignments_in_their_own_semesters apps.signatures.test_mt04_signatures apps.academic.test_student_onboarding_concurrency --settings=config.test_settings --noinput --verbosity=2
python manage.py test apps.academic.test_schema_reconciliation --settings=config.test_settings --noinput --verbosity=2
python manage.py makemigrations --check --dry-run --settings=config.settings
npm test
npm run lint
npm run build
node --test tests/browser/signatory-configuration-errors.test.mjs tests/browser/student-onboarding-errors.test.mjs tests/browser/student-dashboard-boundary-errors.test.mjs
git diff --check
```

### CL-03 — Student clearance interface and PDF

Reproduce the **exact original Clearance System form design** verified in `School_Clearance.zip`. Its student fields are name, course/year/section, and ID number. Its subject table shows subject code, title/description, Instructor name, and signature.

Six additional positions appear below the subject table:

| Left column | Right column |
| --- | --- |
| Organization Treasurer | Student signature |
| Computer Lab In-charge | Organization Adviser |
| Class Adviser | Department Chairperson |

| Property | Requirement |
| --- | --- |
| Persisted record | One clearance per student per semester |
| Rendered copies | Two identical forms within one interface |
| Minimum subject rows | Nine per copy |
| Fewer than nine subjects | Blank remaining rows |
| More than nine subjects | Dynamically extend both copies |
| Student and Instructor details | Actual enrollment and assignment data |
| Signatures | Authorized electronic signatures, exact version evidence |
| Completed document | Automatically downloadable and printable PDF |

Both copies read the same record and update together. Controls, payment status and progress sit outside the original form. Preserve layout and signatures in PDF/print; paginate longer lists without clipping. Historical output uses preserved evidence, not mutable current assignments.

#### Verified original design reference

The owner-supplied `School_Clearance.zip` was inspected beside the repository at `../School_Clearance.zip` (SHA-256 `358762ae19f848bbeaa38d064ae2443ea1a3a51f87c6df51feac9a0ff7183837`). The CL-03 source-retrieval prerequisite is satisfied by static verification of the presentation markup, stylesheet, and assets.

| Archive member | Verified presentation reference |
| --- | --- |
| `School_Clearance/Views/Student/DownloadPdf.cshtml` | Primary form. One document layout is rendered twice around the student-copy divider. Includes the academic-period toolbar, institutional header, tables, signatory blocks, and rankings footer. |
| `School_Clearance/wwwroot/css/download-pdf.css` | Form typography, table proportions and borders, signature placement, preview width, and declared print settings. |
| `School_Clearance/Views/Student/Clearance.cshtml` | Student-facing period selector and subject and signatory status tables. |
| `School_Clearance/Views/Instructor/SubjectClearance.cshtml` | Instructor review tabs, request tables, and signed history presentation. |
| `School_Clearance/Views/Staff/Signatories.cshtml` | Staff clearance requests and signed-status table presentation. |
| `School_Clearance/wwwroot/images/` | `Cebu_Technological_University_Logo.png`, `Bagong_Pilipinas_logo.png`, and `university_rankings.png` are the images referenced by the form. |

| Form element | Verified legacy specification |
| --- | --- |
| Copies and divider | Traditional departmental clearance with two identical copies stacked vertically. A dashed `STUDENT'S COPY` divider separates them. The university rankings footer follows both copies. |
| Header and student details | CTU logo on the left and Bagong Pilipinas logo on the right. Centered institutional header, `DEPARTMENTAL CLEARANCE` title, and semester/academic year. Three equal-width fields for name, course/year/section, and ID number. |
| Subject table | Group headings `Subjects` and `Instructors/Professors`. Columns `Code`, `Title/Description`, `Name`, and `Signature` use 13%, 50%, 22%, and 15% respectively. The description column fills the remaining 50%. The table uses solid black borders. |
| Signatory blocks | Two columns below the subjects. Left shows Organization Treasurer, Computer Lab In-charge, and Class Adviser. Right shows Student's signature, Organization Adviser, and Department Chairperson. |
| Paper and typography | White paper, Times New Roman, 8.5 pt base type, and 210 mm legacy preview width. CSS declares Legal portrait, 3 mm page margins, and 4 mm internal paper padding. |
| Controls | Academic-period selection and `Print / Download` sit outside the printable form. The print stylesheet hides the toolbar and application shell. |

| Legacy behavior | Approved Workspace treatment |
| --- | --- |
| Minimum of ten subject rows per copy | Keep the approved minimum of nine per copy. Fill unused rows with blanks and expand both copies for longer subject lists. |
| Argao Campus institutional header | Keep the header hierarchy and use the verified Cebu Technological University – Ginatilan Campus identity. Include address, website, email, or phone lines only when confirmed for Ginatilan Campus. |
| `Print / Download` invokes browser printing | Provide a downloadable PDF and a print action for the authorized completed clearance. Keep period and document controls outside the paper form. |
| CSS applies `filter: invert(1)` to signatures | Render authorized Workspace signature versions in their correct orientation and contrast, preserving historical signature evidence. |
| Legacy paper preview and application views | Keep readable text and signature blocks on white paper, and paginate long lists safely while preserving both copies and the original hierarchy. Use the existing Workspace dashboard shell, appearance system, components, HDAC, and frontend architecture. The paper typography and colors apply only within the document. |

Use the archive as a visual reference for CL-03. All implementation uses Workspace data, authorization, and application code. Legacy backend code, databases, SQL dumps, student records, APIs, authentication, permissions, dependencies, and functions stay outside implementation scope.

Actual rendered PDF and print verification remains part of CL-03 implementation and acceptance. Check the downloadable PDF and the print output with fewer than nine, exactly nine, and more than nine subjects, including a multi-page list with long names or descriptions. Verify both copies show the same record, the complete table and signatory blocks remain readable without clipping, page geometry is correct, and only authorized historical signatures appear. See AC-11–AC-13 and AC-23.

#### CL-03 implementation

**Status: Complete and verified** in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026) (10 December 2026). Default-off behind `WORKSPACE_CLEARANCE_STUDENT_ENABLED` and `VITE_WORKSPACE_CLEARANCE_STUDENT_ENABLED`. Development feature `wf06.my_clearance`, with readiness check `cl_phase3_clearance`. No migration.

* **Access.** The selected Student context needs `clearance.requests.self.read`, which is an existing v2.7 Student binding. The server takes ownership from the signed-in account; another Student's clearance, document or signature image answers 404.
* **My clearance.** Available once Enrollment Verification for the period is finalized, settled or not. It shows:
  * every period, newest first, with the current clearance and its status;
  * settlement, with reversed payments never counted;
  * signature progress and the automatic Student and Treasurer lines;
  * outstanding requirements and history (Superseded and legacy rows).

  *Open My organizational fee* appears when that page is open to the session, and My organizational fee links back with *Open My clearance*.
* **Document.** The DEPARTMENTAL CLEARANCE form is reproduced from the verified archive and rendered as two identical copies from one record. It uses:
  * the dashed STUDENT'S COPY divider; Legal portrait at 210 mm; Times New Roman 8.5 pt; a 3 mm page margin and 4 mm padding;
  * both logos, the rankings footer and Ginatilan campus only;
  * subject columns 13/50/22/15 % with at least nine rows (more rows extend both copies);
  * the six signatory blocks.

  The controls sit outside the paper and nothing is clipped. Download PDF and Print appear only when the clearance is Cleared. In progress, a preview says so. The PDF reuses the FIN-03 JPEG-page architecture on Legal with 3 mm margins and cuts pages only between rows or blocks. The receipt is unchanged.
* **Rendered verification.** The PDF and the print output were checked with 5, 9 and 16 long subjects, covering one page, one page and two pages. See the Phase 3 results in Test Results.

### CL-04 — Automatic Student and Treasurer signing

Reuse existing owner-controlled Signature Management and signature versions. Automatic consent is explicit and purpose-specific, granted once and revocable for future use.

- Student signature: automatically applied to own clearance after finalized enrollment when valid signature and consent exist.
- Treasurer signature: applied only after full settlement and valid authorization from the deterministically resolved Treasurer.
- Missing signature or consent: save the valid enrollment/payment, identify outstanding requirement and complete signing once authorized. Do not require repeating the transaction.

Preserve exact signature version, signer account, acting role, purpose, timestamp and applicable source evidence. Do not substitute another person's signature when the resolved signer lacks consent. Manual approvals remain explicit signing actions.

#### CL-04 implementation

**Status: Complete and verified** in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026) (10 December 2026). Default-off behind `WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED` and its Vite flag; it needs `WORKSPACE_SIGNATURES_ENABLED`. Development feature `wf06.automatic_signatures`. Migrations: `signatures.0002_signing_consents`, plus the sign-off evidence columns in `clearance.0006`.

* **Consent.** There are two purposes, *Student signature on my semester clearance* and *Organization Treasurer signature on settled clearances*, with statement version `cl04-v1`. Consent is granted by the owner in My signature after reading the statement and ticking it. It is revocable, and revocation affects future signing only. It is separate from receipt signing, and saving a signature is not consent. Granting needs `clearance.signatures.self.manage` plus the purpose's code in the purpose's role.
* **Student line.** It is signed automatically once enrollment is finalized and the Student has consent and an active signature.
* **When signing runs.** Automatic signing is retried after each of these, each in its own transaction that never undoes the triggering action:
  * enrollment finalization;
  * a payment;
  * a consent grant;
  * a signature save;
  * a Default Treasurer appointment.

  The Student's idempotent recovery route also retries it.
* **Treasurer line.** It follows the settlement evidence:
  * outstanding balance: nobody;
  * one valid full payment: the Treasurer who processed it;
  * several valid payments, or an approved zero fee: the Default Organization Treasurer.

  Reversed payments are excluded, and another Treasurer is never substituted. If signing fails, the payment is still recorded and the line stays outstanding until recovery.
* **Evidence.** Each automatic sign-off records the method, consent, purpose, signature version, signer name, trigger and rule. No INT-02 reconciliation of a later reversal was added.

### CL-05 — Combined signature requests

After full settlement, one **Request clearance** button distributes all currently eligible manual requests. Show missing automatic signatures and prerequisites clearly. Exclude the Chairperson until all preceding requirements are valid and complete.

| Proposed display state | Meaning |
| --- | --- |
| Locked | Prerequisite missing |
| Available | Eligible to request |
| Pending | Submitted for review |
| Rejected | Remarks identify issue to resolve |
| Signed | Approval evidence exists and requirement currently satisfied |

Reconcile display states with actual backend models. Prevent duplicate and cross-period/section/student requests. Require rejection remarks and allow resubmission of the affected requirement only. Preserve existing approvals. Make newly eligible requirements actionable without duplicating previously submitted requests.

#### CL-05 implementation

**Status: Complete and verified** in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026) (10 December 2026). Behind the CL-03 switch. Migration `clearance.0006_clearance_requests`.

* **One action.** *Request clearance* (`clearance.requests.self.submit`) creates one request per Available manual requirement: Subject Instructors, Computer Lab In-charge, Organization Adviser and Class Adviser. The confirmation lists exactly those requirements. The Student and Treasurer lines are automatic and the Chairperson is excluded.
* **States.** Locked, Available, Pending, Rejected and Signed, with Superseded history. Manual requirements stay Locked (`settlement_required`) until the organizational fee is validly settled. A rejection shows the signatory's remarks. *Request again* resubmits only rejected requirements, as a new attempt; earlier attempts are kept.
* **Refusals.** Duplicates, other Students' requirements, other periods, archived periods and completed clearances are refused with fixed conflict codes. Nothing is recorded.

### CL-06 — Instructor clearance reviews

| Queue | Scope |
| --- | --- |
| Subject signatories | Students actually enrolled in assigned classes; use class-specific MIS codes |
| Departmental signatories | Students within actual appointment; Chairperson receives only eligible final requests |
| Advisory signatories | Students in applicable advisory class section |

Provide search, filters, individual review, approve/reject, required rejection remarks, history and batch approval of explicitly selected eligible requests. Each approval receives independent attributable evidence. An Instructor with multiple positions approves each requirement independently. Revalidate actual assignments, effective permissions and eligibility at signing time.

#### CL-06 implementation

**Status: Complete and verified** in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026) (10 December 2026). Default-off behind `WORKSPACE_CLEARANCE_REVIEWS_ENABLED`; decisions also need `WORKSPACE_CLEARANCE_DECISIONS_ENABLED`. Development feature `wf06.clearance_reviews`.

* **Queues.** Subject, Departmental and Advisory queues (`clearance.requests.assigned.read`) list only requests assigned to the account through current teaching, adviser or CL-01 appointment records. Each has filters, search, pending work, and signed and rejected history.
* **Decisions.** Approve, or Reject with required remarks. The decision code is `clearance.subject_requests.sign` for subjects and `clearance.organization_requests.sign` for departmental and advisory requirements. A saved signature is required. Assignment, state and signature are revalidated at decision time.
* **Batch approval.** Only explicitly ticked requests are approved, up to 40, each in its own transaction. Stale items are reported one by one and do not undo the others.

### CL-07 — Chairperson final approval

Automatically submit final request only when all preceding requirements are complete and currently valid. Chairperson explicitly reviews and signs. System marks Cleared, enables completed PDF/print and updates next-semester eligibility. No additional School Admin approval.

#### CL-07 implementation

**Status: Complete and verified** in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026) (10 December 2026). Behind the CL-06 switches.

* **Final request.** It is created automatically, with no submitting account, once every other requirement is Signed.
* **Approval.** The appointed Department Chairperson's approval is one transaction: it records the approval, marks the clearance Cleared, links `final_signoff_id` and enables the document.
* **School Admin.** Has no approval role. Legacy School Admin evidence is kept but grants no authority.
* **Out of scope.** Next-semester eligibility is not changed (INT-03, Phase 4).

### CL-08 — Monitoring and historical records

Authorized administrators view student completion, outstanding fees, pending requirements and historical clearance status. Filter by academic period, course, class section and status. Monitoring does not grant signing authority or access to arbitrary signature images.

Unfinished clearance remains actionable for closed semesters. Archived records remain protected from ordinary modification. Preserve historical identities, sign-offs and signature versions when personnel change.

#### CL-08 implementation

**Status: Complete and verified** in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026) (10 December 2026). Default-off behind `WORKSPACE_CLEARANCE_MONITORING_ENABLED`. Development feature `wf06.clearance_monitoring`. No migration.

* **Monitoring.** The School Admin (`clearance.progress.read`) sees counts, rows and details, filtered by period, school year, course, section, status and search. Details include settlement, requirements, request history and the final approval.
* **Limits.** No signing or decision authority, no signature images and no actions.
* **Period states.** Closed periods stay actionable for signatories; Archived periods are protected.

**Phase 3 targeted remediation (owner instruction, 10 December 2026).** Three open items were corrected before Phase 4:

* *Student signature management (resolved).* The owner approved a Student default binding of the existing `clearance.signatures.self.manage`. It is a pinned canonical amendment (`catalogue/canonical_default_bindings.json`, validated in `catalogue/canonical.py`) on top of the unchanged v2.7 catalogue. Canonical provisioning is 99 permissions and 113 bindings, in both `bootstrap_workspace` and `scripts/sql/workspace_seed.sql`. No permission code was added. Explicit Deny, the selected role context and ownership still apply. Students manage their own signature and automatic-signing consent with their default permissions. See `docs/security/ACCESS_CONTROL_GATES.md`.
* *Class Adviser transfer (resolved).* Changing a section's adviser (Academic Configuration or the framework administration) moves that section's unfinished Class Adviser requirements, and their Pending requests, to the replacement in the same transaction. A Closed semester's requirements move; an Archived semester's never do. The previous adviser can no longer approve them. Completed approvals and signer evidence are unchanged. `clearance_class_adviser_changes` and the transfer rows record the previous adviser, replacement, actor, role and time. This reuses the departmental transfer record, which now also names the request it carried over (`clearance.0007`).
* *Historical clearance integrity (resolved).* The completing final approval captures the completed document's printed identity in the same transaction. A Cleared document, its two copies, the PDF and the print render from that snapshot, the approvals' stored signer names and their bound signature versions. Subject codes and titles and section identities stay locked by Academic Configuration. Clearances completed before `clearance.0007` receive an `upgrade` snapshot.
* *Activation.* Applying `signatures.0002`, `clearance.0006` and `clearance.0007` to `ctug_workspace`, provisioning the Student binding there, and enabling any switch are separate owner-authorized steps (INT-05).
* *Design records.* The new components are recorded in `docs/design/COMPONENTS.md` §8d. The remediation adds no user interface.

## 8. Finance and Clearance integration

### 8.1 Automatic Treasurer resolution

| Settlement condition | Automatic signatory |
| --- | --- |
| Outstanding balance remains | None; financial prerequisite is not satisfied |
| One valid payment fully settles positive fee | Actual Treasurer who processed payment |
| Multiple valid payments fully settle fee | Configured default Treasurer, even if same processor |
| Approved zero fee | Configured default Treasurer; no cash transaction |

All signing requires the resolved account's valid signature and purpose-specific consent. Use valid payment evidence after reversals, not raw row count including reversed entries. Missing authorization is an outstanding signing requirement, not a failed payment.

### 8.2 Reversal after Treasurer signing

When reversal creates an outstanding balance:

- Preserve original payment, receipt and sign-off evidence.
- Reconcile financial requirement and settlement state.
- Lock new dependent signing actions until financial prerequisites are restored.
- Preserve previously approved academic signatures.
- Flag affected completed clearance for correction and re-evaluate eligibility appropriately.
- If subsequent enrollment has already been finalized, do not silently delete or rewrite it; preserve academic history and perform controlled reconciliation.

Exact current-validity states and re-signing behavior for corrected previously completed clearances must be reconciled with existing schema before coding. Do not present clearance as currently valid when required financial settlement is invalid. *Implemented by INT-02: see §8.4.*

### 8.3 Next-semester eligibility

Reuse existing returning-student clearance gate and first-time/no-prior-required-clearance and verified non-enrollment gap exceptions. Do not add a separate Admin verification after student confirmation. Protect already finalized legitimate enrollment records.

### 8.4 INT-02 implementation

**Status: Implementation complete; essential checks passed (10 December 2026). Consolidated verification is part of INT-04.** [Results](../testing/TEST_RESULTS.md#wf-06wf-07-int-02-and-int-03-implementation-checks-10-december-2026). No new switch or permission: reconciliation runs inside the FIN-06 payment reversal (`WORKSPACE_FINANCE_CORRECTIONS_ENABLED`), and the new read route sits behind the CL-03 switch. Migration `clearance.0008_payment_reversal_reconciliation`, additive.

* **When.** A payment reversal that leaves the obligation unpaid reconciles that Student's clearance for the period, in the reversal's own transaction (`apps/clearance/reconciliation.py`, called from `apps/finance/corrections.py`). Nothing happens when the fee is still Paid (for example, another valid payment still covers it), or when the clearance is Uncleared and the Treasurer line was never signed. A reversal is an accounting correction; no refund is recorded.
* **What changes (current validity).**
  * The Treasurer approval is withdrawn: its sign-off leaves the current slot and the requirement reopens as Pending with no signatory.
  * If the clearance was Cleared, the Chairperson's final approval is also withdrawn, the Approved final request becomes an invalidated attempt (`invalidated_at`), the clearance returns to Uncleared (`cleared_at` and `final_signoff` cleared), and its completion record is marked invalid.
  * Student, subject, Computer Lab, Organization Adviser and Class Adviser approvals are unchanged.
  * New dependent actions are blocked by the existing rules. The final request is created only when every other requirement is signed. A final request already pending stays pending, but its approval is refused with `settlement_required` (shown as the queue blocker) until the fee is settled again.
* **What is kept (historical evidence).** Nothing is deleted. The original payment, receipt number, amount and processor stay in the ledger with the FIN-06 reversal (reference, reason, actor, time), and the receipt keeps its REVERSED mark. Withdrawn sign-offs keep their signer, role, time and exact signature version. The approved final request keeps its decision time. The first completion's 0007 document snapshot is unchanged.
* **Completion records (`clearance_completions`).** Every completion records its sequence, source, final sign-off, completion time, the Student identity captured at completion, printed names, and the map of approvals current at that moment. At most one completion is valid (`cl_completion_one_valid`). A withdrawn completion records `invalidated_at`. `clearance.0008` records completion 1 for every clearance already Cleared, from its 0007 snapshot. A completion missing its snapshot makes the migration fail, not skip.
* **Reconciliation records (`clearance_reconciliations`).** One per clearance and reversal (`cl_reconciliation_once`). Each records the previous status, which approvals and which completion were withdrawn, and the participations already finalized in later periods (INT-03).
* **Document validity.** The current document is downloadable only while Cleared. A recorded completion is readable through `my-clearance/<id>/completions/<sequence>/document/`. An invalid completion renders from its own record with a NOT VALID mark, without PDF or print, so it is never presented as current evidence. Previously issued PDFs cannot be altered; any newly retrieved document carries its current validity.
* **Recovery.** A corrected payment brings settlement back through the CL-04 rules (§8.1). These are applied to valid payments only, so reversed payments are never counted:
  * one valid full payment: the Treasurer who processed it;
  * several valid payments, even by the same Treasurer: the Default Treasurer;
  * an approved zero fee: the Default Treasurer.

  The resolved Treasurer's signature and purpose consent are checked again. If either is missing, the payment stays recorded and the line waits (`signature_required` or `consent_required`); no other Treasurer is substituted. A new final request (the next attempt) is then created, and completion needs a new explicit Chairperson approval. It is recorded as a new completion; earlier completions and approvals stay as history.
* **Concurrency.** Reversal, review decisions, batch approval, final approval, automatic recovery and enrollment finalization all lock the shared service rows first. Reconciliation then locks in this order: semester, obligation, payment, clearance, requirements and requests, sign-offs, completion. A reversal racing the final approval always succeeds. If the approval committed first, the reversal withdraws the completion it created. If the reversal committed first, the approval is refused with `settlement_required`. Two concurrent reversals of one payment give one reversal and one `already_reversed` refusal (FIN-06). Replaying the same idempotency key returns the first result. Reconciliation is recorded once per reversal, and repeated recovery runs never duplicate a sign-off.
* **Periods.** Closed semesters reconcile and recover like Active ones. Archived semesters are refused by FIN-06 before any change.
* **Rollback.** `clearance.0008` refuses to roll back once a reconciliation, an invalidated request, a second completion or an invalidated completion exists.
* **Views.**
  * My clearance shows "Correction required", the notice with the reversal reference, and the completion history with View record.
  * Clearance monitoring adds the `correction` status filter, the row badge, the count, and the detail's reversals and completions. Reasons, accounts and receipt numbers are not shown.
  * My organizational fee explains a reversed payment and links to My clearance.
  * Django Superuser administration lists both new tables read-only.

### 8.5 INT-03 implementation

**Status: Implementation complete; essential checks passed (10 December 2026). Consolidated verification is part of INT-04.** Same results entry as INT-02. No migration, switch or permission.

* **Rule.** The existing evaluator (`apps/academic/eligibility.py`) counts only the previous clearance's *current* status:
  * Cleared satisfies the prerequisite.
  * Uncleared does not. If a reversal withdrew its completion, the basis is `previous_correction_required`; otherwise it stays `previous_uncleared`.
  * A historical completion never satisfies it, and neither does a settled fee alone.
  * The first-time, no-prior-required-clearance and verified non-enrollment gap rules are unchanged.
  * No School Admin verification step was added.
* **Finalization.** Finalization evaluates again inside its transaction (`lock=True`), reading the previous clearance with a row lock after the shared service locks. A reversal committed before finalization therefore blocks it, and one committed after leaves it unaffected.
* **Reversal after a later enrollment.** A finalized enrollment is never cancelled, deleted or rewritten. Its subjects, participation and fee snapshot are kept. The reconciliation records the later participations as evidence, the clearance is flagged for correction, and future eligibility follows the rule above. No academic penalty is applied.
* **Explanations.**
  * Enrollment Verification adds a paragraph for the `previous_correction_required` basis and a notice on the previous clearance's record (`correction_required` in the clearance summary).
  * My clearance, My organizational fee and Clearance monitoring use the INT-02 notices.
  * The approved Enrollment Verification copy is unchanged.

### 8.6 INT-04 shared-database migration and provisioning procedure

INT-05 executed this procedure on 11 December 2026. The owner requested no new backup in step 3. The review found
no verified current backup, so INT-05 recorded an explicit recovery exception. The exact plan passed, with one
migration invocation and one provisioning apply. [Executed activation and recovery record](../operations/INT05_Local_Activation_2026-12-11.md)

LOCAL and LAN use the same MySQL database, `ctug_workspace`. Use one maintenance window, one backup and restore verification, one migration invocation, and one provisioning apply for that database. These steps require INT-05 authorization. The rehearsal uses synthetic records on a disposable MySQL server.

1. Confirm the approved checkout, the maintenance window, the approved Admin actor, and the exact database delta. Stop the launcher and its workers for both modes. Confirm both listeners have stopped, the database has no other application connections or open transactions, and the target is the intended loopback MySQL `ctug_workspace` under `config.settings`. Keep the deployment profile local and the WF-06/WF-07, academic and governance provisioning switches, delegated policies, protected writer, and LAN role-context opt-ins off in the maintenance process. Verify that the launcher runtime resolves the audited requirement pins before scheduling activation.
2. Inspect the shared database in a MySQL read-only session. Record its migration ledger, table definitions and checksums, counts and protected evidence, active and inactive bindings, and account overrides with their role scopes. Confirm the only pending migrations are `finance.0003`–`0007`, `signatures.0002` and `clearance.0003`–`0008`. Confirm the inventory delta is one active `Financial Reports` service (`reports`), 20 canonical permissions and 27 active canonical default bindings. Reconcile any differences with the owner before continuing.
3. Make one consistent `mysqldump` over a TLS loopback connection with `--single-transaction`, `--quick`, `--routines`, `--triggers`, `--events`, `--hex-blob`, `--set-gtid-purged=OFF`, `--no-tablespaces`, `--skip-lock-tables`, `--skip-add-drop-table`, `--skip-add-locks` and `--skip-disable-keys`. Capture the SQL in memory, encrypt it with current-user Windows DPAPI, and store the encrypted archive and digest in the maintenance vault. Verify the archive before decrypting it in memory and restoring to a fresh schema on a separate disposable MySQL instance. Compare the restored schema, constraints, migration ledger, row counts and row checksums with the source. Keep the backup available until the owner accepts the result.
4. Reconfirm the shared database identity and run `manage.py migrate --plan --settings=config.settings`. When the plan matches step 2, run `manage.py migrate --noinput --settings=config.settings` once. Check that zero migrations remain and compare the post-migration snapshot. Verify the CL-02 handling of eligible open legacy final requirements, historical Cleared records and their document snapshots and completion backfills where present, and preservation of fee snapshots. Investigate any unexpected differences before provisioning.
5. Run `manage.py provision_wf06_wf07_local_dev --settings=config.settings --actor-account-id <approved-id>` and compare the full printed plan to the approved delta. Apply once using the same invocation with `--apply --confirm ctug_workspace:WF-06-WF-07:CANONICAL-PROVISIONING`. Expect `ACTIVATED`, one receipt per created row, and an unchanged snapshot of existing services, permissions, roles, role bindings, account roles, overrides and role scopes. Run the dry-run invocation again and expect `VERIFIED` with zero additions. Do not run `bootstrap_workspace` or the SQL seed against this database. An inactive required binding or a conflicting definition stops provisioning. A missing binding with a last audited delegated revoke remains absent and is reported for review.
6. Evaluate the launcher’s database prerequisites and compare the ready result, migration ledger and access-control inventory with the evidence. Recheck authorization for any launcher change. When separately authorized, the WF-06/WF-07 features under this window are eligible only for `LOCAL` in `backend/config/dev_features.py`. Verify the launcher’s effective backend switches and frontend flags for both modes, with the new switches off in LAN. The two modes share the provisioned database records.
7. If a migration fails or the verification identifies an unexpected change, keep the maintenance window open and the features off. MySQL can commit DDL before a later migration operation fails. Use the verified backup and an owner-authorized restore procedure to recover the shared database. The migration history guards refuse reversals that would discard clearance, consent or finance evidence.

The 23-definition scope has 33 canonical default bindings across Admin, Instructor, SSG Advisor, Student and Treasurer. It includes the existing Student signature binding and leaves account grants and Explicit Deny precedence intact. The observed delta counts are specific to the inspected inventory. [Consolidated results](../testing/TEST_RESULTS.md#wf-06wf-07-int-04-consolidated-verification)

## 9. Roles and permissions

| Capability | Default responsible role |
| --- | --- |
| Own clearance, requests, fees and receipts | Student |
| Own registered signature | Eligible authorized account, including Student, Instructor, Treasurer |
| Subject review/signing | Assigned Instructor |
| Departmental review/signing | Appointed Instructor |
| Advisory review/signing | Class Adviser |
| Final approval | Appointed Department Chairperson |
| Payments, expenses, revenue, collection settings | Treasurer |
| Semester fee amount | School Admin |
| Clearance monitoring | Authorized School Admin |
| Financial monitoring | SSG Advisor (read-only) |
| Departmental appointments | Technical Super Admin |
| Ordinary permission management | Technical Super Admin under existing HDAC |

Default responsibilities are not a substitute for HDAC evaluation. Preserve selected-role context, explicit Deny precedence, protected governance boundaries, actual assignment eligibility, ownership and object-level scope. Register and classify new ordinary permissions so existing dynamic Access Control Management handles them. Do not reintroduce repetitive per-permission delegation expansion.

Reconcile Student signature permissions and departmental signatory-management defaults with the approved rules and latest canonical catalogue. Review stale descriptions and effective bindings; do not assume earlier catalogue counts remain current. Preserve intentional grants, overrides and custom roles. Update bootstrap/SQL seed parity if canonical definitions change; inserting permission definitions does not activate unfinished features.

## 10. Database architecture and data integrity

Conceptual inventory only; inspect exact current models, migrations, constraints and foreign keys in INT-01.

| Data area | Treatment |
| --- | --- |
| Semester participation | Reuse |
| Fee schedule and obligations | Reuse/extend; preserve approved fee snapshots |
| Collection settings | Implement semester-scoped configuration |
| Payments, reversals and receipts | Implement attributable transactions |
| Expenses and revenue | Implement separate transaction types |
| Departmental appointments | Implement scoped historical assignments |
| Semester clearance | Reuse one-per-student/semester foundation |
| Clearance requirements | Extend types and assignment resolution |
| Signature requests | Implement review lifecycle |
| Signature versions | Reuse Signature Management |
| Sign-offs | Extend manual/automatic evidence and current-validity reconciliation |
| Financial reports | Implement scoped generation and export |

```mermaid
flowchart TD
    A[Semester participation] --> B[Fee obligation]
    A --> C[Semester clearance]
    B --> D[Payments and receipts]
    C --> E[Clearance requirements]
    F[Academic assignments and departmental appointments] --> E
    D --> G[Financial settlement]
    G --> E
    E --> H[Requests and sign-off evidence]
    I[Signature versions and consent] --> H
    H --> J[Completed historical clearance]
```

Use exact decimal arithmetic, consistent constraints, transactions, concurrency protection, idempotent operations and attributable audit evidence. Payment and receipt must remain consistent. Missing signature alone cannot block valid enrollment/payment. Retry-safe reconciliation must not duplicate sign-offs or clearance records.

No destructive schema reset, broad deletion, or silent rewriting of historical fee snapshots or signature versions.

## 11. Implementation boundaries

Preserve:

- MT-01 Enrollment Verification, MT-02 Account Directory and multi-role visibility, MT-03 Access Control v2.7, MT-04 Signature Management, MT-05 class-owned MIS architecture.
- System Bootstrap and Superuser management (owner reports complete; verify latest baseline without reopening unrelated work).
- Password security and authentication protections.
- All six theme/style combinations: Light, System, Dark × Solid, Glass; existing dashboard shell, responsive layouts, Clash Grotesk and Geist Mono, functional motion only.
- Existing feature readiness gates, local-only activation boundaries and audit/permission safeguards.

Inspect latest HEAD on `ronald` rather than assuming an older commit. Preserve unrelated worktree changes. Use isolated MySQL databases for testing. Do not migrate, seed or modify the owner's `ctug_workspace` without explicit authorization. No push, merge or LAN/production activation without separate authorization.

No added unrelated tasks, redundant reviews or routine approval loops. Financial collection, expenses, revenue, reports and final clearance completion require no additional routine approvals under this plan, subject to mandatory institutional policy. Raise only genuine blockers.

## 12. Final acceptance checklist

| ID | Scenario | Expected result |
| --- | --- | --- |
| AC-01 | Enrollment finalization | One clearance and one applicable fee obligation |
| AC-02 | Partial payment | Correct balance; financial signing lock |
| AC-03 | Single full payment | Actual processing Treasurer's authorized signature |
| AC-04 | Multiple payments, same/different processor | Default Treasurer's authorized signature |
| AC-05 | Zero fee | Settled without fabricated payment; default Treasurer signature if authorized |
| AC-06 | Missing signature/consent | Valid enrollment/payment preserved; outstanding requirement visible and retryable |
| AC-07 | Combined request | All eligible requests distributed without duplication |
| AC-08 | Individual/batch approval | Explicitly selected eligible requirements signed with separate evidence |
| AC-09 | Rejection | Remarks visible; affected requirement alone resubmitted |
| AC-10 | All prior signatures complete | Final Chairperson request automatically sent |
| AC-11 | Chairperson signs | Cleared, PDF/print available, eligibility updated |
| AC-12 | Fewer than nine subjects | Both forms show at least nine rows; blanks visual only |
| AC-13 | More than nine subjects | Both forms expand; PDF/print preserves all rows/signatures |
| AC-14 | Personnel replacement | Pending requirements reassigned; previous evidence preserved |
| AC-15 | Reversal after signing | Financial state reconciled; original evidence retained; correction flagged |
| AC-16 | Closed semester | Outstanding payments and unfinished clearance actionable |
| AC-17 | Archived semester | Ordinary mutation refused; controlled correction only |
| AC-18 | Next semester | Existing clearance and verified-gap exceptions enforced |
| AC-19 | Financial report | Correct period/date totals and direct authorized PDF, no double-counting |
| AC-20 | SSG Advisor | Scoped read-only monitoring; mutation denied |
| AC-21 | Duplicate/concurrent payments or requests | No duplicate payment, overpayment, receipt or sign-off |
| AC-22 | Explicit Deny, wrong acting role or unrelated assignment | Unauthorized operations denied server-side |
| AC-23 | Historical clearance after personnel/signature replacement | Original identities and versions preserved |
| AC-24 | Bootstrap and upgrade rehearsal | Canonical configuration reconciled; existing intentional grants and historical data retained |
| AC-25 | Existing UI and workflows | Regression checks pass across supported appearances |

Additional acceptance checks make the existing safeguards testable; they are not additional implementation phases. Record actual commands/results and limitations. Do not claim unexecuted tests passed.

**INT-06 manual acceptance: physical printer verification (owner, 9 December 2026).** Automated checks verified browser printing through Chromium's print emulation and PDF printer, not on a physical printer. During INT-06, print these from both the Treasurer's and the Student's receipt views on a campus printer:
- a valid receipt;
- a reversed receipt;
- the downloaded PDF of each.

Confirm and record, with the printer and browser used:
- both copies and the cut line print on one page, at full size, with nothing clipped;
- the typed receipt number prints in red;
- each copy of the reversed receipt carries its REVERSED mark beside the signature block;
- the valid receipt carries no mark.

[Automated evidence](../testing/TEST_RESULTS.md#wf-07-fin-06-reversed-receipt-indicator-9-december-2026)

## 13. Planning status and unresolved technical dependencies

| Area | Status |
| --- | --- |
| All 25 business decisions | Approved |
| Previously agreed requirements | Retained |
| Signing hierarchy and Treasurer resolution | Approved |
| Navigation and roadmap | Consolidated planning baseline |
| Exact Clearance System template | CL-03 source-retrieval prerequisite satisfied. The owner-supplied `School_Clearance.zip` was verified statically. Source paths and specifications are recorded in §7. |
| CL-03 output and header details | Rendered PDF and print verified with 5, 9 and 16 subjects in the consolidated Phase 3 regression (10 December 2026). The header carries the Ginatilan campus name only; no contact lines were added. Confirm any further header lines with the owner. Physical printing on Legal paper is not yet verified. |
| Latest source, schema and permission reconciliation | INT-01 complete at `b69d99f`. Evidence is recorded in §15. |
| Department scope | Owner-confirmed single-department campus scope. Configuration is campus-wide per semester. |
| Mandatory institutional financial rules, if applicable | Verify before overriding existing controls |
| Detailed migrations and state transitions | Existing dependencies reconciled in INT-01. Designs and migration rehearsals belong to the applicable implementation tasks. |
| Coding, database changes and activation | INT-01, CL-01 to CL-08 and FIN-01 to FIN-07 implemented and verified in isolation. Owner database migration, readiness and activation belong to the separately authorized activation task. |

The owner approved the business rules, not execution. Technical examples such as expense categories and display status names must align with actual source conventions. No additional feature scope without approval.

## 14. Execution log

| Date | Task IDs | Work / result | Commit or evidence | Status / blocker |
| --- | --- | --- | --- | --- |
| 2026-12-05 | Planning | All 25 business rules approved; plan consolidated | This document | Implementation pending |
| 2026-12-06 | INT-01 | Inspected the repository baseline, models, services, migrations, HDAC permissions and provisioning, feature gates, frontend routes and official workflows. Reconciled all 25 rules and mapped all 22 tasks to the 13 official workflow IDs. Searched for the original form. | Inspected `ronald` at `b69d99f72ebcd67131416cae4cb7bd5784497f72`. Focused backend tests passed 140/140 on isolated MySQL 8.4.13. Focused frontend tests passed 36/36. See §15 for commands and evidence. | Complete under the owner-approved dependency adjustment. The original form was unresolved at this checkpoint and transferred to CL-03. CL-01 was next, with department scope to resolve. |
| 2026-12-06 | CL-03 reference follow-up | Verified the original form markup, stylesheet, and visual assets in the owner-supplied `School_Clearance.zip`. Recorded the original layout and reconciled it with the approved Workspace requirements. | §7 lists exact archive members, the archive SHA-256, visual specifications, and rendered acceptance checks. Verification was static. | Source-retrieval prerequisite satisfied. CL-03 implementation and rendered PDF/print acceptance are pending. INT-01 is complete and overall progress is 1/22 (4.55%). |
| 2026-12-07 | CL-01 | Implemented the four campus-wide semester appointments, eligible-account search, replacement and copy history, authorized APIs, and Workspace dashboard. | `ronald` worktree at `b69d99f`. Isolated MySQL 74/74, frontend 332/332, browser 13/13, lint and build passed. See §7 and the migration log. | Complete. CL-02 is next for requirement reconciliation and pending reassignment. CL-01 remains default-off pending controlled activation. |
| 2026-12-07 | CL-02 | Added N + 6 requirement creation, protected approval history, populated legacy reconciliation and scoped pending reassignment, including Closed-semester recovery. Updated the existing Student and appointment screens. | `ronald` worktree at `b69d99f`. Isolated MySQL 231/232, with the only failing bootstrap fixture corrected and 19/19 passing on rerun. Focused backend 20/20, schema 2/2, frontend 333/333, browser 28/28, lint and build passed. See §7 for commands. | Complete. Phase 1 3/3, overall 3/22 (13.64%). FIN-01 is next. Owner database migration, controlled activation and CL-03 rendered PDF/print acceptance are pending. |
| 2026-12-08 | Phase 1 regression checkpoint | Ran isolated backend and frontend regression, dependency audits, migration and provisioning checks, and real browser tests. Corrected the clearance route classification, service validation and evidence registration gaps. | Backend 2,737/2,737, frontend unit 333/333, browser 263/263, and real stack five phases passed. [Complete test and security evidence](../testing/TEST_RESULTS.md#wf-06wf-07-phase-1-regression-checkpoint-78-december-2026) | **FAIL** under the checkpoint's security criteria. Critical and High dependency advisories remain open for owner review. Progress remains 3/22 (13.64%). |
| 2026-12-08 | Phase 1 security remediation and final regression | Updated the affected dependency pins, verified encrypted evidence compatibility, and corrected browser test isolation and readiness checks. Expanded candidate search, rendering and signature upload regression coverage. | Backend 2,738/2,738, frontend unit 333/333, browser 264/264 and all five real-stack modes passed. npm and Python audits found zero advisories in the isolated installs. Migration and provisioning parity, lint and build passed. [Remediation and acceptance evidence](../testing/TEST_RESULTS.md#wf-06wf-07-phase-1-security-remediation-and-final-regression-8-december-2026) | **PASS in isolation.** Phase 1 remains 3/3 and overall progress remains 3/22 (13.64%). FIN-01 awaits owner review. |
| 2026-12-08 | FIN-01 | Added the semester position, date-filtered activity with explicit unavailable sources, the shared, versioned and audited collection start date, Treasurer and SSG Advisor access, and Financial management → Overview. | `ronald` worktree at `b69d99f`, uncommitted. `finance.0003` collection settings. Finance suites 69/69, full backend 2,770 tests with one admin registration failure corrected and its group rerun 313/313, frontend 343/343, browser 11/11, real stack five modes. [Evidence](../testing/TEST_RESULTS.md#wf-07-fin-01-and-fin-02-8-december-2026) | Complete. Phase 2 1/7, overall 4/22 (18.18%). Default-off; owner database migration and activation pending. |
| 2026-12-08 | FIN-02 | Added the enrolled-student list from finalized participation with server-side search, filters and pages, the obligation settlement projection with zero-fee settlement, missing-obligation reporting, and the Payment history view. Record payment shows its FIN-03 dependency. | Same worktree, migration and verification as FIN-01. [Evidence](../testing/TEST_RESULTS.md#wf-07-fin-01-and-fin-02-8-december-2026) | Complete. Phase 2 2/7 (28.57%), overall 5/22 (22.73%). FIN-03 not started, as instructed by the owner. |
| 2026-12-08 | FIN-03 | Added atomic, retry-safe cash payments with manually entered receipt numbers, the two-copy Treasurer receipt with PDF and print, per-receipt signing, payment history, Transactions → Organizational fees, the ledger-based overview and daily chart, and CL-04 settlement evidence. Recorded the receipt clarification and the owner's testing-schedule amendment. | `ronald` worktree at `b69d99f`, uncommitted. `finance.0004`. Essential checks only: FIN-03 backend 28/28, focused backend 73/73, drift and check clean, affected unit files 57/57, focused browser 6/6 with PDF and print output, lint, type check and build. [Checks](../testing/TEST_RESULTS.md#wf-07-fin-03-implementation-checks-and-testing-schedule-8-december-2026) | **Implementation complete — verification pending.** Not counted: Phase 2 2/7 verified (3/7 implemented), overall 5/22 verified (6/22 implemented, 27.27%). Comprehensive testing deferred to the consolidated Phase 2 regression after FIN-07. FIN-04 not started. |
| 2026-12-08 | FIN-04 | Added the append-only expense ledger with direct Treasurer recording, private content-validated evidence files, Transactions → Expenses with search, category and date filters and details, and expense totals in the Overview. | `ronald` worktree at `b69d99f`, uncommitted. `finance.0005`. Essential checks only (see FIN-04 in Test Results). | **Implementation complete — verification pending.** Phase 2 2/7 verified (4/7 implemented), overall 5/22 verified (7/22 implemented, 31.82%). FIN-05 next. |
| 2026-12-08 | FIN-05 | Added the separate append-only other-revenue ledger with direct Treasurer recording, optional private evidence, Transactions → Revenue with search, date filters and details, and other revenue and net cash inflow in the Overview. Expenses and Revenue now share one list panel and one record dialog. | `ronald` worktree at `b69d99f`, uncommitted. `finance.0006`. Essential checks only (see FIN-05 in Test Results). | **Implementation complete — verification pending.** Phase 2 2/7 verified (5/7 implemented), overall 5/22 verified (8/22 implemented, 36.36%). FIN-06 next. |
| 2026-12-09 | FIN-06 | Added audited reversals of payments, expenses and other revenue (append-only reversal tables, one reversal per entry, required reason), corrected entries linked to the reversal they replace, valid-only totals and settlement, reversal activity in the Overview, validity and correction history in every list, detail, payment history and receipt view, and the SSG Advisor's redacted read-only transaction summaries. | `ronald` worktree at `b69d99f`, uncommitted. `finance.0007`. Essential checks only (see FIN-06 in Test Results). | **Implementation complete — verification pending.** Phase 2 2/7 verified (6/7 implemented), overall 5/22 verified (9/22 implemented, 40.91%). FIN-07 next. |
| 2026-12-09 | FIN-07 | Added My organizational fee: the Student's own fee for every period, full payment history with reversals shown as reversed, and own receipts (view, PDF, print) through ownership-checked, read-only routes classified historical. No migration. | `ronald` worktree at `b69d99f`, uncommitted. Essential checks only (see FIN-07 in Test Results). | **Implementation complete — verification pending.** Phase 2 2/7 verified (7/7 implemented), overall 5/22 verified (10/22 implemented, 45.45%). Consolidated Phase 2 regression next. |
| 2026-12-09 | Phase 2 consolidated regression | Ran the full backend, frontend unit and serial browser suites; added the FIN-04 to FIN-07 browser cases, the Phase 2 real-stack check and the 0002-to-0007 migration rehearsal; ran provisioning, concurrency, security and dependency checks. Corrected test timing (measure settled layouts) and test-side script errors; no application defect. Updated the Workflow Catalogue and SRS. | `ronald` worktree at `b69d99f`, uncommitted. Backend 2,856/2,856; frontend 388/388; browser 288/288; real stack and rehearsal passed; audits zero. [Results](../testing/TEST_RESULTS.md#wf-07-phase-2-consolidated-regression-9-december-2026) | **PASS.** Phase 2 7/7 verified; overall 10/22 (45.45%). Stopped for the owner's instruction. |
| 2026-12-09 | FIN-06 reversed receipt indicator | Closed the FIN-06 receipt-validity item. A reversed payment's receipt now carries a REVERSED mark on both copies: the reversal reference, its date and time, and "Not valid for the current settlement". It appears in the preview, the print and the downloaded PDF, beside the signature block, so the layout and page size are unchanged. A valid receipt is unchanged. Frontend only: the stored receipt, its number, snapshot and digests, and every backend rule are unchanged. Added a shared receipt check (marks, PDF pixels, print media) to the FIN-03 and FIN-04 to FIN-07 browser cases and to the real-stack check, plus database checks that receipts are preserved. | `ronald` worktree at `b69d99f`, uncommitted. Finance backend 142/142; frontend 388/388; finance browser files 40/40; real stack four phases with the Treasurer's and the Student's reversed and valid receipts; lint, build, check and whitespace clean. [Results](../testing/TEST_RESULTS.md#wf-07-fin-06-reversed-receipt-indicator-9-december-2026) | **PASS.** Progress unchanged: Phase 2 7/7 verified; overall 10/22 (45.45%). CL-03 not started. |
| 2026-12-09 | Phase 2 owner acceptance | The owner accepted the FIN-06 reversed receipt correction, its wording and its placement, and Phase 2 at 7/7. The original receipt design, the mark's placement, all implementation changes and all test evidence are retained. Physical printer verification was recorded as an INT-06 manual acceptance item (§12). The stale phase summary table was corrected. Documentation only. | No code, test or database change. | **Accepted.** Phase 2 7/7; overall 10/22 (45.45%). Phase 3 (CL-03 to CL-08) awaits the owner's implementation prompt. Not committed, pushed or merged; no feature activated; `ctug_workspace` untouched. |
| 2026-12-09 to 10 | CL-03 | Added My clearance for the Student after finalized Enrollment Verification, whether settled or not. It shows the period, status, settlement, signature progress, outstanding requirements and history. Added the DEPARTMENTAL CLEARANCE document: two identical stacked copies from one record with the dashed STUDENT'S COPY divider, Legal portrait at 210 mm, Times New Roman 8.5 pt, a 3 mm page margin and 4 mm padding, both logos, the rankings footer and Ginatilan campus only, with subject columns 13/50/22/15 % and at least nine rows. The PDF and print are offered only when Cleared and authorized; the PDF reuses the FIN-03 architecture without changing the receipt. Signature images come from an ownership-checked private route. | `ronald` worktree at `b69d99f`, uncommitted. No migration. Essential checks only. | **Implementation complete — verification pending.** Phase 3 0/6 verified (1/6 implemented); overall 10/22 verified (11/22 implemented, 50.00%). Comprehensive testing deferred to the consolidated Phase 3 regression after CL-08. |
| 2026-12-09 to 10 | CL-04 | Added explicit, purpose-specific, owner-granted and revocable signing consent (Student and Treasurer purposes), separate from receipt signing. A saved signature is not consent. The Student line is signed automatically after finalized enrollment once consent exists, with idempotent recovery. The Treasurer line follows settlement: none while outstanding; the processing Treasurer for one valid full payment; the Default Treasurer for several valid payments or an approved zero fee. Reversed payments are excluded and no other Treasurer is substituted. A signing failure never undoes the payment. Each sign-off records its evidence (method, consent, purpose, signer snapshot, trigger, rule). | `ronald` worktree at `b69d99f`, uncommitted. `signatures.0002`, part of `clearance.0006`. Essential checks only. | **Implementation complete — verification pending.** Phase 3 0/6 verified (2/6 implemented); overall 10/22 verified (12/22 implemented, 54.55%). Comprehensive testing deferred to the consolidated Phase 3 regression after CL-08. |
| 2026-12-09 to 10 | CL-05 | Added one Request clearance action for the manual requirements (Subject Instructors, Computer Lab In-charge, Organization Adviser, Class Adviser). The Student and Treasurer lines are automatic and the Chairperson is excluded. Display states are Locked, Available, Pending, Rejected and Signed, with Superseded history. Duplicate, cross-Student and cross-period requests are refused. A rejection requires remarks, and only rejected requirements can be requested again. | `ronald` worktree at `b69d99f`, uncommitted. `clearance.0006` requests. Essential checks only. | **Implementation complete — verification pending.** Phase 3 0/6 verified (3/6 implemented); overall 10/22 verified (13/22 implemented, 59.09%). Comprehensive testing deferred to the consolidated Phase 3 regression after CL-08. |
| 2026-12-09 to 10 | CL-06 | Added Clearance reviews with Subject, Departmental and Advisory queues, filters, pending work, and signed and rejected history. Signatories approve, reject with remarks, or batch-approve explicitly selected requests. Every decision is revalidated at decision time and stale selections are reported item by item. | `ronald` worktree at `b69d99f`, uncommitted. Essential checks only. | **Implementation complete — verification pending.** Phase 3 0/6 verified (4/6 implemented); overall 10/22 verified (14/22 implemented, 63.64%). Comprehensive testing deferred to the consolidated Phase 3 regression after CL-08. |
| 2026-12-09 to 10 | CL-07 | The Chairperson's final request is created automatically once every other requirement is signed. Its approval is atomic: it records the approval, marks the clearance Cleared and enables the document. School Admin approval is not used; legacy School Admin evidence is preserved but grants no authority. | `ronald` worktree at `b69d99f`, uncommitted. `final_signoff_id` in `clearance.0006`. Essential checks only. | **Implementation complete — verification pending.** Phase 3 0/6 verified (5/6 implemented); overall 10/22 verified (15/22 implemented, 68.18%). Comprehensive testing deferred to the consolidated Phase 3 regression after CL-08. |
| 2026-12-09 to 10 | CL-08 | Added read-only Clearance monitoring for the School Admin, filtered by period, school year, course, section, status and search, with details. It has no signing or decision authority and shows no signature images. Closed periods stay actionable for signatories; Archived periods stay protected. Linked My organizational fee and My clearance ("Open My clearance"). | `ronald` worktree at `b69d99f`, uncommitted. No migration. Essential checks only. | **Implementation complete — verification pending.** Phase 3 0/6 verified (6/6 implemented); overall 10/22 verified (16/22 implemented, 72.73%). Comprehensive testing deferred to the consolidated Phase 3 regression after CL-08. |
| 2026-12-10 | Phase 3 consolidated regression | Ran the full backend, frontend unit and serial browser suites, the new Phase 3 browser cases (rendered PDF and print with 5, 9 and 16 subjects; six appearances × four widths), the Phase 3 real-stack check (ten phases) and the Phase 2 real-stack check. Also ran the Phase 3 fresh and populated migration tests, the Phase 2 rehearsal, concurrency, provisioning parity, security, audits and whitespace checks. Three application defects were corrected:<br>• file routes answered `406` to the browser's `Accept` header, so receipt and clearance signatures and ledger evidence never displayed (latent since Phase 2);<br>• Dark-mode table styles leaked into the clearance paper;<br>• the two new models were missing from Django Superuser administration.<br>Test-side errors were also corrected. Updated the Catalogue, SRS, DBML, Migration Log, API documents and COMPONENTS.md. | `ronald` worktree at `b69d99f`, uncommitted. Backend 2,881/2,881; frontend 398/398; browser 299 tests in two complete runs, 298/299 and 296/299 (four non-overlapping timeouts in unchanged tests, each passing on rerun); real stack Phase 3 and Phase 2; audits zero. [Results](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026) | **PASS.** Phase 3 6/6 verified; overall 16/22 (72.73%). Stopped as instructed. Phase 4 not started; nothing committed, pushed, merged or activated; `ctug_workspace` untouched. |
| 2026-12-10 | Phase 3 targeted remediation | Owner-approved corrections before Phase 4. (1) The canonical Student default binding of the existing `clearance.signatures.self.manage`: a pinned amendment on the unchanged v2.7 catalogue, giving 99 permissions and 113 bindings in Django and SQL provisioning, with readiness accepting it. Tests use default Student permissions only. (2) Audited Class Adviser reassignment of unfinished requirements and Pending requests, from Academic Configuration and the framework administration. Closed semesters move, Archived semesters never do, and completed approvals are unchanged. The departmental transfer reused here also records the carried-over request. (3) Completed-clearance document snapshots captured with the final approval, with an `upgrade` snapshot for earlier completions. `clearance.0007`. | `ronald` worktree at `b69d99f`, uncommitted. [Results](../testing/TEST_RESULTS.md#wf-06-phase-3-targeted-remediation-10-december-2026) | Verified; default-off and not activated. Progress unchanged at 16/22. Phase 4 not started. |
| 2026-12-10 | FIN-08 | Added Reports → Financial reports: the Collection, Expense, Revenue and Transaction reports, the Financial summary and Student payment history, generated on request from the FIN-03 to FIN-06 ledgers with per-report filters, exact valid-only totals, the current fee position kept apart from date-filtered activity, and net cash inflow labelled not cash on hand. A redacted read-only projection for the SSG Advisor. Preview, multi-page 216 × 330 mm PDF and print with page numbers, re-authorized and re-checked before export. Reuses the existing `reports.financial.generate` and `reports.monitoring.financial.read` bindings. No migration. | `ronald` worktree at `b69d99f`, uncommitted. Disposable MySQL: check and drift clean, focused backend 33/33; affected frontend unit files 89/89 (new `financial-reports.test.mjs` 12, against real report bodies); new browser file 7/7 on three consecutive runs; lint, type check and build passed. [Results](../testing/TEST_RESULTS.md#wf-07-fin-08-implementation-checks-10-december-2026) | Implemented; consolidated verification in INT-04; default-off, not activated |

| 2026-12-10 | INT-02 | A payment reversal that leaves the fee unpaid reconciles the clearance in the reversal's own transaction. The Treasurer approval is withdrawn. For a completed clearance, the final approval and approved final request are also withdrawn, the clearance returns to Uncleared and its completion is marked invalid. Other approvals, the receipt (REVERSED) and all evidence are kept. Completions are recorded (`clearance_completions`, at most one valid) and reconciliations recorded once per reversal. An earlier completion's document is readable with a NOT VALID mark and no PDF or print. Recovery follows the §8.1 Treasurer rules with no substitution and needs a new explicit Chairperson approval. Correction notices were added in My clearance, My organizational fee, monitoring (`correction` filter) and Enrollment Verification. Serialized by the shared service locks, then a fixed lock order. | `ronald` worktree at `b69d99f`, uncommitted. `clearance.0008` (additive; backfills completion 1 from 0007 snapshots; rollback refused with evidence). Essential checks only: check and drift clean; INT-02 backend 10/10; affected backend suites 240/242, with two stale Phase 3 schema expectations corrected and the migration modules then 6/6; frontend unit 86/86; clearance browser file 14/14 on two consecutive runs; other affected browser files 28/28; lint, type check and build. [Results](../testing/TEST_RESULTS.md#wf-06wf-07-int-02-and-int-03-implementation-checks-10-december-2026) | Implemented; consolidated verification in INT-04; default-off, not activated. Phase 4 2/3; overall 18/22 (81.82%). |
| 2026-12-10 | INT-03 | Next-semester eligibility counts only the previous clearance's current status. A completion withdrawn by a reversal gives `clearance_required` with basis `previous_correction_required`. A settled fee alone or a historical completion never satisfies it. The first-time and verified-gap rules are unchanged, and no Admin verification was added. Finalization re-evaluates with the previous clearance row locked. A reversal after a later enrollment keeps that enrollment, its subjects and fee snapshot, records it and flags the clearance, with no penalty. | Same worktree and checks as INT-02. No migration. | Implemented; consolidated verification in INT-04. Phase 4 3/3; overall 19/22 (86.36%). INT-04 next. Nothing committed or activated; `ctug_workspace` untouched. |
| 2026-12-11 | INT-04 / ISSUE-05 | Executed the connected cross-session reversal scenario on real React, Django and isolated MySQL 8.4.13. Synthetic enrollment and clearance setup; Treasurer recorded payment and reversed it in authenticated React; the Student's already-open receipt and clearance viewers attempted exports; the Financial summary reflected ₱300 reversed and ₱0 net; Treasurer recorded the corrected payment, then the Chairperson approved the new final request. Verified receipt REVERSED marks on both PDF/print copies, refusal of stale clearance PDF/print, preserved original receipt/signoffs/snapshot and finalized later enrollment, correction-blocked then restored eligibility, and completion-2 PDF/print. | `backend/scripts/verify_int04_phase4_live.py` + `frontend/tests/browser/phase4-live.mjs`; `runner.py script int04-phase4-live ...`; **1/1**, 64.592 s, exit 0. Disposable database `test_ctug_registration_43a1ffb57b0db0ad`; logs and browser/PDF evidence in `.local/int04-handoff/evidence/phase4-connected-2026-12-11/`. No production code, owner database, launcher, feature switches, or canonical catalogue changed. | **PASS.** INT-04 complete; overall 20/22 (90.91%). INT-05 not started. No commit, push, merge, or activation. |
| 2026-12-11 | INT-05 | Refreshed the actual launcher to `cryptography 51.0.1` and `pip 26.3`, applied 12 migrations once to the shared `ctug_workspace` database, and provisioned the canonical Financial Reports service, 20 permission definitions and 27 role bindings. Enabled the reviewed Finance, Clearance and Reports switches for LOCAL, including automatic signatures, reversal reconciliation and enrollment eligibility. | Consistency checks and fresh Python/npm audits passed. MySQL checked all 66 tables, zero migrations remained, the repeat provisioning plan was empty, and LOCAL service and role checks passed. LAN flags verified off. The owner-requested backup exception is recorded. [Activation record](../operations/INT05_Local_Activation_2026-12-11.md) | **PASS · 21/22 (95.45%).** INT-06 pending. |

Append entries as tasks progress. Update phase totals and checkboxes only against verified completion evidence.

## 15. INT-01 inspection evidence

The source findings and rule assessments in this section describe the 6 December inspection checkpoint. Later implementation and verification are recorded in §7 and §14.

On 6 December 2026, the inspection started on a clean `ronald` checkout tracking `origin/ronald`. HEAD `b69d99f72ebcd67131416cae4cb7bd5784497f72` equals the supplied ZIP revision, and `git diff --name-status b69d99f72ebcd67131416cae4cb7bd5784497f72 HEAD` returned no changes. Recent commits were `b69d99f` (repository skill), `911d817` (WF-06/WF-07 plan), `4956bf5` (access controls and setup), `c02c1a3` (framework Superuser verification), `ee2e839` (framework Superuser administration), and `bbb6dc4` (bootstrap). The evidence below covers this checkout and uses the 5 December approved plan for new behavior.

### Verified source baseline

| Area | Current source and reusable behavior | Dependencies and gaps |
| --- | --- | --- |
| Enrollment and eligibility | [`academic/onboarding.py`](../../backend/apps/academic/onboarding.py) finalizes verified enrollment, `ParticipationSubject` rows, clearance and fee obligation in one transaction. Completed submission retries return the existing result. [`academic/eligibility.py`](../../backend/apps/academic/eligibility.py) uses prior actually activated periods, prior `Cleared` status, verified non-enrollment gaps and first-time evidence. | Keep the verified gap and pre-onboarding evidence checks, duplicate and transaction safeguards, and finalized academic records. The current eligibility read trusts the stored clearance status, so completion and reversal must make that read reflect current validity. |
| Academic signatory sources | [`academic/models.py`](../../backend/apps/academic/models.py) stores `Section.adviser`, finalized participation and enrolled subject/offering/instructor references. [`academic/teaching.py`](../../backend/apps/academic/teaching.py) provides eligible account search, active assignment checks and class-owned MIS codes. | Class Adviser and Subject Instructor resolve from these records. The current model source has no authoritative Department entity or class-to-department link. `Course` represents a program. Campus topology is unverified. |
| Clearance record and requirements | [`clearance/models.py`](../../backend/apps/clearance/models.py) and [`clearance/services.py`](../../backend/apps/clearance/services.py) enforce one clearance per student and semester and one per participation. Each confirmed subject has a requirement tied to its real offering and instructor. The only additional kinds are `treasurer_fee` and `school_admin_final`. The `clearance_requirement_shape` CHECK requires subject, offering and signatory on a subject requirement and NULL in all three fields on other kinds. Requirement states are `Pending` and `Signed`. | Keep unique natural keys and protected relationships. Extend the MySQL ENUMs and shape/state checks with a migration that preserves existing rows. Reconcile unresolved legacy final requirements to the approved Chairperson path while retaining recorded historical evidence. The existing framework-admin repair path and unresolved-subject reassignment guard do not supply the approved audited reassignment workflow. |
| Signature evidence | [`signatures/models.py`](../../backend/apps/signatures/models.py), [`services.py`](../../backend/apps/signatures/services.py) and [`clearance/models.py`](../../backend/apps/clearance/models.py) provide versioned private account PNGs with one active version and history retained. `RequirementSignoff` references one requirement, actual signer, acting role, timestamp and exact signature version and SHA-256. `decision` allows `approved` only. | The one-to-one sign-off constraint supports a single decision record. Later correction and re-signing need a way to identify current valid evidence while keeping every previous sign-off. Preserve the version/hash and historical identity through replacement, reassignment and rendering. |
| Clearance actions | [`signatures/signing.py`](../../backend/apps/signatures/signing.py) takes a confirmed manual approval, checks the assigned signatory, selected-role permission and active signature, and commits a sign-off and `Signed` state in a durable MySQL transaction. `WORKSPACE_CLEARANCE_SIGNING_ENABLED` defaults false at the service and has no normal route or activation entry. `signoff_signature_image` reads the stored version for a future authorized renderer. | The service cannot sign either current non-subject requirement while the shape constraint keeps its signatory NULL. There is no request/rejection/batch/final completion workflow or clearance PDF endpoint. The current durable single-decision transaction needs an explicit integration design before caller-owned payment, batch or completion transactions. |
| Fee schedule and obligation | [`finance/models.py`](../../backend/apps/finance/models.py), [`fees.py`](../../backend/apps/finance/fees.py) and [`obligations.py`](../../backend/apps/finance/obligations.py) hold one schedule per semester with at most one approved revision and one open draft, audited School Admin configuration and exact PHP decimal obligations. One obligation per participation and student/semester snapshots the approved revision and amount. `FeeObligation.status` supports only `Unpaid`, including zero-amount obligations. | [`finance/urls.py`](../../backend/apps/finance/urls.py) mounts semester-fee schedule/readiness APIs only. Collection dates, student search for collection, cash/partial payments, receipts, current balances, reversals, expenses, revenue and financial reports have no active implementation on this branch. [`reports/models.py`](../../backend/apps/reports/models.py) is a stub. Preserve original obligation amounts and academic period links when extending the ledger. |
| Routes and interface | [`config/urls.py`](../../backend/config/urls.py) mounts academic, finance schedule and own-signature endpoints. [`dev_features.py`](../../backend/config/dev_features.py) records local switches and prerequisites for fee configuration/approval, onboarding/finalization, Instructor class lists and MT-04 signatures. [`navigation.ts`](../../frontend/src/features/dashboard/navigation.ts) marks My clearance, Clearance reviews, Clearance monitoring and finance operations as planned. [`MySemesterPanel.tsx`](../../frontend/src/features/onboarding/MySemesterPanel.tsx) and [`OwnHistory.tsx`](../../frontend/src/features/onboarding/OwnHistory.tsx) show own summaries. My classes reads assigned enrollment and subject requirement status. [`SemesterFeesPanel.tsx`](../../frontend/src/features/finance/SemesterFeesPanel.tsx) handles the academic fee schedule. | No departmental configuration destination or dedicated operational clearance/form or finance transaction view is wired. [`onboardingApi.ts`](../../frontend/src/features/onboarding/onboardingApi.ts) validates the existing three kinds and two requirement states. Update shared contracts and existing summary readers when extending the backend. Reuse the dashboard and permission-gated navigation and support the existing appearance modes. |
| Migration baseline | In source, `academic.0004` precedes both `clearance.0001` and `finance.0002` (the latter also depends on `finance.0001`). `clearance.0002` depends on `clearance.0001`, `signatures.0001` and `access_control.0005`. `academic.0010` preserves class-owned MIS values and historical references. | Consult the migration files and the implemented section of [`full_schema.dbml`](../database/full_schema.dbml). Its earlier signatory, request, receipt and expense tables describe legacy or planned designs. Rehearse additive changes and populated upgrades on isolation. [`MIGRATION_LOG.md`](../database/MIGRATION_LOG.md) records past LOCAL work. The owner's database was outside this inspection. |

### Permission and provisioning reconciliation

- [`canonical.py`](../../backend/apps/access_control/catalogue/canonical.py) validated v2.7 at 6 roles, 10 services, 99 permissions and 112 default bindings. The generated [`workspace_seed.sql`](../../scripts/sql/workspace_seed.sql) contains the same insert counts. The `local_development_foundation` subset has 5 roles, 10 services, 94 permissions and 102 bindings before actor-attributed steps. [`bootstrap_workspace`](../../backend/apps/access_control/management/commands/bootstrap_workspace.py), [`configure_workspace_roles`](../../backend/apps/access_control/management/commands/configure_workspace_roles.py), [`generate_workspace_seed`](../../backend/apps/access_control/management/commands/generate_workspace_seed.py) and [`provision_access_control_v2_7_local_dev`](../../backend/apps/access_control/management/commands/provision_access_control_v2_7_local_dev.py) establish the distinction between canonical definitions, verified provenance, service readiness and effective access.
- `clearance.signatories.manage` defaults to `Admin` and describes older fixed/adviser maintenance. CL-01 needs exact authorization for the approved Technical Super Admin appointment scope. `access_control.delegate.clearance` is delegated governance. It does not confer appointment or sign-off authority. `clearance.organization_requests.sign` has existing Instructor, Treasurer and Admin defaults, so the endpoint must also enforce the specifically resolved responsibility. `clearance.requests.self.submit` has a legacy Active-period description that needs reconciliation with closed-semester recovery.
- `clearance.signatures.self.manage` defaults to Instructor, Treasurer and Admin. Student signature setup therefore depends on an effective Student-context grant. The historical MT-05 log records an intentional Student role binding already present at that checkpoint. Preserve that grant and other intentional grants, account overrides and custom roles during any catalogue reconciliation. Definition counts and the migration log cannot establish current provisioned rows or live access.
- `finance.fee_schedule.manage` canonically belongs to Admin, and the backend requires a genuine Admin grant. Treasurer collection settings are a separate capability. v2.7 defines three SSG Advisor monitoring grants for overview, redacted transactions and permitted reports. The staged v2.7 provisioner adds the role without those bindings when the definitions are unregistered. Report generation has a Treasurer default and `reports.financial.export` has no default binding. Historical Final-report language needs reconciliation with direct authorized reports and the Advisor's approved read-only projection.
- Apply exact-code HDAC checks through [`access_control/services.py`](../../backend/apps/access_control/services.py) and the selected role. The evaluator excludes Explicit Deny before permitting grants and checks active service, account and scoped role eligibility. Maintain distinct eligibility, assignment, period, object and ownership checks. [`OrdinaryAppointment`](../../backend/apps/access_control/models.py) and [`ordinary_role_runtime.py`](../../backend/apps/access_control/ordinary_role_runtime.py) govern Treasurer and SSG Advisor role evidence. Departmental signatory positions need their own semester scope and appointment history. Reuse the eligible-account and audit patterns. Preserve protected framework authority and keep management of ordinary permissions distinct from the clearance decision itself.

### Original clearance form search

The original source was unresolved during INT-01. The owner transferred original-form verification to a mandatory CL-03 prerequisite, satisfied later by the owner-supplied archive in §7. The initial search covered current and ignored workspace source and assets, document/template paths, local branches and remote-tracking refs, path and content history, reflogs and recoverable commit trees. `rg --files`, `rg -il`, `git ls-tree`, `git grep`, `git log --all --reflog --full-history`, `git log -G`, `git show` and read-only `git fsck --unreachable --no-reflogs` provided the search evidence. `git ls-remote --heads origin` identified four moved branch tips. `janrey` and `vince` point to the already inspected `4956bf5`. The additional `melgar` and `neil` objects at `ab04194` and `4b4276f` were inspected without updating branch refs. Their additional history yielded group-rating changes and the existing office-status candidate.

| Candidate | Verified result |
| --- | --- |
| `4c8ae11:frontend/src/features/clearance/ClearancePage.tsx` and `4c8ae11:docs/workflows/group b/WF-06_Clearance_Implementation.md` | Historical Student office-status dashboard. Its table has Office, Status, Remarks and Last updated. There is no subject/signature paper form or export. |
| `fd1d9c6:backend/clearance/models.py` (`origin/janrey`) and sibling `views.py` | Legacy database model defines five named office/advisory positions and subject requests. The views file is a stub. The legacy `frontend/src/css/finance.css` print rules target `frontend/src/features/finance/components/ReceiptModal.tsx`, a finance receipt. |
| Tracked design and use-case DOCX history, templates and assets | The dashboard design and use-case packages have no embedded media or matching form structure in their document, header or footer XML. The historical SRS v0.3 DOCX blob is empty. The clearance-named test screenshot concerns the previous-clearance onboarding gate. The frontend asset and backend template inventory produced no matching form. |

The plan specifies one persisted semester clearance, which the current model supports. The archive follow-up verified the original reusable layout and the six positions in §7. Workspace clearance print/PDF rendering remains part of CL-03, including copy parity, the approved nine-row minimum with blank fill and expansion, and safe pagination.

### Approved business-rule reconciliation

This table records the INT-01 source baseline. Later implementation and verification are recorded in the execution log.

| Rule | Status | Current evidence and implementation dependency |
| ---: | --- | --- |
| 1 | Missing | `Semester` has a start date. FIN-01 needs semester-scoped collection configuration with Treasurer authorization. |
| 2 | Missing | The obligation snapshot supplies the assessed amount. FIN-02/03 need scoped student search, cash confirmation, partial/full validation and retry-safe writes. |
| 3 | Missing | FIN-03 needs durable unique payment/receipt links, atomic creation and scoped downloads. |
| 4 | Missing | The finance audit mechanism records fee configuration. FIN-06 and INT-02 need attributable reversals, corrected transactions and cross-module reconciliation. |
| 5 | Missing | FIN-04 needs direct authorized expense recording and history. |
| 6 | Missing | FIN-04 needs optional private evidence. Any mandatory institutional requirement remains to be verified before changing the current rule. |
| 7 | Missing | FIN-05 needs a separate other-revenue transaction type. Keep it outside fee settlement. |
| 8 | Missing | FIN-08 needs real period/date totals, authorized generation and PDF download. Reconcile export and report permissions. |
| 9 | Partially implemented | The SSG Advisor role and canonical scoped read codes exist. FIN-01/06/08 need actual read-only data projections and authorization. |
| 10 | Missing | Historical obligations remain tied to their periods and academic lifecycle distinguishes Closed and Archived. FIN-03/06 need closed-period collection and the controlled Archived boundary. |
| 11 | Partially implemented | Enrollment Verification already creates one clearance and provides owned summaries. CL-02/03 extend requirement coverage and the dedicated view. |
| 12 | Missing | CL-05 needs a single post-settlement request action with idempotent distribution to the eligible signatories. |
| 13 | Conflicting | The current final requirement is `school_admin_final`. CL-01/02/07 replace the operational decision with an automatically routed Chairperson request once prior requirements are valid. |
| 14 | Missing | No rejection state, remarks or targeted resubmission. CL-05/06 need a request lifecycle and separate history. |
| 15 | Partially implemented | MT-04 signs one explicitly confirmed pending requirement. CL-06 needs individual review and explicitly selected batch approval, with independent evidence per requirement. |
| 16 | Missing | Signature setup is versioned. CL-04 needs explicit, purpose-specific consent and prospective revocation. |
| 17 | Partially implemented | Finalization preserves valid enrollment independently of signature setup. CL-04/FIN-03 need an outstanding-signature state and a retry path that preserves valid enrollment or payment. |
| 18 | Conflicting | Legacy catalogue defaults signatory management to Admin. CL-01 needs Technical Super Admin authorization, department/semester scope, previous-period copy and revalidation. Department topology is unverified. |
| 19 | Partially implemented | Subject assignment changes protect unresolved requirements and completed evidence. CL-01/02 need governed pending reassignment and append-only history. |
| 20 | Missing | The period model and read-only history distinguish Closed and Archived. CL-05/06/08 need closed-period work and protected Archived records. |
| 21 | Missing | CL-03/07 need an authorized completed document flow. The original layout was verified statically in §7. |
| 22 | Conflicting | Approved zero financial amounts can be assessed, but all obligations are stored as `Unpaid`. CL-04/FIN-03 need settlement without a cash entry and an authorized default Treasurer signature. |
| 23 | Conflicting | One-to-one sign-off and two-state clearance/requirement models cannot track reversal invalidation and later valid re-signing. INT-02 needs current validity and correction evidence while preserving the original payment, receipt and signatures. |
| 24 | Partially implemented | Eligibility already reads previous `Cleared` status. CL-07 and INT-02/03 need atomic completion and updated eligibility when validity changes. |
| 25 | Implemented | `academic/eligibility.py` and onboarding already enforce the prior applicable clearance and verified non-enrollment/first-time exceptions. INT-03 reuses that evaluator. |

### Official workflow mapping

The table uses the existing [WF-06 and WF-07 catalogue IDs](../workflows/CTU-G_Workspace_System_Workflow_Catalogue.md#wf-06--clearance-management). It maps the internal plan to those entries and preserves their titles and historical approval evidence. Cross-cutting work inherits the IDs of the workflows it verifies or changes. Other revenue feeds the transaction history and reports covered by WF-07.06 and WF-07.07.

| Task | Official entries | Implementation checkpoint and next dependency |
| --- | --- | --- |
| INT-01 | WF-06.01–WF-06.05, WF-07.01–WF-07.08 | Complete. Source and scope reconciliation recorded here. The original-form prerequisite transferred to CL-03 and was satisfied in the follow-up in §7. |
| CL-01 | WF-06.02, WF-06.03 | Complete in source and isolated verification. Campus-wide semester appointments, copy/history, and selected Technical Super Admin authority are implemented. Controlled activation is pending. |
| CL-02 | WF-06.01, WF-06.02 | Complete in source and isolated verification. Expanded enrollment requirements, historical reconciliation and scoped pending reassignment. Controlled migration and activation are separate. |
| FIN-01 | WF-07.01, WF-07.03, WF-07.06 | Missing. Reuse semester start and obligation data for scoped timing and overview. Ledger totals depend on FIN-03–06. |
| FIN-02 | WF-07.01, WF-07.02, WF-07.06, WF-07.08 | Partially implemented. Participation and obligations exist. Add Treasurer-scoped search, filters and payment history. |
| FIN-03 | WF-07.03, WF-07.04, WF-07.06 | Missing. Add atomic cash payments, receipt generation, balances, settlement and duplicate/overpayment protection. |
| FIN-04 | WF-07.05, WF-07.06 | Missing. Add expense recording, authorized history and optional evidence. |
| FIN-05 | WF-07.06, WF-07.07 | Missing. Add other revenue and include it in history and reports. |
| FIN-06 | WF-07.03, WF-07.04, WF-07.06 | Missing. Add attributable reversals and immutable originals. Coordinate downstream correction with INT-02. |
| FIN-07 | WF-07.02, WF-07.04, WF-07.06 | Partially implemented. Own obligation status and history are visible in onboarding. Add balance, transactions and receipt views. |
| CL-03 | WF-06.04, WF-06.05 | Original form verified statically. Existing Student summary and signature evidence are reusable. Implement both copies from one record using the verified original, then verify the actual PDF and print output. |
| CL-04 | WF-06.02, WF-06.03, WF-07.02, WF-07.03 | Partially implemented. Signature versions and manual sign-off exist. Add consent, exact payment-source evidence, deterministic Treasurer resolution and safe retry after missing authorization. |
| CL-05 | WF-06.01, WF-06.02, WF-06.04 | Missing. Add scoped post-settlement distribution, rejection visibility and targeted resubmission. |
| CL-06 | WF-06.03, WF-06.04 | Partially implemented. Assigned-class status and a manual signing service exist. Add queue scope, individual decisions and selected batch approval. |
| CL-07 | WF-06.02, WF-06.03, WF-06.05 | The new requirement is Department Chairperson. Add Chairperson routing, completion, and authorized document availability. |
| CL-08 | WF-06.04, WF-06.05, WF-07.06 | Partially implemented. Own period history and requirement status exist. Add authorized monitoring, filters, and historical access controls. |
| FIN-08 | WF-07.06, WF-07.07 | Missing. Add filtered ledger-backed financial reports and authorized PDF in Reports. |
| INT-02 | WF-06.02, WF-06.03, WF-06.04, WF-06.05, WF-07.03, WF-07.04, WF-07.06 | Missing. Reconcile financial validity, locks, clearance flags/document eligibility and original evidence after reversal. |
| INT-03 | WF-06.02, WF-06.03, WF-07.01, WF-07.08 | Partially implemented. The existing eligibility evaluator is reusable. Integrate completion and financial corrections without rewriting valid finalized enrollment. |
| INT-04 | WF-06.01–WF-06.05, WF-07.01–WF-07.08 | Partially implemented. Existing regression suites cover the foundations. Run the approved integrated matrix and populated migration rehearsal once both workflows exist. |
| INT-05 | WF-06.01–WF-06.05, WF-07.01–WF-07.08 | Missing for these integrations. Existing LOCAL bootstrap and readiness gates provide the path for separately authorized activation. |
| INT-06 | WF-06.01–WF-06.05, WF-07.01–WF-07.08 | Missing. Acceptance and local commit remain future work. |

### Verification and CL-01 scope

The focused frontend command `node --test tests/dashboard-navigation.test.mjs tests/student-onboarding.test.mjs tests/mt04-signatures.test.mjs` passed 36/36 without a backend. The focused Django tests passed 140/140 on a separate loopback MySQL 8.4.13 instance. Its data directory and port were verified before the run. `config.test_settings` created a fresh `test_ctug_registration_*` database. The run reported no Django system-check issues, destroyed the test database, and the temporary server and data directory were removed. The test selection covered onboarding and its concurrency/HTTP boundaries, fees, signature ownership and migration preservation, class-list provisioning, bootstrap/SQL parity and v2.7 authorization.

```text
python manage.py test apps.academic.test_student_onboarding apps.academic.test_student_onboarding_concurrency apps.academic.test_student_onboarding_http apps.academic.test_wf1101_residual apps.finance.test_semester_fees apps.signatures.test_mt04_signatures apps.signatures.test_mt04_migrations apps.access_control.test_bootstrap_workspace apps.access_control.test_instructor_class_lists_provisioning apps.access_control.test_v27_ordinary_management --settings=config.test_settings --noinput
```

Git status and revision checks, source searches, catalogue validation and SQL seed counts were also run during INT-01. This checkpoint covers existing foundations. Final integrated acceptance suites and rendered CL-03 PDF/print verification remain pending.

CL-01 uses the owner-confirmed campus-wide semester scope for four positions, eligible-account search by name or CTU-G ID, audited appointment history and previous-period copy with eligibility revalidation. The API validates Technical Super Admin clearance appointment authority in the selected role. The CL-02 implementation in §7 describes how those appointments now govern pending reassignment. Class Adviser, Subject Instructor and Student still resolve from the class section, enrolled offering and finalized participation respectively.
