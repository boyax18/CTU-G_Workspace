// WF-07 FIN-07 My organizational fee: the Student's own read-only record, strict owner-view parsers (no staff
// bookkeeping accepted), the paid amount checked against the valid payments, the receipt routes and the navigation gate.
// Every request is mocked. FIN-07 is off by default; switched-on copies of the client are loaded through module hooks
// (config rewritten for that copy only): "payments" enables FIN-01 to FIN-03 and "fees" also enables FIN-07.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const ON = "VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED: '1', VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED: '1', "
  + "VITE_WORKSPACE_FINANCE_PAYMENTS_ENABLED: '1'";
const FLAGS = {
  payments: `({ ${ON} })?.`,
  fees: `({ ${ON}, VITE_WORKSPACE_FINANCE_STUDENT_FEES_ENABLED: '1' })?.`,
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
const off = await import('../src/features/finance/financialOperationsApi.ts?payments');
const api = await import('../src/features/finance/financialOperationsApi.ts?fees');
const { ApiError } = await import('../src/api/client.ts');
hooks.deregister();

const MY = '/api/v1/finance/my-fees/';
const semester = (overrides = {}) => ({ semester_id: 9, term: 'first', label: 'First semester', status: 'Active',
  school_year_id: 2, school_year_label: '2026–2027', start_date: '2026-08-10', end_date: '2026-12-18', ...overrides });
const payment = (overrides = {}) => ({ payment_id: 61, reference: 'FP-20261208-0A1B2C3D', sequence: 1, amount: '300.00',
  balance_after: '0.00', status_after: 'Paid', method: 'Cash', recorded_at: '2026-12-08T02:00:00+00:00',
  receipt: { receipt_id: 71, receipt_number: 'OR-0001', signed: false }, validity: 'valid', reversal: null, corrects: null,
  ...overrides });
const reversed = () => payment({ validity: 'reversed', reversal: { reference: 'RP-20261209-0A1B2C3D', reversed_at: '2026-12-09T02:00:00+00:00' } });
const obligation = (overrides = {}) => ({ obligation_id: 51, fee: '300.00', paid: '300.00', balance: '0.00', status: 'Paid',
  zero_fee: false, semester: semester(), course_code: 'BSIT', year_level: 1,
  section: { section_id: 4, name: 'BSIT - 1A', short_name: '1A' }, currency: 'PHP', assessed_at: '2026-08-20T02:00:00+00:00',
  settled_at: '2026-12-08T02:00:00+00:00', settled_without_payment: false, payments: [payment()], ...overrides });
const body = (results) => ({ viewer: { mode: 'owner' }, results });
const receipt = (overrides = {}) => ({ receipt_id: 71, receipt_number: 'OR-0001', payment_reference: 'FP-20261208-0A1B2C3D',
  payment_id: 61, obligation_id: 51, issued_at: '2026-12-08T02:00:00+00:00',
  content: { layout: 'ssg-treasurer-acknowledgement-v1', receipt_number: 'OR-0001', date: '2026-12-08', name: 'DELA CRUZ, MARIA',
    id_number: '2026001', course_year_section: 'BSIT - 1A', school_year_semester: '2026–2027 - 1st Semester', currency: 'PHP',
    amount: '300.00', amount_in_words: 'Three Hundred Pesos Only', status: 'Paid', received_by: 'JUAN SANTOS', signed: false },
  content_sha256: 'a'.repeat(64), signature: { status: 'unsigned' }, validity: { status: 'valid', reversal: null }, ...overrides });

const reply = (status, data) => ({ ok: status >= 200 && status < 300, status, headers: new Headers(), json: async () => data,
  blob: async () => data });
async function withFetch(handler, run) {
  const calls = [];
  const before = globalThis.fetch;
  globalThis.fetch = async (path, init = {}) => {
    calls.push({ path, method: init.method ?? 'GET' });
    return handler(path, init);
  };
  try { return await run(calls); } finally { globalThis.fetch = before; }
}

test('FIN-07 is off by default; the own-record calls refuse before any request', async () => {
  assert.equal(config.FINANCE_STUDENT_FEES_ENABLED, false);
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    for (const call of [() => off.getMyFees(), () => off.getMyReceipt(71), () => off.getMyReceiptSignature(71)]) {
      await assert.rejects(call, (error) => error instanceof ApiError && error.status === 503 && error.code === 'feature_disabled');
    }
    assert.equal(calls.length, 0);
  });
});

test('the own record parses every period with its history, oldest payment first', async () => {
  const earlier = obligation({ obligation_id: 50, semester: semester({ semester_id: 8, status: 'Archived', term: 'second',
    label: 'Second semester', school_year_label: '2025–2026' }), fee: '300.00', paid: '120.00', balance: '180.00',
    status: 'Partial', settled_at: null, payments: [payment({ amount: '120.00', balance_after: '180.00', status_after: 'Partial' })] });
  await withFetch(() => reply(200, body([obligation(), earlier])), async (calls) => {
    const data = await api.getMyFees();
    assert.equal(calls[0].path, MY);
    assert.deepEqual(data.map((row) => [row.semester.status, row.paid, row.balance, row.payments.length]),
      [['Active', '300.00', '0.00', 1], ['Archived', '120.00', '180.00', 1]]);
  });
  // A reversed payment stays listed and does not count; the replacement names the payment it replaces.
  const corrected = obligation({ paid: '200.00', balance: '100.00', status: 'Partial', settled_at: null, payments: [reversed(),
    payment({ payment_id: 62, reference: 'FP-20261209-0B1B2C3D', sequence: 2, amount: '200.00', balance_after: '100.00',
      status_after: 'Partial', receipt: { receipt_id: 72, receipt_number: 'OR-0002', signed: false },
      corrects: { original_reference: 'FP-20261208-0A1B2C3D' } })] });
  const [row] = api.parseMyFees(body([corrected]));
  assert.deepEqual(row.payments.map((p) => [p.validity, p.reversal?.reference ?? null, p.corrects?.original_reference ?? null]),
    [['reversed', 'RP-20261209-0A1B2C3D', null], ['valid', null, 'FP-20261208-0A1B2C3D']]);
  // A zero fee is settled without a payment; no payment is fabricated.
  const zero = obligation({ fee: '0.00', paid: '0.00', zero_fee: true, settled_without_payment: true, payments: [] });
  assert.equal(api.parseMyFees(body([zero]))[0].settled_without_payment, true);
  assert.deepEqual(api.parseMyFees(body([])), []);
});

test('staff bookkeeping, inconsistent figures and other viewers are refused', () => {
  const bad = [
    body([obligation({ payments: [payment({ processed_by: { account_id: 5, ctug_id: '2026900', full_name: 'Juan Santos' } })] })]),
    body([obligation({ payments: [payment({ balance_before: '300.00' })] })]),
    body([obligation({ payments: [{ ...reversed(), reversal: { ...reversed().reversal, reason: 'Wrong amount' } }] })]),
    body([obligation({ payments: [payment({ corrects: { original_reference: 'FP-20261208-0A1B2C3D', reversal_id: 3 } })] })]),
    body([obligation({ paid: '200.00', balance: '100.00', status: 'Partial' })]),   // paid does not match the valid payments
    body([obligation({ payments: [reversed()] })]),                                // a reversed payment counted as paid
    body([obligation({ balance: '10.00' })]),                                      // fee - paid != balance
    body([obligation(), obligation({ obligation_id: 52 })]),                       // one obligation per semester
    { viewer: { mode: 'treasurer' }, results: [] },
  ];
  for (const value of bad) assert.throws(() => api.parseMyFees(value), (error) => error.code === 'invalid_response');
});

test('own receipts and signatures use only the owner routes', async () => {
  await withFetch(() => reply(200, receipt()), async (calls) => {
    const data = await api.getMyReceipt(71);
    assert.equal(data.receipt_number, 'OR-0001');
    assert.equal(calls[0].path, `${MY}receipts/71/`);
  });
  await withFetch(() => reply(200, receipt({ validity: { status: 'reversed', reversal: { reference: 'RP-20261209-0A1B2C3D',
    reversed_at: '2026-12-09T02:00:00+00:00' } } })), async () => {
    assert.equal((await api.getMyReceipt(71)).validity.status, 'reversed');
  });
  await withFetch(() => reply(404, { error: { code: 'not_found', message: 'm' } }), async () => {
    await assert.rejects(() => api.getMyReceipt(72), (error) => {
      assert.equal(api.financeErrorText(error), 'The requested financial record is unavailable.');
      return true;
    });
  });
  const png = new Blob([new Uint8Array([137, 80, 78, 71])], { type: 'image/png' });
  await withFetch(() => reply(200, png), async (calls) => {
    assert.equal((await api.getMyReceiptSignature(71)).size, 4);
    assert.equal(calls[0].path, `${MY}receipts/71/signature/`);
  });
  await assert.rejects(() => api.getMyReceipt(0), (error) => error.code === 'invalid_response');
  assert.equal(api.financeErrorText(new ApiError('x', 403, 'access_denied', {}, { reason: 'student_context_required' })),
    'Switch to your Student role to view your organizational fee.');
});

test('My organizational fee follows its FIN-07 switch and the session hint; the page never writes', () => {
  const source = readFileSync(new URL('../src/features/dashboard/navigation.ts', import.meta.url), 'utf8');
  assert.match(source, /integration: FINANCE_STUDENT_FEES_ENABLED \? 'shell' : planned,/);
  assert.match(source, /if \(item\.id === 'my-payments' && FINANCE_STUDENT_FEES_ENABLED\) return finance\?\.my_fees === true;/);
  assert.deepEqual([config.FINANCE_SELF_PAYMENTS_PERMISSION, config.FINANCE_SELF_RECEIPTS_PERMISSION],
    ['finance.payments.self.read', 'finance.receipts.self.read']);
  const panel = readFileSync(new URL('../src/features/finance/MyOrganizationalFeePanel.tsx', import.meta.url), 'utf8');
  assert.doesNotMatch(panel, /postJSON|recordPayment|reversePayment/);
  assert.match(panel, /source=\{OWN_RECEIPT_SOURCE\}/);
  const gate = readFileSync(new URL('../src/features/onboarding/studentGateRules.ts', import.meta.url), 'utf8');
  assert.match(gate, /export const STUDENT_SEMESTER_VIEWS: readonly DashboardView\[\] = \['my-subjects'\];/);
});
