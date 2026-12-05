// Invoked phase by phase by backend/scripts/verify_mt03_mt04_live.py, never a development server.
// Real browser -> Vite -> Django live server -> disposable MySQL. No API response is mocked: every interaction goes
// through the real UI or a real API request from the signed-in browser session.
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

const ACM = '/api/v1/admin/access-control/';
const FLAGS = ['ROLE_ASSIGNMENT', 'WF0302_ROLE_PERMISSIONS', 'WF0303_ACCOUNT_GRANTS', 'WF0304_ACCOUNT_RESTRICTIONS',
  'WF0305_EFFECTIVE_ACCESS_INSPECT', 'CUSTOM_ROLES', 'PERMISSION_CATALOGUE', 'SIGNATURES'];
const TABS = ['Roles', 'Role assignments', 'Role permissions', 'Account overrides', 'Permission catalogue'];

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
  // A full-page capture re-runs the sidebar width transition (UI-08); reduced motion captures the settled layout.
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.mouse.move(1, 1); // no hover styling in the capture
  await page.evaluate(() => { if (document.activeElement instanceof HTMLElement) document.activeElement.blur(); });
  await page.waitForFunction(() => document.getAnimations().length === 0);
  await page.screenshot({ path: join(EVIDENCE, `${name}.jpg`), type: 'jpeg', quality: 75, fullPage: true });
}
async function session(schoolId, roleName = null) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 } });
  const page = await context.newPage();
  page.setDefaultTimeout(20000);
  page.setDefaultNavigationTimeout(30000);
  page.on('response', (reply) => {
    if (reply.status() === 429) process.stderr.write(`Rate limited during ${phase}: ${new URL(reply.url()).pathname}\n`);
  });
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
  await page.waitForFunction((name) => { // the server confirmed the switch (RoleContextSwitcher)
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
const main = (page) => page.locator('main').innerText();
async function openTab(page, name) {
  await page.getByRole('tab', { name, exact: true }).click();
  await page.getByRole('heading', { name, level: 2 }).waitFor();
}
async function draw(page) {
  const pad = page.getByRole('img', { name: /Signature drawing area/ });
  await pad.scrollIntoViewIfNeeded();
  const box = await pad.boundingBox();
  await page.mouse.move(box.x + box.width * 0.12, box.y + box.height * 0.6);
  await page.mouse.down();
  for (let i = 1; i <= 30; i++) await page.mouse.move(box.x + box.width * (0.12 + i * 0.025), box.y + box.height * (0.5 + 0.22 * Math.sin(i / 2.2)));
  await page.mouse.up();
  await page.getByRole('img', { name: 'Preview of the signature to save' }).waitFor();
}
async function upload(page) {
  await page.getByRole('tab', { name: 'Upload', exact: true }).click();
  const jpeg = await page.evaluate(() => {
    const c = document.createElement('canvas'); c.width = 520; c.height = 180;
    const x = c.getContext('2d'); x.fillStyle = '#f6f5ef'; x.fillRect(0, 0, 520, 180);
    x.strokeStyle = '#141414'; x.lineWidth = 5; x.lineCap = 'round';
    x.beginPath(); x.moveTo(40, 120); x.bezierCurveTo(140, 10, 230, 170, 330, 60); x.bezierCurveTo(380, 20, 430, 150, 490, 70); x.stroke();
    return c.toDataURL('image/jpeg', 0.92);
  });
  await page.getByLabel(/Signature image/).setInputFiles({ name: 'signature.jpg', mimeType: 'image/jpeg',
    buffer: Buffer.from(jpeg.split(',')[1], 'base64') });
  await page.getByRole('img', { name: 'Preview of the signature to save' }).waitFor();
}
async function confirmSave(page, label) {
  await page.getByRole('button', { name: label, exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: label, exact: true }).click();
}

// ---- Steps 1-5 ---------------------------------------------------------------------------------------------
async function tsaPhase() {
  const { page, context } = await session(DATA.accounts.technical, 'Technical Super Admin');
  const sidebar = (await page.locator('#workspace-sidebar').innerText()).toLowerCase();
  assert.ok(sidebar.includes('access control management') && !sidebar.includes('role permissions'), sidebar); // one item
  await page.getByRole('link', { name: /Access control management/ }).click();
  await page.getByRole('heading', { name: 'Access control management', level: 1 }).waitFor();
  // UI-09/UI-11: the shell's module navigation is a separate tablist, and the panel loads lazily, so wait for it.
  const managementTabs = page.getByRole('tablist', { name: 'Access control management', exact: true });
  await managementTabs.getByRole('tab', { name: 'Roles', exact: true }).waitFor();
  assert.deepEqual(await managementTabs.getByRole('tab').allInnerTexts(), TABS);
  // Step 2: every mini-feature loads real data.
  await page.getByRole('table', { name: 'Roles' }).waitFor();
  assert.match(await page.getByRole('table', { name: 'Roles' }).innerText(), /Technical Super Admin[\s\S]*System · Protected/);
  await evidence(page, 'mt03-01-roles');
  await openTab(page, 'Role assignments');
  assert.deepEqual(await page.getByRole('tablist', { name: 'Role assignment type' }).getByRole('tab').allInnerTexts(), ['School Admin', 'Custom roles']);
  await page.getByRole('heading', { name: 'School Admin assignments', level: 3 }).waitFor();
  await evidence(page, 'mt03-02-role-assignments');
  await openTab(page, 'Role permissions');
  await page.getByRole('combobox', { name: 'Role', exact: true }).waitFor();
  await evidence(page, 'mt03-03-role-permissions');
  await openTab(page, 'Account overrides');
  assert.deepEqual(await page.getByRole('tablist', { name: 'Account override type' }).getByRole('tab').allInnerTexts(), ['Allow (Grant)', 'Deny and revoke']);
  await evidence(page, 'mt03-04-account-overrides');
  await openTab(page, 'Permission catalogue');
  const catalogue = page.getByRole('table', { name: 'Permission catalogue' });
  await catalogue.waitFor();
  const catalogueText = await catalogue.innerText();
  assert.ok(catalogueText.includes(DATA.manage) && catalogueText.includes('Governance · Protected') && catalogueText.includes('Custom-role eligible'));
  assert.match(await main(page), /catalogue-v2\.4/);
  await evidence(page, 'mt03-05-permission-catalogue');

  // Step 3: create the permitted custom role (fixed reason; starts with no permissions).
  await openTab(page, 'Roles');
  await page.getByRole('button', { name: 'Create custom role' }).click();
  await page.getByLabel('Role name', { exact: true }).fill(DATA.custom_role);
  await page.getByLabel('Description', { exact: true }).fill('Library clearance desk (synthetic acceptance role)');
  await page.getByRole('button', { name: 'Continue' }).click();
  await page.getByRole('button', { name: 'Create role' }).click();
  await page.getByRole('status').filter({ hasText: `Custom role ${DATA.custom_role} was created with no permissions.` }).waitFor();
  const duplicate = await api(page, 'POST', `${ACM}roles/`, { role_name: 'library  clerk', description: 'Duplicate', reason: 'correction' });
  assert.deepEqual([duplicate.status, duplicate.body?.error?.reason], [409, 'role_exists']);
  const reserved = await api(page, 'POST', `${ACM}roles/`, { role_name: 'School-Admin', description: 'Impersonation', reason: 'correction' });
  assert.deepEqual([reserved.status, reserved.body?.error?.reason], [409, 'reserved_name']);
  await evidence(page, 'mt03-06-custom-role-created');
  const roles = await api(page, 'GET', `${ACM}roles/?kind=custom`);
  const clerk = roles.body.results.find((r) => r.role_name === DATA.custom_role);
  assert.ok(clerk && clerk.active_permissions === 0 && clerk.assigned_accounts === 0);

  // Step 4: give it one authorized ordinary permission; governance stays protected; then assign the account.
  await openTab(page, 'Role permissions');
  await page.getByRole('combobox', { name: 'Role', exact: true }).selectOption(String(clerk.role_id));
  await page.getByRole('heading', { name: DATA.custom_role, level: 3 }).waitFor();
  // ACM-03: protected permissions are listed in their own expandable section, never offered for change.
  await page.getByText(/^Protected and unavailable permissions \(\d+\)$/).click();
  const accessList = page.getByRole('list', { name: 'Access Control protected permissions' });
  await accessList.waitFor();
  assert.match(await accessList.innerText(), /Governance · Protected/);
  assert.equal(await accessList.getByRole('button').count(), 0); // no governance code can be granted to a custom role
  await page.getByRole('button', { name: `Grant ${DATA.manage}`, exact: true }).click();
  await page.getByRole('combobox', { name: /Reason/ }).selectOption('permission_change');
  await page.getByRole('button', { name: 'Confirm change' }).click();
  await page.getByRole('status').filter({ hasText: 'Granted ' }).filter({ hasText: `(${DATA.manage}).` }).waitFor();
  await evidence(page, 'mt03-07-permission-granted');
  const governance = await api(page, 'GET', `/api/v1/admin/role-permissions/roles/${clerk.role_id}/permissions/`);
  const blocked = governance.body.permissions.find((p) => p.permission_code === 'access_control.roles.custom.manage');
  assert.deepEqual([blocked.change_allowed, blocked.protection], [false, 'governance']);
  const forced = await api(page, 'POST', `/api/v1/admin/role-permissions/roles/${clerk.role_id}/permissions/${blocked.permission_id}/grant/`,
    { expected_active: false, reason: 'permission_change' });
  assert.ok(forced.status >= 400, `governance grant must be refused (got ${forced.status})`); // direct API, not only the UI

  await openTab(page, 'Role assignments');
  await page.getByRole('tab', { name: 'Custom roles', exact: true }).click();
  const table = page.getByRole('table', { name: 'Accounts and custom roles' });
  await table.waitFor();
  assert.deepEqual((await table.getByRole('columnheader').allInnerTexts()).map((h) => h.trim().toLowerCase()),
    ['ctu-g id', 'full name', 'assigned roles', 'status', 'actions']);
  await page.getByRole('button', { name: `Manage custom roles for CTU-G ID ${DATA.accounts.member}` }).click();
  await page.getByRole('button', { name: `Assign ${DATA.custom_role}` }).click();
  await page.getByRole('button', { name: 'Assign role' }).click();
  await page.getByRole('status').filter({ hasText: `${DATA.custom_role} was assigned to Lia Clerk.` }).waitFor();
  assert.match(await table.innerText(), new RegExp(`Custom: ${DATA.custom_role}`));
  await evidence(page, 'mt03-08-custom-role-assigned');
  const again = await api(page, 'POST', `${ACM}custom-role-assignments/${DATA.member_id}/${clerk.role_id}/assign/`,
    { expected_present: false, reason: 'assignment_change' });
  assert.equal(again.status, 409); // the expected state changed: nothing is assigned twice

  // Step 5: effective permissions through the WF-03.05 inspector (the server's evaluator).
  const effective = await api(page, 'GET', `/api/v1/admin/effective-access/accounts/${DATA.member_id}/roles/${clerk.role_id}/`);
  assert.equal(effective.status, 200);
  const granted = effective.body.permissions.filter((p) => p.effective).map((p) => p.permission_code);
  assert.deepEqual(granted, [DATA.manage]);
  results.effective_custom_role = granted;
  results.custom_role_id = clerk.role_id;
  await context.close();
}

// ---- Steps 6-8 ---------------------------------------------------------------------------------------------
async function memberPhase() {
  const { page, context } = await session(DATA.accounts.member);
  // As Student: no signature permission, so no menu item and the API refuses.
  assert.equal((await api(page, 'GET', '/api/v1/signatures/me/')).status, 403);
  await switchRole(page, DATA.custom_role);
  await page.getByRole('button', { name: new RegExp(`Account menu for ${DATA.accounts.member}`) }).click();
  await page.getByRole('menuitem', { name: /My signature/ }).click();
  await page.getByRole('heading', { name: 'My signature', level: 1 }).waitFor();
  await page.getByRole('heading', { name: 'Add your signature' }).waitFor();
  // Step 7: configure (draw) and replace (upload).
  await draw(page);
  await confirmSave(page, 'Save signature');
  await page.getByRole('status').filter({ hasText: 'Your signature was saved.' }).waitFor();
  await page.getByRole('img', { name: 'Your current signature, version 1' }).waitFor();
  await page.waitForFunction(() => [...document.images].some((img) => img.alt.startsWith('Your current signature') && img.complete && img.naturalWidth > 0));
  await evidence(page, 'mt04-01-signature-saved');
  await upload(page);
  await confirmSave(page, 'Replace signature');
  await page.getByRole('status').filter({ hasText: /replaced/ }).waitFor();
  await page.getByRole('img', { name: 'Your current signature, version 2' }).waitFor();
  // Step 8: history preserved, both versions viewable by their owner only.
  const history = page.getByRole('table', { name: 'Signature versions' });
  assert.equal(await history.locator('tbody tr').count(), 2);
  assert.match(await history.innerText(), /v2[\s\S]*Uploaded[\s\S]*Active[\s\S]*v1[\s\S]*Drawn[\s\S]*Inactive/);
  await evidence(page, 'mt04-02-signature-replaced-history');
  const overview = await api(page, 'GET', '/api/v1/signatures/me/');
  const old = overview.body.history.find((v) => v.version === 1);
  const image = await page.evaluate(async (id) => {
    const reply = await fetch(`/api/v1/signatures/me/${id}/image/`, { credentials: 'same-origin' });
    return { status: reply.status, type: reply.headers.get('content-type'), cache: reply.headers.get('cache-control'),
      csp: reply.headers.get('content-security-policy'), bytes: (await reply.arrayBuffer()).byteLength };
  }, old.signature_id);
  assert.equal(image.status, 200);
  assert.equal(image.type, 'image/png');
  assert.match(image.cache, /no-store/);
  assert.match(image.csp, /sandbox/);
  // Unauthorized: the custom role grants no administration.
  assert.equal((await api(page, 'GET', `${ACM}roles/`)).status, 403);
  assert.equal((await api(page, 'POST', `${ACM}roles/`, { role_name: 'Escalation', description: 'Not allowed', reason: 'correction' })).status, 403);
  results.member_versions = overview.body.history.map((v) => [v.version, v.is_active]);
  results.image_headers = image;
  await context.close();
}

async function instructorSavePhase() {
  const { page, context } = await session(DATA.accounts.instructor);
  await page.goto(`${origin}/dashboard?view=my-signature`);
  await page.getByRole('heading', { name: 'Add your signature' }).waitFor();
  await draw(page);
  await confirmSave(page, 'Save signature');
  await page.getByRole('status').filter({ hasText: 'Your signature was saved.' }).waitFor();
  // Another account's version is not found, never shown.
  assert.equal((await api(page, 'GET', `/api/v1/signatures/me/${DATA.member_signature_id}/image/`)).status, 404);
  // Step 10: no HTTP signing route exists before WF-06.03.
  for (const path of [`/api/v1/clearance/requirements/${DATA.requirement_id}/sign/`, '/api/v1/signatures/sign/',
    `/api/v1/signatures/me/sign/`]) {
    const reply = await api(page, 'POST', path, { requirement_id: DATA.requirement_id, confirmed: true });
    assert.ok([404, 405].includes(reply.status), `${path} ${reply.status}`);
  }
  results.instructor = 'saved';
  await context.close();
}

async function instructorReplacePhase() {
  const { page, context } = await session(DATA.accounts.instructor);
  await page.goto(`${origin}/dashboard?view=my-signature`);
  await page.getByRole('img', { name: 'Your current signature, version 1' }).waitFor();
  await upload(page);
  await confirmSave(page, 'Replace signature');
  await page.getByRole('status').filter({ hasText: /previous version is kept for approvals/ }).waitFor();
  await evidence(page, 'mt04-03-signer-replaced-after-approval');
  results.instructor = 'replaced';
  await context.close();
}

// ---- Step 9 ------------------------------------------------------------------------------------------------
async function tsaDenyPhase() {
  const { page, context } = await session(DATA.accounts.technical, 'Technical Super Admin');
  await page.goto(`${origin}/dashboard?view=access-control&tab=overrides`);
  await page.getByRole('tab', { name: 'Deny and revoke', exact: true }).click();
  await page.getByLabel('CTU-G ID prefix').fill(DATA.accounts.member.slice(0, 6));
  await page.getByRole('button', { name: 'Find account' }).click();
  await page.getByRole('button', { name: new RegExp(DATA.accounts.member) }).click();
  const row = page.getByRole('listitem').filter({ hasText: DATA.manage });
  await row.getByRole('button', { name: 'Deny' }).click();
  await page.getByRole('combobox', { name: /Reason/ }).selectOption('policy_enforcement');
  await page.getByRole('dialog').getByRole('button', { name: 'Confirm' }).click();
  await page.getByRole('status').filter({ hasText: `Deny permission completed for ${DATA.manage}.` }).waitFor();
  await evidence(page, 'mt03-09-explicit-deny');
  results.deny = 'recorded';
  await context.close();
}

async function deniedPhase() {
  const { page, context } = await session(DATA.accounts.member, DATA.custom_role);
  // Explicit Deny wins over the custom role's Grant: no menu item, the page and the API refuse.
  await page.getByRole('button', { name: new RegExp(`Account menu for ${DATA.accounts.member}`) }).click();
  assert.equal(await page.getByRole('menuitem', { name: /My signature/ }).count(), 0);
  await page.keyboard.press('Escape');
  await page.goto(`${origin}/dashboard?view=my-signature`);
  await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
  assert.equal((await api(page, 'GET', '/api/v1/signatures/me/')).status, 403);
  assert.equal((await api(page, 'POST', '/api/v1/signatures/me/deactivate/', { expected_current_id: 1 })).status, 403);
  await evidence(page, 'mt04-04-denied');
  await context.close();
  // A School Admin never reaches Access Control Management (UI and API).
  const admin = await session(DATA.accounts.admin);
  await admin.page.goto(`${origin}/dashboard?view=access-control`);
  await admin.page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
  assert.equal((await api(admin.page, 'GET', `${ACM}roles/`)).status, 403);
  assert.equal((await api(admin.page, 'GET', `${ACM}permission-catalogue/`)).status, 403);
  await admin.context.close();
  // Anonymous requests are refused before any data.
  assert.equal((await fetch(`${backend}${ACM}roles/`)).status, 401);
  assert.equal((await fetch(`${backend}/api/v1/signatures/me/`)).status, 401);
  results.denied = 'refused';
}

const PHASES = { tsa: tsaPhase, member: memberPhase, 'instructor-save': instructorSavePhase,
  'instructor-replace': instructorReplacePhase, 'tsa-deny': tsaDenyPhase, denied: deniedPhase };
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
