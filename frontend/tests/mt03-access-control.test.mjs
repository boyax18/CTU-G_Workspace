// MT-03 Access Control Management: navigation, strict clients and fixed copy.
// Every request is mocked. The MT-03 build flags are switched on for this import only (they are off by default).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const FLAGS = /import\.meta\.env\?\.VITE_WORKSPACE_(CUSTOM_ROLES|PERMISSION_CATALOGUE)_ENABLED/g;
const hooks = registerHooks({
  load(url, _context, nextLoad) {
    if (url.endsWith('.ts')) {
      const source = readFileSync(new URL(url), 'utf8').replace(FLAGS, "'1'");
      const { outputText } = ts.transpileModule(source, {
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ESNext },
      });
      return { format: 'module', source: outputText, shortCircuit: true };
    }
    return nextLoad(url);
  },
});
const nav = await import('../src/features/dashboard/navigation.ts');
const acm = await import('../src/features/access-control/accessControlManagementApi.ts');
const errors = await import('../src/features/access-control/accessControlErrors.ts');
hooks.deregister();

const src = (path) => readFileSync(new URL(`../src/${path}`, import.meta.url), 'utf8');
const CUSTOM = 'access_control.roles.custom.manage';

/** A fetch mock: the CSRF bootstrap answers itself; every other call is recorded and answered by `respond`. */
async function withFetch(respond, run) {
  const before = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (path, init = {}) => {
    if (path === '/api/v1/auth/csrf/') return { ok: true, status: 200, json: async () => ({ csrfToken: 't'.repeat(32) }) };
    const call = { path, method: init.method ?? 'GET', body: init.body ? JSON.parse(init.body) : undefined };
    calls.push(call);
    const [status, body] = respond(call);
    return { ok: status >= 200 && status < 300, status, json: async () => body };
  };
  try { await run(calls); } finally { globalThis.fetch = before; }
}

const role = (overrides = {}) => ({ role_id: 9, role_name: 'Librarian', description: 'Library clearance', is_active: true,
  kind: 'custom', protected: false, assigned_accounts: 0, active_permissions: 0, can_rename: true, ...overrides });

// ---- Navigation ---------------------------------------------------------------------------------------------

test('Access control is one sidebar item; former item ids open their tab', () => {
  const accessItems = nav.DASHBOARD_NAV_ITEMS.filter((i) => i.group === 'access-control').map((i) => i.id);
  assert.deepEqual(accessItems, ['access-control', 'service-management']); // service management stays a planned placeholder
  const item = nav.getDashboardItem('access-control');
  assert.ok(item.requiredAny.includes(CUSTOM) && item.requiredAny.includes('access_control.catalogue.read'));
  assert.equal(item.integration, 'shell'); // a tab flag is on in this test build
  for (const [legacy, tab] of [['role-assignments', 'assignments'], ['role-permissions', 'permissions'],
    ['account-overrides', 'overrides'], ['account-restrictions', 'overrides'], ['permission-catalogue', 'catalogue']]) {
    assert.equal(nav.getDashboardView(`?view=${legacy}`), 'access-control', legacy);
    assert.equal(nav.accessControlTabFromSearch(`?view=${legacy}`), tab, legacy);
  }
  assert.equal(nav.accessControlTabFromSearch('?view=access-control&tab=catalogue'), 'catalogue');
  assert.equal(nav.accessControlTabFromSearch('?view=access-control&tab=everything'), null);
  // School Admin operations never open Access Control Management.
  assert.equal(nav.canOpenDashboardView('access-control', ['accounts.school_accounts.read', 'academic.periods.manage']), false);
});

// ---- MT-03 clients ------------------------------------------------------------------------------------------

test('role names, descriptions and searches follow the server rules', () => {
  assert.equal(acm.cleanRoleName('  Library   Clerk '), 'Library Clerk');
  for (const bad of ['L', '1Library', 'Library!', 'Librarian-', 'Bibliotecária', 'x'.repeat(51)]) assert.equal(acm.cleanRoleName(bad), null, bad);
  assert.equal(acm.cleanRoleName("Dean's Office (Main)"), "Dean's Office (Main)");
  assert.equal(acm.cleanDescription('ab'), null);
  assert.equal(acm.cleanDescription('Line\u0007bell'), null);
  assert.equal(acm.cleanDescription('  Library   clearance  '), 'Library clearance');
  assert.equal(acm.cleanSearch(''), '');
  assert.equal(acm.cleanSearch('a b c d e f'), null);
  assert.equal(acm.cleanSearch('café'), null);
});

test('role lists parse strictly: a system role is always protected, ids are unique', async () => {
  const good = { results: [role(), role({ role_id: 1, role_name: 'Student', kind: 'system', protected: true, description: null, can_rename: false })], can_manage: true };
  await withFetch(() => [200, good], async (calls) => {
    const list = await acm.listRoles({ q: 'lib', status: 'active', kind: 'custom' });
    assert.equal(list.results.length, 2);
    assert.equal(calls[0].path, '/api/v1/admin/access-control/roles/?q=lib&status=active&kind=custom');
  });
  for (const bad of [{ results: [role({ kind: 'system', protected: false })], can_manage: true },
    { results: [role(), role()], can_manage: true }, { results: [role({ assigned_accounts: -1 })], can_manage: true }, { results: [] }]) {
    await withFetch(() => [200, bad], async () => { await assert.rejects(acm.listRoles(), (e) => e.code === 'invalid_response'); });
  }
});

test('custom-role writes send one request with exact fields and a fixed reason code', async () => {
  await withFetch((call) => [call.path.endsWith('/status/') ? 200 : 201, role({ is_active: !call.path.endsWith('/status/') })], async (calls) => {
    await acm.createRole('Librarian', 'Library clearance', 'assignment_change');
    assert.deepEqual(calls[0], { path: '/api/v1/admin/access-control/roles/', method: 'POST',
      body: { role_name: 'Librarian', description: 'Library clearance', reason: 'assignment_change' } });
    await acm.setRoleStatus(role(), false, 'policy_enforcement');
    assert.deepEqual(calls[1].body, { active: false, expected_active: true, reason: 'policy_enforcement' });
  });
  await withFetch(() => [200, role()], async (calls) => {
    await acm.updateRole(role(), { description: 'Library and archives' }, 'correction');
    assert.deepEqual(calls[0].body, { description: 'Library and archives', expected_role_name: 'Librarian',
      expected_description: 'Library clearance', reason: 'correction' });
  });
  await withFetch(() => [201, role()], async (calls) => {
    await assert.rejects(acm.createRole('Librarian', 'Library clearance', 'because I said so'));
    assert.equal(calls.length, 0); // free text never leaves the browser
  });
  await withFetch(() => [201, { role_id: 9 }], async () => {
    await assert.rejects(acm.createRole('Librarian', 'Library clearance', 'assignment_change'), (e) => e.outcomeUnknown === true);
  });
});

test('custom-role assignment changes are exact, and conflicts keep their fixed reason', async () => {
  await withFetch(() => [200, { account_id: 5, role_id: 9, assigned: true }], async (calls) => {
    await acm.changeCustomRole(5, 9, 'assign', 'assignment_change');
    assert.deepEqual(calls[0], { path: '/api/v1/admin/access-control/custom-role-assignments/5/9/assign/', method: 'POST',
      body: { expected_present: false, reason: 'assignment_change' } });
  });
  await withFetch(() => [200, { account_id: 5, role_id: 9, assigned: true }], async () => {
    await assert.rejects(acm.changeCustomRole(5, 9, 'revoke', 'assignment_change'), (e) => e.code === 'outcome_unknown');
  });
  await withFetch(() => [409, { error: { code: 'access_control_conflict', reason: 'protected_account', message: 'x' } }], async () => {
    await assert.rejects(acm.changeCustomRole(5, 9, 'assign', 'assignment_change'), (e) => {
      assert.equal(e.reasonCode, 'protected_account');
      assert.match(errors.accessErrorText(e), /School Admin, Technical Super Admin and your own account/);
      return true;
    });
  });
  const row = { account_id: 5, school_id: '2300123', full_name: 'Ana Cruz', is_active: true, roles: ['Student', 'Librarian'],
    custom_roles: [{ role_id: 9, role_name: 'Librarian', is_active: true }], manageable: true, restriction: null };
  await withFetch(() => [200, { results: [row, { ...row, account_id: 6, manageable: false, restriction: 'protected_account' }], page: 1, has_next: false }], async (calls) => {
    const page = await acm.listCustomRoleAssignments('ana', 1);
    assert.equal(page.results.length, 2);
    assert.equal(calls[0].path, '/api/v1/admin/access-control/custom-role-assignments/?q=ana&page=1');
  });
  await withFetch(() => [200, { results: [{ ...row, manageable: true, restriction: 'no_base_role' }], page: 1, has_next: false }], async () => {
    await assert.rejects(acm.listCustomRoleAssignments('', 1), (e) => e.code === 'invalid_response');
  });
});

test('the permission catalogue is read only and parses protection and eligibility', async () => {
  const entry = { permission_id: 3, permission_code: 'clearance.messages.self.read', permission_name: 'Read own clearance messages',
    description: null, module_name: 'messages', action_name: 'read', service_code: 'clearance', service_name: 'Clearance',
    status: 'Active', roles: ['Student'], protection: 'ordinary', custom_role_eligible: true,
    catalogue: { readiness: 'P', scope: 'SELF', grant_protection: 'ORD' } };
  const body = { results: [entry], total: 1, catalogue_version: 'catalogue-v2.4',
    services: [{ service_code: 'clearance', service_name: 'Clearance', is_active: true }] };
  await withFetch(() => [200, body], async (calls) => {
    const data = await acm.getPermissionCatalogue({ service: 'clearance' });
    assert.equal(data.results[0].custom_role_eligible, true);
    assert.equal(calls[0].method, 'GET');
  });
  await withFetch(() => [200, { ...body, results: [{ ...entry, protection: 'admin' }] }], async () => {
    await assert.rejects(acm.getPermissionCatalogue(), (e) => e.code === 'invalid_response');
  });
  // MT-03 final: the running delegation restriction per code; contradictory or unknown shapes fail closed.
  const delegable = { delegable: true, roles: ['Student'], custom_roles: true, reason: null };
  await withFetch(() => [200, { ...body, results: [{ ...entry, delegation: delegable }] }], async () => {
    assert.deepEqual((await acm.getPermissionCatalogue()).results[0].delegation, delegable);
  });
  for (const bad of [{ ...delegable, reason: 'governance' }, { delegable: false, roles: ['Student'], custom_roles: false, reason: 'governance' },
    { delegable: false, roles: [], custom_roles: false, reason: 'wildcard' }, { ...delegable, roles: 'Student' }]) {
    await withFetch(() => [200, { ...body, results: [{ ...entry, delegation: bad }] }], async () => {
      await assert.rejects(acm.getPermissionCatalogue(), (e) => e.code === 'invalid_response');
    });
  }
  const api = src('features/access-control/accessControlManagementApi.ts');
  assert.equal((api.match(/permission-catalogue\//g) ?? []).length, 1);
  assert.doesNotMatch(api.slice(api.indexOf('export async function getPermissionCatalogue')), /postJSON/);
});

test('flags are explicit Vite values, off unless the build sets them', () => {
  assert.match(src('features/access-control/accessControlManagementConfig.ts'), /VITE_WORKSPACE_CUSTOM_ROLES_ENABLED === '1'/);
  assert.match(src('features/access-control/accessControlManagementConfig.ts'), /VITE_WORKSPACE_PERMISSION_CATALOGUE_ENABLED === '1'/);
  const backendRegistry = readFileSync(new URL('../../backend/config/dev_features.py', import.meta.url), 'utf8');
  for (const flag of ['VITE_WORKSPACE_CUSTOM_ROLES_ENABLED', 'VITE_WORKSPACE_PERMISSION_CATALOGUE_ENABLED']) {
    assert.ok(backendRegistry.includes(flag), flag);
  }
});

test('restriction reasons shown by the five tabs are exactly the codes the server can send', () => {
  const reasons = src('features/access-control/restrictionReasons.ts');
  const frontend = [...reasons.matchAll(/^  ([a-z_]+): '/gm)].map((m) => m[1]).sort();
  const delegation = readFileSync(new URL('../../backend/apps/access_control/delegation.py', import.meta.url), 'utf8');
  const block = delegation.slice(delegation.indexOf('RESTRICTION_REASONS = frozenset({'));
  const backend = [...block.slice(0, block.indexOf('})')).matchAll(/"([a-z_]+)"/g)].map((m) => m[1]).sort();
  assert.deepEqual(frontend, backend);
  for (const panel of ['RolePermissionsPanel.tsx', 'AccountGrantsPanel.tsx', 'AccountRestrictionsPanel.tsx']) {
    assert.match(src(`features/access-control/${panel}`), /restrictionText\(/, panel);
  }
});
