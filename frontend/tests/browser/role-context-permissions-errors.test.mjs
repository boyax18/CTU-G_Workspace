import assert from 'node:assert/strict';
import { test } from 'node:test';
import { scene } from './registrationHarness.mjs';

process.env.VITE_WORKSPACE_WF0302_ROLE_PERMISSIONS_ENABLED = '1';

const ROOT = '/api/v1/admin/role-permissions/';
const view = '/dashboard?view=role-permissions';
const session = { authenticated: true, account: { school_id: 'TEST-ADMIN', roles: ['Admin', 'Technical Super Admin'] },
  permissions: ['access_control.role_permissions.manage'], role_context: { enabled: true, active_role_id: 2,
    choices: [{ role_id: 1, role_name: 'Admin' }, { role_id: 2, role_name: 'Technical Super Admin' }] } };

test('role permission selection clears the old directory and waits for the requested role', async () => {
  const loadInstructor = Promise.withResolvers();
  const roles = [{ role_id: 1, role_name: 'Admin', is_active: true, protected: true },
    { role_id: 3, role_name: 'Instructor', is_active: true, protected: false }];
  await scene(async ({ path, respond }) => {
    if (path.endsWith('/auth/session/')) return respond(session);
    if (path === `${ROOT}roles/`) return respond({ roles });
    const match = path.match(/roles\/(1|3)\/permissions\/$/);
    if (!match) return respond({}, 404);
    const role = roles.find(item => item.role_id === Number(match[1]));
    if (!role.protected) await loadInstructor.promise;
    return respond({ role_id: role.role_id, role_name: role.role_name, permissions: [{ permission_id: 1,
      permission_code: role.protected ? 'academic.periods.manage' : 'clearance.assignments.self.read',
      permission_name: 'Test permission', service_code: 'academic', assigned: true, change_allowed: !role.protected }] });
  }, async (page) => {
    try {
      await page.getByText('academic.periods.manage', { exact: true }).waitFor();
      const filter = page.getByRole('searchbox', { name: 'Filter permissions' });
      await filter.fill('periods');
      // MT-03: a searchable role selector (filter box + native select) replaces the role buttons.
      await page.getByRole('combobox', { name: 'Role', exact: true }).selectOption('3');
      await page.getByText('Loading permissions…', { exact: true }).waitFor();
      assert.equal(await filter.inputValue(), '');
      assert.equal(await page.getByText('academic.periods.manage', { exact: true }).count(), 0);
      loadInstructor.resolve();
      await page.getByText('clearance.assignments.self.read', { exact: true }).first().waitFor(); // also in the button's accessible name
      assert.equal(await page.getByRole('button', { name: 'Revoke clearance.assignments.self.read', exact: true }).isEnabled(), true);
    } finally { loadInstructor.resolve(); }
  }, view);
});

test('a refused role switch returns the selector to the confirmed role', async () => {
  const reply = Promise.withResolvers();
  await scene(async ({ path, respond }) => {
    if (path.endsWith('/auth/session/')) return respond(session);
    if (path.endsWith('/auth/role-context/')) {
      await reply.promise;
      return respond({ error: { code: 'access_denied' } }, 403);
    }
    return respond({}, 404);
  }, async (page, seen) => {
    try {
      const selector = page.getByLabel('Active role');
      await selector.selectOption('1');
      await page.getByText('Confirming selected role…', { exact: true }).waitFor();
      assert.equal(await selector.inputValue(), '1');
      assert.equal(await selector.isDisabled(), true);
      reply.resolve();
      await page.getByRole('alert').filter({ hasText: /Role switch was refused/ }).waitFor();
      assert.equal(await selector.inputValue(), '2');
      assert.equal(seen.mutations.filter((item) => item.path.endsWith('/auth/role-context/')).length, 1);
    } finally { reply.resolve(); }
  }, '/dashboard');
});
