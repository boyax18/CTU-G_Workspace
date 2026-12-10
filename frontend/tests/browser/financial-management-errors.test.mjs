// WF-07 FIN-01 overview/collection settings and FIN-02 enrolled students: dashboard, permission, state and layout
// checks with synthetic API responses (no real accounts, database or credentials).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { contrastReport, DASHBOARD_TEXT } from './contrastProbe.mjs';
import { scene } from './registrationHarness.mjs';

process.env.VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED = '1';
process.env.VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED = '1';

const OVERVIEW = '/dashboard?view=finance-overview';
const STUDENTS = '/dashboard?view=enrolled-students';
const ROOT = '/api/v1/finance/operations/';
const PRIVATE = 'PRIVATE-SERVER-DETAIL';
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Active', school_year_id: 2,
  school_year_label: '2026–2027', start_date: '2026-08-10', end_date: '2026-12-18' };
const closed = { ...semester, semester_id: 8, term: 'second', label: 'Second semester', status: 'Closed', school_year_id: 1,
  school_year_label: '2025–2026', start_date: '2026-01-12', end_date: '2026-05-29' };
const collection = (overrides = {}) => ({ state: 'open', can_collect: true, effective_start_date: '2026-08-10',
  semester_start_date: '2026-08-10', source: 'semester_start', adjusted_start_date: null, setting_version: null, editable: true,
  today: '2026-12-08', ...overrides });
const unavailable = (dependency) => ({ status: 'unavailable', amount: null, dependency });
const ACTIONS = { payment_history: { status: 'available' }, record_payment: { status: 'unavailable', dependency: 'FIN-03' } };
const section = { section_id: 7, name: 'BSIT 1-A', short_name: '1-A' };
const sectionB = { section_id: 8, name: 'BSIT 1-B', short_name: '1-B' };
const students = [
  { participation_id: 31, student: { account_id: 41, ctug_id: '2026001', full_name: 'Maria Dela Cruz' }, course_code: 'BSIT',
    year_level: 1, section, obligation_id: 51, fee: '1500.00', paid: '0.00', balance: '1500.00', status: 'Unpaid', zero_fee: false },
  { participation_id: 32, student: { account_id: 42, ctug_id: '2026002', full_name: 'Juan Santos' }, course_code: 'BSIT',
    year_level: 1, section: sectionB, obligation_id: 52, fee: '0.00', paid: '0.00', balance: '0.00', status: 'Paid', zero_fee: true },
  { participation_id: 33, student: { account_id: 43, ctug_id: '2026003', full_name: '<b data-regression="name">Liza & Reyes</b>' },
    course_code: 'BSCS', year_level: 1, section: null, obligation_id: null, fee: null, paid: null, balance: null,
    status: 'missing_obligation', zero_fee: false },
];

const ROLES = {
  treasurer: { roles: ['Student', 'Treasurer'], permissions: ['finance.summary.read', 'finance.payments.record', 'finance.payments.read'],
    choice: 'Treasurer', finance: { overview: true, collection_settings: true, enrolled_students: true } },
  advisor: { roles: ['Instructor', 'SSG Advisor'], permissions: ['finance.monitoring.overview.read'], choice: 'SSG Advisor',
    finance: { overview: true, collection_settings: false, enrolled_students: false } },
  // A Treasurer with an Explicit Deny of finance.payments.read: the overview stays, Enrolled students goes.
  denied: { roles: ['Student', 'Treasurer'], permissions: ['finance.summary.read', 'finance.payments.record'], choice: 'Treasurer',
    finance: { overview: true, collection_settings: true, enrolled_students: false } },
  admin: { roles: ['Admin'], permissions: ['finance.summary.read', 'finance.fee_schedule.manage'], choice: 'Admin',
    finance: { overview: false, collection_settings: false, enrolled_students: false } },
};

function server({ role = 'treasurer', periods = [semester, closed], overviewStatus = 200, saveStatus = 200, saveReason = '',
  roster = students, total = roster.length } = {}) {
  const viewer = ROLES[role];
  const requests = [];
  let setting = null;
  const currentCollection = (target) => target === closed
    ? collection({ state: 'open_closed_period', editable: false, effective_start_date: closed.start_date, semester_start_date: closed.start_date })
    : setting ? collection({ source: 'treasurer_adjusted', adjusted_start_date: setting.date, effective_start_date: setting.date,
      setting_version: setting.version }) : collection();
  const overview = (target, search) => ({
    semester: target, viewer: { mode: role === 'advisor' ? 'monitor' : 'treasurer' },
    filters: { date_from: search.get('date_from'), date_to: search.get('date_to') },
    collection: { ...currentCollection(target), can_edit: ['treasurer', 'denied'].includes(role) && target !== closed },
    position: { scope: 'semester_current', total_obligations: '4500.00', collected: '0.00', outstanding: '4500.00',
      collected_source: 'settlement_projection', obligation_count: 4, paid_count: 1, partial_count: 0, unpaid_count: 3, zero_fee_count: 1,
      participation_count: 5, missing_obligation_count: 1, collection_progress_percent: '0.00', collection_progress_reason: null,
      payment_recording: { status: 'unavailable', dependency: 'FIN-03' } },
    activity: { scope: search.size ? 'date_filtered' : 'semester_to_date',
      fees_assessed: { status: 'available', amount: '4500.00', count: 4, zero_fee_count: 1 },
      organizational_fees_collected: unavailable('FIN-03'), other_revenue: unavailable('FIN-05'), expenses: unavailable('FIN-04'),
      net_cash_inflow: unavailable('FIN-03/FIN-04/FIN-05'), reversals: { status: 'not_applicable', dependency: 'FIN-06' } },
    charts: { settlement: [{ status: 'Paid', count: 1 }, { status: 'Partial', count: 0 }, { status: 'Unpaid', count: 3 }],
      position: [{ key: 'collected', amount: '0.00' }, { key: 'outstanding', amount: '4500.00' }],
      daily_collections: { status: 'unavailable', dependency: 'FIN-03' } },
  });
  const handle = async ({ path, request, respond }) => {
    const url = new URL(request.url());
    if (path === '/api/v1/auth/session/') return respond({ authenticated: true,
      account: { school_id: 'TEST-' + role.toUpperCase(), roles: viewer.roles }, permissions: viewer.permissions,
      role_context: { enabled: true, active_role_id: 5, choices: [{ role_id: 5, role_name: viewer.choice }] }, finance: viewer.finance });
    if (!path.startsWith(ROOT)) return respond({ error: { code: 'not_found' } }, 404);
    requests.push(`${request.method()} ${path}${url.search}`);
    if (path === `${ROOT}periods/`) return respond({ results: periods });
    const target = path.includes('/9/') ? semester : path.includes('/8/') ? closed : null;
    if (path.startsWith(`${ROOT}overview/`) && target) {
      if (overviewStatus !== 200) return respond({ error: { code: 'finance_unavailable', message: PRIVATE } }, overviewStatus);
      return respond(overview(target, url.searchParams));
    }
    if (path === `${ROOT}collection-settings/9/`) {
      if (saveStatus !== 200) {
        return respond({ error: { code: 'finance_conflict', reason: saveReason, message: PRIVATE } }, saveStatus);
      }
      const body = request.postDataJSON();
      setting = body.collection_start_date ? { date: body.collection_start_date, version: (setting?.version ?? 0) + 1 } : null;
      return respond({ semester, collection: { ...currentCollection(semester), can_edit: true } });
    }
    if (path.startsWith(`${ROOT}students/`) && target) {
      const page = Number(url.searchParams.get('page') ?? '1');
      return respond({ semester: target, viewer: { mode: 'treasurer' }, page, page_size: 25, total,
        results: page === 1 ? roster : [], sections: [section, sectionB], collection: currentCollection(target), actions: ACTIONS });
    }
    if (path === `${ROOT}obligations/52/`) {
      const row = students[1];
      return respond({ ...row, semester, course_code: 'BSIT', year_level: 1, fee_revision_number: 2, currency: 'PHP',
        assessed_at: '2026-08-12T01:00:00+00:00', settled_at: '2026-08-12T01:00:00+00:00', settled_without_payment: true,
        payment_history: { status: 'unavailable', dependency: 'FIN-03' }, collection: collection(), actions: ACTIONS });
    }
    return respond({ error: { code: 'not_found', message: PRIVATE } }, 404);
  };
  return { handle, requests };
}

test('the Admin context sees no Treasurer finance views and direct URLs are refused without requests', async () => {
  for (const view of [OVERVIEW, STUDENTS]) {
    const fake = server({ role: 'admin' });
    await scene(fake.handle, async (page) => {
      await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
      assert.equal(await page.getByRole('link', { name: 'Financial management' }).count(), 0);
      assert.equal(await page.getByRole('tab', { name: /^(Overview|Enrolled students)$/ }).count(), 0);
      assert.equal(fake.requests.length, 0);
    }, view);
  }
});

test('the SSG Advisor gets read-only monitoring and no student records', async () => {
  const fake = server({ role: 'advisor' });
  await scene(fake.handle, async (page) => {
    await page.getByText('Read-only monitoring.', { exact: false }).waitFor();
    await page.getByRole('heading', { name: 'Semester position' }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'Adjust start date' }).count(), 0);
    await page.getByRole('link', { name: 'Financial management' }).waitFor();
    assert.equal(await page.getByRole('tab', { name: 'Enrolled students' }).count(), 0);
    await page.goto(new URL(page.url()).origin + STUDENTS);
    await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
    assert.ok(!fake.requests.some((entry) => entry.includes('/students/') || entry.includes('/obligations/')));
  }, OVERVIEW);
});

test('an Explicit Deny of finance.payments.read keeps the overview and removes only Enrolled students', async () => {
  const fake = server({ role: 'denied' });
  await scene(fake.handle, async (page) => {
    await page.getByRole('heading', { name: 'Semester position' }).waitFor();
    await page.getByRole('button', { name: 'Adjust start date' }).waitFor();
    assert.equal(await page.getByRole('tab', { name: 'Enrolled students' }).count(), 0);
    await page.goto(new URL(page.url()).origin + STUDENTS);
    await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
    assert.ok(!fake.requests.some((entry) => entry.includes('/students/')));
  }, OVERVIEW);
});

test('three-level navigation: Financial management, then Overview, Enrolled students and Transactions (Soon)', async () => {
  await scene(server().handle, async (page) => {
    await page.getByRole('heading', { name: 'Semester position' }).waitFor();
    await page.getByRole('link', { name: 'Financial management' }).waitFor();
    const tabs = page.getByRole('tablist').filter({ has: page.getByRole('tab', { name: 'Enrolled students' }) });
    assert.deepEqual(await tabs.getByRole('tab').allInnerTexts(), ['Overview', 'Enrolled students', 'Transactions (Soon)']);
    assert.equal(await page.getByRole('tab', { name: 'Overview' }).getAttribute('aria-selected'), 'true');
    assert.match(await page.locator('nav[aria-label="Breadcrumb"]').innerText(), /Financial management/);
    await page.getByRole('tab', { name: 'Enrolled students' }).click();
    await page.getByRole('table', { name: /Enrolled students, First semester/ }).waitFor();
    assert.match(page.url(), /view=enrolled-students/);
  }, OVERVIEW);
});

test('overview keeps the semester position apart from dated activity and never shows unavailable sources as zero', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    const position = page.getByRole('region', { name: 'Semester position' });
    await position.getByText('₱4,500.00').first().waitFor();
    assert.match(await position.innerText(), /Cash payment recording is not available yet/);
    assert.match(await position.innerText(), /1 finalized enrollment has no\s+fee obligation/);
    const activity = page.getByRole('region', { name: 'Activity', exact: true });
    for (const label of ['Other revenue', 'Expenses', 'Net cash inflow', 'Organizational fees collected']) {
      assert.match(await activity.getByText(label, { exact: true }).locator('..').innerText(), /Not available yet/, label);
    }
    assert.doesNotMatch(await activity.innerText(), /₱0\.00/);
    const figure = page.getByRole('img', { name: /Settlement status\. Paid: 1 of 4 students\. Partial: 0 of 4 students\. Unpaid: 3 of 4 students\./ });
    await figure.waitFor();
    assert.equal(await page.getByRole('table', { name: 'Students by settlement status' }).count(), 1);
    assert.equal(await page.getByRole('meter', { name: 'Collection progress' }).getAttribute('aria-valuetext'), '0.00%');

    await page.getByLabel('From', { exact: true }).fill('2026-09-01');
    await page.getByLabel('To', { exact: true }).fill('2026-08-01');
    await page.getByRole('button', { name: 'Apply dates' }).click();
    await page.getByText('The end date must be on or after the start date.').waitFor();
    await page.getByLabel('To', { exact: true }).fill('2026-09-30');
    const dated = page.waitForRequest((request) => request.url().includes('/overview/9/?date_from=2026-09-01&date_to=2026-09-30'));
    await page.getByRole('button', { name: 'Apply dates' }).click();
    await dated;
    await activity.getByText('Recorded from', { exact: false }).waitFor();
  }, OVERVIEW);
});

test('collection start date: keyboard-confirmed save sends one CSRF POST with the expected version', async () => {
  const fake = server();
  await scene(fake.handle, async (page, seen) => {
    await page.getByRole('button', { name: 'Adjust start date' }).click();
    const dialog = page.getByRole('dialog');
    assert.equal(await dialog.getByRole('button', { name: 'Save start date' }).isDisabled(), true);
    await dialog.getByRole('radio', { name: 'Another start date' }).check();
    await dialog.getByLabel('Collection start date', { exact: true }).fill('2026-08-03');
    await dialog.getByRole('button', { name: 'Save start date' }).press('Enter');
    await dialog.waitFor({ state: 'hidden' });
    await page.getByText(/Collection start set to/).waitFor();
    await page.waitForFunction(() => document.activeElement?.textContent === 'Adjust start date');
    assert.match(await page.getByRole('region', { name: 'Collection status' }).innerText(), /adjusted by a Treasurer/);
    assert.deepEqual(seen.mutations.map(({ path, body }) => [path, body]),
      [[`${ROOT}collection-settings/9/`, { collection_start_date: '2026-08-03', expected_version: null }]]);
    assert.ok(seen.mutations[0].csrf);
  }, OVERVIEW);
});

test('a stale collection setting shows fixed conflict copy; Escape closes and focus returns', async () => {
  await scene(server({ saveStatus: 409, saveReason: 'stale_version' }).handle, async (page, seen) => {
    await page.getByRole('button', { name: 'Adjust start date' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByRole('radio', { name: 'Another start date' }).check();
    await dialog.getByLabel('Collection start date', { exact: true }).fill('2026-08-03');
    await dialog.getByRole('button', { name: 'Save start date' }).click();
    await dialog.getByRole('alert').getByText(/Another Treasurer changed the collection settings/).waitFor();
    assert.equal(await page.getByText(PRIVATE).count(), 0);
    assert.equal(seen.mutations.length, 1);
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'hidden' });
    await page.waitForFunction(() => document.activeElement?.textContent === 'Adjust start date');
  }, OVERVIEW);
});

test('closed semesters stay collectible but keep their settings; failures and empty periods have their own states', async () => {
  await scene(server().handle, async (page) => {
    await page.getByLabel('School year', { exact: true }).selectOption('1');
    await page.getByText('This semester is closed. Outstanding fees remain collectible', { exact: false }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'Adjust start date' }).count(), 0);
  }, OVERVIEW);
  await scene(server({ overviewStatus: 503 }).handle, async (page) => {
    await page.getByRole('alert').getByText('Financial management is unavailable.').waitFor();
    await page.getByRole('button', { name: 'Try again' }).waitFor();
    assert.equal(await page.getByText(PRIVATE).count(), 0);
  }, OVERVIEW);
  await scene(server({ periods: [] }).handle, async (page) => {
    await page.getByText('No academic periods exist yet.').waitFor();
  }, OVERVIEW);
});

test('enrolled students: server-side search and filters, distinct zero fee and missing obligation, safe names', async () => {
  const fake = server({ total: 30 });
  await scene(fake.handle, async (page) => {
    const table = page.getByRole('table', { name: /Enrolled students, First semester/ });
    await table.waitFor();
    const text = await table.innerText();
    assert.match(text, /2026001[\s\S]*Maria Dela Cruz[\s\S]*BSIT 1-A[\s\S]*₱1,500\.00[\s\S]*Unpaid/);
    assert.match(text, /Paid · no fee/);
    assert.match(text, /No fee obligation/);
    assert.match(text, /<b data-regression="name">Liza & Reyes<\/b>/);
    assert.equal(await page.locator('[data-regression="name"]').count(), 0);
    assert.equal(await page.getByRole('button', { name: /^Record payment for / }).first().isDisabled(), true);
    assert.equal(await page.getByRole('button', { name: 'Payment history for 2026003' }).count(), 0);
    await page.getByText('Recording cash payments is not available yet.', { exact: false }).waitFor();

    const query = "Dela Cruz & 1-A";
    await page.getByLabel('CTU-G ID, name, course or class section', { exact: true }).fill(query);
    await page.getByLabel('Class section', { exact: true }).selectOption('7');
    await page.getByLabel('Payment status', { exact: true }).selectOption('unpaid');
    const searched = page.waitForRequest((request) => {
      const url = new URL(request.url());
      return url.pathname === `${ROOT}students/9/` && url.searchParams.get('q') === query;
    });
    await page.getByRole('button', { name: 'Search', exact: true }).click();
    const url = new URL((await searched).url());
    assert.deepEqual([...url.searchParams.keys()], ['q', 'section_id', 'status']);
    assert.deepEqual([url.searchParams.get('section_id'), url.searchParams.get('status')], ['7', 'unpaid']);

    const next = page.waitForRequest((request) => new URL(request.url()).searchParams.get('page') === '2');
    await page.getByRole('button', { name: 'Next' }).click();
    await next;
    await page.getByText('No enrolled students match these filters.').waitFor();
    await page.getByRole('button', { name: 'Clear', exact: true }).click();
    await table.waitFor();
  }, STUDENTS);
});

test('payment history shows a zero fee settled without payment and an unavailable ledger', async () => {
  await scene(server().handle, async (page) => {
    await page.getByRole('button', { name: 'Payment history for 2026002' }).click();
    const dialog = page.getByRole('dialog', { name: 'Payment history' });
    await dialog.getByText('It is settled without a payment.', { exact: false }).waitFor();
    assert.match(await dialog.innerText(), /Payment records are not available yet\./);
    assert.doesNotMatch(await dialog.innerText(), /No payments/);
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'hidden' });
    await page.waitForFunction(() => document.activeElement?.getAttribute('aria-label') === 'Payment history for 2026002');
  }, STUDENTS);
  await scene(server({ roster: [], total: 0 }).handle, async (page) => {
    await page.getByText('No students have finalized enrollment for this semester yet.').waitFor();
  }, STUDENTS);
});

async function segmentContrast(page) {
  return page.evaluate(() => {
    const parse = (value) => (value.match(/[\d.]+/g) ?? []).slice(0, 3).map(Number);
    const lum = ([r, g, b]) => {
      const c = [r, g, b].map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
      return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
    };
    return [...document.querySelectorAll('.finance-segment')].filter((element) => element.textContent.trim()).map((element) => {
      const style = getComputedStyle(element);
      const a = lum(parse(style.color)); const b = lum(parse(style.backgroundColor));
      return { status: element.dataset.status, ratio: (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) };
    });
  });
}

test('six appearances and four viewport widths preserve contrast and layout on both views', async () => {
  await scene(server().handle, async (page) => {
    for (const [theme, scheme] of [['light', 'light'], ['system', 'dark'], ['dark', 'dark']]) {
      await page.emulateMedia({ colorScheme: scheme });
      for (const style of ['solid', 'glass']) {
        await page.evaluate(([t, s]) => { localStorage.setItem('ctug-theme', t); localStorage.setItem('ctug-style', s); }, [theme, style]);
        for (const [view, ready] of [[OVERVIEW, 'Semester position'], [STUDENTS, 'Enrolled students']]) {
          await page.goto(new URL(page.url()).origin + view);
          await page.getByRole('heading', { name: ready, exact: true }).waitFor();
          if (view === STUDENTS) await page.getByRole('table', { name: /Enrolled students, First semester/ }).waitFor();
          for (const width of [360, 768, 1024, 1440]) {
            await page.setViewportSize({ width, height: 900 });
            const where = `${theme} ${style} ${view} ${width}px`;
            assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), where);
            for (const { text, ratio } of await contrastReport(page, DASHBOARD_TEXT)) {
              assert.ok(ratio >= 4.5, `${where} ${text}: ${ratio.toFixed(2)}`);
            }
            for (const { status, ratio } of await segmentContrast(page)) assert.ok(ratio >= 4.5, `${where} segment ${status}: ${ratio.toFixed(2)}`);
          }
        }
      }
    }
  }, OVERVIEW);
});
