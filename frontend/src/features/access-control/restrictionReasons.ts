/** MT-03: why the server offers no change for a permission (display only; Django decides every request).
 * The codes come from the role-permission, account Allow and account Deny directories (`restriction`). */
export const RESTRICTION_REASONS = {
  mutations_off: 'Changes are switched off in this configuration.',
  service_inactive: 'The service is inactive.',
  governance: 'Protected governance permission: never changed here.',
  not_delegated: 'Outside the approved delegation scope.',
  reserved_role: 'Protected administration role: read only.',
  inactive_role: 'The role is inactive.',
  own_role: 'You hold this role, so you cannot change its permissions.',
  role_not_eligible: 'Not delegable for this role.',
  custom_boundary: 'Custom roles cannot hold this permission.',
  account_not_eligible: 'This account’s roles are outside the approved delegation scope.',
  appointment_required: 'Needs a valid Treasurer or SSG Advisor appointment.',
  // Catalogue v2.7 ordinary-permission management (classification).
  framework_role: 'Technical Super Admin: changed only by the Django framework superuser.',
  blocked: 'Blocked in the permission catalogue: not available.',
  unclassified: 'Not classified by the permission catalogue: protected.',
  no_authority: 'Your account lacks the management permission.',
} as const;

export type RestrictionReason = keyof typeof RESTRICTION_REASONS;

/** Older servers omit the field; anything else unknown is a malformed response. */
export function isRestrictionField(value: unknown): value is RestrictionReason | null | undefined {
  return value === undefined || value === null
    || (typeof value === 'string' && Object.prototype.hasOwnProperty.call(RESTRICTION_REASONS, value));
}

export function restrictionText(reason: RestrictionReason | null | undefined, fallback = 'Read only'): string {
  return reason ? RESTRICTION_REASONS[reason] : fallback;
}
