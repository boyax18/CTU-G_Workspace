// Invoked by backend/scripts/verify_fin0307_live.py against its own LiveServerTestCase (React + Django + disposable MySQL).
// FIN-03 to FIN-07 through the production build: real sign-in, role contexts, CSRF, POSTs and database rows.
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { existsSync, mkdirSync } from 'node:fs';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { chromium } from 'playwright-core';
import { checkReceiptValidity } from './receiptValidity.mjs';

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
assert.deepEqual(await (await fetch(backend + '/__fin0307__/probe/')).json(), { database, run_id: runId });

const probe = createServer();
await new Promise((resolve) => probe.listen(0, '127.0.0.1', resolve));
const port = probe.address().port;
await new Promise((resolve) => probe.close(resolve));
const origin = `http://127.0.0.1:${port}`;
const env = { ...process.env, CTUG_API_TARGET: backend };
for (const name of ['FINANCIAL_OVERVIEW', 'FINANCE_ENROLLED_STUDENTS', 'FINANCE_PAYMENTS', 'FINANCE_EXPENSES', 'FINANCE_REVENUE',
  'FINANCE_CORRECTIONS', 'FINANCE_STUDENT_FEES']) env[`VITE_WORKSPACE_${name}_ENABLED`] = '1';
delete env.FIN_LIVE_PASSWORD;
const outDir = process.env.FIN_LIVE_VITE_OUT;
assert.ok(outDir, 'The test requires its own frontend output directory.');
const viteCli = 'node_modules/vite/bin/vite.js';
if (!existsSync(join(outDir, 'index.html'))) {
  const build = spawnSync(process.execPath, [viteCli, 'build', '--outDir', outDir], { env, windowsHide: true, encoding: 'utf-8', timeout: 240000 });
  assert.equal(build.status, 0, build.error?.message ?? build.stderr);
}
const vite = spawn(process.execPath, [viteCli, 'preview', '--outDir', outDir, '--host', '127.0.0.1', '--port', String(port),
  '--strictPort'], { env, windowsHide: true, stdio: 'ignore' });
const ROOT = '/api/v1/finance/operations/';
const MY = '/api/v1/finance/my-fees/';
const STUDENTS = '/dashboard?view=enrolled-students';
const TRANSACTIONS = '/dashboard?view=finance-transactions';
const MY_FEES = '/dashboard?view=my-payments';
const result = { mode, verified: [] };
const REVERSAL = /RP-\d{8}-[0-9A-F]{8}/;
const evidence = () => {
  if (!output) return null;
  mkdirSync(output, { recursive: true });
  return output;
};

/** FIN-06: the REVERSED mark moves nothing (same copy heights, PDF image and print size as the valid receipt). */
function sameGeometry(reversed, valid, who) {
  assert.deepEqual([reversed.pdf.copies, reversed.pdf.size, reversed.printed.size], [valid.pdf.copies, valid.pdf.size, valid.printed.size],
    `${who}: the reversed receipt keeps the original layout`);
}

async function screenshot(page, name) {
  if (!output) return;
  mkdirSync(output, { recursive: true });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.screenshot({ path: join(output, `${name}.jpg`), type: 'jpeg', quality: 78, fullPage: true });
  await page.emulateMedia({ reducedMotion: 'no-preference' });
}

async function login(browser, id) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, acceptDownloads: true });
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
  if ((await selector.locator('option:checked').innerText()).trim() !== role) {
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

async function api(page, path, { method = 'GET', body } = {}) {
  return page.evaluate(async ({ p, m, payload }) => {
    const headers = { Accept: 'application/json' };
    if (m !== 'GET') {
      headers['Content-Type'] = 'application/json';
      headers['X-CSRFToken'] = (await (await fetch('/api/v1/auth/csrf/')).json()).csrfToken;
    }
    const response = await fetch(p, { method: m, headers, body: payload === undefined ? undefined : JSON.stringify(payload) });
    return { status: response.status, data: await response.json().catch(() => null) };
  }, { p: path, m: method, payload: body });
}

async function open(page, view, ready) {
  await page.goto(origin + view, { waitUntil: 'domcontentloaded' });
  await page.getByLabel('Semester', { exact: true }).waitFor();
  await page.getByLabel('Semester', { exact: true }).selectOption(String(data.period));
  await ready();
}

async function mainText(page, pattern) {
  await page.waitForFunction((source) => new RegExp(source).test(document.querySelector('main')?.innerText ?? ''), pattern.source);
}

async function reverse(page, title, reason) {
  const form = page.getByRole('dialog', { name: title });
  await form.getByLabel('Reason for the reversal').fill(reason);
  await form.getByRole('button', { name: 'Review reversal' }).click();
  const confirm = page.getByRole('dialog', { name: `${title.replace('Reverse', 'Reverse this')}?` });
  await confirm.getByRole('button', { name: title }).click();
  return page.getByRole('dialog', { name: `${title}: done` });
}

async function treasurer(page) {
  await switchRole(page, 'Treasurer');
  // FIN-03: a full cash payment from Enrolled students, with the receipt number typed by the Treasurer.
  await open(page, STUDENTS, () => page.getByRole('table', { name: /Enrolled students, / }).waitFor());
  await page.getByRole('button', { name: `Record payment for ${data.student}` }).click();
  const form = page.getByRole('dialog', { name: 'Record cash payment' });
  assert.equal(await form.getByLabel('Receipt code or number').inputValue(), '');
  await form.getByLabel('Cash amount received (₱)').fill('300');
  await form.getByLabel('Receipt code or number').fill('OR-LIVE/0001');
  await form.getByRole('button', { name: 'Review payment' }).click();
  await page.getByRole('dialog', { name: 'Record this cash payment?' }).getByRole('button', { name: 'Record payment' }).click();
  let viewer = page.getByRole('dialog', { name: /^Receipt - / });
  await viewer.getByText('Payment recorded.', { exact: false }).waitFor();
  await viewer.getByRole('button', { name: 'Close' }).click();
  await viewer.waitFor({ state: 'hidden' });
  result.verified.push('FIN-03 payment ₱300.00 recorded with receipt OR-LIVE/0001');

  // FIN-06: reverse it from Transactions, then record the corrected payment that names the reversal.
  await open(page, TRANSACTIONS, () => page.getByRole('table', { name: /Organizational fee payments/ }).waitFor());
  await page.getByRole('button', { name: /^Reverse payment FP-/ }).click();
  let done = await reverse(page, 'Reverse payment', 'Amount entered incorrectly');
  await done.getByText('Reversal recorded.', { exact: false }).waitFor();
  assert.match(await done.innerText(), /₱0\.00[\s\S]*₱300\.00[\s\S]*Unpaid/);
  await done.getByRole('button', { name: 'Record corrected payment' }).click();
  const corrected = page.getByRole('dialog', { name: 'Record corrected payment' });
  await corrected.getByText('Corrects payment', { exact: false }).waitFor();
  assert.equal(await corrected.getByLabel('Receipt code or number').inputValue(), '');
  await corrected.getByLabel('Cash amount received (₱)').fill('200');
  await corrected.getByLabel('Receipt code or number').fill('OR-LIVE/0002');
  await corrected.getByRole('button', { name: 'Review payment' }).click();
  await page.getByRole('dialog', { name: 'Record this corrected payment?' }).getByRole('button', { name: 'Record payment' }).click();
  viewer = page.getByRole('dialog', { name: /^Receipt - / });
  await viewer.getByText('OR-LIVE/0002').first().waitFor();
  const valid = await checkReceiptValidity(page, viewer, { number: 'OR-LIVE/0002', reversal: null, label: 'live-treasurer-valid',
    evidence: evidence() });
  await viewer.getByRole('button', { name: 'Close' }).click();
  await viewer.waitFor({ state: 'hidden' });
  await mainText(page, /2 payments \(1 reversed, not counted\) · total ₱200\.00/);
  await page.getByRole('button', { name: 'Preview receipt OR-LIVE/0001' }).click();
  viewer = page.getByRole('dialog', { name: /^Receipt - / });
  await viewer.getByText('This payment was reversed on', { exact: false }).waitFor();
  const reversed = await checkReceiptValidity(page, viewer, { number: 'OR-LIVE/0001', reversal: REVERSAL, label: 'live-treasurer-reversed',
    evidence: evidence() });
  sameGeometry(reversed, valid, 'Treasurer');
  assert.match(await viewer.innerText(), /Amount Paid:\s*₱ 300\.00[\s\S]*Status:\s*Paid/, 'the issued snapshot is shown unchanged');
  await screenshot(page, 'fin06-reversed-receipt');
  await page.keyboard.press('Escape');
  await viewer.waitFor({ state: 'hidden' });
  await screenshot(page, 'fin06-transactions-fees');
  result.verified.push('FIN-06 payment reversed (reason kept), corrected by ₱200.00 with OR-LIVE/0002; reversed receipt kept and marked');
  result.verified.push('FIN-06 Treasurer receipts: OR-LIVE/0001 shows REVERSED on both copies in the preview, print and PDF; '
    + 'OR-LIVE/0002 shows no mark; same layout and page size');

  // FIN-04 and FIN-06: an expense, its reversal and its corrected expense.
  await page.getByRole('tab', { name: 'Expenses' }).click();
  const expenses = page.getByRole('region', { name: 'Expenses' });
  await expenses.getByRole('button', { name: 'Record expense' }).click();
  let ledger = page.getByRole('dialog', { name: 'Record expense' });
  await ledger.getByLabel('Category').selectOption('supplies');
  await ledger.getByLabel('Expense date').fill('2026-08-20');
  await ledger.getByLabel('Description').fill('Bond paper');
  await ledger.getByLabel('Amount (₱)').fill('500');
  await ledger.getByRole('button', { name: 'Review expense' }).click();
  await page.getByRole('dialog', { name: 'Record this expense?' }).getByRole('button', { name: 'Record expense' }).click();
  const detail = page.getByRole('dialog', { name: /^Expense EX-/ });
  await detail.getByRole('button', { name: 'Reverse' }).click();
  done = await reverse(page, 'Reverse expense', 'Recorded twice');
  await done.getByText('Reversal recorded.', { exact: false }).waitFor();
  await done.getByRole('button', { name: 'Record corrected expense' }).click();
  ledger = page.getByRole('dialog', { name: 'Record corrected expense' });
  await ledger.getByLabel('Amount (₱)').fill('450');
  await ledger.getByRole('button', { name: 'Review expense' }).click();
  await page.getByRole('dialog', { name: 'Record this expense?' }).getByRole('button', { name: 'Record corrected expense' }).click();
  await page.getByRole('dialog', { name: /^Expense EX-/ }).getByText('Corrects', { exact: false }).first().waitFor();
  await page.keyboard.press('Escape');
  await mainText(page, /2 expenses \(1 reversed, not counted\) · total ₱450\.00/);
  await screenshot(page, 'fin04-fin06-expenses');
  result.verified.push('FIN-04 expense ₱500.00 recorded, reversed and corrected by ₱450.00');

  // FIN-05: other revenue.
  await page.getByRole('tab', { name: 'Revenue' }).click();
  await page.getByRole('region', { name: 'Revenue' }).getByRole('button', { name: 'Record revenue' }).click();
  ledger = page.getByRole('dialog', { name: 'Record revenue' });
  await ledger.getByLabel('Source').fill('Alumni association');
  await ledger.getByLabel('Date received').fill('2026-08-25');
  await ledger.getByLabel('Description').fill('Event sponsorship');
  await ledger.getByLabel('Amount (₱)').fill('1000');
  await ledger.getByRole('button', { name: 'Review revenue' }).click();
  await page.getByRole('dialog', { name: 'Record this revenue?' }).getByRole('button', { name: 'Record revenue' }).click();
  await page.getByRole('dialog', { name: /^Revenue RV-/ }).waitFor();
  await page.keyboard.press('Escape');
  await mainText(page, /1 revenue entry · total ₱1,000\.00/);
  result.verified.push('FIN-05 other revenue ₱1,000.00 recorded');

  // The overview counts valid entries only: 200.00 collected + 1,000.00 revenue - 450.00 expenses.
  const overview = (await api(page, `${ROOT}overview/${data.period}/`)).data.activity;
  assert.deepEqual([overview.organizational_fees_collected.amount, overview.expenses.amount, overview.other_revenue.amount,
    overview.net_cash_inflow.amount], ['200.00', '450.00', '1000.00', '750.00']);
  result.verified.push('Overview: collected ₱200.00, expenses ₱450.00, revenue ₱1,000.00, net inflow ₱750.00 (valid entries only)');
}

// Well-formed writes (input checks pass), so a refusal is the authorization decision itself.
const writes = () => [[`${ROOT}payments/${data.payment}/reversal/`, 'POST'], [`${ROOT}expenses/`, 'POST']];
const body = (path) => (path.endsWith('/reversal/') ? { reason: 'Not authorized', idempotency_key: randomUUID() }
  : { semester_id: data.period, category: 'supplies', description: 'Not authorized', amount: '1.00', expense_date: '2026-08-20',
    idempotency_key: randomUUID(), evidence: null });

async function advisor(page) {
  await switchRole(page, 'SSG Advisor');
  await open(page, TRANSACTIONS, () => page.getByRole('table', { name: /Organizational fees summaries/ }).waitFor());
  // The Treasurer's two payments for the Student plus the other student's ₱100.00 payment added for the ownership check.
  await mainText(page, /3 payments \(1 reversed, not counted\) · total ₱300\.00/);
  const text = await page.locator('main').innerText();
  for (const hidden of ['Maria', 'Dela Cruz', 'Juan Santos', data.student, 'OR-LIVE', 'Amount entered incorrectly', 'Tessa']) {
    assert.ok(!text.includes(hidden), `redacted: ${hidden}`);
  }
  assert.equal(await page.locator('main').getByRole('button', { name: /Reverse|Record|Preview receipt|Details/ }).count(), 0);
  await page.getByRole('tab', { name: 'Expenses' }).click();
  await mainText(page, /2 expenses \(1 reversed, not counted\) · total ₱450\.00/);
  assert.ok(!(await page.locator('main').innerText()).includes('Bond paper'));
  await screenshot(page, 'fin06-advisor-summaries');
  const payments = (await api(page, `${ROOT}monitoring/transactions/${data.period}/?kind=payments`)).data.results;
  for (const row of payments) assert.deepEqual(Object.keys(row).sort(), ['amount', 'date', 'kind', 'reference', 'reversal', 'validity']);
  for (const [path, method] of [[`${ROOT}transactions/${data.period}/`, 'GET'], [`${ROOT}expenses/semester/${data.period}/`, 'GET'],
    ...writes()]) {
    const reply = await api(page, path, { method, body: method === 'POST' ? body(path) : undefined });
    assert.equal(reply.status, 403, `${method} ${path}`);
  }
  result.verified.push('SSG Advisor: redacted summaries only; Treasurer ledgers and every write refused with 403');
}

async function student(page) {
  await page.goto(origin + MY_FEES, { waitUntil: 'domcontentloaded' });
  const current = page.getByRole('article', { name: /First semester/ });
  await current.waitFor();
  assert.match(await current.innerText(), /₱300\.00[\s\S]*₱200\.00[\s\S]*₱100\.00/);
  const items = current.getByRole('list', { name: 'Cash payments, oldest first' }).getByRole('listitem');
  assert.equal(await items.count(), 2);
  assert.match(await items.nth(0).innerText(), /Reversed on[\s\S]*RP-\d{8}-[0-9A-F]{8}[\s\S]*no longer counts toward the amount paid/);
  assert.match(await items.nth(1).innerText(), /Replaces:\s*the reversed payment FP-\d{8}-[0-9A-F]{8}/);
  const text = await page.locator('main').innerText();
  for (const hidden of ['Amount entered incorrectly', 'Tessa', 'OR-LIVE/0003']) assert.ok(!text.includes(hidden), `owner view: ${hidden}`);
  await screenshot(page, 'fin07-my-organizational-fee');
  await current.getByRole('button', { name: 'View receipt OR-LIVE/0001' }).click();
  let viewer = page.getByRole('dialog', { name: /^Receipt - / });
  await viewer.getByText('This payment was reversed on', { exact: false }).waitFor();
  const reversed = await checkReceiptValidity(page, viewer, { number: 'OR-LIVE/0001', reversal: REVERSAL, label: 'live-student-reversed',
    evidence: evidence() });
  await screenshot(page, 'fin06-student-reversed-receipt');
  await page.keyboard.press('Escape');
  await viewer.waitFor({ state: 'hidden' });
  await current.getByRole('button', { name: 'View receipt OR-LIVE/0002' }).click();
  viewer = page.getByRole('dialog', { name: /^Receipt - / });
  await viewer.locator('.rp-receipt-number').first().waitFor();
  const valid = await checkReceiptValidity(page, viewer, { number: 'OR-LIVE/0002', reversal: null, label: 'live-student-valid',
    evidence: evidence() });
  sameGeometry(reversed, valid, 'Student');
  await screenshot(page, 'fin07-own-receipt');
  await page.keyboard.press('Escape');
  assert.equal((await api(page, `${MY}receipts/${data.foreign_receipt}/`)).status, 404, "another student's receipt");
  assert.equal((await api(page, `${ROOT}transactions/${data.period}/`)).status, 403, 'staff ledger');
  assert.equal((await api(page, MY, { method: 'POST', body: {} })).status, 405, 'read only');
  for (const [path] of writes()) assert.equal((await api(page, path, { method: 'POST', body: body(path) })).status, 403, path);
  result.verified.push('Student: own fee ₱300.00, paid ₱200.00, balance ₱100.00; reversed payment listed and not counted; '
    + "own receipt PDF; another student's receipt 404; staff ledger 403; POST 405; well-formed staff writes 403");
  result.verified.push('FIN-06 Student receipts: OR-LIVE/0001 shows REVERSED on both copies in the preview, print and PDF; '
    + 'OR-LIVE/0002 shows no mark; same layout and page size');
}

async function studentDisabled(page) {
  assert.equal((await api(page, MY)).status, 503);
  await page.goto(origin + MY_FEES, { waitUntil: 'domcontentloaded' });
  await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
  assert.equal(await page.getByRole('link', { name: 'My organizational fee' }).count(), 0);
  result.verified.push('FIN-07 switch off: 503 and the view hidden');
}

let browser;
try {
  browser = await chromium.launch({ headless: true,
    ...(process.env.PLAYWRIGHT_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH }
      : { channel: process.env.CTUG_TEST_BROWSER_CHANNEL || (process.platform === 'win32' ? 'msedge' : 'chromium') }) });
  for (let attempt = 0; ; attempt++) {
    try { if ((await fetch(origin)).ok) break; } catch { /* the preview server is still starting */ }
    assert.ok(attempt < 100, 'The preview server did not start.');
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  const account = { treasurer: data.treasurer, advisor: data.advisor, student: data.student, 'student-disabled': data.student }[mode];
  assert.ok(account, 'Unrecognized test phase.');
  const { page, context } = await login(browser, account);
  try {
    if (mode === 'treasurer') await treasurer(page);
    else if (mode === 'advisor') await advisor(page);
    else if (mode === 'student') await student(page);
    else await studentDisabled(page);
  } finally {
    await context.close();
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
