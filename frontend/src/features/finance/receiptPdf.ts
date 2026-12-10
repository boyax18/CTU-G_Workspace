/** WF-07 FIN-03 receipt PDF, built in the browser without a third-party library.
 *
 * The original SSG Finance download captured both receipt copies as one image and placed it on a 216 × 330 mm page
 * with an 8 mm margin. This module does the same: it paints the rendered, unscaled receipt (the printable copy) onto
 * a canvas from its measured layout (backgrounds, borders, each character at its laid-out position, the signature
 * image with its CSS filter), encodes it as JPEG and writes a minimal single-page PDF 1.4 around it. The aspect
 * ratio is preserved (a tall receipt is scaled to fit, never stretched). Building the PDF reads only data the page
 * already holds; it never sends a request, so a failed download cannot create a payment or a receipt. */

export const PAGE_MM = { width: 216, height: 330 } as const;
export const MARGIN_MM = 8;
const PT_PER_MM = 72 / 25.4;
const RENDER_SCALE = 3;
const JPEG_QUALITY = 0.92;

// ---- CSS filter functions (Filter Effects 1, sRGB), so the signature ink matches the on-screen receipt ----------

type Matrix = [number, number, number, number, number, number, number, number, number];
export type FilterStep = { kind: 'matrix'; m: Matrix } | { kind: 'linear'; slope: number; intercept: number };

function amount(raw: string): number {
  const value = raw.trim();
  return value.endsWith('%') ? Number(value.slice(0, -1)) / 100 : Number(value);
}

function angle(raw: string): number {
  const match = /^(-?[\d.]+)(deg|rad|turn|grad)?$/.exec(raw.trim());
  if (!match) return Number.NaN;
  const value = Number(match[1]);
  switch (match[2]) {
    case 'rad': return value;
    case 'turn': return value * 2 * Math.PI;
    case 'grad': return (value * Math.PI) / 200;
    default: return (value * Math.PI) / 180;
  }
}

/** Parses the computed `filter` value into colour steps. Unknown functions make it return null (draw unfiltered). */
export function parseCssFilter(filter: string): FilterStep[] | null {
  if (!filter || filter === 'none') return [];
  const steps: FilterStep[] = [];
  for (const [, name, arg] of filter.matchAll(/([a-z-]+)\(([^)]*)\)/g)) {
    if (name === 'hue-rotate') {
      const a = angle(arg);
      if (!Number.isFinite(a)) return null;
      const c = Math.cos(a), s = Math.sin(a);
      steps.push({ kind: 'matrix', m: [
        0.213 + c * 0.787 - s * 0.213, 0.715 - c * 0.715 - s * 0.715, 0.072 - c * 0.072 + s * 0.928,
        0.213 - c * 0.213 + s * 0.143, 0.715 + c * 0.285 + s * 0.140, 0.072 - c * 0.072 - s * 0.283,
        0.213 - c * 0.213 - s * 0.787, 0.715 - c * 0.715 + s * 0.715, 0.072 + c * 0.928 + s * 0.072] });
      continue;
    }
    const v = amount(arg === '' ? '1' : arg);
    if (!Number.isFinite(v) || v < 0) return null;
    if (name === 'invert') {
      const a = Math.min(v, 1);
      steps.push({ kind: 'linear', slope: 1 - 2 * a, intercept: a });
    } else if (name === 'sepia') {
      const k = 1 - Math.min(v, 1);
      steps.push({ kind: 'matrix', m: [
        0.393 + 0.607 * k, 0.769 - 0.769 * k, 0.189 - 0.189 * k,
        0.349 - 0.349 * k, 0.686 + 0.314 * k, 0.168 - 0.168 * k,
        0.272 - 0.272 * k, 0.534 - 0.534 * k, 0.131 + 0.869 * k] });
    } else if (name === 'saturate') {
      steps.push({ kind: 'matrix', m: [
        0.213 + 0.787 * v, 0.715 - 0.715 * v, 0.072 - 0.072 * v,
        0.213 - 0.213 * v, 0.715 + 0.285 * v, 0.072 - 0.072 * v,
        0.213 - 0.213 * v, 0.715 - 0.715 * v, 0.072 + 0.928 * v] });
    } else if (name === 'grayscale') {
      const k = 1 - Math.min(v, 1);
      steps.push({ kind: 'matrix', m: [
        0.2126 + 0.7874 * k, 0.7152 - 0.7152 * k, 0.0722 - 0.0722 * k,
        0.2126 - 0.2126 * k, 0.7152 + 0.2848 * k, 0.0722 - 0.0722 * k,
        0.2126 - 0.2126 * k, 0.7152 - 0.7152 * k, 0.0722 + 0.9278 * k] });
    } else if (name === 'brightness') {
      steps.push({ kind: 'linear', slope: v, intercept: 0 });
    } else if (name === 'contrast') {
      steps.push({ kind: 'linear', slope: v, intercept: 0.5 - 0.5 * v });
    } else {
      return null;
    }
  }
  return steps;
}

const clamp = (value: number) => (value < 0 ? 0 : value > 1 ? 1 : value);

/** Applies the steps to RGBA bytes in place (alpha unchanged; each step clamps, as a filter chain does). */
export function applyFilterSteps(pixels: Uint8ClampedArray, steps: FilterStep[]): void {
  if (!steps.length) return;
  for (let i = 0; i < pixels.length; i += 4) {
    if (pixels[i + 3] === 0) continue;
    let r = pixels[i] / 255, g = pixels[i + 1] / 255, b = pixels[i + 2] / 255;
    for (const step of steps) {
      if (step.kind === 'linear') {
        r = clamp(r * step.slope + step.intercept); g = clamp(g * step.slope + step.intercept); b = clamp(b * step.slope + step.intercept);
      } else {
        const m = step.m;
        const nr = m[0] * r + m[1] * g + m[2] * b, ng = m[3] * r + m[4] * g + m[5] * b, nb = m[6] * r + m[7] * g + m[8] * b;
        r = clamp(nr); g = clamp(ng); b = clamp(nb);
      }
    }
    pixels[i] = Math.round(r * 255); pixels[i + 1] = Math.round(g * 255); pixels[i + 2] = Math.round(b * 255);
  }
}

// ---- Minimal PDF writer ----------------------------------------------------------------------------------------

const ascii = (text: string) => new TextEncoder().encode(text);
const num = (value: number) => Number(value.toFixed(3)).toString();

/** Placement of the image on the page, in points (PDF origin bottom-left): full content width, top margin. */
export function imagePlacement(pixelWidth: number, pixelHeight: number) {
  const page = { width: PAGE_MM.width * PT_PER_MM, height: PAGE_MM.height * PT_PER_MM };
  const margin = MARGIN_MM * PT_PER_MM;
  const box = { width: page.width - 2 * margin, height: page.height - 2 * margin };
  let width = box.width;
  let height = (pixelHeight * box.width) / pixelWidth;
  if (height > box.height) { height = box.height; width = (pixelWidth * box.height) / pixelHeight; }
  return { page, width, height, x: (page.width - width) / 2, y: page.height - margin - height };
}

/** One 216 × 330 mm page holding one baseline JPEG (DCTDecode, DeviceRGB). */
export function buildJpegPdf(jpeg: Uint8Array, pixelWidth: number, pixelHeight: number): Uint8Array {
  if (!Number.isInteger(pixelWidth) || !Number.isInteger(pixelHeight) || pixelWidth < 1 || pixelHeight < 1
      || jpeg.length < 4 || jpeg[0] !== 0xff || jpeg[1] !== 0xd8) throw new Error('Invalid JPEG image.');
  const place = imagePlacement(pixelWidth, pixelHeight);
  const content = ascii(`q ${num(place.width)} 0 0 ${num(place.height)} ${num(place.x)} ${num(place.y)} cm /Im0 Do Q\n`);
  const parts: Uint8Array[] = [];
  const offsets: number[] = [];
  let length = 0;
  const push = (bytes: Uint8Array) => { parts.push(bytes); length += bytes.length; };
  push(ascii('%PDF-1.4\n'));
  push(new Uint8Array([0x25, 0xe2, 0xe3, 0xcf, 0xd3, 0x0a]));
  const object = (id: number, body: Uint8Array[]) => {
    offsets[id] = length;
    push(ascii(`${id} 0 obj\n`));
    body.forEach(push);
    push(ascii('\nendobj\n'));
  };
  object(1, [ascii('<< /Type /Catalog /Pages 2 0 R >>')]);
  object(2, [ascii('<< /Type /Pages /Kids [3 0 R] /Count 1 >>')]);
  object(3, [ascii(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${num(place.page.width)} ${num(place.page.height)}] `
    + '/Resources << /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>')]);
  object(4, [ascii(`<< /Length ${content.length} >>\nstream\n`), content, ascii('endstream')]);
  object(5, [ascii(`<< /Type /XObject /Subtype /Image /Width ${pixelWidth} /Height ${pixelHeight} /ColorSpace /DeviceRGB `
    + `/BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>\nstream\n`), jpeg, ascii('\nendstream')]);
  const xref = length;
  push(ascii(`xref\n0 6\n0000000000 65535 f \n${offsets.slice(1).map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('')}`));
  push(ascii(`trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`));
  const out = new Uint8Array(length);
  let at = 0;
  for (const part of parts) { out.set(part, at); at += part.length; }
  return out;
}

// ---- DOM painter -------------------------------------------------------------------------------------------------

const SIDES = ['Top', 'Right', 'Bottom', 'Left'] as const;

function visible(color: string): boolean {
  return !!color && color !== 'transparent' && !/rgba\([^)]*,\s*0\)$/.test(color);
}

function paintBorders(ctx: CanvasRenderingContext2D, style: CSSStyleDeclaration, x: number, y: number, w: number, h: number) {
  for (const side of SIDES) {
    const width = parseFloat(style.getPropertyValue(`border-${side.toLowerCase()}-width`));
    const kind = style.getPropertyValue(`border-${side.toLowerCase()}-style`);
    const color = style.getPropertyValue(`border-${side.toLowerCase()}-color`);
    if (!(width > 0) || kind === 'none' || kind === 'hidden' || !visible(color)) continue;
    if (kind === 'dashed' || kind === 'dotted') {
      ctx.save();
      ctx.strokeStyle = color; ctx.lineWidth = width;
      ctx.setLineDash(kind === 'dashed' ? [width * 3, width * 2] : [width, width]);
      ctx.beginPath();
      if (side === 'Top') { ctx.moveTo(x, y + width / 2); ctx.lineTo(x + w, y + width / 2); }
      if (side === 'Bottom') { ctx.moveTo(x, y + h - width / 2); ctx.lineTo(x + w, y + h - width / 2); }
      if (side === 'Left') { ctx.moveTo(x + width / 2, y); ctx.lineTo(x + width / 2, y + h); }
      if (side === 'Right') { ctx.moveTo(x + w - width / 2, y); ctx.lineTo(x + w - width / 2, y + h); }
      ctx.stroke();
      ctx.restore();
      continue;
    }
    ctx.fillStyle = color;
    if (side === 'Top') ctx.fillRect(x, y, w, width);
    if (side === 'Bottom') ctx.fillRect(x, y + h - width, w, width);
    if (side === 'Left') ctx.fillRect(x, y, width, h);
    if (side === 'Right') ctx.fillRect(x + w - width, y, width, h);
  }
}

function paintText(ctx: CanvasRenderingContext2D, root: HTMLElement, origin: DOMRect) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  for (let node = walker.nextNode() as Text | null; node; node = walker.nextNode() as Text | null) {
    const parent = node.parentElement;
    if (!parent) continue;
    const style = getComputedStyle(parent);
    if (style.visibility !== 'visible' || style.display === 'none') continue;
    ctx.font = `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    ctx.fillStyle = style.color;
    ctx.textBaseline = 'alphabetic';
    const upper = style.textTransform === 'uppercase';
    const data = node.data;
    let index = 0;
    for (const char of data) {
      const start = index;
      index += char.length;
      if (/\s/.test(char)) continue;
      range.setStart(node, start);
      range.setEnd(node, index);
      const rect = [...range.getClientRects()].find((r) => r.width > 0 && r.height > 0);
      if (!rect) continue;
      const glyph = upper ? char.toUpperCase() : char;
      const metrics = ctx.measureText(glyph);
      const ascent = metrics.fontBoundingBoxAscent || metrics.actualBoundingBoxAscent;
      const descent = metrics.fontBoundingBoxDescent || metrics.actualBoundingBoxDescent;
      const baseline = rect.top + (rect.height - (ascent + descent)) / 2 + ascent;
      ctx.fillText(glyph, rect.left - origin.left, baseline - origin.top);
    }
  }
  range.detach();
}

async function paintImage(ctx: CanvasRenderingContext2D, image: HTMLImageElement, origin: DOMRect, scale: number) {
  await image.decode().catch(() => undefined);
  if (!image.complete || !image.naturalWidth || !image.naturalHeight) return;
  const rect = image.getBoundingClientRect();
  const k = Math.min(rect.width / image.naturalWidth, rect.height / image.naturalHeight);
  const w = image.naturalWidth * k, h = image.naturalHeight * k;
  const x = rect.left - origin.left + (rect.width - w) / 2, y = rect.top - origin.top + (rect.height - h) / 2;
  const steps = parseCssFilter(getComputedStyle(image).filter);
  const buffer = document.createElement('canvas');
  buffer.width = Math.max(1, Math.round(w * scale));
  buffer.height = Math.max(1, Math.round(h * scale));
  const bctx = buffer.getContext('2d');
  if (!bctx) return;
  bctx.drawImage(image, 0, 0, buffer.width, buffer.height);
  if (steps?.length) {
    const pixels = bctx.getImageData(0, 0, buffer.width, buffer.height);
    applyFilterSteps(pixels.data, steps);
    bctx.putImageData(pixels, 0, 0);
  }
  ctx.drawImage(buffer, x, y, w, h);
}

/** Paints the rendered receipt (both copies and the cut line) onto a white canvas. */
export async function paintReceipt(root: HTMLElement, scale = RENDER_SCALE): Promise<HTMLCanvasElement> {
  await document.fonts?.ready;
  const origin = root.getBoundingClientRect();
  const width = Math.ceil(origin.width), height = Math.ceil(origin.height);
  if (width < 1 || height < 1) throw new Error('The receipt is not rendered.');
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('Canvas is unavailable.');
  ctx.scale(scale, scale);
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, width, height);
  const elements = [root, ...root.querySelectorAll<HTMLElement>('*')];
  for (const element of elements) {
    const style = getComputedStyle(element);
    if (style.display === 'none' || style.visibility !== 'visible') continue;
    const rect = element.getBoundingClientRect();
    if (!rect.width && !rect.height) continue;
    const x = rect.left - origin.left, y = rect.top - origin.top;
    if (visible(style.backgroundColor)) { ctx.fillStyle = style.backgroundColor; ctx.fillRect(x, y, rect.width, rect.height); }
    paintBorders(ctx, style, x, y, rect.width, rect.height);
  }
  paintText(ctx, root, origin);
  for (const image of root.querySelectorAll('img')) await paintImage(ctx, image, origin, scale);
  return canvas;
}

function jpegBytes(canvas: HTMLCanvasElement): Promise<Uint8Array> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) { reject(new Error('The receipt image could not be encoded.')); return; }
      blob.arrayBuffer().then((buffer) => resolve(new Uint8Array(buffer)), reject);
    }, 'image/jpeg', JPEG_QUALITY);
  });
}

/** The receipt as a PDF file (application/pdf), ready to save. */
export async function receiptPdf(root: HTMLElement): Promise<Blob> {
  const canvas = await paintReceipt(root);
  const pdf = buildJpegPdf(await jpegBytes(canvas), canvas.width, canvas.height);
  return new Blob([pdf.buffer as ArrayBuffer], { type: 'application/pdf' });
}

/** Saves a file through a temporary object URL (no server request, no stored copy). */
export function saveBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName;
  link.rel = 'noopener';
  link.style.display = 'none';
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
