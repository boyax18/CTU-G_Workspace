/** WF-07 FIN-08 report PDF: the FIN-03 / CL-03 browser-side architecture (paint each rendered, unscaled page onto a
 * canvas, encode JPEG, write a minimal PDF 1.4), one 216 × 330 mm page per report page. Each page already carries its
 * own 12 mm margins, so the image fills the PDF page exactly. Pages are painted one at a time, so a long report never
 * needs one oversized canvas. Building the PDF reads only what the page already holds; it never sends a request. */
import { buildPagedJpegPdf, jpeg } from '../clearance/clearancePdf.ts';
import type { PdfImage } from '../clearance/clearancePdf.ts';
import { paintReceipt } from './receiptPdf.ts';
import type { Report } from './financialReportsApi.ts';

export const REPORT_PAGE_MM = { width: 216, height: 330 } as const;
export const REPORT_MAX_PAGES = 150;
const RENDER_SCALE = 2;

export async function reportPdf(pages: readonly HTMLElement[]): Promise<Blob> {
  if (!pages.length || pages.length > REPORT_MAX_PAGES) throw new Error('Invalid page count.');
  const images: PdfImage[] = [];
  for (const page of pages) {
    const canvas = await paintReceipt(page, RENDER_SCALE);
    images.push({ jpeg: await jpeg(canvas), width: canvas.width, height: canvas.height });
  }
  const pdf = buildPagedJpegPdf(images, REPORT_PAGE_MM, 0, REPORT_MAX_PAGES);
  return new Blob([pdf.buffer as ArrayBuffer], { type: 'application/pdf' });
}

/** "<report title>-<period>-<generation date>.pdf" (for example "Financial-summary-First-semester-2026-2027-2026-12-10.pdf")
 * with only filesystem-safe characters. */
export function reportFileName(report: Report): string {
  const safe = (value: string) => value.normalize('NFKD').replace(/[^\w.-]+/g, '-').replace(/-+/g, '-').replace(/^-|-$/g, '');
  const period = report.scope.semester ? `${report.scope.semester.label}-${report.scope.semester.school_year_label}`
    : report.scope.school_year ? `SY-${report.scope.school_year.label}` : 'All-periods';
  const day = report.generated.at.slice(0, 10);
  return `${safe(report.title) || 'Financial-report'}-${safe(period) || 'period'}-${safe(day)}.pdf`;
}
