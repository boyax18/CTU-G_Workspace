import assert from 'node:assert/strict';
import { test } from 'node:test';
import { join } from 'node:path';
import { scene } from './registrationHarness.mjs';
import { contrastReport } from './contrastProbe.mjs';

process.env.VITE_WORKSPACE_REGISTRATION_REVIEW_LIST_ENABLED = '1';

const READ = 'accounts.registration_requests.read';
const LIST = '/api/v1/admin/registration-requests/';
const anonymous = { authenticated: false };
const account = {
  authenticated: true, account: { school_id: '7241001', roles: ['Admin', 'Instructor'] }, permissions: [READ],
  role_context: { enabled: true, active_role_id: 1, choices: [{ role_id: 1, role_name: 'Admin' }, { role_id: 2, role_name: 'Instructor' }] },
};
const fixture = ({ path, respond, route }) => {
  if (path.endsWith('/session/')) return respond(account);
  if (path === LIST) return respond({
    results: [{ account_id: 8, school_id: '7241002', full_name: 'Sample Applicant', requested_role: 'Student',
      created_at: '2026-11-10T09:15:00+08:00', email_verified: true, email: 'sample@example.edu' }],
    page: 1, page_size: 20, has_next: false,
  });
  return route.abort();
};

const trigger = (page) => page.getByRole('button', { name: 'Appearance', exact: true });
const menu = (page) => page.getByRole('menu', { name: 'Appearance', exact: true });
const option = (page, name) => menu(page).getByRole('menuitemradio', { name, exact: true });
const rootAppearance = (page) => page.evaluate(() => {
  const root = document.documentElement;
  return [root.dataset.theme, root.dataset.style, root.style.colorScheme];
});

test('Appearance defaults, validates storage, and applies independently with keyboard and touch', async () => {
  await scene(fixture, async (page) => {
    assert.deepEqual(await rootAppearance(page), ['system', 'glass', 'light']);
    await trigger(page).press('Enter');
    await option(page, 'System').waitFor();
    assert.ok((await trigger(page).boundingBox()).height >= 44);
    assert.ok((await option(page, 'Solid').boundingBox()).height >= 44);
    assert.ok(await option(page, 'System').evaluate((element) => document.activeElement === element));
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('Space');
    assert.deepEqual(await rootAppearance(page), ['dark', 'glass', 'dark']);
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('Enter');
    assert.deepEqual(await rootAppearance(page), ['dark', 'solid', 'dark']);
    assert.equal(await option(page, 'Dark').getAttribute('aria-checked'), 'true');
    assert.equal(await option(page, 'Solid').getAttribute('aria-checked'), 'true');
    if (evidence) await page.screenshot({ path: join(evidence, 'mobile-appearance.png') });
    await page.keyboard.press('Escape');
    assert.ok(await trigger(page).evaluate((element) => document.activeElement === element));
    await menu(page).waitFor({ state: 'hidden' });

    await page.reload();
    assert.deepEqual(await rootAppearance(page), ['dark', 'solid', 'dark']);
    await page.evaluate(() => localStorage.setItem('ctug-style', 'unknown'));
    await page.reload();
    assert.deepEqual(await rootAppearance(page), ['dark', 'glass', 'dark']);
    await page.evaluate(() => localStorage.setItem('ctug-theme', 'green'));
    await page.reload();
    assert.deepEqual(await rootAppearance(page), ['system', 'glass', 'light']);

    await page.addInitScript(() => {
      Object.defineProperty(window, 'localStorage', {
        get() { throw new DOMException('Storage denied', 'SecurityError'); },
      });
    });
    await page.reload();
    assert.deepEqual(await rootAppearance(page), ['system', 'glass', 'light']);
    await trigger(page).tap();
    await option(page, 'Solid').tap();
    assert.deepEqual(await rootAppearance(page), ['system', 'solid', 'light']);
    await page.emulateMedia({ colorScheme: 'dark' });
    await page.waitForFunction(() => document.documentElement.style.colorScheme === 'dark');
    assert.deepEqual(await rootAppearance(page), ['system', 'solid', 'dark']);
    await page.touchscreen.tap(6, 120);
    await menu(page).waitFor({ state: 'hidden' });
  }, '/register', { hasTouch: true, viewport: { width: 360, height: 720 }, colorScheme: 'light', reducedMotion: 'reduce' });
});

test('a saved appearance follows public navigation, mocked sign-in, dashboard routes and mocked sign-out', async () => {
  let active = false;
  await scene(({ path, respond, route }) => {
    if (path.endsWith('/login/')) { active = true; return respond(account); }
    if (path.endsWith('/logout/')) { active = false; return respond(anonymous); }
    if (path.endsWith('/session/')) return respond(active ? account : anonymous);
    return route.abort();
  }, async (page, seen) => {
    await trigger(page).click();
    await option(page, 'Dark').click();
    await option(page, 'Solid').click();
    await page.keyboard.press('Escape');
    await page.goto(new URL('/register', page.url()).href);
    assert.deepEqual(await rootAppearance(page), ['dark', 'solid', 'dark']);
    await page.goto(new URL('/#login', page.url()).href);
    await page.getByLabel('CTU-G ID', { exact: true }).fill('7241001');
    await page.getByLabel('Password', { exact: true }).fill('Fictional!9374');
    await page.locator('#login-panel').getByRole('button', { name: 'Sign In', exact: true }).click();
    await page.waitForURL('**/dashboard');
    await page.getByRole('heading', { name: 'Dashboard', level: 1 }).waitFor();
    assert.deepEqual(await rootAppearance(page), ['dark', 'solid', 'dark']);
    await page.getByRole('link', { name: 'My profile' }).click();
    await page.getByRole('heading', { name: 'My profile', level: 1 }).waitFor();
    assert.deepEqual(await rootAppearance(page), ['dark', 'solid', 'dark']);
    await page.getByRole('button', { name: 'Sign out', exact: true }).click();
    await page.waitForURL((url) => url.pathname === '/');
    assert.deepEqual(await rootAppearance(page), ['dark', 'solid', 'dark']);
    assert.deepEqual(seen.mutations.map((entry) => entry.path), ['/api/v1/auth/login/', '/api/v1/auth/logout/']);
  }, '/', { reducedMotion: 'reduce', viewport: { width: 1280, height: 820 } });
});

const palettes = [
  { slug: 'ivory', theme: 'Light', os: 'light', canvas: '#F5F3ED' },
  { slug: 'emerald', theme: 'System', os: 'dark', canvas: '#0D1C19' },
  { slug: 'midnight', theme: 'Dark', os: 'light', canvas: '#0B1120' },
];
const evidence = process.env.CTUG_APPEARANCE_EVIDENCE_DIR;

async function measure(page, selector, pseudo = null) {
  return page.locator(selector).first().evaluate((node, pseudo) => {
    const { backgroundColor, backgroundImage, backdropFilter, animationName, transitionDuration } = getComputedStyle(node, pseudo);
    const alpha = Number(backgroundColor.match(/[\d.]+/g)?.[3] ?? 1);
    return { alpha, backgroundImage, backdropFilter, animationName, transitionDuration };
  }, pseudo);
}
async function assertSurface(page, selector, style, blur, glassAlphaCeiling, pseudo) {
  const layer = await measure(page, selector, pseudo);
  if (style === 'glass') {
    assert.equal(layer.backdropFilter, blur ? `blur(${blur}px)` : 'none', selector);
    assert.ok(layer.alpha > 0 && layer.alpha <= glassAlphaCeiling, `${selector} opacity ${layer.alpha}`);
  } else {
    assert.equal(layer.backdropFilter, 'none', selector);
    assert.equal(layer.alpha, 1, selector);
  }
  return layer;
}
async function assertContrast(page, selector) {
  const rows = await contrastReport(page, selector);
  assert.ok(rows.length > 0, selector);
  for (const { text, ratio } of rows) assert.ok(ratio >= 4.5, text + ' contrast ' + ratio.toFixed(2));
}
const withinViewport = (page) => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);

test('all six appearances keep the public hero, login, registration and dashboard usable', async () => {
  let signedIn = false;
  await scene((args) => args.path.endsWith('/session/') && !signedIn ? args.respond(anonymous) : fixture(args),
    async (page) => {
      for (const palette of palettes) {
        await page.emulateMedia({ colorScheme: palette.os });
        signedIn = false;
        await page.goto(new URL('/', page.url()).href);
        await page.getByLabel('Password', { exact: true }).waitFor();
        await trigger(page).click();
        await option(page, palette.theme).click();
        await page.keyboard.press('Escape');
        for (const style of ['solid', 'glass']) {
          await page.evaluate(async () => { await document.fonts.ready; });
          const originalLayout = await page.locator('.public-hero-layout').boundingBox();
          await trigger(page).click();
          await option(page, style === 'solid' ? 'Solid' : 'Glass').click();
          assert.deepEqual(await page.locator('.public-hero-layout').boundingBox(), originalLayout);
          assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--bg-from').trim()), palette.canvas);
          const menuBox = await menu(page).boundingBox();
          assert.ok(menuBox.x >= 0 && menuBox.x + menuBox.width <= await page.evaluate(() => innerWidth));
          await assertSurface(page, '.appearance-menu', style, 18, 0.88);
          await assertContrast(page, '.appearance-title, .appearance-label, .appearance-option, .appearance-description');
          await page.keyboard.press('Escape');

          for (const width of [320, 360, 768, 1024, 1440]) {
            await page.setViewportSize({ width, height: 900 });
            assert.ok(await withinViewport(page), 'public overflow at ' + width);
            const intro = await page.locator('.public-hero-intro').boundingBox();
            const login = await page.locator('#login-panel').boundingBox();
            assert.ok(width >= 1024 ? intro.x + intro.width < login.x : intro.y + intro.height < login.y,
              'public layout at ' + width);
            if (width >= 1024) {
              assert.ok(Math.abs(intro.y + intro.height / 2 - 482) <= 1, 'centered intro at ' + width);
              assert.ok(Math.abs(login.y + login.height / 2 - 482) <= 1, 'centered login at ' + width);
            }
          }
          const login = await assertSurface(page, '#login-panel', style, 14, 0.71);
          assert.equal(login.animationName, 'none', 'reduced motion');
          assert.equal((await measure(page, '.site-bg-overlay')).animationName, 'none');
          await assertContrast(page, '#home h1, .public-hero-intro p, #login-panel h2, #login-panel p, #login-panel label, #login-panel .btn');
          if (evidence) await page.screenshot({ path: join(evidence, palette.slug + '-' + style + '-public.png') });

          await page.goto(new URL('/register', page.url()).href);
          await page.locator('.public-auth-panel h1').waitFor();
          assert.equal((await rootAppearance(page))[1], style);
          for (const width of [320, 360, 768, 1024, 1440]) {
            await page.setViewportSize({ width, height: 900 });
            assert.ok(await withinViewport(page), 'registration overflow at ' + width);
            await assertContrast(page, '.public-auth-panel h1, .public-auth-panel label, .public-auth-panel .btn-primary');
          }

          signedIn = true;
          await page.goto(new URL('/dashboard', page.url()).href);
          await page.getByRole('heading', { name: 'Dashboard', level: 1 }).waitFor();
          const expectedLinks = await page.getByRole('navigation', { name: 'Dashboard navigation' }).getByRole('link').allTextContents();
          assert.deepEqual(expectedLinks.map((label) => label.trim()), ['Dashboard', 'Account management']);
          const glass = style === 'glass';
          const headerLayer = glass ? '::before' : null;
          await assertSurface(page, '.dashboard-sidebar', style, 20, 0.78);
          await assertSurface(page, '.dashboard-sidebar-card', style, 0, 0.43);
          await assertSurface(page, '#workspace-role-context', style, 0, 0.80);
          const header = await assertSurface(page, '.dashboard-topbar', style, 20, 0.57, headerLayer);
          await assertSurface(page, '.dashboard-module-card', style, 14, 0.45);
          await trigger(page).click();
          assert.deepEqual(await measure(page, '.dashboard-topbar', headerLayer), header);
          await assertSurface(page, '.appearance-menu', style, 20, 0.80);
          await assertContrast(page, '.appearance-title, .appearance-label, .appearance-option, .appearance-description');
          await page.keyboard.press('Escape');
          assert.equal((await measure(page, '.dashboard-app')).animationName, 'none');
          assert.equal((await measure(page, '.dashboard-sidebar')).transitionDuration, '0s');
          if (glass) {
            assert.match((await measure(page, 'html')).backgroundImage, /linear-gradient/);
            for (const selector of ['.dashboard-app', '.dashboard-content', '#workspace-main', 'footer']) {
              const layer = await measure(page, selector);
              assert.equal(layer.alpha, 0, selector);
              assert.equal(layer.backgroundImage, 'none', selector);
            }
          }
          for (const width of [320, 360, 768, 1024, 1440]) {
            await page.setViewportSize({ width, height: 900 });
            assert.ok(await withinViewport(page), 'dashboard overflow at ' + width);
            await assertContrast(page, 'main h1, main h2, .dashboard-module-card span');
            if (width < 1024) {
              await trigger(page).click();
              const mobileMenu = await menu(page).boundingBox();
              assert.ok(mobileMenu.x >= 0 && mobileMenu.x + mobileMenu.width <= width);
              await page.keyboard.press('Escape');
              await page.getByRole('button', { name: 'Open navigation' }).click();
              assert.equal(await page.locator('#workspace-sidebar').evaluate((node) => Math.round(node.getBoundingClientRect().width)), 252);
              await assertContrast(page, '#workspace-sidebar .dashboard-nav-link span, .dashboard-sidebar-card label, .dashboard-sidebar-card p');
              await page.keyboard.press('Escape');
            }
          }
          if (evidence) await page.screenshot({ path: join(evidence, palette.slug + '-' + style + '-dashboard.png') });
          if (glass) {
            await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' }));
            await page.locator('.dashboard-topbar.is-scrolled').waitFor();
            const scrolledHeader = await assertSurface(page, '.dashboard-topbar', style, 20, 0.88, headerLayer);
            assert.ok(scrolledHeader.alpha > header.alpha);
            await page.evaluate(() => {
              const root = document.documentElement;
              const behindHeader = root.classList.contains('dark') ? 'white' : 'black';
              root.style.setProperty('--appearance-atmosphere', `linear-gradient(${behindHeader}, ${behindHeader})`);
            });
            await assertContrast(page, '.dashboard-topbar p, .dashboard-identity span');
            await page.evaluate(() => document.documentElement.style.removeProperty('--appearance-atmosphere'));
          }
          await page.getByRole('link', { name: 'My profile' }).click();
          await page.getByRole('heading', { name: 'Account details' }).waitFor();
          await assertSurface(page, '[aria-labelledby="profile-details"]', style, 14, 0.46);
          await page.getByRole('navigation', { name: 'Dashboard navigation' }).getByRole('link', { name: 'Account management' }).click();
          await page.getByRole('table').waitFor();
          const queue = await assertSurface(page, '.dashboard-panel:has(table)', style, 14, 0.46);
          if (glass) assert.match(queue.backgroundImage, /linear-gradient/);
          await assertSurface(page, '.dashboard-panel input[type="search"]', style, 0, 0.67);
          await assertSurface(page, 'table', 'solid');
          await page.setViewportSize({ width: 360, height: 900 });
          assert.equal((await measure(page, '.dashboard-data-surface')).alpha, glass ? 1 : 0);
          await page.setViewportSize({ width: 1440, height: 900 });
          assert.equal(await page.getByRole('button', { name: /^(approve|reject)/i }).count(), 0);
          await assertContrast(page, 'table th, table td, main label');
          const reviewUrl = page.url();
          const reviews = await page.getByRole('table').innerText();
          await trigger(page).click();
          await option(page, style === 'solid' ? 'Glass' : 'Solid').click();
          assert.equal(page.url(), reviewUrl);
          assert.equal(await page.getByRole('table').innerText(), reviews);
          assert.equal(await page.getByRole('button', { name: /^(approve|reject)/i }).count(), 0);
          signedIn = false;
          await page.goto(new URL('/', page.url()).href);
        }
      }
    }, '/', { viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
});

test('Glass falls back to opaque surfaces when the backdrop support branch is unavailable', async () => {
  await scene(fixture, async (page) => {
    await page.getByRole('heading', { name: 'Dashboard', level: 1 }).waitFor();
    await assertSurface(page, '.dashboard-sidebar', 'glass', 20, 0.78);
    const removed = await page.evaluate(() => {
      let count = 0;
      for (const sheet of document.styleSheets) {
        for (let i = sheet.cssRules.length - 1; i >= 0; i--) {
          const rule = sheet.cssRules[i];
          if (rule instanceof CSSSupportsRule && rule.conditionText.includes('backdrop-filter')) {
            sheet.deleteRule(i);
            count++;
          }
        }
      }
      return count;
    });
    assert.ok(removed > 0);
    assert.equal((await rootAppearance(page))[1], 'glass');
    await assertSurface(page, '.dashboard-sidebar', 'solid', 16);
    await assertSurface(page, '.dashboard-topbar', 'solid', 16);
    await assertSurface(page, '.dashboard-module-card', 'solid', 14);
    await trigger(page).click();
    await assertSurface(page, '.appearance-menu', 'solid', 18);
    await assertContrast(page, '.appearance-option');
  }, '/dashboard', { viewport: { width: 1280, height: 800 }, reducedMotion: 'reduce' });
});

test('hero and login entrances run once and never animate the backdrop', async () => {
  await scene(({ respond }) => respond(anonymous), async (page) => {
    const hero = page.locator('.public-hero-intro');
    const login = page.locator('#login-panel');
    assert.equal(await hero.evaluate(node => getComputedStyle(node).animationDuration), '0.45s');
    assert.equal(await login.evaluate(node => getComputedStyle(node).animationDuration), '0.35s');
    await page.waitForFunction(() => ['.public-hero-intro', '#login-panel'].every(selector =>
      document.querySelector(selector).getAnimations().length === 0));
    await trigger(page).click();
    await option(page, 'Solid').click();
    await option(page, 'Dark').click();
    await page.keyboard.press('Escape');
    assert.equal(await hero.evaluate(node => node.getAnimations().length), 0);
    assert.equal(await login.evaluate(node => node.getAnimations().length), 0);
    assert.equal((await measure(page, '.site-bg-overlay')).animationName, 'none');
  }, '/', { reducedMotion: 'no-preference', viewport: { width: 1440, height: 900 } });
});

test('mobile public navigation reaches the login panel below the hero', async () => {
  await scene(({ respond }) => respond(anonymous), async (page) => {
    await page.getByRole('button', { name: 'Open menu', exact: true }).tap();
    await page.locator('#mobile-menu').getByRole('button', { name: 'Sign In', exact: true }).tap();
    const id = page.getByLabel('CTU-G ID', { exact: true });
    assert.ok(await id.evaluate(node => node === document.activeElement));
    const panel = await page.locator('#login-panel').boundingBox();
    const header = await page.locator('.surface-header').boundingBox();
    assert.ok(panel.y >= header.y + header.height, 'login starts beneath the sticky header');
    assert.ok((await id.boundingBox()).y < 720, 'the focused field is visible');
  }, '/', { viewport: { width: 360, height: 720 }, hasTouch: true, reducedMotion: 'reduce' });
});
