import csv
import hashlib
import json
from pathlib import Path

import pytest

from white_list_archive.geocoding.municipality_candidates import OfficeMatcher
from white_list_archive.publishing.public_snapshot import FILES, REPOSITORY


def pin(path):
    body = path.read_bytes()
    return {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


@pytest.fixture
def reference(tmp_path):
    path = tmp_path / "crosswalk.csv"
    manifest = tmp_path / "manifest.json"
    # Synthetic codes and homonyms for testing. All joins use strings.
    records = [
        ("000001", "Città Alta", "AA"),
        ("000002", "Alta", "BB"),
        ("000003", "Viale", "CC"),
        ("000004", "Contrada", "DD"),
        ("000005", "Centro", "EE"),
        ("000006", "Centro", "FF"),
    ]
    with path.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["municipality_code", "municipality_name_it", "municipality_name",
                         "province_plate", "cadastral_code", "region_name", "region_code", "nuts3_2024"])
        for code, name, province in records:
            writer.writerow([code, name, name, province, "A" + code[-3:], "Test", "01", "ITX21"])
    manifest.write_text(json.dumps({
        "provider": "ISTAT", "provider_version": "2026-02-21",
        "municipality_count": len(records), "crosswalk_csv": pin(path)
    }))
    return path, manifest


@pytest.mark.parametrize("text,method", [
    ("CITTÀ ALTA (AA) — Via Roma n. 12/A", "prefix"),
    ("Via Roma, n.12/A Citta Alta (aa)", "suffix"),
    ("Via Roma n° 12/A - 00001 CITTÀ ALTA", "suffix"),
    ("Via Roma NUMERO 12/A, Città Alta", "suffix"),
])
def test_exact_candidates_use_both_orders_and_keep_exponents(reference, text, method):
    matcher = OfficeMatcher(*reference)
    candidate = matcher.match(text)
    assert candidate.status == method
    assert candidate.territory.municipality.municipality_code == "000001"
    assert candidate.territory.crosswalk_sha256 == pin(reference[0])["sha256"]
    assert (candidate.territory.region_code, candidate.territory.nuts3_2024) == ("01", "ITX21")
    assert candidate.marker_removed
    assert candidate.typed_street_key == "via|roma"
    assert (candidate.civic.number, candidate.civic.exponent) == ("12", "A")


def test_province_is_required_to_break_ties_and_cannot_override_a_conflict(reference):
    matcher = OfficeMatcher(*reference)
    assert matcher.match("Centro").status == "ambiguous_municipality"
    assert matcher.match("Centro (EE)").territory.municipality.municipality_code == "000005"
    assert matcher.match("Via Roma 1, Centro (FF)").territory.municipality.municipality_code == "000006"
    assert matcher.match("00001 Centro (EE)").status == "municipality_only"
    assert matcher.match("Citta Alta (BB)").status == "province_mismatch"
    assert matcher.match("Via Roma 1, Citta Alta (BB)").status == "province_mismatch"
    assert matcher.match("Citta Alta", country_code="FR").status == "outside_italy"


@pytest.mark.parametrize("address", [
    "Viale Roma 1", "Contrada Rossa", "Via Citta Alta (AA)", "Via Milano Alta (BB)",
    "Citta Alta (AA) Via Roma 1, Centro (FF)", "Via Prima 1, Via Seconda 2, Alta (BB)",
    "Via Roma 12 Alta", "Via Roma 12, C. Alta (AA)", "00001 Alta", "", "///",
])
def test_uncertain_boundaries_remain_unresolved(reference, address):
    assert OfficeMatcher(*reference).match(address).territory is None


def test_street_collisions_ranges_and_routes(reference):
    matcher = OfficeMatcher(*reference)
    assert matcher.match("Viale (CC) Via Centro 2").status == "prefix"
    assert matcher.match("Contrada Rossa, 2, Alta (BB)").territory.municipality.display_name == "Alta"
    assert matcher.match("Viale Roma 2, Alta (BB)").typed_street_key == "viale|roma"
    assert matcher.match("Alta Via Roma 12/14").civic.number is None
    assert matcher.match("Alta Via Roma 12 – 14").civic.number is None
    assert matcher.match("Alta S.S. n.18").civic.number is None
    assert matcher.match("Alta Via Roma SNC").civic.status == "explicit_no_civic"


def test_references_and_selected_archive_require_matching_bytes(reference, tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    from audit_address_enrichment import audit
    registry = tmp_path / "registry.csv"
    registry.write_text("registered_office\nViale Roma 1 Alta (BB)\nAlta\nAlta\nSecret 1\n")
    selector = tmp_path / "selector.json"
    selector.write_text(json.dumps({
        "repository": REPOSITORY, "schema_version": 1, "release_tag": "public-data-synthetic",
        "files": {name: pin(registry) for name in FILES},
    }))
    matcher = OfficeMatcher(*reference)
    result = audit(registry, matcher, selector)
    assert result["observations"] == 4
    assert result["candidate_observations"] == 3
    assert result["candidate_municipalities"] == 1
    assert result["transition"] == {"retained": 2, "changed_municipality": 1, "unresolved_both": 1}
    assert "Roma" not in json.dumps(result) and "Secret" not in json.dumps(result)
    registry.write_text("changed")
    with pytest.raises(ValueError, match="integrity mismatch"):
        audit(registry, matcher, selector)
    reference[0].write_text("changed")
    with pytest.raises(ValueError, match="identity mismatch"):
        OfficeMatcher(*reference)


def test_private_projection_preserves_rows_and_has_no_authority_fallback(reference, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import national_research as study
    row = {"registered_office": "Città Alta Via Roma n.1"}
    partial = {"authority_name": "Alta"}
    monkeypatch.setattr(study, "research_series", lambda *_: [row, partial, row])
    results = study.research_office_candidates("sample", OfficeMatcher(*reference))
    assert [r for r, _ in results] == [row, partial, row]
    assert results[0][1].typed_street_key == "via|roma"
    assert results[1][1].status == "blank"
    assert row == {"registered_office": "Città Alta Via Roma n.1"}
    assert not any(capsys.readouterr())


def test_holdout_blinds_both_readers_and_separates_repeated_addresses(reference):
    from white_list_archive.geocoding.province_holdout import compare
    report = compare(["Viale Roma 1, Alta (BB)", "Viale   Roma 1,  ALTA (bb)", "Alta (CC)",
                      "Centro (EE)", "Città Alta (AA)", "Città Alta (ZZ)", "Alta (BB) (AA)",
                      "Alta", "", "Unknown road (AA)"], OfficeMatcher(*reference))
    # No marker can disambiguate Centro after masking. A wrong marker is
    # a disagreement, not a reason to discard the observation.
    assert report["observations"] == dict(eligible=6, baseline_matched=4, baseline_agree=1,
        candidate_matched=4, candidate_agree=3, both_matched=4,
        both_baseline_agree=1, both_candidate_agree=3)
    assert report["distinct_normalised_strings"] == dict(eligible=5, baseline_matched=3,
        baseline_agree=1, candidate_matched=3, candidate_agree=2, both_matched=3,
        both_baseline_agree=1, both_candidate_agree=2)
    assert "Roma" not in repr(report) and "Unknown" not in repr(report)


def test_holdout_checks_archive_and_header(reference, tmp_path):
    from white_list_archive.geocoding.province_holdout import audit
    registry, selector = tmp_path / "registry.csv", tmp_path / "selector.json"
    registry.write_text("registered_office\nCentro (EE)\nAlta (BB)\n")
    def select():
        selector.write_text(json.dumps({
            "repository": REPOSITORY, "schema_version": 1, "release_tag": "public-data-synthetic",
            "files": {name: pin(registry) for name in FILES},
        }))
    select()
    matcher = OfficeMatcher(*reference)
    report = audit(registry, matcher, selector)
    assert report["observations"]["candidate_matched"] == 1
    assert report["registry_sha256"] == pin(registry)["sha256"]
    registry.write_text("registered_office,registered_office\n")
    with pytest.raises(ValueError, match="integrity mismatch"):
        audit(registry, matcher, selector)
    select()
    with pytest.raises(ValueError, match="repeated office"):
        audit(registry, matcher, selector)


def test_combined_validation_preserves_blind_score_and_outputs_counts_only(reference, tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    from audit_address_enrichment import audit, reviewed_towns
    import white_list_archive.geocoding.province_holdout as holdout

    matcher = OfficeMatcher(*reference)
    sample = ["Alta (AA)", "alta (aa)", "Città Alta (AA)", "Private (EE)"]
    before = holdout.compare(sample, matcher)
    after = holdout.compare(sample, matcher, restore=True)
    assert after.pop("restored_disagreements_by_observation") == dict(withheld=2, agrees=0, conflicts=0)
    assert after == before

    registry, selector = tmp_path / "registry.csv", tmp_path / "selector.json"
    registry.write_text("registered_office\n" + "\n".join(sample) + "\n")
    selector.write_text(json.dumps({
        "repository": REPOSITORY, "schema_version": 1, "release_tag": "public-data-synthetic",
        "files": {name: pin(registry) for name in FILES},
    }))
    report = audit(registry, matcher, selector, validate=True)
    assert report["pistoia_review"]["reviewed"] == 5
    assert report["province_holdout"]["restored_disagreements_by_observation"]["withheld"] == 2
    assert "Alta" not in repr(report) and "Private" not in repr(report)
    assert "pistoia_review" not in audit(registry, matcher, selector)
    with pytest.raises(ValueError, match="Changed Pistoia reference"):
        reviewed_towns(matcher, registry)
