# Authentication API Inventory — Draft

**Status:** Inventory transcribed from prior implementation work; verify against actual `backend/apps/accounts/urls.py`, view code, and tests before treating as a formal API contract. Endpoint request/response schemas are not fully specified here.

| Method | Path | Purpose | Security/contract notes |
| --- | --- | --- | --- |
| GET | `/api/v1/auth/csrf/` | CSRF initialization for browser client | Session/cookie configuration must match frontend origin |
| POST | `/api/v1/auth/register/` | Public Student/Instructor registration request | Server-side validation; no self-assigned active role |
| POST | `/api/v1/auth/login/` | Workspace session login | Reject pending/inactive or no eligible role; CSRF protected |
| GET | `/api/v1/auth/session/` | Current server-validated session/role state | Do not trust browser local role values |
| POST | `/api/v1/auth/logout/` | Terminate current session | CSRF protected; server confirmation required |

## Follow-up documentation

- Add exact serializers, HTTP response examples, error codes, and validation schemas from source-controlled code.
- Record session cookie attributes, CSRF policy, origin configuration, rate limiting, and role permission checks from the actual settings and views.
- **23 November 2026:** implemented WF-02 Account Management routes, exact payloads, authentication, permissions and errors are documented in [the existing Account Management contract](AR-6C-registration-review-api-contract-proposal.md#0-verified-wf-02-implementation--23-november-2026). Normal routes mount only applicant and directory/status/history reads behind default-off read gates; approval/rejection/status mutations remain isolated and protected. Earlier AR-6C pending statements in this inventory are historical.
- **8 December 2026:** WF-07 FIN-01 and FIN-02 financial operations routes, access rules, payloads and errors are documented in [the WF-07 Financial Operations API](WF07_FINANCIAL_OPERATIONS_API.md). Both switches are default-off.
- **8 December 2026 (FIN-03, implementation complete, verification pending):** The same document covers `POST payments/`, `GET transactions/<semester_id>/`, `GET receipts/<receipt_id>/` and `GET receipts/<receipt_id>/signature/` under `/api/v1/finance/operations/`. All four are staff routes behind the default-off `WORKSPACE_FINANCE_PAYMENTS_ENABLED`. Recording requires a selected Treasurer context with `finance.payments.record` and `finance.receipts.issue`; reads require `finance.payments.read`.
- **8 December 2026 (FIN-04 and FIN-05, implementation complete, verification pending):** The same document covers `POST expenses/`, `GET expenses/semester/<semester_id>/`, `GET expenses/<entry_id>/`, `POST revenue/`, `GET revenue/semester/<semester_id>/`, `GET revenue/<entry_id>/` and `GET evidence/<evidence_id>/`. All are staff routes behind the default-off `WORKSPACE_FINANCE_EXPENSES_ENABLED` and `WORKSPACE_FINANCE_REVENUE_ENABLED`. Recording requires a Treasurer context with `finance.expenses.record` (evidence also `finance.expense_images.attach`) or `finance.funds.record`; reads and evidence require `finance.ledger.read`.
- **9 December 2026 (FIN-06, implementation complete, verification pending):** The same document covers `POST payments/<payment_id>/reversal/`, `POST expenses/<entry_id>/reversal/`, `POST revenue/<entry_id>/reversal/` and `GET monitoring/transactions/<semester_id>/`, and the optional `corrects_reversal_id` on the three recording routes. All are staff routes behind the default-off `WORKSPACE_FINANCE_CORRECTIONS_ENABLED`; each reversal route also needs its ledger's switch. A reversal requires a Treasurer context with that kind's recording code (`finance.payments.record`, `finance.expenses.record` or `finance.funds.record`); the redacted summaries require an SSG Advisor context with `finance.monitoring.transactions.read`.
- **9 December 2026 (FIN-07, implementation complete, verification pending):** The same document covers `GET /api/v1/finance/my-fees/`, `GET my-fees/receipts/<receipt_id>/` and `GET my-fees/receipts/<receipt_id>/signature/`. They are the Student's own read-only routes, classified `historical`, behind the default-off `WORKSPACE_FINANCE_STUDENT_FEES_ENABLED` and the FIN-03 switches. The record requires a selected Student context with `finance.payments.self.read`; receipts require `finance.receipts.self.read`. Another account's receipt answers 404.
- **10 December 2026 (CL-03 to CL-08):** The WF-06 Clearance routes are documented in [the WF-06 Clearance API](WF06_CLEARANCE_API.md). The Student's own clearance and document routes are under `my-clearance/`; signatory queues and decisions are under `reviews/`; read-only School Admin monitoring is under `monitoring/`; CL-04 signing consent is under `/api/v1/signatures/consents/`. Every switch is default-off.
- **10 December 2026 (INT-02, implementation complete):** One read-only Student route, `clearance/my-clearance/<id>/completions/<sequence>/document/`, classified `historical` behind the default-off `WORKSPACE_CLEARANCE_STUDENT_ENABLED`. It returns a recorded completion's document data with its validity; another Student's clearance answers 404. See [the WF-06 Clearance API](WF06_CLEARANCE_API.md).
- **10 December 2026 (file routes, correction):** Five routes return private files:
  - `finance/operations/receipts/<id>/signature/`;
  - `finance/my-fees/receipts/<id>/signature/`;
  - `finance/operations/evidence/<id>/`;
  - `signatures/me/<id>/image/`;
  - `clearance/my-clearance/<id>/document/signatures/<signoff_id>/`.

  These routes now ignore the request's `Accept` header (`FileResponseNegotiation` in `apps/accounts/session_auth.py`). Success returns the file and errors return the usual JSON body. Before this correction, the browser's `Accept: image/png`, `image/jpeg` or `application/pdf` was refused with `406 not_acceptable`, so signature images and evidence files did not load in the browser. Authorization, headers and bodies are unchanged.
