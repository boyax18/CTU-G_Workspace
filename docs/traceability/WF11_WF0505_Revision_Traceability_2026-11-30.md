# Academic Configuration and Semester Onboarding revision: requirement traceability

Revision of 30 November 2026 (branch `ronald`, from `466da16`). Results are from isolated runs only:
disposable MySQL `test_ctug_registration_<16 hex>` databases created and destroyed by
`config.test_runner.IsolatedMySQLRunner`, mocked-API browser tests on a localhost Vite, and Node unit
tests. **PASS** means the named test was executed and passed in this pass. Nothing here was run against
`ctug_workspace` except the read-only legacy preflight (§23).

Abbreviations: `cfg` = `backend/apps/academic/test_academic_configuration.py`, `cfgh` =
`test_academic_configuration_http.py`, `onb` = `test_student_onboarding.py`, `onbc` =
`test_student_onboarding_concurrency.py`, `onbh` = `test_student_onboarding_http.py`, `bnd` =
`test_student_dashboard_boundary.py`, `mig` = `test_academic_migration_0005.py`, `sch` =
`test_schema_reconciliation.py`, `ins` = `test_instructor_access.py`; `fe-cfg` / `fe-onb` =
`frontend/tests/academic-configuration.test.mjs` / `student-onboarding.test.mjs`; `br-cfg` / `br-onb` /
`br-bnd` = `frontend/tests/browser/academic-settings-errors`, `student-onboarding-errors`,
`student-dashboard-boundary-errors`.

## Academic Configuration (WF-11)

| Requirement | Implementation | Tests | Result |
| --- | --- | --- | --- |
| Exactly six interfaces; combined offerings/instructors split over the same records | `frontend/src/features/academic/AcademicSettingsPanel.tsx`, `config/OfferingsTab.tsx`, `config/InstructorAssignmentsTab.tsx` | br-cfg "exactly six interfaces…", fe-cfg "lecture and laboratory unit dropdowns…" (tab labels), cfg `test_bulk_assignment_is_atomic…` (one source of truth) | PASS |
| Courses: create, duplicate refusal, edit, search, referenced deletion refused, retire, unauthorized refused | `configuration.py` courses; `DefinitionTabs.tsx` `CoursesTab` | cfg `CourseTests` (3), cfg `ConfigurationAuthorizationTests`, br-cfg "courses…" | PASS |
| Subjects: lecture-only, laboratory-only, neither accepted; both refused (frontend, backend, DB) | `configuration.check_units_exclusive`, CHECK `academic_subjects_units_exclusive`, `UnitFields` | cfg `test_units_are_optional_and_mutually_exclusive`, mig upgrade test, br-cfg "subjects…", fe-cfg | PASS |
| Partial updates cannot introduce conflicts; decimals preserved; invalid values refused | `update_subject` (UNSET semantics, effective final values) | cfg `test_partial_updates_validate_the_effective_final_values`, cfgh end-to-end | PASS |
| Classification removed from active UI/API; legacy values preserved | `Subject.classification` editable=False; API fields; 0005 keeps the column | cfg (TypeError on `classification`), cfgh (400), fe-cfg (`doesNotMatch classification`), mig (value preserved) | PASS |
| Subject contract at the 30 November baseline omitted MIS code | `subject_payload`, `parseSubject` before AC-V01 | cfg, fe-cfg strict parsing at that baseline | PASS |
| Referenced subjects keep code/title/units; deletion refused | `subject_in_use`, `subject_references` | cfg `test_referenced_subjects_keep_their_definition…` | PASS |
| Legacy subjects with both units handled without data loss | `legacy.py` preflight; 0005 stage 1 | mig `test_subject_with_both_units_refuses_before_any_schema_change` | PASS |
| Sections: A–D accepted, invalid letters refused, generated names, duplicates refused, search and filters | `create_section`, `_section_search`, CHECK + UNIQUE | cfg `SectionTests` (3), br-cfg "sections…" | PASS |
| Legacy section normalization preserves IDs; ambiguous/invalid/duplicate fail safely | `legacy.normalize_section_name`, 0005 backfill | mig upgrade + `test_invalid_ambiguous_and_duplicate_section_names_refuse` | PASS |
| Curriculum: section-derived course/year, independent searches, multi-select, kept selections, removal, counts | `create_curriculum`, `CurriculaTab.tsx` `SubjectPicker` | br-cfg "curriculum…", cfg `test_direct_creation…` | PASS |
| Direct creation (Published), atomic rollback, duplicate subjects refused, no required school year | `create_curriculum` | cfg `test_direct_creation…`, `test_invalid_entries_roll_back_the_whole_curriculum` | PASS |
| Equivalent-section reuse; other year-level plans unchanged; ambiguous labels refused | `CurriculumVersion.year_level`, `_label_taken` | cfg `test_year_level_plans_are_separate…`, `test_legacy_course_wide_versions…` | PASS |
| Historical protection; replacement versions preserve offerings; independent lecture/lab selection | `update_curriculum`/`delete_curriculum` in_use, `retire_curriculum` | cfg `test_referenced_curricula_are_protected…`, `test_same_subject_in_another_semester_plan…` | PASS |
| Offerings: dependent period, applicable curriculum, semester-specific preview, MIS entry with leading zeros | `generation_preview`, `applicable_curricula`, `OfferingsTab.tsx` | cfg `test_preview_and_atomic_generation_preserve_mis_codes`, br-cfg "subject offerings…" | PASS |
| Duplicate MIS (proposed per-semester scope) and duplicate offering refused; atomic batch rollback | `_create_offerings`, 0006 UNIQUE | cfg `test_any_invalid_row_refuses_the_whole_batch`, cfg concurrency `test_concurrent_generation…` | PASS |
| Relationship validation; no curriculum version mixing | `_applicable_curriculum`, `_check_no_mixing` | cfg `test_applicability_and_no_version_mixing` | PASS |
| Search, filters, assignment status and counts | `list_offerings` | cfg `test_listing_search_filters_and_assignment_counts`, br-cfg | PASS |
| No fabricated legacy codes; incomplete offerings cannot finalize onboarding | 0005 (NULL kept), `onboarding_ready_offerings`, `regular_plan` | mig upgrade, cfg `test_activation_needs_valid_mis_coded_offerings`, onb `test_incomplete_configuration…` | PASS |
| Instructor assignments: eligible instructors, search by name/CTU-G ID, multi-select/remove, atomic bulk | `teaching.assign_offerings`, `eligible_instructors`, `InstructorAssignmentsTab.tsx` | cfg `TeachingAssignmentTests` (5), br-cfg "instructor assignments…" | PASS |
| Same subject with distinct MIS codes; duplicates/conflicts refused; never silently reassigned | `assign_offerings` (`already_assigned`, `cross_semester`) | cfg `test_bulk_assignment_is_atomic_and_never_silently_reassigns` | PASS |
| Reassign, revoke, history, workloads, ineligible refused | `assign_instructor`, `end_assignment`, `instructor_workloads` | cfg (5), cfgh end-to-end | PASS |
| Concurrent assignment protection | locks + UNIQUE `academic_teaching_one_active` | cfg `test_overlapping_bulk_assignments_never_double_assign`, `test_concurrent_instructor_assignments_leave_one_active` | PASS |
| Historical clearance signatories preserved on reassignment | `create_semester_clearance` unchanged; requirements never rewritten | onb `test_reassignment_after_finalization_preserves_the_resolved_signatory`, ins | PASS |
| UI states, accessibility, three themes, 360–1440 px | shared `configUi.tsx` | br-cfg "Academic configuration keeps AA contrast…" (6 interfaces × 3 themes × 4 widths) | PASS |

## Student Semester Onboarding (WF-05.05)

| Requirement | Implementation | Tests | Result |
| --- | --- | --- | --- |
| Redirect when required; completed Students reach the dashboard; backend gate | `student_gate.py`, `onboarding.require_completed`, `StudentDashboardGate.tsx` | bnd (all), br-bnd (10) | PASS |
| Active semester automatic and read-only | `status`, `PeriodHeader` | onb `test_status_reports…`, br-onb Regular | PASS |
| Exactly four steps; Regular/Irregular classification | `onboarding.py`, `StudentOnboardingPanel.tsx` | onb `OnboardingStepTests`, fe-onb, br-onb | PASS |
| Course and year required; Regular section required; existing sections only | `save_academic_info`, `_context_options` | onb `test_regular_flow…`, br-onb Regular | PASS |
| Regular subjects automatic, non-editable; full plan comparison | `regular_plan`, `_validated_regular` | onb `test_regular_flow…`, `test_incomplete_configuration…`, br-onb | PASS |
| Missing prescribed offering / MIS code / instructor / ambiguous curriculum refuse; never switched to Irregular | `regular_plan` problems | onb `test_incomplete_configuration…`, `test_ambiguous_curriculum_applicability_is_refused`, br-onb incomplete | PASS |
| Irregular search, multi-section selection, removal; duplicates and invalid selections refused | `_validated_irregular`, `subject_options(q)` | onb `test_irregular_selects_offerings_across_sections_once_each`, br-onb Irregular | PASS |
| Previous uncleared semester blocks; cleared permits | `eligibility.evaluate` | onb `test_previous_clearance_must_be_cleared…`, `test_cleared_continuing_student_onboards…` | PASS |
| First-time eligibility; missing history cannot bypass; verified returning gap works; unverified gap does not | `eligibility.BLOCKING` (+ `verification_required`) | onb `test_missing_records_never_prove…`, `test_verified_gap_lets…`, br-onb blocked states | PASS |
| Historical debts unchanged | no writes to old records | onb `test_cleared_continuing_student…`, `test_verified_gap…` | PASS |
| Review shows identity, period, classification, section, offerings, MIS, instructors, counts, units, fee | `review`, `StepReview` | onb `test_regular_flow…`, br-onb Regular | PASS |
| Explicit confirmation; button disabled until satisfied; duplicate clicks prevented | `finalize(confirmed)`, `submitting` ref | onb `test_confirmation_is_bound…`, br-onb, fe-onb bound submission | PASS |
| No post-submission approval; self-declared participation without evidence; no fabricated evidence or verified label | `_finalize_locked`, `VerificationBasis` | onb `test_valid_self_confirmed_onboarding_finalizes_immediately_without_evidence`, onbh, br-onb completion copy | PASS |
| Existing verified evidence preserved and honoured; contradictions refused | `evidence_conflicts` | onb `test_completed_finalization_with_matching_evidence…`, `test_contradicting_verified_evidence…`, `test_lane_one…` | PASS |
| Historical correction keeps authoritative evidence requirement | `historical_participation.correct` | `test_wf1101_residual` HistoricalParticipationTests | PASS |
| Stale fee, semester, offerings and version refused | `_finalize_locked` bindings | onb `test_confirmation_is_bound…`, `test_the_active_semester_switch_is_detected`, `test_earlier_selection_changes…` | PASS |
| Reload preserves wizard state | server Draft | br-bnd "saved wizard state is resumed…" | PASS |
| Completion unlocks dashboard; failure keeps it restricted | atomic transaction | onb `FailureInjectionTests` (6 injection points + 4 write failures), br-onb, br-bnd | PASS |
| Legacy pending records reconciled | 0005 `release_pending_verification` | mig upgrade test | PASS |
| Atomic finalization, repeated and concurrent submissions | `finalize` | onb repeated, onbc double/two-students/closure/fee/evidence/activation/reassignment races | PASS |
| Permission/account change during finalization | `lock_and_authorize_student` | onb `test_permission_revoked_during_finalization…`, bnd `test_authorization_is_revalidated…` | PASS |
| Instructor access limited to own offerings and students | `instructor_access.py` | ins (3), onbh integrated E2E | PASS |
| Integrated end-to-end scenario (§33) | all of the above | onbh `IntegratedEndToEndTests` | PASS |

## Database (Part III)

| Requirement | Evidence | Result |
| --- | --- | --- |
| Fresh installation | every isolated run migrates an empty database through 0006 | PASS |
| Upgrade from 0004 with historical data; FK preservation; constraint enforcement | mig `test_upgrade_with_historical_data…` | PASS |
| Conflicting legacy values; safe refusal before DDL | mig refusal tests | PASS |
| Four-way reconciliation (Full Schema, models, migrations, MySQL) | sch (models ↔ migrated MySQL), drift check (models ↔ migrations: no changes), `docs/database/full_schema.dbml` section 8 generated from the migrated schema | PASS |
| `ctug_workspace` not migrated | read-only preflight reports `schema: pre_0005` | PASS |

## Not run, blocked or awaiting a decision

| Item | Status | Reason |
| --- | --- | --- |
| Real-stack browser end-to-end (real Django + Vite + disposable MySQL) | NOT RUN | Browser evidence uses mocked APIs; the integrated flow is covered at HTTP level by onbh `IntegratedEndToEndTests` |
| Treasurer view of the created obligation | BLOCKED | No Treasurer obligation route or UI exists yet (later WF-07 slice); obligation creation itself is tested (onb, bnd) |
| MIS-code uniqueness scope (`UNIQUE(semester_id, mis_code)`, academic.0006) | BLOCKED | Proposed policy only; needs owner confirmation before it is applied to `ctug_workspace` |
| Applying academic.0005/0006 to `ctug_workspace` | NOT RUN | Not authorized; runbook prepared |
| Workflow Human Approval (WF-05.05, WF-11.01) | NOT GIVEN | Checklist boxes left unchanged |

Full regression totals, commands and database identities are recorded in `docs/testing/TEST_RESULTS.md`
(30 November 2026 section) and the Migration Log entry.

## Academic Configuration AC-V01 and AC-V02 — 1 December 2026

| Revision | Current contract | Verification |
| --- | --- | --- |
| AC-V01 | The Subject form, edit dialog, table and search support optional MIS code text. The `subjects/` contract trims surrounding Unicode White_Space, preserves case and leading zeros, rejects unsupported characters and stores blank as `NULL`. A Subject MIS code can be shared by several subjects. Offering MIS codes retain their semester-scoped key. | `SubjectTests`, `ConfigurationHTTPTests`, frontend contract and browser tests |
| AC-V02 naming | The existing `sections/` endpoints serve the **Class sections** tab, form, edit dialog and table. The canonical course, year and A–D letter still generate `BSIT - 1A`. | `SectionTests`, Academic Configuration browser test |
| AC-V02 adviser | `sections/advisers/` uses `academic.sections.manage` with the existing Instructor eligibility rules. Selection uses account ID, and the form and table use the account's name and CTU-G ID. Administrators can assign, replace or clear an adviser. Missing selections display **Not assigned**. | `SectionTests`, `ConfigurationHTTPTests`, Academic Configuration browser test |
| History and migration | `academic.0007` adds two nullable columns. Edits to the Subject MIS code or Adviser remain available on referenced records, with version and audit checks. Existing references protect Subject definitions, Class Section identity and deletion of referenced records. | `AcademicMigration0007Tests`, `SchemaReconciliationTests`, Subject and Section service tests |

Run counts and real-stack evidence are in [Test Results](../testing/TEST_RESULTS.md#1-december-2026--academic-configuration-ac-v01-and-ac-v02).

## Academic Configuration AC-V03, AC-V04 and AC-V05 — 1 December 2026

| Revision | Current contract | Verification |
| --- | --- | --- |
| AC-V03 interface | Five tabs: Courses, Subjects, Class sections, Curriculum, Instructor subject assignments (School years & semesters and Semester fees are their own pages). No Subject offerings tab, generation or individual offering action. Academic Readiness, paginated, is inside Instructor subject assignments. | fe-cfg AC-V03/AC-V05 test, br-cfg "exactly five interfaces…", readiness browser tests, real-stack `live-ac-v03-academic-configuration-tabs` |
| AC-V03 backend | Standalone offering writes removed: `create_offering`, `generate_offerings`, `update_offering`, `remove_offering`, preview, candidates and applicable-curricula routes. Read-only `offerings/` list and detail remain. Class records, foreign keys and history are preserved. | cfg `test_feature_gates_are_independent_and_default_off` (removed functions), cfgh end-to-end (404/405), real-stack admin phase |
| AC-V05 assignment | `POST config/assignments/` with `subject_ids`, `section_id`, `semester_id` and `school_year_id`. Locks the section, then the semester, instructor, curriculum, subjects and classes; validates them; creates missing class records (`mis_code` NULL) and assignments atomically. Refusals: `not_in_curriculum`, `mis_code_missing`, `not_available`, `already_assigned`, `no_curriculum`, `ambiguous_curriculum`, `version_mixing`, `not_published`, `period_mismatch`, `period_closed`, `instructor_ineligible`. | cfg `SubjectAssignmentTests` (9), concurrency (3), cfgh end-to-end, real-stack |
| AC-V05 table | `GET config/assignments/subjects/`: Instructor, MIS Code, Subject Code, Title / Description, Class Section, Actions; search MIS/code/title/instructor; section and assignment filters. | cfg `test_table_search_filters_and_subject_option_search`, br-cfg table test, real-stack `live-ac-v05-assignment-table` |
| MIS identity | A class is `(semester, section, subject)`. The displayed MIS code is the Subject's, or a preserved historical offering code. `UNIQUE(semester_id, mis_code)` now only guards historical codes; no new constraint. | cfg `test_mis_identity_is_the_subject_code_without_semester_conflicts`, concurrency `test_the_same_subject_in_two_sections_concurrently_shares_its_mis_code` |
| AC-V04 lifecycle | `Deactivated` status (academic.0008): Active → Deactivated → Active; Closed/Archived permanent; single Active slot; prerequisites re-checked; no record created, changed or duplicated. Cards always show Reactivate and Deactivate. | lifecycle `DeactivationTests` (4), HTTP route test, race test, onboarding `test_ac_v04_…`, mig `AcademicMigration0008Tests`, fe periods AC-V04 test, br lifecycle AC-V04 tests (2), real-stack activation phase |
| Onboarding and class lists | Effective MIS code in options, review, records and instructor class lists; Regular gaps reported as unassigned subjects. | onboarding suites (fixture uses `assign_subjects`), readiness suite, instructor access suite, real-stack students/instructor phases |

Run counts and real-stack evidence are in [Test Results](../testing/TEST_RESULTS.md#1-december-2026--academic-configuration-ac-v03-ac-v04-and-ac-v05).

## Academic Configuration AC-V06 — 2 December 2026

Supersedes the AC-R01 lecture/laboratory rows above.

| Requirement | Current contract | Verification |
| --- | --- | --- |
| One Units field | `Subject.units` DECIMAL(3,1) NULL; API `units`; one Units input and one Units column; the retired fields are refused | cfg `test_units_are_one_optional_unclassified_decimal`, cfgh end-to-end, fe-cfg AC-V06, br-cfg "subjects: one decimal Units input…", real-stack `live-ac-v06-subject-table` |
| Range, precision, NULL vs 0.0 | 0.0–30.0, one decimal place, step 0.1; extra precision refused, never rounded; empty is NULL; 0.0 is recorded | cfg `test_units_policy_refuses_instead_of_rounding`, `test_partial_updates_keep_or_clear_units`, CHECK `academic_subjects_units_range`, fe-cfg `checkUnits`, br-cfg |
| Safe conversion | `academic.0009`: refuses before any DDL if a Subject has both values; copies exactly; verifies every row; then drops the obsolete columns and CHECKs | mig `AcademicMigration0009Tests` (3): conversion table, exact values, IDs and every other row unchanged, refusal, reverse; 0005/0007/0008 upgrades |
| Module integration | Curriculum pickers, onboarding options, review totals, records and My semester use Units; assignments, readiness and class lists have no unit field | onboarding suites (`unit_totals`), fe onboarding parser, br onboarding (7.0 units), real-stack students phase (8.5 units) |

Run counts are in [Test Results](../testing/TEST_RESULTS.md#2-december-2026--academic-configuration-ac-v06).

