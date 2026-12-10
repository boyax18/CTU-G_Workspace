import { useEffect, useId, useRef, useState } from 'react';
import DashboardSearchField from '../../components/dashboard/DashboardSearchField';
import { usePeriodSelection } from '../academic/config/configHooks';
import { ConfirmDialog, DataTable, FailureText, NoticeBlock, Pager, StatusBadge } from '../academic/config/configUi';
import { PeriodPicker } from '../academic/config/periodAndAssignments';
import { formatDateTime, primaryButton, secondaryButton } from '../academic/academicStyles';
import {
  appointmentErrorText, assignAppointment, copyAppointments, getAppointmentConfiguration,
  getAppointmentHistory, listAppointmentPeriods, POSITION_LABELS, searchAppointmentAccounts,
} from './appointmentApi';
import type { AccountRef, AppointmentConfiguration, AppointmentHistoryPage, CopyOption, PositionAssignment } from './appointmentApi';

const COPY_STATUS: Record<CopyOption['state'], string> = {
  available: 'Ready to copy', ineligible: 'No longer eligible', occupied: 'Already assigned this semester',
  unassigned: 'Unassigned in the previous semester',
};

function accountLabel(account: AccountRef) {
  return account.full_name ? `${account.full_name} (${account.ctug_id})` : account.ctug_id;
}

function AssignDialog({ semesterId, position, recovery, onClose, onSaved }: {
  semesterId: number; position: PositionAssignment; recovery: boolean; onClose: () => void;
  onSaved: (value: AppointmentConfiguration) => void;
}) {
  const ids = useId();
  const [query, setQuery] = useState('');
  const [choice, setChoice] = useState<AccountRef | null>(null);
  const [results, setResults] = useState<AccountRef[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [failure, setFailure] = useState('');
  const name = POSITION_LABELS[position.position];
  const action = position.account ? 'Replace' : 'Assign';

  async function search() {
    setSearching(true); setFailure(''); setResults(null); setChoice(null);
    try { setResults(await searchAppointmentAccounts(semesterId, position.position, query.trim())); }
    catch (error) { setFailure(appointmentErrorText(error)); }
    finally { setSearching(false); }
  }

  return <ConfirmDialog title={recovery ? `Reassign pending ${name} requirements?` : `${action} ${name}?`}
    confirmLabel={recovery ? 'Reassign pending requirements' : `${action} signatory`} busyLabel="Saving…"
    confirmDisabled={searching || !choice || choice.account_id === position.account?.account_id}
    errorText={appointmentErrorText} onClose={onClose}
    confirm={async () => {
      if (choice) {
        const value = await assignAppointment(semesterId, position.position, choice.account_id, position.appointment_id, recovery);
        onSaved(value);
      }
    }} onDone={onClose}
    body={<div className="space-y-3">
      {recovery && <p className="dashboard-muted">This change applies to eligible, unfinished requirements for this position and semester.</p>}
      {position.account && <p className="dashboard-muted">Current signatory {accountLabel(position.account)}. The previous appointment will remain in history.</p>}
      <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => {
        event.preventDefault(); if (!searching && query.trim()) void search();
      }}>
        <label className="dashboard-field-label min-w-0 flex-1" htmlFor={`${ids}-search`}>Name or CTU-G ID
          <DashboardSearchField id={`${ids}-search`} aria-controls={`${ids}-results`} value={query} maxLength={50}
            disabled={searching} onChange={(event) => {
              setQuery(event.target.value); setChoice(null); setResults(null); setFailure('');
            }} />
        </label>
        <button type="submit" className={secondaryButton} disabled={searching || !query.trim()}>Search</button>
      </form>
      <FailureText text={failure} />
      <div id={`${ids}-results`}>
        {searching && <p role="status" className="dashboard-muted">Searching eligible accounts…</p>}
        {results?.length === 0 && <p role="status" className="dashboard-muted">No eligible accounts match.</p>}
        {!!results?.length && <fieldset className="min-w-0 space-y-1 rounded-xl border p-3">
          <legend className="dashboard-heading px-1 text-sm font-semibold">Eligible accounts</legend>
          <div className="max-h-56 overflow-y-auto">
            {results.map((account) => <label key={account.account_id} className="dashboard-heading flex min-h-11 items-center gap-2">
              <input type="radio" name={`${ids}-account`} checked={choice?.account_id === account.account_id}
                disabled={account.account_id === position.account?.account_id} onChange={() => setChoice(account)} />
              <span className="min-w-0 break-words">{accountLabel(account)}{account.account_id === position.account?.account_id ? ' (current)' : ''}</span>
            </label>)}
          </div>
        </fieldset>}
      </div>
    </div>} />;
}

function AppointmentHistory({ semesterId }: { semesterId: number }) {
  const [page, setPage] = useState(1);
  const [retry, setRetry] = useState(0);
  const [result, setResult] = useState<{ key: string; data?: AppointmentHistoryPage; failure?: string } | null>(null);
  const key = `${page}:${retry}`;
  useEffect(() => {
    let cancelled = false;
    getAppointmentHistory(semesterId, page).then((data) => {
      if (!cancelled) setResult({ key, data });
    }).catch((error: unknown) => {
      if (!cancelled) setResult({ key, failure: appointmentErrorText(error) });
    });
    return () => { cancelled = true; };
  }, [semesterId, page, key]);
  const current = result?.key === key ? result : null;
  const data = current?.data;
  return <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-label="Appointment history">
    <h2 className="dashboard-heading type-section">Appointment history</h2>
    {!current && <p role="status" className="dashboard-muted mt-2 text-sm">Loading appointment history…</p>}
    {current?.failure && <div className="mt-2 space-y-2"><FailureText text={current.failure} />
      <button type="button" className={secondaryButton} onClick={() => setRetry((v) => v + 1)}>Try again</button></div>}
    {data && (data.results.length ? <>
      <DataTable caption="Appointment history" rows={data.results} keyOf={(row) => row.appointment_id} columns={[
        { header: 'Position', cell: (row) => POSITION_LABELS[row.position], key: true },
        { header: 'Signatory', cell: (row) => accountLabel(row.account) },
        { header: 'Appointed', cell: (row) => <><span className="type-code">{formatDateTime(row.appointed_at)}</span><br />{accountLabel(row.appointed_by)}</> },
        { header: 'Status', cell: (row) => row.ended_at && row.ended_by
          ? <>Replaced <span className="type-code">{formatDateTime(row.ended_at)}</span><br />{accountLabel(row.ended_by)}</>
          : <StatusBadge status="Active" /> },
        { header: 'Copy source', cell: (row) => row.copied_from ? `${row.copied_from.label}, ${row.copied_from.school_year_label}` : '—' },
      ]} />
      <Pager label="Appointment history" page={page} total={data.total} onPage={setPage}
        hasNext={page < 500 && page * data.page_size < data.total} />
    </> : <p className="dashboard-muted mt-2 text-sm">No appointments recorded for this semester.</p>)}
  </section>;
}

function SemesterConfiguration({ semesterId }: { semesterId: number }) {
  const [data, setData] = useState<AppointmentConfiguration | null>(null);
  const [failure, setFailure] = useState('');
  const [notice, setNotice] = useState('');
  const [revision, setRevision] = useState(0);
  const [reloadKey, setReloadKey] = useState(0);
  const [selected, setSelected] = useState<PositionAssignment | null>(null);
  const [copyOpen, setCopyOpen] = useState(false);
  const dialogTrigger = useRef<HTMLButtonElement | null>(null);
  useEffect(() => {
    let cancelled = false;
    getAppointmentConfiguration(semesterId).then((value) => {
      if (!cancelled) { setData(value); setFailure(''); }
    }).catch((error: unknown) => {
      if (!cancelled) setFailure(appointmentErrorText(error));
    });
    return () => { cancelled = true; };
  }, [semesterId, reloadKey]);

  function reload() {
    setData(null); setFailure(''); setNotice(''); setReloadKey((v) => v + 1); setRevision((v) => v + 1);
  }

  function saved(value: AppointmentConfiguration, message: string) {
    setData(value); setNotice(message); setRevision((v) => v + 1);
  }

  function closeDialog() {
    setSelected(null); setCopyOpen(false);
    const trigger = dialogTrigger.current;
    dialogTrigger.current = null;
    // The native dialog makes the parent inert until React removes it.
    requestAnimationFrame(() => { if (trigger?.isConnected) trigger.focus(); });
  }

  const previous = data?.previous;
  const copyIds = previous?.positions.flatMap((slot) => slot.state === 'available' && slot.appointment_id !== null ? [slot.appointment_id] : []) ?? [];
  return <>
    <section className="dashboard-panel space-y-4 rounded-2xl border p-4 sm:p-5" aria-label="Current signatories">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="dashboard-heading type-section">Current signatories</h2>
        <button type="button" className={secondaryButton} onClick={reload} disabled={!data && !failure}>Reload</button>
      </div>
      <NoticeBlock notice={notice ? { kind: 'success', text: notice } : null} />
      <FailureText text={failure} />
      {!data && !failure && <p role="status" className="dashboard-muted text-sm">Loading signatories…</p>}
      {data && <>
        {!data.editable && <p className="dashboard-muted text-sm">This semester is {data.semester.status.toLowerCase()}. {data.recoverable_positions.length
          ? 'Eligible pending requirements can be reassigned.' : 'Its appointments are read-only.'}</p>}
        <ul className="grid gap-3 sm:grid-cols-2">
          {data.positions.map((position) => <li key={position.position} className="min-w-0 space-y-2 rounded-xl border p-3">
            <h3 className="dashboard-heading font-semibold">{POSITION_LABELS[position.position]}</h3>
            {position.account ? <>
              <p className="dashboard-heading break-words">{position.account.full_name ?? position.account.ctug_id}</p>
              {position.account.full_name && <p className="dashboard-muted type-code text-sm">{position.account.ctug_id}</p>}
              {!position.eligible && <p className="dashboard-error text-sm">No longer eligible</p>}
            </> : <StatusBadge status="unassigned" />}
            {data.editable && <div><button type="button" className={secondaryButton} onClick={(event) => {
              dialogTrigger.current = event.currentTarget; setSelected(position);
            }}
              aria-label={`${position.account ? 'Replace' : 'Assign'} ${POSITION_LABELS[position.position]}`}>
              {position.account ? 'Replace' : 'Assign'}</button></div>}
            {data.recoverable_positions.includes(position.position) && <div><button type="button" className={secondaryButton}
              aria-label={`Recover pending ${POSITION_LABELS[position.position]} requirements`} onClick={(event) => {
                dialogTrigger.current = event.currentTarget; setSelected(position);
              }}>Recover pending</button></div>}
          </li>)}
        </ul>
      </>}
    </section>
    {data?.editable && <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label="Copy previous semester">
      <h2 className="dashboard-heading type-section">Copy previous semester</h2>
      {previous ? <>
        <p className="dashboard-muted text-sm">{previous.semester.label}, S.Y. {previous.semester.school_year_label}. Only vacant positions with eligible signatories can be copied.</p>
        <ul className="space-y-2 text-sm">
          {previous.positions.map((slot) => <li key={slot.position} className="break-words">
            <strong className="dashboard-heading">{POSITION_LABELS[slot.position]}</strong>
            {slot.account && <span className="dashboard-heading"> · {accountLabel(slot.account)}</span>}
            <span className="dashboard-muted"> · {COPY_STATUS[slot.state]}</span>
          </li>)}
        </ul>
        <button type="button" className={primaryButton} disabled={!copyIds.length} onClick={(event) => {
          dialogTrigger.current = event.currentTarget; setCopyOpen(true);
        }}>Copy eligible appointments</button>
      </> : <p className="dashboard-muted text-sm">No previous semester exists.</p>}
    </section>}
    {data && <AppointmentHistory key={revision} semesterId={semesterId} />}
    {selected && <AssignDialog semesterId={semesterId} position={selected} recovery={data?.semester.status === 'Closed'} onClose={closeDialog}
      onSaved={(value) => saved(value, `${POSITION_LABELS[selected.position]} appointment saved.`)} />}
    {copyOpen && previous && <ConfirmDialog title="Copy eligible appointments?" confirmLabel="Copy appointments" busyLabel="Copying…"
      onClose={closeDialog} onDone={closeDialog} errorText={appointmentErrorText}
      confirm={async () => {
        const value = await copyAppointments(semesterId, previous.semester.semester_id, copyIds);
        saved(value, `Copied ${copyIds.length} ${copyIds.length === 1 ? 'appointment' : 'appointments'}.`);
      }} body={<p className="dashboard-muted">Copy {copyIds.length} eligible {copyIds.length === 1 ? 'appointment' : 'appointments'} into vacant positions in this semester.</p>} />}
  </>;
}

export default function SignatoryConfigurationPanel() {
  const period = usePeriodSelection(listAppointmentPeriods);
  return <div className="space-y-5">
    <section className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-5" aria-label="Academic period">
      <h2 className="dashboard-heading type-section">Academic period</h2>
      <p className="dashboard-muted text-sm">These four appointments apply campus-wide for the selected semester.</p>
      {period.failure ? <div className="space-y-2"><FailureText text={appointmentErrorText(period.failure)} />
        <button type="button" className={secondaryButton} onClick={period.retry}>Try again</button></div> : <PeriodPicker period={period} />}
    </section>
    {period.semester && <SemesterConfiguration key={period.semester.semester_id} semesterId={period.semester.semester_id} />}
  </div>;
}
