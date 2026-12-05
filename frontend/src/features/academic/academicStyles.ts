/** Dashboard class strings (docs/design/COMPONENTS.md §2, §3) shared by the WF-11.01 views. */
export const ring = 'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]';
export const primaryButton = 'dashboard-action dashboard-primary-link';
export const secondaryButton = 'dashboard-action dashboard-outline-button';
export const compactButton = 'dashboard-action dashboard-outline-button';
export const destructiveButton = 'dashboard-action dashboard-destructive-button';
export const fieldClass = 'dashboard-panel dashboard-field w-full';
export const badgeClass = 'dashboard-status-label whitespace-nowrap';

const DATE_FORMAT = new Intl.DateTimeFormat('en-PH', { dateStyle: 'medium', timeZone: 'UTC' });
const DATE_TIME_FORMAT = new Intl.DateTimeFormat('en-PH', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Manila' });

export function formatDate(value: string | null): string {
  return value ? DATE_FORMAT.format(new Date(`${value}T00:00:00Z`)) : 'Not set';
}

export function formatDateTime(value: string): string {
  const moment = new Date(value);
  return Number.isNaN(moment.getTime()) ? 'Not recorded' : DATE_TIME_FORMAT.format(moment);
}
