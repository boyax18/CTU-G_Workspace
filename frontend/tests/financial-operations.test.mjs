// WF-07 FIN-01 overview/collection settings and FIN-02 enrolled students: client, parsers and navigation.
// Every request is mocked. The feature switches are off by default; a second, switched-on copy of the client
// is loaded through the module hooks (config rewritten for that copy only) to exercise the enabled paths.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const ENABLED_ENV = "({ VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED: '1', VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED: '1' })?.";
const hooks = registerHooks({
  resolve(specifier, context, nextResolve) {
    const resolved = nextResolve(specifier, context);
    if (context.parentURL?.endsWith('financialOperationsApi.ts?enabled') && specifier === './financialOperationsConfig.ts') {
      return { ...resolved, url: `${resolved.url}?enabled`, shortCircuit: true };
    }
    return resolved;
  },
  load(url, context, nextLoad) {
    const [path, query] = url.split('?');
    if (path.endsWith('.ts')) {
      let source = readFileSync(new URL(path), 'utf8');
      if (query === 'enabled' && path.endsWith('financialOperationsConfig.ts')) source = source.replaceAll('import.meta.env?.', ENABLED_ENV);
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
const api = await import('../src/features/finance/financialOperationsApi.ts?enabled');
const format = await import('../src/features/finance/financeFormat.ts');
const navigation = await import('../src/features/dashboard/navigation.ts');
const { ApiError } = await import('../src/api/client.ts');
hooks.deregister();

const ROOT = '/api/v1/finance/operations/';
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Active', school_year_id: 2,
  school_year_label: '2026–2027', start_date: '2026-08-10', end_date: '2026-12-18' };
const collection = (overrides = {}) => ({ state: 'open', can_collect: true, effective_start_date: '2026-08-10',
  semester_start_date: '2026-08-10', source: 'semester_start', adjusted_start_date: null, setting_version: null, editable: true,
  today: '2026-12-08', ...overrides });
const unavailable = (dependency) => ({ status: 'unavailable', amount: null, dependency });
const overview = (overrides = {}) => ({
  semester, viewer: { mode: 'treasurer' }, filters: { date_from: null, date_to: null }, collection: { ...collection(), can_edit: true },
  position: { scope: 'semester_current', total_obligations: '4500.00', collected: '0.00', outstanding: '4500.00',
    collected_source: 'settlement_projection', obligation_count: 4, paid_count: 1, partial_count: 0, unpaid_count: 3, zero_fee_count: 1,
    participation_count: 5, missing_obligation_count: 1, collection_progress_percent: '0.00', collection_progress_reason: null,
    payment_recording: { status: 'unavailable', dependency: 'FIN-03' } },
  activity: { scope: 'semester_to_date', fees_assessed: { status: 'available', amount: '4500.00', count: 4, zero_fee_count: 1 },
    organizational_fees_collected: unavailable('FIN-03'), other_revenue: unavailable('FIN-05'), expenses: unavailable('FIN-04'),
    net_cash_inflow: unavailable('FIN-03/FIN-04/FIN-05'), reversals: { status: 'not_applicable', dependency: 'FIN-06' } },
  charts: { settlement: [{ status: 'Paid', count: 1 }, { status: 'Partial', count: 0 }, { status: 'Unpaid', count: 3 }],
    position: [{ key: 'collected', amount: '0.00' }, { key: 'outstanding', amount: '4500.00' }],
    daily_collections: { status: 'unavailable', dependency: 'FIN-03' } },
  ...overrides,
});
const ACTIONS = { payment_history: { status: 'available' }, record_payment: { status: 'unavailable', dependency: 'FIN-03' } };
const student = { account_id: 41, ctug_id: '2026001', full_name: 'Maria Dela Cruz' };
const section = { section_id: 7, name: 'BSIT 1-A', short_name: '1-A' };
const row = (overrides = {}) => ({ participation_id: 31, student, course_code: 'BSIT', year_level: 1, section, obligation_id: 51,
  fee: '1500.00', paid: '0.00', balance: '1500.00', status: 'Unpaid', zero_fee: false, ...overrides });
const missing = { obligation_id: null, fee: null, paid: null, balance: null, status: 'missing_obligation', zero_fee: false };
const studentsPage = (overrides = {}) => ({ semester, viewer: { mode: 'treasurer' }, page: 1, page_size: 25, total: 2,
  results: [row(), row({ participation_id: 32, student: { ...student, account_id: 42, ctug_id: '2026002', full_name: null }, ...missing })],
  sections: [section], collection: collection(), actions: ACTIONS, ...overrides });
const detail = (overrides = {}) => ({ obligation_id: 51, semester, student, course_code: 'BSIT', year_level: 1, section,
  fee_revision_number: 2, currency: 'PHP', assessed_at: '2026-08-12T01:00:00+00:00', ...row(), settled_at: null,
  settled_without_payment: false, payment_history: { status: 'unavailable', dependency: 'FIN-03' }, collection: collection(),
  actions: ACTIONS, ...overrides });

const reply = (status, body) => ({ ok: status >= 200 && status < 300, status, headers: new Headers(), json: async () => {
  if (body === undefined) throw new SyntaxError('not json');
  return body;
} });
async function withFetch(handler, run) {
  const calls = [];
  const before = globalThis.fetch;
  globalThis.fetch = async (path, init = {}) => {
    calls.push({ path, method: init.method ?? 'GET', body: init.body, headers: init.headers ?? {} });
    if (path === '/api/v1/auth/csrf/') return reply(200, { csrfToken: 'tok' });
    return handler(path, init);
  };
  try { return await run(calls); } finally { globalThis.fetch = before; }
}
const failure = (status, error) => reply(status, { error });

test('both switches are off by default and the client refuses before any request', async () => {
  assert.equal(config.FINANCIAL_OVERVIEW_ENABLED, false);
  assert.equal(config.FINANCE_ENROLLED_STUDENTS_ENABLED, false);
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    for (const call of [() => off.listFinancePeriods(), () => off.getFinancialOverview(9), () => off.updateCollectionStart(9, null, null),
      () => off.listEnrolledStudents(9), () => off.getObligationDetail(51)]) {
      await assert.rejects(call, (error) => error instanceof ApiError && error.status === 503 && error.code === 'feature_disabled');
    }
    assert.equal(calls.length, 0);
  });
});

test('three-level navigation: Financial management holds Overview, Enrolled students and Transactions', () => {
  const overviewItem = navigation.getDashboardItem('finance-overview');
  const students = navigation.getDashboardItem('enrolled-students');
  const transactions = navigation.getDashboardItem('finance-transactions');
  assert.deepEqual([overviewItem.label, overviewItem.group, overviewItem.integration], ['Overview', 'financial-management', 'planned']);
  assert.deepEqual(overviewItem.requiredAny, ['finance.payments.read', 'finance.monitoring.overview.read']);
  assert.deepEqual([students.label, students.group, students.requiredAny], ['Enrolled students', 'financial-management', ['finance.payments.read']]);
  assert.deepEqual([transactions.label, transactions.integration], ['Transactions', 'planned']);
  for (const retired of ['payments', 'fee-obligations', 'student-fee-records', 'receipts', 'expenses']) {
    assert.ok(!navigation.DASHBOARD_NAV_ITEMS.some((item) => item.id === retired), retired);
    assert.equal(navigation.getDashboardView(`?view=${retired}`), 'overview', retired);
  }
  // Admin's finance.summary.read alone neither shows nor opens a Treasurer item (the School Admin sets fees only).
  assert.equal(navigation.canOpenDashboardView('enrolled-students', ['finance.summary.read'], false, { overview: true,
    collection_settings: true, enrolled_students: true }), false);
  const adminItems = navigation.getVisibleDashboardItems(['finance.summary.read'], false).map((item) => item.id);
  assert.ok(!adminItems.includes('finance-overview') && !adminItems.includes('enrolled-students'));
  const advisor = navigation.getVisibleDashboardItems(['finance.monitoring.overview.read'], false).map((item) => item.id);
  assert.ok(advisor.includes('finance-overview') && !advisor.includes('enrolled-students'));
});

test('live finance items follow the session hints for the selected role context', () => {
  const source = readFileSync(new URL('../src/features/dashboard/navigation.ts', import.meta.url), 'utf8');
  assert.match(source, /if \(item\.id === 'finance-overview' && FINANCIAL_OVERVIEW_ENABLED\) return finance\?\.overview === true;/);
  assert.match(source, /if \(item\.id === 'enrolled-students' && FINANCE_ENROLLED_STUDENTS_ENABLED\) return finance\?\.enrolled_students === true;/);
  // Live, the Overview also accepts finance.summary.read (Django's Treasurer requirement) and so follows the hint alone.
  assert.match(source, /requiredAny: \[FINANCE_READ_PERMISSION, FINANCE_MONITOR_PERMISSION, \.\.\.\(FINANCIAL_OVERVIEW_ENABLED \? \[FINANCE_SUMMARY_PERMISSION\] : \[\]\)\]/);
  const page = readFileSync(new URL('../src/features/dashboard/SessionDashboardPage.tsx', import.meta.url), 'utf8');
  assert.match(page, /if \(view === 'finance-overview' && FINANCIAL_OVERVIEW_ENABLED\) return <FinancialOverviewPanel \/>;/);
  assert.match(page, /if \(view === 'enrolled-students' && FINANCE_ENROLLED_STUDENTS_ENABLED\) return <EnrolledStudentsPanel \/>;/);
});

test('formatPeso groups exact decimal strings without floating point', () => {
  assert.equal(format.formatPeso('0.00'), '₱0.00');
  assert.equal(format.formatPeso('4500.00'), '₱4,500.00');
  assert.equal(format.formatPeso('1234567.05'), '₱1,234,567.05');
  assert.equal(format.formatPeso('9999999.99'), '₱9,999,999.99');
  assert.equal(format.formatPeso(null), '—');
  for (const dependency of ['FIN-03', 'FIN-04', 'FIN-05', 'FIN-03/FIN-04/FIN-05']) assert.ok(format.DEPENDENCY_TEXT[dependency], dependency);
  assert.equal(format.accountName({ account_id: 1, ctug_id: '2026002', full_name: null }), '2026002');
  assert.match(format.collectionSummary(collection({ state: 'open_closed_period' })), /closed\. Outstanding fees remain collectible/);
  assert.match(format.collectionSummary(collection({ state: 'archived', can_collect: false })), /archived\. .*protected/);
  assert.match(format.collectionSummary(collection({ state: 'scheduled', can_collect: false, source: 'treasurer_adjusted',
    adjusted_start_date: '2026-12-20', effective_start_date: '2026-12-20' })), /^Collection opens on .*\(adjusted start date\)\.$/);
});

test('overview: separate position and activity; unavailable sources never become zero', async () => {
  await withFetch(() => reply(200, overview()), async (calls) => {
    const data = await api.getFinancialOverview(9, { date_from: '2026-08-01', date_to: '2026-08-31' });
    assert.equal(calls[0].path, `${ROOT}overview/9/?date_from=2026-08-01&date_to=2026-08-31`);
    assert.equal(data.mode, 'treasurer');
    assert.equal(data.collection.can_edit, true);
    assert.deepEqual([data.position.total_obligations, data.position.collected, data.position.collection_progress_percent],
      ['4500.00', '0.00', '0.00']);
    assert.deepEqual(data.position.payment_recording, { available: false, dependency: 'FIN-03' });
    assert.equal(data.position.missing_obligation_count, 1);
    assert.deepEqual(data.activity.fees_assessed, { available: true, amount: '4500.00', count: 4 });
    for (const key of ['organizational_fees_collected', 'other_revenue', 'expenses', 'net_cash_inflow']) {
      assert.equal(data.activity[key].available, false, key);
      assert.equal('amount' in data.activity[key], false, key);
    }
    assert.deepEqual(data.settlement.map((entry) => entry.count), [1, 0, 3]);
  });
  await withFetch(() => reply(200, overview()), async (calls) => {
    await api.getFinancialOverview(9);
    assert.equal(calls[0].path, `${ROOT}overview/9/`);
  });
});

test('overview parser rejects zero shown for an unavailable source, wrong semester and loose numbers', async () => {
  const bad = [
    overview({ activity: { ...overview().activity, expenses: { status: 'unavailable', amount: '0.00', dependency: 'FIN-04' } } }),
    overview({ semester: { ...semester, semester_id: 10 } }),
    overview({ position: { ...overview().position, collected: 0 } }),
    overview({ position: { ...overview().position, collected: '1e3' } }),
    overview({ position: { ...overview().position, collection_progress_percent: '12.5' } }),
    overview({ position: { ...overview().position, payment_recording: undefined } }),
    overview({ viewer: { mode: 'admin' } }),
    overview({ collection: { ...collection(), state: 'open', can_collect: false } }),
    overview({ collection: { ...collection(), source: 'treasurer_adjusted', adjusted_start_date: null } }),
  ];
  for (const body of bad) {
    await withFetch(() => reply(200, body), async () => {
      await assert.rejects(api.getFinancialOverview(9), (error) => error instanceof ApiError && error.code === 'invalid_response');
    });
  }
  const zeroDenominator = overview({ position: { ...overview().position, total_obligations: '0.00', outstanding: '0.00',
    collection_progress_percent: null, collection_progress_reason: 'no_assessed_amount' } });
  await withFetch(() => reply(200, zeroDenominator), async () => {
    assert.equal((await api.getFinancialOverview(9)).position.collection_progress_percent, null);
  });
});

test('collection settings: one POST with CSRF and the expected version; unconfirmed results are outcome-unknown', async () => {
  const saved = { semester, collection: { ...collection({ source: 'treasurer_adjusted', adjusted_start_date: '2026-08-03',
    effective_start_date: '2026-08-03', setting_version: 1 }), can_edit: true } };
  await withFetch(() => reply(200, saved), async (calls) => {
    const result = await api.updateCollectionStart(9, '2026-08-03', null);
    const posts = calls.filter((call) => call.method === 'POST');
    assert.equal(posts.length, 1);
    assert.equal(posts[0].path, `${ROOT}collection-settings/9/`);
    assert.equal(posts[0].headers['X-CSRFToken'], 'tok');
    assert.deepEqual(JSON.parse(posts[0].body), { collection_start_date: '2026-08-03', expected_version: null });
    assert.equal(result.collection.setting_version, 1);
  });
  await withFetch(() => reply(200, { semester, collection: { state: 'open' } }), async (calls) => {
    await assert.rejects(api.updateCollectionStart(9, null, 1), (error) => error.outcomeUnknown === true);
    assert.equal(calls.filter((call) => call.method === 'POST').length, 1);  // never retried automatically
  });
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    await assert.rejects(api.updateCollectionStart(9, '03/08/2026', null), (error) => error.code === 'invalid_response');
    await assert.rejects(api.updateCollectionStart(9, null, 0), (error) => error.code === 'invalid_response');
    assert.equal(calls.length, 0);
  });
});

test('enrolled students: server-side search, filters and pages; missing obligations stay distinct from zero fees', async () => {
  await withFetch(() => reply(200, studentsPage({ page: 2, total: 30 })), async (calls) => {
    const page = await api.listEnrolledStudents(9, { q: ' dela cruz ', section_id: 7, status: 'missing', page: 2 });
    assert.equal(calls[0].path, `${ROOT}students/9/?q=dela+cruz&section_id=7&status=missing&page=2`);
    assert.equal(page.results.length, 2);
    assert.deepEqual([page.results[1].status, page.results[1].fee, page.results[1].obligation_id], ['missing_obligation', null, null]);
    assert.equal(page.results[1].student.full_name, null);
    assert.deepEqual(page.actions, { payment_history: true, record_payment: { available: false, dependency: 'FIN-03', reason: null, can_sign: false } });
    assert.equal(page.collection.can_edit, false);
  });
  await withFetch(() => reply(200, studentsPage({ results: [row({ fee: '0.00', paid: '0.00', balance: '0.00', status: 'Paid', zero_fee: true })] })),
    async () => {
      const [zero] = (await api.listEnrolledStudents(9)).results;
      assert.deepEqual([zero.status, zero.zero_fee, zero.paid], ['Paid', true, '0.00']);
    });
  const bad = [
    studentsPage({ page: 3 }),
    studentsPage({ page_size: 500 }),
    studentsPage({ results: [row({ ...missing, fee: '0.00' })] }),
    studentsPage({ results: [row({ status: 'Settled' })] }),
    studentsPage({ results: [row({ balance: -1 })] }),
    studentsPage({ actions: { payment_history: { status: 'available' }, record_payment: { status: 'unavailable' } } }),
  ];
  for (const body of bad) {
    await withFetch(() => reply(200, body), async () => {
      await assert.rejects(api.listEnrolledStudents(9), (error) => error.code === 'invalid_response');
    });
  }
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    await assert.rejects(api.listEnrolledStudents(9, { page: 2001 }), (error) => error.code === 'invalid_response');
    await assert.rejects(api.listEnrolledStudents(9, { section_id: -1 }), (error) => error.code === 'invalid_response');
    assert.equal(calls.length, 0);
  });
});

test('payment history: settled-without-payment zero fees and an unavailable ledger, never an empty one', async () => {
  const zero = detail({ fee: '0.00', paid: '0.00', balance: '0.00', status: 'Paid', zero_fee: true,
    settled_at: '2026-08-12T01:00:00+00:00', settled_without_payment: true });
  await withFetch(() => reply(200, zero), async (calls) => {
    const data = await api.getObligationDetail(51);
    assert.equal(calls[0].path, `${ROOT}obligations/51/`);
    assert.deepEqual([data.settled_without_payment, data.payment_history.available, data.payment_history.dependency], [true, false, 'FIN-03']);
  });
  for (const body of [detail({ obligation_id: 52 }), detail({ payment_history: { status: 'available', results: [] } }),
    detail({ currency: 'USD' }), detail(missing)]) {
    await withFetch(() => reply(200, body), async () => {
      await assert.rejects(api.getObligationDetail(51), (error) => error.code === 'invalid_response');
    });
  }
});

test('errors map to fixed, actionable text', async () => {
  const write = () => api.updateCollectionStart(9, '2026-08-03', null);
  const read = () => api.getFinancialOverview(9);
  const cases = [
    [write, failure(409, { code: 'finance_conflict', reason: 'stale_version' }), /Another Treasurer changed/],
    [write, failure(409, { code: 'finance_conflict', reason: 'period_archived' }), /Archived semesters are protected/],
    [write, failure(400, { code: 'invalid_request', fields: { collection_start_date: ['x'] } }), /^Enter a valid collection start date/],
    [write, failure(503, { code: 'finance_unavailable' }), /could not be confirmed/],
    [read, failure(403, { code: 'access_denied', reason: 'treasurer_context_required' }), /Switch to your Treasurer role/],
    [read, failure(403, { code: 'access_denied', reason: 'advisor_context_required' }), /Switch to your SSG Advisor role/],
    [read, failure(404, { code: 'not_found' }), /record is unavailable/],
    [read, failure(503, { code: 'finance_unavailable' }), /Financial management is unavailable/],
    [read, failure(429, { code: 'throttled' }), /Too many requests/],
  ];
  for (const [call, response, expected] of cases) {
    await withFetch(() => response, async () => {
      const error = await call().catch((caught) => caught);
      assert.ok(error instanceof ApiError);
      assert.match(api.financeErrorText(error, 'Enter a valid collection start date within this school year and semester.'), expected);
    });
  }
  assert.match(api.financeErrorText(new Error('boom')), /Check your connection/);
});
