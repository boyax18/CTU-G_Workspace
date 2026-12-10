/** Where the receipt viewer reads a receipt and its stored signature: the Treasurer routes (FIN-03), or the Student's
 * own routes (FIN-07), which answer another account's receipt exactly like an unknown one. */
import { getMyReceipt, getMyReceiptSignature, getReceipt, getReceiptSignature } from './financialOperationsApi';
import type { Receipt } from './financialOperationsApi';

export interface ReceiptSource { receipt: (id: number) => Promise<Receipt>; signature: (id: number) => Promise<Blob> }
export const STAFF_RECEIPT_SOURCE: ReceiptSource = { receipt: getReceipt, signature: getReceiptSignature };
export const OWN_RECEIPT_SOURCE: ReceiptSource = { receipt: getMyReceipt, signature: getMyReceiptSignature };
