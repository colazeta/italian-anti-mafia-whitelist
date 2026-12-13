"""Private archive bindings use complete immutable evidence, never relational queries."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import UUID

import pytest

from test_archive_first_replay import store
from white_list_archive.acquisition.archive_first import archive_payload
from white_list_archive.acquisition.archive_selection import select_archive_inputs
from white_list_archive.publishing.frozen_release_select import select_verified_release
from white_list_archive.publishing.public_national_registry import _bundle_digest
from white_list_archive.storage.capture_catalogue import capture_record_key
from white_list_archive.storage.evidence import object_key

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-12-11"
WHEN = datetime(2026, 12, 13, 9, 30, tzinfo=timezone.utc)
HTML = b"<div>Ultimo aggiornamento: 11 dicembre 2026</div>"


def _archive(tmp_path, evidence, source, resource, uid, body, when=WHEN, reference=None):
    item = archive_payload(data=body, source_key=source["source_key"], resource_url=resource["resource_url"],
                           capture_id=str(UUID(int=uid)), captured_at=when, reference_date=reference,
                           content_type="text/html", http_status=200, store=evidence, work_dir=tmp_path)
    return {f: item.manifest[f] for f in ("capture_id", "source_key", "captured_at", "reference_date",
                                        "byte_size", "sha256", "http_status", "content_type")}


def _case(tmp_path, *, bundle=False, body=HTML):
    sources = json.loads((ROOT / "data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    keys = ["ferrara-reconstruction-listed"] if bundle else ["taranto-listed", "taranto-applicants"]
    config = {"sources": [next(s for s in sources if s["source_key"] == key) for key in keys]}
    robot = dict(authority_key=config["sources"][0]["authority_key"], population_mapping_reviewed=True, resources={})
    state = dict(schema_version=1, robots={robot["authority_key"]: robot})
    request = dict(config=config, parser_versions={k: "1" for k in keys}, changes={})
    evidence = store()
    entries = []
    for source in config["sources"]:
        source["reference_date"] = DATE
        members = source["resources"] if bundle else {"primary": source}
        for label, item in members.items():
            entry = _archive(tmp_path, evidence, source, item, len(entries)+1, body + label.encode())
            entries.append(entry)
            item["sha256"] = entry["sha256"]
            robot["resources"][item["resource_url"]] = dict(
                role="source", source_keys=[source["source_key"]], capture_history=[entry])
        if bundle:
            source["sha256"] = _bundle_digest({label: item["sha256"] for label, item in members.items()})
        request["changes"][source["source_key"]] = {
            k: source[k] for k in ("sha256", "parser", "reference_date")}
    return request, state, evidence, entries


@pytest.mark.parametrize("bundle", [False, True])
def test_reviewed_bindings_feed_real_frozen_release_selector_without_database(tmp_path, monkeypatch, bundle):
    request, state, evidence, entries = _case(tmp_path, bundle=bundle)
    monkeypatch.delenv("EVIDENCE_DATABASE_URL", raising=False)
    monkeypatch.setattr("white_list_archive.acquisition.auto_transform.private_connection",
                        lambda *_: pytest.fail("No SQL calls allowed"))
    before = deepcopy((request, state, evidence.client.objects))
    inputs = select_archive_inputs(request, state, evidence)
    assert inputs == select_archive_inputs(request, state, evidence)
    manifest = select_verified_release(request["config"], {"schema_version": 2, "release_id": "test",
                                       "sources": inputs}, evidence, code_revision="a"*40, created_at=WHEN.isoformat())
    resources = [r for s in manifest["sources"] for r in s["resources"]]
    assert len(resources) == len(entries)
    assert {r["capture"]["capture_id"] for r in resources} == {e["capture_id"] for e in entries}
    for r in resources:
        assert r["source_reference_date"] == DATE and r["capture"]["reference_date"] is None
        assert r["reviewed_resource_url"] == r["capture"]["resource_url"]
        assert r["catalogue"]["catalogue_record_sha256"]
    assert before == (request, state, evidence.client.objects)


def test_selects_latest_compatible_check_even_when_newer_bytes_or_dates_exist(tmp_path):
    request, state, evidence, entries = _case(tmp_path)
    source = request["config"]["sources"][0]
    history = state["robots"]["taranto"]["resources"][source["resource_url"]]["capture_history"]
    chosen = _archive(tmp_path, evidence, source, source, 5, HTML+b"primary")
    history[:] = [
        _archive(tmp_path, evidence, source, source, 8, HTML+b"primary", reference="2026-12-12"),
        _archive(tmp_path, evidence, source, source, 7, b"unreviewed", when=WHEN.replace(hour=11)),
        _archive(tmp_path, evidence, source, source, 6, HTML+b"primary", when=WHEN.replace(hour=8)),
        chosen, entries[0],
    ]
    history[2]["captured_at"] = "2026-12-13T10:30:00+02:00"
    expected = select_archive_inputs(request, state, evidence)
    assert expected[0]["resources"][0]["capture"]["capture_id"] == chosen["capture_id"]
    history.reverse()
    assert select_archive_inputs(request, state, evidence) == expected
    # A missing immutable record for the chosen check must not substitute an older check.
    del evidence.client.objects[capture_record_key(chosen)]
    with pytest.raises(KeyError):
        select_archive_inputs(request, state, evidence)


@pytest.mark.parametrize("bad", [
    "duplicate", "version", "scope", "wrong_authority", "unreviewed", "discovery", "role",
    "missing", "timestamp", "size", "sha", "date", "date-conflict", "same_id", "duplicate_capture",
    "manifest", "content", "mime", "status", "forged_time", "url",
])
def test_bad_provenance_never_returns_partial_inputs(tmp_path, bad):
    request, state, evidence, entries = _case(tmp_path)
    source = request["config"]["sources"][1]
    key = source["source_key"]
    target = entries[1]
    robot = state["robots"]["taranto"]
    resource = robot["resources"][source["resource_url"]]
    if bad == "duplicate":
        request["config"]["sources"].append(source)
    elif bad == "version":
        request["parser_versions"].pop(key)
    elif bad == "scope":
        source["population_scope"] = "listed"
    elif bad == "wrong_authority":
        source["authority_key"] = robot["authority_key"] = "other"
        state["robots"]["other"] = robot
    elif bad == "unreviewed":
        robot["population_mapping_reviewed"] = False
    elif bad == "discovery":
        target["source_key"] = "taranto-robot-discovery"
    elif bad == "role":
        resource["role"] = "discovery"
    elif bad == "missing":
        resource["capture_history"] = []
    elif bad == "timestamp":
        target["captured_at"] = "2026-12-13"
    elif bad == "size":
        target["byte_size"] += 1
    elif bad == "sha":
        request["changes"][key]["sha256"] = source["sha256"] = "0"*64
    elif bad == "date":
        request["changes"][key]["reference_date"] = source["reference_date"] = "2026-12-10"
    elif bad == "date-conflict":
        target["reference_date"] = "2026-12-10"
    elif bad == "same_id":
        target["capture_id"] = entries[0]["capture_id"]
    elif bad == "duplicate_capture":
        resource["capture_history"].append(deepcopy(target))
    elif bad == "manifest":
        path = capture_record_key(target)
        record = json.loads(evidence.client.objects[path])
        del record["capture_manifest"]
        evidence.client.objects[path] = json.dumps(record).encode()
    elif bad == "content":
        evidence.client.objects[object_key(target)] = b"?"*target["byte_size"]
    elif bad == "mime":
        target["content_type"] = "application/pdf"
    elif bad == "status":
        target["http_status"] = 404
    elif bad == "forged_time":
        target["captured_at"] = WHEN.replace(hour=11).isoformat()
    elif bad == "url":
        source["resource_url"] += "?moved"
        robot["resources"][source["resource_url"]] = resource
    with pytest.raises(ValueError):
        select_archive_inputs(request, state, evidence)


def test_bundle_member_substitution_cannot_survive_the_aggregate_pin(tmp_path):
    request, state, evidence, _ = _case(tmp_path, bundle=True)
    members = request["config"]["sources"][0]["resources"]
    members["A"], members["B"] = members["B"], members["A"]
    with pytest.raises(ValueError, match="bundle identity"):
        select_archive_inputs(request, state, evidence)
