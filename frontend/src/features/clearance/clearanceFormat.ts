/** Plain WF-06 Phase 3 formatting helpers shared by the clearance pages (no components). */
import type { RequestRecord, RequirementRow } from './clearanceApi.ts';

export function latestRequest(row: Pick<RequirementRow, 'requests'>): RequestRecord | null {
  return row.requests.length ? row.requests[row.requests.length - 1] : null;
}

export function periodLabel(semester: { label: string; school_year_label: string }): string {
  return `${semester.label}, S.Y. ${semester.school_year_label}`;
}
