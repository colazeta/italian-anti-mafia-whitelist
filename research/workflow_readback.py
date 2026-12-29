"""Reconcile local, aggregate GitHub Actions metadata with an exact workflow tree."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workflow_calendar import TRANSFORM, calendar, instant, stats, utc
from workflow_inventory import REVISION, git, inventory, sources


REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
_ACTIVE = {"requested", "waiting", "pending", "queued", "in_progress"}
_FINISHED = {"success", "failure", "cancelled", "timed_out", "skipped", "neutral",
             "action_required", "stale", "startup_failure"}
_FAILURES = {"failure", "timed_out", "startup_failure"}
_EVENTS = {"push", "pull_request", "pull_request_target", "workflow_dispatch", "workflow_run",
           "workflow_call", "schedule", "issue_comment", "issues", "release", "repository_dispatch"}


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate JSON key")
    return result


def _integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError("Invalid run count or identifier")
    return value


def _run(row, path, cutoff):
    """Keep only public metadata; ignore labels, messages, details and any supplied duration."""
    status, outcome, event = row["status"], row["conclusion"], row["event"]
    if (row["path"] not in (path, path + "@main", path + "@refs/heads/main")
            or row.get("head_branch", "main") != "main"
            or not REVISION.fullmatch(row["head_sha"]) or event not in _EVENTS
            or not ((status == "completed" and outcome in _FINISHED)
                    or (status in _ACTIVE and outcome is None))):
        raise ValueError("Inconsistent run identity or state")
    created, updated = instant(row["created_at"]), instant(row["updated_at"])
    started = instant(row["run_started_at"]) if row.get("run_started_at") else None
    if not created <= updated <= cutoff or (started and not created <= started <= updated):
        raise ValueError("Run chronology or cutoff mismatch")
    attempt = _integer(row["run_attempt"], 1)
    result = dict(id=_integer(row["id"], 1), run_attempt=attempt, head_sha=row["head_sha"],
                  event=event, path=path, status=status, conclusion=outcome, created_at=utc(created),
                  run_started_at=utc(started) if started else None, updated_at=utc(updated),
                  created_to_updated_s=int((updated - created).total_seconds()) if status == "completed" else None,
                  first_start_s=int((started - created).total_seconds()) if started and attempt == 1 else None)
    return result


def _sample(rows, path, cutoff):
    runs = [_run(row, path, cutoff) for row in rows]
    if len({r["id"] for r in runs}) != len(runs):
        raise ValueError("Repeated run ID within a sample")
    return runs


def _metrics(runs):
    # Each trigger has its own sample. Elapsed time is neither billable nor CPU time.
    by_status = Counter(item["conclusion"] or item["status"] for item in runs)
    return dict(sample=len(runs), statuses=dict(by_status),
                successful=by_status["success"], failed=sum(by_status[k] for k in _FAILURES),
                cancelled=by_status["cancelled"], pending=sum(by_status[k] for k in _ACTIVE),
                attempts_after_first=sum(r["run_attempt"] - 1 for r in runs),
                first_start_s=stats(r["first_start_s"] for r in runs),
                created_to_updated_s=stats(r["created_to_updated_s"] for r in runs), billable_minutes=None)


def _workflow(path, metadata, definition, cutoff):
    if (metadata["path"] != path or metadata["state"] not in
            {"active", "disabled_fork", "disabled_inactivity", "disabled_manually", "deleted"}):
        raise ValueError("Workflow registration mismatch")
    recent = _sample(metadata["recent"], path, cutoff)
    total = _integer(metadata["main_records"])
    if len(recent) != min(5, total):
        raise ValueError("Unexpected recent sample size")
    last = _run(metadata["last"], path, cutoff) if metadata.get("last") else None
    success = _run(metadata["latest_success"], path, cutoff) if metadata.get("latest_success") else None
    if (last != next(iter(recent), None) or any(
            instant(a["created_at"]) < instant(b["created_at"]) for a, b in zip(recent, recent[1:]))
            or (success and (success["conclusion"] != "success" or not total))
            or (success and success not in recent and (
                len(recent) == total or instant(success["created_at"]) > instant(recent[-1]["created_at"])))
            or any(r["conclusion"] == "success" and
                   (not success or instant(r["created_at"]) > instant(success["created_at"])) for r in recent)):
        raise ValueError("Workflow summary and recent sample disagree")
    failure = next((r for r in recent if r["conclusion"] in _FAILURES), None)
    triggers = definition["triggers"]
    if instant(metadata["created_at"]) > cutoff:
        raise ValueError("Workflow registered after cutoff")
    return dict(**definition, path=path, workflow_id=_integer(metadata["id"], 1), state=metadata["state"],
                dispatch_only=set(triggers) == {"workflow_dispatch"},
                registered_at=utc(instant(metadata["created_at"])), main_records=total,
                recent=recent, last=last, latest_success=success, last_failure_in_sample=failure,
                sample=_metrics(recent), events={event: _metrics([r for r in recent if r["event"] == event])
                                                for event in sorted({r["event"] for r in recent})},
                recovery_checks=["verify_attempt_and_inputs", "preserve_pending_results"] + (
                    ["inspect_upstream_attempt"] if "workflow_run" in triggers else []) + (
                    ["check_closed_windows"] if "schedule" in triggers else []) + (
                    ["verify_dispatch_scope"] if "workflow_dispatch" in triggers else []))


def _transform_samples(data, cutoff):
    evidence = {}
    for field, event in (("transform_callback", "workflow_run"), ("transform_push", "push")):
        if field not in data:
            continue
        batch = data[field]
        runs = _sample(batch["rows"], ".github/workflows/" + TRANSFORM, cutoff)
        total = _integer(batch["total"])
        if (len(runs) != min(5, total) or any(r["event"] != event for r in runs)
                or any(instant(a["created_at"]) < instant(b["created_at"]) for a, b in zip(runs, runs[1:]))):
            raise ValueError("Incorrect trigger in additional transform sample")
        evidence[event] = dict(total=total, recent=runs, sample=_metrics(runs))
    return evidence


def _attempt(row, payload, cutoff):
    """The API's updated_at can change months after a job actually stopped."""
    if (row["status"] != "completed" or _integer(payload["run_id"], 1) != row["id"]
            or _integer(payload["run_attempt"], 1) != row["run_attempt"]
            or payload["head_sha"] != row["head_sha"]):
        raise ValueError("Unmatched job attempt")
    jobs = payload["jobs"]
    if not isinstance(jobs, list) or _integer(payload.get("total_count", len(jobs))) != len(jobs):
        raise ValueError("Incomplete job response")
    intervals, states = [], Counter()
    created = instant(row["created_at"])
    for job in jobs:
        if job["status"] not in _ACTIVE | {"completed"} or job["conclusion"] not in _FINISHED | {None}:
            raise ValueError("Unknown job state")
        if job["status"] != "completed" or job["conclusion"] is None:
            # A completed run can still expose a job with both in_progress and
            # success. Preserve the run-level result without promoting this job.
            states["inconsistent"] += 1
            continue
        states[job["conclusion"]] += 1
        if job["conclusion"] == "skipped" or not job.get("started_at") or not job.get("completed_at"):
            continue
        start, end = instant(job["started_at"]), instant(job["completed_at"])
        if not created <= start <= end <= cutoff:
            raise ValueError("Job chronology or cutoff mismatch")
        intervals.append((start, end))
    condition = ("no_jobs" if not jobs else "inconsistent_job_state" if states["inconsistent"]
                 else "all_skipped" if states["skipped"] == len(jobs)
                 else "missing_timestamps" if len(intervals) + states["skipped"] != len(jobs)
                 else "measured")
    result = dict(jobs=len(jobs), statuses=dict(states), timed_jobs=len(intervals), timing_status=condition,
                  all_jobs_succeeded=bool(jobs) and states["success"] == len(jobs),
                  attempt_span_s=None, summed_job_s=None, first_job_latency_s=None)
    if condition == "measured":
        first = min(t for t, _ in intervals)
        result.update(attempt_span_s=int((max(t for _, t in intervals) - first).total_seconds()),
                      summed_job_s=sum(int((b - a).total_seconds()) for a, b in intervals),
                      first_job_latency_s=int((first - created).total_seconds()) if row["run_attempt"] == 1 else None)
    return result


def _timing(rows, details):
    sample = [details.get(str(r["id"]), {}) for r in rows]
    return dict(sample=len(rows), completed=sum(r["status"] == "completed" for r in rows),
                with_job_response=sum(bool(item) for item in sample),
                timing_statuses=dict(Counter(d.get("timing_status", "not_supplied") for d in sample)),
                job_statuses=dict(sum((Counter(d.get("statuses", {})) for d in sample), Counter())),
                run_and_all_jobs_succeeded=sum(r["conclusion"] == "success" and d.get("all_jobs_succeeded", False)
                                               for r, d in zip(rows, sample)),
                jobs=sum(d.get("jobs", 0) for d in sample),
                timed_jobs=sum(d.get("timed_jobs", 0) for d in sample),
                attempt_span_s=stats(d.get("attempt_span_s") for d in sample),
                summed_job_s=stats(d.get("summed_job_s") for d in sample),
                first_job_latency_s=stats(d.get("first_job_latency_s") for d in sample))


def report(data, files, job_data=None):
    started, cutoff = instant(data["start"]), instant(data["observed_at"])
    revision = data["checkout"]
    if (started > cutoff or not REVISION.fullmatch(revision) or revision != data["remote_at_start"]
            or not REVISION.fullmatch(data["robot_state"]) or data.get("repository", REPOSITORY) != REPOSITORY):
        raise ValueError("Snapshot interval, repository or revision mismatch")
    workflows = data["workflows"]
    if (set(workflows) != {Path(p).name for p in files} or not files
            or len({_integer(v["id"], 1) for v in workflows.values()}) != len(files)
            or _integer(data["registry_entries"]) < len(files)):
        raise ValueError("Registry coverage or workflow identity mismatch")
    schedules, totals = data["schedule"], data.get("schedule_totals")
    if totals is not None and set(totals) != set(schedules):
        raise ValueError("Incomplete schedule totals")
    items, clocks = [], {}
    for path, source in sorted(files.items()):
        name, definition = Path(path).name, inventory(source)
        item = _workflow(path, workflows[name], definition, cutoff)
        items.append(item)
        if "schedule" in definition["triggers"]:
            runs = _sample(schedules[name], path, cutoff)
            total = _integer(totals[name]) if totals is not None else None
            if total is not None and not {r["id"] for r in item["recent"] if r["event"] == "schedule"}.issubset(
                    {r["id"] for r in runs}):
                raise ValueError("Scheduled event missing from paginated history")
            clocks[name] = dict(calendar(name, source, definition, runs, cutoff, started, total), events=runs)
    if set(clocks) != set(schedules):
        raise ValueError("Schedule coverage mismatch")

    extras = _transform_samples(data, cutoff)
    seen = {}
    for group in ([w["recent"] for w in items] + [[w["latest_success"]] for w in items if w["latest_success"]]
                  + [v["events"] for v in clocks.values()]
                  + [v["recent"] for v in extras.values()]):
        for run in group:
            if seen.setdefault(str(run["id"]), run) != run:
                raise ValueError("Conflicting run ID across samples")
    # The optional job detail in the original snapshots has no attempt ID.
    # Do not assign those counts to a new attempt or expose free-text steps.
    combined = [r for item in items for r in item["recent"]]
    jobs = [job for item in items for job in item["jobs"].values()]
    details = {}
    if job_data is not None:
        if not isinstance(job_data, dict) or set(job_data) - seen.keys():
            raise ValueError("Unexpected job evidence")
        details = {key: _attempt(seen[key], payload, cutoff) for key, payload in job_data.items()}
    for group in [*items, *extras.values()]:
        group["timing"] = _timing(group["recent"], details)
    for clock in clocks.values():
        clock["timing"] = _timing(clock["events"], details)
    counts = dict(workflows=len(items), active=sum(item["state"] == "active" for item in items),
                  sampled_workflows=sum(bool(w["recent"]) for w in items), jobs=len(jobs),
                  workflow_concurrency=sum(bool(item["concurrency"]) for item in items),
                  job_concurrency=sum(bool(job["concurrency"]) for job in jobs),
                  triggers=dict(Counter(k for item in items for k in item["triggers"])),
                  recent_main=_metrics(combined), recent_main_timing=_timing(combined, details),
                  distinct_runs_timing=_timing(list(seen.values()), details))
    return dict(schema_version=1, repository=REPOSITORY, branch_filter="main", checkout=revision,
                robot_state=data["robot_state"],
                start=utc(started), observed_at=utc(cutoff), registry_entries=data["registry_entries"],
                summary=counts, workflows=items, calendar=clocks, transform_samples=extras, attempts=details)


def _csv(path, rows):
    def safe(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        for row in rows:
            writer.writerow({k: safe(v) for k, v in row.items()})


def write(directory, result):
    directory.mkdir()
    with (directory / "report.json").open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        output.write("\n")
    reference = dict(checkout=result["checkout"], observed_at=result["observed_at"])
    rows = []
    for record in result["workflows"]:
        latest, success, failure = (record[k] or {} for k in ("last", "latest_success", "last_failure_in_sample"))
        triggers, stats = record["triggers"], record["sample"]
        rows.append(dict(**reference, workflow=record["path"], state=record["state"],
                         triggers="|".join(triggers),
                         inputs="|".join(triggers.get("workflow_dispatch", {}).get("inputs", {})),
                         upstream="|".join(triggers.get("workflow_run", {}).get("workflows", [])),
                         jobs=len(record["jobs"]), workflow_concurrency=bool(record["concurrency"]),
                         job_concurrency=sum(bool(j["concurrency"]) for j in record["jobs"].values()),
                         main_records=record["main_records"], sample=stats["sample"], successes=stats["successful"],
                         failures=stats["failed"], cancelled=stats["cancelled"], pending=stats["pending"],
                         last_trigger=latest.get("event"), last_run=latest.get("id"), attempt=latest.get("run_attempt"),
                         last_state=latest.get("conclusion") or latest.get("status", "unobserved"),
                         latest_success=success.get("id"), last_failure_in_sample=failure.get("id"),
                         measured_spans=record["timing"]["attempt_span_s"]["n"],
                         excluded_spans=record["timing"]["attempt_span_s"]["excluded"],
                         attempt_median_s=record["timing"]["attempt_span_s"]["median"],
                         attempt_p95_s=record["timing"]["attempt_span_s"]["p95"],
                         updated_n=stats["created_to_updated_s"]["n"],
                         updated_excluded=stats["created_to_updated_s"]["excluded"],
                         updated_median_s=stats["created_to_updated_s"]["median"],
                         updated_p95_s=stats["created_to_updated_s"]["p95"]))
    _csv(directory / "workflows.csv", rows)
    windows = [dict(**reference, workflow=name, total_checked=values["api_total"] is not None,
                    **{**row, "ids": "|".join(map(str, row["ids"]))})
               for name, values in result["calendar"].items() for row in values["windows"]]
    if windows:
        _csv(directory / "windows.csv", windows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Local JSON containing aggregate metadata only")
    parser.add_argument("destination", type=Path, help="A new directory outside the checkout")
    parser.add_argument("--jobs", type=Path, help="Optional per-attempt metadata without job names or logs")
    args = parser.parse_args(argv)
    try:
        raw = args.snapshot.read_bytes()
        data = json.loads(raw, object_pairs_hook=_unique)
        files = sources(data["checkout"])
        when = datetime.fromtimestamp(int(git("show", "-s", "--format=%ct", data["checkout"])), timezone.utc)
        if when > instant(data["start"]):
            raise ValueError("Checkout newer than sample")
        jobs = args.jobs.read_bytes() if args.jobs else None
        result = report(data, files, json.loads(jobs, object_pairs_hook=_unique) if jobs is not None else None)
        if jobs is not None:
            result["jobs_sha256"] = sha256(jobs).hexdigest()
        result["input_sha256"] = sha256(raw).hexdigest()
        write(args.destination, result)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError, subprocess.SubprocessError):
        parser.exit(1, "Workflow readback unavailable. Check snapshot, local revisions and output path.\n")
    print(json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    main()
