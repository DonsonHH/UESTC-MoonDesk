"""Local-only deployment test with disposable identities. Uses ports 8472 and 8473."""

import http.client
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path


def run():
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Install Node.js 22 or later")
    for port in (8472, 8473):
        with closing(socket.socket()) as s:
            s.bind(("127.0.0.1", port))
    with tempfile.TemporaryDirectory(prefix="moondesk-test-") as home:
        env = dict(os.environ, HOME=home, USERPROFILE=home, PYTHONDONTWRITEBYTECODE="1")
        origin = "https://desk.example.org"
        state = Path(home) / "state"
        subprocess.run([node, "desktop/pair.mjs"], env=env, check=True)
        public = Path(home) / ".moondesk" / "desktop.pub"
        subprocess.run(
            [
                sys.executable,
                "server.py",
                "init",
                "--public-key",
                str(public),
                "--state",
                str(state),
            ],
            env=env,
            check=True,
        )
        processes = []
        try:
            for task, port, route in (
                ("web", 8472, "/healthz"),
                ("admin", 8473, "/api/interface"),
            ):
                proc = subprocess.Popen(
                    [
                        sys.executable,
                        "server.py",
                        task,
                        "--origin",
                        origin,
                        "--state",
                        str(state),
                    ],
                    env=env,
                )
                processes.append(proc)
                end = time.monotonic() + 12
                while time.monotonic() < end:
                    if proc.poll() is not None:
                        raise RuntimeError(f"{task} stopped")
                    try:
                        with closing(
                            http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                        ) as conn:
                            headers = (
                                {
                                    "Host": "desk.example.org",
                                    "X-Forwarded-Proto": "https",
                                }
                                if task == "web"
                                else {}
                            )
                            conn.request("GET", route, headers=headers)
                            res = conn.getresponse()
                            if res.status != 200:
                                raise RuntimeError(
                                    f"{task} failed with HTTP {res.status}"
                                )
                            res.read()
                            break
                    except ConnectionRefusedError:
                        time.sleep(0.15)
                else:
                    raise RuntimeError(f"{task} start timed out")
            subprocess.run(
                [node, "desktop/launch.mjs", "--verify"],
                env=env,
                check=True,
                timeout=22,
            )
            print("OK: both listeners, temporary device, operator role and logout")
        finally:
            for proc in processes:
                proc.terminate()
                proc.wait(timeout=10)


if __name__ == "__main__":
    run()
