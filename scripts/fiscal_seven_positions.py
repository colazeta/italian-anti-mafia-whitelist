"""Reconcile five ruled pairs from #993 in memory. Emit only closed review states."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from typing import NamedTuple


CODE = "493953deba81b05bedb43168b60266f1772e3974"
STATE = "2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a"
REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
MARKER = "[seven-positions]"
CELL_MARKER = "[seven-cells]"
ROLES = ("listed", "applicant")
SAFE_ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
LIMITS = (2_000_000, 2_000_000)


class Pair(NamedTuple):
    observed: str
    inputs: str
    grids: str


# The first date is the observation day. The two hashes bind whole documents
# with landing and role, then the separate per-page and width census of #993.
PAIRS = {
    "messina": Pair("2026-12-18",
        "667ddc3278f4c576f5d2501f4ebe01ab4eb18a333a98b389ff808a6ebc73ac6d",
        "fbeb5972bf9f0d7161c6236296a16b0fdde30e48410c82001219f35fec10438b"),
    "foggia": Pair("2026-12-22",
        "444c41ebdd48063827d358ef96fe145df9c8958b0a5150cb23d7de2c7099b05d",
        "033637c9153c899da22b15227e61f80a32404fa9e0d9ba6be0dfa7ae44bf13b5"),
    "genova": Pair("2026-12-24",
        "15ce33362ee0dc374e7499a4a3e88d3fa1824ac04e2ea85e6f3fd311b3cfab64",
        "498b8e24173c554457a83c6ea8aee6b6e6d59bbf28fef2679fa2b35c728633bc"),
    "siracusa": Pair("2026-12-24",
        "8fbd7e105e5fbedb19a961cf5b30c02a203bbf239de5518a31a9e1a9ea0b7f7c",
        "8c58ca22bb319df715f97eb5da7355ee31afa725159ed6fd9066e70ddc300249"),
    "catanzaro": Pair("2026-12-28",
        "d39e49974900d0f70d34a4c1c11206cd4a0d445ecc290306be0d2fc1d107fffd",
        "461a9460cc526aa31195e1f5f1b7d6ee1cfdfcf2d5193293dc11ff3d76b4a13d"),
}


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _check(owner, meta):
    if (set(meta) != set(ROLES) or any(len(row) != 7 for row in meta.values())
            or digest(sorted([r, *row] for r, row in meta.items())) != PAIRS[owner].inputs):
        raise ValueError("Frozen cohort drift")


def _entries(owner, snapshot, previous, bindings):
    from white_list_archive.acquisition import archive_selection, rotating_coverage as rotation
    from white_list_archive.acquisition.capture_bindings import _official
    from white_list_archive.acquisition.population_scope import needs_review

    checked = snapshot["checked_at"]
    timestamp = rotation.transform._capture_timestamp_utc
    start = timestamp(checked)
    if (not start or start.date().isoformat() != "2026-12-28" or checked != snapshot["last_successful_check_at"]
            or snapshot["authority_key"] != owner or snapshot["population_mapping_reviewed"] is not True
            or snapshot["status"] != "changed" or snapshot["mode"] != "capture" or snapshot["errors"]
            or snapshot["pending_urls"] or snapshot["pending_queue"] or len(previous) != 2 or len(bindings) != 2):
        raise ValueError("Unverified check")
    entries, meta, identities = {}, {}, {}
    for role in ROLES:
        key = owner + ("-listed" if role == "listed" else "-applicants")
        src, = [s for s in previous if s["source_key"] == key]
        pin, = [b for b in bindings if b["source_key"] == key]
        url, page = pin["url"], pin["landing_url"]
        obs = snapshot["document_observations"][url]
        if (any(s["authority_key"] != owner or s["population_scope"] != role for s in (pin, src))
                or src["register_key"] != owner + "-ordinary" or src.get("resources")
                or src["sha256"] != pin["replaces_sha256"] or src["source_page_url"] != page
                or src["reference_date"] >= PAIRS[owner].observed
                or not (_official(url) and _official(page)) or url not in snapshot["discovered_documents"]
                or not {url, page} <= set(snapshot["captured_urls"])
                or obs["landing_page"] != page or obs["last_seen_at"] != checked):
            raise ValueError("Unbound successor")
        landing = rotation._entry(snapshot, page, "landing", start)
        discovery = rotation._entry(snapshot, url, "candidate", start)
        member = dict(resource_url=url, sha256=pin["sha256"], byte_size=pin["byte_size"], population_scope=role)
        series = archive_selection._indexed_capture(snapshot, key, member, PAIRS[owner].observed)
        if not landing or not discovery:
            raise ValueError("Missing discovery")
        seen = min(timestamp(h["captured_at"]) for h in snapshot["resources"][url]["capture_history"]
                   if h["source_key"] == owner + "-robot-discovery" and h["sha256"] == pin["sha256"]
                   and h["byte_size"] == pin["byte_size"] and h["http_status"] == 200 and h.get("capture_id"))
        if seen.date().isoformat() != PAIRS[owner].observed:
            raise ValueError("Observation drift")
        for item, kind in ((landing["state"], "text/html"), (discovery["state"], "application/pdf"),
                           (series, "application/pdf")):
            if (item["content_type"].split(";")[0] != kind or item["reference_date"] is not None
                    or not start <= timestamp(item["captured_at"]) <= start + rotation.BUDGET
                    or (kind == "application/pdf" and any(item[k] != pin[k] for k in ("byte_size", "sha256")))):
                raise ValueError("Receipt drift")
            identities[item["capture_id"]] = item["sha256"]
        first = landing["state"]
        meta[role] = [page, first["byte_size"], first["sha256"], src["resource_url"],
                      url, series["byte_size"], series["sha256"]]
        entries[role] = (landing, dict(url=url, state=series))
    _check(owner, meta)
    pages = len({v[0] for v in meta.values()})
    if (len(identities) != pages + 4 or len(set(identities.values())) != pages + 2
            or needs_review({role: v[-1] for role, v in meta.items()})):
        raise ValueError("Ambiguous roles")
    return meta, entries


def frozen_inputs():
    from review_quarantines_914 import read

    config = read(CODE, "data/publication/multi_prefecture_pilot.json")["sources"]
    bindings = read(CODE, "data/source_registry/reviewed_capture_bindings.json")["bindings"]
    state = read(STATE, "state.json")
    if type(state["schema_version"]) is not int or state["schema_version"] != 1:
        raise ValueError("Index drift")
    result = {}
    for owner in PAIRS:
        try:
            result[owner] = _entries(owner, state["robots"][owner],
                                     [s for s in config if s["authority_key"] == owner],
                                     [b for b in bindings if b["authority_key"] == owner])
        except (ValueError, KeyError, TypeError, AttributeError):
            continue  # Both roles visibly unverified, independently of other pairs.
    return result


def _read(store, entry):
    from white_list_archive.acquisition.auto_transform import _verified_capture

    manifest, receipt, raw = _verified_capture(store, entry)
    item = entry["state"]
    if (manifest["resolved_url"] != entry["url"] or manifest["resource_url"] != entry["url"]
            or any(manifest[k] != item[k] for k in ("source_key", "captured_at", "reference_date", "http_status",
                                                    "capture_id", "content_type", "byte_size", "sha256"))
            or any(receipt[k] != item[k] for k in ("source_key", "capture_id", "sha256", "byte_size"))
            or len(raw) != item["byte_size"] or sha256(raw).hexdigest() != item["sha256"]):
        raise ValueError("Receipt readback")
    return raw


_STATES = {
    "title": {"matching", "conflict", "absent"},
    "header": {"checked", "review", "multiple", "header_name", "header_office", "header_identifier",
               "header_secondary", "header_activity", "header_status", "header_application",
               "header_listing", "header_expiry"},
    "edition": {"review", "observation_only", "margin_not_reconfirmed", "different_day", "label_and_margin", "margin", "label"},
    "partition": {"unread", "partial", "balanced"},
    "application_column": {"checked", "inside", "review", "side_bands", "side_readers", "side_calendar", "side_title"},
    "multiplicity": {"review", "distinct", "sector_repetitions"},
}
_STATES.update({k: {"checked", "review"} for k in (
    "anchor", "cells", "identity", "identifiers", "formal", "dates", "activities", "literal_status")})


def _validate(owner, result):
    if (owner not in PAIRS or not isinstance(result, dict) or set(result) != {*ROLES, "role_separation"}
            or result["role_separation"] not in {"review", "disjoint", "overlap"}):
        raise ValueError("Invalid pair report")
    for role in ROLES:
        row = result[role]
        if (not isinstance(row, dict) or row.keys() != _STATES.keys()
                or any(not isinstance(row[k], str) or row[k] not in choices for k, choices in _STATES.items())
                or (row["application_column"] != "inside") != (owner == "messina" and role == "applicant")):
            raise ValueError("Invalid role report")
    return result


def _check_data(meta, chunks):
    if (set(chunks) != set(ROLES) or any(len(pair) != 2 for pair in chunks.values())
            or any(not pair[1].startswith(b"%PDF-") for pair in chunks.values())):
        raise ValueError("Invalid input type")
    for role, pair in chunks.items():
        for data, index, cap in zip(pair, (1, 5), LIMITS, strict=True):
            if (not 0 < len(data) <= cap or len(data) != meta[role][index]
                    or sha256(data).hexdigest() != meta[role][index+1]):
                raise ValueError("Invalid original")


def _measure(owner, meta, chunks, *, cells=False):
    from fiscal_seven_rows import compare

    _check(owner, meta)
    _check_data(meta, chunks)
    if cells:
        from fiscal_seven_cells import Observer

        with Observer(owner, chunks) as monitor:
            layouts, result = compare(owner, PAIRS[owner].observed, meta, chunks, observer=monitor)
    else:
        layouts, result = compare(owner, PAIRS[owner].observed, meta, chunks)
    if digest(layouts) != PAIRS[owner].grids:
        return "grid_drift"
    result = _validate(owner, result)
    return [result, monitor.report(layouts, result)] if cells else result


def _child(owner, *, cells=False):
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (180, 180))
    resource.setrlimit(resource.RLIMIT_FSIZE, (50_000_000, 50_000_000))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    scripts = Path(__file__).resolve().parent
    sys.path[:0] = [str(scripts.parent / "src"), str(scripts)]
    header = sys.stdin.buffer.readline(8193)
    if len(header) > 8192 or not header.endswith(b"\n"):
        raise ValueError("Header length")
    meta = json.loads(header)
    _check(owner, meta)
    chunks = {}
    for role in ROLES:
        sizes = meta[role][1], meta[role][5]
        if any(type(n) is not int or not 0 < n <= cap for n, cap in zip(sizes, LIMITS, strict=True)):
            raise ValueError("Document length")
        chunks[role] = tuple(sys.stdin.buffer.read(n) for n in sizes)
    if sys.stdin.buffer.read(1):
        raise ValueError("Trailing input")
    logging.disable(logging.CRITICAL)
    with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
        result = _measure(owner, meta, chunks, cells=cells)
    print(json.dumps(result, sort_keys=True))


def _compare(owner, meta, chunks, *, cells=False):
    _check(owner, meta)
    _check_data(meta, chunks)
    data = json.dumps(meta).encode() + b"\n"
    if len(data) > 8192:
        raise ValueError("Oversize envelope")
    mode = "--read-cells" if cells else "--read"
    done = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), mode, owner],
                          input=data + b"".join(v for role in ROLES for v in chunks[role]),
                          env=SAFE_ENV, timeout=215, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if len(done.stdout) > 4096:
        raise ValueError("Reader output limit")
    result = json.loads(done.stdout)
    if cells and result != "grid_drift":
        from fiscal_seven_cells import checked_pair

        if type(result) is not list or len(result) != 2:
            raise ValueError("Invalid pair envelope")
        prior = _validate(owner, result[0])
        return prior, checked_pair(owner, result[1], prior)
    return result if result == "grid_drift" else _validate(owner, result)


def run(store, *, cells=False):
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    results = dict.fromkeys(PAIRS, "index_hold")
    extra = {}
    if cells:
        from fiscal_seven_cells import TARGETS, supplement
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            try:
                inputs = frozen_inputs()
            except (Exception, SystemExit):
                inputs = {}
            for owner in PAIRS:
                try:
                    if owner not in inputs:
                        continue
                    meta, entries = inputs[owner]
                    _check(owner, meta)
                    results[owner] = "receipt_hold"
                    pages, chunks = {}, {}
                    for role in ROLES:
                        landing, pdf = entries[role]
                        if landing["url"] not in pages:
                            pages[landing["url"]] = _read(store, landing)
                        chunks[role] = (pages[landing["url"]], _read(store, pdf))
                    _check_data(meta, chunks)
                    results[owner] = "reader_hold"
                    if cells and owner in TARGETS:
                        data = _compare(owner, meta, chunks, cells=True)
                        if data != "grid_drift":
                            data, extra[owner] = data
                    else:
                        data = _compare(owner, meta, chunks)
                    results[owner] = data if data == "grid_drift" else _validate(owner, data)
                except (Exception, SystemExit):
                    continue
    finally:
        logging.disable(previous)
    report = dict(scope="ruled_pairs_162065571803", state_revision=STATE, results=results, dates_assigned=0,
                  approvals=0, publications=0, archive_writes=0, quarantine_changes=0)
    if cells:
        return report, supplement(report, extra) if _complete(report) else None
    return report


def _complete(result):
    closed = {"dates_assigned", "approvals", "publications", "archive_writes", "quarantine_changes"}
    if (set(result) != closed | {"scope", "state_revision", "results"}
            or result["scope"] != "ruled_pairs_162065571803" or result["state_revision"] != STATE
            or any(type(result[k]) is not int or result[k] != 0 for k in closed)
            or result["results"].keys() != PAIRS.keys()):
        raise ValueError("Invalid review envelope")
    complete = True
    for owner, value in result["results"].items():
        if isinstance(value, str) and value in {"index_hold", "receipt_hold", "grid_drift", "reader_hold"}:
            complete = False
        else:
            _validate(owner, value)
    return complete


def main(*, cells=False):
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    from review_current_holds import _trusted

    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        marker = CELL_MARKER if cells else MARKER
        if os.getenv("GITHUB_REPOSITORY") != REPOSITORY or not _trusted(marker):
            return 1
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        if (event["repository"]["full_name"] != REPOSITORY or event["ref"] != "refs/heads/main"
                or event["after"] != os.environ["GITHUB_SHA"]
                or event["head_commit"]["message"].split().count(marker) != 1
                or (cells and MARKER in event["head_commit"]["message"])
                or subprocess.check_output(["git", "rev-parse", "HEAD"], timeout=10).decode().strip() != event["after"]):
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            cfg = StoreConfig.from_env()
            store = EvidenceStore(client_for(cfg), cfg)
            if cells:
                from fiscal_seven_cells import encode

                result, extra = run(store, cells=True)
                detail = encode(result, extra)
            else:
                result = run(store)
            complete = _complete(result)
            message = json.dumps(result, sort_keys=True, separators=(",", ":"))
            if len(message) > 12000:
                raise ValueError("Report bound")
        print("seven_positions_review", message)
        if cells:
            print("seven_cells_review", detail or "unavailable")
            complete = complete and bool(detail)
        return int(not complete)
    except (Exception, SystemExit):
        print("seven_positions_review unavailable")
        return 1
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] in {"--read", "--read-cells"}:
        try:
            _child(sys.argv[2], cells=sys.argv[1] == "--read-cells")
        except (Exception, SystemExit):
            raise SystemExit(1) from None
    elif sys.argv[1:] in ([], ["--cells"]):
        raise SystemExit(main(cells=len(sys.argv) == 2))
    else:
        raise SystemExit(1)
