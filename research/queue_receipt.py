"""Reduce one completed operational job. Never persist its log or preparation drafts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from candidate_balance import REPO, fetch
from national_readback import _unique, compare, read
from queue_readback import JOB, _verified_work, identical, require, stamp

COLUMNS = {"authority", "register", "action", "originals", "version", "verified", "trial", "products",
           "acquired_pair_at", "waiting_hours"}
TRIGGER = "##[group]Run python scripts/operational_queues.py"


def _run(run, revision, expected, event, file):
    require(run["name"] == expected and run["event"] == event and run["path"] == ".github/workflows/" + file)
    require(run["head_sha"] == revision and run["head_branch"] == "main")
    require(run["status"] == "completed" and run["conclusion"] == "success")
    require(run["repository"]["full_name"] == run["head_repository"]["full_name"] == REPO)
    require(all(type(run[k]) is int and run[k] > 0 for k in ("id", "run_attempt")))


def _records(log, job, step):
    """Read only the exact checkout and the requested operation's output window."""
    entered = False
    revisions, pairs, upstream, work = [], [], [], []
    selected = {}
    for line in log.splitlines():
        match = re.fullmatch(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\.\d+Z (.*)", line)
        if not match:
            continue
        time, body = match.groups()
        time += "Z"  # Actions metadata resolves timestamps to whole seconds.
        if job["started_at"] <= time <= step["started_at"] and re.fullmatch("[a-f0-9]{40}", body):
            revisions.append(body)
        if not step["started_at"] <= time <= step["completed_at"]:
            continue
        if body == TRIGGER:
            require(not entered)
            entered = True
        if not entered:
            continue
        if pair := re.fullmatch(r"robot_revision ([a-f0-9]{40}) selector (public-data-\d+-\d+)", body):
            pairs.append(pair.groups())
        if origin := re.fullmatch(r"archive_refresh_run ([1-9]\d*) attempt ([1-9]\d*) head ([a-f0-9]{40})", body):
            upstream.append(origin.groups())
        if not body.startswith("{"):
            continue
        row = json.loads(body, object_pairs_hook=_unique)
        if "edition_route" in row:
            require(set(row) == {"edition_route"})
            work.append({k: v for k, v in row["edition_route"].items() if k in COLUMNS})
        for key in ("selector", "robot_revision", "publications", "queue_comparison", "edition_pipeline",
                    "mode", "blocked", "delivery_credit"):
            if key in row:
                require(key not in selected)
                selected[key] = row[key]
    require(revisions == [job["head_sha"]] and entered and len(upstream) == len(pairs) == 1)
    require(pairs[0] == (selected["robot_revision"], selected["selector"]))
    require(selected["mode"] == "review_only" and selected["delivery_credit"] is None)
    identical([selected["blocked"], selected["publications"]], [[], 0])
    return selected, work, upstream[0]


def reduce_job(job, run, log, read_api, state, report, ref):
    revision = job["head_sha"]
    _run(run, revision, JOB["flow"], "workflow_run", "operational-queues.yml")
    require(job["workflow_name"] == run["name"] and job["name"] == "reconcile"
            and job["status"] == "completed" and job["conclusion"] == "success"
            and job["head_branch"] == "main")
    identical([job["run_id"], job["run_attempt"]], [run["id"], run["run_attempt"]])
    step, = [s for s in job["steps"] if s["name"] == JOB["step"]]
    require(step["status"] == "completed" and step["conclusion"] == "success")
    require(stamp(job["started_at"]) <= stamp(step["started_at"]) <= stamp(step["completed_at"])
            <= stamp(job["completed_at"]))
    selected, work, (src, attempt, checked) = _records(log, job, step)
    require(checked == revision and int(src) != run["id"])
    source = read_api("runs/" + src + "/attempts/" + attempt)
    _run(source, revision, "Reviewed edition preparation", "push", "reviewed-successors.yml")
    require(source["id"] == int(src) and source["run_attempt"] == int(attempt))
    meta = dict(JOB, source=int(src), source_attempt=int(attempt), run=run["id"], job=job["id"],
                attempt=run["run_attempt"], started=step["started_at"], finished=step["completed_at"],
                code=revision, state=sha256(state).hexdigest(), robot=selected["robot_revision"],
                selector=selected["selector"])
    packet = dict(meta=meta, work=work, comparison=selected["queue_comparison"], summary=selected["edition_pipeline"])
    context = dict(robot_sha256=report["robot_sha256"], selector=report["selector"], ciclo_robot=report)
    _verified_work(packet, context, json.loads(state, object_pairs_hook=_unique)["robots"], ref)
    return packet


def collect(snapshot, job_id, read_bytes=fetch, *, local_log=None):
    """The local-log alternative still requires independent GitHub job and run metadata."""
    require(type(job_id) is int and job_id > 0)
    def api(path):
        return json.loads(read_bytes(path), object_pairs_hook=_unique)
    job = api(f"jobs/{job_id}")
    identical(job["id"], job_id)
    require(all(type(job[k]) is int and job[k] > 0 for k in ("run_id", "run_attempt")))
    run = api(f'runs/{job["run_id"]}/attempts/{job["run_attempt"]}')
    old, _ = compare(snapshot, None)
    log = local_log.read_text(encoding="utf-8-sig") if local_log else read_bytes(f"jobs/{job_id}/logs")
    return reduce_job(job, run, log, api, (snapshot / "state.json").read_bytes(),
                      old, (snapshot / "ref").read_text(encoding="utf-8").strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("job", type=int)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reviewed-log", type=Path, help="Local copy of the exact raw job log, outside Git")
    args = parser.parse_args()
    try:
        packet = collect(args.snapshot, args.job, local_log=args.reviewed_log)
        content = json.dumps(packet, sort_keys=True, allow_nan=False, separators=(",", ":"))
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(content + "\n")
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, OverflowError):
        raise SystemExit("Cannot verify queue evidence or create output") from None


if __name__ == "__main__":
    main()
