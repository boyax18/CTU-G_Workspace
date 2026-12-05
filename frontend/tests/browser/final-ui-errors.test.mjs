import assert from 'node:assert/strict';
import { test } from 'node:test';
import { scene } from './registrationHarness.mjs';

process.env.VITE_WORKSPACE_ACCOUNT_DIRECTORY_ENABLED = '1';

const directory = '/dashboard?view=account-directory';
const accountList = '/api/v1/admin/school-accounts/';
const directoryModule = '**/AccountDirectoryPanel.tsx*';
const widths = [320, 360, 390, 430, 768, 1024, 1280, 1440, 1920];
const session = (permissions) => ({ authenticated: true, account: { school_id: '7241001', roles: ['Admin'] }, permissions });
const active = (locator) => locator.evaluate((node) => node === document.activeElement);
const withinPage = (page) => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);

function admin({ path, respond, route }) {
  if (path.endsWith('/session/')) return respond(session([
    'accounts.school_accounts.read', 'accounts.profile.self.update', 'clearance.signatures.self.manage',
  ]));
  if (path === accountList) return respond({
    results: [{ account_id: 21, school_id: '7241021', id_label: 'CTU-G ID', full_name: 'Example Student with a Long Name',
      roles: ['Student'], is_active: true, class_section: { state: 'unavailable', name: null } }],
    page: 1, page_size: 20, has_next: false, category: 'student', unclassified_count: 0, current_semester: null,
  });
  return route.abort();
}

test('public skip link and coarse field controls work at 320 CSS pixels', async () => {
  await scene(({ respond }) => respond({ authenticated: false }), async (page) => {
    const main = page.getByRole('main');
    await page.getByRole('heading', { name: 'Create Account', exact: true }).waitFor();
    await page.keyboard.press('Tab');
    const skip = page.getByRole('link', { name: 'Skip to main content' });
    assert.ok(await active(skip));
    assert.equal(await skip.evaluate((node) => getComputedStyle(node).outlineStyle), 'solid');
    await page.keyboard.press('Enter');
    assert.ok(await active(main));
    await page.keyboard.press('Tab');
    assert.ok(await main.evaluate((node) => node.contains(document.activeElement)));

    const toggle = page.getByRole('button', { name: 'Show password', exact: true });
    const { width, height } = await toggle.boundingBox();
    assert.ok(width >= 44 && height >= 44);
    await toggle.tap();
    assert.equal(await page.getByLabel('Password *', { exact: true }).getAttribute('type'), 'text');
    const footer = await page.getByRole('navigation', { name: 'Footer' }).getByRole('button', { name: 'Help' }).boundingBox();
    assert.ok(footer.width >= 44 && footer.height >= 44);
    assert.match(await page.locator('footer').innerText(), /© \d{4} CTU-G Workspace/);
    assert.ok(await withinPage(page));
  }, '/register', { hasTouch: true, reducedMotion: 'reduce', viewport: { width: 320, height: 720 } });
});

test('short landscape account menu scrolls inside the viewport and restores keyboard focus', async () => {
  await scene(admin, async (page) => {
    const trigger = page.getByRole('button', { name: /Account menu for/ });
    await trigger.press('ArrowDown');
    const menu = page.getByRole('menu', { name: 'Account', exact: true });
    await menu.waitFor();
    const { x, y, width, height } = await menu.boundingBox();
    assert.ok(x >= 0 && x + width <= 568 && y >= 0 && y + height <= 224);
    const rootScroll = await page.evaluate(() => scrollY);
    await page.keyboard.press('End');
    assert.ok(await active(menu.getByRole('menuitem', { name: 'Sign out of Workspace' })));
    assert.ok(await menu.evaluate((node) => node.scrollTop > 0));
    assert.equal(await page.evaluate(() => scrollY), rootScroll);
    await page.keyboard.press('Escape');
    await menu.waitFor({ state: 'hidden' });
    assert.ok(await active(trigger));
    await trigger.press('ArrowUp');
    await page.keyboard.press('Shift+Tab');
    await menu.waitFor({ state: 'hidden' });
    assert.ok(await active(page.getByRole('button', { name: 'Appearance', exact: true })));
    await page.getByRole('button', { name: 'Open navigation' }).press('Enter');
    await page.evaluate(() => document.fonts.ready);
    const drawerBrand = page.locator('#workspace-sidebar .type-brand');
    assert.equal(await drawerBrand.evaluate((node) => {
      const text = node.firstChild;
      const word = document.createRange();
      word.setStart(text, text.textContent.indexOf('Workspace'));
      word.setEnd(text, text.textContent.length);
      return word.getClientRects().length;
    }), 1);
  }, '/dashboard', { hasTouch: true, reducedMotion: 'reduce', viewport: { width: 568, height: 224 } });
});

test('directory reflows while its keyboard-scrollable table retains the data columns', async () => {
  await scene(admin, async (page) => {
    const table = page.getByRole('table', { name: 'Student accounts' });
    await table.waitFor();
    const columns = await table.getByRole('columnheader').allTextContents();
    for (const width of widths) {
      await page.setViewportSize({ width, height: 720 });
      assert.ok(await withinPage(page), `page overflows at ${width}px`);
      assert.deepEqual(await table.getByRole('columnheader').allTextContents(), columns);
    }
    await page.setViewportSize({ width: 320, height: 568 });
    const records = page.getByRole('region', { name: 'Student account records' });
    await records.focus();
    assert.ok(await active(records));
    assert.equal(await records.evaluate((node) => getComputedStyle(node).outlineStyle), 'solid');
    await page.keyboard.press('ArrowRight');
    await page.waitForFunction(() => document.activeElement.scrollLeft > 0);
    assert.ok(await withinPage(page));
    const fonts = await page.evaluate(async () => {
      await document.fonts.ready;
      return [...document.fonts].filter((font) => font.status === 'loaded').map((font) => font.family);
    });
    assert.ok(fonts.includes('Clash Grotesk') && fonts.includes('Geist Mono'), fonts.join(', '));
  }, directory, { reducedMotion: 'reduce' });
});

test('direct dashboard links authorize before requesting a deferred feature', async () => {
  let downloads = 0;
  await scene(({ respond }) => respond(session([])), async (page) => {
    await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
    assert.equal(downloads, 0);
  }, directory, { preparePage: (page) => page.route(directoryModule, (route) => { downloads++; return route.continue(); }) });
});

test('a failed deferred route reports recovery within the authorized dashboard shell', async () => {
  let finishDownload;
  const hold = new Promise((resolve) => { finishDownload = resolve; });
  await scene(admin, async (page) => {
    try {
      const loading = page.getByRole('status').filter({ hasText: 'Loading page' });
      await loading.waitFor();
      assert.ok((await loading.locator('..').boundingBox()).height >= 128);
    } finally { finishDownload(); }
    await page.getByRole('alert').filter({ hasText: 'This page could not load.' }).waitFor();
    assert.ok(await page.getByRole('button', { name: 'Reload page' }).isVisible());
    await page.getByRole('navigation', { name: 'Dashboard navigation' }).getByRole('link', { name: 'Dashboard' }).click();
    await page.getByRole('heading', { name: 'Dashboard', level: 1 }).waitFor();
  }, directory, { preparePage: (page) => page.route(directoryModule, async (route) => { await hold; await route.abort(); }) });
});
