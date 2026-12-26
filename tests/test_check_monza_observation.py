"""Synthetic grids only. The original, rendered cells and identity data stay private."""
from contextlib import nullcontext
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from types import SimpleNamespace as Record

import pytest


@pytest.fixture
def check():
    path = Path(__file__).parents[1] / "scripts/check_monza_observation.py"
    spec = spec_from_file_location("monza_replay", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _numeric(i):
    digits = f"{i:010d}"
    total = sum(sum(map(int, str(int(c) * (1 + j % 2)))) for j, c in enumerate(digits))
    return digits + str(-total % 10)


def _table(check, i):
    grid = []
    values = [list(check._HEADER)]
    for j in range(5):
        top = 147.6 + j * 40
        grid.append(Record(cells=[(a, top, b, top + 40) for a, b in zip(check._X, check._X[1:])]))
        if j:
            index = 10 * i + j
            values.append([f"PRIVATE {index}", "SEAT", _numeric(index), "WORK", "27/10/2026", "", ""])
    return Record(rows=grid, values=values)


@pytest.fixture
def source(check, tmp_path, monkeypatch):
    # Every page has three ordinary rows, then a row with an incomplete bottom rule.
    left = [_table(check, i) for i in range(4)]
    right = deepcopy(left)
    left[0].values[-1][-1] = right[0].values[-1][-1] = "03/05/2026"
    for i, columns in enumerate(((5, 6), (5, 6), (1,), (3,))):
        for j in columns:
            left[i].rows[-1].cells[j] = None
            left[i].values[-1][j] = None
    for table in left + right:
        table.extract = lambda t=table: t.values
    pages = [Record(find_tables=lambda t=t: [t], close=lambda: None) for t in left]
    hits = []

    def pixels(**options):
        box = options["clip"]
        assert options["matrix"] == (2, 2) and options["alpha"] is False
        assert box.x in (check._X[5] + 0.75, check._X[6] + 0.75)
        hits.append(box)
        return Record(width=int(box.width * 2) + 1, height=int(box.height * 2) + 1, samples=b"\xff")

    other = [Record(find_tables=lambda t=t: Record(tables=[t]), get_pixmap=pixels) for t in right]
    mock = Record(open=lambda **kwargs: nullcontext(other), csGRAY="gray",
                  Matrix=lambda *args: args, Rect=lambda x, y, a, b: Record(x=x, width=a-x, height=b-y))
    monkeypatch.setitem(sys.modules, "fitz", mock)
    monkeypatch.setitem(sys.modules, "pdfplumber", Record(open=lambda stream: nullcontext(Record(pages=pages))))
    raw = b"synthetic-payload"
    path = tmp_path / "synthetic.pdf"
    path.write_bytes(raw)
    monkeypatch.setattr(check, "DIGEST", sha256(raw).hexdigest())
    monkeypatch.setattr(check, "SIZE", len(raw))
    monkeypatch.setattr(check, "_PAGES", 4)
    monkeypatch.setattr(check, "_ROWS", 16)
    return Record(path=path, left=left, right=right, pages=other, hits=hits)


def test_pinned_input_totals_and_no_record_output(check, source, capsys):
    assert check.verify(source.path, 12) == 12
    assert len(source.hits) == 24
    for wrong in (True, None, 12.0, 9, 11, 13):
        with pytest.raises(ValueError):
            check.verify(source.path, wrong)
    raw = source.path.read_bytes()
    for changed in [raw[:-1], raw + b"x", b"x" + raw[1:]]:
        source.path.write_bytes(changed)
        with pytest.raises(ValueError):
            check.verify(source.path, 12)
    source.path.unlink()
    with pytest.raises(ValueError, match="^Monza aggregate verification failed$"):
        check.verify(source.path, 12)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("column,value", [
    (0, " -- "), (1, ""), (2, "00000000000"), (2, "00000000017"), (2, "0000000018"),
    (2, "0000000001 8"), (2, "A0000000018"), (2, "A" * 16), (3, ""),
    (4, "31/12/2011"), (4, "28/10/2026"), (4, "29/02/2025"), (4, "01.02.2026"),
    (4, ""), (4, "01/01/2026 "), (5, "01/04/2025"), (6, "01/04/2025"), (5, None), (6, " "),
])
def test_candidate_requires_literal_unambiguous_values(check, source, column, value):
    for reader in (source.left, source.right):
        reader[0].values[1][column] = value
    assert check.verify(source.path, 11) == 11


@pytest.mark.parametrize("kind", ["key", "stripped", "space", "name"])
def test_collision_even_with_a_geometrically_unusable_row(check, source, kind):
    for reader in (source.left, source.right):
        row = reader[1].values[-1]
        key = reader[0].values[1][2]
        if kind == "name":
            row[0] = "private-1"
        else:
            row[2] = {"key": key, "stripped": key.lstrip("0"), "space": key + " "}[kind]
    assert check.verify(source.path, 11) == 11


@pytest.mark.parametrize("issue", ["header", "shape", "geometry", "gap", "order", "unmatched",
                                    "new_difference", "extra_row", "extra_page", "error"])
def test_unexpected_discrepancy_aborts_without_leaking_cells(check, source, issue, capsys):
    table = source.right[0]
    if issue == "header":
        table.values[0][2] = "UNAPPROVED"
    if issue == "shape":
        table.rows[0].cells.pop()
    if issue == "geometry":
        table.rows[1].cells[5] = table.rows[1].cells[6]
    if issue == "gap":
        source.left[0].rows[1].cells[5] = None
    if issue == "order":
        table.values[1], table.values[2] = table.values[2], table.values[1]
    if issue == "unmatched":
        table.values.pop()
    if issue == "new_difference":
        table.values[-1][0] = "PRIVATE DIVERGENCE"
    if issue == "extra_row":
        table.rows.append(table.rows[-1])
    if issue == "extra_page":
        source.pages.append(source.pages[-1])
    if issue == "error":
        def fail():
            print("PRIVATE")
            raise RuntimeError("PRIVATE")
        table.extract = fail
    with pytest.raises(ValueError, match="^Monza aggregate verification failed$"):
        check.verify(source.path, 12)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("cell", [5, 6])
def test_faint_mark_disqualifies_empty_text(check, source, cell):
    original = source.pages[0].get_pixmap

    def marked(**options):
        result = original(**options)
        if options["clip"].x == check._X[cell] + 0.75:
            result.samples = b"\xff\xfe"
        return result

    source.pages[0].get_pixmap = marked
    with pytest.raises(ValueError):
        check.verify(source.path, 12)
