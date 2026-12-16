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


def test_dual_read_never_authenticates_formula_results():
    from zipfile import ZipFile
    from xml.etree import ElementTree as ET

    raw = workbook("=1+1")
    out = profile(raw, "applicant")
    cache = out["cached_readback"]
    assert cache["formula_counts"]["body_contract"] == 1
    assert cache["formula_counts"]["cached_missing"] == 1
    assert cache["literal_mismatches"] == 0
    assert not cache["formula_results_authenticated"]
    assert not out["extraction_reconciled"]

    # Insert a synthetic stored value without evaluating the formula.
    target = BytesIO()
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with ZipFile(BytesIO(raw)) as src, ZipFile(target, "w") as dst:
        for member in src.infolist():
            data = src.read(member)
            if member.filename == "xl/worksheets/sheet1.xml":
                root = ET.fromstring(data)
                cell = next(c for c in root.iter(ns+"c") if c.get("r") == "C12")
                cell.find(ns+"v").text = "2"
                data = ET.tostring(root, encoding="utf-8")
            dst.writestr(member.filename, data)
    out = profile(target.getvalue(), "applicant")
    cache = out["cached_readback"]
    assert cache["formula_counts"]["cached_present"] == 1
    assert cache["formula_counts"]["cached_missing"] == 0
    assert cache["physical"]["unresolved"] == 1
    assert not cache["cached_extraction_count_agrees"]
    assert not cache["formula_results_authenticated"] and not out["production_approved"]
    assert "SYNTHETIC PRIVATE" not in repr(out)


def test_outside_uncached_formula_literal_count_is_diagnostic_only():
    from openpyxl import load_workbook
    wb = load_workbook(BytesIO(workbook()))
    wb.active.cell(10, 8, "=1+1")
    stream = BytesIO()
    wb.save(stream)
    wb.close()
    out = profile(stream.getvalue(), "applicant")
    cache = out["cached_readback"]
    assert cache["formula_counts"]["body_outside_contract"] == 1
    assert cache["formula_counts"]["cached_missing"] == 1
    assert cache["conditional_literal_contract"]["records"] == 1
    assert cache["conditional_literal_contract"]["count_agrees"]
    assert not cache["conditional_literal_contract"]["production_approved"]
    assert not cache["cached_extraction_count_agrees"]
    assert not out["extraction_reconciled"] and not out["production_approved"]
    assert "conditional_literal_contract" not in profile(workbook("=1+1"), "applicant")["cached_readback"]
    assert "SYNTHETIC PRIVATE" not in repr(out)
