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


def require_trusted_transform(run):
    if (run["path"] != ".github/workflows/" + WORKFLOW or run["head_branch"] != "main"
            or run["status"] != "completed" or run["event"] == "pull_request"
            or run["head_repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"]):
        raise ValueError("Untrusted transform")

def require_compatible_inputs(run):
    """Do not reuse a completed census across changed interpretation inputs."""
    head = run["head_sha"]
    # The Vercelli preflight is a separate, source-only diagnostic, not an
    # input to coverage_census or release_readiness.
    for command in (
        ["git", "merge-base", "--is-ancestor", head, "HEAD"],
        ["git", "diff", "--quiet", "--no-ext-diff", head, "HEAD", "--",
         "data", "src", "scripts", "pyproject.toml", "requirements*", "setup.cfg",
         "setup.py", "uv.lock",
         ":(exclude)scripts/operational_queues.py",
         ":(exclude)src/white_list_archive/acquisition/vercelli_archive_preflight.py"],
    ):
        if subprocess.run(command, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode:
            raise ValueError("Changed refresh inputs")


def select_transform():
    # The producer runs coverage_census only for workflow_run (robot sweep).
    # A source-only push can have readiness but cannot supply that census.
    # Choose one entire completed robot-triggered attempt, never mix shards.
    source = os.environ.get("SOURCE_RUN")
    if source:
        run = json.loads(api("runs/" + str(int(source))))
        require_trusted_transform(run)
        if run["event"] == "workflow_run":
            require_compatible_inputs(run)
            return run
        print("refresh_source_without_census", run["id"], run["event"])
    run = json.loads(api(f"workflows/{WORKFLOW}/runs?branch=main&status=completed"
                         "&event=workflow_run&per_page=1"))["workflow_runs"][0]
    require_trusted_transform(run)
    if run["event"] != "workflow_run":
        raise ValueError("Expected robot-triggered transform")
    require_compatible_inputs(run)
    return run


def jobs_for(run, revision, *, include_summary=False):
    require_trusted_transform(run)
    try:
        jobs = json.loads(api(f"runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100"))["jobs"]
    except RuntimeError:
        latest = json.loads(api(f"runs/{run['id']}/jobs?filter=latest&per_page=100"))["jobs"]
        jobs = [j for j in latest if j["run_attempt"] == run["run_attempt"]]
    logs = []
    first_job = None
    for name in ("transform (0)", "transform (1)"):
        job, = [j for j in jobs if j["name"] == name and j["head_sha"] == run["head_sha"]]
        if name == 'transform (0)':
            first_job = int(job['id'])
        logs.append(api(f"jobs/{job['id']}/logs").decode("utf-8-sig"))
    import prepare_refresh_trial as refresh
    inputs = refresh.evidence(*logs)
    if inputs[1] != revision:
        raise ValueError("Stale robot state")
    if include_summary:
        census = refresh._one(logs[0], "scope", "coverage_census")
        census['verification_job'] = first_job
        first = {}
        for line in refresh._lines(logs[0]):
            if line.startswith('{"coverage_result":'):
                detail = json.loads(line)['coverage_result']
                key = detail['authority']
                if key in first:
                    raise ValueError('Ambiguous first edition route')
                first[key] = detail['delivery']
        if len(first) != census['gaps']:
            raise ValueError('Incomplete first edition routes')
        census['first_delivery'] = first
        return inputs, census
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



def successor_evidence(source, revision, selector):
    """Only accept a successful job on the same trusted code and frozen acquisition."""
    import prepare_refresh_trial as refresh
    workflow = 'reviewed-successors.yml'
    runs = json.loads(api(f'workflows/{workflow}/runs?branch=main&event=workflow_run'
                          '&status=completed&per_page=5'))['workflow_runs']
    for run in runs:
        if (run['head_sha'] != source['head_sha'] or run['head_branch'] != 'main'
                or run['head_repository']['full_name'] != os.environ['GITHUB_REPOSITORY']
                or run['path'] != '.github/workflows/'+workflow or run['event'] != 'workflow_run'
                or run['status'] != 'completed' or run['conclusion'] != 'success'):
            continue
        jobs = json.loads(api(f"runs/{run['id']}/jobs?filter=latest&per_page=100"))['jobs']
        job, = [j for j in jobs if j['name']=='successors' and j['conclusion']=='success'
                and j['head_sha']==run['head_sha'] and j['run_attempt']==run['run_attempt']]
        data = api(f"jobs/{job['id']}/logs").decode("utf-8-sig")
        result, = [json.loads(line) for line in refresh._lines(data)
                   if line.startswith('{') and '"scope": "reviewed_successors"' in line]
        if result['revision'] == revision and result['selector'] == selector:
            print("reviewed_successors_run",run["id"],"job",job["id"])
            return result
    raise ValueError('No matching protected preparation')


def prepare(root, revision, report=None):
    import prepare_refresh_trial as refresh
    run = select_transform()
    print("transform_run", run["id"], "attempt", run["run_attempt"], "head", run["head_sha"])
    inputs, summary = jobs_for(run, revision, include_summary=True)
    if report is not None:
        from edition_pipeline import review
        source = (f'https://github.com/{os.environ["GITHUB_REPOSITORY"]}/actions/runs/'
                  f'{int(run["id"])}/job/{summary["verification_job"]}')
        production, packets = review(report, inputs, summary, source)
        if any(item['action']=='review_physical_profile' for item in production['work']):
            from edition_pipeline import follow_measurement
            try:
                result = successor_evidence(run, revision, summary['selector'])
            except (ValueError, KeyError, TypeError, RuntimeError):
                print("successor_measurement_pending")
            else:
                follow_measurement(production['work'], result, summary, inputs, root)
                from collections import Counter
                production['actions'] = dict(Counter(item['action'] for item in production['work']))
        for item in production.pop("work"):
            print(json.dumps(dict(edition_route=item), sort_keys=True))
        print(json.dumps(dict(edition_pipeline=production), sort_keys=True))
        # Never export private drafts or source URLs. Pin the exact proposal
        # and re-create it only with the same trusted run, state and selector.
        packet_dir = root / 'bindings'
        packet_dir.mkdir()
        from edition_pipeline import write_review_packet
        for key in sorted(packets):
            write_review_packet(refresh.digest(packets[key]), key, packets, packet_dir / (key+'.json'))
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


def report_blocked(name, exc):
    # Guard messages are static strings; they never contain URLs, bytes or row data.
    print(name, "blocked", type(exc).__name__, exc)


def main():
    selector = json.loads(Path("data/publication/public_snapshot.json").read_bytes())
    revision = subprocess.check_output(["git", "rev-parse", "refs/remotes/origin/robot-state"], text=True).strip()
    print("robot_revision", revision, "selector", selector["release_tag"])
    failed = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        current = {}
        def published():
            # The durable cohort is readable even when the new sweep is pending.
            from edition_pipeline import load_cohorts, load_progress, progress
            print(json.dumps(dict(tracked_editions=progress(load_cohorts(),load_progress())),sort_keys=True))

        def coverage():
            report = json.loads(subprocess.check_output([sys.executable, "scripts/coverage_queue.py"],
                                                        stderr=subprocess.DEVNULL))
            assert report["robot_revision"] == revision
            current.update(report)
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

        for name, operation in (("tracked", published), ("coverage", coverage), ("reuse", reuse),
                                ("refresh", lambda: prepare(root, revision, current or None)), ("pages", live)):
            try:
                operation()
            except Exception as exc:
                failed.append(name)
                report_blocked(name, exc)
    print(json.dumps(dict(mode="review_only", blocked=failed, delivery_credit=None)))
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
