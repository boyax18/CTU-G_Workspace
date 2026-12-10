"""MT-04 "My signature" API: the caller's own signature only (default-off WORKSPACE_SIGNATURES_ENABLED).

``api/v1/signatures/me/`` GET (metadata and history, no image bytes) and POST (save or replace);
``me/<id>/image/`` GET (the owner's own version bytes, private, no-store); ``me/deactivate/`` POST. Explicit CSRF
on POST, a bounded duplicate-key-refusing JSON parser (512 KB, enough for a 300 KB PNG data URL), per-account
throttles and fixed error codes. No route accepts another account's identifier.
"""

import json

from django.http import HttpResponse
from rest_framework import exceptions
from rest_framework.parsers import BaseParser
from rest_framework.response import Response

from apps.academic.api import _AccountThrottle
from apps.accounts.session_auth import FileResponseNegotiation, WorkspaceSessionAPI, _workspace_account
from django.contrib.auth import get_user

from . import consent, services
from .services import SignatureConflict, SignatureDenied, SignatureInvalid, SignatureNotFound, SignatureUnavailable

MAX_BODY = 512 * 1024
FIELD_MESSAGES = {
    "image": {"too_large": "Use a signature image of at most 300 KB.",
              "not_png": "Use a PNG or JPEG signature image.", "unsupported": "Use a PNG or JPEG signature image.",
              "corrupt": "The image could not be read. Choose another file.",
              "dimensions": "The signature must be 60 to 1000 pixels wide and 20 to 400 pixels high.",
              "empty": "The signature is empty. Draw or upload your signature.",
              "not_signature": "The image does not look like a signature. Use a signature on a plain background."},
    "source": {"invalid": "Choose Draw or Upload."},
    "expected_current_id": {"invalid": "Reload your signature and try again."},
    "purpose": {"invalid": "Choose a signing consent from the list."},
    "confirmed": {"required": "Confirm the consent statement to continue."},
    "expected_consent_id": {"invalid": "Reload your signing consents and try again."},
}
CONSENT_MESSAGES = {
    "signature_required": "Save your signature before you allow automatic signing.",
    "consent_exists": "This automatic signing consent is already active.",
    "no_consent": "This automatic signing consent is not active.",
    "state_changed": "Your signing consents changed. Reload and try again.",
    "statement_changed": "The consent statement changed. Reload and read it again.",
}


class SignatureJSONParser(BaseParser):
    media_type = "application/json"

    def parse(self, stream, media_type=None, parser_context=None):
        raw = stream.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise exceptions.ParseError("Request body is too large.")

        def pairs(items):
            result = {}
            for key, value in items:
                if key in result:
                    raise ValueError("Duplicate JSON key")
                result[key] = value
            return result

        try:
            return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                              parse_constant=lambda value: (_ for _ in ()).throw(ValueError("constant")))
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise exceptions.ParseError("Provide a valid JSON object.") from exc


class SignatureReadThrottle(_AccountThrottle):
    scope = "workspace_signature_read"
    rate = "120/min"


class SignatureWriteThrottle(_AccountThrottle):
    scope = "workspace_signature_write"
    rate = "20/min"


class SignatureAPI(WorkspaceSessionAPI):
    parser_classes = [SignatureJSONParser]

    def initial(self, request, *args, **kwargs):
        if not services.gate_open():
            raise SignatureUnavailable()
        super().initial(request, *args, **kwargs)

    def get_throttles(self):
        return [SignatureReadThrottle()] if self.request.method in ("GET", "HEAD", "OPTIONS") else [SignatureWriteThrottle()]

    def actor(self, request):
        account = _workspace_account(get_user(request._request))
        if account is None:
            raise exceptions.NotAuthenticated("Workspace session required.")
        return account

    def handle_exception(self, exc):
        def error(code, message, status, **extra):
            return Response({"error": {"code": code, "message": message, **extra}}, status=status)
        if isinstance(exc, SignatureUnavailable):
            return error("signatures_unavailable", "Signature management is not available.", 503)
        if isinstance(exc, SignatureDenied):
            return error("access_denied", "Your current access does not include signature management.", 403)
        if isinstance(exc, SignatureNotFound):
            return error("not_found", "The requested signature is unavailable.", 404)
        if isinstance(exc, SignatureConflict):
            return error("signature_conflict", "The signature changed. Reload and try again.", 409, reason=exc.reason)
        if isinstance(exc, consent.ConsentConflict):
            return error("consent_conflict", CONSENT_MESSAGES[exc.reason], 409, reason=exc.reason)
        if isinstance(exc, SignatureInvalid):
            fields = {name: [FIELD_MESSAGES[name][code]] for name, code in exc.fields.items()
                      if name in FIELD_MESSAGES and code in FIELD_MESSAGES[name]}
            reasons = {name: code for name, code in exc.fields.items() if name in FIELD_MESSAGES}
            # ``reason``: the image refusal code (or the first field's), for clients that read one fixed code.
            return error("invalid_request", "Check the signature.", 400, fields=fields, reasons=reasons,
                         reason=reasons.get("image") or next(iter(reasons.values()), "invalid"))
        if isinstance(exc, exceptions.APIException):
            if isinstance(exc, exceptions.PermissionDenied):  # only the CSRF check raises it outside the services
                return error("csrf_failed", "Security check failed. Refresh the page and try again.", 403)
            code, message = {
                400: ("invalid_request", "Check the submitted signature."),
                401: ("authentication_required", "Sign in to continue."),
                404: ("not_found", "The requested signature is unavailable."),
                405: ("method_not_allowed", "This method is not supported."),
                415: ("unsupported_media_type", "Send application/json."),
                429: ("rate_limited", "Too many requests. Please wait before trying again."),
            }.get(exc.status_code, ("request_failed", "The request could not be completed."))
            return error(code, message, exc.status_code)
        return super().handle_exception(exc)

    @staticmethod
    def body(request, allowed):
        data = request.data
        if type(data) is not dict or set(data) != set(allowed):
            raise exceptions.ValidationError("Provide exactly the documented fields.")
        return data


class MySignatureView(SignatureAPI):
    http_method_names = ["get", "post", "head", "options"]

    def get(self, request):
        if request.query_params:
            raise exceptions.ValidationError("Unsupported query fields.")
        return Response(services.overview(actor=self.actor(request)))

    def post(self, request):
        data = self.body(request, {"image", "source", "expected_current_id"})
        result = services.save(actor=self.actor(request), image=data["image"], source=data["source"],
                               expected_current_id=data["expected_current_id"])
        return Response(result, status=201)


class MySignatureImageView(SignatureAPI):
    http_method_names = ["get", "head", "options"]
    content_negotiation_class = FileResponseNegotiation

    def get(self, request, signature_id):
        if request.query_params:
            raise exceptions.ValidationError("Unsupported query fields.")
        data, digest = services.image_for_owner(actor=self.actor(request), signature_id=signature_id)
        response = HttpResponse(data, content_type="image/png")
        response["Content-Disposition"] = "inline"
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"
        response["Cross-Origin-Resource-Policy"] = "same-origin"
        response["ETag"] = f'"{digest}"'
        return response


class DeactivateSignatureView(SignatureAPI):
    http_method_names = ["post", "options"]

    def post(self, request):
        data = self.body(request, {"expected_current_id"})
        return Response(services.deactivate(actor=self.actor(request), expected_current_id=data["expected_current_id"]))


class ConsentAPI(SignatureAPI):
    """CL-04 own signing consents (also needs WORKSPACE_CLEARANCE_AUTOMATIC_SIGNING_ENABLED)."""

    def initial(self, request, *args, **kwargs):
        if not consent.enabled():
            raise SignatureUnavailable()
        super().initial(request, *args, **kwargs)


class MyConsentsView(ConsentAPI):
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        if request.query_params:
            raise exceptions.ValidationError("Unsupported query fields.")
        return Response(consent.overview(actor=self.actor(request)))


class GrantConsentView(ConsentAPI):
    http_method_names = ["post", "options"]

    def post(self, request):
        data = self.body(request, {"purpose", "statement_version", "confirmed"})
        return Response(consent.grant(actor=self.actor(request), purpose=data["purpose"],
                                      statement_version=data["statement_version"], confirmed=data["confirmed"]),
                        status=201)


class RevokeConsentView(ConsentAPI):
    http_method_names = ["post", "options"]

    def post(self, request):
        data = self.body(request, {"purpose", "expected_consent_id"})
        return Response(consent.revoke(actor=self.actor(request), purpose=data["purpose"],
                                       expected_consent_id=data["expected_consent_id"]))
