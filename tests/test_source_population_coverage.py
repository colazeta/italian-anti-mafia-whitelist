import csv
import json
from collections import Counter
from pathlib import Path

from white_list_archive.acquisition.source_population_coverage import (
    APPROVED_ROBOT_PAIR,
    EVIDENCE_CONFLICT_REQUIRES_REVIEW,
    INVENTORY_ONLY,
    PARTIAL_DOCUMENT_EVIDENCE,
    REVIEWED_CAPTURE_PAIR_NOT_APPROVED,
    RESOLVE_EVIDENCE_CONFIGURATION,
    TARGET_POPULATIONS,
    _read_csv,
    _scope_csv_rows,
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


ORDINARY = "WL-REGIME-L190-2012"
RECONSTRUCTION = "WL-REGIME-ER-SISMA-2012"


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _evidence_report():
    registry = ROOT / "data/source_registry"
    return build_coverage(
        _read_csv(registry / "verified_primary_pages.csv"),
        _read_csv(registry / "source_series_inventory.csv"),
        robot_profiles=_read_json(registry / "prefecture_robots.json")["robots"],
        publication_sources=_read_json(ROOT / "data/publication/multi_prefecture_pilot.json")["sources"],
        reviewed_capture_bindings=_read_json(
            registry / "reviewed_capture_bindings.json"
        )["bindings"],
    )


def _series(key, population_scope, regime=ORDINARY, authority="fixture"):
    return {
        "authority_key": authority,
        "regime_code": regime,
        "population_scope": population_scope,
        "source_series_key": key,
    }


def _robot_source(key, population_scope, **changes):
    source = {
        "source_key": key,
        "population_scope": population_scope,
        "url": f"https://example.invalid/{key}",
        "parser": "synthetic_parser",
        "approved_sha256": "a" * 64,
    }
    source.update(changes)
    return source


def _robot(sources, reviewed=True, authority="fixture"):
    return {
        "authority_key": authority,
        "population_mapping_reviewed": reviewed,
        "sources": sources,
    }


def _binding(key, population_scope, **changes):
    binding = {
        "authority_key": "fixture",
        "source_key": key,
        "population_scope": population_scope,
        "landing_url": "https://example.invalid/landing",
        "url": f"https://example.invalid/{key}",
        "sha256": "b" * 64,
        "byte_size": 100,
        "review_url": "https://example.invalid/review",
    }
    binding.update(changes)
    return binding


def _synthetic_report(series, robots=(), bindings=()):
    return build_coverage(
        [{"authority_key": "fixture"}],
        series,
        robot_profiles=list(robots),
        reviewed_capture_bindings=list(bindings),
    )


def _expect_value_error(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError("ValueError was not raised")


def test_legacy_report_remains_inventory_only_without_evidence_inputs():
    registry = ROOT / "data/source_registry"
    pages = _read_csv(registry / "verified_primary_pages.csv")
    series = _read_csv(registry / "source_series_inventory.csv")
    legacy = build_coverage(pages, series)
    assert build_coverage(
        pages,
        series,
        robot_profiles=None,
        reviewed_capture_bindings=None,
    ) == legacy
    assert "evidence_state_counts" not in legacy
    assert all("evidence_status" not in row for row in legacy["scopes"])
    assert all("automation_next_gate" not in row for row in legacy["scopes"])
    assert all("configuration_issues" not in row for row in legacy["scopes"])
    _expect_value_error(
        lambda: build_coverage(pages, series, robot_profiles=[])
    )
    _expect_value_error(
        lambda: build_coverage(pages, series, reviewed_capture_bindings=[])
    )
    _expect_value_error(lambda: _scope_csv_rows(legacy))


def test_current_evidence_baseline_does_not_conflate_inventory_and_approval():
    report = _evidence_report()
    assert report["register_scope_count"] == 106
    assert report["complete_register_scope_count"] == 106
    assert report["evidence_state_counts"] == {
        APPROVED_ROBOT_PAIR: 75,
        REVIEWED_CAPTURE_PAIR_NOT_APPROVED: 10,
        PARTIAL_DOCUMENT_EVIDENCE: 1,
        INVENTORY_ONLY: 20,
        "INVENTORY_INCOMPLETE": 0,
        EVIDENCE_CONFLICT_REQUIRES_REVIEW: 0,
    }
    assert sum(report["evidence_state_counts"].values()) == 106
    assert report["approved_robot_scope_count"] == 75
    assert report["approved_robot_authority_count"] == 73
    assert report["not_approved_robot_scope_count"] == 31
    assert report["unmatched_source_keys"] == [
        "parma-operational",
    ]
    assert report["configuration_issue_count"] == 1
    assert report["scoped_configuration_issue_count"] == 1
    assert report["unscoped_configuration_issue_count"] == 0
    assert report["unscoped_configuration_issues"] == []
    assert report["automation_routing_complete"] is True
    assert all(row["automation_routing_complete"] is True for row in report["scopes"])
    assert sum(row["configuration_issue_count"] for row in report["scopes"]) == 1
    assert report["role_conflicts"] == []
    assert report["invalid_evidence_entries"] == []

    by_state = {
        state: {
            (row["authority_key"], row["regime_code"])
            for row in report["scopes"]
            if row["evidence_status"] == state
        }
        for state in (
            REVIEWED_CAPTURE_PAIR_NOT_APPROVED,
            PARTIAL_DOCUMENT_EVIDENCE,
            INVENTORY_ONLY,
        )
    }
    assert by_state[REVIEWED_CAPTURE_PAIR_NOT_APPROVED] == {
        (key, ORDINARY)
        for key in (
            "la-spezia",
            "latina",
            "oristano",
            "reggio-calabria",
            "rovigo",
            "savona",
            "teramo",
            "treviso",
            "venezia",
            "vicenza",
        )
    }
    assert by_state[PARTIAL_DOCUMENT_EVIDENCE] == {
        ("ferrara", RECONSTRUCTION),
    }
    assert by_state[INVENTORY_ONLY] == {
        ("livorno", ORDINARY),
        ("mantova", ORDINARY),
        ("massa-carrara", ORDINARY),
        ("monza-e-della-brianza", ORDINARY),
        ("novara", ORDINARY),
        ("parma", ORDINARY),
        ("pavia", ORDINARY),
        ("ragusa", ORDINARY),
        ("reggio-emilia", ORDINARY),
        ("reggio-emilia", RECONSTRUCTION),
        ("rieti", ORDINARY),
        ("salerno", ORDINARY),
        ("siena", ORDINARY),
        ("sondrio", ORDINARY),
        ("terni", ORDINARY),
        ("trieste", ORDINARY),
        ("varese", ORDINARY),
        ("verbano-cusio-ossola", ORDINARY),
        ("verona", ORDINARY),
        ("vibo-valentia", ORDINARY),
    }
    scopes = {
        (row["authority_key"], row["regime_code"]): row
        for row in report["scopes"]
    }
    for authority in ("livorno", "mantova", "massa-carrara", "monza-e-della-brianza", "pavia", "terni"):
        combined = [row for row in report["rows"] if row["authority_key"] == authority]
        assert sorted(row["population_target"] for row in combined) == ["applicant", "listed"]
        assert all(row["covering_series_keys"] == [f"{authority}-combined"] for row in combined)
        assert scopes[(authority, ORDINARY)]["documented_populations"] == []
    assert scopes[("brescia", ORDINARY)]["evidence_status"] == APPROVED_ROBOT_PAIR
    assert scopes[("brescia", ORDINARY)]["reviewed_capture_pair_complete"] is True
    assert scopes[("la-spezia", ORDINARY)]["next_gate"] == (
        "REVIEW_SOURCE_PARSER_AND_APPROVAL"
    )
    ascoli = scopes[("ascoli-piceno", ORDINARY)]
    assert ascoli["documented_populations"] == ["listed", "applicant"]
    assert ascoli["evidence_status"] == APPROVED_ROBOT_PAIR
    assert ascoli["approved_robot_source_keys"] == ["ascoli-piceno-applicants", "ascoli-piceno-listed"]
    assert ascoli["coverage_key_match"]["source_series_key"] == "ascoli-piceno-listed-comprehensive"
    assert ascoli["configuration_issue_count"] == 0
    assert scopes[("ferrara", RECONSTRUCTION)]["documented_populations"] == [
        "listed"
    ]
    parma = scopes[("parma", ORDINARY)]
    assert parma["automation_next_gate"] == RESOLVE_EVIDENCE_CONFIGURATION
    assert parma["documented_populations"] == []
    assert parma["configuration_issue_count"] == 1
    assert parma["configuration_issues"][0]["reason"] == "MIXED_SCOPE_REQUIRES_POPULATION_REVIEW"
    assert scopes[("parma", ORDINARY)]["configuration_issue_source_keys"] == [
        "parma-operational"
    ]
    assert {
        (row["authority_key"], row["regime_code"])
        for row in report["scopes"]
        if row["automation_next_gate"] != row["next_gate"]
    } == {("parma", ORDINARY)}


def test_unmatched_robot_key_cannot_complete_a_population():
    report = _synthetic_report(
        [_series("listed", "listed"), _series("applicant", "applicant")],
        robots=[
            _robot(
                [
                    _robot_source("missing-listed", "listed"),
                    _robot_source("applicant", "applicant"),
                ]
            )
        ],
    )
    scope = report["scopes"][0]
    assert scope["evidence_status"] == PARTIAL_DOCUMENT_EVIDENCE
    assert scope["approved_robot_populations"] == ["applicant"]
    assert scope["approved_robot_pair_complete"] is False
    assert report["unmatched_source_keys"] == ["missing-listed"]
    assert report["configuration_issue_count"] == 1
    assert report["scoped_configuration_issue_count"] == 1
    assert report["unscoped_configuration_issue_count"] == 0
    assert report["automation_routing_complete"] is True
    assert scope["automation_next_gate"] == RESOLVE_EVIDENCE_CONFIGURATION
    assert scope["configuration_issue_source_keys"] == ["missing-listed"]
    assert scope["configuration_issues"][0]["scope_assignment"] == "UNAMBIGUOUS_AUTHORITY"


def test_role_conflict_blocks_an_otherwise_complete_robot_pair():
    report = _synthetic_report(
        [_series("listed", "listed"), _series("applicant", "applicant")],
        robots=[
            _robot(
                [
                    _robot_source("listed", "listed"),
                    _robot_source("applicant", "applicant"),
                    _robot_source("applicant", "listed"),
                ]
            )
        ],
    )
    scope = report["scopes"][0]
    assert scope["approved_robot_pair_complete"] is True
    assert scope["evidence_status"] == EVIDENCE_CONFLICT_REQUIRES_REVIEW
    assert scope["evidence_conflict_source_keys"] == ["applicant"]
    assert scope["next_gate"] == "RESOLVE_ROLE_OR_AUTHORITY_CONFLICT"
    assert report["role_conflict_count"] == 1
    assert report["role_conflicts"][0]["conflict_fields"] == ["population_scope"]
    assert report["approved_robot_scope_count"] == 0
    assert scope["automation_next_gate"] == "RESOLVE_ROLE_OR_AUTHORITY_CONFLICT"
    assert scope["configuration_issue_count"] == 1
    assert scope["configuration_issue_source_keys"] == ["applicant"]
    assert scope["configuration_issues"][0]["scope_assignment"] == "EXACT_INVENTORY_SCOPE"
    assert report["scoped_configuration_issue_count"] == 1
    assert report["unscoped_configuration_issue_count"] == 0


def test_authority_conflict_also_fails_closed():
    report = _synthetic_report(
        [_series("listed", "listed"), _series("applicant", "applicant")],
        robots=[
            _robot(
                [
                    _robot_source("listed", "listed"),
                    _robot_source("applicant", "applicant"),
                ],
                authority="another-authority",
            )
        ],
    )
    scope = report["scopes"][0]
    assert scope["evidence_status"] == EVIDENCE_CONFLICT_REQUIRES_REVIEW
    assert report["role_conflicts"][0]["conflict_fields"] == ["authority_key"]
    assert scope["configuration_issue_count"] == 2
    assert report["scoped_configuration_issue_count"] == 2
    assert sum(row["configuration_issue_count"] for row in report["scopes"]) == 2


def test_unmatched_key_with_multiple_regimes_blocks_automatic_routing():
    series = [
        _series("ordinary-listed", "listed"),
        _series("ordinary-applicant", "applicant"),
        _series("reconstruction-listed", "listed", regime=RECONSTRUCTION),
        _series("reconstruction-applicant", "applicant", regime=RECONSTRUCTION),
    ]
    report = _synthetic_report(
        series,
        robots=[_robot([_robot_source("missing-listed", "listed")])],
    )
    assert report["configuration_issue_count"] == 1
    assert report["scoped_configuration_issue_count"] == 0
    assert report["unscoped_configuration_issue_count"] == 1
    assert report["automation_routing_complete"] is False
    assert report["unscoped_configuration_issues"][0]["scope_assignment"] == (
        "AMBIGUOUS_REGISTER_REGIME"
    )
    assert all(row["configuration_issue_count"] == 0 for row in report["scopes"])
    assert all(row["automation_routing_complete"] is False for row in report["scopes"])
    assert all(
        row["automation_next_gate"] == row["next_gate"] for row in report["scopes"]
    )
    assert {
        row["automation_routing_complete"] for row in _scope_csv_rows(report)
    } == {"false"}


def test_unmatched_key_with_unresolved_register_blocks_automatic_routing():
    report = _synthetic_report(
        [],
        robots=[_robot([_robot_source("missing-listed", "listed")])],
    )
    assert report["scopes"][0]["regime_code"] == "UNRESOLVED_REGISTER"
    assert report["scoped_configuration_issue_count"] == 0
    assert report["unscoped_configuration_issue_count"] == 1
    assert report["automation_routing_complete"] is False
    assert report["unscoped_configuration_issues"][0]["scope_assignment"] == (
        "REGISTER_REGIME_UNRESOLVED"
    )
    assert report["scopes"][0]["automation_next_gate"] == "COMPLETE_SOURCE_SERIES_INVENTORY"
    assert report["scopes"][0]["automation_routing_complete"] is False


def test_unmatched_key_outside_coverage_blocks_automatic_routing():
    report = _synthetic_report(
        [_series("listed", "listed"), _series("applicant", "applicant")],
        robots=[
            _robot(
                [_robot_source("missing-listed", "listed")],
                authority="another-authority",
            )
        ],
    )
    assert report["configuration_issue_count"] == 1
    assert report["scoped_configuration_issue_count"] == 0
    assert report["unscoped_configuration_issue_count"] == 1
    assert report["automation_routing_complete"] is False
    assert report["unscoped_configuration_issues"][0]["scope_assignment"] == (
        "AUTHORITY_NOT_IN_COVERAGE"
    )
    assert all(row["automation_routing_complete"] is False for row in report["scopes"])


def test_missing_source_key_blocks_automatic_routing_without_guessing_scope():
    report = _synthetic_report(
        [_series("listed", "listed"), _series("applicant", "applicant")],
        robots=[_robot([_robot_source("", "listed")])],
    )
    assert report["configuration_issue_count"] == 1
    assert report["scoped_configuration_issue_count"] == 0
    assert report["unscoped_configuration_issue_count"] == 1
    assert report["automation_routing_complete"] is False
    issue = report["unscoped_configuration_issues"][0]
    assert issue["reason"] == "MISSING_SOURCE_KEY"
    assert issue["scope_assignment"] == "EXACT_INVENTORY_SCOPE_UNAVAILABLE"
    assert all(row["configuration_issue_count"] == 0 for row in report["scopes"])
    assert all(row["automation_routing_complete"] is False for row in report["scopes"])
    assert {
        row["automation_routing_complete"] for row in _scope_csv_rows(report)
    } == {"false"}


def test_configuration_gate_does_not_rewrite_an_approved_evidence_state():
    report = _synthetic_report(
        [_series("listed", "listed"), _series("applicant", "applicant")],
        robots=[
            _robot(
                [
                    _robot_source("listed", "listed"),
                    _robot_source("applicant", "applicant"),
                    _robot_source("missing-extra", "listed"),
                ]
            )
        ],
    )
    scope = report["scopes"][0]
    assert scope["evidence_status"] == APPROVED_ROBOT_PAIR
    assert scope["approved_robot_pair_complete"] is True
    assert scope["next_gate"] == "MAINTAIN_APPROVED_SOURCES_AND_CHECK_FRESHNESS"
    assert scope["automation_next_gate"] == RESOLVE_EVIDENCE_CONFIGURATION
    assert scope["configuration_issue_source_keys"] == ["missing-extra"]
    assert report["approved_robot_scope_count"] == 1
    assert report["automation_routing_complete"] is True


def test_unreviewed_or_incomplete_robot_sources_are_not_promoted():
    series = [_series("listed", "listed"), _series("applicant", "applicant")]
    sources = [
        _robot_source("listed", "listed"),
        _robot_source("applicant", "applicant"),
    ]
    unreviewed = _synthetic_report(series, robots=[_robot(sources, reviewed=False)])
    assert unreviewed["scopes"][0]["evidence_status"] == INVENTORY_ONLY
    assert unreviewed["unreviewed_robot_source_keys"] == ["applicant", "listed"]
    assert unreviewed["approved_robot_scope_count"] == 0

    incomplete_sources = [
        _robot_source("listed", "listed", parser=None),
        _robot_source("applicant", "applicant", approved_sha256=None),
    ]
    incomplete = _synthetic_report(series, robots=[_robot(incomplete_sources)])
    assert incomplete["scopes"][0]["evidence_status"] == INVENTORY_ONLY
    assert incomplete["invalid_evidence_entry_count"] == 2
    assert incomplete["scopes"][0]["invalid_evidence_source_keys"] == [
        "applicant",
        "listed",
    ]
    assert incomplete["scopes"][0]["automation_next_gate"] == RESOLVE_EVIDENCE_CONFIGURATION
    assert incomplete["scopes"][0]["configuration_issue_count"] == 2
    assert incomplete["scoped_configuration_issue_count"] == 2
    assert incomplete["unscoped_configuration_issue_count"] == 0
    assert incomplete["automation_routing_complete"] is True


def test_reviewed_capture_pair_is_not_silently_promoted_to_approved():
    report = _synthetic_report(
        [_series("listed", "listed"), _series("applicant", "applicant")],
        bindings=[
            _binding("listed", "listed"),
            _binding("applicant", "applicant"),
        ],
    )
    scope = report["scopes"][0]
    assert scope["evidence_status"] == REVIEWED_CAPTURE_PAIR_NOT_APPROVED
    assert scope["reviewed_capture_pair_complete"] is True
    assert scope["approved_robot_pair_complete"] is False
    assert report["approved_robot_scope_count"] == 0

    invalid = _synthetic_report(
        [_series("listed", "listed"), _series("applicant", "applicant")],
        bindings=[
            _binding("listed", "listed", sha256="not-a-sha"),
            _binding("applicant", "applicant"),
        ],
    )
    assert invalid["scopes"][0]["evidence_status"] == PARTIAL_DOCUMENT_EVIDENCE
    assert invalid["invalid_evidence_entry_count"] == 1

    mixed = _synthetic_report(
        [_series("listed", "listed"), _series("applicant", "applicant")],
        robots=[_robot([_robot_source("listed", "listed")])],
        bindings=[_binding("applicant", "applicant")],
    )
    mixed_scope = mixed["scopes"][0]
    assert mixed_scope["evidence_status"] == PARTIAL_DOCUMENT_EVIDENCE
    assert mixed_scope["documented_populations"] == ["listed", "applicant"]
    assert mixed_scope["approved_robot_pair_complete"] is False
    assert mixed_scope["reviewed_capture_pair_complete"] is False
    assert mixed_scope["next_gate"] == "COMPLETE_OR_REVIEW_DOCUMENT_EVIDENCE_PAIR"


def test_combined_robot_source_covers_both_populations_without_duplication():
    report = _synthetic_report(
        [_series("combined", "listed_and_applicant")],
        robots=[_robot([_robot_source("combined", "listed_and_applicant")])],
    )
    scope = report["scopes"][0]
    assert scope["evidence_status"] == APPROVED_ROBOT_PAIR
    assert scope["approved_robot_populations"] == ["listed", "applicant"]
    assert scope["approved_robot_source_keys"] == ["combined"]
    assert len(report["rows"]) == 2
    assert all(row["covering_series_keys"] == ["combined"] for row in report["rows"])


def test_persistent_evidence_outputs_match_the_registries():
    expected = _evidence_report()
    monitoring = ROOT / "data/monitoring"
    actual = _read_json(monitoring / "source_population_evidence.json")
    assert actual == expected
    with (monitoring / "source_population_evidence.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        rows = list(csv.DictReader(handle))
    assert rows == _scope_csv_rows(expected)
    assert len(rows) == 106


def test_ascoli_coverage_match_is_single_edition_and_robot_only():
    from copy import deepcopy
    from white_list_archive.acquisition.approved_source_alias_audit import (
        LEGACY_KEY, REGISTERED_KEY, APPROVED_SHA256,
    )

    registry = ROOT / "data/source_registry"
    inventory = [r for r in _read_csv(registry / "source_series_inventory.csv")
                 if r["authority_key"] == "ascoli-piceno"]
    robot, = [r for r in _read_json(registry / "prefecture_robots.json")["robots"]
              if r["authority_key"] == "ascoli-piceno"]
    selected, = [r for r in _read_json(ROOT / "data/publication/multi_prefecture_pilot.json")["sources"]
                 if r["source_key"] == LEGACY_KEY]
    listed, = [r for r in robot["sources"] if r["source_key"] == LEGACY_KEY]
    registered, = [r for r in inventory if r["source_series_key"] == REGISTERED_KEY]
    baseline = deepcopy((robot, inventory, selected))

    def scope(sources=None, profiles=None, entries=None, bindings=None):
        report = build_coverage(
            [{"authority_key": "ascoli-piceno"}], entries or inventory,
            robot_profiles=profiles if profiles is not None else [robot],
            reviewed_capture_bindings=bindings or [], publication_sources=sources,
        )
        return report["scopes"][0]

    assert scope()["evidence_status"] == PARTIAL_DOCUMENT_EVIDENCE
    assert scope([selected])["coverage_key_match"] == {
        "robot_source_key": LEGACY_KEY, "source_series_key": REGISTERED_KEY,
        "approved_sha256": APPROVED_SHA256, "reference_date": "2026-08-11",
    }
    assert baseline == (robot, inventory, selected)
    for record, field, value in (
        (listed, "approved_sha256", "a" * 64), (listed, "url", "https://example.invalid/sector"),
        (listed, "population_scope", "listed_and_applicant"), (listed, "part", "extra"),
        (listed, "parser", "unreviewed"), (robot, "landing_pages", []),
        (robot, "population_mapping_reviewed", False),
        (selected, "sha256", "b" * 64), (selected, "register_key", "different"),
        (selected, "reference_date", "2026-12-01"), (selected, "expected_source_rows", 543),
        (registered, "sector_scope", "per_sector"), (registered, "series_url", "https://example.invalid/"),
    ):
        before = record[field]
        record[field] = value
        result = scope([selected])
        assert "coverage_key_match" not in result
        assert "listed" not in result["documented_populations"]
        assert result["automation_next_gate"] == RESOLVE_EVIDENCE_CONFIGURATION
        record[field] = before
    for result in (
        scope([selected, selected]), scope([selected], profiles=[robot, robot]),
        scope([selected], entries=inventory + [registered]),
        scope([selected], entries=[r for r in inventory if r is not registered]),
        scope([selected], profiles=[], bindings=[_binding(LEGACY_KEY, "listed", authority_key="ascoli-piceno")]),
    ):
        assert "coverage_key_match" not in result
        assert "listed" not in result["documented_populations"]
        assert result["automation_next_gate"] == RESOLVE_EVIDENCE_CONFIGURATION
