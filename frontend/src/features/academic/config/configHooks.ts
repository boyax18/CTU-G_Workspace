/** Hooks shared by the Academic Configuration interfaces (kept out of component modules). */
import { useEffect, useState } from 'react';
import { listCourses, listSections, listSemesters } from '../academicConfigurationApi.ts';
import type { Course, Features, Section, SemesterRef } from '../academicConfigurationApi.ts';

export type Values = Record<string, string>;

export function useDebounced<T>(value: T, delay = 300): T {
  const [current, setCurrent] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setCurrent(value), delay);
    return () => window.clearTimeout(timer);
  }, [value, delay]);
  return current;
}

/** Values + server field errors for one form; errors clear when their field changes. */
export function useFormState(initial: Values) {
  const [values, setValues] = useState<Values>(initial);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const set = (name: string, value: string) => { setValues((v) => ({ ...v, [name]: value })); setErrors((e) => ({ ...e, [name]: '' })); };
  const setMany = (changes: Values) => {
    setValues((v) => ({ ...v, ...changes }));
    setErrors((e) => ({ ...e, ...Object.fromEntries(Object.keys(changes).map((k) => [k, ''])) }));
  };
  return { values, setValues, errors, setErrors, set, setMany };
}

export function useActiveCourses() {
  const [courses, setCourses] = useState<Course[]>([]);
  useEffect(() => {
    let cancelled = false;
    listCourses({ status: 'Active' }).then((page) => { if (!cancelled) setCourses(page.results); }).catch(() => undefined);
    return () => { cancelled = true; };
  }, []);
  return courses;
}

/** Every Active section (bounded to five pages of 50). */
export function useAllSections() {
  const [sections, setSections] = useState<Section[]>([]);
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const all: Section[] = [];
      for (let page = 1; page <= 5; page += 1) {
        const result = await listSections({ status: 'Active', page });
        all.push(...result.results);
        if (!result.has_next) break;
      }
      if (!cancelled) setSections(all);
    })().catch(() => undefined);
    return () => { cancelled = true; };
  }, []);
  return sections;
}

/** Dependent School year -> Semester selection (the Active semester is preselected when there is one). */
export function usePeriodSelection(load: () => Promise<{ results: SemesterRef[]; features?: Features }> = listSemesters) {
  const [semesters, setSemesters] = useState<SemesterRef[] | null>(null);
  const [features, setFeatures] = useState<Features | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  const [yearId, setYearId] = useState('');
  const [semesterId, setSemesterId] = useState('');
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let cancelled = false;
    load().then((r) => {
      if (cancelled) return;
      setSemesters(r.results); setFeatures(r.features ?? null); setFailure(null);
      const preferred = r.results.find((s) => s.status === 'Active') ?? r.results.find((s) => s.status === 'Draft') ?? r.results[0];
      if (preferred) { setYearId(String(preferred.school_year_id)); setSemesterId(String(preferred.semester_id)); }
    }).catch((e: unknown) => { if (!cancelled) setFailure(e); });
    return () => { cancelled = true; };
  }, [load, version]);
  const years = [...new Map((semesters ?? []).map((s) => [s.school_year_id, s.school_year_label])).entries()];
  const semester = semesters?.find((s) => String(s.semester_id) === semesterId) ?? null;
  return { semesters, features, failure, retry: () => setVersion((v) => v + 1), years, yearId, semesterId, semester,
    chooseYear: (id: string) => { setYearId(id); setSemesterId(String(semesters?.find((s) => String(s.school_year_id) === id)?.semester_id ?? '')); },
    chooseSemester: setSemesterId };
}
export type PeriodSelection = ReturnType<typeof usePeriodSelection>;
