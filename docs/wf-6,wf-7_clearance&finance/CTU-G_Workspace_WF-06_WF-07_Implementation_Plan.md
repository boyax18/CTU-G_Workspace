# CTU-G Workspace
## WF-06 Clearance Management and WF-07 Financial Management

**Version:** 1.0  
**Approved:** December 5, 2026  
**Status:** Business rules approved; implementation pending  
**Campus:** Cebu Technological University – Ginatilan Campus

## 1. Implementation tracker

**Progress: 0/22 tasks completed (0%).**

All tasks are unchecked because implementation has not started. These are internal planning IDs; reconcile them with the official Workflow Catalogue rather than replacing official workflow IDs.

### Phase 1 — Shared foundations (0/3)

- [ ] **INT-01 — Inspect latest implementation and reconcile approved business rules.** Verify current HEAD, existing models, migrations, permissions, feature gates and official workflow entries. Retrieve the original clearance design.
- [ ] **CL-01 — Departmental signatory configuration.** Implement four configurable positions, department/semester scope, previous-period copy, eligibility and appointment history.
- [ ] **CL-02 — Clearance requirements and historical reconciliation.** Extend existing clearance requirements and reconcile obsolete School Admin final requirements without destroying historical evidence.

### Phase 2 — Financial operations (0/7)

- [ ] **FIN-01 — Overview and collection settings.** Add financial statistics, filters and Treasurer-adjustable collection start date; wire real totals as transaction functionality becomes available.
- [ ] **FIN-02 — Enrolled students and fee obligations.** Retrieve finalized participation and fee obligations, with search, filters and payment history.
- [ ] **FIN-03 — Cash payments and automatic receipts.** Implement full/partial payments, unique references, settlement and automatic downloadable receipts.
- [ ] **FIN-04 — Expenses.** Direct recording and optional supporting evidence, subject to institutional policy.
- [ ] **FIN-05 — Revenue.** Direct recording of non-fee income.
- [ ] **FIN-06 — Transaction corrections and history.** Audited reversals, corrected transactions and historical views.
- [ ] **FIN-07 — Student organizational fee interface.** Own obligations, balances, payment history and receipt downloads.

### Phase 3 — Clearance operations (0/6)

- [ ] **CL-03 — Student clearance interface and duplicated forms.** Reuse the exact existing Clearance System design; render both copies from one record, with expandable rows and print/PDF support.
- [ ] **CL-04 — Automatic Student and Treasurer signatures.** Purpose-specific consent, deterministic Treasurer resolution, missing-signature handling and preserved evidence.
- [ ] **CL-05 — Combined signature requests.** One request action, eligibility checks, distribution, rejection remarks and targeted resubmission.
- [ ] **CL-06 — Instructor reviews and batch approvals.** Subject, departmental and advisory queues, individual decisions and explicitly selected batch signing.
- [ ] **CL-07 — Chairperson final signing.** Automatically route eligible final requests and complete clearance upon authorized approval.
- [ ] **CL-08 — Clearance monitoring and history.** Authorized monitoring, period/section filters and historical records.

### Phase 4 — Reports and integration (0/3)

- [ ] **FIN-08 — Financial reports and PDF exports.** Direct authorized reports in the existing Reports module.
- [ ] **INT-02 — Payment reversal and clearance reconciliation.** Reconcile financial requirements, signing eligibility, completion flags and historical evidence.
- [ ] **INT-03 — Next-semester eligibility integration.** Reuse existing previous-clearance and verified non-enrollment exception rules.

### Phase 5 — Final verification and activation (0/3)

- [ ] **INT-04 — Integrated regression and migration rehearsal.** Verify both modules and existing functionality using isolated MySQL databases, including historical records and rollback.
- [ ] **INT-05 — Controlled LOCAL activation.** Apply necessary migrations and local provisioning only with explicit owner authorization for the target database; preserve LAN/production safeguards.
- [ ] **INT-06 — Final manual acceptance and local commit.** Complete acceptance scenarios, update relevant documentation and workflow evidence, and record final local commit. No automatic push or merge.

| Phase | Tasks | Completed | Status |
| --- | ---: | ---: | --- |
| Shared foundations | 3 | 0 | Pending |
| Financial operations | 7 | 0 | Pending |
| Clearance operations | 6 | 0 | Pending |
| Reports and integration | 3 | 0 | Pending |
| Verification and activation | 3 | 0 | Pending |
| **Total** | **22** | **0** | **Pending** |

Update checkboxes only after implementation and applicable verification. Record actual commits, tests and blockers in the execution log. Follow Inspect → Reconcile → Approve → Implement → Test → Commit, combining authorized work where practical. Avoid repetitive approvals and unrelated tasks. Approval of this plan is not authorization to start coding, modify the owner's database or deploy.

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

### FIN-05 — Other revenue

Treasurer records non-fee income directly. Required: source, description, positive amount and revenue date. Optional supporting evidence; preserve academic period, responsible account, transaction reference and timestamp.

Examples: fundraising, donations and authorized event proceeds. Do not double-count organizational fees as other revenue.

### FIN-06 — Corrections and transaction history

Provide separate transaction lists with search, date/period filters, details, responsible accounts and appropriate correction actions.

Incorrect payment: create an audited reversal referencing the original, with reason, actor and timestamp, then record the correct payment. No silent editing or deletion of posted payments. Preserve original evidence and link corrections. Expense and revenue corrections follow the same traceable-history principle; exact mechanics depend on existing schema.

Example: original erroneous ₱300 payment, −₱300 reversal, corrected ₱200 payment; valid collection becomes ₱200. A bookkeeping reversal alone is not proof that physical cash was refunded.

### FIN-07 — Student organizational fee

Students view only their own obligations, paid amounts, balances, statuses, payment history, period history and individual downloadable receipts. Provide access to My clearance once settled. Retain previous-school-year records. Students do not record their own cash payments.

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

An Instructor may hold multiple positions with independent approval evidence for each requirement. Reassign pending requirements with audit history; do not change completed signatures or historical personnel.

### CL-02 — Clearance creation and requirements

Reuse the existing semester clearance and requirement foundation. Finalized enrollment creates or retrieves one clearance per student per semester. Extend requirement types and reconcile obsolete School Admin final requirements with Chairperson final signing without deleting evidence.

For seven enrolled subjects: seven subject signatures, Treasurer, Computer Lab In-charge, Organization Adviser, Class Adviser, Chairperson and Student = 13 signature requirements.

Missing appointments/signatures are visible and actionable, not automatically completed. Preserve valid enrollment and payment. Never fabricate historical sign-offs. Blank visual rows are not actual requirements.

### CL-03 — Student clearance interface and PDF

Retrieve and reuse the **exact existing Clearance System design**, not a new card-based document or invented template. The original structure includes student name, course/year/section, ID number, subject code, title/description, Instructor name and signature.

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

**Dependency:** the exact original template has not yet been retrieved; this structural description is not a replacement for it.

### CL-04 — Automatic Student and Treasurer signing

Reuse existing owner-controlled Signature Management and signature versions. Automatic consent is explicit and purpose-specific, granted once and revocable for future use.

- Student signature: automatically applied to own clearance after finalized enrollment when valid signature and consent exist.
- Treasurer signature: applied only after full settlement and valid authorization from the deterministically resolved Treasurer.
- Missing signature or consent: save the valid enrollment/payment, identify outstanding requirement and complete signing once authorized. Do not require repeating the transaction.

Preserve exact signature version, signer account, acting role, purpose, timestamp and applicable source evidence. Do not substitute another person's signature when the resolved signer lacks consent. Manual approvals remain explicit signing actions.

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

### CL-06 — Instructor clearance reviews

| Queue | Scope |
| --- | --- |
| Subject signatories | Students actually enrolled in assigned classes; use class-specific MIS codes |
| Departmental signatories | Students within actual appointment; Chairperson receives only eligible final requests |
| Advisory signatories | Students in applicable advisory class section |

Provide search, filters, individual review, approve/reject, required rejection remarks, history and batch approval of explicitly selected eligible requests. Each approval receives independent attributable evidence. An Instructor with multiple positions approves each requirement independently. Revalidate actual assignments, effective permissions and eligibility at signing time.

### CL-07 — Chairperson final approval

Automatically submit final request only when all preceding requirements are complete and currently valid. Chairperson explicitly reviews and signs. System marks Cleared, enables completed PDF/print and updates next-semester eligibility. No additional School Admin approval.

### CL-08 — Monitoring and historical records

Authorized administrators view student completion, outstanding fees, pending requirements and historical clearance status. Filter by academic period, course, class section and status. Monitoring does not grant signing authority or access to arbitrary signature images.

Unfinished clearance remains actionable for closed semesters. Archived records remain protected from ordinary modification. Preserve historical identities, sign-offs and signature versions when personnel change.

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

Exact current-validity states and re-signing behavior for corrected previously completed clearances must be reconciled with existing schema before coding. Do not present clearance as currently valid when required financial settlement is invalid.

### 8.3 Next-semester eligibility

Reuse existing returning-student clearance gate and first-time/no-prior-required-clearance and verified non-enrollment gap exceptions. Do not add a separate Admin verification after student confirmation. Protect already finalized legitimate enrollment records.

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

## 13. Planning status and unresolved technical dependencies

| Area | Status |
| --- | --- |
| All 25 business decisions | Approved |
| Previously agreed requirements | Retained |
| Signing hierarchy and Treasurer resolution | Approved |
| Navigation and roadmap | Consolidated planning baseline |
| Exact Clearance System template | Pending retrieval |
| Latest source, schema and permission reconciliation | Pending INT-01 |
| Mandatory institutional financial rules, if applicable | Verify before overriding existing controls |
| Detailed migrations and state transitions | Pending source reconciliation |
| Coding, database changes and activation | Not started / not authorized by this document |

The owner approved the business rules, not execution. Technical examples such as expense categories and display status names must align with actual source conventions. No additional feature scope without approval.

## 14. Execution log

| Date | Task IDs | Work / result | Commit or evidence | Status / blocker |
| --- | --- | --- | --- | --- |
| 2026-12-05 | Planning | All 25 business rules approved; plan consolidated | This document | Implementation pending |

Append entries during implementation. Update phase totals and checkboxes only against verified completion evidence.
