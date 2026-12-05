# Django Superuser restoration completion report

## Status

Implemented and verified on 5 December 2026. Django staff superusers can administer the 42 implemented Workspace models through Django Admin, subject to the integrity and evidence rules below.

The implementation starts from the completed Bootstrap commit `bbb6dc43cb0cb3cd1d65b7d5d6e01a1aa2268031`.

- Final implementation commit on `ronald` is `ee2e8390bbb309871108d6adf27c9ff4834e9f62`.
- Find the commit containing this report with `git log -1 --format=%H -- docs/reports/DJANGO_SUPERUSER_RESTORATION_COMPLETION_REPORT.md`. Its own SHA is assigned after Git commits this file.
- The owner's `ctug_workspace` database received no test writes. All test writes, migration rehearsals, bootstrap runs and seed runs used fresh disposable MySQL databases.

## Authority and removed restrictions

The original read-only mixin disabled add, change, delete and actions for Accounts, Profiles and access-control configuration. SA-01 removed that mixin, the obsolete model-specific overrides, and the standalone installer for the superseded read-only policy. Django's ModelAdmin handlers now use its standard model permission format. An active framework superuser receives those permissions, and the Admin site requires authentication and staff status. Workspace permission codes continue to use the existing HDAC evaluator. The Admin site retains CSRF checks and Django authentication.

Django Admin uses Django's password creation and change forms with the existing password validators. The account form shows a password-change link. It omits passwords, hashes, recovery tokens and the session-revocation counter. Password resets clear outstanding password recovery state and end existing sessions. Approval and active-status changes are attributed. The profile and assignment administration pages have searchable related-object selectors.

The Accounts list includes **Assign Admin**, **Revoke Admin**, **Assign Technical Super Admin**, and **Revoke Technical Super Admin**. An active, approved Instructor retains Instructor through elevation. Technical Super Admin adds Admin when needed. Revoking Technical Super Admin keeps Instructor and Admin. Removing Instructor or Admin while the dependent elevation is held is refused. The Admin assignment form also handles Student, Instructor, Treasurer, SSG Advisor and custom roles. Each assignment change records the operator and advances the target's session-revocation counter in the same transaction. The original CLI retains its own operator, catalogue and last-holder checks.

## Registered models and CRUD

C, R, U and D indicate create, read, update and delete through Django Admin. A conditional capability lists the route and the applicable data-integrity rule. The regression checked the registration and changelist of all 42 models and opened each supported add form. The test evidence below identifies the workflows exercised with actual writes.

| Application | Model | C | R | U | D |
| --- | --- | --- | --- | --- | --- |
| Accounts | Account | Yes | Yes | Details, approval, active status, framework flags and password | Eligible accounts |
| Accounts | UserProfile | Yes | Yes | Yes | Yes |
| Accounts | StudentRegistrationStage | Workflow generated | Metadata | Challenge workflow | Retention workflow |
| Accounts | RegistrationNotificationOutbox | Workflow generated | Metadata | Delivery worker | Retention workflow |
| Accounts | SecurityMailOutbox | Workflow generated | Metadata | Delivery worker | Account and delivery lifecycle |
| Accounts | AccountEmailVerification | Workflow generated | Metadata | Challenge workflow | Challenge lifecycle |
| Access Control | Role | Yes | Yes | Yes, with elevation consistency | Unreferenced roles |
| Access Control | AccountRole | Yes | Yes | Yes, audited reassignment | Yes, audited revocation |
| Access Control | Service | Yes | Yes | Yes | Unreferenced services |
| Access Control | Permission | Yes | Yes | Yes | Unreferenced definitions |
| Access Control | RolePermission | Yes | Yes | Yes | Eligible mappings |
| Access Control | AccountPermission | Yes | Yes | Yes | Eligible overrides |
| Access Control | AccountPermissionRoleScope | Yes, for Grants | Yes | Scoped role | Yes |
| Access Control | AccessAuditLog | Audit writer | Metadata | Immutable | Retained |
| Access Control | OrdinaryAppointment | Yes | Yes | Draft edits and attributed status transitions | Submitted records |
| Academic | SchoolYear | Yes, with two semesters | Yes | Renumber unused draft years within date constraints | Unused draft year and its semesters |
| Academic | Semester | With its School Year | Yes | Valid dates and lifecycle transitions | With its unused draft School Year |
| Academic | AcademicPeriodAuditLog | Audit writer | Yes | Immutable | Retained |
| Academic | Course | Yes | Yes | Yes, referenced codes retained | Unreferenced courses |
| Academic | Subject | Yes | Yes | Yes, referenced definitions retained | Unreferenced subjects |
| Academic | Section | Yes | Yes | Yes, referenced identity retained | Unreferenced sections |
| Academic | CurriculumVersion | Yes | Yes | Lifecycle and editable unreferenced plans | Unreferenced versions |
| Academic | CurriculumSubject | Yes | Yes | Unused curriculum entries | Unreferenced entries |
| Academic | SubjectOffering | Yes | Yes | Eligible class configuration and MIS code | Unreferenced offerings |
| Academic | TeachingAssignment | Yes | Yes | End an active assignment, retaining its history | Active assignments with no dependent evidence |
| Academic | AcademicConfigurationAuditLog | Audit writer | Yes | Immutable | Retained |
| Academic | EnrollmentEvidence | Yes, attributable in-person verification | Yes | Eligible corrections and revocation | Unused verified evidence |
| Academic | EnrollmentEvidenceSubject | Yes | Yes | While the evidence is unused and verified | While the evidence is unused and verified |
| Academic | EnrollmentGapException | Yes | Yes | Eligible corrections and revocation | Eligible verified gaps |
| Academic | SemesterOnboarding | Draft | Yes | Draft settings | Eligible drafts |
| Academic | SemesterOnboardingSubject | For drafts | Yes | For drafts | For drafts |
| Academic | SemesterParticipation | Finalization or evidenced correction | Yes | Finalized evidence | Retained |
| Academic | ParticipationSubject | Finalization or evidenced correction | Yes | Finalized evidence | Retained |
| Finance | SemesterFeeSchedule | For open semesters | Yes | Empty schedule can move to another open semester | Eligible empty schedules |
| Finance | SemesterFeeRevision | Draft | Yes | Draft edits, approval and withdrawal actions | Eligible drafts |
| Finance | FinanceAuditLog | Audit writer | Yes | Immutable | Retained |
| Finance | FeeObligation | Assessment during finalization | Yes | Assessed amount and provenance retained | Retained |
| Clearance | SemesterClearance | Generate for existing participation | Yes | Derived from participation and signing | Eligible uncleared records without dependents |
| Clearance | ClearanceRequirement | Pending | Yes | Pending requirements | Eligible pending requirements |
| Clearance | RequirementSignoff | Signing workflow | Yes | Immutable | Retained |
| Signatures | Signature | Validated, attributed PNG upload | Metadata | Replace by adding a version or deactivate current version | Versions retained |
| Signatures | SignatureAuditLog | Audit writer | Yes | Immutable | Retained |

Announcements, Notifications, Reports, Group Rating and Support have installed application shells with no Django models of their own. The implemented registration and security notification outboxes belong to Accounts and are registered there. Django's existing Group registration remains available.

## Bootstrap and database integrity

- Fresh MySQL 8.4.13 migrations succeeded. Django bootstrap and the existing SQL seed produced the same canonical records and totals of **6 roles, 10 services, 99 permissions and 112 mappings**. Reconciliation and repeat runs preserved custom roles and inactive catalogue records.
- The CLI rehearsal created a framework superuser, ran `bootstrap_workspace_admin --apply`, provisioned the local features, listed an eligible Instructor, and initialized Technical Super Admin. The regenerated seed matched the committed seed byte-for-byte. The regression also exercised the protected `configure_workspace_roles` path, including rollback and revocation.
- The Admin HTTP tests exercised CRUD and bulk deletion without a Workspace assignment or grant, an Explicit Deny with selected-role enforcement enabled, approval and activation changes, secure password creation and reset, creation of a second framework administrator, permission definitions and grants, scoped overrides, assignment and revocation of both elevated roles, preservation of Instructor, and session invalidation. Ordinary users and staff without superuser status could not enter Django Admin.
- The regression exercised selected-role enforcement, Explicit Deny precedence, custom roles, protected Workspace role operations, CSRF, password hashing, unique constraints, foreign-key enforcement and transaction rollback. It also exercised preserved enrollment history, assessed fee-rate rules, and the binding of a signoff to its original signature version.
- The read-only development inspection found 113 foreign keys and no triggers or Django database routers. The development catalogue currently contains 7 role rows, 5 service rows, 30 permission rows and 39 mapping rows. These are counts of the owner's existing records. The canonical source and the existing database were left intact.
- Existing database privileges and protected-writer fences remain effective. This work adds no database credential, migration, global SQL-constraint change, new API authorization path, launcher change or production activation. Existing historical references can prevent hard deletion of an otherwise editable record.
- A signature upload associates a validated PNG with the selected account and records the operator. Stored versions and signoffs keep their original bytes and attribution. Signing and clearance completion still require genuine workflow evidence. A Treasurer or SSG Advisor assignment still depends on the existing Workspace appointment checks where those checks are enabled.

## Executed verification

The commands below ran in PowerShell from `backend/`. The local
`.local/sa01_manage.py` helper loaded the existing database connection settings,
cleared the three local/LAN role-context acknowledgments for the test process
and passed `--settings=config.test_settings`. The isolated runner created and
destroyed its named temporary MySQL database for each run. The test logs are in
the ignored `.local/` directory.

| Run | Passed | Assertion failures | Errors | Skipped | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial focused run | 45 | 1 | 0 | 0 | 46 |
| Initial regression | 463 | 1 | 1 | 0 | 465 |
| Corrected regression | 486 | 0 | 0 | 0 | 486 |
| Academic and clearance follow-up | 67 | 0 | 0 | 0 | 67 |
| Final Django Admin verification | 21 | 0 | 0 | 0 | 21 |

The initial runs exposed a draft School Year deletion issue in the Admin
confirmation path. The corrected regression and follow-ups passed that test.
The first regression invocation also used an incorrect custom-role test module
name. The corrected invocation ran the repository's access-control management
and framework governance suites. The follow-up runs covered the final academic
validation, clearance maintenance, and password-reset transaction changes.

```powershell
.\.venv\Scripts\python.exe ..\.local\sa01_manage.py test apps.accounts.test_framework_admin apps.accounts.test_superuser_integration apps.accounts.tests apps.access_control.test_bootstrap_workspace --noinput -v 2
.\.venv\Scripts\python.exe ..\.local\sa01_manage.py test apps.accounts.test_framework_admin apps.accounts.test_superuser_integration apps.accounts.test_admin_bootstrap apps.accounts.test_password_policy apps.accounts.test_session_security apps.accounts.test_session_auth apps.accounts.tests apps.access_control.test_bootstrap_workspace apps.access_control.test_permissions apps.access_control.test_mutations apps.access_control.test_wf0301_role_assignment apps.access_control.test_wf0301_sr1_session_revocation apps.access_control.test_wf0301_d93_development_gate apps.access_control.test_wf0301_d113_role_context apps.access_control.test_wf0301_d114_role_eligibility apps.access_control.test_mt03_custom_roles apps.academic.test_wf1101_http apps.academic.test_academic_configuration apps.academic.test_enrollment_history apps.finance.test_semester_fees apps.signatures.test_mt04_signatures config.test_dev_features config.test_wf0301_lan_dev_gate config.test_wf0301_https_lan_gate --noinput -v 2
.\.venv\Scripts\python.exe ..\.local\sa01_manage.py test apps.accounts.test_framework_admin apps.accounts.test_superuser_integration apps.accounts.test_admin_bootstrap apps.accounts.test_password_policy apps.accounts.test_session_security apps.accounts.test_session_auth apps.accounts.tests apps.access_control.test_bootstrap_workspace apps.access_control.test_permissions apps.access_control.test_mutations apps.access_control.test_wf0301_role_assignment apps.access_control.test_wf0301_sr1_session_revocation apps.access_control.test_wf0301_d93_development_gate apps.access_control.test_wf0301_d113_role_context apps.access_control.test_wf0301_d114_role_eligibility apps.access_control.test_mt03_access_control_management apps.access_control.test_mt03_framework_governance apps.academic.test_wf1101_http apps.academic.test_academic_configuration apps.academic.test_enrollment_history apps.finance.test_semester_fees apps.signatures.test_mt04_signatures config.test_dev_features config.test_wf0301_lan_dev_gate config.test_wf0301_https_lan_gate --noinput -v 2
.\.venv\Scripts\python.exe ..\.local\sa01_manage.py test apps.accounts.test_framework_admin apps.signatures.test_mt04_signatures.ClearanceSigningTests apps.academic.test_academic_configuration --noinput -v 2
.\.venv\Scripts\python.exe ..\.local\sa01_manage.py test apps.accounts.test_framework_admin apps.accounts.test_superuser_integration apps.signatures.test_mt04_signatures.ClearanceSigningTests --noinput -v 2
.\.venv\Scripts\python.exe ..\.local\sa01_manage.py shell -c "exec(open('../.local/sa01_cli_smoke.py', encoding='utf-8-sig').read())"
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py showmigrations --plan | Select-String '^\[ \]'
```

The CLI smoke command ran twice. The final run passed all five checkpoints,
including the actual `configure_workspace_roles` grant and revoke commands.
The smoke helper ran Django management commands against the disposable database,
supplied synthetic answers at the interactive prompts and compared the generated
seed in a temporary directory. Django's system check passed, the model graph had
no migration changes, and the read-only migration listing found no unapplied
development migrations.


## Files

### Created

- `backend/apps/access_control/admin_roles.py`
- `backend/apps/accounts/test_framework_admin.py`
- `backend/apps/signatures/admin.py`
- `backend/config/admin.py`
- `backend/config/admin_apps.py`
- `backend/config/admin_models.py`
- `docs/reports/DJANGO_SUPERUSER_RESTORATION_COMPLETION_REPORT.md`

### Modified

- `README.md`
- `backend/apps/academic/admin.py`
- `backend/apps/academic/models.py`
- `backend/apps/academic/test_wf1101_http.py`
- `backend/apps/access_control/admin.py`
- `backend/apps/access_control/framework_roles.py`
- `backend/apps/access_control/models.py`
- `backend/apps/access_control/role_management.py`
- `backend/apps/access_control/test_wf0301_sr1_session_revocation.py`
- `backend/apps/accounts/admin.py`
- `backend/apps/accounts/models.py`
- `backend/apps/accounts/test_superuser_integration.py`
- `backend/apps/accounts/tests.py`
- `backend/apps/clearance/admin.py`
- `backend/apps/clearance/models.py`
- `backend/apps/finance/admin.py`
- `backend/apps/finance/fees.py`
- `backend/apps/finance/models.py`
- `backend/apps/signatures/models.py`
- `backend/apps/signatures/services.py`
- `backend/apps/signatures/test_mt04_signatures.py`
- `backend/config/settings.py`
- `docs/api/API_CONTRACT_VERIFICATION_DRAFT.md`
- `docs/decisions/ADR-004-django-superuser-role-authority-amendment.md`
- `docs/decisions/DOCUMENTATION_DECISION_REGISTER_DRAFT.md`
- `docs/security/ACCESS_CONTROL_GATES.md`
- `docs/setup/DEVELOPMENT_SETUP.md`
- `docs/use_case_upecification/CTU-G_Workspace_Use_Case_Specification_v0.4.1.md`
- `docs/workflows/CTU-G_Workspace_System_Workflow_Catalogue.md`

### Removed

- `backend/apps/accounts/framework_admin_readonly.py`
- `backend/apps/accounts/test_framework_admin_readonly.py`
- `install_superuser_admin.py`
