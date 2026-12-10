import { ApiError, getJSON, postJSON } from '../../api/client.ts';
import { parseSemesterRef } from '../academic/academicConfigurationApi.ts';
import type { SemesterRef } from '../academic/academicConfigurationApi.ts';
import { DEPARTMENTAL_APPOINTMENTS_ENABLED } from './appointmentConfig.ts';

export const POSITION_LABELS = {
  default_treasurer: 'Default Organization Treasurer',
  computer_lab: 'Computer Lab In-charge',
  organization_adviser: 'Organization Adviser',
  department_chairperson: 'Department Chairperson',
};
export type Position = keyof typeof POSITION_LABELS;
export interface AccountRef { account_id: number; full_name: string | null; ctug_id: string }
export interface PositionAssignment {
  position: Position; appointment_id: number | null; account: AccountRef | null; eligible: boolean | null;
}
export interface CopyOption {
  position: Position; appointment_id: number | null; account: AccountRef | null;
  state: 'available' | 'ineligible' | 'occupied' | 'unassigned';
}
export interface AppointmentConfiguration {
  semester: SemesterRef; editable: boolean; positions: PositionAssignment[];
  recoverable_positions: Position[];
  previous: { semester: SemesterRef; positions: CopyOption[] } | null;
}
export interface AppointmentHistoryRow {
  appointment_id: number; position: Position; account: AccountRef; appointed_by: AccountRef;
  appointed_at: string; ended_by: AccountRef | null; ended_at: string | null; copied_from: SemesterRef | null;
}
export interface AppointmentHistoryPage { results: AppointmentHistoryRow[]; total: number; page: number; page_size: number }

const ROOT = '/api/v1/clearance/signatory-configuration/';
const invalid = () => new ApiError('Unexpected signatory configuration response.', 0, 'invalid_response');
const id = (value: unknown): value is number => typeof value === 'number' && Number.isInteger(value) && value > 0 && value <= 2_147_483_647;
const timestamp = (value: unknown): value is string => typeof value === 'string' && value.length <= 40 && Number.isFinite(Date.parse(value));

function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
}

function list<T>(value: unknown, parse: (entry: unknown) => T, max: number): T[] {
  if (!Array.isArray(value) || value.length > max) throw invalid();
  return value.map(parse);
}

function parseAccount(value: unknown): AccountRef {
  const row = record(value);
  if (!id(row.account_id) || typeof row.ctug_id !== 'string' || (row.full_name !== null && typeof row.full_name !== 'string')) throw invalid();
  return { account_id: row.account_id, ctug_id: row.ctug_id, full_name: row.full_name };
}

function parsePosition(value: unknown): Position {
  if (typeof value !== 'string' || !Object.hasOwn(POSITION_LABELS, value)) throw invalid();
  return value as Position;
}

function parsePositions<T extends { position: Position }>(value: unknown, parse: (entry: unknown) => T): T[] {
  const count = Object.keys(POSITION_LABELS).length;
  const rows = list(value, parse, count);
  if (new Set(rows.map((row) => row.position)).size !== count) throw invalid();
  return rows;
}

function parseSlot(value: unknown) {
  const row = record(value);
  const position = parsePosition(row.position);
  if (row.appointment_id === null && row.account === null) return { position, appointment_id: null, account: null };
  if (!id(row.appointment_id)) throw invalid();
  return { position, appointment_id: row.appointment_id, account: parseAccount(row.account) };
}

export function parseConfiguration(value: unknown, semesterId: number): AppointmentConfiguration {
  const row = record(value);
  const semester = parseSemesterRef(row.semester);
  if (semester.semester_id !== semesterId || typeof row.editable !== 'boolean') throw invalid();
  const recoverable_positions = row.recoverable_positions === undefined ? [] : list(row.recoverable_positions, parsePosition, 3);
  if (recoverable_positions.length && (semester.status !== 'Closed' || row.editable || recoverable_positions.includes('default_treasurer')
      || new Set(recoverable_positions).size !== recoverable_positions.length)) throw invalid();
  const positions = parsePositions(row.positions, (entry): PositionAssignment => {
    const slot = parseSlot(entry);
    const { eligible } = record(entry);
    if (slot.account ? typeof eligible !== 'boolean' : eligible !== null) throw invalid();
    return { ...slot, eligible: slot.account ? eligible === true : null };
  });
  if (row.previous === null) return { semester, editable: row.editable, positions, recoverable_positions, previous: null };
  const previous = record(row.previous);
  const previousPositions = parsePositions(previous.positions, (entry): CopyOption => {
    const slot = parseSlot(entry);
    const { state } = record(entry);
    if (state !== 'available' && state !== 'ineligible' && state !== 'occupied' && state !== 'unassigned') throw invalid();
    if ((state === 'available' || state === 'ineligible') && !slot.account) throw invalid();
    return { ...slot, state };
  });
  return { semester, editable: row.editable, positions, recoverable_positions,
    previous: { semester: parseSemesterRef(previous.semester), positions: previousPositions } };
}

function parseHistoryRow(value: unknown): AppointmentHistoryRow {
  const row = record(value);
  const endedAt = row.ended_at;
  if (!id(row.appointment_id) || !timestamp(row.appointed_at) || (endedAt !== null && !timestamp(endedAt))
      || (endedAt === null) !== (row.ended_by === null)) throw invalid();
  return { appointment_id: row.appointment_id, position: parsePosition(row.position), account: parseAccount(row.account),
    appointed_by: parseAccount(row.appointed_by), appointed_at: row.appointed_at, ended_at: endedAt,
    ended_by: row.ended_by === null ? null : parseAccount(row.ended_by),
    copied_from: row.copied_from === null ? null : parseSemesterRef(row.copied_from) };
}

function checkGate() {
  if (!DEPARTMENTAL_APPOINTMENTS_ENABLED) throw new ApiError('Signatory configuration is unavailable.', 503, 'feature_disabled');
}

function rootFor(semesterId: number) {
  checkGate();
  if (!id(semesterId)) throw invalid();
  return `${ROOT}${semesterId}/`;
}

export async function listAppointmentPeriods() {
  checkGate();
  return { results: list(record(await getJSON(ROOT)).results, parseSemesterRef, 202) };
}

export async function getAppointmentConfiguration(semesterId: number) {
  return parseConfiguration(await getJSON(rootFor(semesterId)), semesterId);
}

export async function searchAppointmentAccounts(semesterId: number, position: Position, q: string) {
  const query = new URLSearchParams({ position: parsePosition(position), q });
  return list(record(await getJSON(`${rootFor(semesterId)}candidates/?${query}`)).results, parseAccount, 20);
}

export async function getAppointmentHistory(semesterId: number, page: number): Promise<AppointmentHistoryPage> {
  if (!id(page) || page > 500) throw invalid();
  const payload = record(await getJSON(`${rootFor(semesterId)}history/?page=${page}`));
  if (payload.page !== page || !id(payload.page_size) || payload.page_size > 100
      || typeof payload.total !== 'number' || !Number.isSafeInteger(payload.total) || payload.total < 0) throw invalid();
  return { results: list(payload.results, parseHistoryRow, payload.page_size), total: payload.total, page, page_size: payload.page_size };
}

async function saveConfiguration(semesterId: number, action: 'assign' | 'copy' | 'recover-pending', body: object) {
  const payload = await postJSON(`${rootFor(semesterId)}${action}/`, body);
  try { return parseConfiguration(payload, semesterId); } catch {
    throw new ApiError('The change could not be confirmed.', 0, 'outcome_unknown', {}, { outcomeUnknown: true });
  }
}

export function assignAppointment(semesterId: number, position: Position, accountId: number, expectedId: number | null, recovery = false) {
  return saveConfiguration(semesterId, recovery ? 'recover-pending' : 'assign',
    { position, account_id: accountId, expected_appointment_id: expectedId });
}

export function copyAppointments(semesterId: number, previousId: number, expectedIds: number[]) {
  return saveConfiguration(semesterId, 'copy', { source_semester_id: previousId, expected_appointment_ids: expectedIds });
}

const REFUSALS: Record<string, string> = {
  account_ineligible: 'Choose an account currently eligible for this position.',
  state_changed: 'The configuration changed. Close this dialog and reload before trying again.',
  copy_changed: 'The copy options changed. Close this dialog and reload to review them again.',
  nothing_to_copy: 'There are no eligible appointments to copy into vacant positions.',
  period_closed: 'Closed and Archived semesters show appointment history only.',
  no_change: 'This account already holds the position.',
  no_pending_requirements: 'There are no pending requirements this account can take over for the position.',
};

export function appointmentErrorText(error: unknown) {
  if (error instanceof ApiError) {
    if (error.outcomeUnknown) return 'The change could not be confirmed. Close this dialog and reload before trying again.';
    if (error.status === 409 && Object.hasOwn(REFUSALS, error.reasonCode)) return REFUSALS[error.reasonCode];
    if (error.status === 401) return 'Your session ended. Sign in again to continue.';
    if (error.status === 403) return 'You cannot manage signatories in this session. Refresh the page and check your access.';
    if (error.status === 503) return 'Signatory configuration is unavailable.';
    if (error.status === 429) return 'Too many requests. Wait a minute and try again.';
  }
  return 'The request could not be completed. Check the details and try again.';
}
