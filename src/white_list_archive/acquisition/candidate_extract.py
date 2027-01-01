"""Private automatic extraction of *unbound* documents discovered by Prefecture robots.

A parser candidate is a review hypothesis, not a SourceSeries assignment. Only
immutable, catalogue-verified robot-discovery captures are read. No new official
edition date, accepted business record, canonical relationship or public release
is produced here. Full extracted rows stay in the protected evidence store.
"""
from __future__ import annotations

from white_list_archive.semantic.fiscal_audit import measure as fiscal_counts

import argparse
from collections import Counter, deque
from copy import deepcopy
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
from itertools import cycle
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import unquote, urlsplit

from .transform_resilience import retry_io
from .auto_transform import (
    _HEX40, _HEX64, _capture_timestamp_utc, _parser_revision, _quality_flags,
    _verified_capture, persist_operational_report,
)
from .prefecture_robots import allowed

SUPPORTED = frozenset({".pdf", ".xlsx", ".xls", ".csv", ".docx", ".doc"})
RELEVANT = re.compile(r"white[\s_-]*list|elenc|iscritt|richied|imprese|ditte", re.I)
EXCLUDE = re.compile(r"modul|modell|fac.?simil|informativ|privacy|autocertific|"
                     r"dichiaraz|comunicaz|sequestrat|domanda-di-iscrizione", re.I)
MAX_RECORD_BYTES = 40_000_000
MAX_NEW_PER_SHARD = 6
CURRENT_SLOTS = 4
HISTORICAL_SLOTS = MAX_NEW_PER_SHARD - CURRENT_SLOTS


def _scope_hint(url: str) -> str | None:
    name = unquote(urlsplit(url).path.rsplit("/", 1)[-1]).casefold()
    if re.search(r"richied|istanze|in.istruttoria|domande", name):
        return "applicant"
    if re.search(r"iscritt|registrat", name):
        return "listed"
    return None


def _suffix(url: str) -> str:
    return Path(urlsplit(url).path).suffix.lower()


def _candidate_filename(url: str) -> bool:
    name = unquote(urlsplit(url).path.rsplit("/", 1)[-1])
    return bool(_suffix(url) in SUPPORTED and RELEVANT.search(name)
                and not EXCLUDE.search(name))


def _resource_urls(config: dict) -> list[str]:
    if config.get("resources") is None:
        return [config["resource_url"]]
    return [part["resource_url"] for part in config["resources"].values()]


def _checked_this_run(report: dict, resource: dict, capture: dict) -> bool:
    """Scheduling hint only. The robot's check time never dates a publication."""
    receipts = resource.get("capture_ids")
    try:
        checked = _capture_timestamp_utc(report.get("checked_at"))
        return (checked is not None
                and checked == _capture_timestamp_utc(resource.get("last_checked_at"))
                and isinstance(receipts, list) and bool(capture["capture_id"])
                and capture["capture_id"] in receipts
                and resource.get("sha256") == resource.get("archived_sha256") == capture["sha256"]
                and type(resource.get("byte_size")) is int
                and resource["byte_size"] == capture["byte_size"])
    except OverflowError:
        # A timestamp outside the UTC range cannot establish recency.
        return False


def select_candidate_jobs(state: dict, config: dict, catalog: dict, *,
                          shard: int = 0, shards: int = 1) -> tuple[list[dict], list[dict]]:
    """Return uniquely routed parser *hypotheses*, never approved source bindings."""
    if shards < 1 or shard < 0 or shard >= shards:
        raise ValueError("Invalid shard")
    if state.get("schema_version") != 1 or not isinstance(state.get("robots"), dict):
        raise ValueError("Invalid robot check-state contract")
    if catalog.get("schema_version") != 1 or not isinstance(catalog.get("robots"), list):
        raise ValueError("Invalid reviewed robot catalogue")
    if not isinstance(config.get("sources"), list):
        raise ValueError("Invalid reviewed publication config")
    robots = {r["authority_key"]: r for r in catalog["robots"]}
    if len(robots) != len(catalog["robots"]):
        raise ValueError("Duplicate reviewed authority")
    configs: dict[str, list[dict]] = {}
    published_urls: dict[str, set[str]] = {}
    for cfg in config["sources"]:
        authority = cfg["authority_key"]
        configs.setdefault(authority, []).append(cfg)
        published_urls.setdefault(authority, set()).update(_resource_urls(cfg))
    jobs: list[dict] = []
    deferred: list[dict] = []
    for authority, report in sorted(state["robots"].items()):
        if int(hashlib.sha256(authority.encode()).hexdigest(), 16) % shards != shard:
            continue
        reviewed = robots.get(authority)
        if not reviewed or not report.get("population_mapping_reviewed"):
            continue
        hosts = reviewed["allowed_hosts"]
        sources = configs.get(authority, [])
        if not sources:
            continue
        for url, resource in sorted(report.get("resources", {}).items()):
            if (not isinstance(resource, dict) or resource.get("role") != "candidate"
                    or url in published_urls[authority] or url in reviewed["landing_pages"]):
                continue
            if not allowed(url, hosts) or not _candidate_filename(url):
                continue
            suffix = _suffix(url)
            hint = _scope_hint(url)
            routes = [
                cfg for cfg in sources
                if cfg.get("resources") is None
                and _suffix(cfg["resource_url"]) == suffix
                and (hint is None or cfg.get("population_scope") == hint)
            ]
            # No filename, extension or URL can *approve* a new SourceSeries.
            # One unambiguous *candidate* parser is the maximum permitted claim.
            if len(routes) != 1:
                deferred.append({"authority_key": authority, "candidate_url": url,
                                 "reason": "no_unique_parser_hypothesis"})
                continue
            history = resource.get("capture_history", [])
            valid = [
                h for h in history if isinstance(h, dict)
                and h.get("source_key") == authority + "-robot-discovery"
                and isinstance(h.get("capture_id"), str)
                and isinstance(h.get("sha256"), str)
                and _HEX64.fullmatch(h["sha256"])
                and type(h.get("byte_size")) is int and 0 < h["byte_size"] <= 100_000_000
                and _capture_timestamp_utc(h.get("captured_at")) is not None
            ] if isinstance(history, list) else []
            if not valid:
                deferred.append({"authority_key": authority, "candidate_url": url,
                                 "reason": "missing_verified_discovery_capture"})
                continue
            latest = max(valid, key=lambda h: (_capture_timestamp_utc(h["captured_at"]),
                                               h["capture_id"]))
            jobs.append({"authority_key": authority, "url": url,
                         "queue": "current_check" if _checked_this_run(report, resource, latest)
                         else "historical",
                         "source_key_hypothesis": routes[0]["source_key"],
                         "config": routes[0], "capture": latest})
    # The scheduler consumes this recency order from both ends per authority.
    # Reused outcomes do not consume the bounded parsing budget.
    jobs.sort(key=lambda j: (_capture_timestamp_utc(j["capture"]["captured_at"]),
                             j["authority_key"], j["url"]), reverse=True)
    return jobs, deferred


def _parser_hypothesis(job: dict) -> str:
    """Only explicit private families can read an undated successor independently."""
    if _suffix(job["url"]) == ".pdf":
        from white_list_archive.parsers import candidate_pdf_tables
        if (job["authority_key"] == job["config"].get("authority_key")
                and candidate_pdf_tables.matches(job["config"])):
            return candidate_pdf_tables.NAME
    if job["authority_key"] == "catania" and _suffix(job["url"]) == ".xlsx":
        from white_list_archive.parsers.catania_candidate import PARSERS
        population = job["config"].get("population_scope")
        if job["config"].get("parser", "").startswith("catania_") and population in PARSERS:
            return PARSERS[population]
    return job["config"]["parser"]


def _fair_queue(jobs, day, slots=MAX_NEW_PER_SHARD):
    """Round-robin by authority. Two recent documents, then an older one.

    Start in a different place each UTC day, including after relevant code
    changes or temporary storage errors. No persistent cursor can skip a job.
    """
    groups = {}
    for job in jobs:
        groups.setdefault(job["authority_key"], deque()).append(job)
    if not groups:
        return
    order = deque(sorted(groups))
    order.rotate(-(day * slots % len(order)))
    tour_days = (len(order) + slots - 1) // slots
    index = (day // tour_days) % 3
    while order:
        authority = order.popleft()
        group = groups[authority]
        yield group.pop() if index % 3 == 2 else group.popleft()
        index += 1
        if group:
            order.append(authority)


# Measured complete signatures, never assumed approved records. Remove stale
# priority automatically. A pin cannot introduce a job or change its routing.
# Both UTC endpoints are inclusive. Earlier receipt replays predate #1131.
_REVIEW_WINDOWS = {
    ("catania", "catania-listed", "11c4da4c4358fd1574e8e637d258b7317fa1d1c7736ec1eabc62c01763b3faa5"):
        (1934, datetime(2026, 12, 31).toordinal(), datetime(2027, 1, 2).toordinal()),
    ("catania", "catania-listed", "f5715c1f2ec8a07e4cc1a4a3c76db9c2c5d257241114851d6f0881496c352c6f"):
        (1901, datetime(2026, 12, 31).toordinal(), datetime(2027, 1, 2).toordinal()),
}


def _review_order(jobs, day, slots):
    """Move at most one exact, measured recovery per queue ahead of rotation."""
    preferred = None
    best = 0
    for job in jobs:
        key = (job.get("authority_key"), job.get("source_key_hypothesis"),
               job.get("capture", {}).get("sha256"))
        volume, start, until = _REVIEW_WINDOWS.get(key, (0, 0, 0))
        if start <= day <= until and volume > best:
            preferred, best = job, volume
    if preferred is not None:
        yield preferred
    for job in _fair_queue(jobs, day, slots):
        if job is not preferred:
            yield job


def _scheduled_jobs(jobs, day, attempts):
    """Reserve four current and two historical attempts per shard.

    The caller increments attempts after each uncached outcome, including
    errors. Interleave lookups too, so cache hits in one queue cannot delay
    the other's first attempt. On exhaustion transfer every unused slot.
    Always yield the tail for explicit deferral when the shared budget closes.
    """
    slots = {"current_check": CURRENT_SLOTS, "historical": HISTORICAL_SLOTS}
    queues = {
        name: _review_order([job for job in jobs if job["queue"] == name], day, limit)
        for name, limit in slots.items()
    }
    for name in cycle(("current_check", "current_check", "historical")):
        if attempts.total() >= MAX_NEW_PER_SHARD:
            break
        if attempts[name] >= slots[name]:
            continue
        job = next(queues[name], None)
        if job is None:
            break
        yield job
    for queue in queues.values():
        yield from queue


# Include the reader, extraction and provenance contract in addition to
# the parser families, adapters, public contract and declared dependencies.
_WORD_PATHS = (
    "src/white_list_archive/acquisition/rovigo_intake.py",
    "src/white_list_archive/acquisition/new_authority_archive_probe.py",
)
_EXTRA_PATHS = (
    "src/white_list_archive/acquisition/candidate_extract.py",
    "src/white_list_archive/acquisition/interpretation_code.py",
    "src/white_list_archive/acquisition/auto_transform.py",
    "src/white_list_archive/acquisition/prefecture_robots.py",
    "src/white_list_archive/semantic/fiscal_audit.py",
    "src/white_list_archive/storage",
    "src/white_list_archive/persistence",
    ".github/workflows/transform-reviewed-captures.yml",
)


@lru_cache(maxsize=256)
def _implementation(revision: str, root: Path | None = None) -> str:
    """Compare Git objects only. Never fetch or execute historical code."""
    from .interpretation_code import code_objects

    if not isinstance(revision, str) or not _HEX40.fullmatch(revision):
        raise ValueError("Invalid candidate processing revision")
    root = root or Path(__file__).resolve().parents[3]
    objects = code_objects(revision, root)
    if objects is not None:
        # Keep older immutable receipt keys reproducible. Only revisions
        # containing this parser use the additional DocBook dependencies.
        required = _EXTRA_PATHS
        if b"\tsrc/white_list_archive/parsers/legacy_applicant_candidates.py\n" in objects:
            required += _WORD_PATHS
        try:
            extra = subprocess.run(
                ["git", "-C", str(root), "ls-tree", revision, "--", *required],
                check=True, capture_output=True, timeout=10,
            ).stdout
        except (OSError, subprocess.SubprocessError):
            extra = b""
        paths = {line.split(b"\t", 1)[-1] for line in extra.splitlines()}
        if paths == {p.encode() for p in required}:
            return "objects:" + hashlib.sha256(objects + extra).hexdigest()
    return "commit:" + revision


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _identity(job: dict, code_revision: str) -> dict:
    cfg = job["config"]
    return {
        "schema_version": 2,
        "capture_source_key": job["authority_key"] + "-robot-discovery",
        "document_url": job["url"],
        "document_sha256": job["capture"]["sha256"],
        "parser_hypothesis": _parser_hypothesis(job),
        "source_series_hypothesis": cfg["source_key"],
        "parser_config_sha256": _digest(cfg),
        "document_bytes": job["capture"]["byte_size"],
        "implementation": _implementation(code_revision),
        "source_reference_date": None,
        "publication_approved": False,
    }


def _key(identity: dict) -> str:
    raw = json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(raw).hexdigest()
    return f"operations/v1/candidate-extract/{digest[:2]}/{digest}.json"


def _read_existing(store, key: str, identity: dict) -> dict | None:
    try:
        response = store.client.get_object(Bucket=store.config.bucket, Key=key)
    except Exception as exc:
        code = str(getattr(exc, "response", {}).get("Error", {}).get("Code", ""))
        if code in {"NoSuchKey", "404", "NotFound"}:
            return None
        raise
    stream = response["Body"]
    try:
        raw = stream.read(MAX_RECORD_BYTES + 1)
    finally:
        stream.close()
    if len(raw) > MAX_RECORD_BYTES:
        raise ValueError("Private extracted candidate exceeds size cap")
    payload = json.loads(raw)
    if (not isinstance(payload, dict) or payload.get("identity") != identity
            or not isinstance(payload.get("records"), list)
            or not isinstance(payload.get("diagnostics"), dict)
            or not isinstance(payload.get("qa_flags"), list)):
        raise ValueError("Conflicting or damaged immutable candidate extraction")
    if (payload.get("publication_approved") is not False
            or not isinstance(payload.get("capture_id"), str) or not payload["capture_id"]
            or not isinstance(payload.get("capture_manifest_sha256"), str)
            or not _HEX64.fullmatch(payload["capture_manifest_sha256"])
            or _implementation(payload.get("code_revision")) != identity["implementation"]
            or payload.get("payload_sha256") != _digest({
                k: v for k, v in payload.items() if k != "payload_sha256"
            })):
        raise ValueError("Invalid candidate receipt provenance or integrity")
    status = payload.get("review_status")
    if status == "unapproved_candidate_extraction":
        if not payload["records"]:
            raise ValueError("Empty immutable candidate extraction")
    elif status == "manual_attachment_review":
        from white_list_archive.parsers.legacy_applicant_candidates import PARMA_DIRECTORY
        form = (identity["source_series_hypothesis"] == "forli-cesena-combined"
                and payload["qa_flags"] == ["possible_form"] and payload["diagnostics"] == {"pages": 1})
        directory = (identity["source_series_hypothesis"] == "parma-operational"
                     and identity["document_sha256"] == PARMA_DIRECTORY
                     and identity["document_bytes"] == 240301
                     and payload["qa_flags"] == ["possible_directory"]
                     and payload["diagnostics"] == {"telephone_review": True})
        if payload["records"] or not (form or directory):
            raise ValueError("Invalid manual review receipt")
    elif status == "quarantined_candidate_extraction":
        if (payload["records"] or not isinstance(payload.get("error_type"), str)
                or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,99}", payload["error_type"])
                or payload.get("publication_approved") is not False):
            raise ValueError("Invalid immutable candidate quarantine")
    else:
        raise ValueError("Conflicting immutable candidate review status")
    return payload


def _persist(store, key: str, payload: dict) -> dict:
    # Diagnostic counters can have integer keys. Compare and hash the JSON
    # representation that a fresh reader will see.
    payload = json.loads(json.dumps(payload, allow_nan=False, ensure_ascii=False))
    payload = {**payload, "payload_sha256": _digest(payload)}
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                     allow_nan=False).encode("utf-8")
    if not raw or len(raw) > MAX_RECORD_BYTES:
        raise ValueError("Extracted candidate JSON exceeds private storage cap")
    def write_once():
        store.client.put_object(Bucket=store.config.bucket, Key=key, Body=raw,
                                ContentType="application/json", IfNoneMatch="*")

    # A timeout can follow a committed write. Replay only the conditional PUT.
    try:
        retry_io(write_once, {"stage": "candidate_persistence"})
    except Exception as exc:
        code = str(getattr(exc, "response", {}).get("Error", {}).get("Code", ""))
        if code not in {"PreconditionFailed", "412", "ObjectLockedByBucketPolicy", "10069"}:
            raise
    verified = retry_io(lambda: _read_existing(store, key, payload["identity"]),
                        {"stage": "candidate_lookup"})
    if verified != payload:
        raise RuntimeError("Immutable candidate extraction failed exact readback")
    return verified


def _retain_refusal(store, key, provenance, error_type, progress):
    stage = progress["stage"]
    progress["stage"] = "candidate_persistence"
    _persist(store, key, dict(**provenance, records=[], review_status="quarantined_candidate_extraction",
                              error_type=error_type, qa_flags=[], diagnostics={"stage": stage}))
    return dict(status="quarantined", error_type=error_type, stage=stage, qa_flags=[],
                private_readback=True, publication_approved=False)


def _comparison_sample(payload):
    """In-memory only. Count repeated observations, never resolve companies."""
    identity = payload["identity"]
    series = identity["source_series_hypothesis"]
    if series not in {"bari-listed", "belluno-combined"}:
        return None
    facts = Counter()
    situated = Counter()
    for row in payload["records"]:
        fields = dict(row["source_fields"])
        locator = fields.pop("physical_position")
        fact = _digest([row["name"], row["identifier_field_raw"], fields])
        facts[fact] += 1
        situated[_digest([locator, fact])] += 1
    return (series, identity["document_sha256"], facts, situated,
            _digest(payload["diagnostics"].get("held_positions", [])))


def _comparison_totals(left, right):
    series, digest, facts, situated, held = left
    other, second, values, placed, pending = right
    if series != other:
        raise ValueError("Different source hypotheses")
    return dict(series=series, first=digest[:12], second=second[:12],
                same_bytes=digest == second, same_hold_map=held == pending,
                common=(facts & values).total(), same_position=(situated & placed).total(),
                first_only=(facts - values).total(), second_only=(values - facts).total())


def extract_one(job: dict, *, store, code_revision: str, progress=None) -> dict:
    """Extract verified bytes, stage full rows privately, never rebind capture."""
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.parsers import candidate_pdf_tables
    progress = {} if progress is None else progress
    progress["stage"] = "candidate_lookup"
    identity = _identity(job, code_revision)
    key = _key(identity)
    old = retry_io(lambda: _read_existing(store, key, identity), progress)
    if old is not None:
        if old["review_status"] == "manual_attachment_review":
            return dict(status="reused_attachment_review", records=0, qa_flags=old["qa_flags"],
                        private_readback=True, publication_approved=False)
        quarantined = old["review_status"] == "quarantined_candidate_extraction"
        if not quarantined:
            progress["comparison"] = _comparison_sample(old)
        return {"status": "reused_candidate_quarantine" if quarantined
                else "reused_candidate_extraction",
                **({"stage": old["diagnostics"].get("stage"), "error_type": old["error_type"]}
                   if quarantined else {}),
                "fiscal_audit": fiscal_counts(old["records"]),
                "records": len(old["records"]), "qa_flags": old["qa_flags"],
                "private_readback": True, "publication_approved": False}
    progress["stage"] = "archive_integrity"
    capture = {"url": job["url"], "state": job["capture"]}
    manifest, receipt, content = retry_io(lambda: _verified_capture(store, capture), progress)
    if manifest["source_key"] != identity["capture_source_key"]:
        raise ValueError("Unbound discovery capture identity was changed")
    provenance = {
        "identity": identity,
        "code_revision": code_revision,
        "capture_id": manifest["capture_id"],
        "capture_manifest_sha256": _digest(manifest),
        "publication_approved": False,
    }
    if (job["authority_key"] == "parma" and identity["source_series_hypothesis"] == "parma-operational"
            and _suffix(job["url"]) == ".pdf"):
        from white_list_archive.parsers.legacy_applicant_candidates import PARMA_DIRECTORY, telephone_review
        if identity["document_sha256"] == PARMA_DIRECTORY:
            progress["stage"] = "directory_verification"
            if not telephone_review(content):
                return _retain_refusal(store, key, provenance, "DirectoryEvidenceMissing", progress)
            progress["stage"] = "candidate_persistence"
            _persist(store, key, dict(**provenance, records=[], review_status="manual_attachment_review",
                                     qa_flags=["possible_directory"], diagnostics={"telephone_review": True}))
            return dict(status="manual_attachment_review", records=0, qa_flags=["possible_directory"],
                        private_readback=True, publication_approved=False)
    # Keep the actual producing commit. Unchanged failures are reused
    # on later cycles rather than starving the bounded processing backlog.
    # Infrastructure/readback errors remain retryable and are not cached.
    try:
        progress["stage"] = "candidate_runtime"
        with tempfile.TemporaryDirectory(prefix="white-list-candidate-") as directory:
            path = Path(directory) / ("candidate" + _suffix(job["url"]))
            path.write_bytes(content)
            cfg = deepcopy(job["config"])
            cfg["reference_date"] = ""  # A download timestamp is not a source date.
            cfg["sha256"] = manifest["sha256"]
            cfg["resource_url"] = job["url"]  # A new document cannot cite the old approved URL.
            candidate_parser = _parser_hypothesis(job)
            if candidate_parser == candidate_pdf_tables.NAME:
                # The adapter verifies the predecessor binding, not its date.
                try:
                    progress["stage"] = "pdf_table"
                    batch = candidate_pdf_tables.parse(path, cfg)
                except (ValueError, RuntimeError):
                    from white_list_archive.parsers import successor_candidates as successor
                    if cfg["source_key"] not in successor.ADDITIONAL:
                        raise
                    progress["stage"] = "successor_reader"
                    batch = successor.parse(path, cfg)
                    candidate_parser = successor.NAME
            else:
                cfg["parser"] = candidate_parser
                if candidate_parser.startswith("catania_candidate_"):
                    from white_list_archive.parsers.catania_candidate import parse_candidate_xlsx
                    progress["stage"] = "catania_sheet"
                    batch = parse_candidate_xlsx(path, dict(cfg, private_identity_tail_review=True))
                else:
                    try:
                        progress["stage"] = "registered_reader"
                        batch = registry._parse_source(path, cfg)
                    except (RuntimeError, ValueError):
                        from white_list_archive.parsers import successor_candidates as successor
                        if cfg["authority_key"] != job["authority_key"]:
                            raise
                        try:
                            if (path.suffix not in {".pdf", ".xlsx"} or cfg["authority_key"] != job["authority_key"]
                                    or not candidate_pdf_tables.eligible_header_review(cfg)):
                                raise
                            # Preserve the predecessor hypothesis. The actual private
                            # parser and review-only scope are recorded separately.
                            if path.suffix == ".xlsx":
                                from white_list_archive.parsers import candidate_sheet_headers
                                progress["stage"] = "header_sheet"
                                batch = candidate_sheet_headers.parse(path, cfg)
                                candidate_parser = candidate_sheet_headers.NAME
                            else:
                                progress["stage"] = "header_pdf"
                                batch = candidate_pdf_tables.parse(path, cfg, by_header=True)
                                candidate_parser = candidate_pdf_tables.NAME
                        except (RuntimeError, ValueError):
                            if cfg["source_key"] not in (successor.ROUTES | successor.ADDITIONAL):
                                raise
                            progress["stage"] = "successor_reader"
                            batch = successor.parse(path, cfg)
                            candidate_parser = successor.NAME
        progress["stage"] = "record_contract"
        if not isinstance(batch.records, list) or not batch.records:
            raise ValueError("Candidate parser returned no rows")
        revision = _parser_revision(batch, candidate_parser)
        # A reviewed parser may emit its established series key by design. That is
        # a *hypothesis*, never authority to bind a new discovery document. Re-key
        # every provisional observation to the actual unbound archive capture.
        ordinals = set()
        for record in batch.records:
            if (not isinstance(record, dict)
                    or record.get("source_key") != job["config"]["source_key"]
                    or record.get("reference_date") not in ("", None)
                    or record.get("capture_sha256") != manifest["sha256"]):
                raise ValueError("Candidate output identity disagrees with archived source")
            ordinal = record.get("source_row_ordinal")
            if type(ordinal) is not int or ordinal <= 0:
                raise ValueError("Candidate observation lacks a positive row ordinal")
            if ordinal in ordinals:
                raise ValueError("Duplicate candidate record locator")
            ordinals.add(ordinal)
            record["source_key"] = identity["capture_source_key"]
            record["record_locator"] = f"{identity['capture_source_key']}:{manifest['sha256']}:{ordinal}"
            record["resource_url"] = job["url"]
            record["reference_date"] = ""
        flags = _quality_flags(job["config"], batch.records, batch.diagnostics)
        candidate_flags = batch.diagnostics.get("candidate_quality_flags", [])
        if not isinstance(candidate_flags, list) or any(not isinstance(x, str) for x in candidate_flags):
            raise ValueError("Invalid private candidate QA flags")
        flags = list(dict.fromkeys(flags + candidate_flags))
        # A candidate may legitimately differ from approved row totals. This is
        # highlighted for review, not silently normalised or declared approved.
        payload = {
            **provenance,
            "review_status": "unapproved_candidate_extraction",
            "parser_revision": revision,
            "qa_flags": flags,
            "records": batch.records,
            "diagnostics": batch.diagnostics,
        }
    except (OSError, ImportError, MemoryError, subprocess.TimeoutExpired):
        # A temporary runtime or filesystem problem says nothing about a document.
        raise
    except Exception as exc:
        # Format-specific parsers also raise BadZipFile, XML parser errors and
        # library-specific exceptions outside the ValueError hierarchy.
        if (job["authority_key"] == "forli-cesena" and identity["source_series_hypothesis"] == "forli-cesena-combined"
                and _suffix(job["url"]) == ".pdf" and isinstance(exc, (ValueError, RuntimeError))):
            from white_list_archive.parsers.successor_candidates import review_attachment
            if review_attachment(content):
                progress["stage"] = "candidate_persistence"
                _persist(store, key, dict(**provenance, records=[], review_status="manual_attachment_review",
                                         qa_flags=["possible_form"], diagnostics={"pages": 1}))
                return dict(status="manual_attachment_review", records=0, qa_flags=["possible_form"],
                            private_readback=True, publication_approved=False)
        return _retain_refusal(store, key, provenance, type(exc).__name__, progress)
    progress["stage"] = "candidate_persistence"
    _persist(store, key, payload)
    progress["stage"] = "candidate_metrics"
    progress["comparison"] = _comparison_sample(payload)
    holds = batch.diagnostics.get("held_positions")
    if isinstance(holds, list) and holds:
        # Fixed categories only. No raw fields or document locators in logs.
        known = {"missing_name", "missing_code", "unconfirmed", "fields", "date",
                 "header", "missing_activity", "formula_or_error", "unconfirmed_layout",
                 "calendar", "identity"}
        summary = Counter()
        for item in holds:
            reason = item[1] if isinstance(item, (list, tuple)) and len(item) == 2 else None
            summary[reason if isinstance(reason, str) and reason in known else "other"] += 1
        print("candidate_hold_counts", json.dumps({"rows": len(batch.records),
                                                   "reasons": dict(summary)}, sort_keys=True))
    out = {"fiscal_audit": fiscal_counts(batch.records),
           "status": "extracted_candidate_for_review", "records": len(batch.records),
           "qa_flags": flags, "private_readback": True, "publication_approved": False}
    if candidate_parser.startswith("catania_candidate_") and batch.diagnostics.get("held_positions"):
        out["held_grid_rows"] = len(batch.diagnostics["held_positions"])
    if candidate_parser == candidate_pdf_tables.NAME or "explicit_sheet_review" in flags or "successor_review" in flags:
        out["grid_v2_layout"] = job["authority_key"] in {"lecce", "messina", "torino", "pisa"}
        out["held_grid_rows"] = len(batch.diagnostics["held_positions"])
    return out


def _public(report: dict) -> dict:
    """Closed and aggregate-only GitHub artifact; no identities or source rows."""
    result = {k: report[k] for k in (
        "schema_version", "shard", "shards", "candidate_files",
        "extracted", "reused", "quarantined", "blocked", "deferred",
        "private_readback_verified", "source_quality_flags", "publications"
    )}
    for field in ("attachment_reviews", "new_attempts", "attempted_authorities", "fresh_quarantines",
                  "current_check_files", "current_check_attempts",
                  "historical_files", "historical_attempts",
                  "reused_quarantines", "unverified_attempts", "new_grid_documents",
                  "new_grid_candidates", "sheet_recoveries", "sheet_rows", "header_recoveries", "header_rows", "new_grid_v2_documents", "new_grid_v2_rows", "new_grid_held_rows", "new_grid_partial_documents"):
        if field in report:
            result[field] = report[field]
    return result


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--state", type=Path, required=True)
    cli.add_argument("--source-config", type=Path, required=True)
    cli.add_argument("--robot-catalog", type=Path, required=True)
    cli.add_argument("--code-revision", required=True)
    cli.add_argument("--shard", type=int, default=0)
    cli.add_argument("--shards", type=int, default=1)
    cli.add_argument("--report", type=Path, required=True)
    cli.add_argument("--public-report", type=Path, required=True)
    args = cli.parse_args(argv)
    if not _HEX40.fullmatch(args.code_revision):
        raise SystemExit("Pinned exact code revision required")
    state = json.loads(args.state.read_text())
    cfg = json.loads(args.source_config.read_text())
    robots = json.loads(args.robot_catalog.read_text())
    jobs, deferred = select_candidate_jobs(state, cfg, robots,
                                             shard=args.shard, shards=args.shards)
    store = None
    blocked = False
    if jobs:
        from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
        try:
            settings = StoreConfig.from_env()
            store = EvidenceStore(client_for(settings), settings)
        except (ValueError, RuntimeError):
            blocked = True
    outcomes = []
    files = Counter(job["queue"] for job in jobs)
    attempts = Counter()
    attempted = set()
    samples = {}
    for job in _scheduled_jobs(jobs, datetime.now(timezone.utc).date().toordinal(), attempts):
        if blocked:
            outcomes.append({"status": "blocked", "reason": "private_archive_unavailable",
                             "candidate_url": job["url"], "source_series_hypothesis": job["source_key_hypothesis"]})
            continue
        if attempts.total() >= MAX_NEW_PER_SHARD:
            deferred.append({"authority_key": job["authority_key"], "candidate_url": job["url"],
                             "reason": "bounded_parsing_backlog"})
            continue
        progress = {"stage": "preflight"}
        try:
            outcome = extract_one(job, store=store, code_revision=args.code_revision, progress=progress)
            sample = progress.pop("comparison", None)
            if sample:
                prior = samples.setdefault(sample[0], sample)
                if prior is not sample:
                    print("candidate_comparison", json.dumps(_comparison_totals(prior, sample), sort_keys=True))
            outcomes.append({**outcome, "candidate_url": job["url"],
                             "source_series_hypothesis": job["source_key_hypothesis"]})
            if outcome["status"] not in {"reused_candidate_extraction", "reused_candidate_quarantine", "reused_attachment_review"}:
                attempts[job["queue"]] += 1
                attempted.add(job["authority_key"])
        except Exception as exc:
            # Safe diagnostic classes only; no provider messages, original rows,
            # source URLs, object keys or identifiers cross this boundary.
            outcomes.append({"status": "quarantined", "error_type": type(exc).__name__,
                             "stage": progress["stage"],
                             "candidate_url": job["url"],
                             "source_series_hypothesis": job["source_key_hypothesis"]})
            attempts[job["queue"]] += 1
            attempted.add(job["authority_key"])
    # Subset of new private extractions, never include a replay in these measures.
    grids = [r for r in outcomes if r["status"] == "extracted_candidate_for_review"
             and "held_grid_rows" in r]
    report = {
        "attachment_reviews": sum(r["status"] in {"manual_attachment_review", "reused_attachment_review"}
                                  for r in outcomes),
        "new_grid_documents": len(grids),
        "sheet_recoveries": sum("explicit_sheet_review" in r["qa_flags"] for r in grids),
        "sheet_rows": sum(r["records"] for r in grids if "explicit_sheet_review" in r["qa_flags"]),
        "header_recoveries": sum("explicit_header_review" in r["qa_flags"] for r in grids),
        "header_rows": sum(r["records"] for r in grids if "explicit_header_review" in r["qa_flags"]),
        "new_grid_v2_documents": sum(bool(r.get("grid_v2_layout")) for r in grids),
        "new_grid_v2_rows": sum(r["records"] for r in grids if r.get("grid_v2_layout")),
        "new_grid_candidates": sum(r["records"] for r in grids),
        "new_grid_held_rows": sum(r["held_grid_rows"] for r in grids),
        "new_grid_partial_documents": sum("incomplete_physical_coverage" in r["qa_flags"] for r in grids),
        "code_revision": args.code_revision,
        "new_attempts": attempts.total(),
        "current_check_files": files["current_check"],
        "current_check_attempts": attempts["current_check"],
        "historical_files": files["historical"],
        "historical_attempts": attempts["historical"],
        "attempted_authorities": len(attempted),
        "fresh_quarantines": sum(r["status"] == "quarantined" and bool(r.get("private_readback"))
                                 for r in outcomes),
        "reused_quarantines": sum(r["status"] == "reused_candidate_quarantine" for r in outcomes),
        "unverified_attempts": sum(r["status"] == "quarantined" and not r.get("private_readback")
                                   for r in outcomes),
        "schema_version": 1, "run_at": datetime.now(timezone.utc).isoformat(),
        "shard": args.shard, "shards": args.shards, "candidate_files": len(jobs),
        "extracted": sum(r["status"] == "extracted_candidate_for_review" for r in outcomes),
        "reused": sum(r["status"] == "reused_candidate_extraction" for r in outcomes),
        "quarantined": sum(r["status"] in {"quarantined", "reused_candidate_quarantine"}
                           for r in outcomes),
        "blocked": sum(r["status"] == "blocked" for r in outcomes),
        "deferred": len(deferred), "deferred_reasons": dict(
            sorted(Counter(x["reason"] for x in deferred).items())),
        "private_readback_verified": sum(bool(r.get("private_readback")) for r in outcomes),
        "source_quality_flags": sum(bool(r.get("qa_flags")) for r in outcomes),
        "publications": 0,
        "outcomes": outcomes, "deferred_candidates": deferred,
    }
    failed_receipt = False
    if store is not None:
        try:
            persist_operational_report(store, report)
        except Exception:
            failed_receipt = True
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    args.public_report.parent.mkdir(parents=True, exist_ok=True)
    args.public_report.write_text(json.dumps(_public(report), sort_keys=True, indent=2) + "\n")
    from .transform_triage import summary
    triage = summary(outcomes, lane="unbound", report_verified=not failed_receipt if store is not None else None)
    print("transform_triage", json.dumps(triage, sort_keys=True))
    print(json.dumps(_public(report), sort_keys=True))
    # Candidate parser incompatibilities should be visible failures but cannot
    # ever prevent another shard from collecting or parsing approved sources.
    return int(blocked or failed_receipt or report["quarantined"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
