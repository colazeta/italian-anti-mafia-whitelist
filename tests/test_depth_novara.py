"""Small synthetic paired workbooks for the private Novara replay."""
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl
import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_novara as m
    return m


def key(i):
    seed = f"01{i:05}123"
    total = sum(sum(map(int, str(int(n) * (1 + j % 2)))) for j, n in enumerate(seed))
    return seed + str(-total % 10)


def row(i):
    return [f"PRIVATE {i}", "Comune di prova", "", key(i), datetime(2026, 6, 3), datetime(2027, 6, 3), ""]


def listing():
    header = ["Ragione sociale", "Sede legale", "Sede secondaria", "Codice fiscale / partita IVA",
              "Data di iscrizione", "Data scadenza", "Aggiornamento in corso"]
    return [field for _ in range(10) for field in [header.copy(), *[row(i) for i in range(10)]]]


def requests():
    header = ["Denominazione", "Sede legale", "Altra sede", "Codice fiscale / partita IVA",
              "Oggetto", "Data istanza", "Note"]
    return [header, *[[f"REQUEST {i}", "Comune di prova", "", key(i), "test", datetime(2026, 1, 1), ""]
                      for i in range(10, 20)]]


def workbook(rows, corrupt=None):
    book = openpyxl.Workbook()
    tab = book.active
    for row in rows:
        tab.append(row)
    other = book.create_sheet()
    book.create_sheet()
    if corrupt:
        corrupt(tab, other)
    buffer = BytesIO()
    book.save(buffer)
    book.close()
    # The historical application reader requires an explicit <v> in columns A and B.
    output = BytesIO()
    with ZipFile(buffer) as archive, ZipFile(output, "w") as out:
        for name in archive.namelist():
            value = archive.read(name)
            if name == "xl/worksheets/sheet1.xml":
                sheet = ET.fromstring(value)
                for cell in sheet.iterfind(".//{*}c"):
                    inline = cell.find("{*}is")
                    if inline is not None and cell.get("r")[0] in "AB":
                        cell.set("t", "str")
                        cell.remove(inline)
                        ET.SubElement(cell, cell.tag[:-1] + "v").text = inline.findtext("{*}t")
                value = ET.tostring(sheet)
            out.writestr(name, value)
    return output.getvalue()


@pytest.fixture
def pair(reader, monkeypatch):
    monkeypatch.setattr(reader, "_HEIGHT", dict(listed=110, applicant=11))
    monkeypatch.setattr(reader, "_SHAPE", dict(listed=(0, 0, 110), applicant=(0, 0, 11)))
    monkeypatch.setattr(reader, "_APPROVED", 10)
    data = {"listed": workbook(listing()), "applicant": workbook(requests())}
    monkeypatch.setattr(reader, "PINS", {role: (sha256(raw).hexdigest(), len(raw)) for role, raw in data.items()})
    return list(data.values())


def test_prior_preserved_exactly_and_repetitions_removed(reader, pair, capsys):
    assert reader.diagnostics(*pair) == dict(
        listed=10, applicant=10, applicant_rows=11, listed_rows=110, listed_repetitions=90,
        listed_excluded_rows=10, sections=10, valid_code=100, complete_dates=100, named=100, formulas=0, no_note=100)
    assert reader.review(*pair) == dict(listed=10, applicant=10, applicant_rows=11, listed_rows=110)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("kind", ["mismatch", "swap", "prior", "xml", "role", "coordinates", "extra_sheet",
                                  "hidden", "conflict", "header", "date", "note", "formula"])
def test_failed_checks_are_private(reader, pair, kind, monkeypatch, capsys):
    if kind == "mismatch":
        pair[0] += b"!"
    elif kind == "swap":
        pair.reverse()
    elif kind == "prior":
        monkeypatch.setattr(reader, "_APPROVED", 11)
    elif kind == "xml":
        monkeypatch.setattr(reader, "_text", lambda node: "PRIVATE")
    else:
        def corrupt(tab, other):
            if kind == "role":
                tab["A1"] = "Oggetto"
            if kind == "coordinates":
                tab["H12"] = "Private"
            if kind == "extra_sheet":
                other["A1"] = "Private"
            if kind == "hidden":
                tab.row_dimensions[2].hidden = True
            if kind == "conflict":
                tab["A2"] = "Private 11"
            if kind == "header":
                tab["D1"] = "Codice fiscale"
            if kind == "date":
                tab["E2"] = "31/02/2026"
            if kind == "note":
                tab["G2"] = "In aggiornamento"
            if kind == "formula":
                tab["G2"] = "=1+2"

        pair[0] = workbook(listing(), corrupt)
        monkeypatch.setitem(reader.PINS, "listed", (sha256(pair[0]).hexdigest(), len(pair[0])))
    with pytest.raises(ValueError, match="^Novara private review failed$"):
        reader.review(*pair)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("case", ["seat", "date", "note", "omitted", "number", "zero", "name", "overlap",
                                   "short", "future", "expired", "invalid", "checksum"])
def test_conflicts_in_both_roles(reader, case):
    listed = listing()
    apps = requests()
    if case == "seat":
        listed[1][1] = "Other"
    if case == "date":
        listed[1][4] = datetime(2026, 6, 4)
    if case == "note":
        listed[1][6] = "Aggiornamento"
    if case == "omitted":
        listed[1][3] = None
    if case == "name":
        apps[1][0] = "Private.0"
    if case == "overlap":
        apps[1][3] = key(0)
    if case == "short":
        apps[1][3] = key(0).lstrip("0")
    for i in range(1, len(listed), 11):
        if case == "number":
            listed[i][3] = int(key(0))
        if case == "zero":
            listed[i][3] = "00000000000"
        if case == "future":
            listed[i][4] = "15-12-2026"
        if case == "expired":
            listed[i][5] = "25/12/2026"
        if case == "invalid":
            listed[i][5] = "31/02/2027"
        if case == "checksum":
            listed[i][3] = "01234567890"
    result = reader._screen(list(map(tuple, listed)), set(), set(), apps, 10)
    assert result["listed"] == 9
    assert result["listed_repetitions"] == 81
