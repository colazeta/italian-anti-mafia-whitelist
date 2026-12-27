"""Synthetic public fixtures, independent of the private applicant captures."""
from datetime import datetime
from hashlib import sha256
from html import escape
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path

import pytest


@pytest.fixture
def check():
    path = Path(__file__).parents[1] / "scripts/review_sondrio.py"
    spec = spec_from_file_location("review_sondrio", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _key(i):
    digits = f"01{i:08d}"
    total = sum(sum(map(int, str(int(c) * (1 + j % 2)))) for j, c in enumerate(digits))
    return digits + str(-total % 10)


@pytest.fixture
def grid():
    header = ["", "A B C D E F G ELENCO IMPRESE RICHIEDENTI ACCESSO WHITE LIST PREFETTURA SONDRIO "
              "Ragione sociale", "Sede legale", "Sede secondaria con rappresentanza stabile in Italia",
              "codice fiscale/partita iva", "data presentazione istanza", "Settore di attività", "Note"]
    return [header + [""] * 22] + [["", f"Test & {i:03d}", "Esempio", "", _key(i), "31/5/2026",
                                    "Sez. I - II - X", ""] + [""] * 22 for i in range(12)]


def _html(grid):
    return ("<table>" + "".join("<tr>" + "".join(f"<td>{escape(v) or '&nbsp;'}</td>" for v in row)
                                + "</tr>" for row in grid) + "</table>").encode()


def test_only_totals_and_exact_digest(check, grid, capsys):
    raw = _html(grid)
    assert check.review([raw, raw]) == {"rows": 12, "count": 12, "sha256": sha256(raw).hexdigest()}
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("column,value", [
    (1, ""), (2, ""), (3, "extra"), (4, "00000000000"), (4, "01000000000"),
    (4, "01 000000008"), (5, "31/2/2026"), (5, "27/12/2026"), (5, "31/05/26"),
    (6, "Sez. XI"), (6, "Sez. I - I"), (7, "note"),
])
def test_exclude_incomplete_or_ambiguous_rows(check, grid, column, value):
    grid[1][column] = value
    assert check.review([_html(grid)] * 2)["count"] == 11


@pytest.mark.parametrize("column,value", [(1, "Tèst.000"), (4, "MIXED / " + _key(0).lstrip("0"))])
def test_ineligible_row_still_invalidates_a_duplicate(check, grid, column, value):
    grid[-1][2] = ""
    grid[-1][column] = value
    assert check.review([_html(grid)] * 2)["count"] == 10


def test_reject_drift_layout_and_low_support(check, grid):
    raw = _html(grid)
    for payloads in ([raw], [raw, raw + b"\n"], [_html(grid[:-3])] * 2,
                     [raw.replace(b"RICHIEDENTI", b"ISCRITTE")] * 2,
                     [raw.replace(b"<td>", b'<td hidden="">', 1)] * 2,
                     [raw.replace(b"<tr>", b'<tr style="display:none">', 1)] * 2):
        with pytest.raises(ValueError, match="^Sondrio applicant review failed$"):
            check.review(payloads)
    grid[-1][-1] = "unexpected"
    with pytest.raises(ValueError):
        check.review([_html(grid)] * 2)


def _workbook(grid, change):
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    for i, label in enumerate("ABCDEFG", 2):
        sheet.merge_cells(f"B{i}:H{i}")
        sheet.cell(i, 2, label)
    for i, row in enumerate(grid, 9):
        for j, cell in enumerate(row, 1):
            if cell:
                if i == 9 and j == 2:
                    cell = cell.removeprefix("A B C D E F G ")
                if i > 9 and j == 6:
                    cell = datetime.strptime(cell, "%d/%m/%Y")
                sheet.cell(i, j, cell)
    sheet.cell(9, 30).number_format = "@"
    change(sheet)
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def test_offline_export_check_includes_excluded_rows(check, grid):
    grid[-1][2] = ""
    html = _html(grid)
    assert check.verify_workbook(_workbook(grid, lambda _: None), html) is None
    for change in (lambda s: setattr(s.row_dimensions[10], "hidden", True),
                   lambda s: setattr(s.auto_filter, "ref", "B9:H21"),
                   lambda s: setattr(s["E21"], "value", "different"),
                   lambda s: setattr(s["F10"], "value", datetime(2026, 5, 30)),
                   lambda s: setattr(s["H10"], "value", "=1+2")):
        with pytest.raises(ValueError, match="^Sondrio workbook comparison failed$"):
            check.verify_workbook(_workbook(grid, change), html)
