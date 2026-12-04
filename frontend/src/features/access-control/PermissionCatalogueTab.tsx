/** MT-03 Permission Catalogue (read only): every stored permission with its name, code, service, classification
 * (ordinary, protected governance, blocked, unclassified), operational availability and the roles that hold it.
 * Technical Super Admin with access_control.catalogue.read; Django re-checks every request. Nothing on this tab
 * changes access. */
import { useId, useMemo, useState } from 'react';
import { DataTable, DetailsDialog, Field, SearchableSelect, StatusBadge } from '../academic/config/configUi.tsx';
import { useDebounced } from '../academic/config/configHooks.ts';
import { badgeClass, compactButton, fieldClass, secondaryButton } from '../academic/academicStyles.ts';
import { cleanSearch, getPermissionCatalogue } from './accessControlManagementApi.ts';
import type { CatalogueDelegation, CatalogueEntry, CatalogueProtection } from './accessControlManagementApi.ts';
import { useKeyedLoad } from './useKeyedLoad.ts';
import { accessErrorText } from './accessControlErrors.ts';

const PROTECTION: Record<CatalogueProtection, { label: string; mark: string; tone: string }> = {
  governance: { label: 'Governance · Protected', mark: '▣', tone: 'dashboard-heading' },
  blocked: { label: 'Blocked', mark: '■', tone: 'dashboard-error' },
  unclassified: { label: 'Unclassified · Protected', mark: '▣', tone: 'dashboard-heading' },
  ordinary: { label: 'Ordinary', mark: '○', tone: 'dashboard-muted' },
};

/** Operational availability: a permission works only in an active service and when the catalogue does not block it. */
function availability(p: CatalogueEntry): string {
  if (p.status !== 'Active') return 'Unavailable · service inactive';
  if (p.protection === 'blocked') return 'Unavailable · blocked';
  return 'Available';
}

export function ProtectionBadge({ protection }: { protection: CatalogueProtection }) {
  const p = PROTECTION[protection];
  return <span className={`${badgeClass} ${p.tone}`}><span aria-hidden="true">{p.mark}</span>{p.label}</span>;
}

const NOT_DELEGABLE: Record<NonNullable<CatalogueDelegation['reason']>, string> = {
  service_inactive: 'Not manageable: the service is inactive',
  governance: 'Not manageable: protected governance permission',
  blocked: 'Not manageable: blocked in the catalogue',
  unclassified: 'Not manageable: not classified by the catalogue',
  not_delegated: 'Not delegable: outside the approved delegation scope',
};

/** Who may change this permission, in words; undefined when the server predates the field. */
function delegationText(d: CatalogueDelegation | undefined): string | undefined {
  if (!d) return undefined;
  if (!d.delegable) return NOT_DELEGABLE[d.reason ?? 'not_delegated'];
  const holders = [...d.roles, ...(d.custom_roles ? ['custom roles'] : [])];
  if (d.model === 'ordinary_classification') {
    return holders.length ? `Manageable on ${holders.join(', ')}` : 'Manageable, but no eligible role exists';
  }
  return holders.length ? `Delegable to ${holders.join(', ')}` : 'Delegable, but to no role in this configuration';
}

export default function PermissionCatalogueTab() {
  const ids = useId();
  const [draft, setDraft] = useState('');
  const [service, setService] = useState('');
  const [status, setStatus] = useState<'' | 'active' | 'inactive'>('');
  const [protection, setProtection] = useState<'' | CatalogueProtection>('');
  const [version, setVersion] = useState(0);
  const [viewing, setViewing] = useState<CatalogueEntry | null>(null);
  const q = useDebounced(draft);
  const searchProblem = cleanSearch(draft) === null ? 'Use up to 50 letters, digits or punctuation (no accents), in at most 5 words.' : '';

  const term = cleanSearch(q);
  const listing = useKeyedLoad(term === null ? null : JSON.stringify([term, service, status, version]),
    () => getPermissionCatalogue({ q: term ?? '', service: service || undefined, status: status || undefined }));
  const data = listing.error ? null : listing.data;
  const rows = useMemo(() => (data?.results ?? []).filter((p) => !protection || p.protection === protection), [data, protection]);

  return (
    <div className="space-y-4">
      <p className="dashboard-muted max-w-3xl text-sm">Every registered permission, read only. Ordinary permissions can be managed in Role permissions
        and Account overrides; protected (governance and unclassified) and blocked permissions never can. Availability shows whether the
        permission works today: its service must be active and the catalogue must not block it.
        {data?.catalogue_version ? ` Catalogue: ${data.catalogue_version}.` : ''}</p>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        <Field id={`${ids}-q`} label="Search permissions" error={searchProblem}>
          <input id={`${ids}-q`} type="search" value={draft} maxLength={50} autoComplete="off" placeholder="Code, name or description"
            aria-invalid={searchProblem ? true : undefined} onChange={(e) => setDraft(e.target.value)} className={fieldClass} />
        </Field>
        <SearchableSelect id={`${ids}-service`} label="Service" value={service} placeholder="All services" onChange={setService}
          options={(data?.services ?? []).map((s) => ({ value: s.service_code, label: `${s.service_name}${s.is_active ? '' : ' (inactive)'}` }))} />
        <Field id={`${ids}-status`} label="Service status">
          <select id={`${ids}-status`} value={status} onChange={(e) => setStatus(e.target.value as typeof status)} className={fieldClass}>
            <option value="">All</option><option value="active">Active</option><option value="inactive">Inactive</option>
          </select>
        </Field>
        <Field id={`${ids}-protection`} label="Classification">
          <select id={`${ids}-protection`} value={protection} onChange={(e) => setProtection(e.target.value as typeof protection)} className={fieldClass}>
            <option value="">All</option><option value="ordinary">Ordinary</option><option value="governance">Governance · Protected</option>
            <option value="unclassified">Unclassified</option><option value="blocked">Blocked</option>
          </select>
        </Field>
      </div>
      {listing.loading && !data && <p role="status" className="dashboard-muted text-sm">Loading the permission catalogue…</p>}
      {listing.error !== null && (
        <div role="alert" className="dashboard-error-block rounded-xl border p-4 text-sm">
          <p className="font-semibold"><span aria-hidden="true" className="mr-2">!</span>The permission catalogue could not be loaded</p>
          <p className="mt-1">{accessErrorText(listing.error, 'the permission catalogue')}</p>
          <button type="button" className={`${secondaryButton} mt-3`} onClick={() => setVersion((v) => v + 1)}>Try again</button>
        </div>
      )}
      {data && rows.length === 0 && <p role="status" className="dashboard-muted text-sm">No permissions match these filters.</p>}
      {data && rows.length > 0 && (
        <DataTable caption="Permission catalogue" dimmed={listing.loading} rows={rows} keyOf={(p) => p.permission_id}
          columns={[
            { header: 'Permission', key: true, cell: (p) => <span className="block max-w-xs break-words">{p.permission_name}<span className="dashboard-muted block break-all font-mono text-xs font-normal">{p.permission_code}</span></span> },
            { header: 'Service', cell: (p) => <span>{p.service_name}<span className="block"><StatusBadge status={p.status} /></span></span> },
            { header: 'Classification', cell: (p) => <span className="flex flex-col items-start gap-1"><ProtectionBadge protection={p.protection} />
              {p.custom_role_eligible && <span className={`${badgeClass} dashboard-accent`}><span aria-hidden="true">●</span>Custom-role eligible</span>}</span> },
            { header: 'Availability', cell: (p) => <span className="dashboard-muted text-xs">{availability(p)}</span> },
            { header: 'Role bindings', cell: (p) => p.roles.length ? p.roles.join(', ') : 'None' },
            { header: 'Management', cell: (p) => <span className="dashboard-muted block max-w-[14rem] text-xs">{delegationText(p.delegation) ?? '—'}</span> },
          ]}
          actions={(p) => <button type="button" className={compactButton} onClick={() => setViewing(p)}>View<span className="sr-only"> {p.permission_code}</span></button>} />
      )}
      {data && <p className="dashboard-muted text-xs">{rows.length} permission{rows.length === 1 ? '' : 's'}</p>}
      {viewing && (
        <DetailsDialog title={viewing.permission_name} onClose={() => setViewing(null)} rows={[
          { label: 'Code', value: <span className="break-all font-mono text-xs">{viewing.permission_code}</span> },
          { label: 'Service', value: `${viewing.service_name} (${viewing.status})` },
          { label: 'Module · action', value: `${viewing.module_name || '—'} · ${viewing.action_name || '—'}` },
          { label: 'Classification', value: <ProtectionBadge protection={viewing.protection} /> },
          { label: 'Availability', value: availability(viewing) },
          { label: 'Custom-role eligible', value: viewing.custom_role_eligible ? 'Yes' : 'No' },
          { label: 'Catalogue scope · readiness', value: viewing.catalogue ? `${viewing.catalogue.scope} · ${viewing.catalogue.readiness}` : 'Not in the reviewed catalogue' },
          { label: 'Role bindings', value: viewing.roles.length ? viewing.roles.join(', ') : 'None' },
          { label: 'Management', value: delegationText(viewing.delegation) ?? '—' },
          { label: 'Description', value: viewing.description ?? '—' },
        ]} />
      )}
    </div>
  );
}
