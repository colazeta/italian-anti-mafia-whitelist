from copy import deepcopy
from datetime import date
import json
import re
from pathlib import Path

import pytest

from white_list_archive.acquisition.prefecture_robots import generate_catalog
from white_list_archive.publishing.publication_handoff import _digest

ROOT = Path(__file__).resolve().parents[1]
PINNED = {
    "taranto-listed": {
        "sha256": "013cc91b1a62e353e77ab0e773299b6c0ed25c930d9d26d9bd62ec4613ed9396",
        "semantic_sha256": "80fd32841490c1c72845fb394c8fab796d95b3e6f481a51951824f0d0c29a19b",
        "records_sha256": "c7bc0802534ccfa65e9b01d46727af52362c5bf6b64d40ee15dadf114fc6d524",
        "count": 383, "statuses": {"listed": 183, "renewal_update_in_progress": 200},
        "parser": "taranto_html_listed",
    },
    "taranto-applicants": {
        "sha256": "c873e011a424e278f91a1bf80abec69282fc5ea53d310aa7118e49693c81c970",
        "semantic_sha256": "1b51bb0dda7e0e001435351e07ce60b11d982afd2cf5cdb07373034da2b2e033",
        "records_sha256": "534b016ae55363ae802d646c0c2da35cfe74e4f8b0f0695766f77bd1647c183c",
        "count": 226, "statuses": {"pending": 226}, "parser": "taranto_html_applicants",
    },
}


PUBLICATION = ROOT / "data/publication"
REQUESTS = PUBLICATION / "archive_replay_requests"
NOVEMBER = REQUESTS / "taranto-2026-11-06.json"


def test_taranto_november_evidence_remains_exact():
    # Keep the whole original decision pinned, including its parser versions,
    # baseline and descriptor hashes, even after the active intent changes.
    request = json.loads(NOVEMBER.read_text())
    assert _digest(request) == "54c217289f386dc9080dc026adce89182ccac0f5af03ec79f75863ebd1b2d9b1"
    publication = request["publication"]
    assert publication["baseline_manifest_sha256"] == "892a2825c45f373c2702715ca23469c0e56901166dc3dcab3fcc7c97fa4166e3"
    assert publication["review_document"] == "docs/sources/taranto-publication-review-2026-11-06.md"
    document = (ROOT / publication["review_document"]).read_text()
    sources = {s["source_key"]: s for s in request["config"]["sources"]}
    for key, pin in PINNED.items():
        assert sources[key]["semantic_sha256"] == pin["semantic_sha256"]
        assert sources[key]["expected_source_rows"] == pin["count"]
        assert sources[key]["reference_date"] == sources[key]["last_source_update"] == "2026-11-06"
        assert request["changes"][key] == {
            **{k: v for k, v in pin.items() if k != "semantic_sha256"}, "reference_date": "2026-11-06"}
        for field in ("sha256", "semantic_sha256", "records_sha256"):
            assert pin[field] in document


def assert_current(config, selected, intent, preserved, ledger, catalog, requests, root):
    sources = {s["source_key"]: s for s in config["sources"]}
    assert len(sources) == len(config["sources"])
    pair = {key: s for key, s in sources.items() if s["authority_key"] == "taranto"}
    assert pair.keys() == PINNED.keys()
    assert intent["source_config_sha256"] == _digest(config)
    assert re.fullmatch("[0-9a-f]{64}", intent["baseline_manifest_sha256"])
    assert (root / intent["review_document"]).is_file()
    changes = set(intent["changes"])
    assert changes and changes <= sources.keys()
    assert len(preserved) == len(set(preserved))
    # Selector-only promotion can precede explicit preservation enrolment.
    pending = intent["baseline_manifest_sha256"] == _digest(selected)
    unchanged = sources.keys() - changes
    assert set(preserved) == unchanged or (not pending and set(preserved) == sources.keys())
    assert ledger["selected_publication"]["release_tag"] == selected["release_tag"]
    assert ledger["selected_publication"]["registry_sha256"] == selected["files"]["registry.json"]["sha256"]
    authority = next(r for r in ledger["prefectures"] if r["authority_key"] == "taranto")
    published = {s["source_key"]: s for s in authority["selected_public_sources"]}
    robot = next(r for r in catalog["robots"] if r["authority_key"] == "taranto")
    assert {s["source_key"]: s["approved_sha256"] for s in robot["sources"]} == {
        key: source["sha256"] for key, source in pair.items()}

    for key, source in pair.items():
        # A successor needs its own independent replay pins and dossier.
        # Neither the source key nor a date alone identifies an edition.
        matches = [r for r in requests if "publication" in r and source in r["config"]["sources"]]
        if key in changes:
            matches = [r for r in matches if r["publication"]["review_document"] == intent["review_document"]]
        assert len(matches) == 1
        request, = matches
        review = request["publication"]
        assert re.fullmatch(r"docs/sources/[A-Za-z0-9_-]+\.md", review["review_document"])
        document = (root / review["review_document"]).read_text()
        profile = request["changes"][key]
        assert source["register_key"] == "taranto-ordinary"
        assert source["population_scope"] == ("listed" if key == "taranto-listed" else "applicant")
        assert source["approval_mode"] == "semantic_sha256"
        assert source["parser"] == PINNED[key]["parser"]
        assert f'{source["parser"]}@{request["parser_versions"][key]}' in document
        assert source["last_source_update"] == source["reference_date"]
        assert date.fromisoformat(source["reference_date"]) >= date(2026, 11, 6)
        assert all(profile[k] == source[k] for k in ("sha256", "reference_date", "parser"))
        assert type(profile["count"]) is int and type(source["expected_source_rows"]) is int
        assert all(type(n) is int and n > 0 for n in profile["statuses"].values())
        assert source["expected_source_rows"] == profile["count"] == sum(profile["statuses"].values()) > 0
        for digest in (source["sha256"], source["semantic_sha256"], profile["records_sha256"]):
            assert re.fullmatch("[0-9a-f]{64}", digest) and digest in document
        if key in changes:
            # reconcile() may re-pin the selected manifest and composed
            # national config after a proven unrelated publication. The
            # reviewed changes and all documentary pins must be identical.
            assert intent == {**review, "changes": request["changes"],
                              "baseline_manifest_sha256": intent["baseline_manifest_sha256"],
                              "source_config_sha256": _digest(config)}
        if pending and key in changes:
            assert source["reference_date"] >= published[key]["reference_date"]
        else:
            for field in ("register_key", "population_scope", "sha256", "reference_date", "parser"):
                assert published[key][field] == source[field]


def test_current_taranto_profile_and_robot_catalogue():
    catalog = json.loads((ROOT / "data/source_registry/prefecture_robots.json").read_text())
    assert catalog == generate_catalog(ROOT)
    assert_current(
        json.loads((PUBLICATION / "multi_prefecture_pilot.json").read_text()),
        json.loads((PUBLICATION / "public_snapshot.json").read_text()),
        json.loads((PUBLICATION / "incremental_release_intent.json").read_text()),
        json.loads((PUBLICATION / "preserved_public_sources.json").read_text()),
        json.loads((ROOT / "data/monitoring/national_coverage.json").read_text()),
        catalog, [json.loads(p.read_text()) for p in REQUESTS.rglob("*.json")], ROOT)


def test_same_keys_need_new_documentary_pins(tmp_path):
    previous = json.loads(NOVEMBER.read_text())
    successor = deepcopy(previous)
    config = deepcopy(previous["config"])
    config["sources"].append({"source_key": "unrelated", "authority_key": "other"})
    selected = {"release_tag": "synthetic-old", "files": {"registry.json": {"sha256": "0"*64}}}
    ledger = {"selected_publication": {"release_tag": selected["release_tag"], "registry_sha256": "0"*64},
              "prefectures": [{"authority_key": "taranto", "selected_public_sources": previous["config"]["sources"]}]}
    robot = {"authority_key": "taranto", "sources": []}
    document = tmp_path / "docs/sources/synthetic.md"
    document.parent.mkdir(parents=True)
    evidence = []
    for source in successor["config"]["sources"]:
        key = source["source_key"]
        source.update(sha256=_digest([key, "raw"]), semantic_sha256=_digest([key, "semantic"]),
                      reference_date="2026-12-01", last_source_update="2026-12-01")
        profile = successor["changes"][key]
        profile.update(sha256=source["sha256"], records_sha256=_digest([key, "records"]),
                       reference_date=source["reference_date"])
        robot["sources"].append({"source_key": key, "approved_sha256": source["sha256"]})
        evidence.extend([source["sha256"], source["semantic_sha256"], profile["records_sha256"],
                         source["parser"] + "@1"])
    document.write_text("\n".join(evidence))
    config["sources"][:2] = deepcopy(successor["config"]["sources"])
    successor["publication"].update(baseline_manifest_sha256=_digest(selected),
                                    source_config_sha256=_digest(config),
                                    review_document="docs/sources/synthetic.md")
    intent = {**successor["publication"], "changes": deepcopy(successor["changes"])}
    args = (config, selected, intent, ["unrelated"], ledger, {"robots": [robot]}, [previous, successor], tmp_path)
    assert_current(*args)
    successor["publication"].update(baseline_manifest_sha256="b"*64, source_config_sha256="c"*64)
    assert_current(*args)
    with pytest.raises(AssertionError):
        assert_current(*args[:5], {"robots": [{"authority_key": "taranto", "sources": []}]}, *args[6:])
    with pytest.raises(AssertionError):
        assert_current(*args[:3], [s["source_key"] for s in config["sources"]], *args[4:])
    intent["changes"]["taranto-listed"]["records_sha256"] = "0"*64
    with pytest.raises(AssertionError):
        assert_current(*args)
    successor["changes"]["taranto-listed"]["records_sha256"] = "0"*64
    with pytest.raises(AssertionError):
        assert_current(*args)  # Coordinated request and intent drift still disagrees with the dossier.
