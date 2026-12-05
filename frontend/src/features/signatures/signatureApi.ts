/** MT-04 strictly parsed client for the caller's OWN signature. No route takes another account's identifier;
 * images are served only to their owner (private, no-store) and never through a public media URL. */
import { ApiError, getJSON, postJSON } from '../../api/client.ts';
import { SIGNATURES_ENABLED, SIGNATURES_ROOT } from './signatureConfig.ts';

export type SignatureSource = 'drawn' | 'uploaded';
export interface SignatureVersion {
  signature_id: number; version: number; source: SignatureSource; is_active: boolean; width: number; height: number;
  byte_size: number; created_at: string | null; deactivated_at: string | null;
}
export interface SignatureOverview { current: SignatureVersion | null; history: SignatureVersion[] }

const rec = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);
const id = (v: unknown): v is number => typeof v === 'number' && Number.isInteger(v) && v > 0 && v <= 2_147_483_647;
const dim = (v: unknown, max: number): v is number => typeof v === 'number' && Number.isInteger(v) && v > 0 && v <= max;
const stamp = (v: unknown) => v === null || (typeof v === 'string' && v.length <= 40 && !Number.isNaN(Date.parse(v)));
const fail = (): ApiError => new ApiError('Unexpected signature response.', 0, 'invalid_response');
const unknownOutcome = (): ApiError =>
  new ApiError('The outcome is uncertain. Reload before trying again.', 0, 'outcome_unknown', {}, { outcomeUnknown: true });
const off = (): never => { throw new ApiError('Signature management is not active.', 503, 'review_unavailable'); };

function parseVersion(v: unknown): SignatureVersion {
  if (!rec(v) || !id(v.signature_id) || !id(v.version) || !['drawn', 'uploaded'].includes(v.source as string)
    || typeof v.is_active !== 'boolean' || !dim(v.width, 1000) || !dim(v.height, 400) || !dim(v.byte_size, 300_000)
    || !stamp(v.created_at) || !stamp(v.deactivated_at) || v.is_active !== (v.deactivated_at === null)) throw fail();
  return v as unknown as SignatureVersion;
}

export async function getMySignature(): Promise<SignatureOverview> {
  if (!SIGNATURES_ENABLED) off();
  const data = await getJSON(`${SIGNATURES_ROOT}me/`);
  if (!rec(data) || !Array.isArray(data.history) || data.history.length > 20) throw fail();
  const history = data.history.map(parseVersion);
  const current = data.current === null ? null : parseVersion(data.current);
  if (new Set(history.map((h) => h.signature_id)).size !== history.length
    || (current !== null && (!current.is_active || !history.some((h) => h.signature_id === current.signature_id)))
    || history.filter((h) => h.is_active).length !== (current ? 1 : 0)) throw fail();
  return { current, history };
}

/** The owner's own version bytes; the browser sends the session cookie (same origin). */
export function signatureImageUrl(signatureId: number): string {
  if (!id(signatureId)) throw fail();
  return `${SIGNATURES_ROOT}me/${signatureId}/image/`;
}

export async function saveSignature(pngDataUrl: string, source: SignatureSource, expectedCurrentId: number | null): Promise<SignatureVersion> {
  if (!SIGNATURES_ENABLED) off();
  if (!pngDataUrl.startsWith('data:image/png;base64,') || pngDataUrl.length > 420_000
    || !['drawn', 'uploaded'].includes(source) || (expectedCurrentId !== null && !id(expectedCurrentId))) throw fail();
  // One POST per confirmation; postJSON never retries a write.
  const data = await postJSON(`${SIGNATURES_ROOT}me/`, { image: pngDataUrl, source, expected_current_id: expectedCurrentId });
  try {
    const saved = parseVersion(data);
    if (!saved.is_active || saved.source !== source) throw fail();
    return saved;
  } catch { throw unknownOutcome(); }
}

export async function deactivateSignature(expectedCurrentId: number): Promise<void> {
  if (!SIGNATURES_ENABLED) off();
  if (!id(expectedCurrentId)) throw fail();
  const data = await postJSON(`${SIGNATURES_ROOT}me/deactivate/`, { expected_current_id: expectedCurrentId });
  if (!rec(data) || data.deactivated !== true || data.signature_id !== expectedCurrentId) throw unknownOutcome();
}
