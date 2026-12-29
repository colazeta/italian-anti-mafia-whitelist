"""Read-only, aggregate position review inside the existing protected job."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from white_list_archive.publishing import public_contract, public_snapshot
from white_list_archive.semantic.archived_positions import EDITIONS, check_selection, positions
from white_list_archive.semantic.field_repair import review
from white_list_archive.semantic.locator_replay import replay_module


def _selection(path):
    base = Path("data/publication")
    manifest = json.loads((base / "public_snapshot.json").read_bytes())
    public_snapshot.validate_manifest(manifest)
    raw = Path(path).read_bytes()
    public_snapshot.verify(raw, manifest["files"]["registry.json"], "registry.json")
    data = json.loads(raw)
    public_contract.validate_registry(data)
    configs = json.loads((base / "multi_prefecture_pilot.json").read_bytes())["sources"]
    groups = defaultdict(list)
    for row in data["records"]:
        if row["source_key"] in EDITIONS:
            groups[row["source_key"]].append(row)
    return configs, data["meta"]["sources"], groups


def _body(store, cache, digest):
    if digest not in cache:
        cache[digest] = None  # Do not retry a refused or corrupt shared document.
        body = store.read_digest_verified(digest)
        if type(body) is not bytes or not 0 < len(body) <= 8_000_000 or sha256(body).hexdigest() != digest:
            raise ValueError("Unverified original")
        cache[digest] = body
    if cache[digest] is None:
        raise ValueError("Unavailable original")
    return cache[digest]


def _audit(store, configs, metadata, groups):
    cache = {}
    totals = Counter()
    series = {}
    failed = []
    for key, pin in EDITIONS.items():
        counts = dict(records=pin.count, already_covered=0, delegated=0, held=0,
                      replayed_row=0, replayed_page=0, source_rows=0, pdf_rows=0,
                      name_cells=0, identifier_cells=0)
        stage = "selection"
        try:
            cfg, = [c for c in configs if c["source_key"] == key]
            meta, = [m for m in metadata if m["source_key"] == key]
            selected = groups[key]
            check_selection(cfg, selected)
            if any(meta[k] != cfg[k] for k in ("source_key", "authority_key", "population_scope",
                    "register_key", "parser", "sha256", "reference_date")):
                raise ValueError("Unverified source report")
            pending = {r["record_locator"] for r in selected if review(r)["locator"]["state"] == "unavailable"}
            counts["already_covered"] = pin.count - len(pending)
            if replay_module(cfg) is not None:
                # The ordinary census owns its replay cohort, even if a run is incomplete.
                counts["delegated"] = len(pending)
                stage = "ordinary_replay"
            elif not pending:
                stage = "already_covered"
            else:
                stage = "original"
                body = _body(store, cache, pin.sha)
                stage = "positions"
                with TemporaryDirectory() as folder:
                    suffix = {"aosta": ".pdf", "lodi": ".csv"}.get(pin.authority, ".html")
                    path = Path(folder) / ("original" + suffix)
                    path.write_bytes(body)
                    bound = positions(path, cfg, selected)
                fresh = [bound[k] for k in pending]
                counts.update(replayed_row=len(fresh),
                              source_rows=sum(len(item["positions"]) for item in fresh),
                              pdf_rows=sum(item["positions"][0].startswith("p") for item in fresh),
                              name_cells=sum("name" in item["cells"] for item in fresh),
                              identifier_cells=sum("identifier_field_raw" in item["cells"] for item in fresh))
                stage = "verified"
        except Exception:
            # One missing object or a parser refusal must not erase the other
            # outcomes. No exception, source value or physical address is public.
            counts["held"] = pin.count - counts["already_covered"]
            failed.append(key)
        if sum(counts[k] for k in ("already_covered", "delegated", "held", "replayed_row",
                                    "replayed_page")) != pin.count:
            raise ValueError("Position balance mismatch")
        totals.update(counts)
        series[key] = dict(authority=pin.authority, role=pin.role, stage=stage, **counts)
    return dict(series=series, totals=dict(totals), failed=failed,
                objects_requested=len(cache), objects_verified=sum(v is not None for v in cache.values()),
                approvals=0, publications=0)


def run(store, path):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return _audit(store, *_selection(path))


# Immutable public size index. Only configs and the verified registry can
# authorise a read. No URL from the index is fetched or passed to a reader.
INDEX_SHA = "5c624fdb96f811e5b7fd040bca948367d99b54069cea0dbc1f38a22256b66d43"


def _originals(configs, metadata, index):
    if sha256(index).hexdigest() != INDEX_SHA:
        raise ValueError("Unexpected acquisition index")
    robots = json.loads(index)["robots"]
    sources = {c["source_key"]: c for c in metadata}
    if (len(sources) != len(metadata) or len(sources) != len(configs)
            or set(sources) != {c["source_key"] for c in configs}):
        raise ValueError("Selection not exhaustive")
    sizes = {}
    for cfg in configs:
        if replay_module(cfg) is None:
            continue
        meta = sources[cfg["source_key"]]
        digest = cfg["sha256"]
        if (len(digest) != 64 or set(digest) - set("0123456789abcdef")
                or any(meta[k] != cfg[k] for k in ("authority_key", "population_scope",
                           "register_key", "parser", "sha256", "reference_date"))):
            raise ValueError("Different historical selection")
        robot = robots[cfg["authority_key"]]
        entry = robot["resources"][cfg["resource_url"]]
        n = entry["byte_size"]
        if (robot["authority_key"] != cfg["authority_key"]
                or entry["archived_sha256"] != digest or entry["sha256"] != digest
                or entry["resolved_url"] != cfg["resource_url"]
                or type(n) is not int or not 1 <= n <= 8_000_000 or sizes.setdefault(digest, n) != n):
            raise ValueError("Incomplete or ambiguous archive reference")
    if not sizes or len(sizes) > 90 or sum(sizes.values()) > 80_000_000:
        raise ValueError("Archive replay exceeds reviewed scope")
    return sizes


def _stage(store, sizes, directory):
    successful = 0
    total = 0
    for digest, n in sizes.items():
        try:
            body = store.read_verified(dict(sha256=digest, byte_size=n))
            if type(body) is not bytes or len(body) != n or sha256(body).hexdigest() != digest:
                continue
        except Exception:
            # The ordinary ledger will identify affected series as missing.
            continue
        with (directory / digest).open("xb") as out:
            out.write(body)
        successful += 1
        total += n
    return dict(objects_requested=len(sizes), objects_verified=successful, bytes_verified=total)


def _offline_report(path, folder):
    """Call the ordinary CLI with local inputs. Do not pass storage credentials to it."""
    import os
    import subprocess
    import sys

    child = subprocess.run(
        [sys.executable, "scripts/replay_field_evidence.py", str(path), "--originals", str(folder)],
        env={"PATH": os.environ["PATH"], "PYTHONPATH": "src", "HOME": str(folder),
             "TMPDIR": str(folder), "LANG": "C.UTF-8"},
        capture_output=True, timeout=540,
    )
    if child.returncode:
        raise ValueError("Offline census failed")
    lines = child.stdout.decode("utf-8").splitlines()

    def aggregate(label):
        value, = [line.removeprefix(label) for line in lines if line.startswith(label)]
        return json.loads(value)

    return (aggregate("Combined position coverage "), aggregate("Position backlog by scope "))


def offline(store, path, index):
    # Both processes validate the same pinned registry. Stage only configured
    # historical originals. A missing input never triggers online fallback.
    from research.national_evidence import positions

    configs, metadata, _ = _selection(path)
    sizes = _originals(configs, metadata, index)
    with TemporaryDirectory() as folder:
        profile = _stage(store, sizes, Path(folder))
        combined, scopes = _offline_report(path, Path(folder))
    positions(configs, dict(combined=combined, scopes=scopes))
    allowed = {"authority_key", "register_key", "population_scope", "series",
               "denominator", "unavailable_by_reason", *combined}
    for scope in scopes:
        if set(scope) != allowed or set(scope["unavailable_by_reason"]) - {"not_routed", "missing_original"}:
            raise ValueError("Unexpected residual on local originals")
    return profile, combined, scopes
