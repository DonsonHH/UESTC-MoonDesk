"""Synthetic operator and staff clients against the production WSGI application."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from moondesk.qq_inbox import create_site
from tests.test_desktop import LOCAL_ORIGIN, private_client
from tests.test_qq_inbox import BOT, LOCAL, ORIGIN, Client, Response

INITIAL = "synthetic-admin-activation-only"
PASSWORD = "Synthetic-sample-2026"
HEADERS = {"Origin": ORIGIN, "X-Moon-Desk": "1"}


def api(client, endpoint, data=None):
    private = getattr(client, "desktop", False)
    base = LOCAL_ORIGIN if private else ORIGIN
    return client.open(
        ("/admin/api/" if private else "/desk/api/") + endpoint,
        method="GET" if data is None else "POST",
        base_url=base,
        headers={**HEADERS, "Origin": base},
        json=data,
    )


class Desk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.now = datetime(2026, 12, 17, 21, 0, tzinfo=LOCAL).timestamp()
        self.app = create_site(
            BOT,
            self.root,
            ORIGIN,
            "192.0.2.1/32",
            lambda *_: None,
            clock=lambda: self.now,
        )
        from moondesk.staff import bootstrap

        bootstrap(self.root, self.now)
        self.admin = private_client(self.root, lambda: self.now)
        self.visitor = Client(self.app, Response)

    def activate(self, client, user="admin", code=INITIAL):
        return api(
            client, "activate", {"user": user, "code": code, "password": PASSWORD}
        )

    def test_only_admin_can_provision_staff_and_each_code_works_once(self):
        self.assertEqual(api(self.visitor, "accounts").status_code, 404)
        self.assertTrue(api(self.admin, "me").json["admin"])
        self.assertNotEqual(self.activate(self.visitor).status_code, 200)
        new = api(self.admin, "accounts", {"user": "staff-a", "label": "示例组长"})
        self.assertEqual(new.status_code, 201)
        self.assertEqual(
            self.activate(self.visitor, "staff-a", new.json["code"]).status_code, 200
        )
        self.assertFalse(api(self.visitor, "me").json["admin"])
        self.assertEqual(api(self.visitor, "accounts").status_code, 404)
        self.assertEqual(
            api(
                self.visitor, "accounts", {"user": "other", "label": "其他"}
            ).status_code,
            404,
        )
        self.assertNotIn(
            new.json["code"], api(self.admin, "accounts").get_data(as_text=True)
        )

    def member(self):
        r = api(self.admin, "accounts", {"user": "staff-a", "label": "甲组"})
        self.assertEqual(
            self.activate(self.visitor, "staff-a", r.json["code"]).status_code, 200
        )
        return api(self.admin, "accounts").json["accounts"][0]["id"]

    def test_disable_and_reset_end_all_sessions(self):
        uid = self.member()
        second = Client(self.app, Response)
        creds = {"user": "staff-a", "password": PASSWORD}
        self.assertEqual(api(second, "login", creds).status_code, 200)
        path = "accounts/" + str(uid)
        self.assertEqual(api(self.admin, path, {"action": "disable"}).status_code, 200)
        self.assertEqual(api(second, "me").status_code, 401)
        self.assertEqual(api(self.visitor, "me").status_code, 401)
        self.assertEqual(api(second, "login", creds).status_code, 401)
        self.assertEqual(api(self.admin, path, {"action": "enable"}).status_code, 200)
        self.assertEqual(api(second, "me").status_code, 401)
        self.assertEqual(api(second, "login", creds).status_code, 200)
        new = api(self.admin, path, {"action": "reset"})
        self.assertEqual(api(second, "me").status_code, 401)
        self.assertEqual(api(second, "login", creds).status_code, 401)
        self.assertEqual(
            self.activate(second, "staff-a", new.json["code"]).status_code, 200
        )
        self.assertEqual(api(second, "logout", {}).status_code, 200)
        self.assertIsNone(api(second, "me").json["user"])

    def test_only_owner_and_own_devices_see_rows_and_stale_updates_stop(self):
        self.member()
        second = Client(self.app, Response)
        self.assertEqual(
            api(second, "login", {"user": "staff-a", "password": PASSWORD}).status_code,
            200,
        )
        snap = api(self.visitor, "today")
        self.assertEqual(snap.status_code, 200)

        def change(view, action="add", text="测试甲"):
            return {
                "day": view["day"],
                "version": view["version"],
                "action": action,
                "text": text,
            }

        saved = api(self.visitor, "today", change(snap.json))
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(api(second, "today").json["rows"][0]["name"], "测试甲")
        self.assertEqual(api(self.admin, "today").json["rows"], [])
        self.assertEqual(api(self.admin, "today?user=staff-a").json["rows"], [])
        self.assertEqual(
            api(
                self.admin, "today", {**change(snap.json), "owner": "staff-a"}
            ).status_code,
            400,
        )
        self.assertEqual(
            api(second, "today", change(snap.json, "remove")).status_code, 409
        )
        self.assertEqual(
            api(second, "today", change(saved.json, "remove")).status_code, 200
        )
        self.assertEqual(api(self.visitor, "today").json["rows"], [])
        self.now += 86400
        self.assertEqual(api(second, "today", change(saved.json)).status_code, 409)
        self.assertEqual(api(second, "today").json["rows"], [])

    def test_qq_updates_admin_without_exposing_data_to_staff(self):
        self.member()
        from tests.test_qq_inbox import PrivateInbox

        qq = PrivateInbox()
        qq.now = self.now
        qq.n = 0
        qq.client = Client(self.app, Response)
        self.assertEqual(qq.send("未签到 测试乙").status_code, 200)
        owner = api(self.admin, "today").json
        self.assertEqual(owner["rows"][0]["name"], "测试乙")
        self.assertEqual(owner["rows"][0]["via"], "QQ")
        self.assertEqual(api(self.visitor, "today").json["rows"], [])
        self.assertNotIn("测试乙", api(self.admin, "accounts").get_data(as_text=True))
        self.assertNotIn(
            "测试乙".encode(), (self.root / "reports.sqlite3").read_bytes()
        )
        self.now += 5
        saved = api(
            self.admin,
            "today",
            {
                "day": owner["day"],
                "version": owner["version"],
                "action": "edit",
                "text": "测试乙",
                "status": "exception",
            },
        )
        self.assertEqual(saved.status_code, 200)
        qq.now = self.now + 5
        self.assertEqual(qq.send("未签到 测试乙 测试丙").status_code, 200)
        self.assertEqual(
            [r["status"] for r in api(self.admin, "today").json["rows"]],
            ["exception", "pending"],
        )

    def test_activation_expiry_and_request_origin(self):
        self.assertEqual(
            self.visitor.post(
                "/desk/api/activate",
                base_url=ORIGIN,
                json={"user": "admin", "password": PASSWORD, "code": INITIAL},
            ).status_code,
            403,
        )
        invitation = api(
            self.admin, "accounts", {"user": "newone", "label": "示例"}
        ).json
        self.now += 86401
        self.assertEqual(
            self.activate(self.visitor, "newone", invitation["code"]).status_code, 400
        )
        self.assertEqual(api(self.visitor, "today").status_code, 401)

    def test_public_login_and_staff_paths_preserve_guide(self):
        for url in ("/", "/desk", "/desk/today", "/desk/activate"):
            r = self.visitor.get(url, base_url=ORIGIN)
            self.assertEqual(r.status_code, 200)
            self.assertIn("校方确认页", r.get_data(as_text=True))
            self.assertIn("工作人员", r.get_data(as_text=True))
            self.assertNotIn(INITIAL, r.get_data(as_text=True))
            r.close()

    def test_switched_browser_account_cannot_write_from_old_screen(self):
        self.member()
        screen = api(self.admin, "today").json
        write = {
            "day": screen["day"],
            "version": screen["version"],
            "action": "add",
            "text": "测试丙",
        }
        self.assertEqual(api(self.visitor, "today", write).status_code, 409)
        self.assertEqual(api(self.visitor, "today").json["rows"], [])
        mismatch = self.visitor.get(
            "/desk/api/today",
            base_url=ORIGIN,
            headers={**HEADERS, "X-Moon-Account": "admin"},
        )
        self.assertEqual(mismatch.status_code, 401)

    def test_edit_one_student_and_reject_stale_or_invalid_changes(self):
        self.member()

        def modify(v, action, name, status=None):
            data = {
                "day": v["day"],
                "version": v["version"],
                "action": action,
                "text": name,
            }
            if status is not None:
                data["status"] = status
            return api(self.visitor, "today", data)

        first = modify(api(self.visitor, "today").json, "add", "测试甲 测试乙").json
        updated = modify(first, "edit", "测试甲", "exception")
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(
            [v["status"] for v in updated.json["rows"]], ["exception", "pending"]
        )
        self.assertEqual(modify(first, "edit", "测试甲", "normal").status_code, 409)
        for name, status in [
            ("测试甲", "other"),
            ("测试丙", "normal"),
            ("测试甲 测试乙", "normal"),
        ]:
            self.assertEqual(
                modify(updated.json, "edit", name, status).status_code, 400
            )
        self.assertEqual(
            modify(updated.json, "edit", "测试甲", "normal").json["rows"][0]["status"],
            "normal",
        )
        self.assertEqual(api(self.admin, "today").json["rows"], [])
        self.now += 86400
        self.assertEqual(api(self.visitor, "today").json["rows"], [])
