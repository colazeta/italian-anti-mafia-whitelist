"""Private Mantova reconciliation on synthetic workbooks only."""
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import depth_mantova
    return depth_mantova


def _code(i):
    digits = f"01{i:08d}"
    checksum = sum(sum(map(int, str(int(c) * (1 + j % 2)))) for j, c in enumerate(digits))
    return digits + str(-checksum % 10)


@pytest.fixture
def example(monkeypatch, check):
    def make(change=lambda _: None):
        book = Workbook()
        sheet = book.active
        for c, text in zip("BMNOPQR", ("Ragione sociale", "Sede legale", "N O T E",
                                      "Codice fiscale - partita IVA", "Data di iscrizione",
                                      "Data di scadenza", "Istruttoria in corso"), strict=True):
            sheet[f"{c}16"] = text
        for i in range(17, 44):
            sheet[f"B{i}"] = f"Synthetic {i:03d}"
            sheet[f"M{i}"] = "Example"
            sheet[f"O{i}"] = _code(i)
            if i < 30:
                sheet[f"P{i}"] = datetime(2026, 12, 26)
                sheet[f"Q{i}"] = datetime(2027, 12, 26)
            elif i < 43:
                sheet[f"N{i}"] = "Nuova iscrizione"
                sheet[f"R{i}"] = datetime(2025, 1, 23)
            else:
                sheet[f"P{i}"] = datetime(2025, 10, 30)
                sheet[f"Q{i}"] = "=P43+365"
            for c in "PQR":
                sheet[f"{c}{i}"].number_format = "[$-410]dd/mm/yyyy"
        change(sheet)
        buffer = BytesIO()
        book.save(buffer)
        raw = buffer.getvalue()
        monkeypatch.setattr(check.base, "_LAST", sheet.max_row)
        monkeypatch.setattr(check.base, "SIZE", len(raw))
        monkeypatch.setattr(check.base, "DIGEST", sha256(raw).hexdigest())
        monkeypatch.setattr(check, "_NEW", 13)
        monkeypatch.setattr(check, "_APPROVED", 13)
        monkeypatch.setattr(check, "_FORMULAS", 1)
        return raw
    return make


def test_reproduce_both_populations_without_values(check, example, capsys):
    raw = example()
    assert check.review(raw) == dict(listed=13, applicant=13, listed_rows=14, applicant_rows=13)
    audit = check.diagnostics(raw)
    assert audit["combined_rows"] == 27 and audit["unassigned_rows"] == 0
    assert audit["formulas"] == 1 and audit["layout_issues"] == 0
    assert all(type(count) is int for count in audit.values())
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("column,value", [
    ("B", " "), ("M", "0"), ("N", "Rinnovo"), ("N", "Nuova iscrizione"),
    ("O", "01000000000"), ("O", "00000000000"), ("O", 12345678901), ("O", " " + _code(17)),
    ("P", datetime(2011, 12, 31)), ("P", datetime(2026, 12, 27)), ("P", None),
    ("P", "26/12/2026"), ("Q", "26/12/2027"), ("Q", None), ("Q", datetime(2026, 12, 26)),
    ("Q", datetime(2027, 12, 27)), ("R", datetime(2026, 4, 5)), ("R", "in corso"),
])
def test_exclude_incomplete_or_ambiguous_occurrence(check, example, column, value):
    raw = example(lambda s: setattr(s[column + "17"], "value", value))
    assert check.review(raw) == dict(listed=12, applicant=13, listed_rows=14, applicant_rows=13)


@pytest.mark.parametrize("column,value", [
    ("B", "SÝNTHÉTIC-017"), ("O", _code(17)), ("O", int(_code(17))),
    ("O", "CODE:" + _code(17)), ("O", " " + _code(17)),
])
def test_unselected_rows_can_block_listing(check, example, column, value):
    raw = example(lambda s: setattr(s[column + "43"], "value", value))
    assert check.review(raw)["listed"] == 12


@pytest.mark.parametrize("edit", [
    lambda s: setattr(s.row_dimensions[17], "hidden", True),
    lambda s: setattr(s.column_dimensions["P"], "hidden", True),
    lambda s: setattr(s["O17"], "number_format", ";;;"),
    lambda s: s.merge_cells("M17:N17"),
    lambda s: setattr(s["R16"], "value", "Alternative"),
    lambda s: setattr(s["Q17"], "value", "=1+2"),
    lambda s: setattr(s["C17"], "value", "=1"),
    lambda s: setattr(s["Q43"], "value", None),
    lambda s: setattr(s["P17"], "value", datetime(2026, 2, 1, 3)),
    lambda s: setattr(s["O30"], "value", _code(17)),
    lambda s: setattr(s["B30"], "value", "Synthetic 017"),
    lambda s: setattr(s["P30"], "value", datetime(2025, 1, 1)),
])
def test_layout_or_approved_count_drift_refused(check, example, edit, capsys):
    with pytest.raises(ValueError, match="^Mantova private review failed$"):
        check.review(example(edit))
    assert capsys.readouterr() == ("", "")


def test_pins_disagreement_and_disclosure(check, example, monkeypatch, capsys):
    raw = example()
    reader = check.base._library_rows
    for other in (raw[:-1], raw + b"a", b"x" + raw[1:], bytearray(raw), None):
        with pytest.raises(ValueError, match="^Mantova private review failed$"):
            check.review(other)

    def inconsistent(payload):
        rows = reader(payload)
        rows[43] = ("DIFFERENCE", *rows[43][1:])
        return rows

    monkeypatch.setattr(check.base, "_library_rows", inconsistent)
    with pytest.raises(ValueError, match="^Mantova private review failed$"):
        check.review(raw)
    assert capsys.readouterr() == ("", "")
