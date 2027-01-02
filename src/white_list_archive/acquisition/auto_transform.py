"""Automatically interpret archived, reviewed White List source captures.

This is a *private interpretation* worker. It never discovers, fetches a live
source URL, approves an edition, updates a publication config or deploys Pages.
A changed document has an unknown administrative reference date until reviewed.
"""
from __future__ import annotations

from white_list_archive.semantic.fiscal_audit import measure as fiscal_counts

import argparse
from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import tempfile
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

from .transform_resilience import with_bounded_retry, quarantine_age

_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_MAX_BYTES = 100_000_000


def _capture_timestamp_utc(value: Any) -> datetime | None:
    """Parse a timezone-aware capture instant, never an edition/reference date.

    Lexically sorting ISO strings with different offsets can select an older
    document as the latest archive capture. Naive or malformed times must not
    participate in trusted robot-state selection.
    """
    if not isinstance(value, str):
        return None
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if instant.tzinfo is None or instant.utcoffset() is None:
        return None
    return instant.astimezone(timezone.utc)


class EditionReviewRequired(RuntimeError):
    """The reviewed parser cannot accept an unknown new administrative edition."""


@contextmanager
def private_connection(dsn: str):
    """Verify the actual libpq client TLS hop, never the provider's backend hop."""
    import psycopg

    with psycopg.connect(dsn, connect_timeout=30) as conn:
        if not conn.pgconn.ssl_in_use:
            raise RuntimeError("Private ingestion requires a TLS connection")
        # PQsslInUse describes this actual client session, not pg_stat_ssl
        # behind a provider proxy. Psycopg does not expose PQsslAttribute; do
        # not invent protocol/cipher attestation or return connection userinfo.
        yield conn


def persist_operational_report(store: Any, report: dict) -> None:
    """Retain bounded private diagnostics with conditional write and exact readback.

    No exception messages or original/parsed rows are collected in this report.
    Every attempt is separate; prior failures and QA flags are never overwritten.
    """
    body = json.dumps(report, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(body) > 2_000_000:
        raise ValueError("Private operational report exceeds its bound")
    key = f"operations/v1/transform/{uuid4()}.json"
    store.client.put_object(Bucket=store.config.bucket, Key=key, Body=body,
                            ContentType="application/json", IfNoneMatch="*")
    response = store.client.get_object(Bucket=store.config.bucket, Key=key)
    stream = response["Body"]
    try:
        actual = stream.read(len(body) + 1)
    finally:
        stream.close()
    if actual != body:
        raise RuntimeError("Private operational report failed exact readback")


def _resource_urls(cfg: dict) -> dict[str, str]:
    if cfg.get("resources") is None:
        return {"primary": cfg["resource_url"]}
    resources = cfg["resources"]
    if not isinstance(resources, dict) or not resources:
        raise ValueError("Reviewed source bundle has no labelled resources")
    return {label: resource["resource_url"] for label, resource in resources.items()}


def select_reviewed_jobs(
    state: dict[str, Any],
    config: dict[str, Any],
    *,
    shard: int = 0,
    shards: int = 1,
    approved_only: bool = False,
    include_unchanged: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Select complete latest *captured* inputs, never discover by filename.

    Robot/check metadata is only a candidate index: both private-store objects
    are independently read and verified before a parser sees source bytes.
    Read-only population review may request unchanged latest inputs as well.
    ``approved_only`` still restricts selection to the exact approved hashes.
    """
    if shards < 1 or not 0 <= shard < shards:
        raise ValueError("Invalid shard")
    if state.get("schema_version") != 1 or not isinstance(state.get("robots"), dict):
        raise ValueError("Unsupported robot-state shape")
    sources = config.get("sources")
    if not isinstance(sources, list):
        raise ValueError("Invalid reviewed-source configuration")
    jobs, deferred = [], []
    keys = set()
    for cfg in sources:
        key = cfg.get("source_key")
        if not isinstance(key, str) or key in keys:
            raise ValueError("Missing or duplicate reviewed source key")
        keys.add(key)
        authority_key = cfg.get("authority_key")
        if not isinstance(authority_key, str):
            raise ValueError("Reviewed source has no authority key")
        # All resources of one authority stay together; do not split bundles.
        if int(hashlib.sha256(authority_key.encode()).hexdigest(), 16) % shards != shard:
            continue
        robot = state["robots"].get(authority_key, {})
        if not robot.get("population_mapping_reviewed"):
            deferred.append({"source_key": key, "reason": "unreviewed_authority"})
            continue
        resources = robot.get("resources", {})
        if not isinstance(resources, dict):
            deferred.append({"source_key": key, "reason": "invalid_robot_resources"})
            continue
        captures = {}
        for label, url in _resource_urls(cfg).items():
            item = resources.get(url, {})
            history = item.get("capture_history", []) if isinstance(item, dict) else []
            eligible = [
                h for h in history
                if isinstance(h, dict) and h.get("source_key") == key
                and isinstance(h.get("capture_id"), str)
                and isinstance(h.get("sha256"), str)
                and _HEX64.fullmatch(h["sha256"])
                and _capture_timestamp_utc(h.get("captured_at")) is not None
                and isinstance(h.get("byte_size"), int)
                and 0 < h["byte_size"] <= _MAX_BYTES
            ]
            if approved_only:
                expected = (cfg.get("sha256") if cfg.get("resources") is None
                            else cfg["resources"][label].get("sha256"))
                eligible = [h for h in eligible if h["sha256"] == expected]
            if not eligible:
                deferred.append({"source_key": key, "reason": "missing_verified_capture"})
                captures = {}
                break
            captures[label] = {
                "url": url,
                "state": max(eligible, key=lambda h: (_capture_timestamp_utc(h["captured_at"]), h["capture_id"])),
            }
        if not captures:
            continue
        if cfg.get("resources") is None:
            changed = captures["primary"]["state"]["sha256"] != cfg.get("sha256")
        else:
            changed = any(
                captures[label]["state"]["sha256"] != cfg["resources"][label].get("sha256")
                for label in captures
            )
        if changed or approved_only or include_unchanged:
            jobs.append({"source_key": key, "config": cfg, "captures": captures})
    return jobs, deferred


def _parse_config(job: dict[str, Any]) -> dict[str, Any]:
    """Never reuse the approved edition date for newly changed source bytes."""
    cfg = deepcopy(job["config"])
    captures = job["captures"]
    approved = (
        set(captures) == set(_resource_urls(cfg)) and all(
            part["state"]["sha256"] == (
                cfg.get("sha256") if cfg.get("resources") is None
                else cfg["resources"][label].get("sha256")
            ) for label, part in captures.items()
        )
    )
    if cfg.get("resources") is None:
        cfg["sha256"] = captures["primary"]["state"]["sha256"]
    else:
        for label, part in captures.items():
            cfg["resources"][label]["sha256"] = part["state"]["sha256"]
        # The established bundle digest is over labelled hashes in sorted order.
        hashes = {label: part["state"]["sha256"] for label, part in captures.items()}
        cfg["sha256"] = "bundle:" + hashlib.sha256(
            "".join(hashes[label] for label in sorted(hashes)).encode("ascii")
        ).hexdigest()
    if not approved:
        cfg["reference_date"] = ""  # Changed bytes have no reviewed edition date.
    return cfg


def _verified_capture(store: Any, entry: dict[str, Any]):
    """Reconstruct a receipt from *read-back* immutable catalogue bytes.

    Never treat the Git robot-state as an authority for provenance or storage.
    Legacy catalogue entries without their original manifest fail closed.
    """
    from white_list_archive.storage.capture_catalogue import (
        CaptureCatalogue, capture_record_key,
    )
    from white_list_archive.storage.evidence import freeze_capture_manifest, object_key

    state = entry["state"]
    source_key = state["source_key"]
    capture_id = state["capture_id"]
    catalogue = CaptureCatalogue(store)
    key = capture_record_key({"source_key": source_key, "capture_id": capture_id})
    body, record = catalogue._read_record(key)
    raw_manifest = record.get("capture_manifest")
    if not isinstance(raw_manifest, dict):
        raise ValueError("Legacy capture lacks a complete immutable manifest")
    manifest = freeze_capture_manifest(raw_manifest)
    if (manifest.get("capture_id") != capture_id
            or manifest.get("source_key") != source_key
            or manifest.get("resource_url") != entry["url"]
            or manifest["sha256"] != state["sha256"]
            or manifest["byte_size"] != state["byte_size"]):
        raise ValueError("Robot-state and immutable capture metadata disagree")
    receipt = {
        "schema_version": 1,
        "capture_id": capture_id,
        "source_key": source_key,
        "sha256": manifest["sha256"],
        "byte_size": manifest["byte_size"],
        "catalogue_key": key,
        "catalogue_record_sha256": hashlib.sha256(body).hexdigest(),
        "created": False,
        "content_object_key": object_key(manifest),
    }
    catalogue.verify_receipt(manifest, receipt)
    data = store.read_verified(manifest)
    if len(data) != manifest["byte_size"] or hashlib.sha256(data).hexdigest() != manifest["sha256"]:
        raise ValueError("Archived source failed independent byte integrity check")
    return manifest, receipt, data


def _parser_revision(batch: Any, parser_name: str) -> str:
    revisions = {
        (r.get("parser_name"), str(r.get("parser_version") or ""))
        for r in batch.records
    }
    if len(revisions) == 1:
        name, version = next(iter(revisions))
        if name == parser_name and version:
            return f"{name}@{version}"
    if parser_name == "cosenza_combined_v2":
        from white_list_archive.publishing.public_national_registry import COSENZA_PARSER_VERSION
        return f"{parser_name}@{COSENZA_PARSER_VERSION}"
    raise ValueError("Parser output lacks consistent versioned lineage")


def _reuse_existing_snapshot(
    conn: Any,
    *,
    parser_name: str,
    code_revision: str,
    configuration_hash: str,
    capture_inputs: list[dict[str, str]],
    input_hashes: dict[str, str],
) -> str | bool:
    """Link repeated capture/checks to existing verified interpretation inputs.

    Idempotence must use complete labelled *byte* identities, not capture ids.
    Otherwise every daily unchanged check would needlessly rerun a large parser.
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT pr.parse_run_id, jsonb_object_agg(i.input_label, co.sha256), pa.software_version
            FROM source.parse_run pr
            JOIN provenance.processing_activity pa
              ON pa.processing_activity_id = pr.processing_activity_id
            JOIN source.parse_snapshot ps ON ps.parse_run_id = pr.parse_run_id
            JOIN source.parse_run_input i ON i.parse_run_id = pr.parse_run_id
            JOIN source.content_object co ON co.content_object_id = i.content_object_id
            WHERE pa.software_name = %s
              AND pa.configuration_hash = %s
              AND pr.status_code = 'succeeded'
            GROUP BY pr.parse_run_id, pa.software_version, pa.started_at
            ORDER BY pa.started_at, pr.parse_run_id
            """,
            (parser_name, configuration_hash),
        )
        from .interpretation_code import equivalent_revision
        matches = [
            parse_run_id
            for parse_run_id, members, version in cur.fetchall()
            if members == input_hashes
            and isinstance(version, str) and "+git." in version
            and equivalent_revision(version.rsplit("+git.", 1)[1], code_revision)
        ]
        if not matches:
            return False
        # Historical commit-driven copies are retained. Reuse only when every
        # matching interpretation is intact and agrees on its COMPLETE output.
        from white_list_archive.persistence.parse_snapshot import snapshot_sha256
        digests = set()
        for records, diagnostics in verified_snapshot_groups(conn, matches):
            digests.add(snapshot_sha256(records, diagnostics))
        if len(digests) != 1:
            raise ValueError("Multiple interpretation outputs conflict for equivalent code and inputs")
        for row in capture_inputs:
            cur.execute(
                """
                INSERT INTO source.capture_parse_run(capture_id, parse_run_id, input_label)
                VALUES (%s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (row["capture_id"], matches[0], row["label"]),
            )
    return str(matches[0])


def _quality_flags(cfg: dict[str, Any], records: list[dict], diagnostics: dict) -> list[str]:
    """Screen for evidence-quality drift, without granting publication approval."""
    flags: list[str] = []
    count = len(records)
    expected = cfg.get("expected_source_rows")
    if expected is not None and count != int(expected):
        flags.append("source_row_count_changed")
    expected_sectors = cfg.get("expected_sector_rows")
    if expected_sectors is not None and diagnostics.get("sector_rows") != int(expected_sectors):
        flags.append("source_sector_count_changed")
    if diagnostics.get("held"):
        flags.append("physical_rows_held")
    if diagnostics.get("dropped_date_rows", 0):
        flags.append("source_date_rows_dropped")
    if any(not isinstance(record, dict) for record in records):
        flags.append("invalid_parser_record")
    if any(
        isinstance(record, dict) and (
            not isinstance(record.get("source_status"), str) or
            not record["source_status"].strip()
        )
        for record in records
    ):
        flags.append("missing_source_status")
    return flags


def _check_capture_relational_readback(conn: Any, capture_id: str, sha256: str) -> None:
    """Verify the committed durable capture in a distinct read-only transaction."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT o.sha256, o.storage_status_code
            FROM source.source_capture c
            JOIN source.content_object o ON o.content_object_id=c.content_object_id
            WHERE c.capture_id=%s
            """,
            (capture_id,),
        )
        row = cur.fetchone()
    if row != (sha256, "durable"):
        raise RuntimeError("Relational capture readback does not match verified archive bytes")


def _check_committed_inputs(conn: Any, parse_run_id: str, source_key: str, manifests: dict) -> None:
    """Verify every labelled capture link, not just independently valid endpoints."""
    from white_list_archive.persistence.capture_manifest import _parse_captured_at

    ids = [m["capture_id"] for m in manifests.values()]
    if (not ids or len(ids) != len(set(ids)) or
            any(m["source_key"] != source_key for m in manifests.values())):
        raise RuntimeError("Invalid expected capture graph")
    # Earlier checks of the same original may also link to this interpretation.
    # Restrict only the link side to this attempt. Keep every input, including
    # an unexpected label or an input missing its current link, in the result.
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT i.input_label, cp.capture_id::text, s.series_code, r.canonical_locator,
                   c.captured_at, o.sha256, o.file_size, o.storage_status_code
            FROM source.parse_run_input i
            LEFT JOIN source.capture_parse_run cp
              ON cp.parse_run_id=i.parse_run_id AND cp.input_label=i.input_label
             AND cp.capture_id=ANY(%s::uuid[])
            LEFT JOIN source.source_capture c
              ON c.capture_id=cp.capture_id AND c.content_object_id=i.content_object_id
            LEFT JOIN source.source_series s ON s.series_id=c.series_id
            LEFT JOIN source.source_resource r ON r.resource_id=c.resource_id
            LEFT JOIN source.content_object o ON o.content_object_id=c.content_object_id
            WHERE i.parse_run_id=%s
            """, (ids, parse_run_id),
        )
        actual = cur.fetchall()
    expected = {(label, m["capture_id"], source_key, m["resource_url"],
                 _parse_captured_at(m["captured_at"]), m["sha256"], m["byte_size"], "durable")
                for label, m in manifests.items()}
    if len(actual) != len(expected) or set(actual) != expected:
        raise RuntimeError("Committed capture and labelled interpretation input disagree")


def _check_snapshot_relational_readback(
    conn: Any, *, parse_run_id: str, digest: str, record_count: int,
) -> None:
    """Read back an independently committed parse snapshot before reporting success."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT snapshot_sha256, record_count
            FROM source.parse_snapshot
            WHERE parse_run_id=%s
            """,
            (parse_run_id,),
        )
        row = cur.fetchone()
    if row != (digest, record_count):
        raise RuntimeError("Relational parse snapshot readback failed")


def read_snapshot_verified(conn: Any, parse_run_id: str) -> tuple[list, dict]:
    """Rehash actual committed observations, including on interpretation reuse."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT snapshot_sha256, record_count, records_json, diagnostics_json "
            "FROM source.parse_snapshot WHERE parse_run_id=%s", (parse_run_id,),
        )
        row = cur.fetchone()
    if row is None:
        raise RuntimeError("Committed snapshot is missing")
    return _verified_payload(*row)


def _verified_payload(digest: str, count: int, records: list, diagnostics: dict) -> tuple[list, dict]:
    from white_list_archive.persistence.parse_snapshot import snapshot_digest_matches

    if len(records) != count or not snapshot_digest_matches(records, diagnostics, digest):
        raise RuntimeError("Committed snapshot content integrity failed")
    return records, diagnostics


def verified_snapshot_groups(
    conn: Any, parse_run_ids: list, *, counters: dict[str, int] | None = None,
) -> Iterator[tuple[list, dict]]:
    """Check all identities, transferring each byte-identical result once per batch.

    Callers exhaust the iterator before accepting any link or verification.
    Never group by a stored digest alone. JSONB equality also merges e.g. 1
    and 1.0, whose canonical Python snapshot digests differ. Compare the exact
    text representation of *both* columns with bytewise C collation instead.
    No result survives this connection or substitutes for post-commit readback.
    """
    identities = [str(identity) for identity in parse_run_ids]
    if len(set(identities)) != len(identities):
        raise RuntimeError("Duplicate requested snapshot identity")
    # Keep memory and sort work local to a small group of same-input revisions.
    for offset in range(0, len(identities), 8):
        batch = identities[offset:offset + 8]
        if len(batch) == 1:
            yield read_snapshot_verified(conn, batch[0])
            continue
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT array_agg(parse_run_id::text), snapshot_sha256 COLLATE "C", record_count,
                       records_json::text COLLATE "C", diagnostics_json::text COLLATE "C"
                FROM source.parse_snapshot
                WHERE parse_run_id = ANY(%s::uuid[])
                GROUP BY 2, 3, 4, 5
                """, (batch,),
            )
            groups = cur.fetchall()
        if sorted(run_id for group in groups for run_id in group[0]) != sorted(batch):
            raise RuntimeError("Missing or unexpected committed snapshot identity")
        for members, digest, count, records, diagnostics in groups:
            verified = _verified_payload(digest, count, json.loads(records), json.loads(diagnostics))
            if counters is not None and len(members) > 1:
                extra = len(members) - 1
                counters["identical_copies_verified"] += extra
                counters["duplicate_json_bytes_avoided"] += extra * (
                    len(records.encode("utf-8")) + len(diagnostics.encode("utf-8")))
            yield verified


def _require_edition_review(path: Path, parser_name: str, progress: dict[str, Any]) -> None:
    """Inspect archived structure without changing the edition approval gate."""
    from white_list_archive.acquisition.quarantine_structure import inspect_quarantined_structure
    progress["structural_inspection"] = inspect_quarantined_structure(path, parser_name)
    raise EditionReviewRequired("Unknown edition requires explicit parser compatibility review")


def parse_verified(paths, job, cfg, progress, registry):
    progress["stage"] = "parser_compatibility"
    if cfg["parser"] in {"lodi_listed", "lodi_applicants", "milano_combined"}:
        from white_list_archive.parsers import reviewed_mutable
        if not reviewed_mutable.eligible(cfg):
            _require_edition_review(paths["primary"], cfg["parser"], progress)
        progress["stage"] = "parsing"
        return reviewed_mutable.parse(paths["primary"], cfg)
    progress["stage"] = "parsing"
    source_input = paths["primary"] if job["config"].get("resources") is None else paths
    batch = registry._parse_source(source_input, cfg)
    if not isinstance(batch.records, list) or not batch.records:
        raise ValueError("Parser returned no source observations")
    return batch


def transform_one(
    job: dict[str, Any],
    *,
    store: Any,
    dsn: str,
    archive_only: bool = False,
    code_revision: str,
    authority_registry: Path,
    series_registry: Path,
    progress: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist capture provenance, then parser observations in separate transactions."""
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.publishing.frozen_release import configuration_sha256
    from white_list_archive.storage.evidence import object_key

    if (not archive_only and not dsn) or _HEX40.fullmatch(code_revision) is None:
        raise ValueError("Private database and exact source code revision are required")
    progress = progress if progress is not None else {}
    cfg = _parse_config(job)
    captures = job["captures"]
    progress["stage"] = "archive_integrity"
    with tempfile.TemporaryDirectory(prefix="white-list-private-transform-") as temp:
        directory = Path(temp)
        verified = {}
        paths = {}
        # Require every member before registering/parsing any part of the bundle.
        for label in sorted(captures):
            manifest, receipt, data = _verified_capture(store, captures[label])
            suffix = Path(urlsplit(captures[label]["url"]).path).suffix.lower()
            if not re.fullmatch(r"\.[a-z0-9]{1,6}", suffix):
                suffix = ".bin"
            path = directory / f"source-{label}{suffix}"
            path.write_bytes(data)
            verified[label] = (manifest, receipt)
            paths[label] = path

        if archive_only:
            from white_list_archive.storage.private_observations import save_snapshot
            batch = parse_verified(paths, job, cfg, progress, registry)
            progress["stage"] = "snapshot_persistence"
            payload = {
                "schema_version": 1, "source_key": job["source_key"],
                "configuration": cfg, "code_revision": code_revision,
                "parser_revision": _parser_revision(batch, cfg["parser"]),
                "inputs": {k: {"capture_id": m["capture_id"], "sha256": m["sha256"],
                               "catalogue_digest": r["catalogue_record_sha256"]}
                           for k, (m, r) in verified.items()},
                "records": batch.records, "diagnostics": batch.diagnostics,
                "publication_approved": False,
            }
            digest = save_snapshot(store, payload)
            return dict(source_key=job["source_key"], status="parsed_private_review_required",
                        held_rows=len(batch.diagnostics.get("held", []))
                        if isinstance(batch.diagnostics.get("held"), list) else 0,
                        records=len(batch.records), fiscal_audit=fiscal_counts(batch.records),
                        qa_flags=_quality_flags(job["config"], batch.records, batch.diagnostics),
                        archive_readback="verified", snapshot_sha256=digest, publication_approved=False)

        from white_list_archive.acquisition.archive_first import ArchivedCapture
        from white_list_archive.persistence.archived_capture import persist_archived_capture
        from white_list_archive.persistence.parse_snapshot import persist_parse_snapshot
        from white_list_archive.persistence.source_series_registration import ensure_registered_source_series
        for label in sorted(verified):
            manifest, receipt = verified[label]
            content_receipt = {
                "sha256": manifest["sha256"],
                "byte_size": manifest["byte_size"],
                "content_type": manifest["content_type"],
                "storage_uri": (
                    f"{store.config.endpoint.rstrip('/')}/{store.config.bucket}/{object_key(manifest)}"
                ),
            }
            archived = ArchivedCapture(
                path=paths[label],
                manifest=manifest,
                content_receipt=content_receipt,
                catalogue_receipt=receipt,
            )
            progress["stage"] = "capture_persistence"
            with private_connection(dsn) as conn:
                ensure_registered_source_series(
                    conn,
                    source_key=job["source_key"],
                    authority_csv=authority_registry,
                    series_csv=series_registry,
                    expected_authority_key=job["config"]["authority_key"] or "",
                )
                persist_archived_capture(conn, archived, store)
                conn.commit()
            # A receipt or in-transaction INSERT alone is not production persistence.
            progress["stage"] = "capture_readback"
            with private_connection(dsn) as readback:
                _check_capture_relational_readback(
                    readback, manifest["capture_id"], manifest["sha256"],
                )

        capture_inputs = [
            {"label": label, "capture_id": verified[label][0]["capture_id"]}
            for label in sorted(verified)
        ]
        manifests = {label: item[0] for label, item in verified.items()}
        configuration_hash = configuration_sha256(cfg)
        progress["stage"] = "snapshot_reuse"
        with private_connection(dsn) as conn:
            reused = _reuse_existing_snapshot(
                conn,
                parser_name=cfg["parser"],
                code_revision=code_revision,
                configuration_hash=configuration_hash,
                capture_inputs=capture_inputs,
                input_hashes={label: verified[label][0]["sha256"] for label in verified},
            )
            conn.commit()
        if reused:
            progress["stage"] = "snapshot_readback"
            with private_connection(dsn) as conn:
                _check_committed_inputs(conn, reused, job["source_key"], manifests)
                records, diagnostics = read_snapshot_verified(conn, reused)
            return {
                "source_key": job["source_key"],
                "status": "reused_private_interpretation",
                "records": len(records),
                "fiscal_audit": fiscal_counts(records),
                "qa_flags": _quality_flags(job["config"], records, diagnostics),
                "database_readback": "verified",
                "database_tls_verified": True,
                "publication_approved": False,
            }

        started_at = datetime.now(timezone.utc)
        batch = parse_verified(paths, job, cfg, progress, registry)
        completed_at = datetime.now(timezone.utc)
        version = _parser_revision(batch, cfg["parser"])
        progress["stage"] = "snapshot_persistence"
        with private_connection(dsn) as conn:
            result = persist_parse_snapshot(
                conn,
                capture_inputs=capture_inputs,
                parser_name=cfg["parser"],
                parser_revision=version,
                code_revision=code_revision,
                configuration_hash=configuration_hash,
                started_at=started_at,
                completed_at=completed_at,
                records=batch.records,
                diagnostics=batch.diagnostics,
            )
            conn.commit()
        progress["stage"] = "snapshot_readback"
        with private_connection(dsn) as readback:
            _check_snapshot_relational_readback(
                readback,
                parse_run_id=result["parse_run_id"],
                digest=result["snapshot_sha256"],
                record_count=result["record_count"],
            )
            _check_committed_inputs(readback, result["parse_run_id"], job["source_key"], manifests)
            read_snapshot_verified(readback, result["parse_run_id"])
        return {
            "source_key": job["source_key"],
            "status": "parsed_private_review_required",
            "records": len(batch.records),
            "fiscal_audit": fiscal_counts(batch.records),
            "qa_flags": _quality_flags(job["config"], batch.records, batch.diagnostics),
            "database_readback": "verified",
            "database_tls_verified": True,
            "publication_approved": False,
        }


def public_operational_summary(report: dict[str, Any]) -> dict[str, Any]:
    """Closed public artifact: totals only, never source identities or private rows."""
    allowed = (
        "schema_version", "run_at", "shard", "shards", "changed_sources",
        "transformed", "reused", "quarantined", "blocked", "deferred",
        "database_verified", "source_quality_flags", "publications",
    )
    result = {name: report[name] for name in allowed}
    verified = report.get("archive_verified", 0)
    if type(verified) is not int or not 0 <= verified <= report["transformed"]:
        raise ValueError("Invalid archive readback total")
    result["archive_verified"] = verified
    result["database_tls_verified"] = bool(report.get("database_tls_verified", False))
    result["private_report_verified"] = bool(report.get("private_report_verified", False))
    if result["publications"] != 0:
        raise ValueError("The private transformer must never publish data")
    return result


def quarantine_console_summary(outcomes: list[dict], *, report_persistence_failed: bool = False) -> dict:
    """Return fixed aggregate receipt evidence; incomplete ages remain unknown."""
    quarantines = [row for row in outcomes if row.get("status") == "quarantined"]
    ages = []
    for row in quarantines:
        receipt = row.get("quarantine_age")
        if not isinstance(receipt, dict) or receipt.get("verified") is not True:
            continue
        age = receipt.get("age_seconds")
        # bool is an int subclass but is not evidence of elapsed seconds.
        if type(age) is int and age >= 0:
            ages.append(age)
    expected = len(quarantines)
    return {
        "quarantine_receipts_verified": len(ages),
        "quarantine_receipts_expected": expected,
        "tracker_age_max_seconds": max(ages) if ages and len(ages) == expected else None,
        "diagnostic_failures": expected - len(ages) + int(report_persistence_failed),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-only", action="store_true")
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--source-config", required=True, type=Path)
    parser.add_argument("--authority-registry", type=Path, default=Path("data/source_registry/territorial_authorities.csv"))
    parser.add_argument("--series-registry", type=Path, default=Path("data/source_registry/source_series_inventory.csv"))
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--shards", type=int, default=1)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--public-report", type=Path)
    parser.add_argument("--code-revision", required=True)
    args = parser.parse_args(argv)

    state = json.loads(args.state.read_text(encoding="utf-8"))
    config = json.loads(args.source_config.read_text(encoding="utf-8"))
    jobs, deferred = select_reviewed_jobs(state, config, shard=args.shard, shards=args.shards)
    import os
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    dsn = "" if args.archive_only else os.environ.get("EVIDENCE_DATABASE_URL", "")
    if _HEX40.fullmatch(args.code_revision) is None:
        raise SystemExit("An exact checked-out Git revision is required")
    blocker = "private_database_writer_unavailable" if jobs and not dsn and not args.archive_only else None
    store = None
    if jobs and blocker is None:
        try:
            store_config = StoreConfig.from_env()
        except ValueError:
            blocker = "private_archive_configuration_unavailable"
        else:
            store = EvidenceStore(client_for(store_config), store_config)

    outcomes = []
    for job in jobs:
        if blocker:
            # Retain a report even if a global prerequisite is missing. Missing
            # credentials are never treated as an empty, successful acquisition.
            outcomes.append({
                "source_key": job["source_key"],
                "status": "blocked",
                "reason": blocker,
            })
            continue
        progress = {"stage": "preflight"}
        try:
            outcomes.append(with_bounded_retry(lambda: transform_one(
                job, store=store, dsn=dsn, archive_only=args.archive_only,
                code_revision=args.code_revision,
                authority_registry=args.authority_registry,
                series_registry=args.series_registry, progress=progress,
            ), progress))
        except Exception as exc:
            # Provider/parser exceptions can contain row-level or private coordinates.
            # Retain only a bounded error *class*, never its message.
            outcomes.append({
                "source_key": job["source_key"],
                "status": "quarantined",
                "error_type": type(exc).__name__,
                "attempts": progress.get("attempts", 1),
                "stage": progress["stage"],
                "reason": ("edition_bound_parser_requires_review"
                           if isinstance(exc, EditionReviewRequired) else "stage_failed"),
                **({"structural_inspection": progress["structural_inspection"]}
                   if isinstance(exc, EditionReviewRequired)
                   and "structural_inspection" in progress else {}),
            })
    ageing_failure = False
    for job, outcome in zip(jobs, outcomes):
        if outcome["status"] == "quarantined" and store is not None:
            try:
                outcome["quarantine_age"] = quarantine_age(store, job, outcome)
            except Exception:
                outcome["quarantine_age"] = {"verified": False}
                ageing_failure = True
        outcome["capture_inputs"] = {
            label: {"capture_id": part["state"]["capture_id"],
                    "sha256": part["state"]["sha256"]}
            for label, part in job["captures"].items()
        }
    report = {
        "schema_version": 1,
        "run_at": datetime.now(timezone.utc).isoformat(),
        "shard": args.shard,
        "shards": args.shards,
        "changed_sources": len(jobs),
        "transformed": sum(row["status"] == "parsed_private_review_required" for row in outcomes),
        "reused": sum(row["status"] == "reused_private_interpretation" for row in outcomes),
        "quarantined": sum(row["status"] == "quarantined" for row in outcomes),
        "blocked": sum(row["status"] == "blocked" for row in outcomes),
        "deferred": len(deferred),
        "outcomes": outcomes,
        "code_revision": args.code_revision,
        "database_tls_verified": any(row.get("database_tls_verified") for row in outcomes),
        "private_report_verified": False,
        "deferred_reasons": {
            name: sum(row["reason"] == name for row in deferred)
            for name in sorted({row["reason"] for row in deferred})
        },
        "publications": 0,
        "source_quality_flags": sum(bool(row.get("qa_flags")) for row in outcomes),
        "archive_verified": sum(row.get("archive_readback") == "verified" for row in outcomes),
        "database_verified": sum(row.get("database_readback") == "verified" for row in outcomes),
    }
    report_failure = ageing_failure
    report_persistence_failed = False
    if store is not None:
        try:
            # Persist the verification claim only after successful exact readback.
            persist_operational_report(store, report)
            report["private_report_verified"] = True
        except Exception:
            # Never print a provider exception: it can contain private coordinates.
            report_failure = True
            report_persistence_failed = True
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    if args.public_report:
        # Only this closed aggregate summary is allowed as an Actions artifact.
        args.public_report.parent.mkdir(parents=True, exist_ok=True)
        args.public_report.write_text(
            json.dumps(public_operational_summary(report), sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
    from .transform_triage import summary
    triage = summary(outcomes, lane="bound_archive" if args.archive_only else "bound_sql",
                     report_verified=report["private_report_verified"] if store is not None else None)
    print("transform_triage", json.dumps(triage, sort_keys=True))
    print(json.dumps({
        **quarantine_console_summary(outcomes, report_persistence_failed=report_persistence_failed),
        "changed_sources": report["changed_sources"],
        "archive_verified": report["archive_verified"],
        "transformed_private": report["transformed"],
        "reused": report["reused"],
        "quarantined": report["quarantined"],
        "deferred": report["deferred"],
        "publications": 0,
        "source_quality_flags": report["source_quality_flags"],
        "database_verified": report["database_verified"],
        "database_tls_verified": report["database_tls_verified"],
        "private_report_verified": report["private_report_verified"],
    }, sort_keys=True))
    return 1 if report_failure or report["quarantined"] or report["blocked"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
