/** MT-04 My signature: draw or upload, preview, save or replace, deactivate, and the version history.
 *
 * Permission-based (clearance.signatures.self.manage), never role-based: the signature belongs to the ACCOUNT, so
 * an account with several roles keeps one current signature. Saving never signs anything; signing a clearance
 * requirement is a separate, explicit action that also needs signing authority and assignment as the signatory.
 * Earlier versions stay stored for the approvals that used them. Django re-checks every request.
 */
import { useCallback, useEffect, useId, useRef, useState } from 'react';
import type { PointerEvent as ReactPointerEvent } from 'react';
import Modal from '../../components/common/Modal.tsx';
import MiniFeatureTabs from '../../components/dashboard/MiniFeatureTabs.tsx';
import { ApiError } from '../../api/client.ts';
import { DataTable, FailureText, NoticeBlock, StatusBadge } from '../academic/config/configUi.tsx';
import type { Notice } from '../academic/config/configUi.tsx';
import { compactButton, destructiveButton, formatDateTime, primaryButton, secondaryButton } from '../academic/academicStyles.ts';
import { useDashboardContext } from '../../hooks/useDashboardContext';
import { deactivateSignature, getMySignature, saveSignature, signatureImageUrl } from './signatureApi.ts';
import type { SignatureOverview, SignatureSource, SignatureVersion } from './signatureApi.ts';
import { SIGNATURE_MANAGE_CODE } from './signatureConfig.ts';
import { CLEARANCE_AUTOMATIC_SIGNING_ENABLED } from '../clearance/clearanceConfig.ts';
import SigningConsentSection from '../clearance/SigningConsentSection.tsx';
import { SignaturePrepareError, prepareDrawing, prepareProblemText, prepareUpload } from './signatureImage.ts';

const IMAGE_REASONS: Record<string, string> = {
  too_large: 'Use a signature image of at most 300 KB.',
  not_png: 'Use a PNG or JPEG signature image.',
  unsupported: 'Use a PNG or JPEG signature image.',
  corrupt: 'The image could not be read. Choose another file.',
  dimensions: 'The signature must be 60 to 1000 pixels wide and 20 to 400 pixels high.',
  empty: 'The signature is empty. Draw or upload your signature.',
  not_signature: 'The image does not look like a signature. Use a signature on a plain background.',
};

function errorText(error: unknown): string {
  if (!(error instanceof ApiError)) return 'The request could not be completed. Reload and try again.';
  if (error.outcomeUnknown || error.code === 'outcome_unknown') return 'We could not confirm the change. Reload your signature before trying again.';
  if (error.status === 400) return IMAGE_REASONS[error.reasonCode] ?? 'Check the signature and try again.';
  if (error.status === 409) return error.reasonCode === 'no_signature' ? 'You have no active signature. Reload the page.'
    : 'Your signature changed in another window. Reload and try again.';
  if (error.status === 401) return 'Your session has ended. Sign in again to continue.';
  if (error.status === 403) return error.code === 'csrf_failed' ? 'Security check failed. Refresh the page and try again.'
    : 'Your current access does not include signature management.';
  if (error.status === 429) return 'Too many requests. Wait a minute, then try again.';
  if (error.status === 503) return 'Signature management is not available right now.';
  return 'The request could not be completed. Check your connection and try again.';
}

const versionStatus = (v: SignatureVersion) => (v.is_active ? 'Active' : 'Inactive');

/** The stored image, from the private owner-only endpoint, on white paper in every theme. */
function SignatureImage({ version, label }: { version: SignatureVersion; label: string }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <p className="dashboard-muted text-sm">The image could not be loaded. Reload the page.</p>;
  return (
    <div className="inline-block max-w-full rounded-lg border bg-white p-2">
      <img src={signatureImageUrl(version.signature_id)} alt={label} width={version.width} height={version.height}
        className="block h-auto max-h-32 max-w-full" onError={() => setFailed(true)} />
    </div>
  );
}

function SignaturePad({ onChange, disabled }: { onChange: (canvas: HTMLCanvasElement | null) => void; disabled: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const drawing = useRef(false);
  const last = useRef<{ x: number; y: number } | null>(null);
  const [empty, setEmpty] = useState(true);

  const point = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    const node = event.currentTarget;
    const rect = node.getBoundingClientRect();
    return { x: ((event.clientX - rect.left) / rect.width) * node.width, y: ((event.clientY - rect.top) / rect.height) * node.height };
  };
  const stroke = (from: { x: number; y: number }, to: { x: number; y: number }) => {
    const ctx = canvas.current?.getContext('2d');
    if (!ctx) return;
    ctx.strokeStyle = '#1e293b';
    ctx.lineWidth = 3;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.beginPath();
    ctx.moveTo(from.x, from.y);
    ctx.lineTo(to.x, to.y);
    ctx.stroke();
  };
  const clear = () => {
    const node = canvas.current;
    node?.getContext('2d')?.clearRect(0, 0, node.width, node.height);
    setEmpty(true);
    onChange(null);
  };

  return (
    <div className="space-y-2">
      <canvas ref={canvas} width={600} height={200} aria-label="Signature drawing area. Draw with a mouse, pen or finger."
        role="img" className={`block w-full max-w-[600px] touch-none rounded-lg border bg-white ${disabled ? 'opacity-60' : 'cursor-crosshair'}`}
        onPointerDown={(e) => {
          if (disabled || (e.pointerType === 'mouse' && e.button !== 0)) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          drawing.current = true;
          last.current = point(e);
          stroke(last.current, { x: last.current.x + 0.1, y: last.current.y + 0.1 });
        }}
        onPointerMove={(e) => {
          if (!drawing.current || !last.current) return;
          const next = point(e);
          stroke(last.current, next);
          last.current = next;
        }}
        onPointerUp={() => {
          if (!drawing.current) return;
          drawing.current = false;
          last.current = null;
          setEmpty(false);
          onChange(canvas.current);
        }}
        onPointerCancel={() => { drawing.current = false; last.current = null; }} />
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={compactButton} disabled={disabled || empty} onClick={clear}>Clear drawing</button>
        <span className="dashboard-muted text-xs">Sign inside the white box. Keyboard users can upload an image instead.</span>
      </div>
    </div>
  );
}

export default function MySignaturePanel() {
  const ids = useId();
  const { session } = useDashboardContext();
  const allowed = session.permissions.includes(SIGNATURE_MANAGE_CODE);
  const [overview, setOverview] = useState<SignatureOverview | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [version, setVersion] = useState(0);
  const [mode, setMode] = useState<'draw' | 'upload'>('draw');
  const [preview, setPreview] = useState<{ url: string; source: SignatureSource } | null>(null);
  const [prepareError, setPrepareError] = useState('');
  const [confirming, setConfirming] = useState<'save' | 'deactivate' | null>(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState('');
  const [notice, setNotice] = useState<Notice>(null);
  const [paused, setPaused] = useState(false);
  const [padKey, setPadKey] = useState(0);
  const inFlight = useRef(false);

  useEffect(() => {
    if (!allowed) return;
    let live = true;
    getMySignature().then((data) => { if (live) { setOverview(data); setLoadError(null); setPaused(false); } })
      .catch((error: unknown) => { if (live) setLoadError(error); });
    return () => { live = false; };
  }, [allowed, version]);

  const fromDrawing = useCallback((canvas: HTMLCanvasElement | null) => {
    setPrepareError('');
    if (!canvas) { setPreview(null); return; }
    try { setPreview({ url: prepareDrawing(canvas), source: 'drawn' }); } catch (error) {
      setPreview(null);
      setPrepareError(error instanceof SignaturePrepareError ? prepareProblemText(error.problem) : 'The drawing could not be prepared.');
    }
  }, []);

  async function fromFile(file: File | undefined) {
    setPrepareError(''); setPreview(null);
    if (!file) return;
    try { setPreview({ url: await prepareUpload(file), source: 'uploaded' }); } catch (error) {
      setPrepareError(error instanceof SignaturePrepareError ? prepareProblemText(error.problem) : 'The image could not be prepared.');
    }
  }

  async function run() {
    if (inFlight.current || !overview) return;
    inFlight.current = true; setBusy(true); setFailure('');
    const current = overview.current;
    try {
      if (confirming === 'save' && preview) {
        await saveSignature(preview.url, preview.source, current?.signature_id ?? null);
        setNotice({ kind: 'success', text: current ? 'Your signature was replaced. The previous version is kept for approvals that used it.' : 'Your signature was saved.' });
        setPreview(null); setPadKey((k) => k + 1);
      } else if (confirming === 'deactivate' && current) {
        await deactivateSignature(current.signature_id);
        setNotice({ kind: 'success', text: 'Your signature was deactivated. It will not be used for new approvals.' });
      }
      setConfirming(null);
      setVersion((v) => v + 1);
    } catch (error: unknown) {
      if (error instanceof ApiError && error.outcomeUnknown) setPaused(true);
      setFailure(errorText(error));
    } finally {
      inFlight.current = false; setBusy(false);
    }
  }

  if (!allowed) return <p role="alert" className="dashboard-muted text-sm">Signature management is not available to this session.</p>;
  if (loadError) {
    return (
      <div role="alert" className="dashboard-error-block rounded-xl border p-4 text-sm">
        <p className="font-semibold"><span aria-hidden="true" className="mr-2">!</span>Your signature could not be loaded</p>
        <p className="mt-1">{errorText(loadError)}</p>
        <button type="button" className={`${secondaryButton} mt-3`} onClick={() => setVersion((v) => v + 1)}>Try again</button>
      </div>
    );
  }
  if (!overview) return <p role="status" className="dashboard-muted text-sm">Loading your signature…</p>;
  const current = overview.current;

  return (
    <div className="space-y-5">
      <NoticeBlock notice={notice} />
      <section className="dashboard-panel rounded-2xl border p-5 sm:p-6" aria-labelledby={`${ids}-current`}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 id={`${ids}-current`} className="dashboard-heading text-lg font-semibold">Current signature</h2>
            <p className="dashboard-muted mt-1 text-sm">{CLEARANCE_AUTOMATIC_SIGNING_ENABLED
              ? 'Used when you sign a clearance requirement assigned to you, and automatically only where you have given consent below.'
              : 'Used only when you explicitly sign a clearance requirement assigned to you.'}</p>
          </div>
          {current ? <StatusBadge status="Active" /> : <span className="dashboard-muted text-sm">No active signature</span>}
        </div>
        {current ? (
          <div className="mt-4 space-y-3">
            <SignatureImage version={current} label={`Your current signature, version ${current.version}`} />
            <p className="dashboard-muted text-xs">Version {current.version} · {current.source === 'drawn' ? 'Drawn' : 'Uploaded'} · Last updated {current.created_at ? formatDateTime(current.created_at) : 'not recorded'}</p>
            <button type="button" className={secondaryButton} disabled={busy || paused} onClick={() => { setFailure(''); setNotice(null); setConfirming('deactivate'); }}>Deactivate signature</button>
          </div>
        ) : <p className="dashboard-muted mt-4 text-sm">You have not saved a signature, or it was deactivated. Draw or upload one below.</p>}
      </section>

      <section className="dashboard-panel rounded-2xl border p-5 sm:p-6" aria-labelledby={`${ids}-edit`}>
        <h2 id={`${ids}-edit`} className="dashboard-heading text-lg font-semibold">{current ? 'Replace your signature' : 'Add your signature'}</h2>
        <p className="dashboard-muted mt-1 text-sm">PNG or JPEG uploads are converted to a PNG without file metadata. Light backgrounds become transparent.</p>
        <div className="mt-4 space-y-4">
          <MiniFeatureTabs size="sm" label="Signature input" idBase={`${ids}-input`} selected={mode}
            tabs={[{ id: 'draw', label: 'Draw' }, { id: 'upload', label: 'Upload' }]}
            onSelect={(next) => { setMode(next); setPreview(null); setPrepareError(''); }} />
          <div role="tabpanel" id={`${ids}-input-panel`} aria-labelledby={`${ids}-input-tab-${mode}`}>
            {mode === 'draw'
              ? <SignaturePad key={padKey} onChange={fromDrawing} disabled={busy} />
              : (
                <div>
                  <label htmlFor={`${ids}-file`} className="dashboard-muted mb-1 block text-xs font-medium">Signature image (PNG or JPEG, up to 5 MB)</label>
                  <input key={padKey} id={`${ids}-file`} type="file" accept="image/png,image/jpeg" disabled={busy}
                    onChange={(e) => void fromFile(e.target.files?.[0])}
                    className="dashboard-panel block min-h-11 w-full max-w-md rounded-lg border px-3 py-2 text-sm" />
                </div>
              )}
          </div>
          {prepareError && <p role="alert" className="dashboard-error text-sm">{prepareError}</p>}
          {preview && (
            <div className="space-y-2">
              <p className="dashboard-heading text-sm font-semibold">Preview (exactly what will be stored)</p>
              <div className="inline-block max-w-full rounded-lg border bg-white p-2">
                <img src={preview.url} alt="Preview of the signature to save" className="block h-auto max-h-32 max-w-full" />
              </div>
            </div>
          )}
          <button type="button" className={primaryButton} disabled={!preview || busy || paused}
            onClick={() => { setFailure(''); setNotice(null); setConfirming('save'); }}>{current ? 'Replace signature' : 'Save signature'}</button>
          {paused && <p className="dashboard-muted text-xs">Changes are paused until your signature reloads.
            <button type="button" className={`${compactButton} ml-2`} onClick={() => setVersion((v) => v + 1)}>Reload</button></p>}
        </div>
      </section>

      {/* WF-06 CL-04: explicit, purpose-specific consent to automatic signing (default-off switch). */}
      {CLEARANCE_AUTOMATIC_SIGNING_ENABLED && <SigningConsentSection signatureId={current?.signature_id ?? null} />}

      <section className="dashboard-panel rounded-2xl border p-5 sm:p-6" aria-labelledby={`${ids}-history`}>
        <h2 id={`${ids}-history`} className="dashboard-heading text-lg font-semibold">History</h2>
        <p className="dashboard-muted mt-1 text-sm">Every saved version is kept. Approvals keep the exact version they were signed with.</p>
        {overview.history.length === 0 ? <p className="dashboard-muted mt-3 text-sm">No versions yet.</p> : (
          <DataTable caption="Signature versions" rows={overview.history} keyOf={(v) => v.signature_id}
            columns={[
              { header: 'Version', key: true, cell: (v) => `v${v.version}` },
              { header: 'Source', cell: (v) => (v.source === 'drawn' ? 'Drawn' : 'Uploaded') },
              { header: 'Status', cell: (v) => <StatusBadge status={versionStatus(v)} /> },
              { header: 'Saved', cell: (v) => (v.created_at ? formatDateTime(v.created_at) : '—') },
              { header: 'Deactivated', cell: (v) => (v.deactivated_at ? formatDateTime(v.deactivated_at) : '—') },
              { header: 'Image', cell: (v) => <SignatureImage version={v} label={`Signature version ${v.version}`} /> },
            ]} />
        )}
      </section>

      <Modal open={confirming !== null} busy={busy} onClose={() => setConfirming(null)}
        title={confirming === 'deactivate' ? 'Deactivate your signature?' : current ? 'Replace your signature?' : 'Save this signature?'}
        actions={<>
          <button type="button" className={secondaryButton} disabled={busy} onClick={() => setConfirming(null)}>Cancel</button>
          <button type="button" className={confirming === 'deactivate' ? destructiveButton : primaryButton} disabled={busy} onClick={() => void run()}>
            {busy ? 'Saving…' : confirming === 'deactivate' ? 'Deactivate' : current ? 'Replace signature' : 'Save signature'}</button>
        </>}>
        <p className="dashboard-heading text-sm">{confirming === 'deactivate'
          ? 'You will not be able to sign new clearance requirements until you add a signature again. Approvals you already signed keep their signature.'
          : current ? 'The new signature is used for future approvals. The previous version stays stored for approvals that used it.'
            : 'This signature will be used only when you explicitly sign a clearance requirement assigned to you.'}</p>
        <p className="dashboard-muted text-xs">The change is recorded in your signature audit history.</p>
        <FailureText text={failure} />
      </Modal>
    </div>
  );
}
