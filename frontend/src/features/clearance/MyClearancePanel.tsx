/** WF-06 CL-03 My clearance and CL-05 Request clearance: the Student's own clearance for every semester with a
 * finalized Enrollment Verification (settled or not).
 *
 * Shows the academic period selector, the current clearance, its settlement, signature progress, outstanding
 * requirements and history, the automatic Student and Treasurer signatures (CL-04) and the DEPARTMENTAL CLEARANCE
 * document (Download PDF and Print once complete). One "Request clearance" action submits every eligible manual
 * requirement (subject Instructors, Computer Lab In-charge, Organization Adviser, Class Adviser); only a rejected
 * requirement can be requested again. Every POST is sent once per confirmation and never retried; Django decides
 * access (selected Student context, exact codes, ownership, settlement and period) on every request.
 *
 * INT-02: when a payment reversal invalidated a completed clearance, a notice explains it (with the reversal reference)
 * and the completion history lists every completion; an earlier one opens as a NOT VALID record only. */
import { useEffect, useId, useState } from 'react';
import { useDashboardContext } from '../../hooks/useDashboardContext';
import { ConfirmDialog, FailureText, NoticeBlock } from '../academic/config/configUi';
import type { Notice } from '../academic/config/configUi';
import { fieldClass, formatDateTime, primaryButton, secondaryButton } from '../academic/academicStyles';
import { canOpenDashboardView } from '../dashboard/navigation';
import { formatPeso } from '../finance/financeFormat';
import {
  REASON_TEXT, RULE_TEXT, SETTLEMENT_TEXT, clearanceErrorText, getMyClearance, recoverAutomatic, requestClearance,
} from './clearanceApi';
import type { ClearanceDetail, CompletionRecord, MyClearance, RequirementRow } from './clearanceApi';
import { ClearanceStatusBadge, Figure, RequirementName, RequirementTable } from './clearanceUi';
import { periodLabel } from './clearanceFormat';
import ClearanceViewer from './ClearanceViewer';

type Pending = { kind: 'all' } | { kind: 'one'; row: RequirementRow } | null;
type Viewing = { clearanceId: number; completion?: number } | null;

function CompletionHistory({ completions, onView }: { completions: CompletionRecord[]; onView: (sequence: number) => void }) {
  return <section aria-labelledby="completions" className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5">
    <h3 id="completions" className="dashboard-heading type-card">Completion history</h3>
    <p className="dashboard-muted text-xs">Every time this clearance was completed. A completion invalidated by a payment reversal
      is kept as a record only; it is not a valid clearance.</p>
    <ul className="space-y-2 text-sm">
      {completions.map((row) => <li key={row.sequence} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border p-3">
        <span className="min-w-0">
          <span className="dashboard-heading font-semibold">Completion {row.sequence}</span>
          <span className="dashboard-muted block text-xs">
            {row.cleared_at ? <>Completed <time dateTime={row.cleared_at}>{formatDateTime(row.cleared_at)}</time></> : 'Completed'}
            {row.valid ? ' · currently valid'
              : <> · not valid{row.invalidated_at && <> since <time dateTime={row.invalidated_at}>{formatDateTime(row.invalidated_at)}</time></>}</>}
          </span>
        </span>
        {!row.valid && <button type="button" className={secondaryButton} aria-label={`View completion ${row.sequence} record`}
          onClick={() => onView(row.sequence)}>View record</button>}
      </li>)}
    </ul>
  </section>;
}

function AutomaticSignatures({ clearance, canManageSignature, onOpenSignature, onRecover, recovering }: {
  clearance: ClearanceDetail; canManageSignature: boolean; onOpenSignature: () => void; onRecover: () => void; recovering: boolean;
}) {
  const { student, treasurer } = clearance.automatic;
  const due = (!student.signed || !treasurer.signed) && clearance.status === 'Uncleared';
  return <section aria-labelledby="automatic-signatures" className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5">
    <h3 id="automatic-signatures" className="dashboard-heading type-card">Automatic signatures</h3>
    <dl className="grid gap-3 sm:grid-cols-2">
      <div className="rounded-xl border p-3">
        <dt className="dashboard-muted text-sm">Your signature (Student)</dt>
        <dd className="dashboard-heading mt-1 font-semibold">{student.signed ? 'Signed' : 'Not signed yet'}</dd>
        {!student.signed && <dd className="dashboard-muted mt-1 text-xs">
          {!student.signature ? 'Save your signature in My signature, then give your consent to automatic signing.'
            : !student.consent ? 'Give your consent to automatic signing in My signature. Saving a signature alone is not consent.'
              : REASON_TEXT.awaiting_automatic_signature}
          {canManageSignature && (!student.signature || !student.consent) && <button type="button"
            className="dashboard-accent ml-1 font-semibold underline-offset-2 hover:underline" onClick={onOpenSignature}>Open My signature</button>}
        </dd>}
      </div>
      <div className="rounded-xl border p-3">
        <dt className="dashboard-muted text-sm">Organization Treasurer</dt>
        <dd className="dashboard-heading mt-1 font-semibold">{treasurer.signed ? 'Signed' : 'Not signed yet'}</dd>
        {treasurer.rule && <dd className="dashboard-muted mt-1 text-xs">{RULE_TEXT[treasurer.rule] ?? ''}</dd>}
        {!treasurer.signed && treasurer.reason && <dd className="dashboard-muted mt-1 text-xs">{REASON_TEXT[treasurer.reason] ?? ''}</dd>}
      </div>
    </dl>
    {due && <div className="flex flex-wrap items-center gap-3">
      <button type="button" className={secondaryButton} disabled={recovering} onClick={onRecover}>
        {recovering ? 'Checking…' : 'Check automatic signatures'}</button>
      <p className="dashboard-muted text-xs">Applies any automatic signature that is due now. Nothing is signed without the signer’s consent.</p>
    </div>}
  </section>;
}

function ClearanceView({ clearance, onRequest, onRequestOne, onRecover, recovering, onDocument, onCompletion }: {
  clearance: ClearanceDetail; onRequest: () => void; onRequestOne: (row: RequirementRow) => void; onRecover: () => void;
  recovering: boolean; onDocument: () => void; onCompletion: (sequence: number) => void;
}) {
  const { session, navigate } = useDashboardContext();
  const titleId = useId();
  const open = (view: 'my-payments' | 'my-signature') =>
    canOpenDashboardView(view, session.permissions, session.can_configure_signatories, session.finance, session.clearance);
  const { settlement, progress } = clearance;
  const active = clearance.requirements.filter((row) => row.state !== 'Superseded' && row.state !== 'Legacy');
  const requestable = new Set(clearance.request.requirement_ids);
  const archived = clearance.semester.status === 'Archived';
  const correction = clearance.correction;
  return <article aria-labelledby={titleId} className="space-y-4">
    <div className="dashboard-panel space-y-4 rounded-2xl border p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 id={titleId} className="dashboard-heading type-section"><span className="type-period">{periodLabel(clearance.semester)}</span></h2>
          <p className="dashboard-muted text-sm">{clearance.student.name} · <span className="type-id">{clearance.student.ctug_id}</span> ·{' '}
            {clearance.student.course_year_section} · semester {clearance.semester.status.toLowerCase()}</p>
        </div>
        <ClearanceStatusBadge status={clearance.status} />
      </div>
      <dl className="grid gap-3 sm:grid-cols-3">
        <Figure label="Organizational fee" value={SETTLEMENT_TEXT[settlement.state]}
          note={settlement.fee !== null ? <>Fee {formatPeso(settlement.fee)} · paid {formatPeso(settlement.paid)} · balance {formatPeso(settlement.balance)}</> : undefined} />
        <Figure label="Signatures" value={`${progress.signed} of ${progress.total}`}
          note={`${progress.pending} pending · ${progress.rejected} rejected · ${progress.locked} locked`} />
        <Figure label="Clearance" value={clearance.status === 'Cleared' ? 'Complete' : correction.required ? 'Correction required' : 'In progress'}
          note={clearance.cleared_at ? <>Completed <time dateTime={clearance.cleared_at}>{formatDateTime(clearance.cleared_at)}</time></> : undefined} />
      </dl>
      {archived && <p className="dashboard-muted text-sm">This semester is archived. Its clearance record is kept as it is and can no longer change.</p>}
      {correction.required && <div role="status" className="dashboard-warning space-y-1 rounded-xl border p-3 text-sm">
        <p className="font-semibold"><span aria-hidden="true" className="mr-2 font-bold">!</span>Your completed clearance is no longer valid</p>
        <p>A payment for this semester’s organizational fee was reversed{correction.reversal_reference
          && <> (reversal <span className="type-id">{correction.reversal_reference}</span>)</>}, so the fee is no longer settled.
          Your other signatures are kept. Once the fee is settled again, the Treasurer’s signature is applied automatically and
          the Department Chairperson approves your clearance again.</p>
      </div>}
      {!settlement.valid && !archived && clearance.status === 'Uncleared' && <div className="dashboard-warning flex flex-wrap items-center gap-3 rounded-xl border p-3 text-sm">
        <p><span aria-hidden="true" className="mr-2 font-bold">!</span>Clearance requests open once your organizational fee is fully
          and validly settled. A reversed payment does not count.</p>
        {open('my-payments') && <button type="button" className={secondaryButton} onClick={() => navigate('my-payments')}>Open My organizational fee</button>}
      </div>}
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className={primaryButton} disabled={!clearance.request.allowed} onClick={onRequest}>Request clearance</button>
        <button type="button" className={secondaryButton} onClick={onDocument}>
          {clearance.status === 'Cleared' ? 'View, download or print' : 'Preview document'}</button>
        <p className="dashboard-muted text-xs">
          {clearance.request.allowed ? `${clearance.request.requirement_ids.length} requirement${clearance.request.requirement_ids.length === 1 ? '' : 's'} can be requested now.`
            : clearance.status === 'Cleared' ? 'Your clearance is complete.' : 'There is nothing to request right now.'}</p>
      </div>
    </div>

    <AutomaticSignatures clearance={clearance} canManageSignature={open('my-signature')} onOpenSignature={() => navigate('my-signature')}
      onRecover={onRecover} recovering={recovering} />

    {clearance.outstanding.length > 0 && <section aria-labelledby="outstanding" className="dashboard-panel space-y-2 rounded-2xl border p-4 sm:p-5">
      <h3 id="outstanding" className="dashboard-heading type-card">Outstanding requirements ({clearance.outstanding.length})</h3>
      <ul className="grid gap-1 text-sm sm:grid-cols-2">
        {clearance.outstanding.map((row) => <li key={row.requirement_id} className="dashboard-muted">
          <span className="dashboard-heading"><RequirementName row={row} /></span> · {row.state}
          {row.signatory === null && ' · signatory not assigned yet'}</li>)}
      </ul>
    </section>}

    <section aria-labelledby="requirements" className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5">
      <h3 id="requirements" className="dashboard-heading type-card">Requirements</h3>
      <RequirementTable caption="Clearance requirements" rows={active} actions={(row) => row.state === 'Rejected' && requestable.has(row.requirement_id)
        ? <button type="button" className={secondaryButton} aria-label={`Request ${row.subject?.code ?? row.label ?? 'requirement'} again`}
          onClick={() => onRequestOne(row)}>Request again</button> : null} />
      <p className="dashboard-muted text-xs">Locked requirements open automatically when their condition is met. The Department
        Chairperson’s final request is created for you once every other requirement is signed.</p>
    </section>

    {clearance.completions.some((row) => !row.valid) && <CompletionHistory completions={clearance.completions} onView={onCompletion} />}

    {clearance.history.length > 0 && <section aria-labelledby="history" className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5">
      <h3 id="history" className="dashboard-heading type-card">History</h3>
      <p className="dashboard-muted text-xs">Earlier requirements replaced by the current process. They are kept as records only and are not authority.</p>
      <RequirementTable caption="Clearance history" rows={clearance.history} />
    </section>}
  </article>;
}

export default function MyClearancePanel() {
  const { session, navigate } = useDashboardContext();
  const selectId = useId();
  const [selected, setSelected] = useState<number | undefined>(undefined);
  const [retry, setRetry] = useState(0);
  const [result, setResult] = useState<{ key: string; data?: MyClearance; failure?: string } | null>(null);
  const [pending, setPending] = useState<Pending>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [recovering, setRecovering] = useState(false);
  const [viewing, setViewing] = useState<Viewing>(null);
  const key = `${selected ?? 'current'}:${retry}`;
  useEffect(() => {
    let cancelled = false;
    getMyClearance(selected).then((data) => { if (!cancelled) setResult({ key, data }); })
      .catch((error: unknown) => { if (!cancelled) setResult({ key, failure: clearanceErrorText(error) }); });
    return () => { cancelled = true; };
  }, [selected, key]);
  const current = result?.key === key ? result : null;
  const data = current?.data ?? (result?.data && !current ? result.data : undefined);
  const clearance = data?.clearance ?? null;
  const canOpenOnboarding = canOpenDashboardView('semester-onboarding', session.permissions, session.can_configure_signatories,
    session.finance, session.clearance);

  function replace(detail: ClearanceDetail) {
    setResult((previous) => previous?.data ? { key, data: { ...previous.data, clearance: detail } } : previous);
  }

  async function recover() {
    if (!clearance) return;
    setRecovering(true); setNotice(null);
    try {
      const detail = await recoverAutomatic(clearance.clearance_id);
      replace(detail);
      setNotice({ kind: 'success', text: 'Automatic signatures checked. The page shows the current state.' });
    } catch (error: unknown) {
      setNotice({ kind: 'error', text: clearanceErrorText(error) });
    } finally { setRecovering(false); }
  }

  const rows = pending?.kind === 'one' ? [pending.row]
    : clearance?.requirements.filter((row) => clearance.request.requirement_ids.includes(row.requirement_id)) ?? [];
  return <div className="space-y-5">
    <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label="Academic period">
      <p className="dashboard-muted text-sm">Your clearance for each semester after your Enrollment Verification is finalized.
        Request the signatures you need in one step; your own and the Treasurer’s signatures are applied automatically with consent.</p>
      {data && data.periods.length > 0 && <div className="max-w-md">
        <label htmlFor={selectId} className="dashboard-field-label mb-1">Academic period</label>
        <select id={selectId} className={fieldClass} value={clearance?.clearance_id ?? ''}
          onChange={(event) => { setNotice(null); setSelected(Number(event.target.value)); }}>
          {data.periods.map((period) => <option key={period.clearance_id} value={period.clearance_id}>
            {periodLabel(period.semester)} · {period.status === 'Cleared' ? 'Cleared' : 'In progress'}</option>)}
        </select>
      </div>}
      {data && data.active_semester && !data.active_finalized && <div className="dashboard-warning flex flex-wrap items-center gap-3 rounded-xl border p-3 text-sm">
        <p><span aria-hidden="true" className="mr-2 font-bold">!</span>Your clearance for {periodLabel(data.active_semester)} starts
          once your Enrollment Verification for that semester is finalized.</p>
        {canOpenOnboarding && <button type="button" className={secondaryButton} onClick={() => navigate('semester-onboarding')}>Open Enrollment verification</button>}
      </div>}
    </section>
    <NoticeBlock notice={notice} />
    {!current && !data && <p role="status" className="dashboard-muted text-sm">Loading your clearance…</p>}
    {current?.failure && <div className="space-y-2"><FailureText text={current.failure} />
      <button type="button" className={secondaryButton} onClick={() => setRetry((value) => value + 1)}>Try again</button></div>}
    {data && data.periods.length === 0 && <p className="dashboard-panel dashboard-muted rounded-2xl border p-4 text-sm sm:p-5">
      You have no clearance yet. It appears here after your Enrollment Verification is finalized.</p>}
    {clearance && <div className={!current ? 'pointer-events-none opacity-60' : undefined} aria-busy={!current}>
      <ClearanceView clearance={clearance} onRequest={() => { setNotice(null); setPending({ kind: 'all' }); }}
        onRequestOne={(row) => { setNotice(null); setPending({ kind: 'one', row }); }}
        onRecover={() => void recover()} recovering={recovering}
        onDocument={() => setViewing({ clearanceId: clearance.clearance_id })}
        onCompletion={(sequence) => setViewing({ clearanceId: clearance.clearance_id, completion: sequence })} />
    </div>}
    {pending && clearance && <ConfirmDialog
      title={pending.kind === 'all' ? 'Request clearance?' : 'Request this requirement again?'}
      body={<div className="space-y-3 text-sm">
        <p>{pending.kind === 'all' ? 'These requirements are sent to their assigned signatories for review:'
          : 'The requirement is sent to its assigned signatory again. Your other requirements are not changed.'}</p>
        <ul className="dashboard-heading list-disc space-y-1 pl-5">{rows.map((row) => <li key={row.requirement_id}><RequirementName row={row} />
          {row.subject && <span className="dashboard-muted"> · {row.signatory ?? 'signatory not assigned'}</span>}
          {!row.subject && row.label && <span className="dashboard-muted"> · {row.signatory ?? 'signatory not assigned'}</span>}</li>)}</ul>
        <p className="dashboard-muted text-xs">The request is recorded with your account. Signatories approve or reject each requirement independently.</p>
      </div>}
      confirmLabel={pending.kind === 'all' ? 'Request clearance' : 'Request again'} busyLabel="Requesting…"
      errorText={clearanceErrorText}
      onClose={() => setPending(null)}
      confirm={async () => {
        const detail = await requestClearance(clearance.clearance_id, pending.kind === 'one' ? [pending.row.requirement_id] : undefined);
        replace(detail);
      }}
      onDone={() => { setPending(null); setNotice({ kind: 'success', text: 'Your clearance request was submitted.' }); }} />}
    {viewing !== null && <ClearanceViewer clearanceId={viewing.clearanceId} completion={viewing.completion}
      onClose={() => setViewing(null)} />}
  </div>;
}
