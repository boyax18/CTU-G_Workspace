/** WF-06 CL-08 Clearance monitoring: the School Admin's campus-wide, read-only view of clearance progress.
 *
 * Filters: school year, semester, course, class section and status (cleared, in progress, pending requests,
 * rejected requests, unsettled fee), plus search. Each clearance opens its requirement-level evidence: who signed,
 * in which role, manually or automatically, when, and the historical signatory recorded with the approval. There is
 * no signing authority and no signature image here. Closed semesters stay actionable for their signatories and
 * archived semesters are protected (shown as such). Earlier School Admin final approvals are listed as legacy records
 * only; they are not authority.
 *
 * INT-02: the "Correction required" status lists clearances a payment reversal returned from Cleared to In progress;
 * the details add what each reversal withdrew and every completion with its validity (no reason text, no account). */
import { useEffect, useId, useMemo, useState } from 'react';
import DashboardSearchField from '../../components/dashboard/DashboardSearchField';
import Modal from '../../components/common/Modal';
import { FailureText, Pager } from '../academic/config/configUi';
import { fieldClass, formatDateTime, secondaryButton } from '../academic/academicStyles';
import { formatPeso } from '../finance/financeFormat';
import { SETTLEMENT_TEXT, clearanceErrorText, getMonitoringDetail, getMonitoringList, getMonitoringOptions } from './clearanceApi';
import type { MonitoringDetail, MonitoringOptions, MonitoringPage, MonitoringStatus } from './clearanceApi';
import { ClearanceStatusBadge, Figure, RequirementTable } from './clearanceUi';
import { periodLabel } from './clearanceFormat';

const STATUS_LABEL: Record<MonitoringStatus, string> = {
  cleared: 'Cleared', uncleared: 'In progress', pending: 'With pending requests', rejected: 'With rejected requests',
  unsettled: 'Fee not settled', correction: 'Correction required',
};
const FEE_STATUS: Record<string, string> = { Paid: 'Paid', Partial: 'Partial', Unpaid: 'Unpaid', missing: 'No fee obligation' };

function useDebounced(value: string, delay = 300) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => { const timer = setTimeout(() => setDebounced(value), delay); return () => clearTimeout(timer); }, [value, delay]);
  return debounced;
}

function DetailDialog({ clearanceId, onClose }: { clearanceId: number; onClose: () => void }) {
  const [state, setState] = useState<{ detail?: MonitoringDetail; failure?: string } | null>(null);
  useEffect(() => {
    let cancelled = false;
    getMonitoringDetail(clearanceId).then((detail) => { if (!cancelled) setState({ detail }); })
      .catch((error: unknown) => { if (!cancelled) setState({ failure: clearanceErrorText(error) }); });
    return () => { cancelled = true; };
  }, [clearanceId]);
  const detail = state?.detail;
  const active = detail?.requirements.filter((row) => row.state !== 'Superseded' && row.state !== 'Legacy') ?? [];
  const history = detail?.requirements.filter((row) => row.state === 'Superseded' || row.state === 'Legacy') ?? [];
  return <Modal open title="Clearance details" onClose={onClose}
    actions={<button type="button" className={secondaryButton} onClick={onClose}>Close</button>}>
    {!state && <p role="status" className="dashboard-muted text-sm">Loading clearance…</p>}
    <FailureText text={state?.failure ?? ''} />
    {detail && <div className="space-y-4 text-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="dashboard-heading font-semibold">{detail.student.full_name ?? detail.student.ctug_id}
          <span className="dashboard-muted block text-xs font-normal"><span className="type-id">{detail.student.ctug_id}</span> · {detail.course_year_section} ·{' '}
            {periodLabel(detail.semester)}</span></p>
        <span className="flex flex-wrap gap-1"><ClearanceStatusBadge status={detail.status} />
          {detail.archived && <span className="dashboard-status-label whitespace-nowrap dashboard-muted border-dashed"><span aria-hidden="true">▣</span>Archived · protected</span>}</span>
      </div>
      <dl className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-2 xl:grid-cols-3">
        <Figure label="Organizational fee" value={SETTLEMENT_TEXT[detail.settlement.state]}
          note={detail.settlement.fee !== null ? <>Paid {formatPeso(detail.settlement.paid)} of {formatPeso(detail.settlement.fee)}
            {detail.settlement.reversed_payments > 0 && ` · ${detail.settlement.reversed_payments} reversed (not counted)`}</> : undefined} />
        <Figure label="Signatures" value={`${detail.progress.signed} of ${detail.progress.total}`}
          note={`${detail.progress.pending} pending · ${detail.progress.rejected} rejected`} />
        <Figure label="Completed" value={detail.cleared_at ? formatDateTime(detail.cleared_at) : '—'}
          note={detail.final_signoff ? `Final approval: ${detail.final_signoff.signer ?? 'recorded signer'}${detail.final_signoff.role ? ` (${detail.final_signoff.role})` : ''}` : undefined} />
      </dl>
      {detail.correction.required && <p role="status" className="dashboard-warning rounded-xl border p-3">
        <span aria-hidden="true" className="mr-2 font-bold">!</span>Correction required: a payment reversal
        {detail.correction.reversal_reference && <> (<span className="type-id">{detail.correction.reversal_reference}</span>)</>} invalidated
        this completed clearance. It completes again only after the fee is settled and the Department Chairperson approves again.</p>}
      <RequirementTable caption="Requirement evidence" rows={active} people />
      {detail.reconciliations.length > 0 && <section aria-label="Payment reversals" className="space-y-2">
        <h4 className="dashboard-heading text-sm font-semibold">Payment reversals</h4>
        <ul className="space-y-1">{detail.reconciliations.map((row) => <li key={`${row.reversal_reference}-${row.recorded_at}`}
          className="dashboard-muted rounded-xl border p-2 text-xs">
          <span className="dashboard-heading type-id">{row.reversal_reference}</span>
          {row.recorded_at && <> · <time dateTime={row.recorded_at}>{formatDateTime(row.recorded_at)}</time></>}
          {' · '}{[row.treasurer_approval_withdrawn && 'Treasurer approval withdrawn',
            row.final_approval_withdrawn && 'final approval withdrawn', row.completion_invalidated && 'completion invalidated']
            .filter(Boolean).join(', ') || 'no approval affected'}
          {row.later_enrollments > 0 && ` · ${row.later_enrollments} later enrollment${row.later_enrollments === 1 ? '' : 's'} kept unchanged`}
        </li>)}</ul>
      </section>}
      {detail.completions.length > 0 && <section aria-label="Completions" className="space-y-2">
        <h4 className="dashboard-heading text-sm font-semibold">Completions</h4>
        <ul className="space-y-1">{detail.completions.map((row) => <li key={row.sequence} className="dashboard-muted text-xs">
          <span className="dashboard-heading">Completion {row.sequence}</span>
          {row.cleared_at && <> · <time dateTime={row.cleared_at}>{formatDateTime(row.cleared_at)}</time></>}
          {row.valid ? ' · currently valid' : <> · not valid{row.invalidated_at && <> since <time dateTime={row.invalidated_at}>{formatDateTime(row.invalidated_at)}</time></>}</>}
        </li>)}</ul>
      </section>}
      {history.length > 0 && <section aria-label="Earlier records" className="space-y-2">
        <h4 className="dashboard-heading text-sm font-semibold">Earlier records</h4>
        <RequirementTable caption="Earlier clearance records" rows={history} people />
      </section>}
      {detail.legacy_school_admin_signoffs > 0 && <p className="dashboard-muted text-xs">
        {detail.legacy_school_admin_signoffs} earlier School Admin final approval{detail.legacy_school_admin_signoffs === 1 ? ' is' : 's are'} kept
        as a legacy record. It is not authority: the Department Chairperson completes a clearance.</p>}
      <p className="dashboard-muted text-xs">Read only. Signature images are not shown here, and nothing can be signed or changed from this page.</p>
    </div>}
  </Modal>;
}

export default function ClearanceMonitoringPanel() {
  const ids = useId();
  const [options, setOptions] = useState<{ data?: MonitoringOptions; failure?: string } | null>(null);
  const [optionsRetry, setOptionsRetry] = useState(0);
  const [schoolYearId, setSchoolYearId] = useState('');
  const [semesterId, setSemesterId] = useState('');
  const [courseId, setCourseId] = useState('');
  const [sectionId, setSectionId] = useState('');
  const [status, setStatus] = useState<MonitoringStatus | ''>('');
  const [search, setSearch] = useState('');
  const q = useDebounced(search);
  const [page, setPage] = useState(1);
  const [retry, setRetry] = useState(0);
  const [result, setResult] = useState<{ key: string; data?: MonitoringPage; failure?: string } | null>(null);
  const [viewing, setViewing] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    getMonitoringOptions().then((data) => {
      if (cancelled) return;
      setOptions({ data });
      const first = data.semesters.find((s) => s.status === 'Active') ?? data.semesters[0];
      if (first) { setSemesterId(String(first.semester_id)); setSchoolYearId(String(first.school_year_id)); }
    }).catch((error: unknown) => { if (!cancelled) setOptions({ failure: clearanceErrorText(error) }); });
    return () => { cancelled = true; };
  }, [optionsRetry]);

  const key = JSON.stringify([semesterId, schoolYearId, courseId, sectionId, status, q, page, retry]);
  useEffect(() => {
    if (!semesterId) return undefined;
    let cancelled = false;
    getMonitoringList({ semesterId: Number(semesterId), schoolYearId: schoolYearId ? Number(schoolYearId) : null,
      courseId: courseId ? Number(courseId) : null, sectionId: sectionId ? Number(sectionId) : null, status, q, page })
      .then((data) => { if (!cancelled) setResult({ key, data }); })
      .catch((error: unknown) => { if (!cancelled) setResult({ key, failure: clearanceErrorText(error) }); });
    return () => { cancelled = true; };
  }, [key, semesterId, schoolYearId, courseId, sectionId, status, q, page]);

  const data = options?.data;
  const semesters = useMemo(() => (data?.semesters ?? []).filter((s) => !schoolYearId || String(s.school_year_id) === schoolYearId),
    [data, schoolYearId]);
  const sections = useMemo(() => (data?.sections ?? []).filter((s) => !courseId || String(s.course_id) === courseId), [data, courseId]);
  const current = result?.key === key ? result : null;
  const list = current?.data ?? result?.data;
  const reset = (change: () => void) => { change(); setPage(1); };

  if (options?.failure) {
    return <div className="space-y-2"><FailureText text={options.failure} />
      <button type="button" className={secondaryButton} onClick={() => { setOptions(null); setOptionsRetry((v) => v + 1); }}>Try again</button></div>;
  }
  if (!data) return <p role="status" className="dashboard-muted text-sm">Loading clearance monitoring…</p>;
  if (!data.semesters.length) {
    return <p className="dashboard-panel dashboard-muted rounded-2xl border p-4 text-sm sm:p-5">No semester has clearance records yet.</p>;
  }
  return <div className="space-y-5">
    <section aria-label="Filters" className="dashboard-panel grid gap-3 rounded-2xl border p-4 sm:grid-cols-2 sm:p-5 lg:grid-cols-3">
      <div>
        <label htmlFor={`${ids}-year`} className="dashboard-field-label mb-1">School year</label>
        <select id={`${ids}-year`} className={fieldClass} value={schoolYearId} onChange={(event) => reset(() => {
          const year = event.target.value;
          setSchoolYearId(year);
          const first = data.semesters.find((s) => !year || String(s.school_year_id) === year);
          if (first && (year && !data.semesters.some((s) => String(s.semester_id) === semesterId && String(s.school_year_id) === year))) {
            setSemesterId(String(first.semester_id));
          }
        })}>
          <option value="">All school years</option>
          {data.school_years.map((year) => <option key={year.school_year_id} value={year.school_year_id}>{year.label}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor={`${ids}-semester`} className="dashboard-field-label mb-1">Semester</label>
        <select id={`${ids}-semester`} className={fieldClass} value={semesterId}
          onChange={(event) => reset(() => setSemesterId(event.target.value))}>
          {semesters.map((s) => <option key={s.semester_id} value={s.semester_id}>{periodLabel(s)} · {s.status}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor={`${ids}-status`} className="dashboard-field-label mb-1">Status</label>
        <select id={`${ids}-status`} className={fieldClass} value={status}
          onChange={(event) => reset(() => setStatus(event.target.value as MonitoringStatus | ''))}>
          <option value="">All statuses</option>
          {data.statuses.map((value) => <option key={value} value={value}>{STATUS_LABEL[value]}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor={`${ids}-course`} className="dashboard-field-label mb-1">Course</label>
        <select id={`${ids}-course`} className={fieldClass} value={courseId}
          onChange={(event) => reset(() => { setCourseId(event.target.value); setSectionId(''); })}>
          <option value="">All courses</option>
          {data.courses.map((course) => <option key={course.course_id} value={course.course_id}>{course.code} · {course.name}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor={`${ids}-section`} className="dashboard-field-label mb-1">Class section</label>
        <select id={`${ids}-section`} className={fieldClass} value={sectionId}
          onChange={(event) => reset(() => setSectionId(event.target.value))}>
          <option value="">All class sections</option>
          {sections.map((section) => <option key={section.section_id} value={section.section_id}>{section.name}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor={`${ids}-search`} className="dashboard-field-label mb-1">Search</label>
        <DashboardSearchField id={`${ids}-search`} value={search} maxLength={60} placeholder="Name or CTU-G ID"
          onChange={(event) => reset(() => setSearch(event.target.value))} />
      </div>
    </section>

    {list && <dl className="grid gap-3 sm:grid-cols-3">
      <Figure label="Clearances" value={list.summary.clearances} note={periodLabel(list.semester)} />
      <Figure label="Cleared" value={list.summary.cleared} />
      <Figure label="In progress" value={list.summary.uncleared}
        note={list.summary.correction_required > 0 ? `${list.summary.correction_required} need correction after a payment reversal` : undefined} />
    </dl>}
    {list?.semester.status === 'Archived' && <p className="dashboard-muted text-sm">This semester is archived. Its clearance records are protected and can no longer change.</p>}
    {list?.semester.status === 'Closed' && <p className="dashboard-muted text-sm">This semester is closed. Its clearances can still be completed by their signatories.</p>}

    {!list && !current?.failure && <p role="status" className="dashboard-muted text-sm">Loading clearances…</p>}
    {current?.failure && <div className="space-y-2"><FailureText text={current.failure} />
      <button type="button" className={secondaryButton} onClick={() => setRetry((v) => v + 1)}>Try again</button></div>}
    {list && list.results.length === 0 && !current?.failure && <p className="dashboard-panel dashboard-muted rounded-2xl border p-4 text-sm sm:p-5">No clearances match these filters.</p>}
    {list && list.results.length > 0 && <div className={`dashboard-table-scroll relative overflow-x-auto ${current ? '' : 'pointer-events-none opacity-60'}`}
      role="region" aria-label="Clearances" tabIndex={0} aria-busy={!current}>
      <table className="dashboard-record-table w-full min-w-[760px] text-left text-sm">
        <caption className="sr-only">Clearances</caption>
        <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
          <th scope="col" className="px-2 py-3">Student</th>
          <th scope="col" className="px-2 py-3">Course, year &amp; section</th>
          <th scope="col" className="px-2 py-3">Organizational fee</th>
          <th scope="col" className="px-2 py-3">Signatures</th>
          <th scope="col" className="px-2 py-3">Status</th>
          <th scope="col" className="px-2 py-3 text-right">Actions</th>
        </tr></thead>
        <tbody>{list.results.map((row) => <tr key={row.clearance_id} className="border-b align-top last:border-0">
          <th scope="row" className="dashboard-heading px-2 py-3 font-semibold">{row.student.full_name ?? row.student.ctug_id}
            <span className="dashboard-muted type-id block text-xs font-normal">{row.student.ctug_id}</span></th>
          <td className="dashboard-muted px-2 py-3">{row.course_year_section}</td>
          <td className="dashboard-muted px-2 py-3">{FEE_STATUS[row.settlement.status] ?? row.settlement.status}
            {row.settlement.fee !== null && <span className="block text-xs">{formatPeso(row.settlement.paid)} of {formatPeso(row.settlement.fee)}</span>}</td>
          <td className="dashboard-muted px-2 py-3">{row.progress.signed} of {row.progress.total}
            {(row.pending > 0 || row.rejected > 0) && <span className="block text-xs">{row.pending} pending · {row.rejected} rejected</span>}</td>
          <td className="px-2 py-3"><ClearanceStatusBadge status={row.status} />
            {row.correction_required && <span className="dashboard-status-label dashboard-warning mt-1 whitespace-nowrap"><span aria-hidden="true">!</span>Correction required</span>}</td>
          <td className="px-2 py-3"><div className="flex justify-end">
            <button type="button" className={secondaryButton} aria-label={`View clearance of ${row.student.full_name ?? row.student.ctug_id}`}
              onClick={() => setViewing(row.clearance_id)}>View</button></div></td>
        </tr>)}</tbody>
      </table>
    </div>}
    {list && <Pager label="Clearances" page={list.page} total={list.total} loading={!current}
      hasNext={list.page * list.page_size < list.total} onPage={setPage} />}
    {viewing !== null && <DetailDialog clearanceId={viewing} onClose={() => setViewing(null)} />}
  </div>;
}
