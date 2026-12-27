"""Private archive commits using the Taranto parsers and an isolated memory store."""
from collections import Counter
import hashlib
import json
import sqlite3

import pytest

from test_archive_first_replay import capture, store
from test_public_history import reconcile
from test_taranto_field_review import parsed
from white_list_archive.acquisition import archive_commit as commit
from white_list_archive.publishing.frozen_release import PUBLIC_PROJECTOR_REVISION
from white_list_archive.publishing.frozen_release_select import select_verified_release
from white_list_archive.publishing.publication_handoff import records_digest


def retain(storage, manifest):
    raw = commit._encode(manifest)
    digest = hashlib.sha256(raw).hexdigest()
    storage.client.objects[f"operations/v1/reviewed-replay/manifests/{digest}.json"] = raw
    return digest


@pytest.fixture
def pair(tmp_path):
    evidence = store()
    reviews, sources, bindings, records = {}, [], [], []
    for n, population in enumerate(["listed", "applicant"], 1):
        cfg, _, rows, raw = parsed(tmp_path, population)
        key = cfg["source_key"]
        item = capture(tmp_path, evidence, source_key=key, url=cfg["resource_url"], data=raw,
                       capture_id=f"11111111-1111-4111-8111-11111111111{n}", reference_date=None)
        resource = dict(label="primary", capture=item.manifest, catalogue=item.catalogue_receipt,
                        reviewed_resource_url=cfg["resource_url"], source_reference_date=cfg["reference_date"])
        bindings.append(dict(source_key=key, parser_revision=cfg["parser"]+"@1",
                             projector_revision=PUBLIC_PROJECTOR_REVISION, resources=[resource]))
        sources.append(cfg)
        records.extend(rows)
        reviews[key] = dict(count=len(rows), statuses=dict(Counter(r["source_status"] for r in rows)),
                            records_sha256=records_digest(rows),
                            **{f: cfg[f] for f in ("sha256", "reference_date", "parser")})
    cfg = {"schema_version": 1, "sources": sources}
    request = dict(config=cfg, parser_versions={k: "1" for k in reviews}, changes=reviews)
    manifest = select_verified_release(
        cfg, dict(schema_version=2, release_id="sample", sources=bindings), evidence,
        code_revision="a"*40, created_at="2026-09-23T12:30:00Z")
    retain(evidence, manifest)
    registry = reconcile(records)
    for report in registry["meta"]["sources"]:
        source = next(s for s in sources if s["source_key"] == report["source_key"])
        report.update({f: source[f] for f in ("authority_key", "register_key", "population_scope", "parser")})
    return request, manifest, registry, evidence


def outbox(storage):
    return {k: v for k, v in storage.client.objects.items() if "/outbox/" in k}


def test_committed_taranto_pair_reopens_and_preserves_first_manifest(pair, monkeypatch, capsys):
    request, manifest, registry, evidence = pair
    monkeypatch.delenv("EVIDENCE_DATABASE_URL", raising=False)
    initial = commit.commit_archive_review(*pair)
    first = outbox(evidence)
    assert len(first) == 2
    proof = commit.read_archive_commit(request, manifest, evidence)
    assert not proof["database_promoted"] and not proof["publication_approved"]
    assert hashlib.sha256(commit._encode(proof)).hexdigest() == initial
    assert set(proof["sources"]) == {"taranto-listed", "taranto-applicants"}
    assert all(s["row_count"] == 1 and set(s["inputs"]) == {"primary"} for s in proof["sources"].values())
    assert not any(token in str(first) for token in ("01234567890", "EXAMPLE COMPANY", "https:", "capture_id"))
    assert not capsys.readouterr().out
    original = proof["manifest_sha256"]
    manifest["created_at"] = "2026-09-24T11:30:00Z"
    assert retain(evidence, manifest) != original
    assert commit.commit_archive_review(*pair) == initial
    assert first == outbox(evidence)
    assert commit.read_archive_commit(request, manifest, evidence)["manifest_sha256"] == original
    manifest["code_revision"] = "b"*40
    retain(evidence, manifest)
    assert commit.commit_archive_review(*pair) != initial
    assert len(outbox(evidence)) == 4 and first.items() <= outbox(evidence).items()


@pytest.mark.parametrize("damage", ["record", "count", "parser", "scope", "catalogue", "retained", "status", "original"])
def test_failed_review_does_not_create_proof(pair, damage):
    request, manifest, registry, evidence = pair
    if damage == "record":
        registry["records"][0]["name"] = "altered"
    elif damage == "count":
        request["changes"]["taranto-listed"]["count"] = True
    elif damage == "parser":
        request["parser_versions"]["taranto-listed"] = "2"
    elif damage == "scope":
        registry["meta"]["sources"][0]["population_scope"] = "applicant"
    elif damage == "catalogue":
        key = next(k for k in evidence.client.objects if k.startswith("captures/"))
        evidence.client.objects[key] = b"{}"
    elif damage == "original":
        key = next(k for k in evidence.client.objects if k.startswith("sha256/"))
        evidence.client.objects[key] = b"corrupt"
    elif damage == "retained":
        key = next(k for k in evidence.client.objects if "/manifests/" in k)
        evidence.client.objects[key] = b"{}"
    elif damage == "status":
        request["changes"]["taranto-listed"]["statuses"] = {"pending": 1}
    with pytest.raises(ValueError):
        commit.commit_archive_review(*pair)
    assert not outbox(evidence)


@pytest.mark.parametrize("statement", [
    "DELETE FROM input",
    "UPDATE input SET label = 'not-reviewed'",
    "UPDATE snapshot SET observations = X'5B5D'",
    "UPDATE capture SET provenance = X'7B7D'",
    "UPDATE input SET source = 'other' WHERE source = 'taranto-listed'",
])
def test_corrupt_post_commit_data_fails_independent_readback(pair, monkeypatch, statement):
    original = commit._commit
    paths = []

    def damaged(path, *args):
        original(path, *args)
        paths.append(path)
        conn = sqlite3.connect(path)
        with conn:
            conn.execute(statement)
        conn.close()

    monkeypatch.setattr(commit, "_commit", damaged)
    with pytest.raises(ValueError, match="readback"):
        commit.commit_archive_review(*pair)
    assert paths and not paths[0].exists() and not outbox(pair[-1])


@pytest.mark.parametrize("part", ["/receipts/", "/by-input/"])
def test_corruption_after_conditional_write_prevents_reuse(pair, part):
    request, manifest, _, evidence = pair
    commit.commit_archive_review(*pair)
    key = next(k for k in outbox(evidence) if part in k)
    evidence.client.objects[key] = b'{"manifest_sha256":"' + b'z'*64 + b'"}'
    with pytest.raises(ValueError):
        commit.read_archive_commit(request, manifest, evidence)
    with pytest.raises(ValueError):
        commit.commit_archive_review(*pair)


def test_archive_interruption_is_resumable_and_never_a_commit(pair, monkeypatch):
    request, manifest, _, evidence = pair
    original = evidence.client.put_object

    def interrupt(**args):
        assert args["IfNoneMatch"] == "*"
        if "/receipts/" in args["Key"]:
            raise RuntimeError("interrupted")
        return original(**args)
    with monkeypatch.context() as context:
        context.setattr(evidence.client, "put_object", interrupt)
        with pytest.raises(RuntimeError):
            commit.commit_archive_review(*pair)
    assert len(outbox(evidence)) == 1
    with pytest.raises(KeyError):
        commit.read_archive_commit(request, manifest, evidence)
    assert len(commit.commit_archive_review(*pair)) == 64


def test_both_bundle_labels_remain_linked_and_cannot_share_one_capture(pair, tmp_path):
    from white_list_archive.publishing.public_national_registry import _bundle_digest

    request, manifest, registry, evidence = pair
    source = request["config"]["sources"][0]
    key = source["source_key"]
    binding = next(s for s in manifest["sources"] if s["source_key"] == key)
    item = capture(tmp_path, evidence, source_key=key, url=source["resource_url"], data=b"annex",
                   capture_id="33333333-3333-4333-8333-333333333333", reference_date=None)
    parts = binding["resources"]
    parts.append(dict(label="annex", capture=item.manifest, catalogue=item.catalogue_receipt,
                      reviewed_resource_url=source["resource_url"], source_reference_date=source["reference_date"]))

    def apply():
        source["resources"] = {r["label"]: {f: r["capture"][f] for f in ("sha256", "resource_url")}
                               for r in parts}
        sha = _bundle_digest({label: r["sha256"] for label, r in source["resources"].items()})
        source["sha256"] = sha
        manifest["source_config_sha256"] = commit._digest(request["config"])
        binding["configuration_sha256"] = commit._digest(source)
        request["changes"][key]["sha256"] = sha
        rows = [r for r in registry["records"] if r["source_key"] == key]
        for row in rows:
            row["capture_sha256"] = sha
        request["changes"][key]["records_sha256"] = records_digest(rows)
        next(s for s in registry["meta"]["sources"] if s["source_key"] == key)["sha256"] = sha
        retain(evidence, manifest)
        return commit.commit_archive_review(*pair)

    assert len(apply()) == 64
    proof = commit.read_archive_commit(request, manifest, evidence)
    assert set(proof["sources"][key]["inputs"]) == {"primary", "annex"}
    previous = outbox(evidence)
    parts[1] = {**parts[0], "label": "annex"}
    with pytest.raises(sqlite3.IntegrityError):
        apply()
    assert outbox(evidence) == previous
