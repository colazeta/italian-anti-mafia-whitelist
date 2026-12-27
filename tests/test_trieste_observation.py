"""Trieste replay guards with synthetic inputs only."""
from hashlib import sha256
import sys

import pytest

from test_reviewed_publication_isolation import script
from white_list_archive.publishing.observations import OBSERVATIONS

check = script("check_trieste_observation")


def test_exact_trieste_metadata_and_private_rejection(tmp_path, monkeypatch, capsys):
    meta = OBSERVATIONS["trieste"]
    assert (meta["url"], meta["sha256"], meta["byte_size"], meta["observed_on"]) == (
        check.URL, check.DIGEST, check.SIZE, check.OBSERVED)
    assert (meta["count"], meta["role"], meta["date_field"]) == (39, "listed", "listing")
    path = tmp_path / meta["file"]
    raw = b"private synthetic"
    path.write_bytes(raw)
    for count in (9, True, 39):
        with pytest.raises(ValueError, match="^Trieste aggregate verification failed$"):
            check.verify(path, count)
    assert capsys.readouterr() == ("", "")
    main = script("check_first_observations")
    monkeypatch.setitem(sys.modules, "check_trieste_observation", check)
    monkeypatch.setattr(check, "SIZE", len(raw))
    monkeypatch.setattr(check, "DIGEST", sha256(raw).hexdigest())
    monkeypatch.setattr(check, "verify", lambda path, count: count)
    pin = dict(meta, byte_size=check.SIZE, sha256=check.DIGEST)
    assert main.count(path, pin) == 39
    for change in (dict(date_field="application"), dict(role="applicant"), dict(url="other"),
                   dict(observed_on="2026-12-21"), dict(sha256="0"*64), dict(byte_size=0)):
        with pytest.raises(ValueError):
            main.count(path, dict(pin, **change))


def test_identifier_both_dates_and_update_field():
    def valid(key="00000000018", start="23.12.2026", end="26.12.2027", note=""):
        return check._candidate(("A", "B", "", key, start, end, note))
    assert valid() and valid(end="Confermata iscrizione\nfino al 26.12.2026")
    for value in ("00000000019", "00000000000", "IT00000000018", "0000000018", "00000000018 "):
        assert not valid(value)
    for day in ("31.12.2011", "24.12.2026", "31.11.2026", "1.1.2026"):
        assert not valid(start=day)
    for end in ("25.12.2026", "24.12.2028", "31.02.2027", "nota 01.01.2027"):
        assert not valid(end=end)
    assert not valid(note="in corso") and not valid(note=" ")


def test_held_rows_block_both_identifiers_and_names():
    accepted = ("a", check._keys("00000000018"), True)
    assert check._count([accepted]) == 1
    for value in ("0000000018", "xx00000000018", "1234567890100000000018"):
        assert check._count([accepted, ("other", check._keys(value), False)]) == 0
    assert check._count([accepted, ("a", set(), False)]) == 0


def test_sector_grid_needs_seven_aligned_boxes_and_blank_update():
    boxes = [(x, 71.94, y, 150) for x, y in zip(check._X, check._X[1:])]
    assert check._geometry(boxes, boxes, 71.94) == 150
    with pytest.raises(ValueError):
        check._geometry(boxes[:-1], boxes, 71.94)
    with pytest.raises(ValueError):
        check._geometry(boxes, boxes, 72.95)
    with pytest.raises(ValueError):
        check._geometry(boxes, boxes[:-1]+[None], 71.94)
    class Image:
        update = 255
        def crop(self, region):
            self.ink = self.update if region[0] > 1000 else 0
            return self
        def getextrema(self):
            return self.ink, 255
    image = Image()
    assert check._visible(image, boxes)
    image.update = 254
    assert not check._visible(image, boxes)

