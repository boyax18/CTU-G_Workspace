"""CL-01 Workspace session API. Authorization lives in the appointment service."""

from rest_framework import exceptions
from rest_framework.response import Response

from apps.academic import services
from apps.academic.api import AcademicPeriodAPI, _AccountThrottle, _error
from apps.accounts.session_auth import WorkspaceSessionAPI

from . import appointments

CONFLICT_MESSAGES = {
    "period_closed": "Closed and Archived semesters keep their appointment history. Choose an open semester.",
    "account_ineligible": "Choose an account currently eligible for this position.",
    "state_changed": "The appointment or semester changed. Reload the configuration and try again.",
    "copy_changed": "The copy options changed. Reload the configuration and review them again.",
    "nothing_to_copy": "There are no eligible appointments to copy into vacant positions.",
    "no_change": "This account already holds the position.",
    "no_pending_requirements": "There are no pending requirements that this account can take over for this position.",
}


class ReadThrottle(_AccountThrottle):
    scope = "workspace_cl01_read"
    rate = "120/min"


class WriteThrottle(_AccountThrottle):
    scope = "workspace_cl01_write"
    rate = "30/min"


class AppointmentAPI(AcademicPeriodAPI):
    def initial(self, request, *args, **kwargs):
        if not appointments.gate_open():
            raise services.AcademicPeriodUnavailable()
        WorkspaceSessionAPI.initial(self, request, *args, **kwargs)

    def get_throttles(self):
        return [WriteThrottle()] if self.request.method == "POST" else [ReadThrottle()]

    def handle_exception(self, exc):
        if isinstance(exc, services.AcademicPeriodUnavailable):
            return _error("signatory_configuration_unavailable", "Signatory configuration is unavailable.", 503)
        if isinstance(exc, services.AcademicPeriodDenied):
            return _error("access_denied", "Signatory configuration requires the authorized Technical Super Admin context.", 403)
        if isinstance(exc, services.AcademicPeriodNotFound):
            return _error("not_found", "The semester is unavailable.", 404)
        if isinstance(exc, services.AcademicPeriodInvalid):
            return _error("invalid_request", "Check the signatory configuration details.", 400,
                          fields={field: ["Check this value."] for field in exc.fields})
        if isinstance(exc, appointments.AppointmentConflict):
            return _error("appointment_conflict", CONFLICT_MESSAGES[exc.reason], 409, reason=exc.reason)
        return super().handle_exception(exc)

    @staticmethod
    def query(request, *fields):
        params = request.query_params
        if set(params) - set(fields) or any(len(values) != 1 for _, values in params.lists()):
            raise exceptions.ValidationError("Unsupported query fields.")
        return params


class AppointmentPeriods(AppointmentAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        self.query(request)
        return Response(appointments.periods(actor=self.actor(request)))


class AppointmentConfiguration(AppointmentAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, semester_id):
        self.query(request)
        return Response(appointments.configuration_for(actor=self.actor(request), semester_id=semester_id))


class AppointmentCandidates(AppointmentAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, semester_id):
        query = self.query(request, "position", "q")
        return Response(appointments.search(actor=self.actor(request), semester_id=semester_id,
                                            position=query.get("position"), query=query.get("q")))


class AppointmentHistory(AppointmentAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, semester_id):
        page = self.query(request, "page").get("page", "1")
        if len(page) > 3 or not page.isascii() or not page.isdecimal():
            raise services.AcademicPeriodInvalid({"page": "invalid"})
        return Response(appointments.history(actor=self.actor(request), semester_id=semester_id, page=int(page)))


class AssignAppointment(AppointmentAPI):
    http_method_names = ["post", "options"]
    recovery = False

    def post(self, request, semester_id):
        self.query(request)
        body = self.body(request, {"position", "account_id", "expected_appointment_id"})
        return Response(appointments.assign(actor=self.actor(request), semester_id=semester_id,
                                            recovery=self.recovery, **body))


class CopyAppointments(AppointmentAPI):
    http_method_names = ["post", "options"]

    def post(self, request, semester_id):
        self.query(request)
        body = self.body(request, {"source_semester_id", "expected_appointment_ids"})
        return Response(appointments.copy_previous(actor=self.actor(request), semester_id=semester_id, **body))
