"""Read-only schedule audit. Run from repository root with Python 3 and gh."""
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
    print(json.dumps(list(summary(inventory(Path(".")), data["workflow_runs"])), indent=2))
