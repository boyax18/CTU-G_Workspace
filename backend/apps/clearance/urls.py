from django.urls import path, re_path

from . import appointment_api as appointments
from . import clearance_api as clearance

urlpatterns = [
    path("signatory-configuration/", appointments.AppointmentPeriods.as_view(), name="clearance-appointment-periods"),
    path("signatory-configuration/<int:semester_id>/", appointments.AppointmentConfiguration.as_view(),
         name="clearance-appointment-configuration"),
    path("signatory-configuration/<int:semester_id>/candidates/", appointments.AppointmentCandidates.as_view(),
         name="clearance-appointment-candidates"),
    path("signatory-configuration/<int:semester_id>/history/", appointments.AppointmentHistory.as_view(),
         name="clearance-appointment-history"),
    path("signatory-configuration/<int:semester_id>/assign/", appointments.AssignAppointment.as_view(),
         name="clearance-appointment-assign"),
    path("signatory-configuration/<int:semester_id>/recover-pending/", appointments.AssignAppointment.as_view(recovery=True),
         name="clearance-appointment-recover-pending"),
    path("signatory-configuration/<int:semester_id>/copy/", appointments.CopyAppointments.as_view(),
         name="clearance-appointment-copy"),
    # WF-06 Phase 3 (CL-03 to CL-08); every route default-off (503 while its switch is off).
    path("my-clearance/", clearance.MyClearance.as_view(), name="clearance-my-clearance"),
    path("my-clearance/<int:clearance_id>/request/", clearance.RequestClearance.as_view(), name="clearance-my-request"),
    path("my-clearance/<int:clearance_id>/recover/", clearance.RecoverAutomatic.as_view(), name="clearance-my-recover"),
    path("my-clearance/<int:clearance_id>/document/", clearance.ClearanceDocument.as_view(),
         name="clearance-my-document"),
    path("my-clearance/<int:clearance_id>/completions/<int:sequence>/document/",
         clearance.ClearanceCompletionDocument.as_view(), name="clearance-my-completion-document"),
    path("my-clearance/<int:clearance_id>/document/signatures/<int:signoff_id>/",
         clearance.ClearanceDocumentSignature.as_view(), name="clearance-my-document-signature"),
    path("reviews/periods/", clearance.ReviewPeriods.as_view(), name="clearance-reviews-periods"),
    path("reviews/requests/<int:request_id>/", clearance.ReviewRequest.as_view(), name="clearance-reviews-request"),
    path("reviews/requests/<int:request_id>/decision/", clearance.ReviewDecision.as_view(),
         name="clearance-reviews-decision"),
    path("reviews/batch-approve/", clearance.ReviewBatchApprove.as_view(), name="clearance-reviews-batch"),
    re_path(r"^reviews/(?P<queue>subject|departmental|advisory)/$", clearance.ReviewQueue.as_view(),
            name="clearance-reviews-queue"),
    path("monitoring/options/", clearance.MonitoringOptions.as_view(), name="clearance-monitoring-options"),
    path("monitoring/", clearance.MonitoringList.as_view(), name="clearance-monitoring-list"),
    path("monitoring/<int:clearance_id>/", clearance.MonitoringDetail.as_view(), name="clearance-monitoring-detail"),
]
