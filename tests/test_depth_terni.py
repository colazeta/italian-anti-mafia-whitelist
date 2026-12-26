"""Small synthetic Terni-like workbooks. No original data or network access."""
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import openpyxl
import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_terni as m
    return m


def key(i):
    seed = f"01{i:05}123"
    total = sum(sum(map(int, str(int(n) * (1 + j % 2)))) for j, n in enumerate(seed))
    return seed + str(-total % 10)


def row(i):
    return [f"PRIVATE {i}", "Comune di prova", None, key(i), "03/06/2026", "03/06/2027", None]


def pending(i):
    return [*row(i)[:4], None, None, " IN ISTRUTTORIA "]


def document():
    book = openpyxl.Workbook()
    tab = book.active
    tab["A11"] = "Intestazione"
    tab["A1048576"].number_format = "0"
    original = row(1)
    original[4:6] = datetime(2026, 6, 3), datetime(2027, 6, 3)
    formula = row(5)
    formula[5] = "=1+2"
    for i, record in enumerate([original, original, row(2), row(2), pending(3), pending(3), formula], 12):
        for j, value in enumerate(record, 1):
            tab.cell(i, j, value)
    tab.cell(18, 256, "fine")
    data = BytesIO()
    book.save(data)
    book.close()
    return data.getvalue()


@pytest.fixture
def workbook(monkeypatch, reader):
    data = document()
    for field, value in dict(DIGEST=sha256(data).hexdigest(), SIZE=len(data), _PREVIOUS=1, _LAST=18).items():
        monkeypatch.setattr(reader, field, value)
    return data


def test_reproduce_legacy_without_admitting_undated_procedures(reader, workbook, capsys):
    values = reader.diagnostics(workbook)
    assert values == dict(listed=1, listed_rows=5, applicant_rows=2, review_distinct=1,
                          extra_listing_candidates=1, text_listing_rows=2, formula_rows=1)
    assert all(type(v) is int for v in values.values()) and "applicant" not in values
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("failure", ["digest", "size", "geometry", "prior", "xml"])
def test_fail_closed_on_drift(reader, workbook, monkeypatch, failure, capsys):
    if failure == "digest":
        workbook = b"!" + workbook[1:]
    if failure == "size":
        workbook += b"!"
    if failure == "geometry":
        monkeypatch.setattr(reader, "_LAST", 17)
    if failure == "prior":
        monkeypatch.setattr(reader, "_PREVIOUS", 2)
    if failure == "xml":
        monkeypatch.setattr(reader, "_text", lambda cell: "PRIVATE")
    with pytest.raises(ValueError, match="^Terni private review failed$"):
        reader.diagnostics(workbook)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("change", ["name", "different", "short", "role", "formula", "empty", "date",
                                    "expiry", "already_counted", "checksum", "review", "numeric"])
def test_additional_listing_signals_exclude_ambiguous_evidence(reader, change):
    original = row(1)
    other = row(1)
    formulas, previous = set(), set()
    if change == "name":
        other[0] = "Other"
    if change == "different":
        other[3] = key(3)
    if change == "short":
        other[3] = key(1).lstrip("0")
    if change == "role":
        other = pending(1)
    if change == "formula":
        formulas.add((13, 3))
    if change == "empty":
        original[1] = other[1] = ""
    if change == "date":
        original[4] = other[4] = "31/02/2026"
    if change == "expiry":
        original[5] = other[5] = "05/06/2027"
    if change == "already_counted":
        previous.add((reader._clean(original[0]), reader._clean(original[1]), datetime(2026, 6, 3).date()))
    if change == "checksum":
        original[3] = other[3] = "01234567890"
    if change == "review":
        original[6] = other[6] = "IN AGGIORNAMENTO"
    if change == "numeric":
        original[3] = other[3] = int(key(1))
    result = reader._counts({12: original, 13: other}, formulas, previous)
    assert result["extra_listing_candidates"] == result["review_distinct"] == 0


@pytest.mark.parametrize("field,value", [(4, "01-01-2024"), (5, "12-12-2026"), (6, "Aggiornamento")])
def test_review_signals_require_exact_status_and_two_blank_dates(reader, field, value):
    record = pending(1)
    record[field] = value
    values = reader._counts({12: record}, set(), set())
    assert values["review_distinct"] == values["applicant_rows"] == 0
