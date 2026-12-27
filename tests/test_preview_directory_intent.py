"""Offline five-file fixtures. No selected registry data are needed in CI."""
import hashlib
import json
from pathlib import Path

import pytest

from white_list_archive.acquisition.national_index import NationalIndexEntry, NATIONAL_INDEX_URL
from white_list_archive.publishing import (
    public_national_build as build, public_national_registry as registry, public_snapshot as snapshot,
)

NOTE = "docs/sources/verified-towns.md"


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import preview_directory_intent as cli

    sources = tmp_path / "data/source_registry"
    publication = tmp_path / "data/publication"
    selected = tmp_path / "selected"
    for folder in (sources, publication, selected, (tmp_path / NOTE).parent):
        folder.mkdir(parents=True)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(build, "SOURCE_REGISTRY", sources)
    (tmp_path / NOTE).write_text("Review")
    (publication / "multi_prefecture_pilot.json").write_text('{"sources":[]}')
    (sources / "national_index_authority_aliases.csv").write_text("national_index_key,catalog_authority_key\n")
    keys = [f"town-{i:03d}" for i in range(106)]
    (sources / "territorial_authorities.csv").write_text("authority_key\n" + "\n".join(keys))
    pages, series = sources / "verified_primary_pages.csv", sources / "source_series_inventory.csv"
    pages.write_text("authority_key,landing_url,verification_status,verification_date\n")
    series.write_text("authority_key,source_series_key,series_url,publication_model,regime_code,"
                      "population_scope,resource_resolution_status,verified_date\n")
    entries = [NationalIndexEntry(key, "List", f"https://prefettura.interno.gov.it/it/prefetture/{key}/list",
                                  NATIONAL_INDEX_URL) for key in keys]
    before = registry.build_prefecture_index({"sources": []}, pages, series, entries=entries)
    (selected / "prefectures.json").write_text(json.dumps(before))
    registry.write_prefecture_csv(before, selected / "prefectures.csv")
    for name in ("history.json", "registry.csv", "registry.json"):
        (selected / name).write_bytes(b"fixture only")
    manifest = snapshot.pack(selected, tmp_path / "packed", "public-data-synthetic")
    (publication / "public_snapshot.json").write_text(json.dumps(manifest))
    with pages.open("a") as p, series.open("a") as s:
        for entry in entries[:2]:
            key, url = entry.jurisdiction_name, entry.white_list_url
            p.write(f"{key},{url},verified,2026-12-26\n")
            s.write(f"{key},{key}-all,{url},document,ordinary,listed_and_applicant,"
                    "landing_page_resolved,2026-12-26\n")
    return cli, selected, keys[:2]


def test_preview_is_exact_and_read_only(local, capsys):
    cli, selected, keys = local
    path = cli.ROOT / "data/publication/directory_release_intent.json"
    path.write_text("unchanged")
    before = {p: p.read_bytes() for p in selected.iterdir()}
    intent, body = cli.preview(selected, keys, NOTE)
    assert intent["csv_sha256"] == hashlib.sha256(body).hexdigest()
    assert intent["mapped_authorities"] == keys and body.count(b"source_mapped") == 2
    assert cli.main(["--selected-data", str(selected), "--authority", keys[1],
                     "--authority", keys[0], "--review-document", NOTE]) == 0
    output = capsys.readouterr()
    assert output.out == json.dumps(intent, indent=2) + "\n"
    assert f"5/5 selected files verified. prefectures.csv {len(body)} bytes" in output.err
    assert "fixture only" not in output.out + output.err
    assert before == {p: p.read_bytes() for p in selected.iterdir()}
    assert path.read_text() == "unchanged"


@pytest.mark.parametrize("name", sorted(snapshot.FILES))
def test_every_pin_required(local, name, capsys):
    cli, selected, keys = local
    (selected / name).write_bytes(b"restricted body")
    assert cli.main(["--selected-data", str(selected), "--authority", keys[0],
                     "--authority", keys[1], "--review-document", NOTE]) == 1
    output = capsys.readouterr()
    assert not output.out and "restricted body" not in output.err


def test_rejects_bad_scope_review_path_and_population(local):
    cli, selected, keys = local
    for wrong in ([], keys[:1], keys + [keys[0]], keys + ["other"]):
        with pytest.raises(ValueError):
            cli.preview(selected, wrong, NOTE)
    link = cli.ROOT / "docs/sources/link.md"
    link.symlink_to(cli.ROOT / NOTE)
    for wrong in ("docs/sources/link.md", "docs/sources/missing.md", "./" + NOTE,
                  str(cli.ROOT / NOTE), "docs/sources/../sources/verified-towns.md"):
        with pytest.raises(ValueError):
            cli.preview(selected, keys, wrong)
    series = build.SOURCE_REGISTRY / "source_series_inventory.csv"
    series.write_text(series.read_text().replace("listed_and_applicant", "listed", 1))
    with pytest.raises(ValueError, match="populations"):
        cli.preview(selected, keys, NOTE)
