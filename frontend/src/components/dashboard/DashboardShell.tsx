/** The single reusable dashboard shell (docs/design Dashboard Shell v0.1 §2 wireframe).
 *
 *  ┌ Global header (full width): brand │ academic period │ theme │ profile menu ┐
 *  ├ Sidebar ─────────┬ Breadcrumb / academic period context row ───────────────┤
 *  │ Dashboard        │ Page title (+ quick action)                             │
 *  │ Grouped modules  │ Module outlet (cards, tables, forms, empty states)      │
 *  │ Profile/Settings │                                                         │
 *  │ Sign out         │                                                         │
 *  └──────────────────┴─────────────────────────────────────────────────────────┘
 *
 * The sidebar is persistent and collapsible at lg+, and an off-canvas drawer with a focus trap
 * below lg. Every role uses this same shell; only the permission-filtered registry differs.
 * Search and Alerts from the wireframe are omitted until their workflows exist (v0.1 §5: an
 * unfinished module must not look like a working feature).
 */
import { useEffect, useId, useRef, useState, useSyncExternalStore } from 'react';
import type { KeyboardEvent, ReactNode } from 'react';
import type { AuthenticatedWorkspaceSession } from '../../features/auth/session';
import type { DashboardContextValue, DashboardSubpage } from '../../contexts/DashboardContext';
import type { AcademicTab, DashboardFeature, DashboardView } from '../../features/dashboard/navigation';
import { ACADEMIC_CATALOGUE_ENABLED, CATALOGUE_CODE, getCurrentPeriod } from '../../features/academic/academicCatalogueApi';
import type { CurrentPeriod } from '../../features/academic/academicCatalogueApi';
import { getActiveDashboardFeature, getDashboardHref, getDashboardItem, getVisibleDashboardModules, getVisibleNavGroups } from '../../features/dashboard/navigation';
import AppearanceControl from '../common/AppearanceControl';
import { useScrollHeader } from '../../hooks/useScrollHeader';
import logo from '../../assets/logo.png';
import DashboardNavigation, { DashboardNavLink } from './DashboardNavigation';
import DashboardIcon from './DashboardIcon';
import PageHeader, { Breadcrumbs } from './PageHeader';
import MiniFeatureTabs from './MiniFeatureTabs';
import UserMenu from './UserMenu';
<<<<<<< HEAD
import { getJSON } from '../../api/client';
=======
import RoleContextSwitcher from './RoleContextSwitcher';
import SidebarRailTooltip from './SidebarRailTooltip';
import { ROLE_CONTEXT_SWITCHING_ENABLED } from '../../features/dashboard/roleContextConfig';
>>>>>>> origin/main

interface Props {
  children: ReactNode;
  session: AuthenticatedWorkspaceSession;
  view: DashboardView;
  search: string;
  /** Whether the session may open `view`; a denied view gets a neutral title. */
  viewPermitted: boolean;
  /** A page inside the view (fourth breadcrumb and description), or null. */
  subpage: DashboardSubpage | null;
  openSubpage: DashboardContextValue['openSubpage'];
  navigate: DashboardContextValue['navigate'];
  signOut: () => Promise<void>;
  signingOut: boolean;
  signOutError: string;
  switchingRole: boolean;
  roleSwitchError: string;
  switchRole: (roleId: number) => void;
}

const DESKTOP = '(min-width: 1024px)';
const isDesktop = () => window.matchMedia(DESKTOP).matches;
function subscribeToDesktop(onChange: () => void) {
  const query = window.matchMedia(DESKTOP);
  query.addEventListener('change', onChange);
  return () => query.removeEventListener('change', onChange);
}
const PERIOD_HINT = 'The active school year and semester appear here once academic periods are configured.';
type PeriodState = { status: 'off' } | { status: 'unknown' } | { status: 'ready'; period: CurrentPeriod | null };
const iconButton = 'dashboard-topbar-icon size-11 items-center justify-center rounded-lg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]';

/** Server-provided current period (FR-ACA-07). A failed or unavailable read is never shown as "no semester". */
function AcademicPeriod({ className, state }: { className: string; state: PeriodState }) {
  const value = state.status !== 'ready' ? 'not yet configured'
    : state.period ? `S.Y. ${state.period.school_year_label} · ${state.period.label}` : 'no active semester';
  return (
    <p className={`dashboard-muted items-center gap-2 text-xs ${className}`} title={state.status === 'ready' ? undefined : PERIOD_HINT}>
      <DashboardIcon name="calendar" width={15} height={15} />
      <span>Academic period: <span className="dashboard-heading type-period">{value}</span></span>
    </p>
  );
}

/** Reads the current period only when this build enables the catalogue and the session reports the exact code. */
function useCurrentPeriod(permissions: readonly string[]): PeriodState {
  const allowed = ACADEMIC_CATALOGUE_ENABLED && permissions.includes(CATALOGUE_CODE);
  const [state, setState] = useState<PeriodState>({ status: 'unknown' });
  useEffect(() => {
    if (!allowed) return;
    let cancelled = false;
    getCurrentPeriod().then((period) => { if (!cancelled) setState({ status: 'ready', period }); })
      .catch(() => { if (!cancelled) setState({ status: 'unknown' }); });
    return () => { cancelled = true; };
  }, [allowed, permissions]);
  return allowed ? state : { status: 'off' };
}

export default function DashboardShell({
  children, session, view, search, viewPermitted, subpage, openSubpage, navigate, signOut, signingOut, signOutError,
  switchingRole, roleSwitchError, switchRole,
}: Props) {
  const [mobileOpen, setMobileOpen] = useState(false);
  // Desktop expand/collapse lives in memory. Appearance is persisted separately.
  const [collapsed, setCollapsed] = useState(false);
<<<<<<< HEAD
  const [unreadNotifications, setUnreadNotifications] = useState(0);
=======
  const desktop = useSyncExternalStore(subscribeToDesktop, isDesktop);
  const { scrolled } = useScrollHeader();
  const drawerOpen = !desktop && mobileOpen;
>>>>>>> origin/main
  const menuButton = useRef<HTMLButtonElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const sidebar = useRef<HTMLElement>(null);
  const returnFocus = useRef(false);
  const item = getDashboardItem(view);
  const tabId = useId();
  const modules = getVisibleDashboardModules(session.permissions);
  const activeModule = viewPermitted ? modules.find((module) => module.features.some((feature) => feature.view === view)) : undefined;
  const features = activeModule?.features ?? [];
  const activeFeature = getActiveDashboardFeature(features, view, search);
  const showFeatures = features.length > 1 && activeFeature !== undefined;
  const period = useCurrentPeriod(session.permissions);
  const active = session.role_context?.choices.find((r) => r.role_id === session.role_context?.active_role_id);
  const roles = active ? (active.role_name === 'Admin' ? 'School Admin' : active.role_name) : session.account.roles.join(' · ') || 'Assigned account';
  const utilities = getVisibleNavGroups(session.permissions, 'utility').flatMap((group) => group.items);

  useEffect(() => {
    let cancelled = false;
    if (!session.permissions.includes('notifications.read_state.self.read')) {
      setUnreadNotifications(0);
      return;
    }
    const refreshUnread = () => {
      getJSON('/api/v1/notifications/')
        .then((body) => {
          if (!cancelled && body && typeof body === 'object') {
            const count = (body as { unread_count?: unknown }).unread_count;
            if (typeof count === 'number') setUnreadNotifications(count);
          }
        })
        .catch(() => { /* keep the current badge */ });
    };
    refreshUnread();
    window.addEventListener('notifications-updated', refreshUnread);
    return () => {
      cancelled = true;
      window.removeEventListener('notifications-updated', refreshUnread);
    };
  }, [session.permissions, view]);

  const closeDrawer = (restore: boolean) => {
    returnFocus.current = restore;
    setMobileOpen(false);
  };

  useEffect(() => {
    if (!drawerOpen) {
      // Header and content are inert while the drawer is open, so focus returns after it closes.
      if (returnFocus.current) menuButton.current?.focus();
      returnFocus.current = false;
      return;
    }
    closeButton.current?.focus();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onEscape = (event: globalThis.KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      returnFocus.current = true;
      setMobileOpen(false);
    };
    // The drawer exists only below lg; growing the window closes it and releases the trap.
    const desktop = window.matchMedia(DESKTOP);
    const onResize = () => { if (desktop.matches) setMobileOpen(false); };
    window.addEventListener('keydown', onEscape);
    desktop.addEventListener('change', onResize);
    return () => {
      window.removeEventListener('keydown', onEscape);
      desktop.removeEventListener('change', onResize);
      document.body.style.overflow = previousOverflow;
    };
  }, [drawerOpen]);

  // Keep keyboard focus inside the open drawer (v0.1 §6: focus trap).
  const trapFocus = (event: KeyboardEvent<HTMLElement>) => {
    if (!drawerOpen || event.key !== 'Tab' || !sidebar.current) return;
    const focusable = [...sidebar.current.querySelectorAll<HTMLElement>('a[href], button:enabled, select:enabled')];
    const first = focusable[0];
    const last = focusable.at(-1);
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
  };

  const goTo = (next: DashboardView, tab?: AcademicTab) => {
    navigate(next, { tab });
    closeDrawer(false);
  };

  const rail = desktop && collapsed;
  const title = viewPermitted ? activeModule?.label ?? item.label : 'Section unavailable';
  const featureLabel = activeFeature?.label ?? item.label;
  const findFeature = (id: string): DashboardFeature => features.find((feature) => feature.id === id) ?? features[0];
  const directoryCategory = view === 'account-directory' && new URLSearchParams(search).get('category') === 'instructor'
    ? { category: 'instructor' } : null;

  return (
    <div className="dashboard-app min-h-screen" data-sidebar-collapsed={rail}>
      <a href="#workspace-main" className="skip-link" inert={drawerOpen}>Skip to main content</a>

      <header inert={drawerOpen}
        className={`dashboard-topbar sticky top-0 z-30 flex items-center justify-between gap-2 border-b px-3 sm:gap-3 sm:px-5 ${scrolled ? 'is-scrolled' : ''}`}>
        <div className="flex min-w-0 items-center gap-2 sm:gap-3">
          <button
            ref={menuButton}
            type="button"
            className={`${iconButton} inline-flex lg:hidden`}
            aria-label="Open navigation"
            aria-controls="workspace-sidebar"
            aria-expanded={drawerOpen}
            onClick={() => setMobileOpen(true)}
          >
            <DashboardIcon name="menu" />
          </button>
          <button
            type="button"
            className={`${iconButton} hidden lg:inline-flex`}
            aria-label={rail ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-controls="workspace-sidebar"
            aria-expanded={!rail}
            onClick={() => setCollapsed((value) => !value)}
          >
            <DashboardIcon name="sidebar" />
          </button>
          <div className="flex min-w-0 items-center gap-3">
            <img src={logo} alt="" className="dashboard-header-logo h-9 w-9 shrink-0 rounded-lg bg-white object-contain p-0.5 shadow-sm" />
            <div className="min-w-0">
              <p className="dashboard-heading type-brand">CTU-G Workspace</p>
              <p className="dashboard-muted hidden text-xs sm:block">Ginatilan Campus</p>
            </div>
          </div>
          <AcademicPeriod state={period} className="dashboard-identity ml-2 hidden border-l pl-4 md:flex" />
        </div>
        <div className="flex items-center gap-2 sm:gap-3">
          <AppearanceControl />
          <UserMenu
            schoolId={session.account.school_id}
            roles={roles}
            items={utilities}
            navigate={goTo}
            signOut={() => { void signOut(); }}
            signingOut={signingOut}
          />
        </div>
      </header>

      <button
        type="button"
        tabIndex={-1}
        inert={!drawerOpen}
        data-open={drawerOpen}
        className="dashboard-scrim fixed inset-0 z-40 lg:hidden"
        aria-label="Close navigation overlay"
        onClick={() => closeDrawer(true)}
      />

      <aside
        ref={sidebar}
        id="workspace-sidebar"
        aria-label="Workspace sidebar"
        inert={!desktop && !drawerOpen}
        data-open={drawerOpen}
        onKeyDown={trapFocus}
        className="dashboard-sidebar fixed bottom-0 left-0 top-0 z-50 flex flex-col overflow-y-auto py-4"
      >
        {/* Drawer header (below lg only): the global header holds the brand on desktop. */}
        <div className="mb-6 flex items-center gap-2 px-1 lg:hidden">
          <img src={logo} alt="" className="h-10 w-10 shrink-0 rounded-xl bg-white object-contain p-1" />
          <div className="min-w-0 flex-1">
            <p className="dashboard-sidebar-strong type-brand">CTU-G Workspace</p>
            <p className="dashboard-nav-group text-xs">Ginatilan Campus</p>
          </div>
          <button
            ref={closeButton}
            type="button"
            className="dashboard-nav-link grid size-11 shrink-0 place-items-center rounded-md"
            onClick={() => closeDrawer(true)}
            aria-label="Close navigation"
          >
            <DashboardIcon name="close" />
          </button>
        </div>

<<<<<<< HEAD
        <DashboardNavigation
          permissions={session.permissions}
          active={view}
          navigate={goTo}
          collapsed={rail}
          unreadNotifications={unreadNotifications}
        />
=======
        {ROLE_CONTEXT_SWITCHING_ENABLED && session.role_context?.enabled &&
          (session.role_context.choices.length > 1 || session.role_context.active_role_id === null) &&
          session.role_context.choices.length > 0 && (
            <div className={rail ? 'lg:hidden' : ''}>
              <RoleContextSwitcher context={session.role_context} switching={switchingRole}
                error={roleSwitchError} onSwitch={switchRole} />
            </div>
          )}
        <DashboardNavigation modules={modules} active={view}
          navigate={({ view, tab }) => goTo(view, tab)} collapsed={rail} />
>>>>>>> origin/main

        <div className="dashboard-sidebar-divider mt-auto border-t pt-4">
          <div role="group" aria-label="Account" className="mb-3 space-y-1">
            {utilities.map((entry) => (
              <DashboardNavLink key={entry.id} item={entry} active={view} navigate={goTo} collapsed={rail} />
            ))}
          </div>
          <div className={`dashboard-sidebar-card mb-3 rounded-xl px-3 py-3 ${rail ? 'lg:hidden' : ''}`}>
            <p className="dashboard-sidebar-strong type-id">{session.account.school_id}</p>
            <p className="dashboard-nav-group mt-1 text-xs">{roles}</p>
          </div>
          <button
            type="button"
            className={`dashboard-nav-link type-nav flex min-h-11 w-full items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-[color:var(--db-focus)] disabled:opacity-50 ${rail ? 'lg:justify-center' : ''}`}
            onClick={() => { void signOut(); }}
            disabled={signingOut}
            data-rail-tooltip={rail ? 'Sign out' : undefined}
          >
            <DashboardIcon name="signout" />
            <span className={rail ? 'lg:sr-only' : ''}>{signingOut ? 'Signing out…' : 'Sign out'}</span>
          </button>
          {signOutError && <p role="alert" className="dashboard-error mt-2 px-3 text-xs">{signOutError}</p>}
        </div>
      </aside>
      {rail && <SidebarRailTooltip sidebar={sidebar} />}

      <div inert={drawerOpen} className="dashboard-content">
        <main id="workspace-main" className="dashboard-workspace mx-auto w-full max-w-[1500px] space-y-6" tabIndex={-1}>
          <div className="space-y-3">
            {/* Breadcrumb / context row (v0.1 §2): location plus the academic-period context. */}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Breadcrumbs view={viewPermitted ? view : 'overview'} navigate={goTo} moduleLabel={activeModule?.label} featureLabel={featureLabel}
                subpage={viewPermitted ? subpage?.label ?? null : null} onViewCrumb={() => openSubpage(directoryCategory)} />
              <AcademicPeriod state={period} className="flex md:hidden" />
            </div>
            <PageHeader
              title={title}
              description={viewPermitted ? subpage?.description ?? item.description : undefined}
              status={viewPermitted && item.integration === 'planned' && !showFeatures
                ? <span className="dashboard-muted rounded-full border px-2 py-0.5 text-xs font-medium">Soon</span> : undefined}
            />
          </div>
          {showFeatures ? (
            <>
              <MiniFeatureTabs idBase={tabId} label={activeModule?.id === 'access-control' ? 'Access control management features' : title}
                tabs={features.map((feature) => ({ ...feature,
                  label: feature.integration === 'planned' ? `${feature.label} (Soon)` : feature.label }))}
                selected={activeFeature.id} hrefFor={(id) => {
                  const feature = findFeature(id);
                  return getDashboardHref(feature.view, feature.tab);
                }} onSelect={(id) => {
                  if (id === activeFeature.id && !subpage) return;
                  const feature = findFeature(id);
                  goTo(feature.view, feature.tab);
                }} />
              <div id={`${tabId}-panel`} role="tabpanel" aria-labelledby={`${tabId}-tab-${activeFeature.id}`} className="min-w-0">
                {children}
              </div>
            </>
          ) : children}
        </main>
        <footer className="dashboard-muted px-4 pb-6 text-center text-xs sm:px-6">
          CTU-G Workspace · Shared campus dashboard
        </footer>
      </div>
    </div>
  );
}
