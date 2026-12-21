"""Readback checks only. Does not access any network or credentials."""

from datetime import datetime

from moondesk.qq_inbox import LOCAL


class ReceiptConflict(ValueError):
    """No current, unambiguous evidence for the requested school operation."""


def authorization_is_current(started, current, *, enabled):
    """Match an opaque authorization revision, never an account name alone."""
    return bool(enabled is True and started and current and started == current)


def preflight_retry_allowed(*, retryable, needs_reauthorization, write_attempted):
    """A missing or ambiguous signal must never authorize a second attempt."""
    return retryable is True and needs_reauthorization is False and write_attempted is False


def check_window(timestamp, expected_day):
    local = datetime.fromtimestamp(timestamp, LOCAL)
    if local.date().isoformat() != expected_day:
        raise ReceiptConflict("已跨日，请重新核对当天记录。")
    if local.hour < 21:
        raise ReceiptConflict("尚未开始。校方确认时段为北京时间 21:00 至次日 00:00。")


def check_snapshot(snapshot, *, for_write=False):
    groups = snapshot.get("groups") or []
    group_id = snapshot.get("group_id")
    if not groups or (group_id and not any(g.get("id") == group_id for g in groups)):
        raise ReceiptConflict("未核实所选群组，请刷新后重新选择。")
    if for_write and any(
        g.get("report_completed")
        for g in groups
        if not group_id or g.get("id") == group_id
    ):
        raise ReceiptConflict("所选范围中有群组已上报，请先核对校方记录。")
    pending, confirmed = snapshot["pending"], snapshot["confirmed"]
    if not pending and not confirmed:
        raise ReceiptConflict("尚未读取到成员，无法判断是否已完成。")
    ids = [m.get("record_id") for m in pending + confirmed]
    if not all(ids) or len(set(ids)) != len(ids):
        raise ReceiptConflict("待确认与已确认记录不一致，请刷新核对。")
    total = snapshot.get("total_pending_count")
    if (
        type(total) is not int
        or total < len(pending)
        or (not group_id and total != len(pending))
    ):
        raise ReceiptConflict("校方人数和名单不一致，请刷新核对。")


def receipt_count(action, selected_ids, snapshot):
    check_snapshot(snapshot)
    if action == "cancel":
        return len(
            selected_ids.intersection(row["record_id"] for row in snapshot["pending"])
        )
    expected = {"normal": {"FILLED", "NORMAL"}, "abnormal": {"ABNORMAL"}}[action]
    matching = {
        row["record_id"]
        for row in snapshot["confirmed"]
        if row.get("display_status") in expected
        and not (action == "normal" and row.get("abnormal_detail"))
    }
    return len(selected_ids.intersection(matching))
