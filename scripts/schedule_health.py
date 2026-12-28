"""Read-only schedule audit. Run from repository root with Python 3 and gh."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess
import sys


def inventory(root):
    files = sorted((root / ".github/workflows").glob("*.y*ml"))
    if not files:
        raise ValueError("No workflows found. Run from the repository root.")
    for path in files:
        source = path.read_text(encoding="utf-8")
        if re.search(r"^  schedule:", source, re.M):
            yield path.as_posix(), bool(re.search(r"^concurrency:", source, re.M))


def windows(source, path, runs, now):
    """Observe run creation in UTC intervals, not a causal mapping to cron ticks."""
    block = re.search(r"^  schedule:\n(.*?)(?=^\S|^  \S|\Z)", source, re.M | re.S)
    if not block or now.tzinfo is None:
        return None
    rules = []
    for line in block[1].splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"""    - cron: (['"])(\d{1,2}) (\d{1,2}) \* \* (\*|[0-6]|[0-6]-[0-6])\1""", line)
        if not match:
            return None
        minute, hour, days = match.group(2, 3, 4)
        start, end = (0, 6) if days == "*" else (int(days[0]), int(days[-1]))
        if start > end or int(hour) > 23 or int(minute) > 59:
            return None
        rules.append((int(hour), int(minute), range(start, end + 1)))

    if not rules:
        return None
    now = now.astimezone(timezone.utc)
    slots = set()
    for offset in range(22):
        day = now - timedelta(days=offset)
        for hour, minute, weekdays in rules:
            slot = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if slot <= now and slot.isoweekday() % 7 in weekdays:
                slots.add(slot)
    latest = sorted(slots)[-3:]
    starts = set()
    for r in runs:
        if r["event"] != "schedule" or r["path"].split("@")[0] != path:
            continue
        created = datetime.fromisoformat(r["created_at"].replace("Z", "+00:00"))
        if created.tzinfo is None:
            raise ValueError("Missing UTC offset")
        if created <= now:
            starts.add((created, r["id"]))
    results = []
    for i, slot in enumerate(latest):
        end = latest[i+1] if i+1 < len(latest) else None
        observed = sorted((t, key) for t, key in starts if t >= slot and (end is None or t < end))
        results.append(dict(start=slot.isoformat(), open=end is None,
                            seconds_elapsed=int(((end or now)-slot).total_seconds()),
                            observed_ids=[key for _, key in observed],
                            first_seconds=int((observed[0][0]-slot).total_seconds()) if observed else None))
    return results


def summary(paths, runs):
    for path, serialised in paths:
        recent = sorted((r for r in runs if r["event"] == "schedule"
                         and r["path"].split("@")[0] == path),
                        key=lambda r: (r["created_at"], r["id"]), reverse=True)[:5]
        last = recent[0] if recent else {}
        failed = sum(r.get("conclusion") in ("failure", "timed_out") for r in recent)
        yield dict(workflow=path, concurrency_declared=serialised,
                   status=last.get("conclusion") or last.get("status", "unobserved"),
                   failures=failed, sampled=len(recent), last=last.get("html_url"),
                   created=last.get("created_at"))


if __name__ == "__main__":
    # A bounded sample, not a freshness or publication guarantee.
    if "--stdin" in sys.argv:
        data = json.load(sys.stdin)
    else:
        data = json.loads(subprocess.check_output([
            "gh", "api", "repos/{owner}/{repo}/actions/runs?event=schedule&per_page=100"
        ]))
    reports = list(summary(inventory(Path(".")), data["workflow_runs"]))
    if "--windows" in sys.argv:
        now = datetime.now(timezone.utc)
        for report in reports:
            path = report["workflow"]
            report["observed_at"] = now.isoformat()
            report["windows"] = windows(Path(path).read_text(encoding="utf-8"), path,
                                        data["workflow_runs"], now)
    print(json.dumps(reports, indent=2))
