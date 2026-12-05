"""WF-11.01 academic-period routes (all default-off; see apps.academic.api)."""

from django.urls import include, path

from . import configuration_api as c
from . import student_api as st
from .api import (
    CurrentAcademicPeriodView, SchoolYearCollectionView, SchoolYearDeleteView, SchoolYearHistoryView, SemesterActivationView,
    SemesterArchiveView, SemesterClosureView, SemesterCorrectionView, SemesterDatesView, SemesterDeactivationView,
    SemesterReactivationView,
)

configuration_urls = [
    path("courses/", c.CourseCollection.as_view(), name="academic-config-courses"),
    path("courses/<int:course_id>/", c.CourseDetail.as_view(), name="academic-config-course"),
    path("courses/<int:course_id>/status/", c.CourseStatus.as_view(), name="academic-config-course-status"),
    path("courses/<int:course_id>/delete/", c.CourseDelete.as_view(), name="academic-config-course-delete"),
    path("subjects/", c.SubjectCollection.as_view(), name="academic-config-subjects"),
    path("subjects/<int:subject_id>/", c.SubjectDetail.as_view(), name="academic-config-subject"),
    path("subjects/<int:subject_id>/status/", c.SubjectStatus.as_view(), name="academic-config-subject-status"),
    path("subjects/<int:subject_id>/delete/", c.SubjectDelete.as_view(), name="academic-config-subject-delete"),
    path("sections/", c.SectionCollection.as_view(), name="academic-config-sections"),
    path("sections/advisers/", c.SectionAdvisers.as_view(), name="academic-config-section-advisers"),
    path("sections/<int:section_id>/", c.SectionDetail.as_view(), name="academic-config-section"),
    path("sections/<int:section_id>/status/", c.SectionStatus.as_view(), name="academic-config-section-status"),
    path("sections/<int:section_id>/delete/", c.SectionDelete.as_view(), name="academic-config-section-delete"),
    path("curricula/", c.CurriculumCollection.as_view(), name="academic-config-curricula"),
    path("curricula/<int:curriculum_id>/", c.CurriculumDetail.as_view(), name="academic-config-curriculum"),
    path("curricula/<int:curriculum_id>/publish/", c.CurriculumPublish.as_view(), name="academic-config-curriculum-publish"),
    path("curricula/<int:curriculum_id>/retire/", c.CurriculumRetire.as_view(), name="academic-config-curriculum-retire"),
    path("curricula/<int:curriculum_id>/delete/", c.CurriculumDelete.as_view(), name="academic-config-curriculum-delete"),
    path("semesters/", c.SemesterLookup.as_view(), name="academic-config-semesters"),
    # Read-only internal class records (AC-V03: no standalone offering writes).
    path("offerings/", c.OfferingCollection.as_view(), name="academic-config-offerings"),
    path("readiness/", c.AcademicReadiness.as_view(), name="academic-config-readiness"),
    path("offerings/<int:offering_id>/", c.OfferingDetail.as_view(), name="academic-config-offering"),
    path("offerings/<int:offering_id>/instructor/", c.OfferingInstructor.as_view(), name="academic-config-instructor"),
    path("offerings/<int:offering_id>/mis-code/", c.OfferingMisCode.as_view(), name="academic-config-offering-mis-code"),
    path("offerings/<int:offering_id>/instructor/end/", c.OfferingInstructorEnd.as_view(),
         name="academic-config-instructor-end"),
    path("offerings/<int:offering_id>/instructor/history/", c.OfferingInstructorHistory.as_view(),
         name="academic-config-instructor-history"),
    # Instructor Subject Assignments (AC-V05).
    path("instructors/", c.InstructorLookup.as_view(), name="academic-config-instructors"),
    path("assignments/", c.AssignmentCollection.as_view(), name="academic-config-assignments"),
    path("assignments/subjects/", c.SubjectAssignmentList.as_view(), name="academic-config-subject-assignments"),
    path("assignments/subject-options/", c.AssignmentSubjectOptions.as_view(),
         name="academic-config-assignment-subject-options"),
    path("assignments/sections/", c.AssignmentSections.as_view(), name="academic-config-assignment-sections"),
    path("assignments/instructors/<int:instructor_account_id>/", c.InstructorOfferings.as_view(),
         name="academic-config-instructor-offerings"),
    path("history/<str:kind>/<int:entity_id>/", c.RecordHistory.as_view(), name="academic-config-history"),
]

onboarding_urls = [
    path("status/", st.OnboardingStatusView.as_view(), name="academic-onboarding-status"),
    path("context/", st.OnboardingContextView.as_view(), name="academic-onboarding-context"),
    path("subject-options/", st.OnboardingSubjectOptionsView.as_view(), name="academic-onboarding-subject-options"),
    path("type/", st.OnboardingTypeView.as_view(), name="academic-onboarding-type"),
    path("academic-info/", st.OnboardingAcademicInfoView.as_view(), name="academic-onboarding-academic-info"),
    path("subjects/", st.OnboardingSubjectsView.as_view(), name="academic-onboarding-subjects"),
    path("review/", st.OnboardingReviewView.as_view(), name="academic-onboarding-review"),
    path("finalize/", st.OnboardingFinalizeView.as_view(), name="academic-onboarding-finalize"),
    path("my-semester/", st.MySemesterView.as_view(), name="academic-onboarding-my-semester"),
    path("my-history/", st.MyHistoryView.as_view(), name="academic-onboarding-my-history"),
    # MT-01 Enrollment Verification: own finalized records by School Year (read only).
    path("my-enrollments/", st.MyEnrollmentsView.as_view(), name="academic-onboarding-my-enrollments"),
]

teaching_urls = [
    # Instructor's own current offerings and enrolled students (WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED).
    path("my-offerings/", st.MyTeachingOfferingsView.as_view(), name="academic-teaching-my-offerings"),
    path("my-offerings/<int:offering_id>/students/", st.MyOfferingStudentsView.as_view(),
         name="academic-teaching-offering-students"),
]

verification_urls = [
    path("students/", st.StudentSearchView.as_view(), name="academic-verification-students"),
    path("students/<int:student_account_id>/", st.StudentRecordView.as_view(), name="academic-verification-student"),
    path("evidence/", st.EvidenceRecordView.as_view(), name="academic-verification-evidence"),
    path("evidence/<int:evidence_id>/revoke/", st.EvidenceRevokeView.as_view(),
         name="academic-verification-evidence-revoke"),
    path("gaps/", st.GapRecordView.as_view(), name="academic-verification-gaps"),
    path("gaps/<int:gap_id>/revoke/", st.GapRevokeView.as_view(), name="academic-verification-gap-revoke"),
    # WF11-D14 (WORKSPACE_HISTORICAL_PARTICIPATION_CORRECTION_ENABLED).
    path("historical-participation/", st.HistoricalPreviewView.as_view(), name="academic-historical-preview"),
    path("historical-participation/confirm/", st.HistoricalCorrectView.as_view(), name="academic-historical-confirm"),
]

urlpatterns = [
    path("school-years/", SchoolYearCollectionView.as_view(), name="academic-school-years"),
    path("school-years/<int:school_year_id>/delete/", SchoolYearDeleteView.as_view(),
         name="academic-school-year-delete"),
    path("school-years/<int:school_year_id>/history/", SchoolYearHistoryView.as_view(),
         name="academic-school-year-history"),
    path("semesters/<int:semester_id>/dates/", SemesterDatesView.as_view(), name="academic-semester-dates"),
    # GET preview (base gate) / POST confirmation (WORKSPACE_ACADEMIC_PERIOD_TRANSITIONS_ENABLED).
    path("semesters/<int:semester_id>/activation/", SemesterActivationView.as_view(),
         name="academic-semester-activation"),
    path("semesters/<int:semester_id>/closure/", SemesterClosureView.as_view(), name="academic-semester-closure"),
    path("semesters/<int:semester_id>/archive/", SemesterArchiveView.as_view(), name="academic-semester-archive"),
    # AC-V04 reversible deactivation / reactivation (same transitions switch).
    path("semesters/<int:semester_id>/deactivation/", SemesterDeactivationView.as_view(),
         name="academic-semester-deactivation"),
    path("semesters/<int:semester_id>/reactivation/", SemesterReactivationView.as_view(),
         name="academic-semester-reactivation"),
    # GET impact preview / POST reasoned edit (WORKSPACE_ACADEMIC_PERIOD_CORRECTIONS_ENABLED).
    path("semesters/<int:semester_id>/corrections/", SemesterCorrectionView.as_view(),
         name="academic-semester-corrections"),
    # Read-only current period for every academic.catalogue.read holder (WORKSPACE_ACADEMIC_CATALOGUE_ENABLED).
    path("catalogue/current-period/", CurrentAcademicPeriodView.as_view(), name="academic-catalogue-current-period"),
    # Academic configuration (WORKSPACE_ACADEMIC_CONFIGURATION_ENABLED; area write switches).
    path("config/", include(configuration_urls)),
    # Student Semester Onboarding (WORKSPACE_STUDENT_ONBOARDING_ENABLED; finalization switch separate).
    path("onboarding/", include(onboarding_urls)),
    # Instructor class lists (WORKSPACE_INSTRUCTOR_CLASS_LISTS_ENABLED).
    path("teaching/", include(teaching_urls)),
    # School Admin official verification (WORKSPACE_ENROLLMENT_VERIFICATION_ENABLED).
    path("verification/", include(verification_urls)),
]
