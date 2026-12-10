/** WF-07 FIN-01/02 text formatting. Amounts are exact decimal strings and are never parsed into binary floating point. */
import { formatDate } from '../academic/academicStyles.ts';
import type { AccountRef, CollectionState, RecordPaymentAction } from './financialOperationsApi.ts';

/** "4500.00" -> "₱4,500.00"; null (no fee obligation) -> "—". */
export function formatPeso(amount: string | null): string {
  if (amount === null) return '—';
  const [whole, cents = '00'] = amount.split('.');
  return `₱${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}.${cents}`;
}

/** Plain-language reason a metric or action is not available yet, keyed by the server's dependency code. */
export const DEPENDENCY_TEXT: Record<string, string> = {
  'FIN-03': 'Available when cash payment recording is enabled.',
  'FIN-04': 'Available when expense recording is enabled.',
  'FIN-05': 'Available when other revenue recording is enabled.',
  'FIN-03/FIN-04/FIN-05': 'Needs recorded collections, other revenue and expenses.',
  'FIN-04/FIN-05': 'Needs recorded other revenue and expenses.',
  'FIN-03/FIN-05': 'Needs recorded collections and other revenue.',
  'FIN-03/FIN-04': 'Needs recorded collections and expenses.',
};

export function accountName(account: AccountRef): string {
  return account.full_name ?? account.ctug_id;
}

/** One plain sentence describing whether cash collection is available for the semester, and why. */
export function collectionSummary(collection: CollectionState): string {
  const start = formatDate(collection.effective_start_date);
  const source = collection.source === 'treasurer_adjusted' ? 'adjusted start date' : 'official semester start';
  switch (collection.state) {
    case 'open': return `Collection is open since ${start} (${source}).`;
    case 'open_closed_period': return `This semester is closed. Outstanding fees remain collectible (open since ${start}).`;
    case 'scheduled': return `Collection opens on ${start} (${source}).`;
    case 'no_start_date': return 'Collection opens once the semester has a start date or an adjusted start date.';
    case 'archived': return 'This semester is archived. Its financial records are protected from ordinary changes.';
    default: return 'Collection is not available for this semester until enrollment is finalized.';
  }
}

/** Why the Record payment action is not available, in plain language. */
export function recordUnavailableText(action: RecordPaymentAction): string {
  if (action.reason === 'not_authorized') return 'Your current role context cannot record payments or issue receipts.';
  if (action.reason === 'collection_not_open') return 'Recording cash payments is not available: collection is not open for this semester.';
  return `Recording cash payments is not available yet. ${DEPENDENCY_TEXT[action.dependency ?? ''] ?? ''}`.trim();
}

/** A "nice" axis maximum (1, 2 or 5 × 10^k) at or above the largest value. */
export function niceMax(value: number): number {
  if (!(value > 0)) return 1;
  const power = 10 ** Math.floor(Math.log10(value));
  for (const step of [1, 2, 5, 10]) if (step * power >= value) return step * power;
  return 10 * power;
}
