"""Only a verified change in public evidence counts as a registry update."""
from copy import deepcopy
import gzip
import hashlib
import json
from urllib.parse import urlparse

import pytest

from test_public_history import fixture_registry, reconcile
from white_list_archive.publishing import public_snapshot, verified_outcome


def snapshot(registry, *, tag="old", mapped=False, alias="spezia"):
    published = {row["authority_key"] for row in registry["records"]}
    rows = [{"authority_key": "fixture", "mapped": True, "published": True},
            {"authority_key": alias, "mapped": mapped, "published": "la-spezia" in published}]
    directory = dict(meta=dict(authority_count=2, mapped_count=1 + mapped, published_count=len(published)),
                     prefectures=rows)
    bodies = {name: name.encode() for name in public_snapshot.FILES}
    bodies["registry.json"] = json.dumps(registry).encode()
    bodies["prefectures.json"] = json.dumps(directory).encode()
    manifest = dict(schema_version=1, repository=public_snapshot.REPOSITORY, release_tag="public-data-" + tag,
                    files={k: dict(bytes=len(v), sha256=hashlib.sha256(v).hexdigest()) for k, v in bodies.items()})
    return manifest, bodies


def measure(monkeypatch, old, new, *, corrupt_previous=False):
    calls = []

    def download(url, limit):
        calls.append(url)
        name = urlparse(url).path.split("/")[-1]
        if url.startswith(public_snapshot.PAGES_URL):
            return new[1][name]
        assert "/releases/download/public-data-old/" in url and name.endswith(".gz")
        return gzip.compress(b"tampered" if corrupt_previous else old[1][name[:-3]])

    monkeypatch.setattr(public_snapshot, "download", download)
    result = verified_outcome.verified_outcome(old[0], new[0])
    assert result["live_files_verified"] == new[0]["files"]
    assert sum(url.startswith(public_snapshot.PAGES_URL) for url in calls) == 5
    assert "Synthetic company" not in json.dumps(result) and "example.test" not in json.dumps(result)
    return result, calls


def test_recheck_and_new_tag_do_not_count_or_redownload(monkeypatch):
    before = snapshot(fixture_registry())
    for after in (before, snapshot(fixture_registry(), tag="new")):
        result, calls = measure(monkeypatch, before, after)
        assert result["state"] == "no_publication_delta" and len(calls) == 5


def test_directory_change_and_aliases_do_not_inflate_coverage(monkeypatch):
    before = snapshot(fixture_registry())
    after = snapshot(fixture_registry(), tag="new", mapped=True, alias="la-spezia")
    result, calls = measure(monkeypatch, before, after)
    assert result["state"] == "directory_only" and not result["registry_publication"]
    assert result["mapped_added"] == ["la-spezia"] and not result["roster_changed"]
    assert result["published_added"] == [] and result["after"]["published"] == 1
    assert len(calls) == 6 and calls[-1].endswith("prefectures.json.gz")


def test_parser_order_check_time_and_wrapper_changes_do_not_count(monkeypatch):
    changed = fixture_registry(sha="b" * 64, parser="2")
    changed["records"].reverse()
    changed["records"][0]["source_fields"] = {"physical_locator": "p10:r14"}
    changed["meta"]["sources"][0]["document_checked_at"] = "2026-12-01T10:00:00Z"
    result, _ = measure(monkeypatch, snapshot(fixture_registry()), snapshot(changed, tag="new"))
    assert not result["registry_publication"] and result["source_changes"] == {}


@pytest.mark.parametrize("day,statuses,expected", [
    ("2026-06-01", ("listed", "listed"), "observations_updated"),
    ("2026-06-15", ("pending", "listed"), "newer_edition_same_observations"),
    ("2026-05-01", ("listed", "listed"), "date_regressed"),
])
def test_refresh_same_counts_and_backdating(monkeypatch, day, statuses, expected):
    new = snapshot(fixture_registry(day, "b" * 64, statuses), tag="new")
    result, _ = measure(monkeypatch, snapshot(fixture_registry()), new)
    change = result["source_changes"]["fixture-combined"]
    assert change["kind"] == expected and change["before_count"] == change["after_count"] == 2
    assert result["registry_publication"] == (expected != "date_regressed")
    assert result["source_regressions"] == (["fixture-combined"] if expected == "date_regressed" else [])


def test_added_or_lost_sources_and_authorities(monkeypatch):
    base = fixture_registry()["records"]
    extra = deepcopy(base[0])
    extra.update(record_locator="extra:1", authority_key="la-spezia",
                 source_key="extra-combined", register_key="extra-register")
    old, new = snapshot(reconcile(base)), snapshot(reconcile(base + [extra]), tag="new", mapped=True, alias="la-spezia")
    result, _ = measure(monkeypatch, old, new)
    assert result["registry_publication"] and result["published_added"] == ["la-spezia"]
    assert result["after"]["source_presences"] == 3
    new[0]["release_tag"], old[0]["release_tag"] = "public-data-old", "public-data-new"
    loss, _ = measure(monkeypatch, new, old)
    assert loss["state"] == "regression" and loss["published_lost"] == ["la-spezia"]


def test_corrupt_previous_asset_or_incomplete_live_receipt_never_counts(monkeypatch):
    old = snapshot(fixture_registry())
    new = snapshot(fixture_registry(), tag="new", mapped=True)
    with pytest.raises(ValueError, match="integrity"):
        measure(monkeypatch, old, new, corrupt_previous=True)
    monkeypatch.setattr(public_snapshot, "verify_live", lambda *a, **k: {"live_files_verified": {}})
    with pytest.raises(ValueError, match="Incomplete"):
        measure(monkeypatch, old, new)
