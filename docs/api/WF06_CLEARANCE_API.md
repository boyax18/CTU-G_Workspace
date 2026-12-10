# WF-06 Clearance API — CL-03 to CL-08, INT-02

**Status:** Implemented and verified in isolation in the [consolidated Phase 3 regression](../testing/TEST_RESULTS.md#wf-06-phase-3-consolidated-regression-10-december-2026) (10 December 2026). It is uncommitted in the `ronald` worktree. Every switch is off by default, and nothing is enabled in a local, LAN or production environment.

**Sources:**
- `backend/apps/clearance/clearance_api.py`, `student.py`, `automatic.py`, `reviews.py`, `monitoring.py`, `access.py` and `urls.py`;
- `backend/apps/signatures/api.py` and `consent.py` (CL-04 signing consent).

**Tests:** `apps.clearance.test_phase3_clearance`, `apps.clearance.test_phase3_migrations`, `apps.clearance.test_int02_reconciliation`, `apps.clearance.test_int02_migrations`.

**INT-02 (10 December 2026, implementation complete; consolidated verification in INT-04).** A payment reversal that leaves the fee unpaid reconciles the clearance in the reversal's own transaction (`apps/clearance/reconciliation.py`, `clearance.0008`). The Treasurer approval is withdrawn and the requirement reopens. If the clearance was Cleared, the final approval and the approved final request are also withdrawn, the clearance returns to Uncleared, and its completion is marked invalid. Student, subject and departmental approvals are kept. Nothing is deleted: withdrawn approvals stay as history, and the completion keeps its document record. Recovery follows the normal rules: the Treasurer line follows the corrected settlement, and a new final request awaits an explicit Chairperson approval. The fields and route added for this are marked *INT-02* below.

CL-01 signatory configuration (`signatory-configuration/…`) is outside this document; see the [Implementation Plan](../wf-6,wf-7_clearance&finance/CTU-G_Workspace_WF-06_WF-07_Implementation_Plan.md) §7.

## Conventions

| Item | Behaviour |
| --- | --- |
| Base path | `/api/v1/clearance/`. Signing consent is under `/api/v1/signatures/consents/`. |
| Switches | See the switch table below. A closed switch returns 503 `clearance_unavailable` without detail. |
| Session | Workspace session cookie. POST requires `X-CSRFToken` from `GET /api/v1/auth/csrf/`. The client never retries a POST automatically. |
| Inputs | Unknown or repeated query fields return 400. JSON bodies reject duplicate keys and unknown fields. Path identifiers are positive 32-bit integers. The server takes the Student, signatory, role, status, settlement and time from its own records, never from the request. |
| Caching and throttling | Responses are `no-store`. Per account: 180 reads and 40 writes a minute. |
| File route | `…/document/signatures/<signoff_id>/` ignores the request's `Accept` header. A browser request with `Accept: image/png` receives the PNG; an error receives the JSON body below. |
| Authority | Every request re-authorizes. Session `clearance` hints only drive navigation. |

**Switches**

| Switch | Opens | Requires |
| --- | --- | --- |
| `WORKSPACE_CLEARANCE_STUDENT_ENABLED` | `my-clearance/…` | — |
| `WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED` | Automatic signing (CL-04) and the consent routes | `WORKSPACE_SIGNATURES_ENABLED` |
| `WORKSPACE_CLEARANCE_REVIEWS_ENABLED` | Queues and request details | — |
| `WORKSPACE_CLEARANCE_DECISIONS_ENABLED` | Decisions and batch approval | The reviews switch |
| `WORKSPACE_CLEARANCE_MONITORING_ENABLED` | `monitoring/…` | — |

## Access

When role context is enforced, the selected context must hold the codes listed. An account-specific Deny of any required code wins. Departmental positions count only through the CL-01 appointment of the semester.

| Endpoint | Selected context and exact permissions |
| --- | --- |
| My clearance, document, signature images, recovery | Student with `clearance.requests.self.read`; own records only (another Student's is 404) |
| Request clearance | Student with `clearance.requests.self.read` and `clearance.requests.self.submit` |
| Signing consent | The owner, with `clearance.signatures.self.manage` and the purpose's code:<br>• Student: `clearance.requests.self.submit`<br>• Treasurer: `clearance.organization_requests.sign`<br>The Student role holds `clearance.signatures.self.manage` by default: an owner-approved canonical binding (10 December 2026), with the pinned v2.7 catalogue unchanged. |
| Queues, request details | `clearance.requests.assigned.read`; only requests assigned to the account |
| Decisions, batch approval | `clearance.requests.assigned.read` plus the requirement's decision code:<br>• Subject Instructor: `clearance.subject_requests.sign`<br>• Computer Lab In-charge, Organization Adviser, Class Adviser, Department Chairperson: `clearance.organization_requests.sign` |
| Monitoring | `clearance.progress.read` (canonical v2.7 Admin). Read only: no signing or decision authority, and no signature images. |

## Endpoints

### `GET my-clearance/?clearance_id=` (CL-03)

Available after the Student's Enrollment Verification for the period is finalized, settled or not.

The response contains:

- `periods`: the Student's clearances, each with `clearance_id`, `status` and `semester`;
- `active_semester` and `active_finalized`;
- `clearance`: the selected or current one, with these fields:

| Field | Content |
| --- | --- |
| `status`, `cleared_at` | Uncleared or Cleared, and when |
| `semester` | Its period |
| `student` | `name`, `ctug_id`, `course_year_section`. For a Cleared clearance these come from the snapshot captured at completion (see the document). |
| `record` | `null` while Uncleared; for a Cleared clearance, `source` (`completion`, or `upgrade` for a clearance completed before `clearance.0007`) and `captured_at` |
| `settlement` | Organizational fee settlement; reversed payments never count |
| `progress` | Signed and total counts |
| `requirements` | Each with its display state: Locked, Available, Pending, Rejected (with remarks) or Signed |
| `outstanding` | Unsigned requirements |
| `history` | Superseded and legacy rows |
| `request` | `allowed` and the requestable `requirement_ids` |
| `automatic` | Student and Treasurer lines: signed, consent, signature present, Treasurer reason and settlement rule |
| `document` | `downloadable` is true only when Cleared |
| `correction` | *INT-02.* `required`, `since`, `reversal_reference`: `required` is true when a payment reversal withdrew this clearance's completion and it is not complete again |
| `completions` | *INT-02.* Every completion, newest first: `sequence`, `cleared_at`, `valid`, `invalidated_at`, `source`. At most one is valid, and only while Cleared. |

### `POST my-clearance/<clearance_id>/request/` (CL-05)

Body `{}` or `{"requirement_ids": [..]}`.

- Without ids, one request is made per Available manual requirement: Subject Instructors, Computer Lab In-charge, Organization Adviser and Class Adviser.
- With ids, only Rejected requirements can be resubmitted.

The Student and Treasurer lines are automatic and the Chairperson is excluded. The response is `201` with `submitted` and the refreshed `clearance`.

Conflicts:

| `reason` | Cause |
| --- | --- |
| `nothing_to_request`, `not_requestable` | Nothing can be requested, or an id is not requestable |
| `already_cleared` | The clearance is complete |
| `period_archived` | The period is archived |
| `state_changed` | The clearance changed meanwhile |

Duplicate, cross-Student and cross-period requests are refused.

### `POST my-clearance/<clearance_id>/recover/` (CL-04)

Body `{}`. Retries the Student's own due automatic signatures and the automatic final request. Returns `outcome` and the refreshed `clearance`.

The call is idempotent: a second call changes nothing. It never signs with another account's signature.

### `GET my-clearance/<clearance_id>/document/` (CL-03)

The data of the DEPARTMENTAL CLEARANCE form, rendered as two identical copies from this one response:

- `title`, `campus`, `term`, `academic_year`;
- `student`: `name`, `course_year_section`, `id_number`;
- `subjects`: code, title, instructor and the signature line;
- `minimum_rows` (9);
- `left` and `right` signatory blocks;
- `downloadable`: the PDF and print are allowed only when Cleared;
- `record`: as in My clearance (`null` while Uncleared);
- `validity` (*INT-02*): `valid`, `completion` (the completion's sequence, or `null`) and `invalidated_at`. `downloadable` always equals `valid`.

Every signed line carries its `signoff_id`; an unsigned line has the printed name only.

**Historical integrity (`clearance.0007`).** The final approval that completes a clearance also captures, in the same transaction, the Student's printed name and CTU-G ID, the course, year and section line, and the printed name of any line whose approval stores no signer name (approvals made before `clearance.0006`). A Cleared document always renders from that snapshot, the approvals' stored signer names and their bound signature versions. Later changes to the Student's profile or CTU-G ID, a course code, signatory names, appointments, the class adviser or any signature never change it. Subject codes and titles, and a referenced section's identity, are locked by Academic Configuration. An Uncleared document shows the current records. Both copies, the downloaded PDF and the print are rendered from this one response.

### `GET my-clearance/<clearance_id>/completions/<sequence>/document/` (INT-02)

The same body as the document route, rendered from one recorded completion: its captured Student identity and the approvals current when it completed, with their bound signature versions. An invalidated completion answers `validity.valid` false and `downloadable` false. The frontend shows it with a NOT VALID mark and offers no PDF or print. The current valid completion answers as the document route does. Read-only, the Student's own clearance only, classified historical. An unknown sequence, or another Student's clearance, is `404`.

### `GET my-clearance/<clearance_id>/document/signatures/<signoff_id>/` (CL-03)

The exact signature version bound to one approval on the Student's own clearance, as `image/png`. The headers are:

- `Content-Disposition: inline`, `nosniff`;
- `Content-Security-Policy: default-src 'none'; sandbox`;
- `Cross-Origin-Resource-Policy: same-origin`, `no-store`;
- an ETag of the image's SHA-256.

An unknown approval, or one from another clearance, is `404`. There is no public file URL. *INT-02:* an approval withdrawn by a reversal is served only while a recorded completion of this clearance lists it.

### `GET reviews/periods/` and `GET reviews/<queue>/?semester_id=&status=&q=&filter=&page=` (CL-06)

The queue is `subject`, `departmental` or `advisory`. The status is `pending`, `signed` or `rejected` (history). Pages hold 25 rows. Each row gives the Student, section, requirement, subject when relevant, request time and decision.

### `GET reviews/requests/<request_id>/` (CL-06)

The details of one assigned request, with `can_decide` hints by requirement kind.

### `POST reviews/requests/<request_id>/decision/` (CL-06/07)

Body `{"decision": "approve" | "reject", "confirmed": true, "remarks": "…"}`.

- A rejection requires remarks (up to 500 characters); an approval refuses them.
- Approval needs the signatory's saved signature (`signature_required`) and is revalidated at decision time.
- The Department Chairperson's final request is created automatically once every other requirement is Signed. Its approval is atomic: it records the approval, marks the clearance Cleared and enables the document.

There is no School Admin approval. Legacy School Admin evidence is kept, but it grants no authority.

**Class Adviser reassignment (business rule 19).** When the School Admin changes a class section's adviser in Academic Configuration (the section update `POST` with `adviser_account_id`), or a framework superuser changes it in the Django administration, the section's unfinished Class Adviser requirements move to the replacement in the same transaction. Unfinished means Pending with no approval, in an Uncleared clearance. A Closed semester's requirements move; an Archived semester's never do. A Pending request stays the same attempt and now waits for the replacement. The previous adviser no longer sees it, and their decision returns `404`. Clearing the adviser leaves the requirements unassigned until the next adviser is set. A requirement whose replacement is that clearance's own Student stays unassigned. Completed approvals, signer names, signature versions and decided requests are never changed. Each change that moves work records `clearance_class_adviser_changes` (previous adviser, replacement, actor, role context, time) and one `clearance_requirement_assignment_changes` row per requirement, naming the request carried over. Departmental transfers now record the carried-over request in the same way. There is no new endpoint.

Conflicts:

| `reason` | Cause |
| --- | --- |
| `already_decided` | The request was decided meanwhile |
| `not_signatory`, `assignment_changed` | The account is not, or no longer, the assigned signatory |
| `signature_required` | The signatory has no saved signature |
| `prerequisites_incomplete` | Final approval before every other requirement is Signed |
| `signatory_unresolved`, `signatory_conflict` | No assigned signatory, or a Student signing their own requirement |
| `period_archived`, `state_changed` | The period is archived, or the clearance changed |

### `POST reviews/batch-approve/` (CL-06)

Body `{"request_ids": [1–40 ids], "confirmed": true}`. Approves only the explicitly selected requests, each in its own transaction and revalidated at decision time.

The response is `{"approved": n, "results": [...]}` with one result per id:

- `{"request_id", "outcome": "approved", "cleared"}`;
- or `{"request_id", "outcome": "refused", "reason"}`, where the reason is a conflict reason such as `already_decided`, `not_found` or `not_authorized`.

A refused item does not undo the others.

### `GET monitoring/options/`, `GET monitoring/?semester_id=&school_year_id=&course_id=&section_id=&status=&q=&page=` and `GET monitoring/<clearance_id>/` (CL-08)

- **Options:** periods, courses and sections.
- **List:** `semester_id` is required; the response gives counts and rows.
- **Detail:** requirements, decisions and the final approval, without signature images or actions.
- *INT-02:* `status=correction` lists Uncleared clearances whose completion a reversal withdrew. Each row carries `correction_required`, and the summary counts `correction_required`. The detail adds `correction`, `completions` and `reconciliations`. Each reconciliation gives `recorded_at`, `previous_status`, `reversal_reference`, `treasurer_approval_withdrawn`, `final_approval_withdrawn`, `completion_invalidated` and `later_enrollments` (a count). Reversal reasons, accounts and receipt numbers are not shown.

Closed periods stay readable and actionable for signatories. Archived periods are protected.

### Signing consent (CL-04), under `/api/v1/signatures/consents/`

The purposes are `clearance_student_signature` (Student signature on my semester clearance) and `clearance_treasurer_signature` (Organization Treasurer signature on settled clearances). Consent is separate from receipt signing, and uploading a signature is not consent. The statement version is `cl04-v1`.

**`GET consents/`** returns each purpose with:

- its statement and the statement's SHA-256;
- whether this account may grant it;
- the active consent and its history (10 entries).

**`POST consents/grant/`**

- Body: `{"purpose", "statement_version", "confirmed": true}`.
- Returns `201` with the `consent` and the automatic `recovery` it triggered.
- The Student line is signed at once when it is due.

**`POST consents/revoke/`**

- Body: `{"purpose", "expected_consent_id"}`.
- Revocation is prospective: existing approvals stay.

**Who signs the Treasurer line**

| Settlement | Signer |
| --- | --- |
| Outstanding balance | Nobody |
| One valid full payment | The Treasurer who processed it |
| Several valid payments, or an approved zero fee | The Default Organization Treasurer of the period |

- Reversed payments are excluded, and another Treasurer is never substituted.
- If signing fails, the payment is still recorded; recovery retries later.

## Errors

The body is `{"error": {"code", "message", ...}}`. Messages are fixed text.

| Status | `code` | Extra | When |
| --- | --- | --- | --- |
| 400 | `invalid_request` | `fields`, `reason` | Invalid or unknown input, for example `remarks_required` or `request_ids_invalid` |
| 401 | `authentication_required` | | No Workspace session |
| 403 | `access_denied` | `reason`: `student_context_required`, `role_context_required` or `access_denied` | Wrong context, missing permission, Deny or ineligible account |
| 403 | `csrf_failed` | | POST without a valid CSRF token |
| 404 | `not_found` | | Unknown record, or another account's |
| 409 | `clearance_conflict` | `reason` (see the endpoints) | Nothing is recorded |
| 429 | `rate_limited` | | Rate limit reached |
| 503 | `clearance_unavailable` | | Switch off, or a database error |
