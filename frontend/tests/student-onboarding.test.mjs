// Student Semester Onboarding and CTU-verification client and contract. Every request is mocked.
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
const config = await import('../src/features/onboarding/onboardingConfig.ts');
const api = await import('../src/features/onboarding/onboardingApi.ts');
const navigation = await import('../src/features/dashboard/navigation.ts');
const rules = await import('../src/features/onboarding/studentGateRules.ts');
hooks.deregister();

const ON = { root: '/api/v1/academic/onboarding/', enabled: true, unavailable: 'student_onboarding_unavailable' };
const semester = { semester_id: 9, label: 'First Semester', status: 'Active', school_year_label: '2026–2027',
  start_date: '2026-08-10', end_date: '2026-12-18' };
const option = (overrides = {}) => ({ offering_id: 5, mis_code: '010024', subject: { subject_id: 3, code: 'MATH 101', title: 'Mathematics',
  units: '3.0' }, section: { section_id: 2, name: 'BSIT - 1A', year_level: 1, course_code: 'BSIT' },
  instructor: 'Ana Cruz', instructor_assigned: true, ready_for_confirmation: true, problem: null, ...overrides });
const sectionChoice = { section_id: 2, name: 'BSIT - 1A', short_name: '1A', year_level: 1 };
const draft = (overrides = {}) => ({ status: 'Draft', student_type: 'Regular', course: { course_id: 1, code: 'BSIT', name: 'IT' }, year_level: 1,
  section: sectionChoice, subjects: [option()], subjects_confirmed: true, course_confirmed: true, version: 4, next_step: 4, ...overrides });
const units = { total: '3.0', unknown_count: 0 }; // AC-V06: one unclassified total
const review = (overrides = {}) => ({ state: 'review', semester, student: { ctug_id: 'STU-1', full_name: null }, onboarding: draft(),
  subject_count: 1, units, expected_offering_ids: [5], fee: { revision_id: 7, amount: '1500.00', currency: 'PHP' }, fee_status: 'ready',
  verification_basis: 'student_confirmed', mismatched: [], problem_details: [], eligibility: null, blockers: [], can_confirm: true,
  confirmation_text: 'I confirm that my academic information and enrolled subject offerings are accurate and match my official enrolled subjects.',
  correction_instructions: 'Visit the School Admin office.', ...overrides });
const status = (overrides = {}) => ({ state: 'onboarding', semester, dashboard_unlocked: false, student: { ctug_id: 'STU-1', full_name: null },
  features: { finalization_enabled: true }, eligibility: { status: 'eligible', basis: 'no_prior_period', previous_semester: null,
    missing_gaps: [], older_uncleared: [] }, correction_instructions: 'Visit the School Admin office in person.', onboarding: draft(),
  prefill: null, verified_record_available: false, ...overrides });
const reply = (code, body) => ({ ok: code >= 200 && code < 300, status: code, headers: new Headers(), json: async () => {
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

test('every switch is off by default and dependent switches need their parent', () => {
  for (const name of ['STUDENT_ONBOARDING_ENABLED', 'STUDENT_ONBOARDING_FINALIZATION_ENABLED', 'ENROLLMENT_VERIFICATION_ENABLED',
    'HISTORICAL_PARTICIPATION_CORRECTION_ENABLED']) assert.equal(config[name], false, name);
  const source = readFileSync(new URL('../src/features/onboarding/onboardingConfig.ts', import.meta.url), 'utf8');
  assert.match(source, /STUDENT_ONBOARDING_FINALIZATION_ENABLED: boolean = STUDENT_ONBOARDING_ENABLED\s*&& flag/);
  assert.match(source, /HISTORICAL_PARTICIPATION_CORRECTION_ENABLED: boolean = ENROLLMENT_VERIFICATION_ENABLED\s*&& flag/);
});

test('navigation is driven by exact permission codes and stays planned while switched off', () => {
  for (const [view, code, group] of [['semester-onboarding', 'academic.profile.self.read', 'academic'],
    ['my-subjects', 'academic.profile.self.read', 'academic'], ['student-verification', 'academic.enrollment_verifications.record', 'academic-configuration']]) {
    const item = navigation.getDashboardItem(view);
    assert.deepEqual([item.integration, item.group, item.requiredAny], ['planned', group, [code]], view);
    assert.equal(navigation.canOpenDashboardView(view, [code]), true);
    assert.equal(navigation.canOpenDashboardView(view, ['clearance.requests.self.submit', 'academic.catalogue.read']), false);
  }
});

test('no request is sent while switched off, including finalization and School Admin actions', async () => {
  await withFetch(() => { throw new Error('must not fetch'); }, async (calls) => {
    await assert.rejects(api.getStatus(), (e) => e.code === 'student_onboarding_unavailable');
    await assert.rejects(api.saveStudentType('Regular', null), (e) => e.code === 'student_onboarding_unavailable');
    await assert.rejects(api.finalizeOnboarding(api.parseReview(review())), (e) => e.code === 'feature_disabled');
    await assert.rejects(api.getMyOfferings(), (e) => e.code === 'class_lists_unavailable');
    await assert.rejects(api.searchStudents('STU'), (e) => e.code === 'verification_unavailable');
    await assert.rejects(api.getHistoricalPreview(1, 2), (e) => e.code === 'historical_correction_unavailable');
    assert.equal(calls.length, 0);
  });
});

test('Student requests never carry a student identifier', () => {
  const source = readFileSync(new URL('../src/features/onboarding/onboardingApi.ts', import.meta.url), 'utf8');
  const student = source.slice(source.indexOf('// ---- Student operations'), source.indexOf('// ---- School Admin operations'));
  assert.ok(student.length > 500);
  assert.doesNotMatch(student, /student_account_id|account_id|school_id/);
});

test('responses are parsed strictly and fail closed', () => {
  const parsed = api.parseStatus(status());
  assert.equal(parsed.state, 'onboarding');
  assert.equal(parsed.finalization_enabled, false); // the build switch is off, whatever the server says
  assert.equal(parsed.onboarding.subjects[0].ready_for_confirmation, true);
  assert.equal(api.parseOption(option({ instructor_assigned: false })).ready_for_confirmation, false);
  assert.equal(api.parseOption(option({ problem: 'mis_code_missing', mis_code: null })).ready_for_confirmation, false);
  assert.equal(parsed.onboarding.section.name, 'BSIT - 1A');
  assert.equal(parsed.onboarding.subjects[0].mis_code, '010024'); // MIS codes are text: the leading zero survives
  for (const bad of [{ state: 'cleared' }, { semester: { ...semester, status: 'Open' } }, { onboarding: draft({ next_step: 5 }) },
    { onboarding: draft({ subjects: [option({ offering_id: 0 })] }) }, { state: 'pending_verification' },
    { onboarding: draft({ status: 'PendingVerification' }) }, { onboarding: draft({ subjects: [option({ mis_code: 'bad code' })] }) }]) {
    assert.throws(() => api.parseStatus(status(bad)), (e) => e.code === 'invalid_response', JSON.stringify(bad));
  }
  assert.throws(() => api.parseFee({ amount: '1500.00', currency: 'USD', status: 'Unpaid' }), (e) => e.code === 'invalid_response');
  assert.throws(() => api.parseFee({ amount: '1500', currency: 'PHP', status: 'Unpaid' }), (e) => e.code === 'invalid_response');
  assert.equal(api.parseFee(null), null);
  const clearance = api.parseClearance({ clearance_id: 1, status: 'Uncleared', pending_count: 3, requirements: [
    { kind: 'subject_instructor', status: 'Pending', subject: { subject_id: 3, code: 'MATH 101', title: 'Math' }, signatory: 'Ana Cruz' },
    { kind: 'treasurer_fee', status: 'Pending', subject: null, signatory: null }] });
  assert.equal(clearance.requirements[1].signatory, null);
  assert.equal(clearance.requirements[1].unresolved, undefined);
  assert.throws(() => api.parseClearance({ status: 'Cleared', pending_count: 0, requirements: [{ kind: 'payment', status: 'Pending',
    subject: null, signatory: null }] }), (e) => e.code === 'invalid_response');
  assert.equal(api.peso('1500.00'), '₱1,500.00');
});

test('clearance summaries accept current positions and preserve the legacy review flag', () => {
  const kinds = ['treasurer_fee', 'computer_lab', 'organization_adviser', 'class_adviser', 'department_chairperson', 'student_signature'];
  const record = { status: 'Uncleared', pending_count: kinds.length, reconciliation_required: true,
    requirements: kinds.map((kind) => ({ kind, status: 'Pending', subject: null, signatory: 'Test Signatory', unresolved: false })) };
  assert.deepEqual(api.parseClearance(record), record);
  const subjects = Array.from({ length: 30 }, (_, i) => ({ kind: 'subject_instructor', status: 'Pending',
    subject: { code: `TEST ${i + 1}`, title: 'Test subject' }, signatory: 'Test Instructor' }));
  assert.equal(api.parseClearance({ ...record, requirements: [...subjects, ...record.requirements] }).requirements.length, 36);
  assert.throws(() => api.parseClearance({ ...record, reconciliation_required: 'true' }), (e) => e.code === 'invalid_response');
  assert.throws(() => api.parseClearance({ ...record, requirements: [{ ...record.requirements[0], unresolved: 'yes' }] }),
    (e) => e.code === 'invalid_response');
});

test('clearance summaries carry the INT-02 correction flag only on an uncleared clearance', () => {
  const record = { status: 'Uncleared', pending_count: 1, correction_required: true,
    requirements: [{ kind: 'treasurer_fee', status: 'Pending', subject: null, signatory: null, unresolved: false }] };
  assert.equal(api.parseClearance(record).correction_required, true);
  assert.equal(api.parseClearance({ ...record, correction_required: false }).correction_required, false);
  const { correction_required: _omitted, ...legacy } = record;
  assert.equal(api.parseClearance(legacy).correction_required, undefined);
  assert.throws(() => api.parseClearance({ ...record, correction_required: 'yes' }), (e) => e.code === 'invalid_response');
  assert.throws(() => api.parseClearance({ ...record, status: 'Cleared', pending_count: 0,
    requirements: [{ ...record.requirements[0], status: 'Signed' }] }), (e) => e.code === 'invalid_response');
});

test('errors map to fixed copy and never echo server text', () => {
  const conflict = api.parseOnboardingError(409, { error: { code: 'onboarding_conflict', reason: 'instructor_unassigned', message: 'RAW' } });
  assert.deepEqual([conflict.code, conflict.reason], ['onboarding_conflict', 'instructor_unassigned']);
  const required = api.parseOnboardingError(409, { error: { code: 'onboarding_required', state: 'clearance_required' } });
  assert.deepEqual([required.code, required.state], ['onboarding_required', 'clearance_required']);
  const context = api.parseOnboardingError(403, { error: { code: 'access_denied', reason: 'student_context_required' } });
  const text = (detail) => api.onboardingErrorText(new api.OnboardingApiError('x', detail));
  assert.equal(text(context), 'Switch to your Student role, then try again.');
  assert.equal(text(conflict), 'A subject has no eligible assigned instructor yet. The School Admin must assign one.');
  const missing = api.parseOnboardingError(409, { error: { code: 'onboarding_conflict', reason: 'missing_offerings', details: ['IT 101', '<b>'] } });
  assert.equal(text(missing), 'A prescribed curriculum subject is not offered to your section yet. The School Admin must complete the academic configuration. (IT 101)');
  assert.equal(text(api.parseOnboardingError(403, { error: { code: 'access_denied', reason: 'instructor_context_required' } })),
    'Switch to your Instructor role, then try again.');
  assert.equal(text(api.parseOnboardingError(409, { error: { code: 'historical_correction_conflict', reason: 'second_admin_required' } })),
    'A different School Admin from the one who recorded the enrollment evidence must record the historical participation.');
  assert.equal(text(api.parseOnboardingError(409, { error: { code: 'onboarding_conflict', reason: '<script>' } })),
    'The change conflicts with the current records. Reload and try again.');
  assert.equal(api.parseOnboardingError(403, { error: { code: 'csrf_failed' } }).code, 'csrf_failed');
  assert.equal(api.parseOnboardingError(503, { error: { code: 'feature_disabled' } }).code, 'feature_disabled');
  assert.equal(api.parseOnboardingError(503, {}, 'verification_unavailable').code, 'verification_unavailable');
  const fields = api.parseOnboardingError(400, { error: { fields: { source_reference: ['RAW SERVER TEXT'], other: ['x'] } } }).fields;
  assert.deepEqual(fields, { source_reference: 'Enter the CTU record reference (3 to 80 letters, digits, spaces, . - / #).' });
});

test('the dashboard boundary routes only Student semester views and fails closed', () => {
  const ready = (route, exclusive = true) => ({ status: 'ready', route, exclusive });
  assert.equal(rules.guardFor('overview', ready('onboarding')), 'redirect');
  assert.equal(rules.guardFor('my-subjects', ready('clearance_required')), 'redirect');
  assert.equal(rules.guardFor('my-subjects', ready('period_unavailable')), 'redirect');
  for (const view of ['semester-onboarding', 'account', 'account-settings', 'my-payments', 'my-clearance', 'notifications', 'announcements']) {
    assert.equal(rules.guardFor(view, ready('onboarding')), 'allow', view); // onboarding, profile, history and campus stay open
  }
  assert.equal(rules.guardFor('overview', ready('dashboard')), 'allow');
  assert.equal(rules.guardFor('overview', ready('onboarding', false)), 'allow'); // multi-role session keeps its home
  assert.equal(rules.guardFor('my-subjects', ready('onboarding', false)), 'redirect');
  assert.equal(rules.guardFor('overview', { status: 'checking', route: null, exclusive: true }), 'wait');
  assert.equal(rules.guardFor('overview', { status: 'error', route: null, exclusive: true }), 'error');
  assert.equal(rules.guardFor('my-subjects', { status: 'inactive', route: null, exclusive: true }), 'allow');
  assert.equal(rules.GATE_TARGET, 'semester-onboarding');
  const student = ['academic.profile.self.read', 'clearance.requests.self.submit', 'academic.catalogue.read'];
  assert.equal(rules.exclusiveStudentSession(student, false), true);
  assert.equal(rules.exclusiveStudentSession([...student, 'academic.periods.manage'], false), false);
  assert.equal(rules.exclusiveStudentSession(student, true), true); // role context scopes permissions to the Student role
  for (const [state, route] of [['completed', 'dashboard'], ['no_active_semester', 'period_unavailable'],
    ['clearance_required', 'clearance_required'], ['onboarding', 'onboarding'], ['verification_required', 'verification_required'],
    ['gap_verification_required', 'verification_required'], ['history_unverified', 'verification_required'],
    ['evidence_conflict', 'verification_required']]) assert.equal(api.routeForState(state), route, state);
  assert.throws(() => api.parseStatus(status({ state: 'onboarding', dashboard_route: 'dashboard' })), (e) => e.code === 'invalid_response');
  assert.equal(api.parseStatus(status({ dashboard_route: 'onboarding' })).dashboard_route, 'onboarding');
  const required = api.parseOnboardingError(409, { error: { code: 'onboarding_required', state: 'onboarding', route: 'onboarding' } });
  assert.equal(required.route, 'onboarding');
  assert.equal(api.parseOnboardingError(409, { error: { code: 'onboarding_required', route: '/evil' } }).route, undefined);
  const source = readFileSync(new URL('../src/features/onboarding/StudentDashboardGate.tsx', import.meta.url), 'utf8');
  assert.doesNotMatch(source, /localStorage|sessionStorage|indexedDB|document\.cookie/); // never the authoritative record
});

test('a write is sent once with CSRF and an uncertain outcome is never retried', async () => {
  await withFetch(async () => { throw new TypeError('network down'); }, async (calls) => {
    await assert.rejects(api.send(ON, 'finalize/', { expected_version: 4, expected_fee_revision_id: 7, confirmed: true }),
      (e) => e.code === 'outcome_unknown' && e.outcomeUnknown === true);
    const posts = calls.filter((c) => c.method === 'POST');
    assert.equal(posts.length, 1);
    assert.equal(posts[0].headers['X-CSRFToken'], 'tok');
  });
  await withFetch(async () => reply(502, { error: { code: 'bad_gateway' } }), async () => {
    await assert.rejects(api.send(ON, 'type/', { student_type: 'Regular' }), (e) => e.code === 'outcome_unknown');
  });
  await withFetch(async () => reply(409, { error: { code: 'onboarding_conflict', reason: 'fee_changed' } }), async (calls) => {
    await assert.rejects(api.send(ON, 'finalize/', {}), (e) => e.detail.reason === 'fee_changed');
    assert.equal(calls.filter((c) => c.method === 'POST').length, 1);
  });
  await withFetch(async (path) => reply(200, path.includes('status') ? status() : {}), async (calls) => {
    assert.equal(api.parseStatus(await api.get(ON, 'status/')).state, 'onboarding');
    assert.equal(calls[0].path, '/api/v1/academic/onboarding/status/');
  });
});

test('the review and completed result are parsed strictly and never claim verification', () => {
  const parsed = api.parseReview(review());
  assert.deepEqual([parsed.verification_basis, parsed.subject_count, parsed.expected_offering_ids, parsed.units.unknown_count],
    ['student_confirmed', 1, [5], 0]);
  for (const bad of [review({ verification_basis: 'verified' }), review({ expected_offering_ids: [0] }), review({ units: { ...units, total: 3 } }), review({ units: { ...units, lecture: '3.0' } }),
    review({ confirmation_text: '' })]) {
    assert.throws(() => api.parseReview(bad), (e) => e.code === 'invalid_response');
  }
  const result = api.parseResult({ participation_id: 1, student_type: 'Irregular', course: { course_id: 1, code: 'BSIT', name: 'IT' },
    year_level: 1, verification_basis: 'student_confirmed', section: null, subject_count: 1, units,
    subjects: [{ subject_id: 3, code: 'MATH 101', title: 'Math', mis_code: '010024', units: '3.0',
      section: 'BSIT - 1B', instructor: 'Ana Cruz' }], clearance: null, fee: { amount: '1500.00', currency: 'PHP', status: 'Unpaid' } });
  assert.deepEqual([result.verification_basis, result.subjects[0].mis_code, result.section], ['student_confirmed', '010024', null]);
  const panel = readFileSync(new URL('../src/features/onboarding/StudentOnboardingPanel.tsx', import.meta.url), 'utf8');
  assert.match(panel, /'Student classification', 'Academic information', 'Enrolled subjects', 'Review and submit'/);
  // CHANGED EXPECTATION (MT-01): Semester Onboarding is presented as Enrollment Verification.
  assert.match(panel, /Enrollment verification for the active semester/);
  assert.match(panel, /Enrollment verification completed/);
  assert.doesNotMatch(panel, /Semester academic information setup|Academic setup completed/);
  assert.match(panel, /Confirm and submit/);
  assert.match(panel, /Proceed to dashboard/);
  assert.doesNotMatch(panel, /[Pp]ending verification|pending_verification/); // the waiting stage is gone
});

test('the submission is bound to the reviewed semester, offerings, fee and version and is sent once', async () => {
  const body = { expected_version: 4, expected_fee_revision_id: 7, expected_semester_id: 9, expected_offering_ids: [5], confirmed: true };
  await withFetch(async () => { throw new TypeError('network down'); }, async (calls) => {
    await assert.rejects(api.send(ON, 'finalize/', body), (e) => e.code === 'outcome_unknown');
    const posts = calls.filter((c) => c.method === 'POST');
    assert.deepEqual(posts.map((c) => JSON.parse(c.body)), [body]);
  });
  const source = readFileSync(new URL('../src/features/onboarding/onboardingApi.ts', import.meta.url), 'utf8');
  assert.match(source, /expected_semester_id: review\.semester\.semester_id/);
  assert.match(source, /expected_offering_ids: review\.expected_offering_ids/);
});

test('My classes is an Instructor read-only view gated by the exact pinned code', () => {
  const item = navigation.getDashboardItem('my-classes');
  assert.deepEqual([item.integration, item.group, item.requiredAny], ['planned', 'teaching', ['clearance.assignments.self.read']]);
  assert.equal(config.INSTRUCTOR_CLASS_LISTS_ENABLED, false);
  assert.equal(navigation.canOpenDashboardView('my-classes', ['academic.profile.self.read']), false);
});

// ---- MT-01 Enrollment Verification ---------------------------------------------------------------------
const period = (id, label, year, status = 'Closed') => ({ semester_id: id, label, status, school_year_label: year,
  start_date: null, end_date: null });
const enrollment = (overrides = {}) => ({ participation_id: 11, status: 'Verified', verification_basis: 'student_confirmed', source: 'onboarding',
  semester: period(9, 'First semester', '2026–2027', 'Active'), student_type: 'Regular', course: { course_id: 1, code: 'BSIT', name: 'IT' },
  year_level: 3, section: { section_id: 2, name: 'BSIT - 3A', short_name: '3A', year_level: 3 },
  subjects: [{ subject_id: 3, mis_code: '010021', code: 'PC-311', title: 'Application Development', units: '3.0', section: 'BSIT - 3A',
    instructor: 'Instructor A' }], subject_count: 1, units: { total: '3.0', unknown_count: 0 }, ...overrides });
const history = (years) => ({ current_school_year_id: 7, school_years: years });
const year = (id, label, first, second = null) => ({ school_year_id: id, label, start_year: Number(label.slice(0, 4)),
  semesters: [{ term: 1, label: 'First semester', enrollment: first }, { term: 2, label: 'Second semester', enrollment: second }] });

test('MT-01: the sidebar item is Enrollment verification and stays a Student item in every state', () => {
  const item = navigation.getDashboardItem('semester-onboarding');
  assert.equal(item.label, 'Enrollment verification'); // CHANGED EXPECTATION: was "Semester onboarding"
  assert.deepEqual([item.group, item.requiredAny], ['academic', ['academic.profile.self.read']]); // same view id and code
  assert.equal(rules.GATE_TARGET, 'semester-onboarding');
  assert.equal(rules.isProtectedStudentView('semester-onboarding', true), false); // reachable before and after completion
  for (const file of ['features/dashboard/navigation.ts', 'features/onboarding/OnboardingNotice.tsx', 'features/onboarding/MySemesterPanel.tsx',
    'features/dashboard/SessionDashboardPage.tsx', 'features/onboarding/StudentOnboardingPanel.tsx']) {
    const source = readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8');
    assert.doesNotMatch(source, /label: 'Semester onboarding'|semester academic setup|Semester academic information setup|your semester onboarding/i, file);
  }
});

test('MT-01: the School Year history is parsed strictly from finalized records only', () => {
  const parsed = api.parseEnrollmentHistory(history([year(6, '2025–2026', enrollment({ participation_id: 10,
    semester: period(7, 'First semester', '2025–2026'), student_type: 'Irregular', section: null, year_level: 2 })),
  year(7, '2026–2027', enrollment())]));
  assert.deepEqual(parsed.school_years.map((y) => y.label), ['2025–2026', '2026–2027']);
  assert.equal(parsed.current_school_year_id, 7);
  const [older, current] = parsed.school_years;
  assert.deepEqual([older.semesters[0].enrollment.student_type, older.semesters[0].enrollment.section, older.semesters[1].enrollment],
    ['Irregular', null, null]); // each semester keeps its own values; a missing semester is never padded
  assert.deepEqual([current.semesters[0].enrollment.status, current.semesters[0].enrollment.subjects[0].mis_code,
    current.semesters[0].enrollment.subjects[0].units], ['Verified', '010021', '3.0']);
  assert.deepEqual(api.parseEnrollmentHistory({ current_school_year_id: null, school_years: [] }), { current_school_year_id: null, school_years: [] });
  for (const bad of [
    history([year(7, '2026–2027', null)]), // a School Year without any record is never listed
    history([year(7, '2026–2027', enrollment({ status: 'Pending' }))]),
    history([year(7, '2026–2027', enrollment({ subject_count: 2 }))]),
    history([year(7, '2026–2027', enrollment({ units: { total: '3', unknown_count: 0 } }))]), // AC-V06: one decimal place
    history([year(7, '2026–2027', enrollment({ verification_basis: 'verified' }))]),
    history([year(7, '2026–2027', enrollment()), year(7, '2026–2027', enrollment())]),
    { ...history([]), school_years: [{ ...year(7, '2026–2027', enrollment()), semesters: [{ term: 1, label: 'First semester', enrollment: enrollment() }] }] },
  ]) assert.throws(() => api.parseEnrollmentHistory(bad), (e) => e.code === 'invalid_response', JSON.stringify(bad).slice(0, 80));
});

test('MT-01: the history is requested only after completion (or with no active semester) and never while switched off', async () => {
  await withFetch(() => { throw new Error('must not fetch'); }, async (calls) => {
    await assert.rejects(api.getMyEnrollments(), (e) => e.code === 'student_onboarding_unavailable');
    assert.equal(calls.length, 0);
  });
  const panel = readFileSync(new URL('../src/features/onboarding/StudentOnboardingPanel.tsx', import.meta.url), 'utf8');
  assert.match(panel, /\{completed && <EnrollmentHistory \/>\}/);
  assert.equal((panel.match(/<EnrollmentHistory \/>/g) ?? []).length, 2); // completed, and no active semester only
  const view = readFileSync(new URL('../src/features/onboarding/EnrollmentHistory.tsx', import.meta.url), 'utf8');
  for (const header of ['MIS Code', 'Subject Code', 'Title / Description', 'Units', 'Class Section', 'Instructor']) assert.ok(view.includes(`'${header}'`), header);
  for (const field of ['School Year', 'Semester', 'Course', 'Year Level', 'Class Section', 'Student Classification', 'Enrollment Status']) {
    assert.ok(view.includes(field), field);
  }
  assert.match(view, /<MiniFeatureTabs label="School years"/);
});

test('MT-01: records of a Deactivated semester (AC-V04) stay readable while no semester is Active', () => {
  const deactivated = period(9, 'First semester', '2026–2027', 'Deactivated');
  const parsed = api.parseEnrollmentHistory({ current_school_year_id: null, school_years: [year(7, '2026–2027', enrollment({ semester: deactivated }))] });
  assert.equal(parsed.school_years[0].semesters[0].enrollment.semester.status, 'Deactivated');
  assert.equal(api.parsePeriod(deactivated).status, 'Deactivated');
  assert.throws(() => api.parsePeriod({ ...deactivated, status: 'Paused' }), (e) => e.code === 'invalid_response');
});
