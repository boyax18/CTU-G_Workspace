/** Browser-session client for CTU-G Workspace. No tokens or passwords are stored. */
import { ApiError, postJSON } from '../../api/client.ts';
import type { FinanceNavHints } from '../finance/financialOperationsConfig.ts';
import type { ClearanceNavHints } from '../clearance/clearanceConfig.ts';

export interface WorkspaceRoleOption { role_id: number; role_name: string }
export interface WorkspaceRoleContext {
  enabled: true;
  active_role_id: number | null;
  choices: WorkspaceRoleOption[];
}

export interface AuthenticatedWorkspaceSession {
  authenticated: true;
  account: {
    school_id: string;
    roles: string[];
  };
  /** UI hints only. The backend must authorize every protected operation. */
  permissions: string[];
  can_configure_signatories?: true;
  /** WF-07 FIN-01/02 navigation hints for the selected role context (never authority). */
  finance?: FinanceNavHints;
  /** WF-06 Phase 3 navigation hints for the selected role context (never authority). */
  clearance?: ClearanceNavHints;
  /** Optional: returned only by the isolated D-113 backend when enabled. */
  role_context?: WorkspaceRoleContext;
}

export type WorkspaceSession = AuthenticatedWorkspaceSession | { authenticated: false };

function parseFinanceHints(value: unknown): FinanceNavHints | undefined {
  if (value === undefined) return undefined;
  const base = ['overview', 'collection_settings', 'enrolled_students'] as const;
  // Optional groups, each present only while its server switch is on: all of a group's keys or none.
  const groups = [['transactions', 'record_payment'], ['expenses', 'record_expense'], ['revenue', 'record_revenue'],
    ['monitor_transactions'], ['my_fees', 'my_receipts'], ['reports']] as const;
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new ApiError('The server returned an unexpected session response.', 0, 'invalid_session');
  }
  const row = value as Record<string, unknown>;
  const keys: string[] = [...base];
  for (const group of groups) if (Object.hasOwn(row, group[0])) keys.push(...group);
  if (Object.keys(row).length !== keys.length || !keys.every((key) => typeof row[key] === 'boolean')) {
    throw new ApiError('The server returned an unexpected session response.', 0, 'invalid_session');
  }
  const hints: FinanceNavHints = { overview: row.overview === true, collection_settings: row.collection_settings === true,
    enrolled_students: row.enrolled_students === true };
  for (const key of keys.slice(base.length)) (hints as unknown as Record<string, boolean>)[key] = row[key] === true;
  return hints;
}

/** Each key appears only while its server switch is on; the object is absent when no hint is true. */
function parseClearanceHints(value: unknown): ClearanceNavHints | undefined {
  if (value === undefined) return undefined;
  const allowed = ['my_clearance', 'reviews', 'monitoring'];
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new ApiError('The server returned an unexpected session response.', 0, 'invalid_session');
  }
  const row = value as Record<string, unknown>;
  const keys = Object.keys(row);
  if (!keys.length || !keys.every((key) => allowed.includes(key) && typeof row[key] === 'boolean')) {
    throw new ApiError('The server returned an unexpected session response.', 0, 'invalid_session');
  }
  return Object.fromEntries(keys.map((key) => [key, row[key] === true])) as ClearanceNavHints;
}

function parseSession(value: unknown): WorkspaceSession {
  if (!value || typeof value !== 'object') {
    throw new ApiError('The server returned an unexpected session response.', 0, 'invalid_session');
  }
  const body = value as Record<string, unknown>;
  if (body.authenticated === false) return { authenticated: false };
  if (body.authenticated !== true || !body.account || typeof body.account !== 'object') {
    throw new ApiError('The server returned an unexpected session response.', 0, 'invalid_session');
  }
  const account = body.account as Record<string, unknown>;
  if (
    typeof account.school_id !== 'string' ||
    !Array.isArray(account.roles) ||
    !account.roles.every((role) => typeof role === 'string') ||
    !Array.isArray(body.permissions) ||
    !body.permissions.every((code) => typeof code === 'string')
  ) {
    throw new ApiError('The server returned an unexpected session response.', 0, 'invalid_session');
  }
  let roleContext: WorkspaceRoleContext | undefined;
  if (body.role_context !== undefined) {
    const value = body.role_context;
    if (!value || typeof value !== 'object' || Array.isArray(value)) {
      throw new ApiError('Invalid role-context response.', 0, 'invalid_session');
    }
    const role = value as Record<string, unknown>;
    const roleId = (n: unknown): n is number =>
      typeof n === 'number' && Number.isSafeInteger(n) && n > 0;
    if (role.enabled !== true || (role.active_role_id !== null && !roleId(role.active_role_id))
        || !Array.isArray(role.choices) || !role.choices.every((choice) => {
          if (!choice || typeof choice !== 'object') return false;
          const item = choice as Record<string, unknown>;
          return roleId(item.role_id) && typeof item.role_name === 'string';
        })) {
      throw new ApiError('Invalid role-context response.', 0, 'invalid_session');
    }
    roleContext = role as unknown as WorkspaceRoleContext;
  }
  const finance = roleContext ? parseFinanceHints(body.finance) : undefined;
  const clearance = roleContext ? parseClearanceHints(body.clearance) : undefined;
  return {
    authenticated: true,
    account: { school_id: account.school_id, roles: account.roles },
    permissions: body.permissions as string[],
    ...(roleContext ? { role_context: roleContext } : {}),
    ...(roleContext && body.can_configure_signatories === true ? { can_configure_signatories: true as const } : {}),
    ...(finance ? { finance } : {}),
    ...(clearance ? { clearance } : {}),
  };
}

export async function loginWorkspace(schoolId: string, password: string): Promise<AuthenticatedWorkspaceSession> {
  const result = parseSession(await postJSON('/api/v1/auth/login/', {
    school_id: schoolId.trim(),
    password,
  }));
  if (!result.authenticated) {
    throw new ApiError('Unable to sign in with these credentials.', 401, 'invalid_credentials');
  }
  return result;
}

export async function getWorkspaceSession(): Promise<WorkspaceSession> {
  try {
    const response = await fetch('/api/v1/auth/session/', {
      method: 'GET', credentials: 'same-origin', cache: 'no-store',
      headers: { Accept: 'application/json' }, signal: AbortSignal.timeout(15_000),
    });
    if (!response.ok) {
      throw new ApiError('Unable to verify your session. Please try again.', response.status, 'session_unavailable');
    }
    return parseSession(await response.json());
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError('Unable to verify your session. Check your connection and try again.', 0, 'session_unavailable');
  }
}

export async function logoutWorkspace(): Promise<void> {
  const result = await postJSON('/api/v1/auth/logout/', {});
  if (!result || typeof result !== 'object' || (result as Record<string, unknown>).authenticated !== false) {
    throw new ApiError('Could not confirm sign-out. Please try again.', 0, 'logout_unconfirmed');
  }
}

/** D-113: atomic server-side selector. Never locally merge permissions. */
export async function switchWorkspaceRole(roleId: number): Promise<AuthenticatedWorkspaceSession> {
  if (!Number.isSafeInteger(roleId) || roleId <= 0) {
    throw new ApiError('Select an assigned role.', 400, 'invalid_request');
  }
  const result = parseSession(await postJSON('/api/v1/auth/role-context/', { role_id: roleId }));
  if (!result.authenticated || !result.role_context || result.role_context.active_role_id !== roleId) {
    throw new ApiError('Could not verify the selected role.', 0, 'invalid_session');
  }
  return result;
}
