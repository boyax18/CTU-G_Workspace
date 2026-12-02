import assert from 'node:assert/strict';
import { test } from 'node:test';
import { scene } from './registrationHarness.mjs';
import { contrastReport } from './contrastProbe.mjs';

const appearances = {
  light: { background: '#F5F3ED', accent: '#174B38', sidebar: '#174B38', scheme: 'light' },
  green: { background: '#0D1C19', accent: '#D8B878', sidebar: '#19382F', scheme: 'dark' },
  dark: { background: '#0B1120', accent: '#2DD4BF', sidebar: '#172337', scheme: 'dark' },
};
const account = { authenticated: true, account: { school_id: '7241001', roles: ['Admin'] }, permissions: [] };
const fixture = ({ path, respond, route }) => {
  if (path.endsWith('/session/')) return respond(account);
  return route.abort();
};

async function appearance(page, expected) {
  await page.waitForFunction(({ background, scheme }) => {
    const root = getComputedStyle(document.documentElement);
    return root.getPropertyValue('--bg-from').trim() === background
      && root.colorScheme === scheme
      && document.querySelector('meta[name="theme-color"]').content === background;
  }, expected);
  const accent = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--accent').trim());
  assert.equal(accent, expected.accent);
  const sidebar = page.locator('.dashboard-sidebar');
  if (await sidebar.count()) {
    assert.equal(await sidebar.evaluate((element) => getComputedStyle(element).getPropertyValue('--db-sidebar').trim()), expected.sidebar);
  }
}

test('approved appearances follow the stored theme and live OS preference on both surfaces', async () => {
  await scene(fixture, async (page) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
    const selector = page.getByRole('radiogroup', { name: 'Color theme' }).filter({ visible: true });
    const system = selector.getByRole('radio', { name: 'System default' });
    const dark = selector.getByRole('radio', { name: 'Dark', exact: true });
    const light = selector.getByRole('radio', { name: 'Light', exact: true });
    await system.click();
    await appearance(page, appearances.light);
    await page.emulateMedia({ colorScheme: 'dark' });
    await appearance(page, appearances.green);
    await dark.click();
    await appearance(page, appearances.dark);
    await page.emulateMedia({ colorScheme: 'light' });
    await appearance(page, appearances.dark);
    await page.reload();
    await appearance(page, appearances.dark);
    assert.equal(await dark.getAttribute('aria-checked'), 'true');
    await light.click();
    await page.emulateMedia({ colorScheme: 'dark' });
    await appearance(page, appearances.light);
    assert.equal(await page.evaluate(() => localStorage.getItem('ctug-theme')), 'light');
    await system.click();
    await appearance(page, appearances.green);
    assert.equal(await page.evaluate(() => localStorage.getItem('ctug-theme')), 'system');
  }, '/register');

  await scene(fixture, async (page) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.getByRole('heading', { name: 'Dashboard', level: 1 }).waitFor();
    await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
    await appearance(page, appearances.light);
    await page.emulateMedia({ colorScheme: 'dark' });
    await appearance(page, appearances.green);
    await page.getByRole('radio', { name: 'Dark', exact: true }).click();
    await appearance(page, appearances.dark);
  }, '/dashboard');
});

test('local variable fonts, responsive scale and focus stay readable', async () => {
  await scene(fixture, async (page) => {
    await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
    const fontResponses = [];
    page.on('response', (response) => {
      if (response.request().resourceType() === 'font') fontResponses.push(response);
    });
    await page.reload();
    const fonts = await page.evaluate(async () => {
      const clash = await document.fonts.load('600 32px "Clash Grotesk"', 'CTU-G Workspace');
      const geist = await document.fonts.load('500 14px "Geist Mono"', '₱1,250.00');
      return [clash[0]?.status, geist[0]?.status];
    });
    assert.deepEqual(fonts, ['loaded', 'loaded']);
    assert.equal(fontResponses.length, 2);
    assert.ok(fontResponses.every((response) => response.ok() && new URL(response.url()).origin === new URL(page.url()).origin));

    await page.evaluate(() => {
      const sample = document.createElement('span');
      sample.id = 'peso-font-sample';
      sample.className = 'type-money';
      sample.textContent = '₱1,250.00';
      document.querySelector('.surface-glass').append(sample);
    });
    const inspector = await page.context().newCDPSession(page);
    await inspector.send('DOM.enable');
    await inspector.send('CSS.enable');
    const { root } = await inspector.send('DOM.getDocument');
    const { nodeId } = await inspector.send('DOM.querySelector', { nodeId: root.nodeId, selector: '#peso-font-sample' });
    const { fonts: pesoFonts } = await inspector.send('CSS.getPlatformFontsForNode', { nodeId });
    assert.equal(pesoFonts.length, 1, 'peso and digits use the same face');
    assert.match(pesoFonts[0].familyName, /^Geist Mono/);
    assert.equal(pesoFonts[0].isCustomFont, true);
    await inspector.detach();
    await page.locator('#peso-font-sample').evaluate((element) => element.remove());

    const field = page.getByLabel('CTU-G ID *', { exact: true });
    for (const width of [360, 768, 1024, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      assert.equal(await field.evaluate((element) => getComputedStyle(element).fontSize), '16px');
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    }
    await field.focus();
    assert.deepEqual(await field.evaluate((element) => {
      const style = getComputedStyle(element);
      return [style.outlineWidth, style.outlineOffset, style.transitionDuration];
    }), ['2px', '2px', '0s']);
  }, '/register');

  await scene(fixture, async (page) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' });
    const getStarted = page.locator('#home').getByRole('button', { name: 'Get Started', exact: true });
    for (const theme of ['Light', 'System default', 'Dark']) {
      await page.getByRole('radio', { name: theme, exact: true }).filter({ visible: true }).click();
      await getStarted.hover();
      const [result] = await contrastReport(page, '#home .btn-primary:hover');
      assert.ok(result.ratio >= 4.5, `${theme} primary action hover: ${result.ratio}`);
    }
  }, '/');
});
