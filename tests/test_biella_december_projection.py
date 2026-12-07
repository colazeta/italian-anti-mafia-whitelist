import json

import pytest

from white_list_archive.acquisition import release_readiness as rr


def row(*, key="1", scope="listed", identifier="", **fields):
    return {"name": f"Fixture {key}", "identifier_field_raw": identifier,
            "population_scope": scope, "observed_listing_date": "2026-01-01",
            "observed_expiry_date": "2027-01-01", "application_date": "2026-01-01", **fields}


def test_complete_nested_projection_not_only_dynamic_status_and_activity():
    before = row(registered_office="old@example.invalid", source_fields={"notes": ["old@example.invalid"]})
    after = {**before, "source_fields": {"notes": ["old@example.invalid", "new@example.invalid",
                                                   "call tel. 012 345 6789", "see 11111111111"]},
             "identifier_field_raw": "bad-id"}
    control = row(key="2", source_page_url="https://test.invalid/person@example.invalid")
    output = rr._biella_december_projection_counts([before], [before, after, control])
    assert output["december_projection_rows_scanned"] == 3
    assert output["december_projection_email_rows"] == 2
    assert output["december_projection_email_novel_placements"] == 3
    assert output["december_projection_labelled_phone_rows"] == 1
    assert output["december_projection_identifier_shape_outside_id_rows"] == 1
    assert output["december_projection_raw_only_other_text_rows"] == 1
    assert "example.invalid" not in repr(output)


def test_same_value_new_nested_path_and_duplicate_are_not_conflated():
    a = row(secondary_office="example@none.invalid")
    b = {**a, "source_fields": {"notes": ["example@none.invalid"]}}
    result = rr._biella_december_projection_counts([a], [b, a])
    assert result["december_projection_email_novel_placements"] == 1
    assert result["december_projection_email_increased_occurrences"] == 2
    assert rr._biella_december_projection_counts([a], [a, a])["december_projection_email_novel_placements"] == 0


def test_retained_raw_shapes_and_population_date_exceptions_are_separate():
    rows = [row(key="1", identifier="ABCDEF12G34H567X", observed_expiry_date=""),
            row(key="2", scope="applicant", identifier="00123456789", application_date=""),
            row(key="3", identifier="123", observed_expiry_date="2025-01-01"),
            row(key="4", identifier="00000000000", identifiers=["00000000000"])]
    result = rr._biella_december_projection_counts(rows, rows)
    for kind in ("raw_only_cf_shape", "raw_only_eleven_digit", "raw_only_other_numeric",
                 "reversed_listing_expiry_dates", "cf_shape"):
        assert result[f"december_projection_{kind}_rows"] == 1
    assert result["december_projection_identifier_shape_outside_id_rows"] == 0
    assert result["december_projection_missing_population_date_rows"] == 2
    assert result["december_projection_raw_only_and_missing_population_date_rows"] == 2
    assert result["december_projection_cf_shape_novel_placements"] == 0
    with pytest.raises(ValueError):
        rr._biella_december_projection_counts([], [row(scope="both")])


def test_public_summary_exposes_only_fixed_projection_counters():
    raw = {"kind": "test", "results": [{"authority_key": "biella", "status": "review_metadata_ready",
           "sources": [{"source_key": "listed", "biella_documentary_delta": {
               "status": "documentary_comparison_ready", "december_projection_rows_scanned": 2,
               "december_projection_cf_shape_rows": "ABCDEF12G34H567X",
               "december_projection_raw_identifier": 42}}]}]}
    p = rr.public_summary(raw)
    assert p["approvals"] == p["publications"] == 0
    assert p["results"][0]["sources"][0]["biella_documentary_delta"]["december_projection_rows_scanned"] == 2
    assert "ABCDEF" not in json.dumps(p)
    assert "december_projection_raw_identifier" not in p["results"][0]["sources"][0]["biella_documentary_delta"]
