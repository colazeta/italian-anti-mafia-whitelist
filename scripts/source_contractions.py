"""Find sudden reductions in the size of already bound source bodies, not exits."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys


def contractions(catalog, state):
    """Compare distinct capture events for the same approved series at one URL.

    The first discrepant read is eligible for a single focused recheck. Keep the
    alert if it recurs and never count two consecutive small bodies as a recovery.
    """
    for robot in catalog["robots"]:
        key = robot["authority_key"]
        current = state["robots"].get(key, {})
        if current.get("authority_key") != key:
            continue
        for source in robot["sources"]:
            item = current.get("resources", {}).get(source["url"], {})
            series = source["source_key"]
            if (item.get("role") != "source" or series not in item.get("source_keys", [])
                    or item.get("last_checked_at") != current.get("checked_at")):
                continue
            events = [e for e in item.get("capture_history", [])
                      if e.get("source_key") == series and e.get("http_status") == 200]
            if len(events) < 3:
                continue
            last = events[-1]
            if (not last.get("capture_id") or last["capture_id"] not in item.get("capture_ids", [])
                    or not last.get("sha256") == item.get("sha256") == item.get("archived_sha256")
                    or last.get("byte_size") != item.get("byte_size")):
                continue
            for i in range(len(events)-2, max(0, len(events)-9), -1):
                window = events[i-1:]
                a, b = window[:2]
                if (not a.get("sha256") == b.get("sha256")
                        or a.get("byte_size") != b.get("byte_size")):
                    continue
                if not all(e.get("capture_id") and re.fullmatch("[0-9a-f]{64}", e.get("sha256") or "")
                           and type(e.get("byte_size")) is int and e["byte_size"] > 0
                           and e.get("captured_at") for e in window):
                    continue
                if (len(set(e["capture_id"] for e in window)) != len(window)
                        or any(x["captured_at"] >= y["captured_at"] for x, y in zip(window, window[1:]))):
                    continue
                size = b["byte_size"]
                if size >= 10_000 and all(e["byte_size"] * 5 <= size for e in window[2:]):
                    yield dict(authority=key, source=series, baseline=size, latest=last["byte_size"],
                               small_reads=len(window)-2)
                    break


def targets(catalog, state):
    return sorted({r["authority"] for r in contractions(catalog, state) if r["small_reads"] == 1})


if __name__ == "__main__":
    catalog = json.loads(Path("data/source_registry/prefecture_robots.json").read_bytes())
    rows = list(contractions(catalog, json.loads(Path(sys.argv[1]).read_bytes())))
    print("Source body size alerts", len(rows))
    for row in rows:
        print(row["source"], row["baseline"], row["latest"], row["small_reads"])
