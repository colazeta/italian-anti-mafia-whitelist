"""Synthetic workbooks only; no authority originals or personal records."""
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
import re
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
import pytest

from white_list_archive.acquisition import vicenza_intake as intake


def _rewrite(raw, change):
    target = BytesIO()
    with ZipFile(BytesIO(raw)) as src, ZipFile(target, "w", ZIP_DEFLATED) as dst:
        for path in src.namelist():
            content = src.read(path)
            if path == "xl/worksheets/sheet1.xml":
                content = change(content)
            dst.writestr(path, content)
    return target.getvalue()


def _make(role):
    book = Workbook()
    sheet = book.active
    sheet.title = "PRIVATE_TAB"
    height, width, n = intake._LAYOUT[role]
    for _ in range(n-1):
        book.create_sheet()
    sheet.append(["Elenco imprese " + ("iscritte" if role == "listed" else "richiedenti")
                  + " aggiornato al 10/12/2026"])
    sheet.merge_cells("A1:D1")
    if role == "listed":
        sheet.append(["Denominazione", "Codice fiscale", "Data iscrizione",
                      "Data scadenza", "Note"])
        sheet.append(["PRIVATE_NAME", "00000000001", date(2026, 12, 1),
                      "10/12/2026", "Aggiornamento in corso"])
        sheet.append(["PRIVATE_SECOND", "00000000001", date(2026, 12, 1),
                      "10/12/2025", "PRIVATE_NOTE"])
        sheet.append(["PRIVATE_THIRD", "ABCDEF00A00B000C", "31/02/2026", None, "iscritta"])
        sheet.append(["PRIVATE_FOURTH", 17, "=10+1", "#DIV/0!"])
        sheet.row_dimensions[5].hidden = True
    else:
        sheet.append(["Ragione sociale", "P. IVA", "Data di presentazione dell'istanza"])
        sheet.append(["PRIVATE_NAME", "00000000001", "01/12/2026"])
    sheet.cell(height, width).value = "PRIVATE_UNRESOLVED"
    buf = BytesIO()
    book.save(buf)
    if role == "applicant":
        return _rewrite(buf.getvalue(), lambda xml: xml.replace(b"A1:F92", b"A1:F1048576")
                        .replace(b"</sheetData>", b'<row r="1048576" ht="15"/></sheetData>'))
    return buf.getvalue()


def _pin(monkeypatch, originals):
    monkeypatch.setattr(intake, "_PINS", {role: (sha256(raw).hexdigest(), len(raw))
                                         for role, raw in originals.items()})


def test_closed_pair_and_private_partition(monkeypatch):
    originals = {role: _make(role) for role in ("listed", "applicant")}
    _pin(monkeypatch, originals)
    result = intake.inspect_pair(originals)
    assert result["pair_reconciled"] and result["one_common_caption_date"]
    assert result["cross_role_identifier_overlap"] == 1
    assert not any(result[k] for k in ("privacy_approved", "publication_approved", "source_edition_approved"))
    for sensitive in ("PRIVATE", "00000000001", "ABCDEF00A00B000C", "10/12/2026", "=10+1", "#DIV/0!"):
        assert sensitive not in json.dumps(result)
    listed, applicant = result["listed"], result["applicant"]
    assert listed["row_partition"] == {"caption_candidate": 1, "header": 1,
                                       "record_candidate": 4, "unresolved_single": 1, "blank": 1235}
    assert listed["dates"]["out_of_order"] == 1
    assert listed["dates"]["listing_date_unparsed"] == 2
    assert listed["field_counts"]["identifier_sixteen_character_shape_privacy_review"] == 1
    assert listed["field_counts"]["identifier_numeric"] == 1
    assert listed["duplicate_identifier_occurrences"] == 1
    assert listed["hidden_rows"] == listed["formula_cells"] == listed["error_cells"] == 1
    assert listed["statuses"]["renewal_or_update"] == 1
    assert applicant["dates"]["application_date_valid"] == 1
    assert applicant["declared_rows"] == 1048576
    assert applicant["physical_rows"] == 92
    assert applicant["explicit_tail_rows_format_only"] == 1
    assert applicant["row_partition"]["record_candidate"] == 1
    assert applicant["effective_cells"] == 8
    for role, raw in originals.items():
        summary, private, _, _ = intake._read(raw, role)
        assert len(private) == sum(summary["row_partition"].values())
        assert private[-1].kind == "unresolved_single"
        assert private[-1].values[-1] == "PRIVATE_UNRESOLVED"
        assert "PRIVATE" not in repr(private)


@pytest.mark.parametrize("change", [
    lambda xml: xml.replace(b'ht="15"/>', b'ht="15"><c r="A1048576"><v>5</v></c></row>'),
    lambda xml: xml.replace(b'ht="15"/>', b'ht="15" fake="true"/>'),
    lambda xml: xml.replace(b'r="F92"', b'r="F93"'),
    lambda xml: xml.replace(b'r="B3"', b'r="A3"'),
    lambda xml: xml.replace(b'r="1048576"', b'r="1048575"'),
    lambda xml: b"<!DOCTYPE worksheet>" + xml,
])
def test_bad_physical_geometry_never_becomes_a_census(monkeypatch, change):
    originals = {"listed": _make("listed"), "applicant": _rewrite(_make("applicant"), change)}
    _pin(monkeypatch, originals)
    result = intake.inspect_pair(originals)
    assert not result["pair_reconciled"]
    assert result["listed"]["xml_reconciled"]
    assert result["applicant"] == {"failure": "bounded_read_failed"}


def test_wrong_or_incomplete_pair_has_no_partial_intake(monkeypatch):
    listed = _make("listed")
    assert intake.inspect_pair({"listed": listed})["failure"] == "pair_shape"
    applicant = _make("applicant")
    _pin(monkeypatch, {"listed": listed, "applicant": applicant})
    for other in (applicant[:-1], applicant[::-1], listed, None):
        result = intake.inspect_pair({"listed": listed, "applicant": other})
        assert result["failure"] == "original_identity"
        assert "listed" not in result and "applicant" not in result


def test_understated_dimensions_do_not_drop_a_single_cell():
    raw = _rewrite(_make("listed"), lambda xml: re.sub(br'<dimension ref="[^"]+"', b'<dimension ref="A1"', xml))
    summary, private, _, _ = intake._read(raw, "listed")
    assert summary["declared_rows"] == 1
    assert len(private) == 1242 and private[-1].values[-1] == "PRIVATE_UNRESOLVED"


def test_repeated_conflicting_headers_cannot_carry_fields_forward():
    rows = [("Denominazione", "Codice fiscale"), ("Codice fiscale", "Denominazione"),
            ("PRIVATE", "00000000001")]
    result, private, _, _ = intake._census(rows, set(), "applicant")
    assert result["field_counts"]["conflicting_headers"] == 1
    assert private[-1].kind == "unresolved_multi"
    assert not result["row_partition_reconciled"]


def test_unbound_dates_and_single_rows_not_interpreted_as_editions():
    rows = [("Imprese iscritte",), ("aggiornamento al 11 dicembre 2026",),
            ("Società", "00000000001", "01/12/2026"), ("PRIVATE",)]
    summary, private, _, dates = intake._census(rows, set(), "listed")
    assert dates == {date(2026, 12, 11)} and not summary["caption_date_candidate"]
    assert summary["identifier_shape_rows_without_candidate"] == 1
    assert summary["multicell_signals"]["with_date_shape"] == 1
    assert summary["unresolved_rows"] == 2 and len(private) == 4


def test_caption_date_needs_same_role_and_consistent_evidence():
    title = ("Imprese iscritte aggiornato al 11 dicembre 2026",)
    assert intake._census([title], set(), "listed")[0]["caption_date_candidate"] == "2026-12-11"
    assert not intake._census([title], set(), "applicant")[0]["caption_date_candidate"]
    for duplicate in ("aggiornato al 12/12/2026", "aggiornato al 31/02/2026", "imprese richiedenti"):
        summary, _, _, _ = intake._census([title, (duplicate,)], set(), "listed")
        assert summary["caption_date_candidate"] is None


def test_formula_cache_and_bad_dates_cannot_be_repaired_by_inference():
    rows = [("Impresa", "Codice fiscale", "Data iscrizione", "Scadenza iscrizione"),
            ("PRIVATE", 10000000000, "=1+2", "in aggiornamento")]
    summary, private, identities, _ = intake._census(rows, set(), "listed")
    assert not identities and private[-1].values[1] == 10000000000
    assert summary["field_counts"]["identifier_eleven_digit_numeric_shape"] == 1
    assert summary["dates"]["listing_date_unparsed"] == 1
    assert summary["statuses"]["renewal_or_update_in_date_field"] == 1


def test_auxiliary_payload_is_not_permitted():
    raw = _make("listed")
    target = BytesIO()
    with ZipFile(BytesIO(raw)) as src, ZipFile(target, "w", ZIP_DEFLATED) as dst:
        for path in src.namelist():
            dst.writestr(path, src.read("xl/worksheets/sheet1.xml" if path.endswith("sheet2.xml") else path))
    with pytest.raises(ValueError):
        intake._read(target.getvalue(), "listed")
