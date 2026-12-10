/** WF-07 FIN-08 report viewer: preview, Download PDF, Print and Close (the FIN-03 receipt viewer frame).
 *
 * The controls sit in the themed dialog, outside the printable pages. The preview scales the 216 mm pages to fit narrow
 * screens; Print and Download PDF use a separate, unscaled copy attached to <body> (off-screen on screen and the only
 * thing printed). Before either, the report is requested again with the same filters: the request is authorized again,
 * and when the records changed since the preview the new report replaces it and the reader is asked to review it first
 * (nothing outdated is exported). Nothing here changes a financial record. */
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import type { RefObject, SyntheticEvent } from 'react';
import { createPortal } from 'react-dom';
import { FailureText } from '../academic/config/configUi';
import { primaryButton, secondaryButton } from '../academic/academicStyles';
import { reportErrorText } from './financialReportsApi';
import type { Report } from './financialReportsApi';
import { ReportMeasure, ReportPages } from './ReportDocument';
import type { PagePart } from './reportPages';
import { periodText } from './reportText';
import { reportFileName, reportPdf } from './reportPdf';
import { saveBlob } from './receiptPdf';

/** 216 mm at 96 CSS px per inch. */
const PAPER_WIDTH = 816;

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

/** ``returnFocus`` is the trigger that receives focus on close (focus would otherwise fall back to whatever was focused
 * when the dialog opened, which is <body> when the trigger was disabled while the report was generated). */
export default function ReportViewer({ initial, regenerate, onClose, returnFocus }: {
  initial: Report; regenerate: () => Promise<Report>; onClose: () => void; returnFocus?: RefObject<HTMLElement | null>;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const returnTo = useRef<HTMLElement | null>(null);
  const stage = useRef<HTMLDivElement>(null);
  const paper = useRef<HTMLDivElement>(null);
  const printCopy = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const [report, setReport] = useState(initial);
  const [busy, setBusy] = useState<'' | 'pdf' | 'print'>('');
  const [notice, setNotice] = useState('');
  const [failure, setFailure] = useState('');
  const [measured, setMeasured] = useState<{ report: Report; layout: PagePart[][] } | null>(null);
  const layout = measured?.report === report ? measured.layout : null;
  const onLayout = useCallback((source: Report, pages: PagePart[][]) => setMeasured({ report: source, layout: pages }), []);
  const fit = useFit(stage, paper, !!layout);

  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    returnTo.current = returnFocus?.current ?? (document.activeElement instanceof HTMLElement ? document.activeElement : null);
    if (!node.open) node.showModal();
    node.querySelector<HTMLElement>('[data-autofocus]')?.focus();
    return () => {
      if (node.open) node.close();
      const target = returnTo.current;
      returnTo.current = null;
      requestAnimationFrame(() => { if (target?.isConnected) target.focus(); });
    };
  }, [returnFocus]);

  const close = useCallback(() => { if (!busy) onClose(); }, [busy, onClose]);

  function cancel(event: SyntheticEvent<HTMLDialogElement>) {
    event.preventDefault();
    close();
  }

  /** Requests the report again (authorized again); false when it changed and the preview was replaced. */
  async function stillCurrent(): Promise<boolean> {
    const fresh = await regenerate();
    if (fresh.fingerprint === report.fingerprint) return true;
    setReport(fresh);
    setNotice('The records changed after this report was generated. The preview now shows the current report. Review it, '
      + 'then download or print again.');
    return false;
  }

  async function download() {
    if (!layout || busy) return;
    setBusy('pdf'); setFailure(''); setNotice('');
    try {
      if (!(await stillCurrent())) return;
      const pages = [...(printCopy.current?.querySelectorAll<HTMLElement>('.rpt-page') ?? [])];
      try {
        saveBlob(await reportPdf(pages), reportFileName(report));
      } catch {
        setFailure('The PDF could not be created. No record was changed. Try again, or use Print.');
      }
    } catch (error) {
      setFailure(reportErrorText(error));
    } finally {
      setBusy('');
    }
  }

  async function print() {
    if (!layout || busy) return;
    setBusy('print'); setFailure(''); setNotice('');
    try {
      if (!(await stillCurrent())) return;
      try { window.print(); } catch { setFailure('Printing could not start. No record was changed.'); }
    } catch (error) {
      setFailure(reportErrorText(error));
    } finally {
      setBusy('');
    }
  }

  return <dialog ref={dialog} aria-labelledby={titleId} onCancel={cancel}
    onClose={() => { if (!dialog.current?.open) close(); }}
    className="dashboard-dialog dashboard-panel receipt-viewer report-viewer m-auto rounded-2xl border">
    <div className="receipt-viewer-controls">
      <h3 id={titleId} className="dashboard-heading type-section mr-auto">{report.title} · {periodText(report)}</h3>
      <button type="button" className={primaryButton} disabled={!layout || !!busy} onClick={() => void download()}>
        {busy === 'pdf' ? 'Creating PDF…' : 'Download PDF'}</button>
      <button type="button" className={secondaryButton} disabled={!layout || !!busy} onClick={() => void print()}>
        {busy === 'print' ? 'Preparing…' : 'Print'}</button>
      <button type="button" className={secondaryButton} disabled={!!busy} onClick={close} data-autofocus>Close</button>
    </div>
    <div className="receipt-viewer-body space-y-3">
      {layout && <p className="dashboard-muted text-xs">
        {layout.length} {layout.length === 1 ? 'page' : 'pages'} · {report.record_count.toLocaleString('en-PH')} records ·
        216 × 330 mm (8.5 × 13 in) portrait.</p>}
      {report.redacted && <p className="dashboard-muted text-xs">Read-only monitoring report: student, receipt, description, reason
        and account details are not included.</p>}
      {notice && <p role="status" className="dashboard-warning rounded-xl border p-3 text-sm">
        <span aria-hidden="true" className="mr-2 font-bold">!</span>{notice}</p>}
      <FailureText text={failure} />
      {!layout && <p role="status" className="dashboard-muted text-sm">Preparing pages…</p>}
    </div>
    {!layout && <ReportMeasure report={report} onLayout={onLayout} />}
    {layout && <div ref={stage} className="receipt-viewer-stage" role="region" aria-label="Report preview" tabIndex={0}>
      <div className="receipt-viewer-fit" style={{ inlineSize: PAPER_WIDTH * fit.scale, blockSize: fit.height || undefined }}>
        <div ref={paper} className="ctug-report report-viewer-pages"
          style={{ transform: `scale(${fit.scale})`, transformOrigin: 'top left', inlineSize: PAPER_WIDTH }}>
          <ReportPages report={report} layout={layout} />
        </div>
      </div>
    </div>}
    {layout && createPortal(<div ref={printCopy} className="report-print-root ctug-report" aria-hidden="true">
      <ReportPages report={report} layout={layout} />
    </div>, document.body)}
  </dialog>;
}
