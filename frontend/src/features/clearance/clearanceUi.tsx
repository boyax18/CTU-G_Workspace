/** Shared WF-06 Phase 3 presentation: requirement state badges (never colour alone), requirement labels and the
 * read-only requirement table used by My clearance and Clearance monitoring. */
import type { ReactNode } from 'react';
import { badgeClass, formatDateTime } from '../academic/academicStyles';
import { REASON_TEXT } from './clearanceApi';
import type { DisplayState, RequirementRow } from './clearanceApi';
import { latestRequest } from './clearanceFormat';

const STATE: Record<DisplayState, { mark: string; tone: string; label: string }> = {
  Signed: { mark: '●', tone: 'dashboard-accent', label: 'Signed' },
  Pending: { mark: '◐', tone: 'dashboard-heading', label: 'Pending' },
  Available: { mark: '○', tone: 'dashboard-heading', label: 'Available' },
  Rejected: { mark: '!', tone: 'dashboard-error', label: 'Rejected' },
  Locked: { mark: '■', tone: 'dashboard-muted border-dashed', label: 'Locked' },
  Superseded: { mark: '▣', tone: 'dashboard-muted border-dashed', label: 'Superseded' },
  Legacy: { mark: '▣', tone: 'dashboard-muted border-dashed', label: 'Legacy record' },
};

export function StateBadge({ state }: { state: DisplayState }) {
  const item = STATE[state];
  return <span className={`${badgeClass} ${item.tone}`}><span aria-hidden="true">{item.mark}</span>{item.label}</span>;
}

export function ClearanceStatusBadge({ status }: { status: 'Uncleared' | 'Cleared' }) {
  return status === 'Cleared'
    ? <span className={`${badgeClass} dashboard-accent`}><span aria-hidden="true">✓</span>Cleared</span>
    : <span className={`${badgeClass} dashboard-heading`}><span aria-hidden="true">◐</span>In progress</span>;
}

export function RequirementName({ row }: { row: Pick<RequirementRow, 'label' | 'subject'> }) {
  if (row.subject) {
    return <><span className="type-code">{row.subject.code}</span> {row.subject.title}
      {row.subject.mis_code && <span className="dashboard-muted block text-xs">MIS code <span className="type-code">{row.subject.mis_code}</span></span>}</>;
  }
  return <>{row.label ?? 'Requirement'}</>;
}

/** What the row's state means now: the signed time, a rejection's remarks or why it is locked. */
export function RequirementNote({ row }: { row: RequirementRow }) {
  const last = latestRequest(row);
  if (row.state === 'Signed') {
    return <>{row.signed_at ? <>Signed <time dateTime={row.signed_at}>{formatDateTime(row.signed_at)}</time></> : 'Signed'}
      {row.method === 'automatic' && ' · applied automatically with consent'}</>;
  }
  if (row.state === 'Rejected' && last?.remarks) {
    return <>Rejected{last.decided_at && <> <time dateTime={last.decided_at}>{formatDateTime(last.decided_at)}</time></>}:{' '}
      <span className="dashboard-heading">“{last.remarks}”</span></>;
  }
  if (row.state === 'Pending' && last?.submitted_at) {
    return <>Requested <time dateTime={last.submitted_at}>{formatDateTime(last.submitted_at)}</time>
      {last.origin === 'automatic' && ' · created automatically'}</>;
  }
  if (row.reason) return <>{REASON_TEXT[row.reason] ?? 'Not available yet.'}</>;
  if (row.state === 'Available') return <>Ready to request.</>;
  return null;
}

export function RequirementTable({ caption, rows, people = false, actions }: {
  caption: string; rows: RequirementRow[]; people?: boolean; actions?: (row: RequirementRow) => ReactNode;
}) {
  return <div className="dashboard-table-scroll relative overflow-x-auto" role="region" aria-label={`${caption} records`} tabIndex={0}>
    <table className="dashboard-record-table w-full min-w-[640px] text-left text-sm">
      <caption className="sr-only">{caption}</caption>
      <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
        <th scope="col" className="px-2 py-3">Requirement</th>
        <th scope="col" className="px-2 py-3">{people ? 'Signed by / assigned' : 'Signatory'}</th>
        <th scope="col" className="px-2 py-3">Status</th>
        <th scope="col" className="px-2 py-3">Details</th>
        {actions && <th scope="col" className="px-2 py-3 text-right">Actions</th>}
      </tr></thead>
      <tbody>{rows.map((row) => <tr key={row.requirement_id} className="border-b align-top last:border-0">
        <th scope="row" className="dashboard-heading px-2 py-3 font-semibold">
          <RequirementName row={row} />
          {row.subject && <span className="dashboard-muted block text-xs font-normal">{row.label}</span>}
        </th>
        <td className="dashboard-muted px-2 py-3">
          {row.signatory ?? 'Not assigned yet'}
          {people && row.assigned !== undefined && row.assigned !== row.signatory && <span className="block text-xs">Assigned now: {row.assigned ?? 'none'}</span>}
          {people && row.evidence && <span className="block text-xs">
            {row.evidence.method === 'automatic' ? 'Automatic (consented)' : 'Approved'}{row.evidence.role ? ` as ${row.evidence.role}` : ''}
            {row.evidence.signature_version ? ` · signature v${row.evidence.signature_version}` : ''}</span>}
        </td>
        <td className="px-2 py-3"><StateBadge state={row.state} /></td>
        <td className="dashboard-muted px-2 py-3 text-xs"><RequirementNote row={row} />
          {people && row.requests.length > 0 && <ol className="mt-1 space-y-0.5" aria-label="Request history">
            {row.requests.map((request) => <li key={request.request_id}>
              Attempt {request.attempt}: {request.status}{request.decided_by ? ` by ${request.decided_by}` : ''}
              {request.remarks ? ` · “${request.remarks}”` : ''}</li>)}
          </ol>}
        </td>
        {actions && <td className="px-2 py-3"><div className="flex flex-wrap justify-end gap-2">{actions(row)}</div></td>}
      </tr>)}</tbody>
    </table>
  </div>;
}

export function Figure({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) {
  return <div className="min-w-0 rounded-xl border p-3">
    <dt className="dashboard-muted text-sm">{label}</dt>
    <dd className="dashboard-heading type-statistic mt-1">{value}</dd>
    {note && <dd className="dashboard-muted mt-1 text-xs">{note}</dd>}
  </div>;
}
