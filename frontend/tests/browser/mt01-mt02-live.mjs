// Invoked phase by phase by backend/scripts/verify_mt01_mt02_live.py, never a development server.
// Real browser -> Vite -> Django live server -> disposable MySQL. No API response is mocked: every
// interaction goes through the real UI or a real API request from the signed-in browser session.
// Prints one JSON line (the phase results) as its last output line.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { chromium } from 'playwright-core';

const backend = process.env.CTUG_ACR_BACKEND || '';
const database = process.env.CTUG_ACR_DATABASE || '';
const run = process.env.CTUG_ACR_RUN || '';
const phase = process.env.CTUG_ACR_PHASE || '';
const PASSWORD = process.env.CTUG_ACR_PASSWORD || '';
const DATA = JSON.parse(process.env.CTUG_ACR_DATA || '{}');
const EVIDENCE = process.env.CTUG_ACR_EVIDENCE || '';
assert.match(backend, /^http:\/\/127\.0\.0\.1:[0-9]+$/);
assert.match(database, /^test_ctug_registration_[0-9a-f]{16}$/);
assert.match(run, /^[0-9a-f]{32}$/);
const probe = await (await fetch(`${backend}/__acr__/probe/`)).json();
assert.deepEqual(probe, { database, run_id: run }); // fail closed unless this is the disposable database of this run

const ONBOARDING = '/api/v1/academic/onboarding/';
const ACCOUNTS = '/api/v1/admin/school-accounts/';
const CONFIRMATION = 'I confirm that my academic information and enrolled subject offerings are accurate and match my official enrolled subjects.';
const FLAGS = ['STUDENT_ONBOARDING', 'STUDENT_ONBOARDING_FINALIZATION', 'ACCOUNT_DIRECTORY'];
const SUBJECT_HEADERS = ['mis code', 'subject code', 'title / description', 'units', 'class section', 'instructor'];

const listener = createServer();
await new Promise((resolve) => listener.listen(0, '127.0.0.1', resolve));
const port = listener.address().port;
await new Promise((resolve) => listener.close(resolve));
const origin = `http://127.0.0.1:${port}`;
const viteEnv = { ...process.env, CTUG_API_TARGET: backend };
for (const flag of FLAGS) viteEnv[`VITE_WORKSPACE_${flag}_ENABLED`] = '1';
const server = spawn(process.execPath, ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', String(port), '--strictPort'],
  { env: viteEnv, windowsHide: true, stdio: 'ignore' });

const results = { phase };
let browser;
async function evidence(page, name, { at } = {}) {
  if (!EVIDENCE) return;
  mkdirSync(EVIDENCE, { recursive: true });
  await page.mouse.move(1, 1); // no hover styling in the capture
  await page.evaluate(() => {
    window.scrollTo({ top: 0, behavior: 'instant' });
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
  });
  await page.waitForFunction(() => document.getAnimations().length === 0); // settled colours, never mid-transition
  let fullPage = true;
  if (at) { // a viewport capture starting at one panel, just below the fixed dashboard header
    await at.evaluate((el) => {
      const header = document.querySelector('header');
      window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - (header ? header.offsetHeight : 0) - 12, behavior: 'instant' });
    });
    fullPage = false;
  }
  await page.screenshot({ path: join(EVIDENCE, `${name}.jpg`), type: 'jpeg', quality: 75, fullPage });
}
async function session(schoolId) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 } });
  const page = await context.newPage();
  page.setDefaultTimeout(20000);
  page.setDefaultNavigationTimeout(30000);
  page.on('response', (reply) => {
    if (reply.status() === 429) process.stderr.write(`Rate limited during ${phase}: ${new URL(reply.url()).pathname}\n`);
  });
  await page.route('**/*', (route) => (new URL(route.request().url()).origin === origin ? route.continue() : route.abort()));
  await page.goto(`${origin}/`);
  await page.getByLabel('CTU-G ID', { exact: true }).fill(schoolId);
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign In', exact: true }).last().click();
  await page.waitForURL(/\/dashboard/);
  return { context, page };
}
async function api(page, method, path) {
  return page.evaluate(async ({ method: m, path: p }) => {
    const reply = await fetch(p, { method: m, credentials: 'same-origin', headers: { Accept: 'application/json' } });
    let body = null;
    try { body = await reply.json(); } catch { /* status only */ }
    return { status: reply.status, body };
  }, { method, path });
}
async function lower(table) {
  await table.getByRole('columnheader').first().waitFor(); // tables render after their data arrives
  return (await table.getByRole('columnheader').allInnerTexts()).map((h) => h.trim().toLowerCase());
}
const main = (page) => page.locator('main').innerText();
async function rowOf(table, schoolId) {
  const row = table.getByRole('row').filter({ hasText: schoolId });
  await row.waitFor();
  return row.innerText();
}

// ---- Account Directory (School Admin) ----------------------------------------------------------------------
async function directory(page) {
  await page.goto(`${origin}/dashboard?view=account-directory`);
  const tabs = page.getByRole('tablist', { name: 'Account categories' });
  await tabs.waitFor();
  assert.deepEqual(await tabs.getByRole('tab').allInnerTexts(), ['Student', 'Instructor']); // only these two buttons
  const students = page.getByRole('table', { name: 'Student accounts' });
  await students.waitFor();
  assert.deepEqual(await lower(students), ['ctu-g id', 'full name', 'class section', 'roles', 'status', 'actions']);
  return { tabs, students };
}

async function adminBeforePhase() {
  const { page, context } = await session(DATA.accounts.admin);
  const { tabs, students } = await directory(page);
  const returning = await rowOf(students, DATA.accounts.returning);
  assert.ok(returning.includes('Ana Returning') && returning.includes('Not enrolled') && returning.includes('Active'), returning);
  const irregular = await rowOf(students, DATA.accounts.irregular);
  assert.ok(irregular.includes('Enrolled · no class section'), irregular); // finalized without a Class Section
  const firstTime = await rowOf(students, DATA.accounts.first_time);
  assert.ok(firstTime.includes('Student, Treasurer') && firstTime.includes('Not enrolled'), firstTime); // every assigned role
  // MT-02.01: administrators are listed under the Student/Instructor roles they hold; this Admin-only reviewer holds neither.
  assert.ok(!(await students.innerText()).includes(DATA.accounts.admin));
  const text = await main(page);
  assert.ok(text.includes('First semester, S.Y. 2026–2027'), 'Class Section source semester');
  assert.ok(text.includes('2 eligible accounts hold neither the Student nor the Instructor role'), 'Treasurer-only and Admin-only accounts counted');
  await evidence(page, 'mt02-01-student-table', { at: page.getByRole('heading', { name: 'School accounts' }) });
  await tabs.getByRole('tab', { name: 'Instructor' }).click();
  const instructors = page.getByRole('table', { name: 'Instructor accounts' });
  await instructors.waitFor();
  assert.deepEqual(await lower(instructors), ['ctu-g id', 'full name', 'roles', 'status', 'actions']);
  assert.ok((await rowOf(instructors, DATA.accounts.instructor2)).includes('Instructor, Org Moderator')); // a custom role
  assert.ok((await rowOf(instructors, DATA.accounts.instructor)).includes('Maria Santos'));
  assert.ok(!(await instructors.innerText()).includes(DATA.accounts.returning));
  await evidence(page, 'mt02-02-instructor-table', { at: page.getByRole('heading', { name: 'School accounts' }) });
  const own = await api(page, 'GET', `${ONBOARDING}my-enrollments/`);
  assert.equal(own.status, 403); // a School Admin has no Student enrollment history
  const unknown = await api(page, 'GET', `${ACCOUNTS}?category=admin`);
  assert.equal(unknown.status, 400);
  results.admin_enrollment_history = own.status;
  await context.close();
}

async function adminAfterPhase() {
  const { page, context } = await session(DATA.accounts.admin);
  const { students } = await directory(page);
  assert.ok((await rowOf(students, DATA.accounts.returning)).includes('BSIT - 2A')); // reflects the completed verification
  await page.getByLabel('Search CTU-G ID, name or class section').fill('BSIT - 2A');
  await page.getByRole('button', { name: 'Apply filters' }).click();
  await page.waitForFunction(() => document.querySelectorAll('table tbody tr').length === 1);
  const rows = await students.getByRole('row').allInnerTexts();
  assert.equal(rows.length, 2);
  assert.ok(rows[1].includes(DATA.accounts.returning), rows[1]);
  await evidence(page, 'mt02-03-class-section-search', { at: page.getByRole('heading', { name: 'School accounts' }) });
  await page.getByRole('link', { name: `View account for CTU-G ID ${DATA.accounts.returning}` }).click();
  await page.getByRole('heading', { name: 'Account information', level: 3 }).waitFor(); // existing detail
  results.searched_rows = rows.length - 1;
  await context.close();
}

// ---- Enrollment Verification (Students) ---------------------------------------------------------------------
async function choose(select, text) {
  const value = await select.locator('option').filter({ hasText: text }).first().getAttribute('value');
  await select.selectOption(value);
}

async function studentsPhase() {
  // A first-time Student with verified newcomer evidence: the four steps, no School Year history.
  const first = await session(DATA.accounts.first_time);
  await first.page.goto(`${origin}/dashboard?view=semester-onboarding`);
  await first.page.getByRole('heading', { name: 'Step 1: Student classification' }).waitFor();
  assert.equal(await first.page.getByRole('tablist', { name: 'School years' }).count(), 0);
  await first.context.close();

  const { page, context } = await session(DATA.accounts.returning);
  await page.getByRole('heading', { name: 'Enrollment verification for the active semester' }).waitFor();
  assert.equal(new URL(page.url()).search, '?view=semester-onboarding'); // routed to the existing shell view
  await page.getByRole('heading', { name: 'Step 1: Student classification' }).waitFor();
  await page.getByRole('link', { name: 'Enrollment verification' }).first().waitFor(); // the existing sidebar item
  assert.equal(await page.getByRole('tablist', { name: 'School years' }).count(), 0); // hidden before completion
  const early = await api(page, 'GET', `${ONBOARDING}my-enrollments/`);
  assert.deepEqual([early.status, early.body.error.code, early.body.error.state], [409, 'onboarding_required', 'onboarding']);
  await evidence(page, 'mt01-01-before-completion');
  assert.equal((await api(page, 'GET', `${ACCOUNTS}?category=student`)).status, 403); // never the Account Directory
  assert.equal((await api(page, 'GET', `${ONBOARDING}my-enrollments/?student_account_id=${DATA.returning_id}`)).status, 400);

  await page.getByRole('radio', { name: /^Regular student/ }).check();
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 2: Academic information' }).waitFor();
  await choose(page.getByLabel('Course *', { exact: true }), 'BSIT ·');
  await page.getByLabel('Year level *', { exact: true }).selectOption('2');
  await choose(page.getByLabel('Section *', { exact: true }), 'BSIT - 2A');
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 3: Enrolled subjects' }).waitFor();
  assert.deepEqual(await lower(page.getByRole('table', { name: 'Prescribed subject offerings' })), SUBJECT_HEADERS);
  assert.equal(await page.getByRole('checkbox').count(), 0); // Regular: review and confirm only
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 4: Review and submit' }).waitFor();
  assert.deepEqual(await lower(page.getByRole('table', { name: /Enrolled subject offerings/ })), SUBJECT_HEADERS);
  await page.getByLabel(CONFIRMATION).check();
  await page.getByRole('button', { name: 'Confirm and submit' }).click();
  await page.getByRole('heading', { name: 'Enrollment verification completed' }).waitFor();

  const tabs = page.getByRole('tablist', { name: 'School years' });
  await tabs.waitFor();
  assert.deepEqual(await tabs.getByRole('tab').allInnerTexts(), ['S.Y. 2025–2026', 'S.Y. 2026–2027']);
  assert.equal(await tabs.getByRole('tab', { selected: true }).innerText(), 'S.Y. 2026–2027');
  const current = page.getByRole('tabpanel', { name: 'S.Y. 2026–2027' });
  const now = await current.innerText();
  for (const expected of ['First semester', 'BSIT - 2A', 'Regular', 'Verified', 'Confirmed by you', DATA.codes.current, 'IT 201', '3.0', 'Maria Santos',
    'Enrolled subjects: 1', 'Total units: 3.0 units', 'Second semester', 'Not enrolled']) assert.ok(now.includes(expected), expected);
  assert.deepEqual(await lower(current.getByRole('table')), SUBJECT_HEADERS);
  await evidence(page, 'mt01-02-after-completion', { at: page.getByRole('heading', { name: 'Enrollment records' }) });
  await tabs.getByRole('tab', { name: 'S.Y. 2025–2026' }).click();
  const older = await page.getByRole('tabpanel', { name: 'S.Y. 2025–2026' }).innerText();
  for (const expected of ['First semester', 'Second semester', 'BSIT - 1A', 'BSIT - 1B', 'No class section (Irregular)', 'Irregular',
    ...DATA.codes.older, 'Jose Reyes', 'Total units: 6.0 units']) assert.ok(older.includes(expected), expected);
  assert.ok(!older.includes('Not enrolled') && !older.includes('BSIT - 2A')); // that year's own values
  await evidence(page, 'mt01-03-school-year-switched', { at: page.getByRole('heading', { name: 'Enrollment records' }) });
  await page.reload(); // a later visit: the records again, without the one-time completion summary
  await page.getByRole('tablist', { name: 'School years' }).waitFor();
  assert.equal(await page.getByRole('heading', { name: 'Enrollment verification completed' }).count(), 0);
  assert.equal(await page.getByRole('heading', { name: /^Step / }).count(), 0);
  const history = await api(page, 'GET', `${ONBOARDING}my-enrollments/`);
  assert.equal(history.status, 200);
  results.school_years = history.body.school_years.map((y) => y.label);
  results.enrolled_semesters = history.body.school_years.flatMap((y) => y.semesters).filter((s) => s.enrollment).length;
  await context.close();
}

async function idlePhase() {
  const student = await session(DATA.accounts.returning);
  await student.page.goto(`${origin}/dashboard?view=semester-onboarding`);
  await student.page.getByRole('heading', { name: 'No active semester' }).waitFor();
  const tabs = student.page.getByRole('tablist', { name: 'School years' });
  await tabs.waitFor(); // completed history stays readable (read only)
  assert.deepEqual(await tabs.getByRole('tab').allInnerTexts(), ['S.Y. 2025–2026', 'S.Y. 2026–2027']);
  assert.equal(await student.page.getByRole('heading', { name: /^Step / }).count(), 0);
  await evidence(student.page, 'mt01-04-no-active-semester');
  await student.context.close();
  const admin = await session(DATA.accounts.admin);
  const { students } = await directory(admin.page);
  assert.ok((await main(admin.page)).includes('No semester is active, so no current Class Section is shown.'));
  assert.ok((await rowOf(students, DATA.accounts.returning)).includes('No active semester')); // never the previous section
  assert.ok(!(await students.innerText()).includes('BSIT - 2A'));
  results.idle = 'history_readable';
  await admin.context.close();
}

async function reactivatedPhase() {
  const { page, context } = await session(DATA.accounts.returning);
  await page.goto(`${origin}/dashboard?view=semester-onboarding`);
  await page.getByRole('tablist', { name: 'School years' }).waitFor(); // no second verification after reactivation
  assert.equal(await page.getByRole('heading', { name: /^Step / }).count(), 0);
  assert.ok((await main(page)).includes('is complete.'));
  results.reactivated = 'completed';
  await context.close();
}

async function newSemesterPhase() {
  const student = await session(DATA.accounts.returning);
  await student.page.getByRole('heading', { name: 'Step 1: Student classification' }).waitFor(); // verification required again
  assert.equal(await student.page.getByRole('tablist', { name: 'School years' }).count(), 0);
  assert.ok((await main(student.page)).includes('Second semester'));
  const refused = await api(student.page, 'GET', `${ONBOARDING}my-enrollments/`);
  assert.deepEqual([refused.status, refused.body.error.code], [409, 'onboarding_required']);
  await evidence(student.page, 'mt01-05-new-semester');
  await student.context.close();
  const admin = await session(DATA.accounts.admin);
  const { students } = await directory(admin.page);
  assert.ok((await main(admin.page)).includes('Second semester, S.Y. 2026–2027'));
  assert.ok((await rowOf(students, DATA.accounts.returning)).includes('Not enrolled')); // no earlier section shown as current
  results.new_semester = 'verification_required';
  await admin.context.close();
}

try {
  const deadline = Date.now() + 40000;
  while (true) {
    try { if ((await fetch(origin)).ok) break; } catch { /* Startup observation only. */ }
    if (Date.now() >= deadline || server.exitCode !== null) throw new Error('Isolated Vite server did not start.');
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  browser = await chromium.launch({ headless: true,
    ...(process.env.PLAYWRIGHT_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH }
      : { channel: process.env.CTUG_TEST_BROWSER_CHANNEL || (process.platform === 'win32' ? 'msedge' : 'chromium') }) });
  const phases = { 'admin-before': adminBeforePhase, students: studentsPhase, 'admin-after': adminAfterPhase, idle: idlePhase,
    reactivated: reactivatedPhase, 'new-semester': newSemesterPhase };
  assert.ok(phases[phase], `unknown phase ${phase}`);
  await phases[phase]();
  console.log(JSON.stringify(results));
} finally {
  if (browser) await browser.close();
  server.kill();
}
