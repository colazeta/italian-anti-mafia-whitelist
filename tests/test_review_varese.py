"""Synthetic Varese section I. No original documents or network calls."""
from datetime import datetime
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path

import pytest


@pytest.fixture
def va():
    spec = spec_from_file_location("review_varese", Path(__file__).parents[1] / "scripts/review_varese.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(i, **changes):
    digits = [int(x) for x in f"{i:010d}"]
    total = sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])
    fields = [str(i), f"Synthetic {i}", "Test", "", f"{i:010d}{-total % 10}", "1-1-2026", "1-1-2027", "Iscritta"]
    for column, value in changes.items():
        fields[int(column)] = value
    return tuple(fields)


def _entry(i):
    row = _row(i)
    return row, row, row, True


def test_index_change_requires_manual_check(va, monkeypatch):
    raw = b"<!-- <a href='#' onclick='modal()'>Notice</a> -->"
    monkeypatch.setattr(va, "INDEX_SHA256", sha256(raw).hexdigest())
    va.check_index(raw)
    with pytest.raises(ValueError):
        va.check_index(raw[4:-3])


@pytest.mark.parametrize(("column", "value"), [
    (0, "0"), (1, " "), (2, ""), (3, "overflow"), (4, "0" * 11), (4, "12345678901"),
    (4, "1234567890"), (5, "29-2-2026"), (5, "1-1-26"), (5, "27-12-2026"), (6, "1-1-2026"),
    (6, "1-1-2028"), (7, "Aggiornamento"), (7, "Iscritta in rinnovo"), (7, ""),
])
def test_unusable_even_on_agreement(va, column, value):
    assert va._candidate(_row(1))
    assert not va._candidate(_row(1, **{str(column): value}))


@pytest.mark.parametrize(("column", "value"), [(0, "01"), (1, "SYNTHETIC.1"), (4, _row(1)[4][1:])])
@pytest.mark.parametrize("view", [0, 1, 2])
def test_quarantine_blocks_collisions_in_every_reading(va, column, value, view):
    bad = list(_entry(2))
    bad[view] = _row(2, **{str(column): value})
    assert va._count([_entry(1), _entry(3), bad]) == 1


def test_visible_overflow_excluded_even_if_both_readers_agree(va):
    bad = (*_entry(2)[:3], False)
    assert va._count([_entry(1), bad]) == 1
    crossing = {"bbox": (40, 4, 70, 8), "text": "Test", "font": "Helvetica", "alpha": 255, "color": 0}
    assert not va._lines([crossing], 0, 10)[1]


def test_two_capture_digest_covers_quarantine_and_hides_cells(va, capsys, monkeypatch):
    rows = [_entry(i) for i in range(1, 11)] + [(*_entry(11)[:3], False)]
    copies = [rows[:], rows[:]]

    def read(raw):
        print("never log document data")
        return datetime(2026, 12, 26, 12, 0, raw[0]), copies[raw[0]]

    monkeypatch.setattr(va, "_read", read)
    data = [bytes([0]), bytes([1])]
    result = va.review(data)
    assert set(result) == {"count", "rows", "sha256"}
    assert (result["rows"], result["count"], len(result["sha256"])) == (11, 10, 64)
    with pytest.raises(ValueError):
        va.review(data[:1])
    with pytest.raises(ValueError):
        va.review(data[::-1])
    with pytest.raises(ValueError):
        va.review(data[:1] * 2)
    copies[0][-1] = (*_entry(12)[:3], False)
    with pytest.raises(ValueError):
        va.review(data)
    copies[1][-1] = copies[0][-1]
    assert va.review(data)["sha256"] != result["sha256"]
    for copy in copies:
        copy.pop(0)
    with pytest.raises(ValueError):
        va.review(data)
    assert capsys.readouterr().out == ""


def test_synthetic_page_with_actual_pdf_readers(va):
    fitz = pytest.importorskip("fitz")
    pdfplumber = pytest.importorskip("pdfplumber")
    if not hasattr(fitz.Page, "find_tables"):
        pytest.skip("requires the pinned PDF reader")
    with fitz.open() as pdf:
        page = pdf.new_page(width=841.89, height=595.28)
        page.insert_text((50, 40), va._TITLE, fontsize=6)
        page.insert_text((50, 56), "(elab. del 26/12/2026 12:00:00)", fontsize=7)
        top = 102.05
        for j in range(30):
            bottom = top + (17.01 if not j else 14.17323)
            fields = va._HEADER if not j else _row(j)
            for k, field in enumerate(fields):
                x = va._X[k]
                page.draw_rect((x, top, va._X[k + 1], bottom), width=0.1, fill=(0.95, 0.95, 0.95))
                if field:
                    page.insert_text((x + 2, top + 10), field, fontsize=6 if not j else 7)
            top = bottom
        with pdfplumber.open(BytesIO(pdf.tobytes())) as other:
            stamp, body = va._page(other.pages[0], page)
            assert stamp == datetime(2026, 12, 26, 12)
            assert va._count(body) == 29
