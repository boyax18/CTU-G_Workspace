/** AC-R06 academic readiness of one semester, per class section (read-only). Since AC-V03/AC-V05 a
 * section's classes come from Instructor Subject Assignments, so "not yet assigned" is the gap the School
 * Admin fixes there. The server recomputes everything; this view never decides. */
import { useEffect, useId, useState } from 'react';
import { getReadiness } from '../academicConfigurationApi.ts';
import type { AcademicReadiness } from '../academicConfigurationApi.ts';
import { LoadFailure, Pager, StatusBadge } from './configUi.tsx';

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

const READINESS_TEXT: Record<string, string> = {
  no_curriculum: 'No published curriculum applies to this course and year level.',
  ambiguous_curriculum: 'More than one published curriculum applies. Retire the older version in Curriculum.',
  no_offerings: 'No subjects are assigned to instructors for this semester yet.',
  version_mixing: 'Assigned subjects come from more than one curriculum version.',
  curriculum_term_empty: 'The curriculum has no subjects for this semester.',
  missing_offerings: 'Subjects not yet assigned to an instructor',
  subject_unavailable: 'Inactive or retired subjects',
  mis_code_missing: 'Class has no MIS code',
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
      <p className="dashboard-muted mt-1 text-xs">Each class section's prescribed subjects compared with its subject assignments: valid
        classes have every relationship and their own official MIS code; assigned classes also have an eligible instructor.</p>
      {!current && <p role="status" className="dashboard-muted mt-3 text-sm">Loading academic readiness…</p>}
      {current && 'error' in current && <LoadFailure error={current.error} onRetry={() => setRetry((v) => v + 1)} />}
      {data && (<>
        <p className="dashboard-heading mt-3 text-sm" aria-live="polite">{activation} {fee}</p>
        <p className="dashboard-muted mt-1 text-xs"><strong className="dashboard-heading">{data.counts.ready}</strong> ready ·
          {' '}<strong className="dashboard-heading">{data.counts.incomplete}</strong> incomplete ·
          {' '}<strong className="dashboard-heading">{data.counts.not_configured}</strong> not configured, of {plural(data.counts.total, 'active class section')} assessed.</p>
        {data.warnings.includes('incomplete_sections') && (
          <p role="status" className="dashboard-warning mt-3 rounded-xl border p-3 text-sm"><span aria-hidden="true" className="mr-2 font-bold">!</span>
            Activation does not wait for every section, but students of incomplete sections cannot complete their enrollment verification until the
            listed gaps are fixed.</p>)}
        {!data.participation_recorded && data.counts.total > 0 && (
          <p className="dashboard-muted mt-2 text-xs">The Workspace does not record which sections run this semester. The assessment covers active
            section definitions. Class sections without assigned subjects are shown as Not configured.</p>)}
        {data.sections.length === 0 ? <p className="dashboard-muted mt-3 text-sm">No active class sections yet.</p> : (
          <div className="relative mt-3 overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-sm">
              <caption className="sr-only">Academic readiness by class section</caption>
              <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
                <th scope="col" className="px-2 py-3">Class section</th><th scope="col" className="px-2 py-3 text-right">Required subjects</th>
                <th scope="col" className="px-2 py-3 text-right">Valid subjects</th><th scope="col" className="px-2 py-3 text-right">Assigned subjects</th>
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
