"""Private replay of both roles against synthetic fixtures only."""
from copy import deepcopy
from datetime import datetime
from html import escape
from io import BytesIO
from pathlib import Path

import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_sondrio
    return depth_sondrio


def _key(i):
    digits = f"01{i:08d}"
    total = sum(sum(map(int, str(int(c) * (1 + j % 2)))) for j, c in enumerate(digits))
    return digits + str(-total % 10)


def _html(grid):
    return ("<table>" + "".join("<tr>" + "".join(f"<td>{escape(v) or '&nbsp;'}</td>" for v in row)
                                + "</tr>" for row in grid) + "</table>").encode()


@pytest.fixture
def tables():
    applicants = [["", "ELENCO IMPRESE RICHIEDENTI ACCESSO WHITE LIST PREFETTURA SONDRIO Ragione sociale",
                   "Sede legale", "Sede secondaria con rappresentanza stabile in Italia",
                   "codice fiscale/partita iva", "data presentazione istanza",
                   "Settore di attività", "Note"] + [""] * 22]
    listed = [["", "A B C D E F ELENCO DITTE ISCRITTE ALLA WHITE LIST DELLA PREFETTURA DI SONDRIO "
               "Ragione sociale", "Sede legale", "Codice fiscale/partita iva",
               "Data richiesta iscrizione/rinnovo", "Data scadenza",
               "Settore di attività", "Note"] + [""] * 32]
    for i in range(13):
        applicants.append(["", f"Richiedente & {i:03d}", "Esempio", "", _key(i), "3/1/2026",
                           "Sez. I - II", ""] + [""] * 22)
        listed.append(["", f"Iscritta & {i:03d}", "Esempio", _key(200 + i),
                       "3/1/2025", "1/2/2027", "Sez. I - II", ""] + [""] * 32)
    return applicants, listed


def _run(check, tables):
    return check.review(list(map(_html, tables)), list(map(_html, tables)))


def test_one_key_across_sectors_and_no_source_text(check, tables, capsys):
    _, listed = tables
    extra = listed[1].copy()
    extra[6] = "Sez.III"
    listed.append(extra)
    assert _run(check, tables) == dict(listed=13, applicant=13, listed_rows=14,
                                       applicant_rows=13, listed_agree_rows=14)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("column,value", [
    (0, "*"), (39, "*"), (1, ""), (2, ""), (3, "00000000000"), (3, "01000000000"),
    (3, "123456789"), (4, "31/2/2026"), (4, "2024-12-01"), (4, "27/12/2026"),
    (5, "26/12/2026"), (5, "27/12/2027"), (5, ""), (6, "Sez. XI"), (6, "Sez. IV - IV"),
    (7, "Aggiornamento in corso"),
])
def test_selective_quarantine(check, tables, column, value):
    tables[1][1][column] = value
    assert _run(check, tables)["listed"] == 12


@pytest.mark.parametrize("column,value", [
    (0, "*"), (1, "Other"), (2, "Other"), (3, "MIXED" + _key(200).lstrip("0")),
    (4, "3/1/2024"), (5, "3/2/2027"), (6, "Sez. II - III"), (7, "Revisione"), (39, "*"),
])
def test_conflicting_occurrence_blocks_group(check, tables, column, value):
    _, listed = tables
    extra = listed[1].copy()
    extra[6] = "Sez. III"
    extra[column] = value
    listed.append(extra)
    result = _run(check, tables)
    assert result["listed"] == result["listed_agree_rows"] == 12


@pytest.mark.parametrize("column,other", [(1, 1), (4, 3)])
def test_cross_role_overlap_blocks_both_sides(check, tables, column, other):
    applicants, listed = tables
    applicants[1][column] = listed[1][other]
    result = _run(check, tables)
    assert result["listed"] == result["applicant"] == 12
    listed[1][39] = "*"
    assert _run(check, tables)["applicant"] == 12


@pytest.mark.parametrize("which", [0, 1])
def test_reject_layout_drift_wrong_role_or_small_group(check, tables, which, capsys):
    raw = list(map(_html, tables))
    for variation in ("layout", "hidden", "too_small", "drift", "role"):
        a = list(raw)
        b = list(raw)
        if variation == "layout":
            a[which] = b[which] = _html([r[:-1] for r in tables[which]])
        if variation == "hidden":
            a[which] = b[which] = raw[which].replace(b"<td>", b"<td hidden>", 1)
        if variation == "too_small":
            a[which] = b[which] = _html(tables[which][:-4])
        if variation == "drift":
            b[which] = raw[which] + b"\n"
        if variation == "role":
            a[which] = b[which] = raw[1 - which]
        with pytest.raises(ValueError, match="^Sondrio combined review failed$"):
            check.review(a, b)
    assert capsys.readouterr() == ("", "")


def _xlsx(grid, change):
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    for i, label in enumerate("ABCDEF", 1):
        sheet.merge_cells(f"B{i}:H{i}")
        sheet.cell(i, 2, label)
    rows = deepcopy(grid)
    rows[0][1] = rows[0][1].removeprefix("A B C D E F ")
    for i, row in enumerate(rows, 7):
        for j, value in enumerate(row, 1):
            if value:
                if i > 7 and j in (5, 6):
                    value = datetime.strptime(value, "%d/%m/%Y")
                sheet.cell(i, j, value)
    sheet.cell(800, 40).number_format = "@"
    change(sheet)
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def test_extra_correspondence_check_on_spreadsheet(check, tables):
    _, grid = tables
    html = _html(grid)
    assert check.verify_listed_workbook(_xlsx(grid, lambda _: None), html) == 0
    for change in (lambda s: setattr(s.row_dimensions[8], "hidden", True),
                   lambda s: setattr(s.column_dimensions["G"], "hidden", True),
                   lambda s: setattr(s.auto_filter, "ref", "B7:H10"),
                   lambda s: setattr(s["F8"], "value", "other"),
                   lambda s: setattr(s["H8"], "value", "=1+2"),
                   lambda s: setattr(s["B8"], "number_format", ";;;"),
                   lambda s: setattr(s["A700"], "value", "outside")):
        with pytest.raises(ValueError, match="^Sondrio listed workbook comparison failed$"):
            check.verify_listed_workbook(_xlsx(grid, change), html)
    grid[1][5] = ""
    untyped = _xlsx(grid, lambda s: setattr(s["F8"], "value", "text"))
    assert check.verify_listed_workbook(untyped, _html(grid)) == 1
    assert _run(check, tables)["listed"] == 12
