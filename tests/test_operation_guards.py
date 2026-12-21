"""Only synthetic authorization revisions, diagnostic events and check results."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from moondesk.receipt_policy import authorization_is_current, preflight_retry_allowed
from moondesk.diagnostics import check_collected, main, summarize_log


class OperationGuards(unittest.TestCase):
    def test_revoked_replaced_or_disabled_authorization_is_stale(self):
        self.assertTrue(authorization_is_current("v1", "v1", enabled=True))
        for old, new, enabled in [
            ("v1", "v2", True), ("v1", None, True), (None, None, True),
            ("v1", "v1", False), ("v1", "v1", "false"),
        ]:
            self.assertFalse(authorization_is_current(old, new, enabled=enabled))

    def test_retry_requires_three_explicit_decisions(self):
        for transient in (True, False, None, 1):
            for reauth in (True, False, None):
                for attempted in (True, False, None):
                    allowed = preflight_retry_allowed(
                        retryable=transient, needs_reauthorization=reauth,
                        write_attempted=attempted,
                    )
                    self.assertEqual(
                        allowed, transient is True and reauth is False and attempted is False
                    )

    def test_failed_query_is_not_an_empty_successful_check(self):
        self.assertFalse(check_collected(None))
        self.assertFalse(check_collected({}))
        self.assertFalse(check_collected({"bound": True, "live_state": "unreachable"}))
        self.assertFalse(check_collected({"bound": True, "live_state": None}))
        self.assertTrue(check_collected({"bound": True, "live_state": "session_only"}))
        self.assertTrue(check_collected({"bound": False}))

    def test_log_summary_uses_only_counts_and_rejects_unreadable_input(self):
        log = StringIO(
            "private_callback=failed type=sample DO_NOT_ECHO\n"
            "private_reply=queue_full\nprivate_reply=unconfirmed\n"
            "private_reply=accepted\nprivate_plan_hint_error=TimeoutError\n"
            "private_receipt=rejected_123\n"
        )
        result = summarize_log(log)
        self.assertFalse(result["ok"])
        self.assertTrue(result["collection_ok"])
        self.assertEqual(sum(result["counts"].values()), 5)
        self.assertNotIn("DO_NOT_ECHO", str(result))
        log.close()
        self.assertEqual(summarize_log(log), {"collection_ok": False, "ok": False, "counts": None})
        self.assertTrue(summarize_log(["private_reply=accepted"])["ok"])

    def test_cli_does_not_disclose_paths_or_convert_failed_queries_into_success(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "private.log"
            probe = Path(directory) / "private.json"
            for data, code in [
                (None, 1), ("bad JSON", 1), ('{"bound": false}', 0),
                ('{"bound":true,"live_state":"unreachable"}', 1),
                ('{"bound":true,"live_state":"session_only"}', 0),
            ]:
                if data is not None:
                    log.write_text("private_reply=accepted\n", encoding="utf8")
                    probe.write_text(data, encoding="utf8")
                output = StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main([str(log), "--probe", str(probe)]), code)
                self.assertNotIn(directory, output.getvalue())
                self.assertEqual(json.loads(output.getvalue())["ok"], code == 0)
