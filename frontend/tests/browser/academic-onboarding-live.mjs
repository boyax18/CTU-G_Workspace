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
const FLAGS = ['ACADEMIC_PERIODS', 'ACADEMIC_CATALOGUE', 'ACADEMIC_CONFIGURATION', 'ACADEMIC_CURRICULUM_WRITES', 'ACADEMIC_OFFERING_WRITES',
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
async function evidence(page, name, { fullPage = true, region } = {}) {
  if (!EVIDENCE) return;
  mkdirSync(EVIDENCE, { recursive: true });
  // Top of the page, nothing focused: fixed headers and the skip link are captured where a person sees them.
  await page.evaluate(() => {
    window.scrollTo({ top: 0, behavior: 'instant' });
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
  });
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

  // Subjects: numeric inputs, mutual exclusion, invalid values, lecture-only / laboratory-only / no units / decimal.
  await tab(page, 'Subjects');
  const mis = page.getByLabel('MIS code', { exact: true });
  const code = page.getByLabel('Subject code', { exact: true });
  const title = page.getByLabel('Title / Description', { exact: true });
  const lecture = page.getByLabel('Lecture units', { exact: true });
  const lab = page.getByLabel('Laboratory units', { exact: true });
  assert.deepEqual(await lecture.evaluate((el) => [el.tagName, el.type, el.min, el.max, el.step]), ['INPUT', 'number', '0', '30', '0.1']);
  assert.deepEqual(await lab.evaluate((el) => [el.tagName, el.type]), ['INPUT', 'number']);
  const add = async (subjectCode, subjectTitle, lec, labUnits, shot, misCode = '') => {
    await code.fill(subjectCode); await title.fill(subjectTitle);
    await mis.fill(misCode);
    if (lec !== null) await lecture.fill(lec);
    if (labUnits !== null) await lab.fill(labUnits);
    if (lec !== null) assert.equal(await lab.isDisabled(), true);
    if (labUnits !== null) assert.equal(await lecture.isDisabled(), true);
    if (shot) await evidence(page, shot);
    await page.getByRole('button', { name: 'Add subject' }).click();
    await page.getByText(`${subjectCode} was added. This change is audited.`).waitFor();
  };
  await code.fill('CC 101'); await title.fill('Introduction to Computing');
  await lecture.fill('3.25');
  await page.getByRole('button', { name: 'Add subject' }).click();
  await page.getByText('Use at most one decimal place, for example 1.5.').waitFor();
  await lecture.fill('-1');
  await page.getByRole('button', { name: 'Add subject' }).click();
  await page.getByText('Enter a value from 0 to 30.').waitFor();
  await evidence(page, 'live-02a-subject-invalid-units');
  await lecture.fill('');
  assert.deepEqual([await lab.isDisabled(), await lecture.isDisabled()], [false, false]); // clearing re-enables both
  await add('CC 101', 'Introduction to Computing', '3', null, 'live-02b-subject-lecture-only');
  await add('CC 102', 'Computer Programming 1', '3', null, 'live-ac-v01-subject-form', '010021');
  await add('CC 102L', 'Computer Programming 1 Laboratory', null, '1', 'live-02c-subject-laboratory-only');
  await add('GE 01', 'Understanding the Self', '1.5', null);
  await add('NSTP 1', 'National Service Training Program 1', null, null, 'live-02d-subject-no-units');
  await add('CC 103', 'Computer Programming 2', '3', null);
  const both = await api(page, 'POST', `${CONFIG}subjects/`, { code: 'BOTH 1', title: 'Both', lecture_units: '3', lab_units: '1' });
  assert.equal(both.status, 400);
  assert.deepEqual(both.body.error.fields.lecture_units, ['Choose lecture units or laboratory units, not both.']);
  const precise = await api(page, 'POST', `${CONFIG}subjects/`, { code: 'PREC 1', title: 'Precise', lecture_units: '3.15' });
  assert.deepEqual([precise.status, precise.body.error.fields.lecture_units], [400, ['Use at most one decimal place, for example 1.5.']]);
  await evidence(page, 'live-02e-subjects');
  const subjectSearch = page.getByLabel('Search MIS code, subject code or description');
  await subjectSearch.fill('010021');
  const subjectTable = page.getByRole('table', { name: 'Subjects' });
  await subjectTable.getByRole('cell', { name: '010021', exact: true }).waitFor();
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

  // Subject offerings: complete generation (1A), individual + missing-set generation (1B), complete (1C).
  await tab(page, 'Subject offerings');
  const generator = page.locator('form').filter({ hasText: 'Applicable curriculum version' });
  const individual = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Add an individual offering' }) });
  const prescribed = ['CC 101', 'CC 102', 'CC 102L', 'GE 01', 'NSTP 1'];
  const generate = async (section, codes, expected) => {
    await chooseText(generator.getByLabel('Section', { exact: true }), section);
    await page.getByRole('table', { name: new RegExp(`Prescribed subjects of BSIT Curriculum 2026 for ${section}`) }).waitFor();
    assert.equal(await generator.getByRole('checkbox').count(), 0);
    for (const [subject, mis] of Object.entries(codes)) await page.getByLabel(`MIS code for ${subject}`, { exact: true }).fill(mis);
    return expected;
  };
  await generate('BSIT - 1A', { 'CC 101': ' 010021 ', 'CC 102': '10022', 'CC 102L': '10023', 'GE 01': '10024', 'NSTP 1': '10025' });
  await evidence(page, 'live-04a-generate-complete-section');
  await page.getByRole('button', { name: 'Generate 5 missing offerings' }).click();
  await page.getByText('5 missing offerings were created for BSIT - 1A. This change is audited.').waitFor();
  await page.getByText(/All 5 prescribed offerings of BSIT Curriculum 2026 already exist for BSIT - 1A/).waitFor();
  await chooseText(individual.getByLabel('Section', { exact: true }), 'BSIT - 1B');
  await chooseText(individual.getByLabel('Prescribed subject', { exact: true }), 'CC 101');
  const individualCode = individual.getByLabel('MIS code', { exact: true });
  const addOffering = individual.getByRole('button', { name: 'Add offering' });
  await individualCode.fill('０１００２１');
  await addOffering.click();
  await individual.getByText('Use 1 to 20 ASCII letters, digits or internal hyphens.').waitFor();
  await individualCode.fill('010021');
  await addOffering.click();
  await individual.getByText(/This MIS code is already used by another offering this semester/).waitFor();
  await individualCode.fill('  aB-10031  ');
  await addOffering.click();
  await page.getByText('CC 101 (BSIT - 1B) was added with MIS code aB-10031. This change is audited.').waitFor();
  await generate('BSIT - 1B', { 'CC 102': '10032', 'CC 102L': '10033', 'GE 01': '10034', 'NSTP 1': '10035' });
  const table1b = page.getByRole('table', { name: /for BSIT - 1B/ });
  assert.equal(await table1b.getByText('Already generated').count(), 1);
  assert.equal(await table1b.getByText('To be generated').count(), 4);
  await evidence(page, 'live-04b-generate-missing-only');
  const sections = (await api(page, 'GET', `${CONFIG}sections/?q=BSIT`)).body.results;
  const s1b = sections.find((x) => x.name === 'BSIT - 1B').section_id;
  const curriculumId = (await api(page, 'GET', `${CONFIG}curricula/`)).body.results[0].curriculum_id;
  const p1b = (await api(page, 'GET', `${CONFIG}offerings/preview/?semester_id=${DATA.semester_id}&section_id=${s1b}&curriculum_id=${curriculumId}`)).body;
  const next = { semester_id: DATA.semester_id, section_id: sections.find((x) => x.name === 'BSIT - 1C').section_id,
    curriculum_subject_id: p1b.rows[0].curriculum_subject_id };
  const unsupported = await api(page, 'POST', `${CONFIG}offerings/`, { ...next, mis_code: 'Ｋ-1031' });
  assert.equal(unsupported.status, 400);
  assert.deepEqual(unsupported.body.error.fields.mis_code, ['Use 1 to 20 ASCII letters, digits or internal hyphens for the official MIS code.']);
  const duplicate = await api(page, 'POST', `${CONFIG}offerings/`, { ...next, mis_code: 'AB-10031' });
  assert.deepEqual([duplicate.status, duplicate.body.error.reason], [409, 'mis_code_exists']);
  const subset = await api(page, 'POST', `${CONFIG}offerings/generate/`, { semester_id: DATA.semester_id, section_id: s1b,
    curriculum_id: curriculumId, rows: [{ curriculum_subject_id: p1b.rows.find((r) => r.status === 'missing').curriculum_subject_id, mis_code: '19999' }] });
  assert.deepEqual([subset.status, subset.body.error.reason], [409, 'incomplete_batch']); // a client subset is refused
  await page.getByRole('button', { name: 'Generate 4 missing offerings' }).click();
  await page.getByText('4 missing offerings were created for BSIT - 1B. This change is audited.').waitFor();
  await generate('BSIT - 1C', { 'CC 101': '10041', 'CC 102': '10042', 'CC 102L': '10043', 'GE 01': '10044', 'NSTP 1': '10045' });
  await page.getByRole('button', { name: 'Generate 5 missing offerings' }).click();
  await page.getByText('5 missing offerings were created for BSIT - 1C. This change is audited.').waitFor();
  const again = await api(page, 'POST', `${CONFIG}offerings/generate/`, { semester_id: DATA.semester_id, section_id: s1b,
    curriculum_id: curriculumId, rows: p1b.rows.filter((r) => r.status === 'missing').map((r, n) => ({ curriculum_subject_id: r.curriculum_subject_id, mis_code: `1888${n}` })) });
  assert.deepEqual([again.status, again.body.error.reason], [409, 'offering_exists']); // no duplicates

  // Instructor assignments: one atomic batch per instructor; one 1C offering stays unassigned.
  await tab(page, 'Instructor assignments');
  const assign = async (instructor, codes) => {
    await page.getByLabel('Search name or CTU-G ID').first().fill(instructor);
    await page.getByRole('radio', { name: new RegExp(instructor) }).check();
    const picker = page.getByRole('group', { name: /Unassigned offerings/ });
    for (const mis of codes) await picker.getByRole('checkbox', { name: new RegExp(`^${mis} `) }).check();
    await page.getByRole('button', { name: `Assign ${codes.length} offerings` }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Assign offerings' }).click();
    await page.getByText(new RegExp(`${codes.length} offerings were assigned to`)).waitFor();
  };
  await assign(DATA.accounts.instructor, ['010021', '10022', '10023', '10024', '10025']);
  await assign(DATA.accounts.instructor2, ['aB-10031', '10032', '10033', '10034', '10035', '10041', '10042', '10043', '10044']);
  await evidence(page, 'live-05-instructor-assignments');
}

async function activationPhase() {
  const { page } = await session(DATA.accounts.admin);
  await page.goto(`${origin}/dashboard?view=academic-references`);

  // Edit metadata on referenced definitions while the existing historical fields stay protected.
  await tab(page, 'Subjects');
  const subjectTable = page.getByRole('table', { name: 'Subjects' });
  await subjectTable.getByRole('button', { name: 'Edit CC 102', exact: true }).click();
  const subjectEdit = page.getByRole('dialog');
  const editMis = subjectEdit.getByLabel('MIS code', { exact: true });
  assert.equal(await editMis.inputValue(), '010021');
  assert.equal(await subjectEdit.getByLabel('Subject code', { exact: true }).isDisabled(), true);
  await editMis.fill(' 00aB-12 ');
  await evidence(page, 'live-ac-v01-subject-edit', { fullPage: false });
  await subjectEdit.getByRole('button', { name: 'Save changes' }).click();
  await subjectTable.getByRole('cell', { name: '00aB-12', exact: true }).waitFor();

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
  results.ac_v01_subject_mis_code = '00aB-12';
  results.ac_v02_adviser_changed_and_cleared = true;

  // Academic readiness.
  await tab(page, 'Subject offerings');
  const readiness = page.getByRole('table', { name: 'Academic readiness by section' });
  await readiness.waitFor();
  const cells = async (name) => (await readiness.getByRole('row', { name: new RegExp(name) }).locator('td').allTextContents()).map((t) => t.trim());
  assert.deepEqual((await cells('BSIT - 1A')).slice(0, 3), ['5', '5', '5']);
  assert.match((await cells('BSIT - 1A'))[3], /Ready/);
  assert.deepEqual((await cells('BSIT - 1C')).slice(0, 3), ['5', '5', '4']);
  assert.match((await cells('BSIT - 1C'))[3], /Incomplete.*No instructor assigned: 10045/s);
  await page.getByText(/This semester cannot be activated yet/).waitFor(); // dates and fee are still missing
  await evidence(page, 'live-06a-readiness-before-activation');
  const readinessPager = page.getByRole('navigation', { name: 'Academic readiness pages' });
  const summary = page.getByText(/2 ready · 1 incomplete · 48 not configured, of 51 active sections assessed/);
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
  await page.goto(`${origin}/dashboard?view=academic-references`);
  const readinessResponse = page.waitForResponse((reply) => new URL(reply.url()).pathname === `${CONFIG}readiness/`);
  await tab(page, 'Subject offerings');
  assert.equal((await readinessResponse).status(), 200, 'Readiness should load after semester activation');
  await page.getByText('This semester is active.', { exact: false }).waitFor();
  await page.getByText(/Activation does not wait for every section/).waitFor(); // 1C incomplete: warned, policy unchanged
  await evidence(page, 'live-06c-readiness-after-activation');
  const offerings = (await api(page, 'GET', `${CONFIG}offerings/?semester_id=${DATA.semester_id}`)).body.results;
  results.offerings = Object.fromEntries(offerings.map((o) => [o.mis_code, o.offering_id]));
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
  await page.getByRole('heading', { name: 'Semester academic information setup' }).waitFor();
  assert.equal(new URL(page.url()).search, '?view=semester-onboarding');
  const denied = await api(page, 'GET', `${CONFIG}courses/`);
  assert.equal(denied.status, 403); // a Student cannot read academic configuration
  results.unauthorized_student_config = denied.status;
  await stepOne(page, 'Regular');
  await chooseText(page.getByLabel('Section *', { exact: true }), 'BSIT - 1A');
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 3: Enrolled subjects' }).waitFor();
  assert.equal(await page.getByRole('checkbox').count(), 0); // prescribed: cannot add or remove
  for (const mis of ['010021', '10022', '10023', '10024', '10025']) await page.locator('main').getByText(mis).first().waitFor();
  await evidence(page, 'live-07a-regular-step-3');
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 4: Review and submit' }).waitFor();
  const body = await reviewBody(page);
  const stale = await api(page, 'POST', `${ONBOARDING}finalize/`, { ...body, expected_fee_revision_id: body.expected_fee_revision_id + 999 });
  assert.deepEqual([stale.status, stale.body.error.reason], [409, 'fee_changed']); // an invalid fee revision is refused
  const submit = page.getByRole('button', { name: 'Confirm and submit' });
  assert.equal(await submit.isDisabled(), true);
  await page.getByLabel(CONFIRMATION).check();
  await evidence(page, 'live-07b-regular-review');
  await submit.click();
  await page.getByRole('heading', { name: 'Academic setup completed' }).waitFor();
  assert.ok(/Recorded from your own confirmation/.test(await main(page)));
  await evidence(page, 'live-07c-regular-completed');
  const repeat = await api(page, 'POST', `${ONBOARDING}finalize/`, body);
  assert.equal(repeat.status, 200); // a duplicate submission returns the existing records
  await page.getByRole('button', { name: 'Proceed to dashboard' }).click();
  await page.getByRole('status').filter({ hasText: 'Your academic setup is complete.' }).waitFor();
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
  const pick = (mis) => page.getByRole('checkbox', { name: new RegExp(`MIS ${mis} `) });
  await page.getByLabel('Search offerings').fill('');
  for (const mis of ['010021', '10032', '10024', '10035', '10023']) {
    await page.getByLabel('Search offerings').fill(mis);
    await pick(mis).check();
  }
  await page.getByRole('button', { name: 'Remove CC 102L' }).click(); // replace the laboratory section
  await page.getByLabel('Search offerings').fill('10033');
  await pick('10033').check();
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
  assert.equal(await page.getByRole('heading', { name: 'Academic setup completed' }).count(), 0);
  await evidence(page, 'live-08b-irregular-transaction-failure');
  await page.goto(`${origin}/dashboard`);
  await page.waitForURL(/view=semester-onboarding/); // the dashboard stays restricted after a failure
  await page.getByRole('heading', { name: 'Step 4: Review and submit' }).waitFor();
  await page.getByLabel(CONFIRMATION).check();
  await page.getByRole('button', { name: 'Confirm and submit' }).click();
  await page.getByRole('heading', { name: 'Academic setup completed' }).waitFor();
  await evidence(page, 'live-08c-irregular-completed');
  await page.getByRole('button', { name: 'Proceed to dashboard' }).click();
  await page.getByRole('status').filter({ hasText: 'Your academic setup is complete.' }).waitFor();
  await irregular.context.close();

  // Regular Student of an incompletely configured section: refused with a configuration error.
  const blocked = await session(DATA.accounts.student3);
  page = blocked.page;
  await stepOne(page, 'Regular');
  await chooseText(page.getByLabel('Section *', { exact: true }), 'BSIT - 1C');
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 3: Enrolled subjects' }).waitFor();
  await page.getByText(/An offering has no eligible assigned instructor yet:/).waitFor();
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
  for (const mis of ['010021', '10022', '10023', '10024', '10025']) assert.ok(listed.includes(mis), mis);
  assert.ok(!listed.includes('aB-10031')); // another instructor's offering is not listed
  await classes.getByRole('button', { name: /View students of CC 101/ }).click();
  const roster = page.getByRole('table', { name: 'Enrolled students' });
  await roster.waitFor();
  const students = await roster.innerText();
  assert.ok(students.includes(DATA.accounts.student) && students.includes(DATA.accounts.student2), students);
  await evidence(page, 'live-10-instructor-class-list');
  const foreign = await api(page, 'GET', `${TEACHING}my-offerings/${DATA.offerings['aB-10031']}/students/`);
  assert.equal(foreign.status, 404); // unrelated offerings are indistinguishable from missing ones
  await teacher.context.close();

  const admin = await session(DATA.accounts.admin);
  page = admin.page;
  await page.goto(`${origin}/dashboard?view=academic-references`);
  await page.getByRole('tablist', { name: 'Academic configuration' }).waitFor();
  await tab(page, 'Subject offerings');
  const row = page.getByRole('table', { name: 'Subject offerings' }).getByRole('row', { name: /010021/ });
  await row.getByRole('button', { name: /^Reassign/ }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByText('This offering cannot be reassigned yet.').waitFor();
  assert.equal(await dialog.getByRole('button', { name: 'Reassign' }).isDisabled(), true);
  await evidence(page, 'live-11-reassignment-blocked');
  await dialog.getByRole('button', { name: 'Cancel' }).click();
  const offering = DATA.offerings['010021'];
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
  await tab(page, 'Subject offerings');
  const row = page.getByRole('table', { name: 'Subject offerings' }).getByRole('row', { name: /010021/ });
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
  assert.ok((await classes.innerText()).includes('010021'));
  await classes.getByRole('row', { name: /010021/ }).getByRole('button', { name: /View students/ }).click();
  await page.getByRole('table', { name: 'Enrolled students' }).waitFor();
  assert.ok((await page.getByRole('table', { name: 'Enrolled students' }).innerText()).includes('Signed'));
  await evidence(page, 'live-13-replacement-instructor');
  await replacement.context.close();

  const former = await session(DATA.accounts.instructor);
  page = former.page;
  await page.goto(`${origin}/dashboard?view=my-classes`);
  await page.getByRole('table', { name: 'My current offerings' }).waitFor();
  assert.ok(!(await page.getByRole('table', { name: 'My current offerings' }).innerText()).includes('010021'));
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
