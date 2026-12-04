/** Overview notice from the shared Student boundary (no separate request).
 *
 * A Student-only session never sees the overview before completion: the boundary routes it to
 * Enrollment verification. A multi-role session without role context keeps its other modules and sees
 * this notice instead. After a successful finalization it confirms the completion once.
 */
import { useEffect, useRef } from 'react';
import { secondaryButton } from '../academic/academicStyles.ts';
import { useStudentGate } from './studentGateRules.ts';
import type { DashboardRoute } from './onboardingApi.ts';

const TEXT: Partial<Record<DashboardRoute, { title: string; body: string; action: string }>> = {
  onboarding: { title: 'Complete your enrollment verification', action: 'Open enrollment verification',
    body: 'Confirm your classification, course, year level, section and enrolled subjects for the active semester. Your semester records open when it is completed.' },
  clearance_required: { title: 'Clearance required', action: 'View clearance requirement',
    body: 'Your previous semester clearance must be cleared before you can verify your enrollment for the active semester.' },
  verification_required: { title: 'Official verification needed', action: 'View what is needed',
    body: 'The School Admin must verify your official CTU records in person before your enrollment verification opens.' },
};

export default function OnboardingNotice({ onOpen, onOpenSemester }: { onOpen: () => void; onOpenSemester?: () => void }) {
  const gate = useStudentGate();
  const { clearCompleted, justCompleted } = gate;
  // Clear the one-time confirmation when the notice really leaves. React StrictMode simulates an
  // unmount right after mounting, so the clear is deferred and cancelled if the notice mounts again.
  const pendingClear = useRef<number | null>(null);
  useEffect(() => {
    if (pendingClear.current !== null) { window.clearTimeout(pendingClear.current); pendingClear.current = null; }
    return () => { if (justCompleted) pendingClear.current = window.setTimeout(clearCompleted, 0); };
  }, [justCompleted, clearCompleted]);
  if (gate.status !== 'ready') return null;
  if (gate.route === 'dashboard' && justCompleted) {
    return (
      <div role="status" tabIndex={-1} className="dashboard-success rounded-xl border p-4 text-sm">
        <p><span aria-hidden="true" className="mr-2 font-bold">✓</span>Your enrollment verification is complete. Your enrolled subjects, instructors,
          clearance requirements and organizational fee are in My semester.</p>
        {onOpenSemester && <button type="button" className={`${secondaryButton} mt-3`} onClick={onOpenSemester}>Open my semester</button>}
      </div>);
  }
  const copy = gate.route ? TEXT[gate.route] : undefined;
  if (!copy) return null;
  const body = copy.body;
  return (
    <section aria-labelledby="onboarding-notice" className="dashboard-panel rounded-2xl border p-4 sm:p-6">
      <h2 id="onboarding-notice" className="dashboard-heading text-lg font-semibold">{copy.title}</h2>
      <p className="dashboard-muted mt-1 text-sm leading-relaxed">{body}</p>
      <button type="button" className={`${secondaryButton} mt-4`} onClick={onOpen}>{copy.action}</button>
    </section>
  );
}
