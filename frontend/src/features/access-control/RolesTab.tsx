/** MT-03 Roles: the system roles and Technical Super Admin custom roles (create, view, edit, activate, deactivate,
 * and delete an unused custom role).
 *
 * A custom role starts with no permissions; its name is unique ignoring case, spaces and punctuation, and it can be
 * renamed only while nothing references it. Delete is offered only for an inactive custom role that nothing
 * references, audit history included (the server reports `deletable`); any other role is kept and deactivated
 * instead, and the View dialog explains why. Controls appear only when the server reports `can_manage`; Django
 * re-checks the composite Technical Super Admin profile, the exact access_control.roles.custom.manage code and every
 * rule inside the lock, and audits each change with its reason.
 */
import { useEffect, useId, useState } from 'react';
import type { FormEvent } from 'react';
import Modal from '../../components/common/Modal.tsx';
import { DataTable, DetailsDialog, Field, NoticeBlock, StatusBadge } from '../academic/config/configUi.tsx';
import type { Notice } from '../academic/config/configUi.tsx';
import { useDebounced } from '../academic/config/configHooks.ts';
import { badgeClass, compactButton, fieldClass, primaryButton, secondaryButton } from '../academic/academicStyles.ts';
import {
  cleanDescription, cleanRoleName, cleanSearch, createRole, deleteRole, getRoleDetail, listRoles, setRoleStatus, updateRole,
} from './accessControlManagementApi.ts';
import type { ManagedRole, RoleDetail } from './accessControlManagementApi.ts';
import { useKeyedLoad } from './useKeyedLoad.ts';
import { ReasonDialog } from './accessControlUi.tsx';
import { accessErrorText } from './accessControlErrors.ts';

type Dialog = { kind: 'create' } | { kind: 'edit'; role: ManagedRole } | { kind: 'status'; role: ManagedRole }
  | { kind: 'view'; role: ManagedRole } | { kind: 'delete'; role: ManagedRole } | null;

const NAME_HINT = '2 to 50 letters, digits, spaces or \' & ( ) / -, starting with a letter. Must differ from every other role.';
const AREA = 'role management';

function KindBadge({ role }: { role: ManagedRole }) {
  return role.kind === 'system'
    ? <span className={`${badgeClass} dashboard-heading`}><span aria-hidden="true">▣</span>System · Protected</span>
    : <span className={`${badgeClass} dashboard-accent`}><span aria-hidden="true">●</span>Custom</span>;
}

export default function RolesTab() {
  const ids = useId();
  const [draft, setDraft] = useState('');
  const [status, setStatus] = useState<'' | 'active' | 'inactive'>('');
  const [kind, setKind] = useState<'' | 'system' | 'custom'>('');
  const [version, setVersion] = useState(0);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const q = useDebounced(draft);
  const searchProblem = cleanSearch(draft) === null ? 'Use up to 50 letters, digits or punctuation (no accents), in at most 5 words.' : '';

  const term = cleanSearch(q);
  const listing = useKeyedLoad(term === null ? null : JSON.stringify([term, status, kind, version]),
    () => listRoles({ q: term ?? '', status: status || undefined, kind: kind || undefined }));
  const data = listing.error ? null : listing.data;
  const canManage = data?.can_manage === true;
  const done = (text: string) => { setDialog(null); setNotice({ kind: 'success', text }); setVersion((v) => v + 1); };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="dashboard-muted max-w-2xl text-sm">System roles keep their names; manage their ordinary permissions in Role permissions. A custom
          role starts with no permissions. An unused custom role can be deleted; a role with assignments, permissions or audit history is kept and can be deactivated.</p>
        {canManage && <button type="button" className={primaryButton} onClick={() => { setNotice(null); setDialog({ kind: 'create' }); }}>Create custom role</button>}
      </div>
      <NoticeBlock notice={notice} />
      <div className="grid gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
        <Field id={`${ids}-q`} label="Search roles" error={searchProblem}>
          <input id={`${ids}-q`} type="search" value={draft} maxLength={50} autoComplete="off" placeholder="Role name or description"
            aria-invalid={searchProblem ? true : undefined} onChange={(e) => setDraft(e.target.value)} className={fieldClass} />
        </Field>
        <Field id={`${ids}-status`} label="Status">
          <select id={`${ids}-status`} value={status} onChange={(e) => setStatus(e.target.value as typeof status)} className={fieldClass}>
            <option value="">All statuses</option><option value="active">Active</option><option value="inactive">Inactive</option>
          </select>
        </Field>
        <Field id={`${ids}-kind`} label="Type">
          <select id={`${ids}-kind`} value={kind} onChange={(e) => setKind(e.target.value as typeof kind)} className={fieldClass}>
            <option value="">All types</option><option value="system">System</option><option value="custom">Custom</option>
          </select>
        </Field>
      </div>
      {listing.loading && !data && <p role="status" className="dashboard-muted text-sm">Loading roles…</p>}
      {listing.error !== null && (
        <div role="alert" className="dashboard-error-block rounded-xl border p-4 text-sm">
          <p className="font-semibold"><span aria-hidden="true" className="mr-2">!</span>Roles could not be loaded</p>
          <p className="mt-1">{accessErrorText(listing.error, AREA)}</p>
          <button type="button" className={`${secondaryButton} mt-3`} onClick={() => setVersion((v) => v + 1)}>Try again</button>
        </div>
      )}
      {data && data.results.length === 0 && <p role="status" className="dashboard-muted text-sm">No roles match these filters.</p>}
      {data && data.results.length > 0 && (
        <DataTable caption="Roles" dimmed={listing.loading} rows={data.results} keyOf={(r) => r.role_id}
          columns={[
            { header: 'Role name', key: true, cell: (r) => r.role_name },
            { header: 'Description', cell: (r) => r.description ?? '—' },
            { header: 'Type', cell: (r) => <KindBadge role={r} /> },
            { header: 'Status', cell: (r) => <StatusBadge status={r.is_active ? 'Active' : 'Inactive'} /> },
            { header: 'Assigned accounts', cell: (r) => <span className="tabular-nums">{r.assigned_accounts}</span> },
            { header: 'Active permissions', cell: (r) => <span className="tabular-nums">{r.active_permissions}</span> },
          ]}
          actions={(r) => <>
            <button type="button" className={compactButton} onClick={() => setDialog({ kind: 'view', role: r })}>
              View<span className="sr-only"> {r.role_name}</span></button>
            {canManage && r.kind === 'custom' && <>
              <button type="button" className={compactButton} onClick={() => { setNotice(null); setDialog({ kind: 'edit', role: r }); }}>
                Edit<span className="sr-only"> {r.role_name}</span></button>
              <button type="button" className={compactButton} onClick={() => { setNotice(null); setDialog({ kind: 'status', role: r }); }}>
                {r.is_active ? 'Deactivate' : 'Activate'}<span className="sr-only"> {r.role_name}</span></button>
              {r.deletable === true && <button type="button" className={compactButton} onClick={() => { setNotice(null); setDialog({ kind: 'delete', role: r }); }}>
                Delete<span className="sr-only"> {r.role_name}</span></button>}
            </>}
          </>} />
      )}
      {data && <p className="dashboard-muted text-xs">{data.results.length} role{data.results.length === 1 ? '' : 's'}</p>}

      {dialog?.kind === 'view' && <RoleView role={dialog.role} onClose={() => setDialog(null)} />}
      {dialog?.kind === 'delete' && (
        <ReasonDialog title={`Delete ${dialog.role.role_name}?`} confirmLabel="Delete role" busyLabel="Deleting…" destructive area={AREA}
          defaultReason="correction" onClose={() => setDialog(null)}
          confirm={async (reason) => { await deleteRole(dialog.role, reason); }}
          onDone={() => done(`${dialog.role.role_name} was deleted.`)}>
          <p className="dashboard-heading text-sm">This inactive custom role has no assignments, permissions or audit history. Deleting it removes the
            role record permanently; the deletion itself is recorded in the access audit log.</p>
        </ReasonDialog>
      )}
      {(dialog?.kind === 'create' || dialog?.kind === 'edit') && (
        <RoleForm role={dialog.kind === 'edit' ? dialog.role : null} onClose={() => setDialog(null)}
          onDone={(role, created) => done(created ? `Custom role ${role.role_name} was created with no permissions.` : `Custom role ${role.role_name} was updated.`)} />
      )}
      {dialog?.kind === 'status' && (
        <ReasonDialog title={dialog.role.is_active ? `Deactivate ${dialog.role.role_name}?` : `Activate ${dialog.role.role_name}?`}
          confirmLabel={dialog.role.is_active ? 'Deactivate role' : 'Activate role'}
          busyLabel={dialog.role.is_active ? 'Deactivating…' : 'Activating…'} destructive={dialog.role.is_active} area={AREA}
          defaultReason={dialog.role.is_active ? '' : 'correction'} onClose={() => setDialog(null)}
          confirm={async (reason) => { await setRoleStatus(dialog.role, !dialog.role.is_active, reason); }}
          onDone={() => done(dialog.role.is_active ? `${dialog.role.role_name} was deactivated.` : `${dialog.role.role_name} was activated.`)}>
          <p className="dashboard-heading text-sm">{dialog.role.is_active
            ? `${dialog.role.assigned_accounts} account(s) holding this role lose its permissions immediately and are signed out. The assignments and permissions are kept, and nothing is deleted.`
            : 'Accounts that still hold this role regain its permissions. They are signed out so their access is re-evaluated.'}</p>
        </ReasonDialog>
      )}
    </div>
  );
}

function RoleView({ role, onClose }: { role: ManagedRole; onClose: () => void }) {
  const [detail, setDetail] = useState<RoleDetail | null>(null);
  const [failed, setFailed] = useState<unknown>(null);
  useEffect(() => {
    let live = true;
    getRoleDetail(role.role_id).then((d) => { if (live) setDetail(d); }).catch((e: unknown) => { if (live) setFailed(e ?? 'error'); });
    return () => { live = false; };
  }, [role.role_id]);
  const deletion = role.kind === 'system' ? 'No: system roles are kept.'
    : role.deletable ? 'Yes: inactive and unused.'
    : role.is_active ? 'Only after deactivation, and only if nothing references it.'
    : 'No: it has assignments, permissions or audit history, which are kept.';
  const list = (items: string[], empty: string) => items.length
    ? <ul className="list-disc space-y-1 pl-5">{items.map((item) => <li key={item}>{item}</li>)}</ul> : empty;
  return (
    <DetailsDialog title={role.role_name} onClose={onClose} rows={[
      { label: 'Type', value: role.kind === 'system' ? 'System role' : 'Custom role' },
      { label: 'Status', value: role.is_active ? 'Active' : 'Inactive' },
      { label: 'Description', value: role.description ?? '—' },
      { label: 'Name can change', value: role.can_rename ? 'Yes, while unassigned and without permissions' : 'No' },
      { label: 'Can be deleted', value: deletion },
      { label: `Assigned accounts (${role.assigned_accounts})`, value: failed ? accessErrorText(failed, AREA) : !detail ? 'Loading…'
        : list(detail.accounts.map((a) => `${a.full_name ?? 'Name not recorded'} · ${a.school_id}${a.is_active ? '' : ' · Inactive'}`), 'None') },
      { label: `Active permissions (${role.active_permissions})`, value: failed ? '—' : !detail ? 'Loading…'
        : list(detail.permissions.map((p) => `${p.permission_name} · ${p.service_name}`), 'None') },
      ...(detail?.truncated ? [{ label: 'Note', value: 'Only the first 200 entries are shown.' }] : []),
    ]} />
  );
}

function RoleForm({ role, onClose, onDone }: { role: ManagedRole | null; onClose: () => void; onDone: (role: ManagedRole, created: boolean) => void }) {
  const ids = useId();
  const [name, setName] = useState(role?.role_name ?? '');
  const [description, setDescription] = useState(role?.description ?? '');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [step, setStep] = useState<'form' | 'reason'>('form');
  const [values, setValues] = useState<{ role_name?: string; description?: string } | null>(null);
  const renameLocked = role !== null && !role.can_rename;

  function next(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found: Record<string, string> = {};
    const cleanName = cleanRoleName(name);
    const cleanText = cleanDescription(description);
    if (!cleanName) found.name = NAME_HINT;
    if (!cleanText) found.description = 'Enter a description of 3 to 255 characters.';
    const change: { role_name?: string; description?: string } = {};
    if (cleanName && (!role || cleanName !== role.role_name)) change.role_name = cleanName;
    if (cleanText && (!role || cleanText !== (role.description ?? ''))) change.description = cleanText;
    if (!Object.keys(found).length && role && !Object.keys(change).length) found.description = 'Nothing changed.';
    setErrors(found);
    if (Object.keys(found).length) {
      requestAnimationFrame(() => document.querySelector<HTMLElement>(`[id^="${ids}"][aria-invalid="true"]`)?.focus());
      return;
    }
    setValues(change);
    setStep('reason');
  }

  if (step === 'reason' && values) {
    return (
      <ReasonDialog title={role ? `Save changes to ${role.role_name}?` : `Create ${values.role_name}?`}
        confirmLabel={role ? 'Save changes' : 'Create role'} busyLabel="Saving…" area={AREA}
        defaultReason={role ? 'correction' : 'assignment_change'} onClose={() => setStep('form')}
        confirm={async (reason) => {
          const saved = role ? await updateRole(role, values, reason) : await createRole(values.role_name ?? '', values.description ?? '', reason);
          onDone(saved, role === null);
        }} onDone={() => undefined}>
        <dl className="grid gap-2 text-sm">
          {values.role_name && <div><dt className="dashboard-muted text-xs">Role name</dt><dd className="dashboard-heading">{values.role_name}</dd></div>}
          {values.description && <div><dt className="dashboard-muted text-xs">Description</dt><dd className="dashboard-heading">{values.description}</dd></div>}
        </dl>
        {!role && <p className="dashboard-muted text-xs">The role starts with no permissions and no assigned accounts.</p>}
      </ReasonDialog>
    );
  }
  return (
    <Modal open title={role ? `Edit ${role.role_name}` : 'Create custom role'} onClose={onClose} actions={<>
      <button type="button" className={secondaryButton} onClick={onClose}>Cancel</button>
      <button type="submit" form={`${ids}-form`} className={primaryButton}>Continue</button>
    </>}>
      <form id={`${ids}-form`} noValidate onSubmit={next} className="space-y-3">
        <Field id={`${ids}-name`} label="Role name" error={errors.name}
          hint={renameLocked ? 'This role is assigned or has permissions, so its name cannot change.' : NAME_HINT}>
          <input id={`${ids}-name`} value={name} maxLength={50} autoComplete="off" disabled={renameLocked}
            aria-invalid={errors.name ? true : undefined} aria-describedby={errors.name ? `${ids}-name-error` : `${ids}-name-hint`}
            onChange={(e) => setName(e.target.value)} className={fieldClass} />
        </Field>
        <Field id={`${ids}-description`} label="Description" error={errors.description} hint="What this role is for (3 to 255 characters).">
          <textarea id={`${ids}-description`} value={description} maxLength={255} rows={3}
            aria-invalid={errors.description ? true : undefined}
            aria-describedby={errors.description ? `${ids}-description-error` : `${ids}-description-hint`}
            onChange={(e) => setDescription(e.target.value)} className={fieldClass} />
        </Field>
      </form>
    </Modal>
  );
}
