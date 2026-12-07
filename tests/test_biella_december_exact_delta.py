"""The December comparison is finite and cannot admit a near-match."""
from types import SimpleNamespace

import pytest

from white_list_archive.acquisition import release_readiness as rr
from white_list_archive.publishing import biella_review

DECEMBER = "463c4c6563753484d01ae52c304fa16338572abea52724b8e7072ac630c75af8"
SAME_SIZE_OTHER_CAPTURE = "fcc40407a2437172083c5b874bdd6785b2815ea039a87a0bdd6143c27f1e2d68"


@pytest.mark.parametrize("role", ["biella-listed", "biella-applicants"])
@pytest.mark.parametrize(("sha", "size", "date"), [
    (DECEMBER, 204277, "2026-12-04"),
    (rr._BIELLA_REPLAY_SHA, rr._BIELLA_DELTA_BYTES, rr._BIELLA_DELTA_DATE),
])
def test_exact_candidate_still_requalifies_old_original(monkeypatch, role, sha, size, date):
    cfg = {"sha256": biella_review.SOURCE_SHA256, "reference_date": biella_review.REFERENCE_DATE,
           "source_key": role}
    original_reads = []

    def read(requested):
        original_reads.append(requested)
        return b"fixture older original"

    def qualify(path, config, *, checked_at):
        assert config == cfg
        assert path.read_bytes() == b"fixture older original"
        assert checked_at == "fixture-observation"
        return SimpleNamespace(records=[])

    monkeypatch.setattr(biella_review, "qualify", qualify)
    monkeypatch.setattr(rr, "biella_observation_delta",
                        lambda old, new: {"old_observations": len(old), "new_observations": len(new)})
    result = rr._biella_pinned_delta(
        SimpleNamespace(read_digest_verified=read), {"config": cfg},
        {"sha256": sha, "byte_size": size, "captured_at": "fixture-observation"}, [], date
    )
    expected = {"status": "documentary_comparison_ready", "old_observations": 0, "new_observations": 0}
    if sha == DECEMBER:
        expected.update(dict.fromkeys(rr._BIELLA_DISPOSITION_COUNTERS, 0))
    assert result == expected
    assert original_reads == [biella_review.SOURCE_SHA256]


@pytest.mark.parametrize(("sha", "size", "date", "baseline"), [
    (SAME_SIZE_OTHER_CAPTURE, 204277, "2026-12-04", biella_review.SOURCE_SHA256),
    (DECEMBER, 204481, "2026-12-04", biella_review.SOURCE_SHA256),
    (DECEMBER, 204277, "2026-11-25", biella_review.SOURCE_SHA256),
    (DECEMBER, 204277, "2026-12-04", "unreviewed-old-sha"),
])
def test_nonexact_candidate_never_opens_previous_original(sha, size, date, baseline):
    reads = []
    cfg = {"sha256": baseline, "reference_date": biella_review.REFERENCE_DATE}
    assert rr._biella_pinned_delta(
        SimpleNamespace(read_digest_verified=reads.append), {"config": cfg},
        {"sha256": sha, "byte_size": size}, [], date
    ) == {"status": "outside_frozen_pair"}
    assert not reads


def test_disposition_distinguishes_multiplicity_from_actual_values_and_clashes():
    def row(name, **changes):
        return {
            "name": name, "identifier_field_raw": "private-fixture-key",
            "source_status": "listed", "population_scope": "listed",
            "identifiers": [{"value": "private-synthetic"}],
            "registered_office": "private-fixture office",
            "observed_listing_date": "2025-01-02", "observed_expiry_date": "2025-12-01",
            **changes,
        }

    duplicate = row("fixture repeated")
    updated = row("fixture updated", source_status="renewal_update_in_progress",
                  observed_expiry_date="2024-12-01", registered_office="different synthetic office")
    missing = row("fixture missing", source_status="renewal_update_in_progress", observed_expiry_date="")
    out = rr._biella_december_disposition_counts(
        [duplicate, row("fixture updated"), row("fixture missing")],
        [duplicate, duplicate, updated, missing],
    )
    assert out == {
        "december_distinct_values_changed_activities": 0,
        "december_distinct_values_changed_address": 1,
        "december_distinct_values_changed_identity": 0,
        "december_distinct_values_changed_status_dates": 2,
        "december_singleton_outcome_states_changed": 2,
        "december_multi_observation_outcome_multiset_changed": 1,
        "december_singleton_listing_expiry_order_new_conflicts": 1,
        "december_singleton_listing_expiry_order_unresolved_missing_date": 1,
    }
