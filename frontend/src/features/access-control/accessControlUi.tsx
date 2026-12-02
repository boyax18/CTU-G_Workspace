/** Shared MT-03 pieces: the fixed audit reason selector and a confirmation dialog that requires a reason.
 * Dashboard surface classes come from the Academic Configuration record views (docs/design COMPONENTS §8a). */
import { useId, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import Modal from '../../components/common/Modal.tsx';
import { FailureText, Field } from '../academic/config/configUi.tsx';
import { destructiveButton, fieldClass, primaryButton, secondaryButton } from '../academic/academicStyles.ts';
import { AUDIT_REASONS } from './accessControlManagementConfig.ts';
import type { AuditReason } from './accessControlManagementConfig.ts';
import { accessErrorText } from './accessControlErrors.ts';

/** One confirmed write with a required fixed reason. Refusals stay inside the dialog; the request is sent once. */
export function ReasonDialog({ title, children, confirmLabel, busyLabel, destructive = false, defaultReason = '', area, onClose, confirm, onDone }: {
  title: string; children: ReactNode; confirmLabel: string; busyLabel: string; destructive?: boolean;
  defaultReason?: AuditReason | ''; area?: string; onClose: () => void;
  confirm: (reason: AuditReason) => Promise<void>; onDone: () => void;
}) {
  const ids = useId();
  const inFlight = useRef(false);
  const [reason, setReason] = useState<AuditReason | ''>(defaultReason);
  const [error, setError] = useState('');
  const [failure, setFailure] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    if (!reason) { setError('Choose a reason.'); document.getElementById(`${ids}-reason`)?.focus(); return; }
    inFlight.current = true; setBusy(true); setFailure(''); setError('');
    try { await confirm(reason); onDone(); } catch (err: unknown) { setFailure(accessErrorText(err, area)); } finally {
      inFlight.current = false; setBusy(false);
    }
  }
  return (
    <Modal open title={title} busy={busy} onClose={onClose} actions={<>
      <button type="button" className={secondaryButton} disabled={busy} onClick={onClose}>Cancel</button>
      <button type="submit" form={`${ids}-form`} className={destructive ? destructiveButton : primaryButton} disabled={busy}>
        {busy ? busyLabel : confirmLabel}</button>
    </>}>
      <form id={`${ids}-form`} noValidate onSubmit={(e) => void submit(e)} className="space-y-3">
        {children}
        <ReasonSelect id={`${ids}-reason`} value={reason} disabled={busy} error={error}
          onChange={(value) => { setReason(value); setError(''); }} />
        <p className="dashboard-muted text-xs">The server rechecks your authority and records the change and reason in the access audit log.</p>
        <FailureText text={failure} />
      </form>
    </Modal>
  );
}

export function ReasonSelect({ id, value, onChange, disabled = false, error }: {
  id: string; value: AuditReason | ''; onChange: (value: AuditReason | '') => void; disabled?: boolean; error?: string;
}) {
  return (
    <Field id={id} label="Reason (recorded in the access audit log)" error={error}>
      <select id={id} value={value} disabled={disabled} aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(e) => onChange(e.target.value as AuditReason | '')} className={fieldClass}>
        <option value="">Choose a reason…</option>
        {AUDIT_REASONS.map((reason) => <option key={reason.code} value={reason.code}>{reason.label}</option>)}
      </select>
    </Field>
  );
}
