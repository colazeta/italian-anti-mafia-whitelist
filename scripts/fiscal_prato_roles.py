"""One private read of each Prato landing and Office original from #993."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess
import sys

CODE = "493953deba81b05bedb43168b60266f1772e3974"
STATE = "2c4fe9b0f3f92e2a49f594d33f7b9dbbf066bd7a"
OBSERVED = "2026-12-22"
INPUTS = "eabb779501e5de1cd261bc84c92d2ff2a1ea2abf666492bb8b1b32c717bf038f"
MARKER = "[prato-roles]"
RECONCILIATION = "[prato-reconciliation]"
REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
ROLES = ("listed", "applicant")
MIME = {"listed": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "applicant": "application/msword"}
MAGIC = {"listed": b"PK\x03\x04", "applicant": bytes.fromhex("d0cf11e0a1b11ae1")}
CLOSED = dict(scope="prato_162065571803", state_revision=STATE, dates_assigned=0, approvals=0,
              archive_writes=0, publications=0, quarantine_changes=0)


def _check(meta, chunks=None):
    rows = sorted([k, *v] for k, v in meta.items())
    if (set(meta) != set(ROLES) or any(len(row) != 8 for row in rows)
            or sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest() != INPUTS):
        raise ValueError("Frozen population drift")
    if chunks is None:
        return
    if set(chunks) != set(ROLES):
        raise ValueError("Incomplete pair")
    for role, pair in chunks.items():
        for blob, i in zip(pair, (1, 5), strict=True):
            if (not 0 < len(blob) == meta[role][i] <= 250_000
                    or sha256(blob).hexdigest() != meta[role][i+1]):
                raise ValueError("Different receipt")
        if not pair[1].startswith(MAGIC[role]):
            raise ValueError("Different format")


def _entries(snapshot, sources, bindings):
    from white_list_archive.acquisition import archive_selection, rotating_coverage as rotation
    from white_list_archive.acquisition.capture_bindings import _official
    from white_list_archive.acquisition.population_scope import needs_review

    checked = snapshot["checked_at"]
    timestamp = rotation.transform._capture_timestamp_utc
    start = timestamp(checked)
    if (not start or start.date().isoformat() != "2026-12-28" or checked != snapshot["last_successful_check_at"]
            or snapshot["authority_key"] != "prato" or snapshot["population_mapping_reviewed"] is not True
            or snapshot["status"] != "changed" or snapshot["mode"] != "capture" or snapshot["errors"]
            or snapshot["pending_urls"] or snapshot["pending_queue"] or len(sources) != 2 or len(bindings) != 2):
        raise ValueError("Unverified check")
    entries, meta, identities = {}, {}, set()
    for role in ROLES:
        key = "prato-listed" if role == "listed" else "prato-applicants"
        src, = [s for s in sources if s["source_key"] == key]
        pin, = [b for b in bindings if b["source_key"] == key]
        url, page = pin["url"], pin["landing_url"]
        obs = snapshot["document_observations"][url]
        if (any(s["authority_key"] != "prato" or s["population_scope"] != role for s in (pin, src))
                or src["register_key"] != "prato-ordinary" or src.get("resources")
                or src["sha256"] != pin["replaces_sha256"] or src["source_page_url"] != page
                or src["reference_date"] != "2026-09-21" or src["sha256"] == pin["sha256"]
                or not (_official(url) and _official(page)) or url not in snapshot["discovered_documents"]
                or not {url, page} <= set(snapshot["captured_urls"])
                or obs["landing_page"] != page or obs["last_seen_at"] != checked
                or timestamp(obs["first_seen_at"]).date().isoformat() != OBSERVED):
            raise ValueError("Unbound successor")
        landing = rotation._entry(snapshot, page, "landing", start)
        discovery = rotation._entry(snapshot, url, "candidate", start)
        member = dict(resource_url=url, sha256=pin["sha256"], byte_size=pin["byte_size"], population_scope=role)
        series = archive_selection._indexed_capture(snapshot, key, member, OBSERVED)
        if not landing or not discovery:
            raise ValueError("Missing discovery")
        history = snapshot["resources"][url]["capture_history"]
        first = landing["state"]
        if (len(history) != 18 or min(timestamp(h["captured_at"]) for h in history).date().isoformat() != OBSERVED
                or any(h["source_key"] != "prato-robot-discovery" for h in history)):
            raise ValueError("Observation drift")
        for item in [*history, first, series]:
            captured = timestamp(item["captured_at"])
            kind = "text/html" if item is first else MIME[role]
            if (not item["capture_id"] or item["capture_id"] in identities or item["http_status"] != 200
                    or item["content_type"].split(";")[0] != kind or item["reference_date"] is not None
                    or captured > start + rotation.BUDGET or ((item is first or item is series) and captured < start)
                    or (item is not first and any(item[k] != pin[k] for k in ("byte_size", "sha256")))):
                raise ValueError("Receipt drift")
            identities.add(item["capture_id"])
        meta[role] = [page, first["byte_size"], first["sha256"], src["resource_url"],
                      url, series["byte_size"], series["sha256"]]
        entries[role] = (landing, dict(url=url, state=series))
    _check(meta)
    if needs_review({role: v[-1] for role, v in meta.items()}):
        raise ValueError("Ambiguous roles")
    return meta, entries


def frozen_inputs():
    from review_quarantines_914 import read

    config = read(CODE, "data/publication/multi_prefecture_pilot.json")["sources"]
    bindings = read(CODE, "data/source_registry/reviewed_capture_bindings.json")["bindings"]
    state = read(STATE, "state.json")
    if type(state["schema_version"]) is not int or state["schema_version"] != 1:
        raise ValueError("Index drift")
    return _entries(state["robots"]["prato"], [s for s in config if s["authority_key"] == "prato"],
                    [b for b in bindings if b["authority_key"] == "prato"])


_STATES = {
    "title": {"matching", "conflict", "absent"},
    "readback": {"unread", "unsupported", "different_boundaries", "different_literals",
                 "openxml_cells", "native_and_docbook", "native_and_pipes"},
    "edition": {"review", "observation_only", "margin_not_reconfirmed", "different_day",
                "label_and_margin", "margin", "label"},
    "partition": {"unread", "partial", "balanced"},
    "multiplicity": {"review", "distinct", "sector_repetitions"},
}
_STATES.update({k: {"checked", "review"} for k in (
    "anchor", "header", "cells", "identity", "identifiers", "fiscal_literals", "checksums",
    "formal", "dates", "activities",
    "literal_status", "reconciliation")})


def _validate(data):
    if (not isinstance(data, dict) or set(data) != {*ROLES, "role_separation", "edition_alignment"}
            or data["role_separation"] not in {"review", "disjoint", "overlap"}
            or data["edition_alignment"] not in {"review", "same_explicit", "different_explicit"}):
        raise ValueError("Unexpected pair")
    for role in ROLES:
        row = data[role]
        if row == "reader_hold":
            if data["role_separation"] != "review" or data["edition_alignment"] != "review":
                raise ValueError("Incomplete pair")
        elif (not isinstance(row, dict) or row.keys() != _STATES.keys()
              or any(not isinstance(row[k], str) or row[k] not in choices for k, choices in _STATES.items())
              or (role == "listed" and row["readback"].startswith("native_"))
              or (role == "applicant" and (row["multiplicity"] == "sector_repetitions"
                                          or row["readback"] == "openxml_cells"))):
            raise ValueError("Unexpected report")
    return data


def _child(*, reader=None):
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (100, 100))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16_000_000, 16_000_000))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    scripts = Path(__file__).resolve().parent
    sys.path[:0] = [str(scripts.parent / "src"), str(scripts)]
    header = sys.stdin.buffer.readline(8193)
    if len(header) > 8192 or not header.endswith(b"\n"):
        raise ValueError("Header length")
    meta = json.loads(header)
    _check(meta)
    chunks = {role: tuple(sys.stdin.buffer.read(meta[role][i]) for i in (1, 5)) for role in ROLES}
    if sys.stdin.buffer.read(1):
        raise ValueError("Trailing input")
    _check(meta, chunks)
    logging.disable(logging.CRITICAL)
    with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
        if reader is None:
            from fiscal_prato_cells import compare
            result = _validate(compare(meta, chunks, OBSERVED))
        else:
            result = reader(meta, chunks)
    print(json.dumps(result, sort_keys=True))


def _compare(meta, chunks):
    _check(meta, chunks)
    envelope = json.dumps(meta).encode() + b"\n" + b"".join(v for role in ROLES for v in chunks[role])
    done = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--read"],
                          input=envelope, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}, timeout=130,
                          check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if len(done.stdout) > 4096:
        raise ValueError("Reader output limit")
    return _validate(json.loads(done.stdout))


def run(store):
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    result = "index_hold"
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            from fiscal_pdf_dates import _read
            meta, entries = frozen_inputs()
            _check(meta)
            result = "receipt_hold"
            chunks = {role: tuple(_read(store, item) for item in entries[role]) for role in ROLES}
            _check(meta, chunks)
            result = "reader_hold"
            result = _validate(_compare(meta, chunks))
    except (Exception, SystemExit):
        pass
    finally:
        logging.disable(previous)
    return dict(CLOSED, results=result)


def _complete(result):
    if (result.keys() != {*CLOSED, "results"}
            or any(type(result[k]) is not type(v) or result[k] != v for k, v in CLOSED.items())):
        raise ValueError("Changed boundary")
    data = result["results"]
    if isinstance(data, str) and data in {"index_hold", "receipt_hold", "reader_hold"}:
        return False
    return "reader_hold" not in _validate(data).values()


def main():
    from review_current_holds import _trusted
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        if os.getenv("GITHUB_REPOSITORY") != REPOSITORY or not _trusted(MARKER):
            return 1
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        message = event["head_commit"]["message"]
        if (event["repository"]["full_name"] != REPOSITORY or event["ref"] != "refs/heads/main"
                or event["after"] != os.environ["GITHUB_SHA"] or message.count(MARKER) != 1
                or MARKER not in message.split() or RECONCILIATION in message.casefold()
                or subprocess.check_output(["git", "rev-parse", "HEAD"], timeout=10).decode().strip() != event["after"]):
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            cfg = StoreConfig.from_env()
            result = run(EvidenceStore(client_for(cfg), cfg))
            complete = _complete(result)
            message = json.dumps(result, sort_keys=True, separators=(",", ":"))
        print("prato_roles_review", message)
        return int(not complete)
    except (Exception, SystemExit):
        print("prato_roles_review unavailable")
        return 1
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    if sys.argv[1:] == ["--read"]:
        try:
            _child()
        except (Exception, SystemExit):
            raise SystemExit(1) from None
    elif len(sys.argv) == 1:
        raise SystemExit(main())
    else:
        raise SystemExit(1)
