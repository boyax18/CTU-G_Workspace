/** WF-07 FIN-04 Record expense and FIN-05 Record revenue (eligible Treasurer context; no additional routine approval).
 *
 * Two steps: enter the details (expense: category; revenue: source), description, amount, business date and optional
 * supporting evidence, then review and confirm. The server resolves the reference, the recording Treasurer and role,
 * and the time; it re-checks authorization, the period and every value under row locks and stores the evidence
 * privately. Other revenue is a separate ledger: it never settles a student's fee and is never a fee payment.
 *
 * Retry safety: each confirmation carries an idempotency key. A retry of the same confirmation (after a lost response)
 * reuses the key, so the server returns the original entry instead of recording it twice; it is never retried
 * automatically. Once an outcome is unknown the values are locked until the dialog is closed.
 *
 * FIN-06 corrected entry: with ``corrects`` set, the dialog records an ordinary entry of the same kind and semester that
 * names the reversal it replaces. The original's category or source, description and date are offered as a starting
 * point; the amount and evidence are entered again. */
import { useId, useRef, useState } from 'react';
import type { ChangeEvent, FormEvent } from 'react';
import Modal from '../../components/common/Modal.tsx';
import { Field, FailureText } from '../academic/config/configUi';
import { describedBy } from '../academic/config/configHelpers';
import { fieldClass, formatDate, primaryButton, secondaryButton } from '../academic/academicStyles';
import {
  EXPENSE_CATEGORIES, financeErrorText, INVALID_REASONS, newIdempotencyKey, recordExpense, recordRevenue, SOURCE_MAX,
} from './financialOperationsApi';
import type { ExpenseCategory, FinancePeriod, LedgerEntry, LedgerKind, RecordLedgerResult } from './financialOperationsApi';
import { ApiError } from '../../api/client.ts';
import { formatPeso } from './financeFormat';
import { DESCRIPTION_MAX, EvidenceError, fieldOfReason, fileSizeText, localToday, prepareEvidence, validateLedger } from './ledgerForm';
import type { LedgerErrors, LedgerValues, PreparedEvidence } from './ledgerForm';
import { normalizedAmount } from './paymentForm';

const REFUSED = ['period_archived', 'period_not_open', 'idempotency_conflict', 'state_changed', 'already_corrected'];

/** FIN-06: the reversal a corrected entry replaces, with the original entry. */
export interface LedgerCorrection { reversal_id: number; reversal_reference: string; original: LedgerEntry }
const TEXT = {
  expense: { noun: 'expense', title: 'Record expense', confirm: 'Record this expense?', review: 'Review expense',
    date: 'Expense date', description: 'What was paid for', fallback: 'Check the expense details, then try again.',
    note: 'Expenses never change any student’s fee balance.' },
  revenue: { noun: 'revenue entry', title: 'Record revenue', confirm: 'Record this revenue?', review: 'Review revenue',
    date: 'Date received', description: 'What the money was for or how it was raised',
    fallback: 'Check the revenue details, then try again.',
    note: 'For revenue other than organizational fees, such as fundraising, donations or event proceeds. Record fee '
      + 'payments under Organizational fees: other revenue never changes any student’s fee balance.' },
} as const;

export default function RecordLedgerDialog({ kind, period, canAttach, corrects, onClose, onRecorded }: {
  kind: LedgerKind; period: FinancePeriod; canAttach: boolean; corrects?: LedgerCorrection; onClose: (changed: boolean) => void;
  onRecorded: (entry: LedgerEntry) => void;
}) {
  const ids = useId();
  const text = TEXT[kind];
  const today = localToday();
  const original = corrects?.original;
  const [values, setValues] = useState<LedgerValues>({ category: original?.category ?? '', source: original?.source ?? '',
    description: original?.description ?? '', amount: '', date: original?.date ?? '' });
  const [evidence, setEvidence] = useState<PreparedEvidence | null>(null);
  const [preparing, setPreparing] = useState(false);
  const [errors, setErrors] = useState<LedgerErrors>({});
  const [step, setStep] = useState<'form' | 'confirm'>('form');
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState('');
  const [unknown, setUnknown] = useState(false);
  const [refused, setRefused] = useState(false);
  const attempt = useRef<{ key: string; fingerprint: string } | null>(null);
  const confirmButton = useRef<HTMLButtonElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  function set<K extends keyof LedgerValues>(name: K, value: LedgerValues[K]) {
    setValues((v) => ({ ...v, [name]: value }));
    setErrors((e) => ({ ...e, [name]: undefined }));
  }

  async function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    setErrors((e) => ({ ...e, evidence: undefined }));
    setPreparing(true);
    try {
      setEvidence(await prepareEvidence(file));
    } catch (error: unknown) {
      setEvidence(null);
      setErrors((e) => ({ ...e, evidence: error instanceof EvidenceError && error.message.length > 8 ? error.message
        : 'The file could not be read. Choose another file.' }));
    } finally {
      setPreparing(false);
    }
  }

  function focusInvalid() {
    requestAnimationFrame(() => document.querySelector<HTMLElement>(`[id^="${ids}"][aria-invalid="true"]`)?.focus());
  }

  function review(event: FormEvent) {
    event.preventDefault();
    const found = validateLedger(values, today, kind);
    if (errors.evidence) found.evidence = errors.evidence;
    setErrors(found);
    setFailure('');
    if (Object.keys(found).length || preparing) { focusInvalid(); return; }
    setStep('confirm');
    requestAnimationFrame(() => confirmButton.current?.focus());
  }

  function send(key: string): [string, () => Promise<RecordLedgerResult>] {
    const common = { semester_id: period.semester_id, description: values.description.trim(),
      amount: normalizedAmount(values.amount), evidence: evidence?.dataUrl ?? null,
      ...(corrects ? { corrects_reversal_id: corrects.reversal_id } : {}) };
    if (kind === 'expense') {
      const input = { ...common, category: values.category as ExpenseCategory, expense_date: values.date };
      return [JSON.stringify(input), () => recordExpense({ ...input, idempotency_key: key })];
    }
    const input = { ...common, source: (values.source ?? '').trim(), revenue_date: values.date };
    return [JSON.stringify(input), () => recordRevenue({ ...input, idempotency_key: key })];
  }

  async function confirm() {
    const [fingerprint] = send('');
    if (attempt.current?.fingerprint !== fingerprint) attempt.current = { key: newIdempotencyKey(), fingerprint };
    const [, request] = send(attempt.current.key);
    setBusy(true); setFailure('');
    try {
      const result = await request();
      onRecorded(result.entry);
    } catch (error: unknown) {
      const outcomeUnknown = !(error instanceof ApiError) || error.outcomeUnknown || error.status === 0 || error.status >= 500;
      if (outcomeUnknown) {
        setUnknown(true);
        setFailure(`The ${text.noun} could not be confirmed. It may or may not have been recorded. Select Try again to `
          + `check: the same confirmation is sent, so it is never recorded twice. Or close this dialog and reload the list.`);
      } else {
        attempt.current = null;
        setRefused(error.status === 409 && REFUSED.includes(error.reasonCode));
        const field = error.status === 400 ? fieldOfReason(error.reasonCode, kind) : null;
        if (field) {
          setStep('form');
          setErrors({ [field]: INVALID_REASONS[error.reasonCode] ?? financeErrorText(error) });
          focusInvalid();
        } else if (error.status === 409 && error.reasonCode === 'idempotency_conflict') {
          setFailure('This confirmation was already used for different details. Close this dialog and reload before trying again.');
        } else {
          setFailure(financeErrorText(error, text.fallback));
        }
      }
    } finally {
      setBusy(false);
    }
  }

  const close = () => onClose(unknown || refused);
  const category = EXPENSE_CATEGORIES.find((c) => c.value === values.category)?.label ?? '';
  const confirming = step === 'confirm';
  const title = corrects ? `Record corrected ${kind === 'expense' ? 'expense' : 'revenue'}` : text.title;
  const correction = corrects && <p className="dashboard-heading rounded-xl border p-3 text-sm">Corrects{' '}
    <span className="type-code">{corrects.original.reference}</span> (reversal{' '}
    <span className="type-code">{corrects.reversal_reference}</span>). Check every detail and enter the correct amount.</p>;
  const evidenceHint = canAttach
    ? 'Optional: a photo or scan of the receipt or acknowledgement (PNG, JPEG or PDF, up to 2 MB). Larger photos are reduced automatically.'
    : `Your current access does not include attaching evidence. The ${text.noun} can be recorded without it.`;
  return <Modal open title={confirming ? text.confirm : title} busy={busy} onClose={close} actions={confirming ? <>
    {unknown || refused
      ? <button type="button" className={secondaryButton} disabled={busy} onClick={close}>Close</button>
      : <button type="button" className={secondaryButton} disabled={busy} onClick={() => { setStep('form'); setFailure(''); }}>Back</button>}
    {!refused && <button ref={confirmButton} type="button" className={primaryButton} disabled={busy} onClick={() => void confirm()}>
      {busy ? 'Recording…' : unknown ? 'Try again' : title}</button>}
  </> : <>
    <button type="button" className={secondaryButton} onClick={close}>Cancel</button>
    <button type="submit" form={`${ids}-form`} className={primaryButton} disabled={preparing}>{text.review}</button>
  </>}>
    {confirming ? <>
      {correction}
      <dl className="grid gap-3 rounded-xl border p-3 text-sm sm:grid-cols-2">
        <div><dt className="dashboard-muted text-xs">Academic period</dt>
          <dd className="dashboard-heading">{period.label}, S.Y. <span className="type-period">{period.school_year_label}</span></dd></div>
        <div><dt className="dashboard-muted text-xs">{text.date}</dt><dd className="dashboard-heading">{formatDate(values.date)}</dd></div>
        {kind === 'expense'
          ? <div><dt className="dashboard-muted text-xs">Category</dt><dd className="dashboard-heading">{category}</dd></div>
          : <div><dt className="dashboard-muted text-xs">Source</dt>
            <dd className="dashboard-heading break-words">{(values.source ?? '').trim()}</dd></div>}
        <div><dt className="dashboard-muted text-xs">Amount</dt>
          <dd className="dashboard-heading type-money font-semibold">{formatPeso(normalizedAmount(values.amount))}</dd></div>
        <div className="sm:col-span-2"><dt className="dashboard-muted text-xs">Description</dt>
          <dd className="dashboard-heading break-words">{values.description.trim()}</dd></div>
        <div className="sm:col-span-2"><dt className="dashboard-muted text-xs">Supporting evidence</dt>
          <dd className="dashboard-heading break-words">{evidence ? `${evidence.name} (${fileSizeText(evidence.size)})` : 'None'}</dd></div>
      </dl>
      <p className="dashboard-muted text-xs">Recording creates a permanent {text.noun} under your account. It cannot be edited or
        deleted, and it is audited. A mistake is corrected later by an audited reversal.</p>
      <FailureText text={failure} />
    </> : <form id={`${ids}-form`} noValidate onSubmit={review} className="space-y-3">
      {correction}
      <p className="dashboard-muted text-xs">For {period.label}, S.Y. <span className="type-period">{period.school_year_label}</span>.
        {' '}{text.note}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {kind === 'expense'
          ? <Field id={`${ids}-category`} label="Category" error={errors.category}>
            <select id={`${ids}-category`} className={fieldClass} value={values.category}
              aria-invalid={errors.category ? true : undefined} aria-describedby={describedBy(`${ids}-category`, errors.category)}
              onChange={(event) => set('category', event.target.value as ExpenseCategory | '')}>
              <option value="">Choose a category</option>
              {EXPENSE_CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
            </select>
          </Field>
          : <Field id={`${ids}-source`} label="Source" error={errors.source}
            hint="For example: fundraising, a donation or event proceeds.">
            <input id={`${ids}-source`} className={fieldClass} maxLength={SOURCE_MAX} autoComplete="off" value={values.source ?? ''}
              aria-invalid={errors.source ? true : undefined} aria-describedby={describedBy(`${ids}-source`, errors.source, 'hint')}
              onChange={(event) => set('source', event.target.value)} />
          </Field>}
        <Field id={`${ids}-date`} label={text.date} error={errors.date}>
          <input id={`${ids}-date`} type="date" className={fieldClass} max={today} value={values.date}
            aria-invalid={errors.date ? true : undefined} aria-describedby={describedBy(`${ids}-date`, errors.date)}
            onChange={(event) => set('date', event.target.value)} />
        </Field>
      </div>
      <Field id={`${ids}-description`} label="Description" error={errors.description}
        hint={`${text.description}, up to ${DESCRIPTION_MAX} characters.`}>
        <textarea id={`${ids}-description`} className={`${fieldClass} min-h-20`} maxLength={DESCRIPTION_MAX} rows={3}
          value={values.description} aria-invalid={errors.description ? true : undefined}
          aria-describedby={describedBy(`${ids}-description`, errors.description, 'hint')}
          onChange={(event) => set('description', event.target.value)} />
      </Field>
      <Field id={`${ids}-amount`} label="Amount (₱)" error={errors.amount}>
        <input id={`${ids}-amount`} className={`${fieldClass} type-money`} inputMode="decimal" autoComplete="off" spellCheck={false}
          maxLength={10} value={values.amount} aria-invalid={errors.amount ? true : undefined}
          aria-describedby={describedBy(`${ids}-amount`, errors.amount)} onChange={(event) => set('amount', event.target.value)} />
      </Field>
      <div className="min-w-0">
        <p id={`${ids}-evidence-label`} className="dashboard-field-label mb-1">Supporting evidence (optional)</p>
        <input ref={fileInput} type="file" className="sr-only" tabIndex={-1} aria-hidden="true"
          accept="image/png,image/jpeg,application/pdf" disabled={!canAttach || preparing} onChange={(event) => void choose(event)} />
        <div className="flex flex-wrap items-center gap-2">
          <button id={`${ids}-evidence`} type="button" className={secondaryButton} disabled={!canAttach || preparing}
            aria-labelledby={`${ids}-evidence ${ids}-evidence-label`} aria-invalid={errors.evidence ? true : undefined}
            aria-describedby={describedBy(`${ids}-evidence`, errors.evidence, 'hint')}
            onClick={() => fileInput.current?.click()}>{evidence ? 'Choose another file' : 'Choose file'}</button>
          {preparing && <span role="status" className="dashboard-muted text-sm">Preparing file…</span>}
          {evidence && !preparing && <>
            <span className="dashboard-heading min-w-0 break-words text-sm">{evidence.name} ({fileSizeText(evidence.size)}
              {evidence.resized ? ', reduced to fit 2 MB' : ''})</span>
            <button type="button" className={secondaryButton} onClick={() => setEvidence(null)}
              aria-label={`Remove ${evidence.name}`}>Remove file</button>
          </>}
        </div>
        {errors.evidence ? <p id={`${ids}-evidence-error`} className="dashboard-error mt-1 text-xs">{errors.evidence}</p>
          : <p id={`${ids}-evidence-hint`} className="dashboard-muted mt-1 text-xs">{evidenceHint}</p>}
      </div>
      <FailureText text={failure} />
    </form>}
  </Modal>;
}
