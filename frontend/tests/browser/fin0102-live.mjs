// Invoked by backend/scripts/verify_fin0102_live.py against its own LiveServerTestCase (React + Django + disposable MySQL).
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { chromium } from 'playwright-core';
import { contrastReport, DASHBOARD_TEXT } from './contrastProbe.mjs';

const backend = process.env.FIN_LIVE_BACKEND ?? '';
const database = process.env.FIN_LIVE_DATABASE ?? '';
const runId = process.env.FIN_LIVE_RUN ?? '';
const mode = process.env.FIN_LIVE_MODE;
const password = process.env.FIN_LIVE_PASSWORD;
const data = JSON.parse(process.env.FIN_LIVE_FIXTURE ?? '{}');
const output = process.env.FIN_LIVE_EVIDENCE;
assert.match(backend, /^http:\/\/127\.0\.0\.1:[0-9]+$/);
assert.match(database, /^test_ctug_registration_[0-9a-f]{16}$/);
assert.match(runId, /^[0-9a-f]{32}$/);
assert.deepEqual(await (await fetch(backend + '/__fin0102__/probe/')).json(), { database, run_id: runId });

const probe = createServer();
await new Promise((resolve) => probe.listen(0, '127.0.0.1', resolve));
const port = probe.address().port;
await new Promise((resolve) => probe.close(resolve));
const origin = `http://127.0.0.1:${port}`;
const env = { ...process.env, CTUG_API_TARGET: backend, VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED: '1',
  VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED: '1', VITE_WORKSPACE_STUDENT_ONBOARDING_ENABLED: '1' };
delete env.FIN_LIVE_PASSWORD;
const outDir = process.env.FIN_LIVE_VITE_OUT;
assert.ok(outDir, 'The test requires its own frontend output directory.');
const viteCli = 'node_modules/vite/bin/vite.js';
const build = spawnSync(process.execPath, [viteCli, 'build', '--outDir', outDir], { env, windowsHide: true, encoding: 'utf-8', timeout: 180000 });
assert.equal(build.status, 0, build.error?.message ?? build.stderr);
const vite = spawn(process.execPath, [viteCli, 'preview', '--outDir', outDir, '--host', '127.0.0.1', '--port', String(port),
  '--strictPort'], { env, windowsHide: true, stdio: 'ignore' });
const ROOT = '/api/v1/finance/operations/';
const OVERVIEW = '/dashboard?view=finance-overview';
const STUDENTS = '/dashboard?view=enrolled-students';
const settings = `${ROOT}collection-settings/${data.period}/`;
const result = { mode, verified: [] };

async function screenshot(page, name) {
  if (!output) return;
  mkdirSync(output, { recursive: true });
  // A full-page capture resizes the viewport; reduced motion stops the sidebar width transition being caught mid-way.
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.screenshot({ path: join(output, `${name}.jpg`), type: 'jpeg', quality: 78, fullPage: true });
  await page.emulateMedia({ reducedMotion: 'no-preference' });
}

async function login(browser, id) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 } });
  const page = await context.newPage();
  page.setDefaultTimeout(35000);
  page.setDefaultNavigationTimeout(120000);
  await page.route('**/*', (route) => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  await page.goto(origin, { waitUntil: 'domcontentloaded' });
  await page.getByLabel('CTU-G ID', { exact: true }).fill(id);
  await page.getByLabel('Password', { exact: true }).fill(password);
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
      page.waitForResponse((reply) => new URL(reply.url()).pathname.endsWith('/auth/role-context/') && reply.request().method() === 'POST'),
      selector.selectOption({ label: role }),
    ]);
    assert.equal(switched.status(), 200);
  }
  await page.waitForFunction((name) => {
    const select = document.getElementById('workspace-role-context');
    return select instanceof HTMLSelectElement && !select.disabled && select.selectedOptions[0]?.textContent?.trim() === name;
  }, role);
}

async function api(page, path, { method = 'GET', body, csrf = true } = {}) {
  return page.evaluate(async ({ p, m, payload, sendCsrf }) => {
    const headers = { Accept: 'application/json' };
    if (m !== 'GET') {
      headers['Content-Type'] = 'application/json';
      if (sendCsrf) headers['X-CSRFToken'] = (await (await fetch('/api/v1/auth/csrf/')).json()).csrfToken;
    }
    const response = await fetch(p, { method: m, headers, body: payload === undefined ? undefined : JSON.stringify(payload) });
    return { status: response.status, data: await response.json().catch(() => null) };
  }, { p: path, m: method, payload: body, sendCsrf: csrf });
}

async function open(page, view, ready) {
  await page.goto(origin + view, { waitUntil: 'domcontentloaded' });
  await page.getByLabel('Semester', { exact: true }).waitFor();
  await page.getByLabel('Semester', { exact: true }).selectOption(String(data.period));
  await ready();
}

const overviewReady = (page) => () => page.getByRole('heading', { name: 'Semester position' }).waitFor();
const studentsReady = (page) => () => page.getByRole('table', { name: /Enrolled students, / }).waitFor();

async function treasurer(browser) {
  const { page, context } = await login(browser, data.treasurer);
  try {
    await switchRole(page, 'Treasurer');
    await page.getByRole('link', { name: 'Financial management' }).click();
    const tabs = page.getByRole('tablist').filter({ has: page.getByRole('tab', { name: 'Enrolled students' }) });
    await tabs.waitFor();
    assert.deepEqual(await tabs.getByRole('tab').allInnerTexts(), ['Overview', 'Enrolled students', 'Transactions (Soon)']);
    await open(page, OVERVIEW, overviewReady(page));
    const position = page.getByRole('region', { name: 'Semester position' });
    await position.getByText('₱3,000.00', { exact: true }).waitFor();
    const text = await position.innerText();
    assert.match(text, /₱500\.00/);
    assert.match(text, /₱2,500\.00/);
    assert.match(text, /16\.67%/);
    assert.match(text, /Cash payment recording is not available yet/);
    const activity = page.getByRole('region', { name: 'Activity', exact: true });
    assert.equal(await activity.getByText('Not available yet', { exact: true }).count(), 4);
    assert.doesNotMatch(await activity.innerText(), /₱0\.00/);
    await page.getByRole('img', { name: /Paid: 0 of 2 students\. Partial: 1 of 2 students\. Unpaid: 1 of 2 students\./ }).waitFor();
    const overview = (await api(page, `${ROOT}overview/${data.period}/`)).data;
    assert.deepEqual([overview.position.total_obligations, overview.position.collected, overview.position.collection_progress_percent],
      ['3000.00', '500.00', '16.67']);
    result.verified.push('Treasurer three-level navigation, exact semester position and progress, unavailable FIN-03/04/05 metrics');

    assert.equal((await api(page, settings, { method: 'POST', body: { collection_start_date: '2026-08-03', expected_version: null }, csrf: false })).status, 403);
    const adjust = page.getByRole('button', { name: 'Adjust start date' });
    await adjust.click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('radio', { name: 'Another start date' }).check();
    await dialog.getByLabel('Collection start date', { exact: true }).fill('2026-08-03');
    const saved = page.waitForResponse((reply) => new URL(reply.url()).pathname === settings && reply.request().method() === 'POST');
    await dialog.getByRole('button', { name: 'Save start date' }).press('Enter');
    assert.equal((await saved).status(), 200);
    await dialog.waitFor({ state: 'hidden' });
    await page.getByText(/Collection start set to/).waitFor();
    await page.waitForFunction(() => document.activeElement?.textContent === 'Adjust start date');
    await screenshot(page, 'fin01-overview');
    result.verified.push('CSRF-less POST refused; collection start saved once through the dialog with focus return');

    await page.getByRole('tab', { name: 'Enrolled students' }).click();
    await page.getByLabel('Semester', { exact: true }).selectOption(String(data.period));
    await studentsReady(page)();
    const table = page.getByRole('table', { name: /Enrolled students, / });
    assert.match(await table.innerText(), new RegExp(`${data.partial}[\\s\\S]*Partial`));
    await page.getByLabel('Payment status', { exact: true }).selectOption('partial');
    await page.getByRole('button', { name: 'Search', exact: true }).click();
    await page.waitForFunction((id) => {
      const rows = [...document.querySelectorAll('table tbody tr')];
      return rows.length === 1 && rows[0].textContent.includes(id);
    }, data.partial);
    await page.getByRole('button', { name: 'Clear', exact: true }).click();
    await page.getByLabel('CTU-G ID, name, course or class section', { exact: true }).fill('Dela Cruz');
    await page.getByRole('button', { name: 'Search', exact: true }).click();
    await page.waitForFunction((id) => {
      const rows = [...document.querySelectorAll('table tbody tr')];
      return rows.length === 1 && rows[0].textContent.includes(id);
    }, data.unpaid);
    assert.equal(await page.getByRole('button', { name: `Record payment for ${data.unpaid} (not available yet)` }).isDisabled(), true);
    await page.getByRole('button', { name: `Payment history for ${data.unpaid}` }).click();
    const history = page.getByRole('dialog', { name: 'Payment history' });
    await history.getByText('Payment records are not available yet.', { exact: false }).waitFor();
    assert.match(await history.innerText(), /₱1,500\.00/);
    await screenshot(page, 'fin02-payment-history');
    await page.keyboard.press('Escape');
    await history.waitFor({ state: 'hidden' });
    const students = (await api(page, `${ROOT}students/${data.period}/?status=unpaid`)).data;
    assert.deepEqual(students.results.map((row) => row.student.ctug_id), [data.unpaid]);
    assert.equal((await api(page, `${ROOT}students/${data.period}/?page=0`)).status, 400);
    await screenshot(page, 'fin02-enrolled-students');
    result.verified.push('Server-side status filter and name search, disabled Record payment, unavailable payment ledger, 400 on invalid page');

    await verifyAppearance(page);
  } finally {
    await context.close();
  }
}

async function verifyAppearance(page) {
  const combinations = [['light', 'light'], ['system', 'light'], ['system', 'dark'], ['dark', 'light']];
  let layouts = 0;
  for (const [view, ready] of [[OVERVIEW, overviewReady(page)], [STUDENTS, studentsReady(page)]]) {
    for (const [theme, os] of combinations) {
      await page.emulateMedia({ colorScheme: os });
      for (const style of ['solid', 'glass']) {
        await page.evaluate(([t, s]) => { localStorage.setItem('ctug-theme', t); localStorage.setItem('ctug-style', s); }, [theme, style]);
        await page.setViewportSize({ width: 1366, height: 900 });
        await open(page, view, ready);
        const classes = (await page.locator('html').getAttribute('class') ?? '').split(' ');
        assert.equal(classes.includes('dark'), theme === 'dark' || (theme === 'system' && os === 'dark'));
        assert.equal(classes.includes('theme-black'), theme === 'dark');
        for (const width of [360, 768, 1024, 1440]) {
          await page.setViewportSize({ width, height: 900 });
          const where = `${view} ${theme}/${style}/${os}/${width}`;
          assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), where);
          for (const { text, ratio } of await contrastReport(page, DASHBOARD_TEXT)) assert.ok(ratio >= 4.5, `${where} ${text} ${ratio}`);
          layouts += 1;
        }
      }
    }
  }
  await page.setViewportSize({ width: 360, height: 900 });
  await open(page, OVERVIEW, overviewReady(page));
  await screenshot(page, 'fin01-mobile');
  result.verified.push(`${layouts} view/appearance/viewport checks without overflow or contrast failures`);
}

async function secondTreasurer(browser) {
  const { page, context } = await login(browser, data.treasurer2);
  try {
    await switchRole(page, 'Treasurer');
    const overview = (await api(page, `${ROOT}overview/${data.period}/`)).data;
    assert.deepEqual([overview.collection.source, overview.collection.adjusted_start_date, overview.collection.setting_version],
      ['treasurer_adjusted', '2026-08-03', 1]);
    const stale = await api(page, settings, { method: 'POST', body: { collection_start_date: '2026-08-05', expected_version: null } });
    assert.deepEqual([stale.status, stale.data.error.reason], [409, 'stale_version']);
    await open(page, OVERVIEW, overviewReady(page));
    await page.getByText('adjusted by a Treasurer', { exact: false }).waitFor();
    result.verified.push('Second Treasurer sees the shared setting; stale expected version refused with 409');
  } finally {
    await context.close();
  }
}

async function advisor(browser) {
  const { page, context } = await login(browser, data.advisor);
  try {
    await switchRole(page, 'SSG Advisor');
    await open(page, OVERVIEW, overviewReady(page));
    await page.getByText('Read-only monitoring.', { exact: false }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'Adjust start date' }).count(), 0);
    assert.equal(await page.getByRole('tab', { name: 'Enrolled students' }).count(), 0);
    assert.equal((await api(page, `${ROOT}students/${data.period}/`)).status, 403);
    assert.equal((await api(page, `${ROOT}obligations/${data.obligation}/`)).status, 403);
    assert.equal((await api(page, settings, { method: 'POST', body: { collection_start_date: null, expected_version: 1 } })).status, 403);
    await page.goto(origin + STUDENTS, { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
    await screenshot(page, 'fin01-advisor-monitoring');
    result.verified.push('SSG Advisor read-only overview; student records, obligation detail and settings refused with 403');
  } finally {
    await context.close();
  }
}

async function admin(browser) {
  const { page, context } = await login(browser, data.admin);
  try {
    assert.equal((await api(page, `${ROOT}overview/${data.period}/`)).status, 403);
    assert.equal((await api(page, `${ROOT}students/${data.period}/`)).status, 403);
    await page.goto(origin + OVERVIEW, { waitUntil: 'domcontentloaded' });
    await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
    assert.equal(await page.getByRole('link', { name: 'Financial management' }).count(), 0);
    result.verified.push('School Admin context: finance operations hidden and refused with 403');
  } finally {
    await context.close();
  }
}

let browser;
try {
  let available = false;
  for (let attempt = 0; attempt < 160; attempt += 1) {
    if (vite.exitCode !== null) throw new Error('The isolated Vite server exited.');
    try { available = (await fetch(origin)).ok; } catch { /* still starting */ }
    if (available) break;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  assert.ok(available, 'The isolated Vite server did not start.');
  browser = await chromium.launch({ headless: true, ...(process.env.PLAYWRIGHT_EXECUTABLE_PATH
    ? { executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH }
    : { channel: process.env.CTUG_TEST_BROWSER_CHANNEL || (process.platform === 'win32' ? 'msedge' : 'chromium') }) });
  if (mode === 'active') {
    await treasurer(browser);
    await secondTreasurer(browser);
    await advisor(browser);
    await admin(browser);
  } else {
    const { page, context } = await login(browser, data.treasurer);
    try {
      await switchRole(page, 'Treasurer');
      if (mode === 'disabled') {
        assert.equal((await api(page, `${ROOT}overview/${data.period}/`)).status, 503);
        assert.equal((await api(page, `${ROOT}students/${data.period}/`)).status, 503);
        await page.goto(origin + OVERVIEW, { waitUntil: 'domcontentloaded' });
        await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
        result.verified.push('Disabled backend gates: 503 and hidden React routes');
      } else if (mode === 'deny') {
        assert.equal((await api(page, `${ROOT}students/${data.period}/`)).status, 403);
        await open(page, OVERVIEW, overviewReady(page));
        assert.equal(await page.getByRole('tab', { name: 'Enrolled students' }).count(), 0);
        await page.goto(origin + STUDENTS, { waitUntil: 'domcontentloaded' });
        await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
        result.verified.push('Explicit Deny of finance.payments.read hides Enrolled students and refuses the API');
      } else if (mode === 'closed' || mode === 'archived') {
        await open(page, OVERVIEW, overviewReady(page));
        const copy = mode === 'closed' ? 'This semester is closed. Outstanding fees remain collectible' : 'This semester is archived.';
        await page.getByText(copy, { exact: false }).waitFor();
        assert.equal(await page.getByRole('button', { name: 'Adjust start date' }).count(), 0);
        const refused = await api(page, settings, { method: 'POST', body: { collection_start_date: null, expected_version: 1 } });
        assert.deepEqual([refused.status, refused.data.error.reason], [409, mode === 'closed' ? 'period_closed' : 'period_archived']);
        const students = (await api(page, `${ROOT}students/${data.period}/`)).data;
        assert.equal(students.collection.state, mode === 'closed' ? 'open_closed_period' : 'archived');
        assert.equal(students.total, 2);
        if (mode === 'closed') await screenshot(page, 'fin01-closed-semester');
        result.verified.push(mode === 'closed' ? 'Closed semester collectible, settings refused with 409 period_closed'
          : 'Archived semester protected, settings refused with 409 period_archived');
      } else throw new Error('Unrecognized test phase.');
    } finally {
      await context.close();
    }
  }
  console.log(JSON.stringify(result));
} finally {
  await browser?.close();
  if (vite.exitCode === null) {
    const exited = new Promise((resolve) => vite.once('exit', resolve));
    vite.kill();
    await exited;
  }
}
