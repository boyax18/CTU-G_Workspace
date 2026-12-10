// Invoked by backend/scripts/verify_phase1_live.py against its own LiveServerTestCase.
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { chromium } from 'playwright-core';
import { contrastReport, DASHBOARD_TEXT } from './contrastProbe.mjs';

const backend = process.env.PHASE1_BACKEND ?? '';
const database = process.env.PHASE1_DATABASE ?? '';
const runId = process.env.PHASE1_RUN ?? '';
const mode = process.env.PHASE1_MODE;
const data = JSON.parse(process.env.PHASE1_FIXTURE ?? '{}');
const output = process.env.PHASE1_EVIDENCE;
assert.match(backend, /^http:\/\/127\.0\.0\.1:[0-9]+$/);
assert.match(database, /^test_ctug_registration_[0-9a-f]{16}$/);
assert.match(runId, /^[0-9a-f]{32}$/);
assert.deepEqual(await (await fetch(backend + '/__phase1__/probe/')).json(), { database, run_id: runId });

const probe = createServer();
await new Promise((resolve) => probe.listen(0, '127.0.0.1', resolve));
const port = probe.address().port;
await new Promise((resolve) => probe.close(resolve));
const origin = `http://127.0.0.1:${port}`;
const env = { ...process.env, CTUG_API_TARGET: backend, VITE_WORKSPACE_STUDENT_ONBOARDING_ENABLED: '1',
  VITE_WORKSPACE_STUDENT_ONBOARDING_FINALIZATION_ENABLED: '1', VITE_WORKSPACE_ACADEMIC_CATALOGUE_ENABLED: '1',
  VITE_WORKSPACE_DEPARTMENTAL_APPOINTMENTS_ENABLED: mode === 'disabled' ? '0' : '1' };
delete env.PHASE1_TEST_PASSWORD;
const outDir = process.env.PHASE1_VITE_OUT;
assert.ok(outDir, 'The test requires its own frontend output directory.');
const viteCli = 'node_modules/vite/bin/vite.js';
const build = spawnSync(process.execPath, [viteCli, 'build', '--outDir', outDir], {
  env, windowsHide: true, encoding: 'utf-8', timeout: 120000,
});
assert.equal(build.status, 0, build.error?.message ?? build.stderr);
const vite = spawn(process.execPath, [viteCli, 'preview', '--outDir', outDir, '--host', '127.0.0.1', '--port', String(port),
  '--strictPort'], { env, windowsHide: true, stdio: 'ignore' });
const root = '/api/v1/clearance/signatory-configuration/';
const onboarding = '/api/v1/academic/onboarding/';
const view = '/dashboard?view=signatory-configuration';
const endpoint = `${root}${data.period}/`;
const result = { mode, verified: [] };

async function screenshot(page, name) {
  if (!output) return;
  mkdirSync(output, { recursive: true });
  await page.screenshot({ path: join(output, `${name}.jpg`), type: 'jpeg', quality: 78 });
}

async function login(browser, id) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 } });
  const page = await context.newPage();
  page.setDefaultTimeout(35000);
  page.setDefaultNavigationTimeout(120000);
  await page.route('**/*', route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  await page.goto(origin, { waitUntil: 'domcontentloaded' });
  await page.getByLabel('CTU-G ID', { exact: true }).fill(id);
  await page.getByLabel('Password', { exact: true }).fill(process.env.PHASE1_TEST_PASSWORD);
  await page.getByRole('button', { name: 'Sign In', exact: true }).last().click();
  await page.waitForURL(/\/dashboard/);
  return { page, context };
}

async function switchRole(page, role) {
  const selector = page.getByLabel('Active role');
  await selector.waitFor();
  const before = await selector.locator('option:checked').innerText();
  if (before.trim() !== role) {
    const [switched] = await Promise.all([
      page.waitForResponse(reply => new URL(reply.url()).pathname.endsWith('/auth/role-context/')
        && reply.request().method() === 'POST'),
      selector.selectOption({ label: role }),
    ]);
    assert.equal(switched.status(), 200);
  }
  await page.waitForFunction(name => {
    const select = document.getElementById('workspace-role-context');
    return select instanceof HTMLSelectElement && !select.disabled && select.selectedOptions[0]?.textContent?.trim() === name;
  }, role);
}

async function api(page, path, { method = 'GET', body, csrf = true } = {}) {
  return page.evaluate(async ({ p, m, data, sendCsrf }) => {
    const headers = { Accept: 'application/json' };
    if (m !== 'GET') {
      headers['Content-Type'] = 'application/json';
      if (sendCsrf) headers['X-CSRFToken'] = (await (await fetch('/api/v1/auth/csrf/')).json()).csrfToken;
    }
    const response = await fetch(p, { method: m, headers, body: data === undefined ? undefined : JSON.stringify(data) });
    return { status: response.status, data: await response.json().catch(() => null) };
  }, { p: path, m: method, data: body, sendCsrf: csrf });
}

async function openSignatories(page) {
  await page.goto(origin + view, { waitUntil: 'domcontentloaded' });
  await page.getByRole('heading', { name: 'Current signatories' }).waitFor();
  await page.getByLabel('Semester', { exact: true }).selectOption(String(data.period));
  await page.getByRole('heading', { name: 'Default Organization Treasurer' }).waitFor();
  await page.getByRole('table', { name: 'Appointment history' })
    .or(page.getByText('No appointments recorded for this semester.')).waitFor();
}

async function assignThroughUi(page, action, candidate, confirmation, path) {
  const trigger = page.getByRole('button', { name: action });
  await trigger.focus();
  await trigger.press('Enter');
  const dialog = page.getByRole('dialog');
  const search = dialog.getByLabel('Name or CTU-G ID');
  await search.fill(candidate);
  await search.press('Enter');
  await dialog.getByRole('radio', { name: new RegExp(candidate) }).check();
  const pending = page.waitForResponse(reply => new URL(reply.url()).pathname === path && reply.request().method() === 'POST');
  await dialog.getByRole('button', { name: confirmation }).press('Enter');
  assert.equal((await pending).status(), 200);
  await dialog.waitFor({ state: 'hidden' });
}

async function enroll(browser) {
  const { page, context } = await login(browser, data.student);
  try {
    await page.getByRole('heading', { name: 'Step 1: Student classification' }).waitFor();
    assert.equal((await api(page, root)).status, 403);
    await page.getByRole('radio', { name: /^Regular student/ }).check();
    const proceed = page.getByRole('button', { name: 'Save and continue' });
    await proceed.click();
    await page.getByRole('heading', { name: 'Step 2: Academic information' }).waitFor();
    await page.getByLabel('Course *', { exact: true }).selectOption({ label: 'BSIT · Bachelor of Science in Information Technology' });
    await page.getByLabel('Year level *', { exact: true }).selectOption('1');
    const section = page.getByLabel('Section *', { exact: true });
    await section.getByRole('option', { name: 'BSIT - 1A' }).waitFor({ state: 'attached' });
    await section.selectOption({ label: 'BSIT - 1A' });
    await proceed.click();
    await page.getByRole('heading', { name: 'Step 3: Enrolled subjects' }).waitFor();
    await proceed.click();
    await page.getByRole('heading', { name: 'Step 4: Review and submit' }).waitFor();
    await page.getByLabel('I confirm that my academic information and enrolled subject offerings are accurate and match my official enrolled subjects.').check();
    await page.getByRole('button', { name: 'Confirm and submit' }).click();
    await page.getByRole('heading', { name: 'Enrollment verification completed' }).waitFor();
    await page.getByRole('button', { name: 'Proceed to dashboard' }).click();
    await page.getByRole('button', { name: 'Open my semester' }).click();
    const main = page.getByRole('main');
    await main.getByText('13 requirements still pending.', { exact: true }).first().waitFor();
    await main.getByText('Awaiting Treasurer assignment after settlement', { exact: true }).first().waitFor();
    await screenshot(page, 'phase1-enrollment');
    const actual = (await api(page, onboarding + 'my-semester/')).data.result;
    assert.equal(actual.subjects.length, 7);
    assert.equal(actual.clearance.requirements.length, 13);
    assert.equal(actual.clearance.requirements.find(row => row.kind === 'treasurer_fee').unresolved, true);
    assert.equal(actual.clearance.requirements.find(row => row.kind === 'class_adviser').unresolved, true);
    assert.ok(actual.clearance.requirements.every(row => row.status === 'Pending'));
    assert.equal(actual.fee.amount, '1500.00');
    result.verified.push('Student login, seven real offerings, N + 6, unresolved adviser and Treasurer, fee snapshot, Student HTTP denial');
  } finally {
    await context.close();
  }
}

async function verifyShell(page) {
  const combinations = [['light', 'light'], ['system', 'light'], ['system', 'dark'], ['dark', 'light']];
  let layouts = 0;
  for (const [theme, os] of combinations) {
    await page.emulateMedia({ colorScheme: os });
    for (const style of ['solid', 'glass']) {
      await page.evaluate(([t, s]) => {
        localStorage.setItem('ctug-theme', t);
        localStorage.setItem('ctug-style', s);
      }, [theme, style]);
      await page.reload({ waitUntil: 'domcontentloaded' });
      await page.getByRole('heading', { name: 'Current signatories' }).waitFor();
      await page.getByRole('heading', { name: 'Default Organization Treasurer' }).waitFor();
      const classes = await page.locator('html').getAttribute('class') ?? '';
      assert.equal(classes.split(' ').includes('dark'), theme === 'dark' || (theme === 'system' && os === 'dark'));
      assert.equal(classes.split(' ').includes('theme-black'), theme === 'dark');
      for (const width of [360, 768, 1024, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${theme}/${style}/${os}/${width}`);
        for (const { text, ratio } of await contrastReport(page, DASHBOARD_TEXT)) {
          assert.ok(ratio >= 4.5, `${theme}/${style}/${os}/${width} ${text} ${ratio}`);
        }
        layouts += 1;
      }
    }
  }
  await page.setViewportSize({ width: 1366, height: 900 });
  await page.getByRole('button', { name: 'Collapse sidebar' }).click();
  await page.getByRole('button', { name: 'Expand sidebar' }).click();
  await page.setViewportSize({ width: 360, height: 900 });
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await page.getByRole('button', { name: 'Close navigation', exact: true }).click();
  await page.getByRole('button', { name: 'Appearance' }).press('ArrowDown');
  await page.getByRole('menu', { name: 'Appearance' }).waitFor();
  await page.keyboard.press('Escape');
  assert.equal(await page.getByRole('button', { name: 'Appearance' }).evaluate(el => document.activeElement === el), true);
  await screenshot(page, 'phase1-mobile');
  result.verified.push(`${layouts} viewport/appearance checks, desktop rail, mobile drawer, keyboard appearance focus`);
}

let browser;
try {
  let available = false;
  for (let attempt = 0; attempt < 120; attempt += 1) {
    if (vite.exitCode !== null) throw new Error('The isolated Vite server exited.');
    try { available = (await fetch(origin)).ok; } catch { /* still starting */ }
    if (available) break;
    await new Promise(resolve => setTimeout(resolve, 250));
  }
  assert.ok(available, 'The isolated Vite server did not start.');
  browser = await chromium.launch({ headless: true, ...(process.env.PLAYWRIGHT_EXECUTABLE_PATH
    ? { executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH }
    : { channel: process.env.CTUG_TEST_BROWSER_CHANNEL || (process.platform === 'win32' ? 'msedge' : 'chromium') }) });
  const { page, context } = await login(browser, data.operator);
  if (mode === 'active') {
    await switchRole(page, 'School Admin');
    assert.equal((await api(page, root)).status, 403);
    await switchRole(page, 'Technical Super Admin');
    await openSignatories(page);
    assert.equal(await page.getByRole('region', { name: 'Current signatories' }).getByRole('heading', { level: 3 }).count(), 4);
    const body = { position: 'computer_lab', account_id: 1, expected_appointment_id: null };
    assert.equal((await api(page, endpoint + 'assign/', { method: 'POST', body, csrf: false })).status, 403);
    await assignThroughUi(page, 'Assign Computer Lab In-charge', data.instructor, 'Assign signatory', endpoint + 'assign/');
    await assignThroughUi(page, 'Assign Organization Adviser', data.instructor, 'Assign signatory', endpoint + 'assign/');
    await page.getByRole('table', { name: 'Appointment history' }).waitFor();
    await screenshot(page, 'phase1-configuration');
    result.verified.push('Technical role switch, legacy Admin denial, four positions, two appointments for one Instructor, CSRF refusal');
    await enroll(browser);
    await verifyShell(page);
  } else {
    await switchRole(page, 'Technical Super Admin');
    if (mode === 'disabled' || mode === 'deny') {
      assert.equal((await api(page, root)).status, mode === 'disabled' ? 503 : 403);
      await page.goto(origin + view, { waitUntil: 'domcontentloaded' });
      await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
      result.verified.push(mode === 'disabled' ? 'Disabled backend 503 and hidden frontend' : 'Explicit Deny blocks HTTP and direct route');
    } else if (mode === 'closed') {
      await openSignatories(page);
      const config = (await api(page, endpoint)).data;
      const previous = config.positions.find(row => row.position === 'computer_lab');
      const body = { position: 'computer_lab', account_id: previous.account.account_id, expected_appointment_id: previous.appointment_id };
      assert.equal(config.editable, false);
      assert.ok(config.recoverable_positions.includes('computer_lab'));
      assert.equal((await api(page, endpoint + 'assign/', { method: 'POST', body })).status, 409);
      await assignThroughUi(page, 'Recover pending Computer Lab In-charge requirements', data.replacement,
        'Reassign pending requirements', endpoint + 'recover-pending/');
      await page.getByText('Computer Lab In-charge appointment saved.').waitFor();
      await screenshot(page, 'phase1-closed-recovery');
      result.verified.push('Closed ordinary change refused, pending recovery succeeded through the UI');
    } else if (mode === 'archived') {
      await openSignatories(page);
      const config = (await api(page, endpoint)).data;
      const current = config.positions.find(row => row.position === 'computer_lab');
      const body = { position: 'computer_lab', account_id: current.account.account_id, expected_appointment_id: current.appointment_id };
      assert.deepEqual(config.recoverable_positions, []);
      assert.equal((await api(page, endpoint + 'recover-pending/', { method: 'POST', body })).status, 409);
      assert.equal(await page.getByRole('button', { name: /^Recover pending/ }).count(), 0);
      result.verified.push('Archived direct recovery refused and absent from UI');
    } else throw new Error('Unrecognized test phase.');
  }
  await context.close();
  console.log(JSON.stringify(result));
} finally {
  await browser?.close();
  if (vite.exitCode === null) {
    const exited = new Promise(resolve => vite.once('exit', resolve));
    vite.kill();
    await exited;
  }
}
