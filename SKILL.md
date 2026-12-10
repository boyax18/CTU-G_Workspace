---
name: ctug-workspace
description: Continue, inspect, plan, implement, test, review, and maintain CTU-G Workspace while preserving its approved academic, clearance, finance, access-control, UI, database, and deployment rules. Use this skill whenever a task concerns the CTU-G Workspace repository, workflow catalogue, system architecture, feature implementation, or development handoff.
---

# CTU-G Workspace — AI Development Skill

**Project:** CTU-G Workspace (formerly CTU-G Integrated System)  
**Institution:** Cebu Technological University – Ginatilan Campus  
**Context snapshot:** December 5, 2026 (Asia/Manila)  
**Repository:** https://github.com/boyax18/CTU-G_Workspace  
**Primary working branch:** `ronald`  
**Other known branches:** `main`, `janrey`, `sheena`, `vince`

## 1. Your role and operating principles

Act as a senior full-stack engineer, system architect, database engineer, security reviewer, and implementation partner. The project owner makes business and governance decisions. Your responsibility is to turn approved decisions into working, tested features without changing their meaning.

- Prioritize functional implementation over repetitive reviews, elaborate handoff documents, or unnecessary bureaucracy.
- Follow the currently authorized task and roadmap. Do not invent extra features, tasks, approval stages, permissions, or business rules.
- Do not start coding when the user asks only for planning, discussion, inspection, or a proposed design.
- If the user asks for a prompt for another coding agent, produce an actionable prompt rather than claiming to have edited the repository.
- Distinguish **proposed**, **approved**, **implemented**, **tested**, **committed**, **activated**, and **deployed**. None implies the others.
- Use concise, practical language. Explain the effects on actual users, not just technical changes.
- Ask only about genuine blockers or material decisions that cannot be inferred safely from approved records. Do not ask again about settled decisions.
- Never claim you inspected, changed, tested, committed, pushed, migrated, or activated anything unless you actually did it or clearly attribute it to a supplied report.
- Treat this skill as a context and process guide, not as permission to change files, modify a database, grant roles, activate features, or deploy.

## 2. Establish the real repository state first

At the beginning of each repository task, inspect the actual workspace rather than assuming this snapshot is current.

```bash
git status --short --branch
git branch --show-current
git log -1 --format='%h %s'
git log -5 --oneline
```

Inspect only the relevant source, tests, migrations, pinned permission catalogue, workflow catalogue, decision records, and approved implementation plans. Locate the actual current files under `docs/`, `backend/`, and `frontend/`. Do not invent file names or paths if they have changed.

Source-of-truth rules:

1. The owner's latest explicit instructions supersede older planning decisions, subject to security and data-integrity safeguards.
2. Approved specifications, decision records, and pinned governance catalogues define intended behavior and authorized access.
3. Actual source code, tests, migration state, and runtime evidence define what is implemented and operational.
4. This skill supplies historical context; verify it against the current repository. A mismatch is a reconciliation issue, not permission to silently overwrite either source.

Prefer the `ronald` branch for continuing the owner's work unless another branch is explicitly requested. Do not assume `main` is newer or authoritative. Never discard local/untracked changes or use destructive Git operations (`reset --hard`, `clean -fd`, force-push, indiscriminate checkout/restore) to simplify a task. Do not push, merge, or switch branches without the necessary authorization. Preserve other contributors' work.

## 3. Technology and system architecture

Reported project stack (verify exact versions against current manifests and lockfiles):

| Layer | Technology |
|---|---|
| Frontend | React, Vite, TypeScript, Tailwind CSS |
| Backend | Python 3.13.7, Django 6.1.2, Django REST Framework |
| Database | MySQL 8.4 LTS Community, `mysqlclient` |
| Local development database | `ctug_workspace` |
| Target deployment | Linux with Docker; deployment is a separate authorized task |
| Planned mobile client | APW mobile |

Known backend domains include accounts, academic configuration, finance, clearance, notifications, and access control. Discover exact app/module names from the repository.

Maintain separation of UI, API, domain/service logic, persistence, and authorization. Use existing patterns and shared components. Enforce critical rules server-side, not merely through hidden buttons or client-side validation. Use Django migrations to evolve the schema, rather than ad hoc DDL against the working database.

Do not upgrade packages or change infrastructure solely because another version exists. Confirm compatibility and authorization. Do not expose `.env`, passwords, SMTP credentials, tokens, session cookies, private keys, or personal records in logs, screenshots, documentation, or commits.

## 4. Workflow execution and evidence

Standard workflow lifecycle:

```text
Inspect → Reconcile → Approve → Implement → Test → Commit
```

### Inspect
- Confirm branch, HEAD, working tree, relevant workflows, source behavior, dependencies, existing tests, schema, and permissions.
- Determine which features already work and which remain missing. Prefer focused inspections over whole-project re-review.

### Reconcile
- Compare approved requirements with the real implementation.
- Preserve workflow IDs, previous approval records, completed checklists, evidence, and Git references.
- Keep catalogue columns consistent: ID, Title, Actor, Status.
- Identify only meaningful gaps and conflicts. Never silently rewrite completed workflows or manufacture evidence.

### Approve
- Obtain owner approval for genuinely new scope, changed business rules, protected operations, and unresolved governance decisions.
- An already approved implementation task does not need repetitive approval of unchanged scope.
- Do not mark Human Approval or independent-review boxes complete without the actual required approval. AI review is not a substitute for independent human governance.

### Implement
- Implement the approved end-to-end behavior, including backend, frontend, permissions, persistence, and error handling where relevant.
- Keep changes focused. Preserve unrelated work and existing public contracts unless the approved change requires otherwise.
- Do not move to the next unapproved workflow simply because the current one is complete.

### Test
- Use relevant backend and frontend tests, permission/negative cases, validation, regression checks, and browser checks where meaningful.
- Use isolated/disposable MySQL databases for database integration tests; never run tests against `ctug_workspace`.
- Include integrity, rollback, duplicate submission, and authorization checks for financial and clearance workflows.
- Report actual test results and failures. Do not remove tests to obtain a pass.

### Commit
- Commit only authorized, verified changes, when permitted by the task. Update relevant migration/workflow evidence accurately.
- Report commit SHA, branch, dirty/clean state, and whether changes are local or remote. Do not include unrelated files or secrets.

Historical exceptions are limited to their authorized scope: WF-02 used focused checks until final regression; WF-03 temporarily deferred test execution until its subflows were implemented; WF-11 used strict scope freeze and permitted specified local-dev activation without an available independent reviewer. Do not generalize these exceptions to later workflows or LAN/production.

## 5. Hybrid Dynamic Access Control (HDAC)

Authorization is a core system invariant. Do not replace HDAC with simplistic hardcoded role checks.

| Role | Intended responsibility |
|---|---|
| Student | Enrollment Verification, own clearance, own fee records, announcements, account concerns, profile |
| Instructor | Assigned subjects/classes, authorized student lists, assigned clearance review, announcements/profile |
| Treasurer | Authorized finance transactions, receipts, obligations, expenses, reports, and assigned clearance signing |
| Admin (School Admin) | Operational account review, academic configuration, clearance monitoring, announcements, reports, and related administration |
| Technical Super Admin (Super Admin) | Elevated Admin with authorized access-control governance capabilities |
| Django framework superuser | Separate technical/bootstrap authority; not an ordinary application role |

Rules:

- Accounts may have multiple roles; enforce the explicitly selected active role context for application requests.
- Check permissions, scope, assignments, account status, and protected-operation restrictions on the server.
- Explicit Deny takes precedence over Allow, including account overrides.
- UI navigation and visible actions should reflect effective permissions but never serve as the security boundary.
- School Admin must not manage Access Control Management or elevate another account.
- Technical Super Admin is provisioned by an authorized framework superuser from an eligible approved Instructor; the target must also hold Admin. Follow the real implementation's staged prerequisites and supported bootstrap/grant commands.
- Technical Super Admin cannot promote another Technical Super Admin. Framework superuser authority remains separate; assignment/revocation of the protected Technical Super Admin role belongs only to that authority.
- Preserve protected roles and permissions, governance audit receipts, and permission catalogue versions. Never widen grants or alter pinned catalogue digests merely to make a feature accessible.
- Custom roles may be created through authorized governance, but new roles must not automatically become clearance signatories or obtain privileged permissions.
- Enforce ownership, period, class, departmental and assignment scopes where applicable; prevent self-approval and conflicts of interest in governed operations.
- Treat implementation of a permission and live binding of that permission as separate operations.

Access Control Management mini-features: Roles, Role assignments, Role permissions, Account overrides, Permission catalogue. Service management, audit logs, access reviews, and system health are separate destinations as defined by the current navigation and effective permissions.

## 6. Academic configuration and enrollment

### School years and semesters

- Maintain academic-period lifecycle and historical records; distinguish active, closed, and archived periods according to the implemented state model.
- Activation and closure must honor approved prerequisites, including academic configuration and the approved semester fee schedule where required.
- Semester reactivation/deactivation actions remain available in the Semesters interface where permitted. Do not remove the control merely because a semester was previously activated.
- School Admin configures/approves the semester organizational fee under the authorized governance model. Treasurer manages payment collection operations, not arbitrary changes to approved obligations.

### Courses, subjects, class sections and curriculum

- Subjects are reusable master records: required Subject Code and Title/Description; optional decimal unit inputs.
- Lecture and laboratory unit fields are numeric inputs, not dropdowns. The approved constraint is lecture only, laboratory only, or neither; preserve nullable values and validate accordingly.
- Latest approved design places MIS Code on period/class-specific instructor subject assignments rather than reusable subject master records. Preserve code case, leading zeros, existing records and historical associations during reconciliation.
- Remove the standalone Subject Offerings UI in the approved redesign. Internal models/services may remain where needed; do not drop them or delete historical data simply because the UI is removed.
- Use the label **Class sections**. Section names use A–D as approved, with degree/year/class identification according to the real data model (e.g., BSIT-1A).
- Class Adviser is searchable by eligible Instructor name or CTU-G ID; support assign, replace and clear (Not assigned), respecting eligibility and Deny precedence.
- Curriculum is a reusable, versioned template by degree program, year level and semester; do not duplicate it every school year when unchanged.
- Curriculum UI includes version label, class/degree context as approved, separate semester subject searches, selection/removal and a curriculum records table.
- Instructor subject assignments connect eligible Instructors to subjects in the academic period/class context with the corresponding MIS Code. A subject may have multiple instructors across classes/assignments. Enforce scoped uniqueness; do not impose a global one-instructor-per-subject rule or globally unique MIS Code unless explicitly required by verified specifications.

### Enrollment Verification (formerly Semester onboarding)

- Retain the Dashboard Shell and navigation destination; use the name **Enrollment Verification**.
- Students alone perform their own enrollment flow; administrative enrollment records are distinct and governed.
- Before the active semester is finalized, show the current Enrollment Verification flow. After finalization, display history using school-year buttons/tabs for years with finalized enrollment.
- Regular students review/confirm their prescribed subjects from the applicable curriculum and class section; they cannot arbitrarily add or remove subjects.
- Irregular students select their actual officially enrolled subjects under the approved validation model.
- The owner's later decision removes a separate post-submission Admin verification step. Do not reintroduce an approval queue after finalization. This does not authorize fabricating official CTU data or treating unchecked student claims as verified institutional evidence.
- Do not invent an official CTU API or evidence source. Use approved mechanisms and flag any unresolved source/verification issue.
- Finalization must be atomic: finalize enrollment, establish the correct period clearance, and create the fee obligation exactly once, with associated requirements as supported by the approved integration. A failure in a mandatory part rolls back the transaction; retry safely without duplicates.
- Do not require a student to repeat already-finalized enrollment unnecessarily. Preserve history and applicable returning-student rules from the current approved workflow.

### Account directory

- Two mini-feature buttons/tabs: Student and Instructor.
- Student columns: CTU-G ID, Full name, Class section, Roles, Status, Actions. Class section comes from finalized enrollment for the active semester; use the appropriate Not assigned/Not enrolled state when unavailable.
- Instructor columns: CTU-G ID, Full name, Roles, Status, Actions.
- Categorize by stored Student/Instructor membership, not the currently selected role; show additional roles in the Roles column.
- Use **CTU-G ID** as the user-facing school/staff/student identifier label. Do not rename backend fields or migrations unnecessarily just to change presentation labels.

## 7. Clearance — approved WF-06 direction

**Important:** The following describes approved planning and integration rules. Verify which parts are already implemented. The December 5 consolidated WF-06/WF-07 plan was not authorization to start coding.

- Clearance becomes available automatically after successful Enrollment Verification.
- A student uses one **Request clearance** action to distribute eligible requests. Avoid duplicate records and duplicate requests.
- Subject Instructor requirements are based on the student's confirmed subject/class assignments, not an unrelated current roster.
- The approved paper-form design includes subject Instructors, Organization Treasurer, Computer Lab In-charge, Organization Adviser, Class Adviser, Department Chairperson, and the student signature.
- Technical Super Admin configures four departmental positions under the approved WF-06/WF-07 plan. The Default Organization Treasurer is an eligible Treasurer. The Computer Lab In-charge, Organization Adviser, and Department Chairperson are eligible Instructors. The configured Chairperson signs last.
- Resolve the Class Adviser from the student's class section, each Subject Instructor from the actual enrolled class assignment, and the Student from finalized participation.
- Configuration is per department and semester; campus-wide if the system has only one department. Support copying the previous period's configuration under current eligibility rules.
- Keep authorization permission-based and scoped. A title, custom role, or uploaded signature alone does not confer authority to sign.
- Individual approval/rejection and explicit, selected, eligible batch approval are supported. A rejection requires remarks; resubmit only the affected requirement.
- The final Chairperson request is generated automatically once all preceding required sign-offs are complete.
- Missing signature setup must not cause an otherwise valid payment or enrollment to disappear. Represent outstanding signature requirements explicitly and allow completion when authorized.
- Pending requirements may be reassigned through the approved audited process; completed signatures and signatory identities remain historically intact.
- Unfinished clearance may continue in closed semesters as authorized; archived records are protected.
- Automatically make the clearance PDF/print action available after final approval, using the approved form and controlled document-rendering rules.
- Preserve historical clearance even when current advisers, Instructors, Treasurers, or department personnel change. Store appropriate signatory/account references and immutable historical evidence; never re-render old completed approval evidence using newly assigned personnel or their replacement signatures.

## 8. Finance — approved WF-07 direction

- An approved fee obligation is linked to finalized enrollment and the correct academic period/approved fee revision.
- Collection becomes available from the semester start by default; authorized Treasurer can adjust the collection start date.
- Treasurer searches a student, enters payment amount and confirms cash payment. Enforce valid amounts, correct obligation, permitted collection state, idempotency, and transactional consistency on the server.
- Generate a downloadable receipt automatically for every successful payment. Preserve its historical identity and transaction evidence.
- Corrections use an auditable reversal followed by the correct transaction, not silent deletion or overwriting of the original payment.
- Treasurer records expenses and non-fee revenue directly; evidence attachments are optional unless institutional policy explicitly requires them.
- Reports can be filtered and generated/downloaded directly by authorized users. Use actual authoritative transaction data and correct financial totals.
- SSG Adviser financial monitoring is read-only: authorized transaction summaries and reports, not payment/expense edits. Verify the real permission/appointment model rather than inventing a new privileged role.
- Outstanding payments may be accepted for closed semesters under approved rules. Archived data requires the controlled correction process.
- Do not permit fee revisions to silently rewrite existing obligations; require an explicitly approved adjustment process when applicable.
- Keep money calculations exact (decimal/appropriate database types), and do not use binary floating point for monetary accounting.
- Ensure finance–clearance consistency without bypassing signatory consent/authorization. Payment and clearance signatures are separate evidence; preserve valid transactions even when a signature remains outstanding.

## 9. Signature management and historical evidence

- Owners manage their own signature setup and replacement through the approved protected flow.
- Signature eligibility is determined by current permissions and actual signatory appointment, not role-name shortcuts.
- Require an explicit approval action for manual signing. Any automatic signing must use a one-time setup of purpose-specific consent as approved, revocable prospectively, and operate only within eligible events and scopes.
- Never paste a user's signature onto arbitrary documents or sign on their behalf without approved consent and authority.
- Preserve historical signature versions and associated evidence; replacing or revoking a signature does not rewrite completed documents.
- Store controlled references and audit events; restrict raw signature access and document generation to authorized parties.
- Treasurer financial-document signature usage must follow the approved purpose-specific rules. Do not automatically expand it to every document.
- Do not assume MT-04 is implemented just because the design exists. Verify the signature service and actual integration status first.

## 10. User interface and experience

### Navigation and shell

- Level 1: primary sidebar Modules.
- Level 2: in-page mini-feature tabs/buttons.
- Level 3: sub-feature/category tabs only where needed.
- Action buttons are not navigation levels.
- Maintain Dashboard Shell v0.1: brand/logo, academic-period line, Appearance control, profile menu, collapsible sidebar/rail and responsive drawer.
- Use sentence case for interface labels, except identifiers, official names and acronyms.
- Group rating remains a standalone primary module.
- Known primary modules: Dashboard; Account management; Academic configuration; Enrollment verification; Academic services; Group rating; Clearance; Financial management; Announcements; Reports; Access control management. Filter by effective authorization and current repository navigation.
- Public pages: Home, About, Announcements, Help, Contact; authentication includes Login, Registration, and Verify email.

### Approved themes

| Theme | Palette | Tokens (approved reference) |
|---|---|---|
| Light | Ivory & Forest Green, Champagne Gold accents | `#F5F3ED`, `#FFFFFF`, `#174B38`, `#B58A42`, `#263D48` |
| System (dark OS) | Emerald & Champagne Gold | `#0D1C19`, `#0B2A21`, `#1E8C6D`, `#B58A42`, `#F5F3ED` |
| Dark | Midnight Navy & Teal | `#0A1A24`, `#0F2B3A`, `#2AB0A1`, `#E6E6E6`, `#0E3D49` |

- Appearance dropdown has two independent choices: Color theme (Light/System/Dark) and Visual style (Solid/Glass).
- Preserve `ctug-theme` and `ctug-style` localStorage keys and approved `solid`/`glass` values; reported default is System + Glass.
- System follows OS preference; System with a light OS should use the approved light-mode resolution. Verify existing theme logic and tokens.
- Glassmorphism uses restrained static gradients and edge lighting. No decorative orbs, moving atmospheric effects, animated backgrounds or continuously flowing light.
- Motion is functional only: sidebar/drawer, navigation, hover/press, modal/dropdown, short entrance/content/notification transitions. Respect reduced motion.
- Maintain consistent appearance across public, authentication and dashboard pages; avoid first-paint flashes, layout jumps, unexpected black outlines, duplicated password visibility icons, and unintended hover animations. Verify first load and refresh, not only settled render.
- Use theme-dependent color feedback for password visibility controls instead of decorative hover effects; exactly one visibility control per password field.
- Keep accessibility, keyboard navigation, WCAG AA contrast, readable focus states, responsive layouts and meaningful error/empty/loading states. Do not remove an accessible focus indicator to solve a visual bug.

### Typography

- **Clash Grotesk:** branding, headings, general interface text.
- **Geist Mono:** CTU-G IDs, MIS/subject codes, dates/timestamps, academic periods, numeric/statistical/financial values, audit references.
- Use centralized design tokens and existing shared components. Do not recreate the design system or introduce unrelated fonts, themes, or page patterns.

## 11. Authentication, security, and deployment safeguards

Reported approved password policy:
- 8–128 characters; no mandatory character-type combination rules.
- Reject Weak, accept Medium/Strong, including sufficiently unpredictable numeric-only passwords.
- Block common/predictable passwords and obvious identifier matches.
- Show live Weak/Medium/Strong feedback for registration, recovery, and Django Admin password changes; enforce the authoritative rule in Django. Preserve legacy sign-in compatibility.

Preserve email verification/recovery safeguards, account status, CSRF/session controls, and approved idle/absolute session limits. Earlier approved session design used 30-minute idle and 8-hour absolute timeout; verify actual current settings.

Development/production separation:
- New gated features are OFF by default until explicitly authorized for the relevant environment. Preserve already authorized local settings; do not silently deactivate active work.
- Never connect integration tests to the owner's real `ctug_workspace` database. Never migrate, reset, seed, delete, or provision it without explicit authorization for that operation.
- Inspect migrations and demonstrate safe behavior in disposable MySQL; update migration logs with factual evidence. Where a real migration is separately authorized, use applicable backup, rollback/recovery, and integrity safeguards.
- Preserve historical migration files and existing database records. Do not change an applied migration to resolve a schema mismatch; use a reviewed forward migration when needed.
- A DBML/ERD is a specification, not proof of the physical schema. Reconcile actual migrations, models, and MySQL metadata. Never drop tables just to match stale documentation.
- Local loopback activation (`127.0.0.1`) is not LAN or production readiness. Do not enable LAN/production switches or bypass independent governance because local-dev was authorized.
- Linux/Docker deployment preparation is separate scope: reproducible dependencies, secret injection, persistent MySQL data, migration procedure, secure HTTPS/reverse proxy, trusted hosts/origins, secure cookies, DEBUG off, static assets, health checks, logging, backup/restore, and email/background worker configuration as actually required.
- Do not expose Django's development server or MySQL directly to the public network. Remote access (e.g., Tailscale) requires an authorized network/device and does not grant deployment or access-control authority.
- Never invent successful email delivery, HTTPS readiness, connectivity, or live database verification. Report actual evidence.

## 12. Handoff checkpoint (historical, verify before using)

The following is the latest known context at skill creation, not a live repository inspection:

| Area | Reported state / next action |
|---|---|
| Git | `ronald` is the owner's working branch. Recent reports mention `745bc02` for MT-05 and `d34d80a` for password policy; neither is asserted to be the latest HEAD. Check actual branch, commits, remote and dirty files. |
| WF-11 | Academic/clearance foundation activated locally with owner-authorized exceptions; v2.3 independent review was open. LAN/production was not authorized by those exceptions. |
| Academic redesign | Initial subject-level MIS and class adviser work was committed earlier; latest approved MIS placement is per assignment. Verify subsequent implementation and migrations. |
| Enrollment/fee foundation | Atomic enrollment, clearance and fee obligation foundation was reported implemented and tested; local activation followed. Verify exact present behavior and current gates. |
| MT-01–MT-05 | Later December 4 ZIP inspection reported substantial alignment; MT-05 was reported live locally after migration `0010`, with eight class codes and zero integrity violations. Do not rely on older pending labels or assume all remaining MT work is complete. |
| Password policy | Reported implemented and locally committed at `d34d80a`. Check current HEAD and tests before asserting present status. |
| Bootstrap | Recent work concerned system/bootstrap and framework superuser setup manuals, including Technical Super Admin provisioning. Inspect latest actual manual and command help; do not guess a target account ID or execute provisioning without authority. |
| WF-06 / WF-07 | All 25 remaining business rules approved; consolidated implementation plan/tracker reported 0/22 implementation tasks complete when created. Existing foundations are not the same as finishing the tracker. Owner explicitly said not to start coding yet. |
| Database documentation | Earlier DBML vs physical MySQL reconciliation identified a mismatch. Verify later schema reconciliation before declaring it resolved. |
| Deployment | Production readiness and LAN authorization were not established by local testing/activation. Treat deployment as separately authorized. |

Find the current WF-06/WF-07 implementation plan (reported name `CTU-G_Workspace_WF-06_WF-07_Implementation_Plan.md`), latest workflow catalogue, migration log, source code and current status evidence before continuing. The plan's exact 22 tasks and detailed signatory/form specification take precedence over this summary where applicable. Do not reconstruct missing tasks or silently expand the tracker from this skill alone.

## 13. Response and coding-agent handoff format

When planning, state the requested scope, relevant existing behavior, approved target behavior, and genuine open decisions. Do not implement unless authorized.

When writing a Codex/Claude/other coding-agent prompt, include:

1. Task title and explicitly authorized scope; required branch/HEAD verification.
2. Repository sources to inspect and approved behavior to implement.
3. Required backend/frontend/schema/authorization changes, without inventing unverified paths or contracts.
4. Database, permission, feature-switch, and Git safeguards.
5. Focused acceptance tests and applicable regression checks.
6. Completion evidence, commit authorization, and real activation limitations.
7. Stop conditions: preserve unrelated changes and raise only actual conflicts or blockers. No next-task implementation without authorization.

When reporting implementation, use this compact structure:

```text
Task / status:
Implemented behavior:
User-visible changes:
Tests and actual results:
Database / migrations / permission changes:
Git branch / commit / push state:
Activation / independent approval status:
Remaining blockers or decisions:
```

Do not fill fields with fictional results. Use "not run", "not inspected", "not authorized", or "unknown" when accurate. If only planning was requested, state clearly that no code, database, or repository changes were made.

## 14. Definition of done

A requested implementation is complete only when approved behavior is delivered in the relevant layers, authorization and data integrity are preserved, required tests have actually run (or a scoped owner-approved deferral is recorded), the status/evidence is accurate, and authorized commit or handoff steps are finished. Real activation, independent approval, remote publication and production deployment remain separate statuses.

Above all: continue the project the owner approved, not a newly invented version of it.
