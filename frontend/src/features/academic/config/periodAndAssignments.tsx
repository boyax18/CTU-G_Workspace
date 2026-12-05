/** Instructor subject assignments: the dependent School year -> Semester selection and the reassign / revoke /
 * history dialogs of one assigned subject of one class section. Reassignment ends the previous row and
 * creates a new one; nothing is overwritten. */
import { useEffect, useId, useState } from 'react';
import type { FormEvent } from 'react';
import Modal from '../../../components/common/Modal.tsx';
import {
  assignInstructor, assignmentHistory, configErrorText, correctMisCode, endAssignment, searchInstructors,
} from '../academicConfigurationApi.ts';
import type { Assignment, Instructor, Offering } from '../academicConfigurationApi.ts';
import { fieldClass, formatDateTime, primaryButton, secondaryButton } from '../academicStyles.ts';
import { normalizeMis } from '../misCode.ts';
import { ConfirmDialog, FailureText, LoadFailure } from './configUi.tsx';
import { classMisCodeError, instructorName, offeringLabel } from './configHelpers.ts';
import type { PeriodSelection } from './configHooks.ts';

export function PeriodPicker({ period }: { period: PeriodSelection }) {
  const ids = useId();
  if (period.failure) return <LoadFailure error={period.failure} onRetry={period.retry} />;
  if (period.semesters === null) return <p role="status" className="dashboard-muted text-sm">Loading school years…</p>;
  if (period.semesters.length === 0) {
    return <p className="dashboard-muted rounded-xl border border-dashed p-4 text-center text-sm">No school years exist yet. Create one in School years &amp; semesters first.</p>;
  }
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div><label htmlFor={`${ids}-year`} className="dashboard-muted mb-1 block text-xs font-medium">School year</label>
        <select id={`${ids}-year`} value={period.yearId} onChange={(e) => period.chooseYear(e.target.value)} className={fieldClass}>
          {period.years.map(([id, label]) => <option key={id} value={id}>S.Y. {label}</option>)}
        </select></div>
      <div><label htmlFor={`${ids}-semester`} className="dashboard-muted mb-1 block text-xs font-medium">Semester</label>
        <select id={`${ids}-semester`} value={period.semesterId} onChange={(e) => period.chooseSemester(e.target.value)} className={fieldClass}>
          {period.semesters.filter((s) => String(s.school_year_id) === period.yearId)
            .map((s) => <option key={s.semester_id} value={s.semester_id}>{s.label} ({s.status})</option>)}
        </select></div>
    </div>
  );
}

/** AC-R05: pending clearance requirements stay with the instructor who was assigned when the student
 * finished their setup. The Workspace has no audited way to transfer them, so the server refuses any
 * change that would strand them; the dialogs say so before the administrator tries. */
function PendingRequirementsBlock({ offering, action }: { offering: Offering; action: 'reassign' | 'revoke' }) {
  const n = offering.unresolved_requirements;
  if (!offering.assignment || n === 0) return null;
  return (
    <div role="alert" className="dashboard-error-block space-y-1 rounded-xl border p-3 text-sm">
      <p className="font-semibold">{action === 'revoke' ? 'This assignment cannot be revoked yet.' : 'This subject cannot be reassigned yet.'}</p>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs">
        <dt>Subject</dt><dd>{offering.subject.code} · {offering.subject.title} · {offering.section.name}</dd>
        <dt>MIS code</dt><dd className="tabular-nums">{offering.mis_code ?? 'Not recorded'}</dd>
        <dt>Current instructor</dt><dd>{instructorName(offering.assignment.instructor)}</dd>
        <dt>Pending requirements</dt><dd className="tabular-nums">{n}</dd>
      </dl>
      <p className="text-xs">{n === 1 ? 'A student\'s clearance requirement' : `${n} students' clearance requirements`} for this subject
        {n === 1 ? ' is' : ' are'} still pending with the current instructor. {action === 'revoke'
        ? 'Revoking would leave nobody who can act on them.' : 'The Workspace cannot transfer a pending requirement to another instructor.'}
        {' '}The assignment can change after the pending requirements are signed.</p>
    </div>
  );
}

const END_REASONS = [
  { value: 'instructor_unavailable', label: 'Instructor unavailable' },
  { value: 'schedule_change', label: 'Schedule change' },
  { value: 'assignment_error', label: 'Assignment entered in error' },
];

/** Assign (when unassigned) or reassign one subject of a class section: the current row is ended and kept in history. */
export function ReassignDialog({ offering, onClose, onDone }: { offering: Offering; onClose: () => void; onDone: (o: Offering) => void }) {
  const ids = useId();
  const [q, setQ] = useState('');
  const [results, setResults] = useState<Instructor[] | null>(null);
  const [choice, setChoice] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState('');
  const blocked = Boolean(offering.assignment) && offering.unresolved_requirements > 0;
  const load = (text: string) => searchInstructors(text, offering.semester.semester_id).then(setResults)
    .catch((error: unknown) => setFailure(configErrorText(error)));
  useEffect(() => { void load(''); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  async function search(event: FormEvent<HTMLFormElement>) { event.preventDefault(); setFailure(''); await load(q); }
  async function confirm() {
    if (choice === null) return;
    setBusy(true); setFailure('');
    try { onDone(await assignInstructor(offering.offering_id, choice, offering.assignment?.assignment_id ?? null)); }
    catch (error: unknown) { setFailure(configErrorText(error)); } finally { setBusy(false); }
  }
  return (
    <Modal open title={offering.assignment ? 'Reassign this subject?' : 'Assign an instructor?'} busy={busy} onClose={onClose}
      actions={<>
        <button type="button" className={secondaryButton} disabled={busy} onClick={onClose}>Cancel</button>
        <button type="button" className={primaryButton} disabled={busy || choice === null || blocked} onClick={() => void confirm()}>
          {busy ? 'Saving…' : offering.assignment ? 'Reassign' : 'Assign instructor'}</button>
      </>}>
      <p className="dashboard-heading font-semibold">{offeringLabel(offering)}</p>
      <PendingRequirementsBlock offering={offering} action="reassign" />
      {offering.assignment && !blocked && <p className="dashboard-muted">Current: {instructorName(offering.assignment.instructor)}. Their
        assignment ends and stays in history. Signed clearance decisions keep their signatory.</p>}
      {!blocked && <><form role="search" aria-label="Eligible instructors" onSubmit={(e) => void search(e)} className="flex flex-wrap items-end gap-2">
        <label className="dashboard-muted flex flex-1 flex-col gap-1 text-xs font-medium">Search name or CTU-G ID
          <input type="search" value={q} maxLength={50} onChange={(e) => setQ(e.target.value)} className={fieldClass} /></label>
        <button type="submit" className={secondaryButton}>Search</button>
      </form>
      {results === null && !failure && <p role="status" className="dashboard-muted">Loading eligible instructors…</p>}
      {results && results.length === 0 && <p className="dashboard-muted">No eligible instructor matches.</p>}
      {results && results.length > 0 && (
        <fieldset className="max-h-64 space-y-1 overflow-y-auto">
          <legend className="dashboard-muted text-xs font-medium">Eligible instructors</legend>
          {results.map((i) => (
            <label key={i.account_id} className="flex min-h-11 items-center gap-2">
              <input type="radio" name={`${ids}-instructor`} checked={choice === i.account_id} onChange={() => setChoice(i.account_id)} className="h-4 w-4" />
              <span className="dashboard-heading">{instructorName(i)}</span>
              {i.workload && <span className="dashboard-muted text-xs">· {i.workload.offering_count} assigned subjects this semester</span>}
            </label>))}
        </fieldset>)}
      <p className="dashboard-muted text-xs">Only approved, active accounts with a current Instructor role are listed. This is audited.</p></>}
      <FailureText text={failure} />
    </Modal>
  );
}

export function RevokeDialog({ offering, onClose, onDone }: { offering: Offering; onClose: () => void; onDone: (o: Offering) => void }) {
  const [reason, setReason] = useState('');
  const ids = useId();
  const assignment = offering.assignment as Assignment;
  const blocked = offering.unresolved_requirements > 0;
  return (
    <ConfirmDialog title="Revoke this instructor assignment?" confirmLabel="Revoke assignment" busyLabel="Saving…" destructive
      confirmDisabled={!reason || blocked} onClose={onClose}
      confirm={async () => { onDone(await endAssignment(offering.offering_id, assignment.assignment_id, reason)); }}
      onDone={() => undefined}
      body={blocked ? <PendingRequirementsBlock offering={offering} action="revoke" /> : <>
        <p>{instructorName(assignment.instructor)} will no longer teach {offering.subject.code} ({offering.section.name}). The assignment stays
          in history, and students cannot complete their enrollment verification with this subject until a new instructor is assigned. This action is audited.</p>
        <label htmlFor={`${ids}-reason`} className="dashboard-muted mb-1 block text-xs font-medium">Reason</label>
        <select id={`${ids}-reason`} value={reason} onChange={(e) => setReason(e.target.value)} className={fieldClass}>
          <option value="">Choose a reason</option>
          {END_REASONS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
        </select>
      </>} />
  );
}

/** MT-05: enter or correct the MIS code of ONE class. Only offered while no Student record references the class
 * (``mis_code_editable``); the Subject, other sections and other semesters are never changed. */
export function MisCodeDialog({ offering, onClose, onDone }: { offering: Offering; onClose: () => void; onDone: (o: Offering) => void }) {
  const ids = useId();
  const [value, setValue] = useState(offering.mis_code ?? '');
  const [touched, setTouched] = useState(false);
  const error = classMisCodeError(value);
  const unchanged = normalizeMis(value) === offering.mis_code;
  const shown = touched && error;
  return (
    <ConfirmDialog title={offering.mis_code === null ? 'Enter the MIS code of this class?' : 'Correct the MIS code of this class?'}
      confirmLabel="Save MIS code" busyLabel="Saving…" confirmDisabled={Boolean(error) || unchanged} onClose={onClose}
      confirm={async () => { onDone(await correctMisCode(offering.offering_id, normalizeMis(value), offering.mis_code)); }}
      onDone={() => undefined}
      body={<>
        <p>{offering.subject.code} · {offering.subject.title} · {offering.section.name} · {offering.semester.label}, S.Y.
          {' '}{offering.semester.school_year_label}. The code belongs to this class only: the Subject, other class sections and other
          semesters keep theirs. Once a Student selects or enrolls in this class, its code can no longer change. This action is audited.</p>
        <label htmlFor={`${ids}-mis`} className="dashboard-muted mb-1 block text-xs font-medium">MIS code</label>
        <input id={`${ids}-mis`} type="text" value={value} maxLength={40} autoComplete="off" autoCapitalize="none" spellCheck={false}
          aria-invalid={shown ? true : undefined} aria-describedby={shown ? `${ids}-mis-error` : undefined}
          onChange={(e) => { setValue(e.target.value); setTouched(true); }} className={`${fieldClass} type-code`} />
        {shown && <p id={`${ids}-mis-error`} className="dashboard-error mt-1 text-xs">{error}</p>}
      </>} />
  );
}

export function HistoryDialog({ offering, onClose }: { offering: Offering; onClose: () => void }) {
  const [rows, setRows] = useState<Assignment[] | null>(null);
  const [failure, setFailure] = useState('');
  useEffect(() => {
    let cancelled = false;
    assignmentHistory(offering.offering_id).then((r) => { if (!cancelled) setRows(r); })
      .catch((error: unknown) => { if (!cancelled) setFailure(configErrorText(error)); });
    return () => { cancelled = true; };
  }, [offering.offering_id]);
  return (
    <Modal open title="Assignment history" onClose={onClose}
      actions={<button type="button" className={secondaryButton} onClick={onClose}>Close</button>}>
      <p className="dashboard-heading font-semibold">{offeringLabel(offering)}</p>
      {rows === null && !failure && <p role="status" className="dashboard-muted">Loading history…</p>}
      <FailureText text={failure} />
      {rows && rows.length === 0 && <p className="dashboard-muted">No instructor has been assigned yet.</p>}
      {rows && rows.length > 0 && (
        <ol className="space-y-2">{rows.map((a) => (
          <li key={a.assignment_id} className="rounded-xl border p-2">
            <p className="dashboard-heading">{instructorName(a.instructor)}</p>
            <p className="dashboard-muted text-xs">{a.status} · assigned {a.assigned_at ? formatDateTime(a.assigned_at) : 'not recorded'}
              {a.ended_at ? ` · ended ${formatDateTime(a.ended_at)}` : ''}{a.end_reason ? ` (${a.end_reason.replace(/_/g, ' ')})` : ''}</p>
          </li>))}
        </ol>)}
    </Modal>
  );
}
