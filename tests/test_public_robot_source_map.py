"""The source directory is independent of the approved publication baseline."""
import csv
import json

import pytest

from white_list_archive.publishing import public_robots as directory


def test_directory_reconciles_every_scope_without_changing_publication():
    catalog = json.loads(directory.CATALOG.read_text())
    selected = directory._selected_public_sources()
    robots = directory.public_directory(catalog)
    directory.validate_public_robots(robots)
    mapped = {r["authority_key"]: r["source_map"] for r in robots["robots"]}
    assert len(mapped) == len(catalog["robots"]) == 106
    with (directory.SOURCE_REGISTRY / "verified_primary_pages.csv").open() as stream:
        verified = {row["authority_key"] for row in csv.DictReader(stream)}
    assert {key for key, items in mapped.items() if all(s["applicant"] for s in items)} == verified
    for robot, public in zip(catalog["robots"], robots["robots"], strict=True):
        assert public["selected_public_sources"] == selected[robot["authority_key"]]
        assert public["population_mapping_reviewed"] == robot["population_mapping_reviewed"]
        scopes = public["source_map"]
        assert scopes and len(scopes) == len({s["regime_code"] for s in scopes})
        for item in scopes:
            assert set(item) == {"regime_code", "listed", "applicant", "combined", "checked_on",
                                 "review", "document", "sha256"}
            assert item["listed"]
            for role in ("listed", "applicant"):
                assert len(item[role]) == len(set(item[role]))
                assert set(item[role]) <= set(robot["landing_pages"])
            assert bool(item["review"]) != bool(item["applicant"])
            if item["review"]:
                assert not item["combined"]
                assert bool(item["document"]) == bool(item["sha256"])
    assert len(mapped["bologna"]) == 2
    assert len(mapped["ascoli-piceno"][0]["listed"]) == 1
    assert not mapped["parma"][0]["combined"]
    assert mapped["cosenza"][0]["combined"]
    assert mapped["potenza"][0]["applicant"] == ["https://www.utgpotenza.it/_whitelist.php"]
    robots["robots"][0]["source_map"][0]["review"] = "tampered"
    with pytest.raises(ValueError):
        directory.validate_public_robots(robots)


@pytest.fixture
def inventory(monkeypatch):
    legacy = "https://prefettura.interno.gov.it/it/prefetture/test/white-list"
    pending = "https://prefettura.interno.gov.it/it/prefetture/other/white-list"
    robots = [{"authority_key": "test", "landing_pages": [legacy]},
              {"authority_key": "other", "landing_pages": [pending]}]
    primary = [dict(authority_key="test", verification_status="verified",
                    landing_url=legacy, verification_date="2026-01-02")]
    sources = [dict(authority_key="test", source_series_key=role, population_scope=role,
                    regime_code="WL-REGIME-L190-2012", series_url=legacy,
                    resource_resolution_status="landing_page_resolved", verified_date=day)
               for role, day in (("applicant", "2026-03-04"), ("listed", "2026-01-02"))]
    reviews = [dict(authority_key="other", listed_url=pending, regime_code="WL-REGIME-L190-2012",
                    document_url="https://prefettura.interno.gov.it/sites/default/files/0/list.pdf",
                    sha256="d"*64, checked_on="2026-12-26", review="Domande da verificare.")]
    rows = {"verified_primary_pages.csv": primary, "source_series_inventory.csv": sources,
            "pending_source_reviews.csv": reviews}
    monkeypatch.setattr(directory, "_source_rows", rows.__getitem__)
    return robots, primary, sources, reviews


def test_shared_page_and_superseded_pending_review(inventory):
    robots, primary, sources, reviews = inventory
    current = directory._source_maps(robots)
    assert current["test"][0]["listed"] == current["test"][0]["applicant"]
    assert current["test"][0]["combined"] is False
    assert current["test"][0]["checked_on"] == "2026-03-04"
    assert current["other"][0]["applicant"] == []
    assert current["other"][0]["sha256"] == "d"*64
    page = reviews[0]["listed_url"]
    primary.append(dict(primary[0], authority_key="other", landing_url=page))
    sources.append(dict(sources[0], authority_key="other", series_url=page,
                        source_series_key="other-combined", population_scope="listed_and_applicant"))
    reviews[0]["listed_url"] = "https://obsolete.invalid"
    projected = directory._source_maps(robots)["other"]
    assert projected == [dict(regime_code="WL-REGIME-L190-2012", listed=[page], applicant=[page],
                              combined=True, checked_on="2026-03-04", review="", document="", sha256="")]


@pytest.mark.parametrize("index,field,value", [
    (1, "verification_status", "unknown"), (1, "landing_url", "https://not-official.invalid"),
    (2, "verified_date", "2026-02-29"), (2, "population_scope", "operational_mixed"),
    (2, "resource_resolution_status", "unresolved"), (2, "regime_code", "WL-REGIME-OTHER"),
    (3, "document_url", "https://other.invalid/sites/default/files/a.pdf"),
    (3, "document_url", "https://prefettura.interno.gov.it/sites/default/files/../x"),
    (3, "document_url", ""), (3, "sha256", "z"*64), (3, "review", "<img>"),
    (3, "listed_url", "https://prefettura.interno.gov.it/it/prefetture/test/white-list"),
])
def test_bad_provenance_never_reaches_public_map(inventory, index, field, value):
    inventory[index][0][field] = value
    with pytest.raises(ValueError):
        directory._source_maps(inventory[0])


def test_incomplete_or_duplicate_pending_reviews_are_rejected(inventory):
    robots, _, _, reviews = inventory
    reviews.append(reviews[0])
    with pytest.raises(ValueError):
        directory._source_maps(robots)
    reviews.clear()
    with pytest.raises(ValueError):
        directory._source_maps(robots)


def test_live_map_compares_both_files_and_retries_only_the_public_origin(tmp_path, monkeypatch):
    from white_list_archive.publishing import public_snapshot
    import hashlib

    folder = tmp_path / "public-site"
    folder.mkdir()
    reader = b"/* reader */"
    (folder / "robots.js").write_bytes(reader)
    monkeypatch.setattr(directory, "ROOT", tmp_path)
    body = directory.render_directory()
    profiles = json.loads(body)["robots"]
    pending = sorted(r["authority_key"] for r in profiles if any(not e["applicant"] for e in r["source_map"]))
    calls = []

    def fetch(url, size):
        assert url.startswith(public_snapshot.PAGES_URL)
        calls.append(url)
        expected = reader if "/robots.js?" in url else body
        assert size == len(expected)
        return b"old" if len(calls) == 1 else expected

    monkeypatch.setattr(public_snapshot, "download", fetch)
    monkeypatch.setattr(directory.time, "sleep", lambda delay: None)
    with pytest.raises(ValueError, match="Unexpected public portal"):
        directory.verify_live("https://example.invalid/")
    assert not calls
    receipt = directory.verify_live(public_snapshot.PAGES_URL)
    assert len(calls) == 3
    assert receipt["pending"] == pending
    assert receipt["mapped"] == len(profiles) - len(pending)
    assert receipt["scopes"] == sum(len(r["source_map"]) for r in profiles)
    assert receipt["complete_scopes"] == sum(bool(s["applicant"]) for r in profiles for s in r["source_map"])
    assert receipt["files"] == {"data/robots.json": hashlib.sha256(body).hexdigest(),
                                "robots.js": hashlib.sha256(reader).hexdigest()}
    for failed in ("robots.js?", "data/robots.json?"):
        monkeypatch.setattr(public_snapshot, "download",
                            lambda url, size: b"old" if failed in url else fetch(url, size))
        with pytest.raises(ValueError, match="Live source directory mismatch"):
            directory.verify_live(public_snapshot.PAGES_URL)
