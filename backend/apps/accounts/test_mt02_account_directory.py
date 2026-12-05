"""MT-02 Account Directory: Student and Instructor tables over the existing WF-02.05 read API.

Run: python manage.py test apps.accounts.test_mt02_account_directory --settings=config.test_settings --noinput
Disposable MySQL only; synthetic accounts. Academic records (semesters, assignments, finalized Enrollment
Verification) are created through the real services of apps.academic.test_student_onboarding. Covers the
``category`` filter (actual assigned roles only; an account holding both roles appears in both tables),
the exact item fields, multiple and custom roles, the Student's Class Section from the finalized Active
semester participation only (enrolled / no section / not enrolled / no active semester), Class Section
search, status filter and pagination inside a category, the non-silent count of accounts holding neither
role, unchanged authorization and eligibility, and a query count that does not grow with the page.

MT-02.01: accounts that also hold Admin, Technical Super Admin, SSG Advisor or custom roles, and the signed-in
reviewer's own account, are listed under each Student/Instructor role they hold, exactly once per table; their
detail is readable but marked protected and offers no status change.
"""

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.db import connection
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext

from apps.academic import dependencies
from apps.academic.models import SubjectOffering
from apps.academic.test_student_onboarding import (
    ONBOARD, OnboardingBase, finalize, irregular_steps, open_semester, regular_steps,
)
from apps.academic.test_wf1101_lifecycle import deactivate
from apps.access_control.models import AccountRole, Permission, Role, RolePermission, Service
from apps.accounts.active_role_context import SESSION_ROLE_KEY

from .models import UserProfile

if not getattr(settings, "REGISTRATION_TEST_DATABASE", "").startswith("test_ctug_registration_"):
    raise ImproperlyConfigured("MT-02 tests require --settings=config.test_settings.")

API = "/api/v1/admin/school-accounts/"
ITEM = {"account_id", "school_id", "id_label", "full_name", "roles", "is_active"}
MIDDLEWARE = [*settings.MIDDLEWARE, "apps.accounts.active_role_context.ActiveRoleContextMiddleware"]
DIRECTORY = dict(ONBOARD, ROOT_URLCONF="config.urls", WORKSPACE_ACCOUNT_DIRECTORY_ENABLED=True,
                 WORKSPACE_ACCOUNT_STATUS_ENABLED=False)


def client_for(account):
    client = Client(enforce_csrf_checks=True)
    client.force_login(account)
    return client


@override_settings(**DIRECTORY)
class AccountDirectoryCategoryTests(OnboardingBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        w = cls.w
        accounts = Service.objects.create(service_code="accounts", service_name="Accounts")
        Service.objects.create(service_code="access_control", service_name="Access Control")
        read = Permission.objects.create(service=accounts, permission_code="accounts.school_accounts.read",
                                         permission_name="read", module_name="school_accounts", action_name="read")
        RolePermission.objects.create(role=w.roles["Admin"], permission=read)
        cls.custom = Role.objects.create(role_name="Org Moderator")  # a permitted custom role
        cls.dual = w.account("MT02-DUAL", "Student", "Instructor")
        cls.student_treasurer = w.account("MT02-STREAS", "Student", "Treasurer")
        cls.inactive = w.account("MT02-INACT", "Student", active=False)
        cls.custom_instructor = w.account("MT02-ICUST", "Instructor")
        AccountRole.objects.create(account=cls.custom_instructor, role=cls.custom)
        cls.second_admin = w.account("MT02-ADMIN2", "Instructor", "Admin")  # MT-02.01: listed as an Instructor
        cls.tsa_student = w.account("MT02-TSA", "Student", "Admin", "Technical Super Admin")
        cls.ssg_student = w.account("MT02-SSG", "Student", "SSG Advisor")
        cls.framework = w.account("MT02-FW", "Student", "Instructor", is_staff=True)  # framework: never listed
        cls.pending = w.account("MT02-PEND", "Student", status="Pending", active=False)
        names = {w.student: ("Ana", "Regular"), w.student2: ("Ben", "Irregular"), cls.dual: ("Dina", "Dual"),
                 cls.student_treasurer: ("Tess", "Treasurer"), w.instructor: ("Maria", "Santos")}
        for account, (first, last) in names.items():
            UserProfile.objects.create(account=account, first_name=first, last_name=last)

    def setUp(self):
        cache.clear()
        self.client = client_for(self.w.admin)

    def listing(self, expect=200, **query):
        reply = self.client.get(API, query)
        self.assertEqual(reply.status_code, expect, reply.content)
        return reply.json()

    def ids(self, body):
        return [row["account_id"] for row in body["results"]]

    def by_id(self, body):
        return {row["account_id"]: row for row in body["results"]}

    def test_categories_follow_actual_assigned_roles_with_exact_fields(self):
        students = self.listing(category="student")
        self.assertEqual(set(students), {"results", "page", "page_size", "has_next", "category", "current_semester",
                                         "unclassified_count"})
        self.assertEqual(set(self.ids(students)), {self.w.student.pk, self.w.student2.pk, self.dual.pk,
                                                   self.student_treasurer.pk, self.inactive.pk, self.tsa_student.pk,
                                                   self.ssg_student.pk})
        for row in students["results"]:
            self.assertEqual(set(row), ITEM | {"class_section"})
        rows = self.by_id(students)
        self.assertEqual(rows[self.student_treasurer.pk]["roles"], ["Student", "Treasurer"])  # every assigned role
        self.assertEqual(rows[self.dual.pk]["roles"], ["Instructor", "Student"])
        self.assertEqual(rows[self.tsa_student.pk]["roles"], ["Admin", "Student", "Technical Super Admin"])
        self.assertEqual(rows[self.ssg_student.pk]["roles"], ["SSG Advisor", "Student"])
        self.assertEqual(rows[self.w.student.pk]["full_name"], "Ana Regular")
        instructors = self.listing(category="instructor")
        self.assertEqual(set(instructors), {"results", "page", "page_size", "has_next", "category", "unclassified_count"})
        self.assertEqual(set(self.ids(instructors)), {self.w.instructor.pk, self.w.instructor2.pk, self.dual.pk,
                                                      self.custom_instructor.pk, self.second_admin.pk})
        for row in instructors["results"]:
            self.assertEqual(set(row), ITEM)  # no Class Section column for Instructors
        self.assertEqual(self.by_id(instructors)[self.custom_instructor.pk]["roles"], ["Instructor", "Org Moderator"])
        self.assertEqual(self.by_id(instructors)[self.second_admin.pk]["roles"], ["Admin", "Instructor"])
        # Never framework or Pending accounts, a role-less table entry or a duplicate record within a table.
        everything = self.ids(students) + self.ids(instructors)
        self.assertNotIn(self.framework.pk, everything)
        self.assertNotIn(self.pending.pk, everything)
        self.assertNotIn(self.w.admin.pk, everything)  # Admin only: neither table's role
        self.assertEqual(everything.count(self.dual.pk), 2)
        for body in (students, instructors):
            self.assertEqual(len(set(self.ids(body))), len(body["results"]))
        # The Treasurer-only and Admin-only accounts hold neither table's role: counted, never silently dropped.
        self.assertEqual(students["unclassified_count"], 2)
        self.assertEqual(instructors["unclassified_count"], 2)
        self.assertNotIn(self.w.treasurer.pk, everything)
        self.assertEqual(self.client.get(f"{API}{self.w.treasurer.pk}/").status_code, 200)  # still reachable directly

    def test_without_a_category_the_original_contract_is_unchanged(self):
        body = self.listing()
        self.assertEqual(set(body), {"results", "page", "page_size", "has_next"})
        self.assertIn(self.w.treasurer.pk, self.ids(body))
        self.assertIn(self.w.admin.pk, self.ids(body))  # MT-02.01: the reviewer's own account
        self.assertIn(self.second_admin.pk, self.ids(body))
        for row in body["results"]:
            self.assertEqual(set(row), ITEM)

    def test_class_section_comes_from_the_finalized_active_semester_only(self):
        idle = self.listing(category="student")
        self.assertIsNone(idle["current_semester"])
        self.assertEqual({r["class_section"]["state"] for r in idle["results"]}, {"unavailable"})
        first = open_semester(self.w, self.cat)["semester_id"]
        regular_steps(self.w.student, self.cat)  # Regular, BSIT - 1A
        finalize(self.w.student)
        offering = SubjectOffering.objects.filter(semester_id=first, section_id=self.cat["sections"]["1-B"]).first()
        irregular_steps(self.w.student2, self.cat, [offering.pk])  # Irregular without a Class Section
        finalize(self.w.student2)
        regular_steps(self.dual, self.cat, section="1-B")  # saved but never finalized
        body = self.listing(category="student")
        self.assertEqual(body["current_semester"], {"label": "First semester", "school_year_label": "2026–2027"})
        sections = {pk: row["class_section"] for pk, row in self.by_id(body).items()}
        self.assertEqual(sections[self.w.student.pk], {"state": "enrolled", "name": "BSIT - 1A"})
        self.assertEqual(sections[self.w.student2.pk], {"state": "no_section", "name": None})
        self.assertEqual(sections[self.dual.pk], {"state": "not_enrolled", "name": None})  # a Draft is not enrollment
        self.assertEqual(sections[self.student_treasurer.pk], {"state": "not_enrolled", "name": None})
        # No active semester: an earlier enrollment is never presented as current.
        deactivate(self.w.admin, first, source=dependencies.DEFAULT_BUNDLE)
        body = self.listing(category="student")
        self.assertIsNone(body["current_semester"])
        self.assertEqual(self.by_id(body)[self.w.student.pk]["class_section"], {"state": "unavailable", "name": None})

    def test_a_newly_activated_semester_never_shows_the_previous_class_section(self):
        open_semester(self.w, self.cat)
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        self.assertEqual(self.by_id(self.listing(category="student"))[self.w.student.pk]["class_section"]["name"], "BSIT - 1A")
        open_semester(self.w, self.cat, 2026, 2)  # activation closes the First semester
        body = self.listing(category="student")
        self.assertEqual(body["current_semester"]["label"], "Second semester")
        self.assertEqual(self.by_id(body)[self.w.student.pk]["class_section"], {"state": "not_enrolled", "name": None})

    def test_search_status_and_pagination_stay_inside_the_selected_category(self):
        open_semester(self.w, self.cat)
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        for q in ("BSIT - 1A", "bsit-1a", "1A", "BSIT"):
            with self.subTest(q=q):
                self.assertEqual(self.ids(self.listing(category="student", q=q)), [self.w.student.pk])
        self.assertEqual(self.ids(self.listing(category="student", q="1B")), [])  # a saved Draft is not a section
        self.assertEqual(self.ids(self.listing(category="student", q="Tess")), [self.student_treasurer.pk])
        self.assertEqual(self.ids(self.listing(category="student", q="MT02-STR")), [self.student_treasurer.pk])
        self.assertEqual(self.ids(self.listing(category="instructor", q="BSIT - 1A")), [])  # no Class Section search
        self.assertEqual(self.ids(self.listing(category="instructor", q="Maria Santos")), [self.w.instructor.pk])
        self.assertEqual(self.ids(self.listing(category="student", status="inactive")), [self.inactive.pk])
        self.assertEqual(self.ids(self.listing(category="instructor", status="inactive")), [])
        for index in range(21):
            self.w.account(f"MT02-PAGE{index:02d}", "Student")
        page_one = self.listing(category="student")
        page_two = self.listing(category="student", page="2")
        self.assertEqual((len(page_one["results"]), page_one["has_next"]), (20, True))
        self.assertEqual((len(page_two["results"]), page_two["has_next"]), (8, False))  # 7 named + 21 page fixtures
        self.assertFalse(set(self.ids(page_one)) & set(self.ids(page_two)))
        self.assertEqual(len(self.listing(category="instructor")["results"]), 5)
        self.assertEqual(self.ids(self.listing(category="student", q="MT02-TSA")), [self.tsa_student.pk])
        self.assertEqual(self.ids(self.listing(category="instructor", q="MT02-ADMIN2")), [self.second_admin.pk])
        for bad in ({"category": "admin"}, {"category": "Student"}, {"category": ""}):
            with self.subTest(bad=bad):
                cache.clear()
                self.assertEqual(self.client.get(API, bad).status_code, 400)

    def test_query_count_does_not_grow_with_the_page(self):
        open_semester(self.w, self.cat)
        regular_steps(self.w.student, self.cat)
        finalize(self.w.student)
        for category in ("student", "instructor"):
            with CaptureQueriesContext(connection) as small:
                self.listing(category=category)
            for index in range(8):
                account = self.w.account(f"MT02-{category[:3].upper()}{index}", category.title(), "Treasurer")
                UserProfile.objects.create(account=account, first_name="Many", last_name=f"Rows{index}")
            cache.clear()
            with CaptureQueriesContext(connection) as large:
                body = self.listing(category=category)
            self.assertGreater(len(body["results"]), 8)
            self.assertEqual(len(large.captured_queries), len(small.captured_queries), category)  # no N+1

    def test_the_signed_in_account_is_listed_and_visibility_never_offers_a_change(self):
        """MT-02.01: a reviewer holding Instructor sees their own row; visible is not changeable."""
        reviewer = client_for(self.second_admin)  # Admin + Instructor; holds the read permission via Admin
        instructors = reviewer.get(API, {"category": "instructor"})
        self.assertEqual(instructors.status_code, 200, instructors.content)
        ids = [row["account_id"] for row in instructors.json()["results"]]
        self.assertEqual(ids.count(self.second_admin.pk), 1)
        self.assertNotIn(self.second_admin.pk, [row["account_id"] for row in reviewer.get(API, {"category": "student"})
                                                .json()["results"]])  # categorized by assigned roles only
        for target, reason in ((self.second_admin, "own_account"), (self.tsa_student, "privileged_account"),
                               (self.w.admin, "privileged_account"), (self.ssg_student, None), (self.dual, None)):
            with self.subTest(target=target.school_id):
                cache.clear()
                detail = reviewer.get(f"{API}{target.pk}/")
                self.assertEqual(detail.status_code, 200, detail.content)
                self.assertEqual(detail.json()["protection"], reason)
                self.assertEqual(detail["X-Workspace-Available-Actions"], "")  # status writes are not mounted here
        for target in (self.framework, self.pending):
            self.assertEqual(reviewer.get(f"{API}{target.pk}/").status_code, 404)
        for action in ("suspend", "activate"):
            self.assertEqual(reviewer.post(f"{API}{self.tsa_student.pk}/{action}/").status_code, 404)  # never mounted

    def test_authorization_eligibility_and_role_context_are_unchanged(self):
        for account in (self.w.student, self.w.instructor, self.w.treasurer):
            self.assertEqual(client_for(account).get(API, {"category": "student"}).status_code, 403)
        self.assertEqual(Client().get(API, {"category": "student"}).status_code, 401)
        with override_settings(WORKSPACE_ACCOUNT_DIRECTORY_ENABLED=False):
            self.assertEqual(self.client.get(API, {"category": "student"}).status_code, 503)
        with override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True, MIDDLEWARE=MIDDLEWARE):
            # The dual account choosing its Instructor context never changes how the directory classifies it.
            own = client_for(self.dual)
            session = own.session
            session[SESSION_ROLE_KEY] = self.w.roles["Instructor"].pk
            session.save()
            reviewer = client_for(self.w.admin)
            session = reviewer.session
            session[SESSION_ROLE_KEY] = self.w.roles["Admin"].pk
            session.save()
            for category in ("student", "instructor"):
                reply = reviewer.get(API, {"category": category})
                self.assertEqual(reply.status_code, 200, reply.content)
                self.assertIn(self.dual.pk, [row["account_id"] for row in reply.json()["results"]])
