"""Read-only candidate checks for the two concordant pairs in protected job 162251667501."""
from contextlib import redirect_stdout, redirect_stderr
from datetime import date
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from typing import NamedTuple


MARKER = "[dated-candidates]"
REPOSITORY = "colazeta/italian-anti-mafia-whitelist"
DATE_JOB = "https://github.com/" + REPOSITORY + "/actions/runs/52449446110/job/162251667501"
DATE_CODE = "b3c62f86ab5ccf3021fc8e4d44e86f96dfe91230"
DATE_PROOF = "b8e5c8c15fe14e2796d8630d8827256263d1db1fd8570fbc5bafd8f6cc55d41e"
DATE_READER = "619b058ea2af9133518aeb94229fa5ac382e427856e240642b0d8278a7bbebff"
# Ordered two-series metadata only, before adding any date or reading an individual field.
BINDINGS = {
    "benevento": "0a7ec7bea3cbd7abbf127366a3f67b0b4ddf3902bddf7a9250eeac9a4db670fc",
    "roma": "0da7a03c863ba3c9f32f5edd4a0f84774d69cf4db7e5627f616cafa689cbde7c",
}
ROLES = ("listed", "applicant")
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}


class Source(NamedTuple):
    first_seen: str
    pages: tuple
    baseline: tuple
    basis: str


SOURCES = {
    "benevento": Source("2026-12-19", (70, 15), (734, 204), "label"),
    "roma": Source("2026-12-24", (171, 150), (2169, 2259), "pdf"),
}


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _key(owner, role):
    return owner + ("-listed" if role == "listed" else "-applicants")


def _prior():
    import fiscal_pdf_dates as prior

    if sha256(Path(prior.__file__).read_bytes()).hexdigest() != DATE_READER:
        raise ValueError("Unreviewed predecessor")
    return prior


def verify_date_review(report):
    """Offline check of the prior aggregate. Never download it or redo the selected PDF reads."""
    prior = _prior()
    if _digest(report) != DATE_PROOF or not prior._complete(report):
        raise ValueError("Prior report drift")
    for owner, source in SOURCES.items():
        for role, expected in zip(ROLES, source.pages, strict=True):
            result = report["results"][_key(owner, role)]
            if (report["role_dates"][owner] != "same" or result["relation"] != "later"
                    or result["evidence"] != source.basis or result["candidate"]["pages"] != expected
                    or result["comparison"] != "different_tokens" or result["candidate"]["reader_holds"]
                    or (owner == "benevento" and result["label_reading"] != "al_giorno")
                    or (owner == "roma" and (result["footer"] != "same_position"
                                             or result["candidate"]["clock_dates"] != expected))):
                raise ValueError("Missing prior comparison")
    return True


def _check(owner, meta):
    prior = _prior()
    if owner not in SOURCES or set(meta) != set(ROLES):
        raise ValueError("Unexpected scope")
    for role, triples in meta.items():
        if (len(triples) != 3 or prior._pin(triples) != prior.PINS[_key(owner, role)][2]
                or any(type(t[1]) is not int or not 0 < t[1] <= cap
                       for t, cap in zip(triples, prior.LIMITS, strict=True))):
            raise ValueError("Different role or document")


def _context(owner, pair, snapshot, robot, batch):
    from white_list_archive.acquisition.auto_transform import _capture_timestamp_utc

    prior = _prior()
    selected = prior._inputs(owner, pair, snapshot, batch)
    meta, inputs = {}, {}
    for role in ROLES:
        key = _key(owner, role)
        page, old, pdf = selected[key]
        meta[role] = [[r["url"], r["state"]["byte_size"], r["state"]["sha256"]] for r in (page, old, pdf)]
        inputs[role] = (page, pdf)
        history = snapshot["resources"][pdf["url"]]["capture_history"]
        first = min(_capture_timestamp_utc(v["captured_at"]) for v in history
                    if v["source_key"] == owner + "-robot-discovery" and v["http_status"] == 200
                    and v["sha256"] == pdf["state"]["sha256"] and v["byte_size"] == pdf["state"]["byte_size"]
                    and v.get("capture_id"))
        if first.date().isoformat() != SOURCES[owner].first_seen:
            raise ValueError("First observation changed")
    _check(owner, meta)
    return dict(meta=meta, inputs=inputs, pair=pair, snapshot=snapshot, robot=robot)


def _current(owner, pair, robot):
    data = Path(__file__).resolve().parents[1] / "data"

    def subset(path, key):
        rows = json.loads((data / path).read_bytes())[key]
        return [v for v in rows if v["authority_key"] == owner]

    return (subset("publication/multi_prefecture_pilot.json", "sources") == pair
            and subset("source_registry/prefecture_robots.json", "robots") == [robot]
            and not subset("source_registry/reviewed_capture_bindings.json", "bindings"))


def frozen_inputs():
    from review_quarantines_914 import read

    prior = _prior()
    state = read(prior.STATE, "state.json")
    config = read(prior.CODE, "data/publication/multi_prefecture_pilot.json")
    robots = read(prior.CODE, "data/source_registry/prefecture_robots.json")["robots"]
    if type(state["schema_version"]) is not int or state["schema_version"] != 1:
        raise ValueError("Index drift")
    inputs = {}
    for owner in SOURCES:
        try:
            robot, = [v for v in robots if v["authority_key"] == owner]
            pair = [s for s in config["sources"] if s["authority_key"] == owner]
            cohort = read(prior.CODE, "docs/operations/edition-cohorts/" + prior.PAIRS[owner][0] + ".json")
            inputs[owner] = dict(_context(owner, pair, state["robots"][owner], robot, cohort),
                                 current=_current(owner, pair, robot))
        except (ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            continue
    return inputs


def _candidate_day(owner, days):
    prior = _prior()
    if set(days) != set(ROLES) or not all(days.values()):
        return "missing", None
    if len(set(days.values())) != 1:
        return "conflicting", None
    day = days["listed"]
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError("Noncanonical day")
    if any(day <= prior.PINS[_key(owner, r)][0] for r in ROLES):
        return "not_later", None
    if day > SOURCES[owner].first_seen:
        return "after_observation", None
    return "concordant", day


def _packet(owner, context, day):
    """Rehearse only the acquisition contract using already reviewed public metadata."""
    from edition_pipeline import binding_packet, edition_key

    if context["current"] is not True:
        raise ValueError("Selected public catalogue or capture plan changed")
    if _candidate_day(owner, dict.fromkeys(ROLES, day)) != ("concordant", day):
        raise ValueError("Unverified chronology")
    _check(owner, context["meta"])
    originals = {k: v[2][2] for k, v in context["meta"].items()}
    if edition_key(owner, owner + "-ordinary", originals) != _prior().PAIRS[owner][1]:
        raise ValueError("Different pair")
    signal = "label_only" if owner == "benevento" else "margin_only"
    checks = {role: dict(comparison="different_tokens", date_signal=signal, candidate_date=day)
              for role in ROLES}
    candidate = dict(state="review_replacement_pair", document_checks=checks, originals=originals)
    return binding_packet(context["pair"], candidate, context["snapshot"], context["robot"], DATE_JOB)


def _check_data(owner, meta, chunks):
    _check(owner, meta)
    if set(chunks) != set(ROLES):
        raise ValueError("Missing role")
    for role, pair in chunks.items():
        if len(pair) != 2 or not pair[1].startswith(b"%PDF-"):
            raise ValueError("Unexpected originals")
        for raw, index in zip(pair, (0, 2), strict=True):
            _, n, expected = meta[role][index]
            if len(raw) != n or sha256(raw).hexdigest() != expected:
                raise ValueError("Original drift")


def _validate(owner, result):
    from fiscal_dated_positions import COUNTS, FLAGS, MIN_GROUP, fields

    if (owner not in SOURCES or not isinstance(result, dict)
            or set(result) != {"roles", "day", "date_check"} or set(result["roles"]) != set(ROLES)):
        raise ValueError("Invalid pair report")
    status, day = result["date_check"], result["day"]
    if status == "concordant":
        if not isinstance(day, str) or _candidate_day(owner, dict.fromkeys(ROLES, day)) != (status, day):
            raise ValueError("Invalid day")
    elif status not in {"missing", "conflicting", "after_observation", "not_later"} or day is not None:
        raise ValueError("Unexpected day")
    for role, expected in zip(ROLES, SOURCES[owner].pages, strict=True):
        report = result["roles"][role]
        if (set(report) != {"counts", "checks"} or not isinstance(report["checks"], list)
                or not set(report["checks"]) <= FLAGS or sorted(set(report["checks"])) != report["checks"]
                or not isinstance(report["counts"], dict) or set(report["counts"]) != COUNTS):
            raise ValueError("Unexpected report")
        counts = report["counts"]
        if (set(report["checks"]) & {"reader_hold", "position_geometry"} and any(
                n is not None for n in counts.values())):
            raise ValueError("Partial denominator")
        if "reader_hold" in report["checks"] and status != "missing":
            raise ValueError("Unverified role dates")
        n = counts["positions"]
        previous = [n for _, n in fields.DECEMBER_GEOMETRY.values()] if owner == "roma" else []
        cuts = [0, *previous, *SOURCES[owner].baseline, *[v for v in counts.values() if v is not None]]
        if any(v is not None and (type(v) is not int or v < 0 or v > expected*100 or n is not None and v > n
                              or v and any(0 < abs(v - x) < MIN_GROUP for x in cuts)) for v in counts.values()):
            raise ValueError("Unsafe counts")
    return result


def _measure(owner, meta, chunks):
    from fiscal_dated_positions import COUNTS, compare

    _check_data(owner, meta, chunks)
    days, roles = {}, {}
    for role, pages in zip(ROLES, SOURCES[owner].pages, strict=True):
        try:
            days[role], roles[role] = compare(owner, role, meta[role], *chunks[role], pages, SOURCES[owner].baseline)
        except (Exception, SystemExit):
            days[role] = None
            roles[role] = dict(checks=["reader_hold"], counts=dict.fromkeys(COUNTS))
    status, day = _candidate_day(owner, days)
    return _validate(owner, dict(date_check=status, day=day, roles=roles))


def _child(owner):
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (240, 240))
    resource.setrlimit(resource.RLIMIT_FSIZE, (50_000_000, 50_000_000))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    scripts = Path(__file__).resolve().parent
    sys.path[:0] = [str(scripts.parent / "src"), str(scripts)]
    header = sys.stdin.buffer.readline(8193)
    if len(header) > 8192 or not header.endswith(b"\n"):
        raise ValueError("Header length")
    meta = json.loads(header)
    _check(owner, meta)
    chunks = {role: tuple(sys.stdin.buffer.read(meta[role][i][1]) for i in (0, 2)) for role in ROLES}
    if sys.stdin.buffer.read(1):
        raise ValueError("Trailing input")
    logging.disable(logging.CRITICAL)
    with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
        result = _measure(owner, meta, chunks)
    print(json.dumps(result, sort_keys=True))


def _compare(owner, meta, chunks):
    _check_data(owner, meta, chunks)
    data = json.dumps(meta).encode() + b"\n"
    if len(data) > 8192:
        raise ValueError("Oversize envelope")
    done = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "--read", owner],
                          input=data + b"".join(v for role in ROLES for v in chunks[role]),
                          env=ENV, timeout=280, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if len(done.stdout) > 4096:
        raise ValueError("Reader output limit")
    return _validate(owner, json.loads(done.stdout))


def _route(measurement):
    if measurement["date_check"] != "concordant":
        return "review_date"
    rows = measurement["roles"].values()
    if any(v["checks"] for v in rows):
        return "review_readers"
    if any(not v["counts"]["positions"] or any(value != 0 for key, value in v["counts"].items()
                                              if key != "positions") for v in rows):
        return "review_fields"
    return "review_pair"


def _review(owner, context, measurement):
    _validate(owner, measurement)
    route = _route(measurement)
    digest = None
    if route != "review_date":
        try:
            rows = _packet(owner, context, measurement["day"])
            if _digest(rows) != BINDINGS[owner]:
                raise ValueError("Unexpected contract")
            digest = BINDINGS[owner]
        except (ValueError, KeyError, TypeError, AttributeError):
            route = "review_binding"
    return dict(measurement=measurement, route=route, binding_sha256=digest)


def run(store):
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    results = dict.fromkeys(SOURCES, "index_hold")
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            try:
                prior, contexts = _prior(), frozen_inputs()
            except (Exception, SystemExit):
                contexts = {}
            for owner in SOURCES:
                try:
                    if owner not in contexts:
                        continue
                    context = contexts[owner]
                    meta = context["meta"]
                    _check(owner, meta)
                    results[owner] = "receipt_hold"
                    chunks = {r: tuple(prior._read(store, e) for e in context["inputs"][r]) for r in ROLES}
                    _check_data(owner, meta, chunks)
                    results[owner] = "reader_hold"
                    results[owner] = _review(owner, context, _compare(owner, meta, chunks))
                except (Exception, SystemExit):
                    continue
    finally:
        logging.disable(previous)
    return dict(scope="dated_candidates_162251667501", prior_sha256=DATE_PROOF, results=results,
                dates_assigned=0, approvals=0, publications=0, archive_writes=0, quarantine_changes=0)


def _complete(report):
    closed = {"dates_assigned", "approvals", "publications", "archive_writes", "quarantine_changes"}
    if (set(report) != closed | {"scope", "prior_sha256", "results"}
            or report["scope"] != "dated_candidates_162251667501" or report["prior_sha256"] != DATE_PROOF
            or any(type(report[k]) is not int or report[k] != 0 for k in closed)
            or report["results"].keys() != SOURCES.keys()):
        raise ValueError("Invalid review envelope")
    complete = True
    for owner, values in report["results"].items():
        if isinstance(values, str) and values in {"index_hold", "receipt_hold", "reader_hold"}:
            complete = False
            continue
        if set(values) != {"measurement", "route", "binding_sha256"}:
            raise ValueError("Unexpected pair fields")
        measurement = _validate(owner, values["measurement"])
        if any("reader_hold" in r["checks"] for r in measurement["roles"].values()):
            complete = False
        route, checksum = values["route"], values["binding_sha256"]
        if route == "review_binding":
            if _route(measurement) == "review_date" or checksum is not None:
                raise ValueError("Unexpected binding hold")
        elif route != _route(measurement) or (route == "review_date" and checksum is not None):
            raise ValueError("Unexpected route")
        elif route != "review_date":
            if checksum != BINDINGS[owner]:
                raise ValueError("Missing binding proof")
    return complete


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    from review_current_holds import _trusted

    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        if os.getenv("GITHUB_REPOSITORY") != REPOSITORY or not _trusted(MARKER):
            return 1
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        if (event["repository"]["full_name"] != REPOSITORY or event["ref"] != "refs/heads/main"
                or event["after"] != os.environ["GITHUB_SHA"]
                or event["head_commit"]["message"].split().count(MARKER) != 1
                or subprocess.check_output(["git", "rev-parse", "HEAD"], timeout=10).decode().strip() != event["after"]):
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            cfg = StoreConfig.from_env()
            result = run(EvidenceStore(client_for(cfg), cfg))
            complete = _complete(result)
            message = json.dumps(result, sort_keys=True, separators=(",", ":"))
            if len(message) > 8000:
                raise ValueError("Report bound")
        print("dated_candidates_review", message)
        return int(not complete)
    except (Exception, SystemExit):
        print("dated_candidates_review unavailable")
        return 1
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--read":
        try:
            _child(sys.argv[2])
        except (Exception, SystemExit):
            raise SystemExit(1) from None
    elif len(sys.argv) == 1:
        raise SystemExit(main())
    else:
        raise SystemExit(1)
