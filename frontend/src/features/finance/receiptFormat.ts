/** WF-07 FIN-03 receipt text, exactly as the original SSG Finance Treasurer receipt printed it. Pure functions. */

/** "2026-12-08" -> "12/08/26" (the original en-PH 2-digit month/day/year). */
export function receiptDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return iso;
  return `${match[2]}/${match[3]}/${match[1].slice(2)}`;
}

/** "1500.00" -> "₱ 1500.00" (two decimals, no grouping, as the original printed it). */
export function receiptAmount(amount: string): string {
  return `₱ ${amount}`;
}

/** The original download name: NAME_ReceiptNo.pdf with unsafe characters removed or replaced. */
export function receiptFileName(name: string, receiptNumber: string): string {
  const student = name.replace(/[^\w\s-]+/g, '').trim().replace(/\s+/g, '_') || 'Student';
  const number = receiptNumber.replace(/[^\w-]+/g, '-').replace(/^-+|-+$/g, '') || 'receipt';
  return `${student}_${number}.pdf`;
}

/** Whole centavos for an exact amount string ("12.5" -> 1250). Amounts are at most 100000.00, so this is exact. */
export function toCentavos(amount: string): number {
  const [whole, fraction = ''] = amount.split('.');
  return Number(whole) * 100 + Number((fraction + '00').slice(0, 2));
}

/** Centavos back to the server's exact decimal form (1250 -> "12.50"). */
export function fromCentavos(centavos: number): string {
  const sign = centavos < 0 ? '-' : '';
  const value = Math.abs(centavos);
  return `${sign}${Math.trunc(value / 100)}.${String(value % 100).padStart(2, '0')}`;
}
