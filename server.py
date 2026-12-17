"""Run one MoonDesk surface on the local loopback interface."""

import json
import os
import re
import time
from argparse import ArgumentParser
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from moondesk.inbox_server import PrivateReplies
from moondesk.private_admin import create_private
from moondesk.qq_bot import QQClient, identifier
from moondesk.qq_inbox import create_site
from moondesk.staff import bootstrap


def public_origin(raw):
    u = urlsplit(raw)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.netloc != u.hostname
        or u.path not in ("", "/")
        or u.query
        or u.fragment
        or not re.fullmatch(r"[a-z0-9.-]+", u.hostname)
    ):
        raise ValueError("Expected an HTTPS origin without paths or credentials")
    return "https://" + u.hostname


def read_public(path):
    key = serialization.load_pem_public_key(path.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise TypeError("Expected an Ed25519 public key")
    return key


def initialize(state, public_file):
    if state.exists() and any(state.iterdir()):
        raise ValueError("Initialize a new empty state directory only")
    key = read_public(public_file)
    state.mkdir(parents=True, mode=0o700, exist_ok=True)
    # The admin is a device identity, never a password-enabled website account.
    bootstrap(state, time.time())
    with (state / "desktop.pub").open("xb") as f:
        f.write(
            key.public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )


def private_bot(path):
    if path is None:
        return None
    cfg = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cfg, dict) or set(cfg) != {
        "app_id",
        "app_secret",
        "callback_key",
        "owner",
    }:
        raise ValueError("Invalid QQ configuration fields")
    if not (
        all(isinstance(v, str) for v in cfg.values())
        and re.fullmatch(r"[a-f0-9]{64}", cfg["callback_key"])
        and re.fullmatch(r"[0-9]{6,20}", cfg["app_id"])
        and 16 <= len(cfg["app_secret"]) <= 128
    ):
        raise ValueError("Invalid QQ configuration")
    identifier(cfg["owner"])
    return cfg


def make_app(surface, state, raw_origin, qq_file=None):
    if not all(
        (state / name).is_file()
        for name in ("reports.sqlite3", "desk.key", "desktop.pub")
    ):
        raise ValueError("Missing state. Run init once or restore a complete backup.")
    origin = public_origin(raw_origin)
    if surface == "admin":
        if qq_file:
            raise ValueError("QQ belongs to the public webhook receiver only")
        return create_private(
            state, read_public(state / "desktop.pub"), staff_origin=origin
        )
    if surface != "web":
        raise ValueError("Choose web or admin")
    cfg = private_bot(qq_file)
    reply = PrivateReplies(QQClient(cfg), cfg["owner"]) if cfg else None
    return create_site(cfg, state, origin, "127.0.0.1/32", reply)


def main():
    os.umask(0o077)
    p = ArgumentParser(description=__doc__)
    p.add_argument("task", choices=("init", "web", "admin"))
    p.add_argument("--state", type=Path, default=Path("state"))
    p.add_argument("--public-key", type=Path)
    p.add_argument("--origin")
    p.add_argument("--qq-file", type=Path)
    a = p.parse_args()
    if a.task == "init":
        if not a.public_key:
            p.error("init requires --public-key")
        initialize(a.state, a.public_key)
        print("Initialized. Start the admin and web listeners separately.")
        return
    if not a.origin:
        p.error("web and admin require --origin")
    from waitress import serve

    app = make_app(a.task, a.state, a.origin, a.qq_file)
    options = {}
    if a.task == "web":
        options.update(
            trusted_proxy="127.0.0.1", trusted_proxy_headers={"x-forwarded-proto"}
        )
    serve(
        app,
        host="127.0.0.1",
        port=8473 if a.task == "admin" else 8472,
        threads=4,
        connection_limit=64,
        max_request_body_size=32768,
        clear_untrusted_proxy_headers=True,
        expose_tracebacks=False,
        **options,
    )


if __name__ == "__main__":
    main()
