// Enrollment Verification (MT-01; WF-05.05 Student Semester Onboarding) and School Admin verification UI. Every API call is mocked by
// a small stateful fake of the server contract; the switches are on for this Vite only. No real database,
// session, clearance, fee or student record changes. Set CTUG_UI_EVIDENCE_DIR to save step screenshots.
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { scene } from './registrationHarness.mjs';
import { contrastReport, DASHBOARD_TEXT } from './contrastProbe.mjs';

process.env.VITE_WORKSPACE_STUDENT_ONBOARDING_ENABLED = '1';
process.env.VITE_WORKSPACE_STUDENT_ONBOARDING_FINALIZATION_ENABLED = '1';
process.env.VITE_WORKSPACE_ENROLLMENT_VERIFICATION_ENABLED = '1';
process.env.VITE_WORKSPACE_HISTORICAL_PARTICIPATION_CORRECTION_ENABLED = '1';
process.env.VITE_WORKSPACE_ACADEMIC_CONFIGURATION_ENABLED = '1';

const ON = '/api/v1/academic/onboarding/';
const VER = '/api/v1/academic/verification/';
const EVIDENCE = process.env.CTUG_UI_EVIDENCE_DIR;
async function evidence(page, name) {
  if (!EVIDENCE) return;
  mkdirSync(EVIDENCE, { recursive: true });
  await page.screenshot({ path: join(EVIDENCE, `${name}.png`), fullPage: true });
}
const semester = { semester_id: 9, label: 'First semester', status: 'Active', school_year_label: '2026–2027',
  start_date: '2026-08-10', end_date: '2026-12-18' };
const previous = { semester_id: 8, label: 'Second semester', status: 'Closed', school_year_label: '2025–2026' };
const course = { course_id: 1, code: 'BSIT', name: 'Bachelor of Science in Information Technology' };
const SECTIONS = { 2: { section_id: 2, name: 'BSIT - 1A', short_name: '1A', year_level: 1 }, 3: { section_id: 3, name: 'BSIT - 1B', short_name: '1B', year_level: 1 } };
const offer = (id, mis, code, title, sectionId, units, instructor) => ({ offering_id: id, mis_code: mis,
  subject: { subject_id: Number(code.replace(/\D/g, '')) + (code.endsWith('L') ? 1000 : 0), code, title, units },
  section: { section_id: sectionId, name: SECTIONS[sectionId].name, year_level: 1, course_code: 'BSIT' }, instructor,
  instructor_assigned: true, ready_for_confirmation: true, problem: null });
const OFFERINGS = [
  offer(5, '010024', 'CC 101', 'Introduction to Computing', 2, '3.0', 'Maria Santos'),
  offer(6, '10021', 'CC 102', 'Computer Programming 1', 2, '3.0', 'Maria Santos'),
  offer(7, '10027', 'CC 102L', 'Computer Programming 1 Laboratory', 2, '1.0', 'Maria Santos'),
  offer(8, '10028', 'NSTP 1', 'National Service Training Program 1', 2, null, 'Maria Santos'),
  offer(15, '10031', 'CC 101', 'Introduction to Computing', 3, '3.0', 'Jose Reyes'),
  offer(16, '10032', 'CC 102', 'Computer Programming 1', 3, '3.0', 'Jose Reyes'),
  offer(17, '10033', 'CC 102L', 'Computer Programming 1 Laboratory', 3, '1.0', 'Jose Reyes'),
];
const pending = (o) => ({ kind: 'subject_instructor', status: 'Pending', subject: { subject_id: o.subject.subject_id, code: o.subject.code, title: o.subject.title }, signatory: o.instructor });
const STUDENT = ['academic.profile.self.read', 'clearance.requests.self.submit'];
const CONFIRMATION = 'I confirm that my academic information and enrolled subject offerings are accurate and match my official enrolled subjects.';

function units(list) {
  let total = 0; let unknown = 0;
  for (const o of list) { if (o.subject.units === null) unknown += 1; else total += Number(o.subject.units); }
  return { total: total.toFixed(1), unknown_count: unknown }; // AC-V06: one unclassified total
}

function studentServer({ state = 'onboarding', previousClearance = null, completed = false, incomplete = false, past = [] } = {}) {
  const s = { draft: null, completed, posts: [], mySemesterReads: 0, enrollmentReads: 0 };
  const draftPayload = () => {
    const d = s.draft;
    if (!d) return { status: null, student_type: null, course: null, year_level: null, section: null, subjects: [], subjects_confirmed: false,
      course_confirmed: false, version: null, next_step: 1 };
    return { status: 'Draft', student_type: d.type, course: d.course ? course : null, year_level: d.year ?? null,
      section: d.section ? SECTIONS[d.section] : null, subjects: d.subjects, subjects_confirmed: d.subjectsConfirmed,
      course_confirmed: d.infoConfirmed, version: d.version, next_step: !d.infoConfirmed ? 2 : !d.subjectsConfirmed ? 3 : 4 };
  };
  const result = () => {
    const list = s.draft?.subjects?.length ? s.draft.subjects : OFFERINGS.slice(0, 4);
    return { participation_id: 1, source: 'onboarding', verification_basis: 'student_confirmed', student_type: s.draft?.type ?? 'Regular', course,
      year_level: 1, section: s.draft?.section ? SECTIONS[s.draft.section] : SECTIONS[2],
      subjects: list.map((o) => ({ subject_id: o.subject.subject_id, code: o.subject.code, title: o.subject.title, mis_code: o.mis_code,
        units: o.subject.units, section: o.section.name, instructor: o.instructor })),
      subject_count: list.length, units: units(list),
      clearance: { clearance_id: 3, status: 'Uncleared', pending_count: list.length + 6, requirements: [...list.map(pending),
        ...['treasurer_fee', 'computer_lab', 'organization_adviser', 'class_adviser', 'department_chairperson', 'student_signature']
          .map((kind) => ({ kind, status: 'Pending', subject: null,
            signatory: kind === 'student_signature' ? 'Juan Dela Cruz' : null, unresolved: kind !== 'student_signature' }))] },
      fee: { obligation_id: 1, amount: '1500.00', currency: 'PHP', status: 'Unpaid' } };
  };
  const student = { ctug_id: 'STU-0001', full_name: 'Juan Dela Cruz' };
  const status = () => {
    if (s.completed) return { state: 'completed', semester, dashboard_unlocked: true, result: result(), student, features: { finalization_enabled: true } };
    const body = { semester, dashboard_unlocked: false, student, features: { finalization_enabled: true },
      correction_instructions: 'If a subject, section, instructor or MIS code is missing or incorrect, the School Admin must correct the academic configuration.',
      eligibility: { status: state === 'onboarding' ? 'eligible' : state, basis: '', previous_semester: previous,
        missing_gaps: state === 'gap_verification_required' ? [previous] : [], older_uncleared: [] } };
    if (state !== 'onboarding') return { ...body, state, previous_clearance: previousClearance };
    return { ...body, state: 'onboarding', onboarding: draftPayload(), prefill: null, verified_record_available: false };
  };
  const plan = (sectionId) => {
    const rows = OFFERINGS.filter((o) => o.section.section_id === sectionId);
    if (!incomplete) return { rows, problems: [] };
    return { rows: rows.filter((o) => o.subject.code !== 'CC 102L'), problems: [{ reason: 'missing_offerings', subject_code: 'CC 102L' }] };
  };
  const handle = async ({ path, request, respond }) => {
    if (path.endsWith('/session/')) return respond({ authenticated: true, account: { school_id: 'STU-0001', roles: ['Student'] }, permissions: STUDENT });
    const url = new URL(request.url());
    if (request.method() === 'POST') {
      const body = request.postDataJSON();
      s.posts.push({ path, body, csrf: request.headers()['x-csrftoken'] });
      const d = s.draft;
      if (path === `${ON}type/`) {
        if (!d) s.draft = { type: body.student_type, subjects: [], subjectsConfirmed: false, infoConfirmed: false, version: 1 };
        else { if (d.type !== body.student_type) Object.assign(d, { subjects: [], subjectsConfirmed: false }); Object.assign(d, { type: body.student_type, version: d.version + 1 }); }
        return respond(status());
      }
      if (path === `${ON}academic-info/`) {
        if (d.type === 'Regular' && !body.section_id) return respond({ error: { code: 'onboarding_conflict', reason: 'section_required' } }, 409);
        Object.assign(d, { course: true, year: body.year_level, section: body.section_id ?? null, infoConfirmed: true, subjects: [], subjectsConfirmed: false,
          version: d.version + 1 });
        return respond(status());
      }
      if (path === `${ON}subjects/`) {
        Object.assign(d, { subjects: OFFERINGS.filter((o) => body.offering_ids.includes(o.offering_id)), subjectsConfirmed: true, version: d.version + 1 });
        return respond(status());
      }
      if (path === `${ON}finalize/`) { s.completed = true; return respond({ ...status(), outcome: 'completed', dashboard_route: 'dashboard' }); }
    }
    if (path === `${ON}status/`) return respond(status());
    if (path === `${ON}context/`) return respond({ semester, courses: [{ ...course, year_levels: [1], sections: Object.values(SECTIONS).map((x) => ({ ...x, has_offerings: true })) }] });
    if (path === `${ON}subject-options/`) {
      if (s.draft.type === 'Regular') {
        const p = plan(s.draft.section);
        const all = OFFERINGS.filter((o) => o.section.section_id === s.draft.section);
        return respond({ semester, student_type: 'Regular', section: SECTIONS[s.draft.section], options: p.rows, problems: p.problems, complete: !p.problems.length,
          plan: all.map((o) => ({ subject: { code: o.subject.code, title: o.subject.title }, option: p.rows.includes(o) ? o : null })), correction_instructions: 'x' });
      }
      const q = (url.searchParams.get('q') ?? '').toLowerCase();
      return respond({ semester, student_type: 'Irregular', options: OFFERINGS.filter((o) => !q || `${o.mis_code} ${o.subject.code} ${o.subject.title} ${o.section.name}`.toLowerCase().includes(q)),
        problems: [], complete: true, correction_instructions: 'x' });
    }
    if (path === `${ON}review/`) {
      const d = draftPayload();
      return respond({ state: 'review', semester, student, onboarding: d, subject_count: d.subjects.length, units: units(d.subjects),
        expected_offering_ids: d.subjects.map((o) => o.offering_id), fee: { revision_id: 7, amount: '1500.00', currency: 'PHP' }, fee_status: 'ready',
        verification_basis: 'student_confirmed', mismatched: [], problem_details: [], eligibility: {}, blockers: [], can_confirm: true,
        confirmation_text: CONFIRMATION, correction_instructions: 'x' });
    }
    if (path === `${ON}my-semester/`) {
      s.mySemesterReads += 1;
      if (!s.completed) return respond({ error: { code: 'onboarding_required', message: 'x', state: 'onboarding' } }, 409);
      return respond({ semester, student, result: result() });
    }
    if (path === `${ON}my-enrollments/`) { // MT-01: refused until the Active semester is finalized, like Django
      s.enrollmentReads += 1;
      if (!s.completed) return respond({ error: { code: 'onboarding_required', message: 'x', state, route: 'onboarding' } }, 409);
      const r = result();
      const current = { participation_id: r.participation_id, status: 'Verified', verification_basis: r.verification_basis, source: 'onboarding',
        semester, student_type: r.student_type, course, year_level: r.year_level, section: r.section, subjects: r.subjects,
        subject_count: r.subject_count, units: r.units };
      return respond({ current_school_year_id: 7, school_years: [...past, { school_year_id: 7, label: '2026–2027', start_year: 2026,
        semesters: [{ term: 1, label: 'First semester', enrollment: current }, { term: 2, label: 'Second semester', enrollment: null }] }] });
    }
    if (path === `${ON}my-history/`) return respond({ results: s.completed ? [{ semester, source: 'onboarding', year_level: 1, course_code: 'BSIT',
      verification_basis: 'student_confirmed', clearance: result().clearance, fee: result().fee }] : [] });
    return respond({ error: { code: 'not_found' } }, 404);
  };
  return { s, handle };
}

async function stepOne(page, choice, shoot = false) {
  await page.getByRole('heading', { name: 'Step 1: Student classification' }).waitFor();
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByText('Choose Regular or Irregular.', { exact: true }).waitFor();
  if (shoot) await evidence(page, '01-step-1-classification');
  await page.getByRole('radio', { name: new RegExp(`^${choice} student`) }).check();
  await page.getByRole('button', { name: 'Save and continue' }).click();
  await page.getByRole('heading', { name: 'Step 2: Academic information' }).waitFor();
}

test('Regular: four steps, automatic prescribed subjects, bound submission and the completion screen', async () => {
  const fake = studentServer();
  await scene(fake.handle, async (page) => {
    // CHANGED EXPECTATION (MT-01): Semester Onboarding is presented as Enrollment Verification.
    await page.getByRole('heading', { name: 'Enrollment verification for the active semester' }).waitFor(); // routed automatically
    assert.equal(new URL(page.url()).search, '?view=semester-onboarding');
    assert.ok((await page.locator('main').innerText()).includes('2026–2027'));
    await stepOne(page, 'Regular', true);
    await page.getByRole('button', { name: 'Save and continue' }).click();
    await page.getByText('Choose your course.').waitFor();
    await page.getByLabel('Course *', { exact: true }).selectOption('1');
    await page.getByLabel('Year level *', { exact: true }).selectOption('1');
    await page.getByRole('button', { name: 'Save and continue' }).click();
    await page.getByText('Regular students must choose their section.').waitFor();
    assert.deepEqual(await page.getByLabel('Section *', { exact: true }).locator('option').allTextContents(),
      ['Choose your section', 'BSIT - 1A', 'BSIT - 1B']); // existing sections only
    await page.getByLabel('Section *', { exact: true }).selectOption('2');
    await evidence(page, '02-step-2-academic-information-regular');
    await page.getByRole('button', { name: 'Save and continue' }).click();
    await page.getByRole('heading', { name: 'Step 3: Enrolled subjects' }).waitFor();
    const table = page.getByRole('table', { name: 'Prescribed subject offerings' });
    await table.getByRole('cell', { name: '010024', exact: true }).waitFor();
    assert.equal(await page.getByRole('checkbox').count(), 0); // Regular students cannot add or remove prescribed subjects
    await evidence(page, '03-step-3-enrolled-subjects-regular');
    await page.getByRole('button', { name: 'Save and continue' }).click();
    await page.getByRole('heading', { name: 'Step 4: Review and submit' }).waitFor();
    await page.getByRole('table', { name: /Enrolled subject offerings/ }).waitFor(); // test stabilization: the review loads after the heading
    const text = await page.locator('main').innerText();
    for (const expected of ['CTU-G ID STU-0001', 'Regular student', 'BSIT · Year 1', 'BSIT - 1A', '₱1,500.00', 'Enrolled subject offerings (4)',
      '1 subject has no recorded units', '7.0 units', 'Maria Santos']) assert.ok(text.includes(expected), expected);
    const submit = page.getByRole('button', { name: 'Confirm and submit' });
    assert.equal(await submit.isDisabled(), true);
    await page.getByLabel(CONFIRMATION).check();
    await evidence(page, '04-step-4-review-and-submit-regular');
    await submit.click();
    await page.getByRole('heading', { name: 'Enrollment verification completed' }).waitFor();
    const done = await page.locator('main').innerText();
    for (const expected of ['First semester, S.Y. 2026–2027', 'Created', '₱1,500.00', 'Unpaid', 'Available', 'Recorded from your own confirmation'])
      assert.ok(done.includes(expected), expected);
    assert.ok(!/verified CTU enrollment record/.test(done)); // never presented as independently verified
    await evidence(page, '05-completion');
    assert.deepEqual(fake.s.posts.map((p) => p.path.replace(ON, '')), ['type/', 'academic-info/', 'subjects/', 'finalize/']);
    assert.deepEqual(fake.s.posts[1].body, { course_id: 1, year_level: 1, section_id: 2, expected_version: 1 });
    assert.deepEqual(fake.s.posts[2].body, { offering_ids: [5, 6, 7, 8], expected_version: 2 });
    assert.deepEqual(fake.s.posts[3].body, { expected_version: 3, expected_fee_revision_id: 7, expected_semester_id: 9,
      expected_offering_ids: [5, 6, 7, 8], confirmed: true });
    for (const post of fake.s.posts) {
      assert.ok(post.csrf);
      assert.ok(!('student_account_id' in post.body) && !('amount' in post.body), JSON.stringify(post.body)); // own record; fee from the server
    }
    await page.getByRole('button', { name: 'Proceed to dashboard' }).click();
    await page.getByRole('status').filter({ hasText: 'Your enrollment verification is complete.' }).waitFor(); // the real dashboard
    assert.equal(new URL(page.url()).search, '');
    await page.getByRole('button', { name: 'Open my semester' }).click();
    await page.getByRole('table', { name: 'Enrolled subject offerings' }).waitFor();
    const mine = await page.locator('main').innerText();
    for (const expected of ['010024', 'Maria Santos', 'SSG Treasurer · organizational fee', 'Department Chairperson · final approval',
      '10 requirements still pending.', 'Awaiting Treasurer assignment after settlement', 'Awaiting signatory assignment', 'Student signature',
      'Confirmed by you']) assert.ok(mine.includes(expected), expected);
    await evidence(page, '06-my-semester');
  }, '/dashboard');
});

test('Irregular: offerings from several sections, search, duplicate subject guard, remove and replace', async () => {
  const fake = studentServer();
  await scene(fake.handle, async (page) => {
    await stepOne(page, 'Irregular');
    await page.getByLabel('Course *', { exact: true }).selectOption('1');
    await page.getByLabel('Year level *', { exact: true }).selectOption('1');
    assert.equal(await page.getByLabel('Section (optional)', { exact: true }).inputValue(), ''); // optional for Irregular
    await evidence(page, '02-step-2-academic-information-irregular');
    await page.getByRole('button', { name: 'Save and continue' }).click();
    await page.getByRole('heading', { name: 'Step 3: Enrolled subjects' }).waitFor();
    await page.getByLabel('Search offerings').fill('CC 10');
    const pick = (mis) => page.getByRole('checkbox', { name: new RegExp(`MIS ${mis} `) });
    await pick('010024').check(); // CC 101, BSIT - 1A
    await pick('10032').check(); // CC 102, BSIT - 1B
    assert.equal(await pick('10021').isDisabled(), true); // CC 102 already chosen through another section
    await pick('10027').check(); // CC 102L, BSIT - 1A
    const selected = page.getByRole('region', { name: /Selected offerings/ });
    await page.getByRole('button', { name: 'Remove CC 102L' }).click(); // replace the laboratory section
    await pick('10033').check();
    await page.getByLabel('Search offerings').fill('');
    await page.getByText('Selected offerings (3)').waitFor(); // kept after the search is cleared
    await evidence(page, '03-step-3-enrolled-subjects-irregular');
    await page.getByRole('button', { name: 'Save and continue' }).click();
    await page.getByRole('heading', { name: 'Step 4: Review and submit' }).waitFor();
    await page.getByRole('table', { name: /Enrolled subject offerings/ }).waitFor(); // test stabilization: the review loads after the heading
    assert.deepEqual(fake.s.posts.at(-1).body, { offering_ids: [5, 16, 17], expected_version: 2 });
    const text = await page.locator('main').innerText();
    for (const expected of ['Irregular student', 'None (irregular)', 'BSIT - 1A', 'BSIT - 1B', 'Jose Reyes']) assert.ok(text.includes(expected), expected);
    await evidence(page, '04-step-4-review-and-submit-irregular');
    await page.getByLabel(CONFIRMATION).check();
    await page.getByRole('button', { name: 'Confirm and submit' }).click();
    await page.getByRole('heading', { name: 'Enrollment verification completed' }).waitFor();
    assert.equal(fake.s.posts.filter((p) => p.path.endsWith('finalize/')).length, 1);
    assert.equal(selected !== null, true);
  }, '/dashboard?view=semester-onboarding');
});

test('an incomplete prescribed plan is an academic configuration error and cannot be submitted', async () => {
  const fake = studentServer({ incomplete: true });
  await scene(fake.handle, async (page) => {
    await stepOne(page, 'Regular');
    await page.getByLabel('Course *', { exact: true }).selectOption('1');
    await page.getByLabel('Year level *', { exact: true }).selectOption('1');
    await page.getByLabel('Section *', { exact: true }).selectOption('2');
    await page.getByRole('button', { name: 'Save and continue' }).click();
    await page.getByRole('alert').filter({ hasText: 'Academic configuration error' }).waitFor();
    await page.getByText('A prescribed subject is not yet assigned to an instructor for this class section: CC 102L').waitFor();
    assert.equal(await page.getByRole('button', { name: 'Save and continue' }).isDisabled(), true);
    assert.equal(await page.getByRole('radio', { name: /Irregular/ }).count(), 0); // never switched to Irregular
    await evidence(page, '07-incomplete-configuration');
    assert.equal(fake.s.posts.filter((p) => p.path.endsWith('subjects/')).length, 0);
  }, '/dashboard?view=semester-onboarding');
});

test('a direct My semester URL is routed to the setup before its data is requested', async () => {
  const fake = studentServer();
  await scene(fake.handle, async (page) => {
    await page.getByRole('heading', { name: 'Step 1: Student classification' }).waitFor();
    assert.equal(new URL(page.url()).search, '?view=semester-onboarding');
    await page.getByText('No semester participation is recorded yet.').waitFor(); // own history stays available
    assert.equal(fake.s.mySemesterReads, 0);
  }, '/dashboard?view=my-subjects');
});

test('Clearance Required and first-time verification states show the requirement and no setup steps', async () => {
  const clearance = { clearance_id: 3, status: 'Uncleared', pending_count: 4, requirements: OFFERINGS.slice(0, 2).map(pending)
    .concat([{ kind: 'treasurer_fee', status: 'Pending', subject: null, signatory: null }, { kind: 'school_admin_final', status: 'Pending', subject: null, signatory: null }]) };
  const fake = studentServer({ state: 'clearance_required', previousClearance: { semester: previous, clearance, fee: { obligation_id: 2, amount: '1400.00', currency: 'PHP', status: 'Unpaid' } } });
  await scene(fake.handle, async (page) => {
    await page.getByRole('heading', { name: 'Clearance required', exact: true }).waitFor();
    const text = await page.locator('main').innerText();
    assert.ok(text.includes('4 requirements still pending.') && text.includes('₱1,400.00'), text);
    assert.equal(await page.getByRole('heading', { name: /^Step / }).count(), 0);
  }, '/dashboard?view=semester-onboarding');
  const first = studentServer({ state: 'verification_required' });
  await scene(first.handle, async (page) => {
    await page.getByRole('heading', { name: 'Official verification needed' }).waitFor();
    assert.ok((await page.locator('main').innerText()).includes('a missing record alone is never treated as proof'));
    assert.equal(await page.getByRole('heading', { name: /^Step / }).count(), 0);
    assert.equal(first.s.posts.length, 0);
  }, '/dashboard?view=semester-onboarding');
});

test('a School Admin records an in-person verification with validated, minimized input', async () => {
  const posts = [];
  const row = { semester, evidence: null, gap: null, participation: null, clearance_status: null, fee: null, onboarding_status: 'Draft' };
  const handle = async ({ path, request, respond }) => {
    if (path.endsWith('/session/')) return respond({ authenticated: true, account: { school_id: 'ADMIN-001', roles: ['Admin'] },
      permissions: ['academic.enrollment_verifications.record', 'academic.courses.manage', 'clearance.subjects.manage'] });
    if (request.method() === 'POST') {
      posts.push({ path, body: request.postDataJSON(), csrf: request.headers()['x-csrftoken'] });
      return respond({ evidence_id: 4, semester_id: 9, source_type: 'in_person', entry_classification: 'newcomer', course: { course_id: 1, code: 'BSIT' },
        year_level: 1, status: 'Verified', version: 1, subjects: [{ subject_id: 105, code: 'IT 101', title: 'Intro' }], verified_by: 'A School Admin' });
    }
    if (path === `${VER}students/`) return respond({ results: [{ account_id: 31, ctug_id: 'STU-0001', full_name: 'Juan Dela Cruz' }] });
    if (path === `${VER}students/31/`) return respond({ student: { account_id: 31, ctug_id: 'STU-0001', full_name: 'Juan Dela Cruz' }, periods: [row] });
    if (path.endsWith('/config/courses/')) return respond({ results: [{ ...course, status: 'Active', version: 1, in_use: true, can_delete: false,
      references: { curricula: 1, sections: 1, offerings: 1 } }], page: 1, has_next: false, total: 1 });
    if (path.endsWith('/config/subjects/')) return respond({ results: [{ subject_id: 105, code: 'IT 101', title: 'Introduction to Computing',
      units: '3.0', status: 'Active', version: 1, in_use: true, can_delete: false,
      references: { curriculum_entries: 1, offerings: 1 } }], page: 1, has_next: false, total: 1 });
    return respond({ error: { code: 'not_found' } }, 404);
  };
  await scene(handle, async (page) => {
    await page.getByRole('button', { name: 'Search students' }).click();
    await page.getByRole('button', { name: 'Open records' }).click();
    await page.getByRole('button', { name: 'Record verification' }).click();
    const dialog = page.getByRole('dialog', { name: 'Record verified CTU enrollment?' });
    await dialog.getByRole('button', { name: 'Record verification' }).click();
    await dialog.getByText('Choose the course shown on the CTU record.').waitFor();
    assert.equal(posts.length, 0);
    await dialog.getByLabel('Course *', { exact: true }).selectOption('1');
    await dialog.getByLabel('Year level *', { exact: true }).selectOption('1');
    await dialog.getByText('IT 101 · Introduction to Computing').click();
    await dialog.getByLabel('CTU record reference *', { exact: true }).fill('<b>');
    await dialog.getByRole('button', { name: 'Record verification' }).click();
    await dialog.getByText('Enter the CTU record reference (3 to 80 letters, digits, spaces, . - / #).').waitFor();
    await dialog.getByLabel('CTU record reference *', { exact: true }).fill('  CTU-REG   2026-0042 ');
    await dialog.getByRole('button', { name: 'Record verification' }).click();
    await page.getByRole('status').filter({ hasText: 'The student must still confirm their own onboarding.' }).waitFor();
    assert.equal(posts[0].path, `${VER}evidence/`);
    assert.equal(posts[0].body.source_reference, 'CTU-REG 2026-0042');
    assert.ok(posts[0].csrf);
  }, '/dashboard?view=student-verification');
});

// MT-01: an earlier School Year with its own historical values (Regular 1A, then Irregular without a section).
const pastRecord = (id, label, type, section, list) => ({ participation_id: id, status: 'Verified', verification_basis: 'student_confirmed',
  source: 'onboarding', semester: { semester_id: id, label, status: 'Closed', school_year_label: '2025–2026', start_date: null, end_date: null },
  student_type: type, course, year_level: 1, section, subjects: list.map((o) => ({ subject_id: o.subject.subject_id, mis_code: o.mis_code,
    code: o.subject.code, title: o.subject.title, units: o.subject.units, section: o.section.name, instructor: o.instructor })),
  subject_count: list.length, units: units(list) });
const PAST_YEAR = { school_year_id: 6, label: '2025–2026', start_year: 2025, semesters: [
  { term: 1, label: 'First semester', enrollment: pastRecord(21, 'First semester', 'Regular', SECTIONS[2], OFFERINGS.slice(0, 2)) },
  { term: 2, label: 'Second semester', enrollment: pastRecord(22, 'Second semester', 'Irregular', null, [OFFERINGS[5]]) }] };

test('MT-01: School Year buttons stay hidden until finalization, then come from the real records only', async () => {
  const fake = studentServer({ past: [PAST_YEAR] });
  await scene(fake.handle, async (page) => {
    await page.getByRole('heading', { name: 'Step 1: Student classification' }).waitFor();
    assert.equal(await page.getByRole('tablist', { name: 'School years' }).count(), 0); // four steps only, no history
    assert.equal(fake.s.enrollmentReads, 0);
    await evidence(page, 'mt01-01-before-completion');
    await page.getByRole('radio', { name: /^Regular student/ }).check();
    await page.getByRole('button', { name: 'Save and continue' }).click();
    await page.getByLabel('Course *', { exact: true }).selectOption('1');
    await page.getByLabel('Year level *', { exact: true }).selectOption('1');
    await page.getByLabel('Section *', { exact: true }).selectOption('2');
    await page.getByRole('button', { name: 'Save and continue' }).click();
    await page.getByRole('heading', { name: 'Step 3: Enrolled subjects' }).waitFor();
    const prescribed = page.getByRole('table', { name: 'Prescribed subject offerings' });
    await prescribed.getByRole('columnheader').first().waitFor(); // rendered after the subjects load
    const headers = await prescribed.getByRole('columnheader').allInnerTexts();
    assert.deepEqual(headers.map((h) => h.toLowerCase()), ['mis code', 'subject code', 'title / description', 'units', 'class section', 'instructor']);
    await page.getByRole('button', { name: 'Save and continue' }).click();
    await page.getByRole('heading', { name: 'Step 4: Review and submit' }).waitFor();
    const reviewed = page.getByRole('table', { name: /Enrolled subject offerings/ });
    await reviewed.getByRole('columnheader').first().waitFor();
    const review = await reviewed.getByRole('columnheader').allInnerTexts();
    assert.deepEqual(review.map((h) => h.toLowerCase()), ['mis code', 'subject code', 'title / description', 'units', 'class section', 'instructor']);
    assert.equal(await page.getByRole('tablist', { name: 'School years' }).count(), 0);
    await page.getByLabel(CONFIRMATION).check();
    await page.getByRole('button', { name: 'Confirm and submit' }).click();
    await page.getByRole('heading', { name: 'Enrollment verification completed' }).waitFor();
    const tabs = page.getByRole('tablist', { name: 'School years' });
    await tabs.waitFor();
    assert.deepEqual(await tabs.getByRole('tab').allInnerTexts(), ['S.Y. 2025–2026', 'S.Y. 2026–2027']); // real years only, ascending
    assert.equal(await tabs.getByRole('tab', { selected: true }).innerText(), 'S.Y. 2026–2027'); // the current School Year
    const panel = page.getByRole('tabpanel', { name: 'S.Y. 2026–2027' });
    const current = await panel.innerText();
    for (const expected of ['First semester', 'BSIT', 'BSIT - 1A', 'Regular', 'Verified', 'Confirmed by you', '010024', 'Maria Santos',
      'Enrolled subjects: 4', 'Total units: 7.0 units · 1 subject without recorded units', 'Second semester', 'Not enrolled']) {
      assert.ok(current.includes(expected), expected);
    }
    await evidence(page, 'mt01-02-after-completion');
    await tabs.getByRole('tab', { name: 'S.Y. 2025–2026' }).click();
    const older = await page.getByRole('tabpanel', { name: 'S.Y. 2025–2026' }).innerText();
    for (const expected of ['Regular', 'Irregular', 'No class section (Irregular)', 'BSIT - 1B', 'Jose Reyes', 'Enrolled subjects: 2', '6.0 units',
      'Enrolled subjects: 1', '3.0 units']) assert.ok(older.includes(expected), expected);
    assert.ok(!older.includes('Not enrolled'));
    await evidence(page, 'mt01-03-school-year-switched');
    await tabs.getByRole('tab', { selected: true }).press('ArrowRight'); // keyboard: the selection follows focus
    assert.equal(await tabs.getByRole('tab', { selected: true }).innerText(), 'S.Y. 2026–2027');
    assert.ok(await tabs.getByRole('tab', { name: 'S.Y. 2026–2027' }).evaluate((el) => el === document.activeElement));
    assert.equal(fake.s.posts.filter((post) => post.path.endsWith('my-enrollments/')).length, 0); // read only
  }, '/dashboard?view=semester-onboarding');
});

test('MT-01: a returning Student sees the records on every later visit; Irregular choices use the six-column table', async () => {
  const done = studentServer({ completed: true, past: [PAST_YEAR] });
  await scene(done.handle, async (page) => {
    await page.getByRole('tablist', { name: 'School years' }).waitFor();
    assert.equal(await page.getByRole('heading', { name: 'Enrollment verification completed' }).count(), 0); // shown once, after finalizing
    assert.equal(await page.getByRole('heading', { name: /^Step / }).count(), 0);
    assert.ok((await page.locator('main').innerText()).includes('Your enrollment verification for First semester, S.Y. 2026–2027 is complete.'));
    const nav = await page.getByRole('navigation').first().innerText();
    assert.ok(nav.includes('Enrollment verification') && !nav.includes('Semester onboarding')); // still in the sidebar after completion
  }, '/dashboard?view=semester-onboarding');
  const fake = studentServer();
  await scene(fake.handle, async (page) => {
    await stepOne(page, 'Irregular');
    await page.getByLabel('Course *', { exact: true }).selectOption('1');
    await page.getByLabel('Year level *', { exact: true }).selectOption('1');
    await page.getByRole('button', { name: 'Save and continue' }).click();
    await page.getByLabel('Search offerings').fill('Computer Programming');
    await page.getByRole('checkbox', { name: /MIS 10021 / }).check();
    await page.getByRole('checkbox', { name: /MIS 10033 / }).check();
    const table = page.getByRole('table', { name: 'Selected subjects' });
    await table.getByRole('columnheader').first().waitFor();
    const headers = await table.getByRole('columnheader').allInnerTexts();
    assert.deepEqual(headers.map((h) => h.toLowerCase()), ['mis code', 'subject code', 'title / description', 'units', 'class section', 'instructor', 'actions']);
    const rows = await table.getByRole('row').allInnerTexts();
    assert.ok(rows[1].includes('BSIT - 1A') && rows[1].includes('Maria Santos') && rows[2].includes('BSIT - 1B') && rows[2].includes('Jose Reyes'));
    await page.getByRole('button', { name: 'Remove CC 102', exact: true }).click();
    assert.equal(await table.getByRole('row').count(), 2);
  }, '/dashboard?view=semester-onboarding');
});

const SCENES = [
  ['Step 1', () => studentServer(), 'semester-onboarding', 'Step 1: Student classification'],
  ['completed', () => studentServer({ completed: true, past: [PAST_YEAR] }), 'semester-onboarding', 'Enrollment records'],
  ['clearance required', () => studentServer({ state: 'clearance_required', previousClearance: null }), 'semester-onboarding', 'Clearance required'],
  ['my semester', () => studentServer({ completed: true }), 'my-subjects', 'Clearance and fee history'],
];
for (const [name, make, view, heading] of SCENES) {
  test(`setup (${name}) keeps AA contrast and fits 360–1440px in all three themes`, async () => {
    const fake = make();
    await scene(fake.handle, async (page) => {
      for (const [preference, scheme] of [['light', 'light'], ['system', 'dark'], ['dark', 'dark']]) {
        await page.emulateMedia({ colorScheme: scheme });
        await page.evaluate((v) => localStorage.setItem('ctug-theme', v), preference);
        for (const width of [360, 768, 1024, 1440]) {
          await page.setViewportSize({ width, height: 900 });
          await page.goto(`${new URL(page.url()).origin}/dashboard?view=${view}`);
          await page.getByRole('heading', { name: heading, exact: true }).waitFor();
          await page.waitForFunction(() => document.getAnimations().length === 0);
          const layout = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
          assert.ok(layout.scroll <= layout.width, `${preference} ${width}px overflow ${layout.scroll}`);
          const selector = `${DASHBOARD_TEXT}, main dd, main dt, main label span, main legend, main li span, main td, main th, main p`;
          for (const { text, ratio } of await contrastReport(page, selector)) {
            assert.ok(ratio >= 4.5, `${preference} ${width}px "${text}" ${ratio.toFixed(2)}`);
          }
        }
      }
    }, `/dashboard?view=${view}`);
  });
}
