/** MT-03 Access Control Management: one sidebar item with five mini-features (Roles, Role assignments, Role
 * permissions, Account overrides, Permission catalogue) and, where a mini-feature has distinct operations, a third
 * navigation level (sub-tabs). Same tab design as Academic Configuration (`MiniFeatureTabs`).
 *
 * Tabs and sub-tabs appear only for the exact permission codes the session reports AND the matching build flag
 * (presentation only). Django re-checks the composite Technical Super Admin profile, the exact code, the switches
 * and every governance rule on every request. Legacy `?view=` links (role-assignments, role-permissions,
 * account-overrides, account-restrictions, permission-catalogue) open the matching tab (navigation.ts).
 */
import { useId } from 'react';
import type { ReactNode } from 'react';
import MiniFeatureTabs from '../../components/dashboard/MiniFeatureTabs.tsx';
import type { MiniFeatureTab } from '../../components/dashboard/MiniFeatureTabs.tsx';
import { useDashboardContext } from '../../hooks/useDashboardContext';
import { ACCESS_CONTROL_TAB_PARAM, accessControlTabFromSearch } from '../dashboard/navigation.ts';
import type { AccessControlTab } from '../dashboard/navigation.ts';
import RoleAssignmentsPanel from './RoleAssignmentsPanel.tsx';
import OrdinaryRoleAssignmentsPanel from './OrdinaryRoleAssignmentsPanel.tsx';
import RolePermissionsPanel from './RolePermissionsPanel.tsx';
import AccountGrantsPanel from './AccountGrantsPanel.tsx';
import AccountRestrictionsPanel from './AccountRestrictionsPanel.tsx';
import RolesTab from './RolesTab.tsx';
import CustomRoleAssignmentsTab from './CustomRoleAssignmentsTab.tsx';
import PermissionCatalogueTab from './PermissionCatalogueTab.tsx';
import { ROLE_ASSIGNMENT_ENABLED } from './roleAssignmentConfig.ts';
import { ORDINARY_ROLE_ENABLED } from './ordinaryRoleAssignmentApi.ts';
import { ROLE_PERMISSION_MANAGEMENT_ENABLED } from './rolePermissionConfig.ts';
import { ACCOUNT_GRANTS_ENABLED } from './accountGrantConfig.ts';
import { ACCOUNT_RESTRICTIONS_ENABLED } from './accountRestrictionConfig.ts';
import { CATALOGUE_READ_CODE, CUSTOM_ROLES_CODE, CUSTOM_ROLES_ENABLED, PERMISSION_CATALOGUE_ENABLED } from './accessControlManagementConfig.ts';

type AssignmentTab = 'school-admin' | 'ordinary' | 'custom';
type OverrideTab = 'allow' | 'deny';
interface Area { id: AccessControlTab; label: string; description: string }

const AREAS: readonly Area[] = [
  { id: 'roles', label: 'Roles', description: 'System roles and custom roles: create, edit, activate and deactivate custom roles.' },
  { id: 'assignments', label: 'Role assignments', description: 'Who holds which role. Each change is confirmed, audited and ends the account’s earlier sign-ins.' },
  { id: 'permissions', label: 'Role permissions', description: 'The permissions each role grants, grouped by service. One change at a time, with a reason.' },
  { id: 'overrides', label: 'Account overrides', description: 'Choose an account, a role context and a permission, then Allow or Deny it. Revoking returns to inherited access; an explicit Deny always wins.' },
  { id: 'catalogue', label: 'Permission catalogue', description: 'Every permission with its service, protection and associated roles. Read only.' },
];

function visibleAccessControlTabs(permissions: readonly string[]) {
  const has = (code: string) => permissions.includes(code);
  const reader = CUSTOM_ROLES_ENABLED && (has(CUSTOM_ROLES_CODE) || has(CATALOGUE_READ_CODE));
  const assignments: MiniFeatureTab<AssignmentTab>[] = [
    ...(ROLE_ASSIGNMENT_ENABLED && has('access_control.admin_assignments.manage') ? [{ id: 'school-admin' as const, label: 'School Admin' }] : []),
    // Unchanged D-100 gating: the ordinary panel was reachable only inside the School Admin assignment view.
    ...(ROLE_ASSIGNMENT_ENABLED && ORDINARY_ROLE_ENABLED && has('access_control.admin_assignments.manage')
      && has('access_control.role_assignments.ordinary.manage') ? [{ id: 'ordinary' as const, label: 'Ordinary roles' }] : []),
    ...(reader ? [{ id: 'custom' as const, label: 'Custom roles' }] : []),
  ];
  const overrides: MiniFeatureTab<OverrideTab>[] = has('access_control.account_permissions.manage') ? [
    ...(ACCOUNT_GRANTS_ENABLED ? [{ id: 'allow' as const, label: 'Allow (Grant)' }] : []),
    ...(ACCOUNT_RESTRICTIONS_ENABLED ? [{ id: 'deny' as const, label: 'Deny and revoke' }] : []),
  ] : [];
  const areas = AREAS.filter((area) => (area.id === 'roles' ? reader
    : area.id === 'assignments' ? assignments.length > 0
      : area.id === 'permissions' ? ROLE_PERMISSION_MANAGEMENT_ENABLED && has('access_control.role_permissions.manage')
        : area.id === 'overrides' ? overrides.length > 0
          : PERMISSION_CATALOGUE_ENABLED && has(CATALOGUE_READ_CODE)));
  return { areas, assignments, overrides };
}

export default function AccessControlPanel() {
  const ids = useId();
  const { session, search, openSubpage } = useDashboardContext();
  const { permissions } = session;
  const { areas, assignments, overrides } = visibleAccessControlTabs(permissions);
  const requested = accessControlTabFromSearch(search);
  const active = areas.find((area) => area.id === requested)?.id ?? areas[0]?.id;
  const params = new URLSearchParams(search);
  const operation = params.get('operation');
  const assignmentTab = assignments.find((tab) => tab.id === operation)?.id ?? assignments[0]?.id;
  const requestedOverride = params.get('view') === 'account-restrictions' ? 'deny' : operation;
  const overrideTab = overrides.find((tab) => tab.id === requestedOverride)?.id ?? overrides[0]?.id;

  if (!active || areas.length === 0) {
    return (
      <section className="dashboard-panel rounded-2xl border p-6">
        <h2 className="dashboard-heading text-lg font-semibold">No access control management is available to you</h2>
        <p className="dashboard-muted mt-2 text-sm">Your current access does not include an access control permission enabled in this configuration.</p>
      </section>
    );
  }

  const select = (id: AccessControlTab) => {
    if (id !== active) openSubpage({ [ACCESS_CONTROL_TAB_PARAM]: id }, { scroll: false });
  };
  const selectOperation = (id: AssignmentTab | OverrideTab) => {
    if (id !== (active === 'assignments' ? assignmentTab : overrideTab)) {
      openSubpage({ [ACCESS_CONTROL_TAB_PARAM]: active, operation: id }, { scroll: false });
    }
  };
  const current = AREAS.find((a) => a.id === active);
  return (
    <div className="space-y-4">
      {areas.length > 1 && <MiniFeatureTabs size="sm" label="Access control management" idBase={`${ids}-area`}
        tabs={areas} selected={active} onSelect={select} />}
      <div role={areas.length > 1 ? 'tabpanel' : undefined} id={`${ids}-area-panel`}
        aria-labelledby={areas.length > 1 ? `${ids}-area-tab-${active}` : undefined} className="space-y-4">
        <header>
          <h2 className="dashboard-heading text-lg font-semibold">{current?.label}</h2>
          <p className="dashboard-muted mt-1 text-sm">{current?.description}</p>
        </header>
        {active === 'roles' && <RolesTab />}
        {active === 'assignments' && assignmentTab && (
          <SubTabs label="Role assignment type" idBase={`${ids}-assign`} tabs={assignments} selected={assignmentTab} onSelect={selectOperation}>
            {assignmentTab === 'school-admin' && <RoleAssignmentsPanel permissions={permissions} embedded />}
            {assignmentTab === 'ordinary' && <OrdinaryRoleAssignmentsPanel />}
            {assignmentTab === 'custom' && <CustomRoleAssignmentsTab />}
          </SubTabs>
        )}
        {active === 'permissions' && <RolePermissionsPanel permissions={permissions} />}
        {active === 'overrides' && overrideTab && (
          <SubTabs label="Account override type" idBase={`${ids}-override`} tabs={overrides} selected={overrideTab} onSelect={selectOperation}>
            {overrideTab === 'allow' && <AccountGrantsPanel permissions={permissions} />}
            {overrideTab === 'deny' && <AccountRestrictionsPanel permissions={permissions} />}
          </SubTabs>
        )}
        {active === 'catalogue' && <PermissionCatalogueTab />}
      </div>
    </div>
  );
}

function SubTabs<T extends string>({ label, idBase, tabs, selected, onSelect, children }: {
  label: string; idBase: string; tabs: readonly MiniFeatureTab<T>[]; selected: T; onSelect: (id: T) => void; children: ReactNode;
}) {
  if (tabs.length === 1) return <>{children}</>;
  return (
    <div className="space-y-4">
      <MiniFeatureTabs size="sm" label={label} idBase={idBase} tabs={tabs} selected={selected} onSelect={onSelect} />
      <div role="tabpanel" id={`${idBase}-panel`} aria-labelledby={`${idBase}-tab-${selected}`}>{children}</div>
    </div>
  );
}
