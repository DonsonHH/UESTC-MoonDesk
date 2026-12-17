"""End-to-end callbacks use synthetic QQ identities and an in-process reply sink."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from werkzeug.test import Client
from werkzeug.wrappers import Response

from moondesk.qq_bot import signing_key
from moondesk.qq_inbox import create_receiver

ORIGIN = "https://moon.example.test"
BOT = {
    "app_id": "12345678",
    "app_secret": "demo-only-offline-" + "Z" * 24,
    "callback_key": "d" * 64,
    "owner": "test-owner",
}
PATH = "/api/qq/callback/" + BOT["callback_key"]
LOCAL = timezone(timedelta(hours=8))


class PrivateInbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.out = []
        self.now = datetime(2026, 12, 17, 21, 0, tzinfo=LOCAL).timestamp()
        self.n = 0
        self.reopen()

    def reopen(self):
        app = create_receiver(
            BOT,
            self.root,
            ORIGIN,
            "192.0.2.1/32",
            lambda target, text, mid: self.out.append((target, text, mid)),
            clock=lambda: self.now,
        )
        self.client = Client(app, Response)

    def send(
        self,
        text,
        *,
        sender="test-owner",
        kind="C2C_MESSAGE_CREATE",
        mid=None,
        sent=None,
        bad=False,
        path=PATH,
        origin=ORIGIN,
    ):
        self.n += 1
        mid = mid or "test-msg-" + str(self.n)
        stamp = str(int(self.now))
        payload = {
            "op": 0,
            "t": kind,
            "id": "evt-" + str(self.n),
            "d": {
                "id": mid,
                "timestamp": datetime.fromtimestamp(
                    sent or self.now, LOCAL
                ).isoformat(),
                "author": {"user_openid": sender},
                "content": text,
            },
        }
        raw = json.dumps(payload, ensure_ascii=False).encode()
        sig = signing_key(BOT["app_secret"]).sign(stamp.encode() + raw).hex()
        return self.client.post(
            path,
            base_url=origin,
            data=raw,
            content_type="application/json",
            headers={
                "X-Bot-Appid": BOT["app_id"],
                "X-Signature-Timestamp": stamp,
                "X-Signature-Ed25519": "0" * 128 if bad else sig,
            },
        )

    def test_private_report_has_a_private_receipt_not_a_school_confirmation(self):
        r = self.send("未签到 张三")
        self.assertEqual((r.status_code, r.json), (200, {"op": 12, "d": 0}))
        self.assertEqual(len(self.out), 1)
        target, reply, mid = self.out[0]
        self.assertEqual((target, mid), ("test-owner", "test-msg-1"))
        self.assertIn("待核对 1 人", reply)
        self.assertIn("未改校方记录", reply)
        self.assertNotIn("张三", reply)

    def test_bulk_report_correction_and_query_survive_restart(self):
        self.send("张三、李四没签到")
        self.assertIn("待核对 2 人", self.out[-1][1])
        self.reopen()
        self.now += 1
        self.send("未签到 李四 0000000000001")
        self.assertIn("待核对 3 人", self.out[-1][1])
        self.now += 2
        self.send("撤销 张三")
        self.send("查询")
        reply = self.out[-1][1]
        self.assertIn("待核对 2 人", reply)
        self.assertIn("李*", reply)
        self.assertIn("尾号0001", reply)
        self.assertNotIn("张", reply)
        self.assertNotIn("0000000000001", reply)
        self.assertNotIn("李四".encode(), self.all_saved_bytes())
        self.assertNotIn(b"test-msg-1", self.all_saved_bytes())

    def all_saved_bytes(self):
        return b"".join(p.read_bytes() for p in self.root.iterdir() if p.is_file())

    def test_yesterday_and_older_corrections_do_not_change_today(self):
        self.now = datetime(2026, 12, 18, 0, 1, tzinfo=LOCAL).timestamp()
        self.send("李四没签到", sent=self.now - 120)
        self.assertIn("未登记", self.out[-1][1])
        self.send("未签到 张三")
        self.send("撤销 张三", sent=self.now - 10)
        self.assertIn("顺序", self.out[-1][1])
        self.send("查询")
        self.assertIn("待核对 1 人", self.out[-1][1])
        self.now += 86400
        self.send("查询")
        self.assertIn("待核对 0 人", self.out[-1][1])
        self.assertIn("不能据此判断全员到齐", self.out[-1][1])
        self.assertNotIn("张*", self.out[-1][1])

    def test_legacy_school_routes_are_unavailable(self):
        from moondesk.qq_inbox import create_site

        app = create_site(
            BOT,
            self.root,
            ORIGIN,
            "192.0.2.1/32",
            lambda dst, text, mid: self.out.append((dst, text, mid)),
            clock=lambda: self.now,
        )
        self.client = Client(app, Response)
        self.assertEqual(self.send("未签到 张三").status_code, 200)
        self.assertEqual(len(self.out), 1)
        for path in (
            "/api/session",
            "/api/portal/login",
            "/api/wechat/start",
            "/api/accounts/demo/jobs",
        ):
            self.assertEqual(self.client.post(path, base_url=ORIGIN).status_code, 404)
        self.assertEqual(self.client.get("/admin", base_url=ORIGIN).status_code, 404)
        self.assertEqual(self.client.get("/healthz", base_url=ORIGIN).json["ok"], True)
        self.assertEqual(
            self.client.get("/", base_url="http://moon.example.test").status_code, 308
        )
        self.assertFalse((self.root / "dashboard.sqlite3").exists())

    def test_official_challenge_never_becomes_a_command(self):
        stamp = str(int(self.now))
        result = self.client.post(
            PATH,
            base_url=ORIGIN,
            json={"op": 13, "d": {"plain_token": "xY42", "event_ts": stamp}},
            headers={"X-Bot-Appid": BOT["app_id"]},
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["plain_token"], "xY42")
        signing_key(BOT["app_secret"]).public_key().verify(
            bytes.fromhex(result.json["signature"]), (stamp + "xY42").encode()
        )
        self.assertEqual(self.out, [])

    def test_receipts_cannot_target_another_user_or_a_group(self):
        from moondesk.inbox_server import PrivateReplies

        calls = []

        class Stub:
            def send(self, *args, **kw):
                calls.append((args, kw))

        replies = PrivateReplies(Stub(), BOT["owner"])
        replies("someone-else", "test", "msg-no")
        replies(BOT["owner"], "test", "msg-yes")
        replies.drain()
        self.assertEqual(
            calls, [(("user", "test-owner", "test"), {"msg_id": "msg-yes"})]
        )

    def test_asking_who_is_missing_is_not_a_new_report(self):
        self.send("张三没签到")
        self.now += 1
        self.send("谁没签到")
        self.assertIn("待核对 1 人", self.out[-1][1])
        self.send("还有谁没签到？")
        self.assertIn("待核对 1 人", self.out[-1][1])
        self.send("查询")
        self.assertIn("待核对 1 人", self.out[-1][1])

    def test_group_other_user_and_bad_signature_never_change_the_list(self):
        for kind in ("GROUP_AT_MESSAGE_CREATE", "GROUP_MESSAGE_CREATE"):
            self.assertEqual(self.send("未签到 张三", kind=kind).status_code, 200)
        self.assertEqual(
            self.send("未签到 张三", sender="someone-else").status_code, 200
        )
        self.assertEqual(self.send("未签到 张三", bad=True).status_code, 403)
        self.assertEqual(
            self.send("未签到 张三", path=PATH[:-1] + "e").status_code, 404
        )
        self.assertEqual(
            self.send("未签到 张三", origin="http://moon.example.test").status_code, 404
        )
        self.assertEqual(
            self.send("未签到 张三", origin="https://other.example.test").status_code,
            404,
        )
        self.assertEqual(self.out, [])
        self.send("查询")
        self.assertIn("待核对 0 人", self.out[-1][1])

    def test_echo_retries_do_not_send_two_receipts_or_undo_a_later_edit(self):
        self.send("未签到 张三", mid="opaque-qq-message==")
        self.now += 2
        self.send("撤销 张三")
        self.reopen()
        self.send("未签到 张三", mid="opaque-qq-message==")
        self.assertEqual(len(self.out), 2)
        self.send("查询")
        self.assertIn("待核对 0 人", self.out[-1][1])

    def test_no_partial_change_for_ambiguous_commands(self):
        self.send("未签到 张三、李四")
        self.now += 1
        for text in (
            "撤销 全部",
            "撤销 张三 王五",
            "未签到 王五 123",
            "未签到 今天",
            "未签到 " + " ".join(f"{n:013d}" for n in range(201)),
        ):
            self.send(text)
            self.assertIn("未改校方记录", self.out[-1][1])
        self.send("查询")
        self.assertIn("待核对 2 人", self.out[-1][1])

    def test_missing_exception_reports_are_not_an_attestation(self):
        for text in (
            "全齐",
            "批量操作",
            "情况正常",
            "全选",
            "签到",
            "确认",
            "绑定班级 fixture",
        ):
            self.send(text)
        self.assertEqual(self.out, [])
        self.send("查询")
        self.assertIn("不能据此判断全员到齐", self.out[-1][1])
