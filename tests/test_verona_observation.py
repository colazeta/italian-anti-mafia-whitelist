"""Verona replay guards with synthetic inputs only."""
from hashlib import sha256
import sys

import pytest

from test_reviewed_publication_isolation import script
from white_list_archive.publishing.observations import OBSERVATIONS

check = script("check_verona_observation")


def test_exact_verona_metadata_and_private_rejection(tmp_path, monkeypatch, capsys):
    meta = OBSERVATIONS["verona"]
    assert (meta["url"], meta["sha256"], meta["byte_size"], meta["observed_on"]) == (
        check.URL, check.DIGEST, check.SIZE, check.OBSERVED)
    assert (meta["count"], meta["role"], meta["date_field"]) == (214, "applicant", "application")
    path = tmp_path / meta["file"]
    raw = b"private synthetic"
    path.write_bytes(raw)
    for count in (9, True, 214):
        with pytest.raises(ValueError, match="^Verona aggregate verification failed$"):
            check.verify(path, count)
    assert capsys.readouterr() == ("", "")
    main = script("check_first_observations")
    monkeypatch.setitem(sys.modules, "check_verona_observation", check)
    monkeypatch.setattr(check, "SIZE", len(raw))
    monkeypatch.setattr(check, "DIGEST", sha256(raw).hexdigest())
    monkeypatch.setattr(check, "verify", lambda path, count: count)
    pin = dict(meta, byte_size=check.SIZE, sha256=check.DIGEST)
    assert main.count(path, pin) == 214
    for change in (dict(date_field="listing"), dict(role="listed"), dict(url="other"),
                   dict(observed_on="2026-12-21"), dict(sha256="0"*64), dict(byte_size=0)):
        with pytest.raises(ValueError):
            main.count(path, dict(pin, **change))


def test_exact_identifier_and_first_sighting_limit():
    def valid(key, applied="22/12/2026"):
        return check._candidate(("A", "B", key, "C", applied))
    assert valid("IT00000000018") and valid("00000000018", "01/01/2012")
    for value in ("IT00000000019", "00000000000", "IT 00000000018", "0000000018", "AA00000000018"):
        assert not valid(value)
    for day in ("31/12/2011", "23/12/2026", "31/11/2026", "1/1/2026"):
        assert not valid("00000000018", day)


def test_held_rows_block_both_identifiers_and_names():
    accepted = ({"a"}, check._keys("IT00000000018"), True, ())
    assert check._count([accepted]) == 1
    for value in ("0000000018", "xx00000000018", "1234567890100000000018"):
        assert check._count([accepted, ({"other"}, check._keys(value), False, (3,))]) == 0
    assert check._count([accepted, ({"a"}, set(), False, (2,))]) == 0


def test_number_agreement_and_grid_alignment_required():
    boxes = [(x, 108.3, y, 150) for x, y in zip(check._X, check._X[1:])]
    assert check._geometry(boxes[1:], boxes, 108.3) == 150
    with pytest.raises(ValueError):
        check._geometry(boxes[:-1], boxes, 108.3)
    with pytest.raises(ValueError):
        check._geometry(boxes[1:], boxes, 107)
    words = [(32, 127, "15")]
    check._sequence(words, boxes[0], "15", 15)
    for margin, other in (([], "15"), (words, "16"), (words*2, "15"), ([(65, 127, "15")], "15")):
        with pytest.raises(ValueError):
            check._sequence(margin, boxes[0], other, 15)
