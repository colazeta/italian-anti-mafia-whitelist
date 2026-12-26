"""Synthetic documents only. No worksheet identifiers or names may escape replay."""
from datetime import datetime
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from openpyxl import Workbook
import pytest


@pytest.fixture
def check():
    path = Path(__file__).parents[1] / "scripts/check_mantova_observation.py"
    spec = spec_from_file_location("check_mantova_observation", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _workbook(tmp_path, check, monkeypatch, extra=None):
    book = Workbook()
    sheet = book.active
    for col, value in zip("BMNOPQR", ("Ragione Sociale", "Sede legale", "N O T E ",
                                     "CODICE FISCALE - PARTITA IVA", "Data di iscrizione",
                                     "Data di scadenza", "Istruttoria in corso"), strict=True):
        sheet[col + "16"] = value
    for i in range(17, 28):
        sheet[f"B{i}"] = f"SYNTHETIC PRIVATE {i}"
        sheet[f"M{i}"] = "SEAT"
        sheet[f"N{i}"] = "Nuova iscrizione"
        sheet[f"O{i}"] = f"01{i:09d}"
        sheet[f"R{i}"] = datetime(2012, 1, 1) if i == 17 else datetime(2026, 12, 26)
        sheet[f"R{i}"].number_format = "[$-410]dd/mm/yyyy"
    if extra:
        extra(sheet)
    path = tmp_path / "private-workbook.xlsx"
    book.save(path)
    monkeypatch.setattr(check, "_LAST", sheet.max_row)
    monkeypatch.setattr(check, "DIGEST", sha256(path.read_bytes()).hexdigest())
    monkeypatch.setattr(check, "SIZE", path.stat().st_size)
    return path


def test_replay_checks_every_column_and_both_inclusive_endpoints(tmp_path, check, monkeypatch, capsys):
    path = _workbook(tmp_path, check, monkeypatch)
    assert check.verify(path, 11) == 11
    for expected in [10, 12, True, 11.0, None]:
        with pytest.raises(ValueError):
            check.verify(path, expected)
    original = path.read_bytes()
    for payload in [original[:-1], original + b"x", b"x" + original[1:]]:
        path.write_bytes(payload)
        with pytest.raises(ValueError, match="^Mantova aggregate verification failed$"):
            check.verify(path, 11)
    path.unlink()
    with pytest.raises(ValueError, match="^Mantova aggregate verification failed$"):
        check.verify(path, 11)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("column,value", [
    ("B", None), ("M", "   "), ("N", "Rinnovo"), ("N", "Nuova iscrizione prevista"),
    ("O", "01000000017\u00a0"), ("O", 12345678901), ("O", "SYNTHETIC"),
    ("P", "date"), ("Q", '=""'), ("Q", " "), ("R", "26/12/2026"),
    ("R", datetime(2011, 12, 31)), ("R", datetime(2026, 12, 27)),
])
def test_one_incomplete_or_ambiguous_row_is_held(tmp_path, check, monkeypatch, column, value):
    def edit(sheet):
        sheet[column + "17"] = value

    path = _workbook(tmp_path, check, monkeypatch, edit)
    assert check.verify(path, 10) == 10


@pytest.mark.parametrize("column,value", [
    ("O", '="01000000017"'), ("P", 1), ("R", "=TODAY()"), ("R", datetime(2020, 1, 1, 2)),
])
def test_unreviewed_formulas_or_numeric_types_fail_closed(tmp_path, check, monkeypatch, column, value):
    def edit(sheet):
        sheet[column + "17"] = value

    path = _workbook(tmp_path, check, monkeypatch, edit)
    with pytest.raises(ValueError):
        check.verify(path, 10)


@pytest.mark.parametrize("case", ["same", "space", "numeric", "name"])
def test_collisions_in_non_applicant_rows_also_block(tmp_path, check, monkeypatch, case):
    def edit(sheet):
        key = sheet["O17"].value
        sheet["N28"] = "Rinnovo"
        if case == "name":
            sheet["B28"] = "Synthetic-Private 17"
        else:
            sheet["O28"] = {"same": key, "space": key + "\u00a0", "numeric": int(key)}[case]

    path = _workbook(tmp_path, check, monkeypatch, edit)
    assert check.verify(path, 10) == 10


@pytest.mark.parametrize("case", ["header", "cell", "row", "unselected", "exception"])
def test_layout_or_reader_disagreement_fails_without_exposing_values(tmp_path, check, monkeypatch, case, capsys):
    def edit(sheet):
        sheet["N28"] = "Rinnovo"
        if case == "header":
            sheet["R16"] = "Data di rinnovo"

    path = _workbook(tmp_path, check, monkeypatch, edit)
    reader = check._library_rows

    def changed(raw):
        rows = reader(raw)
        if case == "cell":
            rows[17] = ("DIVERGENT", *rows[17][1:])
        if case == "row":
            rows[17], rows[18] = rows[18], rows[17]
        if case == "unselected":
            rows[28] = ("DIVERGENT", *rows[28][1:])
        if case == "exception":
            raise RuntimeError("PRIVATE")
        return rows

    monkeypatch.setattr(check, "_library_rows", changed)
    with pytest.raises(ValueError, match="^Mantova aggregate verification failed$"):
        check.verify(path, 11)
    assert capsys.readouterr() == ("", "")
