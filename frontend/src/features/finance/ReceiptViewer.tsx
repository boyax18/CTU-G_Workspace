/** WF-07 FIN-03 receipt viewer: preview, Download PDF, Print and Close (also the Student's own receipts, FIN-07).
 *
 * The controls sit in the themed dialog, outside the printable receipt. The preview scales the 620 px receipt to fit
 * narrow screens; Print and Download PDF use a separate, unscaled copy attached to <body> (off-screen on screen and the
 * only thing printed). A reversed payment's receipt (FIN-06) carries the REVERSED mark on both copies in all three. Every action here only reads the receipt the server already stored: none of them records a
 * payment or issues a receipt, so a failed download or print can be retried safely. */
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import type { ReactNode, RefObject, SyntheticEvent } from 'react';
import { createPortal } from 'react-dom';
import { FailureText } from '../academic/config/configUi';
import { formatDateTime, primaryButton, secondaryButton } from '../academic/academicStyles';
import { financeErrorText } from './financialOperationsApi';
import type { Receipt } from './financialOperationsApi';
import { STAFF_RECEIPT_SOURCE } from './receiptSources';
import type { ReceiptSource } from './receiptSources';
import ReceiptDocument from './ReceiptDocument';
import { receiptFileName } from './receiptFormat';
import { receiptPdf, saveBlob } from './receiptPdf';

const PAPER_WIDTH = 620;

type Loaded = { receipt: Receipt; signatureUrl: string | null; signatureFailed: boolean };

function useReceipt(receiptId: number, retry: number, source: ReceiptSource) {
  const [state, setState] = useState<{ key: number; loaded?: Loaded; failure?: string } | null>(null);
  useEffect(() => {
    let cancelled = false;
    let url: string | null = null;
    (async () => {
      const receipt = await source.receipt(receiptId);
      let signatureFailed = false;
      if (receipt.signed) {
        try {
          const blob = await source.signature(receiptId);
          if (cancelled) return;
          url = URL.createObjectURL(blob);
        } catch {
          signatureFailed = true;
        }
      }
      if (!cancelled) setState({ key: retry, loaded: { receipt, signatureUrl: url, signatureFailed } });
    })().catch((error: unknown) => { if (!cancelled) setState({ key: retry, failure: financeErrorText(error) }); });
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [receiptId, retry, source]);
  return state?.key === retry ? state : null;
}

function useFit(stage: RefObject<HTMLDivElement | null>, paper: RefObject<HTMLDivElement | null>, ready: boolean) {
  const [fit, setFit] = useState({ scale: 1, height: 0 });
  useLayoutEffect(() => {
    const outer = stage.current, inner = paper.current;
    if (!ready || !outer || !inner) return;
    const measure = () => {
      const styles = getComputedStyle(outer);
      const room = outer.clientWidth - parseFloat(styles.paddingLeft) - parseFloat(styles.paddingRight);
      const scale = Math.min(1, Math.max(0.3, room / PAPER_WIDTH));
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

export default function ReceiptViewer({ receiptId, notice, source = STAFF_RECEIPT_SOURCE, onClose }: {
  receiptId: number; initial?: Receipt; notice?: ReactNode; source?: ReceiptSource; onClose: () => void;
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
  const current = useReceipt(receiptId, retry, source);
  const loaded = latestOverride ?? current?.loaded;
  const fit = useFit(stage, paper, !!loaded);
  const previewScale = fit.scale * zoom;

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
    const source = printCopy.current?.querySelector<HTMLElement>('.ssg-receipt');
    if (!loaded || !source) return;
    setBusy(true); setOutputFailure(''); setDocumentNotice('');
    try {
      const fresh = await revalidate();
      if (!fresh) return;
      await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
      const freshSource = printCopy.current?.querySelector<HTMLElement>('.ssg-receipt');
      if (!freshSource) throw new Error('preview unavailable');
      const blob = await receiptPdf(freshSource);
      saveBlob(blob, receiptFileName(fresh.receipt.content.name, fresh.receipt.receipt_number));
    } catch {
      setOutputFailure('The PDF could not be created. The payment and receipt are already saved and nothing was recorded again. Try again, or use Print.');
    } finally {
      setBusy(false);
    }
  }

  async function print() {
    if (!loaded || busy) return;
    setBusy(true); setOutputFailure(''); setDocumentNotice('');
    try {
      if (!(await revalidate())) return;
      await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
      window.print();
    } catch {
      setOutputFailure('Printing could not start. The payment and receipt are already saved and nothing was recorded again.');
    } finally { setBusy(false); }
  }

  async function revalidate(): Promise<Loaded | null> {
    try {
      const receipt = await source.receipt(receiptId);
      let signatureUrl: string | null = null;
      let signatureFailed = false;
      if (receipt.signed) {
        try { signatureUrl = URL.createObjectURL(await source.signature(receiptId)); }
        catch { signatureFailed = true; }
      }
      const fresh: Loaded = { receipt, signatureUrl, signatureFailed };
      const changed = JSON.stringify(receipt) !== JSON.stringify(loaded?.receipt);
      if (changed) {
        setLatestOverride(fresh);
        setDocumentNotice('The receipt changed after the preview was opened. The preview now shows the latest authorized reversal status. Review it, then try the export again.');
        return null;
      }
      setLatestOverride(fresh);
      return fresh;
    } catch (error) {
      setDocumentNotice(`Export refused: the latest receipt could not be revalidated. ${financeErrorText(error)}`);
      return null;
    }
  }

  const content = loaded?.receipt.content;
  return <dialog ref={dialog} aria-labelledby={titleId} onCancel={cancel}
    onClose={() => { if (!dialog.current?.open) close(); }}
    className="dashboard-dialog dashboard-panel receipt-viewer m-auto rounded-2xl border">
    <div className="receipt-viewer-controls">
      <h3 id={titleId} className="dashboard-heading type-section mr-auto">
        {content ? `Receipt - ${content.school_year_semester}` : 'Receipt'}</h3>
      <button type="button" className={primaryButton} disabled={!loaded || busy} onClick={() => void download()}>
        {busy ? 'Creating PDF…' : 'Download PDF'}</button>
      <button type="button" className={secondaryButton} disabled={!loaded || busy} onClick={() => void print()}>Print</button>
      <button type="button" className={secondaryButton} disabled={zoom <= 0.5}
        onClick={() => setZoom((value) => Math.max(.5, value - .25))} aria-label="Zoom out of receipt preview">Zoom out</button>
      <button type="button" className={secondaryButton} disabled={zoom >= 2}
        onClick={() => setZoom((value) => Math.min(2, value + .25))} aria-label="Zoom into receipt preview">Zoom in</button>
      <button type="button" className={secondaryButton} disabled={zoom === 1}
        onClick={() => setZoom(1)} aria-label="Reset receipt preview zoom">Reset</button>
      <button type="button" className={secondaryButton} disabled={busy} onClick={close} data-autofocus>Close</button>
    </div>
    <div className="receipt-viewer-body space-y-3">
      {notice}
      {documentNotice && <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm">
        <span aria-hidden="true" className="mr-2 font-bold">!</span>{documentNotice}</p>}
      {loaded?.receipt.validity.reversal && <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm">
        <span aria-hidden="true" className="mr-2 font-bold">!</span>This payment was reversed on{' '}
        <time dateTime={loaded.receipt.validity.reversal.reversed_at}>{formatDateTime(loaded.receipt.validity.reversal.reversed_at)}</time>{' '}
        (reversal <span className="type-code">{loaded.receipt.validity.reversal.reference}</span>). The receipt below is kept exactly as
        issued, but it is not valid for the current settlement.</p>}
      {loaded && <p className="dashboard-muted text-xs">
        Preview of Receipt No. <span className="type-code">{loaded.receipt.receipt_number}</span> · payment reference{' '}
        <span className="type-code">{loaded.receipt.payment_reference}</span>. Both copies print on one page.</p>}
      {loaded?.signatureFailed && <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm">
        <span aria-hidden="true" className="mr-2 font-bold">!</span>The stored signature image could not be loaded. The receipt below shows the printed name over the signature line;
        the payment and receipt are unaffected.</p>}
      <FailureText text={outputFailure} />
      {!current && <p role="status" className="dashboard-muted text-sm">Loading receipt…</p>}
      {current?.failure && <div className="space-y-2"><FailureText text={current.failure} />
        <button type="button" className={secondaryButton} onClick={() => setRetry((v) => v + 1)}>Try again</button></div>}
    </div>
    {loaded && <div ref={stage} className="receipt-viewer-stage" role="region" aria-label="Receipt preview" tabIndex={0}>
      <div className="receipt-viewer-fit" style={{ inlineSize: PAPER_WIDTH * previewScale, blockSize: fit.height * zoom || undefined }}>
        <div ref={paper} className="receipt-viewer-paper" style={{ transform: `scale(${previewScale})`, transformOrigin: 'top left', inlineSize: PAPER_WIDTH }}>
          <ReceiptDocument content={loaded.receipt.content} signatureUrl={loaded.signatureUrl} reversal={loaded.receipt.validity.reversal} />
        </div>
      </div>
    </div>}
    {loaded && createPortal(<div ref={printCopy} className="receipt-print-root" aria-hidden="true">
      <ReceiptDocument content={loaded.receipt.content} signatureUrl={loaded.signatureUrl} reversal={loaded.receipt.validity.reversal} />
    </div>, document.body)}
  </dialog>;
}
