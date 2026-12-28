"""No private original or individual data is included in these tests."""
import json
from pathlib import Path
import pytest


def test_exact_proof_counts():
    from white_list_archive.publishing import documentary_depth as d
    proof = json.loads((Path(__file__).parents[1] /
                        "data/publication/documentary/vicenza-2026-12-28.json").read_bytes())
    assert d.vicenza_proof_counts(proof) == {"listed": 265, "applicant": 95}
    proof["roles"]["applicant"]["source_sha256"] = "0"*64
    with pytest.raises(ValueError, match="Unbound Vicenza"):
        d.vicenza_proof_counts(proof)


def test_refuse_changed_original_before_reading_any_values(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import check_vicenza_observation_28 as replay
    bogus = tmp_path / "not-the-original"
    bogus.write_bytes(b"synthetic")
    monkeypatch.setattr(replay, "profile_28", lambda *_: pytest.fail("unbound original read"))
    with pytest.raises(ValueError, match="Unbound original"):
        replay.verify(bogus, bogus)


def test_nonzero_small_complement_cannot_be_approved(monkeypatch):
    from white_list_archive.publishing import documentary_depth as d, presences
    proof = json.loads((Path(__file__).parents[1] /
                        "data/publication/documentary/vicenza-2026-12-28.json").read_bytes())
    # Even installing an altered fingerprint would not permit a small residual.
    row = proof["roles"]["applicant"]
    row["held"] = 1
    row["data_rows"] += 1
    row["physical_rows"] += 1
    monkeypatch.setattr(d, "VICENZA_PROOF", presences.fingerprint(proof))
    with pytest.raises(ValueError, match="Inconsistent Vicenza"):
        d.vicenza_proof_counts(proof)
