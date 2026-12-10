// WF-06 Phase 3 (CL-03 to CL-08) in the browser: My clearance (period, settlement, signatures, requirements, history,
// Request clearance and Request again), the DEPARTMENTAL CLEARANCE document (two identical copies, the nine-row
// minimum, expansion, the downloaded Legal PDF and the printed output), automatic signing consent in My signature,
// the Subject, Departmental and Advisory review queues with remarks and explicit batch approval, the Department
// Chairperson's final approval, School Admin monitoring (read only, no signature images) and six appearances at four
// widths. INT-02: a payment reversal that withdrew a completed clearance (the correction notices in My clearance, My
// organizational fee and monitoring, the completion history and the NOT VALID historical record without PDF or print).
// Every API call is answered by a synthetic server: no real accounts, database, credentials or signatures.
// All Phase 3 switches (and the FIN-07 My organizational fee page, for the settlement link) are on for this Vite only.
import assert from 'node:assert/strict';
import { writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { test } from 'node:test';
import { deflateSync } from 'node:zlib';
import { checkCompletedDocument, eventually, readDocument } from './clearanceDocument.mjs';
import { contrastReport, DASHBOARD_TEXT } from './contrastProbe.mjs';
import { scene } from './registrationHarness.mjs';

for (const name of ['SIGNATURES', 'CLEARANCE_STUDENT', 'CLEARANCE_AUTOMATIC_SIGNING', 'CLEARANCE_REVIEWS', 'CLEARANCE_MONITORING',
  'FINANCE_ENROLLED_STUDENTS', 'FINANCE_PAYMENTS', 'FINANCE_STUDENT_FEES']) process.env[`VITE_WORKSPACE_${name}_ENABLED`] = '1';

const ROOT = '/api/v1/clearance/';
const MY = `${ROOT}my-clearance/`;
const EVIDENCE = process.env.CTUG_CLEARANCE_EVIDENCE ?? null;
const PRIVATE = 'PRIVATE-SERVER-DETAIL';
const STAMP = '2026-12-09T02:00:00+00:00';
const semester = { semester_id: 9, term: 'first', label: 'First semester', status: 'Active', school_year_id: 2, school_year_label: '2026–2027' };
const archived = { semester_id: 8, term: 'second', label: 'Second semester', status: 'Archived', school_year_id: 1, school_year_label: '2025–2026' };
const NO_FINANCE = { overview: false, collection_settings: false, enrolled_students: false };
const SESSIONS = {
  student: { role: 'Student', permissions: ['clearance.requests.self.read', 'clearance.signatures.self.manage', 'finance.payments.self.read',
    'finance.receipts.self.read', 'academic.profile.self.read'], clearance: { my_clearance: true },
  finance: { ...NO_FINANCE, my_fees: true, my_receipts: true } },
  instructor: { role: 'Instructor', permissions: ['clearance.requests.assigned.read', 'clearance.subject_requests.sign',
    'clearance.signatures.self.manage'], clearance: { reviews: true } },
  admin: { role: 'School Admin', permissions: ['clearance.progress.read', 'clearance.requests.assigned.read'],
    clearance: { reviews: true, monitoring: true } },
};
const sessionOf = (who) => {
  const { role, permissions, clearance, finance } = SESSIONS[who];
  return { authenticated: true, account: { school_id: 'TEST-ACCOUNT', roles: [role] }, permissions,
    role_context: { enabled: true, active_role_id: 3, choices: [{ role_id: 3, role_name: role }] }, clearance,
    ...(finance ? { finance } : {}) };
};

// ---- synthetic signature image: a thick blue stroke on a transparent background, so its ink can be found in the PDF --

function crc32(bytes) {
  let c, crc = 0xffffffff;
  for (const b of bytes) { c = (crc ^ b) & 0xff; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; crc = (crc >>> 8) ^ c; }
  return (crc ^ 0xffffffff) >>> 0;
}
function chunk(type, body) {
  const out = Buffer.alloc(12 + body.length);
  out.writeUInt32BE(body.length, 0); out.write(type, 4, 'latin1'); body.copy(out, 8);
  out.writeUInt32BE(crc32(Buffer.concat([Buffer.from(type, 'latin1'), body])), 8 + body.length);
  return out;
}
function signaturePng() {
  const width = 150, height = 50, stride = width * 4 + 1, raw = Buffer.alloc(height * stride, 0);
  for (let y = 0; y < height; y++) {
    for (let x = 8; x < 142; x++) {
      if (Math.abs(y - (25 + Math.round(10 * Math.sin(x / 11)))) > 5) continue;
      raw.set([0, 40, 220, 255], y * stride + 1 + x * 4);
    }
  }
  const header = Buffer.alloc(13); header.writeUInt32BE(width, 0); header.writeUInt32BE(height, 4); header[8] = 8; header[9] = 6;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', header), chunk('IDAT', deflateSync(raw)),
    chunk('IEND', Buffer.alloc(0))]);
}
const PNG = signaturePng();

// ---- synthetic WF-06 records ------------------------------------------------------------------------------------------

const LONG = 'with Laboratory Applications, Case Studies and Integrated Field Practice for Information Technology Professionals';
function subjects(count, long = false) {
  return Array.from({ length: count }, (_, i) => ({ requirement_id: 11 + i, code: `IT ${String(101 + i)}`,
    title: long ? `Subject ${i + 1}: Advanced Topics ${LONG}` : `Subject ${i + 1} Fundamentals`,
    instructor: long ? `Prof. Maximiliano Alejandro Dela Cruz-Villanueva ${i + 1}` : `Instructor ${i + 1}` }));
}
const MANUAL = [
  { requirement_id: 61, kind: 'computer_lab', label: 'Computer Lab In-charge', queue: 'departmental', signatory: 'Carlo Lab' },
  { requirement_id: 62, kind: 'organization_adviser', label: 'Organization Adviser', queue: 'departmental', signatory: 'Olivia Adviser' },
  { requirement_id: 63, kind: 'class_adviser', label: 'Class Adviser', queue: 'advisory', signatory: 'Clara Adviser' },
];
const AUTOMATIC = [
  { requirement_id: 64, kind: 'treasurer_fee', label: 'Organization Treasurer', queue: null, signatory: 'Juan Santos' },
  { requirement_id: 65, kind: 'student_signature', label: "Student's signature", queue: null, signatory: 'Maria Dela Cruz' },
];
const CHAIR = { requirement_id: 66, kind: 'department_chairperson', label: 'Department Chairperson', queue: 'departmental', signatory: 'Dina Chair' };

/** The Student's clearance as a stateful record: each requirement has a state and its requests. */
function clearanceRecord({ count = 7, long = false, cleared = false, settled = true } = {}) {
  const rows = [];
  for (const s of subjects(count, long)) {
    rows.push({ requirement_id: s.requirement_id, kind: 'subject_instructor', label: 'Subject instructor', queue: 'subject',
      subject: { subject_id: s.requirement_id, code: s.code, title: s.title, mis_code: `MIS-${s.requirement_id}` }, signatory: s.instructor,
      state: cleared ? 'Signed' : 'Available', requests: [] });
  }
  for (const m of MANUAL) rows.push({ ...m, subject: null, state: cleared ? 'Signed' : 'Available', requests: [] });
  for (const a of AUTOMATIC) rows.push({ ...a, subject: null, state: settled || a.kind === 'student_signature' ? 'Signed' : 'Locked', requests: [] });
  rows.push({ ...CHAIR, subject: null, state: cleared ? 'Signed' : 'Locked', requests: [] });
  if (!cleared) {
    // One subject was already signed and one rejected with remarks (CL-05): the rejected one can be requested again.
    Object.assign(rows[0], { state: 'Signed', requests: [{ request_id: 301, attempt: 1, status: 'Approved', origin: 'student',
      submitted_at: STAMP, decided_at: STAMP, remarks: null }] });
    Object.assign(rows[1], { state: 'Rejected', requests: [{ request_id: 302, attempt: 1, status: 'Rejected', origin: 'student',
      submitted_at: STAMP, decided_at: STAMP, remarks: 'Missing laboratory report.' }] });
  }
  if (!settled) for (const row of rows) if (row.state === 'Available') row.state = 'Locked';
  return { rows, cleared, settled, signoffs: new Map(rows.filter((r) => r.state === 'Signed').map((r) => [r.requirement_id, 400 + r.requirement_id])) };
}

const settlementOf = (settled) => (settled
  ? { valid: true, state: 'paid', obligation_id: 51, fee: '300.00', paid: '300.00', balance: '0.00', valid_payments: 1, reversed_payments: 0,
    settled_at: STAMP, rule: 'processing_treasurer' }
  : { valid: false, state: 'partial', obligation_id: 51, fee: '300.00', paid: '100.00', balance: '200.00', valid_payments: 1, reversed_payments: 1,
    settled_at: null, rule: null });

function detailOf(record, id = 71, sem = semester) {
  const reasonOf = (row) => (row.state !== 'Locked' ? null : !record.settled ? 'settlement_required'
    : row.kind === 'department_chairperson' ? 'awaiting_signatures' : null);
  const rows = record.rows.map((row) => ({ requirement_id: row.requirement_id, kind: row.kind, label: row.label, queue: row.queue,
    state: row.state, reason: reasonOf(row), requestable: record.settled && (row.state === 'Available' || row.state === 'Rejected'),
    subject: row.subject, signatory: row.signatory, signed_at: row.state === 'Signed' ? STAMP : null,
    method: row.state !== 'Signed' ? null : row.queue ? 'manual' : 'automatic', requests: row.requests }));
  const ids = record.cleared ? [] : rows.filter((r) => r.requestable).map((r) => r.requirement_id);
  const count = (state) => rows.filter((r) => r.state === state).length;
  return { clearance_id: id, status: record.cleared ? 'Cleared' : 'Uncleared', cleared_at: record.cleared ? STAMP : null, created_at: STAMP,
    semester: sem, student: { name: 'Maria Dela Cruz', ctug_id: '2026001', course_year_section: 'BSIT - 1A' },
    settlement: settlementOf(record.settled),
    progress: { signed: count('Signed'), total: rows.length, pending: count('Pending'), rejected: count('Rejected'), available: count('Available'),
      locked: count('Locked') },
    requirements: rows, outstanding: rows.filter((r) => r.state !== 'Signed'),
    history: [{ requirement_id: 90, kind: 'school_admin_final', label: 'School Admin (legacy)', queue: null, state: 'Legacy', reason: null,
      requestable: false, subject: null, signatory: 'Former Admin', signed_at: '2026-01-05T02:00:00+00:00', method: 'manual', requests: [] }],
    request: { allowed: ids.length > 0, requirement_ids: ids },
    automatic: { student: { signed: true, consent: true, signature: true },
      treasurer: { signed: record.settled, reason: record.settled ? null : 'settlement_required', rule: record.settled ? 'processing_treasurer' : null } },
    document: { downloadable: record.cleared },
    ...(record.correction ? { correction: record.correction } : {}), ...(record.completions ? { completions: record.completions } : {}) };
}

// ---- INT-02: a completed clearance whose only payment was then reversed -------------------------------------------------

const REVERSED_AT = '2026-12-10T03:30:00+00:00';
const REVERSAL = 'RP-20261210-0A1B2C3D';
/** Everything signed once (completion 1); the reversal withdrew the Treasurer and Chairperson approvals and the completion. */
function reversedRecord() {
  const earlier = clearanceRecord({ count: 7, cleared: true });
  const record = clearanceRecord({ count: 7, cleared: true });
  Object.assign(record, { cleared: false, settled: false, historical: [...earlier.signoffs.values()],
    correction: { required: true, since: REVERSED_AT, reversal_reference: REVERSAL },
    completions: [{ sequence: 1, cleared_at: STAMP, valid: false, invalidated_at: REVERSED_AT, source: 'completion' }] });
  for (const row of record.rows.filter((r) => r.kind === 'treasurer_fee' || r.kind === 'department_chairperson')) {
    row.state = 'Locked';
    record.signoffs.delete(row.requirement_id);
  }
  return { record, earlier };
}

function documentOf(record, id = 71) {
  const line = (row) => ({ name: row.signatory, signoff_id: record.signoffs.get(row.requirement_id) ?? null });
  const block = (kind, role) => ({ kind, role, ...line(record.rows.find((r) => r.kind === kind)) });
  return { clearance_id: id, status: record.cleared ? 'Cleared' : 'Uncleared', cleared_at: record.cleared ? STAMP : null,
    downloadable: record.cleared, title: 'DEPARTMENTAL CLEARANCE', campus: 'GINATILAN CAMPUS', term: '1st', academic_year: '2026–2027',
    student: { name: 'DELA CRUZ, MARIA', course_year_section: 'BSIT - 1A', id_number: '2026001' },
    subjects: record.rows.filter((r) => r.subject).map((r) => ({ requirement_id: r.requirement_id, code: r.subject.code, title: r.subject.title, ...line(r) })),
    minimum_rows: 9,
    left: [block('treasurer_fee', 'ORGANIZATION TREASURER'), block('computer_lab', 'COMPUTER LAB IN-CHARGE'), block('class_adviser', 'CLASS ADVISER')],
    right: [block('student_signature', "STUDENT'S SIGNATURE"), block('organization_adviser', 'ORGANIZATION ADVISER'),
      block('department_chairperson', 'DEPARTMENT CHAIRPERSON')] };
}

/** The Student's synthetic server: My clearance, its document and private signature images, My fee and My signature. */
function studentServer(record, { consents = null, earlier = null } = {}) {
  const state = { record, earlier, requests: [], posts: [], images: [], consents: consents ?? [
    { purpose: 'clearance_student_signature', label: 'Student clearance signature', role: 'Student',
      statement: 'I allow my current saved signature to be applied automatically to the Student’s signature line of my own clearance.',
      statement_version: 'cl04-v1', available: true, signature_ready: true, active: null, history: [] },
    { purpose: 'clearance_treasurer_signature', label: 'Organization Treasurer clearance signature', role: 'Treasurer',
      statement: 'Treasurer statement', statement_version: 'cl04-v1', available: false, signature_ready: true, active: null, history: [] }] };
  const handle = async ({ path, request, respond, route }) => {
    const url = new URL(request.url());
    state.requests.push(`${request.method()} ${path}${url.search}`);
    if (path === '/api/v1/auth/session/') return respond(sessionOf('student'));
    if (request.method() === 'POST') state.posts.push({ path, body: request.postDataJSON() });
    if (path === MY && request.method() === 'GET') {
      return respond({ periods: [{ clearance_id: 71, status: state.record.cleared ? 'Cleared' : 'Uncleared', semester },
        { clearance_id: 70, status: 'Cleared', semester: archived }], active_semester: semester, active_finalized: true,
      clearance: url.searchParams.get('clearance_id') === '70' ? detailOf(clearanceRecord({ count: 6, cleared: true }), 70, archived)
        : detailOf(state.record) });
    }
    if (path === `${MY}71/request/`) {
      const body = request.postDataJSON();
      const ids = body.requirement_ids ?? detailOf(state.record).request.requirement_ids;
      for (const row of state.record.rows.filter((r) => ids.includes(r.requirement_id))) {
        row.requests.push({ request_id: 500 + row.requirement_id + row.requests.length, attempt: row.requests.length + 1, status: 'Pending',
          origin: 'student', submitted_at: STAMP, decided_at: null, remarks: null });
        row.state = 'Pending';
      }
      return respond({ submitted: ids, clearance: detailOf(state.record) }, 201);
    }
    if (path === `${MY}71/document/`) return respond(documentOf(state.record));
    const completion = /^\/api\/v1\/clearance\/my-clearance\/71\/completions\/(\d+)\/document\/$/.exec(path);
    if (completion) {
      const found = (state.record.completions ?? []).find((row) => row.sequence === Number(completion[1]));
      if (!found) return respond({ error: { code: 'not_found', message: PRIVATE } }, 404);
      return respond({ ...documentOf(state.earlier), status: state.record.cleared ? 'Cleared' : 'Uncleared', cleared_at: found.cleared_at,
        downloadable: found.valid, validity: { valid: found.valid, completion: found.sequence, invalidated_at: found.invalidated_at } });
    }
    const image = /^\/api\/v1\/clearance\/my-clearance\/71\/document\/signatures\/(\d+)\/$/.exec(path);
    if (image) {
      state.images.push(Number(image[1]));
      return [...state.record.signoffs.values(), ...(state.record.historical ?? [])].includes(Number(image[1]))
        ? route.fulfill({ status: 200, contentType: 'image/png', body: PNG }) : respond({ error: { code: 'not_found' } }, 404);
    }
    if (path === '/api/v1/finance/my-fees/' && state.record.correction) {
      return respond({ viewer: { mode: 'owner' }, results: [{ obligation_id: 51, fee: '300.00', paid: '0.00', balance: '300.00', status: 'Unpaid',
        zero_fee: false, semester: { ...semester, start_date: '2026-08-10', end_date: '2026-12-18' }, course_code: 'BSIT', year_level: 1,
        section: { section_id: 7, name: 'BSIT 1-A', short_name: '1-A' }, currency: 'PHP', assessed_at: STAMP, settled_at: null,
        settled_without_payment: false, payments: [{ payment_id: 61, reference: 'FP-20261209-0A1B2C10', sequence: 1, amount: '300.00',
          balance_after: '0.00', status_after: 'Paid', method: 'Cash', recorded_at: STAMP,
          receipt: { receipt_id: 71, receipt_number: 'OR-2026/0001', signed: false }, validity: 'reversed',
          reversal: { reference: REVERSAL, reversed_at: REVERSED_AT }, corrects: null }] }] });
    }
    if (path === '/api/v1/finance/my-fees/') {
      return respond({ viewer: { mode: 'owner' }, results: [{ obligation_id: 51, fee: '300.00', paid: '300.00', balance: '0.00', status: 'Paid',
        zero_fee: false, semester: { ...semester, start_date: '2026-08-10', end_date: '2026-12-18' }, course_code: 'BSIT', year_level: 1,
        section: { section_id: 7, name: 'BSIT 1-A', short_name: '1-A' }, currency: 'PHP', assessed_at: STAMP, settled_at: STAMP,
        settled_without_payment: false, payments: [{ payment_id: 61, reference: 'FP-20261209-0A1B2C10', sequence: 1, amount: '300.00',
          balance_after: '0.00', status_after: 'Paid', method: 'Cash', recorded_at: STAMP,
          receipt: { receipt_id: 71, receipt_number: 'OR-2026/0001', signed: false }, validity: 'valid', reversal: null, corrects: null }] }] });
    }
    if (path === '/api/v1/signatures/me/') {
      const current = { signature_id: 11, version: 1, source: 'drawn', is_active: true, width: 150, height: 50, byte_size: PNG.length,
        created_at: STAMP, deactivated_at: null };
      return respond({ current, history: [current], limits: {} });
    }
    if (/^\/api\/v1\/signatures\/me\/\d+\/image\/$/.test(path)) return route.fulfill({ status: 200, contentType: 'image/png', body: PNG });
    if (path === '/api/v1/signatures/consents/') return respond({ purposes: state.consents });
    if (path === '/api/v1/signatures/consents/grant/') {
      const body = request.postDataJSON();
      const purpose = state.consents.find((p) => p.purpose === body.purpose);
      purpose.active = { consent_id: 5 + purpose.history.length, purpose: body.purpose, statement_version: body.statement_version,
        granted_at: STAMP, revoked_at: null, active: true };
      purpose.history = [purpose.active, ...purpose.history];
      return respond({ consent: purpose.active, recovery: { attempted: true, signed: [], complete: true } }, 201);
    }
    if (path === '/api/v1/signatures/consents/revoke/') {
      const body = request.postDataJSON();
      const purpose = state.consents.find((p) => p.purpose === body.purpose);
      const revoked = { ...purpose.active, revoked_at: '2026-12-09T03:00:00+00:00', active: false };
      purpose.history = purpose.history.map((item) => (item.consent_id === revoked.consent_id ? revoked : item));
      purpose.active = null;
      return respond({ consent: revoked });
    }
    return respond({ error: { code: 'not_found', message: PRIVATE } }, 404);
  };
  return { state, handle };
}

// ---- tests ----------------------------------------------------------------------------------------------------------

test('My clearance: period, settlement, automatic signatures, Request again, Request clearance and the in-progress preview', async () => {
  const fake = studentServer(clearanceRecord({ count: 7 }));
  await scene(fake.handle, async (page) => {
    const current = page.getByRole('article', { name: 'First semester, S.Y. 2026–2027' });
    await current.waitFor();
    const text = await current.innerText();
    assert.match(text, /Organizational fee\s*Settled[\s\S]*Fee ₱300\.00 · paid ₱300\.00 · balance ₱0\.00/);
    assert.match(text, /Signatures\s*3 of 13/);
    assert.match(text, /Automatic signatures[\s\S]*Your signature \(Student\)\s*Signed[\s\S]*Organization Treasurer\s*Signed[\s\S]*signed by the Treasurer who recorded it/);
    assert.match(text, /History[\s\S]*not authority/);
    const table = current.getByRole('table', { name: 'Clearance requirements' });
    assert.match(await table.innerText(), /IT 102[\s\S]*Rejected[\s\S]*Missing laboratory report\./);
    assert.equal(await page.getByRole('button', { name: 'Check automatic signatures' }).count(), 0, 'nothing automatic is due');

    // Request again: only the rejected requirement, one POST.
    await current.getByRole('button', { name: 'Request IT 102 again' }).click();
    const again = page.getByRole('dialog', { name: 'Request this requirement again?' });
    assert.match(await again.innerText(), /IT 102[\s\S]*Instructor 2/);
    await again.getByRole('button', { name: 'Request again' }).click();
    await page.getByText('Your clearance request was submitted.').waitFor();
    assert.deepEqual(fake.state.posts, [{ path: `${MY}71/request/`, body: { requirement_ids: [12] } }]);

    // Request clearance: every remaining manual requirement in one action; Student, Treasurer and Chairperson are not listed.
    await current.getByRole('button', { name: 'Request clearance' }).click();
    const all = page.getByRole('dialog', { name: 'Request clearance?' });
    const listed = await all.getByRole('listitem').allInnerTexts();
    assert.equal(listed.length, 8, listed.join('\n'));
    assert.ok(listed.some((item) => /Computer Lab In-charge/.test(item)) && listed.some((item) => /Class Adviser/.test(item)));
    assert.ok(!listed.some((item) => /Treasurer|Student’s signature|Student's signature|Chairperson/.test(item)), listed.join('\n'));
    await all.getByRole('button', { name: 'Request clearance' }).click();
    await all.waitFor({ state: 'hidden' });
    assert.equal(fake.state.posts.length, 2);
    assert.deepEqual(fake.state.posts[1].body, {});
    assert.equal(await current.getByRole('button', { name: 'Request clearance' }).isDisabled(), true);
    assert.match(await current.getByRole('table', { name: 'Clearance requirements' }).innerText(), /Pending/);

    // In progress: the preview shows only recorded signatures; Download PDF and Print stay unavailable.
    await current.getByRole('button', { name: 'Preview document' }).click();
    const viewer = page.getByRole('dialog', { name: /^Departmental clearance - 1st Sem, AY 2026–2027/ });
    await viewer.locator('.cl-copy').first().waitFor();
    await viewer.getByText('This clearance is still in progress.', { exact: false }).waitFor();
    assert.equal(await viewer.getByRole('button', { name: 'Download PDF' }).isDisabled(), true);
    assert.equal(await viewer.getByRole('button', { name: 'Print' }).isDisabled(), true);
    assert.equal(await page.locator('.clearance-print-root').count(), 0, 'nothing printable while in progress');
    await page.waitForFunction(() => [...document.querySelectorAll('dialog.clearance-viewer img.cl-sig-img, dialog.clearance-viewer img.cl-sig-inline')]
      .every((img) => img.complete && img.naturalWidth > 0));
    const { preview } = await readDocument(page);
    assert.deepEqual([preview.copies, preview.same, preview.rows, preview.images], [2, true, [9, 9], [3, 3]],
      'one subject, the Treasurer and the Student are signed so far');
    assert.deepEqual([...new Set(fake.state.images)].sort(), [411, 464, 465], 'only recorded approvals are fetched');
    await page.keyboard.press('Escape');
    await viewer.waitFor({ state: 'hidden' });

    // An archived semester stays readable and protected.
    await page.getByRole('combobox', { name: 'Academic period' }).selectOption('70');
    await page.getByRole('article', { name: 'Second semester, S.Y. 2025–2026' }).getByText('This semester is archived.', { exact: false }).waitFor();
    assert.ok(fake.state.requests.includes(`GET ${MY}?clearance_id=70`));
    assert.ok(!(await page.content()).includes(PRIVATE));
    assert.ok(fake.state.requests.filter((line) => line.startsWith('POST')).every((line) => line.includes('/request/')));
  }, '/dashboard?view=my-clearance');
});

test('an unsettled fee locks requests and links to My organizational fee, which links back once settled', async () => {
  const fake = studentServer(clearanceRecord({ count: 5, settled: false }));
  await scene(fake.handle, async (page) => {
    const current = page.getByRole('article', { name: 'First semester, S.Y. 2026–2027' });
    await current.getByText('Clearance requests open once your organizational fee is fully and validly settled.', { exact: false }).waitFor();
    assert.match(await current.innerText(), /Organizational fee\s*Partially paid/);
    assert.equal(await current.getByRole('button', { name: 'Request clearance' }).isDisabled(), true);
    assert.match(await current.getByRole('table', { name: 'Clearance requirements' }).innerText(), /Locked[\s\S]*Waiting for the organizational fee/);
    await current.getByRole('button', { name: 'Open My organizational fee' }).click();
    await page.getByRole('button', { name: 'Open My clearance' }).click();
    await page.getByRole('article', { name: 'First semester, S.Y. 2026–2027' }).waitFor();
    assert.equal(fake.state.posts.length, 0);
  }, '/dashboard?view=my-clearance');
});

for (const { count, long, label } of [{ count: 5, long: false, label: 'cl03-5-subjects' }, { count: 9, long: false, label: 'cl03-9-subjects' },
  { count: 16, long: true, label: 'cl03-16-long-subjects' }]) {
  test(`CL-03 completed document with ${count}${long ? ' long' : ''} subjects: copies, rows, PDF and print`, async () => {
    const fake = studentServer(clearanceRecord({ count, long, cleared: true }));
    await scene(fake.handle, async (page) => {
      await page.getByRole('button', { name: 'View, download or print' }).click();
      const result = await checkCompletedDocument(page, { count, long, label, evidence: EVIDENCE });
      if (long) assert.ok(result.pages >= 2 && result.printPages >= 2, `${label}: multi-page ${JSON.stringify(result)}`);
      else assert.deepEqual(result, { pages: 1, printPages: 1 }, label);
      assert.equal(fake.state.posts.length, 0, 'viewing, downloading and printing send nothing');
      const signoffs = [...fake.state.record.signoffs.values()].sort();
      assert.deepEqual([...new Set(fake.state.images)].sort(), signoffs, 'exactly the recorded approvals are fetched');
    }, '/dashboard?view=my-clearance', { acceptDownloads: true });
  });
}

test('CL-04 consent in My signature: explicit statement and tick, one POST each, revocable, other purposes hidden', async () => {
  const fake = studentServer(clearanceRecord());
  await scene(fake.handle, async (page) => {
    const card = page.getByRole('article', { name: 'Student clearance signature' });
    await card.waitFor();
    assert.match(await card.innerText(), /Inactive[\s\S]*No active consent/);
    assert.equal(await page.getByRole('article', { name: 'Organization Treasurer clearance signature' }).count(), 0, 'unavailable purpose hidden');
    await card.getByRole('button', { name: 'Give consent' }).click();
    const grant = page.getByRole('dialog', { name: 'Give consent to automatic signing?' });
    assert.match(await grant.innerText(), /Student’s signature line of my own clearance[\s\S]*cl04-v1/);
    const confirm = grant.getByRole('button', { name: 'Give consent' });
    assert.equal(await confirm.isDisabled(), true, 'the statement must be confirmed first');
    await grant.getByLabel('I have read this statement and give my consent for this purpose only.').check();
    await confirm.click();
    await page.getByText('Consent given. From now on', { exact: false }).waitFor();
    await card.getByText('Consent given', { exact: false }).waitFor();
    assert.ok(!/Inactive/.test(await card.innerText()), 'the badge reads Active');
    assert.deepEqual(fake.state.posts, [{ path: '/api/v1/signatures/consents/grant/',
      body: { purpose: 'clearance_student_signature', statement_version: 'cl04-v1', confirmed: true } }]);
    await card.getByRole('button', { name: 'Revoke consent' }).click();
    await page.getByRole('dialog', { name: 'Revoke this consent?' }).getByRole('button', { name: 'Revoke consent' }).click();
    await page.getByText('Consent revoked.').waitFor();
    await card.getByText('No active consent', { exact: false }).waitFor();
    assert.match(await card.innerText(), /Inactive[\s\S]*Earlier consents/);
    assert.deepEqual(fake.state.posts[1], { path: '/api/v1/signatures/consents/revoke/',
      body: { purpose: 'clearance_student_signature', expected_consent_id: 5 } });
    assert.equal(fake.state.posts.length, 2);
  }, '/dashboard?view=my-signature');
});

// ---- reviews (CL-06, CL-07) -------------------------------------------------------------------------------------------

function reviewServer({ who = 'instructor', decisions = true, signature = true } = {}) {
  const state = { requests: [], posts: [] };
  const student = (n) => ({ ctug_id: `20260${String(n).padStart(2, '0')}`, full_name: `Student ${n}` });
  const subjectRow = (n, o = {}) => ({ request_id: 700 + n, attempt: 1, status: 'Pending', origin: 'student', submitted_at: STAMP,
    decided_at: null, remarks: null, requirement_id: 800 + n, kind: 'subject_instructor', label: 'Subject instructor', semester,
    student: student(n), course_year_section: 'BSIT - 1A', subject: { code: 'IT 101', title: 'Introduction to Computing', mis_code: 'MIS-11' },
    blocker: null, can_decide: true, ...o });
  const rows = {
    subject: [subjectRow(1), subjectRow(2), subjectRow(3), subjectRow(4, { can_decide: false, blocker: 'settlement_required' })],
    departmental: [{ ...subjectRow(5), kind: 'computer_lab', label: 'Computer Lab In-charge', subject: null },
      { ...subjectRow(6), kind: 'department_chairperson', label: 'Department Chairperson', subject: null, origin: 'automatic' }],
    advisory: [{ ...subjectRow(7), kind: 'class_adviser', label: 'Class Adviser', subject: null, attempt: 2 }],
  };
  const all = () => Object.values(rows).flat();
  const handle = async ({ path, request, respond }) => {
    const url = new URL(request.url());
    state.requests.push(`${request.method()} ${path}${url.search}`);
    if (path === '/api/v1/auth/session/') return respond(sessionOf(who));
    if (request.method() === 'POST') state.posts.push({ path, body: request.postDataJSON() });
    if (path === `${ROOT}reviews/periods/`) return respond({ results: [semester, archived] });
    const queue = /^\/api\/v1\/clearance\/reviews\/(subject|departmental|advisory)\/$/.exec(path)?.[1];
    if (queue) {
      const status = url.searchParams.get('status') ?? 'pending';
      const wanted = { pending: 'Pending', signed: 'Approved', rejected: 'Rejected' }[status];
      // As in Django, a request is decidable only while decisions are switched on for the caller.
      const results = rows[queue].filter((row) => row.status === wanted).map((row) => ({ ...row, can_decide: row.can_decide && decisions }));
      return respond({ queue, status, page: 1, page_size: 25, total: results.length, decisions_enabled: decisions, has_signature: signature,
        filters: queue === 'subject' ? [{ value: 11, label: 'MIS-11 · IT 101 · BSIT - 1A' }] : [], results });
    }
    const detail = /^\/api\/v1\/clearance\/reviews\/requests\/(\d+)\/$/.exec(path);
    if (detail) {
      const row = all().find((item) => item.request_id === Number(detail[1]));
      return respond({ request: row, history: [{ request_id: row.request_id, attempt: 1, status: row.status, origin: row.origin,
        submitted_at: STAMP, decided_at: row.decided_at, remarks: row.remarks }], settlement: { state: 'paid', valid: true },
      clearance: { clearance_id: 71, status: 'Uncleared', progress: { signed: 12, total: 13, pending: 1, rejected: 0, available: 0, locked: 0 },
        requirements: row.kind === 'department_chairperson' ? [{ kind: 'subject_instructor', label: 'Subject instructor', subject: 'IT 101', state: 'Signed' },
          { kind: 'department_chairperson', label: 'Department Chairperson', subject: null, state: 'Pending' }] : null } });
    }
    const decision = /^\/api\/v1\/clearance\/reviews\/requests\/(\d+)\/decision\/$/.exec(path);
    if (decision) {
      const body = request.postDataJSON();
      const row = all().find((item) => item.request_id === Number(decision[1]));
      Object.assign(row, { status: body.decision === 'approve' ? 'Approved' : 'Rejected', decided_at: STAMP, remarks: body.remarks ?? null, can_decide: false });
      return respond({ request_id: row.request_id, outcome: body.decision === 'approve' ? 'approved' : 'rejected',
        cleared: body.decision === 'approve' && row.kind === 'department_chairperson', ...(body.decision === 'approve' ? { signoff_id: 900 } : {}) });
    }
    if (path === `${ROOT}reviews/batch-approve/`) {
      const body = request.postDataJSON();
      // The second selected request was decided elsewhere meanwhile: it is refused and reported, never approved silently.
      const results = body.request_ids.map((requestId, k) => {
        const row = all().find((item) => item.request_id === requestId);
        if (k === 1) { row.status = 'Rejected'; row.remarks = 'Decided elsewhere'; row.decided_at = STAMP; return { request_id: requestId, outcome: 'refused', reason: 'already_decided' }; }
        Object.assign(row, { status: 'Approved', decided_at: STAMP, can_decide: false });
        return { request_id: requestId, outcome: 'approved', cleared: false };
      });
      return respond({ approved: results.filter((r) => r.outcome === 'approved').length, results });
    }
    return respond({ error: { code: 'not_found', message: PRIVATE } }, 404);
  };
  return { state, rows, handle };
}

test('CL-06 Subject queue: approve, reject with remarks, explicit batch approval with a stale refusal, filters and history', async () => {
  const fake = reviewServer();
  await scene(fake.handle, async (page) => {
    const table = page.getByRole('table', { name: 'Clearance requests' });
    await table.waitFor();
    assert.equal(await table.getByRole('row').count(), 5);
    assert.match(await table.innerText(), /Student 4[\s\S]*Waiting for the organizational fee/);
    assert.equal(await page.getByRole('checkbox', { name: 'Select Student 4, IT 101 Introduction to Computing' }).isDisabled(), true);

    // Approve one request.
    await table.getByRole('row', { name: /Student 1/ }).getByRole('button', { name: 'Approve' }).click();
    const approve = page.getByRole('dialog', { name: 'Approve this request?' });
    await approve.getByRole('button', { name: 'Approve' }).click();
    await page.getByText('Approved. Your signature was applied.').waitFor();
    assert.deepEqual(fake.state.posts[0], { path: `${ROOT}reviews/requests/701/decision/`, body: { decision: 'approve', confirmed: true } });

    // Reject needs remarks.
    await table.getByRole('row', { name: /Student 2/ }).getByRole('button', { name: 'Reject' }).click();
    const reject = page.getByRole('dialog', { name: 'Reject this request?' });
    assert.equal(await reject.getByRole('button', { name: 'Reject request' }).isDisabled(), true);
    await reject.getByLabel('Reason for the rejection').fill('   ');
    assert.equal(await reject.getByRole('button', { name: 'Reject request' }).isDisabled(), true, 'blank remarks are not remarks');
    await reject.getByLabel('Reason for the rejection').fill('Laboratory manual not returned.');
    await reject.getByRole('button', { name: 'Reject request' }).click();
    await page.getByText('The request was rejected with your remarks.').waitFor();
    assert.deepEqual(fake.state.posts[1].body, { decision: 'reject', remarks: 'Laboratory manual not returned.', confirmed: true });

    // Batch: only explicitly selected requests; the stale one is refused and listed.
    fake.rows.subject.push({ ...fake.rows.subject[0], request_id: 709, requirement_id: 809, status: 'Pending', can_decide: true,
      student: { ctug_id: '2026009', full_name: 'Student 9' }, decided_at: null });
    await page.getByRole('combobox', { name: 'Status' }).selectOption('signed');
    await page.getByRole('combobox', { name: 'Status' }).selectOption('pending');
    await table.getByRole('row', { name: /Student 9/ }).waitFor();
    await page.getByRole('checkbox', { name: 'Select Student 3, IT 101 Introduction to Computing' }).check();
    await page.getByRole('checkbox', { name: 'Select Student 9, IT 101 Introduction to Computing' }).check();
    await page.getByRole('button', { name: 'Approve selected (2)' }).click();
    await page.getByRole('dialog', { name: 'Approve 2 selected requests?' }).getByRole('button', { name: 'Approve selected' }).click();
    const results = page.getByRole('region', { name: 'Batch approval results' });
    await results.waitFor();
    assert.match(await results.innerText(), /1 of 2 selected requests approved\.[\s\S]*Request 709: It was already decided\./);
    assert.deepEqual(fake.state.posts[2], { path: `${ROOT}reviews/batch-approve/`, body: { request_ids: [703, 709], confirmed: true } });

    // History: signed by me and rejected by me.
    await page.getByRole('combobox', { name: 'Status' }).selectOption('rejected');
    await table.getByText('“Laboratory manual not returned.”').waitFor();
    await page.getByRole('combobox', { name: 'Status' }).selectOption('signed');
    assert.equal(await table.getByRole('row').count(), 3);
    // Filters reach the server as parameters; nothing is decided by the browser.
    await page.getByRole('combobox', { name: 'Academic period' }).selectOption('9');
    await page.getByRole('combobox', { name: 'Class' }).selectOption('11');
    await page.getByPlaceholder('Name, ID, subject or MIS code').fill('Student 3');
    await eventually(() => fake.state.requests.includes(`GET ${ROOT}reviews/subject/?semester_id=9&status=signed&q=Student+3&filter=11`),
      () => fake.state.requests.join('\n'));
    assert.equal(fake.state.posts.length, 3);
    assert.ok(!(await page.content()).includes(PRIVATE));
  }, '/dashboard?view=clearance-reviews');
});

test('CL-06/07 Departmental and Advisory queues: the Chairperson final approval completes the clearance', async () => {
  const fake = reviewServer({ who: 'admin' });
  await scene(fake.handle, async (page) => {
    await page.getByRole('table', { name: 'Clearance requests' }).waitFor();
    await page.getByRole('tab', { name: 'Departmental signatories' }).click();
    const table = page.getByRole('table', { name: 'Clearance requests' });
    await table.getByRole('row', { name: /Department Chairperson/ }).waitFor();
    await table.getByRole('button', { name: 'View request of Student 6' }).click();
    const detail = page.getByRole('dialog', { name: 'Clearance request' });
    await detail.getByText('Every requirement of this clearance').waitFor();
    assert.match(await detail.innerText(), /created automatically/);
    await detail.getByRole('button', { name: 'Approve' }).click();
    const final = page.getByRole('dialog', { name: 'Approve and complete this clearance?' });
    assert.match(await final.innerText(), /marked Cleared and its document becomes available/);
    await final.getByRole('button', { name: 'Approve' }).click();
    await page.getByText('Approved. The clearance is now complete.').waitFor();
    assert.deepEqual(fake.state.posts, [{ path: `${ROOT}reviews/requests/706/decision/`, body: { decision: 'approve', confirmed: true } }]);
    await page.getByRole('tab', { name: 'Advisory signatories' }).click();
    await page.getByRole('table', { name: 'Clearance requests' }).getByText('Attempt 2').waitFor();
    assert.equal(fake.state.posts.length, 1);
  }, '/dashboard?view=clearance-reviews');
});

test('reviews without decisions or without a saved signature explain what is missing and offer no approval', async () => {
  await scene(reviewServer({ decisions: false }).handle, async (page) => {
    await page.getByText('Decisions are not available yet. You can review the requests.').waitFor();
    assert.equal(await page.getByRole('button', { name: /^Approve/ }).count(), 0);
    assert.equal(await page.getByRole('checkbox').count(), 0);
  }, '/dashboard?view=clearance-reviews');
  await scene(reviewServer({ signature: false }).handle, async (page) => {
    await page.getByText('Save your signature in My signature before approving.', { exact: false }).waitFor();
    await page.getByRole('button', { name: 'Open My signature' }).waitFor();
  }, '/dashboard?view=clearance-reviews');
});

// ---- monitoring (CL-08) -------------------------------------------------------------------------------------------------

function monitoringServer({ reversal = false } = {}) {
  const state = { requests: [], posts: [] };
  const handle = async ({ path, request, respond }) => {
    const url = new URL(request.url());
    state.requests.push(`${request.method()} ${path}${url.search}`);
    if (path === '/api/v1/auth/session/') return respond(sessionOf('admin'));
    if (request.method() === 'POST') state.posts.push({ path });
    if (path === `${ROOT}monitoring/options/`) {
      return respond({ school_years: [{ school_year_id: 2, label: '2026–2027' }, { school_year_id: 1, label: '2025–2026' }],
        semesters: [semester, archived], courses: [{ course_id: 1, code: 'BSIT', name: 'Information Technology' }, { course_id: 2, code: 'BSED', name: 'Education' }],
        sections: [{ section_id: 7, course_id: 1, name: 'BSIT 1-A' }, { section_id: 8, course_id: 2, name: 'BSED 1-A' }],
        statuses: ['cleared', 'uncleared', 'pending', 'rejected', 'unsettled', ...(reversal ? ['correction'] : [])] });
    }
    if (path === `${ROOT}monitoring/`) {
      const sem = url.searchParams.get('semester_id') === '8' ? archived : semester;
      const corrected = url.searchParams.get('status') === 'correction';
      const reversed = { clearance_id: 73, status: 'Uncleared', cleared_at: null, student: { ctug_id: '2026003', full_name: 'Ana Reyes' },
        course_year_section: 'BSIT - 1A', settlement: { status: 'Unpaid', fee: '300.00', paid: '0.00' }, progress: { signed: 11, total: 13 },
        pending: 0, rejected: 0, correction_required: true };
      if (reversal && corrected) {
        return respond({ semester: sem, page: 1, page_size: 50, total: 1,
          summary: { clearances: 3, cleared: 1, uncleared: 2, correction_required: 1 }, results: [reversed] });
      }
      const summary = reversal ? { clearances: 3, cleared: 1, uncleared: 2, correction_required: 1 } : { clearances: 2, cleared: 1, uncleared: 1 };
      return respond({ semester: sem, page: 1, page_size: 50, total: reversal ? 3 : 2, summary, results: [
        { clearance_id: 71, status: 'Uncleared', cleared_at: null, student: { ctug_id: '2026001', full_name: 'Maria Dela Cruz' },
          course_year_section: 'BSIT - 1A', settlement: { status: 'Paid', fee: '300.00', paid: '300.00' }, progress: { signed: 9, total: 13 }, pending: 3, rejected: 1 },
        ...(reversal ? [reversed] : []),
        { clearance_id: 72, status: 'Cleared', cleared_at: STAMP, student: { ctug_id: '2026002', full_name: 'Jose Rizal Santos' },
          course_year_section: 'BSIT - 1A', settlement: { status: 'Paid', fee: '300.00', paid: '300.00' }, progress: { signed: 13, total: 13 }, pending: 0, rejected: 0 }] });
    }
    if (path === `${ROOT}monitoring/72/`) {
      const record = detailOf(clearanceRecord({ count: 7, cleared: true }), 72);
      const evidence = (row) => ({ signer: row.signatory, role: row.label, method: row.method, signed_at: STAMP, purpose: row.method === 'automatic' ? 'clearance' : null,
        appointment_id: row.queue === 'departmental' ? 3 : null, rule: row.kind === 'treasurer_fee' ? 'processing_treasurer' : null, signature_version: 1 });
      return respond({ clearance_id: 72, status: 'Cleared', cleared_at: STAMP, semester, archived: false,
        student: { ctug_id: '2026002', full_name: 'Jose Rizal Santos' }, course_year_section: 'BSIT - 1A', settlement: record.settlement,
        progress: record.progress, requirements: [...record.requirements.map((row) => ({ ...row, evidence: evidence(row), assigned: 'Current Assignee' })),
          ...record.history], final_signoff: { signer: 'Dina Chair', role: 'Department Chairperson', method: 'manual', signed_at: STAMP, purpose: null,
          appointment_id: 4, rule: null, signature_version: 2 }, legacy_school_admin_signoffs: 1 });
    }
    if (reversal && path === `${ROOT}monitoring/73/`) {
      const { record } = reversedRecord();
      const detail = detailOf(record, 73);
      const evidence = (row) => (row.state !== 'Signed' ? null : { signer: row.signatory, role: row.label, method: row.method, signed_at: STAMP,
        purpose: row.method === 'automatic' ? 'clearance' : null, appointment_id: row.queue === 'departmental' ? 3 : null, rule: null, signature_version: 1 });
      return respond({ clearance_id: 73, status: 'Uncleared', cleared_at: null, semester, archived: false,
        student: { ctug_id: '2026003', full_name: 'Ana Reyes' }, course_year_section: 'BSIT - 1A', settlement: detail.settlement,
        progress: detail.progress, requirements: detail.requirements.map((row) => ({ ...row, evidence: evidence(row), assigned: 'Current Assignee' })),
        final_signoff: null, legacy_school_admin_signoffs: 0, correction: record.correction, completions: record.completions,
        reconciliations: [{ recorded_at: REVERSED_AT, previous_status: 'Cleared', reversal_reference: REVERSAL, treasurer_approval_withdrawn: true,
          final_approval_withdrawn: true, completion_invalidated: true, later_enrollments: 1 }] });
    }
    return respond({ error: { code: 'not_found', message: PRIVATE } }, 404);
  };
  return { state, handle };
}

test('CL-08 monitoring: filters, summary, read-only details with historical evidence and no signature images', async () => {
  const fake = monitoringServer();
  await scene(fake.handle, async (page) => {
    const table = page.getByRole('table', { name: 'Clearances' });
    await table.waitFor();
    assert.match(await page.locator('main').innerText(), /Clearances\s*2[\s\S]*Cleared\s*1[\s\S]*In progress\s*1/);
    assert.ok(fake.state.requests.includes(`GET ${ROOT}monitoring/?semester_id=9&school_year_id=2`), fake.state.requests.join('\n'));
    await page.getByRole('combobox', { name: 'Course' }).selectOption('2');
    assert.deepEqual(await page.getByRole('combobox', { name: 'Class section' }).locator('option').allInnerTexts(), ['All class sections', 'BSED 1-A']);
    await page.getByRole('combobox', { name: 'Status' }).selectOption('pending');
    await eventually(() => fake.state.requests.includes(`GET ${ROOT}monitoring/?semester_id=9&school_year_id=2&course_id=2&status=pending`),
      () => fake.state.requests.join('\n'));
    await table.getByRole('button', { name: 'View clearance of Jose Rizal Santos' }).click();
    const detail = page.getByRole('dialog', { name: 'Clearance details' });
    await detail.getByText('Read only. Signature images are not shown here', { exact: false }).waitFor();
    const text = await detail.innerText();
    assert.match(text, /Final approval: Dina Chair \(Department Chairperson\)/);
    assert.match(text, /Earlier records/);
    assert.equal(await detail.locator('img').count(), 0, 'no signature images');
    assert.equal(await detail.getByRole('button', { name: /Approve|Reject|Sign/ }).count(), 0, 'no signing authority');
    await detail.getByRole('button', { name: 'Close' }).click();
    await page.getByRole('combobox', { name: 'School year' }).selectOption('1');
    await page.getByRole('combobox', { name: 'Semester' }).selectOption('8');
    await page.getByText('This semester is archived. Its clearance records are protected', { exact: false }).waitFor();
    assert.equal(fake.state.posts.length, 0);
    assert.ok(fake.state.requests.filter((line) => line.includes('/clearance/')).every((line) => /\/clearance\/monitoring\//.test(line)));
  }, '/dashboard?view=clearance-monitoring');
});

test('INT-02 My clearance after a reversal: correction notice, completion history and the NOT VALID record without PDF or print', async () => {
  const { record, earlier } = reversedRecord();
  const fake = studentServer(record, { earlier });
  await scene(fake.handle, async (page) => {
    const current = page.getByRole('article', { name: 'First semester, S.Y. 2026–2027' });
    await current.waitFor();
    const text = await current.innerText();
    assert.match(text, /Clearance\s*Correction required/);
    assert.match(text, /Your completed clearance is no longer valid[\s\S]*RP-20261210-0A1B2C3D[\s\S]*Your other signatures are kept/);
    assert.match(await current.getByRole('table', { name: 'Clearance requirements' }).innerText(), /Organization Treasurer[\s\S]*Locked/);
    const history = page.getByRole('region', { name: 'Completion history' });
    assert.match(await history.innerText(), /Completion 1[\s\S]*not valid since/);
    assert.equal(await page.getByRole('button', { name: 'View, download or print' }).count(), 0, 'no current document is offered');

    const opener = history.getByRole('button', { name: 'View completion 1 record' });
    await opener.click();
    const viewer = page.getByRole('dialog', { name: /^Departmental clearance - 1st Sem, AY 2026–2027 · completion 1$/ });
    await viewer.locator('.cl-copy').first().waitFor();
    await viewer.getByText('Not valid. This is the document of an earlier completion', { exact: false }).waitFor();
    assert.equal(await viewer.getByRole('button', { name: 'Download PDF' }).isDisabled(), true);
    assert.equal(await viewer.getByRole('button', { name: 'Print' }).isDisabled(), true);
    assert.equal(await page.locator('.clearance-print-root').count(), 0, 'nothing printable');
    const marks = await page.evaluate(() => {
      const overlay = document.querySelector('dialog.clearance-viewer .clearance-viewer-paper .clearance-invalid-overlay');
      const items = [...(overlay?.querySelectorAll('.clearance-invalid-mark') ?? [])];
      const style = items[0] && getComputedStyle(items[0]);
      return { hidden: overlay?.getAttribute('aria-hidden'), count: items.length, text: items.map((m) => m.innerText.replace(/\s+/g, ' ')),
        inDocument: !!document.querySelector('.ctug-clearance .clearance-invalid-mark'),
        colours: style && [style.color, style.backgroundColor, style.borderTopColor] };
    });
    assert.equal(marks.hidden, 'true');
    assert.equal(marks.count, 2, 'one mark per copy');
    assert.ok(marks.text.every((line) => /^NOT VALID Completion 1 · invalidated .+ after a payment reversal$/.test(line)), marks.text.join('\n'));
    assert.equal(marks.inDocument, false, 'the approved document itself is unchanged');
    assert.deepEqual(marks.colours, ['rgb(204, 0, 0)', 'rgb(255, 255, 255)', 'rgb(204, 0, 0)']);
    await page.waitForFunction(() => [...document.querySelectorAll('dialog.clearance-viewer img.cl-sig-img, dialog.clearance-viewer img.cl-sig-inline')]
      .every((img) => img.complete && img.naturalWidth > 0));
    const { preview } = await readDocument(page);
    assert.deepEqual([preview.copies, preview.same], [2, true]);
    assert.deepEqual([...new Set(fake.state.images)].sort(), [...earlier.signoffs.values()].sort(), 'the completion\'s own approvals');
    await page.keyboard.press('Escape');
    await viewer.waitFor({ state: 'hidden' });
    assert.equal(await page.evaluate(() => document.activeElement?.getAttribute('aria-label')), 'View completion 1 record');
    assert.ok(fake.state.requests.includes(`GET ${MY}71/completions/1/document/`), fake.state.requests.join('\n'));
    assert.equal(fake.state.posts.length, 0, 'viewing sends nothing');
    assert.ok(!(await page.content()).includes(PRIVATE));
  }, '/dashboard?view=my-clearance');
});

test('INT-02 My organizational fee explains the reversal and links to My clearance', async () => {
  const { record, earlier } = reversedRecord();
  const fake = studentServer(record, { earlier });
  await scene(fake.handle, async (page) => {
    const notice = page.getByText('A reversed payment no longer counts toward this fee', { exact: false });
    await notice.waitFor();
    assert.match(await page.locator('main').innerText(), /RP-20261210-0A1B2C3D/);
    await page.getByRole('button', { name: 'Open My clearance' }).click();
    await page.getByRole('article', { name: 'First semester, S.Y. 2026–2027' }).getByText('Your completed clearance is no longer valid').waitFor();
    assert.equal(fake.state.posts.length, 0);
  }, '/dashboard?view=my-payments');
});

test('INT-02 monitoring: the correction filter, row badge, count and the read-only reversal history', async () => {
  const fake = monitoringServer({ reversal: true });
  await scene(fake.handle, async (page) => {
    const table = page.getByRole('table', { name: 'Clearances' });
    await table.waitFor();
    assert.match(await page.locator('main').innerText(), /In progress\s*2[\s\S]*1 need correction after a payment reversal/);
    assert.match(await table.innerText(), /Ana Reyes[\s\S]*Correction required/);
    await page.getByRole('combobox', { name: 'Status' }).selectOption('correction');
    await eventually(() => fake.state.requests.includes(`GET ${ROOT}monitoring/?semester_id=9&school_year_id=2&status=correction`),
      () => fake.state.requests.join('\n'));
    await eventually(async () => (await table.getByRole('row').count()) === 2, () => 'one correction row');
    await table.getByRole('button', { name: 'View clearance of Ana Reyes' }).click();
    const detail = page.getByRole('dialog', { name: 'Clearance details' });
    await detail.getByText('Correction required: a payment reversal', { exact: false }).waitFor();
    const reversals = await detail.getByRole('region', { name: 'Payment reversals' }).innerText();
    assert.match(reversals, /RP-20261210-0A1B2C3D/);
    assert.match(await detail.getByRole('region', { name: 'Completions' }).innerText(), /1/);
    assert.equal(await detail.locator('img').count(), 0, 'no signature images');
    assert.equal(await detail.getByRole('button', { name: /Approve|Reject|Sign/ }).count(), 0, 'no signing authority');
    assert.equal(fake.state.posts.length, 0);
  }, '/dashboard?view=clearance-monitoring');
});

// ---- appearances -----------------------------------------------------------------------------------------------------

const SHOTS = new Set(['light solid 1440', 'system glass 768', 'dark glass 360']);

async function sweep(page, label, extra = async () => {}) {
  for (const [theme, scheme] of [['light', 'light'], ['system', 'dark'], ['dark', 'dark']]) {
    await page.emulateMedia({ colorScheme: scheme });
    for (const style of ['solid', 'glass']) {
      await page.evaluate(([t, s]) => {
        localStorage.setItem('ctug-theme', t); localStorage.setItem('ctug-style', s);
        document.documentElement.classList.toggle('dark', t === 'dark' || (t === 'system' && matchMedia('(prefers-color-scheme: dark)').matches));
        document.documentElement.classList.toggle('theme-black', t === 'dark');
        document.documentElement.dataset.style = s;
      }, [theme, style]);
      for (const width of [360, 768, 1024, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        const where = `${label} ${theme} ${style} ${width}px`;
        await page.waitForFunction(() => !document.getAnimations().some((animation) => animation instanceof CSSTransition));
        await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${where}: no horizontal page scroll`);
        await extra(where);
        for (const { text, ratio } of await contrastReport(page, DASHBOARD_TEXT)) assert.ok(ratio >= 4.5, `${where} ${text}: ${ratio.toFixed(2)}`);
        // Three of the 24 combinations per screen are kept as evidence (every combination is checked).
        if (EVIDENCE && SHOTS.has(`${theme} ${style} ${width}`)) {
          await writeFile(join(EVIDENCE, `${label.replaceAll(' ', '-')}-${theme}-${style}-${width}.jpg`),
            await page.screenshot({ type: 'jpeg', quality: 80 }));
        }
      }
    }
  }
}

test('six appearances and four widths: My clearance, the document viewer, consent, reviews and monitoring stay readable', async () => {
  const student = studentServer(clearanceRecord({ count: 7 }));
  await scene(student.handle, async (page) => {
    await page.getByRole('table', { name: 'Clearance requirements' }).waitFor();
    await sweep(page, 'my clearance');
  }, '/dashboard?view=my-clearance');
  const cleared = studentServer(clearanceRecord({ count: 9, cleared: true }));
  await scene(cleared.handle, async (page) => {
    await page.getByRole('button', { name: 'View, download or print' }).click();
    await page.locator('dialog.clearance-viewer .cl-copy').first().waitFor();
    await sweep(page, 'clearance viewer', async (where) => {
      assert.ok(await page.evaluate(() => {
        const dialog = document.querySelector('dialog.clearance-viewer');
        const sheet = getComputedStyle(dialog.querySelector('.ctug-clearance'));
        return sheet.backgroundColor === 'rgb(255, 255, 255)' && sheet.color === 'rgb(0, 0, 0)'
          && dialog.getBoundingClientRect().right <= innerWidth + 0.5 && dialog.scrollWidth <= dialog.clientWidth + 1
          && dialog.querySelectorAll('.ctug-clearance .cl-copy').length === 2;
      }), `${where}: the paper keeps its colours and fits the dialog`);
    });
  }, '/dashboard?view=my-clearance');
  const reversed = reversedRecord();
  await scene(studentServer(reversed.record, { earlier: reversed.earlier }).handle, async (page) => {
    await page.getByRole('button', { name: 'View completion 1 record' }).click();
    await page.locator('dialog.clearance-viewer .clearance-invalid-mark').first().waitFor();
    await sweep(page, 'invalid completion', async (where) => {
      assert.ok(await page.evaluate(() => {
        const dialog = document.querySelector('dialog.clearance-viewer');
        const mark = getComputedStyle(dialog.querySelector('.clearance-invalid-mark'));
        return mark.color === 'rgb(204, 0, 0)' && mark.backgroundColor === 'rgb(255, 255, 255)'
          && dialog.getBoundingClientRect().right <= innerWidth + 0.5 && dialog.scrollWidth <= dialog.clientWidth + 1;
      }), `${where}: the NOT VALID mark keeps its colours and the dialog fits`);
    });
  }, '/dashboard?view=my-clearance');
  await scene(studentServer(clearanceRecord()).handle, async (page) => {
    await page.getByRole('article', { name: 'Student clearance signature' }).waitFor();
    await sweep(page, 'consent');
  }, '/dashboard?view=my-signature');
  await scene(reviewServer().handle, async (page) => {
    await page.getByRole('table', { name: 'Clearance requests' }).waitFor();
    await sweep(page, 'reviews');
  }, '/dashboard?view=clearance-reviews');
  await scene(monitoringServer().handle, async (page) => {
    await page.getByRole('table', { name: 'Clearances' }).waitFor();
    await sweep(page, 'monitoring');
  }, '/dashboard?view=clearance-monitoring');
});
