import assert from 'node:assert/strict';
import { test } from 'node:test';
import { scene } from './registrationHarness.mjs';

const anonymous = ({ respond }) => respond({ authenticated: false });

async function recordHeroFrames(page) {
  await page.addInitScript(() => {
    window.heroFrames = [];
    function sample() {
      const intro = document.querySelector('.public-hero-intro');
      const panel = document.getElementById('login-panel');
      if (intro && panel && window.heroFrames.length < 240) {
        const box = (element) => {
          const { top, height } = element.getBoundingClientRect();
          return { top, height };
        };
        window.heroFrames.push({
          y: scrollY, intro: box(intro), panel: box(panel), home: box(document.getElementById('home')),
          viewport: innerHeight, focus: document.activeElement?.id,
        });
      }
      if (window.heroFrames.length < 240) requestAnimationFrame(sample);
    }
    requestAnimationFrame(sample);
  });
}

function centered(frame) {
  const center = ({ top, height }) => top + height / 2;
  assert.equal(frame.y, 0);
  assert.equal(frame.home.top, 64);
  assert.equal(frame.home.height, frame.viewport - frame.home.top);
  assert.ok(Math.abs(center(frame.intro) - center(frame.home)) <= 1, JSON.stringify(frame));
  assert.ok(Math.abs(center(frame.panel) - center(frame.home)) <= 1, JSON.stringify(frame));
}

async function firstLayout(page, assertPosition) {
  await page.waitForFunction(() => window.heroFrames.length >= 2);
  await page.evaluate(() => document.fonts.ready.then(() => true));
  const frames = await page.evaluate(() => window.heroFrames);
  frames.forEach(assertPosition);
  assert.deepEqual(frames[0].intro, frames.at(-1).intro);
  assert.deepEqual(frames[0].panel, frames.at(-1).panel);
  assert.ok(frames.every(({ focus }) => focus !== 'school-id' && focus !== 'login-panel'));
}

test('desktop entry, normal refresh and hard refresh keep the hero centered from its first frame', async () => {
  await scene(anonymous, async (page) => {
    await firstLayout(page, centered);
    await page.reload();
    await firstLayout(page, centered);

    await page.goto(new URL('/#login', page.url()).href);
    await page.getByRole('navigation', { name: 'Primary' }).getByRole('button', { name: 'Services', exact: true }).click();
    await page.waitForFunction(() => scrollY > 0);
    await page.reload();
    await firstLayout(page, centered);
    const cdp = await page.context().newCDPSession(page);
    try {
      await Promise.all([page.waitForEvent('load'), cdp.send('Page.reload', { ignoreCache: true })]);
      await firstLayout(page, centered);
    } finally { await cdp.detach(); }
  }, '/', { viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce', preparePage: recordHeroFrames });
});

test('direct desktop login and on-page Sign In use the hero start with distinct focus behavior', async () => {
  await scene(anonymous, async (page) => {
    await firstLayout(page, centered);
    const header = page.locator('.surface-header');
    const services = header.getByRole('button', { name: 'Services', exact: true });
    await services.click();
    await page.waitForFunction(() => document.querySelector('#services').getBoundingClientRect().top === 64);

    await header.getByRole('button', { name: 'Sign In', exact: true }).press('Enter');
    await page.waitForFunction(() => scrollY === 0 && document.activeElement.id === 'school-id');
    centered(await page.evaluate(() => window.heroFrames.at(-1)));

    await page.goto(new URL('/#services', page.url()).href);
    await page.waitForFunction(() => document.querySelector('#services').getBoundingClientRect().top === 64);
    await page.goto(new URL('/#login', page.url()).href);
    await page.waitForFunction(() => scrollY === 0);
    await page.goBack();
    await page.waitForFunction(() => document.querySelector('#services').getBoundingClientRect().top === 64);
  }, '/#login', { viewport: { width: 1440, height: 900 }, preparePage: recordHeroFrames });
});

test('stacked direct login starts below the sticky header without focusing a field', async () => {
  for (const width of [360, 768]) {
    await scene(anonymous, async (page) => {
      await firstLayout(page, ({ intro, panel }) => {
        assert.ok(Math.abs(panel.top - 80) <= 1, `login top is ${panel.top}`);
        assert.ok(intro.top + intro.height < panel.top);
      });
      await page.keyboard.press('Tab');
      assert.equal(await page.evaluate(() => document.activeElement.id), 'school-id');
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth === innerWidth));
    }, '/#login', { viewport: { width, height: 720 }, hasTouch: true, preparePage: recordHeroFrames });
  }
});

test('login keeps its theme border and visible control focus in all six appearances', async () => {
  for (const [theme, colorScheme] of [['light', 'light'], ['system', 'dark'], ['dark', 'dark']]) {
    await scene(anonymous, async (page) => {
      const panel = page.locator('#login-panel');
      const appearance = page.getByRole('button', { name: 'Appearance', exact: true });
      const checkBorder = async () => {
        const styles = await panel.evaluate(card => {
          const css = getComputedStyle(card);
          return [css.outlineStyle, css.borderTopStyle, css.borderTopWidth, card.matches(':focus'), scrollY];
        });
        assert.deepEqual(styles, ['none', 'solid', '1px', false, 0]);
      };
      await checkBorder();
      for (const style of ['Solid', 'Glass']) {
        await appearance.click();
        await page.getByRole('menuitemradio', { name: style, exact: true }).click();
        await page.keyboard.press('Escape');
        await checkBorder();
        await page.goto(new URL('/#services', page.url()).href);
        await page.goto(new URL('/#login', page.url()).href);
        await checkBorder();
        await page.reload();
        await checkBorder();

        for (const control of [
          panel.getByLabel('CTU-G ID', { exact: true }),
          panel.getByLabel('Password', { exact: true }),
          panel.getByRole('button', { name: 'Show password', exact: true }),
          panel.getByRole('button', { name: 'Sign In', exact: true }),
          panel.getByRole('link', { name: 'Forgot Password?' }),
        ]) {
          await page.keyboard.press('Tab');
          assert.ok(await control.evaluate(element => element === document.activeElement &&
            element.matches(':focus-visible') && getComputedStyle(element).outlineWidth === '2px' &&
            getComputedStyle(element).outlineStyle === 'solid'));
        }
        await checkBorder();
      }
    }, '/#login', {
      colorScheme, reducedMotion: 'reduce', viewport: { width: 1440, height: 900 },
      preparePage: page => page.addInitScript(theme => localStorage.setItem('ctug-theme', theme), theme),
    });
  }
});

test('a short desktop viewport keeps the two columns aligned and the full card reachable', async () => {
  await scene(anonymous, async (page) => {
    await firstLayout(page, ({ home, intro, panel, viewport, y }) => {
      assert.equal(y, 0);
      assert.equal(home.top, 64);
      assert.ok(home.top + home.height > viewport);
      assert.ok(Math.abs(intro.top + intro.height / 2 - panel.top - panel.height / 2) <= 1);
    });
    await page.mouse.wheel(0, 90);
    await page.waitForFunction(() => scrollY > 0 && document.getElementById('login-panel').getBoundingClientRect().bottom <= innerHeight);
  }, '/#login', { viewport: { width: 1280, height: 500 }, reducedMotion: 'reduce', preparePage: recordHeroFrames });
});

test('late typography and session responses leave the hero and login footprint stable', async () => {
  let releaseSession;
  const sessionReady = new Promise(resolve => { releaseSession = resolve; });
  await scene(async ({ respond }) => {
    await sessionReady;
    return respond({ authenticated: true, account: { school_id: '1234567', roles: ['Student'] }, permissions: [] });
  }, async (page) => {
    try {
      await firstLayout(page, centered);
      const original = await page.locator('#login-panel').boundingBox();
      releaseSession();
      await page.getByRole('button', { name: 'Continue to Dashboard' }).waitFor();
      assert.deepEqual(await page.locator('#login-panel').boundingBox(), original);
      assert.equal(await page.getByRole('textbox', { name: 'CTU-G ID', exact: true }).count(), 0);
    } finally { releaseSession(); }
  }, '/#login', {
    viewport: { width: 1180, height: 840 },
    preparePage: async (page) => {
      await recordHeroFrames(page);
      await page.route('**/ClashGrotesk-Variable.woff2', async (route) => {
        await page.waitForFunction(() => window.heroFrames.length >= 12);
        await route.continue();
      });
    },
  });
});
