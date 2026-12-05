// Invoked phase by phase by backend/scripts/verify_mt03_v27_live.py, never a development server.
// Real browser -> Vite -> Django live server -> disposable MySQL. No API response is mocked: every change goes through
// the real UI; real API requests from the signed-in session only confirm what the server now refuses or allows.
// Prints one JSON line (the phase results) as its last output line.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { chromium } from 'playwright-core';

const backend = process.env.CTUG_ACR_BACKEND || '';
const database = process.env.CTUG_ACR_DATABASE || '';
const run = process.env.CTUG_ACR_RUN || '';
const phase = process.env.CTUG_ACR_PHASE || '';
const PASSWORD = process.env.CTUG_ACR_PASSWORD || '';
const DATA = JSON.parse(process.env.CTUG_ACR_DATA || '{}');
const EVIDENCE = process.env.CTUG_ACR_EVIDENCE || '';
assert.match(backend, /^http:\/\/127\.0\.0\.1:[0-9]+$/);
assert.match(database, /^test_ctug_registration_[0-9a-f]{16}$/);
assert.match(run, /^[0-9a-f]{32}$/);
const probe = await (await fetch(`${backend}/__acr__/probe/`)).json();
assert.deepEqual(probe, { database, run_id: run }); // fail closed unless this is the disposable database of this run

const TECHNICAL = 'Technical Super Admin';
const C = DATA.codes;
const RP = '/api/v1/admin/role-permissions/';
const FLAGS = ['ROLE_ASSIGNMENT', 'WF0302_ROLE_PERMISSIONS', 'WF0303_ACCOUNT_GRANTS', 'WF0304_ACCOUNT_RESTRICTIONS',
  'CUSTOM_ROLES', 'PERMISSION_CATALOGUE', 'SIGNATURES', 'ORDINARY_ROLE_ASSIGNMENT', 'ACCOUNT_DIRECTORY'];

const listener = createServer();
await new Promise((resolve) => listener.listen(0, '127.0.0.1', resolve));
const port = listener.address().port;
await new Promise((resolve) => listener.close(resolve));
const origin = `http://127.0.0.1:${port}`;
const viteEnv = { ...process.env, CTUG_API_TARGET: backend };
for (const flag of FLAGS) viteEnv[`VITE_WORKSPACE_${flag}_ENABLED`] = '1';
const server = spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', String(port), '--strictPort'],
  { env: viteEnv, windowsHide: true, stdio: 'ignore' });

const results = { phase };
let browser;
async function evidence(page, name) {
  if (!EVIDENCE) return;
  mkdirSync(EVIDENCE, { recursive: true });
  await page.emulateMedia({ reducedMotion: 'reduce' }); // settled layout in full-page captures (UI-08)
  await page.mouse.move(1, 1);
  await page.evaluate(() => { if (document.activeElement instanceof HTMLElement) document.activeElement.blur(); window.scrollTo(0, 0); });
  await page.waitForFunction(() => document.getAnimations().length === 0 && window.scrollY === 0);
  await page.screenshot({ path: join(EVIDENCE, `${name}.jpg`), type: 'jpeg', quality: 75, fullPage: true });
}
async function session(schoolId, roleName = null) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 } });
  const page = await context.newPage();
  page.setDefaultTimeout(20000);
  page.setDefaultNavigationTimeout(30000);
  await page.route('**/*', (route) => (new URL(route.request().url()).origin === origin ? route.continue() : route.abort()));
  await page.goto(`${origin}/`);
  await page.getByLabel('CTU-G ID', { exact: true }).fill(schoolId);
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign In', exact: true }).last().click();
  await page.waitForURL(/\/dashboard/);
  if (roleName) await switchRole(page, roleName);
  return { context, page };
}
async function switchRole(page, roleName) {
  const selector = page.getByLabel('Active role');
  await selector.waitFor();
  if ((await selector.locator('option:checked').innerText()).trim() === roleName) return;
  await selector.selectOption({ label: roleName });
  await page.waitForFunction((name) => {
    const select = document.getElementById('workspace-role-context');
    return select instanceof HTMLSelectElement && !select.disabled && select.selectedOptions[0]?.textContent?.trim() === name;
  }, roleName);
  await page.getByRole('heading', { name: 'Dashboard', level: 1 }).waitFor();
}
async function api(page, method, path, body) {
  return page.evaluate(async ({ method: m, path: p, body: b }) => {
    const headers = { Accept: 'application/json' };
    if (m !== 'GET') {
      const token = (await (await fetch('/api/v1/auth/csrf/', { credentials: 'same-origin' })).json()).csrfToken;
      Object.assign(headers, { 'Content-Type': 'application/json', 'X-CSRFToken': token });
    }
    const reply = await fetch(p, { method: m, credentials: 'same-origin', headers, body: b === undefined ? undefined : JSON.stringify(b) });
    let data = null;
    try { data = await reply.json(); } catch { /* status only */ }
    return { status: reply.status, body: data };
  }, { method, path, body });
}
const status = (page, text) => page.getByRole('status').filter({ hasText: text }).first().waitFor();
async function openModule(page) {
  await page.getByRole('link', { name: /Access control management/ }).click();
  await page.getByRole('heading', { name: 'Access control management', level: 1 }).waitFor();
  await page.getByRole('tablist', { name: 'Access control management', exact: true })
    .getByRole('tab', { name: 'Roles', exact: true }).waitFor();
}
async function openTab(page, name) {
  await page.getByRole('tab', { name, exact: true }).click();
  await page.getByRole('heading', { name, level: 2 }).waitFor();
}
async function selectRolePermissions(page, roleName) {
  if (!(await page.getByRole('heading', { name: 'Role permission assignments', level: 2 }).count())) await openTab(page, 'Role permissions');
  await page.getByRole('combobox', { name: 'Role', exact: true }).selectOption(String(DATA.roles[roleName]));
  await page.getByRole('heading', { name: roleName, level: 3 }).waitFor();
}
/** One role-permission change through the confirmation (affected-account acknowledgement when shown). */
async function rolePermission(page, roleName, code, action, reason = 'permission_change') {
  await selectRolePermissions(page, roleName);
  await page.getByRole('button', { name: `${action === 'grant' ? 'Grant' : 'Revoke'} ${code}`, exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.waitFor();
  const ack = dialog.getByRole('checkbox', { name: /I understand this changes access/ });
  if (await ack.count()) {
    assert.equal(await dialog.getByRole('button', { name: 'Confirm change' }).isDisabled(), true); // acknowledgement first
    await ack.check();
  }
  await dialog.getByRole('combobox', { name: /Reason/ }).selectOption(reason);
  await dialog.getByRole('button', { name: 'Confirm change' }).click();
  await status(page, `(${code}).`);
}
async function overridesFor(page, tab, schoolId) {
  await page.goto(`${origin}/dashboard?view=access-control&tab=overrides`);
  await page.getByRole('tab', { name: tab, exact: true }).click();
  await page.getByLabel('CTU-G ID prefix').fill(schoolId);
  await page.getByRole('button', { name: 'Find account' }).click();
  await page.getByRole('button', { name: new RegExp(`^${schoolId} · `) }).click();
}
const grantRow = (page, code) => page.getByRole('list', { name: 'Account permissions' }).getByRole('listitem').filter({ hasText: code });
async function allow(page, schoolId, code, roleName) {
  await overridesFor(page, 'Allow (Grant)', schoolId);
  const row = grantRow(page, code);
  await row.getByRole('combobox', { name: `Grant context for ${code}` }).selectOption({ label: roleName });
  await row.getByRole('button', { name: 'Grant', exact: true }).click();
  const dialog = page.getByRole('dialog');
  assert.match(await dialog.innerText(), new RegExp(`${roleName} role context[\\s\\S]*Deny for this permission still takes precedence`));
  await dialog.getByRole('combobox', { name: /Reason/ }).selectOption('permission_change');
  await dialog.getByRole('button', { name: 'Confirm Grant' }).click();
  await status(page, `(${code}) in the selected role context.`);
  assert.match(await grantRow(page, code).innerText(), new RegExp(`Effective: allowed by an individual Grant in the ${roleName} context`));
}
const ACTIONS = { 'Deny': 'Deny permission', 'Revoke Grant': 'Revoke individual Grant', 'Remove Deny': 'Remove Deny' };
async function restrict(page, schoolId, code, button, reason) {
  await overridesFor(page, 'Deny and revoke', schoolId);
  const row = page.getByRole('list', { name: 'Individual restrictions' }).getByRole('listitem').filter({ hasText: code });
  await row.getByRole('button', { name: button, exact: true }).click();
  await page.getByRole('dialog').getByRole('combobox', { name: /Reason/ }).selectOption(reason);
  await page.getByRole('dialog').getByRole('button', { name: 'Confirm' }).click();
  await status(page, `${ACTIONS[button]} completed for ${code}.`);
}
async function signatureMenu(page, schoolId) {
  await page.getByRole('button', { name: new RegExp(`Account menu for ${schoolId}`) }).click();
  const count = await page.getByRole('menuitem', { name: /My signature/ }).count();
  await page.keyboard.press('Escape');
  return count;
}
async function customRoles(page) {
  await openTab(page, 'Role assignments');
  await page.getByRole('tab', { name: 'Custom roles', exact: true }).click();
  await page.getByRole('table', { name: 'Accounts and custom roles' }).waitFor();
}
async function ordinaryRow(page, schoolId) {
  await openTab(page, 'Role assignments');
  await page.getByRole('tab', { name: 'Ordinary roles', exact: true }).click();
  await page.getByLabel('CTU-G ID or name').fill(schoolId);
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  const row = page.getByRole('list', { name: 'Ordinary-role assignments' }).getByRole('listitem').filter({ hasText: `CTU-G ID ${schoolId}` });
  await row.or(page.getByText('No eligible accounts to show.')).first().waitFor();
  return (await row.count()) ? row : null;
}

// ---- Scenarios 1, 2, 4, 5 -------------------------------------------------------------------------------------
async function tsaRoles() {
  const { page, context } = await session(DATA.technical, TECHNICAL);
  await openModule(page);
  // 1: create, then edit, the custom role.
  await page.getByRole('button', { name: 'Create custom role' }).click();
  await page.getByLabel('Role name', { exact: true }).fill(DATA.custom_role);
  await page.getByLabel('Description', { exact: true }).fill('OJT coordination (synthetic v2.7 acceptance role)');
  await page.getByRole('button', { name: 'Continue' }).click();
  await page.getByRole('button', { name: 'Create role' }).click();
  await status(page, `Custom role ${DATA.custom_role} was created with no permissions.`);
  await page.getByRole('button', { name: `Edit ${DATA.custom_role}`, exact: true }).click();
  await page.getByLabel('Description', { exact: true }).fill('On-the-job training coordination (synthetic v2.7 acceptance role)');
  await page.getByRole('button', { name: 'Continue' }).click();
  await page.getByRole('button', { name: 'Save changes' }).click();
  await status(page, `Custom role ${DATA.custom_role} was updated.`);
  assert.equal(await page.getByRole('button', { name: `Delete ${DATA.custom_role}` }).count(), 0); // active: no Delete
  await evidence(page, 'v27-01-custom-role-created-and-edited');
  const listed = await api(page, 'GET', '/api/v1/admin/access-control/roles/?kind=custom');
  DATA.roles[DATA.custom_role] = listed.body.results.find((r) => r.role_name === DATA.custom_role).role_id;
  results.custom_role_id = DATA.roles[DATA.custom_role];

  // 2: ordinary permissions of three services. Protected ones sit in a separate section with no action.
  for (const code of [C.signature, C.fees, C.catalogue]) await rolePermission(page, DATA.custom_role, code, 'grant');
  // The Accounts services' own School Admin rule is stated, not hidden behind an apparently working grant.
  assert.match(await page.getByRole('list', { name: 'Accounts permissions' }).getByRole('listitem').filter({ hasText: C.directory }).innerText(),
    /Works only for School Admin holders/);
  await page.getByText(/^Protected and unavailable permissions/).click();
  const guarded = page.getByRole('list', { name: 'Access Control protected permissions' });
  await guarded.waitFor();
  assert.equal(await guarded.getByRole('button').count(), 0);
  assert.match(await guarded.innerText(), /Governance · Protected/);
  assert.match(await page.getByRole('list', { name: 'Clearance Management protected permissions' }).innerText(), /Blocked/);
  assert.doesNotMatch(await page.locator('main').innerText(), /approved delegation|never delegable|Not delegable|delegation scope/i); // no v2.6 wording
  await evidence(page, 'v27-02-ojt-coordinator-permissions');

  // 4: Instructor, held by the acting account (two holders: acknowledgement required).
  await rolePermission(page, 'Instructor', C.messages, 'grant');
  await evidence(page, 'v27-03-instructor-held-role-granted');
  await rolePermission(page, 'Instructor', C.messages, 'revoke', 'access_review');
  // 5: other predefined roles.
  await rolePermission(page, 'Student', C.assignments, 'grant');
  await rolePermission(page, 'Student', C.assignments, 'revoke', 'correction');
  await rolePermission(page, 'Admin', C.messages, 'grant');
  await rolePermission(page, 'Admin', C.messages, 'revoke', 'correction');

  // ACM-01 view: holders and permissions of the role.
  await openTab(page, 'Roles');
  await page.getByRole('button', { name: `View ${DATA.custom_role}`, exact: true }).click();
  const view = page.getByRole('dialog');
  await view.getByText('Active permissions (3)').waitFor();
  await view.getByText('Assigned accounts (0)').waitFor();
  await evidence(page, 'v27-04-role-view');
  await context.close();
}

// ---- Scenario 3 (assign) ---------------------------------------------------------------------------------------
async function tsaAssign() {
  const { page, context } = await session(DATA.technical, TECHNICAL);
  await openModule(page);
  await customRoles(page);
  await page.getByRole('button', { name: `Manage custom roles for CTU-G ID ${DATA.member}` }).click();
  await page.getByRole('button', { name: `Assign ${DATA.custom_role}` }).click();
  await page.getByRole('button', { name: 'Assign role' }).click();
  await status(page, `${DATA.custom_role} was assigned to Lia Member.`);
  // The acting account itself, last: a self-assignment ends every session, this one included.
  await page.getByRole('button', { name: `Manage custom roles for CTU-G ID ${DATA.technical}` }).click();
  await page.getByRole('button', { name: `Assign ${DATA.custom_role}` }).click();
  assert.match(await page.getByRole('dialog').innerText(), /This is your own account/);
  await evidence(page, 'v27-05-self-assignment-confirmation');
  await page.getByRole('button', { name: 'Assign role' }).click();
  const deadline = Date.now() + 15000;
  while (true) { // the server ends this session; the browser context's cookies are reused for the check
    const reply = await context.request.get(`${origin}/api/v1/auth/session/`);
    if (reply.ok() && (await reply.json()).authenticated === false) break;
    if (Date.now() > deadline) throw new Error('The self-assignment did not end the acting session.');
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  results.self_session_ended = true;
  await context.close();
}

// ---- Member checks: Signature Management and the Account Directory through managed permissions ---------------
async function member(expected, shot) {
  const { page, context } = await session(DATA.member, DATA.custom_role);
  assert.equal(await signatureMenu(page, DATA.member), expected.signature ? 1 : 0);
  await page.goto(`${origin}/dashboard?view=my-signature`);
  if (expected.signature) await page.getByRole('heading', { name: 'My signature', level: 1 }).waitFor();
  else await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
  assert.equal((await api(page, 'GET', '/api/v1/signatures/me/')).status, expected.signature ? 200 : 403);
  await evidence(page, shot);
  await switchRole(page, 'Student'); // role context still applies
  assert.equal((await api(page, 'GET', '/api/v1/signatures/me/')).status, 403);
  results.member = expected;
  await context.close();
}

async function memberGone() {
  const { page, context } = await session(DATA.member);
  const options = await page.getByLabel('Active role').locator('option').allInnerTexts();
  assert.ok(!options.map((o) => o.trim()).includes(DATA.custom_role));
  assert.equal(await signatureMenu(page, DATA.member), 0);
  assert.equal((await api(page, 'GET', '/api/v1/signatures/me/')).status, 403);
  await evidence(page, 'v27-16-custom-role-revoked');
  await context.close();
}

// ---- Scenario 6: overrides on the acting account --------------------------------------------------------------
/** Account Directory (School Admin context): the directory follows the managed permission and Explicit Deny. */
async function directory(page, expected, shot) {
  await page.goto(`${origin}/dashboard`);
  await switchRole(page, 'School Admin'); // the selector's label for the Admin role
  assert.equal((await api(page, 'GET', '/api/v1/admin/school-accounts/')).status, expected ? 200 : 403);
  await page.goto(`${origin}/dashboard?view=account-directory`);
  if (expected) await page.getByRole('tablist', { name: 'Account categories' }).waitFor();
  else await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
  await evidence(page, shot);
}
async function tsaSelf() {
  const { page, context } = await session(DATA.technical, TECHNICAL);
  await allow(page, DATA.technical, C.messages, 'Instructor');
  await evidence(page, 'v27-07-self-allow');
  await restrict(page, DATA.technical, C.directory, 'Deny', 'policy_enforcement');
  assert.match(await page.getByRole('list', { name: 'Individual restrictions' }).getByRole('listitem').filter({ hasText: C.directory }).innerText(),
    /Effective: denied in every role context/);
  await evidence(page, 'v27-08-self-deny');
  await directory(page, false, 'v27-08b-account-directory-denied');
  await context.close();
}

// ---- Scenarios 7 and 8 ------------------------------------------------------------------------------------------
async function tsaOverrides() {
  const { page, context } = await session(DATA.technical, TECHNICAL);
  await allow(page, DATA.school_admin, C.messages, 'Admin');                 // a School Admin holder
  await allow(page, DATA.member, C.assignments, 'Student');
  await restrict(page, DATA.member, C.signature, 'Deny', 'policy_enforcement'); // over the custom role's grant
  await overridesFor(page, 'Allow (Grant)', DATA.member);
  assert.match(await grantRow(page, C.signature).innerText(), /Effective: denied in every role context\. An explicit Deny wins/);
  await evidence(page, 'v27-09-deny-precedence');
  await context.close();
}

// ---- Scenario 9 -------------------------------------------------------------------------------------------------
async function tsaRestore() {
  const { page, context } = await session(DATA.technical, TECHNICAL);
  await restrict(page, DATA.member, C.signature, 'Remove Deny', 'correction');
  await restrict(page, DATA.member, C.assignments, 'Revoke Grant', 'access_review');
  await restrict(page, DATA.technical, C.directory, 'Remove Deny', 'correction');
  await restrict(page, DATA.technical, C.messages, 'Revoke Grant', 'access_review');
  await overridesFor(page, 'Allow (Grant)', DATA.member);
  assert.match(await grantRow(page, C.signature).innerText(), new RegExp(`Inherited from role permissions: ${DATA.custom_role}\\.`));
  await evidence(page, 'v27-11-inherited-access-restored');
  await directory(page, true, 'v27-11b-account-directory-restored');
  await context.close();
}

// ---- Scenario 10 ------------------------------------------------------------------------------------------------
async function tsaNew() {
  const { page, context } = await session(DATA.technical, TECHNICAL);
  await openModule(page);
  await selectRolePermissions(page, DATA.custom_role);
  const announcements = page.getByRole('list', { name: /^Announcements permissions$/i });
  await announcements.waitFor();
  assert.equal(await announcements.getByRole('button', { name: `Grant ${C.new}`, exact: true }).count(), 1);
  await rolePermission(page, DATA.custom_role, C.new, 'grant'); // two holders now: acknowledgement
  await evidence(page, 'v27-13-new-permission-granted');
  await openTab(page, 'Permission catalogue');
  await page.getByLabel('Search permissions', { exact: true }).fill(C.new);
  const row = page.getByRole('table', { name: 'Permission catalogue' }).getByRole('row').filter({ hasText: C.new });
  await row.waitFor();
  assert.match(await row.innerText(), /Ordinary/);
  assert.match(await row.innerText(), new RegExp(DATA.custom_role));
  await evidence(page, 'v27-14-catalogue');
  await context.close();
}

// ---- Scenario 11 ------------------------------------------------------------------------------------------------
async function appoint(page, schoolId, role) {
  const row = await ordinaryRow(page, schoolId);
  assert.ok(row, schoolId);
  await row.getByRole('button', { name: `Appoint ${role}`, exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('button', { name: 'Confirm change' }).click();
  await dialog.getByRole('alert').waitFor(); // the decision needs the confirmation and a reason
  await dialog.getByRole('checkbox', { name: /recorded as my appointment decision, not as independent verification/ }).check();
  await dialog.getByRole('combobox', { name: /Reason/ }).selectOption('assignment_change');
  await dialog.getByRole('button', { name: 'Confirm change' }).click();
  await status(page, `${role} assigned to`);
}
async function tsaAppoint() {
  const { page, context } = await session(DATA.technical, TECHNICAL);
  await openModule(page);
  const own = await ordinaryRow(page, DATA.technical);
  if (own) assert.equal(await own.getByRole('button').count(), 0); // never the acting account
  results.own_account_listed = own !== null;
  await appoint(page, DATA.candidate, 'Treasurer');
  await evidence(page, 'v27-12-treasurer-appointed');
  await appoint(page, DATA.instructor, 'SSG Advisor');
  await rolePermission(page, 'Treasurer', C.messages, 'grant');
  await context.close();
}

// ---- Scenario 12 ------------------------------------------------------------------------------------------------
async function tsaProtected() {
  const { page, context } = await session(DATA.technical, TECHNICAL);
  const P = DATA.permission_ids;
  const R = DATA.roles;
  const refusals = {
    governance_role_grant: await api(page, 'POST', `${RP}roles/${R.Instructor}/permissions/${P[C.governance]}/grant/`,
      { expected_active: false, reason: 'permission_change' }),
    own_authority_revoke: await api(page, 'POST', `${RP}roles/${R[TECHNICAL]}/permissions/${P[C.role_manage]}/revoke/`,
      { expected_active: true, reason: 'permission_change' }),
    framework_role_grant: await api(page, 'POST', `${RP}roles/${R[TECHNICAL]}/permissions/${P[C.messages]}/grant/`,
      { expected_active: false, reason: 'permission_change' }),
    blocked_role_grant: await api(page, 'POST', `${RP}roles/${R[DATA.custom_role]}/permissions/${P[C.blocked]}/grant/`,
      { expected_active: false, reason: 'permission_change' }),
    governance_allow: await api(page, 'POST', `/api/v1/admin/account-grants/accounts/${DATA.ids.member}/grants/${P[C.governance]}/`,
      { role_id: R.Student, expected_active: false, reason: 'permission_change' }),
    governance_self_deny: await api(page, 'POST', `/api/v1/admin/account-restrictions/accounts/${DATA.ids.technical}/overrides/${P[C.role_manage]}/`,
      { action: 'deny', expected_effect: null, expected_scope_role_id: null, reason: 'policy_enforcement' }),
    technical_role_as_custom: await api(page, 'POST', `/api/v1/admin/access-control/custom-role-assignments/${DATA.ids.member}/${R[TECHNICAL]}/assign/`,
      { expected_present: false, reason: 'assignment_change' }),
    self_appointment: await api(page, 'POST', `/api/v1/admin/role-assignments/${DATA.ids.technical}/ordinary/treasurer/assign/`,
      { expected_present: false, appointment_confirmed: true, reason: 'assignment_change' }),
  };
  for (const [name, reply] of Object.entries(refusals)) {
    assert.ok([400, 403, 404, 409].includes(reply.status), `${name}: ${reply.status}`);
  }
  for (const name of ['governance_role_grant', 'own_authority_revoke', 'framework_role_grant', 'blocked_role_grant', 'governance_allow',
    'governance_self_deny']) assert.equal(refusals[name].status, 403, name);
  results.refusals = Object.fromEntries(Object.entries(refusals).map(([name, reply]) => [name, reply.status]));
  // The UI offers no change on the framework-only role.
  await openModule(page);
  await selectRolePermissions(page, TECHNICAL);
  await page.getByRole('list', { name: 'Access Control permissions' }).or(page.getByText(/^Protected and unavailable permissions/)).first().waitFor();
  assert.equal(await page.getByRole('button', { name: /^(Grant|Revoke) [a-z_]+\./ }).count(), 0);
  await evidence(page, 'v27-15-framework-role-read-only');
  await context.close();
}

// ---- Scenario 3 (revoke) and the end of 11 ---------------------------------------------------------------------
async function tsaCleanup() {
  const { page, context } = await session(DATA.technical, TECHNICAL);
  await openModule(page);
  const row = await ordinaryRow(page, DATA.candidate);
  assert.ok(row);
  await row.getByRole('button', { name: 'Remove Treasurer', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Confirm change' }).click();
  await status(page, 'Treasurer removed from');
  await customRoles(page);
  await page.getByRole('button', { name: `Manage custom roles for CTU-G ID ${DATA.member}` }).click();
  await page.getByRole('button', { name: `Revoke ${DATA.custom_role}` }).click();
  await page.getByRole('button', { name: 'Revoke role' }).click();
  await status(page, `${DATA.custom_role} was revoked from Lia Member.`);
  await context.close();
}

const PHASES = {
  'tsa-roles': tsaRoles,
  'tsa-assign': tsaAssign,
  'member-access': () => member({ signature: true }, 'v27-06-member-signature'),
  'tsa-self': tsaSelf,
  'tsa-overrides': tsaOverrides,
  'member-denied': () => member({ signature: false }, 'v27-10-member-denied'),
  'tsa-restore': tsaRestore,
  'member-restored': () => member({ signature: true }, 'v27-11c-member-restored'),
  'tsa-new': tsaNew,
  'tsa-appoint': tsaAppoint,
  'tsa-protected': tsaProtected,
  'tsa-cleanup': tsaCleanup,
  'member-gone': memberGone,
};
try {
  const deadline = Date.now() + 30000;
  while (true) {
    try { if ((await fetch(origin)).ok) break; } catch { /* startup */ }
    if (Date.now() >= deadline || server.exitCode !== null) throw new Error('Vite did not start.');
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  browser = await chromium.launch({ headless: true,
    ...(process.env.PLAYWRIGHT_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH }
      : { channel: process.env.CTUG_TEST_BROWSER_CHANNEL || (process.platform === 'win32' ? 'msedge' : 'chromium') }) });
  assert.ok(PHASES[phase], `unknown phase ${phase}`);
  await PHASES[phase]();
  console.log(JSON.stringify(results));
} finally {
  await browser?.close();
  server.kill();
}
