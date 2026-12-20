"""Read-only coordination on trusted main. Never export logs or private drafts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from white_list_archive.publishing import public_snapshot

WORKFLOW = "transform-reviewed-captures.yml"


def api(path):
    return subprocess.check_output(
        ["gh", "api", "repos/{}/actions/{}".format(os.environ["GITHUB_REPOSITORY"], path)],
        stderr=subprocess.DEVNULL, timeout=90)


def jobs_for(run, revision):
    if (run["path"] != ".github/workflows/" + WORKFLOW or run["head_branch"] != "main"
            or run["status"] != "completed" or run["event"] == "pull_request"
            or run["head_repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"]):
        raise ValueError("Untrusted transform")
    jobs = json.loads(api(f"runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100"))["jobs"]
    logs = []
    for name in ("transform (0)", "transform (1)"):
        job, = [j for j in jobs if j["name"] == name and j["head_sha"] == run["head_sha"]]
        logs.append(api(f"jobs/{job['id']}/logs").decode("utf-8-sig"))
    import prepare_refresh_trial as refresh
    inputs = refresh.evidence(*logs)
    if inputs[1] != revision:
        raise ValueError("Stale robot state")
    return inputs


def prepare(root, revision):
    import prepare_refresh_trial as refresh
    source = os.environ.get("SOURCE_RUN")
    run = (json.loads(api("runs/" + str(int(source)))) if source else
           json.loads(api(f"workflows/{WORKFLOW}/runs?branch=main&status=completed&per_page=1"))["workflow_runs"][0])
    print("transform_run", run["id"], "attempt", run["run_attempt"])
    inputs = jobs_for(run, revision)
    for name in refresh.queue.HTML_PAIRS:
        try:
            draft = refresh.prepare(name, *inputs)
        except (KeyError, ValueError, TypeError, AttributeError):
            print(name, "hold_for_review")
            continue
        if draft:
            with (root / (name + ".json")).open("x") as out:
                json.dump(draft, out)
            print(name, "private_draft_for_review", refresh.digest(draft))
        else:
            print(name, "already_compared")


def main():
    selector = json.loads(Path("data/publication/public_snapshot.json").read_bytes())
    revision = subprocess.check_output(["git", "rev-parse", "refs/remotes/origin/robot-state"], text=True).strip()
    print("robot_revision", revision, "selector", selector["release_tag"])
    failed = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        def coverage():
            report = json.loads(subprocess.check_output([sys.executable, "scripts/coverage_queue.py"],
                                                        stderr=subprocess.DEVNULL))
            assert report["robot_revision"] == revision
            print(json.dumps(report, separators=(",", ":")))

        def reuse():
            result = subprocess.check_output([sys.executable, "-m", "white_list_archive.acquisition.reuse_queue",
                                              "--prepare-in", str(root / "reuse")], stderr=subprocess.DEVNULL)
            print(json.dumps(json.loads(result)))

        def live():
            result = public_snapshot.verify_live(selector)
            if len(result["live_files_verified"]) != 5:
                raise ValueError("Incomplete readback")
            print(json.dumps(result), "live=5/5")

        for name, operation in (("coverage", coverage), ("reuse", reuse),
                                ("refresh", lambda: prepare(root, revision)), ("pages", live)):
            try:
                operation()
            except Exception as exc:
                failed.append(name)
                print(name, "blocked", type(exc).__name__)
    print("approvals=0 publications=0", "blocked", failed)
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
