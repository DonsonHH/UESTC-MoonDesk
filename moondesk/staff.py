"""Per-account daily worklists and a separate, device-bound admin surface."""

import hashlib
import ipaddress
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from flask import Flask, abort, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from moondesk.qq_inbox import LOCAL, parse

COOKIE = "__Host-moon-desk"
TTL = 7 * 86400
INVITE_TTL = 86400
PH = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
HASH_LOCK = threading.Lock()
STATIC = Path(__file__).resolve().parents[1] / "desk"
PUBLIC_FILES = {
    "campus.svg": "image/svg+xml",
    "desk.css": "text/css",
    "desk.js": "text/javascript",
}


@lru_cache(maxsize=2)
def _load_assets(folder, stamps):
    # The stylesheet uses relative URLs. Version all three files as a unit.
    files = {name: (folder / name).read_bytes() for name in PUBLIC_FILES}
    hashes = b"".join(hashlib.sha256(data).digest() for data in files.values())
    return hashlib.sha256(hashes).hexdigest()[:24], files


def assets(folder):
    stamps = tuple(
        (s.st_ino, s.st_size, s.st_mtime_ns)
        for s in ((folder / name).stat() for name in PUBLIC_FILES)
    )
    return _load_assets(folder, stamps)


def public_page():
    version, _ = assets(STATIC)
    prefix = f"/desk/assets/{version}/"
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    return html.replace("/desk/assets/", prefix).replace(
        "</title>", f'</title><link rel="preload" as="image" href="{prefix}campus.svg">', 1
    )


def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


@contextmanager
def transaction(root, write=True):
    db = sqlite3.connect(Path(root) / "reports.sqlite3", timeout=4)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    finally:
        db.close()


def schema(root):
    with transaction(root) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS staff(
              id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
              label TEXT NOT NULL, password_hash TEXT, invite_hash TEXT, expires REAL,
              enabled INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions(
              hash TEXT PRIMARY KEY, staff_id INTEGER NOT NULL REFERENCES staff(id), expires REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS desk_sessions_owner ON sessions(staff_id);
            CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY, number INTEGER, expires REAL);
        """)


def bootstrap(root, now):
    from moondesk.vault import Vault

    Vault(root)
    schema(root)
    with transaction(root) as db:
        if db.execute("SELECT 1 FROM staff LIMIT 1").fetchone():
            raise RuntimeError("Already initialized")
        db.execute(
            "INSERT INTO staff(id,username,label,created) VALUES(1,'admin','管理员',?)",
            (now,),
        )


def payload(*fields):
    data = request.get_json(silent=True)
    if (
        not isinstance(data, dict)
        or set(data) != set(fields)
        or any(not isinstance(v, str) for v in data.values())
    ):
        abort(400, "请检查输入内容")
    return data


def signed_in(db, now, admin=False):
    if g.desktop:
        row = db.execute(
            "SELECT id,username,label FROM staff WHERE id=1 AND enabled=1"
        ).fetchone()
        if not row:
            abort(403, "管理员账号不可用")
        return row
    match = db.execute(
        """SELECT s.id,s.username,s.label FROM sessions l JOIN staff s ON s.id=l.staff_id
        WHERE l.hash=? AND l.expires>? AND s.id<>1 AND s.enabled=1 AND s.password_hash IS NOT NULL""",
        (digest(request.cookies.get(COOKIE, "")), now),
    ).fetchone()
    if (
        not match
        or request.headers.get("X-Moon-Account", match["username"]) != match["username"]
    ):
        abort(401, "请先登录")
    if admin and match["id"] != 1:
        abort(403, "仅管理员可用")
    return match


def start_session(db, staff_id, now):
    db.execute(
        "UPDATE attempts SET number=MAX(0,number-1) WHERE id=?",
        (digest("origin:" + g.peer),),
    )
    ticket = secrets.token_urlsafe(32)
    db.execute(
        "DELETE FROM sessions WHERE expires<=? OR hash=?",
        (now, digest(request.cookies.get(COOKIE, ""))),
    )
    db.execute(
        "INSERT INTO sessions VALUES (?,?,?)", (digest(ticket), staff_id, now + TTL)
    )
    response = jsonify(ok=True)
    response.set_cookie(
        COOKIE,
        ticket,
        max_age=TTL,
        httponly=True,
        secure=True,
        samesite="Lax",
        path="/",
    )
    return response


def new_code(db, uid, now):
    code = secrets.token_urlsafe(18)
    db.execute("DELETE FROM sessions WHERE staff_id=?", (uid,))
    db.execute(
        "UPDATE staff SET password_hash=NULL,invite_hash=?,expires=? WHERE id=?",
        (digest(code), now + INVITE_TTL, uid),
    )
    return jsonify(code=code, expires=int(now + INVITE_TTL))


def create_desk(
    root, origin, proxy, inbox, *, clock=time.time, desktop=None, staff_origin=None
):
    schema(root)
    app = Flask("workdesk", static_folder=None)
    app.config.update(MAX_CONTENT_LENGTH=8192)
    app.json.ensure_ascii = False
    gateway = ipaddress.ip_network(proxy) if proxy else None
    host = urlsplit(origin).netloc
    prefix = "/admin" if desktop else "/desk"
    if desktop:
        desktop.attach(app)

    @app.before_request
    def validate():
        if request.host != host:
            abort(400)
        g.desktop = False
        if desktop:
            if request.endpoint in ("interface", "challenge", "enter"):
                return
            if not desktop.allowed():
                if (
                    request.path in ("/admin", "/admin/today")
                    and request.method == "GET"
                ):
                    return "请双击电脑桌面的「MoonDesk 管理中心」重新进入。", 401
                abort(401, "请从桌面管理中心重新进入")
            g.desktop = True
            if request.method == "POST" and (
                request.headers.get("Origin") != origin
                or request.headers.get("X-Moon-Desk") != "1"
                or not request.is_json
            ):
                abort(403, "请重新打开桌面管理中心")
            return
        secure = request.is_secure
        peer = ipaddress.ip_address(request.remote_addr or "127.0.0.1")
        g.peer = str(peer)
        if gateway is not None and peer in gateway:
            scheme = request.headers.get("X-Forwarded-Proto")
            try:
                g.peer = str(
                    ipaddress.ip_address(request.headers.get("X-Real-IP", str(peer)))
                )
            except (ValueError, AttributeError):
                abort(400)
            if scheme is not None:
                secure = scheme == "https"
        if not secure:
            if request.method in ("GET", "HEAD"):
                return (
                    "",
                    308,
                    {"Location": origin + request.full_path.removesuffix("?")},
                )
            abort(400)
        if request.endpoint is None:
            abort(404)
        if request.method == "POST" and (
            request.headers.get("Origin") != origin
            or request.headers.get("X-Moon-Desk") != "1"
            or not request.is_json
        ):
            abort(403, "请重新打开本站再操作")

    @app.after_request
    def headers(r):
        r.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "X-Robots-Tag": "noindex, nofollow",
                "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
                "Strict-Transport-Security": "max-age=31536000",
                "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
            }
        )
        if (
            not desktop
            and request.endpoint == "public_asset"
            and r.status_code in (200, 304)
            and "Set-Cookie" not in r.headers
        ):
            r.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return r

    @app.errorhandler(HTTPException)
    def http_error(e):
        msg = (
            e.description
            if re.search("[\u3400-\u9fff]", e.description)
            else "请求无法处理"
        )
        return jsonify(error=msg), e.code

    @app.errorhandler(Exception)
    def internal_error(e):
        app.logger.error("Desk error type=%s", type(e).__name__)
        return jsonify(error="保存状态未知，请刷新核对"), 500

    @app.get("/healthz")
    def health():
        return jsonify(ok=True)

    def screen():
        if desktop:
            return send_from_directory(STATIC, "admin.html", conditional=False)
        return public_page()

    if not desktop:
        @app.get("/desk/assets/<version>/<asset>")
        def public_asset(version, asset):
            if asset not in PUBLIC_FILES or not re.fullmatch("[0-9a-f]{24}", version):
                abort(404)
            current, files = assets(STATIC)
            if current != version:
                # A previous, explicitly staged bundle may outlive a deployment.
                try:
                    current, files = assets(STATIC / ".previous")
                except OSError:
                    abort(404)
                if current != version:
                    abort(404)
            response = app.response_class(files[asset], mimetype=PUBLIC_FILES[asset])
            response.set_etag(version + "-" + asset)
            return response.make_conditional(request)

    for page in (
        ("/admin", "/admin/today")
        if desktop
        else ("/", "/desk", "/desk/", "/desk/today", "/desk/activate")
    ):
        app.add_url_rule(page, "screen", screen)

    @app.get(prefix + "/assets/<asset>")
    def asset_file(asset):
        if asset not in PUBLIC_FILES and not (
            desktop and asset == "admin.js"
        ):
            abort(404)
        return send_from_directory(STATIC, asset, conditional=False)

    @app.get(prefix + "/api/me")
    def me():
        with transaction(root, False) as db:
            if not desktop and not request.cookies.get(COOKIE):
                return jsonify(user=None)
            actor = signed_in(db, clock())
            return jsonify(
                user=actor["username"],
                label=actor["label"],
                admin=actor["id"] == 1,
                staff_origin=staff_origin if desktop else None,
            )

    def charge(username, now):
        # Both counters live in the same transaction across workers and restarts.
        with transaction(root) as db:
            db.execute("DELETE FROM attempts WHERE expires <= ?", (now,))
            for label, limit in [("account:" + username, 12), ("origin:" + g.peer, 60)]:
                key = digest(label)
                db.execute(
                    """INSERT INTO attempts VALUES (?,1,?)
                    ON CONFLICT(id) DO UPDATE SET number=number+1""",
                    (key, now + 600),
                )
                if (
                    db.execute(
                        "SELECT number FROM attempts WHERE id=?", (key,)
                    ).fetchone()[0]
                    > limit
                ):
                    abort(429, "尝试次数较多，请稍后重试")

    def activate():
        data = payload("user", "code", "password")
        name = data["user"].strip().lower()
        now = clock()
        charge(name, now)
        if not 10 <= len(data["password"]) <= 128:
            abort(400, "请设置 10 至 128 位独立密码")
        with transaction(root) as db:
            row = db.execute(
                "SELECT * FROM staff WHERE username=? AND id<>1 AND enabled=1", (name,)
            ).fetchone()
            if (
                not row
                or not row["invite_hash"]
                or row["expires"] <= now
                or not secrets.compare_digest(
                    row["invite_hash"], digest(data["code"].strip())
                )
            ):
                abort(400, "账号或激活码无效，请联系管理员")
            with HASH_LOCK:
                encoded = PH.hash(data["password"])
            db.execute(
                "UPDATE staff SET password_hash=?,invite_hash=NULL,expires=NULL WHERE id=?",
                (encoded, row["id"]),
            )
            db.execute("DELETE FROM attempts WHERE id=?", (digest("account:" + name),))
            return start_session(db, row["id"], now)

    def login():
        data = payload("user", "password")
        name = data["user"].strip().lower()
        now = clock()
        charge(name, now)
        with transaction(root) as db:
            row = db.execute(
                "SELECT * FROM staff WHERE username=? AND id<>1 AND enabled=1", (name,)
            ).fetchone()
            valid = False
            if row and row["password_hash"] and 10 <= len(data["password"]) <= 128:
                try:
                    with HASH_LOCK:
                        valid = PH.verify(row["password_hash"], data["password"])
                except VerificationError:
                    pass
            if not valid:
                abort(401, "账号或密码不正确，或账号尚未启用")
            db.execute("DELETE FROM attempts WHERE id=?", (digest("account:" + name),))
            return start_session(db, row["id"], now)

    if not desktop:
        app.add_url_rule("/desk/api/login", "login", login, methods=["POST"])
        app.add_url_rule("/desk/api/activate", "activate", activate, methods=["POST"])

    @app.post(prefix + "/api/logout")
    def logout():
        if desktop:
            return desktop.logout()
        with transaction(root) as db:
            signed_in(db, clock())
            db.execute(
                "DELETE FROM sessions WHERE hash=?",
                (digest(request.cookies.get(COOKIE, "")),),
            )
        response = jsonify(ok=True)
        response.delete_cookie(
            COOKIE, path="/", secure=True, httponly=True, samesite="Lax"
        )
        return response

    def manage(uid):
        now = clock()
        with transaction(root) as db:
            signed_in(db, now, admin=True)
            if (
                uid <= 1
                or uid > 2**63 - 1
                or not db.execute("SELECT id FROM staff WHERE id=?", (uid,)).fetchone()
            ):
                abort(404, "账号不存在")
            action = payload("action")["action"]
            if action == "reset":
                return new_code(db, uid, now)
            if action not in ("enable", "disable"):
                abort(400, "请选择有效操作")
            if action == "disable":
                db.execute("DELETE FROM sessions WHERE staff_id=?", (uid,))
            db.execute(
                "UPDATE staff SET enabled=? WHERE id=?", (int(action == "enable"), uid)
            )
            return jsonify(ok=True)

    def accounts():
        now = clock()
        with transaction(root, request.method == "POST") as db:
            signed_in(db, now, admin=True)
            if request.method == "HEAD":
                # Test desktop access without loading the staff list or parsing a write.
                return "", 200, {"Content-Type": "application/json"}
            if request.method == "GET":
                rows = db.execute("""SELECT id,username as user,label,enabled,expires,
                    password_hash IS NOT NULL as activated FROM staff WHERE id<>1 ORDER BY id DESC""")
                return jsonify(accounts=[dict(r) for r in rows])
            data = payload("user", "label")
            name, label = data["user"].strip().lower(), data["label"].strip()
            if (
                not re.fullmatch("[a-z0-9][a-z0-9_.-]{2,31}", name)
                or name == "admin"
                or not 1 <= len(label) <= 24
                or not label.isprintable()
            ):
                abort(400, "账号需 3 至 32 位，显示名称不超过 24 字")
            try:
                uid = db.execute(
                    "INSERT INTO staff(username,label,created) VALUES(?,?,?)",
                    (name, label, now),
                ).lastrowid
            except sqlite3.IntegrityError:
                abort(409, "账号已存在")
            return new_code(db, uid, now), 201

    if desktop:
        app.add_url_rule(
            "/admin/api/accounts", "accounts", accounts, methods=["GET", "POST"]
        )
        app.add_url_rule(
            "/admin/api/accounts/<int:uid>", "manage", manage, methods=["POST"]
        )

    @app.route(prefix + "/api/today", methods=["GET", "POST"])
    def today():
        write = request.method == "POST"
        with transaction(root, write) as db:
            now = clock()
            uid = signed_in(db, now)["id"]
            day = datetime.fromtimestamp(now, LOCAL).date().isoformat()
            record = inbox.read(db, uid, day)
            if write:
                body = request.get_json(silent=True)
                extra = (
                    ["status"]
                    if isinstance(body, dict) and body.get("action") == "edit"
                    else []
                )
                data = payload("day", "version", "action", "text", *extra)
                if data["day"] != day or data["version"] != record["version"]:
                    abort(409, "名单已更新，请核对后重新操作")
                op = data["action"]
                if op not in ("add", "remove", "edit") or not data["text"].strip():
                    abort(400, "请填写姓名或学号")
                if op == "edit":
                    names = [data["text"].strip()]
                else:
                    action, names = parse(
                        ("未签到 " if op == "add" else "撤销 ") + data["text"].strip(),
                        limit=200,
                    )
                    if action != op or not names:
                        abort(400, "请填写中文姓名或 13 位学号，多人用空格或顿号分隔")
                error = inbox.update(
                    db,
                    uid,
                    day,
                    record,
                    op,
                    names,
                    now,
                    "网页",
                    status=data.get("status", "pending"),
                )
                if error:
                    abort(400, error)
            return jsonify(
                day=day,
                version=record["version"],
                rows=[
                    {"name": n, "status": "pending", **val}
                    for n, val in record["pending"].items()
                ],
            )

    return app
