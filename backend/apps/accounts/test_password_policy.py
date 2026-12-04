import json
from pathlib import Path

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from .models import Account
from .password_policy import assess_password


class PasswordPolicyTests(SimpleTestCase):
    def test_shared_browser_contract(self):
        fixtures = Path(__file__).resolve().parents[3] / "frontend/tests/fixtures/password-policy.json"
        for index, row in enumerate(json.loads(fixtures.read_text(encoding="utf-8"))):
            with self.subTest(case=index):
                identity = row.get("identity", {})
                self.assertEqual(assess_password(row["password"], **identity), (row["level"], row["issue"]))
                user = Account(school_id=identity.get("school_id", ""), email=identity.get("email"))
                user.first_name = identity.get("first_name", "")
                if row["issue"]:
                    with self.assertRaises(ValidationError):
                        validate_password(row["password"], user=user)
                else:
                    validate_password(row["password"], user=user)

    def test_maximum_counts_unicode_characters(self):
        password = "marble owl watches the tide".ljust(128, "🌵")
        self.assertEqual(assess_password(password), ("Strong", None))
        self.assertEqual(assess_password(password + "🌵"), ("Weak", "length"))
