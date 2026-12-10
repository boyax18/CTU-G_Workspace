// WF-07 FIN-08 financial reports in the browser: generate, preview, Download PDF and Print, for an eligible Treasurer
// and a read-only SSG Advisor. API answers are the REAL report bodies Django serves for the synthetic ledger of
// backend/apps/finance/test_reports.py (tests/fixtures/financial-reports.json; synthetic accounts only), plus one long
// synthetic journal for multi-page layout. No real accounts, database, credentials, receipts or signatures. Every
// switch FIN-08 needs is on for this Vite only. Reports are read only: no test here sends a POST.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import { contrastReport, DASHBOARD_TEXT } from './contrastProbe.mjs';
import { scene } from './registrationHarness.mjs';

for (const name of ['FINANCIAL_OVERVIEW', 'FINANCE_ENROLLED_STUDENTS', 'FINANCE_PAYMENTS', 'FINANCE_EXPENSES', 'FINANCE_REVENUE',
  'FINANCE_CORRECTIONS', 'FINANCE_REPORTS']) process.env[`VITE_WORKSPACE_${name}_ENABLED`] = '1';

const FIXTURE = JSON.parse(await readFile(new URL('../fixtures/financial-reports.json', import.meta.url), 'utf8'));
const REPORTS = '/dashboard?view=financial-reports';
const ROOT = '/api/v1/finance/operations/reports/';
const PRIVATE = 'PRIVATE-SERVER-DETAIL';
const PAGE_PX = { width: (216 * 96) / 25.4, height: (330 * 96) / 25.4 };
const clone = (value) => structuredClone(value);
const HINTS = { overview: false, collection_settings: false, enrolled_students: false, reports: true };
const SESSIONS = {
  treasurer: { roleName: 'Treasurer', permissions: ['reports.financial.generate', 'finance.summary.read', 'finance.payments.read',
    'finance.ledger.read'] },
  advisor: { roleName: 'SSG Advisor', permissions: ['reports.monitoring.financial.read', 'finance.monitoring.overview.read',
    'finance.monitoring.transactions.read'] },
};
const sessionOf = (who) => ({ authenticated: true, account: { school_id: 'TEST-ACCOUNT', roles: [SESSIONS[who].roleName] },
  permissions: SESSIONS[who].permissions,
  role_context: { enabled: true, active_role_id: 5, choices: [{ role_id: 5, role_name: SESSIONS[who].roleName }] }, finance: HINTS });

/** A Treasurer journal of ``count`` valid revenue rows with varied detail lengths (so row heights vary). */
function longJournal(count) {
  const body = clone(FIXTURE['treasurer:transactions']);
  const words = 'Alumni donation for the intramurals and the departmental week programme';
  body.records = Array.from({ length: count }, (_, i) => ({ entry: 'transaction', kind: 'revenue',
    reference: `RV-20260901-${(0x10000000 + i).toString(16).toUpperCase()}`, date: '2026-08-29', amount: `${100 + i}.25`,
    validity: 'valid', reversal_reference: null, original_reference: null, category_label: null,
    details: `Donation: ${words.repeat(1 + (i % 4)).slice(0, 40 + (i % 7) * 45)}`, receipt_number: null, recorded_by: 'Tessa Treasurer',
    corrects: null, time: '2026-12-10T12:27:32+00:00' }));
  body.record_count = count;
  body.fingerprint = 'a'.repeat(64);
  return body;
}

/** Answers every report route from the fixture (or ``bodies`` overrides); ``changeAfter`` serves a changed report then. */
function server({ who = 'treasurer', bodies = {}, changeAfter = Infinity, failure = null } = {}) {
  const requests = [];
  const posts = [];
  const served = {};
  const handle = async ({ path, request, respond }) => {
    const url = new URL(request.url());
    requests.push(`${request.method()} ${path}${url.search}`);
    if (path === '/api/v1/auth/session/') return respond(sessionOf(who));
    if (request.method() !== 'GET') { posts.push(path); return respond({ error: { code: 'not_found', message: PRIVATE } }, 404); }
    if (path === `${ROOT}options/`) return respond(clone(FIXTURE[who === 'advisor' ? 'options_advisor' : 'options']));
    if (path === `${ROOT}students/`) return respond(who === 'advisor' ? { error: { code: 'access_denied', message: PRIVATE } } : clone(FIXTURE.students),
      who === 'advisor' ? 403 : 200);
    const match = /^\/api\/v1\/finance\/operations\/reports\/([a-z_]+)\/$/.exec(path);
    if (!match) return respond({ error: { code: 'not_found', message: PRIVATE } }, 404);
    if (failure) return respond(failure.body, failure.status);
    const type = match[1];
    served[type] = (served[type] ?? 0) + 1;
    const key = `${who}:${type}${type === 'transactions' && url.searchParams.get('kind') === 'payments' ? '_payments' : ''}`;
    const body = clone(bodies[type] ?? FIXTURE[key]);
    if (!body) return respond({ error: { code: 'access_denied', message: PRIVATE } }, 403);
    if (served[type] > changeAfter) body.fingerprint = 'f'.repeat(64);
    return respond(body);
  };
  return { handle, requests, posts, served };
}

/** The report types offered, once the options have loaded. */
async function reportTabs(page) {
  const list = page.getByRole('tablist', { name: 'Financial reports' });
  await list.getByRole('tab').first().waitFor();
  return list.getByRole('tab').allInnerTexts();
}

async function openReport(page, title) {
  await reportTabs(page);
  await page.getByRole('tab', { name: title }).click();
  const form = page.getByRole('form', { name: `${title} filters` });
  await form.waitFor();
  return form;
}

async function generate(page, title) {
  const form = await openReport(page, title);
  await form.getByRole('button', { name: 'Generate report' }).click();
  const viewer = page.getByRole('dialog', { name: new RegExp(`^${title} · `) });
  await viewer.getByRole('region', { name: 'Report preview' }).waitFor();
  return viewer;
}

/** Every page of the printable copy: whole 216 × 330 mm sheets, nothing overflowing, numbered "Page i of N". */
function readPages(page) {
  return page.evaluate(() => {
    const root = document.querySelector('.report-print-root');
    const pages = [...root.querySelectorAll('.rpt-page')];
    return {
      count: pages.length,
      sizes: pages.map((p) => [p.getBoundingClientRect().width, p.getBoundingClientRect().height]),
      overflowing: pages.filter((p) => {
        const body = p.querySelector('.rpt-body');
        const bottom = body.getBoundingClientRect().bottom;
        return body.scrollHeight > body.clientHeight + 1 || [...body.children].some((c) => c.getBoundingClientRect().bottom > bottom + 0.5);
      }).length,
      numbers: pages.map((p) => p.querySelector('.rpt-footer span:last-child')?.textContent),
      generatedBy: pages.every((p) => /^Generated .+ by .+ \(.+\)$/.test(p.querySelector('.rpt-footer span')?.textContent ?? '')),
      continued: [...root.querySelectorAll('.rpt-h')].map((h) => h.textContent).filter((t) => t.endsWith('(continued)')).length,
      references: [...root.querySelectorAll('.rpt-table tbody tr')].map((tr) => tr.cells[2]?.textContent ?? ''),
      firstHeader: pages[0]?.querySelectorAll('.rpt-logo').length,
      runningHeaders: pages.slice(1).every((p) => p.querySelector('.rpt-running') !== null),
      clipped: [...root.querySelectorAll('.rpt-table td, .rpt-kv td')].filter((cell) => cell.scrollWidth > cell.clientWidth + 1).length,
    };
  });
}

async function downloadPdf(page, viewer) {
  const [download] = await Promise.all([page.waitForEvent('download', { timeout: 240000 }),
    viewer.getByRole('button', { name: 'Download PDF' }).click()]);
  const bytes = (await readFile(await download.path())).toString('latin1');
  return { name: download.suggestedFilename(), pages: (bytes.match(/\/Type \/Page /g) ?? []).length,
    boxes: [...new Set([...bytes.matchAll(/\/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]/g)].map((m) => `${m[1]}x${m[2]}`))] };
}

test('Treasurer: the financial summary previews, downloads as a 216 × 330 mm PDF and is re-checked before export', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    const tabs = await reportTabs(page);
    assert.deepEqual(tabs, ['Collection report', 'Expense report', 'Revenue report', 'Transaction report', 'Financial summary',
      'Student payment history']);
    const viewer = await generate(page, 'Financial summary');
    const text = await viewer.innerText();
    for (const expected of ['₱400.00', '₱1,000.00', '₱495.25', '₱904.75', 'Net cash inflow (not cash on hand)', 'First semester, S.Y. 2026–2027']) {
      assert.ok(text.includes(expected), `the summary shows ${expected}`);
    }
    const pages = await readPages(page);
    assert.equal(pages.overflowing, 0);
    assert.equal(pages.firstHeader, 2, 'page 1 carries both institutional logos');
    pages.sizes.forEach(([w, h]) => { assert.ok(Math.abs(w - PAGE_PX.width) < 1 && Math.abs(h - PAGE_PX.height) < 1, `${w} × ${h}`); });
    assert.deepEqual(pages.numbers, pages.sizes.map((_, i) => `Page ${i + 1} of ${pages.count}`));
    assert.ok(pages.generatedBy);
    const pdf = await downloadPdf(page, viewer);
    assert.match(pdf.name, /^Financial-summary-First-semester-2026-2027-\d{4}-\d{2}-\d{2}\.pdf$/);
    assert.deepEqual([pdf.pages, pdf.boxes], [pages.count, ['612.283x935.433']]);
    assert.equal(fake.served.summary, 2, 'the download re-requested (and re-authorized) the report once');
    await page.keyboard.press('Escape');
    await viewer.waitFor({ state: 'hidden' });
    assert.equal(await page.evaluate(() => document.activeElement?.textContent), 'Generate report', 'focus returns to Generate');
    assert.equal(fake.posts.length, 0, 'reports never write');
    assert.ok(!(await page.content()).includes(PRIVATE));
  }, REPORTS);
});

test('a long journal is split across pages with repeated headers: every record exactly once, nothing clipped, PDF page per page', async () => {
  const count = 1200;
  const fake = server({ bodies: { transactions: longJournal(count) } });
  await scene(fake.handle, async (page) => {
    const viewer = await generate(page, 'Transaction report');
    await viewer.getByText(`${count.toLocaleString('en-PH')} records`, { exact: false }).waitFor();
    const pages = await readPages(page);
    assert.ok(pages.count >= 10, `${pages.count} pages`);
    assert.equal(pages.overflowing, 0, 'no page overflows its body');
    assert.equal(pages.clipped, 0, 'no cell is clipped');
    assert.ok(pages.runningHeaders);
    assert.ok(pages.continued >= pages.count - 1, 'each continuation repeats its heading');
    const expected = longJournal(count).records.map((r) => r.reference);
    assert.deepEqual(pages.references, expected, 'every record appears once, in order');
    assert.deepEqual(pages.numbers, pages.sizes.map((_, i) => `Page ${i + 1} of ${pages.count}`));
    const pdf = await downloadPdf(page, viewer);
    assert.deepEqual([pdf.pages, pdf.boxes], [pages.count, ['612.283x935.433']]);
  }, REPORTS);
});

test('Print: only the report pages print, on the named 216 × 330 mm page with no printer margin, after a re-check', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    const viewer = await generate(page, 'Expense report');
    await viewer.getByRole('button', { name: 'Print' }).click();
    await page.waitForFunction(() => window.__printed === 1);
    assert.equal(fake.served.expenses, 2);
    const screen = await readPages(page);
    await page.emulateMedia({ media: 'print' });
    try {
      const printed = await page.evaluate(() => {
        const root = document.querySelector('.report-print-root');
        const visible = [...document.body.children].filter((el) => getComputedStyle(el).display !== 'none').map((el) => el.className);
        return { visible, page: getComputedStyle(root).page, dialog: getComputedStyle(document.querySelector('dialog.report-viewer')).display };
      });
      assert.deepEqual(printed, { visible: ['report-print-root ctug-report'], page: 'financial-report', dialog: 'none' });
      const output = (await page.pdf({ preferCSSPageSize: true, printBackground: true })).toString('latin1');
      const boxes = [...output.matchAll(/\/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]/g)].map((m) => [Math.round(Number(m[1])), Math.round(Number(m[2]))]);
      assert.equal(boxes.length, screen.count, 'one printed sheet per report page');
      assert.ok(boxes.every(([w, h]) => w === 612 && h === 935), JSON.stringify(boxes));
    } finally {
      await page.emulateMedia({ media: 'screen' });
    }
  }, REPORTS, { preparePage: (page) => page.addInitScript(() => { window.print = () => { window.__printed = (window.__printed ?? 0) + 1; }; }) });
});

test('a report that changed since the preview is replaced and must be reviewed: nothing outdated is downloaded', async () => {
  const fake = server({ changeAfter: 1 });
  await scene(fake.handle, async (page) => {
    let downloads = 0;
    page.on('download', () => { downloads += 1; });
    const viewer = await generate(page, 'Revenue report');
    await viewer.getByRole('button', { name: 'Download PDF' }).click();
    await viewer.getByRole('status').filter({ hasText: 'The records changed after this report was generated' }).waitFor();
    await viewer.getByRole('region', { name: 'Report preview' }).waitFor();
    assert.equal(downloads, 0);
    const pdf = await downloadPdf(page, viewer);
    assert.ok(pdf.pages >= 1);
    assert.equal(fake.served.revenue, 3);
  }, REPORTS);
});

test('SSG Advisor: no Student payment history, aggregate collection groups and redacted rows, no private details', async () => {
  const fake = server({ who: 'advisor' });
  await scene(fake.handle, async (page) => {
    const tabs = await reportTabs(page);
    assert.deepEqual(tabs, ['Collection report', 'Expense report', 'Revenue report', 'Transaction report', 'Financial summary']);
    let viewer = await generate(page, 'Collection report');
    await viewer.locator('.receipt-viewer-body').getByText('Read-only monitoring report', { exact: false }).waitFor();
    let text = await page.evaluate(() => document.querySelector('.report-print-root').innerText);
    for (const secret of ['Maria Dela Cruz', 'Juan Santos', 'Liza Reyes', 'OR-R1', 'OR-R2', 'OR-R3']) assert.ok(!text.includes(secret), secret);
    await page.keyboard.press('Escape');
    viewer = await generate(page, 'Transaction report');
    text = await page.evaluate(() => document.querySelector('.report-print-root').innerText);
    for (const secret of ['Bond paper', 'Alumni donation', 'Pledge not received', 'Tessa Treasurer', 'Tomas Treasurer', 'OR-R']) {
      assert.ok(!text.includes(secret), secret);
    }
    assert.ok(text.includes('Ada Advisor'), 'the responsible account is the Advisor');
    assert.ok(fake.requests.every((line) => !line.includes('/students/')), 'the Advisor never searches students');
    assert.equal(fake.posts.length, 0);
  }, REPORTS);
});

test('errors: an oversized report must be narrowed, a refusal is explained, and nothing private is shown', async () => {
  const tooMany = { status: 400, body: { error: { code: 'validation_failed', reason: 'report_too_many_rows', message: PRIVATE,
    fields: { report: ['too_many_rows'] } } } };
  for (const [failure, expected] of [[tooMany, 'more than 1,500 records'], [{ status: 403, body: { error: { code: 'access_denied', message: PRIVATE } } }, /permission|access|allowed/i]]) {
    const fake = server({ failure });
    await scene(fake.handle, async (page) => {
      const form = await openReport(page, 'Collection report');
      await form.getByRole('button', { name: 'Generate report' }).click();
      const alert = page.getByRole('alert').first();
      await alert.waitFor();
      const message = await alert.innerText();
      if (expected instanceof RegExp) assert.match(message, expected); else assert.ok(message.includes(expected), message);
      assert.equal(await page.getByRole('dialog').count(), 0);
      assert.ok(!(await page.content()).includes(PRIVATE));
    }, REPORTS);
  }
  const fake = server();
  await scene(fake.handle, async (page) => {
    const form = await openReport(page, 'Collection report');
    await form.getByLabel('From (optional)').fill('2026-09-01');
    await form.getByLabel('To (optional)').fill('2026-08-01');
    await form.getByRole('button', { name: 'Generate report' }).click();
    await form.getByText('The end date must be on or after the start date.').waitFor();
    assert.equal(await page.evaluate(() => document.activeElement?.getAttribute('type')), 'date');
    assert.equal(fake.served.collection, undefined, 'an invalid filter is not sent');
    const history = await openReport(page, 'Student payment history');
    await history.getByRole('button', { name: 'Generate report' }).click();
    await history.getByText('Find and choose a student.').waitFor();
    await history.getByLabel('Student').fill('Santos');
    await history.getByRole('button', { name: 'Find student' }).click();
    await history.getByLabel('Matching students').selectOption({ label: 'Juan Santos (WF0505-STU2)' });
    await history.getByRole('button', { name: 'Generate report' }).click();
    const viewer = page.getByRole('dialog', { name: /^Student payment history · All academic periods$/ });
    await viewer.getByRole('region', { name: 'Report preview' }).waitFor();
    assert.ok(fake.requests.some((line) => /reports\/student_history\/\?student_id=\d+$/.test(line)), fake.requests.join('\n'));
  }, REPORTS);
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
        // Park the pointer at the corner: after a resize the last click position may hover another control, and a colour
        // mid-transition is reported in oklab, which the contrast probe does not read.
        await page.mouse.move(0, 0);
        const where = `${label} ${theme} ${style} ${width}px`;
        await page.waitForFunction(() => !document.getAnimations().some((animation) => animation instanceof CSSTransition));
        await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), where);
        await extra(where);
        for (const { text, ratio } of await contrastReport(page, DASHBOARD_TEXT)) assert.ok(ratio >= 4.5, `${where} ${text}: ${ratio.toFixed(2)}`);
      }
    }
  }
}

test('six appearances and four widths: the report form and the viewer stay readable and the paper stays white', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await openReport(page, 'Collection report');
    await sweep(page, 'form');
    const viewer = await generate(page, 'Collection report');
    await sweep(page, 'viewer', async (where) => {
      assert.ok(await page.evaluate(() => {
        const dialog = document.querySelector('dialog.report-viewer');
        const sheet = dialog.querySelector('.rpt-page');
        const head = getComputedStyle(dialog.querySelector('.rpt-table thead th'));
        const cell = getComputedStyle(dialog.querySelector('.rpt-table tbody td'));
        const table = getComputedStyle(dialog.querySelector('.rpt-table'));
        return getComputedStyle(sheet).backgroundColor === 'rgb(255, 255, 255)' && getComputedStyle(sheet).color === 'rgb(0, 0, 0)'
          && head.backgroundColor === 'rgb(238, 238, 238)' && cell.color === 'rgb(0, 0, 0)' && table.backgroundColor === 'rgba(0, 0, 0, 0)'
          && dialog.getBoundingClientRect().right <= innerWidth + 0.5 && dialog.scrollWidth <= dialog.clientWidth + 1;
      }), `${where}: white paper with black text, inside the viewport`);
    });
    assert.equal(await viewer.getByRole('button', { name: 'Download PDF' }).isEnabled(), true);
  }, REPORTS);
});
