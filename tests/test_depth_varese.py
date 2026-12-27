"""Offline regression tests for all ten Varese listed sections."""
from datetime import datetime
from io import BytesIO
from pathlib import Path

import pytest


@pytest.fixture
def va(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_varese
    return depth_varese


def _row(i, **changes):
    digits = [int(x) for x in f"{i:010d}"]
    total = sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])
    fields = [str(i), f"Synthetic {i}", "Test", "", f"{i:010d}{-total % 10}", "1-1-2026", "1-1-2027", "Iscritta"]
    for column, value in changes.items():
        fields[int(column)] = value
    return tuple(fields)


def _entry(i, **changes):
    row = _row(i, **changes)
    return row, row, row, True


def test_only_identical_rows_across_different_sections_count_once(va):
    assert va._reconcile([[_entry(1)], [_entry(1)], [_entry(2)]]) == {_row(1): [0, 1], _row(2): [2]}
    assert not va._reconcile([[_entry(1)], [_entry(1), _entry(1)]])


@pytest.mark.parametrize("changes", [
    {"0": "2"}, {"1": "Alternative"}, {"2": "Other"}, {"3": "Test"}, {"4": _row(2)[4]},
    {"5": "2-1-2026", "6": "2-1-2027"}, {"7": "Aggiornamento"}, {"4": ""}, {"2": ""},
])
def test_conflicting_or_incomplete_rows_veto_otherwise_valid_copies(va, changes):
    assert not va._reconcile([[_entry(1)], [_entry(1)], [_entry(1, **changes)]])


@pytest.mark.parametrize(("column", "value"), [(0, "01"), (1, "SYNTHETIC.1"), (4, _row(1)[4][1:])])
@pytest.mark.parametrize("view", [0, 1, 2])
def test_even_one_unclear_reading_blocks_collisions(va, column, value, view):
    bad = list(_entry(2))
    bad[view] = _row(2, **{str(column): value})
    assert va._reconcile([[_entry(1)], [bad], [_entry(3)]]) == {_row(3): [2]}


@pytest.fixture
def series(va, monkeypatch):
    grids = [[_entry(i) for i in range(1, 80)]] + [[_entry(1), _entry(i)] for i in range(80, 89)]
    grids[-1].append((*_entry(89)[:3], False))
    monkeypatch.setattr(va, "_PREVIOUS", va._digest([va.base._TITLE, va.base._HEADER, grids[0]]))
    copies = [[grid[:] for grid in grids] for _ in range(2)]
    stamps = [[datetime(2026, 12, 26, 10 + p, 0, i) for i in range(10)] for p in (0, 1)]
    data = [[bytes([p, i]) for i in range(10)] for p in (0, 1)]

    def read(raw, index):
        print("never log document data")
        p, i = raw
        assert i == index
        return stamps[p][i], copies[p][i]

    monkeypatch.setattr(va, "_read", read)
    return data, copies, stamps


def test_complete_digest_includes_exclusions_no_logging(va, series, capsys):
    data, copies, _ = series
    result = va.review(*data)
    assert result == dict(listed=88, listed_rows=98, accepted_rows=97, excluded_rows=1, repeated_rows=9,
                          sha256=va._digest([va._TITLES, va.base._HEADER, copies[0]]))
    copies[0][-1][-1] = (*_entry(90)[:3], False)
    with pytest.raises(ValueError, match="^Varese listed sections verification failed$"):
        va.review(*data)
    copies[1][-1][-1] = copies[0][-1][-1]
    assert va.review(*data)["sha256"] != result["sha256"]
    assert capsys.readouterr() == ("", "")


def test_ten_distinct_ordered_captures_per_pass(va, series):
    (a, b), _, stamps = series
    for first, second in [(a[:-1], b), (a, b[::-1]), (b, a), (a, b[:-1] + a[-1:]), (a[:-1], b[:-1])]:
        with pytest.raises(ValueError):
            va.review(first, second)
    stamps[1][0] = stamps[0][-1]
    with pytest.raises(ValueError):
        va.review(a, b)
    stamps[1][0] = stamps[0][0]
    with pytest.raises(ValueError):
        va.review(a, b)


def test_previous_section_digest_and_membership_are_required(va, series):
    data, copies, _ = series
    for copy in copies:
        copy[0][-1] = _entry(100)
    with pytest.raises(ValueError):
        va.review(*data)
    for copy in copies:
        copy[0][-1] = _entry(79)
        copy[-1][-1] = (*_entry(79)[:3], False)
    with pytest.raises(ValueError):
        va.review(*data)


@pytest.mark.parametrize("index", range(10))
def test_real_reader_geometry_and_section_binding(va, index):
    fitz = pytest.importorskip("fitz")
    pdfplumber = pytest.importorskip("pdfplumber")
    if not hasattr(fitz.Page, "find_tables"):
        pytest.skip("requires the pinned PDF reader")
    with fitz.open() as pdf:
        page = pdf.new_page(width=841.89, height=595.28)
        page.insert_text((50, 40), va._TITLES[index], fontsize=3)
        page.insert_text((50, 56), "(elab. del 26/12/2026 12:00:00)", fontsize=7)
        top = 113.39 if index == 9 else 102.05
        for j in range(3):
            bottom = top + (17.01 if not j else 14.17323)
            fields = va.base._HEADER if not j else _row(j)
            for k, field in enumerate(fields):
                x = va.base._X[k]
                page.draw_rect((x, top, va.base._X[k + 1], bottom), width=0.1, fill=(0.95, 0.95, 0.95))
                if field:
                    page.insert_text((x + 2, top + 10), field, fontsize=6 if not j else 7)
            top = bottom
        with pdfplumber.open(BytesIO(pdf.tobytes())) as other:
            stamp, body = va._page(other.pages[0], page, index, 2)
            assert stamp == datetime(2026, 12, 26, 12)
            assert body == [_entry(1), _entry(2)]
            for section, size in [((index + 1) % 10, 2), (index, 1)]:
                with pytest.raises(ValueError):
                    va._page(other.pages[0], page, section, size)
