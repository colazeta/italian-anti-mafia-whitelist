"""Replay selected PDFs and pinned workbooks without a database or public row export."""

import argparse
import json
import os
import tempfile
import urllib.error
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from white_list_archive.publishing import public_contract, public_snapshot
from white_list_archive.semantic import edition_positions
from white_list_archive.semantic.field_repair import review
from white_list_archive.semantic.locator_replay import (
    replay_module,
    ReplayMismatch,
    combined_coverage,
    coverage,
    replay,
    series_coverage,
    scope_position_coverage,
)


def download_hold_reason(error):
    """Classify retrieval failures without logging URLs, messages or bodies."""
    if isinstance(error, urllib.error.HTTPError):
        if error.code in (401, 403, 407, 451):
            return "unavailable_access_denied"
        if error.code in (404, 410):
            return "unavailable_http_missing"
        if error.code == 429:
            return "unavailable_rate_limited"
        if error.code in (408, 504):
            return "unavailable_timeout"
        if 500 <= error.code < 600:
            return "unavailable_service_error"
        return "unavailable_other_http"
    if isinstance(error, TimeoutError) or (
        isinstance(error, urllib.error.URLError)
        and isinstance(error.reason, TimeoutError)
    ):
        return "unavailable_timeout"
    return "unavailable_transport"


def access_holds(configs, snapshot):
    """Consult only the public robot index. Never use it to supply a URL or digest."""
    robots = snapshot.get("robots")
    if (type(snapshot.get("schema_version")) is not int or snapshot["schema_version"] != 1
            or not isinstance(robots, dict) or not robots):
        raise ValueError("Invalid acquisition snapshot")
    refused = set()
    denied = set()
    incomplete = set()
    limited = False
    for authority, status in robots.items():
        if status["authority_key"] != authority or not isinstance(status["errors"], list):
            raise ValueError("Invalid acquisition status")
        for error in status["errors"]:
            code = error.get("http_status")
            if code is not None and type(code) is not int:
                raise ValueError("Invalid acquisition outcome")
            if code == 429:
                limited = True
            if code in (401, 403, 407, 451):
                refused.add(error["url"])
                denied.add(authority)
        if (status["errors"] or status["status"] not in ("changed", "unchanged")
                or not status.get("checked_at")
                or status.get("last_successful_check_at") != status["checked_at"]):
            incomplete.add(authority)
    holds = {}
    for cfg in configs:
        authority, url = cfg["authority_key"], cfg["resource_url"]
        report = robots[authority]
        resource = report["resources"].get(url)
        if authority in denied or url in refused:
            reason = "unavailable_access_denied"
        elif limited:
            reason = "unavailable_rate_limited"
        elif (authority in incomplete or not resource
              or resource.get("last_checked_at") != report["checked_at"]
              or resource.get("resolved_url") != url or resource.get("sha256") != cfg["sha256"]):
            reason = "changed_or_unverified"
        else:
            continue
        holds[cfg["source_key"]] = reason
    return holds


def run(cfg, rows, directory, hold=None):
    key = cfg["source_key"]
    pending = {
        r["record_locator"]
        for r in rows
        if review(r)["locator"]["state"] == "unavailable"
    }
    if not pending:
        return key, {"already_covered": len(rows)}
    url = cfg["resource_url"]
    target = urlparse(url)
    suffix = ".xlsx" if cfg["authority_key"] == "brescia" else edition_positions.suffix(key)
    if (
        target.scheme != "https"
        or target.netloc != "prefettura.interno.gov.it"
        or not target.path.lower().endswith(suffix)
        or target.query
        or target.fragment
    ):
        return key, {"unsupported_resource": len(pending)}
    if len(rows) != cfg["expected_source_rows"] or any(
        r["capture_sha256"] != cfg["sha256"] for r in rows
    ):
        raise ValueError("Selected edition mismatch")
    if hold and directory is None:
        return key, {hold: len(pending)}
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / ("source" + suffix)
        if directory is not None:
            original = directory / cfg["sha256"]
            if not original.is_file():
                return key, {"missing_original": len(pending)}
            if suffix in {".xlsx", ".docx", ".doc"}:
                # Content-addressed names have no extension. The Office reader
                # requires a typed path; copy in the private temporary directory.
                path.write_bytes(original.read_bytes())
            else:
                path = original
        else:
            try:
                path.write_bytes(public_snapshot.download(url, 32 * 1024 * 1024))
            except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
                return key, {download_hold_reason(error): len(pending)}
        import hashlib

        if hashlib.sha256(path.read_bytes()).hexdigest() != cfg["sha256"]:
            return key, {"changed_or_unverified": len(pending)}
        try:
            bound = replay(path, cfg, rows)
        except ReplayMismatch as exc:
            return key, {"failure": str(exc)}
        except Exception as exc:  # noqa: BLE001 - prevent individual source text in parser exceptions
            return key, {"failure": type(exc).__name__}
        return key, coverage({k: bound[k] for k in pending})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry", type=Path)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument(
        "--originals", type=Path, help="Local directory of originals named by SHA-256"
    )
    inputs.add_argument("--robot-state", type=Path, help="Current public robot-state/state.json")
    args = parser.parse_args()
    base = Path("data/publication")
    manifest = json.loads((base / "public_snapshot.json").read_bytes())
    public_snapshot.validate_manifest(manifest)
    raw = args.registry.read_bytes()
    public_snapshot.verify(raw, manifest["files"]["registry.json"], "registry.json")
    registry = json.loads(raw)
    public_contract.validate_registry(registry)
    groups = defaultdict(list)
    for row in registry["records"]:
        groups[row["source_key"]].append(row)
    # Report every selected edition, including those outside the replay module set.
    sources = {s["source_key"]: s for s in registry["meta"]["sources"]}
    if len(sources) != len(registry["meta"]["sources"]) or set(sources) != set(groups):
        raise ValueError("Selected series denominator mismatch")
    series_baselines = {
        key: Counter(review(r)["locator"]["state"] for r in rows)
        for key, rows in groups.items()
    }
    configs = [
        cfg
        for cfg in json.loads((base / "multi_prefecture_pilot.json").read_bytes())[
            "sources"
        ]
        if replay_module(cfg) is not None
    ]
    if len({c["source_key"] for c in configs}) != len(configs):
        raise ValueError("Duplicate replay configuration")
    holds = {}
    if args.robot_state is not None:
        holds = access_holds(configs, json.loads(args.robot_state.read_bytes()))
        print("Acquisition holds before replay", json.dumps(Counter(holds.values()), sort_keys=True))
    baseline = sum(series_baselines.values(), Counter())
    # Two independent series at a time. Never log individual source coordinates.
    with ProcessPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(run, c, groups[c["source_key"]], args.originals, holds.get(c["source_key"]))
            for c in configs
        ]
        totals = Counter()
        failed = []
        outcomes = {}
        for f in futures:
            key, result = f.result()
            if key not in sources or key in outcomes:
                raise ValueError("Unexpected replay series")
            outcomes[key] = result
            if "failure" in result:
                failed.append(key)
            else:
                totals.update(result)
            print("Source replay", key, json.dumps(result, sort_keys=True), flush=True)
    ledger = {key: series_coverage(before, outcomes.get(key))
              for key, before in series_baselines.items()}
    residual = Counter()
    for result in ledger.values():
        if result["unavailable"]:
            residual[result["reason"]] += result["unavailable"]
    print("Residual positions by verification path", json.dumps(residual, sort_keys=True))
    print("New source pointers and holds", json.dumps(totals, sort_keys=True))
    combined = combined_coverage(baseline, totals)
    if (sum(combined.values()) != len(registry["records"])
            or sum(v["denominator"] for v in ledger.values()) != len(registry["records"])
            or any(sum(v[k] for v in ledger.values()) != n for k, n in combined.items())
            or sum(residual.values()) != combined["unavailable"]):
        raise ValueError("Combined coverage denominator mismatch")
    scopes = scope_position_coverage(sources, ledger)
    if (sum(g["denominator"] for g in scopes) != len(registry["records"])
            or any(sum(g[k] for g in scopes) != n for k, n in combined.items())):
        raise ValueError("Scope coverage denominator mismatch")
    print("Combined position coverage", json.dumps(combined, sort_keys=True))
    print("Position backlog by scope", json.dumps(scopes, sort_keys=True))
    download_held = sum(
        count for reason, count in residual.items()
        if reason == "unavailable" or reason.startswith("unavailable_")
    )
    if download_held:
        print(
            f"::warning::Original download unavailable for {download_held} observations; "
            "no source absence or position recovery inferred."
        )
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            print("### Combined position coverage\n\n```json", file=out)
            print(json.dumps(combined, indent=2, sort_keys=True), file=out)
            print(
                "```\nEach observation counts once. Page evidence alone does not identify a row.",
                file=out,
            )
            if download_held:
                print(
                    f"\n**Download holds: {download_held} observations.** "
                    "A completed census does not verify their physical positions.",
                    file=out,
                )
            print("\n### Position coverage by authority, register and population\n", file=out)
            print("Authority | Register | Population | Series | Rows | Observed | Derived | Replayed row | Replayed page | Unlocated | Holds", file=out)
            print(" | ".join(["---"] * 11), file=out)
            for group in scopes:
                print(" | ".join(map(str, (group["authority_key"], group["register_key"],
                    group["population_scope"], group["series"], group["denominator"],
                    group["observed"], group["derived"], group["replayed_row"],
                    group["replayed_page"], group["unavailable"],
                    json.dumps(group["unavailable_by_reason"], sort_keys=True)))), file=out)
            print("\n### Position coverage by selected edition\n", file=out)
            print("Series | Reference date | Rows | Observed | Derived | Replayed row | Replayed page | Unlocated | Verification path", file=out)
            print(" | ".join(["---"] * 9), file=out)
            for key, result in sorted(ledger.items(), key=lambda item: (-item[1]["unavailable"], item[0])):
                # The series key and date belong to the verified public source metadata.
                print(" | ".join(map(str, (key, sources[key]["reference_date"], result["denominator"],
                    result["observed"], result["derived"], result["replayed_row"], result["replayed_page"],
                    result["unavailable"], result["reason"]))), file=out)
    if failed:
        raise ValueError("Source replay failed for " + ", ".join(sorted(failed)))


if __name__ == "__main__":
    main()
