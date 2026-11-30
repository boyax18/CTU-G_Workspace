/** Subject offerings tools: curriculum generation (AC-R03), individual creation and the per-section
 * academic readiness summary (AC-R06). The server recomputes everything; these views never decide. */
import { useEffect, useId, useState } from 'react';
import type { FormEvent } from 'react';
import {
  applicableCurricula, configErrorText, createOffering, formatUnits, generateOfferings, generationPreview, getReadiness,
  listCandidates, updateOffering,
} from '../academicConfigurationApi.ts';
import type {
  AcademicReadiness, Candidate, Curriculum, ExistingOffering, GenerationPreview, PreviewRow, Section,
} from '../academicConfigurationApi.ts';
import { compactButton, fieldClass, primaryButton, secondaryButton } from '../academicStyles.ts';
import { MIS_CODE_RULE, normalizeMis } from '../misCode.ts';
import { FailureText, FormDialog, LoadFailure, Pager, SearchableSelect, StatusBadge } from './configUi.tsx';
import { fieldErrors } from './configHelpers.ts';

const units = (o: { lecture_units: string | null; lab_units: string | null }) => (o.lecture_units ? `${formatUnits(o.lecture_units)} lec`
  : o.lab_units ? `${formatUnits(o.lab_units)} lab` : '—');
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

function misProblem(code: string, seen: Set<string>): string {
  if (!code) return 'Enter the official MIS code.';
  if (!MIS_CODE_RULE.test(code)) return 'Use 1 to 20 ASCII letters, digits or internal hyphens.';
  if (seen.has(code.toLowerCase())) return 'Each offering needs a different MIS code.';
  return '';
}

/** Authorized correction of a legacy offering's missing (or wrong) MIS code. Never invents one. */
export function MisCodeDialog({ offering, subjectCode, sectionName, onClose, onSaved }: { offering: { offering_id: number;
  mis_code: string | null }; subjectCode: string; sectionName: string; onClose: () => void; onSaved: (text: string) => void }) {
  return (
    <FormDialog title={offering.mis_code ? `Edit the MIS code of ${subjectCode}?` : `Enter the MIS code of ${subjectCode}?`}
      initial={{ mis_code: offering.mis_code ?? '' }}
      note="Enter the official code exactly as CTU issued it. A code can be corrected only while no student record uses this offering."
      validate={(v): Record<string, string> => {
        const problem = misProblem(normalizeMis(v.mis_code ?? ''), new Set());
        return problem ? { mis_code: problem } : {};
      }}
      render={(p) => (
        <div><label htmlFor={`${p.idPrefix}-mis`} className="dashboard-muted mb-1 block text-xs font-medium">MIS code</label>
          <input id={`${p.idPrefix}-mis`} value={p.values.mis_code ?? ''} disabled={p.disabled} autoComplete="off"
            aria-invalid={p.errors.mis_code ? true : undefined} aria-describedby={p.errors.mis_code ? `${p.idPrefix}-mis-error` : undefined}
            onChange={(e) => p.set('mis_code', e.target.value)} className={fieldClass} />
          {p.errors.mis_code && <p id={`${p.idPrefix}-mis-error`} className="dashboard-error mt-1 text-xs">{p.errors.mis_code}</p>}</div>)}
      save={(v) => updateOffering(offering.offering_id, normalizeMis(v.mis_code ?? ''), offering.mis_code)}
      onClose={onClose} onSaved={(o) => onSaved(`${subjectCode} (${sectionName}) now has MIS code ${o.mis_code}. This change is audited.`)} />
  );
}

function ExistingCell({ row, canEdit, onEdit }: { row: ExistingOffering; canEdit: boolean; onEdit: () => void }) {
  return (<div className="space-y-1">
    <span className="tabular-nums">{row.mis_code ?? <span className="dashboard-error">No MIS code (legacy)</span>}</span>
    {!row.mis_code && canEdit && row.can_edit && (
      <button type="button" className={`${compactButton} block`} onClick={onEdit}>Enter MIS code</button>)}
  </div>);
}

/** AC-R03: every prescribed subject is listed; every MISSING one is generated together (no deselection). */
export function Generator({ semesterId, sections, open, onChanged }: { semesterId: number; sections: Section[]; open: boolean;
  onChanged: (text: string) => void }) {
  const ids = useId();
  const [sectionId, setSectionIdRaw] = useState('');
  const [curriculaState, setCurriculaState] = useState<{ section: string; list: Curriculum[] } | null>(null);
  const [curriculumId, setCurriculumId] = useState('');
  const [previewState, setPreviewState] = useState<{ key: string; data: GenerationPreview } | null>(null);
  const [codes, setCodes] = useState<Record<number, string>>({});
  const [errors, setErrors] = useState<Record<number, string>>({});
  const [failure, setFailure] = useState('');
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const [editing, setEditing] = useState<PreviewRow | null>(null);

  const curricula = curriculaState && curriculaState.section === sectionId ? curriculaState.list : null;
  const previewKey = `${semesterId}|${sectionId}|${curriculumId}|${version}`;
  const preview = previewState && previewState.key === previewKey ? previewState.data : null;
  function setSectionId(value: string) { setSectionIdRaw(value); setCurriculumId(''); setErrors({}); setFailure(''); setCodes({}); }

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
      if (!cancelled) setPreviewState({ key: previewKey, data: p });
    }).catch((e: unknown) => { if (!cancelled) setFailure(configErrorText(e)); });
    return () => { cancelled = true; };
  }, [semesterId, sectionId, curriculumId, previewKey]);

  const missing = preview ? preview.rows.filter((r) => r.status === 'missing') : [];

  async function generate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!preview || !preview.can_generate) return;
    const local: Record<number, string> = {};
    const seen = new Set<string>();
    for (const r of missing) {
      const code = normalizeMis(codes[r.curriculum_subject_id] ?? '');
      const problem = misProblem(code, seen);
      if (problem) local[r.curriculum_subject_id] = problem;
      seen.add(code.toLowerCase());
    }
    setErrors(local); setFailure('');
    if (Object.keys(local).length) { document.getElementById(`${ids}-mis-${Object.keys(local)[0]}`)?.focus(); return; }
    setBusy(true);
    try {
      // The COMPLETE missing set, always: the server refuses any subset or stale preview.
      const result = await generateOfferings({ semester_id: semesterId, section_id: Number(sectionId), curriculum_id: Number(curriculumId),
        rows: missing.map((r) => ({ curriculum_subject_id: r.curriculum_subject_id, mis_code: normalizeMis(codes[r.curriculum_subject_id]) })) });
      onChanged(`${plural(result.created, 'missing offering')} ${result.created === 1 ? 'was' : 'were'} created for ${preview.section.name}. This change is audited.`);
      setCodes({}); setVersion((v) => v + 1);
    } catch (error: unknown) {
      const found = fieldErrors(error);
      const rowErrors: Record<number, string> = {};
      for (const [name, text] of Object.entries(found)) {
        const match = /^rows\.(\d+)\.mis_code$/.exec(name);
        if (match && missing[Number(match[1])]) rowErrors[missing[Number(match[1])].curriculum_subject_id] = text;
      }
      setErrors(rowErrors);
      setFailure(Object.keys(rowErrors).length ? 'Nothing was created. Correct the highlighted MIS codes.' : `Nothing was created. ${configErrorText(error)}`);
    } finally { setBusy(false); }
  }

  const blocked = preview?.blockers ?? [];
  return (
    <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-title`}>
      <h3 id={`${ids}-title`} className="dashboard-heading text-base font-semibold">Generate curriculum offerings</h3>
      <p className="dashboard-muted mt-1 text-xs">Every prescribed subject of the curriculum for the section's year level and this semester is
        listed. Offerings that already exist are kept as they are; every missing one is generated together, each with its official MIS code.</p>
      {!open ? <p role="status" className="dashboard-warning mt-3 rounded-xl border p-3 text-sm"><span aria-hidden="true" className="mr-2 font-bold">!</span>
        Closed and Archived semesters cannot receive new offerings.</p> : (
        <form noValidate onSubmit={(e) => void generate(e)} className="mt-3 space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <SearchableSelect id={`${ids}-section`} label="Section" value={sectionId} disabled={busy}
              options={sections.map((s) => ({ value: String(s.section_id), label: s.name }))} onChange={setSectionId} />
            <div><label htmlFor={`${ids}-curriculum`} className="dashboard-muted mb-1 block text-xs font-medium">Applicable curriculum version</label>
              <select id={`${ids}-curriculum`} value={curriculumId} disabled={busy || !curricula}
                onChange={(e) => { setCurriculumId(e.target.value); setErrors({}); setFailure(''); setCodes({}); }} className={fieldClass}>
                <option value="">{!sectionId ? 'Choose a section first' : curricula && curricula.length === 0 ? 'No applicable published curriculum' : 'Choose…'}</option>
                {(curricula ?? []).map((c) => <option key={c.curriculum_id} value={c.curriculum_id}>{c.label} ({c.course.code} year {c.year_level ?? 'all'})</option>)}
              </select></div>
          </div>
          {blocked.includes('version_mixing') && (
            <p role="alert" className="dashboard-error-block rounded-xl border p-3 text-sm">This section already has offerings from another curriculum version this semester. Versions are never mixed.</p>)}
          {blocked.includes('not_available') && preview && (
            <p role="alert" className="dashboard-error-block rounded-xl border p-3 text-sm">These prescribed subjects are inactive or retired:
              {' '}{preview.unavailable_subjects.join(', ')}. Generation needs the complete plan, so nothing can be generated until the curriculum is replaced.</p>)}
          {preview && preview.rows.length > 0 && (
            <div className="relative overflow-x-auto">
              <table className="w-full min-w-[620px] text-left text-sm">
                <caption className="sr-only">Prescribed subjects of {preview.curriculum.label} for {preview.section.name}</caption>
                <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
                  <th scope="col" className="px-2 py-3">Subject</th><th scope="col" className="px-2 py-3">Description</th>
                  <th scope="col" className="px-2 py-3">Units</th><th scope="col" className="px-2 py-3">Status</th>
                  <th scope="col" className="px-2 py-3">MIS code</th></tr></thead>
                <tbody>{preview.rows.map((r) => {
                  const inputId = `${ids}-mis-${r.curriculum_subject_id}`;
                  return (
                    <tr key={r.curriculum_subject_id} className="border-b align-top last:border-0">
                      <td className="dashboard-heading px-2 py-3 font-semibold">{r.subject.code}</td>
                      <td className="dashboard-muted px-2 py-3">{r.subject.title}</td>
                      <td className="dashboard-muted px-2 py-3">{units(r.subject)}</td>
                      <td className="px-2 py-3">{r.existing_offering ? (<>
                        <span className="dashboard-heading">Already generated</span>
                        {r.existing_offering.assignment_status !== 'assigned' && (
                          <span className="dashboard-muted block text-xs">{r.existing_offering.assignment_status === 'ineligible'
                            ? 'Instructor no longer eligible' : 'No instructor yet'}</span>)}
                      </>) : <span className="dashboard-accent font-medium">To be generated</span>}</td>
                      <td className="px-2 py-3">{r.existing_offering ? (
                        <ExistingCell row={r.existing_offering} canEdit={!busy} onEdit={() => setEditing(r)} />) : (<>
                        <input id={inputId} aria-label={`MIS code for ${r.subject.code}`} value={codes[r.curriculum_subject_id] ?? ''}
                          disabled={busy || !preview.can_generate} autoComplete="off" required
                          aria-invalid={errors[r.curriculum_subject_id] ? true : undefined}
                          aria-describedby={errors[r.curriculum_subject_id] ? `${inputId}-error` : undefined}
                          onChange={(e) => { setCodes((v) => ({ ...v, [r.curriculum_subject_id]: e.target.value }));
                            setErrors((x) => ({ ...x, [r.curriculum_subject_id]: '' })); }} className={`${fieldClass} sm:w-40`} />
                        {errors[r.curriculum_subject_id] && <p id={`${inputId}-error`} className="dashboard-error mt-1 text-xs">{errors[r.curriculum_subject_id]}</p>}
                      </>)}</td>
                    </tr>);
                })}</tbody>
              </table>
            </div>)}
          {preview && preview.rows.length === 0 && <p className="dashboard-muted text-sm">This curriculum has no subjects for this semester.</p>}
          {preview && preview.complete && (
            <p role="status" className="dashboard-success rounded-xl border p-3 text-sm">All {plural(preview.prescribed_count, 'prescribed offering')} of
              {' '}{preview.curriculum.label} already exist for {preview.section.name}. Nothing needs to be generated.</p>)}
          {preview && (preview.existing_without_mis_code > 0 || preview.existing_without_instructor > 0) && (
            <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm"><span aria-hidden="true" className="mr-2 font-bold">!</span>
              Students cannot complete their academic setup in this section yet:
              {preview.existing_without_mis_code > 0 && ` ${plural(preview.existing_without_mis_code, 'offering')} without a valid MIS code.`}
              {preview.existing_without_instructor > 0 && ` ${plural(preview.existing_without_instructor, 'offering')} without an eligible instructor.`}</p>)}
          <FailureText text={failure} />
          {preview && (
            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" className={secondaryButton} disabled={busy} onClick={() => setSectionId('')}>Clear</button>
              <button type="submit" className={primaryButton} disabled={busy || !preview.can_generate}>
                {busy ? 'Generating…' : missing.length ? `Generate ${plural(missing.length, 'missing offering')}` : 'Nothing to generate'}</button>
            </div>)}
        </form>)}
      {editing?.existing_offering && preview && (
        <MisCodeDialog offering={editing.existing_offering} subjectCode={editing.subject.code} sectionName={preview.section.name}
          onClose={() => setEditing(null)}
          onSaved={(text) => { setEditing(null); setVersion((v) => v + 1); onChanged(text); }} />)}
    </section>
  );
}

/** Separate action: one prescribed subject that the section does not have yet (same relationship rules). */
export function IndividualOffering({ semesterId, sections, open, onChanged }: { semesterId: number; sections: Section[]; open: boolean;
  onChanged: (text: string) => void }) {
  const ids = useId();
  const [sectionId, setSectionIdRaw] = useState('');
  const [candidatesState, setCandidatesState] = useState<{ key: string; list: Candidate[] } | null>(null);
  const [entryId, setEntryId] = useState('');
  const [mis, setMis] = useState('');
  const [error, setError] = useState('');
  const [failure, setFailure] = useState('');
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const key = `${semesterId}|${sectionId}|${version}`;
  const candidates = candidatesState && candidatesState.key === key ? candidatesState.list : null;
  function setSectionId(value: string) { setSectionIdRaw(value); setEntryId(''); setMis(''); setError(''); setFailure(''); }

  useEffect(() => {
    if (!sectionId) return undefined;
    let cancelled = false;
    listCandidates(semesterId, Number(sectionId)).then((list) => { if (!cancelled) setCandidatesState({ key, list }); })
      .catch((e: unknown) => { if (!cancelled) setFailure(configErrorText(e)); });
    return () => { cancelled = true; };
  }, [semesterId, sectionId, key]);

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = normalizeMis(mis);
    const problem = misProblem(code, new Set());
    setError(problem); setFailure('');
    if (problem) { document.getElementById(`${ids}-mis`)?.focus(); return; }
    setBusy(true);
    try {
      const made = await createOffering({ semester_id: semesterId, section_id: Number(sectionId), curriculum_subject_id: Number(entryId), mis_code: code });
      onChanged(`${made.subject.code} (${made.section.name}) was added with MIS code ${made.mis_code}. This change is audited.`);
      setEntryId(''); setMis(''); setVersion((v) => v + 1);
    } catch (e: unknown) {
      const found = fieldErrors(e);
      if (found.mis_code) setError(found.mis_code); else setFailure(configErrorText(e));
    } finally { setBusy(false); }
  }

  return (
    <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-title`}>
      <h3 id={`${ids}-title`} className="dashboard-heading text-base font-semibold">Add an individual offering</h3>
      <p className="dashboard-muted mt-1 text-xs">For one prescribed subject that a section does not have yet this semester. The same curriculum,
        section, semester and MIS code rules apply; versions are never mixed.</p>
      {!open ? <p role="status" className="dashboard-muted mt-3 text-sm">Closed and Archived semesters cannot receive new offerings.</p> : (
        <form noValidate onSubmit={(e) => void add(e)} className="mt-3 space-y-3">
          <div className="grid gap-3 sm:grid-cols-3">
            <SearchableSelect id={`${ids}-section`} label="Section" value={sectionId} disabled={busy}
              options={sections.map((s) => ({ value: String(s.section_id), label: s.name }))} onChange={setSectionId} />
            <div><label htmlFor={`${ids}-subject`} className="dashboard-muted mb-1 block text-xs font-medium">Prescribed subject</label>
              <select id={`${ids}-subject`} value={entryId} disabled={busy || !candidates || candidates.length === 0}
                onChange={(e) => setEntryId(e.target.value)} className={fieldClass}>
                <option value="">{!sectionId ? 'Choose a section first' : candidates && candidates.length === 0 ? 'Every prescribed subject is offered' : 'Choose…'}</option>
                {(candidates ?? []).map((c) => <option key={c.curriculum_subject_id} value={c.curriculum_subject_id}>{c.subject.code} · {c.subject.title} ({c.curriculum.label})</option>)}
              </select></div>
            <div><label htmlFor={`${ids}-mis`} className="dashboard-muted mb-1 block text-xs font-medium">MIS code</label>
              <input id={`${ids}-mis`} value={mis} disabled={busy || !entryId} autoComplete="off"
                aria-invalid={error ? true : undefined} aria-describedby={error ? `${ids}-mis-error` : undefined}
                onChange={(e) => { setMis(e.target.value); setError(''); }} className={fieldClass} />
              {error && <p id={`${ids}-mis-error`} className="dashboard-error mt-1 text-xs">{error}</p>}</div>
          </div>
          <FailureText text={failure} />
          <div className="flex justify-end"><button type="submit" className={primaryButton} disabled={busy || !entryId}>
            {busy ? 'Adding…' : 'Add offering'}</button></div>
        </form>)}
    </section>
  );
}

const READINESS_TEXT: Record<string, string> = {
  no_curriculum: 'No published curriculum applies to this course and year level.',
  ambiguous_curriculum: 'More than one published curriculum applies. Generate the offerings from one of them.',
  no_offerings: 'No offerings for this semester.',
  version_mixing: 'Offerings come from more than one curriculum version.',
  curriculum_term_empty: 'The curriculum has no subjects for this semester.',
  missing_offerings: 'Missing offerings',
  subject_unavailable: 'Inactive or retired subjects',
  mis_code_missing: 'No MIS code',
  mis_code_invalid: 'Invalid MIS code',
  instructor_unassigned: 'No instructor assigned',
  instructor_ineligible: 'Instructor no longer eligible',
};
const STATUS_TEXT = { ready: 'Ready', incomplete: 'Incomplete', not_configured: 'Not configured' } as const;
const FEE_TEXT: Record<string, string> = { no_fee_configured: 'no fee is configured', fee_awaiting_approval: 'the fee awaits approval' };

/** AC-R06: per-section readiness, kept separate from the global activation eligibility. */
export function ReadinessPanel({ semesterId, reloadKey }: { semesterId: number; reloadKey: number }) {
  const ids = useId();
  const [state, setState] = useState<{ key: string; scope: string; data: AcademicReadiness } | { key: string; error: unknown } | null>(null);
  const [retry, setRetry] = useState(0);
  const [page, setPage] = useState(1);
  const scope = `${semesterId}|${reloadKey}`;
  const key = `${scope}|${retry}|${page}`;
  useEffect(() => {
    let cancelled = false;
    getReadiness(semesterId, page).then((data) => { if (!cancelled) setState({ key, scope, data }); })
      .catch((error: unknown) => { if (!cancelled) setState({ key, error }); });
    return () => { cancelled = true; };
  }, [semesterId, page, scope, key]);
  const current = state && state.key === key ? state : null;
  const data = state && 'data' in state && state.scope === scope ? state.data : null;
  const activation = data ? (data.activation.status === 'Active' ? 'This semester is active.'
    : data.activation.available ? 'This semester can be activated.'
      : data.activation.status === 'Draft' ? `This semester cannot be activated yet (${data.activation.missing.map((m) => m.replace(/_/g, ' ')).join(', ') || 'not enabled'}).`
        : `This semester is ${data.activation.status.toLowerCase()}.`) : '';
  const fee = data?.fee ? (data.fee.status === 'ready' ? 'Organizational fee: approved.'
    : `Organizational fee: not ready (${FEE_TEXT[data.fee.reason] ?? 'unavailable'}).`) : '';
  return (
    <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-title`} aria-busy={!current}>
      <h3 id={`${ids}-title`} className="dashboard-heading text-base font-semibold">Academic readiness</h3>
      <p className="dashboard-muted mt-1 text-xs">Each section's prescribed subjects compared with its offerings: valid offerings have every
        relationship and an official MIS code; assigned offerings also have an eligible instructor.</p>
      {!current && <p role="status" className="dashboard-muted mt-3 text-sm">Loading academic readiness…</p>}
      {current && 'error' in current && <LoadFailure error={current.error} onRetry={() => setRetry((v) => v + 1)} />}
      {data && (<>
        <p className="dashboard-heading mt-3 text-sm" aria-live="polite">{activation} {fee}</p>
        <p className="dashboard-muted mt-1 text-xs"><strong className="dashboard-heading">{data.counts.ready}</strong> ready ·
          {' '}<strong className="dashboard-heading">{data.counts.incomplete}</strong> incomplete ·
          {' '}<strong className="dashboard-heading">{data.counts.not_configured}</strong> not configured, of {plural(data.counts.total, 'active section')} assessed.</p>
        {data.warnings.includes('incomplete_sections') && (
          <p role="status" className="dashboard-warning mt-3 rounded-xl border p-3 text-sm"><span aria-hidden="true" className="mr-2 font-bold">!</span>
            Activation does not wait for every section, but students of incomplete sections cannot complete their academic setup until the
            listed gaps are fixed.</p>)}
        {!data.participation_recorded && data.counts.total > 0 && (
          <p className="dashboard-muted mt-2 text-xs">The Workspace does not record which sections run this semester. The assessment covers active
            section definitions. Sections without offerings are shown as Not configured.</p>)}
        {data.sections.length === 0 ? <p className="dashboard-muted mt-3 text-sm">No active sections yet.</p> : (
          <div className="relative mt-3 overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-sm">
              <caption className="sr-only">Academic readiness by section</caption>
              <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
                <th scope="col" className="px-2 py-3">Section</th><th scope="col" className="px-2 py-3 text-right">Required subjects</th>
                <th scope="col" className="px-2 py-3 text-right">Valid offerings</th><th scope="col" className="px-2 py-3 text-right">Assigned offerings</th>
                <th scope="col" className="px-2 py-3">Status</th></tr></thead>
              <tbody>{data.sections.map((r) => (
                <tr key={r.section.section_id} className="border-b align-top last:border-0">
                  <th scope="row" className="dashboard-heading px-2 py-3 font-semibold">{r.section.name}
                    {r.curriculum && <span className="dashboard-muted block text-xs font-normal">{r.curriculum.label}</span>}</th>
                  <td className="px-2 py-3 text-right tabular-nums">{r.required_subjects ?? '—'}</td>
                  <td className="px-2 py-3 text-right tabular-nums">{r.valid_offerings}</td>
                  <td className="px-2 py-3 text-right tabular-nums">{r.assigned_offerings}</td>
                  <td className="px-2 py-3"><StatusBadge status={r.status} />
                    {r.reasons.length > 0 && <ul className="dashboard-muted mt-1 space-y-0.5 text-xs">{r.reasons.map((x) => (
                      <li key={x.reason}>{READINESS_TEXT[x.reason] ?? 'Needs attention'}{x.subjects.length ? `: ${x.subjects.join(', ')}` : ''}</li>))}</ul>}
                    <span className="sr-only">{STATUS_TEXT[r.status]}</span></td>
                </tr>))}</tbody>
            </table>
          </div>)}
        {(data.page > 1 || data.has_next) && <Pager label="Academic readiness" page={data.page} hasNext={data.has_next}
          total={data.counts.total} loading={!current} onPage={setPage} />}
      </>)}
    </section>
  );
}
