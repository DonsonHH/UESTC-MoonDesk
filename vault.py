"""Authenticated storage for local daily worklists. No school credentials."""

import hashlib
import hmac
import json
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class Vault:
    def __init__(self, directory):
        root = Path(directory)
        root.mkdir(parents=True, mode=0o700, exist_ok=True)
        key_file = root / "desk.key"
        if not key_file.exists():
            if (root / "reports.sqlite3").exists():
                raise RuntimeError("Existing database has no matching desk.key")
            try:
                fd = os.open(key_file, os.O_EXCL | os.O_CREAT | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                with os.fdopen(fd, "wb") as fout:
                    fout.write(AESGCM.generate_key(bit_length=256))
                    fout.flush()
                    os.fsync(fout.fileno())
        self.key = key_file.read_bytes()
        if len(self.key) != 32:
            raise ValueError("Invalid desk.key")
        self.aead = AESGCM(self.key)

    def seal(self, value, purpose):
        nonce = os.urandom(12)
        plain = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
        return nonce + self.aead.encrypt(nonce, plain, purpose.encode())

    def open(self, value, purpose):
        return json.loads(self.aead.decrypt(value[:12], value[12:], purpose.encode()))

    def digest(self, namespace, value):
        return hmac.new(
            self.key, (namespace + "\0" + value).encode(), hashlib.sha256
        ).hexdigest()
