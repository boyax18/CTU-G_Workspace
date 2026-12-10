/** WF-07 Transactions (eligible Treasurer context), one tab per ledger the session's hints and build switches allow:
 * FIN-03 Organizational fees (the semester's cash payments, newest first; search by CTU-G ID, name, payment reference
 * or receipt number; each payment opens its stored receipt), FIN-04 Expenses and FIN-05 Revenue (other revenue, kept
 * separate from fee payments). FIN-06: reversed payments stay listed and marked and are not counted; an authorized
 * Treasurer reverses a payment and may then record the corrected payment with a new, manually typed receipt number.
 * An SSG Advisor context sees read-only redacted summaries instead (MonitorTransactionsPanel). Filters and pagination
 * run on the server; Django authorizes every request. */
import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import DashboardSearchField from '../../components/dashboard/DashboardSearchField';
import MiniFeatureTabs from '../../components/dashboard/MiniFeatureTabs.tsx';
import { useDashboardContext } from '../../hooks/useDashboardContext';
import { usePeriodSelection } from '../academic/config/configHooks';
import { DataTable, FailureText, Pager } from '../academic/config/configUi';
import { PeriodPicker } from '../academic/config/periodAndAssignments';
import Modal from '../../components/common/Modal.tsx';
import { fieldClass, formatDateTime, primaryButton, secondaryButton } from '../academic/academicStyles';
import { NoticeBlock } from '../academic/config/configUi';
import type { Notice } from '../academic/config/configUi';
import { financeErrorText, getObligationDetail, listFinancePeriods, listTransactions } from './financialOperationsApi';
import type {
  FinancePeriod, ObligationDetail, RecordPaymentResult, TransactionEntry, TransactionFilters, TransactionsPage,
} from './financialOperationsApi';
import { accountName, formatPeso } from './financeFormat';
import { SettlementBadge, ValidityBadge } from './financeUi';
import ReceiptViewer from './ReceiptViewer';
import LedgerPanel from './LedgerPanel';
import MonitorTransactionsPanel from './MonitorTransactionsPanel';
import RecordPaymentDialog from './RecordPaymentDialog';
import type { PaymentCorrection } from './RecordPaymentDialog';
import ReverseDialog from './ReverseDialog';
import type { ReverseOutcome } from './ReverseDialog';
import {
  FINANCE_CORRECTIONS_ENABLED, FINANCE_EXPENSES_ENABLED, FINANCE_PAYMENTS_ENABLED, FINANCE_REVENUE_ENABLED,
} from './financialOperationsConfig';
import type { FinanceNavHints } from './financialOperationsConfig';

type LedgerTab = 'fees' | 'expenses' | 'revenue';
const TABS: { id: LedgerTab; label: string; enabled: boolean; hint: keyof FinanceNavHints }[] = [
  { id: 'fees', label: 'Organizational fees', enabled: FINANCE_PAYMENTS_ENABLED, hint: 'transactions' },
  { id: 'expenses', label: 'Expenses', enabled: FINANCE_EXPENSES_ENABLED, hint: 'expenses' },
  { id: 'revenue', label: 'Revenue', enabled: FINANCE_REVENUE_ENABLED, hint: 'revenue' },
];

/** FIN-06: loads the obligation's current balance, then opens the ordinary payment dialog for the corrected payment. */
function CorrectedPayment({ obligationId, corrects, onClose, onRecorded }: {
  obligationId: number; corrects: PaymentCorrection; onClose: (changed: boolean) => void;
  onRecorded: (result: RecordPaymentResult) => void;
}) {
  const [state, setState] = useState<{ detail?: ObligationDetail; failure?: string } | null>(null);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let cancelled = false;
    getObligationDetail(obligationId).then((detail) => { if (!cancelled) setState({ detail }); })
      .catch((error: unknown) => { if (!cancelled) setState({ failure: financeErrorText(error) }); });
    return () => { cancelled = true; };
  }, [obligationId, retry]);
  const detail = state?.detail;
  if (detail?.actions.record_payment.available) {
    return <RecordPaymentDialog student={detail} canSign={detail.actions.record_payment.can_sign} corrects={corrects}
      onClose={onClose} onRecorded={onRecorded} />;
  }
  const blocked = detail ? (detail.balance === '0.00' ? 'This fee is already fully paid, so no corrected payment is needed.'
    : detail.actions.record_payment.reason === 'collection_not_open' ? 'Collection is not open for this semester.'
      : 'Your current role context cannot record payments.') : '';
  return <Modal open title="Record corrected payment" onClose={() => onClose(false)} actions={<>
    {state?.failure && <button type="button" className={secondaryButton} onClick={() => { setState(null); setRetry((v) => v + 1); }}>Try again</button>}
    <button type="button" className={primaryButton} onClick={() => onClose(false)}>Close</button>
  </>}>
    {!state && <p role="status" className="dashboard-muted text-sm">Loading the current balance…</p>}
    {state?.failure && <p className="dashboard-error text-sm">{state.failure}</p>}
    {blocked && <p className="dashboard-heading text-sm">{blocked}</p>}
  </Modal>;
}

function OrganizationalFees({ period }: { period: FinancePeriod }) {
  const ids = useId();
  const [query, setQuery] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [filters, setFilters] = useState<TransactionFilters>({});
  const [formError, setFormError] = useState('');
  const [page, setPage] = useState(1);
  const [reload, setReload] = useState(0);
  const [result, setResult] = useState<{ key: string; data?: TransactionsPage; failure?: string } | null>(null);
  const [lastGood, setLastGood] = useState<TransactionsPage | null>(null);
  const [receipt, setReceipt] = useState<number | null>(null);
  const [reversing, setReversing] = useState<TransactionEntry | null>(null);
  const [correcting, setCorrecting] = useState<{ obligationId: number; corrects: PaymentCorrection } | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const trigger = useRef<HTMLButtonElement | null>(null);
  const key = JSON.stringify([period.semester_id, filters, page, reload]);
  useEffect(() => {
    let cancelled = false;
    listTransactions(period.semester_id, { ...filters, page }).then((data) => {
      if (!cancelled) { setResult({ key, data }); setLastGood(data); }
    }).catch((error: unknown) => {
      if (!cancelled) setResult({ key, failure: financeErrorText(error, 'Check the search text and dates, then try again.') });
    });
    return () => { cancelled = true; };
  }, [period.semester_id, filters, page, key]);
  const current = result?.key === key ? result : null;
  const shown = current?.data ?? lastGood;

  function apply(event: FormEvent) {
    event.preventDefault();
    if (from && to && from > to) { setFormError('The end date must be on or after the start date.'); return; }
    setFormError(''); setPage(1);
    setFilters({ q: query.trim() || undefined, date_from: from || undefined, date_to: to || undefined });
  }

  function clear() {
    setQuery(''); setFrom(''); setTo(''); setFormError(''); setPage(1); setFilters({});
  }

  function restoreFocus() {
    const target = trigger.current;
    trigger.current = null;
    requestAnimationFrame(() => { if (target?.isConnected) target.focus(); });
  }

  function closeReceipt() {
    setReceipt(null);
    restoreFocus();
  }

  function reversed(outcome: ReverseOutcome) {
    if (outcome.kind !== 'payment') return;
    const { payment, obligation } = outcome.result;
    setNotice({ kind: 'success', text: `Payment ${payment.reference} reversed (reversal ${payment.reversal?.reference}). `
      + `The student’s balance is now ${formatPeso(obligation.balance)}.` });
    setReload((v) => v + 1);
  }

  function correct(row: { obligation_id: number; reference: string; reversal: TransactionEntry['reversal'] }) {
    if (!row.reversal) return;
    setCorrecting({ obligationId: row.obligation_id, corrects: { reversal_id: row.reversal.reversal_id,
      reversal_reference: row.reversal.reference, original_reference: row.reference } });
  }

  function corrected(result: RecordPaymentResult) {
    setCorrecting(null);
    setNotice({ kind: 'success', text: `Corrected payment ${result.payment.reference} recorded: ${formatPeso(result.payment.amount)}, `
      + `Receipt No. ${result.receipt.receipt_number}.` });
    setReload((v) => v + 1);
    setReceipt(result.receipt.receipt_id);
  }

  const correctable = FINANCE_CORRECTIONS_ENABLED && current?.data?.correction?.available === true;

  const filtered = !!(filters.q || filters.date_from || filters.date_to);
  const reversedCount = shown ? shown.total - shown.valid_count : 0;
  return <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label="Organizational fees">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div>
        <h2 className="dashboard-heading type-section">Organizational fees</h2>
        <p className="dashboard-muted text-sm">Cash payments recorded for {period.label}, S.Y. <span className="type-period">{period.school_year_label}</span>, newest first.</p>
      </div>
      <button type="button" className={secondaryButton} onClick={() => setReload((v) => v + 1)} disabled={!current}>Reload</button>
    </div>
    <form className="grid gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)_auto]" onSubmit={apply} role="search"
      aria-label="Find organizational fee payments" noValidate>
      <div className="dashboard-field-label min-w-0"><label htmlFor={`${ids}-q`}>CTU-G ID, name, payment reference or receipt number</label>
        <DashboardSearchField id={`${ids}-q`} value={query} maxLength={60} onChange={(event) => setQuery(event.target.value)} />
      </div>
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
    <NoticeBlock notice={notice} />
    {shown && <p className="dashboard-heading text-sm">
      {shown.total} {shown.total === 1 ? 'payment' : 'payments'}{filtered ? ' match' : ''}
      {reversedCount > 0 ? ` (${reversedCount} reversed, not counted)` : ''} · total{' '}
      <span className="type-money font-semibold">{formatPeso(shown.total_amount)}</span></p>}
    {!current && !shown && <p role="status" className="dashboard-muted text-sm">Loading payments…</p>}
    {!current && shown && <p role="status" className="sr-only">Loading payments…</p>}
    {current?.failure && <div className="space-y-2"><FailureText text={current.failure} />
      <button type="button" className={secondaryButton} onClick={() => setReload((v) => v + 1)}>Try again</button></div>}
    {shown && !current?.failure && (shown.results.length ? <>
      <DataTable<TransactionEntry> caption={`Organizational fee payments, ${period.label} S.Y. ${period.school_year_label}`}
        rows={shown.results} keyOf={(row) => row.payment_id} dimmed={!current} columns={[
          { header: 'Recorded', cell: (row) => <time dateTime={row.recorded_at}>{formatDateTime(row.recorded_at)}</time> },
          { header: 'Receipt No.', cell: (row) => <span className="type-code">{row.receipt?.receipt_number ?? '—'}</span>, key: true },
          { header: 'Student', cell: (row) => <><span className="type-id">{row.student.ctug_id}</span>
            <span className="dashboard-muted block text-xs">{row.student.full_name ?? ''}</span></> },
          { header: 'Amount', cell: (row) => <span className="type-money">{formatPeso(row.amount)}</span> },
          { header: 'Balance after', cell: (row) => <span className="type-money">{formatPeso(row.balance_after)}</span> },
          { header: 'Status', cell: (row) => <SettlementBadge status={row.status_after} /> },
          { header: 'Validity', cell: (row) => <><ValidityBadge validity={row.validity} />
            {row.reversal && <span className="dashboard-muted type-code block text-xs">{row.reversal.reference}</span>}
            {row.corrects && <span className="dashboard-muted block text-xs">Corrects <span className="type-code">{row.corrects.original_reference}</span></span>}</> },
          { header: 'Received by', cell: (row) => accountName(row.processed_by) },
          { header: 'Reference', cell: (row) => <span className="type-code">{row.reference}</span> },
        ]} actions={(row) => <div className="flex flex-wrap gap-2">
          {row.receipt && <button type="button" className={secondaryButton}
            aria-label={`Preview receipt ${row.receipt.receipt_number}`} onClick={(event) => {
              trigger.current = event.currentTarget; setReceipt(row.receipt?.receipt_id ?? null);
            }}>Preview receipt</button>}
          {correctable && row.validity === 'valid' && <button type="button" className={secondaryButton}
            aria-label={`Reverse payment ${row.reference}`} onClick={(event) => {
              trigger.current = event.currentTarget; setNotice(null); setReversing(row);
            }}>Reverse</button>}
          {correctable && row.reversal && !row.reversal.replacement && <button type="button" className={secondaryButton}
            aria-label={`Record corrected payment for ${row.reference}`} onClick={(event) => {
              trigger.current = event.currentTarget; setNotice(null); correct(row);
            }}>Record correction</button>}
        </div>} />
      <Pager label="Organizational fee payments" page={shown.page} total={shown.total} loading={!current} onPage={setPage}
        hasNext={shown.page < 2000 && shown.page * shown.page_size < shown.total} />
    </> : <p className="dashboard-muted rounded-xl border border-dashed p-4 text-center text-sm">
      {filtered ? 'No payments match these filters.' : 'No cash payments have been recorded for this semester yet.'}</p>)}
    {!FINANCE_REVENUE_ENABLED && <p className="dashboard-muted text-xs">Other revenue will appear under Transactions when it is enabled.</p>}
    {receipt !== null && <ReceiptViewer receiptId={receipt} onClose={closeReceipt} />}
    {reversing && <ReverseDialog target={{ kind: 'payment', payment: reversing, student: reversing.student }}
      onReversed={reversed}
      onCorrect={(outcome) => {
        setReversing(null);
        if (outcome.kind === 'payment') correct(outcome.result.payment);
      }}
      onClose={(changed) => { setReversing(null); if (changed) setReload((v) => v + 1); restoreFocus(); }} />}
    {correcting && <CorrectedPayment obligationId={correcting.obligationId} corrects={correcting.corrects} onRecorded={corrected}
      onClose={(changed) => { setCorrecting(null); if (changed) setReload((v) => v + 1); restoreFocus(); }} />}
  </section>;
}

export default function TransactionsPanel() {
  const ids = useId();
  const hints: FinanceNavHints | undefined = useDashboardContext().session.finance;
  const period = usePeriodSelection(listFinancePeriods);
  const semester = period.semester as FinancePeriod | null;
  const tabs = TABS.filter((tab) => tab.enabled && hints?.[tab.hint] === true);
  // FIN-06: an SSG Advisor context has no Treasurer ledger; it sees the read-only redacted summaries instead.
  const monitor = FINANCE_CORRECTIONS_ENABLED && !tabs.length && hints?.monitor_transactions === true;
  const [selected, setSelected] = useState<LedgerTab | null>(null);
  const active = tabs.find((tab) => tab.id === selected)?.id ?? tabs[0]?.id ?? null;
  return <div className="space-y-5">
    <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label="Academic period">
      <h2 className="dashboard-heading type-section">Academic period</h2>
      {period.failure ? <div className="space-y-2"><FailureText text={financeErrorText(period.failure)} />
        <button type="button" className={primaryButton} onClick={period.retry}>Try again</button></div>
        : period.semesters?.length === 0 ? <p className="dashboard-muted text-sm">No academic periods exist yet.</p>
          : <PeriodPicker period={period} />}
    </section>
    {semester && tabs.length > 1 && <MiniFeatureTabs label="Transaction ledgers" idBase={`${ids}-ledger`} tabs={tabs}
      selected={active as LedgerTab} onSelect={setSelected} />}
    {semester && active && <div role={tabs.length > 1 ? 'tabpanel' : undefined} id={`${ids}-ledger-panel`}
      aria-labelledby={tabs.length > 1 ? `${ids}-ledger-tab-${active}` : undefined}>
      {active === 'fees' && <OrganizationalFees key={semester.semester_id} period={semester} />}
      {active === 'expenses' && <LedgerPanel key={`expense-${semester.semester_id}`} kind="expense" period={semester} />}
      {active === 'revenue' && <LedgerPanel key={`revenue-${semester.semester_id}`} kind="revenue" period={semester} />}
    </div>}
    {semester && monitor && <MonitorTransactionsPanel key={semester.semester_id} period={semester} />}
    {semester && !active && !monitor && <p className="dashboard-muted text-sm">Your current role context has no transaction ledger to show.</p>}
  </div>;
}
