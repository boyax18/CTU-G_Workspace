"""MT-04 permission-based signature management and the reusable clearance signing integration.

Run: python manage.py test apps.signatures.test_mt04_signatures --settings=config.test_settings --noinput
Disposable MySQL only; synthetic accounts and records. Images are generated in-process by a tiny standard-library
PNG encoder (every PNG filter type is exercised, so the validator's decoder is proven against the encoder).
Clearance requirements come from a real Enrollment Verification finalization (apps.academic test world).
"""

import json
import math
import struct
import threading
import zlib
from base64 import b64encode
from hashlib import sha256

from django.conf import settings
from django.core.cache import cache
from django.db import connections
from django.db.models import ProtectedError
from django.test import Client, SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from apps.academic.test_student_onboarding import ONBOARD, OnboardingWorld, build_catalogue, finalize, open_semester, regular_steps
from apps.access_control.models import AccountPermission, AccountRole, Permission, Role, RolePermission
from apps.accounts.active_role_context import SESSION_ROLE_KEY, bind_role_scope
from apps.accounts.models import Account
from apps.clearance.models import ClearanceRequirement, RequirementKind, RequirementSignoff

from . import png, services, signing
from .models import Signature, SignatureAuditLog

ROOT = "/api/v1/signatures/"
TOKEN = "s" * 32
SIGN = dict(WORKSPACE_SIGNATURES_ENABLED=True)
CONTEXT = dict(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True,
               MIDDLEWARE=[*settings.MIDDLEWARE, "apps.accounts.active_role_context.ActiveRoleContextMiddleware"])


# ---- A minimal PNG encoder (test only) --------------------------------------------------------------------

def _chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def _filter(kind, row, prior, bpp):
    out = bytearray(len(row))
    for i, value in enumerate(row):
        a = row[i - bpp] if i >= bpp else 0
        b = prior[i]
        c = prior[i - bpp] if i >= bpp else 0
        if kind == 0:
            predictor = 0
        elif kind == 1:
            predictor = a
        elif kind == 2:
            predictor = b
        elif kind == 3:
            predictor = (a + b) >> 1
        else:
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            predictor = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
        out[i] = (value - predictor) & 0xFF
    return bytes(out)


def make_png(width=300, height=100, *, ink=True, color_type=6, fill=False, filters=(0, 1, 2, 3, 4), extra=b"",
             depth=8, interlace=0):
    channels = png.CHANNELS[color_type]
    rows = []
    for y in range(height):
        row = bytearray()
        for x in range(width):
            on = fill or (ink and 15 <= x <= width - 15 and abs(y - height // 2 - int(height / 5 * math.sin(x / 17))) <= 1)
            if color_type == 6:
                row += bytes((20, 20, 60, 255)) if on else bytes((255, 255, 255, 0))
            elif color_type == 2:
                row += bytes((20, 20, 60)) if on else bytes((255, 255, 255))
            else:
                row += bytes((30,)) if on else bytes((250,))
        rows.append(bytes(row))
    raw, prior = bytearray(), bytes(width * channels)
    for y, row in enumerate(rows):
        kind = filters[y % len(filters)]
        raw += bytes((kind,)) + _filter(kind, row, prior, channels)
        prior = row
    header = struct.pack(">IIBBBBB", width, height, depth, color_type, 0, 0, interlace)
    return png.SIGNATURE + _chunk(b"IHDR", header) + extra + _chunk(b"IDAT", zlib.compress(bytes(raw))) + _chunk(b"IEND", b"")


def data_url(data):
    return "data:image/png;base64," + b64encode(data).decode("ascii")


class PNGValidationTests(SimpleTestCase):
    def test_every_filter_type_decodes_to_the_same_signature(self):
        sizes = {png.validate(make_png(filters=(kind,))) for kind in range(5)}
        self.assertEqual(sizes, {(300, 100)})
        inks = []
        for kind in range(5):
            data = make_png(filters=(kind,))
            raw = zlib.decompress(data[41:-16])  # IDAT payload: after length+type, before CRC and IEND
            inks.append(png._ink(png._unfilter(raw, 300, 100, 4), 6, b"", b""))
        self.assertEqual(len(set(inks)), 1)
        self.assertGreater(inks[0], png.MIN_INK_PIXELS)
        for color_type in (0, 2):
            self.assertEqual(png.validate(make_png(color_type=color_type)), (300, 100))

    def test_unsafe_empty_and_malformed_images_are_refused_with_fixed_reasons(self):
        valid = make_png()
        cases = {
            "not_png": b"\xff\xd8\xff\xe0" + valid[4:],  # a JPEG header
            "too_large": valid + b"\0" * png.MAX_BYTES,
            "corrupt": valid[:-5] + b"XXXXX",  # bad IEND CRC
            "unsupported": make_png(extra=_chunk(b"tEXt", b"Author\0someone")),  # metadata is never stored
            "dimensions": make_png(width=40, height=100),
            "empty": make_png(ink=False),
            "not_signature": make_png(fill=True),
        }
        for reason, data in cases.items():
            with self.subTest(reason=reason), self.assertRaises(png.PNGRejected) as caught:
                png.validate(data)
            self.assertEqual(caught.exception.reason, reason)
        for data in (valid + b"trailing", valid[:60], b""):
            with self.assertRaises(png.PNGRejected):
                png.validate(data)
        for header_change in (dict(depth=16), dict(interlace=1)):
            with self.subTest(header_change), self.assertRaises(png.PNGRejected):
                png.validate(make_png(**header_change))
        bomb = png.SIGNATURE + _chunk(b"IHDR", struct.pack(">IIBBBBB", 300, 100, 8, 6, 0, 0, 0)) + _chunk(
            b"IDAT", zlib.compress(b"\0" * 10_000_000)) + _chunk(b"IEND", b"")
        with self.assertRaises(png.PNGRejected) as caught:
            png.validate(bomb)  # decompression stops at the exact expected size
        self.assertEqual(caught.exception.reason, "corrupt")


class SignatureWorld:
    def __init__(self, catalogue=False):
        self.w = OnboardingWorld()
        self.cat = build_catalogue(self.w) if catalogue else None  # needs the academic configuration switches
        self.manage = Permission.objects.create(service=self.w.clearance, permission_code=services.MANAGE_CODE,
                                                permission_name="Manage own signing signature", module_name="signatures",
                                                action_name="manage_self")
        RolePermission.objects.create(role=self.w.roles["Instructor"], permission=self.manage)
        self.subject_sign = Permission.objects.create(service=self.w.clearance, permission_code="clearance.subject_requests.sign",
                                                      permission_name="Sign assigned subject clearance",
                                                      module_name="subject_requests", action_name="sign")
        RolePermission.objects.create(role=self.w.roles["Instructor"], permission=self.subject_sign)
        self.org_sign = Permission.objects.create(service=self.w.clearance, permission_code="clearance.organization_requests.sign",
                                                  permission_name="Sign authorized organization clearance",
                                                  module_name="organization_requests", action_name="sign")
        # A permitted custom role (MT-03) with signature and organization signing authority.
        self.librarian = Role.objects.create(role_name="Librarian", description="Library clearance")
        for permission in (self.manage, self.org_sign):
            RolePermission.objects.create(role=self.librarian, permission=permission)
        self.library_student = self.w.account("MT04-LIB", "Student")
        AccountRole.objects.create(account=self.library_student, role=self.librarian)


def client_for(account, role=None):
    client = Client(enforce_csrf_checks=True)
    client.force_login(account)
    if role is not None:
        session = client.session
        session[SESSION_ROLE_KEY] = role.pk
        session.save()
    client.cookies[settings.CSRF_COOKIE_NAME] = TOKEN
    return client


def post(client, path, body):
    return client.post(ROOT + path, data=json.dumps(body), content_type="application/json", HTTP_X_CSRFTOKEN=TOKEN)


@override_settings(**SIGN)
class SignatureManagementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.s = SignatureWorld()
        cls.w = cls.s.w

    def setUp(self):
        cache.clear()

    def save(self, client, data=None, expected=None, source="drawn"):
        return post(client, "me/", {"image": data_url(data or make_png()), "source": source, "expected_current_id": expected})

    def test_create_replace_deactivate_history_and_private_images(self):
        owner = client_for(self.w.instructor)
        self.assertEqual(owner.get(ROOT + "me/").json()["current"], None)
        first = self.save(owner)
        self.assertEqual(first.status_code, 201, first.content)
        v1 = first.json()
        self.assertEqual((v1["version"], v1["is_active"], v1["source"], v1["width"], v1["height"]), (1, True, "drawn", 300, 100))
        image = owner.get(ROOT + f"me/{v1['signature_id']}/image/", HTTP_ACCEPT="image/png")
        self.assertEqual((image.status_code, image["Content-Type"], image["X-Content-Type-Options"]), (200, "image/png", "nosniff"))
        self.assertIn("no-store", image["Cache-Control"])
        self.assertEqual(image.content, Signature.objects.get(pk=v1["signature_id"]).image)
        stale = self.save(owner, make_png(width=320), expected=None)
        self.assertEqual((stale.status_code, stale.json()["error"]["reason"]), (409, "state_changed"))
        second = self.save(owner, make_png(width=320), expected=v1["signature_id"], source="uploaded")
        self.assertEqual(second.status_code, 201, second.content)
        v2 = second.json()
        self.assertEqual((v2["version"], v2["source"], v2["width"]), (2, "uploaded", 320))
        old = Signature.objects.get(pk=v1["signature_id"])
        self.assertEqual((old.is_active, old.active_slot, old.deactivated_at is not None), (False, None, True))
        self.assertEqual(owner.get(ROOT + f"me/{v1['signature_id']}/image/").status_code, 200)  # history stays readable
        overview = owner.get(ROOT + "me/").json()
        self.assertEqual((overview["current"]["signature_id"], [h["version"] for h in overview["history"]]),
                         (v2["signature_id"], [2, 1]))
        self.assertNotIn("image", json.dumps(overview))
        logs = list(SignatureAuditLog.objects.filter(account=self.w.instructor).order_by("pk").values_list(
            "action", "version", "previous_signature_id", "sha256"))
        self.assertEqual(logs, [("created", 1, None, sha256(old.image).hexdigest()),
                                ("replaced", 2, v1["signature_id"], Signature.objects.get(pk=v2["signature_id"]).sha256)])
        off = post(owner, "me/deactivate/", {"expected_current_id": v2["signature_id"]})
        self.assertEqual((off.status_code, off.json()["deactivated"]), (200, True))
        self.assertIsNone(owner.get(ROOT + "me/").json()["current"])
        self.assertEqual(post(owner, "me/deactivate/", {"expected_current_id": v2["signature_id"]}).json()["error"]["reason"],
                         "no_signature")
        self.assertEqual(Signature.objects.filter(account=self.w.instructor).count(), 2)  # nothing deleted
        self.assertEqual(SignatureAuditLog.objects.filter(account=self.w.instructor).last().action, "deactivated")

    def test_ownership_unauthorized_access_and_invalid_uploads(self):
        owner = client_for(self.w.instructor)
        mine = self.save(owner).json()
        other = client_for(self.w.instructor2)
        refused = other.get(ROOT + f"me/{mine['signature_id']}/image/", HTTP_ACCEPT="image/png")
        self.assertEqual((refused.status_code, refused["Content-Type"]), (404, "application/json"))  # never another account's
        self.assertIsNone(other.get(ROOT + "me/").json()["current"])
        self.assertEqual(client_for(self.w.student).get(ROOT + "me/").status_code, 403)  # no effective permission
        self.assertEqual(post(client_for(self.w.student), "me/", {"image": data_url(make_png()), "source": "drawn",
                                                                  "expected_current_id": None}).status_code, 403)
        self.assertEqual(Client().get(ROOT + "me/").status_code, 401)
        for image, reason in ((data_url(make_png(ink=False)), "empty"), (data_url(make_png(fill=True)), "not_signature"),
                              ("data:image/jpeg;base64,/9j/4AAQ", "not_png"), ("data:image/png;base64,@@@", "corrupt"),
                              (data_url(make_png(width=40)), "dimensions")):
            with self.subTest(reason=reason):
                reply = post(other, "me/", {"image": image, "source": "uploaded", "expected_current_id": None})
                error = reply.json()["error"]
                self.assertEqual((reply.status_code, error["reasons"]["image"], error["reason"]), (400, reason, reason))
        self.assertEqual(post(other, "me/", {"image": data_url(make_png()), "source": "pasted",
                                             "expected_current_id": None}).status_code, 400)
        self.assertEqual(post(other, "me/", {"image": data_url(make_png()), "source": "drawn",
                                             "expected_current_id": None, "account_id": self.w.instructor.pk}).status_code, 400)
        no_csrf = other.post(ROOT + "me/", data=json.dumps({"image": data_url(make_png()), "source": "drawn",
                                                            "expected_current_id": None}), content_type="application/json")
        self.assertEqual(no_csrf.status_code, 403)
        self.assertFalse(Signature.objects.filter(account=self.w.instructor2).exists())
        with override_settings(WORKSPACE_SIGNATURES_ENABLED=False):
            self.assertEqual(owner.get(ROOT + "me/").status_code, 503)

    def test_custom_role_context_explicit_deny_and_account_level_ownership(self):
        with override_settings(**CONTEXT):
            library = client_for(self.s.library_student, self.s.librarian)
            self.assertEqual(self.save(library).status_code, 201)  # a custom role with the permission
            student_context = client_for(self.s.library_student, self.w.roles["Student"])
            self.assertEqual(student_context.get(ROOT + "me/").status_code, 403)  # this context lacks the permission
            self.assertEqual(SignatureAuditLog.objects.get(account=self.s.library_student).acting_role_id, self.s.librarian.pk)
        AccountPermission.objects.create(account=self.w.instructor, permission=self.s.manage, effect="Deny")
        self.assertEqual(client_for(self.w.instructor).get(ROOT + "me/").status_code, 403)  # Explicit Deny wins
        # One signature per account, whatever role context created it; ownership never changes.
        dual = self.w.account("MT04-DUAL", "Instructor")
        AccountRole.objects.create(account=dual, role=self.s.librarian)
        with override_settings(**CONTEXT):
            created = self.save(client_for(dual, self.s.librarian)).json()
            listed = client_for(dual, self.w.roles["Instructor"]).get(ROOT + "me/").json()
            self.assertEqual(listed["current"]["signature_id"], created["signature_id"])
        self.assertEqual(Signature.objects.get(pk=created["signature_id"]).account_id, dual.pk)


@override_settings(**ONBOARD, **SIGN, WORKSPACE_CLEARANCE_SIGNING_ENABLED=True)
class ClearanceSigningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.s = SignatureWorld(catalogue=True)
        cls.w = cls.s.w
        open_semester(cls.w, cls.s.cat)
        regular_steps(cls.w.student, cls.s.cat)
        finalize(cls.w.student)
        cls.subject = ClearanceRequirement.objects.filter(kind=RequirementKind.SUBJECT_INSTRUCTOR).first()
        cls.fee = ClearanceRequirement.objects.get(kind=RequirementKind.TREASURER_FEE)

    def setUp(self):
        cache.clear()

    def signature_for(self, account, width=300):
        return services.save(actor=account, image=data_url(make_png(width=width)), source="drawn",
                             expected_current_id=services.overview(actor=account)["current"] and
                             services.overview(actor=account)["current"]["signature_id"])

    def test_signing_requires_permission_assignment_signature_and_confirmation(self):
        signer = self.subject.signatory
        self.assertEqual(signer.pk, self.w.instructor.pk)
        for kwargs, reason in ((dict(actor=signer, requirement_id=self.subject.pk, confirmed=False), "confirmation_required"),
                               (dict(actor=signer, requirement_id=self.subject.pk, confirmed=True), "signature_required"),
                               (dict(actor=self.w.instructor2, requirement_id=self.subject.pk, confirmed=True), "not_signatory"),
                               (dict(actor=self.s.library_student, requirement_id=self.fee.pk, confirmed=True),
                                "signatory_unresolved"),
                               (dict(actor=signer, requirement_id=999999, confirmed=True), "not_found")):
            with self.subTest(reason=reason), self.assertRaises(signing.SigningRefused) as caught:
                signing.sign_requirement(**kwargs)
            self.assertEqual(caught.exception.reason, reason)
        version1 = self.signature_for(signer)
        denial = AccountPermission.objects.create(account=signer, permission=self.s.subject_sign, effect="Deny")
        with self.assertRaises(signing.SigningRefused) as caught:
            signing.sign_requirement(actor=signer, requirement_id=self.subject.pk, confirmed=True)
        self.assertEqual(caught.exception.reason, "not_authorized")  # a signature never grants approval authority
        denial.delete()
        with override_settings(WORKSPACE_CLEARANCE_SIGNING_ENABLED=False), self.assertRaises(signing.SigningRefused):
            signing.sign_requirement(actor=signer, requirement_id=self.subject.pk, confirmed=True)
        signoff_id = signing.sign_requirement(actor=signer, requirement_id=self.subject.pk, confirmed=True)
        signoff = RequirementSignoff.objects.get(pk=signoff_id)
        stored = Signature.objects.get(pk=version1["signature_id"])
        self.assertEqual((signoff.requirement_id, signoff.signer_id, signoff.decision, signoff.signature_id,
                          signoff.signature_sha256), (self.subject.pk, signer.pk, "approved", stored.pk, stored.sha256))
        self.subject.refresh_from_db()
        self.assertEqual((self.subject.status, self.subject.signed_at is not None), ("Signed", True))
        with self.assertRaises(signing.SigningRefused) as caught:
            signing.sign_requirement(actor=signer, requirement_id=self.subject.pk, confirmed=True)
        self.assertEqual(caught.exception.reason, "already_decided")
        # Replacing the signature never alters the completed approval or its image.
        version2 = self.signature_for(signer, width=320)
        signoff.refresh_from_db()
        self.assertEqual(signoff.signature_id, version1["signature_id"])
        self.assertEqual(signing.signoff_signature_image(signoff), stored.image)
        self.assertNotEqual(version2["signature_id"], version1["signature_id"])
        with self.assertRaises(ProtectedError):
            stored.delete()  # a version used by an approval can never be deleted

    def test_role_context_is_recorded_and_enforced(self):
        signer = self.subject.signatory
        self.signature_for(signer)
        with override_settings(WORKSPACE_ACTIVE_ROLE_CONTEXT_ENABLED=True):
            with bind_role_scope(signer.pk, self.w.roles["Student"].pk if AccountRole.objects.filter(
                    account=signer, role__role_name="Student").exists() else self.s.librarian.pk), \
                    self.assertRaises(signing.SigningRefused):
                signing.sign_requirement(actor=signer, requirement_id=self.subject.pk, confirmed=True)
            with bind_role_scope(signer.pk, self.w.roles["Instructor"].pk):
                signoff_id = signing.sign_requirement(actor=signer, requirement_id=self.subject.pk, confirmed=True)
        self.assertEqual(RequirementSignoff.objects.get(pk=signoff_id).acting_role_id, self.w.roles["Instructor"].pk)

    def test_framework_admin_repairs_pending_requirement_but_retains_signed_evidence(self):
        operator = Account.objects.create_superuser("FRAMEWORK-CLR", password="Framework-clearance!6482")
        client = Client()
        client.force_login(operator)
        root = "admin:clearance_clearancerequirement_"
        fields = {"clearance": self.fee.clearance_id, "kind": RequirementKind.TREASURER_FEE}
        self.assertEqual(client.post(reverse(root + "delete", args=[self.fee.pk]), {"post": "yes"}).status_code, 302)
        self.assertFalse(ClearanceRequirement.objects.filter(pk=self.fee.pk).exists())
        self.assertEqual(client.post(reverse(root + "add"), fields).status_code, 302)
        restored = ClearanceRequirement.objects.get(clearance_id=self.fee.clearance_id, kind=RequirementKind.TREASURER_FEE)
        self.assertEqual(restored.requirement_key, RequirementKind.TREASURER_FEE)
        self.assertEqual(client.post(reverse(root + "change", args=[restored.pk]), fields).status_code, 302)
        signer = self.subject.signatory
        self.signature_for(signer)
        receipt = signing.sign_requirement(actor=signer, requirement_id=self.subject.pk, confirmed=True)
        self.assertEqual(client.post(reverse(root + "delete", args=[self.subject.pk]), {"post": "yes"}).status_code, 403)
        self.assertTrue(RequirementSignoff.objects.filter(pk=receipt, requirement=self.subject).exists())


class SignatureConcurrencyTests(TransactionTestCase):
    def tearDown(self):
        connections.close_all()

    def race(self, *calls):
        barrier = threading.Barrier(len(calls))
        results = [None] * len(calls)

        def run(index, fn):
            try:
                barrier.wait(5)
                results[index] = ("ok", fn())
            except Exception as exc:  # noqa: BLE001 - reported to the test
                results[index] = ("error", exc)
            finally:
                connections.close_all()

        threads = [threading.Thread(target=run, args=(i, fn)) for i, fn in enumerate(calls)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        return results

    @override_settings(**SIGN)
    def test_concurrent_saves_keep_exactly_one_active_version(self):
        s = SignatureWorld()
        account = s.w.instructor
        results = self.race(*[(lambda width=width: services.save(actor=account, image=data_url(make_png(width=width)),
                                                                 source="drawn", expected_current_id=None))
                              for width in (300, 310, 320)])
        self.assertEqual(sum(r[0] == "ok" for r in results), 1, results)
        self.assertTrue(all(isinstance(r[1], services.SignatureConflict) for r in results if r[0] == "error"), results)
        self.assertEqual(Signature.objects.filter(account=account, is_active=True).count(), 1)
        self.assertEqual(SignatureAuditLog.objects.filter(account=account).count(), 1)

    @override_settings(**ONBOARD, **SIGN, WORKSPACE_CLEARANCE_SIGNING_ENABLED=True)
    def test_signing_racing_a_replacement_binds_a_consistent_preserved_version(self):
        s = SignatureWorld(catalogue=True)
        open_semester(s.w, s.cat)
        regular_steps(s.w.student, s.cat)
        finalize(s.w.student)
        requirement = ClearanceRequirement.objects.filter(kind=RequirementKind.SUBJECT_INSTRUCTOR).first()
        signer = requirement.signatory
        first = services.save(actor=signer, image=data_url(make_png()), source="drawn", expected_current_id=None)
        results = self.race(
            lambda: signing.sign_requirement(actor=signer, requirement_id=requirement.pk, confirmed=True),
            lambda: services.save(actor=signer, image=data_url(make_png(width=330)), source="uploaded",
                                  expected_current_id=first["signature_id"]))
        self.assertEqual([r[0] for r in results], ["ok", "ok"], results)
        signoff = RequirementSignoff.objects.get(requirement=requirement)
        used = Signature.objects.get(pk=signoff.signature_id)
        self.assertEqual(used.sha256, signoff.signature_sha256)  # whichever version it used is exactly preserved
        self.assertIn(used.version, (1, 2))
        self.assertEqual(Signature.objects.filter(account=signer).count(), 2)
        self.assertEqual(Signature.objects.filter(account=signer, is_active=True).count(), 1)
