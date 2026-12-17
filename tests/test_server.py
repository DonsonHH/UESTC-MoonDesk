import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from werkzeug.test import Client
from werkzeug.wrappers import Response

from moondesk.private_admin import LOCAL_ORIGIN
from server import initialize, make_app, public_origin
from tests.test_desktop import grant


class PublicBuild(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name) / "state"
        self.key = Ed25519PrivateKey.generate()
        self.pubfile = Path(td.name) / "pair.pub"
        self.pubfile.write_bytes(
            self.key.public_key().public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )
        self.origin = "https://desk.example.org"
        initialize(self.root, self.pubfile)

    def test_clean_deployment_admin_and_staff_roundtrip(self):
        web = Client(make_app("web", self.root, self.origin), Response)
        admin = Client(make_app("admin", self.root, self.origin), Response)
        headers = {"Origin": LOCAL_ORIGIN, "X-Moon-Desk": "1"}
        self.assertEqual(
            admin.post(
                "/admin/enter", base_url=LOCAL_ORIGIN, **grant(admin, self.key)
            ).status_code,
            303,
        )
        self.assertEqual(
            admin.get("/admin/api/me", base_url=LOCAL_ORIGIN).json["staff_origin"],
            self.origin,
        )
        invite = admin.post(
            "/admin/api/accounts",
            base_url=LOCAL_ORIGIN,
            headers=headers,
            json={"user": "sample", "label": "示例组长"},
        )
        self.assertEqual(invite.status_code, 201)
        headers["Origin"] = self.origin
        activation = web.post(
            "/desk/api/activate",
            base_url=self.origin,
            headers=headers,
            json={
                "user": "sample",
                "password": "test-only-long-value",
                "code": invite.json["code"],
            },
        )
        self.assertEqual(activation.status_code, 200)
        self.assertEqual(
            web.get("/desk/api/today", base_url=self.origin).json["rows"], []
        )
        self.assertEqual(web.get("/admin", base_url=self.origin).status_code, 404)
        self.assertEqual(
            web.post("/api/qq/callback/test", base_url=self.origin).status_code, 404
        )
        self.assertEqual(web.get("/healthz", base_url=self.origin).json, {"ok": True})

    def test_never_overwrite_or_replace_a_missing_data_key(self):
        with self.assertRaises(ValueError):
            initialize(self.root, self.pubfile)
        (self.root / "desk.key").unlink()
        with self.assertRaises(ValueError):
            make_app("web", self.root, self.origin)

    def test_no_path_or_credential_in_public_origin(self):
        for bad in (
            "http://a.test",
            "https://a.test/x",
            "https://user@a.test",
            "https://a.test?x=1",
        ):
            with self.assertRaises(ValueError):
                public_origin(bad)
