// WF-03.02 deferred dashboard/API contract checks.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const source = (path) => readFileSync(new URL(`../src/${path}`, import.meta.url), 'utf8');

test('role permission page is separately gated and requires exact server permission', () => {
  const nav = source('features/dashboard/navigation.ts');
  const panel = source('features/access-control/AccessControlPanel.tsx');
  const config = source('features/access-control/rolePermissionConfig.ts');
  // MT-03: a tab of the single Access Control Management item, gated by its own flag and exact code.
  assert.match(nav, /'access_control\.role_permissions\.manage'/);
  assert.match(nav, /ACCESS_CONTROL_MANAGEMENT_ENABLED = ROLE_ASSIGNMENT_ENABLED \|\| ROLE_PERMISSION_MANAGEMENT_ENABLED/);
  assert.match(panel, /ROLE_PERMISSION_MANAGEMENT_ENABLED && has\('access_control\.role_permissions\.manage'\)/);
  assert.match(panel, /<RolePermissionsPanel permissions=\{permissions\} \/>/);
  assert.match(config, /VITE_WORKSPACE_WF0302_ROLE_PERMISSIONS_ENABLED/);
});

test('UI confirms each change and uses server results without assuming success', () => {
  const panel = source('features/access-control/RolePermissionsPanel.tsx');
  const api = source('features/access-control/rolePermissionApi.ts');
  assert.match(panel, /<Modal open=\{pending !== null\}/);
  assert.match(panel, /permission\.change_allowed/);
  assert.match(panel, /await reload\(\)/);
  assert.match(api, /expected_active: expectedActive/);
  assert.match(api, /postJSON\(/);
});

test('MT-03 role permissions: grouped by service, protection markers, one change with a fixed reason', () => {
  const panel = source('features/access-control/RolePermissionsPanel.tsx');
  const api = source('features/access-control/rolePermissionApi.ts');
  assert.match(panel, /<SearchableSelect id=\{`\$\{ids\}-role`\} label="Role"/);
  assert.match(panel, /label="Service"/);
  assert.match(panel, /grouped\.set\(p\.service_code/);
  assert.match(panel, /governance: 'Governance · Protected'/);
  assert.match(panel, /custom_boundary: 'Not eligible for custom roles'/);
  assert.match(panel, /if \(!reason\) \{ setReasonError/);
  assert.doesNotMatch(panel, /select all|selectAll|Promise\.all/i); // no bulk path
  assert.equal(panel.match(/await setRolePermission\(/g).length, 1);
  assert.match(api, /\{ expected_active: expectedActive, reason \}/);
});
