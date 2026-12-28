from pathlib import Path

import pytest


def test_reggio_keeps_separate_and_mixed_fields(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import reggio_emilia_fiscal as reggio
    header = ["Ditta", "Sede", "C.F.", "P. IVA", "Data iscrizione", "", "", "", ""]
    row = ["Esempio", "Comune", "RSSMRA85T10A562S", "01234\n567897", "", "", "", "", ""]
    result = reggio.fields(row, reggio.fiscal_columns(header))
    assert result["identifiers"] == ["RSSMRA85T10A562S", "01234567897"]
    assert result["fiscal_cells"] == row[2:4]
    header[2:4] = ["", "Codice fiscale / Partita IVA"]
    assert reggio.fiscal_columns(header) == [3]
    header[3] = "Unconfirmed"
    with pytest.raises(ValueError):
        reggio.fiscal_columns(header)


def test_second_reader_preserves_text_only_and_resets_at_sheet_boundary(tmp_path):
    import openpyxl
    from hashlib import sha256
    from white_list_archive.parsers import candidate_sheet_headers as sheets

    path = tmp_path / "source.xlsx"
    book = openpyxl.Workbook()
    tab = book.active
    tab.append(["Ditta", "Cod. fiscale o P.IVA", "Data iscrizione", "Scadenza"])
    values = ["Esempio", "01234567897", "01/12/2026", "01/12/2027"]
    tab.append(values)
    tab.append(["Esempio", 1234567897, *values[2:]])
    tab.append(["Esempio", "=1+1", *values[2:]])
    tab.append(values)
    book.create_sheet().append(values)
    book.save(path)
    cfg = dict(authority_key="brescia", register_key="brescia-ordinary",
               population_scope="listed", source_key="brescia-listed",
               authority_name="Brescia", register_name="White List",
               reference_date="", resource_url="https://example.test/a.xlsx",
               source_page_url="https://example.test/", sha256=sha256(path.read_bytes()).hexdigest())
    batch = sheets.parse(path, cfg)
    record, = batch.records
    assert record["identifier_field_raw"] == values[1]
    assert record["source_status"] == "other_or_unknown"
    assert len(batch.diagnostics["held_positions"]) == 4
    with pytest.raises(ValueError):
        sheets.parse(path, dict(cfg, sha256="0"*64))
