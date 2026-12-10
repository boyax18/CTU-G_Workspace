/** Read-only record summaries shared by Enrollment verification, My semester and the history list. */
import { useId } from 'react';
import { badgeClass } from '../academic/academicStyles.ts';
import { peso } from './onboardingApi.ts';
import type { Clearance, Result } from './onboardingApi.ts';

const REQUIREMENT_TEXT = { subject_instructor: 'Subject instructor', treasurer_fee: 'SSG Treasurer · organizational fee',
  school_admin_final: 'School Admin · final approval', computer_lab: 'Computer Lab In-charge',
  organization_adviser: 'Organization Adviser', class_adviser: 'Class Adviser',
  department_chairperson: 'Department Chairperson · final approval', student_signature: 'Student signature' } as const;

export function ClearanceList({ clearance, title, level = 4 }: { clearance: Clearance | null; title: string; level?: 3 | 4 }) {
  const ids = useId();
  const Heading = level === 3 ? 'h3' : 'h4';
  if (!clearance) return <p className="dashboard-muted text-sm">No clearance record exists for this semester.</p>;
  return (
    <section aria-labelledby={ids} className="space-y-2">
      <Heading id={ids} className="dashboard-heading font-semibold">{title}{' '}
        <span className={`${badgeClass} ${clearance.status === 'Cleared' ? 'dashboard-accent' : 'dashboard-heading'}`}>
          <span aria-hidden="true">{clearance.status === 'Cleared' ? '●' : '○'}</span>{clearance.status}</span></Heading>
      {(clearance.pending_count > 0 || !clearance.reconciliation_required) &&
        <p className="dashboard-muted text-sm">{clearance.pending_count === 0 ? 'Every requirement is signed.'
          : `${clearance.pending_count} requirement${clearance.pending_count === 1 ? '' : 's'} still pending.`}</p>}
      {clearance.reconciliation_required && <p className="dashboard-warning text-sm" role="status">This legacy clearance needs review before it can continue.</p>}
      {clearance.correction_required && <p className="dashboard-warning text-sm" role="status">This clearance was completed, but a
        payment for its organizational fee was later reversed, so it is no longer valid. It is completed again once the fee is
        settled and the Department Chairperson approves it again.</p>}
      <ul className="space-y-2">
        {clearance.requirements.map((r, index) => (
          <li key={`${r.kind}-${r.subject?.code ?? index}`} className="flex flex-wrap items-baseline justify-between gap-2 rounded-xl border p-3 text-sm">
            <span className="dashboard-heading min-w-0">
              {r.subject ? `${r.subject.code} · ${r.subject.title}` : REQUIREMENT_TEXT[r.kind]}
              {r.signatory && <span className="dashboard-muted block text-xs">{r.subject ? 'Instructor' : 'Signatory'}: {r.signatory}</span>}
              {r.unresolved && <span className="dashboard-muted block text-xs">{r.kind === 'treasurer_fee'
                ? 'Awaiting Treasurer assignment after settlement' : 'Awaiting signatory assignment'}</span>}
            </span>
            <span className={`${badgeClass} ${r.status === 'Signed' ? 'dashboard-accent' : 'dashboard-muted border-dashed'}`}>
              <span aria-hidden="true">{r.status === 'Signed' ? '✓' : '○'}</span>{r.status}</span>
          </li>))}
      </ul>
    </section>
  );
}

const units = (s: Result['subjects'][number]) => s.units ?? '—'; // AC-V06: one decimal place, never zero for none

export function ResultSummary({ result, level = 4 }: { result: Result; level?: 3 | 4 }) {
  return (
    <div className="space-y-5">
      <dl className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
        <div><dt className="dashboard-muted text-xs">Classification</dt><dd className="dashboard-heading font-semibold">{result.student_type} student</dd></div>
        <div><dt className="dashboard-muted text-xs">Course and year level</dt>
          <dd className="dashboard-heading font-semibold"><span className="type-code">{result.course.code}</span> · Year {result.year_level}{result.section ? ` · ${result.section.name}` : ''}</dd></div>
        <div><dt className="dashboard-muted text-xs">Enrolled subjects</dt><dd className="dashboard-heading font-semibold">{result.subject_count}
          <span className="dashboard-muted block text-xs font-normal">{result.units.total} recorded units{result.units.unknown_count
            ? ` · ${result.units.unknown_count} without recorded units` : ''}</span></dd></div>
        <div><dt className="dashboard-muted text-xs">Organizational fee</dt>
          <dd className="dashboard-heading font-semibold tabular-nums">{result.fee ? <><span className="type-money">{peso(result.fee.amount)}</span> · {result.fee.status}</> : 'Not assessed'}</dd></div>
        <div><dt className="dashboard-muted text-xs">Clearance</dt><dd className="dashboard-heading font-semibold">{result.clearance?.status ?? 'None'}</dd></div>
        <div><dt className="dashboard-muted text-xs">Record basis</dt><dd className="dashboard-heading font-semibold">{result.verification_basis === 'verified_evidence'
          ? 'Matched a verified CTU record' : 'Confirmed by you'}</dd></div>
      </dl>
      <div className="relative overflow-x-auto">
        <table className="w-full min-w-[580px] text-left text-sm">
          <caption className="sr-only">Enrolled subject offerings</caption>
          <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
            <th scope="col" className="px-2 py-3">MIS code</th><th scope="col" className="px-2 py-3">Subject</th>
            <th scope="col" className="px-2 py-3">Units</th><th scope="col" className="px-2 py-3">Section</th>
            <th scope="col" className="px-2 py-3">Instructor</th></tr></thead>
          <tbody>{result.subjects.map((s) => (
            <tr key={s.subject_id} className="border-b last:border-0">
              <td className="dashboard-heading px-2 py-3 type-code">{s.mis_code ?? '—'}</td>
              <td className="dashboard-heading px-2 py-3"><span className="type-code">{s.code}</span> · {s.title}</td>
              <td className="dashboard-muted px-2 py-3">{units(s)}</td>
              <td className="dashboard-muted px-2 py-3">{s.section}</td>
              <td className="dashboard-muted px-2 py-3">{s.instructor ?? 'Not recorded'}</td></tr>))}</tbody>
        </table>
      </div>
      <ClearanceList clearance={result.clearance} title="Clearance requirements" level={level} />
      <p className="dashboard-muted text-xs">Clearance requires all applicable signatures and final approval. The SSG Treasurer records
        payments separately. CTU remains the official enrollment authority.</p>
    </div>
  );
}
