"""Private, transactionally verified publication proofs, independent of hosted SQL.

The caller supplies the bounded registry from a verified frozen replay and has
already retained the exact private manifest. Only the original archive, the
manifest and immutable digest receipts survive the job. A successful receipt
attests to a local commit and its readback, never to an external database write,
privacy clearance, publication approval or live deployment.
"""
from __future__ import annotations

from collections import Counter
from contextlib import closing
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

from white_list_archive.publishing.public_contract import validate_registry
from white_list_archive.publishing.publication_handoff import _digest, _groups, records_digest
from white_list_archive.storage.capture_catalogue import CaptureCatalogue

_PREFIX = "operations/v1/reviewed-replay"
_LIMIT = 2_000_000
_SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE snapshot (
    source TEXT PRIMARY KEY NOT NULL, binding_sha TEXT NOT NULL, observations BLOB NOT NULL,
    records_sha TEXT NOT NULL, row_count INTEGER NOT NULL CHECK (row_count > 0)
);
CREATE TABLE capture (
    id TEXT PRIMARY KEY NOT NULL, source TEXT NOT NULL REFERENCES snapshot(source),
    provenance BLOB NOT NULL, catalogue_sha TEXT NOT NULL, UNIQUE (source, id)
);
CREATE TABLE input (
    source TEXT NOT NULL REFERENCES snapshot(source), label TEXT NOT NULL,
    capture_id TEXT NOT NULL UNIQUE, PRIMARY KEY (source, label),
    FOREIGN KEY (source, capture_id) REFERENCES capture(source, id)
);
"""


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode()


def _read(store, key):
    stream = store.client.get_object(Bucket=store.config.bucket, Key=key)["Body"]
    try:
        body = stream.read(_LIMIT + 1)
    finally:
        stream.close()
    if len(body) > _LIMIT:
        raise ValueError("Oversized private review proof")
    return body


def _create(store, key, body):
    if len(body) > _LIMIT:
        raise ValueError("Oversized private review proof")
    try:
        store.client.put_object(Bucket=store.config.bucket, Key=key, Body=body,
                                ContentType="application/json", IfNoneMatch="*")
    except Exception as exc:
        code = str(getattr(exc, "response", {}).get("Error", {}).get("Code"))
        if code not in {"PreconditionFailed", "412", "ObjectLockedByBucketPolicy", "10069"}:
            raise


def _identity(request, manifest):
    # Only the clock of the replay itself is immaterial. Capture times, IDs,
    # code revision, release name and the entire reviewed request remain pinned.
    return _digest([request, {k: v for k, v in manifest.items() if k != "created_at"}])


def _index(request, manifest):
    return f"{_PREFIX}/outbox/by-input/{_identity(request, manifest)}.json"


def _proof(request, manifest, store):
    pointer = _read(store, _index(request, manifest))
    digest = json.loads(pointer)["manifest_sha256"]
    if not re.fullmatch("[a-f0-9]{64}", digest) or pointer != _encode({"manifest_sha256": digest}):
        raise ValueError("Invalid archive review pointer")
    raw = _read(store, f"{_PREFIX}/manifests/{digest}.json")
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Private manifest failed independent readback")
    original = json.loads(raw)
    from white_list_archive.publishing.frozen_release import validate_release_manifest
    validate_release_manifest(original, request["config"])
    if _identity(request, manifest) != _identity(request, original):
        raise ValueError("Conflicting private review manifest")
    proof = dict(schema_version=1, kind="local_publication_snapshot", database_promoted=False,
                 publication_approved=False, request_sha256=_digest(request), manifest_sha256=digest,
                 sources={s["source_key"]: {
                     "binding_sha256": _digest(s),
                     "records_sha256": request["changes"][s["source_key"]]["records_sha256"],
                     "row_count": request["changes"][s["source_key"]]["count"],
                     "inputs": {r["label"]: _digest(r) for r in s["resources"]},
                 } for s in original["sources"]})
    return proof, f"{_PREFIX}/outbox/receipts/{_digest(proof)}.json"


def read_archive_commit(request, manifest, store):
    """Recover a commit without enumerating the archive or trusting its index alone."""
    proof, key = _proof(request, manifest, store)
    if _read(store, key) != _encode(proof):
        raise ValueError("Private review proof failed independent readback")
    return proof


def _plan(request, manifest, registry, store):
    from white_list_archive.publishing.frozen_release import validate_release_manifest, validate_release_runtime
    from white_list_archive.publishing.public_national_registry import _bundle_digest

    config = request["config"]
    validate_release_manifest(manifest, config)
    if manifest["schema_version"] != 2 or not re.fullmatch("[a-f0-9]{40}", manifest["code_revision"]):
        raise ValueError("Current frozen release and exact code revision required")
    validate_registry(registry)
    validate_release_runtime(manifest, registry, runtime_code_revision=manifest["code_revision"])
    groups, reports = _groups(registry)
    sources = {c["source_key"]: c for c in config["sources"]}
    if (not sources or set(sources) != set(groups) or set(groups) != set(request["changes"])
            or set(groups) != set(request["parser_versions"])):
        raise ValueError("Inconsistent review scopes")
    snapshots, captures, inputs = [], [], []
    catalogue = CaptureCatalogue(store)
    for binding in manifest["sources"]:
        key = binding["source_key"]
        source, spec, rows = sources[key], request["changes"][key], groups[key]
        fields = ("authority_key", "register_key", "population_scope", "reference_date")
        if (binding["parser_revision"] != f'{source["parser"]}@{request["parser_versions"][key]}'
                or any(source[f] != reports[key][f] for f in (*fields, "parser", "sha256"))
                or any(source[f] != spec[f] for f in ("parser", "sha256", "reference_date"))
                or date.fromisoformat(spec["reference_date"]).isoformat() != spec["reference_date"]
                or any(row[f] != source[f] for row in rows for f in fields)
                or type(spec["count"]) is not int or len(rows) != spec["count"]
                or source.get("expected_source_rows", len(rows)) != len(rows)
                or any(type(n) is not int or n <= 0 for n in spec["statuses"].values())
                or dict(Counter(row["source_status"] for row in rows)) != spec["statuses"]
                or records_digest(rows) != spec["records_sha256"]):
            raise ValueError("Snapshot differs from the reviewed scope, provenance or observations")
        snapshots.append((key, _digest(binding), _encode(rows), spec["records_sha256"], len(rows)))
        hashes = {}
        for resource in binding["resources"]:
            capture, receipt, label = resource["capture"], resource["catalogue"], resource["label"]
            if not isinstance(label, str) or not label or capture["resource_url"] != resource["reviewed_resource_url"]:
                raise ValueError("Unbound or substituted capture locator")
            catalogue.verify_receipt(capture, receipt)
            store.read_verified(capture)
            hashes[label] = capture["sha256"]
            captures.append((capture["capture_id"], key, _encode(capture), _digest(receipt)))
            inputs.append((key, label, capture["capture_id"]))
        actual = _bundle_digest(hashes) if source.get("resources") is not None else hashes["primary"]
        if actual != spec["sha256"]:
            raise ValueError("Original byte identity changed")
    return sorted(snapshots), sorted(captures), sorted(inputs)


def _commit(path, snapshots, captures, inputs):
    with closing(sqlite3.connect(path)) as db:
        db.executescript(_SCHEMA)
        with db:
            db.executemany("INSERT INTO snapshot VALUES (?, ?, ?, ?, ?)", snapshots)
            db.executemany("INSERT INTO capture VALUES (?, ?, ?, ?)", captures)
            db.executemany("INSERT INTO input VALUES (?, ?, ?)", inputs)


def _readback(path, snapshots, captures, inputs):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        if (db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                or db.execute("PRAGMA foreign_key_check").fetchall()
                or db.execute("SELECT * FROM capture ORDER BY id").fetchall() != captures
                or db.execute("SELECT * FROM input ORDER BY source, label").fetchall() != inputs):
            raise ValueError("Committed labelled capture links failed readback")
        committed = db.execute("SELECT * FROM snapshot ORDER BY source").fetchall()
        if committed != snapshots:
            raise ValueError("Committed snapshots failed readback")
        for _, _, payload, digest, count in committed:
            rows = json.loads(payload)
            if len(rows) != count or records_digest(rows) != digest:
                raise ValueError("Committed snapshot digest mismatch")


def commit_archive_review(request, manifest, registry, store) -> str:
    """Commit a bounded review and return the SHA-256 of the re-read private proof."""
    plan = _plan(request, manifest, registry, store)
    with TemporaryDirectory(prefix="archive-review-") as directory:
        path = Path(directory).resolve() / "transaction.sqlite"
        _commit(path, *plan)
        _readback(path, *plan)
    digest = _digest(manifest)
    if _read(store, f"{_PREFIX}/manifests/{digest}.json") != _encode(manifest):
        raise ValueError("Retained private manifest differs from the committed inputs")
    # Bind the first execution, even on concurrent retries. A pointer alone is
    # never accepted. An interruption before the final write is recoverable.
    _create(store, _index(request, manifest), _encode({"manifest_sha256": digest}))
    proof, key = _proof(request, manifest, store)
    _create(store, key, _encode(proof))
    return _digest(read_archive_commit(request, manifest, store))
