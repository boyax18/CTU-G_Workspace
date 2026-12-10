/** WF-06 CL-03 clearance PDF: the FIN-03 browser-side architecture (paint the rendered, unscaled document onto a
 * canvas, encode JPEG, write a minimal PDF 1.4) on Legal portrait pages with 3 mm margins.
 *
 * It reuses the receipt painter (``paintReceipt``) and ``saveBlob`` unchanged; the receipt's own single-page
 * 216 × 330 mm writer and design are untouched. A document taller than one page is split into page slices that end
 * at a row or block boundary (never through a subject row or a signatory block), each slice placed at the full content
 * width, so both copies, every row and every signature stay whole and unclipped. Building the PDF reads only data the
 * page already holds; it never sends a request. */
import { paintReceipt } from '../finance/receiptPdf.ts';

export const LEGAL_MM = { width: 215.9, height: 355.6 } as const;
export const LEGAL_MARGIN_MM = 3;
const PT_PER_MM = 72 / 25.4;
const JPEG_QUALITY = 0.92;
/** Elements whose bottom edge is a safe page break (rows, blocks and sections; never inside one of them). */
const BREAK_SELECTOR = '.cl-hdr, .cl-title, .cl-sem, .cl-info, .cl-subjects thead, .cl-subjects tbody tr, .cl-sigs, .cl-copy, .cl-divider';

export interface PageSlice { start: number; end: number }

/** The content box of one page, in millimetres. */
export function contentBox(page: { width: number; height: number } = LEGAL_MM, margin = LEGAL_MARGIN_MM) {
  return { width: page.width - 2 * margin, height: page.height - 2 * margin };
}

/** Splits a sheet of ``total`` units into pages of at most ``pageHeight`` units, each ending at the last safe break
 * that fits; only a single block taller than a whole page is cut at the page edge. */
export function pageSlices(total: number, pageHeight: number, breaks: readonly number[]): PageSlice[] {
  if (!(total > 0) || !(pageHeight > 0)) throw new Error('Invalid page geometry.');
  const safe = [...new Set(breaks)].filter((b) => b > 0 && b < total).sort((a, b) => a - b);
  const slices: PageSlice[] = [];
  let start = 0;
  while (total - start > pageHeight + 0.5) {
    const limit = start + pageHeight;
    const fit = safe.filter((b) => b > start + 1 && b <= limit);
    const end = fit.length ? fit[fit.length - 1] : limit;
    slices.push({ start, end });
    start = end;
  }
  slices.push({ start, end: total });
  return slices;
}

const ascii = (text: string) => new TextEncoder().encode(text);
const num = (value: number) => Number(value.toFixed(3)).toString();

export interface PdfImage { jpeg: Uint8Array; width: number; height: number }

/** Placement of one page image at the full content width and the top margin (PDF origin bottom-left), in points. */
export function placeOnPage(image: { width: number; height: number }, page: { width: number; height: number } = LEGAL_MM,
  margin = LEGAL_MARGIN_MM) {
  const box = contentBox(page, margin);
  const size = { width: page.width * PT_PER_MM, height: page.height * PT_PER_MM };
  const room = { width: box.width * PT_PER_MM, height: box.height * PT_PER_MM };
  let width = room.width;
  let height = (image.height * room.width) / image.width;
  if (height > room.height + 0.01) { height = room.height; width = (image.width * room.height) / image.height; }
  return { page: size, width, height, x: (size.width - width) / 2, y: size.height - margin * PT_PER_MM - height };
}

/** One page per image (baseline JPEG, DCTDecode, DeviceRGB); Legal with 3 mm margins unless given. ``maxPages`` bounds
 * the document (50 for the clearance; the FIN-08 reports pass their own bound). */
export function buildPagedJpegPdf(images: readonly PdfImage[], page: { width: number; height: number } = LEGAL_MM,
  margin = LEGAL_MARGIN_MM, maxPages = 50): Uint8Array {
  if (!images.length || images.length > maxPages) throw new Error('Invalid page count.');
  for (const image of images) {
    if (!Number.isInteger(image.width) || !Number.isInteger(image.height) || image.width < 1 || image.height < 1
        || image.jpeg.length < 4 || image.jpeg[0] !== 0xff || image.jpeg[1] !== 0xd8) throw new Error('Invalid JPEG image.');
  }
  const parts: Uint8Array[] = [];
  const offsets: number[] = [];
  let length = 0;
  const push = (bytes: Uint8Array) => { parts.push(bytes); length += bytes.length; };
  const object = (id: number, body: Uint8Array[]) => {
    offsets[id] = length;
    push(ascii(`${id} 0 obj\n`));
    body.forEach(push);
    push(ascii('\nendobj\n'));
  };
  push(ascii('%PDF-1.4\n'));
  push(new Uint8Array([0x25, 0xe2, 0xe3, 0xcf, 0xd3, 0x0a]));
  const pageIds = images.map((_, index) => 3 + index * 3);
  object(1, [ascii('<< /Type /Catalog /Pages 2 0 R >>')]);
  object(2, [ascii(`<< /Type /Pages /Kids [${pageIds.map((id) => `${id} 0 R`).join(' ')}] /Count ${images.length} >>`)]);
  images.forEach((image, index) => {
    const pageId = pageIds[index], contentId = pageId + 1, imageId = pageId + 2;
    const place = placeOnPage(image, page, margin);
    const content = ascii(`q ${num(place.width)} 0 0 ${num(place.height)} ${num(place.x)} ${num(place.y)} cm /Im0 Do Q\n`);
    object(pageId, [ascii(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${num(place.page.width)} ${num(place.page.height)}] `
      + `/Resources << /XObject << /Im0 ${imageId} 0 R >> >> /Contents ${contentId} 0 R >>`)]);
    object(contentId, [ascii(`<< /Length ${content.length} >>\nstream\n`), content, ascii('endstream')]);
    object(imageId, [ascii(`<< /Type /XObject /Subtype /Image /Width ${image.width} /Height ${image.height} /ColorSpace /DeviceRGB `
      + `/BitsPerComponent 8 /Filter /DCTDecode /Length ${image.jpeg.length} >>\nstream\n`), image.jpeg, ascii('\nendstream')]);
  });
  const count = 3 + images.length * 3;
  const xref = length;
  push(ascii(`xref\n0 ${count}\n0000000000 65535 f \n${offsets.slice(1).map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('')}`));
  push(ascii(`trailer\n<< /Size ${count} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`));
  const out = new Uint8Array(length);
  let at = 0;
  for (const part of parts) { out.set(part, at); at += part.length; }
  return out;
}

export function jpeg(canvas: HTMLCanvasElement): Promise<Uint8Array> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) { reject(new Error('The clearance image could not be encoded.')); return; }
      blob.arrayBuffer().then((buffer) => resolve(new Uint8Array(buffer)), reject);
    }, 'image/jpeg', JPEG_QUALITY);
  });
}

/** The rendered clearance sheet (``.ctug-clearance``) as a Legal PDF (application/pdf), ready to save. */
export async function clearancePdf(root: HTMLElement): Promise<Blob> {
  const canvas = await paintReceipt(root);
  const origin = root.getBoundingClientRect();
  const box = contentBox();
  // CSS pixels of the sheet that fit on one page when the sheet is placed at the full content width.
  const pageHeight = (box.height / box.width) * origin.width;
  const breaks = [...root.querySelectorAll<HTMLElement>(BREAK_SELECTOR)].map((element) => element.getBoundingClientRect().bottom - origin.top);
  const scale = canvas.width / origin.width;
  const images: PdfImage[] = [];
  for (const slice of pageSlices(origin.height, pageHeight, breaks)) {
    const top = Math.round(slice.start * scale);
    const height = Math.max(1, Math.min(canvas.height, Math.round(slice.end * scale)) - top);
    const page = document.createElement('canvas');
    page.width = canvas.width;
    page.height = height;
    const ctx = page.getContext('2d');
    if (!ctx) throw new Error('Canvas is unavailable.');
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, page.width, page.height);
    ctx.drawImage(canvas, 0, top, canvas.width, height, 0, 0, canvas.width, height);
    images.push({ jpeg: await jpeg(page), width: page.width, height: page.height });
  }
  const pdf = buildPagedJpegPdf(images);
  return new Blob([pdf.buffer as ArrayBuffer], { type: 'application/pdf' });
}

/** "Clearance-<LAST NAME>-<ID>-<term>-<academic year>.pdf" with only filesystem-safe characters. */
export function clearanceFileName(name: string, idNumber: string, term: string, academicYear: string): string {
  const safe = (value: string) => value.normalize('NFKD').replace(/[^\w.-]+/g, '-').replace(/-+/g, '-').replace(/^-|-$/g, '');
  const family = safe(name.split(',')[0] ?? name) || 'Student';
  return `Clearance-${family}-${safe(idNumber) || 'ID'}-${safe(term)}-Sem-${safe(academicYear) || 'AY'}.pdf`;
}
