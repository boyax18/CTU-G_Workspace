// WF-07 FIN-04 expenses: client, strict parsers, form checks, evidence download and the overview guard.
// Every request is mocked. FIN-04 is off by default; switched-on copies of the client are loaded through module hooks
// (config rewritten for that copy only): "payments" enables FIN-01 to FIN-03, "expenses" also enables FIN-04.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const ON = "VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED: '1', VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED: '1', "
  + "VITE_WORKSPACE_FINANCE_PAYMENTS_ENABLED: '1'";
const FLAGS = {
  payments: `({ ${ON} })?.`,
  expenses: `({ ${ON}, VITE_WORKSPACE_FINANCE_EXPENSES_ENABLED: '1' })?.`,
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
const payments = await import('../src/features/finance/financialOperationsApi.ts?payments');
const api = await import('../src/features/finance/financialOperationsApi.ts?expenses');
const form = await import('../src/features/finance/ledgerForm.ts?expenses');
const navigation = await import('../src/features/dashboard/navigation.ts');
const { ApiError } = await import('../src/api/client.ts');
hooks.deregister();

const ROOT = '/api/v1/finance/operations/';
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Active', school_year_id: 2,
  school_year_label: '2026–2027', start_date: '2026-08-10', end_date: '2026-12-18' };
const treasurer = { account_id: 5, ctug_id: '2026900', full_name: 'Juan Santos' };
const KEY = '0f8fad5b-d9cb-469f-a165-70867728950e';
const entry = (overrides = {}) => ({ kind: 'expense', entry_id: 31, reference: 'EX-20261208-0A1B2C3D', semester_id: 9,
  currency: 'PHP', amount: '780.00', date: '2026-12-07', recorded_at: '2026-12-08T02:00:00+00:00', recorded_by: treasurer,
  acting_role: { role_id: 3, role_name: 'Treasurer' }, description: 'Tarpaulin printing', category: 'printing',
  category_label: 'Printing', evidence: { evidence_id: 4, file_type: 'pdf', content_type: 'application/pdf', byte_size: 2048 },
  validity: { status: 'valid' }, ...overrides });
const page = (overrides = {}) => ({ semester, viewer: { mode: 'treasurer' }, filters: { date_from: null, date_to: null }, page: 1,
  page_size: 25, total: 1, valid_count: 1, total_amount: '780.00', results: [entry()],
  recording: { status: 'available', can_attach_evidence: true }, ...overrides });
const input = (overrides = {}) => ({ semester_id: 9, category: 'printing', description: '  Tarpaulin printing ', amount: '780.00',
  expense_date: '2026-12-07', idempotency_key: KEY, evidence: null, ...overrides });
const unavailable = (dependency) => ({ status: 'unavailable', amount: null, dependency });
const collection = { state: 'open', can_collect: true, effective_start_date: '2026-08-10', semester_start_date: '2026-08-10',
  source: 'semester_start', adjusted_start_date: null, setting_version: null, editable: true, today: '2026-12-08', can_edit: true };
const overview = (activity = {}) => ({
  semester, viewer: { mode: 'treasurer' }, filters: { date_from: null, date_to: null }, collection,
  position: { scope: 'semester_current', total_obligations: '1500.00', collected: '300.00', outstanding: '1200.00',
    collected_source: 'settlement_projection', obligation_count: 1, paid_count: 0, partial_count: 1, unpaid_count: 0, zero_fee_count: 0,
    participation_count: 1, missing_obligation_count: 0, collection_progress_percent: '20.00', collection_progress_reason: null,
    payment_recording: { status: 'available' } },
  activity: { scope: 'semester_to_date', fees_assessed: { status: 'available', amount: '1500.00', count: 1, zero_fee_count: 0 },
    organizational_fees_collected: { status: 'available', amount: '300.00', count: 1 }, other_revenue: unavailable('FIN-05'),
    expenses: { status: 'available', amount: '780.00', count: 1 }, net_cash_inflow: unavailable('FIN-05'), ...activity },
  charts: { settlement: [{ status: 'Paid', count: 0 }, { status: 'Partial', count: 1 }, { status: 'Unpaid', count: 0 }],
    position: [], daily_collections: { status: 'available', days: [] } },
});

const reply = (status, body, headers = {}) => ({ ok: status >= 200 && status < 300, status, headers: new Headers(headers), json: async () => {
  if (body === undefined) throw new SyntaxError('not json');
  return body;
}, blob: async () => body });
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

test('FIN-04 is off by default; the client refuses before any request', async () => {
  assert.equal(config.FINANCE_EXPENSES_ENABLED, false);
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    for (const client of [off, payments]) {
      for (const call of [() => client.listExpenses(9), () => client.getExpense(31), () => client.recordExpense(input()),
        () => client.getEvidence(entry().evidence)]) {
        await assert.rejects(call, (error) => error instanceof ApiError && error.status === 503 && error.code === 'feature_disabled');
      }
    }
    assert.equal(calls.length, 0);
  });
});

test('the overview accepts available expenses only in a FIN-04 build, and never net inflow without revenue', async () => {
  await withFetch(() => reply(200, overview()), async () => {
    await assert.rejects(() => payments.getFinancialOverview(9), (error) => error.code === 'invalid_response');
    const data = await api.getFinancialOverview(9);
    assert.deepEqual(data.activity.expenses, { available: true, amount: '780.00', count: 1 });
    assert.deepEqual(data.activity.net_cash_inflow, { available: false, dependency: 'FIN-05' });
  });
  await withFetch(() => reply(200, overview({ net_cash_inflow: { status: 'available', amount: '-480.00' } })), async () => {
    await assert.rejects(() => api.getFinancialOverview(9), (error) => error.code === 'invalid_response');
  });
});

test('record expense: one CSRF-protected POST with the trimmed values and the confirmation key', async () => {
  await withFetch(() => reply(201, { replayed: false, entry: entry() }), async (calls) => {
    const result = await api.recordExpense(input({ evidence: 'data:application/pdf;base64,JVBERi0=' }));
    assert.equal(result.entry.reference, 'EX-20261208-0A1B2C3D');
    const post = calls.find((call) => call.method === 'POST');
    assert.equal(post.path, `${ROOT}expenses/`);
    assert.equal(post.headers['X-CSRFToken'], 'tok');
    assert.deepEqual(JSON.parse(post.body), { semester_id: 9, category: 'printing', description: 'Tarpaulin printing',
      amount: '780.00', expense_date: '2026-12-07', idempotency_key: KEY, evidence: 'data:application/pdf;base64,JVBERi0=' });
    assert.equal(calls.filter((call) => call.method === 'POST').length, 1);
  });
});

test('record expense: invalid input is refused locally; a malformed success is outcome-unknown', async () => {
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    for (const bad of [{ amount: '0' }, { amount: '1000000.01' }, { amount: '1,000' }, { amount: '2.505' }, { category: 'food' },
      { description: '   ' }, { description: 'x'.repeat(301) }, { expense_date: '2026-12-7' }, { idempotency_key: 'nope' },
      { semester_id: 0 }, { evidence: 7 }]) {
      await assert.rejects(() => api.recordExpense(input(bad)), (error) => error.code === 'invalid_response', JSON.stringify(bad));
    }
    assert.equal(calls.length, 0);
  });
  for (const body of [{ replayed: false }, { replayed: false, entry: entry({ semester_id: 10 }) },
    { replayed: false, entry: entry({ reference: 'FP-20261208-0A1B2C3D' }) }, undefined]) {
    await withFetch(() => reply(201, body), async () => {
      await assert.rejects(() => api.recordExpense(input()), (error) => error.outcomeUnknown === true);
    });
  }
  const refusal = (reason) => reply(400, { error: { code: 'invalid_request', message: 'x', reason, fields: {} } });
  await withFetch(() => refusal('evidence_active_content'), async () => {
    await assert.rejects(() => api.recordExpense(input()), (error) => {
      assert.match(api.financeErrorText(error), /scripts, attachments or automatic actions/);
      assert.equal(form.fieldOfReason(error.reasonCode), 'evidence');
      return true;
    });
  });
  await withFetch(() => reply(409, { error: { code: 'finance_conflict', message: 'x', reason: 'period_not_open' } }), async () => {
    await assert.rejects(() => api.recordExpense(input()), (error) => /has not started/.test(api.financeErrorText(error)));
  });
});

test('expense lists and details parse strictly', async () => {
  await withFetch(() => reply(200, page()), async (calls) => {
    const data = await api.listExpenses(9, { q: ' tarp ', category: 'printing', date_from: '2026-12-01', page: 1 });
    assert.equal(calls[0].path, `${ROOT}expenses/semester/9/?q=tarp&category=printing&date_from=2026-12-01`);
    assert.deepEqual([data.total, data.valid_count, data.total_amount, data.recording],
      [1, 1, '780.00', { available: true, reason: null, can_attach_evidence: true }]);
    assert.equal(data.results[0].category_label, 'Printing');
  });
  await withFetch(() => reply(200, page({ recording: { status: 'unavailable', reason: 'period_archived' } })), async () => {
    assert.deepEqual((await api.listExpenses(9)).recording, { available: false, reason: 'period_archived', can_attach_evidence: false });
  });
  for (const bad of [{ kind: 'revenue' }, { reference: 'EX-1' }, { currency: 'USD' }, { amount: '1.5' }, { category: 'food' },
    { validity: { status: 'reversed' } }, { evidence: { evidence_id: 4, file_type: 'pdf', content_type: 'image/png', byte_size: 2048 } },
    { evidence: { evidence_id: 4, file_type: 'pdf', content_type: 'application/pdf', byte_size: 3_000_000 } }, { description: '' }]) {
    await withFetch(() => reply(200, page({ results: [entry(bad)] })), async () => {
      await assert.rejects(() => api.listExpenses(9), (error) => error.code === 'invalid_response', JSON.stringify(bad));
    });
  }
  await withFetch(() => reply(200, entry({ entry_id: 32 })), async () => {
    await assert.rejects(() => api.getExpense(31), (error) => error.code === 'invalid_response');
  });
  await withFetch(() => reply(200, entry()), async (calls) => {
    assert.equal((await api.getExpense(31)).entry_id, 31);
    assert.equal(calls[0].path, `${ROOT}expenses/31/`);
  });
});

test('evidence files come only from the authorized endpoint and must match their recorded type and size', async () => {
  const summary = entry().evidence;
  const file = (type, size) => ({ type, size });
  await withFetch(() => reply(200, file('application/pdf', 2048)), async (calls) => {
    const blob = await api.getEvidence(summary);
    assert.equal(blob.size, 2048);
    assert.equal(calls[0].path, `${ROOT}evidence/4/`);
    assert.deepEqual([calls[0].init.credentials, calls[0].init.cache], ['same-origin', 'no-store']);
  });
  for (const body of [file('text/html', 2048), file('application/pdf', 10)]) {
    await withFetch(() => reply(200, body), async () => {
      await assert.rejects(() => api.getEvidence(summary), (error) => error.code === 'evidence_unavailable');
    });
  }
  await withFetch(() => reply(403, null), async () => {
    await assert.rejects(() => api.getEvidence(summary), (error) => error.code === 'evidence_unavailable' && error.status === 403);
  });
});

test('expense form checks match the server rules', () => {
  const values = { category: 'supplies', description: 'Bond paper', amount: '250.50', date: '2026-12-07' };
  assert.deepEqual(form.validateLedger(values, '2026-12-08'), {});
  assert.deepEqual(form.validateLedger(values, '2026-12-07'), {});
  const errors = form.validateLedger({ category: '', description: ' ', amount: '0', date: '2026-12-09' }, '2026-12-08');
  assert.deepEqual(Object.keys(errors).sort(), ['amount', 'category', 'date', 'description']);
  assert.match(errors.date, /cannot be in the future/);
  assert.match(form.validateLedger({ ...values, amount: '1000000.01' }, '2026-12-08').amount, /at most ₱1,000,000.00/);
  assert.deepEqual(form.validateLedger({ ...values, amount: '1000000.00' }, '2026-12-08'), {});
  assert.match(form.validateLedger({ ...values, amount: '1e3' }, '2026-12-08').amount, /two decimal places/);
  assert.equal(form.localToday(new Date(2026, 0, 5)), '2026-01-05');
  for (const [reason, field] of [['evidence_corrupt', 'evidence'], ['amount_too_large', 'amount'], ['expense_date_future', 'date'],
    ['description_required', 'description'], ['category_invalid', 'category'], ['state_changed', null]]) {
    assert.equal(form.fieldOfReason(reason), field, reason);
  }
  assert.equal(form.fileSizeText(2048), '2 KB');
  assert.equal(form.fileSizeText(2 * 1024 * 1024), '2.0 MB');
});

test('Transactions shows the Expenses tab only with the FIN-04 switch and the session hint', () => {
  const transactions = navigation.getDashboardItem('finance-transactions');
  assert.deepEqual(transactions.requiredAny, ['finance.payments.read']);  // default build: FIN-04 off
  const source = readFileSync(new URL('../src/features/dashboard/navigation.ts', import.meta.url), 'utf8');
  assert.match(source, /const LEDGERS_LIVE = FINANCE_EXPENSES_ENABLED \|\| FINANCE_REVENUE_ENABLED;/);
  assert.match(source, /requiredAny: \[FINANCE_READ_PERMISSION, \.\.\.\(LEDGERS_LIVE \? \[FINANCE_LEDGER_PERMISSION\] : \[\]\),/);
  assert.match(source, /\(FINANCE_EXPENSES_ENABLED && finance\?\.expenses === true\)/);
  const panel = readFileSync(new URL('../src/features/finance/TransactionsPanel.tsx', import.meta.url), 'utf8');
  assert.match(panel, /\{ id: 'expenses', label: 'Expenses', enabled: FINANCE_EXPENSES_ENABLED, hint: 'expenses' \}/);
  assert.match(panel, /TABS\.filter\(\(tab\) => tab\.enabled && hints\?\.\[tab\.hint\] === true\)/);
});
