from io import BytesIO

from openpyxl import Workbook

from white_list_archive.acquisition.fermo_successor_profile import profile


def workbook(extra=None):
    wb = Workbook()
    ws = wb.active
    ws.title = "Foglio1"
    ws.cell(3, 1, "Elenco delle imprese richiedenti l'iscrizione nell'elenco dei fornitori")
    for n, label in enumerate(["n.", "ragione sociale", "sede legale", "c.f./p.i.",
                                "data presentazione", "settori di attivita'", "note"], 1):
        ws.cell(9, n, label)
    for n, value in enumerate([1, "SYNTHETIC PRIVATE", "Synthetic", "12345678901",
                                "01/10/2026", "Sez. I"], 1):
        ws.cell(10, n, value)
    ws.cell(11, 1, 2)
    if extra:
        ws.cell(12, 3, extra)
    stream = BytesIO()
    wb.save(stream)
    wb.close()
    return stream.getvalue()


def test_candidate_and_ordinal_only_slots_are_distinct():
    out = profile(workbook(), "applicant")
    assert out["title_header_match"] and out["extraction_reconciled"]
    assert out["physical"]["candidate"] == out["extracted"] == 1
    assert out["physical"]["ordinal_only"] == 1
    assert out["status_counts"] == {"pending": 1}
    assert out["unstructured_identifiers"] == out["malformed_primary_dates"] == 0
    assert not out["production_approved"]
    assert "SYNTHETIC PRIVATE" not in repr(out)


def test_unresolved_row_and_formula_fail_closed():
    out = profile(workbook("UNRESOLVED PRIVATE"), "applicant")
    assert out["physical"]["unresolved"] == 1 and not out["extraction_reconciled"]
    assert "UNRESOLVED PRIVATE" not in repr(out)
    out = profile(workbook("=1+1"), "applicant")
    assert out["formula_cells"] == 1 and not out["extraction_reconciled"]
