// WF-07 FIN-03 cash payments and receipts: record flow, retry safety, receipt viewer, PDF and print output, history,
// transactions and the daily chart, with a stateful synthetic API (no real accounts, database or credentials).
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import { crc32, deflateSync } from 'node:zlib';
import { contrastReport, DASHBOARD_TEXT } from './contrastProbe.mjs';
import { checkReceiptValidity } from './receiptValidity.mjs';
import { scene } from './registrationHarness.mjs';

process.env.VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED = '1';
process.env.VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED = '1';
process.env.VITE_WORKSPACE_FINANCE_PAYMENTS_ENABLED = '1';

const STUDENTS = '/dashboard?view=enrolled-students';
const TRANSACTIONS = '/dashboard?view=finance-transactions';
const OVERVIEW = '/dashboard?view=finance-overview';
const ROOT = '/api/v1/finance/operations/';
const PRIVATE = 'PRIVATE-SERVER-DETAIL';
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Active', school_year_id: 2,
  school_year_label: '2026–2027', start_date: '2026-08-10', end_date: '2026-12-18' };
const collection = { state: 'open', can_collect: true, effective_start_date: '2026-08-10', semester_start_date: '2026-08-10',
  source: 'semester_start', adjusted_start_date: null, setting_version: null, editable: true, today: '2026-12-08' };
const section = { section_id: 7, name: 'BSIT 1-A', short_name: '1-A' };
const treasurer = { account_id: 5, ctug_id: 'TEST-TREASURER', full_name: 'Juan Santos' };
const LONG_NAME = 'DELA CRUZ-VILLANUEVA Y SANTOS DE LOS REYES, MARIA CONCEPCION ESPERANZA LOURDES ANGELICA';
const cents = (amount) => Math.round(Number(amount) * 100);
const money = (value) => `${Math.trunc(value / 100)}.${String(value % 100).padStart(2, '0')}`;

/** A 60×24 transparent PNG with a black diagonal stroke (a stand-in signature; no real signature is used). */
function signaturePng() {
  const width = 60, height = 24;
  const raw = Buffer.alloc((width * 4 + 1) * height);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      if (Math.abs(Math.round((x * height) / width) - y) <= 1) raw.writeUInt32BE(0x000000ff, y * (width * 4 + 1) + 1 + x * 4);
    }
  }
  const chunk = (type, data) => {
    const length = Buffer.alloc(4); length.writeUInt32BE(data.length);
    const crc = Buffer.alloc(4); crc.writeUInt32BE(crc32(Buffer.concat([Buffer.from(type), data])));
    return Buffer.concat([length, Buffer.from(type), data, crc]);
  };
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0); header.writeUInt32BE(height, 4); header[8] = 8; header[9] = 6;
  return Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), chunk('IHDR', header),
    chunk('IDAT', deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]);
}

function server({ canSign = false, loseFirstResponse = false, takenNumber = null, name = 'DELA CRUZ, MARIA' } = {}) {
  const fee = 150000;
  const payments = [];
  const posts = [];
  const paid = () => payments.reduce((sum, entry) => sum + entry.amount, 0);
  const figures = () => {
    const balance = fee - paid();
    return { obligation_id: 51, fee: money(fee), paid: money(paid()), balance: money(balance),
      status: balance === 0 ? 'Paid' : paid() ? 'Partial' : 'Unpaid', zero_fee: false };
  };
  const ref = (entry) => ({ payment_id: entry.id, reference: entry.reference, sequence: entry.sequence, amount: money(entry.amount),
    balance_before: money(entry.before), balance_after: money(entry.after), status_after: entry.after === 0 ? 'Paid' : 'Partial',
    method: 'Cash', recorded_at: '2026-12-08T02:00:00.123456+00:00', processed_by: treasurer,
    receipt: { receipt_id: entry.id + 10, receipt_number: entry.number, signed: entry.signed }, obligation_id: 51,
    validity: 'valid', reversal: null, corrects: null });
  const receipt = (entry) => ({ receipt_id: entry.id + 10, receipt_number: entry.number, payment_reference: entry.reference,
    payment_id: entry.id, obligation_id: 51, issued_at: '2026-12-08T02:00:00.123456+00:00',
    content: { layout: 'ssg-treasurer-acknowledgement-v1', receipt_number: entry.number, date: '2026-12-08', name,
      id_number: '2026001', course_year_section: 'BSIT 1-A', school_year_semester: '2026–2027 - 1st Semester', currency: 'PHP',
      amount: money(entry.amount), amount_in_words: entry.amount === 30000 ? 'Three Hundred Pesos Only' : 'One Thousand Two Hundred Pesos Only',
      status: entry.after === 0 ? 'Paid' : 'Partial', received_by: 'JUAN SANTOS', signed: entry.signed },
    content_sha256: 'b'.repeat(64), signature: { status: entry.signed ? 'signed' : 'unsigned' },
    validity: { status: 'valid', reversal: null } });
  const actions = { payment_history: { status: 'available' }, record_payment: { status: 'available', can_sign: canSign } };
  const handle = async ({ path, request, route, respond }) => {
    const url = new URL(request.url());
    if (path === '/api/v1/auth/session/') return respond({ authenticated: true, account: { school_id: 'TEST-TREASURER', roles: ['Student', 'Treasurer'] },
      permissions: ['finance.summary.read', 'finance.payments.record', 'finance.payments.read', 'finance.receipts.issue'],
      role_context: { enabled: true, active_role_id: 5, choices: [{ role_id: 5, role_name: 'Treasurer' }] },
      finance: { overview: true, collection_settings: true, enrolled_students: true, transactions: true, record_payment: true } });
    if (!path.startsWith(ROOT)) return respond({ error: { code: 'not_found' } }, 404);
    if (path === `${ROOT}periods/`) return respond({ results: [semester] });
    if (path === `${ROOT}students/9/`) {
      return respond({ semester, viewer: { mode: 'treasurer' }, page: 1, page_size: 25, total: 1,
        results: [{ participation_id: 31, student: { account_id: 41, ctug_id: '2026001', full_name: 'Maria Dela Cruz' }, course_code: 'BSIT',
          year_level: 1, section, ...figures() }], sections: [section], collection, actions });
    }
    if (path === `${ROOT}obligations/51/`) {
      return respond({ ...figures(), semester, student: { account_id: 41, ctug_id: '2026001', full_name: 'Maria Dela Cruz' },
        course_code: 'BSIT', year_level: 1, section, fee_revision_number: 2, currency: 'PHP', assessed_at: '2026-08-12T01:00:00+00:00',
        settled_at: paid() === fee ? '2026-12-08T02:00:00+00:00' : null, settled_without_payment: false,
        payment_history: { status: 'available', results: payments.map(ref) }, collection, actions });
    }
    if (path === `${ROOT}payments/` && request.method() === 'POST') {
      const body = request.postDataJSON();
      posts.push(body);
      const replay = payments.find((entry) => entry.key === body.idempotency_key);
      if (replay) return respond({ replayed: true, payment: ref(replay), receipt: receipt(replay), obligation: figures(),
        signature: { requested: body.sign_receipt, applied: replay.signed } });
      if (body.receipt_number === takenNumber) return respond({ error: { code: 'finance_conflict', reason: 'receipt_number_taken', message: PRIVATE } }, 409);
      const before = fee - paid();
      if (cents(body.expected_balance) !== before) return respond({ error: { code: 'finance_conflict', reason: 'balance_changed' } }, 409);
      const entry = { id: 61 + payments.length, sequence: payments.length + 1, key: body.idempotency_key, amount: cents(body.amount),
        before, after: before - cents(body.amount), number: body.receipt_number, signed: canSign && body.sign_receipt,
        reference: `FP-20261208-0A1B2C${String(payments.length + 10).padStart(2, '0')}` };
      payments.push(entry);
      if (loseFirstResponse && posts.length === 1) return respond({ error: { code: 'finance_unavailable', message: PRIVATE } }, 503);
      return respond({ replayed: false, payment: ref(entry), receipt: receipt(entry), obligation: figures(),
        signature: { requested: body.sign_receipt, applied: entry.signed } }, 201);
    }
    const receiptMatch = /^\/api\/v1\/finance\/operations\/receipts\/(\d+)\/(signature\/)?$/.exec(path);
    if (receiptMatch) {
      const entry = payments.find((item) => item.id + 10 === Number(receiptMatch[1]));
      if (!entry) return respond({ error: { code: 'not_found' } }, 404);
      if (receiptMatch[2]) {
        if (!entry.signed) return respond({ error: { code: 'not_found' } }, 404);
        return route.fulfill({ status: 200, contentType: 'image/png', headers: { 'Cache-Control': 'no-store' }, body: signaturePng() });
      }
      return respond(receipt(entry));
    }
    if (path === `${ROOT}transactions/9/`) {
      const rows = [...payments].reverse().map((entry) => ({ ...ref(entry), student: { account_id: 41, ctug_id: '2026001', full_name: 'Maria Dela Cruz' } }));
      return respond({ semester, viewer: { mode: 'treasurer' }, filters: { date_from: url.searchParams.get('date_from'), date_to: url.searchParams.get('date_to') },
        page: 1, page_size: 25, total: rows.length, valid_count: rows.length, total_amount: money(paid()), results: rows });
    }
    if (path === `${ROOT}overview/9/`) {
      const f = figures();
      return respond({ semester, viewer: { mode: 'treasurer' }, filters: { date_from: null, date_to: null }, collection: { ...collection, can_edit: true },
        position: { scope: 'semester_current', total_obligations: f.fee, collected: f.paid, outstanding: f.balance,
          collected_source: 'settlement_projection', obligation_count: 1, paid_count: f.status === 'Paid' ? 1 : 0, partial_count: f.status === 'Partial' ? 1 : 0,
          unpaid_count: f.status === 'Unpaid' ? 1 : 0, zero_fee_count: 0, participation_count: 1, missing_obligation_count: 0,
          collection_progress_percent: (paid() / fee * 100).toFixed(2), collection_progress_reason: null, payment_recording: { status: 'available' } },
        activity: { scope: 'semester_to_date', fees_assessed: { status: 'available', amount: f.fee, count: 1, zero_fee_count: 0 },
          organizational_fees_collected: { status: 'available', amount: f.paid, count: payments.length },
          other_revenue: { status: 'unavailable', amount: null, dependency: 'FIN-05' }, expenses: { status: 'unavailable', amount: null, dependency: 'FIN-04' },
          net_cash_inflow: { status: 'unavailable', amount: null, dependency: 'FIN-04/FIN-05' }, reversals: { status: 'not_applicable', dependency: 'FIN-06' } },
        charts: { settlement: [{ status: 'Paid', count: f.status === 'Paid' ? 1 : 0 }, { status: 'Partial', count: f.status === 'Partial' ? 1 : 0 },
          { status: 'Unpaid', count: f.status === 'Unpaid' ? 1 : 0 }],
        position: [{ key: 'collected', amount: f.paid }, { key: 'outstanding', amount: f.balance }],
        daily_collections: { status: 'available', days: [{ date: '2026-12-06', amount: '0.00', count: 0 }, { date: '2026-12-07', amount: '200.00', count: 1 },
          { date: '2026-12-08', amount: f.paid, count: payments.length }] } } });
    }
    return respond({ error: { code: 'not_found', message: PRIVATE } }, 404);
  };
  return { handle, posts, payments };
}

async function recordPayment(page, amount, number, { sign = false } = {}) {
  await page.getByRole('button', { name: 'Record payment for 2026001' }).click();
  const dialog = page.getByRole('dialog', { name: 'Record cash payment' });
  const receiptField = dialog.getByLabel('Receipt code or number');
  assert.equal(await receiptField.inputValue(), '');
  assert.equal(await receiptField.getAttribute('placeholder'), null);
  await dialog.getByLabel('Cash amount received (₱)').fill(amount);
  await receiptField.fill(number);
  if (sign) await dialog.getByLabel(/Sign this receipt with my current signature/).check();
  await dialog.getByRole('button', { name: 'Review payment' }).click();
  return page.getByRole('dialog', { name: 'Record this cash payment?' });
}

async function receiptFacts(page) {
  return page.evaluate(() => {
    const viewer = document.querySelector('dialog.receipt-viewer .ssg-receipt');
    const papers = [...viewer.querySelectorAll('.receipt-paper')];
    const clipped = [...viewer.querySelectorAll('*')].filter((element) => element.scrollWidth > element.clientWidth + 1
      && getComputedStyle(element).overflow !== 'visible').map((element) => element.className);
    return {
      copies: papers.map((paper) => paper.querySelector('.rp-copy').textContent),
      cut: viewer.querySelector('.rp-cut-label').textContent,
      number: papers.map((paper) => paper.querySelector('.rp-receipt-number').textContent),
      numberColor: getComputedStyle(papers[0].querySelector('.rp-receipt-number')).color,
      fields: [...papers[0].querySelectorAll('.rp-field')].map((field) => field.textContent),
      received: papers[0].querySelector('.rp-sig-name').textContent,
      paper: getComputedStyle(papers[0]).backgroundColor, ink: getComputedStyle(papers[0]).color,
      font: getComputedStyle(papers[0]).fontFamily, width: papers[0].getBoundingClientRect().width,
      signatures: viewer.querySelectorAll('img.rp-sig-image').length,
      controlsInside: !!viewer.querySelector('button'), clipped,
    };
  });
}

test('record a partial payment: empty receipt field, one confirmed POST, two-copy receipt, PDF and print', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    const confirm = await recordPayment(page, '300', 'OR-2026/0001');
    assert.match(await confirm.innerText(), /₱300\.00[\s\S]*OR-2026\/0001[\s\S]*₱1,200\.00[\s\S]*Partial/);
    await confirm.getByRole('button', { name: 'Record payment' }).click();
    const viewer = page.getByRole('dialog', { name: 'Receipt - 2026–2027 - 1st Semester' });
    await viewer.getByText('Payment recorded.', { exact: false }).waitFor();
    assert.equal(fake.posts.length, 1);
    assert.deepEqual({ ...fake.posts[0], idempotency_key: 'k' }, { obligation_id: 51, amount: '300.00', receipt_number: 'OR-2026/0001',
      expected_balance: '1500.00', idempotency_key: 'k', sign_receipt: false });
    assert.match(fake.posts[0].idempotency_key, UUID);
    const facts = await receiptFacts(page);
    assert.deepEqual(facts.copies, ["(Treasurer's Copy)", "(Owner's Copy)"]);
    assert.equal(facts.cut, '✂ cut here');
    assert.deepEqual(facts.number, ['OR-2026/0001', 'OR-2026/0001']);
    assert.equal(facts.numberColor, 'rgb(204, 0, 0)');
    assert.deepEqual(facts.fields, ['Name:DELA CRUZ, MARIA', 'ID Number:2026001', 'Course/Year/Section:BSIT 1-A',
      'S.Y.-Semester:2026–2027 - 1st Semester', 'Amount Paid:₱ 300.00', 'Amount in words:Three Hundred Pesos Only', 'Status:Partial']);
    assert.equal(facts.received, 'JUAN SANTOS');
    assert.deepEqual([facts.paper, facts.ink, facts.signatures, facts.controlsInside], ['rgb(255, 255, 255)', 'rgb(17, 17, 17)', 0, false]);
    assert.match(facts.font, /^Arial/);
    assert.match(await viewer.innerText(), /12\/08\/26/);

    // A valid receipt keeps the original design: no REVERSED mark in the preview, print or PDF (FIN-06).
    await checkReceiptValidity(page, viewer, { number: 'OR-2026/0001', reversal: null, label: 'cash-valid' });
    const [download] = await Promise.all([page.waitForEvent('download'), viewer.getByRole('button', { name: 'Download PDF' }).click()]);
    assert.equal(download.suggestedFilename(), 'DELA_CRUZ_MARIA_OR-2026-0001.pdf');
    const bytes = await readFile(await download.path());
    const text = bytes.toString('latin1');
    assert.ok(text.startsWith('%PDF-1.4') && text.trimEnd().endsWith('%%EOF'));
    assert.match(text, /\/MediaBox \[0 0 612\.283 935\.433\]/);
    assert.match(text, /\/Filter \/DCTDecode/);
    const size = /\/Width (\d+) \/Height (\d+)/.exec(text);
    assert.ok(Number(size[1]) === 1860 && Number(size[2]) > 2000, size[0]);
    if (process.env.CTUG_RECEIPT_EVIDENCE) await download.saveAs(`${process.env.CTUG_RECEIPT_EVIDENCE}/receipt-download.pdf`);
    assert.equal(fake.posts.length, 1, 'downloading never records again');

    await page.emulateMedia({ media: 'print' });
    const printed = await page.evaluate(() => ({
      root: getComputedStyle(document.getElementById('root')).display,
      dialog: getComputedStyle(document.querySelector('dialog.receipt-viewer')).display,
      papers: [...document.querySelectorAll('.receipt-print-root .receipt-paper')].map((paper) => getComputedStyle(paper).borderTopStyle),
      visible: getComputedStyle(document.querySelector('.receipt-print-root')).position,
    }));
    assert.deepEqual(printed, { root: 'none', dialog: 'none', papers: ['none', 'none'], visible: 'static' });
    if (process.env.CTUG_RECEIPT_EVIDENCE) {
      await page.pdf({ path: `${process.env.CTUG_RECEIPT_EVIDENCE}/receipt-print.pdf`, preferCSSPageSize: true, printBackground: true });
    }
    await page.emulateMedia({ media: 'screen' });
    assert.equal(fake.posts.length, 1, 'printing never records again');

    await viewer.getByRole('button', { name: 'Close' }).click();
    await viewer.waitFor({ state: 'hidden' });
    await page.getByRole('table', { name: /Enrolled students/ }).getByText('₱1,200.00').waitFor();
    assert.equal(await page.locator('.receipt-print-root').count(), 0);
  }, STUDENTS);
});

test('a lost response is retried with the same confirmation and is never recorded twice', async () => {
  const fake = server({ loseFirstResponse: true });
  await scene(fake.handle, async (page) => {
    const confirm = await recordPayment(page, '1500', 'OR-2026/0002');
    await confirm.getByRole('button', { name: 'Record payment' }).click();
    await confirm.getByText('It may or may not have been recorded.', { exact: false }).waitFor();
    assert.equal(await confirm.getByRole('button', { name: 'Back' }).count(), 0, 'values are locked once the outcome is unknown');
    await confirm.getByRole('button', { name: 'Try again' }).click();
    const viewer = page.getByRole('dialog', { name: /^Receipt - / });
    await viewer.getByText('This payment was already recorded.', { exact: false }).waitFor();
    assert.equal(fake.posts.length, 2);
    assert.equal(fake.posts[0].idempotency_key, fake.posts[1].idempotency_key);
    assert.equal(fake.payments.length, 1);
    assert.match(await viewer.innerText(), /Status:\s*Paid/);
  }, STUDENTS);
});

test('a used receipt number returns to the form with the field error; the next confirmation is new', async () => {
  const fake = server({ takenNumber: 'OR-2026/0001' });
  await scene(fake.handle, async (page) => {
    let confirm = await recordPayment(page, '300', 'OR-2026/0001');
    await confirm.getByRole('button', { name: 'Record payment' }).click();
    const form = page.getByRole('dialog', { name: 'Record cash payment' });
    await form.getByText('This receipt number has already been used. Enter a different one.').waitFor();
    assert.equal(await form.getByLabel('Receipt code or number').getAttribute('aria-invalid'), 'true');
    assert.ok(!(await page.content()).includes(PRIVATE));
    await form.getByLabel('Receipt code or number').fill('OR-2026/0003');
    await form.getByRole('button', { name: 'Review payment' }).click();
    confirm = page.getByRole('dialog', { name: 'Record this cash payment?' });
    await confirm.getByRole('button', { name: 'Record payment' }).click();
    await page.getByRole('dialog', { name: /^Receipt - / }).getByText('Payment recorded.', { exact: false }).waitFor();
    assert.equal(fake.posts.length, 2);
    assert.notEqual(fake.posts[0].idempotency_key, fake.posts[1].idempotency_key);
  }, STUDENTS);
});

test('overpayment and malformed receipt numbers are refused before any request', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await recordPayment(page, '1500.01', 'OR 1');
    const form = page.getByRole('dialog', { name: 'Record cash payment' });
    await form.getByText('Overpayment is not allowed.', { exact: false }).waitFor();
    await form.getByText('Use letters and digits', { exact: false }).waitFor();
    assert.equal(fake.posts.length, 0);
  }, STUDENTS);
});

test('a signed receipt shows the stored signature on both copies and still downloads; long values are not clipped', async () => {
  const fake = server({ canSign: true, name: LONG_NAME });
  await scene(fake.handle, async (page) => {
    const confirm = await recordPayment(page, '300', 'OR-2026/0004', { sign: true });
    await confirm.getByText('Your current signature').waitFor();
    await confirm.getByRole('button', { name: 'Record payment' }).click();
    const viewer = page.getByRole('dialog', { name: /^Receipt - / });
    await viewer.getByText('Payment recorded.', { exact: false }).waitFor();
    assert.equal(fake.posts[0].sign_receipt, true);
    await page.waitForFunction(() => [...document.querySelectorAll('dialog.receipt-viewer img.rp-sig-image')].every((img) => img.complete && img.naturalWidth > 0)
      && document.querySelectorAll('dialog.receipt-viewer img.rp-sig-image').length === 2);
    const facts = await receiptFacts(page);
    assert.equal(facts.signatures, 2);
    assert.deepEqual(facts.clipped, []);
    assert.ok(facts.fields[0].endsWith(LONG_NAME));
    await checkReceiptValidity(page, viewer, { number: 'OR-2026/0004', reversal: null, label: 'cash-signed-valid' });
    const [download] = await Promise.all([page.waitForEvent('download'), viewer.getByRole('button', { name: 'Download PDF' }).click()]);
    const bytes = await readFile(await download.path());
    assert.ok(bytes.toString('latin1').startsWith('%PDF-1.4'));
    if (process.env.CTUG_RECEIPT_EVIDENCE) await download.saveAs(`${process.env.CTUG_RECEIPT_EVIDENCE}/receipt-signed-long.pdf`);
    assert.equal(fake.posts.length, 1);
  }, STUDENTS);
});

test('payment history, Transactions and the daily chart read the ledger and open stored receipts', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    for (const [amount, number] of [['300', 'OR-2026/0005'], ['1200', 'OR-2026/0006']]) {
      const confirm = await recordPayment(page, amount, number);
      await confirm.getByRole('button', { name: 'Record payment' }).click();
      const viewer = page.getByRole('dialog', { name: /^Receipt - / });
      await viewer.getByText('Payment recorded.', { exact: false }).waitFor();
      await viewer.getByRole('button', { name: 'Close' }).click();
      await viewer.waitFor({ state: 'hidden' });
    }
    await page.getByRole('table', { name: /Enrolled students/ }).locator('tbody').getByText('Paid').waitFor();
    assert.equal(await page.getByRole('button', { name: 'Record payment for 2026001' }).count(), 0, 'a settled fee has no Record payment');
    await page.getByRole('button', { name: 'Payment history for 2026001' }).click();
    const history = page.getByRole('dialog', { name: 'Payment history' });
    await history.getByRole('list', { name: 'Cash payments, oldest first' }).waitFor();
    assert.equal(await history.getByRole('listitem').count(), 2);
    await history.getByRole('button', { name: 'Preview receipt OR-2026/0005' }).click();
    const viewer = page.getByRole('dialog', { name: /^Receipt - / });
    await viewer.getByText('OR-2026/0005').first().waitFor();
    await page.keyboard.press('Escape');
    await viewer.waitFor({ state: 'hidden' });

    await page.goto(new URL(page.url()).origin + TRANSACTIONS);
    const table = page.getByRole('table', { name: /Organizational fee payments/ });
    await table.waitFor();
    assert.match(await page.locator('main').innerText(), /2 payments · total ₱1,500\.00/);
    assert.match(await table.locator('tbody tr').first().innerText(), /OR-2026\/0006/);
    await page.getByRole('button', { name: 'Preview receipt OR-2026/0006' }).click();
    const fromTransactions = page.getByRole('dialog', { name: /^Receipt - / });
    await fromTransactions.locator('.rp-status-badge').first().waitFor();
    assert.deepEqual(await fromTransactions.locator('.rp-status-badge').allInnerTexts(), ['Paid', 'Paid']);
    await page.keyboard.press('Escape');
    await fromTransactions.waitFor({ state: 'hidden' });

    await page.goto(new URL(page.url()).origin + OVERVIEW);
    await page.getByRole('heading', { name: 'Daily collections' }).waitFor();
    assert.equal(await page.locator('.finance-chart-bar').count(), 2);
    await page.getByRole('img', { name: /Daily collections/ }).focus();
    await page.keyboard.press('End');
    await page.locator('.finance-chart-tooltip').getByText('₱1,500.00').waitFor();
    assert.equal(fake.posts.length, 2);
  }, STUDENTS);
});

test('six appearances and four widths: the receipt paper stays white, controls stay readable, nothing overflows', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    const confirm = await recordPayment(page, '300', 'OR-2026/0007');
    await confirm.getByRole('button', { name: 'Record payment' }).click();
    await page.getByRole('dialog', { name: /^Receipt - / }).getByText('Payment recorded.', { exact: false }).waitFor();
    for (const [theme, scheme] of [['light', 'light'], ['system', 'dark'], ['dark', 'dark']]) {
      await page.emulateMedia({ colorScheme: scheme });
      for (const style of ['solid', 'glass']) {
        await page.evaluate(([t, s]) => {
          localStorage.setItem('ctug-theme', t); localStorage.setItem('ctug-style', s);
          document.documentElement.classList.toggle('dark', t === 'dark' || (t === 'system' && matchMedia('(prefers-color-scheme: dark)').matches));
          document.documentElement.classList.toggle('theme-black', t === 'dark');
          document.documentElement.dataset.style = s;
        }, [theme, style]);
        for (const width of [360, 768, 1024, 1440]) {
          await page.setViewportSize({ width, height: 900 });
          const where = `${theme} ${style} ${width}px`;
          // Measure the settled layout: mid-transition after a resize the receipt is briefly wider than its box.
          await page.waitForFunction(() => !document.getAnimations().some((animation) => animation instanceof CSSTransition));
          await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
          const facts = await receiptFacts(page);
          assert.deepEqual([facts.paper, facts.ink], ['rgb(255, 255, 255)', 'rgb(17, 17, 17)'], where);
          assert.deepEqual(facts.clipped, [], where);
          assert.ok(await page.evaluate(() => {
            const dialog = document.querySelector('dialog.receipt-viewer');
            return dialog.getBoundingClientRect().right <= innerWidth + 0.5 && dialog.scrollWidth <= dialog.clientWidth + 1;
          }), where);
          for (const { text, ratio } of await contrastReport(page, DASHBOARD_TEXT)) assert.ok(ratio >= 4.5, `${where} ${text}: ${ratio.toFixed(2)}`);
        }
      }
    }
  }, STUDENTS);
});
