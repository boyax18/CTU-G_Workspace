// WF-07 FIN-05 other revenue: client, strict parsers, form checks, the overview guards and navigation.
// Every request is mocked. FIN-05 is off by default; switched-on copies of the client are loaded through module hooks
// (config rewritten for that copy only): "expenses" enables FIN-01 to FIN-04, "revenue" also enables FIN-05, and
// "revenueOnly" enables only FIN-01 and FIN-05.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const ON = "VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED: '1', VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED: '1', "
  + "VITE_WORKSPACE_FINANCE_PAYMENTS_ENABLED: '1', VITE_WORKSPACE_FINANCE_EXPENSES_ENABLED: '1'";
const FLAGS = {
  expenses: `({ ${ON} })?.`,
  revenue: `({ ${ON}, VITE_WORKSPACE_FINANCE_REVENUE_ENABLED: '1' })?.`,
  revenueOnly: "({ VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED: '1', VITE_WORKSPACE_FINANCE_REVENUE_ENABLED: '1' })?.",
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
const expenses = await import('../src/features/finance/financialOperationsApi.ts?expenses');
const api = await import('../src/features/finance/financialOperationsApi.ts?revenue');
const only = await import('../src/features/finance/financialOperationsApi.ts?revenueOnly');
const form = await import('../src/features/finance/ledgerForm.ts?revenue');
const { ApiError } = await import('../src/api/client.ts');
hooks.deregister();

const ROOT = '/api/v1/finance/operations/';
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Active', school_year_id: 2,
  school_year_label: '2026–2027', start_date: '2026-08-10', end_date: '2026-12-18' };
const treasurer = { account_id: 5, ctug_id: '2026900', full_name: 'Juan Santos' };
const KEY = '0f8fad5b-d9cb-469f-a165-70867728950e';
const entry = (overrides = {}) => ({ kind: 'revenue', entry_id: 41, reference: 'RV-20261208-0A1B2C3D', semester_id: 9,
  currency: 'PHP', amount: '2000.00', date: '2026-12-07', recorded_at: '2026-12-08T02:00:00+00:00', recorded_by: treasurer,
  acting_role: { role_id: 3, role_name: 'Treasurer' }, source: 'Donation', description: 'Faculty club donation',
  evidence: { evidence_id: 6, file_type: 'jpeg', content_type: 'image/jpeg', byte_size: 4096 },
  validity: { status: 'valid' }, ...overrides });
const page = (overrides = {}) => ({ semester, viewer: { mode: 'treasurer' }, filters: { date_from: null, date_to: null }, page: 1,
  page_size: 25, total: 1, valid_count: 1, total_amount: '2000.00', results: [entry()],
  recording: { status: 'available', can_attach_evidence: true }, ...overrides });
const input = (overrides = {}) => ({ semester_id: 9, source: ' Donation ', description: '  Faculty club donation ', amount: '2000',
  revenue_date: '2026-12-07', idempotency_key: KEY, evidence: null, ...overrides });
const unavailable = (dependency) => ({ status: 'unavailable', amount: null, dependency });
const collection = { state: 'open', can_collect: true, effective_start_date: '2026-08-10', semester_start_date: '2026-08-10',
  source: 'semester_start', adjusted_start_date: null, setting_version: null, editable: true, today: '2026-12-08', can_edit: true };
const net = { status: 'available', amount: '1520.00', basis: 'collections_plus_revenue_minus_expenses',
  excludes: ['opening_balance'], is_cash_on_hand: false };
const overview = (activity = {}, position = {}) => ({
  semester, viewer: { mode: 'treasurer' }, filters: { date_from: null, date_to: null }, collection,
  position: { scope: 'semester_current', total_obligations: '1500.00', collected: '300.00', outstanding: '1200.00',
    collected_source: 'settlement_projection', obligation_count: 1, paid_count: 0, partial_count: 1, unpaid_count: 0, zero_fee_count: 0,
    participation_count: 1, missing_obligation_count: 0, collection_progress_percent: '20.00', collection_progress_reason: null,
    payment_recording: { status: 'available' }, ...position },
  activity: { scope: 'semester_to_date', fees_assessed: { status: 'available', amount: '1500.00', count: 1, zero_fee_count: 0 },
    organizational_fees_collected: { status: 'available', amount: '300.00', count: 1 },
    other_revenue: { status: 'available', amount: '2000.00', count: 1 },
    expenses: { status: 'available', amount: '780.00', count: 1 }, net_cash_inflow: net, ...activity },
  charts: { settlement: [{ status: 'Paid', count: 0 }, { status: 'Partial', count: 1 }, { status: 'Unpaid', count: 0 }],
    position: [], daily_collections: { status: 'available', days: [] } },
});

const reply = (status, body) => ({ ok: status >= 200 && status < 300, status, headers: new Headers(), json: async () => {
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

test('FIN-05 is off by default; the client refuses before any request', async () => {
  assert.equal(config.FINANCE_REVENUE_ENABLED, false);
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    for (const client of [off, expenses]) {
      for (const call of [() => client.listRevenue(9), () => client.getRevenue(41), () => client.recordRevenue(input())]) {
        await assert.rejects(call, (error) => error instanceof ApiError && error.status === 503 && error.code === 'feature_disabled');
      }
    }
    await assert.rejects(() => off.getEvidence(entry().evidence), (error) => error.code === 'feature_disabled');
    assert.equal(calls.length, 0);
  });
});

test('the overview accepts other revenue only in a FIN-05 build and net inflow only with every source', async () => {
  await withFetch(() => reply(200, overview()), async () => {
    // A FIN-04 build cannot show revenue or net inflow, so an "available" value is a malformed response there.
    await assert.rejects(() => expenses.getFinancialOverview(9), (error) => error.code === 'invalid_response');
    const data = await api.getFinancialOverview(9);
    assert.deepEqual(data.activity.other_revenue, { available: true, amount: '2000.00', count: 1 });
    assert.equal(data.activity.net_cash_inflow.amount, '1520.00');
    // Fee position is unchanged by revenue: collected is still the fee settlement figure.
    assert.deepEqual([data.position.collected, data.position.outstanding], ['300.00', '1200.00']);
  });
  const revenueOnly = overview({ organizational_fees_collected: unavailable('FIN-03'), expenses: unavailable('FIN-04'),
    net_cash_inflow: unavailable('FIN-03/FIN-04') }, { payment_recording: { status: 'unavailable', dependency: 'FIN-03' } });
  await withFetch(() => reply(200, { ...revenueOnly, charts: { ...revenueOnly.charts, daily_collections: { status: 'unavailable', dependency: 'FIN-03' } } }), async () => {
    const data = await only.getFinancialOverview(9);
    assert.equal(data.activity.other_revenue.amount, '2000.00');
    assert.deepEqual(data.activity.net_cash_inflow, { available: false, dependency: 'FIN-03/FIN-04' });
  });
  await withFetch(() => reply(200, { ...revenueOnly, activity: { ...revenueOnly.activity, net_cash_inflow: net },
    charts: { ...revenueOnly.charts, daily_collections: { status: 'unavailable', dependency: 'FIN-03' } } }), async () => {
    await assert.rejects(() => only.getFinancialOverview(9), (error) => error.code === 'invalid_response');
  });
});

test('record revenue: one CSRF-protected POST with the trimmed values and the confirmation key', async () => {
  await withFetch(() => reply(201, { replayed: false, entry: entry() }), async (calls) => {
    const result = await api.recordRevenue(input({ evidence: 'data:image/jpeg;base64,/9j/' }));
    assert.deepEqual([result.entry.reference, result.entry.source, result.entry.category], ['RV-20261208-0A1B2C3D', 'Donation', null]);
    const posts = calls.filter((call) => call.method === 'POST');
    assert.equal(posts.length, 1);
    assert.equal(posts[0].path, `${ROOT}revenue/`);
    assert.equal(posts[0].headers['X-CSRFToken'], 'tok');
    assert.deepEqual(JSON.parse(posts[0].body), { semester_id: 9, source: 'Donation', description: 'Faculty club donation',
      amount: '2000', revenue_date: '2026-12-07', idempotency_key: KEY, evidence: 'data:image/jpeg;base64,/9j/' });
  });
});

test('record revenue: invalid input is refused locally; a malformed success is outcome-unknown', async () => {
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    for (const bad of [{ amount: '0' }, { amount: '1000000.01' }, { amount: '-5' }, { source: '  ' }, { source: 'x'.repeat(121) },
      { description: '' }, { description: 'x'.repeat(301) }, { revenue_date: '07/12/2026' }, { idempotency_key: 'nope' },
      { semester_id: 0 }, { evidence: 7 }]) {
      await assert.rejects(() => api.recordRevenue(input(bad)), (error) => error.code === 'invalid_response', JSON.stringify(bad));
    }
    assert.equal(calls.length, 0);
  });
  // An expense, a fee payment reference or a revenue entry with a category is never accepted as a revenue entry.
  for (const body of [{ replayed: false }, { replayed: false, entry: entry({ kind: 'expense' }) },
    { replayed: false, entry: entry({ reference: 'FP-20261208-0A1B2C3D' }) },
    { replayed: false, entry: entry({ category: 'other', category_label: 'Other' }) }, undefined]) {
    await withFetch(() => reply(201, body), async () => {
      await assert.rejects(() => api.recordRevenue(input()), (error) => error.outcomeUnknown === true);
    });
  }
  const refusal = (reason) => reply(400, { error: { code: 'invalid_request', message: 'x', reason, fields: {} } });
  for (const [reason, text, field] of [['source_required', /Enter the source/, 'source'],
    ['revenue_date_future', /date received cannot be in the future/, 'date']]) {
    await withFetch(() => refusal(reason), async () => {
      await assert.rejects(() => api.recordRevenue(input()), (error) => {
        assert.match(api.financeErrorText(error), text);
        assert.equal(form.fieldOfReason(error.reasonCode, 'revenue'), field);
        return true;
      });
    });
  }
});

test('revenue lists and details parse strictly and never send a category', async () => {
  await withFetch(() => reply(200, page()), async (calls) => {
    const data = await api.listRevenue(9, { q: ' donation ', date_to: '2026-12-08', page: 1, category: 'other' });
    assert.equal(calls[0].path, `${ROOT}revenue/semester/9/?q=donation&date_to=2026-12-08`);
    assert.deepEqual([data.total, data.total_amount, data.results[0].source], [1, '2000.00', 'Donation']);
  });
  for (const bad of [{ kind: 'expense' }, { reference: 'EX-20261208-0A1B2C3D' }, { source: '' }, { source: 'x'.repeat(121) },
    { source: undefined }, { category: 'other' }, { amount: '-1.00' }, { validity: { status: 'reversed' } }]) {
    await withFetch(() => reply(200, page({ results: [entry(bad)] })), async () => {
      await assert.rejects(() => api.listRevenue(9), (error) => error.code === 'invalid_response', JSON.stringify(bad));
    });
  }
  await withFetch(() => reply(200, entry()), async (calls) => {
    assert.equal((await api.getRevenue(41)).description, 'Faculty club donation');
    assert.equal(calls[0].path, `${ROOT}revenue/41/`);
  });
  // Evidence is readable in a build with only the revenue ledger on.
  await withFetch(() => reply(200, { type: 'image/jpeg', size: 4096 }), async (calls) => {
    assert.equal((await only.getEvidence(entry().evidence)).size, 4096);
    assert.equal(calls[0].path, `${ROOT}evidence/6/`);
  });
});

test('revenue form checks match the server rules', () => {
  const values = { category: '', source: 'Fundraising', description: 'Bake sale', amount: '1250.75', date: '2026-12-07' };
  assert.deepEqual(form.validateLedger(values, '2026-12-08', 'revenue'), {});
  const errors = form.validateLedger({ ...values, source: '  ', date: '2026-12-09' }, '2026-12-08', 'revenue');
  assert.deepEqual(Object.keys(errors).sort(), ['date', 'source']);
  assert.match(errors.date, /date received cannot be in the future/);
  assert.match(form.validateLedger({ ...values, source: 'x'.repeat(121) }, '2026-12-08', 'revenue').source, /at most 120/);
  // Expenses still need a category and ignore the source.
  assert.deepEqual(Object.keys(form.validateLedger({ ...values, source: '' }, '2026-12-08')), ['category']);
  for (const [reason, field] of [['revenue_date_outside_period', 'date'], ['expense_date_future', null], ['source_invalid', 'source'],
    ['amount_too_large', 'amount'], ['evidence_corrupt', 'evidence']]) {
    assert.equal(form.fieldOfReason(reason, 'revenue'), field, reason);
  }
});

test('Transactions shows the Revenue tab only with the FIN-05 switch and the session hint', () => {
  const source = readFileSync(new URL('../src/features/dashboard/navigation.ts', import.meta.url), 'utf8');
  assert.match(source, /\(FINANCE_REVENUE_ENABLED && finance\?\.revenue === true\)/);
  const panel = readFileSync(new URL('../src/features/finance/TransactionsPanel.tsx', import.meta.url), 'utf8');
  assert.match(panel, /\{ id: 'revenue', label: 'Revenue', enabled: FINANCE_REVENUE_ENABLED, hint: 'revenue' \}/);
  assert.match(panel, /<LedgerPanel key=\{`revenue-\$\{semester\.semester_id\}`\} kind="revenue" period=\{semester\} \/>/);
  const dialog = readFileSync(new URL('../src/features/finance/RecordLedgerDialog.tsx', import.meta.url), 'utf8');
  assert.match(dialog, /other revenue never changes any student’s fee balance/);
});
