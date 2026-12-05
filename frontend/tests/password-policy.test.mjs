import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { assessPassword, validatePasswordPair } from '../src/features/auth/passwordPolicy.ts';

test('browser strength classifications follow the shared Django fixtures', () => {
  const fixtures = JSON.parse(readFileSync(new URL('./fixtures/password-policy.json', import.meta.url), 'utf8'));
  for (const [index, { password, identity, level, issue }] of fixtures.entries()) {
    const result = assessPassword(password, identity);
    assert.deepEqual([result.level, result.issue], [level, issue], `fixture ${index}`);
  }
});

test('length uses Unicode characters and confirmation preserves spaces', () => {
  const password = 'marble owl watches the tide' + '🌵'.repeat(101);
  assert.equal(assessPassword(password).issue, null);
  assert.equal(assessPassword(password + '🌵').issue, 'length');
  const withSpace = 'violetwalnut meadows ';
  assert.deepEqual(validatePasswordPair(withSpace, withSpace, assessPassword(withSpace)), {});
  assert.deepEqual(validatePasswordPair(withSpace, withSpace.trim(), assessPassword(withSpace)), {
    password_confirmation: 'Passwords do not match.',
  });
});
