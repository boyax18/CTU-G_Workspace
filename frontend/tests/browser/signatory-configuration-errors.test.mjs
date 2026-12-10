// CL-01 dashboard, permission and layout checks with synthetic API responses.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { contrastReport, DASHBOARD_TEXT } from './contrastProbe.mjs';
import { scene } from './registrationHarness.mjs';

process.env.VITE_WORKSPACE_DEPARTMENTAL_APPOINTMENTS_ENABLED = '1';

const VIEW = '/dashboard?view=signatory-configuration';
const ROOT = '/api/v1/clearance/signatory-configuration/';
const positions = ['default_treasurer', 'computer_lab', 'organization_adviser', 'department_chairperson'];
const active = { semester_id: 4, term: 'first', label: 'First semester', status: 'Active', school_year_id: 3, school_year_label: '2026–2027' };
const archived = { semester_id: 3, term: 'second', label: 'Second semester', status: 'Archived', school_year_id: 2, school_year_label: '2025–2026' };
const closed = { semester_id: 2, term: 'first', label: 'First semester', status: 'Closed', school_year_id: 2, school_year_label: '2025–2026' };
const manager = { account_id: 9, full_name: 'Test Operator', ctug_id: 'TEST-OPERATOR' };
const instructor = { account_id: 7, full_name: 'Test Instructor', ctug_id: 'TEST-INSTRUCTOR' };
const when = '2026-12-01T01:00:00+00:00';

function server({ capability = true, grant = true, refuse = false, includeClosed = false, candidate = instructor } = {}) {
  let current = null;
  let recovered = false;
  const requests = [];
  const history = [];
  const configuration = (semester) => ({ semester, editable: semester === active,
    ...(semester === closed ? { recoverable_positions: recovered ? [] : ['computer_lab'] } : {}),
    positions: positions.map((position) => ({ position,
      appointment_id: position === 'computer_lab' && semester === active && current ? 27 : null,
      account: position === 'computer_lab' && semester === active ? current : null,
      eligible: position === 'computer_lab' && semester === active && current ? true : null })),
    previous: semester !== active ? null : { semester: archived, positions: positions.map((position) => ({ position,
      state: position === 'organization_adviser' ? 'available' : position === 'department_chairperson' ? 'ineligible' : 'unassigned',
      appointment_id: position === 'organization_adviser' ? 11 : position === 'department_chairperson' ? 13 : null,
      account: ['organization_adviser', 'department_chairperson'].includes(position) ? instructor : null,
    })) },
  });
  const handle = async ({ path, request, respond }) => {
    if (path === '/api/v1/auth/session/') return respond({ authenticated: true,
      account: { school_id: manager.ctug_id, roles: ['Admin', 'Technical Super Admin'] },
      permissions: grant ? ['clearance.signatories.manage'] : [], can_configure_signatories: capability,
      role_context: { enabled: true, active_role_id: 2, choices: [{ role_id: 2, role_name: 'Technical Super Admin' }] },
    });
    if (path.startsWith(ROOT)) requests.push(path);
    if (path === ROOT) return respond({ results: includeClosed ? [active, archived, closed] : [active, archived] });
    if (path === `${ROOT}4/`) return respond(configuration(active));
    if (path === `${ROOT}3/`) return respond(configuration(archived));
    if (path === `${ROOT}2/`) return respond(configuration(closed));
    if (path === `${ROOT}2/candidates/`) return respond({ results: [instructor] });
    if (path === `${ROOT}2/recover-pending/`) {
      recovered = true;
      return respond(configuration(closed));
    }
    if (path === `${ROOT}4/candidates/`) return respond({ results: [candidate] });
    if (path === `${ROOT}4/assign/`) {
      if (refuse) return respond({ error: { code: 'appointment_conflict', reason: 'account_ineligible', message: 'PRIVATE DETAILS' } }, 409);
      current = instructor;
      history.push({ appointment_id: 27, position: request.postDataJSON().position, account: instructor,
        appointed_by: manager, appointed_at: when, ended_by: null, ended_at: null, copied_from: null });
      return respond(configuration(active));
    }
    if (path === `${ROOT}4/copy/`) return respond(configuration(active));
    if (path.endsWith('/history/')) {
      const results = path === `${ROOT}3/history/` ? [] : history;
      return respond({ page: 1, page_size: 20, total: results.length, results });
    }
    return respond({ error: { code: 'not_found' } }, 404);
  };
  return { handle, requests };
}

test('the navigation and direct URL require the exact permission and server capability', async () => {
  for (const options of [{ capability: false }, { grant: false }]) {
    const fake = server(options);
    await scene(fake.handle, async (page) => {
      await page.getByRole('heading', { name: 'This section is unavailable' }).waitFor();
      assert.equal(await page.getByRole('link', { name: 'Signatory configuration' }).count(), 0);
      assert.equal(fake.requests.length, 0);
    }, VIEW);
  }
});

async function chooseInstructor(page) {
  await page.getByRole('button', { name: 'Assign Computer Lab In-charge' }).click();
  const dialog = page.getByRole('dialog');
  assert.equal(await dialog.getByRole('button', { name: 'Assign signatory' }).isDisabled(), true);
  await dialog.getByLabel('Name or CTU-G ID').fill('TEST-INSTRUCTOR');
  await dialog.getByLabel('Name or CTU-G ID').press('Enter');
  await dialog.getByRole('radio', { name: /Test Instructor/ }).check();
  return dialog;
}

test('keyboard search and confirmation save once with CSRF and display history', async () => {
  await scene(server().handle, async (page, seen) => {
    await page.getByRole('heading', { name: 'Current signatories', exact: true }).waitFor();
    const dialog = await chooseInstructor(page);
    await dialog.getByRole('button', { name: 'Assign signatory' }).press('Enter');
    await page.getByText('Computer Lab In-charge appointment saved.').waitFor();
    await page.getByRole('button', { name: 'Replace Computer Lab In-charge' }).waitFor();
    assert.match(await page.getByRole('table', { name: 'Appointment history' }).innerText(), /Test Instructor/);
    assert.deepEqual(seen.mutations.map((entry) => entry.body), [
      { position: 'computer_lab', account_id: 7, expected_appointment_id: null },
    ]);
    assert.ok(seen.mutations[0].csrf);
  }, VIEW);
});

test('eligibility refusals show fixed copy and Escape dismisses the dialog', async () => {
  await scene(server({ refuse: true }).handle, async (page, seen) => {
    const dialog = await chooseInstructor(page);
    await dialog.getByRole('button', { name: 'Assign signatory' }).click();
    await dialog.getByRole('alert').getByText('Choose an account currently eligible for this position.').waitFor();
    assert.equal(await page.getByText('PRIVATE DETAILS').count(), 0);
    assert.equal(seen.mutations.length, 1);
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'hidden' });
    await page.waitForFunction(() => document.activeElement?.getAttribute('aria-label') === 'Assign Computer Lab In-charge');
  }, VIEW);
});

test('candidate names render as text and search punctuation stays in one query value', async () => {
  const name = '<em data-regression="name">Test & Name</em>';
  const query = "D'Angelo%_ & + #";
  const fake = server({ candidate: { ...instructor, full_name: name } });
  await scene(fake.handle, async (page) => {
    await page.getByRole('button', { name: 'Assign Computer Lab In-charge' }).click();
    const dialog = page.getByRole('dialog');
    const search = dialog.getByLabel('Name or CTU-G ID');
    await search.fill(query);
    const requestReady = page.waitForRequest((request) => {
      const url = new URL(request.url());
      return url.pathname === `${ROOT}4/candidates/` && url.searchParams.get('q') === query;
    });
    await search.press('Enter');
    const url = new URL((await requestReady).url());
    assert.equal(url.searchParams.size, 2);
    assert.equal(url.searchParams.get('position'), 'computer_lab');
    assert.equal(url.searchParams.get('q'), query);
    assert.equal(url.hash, '');
    await dialog.getByRole('radio', { name: `${name} (${instructor.ctug_id})`, exact: true }).waitFor();
    assert.equal(await dialog.locator('[data-regression="name"]').count(), 0);
  }, VIEW);
});

test('copy confirms only eligible positions and archived configuration is read-only', async () => {
  await scene(server().handle, async (page, seen) => {
    await page.getByText('· No longer eligible', { exact: true }).waitFor();
    await page.getByRole('button', { name: 'Copy eligible appointments' }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Copy appointments' }).click();
    await page.getByText('Copied 1 appointment.').waitFor();
    assert.deepEqual(seen.mutations.map((entry) => entry.body), [{ source_semester_id: 3, expected_appointment_ids: [11] }]);
    await page.getByLabel('School year', { exact: true }).selectOption('2');
    await page.getByText('This semester is archived. Its appointments are read-only.').waitFor();
    assert.equal(await page.getByRole('button', { name: /^Assign |^Replace |Copy eligible appointments/ }).count(), 0);
  }, VIEW);
});

test('closed semesters offer only scoped pending recovery and submit it once', async () => {
  await scene(server({ includeClosed: true }).handle, async (page, seen) => {
    await page.getByLabel('School year', { exact: true }).selectOption('2');
    await page.getByLabel('Semester', { exact: true }).selectOption('2');
    await page.getByText('This semester is closed. Eligible pending requirements can be reassigned.').waitFor();
    assert.equal(await page.getByRole('button', { name: /^Assign |^Replace |Copy eligible appointments/ }).count(), 0);
    assert.equal(await page.getByRole('button', { name: /^Recover pending/ }).count(), 1);
    await page.getByRole('button', { name: 'Recover pending Computer Lab In-charge requirements' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('Name or CTU-G ID').fill('TEST-INSTRUCTOR');
    await dialog.getByLabel('Name or CTU-G ID').press('Enter');
    await dialog.getByRole('radio', { name: /Test Instructor/ }).check();
    await dialog.getByRole('button', { name: 'Reassign pending requirements' }).click();
    await dialog.waitFor({ state: 'hidden' });
    assert.deepEqual(seen.mutations.map(({ path, body }) => [path, body]), [
      [`${ROOT}2/recover-pending/`, { position: 'computer_lab', account_id: 7, expected_appointment_id: null }],
    ]);
    assert.ok(seen.mutations[0].csrf);
  }, VIEW);
});

test('six appearances and four viewport widths preserve contrast and layout', async () => {
  await scene(server().handle, async (page) => {
    for (const [theme, scheme] of [['light', 'light'], ['system', 'dark'], ['dark', 'dark']]) {
      await page.emulateMedia({ colorScheme: scheme });
      for (const style of ['solid', 'glass']) {
        await page.evaluate(([t, s]) => { localStorage.setItem('ctug-theme', t); localStorage.setItem('ctug-style', s); }, [theme, style]);
        await page.goto(new URL(page.url()).origin + VIEW);
        await page.getByRole('region', { name: 'Current signatories' }).getByText('Default Organization Treasurer').waitFor();
        for (const width of [360, 768, 1024, 1440]) {
          await page.setViewportSize({ width, height: 900 });
          assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${theme} ${style} ${width}px`);
          for (const { text, ratio } of await contrastReport(page, DASHBOARD_TEXT)) {
            assert.ok(ratio >= 4.5, `${theme} ${style} ${width}px ${text}: ${ratio.toFixed(2)}`);
          }
        }
      }
    }
  }, VIEW);
});
