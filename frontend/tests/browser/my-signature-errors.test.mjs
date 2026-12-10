// MT-04 My signature: permission-based visibility, draw and upload (re-encoded as metadata-free PNG), preview,
// save / replace / deactivate with the expected current version, fixed refusal copy, theme and width checks.
// Every API call is mocked; no database, session or signature is real.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { deflateSync } from 'node:zlib';
import { scene } from './registrationHarness.mjs';
import { contrastReport, DASHBOARD_TEXT } from './contrastProbe.mjs';

process.env.VITE_WORKSPACE_SIGNATURES_ENABLED = '1';

const SIGN = 'clearance.signatures.self.manage';
const ROOT = '/api/v1/signatures/';
const VIEW = '/dashboard?view=my-signature';
// The account holds Student and a custom role: the page follows the permission, never a role name.
const session = (permissions = [SIGN, 'academic.profile.self.read']) => ({ authenticated: true,
  account: { school_id: '2300121', roles: ['Student', 'Librarian'] }, permissions });
const version = (id, n, overrides = {}) => ({ signature_id: id, version: n, source: 'drawn', is_active: true, width: 300, height: 100,
  byte_size: 2048, created_at: '2026-12-02T03:00:00+00:00', deactivated_at: null, ...overrides });
const ALLOWED = new Set(['IHDR', 'PLTE', 'IDAT', 'IEND', 'tRNS', 'gAMA', 'cHRM', 'sRGB', 'pHYs', 'bKGD']);

function crc32(bytes) {
  let c, crc = 0xffffffff;
  for (const b of bytes) { c = (crc ^ b) & 0xff; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; crc = (crc >>> 8) ^ c; }
  return (crc ^ 0xffffffff) >>> 0;
}
function chunk(type, body) {
  const out = Buffer.alloc(12 + body.length);
  out.writeUInt32BE(body.length, 0); out.write(type, 4, 'latin1'); body.copy(out, 8);
  out.writeUInt32BE(crc32(Buffer.concat([Buffer.from(type, 'latin1'), body])), 8 + body.length);
  return out;
}
/** A small valid grey PNG for the mocked image endpoint. */
function samplePng() {
  const width = 120, height = 40, raw = Buffer.alloc(height * (width + 1), 0);
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) raw[y * (width + 1) + 1 + x] = Math.abs(y - 20) <= 1 ? 30 : 250;
  const header = Buffer.alloc(13); header.writeUInt32BE(width, 0); header.writeUInt32BE(height, 4); header[8] = 8; header[9] = 0;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', header), chunk('IDAT', deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]);
}
/** Chunk types and IHDR fields of a PNG data URL: what the server validator will look at. */
function inspect(dataUrl) {
  assert.ok(dataUrl.startsWith('data:image/png;base64,'), 'a PNG data URL');
  const data = Buffer.from(dataUrl.slice('data:image/png;base64,'.length), 'base64');
  assert.deepEqual([...data.subarray(0, 8)], [137, 80, 78, 71, 13, 10, 26, 10]);
  const types = [];
  let at = 8;
  while (at < data.length) { const length = data.readUInt32BE(at); types.push(data.toString('latin1', at + 4, at + 8)); at += 12 + length; }
  return { types, bytes: data.length, width: data.readUInt32BE(16), height: data.readUInt32BE(20), depth: data[24], interlace: data[28] };
}

function server({ overview = { current: null, history: [] }, save = null, permissions } = {}) {
  const state = { overview, posts: [], images: 0 };
  const handle = async ({ path, request, respond, route }) => {
    if (path.endsWith('/auth/session/')) return respond(session(permissions));
    if (path.match(/^\/api\/v1\/signatures\/me\/\d+\/image\/$/)) {
      state.images += 1;
      return route.fulfill({ status: 200, contentType: 'image/png', body: samplePng() });
    }
    if (request.method() === 'POST') {
      const body = request.postDataJSON();
      state.posts.push({ path, body });
      if (path === `${ROOT}me/`) {
        if (save) return respond(...save(body));
        const previous = state.overview.current;
        const made = version(previous ? previous.signature_id + 1 : 11, previous ? previous.version + 1 : 1, { source: body.source });
        state.overview = { current: made, history: [made, ...state.overview.history.map((v) => ({ ...v, is_active: false,
          deactivated_at: v.deactivated_at ?? '2026-12-02T04:00:00+00:00' }))] };
        return respond(made, 201);
      }
      if (path === `${ROOT}me/deactivate/`) {
        const id = state.overview.current.signature_id;
        state.overview = { current: null, history: state.overview.history.map((v) => (v.signature_id === id
          ? { ...v, is_active: false, deactivated_at: '2026-12-02T05:00:00+00:00' } : v)) };
        return respond({ deactivated: true, signature_id: id });
      }
      return route.abort('failed');
    }
    if (path === `${ROOT}me/`) return respond({ ...state.overview, limits: {} });
    return respond({ error: { code: 'not_found' } }, 404);
  };
  return { state, handle };
}

async function draw(page) {
  const pad = page.getByRole('img', { name: /Signature drawing area/ });
  const box = await pad.boundingBox();
  await page.mouse.move(box.x + box.width * 0.15, box.y + box.height * 0.6);
  await page.mouse.down();
  for (let i = 1; i <= 24; i++) {
    await page.mouse.move(box.x + box.width * (0.15 + i * 0.03), box.y + box.height * (0.5 + 0.2 * Math.sin(i / 2)));
  }
  await page.mouse.up();
}

test('My signature follows the exact permission (account menu), never a role name', async () => {
  await scene(server().handle, async (page) => {
    await page.getByRole('button', { name: /Account menu for 2300121/ }).click();
    await page.getByRole('menuitem', { name: /My signature/ }).click();
    await page.getByRole('heading', { name: 'My signature', level: 1 }).waitFor();
    await page.getByRole('heading', { name: 'Add your signature' }).waitFor();
  }, '/dashboard');
  await scene(server({ permissions: ['academic.profile.self.read', 'clearance.subject_requests.sign'] }).handle, async (page) => {
    await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
    await page.getByRole('button', { name: /Account menu for 2300121/ }).click();
    assert.equal(await page.getByRole('menuitem', { name: /My signature/ }).count(), 0);
  }, VIEW);
});

test('drawing shows the exact preview and saves one metadata-free PNG with no expected version', async () => {
  const fake = server();
  await scene(fake.handle, async (page) => {
    await page.getByRole('heading', { name: 'Add your signature' }).waitFor();
    assert.equal(await page.getByRole('button', { name: 'Save signature' }).isDisabled(), true);
    await draw(page);
    await page.getByRole('img', { name: 'Preview of the signature to save' }).waitFor();
    await page.getByRole('button', { name: 'Save signature' }).click();
    assert.match(await page.getByRole('dialog').innerText(), /only when you explicitly sign/);
    await page.getByRole('dialog').getByRole('button', { name: 'Save signature' }).click();
    await page.getByRole('status').filter({ hasText: 'Your signature was saved.' }).waitFor();
    assert.equal(fake.state.posts.length, 1);
    const { body } = fake.state.posts[0];
    assert.deepEqual([body.source, body.expected_current_id], ['drawn', null]);
    const png = inspect(body.image);
    assert.ok(png.types.every((t) => ALLOWED.has(t)), `unexpected chunks ${png.types}`);
    assert.deepEqual([png.depth, png.interlace], [8, 0]);
    assert.ok(png.width >= 60 && png.width <= 1000 && png.height >= 20 && png.height <= 400, `${png.width}x${png.height}`);
    assert.ok(png.bytes <= 300_000);
    // The new current version is shown from the owner-only endpoint, with its history row.
    await page.getByRole('img', { name: 'Your current signature, version 1' }).waitFor();
    assert.match(await page.getByRole('table', { name: 'Signature versions' }).innerText(), /v1[\s\S]*Drawn[\s\S]*Active/);
  }, VIEW);
});

test('uploading a JPEG replaces the current version with the expected id; deactivation keeps the history', async () => {
  const current = version(11, 1);
  const fake = server({ overview: { current, history: [current] } });
  await scene(fake.handle, async (page) => {
    await page.getByRole('img', { name: 'Your current signature, version 1' }).waitFor();
    assert.match(await page.locator('main').innerText(), /Version 1 · Drawn · Last updated/);
    await page.getByRole('tab', { name: 'Upload' }).click();
    const jpeg = await page.evaluate(() => {
      const c = document.createElement('canvas'); c.width = 400; c.height = 150;
      const x = c.getContext('2d'); x.fillStyle = '#f4f4f0'; x.fillRect(0, 0, 400, 150);
      x.strokeStyle = '#111'; x.lineWidth = 4; x.beginPath(); x.moveTo(40, 100); x.bezierCurveTo(120, 10, 200, 140, 360, 50); x.stroke();
      return c.toDataURL('image/jpeg', 0.9);
    });
    const filename = '<em data-regression="filename">Signature</em>.jpg';
    await page.getByLabel(/Signature image/).setInputFiles({ name: filename, mimeType: 'image/jpeg',
      buffer: Buffer.from(jpeg.split(',')[1], 'base64') });
    await page.getByRole('img', { name: 'Preview of the signature to save' }).waitFor();
    await page.getByRole('button', { name: 'Replace signature' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Replace signature' }).click();
    await page.getByRole('status').filter({ hasText: /replaced/ }).waitFor();
    const { body } = fake.state.posts[0];
    assert.deepEqual([body.source, body.expected_current_id], ['uploaded', 11]);
    assert.equal(Object.values(body).includes(filename), false);
    assert.equal(await page.locator('[data-regression="filename"]').count(), 0);
    assert.ok(inspect(body.image).types.every((t) => ALLOWED.has(t)));
    // Deactivate the new current version.
    await page.getByRole('button', { name: 'Deactivate signature' }).click();
    assert.match(await page.getByRole('dialog').innerText(), /keep their signature/);
    await page.getByRole('dialog').getByRole('button', { name: 'Deactivate' }).click();
    await page.getByRole('status').filter({ hasText: /deactivated/ }).waitFor();
    assert.deepEqual(fake.state.posts[1], { path: `${ROOT}me/deactivate/`, body: { expected_current_id: 12 } });
    await page.locator('main').getByText('No active signature', { exact: true }).waitFor();
    assert.equal(await page.getByRole('table', { name: 'Signature versions' }).locator('tbody tr').count(), 2);
  }, VIEW);
});

test('refusals show fixed copy inside the dialog and are sent once; a non-image upload never leaves the browser', async () => {
  const fake = server({ save: () => [{ error: { code: 'invalid_request', reason: 'not_signature', reasons: { image: 'not_signature' }, message: 'PRIVATE' } }, 400] });
  await scene(fake.handle, async (page) => {
    await page.getByRole('tab', { name: 'Upload' }).click();
    await page.getByLabel(/Signature image/).setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('hello') });
    await page.getByText('Choose a PNG or JPEG image.').waitFor();
    assert.equal(await page.getByRole('button', { name: 'Save signature' }).isDisabled(), true);
    await page.getByRole('tab', { name: 'Draw' }).click();
    await draw(page);
    await page.getByRole('button', { name: 'Save signature' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Save signature' }).click();
    const alert = page.getByRole('dialog').getByRole('alert');
    await alert.waitFor();
    assert.match(await alert.innerText(), /does not look like a signature/);
    assert.ok(!(await page.locator('body').innerText()).includes('PRIVATE'));
    assert.equal(fake.state.posts.length, 1);
  }, VIEW);
});

test('responsive 360–1440px in Light, System-dark and Dark: no overflow, AA text, white signature paper', async () => {
  const current = version(11, 2);
  const replaced = version(10, 1, { is_active: false, deactivated_at: '2026-12-01T00:00:00+00:00' });
  const fake = server({ overview: { current, history: [current, replaced] } });
  await scene(fake.handle, async (page) => {
    for (const [preference, scheme] of [['light', 'light'], ['system', 'dark'], ['dark', 'dark']]) {
      await page.emulateMedia({ colorScheme: scheme });
      await page.evaluate((v) => localStorage.setItem('ctug-theme', v), preference);
      for (const width of [360, 768, 1024, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        await page.goto(new URL(page.url()).origin + VIEW);
        await page.getByRole('table', { name: 'Signature versions' }).waitFor();
        await page.waitForLoadState('networkidle');
        const layout = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
        assert.ok(layout.scroll <= layout.width, `${preference} ${width}px overflow ${layout.scroll}`);
        for (const { text, ratio } of await contrastReport(page, `${DASHBOARD_TEXT}, main td, main th, [role="tab"]`)) {
          assert.ok(ratio >= 4.5, `${preference} ${width}px "${text}" ${ratio.toFixed(2)}`);
        }
        const paper = await page.getByRole('img', { name: /Signature drawing area/ }).evaluate((n) => getComputedStyle(n).backgroundColor);
        assert.equal(paper, 'rgb(255, 255, 255)');
      }
    }
    assert.equal(fake.state.posts.length, 0);
  }, VIEW);
});
