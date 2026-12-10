/** WF-06 Phase 3 (CL-03 to CL-08): client visibility only. Each default-off build switch matches a default-off Django
 * switch (WORKSPACE_CLEARANCE_*_ENABLED); Django decides every request from the selected role context and the exact
 * permission codes. A session hint (ClearanceNavHints) only decides which pages and actions appear. */
import { SIGNATURES_ENABLED } from '../signatures/signatureConfig.ts';

/** CL-03 My clearance and CL-05 Request clearance (the Student's own record). */
export const CLEARANCE_STUDENT_ENABLED: boolean = import.meta.env?.VITE_WORKSPACE_CLEARANCE_STUDENT_ENABLED === '1';
/** CL-04 consent to automatic Student and Treasurer signatures (managed in My signature; needs MT-04 as well). */
export const CLEARANCE_AUTOMATIC_SIGNING_ENABLED: boolean =
  SIGNATURES_ENABLED && import.meta.env?.VITE_WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED === '1';
/** CL-06/07 Clearance reviews (Subject, Departmental and Advisory signatories, Department Chairperson final). */
export const CLEARANCE_REVIEWS_ENABLED: boolean = import.meta.env?.VITE_WORKSPACE_CLEARANCE_REVIEWS_ENABLED === '1';
/** CL-08 Clearance monitoring (School Admin, read only). */
export const CLEARANCE_MONITORING_ENABLED: boolean = import.meta.env?.VITE_WORKSPACE_CLEARANCE_MONITORING_ENABLED === '1';

export const CLEARANCE_ROOT = '/api/v1/clearance/';
export const CLEARANCE_SELF_READ = 'clearance.requests.self.read';
export const CLEARANCE_ASSIGNED_READ = 'clearance.requests.assigned.read';
export const CLEARANCE_PROGRESS_READ = 'clearance.progress.read';
export const CLEARANCE_SUBJECT_SIGN = 'clearance.subject_requests.sign';

/** Point-in-time hints the session returns for the selected role context; each key only while its switch is on. */
export interface ClearanceNavHints {
  my_clearance?: boolean;
  reviews?: boolean;
  monitoring?: boolean;
}
