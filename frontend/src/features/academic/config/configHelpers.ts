/** Non-component helpers shared by the Academic Configuration interfaces. */
import { ConfigApiError } from '../academicConfigurationApi.ts';
import type { Instructor, Offering } from '../academicConfigurationApi.ts';
import { MIS_CODE_RULE, normalizeMis } from '../misCode.ts';

export function fieldErrors(error: unknown): Record<string, string> {
  return error instanceof ConfigApiError ? error.detail.fields : {};
}

export const YEAR_LEVEL_OPTIONS = [1, 2, 3, 4, 5, 6].map((n) => ({ value: String(n), label: `Year ${n}` }));
export const TERM_OPTIONS = [{ value: 'first', label: 'First semester' }, { value: 'second', label: 'Second semester' }];
export const SECTION_LETTER_OPTIONS = ['A', 'B', 'C', 'D'].map((l) => ({ value: l, label: l }));

/** Subject units (AC-R01): the backend domain is 0 to 30 with one decimal place (DECIMAL(3,1) and CHECK
 * academic_subjects_units_range). The inputs use the same bounds; the server still decides. */
export const UNIT_MIN = 0;
export const UNIT_MAX = 30;
export const UNIT_STEP = '0.1';
/** Suffix of the form value that marks text the browser could not read as a number (validity.badInput). */
export const UNREADABLE = '__unreadable';

export type UnitCheck = { ok: true; value: string | null } | { ok: false; message: string };
export const UNIT_MESSAGES = {
  invalid: 'Enter a number, for example 3 or 1.5, or leave it empty.',
  range: 'Enter a value from 0 to 30.',
  precision: 'Use at most one decimal place, for example 1.5.',
} as const;

/** "" -> null (never zero); otherwise the exact text, refused (never rounded) when it is not a plain
 * number from 0 to 30 with one significant decimal place. "3.10" is the same value as 3.1. */
export function checkUnits(raw: string | undefined, unreadable = false): UnitCheck {
  if (unreadable) return { ok: false, message: UNIT_MESSAGES.invalid };
  const text = (raw ?? '').trim();
  if (!text) return { ok: true, value: null };
  if (text.startsWith('-')) return { ok: false, message: UNIT_MESSAGES.range };
  const match = /^(\d{1,3})(?:\.(\d{1,6}))?$/.exec(text);
  if (!match) return { ok: false, message: UNIT_MESSAGES.invalid };
  if (Number(text) > UNIT_MAX) return { ok: false, message: UNIT_MESSAGES.range };
  if ((match[2] ?? '').replace(/0+$/, '').length > 1) return { ok: false, message: UNIT_MESSAGES.precision };
  return { ok: true, value: text };
}

/** Lecture and laboratory units are mutually exclusive: a populated field (zero included, or text the
 * browser could not read) disables the other; clearing it re-enables both. */
export function exclusiveUnits(values: Record<string, string>) {
  const filled = (name: string) => Boolean((values[name] ?? '').trim()) || values[name + UNREADABLE] === '1';
  return { lectureDisabled: filled('lab_units'), labDisabled: filled('lecture_units') };
}

/** Client checks for the subject form (creation and editing alike); returns field -> message. */
export function subjectUnitErrors(values: Record<string, string>): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const name of ['lecture_units', 'lab_units']) {
    const result = checkUnits(values[name], values[name + UNREADABLE] === '1');
    if (!result.ok) errors[name] = result.message;
  }
  if (!errors.lecture_units && !errors.lab_units && (values.lecture_units ?? '').trim() && (values.lab_units ?? '').trim()) {
    errors.lecture_units = 'Choose lecture units or laboratory units, not both.';
    errors.lab_units = 'Choose lecture units or laboratory units, not both.';
  }
  return errors;
}

/** The subject MIS code is optional and uses the Workspace MIS identifier format. */
export function subjectFieldErrors(values: Record<string, string>): Record<string, string> {
  const errors = subjectUnitErrors(values);
  const misCode = normalizeMis(values.mis_code ?? '');
  if (misCode && !MIS_CODE_RULE.test(misCode)) {
    errors.mis_code = 'Use 1 to 20 ASCII letters, digits or internal hyphens.';
  }
  return errors;
}

/** "" -> null; "3" -> "3"; trimmed. Units stay strings so the server parses them exactly. */
export const blankToNull = (value: string | undefined) => (value && value.trim() ? value.trim() : null);
export const toInt = (value: string | undefined) => (value && /^\d+$/.test(value.trim()) ? Number(value.trim()) : NaN);

export const describedBy = (id: string, error?: string, hint?: string) => (error ? `${id}-error` : hint ? `${id}-hint` : undefined);
export const instructorName = (i: Instructor) => `${i.full_name ?? 'Name not recorded'} (CTU-G ID ${i.ctug_id})`;
/** One assigned subject of one class section (the internal class record), for labels and screen readers. */
export const offeringLabel = (o: Offering) => `${o.mis_code ?? 'No MIS code'} · ${o.subject.code} · ${o.subject.title} · ${o.section.name}`;

/** AC-R02: a curriculum plan needs at least one subject in EACH semester (the server enforces it too). */
export function planGaps(plan: { first: unknown[]; second: unknown[] }): string {
  const missing = [plan.first.length === 0 ? 'First semester' : '', plan.second.length === 0 ? 'Second semester' : ''].filter(Boolean);
  return missing.length ? `Add at least one ${missing.join(' and one ')} subject to continue.` : '';
}
