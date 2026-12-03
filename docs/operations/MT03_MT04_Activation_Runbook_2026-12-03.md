# MT-03 / MT-04 local activation runbook

3 December 2026. Owner-authorized for local development (`ctug_workspace`). Independent catalogue review stays OPEN.

**Prepared now**, on branch `mt03-mt04-activation`, without touching the shared launcher, the shared frontend or the
live database:

- The governance correction, the activation wiring and isolated tests.
- A read-only readiness inspection.
- A preliminary rehearsal on the newest existing encrypted archive.

**Needs a coordinated maintenance window:** everything that stops the launcher or writes to `ctug_workspace`.

## Readiness (read-only inspection, 3 Dec 2026)

- **Identity.** `ctug_workspace` on MySQL 8.4.13, server UUID `572f22ac-f59d-11f0-9fed-47ab84955e15`.
- **Migration ledger.** 43 entries and 46 tables.
- **Exact pending plan:** `signatures.0001_signatures`, then `clearance.0002_requirement_signoffs`. Prerequisites
  `clearance.0001` and `access_control.0005` are applied, and none of the new tables exist.
- **Provisioning targets.** Neither `access_control.roles.custom.manage` nor `clearance.signatures.self.manage` exists.
  Technical Super Admin holds exactly the six core governance codes, and there are no account overrides.
- **Provisioning actor:** account 3, the only active approved Admin without Technical Super Admin.

## Preliminary rehearsal (done; no window needed)

`.local/mt03-mt04-activation/maintenance_mt03_mt04.py preliminary` restored the AC-V06 archive (2 Dec 2026 03:13)
into a disposable named-pipe `mysqld` and replayed `academic.0008`/`0009` exactly as applied live (43 entries, 46
tables). It then applied both MT-04 migrations and ran the real provisioning command. Results:

- **Restore:** identical to the archive baseline, 0 integrity violations.
- **Migrations:**
  - The 46 existing tables are unchanged and the three new tables are empty.
  - `post_migrate` appended 3 content types and 12 framework model permissions, and every earlier row is
    byte-identical.
  - The ledger has 45 entries.
- **Provisioning:** `ACTIVATED`. It added +2 permissions, +4 bindings (Technical Super Admin custom roles; Instructor,
  Treasurer and Admin signatures) and +6 receipts with reason `permission_change`. Pre-existing rows are
  byte-identical.
- **Effective access:** Technical Super Admin holds the MT-03 code, every Instructor holds the signature code, and no
  Student context does.
- **Superuser check:** the corrected Django Superuser profile check accepts exactly the one extra binding.
- **Checks:** integrity 0 violations, Django check clean, no model drift, live server never contacted.

The only substitution: the provisioning command's loopback-host check accepted the identity-verified isolated pipe.
The live run uses the unmodified check.

## Maintenance window (to coordinate with the frontend agents)

1. **Pause.** Agree a pause; the frontend agents save their work. Stop only the verified CTU-G launcher processes:
   - read the PIDs and start times from `.local/ctug-dev/servers.json`;
   - stop with the launcher's own `Stop-Tree`, never by process name.
2. **Dependencies.**
   - Remove `frontend/node_modules/@tailwindcss/.node-vKmiMUub` once it is no longer locked.
   - Verify `frontend/node_modules` against the unchanged `package-lock.json` (all 173 non-optional packages
     matched on 2 Dec).
   - Run `npm ci` only if a mismatch remains.
   - Never link `node_modules` into a worktree.
3. **Merge.** Merge `mt03-mt04-activation` into `ronald`, or commit it on top. The tree must be clean for the
   maintenance script's exact-commit check.
4. **Back up and rehearse.**
   - Fresh encrypted backup (DPAPI, vault ACL checked), with the database quiet.
   - Independent restore and the full rehearsal on that fresh archive, using the same verification as the
     preliminary stage, plus an isolated smoke check of the five Access Control Management areas and My signature.
5. **Apply live:**
   - migrate the two targets;
   - `provision_access_control_mt03_mt04_local_dev --actor-account-id 3 --apply --confirm ctug_workspace:MT-03-MT-04:CUSTOM-ROLES-AND-SIGNATURES`;
   - verify against the rehearsal.
6. **Restart.** Restart with `Start-CTUG-LAN.ps1 -Local`. The registry now enables `mt03.access_control_management`
   and `mt04.signatures` in LOCAL mode only.
7. **Read-only live smoke.** No test roles, no account changes, no signatures:
   - Technical Super Admin GETs for the five areas;
   - an Instructor's empty signature overview is 200;
   - a Student is 403;
   - anonymous requests are 401.
8. **Record.** Update the Migration Log, Workflow Catalogue and Test Results.

## What the activation enables (LOCAL mode only)

- **WF-03.01:** School Admin assignment.
- **WF-03.02:** role permissions, including writes.
- **WF-03.03/03.04:** Allow and Deny overrides.
- **MT-03:** custom roles, their assignment, and the read-only Permission Catalogue.
- **MT-04:** My signature.

Each is behind its own process-only marker and server authorization. Permission grants refuse until the delegation
proposal (`docs/security/MT03_Delegation_Provisioning_Proposal_2026-12-03.md`) is separately approved and provisioned.

**Not enabled:**
- ordinary-role assignment and appointment evidence (D-100/D-110/D-111);
- WF-03.05/03.06;
- the clearance signing switch (no route before WF-06.03);
- any LAN or production mode.

## Known limitation (unchanged safeguard)

The registration-review release and rollback tools (P3B snapshot, P3D transition, P4 release, P3C/P3E reports) accept
only the two registration services and the exact six-code governance profile. `ctug_workspace` has had five services
since the 26 Nov 2026 WF-11 provisioning, so these tools already refuse there (fail closed). MT-03/MT-04 provisioning
adds rows outside their scope as well. They are not modified; P4 compensation was already refused while the governance
profile exists.
