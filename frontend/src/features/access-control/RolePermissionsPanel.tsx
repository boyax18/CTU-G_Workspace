/** WF-03.02 role-permission matrix, revised for MT-03 Access Control Management.
 *
 * A searchable role selector and a service selector; permissions grouped by service with an assignment indicator
 * and a protection marker (Governance, Custom-role boundary, Restricted). One permission per confirmation with a
 * fixed audit reason: there is no bulk change. All action hints are server-computed; the server performs the
 * actual authorization again inside guarded writes (governance codes stay protected, and a custom role may hold
 * only the ordinary permissions the catalogue binds to Student or Instructor).
 */
import { useCallback, useEffect, useId, useMemo, useState } from 'react';
import Modal from '../../components/common/Modal.tsx';
import { ApiError } from '../../api/client.ts';
import { Field, SearchableSelect } from '../academic/config/configUi.tsx';
import { badgeClass, fieldClass } from '../academic/academicStyles.ts';
import { getRoleChoices, getRolePermissions, setRolePermission } from './rolePermissionApi.ts';
import type { RoleChoice, PermissionChoice, PermissionDirectory, PermissionProtection } from './rolePermissionApi.ts';
import type { AuditReason } from './accessControlManagementConfig.ts';
import { ReasonSelect } from './accessControlUi.tsx';

const button = 'dashboard-outline-button min-h-11 rounded-lg border px-3 py-2 text-sm font-medium disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]';
const primary = 'dashboard-primary-link min-h-11 rounded-lg px-3 py-2 text-sm font-semibold disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]';
type Pending = { permission: PermissionChoice; action: 'grant' | 'revoke' };
const PROTECTION: Record<PermissionProtection, string> = {
  governance: 'Governance · Protected',
  custom_boundary: 'Not eligible for custom roles',
  restricted: 'Restricted',
};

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
  const groups = useMemo(() => {
    const term = query.trim().toLocaleLowerCase();
    const shown = (directory?.permissions ?? []).filter(p => (!term ||
      `${p.permission_code} ${p.permission_name} ${p.service_code} ${p.service_name ?? ''}`.toLocaleLowerCase().includes(term))
      && (!service || p.service_code === service)
      && (!assignment || p.assigned === (assignment === 'assigned')));
    const grouped = new Map<string, PermissionChoice[]>();
    for (const p of shown) grouped.set(p.service_code, [...(grouped.get(p.service_code) ?? []), p]);
    return [...grouped].map(([code, items]) => ({ code, name: items[0].service_name ?? code, items }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [directory, query, service, assignment]);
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
    setReason(''); setReasonError(''); setPending(next);
  }

  async function confirm() {
    if (!pending || selectedId === null || busy || locked) return;
    if (!reason) { setReasonError('Choose a reason.'); document.getElementById(`${ids}-reason`)?.focus(); return; }
    setBusy(true); setError(''); setNotice('');
    const { action, permission } = pending;
    setPending(null);
    try {
      await setRolePermission(selectedId, permission.permission_id, action, permission.assigned, reason);
      // Always refresh rather than guessing the database state after a write.
      if (await reload()) setNotice(`${action === 'grant' ? 'Granted' : 'Revoked'} ${permission.permission_code}.`);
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
        <p className="dashboard-muted mt-1 text-sm">Review the stored permissions for each role, grouped by service. Only independently authorized,
          non-governance assignments can be changed, one at a time. A custom role may receive only eligible ordinary permissions.</p>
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
            <p className="dashboard-muted text-xs">{assignedCount} assigned permissions · Changes require approved delegation and backend authorization.</p></div>
          <button type="button" className={button} onClick={reload} disabled={busy || loadingPermissions}>Refresh</button>
        </div>
        {chosen.protected && <p className="dashboard-muted mt-3 text-sm">Protected administration roles are read-only here. School Admin and Technical Super Admin governance bindings cannot be edited through ordinary delegation.</p>}
        {chosen.kind === 'custom' && <p className="dashboard-muted mt-3 text-sm">Custom role: only ordinary permissions that the reviewed catalogue gives Students or Instructors can be granted. Governance and administration permissions are never available.</p>}
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          <Field id={`${ids}-filter`} label="Filter permissions">
            <input id={`${ids}-filter`} type="search" value={query} maxLength={100} onChange={e => setQuery(e.target.value)}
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
              <div className="min-w-0 flex-1"><p className="dashboard-heading break-all text-sm font-semibold">{permission.permission_code}</p>
                <p className="dashboard-muted text-xs">{permission.permission_name}</p>
                <p className="mt-1 flex flex-wrap gap-1">
                  <span className={`${badgeClass} ${permission.assigned ? 'dashboard-accent' : 'dashboard-muted border-dashed'}`}>
                    <span aria-hidden="true">{permission.assigned ? '●' : '○'}</span>{permission.assigned ? 'Assigned' : 'Not assigned'}</span>
                  {permission.protection && <span className={`${badgeClass} dashboard-heading`}><span aria-hidden="true">▣</span>{PROTECTION[permission.protection]}</span>}
                </p></div>
              {permission.change_allowed && !locked ? <button type="button" disabled={busy} className={button}
                onClick={() => open({ permission, action: permission.assigned ? 'revoke' : 'grant' })}>
                {permission.assigned ? 'Revoke' : 'Grant'}<span className="sr-only"> {permission.permission_code}</span></button> :
                <span className="dashboard-muted text-xs">Read only</span>}
            </li>)}
          </ul>
        </section>)}
        {directory && groups.length === 0 && <p className="dashboard-muted py-6 text-sm">No matching permissions.</p>}
        {locked && <p className="dashboard-muted mt-2 text-sm">Updates are paused until a successful refresh.</p>}
      </section>}
      <Modal open={pending !== null} busy={busy} onClose={() => setPending(null)}
        title={pending?.action === 'grant' ? 'Grant permission?' : 'Revoke permission?'}
        actions={<><button type="button" className={button} disabled={busy} onClick={() => setPending(null)}>Cancel</button>
          <button type="button" className={primary} disabled={busy} onClick={confirm}>{busy ? 'Saving…' : 'Confirm change'}</button></>}>
        <p className="dashboard-heading break-all text-sm">{pending?.permission.permission_code} — {chosen?.role_name}</p>
        <p className="dashboard-muted mt-2 text-sm">This change affects accounts holding the role. The server will recheck authorization and record the change and reason in the access audit log.</p>
        <div className="mt-3"><ReasonSelect id={`${ids}-reason`} value={reason} disabled={busy} error={reasonError}
          onChange={(value) => { setReason(value); setReasonError(''); }} /></div>
      </Modal>
    </div>
  );
}
