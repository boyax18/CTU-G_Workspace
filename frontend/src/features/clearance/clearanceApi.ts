/** WF-06 Phase 3 (CL-03 to CL-08) strictly parsed clearance client.
 *
 * My clearance routes take only the Student's own clearance identifiers (Django re-checks ownership); review routes
 * take request identifiers the server listed for the caller's CURRENT assignment; monitoring is read only and never
 * returns signature images. Writes go through postJSON, which never retries a POST: an ambiguous failure is reported
 * as an uncertain outcome so the page reloads before anything is sent again. Signature images are fetched with the
 * session cookie (same origin, no-store) and are never given a public URL.
 *
 * INT-02: a payment reversal that unsettles the fee can return a completed clearance to Uncleared. ``correction`` says
 * so (with the reversal reference), ``completions`` lists every completion with its validity, and an earlier
 * completion's document is historical evidence only (``validity.valid`` false: never downloadable or printable). */
import { ApiError, getJSON, postJSON, timeoutSignal } from '../../api/client.ts';
import {
  CLEARANCE_AUTOMATIC_SIGNING_ENABLED, CLEARANCE_MONITORING_ENABLED, CLEARANCE_REVIEWS_ENABLED, CLEARANCE_ROOT,
  CLEARANCE_STUDENT_ENABLED,
} from './clearanceConfig.ts';
import { SIGNATURES_ROOT } from '../signatures/signatureConfig.ts';

export type RequirementKind = 'subject_instructor' | 'treasurer_fee' | 'school_admin_final' | 'computer_lab'
  | 'organization_adviser' | 'class_adviser' | 'department_chairperson' | 'student_signature';
export type DisplayState = 'Locked' | 'Available' | 'Pending' | 'Rejected' | 'Signed' | 'Superseded' | 'Legacy';
export type RequestStatus = 'Pending' | 'Approved' | 'Rejected';
export type ReviewQueue = 'subject' | 'departmental' | 'advisory';
export type ReviewStatus = 'pending' | 'signed' | 'rejected';
export type MonitoringStatus = 'cleared' | 'uncleared' | 'pending' | 'rejected' | 'unsettled' | 'correction';
export type SettlementState = 'missing' | 'inconsistent' | 'zero_fee' | 'paid' | 'partial' | 'unpaid';

export interface SemesterRef {
  semester_id: number; label: string; status: string; school_year_id: number; school_year_label: string; term?: string;
}
export interface RequestRecord {
  request_id: number; attempt: number; status: RequestStatus; origin: 'student' | 'automatic';
  submitted_at: string | null; decided_at: string | null; remarks: string | null; decided_by?: string | null;
  /** INT-02: an Approved attempt whose completion a payment reversal invalidated (history only). */
  invalidated_at?: string | null;
}
export interface Correction { required: boolean; since: string | null; reversal_reference: string | null }
export interface CompletionRecord {
  sequence: number; cleared_at: string | null; valid: boolean; invalidated_at: string | null; source: 'completion' | 'upgrade';
}
export interface ReconciliationRecord {
  recorded_at: string | null; previous_status: 'Uncleared' | 'Cleared'; reversal_reference: string;
  treasurer_approval_withdrawn: boolean; final_approval_withdrawn: boolean; completion_invalidated: boolean;
  later_enrollments: number;
}
export interface DocumentValidity { valid: boolean; completion: number | null; invalidated_at: string | null }
export interface SubjectRef { subject_id?: number; code: string; title: string; mis_code: string | null }
export interface SignoffEvidence {
  signer: string | null; role: string | null; method: 'manual' | 'automatic'; signed_at: string | null;
  purpose: string | null; appointment_id: number | null; rule: string | null; signature_version: number | null;
}
export interface RequirementRow {
  requirement_id: number; kind: RequirementKind; label: string | null; queue: ReviewQueue | null; state: DisplayState;
  reason: string | null; requestable: boolean; subject: SubjectRef | null; signatory: string | null;
  signed_at: string | null; method: 'manual' | 'automatic' | null; requests: RequestRecord[];
  evidence?: SignoffEvidence | null; assigned?: string | null;
}
export interface Settlement {
  valid: boolean; state: SettlementState; obligation_id: number | null; fee: string | null; paid: string | null;
  balance: string | null; valid_payments: number; reversed_payments: number; settled_at: string | null; rule: string | null;
}
export interface ProgressCounts { signed: number; total: number; pending: number; rejected: number; available: number; locked: number }
export interface ClearanceDetail {
  clearance_id: number; status: 'Uncleared' | 'Cleared'; cleared_at: string | null; created_at: string | null;
  semester: SemesterRef; student: { name: string; ctug_id: string; course_year_section: string };
  settlement: Settlement; progress: ProgressCounts; requirements: RequirementRow[]; outstanding: RequirementRow[];
  history: RequirementRow[]; request: { allowed: boolean; requirement_ids: number[] };
  automatic: {
    student: { signed: boolean; consent: boolean; signature: boolean };
    treasurer: { signed: boolean; reason: string | null; rule: string | null };
  };
  document: { downloadable: boolean };
  correction: Correction; completions: CompletionRecord[];
}
export interface MyClearance {
  periods: { clearance_id: number; status: ClearanceDetail['status']; semester: SemesterRef }[];
  active_semester: SemesterRef | null; active_finalized: boolean; clearance: ClearanceDetail | null;
}
export interface DocumentLine { kind?: RequirementKind; role?: string; name: string | null; signoff_id: number | null }
export interface ClearanceDocumentData {
  clearance_id: number; status: ClearanceDetail['status']; cleared_at: string | null; downloadable: boolean;
  title: string; campus: string; term: string; academic_year: string;
  student: { name: string; course_year_section: string; id_number: string };
  subjects: (DocumentLine & { requirement_id: number; code: string; title: string })[];
  minimum_rows: number; left: DocumentLine[]; right: DocumentLine[]; validity: DocumentValidity;
}
export interface ReviewRow extends RequestRecord {
  requirement_id: number; kind: RequirementKind; label: string | null; semester: SemesterRef;
  student: { ctug_id: string; full_name: string | null }; course_year_section: string; subject: SubjectRef | null;
  blocker: string | null; can_decide: boolean;
}
export interface ReviewQueuePage {
  queue: ReviewQueue; status: ReviewStatus; page: number; page_size: number; total: number; decisions_enabled: boolean;
  has_signature: boolean; filters: { value: string | number; label: string }[]; results: ReviewRow[];
}
export interface ReviewDetail {
  request: ReviewRow; history: RequestRecord[]; settlement: { state: SettlementState; valid: boolean };
  clearance: { clearance_id: number; status: ClearanceDetail['status']; progress: ProgressCounts;
    requirements: { kind: RequirementKind; label: string | null; subject: string | null; state: DisplayState }[] | null };
}
export interface DecisionResult { request_id: number; outcome: 'approved' | 'rejected'; cleared: boolean; signoff_id?: number }
export interface BatchResult {
  approved: number; results: { request_id: number; outcome: 'approved' | 'refused'; cleared?: boolean; reason?: string }[];
}
export interface MonitoringOptions {
  school_years: { school_year_id: number; label: string }[]; semesters: SemesterRef[];
  courses: { course_id: number; code: string; name: string }[];
  sections: { section_id: number; course_id: number; name: string }[]; statuses: MonitoringStatus[];
}
export interface MonitoringRow {
  clearance_id: number; status: ClearanceDetail['status']; cleared_at: string | null;
  student: { ctug_id: string; full_name: string | null }; course_year_section: string;
  settlement: { status: string; fee: string | null; paid: string | null }; progress: { signed: number; total: number };
  pending: number; rejected: number; correction_required: boolean;
}
export interface MonitoringPage {
  semester: SemesterRef; page: number; page_size: number; total: number;
  summary: { clearances: number; cleared: number; uncleared: number; correction_required: number }; results: MonitoringRow[];
}
export interface MonitoringDetail {
  clearance_id: number; status: ClearanceDetail['status']; cleared_at: string | null; semester: SemesterRef; archived: boolean;
  student: { ctug_id: string; full_name: string | null }; course_year_section: string; settlement: Settlement;
  progress: ProgressCounts; requirements: RequirementRow[]; final_signoff: SignoffEvidence | null;
  legacy_school_admin_signoffs: number;
  correction: Correction; completions: CompletionRecord[]; reconciliations: ReconciliationRecord[];
}
export type ConsentPurpose = 'clearance_student_signature' | 'clearance_treasurer_signature';
export interface ConsentRecord {
  consent_id: number; purpose: ConsentPurpose; statement_version: string; granted_at: string | null;
  revoked_at: string | null; active: boolean;
}
export interface ConsentPurposeView {
  purpose: ConsentPurpose; label: string; role: string; statement: string; statement_version: string;
  available: boolean; signature_ready: boolean; active: ConsentRecord | null; history: ConsentRecord[];
}

// ---- strict parsing helpers --------------------------------------------------------------------------------------

const KINDS: readonly RequirementKind[] = ['subject_instructor', 'treasurer_fee', 'school_admin_final', 'computer_lab',
  'organization_adviser', 'class_adviser', 'department_chairperson', 'student_signature'];
const STATES: readonly DisplayState[] = ['Locked', 'Available', 'Pending', 'Rejected', 'Signed', 'Superseded', 'Legacy'];
const QUEUES: readonly ReviewQueue[] = ['subject', 'departmental', 'advisory'];
const SETTLEMENT_STATES: readonly SettlementState[] = ['missing', 'inconsistent', 'zero_fee', 'paid', 'partial', 'unpaid'];
const PURPOSES: readonly ConsentPurpose[] = ['clearance_student_signature', 'clearance_treasurer_signature'];
export const MONITORING_STATUSES: readonly MonitoringStatus[] = ['cleared', 'uncleared', 'pending', 'rejected', 'unsettled',
  'correction'];

type Obj = Record<string, unknown>;
const rec = (v: unknown): v is Obj => v !== null && typeof v === 'object' && !Array.isArray(v);
const id = (v: unknown): v is number => typeof v === 'number' && Number.isInteger(v) && v > 0 && v <= 2_147_483_647;
const count = (v: unknown): v is number => typeof v === 'number' && Number.isInteger(v) && v >= 0 && v <= 1_000_000;
const text = (v: unknown, max = 500): v is string => typeof v === 'string' && v.length <= max;
const optText = (v: unknown, max = 500) => v === null || text(v, max);
const stamp = (v: unknown) => v === null || (typeof v === 'string' && v.length <= 40 && !Number.isNaN(Date.parse(v)));
const money = (v: unknown) => v === null || (typeof v === 'string' && /^\d{1,9}\.\d{2}$/.test(v));
const oneOf = <T extends string>(v: unknown, values: readonly T[]): v is T => typeof v === 'string' && values.includes(v as T);
const fail = (): never => { throw new ApiError('Unexpected clearance response.', 0, 'invalid_response'); };
const check = (ok: boolean) => { if (!ok) fail(); };
const list = <T>(v: unknown, parse: (item: unknown) => T, max = 500): T[] => {
  if (!Array.isArray(v) || v.length > max) fail();
  return (v as unknown[]).map(parse);
};
const unknownOutcome = () => new ApiError('The outcome is uncertain. Reload before trying again.', 0, 'outcome_unknown', {},
  { outcomeUnknown: true });

function semester(v: unknown): SemesterRef {
  check(rec(v) && id(v.semester_id) && text(v.label, 80) && text(v.status, 20) && id(v.school_year_id)
    && text(v.school_year_label, 40));
  return v as unknown as SemesterRef;
}

function requestRecord(v: unknown): RequestRecord {
  check(rec(v) && id(v.request_id) && id(v.attempt) && oneOf(v.status, ['Pending', 'Approved', 'Rejected'] as const)
    && oneOf(v.origin, ['student', 'automatic'] as const) && stamp(v.submitted_at) && stamp(v.decided_at)
    && optText(v.remarks) && (!rec(v) || v.decided_by === undefined || optText(v.decided_by, 200))
    && (!rec(v) || v.invalidated_at === undefined || stamp(v.invalidated_at))
    && (!rec(v) || !v.invalidated_at || v.status === 'Approved'));
  return v as unknown as RequestRecord;
}

const NO_CORRECTION: Correction = { required: false, since: null, reversal_reference: null };

/** Absent on a payload from before INT-02: nothing was invalidated. */
function correction(v: unknown): Correction {
  if (v === undefined) return NO_CORRECTION;
  check(rec(v) && typeof v.required === 'boolean' && stamp(v.since) && optText(v.reversal_reference, 24)
    && v.required === (v.reversal_reference !== null));
  return v as unknown as Correction;
}

function completions(v: unknown): CompletionRecord[] {
  if (v === undefined) return [];
  const rows = list(v, (c) => {
    check(rec(c) && id(c.sequence) && stamp(c.cleared_at) && typeof c.valid === 'boolean' && stamp(c.invalidated_at)
      && c.valid === (c.invalidated_at === null) && oneOf(c.source, ['completion', 'upgrade'] as const));
    return c as unknown as CompletionRecord;
  }, 50);
  check(rows.filter((c) => c.valid).length <= 1);
  return rows;
}

function reconciliations(v: unknown): ReconciliationRecord[] {
  if (v === undefined) return [];
  return list(v, (r) => {
    check(rec(r) && stamp(r.recorded_at) && oneOf(r.previous_status, ['Uncleared', 'Cleared'] as const)
      && text(r.reversal_reference, 24) && typeof r.treasurer_approval_withdrawn === 'boolean'
      && typeof r.final_approval_withdrawn === 'boolean' && typeof r.completion_invalidated === 'boolean'
      && count(r.later_enrollments));
    return r as unknown as ReconciliationRecord;
  }, 50);
}

function subject(v: unknown): SubjectRef | null {
  if (v === null) return null;
  check(rec(v) && text(v.code, 40) && text(v.title, 200) && optText(v.mis_code, 40));
  return v as unknown as SubjectRef;
}

function evidence(v: unknown): SignoffEvidence | null {
  if (v === null || v === undefined) return null;
  check(rec(v) && optText(v.signer, 200) && optText(v.role, 80) && oneOf(v.method, ['manual', 'automatic'] as const)
    && stamp(v.signed_at) && optText(v.purpose, 40) && (v.appointment_id === null || id(v.appointment_id))
    && optText(v.rule, 40) && (v.signature_version === null || v.signature_version === undefined || id(v.signature_version)));
  return v as unknown as SignoffEvidence;
}

function requirementRow(v: unknown): RequirementRow {
  check(rec(v) && id(v.requirement_id) && oneOf(v.kind, KINDS) && optText(v.label, 80)
    && (v.queue === null || oneOf(v.queue, QUEUES)) && oneOf(v.state, STATES) && (v.reason === null || text(v.reason, 40))
    && typeof v.requestable === 'boolean' && optText(v.signatory, 200) && stamp(v.signed_at)
    && (v.method === null || oneOf(v.method, ['manual', 'automatic'] as const)));
  const row = v as Obj;
  return { ...(row as unknown as RequirementRow), subject: subject(row.subject), requests: list(row.requests, requestRecord, 50),
    ...(Object.hasOwn(row, 'evidence') ? { evidence: evidence(row.evidence) } : {}) };
}

function settlement(v: unknown): Settlement {
  check(rec(v) && typeof v.valid === 'boolean' && oneOf(v.state, SETTLEMENT_STATES)
    && (v.obligation_id === null || id(v.obligation_id)) && money(v.fee) && money(v.paid) && money(v.balance)
    && count(v.valid_payments) && count(v.reversed_payments) && stamp(v.settled_at) && optText(v.rule, 40));
  return v as unknown as Settlement;
}

function progressCounts(v: unknown): ProgressCounts {
  check(rec(v) && ['signed', 'total', 'pending', 'rejected', 'available', 'locked'].every((k) => count((v as Obj)[k])));
  return v as unknown as ProgressCounts;
}

const STATUS = ['Uncleared', 'Cleared'] as const;

function detail(v: unknown): ClearanceDetail {
  check(rec(v) && id(v.clearance_id) && oneOf(v.status, STATUS) && stamp(v.cleared_at) && rec(v.student)
    && text(v.student.name, 200) && text(v.student.ctug_id, 40) && text(v.student.course_year_section, 120)
    && rec(v.request) && typeof v.request.allowed === 'boolean' && rec(v.automatic) && rec(v.automatic.student)
    && rec(v.automatic.treasurer) && rec(v.document) && typeof v.document.downloadable === 'boolean');
  const row = v as Obj & { request: Obj; automatic: { student: Obj; treasurer: Obj } };
  const ids = list(row.request.requirement_ids, (item) => { check(id(item)); return item as number; }, 100);
  const s = row.automatic.student, t = row.automatic.treasurer;
  check(typeof s.signed === 'boolean' && typeof s.consent === 'boolean' && typeof s.signature === 'boolean'
    && typeof t.signed === 'boolean' && (t.reason === null || text(t.reason, 40)) && optText(t.rule, 40));
  return {
    ...(row as unknown as ClearanceDetail), semester: semester(row.semester), settlement: settlement(row.settlement),
    progress: progressCounts(row.progress), requirements: list(row.requirements, requirementRow, 120),
    outstanding: list(row.outstanding, requirementRow, 120), history: list(row.history, requirementRow, 120),
    request: { allowed: row.request.allowed === true, requirement_ids: ids },
    correction: correction(row.correction), completions: completions(row.completions),
  };
}

function myClearance(v: unknown): MyClearance {
  check(rec(v) && typeof v.active_finalized === 'boolean');
  const row = v as Obj;
  return {
    periods: list(row.periods, (p) => {
      check(rec(p) && id(p.clearance_id) && oneOf(p.status, STATUS));
      return { clearance_id: (p as Obj).clearance_id as number, status: (p as Obj).status as ClearanceDetail['status'],
        semester: semester((p as Obj).semester) };
    }, 60),
    active_semester: row.active_semester === null ? null : semester(row.active_semester),
    active_finalized: row.active_finalized === true,
    clearance: row.clearance === null ? null : detail(row.clearance),
  };
}

function documentLine(v: unknown): DocumentLine {
  check(rec(v) && optText(v.name, 200) && (v.signoff_id === null || id(v.signoff_id))
    && (v.kind === undefined || oneOf(v.kind, KINDS)) && (v.role === undefined || text(v.role, 80)));
  return v as unknown as DocumentLine;
}

/** Absent on a payload from before INT-02: a Cleared clearance's document was its valid one. */
function validity(v: unknown, status: unknown, completion: number | null): DocumentValidity {
  if (v === undefined && completion === null) return { valid: status === 'Cleared', completion: null, invalidated_at: null };
  check(rec(v) && typeof v.valid === 'boolean' && (v.completion === null || id(v.completion)) && stamp(v.invalidated_at)
    && v.completion === completion && (!v.valid || status === 'Cleared') && (!v.valid || v.invalidated_at === null));
  return v as unknown as DocumentValidity;
}

function documentData(v: unknown, clearanceId: number, completion: number | null = null): ClearanceDocumentData {
  check(rec(v));
  const valid = validity((v as Obj).validity, (v as Obj).status, completion);
  check(rec(v) && v.clearance_id === clearanceId && oneOf(v.status, STATUS) && typeof v.downloadable === 'boolean'
    && v.downloadable === valid.valid && text(v.title, 60) && text(v.campus, 80) && text(v.term, 20)
    && text(v.academic_year, 40) && rec(v.student) && text(v.student.name, 200) && text(v.student.course_year_section, 120)
    && text(v.student.id_number, 40) && count(v.minimum_rows) && (v.minimum_rows as number) <= 40);
  const row = v as Obj;
  const subjects = list(row.subjects, (s) => {
    const line = documentLine(s);
    check(rec(s) && id(s.requirement_id) && text(s.code, 40) && text(s.title, 200));
    return line as ClearanceDocumentData['subjects'][number];
  }, 40);
  const left = list(row.left, documentLine, 3), right = list(row.right, documentLine, 3);
  check(left.length === 3 && right.length === 3);
  return { ...(row as unknown as ClearanceDocumentData), subjects, left, right, validity: valid };
}

function reviewRow(v: unknown): ReviewRow {
  const base = requestRecord(v);
  check(rec(v) && id(v.requirement_id) && oneOf(v.kind, KINDS) && rec(v.student) && text(v.student.ctug_id, 40)
    && optText(v.student.full_name, 200) && text(v.course_year_section, 120) && (v.blocker === null || text(v.blocker, 40))
    && typeof v.can_decide === 'boolean');
  const row = v as Obj;
  return { ...(row as unknown as ReviewRow), ...base, semester: semester(row.semester), subject: subject(row.subject) };
}

function queuePage(v: unknown, queue: ReviewQueue): ReviewQueuePage {
  check(rec(v) && v.queue === queue && oneOf(v.status, ['pending', 'signed', 'rejected'] as const) && id(v.page)
    && id(v.page_size) && count(v.total) && typeof v.decisions_enabled === 'boolean' && typeof v.has_signature === 'boolean');
  const row = v as Obj;
  return {
    ...(row as unknown as ReviewQueuePage),
    filters: list(row.filters, (f) => {
      check(rec(f) && (id(f.value) || text(f.value, 40)) && text(f.label, 200));
      return f as ReviewQueuePage['filters'][number];
    }, 300),
    results: list(row.results, reviewRow, 25),
  };
}

function consentRecord(v: unknown): ConsentRecord {
  check(rec(v) && id(v.consent_id) && oneOf(v.purpose, PURPOSES) && text(v.statement_version, 16) && stamp(v.granted_at)
    && stamp(v.revoked_at) && typeof v.active === 'boolean' && v.active === (v.revoked_at === null));
  return v as unknown as ConsentRecord;
}

// ---- gates and requests ------------------------------------------------------------------------------------------

function gate(enabled: boolean): void {
  if (!enabled) throw new ApiError('This clearance feature is not active.', 503, 'clearance_unavailable');
}

const pathId = (value: number) => { if (!id(value)) fail(); return String(value); };

function query(params: Record<string, string | number | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value !== null && value !== undefined && value !== '') search.set(key, String(value));
  const out = search.toString();
  return out ? `?${out}` : '';
}

async function write<T>(path: string, body: unknown, parse: (data: unknown) => T): Promise<T> {
  const data = await postJSON(path, body); // one POST per confirmation; never retried
  try { return parse(data); } catch { throw unknownOutcome(); }
}

async function image(path: string): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(path, { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'image/png' },
      signal: timeoutSignal() });
  } catch {
    throw new ApiError('The signature image could not be loaded.', 0, 'network_error');
  }
  const blob = response.ok ? await response.blob() : null;
  if (!blob || blob.type !== 'image/png' || blob.size < 1 || blob.size > 1_000_000) {
    throw new ApiError('The signature image could not be loaded.', response.status, 'signature_unavailable');
  }
  return blob;
}

// CL-03/05 the Student's own clearance

export async function getMyClearance(clearanceId?: number): Promise<MyClearance> {
  gate(CLEARANCE_STUDENT_ENABLED);
  const data = myClearance(await getJSON(`${CLEARANCE_ROOT}my-clearance/${clearanceId ? query({ clearance_id: pathId(clearanceId) }) : ''}`));
  if (clearanceId && data.clearance?.clearance_id !== clearanceId) fail();
  return data;
}

export async function requestClearance(clearanceId: number, requirementIds?: number[]): Promise<ClearanceDetail> {
  gate(CLEARANCE_STUDENT_ENABLED);
  return write(`${CLEARANCE_ROOT}my-clearance/${pathId(clearanceId)}/request/`,
    requirementIds ? { requirement_ids: requirementIds } : {}, (data) => {
      check(rec(data) && Array.isArray(data.submitted));
      const result = detail((data as Obj).clearance);
      check(result.clearance_id === clearanceId);
      return result;
    });
}

export async function recoverAutomatic(clearanceId: number): Promise<ClearanceDetail> {
  gate(CLEARANCE_STUDENT_ENABLED);
  return write(`${CLEARANCE_ROOT}my-clearance/${pathId(clearanceId)}/recover/`, {}, (data) => {
    check(rec(data) && rec(data.outcome));
    const result = detail((data as Obj).clearance);
    check(result.clearance_id === clearanceId);
    return result;
  });
}

/** The current document, or (``completion``) an earlier completion's document as historical evidence. */
export async function getClearanceDocument(clearanceId: number, completion?: number): Promise<ClearanceDocumentData> {
  gate(CLEARANCE_STUDENT_ENABLED);
  const path = completion === undefined ? 'document/' : `completions/${pathId(completion)}/document/`;
  return documentData(await getJSON(`${CLEARANCE_ROOT}my-clearance/${pathId(clearanceId)}/${path}`), clearanceId,
    completion ?? null);
}

export function getClearanceSignature(clearanceId: number, signoffId: number): Promise<Blob> {
  gate(CLEARANCE_STUDENT_ENABLED);
  return image(`${CLEARANCE_ROOT}my-clearance/${pathId(clearanceId)}/document/signatures/${pathId(signoffId)}/`);
}

// CL-06/07 reviews

export async function getReviewPeriods(): Promise<SemesterRef[]> {
  gate(CLEARANCE_REVIEWS_ENABLED);
  const data = await getJSON(`${CLEARANCE_ROOT}reviews/periods/`);
  check(rec(data));
  return list((data as Obj).results, semester, 60);
}

export async function getReviewQueue(queue: ReviewQueue, params: { semesterId: number | null; status: ReviewStatus;
  q: string; filter: string; page: number }): Promise<ReviewQueuePage> {
  gate(CLEARANCE_REVIEWS_ENABLED);
  if (!oneOf(queue, QUEUES)) fail();
  return queuePage(await getJSON(`${CLEARANCE_ROOT}reviews/${queue}/${query({ semester_id: params.semesterId,
    status: params.status, q: params.q.trim(), filter: params.filter, page: params.page > 1 ? params.page : null })}`), queue);
}

export async function getReviewRequest(requestId: number): Promise<ReviewDetail> {
  gate(CLEARANCE_REVIEWS_ENABLED);
  const data = await getJSON(`${CLEARANCE_ROOT}reviews/requests/${pathId(requestId)}/`);
  check(rec(data) && rec(data.settlement) && typeof data.settlement.valid === 'boolean' && rec(data.clearance)
    && id(data.clearance.clearance_id) && oneOf(data.clearance.status, STATUS));
  const row = data as Obj & { clearance: Obj };
  const request = reviewRow(row.request);
  check(request.request_id === requestId);
  const requirements = row.clearance.requirements === null ? null : list(row.clearance.requirements, (r) => {
    check(rec(r) && oneOf(r.kind, KINDS) && optText(r.label, 80) && optText(r.subject, 40) && oneOf(r.state, STATES));
    return r as NonNullable<ReviewDetail['clearance']['requirements']>[number];
  }, 120);
  return { request, history: list(row.history, requestRecord, 50), settlement: row.settlement as ReviewDetail['settlement'],
    clearance: { clearance_id: row.clearance.clearance_id as number, status: row.clearance.status as ClearanceDetail['status'],
      progress: progressCounts(row.clearance.progress), requirements } };
}

export async function decideRequest(requestId: number, decision: 'approve' | 'reject', remarks: string | null): Promise<DecisionResult> {
  gate(CLEARANCE_REVIEWS_ENABLED);
  const body = decision === 'reject' ? { decision, remarks, confirmed: true } : { decision, confirmed: true };
  return write(`${CLEARANCE_ROOT}reviews/requests/${pathId(requestId)}/decision/`, body, (data) => {
    check(rec(data) && data.request_id === requestId && data.outcome === (decision === 'approve' ? 'approved' : 'rejected')
      && typeof data.cleared === 'boolean');
    return data as unknown as DecisionResult;
  });
}

export async function batchApprove(requestIds: number[]): Promise<BatchResult> {
  gate(CLEARANCE_REVIEWS_ENABLED);
  if (!requestIds.length || requestIds.length > 40 || !requestIds.every(id) || new Set(requestIds).size !== requestIds.length) fail();
  return write(`${CLEARANCE_ROOT}reviews/batch-approve/`, { request_ids: requestIds, confirmed: true }, (data) => {
    check(rec(data) && count(data.approved));
    const results = list((data as Obj).results, (r) => {
      check(rec(r) && id(r.request_id) && requestIds.includes(r.request_id as number)
        && oneOf(r.outcome, ['approved', 'refused'] as const) && (r.reason === undefined || text(r.reason, 40)));
      return r as BatchResult['results'][number];
    }, 40);
    check(results.length === requestIds.length);
    return { approved: (data as Obj).approved as number, results };
  });
}

// CL-08 monitoring

export async function getMonitoringOptions(): Promise<MonitoringOptions> {
  gate(CLEARANCE_MONITORING_ENABLED);
  const data = await getJSON(`${CLEARANCE_ROOT}monitoring/options/`);
  check(rec(data));
  const row = data as Obj;
  return {
    school_years: list(row.school_years, (y) => { check(rec(y) && id(y.school_year_id) && text(y.label, 40)); return y as MonitoringOptions['school_years'][number]; }, 60),
    semesters: list(row.semesters, semester, 120),
    courses: list(row.courses, (c) => { check(rec(c) && id(c.course_id) && text(c.code, 40) && text(c.name, 200)); return c as MonitoringOptions['courses'][number]; }, 300),
    sections: list(row.sections, (s) => { check(rec(s) && id(s.section_id) && id(s.course_id) && text(s.name, 120)); return s as MonitoringOptions['sections'][number]; }, 1000),
    statuses: list(row.statuses, (s) => { check(oneOf(s, MONITORING_STATUSES)); return s as MonitoringStatus; }, 10),
  };
}

export async function getMonitoringList(params: { semesterId: number; schoolYearId: number | null; courseId: number | null;
  sectionId: number | null; status: MonitoringStatus | ''; q: string; page: number }): Promise<MonitoringPage> {
  gate(CLEARANCE_MONITORING_ENABLED);
  const data = await getJSON(`${CLEARANCE_ROOT}monitoring/${query({ semester_id: pathId(params.semesterId),
    school_year_id: params.schoolYearId, course_id: params.courseId, section_id: params.sectionId, status: params.status,
    q: params.q.trim(), page: params.page > 1 ? params.page : null })}`);
  check(rec(data) && id(data.page) && id(data.page_size) && count(data.total) && rec(data.summary)
    && count(data.summary.clearances) && count(data.summary.cleared) && count(data.summary.uncleared)
    && (data.summary.correction_required === undefined || count(data.summary.correction_required)));
  const row = data as Obj & { summary: Obj };
  const summary = { ...(row.summary as unknown as MonitoringPage['summary']),
    correction_required: (row.summary.correction_required as number | undefined) ?? 0 };
  const page = { ...(row as unknown as MonitoringPage), summary, semester: semester(row.semester), results: list(row.results, (r) => {
    check(rec(r) && id(r.clearance_id) && oneOf(r.status, STATUS) && stamp(r.cleared_at) && rec(r.student)
      && text(r.student.ctug_id, 40) && text(r.course_year_section, 120) && rec(r.settlement) && text(r.settlement.status, 20)
      && money(r.settlement.fee) && money(r.settlement.paid) && rec(r.progress) && count(r.progress.signed)
      && count(r.progress.total) && count(r.pending) && count(r.rejected)
      && (r.correction_required === undefined || (typeof r.correction_required === 'boolean'
        && (!r.correction_required || r.status === 'Uncleared'))));
    return { ...(r as unknown as MonitoringRow), correction_required: (r as Obj).correction_required === true };
  }, 50) };
  check(page.semester.semester_id === params.semesterId);
  return page;
}

export async function getMonitoringDetail(clearanceId: number): Promise<MonitoringDetail> {
  gate(CLEARANCE_MONITORING_ENABLED);
  const data = await getJSON(`${CLEARANCE_ROOT}monitoring/${pathId(clearanceId)}/`);
  check(rec(data) && data.clearance_id === clearanceId && oneOf(data.status, STATUS) && typeof data.archived === 'boolean'
    && rec(data.student) && text(data.course_year_section, 120) && count(data.legacy_school_admin_signoffs));
  const row = data as Obj;
  return { ...(row as unknown as MonitoringDetail), semester: semester(row.semester), settlement: settlement(row.settlement),
    progress: progressCounts(row.progress), requirements: list(row.requirements, requirementRow, 120),
    final_signoff: evidence(row.final_signoff), correction: correction(row.correction),
    completions: completions(row.completions), reconciliations: reconciliations(row.reconciliations) };
}

// CL-04 the account's own signing consents (My signature)

export async function getMyConsents(): Promise<ConsentPurposeView[]> {
  gate(CLEARANCE_AUTOMATIC_SIGNING_ENABLED);
  const data = await getJSON(`${SIGNATURES_ROOT}consents/`);
  check(rec(data));
  return list((data as Obj).purposes, (p) => {
    check(rec(p) && oneOf(p.purpose, PURPOSES) && text(p.label, 120) && text(p.role, 40) && text(p.statement, 1000)
      && text(p.statement_version, 16) && typeof p.available === 'boolean' && typeof p.signature_ready === 'boolean');
    const row = p as Obj;
    const active = row.active === null ? null : consentRecord(row.active);
    check(active === null || (active.active && active.purpose === row.purpose));
    return { ...(row as unknown as ConsentPurposeView), active, history: list(row.history, consentRecord, 20) };
  }, 4);
}

export async function grantConsent(purpose: ConsentPurpose, statementVersion: string): Promise<ConsentRecord> {
  gate(CLEARANCE_AUTOMATIC_SIGNING_ENABLED);
  if (!oneOf(purpose, PURPOSES)) fail();
  return write(`${SIGNATURES_ROOT}consents/grant/`, { purpose, statement_version: statementVersion, confirmed: true }, (data) => {
    check(rec(data));
    const consent = consentRecord((data as Obj).consent);
    check(consent.active && consent.purpose === purpose);
    return consent;
  });
}

export async function revokeConsent(purpose: ConsentPurpose, expectedConsentId: number): Promise<ConsentRecord> {
  gate(CLEARANCE_AUTOMATIC_SIGNING_ENABLED);
  if (!oneOf(purpose, PURPOSES)) fail();
  return write(`${SIGNATURES_ROOT}consents/revoke/`, { purpose, expected_consent_id: pathId(expectedConsentId) && expectedConsentId },
    (data) => {
      check(rec(data));
      const consent = consentRecord((data as Obj).consent);
      check(!consent.active && consent.consent_id === expectedConsentId);
      return consent;
    });
}

// ---- copy --------------------------------------------------------------------------------------------------------

const CONFLICTS: Record<string, string> = {
  period_archived: 'Archived semesters are protected. Their clearance records can no longer change.',
  already_cleared: 'This clearance is already complete.',
  settlement_required: 'The organizational fee must be fully and validly settled first.',
  nothing_to_request: 'There is nothing to request right now.',
  not_requestable: 'One or more requirements cannot be requested now. Reload and try again.',
  already_decided: 'This request was already decided. Reload to see the current state.',
  state_changed: 'The clearance changed. Reload and try again.',
  not_signatory: 'You are not the assigned signatory of this requirement.',
  assignment_changed: 'Your assignment for this requirement changed. It can no longer be decided by you.',
  signature_required: 'Save your signature in My signature before approving.',
  prerequisites_incomplete: 'Every other clearance requirement must be signed before the final approval.',
  signatory_unresolved: 'This requirement has no assigned signatory yet.',
  signatory_conflict: 'A Student cannot sign their own clearance requirement.',
  consent_exists: 'This automatic signing consent is already active.',
  no_consent: 'This automatic signing consent is not active.',
  statement_changed: 'The consent statement changed. Reload and read it again.',
};
const DENIED: Record<string, string> = {
  student_context_required: 'Switch to your Student role to view your clearance.',
  role_context_required: 'Switch to the role that holds this clearance responsibility.',
};

/** Fixed copy for every refusal (never a raw server message or code). */
export function clearanceErrorText(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.outcomeUnknown) return 'The change could not be confirmed. Reload before trying again.';
    if (error.status === 409 && Object.hasOwn(CONFLICTS, error.reasonCode)) return CONFLICTS[error.reasonCode];
    if (error.status === 409) return CONFLICTS.state_changed;
    if (error.status === 400) return Object.values(error.fields)[0]?.[0] ?? 'Check the details and try again.';
    if (error.status === 401) return 'Your session ended. Sign in again to continue.';
    if (error.status === 403) return DENIED[error.reasonCode] ?? 'You cannot use this clearance feature in this session.';
    if (error.status === 404) return 'The requested clearance record is unavailable.';
    if (error.status === 503) return 'Clearance is unavailable.';
    if (error.status === 429) return 'Too many requests. Wait a minute and try again.';
  }
  return 'The request could not be completed. Check your connection and try again.';
}

/** Plain-language reasons the server gives for a Locked requirement or a blocked decision. */
export const REASON_TEXT: Record<string, string> = {
  period_archived: 'Archived semester: the record is protected.',
  already_cleared: 'The clearance is complete.',
  settlement_required: 'Waiting for the organizational fee to be fully settled.',
  awaiting_signatures: 'Available once every other requirement is signed.',
  awaiting_automatic_signature: 'Applied automatically once the signer’s consent and signature are in place.',
  signatory_unresolved: 'No signatory is assigned yet.',
  signatory_conflict: 'The assigned signatory cannot sign this record.',
  assignment_changed: 'The assigned signatory changed. Waiting for the current assignment.',
  signatory_ineligible: 'The assigned signatory is not currently eligible.',
  prerequisites_incomplete: 'Every other requirement must be signed first.',
  signature_required: 'Save your signature in My signature first.',
};

export const SETTLEMENT_TEXT: Record<SettlementState, string> = {
  paid: 'Settled', zero_fee: 'Settled · no fee', partial: 'Partially paid', unpaid: 'Unpaid',
  missing: 'No fee obligation', inconsistent: 'Needs review',
};

/** The settlement rule the server applied (apps.finance.settlement): who signs the Treasurer line. */
export const RULE_TEXT: Record<string, string> = {
  processing_treasurer: 'One valid full payment: signed by the Treasurer who recorded it.',
  default_treasurer: 'Several valid payments or an approved ₱0.00 fee: signed by the Default Treasurer.',
};
