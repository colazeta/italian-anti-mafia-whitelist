"""No original, personal data or network access required."""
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
    path = Path(__file__).parents[1] / "scripts/check_verbano_observation.py"
    spec = spec_from_file_location("verbano_replay", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _numeric(i):
    digits = f"{i:010d}"
    total = sum(sum(map(int, str(int(c) * (1 + j % 2)))) for j, c in enumerate(digits))
    return digits + str(-total % 10)


def _table(check, values, first=False):
    rows = []
    for j, row in enumerate(values):
        y = 117.5 + j * 20
        cells = [(x, y, z, y + 20) for x, z in zip(check._X, check._X[1:])]
        if first and j < 2:
            cells = [(check._X[0], y, check._X[-1], y + 20)] + [None] * 6
        rows.append(Record(cells=cells + [None] * (len(row) - 7)))
    return Record(rows=rows, values=values)


def _glyphs(rows):
    return [{"x0": x, "x1": x + 1, "text": text}
            for row in rows for x, text in ((10, row[0]), (300, row[3]))]


def _raw(chars):
    runs = [{"bbox": (c["x0"], 0, c["x1"], 1), "c": c["text"]} for c in chars]
    return {"blocks": [{"lines": [{"spans": [{"chars": runs}]}]}]}


@pytest.fixture
def source(check, tmp_path, monkeypatch):
    header = [[check._TITLE] + [""] * 6, [""] * 7, list(check._HEADER)]
    body = [[f"SAMPLE {i} END", "SEAT", "", _numeric(i), "ACTIVITY", "12/08/2025", ""]
            for i in range(120, 134)]
    left = [_table(check, header + body[:7], True), _table(check, body[7:]),
            _table(check, [[""] * 8]), _table(check, [[""] * 7])]
    right = deepcopy(left)
    for table in left + right:
        table.extract = lambda t=table: t.values
    pages = [Record(find_tables=lambda t=t: [t], close=lambda: None, chars=_glyphs(t.values)) for t in left]
    hits = []

    def pixels(**options):
        clip = options["clip"]
        assert options["matrix"] == (2, 2) and options["alpha"] is False
        assert clip.x in (check._X[2] + 0.75, check._X[6] + 0.75)
        hits.append(clip.x)
        return Record(width=int(clip.width * 2) + 1, height=int(clip.height * 2) + 1, samples=b"\xff")

    other = [Record(find_tables=lambda t=t: Record(tables=[t]), get_pixmap=pixels,
                    get_text=lambda mode, p=p: _raw(p.chars)) for t, p in zip(right, pages)]
    other[-1].find_tables = lambda: Record(tables=[])
    mock = Record(open=lambda **kwargs: nullcontext(other), csGRAY="gray",
                  Matrix=lambda *args: args, Rect=lambda x, y, a, b: Record(x=x, width=a-x, height=b-y))
    monkeypatch.setitem(sys.modules, "fitz", mock)
    monkeypatch.setitem(sys.modules, "pdfplumber", Record(open=lambda stream: nullcontext(Record(pages=pages))))
    raw = b"synthetic-payload"
    path = tmp_path / "synthetic.pdf"
    path.write_bytes(raw)
    monkeypatch.setattr(check, "DIGEST", sha256(raw).hexdigest())
    monkeypatch.setattr(check, "SIZE", len(raw))
    monkeypatch.setattr(check, "_ROWS", (10, 7, 1, 1))
    monkeypatch.setattr(check, "_SPLIT", {3: 8})
    return Record(path=path, left=left, right=right, pages=pages, other=other, hits=hits)


def test_pinned_input_totals_and_silent_replay(check, source, capsys):
    assert check.verify(source.path, 13) == 13
    assert len(source.hits) == 26
    for wrong in (True, None, 13.0, 9, 12, 14):
        with pytest.raises(ValueError):
            check.verify(source.path, wrong)
    raw = source.path.read_bytes()
    for changed in [raw[:-1], raw + b"x", b"x" + raw[1:]]:
        source.path.write_bytes(changed)
        with pytest.raises(ValueError):
            check.verify(source.path, 13)
    source.path.unlink()
    with pytest.raises(ValueError, match="^Verbano aggregate verification failed$"):
        check.verify(source.path, 13)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("column,value", [
    (0, " -- "), (1, ""), (2, "SECONDARY"), (3, "00000000000"), (3, "00000000017"),
    (3, "0000000001 8"), (3, "A0000000018"), (3, "A" * 16), (4, ""),
    (5, "31/12/2011"), (5, "13/08/2025"), (5, "29/02/2025"), (5, "01.02.2025"),
    (5, ""), (5, "01/01/2025 "), (6, "NOTE"), (6, " "),
])
def test_literal_requirements(check, source, column, value):
    for reader in (source.left, source.right):
        reader[0].values[3][column] = value
    assert check.verify(source.path, 12) == 12


@pytest.mark.parametrize("field", ["key", "stripped", "name"])
def test_split_grid_can_block_but_never_supply_candidates(check, source, field):
    key = _numeric(120)
    value = {"key": key, "stripped": key.lstrip("0"), "name": "sample-120 END"}[field]
    x = 10 if field == "name" else 300
    source.pages[2].chars.append({"x0": x, "x1": x + 1, "text": value})
    assert check.verify(source.path, 12) == 12


@pytest.mark.parametrize("field", [0, 3])
def test_continuation_across_page_boundary_blocks_both_rows(check, source, field):
    for reader in (source.left, source.right):
        reader[1].values[0][field] = ""
    assert check.verify(source.path, 11) == 11


@pytest.mark.parametrize("column", [2, 6])
def test_marks_in_empty_columns_are_excluded(check, source, column):
    original = source.other[0].get_pixmap

    def marked(**options):
        result = original(**options)
        if options["clip"].x == check._X[column] + 0.75:
            result.samples = b"\xff\xfe"
        return result

    source.other[0].get_pixmap = marked
    with pytest.raises(ValueError):
        check.verify(source.path, 13)


@pytest.mark.parametrize("issue", ["title", "heading", "shape", "geometry", "gap", "order", "unmatched",
                                    "glyphs", "split", "last", "extra_page", "error"])
def test_discrepancies_abort_without_disclosing_cells(check, source, issue, capsys):
    table = source.right[0]
    if issue in ("title", "heading"):
        for t in (table, source.left[0]):
            t.values[0 if issue == "title" else 2][0] = "UNAPPROVED"
    if issue == "shape":
        table.rows[0].cells.pop()
    if issue == "geometry":
        table.rows[3].cells[5] = table.rows[3].cells[6]
    if issue == "gap":
        source.left[0].rows[3].cells[5] = None
    if issue == "order":
        table.values[3], table.values[4] = table.values[4], table.values[3]
    if issue == "unmatched":
        table.values.pop()
    if issue == "glyphs":
        source.other[2].get_text = lambda mode: _raw(_glyphs([["UNSEEN", "", "", ""]]))
    if issue == "split":
        source.right[2].rows[0].cells.pop()
    if issue == "last":
        source.left[-1].values[0][-1] = "UNSEEN"
    if issue == "extra_page":
        source.other.append(source.other[-1])
    if issue == "error":
        def fail():
            print("PRIVATE")
            raise RuntimeError("PRIVATE")
        table.extract = fail
    with pytest.raises(ValueError, match="^Verbano aggregate verification failed$"):
        check.verify(source.path, 13)
    assert capsys.readouterr() == ("", "")
