// Invoked by backend/scripts/verify_phase3_live.py against its own LiveServerTestCase (React + Django + disposable MySQL).
// WF-06 Phase 3 (CL-03 to CL-08) through the production build: real sign-in, role contexts, CSRF, POSTs and database
// rows. Each phase signs in as one synthetic account; the Python side checks every write in the database.
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync } from 'node:fs';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { chromium } from 'playwright-core';
import { checkCompletedDocument, readDocument } from './clearanceDocument.mjs';

const backend = process.env.P3_LIVE_BACKEND ?? '';
const database = process.env.P3_LIVE_DATABASE ?? '';
const runId = process.env.P3_LIVE_RUN ?? '';
const mode = process.env.P3_LIVE_MODE;
const password = process.env.P3_LIVE_PASSWORD;
const data = JSON.parse(process.env.P3_LIVE_FIXTURE ?? '{}');
const output = process.env.P3_LIVE_EVIDENCE;
assert.match(backend, /^http:\/\/127\.0\.0\.1:[0-9]+$/);
assert.match(database, /^test_ctug_registration_[0-9a-f]{16}$/);
assert.match(runId, /^[0-9a-f]{32}$/);
assert.deepEqual(await (await fetch(backend + '/__phase3__/probe/')).json(), { database, run_id: runId });

const probe = createServer();
await new Promise((resolve) => probe.listen(0, '127.0.0.1', resolve));
const port = probe.address().port;
await new Promise((resolve) => probe.close(resolve));
const origin = `http://127.0.0.1:${port}`;
const env = { ...process.env, CTUG_API_TARGET: backend };
for (const name of ['SIGNATURES', 'CLEARANCE_STUDENT', 'CLEARANCE_AUTOMATIC_SIGNING', 'CLEARANCE_REVIEWS', 'CLEARANCE_MONITORING',
  'FINANCE_ENROLLED_STUDENTS', 'FINANCE_PAYMENTS']) {
  env[`VITE_WORKSPACE_${name}_ENABLED`] = '1';
}
delete env.P3_LIVE_PASSWORD;
const outDir = process.env.P3_LIVE_VITE_OUT;
assert.ok(outDir, 'The test requires its own frontend output directory.');
const viteCli = 'node_modules/vite/bin/vite.js';
if (!existsSync(join(outDir, 'index.html'))) {
  const build = spawnSync(process.execPath, [viteCli, 'build', '--outDir', outDir], { env, windowsHide: true, encoding: 'utf-8', timeout: 240000 });
  assert.equal(build.status, 0, build.error?.message ?? build.stderr);
}
const vite = spawn(process.execPath, [viteCli, 'preview', '--outDir', outDir, '--host', '127.0.0.1', '--port', String(port),
  '--strictPort'], { env, windowsHide: true, stdio: 'ignore' });
const ROOT = '/api/v1/clearance/';
const MY = `${ROOT}my-clearance/`;
const MY_CLEARANCE = '/dashboard?view=my-clearance';
const MY_SIGNATURE = '/dashboard?view=my-signature';
const REVIEWS = '/dashboard?view=clearance-reviews';
const MONITORING = '/dashboard?view=clearance-monitoring';
const TRANSACTIONS = '/dashboard?view=finance-transactions';
const result = { mode, verified: [] };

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
  // Diagnostics only: a sign-in that does not reach the dashboard reports the API answers and the visible page.
  const answers = [];
  page.on('response', (reply) => {
    const path = new URL(reply.url()).pathname;
    if (path.startsWith('/api/')) answers.push(`${reply.request().method()} ${path} ${reply.status()}`);
  });
  await page.getByRole('button', { name: 'Sign In', exact: true }).last().click();
  try {
    await page.waitForURL(/\/dashboard/);
  } catch (error) {
    const visible = (await page.locator('body').innerText().catch(() => '')).replace(/\s+/g, ' ').slice(0, 600);
    const note = `Sign-in diagnostics: ${JSON.stringify({ url: page.url(), answers: answers.slice(-12), visible })}`;
    console.error(note);
    error.message += `\n${note}`;
    if (error.stack) error.stack += `\n${note}`;
    throw error;
  }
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

async function api(page, path, { method = 'GET', body, csrf = true } = {}) {
  return page.evaluate(async ({ p, m, payload, withToken }) => {
    const headers = { Accept: 'application/json' };
    if (m !== 'GET') {
      headers['Content-Type'] = 'application/json';
      if (withToken) headers['X-CSRFToken'] = (await (await fetch('/api/v1/auth/csrf/')).json()).csrfToken;
    }
    const response = await fetch(p, { method: m, headers, body: payload === undefined ? undefined : JSON.stringify(payload) });
    return { status: response.status, data: await response.json().catch(() => null) };
  }, { p: path, m: method, payload: body, withToken: csrf });
}

async function open(page, view) {
  await page.goto(origin + view, { waitUntil: 'domcontentloaded' });
}

async function giveConsent(page, label) {
  await open(page, MY_SIGNATURE);
  const card = page.getByRole('article', { name: label });
  await card.waitFor();
  assert.match(await card.innerText(), /Inactive[\s\S]*No active consent/);
  await card.getByRole('button', { name: 'Give consent' }).click();
  const dialog = page.getByRole('dialog', { name: 'Give consent to automatic signing?' });
  const confirm = dialog.getByRole('button', { name: 'Give consent' });
  assert.equal(await confirm.isDisabled(), true, 'the statement must be confirmed first');
  await dialog.getByLabel('I have read this statement and give my consent for this purpose only.').check();
  await confirm.click();
  await page.getByText('Consent given. From now on', { exact: false }).waitFor();
  await card.getByText('Consent given', { exact: false }).waitFor();
  return card;
}

async function treasurer(page) {
  await switchRole(page, 'Treasurer');
  await giveConsent(page, 'Organization Treasurer signature on settled clearances');
  await screenshot(page, 'p3-treasurer-consent');
  result.verified.push('Treasurer: consent to the Organization Treasurer line given in My signature after reading and ticking the statement');
}

/** The signed receipt through the real Transactions view: both copies load the private PNG (Accept: image/png). */
async function treasurerReceipt(page) {
  await switchRole(page, 'Treasurer');
  await open(page, TRANSACTIONS);
  await page.getByRole('button', { name: 'Preview receipt OR-P3/0001' }).click();
  const viewer = page.getByRole('dialog', { name: /^Receipt - / });
  await viewer.locator('.rp-receipt-number').first().waitFor();
  const loaded = await page.waitForFunction(() => {
    const images = [...document.querySelectorAll('dialog[open] img.rp-sig-image')];
    return images.length === 2 && images.every((img) => img.complete && img.naturalWidth > 0);
  }, null, { timeout: 15000 }).then(() => true, () => false);
  assert.ok(loaded, `the receipt should show the stored signature on both copies: ${await viewer.innerText()}`);
  const fetched = await page.evaluate(async (path) => {
    const response = await fetch(path, { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'image/png' } });
    return { status: response.status, type: response.headers.get('content-type'), size: (await response.blob()).size };
  }, `/api/v1/finance/operations/receipts/${data.receipt}/signature/`);
  assert.deepEqual(fetched, { status: 200, type: 'image/png', size: data.receipt_bytes });
  await screenshot(page, 'p3-treasurer-signed-receipt');
  result.verified.push('Treasurer: the signed receipt OR-P3/0001 shows the stored signature on both copies (Accept: image/png 200)');
}

async function student(page) {
  await open(page, MY_CLEARANCE);
  const current = page.getByRole('article').first();
  await current.getByRole('heading', { name: 'Automatic signatures' }).waitFor();
  let text = await current.innerText();
  assert.match(text, /Your signature \(Student\)\s*Not signed yet[\s\S]*Give your consent to automatic signing in My signature/);
  assert.match(text, /Organization Treasurer\s*Signed[\s\S]*signed by the Treasurer who recorded it/);
  assert.match(text, /Organizational fee\s*Settled/);
  await current.getByRole('button', { name: 'Open My signature' }).click();
  await giveConsent(page, 'Student signature on my semester clearance');

  await open(page, MY_CLEARANCE);
  await page.getByRole('article').first().getByRole('heading', { name: 'Automatic signatures' }).waitFor();
  text = await page.getByRole('article').first().innerText();
  assert.match(text, /Your signature \(Student\)\s*Signed/, 'consent signs the Student line at once');
  await page.getByRole('button', { name: 'Request clearance' }).click();
  const dialog = page.getByRole('dialog', { name: 'Request clearance?' });
  const items = await dialog.getByRole('listitem').allInnerTexts();
  assert.equal(items.length, 5, items.join('\n'));
  assert.ok(!items.some((item) => /Treasurer|Student's signature|Chairperson/.test(item)), items.join('\n'));
  await dialog.getByRole('button', { name: 'Request clearance' }).click();
  await page.getByText('Your clearance request was submitted.').waitFor();
  assert.equal(await page.getByRole('button', { name: 'Request clearance' }).isDisabled(), true);
  await screenshot(page, 'p3-student-requested');

  // In progress: preview only, with the two recorded automatic signatures; nothing to download or print.
  await page.getByRole('button', { name: 'Preview document' }).click();
  const viewer = page.getByRole('dialog', { name: /^Departmental clearance - / });
  await viewer.getByText('This clearance is still in progress.', { exact: false }).waitFor();
  assert.equal(await viewer.getByRole('button', { name: 'Download PDF' }).isDisabled(), true);
  assert.equal(await viewer.getByRole('button', { name: 'Print' }).isDisabled(), true);
  assert.equal(await page.locator('.clearance-print-root').count(), 0);
  const settled = await page.waitForFunction(() => {
    const images = [...document.querySelectorAll('dialog.clearance-viewer img.cl-sig-inline, dialog.clearance-viewer img.cl-sig-img')];
    return images.length === 4 && images.every((img) => img.complete && img.naturalWidth > 0);
  }, null, { timeout: 15000 }).then(() => true, () => false);
  if (!settled) {
    const seen = await page.evaluate(() => ({
      images: [...document.querySelectorAll('dialog.clearance-viewer img')].map((img) => [img.className, img.complete, img.naturalWidth]),
      blocks: [...document.querySelectorAll('dialog.clearance-viewer .cl-copy:first-of-type .cl-sig-block')].map((b) => b.innerText),
      notes: [...document.querySelectorAll('dialog.clearance-viewer [role="status"]')].map((n) => n.innerText),
    }));
    assert.fail(`the in-progress preview should show the two recorded signatures on both copies: ${JSON.stringify(seen)}`);
  }
  const { preview } = await readDocument(page);
  assert.deepEqual([preview.copies, preview.same, preview.rows, preview.images], [2, true, [9, 9], [2, 2]]);
  await screenshot(page, 'p3-student-preview');
  await page.keyboard.press('Escape');

  // Ownership, authority and CSRF refusals on the live API.
  assert.equal((await api(page, `${MY}?clearance_id=${data.other}`)).status, 404, "another student's clearance");
  assert.equal((await api(page, `${MY}${data.other}/document/`)).status, 404, "another student's document");
  assert.equal((await api(page, `${MY}${data.other}/request/`, { method: 'POST', body: {} })).status, 404, "another student's request");
  assert.equal((await api(page, `${MY}${data.clearance}/request/`, { method: 'POST', body: {}, csrf: false })).status, 403, 'CSRF');
  assert.equal((await api(page, `${ROOT}monitoring/?semester_id=${data.period}`)).status, 403, 'monitoring');
  assert.equal((await api(page, `${ROOT}reviews/subject/`)).status, 403, 'reviews');
  assert.equal((await api(page, `${ROOT}reviews/requests/${data.lab_request ?? 1}/decision/`,
    { method: 'POST', body: { decision: 'approve', confirmed: true } })).status, 403, 'decision');
  result.verified.push('Student: consent signed the Student line at once; Treasurer line signed by the processing Treasurer; '
    + 'one Request clearance listed five manual requirements; in-progress preview with two signatures, no PDF or print; '
    + "another student's clearance, document and request 404; no CSRF 403; monitoring, reviews and decisions 403");
}

async function reviewTable(page) {
  await open(page, REVIEWS);
  const table = page.getByRole('table', { name: 'Clearance requests' });
  await table.waitFor();
  return table;
}

async function instructor(page) {
  const table = await reviewTable(page);
  assert.equal(await table.getByRole('row').count(), 3, 'IT 101 and MATH 101');
  await table.getByRole('row', { name: /MATH 101/ }).getByRole('button', { name: 'Reject' }).click();
  const reject = page.getByRole('dialog', { name: 'Reject this request?' });
  assert.equal(await reject.getByRole('button', { name: 'Reject request' }).isDisabled(), true);
  await reject.getByLabel('Reason for the rejection').fill('Laboratory manual not returned.');
  await reject.getByRole('button', { name: 'Reject request' }).click();
  await page.getByText('The request was rejected with your remarks.').waitFor();
  await table.getByRole('row', { name: /IT 101/ }).getByRole('button', { name: 'Approve' }).click();
  await page.getByRole('dialog', { name: 'Approve this request?' }).getByRole('button', { name: 'Approve' }).click();
  await page.getByText('Approved. Your signature was applied.').waitFor();
  await page.getByRole('combobox', { name: 'Status' }).selectOption('rejected');
  await table.getByText('“Laboratory manual not returned.”').waitFor();
  await screenshot(page, 'p3-instructor-reviews');
  assert.equal((await api(page, `${ROOT}reviews/requests/${data.lab_request}/decision/`,
    { method: 'POST', body: { decision: 'approve', confirmed: true } })).status, 404, 'a request assigned to someone else');
  assert.equal((await api(page, `${ROOT}monitoring/?semester_id=${data.period}`)).status, 403, 'monitoring');
  result.verified.push('Instructor: Subject queue with the two subjects; MATH 101 rejected with remarks (Reject disabled until remarks); '
    + "IT 101 approved; rejected history shows the remarks; another signatory's request 404; monitoring 403");
}

async function studentAgain(page) {
  await open(page, MY_CLEARANCE);
  const table = page.getByRole('table', { name: 'Clearance requirements' });
  await table.waitFor();
  assert.match(await table.innerText(), /MATH 101[\s\S]*Rejected[\s\S]*Laboratory manual not returned\./);
  await page.getByRole('button', { name: 'Request MATH 101 again' }).click();
  await page.getByRole('dialog', { name: 'Request this requirement again?' }).getByRole('button', { name: 'Request again' }).click();
  await page.getByText('Your clearance request was submitted.').waitFor();
  assert.equal(await page.getByRole('button', { name: /^Request .* again$/ }).count(), 0);
  result.verified.push('Student: saw the rejection remarks and requested MATH 101 again (only that requirement)');
}

async function instructorBatch(page) {
  const table = await reviewTable(page);
  assert.equal(await table.getByRole('row').count(), 2, 'only the new attempt is pending');
  assert.match(await table.innerText(), /MATH 101[\s\S]*Attempt 2/);
  await table.getByRole('checkbox', { name: /MATH 101/ }).check();
  await page.getByRole('button', { name: 'Approve selected (1)' }).click();
  await page.getByRole('dialog', { name: 'Approve 1 selected request?' }).getByRole('button', { name: 'Approve selected' }).click();
  const results = page.getByRole('region', { name: 'Batch approval results' });
  await results.waitFor();
  assert.match(await results.innerText(), /1 of 1 selected request approved\./);
  result.verified.push('Instructor: the second attempt approved through an explicit one-item batch');
}

async function chair(page) {
  await open(page, REVIEWS);
  await page.getByRole('tab', { name: 'Departmental signatories' }).click();
  const table = page.getByRole('table', { name: 'Clearance requests' });
  await table.getByRole('row', { name: /Department Chairperson/ }).waitFor();
  await table.getByRole('button', { name: /^View request of / }).click();
  const detail = page.getByRole('dialog', { name: 'Clearance request' });
  await detail.getByText('Every requirement of this clearance').waitFor();
  assert.match(await detail.innerText(), /created automatically/);
  await detail.getByRole('button', { name: 'Approve' }).click();
  await page.getByRole('dialog', { name: 'Approve and complete this clearance?' }).getByRole('button', { name: 'Approve' }).click();
  await page.getByText('Approved. The clearance is now complete.').waitFor();
  await screenshot(page, 'p3-chair-final');
  assert.equal((await api(page, `${ROOT}reviews/requests/${data.final}/decision/`,
    { method: 'POST', body: { decision: 'approve', confirmed: true } })).status, 409, 'already decided');
  result.verified.push('Department Chairperson: the automatic final request (every requirement shown) approved in the browser; '
    + 'the clearance completed at once; a repeated approval 409');
}

async function signatureDigests(page, ids) {
  return page.evaluate(async ({ base, list }) => {
    const found = {};
    for (const id of list) {
      const response = await fetch(`${base}${id}/`, { headers: { Accept: 'image/png' } });
      const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', await response.arrayBuffer()));
      found[id] = [response.status, [...digest].map((b) => b.toString(16).padStart(2, '0')).join('')];
    }
    return found;
  }, { base: `${MY}${data.clearance}/document/signatures/`, list: ids });
}

/** Views, downloads and prints the completed document; returns what was rendered and the record it came from. */
async function renderDocument(page, label) {
  const images = [];
  page.on('request', (request) => {
    const path = new URL(request.url()).pathname;
    if (path.includes('/document/signatures/')) images.push(path);
  });
  await open(page, MY_CLEARANCE);
  await page.getByRole('button', { name: 'View, download or print' }).click();
  const term = data.term, year = data.academic_year;
  const escape = (value) => value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const fingerprint = {};
  const check = await checkCompletedDocument(page, { count: data.subjects.length, label, evidence: output ?? null, fingerprint,
    dialog: new RegExp(`^Departmental clearance - ${escape(term)} Sem, AY ${escape(year)}`),
    period: new RegExp(`${escape(term)}\\s+Sem, AY\\s+${escape(year)}`),
    fileName: new RegExp(`^Clearance-[\\w.-]+-${escape(data.ctug_id)}-${escape(term)}-Sem-[\\w.-]+\\.pdf$`) });
  assert.deepEqual(check, { pages: 1, printPages: 1 });
  const { print } = await readDocument(page);
  assert.ok(print.text.includes(data.name), 'the Student name of the record');
  for (const code of data.subjects) assert.ok(print.text.includes(code), code);
  assert.ok(images.length >= 8 && images.every((path) => path.startsWith(`${MY}${data.clearance}/document/signatures/`)),
    'only the own document signatures are fetched');
  const record = (await api(page, `${MY}${data.clearance}/document/`)).data;
  const ids = [...record.subjects, ...record.left, ...record.right].map((line) => line.signoff_id);
  return { fingerprint, record, images: await signatureDigests(page, ids) };
}

async function studentDocument(page) {
  result.rendered = await renderDocument(page, 'p3-live-document');
  await screenshot(page, 'p3-student-document');
  assert.equal((await api(page, `${MY}${data.clearance}/document/signatures/999999/`)).status, 404, 'no such approval');
  result.verified.push(`Student: completed document with ${data.subjects.length} subjects, nine rows, eight recorded signatures on both `
    + 'copies; PDF on one Legal page within 3 mm margins with every signature drawn; print on Legal; no clipping');
}

async function studentDocumentHistory(page) {
  // After every later change (see verify_phase3_live.py), the completed document must render exactly as before.
  const now = await renderDocument(page, 'p3-live-document-history');
  const before = data.rendered;
  assert.deepEqual(now.record, before.record, 'the same document record');
  assert.deepEqual(now.images, before.images, 'the same signature versions');
  for (const key of ['previewText', 'printText', 'fileName', 'pageImages', 'sigInk', 'copyInk', 'pages', 'printPages']) {
    assert.deepEqual(now.fingerprint[key], before.fingerprint[key], `the same ${key}`);
  }
  for (const text of [now.fingerprint.previewText, now.fingerprint.printText]) {
    assert.ok(text.includes(data.name) && text.includes(data.ctug_id), 'the captured name and CTU-G ID');
    for (const later of data.later) assert.ok(!text.includes(later), `no later value (${later})`);
  }
  await screenshot(page, 'p3-student-document-history');
  result.verified.push('Student, after later changes to the name, CTU-G ID, course code, signatory names, appointments, the class '
    + 'adviser and every signature: the same document record, the same signature versions, identical preview and print text, '
    + 'the same download name and byte-identical PDF page images');
}

async function admin(page) {
  await open(page, MONITORING);
  const table = page.getByRole('table', { name: 'Clearances' });
  await table.waitFor();
  assert.match(await page.locator('main').innerText(), /Clearances\s*2[\s\S]*Cleared\s*1[\s\S]*In progress\s*1/);
  await table.getByRole('button', { name: /^View clearance of Maria/ }).click();
  const detail = page.getByRole('dialog', { name: 'Clearance details' });
  await detail.getByText('Read only. Signature images are not shown here', { exact: false }).waitFor();
  assert.match(await detail.innerText(), /Final approval: Carlo Chair/);
  assert.equal(await detail.locator('img').count(), 0);
  assert.equal(await detail.getByRole('button', { name: /Approve|Reject|Sign/ }).count(), 0);
  await screenshot(page, 'p3-admin-monitoring');
  assert.equal((await api(page, `${ROOT}reviews/requests/${data.final}/decision/`,
    { method: 'POST', body: { decision: 'approve', confirmed: true } })).status, 404, 'no School Admin approval');
  assert.equal((await api(page, `${MY}${data.clearance}/document/`)).status, 403, 'not the Student');
  result.verified.push('School Admin: monitoring 2 clearances (1 cleared); details with the final approval and no images or '
    + "actions; a decision on the final request 404; the Student's document 403");
}

async function studentDisabled(page) {
  assert.equal((await api(page, MY)).status, 503);
  await open(page, MY_CLEARANCE);
  await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
  assert.equal(await page.getByRole('link', { name: 'My clearance' }).count(), 0);
  result.verified.push('My clearance switch off: 503 and the view hidden');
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
  const phases = {
    treasurer: [data.treasurer, treasurer], 'treasurer-receipt': [data.treasurer, treasurerReceipt], student: [data.student, student], instructor: [data.instructor, instructor],
    'student-again': [data.student, studentAgain], 'instructor-batch': [data.instructor, instructorBatch], chair: [data.chair, chair],
    'student-document': [data.student, studentDocument], admin: [data.admin, admin], 'student-disabled': [data.student, studentDisabled],
    'student-document-history': [data.student_login ?? data.student, studentDocumentHistory],
  };
  assert.ok(phases[mode], 'Unrecognized test phase.');
  const [account, run] = phases[mode];
  const { page, context } = await login(browser, account);
  try {
    await run(page);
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
