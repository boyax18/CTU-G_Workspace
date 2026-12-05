import type { MouseEvent } from 'react';
import type { DashboardDestination, DashboardNavItem, DashboardView, VisibleDashboardModule } from '../../features/dashboard/navigation';
import { getDashboardHref, getModuleEntry } from '../../features/dashboard/navigation';
import DashboardIcon from './DashboardIcon';

interface Props {
  modules: readonly VisibleDashboardModule[];
  active: DashboardView;
<<<<<<< HEAD
  navigate: (view: DashboardView) => void;
  unreadNotifications?: number;
=======
  navigate: (destination: DashboardDestination) => void;
>>>>>>> origin/main
  /** Desktop icon rail: labels stay available to assistive technology and as tooltips. */
  collapsed?: boolean;
}

const linkBase = 'dashboard-nav-link type-nav flex min-h-11 items-center gap-3 rounded-xl px-3 py-2.5 transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]';

function followLink(event: MouseEvent<HTMLAnchorElement>, destination: DashboardDestination, navigate: Props['navigate']) {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  navigate(destination);
}

<<<<<<< HEAD
export function DashboardNavLink({ item, active, navigate, collapsed = false, unreadNotifications = 0 }: {
  item: DashboardNavItem; active: DashboardView; navigate: Props['navigate']; collapsed?: boolean; unreadNotifications?: number;
=======
export function DashboardNavLink({ item, active, navigate, collapsed = false }: {
  item: DashboardNavItem; active: DashboardView; navigate: (view: DashboardView) => void; collapsed?: boolean;
>>>>>>> origin/main
}) {
  const soon = item.integration === 'planned';
  return (
    <a
      href={getDashboardHref(item.id)}
      onClick={(event) => followLink(event, { view: item.id }, ({ view }) => navigate(view))}
      aria-current={active === item.id ? 'page' : undefined}
      data-rail-tooltip={collapsed ? `${item.label}${soon ? ' (Soon)' : ''}` : undefined}
      className={`${linkBase} ${collapsed ? 'justify-center' : ''} ${active === item.id ? 'dashboard-nav-active' : ''}`}
    >
      <DashboardIcon name={item.icon} />
      <span className={collapsed ? 'sr-only' : 'min-w-0 flex-1 wrap-anywhere'}>{item.label}</span>
      {soon && <span className={collapsed ? 'sr-only' : 'dashboard-nav-soon rounded-full px-2 py-0.5 text-xs'}>Soon</span>}
      {!soon && item.id === 'notifications' && (unreadNotifications ?? 0) > 0 && (
        <span className="rounded-full bg-red-600 px-2 py-0.5 text-xs font-bold text-white" aria-label={`${unreadNotifications} unread notifications`}>
          {unreadNotifications}
        </span>
      )}
    </a>
  );
}

<<<<<<< HEAD
export default function DashboardNavigation({ permissions, active, navigate, collapsed = false, unreadNotifications = 0 }: Props) {
  const groups = getVisibleNavGroups(permissions, 'main');
  const onlyOverview = groups.every((group) => group.id === 'overview');

  return (
    <nav aria-label="Dashboard navigation">
      {groups.map((group) => (
        <div className="mb-5" key={group.id} role="group" aria-labelledby={`nav-group-${group.id}`}>
          <p id={`nav-group-${group.id}`}
            className={collapsed ? 'sr-only' : 'dashboard-nav-group px-3 pb-2 text-xs font-semibold uppercase tracking-[0.16em]'}>
            {group.label}
          </p>
          <div className="space-y-1">
            {group.items.map((item) => (
              <DashboardNavLink key={item.id} item={item} active={active} navigate={navigate} collapsed={collapsed} unreadNotifications={unreadNotifications} />
            ))}
          </div>
        </div>
      ))}
      {onlyOverview && !collapsed && (
=======
export default function DashboardNavigation({ modules, active, navigate, collapsed = false }: Props) {
  return (
    <nav aria-label="Dashboard navigation" className="mb-5 space-y-1">
      {modules.map((module) => {
        const selected = module.features.some((feature) => feature.view === active);
        const entry = getModuleEntry(module);
        const soon = entry.integration === 'planned';
        return (
          <a key={module.id} href={getDashboardHref(entry.view, entry.tab)}
            onClick={(event) => followLink(event, entry, navigate)}
            aria-current={selected ? 'page' : undefined}
            data-rail-tooltip={collapsed ? `${module.label}${soon ? ' (Soon)' : ''}` : undefined}
            className={`${linkBase} ${collapsed ? 'justify-center' : ''} ${selected ? 'dashboard-nav-active' : ''}`}>
            <DashboardIcon name={module.icon} />
            <span className={collapsed ? 'sr-only' : 'min-w-0 flex-1 wrap-anywhere'}>{module.label}</span>
            {soon && <span className={collapsed ? 'sr-only' : 'dashboard-nav-soon rounded-full px-2 py-0.5 text-xs'}>Soon</span>}
          </a>
        );
      })}
      {modules.length === 1 && !collapsed && (
>>>>>>> origin/main
        <p className="dashboard-nav-group px-3 text-xs leading-relaxed">
          Module links appear only when your current session reports the required permissions.
        </p>
      )}
    </nav>
  );
}
