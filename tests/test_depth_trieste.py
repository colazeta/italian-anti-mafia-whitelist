"""Offline-only checks using synthetic Trieste grids and PDF bytes."""
from hashlib import sha256
from pathlib import Path

import pytest


@pytest.fixture
def ts(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_trieste
    return depth_trieste


def _identifier(i):
    digits = [int(x) for x in f"01{i:08d}"]
    n = sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])
    return f"01{i:08d}{-n % 10}"


def _row(i, **changes):
    values = [f"Test {i}", "Seat", "", _identifier(i), "01.01.2026", "01.01.2027", ""]
    for k, v in changes.items():
        values[int(k)] = v
    return tuple(values)


def _entry(i, **changes):
    v = _row(i, **changes)
    return v, v, True, True, True


def _groups():
    prior = [_entry(i) for i in range(1, 40)]
    held = [(*_entry(i)[:-1], False) for i in range(40, 86)]
    return [(prior + held, True, set(), 0)] + [
        ([_entry(1), _entry(86), _entry(i)], True, set(), 0) for i in range(87, 96)]


def test_exact_repetitions_and_previous_partition(ts):
    result = ts._counts(_groups())
    assert result["legacy_listed"] == result["legacy_retained"] == 39
    assert result["sections"] == result["header_sections"] == result["active_sections"] == 10
    assert result["listed"] == 49 and result["listed_repetitions"] == 17
    assert result["listed_rows"] == result["listed_agree_rows"] == 112
    assert result["listed_excluded_rows"] == 46 and result["legacy_overlap"] == 9
    assert result["pages"] == 83 and result["applicant"] == result["applicant_rows"] == 0
    assert result["listed"] + result["listed_repetitions"] + result["listed_excluded_rows"] == result["listed_rows"]


@pytest.mark.parametrize("column,value", [
    (0, "Different"), (1, "Other seat"), (2, "Additional site"), (3, _identifier(150)),
    (3, ""), (4, "02.01.2026"), (5, "02.01.2027"), (6, "update"),
])
def test_conflicting_entries_do_not_supply_a_new_record(ts, column, value):
    grids = _groups()
    grids[1][0][1] = _entry(86, **{str(column): value})
    result = ts._counts(grids)
    assert result["listed"] == 48 and result["legacy_retained"] == 39


def test_no_same_section_repeats_or_promotion_of_prior_exclusions(ts):
    groups = _groups()
    groups[2][0].append(_entry(88))
    groups[3][0].extend([_entry(40), _entry(89, **{"0": "TEST-41"})])
    groups[4][0].append(_entry(999, **{"3": _identifier(1)}))
    result = ts._counts(groups)
    assert result["listed"] == 47 and result["legacy_retained"] == 39
    assert result["listed_repetitions"] == 8


@pytest.mark.parametrize("view", [0, 1])
@pytest.mark.parametrize("column,value", [(0, "TEST.87"), (3, _identifier(87)[1:]), (3, _identifier(87))])
def test_bad_row_can_block_from_either_reader(ts, view, column, value):
    groups = _groups()
    pair = [_row(500), _row(500)]
    pair[view] = _row(500, **{str(column): value})
    groups[8][0].append((*pair, False, False, False))
    assert ts._counts(groups)["listed"] == 48


def test_outside_identifier_and_unbound_section(ts):
    groups = _groups()
    groups[3][2].add(_identifier(87).lstrip("0"))
    groups[2] = (groups[2][0], False, set(), 1)
    result = ts._counts(groups)
    assert result["listed"] == 46
    assert result["header_sections"] == 9 and result["layout_issues"] == 1


@pytest.mark.parametrize("day,sector,valid", [
    ("23.12.2026", 0, True), ("24.12.2026", 0, False),
    ("23.12.2026", 3, False), ("21.12.2026", 3, True),
    ("26.11.2026", 6, True), ("27.11.2026", 6, False), ("31.11.2026", 6, False),
])
def test_sector_specific_first_capture_dates(ts, day, sector, valid):
    assert ts._dates(day, "Confermata iscrizione fino al 26.12.2026", sector) is valid
    assert not ts._dates(day, "25.12.2026", sector)
    assert not ts._dates(day, "24.12.2028", sector)


def test_refuse_legacy_loss(ts):
    groups = _groups()
    groups[0][0][0] = (*groups[0][0][0][:-1], False)
    with pytest.raises(ValueError):
        ts._counts(groups)


def _pin(ts, docs, monkeypatch):
    pins = tuple(dict(url=pin["url"], sha256=sha256(raw).hexdigest(), byte_size=len(raw))
                 for raw, pin in zip(docs, ts.PINS, strict=True))
    monkeypatch.setattr(ts, "PINS", pins)
    monkeypatch.setattr(ts.base, "SIZE", pins[0]["byte_size"])
    monkeypatch.setattr(ts.base, "DIGEST", pins[0]["sha256"])


def test_exact_pins_order_and_closed_logging(ts, capsys, monkeypatch):
    raw = [bytes([i]) for i in range(10)]
    _pin(ts, raw, monkeypatch)
    groups = _groups()

    def read(_, section):
        print("never log document data")
        return groups[section], groups[section], (True,) * 7, 0

    monkeypatch.setattr(ts, "_document", read)
    monkeypatch.setattr(ts, "_BASELINE", 49)
    assert ts.review(*raw) == dict(listed=49, listed_rows=112, applicant=0, applicant_rows=0)
    for wrong in [raw[:-1], raw + raw[:1], raw[::-1], raw[:9] + [b"changed"]]:
        with pytest.raises(ValueError, match="^Trieste private review failed$"):
            ts.review(*wrong)
    groups[1:] = [([], False, set(), 1)] * 9
    with pytest.raises(ValueError):
        ts.review(*raw)
    assert capsys.readouterr() == ("", "")


def _pdf(ts, fitz, marker):
    with fitz.open() as pdf:
        page = pdf.new_page(width=595.32, height=841.92)
        page.insert_text((60, 46), ts.base._SECTOR, fontsize=6)
        page.insert_text((60, 804), ts.base._SECTOR, fontsize=6)
        top = 92.72
        for j, row in enumerate((ts.base._HEADER, _row(1), _row(marker))):
            bottom = top + 44
            for k, value in enumerate(row):
                x = ts.base._X[k]
                page.draw_rect((x, top, ts.base._X[k+1], bottom), width=0.25)
                if value:
                    page.insert_text((x+3, top+15), value, fontsize=2 if not j else 6)
            top = bottom
        return pdf.tobytes()


def test_both_real_readers_and_pixels_for_ten_pinned_synthetic_sections(ts, monkeypatch):
    fitz = pytest.importorskip("fitz")
    pytest.importorskip("pdfplumber")
    if not hasattr(fitz.Page, "find_tables"):
        pytest.skip("requires a PDF reader with table support")
    docs = [_pdf(ts, fitz, i) for i in range(2, 12)]
    _pin(ts, docs, monkeypatch)
    monkeypatch.setattr(ts, "_PAGES", (1,) * 10)
    monkeypatch.setattr(ts, "_PRIOR", 2)
    monkeypatch.setattr(ts, "_BASELINE", 11)
    monkeypatch.setattr(ts.base, "_ROWS", (2,))
    result = ts.diagnostics(*docs)
    assert result["listed"] == 11 and result["legacy_retained"] == 2
    assert result["listed_rows"] == 20 and result["listed_repetitions"] == 9
    assert result["layout_issues"] == result["listed_excluded_rows"] == 0
    assert result["header_sections"] == result["active_sections"] == 10


def test_column_bands_can_bind_a_split_header_but_never_fill_a_missing_heading(ts):
    boxes = [(i*90, 60, (i+1)*90, 120) for i in range(7)]
    parts = [("Ragione", "sociale"), ("Sede", "legale"), ("Sede", "secondaria"),
             ("Codice", "fiscale"), ("Data", "di iscrizione"), ("Data di", "scadenza"),
             ("Aggiornamento", "in corso")]
    chars = [(90*k + 10, 20 + i*10, value) for k, pair in enumerate(parts)
             for i, value in enumerate(pair)]
    assert all(ts._signals(ts._labels(chars, boxes, 60)))
    assert not all(ts._signals(ts._labels(chars[:-1], boxes, 60)))
    assert not all(ts._signals(ts._labels(chars, boxes, 24)))


def test_different_selection_of_equal_size_cannot_replace_baseline(ts, monkeypatch):
    prior = _groups()
    new = _groups()
    new[5][0][2] = _entry(199)
    monkeypatch.setattr(ts, "_BASELINE", 49)
    with pytest.raises(ValueError):
        ts._expanded([(a, b, (True,) * 7, 1) for a, b in zip(prior, new, strict=True)])


def test_new_header_preserves_all_previous_members(ts, monkeypatch):
    prior = _groups()
    new = _groups()
    prior[2] = (prior[2][0], False, set(), 1)
    monkeypatch.setattr(ts, "_BASELINE", ts._counts(prior)["listed"])
    result = ts._expanded([(a, b, (True,) * 7, 1) for a, b in zip(prior, new, strict=True)])
    assert result["prior_listed"] == result["prior_retained"] == 47
    assert result["listed"] == 49 and result["alternate_headers"] == 1
