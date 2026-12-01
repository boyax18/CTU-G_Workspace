/** Curriculum (academic.courses.manage + curriculum write switch).
 *
 * A curriculum is a reusable academic template for one course and year level, created directly
 * (immediately usable) from a chosen section with its First and Second semester subjects. Every
 * section of the same course and year level reuses it. A version whose subjects are already assigned to
 * instructors (internal class records, AC-V05) is protected: create a replacement version instead of editing it. */
import { useEffect, useId, useState } from 'react';
import type { FormEvent } from 'react';
import { ACADEMIC_CURRICULUM_WRITES_ENABLED } from '../academicConfigurationConfig.ts';
import {
  configErrorText, createCurriculum, deleteCurriculum, formatUnits, getCurriculum, listCurricula, listSubjects,
  publishCurriculum, retireCurriculum, updateCurriculum,
} from '../academicConfigurationApi.ts';
import type { Curriculum, SubjectRef } from '../academicConfigurationApi.ts';
import { compactButton, fieldClass, primaryButton, secondaryButton } from '../academicStyles.ts';
import {
  ConfirmDialog, DataTable, DetailsDialog, FailureText, Field, LoadFailure, NoticeBlock, Pager, SearchableSelect, StatusBadge,
} from './configUi.tsx';
import type { Notice } from './configUi.tsx';
import { YEAR_LEVEL_OPTIONS, describedBy, fieldErrors, planGaps } from './configHelpers.ts';
import { useActiveCourses, useAllSections, useDebounced } from './configHooks.ts';

const unitsText = (s: SubjectRef) => (s.lecture_units ? `${formatUnits(s.lecture_units)} lec`
  : s.lab_units ? `${formatUnits(s.lab_units)} lab` : 'No units recorded');

/** Independent searchable multiple selection; chosen subjects stay listed when the search is cleared. */
export function SubjectPicker({ id, label, selected, onChange, disabled, error }: { id: string; label: string;
  selected: SubjectRef[]; onChange: (next: SubjectRef[]) => void; disabled: boolean; error?: string }) {
  const [query, setQuery] = useState('');
  const q = useDebounced(query.trim());
  const [results, setResults] = useState<SubjectRef[] | null>(null);
  const [failure, setFailure] = useState('');
  useEffect(() => {
    let cancelled = false;
    listSubjects({ q: q || undefined, status: 'Active' })
      .then((page) => { if (!cancelled) { setResults(page.results); setFailure(''); } })
      .catch((e: unknown) => { if (!cancelled) setFailure(configErrorText(e)); });
    return () => { cancelled = true; };
  }, [q]);
  const chosen = new Set(selected.map((s) => s.subject_id));
  const toggle = (subject: SubjectRef, on: boolean) =>
    onChange(on ? [...selected, subject] : selected.filter((s) => s.subject_id !== subject.subject_id));
  return (
    <fieldset className="min-w-0 space-y-2 rounded-xl border p-3" aria-describedby={error ? `${id}-error` : undefined}>
      <legend className="dashboard-heading px-1 text-sm font-semibold">{label} <span className="dashboard-muted font-normal">({selected.length} selected)</span></legend>
      <label className="dashboard-muted flex flex-col gap-1 text-xs font-medium" htmlFor={`${id}-search`}>Search subjects
        <input id={`${id}-search`} type="search" value={query} maxLength={50} disabled={disabled} placeholder="Code or description"
          onChange={(e) => setQuery(e.target.value)} className={fieldClass} /></label>
      {failure && <p role="alert" className="dashboard-error text-xs">{failure}</p>}
      {results === null && !failure && <p role="status" className="dashboard-muted text-xs">Loading subjects…</p>}
      {results && results.length === 0 && <p className="dashboard-muted text-xs">No active subject matches.</p>}
      {results && results.length > 0 && (
        <ul className="max-h-56 space-y-1 overflow-y-auto" aria-label={`${label} search results`}>
          {results.map((s) => (
            <li key={s.subject_id}>
              <label className="flex min-h-11 items-start gap-2 rounded-lg px-1 py-1 text-sm">
                <input type="checkbox" className="mt-1 h-4 w-4" disabled={disabled} checked={chosen.has(s.subject_id)}
                  onChange={(e) => toggle(s, e.target.checked)} />
                <span className="min-w-0"><span className="dashboard-heading font-semibold">{s.code}</span>
                  <span className="dashboard-muted"> · {s.title} · {unitsText(s)}</span></span>
              </label>
            </li>))}
        </ul>)}
      <div>
        <p className="dashboard-muted text-xs font-medium">Selected</p>
        {selected.length === 0 ? <p className="dashboard-muted text-xs">None yet.</p> : (
          <ul className="mt-1 space-y-1" aria-label={`${label} selected subjects`}>
            {selected.map((s) => (
              <li key={s.subject_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border px-2 py-1 text-sm">
                <span className="min-w-0"><span className="dashboard-heading font-semibold">{s.code}</span><span className="dashboard-muted"> · {s.title}</span></span>
                <button type="button" className={compactButton} disabled={disabled} onClick={() => toggle(s, false)}>
                  Remove<span className="sr-only"> {s.code}</span></button>
              </li>))}
          </ul>)}
      </div>
      {error && <p id={`${id}-error`} className="dashboard-error text-xs">{error}</p>}
    </fieldset>
  );
}

type PlanState = { label: string; first: SubjectRef[]; second: SubjectRef[] };
const termSubjects = (cur: Curriculum, term: 'first' | 'second') =>
  (cur.entries ?? []).filter((e) => e.term === term && e.year_level === cur.year_level).map((e) => e.subject);


function PlanFields({ ids, plan, setPlan, errors, disabled }: { ids: string; plan: PlanState; setPlan: (p: PlanState) => void;
  errors: Record<string, string>; disabled: boolean }) {
  return (<>
    <Field id={`${ids}-label`} label="Version label" error={errors.label} hint="For example, BSIT Curriculum 2026.">
      <input id={`${ids}-label`} value={plan.label} maxLength={40} disabled={disabled} autoComplete="off"
        aria-invalid={errors.label ? true : undefined} aria-describedby={describedBy(`${ids}-label`, errors.label, 'x')}
        onChange={(e) => setPlan({ ...plan, label: e.target.value })} className={fieldClass} />
    </Field>
    <div className="grid gap-3 lg:grid-cols-2">
      <SubjectPicker id={`${ids}-first`} label="First semester subjects" selected={plan.first} disabled={disabled}
        error={errors.first_term_subject_ids} onChange={(first) => setPlan({ ...plan, first })} />
      <SubjectPicker id={`${ids}-second`} label="Second semester subjects" selected={plan.second} disabled={disabled}
        error={errors.second_term_subject_ids} onChange={(second) => setPlan({ ...plan, second })} />
    </div>
    <p className="dashboard-muted text-xs" aria-live="polite">First semester: {plan.first.length} · Second semester: {plan.second.length} ·
      Total: <strong className="dashboard-heading">{plan.first.length + plan.second.length}</strong> subjects</p>
    {planGaps(plan) && <p id={`${ids}-gaps`} role="status" className="dashboard-warning rounded-xl border p-2 text-xs">
      <span aria-hidden="true" className="mr-1 font-bold">!</span>{planGaps(plan)}</p>}
  </>);
}

function EditDialog({ cur, onClose, onSaved }: { cur: Curriculum; onClose: () => void; onSaved: (c: Curriculum) => void }) {
  const ids = useId();
  const [plan, setPlan] = useState<PlanState>({ label: cur.label, first: termSubjects(cur, 'first'), second: termSubjects(cur, 'second') });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [failure, setFailure] = useState('');
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true); setErrors({}); setFailure('');
    try {
      onSaved(await updateCurriculum(cur.curriculum_id, { label: plan.label, first_term_subject_ids: plan.first.map((s) => s.subject_id),
        second_term_subject_ids: plan.second.map((s) => s.subject_id), expected_version: cur.version }));
    } catch (error: unknown) {
      const found = fieldErrors(error);
      if (Object.keys(found).length) setErrors(found); else setFailure(configErrorText(error));
    } finally { setBusy(false); }
  }
  return (
    <ConfirmDialog title={`Edit ${cur.label}?`} confirmLabel="Save curriculum" busyLabel="Saving…" onClose={onClose}
      confirm={save} onDone={() => undefined} confirmDisabled={Boolean(planGaps(plan))}
      body={<div className="space-y-3">
        <p className="dashboard-muted text-xs">{cur.course.code} · Year {cur.year_level}. No subject of this version is assigned to an instructor yet, so its plan
          can be replaced. Saving is audited.</p>
        <PlanFields ids={ids} plan={plan} setPlan={setPlan} errors={errors} disabled={busy} />
        <FailureText text={failure} />
      </div>} />
  );
}

type Pending = { kind: 'view' | 'edit' | 'delete' | 'retire' | 'publish'; cur: Curriculum } | null;

export default function CurriculaTab({ canWrite }: { canWrite: boolean }) {
  const ids = useId();
  const sections = useAllSections();
  const courses = useActiveCourses();
  const [sectionId, setSectionId] = useState('');
  const [plan, setPlan] = useState<PlanState>({ label: '', first: [], second: [] });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [creating, setCreating] = useState(false);
  const [createFailure, setCreateFailure] = useState('');
  const [notice, setNotice] = useState<Notice>(null);
  const [query, setQuery] = useState('');
  const q = useDebounced(query.trim());
  const [courseFilter, setCourseFilter] = useState('');
  const [yearFilter, setYearFilter] = useState('');
  const [page, setPage] = useState(1);
  const [version, setVersion] = useState(0);
  const [list, setList] = useState<{ status: 'loading' } | { status: 'failed'; error: unknown }
    | { status: 'ready'; rows: Curriculum[]; hasNext: boolean; total: number; writes: boolean }>({ status: 'loading' });
  const [pending, setPending] = useState<Pending>(null);
  const [loaded, setLoaded] = useState<Curriculum | null>(null);

  useEffect(() => {
    let cancelled = false;
    listCurricula({ q: q || undefined, page, course_id: courseFilter ? Number(courseFilter) : undefined,
      year_level: yearFilter ? Number(yearFilter) : undefined })
      .then((r) => { if (!cancelled) setList({ status: 'ready', rows: r.results, hasNext: r.has_next, total: r.total, writes: r.features.curriculum_writes }); })
      .catch((error: unknown) => { if (!cancelled) setList({ status: 'failed', error }); });
    return () => { cancelled = true; };
  }, [q, page, courseFilter, yearFilter, version]);

  const wanted = pending?.kind === 'view' || pending?.kind === 'edit' ? pending.cur.curriculum_id : null;
  const detail = loaded && loaded.curriculum_id === wanted ? loaded : null; // never a stale record for another row
  useEffect(() => {
    if (wanted === null) return undefined;
    let cancelled = false;
    getCurriculum(wanted).then(({ curriculum }) => { if (!cancelled) setLoaded(curriculum); })
      .catch((e: unknown) => { if (!cancelled) { setPending(null); setNotice({ kind: 'error', text: configErrorText(e) }); } });
    return () => { cancelled = true; };
  }, [wanted]);

  const writable = canWrite && list.status === 'ready' && list.writes && ACADEMIC_CURRICULUM_WRITES_ENABLED;
  const section = sections.find((s) => String(s.section_id) === sectionId);
  function reload() { setVersion((v) => v + 1); }
  function clear() { setSectionId(''); setPlan({ label: '', first: [], second: [] }); setErrors({}); setCreateFailure(''); }

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setCreating(true); setErrors({}); setCreateFailure(''); setNotice(null);
    try {
      const made = await createCurriculum({ section_id: Number(sectionId) || 0, label: plan.label,
        first_term_subject_ids: plan.first.map((s) => s.subject_id), second_term_subject_ids: plan.second.map((s) => s.subject_id) });
      clear();
      setNotice({ kind: 'success', text: `${made.label} was created for ${made.course.code} year ${made.year_level} and can be used for instructor subject assignments now.` });
      setPage(1); reload();
    } catch (error: unknown) {
      const found = fieldErrors(error);
      if (Object.keys(found).length) setErrors(found); else setCreateFailure(configErrorText(error));
    } finally { setCreating(false); }
  }

  const close = (text?: string) => { setPending(null); if (text) { setNotice({ kind: 'success', text }); reload(); } };
  const yearLabel = (c: Curriculum) => (c.year_level ? `Year ${c.year_level}` : `Years ${c.plans.map((p) => p.year_level).join(', ')} (earlier course-wide version)`);
  return (
    <div className="space-y-4">
      {list.status === 'ready' && !writable && (
        <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm">
          <span aria-hidden="true" className="mr-2 font-bold">!</span>Curriculum changes are not enabled in this session, so curricula are read-only here.
        </p>)}
      {writable && (
        <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-create`}>
          <h3 id={`${ids}-create`} className="dashboard-heading text-base font-semibold">Create a curriculum</h3>
          <p className="dashboard-muted mt-1 text-xs">Choose any section of the course and year level. Every section of that course and
            year level (for example BSIT - 1A to 1D) reuses the same curriculum.</p>
          <form noValidate onSubmit={(e) => void create(e)} className="mt-3 space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <SearchableSelect id={`${ids}-section`} label="Section" value={sectionId} disabled={creating} error={errors.section_id}
                options={sections.map((s) => ({ value: String(s.section_id), label: s.name }))} onChange={setSectionId} />
              <Field id={`${ids}-applies`} label="Applies to">
                <p id={`${ids}-applies`} className="dashboard-heading min-h-11 py-2 text-sm">
                  {section ? `${section.course.code} · Year ${section.year_level}` : 'Choose a section first'}</p>
              </Field>
            </div>
            <PlanFields ids={ids} plan={plan} setPlan={setPlan} errors={errors} disabled={creating} />
            <FailureText text={createFailure} />
            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" className={secondaryButton} disabled={creating} onClick={clear}>Clear</button>
              <button type="submit" className={primaryButton} disabled={creating || Boolean(planGaps(plan))}
                aria-describedby={planGaps(plan) ? `${ids}-gaps` : undefined}>{creating ? 'Creating…' : 'Create curriculum'}</button>
            </div>
          </form>
        </section>)}
      <NoticeBlock notice={notice} />
      <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-list`}>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h3 id={`${ids}-list`} className="dashboard-heading text-base font-semibold">Curricula</h3>
            <p className="dashboard-muted mt-1 text-xs">A curriculum whose subjects are assigned to instructors is protected. Retire it and create a replacement version.</p>
          </div>
          <div role="search" aria-label="Curricula" className="flex flex-wrap items-end gap-3">
            <label className="dashboard-muted flex flex-col gap-1 text-xs font-medium">Search label or course
              <input type="search" value={query} maxLength={50} onChange={(e) => { setQuery(e.target.value); setPage(1); }} className={`${fieldClass} sm:w-52`} /></label>
            <label className="dashboard-muted flex flex-col gap-1 text-xs font-medium">Course
              <select value={courseFilter} onChange={(e) => { setCourseFilter(e.target.value); setPage(1); }} className={`${fieldClass} sm:w-36`}>
                <option value="">All</option>{courses.map((c) => <option key={c.course_id} value={c.course_id}>{c.code}</option>)}</select></label>
            <label className="dashboard-muted flex flex-col gap-1 text-xs font-medium">Year level
              <select value={yearFilter} onChange={(e) => { setYearFilter(e.target.value); setPage(1); }} className={`${fieldClass} sm:w-32`}>
                <option value="">All</option>{YEAR_LEVEL_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select></label>
          </div>
        </div>
        {list.status === 'loading' && <p role="status" className="dashboard-muted mt-4 text-sm">Loading curricula…</p>}
        {list.status === 'failed' && <LoadFailure error={list.error} onRetry={reload} />}
        {list.status === 'ready' && list.rows.length === 0 && (
          <p className="dashboard-muted mt-4 rounded-xl border border-dashed p-4 text-center text-sm">{q || courseFilter || yearFilter ? 'Nothing matches this search.' : 'No curricula yet.'}</p>)}
        {list.status === 'ready' && list.rows.length > 0 && (
          <DataTable caption="Curricula" rows={list.rows} keyOf={(c) => c.curriculum_id}
            columns={[{ header: 'Version label', key: true, cell: (c) => <>{c.label} <StatusBadge status={c.status} /></> },
              { header: 'Course and year level', cell: (c) => `${c.course.code} · ${yearLabel(c)}` },
              { header: 'Applicable sections', cell: (c) => c.applicable_sections.map((s) => s.name.split(' - ')[1]).join(', ') || '—' },
              { header: 'First semester', cell: (c) => <span className="tabular-nums">{c.legacy_course_wide ? c.plans.reduce((n, p) => n + p.first_count, 0) : c.first_count}</span> },
              { header: 'Second semester', cell: (c) => <span className="tabular-nums">{c.legacy_course_wide ? c.plans.reduce((n, p) => n + p.second_count, 0) : c.second_count}</span> }]}
            actions={(c) => (<>
              <button type="button" className={compactButton} onClick={() => setPending({ kind: 'view', cur: c })}>View<span className="sr-only"> {c.label}</span></button>
              {writable && c.can_edit && <button type="button" className={compactButton} onClick={() => setPending({ kind: 'edit', cur: c })}>Edit<span className="sr-only"> {c.label}</span></button>}
              {writable && c.can_publish && <button type="button" className={compactButton} onClick={() => setPending({ kind: 'publish', cur: c })}>Publish<span className="sr-only"> {c.label}</span></button>}
              {writable && c.can_delete && <button type="button" className={compactButton} onClick={() => setPending({ kind: 'delete', cur: c })}>Delete<span className="sr-only"> {c.label}</span></button>}
              {writable && !c.can_delete && c.can_retire && <button type="button" className={compactButton} onClick={() => setPending({ kind: 'retire', cur: c })}>Retire<span className="sr-only"> {c.label}</span></button>}
            </>)} />)}
        {list.status === 'ready' && <Pager label="Curricula" page={page} hasNext={list.hasNext} total={list.total} onPage={setPage} />}
      </section>
      {pending?.kind === 'view' && detail && (
        <DetailsDialog title={`${detail.label} · ${detail.course.code}`} onClose={() => setPending(null)}
          rows={[{ label: 'Course', value: `${detail.course.code} · ${detail.course.name}` }, { label: 'Year level', value: yearLabel(detail) },
            { label: 'Status', value: detail.status === 'Superseded' ? 'Retired' : detail.status },
            { label: 'Applicable sections', value: detail.applicable_sections.map((s) => s.name).join(', ') || '—' },
            { label: 'Assigned class subjects using it', value: String(detail.offering_count) },
            ...(detail.effective_start_year ? [{ label: 'Effective from (historical)', value: `S.Y. ${detail.effective_start_year}` }] : [])]}>
          {(['first', 'second'] as const).map((term) => {
            const entries = (detail.entries ?? []).filter((e) => e.term === term);
            return (
              <div key={term} className="mt-3">
                <h4 className="dashboard-eyebrow">{term === 'first' ? 'First' : 'Second'} semester ({entries.length})</h4>
                {entries.length === 0 ? <p className="dashboard-muted text-sm">No subjects.</p> : (
                  <ul className="mt-1 space-y-1 text-sm">{entries.map((e) => (
                    <li key={e.curriculum_subject_id}><span className="dashboard-heading font-semibold">{e.subject.code}</span>
                      <span className="dashboard-muted"> · {e.subject.title} · {unitsText(e.subject)}{detail.legacy_course_wide ? ` · Year ${e.year_level}` : ''}</span></li>))}</ul>)}
              </div>);
          })}
        </DetailsDialog>)}
      {pending?.kind === 'edit' && detail && (
        <EditDialog cur={detail} onClose={() => setPending(null)} onSaved={(c) => close(`${c.label} was updated. This change is audited.`)} />)}
      {pending?.kind === 'delete' && (
        <ConfirmDialog title={`Delete ${pending.cur.label}?`} destructive confirmLabel="Delete curriculum" busyLabel="Deleting…"
          body={<p>No subject of this curriculum is assigned to an instructor, so it and its subject plan are permanently deleted. Its audit history is kept.</p>}
          onClose={() => setPending(null)} confirm={() => deleteCurriculum(pending.cur.curriculum_id, pending.cur.version)}
          onDone={() => close(`${pending.cur.label} was deleted.`)} />)}
      {pending?.kind === 'retire' && (
        <ConfirmDialog title={`Retire ${pending.cur.label}?`} destructive confirmLabel="Retire curriculum" busyLabel="Saving…"
          body={<p>Subjects of this version are already assigned to instructors, so it cannot be changed or deleted. Retiring keeps it and those
            assignments in history, and no new subject can be assigned from it. Create a replacement version for new assignments. This action is audited.</p>}
          onClose={() => setPending(null)} confirm={async () => { await retireCurriculum(pending.cur.curriculum_id, pending.cur.version); }}
          onDone={() => close(`${pending.cur.label} was retired.`)} />)}
      {pending?.kind === 'publish' && (
        <ConfirmDialog title={`Publish ${pending.cur.label}?`} confirmLabel="Publish curriculum" busyLabel="Publishing…"
          body={<p>This earlier unpublished curriculum becomes usable for instructor subject assignments and can no longer be edited. This action is audited.</p>}
          onClose={() => setPending(null)} confirm={async () => { await publishCurriculum(pending.cur.curriculum_id, pending.cur.version); }}
          onDone={() => close(`${pending.cur.label} was published.`)} />)}
    </div>
  );
}
