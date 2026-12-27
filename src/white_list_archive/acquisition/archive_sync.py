"""Reconcile delivered archive reviews in the existing protected private worker.

This consumer has no publication authority. A successful receipt records a past
SQL readback of the exact labelled inputs, never a count of inserted rows or a
claim that the public projection and private parser payload are interchangeable.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re

from white_list_archive.publishing.frozen_release import configuration_sha256
from white_list_archive.publishing.frozen_release_select import _head_revision, select_verified_release
from white_list_archive.publishing.publication_handoff import _digest
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

from . import archive_commit, archive_delivery, auto_transform, replay_queue
from .archive_selection import select_archive_inputs
from .interpretation_code import equivalent_revision

_PREFIX = "operations/v1/reviewed-replay/analytics/v1"


def delivered(root=replay_queue.ROOT):
    """The live-verification ledger, not the queue of pending publications, is authoritative."""
    result = []
    for name, receipt in replay_queue.fulfilled(root).items():
        request = json.loads((root / "archive_replay_requests" / name).read_bytes())
        if "archive_delivery" in request:
            result.append((request, receipt))
    return sorted(result, key=lambda pair: pair[1]["verification_job"], reverse=True)


def _read_only(job, binding, revision, dsn):
    """When the parser tree changed, only confirm an already committed interpretation."""
    cfg = job["config"]
    captures = {label: item["state"] for label, item in job["captures"].items()}
    prefix = binding["parser_revision"] + "+git."
    with auto_transform.private_connection(dsn) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        rows = conn.execute("""
            SELECT DISTINCT pr.parse_run_id, pa.software_version
            FROM source.capture_parse_run cp
            JOIN source.parse_run pr ON pr.parse_run_id=cp.parse_run_id
            JOIN provenance.processing_activity pa ON pa.processing_activity_id=pr.processing_activity_id
            WHERE cp.capture_id=ANY(%s::uuid[]) AND pr.status_code='succeeded'
              AND pa.software_name=%s AND pa.configuration_hash=%s
        """, ([m["capture_id"] for m in captures.values()], cfg["parser"], configuration_sha256(cfg))).fetchall()
        matches = [str(identity) for identity, version in rows if version.startswith(prefix)
                   and equivalent_revision(version[len(prefix):], revision)]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous committed historical snapshot")
        auto_transform._check_committed_inputs(conn, matches[0], job["source_key"], captures)
        records, diagnostics = auto_transform.read_snapshot_verified(conn, matches[0])
        if auto_transform._quality_flags(cfg, records, diagnostics):
            raise ValueError("Historical private observations failed QA")
        return len(records)


def _reconcile(request, store, dsn, revision):
    if set(request) != archive_delivery.BASE_FIELDS | {"archive_delivery", "publication"}:
        raise ValueError("Incomplete approved archive request")
    trial = archive_delivery.reviewed_trial(request)
    marker = request["archive_delivery"]
    original = marker["trial_revision"]
    bindings = select_archive_inputs(trial, archive_delivery.frozen_state(marker["robot_revision"]), store)
    manifest = select_verified_release(
        trial["config"], dict(schema_version=2, release_id=Path(marker["trial_file"]).stem, sources=bindings),
        store, code_revision=original, created_at=datetime.now(timezone.utc).isoformat())
    proof = archive_delivery._check_trial_receipt(request, trial, manifest, store)
    writable = equivalent_revision(original, revision)
    sources = {cfg["source_key"]: cfg for cfg in trial["config"]["sources"]}
    for binding in manifest["sources"]:
        key = binding["source_key"]
        captures = {r["label"]: dict(url=r["reviewed_resource_url"], state=r["capture"])
                    for r in binding["resources"]}
        job = dict(source_key=key, config=sources[key], captures=captures)
        if auto_transform._parse_config(job) != sources[key]:
            raise ValueError("Private interpretation would change the approved identity")
        if writable:
            outcome = auto_transform.transform_one(
                job, store=store, dsn=dsn, code_revision=revision,
                authority_registry=Path("data/source_registry/territorial_authorities.csv"),
                series_registry=Path("data/source_registry/source_series_inventory.csv"))
            if (outcome["source_key"] != key or outcome["database_readback"] != "verified"
                    or outcome["database_tls_verified"] is not True or outcome["qa_flags"] != []
                    or outcome["publication_approved"] is not False
                    or outcome["status"] not in {"reused_private_interpretation", "parsed_private_review_required"}):
                raise ValueError("Unverified private interpretation")
            count = outcome["records"]
        else:
            count = _read_only(job, binding, original, dsn)
        if type(count) is not int or count != proof["sources"][key]["row_count"]:
            raise ValueError("Private observation count conflicts with the review")
    return dict(proof_sha256=_digest(proof), mode="transform" if writable else "read_only",
                code_revision=revision, verified_at=datetime.now(timezone.utc).isoformat())


def _optional(store, key):
    try:
        return archive_commit._read(store, key)
    except Exception as exc:
        if str(getattr(exc, "response", {}).get("Error", {}).get("Code")) not in {"404", "NotFound", "NoSuchKey"}:
            raise
        return None


def _retain(store, key, body):
    archive_commit._create(store, key, body)
    if archive_commit._read(store, key) != body:
        raise ValueError("Analytics confirmation failed exact readback")


def _confirmed(body, digest):
    if body is None:
        return False
    saved = json.loads(body)
    verified = saved["verification"]
    if (set(saved) != {"delivery_sha256", "verification", "verification_sha256"}
            or set(verified) != {"proof_sha256", "mode", "code_revision", "verified_at"}
            or saved["delivery_sha256"] != digest or saved["verification_sha256"] != _digest(verified)
            or verified["mode"] not in {"transform", "read_only"}
            or not re.fullmatch("[0-9a-f]{64}", verified["proof_sha256"])
            or not re.fullmatch("[0-9a-f]{40}", verified["code_revision"])
            or datetime.fromisoformat(verified["verified_at"]).tzinfo is None
            or archive_commit._encode(saved) != body):
        raise ValueError("Inconsistent historical analytics confirmation")
    return True


def reconcile(entries, store, dsn, revision):
    """At most two requests per run. A settled ledger costs a single bounded archive read."""
    report = dict(delivered=len(entries), previously_confirmed=0, verified_now=0, blocked=0,
                  deferred=0, publications=0)
    if not entries:
        return report
    if any(_digest(request) != receipt["request_sha256"] for request, receipt in entries):
        raise ValueError("Archive request identity changed")
    digests = [_digest(receipt) for _, receipt in entries]
    ledger = f"{_PREFIX}/ledgers/{_digest(digests)}.json"
    expected = archive_commit._encode(digests)
    if len(entries) > 1:
        prior = _optional(store, ledger)
        if prior is not None:
            if prior != expected:
                raise ValueError("Inconsistent analytics ledger")
            return {**report, "previously_confirmed": len(entries)}

    # Always service the latest delivery first. Rotate older requests daily
    # so a permanently blocked pair cannot monopolise both attempts.
    order = list(range(len(entries)))
    if len(order) > 2:
        pivot = 1 + datetime.now(timezone.utc).toordinal() % (len(order) - 1)
        order = [0, *order[pivot:], *order[1:pivot]]
    for index in order:
        digest = digests[index]
        key = f"{_PREFIX}/confirmed/{digest}.json"
        try:
            if _confirmed(_optional(store, key), digest):
                report["previously_confirmed"] += 1
            elif report["verified_now"] + report["blocked"] >= 2:
                report["deferred"] += 1
            else:
                result = _reconcile(entries[index][0], store, dsn, revision)
                saved = dict(delivery_sha256=digest, verification=result, verification_sha256=_digest(result))
                _retain(store, key, archive_commit._encode(saved))
                report["verified_now"] += 1
        except Exception:
            # Retry from the same immutable identities, even after partial SQL commits.
            report["blocked"] += 1
    if len(entries) > 1 and not (report["blocked"] or report["deferred"]):
        _retain(store, ledger, expected)
    return report


def main():
    try:
        entries = delivered()
        if not entries:
            return 0
        config = StoreConfig.from_env()
        report = reconcile(entries, EvidenceStore(client_for(config), config),
                           os.environ["EVIDENCE_DATABASE_URL"], _head_revision())
        print(json.dumps({"archive_analytics": report}, sort_keys=True), flush=True)
        return int(bool(report["blocked"]))
    except Exception:
        print('{"archive_analytics":{"status":"blocked","publications":0}}', flush=True)
        return 1


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    raise SystemExit(main())
