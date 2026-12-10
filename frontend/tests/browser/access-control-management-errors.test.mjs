// MT-03 Access Control Management: one sidebar item, five mini-features, sub-tabs, custom roles with a fixed reason,
// custom-role assignment and the read-only catalogue. Every API call is mocked; no database, session or role change.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { scene } from './registrationHarness.mjs';
import { contrastReport, DASHBOARD_TEXT } from './contrastProbe.mjs';

for (const flag of ['ROLE_ASSIGNMENT', 'WF0302_ROLE_PERMISSIONS', 'WF0303_ACCOUNT_GRANTS', 'WF0304_ACCOUNT_RESTRICTIONS',
  'CUSTOM_ROLES', 'PERMISSION_CATALOGUE']) process.env[`VITE_WORKSPACE_${flag}_ENABLED`] = '1';

const TSA_CODES = ['access_control.admin_assignments.manage', 'access_control.role_permissions.manage',
  'access_control.account_permissions.manage', 'access_control.catalogue.read', 'access_control.roles.custom.manage'];
const ROOT = '/api/v1/admin/access-control/';
const VIEW = '/dashboard?view=access-control';
const session = (permissions = TSA_CODES) => ({ authenticated: true,
  account: { school_id: 'TSA-001', roles: ['Instructor', 'Admin', 'Technical Super Admin'] }, permissions });
const role = (id, name, overrides = {}) => ({ role_id: id, role_name: name, description: null, is_active: true, kind: 'system',
  protected: true, assigned_accounts: 2, active_permissions: 5, can_rename: false, ...overrides });
const SYSTEM = [role(1, 'Admin'), role(2, 'Instructor'), role(3, 'Student', { assigned_accounts: 40 })];
const LIBRARIAN = role(9, 'Librarian', { kind: 'custom', protected: false, description: 'Library clearance', assigned_accounts: 0,
  active_permissions: 0, can_rename: true });
const ACCOUNTS = [
  { account_id: 21, school_id: '2300121', full_name: 'Ana Cruz', is_active: true, roles: ['Student'], custom_roles: [],
    manageable: true, restriction: null },
  { account_id: 22, school_id: '0030222', full_name: 'Ben Reyes', is_active: true, roles: ['Admin', 'Instructor'], custom_roles: [],
    manageable: false, restriction: 'protected_account' },
];
const CATALOGUE = {
  results: [
    { permission_id: 1, permission_code: 'access_control.roles.custom.manage', permission_name: 'Manage custom roles', description: null,
      module_name: 'roles', action_name: 'manage', service_code: 'access_control', service_name: 'Access Control', status: 'Active',
      roles: ['Technical Super Admin'], protection: 'governance', custom_role_eligible: false,
      catalogue: { readiness: 'P', scope: 'GOV', grant_protection: 'GOV' } },
    { permission_id: 2, permission_code: 'clearance.messages.self.read', permission_name: 'Read own clearance messages', description: null,
      module_name: 'messages', action_name: 'read', service_code: 'clearance', service_name: 'Clearance', status: 'Active',
      roles: ['Student'], protection: 'ordinary', custom_role_eligible: true, catalogue: { readiness: 'P', scope: 'SELF', grant_protection: 'ORD' } },
  ],
  total: 2, catalogue_version: 'catalogue-v2.4',
  services: [{ service_code: 'access_control', service_name: 'Access Control', is_active: true },
    { service_code: 'clearance', service_name: 'Clearance', is_active: true }],
};

function server({ permissions = TSA_CODES, canManage = true, create = null, assign = null } = {}) {
  const state = { roles: [...SYSTEM, LIBRARIAN], posts: [] };
  const handle = async ({ path, request, respond, route }) => {
    if (path.endsWith('/auth/session/')) return respond(session(permissions));
    if (request.method() === 'POST') {
      const body = request.postDataJSON();
      state.posts.push({ path, body });
      if (path === `${ROOT}roles/`) {
        if (create) return respond(...create(body));
        const made = role(10, body.role_name, { kind: 'custom', protected: false, description: body.description, assigned_accounts: 0,
          active_permissions: 0, can_rename: true });
        state.roles = [...state.roles, made];
        return respond(made, 201);
      }
      const status = path.match(/roles\/(\d+)\/status\/$/);
      if (status) {
        const id = Number(status[1]);
        state.roles = state.roles.map((r) => (r.role_id === id ? { ...r, is_active: body.active } : r));
        return respond(state.roles.find((r) => r.role_id === id));
      }
      const change = path.match(/custom-role-assignments\/(\d+)\/(\d+)\/(assign|revoke)\/$/);
      if (change) {
        if (assign) return respond(...assign(body));
        return respond({ account_id: Number(change[1]), role_id: Number(change[2]), assigned: change[3] === 'assign' });
      }
      return route.abort('failed');
    }
    if (path === `${ROOT}roles/`) {
      const params = new URL(request.url()).searchParams;
      const rows = state.roles.filter((r) => !params.get('kind') || r.kind === params.get('kind'));
      return respond({ results: rows, can_manage: canManage });
    }
    if (path === `${ROOT}custom-role-assignments/`) return respond({ results: ACCOUNTS, page: 1, page_size: 20, has_next: false });
    if (path === `${ROOT}permission-catalogue/`) return respond(CATALOGUE);
    if (path === '/api/v1/admin/role-assignments/') return respond({ results: [], page: 1, page_size: 20, has_next: false });
    if (path === '/api/v1/admin/role-permissions/roles/') return respond({ roles: [{ role_id: 9, role_name: 'Librarian', is_active: true, protected: false, kind: 'custom' }] });
    if (path === '/api/v1/admin/role-permissions/roles/9/permissions/') {
      return respond({ role_id: 9, role_name: 'Librarian', permissions: [
        { permission_id: 1, permission_code: 'access_control.roles.custom.manage', permission_name: 'Manage custom roles', service_code: 'access_control',
          service_name: 'Access Control', description: null, assigned: false, change_allowed: false, protection: 'governance' },
        { permission_id: 2, permission_code: 'clearance.messages.self.read', permission_name: 'Read own clearance messages', service_code: 'clearance',
          service_name: 'Clearance', description: null, assigned: false, change_allowed: true, protection: null },
      ] });
    }
    return respond({ error: { code: 'not_found' } }, 404);
  };
  return { state, handle };
}

test('one sidebar item opens five mini-features; former links open their tab', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await page.getByRole('heading', { name: 'Access control management', level: 1 }).waitFor();
    const sidebar = await page.locator('#workspace-sidebar').innerText();
    for (const gone of ['Role permissions', 'Account overrides', 'Account restrictions', 'Permission catalogue']) {
      assert.ok(!sidebar.includes(gone), `${gone} must be a tab, not a sidebar link`);
    }
    const managementTabs = page.getByRole('tablist', { name: 'Access control management' });
    await managementTabs.waitFor();
    const tabs = await managementTabs.getByRole('tab').allInnerTexts();
    assert.deepEqual(tabs, ['Roles', 'Role assignments', 'Role permissions', 'Account overrides', 'Permission catalogue']);
    // Keyboard: arrows move the selection; the sub-tabs are a third level.
    await page.getByRole('tab', { name: 'Roles' }).focus();
    await page.keyboard.press('ArrowRight');
    await page.getByRole('heading', { name: 'Role assignments', level: 2 }).waitFor();
    const sub = await page.getByRole('tablist', { name: 'Role assignment type' }).getByRole('tab').allInnerTexts();
    assert.deepEqual(sub, ['School Admin', 'Custom roles']);
    assert.match(page.url(), /tab=assignments/);
    await page.getByRole('tab', { name: 'Account overrides' }).click();
    assert.deepEqual(await page.getByRole('tablist', { name: 'Account override type' }).getByRole('tab').allInnerTexts(),
      ['Allow (Grant)', 'Deny and revoke']);
  }, VIEW);
  await scene(fake.handle, async (page) => {
    await page.getByRole('heading', { name: 'Permission catalogue', level: 2 }).waitFor();
    assert.equal(await page.getByRole('tab', { name: 'Permission catalogue' }).getAttribute('aria-selected'), 'true');
  }, '/dashboard?view=permission-catalogue');
  await scene(fake.handle, async (page) => {
    await page.getByRole('tab', { name: 'Deny and revoke' }).waitFor();
    assert.equal(await page.getByRole('tab', { name: 'Deny and revoke' }).getAttribute('aria-selected'), 'true');
  }, '/dashboard?view=account-restrictions');
});

test('a School Admin never sees Access control management, and the address is refused', async () => {
  await scene(server({ permissions: ['accounts.school_accounts.read', 'accounts.registration_requests.read'] }).handle, async (page) => {
    await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
    assert.ok(!(await page.locator('#workspace-sidebar').innerText()).toLowerCase().includes('access control'));
  }, VIEW);
});

test('roles: system roles are protected; creating a custom role needs a valid name and a fixed reason', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    const table = page.getByRole('table', { name: 'Roles' });
    await table.waitFor();
    const text = await table.innerText();
    for (const expected of ['System · Protected', 'Librarian', 'Custom', 'Library clearance']) assert.ok(text.includes(expected), expected);
    assert.equal(await page.getByRole('button', { name: 'Edit Student' }).count(), 0);
    assert.equal(await page.getByRole('button', { name: /Delete/ }).count(), 0);
    await page.getByRole('button', { name: 'Create custom role' }).click();
    await page.getByLabel('Role name', { exact: true }).fill('Admin!');
    await page.getByLabel('Description', { exact: true }).fill('Library clearance desk');
    await page.getByRole('button', { name: 'Continue' }).click();
    await page.getByText(/2 to 50 letters/).first().waitFor();
    await page.getByLabel('Role name', { exact: true }).fill('Records Office');
    await page.getByRole('button', { name: 'Continue' }).click();
    await page.getByRole('heading', { name: 'Create Records Office?' }).waitFor();
    await page.getByRole('combobox', { name: /Reason/ }).selectOption('');
    await page.getByRole('button', { name: 'Create role' }).click();
    await page.getByText('Choose a reason.').waitFor();
    assert.equal(fake.state.posts.length, 0);
    await page.getByRole('combobox', { name: /Reason/ }).selectOption('assignment_change');
    await page.getByRole('button', { name: 'Create role' }).click();
    await page.getByRole('status').filter({ hasText: 'Custom role Records Office was created with no permissions.' }).waitFor();
    assert.deepEqual(fake.state.posts, [{ path: `${ROOT}roles/`, body: { role_name: 'Records Office', description: 'Library clearance desk', reason: 'assignment_change' } }]);
  }, VIEW);
});

test('roles: a duplicate name is refused with fixed copy inside the dialog; deactivation states its effect', async () => {
  const fake = server({ create: () => [{ error: { code: 'access_control_conflict', reason: 'role_exists', message: 'PRIVATE' } }, 409] });
  await scene(fake.handle, async (page) => {
    await page.getByRole('button', { name: 'Create custom role' }).click();
    await page.getByLabel('Role name', { exact: true }).fill('librarian');
    await page.getByLabel('Description', { exact: true }).fill('Duplicate attempt');
    await page.getByRole('button', { name: 'Continue' }).click();
    await page.getByRole('button', { name: 'Create role' }).click();
    const alert = page.getByRole('dialog').getByRole('alert');
    await alert.waitFor();
    assert.match(await alert.innerText(), /already exists/);
    assert.ok(!(await page.locator('body').innerText()).includes('PRIVATE'));
    assert.equal(fake.state.posts.length, 1);
    await page.getByRole('button', { name: 'Cancel' }).click();
    await page.getByRole('button', { name: 'Cancel' }).click();
    await page.getByRole('button', { name: 'Deactivate Librarian' }).click();
    assert.match(await page.getByRole('dialog').innerText(), /lose its permissions immediately and are signed out.*nothing is deleted/s);
    await page.getByRole('combobox', { name: /Reason/ }).selectOption('policy_enforcement');
    await page.getByRole('button', { name: 'Deactivate role' }).click();
    await page.getByRole('status').filter({ hasText: 'Librarian was deactivated.' }).waitFor();
    assert.deepEqual(fake.state.posts[1].body, { active: false, expected_active: true, reason: 'policy_enforcement' });
  }, VIEW);
});

test('custom-role assignment: table columns, protected accounts read only, one confirmed change with a reason', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await page.getByRole('tab', { name: 'Custom roles' }).click();
    const table = page.getByRole('table', { name: 'Accounts and custom roles' });
    await table.waitFor();
    const headers = await table.locator('thead th').allInnerTexts();
    assert.deepEqual(headers.map((h) => h.trim().toLowerCase()), ['ctu-g id', 'full name', 'assigned roles', 'status', 'actions']);
    assert.match(await table.innerText(), /Protected account/);
    assert.equal(await page.getByRole('button', { name: 'Manage custom roles for CTU-G ID 0030222' }).count(), 0);
    await page.getByRole('button', { name: 'Manage custom roles for CTU-G ID 2300121' }).click();
    await page.getByRole('button', { name: 'Assign Librarian' }).click();
    await page.getByRole('heading', { name: 'Assign Librarian?' }).waitFor();
    await page.getByRole('button', { name: 'Assign role' }).click();
    await page.getByRole('status').filter({ hasText: 'Librarian was assigned to Ana Cruz.' }).waitFor();
    assert.deepEqual(fake.state.posts, [{ path: `${ROOT}custom-role-assignments/21/9/assign/`, body: { expected_present: false, reason: 'assignment_change' } }]);
  }, `${VIEW}&tab=assignments`);
});

test('an uncertain assignment result pauses changes until reload', async () => {
  const fake = server({ assign: () => [{ account_id: 21, role_id: 9, assigned: false }] });
  await scene(fake.handle, async (page) => {
    await page.getByRole('tab', { name: 'Custom roles' }).click();
    await page.getByRole('button', { name: 'Manage custom roles for CTU-G ID 2300121' }).click();
    await page.getByRole('button', { name: 'Assign Librarian' }).click();
    await page.getByRole('button', { name: 'Assign role' }).click();
    await page.getByRole('dialog').getByRole('alert').filter({ hasText: /could not confirm/ }).waitFor();
    await page.getByRole('button', { name: 'Cancel' }).click();
    await page.getByRole('button', { name: 'Close' }).click();
    assert.equal(await page.getByRole('button', { name: 'Manage custom roles for CTU-G ID 2300121' }).isDisabled(), true);
    assert.equal(fake.state.posts.length, 1);
  }, `${VIEW}&tab=assignments`);
});

test('role permissions: grouped by service with protection markers; a grant needs a reason', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await page.getByRole('tab', { name: 'Role permissions' }).click();
    await page.getByRole('heading', { name: /Clearance/, level: 4 }).waitFor();
    // v2.7 (ACM-03): manageable permissions are listed by default; protected ones sit in a separate expandable section.
    assert.equal(await page.getByRole('list', { name: 'Access Control protected permissions' }).isVisible(), false);
    await page.getByText('Protected and unavailable permissions (1)').click();
    await page.getByRole('heading', { name: /Access Control/, level: 4 }).waitFor();
    const guarded = page.getByRole('list', { name: 'Access Control protected permissions' });
    assert.match(await guarded.innerText(), /Governance · Protected/);
    assert.equal(await guarded.getByRole('button').count(), 0); // never offered for change
    await page.getByRole('button', { name: 'Grant clearance.messages.self.read' }).click();
    await page.getByRole('button', { name: 'Confirm change' }).click();
    await page.getByText('Choose a reason.').waitFor();
    assert.equal(fake.state.posts.length, 0);
  }, `${VIEW}&tab=permissions`);
});

test('the permission catalogue is read only with filters and associated roles', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    const table = page.getByRole('table', { name: 'Permission catalogue' });
    await table.waitFor();
    const text = await table.innerText();
    for (const expected of ['Governance · Protected', 'Custom-role eligible', 'Technical Super Admin', 'Student']) assert.ok(text.includes(expected), expected);
    await page.getByLabel('Classification', { exact: true }).selectOption('governance');
    assert.equal(await table.locator('tbody tr').count(), 1);
    assert.equal(await page.getByRole('button', { name: /Grant|Revoke|Edit|Delete/ }).count(), 0);
    assert.match(await page.locator('main').innerText(), /catalogue-v2\.4/);
    assert.equal(fake.state.posts.length, 0);
  }, `${VIEW}&tab=catalogue`);
});

test('responsive 360–1440px in Light, System-dark and Dark with AA contrast on Roles and the catalogue', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    for (const [preference, scheme] of [['light', 'light'], ['system', 'dark'], ['dark', 'dark']]) {
      await page.emulateMedia({ colorScheme: scheme });
      await page.evaluate((v) => localStorage.setItem('ctug-theme', v), preference);
      for (const width of [360, 768, 1024, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        for (const [tab, row] of [['roles', /^Librarian$/], ['catalogue', /^Manage custom roles\b/]]) {
          await page.goto(`${new URL(page.url()).origin}${VIEW}&tab=${tab}`);
          await page.getByRole('table').getByRole('cell', { name: row }).waitFor();
          await page.evaluate(() => document.fonts.ready.then(() => undefined));
          const layout = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
          assert.ok(layout.scroll <= layout.width, `${preference} ${width}px ${tab} overflow ${layout.scroll}`);
          for (const { text, ratio } of await contrastReport(page, `${DASHBOARD_TEXT}, main td, main th, [role="tab"]`)) {
            assert.ok(ratio >= 4.5, `${preference} ${width}px ${tab} "${text}" ${ratio.toFixed(2)}`);
          }
        }
      }
    }
    assert.equal(fake.state.posts.length, 0);
  }, VIEW, { reducedMotion: 'reduce' });
});
