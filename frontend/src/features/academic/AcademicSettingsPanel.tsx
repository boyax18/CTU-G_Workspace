/** Academic Configuration tabs (AC-V03/AC-V05): Courses, Subjects, Class sections, Curriculum and Instructor
 * subject assignments. School years & semesters and Semester fees are their own pages in the same group.
 * Subject Offerings are no longer a mini-feature: the internal class records are created by Instructor
 * subject assignments.
 *
 * Tabs appear only for the exact permission codes the session reports (presentation only); Django
 * re-checks the exact code, Admin role context and Deny precedence on every request. Curriculum and
 * instructor subject assignment writes also need their own server switches and build flags.
 * School years, semesters and the semester fee stay in their own settings pages.
 */
import { useId, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';
import { useDashboardContext } from '../../hooks/useDashboardContext';
import { AREA_CODES } from './academicConfigurationConfig.ts';
import CurriculaTab from './config/CurriculaTab.tsx';
import { CoursesTab, SectionsTab, SubjectsTab } from './config/DefinitionTabs.tsx';
import InstructorAssignmentsTab from './config/InstructorAssignmentsTab.tsx';
import { ring } from './academicStyles.ts';

type TabId = 'courses' | 'subjects' | 'sections' | 'curricula' | 'assignments';
const TABS: { id: TabId; label: string; description: string; codes: readonly string[] }[] = [
  { id: 'courses', label: 'Courses', codes: [AREA_CODES.courses],
    description: 'Course codes and names, for example BSIT · Bachelor of Science in Information Technology.' },
  { id: 'subjects', label: 'Subjects', codes: [AREA_CODES.subjects],
    description: 'Subject codes and descriptions with optional MIS codes and units.' },
  { id: 'sections', label: 'Class sections', codes: [AREA_CODES.sections],
    description: 'Reusable class sections with an optional adviser, for example BSIT - 1A.' },
  { id: 'curricula', label: 'Curriculum', codes: [AREA_CODES.curricula],
    description: 'Prescribed First and Second semester subjects for a course and year level.' },
  { id: 'assignments', label: 'Instructor subject assignments', codes: [AREA_CODES.teaching],
    description: 'Assign curriculum subjects of a class section to eligible instructors, with academic readiness and history.' },
];

export default function AcademicSettingsPanel() {
  const ids = useId();
  const { session } = useDashboardContext();
  const grants = new Set(session.permissions);
  const visible = TABS.filter((tab) => tab.codes.some((code) => grants.has(code)));
  const [active, setActive] = useState<TabId | null>(visible[0]?.id ?? null);
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});

  if (!active || visible.length === 0) {
    return (
      <section className="dashboard-panel rounded-2xl border p-6">
        <h2 className="dashboard-heading text-lg font-semibold">No academic configuration is available to you</h2>
        <p className="dashboard-muted mt-2 text-sm">Your current access does not include an academic configuration permission.</p>
      </section>
    );
  }

  function onKey(event: KeyboardEvent<HTMLDivElement>) {
    const index = visible.findIndex((t) => t.id === active);
    const next = event.key === 'ArrowRight' ? (index + 1) % visible.length
      : event.key === 'ArrowLeft' ? (index - 1 + visible.length) % visible.length
        : event.key === 'Home' ? 0 : event.key === 'End' ? visible.length - 1 : -1;
    if (next < 0) return;
    event.preventDefault();
    setActive(visible[next].id);
    refs.current[visible[next].id]?.focus();
  }

  const current = TABS.find((t) => t.id === active);
  const periods = grants.has(AREA_CODES.offerings);
  return (
    <div className="space-y-4">
      <p className="dashboard-muted text-sm">
        These are CTU-G Workspace configuration records used for semester activation and student enrollment verification. They do not change or
        prove official CTU enrollment.
      </p>
      <div role="tablist" aria-label="Academic configuration" onKeyDown={onKey} className="flex flex-wrap gap-2 border-b pb-2">
        {visible.map((tab) => (
          <button key={tab.id} ref={(node) => { refs.current[tab.id] = node; }} type="button" role="tab" id={`${ids}-${tab.id}`}
            aria-selected={active === tab.id} aria-controls={`${ids}-${tab.id}-panel`} tabIndex={active === tab.id ? 0 : -1}
            onClick={() => setActive(tab.id)}
            className={`min-h-11 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${ring} ${active === tab.id
              ? 'dashboard-primary-link' : 'dashboard-outline-button border'}`}>
            {tab.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${ids}-${active}-panel`} aria-labelledby={`${ids}-${active}`} className="space-y-4">
        <header>
          <h2 className="dashboard-heading text-lg font-semibold">{current?.label}</h2>
          <p className="dashboard-muted mt-1 text-sm">{current?.description}</p>
        </header>
        {active === 'courses' && <CoursesTab canWrite />}
        {active === 'subjects' && <SubjectsTab canWrite />}
        {active === 'sections' && <SectionsTab canWrite />}
        {active === 'curricula' && <CurriculaTab canWrite />}
        {active === 'assignments' && (periods
          ? <InstructorAssignmentsTab canAssign />
          : <p className="dashboard-muted text-sm">Instructor subject assignments also need the academic-period permission to list school
            years, semesters and academic readiness. Ask a School Admin to check your access.</p>)}
      </div>
    </div>
  );
}
