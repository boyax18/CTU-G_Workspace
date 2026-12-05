import zxcvbn from 'zxcvbn';
import scoring from 'zxcvbn/lib/scoring.js';

// The Python port uses a fixed reference year when scoring dates.
scoring.REFERENCE_YEAR = 2017;

const MIN_LENGTH = 8;
const MAX_LENGTH = 128;
export const PASSWORD_LENGTH_HINT = 'Use 8 to 128 characters.';
export const PASSWORD_MISMATCH = 'Passwords do not match.';

const feedback = {
  length: PASSWORD_LENGTH_HINT,
  personal: 'Avoid using your CTU-G ID, email or name.',
  predictable: 'Try a longer passphrase or a generated password.',
  invalid: 'This password contains an invalid character.',
};

export type PasswordAssessment =
  | { level: 'Weak'; issue: keyof typeof feedback; message: string }
  | { level: 'Medium' | 'Strong'; issue: null; message: string };

type Identity = { school_id?: string; email?: string; first_name?: string; last_name?: string };

const compact = (value: string) => value.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
const weak = (issue: keyof typeof feedback): PasswordAssessment => ({ level: 'Weak', issue, message: feedback[issue] });

// Keep the acceptance rules and normalization aligned with accounts/password_policy.py.
export function assessPassword(password: string, { school_id = '', email = '', first_name = '', last_name = '' }: Identity = {}): PasswordAssessment {
  if (password.length > 2 * MAX_LENGTH) return weak('length');
  const length = [...password].length;
  if (length < MIN_LENGTH || length > MAX_LENGTH) return weak('length');
  if (/[\uD800-\uDFFF]/u.test(password) || password.includes('\0')) return weak('invalid');

  const normalized = password.normalize('NFKC');
  const candidate = ([...normalized].length <= MAX_LENGTH ? normalized : password).replace(/^ +| +$/g, '');
  if (!candidate) return weak('predictable');
  const simplified = compact(candidate);
  const localPart = email.split('@', 1)[0].split('+', 1)[0];
  const identifiers = [school_id, school_id && `ctug ${school_id}`, email, localPart, first_name, last_name, first_name + last_name];
  for (const identifier of identifiers.map(compact).filter(Boolean)) {
    if (simplified === identifier || ([...identifier].length >= 4 &&
      new RegExp(`^[0-9]{0,4}${identifier}[0-9]{0,4}$`, 'u').test(simplified))) return weak('personal');
  }

  const { score } = zxcvbn(candidate);
  if (score < 2) return weak('predictable');
  return { level: score === 4 ? 'Strong' : 'Medium', issue: null, message: 'You can use this password.' };
}

export function validatePasswordPair(password: string, confirmation: string, assessment: PasswordAssessment) {
  const errors: { password?: string; password_confirmation?: string } = {};
  if (!password) errors.password = 'This field is required.';
  else if (assessment.issue) errors.password = assessment.message;
  if (!confirmation) errors.password_confirmation = 'This field is required.';
  else if (password !== confirmation) errors.password_confirmation = PASSWORD_MISMATCH;
  return errors;
}
