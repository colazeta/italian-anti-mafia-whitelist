from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_inventory_cycle import fixture
from test_inventory_report import Client
from white_list_archive.storage import inventory_report as storage
from white_list_archive.storage.inventory_cycle import merge_inventory_shards
from white_list_archive.storage.inventory_encoding import (
    prepare_inventory_report, restore_inventory_report,
)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def example():
    expected, context, shards = fixture()
    references = [f"git:robot-state:{n:040x}:state.json#alpha" for n in range(24)]
    for shard in shards:
        for row in shard["inventory"]["items"]:
            if row["identity_kind"] == "capture":
                # Keep the exact sequence, including repeats and non-Git evidence.
                row["evidence_refs"] = [*reversed(references), "rilettura-è", references[0]]
    report = {
        "schema_version": 1,
        "report_kind": "national_recovery_inventory",
        "code_revision": context["code_revision"],
        "robot_selection": {"robot_state_sha": context["robot_state_sha"],
                            "verification_shards": 4},
        "inventory": merge_inventory_shards(shards, context, expected),
    }
    return report, len(canonical(report)) // 2


def test_full_four_shard_inventory_round_trips_without_changing_any_evidence(monkeypatch):
    report, limit = example()
    before = canonical(report)
    assert prepare_inventory_report(report, raw_limit=len(before)) is report
    client = Client()
    store = SimpleNamespace(client=client, config=SimpleNamespace(bucket="private"))
    monkeypatch.setattr(storage, "_MAX_RAW_BYTES", limit)
    with pytest.raises(ValueError, match="raw bound"):
        storage.persist_private_inventory_document(store, report)
    assert not client.objects

    indexed = prepare_inventory_report(report, raw_limit=limit)
    assert indexed["schema_version"] == 2
    assert len(indexed["references"]) == 24
    assert indexed["v1_bytes"] == len(before)
    assert indexed["v1_sha256"] == hashlib.sha256(before).hexdigest()
    assert canonical(report) == before
    assert prepare_inventory_report(deepcopy(report), raw_limit=limit) == indexed

    digest = storage.persist_private_inventory_document(store, indexed)
    compressed, = client.objects.values()
    raw = gzip.decompress(compressed)
    assert len(raw) <= limit < len(before)
    assert hashlib.sha256(raw).hexdigest() == digest
    assert canonical(restore_inventory_report(json.loads(raw), raw_limit=limit)) == before
    monkeypatch.setattr(storage, "_MAX_COMPRESSED_BYTES", len(compressed) - 1)
    with pytest.raises(ValueError, match="compressed bound"):
        storage.persist_private_inventory_document(store, indexed)
    assert len(client.objects) == 1


def test_remaining_large_fields_cannot_bypass_the_raw_bound():
    report, limit = example()
    report["inventory"]["extra"] = "é" * (limit // 2)
    assert len(canonical(report)) < 4 * limit
    with pytest.raises(ValueError, match="raw bound"):
        prepare_inventory_report(report, raw_limit=limit)


@pytest.mark.parametrize("limit", [0, -1, float("inf"), True])
def test_invalid_limit_is_rejected(limit):
    report, _ = example()
    with pytest.raises(ValueError):
        prepare_inventory_report(report, raw_limit=limit)


@pytest.mark.parametrize("change", [
    "not_report", "extra_key", "duplicate", "unused", "bad_ref", "unsorted",
    "digest", "size", "expansion", "negative", "float", "too_high", "boolean",
    "unindexed", "omission", "order", "wrong_authority", "other_status", "relabel",
])
def test_changed_document_or_noncanonical_dictionary_is_never_accepted(change):
    report, limit = example()
    document = prepare_inventory_report(report, raw_limit=limit)
    refs = document["references"]
    row = document["report"]["inventory"]["items"][0]
    sequence = row["evidence_refs"]
    if change == "not_report":
        document = []
    elif change == "extra_key":
        document["unexpected"] = True
    elif change == "duplicate":
        refs.append(refs[-1])
    elif change == "unused":
        refs.append("git:robot-state:" + "f" * 40 + ":state.json#alpha")
    elif change == "bad_ref":
        refs[-1] = "unknown"
    elif change == "unsorted":
        refs.reverse()
    elif change == "digest":
        document["v1_sha256"] = "0" * 64
    elif change == "size":
        document["v1_bytes"] += 1
    elif change == "expansion":
        document["v1_bytes"] = 4 * limit + 1
    elif change == "negative":
        sequence[0] = -1
    elif change == "float":
        sequence[0] = float(sequence[0])
    elif change == "too_high":
        sequence[0] = len(refs)
    elif change == "boolean":
        sequence[0] = True
    elif change == "unindexed":
        sequence[0] = refs[sequence[0]]
    elif change == "omission":
        sequence.pop()
    elif change == "order":
        sequence.reverse()
    elif change == "wrong_authority":
        row["authority_key"] = "beta"
    elif change == "other_status":
        row["status"] = "not_verified"
    elif change == "relabel":
        row["identity_kind"] = "known_version"
    with pytest.raises(ValueError):
        restore_inventory_report(document, raw_limit=limit)


@pytest.mark.parametrize("change", [
    "size", "ordinary_refs", "different_authority", "bool", "partial", "scope",
    "revision", "not_frozen", "wrong_count", "shard", "non_list", "no_refs",
])
def test_fallback_does_not_authorise_arbitrary_oversized_or_partial_reports(change):
    report, limit = example()
    inventory = report["inventory"]
    row = inventory["items"][0]
    if change == "size":
        limit = len(canonical(report)) // 5
    elif change == "ordinary_refs":
        for item in inventory["items"]:
            item["evidence_refs"] = ["historical-evidence-" * 100]
    elif change == "different_authority":
        row["authority_key"] = "beta"
    elif change == "bool":
        row["evidence_refs"][0] = False
    elif change == "partial":
        report["robot_selection"]["verification_shards"] = 3
    elif change == "scope":
        inventory["recovery_search_complete"] = True
    elif change == "revision":
        report["code_revision"] = "main"
    elif change == "not_frozen":
        report["robot_selection"]["robot_state_sha"] = "robot-state"
    elif change == "wrong_count":
        inventory["metrics"]["denominator_items"] += 1
    elif change == "shard":
        report["report_kind"] = "national_recovery_inventory_shard"
    elif change == "non_list":
        row["evidence_refs"] = "not-a-list"
    elif change == "no_refs":
        del row["evidence_refs"]
    with pytest.raises(ValueError):
        prepare_inventory_report(report, raw_limit=limit)


def test_final_writer_applies_the_codec_only_after_the_complete_reduction(monkeypatch):
    report, limit = example()
    client = Client()
    store = SimpleNamespace(client=client, config=SimpleNamespace(bucket="private"))
    monkeypatch.setattr(storage, "_MAX_RAW_BYTES", limit)
    digest = storage.persist_inventory_report(
        store, inventory=report["inventory"], robot_metrics=report["robot_selection"],
        code_revision=report["code_revision"],
    )
    compressed, = client.objects.values()
    raw = gzip.decompress(compressed)
    assert hashlib.sha256(raw).hexdigest() == digest
    assert len(raw) <= limit < len(canonical(report))
    recovered = restore_inventory_report(json.loads(raw), raw_limit=limit)
    assert canonical(report) == canonical(recovered)

    client.corrupt = True
    with pytest.raises(RuntimeError, match="exact readback"):
        storage.persist_inventory_report(
            store, inventory=report["inventory"], robot_metrics=report["robot_selection"],
            code_revision=report["code_revision"],
        )
    assert len(client.objects) == 2  # Failed readback never erases an attempt.
    assert next(iter(client.objects.values())) == compressed


def test_only_the_shard_timeout_changes_and_codec_updates_run_the_existing_proof():
    workflow = Path(".github/workflows/lane-a-recovery-inventory-proof.yml").read_text()
    before, jobs = workflow.split("jobs:\n", 1)
    assert "src/white_list_archive/storage/inventory_encoding.py" in before
    freeze, remaining = jobs.split("  verify-recovery-shard:\n")
    shard, merge = remaining.split("  verify-complete-denominator:\n")
    assert "timeout-minutes: 10\n" in freeze and "timeout-minutes: 10\n" in merge
    assert "timeout-minutes: 30\n" in shard
    assert "max-parallel: 2\n" in shard and "shard: [0, 1, 2, 3]\n" in shard
    assert "cancel-in-progress: false\n" in before
    assert "EVIDENCE_DATABASE_URL" not in workflow
