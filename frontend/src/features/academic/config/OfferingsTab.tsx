/** Subject offerings (academic.periods.manage + offering write switch): actual MIS-coded classes of a
 * semester. Curriculum generation creates EVERY missing prescribed offering of a section together
 * (AC-R03); a separate action adds one prescribed offering; the readiness summary (AC-R06) shows each
 * section's real configuration state. The server validates and decides everything. */
import { useEffect, useId, useState } from 'react';
import { ACADEMIC_OFFERING_WRITES_ENABLED, ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED } from '../academicConfigurationConfig.ts';
import { formatUnits, listOfferings, removeOffering } from '../academicConfigurationApi.ts';
import type { Offering } from '../academicConfigurationApi.ts';
import { compactButton, fieldClass } from '../academicStyles.ts';
import { normalizeMis } from '../misCode.ts';
import { ConfirmDialog, DataTable, DetailsDialog, LoadFailure, NoticeBlock, Pager, StatusBadge } from './configUi.tsx';
import type { Notice } from './configUi.tsx';
import { instructorName, offeringLabel } from './configHelpers.ts';
import { useAllSections, useDebounced, usePeriodSelection } from './configHooks.ts';
import { Generator, IndividualOffering, MisCodeDialog, ReadinessPanel } from './OfferingTools.tsx';
import { HistoryDialog, PeriodPicker, ReassignDialog, RevokeDialog } from './periodAndAssignments.tsx';

const units = (o: { lecture_units: string | null; lab_units: string | null }) => (o.lecture_units ? `${formatUnits(o.lecture_units)} lec`
  : o.lab_units ? `${formatUnits(o.lab_units)} lab` : '—');

type Dialog = { kind: 'view' | 'edit' | 'cancel' | 'reassign' | 'revoke' | 'history'; offering: Offering } | null;

export default function OfferingsTab({ canWriteOfferings, canAssign }: { canWriteOfferings: boolean; canAssign: boolean }) {
  const ids = useId();
  const period = usePeriodSelection();
  const sections = useAllSections();
  const [query, setQuery] = useState('');
  const q = useDebounced(normalizeMis(query));
  const [sectionFilter, setSectionFilter] = useState('');
  const [assignment, setAssignment] = useState('');
  const [page, setPage] = useState(1);
  const [version, setVersion] = useState(0);
  const [listing, setListing] = useState<{ status: 'loading' } | { status: 'failed'; error: unknown }
    | { status: 'ready'; data: Awaited<ReturnType<typeof listOfferings>> }>({ status: 'loading' });
  const [notice, setNotice] = useState<Notice>(null);
  const [dialog, setDialog] = useState<Dialog>(null);
  const semesterId = period.semesterId;

  useEffect(() => {
    if (!semesterId) return undefined;
    let cancelled = false;
    listOfferings({ semester_id: Number(semesterId), q: q || undefined, page, section_id: sectionFilter ? Number(sectionFilter) : undefined,
      assignment: assignment === 'assigned' || assignment === 'unassigned' ? assignment : undefined })
      .then((data) => { if (!cancelled) setListing({ status: 'ready', data }); })
      .catch((error: unknown) => { if (!cancelled) setListing({ status: 'failed', error }); });
    return () => { cancelled = true; };
  }, [semesterId, q, page, sectionFilter, assignment, version]);

  const ready = listing.status === 'ready' ? listing.data : null;
  const open = period.semester ? period.semester.status === 'Draft' || period.semester.status === 'Active' : false;
  const offeringWrites = canWriteOfferings && Boolean(period.features?.offering_writes) && ACADEMIC_OFFERING_WRITES_ENABLED;
  const assignWrites = canAssign && Boolean(period.features?.teaching_assignments) && ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED;
  function reload() { setVersion((v) => v + 1); }
  const done = (text: string) => { setDialog(null); setNotice({ kind: 'success', text }); reload(); };

  return (
    <div className="space-y-4">
      <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-period`}>
        <h3 id={`${ids}-period`} className="dashboard-heading text-base font-semibold">Academic period</h3>
        <p className="dashboard-muted mt-1 mb-3 text-xs">Offerings are actual MIS-coded classes for one semester. They do not prove any student's CTU enrollment.</p>
        <PeriodPicker period={period} />
      </section>
      {period.semester && <ReadinessPanel key={semesterId} semesterId={Number(semesterId)} reloadKey={version} />}
      {period.semester && offeringWrites && (<>
        <Generator key={`g${semesterId}`} semesterId={Number(semesterId)} sections={sections} open={open}
          onChanged={(text) => { setNotice({ kind: 'success', text }); setPage(1); reload(); }} />
        <IndividualOffering key={`i${semesterId}`} semesterId={Number(semesterId)} sections={sections} open={open}
          onChanged={(text) => { setNotice({ kind: 'success', text }); setPage(1); reload(); }} />
      </>)}
      {period.semester && !offeringWrites && (
        <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm"><span aria-hidden="true" className="mr-2 font-bold">!</span>
          Generating or changing offerings is not enabled in this session.</p>)}
      <NoticeBlock notice={notice} />
      {period.semester && (
        <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-list`}>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h3 id={`${ids}-list`} className="dashboard-heading text-base font-semibold">Subject offerings · {period.semester.label}, S.Y. {period.semester.school_year_label}</h3>
              {ready && <p className="dashboard-muted mt-1 text-xs" aria-live="polite">
                <strong className="dashboard-heading">{ready.counts.total}</strong> total · <strong className="dashboard-heading">{ready.counts.assigned}</strong> assigned ·
                {' '}<strong className="dashboard-heading">{ready.counts.unassigned}</strong> unassigned. Unassigned offerings cannot be used by students yet.</p>}
            </div>
            <div role="search" aria-label="Subject offerings" className="flex flex-wrap items-end gap-3">
              <label className="dashboard-muted flex flex-col gap-1 text-xs font-medium">Search MIS code, subject, section or instructor
                <input type="search" value={query} maxLength={50} onChange={(e) => { setQuery(e.target.value); setPage(1); }} className={`${fieldClass} sm:w-60`} /></label>
              <label className="dashboard-muted flex flex-col gap-1 text-xs font-medium">Section
                <select value={sectionFilter} onChange={(e) => { setSectionFilter(e.target.value); setPage(1); }} className={`${fieldClass} sm:w-36`}>
                  <option value="">All</option>{sections.map((s) => <option key={s.section_id} value={s.section_id}>{s.name}</option>)}</select></label>
              <label className="dashboard-muted flex flex-col gap-1 text-xs font-medium">Assignment
                <select value={assignment} onChange={(e) => { setAssignment(e.target.value); setPage(1); }} className={`${fieldClass} sm:w-36`}>
                  <option value="">All</option><option value="assigned">Assigned</option><option value="unassigned">Unassigned</option></select></label>
            </div>
          </div>
          {listing.status === 'loading' && <p role="status" className="dashboard-muted mt-4 text-sm">Loading offerings…</p>}
          {listing.status === 'failed' && <LoadFailure error={listing.error} onRetry={reload} />}
          {ready && ready.results.length === 0 && (
            <p className="dashboard-muted mt-4 rounded-xl border border-dashed p-4 text-center text-sm">{q || sectionFilter || assignment ? 'Nothing matches this search.' : 'No offerings for this semester yet.'}</p>)}
          {ready && ready.results.length > 0 && (
            <DataTable caption="Subject offerings" rows={ready.results} keyOf={(o) => o.offering_id}
              columns={[{ header: 'MIS code', key: true, cell: (o) => <span className="tabular-nums">{o.mis_code ?? '— (legacy, not usable)'}</span> },
                { header: 'Subject', cell: (o) => <><span className="dashboard-heading font-semibold">{o.subject.code}</span><span className="block text-xs">{o.subject.title}</span></> },
                { header: 'Section', cell: (o) => o.section.name },
                { header: 'Assigned instructor', cell: (o) => (o.assignment ? instructorName(o.assignment.instructor) : 'Not assigned') },
                { header: 'Assignment status', cell: (o) => <StatusBadge status={o.assignment_status} /> }]}
              actions={(o) => (<>
                <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'view', offering: o })}>View<span className="sr-only"> {offeringLabel(o)}</span></button>
                {offeringWrites && o.can_edit && <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'edit', offering: o })}>{o.mis_code ? 'Edit' : 'Enter MIS code'}<span className="sr-only"> {offeringLabel(o)}</span></button>}
                {assignWrites && open && <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'reassign', offering: o })}>{o.assignment ? 'Reassign' : 'Assign'}<span className="sr-only"> {offeringLabel(o)}</span></button>}
                {assignWrites && open && o.assignment && <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'revoke', offering: o })}>Revoke<span className="sr-only"> {offeringLabel(o)}</span></button>}
                <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'history', offering: o })}>History<span className="sr-only"> {offeringLabel(o)}</span></button>
                {offeringWrites && o.can_remove && <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'cancel', offering: o })}>Cancel offering<span className="sr-only"> {offeringLabel(o)}</span></button>}
              </>)} />)}
          {ready && <Pager label="Subject offerings" page={page} hasNext={ready.has_next} total={ready.total} onPage={setPage} />}
        </section>)}
      {dialog?.kind === 'view' && (
        <DetailsDialog title={offeringLabel(dialog.offering)} onClose={() => setDialog(null)}
          rows={[{ label: 'MIS code', value: dialog.offering.mis_code ?? 'Not recorded (legacy offering; not usable for onboarding)' },
            { label: 'Subject', value: `${dialog.offering.subject.code} · ${dialog.offering.subject.title}` },
            { label: 'Units', value: units(dialog.offering.subject) }, { label: 'Section', value: dialog.offering.section.name },
            { label: 'Curriculum', value: dialog.offering.curriculum.label },
            { label: 'Semester', value: `${dialog.offering.semester.label}, S.Y. ${dialog.offering.semester.school_year_label}` },
            { label: 'Instructor', value: dialog.offering.assignment ? instructorName(dialog.offering.assignment.instructor) : 'Not assigned' },
            { label: 'Pending clearance requirements', value: String(dialog.offering.unresolved_requirements) },
            { label: 'Ready for student setup', value: dialog.offering.ready_for_confirmation ? 'Yes' : 'No: needs a MIS code and an eligible instructor' }]} />)}
      {dialog?.kind === 'edit' && (
        <MisCodeDialog offering={dialog.offering} subjectCode={dialog.offering.subject.code} sectionName={dialog.offering.section.name}
          onClose={() => setDialog(null)} onSaved={done} />)}
      {dialog?.kind === 'cancel' && (
        <ConfirmDialog title={`Cancel ${offeringLabel(dialog.offering)}?`} destructive confirmLabel="Cancel offering" busyLabel="Cancelling…"
          body={<p>This unused offering is removed from {dialog.offering.section.name} for this semester. The curriculum and subject are not changed. This action is audited.</p>}
          onClose={() => setDialog(null)} confirm={() => removeOffering(dialog.offering.offering_id)} onDone={() => done('The offering was cancelled.')} />)}
      {dialog?.kind === 'reassign' && (
        <ReassignDialog offering={dialog.offering} onClose={() => setDialog(null)} onDone={(o) => done(`${offeringLabel(o)}: the instructor assignment was saved.`)} />)}
      {dialog?.kind === 'revoke' && (
        <RevokeDialog offering={dialog.offering} onClose={() => setDialog(null)} onDone={(o) => done(`${offeringLabel(o)}: the assignment was revoked.`)} />)}
      {dialog?.kind === 'history' && <HistoryDialog offering={dialog.offering} onClose={() => setDialog(null)} />}
    </div>
  );
}
