"""Fail-closed census of the pinned Reggio Emilia applicant PDF."""
import pytest

from white_list_archive.parsers import reggio_emilia_applicants as reader


def _header():
    return ["", "DENOMINAZIONE DITTA", "SEDE LEGALE", "PROV.",
            "SEDE SECONDARIA", "P.I./C.F.", "DATA DI PRESENTAZIONE DELL'ISTANZA", ""]


def _row(name="IMPRESA ESEMPIO SRL", identifier="00000000000", day="01/02/2026"):
    return ["1", name, "REGGIO EMILIA", "RE", "", identifier, day, ""]


def test_wrong_bytes_are_rejected_before_reading():
    with pytest.raises(ValueError, match="input mismatch"):
        reader.read_pdf(b"not the original")
    with pytest.raises(ValueError, match="input mismatch"):
        reader.verify_bytes(b"\x00" * reader.BYTE_SIZE)


def test_dates_are_conservative():
    assert reader._parse_date("07/06/2022") == "2022-06-07"
    assert reader._parse_date("7.6.2022") == "2022-06-07"
    assert reader._parse_date("31/02/2026") == ""
    assert reader._parse_date("2026-06-07") == ""
    assert reader._parse_date("") == ""


def test_census_refuses_title_page_and_header_drift():
    pages = [[_header(), _row()] for _ in range(reader.PAGES)]
    with pytest.raises(ValueError, match="title missing"):
        reader.census_tables(pages, title_ok=False)
    with pytest.raises(ValueError, match="page-count drift"):
        reader.census_tables(pages[:-1], title_ok=True)
    broken = [list(page) for page in pages]
    broken[0] = [_row()]
    with pytest.raises(ValueError, match="header drift"):
        reader.census_tables(broken, title_ok=True)


def test_expected_census_is_not_a_publication_approval():
    assert reader.EXPECTED["data_rows"] == 871
    assert reader.EXPECTED["parsed_date"] + reader.EXPECTED["blank_date"] + reader.EXPECTED["unparsed_date"] == 871
    assert reader.SHA256.startswith("e2779f58")
    assert reader.BYTE_SIZE == 1407182
