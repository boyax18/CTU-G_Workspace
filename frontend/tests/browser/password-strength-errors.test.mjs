import assert from 'node:assert/strict';
import { test } from 'node:test';
import { contrastReport } from './contrastProbe.mjs';
import { fillRegistration, scene, summary } from './registrationHarness.mjs';

for (const [theme, colorScheme] of [['light', 'light'], ['system', 'dark'], ['dark', 'dark']]) {
  for (const style of ['solid', 'glass']) {
    test(`registration strength meter in ${theme}/${style}`, async () => {
      await scene(({ respond }) => respond(summary, 202), async (page, seen) => {
        const role = style === 'solid' ? 'Student' : 'Instructor';
        await fillRegistration(page, role);
        const password = page.getByLabel('Password *', { exact: true });
        const confirm = page.getByLabel('Confirm Password *', { exact: true });
        const submit = page.getByRole('button', { name: 'Proceed Email Verification' });
        const meter = page.locator('#register-password-strength');
        assert.equal(await meter.getAttribute('role'), 'status');
        assert.equal(await password.getAttribute('aria-describedby'), 'register-password-strength');
        assert.equal(await page.locator('.password-strength-track span').count(), 3);

        await password.fill('1234567!');
        await confirm.fill('1234567!');
        await meter.getByText('Weak.').waitFor();
        assert.equal(await submit.isDisabled(), true);
        await password.fill('qwerty199012');
        await meter.getByText(/Try a longer passphrase/).waitFor();
        await password.fill('58372046');
        await meter.getByText('Medium.').waitFor();
        assert.equal(await submit.isDisabled(), true);
        await confirm.fill('58372046');
        assert.equal(await submit.isEnabled(), true);

        const toggle = page.getByRole('button', { name: 'Show password', exact: true });
        await toggle.press('Space');
        assert.equal(await password.getAttribute('type'), 'text');
        await page.getByRole('button', { name: 'Hide password', exact: true }).press('Space');
        assert.equal(await password.getAttribute('type'), 'password');
        for (const width of [360, 768, 1024, 1440]) {
          await page.setViewportSize({ width, height: 900 });
          const box = await meter.boundingBox();
          assert.ok(box.x >= 0 && box.x + box.width <= width);
        }
        const contrast = await contrastReport(page, '#register-password-strength');
        assert.ok(contrast.length && contrast.every(({ ratio }) => ratio >= 4.5), JSON.stringify(contrast));

        await password.fill('marble owl watches the tide');
        await meter.getByText('Strong.').waitFor();
        await confirm.fill('marble owl watches the tide');
        assert.equal(seen.mutations.length, 0);
        await submit.press('Enter');
        await page.waitForURL('**/register/verify**');
        assert.equal(seen.mutations.length, 1);
      }, '/register', {
        colorScheme, reducedMotion: 'reduce',
        preparePage: page => page.addInitScript(({ theme, style }) => {
          localStorage.setItem('ctug-theme', theme);
          localStorage.setItem('ctug-style', style);
        }, { theme, style }),
      });
    });
  }
}
