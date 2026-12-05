/** Module outlet for the shared dashboard shell (Dashboard Shell v0.1 §2.1).
 * The shell renders the breadcrumbs and the page h1; views start their sections at h2.
 */
import { useDashboardContext } from '../../hooks/useDashboardContext';
import { canOpenDashboardView, getDashboardItem, getModuleEntry, getVisibleDashboardModules } from './navigation';
import type { DashboardView, VisibleDashboardModule } from './navigation';
import type { CSSProperties } from 'react';
import campusPhoto from '../../assets/campus-building.jpg';
import DashboardIcon from '../../components/dashboard/DashboardIcon';
import { AccessDenied, ModuleUnavailable, NoModules } from '../../components/dashboard/DashboardStates';
import { REGISTRATION_REVIEW_LIVE_API_ENABLED } from '../admin/registrationReviewApiGate';
import { PENDING_APPLICATIONS_LIST_ENABLED } from '../admin/pendingApplicationsConfig';
import { ACCOUNT_DIRECTORY_ENABLED } from '../admin/accountStatusConfig';
import { EFFECTIVE_ACCESS_INSPECT_ENABLED } from '../access-control/effectiveAccessConfig';
import { ACCESS_AUDIT_ENABLED } from '../access-control/accessAuditConfig';
import { APPOINTMENT_MANAGEMENT_ENABLED } from '../access-control/appointmentManagementConfig';
import { SIGNATURES_ENABLED } from '../signatures/signatureConfig';
import { ACADEMIC_PERIODS_ENABLED } from '../academic/academicPeriodsConfig';
import { ACADEMIC_CONFIGURATION_ENABLED } from '../academic/academicConfigurationConfig';
import { SEMESTER_FEE_CONFIGURATION_ENABLED } from '../finance/semesterFeesConfig';
import { REGISTRATION_REVIEW_UI_PREVIEW_ENABLED } from '../admin/registrationReviewPreviewGate';
<<<<<<< HEAD
import GroupRatingPage from '../groupRating/GroupRatingPage';
import FinancePage from '../finance/FinancePage';
import ClearancePage from '../clearance/ClearancePage';
import AnnouncementsPage from '../announcements/AnnouncementsPage.tsx';
import NotificationsPage from '../notifications/NotificationsPage.tsx';
import HelpPage from '../help/HelpPage';
import SettingsPage from '../settings/SettingsPage';
=======
import OnboardingNotice from '../onboarding/OnboardingNotice';
import { GATE_TARGET, guardFor, useStudentGate } from '../onboarding/studentGateRules';
import { lazy, useEffect } from 'react';
import RouteContent from '../../components/common/RouteContent';
import { ENROLLMENT_VERIFICATION_ENABLED, INSTRUCTOR_CLASS_LISTS_ENABLED, STUDENT_ONBOARDING_ENABLED } from '../onboarding/onboardingConfig';

const EmailVerificationCard = lazy(() => import('./EmailVerificationCard'));
const RegistrationReviewLivePanel = lazy(() => import('../admin/RegistrationReviewLivePanel'));
const PendingApplicationsPanel = lazy(() => import('../admin/PendingApplicationsPanel'));
const AccountDirectoryPanel = lazy(() => import('../admin/AccountDirectoryPanel'));
const AccessControlPanel = lazy(() => import('../access-control/AccessControlPanel'));
const EffectiveAccessPanel = lazy(() => import('../access-control/EffectiveAccessPanel'));
const AccessAuditPanel = lazy(() => import('../access-control/AccessAuditPanel'));
const AppointmentManagementPanel = lazy(() => import('../access-control/AppointmentManagementPanel'));
const MySignaturePanel = lazy(() => import('../signatures/MySignaturePanel'));
const RegistrationReviewPreview = lazy(() => import('../admin/RegistrationReviewPreview'));
const SchoolPeriodsPanel = lazy(() => import('../academic/SchoolPeriodsPanel'));
const AcademicSettingsPanel = lazy(() => import('../academic/AcademicSettingsPanel'));
const SemesterFeesPanel = lazy(() => import('../finance/SemesterFeesPanel'));
const StudentOnboardingPanel = lazy(() => import('../onboarding/StudentOnboardingPanel'));
const MySemesterPanel = lazy(() => import('../onboarding/MySemesterPanel'));
const EnrollmentVerificationPanel = lazy(() => import('../onboarding/EnrollmentVerificationPanel'));
const MyClassesPanel = lazy(() => import('../onboarding/MyClassesPanel'));
>>>>>>> origin/main

const primaryLink = 'dashboard-primary-link inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]';

interface Widget {
  id: string;
  view: DashboardView;
  title: string;
  body: string;
  action: string;
}

interface AdminAction {
  id: string;
  view: DashboardView;
  title: string;
  body: string;
  permitted: boolean;
  action: string;
}

function getAdminActions(permissions: readonly string[]): AdminAction[] {
  const grants = new Set(permissions);
  return [
    {
      id: 'review-applications',
      view: 'registration-review',
      title: 'Review applications',
      body: 'Review pending Student and Instructor registration applications.',
      permitted: grants.has('accounts.registration_requests.read')
        && PENDING_APPLICATIONS_LIST_ENABLED,
      action: 'Open applications',
    },
    {
      id: 'manage-school-accounts',
      view: 'account-directory',
      title: 'School accounts',
      body: 'Search approved accounts and manage active or inactive status.',
      permitted: grants.has('accounts.school_accounts.read')
        && ACCOUNT_STATUS_ENABLED,
      action: 'Open account directory',
    },
  ];
}

/** v0.1 §4.4: only permitted, working widgets render; no counts that the API does not provide (D-33). */
function getWidgets(permissions: readonly string[]): Widget[] {
  const widgets: Widget[] = [];
  const reviews = getDashboardItem('registration-review');
  if (canOpenDashboardView('registration-review', permissions) && reviews.integration === 'shell') {
    widgets.push({
      id: 'pending-applications', view: 'registration-review', title: 'Pending applications',
      body: 'Student and Instructor applications waiting for School Admin review.',
      action: 'Open applicant reviews',
    });
  }
  return widgets;
}

function ModuleCard({ module, onOpen }: { module: VisibleDashboardModule; onOpen: () => void }) {
  const entry = getModuleEntry(module);
  const soon = entry.integration === 'planned';
  return (
    <button
      type="button"
      className="dashboard-glass dashboard-module-card group flex h-full flex-col rounded-2xl p-5 text-left transition-transform hover:-translate-y-0.5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]"
      onClick={onOpen}
    >
      <span className="flex w-full items-start justify-between gap-3">
        <span className="dashboard-placeholder-icon flex h-11 w-11 items-center justify-center rounded-xl">
          <DashboardIcon name={module.icon} />
        </span>
        <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${soon ? 'dashboard-muted' : 'dashboard-heading'}`}>
          {soon ? 'Soon' : 'Available'}
        </span>
      </span>
      <span className="dashboard-heading type-card mt-4">{module.label}</span>
      <span className="dashboard-muted mt-1 text-sm leading-relaxed">
        {module.features.length === 1 ? entry.description : 'Open the module to see its available features.'}
      </span>
    </button>
  );
}

function Overview() {
  const { session, navigate } = useDashboardContext();
  const { permissions } = session;
  const currentRole = session.role_context?.choices.find(
    (r) => r.role_id === session.role_context?.active_role_id,
  );
  const displayRole = currentRole?.role_name === 'Admin' ? 'School Admin' : currentRole?.role_name;
  const widgets = getWidgets(permissions);
<<<<<<< HEAD
  const groups = getVisibleNavGroups(permissions, 'main').filter((group) => group.id !== 'overview');
  const isAdmin = session.account.roles.includes('Admin');
  const adminActions = isAdmin ? getAdminActions(permissions) : [];
  const adminHasAvailableAction = adminActions.some((action) => action.permitted);
=======
  const modules = getVisibleDashboardModules(permissions).filter((module) => module.id !== 'overview');
>>>>>>> origin/main

  return (
    <div className="space-y-8">
      <section aria-labelledby="dashboard-welcome" className="dashboard-hero relative overflow-hidden rounded-3xl p-6 sm:p-8 lg:p-10"
        style={{ '--db-hero-photo': `url(${campusPhoto})` } as CSSProperties}>
        <div className="relative z-10 max-w-2xl">
<<<<<<< HEAD
          <p className="dashboard-hero-eyebrow text-xs font-semibold uppercase tracking-[0.18em]">Cebu Technological University · Ginatilan</p>
          <h2 id="dashboard-welcome" className="mt-4 text-2xl font-bold tracking-tight text-white sm:text-3xl">
            {isAdmin ? 'Admin workspace' : 'Welcome to your workspace'}
          </h2>
          <p className="dashboard-hero-text mt-3 text-sm leading-relaxed">
            {isAdmin
              ? 'Review campus registrations and school accounts using the tools authorized for your account.'
              : 'One shared campus dashboard. The modules below follow your current access, and every request is verified by the server.'}
=======
          <p className="dashboard-hero-eyebrow text-xs font-medium">Cebu Technological University · Ginatilan</p>
          <h2 id="dashboard-welcome" className="type-section mt-4">{displayRole ? `${displayRole} workspace` : 'Welcome to your workspace'}</h2>
          <p className="dashboard-hero-text type-copy mt-3">
            One shared campus dashboard. The modules below follow your current access, and every request is verified by the server.
>>>>>>> origin/main
          </p>
          <button className="dashboard-hero-button mt-6 inline-flex min-h-11 items-center rounded-xl border px-4 py-2.5 text-sm font-semibold transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
            onClick={() => navigate('account')}>
            View my profile
          </button>
        </div>
        <div aria-hidden="true" className="dashboard-hero-ring absolute -right-20 -top-32 h-96 w-96 rounded-full" />
      </section>

<<<<<<< HEAD
      {isAdmin && (
        <section aria-labelledby="admin-capabilities">
          <div className="mb-4">
            <p className="dashboard-eyebrow">Administration</p>
            <h2 id="admin-capabilities" className="dashboard-heading mt-1 text-xl font-bold">What you can manage</h2>
            {!adminHasAvailableAction && (
              <p className="dashboard-muted mt-2 text-sm">
                Your Admin account needs activated account-management permissions before these tools can be used.
              </p>
            )}
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            {adminActions.map((action) => (
              <article key={action.id} className="dashboard-glass flex flex-col rounded-2xl p-5">
                <div className="flex items-start justify-between gap-3">
                  <h3 className="dashboard-heading font-semibold">{action.title}</h3>
                  <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${action.permitted ? 'dashboard-heading' : 'dashboard-muted'}`}>
                    {action.permitted ? 'Available' : 'Needs access'}
                  </span>
                </div>
                <p className="dashboard-muted mt-2 flex-1 text-sm leading-relaxed">{action.body}</p>
                <button
                  type="button"
                  className={`${primaryLink} mt-4 self-start ${action.permitted ? '' : 'opacity-50'}`}
                  disabled={!action.permitted}
                  onClick={() => action.permitted && navigate(action.view)}
                >
                  {action.action}
                  <DashboardIcon name="chevron" width={15} height={15} />
                </button>
              </article>
            ))}
          </div>
        </section>
      )}
=======
      <OnboardingNotice onOpen={() => navigate('semester-onboarding')} onOpenSemester={() => navigate('my-subjects')} />
>>>>>>> origin/main

      {widgets.length > 0 && (
        <section aria-labelledby="dashboard-glance">
          <h2 id="dashboard-glance" className="dashboard-heading type-section mb-4">At a glance</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {widgets.map((widget) => (
              <article key={widget.id} className="dashboard-glass flex flex-col rounded-2xl p-5">
                <h3 className="dashboard-heading type-card">{widget.title}</h3>
                <p className="dashboard-muted mt-1 flex-1 text-sm leading-relaxed">{widget.body}</p>
                <button type="button" className={`${primaryLink} mt-4 self-start`} onClick={() => navigate(widget.view)}>
                  {widget.action}
                  <DashboardIcon name="chevron" width={15} height={15} />
                </button>
              </article>
            ))}
          </div>
        </section>
      )}

      <section aria-labelledby="dashboard-modules">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
          <h2 id="dashboard-modules" className="dashboard-heading type-section">Your modules</h2>
          <p className="dashboard-muted text-xs">Shown from your effective permissions, never from role names.</p>
        </div>
        {modules.length === 0 ? <NoModules /> : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {modules.map((module) => {
              const entry = getModuleEntry(module);
              return <ModuleCard key={module.id} module={module} onOpen={() => navigate(entry.view, { tab: entry.tab })} />;
            })}
          </div>
        )}
      </section>
    </div>
  );
}

/** Fail closed: semester-dependent views stay closed while the onboarding state cannot be confirmed. */
function DashboardStateNotice({ onRetry }: { onRetry: () => void }) {
  return (
    <div role="alert" className="dashboard-error-block rounded-xl border p-4 text-sm">
      <p><span aria-hidden="true" className="mr-2 font-bold">!</span>We could not confirm your enrollment verification, so this page stays
        closed. Your profile and enrollment verification are still available.</p>
      <button type="button" className="dashboard-outline-button mt-3 inline-flex min-h-11 items-center rounded-lg border px-4 py-2 text-sm font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--db-focus)]" onClick={onRetry}>Try again</button>
    </div>
  );
}

function Profile() {
  const { session } = useDashboardContext();
  const { account, permissions } = session;
  return (
    <section className="dashboard-panel rounded-2xl border p-6 sm:p-8" aria-labelledby="profile-details">
      <h2 id="profile-details" className="dashboard-heading type-section mb-6">Account details</h2>
      <dl className="grid gap-6 text-sm sm:grid-cols-2">
        <div><dt className="dashboard-muted text-xs font-medium uppercase tracking-wider">CTU-G ID</dt><dd className="dashboard-heading type-id mt-2">{account.school_id}</dd></div>
        <div><dt className="dashboard-muted text-xs font-medium uppercase tracking-wider">Assigned roles</dt><dd className="dashboard-heading mt-2 font-semibold">{account.roles.join(', ') || 'None'}</dd></div>
        {session.role_context?.enabled && (
          <div><dt className="dashboard-muted text-xs font-medium uppercase tracking-wider">Active role context</dt>
            <dd className="dashboard-heading mt-2 font-semibold">{
              session.role_context.choices.find((r) => r.role_id === session.role_context?.active_role_id)?.role_name ?? 'Select a role'
            }</dd></div>)}
        <div><dt className="dashboard-muted text-xs font-medium uppercase tracking-wider">Session status</dt><dd className="dashboard-heading mt-2 font-semibold">Authenticated</dd></div>
        <div><dt className="dashboard-muted text-xs font-medium uppercase tracking-wider">Effective permission hints</dt><dd className="dashboard-heading type-statistic mt-2">{permissions.length}</dd></div>
      </dl>
      <EmailVerificationCard />
      <p className="dashboard-muted mt-7 border-t pt-4 text-xs leading-relaxed">
        Role names and permission hints never authorize an API call. Django verifies access on every protected request.
      </p>
    </section>
  );
}

export default function SessionDashboardPage() {
  const { session, view, navigate } = useDashboardContext();
  const { permissions } = session;
  const back = () => navigate('overview');
  // WF11-D17: a Student context opens semester-dependent views only after finalized onboarding.
  const gate = useStudentGate();
  const guard = guardFor(view, gate);
  useEffect(() => { if (guard === 'redirect') navigate(GATE_TARGET, { replace: true }); }, [guard, navigate]);

  if (!canOpenDashboardView(view, permissions)) return <AccessDenied onBack={back} />;
  if (guard === 'wait' || guard === 'redirect') {
    return <p role="status" className="dashboard-muted text-sm">Checking your enrollment verification…</p>;
  }
  if (guard === 'error') {
    return (
      <DashboardStateNotice onRetry={gate.refresh} />
    );
  }
  return (
    <RouteContent key={view} dashboard>
      <DashboardOutlet view={view} permissions={permissions} onBack={back} />
    </RouteContent>
  );
}

function DashboardOutlet({ view, permissions, onBack }: {
  view: DashboardView;
  permissions: readonly string[];
  onBack: () => void;
}) {
  if (view === 'overview') return <Overview />;
  if (view === 'account') return <Profile />;

  if (view === 'registration-review') {
    // AR-6C7D.1: fictional mock UI only; hard-disabled pending separate approval.
    if (REGISTRATION_REVIEW_UI_PREVIEW_ENABLED) return <RegistrationReviewPreview permissions={permissions} />;
    // AR-6C7E.1: decisions; only after independently approved frontend/backend activation.
    if (REGISTRATION_REVIEW_LIVE_API_ENABLED) return <RegistrationReviewLivePanel permissions={permissions} />;
    // WF-02.01 (D-31): read-only pending applications; Django rechecks every request.
    if (PENDING_APPLICATIONS_LIST_ENABLED) return <PendingApplicationsPanel />;
  }

  // WF-02.05 (D-69, D-70): account directory and status controls; Django rechecks every request.
<<<<<<< HEAD
  if (view === 'account-directory' && ACCOUNT_STATUS_ENABLED) return <AccountDirectoryPanel />;
  if (view === 'my-payments') return <FinancePage />;
  if (view === 'my-clearance') return <ClearancePage />;
  if (view === 'announcements') return <AnnouncementsPage />;
  if (view === 'notifications') return <NotificationsPage />;
  if (view === 'student-assistant') return <HelpPage />;
  if (view === 'account-settings') return <SettingsPage />;
  if (view === 'group-rating') return <GroupRatingPage />;
  // WF-03.01 (D-86): Technical Super Admin role assignments; Django rechecks every request.
  if (view === 'role-assignments' && ROLE_ASSIGNMENT_ENABLED) return <RoleAssignmentsPanel />;
=======
  if (view === 'account-directory' && ACCOUNT_DIRECTORY_ENABLED) return <AccountDirectoryPanel />;
  // WF-03.01 D-112: School operations ONLY, permission-gated and default-off.
  // This never exposes Role Assignments controls to School Admin.
  if (view === 'appointment-evidence' && APPOINTMENT_MANAGEMENT_ENABLED) return <AppointmentManagementPanel permissions={permissions} />;
  // MT-03 Access Control Management: Roles, Role assignments (WF-03.01), Role permissions (WF-03.02), Account
  // overrides (WF-03.03/04) and the Permission catalogue. Each tab needs its exact code and build flag; Django
  // re-checks every request. The item is 'shell' only when at least one tab flag is on (navigation.ts).
  if (view === 'access-control' && getDashboardItem('access-control').integration === 'shell') return <AccessControlPanel />;
  // MT-04: the account's own signature (clearance.signatures.self.manage); Django re-checks every request.
  if (view === 'my-signature' && SIGNATURES_ENABLED) return <MySignaturePanel />;
  // WF-03.05: read-only effective access and service state inspection.
  if (view === 'access-reviews' && EFFECTIVE_ACCESS_INSPECT_ENABLED) return <EffectiveAccessPanel permissions={permissions} />;
  // WF-03.06: read-only, default-off audit history for Technical Super Admin.
  if (view === 'access-audit' && ACCESS_AUDIT_ENABLED) return <AccessAuditPanel permissions={permissions} />;
  // WF-11.01: Draft school years and semesters only; default-off, Django rechecks every request.
  if (view === 'school-periods' && ACADEMIC_PERIODS_ENABLED) return <SchoolPeriodsPanel />;
  // Academic configuration foundation: default-off; each tab's exact code is re-checked by Django.
  if (view === 'academic-references' && ACADEMIC_CONFIGURATION_ENABLED) return <AcademicSettingsPanel />;
  // Semester organizational fee (School Admin): default-off; Django authorizes every request.
  if (view === 'semester-fees' && SEMESTER_FEE_CONFIGURATION_ENABLED) return <SemesterFeesPanel />;
  // WF-05.05: the Student's own onboarding and semester data; Django gates the data on finalization.
  if (view === 'semester-onboarding' && STUDENT_ONBOARDING_ENABLED) return <StudentOnboardingPanel />;
  if (view === 'my-subjects' && STUDENT_ONBOARDING_ENABLED) return <MySemesterPanel />;
  if (view === 'my-classes' && INSTRUCTOR_CLASS_LISTS_ENABLED) return <MyClassesPanel />;
  // WF-05.04 minimum: School Admin in-person CTU verification; Django authorizes every request.
  if (view === 'student-verification' && ENROLLMENT_VERIFICATION_ENABLED) return <EnrollmentVerificationPanel />;
>>>>>>> origin/main

  return <ModuleUnavailable onBack={onBack} />;
}
