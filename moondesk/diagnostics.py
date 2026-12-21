"""Offline log checks. Never print log lines, user data, or exception details."""

import json
import re
import sys
from argparse import ArgumentParser
from pathlib import Path


def check_collected(snapshot):
    """Distinguish an observed account state from a failed status lookup."""
    if not isinstance(snapshot, dict) or snapshot.get("probe_error"):
        return False
    if snapshot.get("bound") is False:
        return True
    return snapshot.get("bound") is True and snapshot.get("live_state") in (
        "alive", "session_only", "expired", "unknown", "missing"
    )


_EVENTS = {
    "callback": re.compile(r"\bprivate_callback=failed\b"),
    "reply": re.compile(r"\bprivate_reply=(?:failed|queue_full|unconfirmed)\b"),
    "delivery": re.compile(r"\bprivate_(?:receipt|rescan)=(?:unknown|rejected_\d+)\b"),
    "worker": re.compile(r"\bprivate_(?:receipt|rescan|plan_hint)_error="),
    "traceback": re.compile(r"Traceback \(most recent call last\):"),
}


def summarize_log(lines):
    """Count recognized events from a text stream without retaining the input."""
    counts = dict.fromkeys(_EVENTS, 0)
    try:
        for line in lines:
            for category, pattern in _EVENTS.items():
                if pattern.search(line):
                    counts[category] += 1
    except (OSError, ValueError, TypeError):
        return {"collection_ok": False, "ok": False, "counts": None}
    return {"collection_ok": True, "ok": not any(counts.values()), "counts": counts}


def main(argv=None):
    parser = ArgumentParser(description="Summarize a local MoonDesk log without uploading it.")
    parser.add_argument("log", type=Path)
    parser.add_argument("--probe", type=Path, help="Optional JSON status snapshot from an integration")
    args = parser.parse_args(argv)
    try:
        with args.log.open(encoding="utf-8-sig") as log:
            result = summarize_log(log)
        if args.probe:
            with args.probe.open(encoding="utf-8-sig") as probe:
                collected = check_collected(json.load(probe))
            result["probe_ok"] = collected
            result["collection_ok"] &= collected
            result["ok"] &= collected
    except (OSError, ValueError):
        result = {"collection_ok": False, "ok": False, "counts": None}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
