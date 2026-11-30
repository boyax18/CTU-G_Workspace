# Academic configuration and onboarding corrections (AC-R01–AC-R06): traceability

Independent post-implementation review findings of 30 November 2026, corrected on branch `ronald` after
`3a77a45` (correction commit recorded in `docs/database/MIGRATION_LOG.md`). **PASS** means the named test ran in
this pass and passed. Isolated runs only: disposable MySQL `test_ctug_registration_<16 hex>` databases created and
destroyed by `config.test_runner.IsolatedMySQLRunner`; mocked-API browser tests; and one real-stack run (real Django
live server + real Vite + headless Edge + disposable MySQL, `backend/scripts/verify_academic_onboarding_live.py`).
`ctug_workspace` was only read (legacy preflight and `information_schema`, both READ ONLY and rolled back).

Abbreviations: `cfg` = `backend/apps/academic/test_academic_configuration.py`, `cfgh` = `…_http.py`, `rdy` =
`test_academic_readiness.py`, `onb` = `test_student_onboarding.py`, `onbc` = `test_student_onboarding_concurrency.py`,
`ins` = `test_instructor_access.py`, `fe` = `frontend/tests/academic-configuration.test.mjs`, `br` =
`frontend/tests/browser/academic-settings-errors.test.mjs`, `live` = the real-stack run (phase name), evidence in
`docs/testing/evidence/2026-11-30-academic-corrections/`.

## Correction matrix

| Finding | Required behavior | Implementation evidence | Test evidence | Result |
| --- | --- | --- | --- | --- |
| AC-R01 | Numeric unit inputs and one consistent validation policy | `configuration.parse_units` (plain notation, `invalid`/`out_of_range`/`precision`, empty → NULL), unchanged DB CHECKs; `configHelpers.checkUnits`/`subjectUnitErrors`/`exclusiveUnits` (`UNIT_MIN` 0, `UNIT_MAX` 30, `UNIT_STEP` 0.1); `DefinitionTabs.UnitInput` (`type="number"`); `RecordManager`/`FormDialog` `validate`; `unitOptions` removed | cfg `test_ac_r01_one_numeric_unit_policy_without_rounding`, `test_units_are_optional_and_mutually_exclusive`, `test_partial_updates_validate_the_effective_final_values`; fe `AC-R01…`; br `subjects: … numeric inputs …`; live `admin` (inputs, mutual disabling, clearing, `3.25`/`-1` refused, direct API both-units and `3.15` refused, decimal `1.5` stored) | PASS |
| AC-R02 | Both semesters required | `configuration._plan_subjects` (create and edit); `configHelpers.planGaps`; Create/Save disabled with the missing semester named; preflight `curriculum_plans_missing_a_semester` | cfg `test_ac_r02_every_plan_needs_both_semesters`, `test_invalid_entries_roll_back_the_whole_curriculum`; fe `AC-R02 and AC-R04…`; br `curriculum: …`; live `admin` (button disabled + message, direct API refused) | PASS |
| AC-R03 | Complete missing-offering generation | `configuration._generation_state`, `generation_preview` (status per row, counts, `complete`), `generate_offerings` (exact missing set under lock, `incomplete_batch`, `offering_exists`); `OfferingTools.Generator` (no checkboxes), `IndividualOffering`, `MisCodeDialog` | cfg `test_ac_r03_generation_covers_exactly_the_missing_prescribed_set`, `test_ac_r03_stale_preview_and_retired_subjects_refuse_the_batch`, `test_any_invalid_row_refuses_the_whole_batch`, `test_applicability_and_no_version_mixing`, concurrency `test_concurrent_generation_with_the_same_mis_code_creates_one_batch`; onb `test_incomplete_configuration…`; br partial-generation test; live `admin` (complete section, individual + missing-only, client subset refused, duplicates refused) | PASS |
| AC-R04 | Safe MIS validation; provisional policy | `configuration.parse_mis_code` (no case change; outer spaces removed), batch duplicate check case-insensitive, `_MIS` and frontend patterns accept lower case; collation `utf8mb4_unicode_ci` | cfg `test_ac_r04_mis_codes_are_kept_as_entered_and_compared_case_insensitively` (leading zeros, case, whitespace, duplicates, reuse across semesters, collation); live `admin` (`010021` kept) | PASS (technical). Institutional format and uniqueness scope: **BLOCKED** pending owner confirmation |
| AC-R05 | No orphaned unresolved signatories | `teaching._guard_requirements` in `assign_instructor`, `assign_offerings`, `end_assignment`; `clearance.services.unresolved_instructor_requirements` (row locks; every non-Signed status); `offering_payload.unresolved_requirements`; `PendingRequirementsBlock` | onb `test_reassignment_after_finalization_never_orphans_a_pending_requirement`, `test_assignment_changes_that_keep_the_signatory_or_touch_other_offerings_are_allowed`; ins `test_reassignment_never_strands_a_pending_requirement`, `test_hdac_role_context_deny_and_switches`; onbc `test_finalization_racing_instructor_reassignment`, `test_signing_racing_reassignment_never_corrupts_the_decision`; cfg teaching and authorization tests; br reassignment-guard test; live `instructor` + `reassign` | PASS (fail-closed guard). Audited responsibility transfer: not available in the clearance model (governance item) |
| AC-R06 | Accurate academic readiness | `apps/academic/readiness.py` (`academic_readiness`), route `readiness/`; `OfferingTools.ReadinessPanel` | rdy (5 tests: complete, every gap, retired/inactive, activation policy unchanged + incomplete section still blocks onboarding, authorization/Deny/HTTP); fe `AC-R06…`; br readiness test; live `admin` (before/after activation) | PASS |

## Acceptance criteria by finding

**AC-R01** 1–20: numeric inputs (br, live); integers and decimals accepted (cfg, live `1.5`); lecture-only,
laboratory-only and neither accepted (cfg, br, live); both refused in UI, API and DB (cfg, br, live); mutual disabling
and clearing (fe, br, live); zero is a value (cfg, fe); empty → NULL (cfg, br, live); invalid, negative, out-of-range
and excess precision refused (cfg, fe, br, live); stored values preserved (cfg `UNIT 9`, br edit dialog shows `3.0`);
creation and editing share the checks (fe, br); partial updates cannot bypass exclusivity (cfg); DB constraints
effective (cfg IntegrityError checks); dropdowns and expectations removed (fe CHANGED EXPECTATION, br). **PASS**.

**AC-R02**: both populated accepted; either or both empty refused, also by direct API (cfg, live); nothing partial (cfg);
other year-level plans unchanged (cfg); historical plans protected and one-semester legacy plans kept (cfg
`test_referenced_curricula_are_protected…`, `test_ac_r02…`). **PASS**.

**AC-R03** 1–12: new section (cfg, live 1A/1C); partially configured section (cfg, br, live 1B); existing unchanged (cfg,
br, live); client subset refused (cfg, live); no duplicates (cfg, live); missing MIS refused (cfg, br); invalid row rolls
back (cfg); incompatible version refused (cfg); concurrent generation (cfg concurrency); individual creation (cfg, br,
live); incomplete Regular configuration blocks onboarding (onb, live `students`); legacy offerings without MIS codes
identifiable and correctable (cfg, br "Enter MIS code"). **PASS**.

**AC-R04**: leading zeros, consistent frontend/backend patterns, whitespace, case and collation, duplicates in one
semester, reuse across semesters, missing code prevents onboarding, no fabricated codes (cfg, fe, onb, live). **PASS**
for the technical behaviour; the institutional policy remains unconfirmed.

**AC-R05** 1–15: reassignment before onboarding (onb, cfg); after onboarding no orphan (onb, ins, live); reconciliation
"where supported": not supported, so refusal (onb, live); signed decisions unchanged (onb, ins, live); historical
(closed-semester) assignments cannot change at all (cfg `test_closed_periods_keep_their_teaching_history`); revocation
refused (onb, live); new onboarding uses the new instructor (onb); former instructor loses access, replacement gains it
(ins, live); unauthorized reassignment refused and Deny effective (cfg authorization tests, ins); concurrent
reassignment/onboarding and signing/reassignment serialize (onbc); failure rolls back the whole change (cfg
`test_authorization_is_rechecked_under_lock_and_failures_roll_back`; the guard raises before any write). **PASS**.

**AC-R06**: complete section Ready; missing curriculum, offerings, MIS codes, instructors and ineligible instructors
identified; retired/inactive records do not count; counts per offering; activation eligibility separate; activation
policy unchanged; incomplete section onboarding blocked; lifecycle protections intact (rdy, `test_wf1101_*`, live).
**PASS**.

## Real-stack verification (spec §16)

`live` phases `admin`, `students`, `instructor`, `reassign`, `next-semester` on a disposable database, with database
checks between phases. School Admin: courses (create + edit), subjects (numeric inputs, decimals, invalid values),
sections, curriculum (empty semester refused), complete and missing-only generation, sample MIS codes, multi-offering
assignments, readiness, semester fee (existing UI), dates and activation (existing UI). Students: Regular, Irregular
(two sections, remove/replace), incomplete section, previous uncleared semester. Instructor: own offerings and
students, unrelated offering 404, reassignment refused then allowed after signing, former/replacement access.
Failures: invalid units, both units, empty semester, subset batch, incomplete Regular configuration, missing
instructor, stale fee revision, previous uncleared semester, unauthorized API (403), duplicate submission, injected
transaction failure (rolled back). **PASS**. Results: real-stack acceptance `backend/scripts/verify_academic_onboarding_live.py` (real Django live server, real Vite, headless Edge, disposable `test_ctug_registration_5f7be201659bf27b`): 1 test, 5 browser phases, OK, exit 0; 27 screenshots in `docs/testing/evidence/2026-11-30-academic-corrections/real-stack/`.

## Not run, blocked or awaiting a decision

| Item | Status | Reason |
| --- | --- | --- |
| Institutional MIS-code format and uniqueness scope | BLOCKED | Owner confirmation required; implementation is provisional |
| Audited transfer of a pending clearance requirement to another instructor | BLOCKED | No governed WF-06 mechanism exists; the guard fails closed instead |
| Reconciling the one-semester legacy plan in `ctug_workspace` (curriculum 1, year 1) | NOT RUN | Requires the School Admin and the 0005 migration first |
| Applying academic.0005/0006 to `ctug_workspace` | NOT RUN | Not authorized |
| Human Approval of WF-05.05 / WF-11.01 | NOT GIVEN | Checklist boxes unchanged |
