"""Pin and aggregate replay checks using no private material."""
from hashlib import sha256
import sys

import pytest

from test_reviewed_publication_isolation import script
from white_list_archive.publishing.observations import OBSERVATIONS


@pytest.fixture
def replay(tmp_path, monkeypatch):
    check = script("check_siena_observation")
    meta = OBSERVATIONS["siena"]
    assert (meta["url"], meta["sha256"], meta["byte_size"], meta["observed_on"]) == (
        check.URL, check.DIGEST, check.SIZE, check.OBSERVED)
    assert check.review.PINS["listed"][:3] == (check.URL, check.DIGEST, check.SIZE)
    assert check.review.FIRST == check.FIRST
    raw = b"%PDF-synthetic"
    path = tmp_path / "siena-listed.pdf"
    path.write_bytes(raw)
    monkeypatch.setattr(check, "DIGEST", sha256(raw).hexdigest())
    monkeypatch.setattr(check, "SIZE", len(raw))
    monkeypatch.setitem(check.review.PINS, "listed",
                        (check.URL, check.DIGEST, len(raw), "application/pdf", b"%PDF-"))
    monkeypatch.setattr(check.review, "audit", lambda data: dict(check.REVIEWED) if data == raw else {})
    monkeypatch.setitem(sys.modules, "check_siena_observation", check)
    return check, path, dict(meta, byte_size=len(raw), sha256=check.DIGEST)


def test_cli_verifies_siena_as_a_single_documentary_listing(replay, monkeypatch, capsys):
    check, path, meta = replay
    cli = script("check_first_observations")
    monkeypatch.setitem(OBSERVATIONS, "siena", meta)
    args = [str(path.parent), "--authority", "siena"]
    assert cli.main(args) == 0
    assert capsys.readouterr().out == "siena 14\n"
    for field in ("role", "date_field", "observed_on", "url"):
        with pytest.raises(ValueError):
            cli.count(path, dict(meta, **{field: "different"}))
    def fail(raw):
        raise ValueError("PRIVATE")
    monkeypatch.setattr(check.review, "audit", fail)
    assert cli.main(args) == 1
    result = capsys.readouterr()
    assert not result.out and result.err == "Verification failed: siena\n"


@pytest.mark.parametrize("change", [
    {"state": "unverified"}, {"threshold_met": 1}, {"unavailable_pages": False},
    {"rendered_pages": 12}, {"image_checked_cells": 3450}, {"candidate_keys": 56},
    {"margin_held_pages": 0}, {"held_bound_rows": 9}, {"verified_headers": 7},
    {"margin_pixel_disagreements": 1}, {"image_disagreeing_cells": 32},
])
def test_same_document_changed_readback_fails(replay, monkeypatch, change):
    check, path, _ = replay
    monkeypatch.setattr(check.review, "audit", lambda raw: dict(check.REVIEWED, **change))
    with pytest.raises(ValueError, match="^Siena aggregate verification failed$"):
        check.verify(path, 14)


def test_no_reader_for_unreviewed_bytes_or_threshold(replay, monkeypatch):
    check, path, _ = replay
    monkeypatch.setattr(check.review, "audit", lambda data: pytest.fail("reader reached"))
    for expected in (True, 14.0, 9, 56):
        with pytest.raises(ValueError):
            check.verify(path, expected)
    original = path.read_bytes()
    for changed in (original + b"!", original[:-1], original[:-1] + b"!"):
        path.write_bytes(changed)
        with pytest.raises(ValueError):
            check.verify(path, 14)
    path.write_bytes(original)
    monkeypatch.setattr(check.review, "FIRST", check.OBSERVED)
    with pytest.raises(ValueError):
        check.verify(path, 14)
