// Invoked phase by phase by backend/scripts/verify_academic_onboarding_live.py, never a development server.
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

const CONFIG = '/api/v1/academic/config/';
const ONBOARDING = '/api/v1/academic/onboarding/';
const TEACHING = '/api/v1/academic/teaching/';
const CONFIRMATION = 'I confirm that my academic information and enrolled subject offerings are accurate and match my official enrolled subjects.';
const SY = '2026–2027';
const FLAGS = ['ACADEMIC_PERIODS', 'ACADEMIC_CATALOGUE', 'ACADEMIC_CONFIGURATION', 'ACADEMIC_CURRICULUM_WRITES',
  'ACADEMIC_TEACHING_ASSIGNMENTS', 'ACADEMIC_PERIOD_TRANSITIONS', 'SEMESTER_FEE_CONFIGURATION', 'SEMESTER_FEE_APPROVAL',
  'STUDENT_ONBOARDING', 'STUDENT_ONBOARDING_FINALIZATION', 'INSTRUCTOR_CLASS_LISTS'];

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
async function evidence(page, name, { fullPage = true, region, at } = {}) {
  if (!EVIDENCE) return;
  mkdirSync(EVIDENCE, { recursive: true });
  // Top of the page, nothing focused: fixed headers and the skip link are captured where a person sees them.
  await page.evaluate(() => {
    window.scrollTo({ top: 0, behavior: 'instant' });
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
  });
  if (at) { // a viewport capture starting at one panel, just below the fixed dashboard header
    await at.evaluate((el) => {
      const header = document.querySelector('header');
      window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - (header ? header.offsetHeight : 0) - 12, behavior: 'instant' });
    });
    fullPage = false;
  }
  const options = { path: join(EVIDENCE, `${name}.jpg`), type: 'jpeg', quality: 75 };
  if (region) await region.screenshot(options);
  else await page.screenshot({ ...options, fullPage });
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
/** A real API request from the signed-in browser session (fresh CSRF token, sent once). */
async function api(page, method, path, body) {
  return page.evaluate(async ({ method: m, path: p, body: b }) => {
    const token = (await (await fetch('/api/v1/auth/csrf/', { credentials: 'same-origin' })).json()).csrfToken;
    const response = await fetch(p, { method: m, credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token }, body: b === undefined ? undefined : JSON.stringify(b) });
    let json = null;
    try { json = await response.json(); } catch { /* no body */ }
    return { status: response.status, body: json };
  }, { method, path, body });
}
const tab = async (page, name) => {
  await page.getByRole('tab', { name }).click();
  await page.getByRole('heading', { level: 2, name }).waitFor();
};
async function optionValue(select, prefix) {
  // Options load asynchronously from the real API: wait until the wanted one exists.
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    const value = await select.locator('option').evaluateAll((os, p) => os.find((o) => o.value && (!p || o.textContent.startsWith(p)))?.value,
      prefix);
    if (value) return value;
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  throw new Error(`no option ${prefix || '(any)'}`);
}
async function chooseFirst(select) { await select.selectOption(await optionValue(select, '')); }
async function chooseText(select, prefix) { await select.selectOption(await optionValue(select, prefix)); }
const main = (page) => page.locator('main').innerText();
const ASSIGN = 'Instructor subject assignments';
const TABS = ['Courses', 'Subjects', 'Class sections', 'Curriculum', ASSIGN];
// MT-05: the MIS code belongs to each CLASS. The same reusable Subject has its own code in every class section.
const CLASS_CODES = {
  'BSIT - 1A': { 'CC 101': '010021', 'CC 102': '010022', 'CC 102L': '010023', 'GE 01': '010024', 'NSTP 1': '010025' },
  'BSIT - 1B': { 'CC 101': '010031', 'CC 102': '010032', 'CC 102L': '010033', 'GE 01': '010034', 'NSTP 1': '010035' },
  'BSIT - 1C': { 'CC 101': '0aB-41', 'CC 102': '010042', 'CC 102L': '010043', 'GE 01': '010044' }, // NSTP 1 stays unassigned
};
const PRESCRIBED = CLASS_CODES['BSIT - 1A'];

// ---- Phase: School Admin configuration ---------------------------------------------------------------------
async function adminPhase() {
  const { page } = await session(DATA.accounts.admin);
  await page.goto(`${origin}/dashboard?view=academic-references`);
  await page.getByRole('tablist', { name: 'Academic configuration' }).waitFor();

  // Courses: create and edit.
  await tab(page, 'Courses');
  await page.getByLabel('Course code', { exact: true }).fill('bsit');
  await page.getByLabel('Course name', { exact: true }).fill('Bachelor of Science in IT');
  await page.getByRole('button', { name: 'Add course' }).click();
  await page.getByText('BSIT was added. This change is audited.').waitFor();
  await page.getByRole('row', { name: /BSIT/ }).getByRole('button', { name: /^Edit/ }).click();
  await page.getByRole('dialog').getByLabel('Course name', { exact: true }).fill('Bachelor of Science in Information Technology');
  await page.getByRole('dialog').getByRole('button', { name: 'Save changes' }).click();
  await page.getByText('BSIT was updated. This change is audited.').waitFor();
  await evidence(page, 'live-01-courses');

  // Subjects (AC-V06, MT-05): reusable definitions with one decimal Units input and NO MIS code.
  await tab(page, 'Subjects');
  await page.getByText(/MIS codes belong to each class and are entered in Instructor Subject Assignments/).waitFor();
  assert.equal(await page.getByLabel('MIS code', { exact: true }).count(), 0);
  const code = page.getByLabel('Subject code', { exact: true });
  const title = page.getByLabel('Title / Description', { exact: true });
  const units = page.getByLabel('Units', { exact: true });
  assert.deepEqual(await units.evaluate((el) => [el.tagName, el.type, el.min, el.max, el.step]), ['INPUT', 'number', '0', '30', '0.1']);
  assert.equal(await page.getByLabel('Lecture units').count() + await page.getByLabel('Laboratory units').count(), 0);
  const add = async (subjectCode, subjectTitle, value, shot) => {
    await code.fill(subjectCode); await title.fill(subjectTitle);
    await units.fill(value ?? '');
    if (shot) await evidence(page, shot);
    await page.getByRole('button', { name: 'Add subject' }).click();
    await page.getByText(`${subjectCode} was added. This change is audited.`).waitFor();
  };
  await code.fill('CC 101'); await title.fill('Introduction to Computing');
  await units.fill('3.25');
  await page.getByRole('button', { name: 'Add subject' }).click();
  await page.getByText('Use at most one decimal place, for example 1.5.').waitFor();
  await units.fill('-1');
  await page.getByRole('button', { name: 'Add subject' }).click();
  await page.getByText('Enter a value from 0 to 30.').waitFor();
  await units.fill('30.1');
  await page.getByRole('button', { name: 'Add subject' }).click();
  await page.getByText('Enter a value from 0 to 30.').waitFor();
  await evidence(page, 'live-02a-subject-invalid-units');
  await add('CC 101', 'Introduction to Computing', '3', 'live-ac-v06-subject-form');
  await add('CC 102', 'Computer Programming 1', '3', 'live-ac-v01-subject-form');
  await add('CC 102L', 'Computer Programming 1 Laboratory', '1', null);
  await add('GE 01', 'Understanding the Self', '1.5', null);
  await add('NSTP 1', 'National Service Training Program 1', null, 'live-02d-subject-no-units');
  await add('CC 103', 'Computer Programming 2', '3', null);
  await add('GE 00', 'Orientation', '0'); // a recorded 0.0, distinct from NSTP 1's NULL
  const withMis = await api(page, 'POST', `${CONFIG}subjects/`, { code: 'MIS 1', title: 'Subject with a MIS code', mis_code: 'GT61' });
  assert.equal(withMis.status, 400); // MT-05: a Subject never takes a MIS code
  const retired = await api(page, 'POST', `${CONFIG}subjects/`, { code: 'BOTH 1', title: 'Both', lecture_units: '3', lab_units: '1' });
  assert.equal(retired.status, 400); // the classified unit fields no longer exist
  const precise = await api(page, 'POST', `${CONFIG}subjects/`, { code: 'PREC 1', title: 'Precise', units: '3.15' });
  assert.deepEqual([precise.status, precise.body.error.fields.units], [400, ['Use at most one decimal place, for example 1.5.']]);
  const large = await api(page, 'POST', `${CONFIG}subjects/`, { code: 'PREC 2', title: 'Too large', units: '30.5' });
  assert.deepEqual([large.status, large.body.error.fields.units], [400, ['Enter a value from 0 to 30.']]);
  const unitsTable = page.getByRole('table', { name: 'Subjects' });
  assert.deepEqual(await unitsTable.locator('thead th').allTextContents(),
    ['Subject code', 'Title / Description', 'Units', 'Status', 'Actions']);
  const unitCell = async (name) => (await unitsTable.getByRole('row', { name: new RegExp(name) }).locator('td').nth(2).textContent()).trim();
  assert.deepEqual([await unitCell('CC 101'), await unitCell('GE 01'), await unitCell('GE 00'), await unitCell('NSTP 1')],
    ['3.0', '1.5', '0.0', '—']);
  await evidence(page, 'live-ac-v06-subject-table', { region: page.getByRole('region', { name: 'Subjects', exact: true }) });
  await evidence(page, 'live-02e-subjects');
  const subjectSearch = page.getByLabel('Search subject code or description');
  await subjectSearch.fill('computing');
  const subjectTable = page.getByRole('table', { name: 'Subjects' });
  await subjectTable.getByRole('cell', { name: 'CC 101', exact: true }).waitFor();
  assert.equal((await api(page, 'GET', `${CONFIG}subjects/?q=CC%20101`)).body.results.every((s) => !('mis_code' in s)), true);
  await page.getByText('1 record', { exact: true }).waitFor();
  await evidence(page, 'live-ac-v01-subject-table', { region: page.getByRole('region', { name: 'Subjects', exact: true }) });

  // Class sections A, B, C for BSIT year 1. Two have advisers and one starts unassigned.
  await tab(page, 'Class sections');
  const sectionForm = page.getByRole('region', { name: 'Add a class section' });
  const sectionTable = page.getByRole('table', { name: 'Class sections' });
  const adviserSearchLabel = 'Search instructors by name or CTU-G ID';
  for (const letter of ['A', 'B', 'C']) {
    await chooseFirst(sectionForm.getByLabel('Course', { exact: true }));
    await sectionForm.getByLabel('Year level', { exact: true }).selectOption('1');
    await sectionForm.getByLabel('Section', { exact: true }).selectOption(letter);
    if (letter !== 'C') {
      await sectionForm.getByLabel(adviserSearchLabel).fill(letter === 'A' ? 'Santos' : 'Reyes');
      await chooseText(sectionForm.getByLabel('Adviser', { exact: true }), letter === 'A' ? 'Maria Santos' : 'Jose Reyes');
    }
    if (letter === 'A') await evidence(page, 'live-ac-v02-class-section-form', { fullPage: false });
    await sectionForm.getByRole('button', { name: 'Add class section' }).click();
    await page.getByText(`Class section BSIT - 1${letter} was added. This change is audited.`).waitFor();
  }
  await page.getByLabel('Search class sections (BSIT - 1A)').fill('BSIT - 1');
  await page.getByText('3 records', { exact: true }).waitFor();
  for (const [letter, label] of [['A', 'Maria Santos'], ['B', 'Jose Reyes'], ['C', 'Not assigned']]) {
    await sectionTable.getByRole('row', { name: new RegExp(`BSIT - 1${letter}`) }).getByRole('cell', { name: new RegExp(label) }).waitFor();
  }
  await evidence(page, 'live-ac-v02-class-section-table', { region: page.getByRole('region', { name: 'Class sections', exact: true }) });

  // Curriculum: both semesters required.
  await tab(page, 'Curriculum');
  await chooseText(page.getByLabel('Section', { exact: true }), 'BSIT - 1A');
  await page.getByLabel('Version label', { exact: true }).fill('BSIT Curriculum 2026');
  const first = page.getByRole('group', { name: /First semester subjects/ });
  const second = page.getByRole('group', { name: /Second semester subjects/ });
  for (const c of ['CC 101', 'CC 102', 'CC 102L', 'GE 01', 'NSTP 1']) {
    await first.getByLabel('Search subjects').fill(c);
    await first.getByRole('checkbox', { name: new RegExp(`^${c} ·`) }).check();
  }
  assert.equal(await page.getByRole('button', { name: 'Create curriculum' }).isDisabled(), true);
  await page.getByText('Add at least one Second semester subject to continue.').waitFor();
  await evidence(page, 'live-03a-curriculum-second-semester-missing');
  const empty = await api(page, 'POST', `${CONFIG}curricula/`, { section_id: 999999, label: 'X', first_term_subject_ids: [1],
    second_term_subject_ids: [] });
  assert.deepEqual([empty.status, empty.body.error.fields.second_term_subject_ids], [400, ['Choose at least one Second semester subject.']]);
  await second.getByLabel('Search subjects').fill('CC 103');
  await second.getByRole('checkbox', { name: /^CC 103 ·/ }).check();
  await page.getByText('First semester: 5 · Second semester: 1 ·').waitFor();
  await page.getByRole('button', { name: 'Create curriculum' }).click();
  await page.getByText(/BSIT Curriculum 2026 was created for BSIT year 1/).waitFor();
  await evidence(page, 'live-03b-curriculum-created');

  // AC-V03: Subject offerings are no longer a mini-feature.
  // UI-09: the module tablist also lists its sibling features (school years, organizational fee).
  const academicTabs = await page.getByRole('tablist', { name: 'Academic configuration', exact: true }).getByRole('tab').allTextContents();
  assert.deepEqual(academicTabs.filter((tab) => TABS.includes(tab)), TABS);
  assert.ok(!academicTabs.some((tab) => /offering/i.test(tab)), academicTabs.join(', '));
  await evidence(page, 'live-ac-v03-academic-configuration-tabs', { region: page.getByRole('tablist', { name: 'Academic configuration' }) });
  for (const removed of ['offerings/generate/', 'offerings/candidates/', 'offerings/preview/', 'offerings/curricula/']) {
    assert.equal((await api(page, 'POST', `${CONFIG}${removed}`, {})).status, 404, removed);
  }
  assert.equal((await api(page, 'POST', `${CONFIG}offerings/`, { semester_id: DATA.semester_id })).status, 405);

  // AC-V05 / MT-05 Instructor subject assignments: Subjects are assigned directly and every NEW class receives its
  // own MIS code in the same batch; no offering is created by hand and the reusable Subject keeps no MIS code.
  await tab(page, ASSIGN);
  await page.getByRole('heading', { name: 'Assign subjects' }).waitFor();
  const subjects = page.getByRole('group', { name: /^Subjects/ });
  const selectedTable = subjects.getByRole('table', { name: 'Selected subjects' });
  const misInput = (subjectCode) => selectedTable.getByLabel(`MIS code of the ${subjectCode} class`, { exact: true });
  const assignButton = page.getByRole('button', { name: 'Assign subjects', exact: true });
  const prepare = async (instructor, section, picks) => {
    await page.getByLabel('Search name or CTU-G ID').first().fill(instructor);
    await page.getByRole('radio', { name: new RegExp(instructor) }).check();
    await page.getByLabel('Search class section', { exact: true }).fill(section.replace('BSIT - ', ''));
    await chooseText(page.getByLabel('Class section', { exact: true }), section);
    await subjects.getByText('BSIT Curriculum 2026').waitFor();
    const search = subjects.getByLabel('Search subject code, title / description or class MIS code');
    for (const [query, subjectCode] of picks) {
      await search.fill(query); // subject code or title / description
      await subjects.getByRole('checkbox', { name: new RegExp(`^${subjectCode} ·.*New class: enter its MIS code`) }).check();
    }
    await search.fill('');
    assert.equal(await selectedTable.locator('tbody tr').count(), picks.length);
  };
  const fillCodes = async (section, picks, typed = {}) => {
    for (const [, subjectCode] of picks) await misInput(subjectCode).fill(typed[subjectCode] ?? CLASS_CODES[section][subjectCode]);
  };
  const submit = async (section, count) => {
    await assignButton.click();
    await page.getByRole('dialog').getByRole('button', { name: 'Assign subjects' }).click();
    await page.getByText(new RegExp(`${count} subjects were assigned to .* for ${section}\\.`)).waitFor();
  };
  const all = [['cc 101', 'CC 101'], ['cc 102', 'CC 102'], ['laboratory', 'CC 102L'], ['understanding the self', 'GE 01'],
    ['nstp', 'NSTP 1']];
  // 1A: every new class needs its code (refused locally, nothing sent), then each class gets its own code.
  await prepare(DATA.accounts.instructor, 'BSIT - 1A', all);
  assert.deepEqual(await selectedTable.locator('thead th').allTextContents(), ['Subject Code', 'Title / Description', 'Units', 'MIS Code', 'Action']);
  await assignButton.click();
  await page.getByRole('alert').filter({ hasText: 'Check the MIS code of each selected new class.' }).waitFor();
  assert.equal(await selectedTable.getByText('Enter the MIS code of this class.').count(), 5);
  await fillCodes('BSIT - 1A', all);
  const assignForm = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Assign subjects' }) });
  await evidence(page, 'live-ac-v05-assignment-form', { at: assignForm });
  await evidence(page, 'live-ac-v05-assignment-form-selected-subjects', { at: subjects.getByText('Selected subjects', { exact: true }) });
  await submit('BSIT - 1A', 5);
  // 1B: the same Subjects as other classes. A code already used by another class this semester is refused by the
  // server (nothing assigned); the corrected batch then succeeds.
  await prepare(DATA.accounts.instructor2, 'BSIT - 1B', all);
  await fillCodes('BSIT - 1B', all, { 'CC 101': '010021' }); // the BSIT - 1A class's code
  await assignButton.click();
  const confirm = page.getByRole('dialog');
  await confirm.getByRole('button', { name: 'Assign subjects' }).click();
  await confirm.getByText(/This MIS code is already used by another class this semester\./).waitFor();
  await evidence(page, 'live-mt05-class-code-already-used', { fullPage: false });
  await confirm.getByRole('button', { name: 'Cancel' }).click();
  await confirm.waitFor({ state: 'hidden' });
  await misInput('CC 101').fill(CLASS_CODES['BSIT - 1B']['CC 101']);
  await submit('BSIT - 1B', 5);
  // 1C: surrounding spaces are trimmed; the leading zero and letter case are stored exactly.
  await prepare(DATA.accounts.instructor2, 'BSIT - 1C', all.slice(0, 4)); // NSTP 1 of 1C stays unassigned
  await fillCodes('BSIT - 1C', all.slice(0, 4), { 'CC 101': ' 0aB-41 ' });
  await submit('BSIT - 1C', 4);
  const sections = (await api(page, 'GET', `${CONFIG}assignments/sections/?q=BSIT`)).body.results;
  const sectionId = (name) => sections.find((x) => x.name === name).section_id;
  const subjectId = async (code) => (await api(page, 'GET', `${CONFIG}subjects/?q=${encodeURIComponent(code)}`)).body.results
    .find((x) => x.code === code).subject_id;
  const yearId = (await api(page, 'GET', `${CONFIG}semesters/`)).body.results.find((x) => x.semester_id === DATA.semester_id).school_year_id;
  const body = { instructor_account_id: (await api(page, 'GET', `${CONFIG}instructors/?q=${DATA.accounts.instructor}`)).body.results[0].account_id,
    school_year_id: yearId, semester_id: DATA.semester_id, section_id: sectionId('BSIT - 1C') };
  const before = (await api(page, 'GET', `${CONFIG}assignments/subjects/?semester_id=${DATA.semester_id}`)).body.counts.total;
  const legacy = await api(page, 'POST', `${CONFIG}assignments/`, { instructor_account_id: body.instructor_account_id,
    semester_id: DATA.semester_id, offering_ids: [1] });
  assert.equal(legacy.status, 400); // Offering IDs are no longer accepted
  const nstp = await subjectId('NSTP 1');
  const retiredIds = await api(page, 'POST', `${CONFIG}assignments/`, { ...body, subject_ids: [nstp] });
  assert.equal(retiredIds.status, 400); // MT-05: every subject travels with the MIS code of its class
  const outside = await api(page, 'POST', `${CONFIG}assignments/`, { ...body, subjects: [{ subject_id: nstp, mis_code: '010045' },
    { subject_id: await subjectId('CC 103'), mis_code: '010046' }] });
  assert.deepEqual([outside.status, outside.body.error.reason, outside.body.error.details], [409, 'not_in_curriculum', ['CC 103']]);
  const taken = await api(page, 'POST', `${CONFIG}assignments/`, { ...body, subjects: [{ subject_id: nstp, mis_code: '010045' },
    { subject_id: await subjectId('CC 101'), mis_code: null }] });
  assert.deepEqual([taken.status, taken.body.error.reason, taken.body.error.details], [409, 'already_assigned', ['0aB-41']]);
  const missing = await api(page, 'POST', `${CONFIG}assignments/`, { ...body, subjects: [{ subject_id: nstp, mis_code: null }] });
  assert.deepEqual([missing.status, missing.body.error.reason, missing.body.error.details], [409, 'mis_code_missing', ['NSTP 1']]);
  const sameCode = await api(page, 'POST', `${CONFIG}assignments/`, { ...body, subjects: [{ subject_id: nstp, mis_code: '0AB-41' }] });
  assert.deepEqual([sameCode.status, sameCode.body.error.reason, sameCode.body.error.details], [409, 'mis_code_exists', ['0aB-41']]);
  const after = (await api(page, 'GET', `${CONFIG}assignments/subjects/?semester_id=${DATA.semester_id}`)).body.counts.total;
  assert.equal(after, before); // the refused requests left no class record or assignment behind (atomic)

  // The Instructor subject assignments table: Title / Description is its own column after Subject Code.
  const table = page.getByRole('table', { name: ASSIGN });
  await table.waitFor();
  assert.deepEqual(await table.locator('thead th').allTextContents(),
    ['Instructor', 'MIS Code', 'Subject Code', 'Title / Description', 'Class Section', 'Actions']);
  await page.getByText(/14\s*classes · 14\s*assigned ·\s*0\s*without an instructor/).waitFor();
  const firstRow = (await table.locator('tbody tr').first().locator('td').allTextContents()).map((t) => t.trim());
  assert.deepEqual(firstRow.slice(1, 5), ['010021', 'CC 101', 'Introduction to Computing', 'BSIT - 1A']);
  await evidence(page, 'live-ac-v05-assignment-table', { at: table.locator('xpath=ancestor::section[1]') });
  const tableSearch = page.getByLabel('Search MIS code, subject, title or instructor');
  await tableSearch.fill('010031'); // a class MIS code finds exactly that class
  await page.getByText(/1\s*classes · 1\s*assigned/).waitFor();
  assert.deepEqual((await table.locator('tbody tr').first().locator('td').allTextContents()).map((t) => t.trim()).slice(1, 5),
    ['010031', 'CC 101', 'Introduction to Computing', 'BSIT - 1B']);
  await evidence(page, 'live-ac-v05-assignment-table-mis-search', { at: table.locator('xpath=ancestor::section[1]') });
  await tableSearch.fill('cc 101'); // the same Subject in three class sections, each with its own code
  await page.getByText(/3\s*classes · 3\s*assigned/).waitFor();
  const cc101 = await Promise.all((await table.locator('tbody tr').all()).map(async (r) => (await r.locator('td').nth(1).textContent()).trim()));
  assert.deepEqual(cc101.sort(), ['010021', '010031', '0aB-41']);
  await evidence(page, 'live-mt05-same-subject-class-codes', { at: table.locator('xpath=ancestor::section[1]') });
  await tableSearch.fill('laboratory');
  await page.getByText(/3\s*classes · 3\s*assigned/).waitFor();
  await tableSearch.fill('');
  results.assignment_rows = after;
}

async function activationPhase() {
  const { page } = await session(DATA.accounts.admin);
  await page.goto(`${origin}/dashboard?view=academic-references`);

  // Edit metadata on referenced definitions while the existing historical fields stay protected.
  // MT-05: a Subject has no MIS code to edit; the code of each class is kept on the class record.
  await tab(page, 'Subjects');
  const subjectTable = page.getByRole('table', { name: 'Subjects' });
  await subjectTable.getByRole('button', { name: 'Edit CC 103', exact: true }).click();
  const subjectEdit = page.getByRole('dialog');
  await subjectEdit.getByLabel('Title / Description', { exact: true }).waitFor();
  assert.equal(await subjectEdit.getByLabel('MIS code', { exact: true }).count(), 0);
  assert.equal(await subjectEdit.getByLabel('Subject code', { exact: true }).isDisabled(), true);
  await evidence(page, 'live-ac-v01-subject-edit', { fullPage: false });
  await subjectEdit.getByRole('button', { name: 'Cancel' }).click();
  await subjectEdit.waitFor({ state: 'hidden' });
  const cc103 = (await api(page, 'GET', `${CONFIG}subjects/?q=CC%20103`)).body.results[0];
  const subjectMis = await api(page, 'POST', `${CONFIG}subjects/${cc103.subject_id}/`, { mis_code: '00aB-13', expected_version: cc103.version });
  assert.equal(subjectMis.status, 400); // the server refuses a Subject MIS code too

  // MT-05: an unreferenced class's MIS code is corrected on that class alone (another class's code is refused).
  await tab(page, ASSIGN);
  const assignTable = page.getByRole('table', { name: ASSIGN });
  await assignTable.waitFor();
  await assignTable.getByRole('row', { name: /010043/ }).getByRole('button', { name: /^Correct MIS code/ }).click();
  const misDialog = page.getByRole('dialog', { name: 'Correct the MIS code of this class?' });
  const misField = misDialog.getByLabel('MIS code', { exact: true });
  assert.equal(await misField.inputValue(), '010043');
  await misField.fill('010033'); // the BSIT - 1B laboratory class
  await misDialog.getByRole('button', { name: 'Save MIS code' }).click();
  await misDialog.getByText(/This MIS code is already used by another class this semester\./).waitFor();
  await misField.fill(' 0Lb-43 ');
  await evidence(page, 'live-mt05-correct-class-mis-code', { fullPage: false });
  await misDialog.getByRole('button', { name: 'Save MIS code' }).click();
  await misDialog.waitFor({ state: 'hidden' });
  await assignTable.getByRole('cell', { name: '0Lb-43', exact: true }).waitFor();
  const corrected = (await api(page, 'GET', `${CONFIG}assignments/subjects/?semester_id=${DATA.semester_id}`)).body.results
    .find((o) => o.mis_code === '0Lb-43');
  const staleCode = await api(page, 'POST', `${CONFIG}offerings/${corrected.offering_id}/mis-code/`, { mis_code: '010043', expected_mis_code: '010043' });
  assert.deepEqual([staleCode.status, staleCode.body.error.reason], [409, 'assignment_changed']); // based on a code no longer recorded

  await tab(page, 'Class sections');
  const sectionTable = page.getByRole('table', { name: 'Class sections' });
  for (const [letter, before, after, id] of [['A', 'Maria Santos', 'Jose Reyes', DATA.accounts.instructor2],
    ['B', 'Jose Reyes', 'Not assigned', null]]) {
    const name = `BSIT - 1${letter}`;
    const row = sectionTable.getByRole('row', { name: new RegExp(name) });
    await row.getByRole('button', { name: `Edit ${name}`, exact: true }).click();
    const dialog = page.getByRole('dialog', { name: `Edit class section ${name}` });
    const select = dialog.getByLabel('Adviser', { exact: true });
    assert.match(await select.locator('option:checked').textContent(), new RegExp(before));
    assert.equal(await dialog.getByLabel('Section', { exact: true }).isDisabled(), true);
    if (id) {
      await dialog.getByLabel('Search instructors by name or CTU-G ID').fill(id);
      await chooseText(select, after);
      await evidence(page, 'live-ac-v02-class-section-edit', { fullPage: false });
    } else {
      await select.selectOption('');
    }
    await dialog.getByRole('button', { name: 'Save changes' }).click();
    await row.getByRole('cell', { name: new RegExp(after) }).waitFor();
  }
  results.mt05_corrected_class_mis_code = '0Lb-43';
  results.ac_v02_adviser_changed_and_cleared = true;

  // Academic readiness (retained inside Instructor subject assignments).
  await tab(page, ASSIGN);
  const readiness = page.getByRole('table', { name: 'Academic readiness by class section' });
  await readiness.waitFor();
  const cells = async (name) => (await readiness.getByRole('row', { name: new RegExp(name) }).locator('td').allTextContents()).map((t) => t.trim());
  assert.deepEqual((await cells('BSIT - 1A')).slice(0, 3), ['5', '5', '5']);
  assert.match((await cells('BSIT - 1A'))[3], /Ready/);
  assert.deepEqual((await cells('BSIT - 1C')).slice(0, 3), ['5', '4', '4']);
  assert.match((await cells('BSIT - 1C'))[3], /Incomplete.*Subjects not yet assigned to an instructor: NSTP 1/s);
  await page.getByText(/This semester cannot be activated yet/).waitFor(); // dates and fee are still missing
  await evidence(page, 'live-06a-readiness-before-activation');
  const readinessPager = page.getByRole('navigation', { name: 'Academic readiness pages' });
  const summary = page.getByText(/2 ready · 1 incomplete · 48 not configured, of 51 active class sections assessed/);
  await summary.waitFor();
  assert.equal(await readiness.locator('tbody tr').count(), 50);
  await readinessPager.getByRole('button', { name: 'Next' }).click();
  await readinessPager.getByText('51 records · page 2').waitFor();
  await summary.waitFor();
  assert.equal(await readiness.locator('tbody tr').count(), 1);
  assert.equal(await readinessPager.getByRole('button', { name: 'Next' }).isDisabled(), true);
  await evidence(page, 'live-06d-readiness-second-page');
  await readinessPager.getByRole('button', { name: 'Previous' }).click();
  await readinessPager.getByText('51 records · page 1').waitFor();
  await summary.waitFor();
  results.readiness = { assessed: 51, ready: 2, incomplete: 1, not_configured: 48, pages: 2 };

  // Semester fee (existing WF-07 functionality) and activation (existing WF-11.01 lifecycle).
  await page.goto(`${origin}/dashboard?view=semester-fees`);
  await page.getByLabel('Full organizational fee (PHP)').fill('1500.00');
  await page.getByRole('button', { name: 'Save draft' }).click();
  await page.getByRole('button', { name: 'Review approval' }).click();
  const approval = page.getByRole('dialog');
  for (const box of await approval.getByRole('checkbox').all()) if (await box.isEnabled()) await box.check();
  await approval.getByRole('button', { name: 'Approve fee' }).click();
  await approval.waitFor({ state: 'detached' });
  await page.getByText(/Approved full fee/).waitFor();
  await evidence(page, 'live-06b-semester-fee');
  await page.goto(`${origin}/dashboard?view=school-periods`);
  await page.getByRole('button', { name: `Edit dates for First semester, S.Y. ${SY}` }).click();
  await page.getByLabel('Start date').fill('2026-08-10');
  await page.getByLabel('End date').fill('2026-12-18');
  await page.getByRole('button', { name: 'Save dates' }).click();
  await page.getByRole('button', { name: `Review activation for First semester, S.Y. ${SY}` }).click();
  const activation = page.getByRole('dialog');
  const warned = activation.getByLabel('I reviewed these warnings');
  if (await warned.count()) await warned.check();
  await activation.getByRole('button', { name: 'Activate semester' }).click();
  await page.getByRole('button', { name: `Review closure for First semester, S.Y. ${SY}` }).waitFor();

  // AC-V04: Reactivate and Deactivate stay visible after activation; deactivation and reactivation are reversible.
  const where = `First semester, S.Y. ${SY}`;
  const card = page.getByRole('article', { name: where });
  const reactivate = card.getByRole('button', { name: `Reactivate for ${where}` });
  const deactivate = card.getByRole('button', { name: `Deactivate for ${where}` });
  await card.getByText('Reactivate is unavailable because this semester is already Active.').waitFor();
  assert.deepEqual([await reactivate.isVisible(), await reactivate.isDisabled(), await deactivate.isVisible(), await deactivate.isDisabled()],
    [true, true, true, false]);
  const draft = page.getByRole('article', { name: `Second semester, S.Y. ${SY}` });
  for (const action of ['Reactivate', 'Deactivate']) {
    assert.equal(await draft.getByRole('button', { name: `${action} for Second semester, S.Y. ${SY}` }).isDisabled(), true);
  }
  await evidence(page, 'live-ac-v04-active-semester-actions');
  const confirmLifecycle = async (button, title, confirm, done) => {
    await button.click();
    const dialog = page.getByRole('dialog', { name: title });
    await dialog.getByRole('button', { name: confirm }).waitFor();
    await page.waitForFunction(() => !document.querySelector('[role="dialog"] [role="status"]')?.textContent?.includes('Checking'));
    const reviewed = dialog.getByLabel('I reviewed these warnings');
    if (await reviewed.count()) await reviewed.check();
    await dialog.getByRole('button', { name: confirm }).click();
    await page.getByRole('status').filter({ hasText: `${where}, was ${done}.` }).waitFor();
  };
  await confirmLifecycle(deactivate, 'Deactivate this semester?', 'Deactivate semester', 'deactivated');
  await card.getByText(/Deactivate is unavailable because this semester is already deactivated\./).waitFor();
  assert.deepEqual([await reactivate.isDisabled(), await deactivate.isVisible(), await deactivate.isDisabled()], [false, true, true]);
  await evidence(page, 'live-ac-v04-deactivated-semester-actions');
  await card.getByText(/^\W*Deactivated$/).waitFor(); // the status badge
  await confirmLifecycle(reactivate, 'Reactivate this semester?', 'Reactivate semester', 'reactivated');
  await card.getByText('Reactivate is unavailable because this semester is already Active.').waitFor();
  results.ac_v04_cycle = 'Active -> Deactivated -> Active';

  await page.goto(`${origin}/dashboard?view=academic-references`);
  const readinessResponse = page.waitForResponse((reply) => new URL(reply.url()).pathname === `${CONFIG}readiness/`);
  await tab(page, ASSIGN);
  assert.equal((await readinessResponse).status(), 200, 'Readiness should load after semester activation');
  await page.getByText('This semester is active.', { exact: false }).waitFor();
  await page.getByText(/Activation does not wait for every section/).waitFor(); // 1C incomplete: warned, policy unchanged
  await evidence(page, 'live-06c-readiness-after-activation');
  const offerings = (await api(page, 'GET', `${CONFIG}assignments/subjects/?semester_id=${DATA.semester_id}`)).body.results;
  results.offerings = Object.fromEntries(offerings.map((o) => [`${o.mis_code}|${o.section.name}`, o.offering_id]));
  results.unauthorized_student_config = null;
}

// ---- Phase: Students ---------------------------------------------------------------------------------------
async function stepOne(page, choice) {
  await page.getByRole('heading', { name: 'Step 1: Student classification' }).waitFor();
  await page.getByRole('radio', { name: new RegExp(`^${choice} student`) }).check();
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 2: Academic information' }).waitFor();
  await chooseFirst(page.getByLabel('Course *', { exact: true }));
  await page.getByLabel('Year level *', { exact: true }).selectOption('1');
}
async function reviewBody(page) {
  const review = (await api(page, 'GET', `${ONBOARDING}review/`)).body;
  return { expected_version: review.onboarding.version, expected_fee_revision_id: review.fee.revision_id,
    expected_semester_id: review.semester.semester_id, expected_offering_ids: review.expected_offering_ids, confirmed: true };
}
async function studentsPhase() {
  // Regular: automatic prescribed offerings, bound confirmation, completion, dashboard.
  const regular = await session(DATA.accounts.student);
  let page = regular.page;
  await page.getByRole('heading', { name: 'Enrollment verification for the active semester' }).waitFor();
  assert.equal(new URL(page.url()).search, '?view=semester-onboarding');
  const denied = await api(page, 'GET', `${CONFIG}courses/`);
  assert.equal(denied.status, 403); // a Student cannot read academic configuration
  results.unauthorized_student_config = denied.status;
  await stepOne(page, 'Regular');
  await chooseText(page.getByLabel('Section *', { exact: true }), 'BSIT - 1A');
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 3: Enrolled subjects' }).waitFor();
  assert.equal(await page.getByRole('checkbox').count(), 0); // prescribed: cannot add or remove
  for (const mis of Object.values(PRESCRIBED)) await page.locator('main').getByText(mis).first().waitFor();
  assert.ok(!(await main(page)).includes('010031')); // the BSIT - 1B classes' own codes are not this section's
  await evidence(page, 'live-07a-regular-step-3');
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 4: Review and submit' }).waitFor();
  await page.locator('main').getByText(/Recorded units: 8\.5 units/).waitFor(); // AC-V06: 3.0 + 3.0 + 1.0 + 1.5; NSTP 1 none
  const body = await reviewBody(page);
  const stale = await api(page, 'POST', `${ONBOARDING}finalize/`, { ...body, expected_fee_revision_id: body.expected_fee_revision_id + 999 });
  assert.deepEqual([stale.status, stale.body.error.reason], [409, 'fee_changed']); // an invalid fee revision is refused
  const submit = page.getByRole('button', { name: 'Confirm and submit' });
  assert.equal(await submit.isDisabled(), true);
  await page.getByLabel(CONFIRMATION).check();
  await evidence(page, 'live-07b-regular-review');
  await submit.click();
  await page.getByRole('heading', { name: 'Enrollment verification completed' }).waitFor();
  assert.ok(/Recorded from your own confirmation/.test(await main(page)));
  await evidence(page, 'live-07c-regular-completed');
  const repeat = await api(page, 'POST', `${ONBOARDING}finalize/`, body);
  assert.equal(repeat.status, 200); // a duplicate submission returns the existing records
  await page.getByRole('button', { name: 'Proceed to dashboard' }).click();
  await page.getByRole('status').filter({ hasText: 'Your enrollment verification is complete.' }).waitFor();
  await page.getByRole('button', { name: 'Open my semester' }).click();
  await page.getByRole('table', { name: 'Enrolled subject offerings' }).waitFor();
  await evidence(page, 'live-07d-regular-dashboard');
  results.regular_repeat_status = repeat.status;
  await regular.context.close();

  // Irregular: offerings from two sections, remove and replace, an injected failure, then success.
  const irregular = await session(DATA.accounts.student2);
  page = irregular.page;
  await stepOne(page, 'Irregular');
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 3: Enrolled subjects' }).waitFor();
  // MT-05: each actual class has its own MIS code; the section and instructor are shown with it.
  const pick = (mis, section) => page.getByRole('checkbox', { name: new RegExp(`MIS ${mis} .*${section}`) });
  await page.getByLabel('Search offerings').fill('');
  for (const [mis, section] of [['010021', 'BSIT - 1A'], ['010032', 'BSIT - 1B'], ['010024', 'BSIT - 1A'], ['010035', 'BSIT - 1B'],
    ['010023', 'BSIT - 1A']]) {
    await page.getByLabel('Search offerings').fill(mis);
    await pick(mis, section).check();
  }
  await page.getByLabel('Search offerings').fill('cc 101'); // the other classes of an already chosen subject are disabled
  for (const [mis, section] of [['010031', 'BSIT - 1B'], ['0aB-41', 'BSIT - 1C']]) {
    assert.equal(await pick(mis, section).isDisabled(), true, mis);
  }
  await evidence(page, 'live-mt05-irregular-duplicate-prevented');
  await page.getByRole('button', { name: 'Remove CC 102L' }).click(); // replace the laboratory section
  await page.getByLabel('Search offerings').fill('010033');
  await pick('010033', 'BSIT - 1B').check();
  await page.getByLabel('Search offerings').fill('');
  await page.getByText('Selected offerings (5)').waitFor();
  await evidence(page, 'live-08a-irregular-step-3');
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 4: Review and submit' }).waitFor();
  for (const expected of ['Irregular student', 'BSIT - 1A', 'BSIT - 1B']) {
    await page.locator('main').getByText(expected).first().waitFor();
  }
  const armed = await fetch(`${backend}/__acr__/fail-next/`, { method: 'POST', headers: { 'X-Acr-Run': run } });
  assert.equal(armed.status, 200);
  await page.getByLabel(CONFIRMATION).check();
  await page.getByRole('button', { name: 'Confirm and submit' }).click();
  await page.getByRole('alert').first().waitFor(); // the failure is reported; nothing was completed
  assert.equal(await page.getByRole('heading', { name: 'Enrollment verification completed' }).count(), 0);
  await evidence(page, 'live-08b-irregular-transaction-failure');
  await page.goto(`${origin}/dashboard`);
  await page.waitForURL(/view=semester-onboarding/); // the dashboard stays restricted after a failure
  await page.getByRole('heading', { name: 'Step 4: Review and submit' }).waitFor();
  await page.getByLabel(CONFIRMATION).check();
  await page.getByRole('button', { name: 'Confirm and submit' }).click();
  await page.getByRole('heading', { name: 'Enrollment verification completed' }).waitFor();
  await evidence(page, 'live-08c-irregular-completed');
  await page.getByRole('button', { name: 'Proceed to dashboard' }).click();
  await page.getByRole('status').filter({ hasText: 'Your enrollment verification is complete.' }).waitFor();
  await irregular.context.close();

  // Regular Student of an incompletely configured section: refused with a configuration error.
  const blocked = await session(DATA.accounts.student3);
  page = blocked.page;
  await stepOne(page, 'Regular');
  await chooseText(page.getByLabel('Section *', { exact: true }), 'BSIT - 1C');
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 3: Enrolled subjects' }).waitFor();
  await page.getByText(/A prescribed subject is not yet assigned to an instructor for this class section: NSTP 1/).waitFor();
  assert.equal(await page.getByRole('button', { name: 'Save and continue' }).isDisabled(), true);
  await evidence(page, 'live-09-regular-incomplete-section');
  await blocked.context.close();
}

// ---- Phase: Instructor visibility and the reassignment guard ------------------------------------------------
async function instructorPhase() {
  const teacher = await session(DATA.accounts.instructor);
  let page = teacher.page;
  await page.goto(`${origin}/dashboard?view=my-classes`);
  const classes = page.getByRole('table', { name: 'My current offerings' });
  await classes.waitFor();
  const listed = await classes.innerText();
  for (const mis of Object.values(PRESCRIBED)) assert.ok(listed.includes(mis), mis);
  assert.ok(listed.includes('Introduction to Computing') && listed.includes('BSIT - 1A'));
  assert.ok(!listed.includes('BSIT - 1B') && !listed.includes('BSIT - 1C')); // other instructors' classes are not listed
  assert.ok(!listed.includes('010031') && !listed.includes('0aB-41'));
  await classes.getByRole('button', { name: /View students of CC 101/ }).click();
  const roster = page.getByRole('table', { name: 'Enrolled students' });
  await roster.waitFor();
  const students = await roster.innerText();
  assert.ok(students.includes(DATA.accounts.student) && students.includes(DATA.accounts.student2), students);
  await evidence(page, 'live-10-instructor-class-list');
  const foreign = await api(page, 'GET', `${TEACHING}my-offerings/${DATA.offerings['010031|BSIT - 1B']}/students/`);
  assert.equal(foreign.status, 404); // unrelated offerings are indistinguishable from missing ones
  await teacher.context.close();

  const admin = await session(DATA.accounts.admin);
  page = admin.page;
  await page.goto(`${origin}/dashboard?view=academic-references`);
  await page.getByRole('tablist', { name: 'Academic configuration' }).waitFor();
  await tab(page, ASSIGN);
  const row = page.getByRole('table', { name: ASSIGN }).getByRole('row', { name: /010021 .*BSIT - 1A/ });
  await row.getByRole('button', { name: /^Reassign/ }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByText('This subject cannot be reassigned yet.').waitFor();
  assert.equal(await dialog.getByRole('button', { name: 'Reassign' }).isDisabled(), true);
  await evidence(page, 'live-11-reassignment-blocked');
  await dialog.getByRole('button', { name: 'Cancel' }).click();
  const offering = DATA.offerings['010021|BSIT - 1A'];
  // MT-05: Students selected this class, so its MIS code stays as recorded (no correction offered or accepted).
  assert.equal(await row.getByRole('button', { name: /^Correct MIS code/ }).count(), 0);
  const lockedCode = await api(page, 'POST', `${CONFIG}offerings/${offering}/mis-code/`, { mis_code: 'GT99', expected_mis_code: '010021' });
  assert.deepEqual([lockedCode.status, lockedCode.body.error.reason], [409, 'mis_code_locked']);
  results.mt05_locked_class_code = lockedCode.body.error.reason;
  const current = (await api(page, 'GET', `${CONFIG}offerings/${offering}/`)).body;
  const refused = await api(page, 'POST', `${CONFIG}offerings/${offering}/instructor/`, {
    instructor_account_id: (await api(page, 'GET', `${CONFIG}instructors/?q=${DATA.accounts.instructor2}`)).body.results[0].account_id,
    expected_assignment_id: current.assignment.assignment_id });
  assert.deepEqual([refused.status, refused.body.error.reason], [409, 'unresolved_requirements']);
  const revoke = await api(page, 'POST', `${CONFIG}offerings/${offering}/instructor/end/`, {
    expected_assignment_id: current.assignment.assignment_id, reason_code: 'schedule_change' });
  assert.deepEqual([revoke.status, revoke.body.error.reason], [409, 'unresolved_requirements']);
  results.guarded_offering_id = offering;
  results.unresolved_before = current.unresolved_requirements;
  await admin.context.close();
}

async function reassignPhase() {
  const admin = await session(DATA.accounts.admin);
  let page = admin.page;
  await page.goto(`${origin}/dashboard?view=academic-references`);
  await page.getByRole('tablist', { name: 'Academic configuration' }).waitFor();
  await tab(page, ASSIGN);
  const row = page.getByRole('table', { name: ASSIGN }).getByRole('row', { name: /010021 .*BSIT - 1A/ });
  await row.getByRole('button', { name: /^Reassign/ }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('radio', { name: new RegExp(DATA.accounts.instructor2) }).check();
  await dialog.getByRole('button', { name: 'Reassign' }).click();
  await page.getByText(/the instructor assignment was saved/).waitFor();
  await evidence(page, 'live-12-reassigned-after-signing');
  await admin.context.close();

  const replacement = await session(DATA.accounts.instructor2);
  page = replacement.page;
  await page.goto(`${origin}/dashboard?view=my-classes`);
  const classes = page.getByRole('table', { name: 'My current offerings' });
  await classes.waitFor();
  await classes.getByRole('row', { name: /010021 .*BSIT - 1A/ }).getByRole('button', { name: /View students/ }).click();
  await page.getByRole('table', { name: 'Enrolled students' }).waitFor();
  assert.ok((await page.getByRole('table', { name: 'Enrolled students' }).innerText()).includes('Signed'));
  await evidence(page, 'live-13-replacement-instructor');
  await replacement.context.close();

  const former = await session(DATA.accounts.instructor);
  page = former.page;
  await page.goto(`${origin}/dashboard?view=my-classes`);
  await page.getByRole('table', { name: 'My current offerings' }).waitFor();
  assert.ok(!(await page.getByRole('table', { name: 'My current offerings' }).innerText()).includes('010021')); // CC 101 of 1A moved
  const gone = await api(page, 'GET', `${TEACHING}my-offerings/${DATA.guarded_offering_id}/students/`);
  assert.equal(gone.status, 404); // the former instructor no longer reaches the reassigned offering
  await former.context.close();
}

async function nextSemesterPhase() {
  const { page, context } = await session(DATA.accounts.student);
  await page.getByRole('heading', { name: 'Clearance required' }).waitFor(); // previous semester still uncleared
  await evidence(page, 'live-14-previous-clearance-required');
  results.blocked_state = 'clearance_required';
  await context.close();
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
  const phases = { admin: adminPhase, activation: activationPhase, students: studentsPhase, instructor: instructorPhase, reassign: reassignPhase,
    'next-semester': nextSemesterPhase };
  assert.ok(phases[phase], `unknown phase ${phase}`);
  await phases[phase]();
  console.log(JSON.stringify(results));
} finally {
  if (browser) await browser.close();
  server.kill();
}
