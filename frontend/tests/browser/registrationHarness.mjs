// Repository UI tests: fresh headless browser profile, localhost-only, all API mocked.
// Uses the existing node:test runner and installed Edge; no real credentials/mail/DB.
import { before, after } from 'node:test';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';
import { createServer } from 'vite';

const frontend = fileURLToPath(new URL('../../', import.meta.url));
const reference = 'a'.repeat(32);
const privateText = 'PRIVATE-SMTP-OTP-654321-ENCRYPTION-KEY';
const summary = { status: 'verification_required', delivery_sent: true, expires_in: 1800, retry_after: 0, resends_remaining: 3, attempts_remaining: 5 };
const failure = (code, extra = {}) => ({ status: code, ...extra, error: { code, message: privateText, request_id: reference, ...(code === 'resend_cooldown' ? { retry_after: 30 } : {}) } });
let browser, server, origin, cacheDir;

before(async () => {
  // Each node:test worker needs its own optimizer files and listener.
  cacheDir = await mkdtemp(join(tmpdir(), 'ctug-browser-vite-'));
  server = await createServer({
    root: frontend,
    envDir: false,
    cacheDir,
    server: { host: '127.0.0.1', strictPort: true, watch: null, hmr: false },
  });
  await server.listen(0);
  origin = `http://127.0.0.1:${server.httpServer.address().port}`;
  browser = await chromium.launch({ headless: true,
    ...(process.env.PLAYWRIGHT_EXECUTABLE_PATH ? { executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH }
      : { channel: process.env.CTUG_TEST_BROWSER_CHANNEL || (process.platform === 'win32' ? 'msedge' : 'chromium') }),
  });
}, { timeout: 45000 });

after(async () => {
  try {
    await browser?.close();
  } finally {
    await server?.close();
    if (cacheDir) await rm(cacheDir, { recursive: true, force: true });
  }
});

async function scene(handler, check, pathname = '/register/verify', { preparePage, ...contextOptions } = {}) {
  const context = await browser.newContext(contextOptions);
  const page = await context.newPage();
  const seen = { mutations: [], statusReads: 0, csrfReads: 0 };
  await page.route('**/*', async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin) return route.abort();
    if (!url.pathname.startsWith('/api/')) return route.continue();
    const respond = (body, status = 200, headers = {}) => route.fulfill({ status, contentType: 'application/json',
      headers: { 'X-Request-ID': reference, ...headers }, body: JSON.stringify(body) });
    if (url.pathname.endsWith('/csrf/')) {
      seen.csrfReads++;
      return respond({ csrfToken: 'test-csrf-' + seen.csrfReads });
    }
    if (request.method() === 'POST') seen.mutations.push({ path: url.pathname, body: request.postDataJSON(), csrf: request.headers()['x-csrftoken'] });
    if (url.pathname.endsWith('/verification/')) seen.statusReads++;
    return handler({ path: url.pathname, request, route, respond, seen });
  });
  // Diagnostics only (no assertion changes): a failing scene reports page errors, console errors, failed and
  // still-pending requests and renderer crashes, so a timeout can be told apart from a stalled request or crash.
  const notes = [];
  const pending = new Map();
  const where = (request) => `${request.method()} ${new URL(request.url()).pathname}`;
  page.on('pageerror', (error) => notes.push(`pageerror: ${String(error?.message ?? error).slice(0, 300)}`));
  page.on('console', (message) => { if (message.type() === 'error') notes.push(`console: ${message.text().slice(0, 300)}`); });
  page.on('crash', () => notes.push('crash: the renderer crashed'));
  page.on('request', (request) => pending.set(request, Date.now()));
  page.on('requestfinished', (request) => pending.delete(request));
  page.on('requestfailed', (request) => {
    pending.delete(request);
    notes.push(`requestfailed: ${where(request)} ${request.failure()?.errorText ?? ''}`);
  });
  const started = Date.now();
  try { await preparePage?.(page); await page.goto(origin + pathname); await check(page, seen); }
  catch (error) {
    const open = [...pending].map(([request, since]) => `${where(request)} (${Date.now() - since} ms)`);
    const note = `Scene diagnostics: ${JSON.stringify({ elapsed_ms: Date.now() - started, url: page.url(),
      notes: notes.slice(-15), pending: open.slice(0, 15) })}`;
    if (error instanceof Error) {
      error.message += `\n${note}`;
      if (error.stack) error.stack += `\n${note}`;
    }
    throw error;
  }
  finally { await context.close(); }
}

async function submitCode(page) {
  await page.getByLabel('Verification code', { exact: true }).fill('123456');
  await page.getByLabel('Verification code', { exact: true }).press('Enter');
}

async function fillRegistration(page, role = 'Student') {
  await page.getByLabel('Register as', { exact: true }).selectOption(role);
  await page.getByLabel('CTU-G ID *', { exact: true }).fill('1234567');
  await page.getByLabel('Email *', { exact: true }).fill('fictional@example.edu');
  await page.getByLabel('First Name *', { exact: true }).fill('Test');
  await page.getByLabel('Last Name *', { exact: true }).fill('Applicant');
  await page.getByLabel('Password *', { exact: true }).fill('Copper!River7392');
  await page.getByLabel('Confirm Password *', { exact: true }).fill('Copper!River7392');
}


export { scene, summary, failure, reference, privateText, submitCode, fillRegistration };
