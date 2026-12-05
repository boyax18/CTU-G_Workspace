// Academic Configuration (AC-V03/AC-V05): Courses, Subjects, Class sections, Curriculum and Instructor subject
// assignments (Subject offerings are no longer a mini-feature). Every API call is mocked by a small stateful fake; the configuration switches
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
process.env.VITE_WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED = '1';

const VIEW = '/dashboard?view=academic-references';
const API = '/api/v1/academic/config/';
const ALL = ['academic.courses.manage', 'clearance.subjects.manage', 'academic.sections.manage', 'academic.periods.manage',
  'clearance.teaching_assignments.manage'];
const TABS = ['Courses', 'Subjects', 'Class sections', 'Curriculum', 'Instructor subject assignments'];
const ASSIGN = 'Instructor subject assignments';
const EVIDENCE = process.env.CTUG_UI_EVIDENCE_DIR;
async function evidence(page, name) {
  if (!EVIDENCE) return;
  mkdirSync(EVIDENCE, { recursive: true });
  await page.evaluate(() => { window.scrollTo(0, 0); if (document.activeElement instanceof HTMLElement) document.activeElement.blur(); });
  await page.screenshot({ path: join(EVIDENCE, `${name}.jpg`), fullPage: true, type: 'jpeg', quality: 75 });
}

const listing = (rows, extra = {}) => ({ results: rows, page: 1, page_size: 50, has_next: false, total: rows.length, ...extra });
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Draft', school_year_id: 2, school_year_label: '2026–2027' };
const features = { curriculum_writes: true, teaching_assignments: true };

function world() {
  const course = (id, code, name, extra = {}) => ({ course_id: id, code, name, status: 'Active', version: 1, in_use: false, can_delete: true,
    references: { curricula: 0, sections: 0, offerings: 0 }, created_at: null, updated_at: null, ...extra });
  const subject = (id, code, title, units) => ({ subject_id: id, code, title, units, status: 'Active',
    version: 1, in_use: false, can_delete: true, references: { curriculum_entries: 0, offerings: 0 } });
  const section = (id, year, letter) => ({ section_id: id, name: `BSIT - ${year}${letter}`, short_name: `${year}${letter}`, year_level: year,
    section_letter: letter, course_id: 1, course_code: 'BSIT', course: { course_id: 1, code: 'BSIT', name: 'Bachelor of Science in Information Technology' },
    adviser: null, legacy_name: null, status: 'Active', version: 1, in_use: false, can_delete: true,
    references: { offerings: 0, onboardings: 0, participations: 0 } });
  const s = {
    courses: [course(1, 'BSIT', 'Bachelor of Science in Information Technology', { in_use: true, can_delete: false,
      references: { curricula: 1, sections: 2, offerings: 0 } })],
    subjects: [subject(5, 'CC 101', 'Introduction to Computing', '3.0'), subject(6, 'CC 102', 'Computer Programming 1', '3.0'),
      subject(7, 'CC 102L', 'Computer Programming 1 Laboratory', '1.0'), subject(8, 'GE 01', 'Understanding the Self', '3.0'),
      subject(9, 'NSTP 1', 'National Service Training Program 1', null), subject(10, 'CC 103', 'Computer Programming 2', '3.0')],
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

const subjectRef = (x) => ({ subject_id: x.subject_id, code: x.code, title: x.title, units: x.units, status: x.status });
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
  return { offering_id: o.offering_id, mis_code: o.mis_code ?? null, semester, // MT-05: the class's own code
    section: { section_id: sec.section_id, name: sec.name, short_name: sec.short_name, year_level: 1, section_letter: sec.section_letter, course_id: 1, course_code: 'BSIT' },
    subject: subjectRef(s.subjects.find((x) => x.subject_id === o.subject_id)), curriculum: { curriculum_id: 70, label: 'BSIT Curriculum 2026' },
    assignment, assignment_status: assignment ? 'assigned' : 'unassigned', ready_for_confirmation: Boolean(assignment && o.mis_code),
    can_change_assignment: true, mis_code_editable: !o.locked, unresolved_requirements: o.pending ?? 0, created_at: null };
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
    const mis = (o) => o.mis_code ?? null;
    const valid = mine.filter((o) => mis(o));
    const noMis = mine.filter((o) => !mis(o)).map((o) => code(o.subject_id));
    const unassigned = valid.filter((o) => !o.instructor).map((o) => mis(o));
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
        if ('lecture_units' in body || 'lab_units' in body) return respond({ error: { code: 'invalid_request' } }, 400); // retired
        const dec = (v) => (v == null ? null : Number(v).toFixed(1)); // the server answers DECIMAL(3,1) text
        if ('mis_code' in body) return respond({ error: { code: 'invalid_request' } }, 400); // MT-05: not a Subject field
        const made = s.subject(s.subjects.length + 20, body.code.toUpperCase(), body.title, dec(body.units));
        s.subjects.push(made); return respond(made, 201);
      }
      const editSubject = path.match(/subjects\/(\d+)\/$/);
      if (editSubject) {
        const x = s.subjects.find((row) => row.subject_id === Number(editSubject[1]));
        // Like Django (MT-05): a Subject has no MIS code; omitted fields are kept.
        if ('mis_code' in body) return respond({ error: { code: 'invalid_request' } }, 400);
        for (const field of ['code', 'title']) if (field in body) x[field] = body[field];
        if ('units' in body) x.units = body.units == null ? null : Number(body.units).toFixed(1);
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
      if (path === `${API}assignments/`) {
        // AC-V05/MT-05: Subjects with the MIS code of each class, for one class section, all or nothing; the class
        // records are created here. An existing class keeps its recorded code (null reuses it).
        const find = (id) => s.offerings.find((o) => o.section_id === body.section_id && o.subject_id === id);
        const conflict = (reason, details) => respond({ error: { code: 'configuration_conflict', reason, details } }, 409);
        const codeOf = (id) => s.subjects.find((x) => x.subject_id === id).code;
        const taken = body.subjects.map((x) => find(x.subject_id)).filter((o) => o && o.instructor);
        if (taken.length) return conflict('already_assigned', taken.map((o) => o.mis_code ?? codeOf(o.subject_id)));
        const recorded = body.subjects.filter((x) => find(x.subject_id)?.mis_code && x.mis_code !== null
          && x.mis_code !== find(x.subject_id).mis_code);
        if (recorded.length) return conflict('mis_code_recorded', recorded.map((x) => codeOf(x.subject_id)));
        const fresh = body.subjects.filter((x) => !find(x.subject_id)?.mis_code);
        const missing = fresh.filter((x) => !x.mis_code);
        if (missing.length) return conflict('mis_code_missing', missing.map((x) => codeOf(x.subject_id)));
        const used = s.offerings.filter((o) => o.mis_code).map((o) => o.mis_code.toLowerCase());
        const clash = fresh.filter((x, n) => used.includes(x.mis_code.toLowerCase())
          || fresh.findIndex((y) => y.mis_code.toLowerCase() === x.mis_code.toLowerCase()) !== n);
        if (clash.length) return conflict('mis_code_exists', clash.map((x) => x.mis_code));
        const made = body.subjects.map((x) => {
          let o = find(x.subject_id);
          if (!o) { o = { offering_id: 100 + s.offerings.length, section_id: body.section_id, subject_id: x.subject_id }; s.offerings.push(o); }
          if (!o.mis_code) o.mis_code = x.mis_code;
          o.instructor = body.instructor_account_id;
          return o;
        });
        return respond({ assigned: made.length, results: made.map((o) => offeringPayload(s, o)) }, 201);
      }
      const misCode = path.match(/offerings\/(\d+)\/mis-code\/$/);
      if (misCode) { // MT-05: one class's code, while no Student record references it
        const o = s.offerings.find((x) => x.offering_id === Number(misCode[1]));
        const conflict = (reason) => respond({ error: { code: 'configuration_conflict', reason } }, 409);
        if ((o.mis_code ?? null) !== body.expected_mis_code) return conflict('assignment_changed');
        if (o.locked) return conflict('mis_code_locked');
        if (s.offerings.some((x) => x !== o && x.mis_code?.toLowerCase() === body.mis_code.toLowerCase())) return conflict('mis_code_exists');
        o.mis_code = body.mis_code;
        return respond(offeringPayload(s, o));
      }
      return respond({ error: { code: 'not_found' } }, 404);
    }
    if (path === `${API}courses/`) return respond(listing(s.courses.filter((c) => !q || `${c.code} ${c.name}`.toLowerCase().includes(q))));
    if (path === `${API}subjects/`) {
      return respond(listing(s.subjects.filter((x) => !q || `${x.code} ${x.title}`.toLowerCase().includes(q))));
    }
    if (path === `${API}sections/`) return respond(listing(s.sections.filter((x) => !q || x.name.toLowerCase().includes(q))));
    if (path === `${API}sections/advisers/`) {
      s.adviserSearches.push(q);
      return respond({ results: s.instructors.filter((i) => !q || `${i.full_name} ${i.ctug_id}`.toLowerCase().includes(q)) });
    }
    if (path === `${API}curricula/`) return respond(listing(s.curricula.map((c) => curriculumPayload(s, c)), { features }));
    if (path === `${API}curricula/70/`) return respond({ ...curriculumPayload(s, s.curricula[0]), features });
    if (path === `${API}semesters/`) return respond({ results: [semester], features });
    if (path === `${API}readiness/`) return respond(readinessPayload(s, Number(url.searchParams.get('page') ?? 1)));
    if (path === `${API}assignments/sections/`) {
      return respond({ results: s.sections.filter((x) => !q || x.name.toLowerCase().includes(q)).map((x) => ({ section_id: x.section_id,
        name: x.name, short_name: x.short_name, year_level: x.year_level, section_letter: x.section_letter, course_id: 1, course_code: 'BSIT' })) });
    }
    if (path === `${API}assignments/subject-options/`) {
      const sid = Number(url.searchParams.get('section_id'));
      const sec = s.sections.find((x) => x.section_id === sid);
      const ref = { section_id: sid, name: sec.name, short_name: sec.short_name, year_level: 1, section_letter: sec.section_letter,
        course_id: 1, course_code: 'BSIT' };
      const c = s.curricula[0];
      if (!c) return respond({ semester, section: ref, curriculum: null, blocker: 'no_curriculum', results: [], features });
      const results = c.first.map((id, n) => {
        const x = s.subjects.find((row) => row.subject_id === id);
        const o = s.offerings.find((row) => row.section_id === sid && row.subject_id === id);
        const instructor = o?.instructor ? s.instructors.find((i) => i.account_id === o.instructor) : null;
        return { ...subjectRef(x), mis_code: o?.mis_code ?? null, curriculum_subject_id: 200 + n, offering_id: o?.offering_id ?? null,
          instructor, state: instructor ? 'assigned' : 'available', problem: null };
      }).filter((x) => !q || `${x.mis_code ?? ''} ${x.code} ${x.title}`.toLowerCase().includes(q));
      return respond({ semester, section: ref, curriculum: { curriculum_id: 70, label: c.label }, blocker: null, results, features });
    }
    if (path === `${API}assignments/subjects/`) {
      const assignment = url.searchParams.get('assignment');
      let rows = s.offerings.map((o) => offeringPayload(s, o));
      const counts = { total: rows.length, assigned: rows.filter((o) => o.assignment).length, unassigned: rows.filter((o) => !o.assignment).length };
      if (assignment) rows = rows.filter((o) => o.assignment_status === assignment);
      const sid = url.searchParams.get('section_id');
      if (sid) rows = rows.filter((o) => o.section.section_id === Number(sid));
      if (q) {
        rows = rows.filter((o) => `${o.mis_code} ${o.subject.code} ${o.subject.title} ${o.assignment?.instructor.full_name ?? ''}`
          .toLowerCase().includes(q));
      }
      return respond(listing(rows, { semester, counts, features }));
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
const seedCurriculum = (s) => {
  s.curricula.push({ id: 70, label: 'BSIT Curriculum 2026', first: [5, 6, 7, 8, 9], second: [10] }); // MT-05: no Subject MIS codes
};

test('exactly five interfaces, each shown only for its exact permission code; Subject offerings removed', async () => {
  const full = server();
  await scene(full.handle, async (page) => {
    await page.getByRole('tablist', { name: 'Academic configuration' }).waitFor();
    assert.deepEqual(await page.getByRole('tab').allTextContents(), ['School years & semesters (Soon)', ...TABS]);
    assert.equal(await page.getByRole('tab', { name: 'Subject offerings' }).count(), 0); // AC-V03
    assert.equal(await page.getByRole('tab', { name: 'Instructor assignments', exact: true }).count(), 0); // AC-V05 rename
  }, VIEW);
  const subjectsOnly = server({ permissions: ['clearance.subjects.manage'] });
  await scene(subjectsOnly.handle, async (page) => {
    await page.getByRole('heading', { name: 'Subjects', level: 2 }).waitFor();
    assert.equal(await page.getByRole('tablist', { name: 'Academic configuration' }).count(), 0);
    await page.getByRole('table', { name: 'Subjects' }).waitFor();
    assert.equal(await page.getByRole('link', { name: 'Academic configuration' }).getAttribute('href'),
      '/dashboard?view=academic-references&tab=subjects');
  }, VIEW);
});

test('the academic module keeps tab URLs, keyboard focus, history and reload', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    const nav = page.getByRole('navigation', { name: 'Dashboard navigation' });
    const module = nav.getByRole('link', { name: 'Academic configuration' });
    assert.equal(await module.getAttribute('aria-current'), 'page');
    const tabs = page.getByRole('tablist', { name: 'Academic configuration' });
    const subjects = tabs.getByRole('tab', { name: 'Subjects', exact: true });
    await subjects.focus();
    await subjects.press('ArrowRight');
    const sections = tabs.getByRole('tab', { name: 'Class sections', exact: true });
    assert.equal(await sections.getAttribute('aria-selected'), 'true');
    assert.equal(await sections.evaluate((element) => element === document.activeElement), true);
    assert.equal(new URL(page.url()).searchParams.get('tab'), 'sections');
    await page.goBack();
    assert.equal(await subjects.getAttribute('aria-selected'), 'true');
    await page.goForward();
    assert.equal(await sections.getAttribute('aria-selected'), 'true');
    await page.reload();
    assert.equal(await sections.getAttribute('aria-selected'), 'true');
    await page.getByRole('table', { name: 'Class sections' }).waitFor();
  }, VIEW + '&tab=subjects');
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
    await page.getByRole('dialog').getByText('2 class sections · 1 curricula · 0 assigned class subjects').waitFor();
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

test('subjects: one decimal Units input and one Units column replace lecture and laboratory units (AC-V06)', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await tab(page, 'Subjects');
    const table = page.getByRole('table', { name: 'Subjects' });
    await table.waitFor();
    assert.deepEqual(await page.locator('table thead th').allTextContents(),
      ['Subject code', 'Title / Description', 'Units', 'Status', 'Actions']); // MT-05: no MIS code column
    const cell = async (name) => (await page.getByRole('row', { name }).locator('td').nth(2).textContent()).trim();
    assert.deepEqual([await cell(/NSTP 1/), await cell(/CC 102L/), await cell(/CC 101/)], ['—', '1.0', '3.0']); // one decimal; none is never zero
    const units = page.getByLabel('Units', { exact: true });
    assert.deepEqual(await units.evaluate((el) => [el.tagName, el.type, el.min, el.max, el.step, el.inputMode, el.disabled]),
      ['INPUT', 'number', '0', '30', '0.1', 'decimal', false]);
    assert.equal(await page.getByLabel('Lecture units').count(), 0);
    assert.equal(await page.getByLabel('Laboratory units').count(), 0);
    assert.equal(await page.locator('form select[id$="units"]').count(), 0); // never a dropdown
    assert.equal(await page.getByText(/classification/i).count(), 0);
    const code = page.getByLabel('Subject code', { exact: true });
    const title = page.getByLabel('Title / Description', { exact: true });
    await code.fill('CC 102'); await title.fill('Computer Programming 1');
    for (const [raw, message] of [['3.25', 'Use at most one decimal place, for example 1.5.'], ['31', 'Enter a value from 0 to 30.'],
      ['-1', 'Enter a value from 0 to 30.']]) {
      await units.fill(raw);
      await page.getByRole('button', { name: 'Add subject' }).click();
      await page.getByText(message).waitFor();
    }
    assert.equal(fake.s.posts.length, 0); // refused locally, nothing sent, nothing rounded
    await evidence(page, '01b-subject-invalid-units');
    const add = async (subjectCode, subjectTitle, raw, sent) => {
      await code.fill(subjectCode); await title.fill(subjectTitle); await units.fill(raw);
      await page.getByRole('button', { name: 'Add subject' }).click();
      await page.getByText(`${subjectCode} was added. This change is audited.`).waitFor();
      assert.deepEqual(fake.s.posts.at(-1).body, { code: subjectCode, title: subjectTitle, units: sent });
    };
    await add('CC 102', 'Computer Programming 1', '3', '3');
    await evidence(page, '01a-subject-units');
    await add('CC 103L', 'Computer Programming 2 Laboratory', '1.5', '1.5');
    await add('GE 10', 'Orientation', '0', '0'); // a recorded zero
    await add('NSTP 2', 'National Service Training Program 2', '', null); // empty -> null, never zero
    assert.deepEqual([await cell(/CC 103L/), await cell(/GE 10/), await cell(/NSTP 2/)], ['1.5', '0.0', '—']);
    // Editing uses the same input and checks.
    await page.getByRole('row', { name: /GE 01/ }).getByRole('button', { name: /^Edit/ }).click();
    const dialog = page.getByRole('dialog');
    assert.equal(await dialog.getByLabel('Units', { exact: true }).inputValue(), '3.0'); // stored value kept
    await dialog.getByLabel('Units', { exact: true }).fill('2.55');
    await dialog.getByRole('button', { name: 'Save changes' }).click();
    await dialog.getByText('Use at most one decimal place, for example 1.5.').waitFor();
    assert.equal(fake.s.posts.length, 4);
    await evidence(page, '02-subjects');
  }, VIEW);
});

// CHANGED EXPECTATION (MT-05, 4 Dec 2026): a Subject has no MIS code; each class's code is entered in Instructor
// Subject Assignments.
test('MT-05: Subjects have no MIS code field and are searched by subject code or description', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await tab(page, 'Subjects');
    await page.getByText(/MIS codes belong to each class and are entered in Instructor Subject Assignments/).waitFor();
    assert.equal(await page.getByLabel('MIS code', { exact: true }).count(), 0);
    await page.getByLabel('Subject code', { exact: true }).fill('CC-212');
    await page.getByLabel('Title / Description', { exact: true }).fill('Computer Programming');
    await page.getByRole('button', { name: 'Add subject' }).click();
    await page.getByText('CC-212 was added. This change is audited.').waitFor();
    assert.deepEqual(fake.s.posts.at(-1).body, { code: 'CC-212', title: 'Computer Programming', units: null });
    const table = page.getByRole('table', { name: 'Subjects' });
    const search = page.getByLabel('Search subject code or description');
    await search.fill('computer programming');
    const row = table.getByRole('row', { name: /CC-212/ });
    await row.waitFor();
    await row.getByRole('button', { name: 'Edit CC-212' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('Title / Description', { exact: true }).waitFor();
    assert.equal(await dialog.getByLabel('MIS code', { exact: true }).count(), 0);
    await dialog.getByLabel('Title / Description', { exact: true }).fill('Computer Programming 1');
    await dialog.getByRole('button', { name: 'Save changes' }).click();
    await dialog.waitFor({ state: 'hidden' });
    assert.deepEqual(fake.s.posts.at(-1).body, { code: 'CC-212', title: 'Computer Programming 1', units: null, expected_version: 1 });
    await evidence(page, '02b-subject-without-mis-code');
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
    await page.getByText(/BSIT Curriculum 2026 was created for BSIT year 1 and can be used for instructor subject assignments now./).waitFor();
    assert.deepEqual(fake.s.posts.at(-1).body, { section_id: 4, label: 'BSIT Curriculum 2026', first_term_subject_ids: [5, 6, 7, 9],
      second_term_subject_ids: [10] });
    const row = page.getByRole('row', { name: /BSIT Curriculum 2026/ });
    assert.deepEqual((await row.locator('td').allTextContents()).slice(1, 5).map((t) => t.trim()), ['BSIT · Year 1', '1A, 1B', '4', '1']);
    await evidence(page, '04-curriculum-list');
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
    await tab(page, ASSIGN); // Academic Readiness is retained inside Instructor subject assignments (AC-V03)
    const table = page.getByRole('table', { name: 'Academic readiness by class section' });
    await table.waitFor();
    assert.deepEqual(await table.locator('thead th').allTextContents(),
      ['Class section', 'Required subjects', 'Valid subjects', 'Assigned subjects', 'Status']);
    const cells = async (name) => (await table.getByRole('row', { name: new RegExp(name) }).locator('td').allTextContents()).map((t) => t.trim());
    assert.deepEqual((await cells('BSIT - 1A')).slice(0, 3), ['5', '5', '5']);
    assert.match((await cells('BSIT - 1A'))[3], /Ready/);
    assert.deepEqual((await cells('BSIT - 1B')).slice(0, 3), ['5', '2', '1']);
    assert.match((await cells('BSIT - 1B'))[3],
      /Incomplete.*Subjects not yet assigned to an instructor: GE 01, NSTP 1.*Class has no MIS code: CC 102L.*No instructor assigned: 10032/s);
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
    await tab(page, ASSIGN);
    const rows = page.getByRole('table', { name: 'Academic readiness by class section' }).locator('tbody tr');
    const pager = page.getByRole('navigation', { name: 'Academic readiness pages' });
    const total = page.getByText(/51 not configured, of 51 active class sections assessed/);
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

test('instructor subject assignments: pending clearance requirements block reassignment and revocation with counts only', async () => {
  const fake = server({ seed: (s) => {
    seedCurriculum(s);
    s.offerings.push({ offering_id: 101, mis_code: '010022', section_id: 4, subject_id: 6, instructor: 31, pending: 2 });
  } });
  await scene(fake.handle, async (page) => {
    await tab(page, ASSIGN);
    const row = page.getByRole('table', { name: ASSIGN }).getByRole('row', { name: /010022/ });
    await row.getByRole('button', { name: /^Reassign/ }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByText('This subject cannot be reassigned yet.').waitFor();
    await dialog.getByText(/2 students' clearance requirements for this subject are still pending with the current instructor/).waitFor();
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

test('instructor subject assignments: instructor, period, searchable class section and subjects, removal, one atomic request', async () => {
  const fake = server({ seed: seedCurriculum });
  await scene(fake.handle, async (page) => {
    await tab(page, ASSIGN);
    await page.getByRole('heading', { name: 'Assign subjects' }).waitFor();
    assert.equal(await page.getByLabel('School year', { exact: true }).inputValue(), '2'); // existing selectors
    assert.equal(await page.getByLabel('Semester', { exact: true }).inputValue(), '9');
    await page.getByLabel('Search name or CTU-G ID').first().fill('7261001');
    await page.getByRole('radio', { name: /Maria Santos/ }).check();
    await page.getByText(/Selected:\s*Maria Santos/).waitFor();
    await page.getByLabel('Search class section', { exact: true }).fill('1a');
    await page.getByLabel('Class section', { exact: true }).selectOption('4');
    const subjects = page.getByRole('group', { name: /^Subjects/ });
    await subjects.getByText('BSIT Curriculum 2026').waitFor();
    const search = subjects.getByLabel('Search subject code, title / description or class MIS code');
    for (const [q, label] of [['cc 101', /^CC 101 · Introduction to Computing/], ['cc 102', /^CC 102 · Computer Programming 1\s*New class/],
      ['laboratory', /^CC 102L · Computer Programming 1 Laboratory/], ['understanding', /^GE 01 · Understanding the Self/]]) {
      await search.fill(q); // subject code and title / description
      await subjects.getByRole('checkbox', { name: label }).check();
    }
    await subjects.getByText('New class: enter its MIS code').first().waitFor();
    await search.fill('');
    const selected = subjects.getByRole('table', { name: 'Selected subjects' });
    // MT-05: each selected row shows Subject Code, Title, Units, an MIS Code input and Remove.
    assert.deepEqual(await selected.locator('thead th').allTextContents(), ['Subject Code', 'Title / Description', 'Units', 'MIS Code', 'Action']);
    assert.equal(await selected.locator('tbody tr').count(), 4); // kept after clearing the search
    await selected.getByRole('button', { name: /Remove GE 01 · Understanding the Self/ }).click();
    assert.deepEqual((await selected.locator('tbody tr').first().locator('td').allTextContents()).slice(0, 3),
      ['CC 101', 'Introduction to Computing', '3.0']);
    const mis = (code) => selected.getByLabel(`MIS code of the ${code} class`, { exact: true });
    await page.getByText(/Current assignments:\s*0 · After assigning:\s*3/).waitFor();
    const assign = page.getByRole('button', { name: 'Assign subjects', exact: true });
    await assign.click(); // every new class needs its code: refused locally, nothing sent
    await page.getByRole('alert').filter({ hasText: 'Check the MIS code of each selected new class.' }).waitFor();
    assert.equal(await selected.getByText('Enter the MIS code of this class.').count(), 3);
    assert.equal(await mis('CC 101').getAttribute('aria-invalid'), 'true');
    await mis('CC 101').fill('０１'); await mis('CC 102').fill('GT61'); await mis('CC 102L').fill('gt61');
    await assign.click();
    await selected.getByText('Use 1 to 20 ASCII letters, digits or internal hyphens.').waitFor();
    await selected.getByText('Use a different MIS code for each class.').waitFor(); // one code per class, any case
    assert.equal(fake.s.posts.length, 0);
    await mis('CC 101').fill(' 0GT60\u3000'); await mis('CC 102L').fill('gT-062');
    await evidence(page, '06-instructor-subject-assignments-form');
    await assign.click();
    const confirm = page.getByRole('dialog');
    await confirm.getByText(/nothing is assigned/).waitFor();
    await confirm.getByText('0GT60 · CC 101 · Introduction to Computing (new class)').waitFor(); // trimmed; zero and case kept
    await confirm.getByRole('button', { name: 'Assign subjects' }).click();
    await page.getByText('3 subjects were assigned to Maria Santos (CTU-G ID 7261001) for BSIT - 1A.').waitFor();
    assert.deepEqual(fake.s.posts.at(-1).body, { instructor_account_id: 31, school_year_id: 2, semester_id: 9, section_id: 4,
      subjects: [{ subject_id: 5, mis_code: '0GT60' }, { subject_id: 6, mis_code: 'GT61' }, { subject_id: 7, mis_code: 'gT-062' }] });
    assert.equal(fake.s.posts.length, 1);
  }, VIEW);
});

test('instructor subject assignments table: separate Title / Description column, search, filters and cross-section rows', async () => {
  const fake = server({ seed: (s) => {
    seedCurriculum(s);
    s.offerings.push({ offering_id: 101, mis_code: '010021', section_id: 4, subject_id: 5, instructor: 31, locked: true },
      { offering_id: 102, mis_code: '010022', section_id: 4, subject_id: 6, instructor: 31 },
      { offering_id: 103, mis_code: '010031', section_id: 14, subject_id: 5, instructor: 32 },
      { offering_id: 104, mis_code: '010033', section_id: 14, subject_id: 7, instructor: 32 },
      { offering_id: 105, mis_code: '010032', section_id: 14, subject_id: 6, instructor: null });
  } });
  await scene(fake.handle, async (page) => {
    await tab(page, ASSIGN);
    const table = page.getByRole('table', { name: ASSIGN });
    await table.waitFor();
    assert.deepEqual(await table.locator('thead th').allTextContents(),
      ['Instructor', 'MIS Code', 'Subject Code', 'Title / Description', 'Class Section', 'Actions']);
    const rows = async () => (await table.locator('tbody tr').all()).length;
    const cells = async (n) => (await table.locator('tbody tr').nth(n).locator('td').allTextContents()).map((t) => t.trim());
    assert.deepEqual((await cells(0)).slice(0, 5), ['Maria SantosCTU-G ID 7261001', '010021', 'CC 101', 'Introduction to Computing', 'BSIT - 1A']);
    // MT-05: the same subject in another class section has that class's own MIS code.
    assert.deepEqual((await cells(2)).slice(1, 5), ['010031', 'CC 101', 'Introduction to Computing', 'BSIT - 1B']);
    assert.deepEqual((await cells(3)).slice(0, 5), ['Jose ReyesCTU-G ID 7261002', '010033', 'CC 102L', 'Computer Programming 1 Laboratory', 'BSIT - 1B']);
    assert.equal((await cells(4))[0], 'Not assigned');
    await page.getByText(/5\s*classes · 4\s*assigned ·\s*1\s*without an instructor/).waitFor();
    await evidence(page, '06-instructor-subject-assignments-table');
    const search = page.getByLabel('Search MIS code, subject, title or instructor');
    await search.fill('cc 101');
    await table.locator('tbody tr').nth(1).getByRole('cell', { name: 'BSIT - 1B', exact: true }).waitFor();
    assert.equal(await rows(), 2);
    await search.fill('010033'); // a class MIS code
    await table.getByRole('cell', { name: 'CC 102L', exact: true }).waitFor();
    assert.equal(await rows(), 1);
    await search.fill('laboratory');
    await table.getByRole('cell', { name: 'CC 102L', exact: true }).waitFor();
    assert.equal(await rows(), 1);
    await search.fill('');
    await page.getByLabel('Assignment status').selectOption('unassigned');
    await table.getByRole('cell', { name: 'Not assigned' }).waitFor();
    assert.equal(await rows(), 1);
    await page.getByLabel('Assignment status').selectOption('');
    await page.getByLabel('Filter by class section', { exact: true }).selectOption('4');
    await table.locator('tbody tr').nth(1).getByRole('cell', { name: '010022', exact: true }).waitFor();
    assert.equal(await rows(), 2);
    await table.getByRole('row', { name: /010022/ }).getByRole('button', { name: /^History/ }).waitFor(); // existing actions remain
    await table.getByRole('row', { name: /010022/ }).getByRole('button', { name: /^Revoke/ }).waitFor();
    // MT-05: a class referenced by Student records keeps its code; an unreferenced one is corrected alone.
    assert.equal(await table.getByRole('row', { name: /010021/ }).getByRole('button', { name: /^Correct MIS code/ }).count(), 0);
    await table.getByRole('row', { name: /010022/ }).getByRole('button', { name: /^Correct MIS code/ }).click();
    const dialog = page.getByRole('dialog');
    const input = dialog.getByLabel('MIS code', { exact: true });
    assert.equal(await input.inputValue(), '010022');
    const save = dialog.getByRole('button', { name: 'Save MIS code' });
    assert.equal(await save.isDisabled(), true); // unchanged
    await input.fill('GT 62');
    await dialog.getByText('Use 1 to 20 ASCII letters, digits or internal hyphens.').waitFor();
    assert.equal(await save.isDisabled(), true);
    await input.fill('010031'); // another class's code
    await save.click();
    await dialog.getByText(/This MIS code is already used by another class this semester\./).waitFor();
    await input.fill(' 0gT-62 ');
    await evidence(page, '06b-correct-class-mis-code');
    await save.click();
    await dialog.waitFor({ state: 'hidden' });
    assert.match(fake.s.posts.at(-1).path, /offerings\/102\/mis-code\/$/);
    assert.deepEqual(fake.s.posts.at(-1).body, { mis_code: '0gT-62', expected_mis_code: '010022' });
    await table.getByRole('cell', { name: '0gT-62', exact: true }).waitFor();
    assert.equal(fake.s.offerings.find((o) => o.offering_id === 103).mis_code, '010031'); // other classes unchanged
  }, VIEW);
});

test('instructor subject assignments: an already assigned subject refuses the whole request and nothing changes', async () => {
  const fake = server({ seed: (s) => {
    seedCurriculum(s);
    s.offerings.push({ offering_id: 101, mis_code: '010022', section_id: 4, subject_id: 6, instructor: 32 },
      { offering_id: 103, mis_code: '010023', section_id: 4, subject_id: 7, instructor: null }); // an existing class
  } });
  await scene(fake.handle, async (page) => {
    await tab(page, ASSIGN);
    await page.getByRole('radio', { name: /Maria Santos/ }).check();
    await page.getByLabel('Class section', { exact: true }).selectOption('4');
    const subjects = page.getByRole('group', { name: /^Subjects/ });
    await subjects.getByText(/Already assigned to Jose Reyes/).waitFor();
    assert.equal(await subjects.getByRole('checkbox', { name: /^CC 102 · Computer Programming 1\s*Class MIS code 010022/ }).isDisabled(), true);
    await subjects.getByRole('checkbox', { name: /^CC 101 · / }).check();
    await subjects.getByRole('checkbox', { name: /^CC 102L · .*Class MIS code 010023/ }).check();
    const selected = subjects.getByRole('table', { name: 'Selected subjects' });
    await selected.getByText('Recorded for this class').waitFor(); // MT-05: the existing class's code is reused, read only
    assert.equal(await selected.getByLabel('MIS code of the CC 102L class', { exact: true }).count(), 0);
    await selected.getByLabel('MIS code of the CC 101 class', { exact: true }).fill('GT61');
    // Someone else assigns CC 101 meanwhile: the server refuses the whole request.
    fake.s.offerings.push({ offering_id: 102, mis_code: '010021', section_id: 4, subject_id: 5, instructor: 32 });
    await page.getByRole('button', { name: 'Assign subjects', exact: true }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Assign subjects' }).click();
    await page.getByRole('dialog').getByText(/A selected subject already has an instructor in this class section\. Use Reassign for it\. \(010021\)/).waitFor();
    assert.deepEqual(fake.s.posts.at(-1).body.subjects, [{ subject_id: 5, mis_code: 'GT61' }, { subject_id: 7, mis_code: null }]);
    assert.equal(fake.s.offerings.find((o) => o.offering_id === 102).instructor, 32);
    assert.equal(fake.s.offerings.find((o) => o.offering_id === 103).instructor, null); // nothing partial
    assert.equal(fake.s.posts.length, 1); // never retried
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
