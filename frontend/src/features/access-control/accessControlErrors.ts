/** MT-03 fixed refusal copy; never echoes server text. */
import { ApiError } from '../../api/client.ts';

const CONFLICTS: Record<string, string> = {
  role_exists: 'A role with this name already exists. Role names must be unique, ignoring case, spaces and punctuation.',
  reserved_name: 'This name is reserved for a system or administrative role. Choose another name.',
  state_changed: 'This record changed since it was loaded. Nothing was changed. Reload and try again.',
  not_custom: 'System roles are protected and cannot be changed here.',
  role_inactive: 'This role is inactive. Activate it before assigning it.',
  no_change: 'Nothing to change.',
  role_in_use: 'A role that is assigned or has permissions cannot be renamed. Its description can still be edited.',
  not_eligible: 'This account cannot hold a custom role. It needs an active Student or Instructor role.',
  protected_account: 'School Admin, Technical Super Admin and your own account cannot receive custom roles.',
  role_active: 'Deactivate the role before deleting it.',
  has_history: 'This role has assignments, permissions or audit history, so it is kept. Deactivate it to stop its use.',
};

export function accessErrorText(error: unknown, area = 'access control management'): string {
  if (!(error instanceof ApiError)) return 'The request could not be completed. Reload and try again.';
  if (error.outcomeUnknown || error.code === 'outcome_unknown') return 'We could not confirm the change. Reload to see the current state before trying again.';
  if (error.status === 409) return CONFLICTS[error.reasonCode] ?? 'The change conflicts with the current state. Reload and try again.';
  if (error.status === 401) return 'Your session has ended. Sign in again to continue.';
  if (error.status === 403) return error.code === 'csrf_failed' ? 'Security check failed. Refresh the page and try again.'
    : `This account is not authorized for ${area}.`;
  if (error.status === 404) return 'This record is no longer available. Reload the list.';
  if (error.status === 429) return 'Too many requests. Wait a minute, then try again.';
  if (error.status === 503) return `${area.charAt(0).toUpperCase()}${area.slice(1)} is not available in this configuration.`;
  if (error.status === 400) return 'Check the details and try again.';
  return 'The request could not be completed. Check your connection and try again.';
}
