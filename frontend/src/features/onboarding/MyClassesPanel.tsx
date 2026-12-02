/** "My classes" (Instructor, read only): the session's own current offerings and the students enrolled
 * in them, with the subject clearance requirement status. The server returns only offerings the
 * instructor CURRENTLY teaches; any other offering is unavailable. Nothing here signs or approves. */
import { useEffect, useState } from 'react';
import { compactButton, secondaryButton } from '../academic/academicStyles.ts';
import { getMyOfferings, getOfferingStudents, onboardingErrorText } from './onboardingApi.ts';
import type { ClassStudent, TeachingOffering } from './onboardingApi.ts';

function Roster({ offering, onBack }: { offering: TeachingOffering; onBack: () => void }) {
  const [students, setStudents] = useState<ClassStudent[] | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  useEffect(() => {
    let cancelled = false;
    getOfferingStudents(offering.offering_id).then((r) => { if (!cancelled) setStudents(r.students); })
      .catch((e: unknown) => { if (!cancelled) setFailure(e); });
    return () => { cancelled = true; };
  }, [offering.offering_id]);
  return (
    <section aria-labelledby="roster-title" className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="roster-title" className="dashboard-heading text-lg font-semibold">{offering.subject.code} · {offering.section}</h2>
        <button type="button" className={secondaryButton} onClick={onBack}>Back to my classes</button>
      </div>
      <p className="dashboard-muted text-sm">MIS {offering.mis_code ?? '—'} · {offering.subject.title}</p>
      {students === null && failure === null && <p role="status" className="dashboard-muted text-sm">Loading students…</p>}
      {failure !== null && <p role="alert" className="dashboard-error-block rounded-xl border p-3 text-sm">{onboardingErrorText(failure)}</p>}
      {students && students.length === 0 && <p className="dashboard-muted rounded-xl border border-dashed p-4 text-center text-sm">No student has completed their enrollment verification with this offering yet.</p>}
      {students && students.length > 0 && (
        <div className="relative overflow-x-auto">
          <table className="w-full min-w-[580px] text-left text-sm">
            <caption className="sr-only">Enrolled students</caption>
            <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
              {['CTU-G ID', 'Name', 'Classification', 'Subject clearance'].map((h) => <th key={h} scope="col" className="px-2 py-3">{h}</th>)}</tr></thead>
            <tbody>{students.map((s) => (
              <tr key={s.ctug_id} className="border-b last:border-0">
                <td className="dashboard-heading px-2 py-3 font-semibold">{s.ctug_id}</td>
                <td className="dashboard-muted px-2 py-3">{s.full_name ?? 'Name not recorded'}</td>
                <td className="dashboard-muted px-2 py-3">{s.student_type} · Year {s.year_level}</td>
                <td className="dashboard-muted px-2 py-3">{s.requirement ? `${s.requirement.status}${s.requirement.signatory_is_you ? '' : ' (signatory: previous instructor)'}` : '—'}</td>
              </tr>))}</tbody>
          </table>
        </div>)}
    </section>
  );
}

export default function MyClassesPanel() {
  const [offerings, setOfferings] = useState<TeachingOffering[] | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  const [open, setOpen] = useState<TeachingOffering | null>(null);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let cancelled = false;
    getMyOfferings().then((r) => { if (!cancelled) { setOfferings(r); setFailure(null); } })
      .catch((e: unknown) => { if (!cancelled) setFailure(e); });
    return () => { cancelled = true; };
  }, [reload]);
  if (open) return <Roster offering={open} onBack={() => setOpen(null)} />;
  return (
    <section aria-labelledby="classes-title" className="dashboard-panel space-y-3 rounded-2xl border p-4 sm:p-6">
      <h2 id="classes-title" className="dashboard-heading text-lg font-semibold">My classes</h2>
      <p className="dashboard-muted text-sm">Subjects and class sections of the active semester currently assigned to you.</p>
      {offerings === null && failure === null && <p role="status" className="dashboard-muted text-sm">Loading your classes…</p>}
      {failure !== null && (
        <div role="alert" className="dashboard-error-block rounded-xl border p-3 text-sm"><p>{onboardingErrorText(failure)}</p>
          <button type="button" className={`${secondaryButton} mt-3`} onClick={() => setReload((n) => n + 1)}>Try again</button></div>)}
      {offerings && offerings.length === 0 && <p className="dashboard-muted rounded-xl border border-dashed p-4 text-center text-sm">No subjects are assigned to you this semester.</p>}
      {offerings && offerings.length > 0 && (
        <div className="relative overflow-x-auto">
          <table className="w-full min-w-[580px] text-left text-sm">
            <caption className="sr-only">My current offerings</caption>
            <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
              {['MIS code', 'Subject', 'Section', 'Students'].map((h) => <th key={h} scope="col" className="px-2 py-3">{h}</th>)}
              <th scope="col" className="px-2 py-3 text-right">Actions</th></tr></thead>
            <tbody>{offerings.map((o) => (
              <tr key={o.offering_id} className="border-b last:border-0">
                <td className="dashboard-heading px-2 py-3 font-semibold tabular-nums">{o.mis_code ?? '—'}</td>
                <td className="dashboard-muted px-2 py-3"><span className="dashboard-heading">{o.subject.code}</span> · {o.subject.title}</td>
                <td className="dashboard-muted px-2 py-3">{o.section}</td>
                <td className="dashboard-muted px-2 py-3 tabular-nums">{o.student_count}</td>
                <td className="px-2 py-3 text-right"><button type="button" className={compactButton} onClick={() => setOpen(o)}>
                  View students<span className="sr-only"> of {o.subject.code} {o.section}</span></button></td>
              </tr>))}</tbody>
          </table>
        </div>)}
    </section>
  );
}
