/** WF-07 FIN-06 Reverse a transaction (eligible Treasurer context): a cash payment, an expense or an other-revenue entry.
 *
 * Steps: review the transaction and enter the reason, then confirm. The server re-checks authorization, the period and
 * the transaction under row locks, appends an audited reversal and (payments) recalculates the balance and settlement
 * in the same transaction. The original transaction, its receipt or evidence and its responsible account stay exactly
 * as recorded. A reversal is a bookkeeping correction: it does not record that cash was refunded.
 *
 * Retry safety: each confirmation carries an idempotency key. A retry of the same confirmation (after a lost response)
 * reuses the key, so the server returns the original reversal; it is never retried automatically. Once an outcome is
 * unknown the reason is locked until the dialog is closed. After a reversal the dialog offers the corrected entry, which
 * is recorded through the ordinary recording dialog (payments: with a new, manually typed receipt number). */
import { useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import Modal from '../../components/common/Modal.tsx';
import { Field, FailureText } from '../academic/config/configUi';
import { describedBy } from '../academic/config/configHelpers';
import { destructiveButton, fieldClass, formatDate, formatDateTime, primaryButton, secondaryButton } from '../academic/academicStyles';
import { financeErrorText, newIdempotencyKey, REASON_MAX, reverseLedgerEntry, reversePayment } from './financialOperationsApi';
import type {
  AccountRef, LedgerEntry, LedgerKind, PaymentEntry, RecordLedgerResult, ReversePaymentResult,
} from './financialOperationsApi';
import { ApiError } from '../../api/client.ts';
import { accountName, formatPeso } from './financeFormat';

export type ReverseTarget =
  | { kind: 'payment'; payment: PaymentEntry; student: AccountRef | null }
  | { kind: LedgerKind; entry: LedgerEntry };
export type ReverseOutcome =
  | { kind: 'payment'; result: ReversePaymentResult }
  | { kind: LedgerKind; result: RecordLedgerResult };

const REFUSED = ['already_reversed', 'period_archived', 'idempotency_conflict', 'state_changed'];
const TEXT = {
  payment: { noun: 'payment', title: 'Reverse payment', confirm: 'Reverse this payment?', correct: 'Record corrected payment',
    effect: 'The payment and its receipt stay exactly as recorded, marked as reversed. The payment no longer counts toward '
      + 'the student’s fee: the amount paid, balance and settlement are recalculated at once.' },
  expense: { noun: 'expense', title: 'Reverse expense', confirm: 'Reverse this expense?', correct: 'Record corrected expense',
    effect: 'The expense and its evidence stay exactly as recorded, marked as reversed. It no longer counts in the expense '
      + 'totals.' },
  revenue: { noun: 'revenue entry', title: 'Reverse revenue entry', confirm: 'Reverse this revenue entry?',
    correct: 'Record corrected revenue',
    effect: 'The entry and its evidence stay exactly as recorded, marked as reversed. It no longer counts in the revenue '
      + 'totals.' },
} as const;

function Summary({ target }: { target: ReverseTarget }) {
  if (target.kind === 'payment') {
    const { payment, student } = target;
    return <dl className="grid gap-3 rounded-xl border p-3 text-sm sm:grid-cols-2">
      <div><dt className="dashboard-muted text-xs">Payment reference</dt><dd className="dashboard-heading type-code">{payment.reference}</dd></div>
      <div><dt className="dashboard-muted text-xs">Receipt No.</dt>
        <dd className="dashboard-heading type-code">{payment.receipt?.receipt_number ?? '—'}</dd></div>
      {student && <div><dt className="dashboard-muted text-xs">Student</dt><dd className="dashboard-heading">{accountName(student)}{' '}
        <span className="type-id dashboard-muted">({student.ctug_id})</span></dd></div>}
      <div><dt className="dashboard-muted text-xs">Amount</dt>
        <dd className="dashboard-heading type-money font-semibold">{formatPeso(payment.amount)}</dd></div>
      <div><dt className="dashboard-muted text-xs">Recorded</dt>
        <dd className="dashboard-heading"><time dateTime={payment.recorded_at}>{formatDateTime(payment.recorded_at)}</time></dd></div>
      <div><dt className="dashboard-muted text-xs">Received by</dt><dd className="dashboard-heading">{accountName(payment.processed_by)}</dd></div>
    </dl>;
  }
  const { entry } = target;
  return <dl className="grid gap-3 rounded-xl border p-3 text-sm sm:grid-cols-2">
    <div><dt className="dashboard-muted text-xs">Reference</dt><dd className="dashboard-heading type-code">{entry.reference}</dd></div>
    <div><dt className="dashboard-muted text-xs">{entry.kind === 'expense' ? 'Expense date' : 'Date received'}</dt>
      <dd className="dashboard-heading">{formatDate(entry.date)}</dd></div>
    {entry.category_label && <div><dt className="dashboard-muted text-xs">Category</dt><dd className="dashboard-heading">{entry.category_label}</dd></div>}
    {entry.source && <div><dt className="dashboard-muted text-xs">Source</dt><dd className="dashboard-heading break-words">{entry.source}</dd></div>}
    <div><dt className="dashboard-muted text-xs">Amount</dt>
      <dd className="dashboard-heading type-money font-semibold">{formatPeso(entry.amount)}</dd></div>
    <div><dt className="dashboard-muted text-xs">Recorded by</dt><dd className="dashboard-heading">{accountName(entry.recorded_by)}</dd></div>
    <div className="sm:col-span-2"><dt className="dashboard-muted text-xs">Description</dt>
      <dd className="dashboard-heading break-words">{entry.description}</dd></div>
  </dl>;
}

export default function ReverseDialog({ target, canRecordLedger = false, onClose, onReversed, onCorrect }: {
  target: ReverseTarget;
  /** Ledger kinds: whether the list's recording hint allows a corrected entry now. */
  canRecordLedger?: boolean;
  onClose: (changed: boolean) => void;
  onReversed: (outcome: ReverseOutcome) => void;
  onCorrect: (outcome: ReverseOutcome) => void;
}) {
  const ids = useId();
  const text = TEXT[target.kind];
  const id = target.kind === 'payment' ? target.payment.payment_id : target.entry.entry_id;
  const [reason, setReason] = useState('');
  const [error, setError] = useState<string | undefined>();
  const [step, setStep] = useState<'form' | 'confirm' | 'done'>('form');
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState('');
  const [unknown, setUnknown] = useState(false);
  const [refused, setRefused] = useState(false);
  const [outcome, setOutcome] = useState<ReverseOutcome | null>(null);
  const attempt = useRef<{ key: string; fingerprint: string } | null>(null);
  const backButton = useRef<HTMLButtonElement>(null);
  const doneButton = useRef<HTMLButtonElement>(null);

  function review(event: FormEvent) {
    event.preventDefault();
    const value = reason.trim();
    const found = !value ? 'Enter the reason for the reversal.'
      : value.length > REASON_MAX ? `Enter a reason of up to ${REASON_MAX} characters.` : undefined;
    setError(found);
    setFailure('');
    if (found) { requestAnimationFrame(() => document.getElementById(`${ids}-reason`)?.focus()); return; }
    setStep('confirm');
    requestAnimationFrame(() => backButton.current?.focus());
  }

  async function confirm() {
    const input = { reason: reason.trim() };
    const fingerprint = JSON.stringify([target.kind, id, input.reason]);
    if (attempt.current?.fingerprint !== fingerprint) attempt.current = { key: newIdempotencyKey(), fingerprint };
    const request = { ...input, idempotency_key: attempt.current.key };
    setBusy(true); setFailure('');
    try {
      const result: ReverseOutcome = target.kind === 'payment'
        ? { kind: 'payment', result: await reversePayment(id, request) }
        : { kind: target.kind, result: await reverseLedgerEntry(target.kind, id, request) };
      setOutcome(result);
      setStep('done');
      onReversed(result);
      requestAnimationFrame(() => doneButton.current?.focus());
    } catch (caught: unknown) {
      const outcomeUnknown = !(caught instanceof ApiError) || caught.outcomeUnknown || caught.status === 0 || caught.status >= 500;
      if (outcomeUnknown) {
        setUnknown(true);
        setFailure(`The reversal could not be confirmed. It may or may not have been recorded. Select Try again to check: `
          + `the same confirmation is sent, so the ${text.noun} is never reversed twice. Or close this dialog and reload the list.`);
      } else {
        attempt.current = null;
        setRefused(caught.status === 409 && REFUSED.includes(caught.reasonCode));
        if (caught.status === 400 && caught.reasonCode.startsWith('reason_')) {
          setStep('form');
          setError(financeErrorText(caught, 'Enter the reason for the reversal.'));
          requestAnimationFrame(() => document.getElementById(`${ids}-reason`)?.focus());
        } else {
          setFailure(financeErrorText(caught, 'Check the reason, then try again.'));
        }
      }
    } finally {
      setBusy(false);
    }
  }

  const close = () => onClose(unknown || refused || outcome !== null);
  if (step === 'done' && outcome) {
    const canCorrect = outcome.kind === 'payment' ? outcome.result.record_payment.available : canRecordLedger;
    const reversal = outcome.kind === 'payment' ? outcome.result.payment.reversal
      : outcome.result.entry.validity.status === 'reversed' ? outcome.result.entry.validity.reversal : null;
    return <Modal open title={`${text.title}: done`} onClose={close} actions={<>
      <button ref={doneButton} type="button" className={secondaryButton} onClick={close}>Close</button>
      {canCorrect && <button type="button" className={primaryButton} onClick={() => onCorrect(outcome)}>{text.correct}</button>}
    </>}>
      <p role="status" className="dashboard-heading text-sm">
        {outcome.result.replayed ? 'This reversal was already recorded. ' : 'Reversal recorded. '}
        Reversal reference <span className="type-code">{reversal?.reference}</span>.</p>
      {outcome.kind === 'payment' && <dl className="grid gap-3 rounded-xl border p-3 text-sm sm:grid-cols-3">
        <div><dt className="dashboard-muted text-xs">Amount paid now</dt>
          <dd className="dashboard-heading type-money">{formatPeso(outcome.result.obligation.paid)}</dd></div>
        <div><dt className="dashboard-muted text-xs">Balance now</dt>
          <dd className="dashboard-heading type-money">{formatPeso(outcome.result.obligation.balance)}</dd></div>
        <div><dt className="dashboard-muted text-xs">Status now</dt><dd className="dashboard-heading">{outcome.result.obligation.status}</dd></div>
      </dl>}
      <p className="dashboard-muted text-xs">{canCorrect
        ? (outcome.kind === 'payment'
          ? 'If the student actually paid a different amount, record the corrected payment now with the number printed on a new official receipt.'
          : `If the ${text.noun} should have different details, record the corrected ${text.noun} now.`)
        : `A corrected ${text.noun} cannot be recorded from your current role context or period now.`}</p>
    </Modal>;
  }

  const confirming = step === 'confirm';
  return <Modal open title={confirming ? text.confirm : text.title} busy={busy} onClose={close} actions={confirming ? <>
    {unknown || refused
      ? <button ref={backButton} type="button" className={secondaryButton} disabled={busy} onClick={close}>Close</button>
      : <button ref={backButton} type="button" className={secondaryButton} disabled={busy}
        onClick={() => { setStep('form'); setFailure(''); }}>Back</button>}
    {!refused && <button type="button" className={destructiveButton} disabled={busy} onClick={() => void confirm()}>
      {busy ? 'Reversing…' : unknown ? 'Try again' : text.title}</button>}
  </> : <>
    <button type="button" className={secondaryButton} onClick={close}>Cancel</button>
    <button type="submit" form={`${ids}-form`} className={primaryButton}>Review reversal</button>
  </>}>
    <Summary target={target} />
    {confirming ? <>
      <div className="rounded-xl border p-3 text-sm"><p className="dashboard-muted text-xs">Reason</p>
        <p className="dashboard-heading break-words">{reason.trim()}</p></div>
      <p className="dashboard-heading text-sm">{text.effect}</p>
      <p className="dashboard-muted text-xs">The reversal is permanent, recorded under your account and audited. It is a bookkeeping
        correction only: it does not record that any cash was refunded.</p>
      <FailureText text={failure} />
    </> : <form id={`${ids}-form`} noValidate onSubmit={review} className="space-y-3">
      <Field id={`${ids}-reason`} label="Reason for the reversal" error={error}
        hint={`Why this ${text.noun} is being reversed, up to ${REASON_MAX} characters. Kept with the reversal.`}>
        <textarea id={`${ids}-reason`} className={`${fieldClass} min-h-20`} maxLength={REASON_MAX} rows={3} value={reason}
          aria-invalid={error ? true : undefined} aria-describedby={describedBy(`${ids}-reason`, error, 'hint')}
          onChange={(event) => { setReason(event.target.value); setError(undefined); }} />
      </Field>
      <FailureText text={failure} />
    </form>}
  </Modal>;
}
