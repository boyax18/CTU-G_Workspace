import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ApiError } from '../src/api/client.ts';
import { getWorkspaceSession, loginWorkspace, logoutWorkspace } from '../src/features/auth/session.ts';

const json = (body, status = 200) => new Response(JSON.stringify(body), {
  status, headers: { 'Content-Type': 'application/json' },
});
const signedIn = {
  authenticated: true,
  account: { school_id: '2026-001', roles: ['Student'] },
  permissions: [],
};

async function withFetch(mock, action) {
  const original = globalThis.fetch;
  globalThis.fetch = mock;
  try { await action(); } finally { globalThis.fetch = original; }
}

test('login uses existing CSRF-protected POST, cookies, and expected credentials only', async () => {
  const calls = [];
  await withFetch(async (path, options) => {
    calls.push({ path, options });
    return calls.length === 1 ? json({ csrfToken: 'csrf' }) : json(signedIn);
  }, async () => {
    const session = await loginWorkspace(' 2026-001 ', 'my-secret');
    assert.equal(session.account.school_id, '2026-001');
  });
  assert.deepEqual(calls.map((c) => c.path), ['/api/v1/auth/csrf/', '/api/v1/auth/login/']);
  assert.equal(calls[1].options.credentials, 'same-origin');
  assert.equal(calls[1].options.headers['X-CSRFToken'], 'csrf');
  assert.deepEqual(JSON.parse(calls[1].options.body), { school_id: '2026-001', password: 'my-secret' });
});

test('login never assumes success from an invalid or negative payload', async () => {
  await withFetch(async (path) => path.endsWith('/csrf/') ? json({ csrfToken: 'csrf' }) : json({ authenticated: false }),
    async () => assert.rejects(() => loginWorkspace('2026-001', 'pw'), ApiError));
});

test('bad credentials propagate a safe server error', async () => {
  await withFetch(async (path) => path.endsWith('/csrf/') ? json({ csrfToken: 'csrf' }) : json({ error: {
    code: 'invalid_credentials', message: 'Unable to sign in with these credentials.',
  } }, 401), async () => assert.rejects(() => loginWorkspace('2026-001', 'wrong'), (err) => {
    assert.equal(err.status, 401);
    assert.equal(err.code, 'invalid_credentials');
    return true;
  }));
});

test('session GET uses same-origin cookie and does not grant authority from a local value', async () => {
  let sent;
  await withFetch(async (url, options) => {
    sent = { url, options };
    return json(signedIn);
  }, async () => assert.deepEqual(await getWorkspaceSession(), signedIn));
  assert.equal(sent.url, '/api/v1/auth/session/');
  assert.equal(sent.options.credentials, 'same-origin');
  assert.equal(sent.options.cache, 'no-store');
});

test('anonymous session remains anonymous', async () => {
  await withFetch(async () => json({ authenticated: false }), async () => {
    assert.deepEqual(await getWorkspaceSession(), { authenticated: false });
  });
});

test('malformed session response fails closed', async () => {
  await withFetch(async () => json({ authenticated: true, account: { school_id: 'fake', roles: 'Admin' }, permissions: [] }),
    async () => assert.rejects(() => getWorkspaceSession(), ApiError));
});

test('network failures must not be interpreted as anonymous sessions', async () => {
  await withFetch(async () => { throw new TypeError('offline'); },
    async () => assert.rejects(() => getWorkspaceSession(), ApiError));
});

test('logout is a CSRF-protected POST and requires server confirmation', async () => {
  const calls = [];
  await withFetch(async (path, options) => {
    calls.push({ path, options });
    return calls.length === 1 ? json({ csrfToken: 'csrf' }) : json({ authenticated: false });
  }, logoutWorkspace);
  assert.equal(calls[1].path, '/api/v1/auth/logout/');
  assert.equal(calls[1].options.method, 'POST');
  assert.equal(calls[1].options.headers['X-CSRFToken'], 'csrf');
});

test('unconfirmed logout fails closed rather than claiming success', async () => {
  await withFetch(async (path) => path.endsWith('/csrf/') ? json({ csrfToken: 'csrf' }) : json({ authenticated: true }),
    async () => assert.rejects(logoutWorkspace, ApiError));
});

test('finance hints: FIN-03 adds transactions and record_payment together, or neither', async () => {
  const roleContext = { enabled: true, active_role_id: 3, choices: [{ role_id: 3, role_name: 'Treasurer' }] };
  const base = { overview: true, collection_settings: true, enrolled_students: true };
  const session = (finance) => json({ ...signedIn, role_context: roleContext, finance });
  await withFetch(async () => session(base), async () => {
    assert.deepEqual((await getWorkspaceSession()).finance, base);
  });
  await withFetch(async () => session({ ...base, transactions: true, record_payment: false }), async () => {
    assert.deepEqual((await getWorkspaceSession()).finance, { ...base, transactions: true, record_payment: false });
  });
  for (const finance of [{ ...base, transactions: true }, { ...base, record_payment: true }, { ...base, transactions: 'yes', record_payment: true },
    { ...base, transactions: true, record_payment: true, expenses: true }]) {
    await withFetch(async () => session(finance), async () => assert.rejects(() => getWorkspaceSession(), ApiError));
  }
});

test('finance hints: FIN-04 adds expenses and record_expense together, or neither', async () => {
  const roleContext = { enabled: true, active_role_id: 3, choices: [{ role_id: 3, role_name: 'Treasurer' }] };
  const base = { overview: true, collection_settings: true, enrolled_students: false };
  const session = (finance) => json({ ...signedIn, role_context: roleContext, finance });
  for (const finance of [{ ...base, expenses: true, record_expense: false },
    { ...base, transactions: false, record_payment: false, expenses: true, record_expense: true }]) {
    await withFetch(async () => session(finance), async () => {
      assert.deepEqual((await getWorkspaceSession()).finance, finance);
    });
  }
  for (const finance of [{ ...base, expenses: true }, { ...base, record_expense: true }, { ...base, expenses: 1, record_expense: true },
    { ...base, expenses: true, record_expense: true, revenue: true }]) {
    await withFetch(async () => session(finance), async () => assert.rejects(() => getWorkspaceSession(), ApiError));
  }
});

test('finance hints: FIN-05 adds revenue and record_revenue together, or neither', async () => {
  const roleContext = { enabled: true, active_role_id: 3, choices: [{ role_id: 3, role_name: 'Treasurer' }] };
  const base = { overview: true, collection_settings: true, enrolled_students: false };
  const session = (finance) => json({ ...signedIn, role_context: roleContext, finance });
  for (const finance of [{ ...base, revenue: true, record_revenue: false },
    { ...base, transactions: true, record_payment: true, expenses: true, record_expense: true, revenue: true, record_revenue: true }]) {
    await withFetch(async () => session(finance), async () => {
      assert.deepEqual((await getWorkspaceSession()).finance, finance);
    });
  }
  for (const finance of [{ ...base, revenue: true }, { ...base, record_revenue: true }, { ...base, revenue: 'yes', record_revenue: true },
    { ...base, revenue: true, record_revenue: true, other: true }]) {
    await withFetch(async () => session(finance), async () => assert.rejects(() => getWorkspaceSession(), ApiError));
  }
});

test('finance hints: FIN-06 adds monitor_transactions on its own', async () => {
  const roleContext = { enabled: true, active_role_id: 4, choices: [{ role_id: 4, role_name: 'SSG Advisor' }] };
  const base = { overview: true, collection_settings: false, enrolled_students: false };
  const session = (finance) => json({ ...signedIn, role_context: roleContext, finance });
  for (const finance of [{ ...base, monitor_transactions: true },
    { ...base, transactions: false, record_payment: false, monitor_transactions: false }]) {
    await withFetch(async () => session(finance), async () => {
      assert.deepEqual((await getWorkspaceSession()).finance, finance);
    });
  }
  for (const finance of [{ ...base, monitor_transactions: 'yes' }, { ...base, monitor_transactions: true, monitor: true }]) {
    await withFetch(async () => session(finance), async () => assert.rejects(() => getWorkspaceSession(), ApiError));
  }
});

test('finance hints: FIN-07 adds my_fees and my_receipts together, or neither', async () => {
  const roleContext = { enabled: true, active_role_id: 2, choices: [{ role_id: 2, role_name: 'Student' }] };
  const base = { overview: false, collection_settings: false, enrolled_students: false };
  const session = (finance) => json({ ...signedIn, role_context: roleContext, finance });
  for (const finance of [{ ...base, transactions: false, record_payment: false, my_fees: true, my_receipts: true },
    { ...base, my_fees: true, my_receipts: false }]) {
    await withFetch(async () => session(finance), async () => {
      assert.deepEqual((await getWorkspaceSession()).finance, finance);
    });
  }
  for (const finance of [{ ...base, my_fees: true }, { ...base, my_receipts: true }, { ...base, my_fees: 1, my_receipts: true }]) {
    await withFetch(async () => session(finance), async () => assert.rejects(() => getWorkspaceSession(), ApiError));
  }
});

test('finance hints: FIN-08 adds reports on its own; anything else with it is refused', async () => {
  const roleContext = { enabled: true, active_role_id: 3, choices: [{ role_id: 3, role_name: 'Treasurer' }] };
  const base = { overview: true, collection_settings: false, enrolled_students: false };
  const session = (finance) => json({ ...signedIn, role_context: roleContext, finance });
  for (const finance of [{ ...base, reports: true }, { ...base, monitor_transactions: true, reports: false }]) {
    await withFetch(async () => session(finance), async () => {
      assert.deepEqual((await getWorkspaceSession()).finance, finance);
    });
  }
  for (const finance of [{ ...base, reports: 'yes' }, { ...base, reports: true, report_types: true }]) {
    await withFetch(async () => session(finance), async () => assert.rejects(() => getWorkspaceSession(), ApiError));
  }
});
