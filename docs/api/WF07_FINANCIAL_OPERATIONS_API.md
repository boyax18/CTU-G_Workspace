# WF-07 Financial Operations API — FIN-01 to FIN-08

**Status:** Implemented and verified in isolation on 8 December 2026. Both switches are off by default and nothing is enabled in a local, LAN or production environment. Source: `backend/apps/finance/operations_api.py`, `operations.py`, `access.py` and `urls.py`. Tests: `apps.finance.test_financial_operations`.

**FIN-03 status:** Implementation complete; verification pending. The payment, receipt and transaction routes below are implemented with focused checks only. Comprehensive verification is deferred to the consolidated Phase 2 regression after FIN-07. Their switch is off by default. Source: `backend/apps/finance/payments.py`, `settlement.py` and `operations_api.py`. Tests: `apps.finance.test_cash_payments`.

**FIN-04 and FIN-05 status:** Implementation complete; verification pending. The expense, other-revenue and evidence routes below have focused checks only. Source: `backend/apps/finance/ledger.py`, `evidence.py` and `operations_api.py`. Tests: `apps.finance.test_expenses`, `apps.finance.test_revenue`.

**FIN-06 status:** Implementation complete; verification pending. The reversal, corrected-entry and Advisor monitoring routes below have focused checks only. Source: `backend/apps/finance/corrections.py`, `payments.py`, `ledger.py` and `operations_api.py`. Tests: `apps.finance.test_corrections`.

**FIN-08 status (10 December 2026):** Implementation complete; essential checks passed; consolidated verification in INT-04. The report routes below are read only and default-off. Source: `backend/apps/finance/reports.py`, `access.py` and `operations_api.py`. Tests: `apps.finance.test_reports`.

**FIN-07 status:** Implementation complete; verification pending. The Student's own read-only routes below have focused checks only. Source: `backend/apps/finance/student_fees.py`, `payments.py` and `operations_api.py`. Tests: `apps.finance.test_student_fees`.

## Conventions

| Item | Behaviour |
| --- | --- |
| Base path | `/api/v1/finance/operations/` |
| Switches | `WORKSPACE_FINANCIAL_OVERVIEW_ENABLED` for periods, the overview and collection settings. `WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED` for students and obligations. Periods open if either is on. `WORKSPACE_FINANCE_PAYMENTS_ENABLED` (FIN-03) for payments, receipts and transactions; it also needs the students switch. `WORKSPACE_FINANCE_EXPENSES_ENABLED` (FIN-04) and `WORKSPACE_FINANCE_REVENUE_ENABLED` (FIN-05) each need the overview switch; the evidence route opens when either is on. `WORKSPACE_FINANCE_CORRECTIONS_ENABLED` (FIN-06) needs the overview switch; each reversal route also needs its ledger's switch. A closed switch returns 503 without detail. |
| Session | Workspace session cookie. POST requires `X-CSRFToken` from `GET /api/v1/auth/csrf/`. |
| Inputs | Unknown or repeated query fields return 400. JSON bodies reject duplicate keys and unknown fields. Path identifiers are positive 32-bit integers. |
| Money | Exact decimal strings with two places, for example `"1500.00"`. Currency is PHP. |
| Dates | `YYYY-MM-DD` campus dates (Asia/Manila). Timestamps are ISO 8601. |
| Caching and throttling | Responses are `no-store`. Per account: 180 reads and 40 writes a minute. |
| File routes | Receipt signatures (`receipts/<id>/signature/`, `my-fees/receipts/<id>/signature/`) and evidence files (`evidence/<id>/`) ignore the request's `Accept` header. The browser asks for the file's own type, for example `Accept: image/png`. Success returns the file; an error returns the JSON body below. Before the 10 December 2026 correction, such a request was refused with `406 not_acceptable`. |
| Authority | Every request re-authorizes. Session `finance` hints only drive navigation. |

## Access

Treasurer and SSG Advisor contexts count only with a verified appointment under the ordinary-role runtime. When role context is enforced, the selected context must be that role. An account-specific Deny of any required code wins.

| Endpoint | Selected context and exact permissions |
| --- | --- |
| Periods | Any context allowed to use the overview or the student list |
| Overview | Treasurer with `finance.summary.read` (`viewer.mode` `treasurer`), or SSG Advisor with `finance.monitoring.overview.read` (`monitor`, read-only) |
| Collection settings | Treasurer with `finance.summary.read` and `finance.payments.record` |
| Students, obligation detail | Treasurer with `finance.payments.read` |
| Record payment (FIN-03) | Treasurer with `finance.payments.record` and `finance.receipts.issue`. A Deny of either refuses. |
| Transactions, receipt, receipt signature (FIN-03) | Treasurer with `finance.payments.read`. Any eligible Treasurer may open and reprint any receipt of the campus. |
| Record expense (FIN-04) | Treasurer with `finance.expenses.record`; with evidence also `finance.expense_images.attach` |
| Record other revenue (FIN-05) | Treasurer with `finance.funds.record`, with or without evidence |
| Expense and revenue lists and details, evidence files (FIN-04/05) | Treasurer with `finance.ledger.read` |
| Reverse a payment, expense or revenue entry (FIN-06) | Treasurer with that kind's recording code: `finance.payments.record`, `finance.expenses.record` or `finance.funds.record`. No separate reversal code and no approval step. |
| Redacted transaction summaries (FIN-06) | SSG Advisor with `finance.monitoring.transactions.read` (`monitor`, read-only) |
| Own fee record; own receipts and signatures (FIN-07) | Student with `finance.payments.self.read`; receipts with `finance.receipts.self.read` (`owner`, read-only, own records only) |
| Financial reports (FIN-08) | Treasurer with `reports.financial.generate` plus the report's ledger code(s):<br>• Collection and Student payment history: `finance.payments.read`;<br>• Expense and Revenue: `finance.ledger.read`;<br>• Transaction: both;<br>• Financial summary: `finance.summary.read`.<br>Or SSG Advisor (`monitor`, read-only, redacted) with `reports.monitoring.financial.read` plus `finance.monitoring.overview.read` (Collection, Financial summary) or `finance.monitoring.transactions.read` (Expense, Revenue, Transaction). The Advisor never gets Student payment history or the student lookup. The `reports` service must be active. |

Admin, Student and Instructor contexts are refused on the operations routes; the Student uses only the FIN-07 routes. The School Admin manages fees through `/api/v1/finance/semester-fees/`.

## Endpoints

### `GET periods/`

Returns `{"results": [period]}`, newest first, up to 40 semesters of every status. A `period` is the semester reference (`semester_id`, `term`, `label`, `status`, `school_year_id`, `school_year_label`) plus `start_date` and `end_date`.

### `GET overview/<semester_id>/?date_from=&date_to=`

Both dates are optional. When both are present, `date_to` must be on or after `date_from` and within 400 days.

```json
{
  "semester": {"semester_id": 9, "status": "Active", "start_date": "2026-08-10", "end_date": "2026-12-18", "...": "..."},
  "viewer": {"mode": "treasurer"},
  "filters": {"date_from": null, "date_to": null},
  "collection": {"state": "open", "can_collect": true, "effective_start_date": "2026-08-03",
                 "semester_start_date": "2026-08-10", "source": "treasurer_adjusted",
                 "adjusted_start_date": "2026-08-03", "setting_version": 1, "editable": true,
                 "today": "2026-12-08", "can_edit": true},
  "position": {"scope": "semester_current", "total_obligations": "3000.00", "collected": "500.00",
               "outstanding": "2500.00", "collected_source": "settlement_projection",
               "obligation_count": 2, "paid_count": 0, "partial_count": 1, "unpaid_count": 1,
               "zero_fee_count": 0, "participation_count": 2, "missing_obligation_count": 0,
               "collection_progress_percent": "16.67", "collection_progress_reason": null,
               "payment_recording": {"status": "unavailable", "dependency": "FIN-03"}},
  "activity": {"scope": "semester_to_date",
               "fees_assessed": {"status": "available", "amount": "3000.00", "count": 2, "zero_fee_count": 0},
               "organizational_fees_collected": {"status": "unavailable", "amount": null, "dependency": "FIN-03"},
               "other_revenue": {"status": "unavailable", "amount": null, "dependency": "FIN-05"},
               "expenses": {"status": "unavailable", "amount": null, "dependency": "FIN-04"},
               "net_cash_inflow": {"status": "unavailable", "amount": null, "dependency": "FIN-03/FIN-04/FIN-05"},
               "reversals": {"status": "not_applicable", "dependency": "FIN-06"}},
  "charts": {"settlement": [{"status": "Paid", "count": 0}, {"status": "Partial", "count": 1}, {"status": "Unpaid", "count": 1}],
             "position": [{"key": "collected", "amount": "500.00"}, {"key": "outstanding", "amount": "2500.00"}],
             "daily_collections": {"status": "unavailable", "dependency": "FIN-03"}}
}
```

`position` is always the semester's current total and ignores the dates. Dates scope `activity` only. `collection_progress_percent` is `null` with reason `no_assessed_amount` when nothing is assessed. An unavailable metric always has `amount: null`, never zero.

`collection.state` is one of `archived`, `not_available` (Draft), `no_start_date`, `scheduled`, `open`, or `open_closed_period` (Closed, outstanding fees collectible). `editable` is true for Draft, Active and Deactivated semesters. `can_edit` is present only on overview and settings responses.

### `POST collection-settings/<semester_id>/`

```json
{"collection_start_date": "2026-08-03", "expected_version": null}
```

`collection_start_date` is a date between 1 January of the school year's start year and the semester end, or `null` to use the official start. `expected_version` is the current `setting_version`, or `null` before the first setting. The response is `{"semester": period, "collection": collection}` with the new version. Each change is written in one durable transaction and audited in `finance_audit_logs` as `finance.collection_settings.update`. Semester dates, fees and obligations never change.

### `GET students/<semester_id>/?q=&section_id=&status=&page=`

| Parameter | Rule |
| --- | --- |
| `q` | Up to 60 characters. Only the first 6 words are used. Each word must match CTU-G ID, first, middle or last name, course code or name, or a class section such as `1A`, `BSIT-1A` or `BSIT - 1A` |
| `section_id` | A class section used in this semester |
| `status` | `unpaid`, `partial`, `paid` or `missing` |
| `page` | 1 to 2000; 25 rows a page |

```json
{
  "semester": {"...": "..."}, "viewer": {"mode": "treasurer"}, "page": 1, "page_size": 25, "total": 2,
  "results": [
    {"participation_id": 31, "student": {"account_id": 41, "ctug_id": "2026001", "full_name": "Maria Dela Cruz"},
     "course_code": "BSIT", "year_level": 1, "section": {"section_id": 7, "name": "BSIT - 1A", "short_name": "1A"},
     "obligation_id": 51, "fee": "1500.00", "paid": "0.00", "balance": "1500.00", "status": "Unpaid", "zero_fee": false},
    {"participation_id": 33, "student": {"...": "..."}, "course_code": "BSCS", "year_level": 1, "section": null,
     "obligation_id": null, "fee": null, "paid": null, "balance": null, "status": "missing_obligation", "zero_fee": false}
  ],
  "sections": [{"section_id": 7, "name": "BSIT - 1A", "short_name": "1A"}],
  "collection": {"state": "open", "...": "..."},
  "actions": {"payment_history": {"status": "available"},
              "record_payment": {"status": "unavailable", "dependency": "FIN-03"}}
}
```

Rows are finalized semester participations, ordered by CTU-G ID. An approved ₱0.00 fee is `Paid` with `zero_fee: true` and has no transaction. `missing_obligation` marks a finalized participation without its expected obligation. It is an inconsistency, not a zero fee.

### `GET obligations/<obligation_id>/`

Returns the obligation figures with `semester`, `student`, `course_code`, `year_level`, `section`, `fee_revision_number`, `currency`, `assessed_at` and `settled_at`. It also returns `settled_without_payment` (true for a settled zero fee), `payment_history: {"status": "unavailable", "dependency": "FIN-03"}`, `collection` and `actions`. The ledger is reported as unavailable, never as an empty history.

With FIN-03 on, `payment_history` is `{"status": "available", "results": [payment, ...]}`, oldest first, and `actions.record_payment` is `{"status": "available", "can_sign": true}`. When the action is refused it is `{"status": "unavailable", "reason": "not_authorized" | "collection_not_open"}`. The overview's `position.payment_recording` becomes `available`. `activity.organizational_fees_collected` is summed from the ledger for the date filter, and `charts.daily_collections` returns `{"status": "available", "days": [{"date", "amount", "count"}]}`. Days run from the filter start, the collection start or the first payment, through the filter end or today, with at most 400 dense campus days.

### FIN-03 payment object

```json
{"payment_id": 61, "reference": "FP-20261208-0A1B2C3D", "sequence": 1, "amount": "300.00",
 "balance_before": "1500.00", "balance_after": "1200.00", "status_after": "Partial", "method": "Cash",
 "recorded_at": "2026-12-08T02:00:00.123456+00:00",
 "processed_by": {"account_id": 5, "ctug_id": "2026900", "full_name": "Juan Santos"},
 "receipt": {"receipt_id": 71, "receipt_number": "OR-2026/0001", "signed": false}, "obligation_id": 51,
 "validity": "valid", "reversal": null, "corrects": null}
```

`reference` is the system's internal reference: `FP-`, the campus date and 8 random hex digits, unique. The visible receipt number is the Treasurer's entry. `validity` is `valid` or `reversed` (FIN-06); `reversal` and `corrects` are described under FIN-06 corrections.

### `POST payments/` (FIN-03)

Body, all six fields required and no others:

```json
{"obligation_id": 51, "amount": "300.00", "receipt_number": "OR-2026/0001", "expected_balance": "1500.00",
 "idempotency_key": "0f8fad5b-d9cb-469f-a165-70867728950e", "sign_receipt": false}
```

| Field | Rule |
| --- | --- |
| `amount` | String, at most two decimals, more than 0.00 and at most 100000.00. More than the locked balance is `amount: exceeds_balance`; overpayment is never accepted. |
| `receipt_number` | Typed by the Treasurer; never generated, suggested or prefilled. Trimmed, at most 50 characters, letters and digits optionally separated by single `-`, `/` or `.`. Kept as entered. Uniqueness compares the upper-case form across every receipt of every period (`receipt_number_key`). |
| `expected_balance` | The balance the Treasurer reviewed. A different locked balance is `409 balance_changed` and records nothing. |
| `idempotency_key` | Lower-case UUID for one confirmation. The same key with the same values returns the original (200, `replayed: true`); with different values it is `409 idempotency_conflict`. |
| `sign_receipt` | Boolean, this receipt only. When true and the Treasurer has an active signature, that exact version and its SHA-256 are stored with the receipt. Without one, the receipt is unsigned and the payment is still valid. Clearance consent is never reused. |

Under one transaction the server locks the permissions, account, semester, obligation and signature, in that order. It checks the period: Archived is `409 period_archived`; a period not yet open is `409 collection_not_open` with `state`; Active, Deactivated and Closed semesters are collectible once open. It then checks the balance (`409 already_settled` at zero), the receipt number (`409 receipt_number_taken`) and the amount. It inserts the append-only payment, updates the obligation projection (Paid sets `settled_at`) and re-sums the ledger (`409 state_changed` on mismatch). Finally it stores the receipt snapshot with its canonical SHA-256 and writes the audit entry `finance.payment.record`. Response 201, or 200 on replay:

```json
{"replayed": false, "payment": {"...": "payment object"}, "receipt": {"...": "receipt object"},
 "obligation": {"obligation_id": 51, "fee": "1500.00", "paid": "300.00", "balance": "1200.00", "status": "Partial", "zero_fee": false},
 "signature": {"requested": false, "applied": false}}
```

A ₱0.00 fee is already Paid and accepts no payment (`already_settled`); no payment or receipt is fabricated. Recording never signs a clearance requirement or marks a Student Cleared. The read-only `settlement.settlement_evidence(obligation_id)` names the Treasurer for CL-04. One payment that settled the full fee names its processing Treasurer. Several payments, or a zero fee, name the semester's configured Default Organization Treasurer.

### `GET receipts/<receipt_id>/` (FIN-03)

```json
{"receipt_id": 71, "receipt_number": "OR-2026/0001", "payment_reference": "FP-20261208-0A1B2C3D", "payment_id": 61,
 "obligation_id": 51, "issued_at": "2026-12-08T02:00:00.123456+00:00",
 "content": {"layout": "ssg-treasurer-acknowledgement-v1", "receipt_number": "OR-2026/0001", "date": "2026-12-08",
             "name": "DELA CRUZ, MARIA", "id_number": "2026001", "course_year_section": "BSIT - 1A",
             "school_year_semester": "2026–2027 - 1st Semester", "currency": "PHP", "amount": "300.00",
             "amount_in_words": "Three Hundred Pesos Only", "status": "Partial", "received_by": "JUAN SANTOS", "signed": false},
 "content_sha256": "…64 hex…", "signature": {"status": "unsigned"},
 "validity": {"status": "valid", "reversal": null}}
```

`content` is the immutable snapshot both receipt copies print. `status` is the cumulative status after this payment, and `received_by` is the processing Treasurer. Every read recomputes the digest; a mismatch is `503` and the receipt is not served. A reversed payment's receipt keeps its snapshot and reports `{"status": "reversed", "reversal": {...}}`.

### `GET receipts/<receipt_id>/signature/` (FIN-03)

The exact signature version stored with a signed receipt, as `image/png`, with `Content-Disposition: inline`, `nosniff`, `Content-Security-Policy: default-src 'none'; sandbox`, `Cross-Origin-Resource-Policy: same-origin`, `Cache-Control: no-store` and an ETag of its SHA-256. An unsigned receipt is `404`. If the stored bytes no longer match the recorded digest, the response is `503`. There is no public file URL.

### `GET transactions/<semester_id>/?q=&date_from=&date_to=&page=` (FIN-03)

Transactions → Organizational fees: the semester's payments, newest first, 25 a page. `q` matches CTU-G ID, first or last name, payment reference or receipt number (up to six words). Dates are campus dates. The response holds `semester`, `viewer`, `filters`, `page`, `page_size`, `total`, `valid_count`, `total_amount` (valid payments for the filters) and `results` (payment objects with `student`).

### FIN-04/05 ledger entry object

```json
{"kind": "expense", "entry_id": 31, "reference": "EX-20261208-0A1B2C3D", "semester_id": 9, "currency": "PHP",
 "amount": "780.00", "date": "2026-12-07", "recorded_at": "2026-12-08T02:00:00+00:00",
 "recorded_by": {"account_id": 5, "ctug_id": "2026900", "full_name": "Juan Santos"},
 "acting_role": {"role_id": 3, "role_name": "Treasurer"},
 "evidence": {"evidence_id": 4, "file_type": "pdf", "content_type": "application/pdf", "byte_size": 2048},
 "validity": {"status": "valid"}, "corrects": null, "description": "Tarpaulin printing", "category": "printing",
 "category_label": "Printing"}
```

A revenue entry has `"kind": "revenue"`, a `RV-` reference and `source` in place of `category` and `category_label`. `date` is the expense date or the date received. `evidence` is `null` when none was attached; the bytes are never in the JSON.

### `POST expenses/` (FIN-04) and `POST revenue/` (FIN-05)

| Field | Rule |
| --- | --- |
| `semester_id` | Active, Deactivated or Closed semester. Draft is `409 period_not_open`; Archived is `409 period_archived`. |
| `category` (expense) | `supplies`, `events`, `transportation`, `printing` or `other` |
| `source` (revenue) | Required, at most 120 characters |
| `description` | Required, at most 300 characters |
| `amount` | String, more than 0.00 and at most 1000000.00, two decimals at most (`amount: too_large` above the bound) |
| `expense_date` / `revenue_date` | Not after today (`future`) and within the school year (`outside_period`) |
| `idempotency_key` | Lower-case UUID for one confirmation. A retry with the same values returns the original (200, `replayed: true`); different values are `409 idempotency_conflict`. |
| `evidence` | Optional `data:` URL of a PNG, JPEG or PDF of at most 2 MiB (about 2.8 MB encoded). The type is checked by content; images 16–10,000 px a side and at most 40 megapixels; PDFs must not be encrypted or contain scripts, actions, embedded files, form submission, rich media or XFA. Refusals: `evidence: too_large`, `unsupported`, `corrupt`, `dimensions` or `active_content`. |

Unknown fields (for example `obligation_id` or `student_id` on revenue) are 400. The response is `201 {"replayed": false, "entry": {...}}`. Neither ledger touches an obligation, payment or receipt.

### `GET expenses/semester/<semester_id>/?q=&category=&date_from=&date_to=&page=` and `GET revenue/semester/<semester_id>/?q=&date_from=&date_to=&page=`

Newest business date first, 25 a page. `q` matches reference, description, source (revenue) or the recording Treasurer's CTU-G ID or name. `category` is accepted on expenses only. The response holds `semester`, `viewer`, `filters`, `page`, `page_size`, `total`, `valid_count`, `total_amount` (for the filters), `results` and `recording`: `{"status": "available", "can_attach_evidence": bool}` or `{"status": "unavailable", "reason": "not_authorized" | "period_archived" | "period_not_open"}`. Recording hints never authorize.

### `GET expenses/<entry_id>/` and `GET revenue/<entry_id>/`

One entry object with `semester` added.

### `GET evidence/<evidence_id>/`

The private file of one expense or revenue entry, with its recorded content type, `Content-Disposition: attachment; filename="<reference>-evidence.<ext>"`, `nosniff`, a sandbox CSP, `Cross-Origin-Resource-Policy: same-origin`, `no-store` and an ETag of its SHA-256. Bytes that no longer match the recorded digest are `503`. Unknown identifiers are authorized first, then `404`, so the answer reveals nothing.

### Overview with FIN-04 and FIN-05

`activity.expenses` and `activity.other_revenue` become `{"status": "available", "amount", "count"}` by business date while their switches are on. `activity.net_cash_inflow` is `{"status": "available", "amount", "basis": "collections_plus_revenue_minus_expenses", "excludes": ["opening_balance"], "is_cash_on_hand": false}` only when FIN-03, FIN-04 and FIN-05 are all on; otherwise it is unavailable with the missing dependencies. Other revenue never changes `position.collected`, `outstanding` or progress.

### FIN-06 corrections

With `WORKSPACE_FINANCE_CORRECTIONS_ENABLED` on, a posted payment, expense or revenue entry can be reversed once and then corrected by a new entry that names the reversal. Nothing is edited or deleted. A reversal is bookkeeping only; it does not record a cash refund.

#### `POST payments/<payment_id>/reversal/`, `POST expenses/<entry_id>/reversal/`, `POST revenue/<entry_id>/reversal/`

Body, both fields required and no others: `{"reason": "Amount entered incorrectly", "idempotency_key": "<lower-case UUID>"}`. `reason` is trimmed text of at most 500 characters (`reason: required` or `reason: invalid`). Each route also needs its ledger's switch.

Under one durable transaction the server locks the permissions and account, then the semester, the obligation (payments), the original and the reversal. An unknown identifier is authorized first, then `404`. Archived is `409 period_archived`; Active, Deactivated and Closed semesters accept reversals whether or not collection is open. A second reversal is `409 already_reversed`. For a payment, the obligation's valid total must still match its projection (`409 state_changed`). The obligation becomes Partial if valid payments remain, or Unpaid if none, and `settled_at` is cleared. The receipt is kept and reads as reversed. Each reversal writes the audit entry `finance.payment.reverse`, `finance.expense.reverse` or `finance.revenue.reverse`. Retries with the same key return the original (200, `replayed: true`); different details are `409 idempotency_conflict`.

Response 201 for a payment:

```json
{"replayed": false, "payment": {"...": "payment object, validity reversed"},
 "obligation": {"obligation_id": 51, "fee": "1500.00", "paid": "0.00", "balance": "1500.00", "status": "Unpaid", "zero_fee": false},
 "actions": {"record_payment": {"status": "available", "can_sign": true}}}
```

For an expense or revenue entry the response is `{"replayed": false, "entry": {...}}`.

#### Reversal objects

A payment's `reversal`:

```json
{"reversal_id": 3, "reference": "RP-20261209-0A1B2C3D", "reversed_at": "2026-12-09T02:00:00+00:00",
 "reason": "Amount entered incorrectly", "amount": "300.00", "paid_before": "300.00", "paid_after": "0.00",
 "reversed_by": {"account_id": 5, "ctug_id": "2026900", "full_name": "Juan Santos"},
 "acting_role": {"role_id": 3, "role_name": "Treasurer"},
 "replacement": {"payment_id": 62, "reference": "FP-20261209-0B1B2C3D"}}
```

An expense or revenue entry's `validity` becomes `{"status": "reversed", "reversal": {...}}`, with the same fields except `paid_before` and `paid_after`, an `RE-` or `RR-` reference, and `replacement: {"entry_id", "reference"}`. `replacement` is `null` until a corrected entry is recorded.

#### Corrected entries

`POST payments/`, `POST expenses/` and `POST revenue/` accept an optional `corrects_reversal_id`. A corrected payment must be for the reversed payment's obligation; a corrected expense or revenue entry must be of the same kind and semester (`corrects_reversal_id: invalid`). A reversal has at most one replacement (`409 already_corrected`). Otherwise the ordinary recording rules apply, including open collection, the balance and a receipt number typed by the Treasurer. The new entry carries `corrects`:

```json
{"reversal_id": 3, "reversal_reference": "RP-20261209-0A1B2C3D", "original_payment_id": 61, "original_reference": "FP-20261208-0A1B2C3D"}
```

Ledger entries use `original_entry_id` in place of `original_payment_id`.

#### Totals and hints

Reversed entries stay in every list, marked. Settlement, `total_amount`, `valid_count`, daily collections and every Overview figure count valid entries only. With the switch on, `activity.reversals` is `{"status": "available", "basis": "reversed_at", "payments": {...}, "expenses": {...}, "other_revenue": {...}}`. Each kind is `{"status": "available", "amount", "count"}` by campus reversal date, or unavailable with its dependency when that kind's switch is off. The Transactions and ledger lists, and obligation detail `payment_history`, gain `correction`: `{"status": "available"}` or `{"status": "unavailable", "reason": "not_authorized" | "period_archived"}`. With the switch off the `correction` key is absent and `activity.reversals` stays `not_applicable`.

#### `GET monitoring/transactions/<semester_id>/?kind=&date_from=&date_to=&page=`

The SSG Advisor's read-only, redacted summaries. `kind` is required: `payments`, `expenses` or `revenue`, each only while its switch is on (`kind: required` or `kind: invalid`). Newest first, 25 a page. The response holds `semester`, `viewer` (`{"mode": "monitor"}`), `kind`, `kinds` (the kinds on), `filters`, `page`, `page_size`, `total`, `valid_count`, `total_amount` and `results`:

```json
{"kind": "payment", "reference": "FP-20261208-0A1B2C3D", "date": "2026-12-08", "amount": "300.00",
 "validity": "reversed", "reversal": {"reference": "RP-20261209-0A1B2C3D", "reversed_on": "2026-12-09"}}
```

Expense rows add `category_label`. No student identity, receipt number, description, source, reason, evidence or responsible account is returned.

### FIN-07 My organizational fee (Student)

Base path `/api/v1/finance/my-fees/`. With `WORKSPACE_FINANCE_STUDENT_FEES_ENABLED` and the FIN-03 switches on, the selected Student context reads only its own record. The routes are read only (`GET`, `HEAD`) and classified `historical`, so they do not wait for onboarding. Ownership comes from the signed-in account: another account's receipt is `404`, exactly like an unknown one.

#### `GET my-fees/`

Requires `finance.payments.self.read`. No query fields. Every own obligation, newest period first (at most 40), each with its payment history, oldest first:

```json
{"viewer": {"mode": "owner"},
 "results": [{"obligation_id": 51, "fee": "300.00", "paid": "200.00", "balance": "100.00", "status": "Partial", "zero_fee": false,
              "semester": {"...": "period"}, "course_code": "BSIT", "year_level": 1, "section": {"...": "section"},
              "currency": "PHP", "assessed_at": "…", "settled_at": null, "settled_without_payment": false,
              "payments": [{"payment_id": 61, "reference": "FP-20261208-0A1B2C3D", "sequence": 1, "amount": "300.00",
                            "balance_after": "0.00", "status_after": "Paid", "method": "Cash", "recorded_at": "…",
                            "receipt": {"receipt_id": 71, "receipt_number": "OR-0001", "signed": false},
                            "validity": "reversed",
                            "reversal": {"reference": "RP-20261209-0A1B2C3D", "reversed_at": "…"}, "corrects": null},
                           {"payment_id": 62, "reference": "FP-20261209-0B1B2C3D", "...": "…", "validity": "valid",
                            "reversal": null, "corrects": {"original_reference": "FP-20261208-0A1B2C3D"}}]}]}
```

`paid` counts valid payments only. The owner view leaves out the processing account, `balance_before`, the reversal reason, the reversing account and the amounts before and after a reversal.

#### `GET my-fees/receipts/<receipt_id>/` and `GET my-fees/receipts/<receipt_id>/signature/`

Require `finance.receipts.self.read`. The receipt object is the FIN-03 one, verified the same way. A reversed payment's receipt reports `{"status": "reversed", "reversal": {"reference", "reversed_at"}}`. The signature route serves the stored PNG with the FIN-03 headers; an unsigned receipt is `404`.

### FIN-08 Financial reports

With `WORKSPACE_FINANCE_REPORTS_ENABLED` and the FIN-03 to FIN-06 switches on. All routes are `GET`, read only and classified staff. Reports are generated on request and never stored. Report generation has its own limit of 30 a minute per account.

#### `GET reports/options/?semester_id=|school_year_id=`

Returns the report types allowed to the selected context (`types`: `type`, `title`), school years with their semesters (newest first, at most 20 years), expense categories, payment statuses, transaction kinds and `max_rows` (1500). With a period, it also returns that period's courses and class sections, for the course and section filters.

#### `GET reports/students/?q=`

Treasurer only. Searches by name or CTU-G ID: at least 2 and at most 60 characters. Returns at most 20 accounts that have a fee obligation (`results`: `account_id`, `ctug_id`, `full_name`).

#### `GET reports/<type>/`

`<type>` is `collection`, `expenses`, `revenue`, `transactions`, `summary` or `student_history`. An unknown type is `404`.

Every report takes `semester_id` or `school_year_id` (exactly one; Student payment history may omit both for all periods) and optional `date_from` and `date_to`. Each report accepts only its own other filters:

| Report | Other filters |
| --- | --- |
| `collection` | `course_id`, `section_id`, `status` (`paid`, `partial`, `unpaid`, `missing`) |
| `expenses` | `category` |
| `revenue`, `summary` | none |
| `transactions` | `kind` (`all` default, `payments`, `expenses`, `revenue`); `category` only with `expenses`; `course_id` and `section_id` only with `payments` |
| `student_history` | `student_id` (required; Treasurer only) |

Any other filter is `400` with `<field>: not_applicable`. A report of more than 1,500 records is `400` with `report: too_many_rows`: it is refused, never truncated.

Every report body has these parts:
* `report`: `type`, `title`, `currency` (PHP) and `redacted`.
* `viewer.mode`: `treasurer` or `monitor`.
* `scope`: `kind` (`semester`, `school_year` or `all_periods`), the semester, the school year and the semesters covered.
* `filters`: as applied, with labels.
* `basis`: the calculation rules as fixed text.
* `record_count`.
* `fingerprint`: a SHA-256 of the content, excluding the generation time. The client re-requests the report before a download or print and compares it.
* `generated`: `at`, `by` (`full_name`, `ctug_id`) and `role`.

The report data follows:

| Report | Data |
| --- | --- |
| `collection` | `position`, `activity.collections`, `groups` (per semester, course, year and section), `records` (per student; `null` for the Advisor), `integrity` |
| `expenses`, `revenue` | `activity.entries`, `activity.reversal_events`, `records`, and `categories` for expenses |
| `transactions` | `activity` per included kind (with `reversal_events`), `records` (a chronological journal of transactions and reversal events), and `net_cash_inflow` when `kind=all` |
| `summary` | `activity` (collections, other revenue, expenses, net cash inflow), `reversal_events`, `categories`, `position`, `periods` (per semester of the scope), `integrity` |
| `student_history` | `position`, `activity.payments`, `obligations` with every payment, its receipt number, processing account, validity, reversal and correction |

Calculation rules:
* A split is `{gross, gross_count, reversed, reversed_count, net, net_count}`, with `net = gross − reversed` exactly.
* `net_cash_inflow` is `{amount, basis: "collections_plus_revenue_minus_expenses", excludes: ["opening_balance"], is_cash_on_hand: false}`. The amount may be negative.
* Activity is dated by business date: payments by their recording time in campus days, expenses and revenue by their entry dates. An entry reversed at any time up to generation is excluded from valid totals. Reversal events are listed by their own date for information only.
* `position` (assessed fees, amount paid, outstanding, counts) is the current position at generation time. It follows the period, course, section and status filters, never the dates.
* `integrity` compares each obligation's amount paid with its valid payment ledger.

The SSG Advisor's rows carry only:
* reference, date, amount and validity;
* the reversal reference and date;
* the expense category.

They never include a student, receipt number, description, source, reason, account, evidence or signature. The collection report gives the Advisor groups only.


The body is `{"error": {"code", "message", ...}}`. Messages are fixed text; no stack traces or record details are returned.

| Status | `code` | Extra | When |
| --- | --- | --- | --- |
| 400 | `invalid_request` | `fields`, `codes`, `reason` | Invalid or unknown input. `codes` gives the reason, for example `collection_start_date: outside_period`, `amount: exceeds_balance` or `receipt_number: required`. `reason` repeats the first refusal as one `field_code` token, for example `evidence_active_content`. |
| 401 | `authentication_required` | | No Workspace session |
| 403 | `access_denied` | `reason`: `treasurer_context_required`, `advisor_context_required`, `student_context_required` or `access_denied` | Wrong context, missing permission, Deny, or ineligible account |
| 403 | `csrf_failed` | | POST without a valid CSRF token |
| 404 | `not_found` | | Unknown semester, obligation, receipt, payment or ledger entry, or an unsigned receipt's signature |
| 409 | `finance_conflict` | `reason`: `stale_version`, `no_change`, `period_closed`, `period_archived` or `state_changed` | Collection setting conflicts |
| 409 | `finance_conflict` | `reason`: `collection_not_open` (with `state`), `already_settled`, `balance_changed`, `receipt_number_taken`, `idempotency_conflict`, `period_archived` or `state_changed` | Payment conflicts (FIN-03). Nothing is recorded. |
| 409 | `finance_conflict` | `reason`: `period_not_open`, `period_archived`, `idempotency_conflict` or `state_changed` | Expense and revenue conflicts (FIN-04/05). Nothing is recorded. |
| 409 | `finance_conflict` | `reason`: `already_reversed`, `period_archived`, `idempotency_conflict` or `state_changed` | Reversal conflicts (FIN-06). Nothing is recorded. |
| 409 | `finance_conflict` | `reason`: `already_corrected` | A corrected entry names a reversal that already has a replacement (FIN-06) |
| 429 | `rate_limited` | | Rate limit reached |
| 503 | `finance_unavailable` | | Switch off, services inactive, permissions not provisioned, receipt or signature evidence failed verification, or a database error |
