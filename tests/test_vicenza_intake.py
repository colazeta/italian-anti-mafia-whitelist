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


def test_synthetic_ninety_applications_without_tax_heading_reconcile_and_retain_single():
    # The role is fixed by the frozen original. Never reconstruct a tax code
    # or transfer dates/identity from another worksheet.
    book = Workbook()
    sheet = book.active
    sheet.append(["PRIVATE FOOTNOTE"])
    sheet.merge_cells("A1:F1")
    sheet.append(["N. d'ordine", "Denominazione", "Sede legale",
                  "Data presentazione domanda d'iscrizione alla white list"])
    for i in range(90):
        sheet.append([i + 1, "PRIVATE NAME", "PRIVATE SEAT", date(2026, 12, 1)])
    book.create_sheet()
    buffer = BytesIO()
    book.save(buffer)
    raw = _rewrite(buffer.getvalue(), lambda xml: xml.replace(b"A1:F92", b"A1:F1048576")
                   .replace(b"</sheetData>", b'<row r="1048576" ht="15"/></sheetData>'))
    report, private, identities, captions = intake._read(raw, "applicant")
    assert report["row_partition"] == {"unresolved_single": 1, "header": 1,
                                       "application_without_identifier_candidate": 90}
    assert report["applicant_review"]["no_identifier_column"] == 90
    assert report["applicant_review"]["dated_candidates"] == 90
    assert report["applicant_review"]["rows_with_address"] == 90
    assert report["applicant_review"]["unresolved_without_identifier"] == 0
    assert report["field_counts"]["missing_identifier"] == 90
    assert report["single_review"]["before_header"] == report["single_review"]["merged"] == 1
    assert report["header_review"]["identifier"] == 0
    assert report["header_review"]["application_date"] == 1
    assert report["unresolved_rows"] == 1 and len(private) == 92
    assert not identities and not captions and not report["caption_date_candidate"]
    assert "PRIVATE" not in json.dumps(report)


def test_separate_population_no_deduplication_or_cross_sheet_identity():
    header = ("Azienda", "Sede legale")
    row = ("PRIVATE NAME", "PRIVATE SEAT")
    rows = [header, row, row, ("Sezione I",), header, row, (17,)]
    result, private, _, _ = intake._census(rows, set(), "applicant")
    assert result["applicant_review"]["address_candidates"] == 3
    assert result["applicant_review"]["repeated_candidate_rows"] == 2
    assert result["header_review"]["exact_repeats"] == 1
    assert result["single_review"]["between_headers"] == 1
    assert result["single_review"]["section_hint"] == 1
    assert result["single_review"]["number_only"] == result["single_review"]["trailing"] == 1
    assert len(private) == 7
    listed = intake._census(rows, set(), "listed")[0]
    assert listed["row_partition"]["unresolved_multi"] == 3
    assert "applicant_review" not in listed


@pytest.mark.parametrize("heading, value, metric", [
    ("Codice fiscale", None, "empty_identifier_cell"),
    ("Codice fiscale", " ", "empty_identifier_cell"),
    ("Data istanza", "31/02/2026", "unresolved_without_identifier"),
    ("Data istanza", None, "unresolved_without_identifier"),
    ("Data", "01/12/2026", "rows_with_unbound_date"),
    ("Altro", "PRIVATE", "unknown_columns_with_values"),
    ("N.", "00000000001", "rows_with_identifier_shape"),
    ("Stato", "iscritta", "unsafe_rows"),
    ("Note", "=10+1", "unsafe_rows"),
    ("Note", "ABCDEF00A00B000C", "rows_with_identifier_shape"),
    (None, "PRIVATE", "unknown_columns_with_values"),
])
def test_no_identifier_path_stays_closed_on_uncertain_context(heading, value, metric):
    rows = [("Impresa", "Sede", heading), ("PRIVATE", "PRIVATE SEAT", value)]
    result, private, _, _ = intake._census(rows, set(), "applicant")
    assert result["applicant_review"][metric] == 1
    assert result["applicant_review"]["unresolved_without_identifier"] == 1
    assert private[-1].kind == "unresolved_multi"


def test_conflicting_headings_and_unsafe_rows_retain_their_occurrences():
    header = ("Impresa", "Sede")
    row = ("PRIVATE", "PRIVATE SEAT")
    report, private, _, _ = intake._census(
        [header, row, row, row], {2}, "applicant", merged={3}, unsafe={4})
    assert report["applicant_review"]["unsafe_rows"] == 3
    assert report["applicant_review"]["unresolved_without_identifier"] == 3
    assert all(r.kind == "unresolved_multi" for r in private[1:])
    report, private, _, _ = intake._census([header, row, ("Sede", "Impresa"), row], set(), "applicant")
    assert report["header_review"]["conflicting_repeats"] == 1
    assert report["applicant_review"]["address_candidates"] == 0
    assert report["row_partition"]["unresolved_multi"] == 2


def test_six_institutional_headings_without_an_identifier_column():
    # Bound by heading, not position. Standard labels recur in Prato and Biella.
    heading = ("Attività per cui è richiesta l’iscrizione", "Ragione sociale", "Esito",
               "Sede secondaria con rappresentanza stabile in Italia",
               "Sede legale", "Data di presentazione dell'istanza")
    row = ("I, II", "PRIVATE NAME", None, None, "PRIVATE ADDRESS", date(2026, 12, 1))
    title = ("Elenco delle imprese che hanno presentato domanda di iscrizione",)
    result, private, _, _ = intake._census([title, heading] + [row]*90, set(), "applicant")
    assert result["row_partition_reconciled"] and len(private) == 92
    assert result["header_review"]["unknown_columns"] == 0
    assert result["header_review"]["sector"] == result["vicenza_review"]["secondary_office_columns"] == 1
    assert result["applicant_review"]["no_identifier_column"] == 90
    assert result["applicant_review"]["dated_candidates"] == 90
    assert result["row_partition"] == {"caption_candidate": 1, "header": 1,
                                       "application_without_identifier_candidate": 90}
    assert result["caption_date_candidate"] is None
    assert not any("PRIVATE" in repr(report) for report in (result, private))


def test_secondary_office_does_not_replace_registered_address():
    heading = ("Ragione sociale", "Sede secondaria con rappresentanza in Italia")
    result, private, _, _ = intake._census([heading, ("PRIVATE", "PRIVATE SECONDARY")], set(), "applicant")
    assert result["header_review"]["unknown_columns"] == 0
    assert result["applicant_review"]["rows_with_address"] == 0
    assert private[-1].kind == "unresolved_multi"


def test_repeated_headers_and_record_dates_remain_separate_from_edition():
    header = ("Ragione sociale", "Sede legale", "Sede secondaria con rappresentanza stabile in Italia",
              "Codice fiscale/Partita IVA", "Data d’iscrizione", "Data scadenza iscrizione",
              "Aggiornamento in corso")
    rows = [header, ("PRIVATE", None, None, "00000000001", "10/12/2026", "01/12/2026", "PRIVATE"),
            header, ("PRIVATE", None, None, None, "31/11/2026", None, None)]
    result, _, _, _ = intake._census(rows, set(), "listed")
    assert result["header_review"]["unknown_columns"] == 0
    assert result["header_review"]["exact_repeats"] == 1
    assert result["header_review"]["status"] == 2
    for field in ("secondary_office_columns", "listing_date_columns", "expiry_date_columns",
                  "inverted_dates", "invalid_dates", "missing_dates"):
        assert result["vicenza_review"][field] == 1
    assert result["caption_date_candidate"] is None


def test_unclassified_headings_never_authorise_extraction_even_when_cells_look_plausible():
    from white_list_archive.acquisition.first_edition import _population
    header = ("Ragione sociale", "Sede legale", "Data istanza", "Attività PRIVATE", "Sede PRIVATE")
    rows = [header, ("PRIVATE", "PRIVATE", "01/12/2026", 1, None),
            ("PRIVATE", "PRIVATE", "01/12/2026", 2, None)]
    result, _, _, _ = intake._census(rows, set(), "applicant")
    assert result["applicant_review"]["unresolved_without_identifier"] == 2
    result["vicenza_review"]["private"] = "PRIVATE"
    public = _population(result)
    assert "PRIVATE" not in repr(public)
    for k in ("unbound_address_hint", "unbound_activity_hint", "unbound_sequence", "unbound_empty"):
        assert public["vicenza_review"][k] == 1


def test_caption_with_explicit_date_and_role_must_be_visible_and_consistent():
    title = ("Elenco delle imprese che hanno presentato domanda di iscrizione, edizione del 10 dicembre 2026",)
    result = intake._census([title], set(), "applicant")[0]
    assert result["caption_date_candidate"] == "2026-12-10"
    assert intake._census([title], {1}, "applicant")[0]["caption_date_candidate"] is None
    assert intake._census([title], set(), "listed")[0]["caption_date_candidate"] is None
    assert intake._census([title, ("aggiornamento: 11/12/2026",)], set(), "applicant")[0]["caption_date_candidate"] is None


def test_successor_pair_and_previous_pair_cannot_be_mixed(monkeypatch):
    previous = {"listed": b"old listed", "applicant": b"old applicant"}
    successor = {"listed": b"new listed", "applicant": b"new applicant"}
    _pin(monkeypatch, previous)
    monkeypatch.setattr(intake, "_SUCCESSOR_PINS", {k: (sha256(v).hexdigest(), len(v))
                                                  for k, v in successor.items()})
    monkeypatch.setattr(intake, "_read", lambda raw, role: (
        {"row_partition_reconciled": True, "caption_date_candidate": None}, [], [], []))
    for docs in (previous, successor):
        assert intake.inspect_pair(docs)["pair_reconciled"]
    assert intake.inspect_pair({"listed": previous["listed"], "applicant": successor["applicant"]})[
        "failure"] == "original_identity"


def test_new_pair_returns_only_counts_when_the_historical_layout_fails(monkeypatch):
    from white_list_archive.acquisition.first_edition import _population
    originals = {role: _make(role) for role in ("listed", "applicant")}
    monkeypatch.setattr(intake, "_DEC18", {k: (sha256(v).hexdigest(), len(v)) for k, v in originals.items()})
    def fail(*args):
        raise ValueError("PRIVATE")
    monkeypatch.setattr(intake, "_read", fail)
    result = intake.inspect_pair(originals)
    assert result["status"] == "partial" and not result["pair_reconciled"]
    item = _population(result["applicant"])
    assert item["unverified"] and item["geometry"]["greatest_payload_marker_row"] == 92
    assert item["geometry"]["explicit_tail_rows_format_only"] == 1
    assert "PRIVATE" not in repr(result)
    assert intake.inspect_pair({**originals, "applicant": b"unknown"})["failure"] == "original_identity"


def test_dec18_layout_needs_exact_pins_without_formatting_tail(monkeypatch):
    files = {}
    for role, (height, width, count) in intake._DEC18_LAYOUT.items():
        w = Workbook()
        for _ in range(count-1):
            w.create_sheet()
        w.active.cell(height, width).value = "PRIVATE_PAYLOAD"
        buf = BytesIO()
        w.save(buf)
        files[role] = buf.getvalue()
        with pytest.raises(ValueError):
            intake._physical(files[role], role)
    monkeypatch.setattr(intake, "_DEC18", {k: (sha256(v).hexdigest(), len(v)) for k, v in files.items()})
    result = intake.inspect_pair(files)
    assert result["pair_reconciled"] and not result["publication_approved"]
    assert result["applicant"]["greatest_payload_marker_row"] == 93
    assert result["listed"]["greatest_payload_marker_row"] == 1243
    assert "PRIVATE_PAYLOAD" not in repr(result)


def _dec28_book(role, *, beyond=False, hidden_tail=False, at_limit=False):
    book = Workbook()
    sheet = book.active
    height, width, sheets = intake._DEC28_LAYOUT[role]
    for _ in range(sheets - 1):
        book.create_sheet()
    sheet.append(["Denominazione", "Sede legale", "Data iscrizione" if role == "listed" else "Data istanza"])
    sheet.append(["PRIVATE_SYNTHETIC", "PRIVATE_ADDRESS", "01/12/2026"])
    sheet.cell(height + 1 if beyond else (height if at_limit else height - 2), width).value = "PRIVATE_RESIDUAL"
    out = BytesIO()
    book.save(out)
    raw = out.getvalue()
    if hidden_tail:
        raw = _rewrite(raw, lambda xml: xml.replace(b"</sheetData>", b'<row r="1048576" ht="15"/></sheetData>'))
    return raw


def _pin_dec28(monkeypatch, originals):
    monkeypatch.setattr(intake, "_DEC28", {role: (sha256(raw).hexdigest(), len(raw))
                                            for role, raw in originals.items()})


def test_dec28_measured_extent_is_bounded_and_not_a_release(monkeypatch):
    docs = {role: _dec28_book(role) for role in ("listed", "applicant")}
    _pin_dec28(monkeypatch, docs)
    result = intake.inspect_pair(docs)
    assert result["status"] == "diagnostic_only"
    for role in docs:
        assert result[role]["xml_reconciled"]
        assert result[role]["physical_rows"] == intake._DEC28_LAYOUT[role][0] - 2
        assert result[role]["explicit_tail_rows_format_only"] == 0
    assert not any(result[k] for k in ("privacy_approved", "publication_approved", "source_edition_approved",
                                       "logical_record_census_approved"))
    assert "PRIVATE" not in repr(result)
    assert intake.inspect_pair({**docs, "applicant": b"different-edition"})["failure"] == "original_identity"


@pytest.mark.parametrize("bad_kind", ["over_maximum", "terminal_row"])
def test_dec28_never_inherits_a_sparse_tail_or_widens_extent(monkeypatch, bad_kind):
    docs = {"listed": _dec28_book("listed"), "applicant": _dec28_book(
        "applicant", beyond=bad_kind == "over_maximum", hidden_tail=bad_kind == "terminal_row")}
    _pin_dec28(monkeypatch, docs)
    result = intake.inspect_pair(docs)
    assert result["status"] == "partial" and not result["pair_reconciled"]
    assert result["applicant"]["failure"] == "bounded_read_failed"
    assert result["applicant"]["geometry"]["greatest_encoded_row"] > intake._DEC28_LAYOUT["applicant"][0]
    assert "PRIVATE" not in repr(result)


def test_dec28_applicant_exact_geometry_has_no_effect_on_historical_limit(monkeypatch):
    docs = {"listed": _dec28_book("listed"), "applicant": _dec28_book("applicant", at_limit=True)}
    _pin_dec28(monkeypatch, docs)
    result = intake.inspect_pair(docs)
    assert result["applicant"]["xml_reconciled"] is True
    assert result["applicant"]["physical_rows"] == 97
    assert result["applicant"]["explicit_tail_rows_format_only"] == 0
    assert intake._DEC18_LAYOUT["applicant"] == (93, 6, 2)
    assert not result["publication_approved"] and not result["source_edition_approved"]


def test_historical_bounds_require_exact_day_role_and_bytes(monkeypatch):
    day = "2026-12-04"
    raw = _dec28_book("applicant", hidden_tail=True)
    identity = ("url", "id", sha256(raw).hexdigest(), len(raw))
    monkeypatch.setitem(intake.HISTORY, (day, "applicant"), identity)
    assert intake._physical(raw, "applicant", history=day)[2]["explicit_tail_rows_format_only"] == 1
    for other, role in (("2026-12-09", "applicant"), (day, "listed")):
        with pytest.raises(ValueError):
            intake._physical(raw, role, history=other)
    with pytest.raises(ValueError):
        intake._physical(raw+b"x", "applicant", history=day)
    with pytest.raises(ValueError):
        intake._physical(raw, "applicant")
