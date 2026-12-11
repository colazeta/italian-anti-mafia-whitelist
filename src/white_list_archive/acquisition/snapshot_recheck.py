"""Limit Neon result bytes for repeat checks of already stored approved inputs.

Only a prior full Python verification of the same PostgreSQL bytes, counts,
input set, code policy and run identities may be reused. No record, source URL
or database credential is written to the private receipts. New materialisations
and independent post-commit readbacks do not pass through this optimisation.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

from . import auto_transform as transform
from ..persistence.parse_snapshot import snapshot_sha256
from ..publishing.frozen_release import configuration_sha256


# One atomic allowance per UTC day and production shard, across all processes.
# Four shards x 16 MB x 31 days = 1.984 GB of bulk JSON values at most.
DAILY_BYTES = 16_000_000
_PREFIX = "operations/v1/snapshot-recheck"
_MAX_RECEIPT = 1024


class RecheckDeferred(Exception):
    """No full read was attempted. This is neither verification nor a quarantine."""


def _bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


@lru_cache(maxsize=1)
def _policy():
    here = Path(__file__).parent
    files = (here / "snapshot_recheck.py", here / "auto_transform.py",
             here / "approved_snapshot_backfill.py", here.parent / "persistence/parse_snapshot.py",
             here.parent / "publishing/frozen_release.py")
    return sha256(b"".join(sha256(path.read_bytes()).digest() for path in files)).hexdigest()


def _get(store, key):
    try:
        stream = store.client.get_object(Bucket=store.config.bucket, Key=key)["Body"]
    except Exception as exc:
        if str(getattr(exc, "response", {}).get("Error", {}).get("Code")) in {"NoSuchKey", "NotFound", "404"}:
            return None
        raise
    try:
        value = stream.read(_MAX_RECEIPT + 1)
    finally:
        stream.close()
    if not value or len(value) > _MAX_RECEIPT:
        raise ValueError("Invalid snapshot verification receipt size")
    return value


def _create(store, key, body):
    """Only the conditional-write winner may claim a daily transfer window."""
    try:
        store.client.put_object(Bucket=store.config.bucket, Key=key, Body=body,
                                ContentType="application/json", IfNoneMatch="*")
    except Exception as exc:
        code = str(getattr(exc, "response", {}).get("Error", {}).get("Code"))
        if code in {"PreconditionFailed", "412", "ObjectLockedByBucketPolicy", "10069"}:
            # A locked bucket may reject the write without a precondition
            # response. Never treat a missing key as a reservation or proof.
            if _get(store, key) is None:
                raise RuntimeError("Conditional write has no existing object") from exc
            return False
        raise
    return True


def _fingerprints(conn, ids):
    """Rehash both exact JSONB serialisations inside PostgreSQL on every pass."""
    with conn.cursor() as cur:
        cur.execute("""
            SELECT parse_run_id::text, snapshot_sha256, record_count,
                   jsonb_array_length(records_json),
                   encode(sha256(convert_to(records_json::text, 'UTF8')), 'hex'),
                   encode(sha256(convert_to(diagnostics_json::text, 'UTF8')), 'hex'),
                   octet_length(convert_to(records_json::text, 'UTF8')),
                   octet_length(convert_to(diagnostics_json::text, 'UTF8'))
            FROM source.parse_snapshot
            WHERE parse_run_id = ANY(%s::uuid[])
        """, (ids,))
        rows = sorted(cur.fetchall())
    if not ids or len(ids) != len(set(ids)) or [r[0] for r in rows] != sorted(ids):
        raise RuntimeError("Missing or repeated snapshot identity")
    if any(n != actual or min(rb, db) <= 0 for _, _, n, actual, _, _, rb, db in rows):
        raise RuntimeError("Stored snapshot count or byte size mismatch")
    return rows


def _read_exact(conn, row):
    run, digest, count, _, records_hash, diagnostics_hash, rlen, dlen = row
    with conn.cursor() as cur:
        # A concurrent change must never expand a reserved read or certify
        # a different payload. Check the returned text independently as well.
        cur.execute("""
            SELECT records_json::text, diagnostics_json::text
            FROM source.parse_snapshot
            WHERE parse_run_id = %s AND snapshot_sha256 = %s AND record_count = %s
              AND octet_length(convert_to(records_json::text, 'UTF8')) = %s
              AND octet_length(convert_to(diagnostics_json::text, 'UTF8')) = %s
        """, (run, digest, count, rlen, dlen))
        body = cur.fetchone()
    if (not body or sha256(body[0].encode()).hexdigest() != records_hash
            or sha256(body[1].encode()).hexdigest() != diagnostics_hash):
        raise RuntimeError("Snapshot changed during readback")
    return transform._verified_payload(digest, count, json.loads(body[0]), json.loads(body[1]))


class SnapshotRecheck:
    """One bounded reader per protected backfill process. All claims are private."""

    def __init__(self, store, shard, *, now=None):
        if type(shard) is not int or not 0 <= shard < 4:
            raise ValueError("Unexpected protected backfill shard")
        self.store = store
        self.shard = shard
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.remaining = 0
        self.day = None
        self.metrics = Counter(recheck_body_bytes=0, recheck_full_sources=0,
                               recheck_receipt_sources=0, recheck_budget_deferred=0,
                               recheck_oversize=0, recheck_receipt_bytes_avoided=0,
                               recheck_repeated_qa_drift=0,
                               identical_copies_verified=0, duplicate_json_bytes_avoided=0)

    def _reserve(self, day, size):
        if size > DAILY_BYTES:
            self.metrics["recheck_oversize"] += 1
            raise ValueError("Existing snapshot exceeds daily recheck allowance")
        if self.day != day:
            self.day, self.remaining = day, 0
            key = f"{_PREFIX}/daily/{day}/{self.shard}.json"
            body = _bytes({"claim": str(uuid4()), "max_bytes": DAILY_BYTES})
            if _create(self.store, key, body):
                if _get(self.store, key) != body:
                    raise RuntimeError("Unverified backfill allowance")
                self.remaining = DAILY_BYTES
        if size > self.remaining:
            self.metrics["recheck_budget_deferred"] += 1
            raise RecheckDeferred()
        # Charge before the query, even if a subsequent check or WAN read fails.
        self.remaining -= size
        self.metrics["recheck_body_bytes"] += size

    def verify(self, conn, ids, cfg, inputs):
        now = self.now()
        if now.tzinfo is None:
            raise ValueError("Verification clock requires a time zone")
        today = now.astimezone(timezone.utc).date()
        rows = _fingerprints(conn, ids)
        # Distribute forced full checks across 28 days. Missing proofs always
        # need a full read irrespective of the next rotation boundary.
        cfg_key = configuration_sha256(cfg)
        period = (today.toordinal() + int(cfg_key[:8], 16) % 28) // 28
        signature = sha256(_bytes([_policy(), period, cfg_key, inputs, rows])).hexdigest()
        key = f"{_PREFIX}/proof/{signature[:2]}/{signature}.json"
        proof = _bytes({"schema": 1, "verified": signature})
        rejection = _bytes({"schema": 1, "qa_drift": signature})
        previous = _get(self.store, key)
        # Group only exact content fingerprints including both hashes, lengths,
        # record count and stored digest. Every original run ID is in the key.
        distinct = {row[1:]: row for row in rows}
        size = sum(row[-1] + row[-2] for row in distinct.values())
        if previous == rejection:
            self.metrics["recheck_repeated_qa_drift"] += 1
            raise ValueError("Previously stored approved-source snapshot has QA drift")
        if previous is not None:
            if previous != proof:
                raise RuntimeError("Conflicting private snapshot proof")
            self.metrics["recheck_receipt_sources"] += 1
            self.metrics["recheck_receipt_bytes_avoided"] += size
        else:
            self._reserve(today.isoformat(), size)
            digests = set()
            drift = False
            for row in distinct.values():
                records, diagnostics = _read_exact(conn, row)
                drift |= bool(transform._quality_flags(cfg, records, diagnostics))
                digests.add(snapshot_sha256(records, diagnostics))
            if len(digests) != 1:
                raise ValueError("Conflicting approved-source interpretations require review")
            result = rejection if drift else proof
            _create(self.store, key, result)
            if _get(self.store, key) != result:
                raise RuntimeError("Unverified private snapshot proof")
            if drift:
                raise ValueError("Previously stored approved-source snapshot has QA drift")
            self.metrics["recheck_full_sources"] += 1
        self.metrics["identical_copies_verified"] += len(rows) - len(distinct)
        self.metrics["duplicate_json_bytes_avoided"] += sum(r[-2] + r[-1] for r in rows) - size
        return True
