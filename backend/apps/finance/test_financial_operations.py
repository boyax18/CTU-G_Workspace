"""WF-07 FIN-01 (overview, collection settings) and FIN-02 (enrolled students) on disposable MySQL.

Synthetic accounts only; the Treasurer and SSG Advisor appointments carry the v2.7 Technical Super Admin decision
receipt so the ordinary-role runtime accepts them, exactly as the real appointment flow records them. The finance
permission rows use the REAL canonical v2.7 definitions and default bindings (no catalogue change).

Run: python manage.py test apps.finance.test_financial_operations --settings=config.test_settings --noinput
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.core.cache import cache
from django.db import IntegrityError, connection, connections, transaction
from django.db.models import F
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import get_resolver
from django.utils import timezone

from apps.academic import onboarding, student_gate
from apps.academic.lifecycle import CAMPUS_TZ
from apps.academic.models import Semester
from apps.academic.test_academic_migration_0005 import columns, migrate, migrate_latest, rows, sql
from apps.academic.test_student_onboarding import ONBOARD, OnboardingWorld, build_catalogue, open_semester, regular_steps, submission
from apps.academic.test_wf1101_http import TOKEN, post
from apps.academic.test_wf1101_periods import close
from apps.access_control import activation_readiness
from apps.access_control.catalogue import validation_v2_7 as v27
from apps.access_control.catalogue.canonical import canonical_configuration
from apps.access_control.models import AccessAuditLog, AccountPermission, AccountRole, Permission, RolePermission, Service
from apps.access_control.ordinary_role_runtime import DECISION_ACTION
from apps.accounts.active_role_context import bind_role_scope
from apps.accounts.models import UserProfile
from apps.clearance.models import ClearanceRequirement, SemesterClearance
from apps.clearance.test_departmental_appointments import ENABLED, TECHNICAL, client_for, provision_test_permission

from . import access, operations
from .access import FinanceConflict, FinanceDenied, FinanceInvalid, FinanceNotFound, FinanceUnavailable
from .models import CollectionSetting, FeeObligation, FinanceAuditLog, SemesterFeeRevision, SemesterFeeSchedule
from .obligations import unpaid_obligation_count

FIN = ONBOARD | ENABLED | {
    "ACCESS_CONTROL_ORDINARY_MANAGEMENT_POLICY": v27.policy_as_settings(),
    "WORKSPACE_FINANCIAL_OVERVIEW_ENABLED": True,
    "WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED": True,
}
CODES = (access.SUMMARY_CODE, access.MONITOR_CODE, access.RECORD_CODE, access.READ_CODE)
EXPECTED_BINDINGS = {
    access.SUMMARY_CODE: {"Treasurer", "Admin"}, access.MONITOR_CODE: {"SSG Advisor"},
    access.RECORD_CODE: {"Treasurer"}, access.READ_CODE: {"Treasurer"},
}
TODAY = date(2026, 9, 1)  # inside the fixture's first semester (10 Aug - 18 Dec 2026)
ROOT = "/api/v1/finance/operations/"
CAMPUS_TODAY = "apps.finance.operations.campus_today"


def provision_finance(w):
    """The real canonical v2.7 definitions and default bindings of the four reused finance codes."""
    canonical = canonical_configuration()
    perms = {}
    for code in CODES:
        definition = next(p for p in canonical["permissions"] if p["permission_code"] == code)
        bound = {b["role_name"] for b in canonical["role_permissions"] if b["permission_code"] == code}
        assert bound == EXPECTED_BINDINGS[code], (code, bound)
        perm = Permission.objects.create(service=w.finance, **{
            key: definition[key] for key in ("permission_code", "permission_name", "module_name", "action_name",
                                             "description")})
        for role_name in sorted(bound):
            RolePermission.objects.create(role=w.roles[role_name], permission=perm)
        perms[code] = perm
    w.perms.update(perms)
    return perms


class FinanceWorld:
    def __init__(self, *, fee="1500.00"):
        self.w = w = OnboardingWorld()
        self.perms = provision_finance(w)
        self.technical = w.account("FIN-TECH", "Instructor", "Admin", TECHNICAL)
        self.appointment_permission = provision_test_permission(w)
        with self.admin_scope():
            self.cat = build_catalogue(w)
            self.semester_id = open_semester(w, self.cat, fee=fee)["semester_id"]
        self.second_id = self.cat["years"][2026][2]  # the Draft second semester of the same School Year
        self.treasurer = self.appoint("FIN-T1", "Treasurer", first="Tessa", last="Treasurer")
        self.treasurer2 = self.appoint("FIN-T2", "Treasurer", first="Tomas", last="Treasurer")
        self.advisor = self.appoint("FIN-ADV", "SSG Advisor", first="Ada", last="Advisor")
        self.student3 = w.account("FIN-STU3", "Student")
        for account, first, last in ((w.student, "Maria", "Dela Cruz"), (w.student2, "Juan", "Santos"),
                                     (self.student3, "Liza", "Reyes")):
            UserProfile.objects.create(account=account, first_name=first, last_name=last)

    def appoint(self, school_id, role, *, first, last):
        base = "Student" if role == "Treasurer" else "Instructor"
        account = self.w.account(school_id, base)
        UserProfile.objects.create(account=account, first_name=first, last_name=last)
        link = AccountRole.objects.create(account=account, role=self.w.roles[role], assigned_by=self.technical)
        AccessAuditLog.objects.create(action=DECISION_ACTION, actor_account=self.technical, target_account=account,
                                      role=self.w.roles[role], reason="assignment_change",
                                      new_value={"account_id": account.pk, "account_role_id": link.pk})
        return account

    def admin_scope(self):
        return bind_role_scope(self.w.admin.pk, self.w.roles["Admin"].pk)

    def scope(self, account, role="Treasurer"):
        return bind_role_scope(account.pk, self.w.roles[role].pk)

    def finish(self, student, section="1-A", course="BSIT"):
        with self.scope(student, "Student"):
            regular_steps(student, self.cat, section=section, course=course)
            result = onboarding.finalize(actor=student, **submission(student))
        assert result["outcome"] == "completed", result
        return FeeObligation.objects.get(student=student, semester_id=self.semester_id)

    def enroll_all(self):
        return (self.finish(self.w.student), self.finish(self.w.student2, section="1-B"),
                self.finish(self.student3, section="CS1-A", course="BSCS"))

    def close(self, *, archive=False):
        with self.admin_scope():
            close(self.w.admin, self.semester_id)
            if archive:
                close(self.w.admin, self.semester_id, archive=True)


def settle_for_test(obligation, paid):
    """TEST ONLY (throwaway database): the projection state FIN-03 payments will produce, to verify FIN-01/02
    aggregation and display. No payment, receipt or transaction is fabricated; the CHECK constraints still apply."""
    paid = Decimal(paid)
    if paid == obligation.amount:
        FeeObligation.objects.filter(pk=obligation.pk).update(paid_amount=F("amount"), status="Paid",
                                                               settled_at=timezone.now().replace(microsecond=0))
    else:
        FeeObligation.objects.filter(pk=obligation.pk).update(paid_amount=paid, status="Partial")


def period_snapshot(semester_id):
    """Semester dates and status, fee schedule and revisions, and every obligation: never changed by FIN-01/02."""
    return (list(Semester.objects.filter(pk=semester_id).values()),
            list(SemesterFeeSchedule.objects.filter(semester_id=semester_id).values()),
            list(SemesterFeeRevision.objects.filter(schedule__semester_id=semester_id).values().order_by("pk")),
            list(FeeObligation.objects.values().order_by("pk")))


@override_settings(**FIN)
class FinanceTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = FinanceWorld()

    def setUp(self):
        cache.clear()
        today = patch(CAMPUS_TODAY, return_value=TODAY)
        today.start()
        self.addCleanup(today.stop)

    def as_treasurer(self, fn, account=None, **kwargs):
        account = account or self.f.treasurer
        with self.f.scope(account):
            return fn(actor=account, **kwargs)

    def overview(self, account=None, role="Treasurer", **filters):
        account = account or self.f.treasurer
        with self.f.scope(account, role):
            return operations.overview(actor=account, semester_id=self.f.semester_id, **filters)

    def students(self, **params):
        return self.as_treasurer(operations.enrolled_students, semester_id=self.f.semester_id, **params)

    def set_start(self, value, expected, account=None, semester_id=None):
        return self.as_treasurer(operations.update_collection_settings, account=account,
                                 semester_id=semester_id or self.f.semester_id, collection_start_date=value,
                                 expected_version=expected)


class OverviewTests(FinanceTestCase):
    def test_semester_position_exact_decimals_and_unavailable_sources(self):
        first, second, third = self.f.enroll_all()
        data = self.overview()
        position = data["position"]
        self.assertEqual(data["viewer"], {"mode": "treasurer"})
        self.assertEqual((position["total_obligations"], position["collected"], position["outstanding"]),
                         ("4500.00", "0.00", "4500.00"))
        self.assertEqual((position["unpaid_count"], position["partial_count"], position["paid_count"],
                          position["participation_count"], position["missing_obligation_count"]), (3, 0, 0, 3, 0))
        self.assertEqual(position["collection_progress_percent"], "0.00")  # a real 0 % (amount assessed, none paid)
        self.assertEqual(position["payment_recording"], {"status": "unavailable", "dependency": "FIN-03"})
        activity = data["activity"]
        for key, dependency in (("organizational_fees_collected", "FIN-03"), ("other_revenue", "FIN-05"),
                                ("expenses", "FIN-04"), ("net_cash_inflow", "FIN-03/FIN-04/FIN-05")):
            with self.subTest(metric=key):  # unavailable, never a verified zero
                self.assertEqual(activity[key], {"status": "unavailable", "amount": None, "dependency": dependency})
        self.assertEqual(activity["reversals"], {"status": "not_applicable", "dependency": "FIN-06"})
        self.assertEqual(activity["fees_assessed"], {"status": "available", "amount": "4500.00", "count": 3,
                                                     "zero_fee_count": 0})
        self.assertEqual(data["charts"]["daily_collections"], {"status": "unavailable", "dependency": "FIN-03"})
        self.assertNotIn("results", data)  # aggregates only: no student or payer rows

        # Settlement states (test-only projection; FIN-03 will produce them) aggregate with exact decimals.
        settle_for_test(first, "1500.00")
        settle_for_test(second, "500.00")
        position = self.overview()["position"]
        self.assertEqual((position["collected"], position["outstanding"]), ("2000.00", "2500.00"))
        self.assertEqual((position["paid_count"], position["partial_count"], position["unpaid_count"]), (1, 1, 1))
        self.assertEqual(position["collection_progress_percent"], "44.44")  # 2000 / 4500, ROUND_HALF_EVEN to 0.01
        settle_for_test(FeeObligation.objects.get(pk=second.pk), "1000.01")
        self.assertEqual(self.overview()["position"]["collection_progress_percent"], "55.56")  # 2500.01 / 4500

    def test_date_filter_scopes_activity_never_the_semester_position(self):
        self.f.enroll_all()
        assessed_on = timezone.localtime(timezone.now(), CAMPUS_TZ).date()
        before = self.overview(date_from="2026-08-01", date_to=(assessed_on - timedelta(days=1)).isoformat())
        self.assertEqual(before["activity"]["scope"], "date_filtered")
        self.assertEqual(before["activity"]["fees_assessed"]["amount"], "0.00")
        self.assertEqual(before["position"]["total_obligations"], "4500.00")  # position is semester-wide, unfiltered
        during = self.overview(date_from=assessed_on.isoformat(), date_to=assessed_on.isoformat())
        self.assertEqual((during["activity"]["fees_assessed"]["amount"], during["activity"]["fees_assessed"]["count"]),
                         ("4500.00", 3))
        self.assertEqual(self.overview()["activity"]["scope"], "semester_to_date")
        for bad, field in ((dict(date_from="2026-9-01"), "date_from"), (dict(date_to="2026-02-30"), "date_to"),
                           (dict(date_from="2026-09-02", date_to="2026-09-01"), "date_to"),
                           (dict(date_from="2025-01-01", date_to="2026-12-31"), "date_to"),
                           (dict(date_from=20260901), "date_from")):
            with self.subTest(bad=bad), self.assertRaises(FinanceInvalid) as caught:
                self.overview(**bad)
            self.assertEqual(set(caught.exception.fields), {field})

    def test_zero_denominator_is_explicit(self):
        with self.f.scope(self.f.treasurer):
            data = operations.overview(actor=self.f.treasurer, semester_id=self.f.second_id)  # Draft: no obligations
        position = data["position"]
        self.assertEqual((position["total_obligations"], position["collected"], position["outstanding"]),
                         ("0.00", "0.00", "0.00"))
        self.assertIsNone(position["collection_progress_percent"])
        self.assertEqual(position["collection_progress_reason"], "no_assessed_amount")
        self.assertEqual(data["collection"]["state"], "not_available")  # Draft: nothing finalized to collect

    def test_missing_obligation_is_reported_never_manufactured(self):
        first, _, _ = self.f.enroll_all()
        FeeObligation.objects.filter(pk=first.pk).delete()  # an inconsistent finalized participation
        position = self.overview()["position"]
        self.assertEqual((position["participation_count"], position["obligation_count"],
                          position["missing_obligation_count"], position["total_obligations"]), (3, 2, 1, "3000.00"))
        self.assertEqual(FeeObligation.objects.count(), 2)  # nothing created by reading

    def test_unknown_semester_is_not_found(self):
        for semester_id in (999999, 0, "1", None, True):
            with self.subTest(semester_id=semester_id), self.assertRaises(FinanceNotFound):
                with self.f.scope(self.f.treasurer):
                    operations.overview(actor=self.f.treasurer, semester_id=semester_id)


class MonitoringAndAuthorizationTests(FinanceTestCase):
    def test_ssg_advisor_has_read_only_monitoring(self):
        self.f.enroll_all()
        data = self.overview(self.f.advisor, "SSG Advisor")
        self.assertEqual(data["viewer"], {"mode": "monitor"})
        self.assertIs(data["collection"]["can_edit"], False)
        self.assertEqual(data["position"]["total_obligations"], "4500.00")
        with self.f.scope(self.f.advisor, "SSG Advisor"):
            with self.assertRaises(FinanceDenied):
                operations.update_collection_settings(actor=self.f.advisor, semester_id=self.f.semester_id,
                                                      collection_start_date="2026-08-20", expected_version=None)
            with self.assertRaises(FinanceDenied):
                operations.enrolled_students(actor=self.f.advisor, semester_id=self.f.semester_id)
            with self.assertRaises(FinanceDenied):
                operations.obligation_detail(actor=self.f.advisor,
                                             obligation_id=FeeObligation.objects.first().pk)
        with self.f.scope(self.f.advisor, "Instructor"), self.assertRaises(FinanceDenied) as caught:
            operations.overview(actor=self.f.advisor, semester_id=self.f.semester_id)
        self.assertEqual(caught.exception.reason, "advisor_context_required")
        self.assertFalse(CollectionSetting.objects.exists())

    def test_only_eligible_treasurer_context_with_exact_permissions(self):
        w = self.f.w
        cases = [
            (w.admin, "Admin", "access_denied"),                  # Admin keeps summary.read; not a Treasurer operation
            (w.student, "Student", "access_denied"),
            (w.treasurer, "Treasurer", "access_denied"),          # assignment without appointment provenance
            (self.f.treasurer, "Student", "treasurer_context_required"),  # Treasurer's own Student context
            (self.f.technical, TECHNICAL, "access_denied"),
        ]
        for account, role, reason in cases:
            for fn, kwargs in ((operations.overview, {"semester_id": self.f.semester_id}),
                               (operations.enrolled_students, {"semester_id": self.f.semester_id}),
                               (operations.periods, {})):
                with self.subTest(account=account.school_id, role=role, fn=fn.__name__):
                    with bind_role_scope(account.pk, w.roles[role].pk), self.assertRaises(FinanceDenied) as caught:
                        fn(actor=account, **kwargs)
                    self.assertEqual(caught.exception.reason, reason)

    def test_account_deny_wins_per_code(self):
        AccountPermission.objects.create(account=self.f.treasurer2, permission=self.f.perms[access.SUMMARY_CODE],
                                         effect="Deny")
        with self.assertRaises(FinanceDenied):
            self.overview(self.f.treasurer2)
        self.assertEqual(self.students()["total"], 0)  # another Treasurer is unaffected
        self.as_treasurer(operations.enrolled_students, account=self.f.treasurer2, semester_id=self.f.semester_id)
        AccountPermission.objects.create(account=self.f.treasurer, permission=self.f.perms[access.RECORD_CODE],
                                         effect="Deny")
        self.assertIs(self.overview()["collection"]["can_edit"], False)
        with self.assertRaises(FinanceDenied):
            self.set_start("2026-08-20", None)
        AccountPermission.objects.create(account=self.f.treasurer, permission=self.f.perms[access.READ_CODE],
                                         effect="Deny")
        with self.assertRaises(FinanceDenied):
            self.students()

    def test_switches_services_and_writer_fail_closed(self):
        with override_settings(WORKSPACE_FINANCIAL_OVERVIEW_ENABLED=False), self.assertRaises(FinanceUnavailable):
            self.overview()
        with override_settings(WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED=False), self.assertRaises(FinanceUnavailable):
            self.students()
        with override_settings(WORKSPACE_FINANCIAL_OVERVIEW_ENABLED=False):
            self.students()  # FIN-02 has its own switch
            self.assertTrue(self.as_treasurer(operations.periods)["results"])
        with override_settings(WORKSPACE_P3C6_REQUIRE_VERIFIED_WRITER=True), self.assertRaises(FinanceUnavailable):
            self.overview()
        Service.objects.filter(service_code="finance").update(is_active=False)
        with self.assertRaises(FinanceUnavailable):
            self.overview()

    def test_capabilities_are_hints_for_the_session(self):
        with self.f.scope(self.f.treasurer):
            self.assertEqual(access.capabilities(self.f.treasurer),
                             {"overview": True, "collection_settings": True, "enrolled_students": True})
        with self.f.scope(self.f.advisor, "SSG Advisor"):
            self.assertEqual(access.capabilities(self.f.advisor),
                             {"overview": True, "collection_settings": False, "enrolled_students": False})
        with self.f.scope(self.f.w.student, "Student"):
            self.assertEqual(access.capabilities(self.f.w.student), {})
        with self.f.scope(self.f.treasurer, "Student"):
            self.assertEqual(access.capabilities(self.f.treasurer), {})
        with override_settings(WORKSPACE_FINANCIAL_OVERVIEW_ENABLED=False, WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED=False):
            with self.f.scope(self.f.treasurer):
                self.assertEqual(access.capabilities(self.f.treasurer), {})

    def test_periods_list_includes_draft_for_presetting(self):
        with self.f.scope(self.f.advisor, "SSG Advisor"):
            ids = [row["semester_id"] for row in operations.periods(actor=self.f.advisor)["results"]]
        self.assertEqual(set(ids), {self.f.semester_id, self.f.second_id})


class CollectionSettingTests(FinanceTestCase):
    def test_default_adjust_shared_audited_and_never_touches_dates_or_fees(self):
        self.f.enroll_all()
        collection = self.overview()["collection"]
        self.assertEqual((collection["state"], collection["source"], collection["effective_start_date"],
                          collection["setting_version"], collection["can_edit"]),
                         ("open", "semester_start", "2026-08-10", None, True))
        before = period_snapshot(self.f.semester_id)
        result = self.set_start("2026-08-20", None)
        self.assertEqual((result["collection"]["source"], result["collection"]["effective_start_date"],
                          result["collection"]["setting_version"]), ("treasurer_adjusted", "2026-08-20", 1))
        self.assertEqual(period_snapshot(self.f.semester_id), before)  # semester dates, fee and obligations unchanged
        setting = CollectionSetting.objects.get()
        self.assertEqual((setting.updated_by_id, setting.updated_role_id), (self.f.treasurer.pk,
                                                                            self.f.w.roles["Treasurer"].pk))
        log = FinanceAuditLog.objects.get(action="finance.collection_settings.update")
        self.assertEqual((log.actor_account_id, log.acting_role_id, log.semester_id, log.entity_id, log.reason),
                         (self.f.treasurer.pk, self.f.w.roles["Treasurer"].pk, self.f.semester_id, setting.pk,
                          "collection_settings"))
        self.assertEqual(log.old_value, {"collection_start_date": None, "effective_start_date": "2026-08-10"})
        self.assertEqual(log.new_value, {"collection_start_date": "2026-08-20", "effective_start_date": "2026-08-20",
                                         "version": 1})
        # Shared by every eligible Treasurer, optimistic: a stale editor is refused, never silently overwritten.
        with self.assertRaises(FinanceConflict) as caught:
            self.set_start("2026-08-25", None, account=self.f.treasurer2)
        self.assertEqual(caught.exception.reason, "stale_version")
        self.assertEqual(self.set_start("2026-08-25", 1, account=self.f.treasurer2)["collection"]["setting_version"], 2)
        with self.assertRaises(FinanceConflict) as caught:
            self.set_start("2026-08-25", 2)
        self.assertEqual(caught.exception.reason, "no_change")
        cleared = self.set_start(None, 2)["collection"]  # back to the official semester start
        self.assertEqual((cleared["source"], cleared["effective_start_date"], cleared["setting_version"]),
                         ("semester_start", "2026-08-10", 3))
        self.assertEqual(FinanceAuditLog.objects.filter(action="finance.collection_settings.update").count(), 3)
        self.assertEqual(period_snapshot(self.f.semester_id), before)

    def test_future_start_schedules_collection(self):
        collection = self.set_start("2026-09-15", None)["collection"]
        self.assertEqual((collection["state"], collection["can_collect"]), ("scheduled", False))
        with patch(CAMPUS_TODAY, return_value=date(2026, 9, 15)):
            self.assertEqual(self.overview()["collection"]["state"], "open")

    def test_invalid_values_change_nothing(self):
        for value, expected, field in (("2025-12-31", None, "collection_start_date"),  # before the School Year
                                       ("2026-12-19", None, "collection_start_date"),  # after the semester end
                                       ("2026-8-20", None, "collection_start_date"),
                                       ("2026-02-30", None, "collection_start_date"),
                                       (20260820, None, "collection_start_date"),
                                       ("2026-08-20", "1", "expected_version"),
                                       ("2026-08-20", True, "expected_version"),
                                       ("2026-08-20", 0, "expected_version")):
            with self.subTest(value=value, expected=expected), self.assertRaises(FinanceInvalid) as caught:
                self.set_start(value, expected)
            self.assertEqual(set(caught.exception.fields), {field})
        self.assertFalse(CollectionSetting.objects.exists())
        self.assertFalse(FinanceAuditLog.objects.filter(action="finance.collection_settings.update").exists())

    def test_draft_can_be_preset_closed_is_read_only_and_archived_protected(self):
        self.assertEqual(self.set_start("2027-01-05", None, semester_id=self.f.second_id)["collection"]["source"],
                         "treasurer_adjusted")
        self.f.enroll_all()
        self.f.close()
        collection = self.overview()["collection"]
        self.assertEqual((collection["state"], collection["can_collect"], collection["editable"], collection["can_edit"]),
                         ("open_closed_period", True, False, False))  # outstanding fees stay collectible
        with self.assertRaises(FinanceConflict) as caught:
            self.set_start("2026-08-20", None)
        self.assertEqual(caught.exception.reason, "period_closed")
        with self.f.admin_scope():
            close(self.f.w.admin, self.f.semester_id, archive=True)
        self.assertEqual(self.overview()["collection"]["state"], "archived")
        with self.assertRaises(FinanceConflict) as caught:
            self.set_start("2026-08-20", None)
        self.assertEqual(caught.exception.reason, "period_archived")
        self.assertEqual(CollectionSetting.objects.count(), 1)


class EnrolledStudentTests(FinanceTestCase):
    def test_population_columns_search_and_filters(self):
        first, second, third = self.f.enroll_all()
        data = self.students()
        self.assertEqual(data["total"], 3)
        self.assertEqual(data["actions"], {"payment_history": {"status": "available"},
                                           "record_payment": {"status": "unavailable", "dependency": "FIN-03"}})
        row = next(r for r in data["results"] if r["student"]["ctug_id"] == self.f.w.student.school_id)
        self.assertEqual({k: row[k] for k in ("obligation_id", "fee", "paid", "balance", "status", "zero_fee",
                                              "course_code", "year_level")},
                         {"obligation_id": first.pk, "fee": "1500.00", "paid": "0.00", "balance": "1500.00",
                          "status": "Unpaid", "zero_fee": False, "course_code": "BSIT", "year_level": 1})
        self.assertEqual(row["student"]["full_name"], "Maria Dela Cruz")
        self.assertEqual(row["section"]["name"], "BSIT - 1A")
        self.assertEqual([s["name"] for s in data["sections"]], ["BSCS - 1A", "BSIT - 1A", "BSIT - 1B"])

        def ids(**params):
            return [r["student"]["ctug_id"] for r in self.students(**params)["results"]]

        w = self.f.w
        self.assertEqual(ids(q="STU2"), [w.student2.school_id])                        # CTU-G ID
        self.assertEqual(ids(q="dela cruz"), [w.student.school_id])                   # name, case-insensitive
        self.assertEqual(ids(q="Reyes Liza"), [self.f.student3.school_id])            # every word must match
        self.assertEqual(ids(q="BSCS"), [self.f.student3.school_id])                  # course code
        self.assertEqual(ids(q="Computer"), [self.f.student3.school_id])              # course name
        self.assertEqual(ids(q="1B"), [w.student2.school_id])                         # class section
        self.assertEqual(ids(q="BSIT-1A"), [w.student.school_id])
        self.assertEqual(ids(q="bsit 1a"), [w.student.school_id])
        self.assertEqual(ids(q="BSIT - 1A"), [w.student.school_id])                   # as the section is displayed
        self.assertEqual(ids(q="nobody"), [])
        self.assertEqual(ids(section_id=str(self.f.cat["sections"]["1-B"])), [w.student2.school_id])
        settle_for_test(first, "1500.00")
        settle_for_test(second, "250.50")
        self.assertEqual(ids(status="paid"), [w.student.school_id])
        self.assertEqual(ids(status="partial"), [w.student2.school_id])
        self.assertEqual(ids(status="unpaid"), [self.f.student3.school_id])
        partial = next(r for r in self.students(status="partial")["results"])
        self.assertEqual((partial["paid"], partial["balance"], partial["status"]), ("250.50", "1249.50", "Partial"))
        FeeObligation.objects.filter(pk=third.pk).delete()
        missing = self.students(status="missing")["results"]
        self.assertEqual([(r["student"]["ctug_id"], r["status"], r["fee"], r["obligation_id"]) for r in missing],
                         [(self.f.student3.school_id, "missing_obligation", None, None)])

    def test_invalid_parameters(self):
        for params, field in ((dict(status="settled"), "status"), (dict(section_id="abc"), "section_id"),
                              (dict(section_id="0"), "section_id"), (dict(page="0"), "page"), (dict(page="x"), "page"),
                              (dict(q="x" * 61), "q"), (dict(q="bad\u0000"), "q")):
            with self.subTest(params=params), self.assertRaises(FinanceInvalid) as caught:
                self.students(**params)
            self.assertEqual(set(caught.exception.fields), {field})
        self.assertEqual(self.students(page="2")["results"], [])

    def test_query_count_does_not_grow_with_rows(self):
        self.f.enroll_all()
        self.students()  # warm any per-process memo so both captures compare only the listing itself
        with CaptureQueriesContext(connection) as one:
            self.assertEqual(len(self.students(q="STU2")["results"]), 1)
        with CaptureQueriesContext(connection) as three:
            self.assertEqual(len(self.students()["results"]), 3)
        self.assertEqual(len(one.captured_queries), len(three.captured_queries))

    def test_payment_history_detail_and_not_found(self):
        first, _, _ = self.f.enroll_all()
        detail = self.as_treasurer(operations.obligation_detail, obligation_id=first.pk)
        self.assertEqual({k: detail[k] for k in ("fee", "paid", "balance", "status", "settled_at",
                                                 "settled_without_payment", "fee_revision_number", "currency")},
                         {"fee": "1500.00", "paid": "0.00", "balance": "1500.00", "status": "Unpaid",
                          "settled_at": None, "settled_without_payment": False, "fee_revision_number": 1,
                          "currency": "PHP"})
        self.assertEqual(detail["payment_history"], {"status": "unavailable", "dependency": "FIN-03"})
        self.assertEqual(detail["student"]["ctug_id"], self.f.w.student.school_id)
        for bad in (999999, 0, "1", None):
            with self.subTest(bad=bad), self.assertRaises(FinanceNotFound):
                self.as_treasurer(operations.obligation_detail, obligation_id=bad)

    def test_reads_change_no_clearance_or_finance_state(self):
        self.f.enroll_all()
        before = (list(SemesterClearance.objects.values().order_by("pk")),
                  list(ClearanceRequirement.objects.values().order_by("pk")), period_snapshot(self.f.semester_id),
                  FinanceAuditLog.objects.count())
        self.overview()
        self.students()
        self.as_treasurer(operations.obligation_detail, obligation_id=FeeObligation.objects.first().pk)
        after = (list(SemesterClearance.objects.values().order_by("pk")),
                 list(ClearanceRequirement.objects.values().order_by("pk")), period_snapshot(self.f.semester_id),
                 FinanceAuditLog.objects.count())
        self.assertEqual(after, before)


@override_settings(**FIN)
class ZeroFeeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = FinanceWorld(fee="0.00")

    def setUp(self):
        cache.clear()

    def test_zero_fee_is_settled_without_a_transaction(self):
        obligation = self.f.finish(self.f.w.student)
        self.assertEqual((obligation.amount, obligation.paid_amount, obligation.status), (Decimal("0.00"),
                                                                                          Decimal("0.00"), "Paid"))
        self.assertIsNotNone(obligation.settled_at)
        self.assertEqual(unpaid_obligation_count(Semester.objects.get(pk=self.f.semester_id)), 0)
        with self.f.scope(self.f.treasurer):
            data = operations.overview(actor=self.f.treasurer, semester_id=self.f.semester_id)
            row = operations.enrolled_students(actor=self.f.treasurer, semester_id=self.f.semester_id)["results"][0]
            detail = operations.obligation_detail(actor=self.f.treasurer, obligation_id=obligation.pk)
        position = data["position"]
        self.assertEqual((position["total_obligations"], position["paid_count"], position["zero_fee_count"],
                          position["collection_progress_percent"], position["collection_progress_reason"]),
                         ("0.00", 1, 1, None, "no_assessed_amount"))
        self.assertEqual(data["activity"]["fees_assessed"]["zero_fee_count"], 1)
        self.assertEqual((row["status"], row["zero_fee"], row["balance"]), ("Paid", True, "0.00"))
        self.assertIs(detail["settled_without_payment"], True)
        self.assertFalse(FinanceAuditLog.objects.filter(action__startswith="finance.payment").exists())


@override_settings(**FIN)
class SettlementConstraintTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = FinanceWorld()

    def test_database_refuses_inconsistent_settlement(self):
        obligation = self.f.finish(self.f.w.student)
        now = timezone.now().replace(microsecond=0)
        for changes in (dict(paid_amount=Decimal("1500.01"), status="Partial"),   # overpaid
                        dict(paid_amount=Decimal("-1.00")),                       # negative
                        dict(paid_amount=Decimal("100.00")),                      # Unpaid with money paid
                        dict(status="Paid"),                                      # Paid without the amount
                        dict(status="Partial"),                                   # Partial with nothing paid
                        dict(paid_amount=F("amount"), status="Paid"),             # Paid without settled time
                        dict(paid_amount=Decimal("100.00"), status="Partial", settled_at=now)):
            with self.subTest(changes=changes), self.assertRaises(IntegrityError), transaction.atomic():
                FeeObligation.objects.filter(pk=obligation.pk).update(**changes)
        obligation.refresh_from_db()
        self.assertEqual((obligation.paid_amount, obligation.status), (Decimal("0.00"), "Unpaid"))


@override_settings(**FIN)
class FinanceHTTPTests(FinanceTestCase):
    def client_as(self, account, role="Treasurer"):
        return client_for(account, self.f.w.roles[role])

    def test_routes_are_classified_staff_and_exist(self):
        names = {name for name in get_resolver().reverse_dict if isinstance(name, str) and name.startswith("finance-ops-")}
        self.assertEqual(names, {"finance-ops-periods", "finance-ops-overview", "finance-ops-collection-settings",
                                 "finance-ops-students", "finance-ops-obligation", "finance-ops-payments",
                                 "finance-ops-transactions", "finance-ops-receipt", "finance-ops-receipt-signature",
                                 # FIN-04
                                 "finance-ops-expenses", "finance-ops-expense-list", "finance-ops-expense",
                                 "finance-ops-evidence",
                                 # FIN-05
                                 "finance-ops-revenue", "finance-ops-revenue-list", "finance-ops-revenue-entry",
                                 # FIN-06
                                 "finance-ops-payment-reversal", "finance-ops-expense-reversal",
                                 "finance-ops-revenue-reversal", "finance-ops-monitor-transactions",
                                 # FIN-08
                                 "finance-ops-report-options", "finance-ops-report-students", "finance-ops-report"})
        for name in names:
            self.assertEqual(student_gate.ROUTE_POLICY[name], student_gate.STAFF, name)

    def test_switches_off_answer_503_without_detail(self):
        client = self.client_as(self.f.treasurer)
        with override_settings(WORKSPACE_FINANCIAL_OVERVIEW_ENABLED=False, WORKSPACE_FINANCE_ENROLLED_STUDENTS_ENABLED=False):
            for path in ("periods/", f"overview/{self.f.semester_id}/", f"students/{self.f.semester_id}/",
                         "obligations/1/"):
                with self.subTest(path=path):
                    response = client.get(ROOT + path)
                    self.assertEqual(response.status_code, 503)
                    self.assertEqual(response.json()["error"]["code"], "finance_unavailable")
            self.assertEqual(post(client, f"{ROOT}collection-settings/{self.f.semester_id}/",
                                  {"collection_start_date": "2026-08-20", "expected_version": None}).status_code, 503)

    def test_treasurer_flow_csrf_and_strict_inputs(self):
        first, _, _ = self.f.enroll_all()
        client = self.client_as(self.f.treasurer)
        self.assertEqual(client.get(ROOT + "periods/").status_code, 200)
        response = client.get(f"{ROOT}overview/{self.f.semester_id}/", {"date_from": "2026-08-01"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(response.json()["position"]["total_obligations"], "4500.00")
        path = f"{ROOT}collection-settings/{self.f.semester_id}/"
        body = {"collection_start_date": "2026-08-20", "expected_version": None}
        self.assertEqual(post(client, path, body, csrf=False).status_code, 403)
        self.assertFalse(CollectionSetting.objects.exists())
        self.assertEqual(post(client, path, body).status_code, 200)
        replay = post(client, path, body)
        self.assertEqual((replay.status_code, replay.json()["error"]["reason"]), (409, "stale_version"))
        for bad in ({"collection_start_date": "2026-08-21"}, {**body, "extra": 1}, [], "x"):
            with self.subTest(bad=bad):
                self.assertEqual(post(client, path, bad).status_code, 400)
        invalid = post(client, path, {"collection_start_date": "2030-01-01", "expected_version": 1})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid.json()["error"]["codes"], {"collection_start_date": "outside_period"})
        students = client.get(f"{ROOT}students/{self.f.semester_id}/", {"q": "Dela", "status": "unpaid"})
        self.assertEqual((students.status_code, students.json()["total"]), (200, 1))
        self.assertEqual(client.get(f"{ROOT}students/{self.f.semester_id}/", {"sort": "x"}).status_code, 400)
        self.assertEqual(client.get(f"{ROOT}students/{self.f.semester_id}/?q=a&q=b").status_code, 400)
        self.assertEqual(client.get(f"{ROOT}obligations/{first.pk}/").json()["status"], "Unpaid")
        self.assertEqual(client.get(f"{ROOT}obligations/999999/").status_code, 404)
        self.assertEqual(client.get(f"{ROOT}overview/999999/").status_code, 404)
        self.assertEqual(client.put(f"{ROOT}overview/{self.f.semester_id}/", HTTP_X_CSRFTOKEN=TOKEN).status_code, 405)
        self.assertEqual(client.delete(path, HTTP_X_CSRFTOKEN=TOKEN).status_code, 405)

    def test_contexts_and_anonymous_are_refused(self):
        self.f.enroll_all()
        overview = f"{ROOT}overview/{self.f.semester_id}/"
        students = f"{ROOT}students/{self.f.semester_id}/"
        own_student = self.client_as(self.f.treasurer, "Student").get(overview)
        self.assertEqual((own_student.status_code, own_student.json()["error"]["reason"]),
                         (403, "treasurer_context_required"))
        advisor = self.client_as(self.f.advisor, "SSG Advisor")
        self.assertEqual(advisor.get(overview).json()["viewer"], {"mode": "monitor"})
        self.assertEqual(advisor.get(students).status_code, 403)
        self.assertEqual(post(advisor, f"{ROOT}collection-settings/{self.f.semester_id}/",
                              {"collection_start_date": "2026-08-20", "expected_version": None}).status_code, 403)
        for account, role in ((self.f.w.admin, "Admin"), (self.f.w.student, "Student")):
            with self.subTest(account=account.school_id):
                self.assertEqual(self.client_as(account, role).get(overview).status_code, 403)
                self.assertEqual(self.client_as(account, role).get(students).status_code, 403)
        self.assertIn(Client().get(overview).status_code, (401, 403))
        self.assertFalse(CollectionSetting.objects.exists())

    def test_session_carries_navigation_hints_only_for_eligible_contexts(self):
        session = self.client_as(self.f.treasurer).get("/api/v1/auth/session/").json()
        self.assertEqual(session["finance"], {"overview": True, "collection_settings": True, "enrolled_students": True})
        advisor = self.client_as(self.f.advisor, "SSG Advisor").get("/api/v1/auth/session/").json()
        self.assertEqual(advisor["finance"], {"overview": True, "collection_settings": False, "enrolled_students": False})
        for account, role in ((self.f.treasurer, "Student"), (self.f.w.admin, "Admin")):
            with self.subTest(account=account.school_id, role=role):
                self.assertNotIn("finance", self.client_as(account, role).get("/api/v1/auth/session/").json())


@override_settings(**FIN)
class ReadinessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.f = FinanceWorld()

    def test_fin_check_passes_with_canonical_bindings_and_names_each_gap(self):
        self.assertEqual(activation_readiness.check("fin_financial_operations"), [])
        RolePermission.objects.filter(role=self.f.w.roles["Treasurer"], permission=self.f.perms[access.READ_CODE]).delete()
        self.assertEqual(activation_readiness.check("fin_financial_operations"),
                         ["finance.payments.read is not actively bound to Treasurer"])
        Permission.objects.filter(pk=self.f.perms[access.SUMMARY_CODE].pk).update(description="changed")
        self.assertIn("permission finance.summary.read differs from the catalogue definition",
                      activation_readiness.check("fin_financial_operations"))

    def test_cl01_check_is_verifiable_again(self):
        """Defect fixed with FIN-01: the CL-01 check referenced Service without importing it and always failed closed."""
        self.assertEqual(activation_readiness.check("cl01_departmental_appointments"), [])


@override_settings(**FIN)
class CollectionSettingConcurrencyTests(TransactionTestCase):
    def test_two_treasurers_one_saved_the_other_stale(self):
        f = FinanceWorld()
        barrier = Barrier(2)

        def save(account, value):
            try:
                with f.scope(account):
                    barrier.wait(timeout=10)
                    operations.update_collection_settings(actor=account, semester_id=f.semester_id,
                                                          collection_start_date=value, expected_version=None)
                return "saved"
            except FinanceConflict as exc:
                return exc.reason
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(save, (f.treasurer, f.treasurer2), ("2026-08-20", "2026-08-25"), timeout=40))
        self.assertCountEqual(results, ["saved", "stale_version"])
        self.assertEqual(CollectionSetting.objects.get().version, 1)
        self.assertEqual(FinanceAuditLog.objects.filter(action="finance.collection_settings.update").count(), 1)


@override_settings(**FIN)
class FinanceMigration0003Tests(TransactionTestCase):
    BASELINE = [("finance", "0002_fee_obligation")]

    def setUp(self):
        cache.clear()
        self.addCleanup(migrate_latest)
        self.f = FinanceWorld()
        self.zero, self.positive, _ = self.f.enroll_all()

    def test_populated_upgrade_reconciles_zero_fees_and_rollback_is_safe(self):
        migrate(self.BASELINE)
        self.assertNotIn("paid_amount", columns("finance_fee_obligations"))
        self.assertNotIn("finance_collection_settings", {r[0] for r in rows("SHOW TABLES")})
        # A pre-FIN obligation with an approved ₱0.00 snapshot (the 0002 shape allowed only Unpaid).
        sql("UPDATE finance_fee_obligations SET amount = 0 WHERE obligation_id = %s", [self.zero.pk])
        before = rows("SELECT obligation_id, participation_id, student_account_id, semester_id, fee_revision_id, "
                      "amount, currency, created_at FROM finance_fee_obligations ORDER BY obligation_id")
        migrate_latest()
        zero = FeeObligation.objects.get(pk=self.zero.pk)
        self.assertEqual((zero.status, zero.paid_amount, zero.settled_at), ("Paid", Decimal("0.00"), zero.created_at))
        positive = FeeObligation.objects.get(pk=self.positive.pk)
        self.assertEqual((positive.status, positive.paid_amount, positive.settled_at), ("Unpaid", Decimal("0.00"), None))
        self.assertEqual(rows("SELECT obligation_id, participation_id, student_account_id, semester_id, fee_revision_id, "
                              "amount, currency, created_at FROM finance_fee_obligations ORDER BY obligation_id"), before)
        # Without recorded decisions the rollback is clean and restores the 0002 shape.
        migrate(self.BASELINE)
        self.assertEqual(rows("SELECT status FROM finance_fee_obligations WHERE obligation_id = %s", [self.zero.pk]),
                         (("Unpaid",),))
        migrate_latest()

    def test_rollback_is_refused_before_any_change_once_decisions_exist(self):
        with self.f.scope(self.f.treasurer):
            operations.update_collection_settings(actor=self.f.treasurer, semester_id=self.f.semester_id,
                                                  collection_start_date="2026-08-20", expected_version=None)
        with self.assertRaisesMessage(RuntimeError, "rollback refused"):
            migrate(self.BASELINE)
        self.assertEqual(CollectionSetting.objects.count(), 1)
        self.assertIn("paid_amount", columns("finance_fee_obligations"))
        CollectionSetting.objects.all().delete()
        settle_for_test(self.positive, "100.00")  # a positive obligation carrying settlement
        with self.assertRaisesMessage(RuntimeError, "rollback refused"):
            migrate(self.BASELINE)
        self.assertIn("finance_collection_settings", {r[0] for r in rows("SHOW TABLES")})
        self.assertEqual(FeeObligation.objects.get(pk=self.positive.pk).status, "Partial")
