"""Private, synthetic-only checks for the Rieti workbook pair."""
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl
import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_rieti as r
    monkeypatch.setattr(r, "_SHAPE", {"listed": (28, 1, 11, 16, 11, 15),
                                     "applicant": (30, 1, 13, 16, 13, 15)})
    monkeypatch.setattr(r, "_APPROVED", 15)
    return r


def _code(i):
    seed = f"01{i:05d}123"
    total = sum(sum(map(int, str(int(n) * (1 + j % 2)))) for j, n in enumerate(seed))
    return seed + str(-total % 10)


def _book(listed, change):
    book = openpyxl.Workbook()
    tab = book.active
    for _ in range(11 if listed else 13):
        tab.append(["Preamble"])
    tab.append([None])
    if listed:
        tab.append(["Column A", "Indirizzo", "Sede legale", "Codice fiscale", "Data iscrizione",
                    "Data scadenza", "Note"])
    else:
        tab.append(["Denominazione", "Sede legale", "Codice fiscale", "Partita IVA", "Note"])
    for i in range(15):
        if listed:
            tab.append([f"Document {i:03d}", "Address", "Seat", _code(i), datetime(2026, 12, 3),
                        datetime(2027, 12, 3), None])
        else:
            tab.append([f"Request {i:03d}", "Example", _code(100 + i), _code(100 + i), None,
                        None, None, datetime(2026, 12, 21)])
    tab.cell(1, 13).number_format = "@"
    change(tab)
    buffer = BytesIO()
    book.save(buffer)
    # The existing application replay checks for literal <v> payloads in A and B.
    out = BytesIO()
    with ZipFile(buffer) as archive, ZipFile(out, "w") as clean:
        for path in archive.namelist():
            content = archive.read(path)
            if path == "xl/worksheets/sheet1.xml":
                sheet = ET.fromstring(content)
                for c in sheet.iterfind(".//{*}c"):
                    val = c.find("{*}is")
                    if val is not None and c.get("r")[0] in "AB":
                        c.set("t", "str")
                        c.remove(val)
                        ET.SubElement(c, c.tag[:-1] + "v").text = val.findtext("{*}t")
                content = ET.tostring(sheet)
            clean.writestr(path, content)
    return out.getvalue()


@pytest.fixture
def pair(check, monkeypatch):
    def make(listed=lambda _: None, applicant=lambda _: None):
        docs = (_book(True, listed), _book(False, applicant))
        monkeypatch.setattr(check, "PINS", {role: (sha256(doc).hexdigest(), len(doc))
                                             for role, doc in zip(("listed", "applicant"), docs, strict=True)})
        return docs
    return make


def test_disjoint_data_and_physical_denominators(check, pair, capsys):
    docs = pair()
    assert check.review(*docs) == dict(listed=15, applicant=15, listed_rows=28, applicant_rows=30)
    stats = check.diagnostics(*docs)
    assert stats["listed_excluded_rows"] == 13 and stats["listed_overlap"] == 0
    assert all(type(count) is int for count in stats.values())
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("column,value", [
    ("C", None), ("D", "00000000000"), ("D", "01000000000"), ("D", int(_code(0))),
    ("D", _code(0) + " "), ("D", None), ("E", "03/12/2026"), ("E", datetime(2026, 12, 4)),
    ("E", datetime(2011, 12, 31)), ("E", datetime(2026, 5, 1, 1)), ("F", None),
    ("F", datetime(2026, 12, 21)), ("F", datetime(2027, 12, 4)), ("G", "In aggiornamento"),
    ("G", " "), ("G", "=1+2"), ("H", "In attesa"), ("H", _code(23)), ("M", "Rinnovo"),
])
def test_unqualified_row_held(check, pair, column, value):
    docs = pair(listed=lambda s: setattr(s[column + "14"], "value", value))
    assert check.review(*docs)["listed"] == 14


@pytest.mark.parametrize("column,value", [
    ("A", "DOCUMENT-000"), ("C", _code(0)), ("D", int(_code(0))), ("M", "MIXED " + _code(0)),
])
def test_any_application_cell_can_veto_an_identifier(check, pair, column, value):
    docs = pair(applicant=lambda s: setattr(s[column + "16"], "value", value))
    stats = check.diagnostics(*docs)
    assert stats["listed"] == 14 and stats["listed_overlap"] == 1 and stats["applicant"] == 15


def test_excluded_duplicate_vetoes_every_occurrence(check, pair):
    def change(s):
        s["D15"] = _code(0)
        s["G15"] = "Suspended"

    assert check.review(*pair(listed=change))["listed"] == 13


@pytest.mark.parametrize("edit", [
    lambda s: setattr(s.column_dimensions["D"], "hidden", True),
    lambda s: setattr(s.row_dimensions[13], "hidden", True),
    lambda s: setattr(s["D13"], "value", "Partita IVA"),
    lambda s: setattr(s["B13"], "value", "Sede legale"),
    lambda s: setattr(s["F13"], "value", "Data domanda"),
    lambda s: setattr(s["A13"], "value", "Ragione sociale"),
    lambda s: setattr(s["G13"], "value", "Data iscrizione"),
    lambda s: setattr(s["N3"], "value", "Out of bounds"),
    lambda s: s.parent.create_sheet(),
])
def test_structural_failures(check, pair, edit, capsys):
    with pytest.raises(ValueError, match="^Rieti private review failed$"):
        check.review(*pair(listed=edit))
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("edit", [
    lambda s: setattr(s.row_dimensions[16], "hidden", True),
    lambda s: setattr(s["D15"], "value", "Codice fiscale"),
    lambda s: setattr(s["H16"], "value", datetime(2026, 12, 22)),
    lambda s: setattr(s["A16"], "value", "Request 001"),
])
def test_applicant_agreement_required(check, pair, edit):
    with pytest.raises(ValueError, match="^Rieti private review failed$"):
        check.review(*pair(applicant=edit))


def test_visibility_mask_and_formula_are_not_repaired(check, pair):
    def change(s):
        s["D14"].number_format = ";;;"
        s.row_dimensions[15].hidden = True
        s["A16"] = "=1+2"
        s.merge_cells("D17:E17")

    stats = check.diagnostics(*pair(listed=change))
    assert stats["listed"] == 11 and stats["formulas"] == 1 and stats["layout_issues"] == 4


def test_pins_reader_disagreement_and_no_values(check, pair, monkeypatch, capsys):
    listed, applicant = pair()
    for bad in ((applicant, listed), (listed[:-1], applicant), (listed, applicant + b"x")):
        with pytest.raises(ValueError, match="^Rieti private review failed$"):
            check.review(*bad)
    monkeypatch.setattr(check, "_text", lambda node: "PRIVATE")
    with pytest.raises(ValueError, match="^Rieti private review failed$"):
        check.review(listed, applicant)
    assert capsys.readouterr() == ("", "")
