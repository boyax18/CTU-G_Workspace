// WF-06 Phase 3 (CL-03 to CL-08): default-off switches, navigation from exact codes plus the session's clearance hints,
// the strictly parsed clearance client (own clearance, request, document, reviews, decisions, batch approval,
// monitoring and signing consents), one POST per confirmation with no retry, and the Legal clearance PDF writer. Every
// request is mocked. Switched-on copies are loaded through module hooks that rewrite the build switches of that copy
// only ("on" enables MT-04 signatures and every Phase 3 switch).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const ON = "({ VITE_WORKSPACE_SIGNATURES_ENABLED: '1', VITE_WORKSPACE_CLEARANCE_STUDENT_ENABLED: '1', "
  + "VITE_WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED: '1', VITE_WORKSPACE_CLEARANCE_REVIEWS_ENABLED: '1', "
  + "VITE_WORKSPACE_CLEARANCE_MONITORING_ENABLED: '1' })?.";
const PROPAGATE = new Set(['./clearanceConfig.ts', './clearanceApi.ts', '../clearance/clearanceConfig.ts',
  '../signatures/signatureConfig.ts', './signatureConfig.ts']);
const hooks = registerHooks({
  resolve(specifier, context, nextResolve) {
    const resolved = nextResolve(specifier, context);
    const query = context.parentURL?.split('?')[1];
    if (query === 'on' && PROPAGATE.has(specifier)) return { ...resolved, url: `${resolved.url}?on`, shortCircuit: true };
    return resolved;
  },
  load(url, context, nextLoad) {
    const [path, query] = url.split('?');
    if (path.endsWith('.ts')) {
      let source = readFileSync(new URL(path), 'utf8');
      if (query === 'on' && (path.endsWith('clearanceConfig.ts') || path.endsWith('signatureConfig.ts'))) {
        source = source.replaceAll('import.meta.env?.', ON);
      }
      const { outputText } = ts.transpileModule(source, {
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ESNext },
      });
      return { format: 'module', source: outputText, shortCircuit: true };
    }
    return nextLoad(url, context);
  },
});
const config = await import('../src/features/clearance/clearanceConfig.ts');
const off = await import('../src/features/clearance/clearanceApi.ts');
const api = await import('../src/features/clearance/clearanceApi.ts?on');
const navOff = await import('../src/features/dashboard/navigation.ts');
const nav = await import('../src/features/dashboard/navigation.ts?on');
const session = await import('../src/features/auth/session.ts');
const pdf = await import('../src/features/clearance/clearancePdf.ts');
const receiptPdf = await import('../src/features/finance/receiptPdf.ts');
const { ApiError } = await import('../src/api/client.ts');
hooks.deregister();

const reply = (status, data, type = 'application/json') => ({ ok: status >= 200 && status < 300, status, headers: new Headers(),
  json: async () => data, blob: async () => new Blob([data], { type }) });
async function withFetch(handler, run) {
  const calls = [];
  const before = globalThis.fetch;
  globalThis.fetch = async (path, init = {}) => {
    calls.push({ path, method: init.method ?? 'GET', body: init.body ? JSON.parse(init.body) : undefined });
    if (path === '/api/v1/auth/csrf/') return reply(200, { csrfToken: 'tok' });
    return handler(path, init);
  };
  try { return await run(calls); } finally { globalThis.fetch = before; }
}
const posts = (calls) => calls.filter((call) => call.method === 'POST');

const semester = (o = {}) => ({ semester_id: 9, term: 'first', label: 'First semester', status: 'Active', school_year_id: 2,
  school_year_label: '2026–2027', ...o });
const request = (o = {}) => ({ request_id: 31, attempt: 1, status: 'Pending', origin: 'student',
  submitted_at: '2026-12-09T02:00:00+00:00', decided_at: null, remarks: null, ...o });
const row = (o = {}) => ({ requirement_id: 11, kind: 'subject_instructor', label: 'Subject instructor', queue: 'subject',
  state: 'Available', reason: null, requestable: true, subject: { subject_id: 4, code: 'IT 101', title: 'Introduction to Computing',
    mis_code: 'MIS-1' }, signatory: 'Ivan Instructor', signed_at: null, method: null, requests: [], ...o });
const settlement = (o = {}) => ({ valid: true, state: 'paid', obligation_id: 51, fee: '300.00', paid: '300.00', balance: '0.00',
  valid_payments: 1, reversed_payments: 0, settled_at: '2026-12-08T02:00:00+00:00', rule: 'processing_treasurer', ...o });
const progress = { signed: 2, total: 9, pending: 0, rejected: 0, available: 5, locked: 2 };
const detail = (o = {}) => ({ clearance_id: 71, status: 'Uncleared', cleared_at: null, created_at: '2026-12-01T02:00:00+00:00',
  semester: semester(), student: { name: 'DELA CRUZ, MARIA', ctug_id: '2026001', course_year_section: 'BSIT - 1A' },
  settlement: settlement(), progress, requirements: [row()], outstanding: [row()], history: [],
  request: { allowed: true, requirement_ids: [11] },
  automatic: { student: { signed: true, consent: true, signature: true }, treasurer: { signed: true, reason: null, rule: 'processing_treasurer' } },
  document: { downloadable: false }, ...o });
const mine = (o = {}) => ({ periods: [{ clearance_id: 71, status: 'Uncleared', semester: semester() }], active_semester: semester(),
  active_finalized: true, clearance: detail(), ...o });
const line = (kind, role, o = {}) => ({ kind, role, name: null, signoff_id: null, ...o });
const documentBody = (o = {}) => ({ clearance_id: 71, status: 'Cleared', cleared_at: '2026-12-10T02:00:00+00:00', downloadable: true,
  title: 'DEPARTMENTAL CLEARANCE', campus: 'GINATILAN CAMPUS', term: '1st', academic_year: '2026–2027',
  student: { name: 'DELA CRUZ, MARIA', course_year_section: 'BSIT - 1A', id_number: '2026001' },
  subjects: [{ requirement_id: 11, code: 'IT 101', title: 'Introduction to Computing', name: 'Ivan Instructor', signoff_id: 91 }],
  minimum_rows: 9,
  left: [line('treasurer_fee', 'ORGANIZATION TREASURER'), line('computer_lab', 'COMPUTER LAB IN-CHARGE'), line('class_adviser', 'CLASS ADVISER')],
  right: [line('student_signature', "STUDENT'S SIGNATURE"), line('organization_adviser', 'ORGANIZATION ADVISER'),
    line('department_chairperson', 'DEPARTMENT CHAIRPERSON')], ...o });
const reviewRow = (o = {}) => ({ ...request(), requirement_id: 11, kind: 'subject_instructor', label: 'Subject instructor',
  semester: semester(), student: { ctug_id: '2026001', full_name: 'Maria Dela Cruz' }, course_year_section: 'BSIT - 1A',
  subject: { code: 'IT 101', title: 'Introduction to Computing', mis_code: 'MIS-1' }, blocker: null, can_decide: true, ...o });
const queue = (o = {}) => ({ queue: 'subject', status: 'pending', page: 1, page_size: 25, total: 1, decisions_enabled: true,
  has_signature: true, filters: [{ value: 5, label: 'MIS-1 · IT 101 · BSIT - 1A' }], results: [reviewRow()], ...o });

test('Phase 3 is off by default: planned pages and no request is sent', async () => {
  assert.deepEqual([config.CLEARANCE_STUDENT_ENABLED, config.CLEARANCE_AUTOMATIC_SIGNING_ENABLED, config.CLEARANCE_REVIEWS_ENABLED,
    config.CLEARANCE_MONITORING_ENABLED], [false, false, false, false]);
  for (const view of ['my-clearance', 'clearance-reviews', 'clearance-monitoring']) {
    assert.equal(navOff.getDashboardItem(view).integration, 'planned');
  }
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    for (const call of [() => off.getMyClearance(), () => off.requestClearance(71), () => off.recoverAutomatic(71),
      () => off.getClearanceDocument(71), () => off.getReviewQueue('subject', { semesterId: null, status: 'pending', q: '', filter: '', page: 1 }),
      () => off.decideRequest(31, 'approve', null), () => off.batchApprove([31]), () => off.getMonitoringOptions(),
      () => off.getMyConsents(), () => off.grantConsent('clearance_student_signature', 'cl04-v1')]) {
      await assert.rejects(call, (error) => error instanceof ApiError && error.status === 503 && error.code === 'clearance_unavailable');
    }
    assert.equal(calls.length, 0);
  });
});

test('navigation needs the exact code AND the session hint for the selected context', () => {
  const codes = ['clearance.requests.self.read', 'clearance.requests.assigned.read', 'clearance.progress.read'];
  for (const view of ['my-clearance', 'clearance-reviews', 'clearance-monitoring']) assert.equal(nav.getDashboardItem(view).integration, 'shell');
  assert.deepEqual(['my-clearance', 'clearance-reviews', 'clearance-monitoring'].map((view) => nav.canOpenDashboardView(view, codes)), [false, false, false]);
  const hints = { my_clearance: true, reviews: true, monitoring: true };
  assert.deepEqual(['my-clearance', 'clearance-reviews', 'clearance-monitoring'].map((view) => nav.canOpenDashboardView(view, codes, false, undefined, hints)),
    [true, true, true]);
  assert.equal(nav.canOpenDashboardView('my-clearance', codes, false, undefined, { my_clearance: false }), false);
  assert.equal(nav.canOpenDashboardView('clearance-monitoring', [], false, undefined, hints), false); // the code is still required
  const modules = nav.getVisibleDashboardModules(codes, false, undefined, hints);
  assert.deepEqual(modules.find((m) => m.id === 'clearance').features.map((f) => f.view),
    ['my-clearance', 'clearance-reviews', 'clearance-monitoring']);
});

test('the session accepts only boolean clearance hints for a role context', async () => {
  const base = { authenticated: true, account: { school_id: '2026001', roles: ['Student'] }, permissions: [],
    role_context: { enabled: true, active_role_id: 3, choices: [{ role_id: 3, role_name: 'Student' }] } };
  await withFetch(() => reply(200, { ...base, clearance: { my_clearance: true } }), async () => {
    assert.deepEqual((await session.getWorkspaceSession()).clearance, { my_clearance: true });
  });
  await withFetch(() => reply(200, base), async () => assert.equal((await session.getWorkspaceSession()).clearance, undefined));
  for (const clearance of [{}, { my_clearance: 'yes' }, { signing: true }, []]) {
    await withFetch(() => reply(200, { ...base, clearance }), async () => {
      await assert.rejects(() => session.getWorkspaceSession(), (error) => error.code === 'invalid_session');
    });
  }
});

test('My clearance parses the own record strictly and asks only for the caller\'s clearance', async () => {
  await withFetch(() => reply(200, mine()), async (calls) => {
    const data = await api.getMyClearance();
    assert.equal(calls[0].path, '/api/v1/clearance/my-clearance/');
    assert.deepEqual([data.clearance.settlement.state, data.clearance.requirements[0].state, data.clearance.request.requirement_ids],
      ['paid', 'Available', [11]]);
  });
  await withFetch(() => reply(200, mine()), async (calls) => {
    await api.getMyClearance(71);
    assert.equal(calls[0].path, '/api/v1/clearance/my-clearance/?clearance_id=71');
  });
  await withFetch(() => reply(200, mine()), async () => {
    await assert.rejects(() => api.getMyClearance(72), (error) => error.code === 'invalid_response'); // another record
  });
  for (const bad of [mine({ clearance: detail({ status: 'Done' }) }), mine({ clearance: detail({ requirements: [row({ state: 'Approved' })] }) }),
    mine({ clearance: detail({ settlement: settlement({ paid: '300' }) }) }), mine({ clearance: detail({ request: { allowed: true, requirement_ids: [0] } }) })]) {
    await withFetch(() => reply(200, bad), async () => {
      await assert.rejects(() => api.getMyClearance(), (error) => error.code === 'invalid_response');
    });
  }
});

test('Request clearance sends one POST per confirmation and never retries', async () => {
  await withFetch(() => reply(201, { submitted: [11], clearance: detail({ request: { allowed: false, requirement_ids: [] } }) }), async (calls) => {
    const result = await api.requestClearance(71);
    assert.equal(result.request.allowed, false);
    assert.deepEqual(posts(calls).map((c) => [c.path, c.body]), [['/api/v1/clearance/my-clearance/71/request/', {}]]);
  });
  await withFetch(() => reply(201, { submitted: [11], clearance: detail() }), async (calls) => {
    await api.requestClearance(71, [11]);
    assert.deepEqual(posts(calls)[0].body, { requirement_ids: [11] });
  });
  await withFetch(() => reply(409, { error: { code: 'clearance_conflict', message: 'raw', reason: 'settlement_required' } }), async (calls) => {
    await assert.rejects(() => api.requestClearance(71), (error) => {
      assert.equal(api.clearanceErrorText(error), 'The organizational fee must be fully and validly settled first.');
      return true;
    });
    assert.equal(posts(calls).length, 1);
  });
  await withFetch(() => reply(201, { submitted: [11], clearance: detail({ clearance_id: 72 }) }), async (calls) => {
    await assert.rejects(() => api.requestClearance(71), (error) => error.outcomeUnknown === true);
    assert.equal(posts(calls).length, 1);
  });
  await withFetch(() => { throw new TypeError('offline'); }, async (calls) => {
    await assert.rejects(() => api.requestClearance(71), (error) => error.outcomeUnknown === true);
    assert.equal(posts(calls).length, 1);
  });
});

test('the document is downloadable only when complete and has exactly six signatory blocks', async () => {
  await withFetch(() => reply(200, documentBody()), async (calls) => {
    const data = await api.getClearanceDocument(71);
    assert.equal(calls[0].path, '/api/v1/clearance/my-clearance/71/document/');
    assert.deepEqual([data.downloadable, data.left.length, data.right.length, data.minimum_rows], [true, 3, 3, 9]);
  });
  for (const bad of [documentBody({ downloadable: true, status: 'Uncleared' }), documentBody({ clearance_id: 72 }),
    documentBody({ left: documentBody().left.slice(0, 2) }), documentBody({ subjects: [{ requirement_id: 11, code: 'IT 101', title: 't', name: null, signoff_id: -1 }] })]) {
    await withFetch(() => reply(200, bad), async () => {
      await assert.rejects(() => api.getClearanceDocument(71), (error) => error.code === 'invalid_response');
    });
  }
  await withFetch(() => reply(200, 'png-bytes', 'image/png'), async (calls) => {
    assert.equal((await api.getClearanceSignature(71, 91)).type, 'image/png');
    assert.equal(calls[0].path, '/api/v1/clearance/my-clearance/71/document/signatures/91/');
  });
  await withFetch(() => reply(200, '<html>', 'text/html'), async () => {
    await assert.rejects(() => api.getClearanceSignature(71, 91), (error) => error.code === 'signature_unavailable');
  });
});

test('reviews: queue filters, separate decisions, remarks only for rejections and explicit batch selection', async () => {
  await withFetch(() => reply(200, queue()), async (calls) => {
    const page = await api.getReviewQueue('subject', { semesterId: 9, status: 'pending', q: ' IT 101 ', filter: '5', page: 2 });
    assert.equal(calls[0].path, '/api/v1/clearance/reviews/subject/?semester_id=9&status=pending&q=IT+101&filter=5&page=2');
    assert.equal(page.results[0].can_decide, true);
  });
  await withFetch(() => reply(200, queue({ queue: 'advisory' })), async () => {
    await assert.rejects(() => api.getReviewQueue('subject', { semesterId: null, status: 'pending', q: '', filter: '', page: 1 }),
      (error) => error.code === 'invalid_response');
  });
  await withFetch(() => reply(200, { request_id: 31, outcome: 'approved', signoff_id: 91, cleared: false }), async (calls) => {
    await api.decideRequest(31, 'approve', null);
    assert.deepEqual(posts(calls).map((c) => [c.path, c.body]), [['/api/v1/clearance/reviews/requests/31/decision/', { decision: 'approve', confirmed: true }]]);
  });
  await withFetch(() => reply(200, { request_id: 31, outcome: 'rejected', cleared: false }), async (calls) => {
    await api.decideRequest(31, 'reject', 'Incomplete laboratory requirements.');
    assert.deepEqual(posts(calls)[0].body, { decision: 'reject', remarks: 'Incomplete laboratory requirements.', confirmed: true });
  });
  await withFetch(() => reply(200, { request_id: 31, outcome: 'rejected', cleared: false }), async () => {
    await assert.rejects(() => api.decideRequest(31, 'approve', null), (error) => error.outcomeUnknown === true);
  });
  await withFetch(() => reply(200, { approved: 1, results: [{ request_id: 31, outcome: 'approved', cleared: false },
    { request_id: 32, outcome: 'refused', reason: 'already_decided' }] }), async (calls) => {
    const result = await api.batchApprove([31, 32]);
    assert.deepEqual(posts(calls)[0].body, { request_ids: [31, 32], confirmed: true });
    assert.deepEqual(result.results.map((r) => r.outcome), ['approved', 'refused']);
  });
  await withFetch(() => { throw new Error('no request expected'); }, async (calls) => {
    for (const ids of [[], [31, 31], Array.from({ length: 41 }, (_, i) => i + 1)]) {
      await assert.rejects(() => api.batchApprove(ids), (error) => error.code === 'invalid_response');
    }
    assert.equal(calls.length, 0);
  });
});

test('monitoring is read only and matches the requested semester', async () => {
  const list = { semester: semester(), page: 1, page_size: 50, total: 1, summary: { clearances: 1, cleared: 0, uncleared: 1 },
    results: [{ clearance_id: 71, status: 'Uncleared', cleared_at: null, student: { ctug_id: '2026001', full_name: 'Maria Dela Cruz' },
      course_year_section: 'BSIT - 1A', settlement: { status: 'Paid', fee: '300.00', paid: '300.00' }, progress: { signed: 2, total: 9 },
      pending: 3, rejected: 0 }] };
  await withFetch(() => reply(200, list), async (calls) => {
    await api.getMonitoringList({ semesterId: 9, schoolYearId: 2, courseId: null, sectionId: null, status: 'pending', q: '', page: 1 });
    assert.equal(calls[0].path, '/api/v1/clearance/monitoring/?semester_id=9&school_year_id=2&status=pending');
    assert.ok(calls.every((call) => call.method === 'GET'));
  });
  await withFetch(() => reply(200, { ...list, semester: semester({ semester_id: 8 }) }), async () => {
    await assert.rejects(() => api.getMonitoringList({ semesterId: 9, schoolYearId: null, courseId: null, sectionId: null, status: '', q: '', page: 1 }),
      (error) => error.code === 'invalid_response');
  });
  const evidence = { signer: 'Ivan Instructor', role: 'Instructor', method: 'manual', signed_at: '2026-12-09T03:00:00+00:00',
    purpose: null, appointment_id: null, rule: null, signature_version: 2 };
  await withFetch(() => reply(200, { clearance_id: 71, status: 'Uncleared', cleared_at: null, semester: semester(), archived: false,
    student: { ctug_id: '2026001', full_name: 'Maria Dela Cruz' }, course_year_section: 'BSIT - 1A', settlement: settlement(), progress,
    requirements: [row({ state: 'Signed', evidence, assigned: 'Ivan Instructor', requests: [request({ status: 'Approved', decided_by: 'Ivan Instructor',
      decided_at: '2026-12-09T03:00:00+00:00' })] })], final_signoff: null, legacy_school_admin_signoffs: 1 }), async () => {
    const data = await api.getMonitoringDetail(71);
    assert.deepEqual([data.requirements[0].evidence.signer, data.legacy_school_admin_signoffs], ['Ivan Instructor', 1]);
    assert.ok(!JSON.stringify(data).includes('image'));
  });
});

test('signing consent is explicit, purpose specific and revocable by its owner', async () => {
  const consent = (o = {}) => ({ consent_id: 5, purpose: 'clearance_student_signature', statement_version: 'cl04-v1',
    granted_at: '2026-12-09T02:00:00+00:00', revoked_at: null, active: true, ...o });
  await withFetch(() => reply(200, { purposes: [{ purpose: 'clearance_student_signature', label: 'Student clearance signature', role: 'Student',
    statement: 'I allow…', statement_version: 'cl04-v1', available: true, signature_ready: true, active: consent(), history: [consent()] }] }),
  async (calls) => {
    const [purpose] = await api.getMyConsents();
    assert.equal(calls[0].path, '/api/v1/signatures/consents/');
    assert.equal(purpose.active.consent_id, 5);
  });
  await withFetch(() => reply(201, { consent: consent(), recovery: { attempted: true, signed: [], complete: true } }), async (calls) => {
    await api.grantConsent('clearance_student_signature', 'cl04-v1');
    assert.deepEqual(posts(calls).map((c) => [c.path, c.body]), [['/api/v1/signatures/consents/grant/',
      { purpose: 'clearance_student_signature', statement_version: 'cl04-v1', confirmed: true }]]);
  });
  await withFetch(() => reply(200, { consent: consent({ active: false, revoked_at: '2026-12-10T02:00:00+00:00' }) }), async (calls) => {
    await api.revokeConsent('clearance_student_signature', 5);
    assert.deepEqual(posts(calls)[0].body, { purpose: 'clearance_student_signature', expected_consent_id: 5 });
  });
  await withFetch(() => { throw new Error('no request expected'); }, async () => {
    await assert.rejects(() => api.grantConsent('receipt_signature', 'cl04-v1'), (error) => error.code === 'invalid_response');
  });
});

test('the Legal clearance PDF splits only at row boundaries and leaves the receipt writer unchanged', () => {
  const box = pdf.contentBox();
  assert.deepEqual([pdf.LEGAL_MM.width, pdf.LEGAL_MM.height, pdf.LEGAL_MARGIN_MM], [215.9, 355.6, 3]);
  assert.ok(Math.abs(box.width - 209.9) < 1e-9 && Math.abs(box.height - 349.6) < 1e-9);
  assert.deepEqual(pdf.pageSlices(900, 1000, [100, 400]), [{ start: 0, end: 900 }]);
  // Each page ends at the last safe break that fits (a row, a block or a copy), never through one.
  assert.deepEqual(pdf.pageSlices(2500, 1000, [300, 950, 1200, 1990, 2400]),
    [{ start: 0, end: 950 }, { start: 950, end: 1200 }, { start: 1200, end: 1990 }, { start: 1990, end: 2500 }]);
  assert.deepEqual(pdf.pageSlices(2500, 1000, []).map((s) => s.end), [1000, 2000, 2500]); // no safe break: cut at the page edge
  const jpeg = new Uint8Array([0xff, 0xd8, 0xff, 0xd9]);
  const text = new TextDecoder('latin1').decode(pdf.buildPagedJpegPdf([{ jpeg, width: 10, height: 10 }, { jpeg, width: 10, height: 5 }]));
  assert.match(text, /\/Count 2 /);
  assert.equal((text.match(/\/Type \/Page /g) ?? []).length, 2);
  assert.equal((text.match(/\/MediaBox \[0 0 612 1008\]/g) ?? []).length, 2); // Legal portrait, 8.5 × 14 in
  const place = pdf.placeOnPage({ width: 794, height: 600 });
  assert.ok(Math.abs(place.width - (209.9 * 72) / 25.4) < 1e-6);
  assert.throws(() => pdf.buildPagedJpegPdf([]), /page count/);
  assert.equal(pdf.clearanceFileName('DELA CRUZ, MARIA', '2026001', '1st', '2026–2027'), 'Clearance-DELA-CRUZ-2026001-1st-Sem-2026-2027.pdf');
  assert.deepEqual(receiptPdf.PAGE_MM, { width: 216, height: 330 });
  assert.equal(receiptPdf.MARGIN_MM, 8);
});

// ---- INT-02 payment reversal reconciliation ---------------------------------------------------------------------

test('INT-02: a correction and the completion history parse strictly; absent fields mean nothing was invalidated', async () => {
  await withFetch(() => reply(200, mine()), async () => {
    const data = await api.getMyClearance();
    assert.deepEqual([data.clearance.correction, data.clearance.completions],
      [{ required: false, since: null, reversal_reference: null }, []]);
  });
  const corrected = detail({
    correction: { required: true, since: '2026-12-10T05:00:00+00:00', reversal_reference: 'RP-20261210-AB12CD34' },
    completions: [{ sequence: 1, cleared_at: '2026-12-09T02:00:00+00:00', valid: false, invalidated_at: '2026-12-10T05:00:00+00:00',
      source: 'completion' }],
    requirements: [row({ kind: 'department_chairperson', state: 'Locked', reason: 'settlement_required', requests: [request({
      status: 'Approved', origin: 'automatic', decided_at: '2026-12-09T02:00:00+00:00', invalidated_at: '2026-12-10T05:00:00+00:00' })] })],
  });
  await withFetch(() => reply(200, mine({ clearance: corrected })), async () => {
    const data = await api.getMyClearance();
    assert.deepEqual([data.clearance.correction.required, data.clearance.completions[0].valid,
      data.clearance.requirements[0].requests[0].invalidated_at], [true, false, '2026-12-10T05:00:00+00:00']);
  });
  const completion = corrected.completions[0];
  for (const bad of [
    { correction: { required: true, since: null, reversal_reference: null } },
    { correction: { required: false, since: null, reversal_reference: 'RP-1' } },
    { completions: [{ ...completion, valid: true }] },
    { completions: [{ ...completion, valid: false, invalidated_at: null }] },
    { completions: [{ ...completion, sequence: 1, valid: true, invalidated_at: null },
      { ...completion, sequence: 2, valid: true, invalidated_at: null }] },
    { completions: [{ ...completion, source: 'manual' }] },
    { requirements: [row({ requests: [request({ status: 'Pending', invalidated_at: '2026-12-10T05:00:00+00:00' })] })] },
  ]) {
    await withFetch(() => reply(200, mine({ clearance: detail(bad) })), async () => {
      await assert.rejects(() => api.getMyClearance(), (error) => error.code === 'invalid_response', JSON.stringify(bad));
    });
  }
});

test('INT-02: an earlier completion is historical evidence, never a downloadable current document', async () => {
  const historical = documentBody({ status: 'Uncleared', downloadable: false,
    validity: { valid: false, completion: 1, invalidated_at: '2026-12-10T05:00:00+00:00' } });
  await withFetch(() => reply(200, historical), async (calls) => {
    const data = await api.getClearanceDocument(71, 1);
    assert.equal(calls[0].path, '/api/v1/clearance/my-clearance/71/completions/1/document/');
    assert.deepEqual([data.downloadable, data.validity.valid, data.validity.completion], [false, false, 1]);
  });
  await withFetch(() => reply(200, documentBody({ validity: { valid: true, completion: null, invalidated_at: null } })), async () => {
    assert.equal((await api.getClearanceDocument(71)).validity.valid, true);
  });
  await withFetch(() => reply(200, documentBody()), async () => {
    assert.deepEqual((await api.getClearanceDocument(71)).validity, { valid: true, completion: null, invalidated_at: null });
  });
  for (const [bad, completion] of [
    [{ ...historical, downloadable: true }, 1],
    [{ ...historical, validity: { ...historical.validity, completion: 2 } }, 1],
    [{ ...historical, validity: { valid: true, completion: 1, invalidated_at: null } }, 1],
    [documentBody({ status: 'Cleared', downloadable: false, validity: { valid: true, completion: 1, invalidated_at: null } }), 1],
    [documentBody(), 1],
  ]) {
    await withFetch(() => reply(200, bad), async () => {
      await assert.rejects(() => api.getClearanceDocument(71, completion), (error) => error.code === 'invalid_response');
    });
  }
});

test('INT-02: monitoring lists clearances needing correction and their reconciliation history', async () => {
  assert.ok(api.MONITORING_STATUSES.includes('correction'));
  const base = { clearance_id: 71, status: 'Uncleared', cleared_at: null, student: { ctug_id: '2026001', full_name: 'Maria Dela Cruz' },
    course_year_section: 'BSIT - 1A', settlement: { status: 'Partial', fee: '300.00', paid: '100.00' }, progress: { signed: 7, total: 9 },
    pending: 0, rejected: 0 };
  const list = { semester: semester(), page: 1, page_size: 25, total: 1,
    summary: { clearances: 1, cleared: 0, uncleared: 1, correction_required: 1 }, results: [{ ...base, correction_required: true }] };
  await withFetch(() => reply(200, list), async (calls) => {
    const page = await api.getMonitoringList({ semesterId: 9, schoolYearId: null, courseId: null, sectionId: null, status: 'correction', q: '', page: 1 });
    assert.equal(calls[0].path, '/api/v1/clearance/monitoring/?semester_id=9&status=correction');
    assert.deepEqual([page.summary.correction_required, page.results[0].correction_required], [1, true]);
  });
  await withFetch(() => reply(200, { ...list, results: [{ ...base, status: 'Cleared', correction_required: true }] }), async () => {
    await assert.rejects(() => api.getMonitoringList({ semesterId: 9, schoolYearId: null, courseId: null, sectionId: null, status: '', q: '', page: 1 }),
      (error) => error.code === 'invalid_response');
  });
  const reconciliation = { recorded_at: '2026-12-10T05:00:00+00:00', previous_status: 'Cleared', reversal_reference: 'RP-20261210-AB12CD34',
    treasurer_approval_withdrawn: true, final_approval_withdrawn: true, completion_invalidated: true, later_enrollments: 1 };
  await withFetch(() => reply(200, { clearance_id: 71, status: 'Uncleared', cleared_at: null, semester: semester(), archived: false,
    student: { ctug_id: '2026001', full_name: 'Maria Dela Cruz' }, course_year_section: 'BSIT - 1A', settlement: settlement({ valid: false, state: 'partial' }),
    progress, requirements: [row()], final_signoff: null, legacy_school_admin_signoffs: 0,
    correction: { required: true, since: '2026-12-10T05:00:00+00:00', reversal_reference: 'RP-20261210-AB12CD34' },
    completions: [{ sequence: 1, cleared_at: '2026-12-09T02:00:00+00:00', valid: false, invalidated_at: '2026-12-10T05:00:00+00:00', source: 'completion' }],
    reconciliations: [reconciliation] }), async () => {
    const data = await api.getMonitoringDetail(71);
    assert.deepEqual([data.correction.required, data.reconciliations[0].later_enrollments, data.completions.length], [true, 1, 1]);
    assert.ok(!Object.hasOwn(data.reconciliations[0], 'reason'));
  });
});
