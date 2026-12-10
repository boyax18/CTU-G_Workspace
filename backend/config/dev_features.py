"""Central development feature registry for Start-CTUG-LAN.ps1 (development only).

The launcher never names a workflow, flag or route. It asks
``backend/scripts/ctug_dev_preflight.py`` for the environment of a launch mode,
and this registry is the one place a finished feature is declared. Both modes use
the normal development database configured in backend/.env (``ctug_workspace``)
and EXISTING settings profiles; nothing here creates data, grants permissions,
mounts routes or relaxes a gate:

* ``lan``   - config.settings + the existing Option A HTTP LAN gate for the detected
  private address (Django on loopback behind Vite, role context, protected writers
  refused). Only the routes of config.urls exist in this mode.
* ``local`` - the existing loopback-only decision profile
  config.review_decision_local_settings (its own acknowledgment, LoopbackOnly
  middleware, decision routes, locmem mail) at http://127.0.0.1:5173.

A feature is available in a mode when it is registered here, approved for that
mode, its dependencies are available and its prerequisites pass. Exact effective
permissions, the active Admin assignment, Active Role scope, services and
CSRF/session checks remain enforced by Django on every request. Registered
features that are not approved for a mode get their frontend flags set to "0".

Finishing a future module = add one ``Feature`` (backend env gate, frontend build
flags, modes). No launcher change is needed.

Database prerequisites (R1, owner-authorized 3 Dec 2026): a feature may name
read-only database checks (``database_prerequisites``; migrations, catalogue
definitions, role bindings, provisioning receipts and the owner's local-development
authorization) that apps.access_control.activation_readiness evaluates after Django
setup. They are FAIL-CLOSED: unless the preflight supplies a result for every named
check and every result is empty (ready), the feature is blocked, none of its backend
environment is set and its frontend flags are "0", with the reasons in the report.
"""

import base64
import binascii
import os
from dataclasses import dataclass, field
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path

LAN, LOCAL = "lan", "local"
MODES = frozenset({LAN, LOCAL})
FRONTEND_PORT = 5173
BACKEND_TARGET = "http://127.0.0.1:8000"
LAN_ACK = "LAN_HTTP_SYNTHETIC_ONLY_WF0301_A"  # existing Option A acknowledgment (config/lan_role_context.py)

SETTINGS_MODULES = {LAN: "config.settings", LOCAL: "config.review_decision_local_settings"}


@dataclass(frozen=True)
class Feature:
    key: str
    workflow: str
    title: str
    modes: frozenset = frozenset()          # empty = registered but not approved
    backend_env: dict = field(default_factory=dict)
    frontend_flags: tuple = ()
    requires: tuple = ()
    prerequisites: tuple = ()
    # Background commands (manage.py arguments) the launcher runs while this feature is available.
    workers: tuple = ()
    note: str = ""
    # Read-only database checks (apps.access_control.activation_readiness.CHECKS); fail-closed, see above.
    database_prerequisites: tuple = ()


FEATURES = (
    Feature("wf02.applicant_reviews", "WF-02.01/02.02", "Pending Applicants and Applicant Details",
            modes=frozenset({LAN, LOCAL}),
            backend_env={"WORKSPACE_REGISTRATION_REVIEW_LIST_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_REGISTRATION_REVIEW_LIST_ENABLED",)),
    Feature("wf02.account_directory", "WF-02.05 (read)", "Account Directory, account details and history",
            modes=frozenset({LAN, LOCAL}),
            backend_env={"WORKSPACE_ACCOUNT_DIRECTORY_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_ACCOUNT_DIRECTORY_ENABLED",)),
    Feature("wf02.applicant_decisions", "WF-02.03/02.04", "Approve / Reject applicant (durable encrypted outbox)",
            modes=frozenset({LOCAL}),
            frontend_flags=("VITE_WORKSPACE_REGISTRATION_APPROVAL_ENABLED",
                            "VITE_WORKSPACE_REGISTRATION_REJECTION_ENABLED"),
            prerequisites=("outbox_key",),
            note="Decision routes exist only in the loopback decision profile (.\\Start-CTUG-LAN.ps1 -Local)."),
    Feature("wf02.bulk_decisions", "WF-02.03/02.04", "Bulk Approve / Bulk Reject (1-20 applicants)",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_BULK_REGISTRATION_REVIEW_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_BULK_REGISTRATION_REVIEW_ENABLED",),
            requires=("wf02.applicant_decisions",),
            note="Decision routes exist only in the loopback decision profile (.\\Start-CTUG-LAN.ps1 -Local)."),
    Feature("wf01-02.email_delivery", "WF-01/WF-02", "Email delivery: registration OTP, password recovery, decision notifications",
            modes=frozenset({LOCAL}),
            prerequisites=("local_email_opt_in",),
            workers=(("manage.py", "process_registration_outbox", "--deliver", "--watch", "15"),),
            note="Optional: set WORKSPACE_LOCAL_EMAIL_DELIVERY=1, WORKSPACE_OUTBOX_WORKER_ENABLED=1 and "
                 "WORKSPACE_OUTBOX_SMTP_DELIVERY_APPROVED=1 once in backend/.env (Gmail SMTP must be configured)."),
    # Registered, not approved for any launcher mode (protected; separately gated).
    Feature("wf02.account_status_changes", "WF-02.05 (write)", "Suspend / Activate accounts",
            frontend_flags=("VITE_WORKSPACE_ACCOUNT_STATUS_ENABLED",),
            note="Protected status writes stay in the separately acknowledged local-review profile."),
    Feature("wf03.access_governance", "WF-03.01-03.06", "Role assignment, permissions, grants, restrictions, inspector, audit",
            frontend_flags=("VITE_WORKSPACE_APPOINTMENT_MANAGEMENT_ENABLED",
                            "VITE_WORKSPACE_WF0305_EFFECTIVE_ACCESS_INSPECT_ENABLED", "VITE_WORKSPACE_WF0306_AUDIT_HISTORY_ENABLED"),
            note="Appointment evidence (D-110), the effective-access inspector and the audit history keep their own "
                 "acknowledgments and the executor boundary. Ordinary roles (D-100) are part of mt03.ordinary_management_v27."),
    # MT-03 Access Control Management (owner-authorized local activation, 3 Dec 2026; loopback LOCAL mode only):
    # WF-03.01 School Admin assignment, WF-03.02 role permissions, WF-03.03/03.04 Allow and Deny overrides and the
    # MT-03 custom roles and Permission Catalogue. Requires catalogue v2.4 provisioning on ctug_workspace. Grants of
    # ordinary permissions also need a reviewed delegation policy (mt03.custom_role_delegation; until it is available
    # the server refuses them). Never LAN; the protected executor still refuses every route. R1: the launcher enables
    # it only after the read-only checks verify the migrations, the v2.4 definitions, the Technical Super Admin
    # bindings, the provisioning receipts and the owner's local-development authorization.
    Feature("mt03.access_control_management", "MT-03 / WF-03.01-03.04", "Access Control Management (five mini-features)",
            modes=frozenset({LOCAL}),
            database_prerequisites=("mt03_access_control",),
            backend_env={"CTUG_ACCESS_CONTROL_LOCAL_ROUTES_ACK": "LOCAL_MT03_WF0301_WF0304",
                         "CTUG_ROLE_ASSIGNMENT_LOCAL_ACK": "LOCAL_WF0301_D87",
                         "CTUG_WF0302_LOCAL_ACK": "LOCAL_WF0302", "CTUG_WF0302_LOCAL_MUTATION_ACK": "LOCAL_WF0302_MUTATIONS",
                         "CTUG_WF0303_LOCAL_ACK": "LOCAL_WF0303", "CTUG_WF0303_LOCAL_MUTATION_ACK": "LOCAL_WF0303_MUTATIONS",
                         "CTUG_WF0303_LOCAL_EVALUATION_ACK": "LOCAL_WF0303_EVALUATION",
                         "CTUG_WF0304_LOCAL_ACK": "LOCAL_WF0304", "CTUG_WF0304_LOCAL_MUTATION_ACK": "LOCAL_WF0304_MUTATIONS",
                         "CTUG_MT03_LOCAL_ACK": "LOCAL_MT03_CUSTOM_ROLES",
                         "CTUG_MT03_LOCAL_MUTATION_ACK": "LOCAL_MT03_CUSTOM_ROLE_MUTATIONS",
                         "CTUG_MT03_CATALOGUE_LOCAL_ACK": "LOCAL_MT03_PERMISSION_CATALOGUE"},
            frontend_flags=("VITE_WORKSPACE_ROLE_ASSIGNMENT_ENABLED", "VITE_WORKSPACE_WF0302_ROLE_PERMISSIONS_ENABLED",
                            "VITE_WORKSPACE_WF0303_ACCOUNT_GRANTS_ENABLED", "VITE_WORKSPACE_WF0304_ACCOUNT_RESTRICTIONS_ENABLED",
                            "VITE_WORKSPACE_CUSTOM_ROLES_ENABLED", "VITE_WORKSPACE_PERMISSION_CATALOGUE_ENABLED"),
            note="Needs catalogue v2.4 provisioning; permission grants also need the separately authorized delegation policy."),
    # WF-11.01 Academic Settings PHASE 1 (owner-approved 26 Nov 2026): School Admin Draft periods,
    # courses/subjects/sections and the read-only current period, approved for the loopback LOCAL mode
    # only (LAN stays unapproved). The seven Academic Settings migrations are applied to ctug_workspace
    # and phase one is provisioned by provision_academic_settings_phase1_local_dev. Every later phase
    # (lifecycle, governed writes, fees, verification, onboarding, historical correction) stays
    # registered without a mode until its own approval.
    Feature("wf11.academic_periods", "WF-11.01", "School years & semesters (Draft management only)",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_ACADEMIC_PERIODS_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_ACADEMIC_PERIODS_ENABLED",),
            note="Phase 1 (local only): Draft school years and semesters. Activation, closure, corrections and "
                 "fee setting are not available."),
    # Owner-authorized local activation (27 Nov 2026, catalogue v2.3 under the owner's local-development
    # authorization; independent review OPEN). Activation still needs an approved fee and offerings.
    Feature("wf11.academic_period_lifecycle", "WF-11.01", "Semester activation, closure, archiving and corrections",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_ACADEMIC_PERIOD_TRANSITIONS_ENABLED": "1",
                         "WORKSPACE_ACADEMIC_PERIOD_CORRECTIONS_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_ACADEMIC_PERIOD_TRANSITIONS_ENABLED",
                            "VITE_WORKSPACE_ACADEMIC_PERIOD_CORRECTIONS_ENABLED"),
            requires=("wf11.academic_periods",),
            note="Depends on the finance fee schedule, curriculum offerings, clearance and WF-05.05 onboarding."),
    # Academic configuration foundation (25 Nov 2026): registered, NOT approved for any mode. Needs
    # academic migration 0003 on ctug_workspace. Curriculum and offering writes have no approved exact
    # permission yet (proposed academic.courses.manage / academic.periods.manage mappings).
    Feature("wf11.academic_configuration", "WF-11.01 dependency", "Courses, subjects, sections, curricula, offerings",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_ACADEMIC_CONFIGURATION_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_ACADEMIC_CONFIGURATION_ENABLED",),
            note="Phase 1 (local only): courses, subjects and sections. Curriculum, offering and "
                 "teaching-assignment writes keep their own unapproved switches."),
    # Phase 2 (owner-approved 26 Nov 2026): curriculum (academic.courses.manage), offering
    # (academic.periods.manage) and instructor-assignment (clearance.teaching_assignments.manage) writes,
    # all pinned v2.2 Admin bindings; LOCAL mode only.
    Feature("wf11.academic_configuration_governed_writes", "WF-11.01 dependency",
            "Curriculum, offering and instructor-assignment writes",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_ACADEMIC_CURRICULUM_WRITES_ENABLED": "1",
                         "WORKSPACE_ACADEMIC_OFFERING_WRITES_ENABLED": "1",
                         "WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_ACADEMIC_CURRICULUM_WRITES_ENABLED",
                            "VITE_WORKSPACE_ACADEMIC_OFFERING_WRITES_ENABLED",
                            "VITE_WORKSPACE_ACADEMIC_TEACHING_ASSIGNMENTS_ENABLED"),
            requires=("wf11.academic_configuration",),
            note="Phase 2 (local only). The v2.3 definition clarifications of the two reused codes stay under independent review."),
    # Semester organizational fee: School Admin through a genuine Admin grant of finance.fee_schedule.manage
    # (catalogue v2.3, owner-authorized local activation 27 Nov 2026). No revision once any obligation exists.
    Feature("wf11.semester_fee_configuration", "WF-11.01 / WF-07.02 dependency", "Semester fee configuration (Draft)",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_SEMESTER_FEE_CONFIGURATION_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_SEMESTER_FEE_CONFIGURATION_ENABLED",),
            note="Catalogue v2.3 binds finance.fee_schedule.manage to Admin only; Treasurer cannot configure the fee."),
    Feature("wf11.semester_fee_approval", "WF-11.01 / WF-07.02 dependency", "Semester fee approval",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_SEMESTER_FEE_APPROVAL_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_SEMESTER_FEE_APPROVAL_ENABLED",),
            requires=("wf11.semester_fee_configuration",),
            note="Does not enable academic-period transitions."),
    # Read-only current academic period in the dashboard header (academic.catalogue.read): phase 1,
    # local mode only; phase one binds the code to Admin only.
    Feature("wf11.academic_catalogue", "WF-11.01 (FR-ACA-03/07)", "Current academic period (read-only)",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_ACADEMIC_CATALOGUE_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_ACADEMIC_CATALOGUE_ENABLED",),
            note="Read-only; no management or student data."),
    # WF-05.05 / WF-05.04 / WF-06.01 / WF-07.02 / WF11-D14: owner-authorized local activation (27 Nov 2026,
    # catalogue v2.3 narrow codes). Official evidence, two-Admin correction and fee rules stay enforced.
    Feature("wf05.student_onboarding", "WF-05.05", "Student Semester Onboarding (Steps 1-4, own records)",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_STUDENT_ONBOARDING_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_STUDENT_ONBOARDING_ENABLED",),
            requires=("wf11.academic_periods",),
            database_prerequisites=("cl02_clearance_requirements",),
            note="Draft steps only; finalization has its own switch."),
    Feature("wf05.student_onboarding_finalization", "WF-05.05 / WF-06.01 / WF-07.02",
            "Onboarding finalization (participation, clearance, fee obligation)",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_STUDENT_ONBOARDING_FINALIZATION_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_STUDENT_ONBOARDING_FINALIZATION_ENABLED",),
            requires=("wf05.student_onboarding", "wf11.semester_fee_configuration"),
            note="Creates real participation, clearance and fee-obligation records from the eligible Student's own "
                 "confirmation (30 Nov 2026: no post-submission verification). Needs academic.0005/0006 applied."),
    Feature("wf05.enrollment_verification", "WF-05.04 (minimum)", "In-person CTU enrollment verification and gaps",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_ENROLLMENT_VERIFICATION_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_ENROLLMENT_VERIFICATION_ENABLED",),
            requires=("wf11.academic_periods",),
            note="Exact academic.enrollment_verifications.record; in-person lane only (no CTU integration exists)."),
    Feature("wf11.historical_participation", "WF-11.01 (WF11-D14)", "Evidenced historical participation correction",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_HISTORICAL_PARTICIPATION_CORRECTION_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_HISTORICAL_PARTICIPATION_CORRECTION_ENABLED",),
            requires=("wf05.enrollment_verification", "wf11.semester_fee_configuration"),
            database_prerequisites=("cl02_clearance_requirements",),
            note="Two different School Admins; needs the original-period approved fee; never reopens the semester."),
    # Instructor read-only class lists, authorized for loopback development on 30 Nov 2026.
    Feature("wf06.instructor_class_lists", "WF-06 / WF-11 integration", "Instructor class lists (own offerings and students)",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED",),
            requires=("wf05.student_onboarding",),
            note="Requires the two stored Instructor clearance read bindings."),
    # MT-04 (owner-authorized local activation, 3 Dec 2026; LOCAL mode only). Needs migrations signatures.0001
    # and clearance.0002 and the clearance.signatures.self.manage bindings on ctug_workspace (applied in the
    # coordinated maintenance window). Clearance signing has no route until WF-06.03 and stays off.
    Feature("mt04.signatures", "MT-04 / WF-06 dependency", "My signature (draw or upload, versions, deactivate)",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_SIGNATURES_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_SIGNATURES_ENABLED",),
            database_prerequisites=("mt04_signatures",),
            note="Permission-based (clearance.signatures.self.manage); images are private to their owner."),
    # INT-05 authorizes the following WF-06/WF-07 features for the loopback launcher.
    Feature("wf06.departmental_appointments", "CL-01 / WF-06.02-06.03", "Signatory configuration",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_DEPARTMENTAL_APPOINTMENTS_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_DEPARTMENTAL_APPOINTMENTS_ENABLED",),
            database_prerequisites=("cl01_departmental_appointments",),
            note="Uses the existing signatory permission and Technical Super Admin context."),
    # Needs finance.0003 on the target database and the canonical v2.7 Treasurer bindings; no catalogue change.
    Feature("wf07.financial_overview", "FIN-01 / WF-07.01, 07.03, 07.06", "Financial overview and collection settings",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_FINANCIAL_OVERVIEW_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_FINANCIAL_OVERVIEW_ENABLED",),
            database_prerequisites=("fin_financial_operations",),
            note="Eligible Treasurer context (finance.summary.read; settings also finance.payments.record); "
                 "read-only SSG Advisor monitoring (finance.monitoring.overview.read)."),
    Feature("wf07.enrolled_students", "FIN-02 / WF-07.01, 07.02, 07.06, 07.08", "Enrolled students and fee obligations",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED",),
            requires=("wf07.financial_overview",),
            database_prerequisites=("fin_financial_operations",),
            note="Eligible Treasurer context (finance.payments.read); finalized participations and original snapshots."),
    # Needs finance.0004 and the canonical v2.7 Treasurer bindings of finance.payments.record and
    # finance.receipts.issue; no catalogue change.
    Feature("wf07.cash_payments", "FIN-03 / WF-07.03, 07.04, 07.06", "Cash payments and receipts",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_FINANCE_PAYMENTS_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_FINANCE_PAYMENTS_ENABLED",),
            requires=("wf07.enrolled_students",),
            database_prerequisites=("fin_cash_payments",),
            note="Eligible Treasurer context (finance.payments.record and finance.receipts.issue); manual receipt "
                 "numbers; receipts signed only when the Treasurer authorizes that receipt."),
    # Needs finance.0005 and the canonical v2.7 Treasurer bindings of finance.expenses.record,
    # finance.expense_images.attach and finance.ledger.read; no catalogue change.
    Feature("wf07.expenses", "FIN-04 / WF-07.05, 07.06", "Expenses and supporting evidence",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_FINANCE_EXPENSES_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_FINANCE_EXPENSES_ENABLED",),
            requires=("wf07.financial_overview",),
            database_prerequisites=("fin_expenses",),
            note="Eligible Treasurer context (finance.expenses.record; evidence also finance.expense_images.attach; "
                 "lists finance.ledger.read); no routine approval; private evidence files."),
    Feature("wf07.revenue", "FIN-05 / WF-07.06, 07.07", "Other revenue",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_FINANCE_REVENUE_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_FINANCE_REVENUE_ENABLED",),
            requires=("wf07.financial_overview",),
            database_prerequisites=("fin_revenue",),
            note="Eligible Treasurer context (finance.funds.record, with or without evidence; lists finance.ledger.read); "
                 "no routine approval; separate from fee payments and never settles an obligation."),
    # Needs finance.0007; reversals reuse the recording code of each ledger; no catalogue change.
    Feature("wf07.corrections", "FIN-06 / WF-07.03, 07.04, 07.06", "Corrections and transaction history",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_FINANCE_CORRECTIONS_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_FINANCE_CORRECTIONS_ENABLED",),
            requires=("wf07.financial_overview",),
            database_prerequisites=("fin_corrections",),
            note="Eligible Treasurer context reverses with the original recording code (payments "
                 "finance.payments.record, expenses finance.expenses.record, revenue finance.funds.record); each kind "
                 "also needs its ledger's switch; read-only redacted SSG Advisor summaries "
                 "(finance.monitoring.transactions.read). A reversal is not a cash refund."),
    # Reuses the canonical v2.7 Student bindings of finance.payments.self.read and finance.receipts.self.read;
    # no migration and no catalogue change.
    Feature("wf07.student_fees", "FIN-07 / WF-07.02, 07.04, 07.06", "My organizational fee",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_FINANCE_STUDENT_FEES_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_FINANCE_STUDENT_FEES_ENABLED",),
            requires=("wf07.cash_payments",),
            database_prerequisites=("fin_student_fees",),
            note="Selected Student context reads only its own obligations and payments (finance.payments.self.read) "
                 "and receipts (finance.receipts.self.read); read only; every period, including earlier School "
                 "Years; reversed payments shown as reversed."),
    # Reuses the canonical v2.7 bindings of reports.financial.generate (Treasurer) and
    # reports.monitoring.financial.read (SSG Advisor); no migration and no catalogue change.
    Feature("wf07.financial_reports", "FIN-08 / WF-07.06, 07.07", "Financial reports and PDF exports",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_FINANCE_REPORTS_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_FINANCE_REPORTS_ENABLED",),
            requires=("wf07.cash_payments", "wf07.expenses", "wf07.revenue", "wf07.corrections"),
            database_prerequisites=("fin_reports",),
            note="Eligible Treasurer context (reports.financial.generate with the read code of each report's "
                 "records); read-only aggregate and redacted SSG Advisor reports (reports.monitoring.financial.read "
                 "with the monitoring codes; no Student payment history). Generated on request; never finalized."),
    # CL-03 to CL-08 need signatures.0002 and the current clearance migrations. Automatic-signing consent uses
    # the canonical Student binding of
    # clearance.signatures.self.manage (owner-approved canonical default binding, 10 Dec 2026).
    Feature("wf06.my_clearance", "CL-03/CL-05 / WF-06.01, 06.02, 06.04, 06.05", "My clearance and Request clearance",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_CLEARANCE_STUDENT_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_CLEARANCE_STUDENT_ENABLED",),
            database_prerequisites=("cl_phase3_clearance",),
            note="Selected Student context: own clearance of every period (clearance.requests.self.read), combined "
                 "request and resubmission (clearance.requests.self.submit); document download and print only when "
                 "Cleared."),
    Feature("wf06.automatic_signatures", "CL-04 / WF-06.02, 06.03, WF-07.02, 07.03",
            "Automatic Student and Treasurer signatures under the signer's consent",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED",),
            requires=("mt04.signatures",),
            database_prerequisites=("cl_phase3_clearance",),
            note="Owner-granted, purpose-specific, revocable consent; Treasurer resolved by settlement_evidence; "
                 "no substitution; payments and enrollments never depend on signing."),
    Feature("wf06.clearance_reviews", "CL-06/CL-07 / WF-06.02, 06.03, 06.04, 06.05",
            "Clearance reviews and Department Chairperson final signing",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_CLEARANCE_REVIEWS_ENABLED": "1", "WORKSPACE_CLEARANCE_DECISIONS_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_CLEARANCE_REVIEWS_ENABLED",),
            requires=("mt04.signatures",),
            database_prerequisites=("cl_phase3_clearance",),
            note="clearance.requests.assigned.read; decisions clearance.subject_requests.sign or "
                 "clearance.organization_requests.sign; assignment, settlement and signature revalidated per decision."),
    Feature("wf06.clearance_monitoring", "CL-08 / WF-06.04, 06.05, WF-07.06", "Clearance monitoring",
            modes=frozenset({LOCAL}),
            backend_env={"WORKSPACE_CLEARANCE_MONITORING_ENABLED": "1"},
            frontend_flags=("VITE_WORKSPACE_CLEARANCE_MONITORING_ENABLED",),
            database_prerequisites=("cl_phase3_clearance",),
            note="clearance.progress.read (School Admin); read only; no signing authority and no signature images."),
    # Catalogue v2.5 clearance delegation (owner decision 3 Dec 2026: CUSTOM ROLES ONLY; local development only;
    # independent review OPEN). Sets the process-only marker that turns on the reviewed policy in
    # review_local_settings: the Technical Super Admin may grant or revoke exactly clearance.signatures.self.manage
    # on active custom roles; predefined role bindings and account overrides stay refused. Available only after
    # provision_access_control_v2_5_delegation_local_dev has run in an approved window and the checks pass.
    Feature("mt03.custom_role_delegation", "MT-03 / catalogue v2.5", "Signature Management delegation to custom roles",
            modes=frozenset({LOCAL}),
            backend_env={"CTUG_MT03_DELEGATION_LOCAL_ACK": "LOCAL_V25_CLEARANCE_CUSTOM_ROLES"},
            requires=("mt03.access_control_management", "mt04.signatures"),
            database_prerequisites=("v25_clearance_delegation",),
            note="Custom roles only; needs catalogue v2.5 provisioning (separate instruction)."),
    # Catalogue v2.6 per-code delegation of ordinary self-service codes (MT-03 final functional completion; LOCAL
    # only; independent review OPEN). Sets the process-only marker that switches review_local_settings to the
    # reviewed v2.6 policy: explicit academic and clearance codes, explicit predefined roles per code, custom roles,
    # Allow/Deny overrides for eligible Student/Instructor accounts. Available only after the owner approves the
    # consolidated scope, provision_access_control_v2_6_delegation_local_dev has run in an approved window and the
    # read-only v2.6 check passes; otherwise the v2.5 custom-roles-only policy stays in force.
    Feature("mt03.ordinary_delegation_v26", "MT-03 / catalogue v2.6", "Delegation of ordinary self-service permissions",
            modes=frozenset({LOCAL}),
            backend_env={"CTUG_MT03_DELEGATION_V26_LOCAL_ACK": "LOCAL_V26_ORDINARY_DELEGATION"},
            requires=("mt03.custom_role_delegation",),
            database_prerequisites=("v26_ordinary_delegation",),
            note="Needs the owner's approval of the v2.6 scope and v2.6 provisioning (approved window)."),
    # Catalogue v2.7 ordinary-permission management (owner-authorized 4 Dec 2026, "Full Technical Super Admin
    # Authority"; LOCAL only; independent review OPEN). Sets the process-only marker that makes review_local_settings
    # configure the reviewed v2.7 policy: every permission the validated catalogue classifies as ordinary is
    # manageable on every role except Technical Super Admin (own roles included) and by Allow/Deny overrides on
    # eligible accounts (the actor included); governance, blocked and unclassified permissions never are. The
    # Technical Super Admin also records Treasurer and SSG Advisor appointment decisions (D-100 simplified). Available
    # only when the read-only v2.7 check verifies the catalogue, the owner's record, the v2.6 state and the v2.7
    # provisioning (ordinary-role assignment authority, SSG Advisor role); otherwise the v2.6 policy stays in force.
    Feature("mt03.ordinary_management_v27", "MT-03 / catalogue v2.7", "Ordinary-permission management (all services)",
            modes=frozenset({LOCAL}),
            backend_env={"CTUG_MT03_ORDINARY_MANAGEMENT_V27_LOCAL_ACK": "LOCAL_V27_ORDINARY_MANAGEMENT"},
            frontend_flags=("VITE_WORKSPACE_ORDINARY_ROLE_ASSIGNMENT_ENABLED",),
            requires=("mt03.ordinary_delegation_v26",),
            database_prerequisites=("v27_ordinary_management",),
            note="Needs the owner's v2.7 authorization record and verified v2.7 provisioning (approved window)."),
)

UNVERIFIED = "database prerequisites not verified (kept off)"
# Used ONLY by the preflight to load Django settings with every candidate switch so its system checks cover them.
# Never returned to the launcher: the final environment is always computed from the verified results.
SETTINGS_CHECK_CANDIDATE = object()

# One-time, explicit opt-in for real email in -Local mode (all three, in backend/.env).
LOCAL_EMAIL_FLAGS = ("WORKSPACE_EMAIL_SMTP_ENABLED", "WORKSPACE_LOCAL_EMAIL_DELIVERY",
                     "WORKSPACE_OUTBOX_WORKER_ENABLED", "WORKSPACE_OUTBOX_SMTP_DELIVERY_APPROVED")

_PRIVATE = (IPv4Network("10.0.0.0/8"), IPv4Network("172.16.0.0/12"), IPv4Network("192.168.0.0/16"))


def validate_lan_ip(raw):
    try:
        ip = IPv4Address((raw or "").strip())
    except ValueError:
        raise ValueError("The LAN address must be an explicit IPv4 address.") from None
    if not any(ip in network for network in _PRIVATE):
        raise ValueError("The LAN address must be a private (RFC 1918) address.")
    return str(ip)


def outbox_key_ready(env):
    """Same rule as apps.accounts.outbox_crypto: a 32-byte base64 key and the AEAD library."""
    value = env.get("WORKSPACE_OUTBOX_KEK_V1_B64") or ""
    try:
        if len(base64.b64decode(value, validate=True)) != 32:
            return False
        import cryptography.hazmat.primitives.ciphers.aead  # noqa: F401
    except (ValueError, binascii.Error, ImportError):
        return False
    return True


def _prerequisite_failures(item, env):
    failures = []
    for name in item.prerequisites:
        if name == "local_email_opt_in":
            missing = [flag for flag in LOCAL_EMAIL_FLAGS if env.get(flag) != "1"]
            if missing:
                failures.append("not enabled (optional): set " + ", ".join(f"{flag}=1" for flag in missing)
                                + " once in backend/.env")
        if name == "outbox_key" and not outbox_key_ready(env):
            failures.append("no valid WORKSPACE_OUTBOX_KEK_V1_B64 in backend/.env or the environment "
                            "(decisions stay fail-closed)")
    return failures


def database_prerequisite_names(mode):
    """The read-only database checks the features approved for ``mode`` declare, in registry order."""
    names = []
    for item in FEATURES:
        if mode in item.modes:
            names += [name for name in item.database_prerequisites if name not in names]
    return tuple(names)


def _database_failures(item, database):
    """Fail closed: a missing, malformed or non-empty result blocks the feature."""
    if not item.database_prerequisites or database is SETTINGS_CHECK_CANDIDATE:
        return []
    if database is None:
        return [UNVERIFIED]
    failures = []
    for name in item.database_prerequisites:
        result = database.get(name) if isinstance(database, dict) else None
        if type(result) not in (list, tuple) or any(type(reason) is not str or not reason for reason in result):
            failures.append(f"{name}: {UNVERIFIED}")
        else:
            failures += [f"{name}: {reason}" for reason in result]
    return failures


def mode_environment(mode, *, lan_ip=None, env=None, database=None):
    """Return {settings_module, backend_env, frontend_env, frontend_args, url, features}.

    ``database`` maps each database prerequisite name to its failure reasons (an empty list means ready), as
    apps.access_control.activation_readiness.evaluate() returns it. None (the default) means not verified: every
    feature with database prerequisites is blocked.
    """
    if mode not in MODES:
        raise ValueError(f"Unknown launch mode {mode!r}.")
    env = dict(os.environ if env is None else env)
    backend = {
        "DJANGO_SETTINGS_MODULE": SETTINGS_MODULES[mode],
        # Exactly one role-context opt-in per mode; the others are cleared so a
        # stale value in backend/.env cannot combine with it.
        "CTUG_ROLE_CONTEXT_NORMAL_DEV_ACK": "",
        "CTUG_ROLE_CONTEXT_HTTPS_LAN_DEV_ACK": "",
        "CTUG_ROLE_CONTEXT_LAN_DEV_IP": "",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUNBUFFERED": "1",
    }
    frontend = {"CTUG_API_TARGET": BACKEND_TARGET}
    if mode == LAN:
        ip = validate_lan_ip(lan_ip)
        origin = f"http://{ip}:{FRONTEND_PORT}"
        backend.update({
            "CTUG_ROLE_CONTEXT_LAN_DEV_ACK": LAN_ACK,
            "CTUG_ROLE_CONTEXT_LAN_DEV_IPS": ip,
            "WORKSPACE_ALLOWED_HOSTS": f"localhost,127.0.0.1,[::1],{ip}",
            "WORKSPACE_CSRF_TRUSTED_ORIGINS": f"http://localhost:{FRONTEND_PORT},http://127.0.0.1:{FRONTEND_PORT},{origin}",
            "WORKSPACE_PUBLIC_BASE_URL": origin,
        })
        frontend.update({"CTUG_ROLE_CONTEXT_LAN_DEV_ACK": LAN_ACK, "CTUG_ROLE_CONTEXT_LAN_DEV_IPS": ip})
        frontend_args = ["scripts/wf03_optiona_multi_vite.mjs"]
        url = origin
    else:
        backend.update({
            "CTUG_ROLE_CONTEXT_LAN_DEV_ACK": "",
            "CTUG_ROLE_CONTEXT_LAN_DEV_IPS": "",
            "CTUG_REVIEW_LOCAL_ACK": "LOCAL_REVIEW_ONLY",          # existing loopback decision profile
            "CTUG_ROLE_CONTEXT_LOCAL_ACK": "LOCAL_WF0301_D113",    # existing local role-context opt-in
            "WORKSPACE_ALLOWED_HOSTS": "localhost,127.0.0.1,[::1]",
            "WORKSPACE_CSRF_TRUSTED_ORIGINS": f"http://localhost:{FRONTEND_PORT},http://127.0.0.1:{FRONTEND_PORT}",
        })
        frontend_args = ["node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", str(FRONTEND_PORT),
                         "--strictPort"]
        url = f"http://127.0.0.1:{FRONTEND_PORT}"

    merged = {**env, **backend}
    available, report = set(), []
    for item in FEATURES:  # FEATURES are ordered so requirements come first
        if mode not in item.modes:
            report.append({"key": item.key, "title": item.title, "status": "not-in-mode", "reasons": [item.note] if item.note else []})
            continue
        reasons = _prerequisite_failures(item, merged)
        reasons += [f"requires {req}" for req in item.requires if req not in available]
        reasons += _database_failures(item, database)
        if not reasons:
            available.add(item.key)
            backend.update(item.backend_env)
        optional_off = bool(reasons) and "local_email_opt_in" in item.prerequisites and all(
            reason.startswith("not enabled (optional)") for reason in reasons)
        status = "available" if not reasons else "optional" if optional_off else "blocked"
        report.append({"key": item.key, "title": item.title, "status": status, "reasons": reasons})
    for item in FEATURES:
        for flag in item.frontend_flags:
            frontend[flag] = "1" if item.key in available else "0"
    workers = [list(command) for item in FEATURES if item.key in available for command in item.workers]
    return {"mode": mode, "settings_module": SETTINGS_MODULES[mode], "backend_env": backend,
            "frontend_env": frontend, "frontend_args": frontend_args, "url": url, "features": report,
            "workers": workers}


def dotenv_environment(backend_dir):
    """backend/.env values overlaid by the real process environment (process wins, like Django)."""
    from dotenv import dotenv_values
    path = Path(backend_dir) / ".env"
    values = {k: v for k, v in (dotenv_values(path) if path.exists() else {}).items() if v is not None}
    values.update(os.environ)
    return values
