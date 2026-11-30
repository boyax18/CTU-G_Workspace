/** Non-component helpers shared by the Academic Configuration interfaces. */
import { ConfigApiError } from '../academicConfigurationApi.ts';
import type { Instructor, Offering } from '../academicConfigurationApi.ts';

export function fieldErrors(error: unknown): Record<string, string> {
  return error instanceof ConfigApiError ? error.detail.fields : {};
}

export const YEAR_LEVEL_OPTIONS = [1, 2, 3, 4, 5, 6].map((n) => ({ value: String(n), label: `Year ${n}` }));
export const TERM_OPTIONS = [{ value: 'first', label: 'First semester' }, { value: 'second', label: 'Second semester' }];
export const SECTION_LETTER_OPTIONS = ['A', 'B', 'C', 'D'].map((l) => ({ value: l, label: l }));

/** Units offered in the dropdowns: 0.5 to 10 in steps of 0.5, plus any stored legitimate value. */
export function unitOptions(current?: string | null): { value: string; label: string }[] {
  const values = Array.from({ length: 20 }, (_, i) => ((i + 1) / 2).toFixed(1));
  if (current && !values.includes(current)) values.push(current);
  return values.sort((a, b) => Number(a) - Number(b)).map((v) => ({ value: v, label: v.endsWith('.0') ? v.slice(0, -2) : v }));
}

/** Lecture and laboratory units are mutually exclusive: choosing one disables the other. */
export function exclusiveUnits(values: Record<string, string>) {
  return { lectureDisabled: Boolean(values.lab_units), labDisabled: Boolean(values.lecture_units) };
}

/** "" -> null; "3" -> "3"; trimmed. Units stay strings so the server parses them exactly. */
export const blankToNull = (value: string | undefined) => (value && value.trim() ? value.trim() : null);
export const toInt = (value: string | undefined) => (value && /^\d+$/.test(value.trim()) ? Number(value.trim()) : NaN);

/** Client-side MIS check mirrors the server rule (the server still decides). */
export const MIS_CODE_RULE = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,18}[A-Za-z0-9])?$/;
export const normalizeMis = (value: string) => value.trim().toUpperCase();

export const describedBy = (id: string, error?: string, hint?: string) => (error ? `${id}-error` : hint ? `${id}-hint` : undefined);
export const instructorName = (i: Instructor) => `${i.full_name ?? 'Name not recorded'} (CTU-G ID ${i.ctug_id})`;
export const offeringLabel = (o: Offering) => `${o.mis_code ?? 'No MIS code'} · ${o.subject.code} · ${o.section.name}`;
