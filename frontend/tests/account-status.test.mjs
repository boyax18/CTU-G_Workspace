// WF-02.05 (P-08): school-account contract and client. Every request is mocked.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const hooks = registerHooks({
  load(url, _context, nextLoad) {
    if (url.endsWith('.ts')) {
      const { outputText } = ts.transpileModule(readFileSync(new URL(url), 'utf8'), {
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ESNext },
      });
      return { format: 'module', source: outputText, shortCircuit: true };
    }
    return nextLoad(url);
  },
});
const contract = await import('../src/features/admin/accountStatusContract.ts');
const api = await import('../src/features/admin/accountStatusApi.ts');
const config = await import('../src/features/admin/accountStatusConfig.ts');
const { availableActions } = await import('../src/features/admin/managementAvailability.ts');
hooks.deregister();

const ROOT = '/api/v1/admin/school-accounts/';
const item = (id = 7, overrides = {}) => ({ account_id: id, school_id: '7240001', id_label: 'CTU-G ID', full_name: 'Ana Cruz',
  roles: ['Student'], is_active: true, ...overrides });
const detail = (id = 7, overrides = {}) => ({ ...item(id), name: { first: 'Ana', middle: null, last: 'Cruz', suffix: null },
  request_status: 'Approved', created_at: '2026-11-10T09:15:00+08:00', can_reactivate: true, protection: null,
  approved_at: null, last_status_change: null, ...overrides });
// WF-02.06 history entries, exactly as Django returns them.
const deactivated = (overrides = {}) => ({ event: 'account_deactivated', description: 'Account deactivated',
  occurred_at: '2026-11-18T10:00:00+00:00', actor: 'You', previous_is_active: true, new_is_active: false, ...overrides });
const approved = (overrides = {}) => ({ event: 'registration_approved', description: 'Registration approved',
  occurred_at: '2026-11-01T08:00:00+00:00', actor: 'An administrator', ...overrides });
const historyPage = (results, overrides = {}) => ({ results, page: 1, page_size: 20, has_next: false, ...overrides });
const reply = (status, body) => ({ ok: status >= 200 && status < 300, status, headers: new Headers(), json: async () => {
  if (body === undefined) throw new SyntaxError('not json');
  return body;
} });
async function withFetch(post, run, { csrf = () => reply(200, { csrfToken: 'tok' }) } = {}) {
  const calls = [];
  const before = globalThis.fetch;
  globalThis.fetch = async (path, init = {}) => {
    calls.push({ path, method: init.method ?? 'GET', body: init.body });
    if (path === '/api/v1/auth/csrf/') return csrf();
    return post(path, init);
  };
  try { return await run(calls); } finally { globalThis.fetch = before; }
}
const posts = (calls) => calls.filter((c) => c.method === 'POST');

test('read and mutation switches are off by default; normal routes only mount reads', () => {
  assert.equal(config.ACCOUNT_STATUS_ENABLED, false);
  assert.equal(config.ACCOUNT_DIRECTORY_ENABLED, false);
  assert.equal(config.ACCOUNT_STATUS_ROUTE_ROOT, ROOT);
  assert.match(readFileSync(new URL('../src/features/admin/accountStatusConfig.ts', import.meta.url), 'utf8'),
    /VITE_WORKSPACE_ACCOUNT_STATUS_ENABLED === '1'/);
});

test('server availability hints fail closed for absent, duplicate or unknown actions', () => {
  for (const value of ['', 'approve,approve', 'delete', 'approve, reject', 'activate,delete']) {
    assert.deepEqual(availableActions(new Response(null, { headers: { 'X-Workspace-Available-Actions': value } })), []);
  }
  assert.deepEqual(availableActions(new Response()), []);
  assert.deepEqual(availableActions({}), []);
  assert.deepEqual(availableActions(new Response(null, { headers: { 'X-Workspace-Available-Actions': 'suspend,activate' } })), ['suspend', 'activate']);
  assert.deepEqual(availableActions(new Response(null, { headers: { 'X-Workspace-Available-Actions': 'approve,reject,bulk-approve,bulk-reject' } })),
    ['approve', 'reject', 'bulk-approve', 'bulk-reject']);
});

test('detail adapter reads server action hints separately from the strict JSON contract', async () => {
  await withFetch(() => ({ ...reply(200, detail()), headers: new Headers({ 'X-Workspace-Available-Actions': 'suspend' }) }), async () => {
    assert.deepEqual((await api.getSchoolAccount(7, true)).available_actions, ['suspend']);
  });
  await withFetch(() => reply(200, detail()), async () => {
    assert.deepEqual((await api.getSchoolAccount(7, true)).available_actions, []);
  });
});

test('list plans send only page, search and status', () => {
  assert.equal(contract.buildAccountsRequest(ROOT), `${ROOT}?page=1`);
  assert.equal(contract.buildAccountsRequest(ROOT, 2, { q: '  ana cruz ', status: 'inactive' }), `${ROOT}?page=2&q=ana%20cruz&status=inactive`);
  for (const bad of [{ status: 'Active' }, { role: 'Admin' }, { q: 'é' }, { q: 'a'.repeat(51) }]) {
    assert.throws(() => contract.buildAccountsRequest(ROOT, 1, bad), JSON.stringify(bad));
  }
  assert.throws(() => contract.buildAccountsRequest(ROOT, 0));
});

test('status plans carry only the confirmed state, consistent with the action (D-68)', () => {
  assert.deepEqual(contract.buildStatusChangeRequest(ROOT, 7, 'suspend', true),
    { method: 'POST', path: `${ROOT}7/suspend/`, body: { expected_active: true } });
  assert.deepEqual(contract.buildStatusChangeRequest(ROOT, 7, 'activate', false),
    { method: 'POST', path: `${ROOT}7/activate/`, body: { expected_active: false } });
  assert.throws(() => contract.buildStatusChangeRequest(ROOT, 7, 'suspend', false));
  assert.throws(() => contract.buildStatusChangeRequest(ROOT, 7, 'activate', true));
  assert.throws(() => contract.buildStatusChangeRequest(ROOT, 7, 'delete', true));
  assert.throws(() => contract.buildStatusChangeRequest(ROOT, 0, 'suspend', true));
});

test('parsers accept exact minimized shapes and refuse extra or inconsistent fields', () => {
  assert.equal(contract.parseAccountPage({ results: [item()], page: 1, page_size: 20, has_next: false }).results[0].school_id, '7240001');
  assert.equal(contract.parseAccountDetail(detail(), 7).can_reactivate, true);
  for (const bad of [{ ...item(), email: 'a@example.edu' }, { ...item(), is_active: 'yes' }, { ...item(), id_label: 'ID' },
    { ...item(), roles: ['Student', 'Student'] }]) {
    assert.throws(() => contract.parseAccountPage({ results: [bad], page: 1, page_size: 20, has_next: false }), JSON.stringify(bad));
  }
  assert.throws(() => contract.parseAccountDetail(detail(8), 7));
  assert.throws(() => contract.parseAccountDetail({ ...detail(), request_status: 'Pending' }, 7));
  assert.throws(() => contract.parseAccountDetail({ ...detail(), password_hash: 'x' }, 7));
  // MT-02.01: a visible administrator, governance or own account is marked protected by Django.
  assert.equal(contract.parseAccountDetail(detail(), 7).protection, null);
  for (const reason of ['own_account', 'privileged_account']) {
    assert.equal(contract.parseAccountDetail(detail(7, { protection: reason }), 7).protection, reason);
  }
  for (const bad of ['protected_account', 'admin', true, '']) {
    assert.throws(() => contract.parseAccountDetail(detail(7, { protection: bad }), 7), JSON.stringify(bad));
  }
  const { protection: _absent, ...unmarked } = detail();
  assert.throws(() => contract.parseAccountDetail(unmarked, 7));
  assert.deepEqual(contract.parseStatusChange({ account_id: 7, is_active: false }, 7, false), { account_id: 7, is_active: false });
  assert.throws(() => contract.parseStatusChange({ account_id: 7, is_active: true }, 7, false));
  const conflict = (reason) => ({ error: { code: 'account_status_conflict', reason, message: 'x' } });
  for (const r of ['state_changed', 'protected_account', 'no_operational_role']) assert.equal(contract.parseStatusConflict(conflict(r)), r);
  assert.equal(contract.parseStatusConflict(conflict('other')), null);
  assert.equal(contract.parseAccountParam('12'), 12);
  for (const raw of ['0', 'abc', '1e3', '99999999999', null]) assert.equal(contract.parseAccountParam(raw), null);
});

test('switched off, nothing is requested', async () => {
  await withFetch(() => reply(200, {}), async (calls) => {
    for (const call of [() => api.listSchoolAccounts(), () => api.getSchoolAccount(7), () => api.changeAccountStatus(7, 'suspend', true)]) {
      await assert.rejects(call(), (e) => e.code === 'review_unavailable');
    }
    assert.equal(calls.length, 0);
  });
});

test('one CSRF-protected POST with the confirmed state; exact result required', async () => {
  await withFetch(() => reply(200, { account_id: 7, is_active: false }), async (calls) => {
    assert.deepEqual(await api.changeAccountStatus(7, 'suspend', true, true), { account_id: 7, is_active: false });
    assert.equal(posts(calls).length, 1);
    assert.deepEqual(JSON.parse(posts(calls)[0].body), { expected_active: true });
  });
});

test('definite refusals keep codes and are not retried; uncertain outcomes are never replayed', async () => {
  const definite = [
    [409, { error: { code: 'account_status_conflict', reason: 'state_changed', message: 'x' } }, 'state_changed'],
    [409, { error: { code: 'account_status_conflict', reason: 'protected_account', message: 'x' } }, 'protected_account'],
    [409, { error: { code: 'account_status_conflict', reason: 'no_operational_role', message: 'x' } }, 'no_operational_role'],
    [404, { error: { code: 'request_unavailable', message: 'x' } }, 'request_unavailable'],
    [400, { error: { code: 'invalid_request', message: 'x' } }, 'invalid_request'],
    [401, { error: { code: 'authentication_required', message: 'x' } }, 'authentication_required'],
    [403, { error: { code: 'access_denied', message: 'x' } }, 'access_denied'],
    [429, { error: { code: 'rate_limited', message: 'x' } }, 'rate_limited'],
    [503, { error: { code: 'review_unavailable', message: 'x' } }, 'review_unavailable'],
  ];
  for (const [status, body, code] of definite) {
    await withFetch(() => reply(status, body), async (calls) => {
      await assert.rejects(api.changeAccountStatus(7, 'suspend', true, true), (e) => e.code === code && !e.outcomeUnknown, `${status}`);
      assert.equal(posts(calls).length, 1);
    });
  }
  for (const post of [() => { throw new TypeError('down'); }, () => reply(500, {}), () => reply(502, undefined),
    () => reply(200, undefined), () => reply(200, { account_id: 7, is_active: true }), () => reply(200, { account_id: 8, is_active: false })]) {
    await withFetch(post, async (calls) => {
      await assert.rejects(api.changeAccountStatus(7, 'suspend', true, true), (e) => e.code === 'outcome_unknown' && e.outcomeUnknown);
      assert.equal(posts(calls).length, 1);
    });
  }
});

test('the UI never edits roles or permissions and has no history or bulk controls', () => {
  for (const file of ['AccountDirectoryPanel.tsx', 'AccountDetailPanel.tsx']) {
    const source = readFileSync(new URL(`../src/features/admin/${file}`, import.meta.url), 'utf8');
    assert.doesNotMatch(source, /role_assignments|account_permissions|role_permissions|postJSON|bulk|history\(\)/i, file);
  }
});

// -- WF-02.06 (D-73 to D-76) ----------------------------------------------------------------------
test('history plans are GET-only with just the page', () => {
  assert.equal(contract.buildAccountHistoryRequest(ROOT, 7), `${ROOT}7/history/?page=1`);
  assert.equal(contract.buildAccountHistoryRequest(ROOT, 7, 3), `${ROOT}7/history/?page=3`);
  for (const [id, page] of [[0, 1], [7, 0], [7, 10_001], [7, 1.5]]) assert.throws(() => contract.buildAccountHistoryRequest(ROOT, id, page));
});

test('detail status dates: null means not recorded; the last change must be a status event', () => {
  const plain = contract.parseAccountDetail(detail(), 7);
  assert.deepEqual([plain.approved_at, plain.last_status_change], [null, null]);
  const dated = contract.parseAccountDetail(detail(7, { approved_at: '2026-11-01T08:00:00+00:00', last_status_change: deactivated() }), 7);
  assert.equal(dated.last_status_change.description, 'Account deactivated');
  for (const bad of [{ approved_at: 'yesterday' }, { last_status_change: approved() }, { last_status_change: { ...deactivated(), reason: 'x' } }]) {
    assert.throws(() => contract.parseAccountDetail(detail(7, bad), 7), JSON.stringify(bad));
  }
  const { approved_at: _omitted, ...missing } = detail();
  assert.throws(() => contract.parseAccountDetail(missing, 7));
});

test('history entries are the exact allowlisted shape and never carry identities or raw audit data', () => {
  const page = contract.parseHistoryPage(historyPage([deactivated({ actor: 'An administrator' }), approved()]), 1);
  assert.deepEqual(page.results.map((r) => [r.event, r.actor]), [['account_deactivated', 'An administrator'], ['registration_approved', 'An administrator']]);
  assert.deepEqual(contract.parseHistoryEntry(deactivated({ previous_is_active: null, new_is_active: null })).new_is_active, null);
  for (const bad of [
    { ...deactivated(), actor: 'Ana Cruz' }, { ...deactivated(), actor_account_id: 3 }, { ...deactivated(), old_value: {} },
    { ...deactivated(), description: 'Deactivated by admin 3' }, { ...deactivated(), event: 'account.role.assign' },
    { ...deactivated(), previous_is_active: false, new_is_active: true }, { ...deactivated(), previous_is_active: true, new_is_active: null },
    { ...approved(), previous_is_active: null, new_is_active: null }, { ...approved(), eligibility_source: 'ctu_main_system_records' },
    { ...deactivated(), occurred_at: 'today' }]) {
    assert.throws(() => contract.parseHistoryEntry(bad), JSON.stringify(bad));
  }
  for (const bad of [historyPage([], { page: 2 }), historyPage([], { has_next: true }), historyPage([], { page_size: 50 }),
    { ...historyPage([]), total: 0 }, historyPage(Array.from({ length: 21 }, () => approved()))]) {
    assert.throws(() => contract.parseHistoryPage(bad, 1), JSON.stringify(bad).slice(0, 80));
  }
});

test('history: off sends nothing; on, one GET per page and refusals keep their codes', async () => {
  await withFetch(() => reply(200, historyPage([])), async (calls) => {
    await assert.rejects(api.getSchoolAccountHistory(7), (e) => e.code === 'review_unavailable');
    assert.equal(calls.length, 0);
    assert.equal((await api.getSchoolAccountHistory(7, 1, true)).results.length, 0);
    assert.deepEqual(calls.map((c) => [c.path, c.method]), [[`${ROOT}7/history/?page=1`, 'GET']]);
  });
  for (const [status, code] of [[403, 'access_denied'], [404, 'request_unavailable'], [503, 'review_unavailable']]) {
    await withFetch(() => reply(status, { error: { code, message: 'x' } }), async (calls) => {
      await assert.rejects(api.getSchoolAccountHistory(7, 1, true), (e) => e.code === code && e.status === status);
      assert.equal(calls.length, 1); // never retried
    });
  }
});

test('the history UI has no write path and shows actors only as the server labels', () => {
  const source = readFileSync(new URL('../src/features/admin/AccountDetailPanel.tsx', import.meta.url), 'utf8');
  const history = source.slice(source.indexOf('function StatusHistory'), source.indexOf('export default function'));
  assert.match(history, /getSchoolAccountHistory/);
  assert.doesNotMatch(history, /changeAccountStatus|method: 'POST'|actor_account|school_id|email/);
  assert.match(source, /Not recorded/);
  assert.doesNotMatch(source, /Account history is a separate view/);
});

// ---- MT-02 Account Directory: Student and Instructor tables --------------------------------------------
const section = (state, name = null) => ({ state, name });
const studentPage = (results, overrides = {}) => ({ results, page: 1, page_size: 20, has_next: false, category: 'student',
  current_semester: { label: 'First semester', school_year_label: '2026–2027' }, unclassified_count: 0, ...overrides });
const instructorPage = (results, overrides = {}) => ({ results, page: 1, page_size: 20, has_next: false, category: 'instructor',
  unclassified_count: 0, ...overrides });

test('MT-02: the category travels with page, search and status; nothing else is accepted', () => {
  assert.equal(contract.buildAccountsRequest(ROOT, 1, { category: 'student' }), `${ROOT}?page=1&category=student`);
  assert.equal(contract.buildAccountsRequest(ROOT, 2, { category: 'instructor', q: 'BSIT - 3A', status: 'active' }),
    `${ROOT}?page=2&category=instructor&q=BSIT%20-%203A&status=active`);
  for (const bad of [{ category: 'Student' }, { category: 'admin' }, { category: 'treasurer' }, { role: 'Student' }]) {
    assert.throws(() => contract.buildAccountsRequest(ROOT, 1, bad), JSON.stringify(bad));
  }
});

test('MT-02: each table has its exact shape; Class Section states are distinct and never inferred', () => {
  const students = contract.parseAccountPage(studentPage([
    item(1, { class_section: section('enrolled', 'BSIT - 3A') }),
    item(2, { roles: ['Student', 'Treasurer'], class_section: section('no_section') }),
    item(3, { is_active: false, class_section: section('not_enrolled') }),
  ], { unclassified_count: 2 }), 'student');
  assert.deepEqual(students.results.map((r) => r.class_section), [section('enrolled', 'BSIT - 3A'), section('no_section'), section('not_enrolled')]);
  assert.deepEqual([students.results[1].roles, students.unclassified_count, students.current_semester.label],
    [['Student', 'Treasurer'], 2, 'First semester']);
  const idle = contract.parseAccountPage(studentPage([item(1, { class_section: section('unavailable') })], { current_semester: null }), 'student');
  assert.equal(idle.current_semester, null);
  const instructors = contract.parseAccountPage(instructorPage([item(4, { roles: ['Admin-visible custom', 'Instructor'] })]), 'instructor');
  assert.deepEqual([instructors.category, instructors.results[0].roles, 'class_section' in instructors.results[0]],
    ['instructor', ['Admin-visible custom', 'Instructor'], false]); // custom roles are listed, never hard-coded
  for (const [bad, category] of [
    [studentPage([item(1)]), 'student'], // the Student table always has a Class Section
    [studentPage([item(1, { class_section: section('enrolled') })]), 'student'], // enrolled needs the section name
    [studentPage([item(1, { class_section: section('not_enrolled', 'BSIT - 3A') })]), 'student'], // never a name otherwise
    [studentPage([item(1, { class_section: section('guessed', 'BSIT - 3A') })]), 'student'],
    [studentPage([item(1, { class_section: section('unavailable') })]), 'student'], // impossible with an Active semester
    [studentPage([item(1, { class_section: section('enrolled', 'BSIT - 3A') })], { current_semester: null }), 'student'],
    [instructorPage([item(1, { class_section: section('not_enrolled') })]), 'instructor'],
    [studentPage([item(1, { class_section: section('not_enrolled') })]), 'instructor'],
    [instructorPage([item(1)], { unclassified_count: -1 }), 'instructor'],
    [{ results: [item(1)], page: 1, page_size: 20, has_next: false }, 'instructor'], // the category is echoed
  ]) assert.throws(() => contract.parseAccountPage(bad, category), JSON.stringify(bad).slice(0, 90));
  // Without a category the original WF-02.05 page is unchanged.
  assert.throws(() => contract.parseAccountPage(instructorPage([item(1)])));
});
