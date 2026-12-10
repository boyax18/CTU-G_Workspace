/** WF-07 FIN-06 Transactions for the SSG Advisor (finance.monitoring.transactions.read): read-only, redacted summaries of
 * the semester's fee payments, expenses and other revenue. Each row shows only the kind, reference, business date,
 * amount and validity (with the reversal reference and date), and the category for expenses. No student identity,
 * receipt number, description, source, reason, evidence or account is shown, and nothing can be changed here. Date
 * filters and pagination run on the server; Django authorizes every request. */
import { useEffect, useId, useState } from 'react';
import type { FormEvent } from 'react';
import MiniFeatureTabs from '../../components/dashboard/MiniFeatureTabs.tsx';
import { DataTable, FailureText, Pager } from '../academic/config/configUi';
import { fieldClass, formatDate, primaryButton, secondaryButton } from '../academic/academicStyles';
import { financeErrorText, monitorTransactions } from './financialOperationsApi';
import type { FinancePeriod, MonitorEntry, MonitorKind, MonitorPage } from './financialOperationsApi';
import { formatPeso } from './financeFormat';
import { ValidityBadge } from './financeUi';
import { FINANCE_EXPENSES_ENABLED, FINANCE_PAYMENTS_ENABLED, FINANCE_REVENUE_ENABLED } from './financialOperationsConfig';

const KINDS: { id: MonitorKind; label: string; enabled: boolean; one: string; many: string }[] = [
  { id: 'payments', label: 'Organizational fees', enabled: FINANCE_PAYMENTS_ENABLED, one: 'payment', many: 'payments' },
  { id: 'expenses', label: 'Expenses', enabled: FINANCE_EXPENSES_ENABLED, one: 'expense', many: 'expenses' },
  { id: 'revenue', label: 'Revenue', enabled: FINANCE_REVENUE_ENABLED, one: 'revenue entry', many: 'revenue entries' },
];

function Summaries({ kind, period }: { kind: (typeof KINDS)[number]; period: FinancePeriod }) {
  const ids = useId();
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [range, setRange] = useState<{ date_from?: string; date_to?: string }>({});
  const [formError, setFormError] = useState('');
  const [page, setPage] = useState(1);
  const [reload, setReload] = useState(0);
  const [result, setResult] = useState<{ key: string; data?: MonitorPage; failure?: string } | null>(null);
  const [lastGood, setLastGood] = useState<MonitorPage | null>(null);
  const key = JSON.stringify([kind.id, period.semester_id, range, page, reload]);
  useEffect(() => {
    let cancelled = false;
    monitorTransactions(period.semester_id, { kind: kind.id, ...range, page }).then((data) => {
      if (!cancelled) { setResult({ key, data }); setLastGood(data); }
    }).catch((error: unknown) => {
      if (!cancelled) setResult({ key, failure: financeErrorText(error, 'Check the dates, then try again.') });
    });
    return () => { cancelled = true; };
  }, [kind.id, period.semester_id, range, page, key]);
  const current = result?.key === key ? result : null;
  const shown = current?.data ?? lastGood;

  function apply(event: FormEvent) {
    event.preventDefault();
    if (from && to && from > to) { setFormError('The end date must be on or after the start date.'); return; }
    setFormError(''); setPage(1);
    setRange({ date_from: from || undefined, date_to: to || undefined });
  }

  function clear() {
    setFrom(''); setTo(''); setFormError(''); setPage(1); setRange({});
  }

  const filtered = !!(range.date_from || range.date_to);
  const reversedCount = shown ? shown.total - shown.valid_count : 0;
  return <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label={`${kind.label} summaries`}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div>
        <h2 className="dashboard-heading type-section">{kind.label}</h2>
        <p className="dashboard-muted text-sm">Read-only monitoring summary for {period.label}, S.Y.{' '}
          <span className="type-period">{period.school_year_label}</span>, newest first. Student details, receipts, descriptions
          and evidence are not shown.</p>
      </div>
      <button type="button" className={secondaryButton} onClick={() => setReload((v) => v + 1)} disabled={!current}>Reload</button>
    </div>
    <form className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]" onSubmit={apply} role="search"
      aria-label={`Filter ${kind.many} by date`} noValidate>
      <div className="dashboard-field-label min-w-0"><label htmlFor={`${ids}-from`}>From</label>
        <input id={`${ids}-from`} type="date" className={fieldClass} value={from} onChange={(event) => setFrom(event.target.value)} />
      </div>
      <div className="dashboard-field-label min-w-0"><label htmlFor={`${ids}-to`}>To</label>
        <input id={`${ids}-to`} type="date" className={fieldClass} value={to} onChange={(event) => setTo(event.target.value)} />
      </div>
      <div className="flex items-end gap-2">
        <button type="submit" className={primaryButton}>Apply</button>
        {filtered && <button type="button" className={secondaryButton} onClick={clear}>Clear</button>}
      </div>
    </form>
    <FailureText text={formError} />
    {shown && <p className="dashboard-heading text-sm">
      {shown.total} {shown.total === 1 ? kind.one : kind.many}{reversedCount > 0 ? ` (${reversedCount} reversed, not counted)` : ''}
      {' '}· total <span className="type-money font-semibold">{formatPeso(shown.total_amount)}</span></p>}
    {!current && !shown && <p role="status" className="dashboard-muted text-sm">Loading {kind.many}…</p>}
    {!current && shown && <p role="status" className="sr-only">Loading {kind.many}…</p>}
    {current?.failure && <div className="space-y-2"><FailureText text={current.failure} />
      <button type="button" className={secondaryButton} onClick={() => setReload((v) => v + 1)}>Try again</button></div>}
    {shown && !current?.failure && (shown.results.length ? <>
      <DataTable<MonitorEntry> caption={`${kind.label} summaries, ${period.label} S.Y. ${period.school_year_label}`}
        rows={shown.results} keyOf={(row) => shown.results.indexOf(row)} dimmed={!current} columns={[
          { header: 'Date', cell: (row) => <time dateTime={row.date}>{formatDate(row.date)}</time> },
          { header: 'Reference', cell: (row) => <span className="type-code">{row.reference}</span>, key: true },
          ...(kind.id === 'expenses' ? [{ header: 'Category', cell: (row: MonitorEntry) => row.category_label }] : []),
          { header: 'Amount', cell: (row) => <span className="type-money">{formatPeso(row.amount)}</span> },
          { header: 'Validity', cell: (row) => <><ValidityBadge validity={row.validity} />
            {row.reversal && <span className="dashboard-muted block text-xs"><span className="type-code">{row.reversal.reference}</span>,{' '}
              <time dateTime={row.reversal.reversed_on}>{formatDate(row.reversal.reversed_on)}</time></span>}</> },
        ]} />
      <Pager label={`${kind.label} summaries`} page={shown.page} total={shown.total} loading={!current} onPage={setPage}
        hasNext={shown.page < 2000 && shown.page * shown.page_size < shown.total} />
    </> : <p className="dashboard-muted rounded-xl border border-dashed p-4 text-center text-sm">
      {filtered ? `No ${kind.many} in these dates.` : `No ${kind.many} have been recorded for this semester yet.`}</p>)}
  </section>;
}

export default function MonitorTransactionsPanel({ period }: { period: FinancePeriod }) {
  const ids = useId();
  const kinds = KINDS.filter((kind) => kind.enabled);
  const [selected, setSelected] = useState<MonitorKind | null>(null);
  const active = kinds.find((kind) => kind.id === selected) ?? kinds[0];
  if (!active) return <p className="dashboard-muted text-sm">No transaction ledger is available to monitor.</p>;
  return <div className="space-y-3">
    {kinds.length > 1 && <MiniFeatureTabs label="Transaction ledgers" idBase={`${ids}-kind`} tabs={kinds}
      selected={active.id} onSelect={setSelected} />}
    <div role={kinds.length > 1 ? 'tabpanel' : undefined} id={`${ids}-kind-panel`}
      aria-labelledby={kinds.length > 1 ? `${ids}-kind-tab-${active.id}` : undefined}>
      <Summaries key={active.id} kind={active} period={period} />
    </div>
  </div>;
}
