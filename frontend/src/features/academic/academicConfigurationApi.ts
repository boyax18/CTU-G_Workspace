/** Academic Configuration client: strict response parsing, fixed error copy, single-send POSTs.
 *
 * GETs are never retried automatically; each POST gets a fresh CSRF token, is sent once, and an
 * ambiguous failure is `outcome_unknown` so the page reloads instead of resubmitting.
 */
import { ApiError, initializeCSRF, timeoutSignal } from '../../api/client.ts';
import { notifyAuthenticationRequired } from '../../utils/sessionSignals.ts';
import { ACADEMIC_CONFIGURATION_ENABLED, ACADEMIC_CONFIGURATION_ROUTE_ROOT } from './academicConfigurationConfig.ts';
import { MIS_CODE_RULE, isRecordedMisCode } from './misCode.ts';

export type DefinitionStatus = 'Active' | 'Inactive' | 'Retired';
export type CurriculumStatus = 'Draft' | 'Published' | 'Superseded';
export type Term = 'first' | 'second';
export type AssignmentStatus = 'assigned' | 'unassigned' | 'ineligible';

export interface Course { course_id: number; code: string; name: string; status: DefinitionStatus; version: number;
  in_use: boolean; can_delete: boolean; references: { curricula: number; sections: number; offerings: number } }
export interface SubjectRef { subject_id: number; code: string; title: string; lecture_units: string | null;
  lab_units: string | null; status: DefinitionStatus }
export interface Subject extends SubjectRef { mis_code: string | null; version: number; in_use: boolean; can_delete: boolean;
  references: { curriculum_entries: number; offerings: number } }
export interface SectionRef { section_id: number; name: string; short_name: string; year_level: number;
  section_letter: string; course_id: number; course_code: string }
export interface Section extends SectionRef { course: { course_id: number; code: string; name: string };
  adviser: Instructor | null; legacy_name: string | null; status: DefinitionStatus; version: number;
  in_use: boolean; can_delete: boolean;
  references: { offerings: number; onboardings: number; participations: number } }
export interface CurriculumEntry { curriculum_subject_id: number; year_level: number; term: Term; subject: SubjectRef }
export interface Curriculum { curriculum_id: number; course: { course_id: number; code: string; name: string };
  year_level: number | null; label: string; effective_start_year: number | null; status: CurriculumStatus; version: number;
  legacy_course_wide: boolean; plans: { year_level: number; first_count: number; second_count: number }[];
  first_count: number; second_count: number; entry_count: number; offering_count: number;
  applicable_sections: { section_id: number; name: string; status: DefinitionStatus }[];
  can_edit: boolean; can_delete: boolean; can_retire: boolean; can_publish: boolean; entries?: CurriculumEntry[] }
export interface SemesterRef { semester_id: number; term: Term; label: string; status: string; school_year_id: number;
  school_year_label: string }
export interface Instructor { account_id: number; ctug_id: string; full_name: string | null;
  workload?: { offering_count: number; subject_count: number } }
export interface Assignment { assignment_id: number; status: 'Active' | 'Ended'; instructor: Instructor; eligible: boolean;
  assigned_at: string | null; ended_at: string | null; end_reason: string | null }
export interface Offering { offering_id: number; mis_code: string | null; semester: SemesterRef; section: SectionRef;
  subject: SubjectRef; curriculum: { curriculum_id: number; label: string }; assignment: Assignment | null;
  assignment_status: AssignmentStatus; ready_for_confirmation: boolean; can_edit: boolean; can_remove: boolean;
  /** Pending clearance requirements bound to this offering (a count only). */
  unresolved_requirements: number }
export interface Candidate { curriculum_subject_id: number; curriculum: { curriculum_id: number; label: string }; subject: SubjectRef }
export interface ExistingOffering { offering_id: number; mis_code: string | null; assignment_status: AssignmentStatus;
  ready_for_confirmation: boolean; can_edit: boolean }
export interface PreviewRow { curriculum_subject_id: number; subject: SubjectRef; status: 'existing' | 'missing';
  existing_offering: ExistingOffering | null }
export interface GenerationPreview { semester: SemesterRef; section: SectionRef; curriculum: { curriculum_id: number; label: string };
  rows: PreviewRow[]; prescribed_count: number; pending_count: number; unavailable_subjects: string[];
  existing_without_mis_code: number; existing_without_instructor: number; complete: boolean; blockers: string[];
  can_generate: boolean }
export type ReadinessStatus = 'ready' | 'incomplete' | 'not_configured';
export interface ReadinessRow { section: SectionRef; status: ReadinessStatus; curriculum: { curriculum_id: number; label: string } | null;
  required_subjects: number | null; valid_offerings: number; assigned_offerings: number;
  reasons: { reason: string; subjects: string[] }[] }
export interface AcademicReadiness { semester: SemesterRef;
  activation: { available: boolean; missing: string[]; status: string };
  fee: { key: string; status: string; reason: string } | null;
  counts: { ready: number; incomplete: number; not_configured: number; total: number };
  sections: ReadinessRow[]; page: number; page_size: number; has_next: boolean;
  participation_recorded: boolean; warnings: string[] }
export interface Workload { account_id: number; ctug_id: string; full_name: string | null; eligible: boolean;
  offering_count: number; subject_count: number }
export interface Features { curriculum_writes: boolean; offering_writes: boolean; teaching_assignments: boolean }
export interface Page<T> { results: T[]; page: number; has_next: boolean; total: number }

// ---- Errors --------------------------------------------------------------------------------

export interface ConfigErrorDetail { status: number; code: string; reason: string; fields: Record<string, string>;
  details?: string[] }

export class ConfigApiError extends ApiError {
  detail: ConfigErrorDetail;

  constructor(message: string, detail: ConfigErrorDetail, outcomeUnknown = false) {
    super(message, detail.status, detail.code, {}, { outcomeUnknown });
    this.name = 'ConfigApiError';
    this.detail = detail;
  }
}

export const REASON_TEXT: Record<string, string> = {
  code_exists: 'This code is already used.',
  label_exists: 'This course and year level already have a curriculum with that version label.',
  section_exists: 'This class section already exists for the course and year level.',
  entry_exists: 'This subject is already in the curriculum.',
  offering_exists: 'This subject is already offered to the section this semester.',
  stale_version: 'This record was changed by someone else. Reload and try again.',
  in_use: 'This change is unavailable while the record is in use.',
  invalid_transition: 'This status change is not allowed.',
  not_available: 'An inactive or retired definition cannot be used here.',
  not_draft: 'Only an unpublished curriculum can be published.',
  not_published: 'Only a published curriculum can be used for this.',
  curriculum_empty: 'Add at least one subject first.',
  period_closed: 'Closed and Archived semesters cannot be changed.',
  period_not_draft: 'Offerings can be cancelled only while the semester is Draft or Active.',
  reference_mismatch: "The curriculum subject does not match the section's course, year level or the semester.",
  offering_in_use: 'This offering already has assignment or student history, so it cannot be changed this way.',
  assignment_changed: 'The instructor assignment changed. Reload and try again.',
  no_change: 'Nothing changed.',
  instructor_ineligible: 'This account is not an eligible Instructor.',
  constraint_conflict: 'The change conflicts with existing records. Reload and try again.',
  mis_code_exists: 'This MIS code is already used by another offering this semester.',
  version_mixing: 'This section already has offerings from a different curriculum version this semester.',
  not_applicable: "This curriculum does not apply to the section's course and year level.",
  already_assigned: 'An offering already has an instructor. Use Reassign for that offering.',
  cross_semester: 'Every offering must belong to the selected semester.',
  legacy_curriculum: 'This earlier course-wide curriculum cannot be edited. Create a replacement version.',
  incomplete_batch: 'Every missing prescribed subject must be generated together. Reload the preview and enter a MIS code for each.',
  unresolved_requirements: "Students' clearance requirements for this offering are still pending with the current instructor, so the assignment cannot change yet.",
};
const REASONS = Object.keys(REASON_TEXT);
const FIELD_NAMES = ['code', 'name', 'title', 'lecture_units', 'lab_units', 'label', 'year_level', 'section_letter', 'term',
  'status', 'expected_version', 'expected_mis_code', 'confirmed', 'reason_code', 'q', 'page', 'assignment', 'mis_code', 'rows',
  'first_term_subject_ids', 'second_term_subject_ids', 'offering_ids', 'course_id', 'subject_id', 'section_id', 'semester_id',
  'curriculum_id', 'curriculum_subject_id', 'offering_id', 'instructor_account_id', 'expected_assignment_id', 'adviser_account_id'];
const ROW_FIELD = /^rows\.(\d{1,2})\.mis_code$/;
const SAFE_FIELD_TEXT = new Set(['Use 1 to 20 letters, digits, spaces, dots, hyphens or slashes.',
  'Enter a name of up to 150 characters.', 'Enter a title or description of up to 200 characters.',
  'Enter lecture units as a number from 0 to 30, or leave it empty.',
  'Enter laboratory units as a number from 0 to 30, or leave it empty.',
  'Enter a version label of up to 40 characters.', 'Choose a year level from 1 to 6.', 'Choose section A, B, C or D.',
  'Choose the First or Second semester.', 'Choose a valid status.', 'Reload and try again.',
  'Confirm the change to continue.', 'Choose a reason.', 'Use up to 50 plain characters.', 'Invalid page.',
  'Choose assigned or unassigned.', 'Enter the official MIS code: 1 to 20 letters, digits or hyphens.',
  'Use 1 to 20 ASCII letters, digits or internal hyphens for the official MIS code.', 'Choose an eligible Instructor.',
  'Review the generated offerings and try again.', 'Choose up to 30 different subjects.', 'Choose 1 to 30 different offerings.',
  'Choose a valid item.', 'Enter a name.', 'Enter a title or description.', 'Enter a version label.',
  'Enter the official MIS code.', 'Choose at least one First semester subject.',
  'Choose at least one Second semester subject.', 'Use at most one decimal place, for example 1.5.',
  'Enter a value from 0 to 30.',
  'Choose lecture units or laboratory units, not both.', 'Each item can be chosen only once.',
  'Each offering needs a different MIS code.']);
const CODES: Record<number, string> = { 400: 'invalid_request', 401: 'authentication_required', 403: 'access_denied',
  404: 'not_found', 405: 'method_not_allowed', 409: 'configuration_conflict', 429: 'rate_limited',
  503: 'academic_configuration_unavailable' };
const DETAIL = /^[A-Za-z0-9 .\-/_]{1,40}$/;
const isRecord = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);

/** Never renders server text: codes, reasons, record codes and field messages are allowlisted. */
export function parseConfigError(status: number, body: unknown): ConfigErrorDetail {
  const error = isRecord(body) && isRecord(body.error) ? body.error : {};
  let code = CODES[status] ?? 'request_failed';
  if (status === 403 && error.code === 'csrf_failed') code = 'csrf_failed';
  if (status === 503 && error.code === 'feature_disabled') code = 'feature_disabled';
  let reason = '';
  if (status === 409 && typeof error.reason === 'string' && REASONS.includes(error.reason)) reason = error.reason;
  if (status === 403 && error.reason === 'admin_context_required') reason = 'admin_context_required';
  const details = status === 409 && Array.isArray(error.details)
    ? error.details.filter((d): d is string => typeof d === 'string' && DETAIL.test(d)).slice(0, 30) : [];
  const fields: Record<string, string> = {};
  if (status === 400 && isRecord(error.fields)) {
    for (const [name, values] of Object.entries(error.fields)) {
      if (!FIELD_NAMES.includes(name) && !ROW_FIELD.test(name)) continue;
      if (Array.isArray(values) && values.length) {
        fields[name] = typeof values[0] === 'string' && SAFE_FIELD_TEXT.has(values[0]) ? values[0] : 'Check this value.';
      }
    }
  }
  return { status, code, reason, fields, details };
}

/** AC-R05: [offering label, pending count] -> an actionable refusal (no Student data is ever shown). */
function unresolvedText(details: string[]): string {
  const [label, count] = details;
  const n = /^\d{1,5}$/.test(count ?? '') ? Number(count) : null;
  const what = n === null ? 'Pending clearance requirements' : `${n} pending clearance requirement${n === 1 ? '' : 's'}`;
  return `${what}${label ? ` for ${label}` : ''} still belong to the current instructor. Nothing was changed: the assignment can `
    + 'change only after they are signed, because the Workspace cannot yet transfer a clearance requirement to another instructor.';
}

/** Fixed copy for any refusal. */
export function configErrorText(error: unknown): string {
  const detail = error instanceof ConfigApiError ? error.detail : null;
  if (!detail) return 'The request could not be completed. Reload and try again.';
  switch (detail.code) {
    case 'outcome_unknown': return 'We could not confirm the change. Reload to see the current state before trying again.';
    case 'authentication_required': return 'Your session has ended. Sign in again to continue.';
    case 'access_denied': return detail.reason === 'admin_context_required'
      ? 'Switch to your School Admin role, then try again.' : 'You do not have permission for this academic configuration.';
    case 'csrf_failed': return 'Security check failed. Refresh the page and try again.';
    case 'feature_disabled': return 'This change is not enabled on the server.';
    case 'academic_configuration_unavailable': return 'Academic configuration is not available right now.';
    case 'rate_limited': return 'Too many requests. Wait a minute, then try again.';
    case 'not_found': return 'This record is no longer available. Reload the list.';
    case 'configuration_conflict': {
      if (detail.reason === 'unresolved_requirements') return unresolvedText(detail.details ?? []);
      const text = REASON_TEXT[detail.reason] ?? 'The change conflicts with existing records.';
      return detail.details?.length ? `${text} (${detail.details.join(', ')})` : text;
    }
    case 'invalid_request': return 'Check the highlighted details.';
    default: return 'The request could not be completed. Reload and try again.';
  }
}

// ---- Transport -----------------------------------------------------------------------------

const off = () => new ConfigApiError('Academic configuration is not available.',
  { status: 503, code: 'academic_configuration_unavailable', reason: '', fields: {} });
const unknown = () => new ConfigApiError('We could not confirm the change.',
  { status: 0, code: 'outcome_unknown', reason: '', fields: {} }, true);

async function read(response: Response, mutation: boolean): Promise<unknown> {
  let body: unknown;
  try { body = await response.json(); } catch {
    if (mutation && (response.ok || response.status >= 500)) throw unknown();
    throw new ConfigApiError('Unexpected response.', { status: response.status, code: 'invalid_response', reason: '', fields: {} });
  }
  if (!response.ok) {
    const detail = parseConfigError(response.status, body);
    if (response.status === 401) notifyAuthenticationRequired();
    if (mutation && response.status >= 500 && detail.code !== 'feature_disabled'
      && detail.code !== 'academic_configuration_unavailable') throw unknown();
    throw new ConfigApiError('The request could not be completed.', detail);
  }
  return body;
}

function path(suffix: string, query?: Record<string, string | number | undefined>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) if (value !== undefined && value !== '') params.set(key, String(value));
  const text = params.toString();
  return `${ACADEMIC_CONFIGURATION_ROUTE_ROOT}${suffix}${text ? `?${text}` : ''}`;
}

export async function configGet(suffix: string, query?: Record<string, string | number | undefined>,
  enabled = ACADEMIC_CONFIGURATION_ENABLED): Promise<unknown> {
  if (!enabled) throw off(); // MUST stay first: no request while switched off
  let response: Response;
  try {
    response = await fetch(path(suffix, query), { method: 'GET', credentials: 'same-origin', cache: 'no-store',
      headers: { Accept: 'application/json' }, signal: timeoutSignal() });
  } catch {
    throw new ConfigApiError('Unable to connect.', { status: 0, code: 'network_error', reason: '', fields: {} });
  }
  return read(response, false);
}

export async function configPost(suffix: string, body: unknown, enabled = ACADEMIC_CONFIGURATION_ENABLED): Promise<unknown> {
  if (!enabled) throw off();
  const csrfToken = await initializeCSRF();
  let response: Response;
  try {
    response = await fetch(path(suffix), { method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
      body: JSON.stringify(body), signal: timeoutSignal() });
  } catch {
    throw unknown();
  }
  return read(response, true);
}

// ---- Strict parsing ------------------------------------------------------------------------

const invalid = () => new ConfigApiError('Unexpected response.', { status: 0, code: 'invalid_response', reason: '', fields: {} });
const id = (v: unknown): number => { if (typeof v !== 'number' || !Number.isInteger(v) || v < 1) throw invalid(); return v; };
const count = (v: unknown): number => { if (typeof v !== 'number' || !Number.isInteger(v) || v < 0) throw invalid(); return v; };
const level = (v: unknown): number => { const n = id(v); if (n > 6) throw invalid(); return n; };
const text = (v: unknown, max = 200): string => { if (typeof v !== 'string' || !v || v.length > max) throw invalid(); return v; };
const optText = (v: unknown, max = 200): string | null => (v === null || v === undefined ? null : text(v, max));
const bool = (v: unknown): boolean => { if (typeof v !== 'boolean') throw invalid(); return v; };
const oneOf = <T extends string>(v: unknown, values: readonly T[]): T => {
  if (typeof v !== 'string' || !values.includes(v as T)) throw invalid();
  return v as T;
};
const rec = (v: unknown): Record<string, unknown> => { if (!isRecord(v)) throw invalid(); return v; };
const list = <T>(v: unknown, item: (x: unknown) => T, max = 200): T[] => {
  if (!Array.isArray(v) || v.length > max) throw invalid();
  return v.map(item);
};
const units = (v: unknown): string | null => {
  if (v === null) return null;
  if (typeof v !== 'string' || !/^\d{1,2}\.\d$/.test(v)) throw invalid();
  return v;
};
const misCode = (v: unknown, ready: unknown): string | null => {
  if (v === null) return null;
  if (!isRecordedMisCode(v) || (ready === true && !MIS_CODE_RULE.test(v))) throw invalid();
  return v;
};
const STATUSES = ['Active', 'Inactive', 'Retired'] as const;
const TERMS = ['first', 'second'] as const;

export function parseCourse(value: unknown): Course {
  const v = rec(value); const r = rec(v.references);
  return { course_id: id(v.course_id), code: text(v.code, 20), name: text(v.name, 150), status: oneOf(v.status, STATUSES),
    version: id(v.version), in_use: bool(v.in_use), can_delete: bool(v.can_delete),
    references: { curricula: count(r.curricula), sections: count(r.sections), offerings: count(r.offerings) } };
}

export function parseSubjectRef(value: unknown): SubjectRef {
  const v = rec(value);
  const ref = { subject_id: id(v.subject_id), code: text(v.code, 20), title: text(v.title, 200),
    lecture_units: units(v.lecture_units), lab_units: units(v.lab_units), status: oneOf(v.status, STATUSES) };
  if (ref.lecture_units !== null && ref.lab_units !== null) throw invalid(); // never both
  return ref;
}

export function parseSubject(value: unknown): Subject {
  const v = rec(value); const r = rec(v.references);
  if ('classification' in v) throw invalid(); // retired
  return { ...parseSubjectRef(v), mis_code: misCode(v.mis_code, true), version: id(v.version),
    in_use: bool(v.in_use), can_delete: bool(v.can_delete),
    references: { curriculum_entries: count(r.curriculum_entries), offerings: count(r.offerings) } };
}

export function parseSectionRef(value: unknown): SectionRef {
  const v = rec(value);
  return { section_id: id(v.section_id), name: text(v.name, 40), short_name: text(v.short_name, 2), year_level: level(v.year_level),
    section_letter: oneOf(v.section_letter, ['A', 'B', 'C', 'D'] as const), course_id: id(v.course_id),
    course_code: text(v.course_code, 20) };
}

export function parseSection(value: unknown): Section {
  const v = rec(value); const c = rec(v.course); const r = rec(v.references);
  return { ...parseSectionRef(v), course: { course_id: id(c.course_id), code: text(c.code, 20), name: text(c.name, 150) },
    adviser: v.adviser === null ? null : parseInstructor(v.adviser),
    legacy_name: optText(v.legacy_name, 20), status: oneOf(v.status, STATUSES), version: id(v.version), in_use: bool(v.in_use),
    can_delete: bool(v.can_delete),
    references: { offerings: count(r.offerings), onboardings: count(r.onboardings), participations: count(r.participations) } };
}

function parseEntry(value: unknown): CurriculumEntry {
  const v = rec(value);
  return { curriculum_subject_id: id(v.curriculum_subject_id), year_level: level(v.year_level), term: oneOf(v.term, TERMS),
    subject: parseSubjectRef(v.subject) };
}

export function parseCurriculum(value: unknown): Curriculum {
  const v = rec(value); const c = rec(v.course);
  const result: Curriculum = { curriculum_id: id(v.curriculum_id),
    course: { course_id: id(c.course_id), code: text(c.code, 20), name: text(c.name, 150) },
    year_level: v.year_level === null ? null : level(v.year_level), label: text(v.label, 40),
    effective_start_year: v.effective_start_year === null ? null : id(v.effective_start_year),
    status: oneOf(v.status, ['Draft', 'Published', 'Superseded'] as const), version: id(v.version),
    legacy_course_wide: bool(v.legacy_course_wide),
    plans: list(v.plans, (p) => { const r = rec(p); return { year_level: level(r.year_level), first_count: count(r.first_count),
      second_count: count(r.second_count) }; }, 6),
    first_count: count(v.first_count), second_count: count(v.second_count), entry_count: count(v.entry_count),
    offering_count: count(v.offering_count),
    applicable_sections: list(v.applicable_sections, (s) => { const r = rec(s); return { section_id: id(r.section_id),
      name: text(r.name, 40), status: oneOf(r.status, STATUSES) }; }, 100),
    can_edit: bool(v.can_edit), can_delete: bool(v.can_delete), can_retire: bool(v.can_retire), can_publish: bool(v.can_publish) };
  if (v.entries !== undefined) result.entries = list(v.entries, parseEntry, 400);
  return result;
}

export function parseSemesterRef(value: unknown): SemesterRef {
  const v = rec(value);
  return { semester_id: id(v.semester_id), term: oneOf(v.term, TERMS), label: text(v.label, 40),
    status: oneOf(v.status, ['Draft', 'Active', 'Deactivated', 'Closed', 'Archived'] as const), school_year_id: id(v.school_year_id),
    school_year_label: text(v.school_year_label, 20) };
}

function parseInstructor(value: unknown): Instructor {
  const v = rec(value);
  const instructor: Instructor = { account_id: id(v.account_id), ctug_id: text(v.ctug_id, 50), full_name: optText(v.full_name, 300) };
  if (v.workload !== undefined) {
    const w = rec(v.workload);
    instructor.workload = { offering_count: count(w.offering_count), subject_count: count(w.subject_count) };
  }
  return instructor;
}

function parseAssignment(value: unknown): Assignment {
  const v = rec(value);
  return { assignment_id: id(v.assignment_id), status: oneOf(v.status, ['Active', 'Ended'] as const),
    instructor: parseInstructor(v.instructor), eligible: bool(v.eligible), assigned_at: optText(v.assigned_at, 40),
    ended_at: optText(v.ended_at, 40), end_reason: optText(v.end_reason, 40) };
}

export function parseOffering(value: unknown): Offering {
  const v = rec(value); const cur = rec(v.curriculum);
  return { offering_id: id(v.offering_id), mis_code: misCode(v.mis_code, v.ready_for_confirmation), semester: parseSemesterRef(v.semester),
    section: parseSectionRef(v.section), subject: parseSubjectRef(v.subject),
    curriculum: { curriculum_id: id(cur.curriculum_id), label: text(cur.label, 40) },
    assignment: v.assignment === null ? null : parseAssignment(v.assignment),
    assignment_status: oneOf(v.assignment_status, ['assigned', 'unassigned', 'ineligible'] as const),
    ready_for_confirmation: bool(v.ready_for_confirmation), can_edit: bool(v.can_edit), can_remove: bool(v.can_remove),
    unresolved_requirements: count(v.unresolved_requirements) };
}

export function parseFeatures(value: unknown): Features {
  const v = isRecord(value) ? value : {};
  // Fail closed: anything but an exact true is "not enabled".
  return { curriculum_writes: v.curriculum_writes === true, offering_writes: v.offering_writes === true,
    teaching_assignments: v.teaching_assignments === true };
}

function parsePage<T>(value: unknown, item: (v: unknown) => T): Page<T> {
  const v = rec(value);
  if (!Array.isArray(v.results) || v.results.length > 50 || typeof v.has_next !== 'boolean') throw invalid();
  return { results: v.results.map(item), page: id(v.page), has_next: v.has_next, total: count(v.total) };
}

const deleted = (key: string, expected: number) => (value: unknown): void => {
  const v = rec(value);
  if (v.deleted !== true || v[key] !== expected) throw invalid();
};

// ---- Operations ----------------------------------------------------------------------------

type ListQuery = { q?: string; status?: string; page?: number };

export const listCourses = async (query: ListQuery = {}) => parsePage(await configGet('courses/', query), parseCourse);
export const createCourse = async (body: { code: string; name: string }) => parseCourse(await configPost('courses/', body));
export const updateCourse = async (courseId: number, body: { code: string; name: string; expected_version: number }) =>
  parseCourse(await configPost(`courses/${courseId}/`, body));
export const setCourseStatus = async (courseId: number, status: DefinitionStatus, expectedVersion: number) =>
  parseCourse(await configPost(`courses/${courseId}/status/`, { status, expected_version: expectedVersion }));
export const deleteCourse = async (courseId: number, expectedVersion: number) =>
  deleted('course_id', courseId)(await configPost(`courses/${courseId}/delete/`, { expected_version: expectedVersion }));

/** Lecture and laboratory units are mutually exclusive; ``null`` means None (never zero). */
export interface SubjectBody { code: string; title: string; lecture_units: string | null; lab_units: string | null; mis_code?: string | null }
export const listSubjects = async (query: ListQuery = {}) => parsePage(await configGet('subjects/', query), parseSubject);
export const createSubject = async (body: SubjectBody) => parseSubject(await configPost('subjects/', body));
export const updateSubject = async (subjectId: number, body: Partial<SubjectBody> & { expected_version: number }) =>
  parseSubject(await configPost(`subjects/${subjectId}/`, body));
export const setSubjectStatus = async (subjectId: number, status: DefinitionStatus, expectedVersion: number) =>
  parseSubject(await configPost(`subjects/${subjectId}/status/`, { status, expected_version: expectedVersion }));
export const deleteSubject = async (subjectId: number, expectedVersion: number) =>
  deleted('subject_id', subjectId)(await configPost(`subjects/${subjectId}/delete/`, { expected_version: expectedVersion }));

export const listSections = async (query: ListQuery & { course_id?: number; year_level?: number } = {}) =>
  parsePage(await configGet('sections/', query), parseSection);
interface SectionBody { year_level: number; section_letter: string; adviser_account_id?: number | null }
export const createSection = async (body: SectionBody & { course_id: number }) =>
  parseSection(await configPost('sections/', body));
export const updateSection = async (sectionId: number, body: SectionBody & { expected_version: number }) =>
  parseSection(await configPost(`sections/${sectionId}/`, body));
export const setSectionStatus = async (sectionId: number, status: DefinitionStatus, expectedVersion: number) =>
  parseSection(await configPost(`sections/${sectionId}/status/`, { status, expected_version: expectedVersion }));
export const deleteSection = async (sectionId: number, expectedVersion: number) =>
  deleted('section_id', sectionId)(await configPost(`sections/${sectionId}/delete/`, { expected_version: expectedVersion }));
export async function searchSectionAdvisers(q: string): Promise<Instructor[]> {
  const value = rec(await configGet('sections/advisers/', { q: q.trim() || undefined }));
  return list(value.results, parseInstructor, 20);
}

export interface PlanBody { label: string; first_term_subject_ids: number[]; second_term_subject_ids: number[] }
export async function listCurricula(query: ListQuery & { course_id?: number; year_level?: number } = {}) {
  const value = await configGet('curricula/', query);
  return { ...parsePage(value, parseCurriculum), features: parseFeatures(rec(value).features) };
}
export async function getCurriculum(curriculumId: number) {
  const value = await configGet(`curricula/${curriculumId}/`);
  return { curriculum: parseCurriculum(value), features: parseFeatures(rec(value).features) };
}
export const createCurriculum = async (body: PlanBody & { section_id: number }) => parseCurriculum(await configPost('curricula/', body));
export const updateCurriculum = async (curriculumId: number, body: PlanBody & { expected_version: number }) =>
  parseCurriculum(await configPost(`curricula/${curriculumId}/`, body));
export const publishCurriculum = async (curriculumId: number, expectedVersion: number) =>
  parseCurriculum(await configPost(`curricula/${curriculumId}/publish/`, { expected_version: expectedVersion, confirmed: true }));
export const retireCurriculum = async (curriculumId: number, expectedVersion: number) =>
  parseCurriculum(await configPost(`curricula/${curriculumId}/retire/`, { expected_version: expectedVersion, confirmed: true }));
export const deleteCurriculum = async (curriculumId: number, expectedVersion: number) =>
  deleted('curriculum_id', curriculumId)(await configPost(`curricula/${curriculumId}/delete/`, { expected_version: expectedVersion }));

export async function listSemesters() {
  const value = rec(await configGet('semesters/'));
  return { results: list(value.results, parseSemesterRef, 40), features: parseFeatures(value.features) };
}
export interface OfferingQuery { semester_id: number; section_id?: number; q?: string; assignment?: 'assigned' | 'unassigned'; page?: number }
export async function listOfferings(query: OfferingQuery) {
  const value = rec(await configGet('offerings/', { ...query }));
  const counts = rec(value.counts);
  return { ...parsePage(value, parseOffering), semester: parseSemesterRef(value.semester),
    counts: { total: count(counts.total), assigned: count(counts.assigned), unassigned: count(counts.unassigned) },
    valid_offering_count: count(value.valid_offering_count), features: parseFeatures(value.features) };
}
export async function applicableCurricula(sectionId: number): Promise<Curriculum[]> {
  const value = rec(await configGet('offerings/curricula/', { section_id: sectionId }));
  return list(value.results, parseCurriculum, 50);
}
export async function generationPreview(semesterId: number, sectionId: number, curriculumId: number): Promise<GenerationPreview> {
  return parseGenerationPreview(await configGet('offerings/preview/', { semester_id: semesterId, section_id: sectionId,
    curriculum_id: curriculumId }));
}
export function parseGenerationPreview(value: unknown): GenerationPreview {
  const v = rec(value);
  const cur = rec(v.curriculum);
  return { semester: parseSemesterRef(v.semester), section: parseSectionRef(v.section),
    curriculum: { curriculum_id: id(cur.curriculum_id), label: text(cur.label, 40) },
    rows: list(v.rows, (r) => {
      const row = rec(r); const ex = row.existing_offering === null ? null : rec(row.existing_offering);
      const status = oneOf(row.status, ['existing', 'missing'] as const);
      if ((status === 'existing') !== (ex !== null)) throw invalid();
      return { curriculum_subject_id: id(row.curriculum_subject_id), subject: parseSubjectRef(row.subject), status,
        existing_offering: ex ? { offering_id: id(ex.offering_id), mis_code: misCode(ex.mis_code, ex.ready_for_confirmation),
          assignment_status: oneOf(ex.assignment_status, ['assigned', 'unassigned', 'ineligible'] as const),
          ready_for_confirmation: bool(ex.ready_for_confirmation), can_edit: bool(ex.can_edit) } : null };
    }, 60),
    prescribed_count: count(v.prescribed_count), pending_count: count(v.pending_count),
    unavailable_subjects: list(v.unavailable_subjects, (c) => text(c, 20), 60),
    existing_without_mis_code: count(v.existing_without_mis_code), existing_without_instructor: count(v.existing_without_instructor),
    complete: bool(v.complete), blockers: list(v.blockers, (b) => text(b, 40), 10), can_generate: bool(v.can_generate) };
}

const READINESS_REASONS = ['no_curriculum', 'ambiguous_curriculum', 'no_offerings', 'version_mixing', 'curriculum_term_empty',
  'missing_offerings', 'subject_unavailable', 'mis_code_missing', 'mis_code_invalid', 'instructor_unassigned', 'instructor_ineligible'] as const;
export async function getReadiness(semesterId: number, page = 1): Promise<AcademicReadiness> {
  const result = parseReadiness(await configGet('readiness/', { semester_id: semesterId, page }));
  if (result.semester.semester_id !== semesterId || result.page !== Math.min(page, Math.max(1, Math.ceil(result.counts.total / result.page_size)))) throw invalid();
  return result;
}
export function parseReadiness(value: unknown): AcademicReadiness {
  const v = rec(value);
  const a = rec(v.activation); const c = rec(v.counts);
  const fee = v.fee === null ? null : rec(v.fee);
  const counts = { ready: count(c.ready), incomplete: count(c.incomplete), not_configured: count(c.not_configured), total: count(c.total) };
  const page = id(v.page); const pageSize = id(v.page_size); const hasNext = bool(v.has_next);
  const remaining = counts.total - (page - 1) * pageSize;
  if (pageSize > 50 || page > Math.max(1, Math.ceil(counts.total / pageSize))
    || counts.ready + counts.incomplete + counts.not_configured !== counts.total || hasNext !== (remaining > pageSize)) throw invalid();
  const sections = list(v.sections, (item): ReadinessRow => {
    const r = rec(item); const cur = r.curriculum === null ? null : rec(r.curriculum);
    return { section: parseSectionRef(r.section), status: oneOf(r.status, ['ready', 'incomplete', 'not_configured'] as const),
      curriculum: cur ? { curriculum_id: id(cur.curriculum_id), label: text(cur.label, 40) } : null,
      required_subjects: r.required_subjects === null ? null : count(r.required_subjects),
      valid_offerings: count(r.valid_offerings), assigned_offerings: count(r.assigned_offerings),
      reasons: list(r.reasons, (x) => { const reason = rec(x);
        return { reason: oneOf(reason.reason, READINESS_REASONS), subjects: list(reason.subjects, (code) => text(code, 20), 20) };
      }, READINESS_REASONS.length) };
  }, pageSize);
  if (sections.length !== Math.min(pageSize, remaining)) throw invalid();
  return { semester: parseSemesterRef(v.semester),
    activation: { available: bool(a.available), missing: list(a.missing, (m) => text(m, 40), 10), status: text(a.status, 20) },
    fee: fee ? { key: text(fee.key, 40), status: oneOf(fee.status, ['ready', 'missing', 'unavailable'] as const),
      reason: typeof fee.reason === 'string' ? fee.reason.slice(0, 40) : '' } : null,
    counts, sections, page, page_size: pageSize, has_next: hasNext,
    participation_recorded: bool(v.participation_recorded),
    warnings: list(v.warnings, (w) => oneOf(w, ['incomplete_sections', 'unconfigured_sections'] as const), 2) };
}
export async function generateOfferings(body: { semester_id: number; section_id: number; curriculum_id: number;
  rows: { curriculum_subject_id: number; mis_code: string }[] }) {
  const v = rec(await configPost('offerings/generate/', body));
  return { created: count(v.created), results: list(v.results, parseOffering, 60) };
}
export async function listCandidates(semesterId: number, sectionId: number): Promise<Candidate[]> {
  const value = rec(await configGet('offerings/candidates/', { semester_id: semesterId, section_id: sectionId }));
  return list(value.results, (item) => {
    const v = rec(item); const c = rec(v.curriculum);
    return { curriculum_subject_id: id(v.curriculum_subject_id), curriculum: { curriculum_id: id(c.curriculum_id), label: text(c.label, 40) },
      subject: parseSubjectRef(v.subject) };
  }, 100);
}
export const createOffering = async (body: { semester_id: number; section_id: number; curriculum_subject_id: number; mis_code: string }) =>
  parseOffering(await configPost('offerings/', body));
export const getOffering = async (offeringId: number) => parseOffering(await configGet(`offerings/${offeringId}/`));
export const updateOffering = async (offeringId: number, misCodeValue: string, expectedMisCode: string | null) =>
  parseOffering(await configPost(`offerings/${offeringId}/`, { mis_code: misCodeValue, expected_mis_code: expectedMisCode }));
export const removeOffering = async (offeringId: number) =>
  deleted('offering_id', offeringId)(await configPost(`offerings/${offeringId}/remove/`, {}));

export async function searchInstructors(q: string, semesterId?: number): Promise<Instructor[]> {
  const value = rec(await configGet('instructors/', { q: q.trim() || undefined, semester_id: semesterId }));
  return list(value.results, parseInstructor, 20);
}
export async function listWorkloads(semesterId: number, query: { q?: string; page?: number } = {}) {
  const value = await configGet('assignments/', { semester_id: semesterId, ...query });
  return parsePage(value, (item): Workload => {
    const v = rec(item);
    return { account_id: id(v.account_id), ctug_id: text(v.ctug_id, 50), full_name: optText(v.full_name, 300), eligible: bool(v.eligible),
      offering_count: count(v.offering_count), subject_count: count(v.subject_count) };
  });
}
export async function instructorOfferings(semesterId: number, instructorAccountId: number) {
  const v = rec(await configGet(`assignments/instructors/${instructorAccountId}/`, { semester_id: semesterId }));
  return { instructor: parseInstructor(v.instructor), results: list(v.results, parseOffering, 200) };
}
export async function assignOfferings(body: { instructor_account_id: number; semester_id: number; offering_ids: number[] }) {
  const v = rec(await configPost('assignments/', body));
  return { assigned: count(v.assigned), results: list(v.results, parseOffering, 60) };
}
export const assignInstructor = async (offeringId: number, instructorAccountId: number, expectedAssignmentId: number | null) =>
  parseOffering(await configPost(`offerings/${offeringId}/instructor/`,
    { instructor_account_id: instructorAccountId, expected_assignment_id: expectedAssignmentId }));
export const endAssignment = async (offeringId: number, expectedAssignmentId: number, reasonCode: string) =>
  parseOffering(await configPost(`offerings/${offeringId}/instructor/end/`,
    { expected_assignment_id: expectedAssignmentId, reason_code: reasonCode }));
export async function assignmentHistory(offeringId: number): Promise<Assignment[]> {
  const value = rec(await configGet(`offerings/${offeringId}/instructor/history/`));
  return list(value.results, parseAssignment, 50);
}

/** "3.0" -> "3"; null -> em dash (missing units are never shown as zero). */
export function formatUnits(value: string | null): string {
  if (value === null) return '—';
  return value.endsWith('.0') ? value.slice(0, -2) : value;
}
