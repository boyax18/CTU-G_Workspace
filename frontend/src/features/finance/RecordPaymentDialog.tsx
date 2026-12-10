/** WF-07 FIN-03 Record cash payment (eligible Treasurer context).
 *
 * Two steps: enter the cash amount and the receipt code or number printed on the official receipt, then review and
 * confirm. The receipt number field starts empty: it is never generated, suggested or prefilled. The server
 * re-checks everything under row locks (authorization, collection period, current balance, overpayment, receipt
 * number uniqueness) and posts the payment and its receipt in one transaction.
 *
 * Retry safety: each confirmation carries an idempotency key. A retry of the same confirmation (after a lost
 * response) reuses the key, so the server returns the original payment instead of recording it twice; it is never
 * retried automatically. Once an outcome is unknown the values are locked until the dialog is closed.
 *
 * FIN-06 corrected payment: the same dialog with ``corrects`` set records an ordinary payment that names the reversal
 * it replaces. Its receipt number is typed from a new official receipt like any other (never copied or suggested). */
import { useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import Modal from '../../components/common/Modal.tsx';
import { Field, FailureText } from '../academic/config/configUi';
import { describedBy } from '../academic/config/configHelpers';
import { fieldClass, primaryButton, secondaryButton } from '../academic/academicStyles';
import { financeErrorText, newIdempotencyKey, RECEIPT_NUMBER_MAX, recordPayment } from './financialOperationsApi';
import type { EnrolledStudent, RecordPaymentResult } from './financialOperationsApi';

/** The obligation figures and student details the dialog shows (an enrolled-student row or an obligation detail). */
export type PaymentSubject = Pick<EnrolledStudent, 'obligation_id' | 'fee' | 'balance' | 'student' | 'section' | 'course_code' | 'year_level'>;
/** FIN-06: the reversal a corrected payment replaces. */
export interface PaymentCorrection { reversal_id: number; reversal_reference: string; original_reference: string }
import { ApiError } from '../../api/client.ts';
import { accountName, formatPeso } from './financeFormat';
import { fromCentavos, toCentavos } from './receiptFormat';
import { normalizedAmount, validatePayment } from './paymentForm';
import type { PaymentErrors as Errors, PaymentValues as Values } from './paymentForm';

export default function RecordPaymentDialog({ student, canSign, corrects, onClose, onRecorded }: {
  student: PaymentSubject; canSign: boolean; corrects?: PaymentCorrection; onClose: (changed: boolean) => void;
  onRecorded: (result: RecordPaymentResult) => void;
}) {
  const ids = useId();
  const balance = student.balance ?? '0.00';
  const [values, setValues] = useState<Values>({ amount: '', receiptNumber: '', sign: false });
  const [errors, setErrors] = useState<Errors>({});
  const [step, setStep] = useState<'form' | 'confirm'>('form');
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState('');
  const [unknown, setUnknown] = useState(false);
  const [refused, setRefused] = useState(false);
  const attempt = useRef<{ key: string; fingerprint: string } | null>(null);
  const confirmButton = useRef<HTMLButtonElement>(null);

  const amount = step === 'confirm' ? normalizedAmount(values.amount) : '';
  const after = step === 'confirm' ? fromCentavos(toCentavos(balance) - toCentavos(amount)) : '';

  function set<K extends keyof Values>(name: K, value: Values[K]) {
    setValues((v) => ({ ...v, [name]: value }));
    if (name !== 'sign') setErrors((e) => ({ ...e, [name]: undefined }));
  }

  function review(event: FormEvent) {
    event.preventDefault();
    const found = validatePayment(values, balance);
    setErrors(found);
    setFailure('');
    if (Object.keys(found).length) {
      requestAnimationFrame(() => document.querySelector<HTMLElement>(`[id^="${ids}"][aria-invalid="true"]`)?.focus());
      return;
    }
    setStep('confirm');
    requestAnimationFrame(() => confirmButton.current?.focus());
  }

  async function confirm() {
    const input = { obligation_id: student.obligation_id as number, amount, receipt_number: values.receiptNumber.trim(),
      expected_balance: balance, sign_receipt: canSign && values.sign,
      ...(corrects ? { corrects_reversal_id: corrects.reversal_id } : {}) };
    const fingerprint = JSON.stringify(input);
    if (attempt.current?.fingerprint !== fingerprint) attempt.current = { key: newIdempotencyKey(), fingerprint };
    setBusy(true); setFailure('');
    try {
      const result = await recordPayment({ ...input, idempotency_key: attempt.current.key });
      onRecorded(result);
    } catch (error: unknown) {
      const outcomeUnknown = !(error instanceof ApiError) || error.outcomeUnknown || error.status === 0 || error.status >= 500;
      if (outcomeUnknown) {
        setUnknown(true);
        setFailure('The payment could not be confirmed. It may or may not have been recorded. Select Try again to check: the same '
          + 'confirmation is sent, so the payment is never recorded twice. Or close this dialog and reload the list.');
      } else {
        attempt.current = null;
        setRefused(error.status === 409 && ['balance_changed', 'already_settled', 'collection_not_open', 'period_archived',
          'idempotency_conflict', 'state_changed', 'already_corrected'].includes(error.reasonCode));
        if (error.status === 409 && error.reasonCode === 'receipt_number_taken') {
          setStep('form');
          setErrors({ receiptNumber: financeErrorText(error) });
          requestAnimationFrame(() => document.getElementById(`${ids}-receipt`)?.focus());
        } else if (error.status === 400 && (error.fields.amount || error.fields.receipt_number)) {
          setStep('form');
          setErrors({ amount: error.fields.amount?.[0], receiptNumber: error.fields.receipt_number?.[0] });
        } else {
          setFailure(financeErrorText(error, 'Check the amount and receipt number, then try again.'));
        }
      }
    } finally {
      setBusy(false);
    }
  }

  const close = () => onClose(unknown || refused);
  const summary = <dl className="grid gap-3 text-sm sm:grid-cols-2">
    <div><dt className="dashboard-muted text-xs">Student</dt><dd className="dashboard-heading">{accountName(student.student)}{' '}
      <span className="type-id dashboard-muted">({student.student.ctug_id})</span></dd></div>
    <div><dt className="dashboard-muted text-xs">Class section</dt>
      <dd className="dashboard-heading">{student.section?.name ?? `${student.course_code} · Year ${student.year_level}`}</dd></div>
    <div><dt className="dashboard-muted text-xs">Fee</dt><dd className="dashboard-heading type-money">{formatPeso(student.fee)}</dd></div>
    <div><dt className="dashboard-muted text-xs">Current balance</dt><dd className="dashboard-heading type-money">{formatPeso(balance)}</dd></div>
  </dl>;

  const confirming = step === 'confirm';
  const correction = corrects && <p className="dashboard-heading rounded-xl border p-3 text-sm">Corrects payment{' '}
    <span className="type-code">{corrects.original_reference}</span> (reversal <span className="type-code">{corrects.reversal_reference}</span>).
    Type the number printed on the new official receipt.</p>;
  const title = corrects ? (confirming ? 'Record this corrected payment?' : 'Record corrected payment')
    : (confirming ? 'Record this cash payment?' : 'Record cash payment');
  return <Modal open title={title} busy={busy} onClose={close} actions={confirming ? <>
    {unknown || refused
      ? <button type="button" className={secondaryButton} disabled={busy} onClick={close}>Close</button>
      : <button type="button" className={secondaryButton} disabled={busy} onClick={() => { setStep('form'); setFailure(''); }}>Back</button>}
    {!refused && <button ref={confirmButton} type="button" className={primaryButton} disabled={busy} onClick={() => void confirm()}>
      {busy ? 'Recording…' : unknown ? 'Try again' : 'Record payment'}</button>}
  </> : <>
    <button type="button" className={secondaryButton} onClick={close}>Cancel</button>
    <button type="submit" form={`${ids}-form`} className={primaryButton}>Review payment</button>
  </>}>
    {confirming ? <>
      {summary}
      {correction}
      <dl className="grid gap-3 rounded-xl border p-3 text-sm sm:grid-cols-2">
        <div><dt className="dashboard-muted text-xs">Cash received</dt><dd className="dashboard-heading type-money font-semibold">{formatPeso(amount)}</dd></div>
        <div><dt className="dashboard-muted text-xs">Receipt No.</dt><dd className="dashboard-heading type-code">{values.receiptNumber.trim()}</dd></div>
        <div><dt className="dashboard-muted text-xs">Balance after</dt><dd className="dashboard-heading type-money">{formatPeso(after)}</dd></div>
        <div><dt className="dashboard-muted text-xs">Status after</dt><dd className="dashboard-heading">{after === '0.00' ? 'Paid' : 'Partial'}</dd></div>
        <div><dt className="dashboard-muted text-xs">Signature on the receipt</dt>
          <dd className="dashboard-heading">{canSign && values.sign ? 'Your current signature' : 'Printed name only (unsigned line)'}</dd></div>
      </dl>
      <p className="dashboard-muted text-xs">Recording creates a permanent cash payment and its receipt under your account. It
        cannot be edited or deleted, and it is audited.</p>
      <FailureText text={failure} />
    </> : <form id={`${ids}-form`} noValidate onSubmit={review} className="space-y-3">
      {summary}
      {correction}
      <p className="dashboard-muted text-xs">Payment method: <span className="dashboard-heading">Cash</span>. Partial payments are
        allowed up to the current balance.</p>
      <Field id={`${ids}-amount`} label="Cash amount received (₱)" error={errors.amount}
        hint={`Up to ${formatPeso(balance)}.`}>
        <div className="flex flex-wrap gap-2">
          <input id={`${ids}-amount`} className={`${fieldClass} type-money min-w-0 flex-1`} inputMode="decimal" autoComplete="off"
            spellCheck={false} maxLength={9} value={values.amount} aria-invalid={errors.amount ? true : undefined}
            aria-describedby={describedBy(`${ids}-amount`, errors.amount, `Up to ${formatPeso(balance)}.`)}
            onChange={(event) => set('amount', event.target.value)} />
          <button type="button" className={secondaryButton} onClick={() => set('amount', balance)}>Full balance</button>
        </div>
      </Field>
      <Field id={`${ids}-receipt`} label="Receipt code or number" error={errors.receiptNumber}
        hint="Type the code or number exactly as printed on the official receipt. It must not have been used before.">
        <input id={`${ids}-receipt`} className={`${fieldClass} type-code`} autoComplete="off" autoCorrect="off" autoCapitalize="off"
          spellCheck={false} maxLength={RECEIPT_NUMBER_MAX} value={values.receiptNumber}
          aria-invalid={errors.receiptNumber ? true : undefined}
          aria-describedby={describedBy(`${ids}-receipt`, errors.receiptNumber, 'hint')}
          onChange={(event) => set('receiptNumber', event.target.value)} />
      </Field>
      {canSign
        ? <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-1" checked={values.sign} onChange={(event) => set('sign', event.target.checked)} />
          <span><span className="dashboard-heading">Sign this receipt with my current signature</span>
            <span className="dashboard-muted block text-xs">Applies to this receipt only. Without it, the receipt shows your printed
              name over an unsigned line; the payment is valid either way.</span></span>
        </label>
        : <p className="dashboard-muted text-xs">You have no saved signature, so the receipt shows your printed name over an unsigned
          line. The payment is valid either way.</p>}
      <FailureText text={failure} />
    </form>}
  </Modal>;
}
