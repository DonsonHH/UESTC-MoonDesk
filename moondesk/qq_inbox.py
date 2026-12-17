"""Operator-only exception inbox. No school access or scheduled work."""

import hmac
import ipaddress
import re
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, jsonify, request

from moondesk.qq_bot import event_context, verified_callback
from moondesk.vault import Vault
from moondesk.web_errors import WebError

LOCAL = timezone(timedelta(hours=8))
LIMIT = 200
HELP = (
    "私聊登记示例\n未签到 张三 李四\n撤销 张三\n查询\n"
    "可用 13 位学号区分同名。每天按北京时间分开，只登记待核对名单，未改校方记录。"
)


def parse(content, limit=LIMIT):
    if content in (
        "查询",
        "查一下",
        "查看",
        "今日例外",
        "今日未签到",
        "今日名单",
    ) or re.fullmatch(
        r"(?:今天|今日|今晚)?(?:还有|有)?谁(?:还)?(?:没|未)签到[?？]?", content
    ):
        return "list", []
    if content in ("帮助", "使用说明", "菜单"):
        return "help", []
    command = re.fullmatch(
        r"(未签到|没签到|撤销|取消登记)[\s:：]+(.+)", content, re.DOTALL
    )
    suffix = re.fullmatch(r"(.+?)(?:没签到|未签到)[。！!]?", content)
    if command:
        action = "remove" if command[1] in ("撤销", "取消登记") else "add"
        raw = command[2]
    elif suffix:
        action, raw = "add", suffix[1]
        if any(
            w in raw
            for w in (
                "谁",
                "哪些",
                "今天",
                "今晚",
                "还有",
                "已经",
                "几个",
                "多少",
                "是不是",
                "全都",
            )
        ):
            return "help", []
    else:
        return (
            "help"
            if content.startswith(("撤销", "未签到", "没签到", "取消登记", "查询"))
            else "ignore"
        ), []
    names = list(dict.fromkeys(re.split(r"[\s,，、;；]+", raw.strip())))
    if not 1 <= len(names) <= limit or any(
        not re.fullmatch(
            r"(?:[\u3400-\u9fff]{2,6}(?:·[\u3400-\u9fff]{1,8})?|[0-9]{13})", item
        )
        or item
        in {
            "全员",
            "全部",
            "全体",
            "所有人",
            "全班",
            "大家",
            "无人",
            "没有",
            "今天",
            "都",
            "所有同学",
        }
        for item in names
    ):
        return "help", []
    return action, names


def masked(item):
    return "尾号" + item[-4:] if item.isdigit() else item[0] + "*"


def sent_time(timestamp):
    try:
        if isinstance(timestamp, str) and len(timestamp) <= 45:
            t = datetime.fromisoformat(timestamp)
            if t.tzinfo:
                return t.timestamp()
    except (ValueError, OverflowError, OSError):
        pass
    return None


class Inbox:
    def __init__(self, directory):
        self.root = Path(directory)
        self.vault = Vault(self.root)
        self.path = self.root / "reports.sqlite3"
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS reports(
                    owner INTEGER NOT NULL, day TEXT NOT NULL, payload BLOB NOT NULL,
                    PRIMARY KEY(owner,day)
                );
                CREATE TABLE IF NOT EXISTS seen(
                    fingerprint TEXT PRIMARY KEY, received INTEGER NOT NULL
                );
            """)

    def read(self, db, owner, day):
        row = db.execute(
            "SELECT payload FROM reports WHERE owner=? AND day=?", (owner, day)
        ).fetchone()
        return (
            self.vault.open(row[0], f"exceptions:{owner}:{day}")
            if row
            else {
                "pending": {},
                "last": {},
                "version": self.vault.digest("empty", f"{owner}:{day}"),
            }
        )

    def update(
        self, db, owner, day, record, action, names, sent, source, *, status="pending"
    ):
        pending = record["pending"]
        if source == "QQ" and any(
            sent <= record["last"].get(self.vault.digest("order:" + day, n), 0)
            for n in names
        ):
            return "消息顺序不明，本次未更改。请先查询，再重发需要的指令。"
        limit = LIMIT
        if action == "add" and len(set(pending).union(names)) > limit:
            return f"超过 {limit} 人，本条未登记。请先查询。"
        if action == "remove" and not set(names) <= pending.keys():
            return "名单中没有对应条目，整条未撤销。请核对原登记用的姓名或学号。"
        if action == "edit" and (
            len(names) != 1
            or names[0] not in pending
            or status not in ("pending", "normal", "exception")
        ):
            return "请选择一条已有登记和有效情况。"
        for name in names:
            record["last"][self.vault.digest("order:" + day, name)] = sent
            if action == "remove":
                del pending[name]
            elif action == "edit":
                pending[name] = {"at": int(sent), "via": source, "status": status}
            else:
                pending.setdefault(
                    name, {"at": int(sent), "via": source, "status": status}
                )
        record["version"] = secrets.token_hex(12)
        db.execute("DELETE FROM reports WHERE day<?", (day,))
        db.execute(
            "INSERT OR REPLACE INTO reports VALUES (?,?,?)",
            (owner, day, self.vault.seal(record, f"exceptions:{owner}:{day}")),
        )

    def process(self, message, now, sent):
        day = datetime.fromtimestamp(now, LOCAL).date().isoformat()
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM reports WHERE day<?", (day,))
            db.execute("DELETE FROM seen WHERE received<?", (now - 86400,))
            key = self.vault.digest("private-receipt", message["msg_id"])
            inserted = db.execute("INSERT OR IGNORE INTO seen VALUES (?,?)", (key, now))
            if not inserted.rowcount:
                return None
            record = self.read(db, 1, day)
            pending = record["pending"]
            action, names = parse(message["content"])
            if action == "ignore":
                return None
            if action == "help":
                return HELP
            if names and (
                sent is None
                or sent > now + 30
                or now - sent > 300
                or datetime.fromtimestamp(sent, LOCAL).date().isoformat() != day
            ):
                return "发送时间无效、消息延迟或已跨日。本条未登记或撤销，请核对日期后重发。未改校方记录。"
            if names:
                error = self.update(db, 1, day, record, action, names, sent, "QQ")
                if error:
                    return error + "未改校方记录。"
            label = {"list": "私聊登记", "add": "已登记", "remove": "已撤销"}[action]
            states = {
                "pending": "待核对",
                "normal": "情况正常",
                "exception": "情况异常",
            }
            groups = {
                key: [
                    masked(n)
                    for n, item in pending.items()
                    if item.get("status", "pending") == key
                ]
                for key in states
            }
            summary = "，".join(
                [f"待核对 {len(groups['pending'])} 人"]
                + [
                    f"{states[k]} {len(groups[k])} 人"
                    for k in ("normal", "exception")
                    if groups[k]
                ]
            )
            details = "\n".join(
                states[k] + " · " + "、".join(v) for k, v in groups.items() if v
            )
            return (
                f"{day} {label}，{summary}。\n"
                + (details or "暂无登记，不能据此判断全员到齐")
                + "\n未改校方记录。"
            )


def create_receiver(config, directory, origin, proxy, reply, *, clock=time.time):
    peer_range = ipaddress.ip_network(proxy) if proxy else None
    host = urlsplit(origin).netloc
    app = Flask("private_inbox", static_folder=None)
    app.config.update(MAX_CONTENT_LENGTH=32768)
    app.json.ensure_ascii = False
    inbox = Inbox(directory)

    @app.after_request
    def no_cache(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.errorhandler(Exception)
    def private_error(error):
        from werkzeug.exceptions import HTTPException

        if isinstance(error, HTTPException):
            return "", error.code
        print("private_callback=failed type=" + type(error).__name__, flush=True)
        return "", 503

    @app.post("/api/qq/callback/<key>")
    def callback(key):
        secure = request.is_secure
        if (
            peer_range
            and ipaddress.ip_address(request.remote_addr or "127.0.0.1") in peer_range
        ):
            scheme = request.headers.get("X-Forwarded-Proto")
            if scheme is not None:
                secure = scheme == "https"
        if (
            request.host != host
            or not secure
            or not re.fullmatch("[a-f0-9]{64}", key)
            or not hmac.compare_digest(key, config["callback_key"])
        ):
            return "", 404
        try:
            ack, event = verified_callback(
                config, request.headers, request.get_data(cache=False), clock=clock
            )
        except WebError as error:
            return "", error.status
        except (ValueError, TypeError, AttributeError, OverflowError):
            return "", 400
        if event and event.get("op") == 0 and event.get("t") == "C2C_MESSAGE_CREATE":
            msg = event_context(event)
            if msg and hmac.compare_digest(msg["sender"], config["owner"]):
                text = inbox.process(
                    msg, clock(), sent_time(event["d"].get("timestamp"))
                )
                if text:
                    reply(config["owner"], text, msg["msg_id"])
        return jsonify(ack)

    return app


def create_site(config, directory, origin, proxy, reply, *, clock=time.time):
    from moondesk.staff import create_desk

    desk = create_desk(directory, origin, proxy, Inbox(directory), clock=clock)
    if config is None:
        return desk
    receiver = create_receiver(config, directory, origin, proxy, reply, clock=clock)

    def route(environ, start):
        if environ.get("PATH_INFO", "").startswith("/api/qq/callback/"):
            return receiver(environ, start)
        return desk(environ, start)

    return route
