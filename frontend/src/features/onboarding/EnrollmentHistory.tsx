/** MT-01 Enrollment Verification: the Student's own finalized enrollment records by School Year (read only).
 *
 * Mounted only after the server reports the Active semester's Enrollment Verification as completed, or while
 * no semester is Active; the server enforces the same boundary (onboarding_required) on its own. The School
 * Year buttons come from the finalized records only (never hard-coded or padded); the current School Year
 * is selected by default when it has records. Every value is the semester's own historical record: a
 * semester without one is shown as Not enrolled, never filled in from the current configuration.
 */
import { useEffect, useId, useState } from 'react';
import MiniFeatureTabs from '../../components/dashboard/MiniFeatureTabs';
import { useDashboardContext } from '../../hooks/useDashboardContext';
import { badgeClass, secondaryButton } from '../academic/academicStyles.ts';
import { getMyEnrollments, onboardingErrorText } from './onboardingApi.ts';
import type { EnrollmentHistory as History, EnrollmentRecord } from './onboardingApi.ts';

const HEADERS = ['MIS Code', 'Subject Code', 'Title / Description', 'Units', 'Class Section', 'Instructor'] as const;
const unitCount = (r: EnrollmentRecord) => `${r.units.total} units${r.units.unknown_count
  ? ` · ${r.units.unknown_count} subject${r.units.unknown_count === 1 ? '' : 's'} without recorded units` : ''}`;

function SemesterRecord({ label, schoolYear, record }: { label: string; schoolYear: string; record: EnrollmentRecord | null }) {
  const ids = useId();
  if (!record) {
    return (
      <section aria-labelledby={ids} className="rounded-xl border border-dashed p-4">
        <h3 id={ids} className="dashboard-heading font-semibold">{label}</h3>
        <p className="dashboard-muted mt-1 text-sm">Not enrolled. No enrollment verification was completed for this semester.</p>
      </section>);
  }
  const fields: [string, string][] = [
    ['School Year', schoolYear], ['Semester', record.semester.label], ['Course', record.course.code],
    ['Year Level', String(record.year_level)], ['Class Section', record.section?.name ?? 'No class section (Irregular)'],
    ['Student Classification', record.student_type],
  ];
  return (
    <section aria-labelledby={ids} className="space-y-4 rounded-xl border p-4">
      <h3 id={ids} className="dashboard-heading font-semibold">{label}</h3>
      <dl className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
        {fields.map(([term, value]) => (
          <div key={term}><dt className="dashboard-muted text-xs">{term}</dt><dd className="dashboard-heading font-semibold">{value}</dd></div>))}
        <div><dt className="dashboard-muted text-xs">Enrollment Status</dt>
          <dd className="dashboard-heading font-semibold"><span className={`${badgeClass} dashboard-accent`}><span aria-hidden="true">✓</span>{record.status}</span>
            <span className="dashboard-muted block text-xs font-normal">{record.verification_basis === 'verified_evidence'
              ? 'Matched a verified CTU record' : 'Confirmed by you'}</span></dd></div>
      </dl>
      <div className="relative overflow-x-auto">
        <table className="dashboard-record-table w-full min-w-[580px] text-left text-sm">
          <caption className="sr-only">Enrolled subjects, {label}, S.Y. {schoolYear}</caption>
          <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
            {HEADERS.map((h) => <th key={h} scope="col" className={`px-2 py-3${h === 'Units' ? ' text-right' : ''}`}>{h}</th>)}</tr></thead>
          <tbody>{record.subjects.map((s) => (
            <tr key={s.subject_id} className="border-b last:border-0">
              <td className="dashboard-heading px-2 py-3 type-code">{s.mis_code ?? '—'}</td>
              <td className="dashboard-heading px-2 py-3 type-code">{s.code}</td>
              <td className="dashboard-muted px-2 py-3">{s.title}</td>
              <td className="dashboard-muted px-2 py-3 text-right tabular-nums">{s.units ?? '—'}</td>
              <td className="dashboard-muted px-2 py-3">{s.section}</td>
              <td className="dashboard-muted px-2 py-3">{s.instructor ?? 'Not recorded'}</td>
            </tr>))}</tbody>
        </table>
      </div>
      <p className="dashboard-heading text-sm">Enrolled subjects: <span className="tabular-nums">{record.subject_count}</span>
        {' · '}Total units: <span className="tabular-nums">{unitCount(record)}</span></p>
    </section>);
}

export default function EnrollmentHistory() {
  const ids = useId();
  const { search, openSubpage } = useDashboardContext();
  const [history, setHistory] = useState<History | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  const [reload, setReload] = useState(0);
  const chosen = new URLSearchParams(search).get('schoolYear');
  useEffect(() => {
    let cancelled = false;
    getMyEnrollments().then((h) => { if (!cancelled) { setHistory(h); setFailure(null); } })
      .catch((e: unknown) => { if (!cancelled) setFailure(e); });
    return () => { cancelled = true; };
  }, [reload]);

  const years = history?.school_years ?? [];
  const fallback = years.find((y) => y.school_year_id === history?.current_school_year_id) ?? years.at(-1);
  const selected = years.find((y) => String(y.school_year_id) === chosen) ?? fallback;
  const base = `${ids.replace(/:/g, '')}-sy`;
  return (
    <section aria-labelledby={`${base}-title`} className="dashboard-panel space-y-4 rounded-2xl border p-4 sm:p-6">
      <div>
        <h2 id={`${base}-title`} className="dashboard-heading text-lg font-semibold">Enrollment records</h2>
        <p className="dashboard-muted mt-1 text-sm">Your completed enrollment verification records by School Year. They are read only and
          keep the details recorded for each semester.</p>
      </div>
      {failure !== null && (
        <div role="alert" className="dashboard-error-block rounded-xl border p-4 text-sm">
          <p><span aria-hidden="true" className="mr-2 font-bold">!</span>{onboardingErrorText(failure)}</p>
          <button type="button" className={`${secondaryButton} mt-3`} onClick={() => { setFailure(null); setReload((n) => n + 1); }}>Try again</button>
        </div>)}
      {history === null && failure === null && <p role="status" className="dashboard-muted text-sm">Loading your enrollment records…</p>}
      {history !== null && years.length === 0 && <p className="dashboard-muted text-sm">No completed enrollment records yet.</p>}
      {selected && (<>
        <MiniFeatureTabs label="School years" size="sm" idBase={base} selected={String(selected.school_year_id)}
          onSelect={(id) => { if (id !== String(selected.school_year_id)) openSubpage({ schoolYear: id }, { scroll: false }); }}
          tabs={years.map((y) => ({ id: String(y.school_year_id), label: `S.Y. ${y.label}` }))} />
        <div role="tabpanel" id={`${base}-panel`} aria-labelledby={`${base}-tab-${selected.school_year_id}`} tabIndex={0}
          className="space-y-4 rounded-xl focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]">
          {selected.semesters.map((s) => (
            <SemesterRecord key={`${selected.school_year_id}-${s.term}`} label={s.label} schoolYear={selected.label} record={s.enrollment} />))}
        </div>
      </>)}
    </section>
  );
}
