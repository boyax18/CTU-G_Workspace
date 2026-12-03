/** Instructor subject assignments (clearance.teaching_assignments.manage + teaching write switch; AC-V05).
 *
 * The School Admin chooses an Instructor, a School year and Semester, a Class section and several of that
 * section's curriculum subjects for the semester, then assigns them all in ONE atomic request: any invalid,
 * unavailable or already assigned subject refuses the whole request (nothing is silently reassigned). No
 * Subject offering is created by hand (AC-V03): Django creates the internal class records. MIS code, subject
 * code and title always come from the Subject record. Reassign, revoke and history act on one assigned
 * subject of one class section and keep every earlier assignment as history. */
import { useEffect, useId, useState } from 'react';
import { ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED } from '../academicConfigurationConfig.ts';
import {
  assignSubjects, configErrorText, listSubjectAssignments, searchAssignmentSections, searchInstructors, subjectOptions,
} from '../academicConfigurationApi.ts';
import type { Instructor, Offering, SectionRef, SubjectOption, SubjectOptions } from '../academicConfigurationApi.ts';
import { compactButton, fieldClass, primaryButton, secondaryButton } from '../academicStyles.ts';
import { normalizeMis } from '../misCode.ts';
import { ConfirmDialog, DataTable, LoadFailure, NoticeBlock, Pager, StatusBadge } from './configUi.tsx';
import type { Notice } from './configUi.tsx';
import { instructorName, offeringLabel } from './configHelpers.ts';
import { useDebounced, usePeriodSelection } from './configHooks.ts';
import type { PeriodSelection } from './configHooks.ts';
import { HistoryDialog, PeriodPicker, ReassignDialog, RevokeDialog } from './periodAndAssignments.tsx';
import { ReadinessPanel } from './ReadinessPanel.tsx';

/** Semesters whose assignments can still change (Closed and Archived keep theirs as history). */
const OPEN_STATUSES = ['Draft', 'Active', 'Deactivated'];

const BLOCKER_TEXT: Record<string, string> = {
  period_closed: 'Closed and Archived semesters keep their assignments as history.',
  not_available: 'This class section or its course is inactive.',
  version_mixing: 'This class section already has subjects from more than one curriculum version this semester.',
  not_published: "The curriculum version already used by this class section this semester was retired. Its assignments stay as history.",
  no_curriculum: "No published curriculum applies to this class section's course and year level. Create one in Curriculum first.",
  ambiguous_curriculum: 'More than one published curriculum applies to this class section. Retire the older version in Curriculum first.',
};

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
              <span className="dashboard-heading min-w-0">{instructorName(i)}</span>
              <span className="dashboard-muted text-xs">· {i.workload?.offering_count ?? 0} assigned</span>
            </label>))}
        </div>)}
      {selected && (
        <p className="dashboard-muted text-xs" aria-live="polite">Selected: <strong className="dashboard-heading">{instructorName(selected)}</strong> ·
          {' '}{selected.workload?.offering_count ?? 0} assigned subjects · {selected.workload?.subject_count ?? 0} unique subjects this semester</p>)}
    </fieldset>
  );
}

/** Searchable Class section selector (server search by "BSIT - 1A", "1A" or a course code). */
function SectionPicker({ value, onChange, label = 'Class section', allowAll = false }: { value: SectionRef | null;
  onChange: (s: SectionRef | null) => void; label?: string; allowAll?: boolean }) {
  const ids = useId();
  const [query, setQuery] = useState('');
  const q = useDebounced(query.trim());
  const [results, setResults] = useState<SectionRef[] | null>(null);
  const [failure, setFailure] = useState('');
  useEffect(() => {
    let cancelled = false;
    searchAssignmentSections(q).then((r) => { if (!cancelled) { setResults(r); setFailure(''); } })
      .catch((e: unknown) => { if (!cancelled) setFailure(configErrorText(e)); });
    return () => { cancelled = true; };
  }, [q]);
  const options = results ?? [];
  const shown = value && !options.some((s) => s.section_id === value.section_id) ? [value, ...options] : options;
  return (
    <div className="min-w-0">
      <label htmlFor={`${ids}-section`} className="dashboard-muted mb-1 block text-xs font-medium">{label}</label>
      <div className="grid gap-2">
        <input type="search" aria-label={`Search ${label.toLowerCase()}`} aria-controls={`${ids}-section`} value={query} maxLength={50}
          placeholder="Type to search, for example BSIT - 1A" onChange={(e) => setQuery(e.target.value)} className={fieldClass} />
        <select id={`${ids}-section`} value={value ? String(value.section_id) : ''} className={fieldClass}
          onChange={(e) => onChange(shown.find((s) => String(s.section_id) === e.target.value) ?? null)}>
          <option value="">{allowAll ? 'All class sections' : results === null ? 'Loading…' : shown.length ? 'Choose a class section' : 'Nothing matches'}</option>
          {shown.map((s) => <option key={s.section_id} value={s.section_id}>{s.name}</option>)}
        </select>
      </div>
      {failure && <p role="alert" className="dashboard-error mt-1 text-xs">{failure}</p>}
    </div>
  );
}

const optionLabel = (o: { mis_code: string | null; code: string; title: string }) => `${o.mis_code ?? 'No MIS code'} · ${o.code} · ${o.title}`;

/** The section's curriculum subjects for the semester (searchable by MIS code, subject code or title) and the
 * table of selected subjects; each selected subject can be removed before submission. */
function SubjectPicker({ semesterId, section, selected, onChange }: { semesterId: number; section: SectionRef;
  selected: SubjectOption[]; onChange: (next: SubjectOption[]) => void }) {
  const ids = useId();
  const [query, setQuery] = useState('');
  const q = useDebounced(normalizeMis(query));
  const [data, setData] = useState<{ q: string; value: SubjectOptions } | null>(null);
  const [failure, setFailure] = useState('');
  useEffect(() => {
    let cancelled = false;
    subjectOptions(semesterId, section.section_id, q).then((value) => { if (!cancelled) { setData({ q, value }); setFailure(''); } })
      .catch((e: unknown) => { if (!cancelled) setFailure(configErrorText(e)); });
    return () => { cancelled = true; };
  }, [q, semesterId, section.section_id]);
  const chosen = new Set(selected.map((s) => s.subject_id));
  const toggle = (o: SubjectOption, on: boolean) => onChange(on ? [...selected, o] : selected.filter((s) => s.subject_id !== o.subject_id));
  const options = data?.value ?? null;
  const loading = !failure && (data === null || data.q !== q);
  return (
    <fieldset className="min-w-0 space-y-3 rounded-xl border p-3">
      <legend className="dashboard-heading px-1 text-sm font-semibold">Subjects <span className="dashboard-muted font-normal">({selected.length} selected)</span></legend>
      {options?.curriculum && <p className="dashboard-muted text-xs">Curriculum: <strong className="dashboard-heading">{options.curriculum.label}</strong> ·
        prescribed subjects of {section.name} for this semester.</p>}
      {options?.blocker && <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm"><span aria-hidden="true" className="mr-2 font-bold">!</span>
        {BLOCKER_TEXT[options.blocker] ?? 'Subjects cannot be assigned to this class section right now.'}</p>}
      <label htmlFor={`${ids}-q`} className="dashboard-muted flex flex-col gap-1 text-xs font-medium">Search MIS code, subject code or title / description
        <input id={`${ids}-q`} type="search" value={query} maxLength={50} onChange={(e) => setQuery(e.target.value)} className={fieldClass} /></label>
      {failure && <p role="alert" className="dashboard-error text-xs">{failure}</p>}
      {loading && <p role="status" className="dashboard-muted text-xs">Loading subjects…</p>}
      {!loading && options && options.results.length === 0 && !options.blocker && (
        <p className="dashboard-muted text-xs">{q ? 'No subject of this curriculum matches.' : 'The curriculum has no subjects for this semester.'}</p>)}
      {!loading && options && options.results.length > 0 && (
        <ul className="max-h-64 space-y-1 overflow-y-auto" aria-label="Curriculum subjects search results">
          {options.results.map((o) => (
            <li key={o.subject_id}><label className="flex min-h-11 items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1 h-4 w-4" checked={chosen.has(o.subject_id)} disabled={o.state !== 'available' && !chosen.has(o.subject_id)}
                onChange={(e) => toggle(o, e.target.checked)} />
              <span className="min-w-0"><span className="dashboard-heading type-code">{o.mis_code ?? 'No MIS code'}</span>
                <span className="dashboard-heading"> · {o.code}</span><span className="dashboard-muted"> · {o.title}</span>
                {o.state === 'assigned' && o.instructor && <span className="dashboard-muted block text-xs">Already assigned to {instructorName(o.instructor)}</span>}
                {o.problem === 'mis_code_missing' && <span className="dashboard-muted block text-xs">Add the MIS code in Subjects before assigning it.</span>}
                {o.problem === 'inactive' && <span className="dashboard-muted block text-xs">Inactive or retired subject.</span>}</span>
            </label></li>))}
        </ul>)}
      <div>
        <p id={`${ids}-selected`} className="dashboard-muted text-xs font-medium">Selected subjects</p>
        {selected.length === 0 ? <p className="dashboard-muted text-xs">None yet.</p> : (
          <div className="relative mt-1 overflow-x-auto">
            <table className="dashboard-record-table w-full min-w-[480px] text-left text-sm" aria-labelledby={`${ids}-selected`}>
              <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
                <th scope="col" className="px-2 py-2">MIS Code</th><th scope="col" className="px-2 py-2">Subject Code</th>
                <th scope="col" className="px-2 py-2">Title / Description</th><th scope="col" className="px-2 py-2 text-right">Action</th></tr></thead>
              <tbody>{selected.map((o) => (
                <tr key={o.subject_id} className="border-b align-top last:border-0">
                  <td className="dashboard-heading px-2 py-2 type-code">{o.mis_code}</td>
                  <td className="dashboard-heading px-2 py-2 type-code">{o.code}</td>
                  <td className="dashboard-muted px-2 py-2">{o.title}</td>
                  <td className="px-2 py-2 text-right"><button type="button" className={compactButton} onClick={() => toggle(o, false)}>
                    Remove<span className="sr-only"> {optionLabel(o)}</span></button></td>
                </tr>))}</tbody>
            </table>
          </div>)}
      </div>
    </fieldset>
  );
}

/** The assignment form; remounted per semester (and after each assignment), so nothing stale survives. */
function AssignPanel({ period, onAssigned }: { period: PeriodSelection; onAssigned: (text: string) => void }) {
  const ids = useId();
  const semester = period.semester;
  const [instructor, setInstructor] = useState<Instructor | null>(null);
  const [section, setSection] = useState<SectionRef | null>(null);
  const [selected, setSelected] = useState<SubjectOption[]>([]);
  const [confirming, setConfirming] = useState(false);
  if (!semester) return null;
  const current = instructor?.workload?.offering_count ?? 0;
  return (
    <section className="dashboard-panel space-y-4 rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-assign`}>
      <div>
        <h3 id={`${ids}-assign`} className="dashboard-heading text-base font-semibold">Assign subjects</h3>
        <p className="dashboard-muted mt-1 text-xs">Choose the instructor, the academic period and the class section, then the subjects to
          assign. MIS code, subject code and title come from each subject’s record.</p>
      </div>
      <PeriodPicker period={period} />
      <div className="grid gap-3 lg:grid-cols-2">
        <InstructorPicker semesterId={semester.semester_id} selected={instructor} onSelect={setInstructor} />
        <div className="min-w-0 space-y-3 rounded-xl border p-3">
          <SectionPicker value={section} onChange={(s) => { setSection(s); setSelected([]); }} />
          <p className="dashboard-muted text-xs">Each subject of a class section has one responsible instructor. The same subject can be
            assigned to different instructors in different class sections.</p>
        </div>
      </div>
      {section
        ? <SubjectPicker key={`${semester.semester_id}-${section.section_id}`} semesterId={semester.semester_id} section={section}
            selected={selected} onChange={setSelected} />
        : <p className="dashboard-muted rounded-xl border border-dashed p-3 text-center text-sm">Choose a class section to list its curriculum subjects.</p>}
      <p className="dashboard-muted text-xs" aria-live="polite">Current assignments: <strong className="dashboard-heading">{current}</strong> ·
        After assigning: <strong className="dashboard-heading">{current + selected.length}</strong></p>
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" className={secondaryButton} onClick={() => { setInstructor(null); setSection(null); setSelected([]); }}>Clear</button>
        <button type="button" className={primaryButton} disabled={!instructor || !section || selected.length === 0} onClick={() => setConfirming(true)}>
          Assign subjects</button>
      </div>
      {confirming && instructor && section && (
        <ConfirmDialog title={`Assign ${selected.length} subject${selected.length === 1 ? '' : 's'} to ${instructor.full_name ?? instructor.ctug_id}?`}
          confirmLabel="Assign subjects" busyLabel="Assigning…" onClose={() => setConfirming(false)}
          body={<><p>{section.name} · {semester.label}, S.Y. {semester.school_year_label}. All selected subjects are assigned together. If any
            subject is no longer available or already has an instructor, nothing is assigned. This action is audited.</p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">{selected.map((o) => <li key={o.subject_id}>{optionLabel(o)}</li>)}</ul></>}
          confirm={async () => {
            const result = await assignSubjects({ instructor_account_id: instructor.account_id, school_year_id: semester.school_year_id,
              semester_id: semester.semester_id, section_id: section.section_id, subject_ids: selected.map((o) => o.subject_id) });
            onAssigned(`${result.assigned} subject${result.assigned === 1 ? ' was' : 's were'} assigned to ${instructorName(instructor)} for ${section.name}.`);
          }}
          onDone={() => setConfirming(false)} />)}
    </section>
  );
}

type Dialog = { kind: 'reassign' | 'revoke' | 'history'; offering: Offering } | null;

function InstructorCell({ offering }: { offering: Offering }) {
  if (!offering.assignment) return <span className="dashboard-muted">Not assigned</span>;
  return <>{offering.assignment.instructor.full_name ?? 'Name not recorded'}
    <span className="dashboard-muted block text-xs">CTU-G ID {offering.assignment.instructor.ctug_id}</span>
    {!offering.assignment.eligible && <StatusBadge status="ineligible" />}</>;
}

export default function InstructorAssignmentsTab({ canAssign }: { canAssign: boolean }) {
  const ids = useId();
  const period = usePeriodSelection();
  const [notice, setNotice] = useState<Notice>(null);
  const [query, setQuery] = useState('');
  const q = useDebounced(normalizeMis(query));
  const [sectionFilter, setSectionFilter] = useState<SectionRef | null>(null);
  const [assignment, setAssignment] = useState('');
  const [page, setPage] = useState(1);
  const [version, setVersion] = useState(0);
  const [list, setList] = useState<{ status: 'loading' } | { status: 'failed'; error: unknown }
    | { status: 'ready'; data: Awaited<ReturnType<typeof listSubjectAssignments>> }>({ status: 'loading' });
  const [dialog, setDialog] = useState<Dialog>(null);
  const semesterId = Number(period.semesterId) || 0;
  const sectionId = sectionFilter?.section_id;

  useEffect(() => {
    if (!semesterId) return undefined;
    let cancelled = false;
    listSubjectAssignments({ semester_id: semesterId, q: q || undefined, page, section_id: sectionId,
      assignment: assignment === 'assigned' || assignment === 'unassigned' ? assignment : undefined })
      .then((data) => { if (!cancelled) setList({ status: 'ready', data }); })
      .catch((error: unknown) => { if (!cancelled) setList({ status: 'failed', error }); });
    return () => { cancelled = true; };
  }, [semesterId, q, page, sectionId, assignment, version]);

  const open = period.semester ? OPEN_STATUSES.includes(period.semester.status) : false;
  const writable = canAssign && Boolean(period.features?.teaching_assignments) && ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED && open;
  const reload = () => setVersion((v) => v + 1);
  const done = (text: string) => { setDialog(null); setNotice({ kind: 'success', text }); reload(); };
  const ready = list.status === 'ready' ? list.data : null;

  return (
    <div className="space-y-4">
      {(!writable || !period.semester) && (
        <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-period`}>
          <h3 id={`${ids}-period`} className="dashboard-heading text-base font-semibold">Academic period</h3>
          <p className="dashboard-muted mt-1 mb-3 text-xs">Subjects are assigned per class section for one semester. These records do not prove any
            student's CTU enrollment.</p>
          <PeriodPicker period={period} />
        </section>)}
      {period.semester && !writable && (
        <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm"><span aria-hidden="true" className="mr-2 font-bold">!</span>
          {open ? 'Instructor subject assignments are not enabled in this session.' : 'Closed and Archived semesters keep their assignments as history.'}</p>)}
      {period.semester && writable && (
        <AssignPanel key={`${semesterId}-${version}`} period={period}
          onAssigned={(text) => { setNotice({ kind: 'success', text }); setPage(1); reload(); }} />)}
      <NoticeBlock notice={notice} />
      {period.semester && (
        <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-list`}>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="min-w-0">
              <h3 id={`${ids}-list`} className="dashboard-heading text-base font-semibold">Instructor subject assignments · {period.semester.label}, S.Y. {period.semester.school_year_label}</h3>
              {ready && <p className="dashboard-muted mt-1 text-xs" aria-live="polite">
                <strong className="dashboard-heading">{ready.counts.total}</strong> subjects · <strong className="dashboard-heading">{ready.counts.assigned}</strong> assigned ·
                {' '}<strong className="dashboard-heading">{ready.counts.unassigned}</strong> without an instructor. Students cannot select a subject without an instructor.</p>}
            </div>
          </div>
          <div role="search" aria-label="Instructor subject assignments" className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <label className="dashboard-muted flex min-w-0 flex-col gap-1 text-xs font-medium">Search MIS code, subject, title or instructor
              <input type="search" value={query} maxLength={50} onChange={(e) => { setQuery(e.target.value); setPage(1); }} className={fieldClass} /></label>
            <SectionPicker label="Filter by class section" allowAll value={sectionFilter} onChange={(s) => { setSectionFilter(s); setPage(1); }} />
            <label className="dashboard-muted flex min-w-0 flex-col gap-1 text-xs font-medium">Assignment status
              <select value={assignment} onChange={(e) => { setAssignment(e.target.value); setPage(1); }} className={fieldClass}>
                <option value="">All</option><option value="assigned">Assigned</option><option value="unassigned">Without an instructor</option></select></label>
          </div>
          {list.status === 'loading' && <p role="status" className="dashboard-muted mt-4 text-sm">Loading subject assignments…</p>}
          {list.status === 'failed' && <LoadFailure error={list.error} onRetry={reload} />}
          {ready && ready.results.length === 0 && (
            <p className="dashboard-muted mt-4 rounded-xl border border-dashed p-4 text-center text-sm">{q || sectionFilter || assignment
              ? 'Nothing matches this search.' : 'No subjects are assigned for this semester yet.'}</p>)}
          {ready && ready.results.length > 0 && (
            <DataTable caption="Instructor subject assignments" rows={ready.results} keyOf={(o) => o.offering_id}
              columns={[{ header: 'Instructor', key: true, cell: (o) => <InstructorCell offering={o} /> },
                { header: 'MIS Code', cell: (o) => <span className="dashboard-heading type-code">{o.mis_code ?? 'No MIS code'}</span> },
                { header: 'Subject Code', cell: (o) => <span className="dashboard-heading whitespace-nowrap type-code">{o.subject.code}</span> },
                { header: 'Title / Description', cell: (o) => <span className="block min-w-[12rem] max-w-xs">{o.subject.title}</span> },
                { header: 'Class Section', cell: (o) => <span className="whitespace-nowrap">{o.section.name}</span> }]}
              actions={(o) => (<>
                {writable && o.can_change_assignment && <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'reassign', offering: o })}>
                  {o.assignment ? 'Reassign' : 'Assign'}<span className="sr-only"> {offeringLabel(o)}</span></button>}
                {writable && o.can_change_assignment && o.assignment && <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'revoke', offering: o })}>
                  Revoke<span className="sr-only"> {offeringLabel(o)}</span></button>}
                <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'history', offering: o })}>History<span className="sr-only"> {offeringLabel(o)}</span></button>
              </>)} />)}
          {ready && <Pager label="Instructor subject assignments" page={page} hasNext={ready.has_next} total={ready.total} onPage={setPage} />}
        </section>)}
      {period.semester && <ReadinessPanel key={semesterId} semesterId={semesterId} reloadKey={version} />}
      {dialog?.kind === 'reassign' && (
        <ReassignDialog offering={dialog.offering} onClose={() => setDialog(null)} onDone={(o) => done(`${offeringLabel(o)}: the instructor assignment was saved.`)} />)}
      {dialog?.kind === 'revoke' && (
        <RevokeDialog offering={dialog.offering} onClose={() => setDialog(null)} onDone={(o) => done(`${offeringLabel(o)}: the assignment was revoked.`)} />)}
      {dialog?.kind === 'history' && <HistoryDialog offering={dialog.offering} onClose={() => setDialog(null)} />}
    </div>
  );
}
