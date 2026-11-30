// Academic Configuration: the six interfaces (Courses, Subjects, Sections, Curriculum, Subject offerings,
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
const TABS = ['Courses', 'Subjects', 'Sections', 'Curriculum', 'Subject offerings', 'Instructor assignments'];
const EVIDENCE = process.env.CTUG_UI_EVIDENCE_DIR;
async function evidence(page, name) {
  if (!EVIDENCE) return;
  mkdirSync(EVIDENCE, { recursive: true });
  await page.screenshot({ path: join(EVIDENCE, `${name}.png`), fullPage: true });
}

const listing = (rows, extra = {}) => ({ results: rows, page: 1, page_size: 50, has_next: false, total: rows.length, ...extra });
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Draft', school_year_id: 2, school_year_label: '2026–2027' };
const features = { curriculum_writes: true, offering_writes: true, teaching_assignments: true };

function world() {
  const course = (id, code, name, extra = {}) => ({ course_id: id, code, name, status: 'Active', version: 1, in_use: false, can_delete: true,
    references: { curricula: 0, sections: 0, offerings: 0 }, created_at: null, updated_at: null, ...extra });
  const subject = (id, code, title, lec, lab) => ({ subject_id: id, code, title, lecture_units: lec, lab_units: lab, status: 'Active',
    version: 1, in_use: false, can_delete: true, references: { curriculum_entries: 0, offerings: 0 } });
  const section = (id, year, letter) => ({ section_id: id, name: `BSIT - ${year}${letter}`, short_name: `${year}${letter}`, year_level: year,
    section_letter: letter, course_id: 1, course_code: 'BSIT', course: { course_id: 1, code: 'BSIT', name: 'Bachelor of Science in Information Technology' },
    legacy_name: null, status: 'Active', version: 1, in_use: false, can_delete: true, references: { offerings: 0, onboardings: 0, participations: 0 } });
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
    assignment, assignment_status: assignment ? 'assigned' : 'unassigned', ready_for_confirmation: Boolean(assignment), can_edit: true,
    can_remove: !assignment, created_at: null };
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
        const made = s.subject(s.subjects.length + 20, body.code.toUpperCase(), body.title, body.lecture_units, body.lab_units);
        s.subjects.push(made); return respond(made, 201);
      }
      if (path === `${API}sections/`) {
        const made = s.section(40 + s.sections.length, body.year_level, body.section_letter);
        s.sections.push(made); return respond(made, 201);
      }
      if (path === `${API}curricula/`) {
        const c = { id: 70, label: body.label, first: body.first_term_subject_ids, second: body.second_term_subject_ids };
        s.curricula.push(c); return respond(curriculumPayload(s, c), 201);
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
    if (path === `${API}subjects/`) return respond(listing(s.subjects.filter((x) => !q || `${x.code} ${x.title}`.toLowerCase().includes(q))));
    if (path === `${API}sections/`) return respond(listing(s.sections.filter((x) => !q || x.name.toLowerCase().includes(q))));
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
            existing_offering: existing ? { offering_id: existing.offering_id, mis_code: existing.mis_code } : null };
        }),
        pending_count: c.first.filter((id) => !s.offerings.some((o) => o.section_id === sid && o.subject_id === id)).length, blockers: [],
        can_generate: true, features });
    }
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
    await page.getByRole('dialog').getByText('2 sections · 1 curricula · 0 offerings').waitFor();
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

test('subjects: lecture and laboratory dropdowns disable each other, clear back, and missing units show an em dash', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await tab(page, 'Subjects');
    await page.getByRole('table', { name: 'Subjects' }).waitFor();
    assert.deepEqual(await page.locator('table thead th').allTextContents(),
      ['Subject code', 'Title / Description', 'Lecture units', 'Laboratory units', 'Status', 'Actions']);
    const nstp = page.getByRole('row', { name: /NSTP 1/ });
    assert.equal((await nstp.locator('td').nth(2).textContent()).trim(), '—'); // never zero
    const lecture = page.getByLabel('Lecture units', { exact: true });
    const lab = page.getByLabel('Laboratory units', { exact: true });
    assert.equal(await page.getByText(/classification/i).count(), 0);
    await lecture.selectOption('3.0');
    assert.equal(await lab.isDisabled(), true);
    await lecture.selectOption('');
    assert.deepEqual([await lab.isDisabled(), await lecture.isDisabled()], [false, false]);
    await lab.selectOption('1.0');
    assert.equal(await lecture.isDisabled(), true);
    await page.getByLabel('Subject code', { exact: true }).fill('CC 103L');
    await page.getByLabel('Title / Description', { exact: true }).fill('Computer Programming 2 Laboratory');
    await page.getByRole('button', { name: 'Add subject' }).click();
    await page.getByText('CC 103L was added. This change is audited.').waitFor();
    assert.deepEqual(fake.s.posts.at(-1).body, { code: 'CC 103L', title: 'Computer Programming 2 Laboratory', lecture_units: null, lab_units: '1.0' });
    await evidence(page, '02-subjects');
  }, VIEW);
});

test('sections: searchable course dropdown, A to D letters and a generated section name', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await tab(page, 'Sections');
    await page.getByRole('table', { name: 'Sections' }).waitFor();
    assert.deepEqual(await page.locator('table thead th').allTextContents(), ['Section', 'Course', 'Year level', 'Status', 'Actions']);
    await page.getByLabel('Search course', { exact: true }).fill('Information');
    await page.getByLabel('Course', { exact: true }).selectOption('1');
    await page.getByLabel('Year level', { exact: true }).selectOption('2');
    const letters = await page.getByLabel('Section', { exact: true }).locator('option').allTextContents();
    assert.deepEqual(letters, ['Choose…', 'A', 'B', 'C', 'D']);
    await page.getByLabel('Section', { exact: true }).selectOption('C');
    await page.getByText('Section name:').getByText('BSIT - 2C').waitFor();
    await page.getByRole('button', { name: 'Add section' }).click();
    await page.getByText('BSIT - 2C was added. This change is audited.').waitFor();
    assert.deepEqual(fake.s.posts.at(-1).body, { course_id: 1, year_level: 2, section_letter: 'C' });
    await page.getByLabel('Search a section (BSIT - 1A)').fill('BSIT - 1B');
    await page.getByRole('row', { name: /BSIT - 1B/ }).waitFor();
    await evidence(page, '03-sections');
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
    await second.getByLabel('Search subjects').fill('CC 103');
    await second.getByRole('checkbox', { name: /^CC 103 ·/ }).check();
    await page.getByText('First semester: 4 · Second semester: 1 ·').waitFor();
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
    await page.getByLabel('Section', { exact: true }).selectOption('4');
    await page.getByLabel('Applicable curriculum version').waitFor();
    await page.getByRole('table', { name: 'Prescribed subjects to generate' }).waitFor();
    const generate = page.getByRole('button', { name: 'Generate 5 offerings' });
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
    await page.getByText('5 offerings were created for BSIT - 1A. This change is audited.').waitFor();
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
      await page.emulateMedia({ colorScheme: scheme });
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
