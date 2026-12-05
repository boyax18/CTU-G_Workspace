/** MT-03 strictly parsed client: Roles, custom-role assignment and the read-only Permission Catalogue.
 * Fail closed: an unexpected response shape is an error, and an uncertain write is reported as outcome_unknown. */
import { ApiError, getJSON, postJSON } from '../../api/client.ts';
import {
  ACCESS_CONTROL_MANAGEMENT_ROOT as ROOT, CUSTOM_ROLES_ENABLED, PERMISSION_CATALOGUE_ENABLED, isAuditReason,
} from './accessControlManagementConfig.ts';
import type { AuditReason } from './accessControlManagementConfig.ts';

export interface ManagedRole {
  role_id: number; role_name: string; description: string | null; is_active: boolean;
  kind: 'system' | 'custom'; protected: boolean; assigned_accounts: number; active_permissions: number; can_rename: boolean;
  /** Inactive custom role that nothing references (no assignment, binding or audit history); absent on older servers. */
  deletable?: boolean;
}
export interface RoleDetailAccount { account_id: number; school_id: string; full_name: string | null; is_active: boolean }
export interface RoleDetailPermission { permission_id: number; permission_code: string; permission_name: string; service_name: string }
export interface RoleDetail extends ManagedRole { accounts: RoleDetailAccount[]; permissions: RoleDetailPermission[]; truncated: boolean }
export interface RoleList { results: ManagedRole[]; can_manage: boolean }
export interface AssignmentRole { role_id: number; role_name: string; is_active: boolean }
export type AssignmentRestriction = 'protected_account' | 'no_base_role';
export interface AssignmentRow {
  account_id: number; school_id: string; full_name: string | null; is_active: boolean; roles: string[];
  custom_roles: AssignmentRole[]; manageable: boolean; restriction: AssignmentRestriction | null;
  /** The signed-in account itself (catalogue v2.7 allows custom roles on the acting account). */
  is_self?: boolean;
}
export interface AssignmentPage { results: AssignmentRow[]; page: number; has_next: boolean }
export type CatalogueProtection = 'governance' | 'blocked' | 'unclassified' | 'ordinary';
export interface CatalogueEntry {
  permission_id: number; permission_code: string; permission_name: string; description: string | null;
  module_name: string; action_name: string; service_code: string; service_name: string; status: 'Active' | 'Inactive';
  roles: string[]; protection: CatalogueProtection; custom_role_eligible: boolean;
  catalogue: { readiness: string; scope: string; grant_protection: string } | null;
  /** The running reviewed delegation policy for this code (configuration, not the viewer's authority). */
  delegation?: CatalogueDelegation;
}
export interface CatalogueDelegation {
  delegable: boolean; roles: string[]; custom_roles: boolean;
  reason: 'service_inactive' | 'governance' | 'blocked' | 'unclassified' | 'not_delegated' | null;
  /** 'ordinary_classification' (catalogue v2.7) or 'per_service' (v2.5/v2.6); absent on older servers. */
  model?: 'ordinary_classification' | 'per_service';
}
export interface CatalogueService { service_code: string; service_name: string; is_active: boolean }
export interface Catalogue { results: CatalogueEntry[]; services: CatalogueService[]; catalogue_version: string | null }

const rec = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);
const id = (v: unknown): v is number => typeof v === 'number' && Number.isInteger(v) && v > 0 && v <= 2_147_483_647;
const count = (v: unknown): v is number => typeof v === 'number' && Number.isInteger(v) && v >= 0 && v <= 10_000_000;
const str = (v: unknown, max: number): v is string => typeof v === 'string' && v.length > 0 && v.length <= max;
const optStr = (v: unknown, max: number) => v === null || str(v, max);
const bool = (v: unknown): v is boolean => typeof v === 'boolean';
const delegation = (v: unknown): v is CatalogueDelegation => rec(v) && bool(v.delegable) && bool(v.custom_roles)
  && Array.isArray(v.roles) && v.roles.length <= 10 && v.roles.every((r: unknown) => str(r, 50))
  && (v.delegable ? v.reason === null
    : ['service_inactive', 'governance', 'blocked', 'unclassified', 'not_delegated'].includes(v.reason as string))
  && (v.model === undefined || v.model === 'ordinary_classification' || v.model === 'per_service')
  && (v.delegable || (v.roles.length === 0 && v.custom_roles === false));
const fail = (): ApiError => new ApiError('Unexpected access control response.', 0, 'invalid_response');
const unknownOutcome = (): ApiError =>
  new ApiError('The outcome is uncertain. Reload before trying again.', 0, 'outcome_unknown', {}, { outcomeUnknown: true });
const off = (): never => { throw new ApiError('Access control management is not active.', 503, 'review_unavailable'); };

export const ROLE_NAME_PATTERN = /^[A-Za-z][A-Za-z0-9 '&()/-]*[A-Za-z0-9)]$/;
/** Mirrors the server rule (the server re-validates): 2-50 ASCII characters, collapsed spaces. */
export function cleanRoleName(raw: string): string | null {
  const name = raw.trim().replace(/\s+/g, ' ');
  return name.length >= 2 && name.length <= 50 && ROLE_NAME_PATTERN.test(name) ? name : null;
}
export function cleanDescription(raw: string): string | null {
  const text = raw.trim().replace(/\s+/g, ' ');
  // eslint-disable-next-line no-control-regex
  return text.length >= 3 && text.length <= 255 && !/[\u0000-\u001f\u007f-\u009f]/.test(text) ? text : null;
}
/** Printable ASCII, at most 50 characters and 5 words (the server's search rule). */
export function cleanSearch(raw: string): string | null {
  const term = raw.trim();
  if (!term) return '';
  return term.length <= 50 && /^[\x20-\x7E]+$/.test(term) && term.split(/\s+/).length <= 5 ? term : null;
}

function parseRole(v: unknown): ManagedRole {
  if (!rec(v) || !id(v.role_id) || !str(v.role_name, 50) || !optStr(v.description, 255) || !bool(v.is_active)
    || !['system', 'custom'].includes(v.kind as string) || !bool(v.protected) || !count(v.assigned_accounts)
    || !count(v.active_permissions) || !bool(v.can_rename) || v.protected !== (v.kind === 'system')
    || (v.deletable !== undefined && (!bool(v.deletable) || (v.deletable && (v.kind !== 'custom' || v.is_active))))) throw fail();
  return v as unknown as ManagedRole;
}

function query(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value) search.set(key, value);
  const text = search.toString();
  return text ? `?${text}` : '';
}

export async function listRoles(filters: { q?: string; status?: 'active' | 'inactive'; kind?: 'system' | 'custom' } = {}): Promise<RoleList> {
  if (!CUSTOM_ROLES_ENABLED) off();
  const q = cleanSearch(filters.q ?? '');
  if (q === null) throw new ApiError('Check the search text.', 400, 'invalid_request');
  const data = await getJSON(`${ROOT}roles/${query({ q, status: filters.status, kind: filters.kind })}`);
  if (!rec(data) || !Array.isArray(data.results) || data.results.length > 1024 || !bool(data.can_manage)) throw fail();
  const seen = new Set<number>();
  const results = data.results.map((v: unknown) => {
    const role = parseRole(v);
    if (seen.has(role.role_id)) throw fail();
    seen.add(role.role_id);
    return role;
  });
  return { results, can_manage: data.can_manage };
}

async function roleWrite(path: string, body: Record<string, unknown>, expectedId?: number): Promise<ManagedRole> {
  if (!CUSTOM_ROLES_ENABLED) off();
  if (!isAuditReason(body.reason)) throw fail();
  const data = await postJSON(path, body);
  try {
    const role = parseRole(data);
    if (role.kind !== 'custom' || (expectedId !== undefined && role.role_id !== expectedId)) throw fail();
    return role;
  } catch { throw unknownOutcome(); }
}

export function createRole(roleName: string, description: string, reason: AuditReason): Promise<ManagedRole> {
  return roleWrite(`${ROOT}roles/`, { role_name: roleName, description, reason });
}

export function updateRole(role: ManagedRole, change: { role_name?: string; description?: string }, reason: AuditReason): Promise<ManagedRole> {
  if (!id(role.role_id)) throw fail();
  return roleWrite(`${ROOT}roles/${role.role_id}/`, {
    ...change, expected_role_name: role.role_name, expected_description: role.description ?? '', reason,
  }, role.role_id);
}

export async function setRoleStatus(role: ManagedRole, active: boolean, reason: AuditReason): Promise<ManagedRole> {
  if (!id(role.role_id) || active === role.is_active) throw fail();
  const result = await roleWrite(`${ROOT}roles/${role.role_id}/status/`, { active, expected_active: role.is_active, reason }, role.role_id);
  if (result.is_active !== active) throw unknownOutcome();
  return result;
}

/** Read only: the role with the accounts holding it and its active permissions. */
export async function getRoleDetail(roleId: number): Promise<RoleDetail> {
  if (!CUSTOM_ROLES_ENABLED) off();
  if (!id(roleId)) throw fail();
  const data = await getJSON(`${ROOT}roles/${roleId}/`);
  const role = parseRole(data);
  if (!rec(data) || role.role_id !== roleId || !Array.isArray(data.accounts) || data.accounts.length > 200
    || !Array.isArray(data.permissions) || data.permissions.length > 200 || !bool(data.truncated)) throw fail();
  for (const a of data.accounts as unknown[]) {
    if (!rec(a) || !id(a.account_id) || !str(a.school_id, 100) || !optStr(a.full_name, 250) || !bool(a.is_active)) throw fail();
  }
  for (const p of data.permissions as unknown[]) {
    if (!rec(p) || !id(p.permission_id) || !str(p.permission_code, 150) || !str(p.permission_name, 100)
      || !str(p.service_name, 100)) throw fail();
  }
  return data as unknown as RoleDetail;
}

/** Deletes an inactive custom role that nothing references; the server refuses otherwise (history is kept). */
export async function deleteRole(role: ManagedRole, reason: AuditReason): Promise<void> {
  if (!CUSTOM_ROLES_ENABLED) off();
  if (!id(role.role_id) || role.kind !== 'custom' || !isAuditReason(reason)) throw fail();
  const data = await postJSON(`${ROOT}roles/${role.role_id}/delete/`, { expected_role_name: role.role_name, reason });
  if (!rec(data) || data.role_id !== role.role_id || data.deleted !== true) throw unknownOutcome();
}

export async function listCustomRoleAssignments(q: string, page: number): Promise<AssignmentPage> {
  if (!CUSTOM_ROLES_ENABLED) off();
  const term = cleanSearch(q);
  if (term === null || !Number.isInteger(page) || page < 1 || page > 10_000) throw new ApiError('Check the search text.', 400, 'invalid_request');
  const data = await getJSON(`${ROOT}custom-role-assignments/${query({ q: term, page: String(page) })}`);
  if (!rec(data) || !Array.isArray(data.results) || data.results.length > 20 || data.page !== page || !bool(data.has_next)) throw fail();
  const seen = new Set<number>();
  const results = data.results.map((v: unknown) => {
    if (!rec(v) || !id(v.account_id) || !str(v.school_id, 100) || !optStr(v.full_name, 250) || !bool(v.is_active)
      || !Array.isArray(v.roles) || v.roles.length > 100 || v.roles.some((r: unknown) => !str(r, 50))
      || !Array.isArray(v.custom_roles) || v.custom_roles.length > 100 || !bool(v.manageable)
      || ![null, 'protected_account', 'no_base_role'].includes(v.restriction as string | null)
      || v.manageable !== (v.restriction === null) || seen.has(v.account_id)) throw fail();
    for (const r of v.custom_roles as unknown[]) {
      if (!rec(r) || !id(r.role_id) || !str(r.role_name, 50) || !bool(r.is_active)) throw fail();
    }
    seen.add(v.account_id);
    return v as unknown as AssignmentRow;
  });
  return { results, page, has_next: data.has_next };
}

export async function changeCustomRole(
  accountId: number, roleId: number, action: 'assign' | 'revoke', reason: AuditReason,
): Promise<void> {
  if (!CUSTOM_ROLES_ENABLED) off();
  if (!id(accountId) || !id(roleId) || !['assign', 'revoke'].includes(action) || !isAuditReason(reason)) throw fail();
  // One POST per confirmation; postJSON never retries a write.
  const data = await postJSON(`${ROOT}custom-role-assignments/${accountId}/${roleId}/${action}/`,
    { expected_present: action === 'revoke', reason });
  if (!rec(data) || data.account_id !== accountId || data.role_id !== roleId || data.assigned !== (action === 'assign')) {
    throw unknownOutcome();
  }
}

export async function getPermissionCatalogue(filters: { q?: string; service?: string; status?: 'active' | 'inactive' } = {}): Promise<Catalogue> {
  if (!PERMISSION_CATALOGUE_ENABLED) off();
  const q = cleanSearch(filters.q ?? '');
  if (q === null) throw new ApiError('Check the search text.', 400, 'invalid_request');
  const data = await getJSON(`${ROOT}permission-catalogue/${query({ q, service: filters.service, status: filters.status })}`);
  if (!rec(data) || !Array.isArray(data.results) || data.results.length > 1024 || !Array.isArray(data.services)
    || data.services.length > 256 || !optStr(data.catalogue_version, 40)) throw fail();
  const seen = new Set<number>();
  const results = data.results.map((v: unknown) => {
    if (!rec(v) || !id(v.permission_id) || !str(v.permission_code, 150) || !str(v.permission_name, 100)
      || !optStr(v.description, 1000) || typeof v.module_name !== 'string' || typeof v.action_name !== 'string'
      || !str(v.service_code, 100) || !str(v.service_name, 100) || !['Active', 'Inactive'].includes(v.status as string)
      || !Array.isArray(v.roles) || v.roles.some((r: unknown) => !str(r, 50))
      || !['governance', 'blocked', 'unclassified', 'ordinary'].includes(v.protection as string) || !bool(v.custom_role_eligible)
      || (v.catalogue !== null && !(rec(v.catalogue) && str(v.catalogue.readiness, 20) && str(v.catalogue.scope, 20)
        && str(v.catalogue.grant_protection, 20)))
      || (v.delegation !== undefined && !delegation(v.delegation))
      || seen.has(v.permission_id)) throw fail();
    seen.add(v.permission_id);
    return v as unknown as CatalogueEntry;
  });
  const services = data.services.map((v: unknown) => {
    if (!rec(v) || !str(v.service_code, 100) || !str(v.service_name, 100) || !bool(v.is_active)) throw fail();
    return v as unknown as CatalogueService;
  });
  return { results, services, catalogue_version: data.catalogue_version as string | null };
}
