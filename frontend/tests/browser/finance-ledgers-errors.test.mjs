// WF-07 FIN-04 to FIN-07 in the browser: expenses and other revenue, reversals and corrected entries (FIN-06), the
// SSG Advisor's redacted summaries and the Student's own organizational fee (FIN-07). Every API call is answered by a
// stateful synthetic server: no real accounts, database, credentials, receipts or signatures. All switches are on for
// this Vite only.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { contrastReport, DASHBOARD_TEXT } from './contrastProbe.mjs';
import { checkReceiptValidity, receiptMarks } from './receiptValidity.mjs';
import { scene } from './registrationHarness.mjs';

for (const name of ['FINANCIAL_OVERVIEW', 'FINANCE_ENROLLED_STUDENTS', 'FINANCE_PAYMENTS', 'FINANCE_EXPENSES', 'FINANCE_REVENUE',
  'FINANCE_CORRECTIONS', 'FINANCE_STUDENT_FEES']) process.env[`VITE_WORKSPACE_${name}_ENABLED`] = '1';

const TRANSACTIONS = '/dashboard?view=finance-transactions';
const MY_FEES = '/dashboard?view=my-payments';
const ROOT = '/api/v1/finance/operations/';
const MY = '/api/v1/finance/my-fees/';
const PRIVATE = 'PRIVATE-SERVER-DETAIL';
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const STAMP = '2026-12-09T02:00:00.123456+00:00';
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Active', school_year_id: 2,
  school_year_label: '2026–2027', start_date: '2026-08-10', end_date: '2026-12-18' };
const earlier = { semester_id: 8, term: 'second', label: 'Second semester', status: 'Archived', school_year_id: 1,
  school_year_label: '2025–2026', start_date: '2026-01-12', end_date: '2026-05-29' };
const collection = { state: 'open', can_collect: true, effective_start_date: '2026-08-10', semester_start_date: '2026-08-10',
  source: 'semester_start', adjusted_start_date: null, setting_version: null, editable: true, today: '2026-12-09' };
const section = { section_id: 7, name: 'BSIT 1-A', short_name: '1-A' };
const treasurer = { account_id: 5, ctug_id: 'TEST-TREASURER', full_name: 'Juan Santos' };
const role = { role_id: 5, role_name: 'Treasurer' };
const student = { account_id: 41, ctug_id: '2026001', full_name: 'Maria Dela Cruz' };
const CATEGORY = { supplies: 'Supplies', printing: 'Printing' };
const cents = (amount) => Math.round(Number(amount) * 100);
const money = (value) => `${value < 0 ? '-' : ''}${Math.trunc(Math.abs(value) / 100)}.${String(Math.abs(value) % 100).padStart(2, '0')}`;
const hex = (prefix, n) => `${prefix}-20261209-0A1B2C${String(n).padStart(2, '0')}`;
const EVIDENCE = process.env.CTUG_RECEIPT_EVIDENCE ?? null;

const NO_HINTS = { overview: false, collection_settings: false, enrolled_students: false, transactions: false, record_payment: false,
  expenses: false, record_expense: false, revenue: false, record_revenue: false, monitor_transactions: false, my_fees: false,
  my_receipts: false };
const SESSIONS = {
  treasurer: { roleName: 'Treasurer', permissions: ['finance.summary.read', 'finance.payments.read', 'finance.payments.record',
    'finance.receipts.issue', 'finance.ledger.read', 'finance.expenses.record', 'finance.funds.record', 'finance.corrections.record'],
  hints: { overview: true, collection_settings: true, enrolled_students: true, transactions: true, record_payment: true, expenses: true,
    record_expense: true, revenue: true, record_revenue: true } },
  advisor: { roleName: 'SSG Advisor', permissions: ['finance.monitoring.overview.read', 'finance.monitoring.transactions.read'],
    hints: { overview: true, monitor_transactions: true } },
  student: { roleName: 'Student', permissions: ['finance.payments.self.read', 'finance.receipts.self.read'],
    hints: { my_fees: true, my_receipts: true } },
};
const sessionOf = (who) => {
  const { roleName, permissions, hints } = SESSIONS[who];
  return { authenticated: true, account: { school_id: 'TEST-ACCOUNT', roles: [roleName] }, permissions,
    role_context: { enabled: true, active_role_id: 5, choices: [{ role_id: 5, role_name: roleName }] }, finance: { ...NO_HINTS, ...hints } };
};

/**
 * A synthetic WF-07 server. ``corrected`` starts from the owner's example already applied: a ₱300 payment reversed and
 * replaced by a ₱250 payment, and an expense reversed and replaced. ``loseReversal`` loses the first reversal answer.
 */
function server({ who = 'treasurer', corrected = false, loseReversal = false } = {}) {
  const fee = 150000;
  const requests = [];
  const posts = [];
  let reversals = 0;
  const payments = [{ id: 61, sequence: 1, amount: 30000, before: fee, number: 'OR-2026/0001', reference: hex('FP', 10), key: 'seed',
    reversal: null, corrects: null }];
  const ledgers = {
    expense: [{ id: 31, reference: hex('EX', 30), amount: 50000, date: '2026-12-02', description: 'Bond paper', category: 'supplies',
      key: 'seed', reversal: null, corrects: null }],
    revenue: [{ id: 41, reference: hex('RV', 40), amount: 200000, date: '2026-12-03', description: 'Faculty club donation',
      source: 'Donation', key: 'seed', reversal: null, corrects: null }],
  };
  const validPaid = () => payments.filter((p) => !p.reversal).reduce((sum, p) => sum + p.amount, 0);
  const statusOf = (balance, paid) => (balance === 0 ? 'Paid' : paid ? 'Partial' : 'Unpaid');
  const figures = () => {
    const paid = validPaid();
    return { obligation_id: 51, fee: money(fee), paid: money(paid), balance: money(fee - paid), status: statusOf(fee - paid, paid), zero_fee: false };
  };
  const paymentReversal = (p) => ({ reversal_id: p.reversal.id, reference: p.reversal.reference, reversed_at: STAMP, reason: p.reversal.reason,
    amount: money(p.amount), paid_before: money(p.reversal.paidBefore), paid_after: money(p.reversal.paidBefore - p.amount),
    reversed_by: treasurer, acting_role: role, replacement: p.reversal.replacement });
  const ref = (p) => ({ payment_id: p.id, obligation_id: 51, reference: p.reference, sequence: p.sequence, amount: money(p.amount),
    balance_before: money(p.before), balance_after: money(p.before - p.amount), status_after: statusOf(p.before - p.amount, 1),
    method: 'Cash', recorded_at: '2026-12-08T02:00:00.123456+00:00', processed_by: treasurer,
    receipt: { receipt_id: p.id + 10, receipt_number: p.number, signed: false },
    validity: p.reversal ? 'reversed' : 'valid', reversal: p.reversal ? paymentReversal(p) : null, corrects: p.corrects });
  const receipt = (p) => ({ receipt_id: p.id + 10, receipt_number: p.number, payment_reference: p.reference, payment_id: p.id,
    obligation_id: 51, issued_at: '2026-12-08T02:00:00.123456+00:00',
    content: { layout: 'ssg-treasurer-acknowledgement-v1', receipt_number: p.number, date: '2026-12-08', name: 'DELA CRUZ, MARIA',
      id_number: '2026001', course_year_section: 'BSIT 1-A', school_year_semester: '2026–2027 - 1st Semester', currency: 'PHP',
      amount: money(p.amount), amount_in_words: p.amount === 30000 ? 'Three Hundred Pesos Only' : 'Two Hundred Fifty Pesos Only',
      status: statusOf(p.before - p.amount, 1), received_by: 'JUAN SANTOS', signed: false },
    content_sha256: 'c'.repeat(64), signature: { status: 'unsigned' },
    validity: p.reversal ? { status: 'reversed', reversal: { reference: p.reversal.reference, reversed_at: STAMP } } : { status: 'valid', reversal: null } });
  const ownPayment = (p) => ({ payment_id: p.id, reference: p.reference, sequence: p.sequence, amount: money(p.amount),
    balance_after: money(p.before - p.amount), status_after: statusOf(p.before - p.amount, 1), method: 'Cash',
    recorded_at: '2026-12-08T02:00:00.123456+00:00', receipt: { receipt_id: p.id + 10, receipt_number: p.number, signed: false },
    validity: p.reversal ? 'reversed' : 'valid', reversal: p.reversal ? { reference: p.reversal.reference, reversed_at: STAMP } : null,
    corrects: p.corrects ? { original_reference: p.corrects.original_reference } : null });
  const entryOf = (kind, e) => ({ kind, entry_id: e.id, reference: e.reference, semester_id: 9, currency: 'PHP', amount: money(e.amount),
    date: e.date, recorded_at: '2026-12-08T02:00:00.123456+00:00', recorded_by: treasurer, acting_role: role, description: e.description,
    ...(kind === 'expense' ? { category: e.category, category_label: CATEGORY[e.category] } : { source: e.source }), evidence: null,
    validity: e.reversal ? { status: 'reversed', reversal: { reversal_id: e.reversal.id, reference: e.reversal.reference, reversed_at: STAMP,
      reason: e.reversal.reason, amount: money(e.amount), reversed_by: treasurer, acting_role: role, replacement: e.reversal.replacement } }
      : { status: 'valid' },
    corrects: e.corrects });
  const sums = (rows, amount, valid) => ({ total: rows.length, valid_count: rows.filter(valid).length,
    total_amount: money(rows.filter(valid).reduce((sum, row) => sum + amount(row), 0)) });

  function reversePayment(p, body) {
    reversals += 1;
    p.reversal = { id: reversals, reference: hex('RP', 10 + reversals), reason: body.reason, key: body.idempotency_key,
      paidBefore: validPaid(), replacement: null };
  }
  function recordPayment(body) {
    const before = fee - validPaid();
    const p = { id: 61 + payments.length, sequence: payments.length + 1, amount: cents(body.amount), before, number: body.receipt_number,
      reference: hex('FP', 10 + payments.length), key: body.idempotency_key, reversal: null, corrects: null };
    if (body.corrects_reversal_id) {
      const original = payments.find((item) => item.reversal?.id === body.corrects_reversal_id);
      p.corrects = { reversal_id: original.reversal.id, reversal_reference: original.reversal.reference, original_payment_id: original.id,
        original_reference: original.reference };
      original.reversal.replacement = { payment_id: p.id, reference: p.reference };
    }
    payments.push(p);
    return p;
  }
  function reverseEntry(kind, e, body) {
    reversals += 1;
    e.reversal = { id: reversals, reference: hex(kind === 'expense' ? 'RE' : 'RR', 30 + reversals), reason: body.reason,
      key: body.idempotency_key, replacement: null };
  }
  function recordEntry(kind, body) {
    const rows = ledgers[kind];
    const e = { id: rows[0].id + rows.length, reference: hex(kind === 'expense' ? 'EX' : 'RV', (kind === 'expense' ? 30 : 40) + rows.length),
      amount: cents(body.amount), date: kind === 'expense' ? body.expense_date : body.revenue_date, description: body.description,
      ...(kind === 'expense' ? { category: body.category } : { source: body.source }), key: body.idempotency_key, reversal: null, corrects: null };
    if (body.corrects_reversal_id) {
      const original = rows.find((item) => item.reversal?.id === body.corrects_reversal_id);
      e.corrects = { reversal_id: original.reversal.id, reversal_reference: original.reversal.reference, original_entry_id: original.id,
        original_reference: original.reference };
      original.reversal.replacement = { entry_id: e.id, reference: e.reference };
    }
    rows.push(e);
    return e;
  }
  if (corrected) {
    reversePayment(payments[0], { reason: 'Amount entered incorrectly', idempotency_key: 'seed-r1' });
    recordPayment({ amount: '250', receipt_number: 'OR-2026/0002', idempotency_key: 'seed-p2', corrects_reversal_id: 1 });
    reverseEntry('expense', ledgers.expense[0], { reason: 'Recorded twice', idempotency_key: 'seed-r2' });
    recordEntry('expense', { amount: '450', expense_date: '2026-12-02', description: 'Bond paper', category: 'supplies',
      idempotency_key: 'seed-e2', corrects_reversal_id: 2 });
  }

  const handle = async ({ path, request, respond }) => {
    const url = new URL(request.url());
    const method = request.method();
    requests.push(`${method} ${path}${url.search}`);
    if (path === '/api/v1/auth/session/') return respond(sessionOf(who));
    if (method === 'POST') posts.push({ path, body: request.postDataJSON() });
    if (path === MY && who === 'student') {
      const paid = validPaid();
      const settled = { obligation_id: 50, fee: '1500.00', paid: '1500.00', balance: '0.00', status: 'Paid', zero_fee: false, semester: earlier,
        course_code: 'BSIT', year_level: 1, section, currency: 'PHP', assessed_at: '2026-01-20T02:00:00+00:00',
        settled_at: '2026-02-02T02:00:00+00:00', settled_without_payment: false,
        payments: [{ ...ownPayment({ id: 55, sequence: 1, amount: fee, before: fee, number: 'OR-2025/0099', reference: hex('FP', 55),
          reversal: null, corrects: null }) }] };
      return respond({ viewer: { mode: 'owner' }, results: [{ ...figures(), paid: money(paid), semester, course_code: 'BSIT', year_level: 1,
        section, currency: 'PHP', assessed_at: '2026-08-12T01:00:00+00:00', settled_at: null, settled_without_payment: false,
        payments: payments.map(ownPayment) }, settled] });
    }
    const own = /^\/api\/v1\/finance\/my-fees\/receipts\/(\d+)\/$/.exec(path);
    if (own && who === 'student') {
      const p = payments.find((item) => item.id + 10 === Number(own[1]));
      return p ? respond(receipt(p)) : respond({ error: { code: 'not_found', message: PRIVATE } }, 404);
    }
    if (!path.startsWith(ROOT) || who === 'student') return respond({ error: { code: 'not_found', message: PRIVATE } }, 404);
    if (path === `${ROOT}periods/`) return respond({ results: [semester] });

    if (who === 'advisor') {
      if (path !== `${ROOT}monitoring/transactions/9/`) return respond({ error: { code: 'access_denied', message: PRIVATE } }, 403);
      const kind = url.searchParams.get('kind');
      const rows = kind === 'payments'
        ? [...payments].reverse().map((p) => ({ kind: 'payment', reference: p.reference, date: '2026-12-08', amount: money(p.amount),
          validity: p.reversal ? 'reversed' : 'valid', reversal: p.reversal ? { reference: p.reversal.reference, reversed_on: '2026-12-09' } : null }))
        : [...ledgers[kind === 'expenses' ? 'expense' : 'revenue']].reverse().map((e) => ({ kind: kind === 'expenses' ? 'expense' : 'revenue',
          reference: e.reference, date: e.date, amount: money(e.amount), validity: e.reversal ? 'reversed' : 'valid',
          reversal: e.reversal ? { reference: e.reversal.reference, reversed_on: '2026-12-09' } : null,
          ...(kind === 'expenses' ? { category_label: CATEGORY[e.category] } : {}) }));
      const valid = rows.filter((row) => row.validity === 'valid');
      return respond({ semester, viewer: { mode: 'monitor' }, kind, kinds: ['payments', 'expenses', 'revenue'],
        filters: { date_from: null, date_to: null }, page: 1, page_size: 25, total: rows.length, valid_count: valid.length,
        total_amount: money(valid.reduce((sum, row) => sum + cents(row.amount), 0)), results: rows });
    }

    if (path === `${ROOT}transactions/9/`) {
      return respond({ semester, viewer: { mode: 'treasurer' }, filters: { date_from: null, date_to: null }, page: 1, page_size: 25,
        ...sums(payments, (p) => p.amount, (p) => !p.reversal), correction: { status: 'available' },
        results: [...payments].reverse().map((p) => ({ ...ref(p), student })) });
    }
    if (path === `${ROOT}obligations/51/`) {
      return respond({ ...figures(), semester, student, course_code: 'BSIT', year_level: 1, section, fee_revision_number: 2, currency: 'PHP',
        assessed_at: '2026-08-12T01:00:00+00:00', settled_at: null, settled_without_payment: false,
        payment_history: { status: 'available', results: payments.map(ref), correction: { status: 'available' } }, collection,
        actions: { payment_history: { status: 'available' }, record_payment: { status: 'available', can_sign: false } } });
    }
    const reversal = /^\/api\/v1\/finance\/operations\/(payments|expenses|revenue)\/(\d+)\/reversal\/$/.exec(path);
    if (reversal && method === 'POST') {
      const body = request.postDataJSON();
      const kind = { payments: 'payment', expenses: 'expense', revenue: 'revenue' }[reversal[1]];
      const target = (kind === 'payment' ? payments : ledgers[kind]).find((item) => item.id === Number(reversal[2]));
      const answer = (replayed) => (kind === 'payment'
        ? { replayed, payment: ref(target), obligation: figures(), actions: { record_payment: { status: 'available', can_sign: false } } }
        : { replayed, entry: entryOf(kind, target) });
      if (target.reversal) {
        if (target.reversal.key === body.idempotency_key) return respond(answer(true));
        return respond({ error: { code: 'finance_conflict', reason: 'already_reversed', message: PRIVATE } }, 409);
      }
      if (kind === 'payment') reversePayment(target, body); else reverseEntry(kind, target, body);
      if (loseReversal && reversals === 1) return respond({ error: { code: 'finance_unavailable', message: PRIVATE } }, 503);
      return respond(answer(false), 201);
    }
    if (path === `${ROOT}payments/` && method === 'POST') {
      const body = request.postDataJSON();
      const replay = payments.find((p) => p.key === body.idempotency_key);
      if (replay) return respond({ replayed: true, payment: ref(replay), receipt: receipt(replay), obligation: figures(),
        signature: { requested: false, applied: false } });
      if (cents(body.expected_balance) !== fee - validPaid()) return respond({ error: { code: 'finance_conflict', reason: 'balance_changed' } }, 409);
      const p = recordPayment(body);
      return respond({ replayed: false, payment: ref(p), receipt: receipt(p), obligation: figures(),
        signature: { requested: body.sign_receipt, applied: false } }, 201);
    }
    const receiptMatch = /^\/api\/v1\/finance\/operations\/receipts\/(\d+)\/$/.exec(path);
    if (receiptMatch) {
      const p = payments.find((item) => item.id + 10 === Number(receiptMatch[1]));
      return p ? respond(receipt(p)) : respond({ error: { code: 'not_found' } }, 404);
    }
    const list = /^\/api\/v1\/finance\/operations\/(expenses|revenue)\/semester\/9\/$/.exec(path);
    if (list) {
      const kind = list[1] === 'expenses' ? 'expense' : 'revenue';
      const rows = ledgers[kind];
      return respond({ semester, viewer: { mode: 'treasurer' }, filters: { date_from: null, date_to: null }, page: 1, page_size: 25,
        ...sums(rows, (e) => e.amount, (e) => !e.reversal), results: [...rows].reverse().map((e) => entryOf(kind, e)),
        recording: { status: 'available', can_attach_evidence: true }, correction: { status: 'available' } });
    }
    if ((path === `${ROOT}expenses/` || path === `${ROOT}revenue/`) && method === 'POST') {
      const body = request.postDataJSON();
      const kind = path === `${ROOT}expenses/` ? 'expense' : 'revenue';
      const replay = ledgers[kind].find((e) => e.key === body.idempotency_key);
      if (replay) return respond({ replayed: true, entry: entryOf(kind, replay) });
      return respond({ replayed: false, entry: entryOf(kind, recordEntry(kind, body)) }, 201);
    }
    return respond({ error: { code: 'not_found', message: PRIVATE } }, 404);
  };
  return { handle, requests, posts, payments, ledgers };
}

/** The REVERSED mark moves nothing: a reversed receipt has the same copy heights, PDF image and print size as a valid one. */
function sameGeometry(reversed, valid, who) {
  assert.deepEqual([reversed.pdf.copies, reversed.pdf.size, reversed.printed.size], [valid.pdf.copies, valid.pdf.size, valid.printed.size],
    `${who}: the reversed receipt keeps the original layout`);
}

async function reverse(page, kind, reason) {
  const title = { payment: 'Reverse payment', expense: 'Reverse expense' }[kind];
  const form = page.getByRole('dialog', { name: title });
  await form.getByLabel('Reason for the reversal').fill(reason);
  await form.getByRole('button', { name: 'Review reversal' }).click();
  return page.getByRole('dialog', { name: `${title.replace('Reverse', 'Reverse this')}?` });
}

test('payment reversal: reason required, one confirmed POST, then the corrected payment names the reversal', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    const table = page.getByRole('table', { name: /Organizational fee payments/ });
    await table.waitFor();
    await page.getByRole('button', { name: `Reverse payment ${hex('FP', 10)}` }).click();
    const form = page.getByRole('dialog', { name: 'Reverse payment' });
    await form.getByRole('button', { name: 'Review reversal' }).click();
    await form.getByText('Enter the reason for the reversal.').waitFor();
    assert.equal(fake.posts.length, 0, 'an empty reason is refused before any request');
    const confirm = await reverse(page, 'payment', 'Amount entered incorrectly');
    assert.match(await confirm.innerText(), /Amount entered incorrectly[\s\S]*does not record that any cash was refunded/);
    await confirm.getByRole('button', { name: 'Reverse payment' }).click();
    const done = page.getByRole('dialog', { name: 'Reverse payment: done' });
    await done.getByText('Reversal recorded.', { exact: false }).waitFor();
    assert.match(await done.innerText(), new RegExp(`${hex('RP', 11)}[\\s\\S]*₱0\\.00[\\s\\S]*₱1,500\\.00[\\s\\S]*Unpaid`));
    assert.equal(fake.posts.length, 1);
    assert.equal(fake.posts[0].path, `${ROOT}payments/61/reversal/`);
    assert.deepEqual(Object.keys(fake.posts[0].body).sort(), ['idempotency_key', 'reason']);
    assert.equal(fake.posts[0].body.reason, 'Amount entered incorrectly');
    assert.match(fake.posts[0].body.idempotency_key, UUID);

    await done.getByRole('button', { name: 'Record corrected payment' }).click();
    const corrected = page.getByRole('dialog', { name: 'Record corrected payment' });
    await corrected.getByText(`Corrects payment ${hex('FP', 10)} (reversal ${hex('RP', 11)}).`).waitFor();
    const receiptField = corrected.getByLabel('Receipt code or number');
    assert.equal(await receiptField.inputValue(), '', 'the receipt number is never suggested or prefilled');
    await corrected.getByLabel('Cash amount received (₱)').fill('250');
    await receiptField.fill('OR-2026/0002');
    await corrected.getByRole('button', { name: 'Review payment' }).click();
    await page.getByRole('dialog', { name: 'Record this corrected payment?' }).getByRole('button', { name: 'Record payment' }).click();
    const viewer = page.getByRole('dialog', { name: /^Receipt - / });
    await viewer.getByText('OR-2026/0002').first().waitFor();
    assert.equal(fake.posts.length, 2);
    assert.deepEqual({ ...fake.posts[1].body, idempotency_key: 'k' }, { obligation_id: 51, amount: '250.00', receipt_number: 'OR-2026/0002',
      expected_balance: '1500.00', idempotency_key: 'k', sign_receipt: false, corrects_reversal_id: 1 });
    // The corrected payment's receipt is valid: the original design, no mark, in the preview, print and PDF.
    const valid = await checkReceiptValidity(page, viewer, { number: 'OR-2026/0002', reversal: null, label: 'treasurer-valid', evidence: EVIDENCE });
    await viewer.getByRole('button', { name: 'Close' }).click();
    await viewer.waitFor({ state: 'hidden' });

    await page.getByText(/2 payments \(1 reversed, not counted\) · total ₱250\.00/).waitFor();
    assert.match(await table.innerText(), new RegExp(`Corrects ${hex('FP', 10)}`));
    assert.equal(await page.getByRole('button', { name: `Record corrected payment for ${hex('FP', 10)}` }).count(), 0,
      'a reversal is corrected once');
    assert.equal(await page.getByRole('button', { name: `Reverse payment ${hex('FP', 10)}` }).count(), 0, 'a payment is reversed once');
    await page.getByRole('button', { name: 'Preview receipt OR-2026/0001' }).click();
    const kept = page.getByRole('dialog', { name: /^Receipt - / });
    await kept.getByText('This payment was reversed on', { exact: false }).waitFor();
    assert.match(await kept.innerText(), /The receipt below is kept exactly as issued/);
    // The reversed receipt keeps its stored number and fields, and every rendering carries REVERSED on each copy.
    const reversed = await checkReceiptValidity(page, kept, { number: 'OR-2026/0001', reversal: hex('RP', 11), label: 'treasurer-reversed', evidence: EVIDENCE });
    sameGeometry(reversed, valid, 'treasurer');
    assert.match(await kept.innerText(), /Amount Paid:\s*₱ 300\.00[\s\S]*Status:\s*Partial/, 'the issued snapshot is shown unchanged');
    assert.equal(fake.posts.length, 2, 'previewing, downloading and printing record nothing');
    assert.ok(!(await page.content()).includes(PRIVATE));
  }, TRANSACTIONS);
});

test('a lost reversal answer is retried with the same key and recorded once', async () => {
  const fake = server({ loseReversal: true });
  await scene(fake.handle, async (page) => {
    await page.getByRole('button', { name: `Reverse payment ${hex('FP', 10)}` }).click();
    const confirm = await reverse(page, 'payment', 'Wrong student');
    await confirm.getByRole('button', { name: 'Reverse payment' }).click();
    await confirm.getByText('It may or may not have been recorded.', { exact: false }).waitFor();
    assert.equal(await confirm.getByRole('button', { name: 'Back' }).count(), 0, 'the reason is locked once the outcome is unknown');
    await confirm.getByRole('button', { name: 'Try again' }).click();
    await page.getByRole('dialog', { name: 'Reverse payment: done' }).getByText('This reversal was already recorded.', { exact: false }).waitFor();
    assert.equal(fake.posts.length, 2);
    assert.equal(fake.posts[0].body.idempotency_key, fake.posts[1].body.idempotency_key);
    assert.equal(fake.payments.filter((p) => p.reversal).length, 1);
    assert.ok(!(await page.content()).includes(PRIVATE));
  }, TRANSACTIONS);
});

test('expenses and revenue: one confirmed POST each, reverse from details, record the correction with its link', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await page.getByRole('tab', { name: 'Expenses' }).click();
    const panel = page.getByRole('region', { name: 'Expenses' });
    await panel.getByRole('table', { name: /Expenses, First semester/ }).waitFor();
    await panel.getByRole('button', { name: 'Record expense' }).click();
    let form = page.getByRole('dialog', { name: 'Record expense' });
    await form.getByLabel('Category').selectOption('printing');
    await form.getByLabel('Expense date').fill('2026-12-01');
    await form.getByLabel('Description').fill('  Tarpaulin printing ');
    await form.getByLabel('Amount (₱)').fill('780');
    await form.getByRole('button', { name: 'Review expense' }).click();
    const confirm = page.getByRole('dialog', { name: 'Record this expense?' });
    assert.match(await confirm.innerText(), /Printing[\s\S]*₱780\.00[\s\S]*Tarpaulin printing/);
    await confirm.getByRole('button', { name: 'Record expense' }).click();
    const detail = page.getByRole('dialog', { name: `Expense ${hex('EX', 31)}` });
    await detail.waitFor();
    assert.equal(fake.posts.length, 1);
    assert.deepEqual({ ...fake.posts[0].body, idempotency_key: 'k' }, { semester_id: 9, category: 'printing',
      description: 'Tarpaulin printing', amount: '780.00', expense_date: '2026-12-01', idempotency_key: 'k', evidence: null });
    assert.match(fake.posts[0].body.idempotency_key, UUID);

    await detail.getByRole('button', { name: 'Reverse' }).click();
    const reversal = await reverse(page, 'expense', 'Recorded under the wrong category');
    await reversal.getByRole('button', { name: 'Reverse expense' }).click();
    const done = page.getByRole('dialog', { name: 'Reverse expense: done' });
    await done.getByText(`Reversal reference ${hex('RE', 31)}.`, { exact: false }).waitFor();
    await done.getByRole('button', { name: 'Record corrected expense' }).click();
    form = page.getByRole('dialog', { name: 'Record corrected expense' });
    await form.getByText(`Corrects ${hex('EX', 31)}`, { exact: false }).waitFor();
    assert.equal(await form.getByLabel('Description').inputValue(), 'Tarpaulin printing', 'the details are carried over');
    assert.equal(await form.getByLabel('Amount (₱)').inputValue(), '', 'the amount is typed again');
    await form.getByLabel('Category').selectOption('supplies');
    await form.getByLabel('Amount (₱)').fill('750');
    await form.getByRole('button', { name: 'Review expense' }).click();
    await page.getByRole('dialog', { name: 'Record this expense?' }).getByRole('button', { name: 'Record corrected expense' }).click();
    await page.getByRole('dialog', { name: `Expense ${hex('EX', 32)}` }).waitFor();
    assert.deepEqual(fake.posts.map((post) => post.path), [`${ROOT}expenses/`, `${ROOT}expenses/32/reversal/`, `${ROOT}expenses/`]);
    assert.equal(fake.posts[2].body.corrects_reversal_id, 1);
    await page.keyboard.press('Escape');
    await panel.getByText(/3 expenses \(1 reversed, not counted\) · total ₱1,250\.00/).waitFor();

    await page.getByRole('tab', { name: 'Revenue' }).click();
    const revenue = page.getByRole('region', { name: 'Revenue' });
    await revenue.getByRole('table', { name: /Revenue, First semester/ }).waitFor();
    await revenue.getByRole('button', { name: 'Record revenue' }).click();
    form = page.getByRole('dialog', { name: 'Record revenue' });
    await form.getByLabel('Source').fill('Alumni association');
    await form.getByLabel('Date received').fill('2026-12-04');
    await form.getByLabel('Description').fill('Event sponsorship');
    await form.getByLabel('Amount (₱)').fill('1500.50');
    await form.getByRole('button', { name: 'Review revenue' }).click();
    await page.getByRole('dialog', { name: 'Record this revenue?' }).getByRole('button', { name: 'Record revenue' }).click();
    await page.getByRole('dialog', { name: `Revenue ${hex('RV', 41)}` }).waitFor();
    assert.equal(fake.posts.length, 4);
    assert.deepEqual({ ...fake.posts[3].body, idempotency_key: 'k' }, { semester_id: 9, source: 'Alumni association',
      description: 'Event sponsorship', amount: '1500.50', revenue_date: '2026-12-04', idempotency_key: 'k', evidence: null });
    assert.ok(!(await page.content()).includes(PRIVATE));
  }, TRANSACTIONS);
});

test('the SSG Advisor sees redacted summaries only: no names, receipts, reasons or actions', async () => {
  const fake = server({ who: 'advisor', corrected: true });
  await scene(fake.handle, async (page) => {
    const fees = page.getByRole('table', { name: /Organizational fees summaries/ });
    await fees.waitFor();
    const text = await page.locator('main').innerText();
    assert.match(text, /2 payments \(1 reversed, not counted\) · total ₱250\.00/);
    assert.match(await fees.innerText(), new RegExp(hex('RP', 11)));
    for (const hidden of ['Maria Dela Cruz', '2026001', 'OR-2026/0001', 'Amount entered incorrectly', 'Juan Santos']) {
      assert.ok(!text.includes(hidden), `redacted: ${hidden}`);
    }
    assert.equal(await page.locator('main').getByRole('button', { name: /Reverse|Record|Preview receipt|Details/ }).count(), 0);
    await page.getByRole('tab', { name: 'Expenses' }).click();
    const expenses = page.getByRole('table', { name: /Expenses summaries/ });
    await expenses.waitFor();
    assert.match(await expenses.innerText(), /Supplies[\s\S]*₱450\.00/);
    assert.ok(!(await page.locator('main').innerText()).includes('Bond paper'), 'descriptions are not shown');
    assert.equal(fake.posts.length, 0);
    const finance = fake.requests.filter((line) => line.includes('/api/v1/finance/'));
    assert.ok(finance.every((line) => /operations\/(periods|monitoring\/transactions\/9)\//.test(line)), finance.join('\n'));
  }, TRANSACTIONS);
});

test('a Student sees their own fee: the reversed payment listed and not counted, the replacement named, own receipts', async () => {
  const fake = server({ who: 'student', corrected: true });
  await scene(fake.handle, async (page) => {
    const current = page.getByRole('article', { name: /First semester, S\.Y\. 2026–2027/ });
    await current.waitFor();
    assert.match(await current.innerText(), /₱1,500\.00[\s\S]*₱250\.00[\s\S]*₱1,250\.00/);
    const history = current.getByRole('list', { name: 'Cash payments, oldest first' });
    const items = history.getByRole('listitem');
    assert.equal(await items.count(), 2);
    assert.match(await items.nth(0).innerText(), new RegExp(`Reversed on[\\s\\S]*${hex('RP', 11)}[\\s\\S]*no longer counts toward the amount paid`));
    assert.match(await items.nth(1).innerText(), new RegExp(`Replaces:\\s*the reversed payment ${hex('FP', 10)}`));
    const past = page.getByRole('article', { name: /Second semester, S\.Y\. 2025–2026/ });
    assert.match(await past.innerText(), /OR-2025\/0099/);
    const text = await page.locator('main').innerText();
    for (const hidden of ['Amount entered incorrectly', 'Juan Santos', 'Received by']) assert.ok(!text.includes(hidden), `owner view: ${hidden}`);
    assert.equal(await page.getByRole('button', { name: 'Open My clearance' }).count(), 0, 'My clearance is not live yet');

    await current.getByRole('button', { name: 'View receipt OR-2026/0001' }).click();
    const viewer = page.getByRole('dialog', { name: /^Receipt - / });
    await viewer.getByText('This payment was reversed on', { exact: false }).waitFor();
    const reversed = await checkReceiptValidity(page, viewer, { number: 'OR-2026/0001', reversal: hex('RP', 11), label: 'student-reversed', evidence: EVIDENCE });
    await page.keyboard.press('Escape');
    await viewer.waitFor({ state: 'hidden' });
    await current.getByRole('button', { name: 'View receipt OR-2026/0002' }).click();
    await page.getByRole('dialog', { name: /^Receipt - / }).locator('.rp-receipt-number').first().waitFor();
    assert.deepEqual(await page.locator('dialog.receipt-viewer .rp-receipt-number').allInnerTexts(), ['OR-2026/0002', 'OR-2026/0002']);
    const valid = await checkReceiptValidity(page, page.getByRole('dialog', { name: /^Receipt - / }),
      { number: 'OR-2026/0002', reversal: null, label: 'student-valid', evidence: EVIDENCE });
    sameGeometry(reversed, valid, 'student');
    assert.equal(fake.posts.length, 0);
    const finance = fake.requests.filter((line) => line.includes('/api/v1/finance/'));
    assert.deepEqual([...new Set(finance)], [`GET ${MY}`, `GET ${MY}receipts/71/`, `GET ${MY}receipts/72/`], 'only the owner routes are used');
  }, MY_FEES);
});

async function sweep(page, label, extra = async () => {}) {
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
        const where = `${label} ${theme} ${style} ${width}px`;
        // Measure the settled appearance: a colour mid-transition is reported in oklab, which the probe does not read.
        await page.waitForFunction(() => !document.getAnimations().some((animation) => animation instanceof CSSTransition));
        await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), where);
        await extra(where);
        for (const { text, ratio } of await contrastReport(page, DASHBOARD_TEXT)) assert.ok(ratio >= 4.5, `${where} ${text}: ${ratio.toFixed(2)}`);
      }
    }
  }
}

test('six appearances and four widths: reversed and corrected rows, My organizational fee and the reversed receipt stay readable', async () => {
  const treasurerFake = server({ corrected: true });
  await scene(treasurerFake.handle, async (page) => {
    await page.getByRole('table', { name: /Organizational fee payments/ }).waitFor();
    await sweep(page, 'fees');
    await page.getByRole('tab', { name: 'Expenses' }).click();
    await page.getByRole('table', { name: /Expenses, First semester/ }).waitFor();
    await sweep(page, 'expenses');
  }, TRANSACTIONS);
  const studentFake = server({ who: 'student', corrected: true });
  await scene(studentFake.handle, async (page) => {
    await page.getByRole('list', { name: 'Cash payments, oldest first' }).first().waitFor();
    await sweep(page, 'my fee');
    await page.getByRole('button', { name: 'View receipt OR-2026/0001' }).click();
    await page.getByRole('dialog', { name: /^Receipt - / }).locator('.rp-reversed').first().waitFor();
    await sweep(page, 'reversed receipt', async (where) => {
      const { viewer } = await receiptMarks(page);
      assert.deepEqual(viewer.map((copy) => [copy.marks, copy.lines[0], copy.color]), [[1, 'REVERSED', 'rgb(204, 0, 0)'],
        [1, 'REVERSED', 'rgb(204, 0, 0)']], where);
      assert.ok(await page.evaluate(() => {
        const dialog = document.querySelector('dialog.receipt-viewer');
        const paper = getComputedStyle(dialog.querySelector('.receipt-paper'));
        const clipped = [...dialog.querySelectorAll('.ssg-receipt *')].some((element) => element.scrollWidth > element.clientWidth + 1
          && getComputedStyle(element).overflow !== 'visible');
        return !clipped && paper.backgroundColor === 'rgb(255, 255, 255)' && dialog.getBoundingClientRect().right <= innerWidth + 0.5
          && dialog.scrollWidth <= dialog.clientWidth + 1;
      }), where);
    });
  }, MY_FEES);
});
