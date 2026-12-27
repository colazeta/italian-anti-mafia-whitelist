"""Synthetic, offline Salerno section I fixtures. No original data."""
from hashlib import sha256
from html import escape
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest


@pytest.fixture
def check():
    spec = spec_from_file_location("salerno", Path(__file__).parents[1] / "scripts/review_salerno.py")
    m = module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _key(i):
    stem = f"01{i:05}123"
    total = sum(sum(map(int, str(int(n) * (1 + j % 2)))) for j, n in enumerate(stem))
    return stem + str(-total % 10)


def _row(i):
    return [f"PRIVATE & test {i}", "Comune di prova", "", _key(i), "01-08-2026", "01-08-2027", ""]


def _page(rows):
    header = ["Ragione sociale", "Sede legale", "Sede secondaria", "P.IVA o Cod. Fisc.",
              "Data iscrizione", "Data scadenza", "In Agg."]
    labels = "".join(f'<th scope="col">{v}</th>' for v in header)
    parts = ['<title>Prefettura di Salerno - White List</title><h4>Prefettura di Salerno</h4>',
             '<h5>Sezione I: <strong>Estrazione, fornitura e trasporto di terra e materiali inerti</strong></h5>',
             '<form action="elencoditteiscritte.php"><input name="settore" value="3">'
             '<input name="query" value=""></form>', f'<p>L’elenco contiene {len(rows)} righe</p>',
             f'<table class="table table-sm"><thead><tr>{labels}</tr></thead><tbody>']
    for row in rows:
        parts.append("<tr>")
        for j, value in enumerate(row):
            style = ' style="width: 100px;"' if j in (4, 5) else ""
            parts.append(f'<td{style}>{escape(value)}</td>')
        parts.append("</tr>")
    return ("".join(parts) + "</tbody></table>").encode()


def test_salerno_exact_raw_digest_and_all_row_conflicts(check, capsys):
    rows = [_row(i) for i in range(16)]
    # Invalid rows must still prevent acceptance of the three colliding candidates.
    rows[13][0] = "private TEST.0"
    rows[13][6] = "X"
    rows[14][3] = _key(1).lstrip("0")
    rows[15][3] = f"IVA {_key(2)}."
    raw = _page(rows)
    assert check.review([raw]) == {"count": 10, "rows": 16, "sha256": sha256(raw).hexdigest()}
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize(("column", "value"), [
    (0, " -- "), (1, ""), (3, "00000000000"), (3, "0" * 10 + "1"), (3, "01234567890"),
    (3, "X" * 16), (4, "31-02-2026"), (4, "01-08-2027"), (5, " 01-08-2027"),
    (5, "01-09-2027"), (6, "X"), (6, " "), (6, "note"),
])
def test_salerno_quarantines_ambiguous_rows_and_honours_threshold(check, column, value):
    rows = [_row(i) for i in range(11)]
    rows[-1][column] = value
    assert check.review([_page(rows)])["count"] == 10
    with pytest.raises(ValueError):
        check.review([_page(rows[1:])])


@pytest.mark.parametrize(("before", "after"), [
    (b"Sezione I:", b"Sezione II:"), (b'value="3"', b'value="4"'), (b'value=""', b'value="PRIVATE"'),
    (b"10 righe", b"11 righe"), (b"Data iscrizione", b"Data prima istanza"),
    (b"Salerno", b"PRIVATE"), (b"In Agg.", b"Note"), (b"<td>", b"<td hidden>"),
    (b"<tbody>", b'<tbody style="display:none">'), (b"<td></td>", b"<td><img></td>"),
    (b"<td></td>", b""), (b"<td></td>", b"<td><!--X--></td>"),
])
def test_salerno_rejects_filter_changes_or_unreadable_cells(check, before, after, capsys):
    raw = _page([_row(i) for i in range(10)]).replace(before, after, 1)
    with pytest.raises(ValueError, match="^Salerno section I verification failed$"):
        check.review([raw])
    assert capsys.readouterr() == ("", "")


def test_salerno_never_adds_sectors_or_admits_reader_disagreement(check, monkeypatch):
    raw = _page([_row(i) for i in range(10)])
    for inputs in ([], [raw, raw], [b"\xff"]):
        with pytest.raises(ValueError):
            check.review(inputs)
    monkeypatch.setattr(check._Reader, "close", lambda self: self.rows[-1].__setitem__(6, "X"))
    with pytest.raises(ValueError):
        check.review([raw])
