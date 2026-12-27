from pathlib import Path
import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_monza
    monkeypatch.setattr(depth_monza.grid, "_blank", lambda page, i: i in (4, 5))
    return depth_monza


def row():
    return ["Example", "Test", "12345678903", "Work", "", "", "24/10/2026"]


def test_seven_matching_columns_and_date_pixels(reader, monkeypatch):
    cells = row()
    assert reader._listing(None, range(7), cells, cells, True)
    assert not reader._listing(None, range(7), cells, cells, False)
    assert not reader._listing(None, range(7), cells, cells[:6] + [""], True)
    monkeypatch.setattr(reader.grid, "_blank", lambda *_: True)
    assert not reader._listing(None, range(7), cells, cells, True)


@pytest.mark.parametrize("i,v", [(2, "00000000000"), (0, ""), (1, ""), (3, ""), (4, "25/10/2026"),
                                (5, "23/10/2026"), (6, "30/02/2026"), (6, "28/10/2026"), (6, "")])
def test_hold_renewal_conflict_and_weak_key(reader, i, v):
    cells = row()
    cells[i] = v
    assert not reader._listing(None, range(7), cells, cells, True)


def test_incomplete_row_still_blocks_collision(reader, monkeypatch):
    def replay(*args, inspect_row):
        inspect_row(None, range(7), row(), row(), True)
        inspect_row(None, range(7), row(), row(), False)
        return [("same", "x", 0, None), ("same", "z", 1, None)]
    monkeypatch.setattr(reader.grid, "_ROWS", 2)
    monkeypatch.setattr(reader.grid, "_read", replay)
    monkeypatch.setattr(reader.grid, "_count", lambda *args: 49)
    counts = reader._compare(None, None)
    assert counts["listed"] == 0
    with pytest.raises(ValueError):
        reader.review_metrics(counts)


def test_legacy_and_held_accounting(reader):
    good = dict(legacy_retained=106, listed=172, applicant=49, held_rows=200)
    assert reader.review_metrics(good) == good
    for changes in (dict(legacy_retained=105), dict(listed=1, held_rows=371), dict(applicant=48), dict(held_rows=0)):
        with pytest.raises(ValueError):
            reader.review_metrics(good | changes)


def test_later_separate_renewal_never_supplies_a_listing_date(reader, monkeypatch):
    cells = row()
    cells[5] = "25/10/2026"
    monkeypatch.setattr(reader.grid, "_blank", lambda page, i: i == 4)
    assert reader._listing(None, range(7), cells, cells, True)
    cells[6] = ""
    assert not reader._listing(None, range(7), cells, cells, True)
    cells[6] = "26/10/2026"
    assert not reader._listing(None, range(7), cells, cells, True)
    cells[6], cells[5] = "23/10/2026", "in corso"
    assert not reader._listing(None, range(7), cells, cells, True)
