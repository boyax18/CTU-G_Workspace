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
import { useDashboardContext } from '../../hooks/useDashboardContext';
import { AREA_CODES } from './academicConfigurationConfig.ts';
import CurriculaTab from './config/CurriculaTab.tsx';
import { CoursesTab, SectionsTab, SubjectsTab } from './config/DefinitionTabs.tsx';
import InstructorAssignmentsTab from './config/InstructorAssignmentsTab.tsx';
import { getAcademicTab } from '../dashboard/navigation.ts';

export default function AcademicSettingsPanel() {
  const { session, search } = useDashboardContext();
  const current = getAcademicTab(search, session.permissions);
  if (!current) {
    return (
      <section className="dashboard-panel rounded-2xl border p-6">
        <h2 className="dashboard-heading text-lg font-semibold">No academic configuration is available to you</h2>
        <p className="dashboard-muted mt-2 text-sm">Your current access does not include an academic configuration permission.</p>
      </section>
    );
  }

  const active = current.id;
  const periods = session.permissions.includes(AREA_CODES.offerings);
  return (
    <div className="space-y-4">
      <p className="dashboard-muted text-sm">
        These are CTU-G Workspace configuration records used for semester activation and student enrollment verification. They do not change or
        prove official CTU enrollment.
      </p>
      <div className="space-y-4">
        <header>
          <h2 className="dashboard-heading text-lg font-semibold">{current.label}</h2>
          <p className="dashboard-muted mt-1 text-sm">{current.description}</p>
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
