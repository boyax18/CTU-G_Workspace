/** MT-04 client-side preparation: every signature is re-encoded as a plain PNG on a canvas, so no file metadata
 * (EXIF, text, colour profiles) ever leaves the browser, and the preview shows exactly what will be stored.
 * The server still validates format, size, dimensions and ink; these steps only help the image pass. */
import { MAX_UPLOAD_BYTES, SIGNATURE_LIMITS as L } from './signatureConfig.ts';

export type PrepareProblem = 'type' | 'too_large_file' | 'unreadable' | 'too_small' | 'empty' | 'too_large';
export class SignaturePrepareError extends Error {
  problem: PrepareProblem;
  constructor(problem: PrepareProblem) { super(problem); this.name = 'SignaturePrepareError'; this.problem = problem; }
}

const PADDING = 8;
const INK_ALPHA = 64;
const LIGHT = 225; // pixels lighter than this become transparent paper in uploads

/** Ink bounding box of RGBA pixels (alpha ≥ 64 and dark enough), or null when there is no ink. */
function inkBox(data: Uint8ClampedArray, width: number, height: number) {
  let left = width, top = height, right = -1, bottom = -1;
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const i = (y * width + x) * 4;
      if (data[i + 3] >= INK_ALPHA && data[i] * 299 + data[i + 1] * 587 + data[i + 2] * 114 <= 200_000) {
        if (x < left) left = x;
        if (x > right) right = x;
        if (y < top) top = y;
        if (y > bottom) bottom = y;
      }
    }
  }
  return right < 0 ? null : { left, top, right, bottom };
}

function context(canvas: HTMLCanvasElement) {
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) throw new SignaturePrepareError('unreadable');
  return ctx;
}

/** Crop to the ink with padding, fit inside the limits (never upscaling past them) and encode as PNG. */
function encode(source: HTMLCanvasElement): string {
  const ctx = context(source);
  const pixels = ctx.getImageData(0, 0, source.width, source.height);
  const box = inkBox(pixels.data, source.width, source.height);
  if (!box) throw new SignaturePrepareError('empty');
  const cropW = box.right - box.left + 1 + PADDING * 2;
  const cropH = box.bottom - box.top + 1 + PADDING * 2;
  let scale = Math.min(1, L.maxWidth / cropW, L.maxHeight / cropH);
  for (let attempt = 0; attempt < 6; attempt += 1) {
    const width = Math.max(L.minWidth, Math.round(cropW * scale));
    const height = Math.max(L.minHeight, Math.round(cropH * scale));
    const out = document.createElement('canvas');
    out.width = Math.min(width, L.maxWidth);
    out.height = Math.min(height, L.maxHeight);
    const octx = context(out);
    const drawW = Math.round(cropW * scale);
    const drawH = Math.round(cropH * scale);
    // Center when the minimum size adds room; the paper stays transparent.
    octx.drawImage(source, box.left - PADDING, box.top - PADDING, cropW, cropH,
      Math.round((out.width - drawW) / 2), Math.round((out.height - drawH) / 2), drawW, drawH);
    const url = out.toDataURL('image/png');
    if ((url.length - 'data:image/png;base64,'.length) * 0.75 <= L.maxBytes) return url;
    scale *= 0.75;
  }
  throw new SignaturePrepareError('too_large');
}

/** A drawing from the signature pad (transparent paper, dark ink). */
export function prepareDrawing(canvas: HTMLCanvasElement): string {
  return encode(canvas);
}

/** A PNG or JPEG upload: decoded by the browser, light paper made transparent, re-encoded as PNG. */
export async function prepareUpload(file: File): Promise<string> {
  if (!['image/png', 'image/jpeg'].includes(file.type)) throw new SignaturePrepareError('type');
  if (file.size > MAX_UPLOAD_BYTES) throw new SignaturePrepareError('too_large_file');
  let bitmap: ImageBitmap;
  try { bitmap = await createImageBitmap(file); } catch { throw new SignaturePrepareError('unreadable'); }
  try {
    if (bitmap.width < L.minWidth || bitmap.height < L.minHeight) throw new SignaturePrepareError('too_small');
    // Work at most twice the stored size: enough detail, bounded memory.
    const scale = Math.min(1, (L.maxWidth * 2) / bitmap.width, (L.maxHeight * 2) / bitmap.height);
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const ctx = context(canvas);
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height);
    const d = pixels.data;
    for (let i = 0; i < d.length; i += 4) {
      if ((d[i] * 299 + d[i + 1] * 587 + d[i + 2] * 114) / 1000 >= LIGHT) d[i + 3] = 0;
    }
    ctx.putImageData(pixels, 0, 0);
    return encode(canvas);
  } finally {
    bitmap.close();
  }
}

export function prepareProblemText(problem: PrepareProblem): string {
  switch (problem) {
    case 'type': return 'Choose a PNG or JPEG image.';
    case 'too_large_file': return 'Choose an image of at most 5 MB.';
    case 'unreadable': return 'The image could not be read. Choose another file.';
    case 'too_small': return `The image must be at least ${L.minWidth} × ${L.minHeight} pixels.`;
    case 'empty': return 'No signature was found. Draw or upload a dark signature on a light background.';
    case 'too_large': return 'The signature image is too detailed to store. Use a simpler image on a plain background.';
  }
}
