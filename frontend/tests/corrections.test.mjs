// WF-07 FIN-06 corrections: reversal client calls, strict parsers for reversed rows, correction links, the SSG Advisor's
// redacted summaries and the navigation gate. Every request is mocked. FIN-06 is off by default; switched-on copies of the
// client are loaded through module hooks (config rewritten for that copy only): "ledgers" enables FIN-01 to FIN-05 and
// "corrections" also enables FIN-06.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const ON = "VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED: '1', VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED: '1', "
  + "VITE_WORKSPACE_FINANCE_PAYMENTS_ENABLED: '1', VITE_WORKSPACE_FINANCE_EXPENSES_ENABLED: '1', "
  + "VITE_WORKSPACE_FINANCE_REVENUE_ENABLED: '1'";
const FLAGS = {
  ledgers: `({ ${ON} })?.`,
  corrections: `({ ${ON}, VITE_WORKSPACE_FINANCE_CORRECTIONS_ENABLED: '1' })?.`,
};
const PROPAGATE = new Set(['./financialOperationsConfig.ts', './financialOperationsApi.ts', '../finance/financialOperationsConfig.ts']);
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
const off = await import('../src/features/finance/financialOperationsApi.ts?ledgers');
const api = await import('../src/features/finance/financialOperationsApi.ts?corrections');
const { ApiError } = await import('../src/api/client.ts');
hooks.deregister();

const ROOT = '/api/v1/finance/operations/';
const KEY = '0f8fad5b-d9cb-469f-a165-70867728950e';
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Active', school_year_id: 2,
  school_year_label: '2026–2027', start_date: '2026-08-10', end_date: '2026-12-18' };
const treasurer = { account_id: 5, ctug_id: '2026900', full_name: 'Juan Santos' };
const student = { account_id: 8, ctug_id: '2026001', full_name: 'Maria Dela Cruz' };
const role = { role_id: 3, role_name: 'Treasurer' };
const paymentReversal = (overrides = {}) => ({ reversal_id: 3, reference: 'RP-20261209-0A1B2C3D', reversed_at: '2026-12-09T02:00:00+00:00',
  reason: 'Amount entered incorrectly', amount: '300.00', paid_before: '300.00', paid_after: '0.00', reversed_by: treasurer,
  acting_role: role, replacement: null, ...overrides });
const payment = (overrides = {}) => ({ payment_id: 61, obligation_id: 51, reference: 'FP-20261208-0A1B2C3D', sequence: 1,
  amount: '300.00', balance_before: '300.00', balance_after: '0.00', status_after: 'Paid', method: 'Cash',
  recorded_at: '2026-12-08T02:00:00+00:00', processed_by: treasurer, receipt: { receipt_id: 71, receipt_number: 'OR-0001', signed: false },
  validity: 'valid', reversal: null, corrects: null, ...overrides });
const reversedPayment = (overrides = {}) => payment({ validity: 'reversed', reversal: paymentReversal(), ...overrides });
const figures = { obligation_id: 51, fee: '300.00', paid: '0.00', balance: '300.00', status: 'Unpaid', zero_fee: false };
const ledgerReversal = (overrides = {}) => ({ reversal_id: 4, reference: 'RE-20261209-0A1B2C3D', reversed_at: '2026-12-09T02:00:00+00:00',
  reason: 'Recorded twice', amount: '500.00', reversed_by: treasurer, acting_role: role, replacement: null, ...overrides });
const expense = (overrides = {}) => ({ kind: 'expense', entry_id: 41, reference: 'EX-20261208-0A1B2C3D', semester_id: 9, currency: 'PHP',
  amount: '500.00', date: '2026-12-07', recorded_at: '2026-12-08T02:00:00+00:00', recorded_by: treasurer, acting_role: role,
  category: 'supplies', category_label: 'Supplies', description: 'Bond paper', evidence: null, validity: { status: 'valid' },
  corrects: null, ...overrides });
const reversedExpense = () => expense({ validity: { status: 'reversed', reversal: ledgerReversal() } });

const reply = (status, body) => ({ ok: status >= 200 && status < 300, status, headers: new Headers(), json: async () => {
  if (body === undefined) throw new SyntaxError('not json');
  return body;
}, blob: async () => body });
async function withFetch(handler, run) {
  const calls = [];
  const before = globalThis.fetch;
  globalThis.fetch = async (path, init = {}) => {
    calls.push({ path, method: init.method ?? 'GET', body: init.body, init });
    if (path === '/api/v1/auth/csrf/') return reply(200, { csrfToken: 'tok' });
    return handler(path, init);
  };
  try { return await run(calls); } finally { globalThis.fetch = before; }
}
const posts = (calls) => calls.filter((call) => call.method === 'POST');

test('FIN-06 is off by default; reversal and monitoring calls refuse before any request', async () => {
  assert.equal(config.FINANCE_CORRECTIONS_ENABLED, false);
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    for (const call of [() => off.reversePayment(61, { reason: 'x', idempotency_key: KEY }),
      () => off.reverseLedgerEntry('expense', 41, { reason: 'x', idempotency_key: KEY }),
      () => off.monitorTransactions(9, { kind: 'payments' })]) {
      await assert.rejects(call, (error) => error instanceof ApiError && error.status === 503 && error.code === 'feature_disabled');
    }
    // A correction link needs the corrections build.
    await assert.rejects(() => off.recordPayment({ obligation_id: 51, amount: '200', receipt_number: 'OR-0002', expected_balance: '300.00',
      idempotency_key: KEY, sign_receipt: false, corrects_reversal_id: 3 }), (error) => error.code === 'invalid_response');
    assert.equal(calls.length, 0);
  });
});

test('reversed rows are always accepted and shown, whatever the build switch says', () => {
  for (const client of [off, api]) {
    const parsed = client.parsePaymentEntry(reversedPayment({ reversal: paymentReversal({
      replacement: { payment_id: 62, reference: 'FP-20261209-0B1B2C3D' } }) }));
    assert.equal(parsed.validity, 'reversed');
    assert.deepEqual([parsed.reversal.reference, parsed.reversal.paid_after, parsed.reversal.replacement.payment_id],
      ['RP-20261209-0A1B2C3D', '0.00', 62]);
    const entry = client.parseLedgerEntry(reversedExpense(), 'expense');
    assert.equal(entry.validity.status, 'reversed');
    assert.equal(entry.validity.reversal.reason, 'Recorded twice');
  }
  const corrected = api.parsePaymentEntry(payment({ payment_id: 62, reference: 'FP-20261209-0B1B2C3D', corrects: {
    reversal_id: 3, reversal_reference: 'RP-20261209-0A1B2C3D', original_payment_id: 61, original_reference: 'FP-20261208-0A1B2C3D' } }));
  assert.equal(corrected.corrects.original_payment_id, 61);
});

test('malformed validity, reversals and correction links are refused', () => {
  for (const bad of [payment({ validity: 'void' }), payment({ validity: 'reversed' }), payment({ reversal: paymentReversal() }),
    reversedPayment({ reversal: paymentReversal({ reference: 'RE-20261209-0A1B2C3D' }) }),
    reversedPayment({ reversal: paymentReversal({ reason: '' }) }), reversedPayment({ reversal: paymentReversal({ amount: '-1' }) }),
    payment({ corrects: { reversal_id: 3, reversal_reference: 'FP-1', original_payment_id: 61, original_reference: 'FP-20261208-0A1B2C3D' } }),
    payment({ obligation_id: 0 })]) {
    assert.throws(() => api.parsePaymentEntry(bad), (error) => error.code === 'invalid_response');
  }
  for (const bad of [expense({ validity: { status: 'reversed' } }), expense({ validity: { status: 'valid', reversal: null } }),
    expense({ validity: { status: 'reversed', reversal: ledgerReversal({ reference: 'RR-20261209-0A1B2C3D' }) } })]) {
    assert.throws(() => api.parseLedgerEntry(bad, 'expense'), (error) => error.code === 'invalid_response');
  }
});

test('reversing a payment posts the reason once, never retries, and checks the answer', async () => {
  const body = { replayed: false, payment: reversedPayment(), obligation: figures, actions: { record_payment: { status: 'available', can_sign: false } } };
  await withFetch(() => reply(201, body), async (calls) => {
    const result = await api.reversePayment(61, { reason: '  Amount entered incorrectly ', idempotency_key: KEY });
    assert.deepEqual([result.payment.validity, result.obligation.balance, result.record_payment.available], ['reversed', '300.00', true]);
    const [post] = posts(calls);
    assert.equal(post.path, `${ROOT}payments/61/reversal/`);
    assert.deepEqual(JSON.parse(post.body), { reason: 'Amount entered incorrectly', idempotency_key: KEY });
  });
  // A 201 whose body does not match is an unknown outcome (the dialog then offers the same confirmation again).
  await withFetch(() => reply(201, { ...body, payment: payment() }), async (calls) => {
    await assert.rejects(() => api.reversePayment(61, { reason: 'x', idempotency_key: KEY }), (error) => error.outcomeUnknown === true);
    assert.equal(posts(calls).length, 1);
  });
  await withFetch(() => reply(409, { error: { code: 'finance_conflict', message: 'm', reason: 'already_reversed' } }), async (calls) => {
    await assert.rejects(() => api.reversePayment(61, { reason: 'x', idempotency_key: KEY }), (error) => {
      assert.equal(api.financeErrorText(error), 'This transaction has already been reversed. Close this dialog and reload to see the reversal.');
      return true;
    });
    assert.equal(posts(calls).length, 1);
  });
  await withFetch(() => { throw new Error('no request expected'); }, async () => {
    for (const reason of ['', '   ', 'x'.repeat(501)]) {
      await assert.rejects(() => api.reversePayment(61, { reason, idempotency_key: KEY }), (error) => error.code === 'invalid_response');
    }
    await assert.rejects(() => api.reversePayment(61, { reason: 'x', idempotency_key: 'nope' }), (error) => error.code === 'invalid_response');
  });
  assert.equal(api.INVALID_REASONS.reason_required, 'Enter the reason for the reversal.');
});

test('reversing a ledger entry and recording the corrected entry with its link', async () => {
  await withFetch(() => reply(201, { replayed: false, entry: reversedExpense() }), async (calls) => {
    const result = await api.reverseLedgerEntry('expense', 41, { reason: 'Recorded twice', idempotency_key: KEY });
    assert.equal(result.entry.validity.status, 'reversed');
    assert.equal(posts(calls)[0].path, `${ROOT}expenses/41/reversal/`);
  });
  const corrected = expense({ entry_id: 42, reference: 'EX-20261209-0B1B2C3D', amount: '450.00', corrects: { reversal_id: 4,
    reversal_reference: 'RE-20261209-0A1B2C3D', original_entry_id: 41, original_reference: 'EX-20261208-0A1B2C3D' } });
  const input = { semester_id: 9, category: 'supplies', description: 'Bond paper', amount: '450', expense_date: '2026-12-07',
    idempotency_key: KEY, evidence: null, corrects_reversal_id: 4 };
  await withFetch(() => reply(201, { replayed: false, entry: corrected }), async (calls) => {
    const result = await api.recordExpense(input);
    assert.equal(result.entry.corrects.original_entry_id, 41);
    assert.equal(JSON.parse(posts(calls)[0].body).corrects_reversal_id, 4);
  });
  // An answer without the requested link cannot be confirmed.
  await withFetch(() => reply(201, { replayed: false, entry: expense({ entry_id: 42, reference: 'EX-20261209-0B1B2C3D' }) }), async () => {
    await assert.rejects(() => api.recordExpense(input), (error) => error.outcomeUnknown === true);
  });
});

test('the SSG Advisor summaries accept only the redacted fields', async () => {
  const row = (overrides = {}) => ({ kind: 'payment', reference: 'FP-20261208-0A1B2C3D', date: '2026-12-08', amount: '300.00',
    validity: 'reversed', reversal: { reference: 'RP-20261209-0A1B2C3D', reversed_on: '2026-12-09' }, ...overrides });
  const page = (results) => ({ semester, viewer: { mode: 'monitor' }, kind: 'payments', kinds: ['payments', 'expenses', 'revenue'],
    filters: { date_from: null, date_to: null }, page: 1, page_size: 25, total: results.length, valid_count: 0, total_amount: '0.00', results });
  await withFetch(() => reply(200, page([row()])), async (calls) => {
    const data = await api.monitorTransactions(9, { kind: 'payments', date_from: '2026-12-01' });
    assert.deepEqual(data.results[0].reversal, { reference: 'RP-20261209-0A1B2C3D', reversed_on: '2026-12-09' });
    assert.equal(calls[0].path, `${ROOT}monitoring/transactions/9/?kind=payments&date_from=2026-12-01`);
  });
  for (const extra of [{ student: student }, { receipt_number: 'OR-0001' }, { reason: 'x' }, { description: 'x' }, { category_label: 'Supplies' }]) {
    await withFetch(() => reply(200, page([row(extra)])), async () => {
      await assert.rejects(() => api.monitorTransactions(9, { kind: 'payments' }), (error) => error.code === 'invalid_response');
    });
  }
  await withFetch(() => reply(200, { ...page([row()]), viewer: { mode: 'treasurer' } }), async () => {
    await assert.rejects(() => api.monitorTransactions(9, { kind: 'payments' }), (error) => error.code === 'invalid_response');
  });
});

test('Transactions lists the SSG Advisor monitoring code only with the FIN-06 switch and its hint', () => {
  const source = readFileSync(new URL('../src/features/dashboard/navigation.ts', import.meta.url), 'utf8');
  assert.match(source, /const MONITOR_TRANSACTIONS_LIVE = FINANCE_CORRECTIONS_ENABLED && TRANSACTIONS_LIVE;/);
  assert.match(source, /\.\.\.\(MONITOR_TRANSACTIONS_LIVE \? \[FINANCE_MONITOR_TRANSACTIONS_PERMISSION\] : \[\]\)/);
  assert.match(source, /\(MONITOR_TRANSACTIONS_LIVE && finance\?\.monitor_transactions === true\)/);
  assert.equal(config.FINANCE_MONITOR_TRANSACTIONS_PERMISSION, 'finance.monitoring.transactions.read');
  const panel = readFileSync(new URL('../src/features/finance/TransactionsPanel.tsx', import.meta.url), 'utf8');
  assert.match(panel, /const monitor = FINANCE_CORRECTIONS_ENABLED && !tabs\.length && hints\?\.monitor_transactions === true;/);
  assert.match(panel, /correctable && row\.validity === 'valid'/);
});
