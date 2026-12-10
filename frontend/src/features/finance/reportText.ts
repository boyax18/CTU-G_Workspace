/** WF-07 FIN-08 report text helpers shared by the report paper, the viewer and the PDF file name: exact peso strings
 * (never binary floating point), the academic period and the filters line printed in every report header. */
import { formatDate } from '../academic/academicStyles.ts';
import type { Report } from './financialReportsApi.ts';

/** "-1234.50" -> "−₱1,234.50" (exact string formatting; never binary floating point). */
export function reportPeso(amount: string | null): string {
  if (amount === null) return '—';
  const negative = amount.startsWith('-');
  const [whole, part = '00'] = amount.replace('-', '').split('.');
  return `${negative ? '−' : ''}₱${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}.${part}`;
}

export function periodText(report: Report): string {
  const { scope } = report;
  if (scope.kind === 'semester' && scope.semester) return `${scope.semester.label}, S.Y. ${scope.semester.school_year_label}`;
  if (scope.kind === 'school_year' && scope.school_year) return `S.Y. ${scope.school_year.label} (all semesters)`;
  return 'All academic periods';
}

export const STATUS_TEXT: Record<string, string> = {
  unpaid: 'Unpaid', partial: 'Partial', paid: 'Paid', missing: 'No fee obligation',
  Unpaid: 'Unpaid', Partial: 'Partial', Paid: 'Paid', missing_obligation: 'No fee obligation',
};
export const KIND_TEXT: Record<string, string> = {
  all: 'All transactions', payments: 'Organizational fee payments', expenses: 'Expenses', revenue: 'Other revenue',
  payment: 'Fee payment', expense: 'Expense',
};

export function filterLines(report: Report): string[] {
  const f = report.filters;
  const lines = [f.date_from || f.date_to
    ? `Dates: ${f.date_from ? formatDate(f.date_from) : 'start of records'} to ${f.date_to ? formatDate(f.date_to) : 'generation'}`
    : 'Dates: all activity in the period'];
  if (f.kind) lines.push(`Transactions: ${KIND_TEXT[f.kind]}`);
  if (f.course) lines.push(`Course: ${f.course}`);
  if (f.section) lines.push(`Class section: ${f.section}`);
  if (f.status) lines.push(`Payment status: ${STATUS_TEXT[f.status]}`);
  if (f.category_label) lines.push(`Category: ${f.category_label}`);
  if (f.student) lines.push(`Student: ${f.student.full_name ?? f.student.ctug_id} (${f.student.ctug_id})`);
  return lines;
}
