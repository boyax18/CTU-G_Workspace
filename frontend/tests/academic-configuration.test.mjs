// Academic configuration client and contract. Every request is mocked.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const hooks = registerHooks({
  load(url, _context, nextLoad) {
    if (url.endsWith('.ts')) {
      const { outputText } = ts.transpileModule(readFileSync(new URL(url), 'utf8'), {
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ESNext },
      });
      return { format: 'module', source: outputText, shortCircuit: true };
    }
    return nextLoad(url);
  },
});
const config = await import('../src/features/academic/academicConfigurationConfig.ts');
const api = await import('../src/features/academic/academicConfigurationApi.ts');
const { MIS_CODE_RULE, normalizeMis } = await import('../src/features/academic/misCode.ts');
const navigation = await import('../src/features/dashboard/navigation.ts');
hooks.deregister();

const ROOT = '/api/v1/academic/config/';
const reply = (status, body) => ({ ok: status >= 200 && status < 300, status, headers: new Headers(), json: async () => {
  if (body === undefined) throw new SyntaxError('not json');
  return body;
} });
async function withFetch(handler, run) {
  const calls = [];
  const before = globalThis.fetch;
  globalThis.fetch = async (path, init = {}) => {
    calls.push({ path, method: init.method ?? 'GET', body: init.body, headers: init.headers ?? {} });
    if (path === '/api/v1/auth/csrf/') return reply(200, { csrfToken: 'tok' });
    return handler(path, init);
  };
  try { return await run(calls); } finally { globalThis.fetch = before; }
}
const posts = (calls) => calls.filter((c) => c.method === 'POST');
const course = (overrides = {}) => ({ course_id: 3, code: 'BSIT', name: 'Information Technology', status: 'Active', version: 1,
  in_use: false, can_delete: true, references: { curricula: 0, sections: 0, offerings: 0 }, created_at: null, updated_at: null,
  ...overrides });
const subject = (overrides = {}) => ({ subject_id: 5, code: 'IT 101', title: 'Introduction', lecture_units: '2.0', lab_units: null, mis_code: null,
  status: 'Active', version: 1, in_use: false, can_delete: true, references: { curriculum_entries: 0, offerings: 0 }, ...overrides });
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Draft', school_year_id: 2, school_year_label: '2026–2027' };
const sectionRef = { section_id: 4, name: 'BSIT - 1A', short_name: '1A', year_level: 1, section_letter: 'A', course_id: 3, course_code: 'BSIT' };
const offering = (overrides = {}) => ({ offering_id: 11, mis_code: '010024', semester, section: sectionRef,
  subject: { subject_id: 5, code: 'IT 101', title: 'Introduction', lecture_units: '3.0', lab_units: null, status: 'Active' },
  curriculum: { curriculum_id: 7, label: '2024' }, assignment: null, assignment_status: 'unassigned', ready_for_confirmation: false,
  can_edit: true, can_remove: true, unresolved_requirements: 0, created_at: null, ...overrides });

test('every switch is off by default and the navigation item stays "Soon"', () => {
  for (const name of ['ACADEMIC_CONFIGURATION_ENABLED', 'ACADEMIC_CURRICULUM_WRITES_ENABLED', 'ACADEMIC_OFFERING_WRITES_ENABLED',
    'ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED']) assert.equal(config[name], false, name);
  const text = readFileSync(new URL('../src/features/academic/academicConfigurationConfig.ts', import.meta.url), 'utf8');
  for (const flag of ['CURRICULUM_WRITES', 'OFFERING_WRITES', 'TEACHING_ASSIGNMENTS']) {
    assert.match(text, new RegExp(`ACADEMIC_CONFIGURATION_ENABLED\\s*&& flag\\(import\\.meta\\.env\\?\\.VITE_WORKSPACE_ACADEMIC_${flag}_ENABLED\\)`));
  }
  const item = navigation.getDashboardItem('academic-references');
  assert.equal(item.integration, 'planned');
  assert.equal(item.label, 'Academic configuration');
  assert.equal(navigation.canOpenDashboardView('academic-references', ['academic.catalogue.read']), false);
  assert.equal(navigation.canOpenDashboardView('academic-references', ['clearance.subjects.manage']), true);
  assert.equal(navigation.canOpenDashboardView('academic-references', ['academic.advisers.manage']), false);
  assert.deepEqual(config.AREA_CODES, { courses: 'academic.courses.manage', subjects: 'clearance.subjects.manage',
    sections: 'academic.sections.manage', curricula: 'academic.courses.manage', offerings: 'academic.periods.manage',
    teaching: 'clearance.teaching_assignments.manage' });
});

test('no request is sent while the configuration switch is off', async () => {
  await withFetch(() => { throw new Error('must not fetch'); }, async (calls) => {
    await assert.rejects(api.listCourses(), (e) => e.code === 'academic_configuration_unavailable');
    await assert.rejects(api.createCourse({ code: 'BSIT', name: 'IT' }), (e) => e.code === 'academic_configuration_unavailable');
    assert.equal(calls.length, 0);
  });
});

test('strict parsing accepts the server shape and rejects anything else', () => {
  assert.equal(api.parseCourse(course()).code, 'BSIT');
  assert.equal(api.parseSubject(subject()).lecture_units, '2.0');
  assert.equal(api.parseSubject(subject()).mis_code, null);
  for (const bad of [course({ status: 'Deleted' }), course({ course_id: 0 }), course({ references: null }), course({ code: '' }),
    course({ can_delete: 'yes' })]) {
    assert.throws(() => api.parseCourse(bad));
  }
  for (const bad of [subject({ lecture_units: 3 }), subject({ lecture_units: '3' }), subject({ lab_units: '100.0' }),
    subject({ lab_units: '1.0' }), subject({ classification: 'GE' }), subject({ mis_code: 1 }), subject({ mis_code: '１' })]) {
    assert.throws(() => api.parseSubject(bad));
  }
  assert.equal(api.parseOffering(offering()).mis_code, '010024'); // leading zero preserved as text
  assert.equal(api.parseOffering(offering({ mis_code: null })).mis_code, null); // legacy offering without a code
  for (const bad of [offering({ semester: { ...semester, status: 'Reopened' } }), offering({ mis_code: 'has space', ready_for_confirmation: true }),
    offering({ mis_code: 10024 }), offering({ assignment_status: 'maybe' }), offering({ section: { ...sectionRef, section_letter: 'E' } })]) {
    assert.throws(() => api.parseOffering(bad));
  }
  assert.deepEqual(api.parseFeatures({ curriculum_writes: 'true', offering_writes: true }),
    { curriculum_writes: false, offering_writes: true, teaching_assignments: false });
  assert.equal(api.formatUnits(null), '—'); // missing units are never shown as zero
  assert.equal(api.formatUnits('3.0'), '3');
  assert.equal(api.formatUnits('1.5'), '1.5');
});

test('refusals use allowlisted codes, reasons, record codes and field text only', () => {
  const conflict = api.parseConfigError(409, { error: { code: 'configuration_conflict', reason: 'in_use', message: '<b>x</b>' } });
  assert.deepEqual([conflict.code, conflict.reason], ['configuration_conflict', 'in_use']);
  assert.equal(api.parseConfigError(409, { error: { reason: 'drop_tables' } }).reason, '');
  assert.equal(api.parseConfigError(503, { error: { code: 'feature_disabled' } }).code, 'feature_disabled');
  assert.equal(api.parseConfigError(403, { error: { code: 'access_denied', reason: 'admin_context_required' } }).reason,
    'admin_context_required');
  const fields = api.parseConfigError(400, { error: { fields: { code: ['<img src=x>'], name: ['Enter a name.'], password: ['x'],
    adviser_account_id: ['Choose an eligible Instructor.'],
    'rows.1.mis_code': ['Enter the official MIS code: 1 to 20 letters, digits or hyphens.'], 'rows.x.mis_code': ['x'] } } }).fields;
  assert.deepEqual(fields, { code: 'Check this value.', name: 'Enter a name.',
    adviser_account_id: 'Choose an eligible Instructor.',
    'rows.1.mis_code': 'Enter the official MIS code: 1 to 20 letters, digits or hyphens.' });
  assert.equal(api.configErrorText(new api.ConfigApiError('x', conflict)),
    'This change is unavailable while the record is in use.');
  const mis = api.parseConfigError(409, { error: { reason: 'mis_code_exists', details: ['10021', '<script>'] } });
  assert.equal(api.configErrorText(new api.ConfigApiError('x', mis)),
    'This MIS code is already used by another offering this semester. (10021)'); // unsafe detail dropped
  const both = api.parseConfigError(400, { error: { fields: { lecture_units: ['Choose lecture units or laboratory units, not both.'] } } });
  assert.equal(both.fields.lecture_units, 'Choose lecture units or laboratory units, not both.');
});

async function loadHelpers() {
  const hooks2 = registerHooks({ load(url, _c, next) {
    if (url.endsWith('.ts')) {
      return { format: 'module', shortCircuit: true, source: ts.transpileModule(readFileSync(new URL(url), 'utf8'),
        { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ESNext } }).outputText };
    }
    return next(url);
  } });
  const helpers = await import('../src/features/academic/config/configHelpers.ts');
  hooks2.deregister();
  return helpers;
}

test('AC-R01: lecture and laboratory units are editable numeric inputs that disable each other', async () => {
  const helpers = await loadHelpers();
  // CHANGED EXPECTATION (AC-R01): the numeric dropdowns and their option generator were removed.
  assert.equal(helpers.unitOptions, undefined);
  const tsx = readFileSync(new URL('../src/features/academic/config/DefinitionTabs.tsx', import.meta.url), 'utf8');
  assert.match(tsx, /type="number" inputMode="decimal" min=\{UNIT_MIN\} max=\{UNIT_MAX\} step=\{UNIT_STEP\}/);
  assert.doesNotMatch(tsx, /name="lecture_units"[^>]*options=|empty="None"/); // no dropdown for either unit field
  assert.doesNotMatch(tsx, /classification/i); // retired from the subject interface
  assert.deepEqual([helpers.UNIT_MIN, helpers.UNIT_MAX, helpers.UNIT_STEP], [0, 30, '0.1']); // backend DECIMAL(3,1), CHECK 0-30
  assert.deepEqual(helpers.exclusiveUnits({ lecture_units: '3', lab_units: '' }), { lectureDisabled: false, labDisabled: true });
  assert.deepEqual(helpers.exclusiveUnits({ lecture_units: '', lab_units: '1' }), { lectureDisabled: true, labDisabled: false });
  assert.deepEqual(helpers.exclusiveUnits({ lecture_units: '', lab_units: '' }), { lectureDisabled: false, labDisabled: false });
  assert.deepEqual(helpers.exclusiveUnits({ lecture_units: '0', lab_units: '' }), { lectureDisabled: false, labDisabled: true }); // zero is a value
  assert.deepEqual(helpers.exclusiveUnits({ lecture_units: '', lecture_units__unreadable: '1', lab_units: '' }),
    { lectureDisabled: false, labDisabled: true }); // unreadable text still occupies the field
  const ok = (raw) => helpers.checkUnits(raw);
  for (const [raw, value] of [['', null], ['  ', null], [undefined, null], ['3', '3'], ['1.5', '1.5'], ['0', '0'], ['30', '30'],
    ['3.10', '3.10'], ['12.5', '12.5']]) {
    assert.deepEqual(ok(raw), { ok: true, value }, String(raw)); // empty stays empty (NULL), never zero
  }
  const M = helpers.UNIT_MESSAGES;
  for (const [raw, message] of [['3.15', M.precision], ['0.05', M.precision], ['30.1', M.range], ['31', M.range], ['-1', M.range],
    ['-0', M.range], ['abc', M.invalid], ['1e1', M.invalid], ['+3', M.invalid], ['.5', M.invalid], ['5.', M.invalid], ['3,5', M.invalid]]) {
    assert.deepEqual(ok(raw), { ok: false, message }, raw); // refused, never rounded or narrowed
  }
  assert.deepEqual(helpers.checkUnits('', true), { ok: false, message: M.invalid });
  assert.deepEqual(helpers.subjectUnitErrors({ lecture_units: '3', lab_units: '' }), {});
  assert.deepEqual(helpers.subjectUnitErrors({ lecture_units: '', lab_units: '' }), {});
  assert.deepEqual(Object.keys(helpers.subjectUnitErrors({ lecture_units: '3', lab_units: '1' })), ['lecture_units', 'lab_units']);
  assert.deepEqual(helpers.subjectUnitErrors({ lecture_units: '3.25', lab_units: '' }), { lecture_units: M.precision });
  // Creation and editing share the same checks.
  const ui = readFileSync(new URL('../src/features/academic/config/configUi.tsx', import.meta.url), 'utf8');
  assert.match(ui, /validate=\{props\.validate\}/);
  assert.match(tsx, /validate=\{subjectFieldErrors\}/);
  const panel = readFileSync(new URL('../src/features/academic/AcademicSettingsPanel.tsx', import.meta.url), 'utf8');
  const labels = [...panel.matchAll(/\{ id: '([a-z]+)', label: '([^']+)'/g)].map((m) => m[2]);
  assert.deepEqual(labels, ['Courses', 'Subjects', 'Class sections', 'Curriculum', 'Subject offerings', 'Instructor assignments']);
});

test('Subject MIS codes and class-section advisers use their nullable record contracts', async () => {
  const helpers = await loadHelpers();
  for (const mis_code of ['', '\u3000', ' 010021 ', '\u0085Ab-01\u00a0']) {
    assert.deepEqual(helpers.subjectFieldErrors({ mis_code }), {});
    assert.equal(api.parseSubject(subject({ mis_code: normalizeMis(mis_code) || null })).mis_code, normalizeMis(mis_code) || null);
  }
  for (const mis_code of ['A'.repeat(21), 'ab‐102', '０１００２１', '\uFEFF010021']) {
    assert.ok(helpers.subjectFieldErrors({ mis_code }).mis_code, mis_code);
    assert.throws(() => api.parseSubject(subject({ mis_code })));
  }
  const section = { ...sectionRef, course: course(), adviser: null, legacy_name: null, status: 'Active', version: 1, in_use: false,
    can_delete: true, references: { offerings: 0, onboardings: 0, participations: 0 } };
  const adviser = { account_id: 8, ctug_id: '007', full_name: 'Sample Instructor' };
  assert.equal(api.parseSection(section).adviser, null);
  assert.deepEqual(api.parseSection({ ...section, adviser }).adviser, adviser);
  assert.throws(() => api.parseSection({ ...section, adviser: 'Sample Instructor' }));
  assert.throws(() => api.parseSection({ ...section, adviser: { ...adviser, account_id: -1 } }));
});

test('AC-R02 and AC-R04: both semesters are required and MIS codes keep their case', async () => {
  const helpers = await loadHelpers();
  assert.equal(helpers.planGaps({ first: [1], second: [2] }), '');
  assert.equal(helpers.planGaps({ first: [1], second: [] }), 'Add at least one Second semester subject to continue.');
  assert.equal(helpers.planGaps({ first: [], second: [2] }), 'Add at least one First semester subject to continue.');
  assert.equal(helpers.planGaps({ first: [], second: [] }), 'Add at least one First semester and one Second semester subject to continue.');
  const tab = readFileSync(new URL('../src/features/academic/config/CurriculaTab.tsx', import.meta.url), 'utf8');
  assert.match(tab, /disabled=\{creating \|\| Boolean\(planGaps\(plan\)\)\}/);
  assert.match(tab, /confirmDisabled=\{Boolean\(planGaps\(plan\)\)\}/);
  const fields = api.parseConfigError(400, { error: { fields: {
    first_term_subject_ids: ['Choose at least one First semester subject.'], lecture_units: ['Use at most one decimal place, for example 1.5.'],
    lab_units: ['Enter a value from 0 to 30.'] } } }).fields;
  assert.deepEqual(fields, { first_term_subject_ids: 'Choose at least one First semester subject.',
    lecture_units: 'Use at most one decimal place, for example 1.5.', lab_units: 'Enter a value from 0 to 30.' });
});

test('MIS input trims Unicode whitespace and preserves every character of a valid code', () => {
  for (const [entered, stored] of [[' 010021 ', '010021'], ['\u0085ab-102\u3000', 'ab-102'], ['\u00a0AB-102\u202f', 'AB-102'],
    ['\t' + 'a'.repeat(20) + ' ', 'a'.repeat(20)]]) {
    assert.equal(normalizeMis(entered), stored);
    assert.ok(MIS_CODE_RULE.test(stored));
    assert.equal(api.parseOffering(offering({ mis_code: stored })).mis_code, stored);
  }
  for (const code of ['１０２', 'K-102', 'áb-102', 'ab‐102', '10 024', '-1', '1-', 'x'.repeat(21), '\uFEFFab-102', 'ab-102\u200b']) {
    assert.equal(normalizeMis(code), code);
    assert.equal(MIS_CODE_RULE.test(code), false, code);
  }
  assert.equal(api.parseOffering(offering({ mis_code: 'ａｂ-１０２', ready_for_confirmation: false })).mis_code, 'ａｂ-１０２');
  assert.throws(() => api.parseOffering(offering({ mis_code: 102 })));
});

test('AC-R03: the preview lists every prescribed subject and generation always sends the whole missing set', async () => {
  const load = async (body) => api.parseGenerationPreview(body);
  const row = (id, status, existing = null) => ({ curriculum_subject_id: id, status, existing_offering: existing,
    subject: { subject_id: id, code: `CC ${id}`, title: 'T', lecture_units: '3.0', lab_units: null, status: 'Active' } });
  const preview = { semester, section: sectionRef, curriculum: { curriculum_id: 7, label: '2024' },
    rows: [row(1, 'existing', { offering_id: 3, mis_code: '10024', assignment_status: 'assigned', ready_for_confirmation: true, can_edit: true }),
      row(2, 'missing'), row(3, 'existing', { offering_id: 4, mis_code: null, assignment_status: 'unassigned', ready_for_confirmation: false, can_edit: true })],
    prescribed_count: 3, pending_count: 1, unavailable_subjects: [], existing_without_mis_code: 1, existing_without_instructor: 1,
    complete: false, blockers: [], can_generate: true, features: {} };
  const parsed = await load(preview);
  assert.deepEqual(parsed.rows.map((r) => r.status), ['existing', 'missing', 'existing']);
  assert.equal(parsed.rows[2].existing_offering.mis_code, null);
  await assert.rejects(load({ ...preview, rows: [row(9, 'missing', preview.rows[0].existing_offering)] })); // inconsistent
  await assert.rejects(load({ ...preview, rows: [row(9, 'skipped')] }));
  const tools = readFileSync(new URL('../src/features/academic/config/OfferingTools.tsx', import.meta.url), 'utf8');
  assert.doesNotMatch(tools, /type="checkbox"/); // CHANGED EXPECTATION: no Include checkboxes in curriculum generation
  assert.match(tools, /rows: missing\.map\(/); // the complete missing set, always
  assert.match(tools, /Add an individual offering/); // the separate individual action remains
  assert.equal(api.configErrorText(new api.ConfigApiError('x', api.parseConfigError(409, { error: { reason: 'incomplete_batch',
    details: ['CC 102L'] } }))), `${api.REASON_TEXT.incomplete_batch} (CC 102L)`);
});

test('AC-R05: a reassignment that would strand pending requirements is explained, with counts only', () => {
  const error = new api.ConfigApiError('x', api.parseConfigError(409, { error: { reason: 'unresolved_requirements',
    details: ['10021', '3'] } }));
  assert.match(api.configErrorText(error), /^3 pending clearance requirements for 10021 still belong to the current instructor\. Nothing was changed/);
  assert.equal(api.parseOffering(offering({ unresolved_requirements: 2 })).unresolved_requirements, 2);
  assert.throws(() => api.parseOffering(offering({ unresolved_requirements: -1 })));
  const dialogs = readFileSync(new URL('../src/features/academic/config/periodAndAssignments.tsx', import.meta.url), 'utf8');
  assert.match(dialogs, /disabled=\{busy \|\| choice === null \|\| blocked\}/);
  assert.match(dialogs, /confirmDisabled=\{!reason \|\| blocked\}/);
});

test('AC-R06: readiness pages report population totals and keep activation separate from section readiness', async () => {
  const body = { semester, activation: { available: true, missing: [], status: 'Draft' },
    fee: { key: 'approved_fee', status: 'ready', reason: '' }, counts: { ready: 1, incomplete: 1, not_configured: 1, total: 3 },
    sections: [{ section: sectionRef, status: 'incomplete', curriculum: { curriculum_id: 7, label: '2024' }, required_subjects: 5,
      valid_offerings: 3, assigned_offerings: 2, reasons: [{ reason: 'missing_offerings', subjects: ['CC 103'] }] }],
    page: 2, page_size: 2, has_next: false, participation_recorded: false, warnings: ['incomplete_sections'] };
  await withFetch(() => reply(200, body), async (calls) => {
    const parsed = api.parseReadiness(await api.configGet('readiness/', { semester_id: 9, page: 2 }, true));
    assert.equal(calls[0].path, `${ROOT}readiness/?semester_id=9&page=2`);
    assert.deepEqual([parsed.sections[0].required_subjects, parsed.sections[0].valid_offerings, parsed.sections[0].assigned_offerings],
      [5, 3, 2]);
    assert.equal(parsed.activation.available, true);
    assert.deepEqual([parsed.page, parsed.page_size, parsed.has_next, parsed.counts.total], [2, 2, false, 3]);
  });
  for (const bad of [{ ...body, warnings: ['all_good'] }, { ...body, sections: [{ ...body.sections[0], status: 'green' }] },
    { ...body, page: 3 }, { ...body, has_next: true }, { ...body, sections: [] },
    { ...body, counts: { ...body.counts, ready: 0 } },
    { ...body, sections: [{ ...body.sections[0], reasons: [{ reason: 'guess', subjects: [] }] }] }]) {
    assert.throws(() => api.parseReadiness(bad));
  }
});

test('writes send one CSRF-protected POST with exactly the fields shown', async () => {
  await withFetch(() => reply(201, course()), async (calls) => {
    await api.createCourse({ code: 'BSIT', name: 'IT' });
  }).catch((e) => assert.equal(e.code, 'academic_configuration_unavailable')); // still off in this build
  const enabledPost = async (path, body) => api.configPost(path, body, true);
  await withFetch(() => reply(200, offering({ assignment: null })), async (calls) => {
    await enabledPost('offerings/11/instructor/', { instructor_account_id: 8, expected_assignment_id: null });
    assert.deepEqual(posts(calls).map((c) => [c.path, JSON.parse(c.body), c.headers['X-CSRFToken']]),
      [[`${ROOT}offerings/11/instructor/`, { instructor_account_id: 8, expected_assignment_id: null }, 'tok']]);
  });
});

test('an ambiguous mutation failure is outcome_unknown and never retried; definite 503s are refusals', async () => {
  await withFetch(() => { throw new TypeError('network down'); }, async (calls) => {
    await assert.rejects(api.configPost('courses/', { code: 'BSIT', name: 'IT' }, true), (e) => e.code === 'outcome_unknown' && e.outcomeUnknown);
    assert.equal(posts(calls).length, 1);
  });
  await withFetch(() => reply(503, { error: { code: 'feature_disabled' } }), async () => {
    await assert.rejects(api.configPost('curricula/', {}, true), (e) => e.code === 'feature_disabled' && !e.outcomeUnknown);
  });
  await withFetch(() => reply(500, undefined), async () => {
    await assert.rejects(api.configPost('courses/', {}, true), (e) => e.code === 'outcome_unknown');
  });
});

test('GET queries are built from defined values only', async () => {
  await withFetch(() => reply(200, { results: [], page: 1, page_size: 50, has_next: false, total: 0 }), async (calls) => {
    await api.configGet('courses/', { q: 'bs', status: undefined, page: 1 }, true);
    assert.equal(calls[0].path, `${ROOT}courses/?q=bs&page=1`);
  });
});

test('bulk generation and bulk assignment send exactly the reviewed rows once', async () => {
  const enabledPost = (path, body) => api.configPost(path, body, true);
  await withFetch(() => reply(200, { created: 1, results: [offering()] }), async (calls) => {
    const body = { semester_id: 9, section_id: 4, curriculum_id: 7, rows: [{ curriculum_subject_id: 21, mis_code: '010024' }] };
    await enabledPost('offerings/generate/', body);
    assert.deepEqual(posts(calls).map((c) => [c.path, JSON.parse(c.body)]), [[`${ROOT}offerings/generate/`, body]]);
  });
  await withFetch(() => reply(409, { error: { code: 'configuration_conflict', reason: 'already_assigned', details: ['010024'] } }),
    async (calls) => {
      await assert.rejects(enabledPost('assignments/', { instructor_account_id: 8, semester_id: 9, offering_ids: [11, 12] }),
        (e) => e.detail.reason === 'already_assigned' && e.detail.details[0] === '010024' && !e.outcomeUnknown);
      assert.equal(posts(calls).length, 1); // a refusal is never retried
    });
});
