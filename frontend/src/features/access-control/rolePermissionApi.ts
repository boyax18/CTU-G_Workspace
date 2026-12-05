/** WF-03.02 isolated role-permission directory & confirmed single-change requests. */
import { ApiError, getJSON, postJSON } from '../../api/client.ts';
import { ROLE_PERMISSION_API_ROOT, ROLE_PERMISSION_MANAGEMENT_ENABLED } from './rolePermissionConfig.ts';
import { isAuditReason } from './accessControlManagementConfig.ts';
import type { AuditReason } from './accessControlManagementConfig.ts';
import { isRestrictionField } from './restrictionReasons.ts';
import type { RestrictionReason } from './restrictionReasons.ts';

/** MT-03 adds kind (system/custom), service_name, description and protection; older servers omit them. */
export interface RoleChoice { role_id: number; role_name: string; is_active: boolean; protected: boolean; kind?: 'system' | 'custom' }
export type PermissionProtection = 'governance' | 'blocked' | 'unclassified' | 'custom_boundary' | 'restricted';
/** Catalogue v2.7 management class; legacy servers report only governance/ordinary (or omit it). */
export type PermissionClassification = 'ordinary' | 'governance' | 'blocked' | 'unclassified';
const PROTECTIONS: readonly string[] = ['governance', 'blocked', 'unclassified', 'custom_boundary', 'restricted'];
const CLASSIFICATIONS: readonly string[] = ['ordinary', 'governance', 'blocked', 'unclassified'];
export interface PermissionChoice {
  permission_id: number;
  permission_code: string;
  permission_name: string;
  service_code: string;
  service_name?: string;
  description?: string | null;
  assigned: boolean;
  change_allowed: boolean;
  protection?: PermissionProtection | null;
  classification?: PermissionClassification;
  /** A service's own rule also requires this role (display only): e.g. the Accounts services require School Admin. */
  requires_role?: 'Admin' | null;
  /** Why no change is offered (server-computed display hint); absent on older servers. */
  restriction?: RestrictionReason | null;
}
export interface PermissionDirectory {
  role_id: number; role_name: string; permissions: PermissionChoice[];
  /** Accounts holding the role (whose access a role-wide change affects); null on older servers. */
  holder_count: number | null;
  model: 'ordinary_classification' | 'per_service' | null;
}

const record = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value);
const id = (x: unknown): x is number => typeof x === 'number' && Number.isInteger(x) && x > 0 && x <= 2_147_483_647;
const str = (x: unknown, max: number): x is string => typeof x === 'string' && x.length > 0 && x.length <= max;
const fail = (): ApiError => new ApiError('Unexpected role permission response.', 0, 'invalid_response');
const off = (): never => { throw new ApiError('Role-permission management is not active.', 503, 'review_unavailable'); };

export async function getRoleChoices(): Promise<RoleChoice[]> {
  if (!ROLE_PERMISSION_MANAGEMENT_ENABLED) off();
  const payload = await getJSON(`${ROLE_PERMISSION_API_ROOT}roles/`);
  if (!record(payload) || !Array.isArray(payload.roles) || payload.roles.length > 128) throw fail();
  const seen = new Set<number>();
  const result: RoleChoice[] = [];
  for (const value of payload.roles) {
    if (!record(value) || !id(value.role_id) || !str(value.role_name, 50)
      || typeof value.is_active !== 'boolean' || typeof value.protected !== 'boolean'
      || (value.kind !== undefined && value.kind !== 'system' && value.kind !== 'custom')
      || seen.has(value.role_id)) throw fail();
    seen.add(value.role_id);
    result.push(value as unknown as RoleChoice);
  }
  return result;
}

export async function getRolePermissions(roleId: number): Promise<PermissionDirectory> {
  if (!ROLE_PERMISSION_MANAGEMENT_ENABLED) off();
  if (!id(roleId)) throw fail();
  const payload = await getJSON(`${ROLE_PERMISSION_API_ROOT}roles/${roleId}/permissions/`);
  if (!record(payload) || payload.role_id !== roleId || !str(payload.role_name, 50)
    || !Array.isArray(payload.permissions) || payload.permissions.length > 1024
    || (payload.holder_count !== undefined && !(typeof payload.holder_count === 'number'
      && Number.isInteger(payload.holder_count) && payload.holder_count >= 0 && payload.holder_count <= 10_000_000))
    || (payload.model !== undefined && payload.model !== 'ordinary_classification' && payload.model !== 'per_service')) throw fail();
  const seen = new Set<number>();
  const permissions: PermissionChoice[] = [];
  for (const value of payload.permissions) {
    if (!record(value) || !id(value.permission_id) || !str(value.permission_code, 150)
      || !str(value.permission_name, 100) || !str(value.service_code, 100)
      || typeof value.assigned !== 'boolean' || typeof value.change_allowed !== 'boolean'
      || (value.service_name !== undefined && !str(value.service_name, 100))
      || (value.description !== undefined && value.description !== null && !str(value.description, 1000))
      || (value.protection !== undefined && value.protection !== null && !PROTECTIONS.includes(value.protection as string))
      || (value.classification !== undefined && !CLASSIFICATIONS.includes(value.classification as string))
      || (value.requires_role !== undefined && value.requires_role !== null && value.requires_role !== 'Admin')
      || !isRestrictionField(value.restriction)
      || seen.has(value.permission_id)) throw fail();
    seen.add(value.permission_id);
    permissions.push(value as unknown as PermissionChoice);
  }
  return { role_id: roleId, role_name: payload.role_name as string, permissions,
    holder_count: typeof payload.holder_count === 'number' ? payload.holder_count : null,
    model: payload.model === 'ordinary_classification' || payload.model === 'per_service' ? payload.model : null };
}

export async function setRolePermission(
  roleId: number, permissionId: number, action: 'grant' | 'revoke', expectedActive: boolean, reason?: AuditReason,
): Promise<void> {
  if (!ROLE_PERMISSION_MANAGEMENT_ENABLED) off();
  if (!id(roleId) || !id(permissionId) || typeof expectedActive !== 'boolean'
    || !['grant', 'revoke'].includes(action) || expectedActive !== (action === 'revoke')
    || (reason !== undefined && !isAuditReason(reason))) throw fail();
  // postJSON enforces CSRF and does not retry uncertain writes. MT-03: the fixed audit reason travels with the change.
  const data = await postJSON(`${ROLE_PERMISSION_API_ROOT}roles/${roleId}/permissions/${permissionId}/${action}/`,
    reason === undefined ? { expected_active: expectedActive } : { expected_active: expectedActive, reason });
  if (!record(data) || data.role_id !== roleId || data.permission_id !== permissionId
    || data.active !== (action === 'grant') || typeof data.changed !== 'boolean') {
    throw new ApiError('Change outcome unknown; reload before trying again.', 0, 'outcome_unknown');
  }
}
