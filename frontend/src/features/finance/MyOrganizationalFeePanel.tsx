/** WF-07 FIN-07 My organizational fee: the Student's own fee for every semester, the cash payments the SSG Treasurer
 * recorded and the receipts (read only).
 *
 * Every period stays listed, including earlier School Years. A reversed payment stays in the history, is named as
 * reversed and no longer counts toward the amount paid. The page never records, reverses or changes a payment. Django
 * decides access (selected Student context, exact codes, ownership) on every request; the session hints only decide
 * which actions appear. */
import { useEffect, useId, useState } from 'react';
import { useDashboardContext } from '../../hooks/useDashboardContext';
import { FailureText } from '../academic/config/configUi';
import { formatDateTime, secondaryButton } from '../academic/academicStyles';
import { canOpenDashboardView, getDashboardItem } from '../dashboard/navigation';
import { financeErrorText, getMyFees } from './financialOperationsApi';
import type { OwnObligation, OwnPayment } from './financialOperationsApi';
import { formatPeso } from './financeFormat';
import { SettlementBadge, ValidityBadge } from './financeUi';
import ReceiptViewer from './ReceiptViewer';
import { OWN_RECEIPT_SOURCE } from './receiptSources';

function Figure({ label, value }: { label: string; value: string }) {
  return <div className="min-w-0 rounded-xl border p-3">
    <dt className="dashboard-muted text-sm">{label}</dt>
    <dd className="dashboard-heading type-statistic mt-1">{value}</dd>
  </div>;
}

function OwnPayments({ payments, canViewReceipts, onReceipt }: { payments: OwnPayment[]; canViewReceipts: boolean;
  onReceipt: (receiptId: number) => void }) {
  if (!payments.length) return <p className="dashboard-muted text-sm">No cash payment has been recorded for this semester.</p>;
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
        <div><dt className="dashboard-muted inline">Reference: </dt><dd className="type-code inline">{payment.reference}</dd></div>
        <div><dt className="dashboard-muted inline">Receipt No.: </dt><dd className="type-code inline">{payment.receipt?.receipt_number ?? '—'}</dd></div>
        <div><dt className="dashboard-muted inline">Balance after: </dt><dd className="type-money inline">{formatPeso(payment.balance_after)}</dd></div>
        <div className="sm:col-span-2"><dt className="dashboard-muted inline">Validity: </dt><dd className="inline">
          {payment.reversal ? <>Reversed on <time dateTime={payment.reversal.reversed_at}>{formatDateTime(payment.reversal.reversed_at)}</time>{' '}
            (<span className="type-code">{payment.reversal.reference}</span>). It no longer counts toward the amount paid.</> : 'Valid'}</dd></div>
        {payment.corrects && <div className="sm:col-span-2"><dt className="dashboard-muted inline">Replaces: </dt>
          <dd className="inline">the reversed payment <span className="type-code">{payment.corrects.original_reference}</span></dd></div>}
      </dl>
      {payment.receipt && canViewReceipts && <button type="button" className={`${secondaryButton} mt-2`}
        aria-label={`View receipt ${payment.receipt.receipt_number}`}
        onClick={() => payment.receipt && onReceipt(payment.receipt.receipt_id)}>View receipt</button>}
    </li>)}
  </ol>;
}

function ObligationCard({ obligation, canViewReceipts, onReceipt, onOpenClearance }: {
  obligation: OwnObligation; canViewReceipts: boolean; onReceipt: (receiptId: number) => void;
  onOpenClearance: (() => void) | null;
}) {
  const titleId = useId();
  const { semester } = obligation;
  const placement = obligation.section?.name ?? `${obligation.course_code} · Year ${obligation.year_level}`;
  return <article aria-labelledby={titleId} className="dashboard-panel space-y-4 rounded-2xl border p-4 sm:p-5">
    <div className="flex flex-wrap items-start justify-between gap-2">
      <div className="min-w-0">
        <h3 id={titleId} className="dashboard-heading type-section"><span className="type-period">{semester.label}, S.Y. {semester.school_year_label}</span></h3>
        <p className="dashboard-muted text-sm">{placement} · semester {semester.status.toLowerCase()}</p>
      </div>
      <SettlementBadge status={obligation.status} zeroFee={obligation.zero_fee} />
    </div>
    <dl className="grid gap-3 sm:grid-cols-3">
      <Figure label="Organizational fee" value={formatPeso(obligation.fee)} />
      <Figure label="Amount paid" value={formatPeso(obligation.paid)} />
      <Figure label="Balance" value={formatPeso(obligation.balance)} />
    </dl>
    {obligation.status === 'Paid' && <div className="flex flex-wrap items-center gap-3">
      <p className="dashboard-heading text-sm">
        {obligation.settled_without_payment ? 'Settled: the organizational fee for this semester is ₱0.00, so no payment was needed.'
          : obligation.settled_at ? <>Settled on <time dateTime={obligation.settled_at}>{formatDateTime(obligation.settled_at)}</time>.</> : 'Settled.'}
      </p>
      {onOpenClearance && <button type="button" className={secondaryButton} onClick={onOpenClearance}>Open My clearance</button>}
    </div>}
    {obligation.status !== 'Paid' && obligation.payments.some((payment) => payment.validity === 'reversed')
      && <div className="dashboard-warning flex flex-wrap items-center gap-3 rounded-xl border p-3 text-sm">
        <p><span aria-hidden="true" className="mr-2 font-bold">!</span>A reversed payment no longer counts toward this fee, so it is
          not settled. Your clearance for this semester needs the fee settled again; a clearance that was already complete is
          completed again only after the Department Chairperson approves it again.</p>
        {onOpenClearance && <button type="button" className={secondaryButton} onClick={onOpenClearance}>Open My clearance</button>}
      </div>}
    <section aria-label="Payment history" className="space-y-2">
      <h4 className="dashboard-heading text-sm font-semibold">Payment history</h4>
      <OwnPayments payments={obligation.payments} canViewReceipts={canViewReceipts} onReceipt={onReceipt} />
    </section>
  </article>;
}

export default function MyOrganizationalFeePanel() {
  const { session, navigate } = useDashboardContext();
  const canViewReceipts = session.finance?.my_receipts === true;
  // Access to My clearance once settled: offered only when that page is live and open to this session.
  const clearanceLive = getDashboardItem('my-clearance').integration === 'shell'
    && canOpenDashboardView('my-clearance', session.permissions, session.can_configure_signatories, session.finance, session.clearance);
  const [retry, setRetry] = useState(0);
  const [result, setResult] = useState<{ key: number; data?: OwnObligation[]; failure?: string } | null>(null);
  const [receipt, setReceipt] = useState<number | null>(null);
  useEffect(() => {
    let cancelled = false;
    getMyFees().then((data) => { if (!cancelled) setResult({ key: retry, data }); })
      .catch((error: unknown) => { if (!cancelled) setResult({ key: retry, failure: financeErrorText(error) }); });
    return () => { cancelled = true; };
  }, [retry]);
  const current = result?.key === retry ? result : null;
  const data = current?.data;
  return <div className="space-y-5">
    <section className="dashboard-panel space-y-2 rounded-2xl border p-4 sm:p-5" aria-label="About this page">
      <p className="dashboard-muted text-sm">Your organizational fee for each semester, the cash payments recorded for you and your receipts.
        Payments are recorded by an SSG Treasurer when you pay in cash; you cannot record or change a payment here.</p>
    </section>
    {!current && <p role="status" className="dashboard-muted text-sm">Loading your organizational fee…</p>}
    {current?.failure && <div className="space-y-2"><FailureText text={current.failure} />
      <button type="button" className={secondaryButton} onClick={() => setRetry((value) => value + 1)}>Try again</button></div>}
    {data && data.length === 0 && <p className="dashboard-panel dashboard-muted rounded-2xl border p-4 text-sm sm:p-5">
      No organizational fee has been assessed for you yet.</p>}
    {data?.map((obligation) => <ObligationCard key={obligation.obligation_id} obligation={obligation}
      canViewReceipts={canViewReceipts} onReceipt={setReceipt}
      onOpenClearance={clearanceLive ? () => navigate('my-clearance') : null} />)}
    {receipt !== null && <ReceiptViewer receiptId={receipt} source={OWN_RECEIPT_SOURCE} onClose={() => setReceipt(null)} />}
  </div>;
}
