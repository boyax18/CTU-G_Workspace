/** WF-02.05 Account directory (D-70), revised by MT-02: Student and Instructor tables, read-only and permission-filtered.
 *
 * Two mini-feature buttons (the Academic Configuration design) choose the table; the server categorizes
 * each eligible account by its actual assigned roles (an account holding both appears in both tables),
 * filters, searches and paginates within that table. Every other assigned role is listed in the Roles
 * column. The Student table's Class Section comes from the finalized Active-semester enrollment and is
 * read only. `?account={id}` opens the read-only detail with the status controls in this same view; the
 * list state stays in memory so Back restores it. Roles and permissions are never edited here.
 */
import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent, MouseEvent } from 'react';
import MiniFeatureTabs from '../../components/dashboard/MiniFeatureTabs';
import { useDashboardContext } from '../../hooks/useDashboardContext';
import AccountDetailPanel from './AccountDetailPanel';
import AccountStatusBadge from './AccountStatusBadge';
import { listSchoolAccounts } from './accountStatusApi.ts';
import { ACCOUNT_SEARCH_MAX, normalizeAccountSearch } from './accountStatusContract.ts';
import type {
  AccountCategory, AccountsQuery, AccountStatusFilter, ClassSection, SchoolAccountItem, SchoolAccountPage,
} from './accountStatusContract.ts';

type Listing = { status: 'loading' } | { status: 'failed'; code: string } | { status: 'ready'; data: SchoolAccountPage };
interface Filters { q: string; status: '' | AccountStatusFilter }

const DEFAULT: Filters = { q: '', status: '' };
const CATEGORIES = [{ id: 'student', label: 'Student' }, { id: 'instructor', label: 'Instructor' }] as const;
const COLUMNS: Record<AccountCategory, readonly string[]> = {
  student: ['CTU-G ID', 'Full Name', 'Class Section', 'Roles', 'Status', 'Actions'],
  instructor: ['CTU-G ID', 'Full Name', 'Roles', 'Status', 'Actions'],
};
const SEARCH_LABEL: Record<AccountCategory, string> = {
  student: 'Search CTU-G ID, name or class section', instructor: 'Search CTU-G ID or name',
};
const ring = 'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]';
const fieldClass = `dashboard-panel min-h-11 rounded-lg border px-3 py-2 text-sm ${ring}`;
const primaryButton = `dashboard-primary-link inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors ${ring} disabled:cursor-not-allowed disabled:opacity-50`;
const secondaryButton = `dashboard-outline-button inline-flex min-h-11 items-center justify-center gap-2 rounded-lg border px-4 py-2 text-sm font-medium transition-colors ${ring} disabled:cursor-not-allowed disabled:opacity-50`;

function failureMessage(code: string): { title: string; detail: string; retry: boolean } {
  switch (code) {
    case 'authentication_required': return { title: 'Your session has ended.', detail: 'Sign in again to continue.', retry: false };
    case 'access_denied': return { title: 'You do not have permission to view school accounts.', detail: 'Ask a School Admin to check your account access.', retry: false };
    case 'invalid_request': return { title: 'The search or filter could not be used.', detail: 'Check them, then apply again.', retry: false };
    case 'rate_limited': return { title: 'Too many requests.', detail: 'Wait a minute, then try again.', retry: true };
    case 'review_unavailable': return { title: 'School accounts are not available right now.', detail: 'Try again later.', retry: true };
    default: return { title: 'School accounts could not be loaded.', detail: 'Check your connection, then try again.', retry: true };
  }
}

const errorCode = (error: unknown) => error && typeof error === 'object' && 'code' in error ? String((error as { code: unknown }).code) : '';

/** Read only, from the finalized Active-semester enrollment; a missing section and no enrollment differ. */
function sectionText(section: ClassSection | undefined): string {
  switch (section?.state) {
    case 'enrolled': return section.name ?? 'Not recorded';
    case 'no_section': return 'Enrolled · no class section';
    case 'unavailable': return 'No active semester';
    default: return 'Not enrolled';
  }
}

function AccountLink({ item, onOpen }: { item: SchoolAccountItem; onOpen: (id: number) => void }) {
  const follow = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onOpen(item.account_id);
  };
  return (
    <a href={`/dashboard?view=account-directory&account=${item.account_id}`} data-account-link={item.account_id} onClick={follow}
      className={`dashboard-accent inline-flex min-h-11 items-center gap-1 rounded-lg px-1 text-sm font-semibold underline-offset-2 hover:underline ${ring}`}>
      View<span className="sr-only"> account for {item.id_label} {item.school_id}</span>
    </a>
  );
}

export default function AccountDirectoryPanel() {
  const ids = useId();
  const base = `${ids.replace(/:/g, '')}-accounts`;
  const { search, openSubpage } = useDashboardContext();
  const accountParam = new URLSearchParams(search).get('account');
  const lastOpened = useRef<number | null>(null);
  const openedFromList = useRef(false);
  const searchRef = useRef<HTMLInputElement>(null);
  const [category, setCategory] = useState<AccountCategory>('student');
  const [draft, setDraft] = useState<Filters>(DEFAULT);
  const [applied, setApplied] = useState<Filters>(DEFAULT);
  const [page, setPage] = useState(1);
  const [version, setVersion] = useState(0);
  const [listing, setListing] = useState<Listing>({ status: 'loading' });
  const [searchError, setSearchError] = useState('');

  useEffect(() => {
    let cancelled = false;
    const query: AccountsQuery = { category };
    if (applied.q) query.q = applied.q;
    if (applied.status) query.status = applied.status;
    listSchoolAccounts(page, query)
      .then((data) => { if (!cancelled) setListing({ status: 'ready', data }); })
      .catch((error: unknown) => { if (!cancelled) setListing({ status: 'failed', code: errorCode(error) }); });
    return () => { cancelled = true; };
  }, [category, applied, page, version]);

  useEffect(() => {
    if (accountParam !== null) return;
    openedFromList.current = false;
    if (lastOpened.current === null) return;
    const links = document.querySelectorAll<HTMLElement>(`[data-account-link="${lastOpened.current}"]`);
    [...links].find((link) => link.offsetParent !== null)?.focus();
    lastOpened.current = null;
  }, [accountParam, listing.status]);

  function reload(next: { filters?: Filters; page?: number } = {}) {
    setListing({ status: 'loading' });
    if (next.filters) setApplied(next.filters);
    if (next.page !== undefined) setPage(next.page);
    if (!next.filters && next.page === undefined) setVersion((v) => v + 1);
  }

  function choose(next: AccountCategory) {
    if (next === category) return;
    // Each table has its own search fields: the search starts empty; the status filter carries over.
    const filters = { ...applied, q: '' };
    setCategory(next);
    setDraft({ ...draft, q: '' });
    setSearchError('');
    reload({ filters, page: 1 });
  }

  function openAccount(id: number) {
    lastOpened.current = id;
    openedFromList.current = true;
    openSubpage({ account: String(id) });
  }

  function backToList() {
    if (openedFromList.current) { openedFromList.current = false; window.history.back(); } else openSubpage(null);
  }

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    let q: string;
    try { q = normalizeAccountSearch(draft.q); } catch (error: unknown) {
      setSearchError(error instanceof Error ? error.message : 'Check the search text.');
      searchRef.current?.focus();
      return;
    }
    setSearchError('');
    const filters = { ...draft, q };
    setDraft(filters);
    reload({ filters, page: 1 });
  }

  if (accountParam !== null) {
    return <AccountDetailPanel key={accountParam} raw={accountParam} onBack={backToList} onChanged={() => reload()} />;
  }

  const loading = listing.status === 'loading';
  const data = listing.status === 'ready' ? listing.data : null;
  const rows = data?.results ?? [];
  const failure = listing.status === 'failed' ? failureMessage(listing.code) : null;
  const filtered = Boolean(applied.q || applied.status);
  const noun = category === 'student' ? 'Student' : 'Instructor';
  const others = data?.unclassified_count ?? 0;

  return (
    <div className="space-y-5">
      <section className="dashboard-panel rounded-2xl border p-4 sm:p-6" aria-labelledby={`${ids}-title`} aria-busy={loading}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 id={`${ids}-title`} className="dashboard-heading text-lg font-semibold">School accounts</h2>
            <p className="dashboard-muted mt-1 text-xs">Approved accounts you may manage, by Student or Instructor role. Every other assigned role
              is shown in the Roles column. Administrator accounts are not listed. Up to 20 are shown per page.</p>
          </div>
          <button type="button" className={secondaryButton} disabled={loading} onClick={() => reload()}>Refresh list</button>
        </div>
        <div className="mt-4">
          <MiniFeatureTabs label="Account categories" idBase={base} tabs={CATEGORIES} selected={category} onSelect={choose} />
        </div>
        <div role="tabpanel" id={`${base}-panel`} aria-labelledby={`${base}-tab-${category}`}>
          <form role="search" aria-label={`${noun} accounts`} noValidate onSubmit={apply}
            className="mt-4 grid gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto] sm:items-end">
            <label className="dashboard-muted flex min-w-0 flex-col gap-1 text-xs font-medium">
              {SEARCH_LABEL[category]}
              <input ref={searchRef} type="search" value={draft.q} maxLength={ACCOUNT_SEARCH_MAX} autoComplete="off" spellCheck={false}
                aria-invalid={searchError ? true : undefined} aria-describedby={searchError ? `${ids}-search-error` : undefined}
                onChange={(e) => { setDraft({ ...draft, q: e.target.value }); setSearchError(''); }} className={`${fieldClass} w-full`} />
            </label>
            <label className="dashboard-muted flex min-w-0 flex-col gap-1 text-xs font-medium">
              Status
              <select value={draft.status} className={`${fieldClass} w-full`}
                onChange={(e) => setDraft({ ...draft, status: e.target.value as Filters['status'] })}>
                <option value="">All statuses</option>
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
              </select>
            </label>
            <div className="flex flex-wrap gap-2">
              <button type="submit" className={primaryButton} disabled={loading}>Apply filters</button>
              {filtered && <button type="button" className={secondaryButton} disabled={loading}
                onClick={() => { setDraft(DEFAULT); setSearchError(''); reload({ filters: DEFAULT, page: 1 }); }}>Clear</button>}
            </div>
          </form>
          {searchError && <p id={`${ids}-search-error`} className="dashboard-error mt-2 text-xs">{searchError}</p>}

          {category === 'student' && data && (
            <p className="dashboard-muted mt-4 text-xs">{data.current_semester
              ? `Class Section is from each Student's completed enrollment verification for the ${data.current_semester.label}, S.Y. ${data.current_semester.school_year_label}. It is read only here.`
              : 'No semester is active, so no current Class Section is shown.'}</p>)}
          {others > 0 && (
            <p role="note" className="dashboard-warning mt-4 rounded-xl border p-3 text-sm"><span aria-hidden="true" className="mr-2 font-bold">!</span>
              {others} eligible {others === 1 ? 'account holds' : 'accounts hold'} neither the Student nor the Instructor role, so {others === 1
                ? 'it is' : 'they are'} not listed in either table. Roles are managed in Access Control Management.</p>)}

          {loading && <p role="status" className="dashboard-muted py-8 text-sm">Loading {noun.toLowerCase()} accounts…</p>}
          {failure && (
            <div role="alert" className="mt-5">
              <p className="dashboard-heading font-semibold">{failure.title}</p>
              <p className="dashboard-muted mt-1 text-sm">{failure.detail}</p>
              {failure.retry && <button type="button" className={`${secondaryButton} mt-3`} onClick={() => reload()}>Try again</button>}
            </div>
          )}
          {data && rows.length === 0 && (
            <p role="status" className="dashboard-muted py-8 text-sm">{filtered ? `No ${noun.toLowerCase()} accounts match these filters.`
              : `There are no ${noun.toLowerCase()} accounts to show.`}</p>
          )}
          {data && rows.length > 0 && (
            <div className="relative mt-4 overflow-x-auto">
              <table className="w-full min-w-[580px] text-left text-sm">
                <caption className="sr-only">{noun} accounts</caption>
                <thead><tr className="dashboard-muted border-b text-xs uppercase tracking-wide">
                  {COLUMNS[category].map((h) => <th key={h} scope="col" className="px-2 py-3">{h}</th>)}</tr></thead>
                <tbody>{rows.map((item) => (
                  <tr key={item.account_id} className="border-b last:border-0">
                    <td className="dashboard-heading px-2 py-3 font-semibold">{item.school_id}</td>
                    <td className="dashboard-heading break-words px-2 py-3">{item.full_name ?? 'Name not recorded'}</td>
                    {category === 'student' && <td className="dashboard-muted px-2 py-3">{sectionText(item.class_section)}</td>}
                    <td className="dashboard-muted px-2 py-3">{item.roles.length ? item.roles.join(', ') : 'No active role'}</td>
                    <td className="px-2 py-3"><AccountStatusBadge active={item.is_active} /></td>
                    <td className="px-2 py-1"><AccountLink item={item} onOpen={openAccount} /></td>
                  </tr>))}</tbody>
              </table>
            </div>
          )}
          {data && (page > 1 || data.has_next) && (
            <nav aria-label="Pages" className="mt-4 flex items-center justify-between gap-3">
              <button type="button" className={secondaryButton} disabled={page <= 1} onClick={() => reload({ page: page - 1 })}>Previous</button>
              <span className="dashboard-muted text-sm">Page {page}</span>
              <button type="button" className={secondaryButton} disabled={!data.has_next} onClick={() => reload({ page: page + 1 })}>Next</button>
            </nav>
          )}
        </div>
      </section>
    </div>
  );
}
