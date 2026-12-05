/** WF-03.02 role-permission matrix, revised for MT-03 Access Control Management (catalogue v2.7).
 *
 * A searchable role selector, a text filter and service/assignment filters; permissions grouped by service with
 * the human-readable name first and the code second. Manageable (ordinary) permissions are listed by default;
 * protected (governance), blocked and unclassified permissions sit in a separate expandable section. One permission
 * per confirmation with a fixed audit reason (no bulk change); the confirmation shows how many accounts hold the
 * role and asks for an explicit acknowledgement when more than one account is affected. All action hints are
 * server-computed; the server performs the actual authorization again inside guarded writes.
 */
import { useCallback, useEffect, useId, useMemo, useState } from 'react';
import Modal from '../../components/common/Modal.tsx';
import DashboardSearchField from '../../components/dashboard/DashboardSearchField';
import { ApiError } from '../../api/client.ts';
import { Field, SearchableSelect } from '../academic/config/configUi.tsx';
import { badgeClass, fieldClass } from '../academic/academicStyles.ts';
import { getRoleChoices, getRolePermissions, setRolePermission } from './rolePermissionApi.ts';
import type { RoleChoice, PermissionChoice, PermissionDirectory, PermissionProtection } from './rolePermissionApi.ts';
import type { AuditReason } from './accessControlManagementConfig.ts';
import { ReasonSelect } from './accessControlUi.tsx';
import { restrictionText } from './restrictionReasons.ts';

const button = 'dashboard-action dashboard-outline-button';
const primary = 'dashboard-action dashboard-primary-link';
type Pending = { permission: PermissionChoice; action: 'grant' | 'revoke' };
const PROTECTION: Record<PermissionProtection, string> = {
  governance: 'Governance · Protected',
  blocked: 'Blocked · Not available',
  unclassified: 'Unclassified · Protected',
  custom_boundary: 'Not eligible for custom roles',
  restricted: 'Restricted',
};
/** Protected for every role: listed in the separate section, never offered for change. */
const isProtected = (p: PermissionChoice) => p.classification !== undefined
  ? p.classification !== 'ordinary'
  : p.protection === 'governance';
const accounts = (n: number) => `${n} account${n === 1 ? '' : 's'}`;

function message(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.outcomeUnknown || error.code === 'outcome_unknown') return 'Change outcome uncertain. Reload the role permissions before trying again.';
    if (error.status === 409) return 'Permissions changed elsewhere. Reload before continuing.';
    if (error.status === 403) return 'This account is not authorized to manage these permissions.';
    if (error.status === 503) return 'Role-permission management is not available in this configuration.';
    if (error.status === 401) return 'Your session has ended. Sign in again.';
  }
  return 'Unable to load or update role permissions. Check the connection and try again.';
}

const roleLabel = (role: RoleChoice) => `${role.role_name}${role.kind === 'custom' ? ' · Custom' : role.protected ? ' · Protected' : ''}${!role.is_active ? ' · Inactive' : ''}`;

export default function RolePermissionsPanel({ permissions }: { permissions: readonly string[] }) {
  const ids = useId();
  const [roles, setRoles] = useState<RoleChoice[]>([]);
  const [rolesRetry, setRolesRetry] = useState(0);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [directory, setDirectory] = useState<PermissionDirectory | null>(null);
  const [loadingRoles, setLoadingRoles] = useState(true);
  const [loadingPermissions, setLoadingPermissions] = useState(false);
  const [busy, setBusy] = useState(false);
  const [locked, setLocked] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [query, setQuery] = useState('');
  const [service, setService] = useState('');
  const [assignment, setAssignment] = useState<'' | 'assigned' | 'unassigned'>('');
  const [pending, setPending] = useState<Pending | null>(null);
  const [reason, setReason] = useState<AuditReason | ''>('');
  const [reasonError, setReasonError] = useState('');
  const [acknowledged, setAcknowledged] = useState(false);

  const selectRole = useCallback((roleId: number) => {
    setSelectedId(roleId);
    setLoadingPermissions(true);
    setDirectory(null);
    setError('');
    setNotice('');
    setLocked(false);
  }, []);

  useEffect(() => {
    let live = true;
    getRoleChoices().then(items => {
      if (!live) return;
      setRoles(items);
      if (items.length) selectRole(items[0].role_id);
      setLoadingRoles(false);
    }).catch(err => { if (live) { setError(message(err)); setLoadingRoles(false); } });
    return () => { live = false; };
  }, [rolesRetry, selectRole]);

  useEffect(() => {
    if (selectedId === null) return;
    let live = true;
    getRolePermissions(selectedId).then(data => {
      if (live) { setDirectory(data); setLoadingPermissions(false); }
    }).catch(err => { if (live) { setError(message(err)); setLoadingPermissions(false); } });
    return () => { live = false; };
  }, [selectedId]);

  const services = useMemo(() => {
    const found = new Map<string, string>();
    for (const p of directory?.permissions ?? []) found.set(p.service_code, p.service_name ?? p.service_code);
    return [...found].map(([value, label]) => ({ value, label })).sort((a, b) => a.label.localeCompare(b.label));
  }, [directory]);
  const [groups, protectedGroups] = useMemo(() => {
    const term = query.trim().toLocaleLowerCase();
    const shown = (directory?.permissions ?? []).filter(p => (!term ||
      `${p.permission_code} ${p.permission_name} ${p.service_code} ${p.service_name ?? ''}`.toLocaleLowerCase().includes(term))
      && (!service || p.service_code === service)
      && (!assignment || p.assigned === (assignment === 'assigned')));
    const group = (items: PermissionChoice[]) => {
      const grouped = new Map<string, PermissionChoice[]>();
      for (const p of items) grouped.set(p.service_code, [...(grouped.get(p.service_code) ?? []), p]);
      return [...grouped].map(([code, list]) => ({
        code, name: list[0].service_name ?? code,
        items: [...list].sort((a, b) => a.permission_name.localeCompare(b.permission_name)),
      })).sort((a, b) => a.name.localeCompare(b.name));
    };
    return [group(shown.filter(p => !isProtected(p))), group(shown.filter(isProtected))];
  }, [directory, query, service, assignment]);
  const protectedCount = protectedGroups.reduce((n, g) => n + g.items.length, 0);
  const ordinaryModel = directory?.model === 'ordinary_classification';
  const holders = directory?.holder_count ?? null;
  const wide = holders !== null && holders > 1;
  const chosen = roles.find(role => role.role_id === selectedId);
  const assignedCount = directory?.permissions.filter(p => p.assigned).length ?? 0;
  const mayOpen = permissions.includes('access_control.role_permissions.manage');

  async function reload(): Promise<boolean> {
    if (selectedId === null) return false;
    setError(''); setNotice(''); setLoadingPermissions(true); setDirectory(null);
    try {
      setDirectory(await getRolePermissions(selectedId));
      setLocked(false);
      return true;
    } catch (err) {
      setError(message(err));
      setLocked(true);
      return false;
    } finally { setLoadingPermissions(false); }
  }

  function open(next: Pending) {
    setReason(''); setReasonError(''); setAcknowledged(false); setPending(next);
  }

  async function confirm() {
    if (!pending || selectedId === null || busy || locked) return;
    if (!reason) { setReasonError('Choose a reason.'); document.getElementById(`${ids}-reason`)?.focus(); return; }
    if (wide && !acknowledged) { setReasonError(''); document.getElementById(`${ids}-ack`)?.focus(); return; }
    setBusy(true); setError(''); setNotice('');
    const { action, permission } = pending;
    setPending(null);
    try {
      await setRolePermission(selectedId, permission.permission_id, action, permission.assigned, reason);
      // Always refresh rather than guessing the database state after a write.
      if (await reload()) setNotice(`${action === 'grant' ? 'Granted' : 'Revoked'} ${permission.permission_name} (${permission.permission_code}).`);
    } catch (err) {
      setError(message(err));
      setLocked(true);
    } finally { setBusy(false); }
  }

  if (!mayOpen) return <p role="alert" className="dashboard-muted text-sm">Role-permission management is not available to this session.</p>;
  return (
    <div className="space-y-5">
      <section className="dashboard-panel rounded-2xl border p-5 sm:p-6" aria-labelledby="wf0302-heading">
        <h2 id="wf0302-heading" className="dashboard-heading text-lg font-bold">Role permission assignments</h2>
        <p className="dashboard-muted mt-1 text-sm">Review each role’s permissions, grouped by service. Grant or revoke ordinary permissions one at a
          time with a reason; protected permissions are listed separately and cannot be changed here.</p>
        {loadingRoles && <p role="status" className="dashboard-muted mt-4 text-sm">Loading roles…</p>}
        {!loadingRoles && roles.length === 0 && !error && <p className="dashboard-muted mt-4 text-sm">No roles are available.</p>}
        {roles.length > 0 && (
          <div className="mt-4 grid gap-3 md:grid-cols-2" aria-label="Select role">
            <SearchableSelect id={`${ids}-role`} label="Role" value={selectedId === null ? '' : String(selectedId)}
              disabled={busy || loadingPermissions} placeholder="Choose a role"
              options={roles.map(role => ({ value: String(role.role_id), label: roleLabel(role) }))}
              onChange={(value) => {
                const roleId = Number(value);
                if (!value || roleId === selectedId) return;
                setQuery(''); setService(''); setAssignment('');
                selectRole(roleId);
              }} />
          </div>
        )}
      </section>

      {error && <div role="alert" className="dashboard-error-block rounded-xl border p-4 text-sm">
        {error}<button type="button" className={`${button} ml-3`} onClick={selectedId === null ? () => { setError(''); setLoadingRoles(true); setRolesRetry(value => value + 1); } : reload} disabled={busy || loadingRoles}>Reload</button>
      </div>}
      {notice && <p role="status" className="dashboard-success rounded-lg border p-3 text-sm">{notice}</p>}
      {chosen && <section className="dashboard-panel rounded-2xl border p-5 sm:p-6" aria-labelledby="wf0302-selected">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div><h3 id="wf0302-selected" className="dashboard-heading font-semibold">{chosen.role_name}</h3>
            <p className="dashboard-muted text-xs">{assignedCount} assigned permission{assignedCount === 1 ? '' : 's'}
              {holders !== null && <> · {accounts(holders)} hold{holders === 1 ? 's' : ''} this role</>}</p></div>
          <button type="button" className={button} onClick={reload} disabled={busy || loadingPermissions}>Refresh</button>
        </div>
        {chosen.protected && <p className="dashboard-muted mt-3 text-sm">{ordinaryModel
          ? 'Technical Super Admin is managed only through the Django framework superuser procedure, so its permissions are read only here.'
          : 'Protected administration roles are read-only here. School Admin and Technical Super Admin governance bindings cannot be edited through ordinary delegation.'}</p>}
        {chosen.kind === 'custom' && <p className="dashboard-muted mt-3 text-sm">{ordinaryModel
          ? 'Custom role: it may receive any ordinary permission. Protected permissions are never available to custom roles.'
          : 'Custom role: only ordinary permissions that the reviewed catalogue gives Students or Instructors can be granted. Governance and administration permissions are never available.'}</p>}
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          <Field id={`${ids}-filter`} label="Filter permissions">
            <DashboardSearchField id={`${ids}-filter`} value={query} maxLength={100} onChange={e => setQuery(e.target.value)}
              placeholder="Permission code, name, or service" className={fieldClass} />
          </Field>
          <Field id={`${ids}-service`} label="Service">
            <select id={`${ids}-service`} value={service} onChange={e => setService(e.target.value)} className={fieldClass}>
              <option value="">All services</option>
              {services.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
            </select>
          </Field>
          <Field id={`${ids}-assigned`} label="Assignment">
            <select id={`${ids}-assigned`} value={assignment} onChange={e => setAssignment(e.target.value as typeof assignment)} className={fieldClass}>
              <option value="">All</option><option value="assigned">Assigned</option><option value="unassigned">Not assigned</option>
            </select>
          </Field>
        </div>
        {loadingPermissions && <p role="status" className="dashboard-muted mt-4 text-sm">Loading permissions…</p>}
        {directory && groups.map(group => <section key={group.code} className="mt-5" aria-labelledby={`${ids}-svc-${group.code}`}>
          <h4 id={`${ids}-svc-${group.code}`} className="dashboard-eyebrow border-b pb-2">{group.name} <span className="dashboard-muted normal-case">· {group.items.filter(p => p.assigned).length} of {group.items.length} assigned</span></h4>
          <ul aria-label={`${group.name} permissions`} className="divide-y">
            {group.items.map(permission => <li key={permission.permission_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0 flex-1"><p className="dashboard-heading break-words text-sm font-semibold">{permission.permission_name}</p>
                <p className="dashboard-muted break-all font-mono text-xs">{permission.permission_code}</p>
                <p className="mt-1 flex flex-wrap gap-1">
                  <span className={`${badgeClass} ${permission.assigned ? 'dashboard-accent' : 'dashboard-muted border-dashed'}`}>
                    <span aria-hidden="true">{permission.assigned ? '●' : '○'}</span>{permission.assigned ? 'Assigned' : 'Not assigned'}</span>
                  {permission.protection && <span className={`${badgeClass} dashboard-heading`}><span aria-hidden="true">▣</span>{PROTECTION[permission.protection]}</span>}
                  {permission.requires_role === 'Admin' && chosen?.role_name !== 'Admin'
                    && <span className={`${badgeClass} dashboard-muted`}>Works only for School Admin holders</span>}
                </p></div>
              {permission.change_allowed && !locked ? <button type="button" disabled={busy} className={button}
                onClick={() => open({ permission, action: permission.assigned ? 'revoke' : 'grant' })}>
                {permission.assigned ? 'Revoke' : 'Grant'}<span className="sr-only"> {permission.permission_code}</span></button> :
                <span className="dashboard-muted max-w-xs text-right text-xs">{locked ? 'Read only' : restrictionText(permission.restriction)}</span>}
            </li>)}
          </ul>
        </section>)}
        {directory && groups.length === 0 && <p className="dashboard-muted py-6 text-sm">{protectedCount ? 'No matching manageable permissions.' : 'No matching permissions.'}</p>}
        {directory && protectedCount > 0 && <details className="mt-5 rounded-xl border p-4">
          <summary className="dashboard-heading cursor-pointer text-sm font-semibold">Protected and unavailable permissions ({protectedCount})</summary>
          <p className="dashboard-muted mt-2 text-xs">Governance, blocked and unclassified permissions are never granted, revoked or overridden here.</p>
          {protectedGroups.map(group => <section key={group.code} className="mt-4" aria-labelledby={`${ids}-psvc-${group.code}`}>
            <h4 id={`${ids}-psvc-${group.code}`} className="dashboard-eyebrow border-b pb-2">{group.name}</h4>
            <ul aria-label={`${group.name} protected permissions`} className="divide-y">
              {group.items.map(permission => <li key={permission.permission_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0 flex-1"><p className="dashboard-heading break-words text-sm font-semibold">{permission.permission_name}</p>
                  <p className="dashboard-muted break-all font-mono text-xs">{permission.permission_code}</p>
                  <p className="mt-1 flex flex-wrap gap-1">
                    <span className={`${badgeClass} ${permission.assigned ? 'dashboard-accent' : 'dashboard-muted border-dashed'}`}>
                      <span aria-hidden="true">{permission.assigned ? '●' : '○'}</span>{permission.assigned ? 'Assigned' : 'Not assigned'}</span>
                    {permission.protection && <span className={`${badgeClass} dashboard-heading`}><span aria-hidden="true">▣</span>{PROTECTION[permission.protection]}</span>}
                  </p></div>
                <span className="dashboard-muted max-w-xs text-right text-xs">{restrictionText(permission.restriction, 'Protected')}</span>
              </li>)}
            </ul>
          </section>)}
        </details>}
        {locked && <p className="dashboard-muted mt-2 text-sm">Updates are paused until a successful refresh.</p>}
      </section>}
      <Modal open={pending !== null} busy={busy} onClose={() => setPending(null)}
        title={pending?.action === 'grant' ? 'Grant permission?' : 'Revoke permission?'}
        actions={<><button type="button" className="dashboard-action dashboard-tertiary-button" disabled={busy} onClick={() => setPending(null)}>Cancel</button>
          <button type="button" className={primary} disabled={busy || (wide && !acknowledged)} onClick={confirm}>{busy ? 'Saving…' : 'Confirm change'}</button></>}>
        <p className="dashboard-heading break-words text-sm font-semibold">{pending?.permission.permission_name} — {chosen?.role_name}</p>
        <p className="dashboard-muted break-all font-mono text-xs">{pending?.permission.permission_code}</p>
        <p className="dashboard-muted mt-2 text-sm">{holders === null ? 'This change affects every account holding the role.'
          : holders === 0 ? 'No account holds this role yet.' : `This change affects ${accounts(holders)} holding ${chosen?.role_name ?? 'the role'}; their access changes on their next request.`}
          {' '}The server rechecks authorization and records the change and reason in the access audit log.</p>
        {pending?.permission.requires_role === 'Admin' && chosen?.role_name !== 'Admin' && <p className="dashboard-muted mt-2 text-sm">
          The Accounts service also requires the School Admin role: this permission works only for holders of this role who
          also hold School Admin.</p>}
        {wide && <label className="dashboard-heading mt-3 flex items-start gap-2 text-sm">
          <input id={`${ids}-ack`} type="checkbox" className="mt-1" checked={acknowledged} disabled={busy}
            onChange={e => setAcknowledged(e.target.checked)} />
          <span>I understand this changes access for {accounts(holders ?? 0)}.</span>
        </label>}
        <div className="mt-3"><ReasonSelect id={`${ids}-reason`} value={reason} disabled={busy} error={reasonError}
          onChange={(value) => { setReason(value); setReasonError(''); }} /></div>
      </Modal>
    </div>
  );
}
