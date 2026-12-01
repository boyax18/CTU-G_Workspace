/** Courses (academic.courses.manage), Subjects (clearance.subjects.manage) and Class sections
 * (academic.sections.manage). Loaders are module-level so effects do not re-run on every render. */
import { useEffect, useRef, useState } from 'react';
import {
  configErrorText, createCourse, createSection, createSubject, deleteCourse, deleteSection, deleteSubject, formatUnits,
  listCourses, listSections, listSubjects, searchSectionAdvisers, setCourseStatus, setSectionStatus, setSubjectStatus,
  updateCourse, updateSection, updateSubject,
} from '../academicConfigurationApi.ts';
import type { Course, Instructor, Section, Subject } from '../academicConfigurationApi.ts';
import { compactButton, fieldClass } from '../academicStyles.ts';
import { normalizeMis } from '../misCode.ts';
import { Field, RecordManager, SearchableSelect, StatusBadge } from './configUi.tsx';
import { useActiveCourses, useDebounced } from './configHooks.ts';
import type { FormRenderProps, Values } from './configUi.tsx';
import {
  SECTION_LETTER_OPTIONS, UNIT_MAX, UNIT_MIN, UNIT_STEP, UNREADABLE, YEAR_LEVEL_OPTIONS, blankToNull, describedBy, exclusiveUnits,
  instructorName, subjectFieldErrors, toInt,
} from './configHelpers.ts';

const CODE_HINT = 'Letters, digits, spaces, dots, hyphens or slashes; saved in capitals.';
const STATUS_FILTER = { name: 'status', label: 'Status', options: ['Active', 'Inactive', 'Retired'].map((s) => ({ value: s, label: s })) };
const inUseNote = (inUse: boolean, what: string) => (inUse ? `This record is already used, so its ${what} cannot change. History keeps the original.` : null);

function TextInput({ p, name, label, maxLength, hint, locked = false }: { p: FormRenderProps; name: string; label: string;
  maxLength: number; hint?: string; locked?: boolean }) {
  const id = `${p.idPrefix}-${name}`;
  return (
    <Field id={id} label={label} error={p.errors[name]} hint={hint}>
      <input id={id} value={p.values[name] ?? ''} maxLength={maxLength} autoComplete="off" disabled={p.disabled || locked}
        aria-invalid={p.errors[name] ? true : undefined} aria-describedby={describedBy(id, p.errors[name], hint)}
        onChange={(e) => p.set(name, e.target.value)} className={fieldClass} />
    </Field>
  );
}

function SelectInput({ p, name, label, options, empty = 'Choose…', hint, locked = false }: { p: FormRenderProps; name: string;
  label: string; options: { value: string; label: string }[]; empty?: string; hint?: string; locked?: boolean }) {
  const id = `${p.idPrefix}-${name}`;
  return (
    <Field id={id} label={label} error={p.errors[name]} hint={hint}>
      <select id={id} value={p.values[name] ?? ''} disabled={p.disabled || locked} aria-invalid={p.errors[name] ? true : undefined}
        aria-describedby={describedBy(id, p.errors[name], hint)} onChange={(e) => p.set(name, e.target.value)} className={fieldClass}>
        <option value="">{empty}</option>
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </Field>
  );
}

// ---- Courses ----------------------------------------------------------------------------------

const loadCourses = (q: { q?: string; page: number; filters: Values }) =>
  listCourses({ q: q.q, page: q.page, status: q.filters.status || undefined });

export function CoursesTab({ canWrite }: { canWrite: boolean }) {
  return (
    <RecordManager<Course> noun="course" title="Courses" canWrite={canWrite} searchLabel="Search code or name"
      description="Workspace course definitions. A course already used by class sections or curricula can be retired, not deleted."
      filters={[STATUS_FILTER]} load={loadCourses} keyOf={(c) => c.course_id} labelOf={(c) => c.code} statusOf={(c) => c.status}
      columns={[{ header: 'Course code', key: true, cell: (c) => c.code }, { header: 'Course name', cell: (c) => c.name },
        { header: 'Status', cell: (c) => <StatusBadge status={c.status} /> }]}
      details={(c) => [{ label: 'Course code', value: c.code }, { label: 'Course name', value: c.name },
        { label: 'Status', value: c.status },
        { label: 'Used by', value: `${c.references.sections} class sections · ${c.references.curricula} curricula · ${c.references.offerings} assigned class subjects` }]}
      createInitial={{ code: '', name: '' }}
      renderForm={(p, item) => (
        <div className="grid gap-3 sm:grid-cols-2">
          <TextInput p={p} name="code" label="Course code" maxLength={20} hint={CODE_HINT} locked={Boolean(item?.in_use)} />
          <TextInput p={p} name="name" label="Course name" maxLength={150} />
        </div>)}
      create={(v) => createCourse({ code: v.code ?? '', name: v.name ?? '' })}
      editInitial={(c) => ({ code: c.code, name: c.name })} editNote={(c) => inUseNote(c.in_use, 'code')}
      update={(c, v) => updateCourse(c.course_id, { code: v.code ?? '', name: v.name ?? '', expected_version: c.version })}
      canDelete={(c) => c.can_delete} remove={(c) => deleteCourse(c.course_id, c.version)}
      setStatus={(c, status) => setCourseStatus(c.course_id, status, c.version)} />
  );
}

// ---- Subjects ---------------------------------------------------------------------------------

const loadSubjects = (q: { q?: string; page: number; filters: Values }) =>
  listSubjects({ q: q.q, page: q.page, status: q.filters.status || undefined });

/** AC-R01: an editable numeric input (never a list of predefined values). An empty field stays empty
 * (saved as NULL, never zero); text the browser cannot read as a number is flagged, not discarded. */
function UnitInput({ p, name, label, locked, hint }: { p: FormRenderProps; name: string; label: string; locked: boolean; hint: string }) {
  const id = `${p.idPrefix}-${name}`;
  const ref = useRef<HTMLInputElement>(null);
  const value = p.values[name] ?? '';
  const unreadable = p.values[name + UNREADABLE] === '1';
  useEffect(() => {
    // Clear (or a reset) empties the value; unreadable text that React cannot see is cleared with it.
    if (!unreadable && !value && ref.current?.validity.badInput) ref.current.value = '';
  }, [unreadable, value]);
  return (
    <Field id={id} label={label} error={p.errors[name]} hint={hint}>
      <input ref={ref} id={id} type="number" inputMode="decimal" min={UNIT_MIN} max={UNIT_MAX} step={UNIT_STEP} value={value}
        disabled={p.disabled || locked} autoComplete="off" aria-invalid={p.errors[name] ? true : undefined}
        aria-describedby={describedBy(id, p.errors[name], hint)}
        onWheel={(e) => e.currentTarget.blur()}
        onChange={(e) => p.setMany({ [name]: e.target.value, [name + UNREADABLE]: e.target.validity.badInput ? '1' : '' })}
        className={`${fieldClass} tabular-nums`} />
    </Field>
  );
}

export function UnitFields({ p, locked = false }: { p: FormRenderProps; locked?: boolean }) {
  const { lectureDisabled, labDisabled } = exclusiveUnits(p.values);
  const optional = 'Optional. 0 to 30, at most one decimal place.';
  return (<>
    <UnitInput p={p} name="lecture_units" label="Lecture units" locked={locked || lectureDisabled}
      hint={lectureDisabled ? 'Clear laboratory units to enter lecture units.' : optional} />
    <UnitInput p={p} name="lab_units" label="Laboratory units" locked={locked || labDisabled}
      hint={labDisabled ? 'Clear lecture units to enter laboratory units.' : optional} />
  </>);
}

export function SubjectsTab({ canWrite }: { canWrite: boolean }) {
  const body = (v: Values) => ({ code: v.code ?? '', title: v.title ?? '', lecture_units: blankToNull(v.lecture_units),
    lab_units: blankToNull(v.lab_units), mis_code: normalizeMis(v.mis_code ?? '') || null });
  return (
    <RecordManager<Subject> noun="subject" title="Subjects" canWrite={canWrite} searchLabel="Search MIS code, subject code or description"
      description="Reusable subjects. A subject has lecture units or laboratory units, never both: lecture and laboratory components are separate subjects (CC 102 and CC 102L)."
      filters={[STATUS_FILTER]} load={loadSubjects} keyOf={(s) => s.subject_id} labelOf={(s) => s.code} statusOf={(s) => s.status}
      columns={[{ header: 'MIS code', cell: (s) => s.mis_code ?? '—' },
        { header: 'Subject code', key: true, cell: (s) => s.code }, { header: 'Title / Description', cell: (s) => s.title },
        { header: 'Lecture units', cell: (s) => <span className="tabular-nums">{formatUnits(s.lecture_units)}</span> },
        { header: 'Laboratory units', cell: (s) => <span className="tabular-nums">{formatUnits(s.lab_units)}</span> },
        { header: 'Status', cell: (s) => <StatusBadge status={s.status} /> }]}
      details={(s) => [{ label: 'MIS code', value: s.mis_code ?? '—' }, { label: 'Subject code', value: s.code },
        { label: 'Title / Description', value: s.title },
        { label: 'Lecture units', value: formatUnits(s.lecture_units) }, { label: 'Laboratory units', value: formatUnits(s.lab_units) },
        { label: 'Status', value: s.status },
        { label: 'Used by', value: `${s.references.curriculum_entries} curriculum entries · ${s.references.offerings} assigned class subjects` }]}
      createInitial={{ mis_code: '', code: '', title: '', lecture_units: '', lab_units: '' }}
      validate={subjectFieldErrors}
      renderForm={(p, item) => {
        const id = `${p.idPrefix}-mis_code`;
        const hint = 'Optional. Use 1 to 20 letters, digits or internal hyphens.';
        return (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field id={id} label="MIS code" error={p.errors.mis_code} hint={hint}>
              <input id={id} type="text" value={p.values.mis_code ?? ''} autoComplete="off" autoCapitalize="none" spellCheck={false}
                disabled={p.disabled} aria-invalid={p.errors.mis_code ? true : undefined}
                aria-describedby={describedBy(id, p.errors.mis_code, hint)} onChange={(e) => p.set('mis_code', e.target.value)}
                className={fieldClass} />
            </Field>
            <TextInput p={p} name="code" label="Subject code" maxLength={20} hint={CODE_HINT} locked={Boolean(item?.in_use)} />
            <div className="sm:col-span-2">
              <TextInput p={p} name="title" label="Title / Description" maxLength={200} locked={Boolean(item?.in_use)} />
            </div>
            <UnitFields p={p} locked={Boolean(item?.in_use)} />
          </div>);
      }}
      create={(v) => createSubject(body(v))}
      editInitial={(s) => ({ mis_code: s.mis_code ?? '', code: s.code, title: s.title, lecture_units: s.lecture_units ?? '',
        lab_units: s.lab_units ?? '' })}
      editNote={(s) => inUseNote(s.in_use, 'code, title and units')}
      update={(s, v) => {
        const fields = body(v);
        return updateSubject(s.subject_id, { ...(s.in_use ? { mis_code: fields.mis_code } : fields), expected_version: s.version });
      }}
      canDelete={(s) => s.can_delete} remove={(s) => deleteSubject(s.subject_id, s.version)}
      setStatus={(s, status) => setSubjectStatus(s.subject_id, status, s.version)} />
  );
}

// ---- Class sections ---------------------------------------------------------------------------

const loadSections = (q: { q?: string; page: number; filters: Values }) =>
  listSections({ q: q.q, page: q.page, course_id: q.filters.course_id ? Number(q.filters.course_id) : undefined,
    year_level: q.filters.year_level ? Number(q.filters.year_level) : undefined });

type AdviserLookup = { query: string; attempt: number } & ({ options: Instructor[] } | { error: unknown });

function AdviserInput({ p, adviser }: { p: FormRenderProps; adviser: Instructor | null }) {
  const id = `${p.idPrefix}-adviser_account_id`;
  const value = p.values.adviser_account_id ?? '';
  const error = p.errors.adviser_account_id;
  const [selected, setSelected] = useState(adviser);
  const query = p.values.adviser_search ?? '';
  const [attempt, setAttempt] = useState(0);
  const q = useDebounced(query.trim());
  const [lookup, setLookup] = useState<AdviserLookup | null>(null);
  const current = lookup?.query === query.trim() && lookup.attempt === attempt ? lookup : null;
  const matches = current && 'options' in current ? current.options : [];
  const retained = selected && String(selected.account_id) === value && !matches.some((i) => i.account_id === selected.account_id);
  const options = retained ? [selected, ...matches] : matches;

  useEffect(() => {
    let cancelled = false;
    searchSectionAdvisers(q).then((options) => {
      if (!cancelled) setLookup({ query: q, attempt, options });
    }).catch((error: unknown) => {
      if (!cancelled) setLookup({ query: q, attempt, error });
    });
    return () => { cancelled = true; };
  }, [q, attempt]);

  return (
    <div className="grid min-w-0 gap-2 sm:col-span-2">
      <label className="dashboard-muted flex flex-col gap-1 text-xs font-medium">Search instructors by name or CTU-G ID
        <input type="search" aria-controls={id} value={query} maxLength={50} disabled={p.disabled} className={fieldClass}
          onChange={(e) => p.set('adviser_search', e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') e.preventDefault(); }} />
      </label>
      <Field id={id} label="Adviser" error={error}>
        <select id={id} value={value} disabled={p.disabled} aria-busy={current === null}
          aria-invalid={error ? true : undefined} aria-describedby={describedBy(id, error)} className={fieldClass}
          onChange={(e) => {
            const next = e.target.value;
            p.set('adviser_account_id', next);
            setSelected(options.find((i) => String(i.account_id) === next) ?? null);
          }}>
          <option value="">Not assigned</option>
          {options.map((i) => <option key={i.account_id} value={i.account_id}>{instructorName(i)}</option>)}
        </select>
      </Field>
      {current === null ? <p role="status" className="dashboard-muted text-xs">Searching instructors…</p>
        : 'error' in current ? <div className="flex flex-wrap items-center gap-2">
          <p role="alert" className="dashboard-error text-xs">{configErrorText(current.error)}</p>
          <button type="button" className={compactButton} disabled={p.disabled} onClick={() => setAttempt((n) => n + 1)}>Try again</button>
        </div>
        : matches.length === 0 && <p role="status" className="dashboard-muted text-xs">No eligible instructors found.</p>}
    </div>
  );
}

const adviserName = (section: Section) => section.adviser ? instructorName(section.adviser) : 'Not assigned';

export function SectionsTab({ canWrite }: { canWrite: boolean }) {
  const courses = useActiveCourses();
  const courseOptions = courses.map((c) => ({ value: String(c.course_id), label: `${c.code} · ${c.name}` }));
  const preview = (v: Values, item: Section | null) => {
    const code = item?.course.code ?? courses.find((c) => String(c.course_id) === v.course_id)?.code;
    return code && v.year_level && v.section_letter ? `${code} - ${v.year_level}${v.section_letter}` : '—';
  };
  return (
    <RecordManager<Section> noun="class section" title="Class sections" canWrite={canWrite} searchLabel="Search class sections (BSIT - 1A)"
      description="Reusable across school years. The name is generated from the course, year level and section letter."
      filters={[{ name: 'course_id', label: 'Course', options: courses.map((c) => ({ value: String(c.course_id), label: c.code })) },
        { name: 'year_level', label: 'Year level', options: YEAR_LEVEL_OPTIONS }]}
      load={loadSections} keyOf={(s) => s.section_id} labelOf={(s) => s.name} statusOf={(s) => s.status}
      columns={[{ header: 'Class section', key: true, cell: (s) => s.name }, { header: 'Course', cell: (s) => s.course.code },
        { header: 'Year level', cell: (s) => `Year ${s.year_level}` }, { header: 'Adviser', cell: adviserName },
        { header: 'Status', cell: (s) => <StatusBadge status={s.status} /> }]}
      details={(s) => [{ label: 'Class section', value: s.name }, { label: 'Course', value: `${s.course.code} · ${s.course.name}` },
        { label: 'Year level', value: `Year ${s.year_level}` }, { label: 'Section letter', value: s.section_letter },
        { label: 'Adviser', value: adviserName(s) },
        { label: 'Status', value: s.status }, ...(s.legacy_name ? [{ label: 'Original name', value: s.legacy_name }] : []),
        { label: 'Used by', value: `${s.references.offerings} assigned class subjects · ${s.references.participations} student records` }]}
      createInitial={{ course_id: '', year_level: '', section_letter: '', adviser_account_id: '' }}
      createMessage={(s) => `Class section ${s.name} was added.`} emptyMessage="No class sections found."
      renderForm={(p, item) => (
        <div className="grid gap-3 sm:grid-cols-3">
          {item ? <Field id={`${p.idPrefix}-course`} label="Course"><p id={`${p.idPrefix}-course`} className="dashboard-heading min-h-11 py-2 text-sm">{item.course.code}</p></Field>
            : <SearchableSelect id={`${p.idPrefix}-course_id`} label="Course" value={p.values.course_id ?? ''} options={courseOptions}
              disabled={p.disabled} error={p.errors.course_id} onChange={(v) => p.set('course_id', v)} />}
          <SelectInput p={p} name="year_level" label="Year level" options={YEAR_LEVEL_OPTIONS} locked={Boolean(item?.in_use)} />
          <SelectInput p={p} name="section_letter" label="Section" options={SECTION_LETTER_OPTIONS} locked={Boolean(item?.in_use)} />
          <AdviserInput p={p} adviser={item?.adviser ?? null} />
          <p className="dashboard-muted text-xs sm:col-span-3" aria-live="polite">Class section name{' '}
            <strong className="dashboard-heading">{preview(p.values, item)}</strong></p>
        </div>)}
      create={(v) => createSection({ course_id: toInt(v.course_id), year_level: toInt(v.year_level), section_letter: v.section_letter ?? '',
        adviser_account_id: v.adviser_account_id ? toInt(v.adviser_account_id) : null })}
      editInitial={(s) => ({ year_level: String(s.year_level), section_letter: s.section_letter,
        adviser_account_id: s.adviser ? String(s.adviser.account_id) : '' })}
      editNote={(s) => inUseNote(s.in_use, 'year level and letter')}
      editTitle={(s) => `Edit class section ${s.name}`}
      update={(s, v) => updateSection(s.section_id, { year_level: toInt(v.year_level), section_letter: v.section_letter ?? '',
        adviser_account_id: v.adviser_account_id ? toInt(v.adviser_account_id) : null, expected_version: s.version })}
      canDelete={(s) => s.can_delete} remove={(s) => deleteSection(s.section_id, s.version)}
      setStatus={(s, status) => setSectionStatus(s.section_id, status, s.version)} />
  );
}
