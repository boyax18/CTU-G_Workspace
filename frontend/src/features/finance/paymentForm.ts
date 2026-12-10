/** WF-07 FIN-03 Record payment form checks (the same rules the server enforces; the server re-checks everything).
 * The receipt number is only checked, never generated, suggested or changed: it is sent as typed (trimmed). */
import { AMOUNT, RECEIPT_NUMBER, RECEIPT_NUMBER_MAX } from './financialOperationsApi.ts';
import { formatPeso } from './financeFormat.ts';
import { fromCentavos, toCentavos } from './receiptFormat.ts';

export type PaymentValues = { amount: string; receiptNumber: string; sign: boolean };
export type PaymentErrors = Partial<Record<'amount' | 'receiptNumber', string>>;

export function validatePayment(values: PaymentValues, balance: string): PaymentErrors {
  const errors: PaymentErrors = {};
  const amount = values.amount.trim();
  if (!amount) errors.amount = 'Enter the cash amount received.';
  else if (!AMOUNT.test(amount)) errors.amount = 'Enter an amount in pesos with up to two decimal places, for example 250 or 250.50.';
  else if (toCentavos(amount) <= 0) errors.amount = 'The amount must be more than ₱0.00.';
  else if (toCentavos(amount) > toCentavos(balance)) {
    errors.amount = `The amount is more than the student's balance of ${formatPeso(balance)}. Overpayment is not allowed.`;
  }
  const number = values.receiptNumber.trim();
  if (!number) errors.receiptNumber = 'Enter the receipt code or number.';
  else if (number.length > RECEIPT_NUMBER_MAX) errors.receiptNumber = `Use at most ${RECEIPT_NUMBER_MAX} characters.`;
  else if (!RECEIPT_NUMBER.test(number)) {
    errors.receiptNumber = 'Use letters and digits, optionally separated by single hyphens, slashes or periods.';
  }
  return errors;
}

/** "250" -> "250.00": the exact decimal the server will store. */
export function normalizedAmount(amount: string): string {
  return fromCentavos(toCentavos(amount.trim()));
}
