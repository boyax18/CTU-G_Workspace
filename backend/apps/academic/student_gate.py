"""WF-05.05 / WF11-D17 Student dashboard boundary: route classification and the current-semester gate.

Every API route is classified here (``ROUTE_POLICY``, by URL name; staff routes by prefix) and the
test suite refuses an unclassified route, so a new Student-reachable operation cannot silently skip
the decision. Classes:

* ``semester_dependent`` - needs the Student's finalized participation in the Active semester. The
  operation raises ``OnboardingRequired`` (HTTP 409 ``onboarding_required`` with the server's
  ``state`` and ``route``) until then. Today: the current-semester record (``my-semester``).
* ``onboarding`` - the onboarding flow itself (status, steps, review, finalization).
* ``historical`` - the Student's own historical clearance and fee resolution; never gated.
* ``enrollment_history`` - MT-01: the Student's own finalized enrollment records by School Year. Readable
  once the CURRENT Active semester is finalized, or while no semester is Active; otherwise
  ``OnboardingRequired`` (the School Year history stays hidden until Enrollment Verification completes).
* ``period`` - the read-only current academic period; never gated.
* ``account`` - sign-in, session, logout, role context, password, email verification and
  registration; never gated (WF11-D17 keeps account, help and logout available).
* ``staff`` - School Admin and governance operations, not reachable by a Student context.
* ``instructor`` - an Instructor's own current offerings and enrolled students (selected Instructor
  context); never reachable by a Student context and never gated by Student onboarding.

The clearance appointment routes are staff operations with their own Technical Super Admin
authorization. The WF-07 financial operation routes are staff operations that require the selected,
eligible Treasurer context (SSG Advisor for read-only monitoring); a Student context of a Treasurer
account never reaches them. The FIN-07 ``my-fees`` routes are the Student's own historical fee record. The announcements, notifications, group_rating, support and reports apps expose
no routes as of the 26 Nov 2026 inspection. Non-Student role
contexts of a multi-role account are never gated: Student-context authorization decides first.
"""

from .onboarding import (  # re-exported for semester-dependent operations
    OnboardingRequired, active_semester, dashboard_route, require_completed, state_for,
)

SEMESTER_DEPENDENT, ONBOARDING, HISTORICAL, PERIOD, ACCOUNT, STAFF, INSTRUCTOR, ENROLLMENT_HISTORY = (
    "semester_dependent", "onboarding", "historical", "period", "account", "staff", "instructor",
    "enrollment_history")
CLASSES = frozenset({SEMESTER_DEPENDENT, ONBOARDING, HISTORICAL, PERIOD, ACCOUNT, STAFF, INSTRUCTOR,
                     ENROLLMENT_HISTORY})

ROUTE_POLICY = {
    # Account functions (WF-01 / WF-02 / WF-03 role context): always available.
    "registration-csrf": ACCOUNT, "register": ACCOUNT, "student-registration-status": ACCOUNT,
    "student-registration-verify": ACCOUNT, "student-registration-resend": ACCOUNT,
    "student-registration-cancel": ACCOUNT, "workspace-reapplication-link": ACCOUNT,
    "workspace-reapplication-complete": ACCOUNT, "workspace-login": ACCOUNT, "workspace-logout": ACCOUNT,
    "workspace-session": ACCOUNT, "workspace-forgot-password": ACCOUNT, "workspace-forgot-password-verify": ACCOUNT,
    "workspace-reset-password": ACCOUNT, "workspace-email-verification": ACCOUNT,
    "workspace-email-verification-request": ACCOUNT, "workspace-email-verification-confirm": ACCOUNT,
    "workspace-assisted-recovery-verify": ACCOUNT, "workspace-role-context-switch-normal": ACCOUNT,
    # MT-04 the account's own signature (account function; permission-gated, never semester-gated).
    "signatures-me": ACCOUNT, "signatures-me-image": ACCOUNT, "signatures-me-deactivate": ACCOUNT,
    # CL-04 the account's own signing consents (account function; permission-gated, never semester-gated).
    "signatures-consents": ACCOUNT, "signatures-consents-grant": ACCOUNT, "signatures-consents-revoke": ACCOUNT,
    # Read-only period context (needed to show "no active semester" and the onboarding header).
    "academic-catalogue-current-period": PERIOD,
    # The onboarding flow.
    "academic-onboarding-status": ONBOARDING, "academic-onboarding-context": ONBOARDING,
    "academic-onboarding-subject-options": ONBOARDING, "academic-onboarding-type": ONBOARDING,
    "academic-onboarding-subjects": ONBOARDING, "academic-onboarding-academic-info": ONBOARDING,
    "academic-onboarding-review": ONBOARDING, "academic-onboarding-finalize": ONBOARDING,
    # Current-semester Student data: gated on the finalized participation.
    "academic-onboarding-my-semester": SEMESTER_DEPENDENT,
    # Own historical clearance and fee information: always available.
    "academic-onboarding-my-history": HISTORICAL,
    # MT-01: own finalized enrollment records by School Year (after the Active semester is finalized).
    "academic-onboarding-my-enrollments": ENROLLMENT_HISTORY,
    # An Instructor's own class lists (instructor context only).
    "academic-teaching-my-offerings": INSTRUCTOR, "academic-teaching-offering-students": INSTRUCTOR,
    # CL-01/02 appointment configuration and narrowly scoped pending recovery.
    "clearance-appointment-periods": STAFF, "clearance-appointment-configuration": STAFF,
    "clearance-appointment-candidates": STAFF, "clearance-appointment-history": STAFF,
    "clearance-appointment-assign": STAFF, "clearance-appointment-recover-pending": STAFF,
    "clearance-appointment-copy": STAFF,
    # WF-06 Phase 3: the Student's own clearance of every period (CL-03/05; never gated by the Active semester:
    # a clearance exists only after its own finalized Enrollment Verification).
    "clearance-my-clearance": HISTORICAL, "clearance-my-request": HISTORICAL, "clearance-my-recover": HISTORICAL,
    "clearance-my-document": HISTORICAL, "clearance-my-document-signature": HISTORICAL,
    "clearance-my-completion-document": HISTORICAL,
    # CL-06/07 signatory reviews and CL-08 School Admin monitoring (never a Student context).
    "clearance-reviews-periods": STAFF, "clearance-reviews-queue": STAFF, "clearance-reviews-request": STAFF,
    "clearance-reviews-decision": STAFF, "clearance-reviews-batch": STAFF,
    "clearance-monitoring-options": STAFF, "clearance-monitoring-list": STAFF, "clearance-monitoring-detail": STAFF,
    # WF-07 FIN-01/02 financial operations: eligible Treasurer (or read-only SSG Advisor) context only.
    "finance-ops-periods": STAFF, "finance-ops-overview": STAFF, "finance-ops-collection-settings": STAFF,
    "finance-ops-students": STAFF, "finance-ops-obligation": STAFF,
    "finance-ops-payments": STAFF, "finance-ops-transactions": STAFF, "finance-ops-receipt": STAFF,
    "finance-ops-receipt-signature": STAFF,
    # FIN-04 expenses and private evidence files (eligible Treasurer context only).
    "finance-ops-expenses": STAFF, "finance-ops-expense-list": STAFF, "finance-ops-expense": STAFF,
    "finance-ops-evidence": STAFF,
    # FIN-05 other revenue (eligible Treasurer context only).
    "finance-ops-revenue": STAFF, "finance-ops-revenue-list": STAFF, "finance-ops-revenue-entry": STAFF,
    # FIN-06 reversals (eligible Treasurer context) and redacted summaries (read-only SSG Advisor context).
    "finance-ops-payment-reversal": STAFF, "finance-ops-expense-reversal": STAFF, "finance-ops-revenue-reversal": STAFF,
    "finance-ops-monitor-transactions": STAFF,
    # FIN-08 financial reports (eligible Treasurer or read-only SSG Advisor context).
    "finance-ops-report-options": STAFF, "finance-ops-report-students": STAFF, "finance-ops-report": STAFF,
    # FIN-07 the Student's own organizational fee, payment history and receipts: always available (every period).
    "finance-my-fees": HISTORICAL, "finance-my-receipt": HISTORICAL, "finance-my-receipt-signature": HISTORICAL,
}
STAFF_PREFIXES = ("registration-review-", "bulk-registration-review", "school-accounts-", "academic-config-", "academic-school-year",
                  "academic-semester-", "academic-verification-", "academic-historical-", "finance-semester-fee",
                  # MT-03 Access Control Management routes (mounted in -Local only with the launcher marker).
                  "role-assignments-", "ordinary-appointment-", "wf0302-", "wf0303-", "wf0304-", "access-control-")


def route_class(url_name):
    if url_name in ROUTE_POLICY:
        return ROUTE_POLICY[url_name]
    if isinstance(url_name, str) and url_name.startswith(STAFF_PREFIXES):
        return STAFF
    return None



__all__ = ["ROUTE_POLICY", "STAFF_PREFIXES", "CLASSES", "route_class", "dashboard_route", "OnboardingRequired",
           "require_completed", "active_semester", "state_for"]
