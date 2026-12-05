import type { RegistrationData } from './registration.ts';
import { assessPassword, validatePasswordPair } from './passwordPolicy.ts';

export function validateRegistration(data: RegistrationData, assessment = assessPassword(data.password, data)) {
  const errors: Partial<Record<keyof RegistrationData, string>> = {};
  for (const field of ['school_id', 'email', 'first_name', 'last_name'] as const) {
    if (!data[field].trim()) errors[field] = 'This field is required.';
  }
  if (data.school_id.trim() && !/^[0-9]{1,7}$/.test(data.school_id.trim())) errors.school_id = 'CTU-G ID must contain 1 to 7 digits only.';
  if (data.email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email.trim())) errors.email = 'Enter a valid email address.';
  return { ...errors, ...validatePasswordPair(data.password, data.password_confirmation, assessment) };
}
