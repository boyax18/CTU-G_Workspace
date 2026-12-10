/** WF-07 FIN-01: financial overview and collection settings (Treasurer), read-only monitoring (SSG Advisor).
 * Semester-wide position is always current and unfiltered; the date filter scopes activity only. Metrics whose
 * source is not implemented yet are shown as "Not available yet", never as zero. With FIN-03 enabled, collections
 * and the daily collections chart come from the cash payment ledger. Django authorizes every request. */
import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { usePeriodSelection } from '../academic/config/configHooks';
import { ConfirmDialog, FailureText, NoticeBlock } from '../academic/config/configUi';
import { PeriodPicker } from '../academic/config/periodAndAssignments';
import { fieldClass, formatDate, primaryButton, secondaryButton } from '../academic/academicStyles';
import { financeErrorText, getFinancialOverview, listFinancePeriods, updateCollectionStart } from './financialOperationsApi';
import type { ActivityMetric, CollectionState, FinancePeriod, FinancialOverview, SettlementStatus } from './financialOperationsApi';
import { collectionSummary, DEPENDENCY_TEXT, formatPeso } from './financeFormat';
import DailyCollectionsChart from './DailyCollectionsChart';

interface Range { date_from?: string; date_to?: string }
const ORDER: SettlementStatus[] = ['Paid', 'Partial', 'Unpaid'];

function StatTile({ label, value, note }: { label: string; value: string; note?: string }) {
  return <div className="min-w-0 rounded-xl border p-3">
    <p className="dashboard-muted text-sm">{label}</p>
    <p className="dashboard-heading type-statistic mt-1">{value}</p>
    {note && <p className="dashboard-muted mt-1 text-xs">{note}</p>}
  </div>;
}

function MetricTile({ label, metric, note }: { label: string; metric: ActivityMetric; note?: string }) {
  if (metric.available) {
    return <StatTile label={label} value={formatPeso(metric.amount)}
      note={note ?? (metric.count === null ? undefined : `${metric.count} ${metric.count === 1 ? 'record' : 'records'}`)} />;
  }
  return <div className="min-w-0 rounded-xl border border-dashed p-3">
    <p className="dashboard-muted text-sm">{label}</p>
    <p className="dashboard-heading mt-1 font-semibold">Not available yet</p>
    <p className="dashboard-muted mt-1 text-xs">{DEPENDENCY_TEXT[metric.dependency] ?? 'Not recorded in Workspace yet.'}</p>
  </div>;
}

function ProgressMeter({ percent }: { percent: string | null }) {
  if (percent === null) {
    return <p className="dashboard-muted text-sm">No collection progress yet: this semester has no assessed fee amount.</p>;
  }
  const value = Math.min(100, Number(percent));  // display width only; the figure itself is the server's exact text
  return <div className="space-y-2">
    <p className="dashboard-heading"><span className="type-statistic">{percent}%</span>
      <span className="dashboard-muted text-sm"> of assessed fees collected</span></p>
    <div className="finance-meter" role="meter" aria-label="Collection progress" aria-valuemin={0} aria-valuemax={100}
      aria-valuenow={value} aria-valuetext={`${percent}%`}><span style={{ inlineSize: `${value}%` }} /></div>
  </div>;
}

function SettlementFigure({ overview }: { overview: FinancialOverview }) {
  const counts = Object.fromEntries(overview.settlement.map((row) => [row.status, row.count])) as Record<SettlementStatus, number>;
  const total = ORDER.reduce((sum, status) => sum + (counts[status] ?? 0), 0);
  const name = (status: SettlementStatus) => `${status}: ${counts[status] ?? 0} of ${total} ${total === 1 ? 'student' : 'students'}`;
  return <div className="space-y-3">
    {total === 0 ? <p className="dashboard-muted text-sm">No fee obligations have been assessed for this semester yet.</p>
      : <div className="finance-segments" role="img" aria-label={`Settlement status. ${ORDER.map(name).join('. ')}.`}>
        {ORDER.filter((status) => (counts[status] ?? 0) > 0).map((status) => {
          const share = (counts[status] / total) * 100;
          return <span key={status} className="finance-segment" data-status={status} title={name(status)}
            style={{ flexGrow: counts[status], flexBasis: 0 }}>{share >= 12 ? counts[status] : ''}</span>;
        })}
      </div>}
    <table className="w-full text-sm">
      <caption className="sr-only">Students by settlement status</caption>
      <thead className="sr-only"><tr><th scope="col">Status</th><th scope="col">Students</th></tr></thead>
      <tbody>{ORDER.map((status) => <tr key={status}>
        <th scope="row" className="dashboard-heading py-1 text-left font-normal">
          <span className="inline-flex items-center gap-2"><span className="finance-swatch" data-status={status} aria-hidden="true" />{status}</span>
        </th>
        <td className="dashboard-heading type-money py-1 text-right">{counts[status] ?? 0}</td>
      </tr>)}</tbody>
    </table>
    {overview.position.zero_fee_count > 0 && <p className="dashboard-muted text-xs">
      Paid includes {overview.position.zero_fee_count} {overview.position.zero_fee_count === 1 ? 'student' : 'students'} with a ₱0.00 fee, settled without a payment.</p>}
  </div>;
}

function schoolYearStart(period: FinancePeriod) {
  const year = Number(period.school_year_label.slice(0, 4));
  return Number.isInteger(year) && year > 1999 ? `${year}-01-01` : undefined;
}

function CollectionDialog({ period, collection, onClose, onSaved }: {
  period: FinancePeriod; collection: CollectionState; onClose: () => void; onSaved: (next: CollectionState) => void;
}) {
  const ids = useId();
  const [mode, setMode] = useState<'official' | 'custom'>(collection.adjusted_start_date ? 'custom' : 'official');
  const [value, setValue] = useState(collection.adjusted_start_date ?? collection.semester_start_date ?? '');
  const chosen = mode === 'official' ? null : value;
  const unchanged = chosen === collection.adjusted_start_date;
  return <ConfirmDialog title="Collection start date" confirmLabel="Save start date" busyLabel="Saving…"
    confirmDisabled={unchanged || (mode === 'custom' && !/^\d{4}-\d{2}-\d{2}$/.test(value))}
    errorText={(error) => financeErrorText(error, 'Enter a valid collection start date within this school year and semester.')}
    onClose={onClose} onDone={onClose}
    confirm={async () => {
      const result = await updateCollectionStart(period.semester_id, chosen, collection.setting_version);
      onSaved(result.collection);
    }}
    body={<fieldset className="min-w-0 space-y-3">
      <legend className="dashboard-muted text-sm">Choose when Treasurers may start collecting this semester’s organizational fee. The
        semester’s official dates and the approved fee do not change.</legend>
      <label className="dashboard-heading flex min-h-11 items-center gap-2">
        <input type="radio" name={`${ids}-mode`} checked={mode === 'official'} onChange={() => setMode('official')} />
        <span>Official semester start (<span className="type-code">{formatDate(period.start_date)}</span>)</span>
      </label>
      <label className="dashboard-heading flex min-h-11 items-center gap-2">
        <input type="radio" name={`${ids}-mode`} checked={mode === 'custom'} onChange={() => setMode('custom')} />
        <span>Another start date</span>
      </label>
      {mode === 'custom' && <div className="dashboard-field-label"><label htmlFor={`${ids}-date`}>Collection start date</label>
        <input id={`${ids}-date`} type="date" className={fieldClass} value={value} required
          min={schoolYearStart(period)} max={period.end_date ?? undefined} onChange={(event) => setValue(event.target.value)} />
      </div>}
      <p className="dashboard-muted text-xs">Every eligible Treasurer shares this setting. Changes are recorded with your account and role.</p>
    </fieldset>} />;
}

function OverviewBody({ period }: { period: FinancePeriod }) {
  const ids = useId();
  const [draft, setDraft] = useState<Range>({});
  const [range, setRange] = useState<Range>({});
  const [rangeError, setRangeError] = useState('');
  const [reload, setReload] = useState(0);
  const [result, setResult] = useState<{ key: string; data?: FinancialOverview; failure?: string } | null>(null);
  const [notice, setNotice] = useState('');
  const [editing, setEditing] = useState(false);
  const trigger = useRef<HTMLButtonElement | null>(null);
  const key = `${period.semester_id}:${range.date_from ?? ''}:${range.date_to ?? ''}:${reload}`;
  useEffect(() => {
    let cancelled = false;
    getFinancialOverview(period.semester_id, range).then((data) => {
      if (!cancelled) setResult({ key, data });
    }).catch((error: unknown) => {
      if (!cancelled) setResult({ key, failure: financeErrorText(error, 'Enter valid activity dates: the end date on or after the start date, within 400 days.') });
    });
    return () => { cancelled = true; };
  }, [period.semester_id, range, key]);
  const current = result?.key === key ? result : null;
  const data = current?.data;

  function applyRange(event: FormEvent) {
    event.preventDefault();
    if (draft.date_from && draft.date_to && draft.date_from > draft.date_to) {
      setRangeError('The end date must be on or after the start date.');
      return;
    }
    setRangeError(''); setRange({ ...draft });
  }

  function closeDialog() {
    setEditing(false);
    const target = trigger.current;
    trigger.current = null;
    requestAnimationFrame(() => { if (target?.isConnected) target.focus(); });
  }

  const filtered = !!(range.date_from || range.date_to);
  return <>
    <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label="Activity dates">
      <form className="flex flex-wrap items-end gap-3" onSubmit={applyRange} noValidate>
        <div className="dashboard-field-label"><label htmlFor={`${ids}-from`}>From</label>
          <input id={`${ids}-from`} type="date" className={fieldClass} value={draft.date_from ?? ''}
            onChange={(event) => setDraft((v) => ({ ...v, date_from: event.target.value || undefined }))} />
        </div>
        <div className="dashboard-field-label"><label htmlFor={`${ids}-to`}>To</label>
          <input id={`${ids}-to`} type="date" className={fieldClass} value={draft.date_to ?? ''}
            onChange={(event) => setDraft((v) => ({ ...v, date_to: event.target.value || undefined }))} />
        </div>
        <button type="submit" className={secondaryButton}>Apply dates</button>
        {filtered && <button type="button" className={secondaryButton} onClick={() => { setDraft({}); setRange({}); setRangeError(''); }}>
          Clear dates</button>}
      </form>
      <FailureText text={rangeError} />
      <p className="dashboard-muted text-xs">Dates filter activity only. The semester position below is always the current total.</p>
    </section>

    {!current && <p role="status" className="dashboard-muted text-sm">Loading financial overview…</p>}
    {current?.failure && <div className="space-y-2"><FailureText text={current.failure} />
      <button type="button" className={secondaryButton} onClick={() => setReload((v) => v + 1)}>Try again</button></div>}
    {data && <div className="finance-viz space-y-5">
      {data.mode === 'monitor' && <p className="dashboard-info rounded-xl border p-3 text-sm" role="note">
        Read-only monitoring. Treasurers manage collection settings and student fee records.</p>}

      <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label="Collection status">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="dashboard-heading type-section">Collection status</h2>
          {data.collection.can_edit && <button type="button" className={secondaryButton} onClick={(event) => {
            trigger.current = event.currentTarget; setNotice(''); setEditing(true);
          }}>Adjust start date</button>}
        </div>
        <NoticeBlock notice={notice ? { kind: 'success', text: notice } : null} />
        <p className="dashboard-heading">{collectionSummary(data.collection)}</p>
        <dl className="grid gap-2 text-sm sm:grid-cols-2">
          <div><dt className="dashboard-muted text-xs">Official semester start</dt>
            <dd className="dashboard-heading type-code">{formatDate(data.semester.start_date)}</dd></div>
          <div><dt className="dashboard-muted text-xs">Collection start in use</dt>
            <dd className="dashboard-heading"><span className="type-code">{formatDate(data.collection.effective_start_date)}</span>
              {' '}<span className="dashboard-muted">({data.collection.source === 'treasurer_adjusted' ? 'adjusted by a Treasurer' : 'official start'})</span></dd></div>
        </dl>
        {!data.collection.editable && data.collection.state !== 'archived' && data.mode === 'treasurer'
          && <p className="dashboard-muted text-xs">Closed semesters keep their collection settings.</p>}
      </section>

      <section className="dashboard-panel space-y-4 rounded-2xl border p-4 sm:p-5" aria-label="Semester position">
        <div>
          <h2 className="dashboard-heading type-section">Semester position</h2>
          <p className="dashboard-muted text-sm">Current totals for {data.semester.label}, S.Y. <span className="type-period">{data.semester.school_year_label}</span>.</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <StatTile label="Total fee obligations" value={formatPeso(data.position.total_obligations)}
            note={`${data.position.obligation_count} ${data.position.obligation_count === 1 ? 'student' : 'students'}`} />
          <StatTile label="Organizational fees collected" value={formatPeso(data.position.collected)}
            note={data.position.payment_recording.available ? undefined : 'Cash payment recording is not available yet.'} />
          <StatTile label="Outstanding fees" value={formatPeso(data.position.outstanding)} />
        </div>
        <ProgressMeter percent={data.position.collection_progress_percent} />
        {data.position.missing_obligation_count > 0 && <p role="alert" className="dashboard-error-block rounded-xl border p-3 text-sm">
          <span aria-hidden="true" className="mr-2 font-bold">!</span>
          {data.position.missing_obligation_count} finalized {data.position.missing_obligation_count === 1 ? 'enrollment has' : 'enrollments have'} no
          fee obligation. Report this inconsistency to the School Admin; it is not counted as a zero fee.</p>}
      </section>

      <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label="Settlement status">
        <h2 className="dashboard-heading type-section">Settlement status</h2>
        <SettlementFigure overview={data} />
      </section>

      <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label="Activity">
        <div>
          <h2 className="dashboard-heading type-section">Activity</h2>
          <p className="dashboard-muted text-sm">{filtered
            ? <>Recorded from <span className="type-code">{formatDate(data.filters.date_from)}</span> to <span className="type-code">{data.filters.date_to ? formatDate(data.filters.date_to) : 'today'}</span>.</>
            : 'Recorded so far this semester.'}</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <MetricTile label="Fees assessed" metric={data.activity.fees_assessed} />
          <MetricTile label="Organizational fees collected" metric={data.activity.organizational_fees_collected} />
          <MetricTile label="Other revenue" metric={data.activity.other_revenue} />
          <MetricTile label="Expenses" metric={data.activity.expenses} />
          <MetricTile label="Net cash inflow" metric={data.activity.net_cash_inflow}
            note="Collections plus other revenue minus expenses. Excludes opening balances; not cash on hand." />
        </div>
        {data.daily.available
          ? <div className="space-y-2"><h3 className="dashboard-heading font-semibold">Daily collections</h3>
            <DailyCollectionsChart days={data.daily.days} /></div>
          : <p className="dashboard-muted text-xs">A daily collection chart appears here once cash payment recording is enabled.</p>}
      </section>
      {editing && <CollectionDialog period={data.semester} collection={data.collection} onClose={closeDialog}
        onSaved={(next) => {
          setResult({ key, data: { ...data, collection: { ...next, can_edit: data.collection.can_edit } } });
          setNotice(next.source === 'treasurer_adjusted'
            ? `Collection start set to ${formatDate(next.effective_start_date)}.` : 'Collection now starts on the official semester start.');
        }} />}
    </div>}
  </>;
}

export default function FinancialOverviewPanel() {
  const period = usePeriodSelection(listFinancePeriods);
  const semester = period.semester as FinancePeriod | null;
  return <div className="space-y-5">
    <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label="Academic period">
      <h2 className="dashboard-heading type-section">Academic period</h2>
      {period.failure ? <div className="space-y-2"><FailureText text={financeErrorText(period.failure)} />
        <button type="button" className={primaryButton} onClick={period.retry}>Try again</button></div>
        : period.semesters?.length === 0 ? <p className="dashboard-muted text-sm">No academic periods exist yet.</p>
          : <PeriodPicker period={period} />}
    </section>
    {semester && <OverviewBody key={semester.semester_id} period={semester} />}
  </div>;
}
