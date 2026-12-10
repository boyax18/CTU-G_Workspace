"""WF-06 Phase 3 Workspace session API under ``api/v1/clearance/`` (CL-03 to CL-08; every route default-off).

Reuses the Workspace API conventions: direct Django session, explicit CSRF on POST, the bounded duplicate-key-refusing
JSON parser, no-store responses, fixed error codes and per-account throttles. Authorization, ownership, assignment,
settlement and every state are decided by apps.clearance (access, student, reviews, monitoring); nothing submitted by
the client (student, signatory, role, status, settlement or time) is trusted. POST routes are never retried by the
client automatically.

* ``my-clearance/...``  - the Student's own clearance, request, recovery and document (WORKSPACE_CLEARANCE_STUDENT_ENABLED);
* ``reviews/...``       - signatory queues (WORKSPACE_CLEARANCE_REVIEWS_ENABLED) and decisions (also
                          WORKSPACE_CLEARANCE_DECISIONS_ENABLED);
* ``monitoring/...``    - School Admin read-only monitoring (WORKSPACE_CLEARANCE_MONITORING_ENABLED).
"""

from django.db import DatabaseError
from django.http import HttpResponse
from rest_framework import exceptions
from rest_framework.response import Response

from apps.academic.api import AcademicPeriodAPI, _AccountThrottle, _error
from apps.accounts.session_auth import FileResponseNegotiation, WorkspaceSessionAPI

from . import access, monitoring, reviews, student

FIELD_MESSAGES = {
    "clearance_id": "Choose one of your clearances.",
    "requirement_ids": "Choose requirements from the list.",
    "request_id": "Choose a request from the list.",
    "request_ids": "Choose between 1 and 40 requests.",
    "signoff_id": "Choose a signature from the document.",
    "queue": "Choose Subject, Departmental or Advisory signatories.",
    "status": "Choose a status from the list.",
    "semester_id": "Choose an academic period from the list.",
    "school_year_id": "Choose the school year of the selected semester.",
    "course_id": "Choose a course from the list.",
    "section_id": "Choose a class section from the list.",
    "filter": "Choose a filter from the list.",
    "page": "Invalid page.",
    "q": "Search with up to 60 characters.",
    "decision": "Choose Approve or Reject.",
    "confirmed": "Confirm this decision to continue.",
    "remarks": "Enter the reason for the rejection, up to 500 characters.",
}
FIELD_CODE_MESSAGES = {
    ("remarks", "required"): "Enter the reason for the rejection.",
    ("remarks", "not_allowed"): "Remarks are recorded only for rejections.",
}
CONFLICT_MESSAGES = {
    "period_archived": "Archived semesters are protected. Their clearance records can no longer change.",
    "already_cleared": "This clearance is already complete.",
    "settlement_required": "The organizational fee must be fully and validly settled first.",
    "nothing_to_request": "There is nothing to request right now.",
    "not_requestable": "One or more requirements cannot be requested now. Reload and try again.",
    "already_decided": "This request was already decided. Reload to see the current state.",
    "state_changed": "The clearance changed. Reload and try again.",
    "not_signatory": "You are not the assigned signatory of this requirement.",
    "assignment_changed": "Your assignment for this requirement changed. It can no longer be decided by you.",
    "signature_required": "Save your signature in My signature before approving.",
    "prerequisites_incomplete": "Every other clearance requirement must be signed before the final approval.",
    "signatory_unresolved": "This requirement has no assigned signatory yet.",
    "signatory_conflict": "A Student cannot sign their own clearance requirement.",
}
DENIED = {
    "student_context_required": "Switch to your Student role to view your clearance.",
    "role_context_required": "Switch to the role that holds this clearance responsibility.",
}


class ReadThrottle(_AccountThrottle):
    scope = "workspace_clearance_read"
    rate = "180/min"


class WriteThrottle(_AccountThrottle):
    scope = "workspace_clearance_write"
    rate = "40/min"


class ClearanceAPI(AcademicPeriodAPI):
    gate = staticmethod(access.student_enabled)

    def initial(self, request, *args, **kwargs):
        if not self.gate():
            raise access.ClearanceUnavailable()
        WorkspaceSessionAPI.initial(self, request, *args, **kwargs)  # skip the academic-period gate; keep CSRF

    def get_throttles(self):
        return [WriteThrottle()] if self.request.method == "POST" else [ReadThrottle()]

    def handle_exception(self, exc):
        if isinstance(exc, (access.ClearanceUnavailable, DatabaseError)):
            return _error("clearance_unavailable", "Clearance is unavailable.", 503)
        if isinstance(exc, access.ClearanceDenied):
            return _error("access_denied", DENIED.get(exc.reason, "You cannot use this clearance feature."), 403,
                          reason=exc.reason)
        if isinstance(exc, access.ClearanceNotFound):
            return _error("not_found", "The requested clearance record is unavailable.", 404)
        if isinstance(exc, access.ClearanceInvalid):
            fields = {name: [FIELD_CODE_MESSAGES.get((name, code)) or FIELD_MESSAGES.get(name, "Check this value.")]
                      for name, code in exc.fields.items()}
            first = next(((name, code) for name, code in exc.fields.items() if name in FIELD_MESSAGES), None)
            return _error("invalid_request", "Check the submitted clearance details.", 400, fields=fields,
                          reason=f"{first[0]}_{first[1]}"[:40] if first else "invalid")
        if isinstance(exc, access.ClearanceConflict):
            details = {k: v for k, v in exc.details.items() if k == "problem" and isinstance(v, str)}
            return _error("clearance_conflict", CONFLICT_MESSAGES.get(exc.reason, CONFLICT_MESSAGES["state_changed"]),
                          409, reason=exc.reason, **details)
        if isinstance(exc, (exceptions.ValidationError, exceptions.ParseError)):
            return _error("invalid_request", "Check the submitted clearance details.", 400)
        return super().handle_exception(exc)

    @staticmethod
    def query(request, *fields):
        params = request.query_params
        if set(params) - set(fields) or any(len(values) != 1 for _, values in params.lists()):
            raise exceptions.ValidationError("Unsupported query fields.")
        return {name: params.get(name) for name in fields}


def _png(data, digest):
    response = HttpResponse(data, content_type="image/png")
    response["Content-Disposition"] = "inline"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response["Cross-Origin-Resource-Policy"] = "same-origin"
    response["Cache-Control"] = "no-store"
    response["ETag"] = f'"{digest}"'
    return response


# ---- CL-03/05 the Student's own clearance -----------------------------------------------------------------------

class MyClearance(ClearanceAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        q = self.query(request, "clearance_id")
        return Response(student.my_clearance(actor=self.actor(request), clearance_id=q["clearance_id"]))


class RequestClearance(ClearanceAPI):
    http_method_names = ["post", "options"]

    def post(self, request, clearance_id):
        self.query(request)
        body = self.body(request, frozenset({"requirement_ids"}), frozenset())
        return Response(student.request_clearance(actor=self.actor(request), clearance_id=clearance_id,
                                                  requirement_ids=body.get("requirement_ids")), status=201)


class RecoverAutomatic(ClearanceAPI):
    http_method_names = ["post", "options"]

    def post(self, request, clearance_id):
        self.query(request)
        self.body(request, frozenset(), frozenset())
        return Response(student.recover(actor=self.actor(request), clearance_id=clearance_id))


class ClearanceDocument(ClearanceAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, clearance_id):
        self.query(request)
        return Response(student.document(actor=self.actor(request), clearance_id=clearance_id))


class ClearanceCompletionDocument(ClearanceAPI):
    """INT-02: an earlier completion's document (historical evidence; ``validity.valid`` says whether it is current)."""
    http_method_names = ["get", "head", "options"]

    def get(self, request, clearance_id, sequence):
        self.query(request)
        return Response(student.document(actor=self.actor(request), clearance_id=clearance_id, completion=sequence))


class ClearanceDocumentSignature(ClearanceAPI):
    """The exact signature version bound to one approval of the Student's own clearance (private PNG)."""
    http_method_names = ["get", "head", "options"]
    content_negotiation_class = FileResponseNegotiation

    def get(self, request, clearance_id, signoff_id):
        self.query(request)
        return _png(*student.document_signature(actor=self.actor(request), clearance_id=clearance_id,
                                                signoff_id=signoff_id))


# ---- CL-06/07 reviews -------------------------------------------------------------------------------------------

class ReviewsAPI(ClearanceAPI):
    gate = staticmethod(access.reviews_enabled)


class ReviewPeriods(ReviewsAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        self.query(request)
        return Response(reviews.periods(actor=self.actor(request)))


class ReviewQueue(ReviewsAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, queue):
        q = self.query(request, "semester_id", "status", "q", "filter", "page")
        return Response(reviews.queue(actor=self.actor(request), queue=queue, **q))


class ReviewRequest(ReviewsAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request, request_id):
        self.query(request)
        return Response(reviews.request_detail(actor=self.actor(request), request_id=request_id))


class ReviewDecision(ReviewsAPI):
    http_method_names = ["post", "options"]

    def post(self, request, request_id):
        self.query(request)
        body = self.body(request, frozenset({"decision", "remarks", "confirmed"}), frozenset({"decision", "confirmed"}))
        return Response(reviews.decide(actor=self.actor(request), request_id=request_id, decision=body["decision"],
                                       remarks=body.get("remarks"), confirmed=body["confirmed"]))


class ReviewBatchApprove(ReviewsAPI):
    http_method_names = ["post", "options"]

    def post(self, request):
        self.query(request)
        body = self.body(request, frozenset({"request_ids", "confirmed"}))
        return Response(reviews.decide_many(actor=self.actor(request), request_ids=body["request_ids"],
                                            confirmed=body["confirmed"]))


# ---- CL-08 monitoring -------------------------------------------------------------------------------------------

class MonitoringAPI(ClearanceAPI):
    gate = staticmethod(access.monitoring_enabled)
    http_method_names = ["get", "head", "options"]


class MonitoringOptions(MonitoringAPI):
    def get(self, request):
        self.query(request)
        return Response(monitoring.options(actor=self.actor(request)))


class MonitoringList(MonitoringAPI):
    def get(self, request):
        q = self.query(request, "semester_id", "school_year_id", "course_id", "section_id", "status", "q", "page")
        if q["semester_id"] in (None, ""):
            raise access.ClearanceInvalid({"semester_id": "required"})
        return Response(monitoring.clearances(actor=self.actor(request), **q))


class MonitoringDetail(MonitoringAPI):
    def get(self, request, clearance_id):
        self.query(request)
        return Response(monitoring.clearance_detail(actor=self.actor(request), clearance_id=clearance_id))
