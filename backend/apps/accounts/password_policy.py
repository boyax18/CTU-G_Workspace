"""Strength policy for new passwords, invoked through Django's validators."""

import re
import unicodedata

from django.core.exceptions import ValidationError
from django.views.decorators.debug import sensitive_variables
from zxcvbn import scoring, zxcvbn

MIN_LENGTH = 8
MAX_LENGTH = 128
LENGTH_HINT = "Use 8 to 128 characters."
PERSONAL_HINT = "Avoid using your CTU-G ID, email or name."
WEAK_HINT = "Use a less predictable password."

# Match the browser's date-scoring reference independently of time zone or uptime.
scoring.REFERENCE_YEAR = 2017


def _compact(value):
    return "".join(char for char in unicodedata.normalize("NFKC", value).lower() if char.isalnum())


@sensitive_variables("password", "candidate", "compact", "score")
def assess_password(password, *, school_id="", email="", first_name="", last_name=""):
    """Return a strength level and a safe error code, if any."""
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        return "Weak", "length"
    if re.search(r"[\x00\ud800-\udfff]", password):
        return "Weak", "invalid"

    candidate = unicodedata.normalize("NFKC", password)
    if len(candidate) > MAX_LENGTH:
        candidate = password
    candidate = candidate.strip(" ")
    if not candidate:
        return "Weak", "predictable"
    compact = _compact(candidate)
    local_part = email.split("@", 1)[0].split("+", 1)[0]
    identifiers = map(_compact, (school_id, f"ctug {school_id}" if school_id else "", email,
                                 local_part, first_name, last_name, first_name + last_name))
    for identifier in filter(None, identifiers):
        if compact == identifier or (len(identifier) >= 4 and re.fullmatch(
            rf"[0-9]{{0,4}}{re.escape(identifier)}[0-9]{{0,4}}", compact
        )):
            return "Weak", "personal"

    score = zxcvbn(candidate, max_length=MAX_LENGTH)["score"]
    if score < 2:
        return "Weak", "predictable"
    return ("Strong" if score == 4 else "Medium"), None


class WorkspacePasswordValidator:
    @sensitive_variables("password")
    def validate(self, password, user=None):
        _, issue = assess_password(
            password,
            school_id=getattr(user, "school_id", "") or "",
            email=getattr(user, "email", "") or "",
            first_name=getattr(user, "first_name", "") or "",
            last_name=getattr(user, "last_name", "") or "",
        )
        if issue:
            messages = {"length": LENGTH_HINT, "personal": PERSONAL_HINT, "predictable": WEAK_HINT,
                        "invalid": "This password contains an invalid character."}
            raise ValidationError(messages[issue], code=f"password_{issue}")

    def get_help_text(self):
        return f"{LENGTH_HINT} {WEAK_HINT}"
