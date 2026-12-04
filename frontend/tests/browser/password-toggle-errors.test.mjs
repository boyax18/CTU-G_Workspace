import assert from 'node:assert/strict';
import { test } from 'node:test';
import { scene } from './registrationHarness.mjs';

const fixture = ({ path, respond, route }) => {
  if (path.endsWith('/session/')) return respond({ authenticated: false });
  if (path.endsWith('/forgot-password/')) return respond({ status: 'code_requested', resend_after: 60, code_valid_seconds: 600 }, 202);
  if (path.endsWith('/forgot-password/verify/')) return respond({ status: 'verified' });
  return route.abort();
};

async function assertNativeRevealHidden(page, id) {
  if (!await page.evaluate(() => navigator.userAgent.includes(' Edg/'))) return;
  const cdp = await page.context().newCDPSession(page);
  try {
    const { root } = await cdp.send('DOM.getDocument', { pierce: true });
    const { nodeId } = await cdp.send('DOM.querySelector', { nodeId: root.nodeId, selector: `#${id}` });
    const { node } = await cdp.send('DOM.describeNode', { nodeId, depth: -1, pierce: true });
    const container = node.shadowRoots[0].children.find(child => child.attributes?.includes('text-field-container'));
    const reveal = container.children.find(child => child.attributes?.includes('-ms-reveal'));
    const { object } = await cdp.send('DOM.resolveNode', { backendNodeId: reveal.backendNodeId });
    const { result } = await cdp.send('Runtime.callFunctionOn', {
      objectId: object.objectId,
      functionDeclaration: 'function () { return getComputedStyle(this).display; }',
      returnByValue: true,
    });
    assert.equal(result.value, 'none');
  } finally { await cdp.detach(); }
}

async function checkToggle(page, id) {
  const field = page.locator(`#${id}`);
  const toggle = page.locator(`button[aria-controls="${id}"]`);
  const value = 'Moss!Harbor5287';
  const paint = () => toggle.evaluate(button => {
    const css = getComputedStyle(button);
    return [css.backgroundColor, css.borderTopWidth, css.boxShadow, css.transform, css.transitionProperty];
  });

  await field.pressSequentially(value);
  assert.equal(await toggle.count(), 1);
  assert.equal(await toggle.getAttribute('aria-pressed'), 'false');
  assert.equal(await field.getAttribute('type'), 'password');
  await assertNativeRevealHidden(page, id);

  await page.mouse.move(0, 0);
  await toggle.evaluate(button => Promise.all(button.getAnimations().map(animation => animation.finished)));
  const restingColor = await toggle.evaluate(button => getComputedStyle(button).color);
  const flatPaint = ['rgba(0, 0, 0, 0)', '0px', 'none', 'none', 'color'];
  assert.deepEqual(await paint(), flatPaint);
  await toggle.hover();
  await toggle.evaluate(button => Promise.all(button.getAnimations().map(animation => animation.finished)));
  assert.notEqual(await toggle.evaluate(button => getComputedStyle(button).color), restingColor);
  assert.deepEqual(await paint(), flatPaint);

  await field.press('Tab');
  assert.ok(await toggle.evaluate(button => button === document.activeElement && button.matches(':focus-visible') &&
    getComputedStyle(button).outlineStyle === 'solid' && getComputedStyle(button).outlineWidth === '2px'));
  await toggle.press('Space');
  assert.equal(await toggle.getAttribute('aria-pressed'), 'true');
  assert.equal(await field.getAttribute('type'), 'text');
  assert.equal(await field.inputValue(), value);
  await toggle.click();
  assert.equal(await field.getAttribute('type'), 'password');
  await toggle.press('Enter');
  await field.clear();
  assert.equal(await field.getAttribute('type'), 'password');
  assert.equal(await toggle.getAttribute('aria-pressed'), 'false');
}

for (const [theme, colorScheme] of [['light', 'light'], ['system', 'dark'], ['dark', 'dark']]) {
  for (const style of ['solid', 'glass']) {
    test(`${theme}/${style} password controls in login, registration and recovery`, async () => {
      await scene(fixture, async (page, seen) => {
        assert.deepEqual(await page.evaluate(() => [document.documentElement.dataset.theme, document.documentElement.dataset.style]), [theme, style]);
        await checkToggle(page, 'password');
        assert.equal(seen.mutations.length, 0);

        const path = style === 'solid' ? '/register' : '/register?requested_role=Instructor';
        await page.goto(new URL(path, page.url()).href);
        await checkToggle(page, 'register-password');
        await checkToggle(page, 'register-password_confirmation');
        assert.equal(seen.mutations.length, 0);

        await page.goto(new URL('/forgot-password', page.url()).href);
        await page.getByLabel('Registered email', { exact: true }).fill('student@example.edu');
        await page.getByRole('button', { name: 'Send code', exact: true }).click();
        await page.getByLabel('Verification code', { exact: true }).fill('123456');
        await page.getByRole('button', { name: 'Verify code', exact: true }).click();
        await checkToggle(page, 'reset-password');
        await checkToggle(page, 'reset-confirm');
        assert.equal(seen.mutations.length, 2);
        await page.emulateMedia({ reducedMotion: 'reduce' });
        assert.equal(await page.locator('.password-toggle').first().evaluate(button => getComputedStyle(button).transitionDuration), '0s');
      }, '/', {
        colorScheme, viewport: { width: style === 'solid' ? 360 : 1440, height: 900 },
        preparePage: page => page.addInitScript(({ theme, style }) => {
          localStorage.setItem('ctug-theme', theme);
          localStorage.setItem('ctug-style', style);
        }, { theme, style }),
      });
    });
  }
}
