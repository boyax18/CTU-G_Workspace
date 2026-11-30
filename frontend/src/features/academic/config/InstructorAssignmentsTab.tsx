/** Instructor assignments (clearance.teaching_assignments.manage + teaching write switch).
 *
 * Assigns an existing approved, active, eligible Instructor account to several UNASSIGNED offerings
 * of one semester in one atomic request (any invalid or already assigned offering refuses the whole
 * batch; nothing is silently reassigned). Reassign, revoke and history use the same assignment rows
 * as Subject offerings. */
import { useEffect, useId, useState } from 'react';
import { ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED } from '../academicConfigurationConfig.ts';
import {
  assignOfferings, configErrorText, instructorOfferings, listOfferings, listWorkloads, searchInstructors,
} from '../academicConfigurationApi.ts';
import type { Instructor, Offering, Workload } from '../academicConfigurationApi.ts';
import { compactButton, fieldClass, primaryButton, secondaryButton } from '../academicStyles.ts';
import Modal from '../../../components/common/Modal.tsx';
import { ConfirmDialog, DataTable, FailureText, LoadFailure, NoticeBlock, Pager, StatusBadge } from './configUi.tsx';
import type { Notice } from './configUi.tsx';
import { instructorName, offeringLabel } from './configHelpers.ts';
import { useDebounced, usePeriodSelection } from './configHooks.ts';
import { HistoryDialog, PeriodPicker, ReassignDialog, RevokeDialog } from './periodAndAssignments.tsx';

function InstructorPicker({ semesterId, selected, onSelect }: { semesterId: number; selected: Instructor | null;
  onSelect: (i: Instructor) => void }) {
  const ids = useId();
  const [query, setQuery] = useState('');
  const q = useDebounced(query.trim());
  const [results, setResults] = useState<Instructor[] | null>(null);
  const [failure, setFailure] = useState('');
  useEffect(() => {
    let cancelled = false;
    searchInstructors(q, semesterId).then((r) => { if (!cancelled) { setResults(r); setFailure(''); } })
      .catch((e: unknown) => { if (!cancelled) setFailure(configErrorText(e)); });
    return () => { cancelled = true; };
  }, [q, semesterId]);
  return (
    <fieldset className="min-w-0 space-y-2 rounded-xl border p-3">
      <legend className="dashboard-heading px-1 text-sm font-semibold">Instructor</legend>
      <label htmlFor={`${ids}-q`} className="dashboard-muted flex flex-col gap-1 text-xs font-medium">Search name or CTU-G ID
        <input id={`${ids}-q`} type="search" value={query} maxLength={50} onChange={(e) => setQuery(e.target.value)} className={fieldClass} /></label>
      {failure && <p role="alert" className="dashboard-error text-xs">{failure}</p>}
      {results === null && !failure && <p role="status" className="dashboard-muted text-xs">Loading eligible instructors…</p>}
      {results && results.length === 0 && <p className="dashboard-muted text-xs">No eligible instructor matches.</p>}
      {results && results.length > 0 && (
        <div className="max-h-56 space-y-1 overflow-y-auto">
          {results.map((i) => (
            <label key={i.account_id} className="flex min-h-11 items-center gap-2 text-sm">
              <input type="radio" name={`${ids}-instructor`} className="h-4 w-4" checked={selected?.account_id === i.account_id} onChange={() => onSelect(i)} />
              <span className="dashboard-heading">{instructorName(i)}</span>
              <span className="dashboard-muted text-xs">· {i.workload?.offering_count ?? 0} offerings</span>
            </label>))}
        </div>)}
      {selected && (
        <p className="dashboard-muted text-xs" aria-live="polite">Selected: <strong className="dashboard-heading">{instructorName(selected)}</strong> ·
          {' '}{selected.workload?.offering_count ?? 0} assigned offerings · {selected.workload?.subject_count ?? 0} unique subjects this semester</p>)}
    </fieldset>
  );
}

function OfferingPicker({ semesterId, selected, onChange }: { semesterId: number; selected: Offering[];
  onChange: (next: Offering[]) => void }) {
  const ids = useId();
  const [query, setQuery] = useState('');
  const q = useDebounced(query.trim());
  const [results, setResults] = useState<Offering[] | null>(null);
  const [failure, setFailure] = useState('');
  useEffect(() => {
    let cancelled = false;
    listOfferings({ semester_id: semesterId, q: q || undefined, assignment: 'unassigned' })
      .then((r) => { if (!cancelled) { setResults(r.results); setFailure(''); } })
      .catch((e: unknown) => { if (!cancelled) setFailure(configErrorText(e)); });
    return () => { cancelled = true; };
  }, [q, semesterId]);
  const chosen = new Set(selected.map((o) => o.offering_id));
  const toggle = (o: Offering, on: boolean) => onChange(on ? [...selected, o] : selected.filter((s) => s.offering_id !== o.offering_id));
  return (
    <fieldset className="min-w-0 space-y-2 rounded-xl border p-3">
      <legend className="dashboard-heading px-1 text-sm font-semibold">Unassigned offerings <span className="dashboard-muted font-normal">({selected.length} selected)</span></legend>
      <label htmlFor={`${ids}-q`} className="dashboard-muted flex flex-col gap-1 text-xs font-medium">Search MIS code, subject, description or section
        <input id={`${ids}-q`} type="search" value={query} maxLength={50} onChange={(e) => setQuery(e.target.value)} className={fieldClass} /></label>
      {failure && <p role="alert" className="dashboard-error text-xs">{failure}</p>}
      {results === null && !failure && <p role="status" className="dashboard-muted text-xs">Loading offerings…</p>}
      {results && results.length === 0 && <p className="dashboard-muted text-xs">No unassigned offering matches.</p>}
      {results && results.length > 0 && (
        <ul className="max-h-56 space-y-1 overflow-y-auto" aria-label="Unassigned offerings search results">
          {results.map((o) => (
            <li key={o.offering_id}><label className="flex min-h-11 items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1 h-4 w-4" checked={chosen.has(o.offering_id)} disabled={!o.mis_code}
                onChange={(e) => toggle(o, e.target.checked)} />
              <span className="min-w-0"><span className="dashboard-heading font-semibold tabular-nums">{o.mis_code ?? 'No MIS code'}</span>
                <span className="dashboard-muted"> · {o.subject.code} · {o.subject.title} · {o.section.name}</span></span>
            </label></li>))}
        </ul>)}
      <div>
        <p className="dashboard-muted text-xs font-medium">Selected offerings</p>
        {selected.length === 0 ? <p className="dashboard-muted text-xs">None yet.</p> : (
          <ul className="mt-1 space-y-1" aria-label="Selected offerings">{selected.map((o) => (
            <li key={o.offering_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border px-2 py-1 text-sm">
              <span className="dashboard-heading min-w-0">{offeringLabel(o)}</span>
              <button type="button" className={compactButton} onClick={() => toggle(o, false)}>Remove<span className="sr-only"> {offeringLabel(o)}</span></button>
            </li>))}</ul>)}
      </div>
    </fieldset>
  );
}

/** The assignment form; remounted per semester (and after each assignment), so nothing stale survives. */
function AssignPanel({ semesterId, onAssigned }: { semesterId: number; onAssigned: (text: string) => void }) {
  const ids = useId();
  const [instructor, setInstructor] = useState<Instructor | null>(null);
  const [selected, setSelected] = useState<Offering[]>([]);
  const [confirming, setConfirming] = useState(false);
  const current = instructor?.workload?.offering_count ?? 0;
  return (
    <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-assign`}>
      <h3 id={`${ids}-assign`} className="dashboard-heading text-base font-semibold">Assign offerings</h3>
      <div className="grid gap-3 lg:grid-cols-2">
        <InstructorPicker semesterId={semesterId} selected={instructor} onSelect={setInstructor} />
        <OfferingPicker semesterId={semesterId} selected={selected} onChange={setSelected} />
      </div>
      <p className="dashboard-muted text-xs" aria-live="polite">Current assignments: <strong className="dashboard-heading">{current}</strong> ·
        After assigning: <strong className="dashboard-heading">{current + selected.length}</strong></p>
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" className={secondaryButton} onClick={() => { setInstructor(null); setSelected([]); }}>Clear</button>
        <button type="button" className={primaryButton} disabled={!instructor || selected.length === 0} onClick={() => setConfirming(true)}>
          Assign {selected.length} offering{selected.length === 1 ? '' : 's'}</button>
      </div>
      {confirming && instructor && (
        <ConfirmDialog title={`Assign ${selected.length} offering${selected.length === 1 ? '' : 's'} to ${instructor.full_name ?? instructor.ctug_id}?`}
          confirmLabel="Assign offerings" busyLabel="Assigning…" onClose={() => setConfirming(false)}
          body={<><p>All selected offerings are assigned together. If any offering is no longer available or already has an instructor,
            nothing is assigned. This action is audited.</p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">{selected.map((o) => <li key={o.offering_id}>{offeringLabel(o)}</li>)}</ul></>}
          confirm={async () => {
            const result = await assignOfferings({ instructor_account_id: instructor.account_id, semester_id: semesterId,
              offering_ids: selected.map((o) => o.offering_id) });
            onAssigned(`${result.assigned} offering${result.assigned === 1 ? ' was' : 's were'} assigned to ${instructorName(instructor)}.`);
          }}
          onDone={() => setConfirming(false)} />)}
    </section>
  );
}

type Dialog = { kind: 'reassign' | 'revoke' | 'history'; offering: Offering } | null;

function InstructorDetail({ semesterId, workload, writable, onClose, onChanged }: { semesterId: number; workload: Workload; writable: boolean;
  onClose: () => void; onChanged: (text: string) => void }) {
  const [rows, setRows] = useState<Offering[] | null>(null);
  const [failure, setFailure] = useState('');
  const [dialog, setDialog] = useState<Dialog>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let cancelled = false;
    instructorOfferings(semesterId, workload.account_id).then((r) => { if (!cancelled) setRows(r.results); })
      .catch((e: unknown) => { if (!cancelled) setFailure(configErrorText(e)); });
    return () => { cancelled = true; };
  }, [semesterId, workload.account_id, version]);
  const changed = (text: string) => { setDialog(null); setVersion((v) => v + 1); onChanged(text); };
  if (dialog?.kind === 'reassign') return <ReassignDialog offering={dialog.offering} onClose={() => setDialog(null)} onDone={(o) => changed(`${offeringLabel(o)} was reassigned.`)} />;
  if (dialog?.kind === 'revoke') return <RevokeDialog offering={dialog.offering} onClose={() => setDialog(null)} onDone={(o) => changed(`${offeringLabel(o)}: the assignment was revoked.`)} />;
  if (dialog?.kind === 'history') return <HistoryDialog offering={dialog.offering} onClose={() => setDialog(null)} />;
  return (
    <Modal open title={`Assignments of ${workload.full_name ?? workload.ctug_id}`} onClose={onClose}
      actions={<button type="button" className={secondaryButton} onClick={onClose}>Close</button>}>
      <p className="dashboard-muted">CTU-G ID {workload.ctug_id} · {workload.offering_count} offerings · {workload.subject_count} unique subjects
        {workload.eligible ? '' : ' · Not eligible now (reassign these offerings)'}</p>
      {rows === null && !failure && <p role="status" className="dashboard-muted">Loading assignments…</p>}
      <FailureText text={failure} />
      {rows && rows.length === 0 && <p className="dashboard-muted">No current assignments this semester.</p>}
      {rows && rows.length > 0 && (
        <ul className="space-y-2">{rows.map((o) => (
          <li key={o.offering_id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border p-2 text-sm">
            <span className="dashboard-heading min-w-0">{offeringLabel(o)}<span className="dashboard-muted block text-xs">{o.subject.title}</span></span>
            <span className="flex flex-wrap gap-2">
              {writable && <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'reassign', offering: o })}>Reassign<span className="sr-only"> {offeringLabel(o)}</span></button>}
              {writable && <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'revoke', offering: o })}>Revoke<span className="sr-only"> {offeringLabel(o)}</span></button>}
              <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'history', offering: o })}>History<span className="sr-only"> {offeringLabel(o)}</span></button>
            </span>
          </li>))}</ul>)}
    </Modal>
  );
}

export default function InstructorAssignmentsTab({ canAssign }: { canAssign: boolean }) {
  const ids = useId();
  const period = usePeriodSelection();
  const [notice, setNotice] = useState<Notice>(null);
  const [query, setQuery] = useState('');
  const q = useDebounced(query.trim());
  const [page, setPage] = useState(1);
  const [version, setVersion] = useState(0);
  const [list, setList] = useState<{ status: 'loading' } | { status: 'failed'; error: unknown }
    | { status: 'ready'; data: Awaited<ReturnType<typeof listWorkloads>> }>({ status: 'loading' });
  const [viewing, setViewing] = useState<Workload | null>(null);
  const semesterId = Number(period.semesterId) || 0;

  useEffect(() => {
    if (!semesterId) return undefined;
    let cancelled = false;
    listWorkloads(semesterId, { q: q || undefined, page }).then((data) => { if (!cancelled) setList({ status: 'ready', data }); })
      .catch((error: unknown) => { if (!cancelled) setList({ status: 'failed', error }); });
    return () => { cancelled = true; };
  }, [semesterId, q, page, version]);

  const open = period.semester ? period.semester.status === 'Draft' || period.semester.status === 'Active' : false;
  const writable = canAssign && Boolean(period.features?.teaching_assignments) && ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED && open;
  const reload = () => setVersion((v) => v + 1);

  return (
    <div className="space-y-4">
      <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-period`}>
        <h3 id={`${ids}-period`} className="dashboard-heading text-base font-semibold">Academic period</h3>
        <p className="dashboard-muted mt-1 mb-3 text-xs">One offering has at most one responsible instructor. Different instructors can teach the
          same subject through different MIS-coded offerings.</p>
        <PeriodPicker period={period} />
      </section>
      {period.semester && !writable && (
        <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm"><span aria-hidden="true" className="mr-2 font-bold">!</span>
          {open ? 'Instructor assignments are not enabled in this session.' : 'Closed and Archived semesters keep their assignments as history.'}</p>)}
      {period.semester && writable && (
        <AssignPanel key={`${semesterId}-${version}`} semesterId={semesterId}
          onAssigned={(text) => { setNotice({ kind: 'success', text }); reload(); }} />)}
      <NoticeBlock notice={notice} />
      {period.semester && (
        <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-list`}>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div><h3 id={`${ids}-list`} className="dashboard-heading text-base font-semibold">Instructors</h3>
              <p className="dashboard-muted mt-1 text-xs">Workload for {period.semester.label}, S.Y. {period.semester.school_year_label}.</p></div>
            <div role="search" aria-label="Instructors"><label className="dashboard-muted flex flex-col gap-1 text-xs font-medium">Search name or CTU-G ID
              <input type="search" value={query} maxLength={50} onChange={(e) => { setQuery(e.target.value); setPage(1); }} className={`${fieldClass} sm:w-56`} /></label></div>
          </div>
          {list.status === 'loading' && <p role="status" className="dashboard-muted mt-4 text-sm">Loading instructors…</p>}
          {list.status === 'failed' && <LoadFailure error={list.error} onRetry={reload} />}
          {list.status === 'ready' && list.data.results.length === 0 && (
            <p className="dashboard-muted mt-4 rounded-xl border border-dashed p-4 text-center text-sm">{q ? 'Nothing matches this search.' : 'No eligible instructors yet.'}</p>)}
          {list.status === 'ready' && list.data.results.length > 0 && (
            <DataTable caption="Instructors" rows={list.data.results} keyOf={(w) => w.account_id}
              columns={[{ header: 'Instructor name', key: true, cell: (w) => <>{w.full_name ?? 'Name not recorded'}{!w.eligible && <> <StatusBadge status="ineligible" /></>}</> },
                { header: 'CTU-G ID', cell: (w) => w.ctug_id },
                { header: 'Unique subjects', cell: (w) => <span className="tabular-nums">{w.subject_count}</span> },
                { header: 'Assigned offerings', cell: (w) => <span className="tabular-nums">{w.offering_count}</span> }]}
              actions={(w) => <button type="button" className={compactButton} onClick={() => setViewing(w)}>View assignments<span className="sr-only"> of {w.ctug_id}</span></button>} />)}
          {list.status === 'ready' && <Pager label="Instructors" page={page} hasNext={list.data.has_next} total={list.data.total} onPage={setPage} />}
        </section>)}
      {viewing && <InstructorDetail semesterId={semesterId} workload={viewing} writable={writable} onClose={() => setViewing(null)}
        onChanged={(text) => { setNotice({ kind: 'success', text }); reload(); }} />}
    </div>
  );
}
