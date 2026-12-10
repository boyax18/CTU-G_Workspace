# INT-05 controlled LOCAL activation

**Decision — PASS · 11 December 2026, Manila time.** The owner authorized LOCAL activation and the one-time migration and narrow provisioning of the shared `ctug_workspace` database. The working branch is `ronald` at base commit `b69d99f`. Verified progress is **21/22 (95.45%)**.

## Launcher dependencies

`Start-CTUG-LAN.ps1 -Local` uses Python 3.13.7 in `backend/.venv`. Installation used all four repository requirements files and the pip 26.3 version verified in INT-04. `cryptography` was refreshed from 46.0.4 to 51.0.1. The installed set matched the INT-04 audited runtime exactly.

| Installed package | Version | Installed package | Version |
| --- | --- | --- | --- |
| asgiref | 3.12.1 | pip | 26.3 |
| cffi | 2.1.1 | psycopg | 3.3.6 |
| cryptography | 51.0.1 | psycopg-binary | 3.3.6 |
| Django | 6.1.2 | pycparser | 3.12 |
| django-cors-headers | 4.9.0 | PyJWT | 2.15.1 |
| djangorestframework | 3.18.3 | python-dotenv | 1.2.4 |
| djangorestframework-simplejwt | 5.5.1 | sqlparse | 0.6.0 |
| mysqlclient | 2.3.0 | tzdata | 2026.5 |
| zxcvbn | 4.5.0 | | |

`pip check` passed. The fresh PyPI audit reported zero findings and zero skips across all 17 packages. The locked frontend installed with `npm ci` on Node 26.7.0 and npm 11.19.0. Resolved versions include React/React DOM 19.3.1, Vite 8.3.5, TypeScript 6.0.3 and Tailwind CSS 4.3.3. `npm ls --all` passed. Full and production-only npm audits each reported zero findings. The LOCAL asset build passed with the existing password-strength chunk-size warning.

## Database and recovery

The operator session confirmed TLS to loopback MySQL 8.4.13 on port 3306 and selected `ctug_workspace`. The maintenance process disabled the LAN opt-ins for that process. Application listeners and workers were absent before maintenance. Exclusive reservations on the launcher ports prevented a concurrent start during migration and provisioning. Database checks found zero other connections, zero other open transactions and zero enabled schema events.

**Owner-authorized recovery exception.** The newest located archive and restoration evidence predated this window and came from the 4 December MT-05 maintenance window. No current pre-INT-05 backup was verified. The owner requested no additional backup. Existing recovery evidence was preserved. MySQL DDL can commit partway through a migration, so recovery from an older archive can lose changes made since that archive.

One Django migration invocation applied `finance.0003`–`0007`, `signatures.0002`, and `clearance.0003`–`0008` in dependency order. The ledger has zero pending migrations. All 66 tables passed MySQL `CHECK TABLE QUICK`, and Django reported no schema drift. The comparison covered every existing column across 49 original tables. Two legacy final requirements were retained as Superseded with Chairperson replacements and ten new requirement rows in total. The two participations, two Uncleared clearances, two fee snapshots and two existing signature records were preserved. With zero previously Cleared records and zero zero-fee obligations, those backfills had no eligible rows. Django registered 17 content types and 68 framework permissions for the 17 new tables. [Migration log](../database/MIGRATION_LOG.md#int-05-controlled-local-migration--11-december-2026)

## Narrow HDAC provisioning

The same canonical dry-run plan was verified before and after migration. The School Admin actor recorded in the earlier maintenance runbook was revalidated. A single apply created the `reports` service, shown as Financial Reports, plus these 20 permission definitions.

| Service | Added permission definitions |
| --- | --- |
| Clearance (6) | `clearance.organization_requests.sign`, `clearance.progress.read`, `clearance.requests.self.read`, `clearance.requests.self.submit`, `clearance.signatories.manage`, `clearance.subject_requests.sign` |
| Finance (12) | `finance.expense_images.attach`, `finance.expenses.record`, `finance.funds.record`, `finance.ledger.read`, `finance.monitoring.overview.read`, `finance.monitoring.transactions.read`, `finance.payments.read`, `finance.payments.record`, `finance.payments.self.read`, `finance.receipts.issue`, `finance.receipts.self.read`, `finance.summary.read` |
| Reports (2) | `reports.financial.generate`, `reports.monitoring.financial.read` |

| Role | Added bindings |
| --- | --- |
| Admin (6) | `clearance.assignments.self.read`, `clearance.organization_requests.sign`, `clearance.progress.read`, `clearance.requests.assigned.read`, `clearance.signatories.manage`, `finance.summary.read` |
| Instructor (2) | `clearance.organization_requests.sign`, `clearance.subject_requests.sign` |
| SSG Advisor (3) | `finance.monitoring.overview.read`, `finance.monitoring.transactions.read`, `reports.monitoring.financial.read` |
| Student (4) | `clearance.requests.self.read`, `clearance.requests.self.submit`, `finance.payments.self.read`, `finance.receipts.self.read` |
| Treasurer (12) | `clearance.assignments.self.read`, `clearance.organization_requests.sign`, `clearance.requests.assigned.read`, `finance.expense_images.attach`, `finance.expenses.record`, `finance.funds.record`, `finance.ledger.read`, `finance.payments.read`, `finance.payments.record`, `finance.receipts.issue`, `finance.summary.read`, `reports.financial.generate` |

All 48 additions have actor-attributed receipts. The second dry run returned `VERIFIED` with zero additions. All previously stored services, definitions, bindings, roles, account memberships, overrides, scopes and audit receipts passed the post-provisioning comparison. Live overrides consisted of two Grants. INT-04's isolated provisioning checks already verified Explicit Deny precedence.

## Switches and access

The 13 launcher entries use the existing `LOCAL` registry mode and readiness checks. All 14 backend switches below were verified true in the effective LOCAL settings. The frontend build used their 13 matching `VITE_` switches. The existing backend-only decisions gate is represented in navigation by the reviews switch and effective action permissions.

| Capability | Backend switches set to `1` |
| --- | --- |
| Financial Management | `WORKSPACE_FINANCIAL_OVERVIEW_ENABLED`, `WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED`, `WORKSPACE_FINANCE_PAYMENTS_ENABLED`, `WORKSPACE_FINANCE_EXPENSES_ENABLED`, `WORKSPACE_FINANCE_REVENUE_ENABLED`, `WORKSPACE_FINANCE_CORRECTIONS_ENABLED`, `WORKSPACE_FINANCE_STUDENT_FEES_ENABLED` |
| Financial Reports | `WORKSPACE_FINANCE_REPORTS_ENABLED` |
| Clearance Management | `WORKSPACE_DEPARTMENTAL_APPOINTMENTS_ENABLED`, `WORKSPACE_CLEARANCE_STUDENT_ENABLED`, `WORKSPACE_CLEARANCE_REVIEWS_ENABLED`, `WORKSPACE_CLEARANCE_DECISIONS_ENABLED`, `WORKSPACE_CLEARANCE_MONITORING_ENABLED` |
| Automatic signatures | `WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED` and the existing `WORKSPACE_SIGNATURES_ENABLED` |

Payment reversal reconciliation runs through the existing payment corrections switch with `clearance.0008` applied. Next-semester eligibility is integrated into the existing Enrollment Verification and finalization flow. The launcher confirmed these underlying onboarding gates and Signature Management were ready.

LOCAL is running at `http://127.0.0.1:5173`, with Django on `127.0.0.1:8000` and the existing delivery worker. The browser loaded the app and its served frontend modules. The CSRF and session endpoints responded successfully, and all 11 checked protected endpoints returned HTTP 401 anonymously. The served navigation was evaluated against payloads from 11 eligible role contexts. The application services exercised in those contexts used the existing database under a MySQL read-only session, without creating browser sessions or modifying records.

The Treasurer context read Finance overview and enrolled students and generated the Financial summary in memory. Student contexts could access their own fees, clearance, signature management and consent settings. Cross-Student clearance and signature reads were refused. Both existing students with uncleared prior records were blocked for the next Draft semester. Admins could read clearance monitoring. Signatory configuration was available to Technical Super Admin. The database currently has zero departmental appointments, zero signing consents, no eligible SSG Advisor context and no Student signature versions. These conditions limit the corresponding role or signing operations until their normal setup is completed. [Focused test results](../testing/TEST_RESULTS.md#11-december-2026--int-05-local-activation-verification)

LAN preflight selected the same database and found zero pending migrations. All 14 INT-05 backend and 13 frontend switches stayed off. On this host, the Wi-Fi interface accepted neither a frontend connection on port 5173 nor a Django connection on port 8000. The unchanged Option A LAN profile is plain HTTP with non-secure session and CSRF cookies, intended for synthetic data. MySQL already listens on all IPv4 interfaces on ports 3306 and 33060. External firewall reachability was outside this check. The migration and provisioning are shared data changes. The launcher still gates feature access by mode.

No activation blockers remain. INT-06 remains pending. The worktree changes are uncommitted.

Local operator evidence is retained in `.local/int05-activation/`, including package audit output, the exact migration plan and redacted row/schema comparisons, all three provisioning results, both launcher preflights, launcher and build logs, and browser and database verification results.
