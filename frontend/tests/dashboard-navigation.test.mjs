import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const hooks = registerHooks({
  load(url, context, nextLoad) {
    if (url.endsWith('.ts')) {
      const { outputText } = ts.transpileModule(readFileSync(new URL(url), 'utf8'), {
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ESNext },
      });
      return { format: 'module', source: outputText, shortCircuit: true };
    }
    return nextLoad(url, context);
  },
});
const nav = await import('../src/features/dashboard/navigation.ts');
hooks.deregister();
const {
  DASHBOARD_NAV_ITEMS, DASHBOARD_NAV_GROUPS, getVisibleDashboardItems, getVisibleNavGroups,
  canOpenDashboardView, getDashboardView, getDashboardHref, getDashboardItem, getDashboardGroup,
  getVisibleDashboardModules, getActiveDashboardFeature, getModuleEntry,
} = nav;

const catalogue = JSON.parse(readFileSync(new URL('../../backend/apps/access_control/catalogue/v2_0.json', import.meta.url), 'utf8'));
const catalogueCodes = new Set(catalogue.permissions.map((permission) => permission.permission_code));
// Catalogue v2.3 adds three exact codes (owner-authorized local development; independent review OPEN).
const v23 = JSON.parse(readFileSync(new URL('../../review_only/academic_settings_v2_3/v2_3_delta.json', import.meta.url), 'utf8'));
for (const op of v23.operations) if (op.op === 'add_permission') catalogueCodes.add(op.permission.permission_code);
// Catalogue v2.4 (MT-03) adds access_control.roles.custom.manage (owner local-development authorization; review OPEN).
const v24 = JSON.parse(readFileSync(new URL('../../review_only/access_control_v2_4/v2_4_delta.json', import.meta.url), 'utf8'));
for (const op of v24.operations) if (op.op === 'add_permission') catalogueCodes.add(op.permission.permission_code);
const bindings = (role) => catalogue.default_bindings.filter((binding) => binding.role_name === role).map((binding) => binding.permission_code);

const ids = (permissions) => getVisibleDashboardItems(permissions).map((item) => item.id);
const groups = (permissions, placement) => getVisibleNavGroups(permissions, placement).map((group) => group.id);
const READ = 'accounts.registration_requests.read';
// WF-03.01 D-110/D-112 defines these two staged codes outside the pinned catalogue.
const APPOINTMENT_CODES = ['access_control.appointments.record', 'access_control.appointments.verify'];

test('every navigation permission is in the catalogue or the D-112 appointment policy', () => {
  for (const item of DASHBOARD_NAV_ITEMS) {
    if (item.id === 'appointment-evidence') {
      assert.deepEqual(item.requiredAny, APPOINTMENT_CODES);
      continue;
    }
    for (const code of item.requiredAny ?? []) assert.ok(catalogueCodes.has(code), `${item.id}: ${code}`);
  }
});

test('staged appointment navigation requires an exact appointment permission and remains planned', () => {
  const view = 'appointment-evidence';
  assert.equal(getDashboardItem(view).integration, 'planned');
  assert.equal(getDashboardGroup(view).id, 'account-operations');
  for (const code of APPOINTMENT_CODES) assert.ok(canOpenDashboardView(view, [code]));
  for (const role of ['Admin', 'Technical Super Admin', 'Instructor', 'Treasurer', 'Student']) {
    assert.equal(canOpenDashboardView(view, bindings(role)), false, role);
  }
  assert.equal(canOpenDashboardView(view, APPOINTMENT_CODES.map(code => `Deny:${code}`)), false);
});

test('ids are unique and every item belongs to a known group', () => {
  const seen = new Set(DASHBOARD_NAV_ITEMS.map((item) => item.id));
  assert.equal(seen.size, DASHBOARD_NAV_ITEMS.length);
  const groupIds = new Set(DASHBOARD_NAV_GROUPS.map((group) => group.id));
  for (const item of DASHBOARD_NAV_ITEMS) assert.ok(groupIds.has(item.group), item.id);
});

test('no grants shows only the dashboard and the profile', () => {
  assert.deepEqual(ids([]), ['overview', 'account', 'student-assistant']);
  assert.deepEqual(groups([], 'main'), ['overview']);
  assert.deepEqual(groups([], 'utility'), ['account']);
});

test('role names do not authorize any module', () => {
  assert.deepEqual(ids(['Admin', 'Student', 'Treasurer', 'Technical Super Admin']), ['overview', 'account', 'student-assistant']);
});

<<<<<<< HEAD
test('the exact registration read grant reveals Applicant reviews under Account operations', () => {
  assert.deepEqual(ids([READ]), ['overview', 'registration-review', 'account', 'student-assistant']);
=======
test('the exact registration read grant reveals Applicant reviews under Account management', () => {
  assert.deepEqual(ids([READ]), ['overview', 'registration-review', 'account']);
>>>>>>> origin/main
  assert.deepEqual(groups([READ], 'main'), ['overview', 'account-operations']);
  assert.equal(getDashboardItem('registration-review').label, 'Applicant reviews');
  assert.equal(getDashboardGroup('registration-review').label, 'Account management');
  assert.equal(canOpenDashboardView('registration-review', []), false);
  assert.equal(canOpenDashboardView('registration-review', ['accounts.registration_requests.approve']), false);
});

test('explicit deny text is not transformed into a grant by the frontend', () => {
  assert.deepEqual(ids([`Deny:${READ}`]), ['overview', 'account', 'student-assistant']);
});

test('School Admin catalogue defaults show no Access control, Security or System links (v0.1 §8)', () => {
  const admin = bindings('Admin');
  assert.ok(admin.includes(READ));
  const visible = groups(admin, 'main');
  for (const forbidden of ['access-control', 'security-audit', 'system-operations']) assert.ok(!visible.includes(forbidden), forbidden);
  assert.ok(visible.includes('account-operations'));
});

test('Super Admin (Admin + Technical Super Admin grants) inherits School Admin operations and adds governance', () => {
  const both = [...bindings('Admin'), ...bindings('Technical Super Admin')];
  const visible = groups(both, 'main');
  for (const expected of ['account-operations', 'access-control', 'security-audit', 'system-operations']) {
    assert.ok(visible.includes(expected), expected);
  }
  // The governance role alone does not carry the School Admin operations.
  assert.ok(!groups(bindings('Technical Super Admin'), 'main').includes('account-operations'));
});

test('multi-role permissions produce one deduplicated tree', () => {
  const merged = [...bindings('Student'), ...bindings('Treasurer'), ...bindings('Student')];
  const visible = ids(merged);
  assert.equal(new Set(visible).size, visible.length);
  const tree = getVisibleNavGroups(merged, 'main').flatMap((group) => group.items.map((item) => item.id));
  assert.equal(new Set(tree).size, tree.length);
  assert.ok(visible.includes('my-payments') && visible.includes('payments'));
});

test('groups with no permitted links are hidden', () => {
  for (const group of getVisibleNavGroups(['finance.payments.read'], 'main')) assert.ok(group.items.length > 0, group.id);
  assert.deepEqual(groups(['finance.payments.read'], 'main'), ['overview', 'financial-management']);
});

test('unfinished modules are marked planned; only working views are shell', () => {
  const working = DASHBOARD_NAV_ITEMS.filter((item) => item.integration === 'shell').map((item) => item.id);
  assert.deepEqual(working, ['overview', 'my-clearance', 'my-payments', 'group-rating', 'announcements', 'notifications', 'account', 'account-settings', 'student-assistant']);
});

test('querystring view is parsed only from known route keys', () => {
  assert.equal(getDashboardView('?view=account'), 'account');
  assert.equal(getDashboardView('?view=registration-review'), 'registration-review');
  assert.equal(getDashboardView('?view=unknown'), 'overview');
  assert.equal(getDashboardView(''), 'overview');
});

test('links stay within the single shared dashboard route', () => {
  assert.equal(getDashboardHref('overview'), '/dashboard');
  assert.equal(getDashboardHref('account'), '/dashboard?view=account');
  assert.equal(getDashboardHref('role-permissions'), '/dashboard?view=role-permissions');
});

test('primary modules retain every visible route under the same effective grants', () => {
  const scenarios = [
    [], [`Deny:${READ}`], [READ], ['clearance.assignments.self.read'],
    ...['Student', 'Instructor', 'Treasurer', 'Admin', 'Technical Super Admin'].map(bindings),
    [...bindings('Student'), ...bindings('Instructor'), READ],
    [...bindings('Admin'), ...bindings('Technical Super Admin')],
    DASHBOARD_NAV_ITEMS.flatMap((item) => item.requiredAny ?? []),
  ];
  for (const grants of scenarios) {
    const modules = getVisibleDashboardModules(grants);
    const destinations = modules.flatMap((module) => module.features);
    const formerlyVisible = getVisibleDashboardItems(grants).filter((item) => item.group !== 'account');
    assert.deepEqual(new Set(destinations.map((feature) => feature.view)), new Set(formerlyVisible.map((item) => item.id)));
    for (const module of modules) {
      assert.ok(module.features.length > 0);
      assert.ok(canOpenDashboardView(getModuleEntry(module).view, grants));
      for (const feature of module.features) assert.equal(feature.integration, getDashboardItem(feature.view).integration);
    }
  }
});

test('Group rating has its own primary module and keeps its existing requirement and planned route', () => {
  const grants = ['clearance.assignments.self.read', 'group_rating.sheets.assigned.read'];
  const modules = getVisibleDashboardModules(grants);
  assert.deepEqual(modules.map((module) => module.label), ['Dashboard', 'Academic services', 'Group rating']);
  const rating = getModuleEntry(modules[2]);
  assert.equal(rating.view, 'group-rating');
  assert.equal(rating.integration, 'planned');
  assert.equal(getDashboardHref(rating.view), '/dashboard?view=group-rating');
  assert.equal(getVisibleDashboardModules(grants.slice(0, 1)).some((module) => module.id === 'group-rating'), false);
});

test('Academic configuration exposes all seven features without inventing new routes or tab grants', () => {
  const full = ['academic.periods.manage', 'academic.courses.manage', 'academic.sections.manage',
    'clearance.subjects.manage', 'clearance.teaching_assignments.manage', 'finance.fee_schedule.manage'];
  const module = getVisibleDashboardModules(full).find(({ id }) => id === 'academic-configuration');
  assert.deepEqual(module.features.map(({ label }) => label), ['School years & semesters', 'Courses', 'Subjects',
    'Class sections', 'Curriculum', 'Instructor subject assignments', 'Set organizational fee']);
  const subjectsOnly = getVisibleDashboardModules(['clearance.subjects.manage']).find(({ id }) => id === 'academic-configuration');
  assert.equal(getActiveDashboardFeature(subjectsOnly.features, 'academic-references', '?tab=curricula').id, 'subjects');
  assert.equal(getDashboardHref('academic-references', 'subjects'), '/dashboard?view=academic-references&tab=subjects');
  assert.equal(getDashboardHref('semester-fees'), '/dashboard?view=semester-fees');
});
