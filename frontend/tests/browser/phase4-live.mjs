// INT-04 ISSUE-05: connected React + Django + isolated MySQL, with independent authenticated browser contexts.
import assert from 'node:assert/strict';
import { mkdir, writeFile } from 'node:fs/promises';
import { spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { chromium } from 'playwright-core';
import { checkCompletedDocument } from './clearanceDocument.mjs';
import { checkReceiptValidity } from './receiptValidity.mjs';

const backend = process.env.INT04_LIVE_BACKEND ?? '';
const database = process.env.INT04_LIVE_DATABASE ?? '';
const runId = process.env.INT04_LIVE_RUN ?? '';
const mode = process.env.INT04_LIVE_MODE ?? '';
const password = process.env.INT04_LIVE_PASSWORD;
const data = JSON.parse(process.env.INT04_LIVE_FIXTURE ?? '{}');
const evidence = process.env.INT04_LIVE_EVIDENCE;
assert.match(backend, /^http:\/\/127\.0\.0\.1:[0-9]+$/);
assert.match(database, /^test_ctug_registration_[0-9a-f]{16}$/);
assert.match(runId, /^[0-9a-f]{32}$/);
assert.ok(['payment', 'reversal', 'recovery'].includes(mode), `unsupported mode ${mode}`);
assert.deepEqual(await (await fetch(backend + '/__int04_phase4__/probe/')).json(), { database, run_id: runId });

const probe = createServer();
await new Promise((resolve) => probe.listen(0, '127.0.0.1', resolve));
const port = probe.address().port;
await new Promise((resolve) => probe.close(resolve));
const origin = `http://127.0.0.1:${port}`;
const env = { ...process.env, CTUG_API_TARGET: backend };
for (const name of ['SIGNATURES', 'FINANCE_ENROLLED_STUDENTS', 'FINANCE_PAYMENTS', 'FINANCE_STUDENT_FEES',
  'FINANCE_EXPENSES', 'FINANCE_REVENUE', 'FINANCE_CORRECTIONS', 'CLEARANCE_STUDENT', 'CLEARANCE_AUTOMATIC_SIGNING', 'CLEARANCE_REVIEWS',
  'CLEARANCE_DECISIONS', 'CLEARANCE_MONITORING', 'FINANCIAL_OVERVIEW', 'FINANCE_REPORTS']) {
  env[`VITE_WORKSPACE_${name}_ENABLED`] = '1';
}
delete env.INT04_LIVE_PASSWORD;
const outDir = process.env.INT04_LIVE_VITE_OUT;
assert.ok(outDir, 'the test requires an isolated React build directory');
const viteCli = 'node_modules/vite/bin/vite.js';
if (!existsSync(join(outDir, 'index.html'))) {
  const build = spawnSync(process.execPath, [viteCli, 'build', '--outDir', outDir],
    { env, windowsHide: true, encoding: 'utf-8', timeout: 240000 });
  assert.equal(build.status, 0, build.error?.message ?? build.stderr);
}
const vite = spawn(process.execPath, [viteCli, 'preview', '--outDir', outDir, '--host', '127.0.0.1',
  '--port', String(port), '--strictPort'], { env, windowsHide: true, stdio: 'ignore' });
let browser;
const state = { mode, verified: [] };
const output = evidence ? join(evidence, 'phase4') : null;
if (output) await mkdir(output, { recursive: true });

async function screenshot(page, name) {
  if (!output) return;
  await page.screenshot({ path: join(output, `${name}.png`), fullPage: true, animations: 'disabled' });
}

async function login(id) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, acceptDownloads: true });
  const page = await context.newPage();
  page.setDefaultTimeout(35000);
  page.setDefaultNavigationTimeout(120000);
  await page.route('**/*', (route) => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  await page.goto(origin, { waitUntil: 'domcontentloaded' });
  await page.getByLabel('CTU-G ID', { exact: true }).fill(id);
  await page.getByLabel('Password', { exact: true }).fill(password);
  const answers = [];
  page.on('response', (response) => {
    if (new URL(response.url()).pathname.startsWith('/api/')) {
      answers.push(`${response.request().method()} ${new URL(response.url()).pathname} ${response.status()}`);
    }
  });
  await page.getByRole('button', { name: 'Sign In', exact: true }).last().click();
  try {
    await page.waitForURL(/\/dashboard/);
  } catch (error) {
    const visible = (await page.locator('body').innerText().catch(() => '')).replace(/\s+/g, ' ').slice(0, 600);
    error.message += `\nSign-in diagnostics: ${JSON.stringify({ url: page.url(), answers: answers.slice(-12), visible })}`;
    throw error;
  }
  return { context, page };
}

async function switchRole(page, role) {
  const select = page.getByLabel('Active role');
  await select.waitFor();
  if ((await select.locator('option:checked').innerText()).trim() !== role) {
    const [response] = await Promise.all([
      page.waitForResponse((reply) => new URL(reply.url()).pathname.endsWith('/auth/role-context/')
        && reply.request().method() === 'POST'),
      select.selectOption({ label: role }),
    ]);
    assert.equal(response.status(), 200, `role change to ${role}`);
  }
  await page.waitForFunction((name) => {
    const select = document.getElementById('workspace-role-context');
    return select instanceof HTMLSelectElement && !select.disabled && select.selectedOptions[0]?.textContent?.trim() === name;
  }, role);
}

async function open(page, route) {
  await page.goto(origin + route, { waitUntil: 'domcontentloaded' });
}

async function selectClearance(page) {
  await open(page, '/dashboard?view=my-clearance');
  const period = page.getByRole('region', { name: 'Academic period' }).getByLabel('Academic period');
  await period.waitFor();
  await period.selectOption(String(data.clearance));
  await page.waitForFunction(() => !document.querySelector('[aria-busy="true"].pointer-events-none'));
}

async function recordInitialPayment() {
  const treasurer = await login(data.treasurer);
  try {
    await switchRole(treasurer.page, 'Treasurer');
    await open(treasurer.page, '/dashboard?view=enrolled-students');
    const table = treasurer.page.getByRole('table', { name: /Enrolled students, / });
    await table.waitFor();
    await treasurer.page.getByRole('button', { name: `Record payment for ${data.student}` }).click();
    const form = treasurer.page.getByRole('dialog', { name: 'Record cash payment' });
    await form.getByLabel('Cash amount received (₱)').fill('300');
    await form.getByLabel('Receipt code or number').fill(data.receipt_number);
    await form.getByLabel('Sign this receipt with my current signature').check();
    await form.getByRole('button', { name: 'Review payment' }).click();
    await treasurer.page.getByRole('dialog', { name: 'Record this cash payment?' })
      .getByRole('button', { name: 'Record payment' }).click();
    const receipt = treasurer.page.getByRole('dialog', { name: /^Receipt - / });
    await receipt.getByText(data.receipt_number, { exact: false }).first().waitFor();
    assert.equal(await receipt.locator('.rp-receipt-number').count(), 2);
    await screenshot(treasurer.page, 'initial-payment');
    await receipt.getByRole('button', { name: 'Close' }).click();
    await receipt.waitFor({ state: 'hidden' });
    state.verified.push('Treasurer authenticated in React and recorded the valid full cash payment with signed receipt.');
    return { payment_recorded: true, receipt_number: data.receipt_number, screenshot: 'initial-payment.png' };
  } finally {
    await treasurer.context.close();
  }
}

async function reverseAndRecover() {
  const student = await login(data.student);
  let treasurer;
  try {
    const pdfPage = student.page;
    await selectClearance(pdfPage);
    await pdfPage.getByRole('button', { name: 'View, download or print' }).click();
    const clearancePdf = pdfPage.getByRole('dialog', { name: /^Departmental clearance - / });
    await clearancePdf.getByRole('button', { name: 'Download PDF' }).waitFor();
    assert.equal(await clearancePdf.getByRole('button', { name: 'Download PDF' }).isEnabled(), true);
    await clearancePdf.locator('.cl-copy').first().waitFor();

    const printPage = await student.context.newPage();
    printPage.setDefaultTimeout(35000);
    await printPage.route('**/*', (route) => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
    await selectClearance(printPage);
    await printPage.getByRole('button', { name: 'View, download or print' }).click();
    const clearancePrint = printPage.getByRole('dialog', { name: /^Departmental clearance - / });
    await clearancePrint.locator('.cl-copy').first().waitFor();

    const receiptPage = await student.context.newPage();
    receiptPage.setDefaultTimeout(35000);
    await receiptPage.route('**/*', (route) => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
    await open(receiptPage, '/dashboard?view=my-payments');
    await receiptPage.getByRole('button', { name: `View receipt ${data.receipt_number}` }).click();
    const receiptViewer = receiptPage.getByRole('dialog', { name: /^Receipt - / });
    await receiptViewer.locator('.rp-receipt-number').first().waitFor();
    assert.equal(await receiptViewer.locator('.rp-reversed').count(), 0);
    assert.equal(await clearancePdf.getByRole('button', { name: 'Download PDF' }).isEnabled(), true);
    await screenshot(pdfPage, 'student-open-valid-clearance');
    await screenshot(receiptPage, 'student-open-valid-receipt');
    state.verified.push('Student independently authenticated; valid receipt and clearance were open before payment reversal.');

    treasurer = await login(data.treasurer);
    await switchRole(treasurer.page, 'Treasurer');
    await open(treasurer.page, '/dashboard?view=finance-transactions');
    const transactionPeriod = treasurer.page.getByRole('region', { name: 'Academic period' });
    await transactionPeriod.getByLabel('School year').selectOption(String(data.school_year));
    await transactionPeriod.getByLabel('Semester').selectOption(String(data.period));
    await treasurer.page.getByRole('table', { name: /Organizational fee payments/ }).waitFor();
    await treasurer.page.getByRole('button', { name: /^Reverse payment FP-/ }).click();
    const reversalForm = treasurer.page.getByRole('dialog', { name: 'Reverse payment' });
    await reversalForm.getByLabel('Reason for the reversal').fill('INT-04 connected cross-session reversal');
    await reversalForm.getByRole('button', { name: 'Review reversal' }).click();
    const reversalResponsePromise = treasurer.page.waitForResponse((response) =>
      new URL(response.url()).pathname.includes('/payments/') && new URL(response.url()).pathname.endsWith('/reversal/')
      && response.request().method() === 'POST');
    await treasurer.page.getByRole('dialog', { name: 'Reverse this payment?' })
      .getByRole('button', { name: 'Reverse payment' }).click();
    const done = treasurer.page.getByRole('dialog', { name: 'Reverse payment: done' });
    await done.getByText('Reversal recorded.', { exact: false }).waitFor();
    const reversalResponse = await reversalResponsePromise;
    assert.equal(reversalResponse.status(), 201);
    const reversalData = await reversalResponse.json();
    const reversal = reversalData.payment?.reversal;
    assert.ok(reversal?.reversal_reference || reversal?.reference, 'the live reversal response includes its reference');
    const reversalReference = reversal.reversal_reference ?? reversal.reference;
    state.verified.push('Treasurer independently authenticated and reversed the payment using the real transactions UI.');

    const reportPage = await treasurer.context.newPage();
    reportPage.setDefaultTimeout(35000);
    await reportPage.route('**/*', (route) => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
    await open(reportPage, '/dashboard?view=financial-reports');
    await reportPage.waitForFunction(() => {
      const main = document.querySelector('main');
      if (!main) return false;
      const text = main.innerText;
      return !!main.querySelector('form[aria-label$="filters"]') || /No financial report|report.*unavailable|could not be loaded/i.test(text);
    }, null, { timeout: 30000 }).catch(async () => {
      await screenshot(reportPage, 'treasurer-financial-report-loading');
      throw new Error(`Financial report page did not become ready: ${(await reportPage.locator('main').innerText()).slice(0, 1000)}`);
    });
    const summaryTab = reportPage.getByRole('tab', { name: 'Financial summary' });
    if (await summaryTab.count()) {
      await summaryTab.click();
    } else {
      await reportPage.waitForTimeout(500);
      const visible = (await reportPage.locator('main').innerText()).replace(/\s+/g, ' ').slice(0, 1000);
      console.error(`Financial reports UI diagnostic: ${visible}`);
      await screenshot(reportPage, 'treasurer-financial-report-options');
      assert.match(visible, /Financial summary/, 'the authorized report form is available');
    }
    await reportPage.getByLabel('School year').selectOption(String(data.school_year));
    await reportPage.getByLabel('Semester').selectOption(String(data.period));
    const [reportResponse] = await Promise.all([
      reportPage.waitForResponse((response) => new URL(response.url()).pathname.endsWith('/reports/summary/')
        && response.request().method() === 'GET'),
      reportPage.getByRole('button', { name: 'Generate report' }).click(),
    ]);
    assert.equal(reportResponse.status(), 200);
    const report = await reportResponse.json();
    assert.deepEqual(report.activity.collections, {
      gross: '300.00', gross_count: 1, reversed: '300.00', reversed_count: 1, net: '0.00', net_count: 0,
    });
    assert.deepEqual(report.activity.reversal_events.payments, { amount: '300.00', count: 1 });
    assert.equal(report.integrity.consistent, true);
    if (output) await writeFile(join(output, 'financial-summary-after-reversal.json'), `${JSON.stringify(report, null, 2)}\n`);
    state.verified.push('Authorized Financial summary UI/API reports gross 300, reversed 300, net 0 and a consistent ledger.');
    await screenshot(reportPage, 'treasurer-financial-report-after-reversal');

    let downloadObserved = false;
    pdfPage.on('download', () => { downloadObserved = true; });
    await clearancePdf.getByRole('button', { name: 'Download PDF' }).click();
    await clearancePdf.getByRole('status').filter({ hasText: /clearance changed after the preview was opened/i }).waitFor();
    assert.equal(await clearancePdf.getByRole('button', { name: 'Download PDF' }).isDisabled(), true);
    assert.equal(downloadObserved, false, 'a stale clearance PDF was refused');
    await screenshot(pdfPage, 'student-clearance-export-refused');

    await printPage.evaluate(() => { window.__int04PrintCalls = 0; window.print = () => { window.__int04PrintCalls++; }; });
    await clearancePrint.getByRole('button', { name: 'Print' }).click();
    await clearancePrint.getByRole('status').filter({ hasText: /clearance changed after the preview was opened/i }).waitFor();
    assert.equal(await clearancePrint.getByRole('button', { name: 'Print' }).isDisabled(), true);
    assert.equal(await printPage.evaluate(() => window.__int04PrintCalls), 0, 'a stale clearance print was refused');
    state.verified.push('Already-open stale clearance PDF and Print attempts both revalidated, refreshed, and were refused.');

    await receiptPage.evaluate(() => { window.__int04PrintCalls = 0; window.print = () => { window.__int04PrintCalls++; }; });
    await receiptViewer.getByRole('button', { name: 'Print' }).click();
    await receiptViewer.getByRole('status').filter({ hasText: /receipt changed after the preview was opened/i }).waitFor();
    assert.equal(await receiptPage.evaluate(() => window.__int04PrintCalls), 0, 'stale receipt print waits for review');
    await receiptViewer.getByText('This payment was reversed on', { exact: false }).waitFor();
    const receiptEvidence = await checkReceiptValidity(receiptPage, receiptViewer, {
      number: data.receipt_number, reversal: reversalReference, label: 'int04-reversed-receipt', evidence: output,
    });
    await receiptViewer.getByRole('button', { name: 'Print' }).click();
    await receiptPage.waitForFunction(() => window.__int04PrintCalls === 1);
    assert.deepEqual(receiptEvidence.pdf.stampInk.length, 2);
    state.verified.push('Refreshed reversed receipt PDF and print copy both show REVERSED, reference, timestamp and validity explanation.');
    await screenshot(receiptPage, 'student-reversed-receipt');

    state.reversal = { status: reversalResponse.status(), reference: reversalReference };
    state.report = { status: reportResponse.status(), net: report.activity.collections.net,
      reversed: report.activity.collections.reversed, consistent: report.integrity.consistent };
    state.receipt = { pdf_marked_copies: receiptEvidence.pdf.stampInk.length, print_invoked: true };
    state.clearance = { stale_pdf_refused: true, stale_print_refused: true };
    if (output) await writeFile(join(output, 'phase4-reversal-browser-evidence.json'), `${JSON.stringify(state, null, 2)}\n`);
    return state;
  } finally {
    await student.context.close().catch(() => undefined);
    await treasurer?.context?.close().catch(() => undefined);
  }
}

async function recover() {
  const treasurer = await login(data.treasurer);
  let chair, student;
  try {
    await switchRole(treasurer.page, 'Treasurer');
    await open(treasurer.page, '/dashboard?view=finance-transactions');
    const period = treasurer.page.getByRole('region', { name: 'Academic period' });
    await period.getByLabel('School year').selectOption(String(data.school_year));
    await period.getByLabel('Semester').selectOption(String(data.period));
    await treasurer.page.getByRole('table', { name: /Organizational fee payments/ }).waitFor();
    await treasurer.page.getByRole('button', { name: /^Record corrected payment for FP-/ }).click();
    const correctedForm = treasurer.page.getByRole('dialog', { name: 'Record corrected payment' });
    await correctedForm.getByLabel('Cash amount received (₱)').fill('300');
    await correctedForm.getByLabel('Receipt code or number').fill('INT04-OR-0002');
    await correctedForm.getByLabel('Sign this receipt with my current signature').check();
    await correctedForm.getByRole('button', { name: 'Review payment' }).click();
    await treasurer.page.getByRole('dialog', { name: 'Record this corrected payment?' })
      .getByRole('button', { name: 'Record payment' }).click();
    const correctedReceipt = treasurer.page.getByRole('dialog', { name: /^Receipt - / });
    await correctedReceipt.getByText('INT04-OR-0002', { exact: false }).first().waitFor();
    await correctedReceipt.getByRole('button', { name: 'Close' }).click();
    await correctedReceipt.waitFor({ state: 'hidden' });

    chair = await login(data.chair);
    await open(chair.page, '/dashboard?view=clearance-reviews');
    await chair.page.getByRole('tab', { name: 'Departmental signatories' }).click();
    const requests = chair.page.getByRole('table', { name: 'Clearance requests' });
    await requests.getByRole('row', { name: /Department Chairperson/ }).waitFor();
    await requests.getByRole('button', { name: /^View request of / }).click();
    const detail = chair.page.getByRole('dialog', { name: 'Clearance request' });
    await detail.getByText('Every requirement of this clearance').waitFor();
    await detail.getByRole('button', { name: 'Approve' }).click();
    await chair.page.getByRole('dialog', { name: 'Approve and complete this clearance?' })
      .getByRole('button', { name: 'Approve' }).click();
    await chair.page.getByText('Approved. The clearance is now complete.').waitFor();
    await screenshot(chair.page, 'chairperson-restored-final-approval');

    student = await login(data.student);
    await selectClearance(student.page);
    await student.page.getByRole('button', { name: 'View, download or print' }).click();
    const viewer = student.page.getByRole('dialog', { name: /^Departmental clearance - / });
    await viewer.locator('.cl-copy').first().waitFor();
    const restored = await checkCompletedDocument(student.page, {
      count: 2, label: 'INT04 restored completion', dialog: /^Departmental clearance - /,
      period: /1st\s+Sem/, fileName: /^Clearance-.*\.pdf$/, evidence: output,
    });
    await student.page.evaluate(() => { window.__int04PrintCalls = 0; window.print = () => { window.__int04PrintCalls++; }; });
    await viewer.getByRole('button', { name: 'Print' }).click();
    await student.page.waitForFunction(() => window.__int04PrintCalls === 1);
    await screenshot(student.page, 'student-restored-clearance');
    assert.ok(restored.pages >= 1 && restored.printPages >= 1);

    state.verified.push('Treasurer recorded a signed corrected payment naming the reversal through the real React form.');
    state.verified.push('Chairperson independently approved the new final request in the live React review UI.');
    state.verified.push('Student reloaded the authorized latest completion; both-copy clearance PDF and print passed.');
    state.recovery = { corrected_payment: 'INT04-OR-0002', completion_pdf: true, completion_print: true };
    if (output) await writeFile(join(output, 'phase4-recovery-browser-evidence.json'), `${JSON.stringify(state, null, 2)}\n`);
    return state;
  } finally {
    await treasurer.context.close().catch(() => undefined);
    await chair?.context?.close().catch(() => undefined);
    await student?.context?.close().catch(() => undefined);
  }
}

try {
  for (let waited = 0; waited < 200; waited++) {
    if (await fetch(origin).then((response) => response.ok).catch(() => false)) break;
    await new Promise((resolve) => setTimeout(resolve, 25));
  }
  assert.ok(await fetch(origin).then((response) => response.ok).catch(() => false), 'Vite preview started');
  browser = await chromium.launch({ headless: true,
    ...(process.env.PLAYWRIGHT_EXECUTABLE_PATH
      ? { executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH }
      : { channel: process.env.CTUG_TEST_BROWSER_CHANNEL || (process.platform === 'win32' ? 'msedge' : 'chromium') }),
  });
  const result = mode === 'payment' ? await recordInitialPayment()
    : mode === 'reversal' ? await reverseAndRecover() : await recover();
  console.log(JSON.stringify(result));
} finally {
  await browser?.close();
  vite.kill();
}
