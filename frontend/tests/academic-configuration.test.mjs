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
const subject = (overrides = {}) => ({ subject_id: 5, code: 'IT 101', title: 'Introduction', units: '2.0',
  status: 'Active', version: 1, in_use: false, can_delete: true, references: { curriculum_entries: 0, offerings: 0 }, ...overrides });
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Draft', school_year_id: 2, school_year_label: '2026–2027' };
const sectionRef = { section_id: 4, name: 'BSIT - 1A', short_name: '1A', year_level: 1, section_letter: 'A', course_id: 3, course_code: 'BSIT' };
const offering = (overrides = {}) => ({ offering_id: 11, mis_code: '010024', semester, section: sectionRef,
  subject: { subject_id: 5, code: 'IT 101', title: 'Introduction', units: '3.0', status: 'Active' },
  curriculum: { curriculum_id: 7, label: '2024' }, assignment: null, assignment_status: 'unassigned', ready_for_confirmation: false,
  can_change_assignment: true, mis_code_editable: true, unresolved_requirements: 0, created_at: null, ...overrides });

test('every switch is off by default and the navigation item stays "Soon"', () => {
  for (const name of ['ACADEMIC_CONFIGURATION_ENABLED', 'ACADEMIC_CURRICULUM_WRITES_ENABLED',
    'ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED']) assert.equal(config[name], false, name);
  // CHANGED EXPECTATION (AC-V03): the Subject Offering write switch is inert. It stays defined (off) only for the
  // owner-approved launcher registry; no component reads it.
  assert.equal(config.ACADEMIC_OFFERING_WRITES_ENABLED, false);
  for (const file of ['AcademicSettingsPanel.tsx', 'config/InstructorAssignmentsTab.tsx', 'config/CurriculaTab.tsx',
    'config/DefinitionTabs.tsx', 'config/ReadinessPanel.tsx', 'config/periodAndAssignments.tsx']) {
    const component = readFileSync(new URL(`../src/features/academic/${file}`, import.meta.url), 'utf8');
    assert.doesNotMatch(component, /ACADEMIC_OFFERING_WRITES_ENABLED/, file);
  }
  const text = readFileSync(new URL('../src/features/academic/academicConfigurationConfig.ts', import.meta.url), 'utf8');
  for (const flag of ['CURRICULUM_WRITES', 'TEACHING_ASSIGNMENTS']) {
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
  assert.equal(api.parseSubject(subject()).units, '2.0');
  assert.equal(api.parseSubject(subject({ units: null })).units, null); // not recorded: NULL, never zero
  assert.equal(api.parseSubject(subject({ units: '0.0' })).units, '0.0'); // a recorded zero
  assert.equal('mis_code' in api.parseSubject(subject()), false); // MT-05: the MIS code belongs to the class
  for (const bad of [course({ status: 'Deleted' }), course({ course_id: 0 }), course({ references: null }), course({ code: '' }),
    course({ can_delete: 'yes' })]) {
    assert.throws(() => api.parseCourse(bad));
  }
  for (const bad of [subject({ units: 3 }), subject({ units: '3' }), subject({ units: '100.0' }), subject({ units: '1.55' }),
    subject({ lecture_units: '1.0' }), subject({ lab_units: null }), subject({ classification: 'GE' }), subject({ mis_code: null }),
    subject({ mis_code: '010021' })]) {
    assert.throws(() => api.parseSubject(bad));
  }
  assert.equal(api.parseOffering(offering()).mis_code, '010024'); // leading zero preserved as text
  assert.equal(api.parseOffering(offering({ mis_code: null })).mis_code, null); // legacy offering without a code
  assert.equal(api.parseOffering(offering({ semester: { ...semester, status: 'Deactivated' } })).semester.status, 'Deactivated');
  for (const bad of [offering({ semester: { ...semester, status: 'Reopened' } }), offering({ mis_code: 'has space', ready_for_confirmation: true }),
    offering({ mis_code: 10024 }), offering({ assignment_status: 'maybe' }), offering({ section: { ...sectionRef, section_letter: 'E' } }),
    offering({ can_change_assignment: 'yes' }), offering({ mis_code_editable: undefined })]) {
    assert.throws(() => api.parseOffering(bad));
  }
  assert.deepEqual(api.parseFeatures({ curriculum_writes: 'true', offering_writes: true, teaching_assignments: true }),
    { curriculum_writes: false, teaching_assignments: true }); // the removed offering switch is ignored
  assert.equal(api.formatUnits(null), '—'); // missing units are never shown as zero
  // CHANGED EXPECTATION (AC-V06): Units always show one decimal place.
  for (const [value, shown] of [['3.0', '3.0'], ['1.5', '1.5'], ['0.0', '0.0'], ['30.0', '30.0'], ['2', '2.0']]) {
    assert.equal(api.formatUnits(value), shown);
  }
});

test('refusals use allowlisted codes, reasons, record codes and field text only', () => {
  const conflict = api.parseConfigError(409, { error: { code: 'configuration_conflict', reason: 'in_use', message: '<b>x</b>' } });
  assert.deepEqual([conflict.code, conflict.reason], ['configuration_conflict', 'in_use']);
  assert.equal(api.parseConfigError(409, { error: { reason: 'drop_tables' } }).reason, '');
  assert.equal(api.parseConfigError(503, { error: { code: 'feature_disabled' } }).code, 'feature_disabled');
  assert.equal(api.parseConfigError(403, { error: { code: 'access_denied', reason: 'admin_context_required' } }).reason,
    'admin_context_required');
  const fields = api.parseConfigError(400, { error: { fields: { code: ['<img src=x>'], name: ['Enter a name.'], password: ['x'],
    adviser_account_id: ['Choose an eligible Instructor.'], subjects: ['Choose 1 to 30 different subjects, each with the MIS code of its class.'],
    'rows.1.mis_code': ['Enter the official MIS code: 1 to 20 letters, digits or hyphens.'] } } }).fields;
  assert.deepEqual(fields, { code: 'Check this value.', name: 'Enter a name.',
    adviser_account_id: 'Choose an eligible Instructor.', subjects: 'Choose 1 to 30 different subjects, each with the MIS code of its class.' });
  assert.equal(api.configErrorText(new api.ConfigApiError('x', conflict)),
    'This change is unavailable while the record is in use.');
  const taken = api.parseConfigError(409, { error: { reason: 'already_assigned', details: ['010021', '<script>'] } });
  assert.equal(api.configErrorText(new api.ConfigApiError('x', taken)),
    'A selected subject already has an instructor in this class section. Use Reassign for it. (010021)'); // unsafe detail dropped
  for (const reason of ['not_in_curriculum', 'mis_code_missing', 'mis_code_exists', 'mis_code_recorded', 'mis_code_locked',
    'no_curriculum', 'ambiguous_curriculum', 'period_mismatch']) {
    assert.equal(api.parseConfigError(409, { error: { reason } }).reason, reason);
  }
  assert.equal(api.parseConfigError(409, { error: { reason: 'mis_code_immutable' } }).reason, ''); // retired with MT-05
  assert.equal(api.parseConfigError(409, { error: { reason: 'incomplete_batch' } }).reason, ''); // generation removed (AC-V03)
  const units = api.parseConfigError(400, { error: { fields: { units: ['Enter units as a number from 0 to 30, or leave it empty.'],
    lecture_units: ['Enter lecture units as a number from 0 to 30, or leave it empty.'] } } });
  assert.deepEqual(units.fields, { units: 'Enter units as a number from 0 to 30, or leave it empty.' }); // retired fields dropped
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

test('AC-V06: one editable decimal Units input replaces lecture and laboratory units', async () => {
  const helpers = await loadHelpers();
  // CHANGED EXPECTATION (AC-R01): the numeric dropdowns and their option generator were removed.
  assert.equal(helpers.unitOptions, undefined);
  const tsx = readFileSync(new URL('../src/features/academic/config/DefinitionTabs.tsx', import.meta.url), 'utf8');
  assert.match(tsx, /type="number" inputMode="decimal" min=\{UNIT_MIN\} max=\{UNIT_MAX\} step=\{UNIT_STEP\}/);
  assert.doesNotMatch(tsx, /name="units"[^>]*options=|empty="None"/); // no dropdown for the Units field
  assert.match(tsx, /<UnitInput p=\{p\} name="units" label="Units"/);
  assert.doesNotMatch(tsx, /lecture_units|lab_units|Lecture units|Laboratory units|exclusiveUnits/); // AC-V06
  assert.match(tsx, /\{ header: 'Units', cell:/); // one Units column replaces both columns
  assert.doesNotMatch(tsx, /classification/i); // retired from the subject interface
  assert.equal(helpers.exclusiveUnits, undefined); // the mutual-exclusion rule and conditional disabling are gone
  assert.deepEqual([helpers.UNIT_MIN, helpers.UNIT_MAX, helpers.UNIT_STEP], [0, 30, '0.1']); // backend DECIMAL(3,1), CHECK 0-30
  const ok = (raw) => helpers.checkUnits(raw);
  for (const [raw, value] of [['', null], ['  ', null], [undefined, null], ['3', '3'], ['1.0', '1.0'], ['1.5', '1.5'], ['2.5', '2.5'],
    ['0', '0'], ['0.0', '0.0'], ['30', '30'], ['30.0', '30.0'], ['3.10', '3.10'], ['12.5', '12.5']]) {
    assert.deepEqual(ok(raw), { ok: true, value }, String(raw)); // empty stays empty (NULL), never zero
  }
  const M = helpers.UNIT_MESSAGES;
  for (const [raw, message] of [['3.15', M.precision], ['0.05', M.precision], ['30.1', M.range], ['31', M.range], ['-1', M.range],
    ['-0', M.range], ['abc', M.invalid], ['1e1', M.invalid], ['+3', M.invalid], ['.5', M.invalid], ['5.', M.invalid], ['3,5', M.invalid]]) {
    assert.deepEqual(ok(raw), { ok: false, message }, raw); // refused, never rounded or narrowed
  }
  assert.deepEqual(helpers.checkUnits('', true), { ok: false, message: M.invalid });
  assert.deepEqual(helpers.subjectUnitErrors({ units: '3' }), {});
  assert.deepEqual(helpers.subjectUnitErrors({ units: '' }), {});
  assert.deepEqual(helpers.subjectUnitErrors({ units: '3.25' }), { units: M.precision });
  assert.deepEqual(helpers.subjectUnitErrors({ units: '30.5' }), { units: M.range });
  assert.deepEqual(helpers.subjectUnitErrors({ units: '', units__unreadable: '1' }), { units: M.invalid });
  // Creation and editing share the same checks.
  const ui = readFileSync(new URL('../src/features/academic/config/configUi.tsx', import.meta.url), 'utf8');
  assert.match(ui, /validate=\{props\.validate\}/);
  assert.match(tsx, /validate=\{subjectUnitErrors\}/);
  const registry = readFileSync(new URL('../src/features/dashboard/navigation.ts', import.meta.url), 'utf8');
  const academicTabs = registry.split('const ACADEMIC_TABS = [')[1].split('] as const')[0];
  const labels = [...academicTabs.matchAll(/\{ id: '([a-z]+)', label: '([^']+)'/g)].map((m) => m[2]);
  // CHANGED EXPECTATION (AC-V03/AC-V05): Subject offerings removed; Instructor assignments renamed.
  assert.deepEqual(labels, ['Courses', 'Subjects', 'Class sections', 'Curriculum', 'Instructor subject assignments']);
});

test('MT-05: class MIS codes are required, trimmed and case-preserving; advisers keep their nullable contract', async () => {
  const helpers = await loadHelpers();
  for (const mis_code of [' 010021 ', '\u0085Ab-01\u00a0', 'GT61', '0']) {
    assert.equal(helpers.classMisCodeError(mis_code), null, mis_code);
    assert.equal(normalizeMis(mis_code), mis_code.replace(/^\p{White_Space}+|\p{White_Space}+$/gu, ''));
  }
  for (const mis_code of ['', '\u3000']) assert.equal(helpers.classMisCodeError(mis_code), 'Enter the MIS code of this class.');
  for (const mis_code of ['A'.repeat(21), 'ab‐102', '０１００２１', '\uFEFF010021', '-GT61', 'GT 61']) {
    assert.equal(helpers.classMisCodeError(mis_code), 'Use 1 to 20 ASCII letters, digits or internal hyphens.', mis_code);
  }
  assert.equal(helpers.subjectFieldErrors, undefined); // the Subject form has no MIS field any more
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
    first_term_subject_ids: ['Choose at least one First semester subject.'], units: ['Use at most one decimal place, for example 1.5.'] } } }).fields;
  assert.deepEqual(fields, { first_term_subject_ids: 'Choose at least one First semester subject.',
    units: 'Use at most one decimal place, for example 1.5.' });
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

test('AC-V03/AC-V05: subjects are assigned directly; the table shows MIS code, subject code and title separately', () => {
  const option = (overrides = {}) => ({ subject_id: 21, code: 'CC-101', title: 'Introduction to Computing', units: '3.0',
    status: 'Active', mis_code: null, curriculum_subject_id: 31, state: 'available', problem: null,
    offering_id: null, instructor: null, ...overrides });
  // MT-05: a new class has no code yet (entered in the batch); an existing class brings its recorded code.
  const body = { semester, section: sectionRef, curriculum: { curriculum_id: 7, label: '2024' }, blocker: null,
    results: [option(), option({ subject_id: 22, code: 'CC-102', mis_code: '010022', state: 'assigned', offering_id: 40,
      instructor: { account_id: 8, ctug_id: '007', full_name: 'Instructor A' } }),
    option({ subject_id: 23, code: 'CC-102L', mis_code: 'gT-061', offering_id: 41 }),
    option({ subject_id: 24, code: 'CC-103', offering_id: 42, state: 'unavailable', problem: 'mis_code_locked' })], features: {} };
  const parsed = api.parseSubjectOptions(body);
  assert.deepEqual(parsed.results.map((o) => [o.mis_code, o.code, o.state, o.offering_id]), [
    [null, 'CC-101', 'available', null], ['010022', 'CC-102', 'assigned', 40], ['gT-061', 'CC-102L', 'available', 41],
    [null, 'CC-103', 'unavailable', 42]]); // leading zeros and letter case kept as text
  assert.equal(api.parseSubjectOptions({ ...body, curriculum: null, blocker: 'no_curriculum', results: [] }).blocker, 'no_curriculum');
  for (const bad of [{ ...body, blocker: 'guess' }, { ...body, results: [option({ state: 'assigned' })] }, // assigned needs its instructor
    { ...body, results: [option({ mis_code: '010021' })] }, // a code without a class
    { ...body, results: [option({ problem: 'mis_code_missing' })] }, { ...body, results: [option({ problem: 'other' })] }]) {
    assert.throws(() => api.parseSubjectOptions(bad));
  }
  const tab = readFileSync(new URL('../src/features/academic/config/InstructorAssignmentsTab.tsx', import.meta.url), 'utf8');
  const headers = [...tab.matchAll(/\{ header: '([^']+)'/g)].map((m) => m[1]);
  assert.deepEqual(headers, ['Instructor', 'MIS Code', 'Subject Code', 'Title / Description', 'Class Section']); // Actions follow
  assert.match(tab, /header: 'Subject Code', cell: \(o\) => <span[^>]*>\{o\.subject\.code\}<\/span>/); // never combined
  assert.match(tab, /header: 'Title \/ Description', cell: \(o\) => <span[^>]*>\{o\.subject\.title\}<\/span>/);
  for (const text of ['Assign subjects', 'Selected subjects', 'Search subject code, title / description or class MIS code',
    'Class section', 'Search MIS code, subject, title or instructor', 'Correct MIS code', 'Recorded for this class']) {
    assert.ok(tab.includes(text), text);
  }
  // MT-05: the selected rows show Subject Code, Title, Units, an MIS Code input and Remove.
  const selectedHeads = [...tab.split('Selected subjects')[1].split('</thead>')[0].matchAll(/<th scope="col"[^>]*>([^<]+)<\/th>/g)]
    .map((m) => m[1]);
  assert.deepEqual(selectedHeads, ['Subject Code', 'Title / Description', 'Units', 'MIS Code', 'Action']);
  assert.doesNotMatch(tab, /Assign offerings|Select offerings|Selected offerings|Assigned offerings/);
  assert.doesNotMatch(tab, /subject_ids/); // Subject IDs travel inside the per-class items, never offering IDs
  assert.match(tab, /subjects: selected\.map\(\(o\) => \(\{ subject_id: o\.subject_id, mis_code: o\.mis_code === null \? classCode\(o, codes\) : null \}\)\)/);
  const panel = readFileSync(new URL('../src/features/academic/AcademicSettingsPanel.tsx', import.meta.url), 'utf8');
  assert.doesNotMatch(panel, /OfferingsTab|Subject offerings'|Generate curriculum offerings|Add individual offering/);
  for (const removed of ['generateOfferings', 'createOffering', 'updateOffering', 'removeOffering', 'generationPreview',
    'listCandidates', 'assignOfferings', 'listOfferings']) {
    assert.equal(api[removed], undefined, removed);
  }
  assert.throws(() => readFileSync(new URL('../src/features/academic/config/OfferingsTab.tsx', import.meta.url)));
  assert.throws(() => readFileSync(new URL('../src/features/academic/config/OfferingTools.tsx', import.meta.url)));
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

test('subject assignment sends each Subject with its class MIS code once, as one atomic request', async () => {
  const enabledPost = (path, body) => api.configPost(path, body, true);
  const body = { instructor_account_id: 8, school_year_id: 2, semester_id: 9, section_id: 4,
    subjects: [{ subject_id: 21, mis_code: '0GT61' }, { subject_id: 22, mis_code: null }, { subject_id: 23, mis_code: 'gt-62' }] };
  await withFetch(() => reply(201, { assigned: 3, results: [offering()] }), async (calls) => {
    await enabledPost('assignments/', body);
    assert.deepEqual(posts(calls).map((c) => [c.path, JSON.parse(c.body)]), [[`${ROOT}assignments/`, body]]);
  });
  await withFetch(() => reply(409, { error: { code: 'configuration_conflict', reason: 'already_assigned', details: ['010024'] } }),
    async (calls) => {
      await assert.rejects(enabledPost('assignments/', body),
        (e) => e.detail.reason === 'already_assigned' && e.detail.details[0] === '010024' && !e.outcomeUnknown);
      assert.equal(posts(calls).length, 1); // a refusal is never retried
    });
  await assert.rejects(api.assignSubjects(body), (e) => e.code === 'academic_configuration_unavailable'); // off in this build
});

test('MT-05: class MIS refusals have fixed copy, the Subject form has no MIS field and one class is corrected at a time', async () => {
  const copy = { mis_code_missing: 'Enter the MIS code of each new class.',
    mis_code_exists: 'This MIS code is already used by another class this semester.',
    mis_code_recorded: 'This class already has a recorded MIS code. Reload to reuse it.',
    mis_code_locked: 'Students already selected or enrolled in this class, so its MIS code stays as recorded.' };
  for (const [reason, text] of Object.entries(copy)) {
    const refused = api.parseConfigError(409, { error: { code: 'configuration_conflict', reason, message: '<b>x</b>' } });
    assert.equal(api.configErrorText(new api.ConfigApiError('x', refused)).startsWith(text), true, reason);
  }
  const form = readFileSync(new URL('../src/features/academic/config/DefinitionTabs.tsx', import.meta.url), 'utf8');
  const subjects = form.split('export function SubjectsTab')[1].split('// ---- Class sections')[0];
  assert.doesNotMatch(subjects, /mis_code|MIS code'|label="MIS code"/);
  assert.match(subjects, /searchLabel="Search subject code or description"/);
  const enabledPost = (path, body) => api.configPost(path, body, true);
  await withFetch(() => reply(200, offering({ mis_code: 'GT61' })), async (calls) => {
    const saved = api.parseOffering(await enabledPost('offerings/11/mis-code/', { mis_code: 'GT61', expected_mis_code: '010024' }));
    assert.equal(saved.mis_code, 'GT61');
    assert.deepEqual(posts(calls).map((c) => [c.path, JSON.parse(c.body)]),
      [[`${ROOT}offerings/11/mis-code/`, { mis_code: 'GT61', expected_mis_code: '010024' }]]);
  });
  await assert.rejects(api.correctMisCode(11, 'GT61', null), (e) => e.code === 'academic_configuration_unavailable'); // off here
  const dialogs = readFileSync(new URL('../src/features/academic/config/periodAndAssignments.tsx', import.meta.url), 'utf8');
  assert.match(dialogs, /correctMisCode\(offering\.offering_id, normalizeMis\(value\), offering\.mis_code\)/);
  assert.match(dialogs, /confirmDisabled=\{Boolean\(error\) \|\| unchanged\}/);
  const tab = readFileSync(new URL('../src/features/academic/config/InstructorAssignmentsTab.tsx', import.meta.url), 'utf8');
  assert.match(tab, /writable && o\.mis_code_editable &&/); // only while no Student record references the class
});
