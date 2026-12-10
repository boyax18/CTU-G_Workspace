/** WF-07 FIN-04/05 transaction details of one ledger entry (expense or other revenue): every recorded value, the
 * responsible account and, on request, its private supporting evidence (image preview or download). FIN-06: a reversed
 * entry shows its reversal (reference, reason, responsible account, time) and its replacement; a corrected entry names
 * the reversal it replaces. Nothing is edited here: Reverse and Record correction open their own audited dialogs. */
import { useEffect, useState } from 'react';
import Modal from '../../components/common/Modal.tsx';
import { FailureText } from '../academic/config/configUi';
import { formatDate, formatDateTime, primaryButton, secondaryButton } from '../academic/academicStyles';
import { financeErrorText, getEvidence } from './financialOperationsApi';
import type { CorrectionAction, LedgerEntry } from './financialOperationsApi';
import { FINANCE_CORRECTIONS_ENABLED } from './financialOperationsConfig';
import { ValidityBadge } from './financeUi';
import { accountName, formatPeso } from './financeFormat';
import { fileSizeText } from './ledgerForm';
import { saveBlob } from './receiptPdf';

const KIND_TEXT = { expense: { title: 'Expense', date: 'Expense date' }, revenue: { title: 'Revenue', date: 'Date received' } } as const;
const EXTENSION = { png: 'png', jpeg: 'jpg', pdf: 'pdf' } as const;

function EvidenceView({ entry }: { entry: LedgerEntry }) {
  const evidence = entry.evidence;
  const [state, setState] = useState<{ blob?: Blob; url?: string; failure?: string; loading?: boolean }>({});
  useEffect(() => () => { if (state.url) URL.revokeObjectURL(state.url); }, [state.url]);
  if (!evidence) return <p className="dashboard-muted text-sm">No supporting evidence was attached.</p>;
  const label = evidence.file_type === 'pdf' ? 'PDF document' : 'Image';

  async function load(): Promise<Blob | null> {
    if (state.blob) return state.blob;
    setState({ loading: true });
    try {
      const blob = await getEvidence(evidence!);
      setState({ blob, url: evidence!.file_type === 'pdf' ? undefined : URL.createObjectURL(blob) });
      return blob;
    } catch (error: unknown) {
      setState({ failure: financeErrorText(error) });
      return null;
    }
  }

  async function download() {
    const blob = await load();
    if (blob) saveBlob(blob, `${entry.reference}-evidence.${EXTENSION[evidence!.file_type]}`);
  }

  return <div className="space-y-2">
    <p className="dashboard-heading text-sm">{label}, {fileSizeText(evidence.byte_size)}</p>
    <div className="flex flex-wrap gap-2">
      {evidence.file_type !== 'pdf' && !state.url && <button type="button" className={secondaryButton} disabled={state.loading}
        onClick={() => void load()}>{state.loading ? 'Loading…' : 'Show evidence'}</button>}
      <button type="button" className={secondaryButton} disabled={state.loading} onClick={() => void download()}>Download</button>
    </div>
    {state.loading && <p role="status" className="sr-only">Loading evidence…</p>}
    <FailureText text={state.failure ?? ''} />
    {state.url && <img src={state.url} alt={`Supporting evidence for ${entry.reference}`}
      className="max-h-96 w-full rounded-xl border object-contain" />}
  </div>;
}

export default function LedgerEntryDialog({ entry, correction = null, canRecord = false, onReverse, onCorrect, onClose }: {
  entry: LedgerEntry; correction?: CorrectionAction | null; canRecord?: boolean;
  onReverse?: (entry: LedgerEntry) => void; onCorrect?: (entry: LedgerEntry) => void; onClose: () => void;
}) {
  const text = KIND_TEXT[entry.kind];
  const reversal = entry.validity.status === 'reversed' ? entry.validity.reversal : null;
  const correctable = FINANCE_CORRECTIONS_ENABLED && correction?.available === true;
  const canReverse = correctable && !reversal && onReverse;
  const canCorrect = correctable && canRecord && reversal && !reversal.replacement && onCorrect;
  return <Modal open title={`${text.title} ${entry.reference}`} onClose={onClose} actions={<>
    {canReverse && <button type="button" className={secondaryButton} onClick={() => onReverse(entry)}>Reverse</button>}
    {canCorrect && <button type="button" className={secondaryButton} onClick={() => onCorrect(entry)}>Record correction</button>}
    <button type="button" className={primaryButton} onClick={onClose}>Close</button>
  </>}>
    <dl className="grid gap-3 text-sm sm:grid-cols-2">
      <div><dt className="dashboard-muted text-xs">Reference</dt><dd className="dashboard-heading type-code">{entry.reference}</dd></div>
      <div><dt className="dashboard-muted text-xs">Status</dt><dd className="dashboard-heading"><ValidityBadge validity={entry.validity.status} /></dd></div>
      <div><dt className="dashboard-muted text-xs">{text.date}</dt><dd className="dashboard-heading">{formatDate(entry.date)}</dd></div>
      <div><dt className="dashboard-muted text-xs">Amount</dt>
        <dd className="dashboard-heading type-money font-semibold">{formatPeso(entry.amount)}</dd></div>
      {entry.category_label && <div><dt className="dashboard-muted text-xs">Category</dt>
        <dd className="dashboard-heading">{entry.category_label}</dd></div>}
      {entry.source && <div><dt className="dashboard-muted text-xs">Source</dt>
        <dd className="dashboard-heading break-words">{entry.source}</dd></div>}
      <div className="sm:col-span-2"><dt className="dashboard-muted text-xs">Description</dt>
        <dd className="dashboard-heading break-words">{entry.description}</dd></div>
      <div><dt className="dashboard-muted text-xs">Recorded by</dt>
        <dd className="dashboard-heading">{accountName(entry.recorded_by)}{' '}
          <span className="type-id dashboard-muted">({entry.recorded_by.ctug_id})</span>
          {entry.acting_role && <span className="dashboard-muted block text-xs">as {entry.acting_role.role_name}</span>}</dd></div>
      <div><dt className="dashboard-muted text-xs">Recorded at</dt>
        <dd className="dashboard-heading"><time dateTime={entry.recorded_at}>{formatDateTime(entry.recorded_at)}</time></dd></div>
      {entry.corrects && <div className="sm:col-span-2"><dt className="dashboard-muted text-xs">Corrects</dt>
        <dd className="dashboard-heading"><span className="type-code">{entry.corrects.original_reference}</span>{' '}
          (reversal <span className="type-code">{entry.corrects.reversal_reference}</span>)</dd></div>}
    </dl>
    {reversal && <section className="mt-3 space-y-2 rounded-xl border p-3" aria-label="Reversal">
      <h4 className="dashboard-heading text-sm font-semibold">Reversal</h4>
      <p className="dashboard-muted text-xs">This entry no longer counts in the totals. It stays here exactly as recorded.</p>
      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        <div><dt className="dashboard-muted text-xs">Reversal reference</dt><dd className="dashboard-heading type-code">{reversal.reference}</dd></div>
        <div><dt className="dashboard-muted text-xs">Reversed at</dt>
          <dd className="dashboard-heading"><time dateTime={reversal.reversed_at}>{formatDateTime(reversal.reversed_at)}</time></dd></div>
        <div><dt className="dashboard-muted text-xs">Reversed by</dt>
          <dd className="dashboard-heading">{accountName(reversal.reversed_by)}{' '}
            <span className="type-id dashboard-muted">({reversal.reversed_by.ctug_id})</span>
            {reversal.acting_role && <span className="dashboard-muted block text-xs">as {reversal.acting_role.role_name}</span>}</dd></div>
        <div><dt className="dashboard-muted text-xs">Corrected entry</dt>
          <dd className="dashboard-heading">{reversal.replacement
            ? <span className="type-code">{reversal.replacement.reference}</span> : 'None recorded'}</dd></div>
        <div className="sm:col-span-2"><dt className="dashboard-muted text-xs">Reason</dt>
          <dd className="dashboard-heading break-words">{reversal.reason}</dd></div>
      </dl>
    </section>}
    <section className="mt-3 space-y-2 rounded-xl border p-3" aria-label="Supporting evidence">
      <h4 className="dashboard-heading text-sm font-semibold">Supporting evidence</h4>
      <EvidenceView entry={entry} />
    </section>
  </Modal>;
}
