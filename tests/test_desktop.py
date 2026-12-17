"""Only a paired desktop can manage staff. No real user data or credentials."""

import tempfile
import time
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from moondesk.private_admin import LOCAL_ORIGIN, create_private
from moondesk.qq_inbox import Inbox
from moondesk.staff import bootstrap, create_desk
from tests.test_qq_inbox import ORIGIN, Client, Response


def private_client(root, clock):
    key = Ed25519PrivateKey.generate()
    app = create_private(root, key.public_key(), clock=clock)
    client = Client(app, Response)
    client.desktop = True
    result = client.post("/admin/enter", base_url=LOCAL_ORIGIN, **grant(client, key))
    if result.status_code != 303:
        raise AssertionError("Paired desktop was not admitted")
    return client


def grant(client, key):
    nonce = client.get("/api/desktop-challenge", base_url=LOCAL_ORIGIN).json[
        "challenge"
    ]
    origin = "http://127.0.0.1:43123"
    value = ("moon-desk-v1\n" + nonce + "\n" + origin).encode()
    return {
        "headers": {"Origin": origin},
        "data": {"challenge": nonce, "signature": key.sign(value).hex()},
    }


class DesktopAccess(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = time.time()
        self.key = Ed25519PrivateKey.generate()
        bootstrap(self.root, self.now)
        self.admin = Client(
            create_private(self.root, self.key.public_key(), clock=lambda: self.now),
            Response,
        )
        self.web = Client(
            create_desk(self.root, ORIGIN, "192.0.2.1/32", Inbox(self.root)), Response
        )

    def test_paired_launcher_enters_without_password_and_expires(self):
        self.assertTrue(
            self.admin.get("/api/interface", base_url=LOCAL_ORIGIN).json[
                "adminInterface"
            ]
        )
        url = "/admin/api/accounts"
        self.assertEqual(self.admin.get(url, base_url=LOCAL_ORIGIN).status_code, 401)
        data = grant(self.admin, self.key)
        r = self.admin.post("/admin/enter", base_url=LOCAL_ORIGIN, **data)
        self.assertEqual((r.status_code, r.headers["Location"]), (303, "/admin"))
        self.assertEqual(
            self.admin.get(url, base_url=LOCAL_ORIGIN).json["accounts"], []
        )
        self.assertEqual(
            self.admin.post("/admin/enter", base_url=LOCAL_ORIGIN, **data).status_code,
            403,
        )
        self.now += 8 * 3600 + 2
        self.assertEqual(self.admin.get(url, base_url=LOCAL_ORIGIN).status_code, 401)

    def test_unknown_device_and_stale_open_are_ignored(self):
        bad = grant(self.admin, Ed25519PrivateKey.generate())
        self.assertEqual(
            self.admin.post("/admin/enter", base_url=LOCAL_ORIGIN, **bad).status_code,
            403,
        )
        data = grant(self.admin, self.key)
        self.now += 120
        self.assertEqual(
            self.admin.post("/admin/enter", base_url=LOCAL_ORIGIN, **data).status_code,
            403,
        )
        self.assertEqual(
            self.admin.get("/api/interface", base_url=ORIGIN).status_code, 400
        )

    def test_accounts_head_is_readonly_and_still_requires_desktop(self):
        endpoint = "/admin/api/accounts"
        self.assertEqual(
            self.admin.head(endpoint, base_url=LOCAL_ORIGIN).status_code, 401
        )
        desktop = private_client(self.root, lambda: self.now)
        response = desktop.head(endpoint, base_url=LOCAL_ORIGIN)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b"")
        self.assertEqual(
            desktop.get(endpoint, base_url=LOCAL_ORIGIN).json, {"accounts": []}
        )
        self.assertEqual(
            self.web.head("/desk/api/accounts", base_url=ORIGIN).status_code, 404
        )

    def test_admin_cannot_be_activated_or_managed_on_the_public_site(self):
        for path in [
            "/desk/accounts",
            "/desk/api/accounts",
            "/desk/api/accounts/2",
            "/admin",
            "/api/desktop-challenge",
        ]:
            self.assertEqual(self.web.get(path, base_url=ORIGIN).status_code, 404)
        data = {
            "user": "admin",
            "password": "example-password",
            "code": "only-for-offline-test",
        }
        for path in ["activate", "login"]:
            r = self.web.post(
                "/desk/api/" + path,
                json=data,
                base_url=ORIGIN,
                headers={"Origin": ORIGIN, "X-Moon-Desk": "1"},
            )
            self.assertIn(r.status_code, (400, 401, 404))
            self.assertNotIn("Set-Cookie", r.headers)
            data.pop("code", None)
