"""Synthetic private sheet recovery with no extrapolation of missing digits."""
from datetime import date
from hashlib import sha256

from openpyxl import Workbook

from white_list_archive.parsers import candidate_sheet_headers as sheet


def test_literal_cell_constraints():
    assert sheet._literal_token(12345678903) == "12345678903"
    for value in (1234567890, 12345678900, True, 12345678903.0, None):
        assert not sheet._literal_token(value)
    assert sheet._literal_token("P. IVA 12345678903") == "12345678903"
    assert not sheet._literal_token("CF 12345678900")
    assert sheet.stamp("2024-02-29", "test") == date(2024, 2, 29)
    assert sheet.stamp("2026-02-29", "test") is None


def test_private_sheet_keeps_raw_cell_and_rejects_truncated_number(tmp_path):
    book = Workbook()
    tab = book.active
    tab.append(["Ragione sociale", "Codice fiscale", "Data istanza"])
    for value in (12345678903, 1234567890, "Codice fiscale: 12345678903", "12345678903"):
        tab.append(["Example", value, "2026-01-03"])
    path = tmp_path / "input.xlsx"
    book.save(path)
    book.close()
    cfg = dict(authority_key="test", authority_name="Test", source_key="test-applicants",
               population_scope="applicant", register_key="test-ordinary", register_name="Test",
               reference_date="", resource_url="https://example.org/input.xlsx",
               source_page_url="https://example.org", sha256=sha256(path.read_bytes()).hexdigest())
    batch = sheet.parse(path, cfg)
    assert len(batch.records) == 3
    assert batch.records[1]["identifier_field_raw"] == "Codice fiscale: 12345678903"
    assert batch.diagnostics["held_positions"] == [([1, 3], "fields")]
    assert not batch.diagnostics["publication_approved"]


def test_single_application_grid_requires_one_complete_header():
    book = Workbook()
    tab = book.active
    header = ["Ragione sociale", "Sede legale", "Codice fiscale", "Settore", "Data istanza"]
    tab.append(header)
    tab.append(["Example", "Office", "12345678903", "III", "01/01/2026"])
    tab.append([])
    tab.append(["Another", "Office", "12345678903", "IV", "02/01/2026"])
    assert sheet._single_application_table(tab) == (1, 3, 1)
    tab.append(header)
    assert sheet._single_application_table(tab) is None
    tab.delete_rows(5)
    tab["D1"] = "Unclear"
    assert sheet._single_application_table(tab) is None
    book.close()


def test_missing_application_date_stays_unknown(tmp_path):
    book = Workbook()
    tab = book.active
    tab.append(["Ragione sociale", "Sede legale", "Codice fiscale", "Settore", "Data istanza"])
    for stamp in (None, "31/02/2026"):
        tab.append(["Example", "Office", "12345678903", "III", stamp])
    path = tmp_path / "input.xlsx"
    book.save(path)
    book.close()
    cfg = dict(authority_key="test", authority_name="Test", source_key="test-applicants",
               population_scope="applicant", register_key="test-ordinary", register_name="Test",
               reference_date="", resource_url="https://example.org/input.xlsx",
               source_page_url="https://example.org", sha256=sha256(path.read_bytes()).hexdigest())
    batch = sheet.parse(path, cfg)
    row, = batch.records
    assert row["source_fields"]["missing_application_date"] and not row["application_date"]
    assert batch.diagnostics["held_positions"] == [([1, 3], "date")]
