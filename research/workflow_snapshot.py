"""Adapters for manual GET requests. No client, scheduler, job launch or mutation."""
from datetime import datetime, timezone
from pathlib import Path

from workflow_readback import REPOSITORY, TRANSFORM, git, inventory, report, sources, utc


_RUN = ("id", "run_attempt", "head_sha", "path", "event", "head_branch", "created_at",
        "updated_at", "run_started_at", "status", "conclusion")
_JOB = ("started_at", "completed_at", "status", "conclusion")


def _pages(get, route, kind):
    results = []
    total = None
    for page in range(1, 101):
        response = get(route + ("&" if "?" in route else "?") + f"per_page=100&page={page}")
        if total is None:
            total = response["total_count"]
        if total != response["total_count"] or type(total) is not int or total < 0:
            raise ValueError("Pagination changed during collection")
        rows = response[kind]
        results.extend(rows)
        if len(results) >= total or not rows:
            break
    if len(results) != total or len({row["id"] for row in results}) != total:
        raise ValueError("Incomplete or overlapping API pages")
    return results


def _keep(row, keys):
    return {key: row[key] for key in keys}


def _batch(get, route, size=5):
    response = get(route + f"&per_page={size}")
    rows = response["workflow_runs"]
    if len(rows) != min(size, response["total_count"]):
        raise ValueError("Unexpected sample size")
    return dict(total=response["total_count"], rows=[_keep(row, _RUN) for row in rows])


def collect(get):
    """Capture only the repository's current main workflow paths. See workflow-readback.md."""
    checkout = git("rev-parse", "HEAD").strip()
    files = sources(checkout)
    started = utc(datetime.now(timezone.utc))
    remote = get("git/ref/heads/main")["object"]["sha"]
    if checkout != remote:
        raise ValueError("Checkout differs from main")
    robot = get("git/ref/heads/robot-state")["object"]["sha"]
    registry = _pages(get, "actions/workflows", "workflows")
    workflows, scheduled, totals, extras = {}, {}, {}, {}
    for row in registry:
        if row["path"] not in files:
            continue
        path, name = row["path"], Path(row["path"]).name
        if name in workflows or type(row["id"]) is not int:
            raise ValueError("Unclear workflow registration")
        route = f"actions/workflows/{row['id']}/runs?branch=main"
        sample = _batch(get, route)
        runs = sample["rows"]
        success = next((r for r in runs if r["conclusion"] == "success"), None)
        if runs and not success:
            success = next(iter(_batch(get, route + "&status=success", 1)["rows"]), None)
        workflows[name] = dict(_keep(row, ("path", "id", "state", "created_at")),
                               main_records=sample["total"], recent=runs,
                               last=next(iter(runs), None), latest_success=success)
        if "schedule" in inventory(files[path])["triggers"]:
            clock = route + "&event=schedule"
            scheduled[name] = [_keep(r, _RUN) for r in _pages(get, clock, "workflow_runs")]
            totals[name] = _batch(get, clock, 1)["total"]
        if name == TRANSFORM:
            extras["transform_callback"] = _batch(get, route + "&event=workflow_run")
            extras["transform_push"] = _batch(get, route + "&event=push")
    if get("git/ref/heads/main")["object"]["sha"] != checkout:
        raise ValueError("Main changed during collection")
    data = dict(repository=REPOSITORY, start=started, observed_at=utc(datetime.now(timezone.utc)),
                checkout=checkout, remote_at_start=remote, robot_state=robot,
                workflows=workflows, registry_entries=len(registry), schedule=scheduled,
                schedule_totals=totals, **extras)
    report(data, files)
    return data


def attempts(get, data, cache=None):
    """One response per completed run and attempt, reused across overlapping samples."""
    result = report(data, sources(data["checkout"]))
    samples = [w["recent"] + [w["latest_success"]] for w in result["workflows"]]
    samples.extend(s["events"] for s in result["calendar"].values())
    samples.extend(s["recent"] for s in result["transform_samples"].values())
    entries = {}
    for sample in samples:
        for row in sample:
            if not row or row["status"] != "completed" or str(row["id"]) in entries:
                continue
            key = str(row["id"])
            identity = dict(run_id=row["id"], run_attempt=row["run_attempt"], head_sha=row["head_sha"])
            old = (cache or {}).get(key)
            if (old and all(old.get(k) == v for k, v in identity.items())
                    and old.get("total_count") == len(old["jobs"])):
                entries[key] = dict(identity, total_count=len(old["jobs"]),
                                    jobs=[_keep(job, _JOB) for job in old["jobs"]])
                continue
            jobs = _pages(get, f"actions/runs/{key}/attempts/{row['run_attempt']}/jobs", "jobs")
            if any(_keep(job, identity) != identity for job in jobs):
                raise ValueError("Wrong job attempt")
            entries[key] = dict(identity, total_count=len(jobs), jobs=[_keep(job, _JOB) for job in jobs])
    return entries
