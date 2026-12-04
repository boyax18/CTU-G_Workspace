/** MT-03 Role assignments → Custom roles: Technical Super Admin assigns and revokes custom roles with a fixed reason.
 *
 * Eligible targets are approved accounts that hold an active base role. Under catalogue v2.7 that includes School
 * Admin holders and the acting account itself (marked "You"); the server decides eligibility and re-checks the
 * profile, the exact code, the expected state and the role's status inside the lock. Every change ends the target's
 * sessions and is audited. Buttons are hints only; one POST per confirmation, never repeated.
 */
import { useId, useState } from 'react';
import type { FormEvent } from 'react';
import Modal from '../../components/common/Modal.tsx';
import { DataTable, Field, NoticeBlock, Pager, StatusBadge } from '../academic/config/configUi.tsx';
import type { Notice } from '../academic/config/configUi.tsx';
import { compactButton, fieldClass, primaryButton, secondaryButton } from '../academic/academicStyles.ts';
import { changeCustomRole, cleanSearch, listCustomRoleAssignments, listRoles } from './accessControlManagementApi.ts';
import type { AssignmentRestriction, AssignmentRow, ManagedRole } from './accessControlManagementApi.ts';
import { useKeyedLoad } from './useKeyedLoad.ts';
import { ReasonDialog } from './accessControlUi.tsx';
import { accessErrorText } from './accessControlErrors.ts';

const AREA = 'custom role assignment';
const RESTRICTIONS: Record<AssignmentRestriction, string> = {
  protected_account: 'Protected account (School Admin or Technical Super Admin)',
  no_base_role: 'Needs an active Student or Instructor role',
};
type Change = { row: AssignmentRow; role: ManagedRole; action: 'assign' | 'revoke' };

export default function CustomRoleAssignmentsTab() {
  const ids = useId();
  const [draft, setDraft] = useState('');
  const [query, setQuery] = useState('');
  const [searchError, setSearchError] = useState('');
  const [page, setPage] = useState(1);
  const [version, setVersion] = useState(0);
  const [managing, setManaging] = useState<AssignmentRow | null>(null);
  const [change, setChange] = useState<Change | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [paused, setPaused] = useState(false);

  // The account page and the custom roles load together, so the Manage dialog never offers a stale role list.
  const listing = useKeyedLoad(JSON.stringify([query, page, version]),
    () => Promise.all([listCustomRoleAssignments(query, page), listRoles({ kind: 'custom' })]));
  const loaded = listing.loading || listing.error ? null : listing.data;
  const roles = loaded?.[1] ?? null;

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const term = cleanSearch(draft);
    if (term === null) { setSearchError('Use up to 50 letters, digits or punctuation (no accents), in at most 5 words.'); return; }
    setSearchError(''); setNotice(null); setPaused(false); setQuery(term); setPage(1); setVersion((v) => v + 1);
  }

  const data = loaded?.[0] ?? null;
  const canManage = roles?.can_manage === true && !paused;
  const assignable = (row: AssignmentRow) => (roles?.results ?? []).filter((r) => r.is_active || row.custom_roles.some((c) => c.role_id === r.role_id));

  return (
    <div className="space-y-4">
      <p className="dashboard-muted max-w-3xl text-sm">Choose an account to see its roles, then assign or revoke custom roles. A custom role adds only the
        ordinary permissions given to it; it never grants administration or governance authority. Only the Django framework superuser manages
        Technical Super Admin.</p>
      <form role="search" aria-label="Custom role assignments" noValidate onSubmit={search}
        className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
        <Field id={`${ids}-q`} label="Search CTU-G ID or name" error={searchError}>
          <input id={`${ids}-q`} type="search" value={draft} maxLength={50} autoComplete="off" spellCheck={false}
            aria-invalid={searchError ? true : undefined} onChange={(e) => { setDraft(e.target.value); setSearchError(''); }} className={fieldClass} />
        </Field>
        <button type="submit" className={primaryButton} disabled={listing.loading}>Search accounts</button>
      </form>
      <NoticeBlock notice={notice} />
      {listing.loading && <p role="status" className="dashboard-muted text-sm">Loading accounts…</p>}
      {listing.error !== null && (
        <div role="alert" className="dashboard-error-block rounded-xl border p-4 text-sm">
          <p className="font-semibold"><span aria-hidden="true" className="mr-2">!</span>Accounts could not be loaded</p>
          <p className="mt-1">{accessErrorText(listing.error, AREA)}</p>
          <button type="button" className={`${secondaryButton} mt-3`} onClick={() => { setPaused(false); setVersion((v) => v + 1); }}>Try again</button>
        </div>
      )}
      {data && data.results.length === 0 && <p role="status" className="dashboard-muted text-sm">{query ? 'No accounts match this search.' : 'There are no accounts to show.'}</p>}
      {data && data.results.length > 0 && (
        <DataTable caption="Accounts and custom roles" rows={data.results} keyOf={(r) => r.account_id}
          columns={[
            { header: 'CTU-G ID', key: true, cell: (r) => r.school_id },
            { header: 'Full name', cell: (r) => <>{r.full_name ?? 'Name not recorded'}{r.is_self && <span className="dashboard-muted"> (You)</span>}</> },
            { header: 'Assigned roles', cell: (r) => (
              <span className="flex flex-wrap gap-1">
                <span className="dashboard-heading">{r.roles.filter((n) => !r.custom_roles.some((c) => c.role_name === n)).join(', ') || 'None'}</span>
                {r.custom_roles.length > 0 && <span>· Custom: {r.custom_roles.map((c) => `${c.role_name}${c.is_active ? '' : ' (inactive)'}`).join(', ')}</span>}
              </span>) },
            { header: 'Status', cell: (r) => <StatusBadge status={r.is_active ? 'Active' : 'Inactive'} /> },
          ]}
          actions={(r) => r.manageable
            ? <button type="button" className={compactButton} disabled={!canManage || assignable(r).length === 0}
                onClick={() => { setNotice(null); setManaging(r); }}>Manage<span className="sr-only"> custom roles for CTU-G ID {r.school_id}</span></button>
            : <span className="dashboard-muted text-xs">{r.restriction ? RESTRICTIONS[r.restriction] : 'Read only'}</span>} />
      )}
      {data && <Pager label="Accounts" page={page} hasNext={data.has_next} total={data.results.length} onPage={(p) => { setPage(p); setVersion((v) => v + 1); }} />}
      {roles && !roles.can_manage && <p className="dashboard-muted text-xs">Custom role changes are not available to this session or configuration.</p>}
      {roles?.can_manage && roles.results.every((r) => !r.is_active) && <p className="dashboard-muted text-xs">Create or activate a custom role in Roles first.</p>}
      {paused && <p className="dashboard-muted text-xs">Changes are paused until the list reloads.</p>}

      {managing && !change && (
        <Modal open title={`Custom roles for ${managing.full_name ?? managing.school_id}`} onClose={() => setManaging(null)}
          actions={<button type="button" className={secondaryButton} onClick={() => setManaging(null)}>Close</button>}>
          <p className="dashboard-muted text-sm">CTU-G ID {managing.school_id} · Roles: {managing.roles.join(', ') || 'none'}</p>
          <ul className="divide-y" aria-label="Custom roles">
            {assignable(managing).map((role) => {
              const held = managing.custom_roles.some((c) => c.role_id === role.role_id);
              return (
                <li key={role.role_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <span className="min-w-0">
                    <span className="dashboard-heading block text-sm font-semibold">{role.role_name}</span>
                    <span className="dashboard-muted block text-xs">{held ? 'Assigned' : 'Not assigned'}{role.is_active ? '' : ' · Inactive role'}</span>
                  </span>
                  {held
                    ? <button type="button" className={compactButton} onClick={() => setChange({ row: managing, role, action: 'revoke' })}>Revoke<span className="sr-only"> {role.role_name}</span></button>
                    : <button type="button" className={compactButton} disabled={!role.is_active} onClick={() => setChange({ row: managing, role, action: 'assign' })}>Assign<span className="sr-only"> {role.role_name}</span></button>}
                </li>
              );
            })}
          </ul>
        </Modal>
      )}
      {change && (
        <ReasonDialog title={change.action === 'assign' ? `Assign ${change.role.role_name}?` : `Revoke ${change.role.role_name}?`}
          confirmLabel={change.action === 'assign' ? 'Assign role' : 'Revoke role'} busyLabel={change.action === 'assign' ? 'Assigning…' : 'Revoking…'}
          destructive={change.action === 'revoke'} defaultReason="assignment_change" area={AREA}
          onClose={() => setChange(null)}
          confirm={async (reason) => {
            try { await changeCustomRole(change.row.account_id, change.role.role_id, change.action, reason); } catch (error) {
              if (error && typeof error === 'object' && 'outcomeUnknown' in error && error.outcomeUnknown) setPaused(true);
              throw error;
            }
          }}
          onDone={() => {
            const who = change.row.full_name ?? change.row.school_id;
            setChange(null); setManaging(null);
            setPaused(false);
            setNotice({ kind: 'success', text: change.action === 'assign'
              ? `${change.role.role_name} was assigned to ${who}. Their earlier sign-ins have ended.`
              : `${change.role.role_name} was revoked from ${who}. Their earlier sign-ins have ended.` });
            setVersion((v) => v + 1);
          }}>
          <p className="dashboard-heading text-sm">{change.action === 'assign' ? 'Give' : 'Remove'} {change.role.role_name} {change.action === 'assign' ? 'to' : 'from'} {change.row.full_name ?? 'this account'} (CTU-G ID {change.row.school_id})?</p>
          <p className="dashboard-muted text-sm">{change.row.is_self
            ? `This is your own account. You ${change.action === 'assign' ? 'gain only the ordinary permissions given to this role' : 'lose this role’s permissions'}, and you are signed out on every device, including this one.`
            : change.action === 'assign'
              ? 'They gain only the ordinary permissions given to this role. They are signed out on every device and must sign in again.'
              : 'They lose this role’s permissions. Their other roles stay. They are signed out on every device.'}</p>
        </ReasonDialog>
      )}
    </div>
  );
}
