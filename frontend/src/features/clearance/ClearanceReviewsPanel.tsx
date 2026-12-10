/** WF-06 CL-06 Clearance reviews and CL-07 Department Chairperson final approval.
 *
 * Three queues: Subject (MIS-coded classes the caller currently teaches), Departmental (Computer Lab In-charge,
 * Organization Adviser and the Department Chairperson's automatically created final request) and Advisory (class
 * sections the caller advises). Each shows pending requests for the caller's CURRENT assignment, plus the requests the
 * caller signed or rejected. Approve applies the caller's current signature; Reject needs remarks; batch approval
 * covers only the explicitly selected requests and reports each one separately (a stale or changed request is
 * refused, never silently approved). Django revalidates the assignment, settlement, signature and state at decision
 * time; every POST is sent once per confirmation and never retried. A School Admin has no approval here. */
import { useEffect, useId, useMemo, useRef, useState } from 'react';
import MiniFeatureTabs from '../../components/dashboard/MiniFeatureTabs';
import DashboardSearchField from '../../components/dashboard/DashboardSearchField';
import Modal from '../../components/common/Modal';
import { useDashboardContext } from '../../hooks/useDashboardContext';
import { ConfirmDialog, FailureText, NoticeBlock, Pager } from '../academic/config/configUi';
import type { Notice } from '../academic/config/configUi';
import {
  destructiveButton, fieldClass, formatDateTime, primaryButton, secondaryButton,
} from '../academic/academicStyles';
import { canOpenDashboardView } from '../dashboard/navigation';
import {
  REASON_TEXT, batchApprove, clearanceErrorText, decideRequest, getReviewPeriods, getReviewQueue, getReviewRequest,
} from './clearanceApi';
import type {
  BatchResult, ReviewDetail, ReviewQueue, ReviewQueuePage, ReviewRow, ReviewStatus, SemesterRef,
} from './clearanceApi';
import { StateBadge } from './clearanceUi';
import { periodLabel } from './clearanceFormat';

const TABS = [
  { id: 'subject', label: 'Subject signatories' },
  { id: 'departmental', label: 'Departmental signatories' },
  { id: 'advisory', label: 'Advisory signatories' },
] as const satisfies readonly { id: ReviewQueue; label: string }[];
const STATUSES: { value: ReviewStatus; label: string }[] = [
  { value: 'pending', label: 'Pending' }, { value: 'signed', label: 'Signed by me' }, { value: 'rejected', label: 'Rejected by me' },
];
const FILTER_LABEL: Record<ReviewQueue, string> = { subject: 'Class', departmental: 'Position', advisory: 'Class section' };
const BATCH_LIMIT = 40;
/** Why one selected request was not approved (fixed copy; never a raw server message). */
const REFUSED_TEXT: Record<string, string> = {
  not_authorized: 'You cannot decide this request in this session.',
  not_found: 'It is no longer assigned to you.',
  already_decided: 'It was already decided.',
  state_changed: 'It changed while you were reviewing it.',
  period_archived: 'Its semester is archived.',
  already_cleared: 'The clearance is already complete.',
};

type Decision = { kind: 'approve' | 'reject'; row: ReviewRow } | null;

function requirementText(row: ReviewRow): string {
  if (row.subject) return `${row.subject.code} ${row.subject.title}`;
  return row.label ?? 'Requirement';
}

function useDebounced(value: string, delay = 300) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => { const timer = setTimeout(() => setDebounced(value), delay); return () => clearTimeout(timer); }, [value, delay]);
  return debounced;
}

function RequestStatusText({ row }: { row: ReviewRow }) {
  if (row.status === 'Pending') {
    return row.blocker ? <span className="dashboard-muted text-xs">{REASON_TEXT[row.blocker] ?? 'Not decidable now.'}</span>
      : <StateBadge state="Pending" />;
  }
  return <span className="space-y-1"><StateBadge state={row.status === 'Approved' ? 'Signed' : 'Rejected'} />
    {row.decided_at && <span className="dashboard-muted block text-xs"><time dateTime={row.decided_at}>{formatDateTime(row.decided_at)}</time></span>}
    {row.remarks && <span className="dashboard-muted block text-xs">“{row.remarks}”</span>}</span>;
}

function DetailDialog({ requestId, onClose, onDecide }: { requestId: number; onClose: () => void;
  onDecide: (decision: NonNullable<Decision>) => void }) {
  const [state, setState] = useState<{ detail?: ReviewDetail; failure?: string } | null>(null);
  useEffect(() => {
    let cancelled = false;
    getReviewRequest(requestId).then((detail) => { if (!cancelled) setState({ detail }); })
      .catch((error: unknown) => { if (!cancelled) setState({ failure: clearanceErrorText(error) }); });
    return () => { cancelled = true; };
  }, [requestId]);
  const detail = state?.detail;
  const row = detail?.request;
  return <Modal open title="Clearance request" onClose={onClose} actions={<>
    <button type="button" className={secondaryButton} onClick={onClose}>Close</button>
    {row?.can_decide && <>
      <button type="button" className={destructiveButton} onClick={() => onDecide({ kind: 'reject', row })}>Reject</button>
      <button type="button" className={primaryButton} onClick={() => onDecide({ kind: 'approve', row })}>Approve</button>
    </>}
  </>}>
    {!state && <p role="status" className="dashboard-muted text-sm">Loading request…</p>}
    <FailureText text={state?.failure ?? ''} />
    {detail && row && <div className="space-y-4 text-sm">
      <dl className="grid gap-3 sm:grid-cols-2">
        <div><dt className="dashboard-muted text-xs">Student</dt><dd className="dashboard-heading">{row.student.full_name ?? row.student.ctug_id}
          <span className="dashboard-muted block text-xs"><span className="type-id">{row.student.ctug_id}</span> · {row.course_year_section}</span></dd></div>
        <div><dt className="dashboard-muted text-xs">Requirement</dt><dd className="dashboard-heading">{requirementText(row)}
          {row.subject?.mis_code && <span className="dashboard-muted block text-xs">MIS code <span className="type-code">{row.subject.mis_code}</span></span>}</dd></div>
        <div><dt className="dashboard-muted text-xs">Academic period</dt><dd className="dashboard-heading">{periodLabel(row.semester)}</dd></div>
        <div><dt className="dashboard-muted text-xs">Organizational fee</dt><dd className="dashboard-heading">{detail.settlement.valid ? 'Settled' : 'Not settled'}</dd></div>
        <div><dt className="dashboard-muted text-xs">Clearance progress</dt>
          <dd className="dashboard-heading">{detail.clearance.progress.signed} of {detail.clearance.progress.total} signed</dd></div>
        <div><dt className="dashboard-muted text-xs">Status</dt><dd><RequestStatusText row={row} /></dd></div>
      </dl>
      {row.blocker && row.status === 'Pending' && <p className="dashboard-warning rounded-xl border p-3">
        <span aria-hidden="true" className="mr-2 font-bold">!</span>{REASON_TEXT[row.blocker] ?? 'This request cannot be decided now.'}</p>}
      {detail.clearance.requirements && <section aria-label="Every requirement of this clearance" className="space-y-2">
        <h4 className="dashboard-heading text-sm font-semibold">Every requirement of this clearance</h4>
        <ul className="grid gap-1 sm:grid-cols-2">{detail.clearance.requirements.map((item, index) => <li key={`${item.kind}-${item.subject ?? ''}-${index}`}
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-2">
          <span className="dashboard-heading">{item.subject ?? item.label}</span><StateBadge state={item.state} /></li>)}</ul>
      </section>}
      <section aria-label="Request history" className="space-y-1">
        <h4 className="dashboard-heading text-sm font-semibold">History</h4>
        <ol className="dashboard-muted space-y-1 text-xs">{detail.history.map((item) => <li key={item.request_id}>
          Attempt {item.attempt} · {item.origin === 'automatic' ? 'created automatically' : 'requested by the Student'}
          {item.submitted_at && <> · <time dateTime={item.submitted_at}>{formatDateTime(item.submitted_at)}</time></>} · {item.status}
          {item.decided_by ? ` by ${item.decided_by}` : ''}{item.remarks ? ` · “${item.remarks}”` : ''}</li>)}</ol>
      </section>
    </div>}
  </Modal>;
}

function DecisionDialog({ decision, onClose, onDone }: { decision: NonNullable<Decision>; onClose: () => void;
  onDone: (cleared: boolean) => void }) {
  const remarksId = useId();
  const [remarks, setRemarks] = useState('');
  const cleared = useRef(false);
  const reject = decision.kind === 'reject';
  const final = decision.row.kind === 'department_chairperson';
  return <ConfirmDialog
    title={reject ? 'Reject this request?' : final ? 'Approve and complete this clearance?' : 'Approve this request?'}
    destructive={reject}
    body={<div className="space-y-3 text-sm">
      <p className="dashboard-heading">{decision.row.student.full_name ?? decision.row.student.ctug_id} · {requirementText(decision.row)}</p>
      {reject ? <>
        <p>The Student sees your remarks and can request this requirement again. Their other approvals are not changed.</p>
        <div>
          <label htmlFor={remarksId} className="dashboard-field-label mb-1">Reason for the rejection</label>
          <textarea id={remarksId} className={`${fieldClass} min-h-24`} maxLength={500} value={remarks} required
            aria-describedby={`${remarksId}-hint`} onChange={(event) => setRemarks(event.target.value)} />
          <p id={`${remarksId}-hint`} className="dashboard-muted mt-1 text-xs">Required, up to 500 characters. Reject stays unavailable until you enter a reason.</p>
        </div>
      </> : <p>{final ? 'Your current signature is applied as the Department Chairperson. The clearance is marked Cleared and its document becomes available to the Student.'
        : 'Your current signature is applied to this requirement and recorded with your approval.'}</p>}
      <p className="dashboard-muted text-xs">This decision is recorded with your account and the current state is checked again first.</p>
    </div>}
    confirmLabel={reject ? 'Reject request' : 'Approve'} busyLabel={reject ? 'Rejecting…' : 'Approving…'}
    confirmDisabled={reject && !remarks.trim()}
    errorText={clearanceErrorText}
    onClose={onClose}
    confirm={async () => {
      cleared.current = (await decideRequest(decision.row.request_id, decision.kind, reject ? remarks.trim() : null)).cleared;
    }}
    onDone={() => onDone(cleared.current)} />;
}

export default function ClearanceReviewsPanel() {
  const { session, navigate } = useDashboardContext();
  const ids = useId();
  const [queue, setQueue] = useState<ReviewQueue>('subject');
  const [periods, setPeriods] = useState<SemesterRef[] | null>(null);
  const [semesterId, setSemesterId] = useState('');
  const [status, setStatus] = useState<ReviewStatus>('pending');
  const [search, setSearch] = useState('');
  const q = useDebounced(search);
  const [filter, setFilter] = useState('');
  const [page, setPage] = useState(1);
  const [retry, setRetry] = useState(0);
  const [result, setResult] = useState<{ key: string; data?: ReviewQueuePage; failure?: string } | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [notice, setNotice] = useState<Notice>(null);
  const [batch, setBatch] = useState<BatchResult | null>(null);
  const [confirmBatch, setConfirmBatch] = useState(false);
  const [viewing, setViewing] = useState<number | null>(null);
  const [decision, setDecision] = useState<Decision>(null);
  const key = JSON.stringify([queue, semesterId, status, q, filter, page, retry]);

  useEffect(() => {
    let cancelled = false;
    getReviewPeriods().then((rows) => { if (!cancelled) setPeriods(rows); }).catch(() => { if (!cancelled) setPeriods([]); });
    return () => { cancelled = true; };
  }, []);
  useEffect(() => {
    let cancelled = false;
    getReviewQueue(queue, { semesterId: semesterId ? Number(semesterId) : null, status, q, filter, page })
      .then((data) => { if (!cancelled) { setResult({ key, data }); setSelected(new Set()); } })
      .catch((error: unknown) => { if (!cancelled) setResult({ key, failure: clearanceErrorText(error) }); });
    return () => { cancelled = true; };
  }, [key, queue, semesterId, status, q, filter, page]);

  const current = result?.key === key ? result : null;
  const data = current?.data ?? result?.data;
  const selectable = useMemo(() => (data?.results ?? []).filter((row) => row.can_decide), [data]);
  const canOpenSignature = canOpenDashboardView('my-signature', session.permissions, session.can_configure_signatories,
    session.finance, session.clearance);

  const reset = (change: () => void) => { change(); setPage(1); setNotice(null); setBatch(null); };
  const toggle = (requestId: number) => setSelected((previous) => {
    const next = new Set(previous);
    if (next.has(requestId)) next.delete(requestId); else if (next.size < BATCH_LIMIT) next.add(requestId);
    return next;
  });
  const allSelected = selectable.length > 0 && selectable.every((row) => selected.has(row.request_id));
  const reload = () => setRetry((value) => value + 1);

  return <div className="space-y-5">
    <MiniFeatureTabs label="Signatory queues" tabs={TABS} selected={queue} idBase={`${ids}-queues`}
      onSelect={(next) => reset(() => { setQueue(next); setFilter(''); })} />
    <section role="tabpanel" aria-labelledby={`${ids}-queues-tab-${queue}`} className="space-y-4">
      <div className="dashboard-panel grid gap-3 rounded-2xl border p-4 sm:grid-cols-2 sm:p-5 lg:grid-cols-4">
        <div>
          <label htmlFor={`${ids}-period`} className="dashboard-field-label mb-1">Academic period</label>
          <select id={`${ids}-period`} className={fieldClass} value={semesterId} disabled={periods === null}
            onChange={(event) => reset(() => { setSemesterId(event.target.value); setFilter(''); })}>
            <option value="">All periods</option>
            {(periods ?? []).map((period) => <option key={period.semester_id} value={period.semester_id}>{periodLabel(period)}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${ids}-status`} className="dashboard-field-label mb-1">Status</label>
          <select id={`${ids}-status`} className={fieldClass} value={status}
            onChange={(event) => reset(() => setStatus(event.target.value as ReviewStatus))}>
            {STATUSES.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${ids}-filter`} className="dashboard-field-label mb-1">{FILTER_LABEL[queue]}</label>
          <select id={`${ids}-filter`} className={fieldClass} value={filter}
            onChange={(event) => reset(() => setFilter(event.target.value))}>
            <option value="">All</option>
            {(data?.filters ?? []).map((item) => <option key={String(item.value)} value={String(item.value)}>{item.label}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${ids}-search`} className="dashboard-field-label mb-1">Search</label>
          <DashboardSearchField id={`${ids}-search`} value={search} maxLength={60} placeholder="Name, ID, subject or MIS code"
            onChange={(event) => reset(() => setSearch(event.target.value))} />
        </div>
      </div>

      {data && !data.decisions_enabled && status === 'pending' && <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm">
        <span aria-hidden="true" className="mr-2 font-bold">!</span>Decisions are not available yet. You can review the requests.</p>}
      {data && data.decisions_enabled && !data.has_signature && status === 'pending' && <div className="dashboard-warning flex flex-wrap items-center gap-3 rounded-xl border p-3 text-sm">
        <p><span aria-hidden="true" className="mr-2 font-bold">!</span>Save your signature in My signature before approving. You can still reject with remarks.</p>
        {canOpenSignature && <button type="button" className={secondaryButton} onClick={() => navigate('my-signature')}>Open My signature</button>}
      </div>}
      <NoticeBlock notice={notice} />
      {batch && <section aria-label="Batch approval results" className="dashboard-panel space-y-2 rounded-2xl border p-4 text-sm">
        <p className="dashboard-heading font-semibold">{batch.approved} of {batch.results.length} selected request{batch.results.length === 1 ? '' : 's'} approved.</p>
        {batch.results.some((item) => item.outcome === 'refused') && <ul className="dashboard-muted list-disc space-y-1 pl-5 text-xs">
          {batch.results.filter((item) => item.outcome === 'refused').map((item) => <li key={item.request_id}>
            Request {item.request_id}: {REFUSED_TEXT[item.reason ?? ''] ?? REASON_TEXT[item.reason ?? '']
              ?? 'It changed and was not approved. Reload to see its state.'}
          </li>)}
        </ul>}
      </section>}

      {status === 'pending' && data?.decisions_enabled && selectable.length > 0 && <div className="flex flex-wrap items-center gap-3">
        <button type="button" className={primaryButton} disabled={selected.size === 0} onClick={() => setConfirmBatch(true)}>
          Approve selected ({selected.size})</button>
        <p className="dashboard-muted text-xs">Only the requests you select are approved, each one checked and recorded separately (up to {BATCH_LIMIT}).</p>
      </div>}

      {!data && !current && <p role="status" className="dashboard-muted text-sm">Loading requests…</p>}
      {current?.failure && <div className="space-y-2"><FailureText text={current.failure} />
        <button type="button" className={secondaryButton} onClick={reload}>Try again</button></div>}
      {data && data.results.length === 0 && !current?.failure && <p className="dashboard-panel dashboard-muted rounded-2xl border p-4 text-sm sm:p-5">
        {status === 'pending' ? 'No pending requests are assigned to you here.' : 'No requests match.'}</p>}
      {data && data.results.length > 0 && <div
        className={`dashboard-table-scroll relative overflow-x-auto ${current ? '' : 'pointer-events-none opacity-60'}`}
        role="region" aria-label="Clearance requests" tabIndex={0} aria-busy={!current}>
        <table className="dashboard-record-table w-full min-w-[720px] text-left text-sm">
          <caption className="sr-only">Clearance requests</caption>
          <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
            {status === 'pending' && data.decisions_enabled && <th scope="col" className="px-2 py-3">
              <input type="checkbox" aria-label="Select every decidable request on this page" checked={allSelected}
                disabled={selectable.length === 0}
                onChange={() => setSelected(allSelected ? new Set() : new Set(selectable.slice(0, BATCH_LIMIT).map((row) => row.request_id)))} /></th>}
            <th scope="col" className="px-2 py-3">Student</th>
            <th scope="col" className="px-2 py-3">Requirement</th>
            <th scope="col" className="px-2 py-3">{status === 'pending' ? 'Submitted' : 'Period'}</th>
            <th scope="col" className="px-2 py-3">Status</th>
            <th scope="col" className="px-2 py-3 text-right">Actions</th>
          </tr></thead>
          <tbody>{data.results.map((row) => <tr key={row.request_id} className="border-b align-top last:border-0">
            {status === 'pending' && data.decisions_enabled && <td className="px-2 py-3">
              <input type="checkbox" checked={selected.has(row.request_id)} disabled={!row.can_decide}
                aria-label={`Select ${row.student.full_name ?? row.student.ctug_id}, ${requirementText(row)}`}
                onChange={() => toggle(row.request_id)} /></td>}
            <th scope="row" className="dashboard-heading px-2 py-3 font-semibold">{row.student.full_name ?? row.student.ctug_id}
              <span className="dashboard-muted block text-xs font-normal"><span className="type-id">{row.student.ctug_id}</span> · {row.course_year_section}</span></th>
            <td className="dashboard-muted px-2 py-3">{row.subject ? <><span className="type-code">{row.subject.code}</span> {row.subject.title}
              {row.subject.mis_code && <span className="block text-xs">MIS code <span className="type-code">{row.subject.mis_code}</span></span>}</> : row.label}
              {row.attempt > 1 && <span className="block text-xs">Attempt {row.attempt}</span>}</td>
            <td className="dashboard-muted px-2 py-3 text-xs">{status === 'pending'
              ? (row.submitted_at ? <time dateTime={row.submitted_at}>{formatDateTime(row.submitted_at)}</time> : '—')
              : periodLabel(row.semester)}</td>
            <td className="px-2 py-3"><RequestStatusText row={row} /></td>
            <td className="px-2 py-3"><div className="flex flex-wrap justify-end gap-2">
              <button type="button" className={secondaryButton} aria-label={`View request of ${row.student.full_name ?? row.student.ctug_id}`}
                onClick={() => setViewing(row.request_id)}>View</button>
              {row.can_decide && <>
                <button type="button" className={secondaryButton} onClick={() => { setNotice(null); setDecision({ kind: 'reject', row }); }}>Reject</button>
                <button type="button" className={primaryButton} onClick={() => { setNotice(null); setDecision({ kind: 'approve', row }); }}>Approve</button>
              </>}
            </div></td>
          </tr>)}</tbody>
        </table>
      </div>}
      {data && <Pager label="Clearance requests" page={data.page} total={data.total} loading={!current}
        hasNext={data.page * data.page_size < data.total} onPage={(next) => { setPage(next); setNotice(null); }} />}
    </section>

    {viewing !== null && <DetailDialog requestId={viewing} onClose={() => setViewing(null)}
      onDecide={(next) => { setViewing(null); setDecision(next); }} />}
    {decision && <DecisionDialog decision={decision} onClose={() => setDecision(null)} onDone={(cleared) => {
      const done = decision;
      setDecision(null);
      setNotice({ kind: 'success', text: done.kind === 'reject' ? 'The request was rejected with your remarks.'
        : cleared ? 'Approved. The clearance is now complete.' : 'Approved. Your signature was applied.' });
      reload();
    }} />}
    {confirmBatch && <ConfirmDialog title={`Approve ${selected.size} selected request${selected.size === 1 ? '' : 's'}?`}
      body={<div className="space-y-2 text-sm">
        <p>Your current signature is applied to each selected request that can still be approved. Each approval is checked
          again and recorded separately; any request that changed is refused and listed.</p>
        <p className="dashboard-muted text-xs">These decisions are recorded with your account.</p>
      </div>}
      confirmLabel="Approve selected" busyLabel="Approving…" errorText={clearanceErrorText}
      onClose={() => setConfirmBatch(false)}
      confirm={async () => { setBatch(await batchApprove([...selected])); }}
      onDone={() => { setConfirmBatch(false); setNotice(null); reload(); }} />}
  </div>;
}
