/**
 * Shared CTU-G Workspace navigation registry (Dashboard Shell v0.1, docs/design).
 *
 * One registry drives the sidebar, breadcrumbs, page headers and overview links. Visibility
 * is computed ONLY from the backend's effective
 * permission codes (session.permissions) — never from role names. Every code below exists in the
 * implemented permission catalogue (backend/apps/access_control/catalogue/v2_0.json); proposed
 * links with no catalogue code yet (Account Concerns, Integration Status, Role Management,
 * Operational Reports, Academic Period) are deliberately absent rather than invented.
 * Permission codes are point-in-time hints; Django authorizes every request.
 */
import { PENDING_APPLICATIONS_LIST_ENABLED } from '../admin/pendingApplicationsConfig.ts';
import { ACCOUNT_DIRECTORY_ENABLED } from '../admin/accountStatusConfig.ts';
import { ROLE_ASSIGNMENT_ENABLED } from '../access-control/roleAssignmentConfig.ts';
import { APPOINTMENT_MANAGEMENT_ENABLED } from '../access-control/appointmentManagementConfig.ts';
import { ROLE_PERMISSION_MANAGEMENT_ENABLED } from '../access-control/rolePermissionConfig.ts';
import { ACCOUNT_GRANTS_ENABLED } from '../access-control/accountGrantConfig.ts';
import { ACCOUNT_RESTRICTIONS_ENABLED } from '../access-control/accountRestrictionConfig.ts';
import { EFFECTIVE_ACCESS_INSPECT_ENABLED } from '../access-control/effectiveAccessConfig.ts';
import { ACCESS_AUDIT_ENABLED } from '../access-control/accessAuditConfig.ts';
import { CUSTOM_ROLES_ENABLED, PERMISSION_CATALOGUE_ENABLED } from '../access-control/accessControlManagementConfig.ts';
import { SIGNATURES_ENABLED } from '../signatures/signatureConfig.ts';
import { ACADEMIC_PERIODS_ENABLED } from '../academic/academicPeriodsConfig.ts';
import { ACADEMIC_CONFIGURATION_ENABLED, AREA_CODES } from '../academic/academicConfigurationConfig.ts';
import { SEMESTER_FEE_CONFIGURATION_ENABLED } from '../finance/semesterFeesConfig.ts';
import { ENROLLMENT_VERIFICATION_ENABLED, INSTRUCTOR_CLASS_LISTS_ENABLED, STUDENT_ONBOARDING_ENABLED } from '../onboarding/onboardingConfig.ts';

export type DashboardView =
  | 'overview'
  | 'account'
  | 'account-settings'
<<<<<<< HEAD
  | 'student-assistant'
=======
  | 'my-signature'
>>>>>>> origin/main
  // Account operations
  | 'registration-review'
  | 'account-directory'
  | 'appointment-evidence'
  // Academic (own)
  | 'semester-onboarding'
  | 'my-subjects'
  | 'my-clearance'
  // Finance (own)
  | 'my-payments'
  // Teaching and clearance duties
  | 'my-classes'
  | 'student-lists'
  | 'clearance-reviews'
  | 'group-rating'
  // Financial management
  | 'fee-obligations'
  | 'student-fee-records'
  | 'payments'
  | 'receipts'
  | 'expenses'
  | 'financial-reports'
  // School configuration and oversight
  | 'school-periods'
  | 'semester-fees'
  | 'academic-references'
  | 'student-verification'
  | 'clearance-monitoring'
  // Campus
  | 'announcements'
  | 'notifications'
  // Access control and Security (governance)
  | 'access-control'
  | 'service-management'
  | 'access-audit'
  | 'access-reviews'
  | 'system-health';

export type DashboardNavGroupId =
  | 'overview'
  | 'account-operations'
  | 'academic'
  | 'finance'
  | 'teaching'
  | 'clearance'
  | 'financial-management'
  | 'reports'
  | 'academic-configuration'
  | 'clearance-oversight'
  | 'campus'
  | 'access-control'
  | 'security-audit'
  | 'system-operations'
  | 'account';

export type DashboardIconName =
  | 'home' | 'user' | 'users' | 'wallet' | 'clipboard' | 'book' | 'bell' | 'settings'
  | 'calendar' | 'chart' | 'receipt' | 'lock' | 'key' | 'list' | 'activity' | 'star' | 'help';

export interface DashboardNavGroup {
  id: DashboardNavGroupId;
  label: string;
  /** 'utility' groups render in the sidebar footer and the header user menu. */
  placement: 'main' | 'utility';
}

export interface DashboardNavItem {
  id: DashboardView;
  label: string;
  icon: DashboardIconName;
  group: DashboardNavGroupId;
  /** Presentation only. group also supports the existing Student routing boundary. */
  module?: DashboardModuleId;
  /** One sentence for the page header. */
  description: string;
  /** Any one of these exact backend permission codes must appear in session.permissions. */
  requiredAny?: readonly string[];
  /** 'shell': a working page. 'planned': labelled "Soon" and shows a not-available page. */
  integration: 'shell' | 'planned';
}

const DASHBOARD_MODULES = [
  { id: 'overview', label: 'Dashboard', icon: 'home' },
  { id: 'account-operations', label: 'Account management', icon: 'users' },
  { id: 'academic-configuration', label: 'Academic configuration', icon: 'calendar' },
  { id: 'enrollment', label: 'Enrollment verification', icon: 'clipboard' },
  { id: 'academic-services', label: 'Academic services', icon: 'book' },
  { id: 'group-rating', label: 'Group rating', icon: 'star' },
  { id: 'clearance', label: 'Clearance', icon: 'clipboard' },
  { id: 'financial-management', label: 'Financial management', icon: 'wallet' },
  { id: 'campus', label: 'Announcements', icon: 'bell' },
  { id: 'reports', label: 'Reports', icon: 'chart' },
  { id: 'access-control', label: 'Access control management', icon: 'key' },
] as const satisfies readonly { id: string; label: string; icon: DashboardIconName }[];

type DashboardModule = (typeof DASHBOARD_MODULES)[number];
type DashboardModuleId = DashboardModule['id'];

const ACADEMIC_TABS = [
  { id: 'courses', label: 'Courses', code: AREA_CODES.courses,
    description: 'Course codes and names, for example BSIT · Bachelor of Science in Information Technology.' },
  { id: 'subjects', label: 'Subjects', code: AREA_CODES.subjects,
    description: 'Subject codes and descriptions with optional MIS codes and units.' },
  { id: 'sections', label: 'Class sections', code: AREA_CODES.sections,
    description: 'Reusable class sections with an optional adviser, for example BSIT - 1A.' },
  { id: 'curricula', label: 'Curriculum', code: AREA_CODES.curricula,
    description: 'Prescribed First and Second semester subjects for a course and year level.' },
  { id: 'assignments', label: 'Instructor subject assignments', code: AREA_CODES.teaching,
    description: 'Assign curriculum subjects of a class section to eligible instructors, with academic readiness and history.' },
] as const;

export type AcademicTab = (typeof ACADEMIC_TABS)[number]['id'];
export interface DashboardDestination { view: DashboardView; tab?: AcademicTab }
export interface DashboardFeature extends DashboardDestination {
  id: string;
  label: string;
  description: string;
  integration: DashboardNavItem['integration'];
}
export type VisibleDashboardModule = DashboardModule & { features: DashboardFeature[] };

export const DASHBOARD_NAV_GROUPS: readonly DashboardNavGroup[] = [
  { id: 'overview', label: 'Overview', placement: 'main' },
  { id: 'account-operations', label: 'Account management', placement: 'main' },
  { id: 'academic', label: 'Academic', placement: 'main' },
  { id: 'finance', label: 'Finance', placement: 'main' },
  { id: 'teaching', label: 'Teaching', placement: 'main' },
  { id: 'clearance', label: 'Clearance', placement: 'main' },
  { id: 'financial-management', label: 'Financial management', placement: 'main' },
  { id: 'reports', label: 'Reports', placement: 'main' },
  { id: 'academic-configuration', label: 'Academic configuration', placement: 'main' },
  { id: 'clearance-oversight', label: 'Clearance oversight', placement: 'main' },
  { id: 'campus', label: 'Campus', placement: 'main' },
  { id: 'access-control', label: 'Access control', placement: 'main' },
  { id: 'security-audit', label: 'Security & audit', placement: 'main' },
  { id: 'system-operations', label: 'System operations', placement: 'main' },
  { id: 'account', label: 'Account', placement: 'utility' },
];

const planned = 'planned' as const;

/** MT-03: the five Access Control Management mini-features behind the single 'access-control' item. */
export type AccessControlTab = 'roles' | 'assignments' | 'permissions' | 'overrides' | 'catalogue';
export const ACCESS_CONTROL_TAB_PARAM = 'tab';
const ACCESS_CONTROL_TABS: readonly AccessControlTab[] = ['roles', 'assignments', 'permissions', 'overrides', 'catalogue'];
/** Former separate sidebar items keep working as links: each opens its tab of Access Control Management. */
export const LEGACY_ACCESS_CONTROL_VIEWS: Readonly<Record<string, AccessControlTab>> = {
  'role-assignments': 'assignments',
  'role-permissions': 'permissions',
  'account-overrides': 'overrides',
  'account-restrictions': 'overrides',
  'permission-catalogue': 'catalogue',
};
/** The tab a ?view=…&tab=… address asks for (presentation only; tabs still need their exact codes). */
export function accessControlTabFromSearch(search: string): AccessControlTab | null {
  const params = new URLSearchParams(search);
  const legacy = LEGACY_ACCESS_CONTROL_VIEWS[params.get('view') ?? ''];
  if (legacy) return legacy;
  const tab = params.get(ACCESS_CONTROL_TAB_PARAM);
  return ACCESS_CONTROL_TABS.find((candidate) => candidate === tab) ?? null;
}
const ACCESS_CONTROL_MANAGEMENT_ENABLED = ROLE_ASSIGNMENT_ENABLED || ROLE_PERMISSION_MANAGEMENT_ENABLED || ACCOUNT_GRANTS_ENABLED
  || ACCOUNT_RESTRICTIONS_ENABLED || CUSTOM_ROLES_ENABLED || PERMISSION_CATALOGUE_ENABLED;

export const DASHBOARD_NAV_ITEMS: readonly DashboardNavItem[] = [
  { id: 'overview', label: 'Dashboard', icon: 'home', group: 'overview', integration: 'shell',
    description: 'Your workspace at a glance. Modules appear according to your current access.' },

  // WF-02.01: live only when the list switch is on; Django still decides access. Decision controls
  // appear inside the page only when the server reports them available, so this text stays neutral.
  { id: 'registration-review', label: 'Applicant reviews', icon: 'users', group: 'account-operations',
    requiredAny: ['accounts.registration_requests.read'],
    integration: PENDING_APPLICATIONS_LIST_ENABLED ? 'shell' : planned,
    description: 'Pending Student and Instructor applications waiting for School Admin review.' },
  { id: 'account-directory', label: 'Account directory', icon: 'list', group: 'account-operations',
    // WF-02.05 (D-69, D-70): live only when its switch is on; Django still decides access.
    requiredAny: ['accounts.school_accounts.read'], integration: ACCOUNT_DIRECTORY_ENABLED ? 'shell' : planned,
    description: 'Eligible school accounts and their status.' },

<<<<<<< HEAD
  { id: 'my-subjects', label: 'My subjects', icon: 'book', group: 'academic',
    requiredAny: ['academic.profile.self.read'], integration: planned,
    description: 'Your academic profile and the subjects you submitted for the current period.' },
  { id: 'my-clearance', label: 'My clearance', icon: 'clipboard', group: 'academic',
    requiredAny: ['clearance.requests.self.read'], integration: 'shell',
    description: 'Your clearance requests and their progress.' },

  { id: 'my-payments', label: 'Payments & receipts', icon: 'wallet', group: 'finance',
    requiredAny: ['finance.payments.self.read', 'finance.receipts.self.read'], integration: 'shell',
=======
  // D-112: recording/reviewing campus appointment evidence is SCHOOL operation,
  // not Access Control Management. Exact stored permissions drive visibility.
  { id: 'appointment-evidence', label: 'Appointment evidence', icon: 'clipboard', group: 'account-operations',
    requiredAny: ['access_control.appointments.record', 'access_control.appointments.verify'],
    integration: APPOINTMENT_MANAGEMENT_ENABLED ? 'shell' : planned,
    description: 'Record and independently review official appointments; never assign roles here.' },

  // WF-05.05 Student Semester Onboarding, shown as Enrollment Verification (MT-01): live only when its switch is on.
  // It stays in the Student sidebar before and after completion. Django still decides access
  // (selected Student role context, exact code, Deny precedence) and gates the semester data itself.
  { id: 'semester-onboarding', label: 'Enrollment verification', icon: 'clipboard', group: 'academic', module: 'enrollment',
    requiredAny: ['academic.profile.self.read'], integration: STUDENT_ONBOARDING_ENABLED ? 'shell' : planned,
    description: 'Verify your classification, academic information and enrolled subjects for the active semester, and view your completed enrollment records by school year.' },
  { id: 'my-subjects', label: 'My semester', icon: 'book', group: 'academic', module: 'academic-services',
    requiredAny: ['academic.profile.self.read'], integration: STUDENT_ONBOARDING_ENABLED ? 'shell' : planned,
    description: 'Your confirmed subjects, clearance requirements and organizational fee for the active semester.' },
  { id: 'my-clearance', label: 'My clearance', icon: 'clipboard', group: 'academic', module: 'clearance',
    requiredAny: ['clearance.requests.self.read'], integration: planned,
    description: 'Your clearance requests and their progress.' },

  { id: 'my-payments', label: 'Payments & receipts', icon: 'wallet', group: 'finance', module: 'financial-management',
    requiredAny: ['finance.payments.self.read', 'finance.receipts.self.read'], integration: planned,
>>>>>>> origin/main
    description: 'Your organizational-fee payments and receipts.' },

  // Instructor read-only class lists: own current offerings and enrolled students (default-off switch).
  { id: 'my-classes', label: 'My classes', icon: 'book', group: 'teaching', module: 'academic-services',
    requiredAny: ['clearance.assignments.self.read'], integration: INSTRUCTOR_CLASS_LISTS_ENABLED ? 'shell' : planned,
    description: 'Your currently assigned subjects and class sections, enrolled students and their subject clearance status.' },
  { id: 'student-lists', label: 'Student lists', icon: 'users', group: 'teaching', module: 'academic-services',
    requiredAny: ['academic.advisees.read'], integration: planned,
    description: 'Students assigned to you.' },

  { id: 'clearance-reviews', label: 'Clearance reviews', icon: 'clipboard', group: 'clearance',
    requiredAny: ['clearance.requests.assigned.read'], integration: planned,
    description: 'Clearance requests assigned to you for review.' },

<<<<<<< HEAD
  { id: 'group-rating', label: 'Group rating', icon: 'star', group: 'academic',
    requiredAny: ['group_rating.sheets.assigned.read'], integration: 'shell',
=======
  { id: 'group-rating', label: 'Group rating', icon: 'star', group: 'academic-services', module: 'group-rating',
    requiredAny: ['group_rating.sheets.assigned.read'], integration: planned,
>>>>>>> origin/main
    description: 'Rating sheets for your assigned classes.' },

  { id: 'fee-obligations', label: 'Fee obligations', icon: 'calendar', group: 'financial-management',
    requiredAny: ['finance.fee_schedule.manage'], integration: planned,
    description: 'Organizational-fee schedules for each academic period.' },
  { id: 'student-fee-records', label: 'Student fee records', icon: 'list', group: 'financial-management',
    requiredAny: ['finance.ledger.read'], integration: planned,
    description: 'The working ledger of student fee records.' },
  { id: 'payments', label: 'Payments', icon: 'wallet', group: 'financial-management',
    requiredAny: ['finance.payments.read'], integration: planned,
    description: 'Recorded organizational-fee payments.' },
  { id: 'receipts', label: 'Receipts', icon: 'receipt', group: 'financial-management',
    requiredAny: ['finance.receipts.issue'], integration: planned,
    description: 'Payment receipts issued to students.' },
  { id: 'expenses', label: 'Expenses', icon: 'receipt', group: 'financial-management',
    requiredAny: ['finance.expenses.record'], integration: planned,
    description: 'Recorded organization expenses.' },

  { id: 'financial-reports', label: 'Financial reports', icon: 'chart', group: 'reports',
    requiredAny: ['reports.financial.drafts.read', 'reports.financial.final.read'], integration: planned,
    description: 'Draft and finalized financial reports.' },

  // WF-11.01 (restricted local development): Draft management only; live only when its switch is on.
  // Django still decides access (academic.periods.manage, Admin role context, Deny precedence).
  { id: 'school-periods', label: 'School years & semesters', icon: 'calendar', group: 'academic-configuration',
    requiredAny: ['academic.periods.manage'], integration: ACADEMIC_PERIODS_ENABLED ? 'shell' : planned,
    description: 'School years, semesters and their dates.' },
  // Academic configuration foundation: live only when its switch is on; each tab needs its exact code.
  { id: 'academic-references', label: 'Academic configuration', icon: 'book', group: 'academic-configuration',
    requiredAny: [...new Set(ACADEMIC_TABS.map((tab) => tab.code))],
    integration: ACADEMIC_CONFIGURATION_ENABLED ? 'shell' : planned,
    description: 'Courses, subjects, class sections, curriculum and instructor subject assignments.' },
  // The existing server-side Admin role grant requirement and build switch still apply.
  { id: 'semester-fees', label: 'Set organizational fee', icon: 'wallet', group: 'academic-configuration',
    requiredAny: ['finance.fee_schedule.manage'], integration: SEMESTER_FEE_CONFIGURATION_ENABLED ? 'shell' : planned,
    description: 'The full organizational fee for each semester: draft, approval and history.' },

  // WF-05.04 minimum (R-02 lane 2): School Admin in-person CTU verification; proposed academic.profiles.manage mapping.
  { id: 'student-verification', label: 'Student enrollment records', icon: 'users', group: 'academic-configuration', module: 'enrollment',
    requiredAny: ['academic.enrollment_verifications.record'], integration: ENROLLMENT_VERIFICATION_ENABLED ? 'shell' : planned,
    description: 'Record in-person CTU enrollment verification and verified non-enrollment for a student.' },

  { id: 'clearance-monitoring', label: 'Clearance monitoring', icon: 'activity', group: 'clearance-oversight', module: 'clearance',
    requiredAny: ['clearance.progress.read'], integration: planned,
    description: 'School-wide clearance progress.' },

  { id: 'announcements', label: 'Announcements', icon: 'bell', group: 'campus',
    requiredAny: ['announcements.read'], integration: 'shell',
    description: 'Official campus announcements.' },
  { id: 'notifications', label: 'Notifications', icon: 'bell', group: 'campus',
    requiredAny: ['notifications.read_state.self.read'], integration: 'shell',
    description: 'Your announcement notifications.' },

  // MT-03 (2 Dec 2026): ONE item for Access Control Management with five mini-features: Roles, Role assignments
  // (WF-03.01 School Admin, D-100 ordinary roles, custom roles), Role permissions (WF-03.02), Account overrides
  // (WF-03.03 Allow, WF-03.04 Deny) and the Permission catalogue. Each tab needs its exact code and build flag;
  // Django still decides every request. Former item ids are links to their tab (LEGACY_ACCESS_CONTROL_VIEWS).
  { id: 'access-control', label: 'Access control management', icon: 'key', group: 'access-control',
    requiredAny: ['access_control.admin_assignments.manage', 'access_control.role_permissions.manage',
      'access_control.account_permissions.manage', 'access_control.roles.custom.manage', 'access_control.catalogue.read'],
    integration: ACCESS_CONTROL_MANAGEMENT_ENABLED ? 'shell' : planned,
    description: 'Roles, role assignments, role permissions, account overrides and the permission catalogue.' },
  { id: 'service-management', label: 'Service management', icon: 'settings', group: 'access-control',
    requiredAny: ['access_control.services.activation.manage'], integration: planned,
    description: 'Service activation under protected governance.' },

  { id: 'access-audit', label: 'Access audit logs', icon: 'lock', group: 'security-audit', module: 'access-control',
    requiredAny: ['access_control.audit.read'], integration: ACCESS_AUDIT_ENABLED ? 'shell' : planned,
    description: 'Access-control audit history.' },
  { id: 'access-reviews', label: 'Access reviews', icon: 'lock', group: 'security-audit', module: 'access-control',
    requiredAny: ['access_control.effective_permissions.inspect'], integration: EFFECTIVE_ACCESS_INSPECT_ENABLED ? 'shell' : planned,
    description: 'Inspect an account’s effective permissions.' },

  { id: 'system-health', label: 'System health', icon: 'activity', group: 'system-operations', module: 'access-control',
    requiredAny: ['access_control.diagnostics.read'], integration: planned,
    description: 'Redacted technical diagnostics.' },

  { id: 'account', label: 'My profile', icon: 'user', group: 'account', integration: 'shell',
    description: 'Read-only details from your verified session.' },
  // MT-04: permission-based, never role-based. The signature belongs to the account; Django re-checks the exact code.
  { id: 'my-signature', label: 'My signature', icon: 'clipboard', group: 'account',
    requiredAny: ['clearance.signatures.self.manage'], integration: SIGNATURES_ENABLED ? 'shell' : planned,
    description: 'Draw or upload the signature used when you sign clearance requirements assigned to you.' },
  { id: 'account-settings', label: 'Account settings', icon: 'settings', group: 'account',
    requiredAny: ['accounts.profile.self.update'], integration: 'shell',
    description: 'Update your personal details.' },
  { id: 'student-assistant', label: 'Help / Student Assistant', icon: 'help', group: 'account', integration: 'shell',
    description: 'Find answers or contact the Admin Office.' },
];

export function getVisibleDashboardItems(permissions: readonly string[]): DashboardNavItem[] {
  const grants = new Set(permissions);
  return DASHBOARD_NAV_ITEMS.filter(
    (item) => !item.requiredAny || item.requiredAny.some((code) => grants.has(code)),
  );
}

export interface VisibleNavGroup extends DashboardNavGroup {
  items: DashboardNavItem[];
}

/** Groups in registry order with their visible items; a group with no visible item is hidden. */
export function getVisibleNavGroups(
  permissions: readonly string[],
  placement: DashboardNavGroup['placement'] = 'main',
): VisibleNavGroup[] {
  const visible = getVisibleDashboardItems(permissions);
  return DASHBOARD_NAV_GROUPS
    .filter((group) => group.placement === placement)
    .map((group) => ({ ...group, items: visible.filter((item) => item.group === group.id) }))
    .filter((group) => group.items.length > 0);
}

export function getDashboardItem(view: DashboardView): DashboardNavItem {
  return DASHBOARD_NAV_ITEMS.find((item) => item.id === view) ?? DASHBOARD_NAV_ITEMS[0];
}

export function getDashboardGroup(view: DashboardView): DashboardNavGroup {
  const item = getDashboardItem(view);
  return DASHBOARD_NAV_GROUPS.find((group) => group.id === item.group) ?? DASHBOARD_NAV_GROUPS[0];
}

export function getAcademicTab(search: string, permissions: readonly string[]) {
  const requested = new URLSearchParams(search).get('tab');
  const visible = ACADEMIC_TABS.filter((tab) => permissions.includes(tab.code));
  return visible.find((tab) => tab.id === requested) ?? visible[0];
}

export function getVisibleDashboardModules(permissions: readonly string[]): VisibleDashboardModule[] {
  const items = getVisibleDashboardItems(permissions);
  return DASHBOARD_MODULES.map((module) => ({
    ...module,
    features: items.filter((item) => (item.module ?? item.group) === module.id).flatMap<DashboardFeature>((item) => {
      if (item.id !== 'academic-references') return [{ ...item, view: item.id,
        label: item.id === 'access-control' ? 'Access control' : item.label }];
      return ACADEMIC_TABS.filter((tab) => permissions.includes(tab.code)).map((tab) => ({
        id: tab.id, tab: tab.id, label: tab.label, description: tab.description, view: item.id, integration: item.integration,
      }));
    }),
  })).filter((module) => module.features.length > 0);
}

export function getActiveDashboardFeature(features: readonly DashboardFeature[], view: DashboardView, search: string) {
  const candidates = features.filter((feature) => feature.view === view);
  const tab = new URLSearchParams(search).get('tab');
  return candidates.find((feature) => feature.tab === tab) ?? candidates[0];
}

export function getModuleEntry(module: VisibleDashboardModule): DashboardFeature {
  return module.features.find((feature) => feature.integration === 'shell') ?? module.features[0];
}

export function canOpenDashboardView(view: DashboardView, permissions: readonly string[]): boolean {
  return getVisibleDashboardItems(permissions).some((item) => item.id === view);
}

export function getDashboardView(search: string): DashboardView {
  const candidate = new URLSearchParams(search).get('view');
  if (!candidate) return 'overview';
  if (LEGACY_ACCESS_CONTROL_VIEWS[candidate]) return 'access-control';
  const item = DASHBOARD_NAV_ITEMS.find((entry) => entry.id === candidate);
  return item?.id ?? 'overview';
}

<<<<<<< HEAD
export function getDashboardHref(view: DashboardView): string {
  if (view === 'my-payments') return '/finance';
  if (view === 'my-clearance') return '/clearance';
  if (view === 'announcements') return '/announcements';
  if (view === 'notifications') return '/notifications';
  if (view === 'student-assistant') return '/help';
  if (view === 'account-settings') return '/settings';
  return view === 'overview' ? '/dashboard' : `/dashboard?view=${encodeURIComponent(view)}`;
=======
export function getDashboardHref(view: DashboardView, tab?: AcademicTab): string {
  if (view === 'overview') return '/dashboard';
  const params = new URLSearchParams({ view });
  if (view === 'academic-references' && tab) params.set('tab', tab);
  return `/dashboard?${params}`;
>>>>>>> origin/main
}
