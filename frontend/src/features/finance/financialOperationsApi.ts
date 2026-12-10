/** WF-07 FIN-01 to FIN-07 client: strict parsers for /api/v1/finance/operations/ (aggregates, students, obligations,
 * cash payments, receipts, transactions, expenses, other revenue, private evidence files, FIN-06 reversals and the SSG
 * Advisor's redacted transaction summaries) and /api/v1/finance/my-fees/ (FIN-07, the Student's own read-only record). Amounts stay exact decimal strings end to end (never parsed into binary
 * floating point). Django authorizes every request; nothing here is authority. Reversed transactions are always
 * accepted and shown as reversed (history is never hidden), whatever this build's corrections switch says. */
import { ApiError, getJSON, postJSON, timeoutSignal } from '../../api/client.ts';
import { parseSemesterRef } from '../academic/academicConfigurationApi.ts';
import type { SemesterRef } from '../academic/academicConfigurationApi.ts';
import {
  FINANCE_CORRECTIONS_ENABLED, FINANCE_ENROLLED_STUDENTS_ENABLED, FINANCE_EXPENSES_ENABLED, FINANCE_PAYMENTS_ENABLED,
  FINANCE_REVENUE_ENABLED, FINANCE_STUDENT_FEES_ENABLED, FINANCIAL_OVERVIEW_ENABLED,
} from './financialOperationsConfig.ts';

export type Money = string;
export type SettlementStatus = 'Unpaid' | 'Partial' | 'Paid';
export type CollectionStateName = 'archived' | 'not_available' | 'no_start_date' | 'scheduled' | 'open' | 'open_closed_period';
export interface FinancePeriod extends SemesterRef { start_date: string | null; end_date: string | null }
export interface CollectionState {
  state: CollectionStateName; can_collect: boolean; effective_start_date: string | null; semester_start_date: string | null;
  source: 'semester_start' | 'treasurer_adjusted'; adjusted_start_date: string | null; setting_version: number | null;
  editable: boolean; today: string; can_edit: boolean;
}
export type ActivityMetric =
  | { available: true; amount: Money; count: number | null }
  | { available: false; dependency: string };
export interface FinancialOverview {
  semester: FinancePeriod; mode: 'treasurer' | 'monitor'; filters: { date_from: string | null; date_to: string | null };
  collection: CollectionState;
  position: {
    total_obligations: Money; collected: Money; outstanding: Money; obligation_count: number; paid_count: number;
    partial_count: number; unpaid_count: number; zero_fee_count: number; participation_count: number;
    missing_obligation_count: number; collection_progress_percent: string | null;
    payment_recording: { available: boolean; dependency: string | null };
  };
  activity: {
    scope: 'date_filtered' | 'semester_to_date'; fees_assessed: ActivityMetric; organizational_fees_collected: ActivityMetric;
    other_revenue: ActivityMetric; expenses: ActivityMetric; net_cash_inflow: ActivityMetric;
  };
  settlement: { status: SettlementStatus; count: number }[];
  daily: DailyCollections;
}
export interface DailyCollection { date: string; amount: Money; count: number }
export type DailyCollections = { available: true; days: DailyCollection[] } | { available: false; dependency: string };
export interface AccountRef { account_id: number; ctug_id: string; full_name: string | null }
export interface SectionRef { section_id: number; name: string; short_name: string }
export interface ObligationFigures {
  obligation_id: number | null; fee: Money | null; paid: Money | null; balance: Money | null;
  status: SettlementStatus | 'missing_obligation'; zero_fee: boolean;
}
export interface EnrolledStudent extends ObligationFigures {
  participation_id: number; student: AccountRef; course_code: string; year_level: number; section: SectionRef | null;
}
export interface RecordPaymentAction { available: boolean; dependency: string | null; reason: string | null; can_sign: boolean }
export interface FinanceActions { payment_history: boolean; record_payment: RecordPaymentAction }
export interface EnrolledStudentsPage {
  semester: FinancePeriod; total: number; page: number; page_size: number; results: EnrolledStudent[];
  sections: SectionRef[]; collection: CollectionState; actions: FinanceActions;
}
export interface ObligationDetail extends ObligationFigures {
  obligation_id: number; fee: Money; paid: Money; balance: Money; status: SettlementStatus;
  semester: FinancePeriod; student: AccountRef; course_code: string; year_level: number; section: SectionRef | null;
  fee_revision_number: number; currency: 'PHP'; assessed_at: string; settled_at: string | null;
  settled_without_payment: boolean; payment_history: PaymentHistory;
  collection: CollectionState; actions: FinanceActions;
}
export type PaymentHistory = { available: false; dependency: string }
  | { available: true; results: PaymentEntry[]; correction: CorrectionAction | null };
/** FIN-06 display hint for the Reverse action (present only while the server's corrections switch is on). */
export interface CorrectionAction { available: boolean; reason: 'not_authorized' | 'period_archived' | null }
export type Validity = 'valid' | 'reversed';
/** FIN-06: the attributable reversal of one transaction. It records a bookkeeping correction, not a cash refund. */
export interface ReversalRecord {
  reversal_id: number; reference: string; reversed_at: string; reason: string; amount: Money; reversed_by: AccountRef;
  acting_role: { role_id: number; role_name: string } | null;
}
export interface PaymentReversal extends ReversalRecord {
  paid_before: Money; paid_after: Money; replacement: { payment_id: number; reference: string } | null;
}
export interface PaymentEntry {
  payment_id: number; obligation_id: number; reference: string; sequence: number; amount: Money; balance_before: Money; balance_after: Money;
  status_after: 'Partial' | 'Paid'; method: 'Cash'; recorded_at: string; processed_by: AccountRef;
  receipt: { receipt_id: number; receipt_number: string; signed: boolean } | null;
  validity: Validity; reversal: PaymentReversal | null;
  /** A corrected payment names the reversal it replaces. */
  corrects: { reversal_id: number; reversal_reference: string; original_payment_id: number; original_reference: string } | null;
}
export interface TransactionEntry extends PaymentEntry { student: AccountRef }
export interface TransactionsPage {
  semester: FinancePeriod; filters: { date_from: string | null; date_to: string | null }; page: number; page_size: number;
  total: number; valid_count: number; total_amount: Money; results: TransactionEntry[]; correction: CorrectionAction | null;
}
export interface TransactionFilters { q?: string; date_from?: string; date_to?: string; page?: number }
/** The immutable printed snapshot of one receipt (both copies render exactly this). */
export interface ReceiptContent {
  receipt_number: string; date: string; name: string; id_number: string; course_year_section: string;
  school_year_semester: string; amount: Money; amount_in_words: string; status: 'Partial' | 'Paid'; received_by: string;
  signed: boolean;
}
export interface Receipt {
  receipt_id: number; receipt_number: string; payment_reference: string; payment_id: number; obligation_id: number;
  issued_at: string; content: ReceiptContent; signed: boolean;
  /** FIN-06: a reversed payment's receipt keeps its stored content but is not valid for the current settlement. */
  validity: { status: Validity; reversal: { reference: string; reversed_at: string } | null };
}
export interface RecordPaymentInput {
  obligation_id: number; amount: string; receipt_number: string; expected_balance: Money; idempotency_key: string;
  sign_receipt: boolean; corrects_reversal_id?: number;
}
export interface RecordPaymentResult {
  replayed: boolean; payment: PaymentEntry; receipt: Receipt; obligation: ObligationFigures;
  signature: { requested: boolean; applied: boolean };
}
export interface StudentFilters { q?: string; section_id?: number; status?: 'unpaid' | 'partial' | 'paid' | 'missing'; page?: number }

/** FIN-04 expenses and FIN-05 other revenue: append-only entries recorded by a Treasurer. */
export type LedgerKind = 'expense' | 'revenue';
export const EXPENSE_CATEGORIES = [
  { value: 'supplies', label: 'Supplies' }, { value: 'events', label: 'Events and activities' },
  { value: 'transportation', label: 'Transportation' }, { value: 'printing', label: 'Printing' }, { value: 'other', label: 'Other' },
] as const;
export type ExpenseCategory = typeof EXPENSE_CATEGORIES[number]['value'];
export type EvidenceType = 'png' | 'jpeg' | 'pdf';
export interface EvidenceSummary { evidence_id: number; file_type: EvidenceType; content_type: string; byte_size: number }
export interface LedgerReversal extends ReversalRecord { replacement: { entry_id: number; reference: string } | null }
export type EntryValidity = { status: 'valid' } | { status: 'reversed'; reversal: LedgerReversal };
export interface LedgerEntry {
  kind: LedgerKind; entry_id: number; reference: string; semester_id: number; amount: Money; date: string;
  recorded_at: string; recorded_by: AccountRef; acting_role: { role_id: number; role_name: string } | null;
  evidence: EvidenceSummary | null; validity: EntryValidity; description: string;
  category: ExpenseCategory | null; category_label: string | null;
  /** FIN-05 only: where the money came from (for example fundraising, a donation or event proceeds). */
  source: string | null;
  /** FIN-06: a corrected entry names the reversal it replaces. */
  corrects: { reversal_id: number; reversal_reference: string; original_entry_id: number; original_reference: string } | null;
}
export interface LedgerRecording {
  available: boolean; reason: 'not_authorized' | 'period_archived' | 'period_not_open' | null; can_attach_evidence: boolean;
}
export interface LedgerPage {
  semester: FinancePeriod; filters: { date_from: string | null; date_to: string | null }; page: number; page_size: number;
  total: number; valid_count: number; total_amount: Money; results: LedgerEntry[]; recording: LedgerRecording;
  correction: CorrectionAction | null;
}
export interface LedgerFilters { q?: string; category?: ExpenseCategory; date_from?: string; date_to?: string; page?: number }
export type RevenueFilters = Omit<LedgerFilters, 'category'>;
export interface RecordExpenseInput {
  semester_id: number; category: ExpenseCategory; description: string; amount: string; expense_date: string;
  idempotency_key: string; evidence: string | null; corrects_reversal_id?: number;
}
export interface RecordRevenueInput {
  semester_id: number; source: string; description: string; amount: string; revenue_date: string;
  idempotency_key: string; evidence: string | null; corrects_reversal_id?: number;
}
export interface RecordLedgerResult { replayed: boolean; entry: LedgerEntry }
/** FIN-06 reversal request: the reason is required (at most 500 characters). */
export interface ReverseInput { reason: string; idempotency_key: string }
export const REASON_MAX = 500;
export interface ReversePaymentResult {
  replayed: boolean; payment: PaymentEntry; obligation: ObligationFigures; record_payment: RecordPaymentAction;
}
/** FIN-06 SSG Advisor monitoring: redacted summaries only (no student, receipt number, free text or evidence). */
export type MonitorKind = 'payments' | 'expenses' | 'revenue';
export interface MonitorEntry {
  kind: 'payment' | 'expense' | 'revenue'; reference: string; date: string; amount: Money; validity: Validity;
  reversal: { reference: string; reversed_on: string } | null; category_label: string | null;
}
export interface MonitorPage {
  semester: FinancePeriod; kind: MonitorKind; kinds: MonitorKind[]; filters: { date_from: string | null; date_to: string | null };
  page: number; page_size: number; total: number; valid_count: number; total_amount: Money; results: MonitorEntry[];
}
export interface MonitorFilters { kind: MonitorKind; date_from?: string; date_to?: string; page?: number }
/** FIN-07: one own payment as its Student sees it (no processing account or other staff bookkeeping). */
export interface OwnPayment {
  payment_id: number; reference: string; sequence: number; amount: Money; balance_after: Money;
  status_after: 'Partial' | 'Paid'; method: 'Cash'; recorded_at: string;
  receipt: { receipt_id: number; receipt_number: string; signed: boolean } | null;
  validity: Validity; reversal: { reference: string; reversed_at: string } | null;
  corrects: { original_reference: string } | null;
}
/** FIN-07: one own fee obligation with its full payment history (oldest payment first). */
export interface OwnObligation {
  obligation_id: number; fee: Money; paid: Money; balance: Money; status: SettlementStatus; zero_fee: boolean;
  semester: FinancePeriod; course_code: string; year_level: number; section: SectionRef | null; currency: 'PHP';
  assessed_at: string; settled_at: string | null; settled_without_payment: boolean; payments: OwnPayment[];
}

const ROOT = '/api/v1/finance/operations/';
const MY_ROOT = '/api/v1/finance/my-fees/';
const MAX_ID = 2_147_483_647;
const invalid = () => new ApiError('Unexpected financial management response.', 0, 'invalid_response');
const isId = (value: unknown): value is number => typeof value === 'number' && Number.isInteger(value) && value > 0 && value <= MAX_ID;
const isCount = (value: unknown): value is number => typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const MONEY = /^\d{1,7}\.\d{2}$/;
const PERCENT = /^\d{1,3}\.\d{2}$/;
/** Technical receipt-number format only (the Treasurer enters it; nothing here generates or suggests one). */
export const RECEIPT_NUMBER = /^[A-Za-z0-9]+(?:[-/.][A-Za-z0-9]+)*$/;
export const RECEIPT_NUMBER_MAX = 50;
/** A cash amount as typed: up to 100000.00, at most two decimals, no sign, grouping or exponent. */
export const AMOUNT = /^(?:0|[1-9]\d{0,5})(?:\.\d{1,2})?$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const REFERENCE = /^FP-\d{8}-[0-9A-F]{8}$/;
const LEDGER_REFERENCE: Record<LedgerKind, RegExp> = { expense: /^EX-\d{8}-[0-9A-F]{8}$/, revenue: /^RV-\d{8}-[0-9A-F]{8}$/ };
/** FIN-06 reversal references: payments RP-, expenses RE-, other revenue RR-. */
const REVERSAL_REFERENCE = { payment: /^RP-\d{8}-[0-9A-F]{8}$/, expense: /^RE-\d{8}-[0-9A-F]{8}$/, revenue: /^RR-\d{8}-[0-9A-F]{8}$/ } as const;
const MONITOR_KINDS = ['payments', 'expenses', 'revenue'] as const;
export const SOURCE_MAX = 120;
/** An expense or revenue amount as typed: up to 1000000.00, at most two decimals, no sign, grouping or exponent. */
export const LEDGER_AMOUNT = /^(?:0|[1-9]\d{0,6})(?:\.\d{1,2})?$/;
export const LEDGER_AMOUNT_MAX = 1_000_000;
export const EVIDENCE_MAX_BYTES = 2 * 1024 * 1024;
export const EVIDENCE_TYPES: Record<string, EvidenceType> = { 'image/png': 'png', 'image/jpeg': 'jpeg', 'application/pdf': 'pdf' };
const RECEIPT_LAYOUT = 'ssg-treasurer-acknowledgement-v1';

/** FIN-03 ledger shapes (payments, receipts, daily collections) are accepted only when this build enables FIN-03, so a
 * FIN-01/02 build keeps rejecting an "available" ledger it cannot show. */
function ledger<T>(value: T): T {
  if (!FINANCE_PAYMENTS_ENABLED) throw invalid();
  return value;
}

function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
}
function list<T>(value: unknown, parse: (entry: unknown) => T, max: number): T[] {
  if (!Array.isArray(value) || value.length > max) throw invalid();
  return value.map(parse);
}
function bool(value: unknown): boolean { if (typeof value !== 'boolean') throw invalid(); return value; }
function count(value: unknown): number { if (!isCount(value)) throw invalid(); return value; }
function money(value: unknown): Money { if (typeof value !== 'string' || !MONEY.test(value)) throw invalid(); return value; }
function date(value: unknown): string { if (typeof value !== 'string' || !DATE.test(value)) throw invalid(); return value; }
function optDate(value: unknown): string | null { return value === null ? null : date(value); }
function timestamp(value: unknown): string {
  if (typeof value !== 'string' || value.length > 40 || !Number.isFinite(Date.parse(value))) throw invalid();
  return value;
}
function text(value: unknown, max: number): string {
  if (typeof value !== 'string' || !value || value.length > max) throw invalid();
  return value;
}
function oneOf<T extends string>(value: unknown, options: readonly T[]): T {
  if (typeof value !== 'string' || !options.includes(value as T)) throw invalid();
  return value as T;
}

export function parsePeriod(value: unknown): FinancePeriod {
  const row = record(value);
  return { ...parseSemesterRef(row), start_date: optDate(row.start_date ?? null), end_date: optDate(row.end_date ?? null) };
}

const STATES = ['archived', 'not_available', 'no_start_date', 'scheduled', 'open', 'open_closed_period'] as const;
export function parseCollection(value: unknown): CollectionState {
  const row = record(value);
  const state = oneOf(row.state, STATES);
  const canCollect = bool(row.can_collect);
  const source = oneOf(row.source, ['semester_start', 'treasurer_adjusted'] as const);
  const adjusted = optDate(row.adjusted_start_date);
  if (row.setting_version !== null && !isId(row.setting_version)) throw invalid();
  const version = row.setting_version as number | null;
  if (canCollect !== (state === 'open' || state === 'open_closed_period') || (source === 'treasurer_adjusted') !== (adjusted !== null)) throw invalid();
  return { state, can_collect: canCollect, effective_start_date: optDate(row.effective_start_date),
    semester_start_date: optDate(row.semester_start_date), source, adjusted_start_date: adjusted, setting_version: version,
    editable: bool(row.editable), today: date(row.today), can_edit: row.can_edit === undefined ? false : bool(row.can_edit) };
}

function parseMetric(value: unknown): ActivityMetric {
  const row = record(value);
  if (row.status === 'available') {
    return { available: true, amount: money(row.amount), count: row.count === undefined ? null : count(row.count) };
  }
  if (row.status !== 'unavailable' || row.amount !== null) throw invalid();
  return { available: false, dependency: text(row.dependency, 40) };
}

export function parseOverview(value: unknown, semesterId: number): FinancialOverview {
  const row = record(value);
  const semester = parsePeriod(row.semester);
  if (semester.semester_id !== semesterId) throw invalid();
  const viewer = record(row.viewer);
  const filters = record(row.filters);
  const p = record(row.position);
  const a = record(row.activity);
  const percent = p.collection_progress_percent;
  const recording = record(p.payment_recording);
  const recordingAvailable = oneOf(recording.status, ['available', 'unavailable'] as const) === 'available' && ledger(true);
  if (percent !== null && (typeof percent !== 'string' || !PERCENT.test(percent))) throw invalid();
  const settlement = list(record(row.charts).settlement, (entry) => {
    const item = record(entry);
    return { status: oneOf(item.status, ['Paid', 'Partial', 'Unpaid'] as const), count: count(item.count) };
  }, 3);
  return {
    semester, mode: oneOf(viewer.mode, ['treasurer', 'monitor'] as const),
    filters: { date_from: optDate(filters.date_from), date_to: optDate(filters.date_to) },
    collection: parseCollection(row.collection),
    position: {
      total_obligations: money(p.total_obligations), collected: money(p.collected), outstanding: money(p.outstanding),
      obligation_count: count(p.obligation_count), paid_count: count(p.paid_count), partial_count: count(p.partial_count),
      unpaid_count: count(p.unpaid_count), zero_fee_count: count(p.zero_fee_count),
      participation_count: count(p.participation_count), missing_obligation_count: count(p.missing_obligation_count),
      collection_progress_percent: percent,
      payment_recording: { available: recordingAvailable, dependency: recordingAvailable ? null : text(recording.dependency, 40) },
    },
    activity: {
      scope: oneOf(a.scope, ['date_filtered', 'semester_to_date'] as const), fees_assessed: parseMetric(a.fees_assessed),
      organizational_fees_collected: collectedMetric(parseMetric(a.organizational_fees_collected)),
      other_revenue: sourceMetric(parseMetric(a.other_revenue), FINANCE_REVENUE_ENABLED),
      expenses: sourceMetric(parseMetric(a.expenses), FINANCE_EXPENSES_ENABLED),
      net_cash_inflow: sourceMetric(parseMetric(a.net_cash_inflow),
        FINANCE_PAYMENTS_ENABLED && FINANCE_EXPENSES_ENABLED && FINANCE_REVENUE_ENABLED),
    },
    settlement, daily: parseDaily(record(row.charts).daily_collections),
  };
}

function collectedMetric(metric: ActivityMetric): ActivityMetric {
  return metric.available ? ledger(metric) : metric;
}

/** A metric whose source this build cannot show is never accepted as "available". */
function sourceMetric(metric: ActivityMetric, enabled: boolean): ActivityMetric {
  if (metric.available && !enabled) throw invalid();
  return metric;
}

function parseDaily(value: unknown): DailyCollections {
  const row = record(value);
  if (row.status === 'unavailable') return { available: false, dependency: text(row.dependency, 40) };
  if (row.status !== 'available') throw invalid();
  ledger(true);
  return { available: true, days: list(row.days, (entry) => {
    const day = record(entry);
    return { date: date(day.date), amount: money(day.amount), count: count(day.count) };
  }, 400) };
}

function parseAccount(value: unknown): AccountRef {
  const row = record(value);
  if (!isId(row.account_id) || (row.full_name !== null && typeof row.full_name !== 'string')) throw invalid();
  return { account_id: row.account_id, ctug_id: text(row.ctug_id, 50), full_name: row.full_name };
}
function parseSection(value: unknown): SectionRef | null {
  if (value === null) return null;
  const row = record(value);
  if (!isId(row.section_id)) throw invalid();
  return { section_id: row.section_id, name: text(row.name, 60), short_name: text(row.short_name, 20) };
}
function parseFigures(row: Record<string, unknown>): ObligationFigures {
  if (row.status === 'missing_obligation') {
    if (row.obligation_id !== null || row.fee !== null || row.paid !== null || row.balance !== null) throw invalid();
    return { obligation_id: null, fee: null, paid: null, balance: null, status: 'missing_obligation', zero_fee: false };
  }
  if (!isId(row.obligation_id)) throw invalid();
  return { obligation_id: row.obligation_id, fee: money(row.fee), paid: money(row.paid), balance: money(row.balance),
    status: oneOf(row.status, ['Unpaid', 'Partial', 'Paid'] as const), zero_fee: bool(row.zero_fee) };
}
function parseRecordAction(value: unknown): RecordPaymentAction {
  const payment = record(value);
  const available = oneOf(payment.status, ['available', 'unavailable'] as const) === 'available';
  const action: RecordPaymentAction = available
    ? ledger({ available, dependency: null, reason: null, can_sign: bool(payment.can_sign) })
    : { available, dependency: payment.dependency === undefined ? null : text(payment.dependency, 40),
      reason: payment.reason === undefined ? null : oneOf(payment.reason, ['not_authorized', 'collection_not_open'] as const),
      can_sign: false };
  if (!available && action.dependency === null && action.reason === null) throw invalid();
  return action;
}
function parseActions(value: unknown): FinanceActions {
  const row = record(value);
  const history = record(row.payment_history);
  return { payment_history: oneOf(history.status, ['available', 'unavailable'] as const) === 'available',
    record_payment: parseRecordAction(row.record_payment) };
}

const CORRECTION_REASONS = ['not_authorized', 'period_archived'] as const;
/** The FIN-06 Reverse hint, or null when the server's corrections switch is off (the key is then absent). */
function parseCorrection(value: unknown): CorrectionAction | null {
  if (value === undefined) return null;
  const row = record(value);
  if (oneOf(row.status, ['available', 'unavailable'] as const) === 'available') return { available: true, reason: null };
  return { available: false, reason: oneOf(row.reason, CORRECTION_REASONS) };
}

function parseRole(value: unknown): { role_id: number; role_name: string } | null {
  if (value === null) return null;
  const item = record(value);
  if (!isId(item.role_id)) throw invalid();
  return { role_id: item.role_id, role_name: text(item.role_name, 50) };
}

function parseReversalRecord(value: unknown, reference: RegExp): ReversalRecord {
  const row = record(value);
  if (!isId(row.reversal_id) || typeof row.reference !== 'string' || !reference.test(row.reference)) throw invalid();
  return { reversal_id: row.reversal_id, reference: row.reference, reversed_at: timestamp(row.reversed_at),
    reason: text(row.reason, REASON_MAX), amount: money(row.amount), reversed_by: parseAccount(row.reversed_by),
    acting_role: parseRole(row.acting_role) };
}

function parsePaymentReversal(value: unknown): PaymentReversal {
  const row = record(value);
  let replacement: PaymentReversal['replacement'] = null;
  if (row.replacement !== null) {
    const item = record(row.replacement);
    if (!isId(item.payment_id) || typeof item.reference !== 'string' || !REFERENCE.test(item.reference)) throw invalid();
    replacement = { payment_id: item.payment_id, reference: item.reference };
  }
  return { ...parseReversalRecord(row, REVERSAL_REFERENCE.payment), paid_before: money(row.paid_before),
    paid_after: money(row.paid_after), replacement };
}

function parseReceiptNumber(value: unknown): string {
  const number = text(value, RECEIPT_NUMBER_MAX);
  if (!RECEIPT_NUMBER.test(number)) throw invalid();
  return number;
}

export function parsePaymentEntry(value: unknown): PaymentEntry {
  const row = record(value);
  if (!isId(row.payment_id) || !isId(row.obligation_id) || !isId(row.sequence) || typeof row.reference !== 'string'
      || !REFERENCE.test(row.reference) || row.method !== 'Cash') throw invalid();
  const validity = oneOf(row.validity, ['valid', 'reversed'] as const);
  if ((validity === 'reversed') !== (row.reversal !== null)) throw invalid();
  let corrects: PaymentEntry['corrects'] = null;
  if (row.corrects !== null) {
    const item = record(row.corrects);
    if (!isId(item.reversal_id) || !isId(item.original_payment_id) || typeof item.reversal_reference !== 'string'
        || !REVERSAL_REFERENCE.payment.test(item.reversal_reference) || typeof item.original_reference !== 'string'
        || !REFERENCE.test(item.original_reference)) throw invalid();
    corrects = { reversal_id: item.reversal_id, reversal_reference: item.reversal_reference,
      original_payment_id: item.original_payment_id, original_reference: item.original_reference };
  }
  let receipt: PaymentEntry['receipt'] = null;
  if (row.receipt !== null) {
    const item = record(row.receipt);
    if (!isId(item.receipt_id)) throw invalid();
    receipt = { receipt_id: item.receipt_id, receipt_number: parseReceiptNumber(item.receipt_number), signed: bool(item.signed) };
  }
  const entry: PaymentEntry = {
    payment_id: row.payment_id, obligation_id: row.obligation_id, reference: row.reference, sequence: row.sequence,
    amount: money(row.amount),
    balance_before: money(row.balance_before), balance_after: money(row.balance_after),
    status_after: oneOf(row.status_after, ['Partial', 'Paid'] as const), method: 'Cash', recorded_at: timestamp(row.recorded_at),
    processed_by: parseAccount(row.processed_by), receipt, validity,
    reversal: validity === 'reversed' ? parsePaymentReversal(row.reversal) : null, corrects,
  };
  if ((entry.status_after === 'Paid') !== (entry.balance_after === '0.00')) throw invalid();
  return entry;
}

export function parseReceipt(value: unknown, receiptId?: number): Receipt {
  const row = record(value);
  const c = record(row.content);
  if (!isId(row.receipt_id) || (receiptId !== undefined && row.receipt_id !== receiptId) || !isId(row.payment_id)
      || !isId(row.obligation_id) || typeof row.payment_reference !== 'string' || !REFERENCE.test(row.payment_reference)
      || c.layout !== RECEIPT_LAYOUT || c.currency !== 'PHP' || typeof row.content_sha256 !== 'string'
      || !/^[0-9a-f]{64}$/.test(row.content_sha256)) throw invalid();
  const number = parseReceiptNumber(row.receipt_number);
  const signed = oneOf(record(row.signature).status, ['signed', 'unsigned'] as const) === 'signed';
  const validityRow = record(row.validity);
  const status = oneOf(validityRow.status, ['valid', 'reversed'] as const);
  let reversal: Receipt['validity']['reversal'] = null;
  if (status === 'reversed') {
    const item = record(validityRow.reversal);
    if (typeof item.reference !== 'string' || !REVERSAL_REFERENCE.payment.test(item.reference)) throw invalid();
    reversal = { reference: item.reference, reversed_at: timestamp(item.reversed_at) };
  } else if (validityRow.reversal !== null) throw invalid();
  const content: ReceiptContent = {
    receipt_number: parseReceiptNumber(c.receipt_number), date: date(c.date), name: text(c.name, 200),
    id_number: text(c.id_number, 50), course_year_section: text(c.course_year_section, 120),
    school_year_semester: text(c.school_year_semester, 60), amount: money(c.amount),
    amount_in_words: text(c.amount_in_words, 200), status: oneOf(c.status, ['Partial', 'Paid'] as const),
    received_by: text(c.received_by, 200), signed: bool(c.signed),
  };
  if (content.receipt_number !== number || content.signed !== signed) throw invalid();
  return { receipt_id: row.receipt_id, receipt_number: number, payment_reference: row.payment_reference,
    payment_id: row.payment_id, obligation_id: row.obligation_id, issued_at: timestamp(row.issued_at), content, signed,
    validity: { status, reversal } };
}

export function parseTransactionsPage(value: unknown, semesterId: number, page: number): TransactionsPage {
  const row = record(value);
  const semester = parsePeriod(row.semester);
  const filters = record(row.filters);
  if (semester.semester_id !== semesterId || row.page !== page || !isId(row.page_size) || row.page_size > 100) throw invalid();
  return { semester, filters: { date_from: optDate(filters.date_from), date_to: optDate(filters.date_to) }, page,
    page_size: row.page_size, total: count(row.total), valid_count: count(row.valid_count), total_amount: money(row.total_amount),
    results: list(row.results, (entry) => ({ ...parsePaymentEntry(entry), student: parseAccount(record(entry).student) }), row.page_size),
    correction: parseCorrection(row.correction) };
}

export function parseStudentsPage(value: unknown, semesterId: number, page: number): EnrolledStudentsPage {
  const row = record(value);
  const semester = parsePeriod(row.semester);
  if (semester.semester_id !== semesterId || row.page !== page || !isId(row.page_size) || row.page_size > 100) throw invalid();
  const results = list(row.results, (entry): EnrolledStudent => {
    const item = record(entry);
    if (!isId(item.participation_id) || !isCount(item.year_level) || item.year_level < 1 || item.year_level > 10) throw invalid();
    return { participation_id: item.participation_id, student: parseAccount(item.student), course_code: text(item.course_code, 20),
      year_level: item.year_level, section: parseSection(item.section), ...parseFigures(item) };
  }, row.page_size);
  const sections = list(row.sections, (entry) => {
    const section = parseSection(entry);
    if (!section) throw invalid();
    return section;
  }, 500);
  return { semester, total: count(row.total), page, page_size: row.page_size, results, sections,
    collection: parseCollection(row.collection), actions: parseActions(row.actions) };
}

export function parseObligationDetail(value: unknown, obligationId: number): ObligationDetail {
  const row = record(value);
  const figures = parseFigures(row);
  if (figures.obligation_id !== obligationId || figures.status === 'missing_obligation' || row.currency !== 'PHP'
      || !isId(row.fee_revision_number) || !isCount(row.year_level)) throw invalid();
  const history = record(row.payment_history);
  const paymentHistory: PaymentHistory = history.status === 'available'
    ? ledger({ available: true, results: list(history.results, parsePaymentEntry, 500), correction: parseCorrection(history.correction) })
    : history.status === 'unavailable' ? { available: false, dependency: text(history.dependency, 40) } : (() => { throw invalid(); })();
  return {
    ...figures, obligation_id: obligationId, fee: figures.fee as Money, paid: figures.paid as Money,
    balance: figures.balance as Money, status: figures.status,
    semester: parsePeriod(row.semester), student: parseAccount(row.student), course_code: text(row.course_code, 20),
    year_level: row.year_level, section: parseSection(row.section), fee_revision_number: row.fee_revision_number,
    currency: 'PHP', assessed_at: timestamp(row.assessed_at), settled_at: row.settled_at === null ? null : timestamp(row.settled_at),
    settled_without_payment: bool(row.settled_without_payment),
    payment_history: paymentHistory,
    collection: parseCollection(row.collection), actions: parseActions(row.actions),
  };
}

function parseEvidence(value: unknown): EvidenceSummary | null {
  if (value === null) return null;
  const row = record(value);
  const fileType = oneOf(row.file_type, ['png', 'jpeg', 'pdf'] as const);
  if (!isId(row.evidence_id) || !isCount(row.byte_size) || row.byte_size < 1 || row.byte_size > EVIDENCE_MAX_BYTES
      || EVIDENCE_TYPES[String(row.content_type)] !== fileType) throw invalid();
  return { evidence_id: row.evidence_id, file_type: fileType, content_type: row.content_type as string, byte_size: row.byte_size };
}

export function parseLedgerEntry(value: unknown, kind: LedgerKind): LedgerEntry {
  const row = record(value);
  if (row.kind !== kind || !isId(row.entry_id) || !isId(row.semester_id) || typeof row.reference !== 'string'
      || !LEDGER_REFERENCE[kind].test(row.reference) || row.currency !== 'PHP') throw invalid();
  const validityRow = record(row.validity);
  let validity: EntryValidity;
  if (validityRow.status === 'valid') {
    if (validityRow.reversal !== undefined) throw invalid();
    validity = { status: 'valid' };
  } else if (validityRow.status === 'reversed') {
    const reversal = record(validityRow.reversal);
    let replacement: LedgerReversal['replacement'] = null;
    if (reversal.replacement !== null) {
      const item = record(reversal.replacement);
      if (!isId(item.entry_id) || typeof item.reference !== 'string' || !LEDGER_REFERENCE[kind].test(item.reference)) throw invalid();
      replacement = { entry_id: item.entry_id, reference: item.reference };
    }
    validity = { status: 'reversed', reversal: { ...parseReversalRecord(reversal, REVERSAL_REFERENCE[kind]), replacement } };
  } else throw invalid();
  let corrects: LedgerEntry['corrects'] = null;
  if (row.corrects !== null && row.corrects !== undefined) {
    const item = record(row.corrects);
    if (!isId(item.reversal_id) || !isId(item.original_entry_id) || typeof item.reversal_reference !== 'string'
        || !REVERSAL_REFERENCE[kind].test(item.reversal_reference) || typeof item.original_reference !== 'string'
        || !LEDGER_REFERENCE[kind].test(item.original_reference)) throw invalid();
    corrects = { reversal_id: item.reversal_id, reversal_reference: item.reversal_reference,
      original_entry_id: item.original_entry_id, original_reference: item.original_reference };
  }
  const role = parseRole(row.acting_role);
  const category = kind === 'expense' ? oneOf(row.category, EXPENSE_CATEGORIES.map((c) => c.value)) : null;
  if (kind === 'revenue' && (row.category !== undefined || row.category_label !== undefined)) throw invalid();
  return {
    kind, entry_id: row.entry_id, reference: row.reference, semester_id: row.semester_id, amount: money(row.amount),
    date: date(row.date), recorded_at: timestamp(row.recorded_at), recorded_by: parseAccount(row.recorded_by),
    acting_role: role, evidence: parseEvidence(row.evidence), validity,
    description: text(row.description, 300), category, category_label: category === null ? null : text(row.category_label, 40),
    source: kind === 'revenue' ? text(row.source, SOURCE_MAX) : null, corrects,
  };
}

const RECORDING_REASONS = ['not_authorized', 'period_archived', 'period_not_open'] as const;
export function parseLedgerPage(value: unknown, kind: LedgerKind, semesterId: number, page: number): LedgerPage {
  const row = record(value);
  const semester = parsePeriod(row.semester);
  const filters = record(row.filters);
  const recording = record(row.recording);
  if (semester.semester_id !== semesterId || row.page !== page || !isId(row.page_size) || row.page_size > 100) throw invalid();
  const available = oneOf(recording.status, ['available', 'unavailable'] as const) === 'available';
  return {
    semester, filters: { date_from: optDate(filters.date_from), date_to: optDate(filters.date_to) }, page,
    page_size: row.page_size, total: count(row.total), valid_count: count(row.valid_count), total_amount: money(row.total_amount),
    results: list(row.results, (entry) => parseLedgerEntry(entry, kind), row.page_size),
    recording: available ? { available, reason: null, can_attach_evidence: bool(recording.can_attach_evidence) }
      : { available, reason: oneOf(recording.reason, RECORDING_REASONS), can_attach_evidence: false },
    correction: parseCorrection(row.correction),
  };
}

export function parseMonitorPage(value: unknown, semesterId: number, kind: MonitorKind, page: number): MonitorPage {
  const row = record(value);
  const semester = parsePeriod(row.semester);
  const filters = record(row.filters);
  if (semester.semester_id !== semesterId || row.kind !== kind || row.page !== page || !isId(row.page_size)
      || row.page_size > 100 || record(row.viewer).mode !== 'monitor') throw invalid();
  const entryKind = ({ payments: 'payment', expenses: 'expense', revenue: 'revenue' } as const)[kind];
  const reference = entryKind === 'payment' ? REFERENCE : LEDGER_REFERENCE[entryKind];
  const results = list(row.results, (entry): MonitorEntry => {
    const item = record(entry);
    // Redacted summaries only: refuse any response that carries more than the approved fields.
    const allowed = ['kind', 'reference', 'date', 'amount', 'validity', 'reversal', ...(entryKind === 'expense' ? ['category_label'] : [])];
    if (Object.keys(item).some((name) => !allowed.includes(name)) || item.kind !== entryKind
        || typeof item.reference !== 'string' || !reference.test(item.reference)) throw invalid();
    const validity = oneOf(item.validity, ['valid', 'reversed'] as const);
    if ((validity === 'reversed') !== (item.reversal !== null)) throw invalid();
    let reversal: MonitorEntry['reversal'] = null;
    if (item.reversal !== null) {
      const r = record(item.reversal);
      if (typeof r.reference !== 'string' || !REVERSAL_REFERENCE[entryKind].test(r.reference)) throw invalid();
      reversal = { reference: r.reference, reversed_on: date(r.reversed_on) };
    }
    return { kind: entryKind, reference: item.reference, date: date(item.date), amount: money(item.amount), validity, reversal,
      category_label: entryKind === 'expense' ? text(item.category_label, 40) : null };
  }, row.page_size);
  return { semester, kind, kinds: list(row.kinds, (k) => oneOf(k, MONITOR_KINDS), 3),
    filters: { date_from: optDate(filters.date_from), date_to: optDate(filters.date_to) }, page, page_size: row.page_size,
    total: count(row.total), valid_count: count(row.valid_count), total_amount: money(row.total_amount), results };
}

const OWN_PAYMENT_KEYS = ['payment_id', 'reference', 'sequence', 'amount', 'balance_after', 'status_after', 'method',
  'recorded_at', 'receipt', 'validity', 'reversal', 'corrects'];
const centavos = (value: Money) => Number(value.replace('.', ''));
function exactKeys(row: Record<string, unknown>, keys: readonly string[]) {
  if (Object.keys(row).length !== keys.length || !keys.every((key) => Object.hasOwn(row, key))) throw invalid();
}

/** FIN-07: the owner's view carries no staff bookkeeping; a response with more than these fields is refused. */
export function parseOwnPayment(value: unknown): OwnPayment {
  const row = record(value);
  exactKeys(row, OWN_PAYMENT_KEYS);
  if (!isId(row.payment_id) || !isId(row.sequence) || typeof row.reference !== 'string' || !REFERENCE.test(row.reference)
      || row.method !== 'Cash') throw invalid();
  const validity = oneOf(row.validity, ['valid', 'reversed'] as const);
  if ((validity === 'reversed') !== (row.reversal !== null)) throw invalid();
  let reversal: OwnPayment['reversal'] = null;
  if (row.reversal !== null) {
    const item = record(row.reversal);
    exactKeys(item, ['reference', 'reversed_at']);
    if (typeof item.reference !== 'string' || !REVERSAL_REFERENCE.payment.test(item.reference)) throw invalid();
    reversal = { reference: item.reference, reversed_at: timestamp(item.reversed_at) };
  }
  let corrects: OwnPayment['corrects'] = null;
  if (row.corrects !== null) {
    const item = record(row.corrects);
    exactKeys(item, ['original_reference']);
    if (typeof item.original_reference !== 'string' || !REFERENCE.test(item.original_reference)) throw invalid();
    corrects = { original_reference: item.original_reference };
  }
  let receipt: OwnPayment['receipt'] = null;
  if (row.receipt !== null) {
    const item = record(row.receipt);
    if (!isId(item.receipt_id)) throw invalid();
    receipt = { receipt_id: item.receipt_id, receipt_number: parseReceiptNumber(item.receipt_number), signed: bool(item.signed) };
  }
  const entry: OwnPayment = {
    payment_id: row.payment_id, reference: row.reference, sequence: row.sequence, amount: money(row.amount),
    balance_after: money(row.balance_after), status_after: oneOf(row.status_after, ['Partial', 'Paid'] as const),
    method: 'Cash', recorded_at: timestamp(row.recorded_at), receipt, validity, reversal, corrects,
  };
  if ((entry.status_after === 'Paid') !== (entry.balance_after === '0.00')) throw invalid();
  return entry;
}

export function parseOwnObligation(value: unknown): OwnObligation {
  const row = record(value);
  const figures = parseFigures(row);
  if (figures.status === 'missing_obligation' || row.currency !== 'PHP' || !isCount(row.year_level)) throw invalid();
  const payments = list(row.payments, parseOwnPayment, 500);
  const fee = figures.fee as Money, paid = figures.paid as Money, balance = figures.balance as Money;
  // The paid amount is the sum of the valid (not reversed) payments; anything else is not shown.
  const validTotal = payments.filter((p) => p.validity === 'valid').reduce((sum, p) => sum + centavos(p.amount), 0);
  if (validTotal !== centavos(paid) || centavos(fee) - centavos(paid) !== centavos(balance)) throw invalid();
  return {
    obligation_id: figures.obligation_id as number, fee, paid, balance, status: figures.status, zero_fee: figures.zero_fee,
    semester: parsePeriod(row.semester), course_code: text(row.course_code, 20), year_level: row.year_level,
    section: parseSection(row.section), currency: 'PHP', assessed_at: timestamp(row.assessed_at),
    settled_at: row.settled_at === null ? null : timestamp(row.settled_at),
    settled_without_payment: bool(row.settled_without_payment), payments,
  };
}

export function parseMyFees(value: unknown): OwnObligation[] {
  const row = record(value);
  if (record(row.viewer).mode !== 'owner') throw invalid();
  const results = list(row.results, parseOwnObligation, 40);
  if (new Set(results.map((r) => r.semester.semester_id)).size !== results.length) throw invalid();
  return results;
}

function gate(enabled: boolean) {
  if (!enabled) throw new ApiError('Financial management is unavailable.', 503, 'feature_disabled');
}
function pathId(value: number) { if (!isId(value)) throw invalid(); return value; }

export async function listFinancePeriods() {
  gate(FINANCIAL_OVERVIEW_ENABLED || FINANCE_ENROLLED_STUDENTS_ENABLED);
  return { results: list(record(await getJSON(`${ROOT}periods/`)).results, parsePeriod, 40) };
}

export async function getFinancialOverview(semesterId: number, range: { date_from?: string; date_to?: string } = {}) {
  gate(FINANCIAL_OVERVIEW_ENABLED);
  const query = new URLSearchParams();
  if (range.date_from) query.set('date_from', range.date_from);
  if (range.date_to) query.set('date_to', range.date_to);
  const suffix = query.toString() ? `?${query}` : '';
  return parseOverview(await getJSON(`${ROOT}overview/${pathId(semesterId)}/${suffix}`), semesterId);
}

export async function updateCollectionStart(semesterId: number, startDate: string | null, expectedVersion: number | null) {
  gate(FINANCIAL_OVERVIEW_ENABLED);
  if ((startDate !== null && !DATE.test(startDate)) || (expectedVersion !== null && !isId(expectedVersion))) throw invalid();
  const payload = await postJSON(`${ROOT}collection-settings/${pathId(semesterId)}/`,
    { collection_start_date: startDate, expected_version: expectedVersion });
  try {
    const row = record(payload);
    const semester = parsePeriod(row.semester);
    if (semester.semester_id !== semesterId) throw invalid();
    return { semester, collection: parseCollection(row.collection) };
  } catch {
    throw new ApiError('The change could not be confirmed.', 0, 'outcome_unknown', {}, { outcomeUnknown: true });
  }
}

export async function listEnrolledStudents(semesterId: number, filters: StudentFilters = {}) {
  gate(FINANCE_ENROLLED_STUDENTS_ENABLED);
  const page = filters.page ?? 1;
  if (!isId(page) || page > 2000 || (filters.section_id !== undefined && !isId(filters.section_id))) throw invalid();
  const query = new URLSearchParams();
  const q = filters.q?.trim();
  if (q) query.set('q', q);
  if (filters.section_id) query.set('section_id', String(filters.section_id));
  if (filters.status) query.set('status', filters.status);
  if (page > 1) query.set('page', String(page));
  const suffix = query.toString() ? `?${query}` : '';
  return parseStudentsPage(await getJSON(`${ROOT}students/${pathId(semesterId)}/${suffix}`), semesterId, page);
}

export async function getObligationDetail(obligationId: number) {
  gate(FINANCE_ENROLLED_STUDENTS_ENABLED);
  return parseObligationDetail(await getJSON(`${ROOT}obligations/${pathId(obligationId)}/`), obligationId);
}

export async function listTransactions(semesterId: number, filters: TransactionFilters = {}) {
  gate(FINANCE_PAYMENTS_ENABLED);
  const page = filters.page ?? 1;
  if (!isId(page) || page > 2000 || (filters.date_from && !DATE.test(filters.date_from))
      || (filters.date_to && !DATE.test(filters.date_to))) throw invalid();
  const query = new URLSearchParams();
  const q = filters.q?.trim();
  if (q) query.set('q', q);
  if (filters.date_from) query.set('date_from', filters.date_from);
  if (filters.date_to) query.set('date_to', filters.date_to);
  if (page > 1) query.set('page', String(page));
  const suffix = query.toString() ? `?${query}` : '';
  return parseTransactionsPage(await getJSON(`${ROOT}transactions/${pathId(semesterId)}/${suffix}`), semesterId, page);
}

export async function getReceipt(receiptId: number) {
  gate(FINANCE_PAYMENTS_ENABLED);
  return parseReceipt(await getJSON(`${ROOT}receipts/${pathId(receiptId)}/`), receiptId);
}

/** The exact signature version stored with one receipt (private image bytes; never a public URL). */
export async function getReceiptSignature(receiptId: number): Promise<Blob> {
  gate(FINANCE_PAYMENTS_ENABLED);
  return fetchSignature(`${ROOT}receipts/${pathId(receiptId)}/signature/`);
}

/** FIN-07: the Student's own organizational fee record, newest period first. */
export async function getMyFees(): Promise<OwnObligation[]> {
  gate(FINANCE_STUDENT_FEES_ENABLED);
  return parseMyFees(await getJSON(MY_ROOT));
}

/** FIN-07: one own receipt (a receipt of another account is answered exactly like an unknown one). */
export async function getMyReceipt(receiptId: number): Promise<Receipt> {
  gate(FINANCE_STUDENT_FEES_ENABLED);
  return parseReceipt(await getJSON(`${MY_ROOT}receipts/${pathId(receiptId)}/`), receiptId);
}

export async function getMyReceiptSignature(receiptId: number): Promise<Blob> {
  gate(FINANCE_STUDENT_FEES_ENABLED);
  return fetchSignature(`${MY_ROOT}receipts/${pathId(receiptId)}/signature/`);
}

async function fetchSignature(path: string): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(path, {
      credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'image/png' }, signal: timeoutSignal(),
    });
  } catch {
    throw new ApiError('The signature image could not be loaded.', 0, 'network_error');
  }
  const blob = response.ok ? await response.blob() : null;
  if (!blob || blob.type !== 'image/png' || blob.size < 1 || blob.size > 1_000_000) {
    throw new ApiError('The signature image could not be loaded.', response.status, 'signature_unavailable');
  }
  return blob;
}

/** A new identity for one confirmation; a retry of the same confirmation reuses it. */
export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

export async function recordPayment(input: RecordPaymentInput): Promise<RecordPaymentResult> {
  gate(FINANCE_PAYMENTS_ENABLED);
  const number = input.receipt_number.trim();
  // Two decimals at most, so this bound check on the typed text is exact (0 < amount <= 100000.00, as the server).
  const value = AMOUNT.test(input.amount) ? Number(input.amount) : Number.NaN;
  if (!isId(input.obligation_id) || !(value > 0 && value <= 100_000) || !MONEY.test(input.expected_balance)
      || !number || number.length > RECEIPT_NUMBER_MAX || !RECEIPT_NUMBER.test(number) || !UUID.test(input.idempotency_key)
      || typeof input.sign_receipt !== 'boolean') throw invalid();
  if (input.corrects_reversal_id !== undefined && (!FINANCE_CORRECTIONS_ENABLED || !isId(input.corrects_reversal_id))) throw invalid();
  const payload = await postJSON(`${ROOT}payments/`, { ...input, receipt_number: number });
  try {
    const row = record(payload);
    const receipt = parseReceipt(row.receipt);
    const payment = parsePaymentEntry(row.payment);
    const signature = record(row.signature);
    const obligation = parseFigures(record(row.obligation));
    if (receipt.payment_id !== payment.payment_id || receipt.obligation_id !== input.obligation_id
        || obligation.obligation_id !== input.obligation_id
        || (payment.corrects?.reversal_id ?? undefined) !== input.corrects_reversal_id) throw invalid();
    return { replayed: bool(row.replayed), payment, receipt, obligation,
      signature: { requested: bool(signature.requested), applied: bool(signature.applied) } };
  } catch {
    throw new ApiError('The payment could not be confirmed.', 0, 'outcome_unknown', {}, { outcomeUnknown: true });
  }
}

function ledgerQuery(filters: LedgerFilters) {
  const page = filters.page ?? 1;
  if (!isId(page) || page > 2000 || (filters.date_from && !DATE.test(filters.date_from))
      || (filters.date_to && !DATE.test(filters.date_to))) throw invalid();
  const query = new URLSearchParams();
  const q = filters.q?.trim();
  if (q) query.set('q', q);
  if (filters.category) query.set('category', filters.category);
  if (filters.date_from) query.set('date_from', filters.date_from);
  if (filters.date_to) query.set('date_to', filters.date_to);
  if (page > 1) query.set('page', String(page));
  return { page, suffix: query.toString() ? `?${query}` : '' };
}

export async function listExpenses(semesterId: number, filters: LedgerFilters = {}) {
  gate(FINANCE_EXPENSES_ENABLED);
  const { page, suffix } = ledgerQuery(filters);
  return parseLedgerPage(await getJSON(`${ROOT}expenses/semester/${pathId(semesterId)}/${suffix}`), 'expense', semesterId, page);
}

export async function getExpense(entryId: number) {
  gate(FINANCE_EXPENSES_ENABLED);
  const entry = parseLedgerEntry(await getJSON(`${ROOT}expenses/${pathId(entryId)}/`), 'expense');
  if (entry.entry_id !== entryId) throw invalid();
  return entry;
}

export async function listRevenue(semesterId: number, filters: RevenueFilters = {}) {
  gate(FINANCE_REVENUE_ENABLED);
  const { page, suffix } = ledgerQuery({ ...filters, category: undefined });
  return parseLedgerPage(await getJSON(`${ROOT}revenue/semester/${pathId(semesterId)}/${suffix}`), 'revenue', semesterId, page);
}

export async function getRevenue(entryId: number) {
  gate(FINANCE_REVENUE_ENABLED);
  const entry = parseLedgerEntry(await getJSON(`${ROOT}revenue/${pathId(entryId)}/`), 'revenue');
  if (entry.entry_id !== entryId) throw invalid();
  return entry;
}

/** Valid typed amount for an expense or revenue entry: 0 < amount <= 1,000,000.00 (two decimals, so exact). */
export function ledgerAmountValid(amount: string): boolean {
  const value = LEDGER_AMOUNT.test(amount) ? Number(amount) : Number.NaN;
  return value > 0 && value <= LEDGER_AMOUNT_MAX;
}

export async function recordExpense(input: RecordExpenseInput): Promise<RecordLedgerResult> {
  gate(FINANCE_EXPENSES_ENABLED);
  const description = input.description.trim();
  if (!isId(input.semester_id) || !EXPENSE_CATEGORIES.some((c) => c.value === input.category) || !description
      || description.length > 300 || !ledgerAmountValid(input.amount) || !DATE.test(input.expense_date)
      || !UUID.test(input.idempotency_key) || (input.evidence !== null && typeof input.evidence !== 'string')
      || !correctsValid(input.corrects_reversal_id)) throw invalid();
  const payload = await postJSON(`${ROOT}expenses/`, { ...input, description });
  try {
    const row = record(payload);
    const entry = parseLedgerEntry(row.entry, 'expense');
    if (entry.semester_id !== input.semester_id || (entry.corrects?.reversal_id ?? undefined) !== input.corrects_reversal_id) throw invalid();
    return { replayed: bool(row.replayed), entry };
  } catch {
    throw new ApiError('The expense could not be confirmed.', 0, 'outcome_unknown', {}, { outcomeUnknown: true });
  }
}

export async function recordRevenue(input: RecordRevenueInput): Promise<RecordLedgerResult> {
  gate(FINANCE_REVENUE_ENABLED);
  const source = input.source.trim();
  const description = input.description.trim();
  if (!isId(input.semester_id) || !source || source.length > SOURCE_MAX || !description || description.length > 300
      || !ledgerAmountValid(input.amount) || !DATE.test(input.revenue_date) || !UUID.test(input.idempotency_key)
      || (input.evidence !== null && typeof input.evidence !== 'string') || !correctsValid(input.corrects_reversal_id)) throw invalid();
  const payload = await postJSON(`${ROOT}revenue/`, { ...input, source, description });
  try {
    const row = record(payload);
    const entry = parseLedgerEntry(row.entry, 'revenue');
    if (entry.semester_id !== input.semester_id || (entry.corrects?.reversal_id ?? undefined) !== input.corrects_reversal_id) throw invalid();
    return { replayed: bool(row.replayed), entry };
  } catch {
    throw new ApiError('The revenue entry could not be confirmed.', 0, 'outcome_unknown', {}, { outcomeUnknown: true });
  }
}

function correctsValid(value: number | undefined): boolean {
  return value === undefined || (FINANCE_CORRECTIONS_ENABLED && isId(value));
}

function reverseInput(input: ReverseInput) {
  const reason = input.reason.trim();
  if (!reason || reason.length > REASON_MAX || !UUID.test(input.idempotency_key)) throw invalid();
  return { reason, idempotency_key: input.idempotency_key };
}

/** FIN-06: reverse one posted cash payment. The original payment and receipt stay as recorded; never auto-retried. */
export async function reversePayment(paymentId: number, input: ReverseInput): Promise<ReversePaymentResult> {
  gate(FINANCE_CORRECTIONS_ENABLED && FINANCE_PAYMENTS_ENABLED);
  const payload = await postJSON(`${ROOT}payments/${pathId(paymentId)}/reversal/`, reverseInput(input));
  try {
    const row = record(payload);
    const payment = parsePaymentEntry(row.payment);
    const obligation = parseFigures(record(row.obligation));
    const recordAction = parseRecordAction(record(row.actions).record_payment);
    if (payment.payment_id !== paymentId || payment.validity !== 'reversed' || obligation.obligation_id === null) throw invalid();
    return { replayed: bool(row.replayed), payment, obligation, record_payment: recordAction };
  } catch {
    throw new ApiError('The reversal could not be confirmed.', 0, 'outcome_unknown', {}, { outcomeUnknown: true });
  }
}

/** FIN-06: reverse one expense or other-revenue entry (the original stays as recorded; never auto-retried). */
export async function reverseLedgerEntry(kind: LedgerKind, entryId: number, input: ReverseInput): Promise<RecordLedgerResult> {
  gate(FINANCE_CORRECTIONS_ENABLED && (kind === 'expense' ? FINANCE_EXPENSES_ENABLED : FINANCE_REVENUE_ENABLED));
  const route = kind === 'expense' ? 'expenses' : 'revenue';
  const payload = await postJSON(`${ROOT}${route}/${pathId(entryId)}/reversal/`, reverseInput(input));
  try {
    const row = record(payload);
    const entry = parseLedgerEntry(row.entry, kind);
    if (entry.entry_id !== entryId || entry.validity.status !== 'reversed') throw invalid();
    return { replayed: bool(row.replayed), entry };
  } catch {
    throw new ApiError('The reversal could not be confirmed.', 0, 'outcome_unknown', {}, { outcomeUnknown: true });
  }
}

/** FIN-06: the SSG Advisor's read-only, redacted transaction summaries for one ledger. */
export async function monitorTransactions(semesterId: number, filters: MonitorFilters) {
  gate(FINANCE_CORRECTIONS_ENABLED);
  const page = filters.page ?? 1;
  if (!MONITOR_KINDS.includes(filters.kind) || !isId(page) || page > 2000 || (filters.date_from && !DATE.test(filters.date_from))
      || (filters.date_to && !DATE.test(filters.date_to))) throw invalid();
  const query = new URLSearchParams({ kind: filters.kind });
  if (filters.date_from) query.set('date_from', filters.date_from);
  if (filters.date_to) query.set('date_to', filters.date_to);
  if (page > 1) query.set('page', String(page));
  return parseMonitorPage(await getJSON(`${ROOT}monitoring/transactions/${pathId(semesterId)}/?${query}`), semesterId,
    filters.kind, page);
}

/** One private evidence file (authorized Treasurer ledger reads; never a public URL). */
export async function getEvidence(evidence: EvidenceSummary): Promise<Blob> {
  gate(FINANCE_EXPENSES_ENABLED || FINANCE_REVENUE_ENABLED);
  let response: Response;
  try {
    response = await fetch(`${ROOT}evidence/${pathId(evidence.evidence_id)}/`, {
      credentials: 'same-origin', cache: 'no-store', headers: { Accept: evidence.content_type }, signal: timeoutSignal(30_000),
    });
  } catch {
    throw new ApiError('The evidence file could not be loaded.', 0, 'network_error');
  }
  const blob = response.ok ? await response.blob() : null;
  if (!blob || blob.type !== evidence.content_type || blob.size !== evidence.byte_size) {
    throw new ApiError('The evidence file could not be loaded.', response.status, 'evidence_unavailable');
  }
  return blob;
}

const CONFLICTS: Record<string, string> = {
  stale_version: 'Another Treasurer changed the collection settings. Close this dialog and reload before trying again.',
  no_change: 'The collection start date is already set to this value.',
  period_closed: 'Closed semesters keep their collection settings. Outstanding fees remain collectible.',
  period_archived: 'Archived semesters are protected from ordinary changes.',
  collection_not_open: 'Collection is not open for this semester.',
  already_settled: 'This fee is already fully paid. Reload the list to see the current balance.',
  balance_changed: 'The balance changed after you reviewed it, for example because another Treasurer recorded a payment. Close this dialog and review the current balance.',
  receipt_number_taken: 'This receipt number has already been used. Enter a different one.',
  idempotency_conflict: 'This confirmation was already used for a different payment. Close this dialog and reload before trying again.',
  state_changed: 'The record changed. Close this dialog and reload before trying again.',
  period_not_open: 'This semester has not started. Choose an active, deactivated or closed semester.',
  already_reversed: 'This transaction has already been reversed. Close this dialog and reload to see the reversal.',
  already_corrected: 'A corrected entry has already been recorded for this reversal. Close this dialog and reload the list.',
};
/** 400 refusals the server identifies with one fixed "field_code" reason (the shared client keeps only reasons). */
export const INVALID_REASONS: Record<string, string> = {
  amount_invalid: 'Enter an amount greater than ₱0.00 with up to two decimal places.',
  amount_too_large: 'Enter an amount of at most ₱1,000,000.00.',
  description_required: 'Enter a description.', description_invalid: 'Enter a description of up to 300 characters.',
  category_invalid: 'Choose a category from the list.',
  expense_date_required: 'Enter the expense date.', expense_date_invalid: 'Enter a valid expense date.',
  expense_date_future: 'The expense date cannot be in the future.',
  expense_date_outside_period: 'Use a date within this school year.',
  source_required: 'Enter the source.', source_invalid: 'Enter a source of up to 120 characters.',
  revenue_date_required: 'Enter the date received.', revenue_date_invalid: 'Enter a valid date received.',
  revenue_date_future: 'The date received cannot be in the future.',
  revenue_date_outside_period: 'Use a date within this school year.',
  evidence_too_large: 'Use a file of at most 2 MB.', evidence_unsupported: 'Use a PNG or JPEG image or a PDF document.',
  evidence_corrupt: 'The file could not be read. Choose another file.',
  evidence_dimensions: 'Images must be 16 to 10,000 pixels on each side and at most 40 megapixels.',
  evidence_active_content: 'PDFs with scripts, attachments or automatic actions are not accepted. Save or scan the document as a plain PDF.',
  reason_required: 'Enter the reason for the reversal.',
  reason_invalid: 'Enter a reason of up to 500 characters.',
  corrects_reversal_id_invalid: 'The reversal could not be matched to this record. Close this dialog and reload the list.',
};
const DENIED: Record<string, string> = {
  treasurer_context_required: 'Switch to your Treasurer role to use financial management.',
  advisor_context_required: 'Switch to your SSG Advisor role to view financial monitoring.',
  student_context_required: 'Switch to your Student role to view your organizational fee.',
};

/** User-facing text for a failed request. The shared client keeps only known field keys, so callers pass the
 * message for their own 400 (invalidText); it is used when the response carries no recognised field message. */
export function financeErrorText(error: unknown, invalidText = 'Check the details and try again.') {
  if (error instanceof ApiError) {
    if (error.outcomeUnknown) return 'The change could not be confirmed. Close this dialog and reload before trying again.';
    if (error.status === 409 && Object.hasOwn(CONFLICTS, error.reasonCode)) return CONFLICTS[error.reasonCode];
    if (error.status === 400) {
      return INVALID_REASONS[error.reasonCode] ?? Object.values(error.fields)[0]?.[0] ?? invalidText;
    }
    if (error.status === 401) return 'Your session ended. Sign in again to continue.';
    if (error.status === 403) {
      return DENIED[error.reasonCode] ?? 'You cannot use this financial feature in this session. Refresh the page and check your access.';
    }
    if (error.status === 404) return 'The requested financial record is unavailable.';
    if (error.status === 503) return 'Financial management is unavailable.';
    if (error.status === 429) return 'Too many requests. Wait a minute and try again.';
  }
  return 'The request could not be completed. Check your connection and try again.';
}
