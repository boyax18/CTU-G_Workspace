/** Shared pieces of the Academic Configuration interfaces (dashboard surface, docs/design COMPONENTS §2–§6,
 * PATTERNS §3, §5, §6). Every list is a real table with search, filters, pagination and row actions;
 * every write asks for confirmation when it is destructive and reports only what the server confirmed. */
import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import Modal from '../../../components/common/Modal.tsx';
import DashboardSearchField from '../../../components/dashboard/DashboardSearchField';
import { ConfigApiError, configErrorText } from '../academicConfigurationApi.ts';
import type { DefinitionStatus, Page } from '../academicConfigurationApi.ts';
import { describedBy, fieldErrors } from './configHelpers.ts';
import { useDebounced, useFormState } from './configHooks.ts';
import type { Values } from './configHooks.ts';
import { badgeClass, compactButton, destructiveButton, fieldClass, primaryButton, secondaryButton } from '../academicStyles.ts';

export type Notice = { kind: 'success' | 'error'; text: string } | null;

export function StatusBadge({ status }: { status: string }) {
  const marks: Record<string, string> = { Active: '●', Inactive: '○', Retired: '▣', Draft: '○', Published: '●', Superseded: '▣',
    Closed: '■', Archived: '▣', assigned: '●', unassigned: '○', ineligible: '!', ready: '●', incomplete: '!', not_configured: '○' };
  const labels: Record<string, string> = { assigned: 'Assigned', unassigned: 'Unassigned', ineligible: 'Instructor not eligible',
    Superseded: 'Retired', ready: 'Ready', incomplete: 'Incomplete', not_configured: 'Not configured' };
  const tone = status === 'Active' || status === 'Published' || status === 'assigned' || status === 'ready' ? 'dashboard-accent'
    : status === 'Draft' || status === 'Inactive' || status === 'unassigned' || status === 'not_configured' ? 'dashboard-muted border-dashed'
      : status === 'ineligible' || status === 'incomplete' ? 'dashboard-error' : 'dashboard-heading';
  return <span className={`${badgeClass} ${tone}`}><span aria-hidden="true">{marks[status] ?? '•'}</span>{labels[status] ?? status}</span>;
}

export function NoticeBlock({ notice }: { notice: Notice }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { if (notice?.kind === 'error') ref.current?.focus(); }, [notice]);
  if (!notice) return null;
  return (
    <div ref={ref} tabIndex={-1} role={notice.kind === 'error' ? 'alert' : 'status'}
      className={`${notice.kind === 'error' ? 'dashboard-error-block' : 'dashboard-success'} rounded-xl border p-3 text-sm`}>
      <span aria-hidden="true" className="mr-2 font-bold">{notice.kind === 'error' ? '!' : '✓'}</span>{notice.text}
    </div>
  );
}

export function LoadFailure({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const detail = error instanceof ConfigApiError ? error.detail : null;
  const denied = detail?.code === 'access_denied';
  return (
    <div role="alert" className="dashboard-error-block mt-4 rounded-xl border p-4 text-sm">
      <p className="font-semibold"><span aria-hidden="true" className="mr-2">!</span>
        {denied ? 'Permission denied' : detail?.code === 'academic_configuration_unavailable' ? 'Academic configuration is unavailable' : 'This list could not be loaded'}</p>
      <p className="mt-1">{configErrorText(error)}</p>
      {!denied && <button type="button" className={`${secondaryButton} mt-3`} onClick={onRetry}>Try again</button>}
    </div>
  );
}

export function FailureText({ text }: { text: string }) {
  if (!text) return null;
  return <p role="alert" className="dashboard-error-block rounded-xl border p-3 text-sm"><span aria-hidden="true" className="mr-2 font-bold">!</span>{text}</p>;
}

/** Labelled field wrapper: visible label, inline error or hint (PATTERNS §3). */
export function Field({ id, label, error, hint, children }: { id: string; label: string; error?: string; hint?: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <label htmlFor={id} className="dashboard-field-label mb-1">{label}</label>
      {children}
      {error ? <p id={`${id}-error`} className="dashboard-error mt-1 text-xs">{error}</p>
        : hint ? <p id={`${id}-hint`} className="dashboard-muted mt-1 text-xs">{hint}</p> : null}
    </div>
  );
}


/** A native select preceded by a filter box: keyboard and screen-reader friendly "searchable dropdown". */
export function SearchableSelect({ id, label, value, options, onChange, disabled = false, error, hint, placeholder = 'Choose…' }: {
  id: string; label: string; value: string; options: { value: string; label: string }[]; onChange: (value: string) => void;
  disabled?: boolean; error?: string; hint?: string; placeholder?: string;
}) {
  const [filter, setFilter] = useState('');
  const needle = filter.trim().toLowerCase();
  const shown = needle ? options.filter((o) => o.label.toLowerCase().includes(needle) || o.value === value) : options;
  return (
    <Field id={id} label={label} error={error} hint={hint}>
      <div className="grid gap-2">
        <DashboardSearchField aria-label={`Search ${label.toLowerCase()}`} aria-controls={id} value={filter} maxLength={50}
          disabled={disabled} placeholder="Type to filter" onChange={(e) => setFilter(e.target.value)} />
        <select id={id} value={value} disabled={disabled} aria-invalid={error ? true : undefined}
          aria-describedby={describedBy(id, error, hint)} onChange={(e) => onChange(e.target.value)} className={fieldClass}>
          <option value="">{shown.length === 0 && needle ? 'Nothing matches' : placeholder}</option>
          {shown.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      </div>
    </Field>
  );
}

export function Pager({ label, page, hasNext, total, loading = false, onPage }: { label: string; page: number; hasNext: boolean; total: number;
  loading?: boolean; onPage: (page: number) => void }) {
  if (page <= 1 && !hasNext) return <p className="dashboard-muted mt-3 text-xs">{total} record{total === 1 ? '' : 's'}</p>;
  return (
    <nav aria-label={`${label} pages`} className="dashboard-pagination">
      <span className="dashboard-muted text-xs">{total} record{total === 1 ? '' : 's'} · page {page}</span>
      <span className="flex gap-2">
        <button type="button" className={compactButton} disabled={page <= 1 || loading} onClick={() => onPage(page - 1)}>Previous</button>
        <button type="button" className={compactButton} disabled={!hasNext || loading} onClick={() => onPage(page + 1)}>Next</button>
      </span>
    </nav>
  );
}

export interface Column<T> { header: string; cell: (item: T) => ReactNode; key?: boolean }

export function DataTable<T>({ caption, columns, rows, keyOf, actions, dimmed = false }: {
  caption: string; columns: Column<T>[]; rows: T[]; keyOf: (item: T) => number; actions?: (item: T) => ReactNode; dimmed?: boolean;
}) {
  return (
    <div className={`dashboard-table-scroll relative mt-4 overflow-x-auto ${dimmed ? 'pointer-events-none opacity-60' : ''}`}
      role="region" aria-label={`${caption} records`} tabIndex={0} aria-busy={dimmed}>
      <table className="dashboard-record-table w-full min-w-[580px] text-left text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
          {columns.map((c) => <th key={c.header} scope="col" className="px-2 py-3">{c.header}</th>)}
          {actions && <th scope="col" className="px-2 py-3 text-right">Actions</th>}
        </tr></thead>
        <tbody>{rows.map((item) => (
          <tr key={keyOf(item)} className="border-b align-top last:border-0">
            {columns.map((c) => (
              <td key={c.header} className={`px-2 py-3 ${c.key ? 'dashboard-heading font-semibold' : 'dashboard-muted'}`}>{c.cell(item)}</td>))}
            {actions && <td className="px-2 py-3"><div className="flex flex-wrap justify-end gap-2">{actions(item)}</div></td>}
          </tr>))}
        </tbody>
      </table>
    </div>
  );
}

/** Read-only details of one record (the View action). */
export function DetailsDialog({ title, rows, onClose, children }: { title: string; rows: { label: string; value: ReactNode }[];
  onClose: () => void; children?: ReactNode }) {
  return (
    <Modal open title={title} onClose={onClose} actions={<button type="button" className={secondaryButton} onClick={onClose}>Close</button>}>
      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        {rows.map((r) => <div key={r.label}><dt className="dashboard-muted text-xs">{r.label}</dt><dd className="dashboard-heading">{r.value}</dd></div>)}
      </dl>
      {children}
    </Modal>
  );
}

export type { Values };
export interface FormRenderProps { values: Values; errors: Record<string, string>; disabled: boolean; idPrefix: string;
  set: (name: string, value: string) => void; setMany: (changes: Values) => void }

/** Edit dialog with a custom form body; refusals stay inside the dialog. */
export function FormDialog<T>({ title, initial, note, render, save, onClose, onSaved, submitLabel = 'Save changes', validate }: {
  title: string; initial: Values; note?: string | null; render: (props: FormRenderProps) => ReactNode;
  save: (values: Values) => Promise<T>; onClose: () => void; onSaved: (saved: T) => void; submitLabel?: string;
  /** Client checks (the same as the create form); a non-empty result blocks the request. */
  validate?: (values: Values) => Record<string, string>;
}) {
  const ids = useId();
  const form = useFormState(initial);
  const [failure, setFailure] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const local = validate?.(form.values) ?? {};
    if (Object.keys(local).length) {
      form.setErrors(local); setFailure('');
      requestAnimationFrame(() => document.querySelector<HTMLElement>(`[id^="${ids}"][aria-invalid="true"]`)?.focus());
      return;
    }
    setBusy(true); setFailure(''); form.setErrors({});
    try { onSaved(await save(form.values)); } catch (error: unknown) {
      const found = fieldErrors(error);
      if (Object.keys(found).length) form.setErrors(found); else setFailure(configErrorText(error));
    } finally { setBusy(false); }
  }
  return (
    <Modal open title={title} busy={busy} onClose={onClose} actions={<>
      <button type="button" className={secondaryButton} disabled={busy} onClick={onClose}>Cancel</button>
      <button type="submit" form={`${ids}-form`} className={primaryButton} disabled={busy}>{busy ? 'Saving…' : submitLabel}</button>
    </>}>
      <form id={`${ids}-form`} noValidate onSubmit={(e) => void submit(e)} className="space-y-3">
        {note && <p className="dashboard-muted text-xs">{note}</p>}
        {render({ values: form.values, errors: form.errors, disabled: busy, idPrefix: ids, set: form.set, setMany: form.setMany })}
        <p className="dashboard-muted text-xs">Saving is audited with your account.</p>
        <FailureText text={failure} />
      </form>
    </Modal>
  );
}

/** Generic confirmation dialog: states the consequence and that the action is audited (rule 12). */
export function ConfirmDialog({ title, body, confirmLabel, busyLabel, destructive = false, confirmDisabled = false,
  onClose, confirm, onDone, errorText = configErrorText }: {
  title: string; body: ReactNode; confirmLabel: string; busyLabel: string; destructive?: boolean; confirmDisabled?: boolean;
  onClose: () => void; confirm: () => Promise<void>; onDone: () => void; errorText?: (error: unknown) => string;
}) {
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState('');
  async function run() {
    setBusy(true); setFailure('');
    try { await confirm(); onDone(); } catch (error: unknown) { setFailure(errorText(error)); } finally { setBusy(false); }
  }
  return (
    <Modal open title={title} busy={busy} onClose={onClose} actions={<>
      <button type="button" className={secondaryButton} disabled={busy} onClick={onClose}>Cancel</button>
      <button type="button" className={destructive ? destructiveButton : primaryButton} disabled={busy || confirmDisabled} onClick={() => void run()}>
        {busy ? busyLabel : confirmLabel}</button>
    </>}>
      {body}
      <FailureText text={failure} />
    </Modal>
  );
}

// ---- Record manager: create form + searchable, filterable, paginated table + row actions --------------

export interface FilterSpec { name: string; label: string; options: { value: string; label: string }[] }
type Listing<T> = { status: 'loading'; key: string } | { status: 'failed'; error: unknown; key: string }
  | { status: 'ready'; data: Page<T>; key: string };
type RowAction<T> = { kind: 'view' | 'delete'; item: T } | { kind: 'edit'; item: T; trigger: HTMLButtonElement }
  | { kind: 'status'; item: T; status: DefinitionStatus } | null;

export interface RecordManagerProps<T> {
  noun: string;
  title: string;
  description: string;
  canWrite: boolean;
  searchLabel: string;
  filters?: FilterSpec[];
  load: (query: { q?: string; page: number; filters: Values }) => Promise<Page<T>>;
  columns: Column<T>[];
  keyOf: (item: T) => number;
  labelOf: (item: T) => string;
  statusOf: (item: T) => DefinitionStatus;
  details: (item: T) => { label: string; value: ReactNode }[];
  createInitial: Values;
  renderForm: (props: FormRenderProps, item: T | null) => ReactNode;
  create: (values: Values) => Promise<T>;
  update: (item: T, values: Values) => Promise<T>;
  editInitial: (item: T) => Values;
  editNote?: (item: T) => string | null;
  editTitle?: (item: T) => string;
  createMessage?: (item: T) => string;
  emptyMessage?: string;
  canDelete: (item: T) => boolean;
  remove: (item: T) => Promise<void>;
  setStatus: (item: T, status: DefinitionStatus) => Promise<T>;
  reloadKey?: number;
  /** Client checks shared by the create form and the edit dialog. */
  validate?: (values: Values) => Record<string, string>;
}

export function RecordManager<T>(props: RecordManagerProps<T>) {
  const ids = useId();
  const [query, setQuery] = useState('');
  const q = useDebounced(query.trim());
  const [filters, setFilters] = useState<Values>({});
  const [page, setPage] = useState(1);
  const [version, setVersion] = useState(0);
  const [listing, setListing] = useState<Listing<T>>({ status: 'loading', key: '' });
  const [notice, setNotice] = useState<Notice>(null);
  const create = useFormState(props.createInitial);
  const [creating, setCreating] = useState(false);
  const [createFailure, setCreateFailure] = useState('');
  const [action, setAction] = useState<RowAction<T>>(null);
  const { load } = props;
  const filterKey = JSON.stringify(filters);
  const requestKey = JSON.stringify([q, page, filterKey, version, props.reloadKey ?? 0]);
  const updating = listing.key !== requestKey; // previous rows stay visible, dimmed, until the answer arrives

  useEffect(() => {
    let cancelled = false;
    load({ q: q || undefined, page, filters: JSON.parse(filterKey) as Values })
      .then((data) => { if (!cancelled) setListing({ status: 'ready', data, key: requestKey }); })
      .catch((error: unknown) => { if (!cancelled) setListing({ status: 'failed', error, key: requestKey }); });
    return () => { cancelled = true; };
  }, [load, q, page, filterKey, requestKey]);

  function reload() { setVersion((v) => v + 1); }
  function done(text: string) { setAction(null); setNotice({ kind: 'success', text }); reload(); }

  async function submitCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const local = props.validate?.(create.values) ?? {};
    if (Object.keys(local).length) {
      create.setErrors(local); setCreateFailure('');
      requestAnimationFrame(() => document.querySelector<HTMLElement>(`[id^="${ids}-new"][aria-invalid="true"]`)?.focus());
      return;
    }
    setCreating(true); setNotice(null); setCreateFailure(''); create.setErrors({});
    try {
      const made = await props.create(create.values);
      create.setValues(props.createInitial);
      const message = props.createMessage?.(made) ?? `${props.labelOf(made)} was added.`;
      setNotice({ kind: 'success', text: `${message} This change is audited.` });
      setPage(1); reload();
    } catch (error: unknown) {
      const found = fieldErrors(error);
      if (Object.keys(found).length) {
        create.setErrors(found);
        requestAnimationFrame(() => document.querySelector<HTMLElement>(`[id^="${ids}-new"][aria-invalid="true"]`)?.focus());
      } else setCreateFailure(configErrorText(error));
    } finally { setCreating(false); }
  }

  const rows = listing.status === 'ready' ? listing.data.results : [];
  const statusActions = (item: T): { status: DefinitionStatus; label: string }[] => {
    const status = props.statusOf(item);
    return status === 'Active' ? [{ status: 'Inactive', label: 'Make inactive' }]
      : status === 'Inactive' ? [{ status: 'Active', label: 'Make active' }] : [];
  };
  return (
    <div className="space-y-4">
      {props.canWrite && (
        <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-create`}>
          <h3 id={`${ids}-create`} className="dashboard-heading text-base font-semibold">Add a {props.noun}</h3>
          <form noValidate onSubmit={(e) => void submitCreate(e)} className="mt-3 space-y-3">
            {props.renderForm({ values: create.values, errors: create.errors, disabled: creating, idPrefix: `${ids}-new`,
              set: create.set, setMany: create.setMany }, null)}
            <FailureText text={createFailure} />
            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" className={secondaryButton} disabled={creating}
                onClick={() => { create.setValues(props.createInitial); create.setErrors({}); setCreateFailure(''); }}>Clear</button>
              <button type="submit" className={primaryButton} disabled={creating}>{creating ? 'Adding…' : `Add ${props.noun}`}</button>
            </div>
          </form>
        </section>
      )}
      <NoticeBlock notice={notice} />
      <section className="dashboard-panel rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-list`} aria-busy={updating}>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="min-w-0">
            <h3 id={`${ids}-list`} className="dashboard-heading text-base font-semibold">{props.title}</h3>
            <p className="dashboard-muted mt-1 text-xs">{props.description}</p>
          </div>
          <div role="search" aria-label={props.title} className="flex flex-wrap items-end gap-3">
            <label className="dashboard-muted flex flex-col gap-1 text-xs font-medium">{props.searchLabel}
              <input type="search" value={query} maxLength={50} onChange={(e) => { setQuery(e.target.value); setPage(1); }}
                className={`${fieldClass} sm:w-56`} /></label>
            {props.filters?.map((f) => (
              <label key={f.name} className="dashboard-muted flex flex-col gap-1 text-xs font-medium">{f.label}
                <select value={filters[f.name] ?? ''} className={`${fieldClass} sm:w-44`}
                  onChange={(e) => { setFilters((v) => ({ ...v, [f.name]: e.target.value })); setPage(1); }}>
                  <option value="">All</option>
                  {f.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select></label>))}
          </div>
        </div>
        {updating && listing.status === 'ready' && <p role="status" className="dashboard-muted mt-3 text-xs">Updating results…</p>}
        {listing.status === 'loading' && <p role="status" className="dashboard-muted dashboard-route-status mt-4 text-sm">Loading {props.title.toLowerCase()}…</p>}
        {listing.status === 'failed' && <LoadFailure error={listing.error} onRetry={reload} />}
        {listing.status === 'ready' && rows.length === 0 && (
          <p className="dashboard-muted mt-4 rounded-xl border border-dashed p-4 text-center text-sm">
            {props.emptyMessage ?? (q || Object.values(filters).some(Boolean) ? 'Nothing matches this search.' : `No ${props.noun}s yet.`)}</p>)}
        {rows.length > 0 && (
          <DataTable caption={props.title} columns={props.columns} rows={rows} keyOf={props.keyOf} dimmed={updating}
            actions={(item) => {
              const label = props.labelOf(item);
              const retired = props.statusOf(item) === 'Retired';
              return (<>
                <button type="button" className={compactButton} onClick={() => setAction({ kind: 'view', item })}>
                  View<span className="sr-only"> {label}</span></button>
                {props.canWrite && !retired && (
                  <button type="button" className={compactButton} onClick={(event) => {
                    setNotice(null); setAction({ kind: 'edit', item, trigger: event.currentTarget });
                  }}>
                    Edit<span className="sr-only"> {label}</span></button>)}
                {props.canWrite && statusActions(item).map((a) => (
                  <button key={a.status} type="button" className={compactButton}
                    onClick={() => { setNotice(null); setAction({ kind: 'status', item, status: a.status }); }}>
                    {a.label}<span className="sr-only"> {label}</span></button>))}
                {props.canWrite && props.canDelete(item) && (
                  <button type="button" className={compactButton} onClick={() => { setNotice(null); setAction({ kind: 'delete', item }); }}>
                    Delete<span className="sr-only"> {label}</span></button>)}
                {props.canWrite && !props.canDelete(item) && !retired && (
                  <button type="button" className={compactButton}
                    onClick={() => { setNotice(null); setAction({ kind: 'status', item, status: 'Retired' }); }}>
                    Retire<span className="sr-only"> {label}</span></button>)}
              </>);
            }} />)}
        {listing.status === 'ready' && (
          <Pager label={props.title} page={page} hasNext={listing.data.has_next} total={listing.data.total} onPage={setPage} />)}
      </section>
      {action?.kind === 'view' && (
        <DetailsDialog title={props.labelOf(action.item)} rows={props.details(action.item)} onClose={() => setAction(null)} />)}
      {action?.kind === 'edit' && (
        <FormDialog key={props.keyOf(action.item)} title={props.editTitle?.(action.item) ?? `Edit ${props.labelOf(action.item)}?`}
          initial={props.editInitial(action.item)}
          note={props.editNote?.(action.item) ?? null} render={(p) => props.renderForm(p, action.item)} validate={props.validate}
          save={(values) => props.update(action.item, values)} onClose={() => {
            setAction(null);
            requestAnimationFrame(() => action.trigger.focus());
          }}
          onSaved={(saved) => done(`${props.labelOf(saved)} was updated. This change is audited.`)} />)}
      {action?.kind === 'delete' && (
        <ConfirmDialog title={`Delete ${props.labelOf(action.item)}?`} destructive confirmLabel={`Delete ${props.noun}`} busyLabel="Deleting…"
          body={<p>This {props.noun} has never been used, so it is permanently deleted. Its audit history is kept. This action is audited.</p>}
          onClose={() => setAction(null)} confirm={() => props.remove(action.item)}
          onDone={() => done(`${props.labelOf(action.item)} was deleted.`)} />)}
      {action?.kind === 'status' && (
        <ConfirmDialog title={`${action.status === 'Retired' ? 'Retire' : action.status === 'Inactive' ? 'Make inactive' : 'Make active'}: ${props.labelOf(action.item)}?`}
          destructive={action.status === 'Retired'} busyLabel="Saving…"
          confirmLabel={action.status === 'Retired' ? `Retire ${props.noun}` : action.status === 'Inactive' ? 'Make inactive' : 'Make active'}
          body={<p>{action.status === 'Retired'
            ? `This ${props.noun} is already used by other records, so it cannot be deleted. Retiring keeps it in every existing record and in history, but it can never be used again.`
            : action.status === 'Inactive' ? `An inactive ${props.noun} stays in existing records but cannot be used for new configuration.`
              : `The ${props.noun} becomes available for new configuration again.`} This change is audited.</p>}
          onClose={() => setAction(null)} confirm={async () => { await props.setStatus(action.item, action.status); }}
          onDone={() => done(`${props.labelOf(action.item)} is now ${action.status.toLowerCase()}. This change is audited.`)} />)}
    </div>
  );
}
