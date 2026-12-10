/** WF-07 FIN-04 Record expense and FIN-05 Record revenue form checks (the same rules the server enforces; the server
 * re-checks everything) and the optional supporting-evidence preparation. The file type is checked again by content on
 * the server. */
import { EVIDENCE_MAX_BYTES, EVIDENCE_TYPES, LEDGER_AMOUNT, SOURCE_MAX } from './financialOperationsApi.ts';
import type { EvidenceType, ExpenseCategory, LedgerKind } from './financialOperationsApi.ts';
import { formatPeso } from './financeFormat.ts';
import { toCentavos } from './receiptFormat.ts';

/** ``category`` is used by expenses only and ``source`` by revenue only. */
export type LedgerValues = { category: ExpenseCategory | ''; source?: string; description: string; amount: string; date: string };
export type LedgerField = keyof LedgerValues | 'evidence';
export type LedgerErrors = Partial<Record<LedgerField, string>>;
export const DESCRIPTION_MAX = 300;
const MAX_CENTAVOS = 100_000_000;

/** Today's date in the browser's calendar (yyyy-mm-dd), only to stop obvious future dates; the server decides. */
export function localToday(now = new Date()): string {
  const pad = (value: number) => String(value).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

export const DATE_LABEL: Record<LedgerKind, string> = { expense: 'expense date', revenue: 'date received' };

export function validateLedger(values: LedgerValues, today: string, kind: LedgerKind = 'expense'): LedgerErrors {
  const errors: LedgerErrors = {};
  const dateLabel = DATE_LABEL[kind];
  if (kind === 'expense' && !values.category) errors.category = 'Choose a category.';
  if (kind === 'revenue') {
    const source = (values.source ?? '').trim();
    if (!source) errors.source = 'Enter the source.';
    else if (source.length > SOURCE_MAX) errors.source = `Use at most ${SOURCE_MAX} characters.`;
  }
  const description = values.description.trim();
  if (!description) errors.description = 'Enter a description.';
  else if (description.length > DESCRIPTION_MAX) errors.description = `Use at most ${DESCRIPTION_MAX} characters.`;
  const amount = values.amount.trim();
  if (!amount) errors.amount = 'Enter the amount.';
  else if (!LEDGER_AMOUNT.test(amount)) errors.amount = 'Enter an amount in pesos with up to two decimal places, for example 250 or 250.50.';
  else if (toCentavos(amount) <= 0) errors.amount = 'The amount must be more than ₱0.00.';
  else if (toCentavos(amount) > MAX_CENTAVOS) errors.amount = `Enter an amount of at most ${formatPeso('1000000.00')}.`;
  if (!values.date) errors.date = `Enter the ${dateLabel}.`;
  else if (!/^\d{4}-\d{2}-\d{2}$/.test(values.date)) errors.date = `Enter a valid ${dateLabel}.`;
  else if (values.date > today) errors.date = `The ${dateLabel} cannot be in the future.`;
  return errors;
}

/** The form field a server refusal ("field_code") belongs to, so its message is shown next to that field. */
export function fieldOfReason(reason: string, kind: LedgerKind = 'expense'): LedgerField | null {
  if (reason.startsWith('evidence_')) return 'evidence';
  if (reason.startsWith('source_')) return 'source';
  if (reason.startsWith('amount_')) return 'amount';
  if (reason.startsWith('description_')) return 'description';
  if (reason.startsWith('category_')) return 'category';
  if (reason.startsWith(`${kind}_date_`)) return 'date';
  return null;
}

export interface PreparedEvidence { dataUrl: string; type: EvidenceType; size: number; name: string; resized: boolean }

export class EvidenceError extends Error {}

function readDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => (typeof reader.result === 'string' ? resolve(reader.result) : reject(new EvidenceError('read')));
    reader.onerror = () => reject(new EvidenceError('read'));
    reader.readAsDataURL(blob);
  });
}

/** A photo larger than the limit is redrawn at most 2000 px on its longer side as JPEG (this also drops its
 * metadata). PDFs are never altered. */
async function downscale(file: Blob): Promise<Blob> {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, 2000 / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(16, Math.round(bitmap.width * scale));
  canvas.height = Math.max(16, Math.round(bitmap.height * scale));
  const context = canvas.getContext('2d');
  if (!context) throw new EvidenceError('resize');
  context.fillStyle = '#ffffff';
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  for (const quality of [0.85, 0.7, 0.55]) {
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality));
    if (blob && blob.size <= EVIDENCE_MAX_BYTES) return blob;
  }
  throw new EvidenceError('resize');
}

export async function prepareEvidence(file: File): Promise<PreparedEvidence> {
  let type = EVIDENCE_TYPES[file.type];
  if (!type) throw new EvidenceError('Use a PNG or JPEG image or a PDF document.');
  let blob: Blob = file;
  let resized = false;
  if (file.size > EVIDENCE_MAX_BYTES) {
    if (type === 'pdf') throw new EvidenceError('Use a PDF of at most 2 MB. Save or scan it at a lower resolution, then try again.');
    try {
      blob = await downscale(file);
    } catch {
      throw new EvidenceError('This photo could not be reduced to 2 MB. Choose a smaller image.');
    }
    type = 'jpeg';
    resized = true;
  }
  if (blob.size < 1) throw new EvidenceError('The file is empty. Choose another file.');
  const dataUrl = await readDataUrl(blob);
  const prefix = { png: 'data:image/png;base64,', jpeg: 'data:image/jpeg;base64,', pdf: 'data:application/pdf;base64,' }[type];
  if (!dataUrl.startsWith(prefix)) throw new EvidenceError('Use a PNG or JPEG image or a PDF document.');
  return { dataUrl, type, size: blob.size, name: file.name.slice(0, 120), resized };
}

export function fileSizeText(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
