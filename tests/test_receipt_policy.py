"""Safety checks with synthetic, offline data. No external calls."""

import unittest
from datetime import datetime

from moondesk.qq_inbox import LOCAL
from moondesk.receipt_policy import ReceiptConflict, check_snapshot, check_window, receipt_count


def t(h, m=0, s=0, day=17):
    return datetime(2026, 12, day, h, m, s, tzinfo=LOCAL).timestamp()


def snapshot():
    return {
        "groups": [{"id": "alpha"}],
        "group_id": "",
        "pending": [],
        "total_pending_count": 0,
        "confirmed": [{"record_id": "one", "display_status": "FILLED"}],
    }


class ReceiptSafety(unittest.TestCase):
    def test_no_write_before_21_or_after_midnight(self):
        for stamp in [t(0), t(20, 59, 59), t(0, day=18), t(22, day=18)]:
            with self.assertRaises(ReceiptConflict):
                check_window(stamp, "2026-12-17")
        for stamp in [t(21), t(23, 59, 59)]:
            check_window(stamp, "2026-12-17")

    def test_two_empty_lists_or_missing_group_never_mean_complete(self):
        for changes in [
            {"confirmed": []},
            {"groups": []},
            {"group_id": "gone"},
            {"total_pending_count": 1},
            {"total_pending_count": None},
        ]:
            with self.assertRaises(ReceiptConflict):
                check_snapshot({**snapshot(), **changes})
        check_snapshot(snapshot())

    def test_overlap_or_duplicate_is_an_inconsistent_read(self):
        for changes in [
            {"pending": [{"record_id": "one"}], "total_pending_count": 1},
            {"confirmed": snapshot()["confirmed"] * 2},
        ]:
            with self.assertRaises(ReceiptConflict):
                check_snapshot({**snapshot(), **changes})

    def test_result_must_match_the_actual_result_not_only_membership(self):
        for status, normal, abnormal in [
            ("FILLED", 1, 0),
            ("NORMAL", 1, 0),
            ("ABNORMAL", 0, 1),
            ("UNRECOGNIZED", 0, 0),
            ("", 0, 0),
            (None, 0, 0),
        ]:
            current = snapshot()
            current["confirmed"][0]["display_status"] = status
            self.assertEqual(receipt_count("normal", {"one"}, current), normal)
            self.assertEqual(receipt_count("abnormal", {"one"}, current), abnormal)
            self.assertEqual(receipt_count("cancel", {"one"}, current), 0)
        current = {
            **snapshot(),
            "pending": [{"record_id": "one"}],
            "confirmed": [],
            "total_pending_count": 1,
        }
        self.assertEqual(receipt_count("cancel", {"one"}, current), 1)

    def test_reported_group_is_readable_but_not_writable(self):
        checked = {**snapshot(), "groups": [{"id": "alpha", "report_completed": True}]}
        check_snapshot(checked)
        with self.assertRaises(ReceiptConflict):
            check_snapshot(checked, for_write=True)
