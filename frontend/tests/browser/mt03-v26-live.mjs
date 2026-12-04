// Invoked phase by phase by backend/scripts/verify_mt03_v26_live.py, never a development server.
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

const RP = '/api/v1/admin/role-permissions/';
const FLAGS = ['ROLE_ASSIGNMENT', 'WF0302_ROLE_PERMISSIONS', 'WF0303_ACCOUNT_GRANTS', 'WF0304_ACCOUNT_RESTRICTIONS',
  'CUSTOM_ROLES', 'PERMISSION_CATALOGUE', 'SIGNATURES'];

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
async function selectRolePermissions(page, roleId, roleName) {
  await openTab(page, 'Role permissions');
  await page.getByRole('combobox', { name: 'Role', exact: true }).selectOption(String(roleId));
  await page.getByRole('heading', { name: roleName, level: 3 }).waitFor();
}
async function restrictionsFor(page) {
  await page.goto(`${origin}/dashboard?view=access-control&tab=overrides`);
  await page.getByRole('tab', { name: 'Deny and revoke', exact: true }).click();
  await page.getByLabel('CTU-G ID prefix').fill(DATA.member.slice(0, 6));
  await page.getByRole('button', { name: 'Find account' }).click();
  await page.getByRole('button', { name: new RegExp(DATA.member) }).click();
  return page.getByRole('list', { name: 'Individual restrictions' }).getByRole('listitem').filter({ hasText: DATA.manage });
}
async function signatureMenu(page) {
  await page.getByRole('button', { name: new RegExp(`Account menu for ${DATA.member}`) }).click();
  const count = await page.getByRole('menuitem', { name: /My signature/ }).count();
  await page.keyboard.press('Escape');
  return count;
}

// ---- Steps 1-3 ---------------------------------------------------------------------------------------------
async function tsaSetup() {
  const { page, context } = await session(DATA.technical, 'Technical Super Admin');
  await openModule(page);
  // Step 1: create the custom role (no permissions).
  await page.getByRole('button', { name: 'Create custom role' }).click();
  await page.getByLabel('Role name', { exact: true }).fill(DATA.custom_role);
  await page.getByLabel('Description', { exact: true }).fill('Records desk (synthetic v2.6 acceptance role)');
  await page.getByRole('button', { name: 'Continue' }).click();
  await page.getByRole('button', { name: 'Create role' }).click();
  await page.getByRole('status').filter({ hasText: `Custom role ${DATA.custom_role} was created with no permissions.` }).waitFor();
  await evidence(page, 'v26-01-custom-role-created');
  const roles = await api(page, 'GET', '/api/v1/admin/access-control/roles/?kind=custom');
  const desk = roles.body.results.find((r) => r.role_name === DATA.custom_role);
  assert.ok(desk && desk.active_permissions === 0);

  // Step 2: configure permissions. Unavailable actions carry the server's reason, never a bare "read only".
  await selectRolePermissions(page, desk.role_id, DATA.custom_role);
  // ACM-03: protected permissions are listed in their own expandable section, never offered for change.
  await page.getByText(/^Protected and unavailable permissions \(\d+\)$/).click();
  const accessList = page.getByRole('list', { name: 'Access Control protected permissions' });
  await accessList.waitFor();
  assert.equal(await accessList.getByRole('button').count(), 0);
  assert.match(await accessList.innerText(), /Protected governance permission: never changed here\./);
  const academic = page.getByRole('list', { name: 'Academic permissions' });
  assert.match(await academic.innerText(), /Outside the approved delegation scope\./); // School Admin-structural codes
  await page.getByRole('button', { name: `Grant ${DATA.manage}`, exact: true }).click();
  await page.getByRole('combobox', { name: /Reason/ }).selectOption('permission_change');
  await page.getByRole('button', { name: 'Confirm change' }).click();
  await page.getByRole('status').filter({ hasText: 'Granted ' }).filter({ hasText: `(${DATA.manage}).` }).waitFor();
  await evidence(page, 'v26-02-permission-granted');
  // Predefined roles: per-code eligibility and protections, as the UI shows them.
  const student = await api(page, 'GET', `${RP}roles/${DATA.student_role_id}/permissions/`);
  const byCode = Object.fromEntries(student.body.permissions.map((p) => [p.permission_code, p]));
  assert.deepEqual([byCode['academic.profile.self.read'].change_allowed, byCode['clearance.assignments.self.read'].restriction,
    byCode['academic.courses.manage'].restriction], [true, 'role_not_eligible', 'not_delegated']);
  await selectRolePermissions(page, DATA.student_role_id, 'Student');
  assert.match(await page.getByRole('list', { name: 'Clearance Management permissions' }).innerText(), /Not delegable for this role\./);
  await evidence(page, 'v26-03-student-role-permissions');
  const forced = await api(page, 'POST', `${RP}roles/${DATA.student_role_id}/permissions/${byCode['clearance.assignments.self.read'].permission_id}/grant/`,
    { expected_active: false, reason: 'permission_change' });
  assert.equal(forced.status, 403); // the server refuses what the UI does not offer

  // Step 3: assign the custom role to the Student account.
  await openTab(page, 'Role assignments');
  await page.getByRole('tab', { name: 'Custom roles', exact: true }).click();
  await page.getByRole('table', { name: 'Accounts and custom roles' }).waitFor();
  await page.getByRole('button', { name: `Manage custom roles for CTU-G ID ${DATA.member}` }).click();
  await page.getByRole('button', { name: `Assign ${DATA.custom_role}` }).click();
  await page.getByRole('button', { name: 'Assign role' }).click();
  await page.getByRole('status').filter({ hasText: `${DATA.custom_role} was assigned to Lia Member.` }).waitFor();
  await evidence(page, 'v26-04-custom-role-assigned');
  // The catalogue shows the delegation restriction of each code.
  await openTab(page, 'Permission catalogue');
  const catalogue = await page.getByRole('table', { name: 'Permission catalogue' }).innerText();
  assert.match(catalogue, /Delegable to Instructor, Student, custom roles/);
  assert.match(catalogue, /Not manageable: protected governance permission/);
  await evidence(page, 'v26-05-permission-catalogue');
  results.custom_role_id = desk.role_id;
  await context.close();
}

async function memberCanSign(expected, shot) {
  const { page, context } = await session(DATA.member, DATA.custom_role);
  assert.equal(await signatureMenu(page), expected ? 1 : 0);
  await page.goto(`${origin}/dashboard?view=my-signature`);
  if (expected) await page.getByRole('heading', { name: 'My signature', level: 1 }).waitFor();
  else await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
  assert.equal((await api(page, 'GET', '/api/v1/signatures/me/')).status, expected ? 200 : 403);
  await evidence(page, shot);
  await context.close();
  results.signature_access = expected;
}

async function tsaDeny() {
  const { page, context } = await session(DATA.technical, 'Technical Super Admin');
  const row = await restrictionsFor(page);
  await row.getByRole('button', { name: 'Deny' }).click();
  await page.getByRole('combobox', { name: /Reason/ }).selectOption('policy_enforcement');
  await page.getByRole('dialog').getByRole('button', { name: 'Confirm' }).click();
  await page.getByRole('status').filter({ hasText: `Deny permission completed for ${DATA.manage}.` }).waitFor();
  await evidence(page, 'v26-07-explicit-deny');
  await context.close();
}

async function tsaRemoveDeny() {
  const { page, context } = await session(DATA.technical, 'Technical Super Admin');
  const row = await restrictionsFor(page);
  await row.getByRole('button', { name: 'Remove Deny' }).click();
  await page.getByRole('combobox', { name: /Reason/ }).selectOption('correction');
  await page.getByRole('dialog').getByRole('button', { name: 'Confirm' }).click();
  await page.getByRole('status').filter({ hasText: `Remove Deny completed for ${DATA.manage}.` }).waitFor();
  await evidence(page, 'v26-09-deny-removed');
  await context.close();
}

async function tsaRevoke() {
  const { page, context } = await session(DATA.technical, 'Technical Super Admin');
  await openModule(page);
  await selectRolePermissions(page, DATA.custom_role_id, DATA.custom_role);
  await page.getByRole('button', { name: `Revoke ${DATA.manage}`, exact: true }).click();
  await page.getByRole('combobox', { name: /Reason/ }).selectOption('access_review');
  await page.getByRole('button', { name: 'Confirm change' }).click();
  await page.getByRole('status').filter({ hasText: 'Revoked ' }).filter({ hasText: `(${DATA.manage}).` }).waitFor();
  await evidence(page, 'v26-11-role-permission-revoked');
  await context.close();
}

const PHASES = {
  'tsa-setup': tsaSetup,
  'member-access': () => memberCanSign(true, 'v26-06-member-access'),
  'tsa-deny': tsaDeny,
  'member-denied': () => memberCanSign(false, 'v26-08-member-denied'),
  'tsa-remove-deny': tsaRemoveDeny,
  'member-restored': () => memberCanSign(true, 'v26-10-member-restored'),
  'tsa-revoke': tsaRevoke,
  'member-gone': () => memberCanSign(false, 'v26-12-capability-gone'),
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
