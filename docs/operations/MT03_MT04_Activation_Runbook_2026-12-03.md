# MT-03 / MT-04 local activation runbook

3 December 2026, revision 2 (final activation preparation). Owner-authorized for local development
(`ctug_workspace`). Independent catalogue review stays OPEN.

**Prepared**, on branch `mt03-mt04-activation`, without touching the shared launcher, the shared frontend, shared
dependencies or the live database:

- the governance correction, the activation wiring and isolated tests (`46c76c9`);
- **R1 (this revision):** fail-closed launcher prerequisites for MT-03, MT-04 and the v2.5 delegation;
- **catalogue v2.5 (this revision):** the clearance delegation for **custom roles only**, its validator, owner
  local-development authorization record, local-only provisioning command and framework allowlist entry. **Not
  provisioned**;
- a read-only readiness inspection and a preliminary isolated rehearsal.

**Needs a coordinated maintenance window:** everything that stops the launcher, changes shared dependencies, merges
into `ronald` or writes to `ctug_workspace`.

**Executed 3 December 2026** (owner instruction "Final UI/UX, MT-03 and MT-04 Completion"): see section 10. MT-03,
MT-04 and the v2.5 delegation are migrated, provisioned and locally active in LOCAL mode.

**Extended 4 December 2026** (owner instruction "MT-03 Final v2.6 Activation"): catalogue v2.6 ordinary self-service
delegation provisioned and locally active in LOCAL mode; see section 11.

**Simplified 4 December 2026** (owner instruction "Final Access Control Management Simplification"): catalogue v2.7
classification-based ordinary-permission management provisioned and locally active in LOCAL mode; see section 12.

## 1. Readiness (read-only inspection, 3 Dec 2026)

- **Identity.** `ctug_workspace` on MySQL 8.4.13, server UUID `572f22ac-f59d-11f0-9fed-47ab84955e15`.
- **Migration ledger.** 43 entries and 46 tables (rechecked read-only with `showmigrations`: 43 applied).
- **Exact pending plan:** `signatures.0001_signatures`, then `clearance.0002_requirement_signoffs`. Prerequisites
  `clearance.0001` and `access_control.0005` are applied, and none of the new tables exist.
- **Provisioning targets.** Neither `access_control.roles.custom.manage` nor `clearance.signatures.self.manage` nor
  `access_control.delegate.clearance` exists. Technical Super Admin holds exactly the six core governance codes, and
  there are no account overrides.
- **Provisioning actor:** account 3, the only active approved Admin without Technical Super Admin.

## 2. R1: fail-closed launcher prerequisites (owner-authorized 3 Dec 2026)

`config/dev_features.py` features may declare `database_prerequisites`. `scripts/ctug_dev_preflight.py` loads Django
with the candidate switches (so the system checks still cover them), then runs the read-only checks in
`apps/access_control/activation_readiness.py` and **recomputes** the launch environment from their results. Unless
every named check returns no failure, the feature is **blocked**: none of its backend switches is set, its frontend
flags are `"0"`, features that require it are blocked too, and the launcher prints
`<title> unavailable: <reasons>` (with `-CheckOnly` as well). Unknown, malformed or failing checks count as
"not verified (kept off)". LOCAL only; LAN never sets these switches.

| Feature | Check | Verifies (all read-only) |
| --- | --- | --- |
| `mt03.access_control_management` | `mt03_access_control` | no pending `accounts`/`access_control` migration and their tables exist; catalogue v2.4 and its owner local-development authorization validate; `access_control.roles.custom.manage` equals the catalogue definition in an active service, is actively bound to Technical Super Admin only and has its provisioning receipts; Technical Super Admin is active and holds the six core codes plus the custom-role code |
| `mt04.signatures` | `mt04_signatures` | no pending `signatures`/`clearance` migration and their tables exist; catalogue v2.4 and its authorization validate; `clearance.signatures.self.manage` equals the catalogue definition in an active service, is actively bound to Instructor, Treasurer and Admin, is bound to no other predefined role (custom roles allowed, through the reviewed delegation only) and has its provisioning receipts |
| `mt03.custom_role_delegation` (requires both above) | `v25_clearance_delegation` | catalogue v2.5 and its authorization validate; `access_control.delegate.clearance` equals the catalogue definition, is bound to Technical Super Admin only and has its v2.5 receipts; Technical Super Admin holds it; the configured policy is exactly the reviewed custom-roles-only policy |

**Live evidence (read-only, 3 Dec 2026):** the corrected preflight run from the activation worktree against
`ctug_workspace` (`--mode local`, no server started) reported `ok: true`, 17 other features available, and:

- `mt03.access_control_management` blocked: custom-role code not provisioned, not held by Technical Super Admin;
- `mt04.signatures` blocked: `signatures.0001_signatures` and `clearance.0002_requirement_signoffs` not applied,
  signature code not provisioned;
- `mt03.custom_role_delegation` blocked (requires both, v2.5 not provisioned);
- no MT-03/MT-04 backend switch set; all seven MT-03/MT-04 frontend flags `"0"`.

The shared launcher picks this up only after the merge and a restart (step 7 below).

## 3. Catalogue v2.5 clearance delegation (provisioned on `ctug_workspace` 3 Dec 2026; see section 10)

- **Owner decision (3 Dec 2026): custom roles only.** Policy
  `{"clearance": {"authority_permission": "access_control.delegate.clearance", "permission_codes":
  ["clearance.signatures.self.manage"], "role_names": []}}` with `ACCESS_CONTROL_CUSTOM_ROLE_DELEGATION_ENABLED`,
  both set in `config/review_local_settings.py` only by the process marker
  `CTUG_MT03_DELEGATION_LOCAL_ACK=LOCAL_V25_CLEARANCE_CUSTOM_ROLES` (launcher LOCAL mode, after the check passes).
- **Effect once provisioned and enabled:** the Technical Super Admin may grant or revoke exactly
  `clearance.signatures.self.manage` on active custom roles. Predefined role bindings (Student, Instructor, Treasurer,
  SSG Advisor, Admin, Technical Super Admin) cannot be changed, and Allow/Deny account overrides of this code are
  refused through delegation; an existing Explicit Deny still wins at evaluation.
- **Architecture change:** `delegation.approved_scope` now accepts an empty `role_names` list (it only narrows a
  scope; malformed, reserved and empty-code entries are still refused).
- **Pins:** delta `a0a6d8075c518e75abfc53b4d3dca4d5db8f1ed4f6d3568c77234348340a8299`, addendum (candidate 2)
  `0c0e015cdd286fba64ecf21c4f8b36a9d3c2323274a52cd32df295f7b3ebb982`, effective digest
  `8b34f74e8c4798438e2952ec9e58d01624907e04eefafc51131dc8da322d4f82`. Owner record:
  `docs/security/MT03_V2_5_Owner_Local_Development_Authorization_2026-12-03.md` (local development only;
  independent approval OPEN).
- **Framework superuser:** `AUTHORIZED_EXTRA_BINDINGS` adds `access_control.delegate.clearance` → `catalogue-v2.5`.
  Each extra code is verified against its own revision; if v2.5 does not validate, only that binding is refused.
- **Provisioning on `ctug_workspace` is not authorized yet** (step 6b needs the owner's separate instruction).

## 4. Preliminary rehearsal (done; no window needed)

`.local/mt03-mt04-activation/maintenance_mt03_mt04.py preliminary` restored the AC-V06 archive (2 Dec 2026 03:13)
into a disposable named-pipe `mysqld` and replayed `academic.0008`/`0009` exactly as applied live (43 entries, 46
tables). It then applied both MT-04 migrations and ran the real provisioning command. Results:

- **Restore:** identical to the archive baseline, 0 integrity violations.
- **Migrations:** the 46 existing tables are unchanged and the three new tables are empty; `post_migrate` appended
  3 content types and 12 framework model permissions, every earlier row byte-identical; the ledger has 45 entries.
- **Provisioning:** `ACTIVATED`: +2 permissions, +4 bindings, +6 receipts (`permission_change`); pre-existing rows
  byte-identical.
- **Effective access:** Technical Super Admin holds the MT-03 code, every Instructor holds the signature code, and no
  Student context does.
- **Checks:** integrity 0 violations, Django check clean, no model drift, live server never contacted.

The rehearsal predates R1 and v2.5; step 5 repeats it on the merged commit.

## 5. Branch, worktree and frontend compatibility

- **Activation branch:** `mt03-mt04-activation` = `46c76c9` + this revision's commit (`git log -2 mt03-mt04-activation`).
  Verify the tip before the window: `git rev-parse mt03-mt04-activation` must equal the reported commit.
- **Temporary worktree:** `C:\Users\ronal\AppData\Local\Temp\claude\59ec3a7926c53a0e\76160244-7a6c-45e7-8c89-f85b691f4d7c\scratchpad\wt-activation`
  (another session's temporary folder; routine cleanup may delete it). The branch ref, not the folder, is
  authoritative. Before the window: `git worktree list` shows it on `mt03-mt04-activation` at the tip, and
  `git -C <worktree> status --short` is empty. It has **no** `node_modules` and no `backend/.env`; never link either
  into it. After the merge, remove it with `git worktree remove <path>` (not `--force`) only after confirming it holds
  no junction (`Get-ChildItem -Force <path> -Recurse -Attributes ReparsePoint` is empty), then `git worktree prune`.
- **Latest committed frontend:** `ronald` = `23e7f06` (UI-01–UI-10). The merge base is `093c9df`. The activation
  branch changes **no** file under `frontend/` or `docs/design/`, and no dependency file; a `git merge-tree` of
  `23e7f06` with the activation tip reports no conflict (recheck at the window, step 3).
- **Pending frontend work:** UI-11/UI-12 are uncommitted in the shared checkout (29 paths, all frontend or
  `docs/design`). **Do not merge until the frontend agent has committed them.** Then recheck: `git status --short` is
  empty, and `git merge-tree $(git merge-base ronald mt03-mt04-activation) ronald mt03-mt04-activation` shows no
  `changed in both` entry.
- **Contracts the frontend consumes (unchanged):** `/api/v1/admin/{role-assignments,role-permissions,account-grants,
  account-restrictions,access-control}/` (mounted only by the LOCAL decision URLconf with the marker),
  `/api/v1/signatures/`, and the seven `VITE_WORKSPACE_*` flags above, which the latest navigation reads. v2.5 adds no
  route and no frontend flag; delegated grants use the existing Role permissions tab, and refusals keep the existing
  403 shape.

## 6. Maintenance window (coordinate with the frontend agents)

1. **Pause.** Agree a pause after UI-11/UI-12 are committed; the frontend agents save their work. Stop only the
   verified CTU-G launcher processes: read the PIDs and start times from `.local/ctug-dev/servers.json` and stop them
   with the launcher's own `Stop-Tree`, never by process name.
2. **Dependencies.** Remove both leftover Tailwind install directories once they are no longer locked, with a
   non-recursive check that neither is a link first:
   - `frontend/node_modules/@tailwindcss/.node-vKmiMUub`
   - `frontend/node_modules/@tailwindcss/.oxide-win32-x64-msvc-YKOlCs0C`

   Verify `frontend/node_modules` against the unchanged `package-lock.json` (all 173 non-optional packages matched
   on 2 Dec). Run `npm ci` only if a mismatch remains. Never link `node_modules` into a worktree.
3. **Recheck and merge.** Section 5 checks: clean tree, branch tip, `merge-tree` without overlap. Merge
   `mt03-mt04-activation` into `ronald` (`git merge --no-ff`). The tree must be clean for the maintenance script's
   exact-commit check.
4. **Post-merge static checks (no server):** the focused suites in section 7 on disposable MySQL, then
   `Start-CTUG-LAN.ps1 -Local -CheckOnly`. Expected **before** step 6: MT-03, MT-04 and the delegation listed
   `unavailable` with the section 2 reasons, every other feature unchanged.
5. **Back up and rehearse.** Fresh encrypted backup (DPAPI, vault ACL checked) with the database quiet. Independent
   restore and the full rehearsal on that archive, with the same verification as the preliminary stage, plus: the
   R1 checks report MT-03 and MT-04 ready after provisioning (and not before), and an isolated smoke check of the
   five Access Control Management areas and My signature.
6. **Apply live**, in this exact order:
   1. `python manage.py migrate signatures 0001_signatures` then `python manage.py migrate clearance 0002_requirement_signoffs`
      (only these two targets; verify the ledger has 45 entries and nothing else changed);
   2. `python manage.py provision_access_control_mt03_mt04_local_dev --actor-account-id 3` (expect `NOT_STARTED`),
      then the same with `--apply --confirm ctug_workspace:MT-03-MT-04:CUSTOM-ROLES-AND-SIGNATURES` (expect
      `ACTIVATED`), then again without `--apply` (expect `VERIFIED`);
   3. verify against the rehearsal (+2 permissions, +4 bindings, +6 receipts, no other row changed).

   6b. **Only on the owner's separate instruction:** `provision_access_control_v2_5_delegation_local_dev
   --actor-account-id 3` (`NOT_STARTED`), then `--apply --confirm
   ctug_workspace:CATALOGUE-V2.5:CLEARANCE-DELEGATION-CUSTOM-ROLES` (`ACTIVATED`: +1 permission, +1 Technical Super
   Admin binding, +2 receipts), then verify (`VERIFIED`). It refuses unless MT-03 and MT-04 already pass their checks.
7. **Restart.** `Start-CTUG-LAN.ps1 -Local -CheckOnly` first: MT-03 and MT-04 must now be `available` (the delegation
   stays `unavailable` unless 6b ran). Then restart with `Start-CTUG-LAN.ps1 -Local`.
8. **Read-only live smoke.** No test roles, no account changes, no signatures:
   - Technical Super Admin GETs for the five areas;
   - an Instructor's empty signature overview is 200;
   - a Student is 403;
   - anonymous requests are 401.
9. **Record.** Update the Migration Log, Workflow Catalogue and Test Results.

### Rollback

- Before step 6: nothing to undo; R1 keeps the features off.
- After step 6: the launcher keeps a feature off as soon as its check fails, but data repair is never automatic.
  Restore from the step 5 backup in a new window (the provisioning receipts are append-only by design).

## 7. Required regression tests

**Focused backend (disposable MySQL, `config.test_settings`):**
`config.test_dev_features`, `config.test_mt03_mt04_local_activation`,
`apps.access_control.test_mt03_activation_readiness`, `apps.access_control.test_v25_clearance_delegation`,
`apps.access_control.test_mt03_framework_governance`, `apps.access_control.test_mt03_access_control_management`,
`apps.access_control.test_mutations`, `apps.access_control.test_permissions`, every
`apps.access_control.test_wf03*` module, the catalogue suites, `apps.signatures.test_mt04_signatures`,
`apps.signatures.test_mt04_migrations`, `apps.accounts.test_wf0204_release_settings`,
`apps.academic.test_student_dashboard_boundary`, `config.test_wf0301_lan_dev_gate`,
`config.test_wf0301_https_lan_gate`.

**Integrated, after the merge (with the frontend agents):**

- full backend suite on disposable MySQL and the model/migration drift check;
- frontend: `npm run build` (no large-chunk warning), type check, lint, unit tests `mt03-access-control`,
  `mt04-signatures`, `dashboard-navigation`, `wf03-six-subflow-wiring`, `role-assignment`, `role-permissions`,
  `role-context-*`, `access-audit`, `effective-access`;
- browser: `access-control-management-errors`, `my-signature-errors`, `role-assignments-errors`,
  `role-context-permissions-errors`, `dashboard-shell-errors`, `appearance-layout-errors`, `final-ui-errors`;
- real stack: `backend/scripts/verify_mt03_mt04_live.py` (its step 9 uses an account Deny through the WF-03.04 tab
  with its own test policy; with the v2.5 custom-roles-only policy that override is refused by design);
- the launcher `-CheckOnly` before and after step 6 (section 2 expectations) and the step 8 smoke;
- manual UI pass at 320 px, tablet and desktop in Light, Dark, Solid and Glass: the five Access Control tabs, legacy
  `?view=` links and My signature.

## 8. What the activation enables (LOCAL mode only)

- **WF-03.01:** School Admin assignment.
- **WF-03.02:** role permissions, including writes.
- **WF-03.03/03.04:** Allow and Deny overrides.
- **MT-03:** custom roles, their assignment, and the read-only Permission Catalogue.
- **MT-04:** My signature.
- **v2.5 (after 6b only):** Signature Management delegation to custom roles.

Each is behind its own process-only marker, the R1 check and server authorization. Without v2.5, permission grants
are refused (no delegation policy).

**Not enabled:** ordinary-role assignment and appointment evidence (D-100/D-110/D-111); WF-03.05/03.06; the clearance
signing switch (no route before WF-06.03); MT-05, WF-06, WF-07, WF-08; any LAN or production mode.

## 9. Known limitations

- The registration-review release and rollback tools (P3B snapshot, P3D transition, P4 release, P3C/P3E reports)
  accept only the two registration services and the exact six-code governance profile. `ctug_workspace` has had five
  services since the 26 Nov 2026 WF-11 provisioning, so they already refuse there (fail closed). MT-03/MT-04 and v2.5
  provisioning add rows outside their scope as well. They are not modified.
- After a delegated grant of `clearance.signatures.self.manage` to a custom role, re-running
  `provision_access_control_mt03_mt04_local_dev` in verify mode reports "bindings incomplete, foreign or
  unattributed" (it expects exactly its four bindings). The R1 check (`mt04_signatures`) accepts custom-role bindings
  and is the ongoing verification; the command is only needed once.

## 10. Execution record (3 December 2026)

Followed sections 5–7. Tooling (local only, not committed): `.local/mt03-mt04-activation/window_mt03_mt04.py`
(stages `inspect`, `backup`, `rehearse`, `apply`, each refusing unless the previous one succeeded) and
`isolated_smoke_mt03_mt04.py/.mjs` (rehearsal smoke).

| Step | Outcome |
| --- | --- |
| 1. Pause | One peer Claude session, idle; no other repository process. UI-11/UI-12 committed first (`02754a6`) |
| 2. Dependencies | Launcher server trees stopped by verified PID and start time (worker first; the launcher then stopped Vite and Django and removed `servers.json`; its window stayed open). Removed only `@tailwindcss/.node-vKmiMUub` and `@tailwindcss/.oxide-win32-x64-msvc-YKOlCs0C` (plain directories, no links). `node_modules` matches `package-lock.json` (173 packages exact, 46 optional platform packages absent; `npm ls --all` exit 0): no `npm ci` needed |
| 3. Merge | `git merge --no-ff mt03-mt04-activation` → `086ed0d`, no conflicts; tree identical to the `merge-tree` prediction; 0 frontend, design or dependency files changed |
| 4. Post-merge checks | Focused backend 37/37; `-CheckOnly`: MT-03, MT-04 and delegation blocked with exact R1 reasons |
| 5. Backup and rehearsal | Fresh DPAPI backup `wf11-mt0304-20261203-210620-1daa1e3b`; independent restore; migrations, both provisionings and a real-stack smoke under the actual LOCAL settings and v2.5 policy passed on the copy. Two smoke-script defects (a nonexistent `Permission.is_active` filter; a non-exact tablist match that also matched the UI-09 module navigation) were fixed in the script; product code unchanged; each attempt used a new disposable copy |
| 6/6b. Apply | Migrations, MT-03/MT-04 and v2.5 provisioning on `ctug_workspace`, identical to the rehearsal (see Migration Log) |
| 7. Restart | `-CheckOnly`: 20 of 20 LOCAL features available. `.\Start-CTUG-LAN.ps1 -Local` started in its own window |
| 8. Read-only smoke | No sign-in, no writes (global insert/update/delete counters unchanged): module and signature APIs 401 anonymously; signing routes 404; both provisioning commands VERIFIED; readiness clean; effective access correct for the real Technical Super Admin, Instructor and Student contexts; new tables empty |

**Rehearsal smoke (restored copy, synthetic accounts only).** One Access control management module whose five tabs
loaded real data; custom role created; `clearance.signatures.self.manage` granted to it through the v2.5 delegation;
the same code refused (403) for the Student role grant, an Instructor role revoke, another code to the custom role and
an account Allow override; the role assigned to a Student account. That account drew, previewed and saved a
signature, replaced it by upload, saw two versions, retrieved its own private image (PNG, `no-store`, sandbox CSP) and
deactivated it; an Instructor saved a signature and got 404 for another account's image; signing routes 404; a
School Admin and anonymous requests were refused. Database: only the custom role gained the code; predefined bindings
unchanged; no account override; no sign-off; audit reasons fixed codes.

**Status.** Implemented · tested · migrated · provisioned · locally active (LOCAL mode only). Restricted: no LAN or
production; signing routes not exposed (WF-06.03); delegation limited to custom roles and one code (superseded by
v2.6 in section 11). Awaiting Human Approval; awaiting independent catalogue review (v2.1–v2.5); awaiting physical
campus LAN acceptance (UI).

## 11. Catalogue v2.6 activation (4 December 2026)

Owner approval: the consolidated scope in `docs/security/MT03_V2_6_Consolidated_Approval_Package_2026-12-03.md`
(owner record `MT03_V2_6_Owner_Local_Development_Authorization_2026-12-03.md`), local development only. No migration.
Window script `.local/mt03-v26-activation/window_v26.py` (local, not committed; stages `inspect`, `backup`,
`rehearse`, `apply`, `check`), reusing the section 6 maintenance helpers. Details in the Migration Log.

1. Merged `mt03-final-completion` into `ronald` (`74c1f49`) after stopping the verified launcher tree.
2. `inspect` (read-only): empty migration plan; MT-03/MT-04 and v2.5 VERIFIED; v2.6 NOT_STARTED; actor 3 eligible.
3. `backup`: `wf11-mt03v26-20261204-001506-8eb0a584`, 0 integrity violations, no source writes during the dump.
4. `rehearse` on an independent named-pipe restore: provisioning (+1/+1/+2), preservation, integrity, no drift,
   launcher readiness and a 23-step functional HTTP smoke under the actual LOCAL settings (two earlier attempts
   stopped at the smoke's own expectations: the server refused with 409 and 404 instead of the listed codes; both are
   refusals and were accepted after review; nothing was written live).
5. `apply` on `ctug_workspace`: identical to the rehearsal; integrity 0 violations; drift clean.
6. `Start-CTUG-LAN.ps1 -Local -CheckOnly`: 21 of 21 LOCAL features; then `Start-CTUG-LAN.ps1 -Local`.
7. Read-only smoke (`check`, anonymous HTTP): provisioning VERIFIED, every readiness check clean, the real Technical
   Super Admin authorized exactly as the matrix states, all Access Control APIs 401 anonymously, no signing route,
   write counters unchanged. No login and no test record on `ctug_workspace`.

**Note for the live Technical Super Admin account.** It also holds Instructor, so Instructor bindings show
`own_role` and stay unchangeable by that account (WF-03.02). Student bindings, custom roles and overrides for
Student/Instructor accounts are available.

**Status.** Catalogue v2.6 provisioned and locally active (LOCAL mode only; extended by v2.7 in section 12). Independent catalogue review (v2.1–v2.6),
Human Approval and physical campus LAN acceptance remain pending.

## 12. Catalogue v2.7 activation (4 December 2026)

Owner approval: `docs/security/MT03_V2_7_Owner_Local_Development_Authorization_2026-12-04.md` and the owner's approval
of the six reported records (4 Dec 2026), local development only. No migration. Window script
`.local/mt03-v27-activation/window_v27.py` (local, not committed; stages `inspect`, `backup`, `rehearse`, `apply`,
`check`; the merged commit is passed explicitly), reusing the section 6 maintenance helpers. Details in the Migration Log.

1. Merged `mt03-tsa-ordinary-authority` into `ronald` (`a58a640`).
2. `inspect` (read-only, 08:02, launcher running): empty plan; MT-03/MT-04, v2.5 and v2.6 VERIFIED; v2.7 NOT_STARTED;
   actor 3 eligible; no Treasurer or SSG Advisor holders, so the appointment check enabled with v2.7 removes nobody's
   access.
3. The computer restarted at 10:37, which stopped the launcher; no process had to be stopped. `inspect` again at 10:46:
   unchanged, no other client.
4. `backup`: `wf11-mt03v27-20261204-104703-39512824`, 0 integrity violations, no source writes during the dump.
5. `rehearse` on an independent named-pipe restore: provisioning (+1 permission, +1 binding, +1 role, +3 receipts),
   preservation, integrity, no drift, readiness, the real Technical Super Admin's authorization matrix (every stored
   ordinary code changeable on Student, Instructor, Admin, Treasurer and SSG Advisor; governance refused; Technical
   Super Admin framework-only) and a 24-step functional HTTP smoke under the actual LOCAL settings: own-role and Admin
   grants and revokes, a custom role created, granted and assigned, a self Allow, a School Admin holder Deny, Deny
   precedence, a Treasurer decision and removal; self-appointment, Technical Super Admin and governance changes refused.
   First attempt.
6. `apply` on `ctug_workspace`: identical to the rehearsal; integrity 0 violations; drift clean.
7. `Start-CTUG-LAN.ps1 -Local -CheckOnly`: 22 of 22 LOCAL features; then `Start-CTUG-LAN.ps1 -Local` (127.0.0.1:8000
   and 127.0.0.1:5173).
8. Read-only smoke: `check` (provisioning VERIFIED ×4, readiness clean, write counters unchanged) and 16 anonymous HTTP
   probes (Access Control reads 401, writes 403, signing routes 404). No login and no test record on `ctug_workspace`.

**For the live Technical Super Admin account.** Its own roles (Admin, Instructor) are now manageable for ordinary
permissions (the section 11 note no longer applies); its Technical Super Admin role and every governance permission stay
read only. Registration review and account directory permissions take effect only for School Admin holders (Accounts
service rule; the UI says so).

**Status.** Catalogue v2.7 provisioned and locally active (LOCAL mode only). Independent catalogue review (v2.1–v2.7),
Human Approval and physical campus LAN acceptance remain pending.
