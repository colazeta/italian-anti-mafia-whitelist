"""Refusals remain failures. Only allow-listed process metadata reaches the console."""
import json

import pytest

from white_list_archive.acquisition.transform_triage import summary


def test_private_archive_progress_does_not_claim_sql_or_publication():
    held = dict(status="quarantined", stage="parser_compatibility", source_key="lodi-listed",
                reason="edition_bound_parser_requires_review", error_type="EditionReviewRequired",
                capture_inputs={"secret": "not for disclosure"}, records=100)
    fresh = dict(status="parsed_private_review_required", archive_readback="verified", records=48)
    sql = dict(status="reused_private_interpretation", database_readback="verified", records=33)
    outcomes = [held, held, fresh, sql]
    archived = summary(outcomes, lane="bound_archive", report_verified=True)
    assert (archived["verified_rows"], archived["reused_rows"]) == (48, 0)
    assert archived["failures"] == [dict(authority="lodi", role="listed", profile="lodi_listed",
                                        stage="parser_compatibility", error="EditionReviewRequired",
                                        reason="edition_bound_parser_requires_review", count=2)]
    db = summary(outcomes, lane="bound_sql", report_verified=False)
    assert (db["verified_rows"], db["reused_rows"]) == (0, 33)
    assert db["report_verified"] is False
    assert "secret" not in json.dumps(archived)


@pytest.mark.parametrize("lane", ["bound_archive", "bound_sql", "unbound"])
def test_console_suppresses_untrusted_labels_and_source_data(lane):
    row = dict(status="quarantined", private_readback=True, source_key="SECRET",
               source_series_hypothesis="SECRET", authority_key="SECRET", parser="SECRET",
               stage="SECRET", reason="SECRET", error_type="SECRET", capture_id="SECRET",
               records=["SECRET"], candidate_url="https://SECRET")
    result = summary([row], lane=lane, report_verified=None)
    assert "SECRET" not in json.dumps(result)
    failure, = result["failures"]
    assert failure["authority"] == failure["role"] == failure["profile"] == "unknown"
    assert failure["error"] == "other" and failure["stage"] == "unknown"
    assert result["report_verified"] is None


def test_candidate_receipts_are_distinct_from_unverified_attempts():
    pending = dict(status="quarantined", stage="header_pdf", source_series_hypothesis="palermo-applicants",
                   private_readback=True, error_type="ValueError")
    prior = dict(pending, status="reused_candidate_quarantine", stage=None)
    unread = dict(pending, stage="archive_integrity", private_readback=False)
    rows = dict(status="extracted_candidate_for_review", private_readback=True, records=4)
    result = summary([pending, prior, unread, rows, dict(rows, private_readback=1),
                      dict(rows, status="reused_candidate_extraction", records=3),
                      dict(rows, status="manual_attachment_review", records=76)],
                     lane="unbound", report_verified=True)
    assert (result["verified_rows"], result["reused_rows"]) == (4, 3)
    assert {(f["reason"], f["stage"]) for f in result["failures"]} == {
        ("new_extraction_refusal", "header_pdf"), ("prior_extraction_refusal", "unknown"),
        ("unverified_attempt", "archive_integrity")}
    assert all(f["authority"] == "palermo" for f in result["failures"])
    with pytest.raises(ValueError):
        summary([], lane="not_a_worker", report_verified=False)


def test_bound_readback_has_typed_metadata_only():
    row = dict(status="parsed_private_review_required", archive_readback="verified",
               source_key="milano-combined", capture_id="SECRET", records=12, held_rows=1,
               fiscal_audit={"valid_rows":11, "other":"SECRET"})
    out = summary([row,dict(row,archive_readback="no")],lane="bound_archive",report_verified=True)
    assert out["verified_sources"] == [dict(authority="milano", profile="milano_combined",
        role="listed_and_applicant", rows=12, valid_rows=11, held=1)]
    assert "SECRET" not in json.dumps(out)
