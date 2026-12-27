"""Reconcile the selected national roster against a frozen capture index. No approval or live credit."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import io
import json
from pathlib import Path
import subprocess

from white_list_archive.acquisition import capture_bindings, intake_evidence, rotating_coverage
from white_list_archive.acquisition.archive_delivery import frozen_state
from white_list_archive.acquisition.published_monitoring import synchronise
from white_list_archive.publishing import public_snapshot

ACTIONS = ("verify_receipts_and_edition", "review_changed_or_missing_pin",
           "qualify_mapped_sources", "resolve_population_roles", "recover_incomplete_check")


def list_exceptions(rows):
    """Count only declared scope, separately for each register in an authority."""
    exceptions = []
    for row in rows:
        registers = defaultdict(set)
        for source in row["selected_public_sources"]:
            registers[source["register_key"]].add(source["population_scope"])
        for register, roles in registers.items():
            if "listed_and_applicant" in roles or {"listed", "applicant"} <= roles:
                continue
            exceptions.append(dict(authority=row["authority_key"], register=register,
                                   declared_scopes=sorted(roles)))
    return exceptions


def reconcile(ledger, selector, catalog, state, registry, directory, root=Path(".")):
    public_snapshot.validate_manifest(selector)
    public_snapshot.verify(directory, selector["files"]["prefectures.csv"], "prefectures.csv")
    if synchronise(ledger, selector, registry) != ledger:
        raise ValueError("Monitor differs from selected observations")
    gaps = rotating_coverage._scope(ledger, selector, catalog)
    enrolled = capture_bindings.enrol(catalog, root)
    robots = {r["authority_key"]: r for r in enrolled["robots"]}
    if state.get("schema_version") != 1 or set(state["robots"]) != set(robots):
        raise ValueError("Missing or unexpected robot")
    with (root/"data/source_registry/national_index_authority_aliases.csv").open(encoding="utf-8") as f:
        aliases = {r["national_index_key"]: r["catalog_authority_key"] for r in csv.DictReader(f)}
    statuses = {}
    for row in csv.DictReader(io.StringIO(directory.decode("utf-8-sig"))):
        key = aliases.get(row["authority_key"], row["authority_key"])
        status = row["mapping_status"]
        if (key in statuses or status not in {"discovered", "source_mapped", "published"}
                or (status == "published") != (key not in gaps)):
            raise ValueError("Directory and selected publication disagree")
        statuses[key] = status
    if set(statuses) != set(robots):
        raise ValueError("Incomplete directory")

    queue = []
    for key in gaps:
        robot, report = robots[key], state["robots"][key]
        mapped = statuses[key] == "source_mapped"
        at = report.get("checked_at")
        if (report.get("authority_key") != key or not rotating_coverage.transform._capture_timestamp_utc(at)
                or report.get("last_successful_check_at") != at
                or report.get("status") not in {"baseline", "changed", "unchanged"}):
            action = ACTIONS[4]
        elif not mapped:
            action = ACTIONS[3]
        elif not robot.get("capture_bindings"):
            action = ACTIONS[2]
        else:
            try:
                intake_evidence.indexed_pair(robot, report)
                action = ACTIONS[0]
            except (TypeError, KeyError, ValueError, AttributeError):
                action = ACTIONS[1]
        queue.append(dict(authority=key, mapped=mapped, action=action))
    queue.sort(key=lambda i: (ACTIONS.index(i["action"]), i["authority"]))
    publication = ledger["selected_publication"]
    return dict(selector=selector["release_tag"], authorities=len(robots),
                selected=publication["authority_count"], mapped=len(robots)-sum(not i["mapped"] for i in queue),
                missing=len(queue), registers=publication["register_count"],
                scope_exceptions=list_exceptions(ledger["prefectures"]), queue=queue,
                online_verification=False, approvals=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, help="Local copies of the selected registry.json and prefectures.csv")
    args = parser.parse_args()
    revision = subprocess.check_output(["git", "rev-parse", "refs/remotes/origin/robot-state"], text=True).strip()
    selector = json.loads(Path("data/publication/public_snapshot.json").read_bytes())
    public_snapshot.validate_manifest(selector)

    def body(name):
        if args.data:
            return (args.data / name).read_bytes()
        url = f"{public_snapshot.PAGES_URL}data/{name}?snapshot={selector['release_tag']}"
        return public_snapshot.download(url, selector["files"][name]["bytes"])

    from refresh_queue import current
    from white_list_archive.acquisition.source_review_alerts import source_review_alerts
    ledger = json.loads(Path("data/monitoring/national_coverage.json").read_bytes())
    state = frozen_state(revision)
    result = reconcile(ledger, selector, json.loads(Path("data/source_registry/prefecture_robots.json").read_bytes()),
                       state, body("registry.json"), body("prefectures.csv"))
    result["selected_url_checks"] = current(ledger,state)
    with Path("data/source_registry/pending_source_reviews.csv").open(encoding="utf-8") as reviews:
        result["source_review_alerts"] = source_review_alerts(csv.DictReader(reviews), state)
    print(json.dumps(dict(result, robot_revision=revision), indent=2))
