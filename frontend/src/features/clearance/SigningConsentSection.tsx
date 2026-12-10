/** WF-06 CL-04 automatic signing consent, inside My signature.
 *
 * Consent is explicit, purpose-specific and given only by the signature's owner: the Student's own clearance line
 * (Student's signature) or the Organization Treasurer line of a settled clearance. Saving or drawing a signature is
 * never consent, and this consent never covers the FIN-03 receipt signature. Giving consent shows the exact statement
 * and needs a confirmation tick; revoking stops FUTURE automatic use only (signatures already applied stay with the
 * consent that authorized them). Each change is one POST, never retried; Django checks the role context and codes. */
import { useEffect, useId, useState } from 'react';
import { ConfirmDialog, FailureText, StatusBadge } from '../academic/config/configUi';
import { destructiveButton, formatDateTime, primaryButton, secondaryButton } from '../academic/academicStyles';
import { clearanceErrorText, getMyConsents, grantConsent, revokeConsent } from './clearanceApi';
import type { ConsentPurposeView } from './clearanceApi';

type Change = { kind: 'grant' | 'revoke'; purpose: ConsentPurposeView } | null;

function GrantBody({ purpose, agreed, onAgree }: { purpose: ConsentPurposeView; agreed: boolean; onAgree: (value: boolean) => void }) {
  const id = useId();
  return <div className="space-y-3 text-sm">
    <blockquote className="dashboard-heading rounded-xl border p-3">{purpose.statement}</blockquote>
    <p className="dashboard-muted text-xs">Statement version <span className="type-code">{purpose.statement_version}</span>. You can revoke this
      consent at any time; signatures already applied stay recorded with this consent.</p>
    <label htmlFor={id} className="flex items-start gap-2">
      <input id={id} type="checkbox" className="mt-1" checked={agreed} onChange={(event) => onAgree(event.target.checked)} />
      <span>I have read this statement and give my consent for this purpose only.</span>
    </label>
    <p className="dashboard-muted text-xs">Your consent is recorded with your account, the role you act in and your current signature version.</p>
  </div>;
}

export default function SigningConsentSection({ signatureId }: { signatureId: number | null }) {
  const headingId = useId();
  const [retry, setRetry] = useState(0);
  const [state, setState] = useState<{ key: string; purposes?: ConsentPurposeView[]; failure?: string } | null>(null);
  const [change, setChange] = useState<Change>(null);
  const [agreed, setAgreed] = useState(false);
  const [done, setDone] = useState('');
  const key = `${signatureId ?? 'none'}:${retry}`;
  useEffect(() => {
    let cancelled = false;
    getMyConsents().then((purposes) => { if (!cancelled) setState({ key, purposes }); })
      .catch((error: unknown) => { if (!cancelled) setState({ key, failure: clearanceErrorText(error) }); });
    return () => { cancelled = true; };
  }, [key]);
  const current = state?.key === key ? state : null;
  const shown = (current?.purposes ?? state?.purposes ?? []).filter((purpose) => purpose.available);

  return <section className="dashboard-panel rounded-2xl border p-5 sm:p-6" aria-labelledby={headingId}>
    <h2 id={headingId} className="dashboard-heading text-lg font-semibold">Automatic signing</h2>
    <p className="dashboard-muted mt-1 text-sm">Allow your current signature to be applied automatically for a specific clearance line.
      Saving a signature is not consent, and receipts are never signed automatically.</p>
    {done && <p role="status" className="dashboard-success mt-3 rounded-xl border p-3 text-sm"><span aria-hidden="true" className="mr-2 font-bold">✓</span>{done}</p>}
    {!state && <p role="status" className="dashboard-muted mt-3 text-sm">Loading your signing consents…</p>}
    {current?.failure && <div className="mt-3 space-y-2"><FailureText text={current.failure} />
      <button type="button" className={secondaryButton} onClick={() => setRetry((v) => v + 1)}>Try again</button></div>}
    {state?.purposes && shown.length === 0 && <p className="dashboard-muted mt-3 text-sm">Automatic signing is not available for your roles.</p>}
    <div className="mt-4 grid gap-3 lg:grid-cols-2">
      {shown.map((purpose) => <article key={purpose.purpose} className="space-y-2 rounded-xl border p-4" aria-label={purpose.label}>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h3 className="dashboard-heading text-sm font-semibold">{purpose.label}<span className="dashboard-muted block text-xs font-normal">As {purpose.role}</span></h3>
          {purpose.active ? <StatusBadge status="Active" /> : <StatusBadge status="Inactive" />}
        </div>
        <p className="dashboard-muted text-xs">{purpose.active?.granted_at
          ? <>Consent given <time dateTime={purpose.active.granted_at}>{formatDateTime(purpose.active.granted_at)}</time>.</>
          : 'No active consent. Nothing is signed automatically for this line.'}</p>
        {!purpose.signature_ready && !purpose.active && <p className="dashboard-muted text-xs">Save your signature above before giving consent.</p>}
        <div className="flex flex-wrap gap-2">
          {purpose.active
            ? <button type="button" className={destructiveButton} onClick={() => { setDone(''); setChange({ kind: 'revoke', purpose }); }}>Revoke consent</button>
            : <button type="button" className={primaryButton} disabled={!purpose.signature_ready}
              onClick={() => { setDone(''); setAgreed(false); setChange({ kind: 'grant', purpose }); }}>Give consent</button>}
        </div>
        {purpose.history.some((item) => !item.active) && <details className="text-xs">
          <summary className="dashboard-muted cursor-pointer">Earlier consents</summary>
          <ul className="dashboard-muted mt-1 space-y-1">{purpose.history.filter((item) => !item.active).map((item) => <li key={item.consent_id}>
            Given {item.granted_at ? formatDateTime(item.granted_at) : '—'} · revoked {item.revoked_at ? formatDateTime(item.revoked_at) : '—'}</li>)}</ul>
        </details>}
      </article>)}
    </div>
    {change && <ConfirmDialog
      title={change.kind === 'grant' ? 'Give consent to automatic signing?' : 'Revoke this consent?'}
      destructive={change.kind === 'revoke'}
      confirmDisabled={change.kind === 'grant' && !agreed}
      body={change.kind === 'grant' ? <GrantBody purpose={change.purpose} agreed={agreed} onAgree={setAgreed} />
        : <div className="space-y-2 text-sm"><p>Your signature is no longer applied automatically for “{change.purpose.label}”.
          Signatures already applied stay recorded.</p><p className="dashboard-muted text-xs">The change is recorded with your account.</p></div>}
      confirmLabel={change.kind === 'grant' ? 'Give consent' : 'Revoke consent'}
      busyLabel={change.kind === 'grant' ? 'Saving…' : 'Revoking…'}
      errorText={clearanceErrorText}
      onClose={() => setChange(null)}
      confirm={async () => {
        if (change.kind === 'grant') await grantConsent(change.purpose.purpose, change.purpose.statement_version);
        else if (change.purpose.active) await revokeConsent(change.purpose.purpose, change.purpose.active.consent_id);
      }}
      onDone={() => {
        setDone(change.kind === 'grant' ? 'Consent given. From now on your current signature is applied automatically for this line when it is due.' : 'Consent revoked.');
        setChange(null);
        setRetry((v) => v + 1);
      }} />}
  </section>;
}
