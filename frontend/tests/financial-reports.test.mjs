// WF-07 FIN-08 financial reports: the strict report parsers against REAL report responses, the SSG Advisor redaction
// guard, per-report filters, the default-off switch, the navigation gate, exact peso text, pagination that never omits
// or repeats a record, and the bounded PDF writer.
//
// tests/fixtures/financial-reports.json holds the HTTP bodies served by Django for the synthetic ledger of
// backend/apps/finance/test_reports.py (synthetic accounts only). Regenerate it after a response change:
//   CTUG_REPORT_CONTRACT_OUT=<path> python manage.py test
//     apps.finance.test_reports.ReportsHTTPTests.test_http_bodies_for_the_frontend_contract_fixture
//     --settings=config.test_settings --noinput
// Every request here is mocked. FIN-08 is off by default; a switched-on copy of the client is loaded through module
// hooks that rewrite the build switches of that copy only.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const ON = "({ VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED: '1', VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED: '1', "
  + "VITE_WORKSPACE_FINANCE_PAYMENTS_ENABLED: '1', VITE_WORKSPACE_FINANCE_EXPENSES_ENABLED: '1', "
  + "VITE_WORKSPACE_FINANCE_REVENUE_ENABLED: '1', VITE_WORKSPACE_FINANCE_CORRECTIONS_ENABLED: '1', "
  + "VITE_WORKSPACE_FINANCE_REPORTS_ENABLED: '1' })?.";
const PROPAGATE = new Set(['./financialOperationsConfig.ts', './financialOperationsApi.ts', './financialReportsApi.ts',
  '../finance/financialOperationsConfig.ts']);
const hooks = registerHooks({
  resolve(specifier, context, nextResolve) {
    const resolved = nextResolve(specifier, context);
    const query = context.parentURL?.split('?')[1];
    if (query === 'on' && PROPAGATE.has(specifier)) return { ...resolved, url: `${resolved.url}?on`, shortCircuit: true };
    return resolved;
  },
  load(url, context, nextLoad) {
    const [path, query] = url.split('?');
    if (path.endsWith('.ts')) {
      let source = readFileSync(new URL(path), 'utf8');
      if (query === 'on' && path.endsWith('financialOperationsConfig.ts')) source = source.replaceAll('import.meta.env?.', ON);
      const { outputText } = ts.transpileModule(source, {
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ESNext },
      });
      return { format: 'module', source: outputText, shortCircuit: true };
    }
    return nextLoad(url, context);
  },
});
const off = await import('../src/features/finance/financialReportsApi.ts');
const api = await import('../src/features/finance/financialReportsApi.ts?on');
const navOff = await import('../src/features/dashboard/navigation.ts');
const nav = await import('../src/features/dashboard/navigation.ts?on');
const config = await import('../src/features/finance/financialOperationsConfig.ts');
const pages = await import('../src/features/finance/reportPages.ts');
const text = await import('../src/features/finance/reportText.ts');
const pdf = await import('../src/features/clearance/clearancePdf.ts');
const { ApiError } = await import('../src/api/client.ts');
hooks.deregister();

const FIXTURE = JSON.parse(readFileSync(new URL('./fixtures/financial-reports.json', import.meta.url), 'utf8'));
const body = (key) => structuredClone(FIXTURE[key]);
const typeOf = (key) => FIXTURE[key].report.type;
const REPORT_KEYS = Object.keys(FIXTURE).filter((key) => key.includes(':'));
const invalidResponse = (error) => error instanceof ApiError && error.code === 'invalid_response';

const reply = (status, data) => ({ ok: status >= 200 && status < 300, status, headers: new Headers(), json: async () => data });
async function withFetch(handler, run) {
  const calls = [];
  const before = globalThis.fetch;
  globalThis.fetch = async (path, init = {}) => {
    calls.push({ path, method: init.method ?? 'GET' });
    return handler(path, init);
  };
  try {
    await run(calls);
  } finally {
    globalThis.fetch = before;
  }
  return calls;
}

test('FIN-08 is off by default and needs every ledger switch: no request is sent while off', async () => {
  assert.equal(config.FINANCE_REPORTS_ENABLED, false);
  assert.equal(config.REPORTS_GENERATE_PERMISSION, 'reports.financial.generate');
  assert.equal(config.REPORTS_MONITOR_PERMISSION, 'reports.monitoring.financial.read');
  const source = readFileSync(new URL('../src/features/finance/financialOperationsConfig.ts', import.meta.url), 'utf8');
  assert.match(source, /FINANCE_REPORTS_ENABLED = FINANCE_PAYMENTS_ENABLED && FINANCE_EXPENSES_ENABLED && FINANCE_REVENUE_ENABLED\s+&& FINANCE_CORRECTIONS_ENABLED && import\.meta\.env\?\.VITE_WORKSPACE_FINANCE_REPORTS_ENABLED === '1'/);
  const calls = await withFetch(() => { throw new Error('no request expected'); }, async () => {
    await assert.rejects(() => off.generateReport('summary', { semester_id: 9 }), (error) => error.code === 'feature_disabled');
    await assert.rejects(() => off.getReportOptions(), (error) => error.code === 'feature_disabled');
    await assert.rejects(() => off.searchReportStudents('Santos'), (error) => error.code === 'feature_disabled');
  });
  assert.equal(calls.length, 0);
});

test('every real report body parses for its own type and mode, with exact totals and every record', () => {
  for (const key of REPORT_KEYS) {
    const report = api.parseReport(body(key), typeOf(key));
    const advisor = key.startsWith('advisor:');
    assert.equal(report.redacted, advisor, key);
    assert.equal(report.mode, advisor ? 'monitor' : 'treasurer', key);
    assert.equal(report.generated.role, advisor ? 'SSG Advisor' : 'Treasurer', key);
    assert.match(report.fingerprint, /^[0-9a-f]{64}$/);
    if (Array.isArray(FIXTURE[key].records)) assert.equal(report.records.length, FIXTURE[key].records.length, key);
  }
  const summary = api.parseReport(body('treasurer:summary'), 'summary');
  assert.deepEqual([summary.activity.collections.net, summary.activity.other_revenue.net, summary.activity.expenses.net,
    summary.activity.net_cash_inflow.amount], ['400.00', '1000.00', '495.25', '904.75']);
  assert.deepEqual([summary.position.total_obligations, summary.position.collected, summary.position.outstanding],
    ['900.00', '400.00', '500.00']);
  assert.equal(summary.activity.net_cash_inflow.is_cash_on_hand, false);
  // Net cash inflow = collections + other revenue - expenses, in exact centavos.
  const c = api.cents;
  assert.equal(c(summary.activity.net_cash_inflow.amount),
    c(summary.activity.collections.net) + c(summary.activity.other_revenue.net) - c(summary.activity.expenses.net));
  const journal = api.parseReport(body('treasurer:transactions'), 'transactions');
  assert.equal(journal.records.length, 11);
  assert.equal(journal.net_cash_inflow.amount, '904.75');
  const payments = api.parseReport(body('treasurer:transactions_payments'), 'transactions');
  assert.equal(payments.net_cash_inflow, null);
  assert.deepEqual(Object.keys(payments.activity), ['collections']);
  const advisorCollection = api.parseReport(body('advisor:collection'), 'collection');
  assert.equal(advisorCollection.records, null);
  assert.ok(advisorCollection.groups.length > 0);
  const history = api.parseReport(body('treasurer:student_history'), 'student_history');
  assert.deepEqual(history.obligations[0].payments.map((p) => [p.receipt_number, p.validity]),
    [['OR-R2', 'reversed'], ['OR-R3', 'valid']]);
});

test('a body is refused for another report type, and an Advisor body may never be Student payment history', async () => {
  await assert.rejects(async () => api.parseReport(body('treasurer:collection'), 'expenses'), invalidResponse);
  const claimed = body('advisor:summary');
  claimed.report.type = 'student_history';
  await assert.rejects(async () => api.parseReport(claimed, 'student_history'), invalidResponse);
  const mismatch = body('advisor:summary');
  mismatch.viewer.mode = 'treasurer';
  await assert.rejects(async () => api.parseReport(mismatch, 'summary'), invalidResponse);
});

test('a redacted SSG Advisor body carrying any private field is refused', async () => {
  const cases = [
    ['advisor:expenses', (b) => { b.records[0].description = 'Bond paper'; }],
    ['advisor:expenses', (b) => { b.records[0].recorded_by = 'Tessa Treasurer'; }],
    ['advisor:revenue', (b) => { b.records[0].source = 'Donation'; }],
    ['advisor:revenue', (b) => { b.records.find((r) => r.reversal).reversal.reason = 'Pledge not received'; }],
    ['advisor:transactions', (b) => { b.records[0].receipt_number = 'OR-R1'; }],
    ['advisor:transactions', (b) => { b.records[0].details = 'Maria Dela Cruz'; }],
    ['advisor:collection', (b) => { b.records = []; }],
    ['advisor:summary', (b) => { b.filters.student = { account_id: 8, ctug_id: '2026001', full_name: 'Maria Dela Cruz' }; }],
  ];
  for (const [key, change] of cases) {
    const tampered = body(key);
    change(tampered);
    await assert.rejects(async () => api.parseReport(tampered, typeOf(key)), invalidResponse, key);
  }
});

test('totals that do not reconcile, inexact money and a "cash on hand" inflow are refused', async () => {
  const cases = [
    ['treasurer:summary', (b) => { b.activity.collections.net = '400.01'; }],
    ['treasurer:summary', (b) => { b.activity.expenses.net_count += 1; }],
    ['treasurer:summary', (b) => { b.activity.net_cash_inflow.is_cash_on_hand = true; }],
    ['treasurer:summary', (b) => { b.activity.net_cash_inflow.amount = 904.75; }],
    ['treasurer:expenses', (b) => { b.records[0].amount = '500.5'; }],
    ['treasurer:expenses', (b) => { b.records.find((r) => r.reversal).reversal = null; }],
    ['treasurer:transactions', (b) => { b.records.find((r) => r.entry === 'reversal').original_reference = null; }],
    ['treasurer:collection', (b) => { b.fingerprint = 'abc'; }],
  ];
  for (const [key, change] of cases) {
    const tampered = body(key);
    change(tampered);
    await assert.rejects(async () => api.parseReport(tampered, typeOf(key)), invalidResponse, key);
  }
  const negative = body('treasurer:summary');
  // A period with more expenses than income has a negative net cash inflow; it is shown, never refused.
  negative.activity.net_cash_inflow.amount = '-12.50';
  assert.equal(api.parseReport(negative, 'summary').activity.net_cash_inflow.amount, '-12.50');
});

test('options and the student lookup parse the real bodies; the Advisor is never offered Student payment history', () => {
  const treasurer = api.parseOptions(body('options'));
  assert.deepEqual(treasurer.types.map((t) => t.type), api.REPORT_TYPES);
  assert.equal(treasurer.max_rows, 1500);
  const advisor = api.parseOptions(body('options_advisor'));
  assert.ok(!advisor.types.some((t) => t.type === 'student_history'));
  assert.ok(FIXTURE.students.results.length > 0);
});

test('each report sends only the filters it accepts, validated, over GET with no retry', async () => {
  assert.equal(api.reportQuery('revenue', { semester_id: 9, course_id: 3, status: 'paid', category: 'supplies' }).toString(),
    'semester_id=9');
  assert.equal(api.reportQuery('collection', { school_year_id: 2, course_id: 3, section_id: 4, status: 'partial',
    date_from: '2026-08-01' }).toString(), 'school_year_id=2&date_from=2026-08-01&course_id=3&section_id=4&status=partial');
  assert.equal(api.reportQuery('transactions', { semester_id: 9, kind: 'expenses', category: 'supplies' }).toString(),
    'semester_id=9&kind=expenses&category=supplies');
  assert.throws(() => api.reportQuery('summary', { semester_id: 9, date_from: '08/01/2026' }), invalidResponse);
  assert.throws(() => api.reportQuery('summary', { semester_id: 0 }), invalidResponse);
  for (const type of api.REPORT_TYPES) assert.ok(!api.REPORT_FILTERS[type].includes('q'));
  assert.ok(!api.REPORT_FILTERS.summary.includes('student_id'));

  const calls = await withFetch(() => reply(200, body('treasurer:summary')), async () => {
    const report = await api.generateReport('summary', { semester_id: 9, date_to: '2026-12-31', course_id: 3 });
    assert.equal(report.type, 'summary');
  });
  assert.deepEqual(calls, [{ path: '/api/v1/finance/operations/reports/summary/?semester_id=9&date_to=2026-12-31', method: 'GET' }]);
  await withFetch(() => reply(200, body('treasurer:summary')), async (seen) => {
    await assert.rejects(() => api.generateReport('refunds', { semester_id: 9 }), invalidResponse);
    assert.equal(seen.length, 0);
  });
});

test('report errors explain the next step: an oversized report must be narrowed, never truncated', async () => {
  const tooMany = { error: { code: 'validation_failed', message: 'Invalid.', reason: 'report_too_many_rows',
    fields: { report: ['This report has more than 1,500 records.'] } } };
  await withFetch(() => reply(400, tooMany), async () => {
    await assert.rejects(() => api.generateReport('collection', { semester_id: 9 }), (error) => {
      assert.match(api.reportErrorText(error), /more than 1,500 records\. Narrow the period, dates or filters\./);
      return true;
    });
  });
  assert.equal(api.reportErrorText(new ApiError('x', 0, 'invalid_response')), 'The report could not be shown. Generate it again.');
});

test('Financial reports appears only with the switch, an exact report code and the session hint', () => {
  const visible = (module, permissions, finance) => module.getVisibleDashboardItems(permissions, false, finance)
    .some((item) => item.id === 'financial-reports');
  const generate = ['reports.financial.generate'];
  const monitor = ['reports.monitoring.financial.read'];
  const hints = (reports) => ({ overview: true, collection_settings: false, enrolled_students: false,
    ...(reports === undefined ? {} : { reports }) });
  assert.equal(visible(nav, generate, hints(true)), true);
  assert.equal(visible(nav, monitor, hints(true)), true);
  assert.equal(visible(nav, generate, hints(false)), false);
  assert.equal(visible(nav, generate, hints()), false);
  assert.equal(visible(nav, ['finance.reports.read'], hints(true)), false);
  assert.equal(nav.getDashboardItem('financial-reports').integration, 'shell');
  assert.equal(visible(navOff, generate, hints(true)), false);
  assert.notEqual(navOff.getDashboardItem('financial-reports').integration, 'shell');
});

test('report text: exact signed pesos, the academic period and the filters line', () => {
  assert.equal(text.reportPeso('1234567.05'), '₱1,234,567.05');
  assert.equal(text.reportPeso('-1234.50'), '−₱1,234.50');
  assert.equal(text.reportPeso('0.00'), '₱0.00');
  assert.equal(text.reportPeso(null), '—');
  const report = api.parseReport(body('treasurer:collection_dated'), 'collection');
  assert.match(text.periodText(report), /semester, S\.Y\. /i);
  assert.match(text.filterLines(report)[0], /^Dates: /);
  const history = api.parseReport(body('treasurer:student_history'), 'student_history');
  assert.equal(text.periodText(history), 'All academic periods');
  const { ctug_id: ctugId } = FIXTURE['treasurer:student_history'].filters.student;
  assert.ok(text.filterLines(history).includes(`Student: Juan Santos (${ctugId})`));
});

test('pagination places every row exactly once, repeats headers, keeps totals with the last rows and never clips', () => {
  assert.throws(() => pages.paginate([], 0, 100), /geometry/);
  let seed = 7;
  const random = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
  for (let run = 0; run < 200; run += 1) {
    const pieces = [];
    const count = 1 + Math.floor(random() * 5);
    for (let i = 0; i < count; i += 1) {
      if (random() < 0.4) pieces.push({ kind: 'block', key: `b${i}`, height: 20 + random() * 300 });
      else {
        const rows = Array.from({ length: Math.floor(random() * 400) }, () => 14 + random() * 40);
        pieces.push({ kind: 'table', key: `t${i}`, overhead: 30 + random() * 30, rows, foot: random() < 0.5 ? 0 : 18 });
      }
    }
    const first = 600 + random() * 200;
    const next = 800 + random() * 200;
    const layout = pages.paginate(pieces, first, next);
    for (const piece of pieces) {
      if (piece.kind === 'table') {
        assert.deepEqual(pages.placedRows(layout, piece.key), piece.rows.map((_, i) => i), `run ${run} ${piece.key}`);
        const parts = layout.flat().filter((part) => part.key === piece.key);
        assert.equal(parts.filter((part) => part.foot).length, 1);
        assert.equal(parts.at(-1).foot, true);
        assert.equal(parts.at(-1).end, piece.rows.length);
        assert.deepEqual(parts.map((part) => part.continued), parts.map((_, i) => i > 0));
      } else {
        assert.equal(layout.flat().filter((part) => part.key === piece.key).length, 1);
      }
    }
    // No page overflows its body height (a single block or row taller than a page is the only exception).
    const heights = new Map(pieces.map((piece) => [piece.key, piece]));
    layout.forEach((parts, index) => {
      const room = index === 0 ? first : next;
      const used = parts.reduce((sum, part) => {
        const piece = heights.get(part.key);
        if (part.kind === 'block') return sum + piece.height;
        return sum + piece.overhead + piece.rows.slice(part.start, part.end).reduce((a, b) => a + b, 0) + (part.foot ? piece.foot : 0);
      }, 0);
      assert.ok(used <= room + 0.5 * (parts.length + 1) || parts.length === 1, `run ${run} page ${index}: ${used} > ${room}`);
    });
  }
  // A table whose totals row does not fit moves it, with a repeated header, to the next page.
  const layout = pages.paginate([{ kind: 'table', key: 't', overhead: 10, rows: [40, 40], foot: 20 }], 95, 100);
  assert.deepEqual(layout, [[{ kind: 'table', key: 't', start: 0, end: 2, continued: false, foot: false }],
    [{ kind: 'table', key: 't', start: 2, end: 2, continued: true, foot: true }]]);
});

test('the report PDF is bounded by its own page limit and uses the 216 × 330 mm page', () => {
  const jpeg = new Uint8Array([0xff, 0xd8, 0xff, 0xd9]);
  const images = Array.from({ length: 51 }, () => ({ jpeg, width: 10, height: 15 }));
  assert.throws(() => pdf.buildPagedJpegPdf(images), /page count/);
  const page = { width: 216, height: 330 };
  const output = new TextDecoder('latin1').decode(pdf.buildPagedJpegPdf(images, page, 0, 150));
  assert.equal(output.match(/\/Type \/Page /g).length, 51);
  assert.match(output, /\/MediaBox \[0 0 612\.283 935\.433\]/);
  assert.match(output, /\/Count 51/);
  assert.throws(() => pdf.buildPagedJpegPdf(Array.from({ length: 151 }, () => images[0]), page, 0, 150), /page count/);
  const source = readFileSync(new URL('../src/features/finance/reportPdf.ts', import.meta.url), 'utf8');
  assert.match(source, /REPORT_MAX_PAGES = 150/);
  assert.match(source, /width: 216, height: 330/);
});
