/** WF-07 FIN-02/FIN-03: enrolled students and their fee obligations (eligible Treasurer context).
 * The list is the finalized semester enrollment itself (no second roster). Search, filters and pagination run on
 * the server. With FIN-03 enabled, an eligible Treasurer records cash payments from a row; the receipt opens as soon
 * as the server confirms the payment, and each payment in the history links to its receipt. */
import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import DashboardSearchField from '../../components/dashboard/DashboardSearchField';
import { usePeriodSelection } from '../academic/config/configHooks';
import { DataTable, DetailsDialog, FailureText, Pager } from '../academic/config/configUi';
import { PeriodPicker } from '../academic/config/periodAndAssignments';
import { fieldClass, formatDate, formatDateTime, primaryButton, secondaryButton } from '../academic/academicStyles';
import { financeErrorText, getObligationDetail, listEnrolledStudents, listFinancePeriods } from './financialOperationsApi';
import type { EnrolledStudent, EnrolledStudentsPage, FinancePeriod, ObligationDetail, PaymentEntry, Receipt, RecordPaymentResult,
  StudentFilters } from './financialOperationsApi';
import { accountName, collectionSummary, DEPENDENCY_TEXT, formatPeso, recordUnavailableText } from './financeFormat';
import { SettlementBadge, ValidityBadge } from './financeUi';
import ReceiptViewer from './ReceiptViewer';
import RecordPaymentDialog from './RecordPaymentDialog';

export type ReceiptView = { receiptId: number; initial?: Receipt; notice?: ReactNode };

/** The cash payments of one obligation, oldest first, each linked to its receipt. FIN-06: a reversed payment stays
 * listed with its reversal (it no longer counts); a corrected payment names the payment it replaces. */
export function PaymentList({ payments, onReceipt }: { payments: PaymentEntry[];
  onReceipt: (payment: PaymentEntry, trigger: HTMLButtonElement) => void }) {
  if (!payments.length) return <p className="dashboard-muted">No cash payments have been recorded for this fee.</p>;
  return <ol className="space-y-2" aria-label="Cash payments, oldest first">
    {payments.map((payment) => <li key={payment.payment_id} className="rounded-xl border p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="dashboard-heading font-semibold"><span className="type-money">{formatPeso(payment.amount)}</span>
          <span className="dashboard-muted text-xs font-normal"> · payment {payment.sequence} · Cash</span></p>
        <span className="flex flex-wrap gap-1"><SettlementBadge status={payment.status_after} />
          {payment.validity === 'reversed' && <ValidityBadge validity="reversed" />}</span>
      </div>
      <dl className="mt-2 grid gap-x-4 gap-y-1 text-xs sm:grid-cols-2">
        <div><dt className="dashboard-muted inline">Recorded: </dt><dd className="inline">
          <time dateTime={payment.recorded_at}>{formatDateTime(payment.recorded_at)}</time></dd></div>
        <div><dt className="dashboard-muted inline">Received by: </dt><dd className="inline">{accountName(payment.processed_by)}</dd></div>
        <div><dt className="dashboard-muted inline">Reference: </dt><dd className="type-code inline">{payment.reference}</dd></div>
        <div><dt className="dashboard-muted inline">Balance after: </dt><dd className="type-money inline">{formatPeso(payment.balance_after)}</dd></div>
        <div><dt className="dashboard-muted inline">Receipt No.: </dt><dd className="type-code inline">{payment.receipt?.receipt_number ?? '—'}</dd></div>
        <div><dt className="dashboard-muted inline">Validity: </dt><dd className="inline">
          {payment.reversal ? <>Reversed (<span className="type-code">{payment.reversal.reference}</span>,{' '}
            <time dateTime={payment.reversal.reversed_at}>{formatDateTime(payment.reversal.reversed_at)}</time>)</> : 'Valid'}</dd></div>
        {payment.reversal && <div className="sm:col-span-2"><dt className="dashboard-muted inline">Reversal reason: </dt>
          <dd className="inline break-words">{payment.reversal.reason}</dd></div>}
        {payment.reversal?.replacement && <div><dt className="dashboard-muted inline">Corrected by: </dt>
          <dd className="type-code inline">{payment.reversal.replacement.reference}</dd></div>}
        {payment.corrects && <div><dt className="dashboard-muted inline">Corrects: </dt>
          <dd className="type-code inline">{payment.corrects.original_reference}</dd></div>}
      </dl>
      {payment.receipt && <button type="button" className={`${secondaryButton} mt-2`}
        aria-label={`Preview receipt ${payment.receipt.receipt_number}`}
        onClick={(event) => onReceipt(payment, event.currentTarget)}>Preview receipt</button>}
    </li>)}
  </ol>;
}

type StatusFilter = NonNullable<StudentFilters['status']> | '';
const STATUS_OPTIONS: { value: StatusFilter; label: string }[] = [
  { value: '', label: 'All statuses' }, { value: 'unpaid', label: 'Unpaid' }, { value: 'partial', label: 'Partial' },
  { value: 'paid', label: 'Paid' }, { value: 'missing', label: 'No fee obligation' },
];

function PaymentHistoryDialog({ obligationId, onClose }: { obligationId: number; onClose: () => void }) {
  const [retry, setRetry] = useState(0);
  const [result, setResult] = useState<{ key: number; data?: ObligationDetail; failure?: string } | null>(null);
  const [receipt, setReceipt] = useState<number | null>(null);
  useEffect(() => {
    let cancelled = false;
    getObligationDetail(obligationId).then((data) => { if (!cancelled) setResult({ key: retry, data }); })
      .catch((error: unknown) => { if (!cancelled) setResult({ key: retry, failure: financeErrorText(error) }); });
    return () => { cancelled = true; };
  }, [obligationId, retry]);
  const current = result?.key === retry ? result : null;
  const data = current?.data;
  const rows = data ? [
    { label: 'Student', value: accountName(data.student) },
    { label: 'CTU-G ID', value: <span className="type-id">{data.student.ctug_id}</span> },
    { label: 'Class section', value: data.section?.name ?? `${data.course_code} · Year ${data.year_level} (no section)` },
    { label: 'Academic period', value: <span className="type-period">{data.semester.label}, S.Y. {data.semester.school_year_label}</span> },
    { label: 'Assessed fee', value: <><span className="type-money">{formatPeso(data.fee)}</span>
      <span className="dashboard-muted text-xs"> · approved fee revision {data.fee_revision_number}</span></> },
    { label: 'Amount paid', value: <span className="type-money">{formatPeso(data.paid)}</span> },
    { label: 'Balance', value: <span className="type-money">{formatPeso(data.balance)}</span> },
    { label: 'Status', value: <SettlementBadge status={data.status} zeroFee={data.zero_fee} /> },
    { label: 'Assessed on', value: <time dateTime={data.assessed_at}>{formatDateTime(data.assessed_at)}</time> },
    { label: 'Settled on', value: data.settled_at ? <time dateTime={data.settled_at}>{formatDateTime(data.settled_at)}</time> : 'Not settled' },
  ] : [];
  return <DetailsDialog title="Payment history" rows={rows} onClose={onClose}>
    {!current && <p role="status" className="dashboard-muted text-sm">Loading payment history…</p>}
    {current?.failure && <div className="space-y-2"><FailureText text={current.failure} />
      <button type="button" className={secondaryButton} onClick={() => setRetry((v) => v + 1)}>Try again</button></div>}
    {data && <div className="mt-4 space-y-2 text-sm">
      {data.settled_without_payment && <p className="dashboard-success rounded-xl border p-3">
        The approved fee for this semester is ₱0.00. It is settled without a payment.</p>}
      <h3 className="dashboard-heading font-semibold">Cash payments</h3>
      {data.payment_history.available
        ? <PaymentList payments={data.payment_history.results} onReceipt={(payment) => setReceipt(payment.receipt?.receipt_id ?? null)} />
        : <p className="dashboard-muted">Payment records are not available yet. {DEPENDENCY_TEXT[data.payment_history.dependency] ?? ''} Each
          payment will list its reference, amount, method, processing Treasurer, time, receipt and validity.</p>}
    </div>}
    {receipt !== null && <ReceiptViewer receiptId={receipt} onClose={() => setReceipt(null)} />}
  </DetailsDialog>;
}

function StudentList({ period }: { period: FinancePeriod }) {
  const ids = useId();
  const [query, setQuery] = useState('');
  const [sectionId, setSectionId] = useState('');
  const [status, setStatus] = useState<StatusFilter>('');
  const [filters, setFilters] = useState<StudentFilters>({});
  const [page, setPage] = useState(1);
  const [reload, setReload] = useState(0);
  const [result, setResult] = useState<{ key: string; data?: EnrolledStudentsPage; failure?: string } | null>(null);
  const [lastGood, setLastGood] = useState<EnrolledStudentsPage | null>(null);
  const [history, setHistory] = useState<number | null>(null);
  const [recording, setRecording] = useState<EnrolledStudent | null>(null);
  const [receipt, setReceipt] = useState<ReceiptView | null>(null);
  const trigger = useRef<HTMLButtonElement | null>(null);
  const key = JSON.stringify([period.semester_id, filters, page, reload]);
  useEffect(() => {
    let cancelled = false;
    listEnrolledStudents(period.semester_id, { ...filters, page }).then((data) => {
      if (!cancelled) { setResult({ key, data }); setLastGood(data); }
    }).catch((error: unknown) => {
      if (!cancelled) setResult({ key, failure: financeErrorText(error, 'Check the search text and filters, then try again.') });
    });
    return () => { cancelled = true; };
  }, [period.semester_id, filters, page, key]);
  const current = result?.key === key ? result : null;
  const data = current?.data ?? null;
  const shown = data ?? lastGood;  // keep the previous page visible (dimmed) while the next one loads

  function apply(event: FormEvent) {
    event.preventDefault();
    setPage(1);
    setFilters({ q: query.trim() || undefined, section_id: sectionId ? Number(sectionId) : undefined, status: status || undefined });
  }

  function clear() {
    setQuery(''); setSectionId(''); setStatus(''); setPage(1); setFilters({});
  }

  function closeHistory() {
    setHistory(null);
    const target = trigger.current;
    trigger.current = null;
    requestAnimationFrame(() => { if (target?.isConnected) target.focus(); });
  }

  function closeRecording(changed: boolean) {
    setRecording(null);
    if (changed) setReload((v) => v + 1);
    closeHistory();
  }

  function recorded(outcome: RecordPaymentResult) {
    setRecording(null);
    setReload((v) => v + 1);
    const { payment, receipt: issued, signature } = outcome;
    setReceipt({ receiptId: issued.receipt_id, initial: issued, notice: <p role="status" className="dashboard-success rounded-xl border p-3 text-sm">
      <span aria-hidden="true" className="mr-2 font-bold">✓</span>
      {outcome.replayed ? 'This payment was already recorded. ' : 'Payment recorded. '}
      <span className="type-money">{formatPeso(payment.amount)}</span> cash from {issued.content.name}; balance now{' '}
      <span className="type-money">{formatPeso(payment.balance_after)}</span> ({payment.status_after}). Reference{' '}
      <span className="type-code">{payment.reference}</span>.
      {signature.requested && !signature.applied && ' Your signature could not be applied, so the receipt shows your printed name over an unsigned line.'}
    </p> });
  }

  const recordAction = shown?.actions.record_payment;
  const filtered = !!(filters.q || filters.section_id || filters.status);
  return <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label="Enrolled students">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="dashboard-heading type-section">Enrolled students</h2>
      <button type="button" className={secondaryButton} onClick={() => setReload((v) => v + 1)} disabled={!current}>Reload</button>
    </div>
    <form className="grid gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)_auto]" onSubmit={apply} role="search"
      aria-label="Find enrolled students">
      <div className="dashboard-field-label min-w-0"><label htmlFor={`${ids}-q`}>CTU-G ID, name, course or class section</label>
        <DashboardSearchField id={`${ids}-q`} value={query} maxLength={60} onChange={(event) => setQuery(event.target.value)} />
      </div>
      <div className="dashboard-field-label min-w-0"><label htmlFor={`${ids}-section`}>Class section</label>
        <select id={`${ids}-section`} className={fieldClass} value={sectionId} onChange={(event) => setSectionId(event.target.value)}>
          <option value="">All class sections</option>
          {(shown?.sections ?? []).map((section) => <option key={section.section_id} value={section.section_id}>{section.name}</option>)}
        </select>
      </div>
      <div className="dashboard-field-label min-w-0"><label htmlFor={`${ids}-status`}>Payment status</label>
        <select id={`${ids}-status`} className={fieldClass} value={status} onChange={(event) => setStatus(event.target.value as StatusFilter)}>
          {STATUS_OPTIONS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        </select>
      </div>
      <div className="flex items-end gap-2">
        <button type="submit" className={primaryButton}>Search</button>
        {filtered && <button type="button" className={secondaryButton} onClick={clear}>Clear</button>}
      </div>
    </form>
    {shown && <p className="dashboard-muted text-sm">{collectionSummary(shown.collection)}</p>}
    {recordAction && !recordAction.available && <p className="dashboard-muted text-xs" id={`${ids}-record-note`}>
      {recordUnavailableText(recordAction)}</p>}
    {!current && !shown && <p role="status" className="dashboard-muted text-sm">Loading enrolled students…</p>}
    {!current && shown && <p role="status" className="sr-only">Loading enrolled students…</p>}
    {current?.failure && <div className="space-y-2"><FailureText text={current.failure} />
      <button type="button" className={secondaryButton} onClick={() => setReload((v) => v + 1)}>Try again</button></div>}
    {shown && !current?.failure && (shown.results.length ? <>
      <DataTable<EnrolledStudent> caption={`Enrolled students, ${period.label} S.Y. ${period.school_year_label}`} rows={shown.results}
        keyOf={(row) => row.participation_id} dimmed={!current} columns={[
          { header: 'CTU-G ID', cell: (row) => <span className="type-id">{row.student.ctug_id}</span>, key: true },
          { header: 'Student name', cell: (row) => row.student.full_name ?? '—' },
          { header: 'Class section', cell: (row) => row.section?.name ?? `${row.course_code} · Year ${row.year_level}` },
          { header: 'Fee', cell: (row) => <span className="type-money">{formatPeso(row.fee)}</span> },
          { header: 'Amount paid', cell: (row) => <span className="type-money">{formatPeso(row.paid)}</span> },
          { header: 'Balance', cell: (row) => <span className="type-money">{formatPeso(row.balance)}</span> },
          { header: 'Status', cell: (row) => <SettlementBadge status={row.status} zeroFee={row.zero_fee} /> },
        ]} actions={(row) => <>
          {row.obligation_id !== null && <button type="button" className={secondaryButton}
            aria-label={`Payment history for ${row.student.ctug_id}`} onClick={(event) => {
              trigger.current = event.currentTarget; setHistory(row.obligation_id);
            }}>Payment history</button>}
          {recordAction?.available
            ? row.obligation_id !== null && row.balance !== null && row.balance !== '0.00' && <button type="button" className={primaryButton}
              aria-label={`Record payment for ${row.student.ctug_id}`} onClick={(event) => {
                trigger.current = event.currentTarget; setRecording(row);
              }}>Record payment</button>
            : <button type="button" className={secondaryButton} disabled aria-describedby={`${ids}-record-note`}
              aria-label={`Record payment for ${row.student.ctug_id} (not available)`}>Record payment</button>}
        </>} />
      <Pager label="Enrolled students" page={shown.page} total={shown.total} loading={!current} onPage={setPage}
        hasNext={shown.page < 2000 && shown.page * shown.page_size < shown.total} />
    </> : <p className="dashboard-muted rounded-xl border border-dashed p-4 text-center text-sm">
      {filtered ? 'No enrolled students match these filters.' : 'No students have finalized enrollment for this semester yet.'}</p>)}
    {history !== null && <PaymentHistoryDialog obligationId={history} onClose={closeHistory} />}
    {recording && <RecordPaymentDialog student={recording} canSign={!!recordAction?.can_sign} onClose={closeRecording} onRecorded={recorded} />}
    {receipt && <ReceiptViewer receiptId={receipt.receiptId} initial={receipt.initial} notice={receipt.notice}
      onClose={() => { setReceipt(null); closeHistory(); }} />}
  </section>;
}

export default function EnrolledStudentsPanel() {
  const period = usePeriodSelection(listFinancePeriods);
  const semester = period.semester as FinancePeriod | null;
  return <div className="space-y-5">
    <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label="Academic period">
      <h2 className="dashboard-heading type-section">Academic period</h2>
      {period.failure ? <div className="space-y-2"><FailureText text={financeErrorText(period.failure)} />
        <button type="button" className={primaryButton} onClick={period.retry}>Try again</button></div>
        : period.semesters?.length === 0 ? <p className="dashboard-muted text-sm">No academic periods exist yet.</p>
          : <PeriodPicker period={period} />}
      {semester && <p className="dashboard-muted text-xs">Semester dates: <span className="type-code">{formatDate(semester.start_date)}</span> to{' '}
        <span className="type-code">{formatDate(semester.end_date)}</span>.</p>}
    </section>
    {semester && <StudentList key={semester.semester_id} period={semester} />}
  </div>;
}
