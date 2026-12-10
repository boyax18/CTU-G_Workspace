/** WF-06 CL-03 clearance document viewer: preview, Download PDF, Print and Close (the FIN-03 receipt viewer frame).
 *
 * The controls sit in the themed dialog, outside the printable document. The preview scales the 210 mm sheet to fit
 * narrow screens; Print and Download PDF use a separate, unscaled copy attached to <body> (off-screen on screen and
 * the only thing printed, on Legal pages). Download PDF and Print are offered only once the server reports the
 * clearance as complete (``downloadable``); an in-progress clearance can still be previewed. Every action only reads
 * what the server already stored: nothing here requests, approves or signs anything.
 *
 * INT-02: ``completion`` opens an earlier completion's document (historical evidence). When the server reports it as
 * not valid (a payment reversal invalidated it), the preview carries a NOT VALID mark over the sheet, outside the
 * approved document design, and Download PDF and Print stay unavailable: it is never presented as current evidence. */
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import type { RefObject, SyntheticEvent } from 'react';
import { createPortal } from 'react-dom';
import { FailureText } from '../academic/config/configUi';
import { formatDateTime, primaryButton, secondaryButton } from '../academic/academicStyles';
import { saveBlob } from '../finance/receiptPdf';
import { clearanceErrorText, getClearanceDocument, getClearanceSignature } from './clearanceApi';
import type { ClearanceDocumentData } from './clearanceApi';
import ClearanceDocument from './ClearanceDocument';
import type { SignatureUrls } from './ClearanceDocument';
import { clearanceFileName, clearancePdf } from './clearancePdf';

/** 210 mm at 96 CSS px per inch. */
const PAPER_WIDTH = 794;

type Loaded = { data: ClearanceDocumentData; urls: SignatureUrls; signatureFailed: boolean };

function signoffIds(data: ClearanceDocumentData): number[] {
  return [...new Set([...data.subjects, ...data.left, ...data.right].map((line) => line.signoff_id)
    .filter((value): value is number => value !== null))];
}

function useDocument(clearanceId: number, retry: number, completion: number | undefined) {
  const [state, setState] = useState<{ key: number; loaded?: Loaded; failure?: string } | null>(null);
  useEffect(() => {
    let cancelled = false;
    const created: string[] = [];
    (async () => {
      const data = await getClearanceDocument(clearanceId, completion);
      const urls: Record<number, string> = {};
      let signatureFailed = false;
      for (const signoffId of signoffIds(data)) {
        try {
          const blob = await getClearanceSignature(clearanceId, signoffId);
          if (cancelled) return;
          const url = URL.createObjectURL(blob);
          created.push(url);
          urls[signoffId] = url;
        } catch {
          signatureFailed = true;
        }
      }
      if (!cancelled) setState({ key: retry, loaded: { data, urls, signatureFailed } });
    })().catch((error: unknown) => { if (!cancelled) setState({ key: retry, failure: clearanceErrorText(error) }); });
    return () => {
      cancelled = true;
      created.forEach((url) => URL.revokeObjectURL(url));
    };
  }, [clearanceId, retry, completion]);
  return state?.key === retry ? state : null;
}

/** Over the scaled preview only (never inside the document or its printable copy): one mark per copy. */
function InvalidMark({ sequence, invalidatedAt }: { sequence: number; invalidatedAt: string | null }) {
  const mark = <div className="clearance-invalid-mark">
    <div className="clearance-invalid-title">NOT VALID</div>
    <div className="clearance-invalid-detail">Completion {sequence} · invalidated{invalidatedAt ? ` ${formatDateTime(invalidatedAt)}` : ''}</div>
    <div className="clearance-invalid-detail">after a payment reversal</div>
  </div>;
  return <div className="clearance-invalid-overlay" aria-hidden="true">{mark}{mark}</div>;
}

function useFit(stage: RefObject<HTMLDivElement | null>, paper: RefObject<HTMLDivElement | null>, ready: boolean) {
  const [fit, setFit] = useState({ scale: 1, height: 0 });
  useLayoutEffect(() => {
    const outer = stage.current, inner = paper.current;
    if (!ready || !outer || !inner) return;
    const measure = () => {
      const styles = getComputedStyle(outer);
      const room = outer.clientWidth - parseFloat(styles.paddingLeft) - parseFloat(styles.paddingRight);
      const scale = Math.min(1, Math.max(0.25, room / PAPER_WIDTH));
      setFit({ scale, height: inner.offsetHeight * scale });
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(outer);
    observer.observe(inner);
    return () => observer.disconnect();
  }, [stage, paper, ready]);
  return fit;
}

export default function ClearanceViewer({ clearanceId, completion, onClose }: {
  clearanceId: number; completion?: number; onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const returnTo = useRef<HTMLElement | null>(null);
  const stage = useRef<HTMLDivElement>(null);
  const paper = useRef<HTMLDivElement>(null);
  const printCopy = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const [retry, setRetry] = useState(0);
  const [busy, setBusy] = useState(false);
  const [outputFailure, setOutputFailure] = useState('');
  const [zoom, setZoom] = useState(1);
  const [documentNotice, setDocumentNotice] = useState('');
  const [latestOverride, setLatestOverride] = useState<Loaded | null>(null);
  const current = useDocument(clearanceId, retry, completion);
  const loaded = latestOverride ?? current?.loaded;
  const fit = useFit(stage, paper, !!loaded);
  const previewScale = fit.scale * zoom;
  const complete = loaded?.data.downloadable === true;
  const historical = completion !== undefined;
  const invalid = !!loaded && historical && !loaded.data.validity.valid;

  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    returnTo.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (!node.open) node.showModal();
    node.querySelector<HTMLElement>('[data-autofocus]')?.focus();
    return () => {
      if (node.open) node.close();
      const target = returnTo.current;
      returnTo.current = null;
      requestAnimationFrame(() => { if (target?.isConnected) target.focus(); });
    };
  }, []);

  const close = useCallback(() => { if (!busy) onClose(); }, [busy, onClose]);

  function cancel(event: SyntheticEvent<HTMLDialogElement>) {
    event.preventDefault();
    close();
  }

  async function download() {
    const source = printCopy.current?.querySelector<HTMLElement>('.ctug-clearance');
    if (!loaded || !complete || !source) return;
    setBusy(true); setOutputFailure(''); setDocumentNotice('');
    try {
      const fresh = await revalidate();
      if (!fresh) return;
      await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
      const freshSource = printCopy.current?.querySelector<HTMLElement>('.ctug-clearance');
      if (!freshSource) throw new Error('preview unavailable');
      const data = fresh.data;
      saveBlob(await clearancePdf(freshSource),
        clearanceFileName(data.student.name, data.student.id_number, data.term, data.academic_year));
    } catch {
      setOutputFailure('The PDF could not be created. Your clearance is unchanged. Try again, or use Print.');
      setDocumentNotice('Export refused: the latest clearance could not be revalidated. Network and authorization errors block PDF and printing.');
    } finally {
      setBusy(false);
    }
  }

  async function print() {
    if (!complete || busy) return;
    setBusy(true); setOutputFailure(''); setDocumentNotice('');
    try {
      if (!(await revalidate())) return;
      await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
      window.print();
    } catch {
      setOutputFailure('Printing could not start. Your clearance is unchanged.');
      setDocumentNotice('Export refused: the latest clearance could not be revalidated. Network and authorization errors block PDF and printing.');
    } finally { setBusy(false); }
  }

  async function revalidate(): Promise<Loaded | null> {
    try {
      const data = await getClearanceDocument(clearanceId, completion);
      const urls: Record<number, string> = {};
      let signatureFailed = false;
      for (const signoffId of signoffIds(data)) {
        try {
          urls[signoffId] = URL.createObjectURL(await getClearanceSignature(clearanceId, signoffId));
        } catch { signatureFailed = true; }
      }
      const fresh: Loaded = { data, urls, signatureFailed };
      const changed = JSON.stringify(data) !== JSON.stringify(loaded?.data);
      if (changed) {
        setLatestOverride(fresh);
        setDocumentNotice(completion === undefined
          ? 'The clearance changed after the preview was opened. The preview has been refreshed with the latest authorized completion. Review it, then try the export again.'
          : 'The historical completion changed or could no longer be exported. The preview has been refreshed; review it and use no stale document.');
        return null;
      }
      setLatestOverride(fresh);
      if (!data.downloadable || (completion !== undefined && !data.validity.valid)) {
        setDocumentNotice('Export refused: this clearance is no longer a valid document for export.');
        return null;
      }
      return fresh;
    } catch {
      setDocumentNotice('Export refused: the latest clearance could not be revalidated. Check your connection and authorization, then try again.');
      return null;
    }
  }

  const data = loaded?.data;
  return <dialog ref={dialog} aria-labelledby={titleId} onCancel={cancel}
    onClose={() => { if (!dialog.current?.open) close(); }}
    className="dashboard-dialog dashboard-panel receipt-viewer clearance-viewer m-auto rounded-2xl border">
    <div className="receipt-viewer-controls">
      <h3 id={titleId} className="dashboard-heading type-section mr-auto">
        {data ? `Departmental clearance - ${data.term} Sem, AY ${data.academic_year}` : 'Departmental clearance'}
        {historical && ` · completion ${completion}`}</h3>
      <button type="button" className={primaryButton} disabled={!complete || busy} onClick={() => void download()}>
        {busy ? 'Creating PDF…' : 'Download PDF'}</button>
      <button type="button" className={secondaryButton} disabled={!complete || busy} onClick={() => void print()}>Print</button>
      <button type="button" className={secondaryButton} disabled={zoom <= 0.5}
        onClick={() => setZoom((value) => Math.max(.5, value - .25))} aria-label="Zoom out of clearance preview">Zoom out</button>
      <button type="button" className={secondaryButton} disabled={zoom >= 2}
        onClick={() => setZoom((value) => Math.min(2, value + .25))} aria-label="Zoom into clearance preview">Zoom in</button>
      <button type="button" className={secondaryButton} disabled={zoom === 1}
        onClick={() => setZoom(1)} aria-label="Reset clearance preview zoom">Reset</button>
      <button type="button" className={secondaryButton} disabled={busy} onClick={close} data-autofocus>Close</button>
    </div>
    <div className="receipt-viewer-body space-y-3">
      {invalid && <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm">
        <span aria-hidden="true" className="mr-2 font-bold">!</span>Not valid. This is the document of an earlier completion
        {loaded.data.cleared_at ? `, recorded ${formatDateTime(loaded.data.cleared_at)}` : ''}. A payment reversal invalidated it
        {loaded.data.validity.invalidated_at ? ` on ${formatDateTime(loaded.data.validity.invalidated_at)}` : ''}. It is kept as
        a record only and cannot be downloaded or printed as a current clearance.</p>}
      {loaded && !complete && !invalid && <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm">
        <span aria-hidden="true" className="mr-2 font-bold">!</span>This clearance is still in progress. The preview shows the
        signatures recorded so far. Download PDF and Print become available once the Department Chairperson completes it.</p>}
      {loaded && complete && <p className="dashboard-muted text-xs">Both copies print on Legal paper (portrait).</p>}
      {documentNotice && <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm">
        <span aria-hidden="true" className="mr-2 font-bold">!</span>{documentNotice}</p>}
      {loaded?.signatureFailed && <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm">
        <span aria-hidden="true" className="mr-2 font-bold">!</span>A stored signature image could not be loaded. The document
        shows the printed name on that line; the recorded approval is unaffected. Close and open the document to try again.</p>}
      <FailureText text={outputFailure} />
      {!current && <p role="status" className="dashboard-muted text-sm">Loading clearance document…</p>}
      {current?.failure && <div className="space-y-2"><FailureText text={current.failure} />
        <button type="button" className={secondaryButton} onClick={() => setRetry((v) => v + 1)}>Try again</button></div>}
    </div>
    {loaded && <div ref={stage} className="receipt-viewer-stage" role="region" aria-label="Clearance document preview" tabIndex={0}>
      <div className="receipt-viewer-fit" style={{ inlineSize: PAPER_WIDTH * previewScale, blockSize: fit.height * zoom || undefined }}>
        <div ref={paper} className="clearance-viewer-paper" style={{ transform: `scale(${previewScale})`, transformOrigin: 'top left', inlineSize: PAPER_WIDTH }}>
          <ClearanceDocument data={loaded.data} urls={loaded.urls} />
          {invalid && completion !== undefined && <InvalidMark sequence={completion} invalidatedAt={loaded.data.validity.invalidated_at} />}
        </div>
      </div>
    </div>}
    {loaded && complete && createPortal(<div ref={printCopy} className="clearance-print-root" aria-hidden="true">
      <ClearanceDocument data={loaded.data} urls={loaded.urls} />
    </div>, document.body)}
  </dialog>;
}
