"""Read-only, aggregate audit of one completed main transform attempt."""
import argparse
from collections import Counter
import json
import re
import subprocess

REPO = "colazeta/italian-anti-mafia-whitelist"
PATH = ".github/workflows/transform-reviewed-captures.yml"
FIELDS = (
    "new_attempts", "current_check_attempts", "historical_attempts", "extracted",
    "fresh_quarantines", "unverified_attempts", "reused", "reused_quarantines",
    "quarantined", "blocked", "attachment_reviews", "private_readback_verified",
    "new_grid_held_rows", "publications",
)


def fetch(path):
    return subprocess.run(
        ["gh", "api", f"repos/{REPO}/actions/{path}"], check=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90,
    ).stdout.decode("utf-8")


def number(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid count")
    return value


def job_log(run, attempt, job):
    return subprocess.run(
        ["gh", "run", "view", str(run), "--repo", REPO, "--attempt", str(attempt),
         "--job", str(job), "--log"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90,
    ).stdout.decode("utf-8")


def measure(log, shard):
    # Only the two aggregate lines emitted by candidate_extract.
    reports, lanes = [], []
    for line in log.splitlines():
        job, _, entry = line.partition("\t")
        step, _, entry = entry.partition("\t")
        if job != f"transform ({shard})" or step != "Extract unbound archived candidates for private review":
            continue
        _, _, body = entry.partition(" ")
        if body.startswith('{"attachment_reviews":'):
            reports.append(json.loads(body))
        elif body.startswith("transform_triage "):
            lane = json.loads(body.removeprefix("transform_triage "))
            if lane["lane"] == "unbound":
                lanes.append(lane)
    (report,), (lane,) = reports, lanes
    if (number(report["schema_version"]) != 1 or number(report["shards"]) != 4
            or number(report["shard"]) != shard or lane["report_verified"] is not True):
        raise ValueError("Missing or mismatched private report")
    counts = Counter({k: number(report[k]) for k in FIELDS})
    counts["verified_rows"] = number(lane["verified_rows"])
    counts["reused_rows"] = number(lane["reused_rows"])
    counts["new_attachments"] = sum(number(r["files"]) for r in lane["new_attachments"])
    failures = Counter()
    for row in lane["failures"]:
        failures[row["reason"]] += number(row["count"])
    expected = Counter(new_extraction_refusal=counts["fresh_quarantines"],
                       prior_extraction_refusal=counts["reused_quarantines"],
                       unverified_attempt=counts["unverified_attempts"])
    if (counts["publications"] or counts["blocked"] or failures != expected
            or counts["quarantined"] != expected.total()
            or counts["verified_rows"] != sum(number(r["rows"]) for r in lane["new_candidates"])
            or counts["new_attachments"] > counts["attachment_reviews"]
            or counts["new_attempts"] != counts["current_check_attempts"] + counts["historical_attempts"]
            or counts["new_attempts"] != counts["extracted"] + counts["fresh_quarantines"]
            + counts["unverified_attempts"] + counts["new_attachments"]
            or counts["private_readback_verified"] != counts["extracted"] + counts["reused"]
            + counts["fresh_quarantines"] + counts["reused_quarantines"] + counts["attachment_reviews"]):
        raise ValueError("Unbalanced candidate report")
    return counts


def audit(run, attempt, read=fetch, logs=job_log):
    if not number(run) or not number(attempt):
        raise ValueError("Expected positive run and attempt")
    path = f"runs/{run}/attempts/{attempt}"
    meta = json.loads(read(path))
    if (meta["id"] != run or meta["run_attempt"] != attempt or meta["path"] != PATH
            or meta["status"] != "completed" or meta["head_branch"] != "main"
            or meta["head_repository"]["full_name"] != REPO
            or meta["event"] not in ("push", "workflow_run", "schedule", "workflow_dispatch")
            or not re.fullmatch("[a-f0-9]{40}", meta["head_sha"])):
        raise ValueError("Unexpected transform")
    listing = json.loads(read(path + "/jobs?per_page=100"))
    if listing["total_count"] != len(listing["jobs"]):
        raise ValueError("Incomplete job list")
    jobs = {}
    for job in listing["jobs"]:
        match = re.fullmatch(r"transform \(([0-3])\)", job["name"])
        if not match:
            continue
        shard = int(match[1])
        if (shard in jobs or job["run_id"] != run or job["run_attempt"] != attempt
                or job["head_sha"] != meta["head_sha"] or job["status"] != "completed"
                or job["conclusion"] not in ("success", "failure")
                or number(job["id"]) in jobs.values()):
            raise ValueError("Inconsistent shard")
        jobs[shard] = job["id"]
    if len(jobs) != 4:
        raise ValueError("Four shards required")
    total = Counter()
    for shard, job_id in sorted(jobs.items()):
        total.update(measure(logs(run, attempt, job_id), shard))
    return dict(run=run, attempt=attempt, event=meta["event"], revision=meta["head_sha"],
                transform_succeeded=meta["conclusion"] == "success", jobs=jobs, candidates=total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=int)
    parser.add_argument("attempt", type=int)
    args = parser.parse_args()
    try:
        result = audit(args.run, args.attempt)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError):
        parser.exit(1, "Candidate balance unavailable. Verify run, attempt and aggregate logs.\n")
    print(json.dumps(result, sort_keys=True))
