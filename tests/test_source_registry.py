from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from white_list_archive.acquisition.national_index import parse_national_index_html

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data/source_registry"

# Identity pins for public-data-44159882124-1. Equal counts must not conceal
# a lost authority, and later releases may add any reviewed territorial key.
NOVEMBER_SELECTION = set("""
    agrigento alessandria ancona aosta arezzo ascoli-piceno asti avellino bari
    barletta-andria-trani belluno benevento bergamo biella bologna bolzano-bozen
    brescia brindisi cagliari caltanissetta campobasso caserta catania catanzaro
    chieti como cosenza cremona crotone cuneo enna fermo ferrara firenze foggia
    forli-cesena frosinone genova gorizia grosseto imperia laquila lecce lecco
    lodi lucca macerata matera messina milano modena napoli padova palermo
    parma perugia pesaro-e-urbino pescara piacenza pisa pistoia pordenone
    potenza prato ravenna roma sassari siracusa taranto torino trapani trento
    udine viterbo
""".split())


def _read_csv(name: str) -> list[dict[str, str]]:
    with (REGISTRY / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_territorial_authority_seed_is_complete_and_unique():
    rows = _read_csv("territorial_authorities.csv")
    assert len(rows) == 106
    keys = [row["authority_key"] for row in rows]
    assert len(set(keys)) == 106
    assert all(key == key.strip() and " " not in key for key in keys)

    types = Counter(row["office_type"] for row in rows)
    assert types == {
        "prefettura_utg": 103,
        "government_commissariat": 2,
        "valle_d_aosta_special": 1,
    }
    assert len({row["region"] for row in rows}) == 20


def test_verified_primary_pages_reference_seeded_authorities():
    authorities = {row["authority_key"] for row in _read_csv("territorial_authorities.csv")}
    pages = _read_csv("verified_primary_pages.csv")
    verified = {row["authority_key"] for row in pages}
    ledger = json.loads((ROOT / "data/monitoring/national_coverage.json").read_bytes())
    selected = {row["authority_key"] for row in ledger["prefectures"] if row["selected_public_sources"]}
    assert NOVEMBER_SELECTION <= selected <= verified <= authorities
    # Additional verified pages as of 11 December. Discovery alone does not
    # make them public, nor should a later selection invalidate this test.
    assert {"reggio-calabria", "rovigo", "salerno", "savona", "vicenza"} <= verified
    assert len(verified) == len(pages)
    assert all(row["verification_status"] == "verified" for row in pages)
    assert all(row["landing_url"].startswith("https://") for row in pages)


def test_national_index_aliases_require_verified_sources_or_exact_robot_landing_urls():
    authorities = {row["authority_key"] for row in _read_csv("territorial_authorities.csv")}
    verified = {row["authority_key"] for row in _read_csv("verified_primary_pages.csv")}
    aliases = _read_csv("national_index_authority_aliases.csv")

    assert len({row["national_index_key"] for row in aliases}) == len(aliases)
    assert all(row["national_index_key"] and row["catalog_authority_key"] and row["reason"] for row in aliases)
    assert {row["catalog_authority_key"] for row in aliases} <= authorities
    robots = json.loads((REGISTRY / "prefecture_robots.json").read_bytes())["robots"]
    series = {row["authority_key"] for row in _read_csv("source_series_inventory.csv")}
    assert {"bolzano-bozen", "pesaro-e-urbino"} <= verified
    for row in aliases:
        key = row["catalog_authority_key"]
        if key not in verified:
            assert key not in series
            landing = f"https://prefettura.interno.gov.it/it/prefetture/{row['national_index_key']}/evidenza/white-list"
            assert [r["authority_key"] for r in robots if landing in r["landing_pages"]] == [key]
    assert any(
        row["national_index_key"] == "pesaro-urbino" and row["catalog_authority_key"] == "pesaro-e-urbino"
        for row in aliases
    )


def test_pilot_profiles_are_diverse_and_reference_verified_pages():
    verified = {row["authority_key"] for row in _read_csv("verified_primary_pages.csv")}
    profiles = _read_csv("pilot_source_profiles.csv")
    assert len(profiles) == 10
    assert {row["authority_key"] for row in profiles} <= verified
    assert len({row["publication_model"] for row in profiles}) >= 6


def test_source_series_inventory_is_evidence_backed_and_normalised():
    authorities = {row["authority_key"] for row in _read_csv("territorial_authorities.csv")}
    verified = {row["authority_key"] for row in _read_csv("verified_primary_pages.csv")}
    series = _read_csv("source_series_inventory.csv")

    # Historical lower bound from the 11 December source inventory.
    assert len(series) >= 156
    keys = [row["source_series_key"] for row in series]
    assert len(keys) == len(set(keys))
    assert all(key == key.strip() and " " not in key for key in keys)
    assert {row["authority_key"] for row in series} <= authorities
    assert {row["authority_key"] for row in series} == verified
    assert all(row["series_url"].startswith("https://") for row in series)
    assert {row["regime_code"] for row in series} <= {
        "WL-REGIME-L190-2012",
        "WL-REGIME-ER-SISMA-2012",
    }
    assert "bologna-post-sisma-listed" in keys
    assert "ascoli-piceno-listed-by-sector" in keys
    assert "cosenza-combined" in keys


def test_national_index_parser_extracts_real_links_from_table_fixture():
    fixture = (ROOT / "tests/fixtures/national_index_sample.html").read_text(encoding="utf-8")
    page = "https://prefettura.interno.gov.it/it/white-list-nazionale?page=0"
    entries = parse_national_index_html(fixture, page)
    assert [entry.jurisdiction_name for entry in entries] == ["Aosta", "Milano", "Trento"]
    assert entries[0].white_list_url.startswith("https://www.regione.vda.it/")
    assert entries[1].white_list_url == "https://prefettura.interno.gov.it/it/prefetture/milano/evidenza/white-list"
    assert entries[2].title == "WHITE LIST"


def test_salerno_has_two_distinct_reviewed_archive_series():
    from white_list_archive.persistence.source_series_registration import (
        reviewed_source_series_context,
    )

    expected = {
        "salerno-applicants": ("applicant", "all"),
        "salerno-listed-by-sector": ("listed", "per_sector"),
    }
    salerno_rows = {
        row["source_series_key"]: row
        for row in _read_csv("source_series_inventory.csv")
        if row["authority_key"] == "salerno"
    }
    assert set(salerno_rows) == set(expected)
    for key, (population, sector) in expected.items():
        row = salerno_rows[key]
        assert row["population_scope"] == population
        assert row["sector_scope"] == sector
        assert row["series_url"] == (
            "https://prefettura.interno.gov.it/it/prefetture/salerno/evidenza/white-list"
        )
        assert row["resource_resolution_status"] == "linked_application_resolved"
        context = reviewed_source_series_context(
            key,
            authority_csv=REGISTRY / "territorial_authorities.csv",
            series_csv=REGISTRY / "source_series_inventory.csv",
        )
        assert (context.authority_key, context.regime_code, context.source_series_key) == (
            "salerno", "WL-REGIME-L190-2012", key,
        )
