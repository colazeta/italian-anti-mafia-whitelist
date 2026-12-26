"""Replay selected PDFs without a production database or a public row export."""

import argparse
import json
import tempfile
import urllib.error
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from white_list_archive.publishing import public_contract, public_snapshot
from white_list_archive.semantic.field_repair import review
from white_list_archive.semantic.locator_replay import MODULES, coverage, replay


def run(cfg, rows, directory):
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
    if (
        target.scheme != "https"
        or target.netloc != "prefettura.interno.gov.it"
        or not target.path.lower().endswith(".pdf")
        or target.query
        or target.fragment
    ):
        return key, {"unsupported_resource": len(pending)}
    if len(rows) != cfg["expected_source_rows"] or any(
        r["capture_sha256"] != cfg["sha256"] for r in rows
    ):
        raise ValueError("Selected edition mismatch")
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "source.pdf"
        if directory is not None:
            path = directory / cfg["sha256"]
            if not path.is_file():
                return key, {"missing_original": len(pending)}
        else:
            try:
                path.write_bytes(public_snapshot.download(url, 32 * 1024 * 1024))
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                return key, {"unavailable": len(pending)}
        import hashlib

        if hashlib.sha256(path.read_bytes()).hexdigest() != cfg["sha256"]:
            return key, {"changed_or_unverified": len(pending)}
        try:
            bound = replay(path, cfg, rows)
        except Exception as exc:  # noqa: BLE001 - prevent individual source text in parser exceptions
            raise ValueError(f"{key} replay failed ({type(exc).__name__})") from None
        return key, coverage({k: bound[k] for k in pending})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry", type=Path)
    parser.add_argument(
        "--originals", type=Path, help="Local directory of originals named by SHA-256"
    )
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
    configs = [
        cfg
        for cfg in json.loads((base / "multi_prefecture_pilot.json").read_bytes())[
            "sources"
        ]
        if cfg["authority_key"] in MODULES
    ]
    # Two independent authorities at a time. Never log individual source coordinates.
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(run, c, groups[c["source_key"]], args.originals)
            for c in configs
        ]
        totals = Counter()
        for f in futures:
            key, result = f.result()
            totals.update(result)
            print("Source replay", key, json.dumps(result, sort_keys=True), flush=True)
    print("New source pointers and holds", json.dumps(totals, sort_keys=True))


if __name__ == "__main__":
    main()
