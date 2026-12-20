"""Read-only coordination on trusted main. Never export logs or private drafts."""
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile

from white_list_archive.publishing import public_snapshot

WORKFLOW = "transform-reviewed-captures.yml"


def api(path):
    # Job logs redirect to a short-lived signed URL. curl drops the GitHub
    # Authorization header on cross-host redirects. Never log the destination.
    label = "log" if path.endswith("/logs") else "jobs" if "/jobs?" in path else "run"
    url = "https://api.github.com/repos/{}/actions/{}".format(os.environ["GITHUB_REPOSITORY"], path)
    result = subprocess.run(
        ["curl", "--silent", "--location", "--proto", "=https", "--max-redirs", "3",
         "--retry", "2", "--max-time", "75", "--header", "@-", "--write-out", "%{http_code}", url],
        input=("Authorization: Bearer " + os.environ["GH_TOKEN"] + "\n").encode(),
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=240)
    code = result.stdout[-3:]
    print("actions_api", label, result.returncode, int(code) if code.isdigit() else 0)
    if result.returncode or code != b"200":
        raise RuntimeError("Unavailable Actions evidence")
    return result.stdout[:-3]


def validate_transform(run):
    if (run["path"] != ".github/workflows/" + WORKFLOW or run["head_branch"] != "main"
            or run["status"] != "completed" or run["event"] == "pull_request"
            or run["head_repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"]):
        raise ValueError("Untrusted transform")


# The two report producers do not import the isolated Vercelli source-only
# preflight. It has no writes and its own protected receipt. Do not generalise
# this exception to other readers, source configuration, or data.
NON_REPORT_PATHS = frozenset({
    "scripts/operational_queues.py",
    "tests/test_operational_queues.py",
    "docs/operations/operational-queues.md",
    ".github/workflows/operational-queues.yml",
    ".github/workflows/transform-reviewed-captures.yml",
    "src/white_list_archive/acquisition/vercelli_archive_preflight.py",
    "tests/test_vercelli_archive_preflight.py",
})


def require_report_inputs(run):
    """Reuse an earlier trusted observation only with unchanged report inputs."""
    sha = run["head_sha"]
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ValueError("Invalid transform revision")
    if subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        raise ValueError("Transform is not an ancestor of current main")
    changed = set(subprocess.check_output(
        ["git", "diff", "--name-only", "--no-renames", "-z", sha, "HEAD", "--"],
        text=True).split("\0")) - {""}
    if changed - NON_REPORT_PATHS:
        raise ValueError("Report producer or input changed")


def select_refresh_run():
    """Only robot-triggered transforms emit both protected reports."""
    source = os.environ.get("SOURCE_RUN")
    if source:
        run = json.loads(api("runs/" + str(int(source))))
        validate_transform(run)
        if run["event"] == "workflow_run":
            return run
        if run["event"] not in {"push", "workflow_dispatch"}:
            raise ValueError("Unexpected transform event")
        print("source_only_transform", run["id"], "event", run["event"])
    # A source-only push can legitimately lack a census. Use one complete
    # robot-triggered attempt, not its census mixed with the new readiness.
    # Never fall back to older evidence after a current robot run fails a gate.
    run, = json.loads(api(
        f"workflows/{WORKFLOW}/runs?branch=main&event=workflow_run&status=completed&per_page=1"
    ))["workflow_runs"]
    validate_transform(run)
    if run["event"] != "workflow_run":
        raise ValueError("Missing robot-triggered transform")
    return run


def jobs_for(run, revision, *, include_summary=False):
    validate_transform(run)
    try:
        jobs = json.loads(api(f"runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100"))["jobs"]
    except RuntimeError:
        latest = json.loads(api(f"runs/{run['id']}/jobs?filter=latest&per_page=100"))["jobs"]
        jobs = [j for j in latest if j["run_attempt"] == run["run_attempt"]]
    logs = []
    for name in ("transform (0)", "transform (1)"):
        job, = [j for j in jobs if j["name"] == name and j["head_sha"] == run["head_sha"]]
        logs.append(api(f"jobs/{job['id']}/logs").decode("utf-8-sig"))
    import prepare_refresh_trial as refresh
    inputs = refresh.evidence(*logs)
    if inputs[1] != revision:
        raise ValueError("Stale robot state")
    if include_summary:
        return inputs, refresh._one(logs[0], "scope", "coverage_census")
    return inputs


def potenza_draft(summary, inputs):
    """Derive review metadata only, using the same evidence as the HTML queue."""
    from datetime import date
    import re
    import prepare_refresh_trial as refresh
    _, revision, state, national, selector = inputs
    key = "potenza-combined"
    entry = summary["selected_refresh"]["trial_comparisons"].get(key, {})
    if entry.get("state") != "review_changed_records":
        return None
    sig = entry.get("next_trial_signatures", {})
    if (sig.get("independently_verified_receipts") != 2 or sig.get("publication_approved") is not False
            or sig.get("official_edition_date_verified") is not False
            or sig.get("parser_revision") != "potenza_combined@2"
            or entry.get("physical_reconciled") is not True):
        raise ValueError("Require two verified observations")
    day = date.fromisoformat(sig["observed_on"])
    counts = entry["physical_census"]
    n = counts["observations"]
    statuses = {k: counts[k] for k in ("listed", "pending", "renewal_update_in_progress")}
    source, = [s for s in national["sources"] if s["source_key"] == key]
    old = refresh.queue.comparable(source, refresh.queue.comparison_trial("potenza"))
    robot = state["robots"]["potenza"]
    current = robot["resources"][source["resource_url"]]
    if (summary["revision"] != revision or summary["report_verified"] is not True
            or summary["selector"] != selector["release_tag"] or counts["complete"] is not True
            or n != sum(statuses.values()) or n != counts["physical_rows"] or n != entry["observations"]
            or old["reference_date"] != entry["baseline_date"] or day.isoformat() <= old["reference_date"]
            or current["sha256"] != sig["source_sha256"] or current["sha256"] == old["sha256"]
            or any(not re.fullmatch("[a-f0-9]{64}", sig[k]) for k in (
                "source_sha256", "semantic_sha256", "public_records_sha256"))):
        raise ValueError("Inconsistent observed series")
    doc = f"docs/sources/potenza-private-trial-{day}.md"
    label = f"{day.day} {('January February March April May June July August September October November December').split()[day.month-1]} {day.year}"
    item = dict(old, sha256=current["sha256"], reference_date=str(day), last_source_update=str(day),
                expected_source_rows=n, semantic_sha256=sig["semantic_sha256"],
                last_source_update_basis=f"Observed official mutable-source boundary on {label} after matching two independently archived responses. No edition timestamp or legal effect inferred.",
                notes=f"Private trial only. Keep the two matching archived responses and all source observations. See {doc}.")
    change = dict(count=n, statuses=statuses, parser=item["parser"], sha256=item["sha256"],
                  reference_date=str(day), records_sha256=sig["public_records_sha256"])
    target = dict(national, sources=[item if s["source_key"] == key else s for s in national["sources"]])
    return dict(config=dict(national, sources=[item]), changes={key: change}, parser_versions={key: "2"},
                robot_revision=revision, trial=dict(schema_version=1, review_document=doc,
                baseline_manifest_sha256=refresh.digest(selector), source_config_sha256=refresh.digest(target)))


def prepare(root, revision):
    import prepare_refresh_trial as refresh
    run = select_refresh_run()
    print("transform_run", run["id"], "attempt", run["run_attempt"],
          "head_sha", run["head_sha"])
    require_report_inputs(run)
    inputs, summary = jobs_for(run, revision, include_summary=True)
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

    try:
        draft = potenza_draft(summary, inputs)
        if draft:
            with (root / "potenza.json").open("x") as out:
                json.dump(draft, out)
            print("potenza private_draft_for_review", refresh.digest(draft))
        else:
            print("potenza", summary["selected_refresh"]["trial_comparisons"].get(
                "potenza-combined", {}).get("state", "no_comparison"))
    except (ValueError, KeyError, TypeError, AttributeError):
        print("potenza hold_for_review")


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
