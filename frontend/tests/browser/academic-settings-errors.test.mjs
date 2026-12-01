// Academic Configuration: the six interfaces (Courses, Subjects, Class sections, Curriculum, Subject offerings,
// Instructor assignments). Every API call is mocked by a small stateful fake; the configuration switches
// are on for this Vite only. No real database, session or record change. Set CTUG_UI_EVIDENCE_DIR to save
// screenshots of every interface (evidence only; nothing is written otherwise).
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { scene } from './registrationHarness.mjs';
import { contrastReport, DASHBOARD_TEXT } from './contrastProbe.mjs';

process.env.VITE_WORKSPACE_ACADEMIC_CONFIGURATION_ENABLED = '1';
process.env.VITE_WORKSPACE_ACADEMIC_CURRICULUM_WRITES_ENABLED = '1';
process.env.VITE_WORKSPACE_ACADEMIC_OFFERING_WRITES_ENABLED = '1';
process.env.VITE_WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED = '1';

const VIEW = '/dashboard?view=academic-references';
const API = '/api/v1/academic/config/';
const ALL = ['academic.courses.manage', 'clearance.subjects.manage', 'academic.sections.manage', 'academic.periods.manage',
  'clearance.teaching_assignments.manage'];
const TABS = ['Courses', 'Subjects', 'Class sections', 'Curriculum', 'Subject offerings', 'Instructor assignments'];
const EVIDENCE = process.env.CTUG_UI_EVIDENCE_DIR;
async function evidence(page, name) {
  if (!EVIDENCE) return;
  mkdirSync(EVIDENCE, { recursive: true });
  await page.evaluate(() => { window.scrollTo(0, 0); if (document.activeElement instanceof HTMLElement) document.activeElement.blur(); });
  await page.screenshot({ path: join(EVIDENCE, `${name}.jpg`), fullPage: true, type: 'jpeg', quality: 75 });
}

const listing = (rows, extra = {}) => ({ results: rows, page: 1, page_size: 50, has_next: false, total: rows.length, ...extra });
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Draft', school_year_id: 2, school_year_label: '2026–2027' };
const features = { curriculum_writes: true, offering_writes: true, teaching_assignments: true };

function world() {
  const course = (id, code, name, extra = {}) => ({ course_id: id, code, name, status: 'Active', version: 1, in_use: false, can_delete: true,
    references: { curricula: 0, sections: 0, offerings: 0 }, created_at: null, updated_at: null, ...extra });
  const subject = (id, code, title, lec, lab) => ({ subject_id: id, code, title, lecture_units: lec, lab_units: lab, mis_code: null, status: 'Active',
    version: 1, in_use: false, can_delete: true, references: { curriculum_entries: 0, offerings: 0 } });
  const section = (id, year, letter) => ({ section_id: id, name: `BSIT - ${year}${letter}`, short_name: `${year}${letter}`, year_level: year,
    section_letter: letter, course_id: 1, course_code: 'BSIT', course: { course_id: 1, code: 'BSIT', name: 'Bachelor of Science in Information Technology' },
    adviser: null, legacy_name: null, status: 'Active', version: 1, in_use: false, can_delete: true,
    references: { offerings: 0, onboardings: 0, participations: 0 } });
  const s = {
    courses: [course(1, 'BSIT', 'Bachelor of Science in Information Technology', { in_use: true, can_delete: false,
      references: { curricula: 1, sections: 2, offerings: 0 } })],
    subjects: [subject(5, 'CC 101', 'Introduction to Computing', '3.0', null), subject(6, 'CC 102', 'Computer Programming 1', '3.0', null),
      subject(7, 'CC 102L', 'Computer Programming 1 Laboratory', null, '1.0'), subject(8, 'GE 01', 'Understanding the Self', '3.0', null),
      subject(9, 'NSTP 1', 'National Service Training Program 1', null, null), subject(10, 'CC 103', 'Computer Programming 2', '3.0', null)],
    sections: [section(4, 1, 'A'), section(14, 1, 'B')],
    curricula: [],
    offerings: [],
    instructors: [{ account_id: 31, ctug_id: '7261001', full_name: 'Maria Santos' }, { account_id: 32, ctug_id: '7261002', full_name: 'Jose Reyes' }],
    posts: [],
    adviserSearches: [],
    subject, section,
  };
  return s;
}

const subjectRef = (x) => ({ subject_id: x.subject_id, code: x.code, title: x.title, lecture_units: x.lecture_units, lab_units: x.lab_units, status: x.status });
function curriculumPayload(s, c) {
  const plan = { year_level: 1, first_count: c.first.length, second_count: c.second.length };
  return { curriculum_id: c.id, course: { course_id: 1, code: 'BSIT', name: 'Bachelor of Science in Information Technology' }, year_level: 1,
    label: c.label, effective_start_year: null, status: 'Published', version: 1, legacy_course_wide: false, plans: [plan],
    first_count: plan.first_count, second_count: plan.second_count, entry_count: c.first.length + c.second.length,
    offering_count: s.offerings.length, applicable_sections: s.sections.map((x) => ({ section_id: x.section_id, name: x.name, status: 'Active' })),
    can_edit: s.offerings.length === 0, can_delete: s.offerings.length === 0, can_retire: true, can_publish: false,
    entries: [...c.first.map((id, n) => ({ curriculum_subject_id: 200 + n, year_level: 1, term: 'first', subject: subjectRef(s.subjects.find((x) => x.subject_id === id)) })),
      ...c.second.map((id, n) => ({ curriculum_subject_id: 300 + n, year_level: 1, term: 'second', subject: subjectRef(s.subjects.find((x) => x.subject_id === id)) }))] };
}
function offeringPayload(s, o) {
  const sec = s.sections.find((x) => x.section_id === o.section_id);
  const assignment = o.instructor ? { assignment_id: 500 + o.offering_id, status: 'Active', eligible: true, assigned_at: null, ended_at: null,
    end_reason: null, instructor: s.instructors.find((i) => i.account_id === o.instructor) } : null;
  return { offering_id: o.offering_id, mis_code: o.mis_code, semester,
    section: { section_id: sec.section_id, name: sec.name, short_name: sec.short_name, year_level: 1, section_letter: sec.section_letter, course_id: 1, course_code: 'BSIT' },
    subject: subjectRef(s.subjects.find((x) => x.subject_id === o.subject_id)), curriculum: { curriculum_id: 70, label: 'BSIT Curriculum 2026' },
    assignment, assignment_status: assignment ? 'assigned' : 'unassigned', ready_for_confirmation: Boolean(assignment && o.mis_code),
    can_edit: true, can_remove: !assignment, unresolved_requirements: o.pending ?? 0, created_at: null };
}
function readinessPayload(s, requestedPage) {
  const plan = s.curricula[0]?.first ?? [];
  const sections = s.sections.concat(s.readinessSections ?? []).map((sec) => {
    const mine = s.offerings.filter((o) => o.section_id === sec.section_id);
    const ref = { section_id: sec.section_id, name: sec.name, short_name: sec.short_name, year_level: 1, section_letter: sec.section_letter,
      course_id: 1, course_code: 'BSIT' };
    const code = (id) => s.subjects.find((x) => x.subject_id === id).code;
    if (!plan.length) return { section: ref, status: 'not_configured', curriculum: null, required_subjects: null, valid_offerings: 0,
      assigned_offerings: 0, reasons: [{ reason: 'no_curriculum', subjects: [] }] };
    if (!mine.length) return { section: ref, status: 'not_configured', curriculum: { curriculum_id: 70, label: s.curricula[0].label },
      required_subjects: plan.length, valid_offerings: 0, assigned_offerings: 0, reasons: [{ reason: 'no_offerings', subjects: [] }] };
    const missing = plan.filter((id) => !mine.some((o) => o.subject_id === id)).map(code);
    const valid = mine.filter((o) => o.mis_code);
    const noMis = mine.filter((o) => !o.mis_code).map((o) => code(o.subject_id));
    const unassigned = valid.filter((o) => !o.instructor).map((o) => o.mis_code);
    const reasons = [missing.length && { reason: 'missing_offerings', subjects: missing }, noMis.length && { reason: 'mis_code_missing', subjects: noMis },
      unassigned.length && { reason: 'instructor_unassigned', subjects: unassigned }].filter(Boolean);
    return { section: ref, status: reasons.length ? 'incomplete' : 'ready', curriculum: { curriculum_id: 70, label: s.curricula[0].label },
      required_subjects: plan.length, valid_offerings: valid.length, assigned_offerings: valid.filter((o) => o.instructor).length, reasons };
  });
  const counts = { ready: 0, incomplete: 0, not_configured: 0, total: sections.length };
  for (const r of sections) counts[r.status] += 1;
  const page_size = 50;
  const page = Math.min(requestedPage, Math.max(1, Math.ceil(counts.total / page_size)));
  return { semester, activation: { available: true, missing: [], status: 'Draft' }, fee: { key: 'approved_fee', status: 'ready', reason: '' },
    counts, page, page_size, has_next: page * page_size < counts.total,
    sections: sections.slice((page - 1) * page_size, page * page_size), participation_recorded: false,
    warnings: [counts.incomplete && 'incomplete_sections', counts.not_configured && 'unconfigured_sections'].filter(Boolean) };
}

function server({ permissions = ALL, seed = () => undefined } = {}) {
  const s = world();
  seed(s);
  const handle = async ({ path, request, respond }) => {
    if (path.endsWith('/session/')) return respond({ authenticated: true, account: { school_id: 'ADMIN-001', roles: ['Admin'] }, permissions });
    const url = new URL(request.url());
    const q = (url.searchParams.get('q') ?? '').toLowerCase();
    if (request.method() === 'POST') {
      const body = request.postDataJSON();
      s.posts.push({ path, body, csrf: request.headers()['x-csrftoken'] });
      if (path === `${API}courses/`) {
        if (body.code.toUpperCase() === 'BSIT') return respond({ error: { code: 'configuration_conflict', reason: 'code_exists', message: 'x' } }, 409);
        const made = { ...s.courses[0], course_id: s.courses.length + 1, code: body.code.toUpperCase(), name: body.name, in_use: false,
          can_delete: true, references: { curricula: 0, sections: 0, offerings: 0 } };
        s.courses.push(made); return respond(made, 201);
      }
      const del = path.match(/courses\/(\d+)\/delete\/$/);
      if (del) { s.courses = s.courses.filter((c) => c.course_id !== Number(del[1])); return respond({ deleted: true, course_id: Number(del[1]) }); }
      const status = path.match(/courses\/(\d+)\/status\/$/);
      if (status) { const c = s.courses.find((x) => x.course_id === Number(status[1])); Object.assign(c, { status: body.status, version: c.version + 1 }); return respond(c); }
      if (path === `${API}subjects/`) {
        if (body.lecture_units && body.lab_units) {
          return respond({ error: { code: 'invalid_request', fields: { lecture_units: ['Choose lecture units or laboratory units, not both.'],
            lab_units: ['Choose lecture units or laboratory units, not both.'] } } }, 400);
        }
        const dec = (v) => (v == null ? null : Number(v).toFixed(1)); // the server answers DECIMAL(3,1) text
        const made = s.subject(s.subjects.length + 20, body.code.toUpperCase(), body.title, dec(body.lecture_units), dec(body.lab_units));
        made.mis_code = body.mis_code ?? null;
        s.subjects.push(made); return respond(made, 201);
      }
      const editSubject = path.match(/subjects\/(\d+)\/$/);
      if (editSubject) {
        const x = s.subjects.find((row) => row.subject_id === Number(editSubject[1]));
        x.mis_code = body.mis_code;
        x.version += 1;
        return respond(x);
      }
      if (path === `${API}sections/`) {
        const made = s.section(40 + s.sections.length, body.year_level, body.section_letter);
        made.adviser = s.instructors.find((i) => i.account_id === body.adviser_account_id) ?? null;
        s.sections.push(made); return respond(made, 201);
      }
      const editSection = path.match(/sections\/(\d+)\/$/);
      if (editSection) {
        const x = s.sections.find((row) => row.section_id === Number(editSection[1]));
        x.adviser = s.instructors.find((i) => i.account_id === body.adviser_account_id) ?? null;
        x.version += 1;
        return respond(x);
      }
      if (path === `${API}curricula/`) {
        const c = { id: 70, label: body.label, first: body.first_term_subject_ids, second: body.second_term_subject_ids };
        s.curricula.push(c); return respond(curriculumPayload(s, c), 201);
      }
      const misEdit = path.match(/offerings\/(\d+)\/$/);
      if (misEdit) {
        const o = s.offerings.find((x) => x.offering_id === Number(misEdit[1]));
        o.mis_code = body.mis_code; return respond(offeringPayload(s, o));
      }
      if (path === `${API}offerings/generate/`) {
        const bad = body.rows.findIndex((r) => r.mis_code === 'DUPLICATE');
        if (bad >= 0) return respond({ error: { code: 'configuration_conflict', reason: 'mis_code_exists', details: ['DUPLICATE'] } }, 409);
        const made = body.rows.map((r, n) => ({ offering_id: 100 + s.offerings.length + n, mis_code: r.mis_code, section_id: body.section_id,
          subject_id: s.curricula[0].first[r.curriculum_subject_id - 200], instructor: null }));
        s.offerings.push(...made);
        return respond({ created: made.length, results: made.map((o) => offeringPayload(s, o)) });
      }
      if (path === `${API}assignments/`) {
        for (const id of body.offering_ids) s.offerings.find((o) => o.offering_id === id).instructor = body.instructor_account_id;
        return respond({ assigned: body.offering_ids.length, results: body.offering_ids.map((id) => offeringPayload(s, s.offerings.find((o) => o.offering_id === id))) }, 201);
      }
      return respond({ error: { code: 'not_found' } }, 404);
    }
    if (path === `${API}courses/`) return respond(listing(s.courses.filter((c) => !q || `${c.code} ${c.name}`.toLowerCase().includes(q))));
    if (path === `${API}subjects/`) {
      return respond(listing(s.subjects.filter((x) => !q || `${x.code} ${x.title} ${x.mis_code ?? ''}`.toLowerCase().includes(q))));
    }
    if (path === `${API}sections/`) return respond(listing(s.sections.filter((x) => !q || x.name.toLowerCase().includes(q))));
    if (path === `${API}sections/advisers/`) {
      s.adviserSearches.push(q);
      return respond({ results: s.instructors.filter((i) => !q || `${i.full_name} ${i.ctug_id}`.toLowerCase().includes(q)) });
    }
    if (path === `${API}curricula/`) return respond(listing(s.curricula.map((c) => curriculumPayload(s, c)), { features }));
    if (path === `${API}curricula/70/`) return respond({ ...curriculumPayload(s, s.curricula[0]), features });
    if (path === `${API}semesters/`) return respond({ results: [semester], features });
    if (path === `${API}offerings/curricula/`) return respond({ section: {}, results: s.curricula.map((c) => curriculumPayload(s, c)) });
    if (path === `${API}offerings/preview/`) {
      const c = s.curricula[0]; const sid = Number(url.searchParams.get('section_id'));
      return respond({ semester, section: { section_id: sid, name: 'BSIT - 1A', short_name: '1A', year_level: 1, section_letter: 'A', course_id: 1, course_code: 'BSIT' },
        curriculum: { curriculum_id: 70, label: c.label },
        rows: c.first.map((id, n) => {
          const existing = s.offerings.find((o) => o.section_id === sid && o.subject_id === id);
          return { curriculum_subject_id: 200 + n, subject: subjectRef(s.subjects.find((x) => x.subject_id === id)),
            status: existing ? 'existing' : 'missing',
            existing_offering: existing ? { offering_id: existing.offering_id, mis_code: existing.mis_code,
              assignment_status: existing.instructor ? 'assigned' : 'unassigned', ready_for_confirmation: Boolean(existing.instructor && existing.mis_code),
              can_edit: true } : null };
        }),
        ...(() => {
          const mine = s.offerings.filter((o) => o.section_id === sid && c.first.includes(o.subject_id));
          const pending = c.first.length - mine.length;
          return { prescribed_count: c.first.length, pending_count: pending, unavailable_subjects: [],
            existing_without_mis_code: mine.filter((o) => !o.mis_code).length, existing_without_instructor: mine.filter((o) => !o.instructor).length,
            complete: pending === 0, blockers: [], can_generate: pending > 0 };
        })(), features });
    }
    if (path === `${API}readiness/`) return respond(readinessPayload(s, Number(url.searchParams.get('page') ?? 1)));
    if (path === `${API}offerings/candidates/`) return respond({ semester, section_id: 4, results: [] });
    if (path === `${API}offerings/`) {
      const assignment = url.searchParams.get('assignment');
      let rows = s.offerings.map((o) => offeringPayload(s, o));
      const counts = { total: rows.length, assigned: rows.filter((o) => o.assignment).length, unassigned: rows.filter((o) => !o.assignment).length };
      if (assignment) rows = rows.filter((o) => o.assignment_status === assignment);
      if (q) rows = rows.filter((o) => `${o.mis_code} ${o.subject.code} ${o.subject.title} ${o.section.name}`.toLowerCase().includes(q));
      return respond(listing(rows, { semester, counts, valid_offering_count: rows.length, features }));
    }
    if (path === `${API}instructors/`) {
      return respond({ results: s.instructors.filter((i) => !q || `${i.full_name} ${i.ctug_id}`.toLowerCase().includes(q))
        .map((i) => ({ ...i, workload: { offering_count: s.offerings.filter((o) => o.instructor === i.account_id).length, subject_count: 0 } })) });
    }
    if (path === `${API}assignments/`) {
      return respond(listing(s.instructors.map((i) => {
        const mine = s.offerings.filter((o) => o.instructor === i.account_id);
        return { ...i, eligible: true, offering_count: mine.length, subject_count: new Set(mine.map((o) => o.subject_id)).size };
      }), { semester, features }));
    }
    const mine = path.match(/assignments\/instructors\/(\d+)\/$/);
    if (mine) {
      const i = s.instructors.find((x) => x.account_id === Number(mine[1]));
      return respond({ semester, instructor: { ...i, eligible: true, offering_count: 0, subject_count: 0 },
        results: s.offerings.filter((o) => o.instructor === i.account_id).map((o) => offeringPayload(s, o)) });
    }
    return respond({ error: { code: 'not_found' } }, 404);
  };
  return { s, handle };
}

const tab = async (page, name) => {
  await page.getByRole('tab', { name }).click();
  await page.getByRole('heading', { level: 2, name }).waitFor();
};
const seedCurriculum = (s) => { s.curricula.push({ id: 70, label: 'BSIT Curriculum 2026', first: [5, 6, 7, 8, 9], second: [10] }); };

test('exactly six interfaces, each shown only for its exact permission code', async () => {
  const full = server();
  await scene(full.handle, async (page) => {
    await page.getByRole('tablist', { name: 'Academic configuration' }).waitFor();
    assert.deepEqual(await page.getByRole('tab').allTextContents(), TABS);
    assert.equal(await page.getByRole('tab', { name: 'Offerings & instructors' }).count(), 0); // the combined interface is split
  }, VIEW);
  const subjectsOnly = server({ permissions: ['clearance.subjects.manage'] });
  await scene(subjectsOnly.handle, async (page) => {
    await page.getByRole('tablist', { name: 'Academic configuration' }).waitFor();
    assert.deepEqual(await page.getByRole('tab').allTextContents(), ['Subjects']);
  }, VIEW);
});

test('courses: table, fixed conflict copy, view, delete of an unused course and retire of a used one', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await page.getByRole('table', { name: 'Courses' }).waitFor();
    assert.deepEqual(await page.locator('table thead th').allTextContents(), ['Course code', 'Course name', 'Status', 'Actions']);
    await page.getByLabel('Course code', { exact: true }).fill('bsit');
    await page.getByLabel('Course name', { exact: true }).fill('Duplicate');
    await page.getByRole('button', { name: 'Add course' }).click();
    await page.getByText('This code is already used.').waitFor();
    await page.getByLabel('Course code', { exact: true }).fill('BSCS');
    await page.getByLabel('Course name', { exact: true }).fill('Bachelor of Science in Computer Science');
    await page.getByRole('button', { name: 'Add course' }).click();
    await page.getByText('BSCS was added. This change is audited.').waitFor();
    await page.getByRole('button', { name: 'View BSIT' }).click();
    await page.getByRole('dialog').getByText('2 class sections · 1 curricula · 0 offerings').waitFor();
    await page.getByRole('button', { name: 'Close' }).click();
    assert.equal(await page.getByRole('button', { name: 'Delete BSIT' }).count(), 0); // referenced: retire only
    await page.getByRole('button', { name: 'Retire BSIT' }).waitFor();
    await page.getByRole('button', { name: 'Delete BSCS' }).click();
    await page.getByRole('dialog').getByText('permanently deleted').waitFor();
    await page.getByRole('button', { name: 'Delete course' }).click();
    await page.getByText('BSCS was deleted.').waitFor();
    assert.deepEqual(fake.s.posts.map((p) => p.path).slice(-1), [`${API}courses/2/delete/`]);
    assert.ok(fake.s.posts.every((p) => p.csrf?.startsWith('test-csrf-')));
    await evidence(page, '01-courses');
  }, VIEW);
});

test('subjects: lecture and laboratory units are numeric inputs that disable each other and validate inline', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await tab(page, 'Subjects');
    await page.getByRole('table', { name: 'Subjects' }).waitFor();
    assert.deepEqual(await page.locator('table thead th').allTextContents(),
      ['MIS code', 'Subject code', 'Title / Description', 'Lecture units', 'Laboratory units', 'Status', 'Actions']);
    const nstp = page.getByRole('row', { name: /NSTP 1/ });
    assert.equal((await nstp.locator('td').nth(3).textContent()).trim(), '—'); // never zero
    const lecture = page.getByLabel('Lecture units', { exact: true });
    const lab = page.getByLabel('Laboratory units', { exact: true });
    // CHANGED EXPECTATION (AC-R01): editable numeric inputs, never dropdowns.
    for (const input of [lecture, lab]) {
      assert.deepEqual(await input.evaluate((el) => [el.tagName, el.type, el.min, el.max, el.step, el.inputMode]),
        ['INPUT', 'number', '0', '30', '0.1', 'decimal']);
    }
    assert.equal(await page.locator('form select[id$="lecture_units"], form select[id$="lab_units"]').count(), 0);
    assert.equal(await page.getByText(/classification/i).count(), 0);
    const code = page.getByLabel('Subject code', { exact: true });
    const title = page.getByLabel('Title / Description', { exact: true });
    await code.fill('CC 102'); await title.fill('Computer Programming 1');
    await lecture.fill('3');
    assert.deepEqual([await lab.isDisabled(), await lab.inputValue()], [true, '']); // laboratory empty and disabled
    await page.getByText('Clear lecture units to enter laboratory units.').waitFor();
    await evidence(page, '01a-subject-lecture-only');
    await lecture.fill('');
    assert.deepEqual([await lab.isDisabled(), await lecture.isDisabled()], [false, false]); // clearing re-enables both
    await lecture.fill('3.25');
    await page.getByRole('button', { name: 'Add subject' }).click();
    await page.getByText('Use at most one decimal place, for example 1.5.').waitFor();
    assert.equal(fake.s.posts.length, 0); // refused locally, nothing sent, nothing rounded
    await lecture.fill('31');
    await page.getByRole('button', { name: 'Add subject' }).click();
    await page.getByText('Enter a value from 0 to 30.').waitFor();
    await evidence(page, '01b-subject-invalid-units');
    await lecture.fill('3');
    await page.getByRole('button', { name: 'Add subject' }).click();
    await page.getByText('CC 102 was added. This change is audited.').waitFor();
    assert.deepEqual(fake.s.posts.at(-1).body, { code: 'CC 102', title: 'Computer Programming 1', lecture_units: '3', lab_units: null, mis_code: null });
    await code.fill('CC 103L'); await title.fill('Computer Programming 2 Laboratory');
    await lab.fill('1');
    assert.equal(await lecture.isDisabled(), true);
    await evidence(page, '01c-subject-laboratory-only');
    await page.getByRole('button', { name: 'Add subject' }).click();
    await page.getByText('CC 103L was added. This change is audited.').waitFor();
    assert.deepEqual(fake.s.posts.at(-1).body, { code: 'CC 103L', title: 'Computer Programming 2 Laboratory', lecture_units: null, lab_units: '1', mis_code: null });
    await code.fill('NSTP 2'); await title.fill('National Service Training Program 2');
    await evidence(page, '01d-subject-no-units');
    await page.getByRole('button', { name: 'Add subject' }).click();
    await page.getByText('NSTP 2 was added. This change is audited.').waitFor();
    assert.deepEqual(fake.s.posts.at(-1).body, { code: 'NSTP 2', title: 'National Service Training Program 2', lecture_units: null, lab_units: null, mis_code: null });
    // Editing uses the same inputs and checks.
    await page.getByRole('row', { name: /GE 01/ }).getByRole('button', { name: /^Edit/ }).click();
    const dialog = page.getByRole('dialog');
    assert.equal(await dialog.getByLabel('Lecture units', { exact: true }).inputValue(), '3.0'); // stored value kept
    assert.equal(await dialog.getByLabel('Laboratory units', { exact: true }).isDisabled(), true);
    await dialog.getByLabel('Lecture units', { exact: true }).fill('2.55');
    await dialog.getByRole('button', { name: 'Save changes' }).click();
    await dialog.getByText('Use at most one decimal place, for example 1.5.').waitFor();
    assert.equal(fake.s.posts.length, 3);
    await evidence(page, '02-subjects');
  }, VIEW);
});

test('Subject MIS code is editable, validated, searchable and preserved as text', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await tab(page, 'Subjects');
    const mis = page.getByLabel('MIS code', { exact: true });
    await page.getByLabel('Subject code', { exact: true }).fill('CC-212');
    await page.getByLabel('Title / Description', { exact: true }).fill('Computer Programming');
    await mis.fill('０１００２１');
    const add = page.getByRole('button', { name: 'Add subject' });
    await add.click();
    await page.getByText('Use 1 to 20 ASCII letters, digits or internal hyphens.').waitFor();
    assert.equal(await mis.evaluate((el) => el === document.activeElement), true);
    assert.equal(fake.s.posts.length, 0);
    await mis.fill(' A12345678901234567890 ');
    await add.click();
    assert.equal(await mis.getAttribute('aria-invalid'), 'true');
    assert.equal(fake.s.posts.length, 0);
    await mis.fill(' 010021 ');
    await add.click();
    await page.getByText('CC-212 was added. This change is audited.').waitFor();
    assert.equal(fake.s.posts.at(-1).body.mis_code, '010021');
    const table = page.getByRole('table', { name: 'Subjects' });
    const search = page.getByLabel('Search MIS code, subject code or description');
    await search.fill('010021');
    const row = table.getByRole('row', { name: /CC-212/ });
    await row.getByRole('cell', { name: '010021' }).waitFor();
    await page.getByText('1 record', { exact: true }).waitFor();
    const edit = row.getByRole('button', { name: 'Edit CC-212' });
    await edit.click();
    const dialog = page.getByRole('dialog');
    const editMis = dialog.getByLabel('MIS code', { exact: true });
    assert.equal(await editMis.inputValue(), '010021');
    await editMis.fill(' 00aB-12 ');
    await dialog.getByRole('button', { name: 'Save changes' }).click();
    await dialog.waitFor({ state: 'hidden' });
    assert.equal(fake.s.posts.at(-1).body.mis_code, '00aB-12');
    await search.fill('aB-12');
    await row.getByRole('cell', { name: '00aB-12' }).waitFor();
    await edit.click();
    await dialog.waitFor();
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'hidden' });
    await page.waitForFunction((name) => document.activeElement?.textContent?.trim() === name, 'Edit CC-212');
  }, VIEW);
});

test('Class sections keep course search, A to D and generated names, with adviser search, edit and clear', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await tab(page, 'Class sections');
    const table = page.getByRole('table', { name: 'Class sections' });
    await table.waitFor();
    assert.deepEqual(await table.locator('thead th').allTextContents(), ['Class section', 'Course', 'Year level', 'Adviser', 'Status', 'Actions']);
    await table.getByRole('row', { name: /BSIT - 1A/ }).getByRole('cell', { name: 'Not assigned' }).waitFor();
    const form = page.getByRole('region', { name: 'Add a class section' });
    await page.getByLabel('Search course', { exact: true }).fill('Information');
    await page.getByLabel('Course', { exact: true }).selectOption('1');
    await page.getByLabel('Year level', { exact: true }).selectOption('2');
    const letters = await page.getByLabel('Section', { exact: true }).locator('option').allTextContents();
    assert.deepEqual(letters, ['Choose…', 'A', 'B', 'C', 'D']);
    await page.getByLabel('Section', { exact: true }).selectOption('C');
    await form.getByText(/Class section name/).getByText('BSIT - 2C').waitFor();
    const adviserSearch = form.getByLabel('Search instructors by name or CTU-G ID');
    const adviser = form.getByLabel('Adviser', { exact: true });
    await adviserSearch.fill('Santos');
    await page.waitForFunction((id) => document.getElementById(id)?.getAttribute('aria-busy') === 'false', await adviser.getAttribute('id'));
    assert.equal(fake.s.adviserSearches.at(-1), 'santos');
    await adviser.selectOption({ label: 'Maria Santos (CTU-G ID 7261001)' });
    await adviserSearch.fill('Nobody');
    await adviserSearch.press('Enter');
    await form.getByText('No eligible instructors found.').waitFor();
    assert.equal(await adviser.inputValue(), '31');
    assert.equal(fake.s.posts.length, 0);
    await form.getByRole('button', { name: 'Add class section' }).click();
    await page.getByText('Class section BSIT - 2C was added. This change is audited.').waitFor();
    assert.deepEqual(fake.s.posts.at(-1).body, { course_id: 1, year_level: 2, section_letter: 'C', adviser_account_id: 31 });

    const search = page.getByLabel('Search class sections (BSIT - 1A)');
    await search.fill('BSIT - 2C');
    const row = table.getByRole('row', { name: /BSIT - 2C/ });
    await row.getByRole('cell', { name: 'Maria Santos (CTU-G ID 7261001)' }).waitFor();
    const edit = row.getByRole('button', { name: 'Edit BSIT - 2C' });
    await edit.click();
    const dialog = page.getByRole('dialog', { name: 'Edit class section BSIT - 2C' });
    const editAdviser = dialog.getByLabel('Adviser', { exact: true });
    assert.equal(await editAdviser.inputValue(), '31');
    await dialog.getByLabel('Search instructors by name or CTU-G ID').fill('7261002');
    await editAdviser.selectOption({ label: 'Jose Reyes (CTU-G ID 7261002)' });
    await dialog.getByRole('button', { name: 'Save changes' }).click();
    await row.getByRole('cell', { name: 'Jose Reyes (CTU-G ID 7261002)' }).waitFor();
    assert.equal(fake.s.posts.at(-1).body.adviser_account_id, 32);
    await edit.click();
    await editAdviser.selectOption('');
    await dialog.getByRole('button', { name: 'Save changes' }).click();
    await row.getByRole('cell', { name: 'Not assigned' }).waitFor();
    assert.equal(fake.s.posts.at(-1).body.adviser_account_id, null);
    await evidence(page, '03-class-sections');
    await search.fill('Missing class section');
    await page.getByText('No class sections found.').waitFor();
  }, VIEW);
});

test('curriculum: one section, two independent subject searches, kept selections, removal and counts', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await tab(page, 'Curriculum');
    await page.getByLabel('Section', { exact: true }).selectOption('4');
    await page.getByText('BSIT · Year 1').waitFor(); // course and year level derived from the section
    await page.getByLabel('Version label', { exact: true }).fill('BSIT Curriculum 2026');
    const first = page.getByRole('group', { name: /First semester subjects/ });
    const second = page.getByRole('group', { name: /Second semester subjects/ });
    for (const code of ['CC 101', 'CC 102', 'CC 102L', 'GE 01', 'NSTP 1']) {
      await first.getByLabel('Search subjects').fill(code);
      await first.getByRole('checkbox', { name: new RegExp(`^${code} ·`) }).check();
    }
    await first.getByLabel('Search subjects').fill('');
    await first.getByRole('list', { name: 'First semester subjects selected subjects' }).getByText('NSTP 1', { exact: true }).first().waitFor(); // kept after clearing
    await first.getByRole('button', { name: 'Remove GE 01' }).click();
    // AC-R02: both semesters are required before the curriculum can be created.
    assert.equal(await page.getByRole('button', { name: 'Create curriculum' }).isDisabled(), true);
    await page.getByText('Add at least one Second semester subject to continue.').waitFor();
    await evidence(page, '04a-curriculum-second-semester-missing');
    await second.getByLabel('Search subjects').fill('CC 103');
    await second.getByRole('checkbox', { name: /^CC 103 ·/ }).check();
    await page.getByText('First semester: 4 · Second semester: 1 ·').waitFor();
    assert.equal(await page.getByText(/Add at least one/).count(), 0);
    assert.equal(await page.getByText(/First school year/).count(), 0); // removed from the interface
    await evidence(page, '04-curriculum-create');
    await page.getByRole('button', { name: 'Create curriculum' }).click();
    await page.getByText(/BSIT Curriculum 2026 was created for BSIT year 1 and can be used for offerings now\./).waitFor();
    assert.deepEqual(fake.s.posts.at(-1).body, { section_id: 4, label: 'BSIT Curriculum 2026', first_term_subject_ids: [5, 6, 7, 9],
      second_term_subject_ids: [10] });
    const row = page.getByRole('row', { name: /BSIT Curriculum 2026/ });
    assert.deepEqual((await row.locator('td').allTextContents()).slice(1, 5).map((t) => t.trim()), ['BSIT · Year 1', '1A, 1B', '4', '1']);
    await evidence(page, '04-curriculum-list');
  }, VIEW);
});

test('subject offerings: dependent period, applicable curriculum, editable MIS preview and atomic generation', async () => {
  const fake = server({ seed: seedCurriculum });
  await scene(fake.handle, async (page) => {
    await tab(page, 'Subject offerings');
    await page.getByLabel('School year', { exact: true }).waitFor();
    assert.equal(await page.getByLabel('Semester', { exact: true }).inputValue(), '9');
    await page.locator('form').filter({ hasText: 'Applicable curriculum version' }).getByLabel('Section', { exact: true }).selectOption('4');
    await page.getByLabel('Applicable curriculum version').waitFor();
    await page.getByRole('table', { name: 'Prescribed subjects of BSIT Curriculum 2026 for BSIT - 1A' }).waitFor();
    assert.equal(await page.getByRole('checkbox').count(), 0); // CHANGED EXPECTATION (AC-R03): no deselection
    const generate = page.getByRole('button', { name: 'Generate 5 missing offerings' });
    await generate.click();
    await page.getByText('Enter the official MIS code.').first().waitFor(); // inline validation, nothing sent
    assert.equal(fake.s.posts.length, 0);
    const codes = ['010024', '10021', '10027', '10026', 'DUPLICATE'];
    for (const [n, code] of ['CC 101', 'CC 102', 'CC 102L', 'GE 01', 'NSTP 1'].entries()) {
      await page.getByLabel(`MIS code for ${code}`, { exact: true }).fill(codes[n]);
    }
    await generate.click();
    await page.getByText(/Nothing was created\. This MIS code is already used by another offering this semester\. \(DUPLICATE\)/).waitFor();
    assert.equal(fake.s.offerings.length, 0);
    await page.getByLabel('MIS code for NSTP 1', { exact: true }).fill('10028');
    await evidence(page, '05-offerings-preview');
    await generate.click();
    await page.getByText('5 missing offerings were created for BSIT - 1A. This change is audited.').waitFor();
    await page.getByText(/All 5 prescribed offerings of BSIT Curriculum 2026 already exist for BSIT - 1A/).waitFor();
    assert.equal(await page.getByRole('button', { name: 'Nothing to generate' }).isDisabled(), true);
    assert.deepEqual(fake.s.posts.at(-1).body.rows.map((r) => r.mis_code), ['010024', '10021', '10027', '10026', '10028']);
    const table = page.getByRole('table', { name: 'Subject offerings' });
    await table.getByRole('cell', { name: '010024', exact: true }).waitFor(); // leading zero kept
    assert.deepEqual(await table.locator('thead th').allTextContents(),
      ['MIS code', 'Subject', 'Section', 'Assigned instructor', 'Assignment status', 'Actions']);
    await page.getByText(/5\s*total · 0\s*assigned ·\s*5\s*unassigned/).waitFor();
    await page.getByLabel('Search MIS code, subject, section or instructor').fill('10027');
    await table.locator('tbody tr').first().getByText('CC 102L', { exact: true }).first().waitFor();
    assert.equal(await table.locator('tbody tr').count(), 1);
    await evidence(page, '05-offerings-list');
  }, VIEW);
});

test('subject offerings: a partially configured section generates every missing offering and keeps the existing ones', async () => {
  const fake = server({ seed: (s) => {
    seedCurriculum(s);
    s.offerings.push({ offering_id: 101, mis_code: '10024', section_id: 4, subject_id: 5, instructor: 31 },
      { offering_id: 102, mis_code: null, section_id: 4, subject_id: 6, instructor: null }); // legacy: no MIS code
  } });
  await scene(fake.handle, async (page) => {
    await tab(page, 'Subject offerings');
    await page.getByRole('heading', { name: 'Generate curriculum offerings' }).waitFor();
    await page.getByRole('heading', { name: 'Add an individual offering' }).waitFor(); // a clearly separate action
    await page.locator('form').filter({ hasText: 'Applicable curriculum version' }).getByLabel('Section', { exact: true }).selectOption('4');
    const table = page.getByRole('table', { name: /Prescribed subjects of BSIT Curriculum 2026/ });
    await table.waitFor();
    assert.equal(await table.getByText('Already generated').count(), 2);
    assert.equal(await table.getByText('To be generated').count(), 3);
    assert.equal(await page.getByRole('checkbox').count(), 0);
    await page.getByText(/1 offering without a valid MIS code\. 1 offering without an eligible instructor\./).waitFor();
    const generate = page.getByRole('button', { name: 'Generate 3 missing offerings' });
    for (const [n, code] of ['CC 102L', 'GE 01', 'NSTP 1'].entries()) {
      await page.getByLabel(`MIS code for ${code}`, { exact: true }).fill(`1002${7 + n}`);
    }
    await evidence(page, '05a-offerings-partial-generation');
    await generate.click();
    await page.getByText('3 missing offerings were created for BSIT - 1A. This change is audited.').waitFor();
    assert.deepEqual(fake.s.posts.at(-1).body.rows.map((r) => r.curriculum_subject_id), [202, 203, 204]); // only the missing set
    assert.equal(fake.s.offerings.find((o) => o.offering_id === 101).mis_code, '10024'); // untouched
    await table.getByRole('button', { name: 'Enter MIS code' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('MIS code', { exact: true }).fill('１００２２');
    await dialog.getByRole('button', { name: 'Save changes' }).click();
    await dialog.getByText('Use 1 to 20 ASCII letters, digits or internal hyphens.').waitFor();
    assert.equal(fake.s.posts.filter((post) => post.path === `${API}offerings/102/`).length, 0);
    await dialog.getByLabel('MIS code', { exact: true }).fill('  ab-10022  ');
    await dialog.getByRole('button', { name: 'Save changes' }).click();
    await page.getByText('CC 102 (BSIT - 1A) now has MIS code ab-10022. This change is audited.').first().waitFor();
    assert.equal(fake.s.posts.at(-1).body.mis_code, 'ab-10022');
    await page.getByText(/All 5 prescribed offerings/).waitFor();
  }, VIEW);
});

test('academic readiness separates activation from section readiness and names each gap', async () => {
  const fake = server({ seed: (s) => {
    seedCurriculum(s);
    s.sections.push(s.section(24, 1, 'C'));
    for (const [n, id] of [5, 6, 7, 8, 9].entries()) s.offerings.push({ offering_id: 101 + n, mis_code: `1002${n}`, section_id: 4, subject_id: id, instructor: 31 });
    s.offerings.push({ offering_id: 111, mis_code: '10031', section_id: 14, subject_id: 5, instructor: 32 },
      { offering_id: 112, mis_code: '10032', section_id: 14, subject_id: 6, instructor: null },
      { offering_id: 113, mis_code: null, section_id: 14, subject_id: 7, instructor: null });
  } });
  await scene(fake.handle, async (page) => {
    await tab(page, 'Subject offerings');
    const table = page.getByRole('table', { name: 'Academic readiness by section' });
    await table.waitFor();
    assert.deepEqual(await table.locator('thead th').allTextContents(),
      ['Section', 'Required subjects', 'Valid offerings', 'Assigned offerings', 'Status']);
    const cells = async (name) => (await table.getByRole('row', { name: new RegExp(name) }).locator('td').allTextContents()).map((t) => t.trim());
    assert.deepEqual((await cells('BSIT - 1A')).slice(0, 3), ['5', '5', '5']);
    assert.match((await cells('BSIT - 1A'))[3], /Ready/);
    assert.deepEqual((await cells('BSIT - 1B')).slice(0, 3), ['5', '2', '1']);
    assert.match((await cells('BSIT - 1B'))[3], /Incomplete.*Missing offerings: GE 01, NSTP 1.*No MIS code: CC 102L.*No instructor assigned: 10032/s);
    assert.deepEqual((await cells('BSIT - 1C')).slice(0, 3), ['5', '0', '0']);
    assert.match((await cells('BSIT - 1C'))[3], /Not configured/);
    await page.getByText('This semester can be activated. Organizational fee: approved.').waitFor();
    await page.getByText(/Activation does not wait for every section/).waitFor();
    await page.getByText(/does not record which sections run this semester/).waitFor();
    await evidence(page, '07-academic-readiness');
  }, VIEW);
});

test('readiness pagination changes section rows while keeping the complete assessed count', async () => {
  const fake = server({ seed: (s) => {
    s.readinessSections = Array.from({ length: 49 }, (_, i) => ({ ...s.section(100 + i, 1, 'A'), name: `TEST-${100 + i} - 1A` }));
  } });
  await scene(fake.handle, async (page) => {
    await tab(page, 'Subject offerings');
    const rows = page.getByRole('table', { name: 'Academic readiness by section' }).locator('tbody tr');
    const pager = page.getByRole('navigation', { name: 'Academic readiness pages' });
    const total = page.getByText(/51 not configured, of 51 active sections assessed/);
    await pager.getByText('51 records · page 1').waitFor();
    assert.equal(await rows.count(), 50);
    await total.waitFor();
    await pager.getByRole('button', { name: 'Next' }).click();
    await pager.getByText('51 records · page 2').waitFor();
    assert.equal(await rows.count(), 1);
    assert.match(await rows.first().innerText(), /TEST-148 - 1A/);
    assert.equal(await pager.getByRole('button', { name: 'Next' }).isDisabled(), true);
    await total.waitFor();
    await pager.getByRole('button', { name: 'Previous' }).click();
    await pager.getByText('51 records · page 1').waitFor();
    assert.equal(await rows.count(), 50);
  }, VIEW);
});

test('instructor assignments: pending clearance requirements block reassignment and revocation with counts only', async () => {
  const fake = server({ seed: (s) => {
    seedCurriculum(s);
    s.offerings.push({ offering_id: 101, mis_code: '10021', section_id: 4, subject_id: 6, instructor: 31, pending: 2 });
  } });
  await scene(fake.handle, async (page) => {
    await tab(page, 'Subject offerings');
    const row = page.getByRole('table', { name: 'Subject offerings' }).getByRole('row', { name: /10021/ });
    await row.getByRole('button', { name: /^Reassign/ }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByText('This offering cannot be reassigned yet.').waitFor();
    await dialog.getByText(/2 students' clearance requirements for this offering are still pending with the current instructor/).waitFor();
    assert.equal(await dialog.getByRole('button', { name: 'Reassign' }).isDisabled(), true);
    assert.equal(await dialog.getByRole('radio').count(), 0); // no replacement can be chosen
    await evidence(page, '06a-reassignment-blocked');
    await dialog.getByRole('button', { name: 'Cancel' }).click();
    await row.getByRole('button', { name: /^Revoke/ }).click();
    await page.getByRole('dialog').getByText('This assignment cannot be revoked yet.').waitFor();
    assert.equal(await page.getByRole('dialog').getByRole('button', { name: 'Revoke assignment' }).isDisabled(), true);
    assert.equal(fake.s.posts.length, 0);
  }, VIEW);
});

test('instructor assignments: search an instructor, choose and remove offerings, projected counts and one atomic assignment', async () => {
  const fake = server({ seed: (s) => {
    seedCurriculum(s);
    s.offerings.push({ offering_id: 101, mis_code: '10021', section_id: 4, subject_id: 6, instructor: null },
      { offering_id: 102, mis_code: '10022', section_id: 14, subject_id: 6, instructor: null },
      { offering_id: 103, mis_code: '10023', section_id: 14, subject_id: 5, instructor: null });
  } });
  await scene(fake.handle, async (page) => {
    await tab(page, 'Instructor assignments');
    await page.getByLabel('Search name or CTU-G ID').first().fill('7261001');
    await page.getByRole('radio', { name: /Maria Santos/ }).check();
    await page.getByText(/Selected:\s*Maria Santos/).waitFor();
    const picker = page.getByRole('group', { name: /Unassigned offerings/ });
    await picker.getByRole('checkbox', { name: /^10021/ }).check();
    await picker.getByRole('checkbox', { name: /^10022/ }).check();
    await picker.getByRole('checkbox', { name: /^10023/ }).check();
    await picker.getByRole('button', { name: /Remove 10023/ }).click();
    await page.getByText(/Current assignments:\s*0 · After assigning:\s*2/).waitFor();
    await evidence(page, '06-instructor-assignments-form');
    await page.getByRole('button', { name: 'Assign 2 offerings' }).click();
    await page.getByRole('dialog').getByText(/nothing is assigned/).waitFor();
    await page.getByRole('button', { name: 'Assign offerings' }).click();
    await page.getByText('2 offerings were assigned to Maria Santos (CTU-G ID 7261001).').waitFor();
    assert.deepEqual(fake.s.posts.at(-1), { path: `${API}assignments/`, body: { instructor_account_id: 31, semester_id: 9, offering_ids: [101, 102] },
      csrf: fake.s.posts.at(-1).csrf });
    const table = page.getByRole('table', { name: 'Instructors' });
    assert.deepEqual(await table.locator('thead th').allTextContents(), ['Instructor name', 'CTU-G ID', 'Unique subjects', 'Assigned offerings', 'Actions']);
    const maria = table.getByRole('row', { name: /Maria Santos/ });
    assert.deepEqual((await maria.locator('td').allTextContents()).slice(1, 4).map((t) => t.trim()), ['7261001', '1', '2']);
    await maria.getByRole('button', { name: /View assignments/ }).click();
    await page.getByRole('dialog').getByText('10022 · CC 102 · BSIT - 1B').first().waitFor(); // same subject, two sections, one instructor
    await evidence(page, '06-instructor-assignments-detail');
  }, VIEW);
});

test('Academic configuration keeps AA contrast and fits 360–1440px in all three themes', async () => {
  const fake = server({ seed: (s) => {
    seedCurriculum(s);
    s.offerings.push({ offering_id: 101, mis_code: '10021', section_id: 4, subject_id: 6, instructor: 31 });
  } });
  await scene(fake.handle, async (page) => {
    for (const [preference, scheme] of [['light', 'light'], ['system', 'dark'], ['dark', 'dark']]) {
      await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' });
      await page.evaluate((v) => localStorage.setItem('ctug-theme', v), preference);
      for (const width of [360, 768, 1024, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        await page.goto(new URL(page.url()).origin + VIEW);
        await page.getByRole('tablist', { name: 'Academic configuration' }).waitFor();
        for (const name of TABS) {
          await tab(page, name);
          await page.waitForLoadState('networkidle');
          await page.waitForFunction(() => document.getAnimations().length === 0);
          const layout = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
          assert.ok(layout.scroll <= layout.width, `${preference} ${width}px ${name} overflow ${layout.scroll}`);
          for (const { text, ratio } of await contrastReport(page, `${DASHBOARD_TEXT}, main td, main th, main li span, main [role="tab"]`)) {
            assert.ok(ratio >= 4.5, `${preference} ${width}px ${name} "${text}" ${ratio.toFixed(2)}`);
          }
          if (EVIDENCE && width === 1440) await evidence(page, `theme-${preference}-${name.toLowerCase().replace(/ /g, '-')}`);
        }
      }
    }
  }, VIEW);
});
