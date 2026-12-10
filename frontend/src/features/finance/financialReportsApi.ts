/** WF-07 FIN-08 financial reports client: /api/v1/finance/operations/reports/ (read only).
 *
 * Reports are generated on request and never stored. Amounts stay exact decimal strings (net cash inflow may be
 * negative). Responses are parsed strictly: a report whose metadata, filters or totals do not match the request is
 * refused, and a redacted SSG Advisor report that carries any private field (student identity, receipt number, free
 * text, reason or account) is refused too. Django authorizes every request; nothing here is authority. */
import { ApiError, getJSON } from '../../api/client.ts';
import { financeErrorText } from './financialOperationsApi.ts';
import { FINANCE_REPORTS_ENABLED } from './financialOperationsConfig.ts';

export type Money = string;
export type ReportType = 'collection' | 'expenses' | 'revenue' | 'transactions' | 'summary' | 'student_history';
export const REPORT_TYPES: readonly ReportType[] = ['collection', 'expenses', 'revenue', 'transactions', 'summary', 'student_history'];
export type TransactionKind = 'all' | 'payments' | 'expenses' | 'revenue';
export type PaymentStatusFilter = 'unpaid' | 'partial' | 'paid' | 'missing';

export interface ReportFilters {
  semester_id?: number; school_year_id?: number; date_from?: string; date_to?: string; course_id?: number;
  section_id?: number; status?: PaymentStatusFilter; category?: string; kind?: TransactionKind; student_id?: number;
}
/** The filters each report accepts (the server refuses any other one). */
export const REPORT_FILTERS: Record<ReportType, readonly (keyof ReportFilters)[]> = {
  collection: ['semester_id', 'school_year_id', 'date_from', 'date_to', 'course_id', 'section_id', 'status'],
  expenses: ['semester_id', 'school_year_id', 'date_from', 'date_to', 'category'],
  revenue: ['semester_id', 'school_year_id', 'date_from', 'date_to'],
  transactions: ['semester_id', 'school_year_id', 'date_from', 'date_to', 'kind', 'category', 'course_id', 'section_id'],
  summary: ['semester_id', 'school_year_id', 'date_from', 'date_to'],
  student_history: ['semester_id', 'school_year_id', 'date_from', 'date_to', 'student_id'],
};

export interface PeriodRef {
  semester_id: number; label: string; status: string; school_year_id: number; school_year_label: string;
  start_date: string | null; end_date: string | null;
}
export interface ReportOptions {
  types: { type: ReportType; title: string }[];
  school_years: { school_year_id: number; label: string; semesters: PeriodRef[] }[];
  categories: { category: string; label: string }[];
  courses: { course_id: number; code: string; name: string }[];
  sections: { section_id: number; name: string; short_name: string; course_id: number }[];
  max_rows: number;
}
export interface PersonRef { account_id: number; ctug_id: string; full_name: string | null }
export interface Split { gross: Money; gross_count: number; reversed: Money; reversed_count: number; net: Money; net_count: number }
export interface Events { amount: Money; count: number }
export interface NetInflow { amount: Money; is_cash_on_hand: false }
export interface Position {
  total_obligations: Money; collected: Money; outstanding: Money; obligation_count: number; paid_count: number;
  partial_count: number; unpaid_count: number; zero_fee_count: number; participation_count: number;
  missing_obligation_count: number;
}
export interface Integrity { consistent: boolean; mismatch_count: number }
export interface SectionRef { section_id: number; name: string; short_name: string }

export interface CollectionGroup {
  semester_label: string; course_code: string; year_level: number; section: SectionRef | null; student_count: number;
  missing_obligation_count: number; paid_count: number; partial_count: number; unpaid_count: number;
  zero_fee_count: number; fee: Money; paid: Money; outstanding: Money; collected_in_range: Money | null;
}
export interface CollectionRow {
  student: PersonRef; semester_label: string; course_code: string; year_level: number; section: SectionRef | null;
  fee: Money | null; paid: Money | null; balance: Money | null; status: string; zero_fee: boolean;
  collected_in_range: Money | null;
}
export interface Reversal { reference: string; reversed_on: string; reason?: string; reversed_by?: string }
export interface EntryRow {
  reference: string; date: string; amount: Money; validity: 'valid' | 'reversed'; reversal: Reversal | null;
  category_label: string | null;
  /** Treasurer reports only. */
  description?: string; source?: string; recorded_by?: string; has_evidence?: boolean; corrects?: string | null;
}
export interface JournalRow {
  entry: 'transaction' | 'reversal'; kind: 'payment' | 'expense' | 'revenue'; reference: string; date: string;
  amount: Money; validity: 'valid' | 'reversed' | null; reversal_reference: string | null; original_reference: string | null;
  category_label: string | null;
  /** Treasurer reports only. */
  details?: string; receipt_number?: string | null; recorded_by?: string; corrects?: string | null;
}
export interface HistoryPayment {
  reference: string; date: string; amount: Money; receipt_number: string | null; processed_by: string;
  validity: 'valid' | 'reversed'; reversal: { reference: string; reversed_at: string; reason: string; reversed_by: string } | null;
  corrects: string | null;
}
export interface HistoryObligation {
  semester: PeriodRef; course_code: string; year_level: number; section: SectionRef | null; fee: Money | null;
  paid: Money | null; balance: Money | null; status: string; payments: HistoryPayment[];
}
export interface SummaryActivity { collections: Split; other_revenue: Split; expenses: Split; net_cash_inflow: NetInflow }
export interface SummaryPeriod extends SummaryActivity { semester: PeriodRef; position: Position }

interface ReportBase {
  title: string; redacted: boolean; mode: 'treasurer' | 'monitor';
  scope: { kind: 'semester' | 'school_year' | 'all_periods'; semester: PeriodRef | null;
    school_year: { school_year_id: number; label: string } | null };
  filters: {
    date_from: string | null; date_to: string | null; course: string | null; section: string | null;
    status: PaymentStatusFilter | null; category_label: string | null; kind: TransactionKind | null; student: PersonRef | null;
  };
  generated: { at: string; by: { full_name: string; ctug_id: string }; role: string };
  fingerprint: string; record_count: number;
}
export type Report = ReportBase & (
  | { type: 'collection'; position: Position; collections: Split; groups: CollectionGroup[]; records: CollectionRow[] | null; integrity: Integrity }
  | { type: 'expenses' | 'revenue'; entries: Split; reversal_events: Events; records: EntryRow[]; categories: Category[] | null }
  | { type: 'transactions'; activity: Partial<Record<'collections' | 'other_revenue' | 'expenses', Split & { reversal_events: Events }>>;
      records: JournalRow[]; net_cash_inflow: NetInflow | null }
  | { type: 'summary'; activity: SummaryActivity; reversal_events: { payments: Events; other_revenue: Events; expenses: Events };
      categories: Category[]; position: Position; periods: SummaryPeriod[]; integrity: Integrity }
  | { type: 'student_history'; position: Position; payments: Split; obligations: HistoryObligation[]; integrity: Integrity }
);
export interface Category { category: string; label: string; amount: Money; count: number }

const ROOT = '/api/v1/finance/operations/reports/';
const MAX_ID = 2_147_483_647;
const MAX_ROWS = 1500;
const invalid = () => new ApiError('Unexpected financial report response.', 0, 'invalid_response');
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const MONEY = /^\d{1,12}\.\d{2}$/;
const SIGNED_MONEY = /^-?\d{1,12}\.\d{2}$/;
const FINGERPRINT = /^[0-9a-f]{64}$/;
const REFERENCE = /^(?:FP|EX|RV|RP|RE|RR)-\d{8}-[0-9A-F]{8}$/;

const isId = (v: unknown): v is number => typeof v === 'number' && Number.isInteger(v) && v > 0 && v <= MAX_ID;
function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
}
function list<T>(value: unknown, parse: (entry: unknown) => T, max = MAX_ROWS): T[] {
  if (!Array.isArray(value) || value.length > max) throw invalid();
  return value.map(parse);
}
function count(v: unknown): number { if (typeof v !== 'number' || !Number.isSafeInteger(v) || v < 0) throw invalid(); return v; }
function money(v: unknown): Money { if (typeof v !== 'string' || !MONEY.test(v)) throw invalid(); return v; }
function optMoney(v: unknown): Money | null { return v === null ? null : money(v); }
function date(v: unknown): string { if (typeof v !== 'string' || !DATE.test(v)) throw invalid(); return v; }
function optDate(v: unknown): string | null { return v === null || v === undefined ? null : date(v); }
function text(v: unknown, max = 600): string { if (typeof v !== 'string' || v.length > max) throw invalid(); return v; }
function optText(v: unknown, max = 600): string | null { return v === null ? null : text(v, max); }
function bool(v: unknown): boolean { if (typeof v !== 'boolean') throw invalid(); return v; }
function reference(v: unknown): string { if (typeof v !== 'string' || !REFERENCE.test(v)) throw invalid(); return v; }
function optReference(v: unknown): string | null { return v === null ? null : reference(v); }
function oneOf<T extends string>(v: unknown, options: readonly T[]): T {
  if (typeof v !== 'string' || !options.includes(v as T)) throw invalid();
  return v as T;
}
/** Only the approved keys: a redacted row with anything more is refused. */
function onlyKeys(row: Record<string, unknown>, allowed: readonly string[]) {
  if (Object.keys(row).some((key) => !allowed.includes(key))) throw invalid();
}

function parsePeriod(value: unknown): PeriodRef {
  const row = record(value);
  if (!isId(row.semester_id) || !isId(row.school_year_id)) throw invalid();
  return { semester_id: row.semester_id, label: text(row.label, 40), status: text(row.status, 20),
    school_year_id: row.school_year_id, school_year_label: text(row.school_year_label, 20),
    start_date: optDate(row.start_date), end_date: optDate(row.end_date) };
}
function parsePerson(value: unknown): PersonRef {
  const row = record(value);
  if (!isId(row.account_id)) throw invalid();
  return { account_id: row.account_id, ctug_id: text(row.ctug_id, 40), full_name: optText(row.full_name, 200) };
}
function parseSection(value: unknown): SectionRef | null {
  if (value === null) return null;
  const row = record(value);
  if (!isId(row.section_id)) throw invalid();
  return { section_id: row.section_id, name: text(row.name, 40), short_name: text(row.short_name, 20) };
}
function parseSplit(value: unknown): Split {
  const row = record(value);
  const split = { gross: money(row.gross), gross_count: count(row.gross_count), reversed: money(row.reversed),
    reversed_count: count(row.reversed_count), net: money(row.net), net_count: count(row.net_count) };
  // Net = gross - reversed, exactly (centavos as integers; never binary floating point).
  if (cents(split.gross) - cents(split.reversed) !== cents(split.net) || split.gross_count - split.reversed_count !== split.net_count) {
    throw invalid();
  }
  return split;
}
function parseEvents(value: unknown): Events {
  const row = record(value);
  return { amount: money(row.amount), count: count(row.count) };
}
function parseInflow(value: unknown): NetInflow {
  const row = record(value);
  if (typeof row.amount !== 'string' || !SIGNED_MONEY.test(row.amount) || row.is_cash_on_hand !== false
      || row.basis !== 'collections_plus_revenue_minus_expenses') throw invalid();
  return { amount: row.amount, is_cash_on_hand: false };
}
function parsePosition(value: unknown): Position {
  const row = record(value);
  return { total_obligations: money(row.total_obligations), collected: money(row.collected), outstanding: money(row.outstanding),
    obligation_count: count(row.obligation_count), paid_count: count(row.paid_count), partial_count: count(row.partial_count),
    unpaid_count: count(row.unpaid_count), zero_fee_count: count(row.zero_fee_count),
    participation_count: count(row.participation_count), missing_obligation_count: count(row.missing_obligation_count) };
}
function parseIntegrity(value: unknown): Integrity {
  const row = record(value);
  return { consistent: bool(row.consistent), mismatch_count: count(row.mismatch_count) };
}
function parseCategory(value: unknown): Category {
  const row = record(value);
  return { category: text(row.category, 20), label: text(row.label, 40), amount: money(row.amount), count: count(row.count) };
}

/** Exact centavos of a money string (BigInt-free: at most 14 digits fits a safe integer). */
export function cents(value: Money): number {
  const negative = value.startsWith('-');
  const [whole, part] = value.replace('-', '').split('.');
  const total = Number(whole) * 100 + Number(part);
  return negative ? -total : total;
}

function parseReversal(value: unknown, redacted: boolean): Reversal | null {
  if (value === null) return null;
  const row = record(value);
  if (redacted) {
    onlyKeys(row, ['reference', 'reversed_on']);
    return { reference: reference(row.reference), reversed_on: date(row.reversed_on) };
  }
  return { reference: reference(row.reference), reversed_on: date(row.reversed_on), reason: text(row.reason, 500),
    reversed_by: text(row.reversed_by, 200) };
}

function parseEntry(value: unknown, kind: 'expenses' | 'revenue', redacted: boolean): EntryRow {
  const row = record(value);
  const expense = kind === 'expenses';
  if (redacted) onlyKeys(row, ['reference', 'date', 'amount', 'validity', 'reversal', ...(expense ? ['category', 'category_label'] : [])]);
  const validity = oneOf(row.validity, ['valid', 'reversed'] as const);
  const reversal = parseReversal(row.reversal, redacted);
  if ((validity === 'reversed') !== (reversal !== null)) throw invalid();
  const entry: EntryRow = { reference: reference(row.reference), date: date(row.date), amount: money(row.amount), validity, reversal,
    category_label: expense ? text(row.category_label, 40) : null };
  if (!redacted) {
    entry.description = text(row.description, 300);
    entry.recorded_by = text(row.recorded_by, 200);
    entry.has_evidence = bool(row.has_evidence);
    entry.corrects = optReference(row.corrects);
    if (!expense) entry.source = text(row.source, 120);
  }
  return entry;
}

const JOURNAL_KINDS = ['payment', 'expense', 'revenue'] as const;
function parseJournal(value: unknown, redacted: boolean): JournalRow {
  const row = record(value);
  if (redacted) {
    onlyKeys(row, ['entry', 'kind', 'reference', 'date', 'amount', 'validity', 'reversal_reference', 'original_reference',
      'category_label']);
  }
  const entry = oneOf(row.entry, ['transaction', 'reversal'] as const);
  const validity = entry === 'transaction' ? oneOf(row.validity, ['valid', 'reversed'] as const) : null;
  if (entry === 'reversal' && row.validity !== null) throw invalid();
  const result: JournalRow = { entry, kind: oneOf(row.kind, JOURNAL_KINDS), reference: reference(row.reference), date: date(row.date),
    amount: money(row.amount), validity, reversal_reference: optReference(row.reversal_reference),
    original_reference: optReference(row.original_reference), category_label: optText(row.category_label, 40) };
  if ((validity === 'reversed') !== (result.reversal_reference !== null)) throw invalid();
  if ((entry === 'reversal') !== (result.original_reference !== null)) throw invalid();
  if (!redacted) {
    result.details = text(row.details, 800);
    result.receipt_number = optText(row.receipt_number, 50);
    result.recorded_by = text(row.recorded_by, 200);
    result.corrects = optReference(row.corrects);
  }
  return result;
}

function parseCollectionGroup(value: unknown): CollectionGroup {
  const row = record(value);
  return { semester_label: text(row.semester_label, 80), course_code: text(row.course_code, 20), year_level: count(row.year_level),
    section: parseSection(row.section), student_count: count(row.student_count),
    missing_obligation_count: count(row.missing_obligation_count), paid_count: count(row.paid_count),
    partial_count: count(row.partial_count), unpaid_count: count(row.unpaid_count), zero_fee_count: count(row.zero_fee_count),
    fee: money(row.fee), paid: money(row.paid), outstanding: money(row.outstanding), collected_in_range: optMoney(row.collected_in_range) };
}
function parseCollectionRow(value: unknown): CollectionRow {
  const row = record(value);
  return { student: parsePerson(row.student), semester_label: text(row.semester_label, 80), course_code: text(row.course_code, 20),
    year_level: count(row.year_level), section: parseSection(row.section), fee: optMoney(row.fee), paid: optMoney(row.paid),
    balance: optMoney(row.balance), status: oneOf(row.status, ['Unpaid', 'Partial', 'Paid', 'missing_obligation'] as const),
    zero_fee: bool(row.zero_fee), collected_in_range: optMoney(row.collected_in_range) };
}
function parseHistoryObligation(value: unknown): HistoryObligation {
  const row = record(value);
  return { semester: parsePeriod(row.semester), course_code: text(row.course_code, 20), year_level: count(row.year_level),
    section: parseSection(row.section), fee: optMoney(row.fee), paid: optMoney(row.paid), balance: optMoney(row.balance),
    status: text(row.status, 30),
    payments: list(row.payments, (entry): HistoryPayment => {
      const p = record(entry);
      const validity = oneOf(p.validity, ['valid', 'reversed'] as const);
      let reversal: HistoryPayment['reversal'] = null;
      if (p.reversal !== null) {
        const r = record(p.reversal);
        reversal = { reference: reference(r.reference), reversed_at: text(r.reversed_at, 40), reason: text(r.reason, 500),
          reversed_by: text(r.reversed_by, 200) };
      }
      if ((validity === 'reversed') !== (reversal !== null)) throw invalid();
      return { reference: reference(p.reference), date: date(p.date), amount: money(p.amount),
        receipt_number: optText(p.receipt_number, 50), processed_by: text(p.processed_by, 200), validity, reversal,
        corrects: optReference(p.corrects) };
    }, 200) };
}

const STATUS = ['unpaid', 'partial', 'paid', 'missing'] as const;
const KINDS = ['all', 'payments', 'expenses', 'revenue'] as const;

export function parseReport(value: unknown, type: ReportType): Report {
  const row = record(value);
  const meta = record(row.report);
  const mode = oneOf(record(row.viewer).mode, ['treasurer', 'monitor'] as const);
  const redacted = bool(meta.redacted);
  if (meta.type !== type || redacted !== (mode === 'monitor') || meta.currency !== 'PHP'
      || (redacted && type === 'student_history')) throw invalid();
  const scope = record(row.scope);
  const filters = record(row.filters);
  const generated = record(row.generated);
  const by = record(generated.by);
  if (typeof row.fingerprint !== 'string' || !FINGERPRINT.test(row.fingerprint)) throw invalid();
  const course = filters.course === null ? null : text(record(filters.course).code, 20);
  const section = parseSection(filters.section);
  if (redacted && filters.student !== null) throw invalid();
  const base: ReportBase = {
    title: text(meta.title, 60), redacted, mode,
    scope: { kind: oneOf(scope.kind, ['semester', 'school_year', 'all_periods'] as const),
      semester: scope.semester === null ? null : parsePeriod(scope.semester),
      school_year: scope.school_year === null ? null : (() => {
        const y = record(scope.school_year);
        if (!isId(y.school_year_id)) throw invalid();
        return { school_year_id: y.school_year_id, label: text(y.label, 20) };
      })() },
    filters: { date_from: optDate(filters.date_from), date_to: optDate(filters.date_to), course, section: section?.name ?? null,
      status: filters.status === null ? null : oneOf(filters.status, STATUS),
      category_label: optText(filters.category_label, 40),
      kind: filters.kind === null ? null : oneOf(filters.kind, KINDS),
      student: filters.student === null ? null : parsePerson(filters.student) },
    generated: { at: text(generated.at, 40), by: { full_name: text(by.full_name, 200), ctug_id: text(by.ctug_id, 40) },
      role: oneOf(generated.role, ['Treasurer', 'SSG Advisor'] as const) },
    fingerprint: row.fingerprint, record_count: count(row.record_count),
  };
  if (Number.isNaN(Date.parse(base.generated.at))) throw invalid();
  if (type === 'collection') {
    const activity = record(row.activity);
    return { ...base, type, position: parsePosition(row.position), collections: parseSplit(activity.collections),
      groups: list(row.groups, parseCollectionGroup), integrity: parseIntegrity(row.integrity),
      records: redacted ? (row.records === null ? null : (() => { throw invalid(); })()) : list(row.records, parseCollectionRow) };
  }
  if (type === 'expenses' || type === 'revenue') {
    const activity = record(row.activity);
    return { ...base, type, entries: parseSplit(activity.entries), reversal_events: parseEvents(activity.reversal_events),
      records: list(row.records, (entry) => parseEntry(entry, type, redacted)),
      categories: type === 'expenses' ? list(row.categories, parseCategory, 10) : null };
  }
  if (type === 'transactions') {
    const activity = record(row.activity);
    const totals: Partial<Record<'collections' | 'other_revenue' | 'expenses', Split & { reversal_events: Events }>> = {};
    for (const key of ['collections', 'other_revenue', 'expenses'] as const) {
      if (activity[key] !== undefined) {
        totals[key] = { ...parseSplit(activity[key]), reversal_events: parseEvents(record(activity[key]).reversal_events) };
      }
    }
    if (!Object.keys(totals).length) throw invalid();
    return { ...base, type, activity: totals, records: list(row.records, (entry) => parseJournal(entry, redacted)),
      net_cash_inflow: row.net_cash_inflow === undefined ? null : parseInflow(row.net_cash_inflow) };
  }
  if (type === 'summary') {
    const activity = record(row.activity);
    const events = record(activity.reversal_events);
    const split = (source: Record<string, unknown>): SummaryActivity => ({ collections: parseSplit(source.collections),
      other_revenue: parseSplit(source.other_revenue), expenses: parseSplit(source.expenses),
      net_cash_inflow: parseInflow(source.net_cash_inflow) });
    return { ...base, type, activity: split(activity),
      reversal_events: { payments: parseEvents(events.payments), other_revenue: parseEvents(events.other_revenue),
        expenses: parseEvents(events.expenses) },
      categories: list(row.categories, parseCategory, 10), position: parsePosition(row.position),
      periods: list(row.periods, (entry) => {
        const p = record(entry);
        return { ...split(p), semester: parsePeriod(p.semester), position: parsePosition(p.position) };
      }, 10), integrity: parseIntegrity(row.integrity) };
  }
  const activity = record(row.activity);
  return { ...base, type: 'student_history', position: parsePosition(row.position), payments: parseSplit(activity.payments),
    obligations: list(row.obligations, parseHistoryObligation, 40), integrity: parseIntegrity(row.integrity) };
}

export function parseOptions(value: unknown): ReportOptions {
  const row = record(value);
  return {
    types: list(row.types, (entry) => {
      const t = record(entry);
      return { type: oneOf(t.type, REPORT_TYPES), title: text(t.title, 60) };
    }, 6),
    school_years: list(row.school_years, (entry) => {
      const y = record(entry);
      if (!isId(y.school_year_id)) throw invalid();
      return { school_year_id: y.school_year_id, label: text(y.label, 20), semesters: list(y.semesters, parsePeriod, 3) };
    }, 20),
    categories: list(row.categories, (entry) => {
      const c = record(entry);
      return { category: text(c.category, 20), label: text(c.label, 40) };
    }, 10),
    courses: list(row.courses, (entry) => {
      const c = record(entry);
      if (!isId(c.course_id)) throw invalid();
      return { course_id: c.course_id, code: text(c.code, 20), name: text(c.name, 150) };
    }, 200),
    sections: list(row.sections, (entry) => {
      const s = record(entry);
      const section = parseSection(s);
      if (!section || !isId(s.course_id)) throw invalid();
      return { ...section, course_id: s.course_id };
    }, 500),
    max_rows: count(row.max_rows),
  };
}

function gate() {
  if (!FINANCE_REPORTS_ENABLED) throw new ApiError('Financial reports are unavailable.', 503, 'feature_disabled');
}

/** The query string of one report: only the filters it accepts, each validated before sending. */
export function reportQuery(type: ReportType, filters: ReportFilters): URLSearchParams {
  const query = new URLSearchParams();
  for (const key of REPORT_FILTERS[type]) {
    const value = filters[key];
    if (value === undefined || value === '') continue;
    if (typeof value === 'number') {
      if (!isId(value)) throw invalid();
    } else if ((key === 'date_from' || key === 'date_to') && !DATE.test(value)) {
      throw invalid();
    }
    query.set(key, String(value));
  }
  return query;
}

export async function getReportOptions(scope: { semester_id?: number; school_year_id?: number } = {}): Promise<ReportOptions> {
  gate();
  const query = new URLSearchParams();
  if (scope.semester_id) query.set('semester_id', String(scope.semester_id));
  else if (scope.school_year_id) query.set('school_year_id', String(scope.school_year_id));
  return parseOptions(await getJSON(`${ROOT}options/${query.size ? `?${query}` : ''}`));
}

export async function searchReportStudents(q: string): Promise<PersonRef[]> {
  gate();
  const needle = q.trim();
  if (needle.length < 2 || needle.length > 60) throw invalid();
  return list(record(await getJSON(`${ROOT}students/?${new URLSearchParams({ q: needle })}`)).results, parsePerson, 20);
}

export async function generateReport(type: ReportType, filters: ReportFilters): Promise<Report> {
  gate();
  if (!REPORT_TYPES.includes(type)) throw invalid();
  const query = reportQuery(type, filters);
  return parseReport(await getJSON(`${ROOT}${type}/${query.size ? `?${query}` : ''}`), type);
}

const REPORT_INVALID: Record<string, string> = {
  report_too_many_rows: `This report has more than ${MAX_ROWS.toLocaleString('en-PH')} records. Narrow the period, dates or filters.`,
  semester_id_required: 'Choose a semester or a school year.',
  school_year_id_choose_one: 'Choose either a semester or a whole school year.',
  student_id_required: 'Choose a student.',
  student_id_invalid: 'Choose a student from the search results.',
  q_required: 'Enter at least 2 characters.',
  date_to_before_start: 'The end date must be on or after the start date.',
  date_to_range_too_long: 'Choose dates at most 400 days apart.',
};

export function reportErrorText(error: unknown): string {
  if (error instanceof ApiError && error.status === 400 && Object.hasOwn(REPORT_INVALID, error.reasonCode)) {
    return REPORT_INVALID[error.reasonCode];
  }
  if (error instanceof ApiError && error.code === 'invalid_response') {
    return 'The report could not be shown. Generate it again.';
  }
  return financeErrorText(error, 'Check the report filters and try again.');
}
