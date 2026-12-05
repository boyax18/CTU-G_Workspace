// WF-03.03 deferred frontend smoke assertions (consolidated WF-03 test phase).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const ui = readFileSync(new URL('../src/features/access-control/AccountGrantsPanel.tsx', import.meta.url), 'utf8');
const nav = readFileSync(new URL('../src/features/dashboard/navigation.ts', import.meta.url), 'utf8');
const api = readFileSync(new URL('../src/features/access-control/accountGrantApi.ts', import.meta.url), 'utf8');
const panel = readFileSync(new URL('../src/features/access-control/AccessControlPanel.tsx', import.meta.url), 'utf8');

test('account grants are role-bound with confirmation and exact CTU-G ID search', () => {
  assert.match(ui, /Individual permission Grants/);
  assert.match(ui, /Grant individual permission/);
  assert.match(ui, /CTU-G ID/);
  assert.match(api, /expected_active: false/);
  // MT-03: Account overrides → Allow (Grant) is a sub-tab of the single Access Control Management item.
  assert.match(nav, /ACCESS_CONTROL_MANAGEMENT_ENABLED = [^;]*ACCOUNT_GRANTS_ENABLED/);
  assert.match(panel, /has\('access_control\.account_permissions\.manage'\) \? \[\s*\.\.\.\(ACCOUNT_GRANTS_ENABLED \? \[\{ id: 'allow'/);
  assert.match(panel, /<AccountGrantsPanel permissions=\{permissions\} \/>/);
});

test('MT-03 account overrides carry a fixed reason code, never free text', () => {
  assert.match(api, /reason\?: AuditReason/);
  assert.match(api, /isAuditReason\(reason\)/);
  assert.match(ui, /<ReasonSelect /);
  assert.match(ui, /if \(!reason\) \{ setReasonError\('Choose a reason\.'\)/);
  assert.match(ui, /Deny for this permission still takes precedence/);
});
