"""Synthetic Vercelli checks. Neither the PDF nor any original row belongs in tests."""
from copy import deepcopy
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def check():
    path = Path(__file__).parents[1] / "scripts/check_vercelli_observation.py"
    spec = spec_from_file_location("check_vercelli_observation", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _numeric(i):
    prefix = f"{i:010d}"
    total = sum(sum(map(int, str(int(c) * (1 if j % 2 == 0 else 2)))) for j, c in enumerate(prefix))
    return prefix + str(-total % 10)


def _row(i):
    return [f"PRIVATE TEST {i}", "SEAT", "", _numeric(i), "I - X", "",
            "01/01/2025", "21.12.2026", "26/12/2027", ""]


@pytest.fixture
def source(check, tmp_path, monkeypatch):
    # Use the actual table lengths, including the first-page header and final legend.
    pages = [[list(check._HEADER)], [], [], []]
    for j, count in enumerate(check._BODY):
        for i in range(count):
            row = _row(100 * j + i + 1)
            if i >= 4:
                row[9] = "IN FASE DI AGGIORNAMENTO"
            pages[j].append(row)
    pages[2].extend([["LEGEND"] + [""] * 9 for _ in range(12)])
    path = tmp_path / "synthetic.pdf"
    raw = b"synthetic-payload"
    path.write_bytes(raw)
    monkeypatch.setattr(check, "DIGEST", sha256(raw).hexdigest())
    monkeypatch.setattr(check, "SIZE", len(raw))
    monkeypatch.setattr(check, "_plumber", lambda payload: deepcopy(pages))
    monkeypatch.setattr(check, "_mupdf", lambda payload: deepcopy(pages))
    return path, pages


def test_aggregate_only_and_exact_bytes(check, source, capsys):
    path, pages = source
    pages[0][1][6:9] = ["01/01/2012", "", "26/12/2026"]
    pages[0][2][6:9] = ["21/12/2026", "", "26.12.2026"]
    assert check.verify(path, 12) == 12
    for expected in [None, True, 12.0, 9, 11, 13]:
        with pytest.raises(ValueError):
            check.verify(path, expected)
    original = path.read_bytes()
    for changed in [original[:-1], original + b"x", b"x" + original[1:]]:
        path.write_bytes(changed)
        with pytest.raises(ValueError):
            check.verify(path, 12)
    path.unlink()
    with pytest.raises(ValueError, match="^Vercelli aggregate verification failed$"):
        check.verify(path, 12)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("column,value", [
    (0, " -- "), (1, None), (2, "Unreviewed"), (3, "00000000000"), (3, "00000000017"),
    (3, "0000000018"), (3, "0000000001 8"), (3, "A0000000018"), (4, "XI"), (4, None),
    (5, "PENDING"), (6, "31/12/2011"), (6, "22/12/2026"), (6, ""), (6, "30/02/2025"),
    (6, "01.01/2025"), (7, "01/01/2025"), (7, "31/12/2024"), (7, "22/12/2026"),
    (7, "not a date"), (8, "25/12/2026"), (8, ""), (9, "IN FASE DI AGGIORNAMENTO"),
])
def test_incomplete_ambiguous_or_inconsistent_rows_are_held(check, source, column, value):
    path, pages = source
    pages[0][1][column] = value
    assert check.verify(path, 11) == 11


@pytest.mark.parametrize("kind", ["exact", "short", "spaced", "name"])
def test_a_collision_in_an_excluded_row_also_blocks(check, source, kind):
    path, pages = source
    key = pages[0][1][3]
    held = pages[2][4]
    if kind == "name":
        held[0] = "private-test 1"
    else:
        held[3] = {"exact": key, "short": key.lstrip("0"), "spaced": key + " "}[kind]
    assert check.verify(path, 11) == 11


@pytest.mark.parametrize("change", ["header", "unselected", "order", "shape", "tail", "exception"])
def test_reader_disagreement_rejects_all_without_disclosure(check, source, monkeypatch, change, capsys):
    path, pages = source

    def other(payload):
        copy = deepcopy(pages)
        if change == "header":
            copy[0][0][6] = "Application"
        if change == "unselected":
            copy[1][10][0] = "PRIVATE DIVERGENCE"
        if change == "order":
            copy[2][1], copy[2][2] = copy[2][2], copy[2][1]
        if change == "shape":
            copy[0].pop()
        if change == "tail":
            copy[2][-1] = _row(999)
        if change == "exception":
            raise ValueError("PRIVATE")
        return copy

    monkeypatch.setattr(check, "_mupdf", other)
    with pytest.raises(ValueError, match="^Vercelli aggregate verification failed$"):
        check.verify(path, 12)
    assert capsys.readouterr() == ("", "")


def test_drawing_reader_maps_words_by_cell_and_excludes_title(check):
    def rule(x, y, width, height):
        return "re", SimpleNamespace(x0=x, x1=x + width, y0=y, y1=y + height,
                                      width=width, height=height)

    verticals = [rule(10 + 50 * i, 20, 0.2, 20) for i in range(11)]
    rules = verticals + [rule(10, y, 500, 0.2) for y in (20, 30, 40)]
    page = SimpleNamespace(
        get_drawings=lambda: [{"items": rules}],
        get_text=lambda mode: [(15, 2, 22, 6, "TITLE"), (25, 21, 38, 27, "TEST"),
                               (11, 21, 22, 27, "PRIVATE"), (468, 32, 481, 37, "NOTE")],
    )
    assert check._drawn_grid(page) == [
        ["PRIVATE TEST"] + [""] * 9,
        [""] * 9 + ["NOTE"],
    ]
