"""Private, read-only replay of the unruled pair from job 162065571803."""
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
INDEX = "e89c1a749ae44d9049d4b4dc507867137e368a14830a740dcf9897e20ea710fc"
OBSERVED = "2026-12-23"
SELECTED = "2026-09-15"
MARKER = "[cuneo-roles]"
REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
ROLES = ("listed", "applicant")
PAGE = "https://prefettura.interno.gov.it/it/prefetture/cuneo/elenco-iscritti-white-liste-e-elenco-richiedenti-white-list"
FILES = "https://prefettura.interno.gov.it/sites/default/files/39/2026-"
STEMS = {"listed": "elenco-iscritti-white-list", "applicant": "elenco-richiedenti-iscrizione"}
BLOBS = {
    "landing": (78767, "aa911008602dbeff1da134997b306675fac95e4952deeb909cf58e3a8a3d9b99"),
    "listed": (680744, "25ad6d28e9f4f6425859af53b50d36a5f95c653f94f320d1fa4b35b48952cd3c"),
    "applicant": (211633, "4af52b6bcd0ae2bfc33860c433fe997b7522a13e3d801b3cb3cafcbe694b905d"),
}
GRIDS = {
    "listed": (146, "5be3d276fec97584ea4ed82558b529e2da7e27cdc5a92adc760334b748e2555e"),
    "applicant": (5, "b0358d3a9753d986cc917ea7c165ff648c98c4e8c9fa3e3558b3301033d8f30a"),
}


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def urls(role):
    return PAGE, FILES + "09/" + STEMS[role] + "_0.pdf", FILES + "12/" + STEMS[role] + ".pdf"


def _entries(bindings, selected, report):
    from white_list_archive.acquisition import archive_selection, population_scope, rotating_coverage as rotation

    # Bind the complete check as well as both associations, including previous
    # source versions, all discovery receipts and the two exact series IDs.
    if digest([bindings, selected, report]) != INDEX:
        raise ValueError("Frozen index drift")
    checked = report["checked_at"]
    timestamp = rotation.transform._capture_timestamp_utc
    start = timestamp(checked)
    if (not start or start.date().isoformat() != "2026-12-28" or report["last_successful_check_at"] != checked
            or report["authority_key"] != "cuneo" or report["status"] != "changed" or report["mode"] != "capture"
            or report["population_mapping_reviewed"] is not True or report["errors"]
            or report["pending_queue"] or report["pending_urls"] or len(bindings) != 2 or len(selected) != 2
            or population_scope.needs_review({r: BLOBS[r][1] for r in ROLES})):
        raise ValueError("Incomplete check")
    result = {"landing": rotation._entry(report, PAGE, "landing", start)}
    discoveries = []
    for role in ROLES:
        key = "cuneo-listed" if role == "listed" else "cuneo-applicants"
        pin, = [b for b in bindings if b["source_key"] == key]
        prior, = [s for s in selected if s["source_key"] == key]
        page, old, target = urls(role)
        sighting = report["document_observations"][target]
        if (any(s["authority_key"] != "cuneo" or s["population_scope"] != role for s in (pin, prior))
                or pin["url"] != target or pin["landing_url"] != page or pin["replaces_sha256"] != prior["sha256"]
                or prior["reference_date"] != SELECTED or prior["register_key"] != "cuneo-ordinary"
                or prior["resource_url"] != old or prior["source_page_url"] != page
                or target not in report["discovered_documents"] or not {target, page} <= set(report["captured_urls"])
                or sighting["landing_page"] != page or sighting["last_seen_at"] != checked
                or (pin["byte_size"], pin["sha256"]) != BLOBS[role]):
            raise ValueError("Unbound successor")
        history = report["resources"][target]["capture_history"]
        first = min(timestamp(h["captured_at"]) for h in history if h["source_key"] == "cuneo-robot-discovery"
                    and h.get("capture_id") and h["http_status"] == 200 and (h["byte_size"], h["sha256"]) == BLOBS[role])
        if first.date().isoformat() != OBSERVED:
            raise ValueError("Observation mismatch")
        discovery = rotation._entry(report, target, "candidate", start)
        if not discovery:
            raise ValueError("Discovery missing")
        discoveries.append(discovery["state"]["capture_id"])
        member = dict(resource_url=target, sha256=pin["sha256"], byte_size=pin["byte_size"], population_scope=role)
        item = archive_selection._indexed_capture(report, key, member, OBSERVED)
        result[role] = dict(url=target, state=item)
    for name, entry in result.items():
        if not entry:
            raise ValueError("Missing receipt")
        item = entry["state"]
        kind = "text/html" if name == "landing" else "application/pdf"
        if ((item["byte_size"], item["sha256"]) != BLOBS[name] or item["reference_date"] is not None
                or item["content_type"].split(";")[0] != kind
                or not start <= timestamp(item["captured_at"]) <= start + rotation.BUDGET):
            raise ValueError("Receipt mismatch")
    if len(set(discoveries + [e["state"]["capture_id"] for e in result.values()])) != 5:
        raise ValueError("Shared receipt")
    return result


def frozen_inputs():
    from review_quarantines_914 import read

    def cuneo(path, key):
        return [v for v in read(CODE, path)[key] if v["authority_key"] == "cuneo"]

    index = read(STATE, "state.json")
    if type(index["schema_version"]) is not int or index["schema_version"] != 1:
        raise ValueError("Index version")
    return _entries(cuneo("data/source_registry/reviewed_capture_bindings.json", "bindings"),
                    cuneo("data/publication/multi_prefecture_pilot.json", "sources"), index["robots"]["cuneo"])


def _check(blobs):
    if (blobs.keys() != BLOBS.keys() or not all(blobs[r].startswith(b"%PDF-") for r in ROLES)
            or any((len(b), sha256(b).hexdigest()) != BLOBS[k] for k, b in blobs.items())):
        raise ValueError("Different input")


_STATES = {
    "title": {"matching", "absent", "conflict"},
    "margin": {"review", "conflict", "absent", "label", "update", "print_every_page", "print_only",
               "label_and_update", "label_and_print"},
    "day_relation": {"review", "observation_only", "before_selected", "selected", "between",
                     "first_observation", "later"},
    "partition": {"balanced", "partial", "unread"},
    "residue": {"none", "textless", "other_role", "header_absent", "header_readback", "continuation",
                "sector_readback", "sector_unassigned", "body_residual", "identifier_locator", "date_locator"},
}
_STATES.update({k: {"checked", "review"} for k in (
    "anchor", "headers", "sector_anchors", "ownership", "identifier_census", "date_census", "distinct")})
_STATES.update({k: {"checked", "partial", "review"} for k in (
    "name", "office", "fiscal_cell", "fiscal_heading", "name_code", "formal", "status",
    "sector_heading", "sector_text", "notation", "sector_dates", "expiry", "uniform_dates", "raw_position", "verified_position", "all_fields")})


def _validate(value):
    from white_list_archive.acquisition.reuse_evidence import MIN_GROUP

    if (not isinstance(value, dict) or set(value) != {*ROLES, "role_dates", "role_separation"}
            or value["role_dates"] not in {"review", "agree", "different"}
            or value["role_separation"] not in {"review", "disjoint", "overlap"}):
        raise ValueError("Invalid pair report")
    for role in ROLES:
        row = value[role]
        if not isinstance(row, dict) or row.keys() != _STATES.keys() | {"positions", "sectors"}:
            raise ValueError("Unknown field")
        for key, allowed in _STATES.items():
            if role == "applicant" and key in {"status", "expiry"}:
                allowed = {"not_applicable"}
            if not isinstance(row[key], str) or row[key] not in allowed:
                raise ValueError("Unknown outcome")
        n, m = row["positions"], row["sectors"]
        if ((n is not None or m is not None) and
                (row["partition"] != "balanced" or type(n) is not int or type(m) is not int
                 or not MIN_GROUP <= n <= GRIDS[role][0] * 24 or not n <= m <= GRIDS[role][0] * 120
                 or 0 < m - n < MIN_GROUP)):
            raise ValueError("Unverified totals")
        if row["verified_position"] != "review":
            if (row["partition"] != "balanced" or row["anchor"] != "checked" or row["title"] != "matching"
                    or row["verified_position"] == "checked" and any(row[k] != "checked" for k in (
                        "headers", "raw_position", "formal", "uniform_dates", "all_fields", "name_code", "ownership"))):
                raise ValueError("Unverified position")
        if ((row["partition"] == "balanced") != (row["residue"] == "none")
                or (row["margin"] == "absent") != (row["day_relation"] == "observation_only")
                or (row["margin"] in {"conflict", "review"}) != (row["day_relation"] == "review")
                or row["day_relation"] in {"review", "observation_only"} and value["role_dates"] != "review"
                or row["distinct"] != "checked" and value["role_separation"] != "review"):
            raise ValueError("Inconsistent comparison")
    return value


def _measure(blobs, *, observer=None):
    from fiscal_cuneo_fields import compare, extract

    _check(blobs)
    docs = {}
    for role in ROLES:
        count, expected = GRIDS[role]
        options = {} if observer is None else {"observer": observer}
        docs[role], layout = extract(blobs[role], role, count, **options)
        if digest(layout) != expected:
            return "grid_drift"
    return _validate(compare(docs, blobs["landing"], urls, SELECTED, OBSERVED))


def _child(*, reader=None):
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (180, 180))
    resource.setrlimit(resource.RLIMIT_FSIZE, (50_000_000, 50_000_000))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    folder = Path(__file__).resolve().parent
    sys.path[:0] = [str(folder.parent / "src"), str(folder)]
    logging.disable(logging.CRITICAL)
    with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
        blobs = {name: sys.stdin.buffer.read(size) for name, (size, _) in BLOBS.items()}
        if sys.stdin.buffer.read(1):
            raise ValueError("Trailing input")
        result = (reader or _measure)(blobs)
    print(json.dumps(result, sort_keys=True))


def _compare(blobs):
    from fiscal_pdf_dates import SAFE_ENV

    _check(blobs)
    done = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "--read"],
                          input=b"".join(blobs[k] for k in BLOBS), env=SAFE_ENV, timeout=215,
                          check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if len(done.stdout) > 4096:
        raise ValueError("Oversize result")
    value = json.loads(done.stdout)
    return value if value == "grid_drift" else _validate(value)


def run(store):
    from fiscal_pdf_dates import _read

    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    result = "index_hold"
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            entries = frozen_inputs()
            result = "receipt_hold"
            blobs = {k: _read(store, entries[k]) for k in BLOBS}
            _check(blobs)
            result = "reader_hold"
            measured = _compare(blobs)
            result = measured if measured == "grid_drift" else _validate(measured)
    except (Exception, SystemExit):
        pass
    finally:
        logging.disable(previous)
    return dict(scope="cuneo_162065571803", state_revision=STATE, results=result, dates_assigned=0,
                approvals=0, publications=0, archive_writes=0, quarantine_changes=0)


def _complete(report):
    closed = {"dates_assigned", "approvals", "publications", "archive_writes", "quarantine_changes"}
    if (report.keys() != closed | {"scope", "state_revision", "results"} or report["scope"] != "cuneo_162065571803"
            or report["state_revision"] != STATE or any(type(report[k]) is not int or report[k] for k in closed)):
        raise ValueError("Review envelope")
    value = report["results"]
    if isinstance(value, str) and value in {"index_hold", "receipt_hold", "reader_hold", "grid_drift"}:
        return False
    _validate(value)
    return True


def main():
    from review_current_holds import _trusted
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        if os.getenv("GITHUB_REPOSITORY") != REPOSITORY or not _trusted(MARKER):
            return 1
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        if (event["repository"]["full_name"] != REPOSITORY or event["ref"] != "refs/heads/main"
                or event["after"] != os.environ["GITHUB_SHA"] or event["head_commit"]["message"].split().count(MARKER) != 1
                or subprocess.check_output(["git", "rev-parse", "HEAD"], timeout=10).decode().strip() != event["after"]):
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            cfg = StoreConfig.from_env()
            result = run(EvidenceStore(client_for(cfg), cfg))
            complete = _complete(result)
            message = json.dumps(result, sort_keys=True, separators=(",", ":"))
        print("cuneo_roles_review", message)
        return int(not complete)
    except (Exception, SystemExit):
        print("cuneo_roles_review unavailable")
        return 1
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--read":
        try:
            _child()
        except (Exception, SystemExit):
            raise SystemExit(1) from None
    elif len(sys.argv) == 1:
        raise SystemExit(main())
    else:
        raise SystemExit(1)
