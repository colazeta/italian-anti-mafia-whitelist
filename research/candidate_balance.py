"""Read-only, aggregate audit of one completed main transform attempt."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess

REPO = "colazeta/italian-anti-mafia-whitelist"
PATH = ".github/workflows/transform-reviewed-captures.yml"
STEP = "Extract unbound archived candidates for private review"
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
        if job != f"transform ({shard})" or step != STEP:
            continue
        _, _, body = entry.partition(" ")
        if body.startswith('{"attachment_reviews":'):
            reports.append(json.loads(body))
        elif body.startswith("transform_triage "):
            lane = json.loads(body.removeprefix("transform_triage "))
            if lane["lane"] == "unbound":
                lanes.append(lane)
    (report,), (lane,) = reports, lanes
    return reconcile(report, lane, shard)


def reconcile(report, lane, shard):
    if (lane["lane"] != "unbound" or number(report["schema_version"]) != 1 or number(report["shards"]) != 4
            or number(report["shard"]) != shard or lane["report_verified"] is not True):
        raise ValueError("Missing or mismatched private report")
    counts = Counter({k: number(report[k]) for k in FIELDS})
    counts["verified_rows"] = number(lane["verified_rows"])
    counts["reused_rows"] = number(lane["reused_rows"])
    counts["new_attachments"] = sum(number(r["files"]) for r in lane["new_attachments"])
    failures = Counter()
    for row in lane["failures"]:
        if row["reason"] not in ("new_extraction_refusal", "prior_extraction_refusal", "unverified_attempt"):
            raise ValueError("Unexpected refusal")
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


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


def _select(obj, fields, strict=True):
    if not isinstance(obj, dict) or (strict and set(obj) != set(fields)):
        raise ValueError("Unexpected aggregate structure")
    return {key: obj[key] for key in fields}


def _projection(report, lane, strict=True):
    counts = _select(report, FIELDS + ("schema_version", "shard", "shards"), strict)
    tables = {"failures": ("reason", "count"), "new_candidates": ("rows",),
              "new_attachments": ("files",)}
    triage = _select(lane, ("lane", "report_verified", "verified_rows", "reused_rows", *tables), strict)
    for name, fields in tables.items():
        if not isinstance(triage[name], list):
            raise ValueError("Unexpected triage structure")
        triage[name] = [_select(row, fields, strict) for row in triage[name]]
    return counts, triage


def _timestamp(value):
    # Actions exposes step boundaries to the second, stdout has fractions.
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")


def _step(job):
    (step,) = [row for row in job["steps"] if row["name"] == STEP]
    if (not number(step["number"]) or step["status"] != "completed"
            or step["conclusion"] not in ("success", "failure")
            or sum(row["number"] == step["number"] for row in job["steps"]) != 1):
        raise ValueError("Missing or repeated extraction step")
    return step


def from_output(log, job):
    """Project raw Actions output in memory. Drop every other field and line."""
    step = _step(job)
    reports, lanes = [], []
    marker = False
    for line in log.splitlines():
        match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\.\d+Z (.*)", line)
        if not match:
            continue
        stamp, body = match.groups()
        stamp += "Z"
        if not step["started_at"] <= stamp <= step["completed_at"]:
            continue
        if body.startswith("##[group]Run python -m white_list_archive.acquisition.candidate_extract "):
            if marker:
                raise ValueError("Repeated command")
            marker = True
        if not marker:
            continue
        if body.startswith('{"attachment_reviews":'):
            reports.append((stamp, json.loads(body, object_pairs_hook=_unique)))
        elif body.startswith("transform_triage "):
            lane = json.loads(body.removeprefix("transform_triage "), object_pairs_hook=_unique)
            if lane["lane"] == "unbound":
                lanes.append((stamp, lane))
    ((reported_at, report),), ((triaged_at, lane),) = reports, lanes
    counts, triage = _projection(report, lane, strict=False)
    return dict(job=job["id"], step=step["number"], reported_at=reported_at, triaged_at=triaged_at,
                counts=counts, triage=triage)


def _part(part, job, shard):
    step = _step(job)
    _select(part, ("job", "step", "reported_at", "triaged_at", "counts", "triage"))
    if (number(part["job"]) != job["id"] or number(part["step"]) != step["number"]
            or not _timestamp(step["started_at"]) <= _timestamp(part["reported_at"])
            <= _timestamp(part["triaged_at"]) <= _timestamp(step["completed_at"])):
        raise ValueError("Mismatched extraction step")
    counts, triage = _projection(part["counts"], part["triage"])
    return reconcile(counts, triage, shard)


def _packet(raw, run, attempt, revision):
    data = json.loads(raw, object_pairs_hook=_unique)
    _select(data, ("schema", "run", "attempt", "revision", "parts"))
    if (number(data["schema"]) != 1 or number(data["run"]) != run or number(data["attempt"]) != attempt
            or data["revision"] != revision or not isinstance(data["parts"], list) or len(data["parts"]) != 4):
        raise ValueError("Mismatched aggregate packet")
    return data["parts"]


def audit(run, attempt, read=fetch, logs=job_log, *, aggregates=None, collect=None):
    if not number(run) or not number(attempt):
        raise ValueError("Expected positive run and attempt")
    if aggregates is not None and collect is not None:
        raise ValueError("Choose only one aggregate source")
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
    jobs, metadata = {}, {}
    for job in listing["jobs"]:
        match = re.fullmatch(r"transform \(([0-3])\)", job["name"])
        if not match:
            continue
        shard = int(match[1])
        if (shard in jobs or job["run_id"] != run or job["run_attempt"] != attempt
                or job["head_sha"] != meta["head_sha"] or job["status"] != "completed"
                or job["conclusion"] not in ("success", "failure")
                or not number(job["id"]) or job["id"] in jobs.values()):
            raise ValueError("Inconsistent shard")
        jobs[shard] = job["id"]
        metadata[shard] = job
    if len(jobs) != 4:
        raise ValueError("Four shards required")
    if collect is not None:
        # A failed direct read never silently switches to previously supplied files.
        packet = dict(schema=1, run=run, attempt=attempt, revision=meta["head_sha"],
                      parts=[from_output(read(f"jobs/{jobs[i]}/logs"), metadata[i]) for i in range(4)])
        aggregates = (json.dumps(packet, sort_keys=True) + "\n").encode()
    total = Counter()
    details = {}
    if aggregates is None:
        for shard, job_id in sorted(jobs.items()):
            total.update(measure(logs(run, attempt, job_id), shard))
    else:
        parts = _packet(aggregates, run, attempt, meta["head_sha"])
        for shard, part in enumerate(parts):
            total.update(_part(part, metadata[shard], shard))
        details["aggregate_sha256"] = hashlib.sha256(aggregates).hexdigest()
        details["evidence"] = "github_job_output" if collect is not None else "supplied_aggregates"
        if collect is not None:
            with collect.open("xb") as dest:
                dest.write(aggregates)
    return dict(run=run, attempt=attempt, event=meta["event"], revision=meta["head_sha"],
                transform_succeeded=meta["conclusion"] == "success", jobs=jobs, candidates=total,
                **details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=int)
    parser.add_argument("attempt", type=int)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--collect", type=Path, help="project direct job logs to a new aggregate file")
    group.add_argument("--aggregates", type=Path, help="check supplied aggregates against live job metadata")
    args = parser.parse_args()
    try:
        raw = args.aggregates.read_bytes() if args.aggregates is not None else None
        result = audit(args.run, args.attempt, aggregates=raw, collect=args.collect)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError):
        parser.exit(1, "Candidate balance unavailable. Verify run, attempt and aggregate logs.\n")
    print(json.dumps(result, sort_keys=True))
