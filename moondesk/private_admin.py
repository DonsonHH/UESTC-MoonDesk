"""Desktop access over the existing restricted SSH loopback forward."""

import re
import secrets
import threading
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from flask import abort, jsonify, redirect, request

from moondesk.qq_inbox import Inbox
from moondesk.staff import create_desk, digest

LOCAL_ORIGIN = "http://127.0.0.1:8473"
LOCAL_COOKIE = "moon_private_desktop"
LIFETIME = 8 * 3600


class Desktop:
    def __init__(self, public_key, clock):
        if not isinstance(public_key, Ed25519PublicKey):
            raise TypeError("Expected a paired desktop")
        self.public_key, self.clock = public_key, clock
        self.lock = threading.Lock()
        self.pending, self.active = {}, {}

    def attach(self, app):
        app.add_url_rule(
            "/api/interface",
            "interface",
            lambda: jsonify(adminInterface=True, backgroundWorker=False, desktop=True),
        )
        app.add_url_rule("/api/desktop-challenge", "challenge", self.challenge)
        app.add_url_rule("/admin/enter", "enter", self.enter, methods=["POST"])

    def issue(self, entries, duration, capacity, *, hash_value=False):
        now = self.clock()
        value = secrets.token_urlsafe(32)
        with self.lock:
            for key in list(entries):
                if entries[key] <= now:
                    del entries[key]
            if len(entries) >= capacity:
                del entries[next(iter(entries))]
            entries[digest(value) if hash_value else value] = now + duration
        return value

    def challenge(self):
        return jsonify(challenge=self.issue(self.pending, 60, 64))

    def enter(self):
        source = request.headers.get("Origin", "")
        if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{4,5}", source):
            abort(403)
        nonce = request.form.get("challenge", "")
        signature = request.form.get("signature", "")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{43}", nonce) or not re.fullmatch(
            r"[0-9a-f]{128}", signature
        ):
            abort(403)
        try:
            self.public_key.verify(
                bytes.fromhex(signature),
                ("moon-desk-v1\n" + nonce + "\n" + source).encode(),
            )
        except InvalidSignature:
            abort(403)
        with self.lock:
            if self.pending.pop(nonce, 0) <= self.clock():
                abort(403)
            self.active.pop(self.identity(), None)
        value = self.issue(self.active, LIFETIME, 8, hash_value=True)
        response = redirect("/admin", 303)
        response.set_cookie(
            LOCAL_COOKIE,
            value,
            httponly=True,
            samesite="Strict",
            path="/admin",
            max_age=LIFETIME,
        )
        return response

    @staticmethod
    def identity():
        return digest(request.cookies.get(LOCAL_COOKIE, ""))

    def allowed(self):
        with self.lock:
            return self.active.get(self.identity(), 0) > self.clock()

    def logout(self):
        with self.lock:
            self.active.pop(self.identity(), None)
        r = jsonify(ok=True)
        r.delete_cookie(LOCAL_COOKIE, path="/admin", httponly=True, samesite="Strict")
        return r


def create_private(root, public_key, *, clock=time.time, staff_origin=None):
    return create_desk(
        root,
        LOCAL_ORIGIN,
        None,
        Inbox(root),
        clock=clock,
        desktop=Desktop(public_key, clock),
        staff_origin=staff_origin,
    )
