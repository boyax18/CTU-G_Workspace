// WF-07 FIN-03 cash payments and receipts: client, parsers, form checks, receipt text, PDF writer and navigation.
// Every request is mocked. FIN-03 is off by default; switched-on copies of the client are loaded through module hooks
// (config rewritten for that copy only): "fin02" enables FIN-01/02 only, "payments" also enables FIN-03.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const FLAGS = {
  fin02: "({ VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED: '1', VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED: '1' })?.",
  payments: "({ VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED: '1', VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED: '1', "
    + "VITE_WORKSPACE_FINANCE_PAYMENTS_ENABLED: '1' })?.",
};
const PROPAGATE = new Set(['./financialOperationsConfig.ts', './financialOperationsApi.ts']);
const hooks = registerHooks({
  resolve(specifier, context, nextResolve) {
    const resolved = nextResolve(specifier, context);
    const query = context.parentURL?.split('?')[1];
    if (query in FLAGS && PROPAGATE.has(specifier)) return { ...resolved, url: `${resolved.url}?${query}`, shortCircuit: true };
    return resolved;
  },
  load(url, context, nextLoad) {
    const [path, query] = url.split('?');
    if (path.endsWith('.ts')) {
      let source = readFileSync(new URL(path), 'utf8');
      if (query in FLAGS && path.endsWith('financialOperationsConfig.ts')) source = source.replaceAll('import.meta.env?.', FLAGS[query]);
      const { outputText } = ts.transpileModule(source, {
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ESNext },
      });
      return { format: 'module', source: outputText, shortCircuit: true };
    }
    return nextLoad(url, context);
  },
});
const config = await import('../src/features/finance/financialOperationsConfig.ts');
const off = await import('../src/features/finance/financialOperationsApi.ts');
const fin02 = await import('../src/features/finance/financialOperationsApi.ts?fin02');
const api = await import('../src/features/finance/financialOperationsApi.ts?payments');
const form = await import('../src/features/finance/paymentForm.ts?payments');
const receiptText = await import('../src/features/finance/receiptFormat.ts');
const pdf = await import('../src/features/finance/receiptPdf.ts');
const format = await import('../src/features/finance/financeFormat.ts');
const navigation = await import('../src/features/dashboard/navigation.ts');
const { ApiError } = await import('../src/api/client.ts');
hooks.deregister();

const ROOT = '/api/v1/finance/operations/';
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Active', school_year_id: 2,
  school_year_label: '2026–2027', start_date: '2026-08-10', end_date: '2026-12-18' };
const collection = { state: 'open', can_collect: true, effective_start_date: '2026-08-10', semester_start_date: '2026-08-10',
  source: 'semester_start', adjusted_start_date: null, setting_version: null, editable: true, today: '2026-12-08' };
const treasurer = { account_id: 5, ctug_id: '2026900', full_name: 'Juan Santos' };
const student = { account_id: 41, ctug_id: '2026001', full_name: 'Maria Dela Cruz' };
const content = (overrides = {}) => ({ layout: 'ssg-treasurer-acknowledgement-v1', receipt_number: 'OR-2026/0001', date: '2026-12-08',
  name: 'DELA CRUZ, MARIA', id_number: '2026001', course_year_section: 'BSIT 1-A', school_year_semester: '2026–2027 - 1st Semester',
  currency: 'PHP', amount: '300.00', amount_in_words: 'Three Hundred Pesos Only', status: 'Partial', received_by: 'JUAN SANTOS',
  signed: false, ...overrides });
const receipt = (overrides = {}) => ({ receipt_id: 71, receipt_number: 'OR-2026/0001', payment_reference: 'FP-20261208-0A1B2C3D',
  payment_id: 61, obligation_id: 51, issued_at: '2026-12-08T02:00:00.123456+00:00', content: content(), content_sha256: 'a'.repeat(64),
  signature: { status: 'unsigned' }, validity: { status: 'valid', reversal: null },
  ...overrides });
const payment = (overrides = {}) => ({ payment_id: 61, obligation_id: 51, reference: 'FP-20261208-0A1B2C3D', sequence: 1, amount: '300.00',
  balance_before: '1500.00', balance_after: '1200.00', status_after: 'Partial', method: 'Cash',
  recorded_at: '2026-12-08T02:00:00.123456+00:00', processed_by: treasurer,
  receipt: { receipt_id: 71, receipt_number: 'OR-2026/0001', signed: false }, validity: 'valid', reversal: null, corrects: null,
  ...overrides });
const figures = { obligation_id: 51, fee: '1500.00', paid: '300.00', balance: '1200.00', status: 'Partial', zero_fee: false };
const recorded = (overrides = {}) => ({ replayed: false, payment: payment(), receipt: receipt(), obligation: figures,
  signature: { requested: false, applied: false }, ...overrides });
const KEY = '0f8fad5b-d9cb-469f-a165-70867728950e';
const input = (overrides = {}) => ({ obligation_id: 51, amount: '300', receipt_number: ' OR-2026/0001 ', expected_balance: '1500.00',
  idempotency_key: KEY, sign_receipt: false, ...overrides });
const ACTIONS_ON = { payment_history: { status: 'available' }, record_payment: { status: 'available', can_sign: true } };
const detail = (overrides = {}) => ({ obligation_id: 51, semester, student, course_code: 'BSIT', year_level: 1,
  section: { section_id: 7, name: 'BSIT 1-A', short_name: '1-A' }, fee_revision_number: 2, currency: 'PHP',
  assessed_at: '2026-08-12T01:00:00+00:00', ...figures, settled_at: null, settled_without_payment: false,
  payment_history: { status: 'available', results: [payment()] }, collection, actions: ACTIONS_ON, ...overrides });
const unavailable = (dependency) => ({ status: 'unavailable', amount: null, dependency });
const overview = (overrides = {}) => ({
  semester, viewer: { mode: 'treasurer' }, filters: { date_from: null, date_to: null }, collection: { ...collection, can_edit: true },
  position: { scope: 'semester_current', total_obligations: '1500.00', collected: '300.00', outstanding: '1200.00',
    collected_source: 'settlement_projection', obligation_count: 1, paid_count: 0, partial_count: 1, unpaid_count: 0, zero_fee_count: 0,
    participation_count: 1, missing_obligation_count: 0, collection_progress_percent: '20.00', collection_progress_reason: null,
    payment_recording: { status: 'available' } },
  activity: { scope: 'semester_to_date', fees_assessed: { status: 'available', amount: '1500.00', count: 1, zero_fee_count: 0 },
    organizational_fees_collected: { status: 'available', amount: '300.00', count: 1 }, other_revenue: unavailable('FIN-05'),
    expenses: unavailable('FIN-04'), net_cash_inflow: unavailable('FIN-04/FIN-05'), reversals: { status: 'not_applicable', dependency: 'FIN-06' } },
  charts: { settlement: [{ status: 'Paid', count: 0 }, { status: 'Partial', count: 1 }, { status: 'Unpaid', count: 0 }],
    position: [{ key: 'collected', amount: '300.00' }, { key: 'outstanding', amount: '1200.00' }],
    daily_collections: { status: 'available', days: [{ date: '2026-12-07', amount: '0.00', count: 0 }, { date: '2026-12-08', amount: '300.00', count: 1 }] } },
  ...overrides,
});
const transactionsPage = (overrides = {}) => ({ semester, viewer: { mode: 'treasurer' }, filters: { date_from: null, date_to: null },
  page: 1, page_size: 25, total: 1, valid_count: 1, total_amount: '300.00', results: [{ ...payment(), student }], ...overrides });

const reply = (status, body) => ({ ok: status >= 200 && status < 300, status, headers: new Headers(), json: async () => {
  if (body === undefined) throw new SyntaxError('not json');
  return body;
} });
async function withFetch(handler, run) {
  const calls = [];
  const before = globalThis.fetch;
  globalThis.fetch = async (path, init = {}) => {
    calls.push({ path, method: init.method ?? 'GET', body: init.body, headers: init.headers ?? {}, init });
    if (path === '/api/v1/auth/csrf/') return reply(200, { csrfToken: 'tok' });
    return handler(path, init);
  };
  try { return await run(calls); } finally { globalThis.fetch = before; }
}
const failure = (status, error) => reply(status, { error });

test('FIN-03 is off by default; the client refuses before any request', async () => {
  assert.equal(config.FINANCE_PAYMENTS_ENABLED, false);
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    for (const client of [off, fin02]) {
      for (const call of [() => client.recordPayment(input()), () => client.getReceipt(71), () => client.getReceiptSignature(71),
        () => client.listTransactions(9)]) {
        await assert.rejects(call, (error) => error instanceof ApiError && error.status === 503 && error.code === 'feature_disabled');
      }
    }
    assert.equal(calls.length, 0);
  });
});

test('a FIN-01/02 build still rejects every FIN-03 ledger shape it cannot show', async () => {
  const bodies = [
    [() => fin02.getObligationDetail(51), detail()],
    [() => fin02.getObligationDetail(51), detail({ payment_history: { status: 'available', results: [] },
      actions: { payment_history: { status: 'available' }, record_payment: { status: 'unavailable', dependency: 'FIN-03' } } })],
    [() => fin02.getFinancialOverview(9), overview()],
    [() => fin02.getFinancialOverview(9), overview({ position: { ...overview().position, payment_recording: { status: 'unavailable', dependency: 'FIN-03' } },
      charts: { ...overview().charts, daily_collections: { status: 'unavailable', dependency: 'FIN-03' } } })],
  ];
  for (const [call, body] of bodies) {
    await withFetch(() => reply(200, body), async () => {
      await assert.rejects(call, (error) => error.code === 'invalid_response');
    });
  }
});

test('record payment: one CSRF-protected POST with the exact typed values and the confirmation key', async () => {
  await withFetch(() => reply(201, recorded()), async (calls) => {
    const result = await api.recordPayment(input({ sign_receipt: true }));
    const posts = calls.filter((call) => call.method === 'POST');
    assert.equal(posts.length, 1);
    assert.equal(posts[0].path, `${ROOT}payments/`);
    assert.equal(posts[0].headers['X-CSRFToken'], 'tok');
    assert.deepEqual(JSON.parse(posts[0].body), { obligation_id: 51, amount: '300', receipt_number: 'OR-2026/0001',
      expected_balance: '1500.00', idempotency_key: KEY, sign_receipt: true });
    assert.equal(result.replayed, false);
    assert.deepEqual([result.payment.reference, result.payment.status_after, result.receipt.receipt_number, result.obligation.balance],
      ['FP-20261208-0A1B2C3D', 'Partial', 'OR-2026/0001', '1200.00']);
    assert.equal(result.receipt.content.amount_in_words, 'Three Hundred Pesos Only');
  });
  await withFetch(() => reply(200, recorded({ replayed: true })), async () => {
    assert.equal((await api.recordPayment(input())).replayed, true);
  });
});

test('record payment: invalid input is refused locally; the receipt number is never generated or changed', async () => {
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    for (const bad of [input({ receipt_number: '' }), input({ receipt_number: '   ' }), input({ receipt_number: 'A'.repeat(51) }),
      input({ receipt_number: 'OR 2026' }), input({ receipt_number: 'OR--1' }), input({ receipt_number: '-1' }),
      input({ amount: '1,000' }), input({ amount: '-5' }), input({ amount: '1e3' }), input({ amount: '10.505' }),
      input({ amount: '100001' }), input({ amount: '0' }), input({ amount: '0.00' }), input({ idempotency_key: 'not-a-uuid' }), input({ obligation_id: 0 }),
      input({ expected_balance: '1500' }), input({ sign_receipt: 'yes' })]) {
      await assert.rejects(api.recordPayment(bad), (error) => error.code === 'invalid_response');
    }
    assert.equal(calls.length, 0);
  });
  assert.match(api.newIdempotencyKey(), /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  assert.notEqual(api.newIdempotencyKey(), api.newIdempotencyKey());
  const dialog = readFileSync(new URL('../src/features/finance/RecordPaymentDialog.tsx', import.meta.url), 'utf8');
  assert.match(dialog, /useState<Values>\(\{ amount: '', receiptNumber: '', sign: false \}\)/);
  const receiptInput = dialog.slice(dialog.indexOf(`<input id={\`\${ids}-receipt\`}`), dialog.indexOf('</Field>', dialog.indexOf('-receipt`}')));
  assert.ok(receiptInput.length > 0 && !/placeholder|defaultValue|newIdempotencyKey|receipt_number_suggest/.test(receiptInput));
  assert.doesNotMatch(dialog, /setValues\([^)]*receiptNumber: (?!'')/);
});

test('record payment: a malformed success is outcome-unknown; refusals map to fixed text', async () => {
  for (const body of [recorded({ receipt: receipt({ payment_id: 62 }) }), recorded({ payment: payment({ status_after: 'Paid' }) }),
    recorded({ obligation: { ...figures, obligation_id: 52 } }), { ok: true }]) {
    await withFetch(() => reply(201, body), async () => {
      await assert.rejects(api.recordPayment(input()), (error) => error.outcomeUnknown === true);
    });
  }
  const cases = [
    [failure(409, { code: 'finance_conflict', reason: 'receipt_number_taken' }), /already been used/],
    [failure(409, { code: 'finance_conflict', reason: 'balance_changed' }), /balance changed after you reviewed it/],
    [failure(409, { code: 'finance_conflict', reason: 'already_settled' }), /already fully paid/],
    [failure(409, { code: 'finance_conflict', reason: 'collection_not_open' }), /Collection is not open/],
    [failure(409, { code: 'finance_conflict', reason: 'idempotency_conflict' }), /already used for a different payment/],
    [failure(409, { code: 'finance_conflict', reason: 'period_archived' }), /Archived semesters are protected/],
    [failure(503, { code: 'finance_unavailable' }), /could not be confirmed/],
  ];
  for (const [response, expected] of cases) {
    await withFetch(() => response, async () => {
      const error = await api.recordPayment(input()).catch((caught) => caught);
      assert.ok(error instanceof ApiError);
      assert.match(api.financeErrorText(error), expected);
    });
  }
});

test('receipts: strict snapshot parser; both copies render exactly the stored content', async () => {
  await withFetch(() => reply(200, receipt()), async (calls) => {
    const data = await api.getReceipt(71);
    assert.equal(calls[0].path, `${ROOT}receipts/71/`);
    assert.deepEqual([data.receipt_number, data.content.status, data.content.received_by, data.signed],
      ['OR-2026/0001', 'Partial', 'JUAN SANTOS', false]);
  });
  for (const body of [receipt({ receipt_id: 72 }), receipt({ content: content({ layout: 'student-v1' }) }),
    receipt({ content: content({ receipt_number: 'OR-2026/0002' }) }), receipt({ content: content({ signed: true }) }),
    receipt({ content_sha256: 'zz' }), receipt({ content: content({ currency: 'USD' }) }), receipt({ validity: { status: 'reversed' } }),
    receipt({ content: content({ status: 'Unpaid' }) }), receipt({ payment_reference: 'R-1' })]) {
    await withFetch(() => reply(200, body), async () => {
      await assert.rejects(api.getReceipt(71), (error) => error.code === 'invalid_response');
    });
  }
  const signed = receipt({ signature: { status: 'signed' }, content: content({ signed: true }) });
  await withFetch(() => reply(200, signed), async () => assert.equal((await api.getReceipt(71)).signed, true));
});

test('receipt signature: private image bytes through the authorized endpoint, never a public URL', async () => {
  const png = (type, size = 10) => ({ ok: true, status: 200, headers: new Headers(), blob: async () => new Blob([new Uint8Array(size)], { type }) });
  await withFetch(() => png('image/png'), async (calls) => {
    const blob = await api.getReceiptSignature(71);
    assert.equal(blob.type, 'image/png');
    assert.equal(calls[0].path, `${ROOT}receipts/71/signature/`);
    assert.deepEqual([calls[0].init.credentials, calls[0].init.cache], ['same-origin', 'no-store']);
  });
  for (const response of [png('text/html'), png('image/png', 0), { ok: false, status: 404, headers: new Headers(), blob: async () => new Blob() }]) {
    await withFetch(() => response, async () => {
      await assert.rejects(api.getReceiptSignature(71), (error) => error.code === 'signature_unavailable');
    });
  }
});

test('payment history, transactions and daily collections parse from the ledger', async () => {
  await withFetch(() => reply(200, detail()), async () => {
    const data = await api.getObligationDetail(51);
    assert.equal(data.payment_history.available, true);
    assert.deepEqual(data.payment_history.results.map((entry) => [entry.sequence, entry.receipt.receipt_number]), [[1, 'OR-2026/0001']]);
    assert.deepEqual(data.actions.record_payment, { available: true, dependency: null, reason: null, can_sign: true });
  });
  for (const body of [detail({ payment_history: { status: 'available', results: [payment({ balance_after: '0.00' })] } }),
    detail({ payment_history: { status: 'available', results: [payment({ method: 'GCash' })] } }),
    detail({ payment_history: { status: 'available', results: [payment({ receipt: { receipt_id: 71, receipt_number: 'OR 1', signed: false } })] } }),
    detail({ actions: { payment_history: { status: 'available' }, record_payment: { status: 'unavailable', reason: 'busy' } } })]) {
    await withFetch(() => reply(200, body), async () => {
      await assert.rejects(api.getObligationDetail(51), (error) => error.code === 'invalid_response');
    });
  }
  await withFetch(() => reply(200, detail({ actions: { payment_history: { status: 'available' },
    record_payment: { status: 'unavailable', reason: 'collection_not_open' } } })), async () => {
    const { actions } = await api.getObligationDetail(51);
    assert.equal(format.recordUnavailableText(actions.record_payment), 'Recording cash payments is not available: collection is not open for this semester.');
  });
  await withFetch(() => reply(200, transactionsPage({ page: 2, total: 30 })), async (calls) => {
    const page = await api.listTransactions(9, { q: ' OR-2026 ', date_from: '2026-12-01', date_to: '2026-12-08', page: 2 });
    assert.equal(calls[0].path, `${ROOT}transactions/9/?q=OR-2026&date_from=2026-12-01&date_to=2026-12-08&page=2`);
    assert.deepEqual([page.total, page.total_amount, page.results[0].student.ctug_id], [30, '300.00', '2026001']);
  });
  for (const body of [transactionsPage({ semester: { ...semester, semester_id: 10 } }), transactionsPage({ total_amount: 300 }),
    transactionsPage({ results: [payment()] })]) {
    await withFetch(() => reply(200, body), async () => {
      await assert.rejects(api.listTransactions(9), (error) => error.code === 'invalid_response');
    });
  }
  await withFetch(() => reply(200, overview()), async () => {
    const data = await api.getFinancialOverview(9);
    assert.deepEqual(data.daily, { available: true, days: [{ date: '2026-12-07', amount: '0.00', count: 0 },
      { date: '2026-12-08', amount: '300.00', count: 1 }] });
    assert.deepEqual([data.position.payment_recording.available, data.activity.organizational_fees_collected.amount], [true, '300.00']);
  });
});

test('payment form checks match the server rules (exact centavos, no overpayment)', () => {
  const ok = { amount: '300', receiptNumber: 'OR-2026/0001', sign: false };
  assert.deepEqual(form.validatePayment(ok, '1500.00'), {});
  assert.deepEqual(form.validatePayment({ ...ok, amount: '1500.00' }, '1500.00'), {});
  assert.match(form.validatePayment({ ...ok, amount: '1500.01' }, '1500.00').amount, /Overpayment is not allowed/);
  assert.match(form.validatePayment({ ...ok, amount: '0.00' }, '1500.00').amount, /more than ₱0.00/);
  assert.match(form.validatePayment({ ...ok, amount: '' }, '1500.00').amount, /Enter the cash amount/);
  assert.match(form.validatePayment({ ...ok, amount: '12.345' }, '1500.00').amount, /two decimal places/);
  assert.match(form.validatePayment({ ...ok, receiptNumber: '' }, '1500.00').receiptNumber, /Enter the receipt code or number/);
  assert.match(form.validatePayment({ ...ok, receiptNumber: 'OR 1' }, '1500.00').receiptNumber, /letters and digits/i);
  assert.match(form.validatePayment({ ...ok, receiptNumber: 'X'.repeat(51) }, '1500.00').receiptNumber, /at most 50/);
  assert.equal(form.normalizedAmount('250.5'), '250.50');
  assert.equal(form.normalizedAmount('0.1'), '0.10');
  assert.deepEqual([receiptText.toCentavos('0.29'), receiptText.toCentavos('100000'), receiptText.fromCentavos(1499_99)], [29, 10_000_000, '1499.99']);
});

test('receipt text follows the original SSG Treasurer receipt', () => {
  assert.equal(receiptText.receiptDate('2026-12-08'), '12/08/26');
  assert.equal(receiptText.receiptAmount('1500.00'), '₱ 1500.00');
  assert.equal(receiptText.receiptFileName('DELA CRUZ, MARIA', 'OR-2026/0001'), 'DELA_CRUZ_MARIA_OR-2026-0001.pdf');
  assert.equal(receiptText.receiptFileName('', '...'), 'Student_receipt.pdf');
  const source = readFileSync(new URL('../src/features/finance/ReceiptDocument.tsx', import.meta.url), 'utf8');
  for (const label of ['SUPREME STUDENT GOVERNMENT', 'Cebu Technological University - Ginatilan Campus', 'Organization Fee',
    "Treasurer's Copy", "Owner's Copy", '✂ cut here', 'Acknowledgement Receipt', 'Receipt No. ', 'Name:', 'ID Number:',
    'Course/Year/Section:', 'S.Y.-Semester:', 'Amount Paid:', 'Amount in words:', 'Status:', 'Received by:',
    '(Signature over Printed Name)']) assert.ok(source.includes(label), label);
  assert.doesNotMatch(source, /watermark|logo|<img(?![^>]*rp-sig-image)/i);
  const css = readFileSync(new URL('../src/css/receipt.css', import.meta.url), 'utf8');
  assert.match(css, /inline-size: 620px; background: #ffffff/);
  assert.match(css, /\.rp-receipt-number \{ color: #cc0000; \}/);
  assert.match(css, /@page \{ margin: 12mm; size: auto; \}/);
});

test('PDF writer: one 216 × 330 mm page, 8 mm margin, aspect kept, valid cross-reference table', () => {
  const jpeg = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 0xff, 0xd9]);
  const bytes = pdf.buildJpegPdf(jpeg, 1860, 2100);
  const text = new TextDecoder('latin1').decode(bytes);
  assert.ok(text.startsWith('%PDF-1.4\n'));
  assert.ok(text.endsWith('%%EOF\n'));
  assert.match(text, /\/MediaBox \[0 0 612\.283 935\.433\]/);
  assert.match(text, /\/Width 1860 \/Height 2100 \/ColorSpace \/DeviceRGB \/BitsPerComponent 8 \/Filter \/DCTDecode \/Length 9 >>/);
  const xref = Number(/startxref\n(\d+)\n%%EOF\n$/.exec(text)[1]);
  assert.equal(text.slice(xref, xref + 4), 'xref');
  const offsets = [...text.slice(xref).matchAll(/^(\d{10}) 00000 n $/gm)].map((match) => Number(match[1]));
  assert.equal(offsets.length, 5);
  offsets.forEach((offset, index) => assert.equal(text.slice(offset, offset + `${index + 1} 0 obj`.length), `${index + 1} 0 obj`));
  const contentLength = Number(/4 0 obj\n<< \/Length (\d+) >>/.exec(text)[1]);
  assert.match(text.slice(text.indexOf('stream\n', text.indexOf('4 0 obj')) + 7).slice(0, contentLength), /^q [\d.]+ 0 0 [\d.]+ [\d.]+ [\d.]+ cm \/Im0 Do Q\n$/);
  const wide = pdf.imagePlacement(1860, 2100);
  assert.ok(Math.abs(wide.width - (612.283 - 2 * 22.677)) < 0.01 && Math.abs(wide.x - 22.677) < 0.01);
  assert.ok(Math.abs(wide.y + wide.height - (935.433 - 22.677)) < 0.01);
  const tall = pdf.imagePlacement(1860, 4000);
  assert.ok(Math.abs(tall.height - (935.433 - 2 * 22.677)) < 0.01 && Math.abs(tall.width / tall.height - 1860 / 4000) < 1e-9);
  assert.ok(Math.abs(tall.x - (612.283 - tall.width) / 2) < 0.01);
  assert.throws(() => pdf.buildJpegPdf(new Uint8Array([0x89, 0x50, 0x4e, 0x47]), 10, 10));
  assert.throws(() => pdf.buildJpegPdf(jpeg, 0, 10));
});

test('signature ink: the original CSS filter is reproduced for the PDF (black ink becomes the receipt red)', () => {
  const steps = pdf.parseCssFilter('invert(0.12) sepia(1) saturate(50) hue-rotate(345deg) brightness(0.8) contrast(1.19)');
  assert.equal(steps.length, 6);
  assert.deepEqual(pdf.parseCssFilter('invert(12%) sepia(100%) saturate(5000%) hue-rotate(345deg) brightness(80%) contrast(119%)'), steps);
  const ink = new Uint8ClampedArray([0, 0, 0, 255, 0, 0, 0, 0]);
  pdf.applyFilterSteps(ink, steps);
  const [r, g, b, a] = ink;
  assert.ok(r > 100 && r > g * 3 && r > b * 3 && a === 255, `ink ${r},${g},${b}`);
  assert.deepEqual([...ink.slice(4)], [0, 0, 0, 0]);
  const white = new Uint8ClampedArray([0, 0, 0, 255]);
  pdf.applyFilterSteps(white, pdf.parseCssFilter('invert(1)'));
  assert.deepEqual([...white], [255, 255, 255, 255]);
  assert.deepEqual(pdf.parseCssFilter('none'), []);
  assert.equal(pdf.parseCssFilter('blur(2px)'), null);
});

test('Transactions follows its FIN-03 switch and the session hint for the selected context', () => {
  const transactions = navigation.getDashboardItem('finance-transactions');
  assert.deepEqual([transactions.integration, transactions.requiredAny], ['planned', ['finance.payments.read']]);
  const source = readFileSync(new URL('../src/features/dashboard/navigation.ts', import.meta.url), 'utf8');
  // Transactions is live when any ledger is (FIN-03 Organizational fees, FIN-04 Expenses or FIN-05 Revenue).
  assert.match(source, /const TRANSACTIONS_LIVE = FINANCE_PAYMENTS_ENABLED \|\| FINANCE_EXPENSES_ENABLED \|\| FINANCE_REVENUE_ENABLED;/);
  assert.match(source, /integration: TRANSACTIONS_LIVE \? 'shell' : planned/);
  assert.match(source, /\(FINANCE_PAYMENTS_ENABLED && finance\?\.transactions === true\)/);
  const page = readFileSync(new URL('../src/features/dashboard/SessionDashboardPage.tsx', import.meta.url), 'utf8');
  assert.match(page, /if \(view === 'finance-transactions' && \(FINANCE_PAYMENTS_ENABLED \|\| FINANCE_EXPENSES_ENABLED \|\| FINANCE_REVENUE_ENABLED\)\) \{\s+return <TransactionsPanel \/>;/);
  assert.equal(format.niceMax(0), 1);
  assert.deepEqual([format.niceMax(300), format.niceMax(1500), format.niceMax(4200), format.niceMax(10_000)], [500, 2000, 5000, 10_000]);
});
