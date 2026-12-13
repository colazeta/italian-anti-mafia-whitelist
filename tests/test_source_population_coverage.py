from collections import Counter
from pathlib import Path

from white_list_archive.acquisition.source_population_coverage import (
    TARGET_POPULATIONS,
    _read_csv,
    build_coverage,
)

ROOT = Path(__file__).resolve().parents[1]


def _report():
    return build_coverage(
        _read_csv(ROOT / "data/source_registry/verified_primary_pages.csv"),
        _read_csv(ROOT / "data/source_registry/source_series_inventory.csv"),
    )


def test_every_verified_scope_accounts_for_both_logical_populations():
    report = _report()
    registry = ROOT / "data/source_registry"
    verified = {row["authority_key"] for row in _read_csv(registry / "verified_primary_pages.csv")}
    inventory = _read_csv(registry / "source_series_inventory.csv")
    scopes = {(row["authority_key"], row["regime_code"]) for row in inventory}
    assert {(key, "WL-REGIME-L190-2012") for key in verified} <= scopes
    assert {key for key, _ in scopes} == verified
    assert report["verified_authority_count"] == len(verified)
    assert report["register_scope_count"] == report["complete_register_scope_count"] == len(scopes)
    assert report["incomplete_register_scope_count"] == 0
    assert Counter((r["authority_key"], r["regime_code"]) for r in report["scopes"]) == Counter(scopes)
    assert all(r["source_population_complete"] for r in report["scopes"])

    assert set(TARGET_POPULATIONS) == {"listed", "applicant"}
    expected = Counter((key, regime, target) for key, regime in scopes for target in TARGET_POPULATIONS)
    assert Counter((r["authority_key"], r["regime_code"], r["population_target"])
                   for r in report["rows"]) == expected
    sources = {r["source_series_key"]: r for r in inventory}
    for row in report["rows"]:
        assert row["covering_series_keys"]
        for key in row["covering_series_keys"]:
            source = sources[key]
            assert source["authority_key"] == row["authority_key"]
            assert source["regime_code"] == row["regime_code"]
            assert source["population_scope"] in {row["population_target"], "listed_and_applicant"}


def test_new_regime_cannot_borrow_applicants_from_the_ordinary_register():
    pages = [{"authority_key": "fixture"}]
    ordinary = dict(authority_key="fixture", regime_code="WL-REGIME-L190-2012",
                    population_scope="listed_and_applicant", source_series_key="ordinary")
    listed = dict(authority_key="fixture", regime_code="WL-REGIME-ER-SISMA-2012",
                  population_scope="listed", source_series_key="extra-listed")
    partial = build_coverage(pages, [ordinary, listed])
    assert partial["complete_register_scope_count"] == partial["incomplete_register_scope_count"] == 1
    missing = [row for row in partial["rows"] if row["coverage_status"] == "UNRESOLVED_REQUIRES_REVIEW"]
    assert [(r["regime_code"], r["population_target"], r["covering_series_keys"]) for r in missing] == [
        (listed["regime_code"], "applicant", [])
    ]
    applicant = dict(listed, population_scope="applicant", source_series_key="extra-applicant")
    complete = build_coverage(pages, [ordinary, listed, applicant])
    assert complete["complete_register_scope_count"] == 2
    assert complete["incomplete_register_scope_count"] == 0


def test_combined_series_satisfies_both_targets_without_duplication():
    report = _report()
    cosenza = [
        row
        for row in report["rows"]
        if row["authority_key"] == "cosenza"
        and row["regime_code"] == "WL-REGIME-L190-2012"
    ]
    assert {row["population_target"] for row in cosenza} == {"listed", "applicant"}
    assert {row["coverage_status"] for row in cosenza} == {"COVERED_COMBINED_SERIES"}
    assert all(row["covering_series_keys"] == ["cosenza-combined"] for row in cosenza)

    ancona = [
        row
        for row in report["rows"]
        if row["authority_key"] == "ancona"
        and row["regime_code"] == "WL-REGIME-L190-2012"
    ]
    assert {row["coverage_status"] for row in ancona} == {"COVERED_COMBINED_SERIES"}
    assert all(row["covering_series_keys"] == ["ancona-combined"] for row in ancona)

    enna = [
        row
        for row in report["rows"]
        if row["authority_key"] == "enna"
        and row["regime_code"] == "WL-REGIME-L190-2012"
    ]
    assert {row["population_target"] for row in enna} == {"listed", "applicant"}
    assert {row["coverage_status"] for row in enna} == {"COVERED_COMBINED_SERIES"}
    assert all(row["covering_series_keys"] == ["enna-combined"] for row in enna)

    forli = [
        row
        for row in report["rows"]
        if row["authority_key"] == "forli-cesena"
        and row["regime_code"] == "WL-REGIME-L190-2012"
    ]
    assert {row["coverage_status"] for row in forli} == {"COVERED_COMBINED_SERIES"}
    assert all(row["covering_series_keys"] == ["forli-cesena-combined"] for row in forli)

    sassari = [
        row
        for row in report["rows"]
        if row["authority_key"] == "sassari"
        and row["regime_code"] == "WL-REGIME-L190-2012"
    ]
    assert {row["coverage_status"] for row in sassari} == {"COVERED_COMBINED_SERIES"}
    assert all(row["covering_series_keys"] == ["sassari-combined"] for row in sassari)

    milano = [
        row
        for row in report["rows"]
        if row["authority_key"] == "milano"
        and row["regime_code"] == "WL-REGIME-L190-2012"
    ]
    assert {row["coverage_status"] for row in milano} == {"COVERED_COMBINED_SERIES"}
    assert all(row["covering_series_keys"] == ["milano-combined"] for row in milano)

    cremona = [
        row
        for row in report["rows"]
        if row["authority_key"] == "cremona"
        and row["regime_code"] == "WL-REGIME-L190-2012"
    ]
    assert {row["coverage_status"] for row in cremona} == {"COVERED_COMBINED_SERIES"}
    assert all(row["covering_series_keys"] == ["cremona-combined"] for row in cremona)

    ravenna = [
        row
        for row in report["rows"]
        if row["authority_key"] == "ravenna"
        and row["regime_code"] == "WL-REGIME-L190-2012"
    ]
    assert {row["population_target"] for row in ravenna} == {"listed", "applicant"}
    assert {row["coverage_status"] for row in ravenna} == {"COVERED_COMBINED_SERIES"}
    assert all(row["covering_series_keys"] == ["ravenna-combined"] for row in ravenna)


def test_separate_series_and_unresolved_gaps_are_distinguished():
    report = _report()
    agrigento = {
        row["population_target"]: row
        for row in report["rows"]
        if row["authority_key"] == "agrigento"
    }
    assert agrigento["listed"]["coverage_status"] == "COVERED_SEPARATE_SERIES"
    assert agrigento["applicant"]["coverage_status"] == "COVERED_SEPARATE_SERIES"

    unresolved = {
        row["authority_key"]
        for row in report["scopes"]
        if not row["source_population_complete"]
    }
    assert unresolved == set()


def test_recently_resolved_current_pages_cover_both_populations():
    report = _report()
    for authority in (
        "bari",
        "udine",
        "crotone",
        "cuneo",
        "fermo",
        "grosseto",
        "imperia",
        "lucca",
        "macerata",
        "trapani",
        "palermo",
        "matera",
        "siracusa",
        "viterbo",
    ):
        rows = {
            row["population_target"]: row
            for row in report["rows"]
            if row["authority_key"] == authority
        }
        assert set(rows) == {"listed", "applicant"}
        assert rows["listed"]["coverage_status"] == "COVERED_SEPARATE_SERIES"
        assert rows["applicant"]["coverage_status"] == "COVERED_SEPARATE_SERIES"
        assert rows["listed"]["covering_series_keys"] == [f"{authority}-listed"]
        assert rows["applicant"]["covering_series_keys"] == [f"{authority}-applicants"]


def test_bologna_special_register_is_a_separate_completeness_scope():
    report = _report()
    bologna = [row for row in report["scopes"] if row["authority_key"] == "bologna"]
    assert {row["regime_code"] for row in bologna} == {
        "WL-REGIME-L190-2012",
        "WL-REGIME-ER-SISMA-2012",
    }
    assert all(row["listed_status"] == "COVERED_SEPARATE_SERIES" for row in bologna)
    assert all(row["applicant_status"] == "COVERED_SEPARATE_SERIES" for row in bologna)
    assert all(row["source_population_complete"] for row in bologna)


def test_modena_special_register_is_a_separate_completeness_scope():
    report = _report()
    modena = [row for row in report["scopes"] if row["authority_key"] == "modena"]
    assert {row["regime_code"] for row in modena} == {
        "WL-REGIME-L190-2012",
        "WL-REGIME-ER-SISMA-2012",
    }
    assert all(row["listed_status"] == "COVERED_SEPARATE_SERIES" for row in modena)
    assert all(row["applicant_status"] == "COVERED_SEPARATE_SERIES" for row in modena)
    assert all(row["source_population_complete"] for row in modena)


def test_ferrara_ordinary_and_reconstruction_registers_are_separate_complete_scopes():
    report = _report()
    scopes = [row for row in report["scopes"] if row["authority_key"] == "ferrara"]
    assert {row["regime_code"] for row in scopes} == {
        "WL-REGIME-L190-2012",
        "WL-REGIME-ER-SISMA-2012",
    }
    assert all(row["listed_status"] == "COVERED_SEPARATE_SERIES" for row in scopes)
    assert all(row["applicant_status"] == "COVERED_SEPARATE_SERIES" for row in scopes)
    assert all(row["source_population_complete"] for row in scopes)

    rows = {
        (row["regime_code"], row["population_target"]): row
        for row in report["rows"]
        if row["authority_key"] == "ferrara"
    }
    assert rows[("WL-REGIME-L190-2012", "listed")]["covering_series_keys"] == [
        "ferrara-provincial-listed"
    ]
    assert rows[("WL-REGIME-L190-2012", "applicant")]["covering_series_keys"] == [
        "ferrara-provincial-applicants"
    ]
    assert rows[("WL-REGIME-ER-SISMA-2012", "listed")]["covering_series_keys"] == [
        "ferrara-reconstruction-listed"
    ]
    assert rows[("WL-REGIME-ER-SISMA-2012", "applicant")]["covering_series_keys"] == [
        "ferrara-reconstruction-applicants"
    ]
