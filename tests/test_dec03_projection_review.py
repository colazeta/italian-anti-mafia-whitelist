"""Synthetic-only tests of the finite private review projection."""
import json

import pytest

from white_list_archive.acquisition.dec03_projection_review import (
    _configuration, _project_rows, review_projection, REVIEW_PINS,
)
from white_list_archive.publishing.publication_handoff import records_digest


def test_reggio_candidate_does_not_infer_edition_or_adverse_event():
    cfg = _configuration("reggio-calabria", "listed")
    rows = [(1, 2, None, ("1", "SYNTHETIC", "", "", "12345678901",
                         "01/12/2026", "", "Sezione 1", "revoca"))]
    records, _, cues = _project_rows(cfg, rows)
    assert records[0]["reference_date"] == ""
    assert records[0]["source_status"] == "other_or_unknown"
    assert cues == {"adverse_wording_review": 1}


def test_catanzaro_sector_group_preserves_variants_and_unknown_notes():
    cfg = _configuration("catanzaro", "listed")
    rows = [
        (1, 2, 1, ("SYNTHETIC", "Office", "", "*12345678901", "01/07/205", "", "test note")),
        (2, 3, 2, ("SYNTHETIC", "Office", "", "*12345678901", "01/07/205", "", "")),
    ]
    records, dates, _ = _project_rows(cfg, rows)
    assert len(records) == 1
    assert records[0]["source_status"] == "other_or_unknown"
    assert records[0]["observed_listing_date"] == ""
    assert records[0]["source_fields"]["physical_locators"] == ["p1:r2", "p2:r3"]
    assert dates["listing:previous_exception_form_requires_review"] == 2
    assert records_digest(records) == records_digest(_project_rows(cfg, rows)[0])


def test_candidate_pin_and_denominator_fail_closed():
    pin = REVIEW_PINS[("catanzaro", "applicant")]
    assert review_projection("catanzaro", "applicant", "a" * 64, pin[1], []) is None
    with pytest.raises(ValueError, match="physical profile"):
        review_projection("catanzaro", "applicant", pin[0], "b" * 64, [])
    with pytest.raises(ValueError, match="physical profile"):
        review_projection("catanzaro", "applicant", pin[0], pin[1], [])


def test_projection_summary_redacts_source_values(monkeypatch):
    cfg = _configuration("catanzaro", "applicant")
    pin = REVIEW_PINS[("catanzaro", "applicant")]
    monkeypatch.setitem(REVIEW_PINS, ("catanzaro", "applicant"), (*pin[:2], 1, 1))
    rows = [(1, 2, None, ("SYNTHETIC PRIVATE NAME", "PRIVATE ADDRESS",
                         "*12345678901", "PRIVATE ACTIVITY", "01/12/2026"))]
    result = review_projection("catanzaro", "applicant", cfg["sha256"], pin[1], rows)
    encoded = json.dumps(result)
    assert result["candidate_observations"] == 1
    assert result["candidate_status_counts"] == {"pending": 1}
    assert result["public_contract_shape_verified"]
    assert not result["privacy_approved"]
    assert not result["reference_date_approved"]
    assert not result["public_release_eligible"]
    assert "PRIVATE" not in encoded and "12345678901" not in encoded
    assert len(result["candidate_records_sha256"]) == 64


def test_finite_review_module_changes_wake_existing_protected_worker():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github/workflows/transform-reviewed-captures.yml").read_text()
    trigger = workflow.split("  push:", 1)[1].split("  schedule:", 1)[0]
    assert "branches: [main]" in trigger
    for module in ("dec03_family_census", "dec03_landing_review", "dec03_projection_review"):
        assert f"      - 'src/white_list_archive/acquisition/{module}.py'" in trigger
    assert "group: transform-reviewed-captures" in workflow
    assert "cancel-in-progress: false" in workflow
