// MT-04 My signature: permission-based navigation, the strict client and fixed reasons.
// Every request is mocked. The signature build flag is switched on for this import only (it is off by default).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';
import { test } from 'node:test';
import ts from 'typescript';

const FLAGS = /import\.meta\.env\?\.VITE_WORKSPACE_(SIGNATURES)_ENABLED/g;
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
const sig = await import('../src/features/signatures/signatureApi.ts');
hooks.deregister();

const src = (path) => readFileSync(new URL(`../src/${path}`, import.meta.url), 'utf8');
const SIGN = 'clearance.signatures.self.manage';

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


// ---- Navigation ---------------------------------------------------------------------------------------------

test('My signature is permission-based, in the account menu, and never tied to a role name', () => {
  const item = nav.getDashboardItem('my-signature');
  assert.deepEqual([item.group, [...item.requiredAny], item.integration], ['account', [SIGN], 'shell']);
  assert.equal(nav.DASHBOARD_NAV_GROUPS.find((g) => g.id === 'account').placement, 'utility');
  assert.ok(nav.canOpenDashboardView('my-signature', [SIGN]));
  assert.equal(nav.canOpenDashboardView('my-signature', ['clearance.subject_requests.sign', 'academic.profile.self.read']), false);
  const panel = src('features/signatures/MySignaturePanel.tsx');
  assert.match(panel, /session\.permissions\.includes\(SIGNATURE_MANAGE_CODE\)/);
  assert.doesNotMatch(panel, /'(Instructor|Treasurer|Admin|School Admin|SSG Advisor)'/);
  assert.doesNotMatch(panel + src('features/signatures/signatureApi.ts'), /\/media\//);
});

// ---- MT-04 client ---------------------------------------------------------------------------------------------

const version = (overrides = {}) => ({ signature_id: 11, version: 2, source: 'drawn', is_active: true, width: 300, height: 100,
  byte_size: 2048, created_at: '2026-12-02T03:00:00+00:00', deactivated_at: null, ...overrides });
const PNG = 'data:image/png;base64,iVBORw0KGgo=';

test('the signature overview parses strictly: one active version that is also in the history', async () => {
  const old = version({ signature_id: 10, version: 1, is_active: false, deactivated_at: '2026-12-02T03:00:00+00:00' });
  await withFetch(() => [200, { current: version(), history: [version(), old], limits: {} }], async (calls) => {
    const data = await sig.getMySignature();
    assert.equal(data.current.signature_id, 11);
    assert.equal(calls[0].path, '/api/v1/signatures/me/');
  });
  for (const bad of [{ current: version(), history: [old] }, { current: null, history: [version()] },
    { current: version({ is_active: false }), history: [version({ is_active: false })] },
    { current: version({ width: 5000 }), history: [version({ width: 5000 })] }]) {
    await withFetch(() => [200, bad], async () => { await assert.rejects(sig.getMySignature(), (e) => e.code === 'invalid_response'); });
  }
  assert.equal(sig.signatureImageUrl(11), '/api/v1/signatures/me/11/image/');
  assert.throws(() => sig.signatureImageUrl(0));
});

test('saving sends the PNG once with the expected current version; refusals keep their fixed reason', async () => {
  await withFetch(() => [201, version({ signature_id: 12, version: 3, source: 'uploaded' })], async (calls) => {
    const saved = await sig.saveSignature(PNG, 'uploaded', 11);
    assert.equal(saved.signature_id, 12);
    assert.deepEqual(calls[0], { path: '/api/v1/signatures/me/', method: 'POST', body: { image: PNG, source: 'uploaded', expected_current_id: 11 } });
  });
  await withFetch(() => [201, version()], async (calls) => {
    await assert.rejects(sig.saveSignature('data:image/jpeg;base64,/9j/', 'uploaded', null));
    await assert.rejects(sig.saveSignature(PNG, 'pasted', null));
    assert.equal(calls.length, 0);
  });
  await withFetch(() => [400, { error: { code: 'invalid_request', reason: 'not_signature', reasons: { image: 'not_signature' } } }], async () => {
    await assert.rejects(sig.saveSignature(PNG, 'drawn', null), (e) => e.status === 400 && e.reasonCode === 'not_signature');
  });
  await withFetch(() => [409, { error: { code: 'signature_conflict', reason: 'state_changed' } }], async () => {
    await assert.rejects(sig.saveSignature(PNG, 'drawn', 11), (e) => e.status === 409 && e.reasonCode === 'state_changed');
  });
  await withFetch(() => [200, { deactivated: true, signature_id: 11 }], async (calls) => {
    await sig.deactivateSignature(11);
    assert.deepEqual(calls[0].body, { expected_current_id: 11 });
  });
  await withFetch(() => [200, { deactivated: true, signature_id: 12 }], async () => {
    await assert.rejects(sig.deactivateSignature(11), (e) => e.code === 'outcome_unknown');
  });
});

test('the flag is an explicit Vite value, off unless the build sets it', () => {
  assert.match(src('features/signatures/signatureConfig.ts'), /VITE_WORKSPACE_SIGNATURES_ENABLED === '1'/);
  const backendRegistry = readFileSync(new URL('../../backend/config/dev_features.py', import.meta.url), 'utf8');
  assert.ok(backendRegistry.includes('VITE_WORKSPACE_SIGNATURES_ENABLED'));
});
