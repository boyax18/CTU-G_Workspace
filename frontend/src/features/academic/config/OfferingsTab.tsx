/** Subject offerings (academic.periods.manage + offering write switch): actual MIS-coded classes of a
 * semester, generated from one applicable curriculum per section. The whole batch is validated and
 * created atomically by the server; any invalid row refuses the batch. */
import { useEffect, useId, useState } from 'react';
import type { FormEvent } from 'react';
import { ACADEMIC_OFFERING_WRITES_ENABLED, ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED } from '../academicConfigurationConfig.ts';
import {
  applicableCurricula, configErrorText, formatUnits, generateOfferings, generationPreview, listOfferings, removeOffering,
  updateOffering,
} from '../academicConfigurationApi.ts';
import type { Curriculum, GenerationPreview, Offering, Section } from '../academicConfigurationApi.ts';
import { compactButton, fieldClass, primaryButton, secondaryButton } from '../academicStyles.ts';
import {
  ConfirmDialog, DataTable, DetailsDialog, FailureText, FormDialog, LoadFailure, NoticeBlock, Pager, SearchableSelect,
  StatusBadge,
} from './configUi.tsx';
import type { Notice } from './configUi.tsx';
import { MIS_CODE_RULE, fieldErrors, instructorName, normalizeMis, offeringLabel } from './configHelpers.ts';
import { useAllSections, useDebounced, usePeriodSelection } from './configHooks.ts';
import { HistoryDialog, PeriodPicker, ReassignDialog, RevokeDialog } from './periodAndAssignments.tsx';

const units = (o: { lecture_units: string | null; lab_units: string | null }) => (o.lecture_units ? `${formatUnits(o.lecture_units)} lec`
  : o.lab_units ? `${formatUnits(o.lab_units)} lab` : '—');

type Row = { include: boolean; mis: string };

function Generator({ semesterId, sections, open, onGenerated }: { semesterId: number; sections: Section[]; open: boolean;
  onGenerated: (text: string) => void }) {
  const ids = useId();
  const [sectionId, setSectionIdRaw] = useState('');
  const [curriculaState, setCurriculaState] = useState<{ section: string; list: Curriculum[] } | null>(null);
  const [curriculumId, setCurriculumId] = useState('');
  const [previewState, setPreviewState] = useState<{ key: string; data: GenerationPreview } | null>(null);
  const [rows, setRows] = useState<Record<number, Row>>({});
  const [errors, setErrors] = useState<Record<number, string>>({});
  const [failure, setFailure] = useState('');
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);

  const curricula = curriculaState && curriculaState.section === sectionId ? curriculaState.list : null;
  const previewKey = `${semesterId}|${sectionId}|${curriculumId}|${version}`;
  const preview = previewState && previewState.key === previewKey ? previewState.data : null;
  function setSectionId(value: string) { setSectionIdRaw(value); setCurriculumId(''); setErrors({}); setFailure(''); }

  useEffect(() => {
    if (!sectionId) return undefined;
    let cancelled = false;
    applicableCurricula(Number(sectionId)).then((r) => {
      if (cancelled) return;
      setCurriculaState({ section: sectionId, list: r });
      if (r.length === 1) setCurriculumId(String(r[0].curriculum_id));
    }).catch((e: unknown) => { if (!cancelled) setFailure(configErrorText(e)); });
    return () => { cancelled = true; };
  }, [sectionId]);

  useEffect(() => {
    if (!sectionId || !curriculumId) return undefined;
    let cancelled = false;
    generationPreview(semesterId, Number(sectionId), Number(curriculumId)).then((p) => {
      if (cancelled) return;
      setPreviewState({ key: previewKey, data: p });
      setRows(Object.fromEntries(p.rows.filter((r) => !r.existing_offering).map((r) => [r.curriculum_subject_id, { include: true, mis: '' }])));
    }).catch((e: unknown) => { if (!cancelled) setFailure(configErrorText(e)); });
    return () => { cancelled = true; };
  }, [semesterId, sectionId, curriculumId, previewKey]);

  const pending = preview ? preview.rows.filter((r) => !r.existing_offering) : [];
  const included = pending.filter((r) => rows[r.curriculum_subject_id]?.include);

  async function generate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!preview) return;
    const local: Record<number, string> = {};
    const seen = new Set<string>();
    for (const r of included) {
      const code = normalizeMis(rows[r.curriculum_subject_id]?.mis ?? '');
      if (!code) local[r.curriculum_subject_id] = 'Enter the official MIS code.';
      else if (!MIS_CODE_RULE.test(code)) local[r.curriculum_subject_id] = 'Use 1 to 20 letters, digits or hyphens.';
      else if (seen.has(code)) local[r.curriculum_subject_id] = 'Each offering needs a different MIS code.';
      seen.add(code);
    }
    setErrors(local); setFailure('');
    if (Object.keys(local).length) { document.getElementById(`${ids}-mis-${Object.keys(local)[0]}`)?.focus(); return; }
    setBusy(true);
    try {
      const result = await generateOfferings({ semester_id: semesterId, section_id: Number(sectionId), curriculum_id: Number(curriculumId),
        rows: included.map((r) => ({ curriculum_subject_id: r.curriculum_subject_id, mis_code: normalizeMis(rows[r.curriculum_subject_id].mis) })) });
      onGenerated(`${result.created} offering${result.created === 1 ? '' : 's'} were created for ${preview.section.name}. This change is audited.`);
      setVersion((v) => v + 1);
    } catch (error: unknown) {
      const found = fieldErrors(error);
      const rowErrors: Record<number, string> = {};
      for (const [name, text] of Object.entries(found)) {
        const match = /^rows\.(\d+)\.mis_code$/.exec(name);
        if (match && included[Number(match[1])]) rowErrors[included[Number(match[1])].curriculum_subject_id] = text;
      }
      setErrors(rowErrors);
      setFailure(Object.keys(rowErrors).length ? 'Nothing was created. Correct the highlighted MIS codes.' : `Nothing was created. ${configErrorText(error)}`);
    } finally { setBusy(false); }
  }

  return (
    <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-title`}>
      <h3 id={`${ids}-title`} className="dashboard-heading text-base font-semibold">Generate offerings from a curriculum</h3>
      <p className="dashboard-muted mt-1 text-xs">The prescribed subjects for the section's year level and this semester are listed.
        Enter each official MIS code. Untick a subject to leave it out of this batch.</p>
      {!open ? <p role="status" className="dashboard-warning mt-3 rounded-xl border p-3 text-sm"><span aria-hidden="true" className="mr-2 font-bold">!</span>
        Closed and Archived semesters cannot receive new offerings.</p> : (
        <form noValidate onSubmit={(e) => void generate(e)} className="mt-3 space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <SearchableSelect id={`${ids}-section`} label="Section" value={sectionId} disabled={busy}
              options={sections.map((s) => ({ value: String(s.section_id), label: s.name }))} onChange={setSectionId} />
            <div><label htmlFor={`${ids}-curriculum`} className="dashboard-muted mb-1 block text-xs font-medium">Applicable curriculum version</label>
              <select id={`${ids}-curriculum`} value={curriculumId} disabled={busy || !curricula}
                onChange={(e) => { setCurriculumId(e.target.value); setErrors({}); setFailure(''); }} className={fieldClass}>
                <option value="">{!sectionId ? 'Choose a section first' : curricula && curricula.length === 0 ? 'No applicable published curriculum' : 'Choose…'}</option>
                {(curricula ?? []).map((c) => <option key={c.curriculum_id} value={c.curriculum_id}>{c.label} ({c.course.code} year {c.year_level ?? 'all'})</option>)}
              </select></div>
          </div>
          {preview && preview.blockers.includes('version_mixing') && (
            <p role="alert" className="dashboard-error-block rounded-xl border p-3 text-sm">This section already has offerings from another curriculum version this semester. Versions are never mixed.</p>)}
          {preview && preview.rows.length > 0 && (
            <div className="relative overflow-x-auto">
              <table className="w-full min-w-[580px] text-left text-sm">
                <caption className="sr-only">Prescribed subjects to generate</caption>
                <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
                  <th scope="col" className="px-2 py-3">Include</th><th scope="col" className="px-2 py-3">Subject</th>
                  <th scope="col" className="px-2 py-3">Description</th><th scope="col" className="px-2 py-3">Units</th>
                  <th scope="col" className="px-2 py-3">MIS code</th></tr></thead>
                <tbody>{preview.rows.map((r) => {
                  const row = rows[r.curriculum_subject_id];
                  const inputId = `${ids}-mis-${r.curriculum_subject_id}`;
                  return (
                    <tr key={r.curriculum_subject_id} className="border-b align-top last:border-0">
                      <td className="px-2 py-3">{r.existing_offering ? <span className="dashboard-muted text-xs">Already offered</span> : (
                        <input type="checkbox" className="h-4 w-4" aria-label={`Include ${r.subject.code}`} checked={row?.include ?? false}
                          disabled={busy} onChange={(e) => setRows((v) => ({ ...v, [r.curriculum_subject_id]: { ...v[r.curriculum_subject_id], include: e.target.checked } }))} />)}</td>
                      <td className="dashboard-heading px-2 py-3 font-semibold">{r.subject.code}</td>
                      <td className="dashboard-muted px-2 py-3">{r.subject.title}</td>
                      <td className="dashboard-muted px-2 py-3">{units(r.subject)}</td>
                      <td className="px-2 py-3">{r.existing_offering ? <span className="dashboard-muted tabular-nums">{r.existing_offering.mis_code ?? '—'}</span> : (<>
                        <input id={inputId} aria-label={`MIS code for ${r.subject.code}`} value={row?.mis ?? ''} maxLength={20} inputMode="text"
                          disabled={busy || !row?.include} autoComplete="off" aria-invalid={errors[r.curriculum_subject_id] ? true : undefined}
                          aria-describedby={errors[r.curriculum_subject_id] ? `${inputId}-error` : undefined}
                          onChange={(e) => { setRows((v) => ({ ...v, [r.curriculum_subject_id]: { ...v[r.curriculum_subject_id], mis: e.target.value } }));
                            setErrors((x) => ({ ...x, [r.curriculum_subject_id]: '' })); }} className={`${fieldClass} sm:w-40`} />
                        {errors[r.curriculum_subject_id] && <p id={`${inputId}-error`} className="dashboard-error mt-1 text-xs">{errors[r.curriculum_subject_id]}</p>}
                      </>)}</td>
                    </tr>);
                })}</tbody>
              </table>
            </div>)}
          {preview && preview.rows.length === 0 && <p className="dashboard-muted text-sm">This curriculum has no subjects for this semester.</p>}
          <FailureText text={failure} />
          {preview && (
            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" className={secondaryButton} disabled={busy} onClick={() => setSectionId('')}>Clear</button>
              <button type="submit" className={primaryButton} disabled={busy || included.length === 0 || !preview.can_generate}>
                {busy ? 'Generating…' : `Generate ${included.length} offering${included.length === 1 ? '' : 's'}`}</button>
            </div>)}
        </form>)}
    </section>
  );
}

type Dialog = { kind: 'view' | 'edit' | 'cancel' | 'reassign' | 'revoke' | 'history'; offering: Offering } | null;

export default function OfferingsTab({ canWriteOfferings, canAssign }: { canWriteOfferings: boolean; canAssign: boolean }) {
  const ids = useId();
  const period = usePeriodSelection();
  const sections = useAllSections();
  const [query, setQuery] = useState('');
  const q = useDebounced(query.trim());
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
      {period.semester && offeringWrites && (
        <Generator key={semesterId} semesterId={Number(semesterId)} sections={sections} open={open}
          onGenerated={(text) => { setNotice({ kind: 'success', text }); setPage(1); reload(); }} />)}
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
                {offeringWrites && o.can_edit && <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'edit', offering: o })}>Edit<span className="sr-only"> {offeringLabel(o)}</span></button>}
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
            { label: 'Ready for student setup', value: dialog.offering.ready_for_confirmation ? 'Yes' : 'No: needs a MIS code and an eligible instructor' }]} />)}
      {dialog?.kind === 'edit' && (
        <FormDialog title={`Edit the MIS code of ${dialog.offering.subject.code}?`} initial={{ mis_code: dialog.offering.mis_code ?? '' }}
          note="Correct a MIS code only while no student record uses this offering."
          render={(p) => (
            <div><label htmlFor={`${p.idPrefix}-mis`} className="dashboard-muted mb-1 block text-xs font-medium">MIS code</label>
              <input id={`${p.idPrefix}-mis`} value={p.values.mis_code ?? ''} maxLength={20} disabled={p.disabled} autoComplete="off"
                aria-invalid={p.errors.mis_code ? true : undefined} onChange={(e) => p.set('mis_code', e.target.value)} className={fieldClass} />
              {p.errors.mis_code && <p className="dashboard-error mt-1 text-xs">{p.errors.mis_code}</p>}</div>)}
          save={(v) => updateOffering(dialog.offering.offering_id, normalizeMis(v.mis_code ?? ''), dialog.offering.mis_code)}
          onClose={() => setDialog(null)} onSaved={(o) => done(`${o.subject.code} (${o.section.name}) now has MIS code ${o.mis_code}. This change is audited.`)} />)}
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
