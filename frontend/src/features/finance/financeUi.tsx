/** Shared WF-07 FIN-01/02 presentation components (plain text helpers live in financeFormat.ts). */
import { badgeClass } from '../academic/academicStyles';
import type { SettlementStatus, Validity } from './financialOperationsApi';

const SETTLEMENT: Record<SettlementStatus | 'missing_obligation', { mark: string; label: string; tone: string }> = {
  Paid: { mark: '●', label: 'Paid', tone: 'dashboard-accent' },
  Partial: { mark: '◐', label: 'Partial', tone: 'dashboard-heading' },
  Unpaid: { mark: '○', label: 'Unpaid', tone: 'dashboard-muted border-dashed' },
  missing_obligation: { mark: '!', label: 'No fee obligation', tone: 'dashboard-error' },
};

export function SettlementBadge({ status, zeroFee = false }: { status: SettlementStatus | 'missing_obligation'; zeroFee?: boolean }) {
  const item = SETTLEMENT[status];
  return <span className={`${badgeClass} ${item.tone}`}>
    <span aria-hidden="true">{item.mark}</span>{zeroFee && status === 'Paid' ? 'Paid · no fee' : item.label}
  </span>;
}

/** FIN-06: a reversed transaction stays listed and is named as reversed (never colour alone). */
export function ValidityBadge({ validity }: { validity: Validity }) {
  return validity === 'valid'
    ? <span className={`${badgeClass} dashboard-heading`}><span aria-hidden="true">✓</span>Valid</span>
    : <span className={`${badgeClass} dashboard-muted border-dashed`}><span aria-hidden="true">↺</span>Reversed</span>;
}
