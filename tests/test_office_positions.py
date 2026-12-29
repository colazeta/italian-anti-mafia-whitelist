"""Private Office coordinates, checked entirely on synthetic documents and catalogue pins."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from white_list_archive.parsers import arezzo_openxml, campobasso_openxml
from white_list_archive.semantic import office_positions as office


def test_pinned_office_scope():
    sources = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    assert len(office.EDITIONS) == 10
    assert len({p.sha for p in office.EDITIONS.values()}) == 10
    assert sum(p.count for p in office.EDITIONS.values()) == 2029
    assert sum(office._SECTORS.get(k, p.count) for k, p in office.EDITIONS.items()) == 3770
    for cfg in sources:
        pin = office.EDITIONS.get(cfg["source_key"])
        if pin is None or pin.sha != cfg["sha256"]:
            continue
        assert pin == tuple(cfg[k] for k in ("authority_key", "register_key", "population_scope", "parser",
                                             "reference_date", "expected_source_rows", "sha256"))
        assert cfg.get("expected_sector_rows") == office._SECTORS.get(cfg["source_key"])
        for field in ("authority_key", "register_key", "population_scope", "reference_date", "parser",
                      "expected_source_rows", "sha256"):
            with pytest.raises(ValueError, match="Unreviewed"):
                office.evidence(None, {**cfg, field: "another"})


def observation(**changes):
    base = dict(name="TEST", registered_office="OFFICE", secondary_office="", identifier_field_raw="ID",
                observed_listing_date="2026-01-02", observed_expiry_date="2027-01-02", application_date="",
                outcome_raw="", requested_activities=["Sezione 1"], source_status="listed")
    return dict(base, **changes)


@pytest.mark.parametrize("repeated", [False, True])
def test_word_header_repetition_and_blanks(tmp_path, repeated):
    from docx import Document

    doc = Document()
    table = doc.add_table(rows=0, cols=6)
    for _ in range(2 if repeated else 1):
        header = table.add_row()
        header.cells[0].text = "Ragione sociale"
        header.cells[5].text = "Data di presentazione"
    table.add_row()
    for cell, text in zip(table.add_row().cells, ["TEST", "OFFICE", "", "ID", "ACT", "02/01/2026"]):
        cell.text = text
    path = tmp_path / "test.docx"
    doc.save(path)
    reader = campobasso_openxml if repeated else arezzo_openxml
    batch = SimpleNamespace(records=[observation(application_date="2026-01-02",
                                                 source_fields=dict(requested_activities_source="ACT"))])
    assert office._word_applicants(path, batch, reader, repeated) == [["t1:r4" if repeated else "t1:r3"]]
    batch.records[0]["application_date"] = ""
    with pytest.raises(ValueError):
        office._word_applicants(path, batch, reader, repeated)


def test_gorizia_table_and_member_counts():
    fields = dict(source_rows=[[1, 5], [2, 3]], sections=[1, 2])
    batch = SimpleNamespace(records=[dict(source_fields=fields)],
                            diagnostics=dict(section_rows={t: int(t <= 2) for t in range(1, 11)}))
    assert office._gorizia(batch) == [["t1:r5", "t2:r3"]]
    for bad in ([[1, 1], [2, 3]], [[1, 5]], [[True, 5], [2, 3]], [[1, 5], [1, 5], [2, 3]]):
        fields["source_rows"] = bad
        with pytest.raises(ValueError):
            office._gorizia(batch)


def test_arezzo_firenze_keep_invalid_dates_distinct(tmp_path):
    import openpyxl

    book = openpyxl.Workbook()
    for sheet, label in ((book.active, "Sezione I"), (book.create_sheet(), "Sezione II")):
        sheet["A4"] = label
        sheet["A5"] = "HEADER"
        for raw in ("bad-A", "bad-B"):
            sheet.append(["TEST", "OFFICE", "", "ID", raw, "02/01/2027", ""])
    path = tmp_path / "synthetic.xlsx"
    book.save(path)
    batch = SimpleNamespace(records=[observation(observed_listing_date="", source_fields=dict(
        sections=["Sezione I", "Sezione II"], listing_date_raw_variants=[raw])) for raw in ("bad-A", "bad-B")])
    with office.closing(openpyxl.load_workbook(path, data_only=True, read_only=True)) as book:
        anchors = list(office._arezzo_rows(book.worksheets))
    assert office._sector_positions(batch, anchors, False) == [["s1:r6", "s2:r6"], ["s1:r7", "s2:r7"]]
    with pytest.raises(ValueError):
        office._sector_positions(batch, anchors[::-1], False)


def test_campobasso_preserves_all_update_variants_and_ignores_only_province():
    header = ["Ragione sociale", "Codice fiscale", "Data di iscrizione", "Aggiornamento in corso"]
    cells = ["", "TEST", "OFFICE", "CB", "", "ID", "02/01/2026", "02/01/2027", "SI"]
    other = cells.copy()
    other[3], other[-1] = "==", "VARIANT"
    rows = [["SEZIONE I"], header, cells, ["SEZIONE II"], header, [], other]
    sheet = SimpleNamespace(iter_rows=lambda **_: iter(rows))
    anchors = list(office._campobasso_rows([sheet]))
    batch = SimpleNamespace(records=[observation(outcome_raw="SI | VARIANT", source_fields=dict(sections=["I", "II"]))])
    assert office._sector_positions(batch, anchors, True) == [["s1:r3", "s1:r7"]]
    other[2] = "OTHER"
    with pytest.raises(ValueError):
        office._sector_positions(batch, office._campobasso_rows([sheet]), True)


@pytest.mark.parametrize("role", ["listed", "applicant"])
def test_fermo_uses_physical_row_not_displayed_ordinal(role):
    row = dict(name="TEST", office="OFFICE", identifier_raw="ID", activities=["Sezione 1"], note="",
               source_row=117, source_ordinal=106)
    if role == "listed":
        row.update(listing_date="2026-01-02", expiry_date="2027-01-02")
    else:
        row.update(application_date="2026-01-02")
    reader = SimpleNamespace(_workbook_rows=lambda *_a, **_k: ([], None), _extract=lambda *_a, **_k: [row])
    batch = SimpleNamespace(records=[observation() if role == "listed" else observation(
        observed_listing_date="", observed_expiry_date="", application_date="2026-01-02")])
    assert office._fermo(None, batch, role, reader) == [["s1:r117"]]
    row["source_row"] = 9
    with pytest.raises(ValueError):
        office._fermo(None, batch, role, reader)


@pytest.mark.parametrize("role", ["listed", "applicant"])
def test_grosseto_checks_all_repetitions_and_role_specific_dates(role):
    row = dict(name="TEST", office="OFFICE", secondary="", identifier_raw="ID", row=44, section=1,
               listing_date="2026-01-02", expiry_date="2027-01-02", status="listed", note="",
               application_date="2026-02-02")
    rows = [row, dict(row, row=78, section=2, name="Test")]
    reader = SimpleNamespace(_workbook=lambda *_a, **_k: ([], None), _listed_sector_rows=lambda _: rows,
                             _applicant_sector_rows=lambda _: rows)
    batch = SimpleNamespace(records=[observation(application_date="2026-02-02",
                                                 requested_activities=["Sezione 1", "Sezione 2"])])
    assert office._grosseto(None, batch, role, reader) == [["s1:r44", "s1:r78"]]
    rows[1]["expiry_date" if role == "listed" else "application_date"] = ""
    with pytest.raises(ValueError):
        office._grosseto(None, batch, role, reader)


def test_real_arezzo_reader_replays_physical_rows(monkeypatch, tmp_path):
    import openpyxl

    cfg = next(c for c in json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
               if c["source_key"] == "arezzo-listed")
    book = openpyxl.Workbook()
    for sheet, label in ((book.active, "Sezione I"), (book.create_sheet(), "Sezione II")):
        sheet["A4"] = label
        sheet.append(["Denominazione", "Sede legale", "", "Codice fiscale", "Data iscrizione", "Data scadenza", ""])
        sheet.append([None] * 7)
        sheet.append(["TEST", "OFFICE", "", "ID", "bad", "02/01/2027", None])
    path = tmp_path / "synthetic.xlsx"
    book.save(path)
    monkeypatch.setitem(office.EDITIONS, "arezzo-listed", office.EDITIONS["arezzo-listed"]._replace(count=1))
    monkeypatch.setitem(office._SECTORS, "arezzo-listed", 2)
    batch, coordinates = office.evidence(path, dict(cfg, expected_source_rows=1))
    assert coordinates == [["s1:r7", "s2:r7"]]
    assert batch.records[0]["observed_listing_date"] == ""
    assert batch.records[0]["source_fields"]["listing_date_raw_variants"] == ["bad"]
    monkeypatch.setitem(office._SECTORS, "arezzo-listed", 3)
    with pytest.raises(ValueError, match="denominator"):
        office.evidence(path, dict(cfg, expected_source_rows=1))
