/** MT-03 Access Control Management: client visibility only. Django's default-off WORKSPACE_CUSTOM_ROLES_ENABLED,
 * WORKSPACE_CUSTOM_ROLE_MUTATIONS_ENABLED and WORKSPACE_PERMISSION_CATALOGUE_ENABLED switches, the composite
 * Technical Super Admin profile and the exact permission decide every request. */
export const CUSTOM_ROLES_ENABLED: boolean = import.meta.env?.VITE_WORKSPACE_CUSTOM_ROLES_ENABLED === '1';
export const PERMISSION_CATALOGUE_ENABLED: boolean = import.meta.env?.VITE_WORKSPACE_PERMISSION_CATALOGUE_ENABLED === '1';

/** Isolated review mount (config.review_local_urls / review_sandbox_urls), never config.urls. */
export const ACCESS_CONTROL_MANAGEMENT_ROOT = '/api/v1/admin/access-control/';

export const CUSTOM_ROLES_CODE = 'access_control.roles.custom.manage';
export const CATALOGUE_READ_CODE = 'access_control.catalogue.read';

/** The fixed audit reason codes (backend AUDIT_REASON_CODES). Never free text. */
export const AUDIT_REASONS = [
  { code: 'assignment_change', label: 'Assignment change' },
  { code: 'permission_change', label: 'Permission change' },
  { code: 'access_review', label: 'Access review' },
  { code: 'policy_enforcement', label: 'Policy enforcement' },
  { code: 'account_status_change', label: 'Account status change' },
  { code: 'correction', label: 'Correction' },
] as const;
export type AuditReason = typeof AUDIT_REASONS[number]['code'];
export const isAuditReason = (value: unknown): value is AuditReason =>
  typeof value === 'string' && AUDIT_REASONS.some((reason) => reason.code === value);
