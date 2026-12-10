/** WF-05.05 Enrollment Verification (MT-01; internally the Student Semester Onboarding) on the dashboard surface.
 *
 * Before completion for the Active semester: the four steps below (or the eligibility state), never the
 * School Year history. After the server reports completion (and while no semester is Active): the
 * completed records by School Year (EnrollmentHistory). The sidebar item stays available in every state.
 *
 * Exactly four steps: 1 Student classification, 2 Academic information, 3 Enrolled subjects, 4 Review and
 * submit. After a successful submission the server validates and finalizes in one transaction
 * (participation, enrolled offerings, clearance requirements, organizational fee obligation); there
 * is no post-submission verification stage. The Student's confirmation is recorded as
 * student-confirmed, never as independently verified. Every state comes from the server; the wizard
 * state is saved on the server, so a reload resumes it. Django re-checks the Student role context
 * and permission on every request.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { DashboardState } from '../../components/dashboard/DashboardStates';
import { useDashboardContext } from '../../hooks/useDashboardContext';
import { NoticeBlock } from '../academic/config/configUi.tsx';
import type { Notice } from '../academic/config/configUi.tsx';
import { compactButton, fieldClass, formatDate, primaryButton, secondaryButton } from '../academic/academicStyles.ts';
import { normalizeMis } from '../academic/misCode.ts';
import { ClearanceList } from './RecordParts.tsx';
import EnrollmentHistory from './EnrollmentHistory.tsx';
import OwnHistory from './OwnHistory.tsx';
import { useStudentGate } from './studentGateRules.ts';
import {
  OnboardingApiError, confirmSubjects, finalizeOnboarding, getContext, getReview, getStatus, getSubjectOptions, onboardingErrorText,
  instructorText, peso, saveAcademicInfo, saveStudentType,
} from './onboardingApi.ts';
import type { ContextCourse, Draft, Option, PeriodRef, Review, Status, StudentType, SubjectOptions, Units } from './onboardingApi.ts';

const STEPS = ['Student classification', 'Academic information', 'Enrolled subjects', 'Review and submit'] as const;
const periodLabel = (p: PeriodRef) => `${p.label}, S.Y. ${p.school_year_label}`;
const unitText = (o: Pick<Option['subject'], 'units'>) => (o.units !== null ? `${o.units} units` : 'Units not recorded');
/** MT-01: the subject columns shown during enrollment review (AC-V06 Units: one decimal place, "—" when none). */
const SUBJECT_HEADERS = ['MIS Code', 'Subject Code', 'Title / Description', 'Units', 'Class Section', 'Instructor'] as const;
const th = (h: string) => <th key={h} scope="col" className={`px-2 py-3${h === 'Units' ? ' text-right' : ''}`}>{h}</th>;

function SubjectCells({ o }: { o: Option }) {
  return (<>
    <td className="dashboard-heading px-2 py-3 type-code">{o.mis_code ?? '—'}</td>
    <td className="dashboard-heading px-2 py-3 type-code">{o.subject.code}</td>
    <td className="dashboard-muted px-2 py-3">{o.subject.title}</td>
    <td className="dashboard-muted px-2 py-3 text-right tabular-nums">{o.subject.units ?? '—'}</td>
    <td className="dashboard-muted px-2 py-3">{o.section.name}</td>
    <td className="dashboard-muted px-2 py-3">{o.instructor ?? (o.instructor_assigned ? 'Assigned (name not recorded)' : 'Not assigned')}</td>
  </>);
}
const PROBLEM_TEXT: Record<string, string> = {
  no_offerings: 'No subjects are assigned to instructors for this class section yet.',
  missing_offerings: 'A prescribed subject is not yet assigned to an instructor for this class section:',
  mis_code_missing: 'A subject has no official MIS code yet:',
  mis_code_invalid: 'The School Admin must correct the MIS code for',
  instructor_unassigned: 'A subject has no eligible assigned instructor yet:',
  instructor_conflict: 'You are the assigned instructor of:',
  subject_unavailable: 'A subject is no longer valid for this semester:',
  ambiguous_curriculum: 'The class section mixes curriculum versions:',
};

function ErrorBlock({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div role="alert" className="dashboard-error-block rounded-xl border p-4 text-sm">
      <p><span aria-hidden="true" className="mr-2 font-bold">!</span>{onboardingErrorText(error)}</p>
      {onRetry && <button type="button" className={`${secondaryButton} mt-3`} onClick={onRetry}>Try again</button>}
    </div>
  );
}

function Warn({ text }: { text: string }) {
  return <p className="dashboard-warning rounded-xl border p-4 text-sm"><span aria-hidden="true" className="mr-2 font-bold">!</span>{text}</p>;
}

function PeriodHeader({ status }: { status: Status }) {
  return (
    <dl className="grid gap-4 text-sm sm:grid-cols-3">
      <div><dt className="dashboard-muted text-xs">School year</dt><dd className="dashboard-heading font-semibold">{status.semester?.school_year_label ?? '—'}</dd></div>
      <div><dt className="dashboard-muted text-xs">Semester</dt><dd className="dashboard-heading font-semibold">{status.semester
        ? `${status.semester.label} · ${formatDate(status.semester.start_date)} to ${formatDate(status.semester.end_date)}` : '—'}</dd></div>
      <div><dt className="dashboard-muted text-xs">CTU-G ID</dt><dd className="dashboard-heading font-semibold">{status.student?.ctug_id ?? '—'}
        {status.student?.full_name && <span className="dashboard-muted block text-xs font-normal">{status.student.full_name}</span>}</dd></div>
    </dl>
  );
}

function Blocked({ status }: { status: Status }) {
  const e = status.eligibility;
  if (status.state === 'clearance_required') {
    const previous = status.previous_clearance;
    return (
      <section aria-labelledby="clearance-required" className="dashboard-panel space-y-4 rounded-2xl border p-4 sm:p-6">
        <h3 id="clearance-required" className="dashboard-heading text-lg font-semibold">Clearance required</h3>
        <p className="dashboard-muted text-sm">Enrollment verification for {status.semester ? periodLabel(status.semester) : 'the active semester'} opens
          after your clearance for {previous ? periodLabel(previous.semester) : 'your previous semester'} is cleared: every required
          signature and the applicable final approval.</p>
        {e?.basis === 'previous_correction_required' && <p className="dashboard-heading text-sm">A payment for that semester’s
          organizational fee was reversed after your clearance was completed, so that clearance is no longer valid. Settling the
          fee alone is not enough: the Department Chairperson must approve your clearance again.</p>}
        {previous && <ClearanceList clearance={previous.clearance} title={`Clearance · ${periodLabel(previous.semester)}`} />}
        {previous?.fee && <p className="dashboard-heading text-sm">Organizational fee: <span className="type-money">{peso(previous.fee.amount)}</span> · {previous.fee.status}</p>}
        <Warn text="If you were not enrolled in a semester in between, ask the School Admin in person to verify it against your official CTU records." />
      </section>);
  }
  const missing = e?.missing_gaps ?? [];
  const title = status.state === 'evidence_conflict' ? 'Your records need review' : 'Official verification needed';
  const body = status.state === 'gap_verification_required'
    ? 'You did not take part in the semesters below in the Workspace. A missing record does not prove you were not enrolled, so the School Admin must verify each one against your official CTU records before your enrollment verification opens. Your earlier clearance and any unpaid fees stay as they are.'
    : status.state === 'history_unverified'
      ? 'Your official record says you are continuing, but the Workspace has no participation for the earlier semesters below. The School Admin must verify them in person.'
      : status.state === 'verification_required'
        ? 'The Workspace has no earlier record of you. Freshmen and transferees are confirmed by the School Admin from your official CTU records before your first enrollment verification; a missing record alone is never treated as proof.'
        : 'Your official CTU record conflicts with your Workspace history. Visit the School Admin in person.';
  return (
    <section aria-labelledby="verification-needed" className="dashboard-panel space-y-4 rounded-2xl border p-4 sm:p-6">
      <h3 id="verification-needed" className="dashboard-heading text-lg font-semibold">{title}</h3>
      <p className="dashboard-muted text-sm">{body}</p>
      {missing.length > 0 && <ul className="list-disc space-y-1 pl-5 text-sm">{missing.map((p) => <li key={p.semester_id} className="dashboard-heading">{periodLabel(p)}</li>)}</ul>}
      <Warn text={status.correction_instructions} />
    </section>);
}

function StepList({ step, next, onSelect }: { step: number; next: number; onSelect: (s: number) => void }) {
  return (
    <ol aria-label="Setup steps" className="grid gap-2 sm:grid-cols-4">
      {STEPS.map((label, index) => {
        const n = index + 1; const current = n === step; const done = n < next;
        return (
          <li key={label}>
            <button type="button" disabled={n > next} aria-current={current ? 'step' : undefined} onClick={() => onSelect(n)}
              className={`${secondaryButton} w-full justify-start text-left ${current ? 'dashboard-accent' : ''}`}>
              <span aria-hidden="true">{done ? '✓' : n}</span><span>Step {n}: {label}{done ? ' (done)' : ''}</span>
            </button>
          </li>);
      })}
    </ol>
  );
}

function StepClassification({ status, draft, onSaved }: { status: Status; draft: Draft; onSaved: (s: Status) => void }) {
  const [choice, setChoice] = useState<StudentType | ''>(draft.student_type ?? '');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!choice) { setError('Choose Regular or Irregular.'); document.getElementById('student-type-Regular')?.focus(); return; }
    setBusy(true); setFailure(null);
    try { onSaved(await saveStudentType(choice, draft.version)); } catch (e: unknown) { setFailure(e); } finally { setBusy(false); }
  }
  return (
    <form noValidate onSubmit={(e) => void submit(e)} aria-busy={busy} className="space-y-4">
      <dl className="grid gap-4 text-sm sm:grid-cols-2">
        <div><dt className="dashboard-muted text-xs">School year</dt><dd className="dashboard-heading font-semibold">{status.semester?.school_year_label}</dd></div>
        <div><dt className="dashboard-muted text-xs">Semester</dt><dd className="dashboard-heading font-semibold">{status.semester?.label}</dd></div>
      </dl>
      <fieldset disabled={busy} className="space-y-3">
        <legend className="dashboard-heading font-semibold">Which describes you this semester? *</legend>
        {(['Regular', 'Irregular'] as const).map((value) => (
          <label key={value} className="flex min-h-11 items-start gap-3 rounded-xl border p-3 text-sm">
            <input id={`student-type-${value}`} type="radio" name="student-type" className="mt-1 h-4 w-4" checked={choice === value}
              aria-describedby={error ? 'student-type-error' : undefined} onChange={() => { setChoice(value); setError(''); }} />
            <span><span className="dashboard-heading font-semibold">{value} student</span>
              <span className="dashboard-muted block">{value === 'Regular' ? 'You take the prescribed curriculum subjects of your section.'
                : 'You take a different combination of subjects or offerings, possibly across sections.'}</span></span>
          </label>))}
        {error && <p id="student-type-error" className="dashboard-error text-sm">{error}</p>}
      </fieldset>
      {draft.student_type && choice && choice !== draft.student_type && (
        <p className="dashboard-muted text-xs">Changing your classification clears the subjects you already chose.</p>)}
      {failure !== null && <ErrorBlock error={failure} />}
      <button type="submit" className={primaryButton} disabled={busy}>{busy ? 'Saving…' : 'Save and continue'}</button>
    </form>
  );
}

function StepAcademicInfo({ status, draft, courses, onSaved }: { status: Status; draft: Draft; courses: ContextCourse[];
  onSaved: (s: Status) => void }) {
  const regular = draft.student_type === 'Regular';
  const start = draft.course ? { course: String(draft.course.course_id), year: String(draft.year_level ?? ''), section: String(draft.section?.section_id ?? '') }
    : status.prefill ? { course: String(status.prefill.course_id), year: String(status.prefill.year_level), section: '' }
      : { course: '', year: '', section: '' };
  const [courseId, setCourseId] = useState(start.course);
  const [year, setYear] = useState(start.year);
  const [sectionId, setSectionId] = useState(start.section);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);
  const course = courses.find((c) => String(c.course_id) === courseId);
  const years = course?.year_levels ?? [];
  const sections = course?.sections.filter((s) => String(s.year_level) === year) ?? [];
  const changed = draft.subjects.length > 0 && (courseId !== start.course || year !== start.year || sectionId !== start.section);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found: Record<string, string> = {};
    if (!courseId) found.course = 'Choose your course.';
    if (!year) found.year = 'Choose your year level.';
    if (regular && !sectionId) found.section = 'Regular students must choose their section.';
    setErrors(found);
    if (Object.keys(found).length) { document.getElementById(`academic-${Object.keys(found)[0]}`)?.focus(); return; }
    if (draft.version === null) return;
    setBusy(true); setFailure(null);
    try {
      onSaved(await saveAcademicInfo({ course_id: Number(courseId), year_level: Number(year), section_id: sectionId ? Number(sectionId) : null,
        expected_version: draft.version }));
    } catch (e: unknown) { setFailure(e); } finally { setBusy(false); }
  }
  return (
    <form noValidate onSubmit={(e) => void submit(e)} aria-busy={busy} className="space-y-4">
      <p className="dashboard-muted text-xs">Fields marked * are required. Use the details of your official CTU enrollment.</p>
      <fieldset disabled={busy} className="grid gap-4 sm:grid-cols-3">
        <div><label htmlFor="academic-course" className="dashboard-heading mb-1 block text-sm font-medium">Course *</label>
          <select id="academic-course" className={fieldClass} value={courseId} aria-invalid={errors.course ? true : undefined}
            onChange={(e) => { setCourseId(e.target.value); setYear(''); setSectionId(''); setErrors({}); }}>
            <option value="">Choose your course</option>
            {courses.map((c) => <option key={c.course_id} value={c.course_id}>{c.code} · {c.name}</option>)}
          </select>{errors.course && <p className="dashboard-error mt-1 text-xs">{errors.course}</p>}</div>
        <div><label htmlFor="academic-year" className="dashboard-heading mb-1 block text-sm font-medium">Year level *</label>
          <select id="academic-year" className={fieldClass} value={year} disabled={!course} aria-invalid={errors.year ? true : undefined}
            onChange={(e) => { setYear(e.target.value); setSectionId(''); setErrors({}); }}>
            <option value="">{course ? 'Choose your year level' : 'Choose a course first'}</option>
            {years.map((y) => <option key={y} value={y}>Year {y}</option>)}
          </select>{errors.year && <p className="dashboard-error mt-1 text-xs">{errors.year}</p>}</div>
        <div><label htmlFor="academic-section" className="dashboard-heading mb-1 block text-sm font-medium">Section{regular ? ' *' : ' (optional)'}</label>
          <select id="academic-section" className={fieldClass} value={sectionId} disabled={!year} aria-invalid={errors.section ? true : undefined}
            onChange={(e) => { setSectionId(e.target.value); setErrors({}); }}>
            <option value="">{!year ? 'Choose a year level first' : regular ? 'Choose your section' : 'No section'}</option>
            {sections.map((s) => <option key={s.section_id} value={s.section_id}>{s.name}{s.has_offerings ? '' : ' (no offerings yet)'}</option>)}
          </select>{errors.section && <p className="dashboard-error mt-1 text-xs">{errors.section}</p>}</div>
      </fieldset>
      {!regular && <p className="dashboard-muted text-xs">As an Irregular student you choose offerings from any section of your course in the next step.</p>}
      {changed && <p className="dashboard-muted text-xs">Changing these details clears the subjects you already chose.</p>}
      {failure !== null && <ErrorBlock error={failure} />}
      <button type="submit" className={primaryButton} disabled={busy}>{busy ? 'Saving…' : 'Save and continue'}</button>
    </form>
  );
}

function OfferingRow({ o }: { o: Option }) {
  return (<span className="min-w-0">
    <span className="dashboard-heading"><span className="type-code">{o.subject.code}</span> · {o.subject.title}</span>
    <span className="dashboard-muted block text-xs">MIS {o.mis_code ?? 'not recorded'} · {unitText(o.subject)} · {o.section.name} ·
      {' '}{instructorText(o)}</span>
  </span>);
}

function StepSubjects({ status, draft, onSaved }: { status: Status; draft: Draft; onSaved: (s: Status) => void }) {
  const regular = draft.student_type === 'Regular';
  const [query, setQuery] = useState('');
  const [applied, setApplied] = useState('');
  const [data, setData] = useState<SubjectOptions | null>(null);
  const [selected, setSelected] = useState<Option[]>(draft.subjects);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);
  useEffect(() => {
    let cancelled = false;
    getSubjectOptions(regular ? undefined : applied || undefined).then((d) => { if (!cancelled) { setData(d); setFailure(null); } })
      .catch((e: unknown) => { if (!cancelled) setFailure(e); });
    return () => { cancelled = true; };
  }, [regular, applied]);
  useEffect(() => {
    const timer = window.setTimeout(() => setApplied(normalizeMis(query)), 300);
    return () => window.clearTimeout(timer);
  }, [query]);
  const chosenSubjects = new Set(selected.map((o) => o.subject.subject_id));
  const chosen = new Set(selected.map((o) => o.offering_id));
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const ids = regular ? (data?.options ?? []).map((o) => o.offering_id) : selected.map((o) => o.offering_id);
    if (!ids.length) { setError(regular ? 'No prescribed offerings are available for your section.' : 'Choose at least one offering.'); return; }
    if (draft.version === null) return;
    setBusy(true); setFailure(null); setError('');
    try { onSaved(await confirmSubjects({ offering_ids: ids, expected_version: draft.version })); }
    catch (e: unknown) { setFailure(e); } finally { setBusy(false); }
  }
  if (!data) return failure !== null ? <ErrorBlock error={failure} /> : <p role="status" className="dashboard-muted text-sm">Loading your subjects…</p>;
  return (
    <form noValidate onSubmit={(e) => void submit(e)} aria-busy={busy} className="space-y-4">
      {regular ? (<>
        <p className="dashboard-muted text-sm">These are the prescribed curriculum subjects of {data.section?.name ?? 'your section'} for this semester.
          They are retrieved automatically and cannot be added or removed.</p>
        <div className="relative overflow-x-auto">
          <table className="w-full min-w-[580px] text-left text-sm">
            <caption className="sr-only">Prescribed subject offerings</caption>
            <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
              {SUBJECT_HEADERS.map(th)}</tr></thead>
            <tbody>{data.plan.map((p) => (
              <tr key={p.code} className="border-b last:border-0">
                <td className="dashboard-heading px-2 py-3 type-code">{p.option?.mis_code ?? '—'}</td>
                <td className="dashboard-heading px-2 py-3 type-code">{p.code}</td><td className="dashboard-muted px-2 py-3">{p.title}</td>
                <td className="dashboard-muted px-2 py-3 text-right tabular-nums">{p.option?.subject.units ?? '—'}</td>
                <td className="dashboard-muted px-2 py-3">{p.option?.section.name ?? 'Not offered'}</td>
                <td className="dashboard-muted px-2 py-3">{p.option?.instructor ?? 'Not assigned'}</td>
              </tr>))}</tbody>
          </table>
        </div>
        {!data.complete && (
          <div role="alert" className="dashboard-error-block rounded-xl border p-4 text-sm">
            <p className="font-semibold"><span aria-hidden="true" className="mr-2">!</span>Academic configuration error</p>
            <p className="mt-1">Your section's subject offerings are incomplete, so your enrollment verification cannot be completed yet. The School Admin must fix it;
              your progress is saved.</p>
            <ul className="mt-2 list-disc pl-5">{data.problems.map((p, i) => (
              <li key={`${p.reason}-${i}`}>{PROBLEM_TEXT[p.reason] ?? 'A configuration problem was found:'} {p.subject_code}</li>))}</ul>
          </div>)}
      </>) : (<>
        <div role="search" aria-label="Subject offerings">
          <label htmlFor="offering-search" className="dashboard-heading mb-1 block text-sm font-medium">Search offerings</label>
          <input id="offering-search" type="search" value={query} maxLength={50} placeholder="MIS code, subject code, description or section"
            onChange={(e) => setQuery(e.target.value)} className={fieldClass} />
        </div>
        {data.options.length === 0 && <p className="dashboard-muted text-sm">No subject of your course matches.</p>}
        {data.options.length > 0 && (
          <fieldset className="space-y-2">
            <legend className="dashboard-heading text-sm font-semibold">Matching offerings of your course</legend>
            {data.options.map((o) => {
              const duplicate = !chosen.has(o.offering_id) && chosenSubjects.has(o.subject.subject_id);
              return (
                <label key={o.offering_id} className="flex min-h-11 items-start gap-3 rounded-xl border p-3 text-sm">
                  <input type="checkbox" className="mt-1 h-4 w-4" checked={chosen.has(o.offering_id)} disabled={busy || !o.ready_for_confirmation || duplicate}
                    onChange={(e) => { setError(''); setSelected((prev) => (e.target.checked ? [...prev, o] : prev.filter((x) => x.offering_id !== o.offering_id))); }} />
                  <OfferingRow o={o} />
                  {duplicate && <span className="dashboard-muted text-xs">Subject already chosen</span>}
                  {!o.ready_for_confirmation && <span className="dashboard-muted text-xs">Not available yet</span>}
                </label>);
            })}
          </fieldset>)}
        <section aria-labelledby="selected-offerings" className="space-y-2">
          <h4 id="selected-offerings" className="dashboard-heading text-sm font-semibold">Selected offerings ({selected.length})</h4>
          {selected.length === 0 ? <p className="dashboard-muted text-sm">None yet.</p> : (
            <div className="relative overflow-x-auto">
              <table className="w-full min-w-[580px] text-left text-sm">
                <caption className="sr-only">Selected subjects</caption>
                <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
                  {SUBJECT_HEADERS.map(th)}<th scope="col" className="px-2 py-3">Actions</th></tr></thead>
                <tbody>{selected.map((o) => (
                  <tr key={o.offering_id} className="border-b last:border-0">
                    <SubjectCells o={o} />
                    <td className="px-2 py-2"><button type="button" className={compactButton} disabled={busy}
                      onClick={() => setSelected((prev) => prev.filter((x) => x.offering_id !== o.offering_id))}>Remove<span className="sr-only"> {o.subject.code}</span></button></td>
                  </tr>))}</tbody>
              </table>
            </div>)}
        </section>
      </>)}
      {error && <p role="alert" className="dashboard-error text-sm">{error}</p>}
      <p className="dashboard-muted text-xs">{status.correction_instructions}</p>
      {failure !== null && <ErrorBlock error={failure} />}
      <button type="submit" className={primaryButton} disabled={busy || (regular && !data.complete)}>{busy ? 'Saving…' : 'Save and continue'}</button>
    </form>
  );
}

function UnitTotal({ units }: { units: Units }) {
  return <>{units.total} units
    {units.unknown_count > 0 && <span className="dashboard-muted block text-xs">{units.unknown_count} subject{units.unknown_count === 1 ? ' has' : 's have'} no recorded units</span>}</>;
}

function StepReview({ onSubmitted, onStatus }: { onSubmitted: (s: Status) => void; onStatus: (s: Status) => void }) {
  const [review, setReview] = useState<Review | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const submitting = useRef(false);
  useEffect(() => {
    let cancelled = false;
    getReview().then((r) => { if (cancelled) return; if (r === null) void getStatus().then(onStatus); else setReview(r); })
      .catch((e: unknown) => { if (!cancelled) setFailure(e); });
    return () => { cancelled = true; };
  }, [reload, onStatus]);
  if (!review) return failure !== null ? <ErrorBlock error={failure} onRetry={() => { setFailure(null); setReload((n) => n + 1); }} />
    : <p role="status" className="dashboard-muted text-sm">Preparing your review…</p>;
  const draft = review.onboarding;
  async function submit() {
    if (!review || !confirmed || submitting.current) return; // never a duplicate click
    submitting.current = true; setBusy(true); setFailure(null);
    try { onSubmitted(await finalizeOnboarding(review)); }
    catch (e: unknown) {
      setFailure(e); setConfirmed(false);
      if (e instanceof OnboardingApiError && ['fee_changed', 'stale_version', 'subjects_changed', 'semester_changed'].includes(e.detail.reason)) {
        setReview(null); setReload((n) => n + 1);
      }
    } finally { setBusy(false); submitting.current = false; }
  }
  const blockerText = review.blockers.includes('feature_disabled') ? 'Submission is not enabled on the server yet. Your progress is saved.'
    : review.blockers.includes('fee_unavailable') ? 'The semester fee is not approved yet, so your enrollment verification cannot be completed. Your progress is saved.'
      : review.blockers.includes('evidence_mismatch') ? `Your verified CTU enrollment record differs in: ${review.mismatched.join(', ').replace('year_level', 'year level')}. Correct your details or visit the School Admin in person.`
        : review.blockers.includes('eligibility_blocked') ? 'A previous requirement must be resolved first.'
          : review.blockers.length ? `Academic configuration error: ${onboardingErrorText(new OnboardingApiError('', { status: 409, code: 'onboarding_conflict', reason: review.blockers[0], state: '', fields: {}, details: review.problem_details }))}` : '';
  return (
    <div className="space-y-4">
      <dl className="grid gap-4 text-sm sm:grid-cols-3">
        <div><dt className="dashboard-muted text-xs">Student</dt><dd className="dashboard-heading font-semibold">{review.student.full_name ?? 'Name not recorded'}
          <span className="dashboard-muted block text-xs font-normal">CTU-G ID {review.student.ctug_id}</span></dd></div>
        <div><dt className="dashboard-muted text-xs">School year and semester</dt><dd className="dashboard-heading font-semibold">{periodLabel(review.semester)}</dd></div>
        <div><dt className="dashboard-muted text-xs">Classification</dt><dd className="dashboard-heading font-semibold">{draft.student_type} student</dd></div>
        <div><dt className="dashboard-muted text-xs">Course and year level</dt><dd className="dashboard-heading font-semibold"><span className="type-code">{draft.course?.code}</span> · Year {draft.year_level}</dd></div>
        <div><dt className="dashboard-muted text-xs">Section</dt><dd className="dashboard-heading font-semibold">{draft.section?.name ?? 'None (irregular)'}</dd></div>
        <div><dt className="dashboard-muted text-xs">Organizational fee</dt><dd className="dashboard-heading type-money">{review.fee ? peso(review.fee.amount) : 'Not approved yet'}
          <span className="dashboard-muted block text-xs font-normal">Set by the semester fee schedule</span></dd></div>
      </dl>
      <div className="relative overflow-x-auto">
        <table className="w-full min-w-[580px] text-left text-sm">
          <caption className="dashboard-heading mb-2 text-left font-semibold">Enrolled subject offerings ({review.subject_count})</caption>
          <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">{SUBJECT_HEADERS.map(th)}</tr></thead>
          <tbody>{draft.subjects.map((s) => (
            <tr key={s.offering_id} className="border-b last:border-0"><SubjectCells o={s} /></tr>))}</tbody>
        </table>
      </div>
      <p className="dashboard-heading text-sm">Recorded units: <UnitTotal units={review.units} /></p>
      <p className="dashboard-muted text-xs">When you submit, the Workspace validates these details and, in one step, records your semester
        participation, creates your semester clearance with its required signatures and records the organizational fee shown. No payment is
        recorded here. CTU remains the official enrollment authority.</p>
      {blockerText && <Warn text={blockerText} />}
      <label className="flex min-h-11 items-start gap-2 text-sm font-medium">
        <input type="checkbox" className="mt-1 h-4 w-4" checked={confirmed} disabled={busy || !review.can_confirm}
          onChange={(e) => setConfirmed(e.target.checked)} />
        <span>{review.confirmation_text}</span></label>
      {failure !== null && <ErrorBlock error={failure} />}
      <div aria-live="polite">{busy && <p role="status" className="dashboard-muted text-sm">Submitting and completing your enrollment verification…</p>}</div>
      <button type="button" className={primaryButton} disabled={busy || !confirmed || !review.can_confirm} onClick={() => void submit()}>
        {busy ? 'Submitting…' : 'Confirm and submit'}</button>
    </div>
  );
}

function Completed({ status, onProceed }: { status: Status; onProceed: () => void }) {
  const result = status.result;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus(); }, []);
  if (!result) return null;
  return (
    <section aria-labelledby="setup-done" className="dashboard-panel space-y-4 rounded-2xl border p-4 sm:p-6">
      <h3 id="setup-done" ref={heading} tabIndex={-1} className="dashboard-heading text-lg font-semibold">Enrollment verification completed</h3>
      <dl className="grid gap-4 text-sm sm:grid-cols-3">
        <div><dt className="dashboard-muted text-xs">Academic period</dt><dd className="dashboard-heading font-semibold">{status.semester ? periodLabel(status.semester) : '—'}</dd></div>
        <div><dt className="dashboard-muted text-xs">Enrolled subjects</dt><dd className="dashboard-heading font-semibold">{result.subject_count}</dd></div>
        <div><dt className="dashboard-muted text-xs">Semester clearance</dt><dd className="dashboard-heading font-semibold">{result.clearance ? 'Created' : 'Not created'}</dd></div>
        <div><dt className="dashboard-muted text-xs">Organizational fee</dt><dd className="dashboard-heading type-money">{result.fee ? peso(result.fee.amount) : '—'}</dd></div>
        <div><dt className="dashboard-muted text-xs">Payment status</dt><dd className="dashboard-heading font-semibold">{result.fee?.status ?? '—'}</dd></div>
        <div><dt className="dashboard-muted text-xs">Dashboard access</dt><dd className="dashboard-heading font-semibold">{status.dashboard_unlocked ? 'Available' : 'Restricted'}</dd></div>
      </dl>
      <p className="dashboard-muted text-xs">{result.verification_basis === 'verified_evidence'
        ? 'Your details matched your verified CTU enrollment record.'
        : 'Recorded from your own confirmation. CTU remains the official enrollment authority.'}</p>
      <button type="button" className={primaryButton} onClick={onProceed}>Proceed to dashboard</button>
    </section>
  );
}

function Wizard({ status, onStatus, onSubmitted }: { status: Status; onStatus: (s: Status) => void; onSubmitted: (s: Status) => void }) {
  const draft = status.onboarding as Draft;
  const [step, setStep] = useState<number>(draft.next_step);
  const [courses, setCourses] = useState<ContextCourse[] | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    let cancelled = false;
    getContext().then((c) => { if (!cancelled) setCourses(c); }).catch((e: unknown) => { if (!cancelled) setFailure(e); });
    return () => { cancelled = true; };
  }, []);
  function saved(next: Status, message: string) {
    onStatus(next);
    setStep(next.onboarding?.next_step ?? 1);
    setNotice({ kind: 'success', text: message });
    requestAnimationFrame(() => heading.current?.focus());
  }
  return (
    <section aria-labelledby="onboarding-step" className="dashboard-panel space-y-5 rounded-2xl border p-4 sm:p-6">
      <StepList step={step} next={draft.next_step} onSelect={(n) => { setStep(n); setNotice(null); }} />
      <h3 id="onboarding-step" ref={heading} tabIndex={-1} className="dashboard-heading text-lg font-semibold">Step {step}: {STEPS[step - 1]}</h3>
      <NoticeBlock notice={notice} />
      {failure !== null && <ErrorBlock error={failure} />}
      {step === 1 && <StepClassification key={draft.version ?? 0} status={status} draft={draft} onSaved={(s) => saved(s, 'Classification saved.')} />}
      {step === 2 && courses && <StepAcademicInfo key={draft.version ?? 0} status={status} draft={draft} courses={courses} onSaved={(s) => saved(s, 'Academic information saved.')} />}
      {step === 2 && !courses && failure === null && <p role="status" className="dashboard-muted text-sm">Loading courses and sections…</p>}
      {step === 3 && <StepSubjects key={draft.version ?? 0} status={status} draft={draft} onSaved={(s) => saved(s, 'Enrolled subjects saved.')} />}
      {step === 4 && <StepReview onSubmitted={onSubmitted} onStatus={onStatus} />}
    </section>
  );
}

export default function StudentOnboardingPanel() {
  const { navigate } = useDashboardContext();
  const gate = useStudentGate();
  const { apply } = gate;
  const [status, setStatus] = useState<Status | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let cancelled = false;
    getStatus().then((s) => { if (!cancelled) { setStatus(s); setFailure(null); apply(s); } })
      .catch((e: unknown) => { if (!cancelled) setFailure(e); });
    return () => { cancelled = true; };
  }, [reload, apply]);

  /** Every server answer (a step or the finalization) also updates the shared dashboard boundary. */
  const received = useCallback((next: Status) => { setStatus(next); apply(next); }, [apply]);

  if (failure !== null && !status) return <ErrorBlock error={failure} onRetry={() => setReload((n) => n + 1)} />;
  if (!status) return <p role="status" className="dashboard-muted text-sm">Checking your enrollment verification…</p>;
  if (status.state === 'no_active_semester') {
    // Existing restrictions stay; completed records remain readable (read only).
    return (
      <div className="space-y-5">
        <DashboardState title="No active semester" icon="clipboard">There is no active semester right now, so there is nothing to
          verify and no semester records are created. Your profile, your completed enrollment records and your historical clearance and
          fee records stay available.</DashboardState>
        <EnrollmentHistory />
        <OwnHistory />
      </div>);
  }
  const completed = status.state === 'completed';
  return (
    <div className="space-y-5">
      <section aria-labelledby="onboarding-period" className="dashboard-panel space-y-4 rounded-2xl border p-4 sm:p-6">
        <h2 id="onboarding-period" className="dashboard-heading text-lg font-semibold">Enrollment verification for the active semester</h2>
        <PeriodHeader status={status} />
        <p className="dashboard-muted text-xs">{completed
          ? `Your enrollment verification for ${status.semester ? periodLabel(status.semester) : 'the active semester'} is complete.`
          : 'The school year and semester come from the active semester; they cannot be edited here.'}</p>
      </section>
      {/* The completion summary appears once, right after the server confirmed this finalization. */}
      {completed && status.outcome === 'completed' && <Completed status={status} onProceed={() => navigate('overview')} />}
      {completed && <EnrollmentHistory />}
      {['clearance_required', 'gap_verification_required', 'history_unverified', 'evidence_conflict', 'verification_required'].includes(status.state)
        && <Blocked status={status} />}
      {status.state === 'onboarding' && status.onboarding && (
        <Wizard key={status.semester?.semester_id ?? 0} status={status} onStatus={received} onSubmitted={received} />)}
      {!completed && <OwnHistory />}
    </div>
  );
}
