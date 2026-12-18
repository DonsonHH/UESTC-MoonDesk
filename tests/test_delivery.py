"""The signed-out page may cache only its versioned public files."""

import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from moondesk import staff
from moondesk.qq_inbox import Inbox
from tests.test_qq_inbox import ORIGIN


class Delivery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.desk = self.root / "desk"
        shutil.copytree(staff.STATIC, self.desk)
        self.enterContext(patch.object(staff, "STATIC", self.desk))
        self.client = staff.create_desk(
            self.root, ORIGIN, None, Inbox(self.root)
        ).test_client()

    def get(self, path, **kwargs):
        return self.client.get(path, base_url=ORIGIN, **kwargs)

    def urls(self):
        with self.get("/") as page:
            self.assertTrue(page.cache_control.no_store)
            urls = re.findall(r'"(/desk/assets/[0-9a-f]{24}/[^"]+)"', page.text)
        self.assertEqual({Path(u).name for u in urls}, {"desk.js", "desk.css", "campus.svg"})
        self.assertEqual(len({u.rsplit("/", 1)[0] for u in urls}), 1)
        return urls

    def test_only_versioned_public_files_are_immutable(self):
        urls = self.urls()
        for url in urls:
            with self.get(url) as reply:
                self.assertEqual(reply.data, (self.desk / Path(url).name).read_bytes())
                self.assertTrue(reply.cache_control.public)
                self.assertTrue(reply.cache_control.immutable)
                self.assertNotIn("Set-Cookie", reply.headers)
                etag = reply.headers["ETag"]
            with self.get(url, headers={"If-None-Match": etag}) as cached:
                self.assertEqual(cached.status_code, 304)
                self.assertTrue(cached.cache_control.immutable)
        prefix = urls[0].rsplit("/", 1)[0]
        for path, code in [
            ("/desk/assets/desk.js", 200), ("/desk/api/me", 200),
            (prefix + "/admin.js", 404), (prefix + "/index.html", 404),
            ("/desk/assets/unknown/desk.js", 404), ("/admin", 404),
        ]:
            with self.get(path) as reply:
                self.assertEqual(reply.status_code, code)
                self.assertTrue(reply.cache_control.no_store)

    def test_replaced_files_never_serve_new_bytes_at_an_old_address(self):
        first = self.urls()
        previous = self.desk / ".previous"
        previous.mkdir()
        for url in first:
            shutil.copy2(self.desk / Path(url).name, previous)
        with (self.desk / "desk.css").open("ab") as out:
            out.write(b"\n/* replacement */\n")
        second = self.urls()
        self.assertNotEqual(first, second)
        for url in first:
            with self.get(url) as response:
                self.assertEqual(response.data, (previous / Path(url).name).read_bytes())
        (previous / "desk.css").write_bytes(b"wrong version")
        with self.get(first[0]) as response:
            self.assertEqual(response.status_code, 404)
            self.assertTrue(response.cache_control.no_store)
