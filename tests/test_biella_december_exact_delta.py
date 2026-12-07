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
    assert rr._biella_pinned_delta(
        SimpleNamespace(read_digest_verified=read), {"config": cfg},
        {"sha256": sha, "byte_size": size, "captured_at": "fixture-observation"}, [], date
    ) == {"status": "documentary_comparison_ready", "old_observations": 0, "new_observations": 0}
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
