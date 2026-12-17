"""Run the static guide and one official QQ private-message endpoint."""

import queue
import threading

from moondesk.qq_bot import QQError, identifier


class PrivateReplies:
    def __init__(self, client, owner):
        self.client = client
        self.owner = identifier(owner)
        self.queue = queue.Queue(maxsize=32)
        threading.Thread(target=self._run, name="private-replies", daemon=True).start()

    def __call__(self, target, text, mid):
        if target != self.owner or not mid:
            return
        try:
            self.queue.put_nowait((text, mid))
        except queue.Full:
            print("private_reply=queue_full", flush=True)

    def _run(self):
        while True:
            text, mid = self.queue.get()
            try:
                self.client.send("user", self.owner, text, msg_id=mid)
                print("private_reply=accepted", flush=True)
            except QQError as error:
                code = error.code if str(error.code).isdigit() else "unconfirmed"
                print("private_reply=failed code=" + str(code), flush=True)
            except (OSError, ValueError, TypeError, RuntimeError, KeyError):
                print("private_reply=unconfirmed", flush=True)
            finally:
                self.queue.task_done()

    def drain(self):
        self.queue.join()
