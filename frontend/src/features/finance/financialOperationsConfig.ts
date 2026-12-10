/** WF-07 FIN-01 overview and collection settings, FIN-02 enrolled students: default-off build switches. */
export const FINANCIAL_OVERVIEW_ENABLED =
  import.meta.env?.VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED === '1';
export const FINANCE_ENROLLED_STUDENTS_ENABLED =
  import.meta.env?.VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED === '1';
/** WF-07 FIN-03 cash payments, receipts and transactions; needs the FIN-02 switch as well. */
export const FINANCE_PAYMENTS_ENABLED =
  FINANCE_ENROLLED_STUDENTS_ENABLED && import.meta.env?.VITE_WORKSPACE_FINANCE_PAYMENTS_ENABLED === '1';
/** WF-07 FIN-04 expenses and private supporting evidence; needs the FIN-01 switch as well. */
export const FINANCE_EXPENSES_ENABLED =
  FINANCIAL_OVERVIEW_ENABLED && import.meta.env?.VITE_WORKSPACE_FINANCE_EXPENSES_ENABLED === '1';
/** WF-07 FIN-05 other revenue (separate from fee payments); needs the FIN-01 switch as well. */
export const FINANCE_REVENUE_ENABLED =
  FINANCIAL_OVERVIEW_ENABLED && import.meta.env?.VITE_WORKSPACE_FINANCE_REVENUE_ENABLED === '1';
/** WF-07 FIN-06 corrections (reversals) and the SSG Advisor's redacted transaction summaries; needs the FIN-01 switch.
 * Each reversal kind also needs its ledger's switch (payments, expenses or revenue). */
export const FINANCE_CORRECTIONS_ENABLED =
  FINANCIAL_OVERVIEW_ENABLED && import.meta.env?.VITE_WORKSPACE_FINANCE_CORRECTIONS_ENABLED === '1';
/** WF-07 FIN-07 My organizational fee: the Student's own obligations, payments and receipts (read only); needs the
 * FIN-03 payments switches as well. */
export const FINANCE_STUDENT_FEES_ENABLED =
  FINANCE_PAYMENTS_ENABLED && import.meta.env?.VITE_WORKSPACE_FINANCE_STUDENT_FEES_ENABLED === '1';

/** WF-07 FIN-08 financial reports and PDF exports in the Reports module (read only); needs every FIN-01 to FIN-06
 * switch, because each report reads those ledgers. */
export const FINANCE_REPORTS_ENABLED = FINANCE_PAYMENTS_ENABLED && FINANCE_EXPENSES_ENABLED && FINANCE_REVENUE_ENABLED
  && FINANCE_CORRECTIONS_ENABLED && import.meta.env?.VITE_WORKSPACE_FINANCE_REPORTS_ENABLED === '1';

/** Point-in-time navigation hints the session returns for the selected role context (never authority). */
export interface FinanceNavHints {
  overview: boolean;
  collection_settings: boolean;
  enrolled_students: boolean;
  /** FIN-03 hints: present only while the server's payments switch is on. */
  transactions?: boolean;
  record_payment?: boolean;
  /** FIN-04 hints: present only while the server's expenses switch is on. */
  expenses?: boolean;
  record_expense?: boolean;
  /** FIN-05 hints: present only while the server's revenue switch is on. */
  revenue?: boolean;
  record_revenue?: boolean;
  /** FIN-06 hint: present only while the server's corrections switch is on. */
  monitor_transactions?: boolean;
  /** FIN-07 hints (selected Student context): present only while the server's student-fees switch is on. */
  my_fees?: boolean;
  my_receipts?: boolean;
  /** FIN-08 hint: any report type the selected context may generate (present only while the reports switch is on). */
  reports?: boolean;
}

export const FINANCE_READ_PERMISSION = 'finance.payments.read';
export const FINANCE_MONITOR_PERMISSION = 'finance.monitoring.overview.read';
export const FINANCE_SUMMARY_PERMISSION = 'finance.summary.read';
export const FINANCE_LEDGER_PERMISSION = 'finance.ledger.read';
export const FINANCE_MONITOR_TRANSACTIONS_PERMISSION = 'finance.monitoring.transactions.read';
export const FINANCE_SELF_PAYMENTS_PERMISSION = 'finance.payments.self.read';
export const FINANCE_SELF_RECEIPTS_PERMISSION = 'finance.receipts.self.read';
export const REPORTS_GENERATE_PERMISSION = 'reports.financial.generate';
export const REPORTS_MONITOR_PERMISSION = 'reports.monitoring.financial.read';
