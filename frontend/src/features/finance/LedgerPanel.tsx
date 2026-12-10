/** WF-07 Transactions -> Expenses (FIN-04) and Transactions -> Revenue (FIN-05), eligible Treasurer context: the
 * semester's entries, newest business date first, from the append-only ledger. Search (reference, description, source,
 * recording Treasurer), expense category and date filters and pagination run on the server; each entry opens its
 * details and private evidence. Recording is direct (no routine approval). FIN-06: reversed entries stay listed and
 * marked and are not counted; an authorized Treasurer reverses an entry from its details and may then record the
 * corrected entry. Django authorizes every request. */
import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import DashboardSearchField from '../../components/dashboard/DashboardSearchField';
import { DataTable, FailureText, NoticeBlock, Pager } from '../academic/config/configUi';
import type { Notice } from '../academic/config/configUi';
import { fieldClass, formatDate, primaryButton, secondaryButton } from '../academic/academicStyles';
import { EXPENSE_CATEGORIES, financeErrorText, listExpenses, listRevenue } from './financialOperationsApi';
import type {
  ExpenseCategory, FinancePeriod, LedgerEntry, LedgerFilters, LedgerKind, LedgerPage, LedgerRecording,
} from './financialOperationsApi';
import { accountName, formatPeso } from './financeFormat';
import LedgerEntryDialog from './LedgerEntryDialog';
import RecordLedgerDialog from './RecordLedgerDialog';
import type { LedgerCorrection } from './RecordLedgerDialog';
import ReverseDialog from './ReverseDialog';
import type { ReverseOutcome } from './ReverseDialog';
import { ValidityBadge } from './financeUi';

const TEXT = {
  expense: { title: 'Expenses', one: 'expense', many: 'expenses', record: 'Record expense', recorded: 'Expense',
    intro: 'Expenses recorded for', search: 'Reference, description or recorded by',
    empty: 'No expenses have been recorded for this semester yet.', none: 'No expenses match these filters.' },
  revenue: { title: 'Revenue', one: 'revenue entry', many: 'revenue entries', record: 'Record revenue', recorded: 'Revenue',
    intro: 'Other revenue (not organizational fees) recorded for', search: 'Reference, source, description or recorded by',
    empty: 'No other revenue has been recorded for this semester yet.', none: 'No revenue entries match these filters.' },
} as const;

function recordingText(kind: LedgerKind, recording: LedgerRecording): string {
  if (recording.reason === 'period_archived') return 'This semester is archived. Its financial records are protected from ordinary changes.';
  if (recording.reason === 'period_not_open') return `This semester has not started. ${TEXT[kind].title} can be recorded once it is active.`;
  return `Your current role context can view ${TEXT[kind].many} but cannot record them.`;
}

function load(kind: LedgerKind, semesterId: number, filters: LedgerFilters) {
  if (kind === 'expense') return listExpenses(semesterId, filters);
  return listRevenue(semesterId, { q: filters.q, date_from: filters.date_from, date_to: filters.date_to, page: filters.page });
}

export default function LedgerPanel({ kind, period }: { kind: LedgerKind; period: FinancePeriod }) {
  const ids = useId();
  const text = TEXT[kind];
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<ExpenseCategory | ''>('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [filters, setFilters] = useState<LedgerFilters>({});
  const [formError, setFormError] = useState('');
  const [page, setPage] = useState(1);
  const [reload, setReload] = useState(0);
  const [result, setResult] = useState<{ key: string; data?: LedgerPage; failure?: string } | null>(null);
  const [lastGood, setLastGood] = useState<LedgerPage | null>(null);
  const [detail, setDetail] = useState<LedgerEntry | null>(null);
  const [recording, setRecording] = useState(false);
  const [reversing, setReversing] = useState<LedgerEntry | null>(null);
  const [correcting, setCorrecting] = useState<LedgerCorrection | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const trigger = useRef<HTMLButtonElement | null>(null);
  const key = JSON.stringify([kind, period.semester_id, filters, page, reload]);
  useEffect(() => {
    let cancelled = false;
    load(kind, period.semester_id, { ...filters, page }).then((data) => {
      if (!cancelled) { setResult({ key, data }); setLastGood(data); }
    }).catch((error: unknown) => {
      if (!cancelled) setResult({ key, failure: financeErrorText(error, 'Check the search text and dates, then try again.') });
    });
    return () => { cancelled = true; };
  }, [kind, period.semester_id, filters, page, key]);
  const current = result?.key === key ? result : null;
  const shown = current?.data ?? lastGood;

  function apply(event: FormEvent) {
    event.preventDefault();
    if (from && to && from > to) { setFormError('The end date must be on or after the start date.'); return; }
    setFormError(''); setPage(1);
    setFilters({ q: query.trim() || undefined, category: (kind === 'expense' && category) || undefined,
      date_from: from || undefined, date_to: to || undefined });
  }

  function clear() {
    setQuery(''); setCategory(''); setFrom(''); setTo(''); setFormError(''); setPage(1); setFilters({});
  }

  function restoreFocus() {
    const target = trigger.current;
    trigger.current = null;
    requestAnimationFrame(() => { if (target?.isConnected) target.focus(); });
  }

  function recorded(entry: LedgerEntry) {
    setRecording(false); setCorrecting(null);
    setNotice({ kind: 'success', text: `${text.recorded} ${entry.reference} recorded: ${formatPeso(entry.amount)}.` });
    setPage(1); setReload((v) => v + 1);
    setDetail(entry);
  }

  function reversed(outcome: ReverseOutcome) {
    if (outcome.kind === 'payment') return;
    const validity = outcome.result.entry.validity;
    const reference = validity.status === 'reversed' ? validity.reversal.reference : '';
    setNotice({ kind: 'success', text: `${text.recorded} ${outcome.result.entry.reference} reversed (reversal ${reference}).` });
    setReload((v) => v + 1);
  }

  function correctionOf(entry: LedgerEntry): LedgerCorrection | null {
    return entry.validity.status === 'reversed'
      ? { reversal_id: entry.validity.reversal.reversal_id, reversal_reference: entry.validity.reversal.reference, original: entry }
      : null;
  }

  const filtered = !!(filters.q || filters.category || filters.date_from || filters.date_to);
  const reversedCount = shown ? shown.total - shown.valid_count : 0;
  const detailColumn = kind === 'expense'
    ? { header: 'Category', cell: (row: LedgerEntry) => row.category_label }
    : { header: 'Source', cell: (row: LedgerEntry) => <span className="line-clamp-2 break-words">{row.source}</span> };
  return <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label={text.title}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div>
        <h2 className="dashboard-heading type-section">{text.title}</h2>
        <p className="dashboard-muted text-sm">{text.intro} {period.label}, S.Y. <span className="type-period">{period.school_year_label}</span>, newest date first.</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={secondaryButton} onClick={() => setReload((v) => v + 1)} disabled={!current}>Reload</button>
        {shown?.recording.available && <button type="button" className={primaryButton} onClick={(event) => {
          trigger.current = event.currentTarget; setNotice(null); setRecording(true);
        }}>{text.record}</button>}
      </div>
    </div>
    {shown && !shown.recording.available && <p className="dashboard-muted text-sm">{recordingText(kind, shown.recording)}</p>}
    <NoticeBlock notice={notice} />
    <form className={kind === 'expense'
      ? 'grid gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] xl:grid-cols-[minmax(0,2fr)_minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1fr)_auto]'
      : 'grid gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)_auto]'}
      onSubmit={apply} role="search" aria-label={`Find ${text.many}`} noValidate>
      <div className="dashboard-field-label min-w-0"><label htmlFor={`${ids}-q`}>{text.search}</label>
        <DashboardSearchField id={`${ids}-q`} value={query} maxLength={60} onChange={(event) => setQuery(event.target.value)} />
      </div>
      {kind === 'expense' && <div className="dashboard-field-label min-w-0"><label htmlFor={`${ids}-category`}>Category</label>
        <select id={`${ids}-category`} className={fieldClass} value={category}
          onChange={(event) => setCategory(event.target.value as ExpenseCategory | '')}>
          <option value="">All categories</option>
          {EXPENSE_CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
        </select>
      </div>}
      <div className="dashboard-field-label min-w-0"><label htmlFor={`${ids}-from`}>From</label>
        <input id={`${ids}-from`} type="date" className={fieldClass} value={from} onChange={(event) => setFrom(event.target.value)} />
      </div>
      <div className="dashboard-field-label min-w-0"><label htmlFor={`${ids}-to`}>To</label>
        <input id={`${ids}-to`} type="date" className={fieldClass} value={to} onChange={(event) => setTo(event.target.value)} />
      </div>
      <div className="flex items-end gap-2">
        <button type="submit" className={primaryButton}>Search</button>
        {filtered && <button type="button" className={secondaryButton} onClick={clear}>Clear</button>}
      </div>
    </form>
    <FailureText text={formError} />
    {shown && <p className="dashboard-heading text-sm">
      {shown.total} {shown.total === 1 ? text.one : text.many}{filtered ? ' match' : ''}
      {reversedCount > 0 ? ` (${reversedCount} reversed, not counted)` : ''} · total{' '}
      <span className="type-money font-semibold">{formatPeso(shown.total_amount)}</span></p>}
    {!current && !shown && <p role="status" className="dashboard-muted text-sm">Loading {text.many}…</p>}
    {!current && shown && <p role="status" className="sr-only">Loading {text.many}…</p>}
    {current?.failure && <div className="space-y-2"><FailureText text={current.failure} />
      <button type="button" className={secondaryButton} onClick={() => setReload((v) => v + 1)}>Try again</button></div>}
    {shown && !current?.failure && (shown.results.length ? <>
      <DataTable<LedgerEntry> caption={`${text.title}, ${period.label} S.Y. ${period.school_year_label}`}
        rows={shown.results} keyOf={(row) => row.entry_id} dimmed={!current} columns={[
          { header: 'Date', cell: (row) => <time dateTime={row.date}>{formatDate(row.date)}</time> },
          { header: 'Reference', cell: (row) => <span className="type-code">{row.reference}</span>, key: true },
          detailColumn,
          { header: 'Description', cell: (row) => <span className="line-clamp-2 break-words">{row.description}</span> },
          { header: 'Amount', cell: (row) => <span className="type-money">{formatPeso(row.amount)}</span> },
          { header: 'Status', cell: (row) => <><ValidityBadge validity={row.validity.status} />
            {row.validity.status === 'reversed' && <span className="dashboard-muted type-code block text-xs">{row.validity.reversal.reference}</span>}
            {row.corrects && <span className="dashboard-muted block text-xs">Corrects <span className="type-code">{row.corrects.original_reference}</span></span>}</> },
          { header: 'Recorded by', cell: (row) => accountName(row.recorded_by) },
          { header: 'Evidence', cell: (row) => row.evidence ? (row.evidence.file_type === 'pdf' ? 'PDF' : 'Image') : '—' },
        ]} actions={(row) => <button type="button" className={secondaryButton} aria-label={`Details of ${text.one} ${row.reference}`}
          onClick={(event) => { trigger.current = event.currentTarget; setDetail(row); }}>Details</button>} />
      <Pager label={text.title} page={shown.page} total={shown.total} loading={!current} onPage={setPage}
        hasNext={shown.page < 2000 && shown.page * shown.page_size < shown.total} />
    </> : <p className="dashboard-muted rounded-xl border border-dashed p-4 text-center text-sm">
      {filtered ? text.none : text.empty}</p>)}
    {(recording || correcting) && <RecordLedgerDialog kind={kind} period={period}
      canAttach={shown?.recording.can_attach_evidence ?? false} corrects={correcting ?? undefined}
      onRecorded={recorded} onClose={(changed) => {
        setRecording(false); setCorrecting(null); if (changed) setReload((v) => v + 1); restoreFocus();
      }} />}
    {detail && <LedgerEntryDialog entry={detail} correction={shown?.correction ?? null} canRecord={!!shown?.recording.available}
      onReverse={(entry) => { setDetail(null); setNotice(null); setReversing(entry); }}
      onCorrect={(entry) => { setDetail(null); setNotice(null); setCorrecting(correctionOf(entry)); }}
      onClose={() => { setDetail(null); restoreFocus(); }} />}
    {reversing && <ReverseDialog target={{ kind, entry: reversing }} canRecordLedger={!!shown?.recording.available}
      onReversed={reversed}
      onCorrect={(outcome) => {
        setReversing(null);
        if (outcome.kind !== 'payment') setCorrecting(correctionOf(outcome.result.entry));
      }}
      onClose={(changed) => { setReversing(null); if (changed) setReload((v) => v + 1); restoreFocus(); }} />}
  </section>;
}
