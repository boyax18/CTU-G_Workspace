/** WF-07 FIN-08 Financial reports (Reports module): choose a report and its filters, generate it, then preview,
 * download as PDF or print. Reports are generated on request and never stored, drafted or approved.
 *
 * The report types offered are the ones the server reports as allowed for the selected role context (an eligible
 * Treasurer: all six; an SSG Advisor: aggregate and redacted reports, no Student payment history). Each report shows
 * only the filters it accepts. Django authorizes every request, including the re-request made before a download. */
import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import MiniFeatureTabs from '../../components/dashboard/MiniFeatureTabs.tsx';
import DashboardSearchField from '../../components/dashboard/DashboardSearchField.tsx';
import { FailureText, Field } from '../academic/config/configUi';
import { fieldClass, primaryButton, secondaryButton } from '../academic/academicStyles';
import {
  generateReport, getReportOptions, REPORT_FILTERS, reportErrorText, searchReportStudents,
} from './financialReportsApi';
import type {
  PaymentStatusFilter, PersonRef, Report, ReportFilters, ReportOptions, ReportType, TransactionKind,
} from './financialReportsApi';
import ReportViewer from './ReportViewer';

const DESCRIPTIONS: Record<ReportType, string> = {
  collection: 'Fee obligations, amounts paid and outstanding balances as they stand now, with the collections recorded in the selected dates.',
  expenses: 'Expenses by date and category. Reversed entries stay listed and are not counted.',
  revenue: 'Other organizational income, recorded separately from organizational fee payments.',
  transactions: 'Every fee payment, expense and revenue entry in date order, with their reversals and corrections.',
  summary: 'Collections, other revenue, expenses and net cash inflow for the period, with the current fee position.',
  student_history: "One student's fee obligations, payments and receipts across the selected periods.",
};
const STATUS_OPTIONS: { value: PaymentStatusFilter; label: string }[] = [
  { value: 'paid', label: 'Paid' }, { value: 'partial', label: 'Partial' }, { value: 'unpaid', label: 'Unpaid' },
  { value: 'missing', label: 'No fee obligation' },
];
const KIND_OPTIONS: { value: TransactionKind; label: string }[] = [
  { value: 'all', label: 'All transactions' }, { value: 'payments', label: 'Organizational fee payments' },
  { value: 'expenses', label: 'Expenses' }, { value: 'revenue', label: 'Other revenue' },
];

type Loaded<T> = { data?: T; failure?: string } | null;

function defaultScope(options: ReportOptions): { year: string; semester: string } {
  for (const year of options.school_years) {
    const active = year.semesters.find((s) => s.status === 'Active');
    if (active) return { year: String(year.school_year_id), semester: String(active.semester_id) };
  }
  const year = options.school_years[0];
  return { year: year ? String(year.school_year_id) : '', semester: year?.semesters[0] ? String(year.semesters[0].semester_id) : '' };
}

function StudentPicker({ value, onChange, error }: { value: PersonRef | null; onChange: (value: PersonRef | null) => void; error?: string }) {
  const ids = useId();
  const [q, setQ] = useState('');
  const [results, setResults] = useState<Loaded<PersonRef[]>>(null);
  const [searching, setSearching] = useState(false);

  async function find() {
    if (q.trim().length < 2) { setResults({ failure: 'Enter at least 2 characters of the name or CTU-G ID.' }); return; }
    setSearching(true);
    try {
      setResults({ data: await searchReportStudents(q) });
    } catch (failure) {
      setResults({ failure: reportErrorText(failure) });
    } finally {
      setSearching(false);
    }
  }

  return <div className="grid gap-2 sm:col-span-2">
    <label htmlFor={`${ids}-q`} className="dashboard-field-label">Student</label>
    <div className="flex flex-wrap gap-2">
      <DashboardSearchField id={`${ids}-q`} className="min-w-0 flex-1" value={q} maxLength={60} placeholder="Name or CTU-G ID"
        aria-describedby={error ? `${ids}-error` : undefined}
        onChange={(event) => setQ(event.target.value)}
        onKeyDown={(event) => { if (event.key === 'Enter') { event.preventDefault(); void find(); } }} />
      <button type="button" className={secondaryButton} disabled={searching} onClick={() => void find()}>
        {searching ? 'Searching…' : 'Find student'}</button>
    </div>
    {results?.failure && <FailureText text={results.failure} />}
    {results?.data && (results.data.length
      ? <select aria-label="Matching students" className={fieldClass} value={value ? String(value.account_id) : ''}
          onChange={(event) => onChange(results.data?.find((s) => String(s.account_id) === event.target.value) ?? null)}>
          <option value="">Choose a student…</option>
          {results.data.map((s) => <option key={s.account_id} value={s.account_id}>{s.full_name ?? s.ctug_id} ({s.ctug_id})</option>)}
        </select>
      : <p className="dashboard-muted text-sm">No student with a fee record matches.</p>)}
    {value && <p className="dashboard-heading text-sm">Selected: {value.full_name ?? value.ctug_id} (<span className="type-code">{value.ctug_id}</span>)</p>}
    {error && <p id={`${ids}-error`} className="dashboard-error text-xs">{error}</p>}
  </div>;
}

function ReportForm({ type, title, options }: { type: ReportType; title: string; options: ReportOptions }) {
  const ids = useId();
  const accepts = (key: keyof ReportFilters) => REPORT_FILTERS[type].includes(key);
  const initial = defaultScope(options);
  const history = type === 'student_history';
  const [year, setYear] = useState(history ? '' : initial.year);
  const [semester, setSemester] = useState(history ? '' : initial.semester);
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [course, setCourse] = useState('');
  const [section, setSection] = useState('');
  const [status, setStatus] = useState('');
  const [category, setCategory] = useState('');
  const [kind, setKind] = useState<TransactionKind>('all');
  const [student, setStudent] = useState<PersonRef | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [failure, setFailure] = useState('');
  const [busy, setBusy] = useState(false);
  const [viewer, setViewer] = useState<{ report: Report; filters: ReportFilters } | null>(null);
  const generateButton = useRef<HTMLButtonElement>(null);
  const [scoped, setScoped] = useState<Loaded<ReportOptions>>(null);
  const needsCourses = accepts('course_id') && (type !== 'transactions' || kind === 'payments');
  const scopeKey = semester ? `s${semester}` : year ? `y${year}` : '';

  useEffect(() => {
    if (!needsCourses || !scopeKey) return;
    let cancelled = false;
    getReportOptions(semester ? { semester_id: Number(semester) } : { school_year_id: Number(year) })
      .then((data) => { if (!cancelled) setScoped({ data }); })
      .catch((error: unknown) => { if (!cancelled) setScoped({ failure: reportErrorText(error) }); });
    return () => { cancelled = true; };
  }, [needsCourses, scopeKey, semester, year]);

  const semesters = options.school_years.find((y) => String(y.school_year_id) === year)?.semesters ?? [];
  const courses = scoped?.data?.courses ?? [];
  const sections = (scoped?.data?.sections ?? []).filter((s) => !course || String(s.course_id) === course);
  const showCourses = needsCourses && !!scopeKey;

  function filters(): ReportFilters {
    const result: ReportFilters = {};
    if (semester) result.semester_id = Number(semester);
    else if (year) result.school_year_id = Number(year);
    if (from) result.date_from = from;
    if (to) result.date_to = to;
    if (showCourses && course) result.course_id = Number(course);
    if (showCourses && section) result.section_id = Number(section);
    if (accepts('status') && status) result.status = status as PaymentStatusFilter;
    if (accepts('kind')) result.kind = kind;
    if (accepts('category') && category && (type === 'expenses' || kind === 'expenses')) result.category = category;
    if (history && student) result.student_id = student.account_id;
    return result;
  }

  async function generate(event: FormEvent) {
    event.preventDefault();
    const found: Record<string, string> = {};
    if (!history && !year) found.year = 'Choose a school year.';
    if (from && to && from > to) found.to = 'The end date must be on or after the start date.';
    if (history && !student) found.student = 'Find and choose a student.';
    setErrors(found);
    setFailure('');
    if (Object.keys(found).length) {
      const first = Object.keys(found)[0];
      document.getElementById(first === 'student' ? `${ids}-student` : `${ids}-${first}`)?.focus();
      return;
    }
    const chosen = filters();
    setBusy(true);
    try {
      setViewer({ report: await generateReport(type, chosen), filters: chosen });
    } catch (error) {
      setFailure(reportErrorText(error));
    } finally {
      setBusy(false);
    }
  }

  return <section className="dashboard-panel space-y-4 rounded-2xl border p-4 sm:p-5" aria-labelledby={`${ids}-title`}>
    <div>
      <h2 id={`${ids}-title`} className="dashboard-heading type-section">{title}</h2>
      <p className="dashboard-muted text-sm">{DESCRIPTIONS[type]}</p>
    </div>
    <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" onSubmit={(event) => void generate(event)} noValidate
      aria-label={`${title} filters`} aria-busy={busy || undefined}>
      <Field id={`${ids}-year`} label="School year" error={errors.year}>
        <select id={`${ids}-year`} className={fieldClass} value={year} aria-invalid={errors.year ? true : undefined}
          onChange={(event) => { setYear(event.target.value); setSemester(''); setCourse(''); setSection('');
            setErrors((e) => ({ ...e, year: '' })); }}>
          <option value="">{history ? 'All school years' : 'Choose…'}</option>
          {options.school_years.map((y) => <option key={y.school_year_id} value={y.school_year_id}>S.Y. {y.label}</option>)}
        </select>
      </Field>
      <Field id={`${ids}-semester`} label="Semester">
        <select id={`${ids}-semester`} className={fieldClass} value={semester} disabled={!year}
          onChange={(event) => { setSemester(event.target.value); setCourse(''); setSection(''); }}>
          <option value="">{year ? 'Whole school year' : 'Choose a school year first'}</option>
          {semesters.map((s) => <option key={s.semester_id} value={s.semester_id}>{s.label} ({s.status})</option>)}
        </select>
      </Field>
      <Field id={`${ids}-from`} label="From (optional)">
        <input id={`${ids}-from`} type="date" className={fieldClass} value={from} onChange={(event) => setFrom(event.target.value)} />
      </Field>
      <Field id={`${ids}-to`} label="To (optional)" error={errors.to}>
        <input id={`${ids}-to`} type="date" className={fieldClass} value={to} aria-invalid={errors.to ? true : undefined}
          onChange={(event) => { setTo(event.target.value); setErrors((e) => ({ ...e, to: '' })); }} />
      </Field>
      {accepts('kind') && <Field id={`${ids}-kind`} label="Transactions">
        <select id={`${ids}-kind`} className={fieldClass} value={kind}
          onChange={(event) => { setKind(event.target.value as TransactionKind); setCategory(''); setCourse(''); setSection(''); }}>
          {KIND_OPTIONS.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
        </select>
      </Field>}
      {accepts('category') && (type === 'expenses' || kind === 'expenses') && <Field id={`${ids}-category`} label="Category">
        <select id={`${ids}-category`} className={fieldClass} value={category} onChange={(event) => setCategory(event.target.value)}>
          <option value="">All categories</option>
          {options.categories.map((c) => <option key={c.category} value={c.category}>{c.label}</option>)}
        </select>
      </Field>}
      {showCourses && <Field id={`${ids}-course`} label="Course">
        <select id={`${ids}-course`} className={fieldClass} value={course} disabled={!scoped?.data}
          onChange={(event) => { setCourse(event.target.value); setSection(''); }}>
          <option value="">All courses</option>
          {courses.map((c) => <option key={c.course_id} value={c.course_id}>{c.code}</option>)}
        </select>
      </Field>}
      {showCourses && <Field id={`${ids}-section`} label="Class section">
        <select id={`${ids}-section`} className={fieldClass} value={section} disabled={!scoped?.data}
          onChange={(event) => setSection(event.target.value)}>
          <option value="">All class sections</option>
          {sections.map((s) => <option key={s.section_id} value={s.section_id}>{s.name}</option>)}
        </select>
      </Field>}
      {accepts('status') && <Field id={`${ids}-status`} label="Payment status">
        <select id={`${ids}-status`} className={fieldClass} value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">All statuses</option>
          {STATUS_OPTIONS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
        </select>
      </Field>}
      {history && <div id={`${ids}-student`} tabIndex={-1} className="sm:col-span-2 lg:col-span-4">
        <StudentPicker value={student} error={errors.student}
          onChange={(value) => { setStudent(value); setErrors((e) => ({ ...e, student: '' })); }} />
      </div>}
      <div className="flex flex-wrap items-end gap-2 sm:col-span-2 lg:col-span-4">
        <button ref={generateButton} type="submit" className={primaryButton} disabled={busy}>
          {busy ? 'Generating…' : 'Generate report'}</button>
        <p className="dashboard-muted text-xs">Dates filter activity only. Balances are always the current position. Reports
          of more than {options.max_rows.toLocaleString('en-PH')} records must be narrowed.</p>
      </div>
    </form>
    {scoped?.failure && showCourses && <FailureText text={`Course and class section choices could not be loaded. ${scoped.failure}`} />}
    <FailureText text={failure} />
    {viewer && <ReportViewer initial={viewer.report} regenerate={() => generateReport(type, viewer.filters)}
      onClose={() => setViewer(null)} returnFocus={generateButton} />}
  </section>;
}

export default function FinancialReportsPanel() {
  const ids = useId();
  const [retry, setRetry] = useState(0);
  const [state, setState] = useState<{ key: number } & NonNullable<Loaded<ReportOptions>> | null>(null);
  const [selected, setSelected] = useState<ReportType | null>(null);

  useEffect(() => {
    let cancelled = false;
    getReportOptions().then((data) => { if (!cancelled) setState({ key: retry, data }); })
      .catch((error: unknown) => { if (!cancelled) setState({ key: retry, failure: reportErrorText(error) }); });
    return () => { cancelled = true; };
  }, [retry]);

  const current = state?.key === retry ? state : null;
  if (!current) return <p role="status" className="dashboard-muted text-sm">Loading financial reports…</p>;
  if (current.failure || !current.data) {
    return <div className="space-y-2"><FailureText text={current.failure ?? 'Financial reports are unavailable.'} />
      <button type="button" className={secondaryButton} onClick={() => setRetry((v) => v + 1)}>Try again</button></div>;
  }
  const options = current.data;
  const tabs = options.types.map((t) => ({ id: t.type, label: t.title }));
  const active = tabs.find((t) => t.id === selected) ?? tabs[0];
  if (!active) {
    return <p className="dashboard-muted rounded-xl border border-dashed p-4 text-center text-sm">
      No financial report is available to your current role context.</p>;
  }
  if (!options.school_years.length) {
    return <p className="dashboard-muted rounded-xl border border-dashed p-4 text-center text-sm">
      No school year has been set up yet, so there is nothing to report.</p>;
  }
  return <div className="space-y-3">
    {tabs.length > 1 && <MiniFeatureTabs label="Financial reports" idBase={`${ids}-type`} tabs={tabs} selected={active.id}
      onSelect={setSelected} />}
    <div role={tabs.length > 1 ? 'tabpanel' : undefined} id={`${ids}-type-panel`}
      aria-labelledby={tabs.length > 1 ? `${ids}-type-tab-${active.id}` : undefined}>
      <ReportForm key={active.id} type={active.id} title={active.label} options={options} />
    </div>
  </div>;
}
