"""Synthetic QA of the read-only Novara/Rieti/Vicenza candidate workbook probe."""
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from openpyxl import Workbook

from white_list_archive.acquisition.new_authority_archive_probe import (
    PINS, audit, cell_shape, workbook_structure,
)


def sample_workbook():
    book = Workbook()
    ws = book.active
    ws.title = "PERSONAL NAME NEVER LOGGED"
    ws.append(["azienda", "codice", "data"])
    ws.append(["PRIVATE NAME", "RSSMRA85M01H501Z", date(2026, 11, 16)])
    ws.append(["PRIVATE NAME 2", "12345678901", "=A2"])
    out = BytesIO()
    book.save(out)
    book.close()
    return out.getvalue()


def test_exact_workbook_structure_is_redacted_and_not_edition_approval():
    original = sample_workbook()
    result = workbook_structure(original)
    assert result["sheet_count"] == 1
    assert result["worksheets"][0]["physical_rows"] == 3
    assert result["worksheets"][0]["row_shapes"]["multi_cell"] == 3
    shapes = result["worksheets"][0]["cell_shapes"]
    assert shapes["sixteen_character_shape_privacy_review"] == 1
    assert shapes["eleven_digit_shape"] == 1
    assert shapes["date_typed_cell"] == 1
    assert shapes["formula"] == 1
    encoded = json.dumps(result)
    for secret in ("PRIVATE NAME", "RSSMRA85M01H501Z", "12345678901",
                   "PERSONAL NAME NEVER LOGGED"):
        assert secret not in encoded


def test_bounded_non_xlsx_and_incomplete_sheets_fail_closed():
    for raw in (b"not-xlsx", b"", b"PK" + b"x" * 2500001):
        try:
            workbook_structure(raw)
        except (ValueError, Exception):
            pass
        else:
            raise AssertionError("Unreviewed input accepted")


def test_all_six_fixed_original_pins_are_distinct_and_complete():
    assert set(PINS) == {"novara", "rieti", "vicenza"}
    assert all({x[0] for x in pair} == {"listed", "applicant"} for pair in PINS.values())
    digests = [x[1] for pair in PINS.values() for x in pair]
    assert len(digests) == len(set(digests)) == 6
    assert all(len(x) == 64 for x in digests)
    assert all(n > 0 for pair in PINS.values() for _, _, n in pair)


def test_structural_probe_fails_closed_on_missing_or_wrong_remote_bytes():
    raw = sample_workbook()
    digest = sha256(raw).hexdigest()

    class Store:
        def read_digest_verified(self, value):
            if value == digest:
                return raw
            raise ValueError("Missing exact R2 object")

    outcome = audit(Store(), {"novara": (
        ("listed", digest, len(raw)),
        ("applicant", "0" * 64, 123),
    )})
    assert outcome["originals_verified"] == 1
    assert outcome["originals_expected"] == 2
    assert outcome["results"][1]["error_type"] == "ValueError"
    assert not outcome["source_edition_approved"]
    assert not outcome["privacy_approved"]
    assert not outcome["public_release_eligible"]
    assert "PRIVATE NAME" not in json.dumps(outcome)


def test_shape_classification_never_returns_raw_cells():
    for value in ("RSSMRA85M01H501Z", "12345678901", "PRIVATE COMPANY"):
        result = cell_shape(value)
        assert value not in result
        assert set(result) <= set("abcdefghijklmnopqrstuvwxyz_")
    assert cell_shape("") == "blank"


def test_probe_is_existing_protected_worker_not_an_external_writer():
    workflow = (Path(__file__).resolve().parents[1]
                / ".github/workflows/transform-reviewed-captures.yml").read_text()
    fragment = workflow.split(
        "- name: Read back three unpublished authority XLSX pairs (source-only)", 1)[1]
    fragment = fragment.split("- name:", 1)[0]
    assert "matrix.shard == 0 && !cancelled()" in fragment
    assert "continue-on-error: true" in fragment
    assert "white_list_archive.acquisition.new_authority_archive_probe" in fragment


def test_undimensioned_sheet_is_physically_scanned_not_silently_trusted():
    """Real XLSX producers may omit the dimension hint; enforce actual caps."""
    import re
    from zipfile import ZipFile
    original = sample_workbook()
    out = BytesIO()
    with ZipFile(BytesIO(original)) as source, ZipFile(out, "w") as target:
        for item in source.infolist():
            payload = source.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                payload, count = re.subn(rb'<dimension\s+ref="[^"]+"\s*/>', b'', payload)
                assert count == 1
            target.writestr(item, payload)
    shape = workbook_structure(out.getvalue())
    assert shape["worksheets"][0]["physical_rows"] == 3
    assert shape["worksheets"][0]["physical_columns"] == 3
    assert shape["worksheets"][0]["declared_dimensions_present"] is False


def test_excessive_dimensions_and_sensitive_library_errors_fail_closed(monkeypatch):
    from white_list_archive.acquisition import new_authority_archive_probe as mod
    book = Workbook()
    ws = book.active
    ws.cell(1, 121).value = "too wide"
    out = BytesIO()
    book.save(out)
    book.close()
    try:
        workbook_structure(out.getvalue())
    except ValueError as exc:
        assert str(exc) == "Declared worksheet dimensions exceed safe limits"
    else:
        raise AssertionError("Overwide worksheet accepted")

    raw = sample_workbook()
    digest = sha256(raw).hexdigest()

    class Store:
        def read_digest_verified(self, _):
            return raw

    def sensitive_failure(_):
        raise ValueError("SECRET COMPANY AND PRIVATE IDENTIFIER")
    monkeypatch.setattr(mod, "workbook_structure", sensitive_failure)
    data = mod.audit(Store(), {"rieti": (
        ("listed", digest, len(raw)), ("applicant", digest, len(raw)),
    )})
    assert data["originals_verified"] == 0
    assert all(x["review_code"] == "unclassified_library_or_archive_failure"
               for x in data["results"])
    assert "SECRET COMPANY" not in json.dumps(data)



def test_oversized_declared_dimension_gets_metadata_only_coordinate_evidence():
    """A format-only far cell is diagnosed without approving its semantics."""
    from white_list_archive.acquisition.new_authority_archive_probe import (
        workbook_coordinate_diagnostic,
    )
    book = Workbook()
    ws = book.active
    ws.title = "PRIVATE PERSON DO NOT OUTPUT"
    ws.cell(1, 1).value = "PRIVATE BUSINESS NAME"
    ws.cell(1, 121).value = "RSSMRA85M01H501Z"
    raw_io = BytesIO()
    book.save(raw_io)
    book.close()
    raw = raw_io.getvalue()
    result = workbook_coordinate_diagnostic(raw)
    assert result["diagnostic_only"] is True
    assert result["record_census"] is False
    assert result["source_edition_approved"] is False
    assert result["privacy_approved"] is False
    part = result["xml_parts"][0]
    assert part["declared_columns"] == 121
    assert part["greatest_encoded_column"] == 121
    assert part["encoded_cell_elements"] == 2
    assert part["greatest_encoded_row"] == 1
    for private in ("PRIVATE PERSON", "PRIVATE BUSINESS NAME", "RSSMRA85M01H501Z"):
        assert private not in json.dumps(result)

    digest = sha256(raw).hexdigest()

    class Store:
        def read_digest_verified(self, _digest):
            assert _digest == digest
            return raw

    response = audit(Store(), {"novara": (
        ("listed", digest, len(raw)), ("applicant", digest, len(raw)),
    )})
    assert response["source_bytes_verified"] == 2
    assert response["originals_verified"] == 0
    for item in response["results"]:
        assert item["review_code"] == "declared_dimensions_out_of_bounds"
        assert item["redacted_coordinate_diagnostic"]["diagnostic_only"]
    assert not response["public_release_eligible"]
    assert "PRIVATE BUSINESS NAME" not in json.dumps(response)


def test_coordinate_diagnostic_rejects_malicious_xml_and_zip_expansion():
    from white_list_archive.acquisition.new_authority_archive_probe import (
        workbook_coordinate_diagnostic,
    )
    from zipfile import ZipFile
    original = sample_workbook()

    def replace_sheet(new_xml):
        dst = BytesIO()
        with ZipFile(BytesIO(original)) as source, ZipFile(dst, "w") as output:
            for info in source.infolist():
                payload = new_xml if info.filename == "xl/worksheets/sheet1.xml" \
                    else source.read(info.filename)
                output.writestr(info, payload)
        return dst.getvalue()

    for xml in (
        b'<!DOCTYPE worksheet [<!ENTITY secret SYSTEM "file:///etc/passwd">]>'
        b'<worksheet><row><c r="A1"/></row></worksheet>',
        b'<worksheet><row><c r="ZZZZ99999999"/></row></worksheet>',
    ):
        try:
            workbook_coordinate_diagnostic(replace_sheet(xml))
        except ValueError:
            pass
        else:
            raise AssertionError("Unreviewed XML accepted")

    # Before parsing, reject an inflated worksheet whose declared size
    # exceeds the finite read-only diagnostic maximum.
    huge_xml = b'<worksheet>' + b' ' * 24000001 + b'</worksheet>'
    try:
        workbook_coordinate_diagnostic(replace_sheet(huge_xml))
    except ValueError as exc:
        assert str(exc) == "Worksheet XML exceeds diagnostic limits"
    else:
        raise AssertionError("Oversized worksheet XML accepted")



def test_coordinate_diagnostic_includes_explicit_rows_without_cell_refs():
    """Redacted extent must not silently omit row-only coordinates."""
    from zipfile import ZipFile
    from white_list_archive.acquisition.new_authority_archive_probe import (
        workbook_coordinate_diagnostic,
    )
    original = sample_workbook()

    def with_sheet(xml):
        out = BytesIO()
        with ZipFile(BytesIO(original)) as src, ZipFile(out, "w") as dst:
            for info in src.infolist():
                dst.writestr(info, xml if info.filename ==
                             "xl/worksheets/sheet1.xml" else src.read(info.filename))
        return out.getvalue()

    template = (b'<worksheet xmlns="http://schemas.openxmlformats.org/'
                b'spreadsheetml/2006/main"><sheetData><row r="%s">'
                b'<c t="inlineStr"><is><t>PRIVATE VALUE</t></is></c>'
                b'</row></sheetData></worksheet>')
    parsed = workbook_coordinate_diagnostic(with_sheet(template % b"70000"))
    assert parsed["xml_parts"][0]["greatest_encoded_row"] == 70000
    assert parsed["xml_parts"][0]["cells_without_coordinates"] == 1
    assert "PRIVATE VALUE" not in json.dumps(parsed)
    try:
        workbook_coordinate_diagnostic(with_sheet(template % b"INVALID"))
    except ValueError as exc:
        assert str(exc) == "Invalid worksheet coordinate metadata"
    else:
        raise AssertionError("Malformed row coordinate was accepted")


def test_out_of_policy_payload_markers_distinguish_metadata_from_possible_values():
    """Far XLSX cells are NOT automatically harmless formatting."""
    from zipfile import ZipFile
    from white_list_archive.acquisition.new_authority_archive_probe import (
        workbook_coordinate_diagnostic,
    )

    source = sample_workbook()
    out = BytesIO()
    xml = (
        b'<worksheet xmlns="http://schemas.openxmlformats.org/'
        b'spreadsheetml/2006/main"><dimension ref="A1:J1048576"/>'
        b'<sheetData><row r="1"><c r="A1"><v>PRIVATE DATA</v></c></row>'
        b'<row r="1048576"><c r="A1048576" s="1"/>'
        b'<c r="B1048576"><v>0</v></c>'
        b'<c r="C1048576"><f>PRIVATE FORMULA</f></c>'
        b'<c r="D1048576" t="inlineStr"><is><t>PRIVATE PERSON</t></is></c>'
        b'</row></sheetData></worksheet>'
    )
    with ZipFile(BytesIO(source)) as archive, ZipFile(out, "w") as target:
        for info in archive.infolist():
            target.writestr(info, xml if info.filename ==
                            "xl/worksheets/sheet1.xml" else archive.read(info.filename))
    report = workbook_coordinate_diagnostic(out.getvalue())
    part = report["xml_parts"][0]
    assert part["out_of_policy_explicit_row_elements"] == 1
    assert part["out_of_policy_cell_elements"] == 4
    assert part["out_of_policy_cell_with_payload_marker"] == 3
    assert part["out_of_policy_cell_without_payload_marker"] == 1
    assert part["out_of_policy_formula_cell_elements"] == 1
    assert part["greatest_payload_marker_row"] == 1048576
    assert part["greatest_payload_marker_column"] == 4
    assert not report["source_edition_approved"]
    assert not report["privacy_approved"]
    assert not report["record_census"]
    for secret in ("PRIVATE DATA", "PRIVATE FORMULA", "PRIVATE PERSON"):
        assert secret not in json.dumps(report)


def test_declared_1024_columns_not_confused_with_physical_encoded_cells():
    """Pure dimensions remain an unapproved clue, not a changed row contract."""
    from zipfile import ZipFile
    from openpyxl.utils.cell import get_column_letter
    from white_list_archive.acquisition.new_authority_archive_probe import (
        workbook_coordinate_diagnostic,
    )
    width = get_column_letter(1024).encode("ascii")
    xml = (b'<worksheet><dimension ref="A1:' + width + b'385"/>'
           b'<sheetData><row r="385"><c r="G385"><v>PRIVATE</v></c>'
           b'</row></sheetData></worksheet>')
    original = sample_workbook()
    out = BytesIO()
    with ZipFile(BytesIO(original)) as archive, ZipFile(out, "w") as target:
        for info in archive.infolist():
            target.writestr(info, xml if info.filename ==
                            "xl/worksheets/sheet1.xml" else archive.read(info.filename))
    report = workbook_coordinate_diagnostic(out.getvalue())
    part = report["xml_parts"][0]
    assert part["declared_columns"] == 1024
    assert part["greatest_encoded_column"] == 7
    assert part["out_of_policy_cell_elements"] == 0
    assert part["greatest_payload_marker_row"] == 385
    assert part["greatest_payload_marker_column"] == 7
    assert "PRIVATE" not in json.dumps(report)
    assert report["diagnostic_only"] and not report["source_edition_approved"]


def test_unlocated_possible_payload_never_silently_classified_in_range():
    from zipfile import ZipFile
    from white_list_archive.acquisition.new_authority_archive_probe import (
        workbook_coordinate_diagnostic,
    )
    xml = b'<worksheet><sheetData><row r="1"><c><v>SECRET</v></c></row></sheetData></worksheet>'
    original = sample_workbook()
    out = BytesIO()
    with ZipFile(BytesIO(original)) as archive, ZipFile(out, "w") as target:
        for info in archive.infolist():
            target.writestr(info, xml if info.filename ==
                            "xl/worksheets/sheet1.xml" else archive.read(info.filename))
    part = workbook_coordinate_diagnostic(out.getvalue())["xml_parts"][0]
    assert part["cells_without_coordinates"] == 1
    assert part["unlocated_cell_with_payload_marker"] == 1
    assert part["out_of_policy_cell_elements"] == 0
    assert "SECRET" not in json.dumps(part)


def test_source_only_row_signals_do_not_infer_firms_or_disclose_values():
    """Rieti-type workbook signal counts are aggregate only, never approval."""
    from white_list_archive.acquisition.new_authority_archive_probe import workbook_structure
    book = Workbook()
    ws = book.active
    ws.title = "PRIVATE RIETI WORKSHEET"
    ws.append(["header", "columns"])
    ws.append(["01234567890", "PRIVATE COMPANY"])
    ws.append(["RSSMRA85M01H501Z", "PRIVATE PERSON"])
    ws.append(["01234567890", "RSSMRA85M01H501Z"])
    ws.append(["=SUM(1,2)", "other"])
    ws.append(["summary"])
    buff = BytesIO()
    book.save(buff)
    book.close()
    report = workbook_structure(buff.getvalue())
    rows = report["worksheets"][0]
    assert rows["row_shapes"] == {"multi_cell": 5, "single_cell": 1}
    assert rows["row_signals"] == {
        "multi_cell_with_11_digit_text": 2,
        "multi_cell_with_16_char_text": 2,
        "multi_cell_with_both_text_shapes": 1,
        "multi_cell_with_neither_text_shape": 2,
        "multi_cell_with_formula": 1,
    }
    redacted = json.dumps(report)
    for secret in ("PRIVATE", "01234567890", "RSSMRA85M01H501Z"):
        assert secret not in redacted
    assert "source_edition_approved" not in redacted


def test_rieti_formula_cache_audit_only_counts_presence_not_results():
    """Cached values need independent review: formula strings are not outcomes."""
    import re
    from zipfile import ZipFile
    book = Workbook()
    ws = book.active
    ws.title = "PRIVATE RIETI FORMULAE"
    ws.append(["heading", "heading"])
    ws.append(["=1+1", "PRIVATE BUSINESS"])
    ws.append(["=1+2", "PRIVATE PERSON"])
    out = BytesIO()
    book.save(out)
    book.close()
    patched = BytesIO()
    with ZipFile(BytesIO(out.getvalue())) as source, ZipFile(patched, "w") as target:
        for item in source.infolist():
            payload = source.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                payload, changed = re.subn(
                    rb"(<f>1\+1</f><v>)[^<]*(</v>)",
                    rb"\g<1>12345678901\g<2>", payload)
                assert changed == 1
            target.writestr(item, payload)
    result = workbook_structure(patched.getvalue())
    counts = result["worksheets"][0]["formula_cache_counts"]
    assert counts["formula_cells"] == 2
    assert counts["formula_cells_with_cache"] == 1
    assert counts["formula_cells_without_cache"] == 1
    assert counts["rows_with_cached_formula"] == 1
    assert counts["rows_with_uncached_formula"] == 1
    assert counts["formula_cells_with_cache"] + counts["formula_cells_without_cache"] == counts["formula_cells"]
    # The old physical row-census signals are unchanged by the cache view.
    assert result["worksheets"][0]["row_shapes"] == {"multi_cell": 3}
    redacted = json.dumps(result)
    for value in ("PRIVATE BUSINESS", "PRIVATE PERSON", "PRIVATE RIETI FORMULAE",
                  "12345678901", "=1+1", "=1+2"):
        assert value not in redacted


def test_no_cached_formula_is_explicit_and_no_public_approval_is_inferred():
    source = sample_workbook()
    report = workbook_structure(source)
    formula = report["worksheets"][0]["formula_cache_counts"]
    assert formula["formula_cells"] == 1
    assert formula["formula_cells_with_cache"] == 0
    assert formula["formula_cells_without_cache"] == 1
    assert "source_edition_approved" not in json.dumps(report)


def test_latest_rieti_vicenza_candidate_pins_remain_population_specific():
    assert PINS["rieti"] == (
        ("listed", "9ca5fcf9be4e7447c197f3dd94ba5b7f4a8b7656853aca0a7f2837159a4892f7", 50306),
        ("applicant", "8eed8bfc3b094c3750a5410063e9142365945e1a56a939177849e07f51c55b03", 46364),
    )
    assert PINS["vicenza"] == (
        ("listed", "f1af1fe0a99c8fafcf05537721b39a80c2072a4ea524f2c61b4b9f5466c43f50", 68748),
        ("applicant", "624d3b2214b3afae309d1f12787dc4957093d96e7bf0ccf3ff5c952ceb7385f4", 14695),
    )


def test_finite_header_row_roles_reconcile_without_assuming_records():
    from white_list_archive.acquisition.new_authority_archive_probe import workbook_structure
    book = Workbook()
    ws = book.active
    ws.append(["PRIVATE TITLE"])
    ws.append(["Ragione sociale", "Codice fiscale", "Sede legale", "Data iscrizione"])
    ws.append(["PRIVATE BUSINESS", 12345678901, "PRIVATE ADDRESS", date(2026, 11, 1)])
    ws.append(["PRIVATE PERSON", "RSSMRA85M01H501Z", "PRIVATE ADDRESS"])
    ws.append(["PRIVATE NOTE", "other"])
    ws.append(["PRIVATE FOOTER"])
    buff = BytesIO()
    book.save(buff)
    book.close()
    sheet = workbook_structure(buff.getvalue())["worksheets"][0]
    assert sheet["row_role_clues_not_record_census"] == {
        "before_recognised_header": 1, "header_clue": 1,
        "post_header_multicell_with_identifier_clue": 2,
        "post_header_multicell_without_identifier_clue": 1,
        "post_header_single_cell": 1,
    }
    assert sum(sheet["row_role_clues_not_record_census"].values()) == sheet["physical_rows"]
    assert sheet["recognised_header_role_counts"]["listing_date"] == 1
    for value in ("PRIVATE", "12345678901", "RSSMRA85M01H501Z"):
        assert value not in json.dumps(sheet)


def test_partial_header_and_unresolved_row_clues_are_finite_and_redacted():
    book = Workbook()
    ws = book.active
    ws.append(["Ragione sociale", "PRIVATE HEADING"])
    ws.append(["PRIVATE BUSINESS", 12345678901])
    ws.append(["PRIVATE NOTE", "other"])
    ws.append(["Denominazione / ragione sociale", "Codice fiscale/partita iva", "Sede legale"])
    ws.append(["PRIVATE RESIDUAL", "other"])
    out = BytesIO()
    book.save(out)
    book.close()
    sheet = workbook_structure(out.getvalue())["worksheets"][0]
    assert sheet["partial_header_role_combinations"] == {"name": 1}
    assert sheet["unresolved_multicell_shape_counts"] == {
        "before_header_without_identifier_clue": 2,
        "before_header_with_identifier_clue": 1,
        "after_header_without_identifier_clue": 1,
    }
    assert sheet["row_role_clues_not_record_census"]["header_clue"] == 1
    assert "PRIVATE" not in json.dumps(sheet)
    assert "12345678901" not in json.dumps(sheet)


def test_strong_partial_header_alignment_does_not_approve_or_disclose():
    book = Workbook()
    ws = book.active
    ws.append(["PRIVATE TITLE"])
    ws.append(["PRIVATE NAME LABEL", "Codice fiscale", "Sede legale",
               "Data iscrizione", "Data scadenza", "Note"])
    ws.append(["PRIVATE BUSINESS", "01234567890", "PRIVATE ADDRESS",
               date(2026, 11, 1), date(2027, 11, 1), "PRIVATE NOTE"])
    ws.append(["PRIVATE RESIDUAL", None, None, None, None, None])
    out = BytesIO()
    book.save(out)
    book.close()
    sheet = workbook_structure(out.getvalue())["worksheets"][0]
    assert sheet["aligned_rows_not_record_census"] == {
        "before_anchor": 1, "header_anchor": 1, "after_anchor": 2,
    }
    assert sheet["aligned_field_shapes_not_values"]["identifier:eleven_digit_shape"] == 1
    assert sheet["aligned_field_shapes_not_values"]["identifier:blank"] == 1
    assert sheet["aligned_field_shapes_not_values"]["listing_date:date_typed_cell"] == 1
    assert not sheet["recognised_header_role_counts"]
    assert "PRIVATE" not in json.dumps(sheet)
    assert "01234567890" not in json.dumps(sheet)


def test_repeated_header_roles_remain_unbound_but_unique_roles_are_diagnosed():
    book = Workbook()
    ws = book.active
    ws.append(["Ragione sociale", "Codice fiscale", "Partita IVA", "Sede legale"])
    ws.append(["PRIVATE BUSINESS", "01234567890", "09876543210", "PRIVATE ADDRESS"])
    out = BytesIO()
    book.save(out)
    book.close()
    sheet = workbook_structure(out.getvalue())["worksheets"][0]
    assert sheet["aligned_rows_not_record_census"] == {"header_anchor": 1, "after_anchor": 1}
    assert sheet["ambiguous_header_rows"] == 1
    assert sheet["ambiguous_header_role_column_occurrences"] == {"identifier": 2}
    assert sheet["aligned_field_shapes_not_values"] == {"name:other_nonblank": 1, "address:other_nonblank": 1}
    assert "PRIVATE" not in json.dumps(sheet)
    assert "01234567890" not in json.dumps(sheet)
    assert "09876543210" not in json.dumps(sheet)


def test_novara_pdf_pair_is_bounded_and_redacted():
    from white_list_archive.acquisition.new_authority_archive_probe import (
        NOVARA_PDF_PINS, audit_novara_pdfs, novara_pdf_pages,
    )
    assert len(NOVARA_PDF_PINS) == 2
    assert {x[0] for x in NOVARA_PDF_PINS} == {"listed", "applicant"}

    class Table:
        def extract(self):
            return [["Ragione sociale", "Codice fiscale"], ["PRIVATE-NAME", "12345678901"],
                    ["PRIVATE-OTHER", "unknown"], ["PRIVATE-NOTE"], ["", ""]]

    class Page:
        width, height = 600, 800
        def crop(self, _):
            return self
        def extract_text(self):
            return "Prefettura di Novara\nElenco imprese iscritte\nAggiornato al 25/11/2026\nPRIVATE-NAME"
        def find_tables(self):
            return [Table()]

    profile = novara_pdf_pages([Page()], "listed")
    assert profile["counts"]["physical_rows"] == 5
    assert profile["counts"]["multicell_identifier_shape_rows"] == 1
    assert profile["counts"]["unresolved_multicell_rows"] == 1
    assert profile["labelled_header_date_clues"] == {"2026-11-25": 1}
    assert not profile["official_edition_date_approved"]
    raw = b"synthetic"
    digest = sha256(raw).hexdigest()
    class Store:
        def read_digest_verified(self, _):
            return raw
    report = audit_novara_pdfs(Store(), pins=(("listed", digest, len(raw)),
                                             ("applicant", digest, len(raw)+1)),
                               scanner=lambda *_: profile)
    assert report["originals_sha_verified"] == 1
    assert report["physical_profiles_completed"] == 1
    assert not report["public_release_eligible"]
    assert "PRIVATE" not in json.dumps(report)
    assert "12345678901" not in json.dumps(report)


def test_novara_table_local_alignment_never_inherits_or_discloses():
    from white_list_archive.acquisition.new_authority_archive_probe import novara_pdf_pages

    class Table:
        def __init__(self, rows):
            self.rows = rows
        def extract(self):
            return self.rows

    class Page:
        width, height = 600, 800
        def crop(self, _):
            return self
        def extract_text(self):
            return "Prefettura di Novara"
        def find_tables(self):
            return [
                Table([["Ragione sociale", "Codice fiscale", "Sede legale"],
                       ["PRIVATE NAME", "12345678901", "PRIVATE ADDRESS"],
                       ["PRIVATE CONTINUATION", "", ""],
                       ["", "09876543210", "PRIVATE ADDRESS"]]),
                Table([["PRIVATE UNANCHORED", "12345678901", "PRIVATE ADDRESS"]]),
            ]

    result = novara_pdf_pages([Page()], "listed")
    assert result["counts"]["physical_rows"] == 5
    assert result["table_local_header_alignment_counts"]["name_identifier_bound_headers"] == 1
    assert result["aligned_row_review_counts_not_logical_census"] == {
        "aligned_nonheader_rows": 3,
        "name_and_identifier_shape": 1,
        "name_without_standard_identifier_shape": 1,
        "missing_name_in_aligned_row": 1,
        "no_complete_table_local_anchor": 1,
    }
    assert not result["logical_record_census_approved"]
    assert "PRIVATE" not in json.dumps(result)
    assert "12345678901" not in json.dumps(result)


def test_distinct_identifier_and_address_label_subtypes_preserve_ambiguity():
    book = Workbook()
    ws = book.active
    ws.append(["Ragione sociale", "Codice fiscale", "Partita IVA", "Sede legale", "Indirizzo"])
    ws.append(["PRIVATE NAME", "11111111111", "22222222222", "PRIVATE LEGAL", "PRIVATE GENERIC"])
    ws.append(["Ragione sociale", "Codice fiscale", "Codice fiscale", "Sede legale", "Indirizzo"])
    ws.append(["PRIVATE OTHER", "33333333333", "44444444444", "PRIVATE LEGAL", "PRIVATE GENERIC"])
    out = BytesIO()
    book.save(out)
    book.close()
    sheet = workbook_structure(out.getvalue())["worksheets"][0]
    assert sheet["ambiguous_header_rows"] == 2
    assert sheet["header_subtype_column_clues"] == {
        "tax_code": 3, "vat_number": 1, "registered_office": 2, "generic_address": 2,
    }
    assert sheet["repeated_header_subtype_columns_unbound"] == {"tax_code": 2}
    assert sheet["header_subtype_field_shapes_not_values"] == {
        "tax_code:eleven_digit_shape": 1, "vat_number:eleven_digit_shape": 1,
        "registered_office:other_nonblank": 2, "generic_address:other_nonblank": 2,
    }
    assert "identifier" not in sheet["aligned_field_shapes_not_values"]
    assert "PRIVATE" not in json.dumps(sheet)
    for identifier in ("11111111111", "22222222222", "33333333333", "44444444444"):
        assert identifier not in json.dumps(sheet)


def test_nuoro_single_population_is_never_complete_and_wrong_bytes_fail_closed(monkeypatch):
    from white_list_archive.acquisition import new_authority_archive_probe as qa
    raw = b"%PDF-1.4 PRIVATE TEST"
    digest = sha256(raw).hexdigest()
    class Store:
        def read_digest_verified(self, _):
            return raw
    def scanner(data, population, *, authority):
        assert data == raw and population == "listed" and authority == "nuoro"
        return {"logical_record_census_approved": False}
    monkeypatch.setattr(qa, "novara_pdf_profile", scanner)
    report = qa.audit_nuoro_listed(Store(), pin=("listed", digest, len(raw)))
    assert report["originals_sha_verified"] == report["physical_profiles_completed"] == 1
    assert report["applicant_population"] == "UNRESOLVED_REQUIRES_REVIEW"
    assert not report["population_complete"] and not report["privacy_approved"]
    assert not report["public_release_eligible"] and not report["official_edition_date_approved"]
    assert report["postgresql_writes"] == report["public_promotions"] == 0
    rejected = qa.audit_nuoro_listed(Store(), pin=("listed", digest, len(raw) + 1))
    assert rejected["originals_sha_verified"] == rejected["physical_profiles_completed"] == 0
    assert "PRIVATE" not in json.dumps(report) + json.dumps(rejected)


def test_nuoro_pdf_authority_clue_not_novara_and_no_approval():
    from white_list_archive.acquisition.new_authority_archive_probe import novara_pdf_pages
    class Table:
        def extract(self):
            return [["Ragione sociale", "Codice fiscale", "Settore"],
                    ["PRIVATE NAME", "12345678901", "I"]]
    class Page:
        width, height = 600, 800
        def crop(self, _):
            return self
        def extract_text(self):
            return "Prefettura di Nuoro\nElenco imprese iscritte\nAggiornato al 25/11/2026"
        def find_tables(self):
            return [Table()]
    profile = novara_pdf_pages([Page()], "listed", authority="nuoro")
    assert profile["counts"]["authority_header_cue_pages"] == 1
    assert novara_pdf_pages([Page()], "listed")["counts"]["authority_header_cue_pages"] == 0
    assert not profile["official_edition_date_approved"]
    assert "12345678901" not in json.dumps(profile)


def test_brescia_current_pair_uses_existing_exact_workbook_audit(monkeypatch):
    from white_list_archive.acquisition import new_authority_archive_probe as qa
    def fake_audit(store, pins):
        assert set(pins) == {"brescia"}
        assert {p[0] for p in pins["brescia"]} == {"listed", "applicant"}
        return {"source_edition_approved": False, "public_release_eligible": False}
    monkeypatch.setattr(qa, "audit", fake_audit)
    report = qa.audit_current_brescia(object())
    assert not report["official_edition_date_approved"]
    assert not report["public_release_eligible"]
    assert report["postgresql_writes"] == report["public_promotions"] == 0


def test_empty_auxiliary_sheet_gets_only_redacted_geometry_not_acceptance():
    book = Workbook()
    book.active.title = "PRIVATE AUXILIARY NAME"
    ws = book.create_sheet("PRIVATE DATA NAME")
    ws.append(["denominazione", "codice fiscale", "sede legale"])
    ws.append(["PRIVATE BUSINESS", "12345678901", "PRIVATE ADDRESS"])
    out = BytesIO()
    book.save(out)
    book.close()
    raw = out.getvalue()
    digest = sha256(raw).hexdigest()

    class Store:
        def read_digest_verified(self, _):
            return raw

    report = audit(Store(), {"brescia": (
        ("listed", digest, len(raw)), ("applicant", digest, len(raw)),
    )})
    assert report["source_bytes_verified"] == 2
    assert report["originals_verified"] == 0
    assert not report["public_release_eligible"]
    for item in report["results"]:
        assert item["review_code"] == "empty_sheet"
        assert "physical_workbook_structure" not in item
        diagnostic = item["redacted_coordinate_diagnostic"]
        assert diagnostic["diagnostic_only"]
        assert not diagnostic["record_census"]
        assert len(diagnostic["xml_parts"]) == 2
        assert sorted(x["encoded_cell_elements"] for x in diagnostic["xml_parts"]) == [0, 6]
    encoded = json.dumps(report)
    for value in ("PRIVATE AUXILIARY NAME", "PRIVATE DATA NAME",
                  "PRIVATE BUSINESS", "12345678901", "PRIVATE ADDRESS"):
        assert value not in encoded


def test_novara_current_pair_is_separate_and_source_only(monkeypatch):
    from white_list_archive.acquisition import new_authority_archive_probe as mod
    def fake_audit(store, pins):
        assert pins is mod.NOVARA_CURRENT_WORKBOOK_PINS
        assert {p for p, _, _ in pins["novara"]} == {"listed", "applicant"}
        assert {h for _, h, _ in pins["novara"]}.isdisjoint(
            {h for _, h, _ in mod.PINS["novara"]})
        return {"source_edition_approved": False, "privacy_approved": False,
                "public_release_eligible": False}
    monkeypatch.setattr(mod, "audit", fake_audit)
    report = mod.audit_current_novara_workbooks(None)
    assert report["scope"] == "novara_current_workbook_source_only"
    assert not report["official_edition_date_approved"]
    assert not report["public_release_eligible"]
    assert report["postgresql_writes"] == report["public_promotions"] == 0


def test_sparse_shape_review_separate_from_strict_acceptance():
    import re
    from zipfile import ZipFile
    book = Workbook()
    ws = book.active
    ws.title = "PRIVATE DATA"
    ws.append(["denominazione", "codice fiscale", "sede legale"])
    ws.append(["PRIVATE BUSINESS", "12345678901", "PRIVATE ADDRESS"])
    book.create_sheet("PRIVATE EMPTY")
    original = BytesIO()
    book.save(original)
    book.close()
    out = BytesIO()
    with ZipFile(BytesIO(original.getvalue())) as source, ZipFile(out, "w") as target:
        for item in source.infolist():
            payload = source.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                payload, n = re.subn(rb'<dimension ref="[^"]+"\s*/>', b'<dimension ref="A1:AMJ2"/>', payload)
                assert n == 1
            target.writestr(item, payload)
    raw = out.getvalue()
    digest = sha256(raw).hexdigest()

    class Store:
        def read_digest_verified(self, _):
            return raw

    result = audit(Store(), {"novara": (
        ("listed", digest, len(raw)), ("applicant", digest, len(raw)),
    )})
    assert result["source_bytes_verified"] == 2
    assert result["originals_verified"] == 0
    assert not result["public_release_eligible"]
    for entry in result["results"]:
        assert entry["review_code"] == "declared_dimensions_out_of_bounds"
        assert "physical_workbook_structure" not in entry
        diagnostic = entry["redacted_sparse_shape_review"]
        assert diagnostic["diagnostic_only"] and not diagnostic["record_census"]
        assert not diagnostic["public_release_eligible"]
        assert diagnostic["worksheets"][0]["physical_rows"] == 2
        assert diagnostic["worksheets"][1]["empty_encoded_part"]
    for value in ("PRIVATE DATA", "PRIVATE EMPTY", "PRIVATE BUSINESS", "12345678901", "PRIVATE ADDRESS"):
        assert value not in json.dumps(result)


def test_sparse_shape_review_rejects_actual_out_of_bounds_even_when_format_only():
    import pytest
    from openpyxl.styles import Font
    book = Workbook()
    ws = book.active
    ws.append(["name", "identifier"])
    ws.cell(row=1, column=121).font = Font(bold=True)
    output = BytesIO()
    book.save(output)
    book.close()
    with pytest.raises(ValueError, match="Sparse review coordinates exceed safe bounds"):
        workbook_structure(output.getvalue(), _review_sparse=True)


def test_forli_line_profile_reconciles_physical_lines_and_redacts_values():
    from white_list_archive.acquisition.new_authority_archive_probe import forli_pdf_line_profile

    class Page:
        width, height = 595, 842

        def extract_text(self, **_):
            return ("12345678901 SYNTHETIC PRIVATE NAME\n"
                    "1234567890 SYNTHETIC OTHER NAME\n"
                    "PRIVATE ADDRESS Provv. n. 1 del 01/01/2020 Scadenza 01/01/2021\n"
                    "Sezioni: I II III\n"
                    "AVVIO ISTRUTTORIA\n"
                    "IN AGGIORNAMENTO\n"
                    "lunedì 23 novembre 2026 Pagina 1 di 1\n")

    result = forli_pdf_line_profile([Page()])
    counts = result["physical_counts"]
    assert counts["nonblank_lines"] == 7
    assert counts["eleven_digit_start_shape_lines"] == 1
    assert counts["ten_digit_start_shape_lines"] == 1
    assert counts["provvedimento_shape_lines"] == 1
    assert counts["section_shape_lines"] == 1
    assert counts["other_nonblank_lines"] == 2
    assert counts["footer_page_number_match"] == 1
    assert counts["pages_without_single_footer"] == 0
    assert counts["renewal_marker_lines"] == counts["applicant_marker_lines"] == 1
    assert result["footer_date_clues"] == {"2026-11-23": 1}
    assert not result["logical_record_census_approved"]
    assert not result["official_edition_date_approved"]
    encoded = json.dumps(result)
    for value in ("12345678901", "1234567890", "PRIVATE NAME", "PRIVATE ADDRESS", "01/01/2020"):
        assert value not in encoded


def test_forli_exact_byte_probe_rejects_mismatch_and_never_approves():
    from white_list_archive.acquisition.new_authority_archive_probe import audit_forli_current
    raw = b"%PDF-synthetic"
    digest = sha256(raw).hexdigest()

    class Store:
        def read_digest_verified(self, _):
            return raw

    def scan(_):
        return {"logical_record_census_approved": False}

    result = audit_forli_current(Store(), pin=(digest, len(raw)), scanner=scan)
    assert result["originals_sha_verified"] == result["physical_profiles_completed"] == 1
    assert not result["population_complete"]
    assert not result["privacy_approved"]
    assert not result["public_release_eligible"]
    assert result["postgresql_writes"] == result["public_promotions"] == 0
    mismatch = audit_forli_current(Store(), pin=(digest, len(raw) + 1), scanner=scan)
    assert mismatch["originals_sha_verified"] == mismatch["physical_profiles_completed"] == 0


def test_forli_footer_mismatch_is_reported_not_promoted():
    from white_list_archive.acquisition.new_authority_archive_probe import forli_pdf_line_profile

    class Page:
        width, height = 595, 842

        def extract_text(self, **_):
            return "lunedì 31 novembre 2026 Pagina 2 di 3"

    result = forli_pdf_line_profile([Page()])
    assert result["physical_counts"]["footer_page_number_mismatch"] == 1
    assert result["physical_counts"]["invalid_footer_date_clues"] == 1
    assert result["footer_date_clues"] == {}
    assert not result["official_edition_date_approved"]


def test_forli_numeric_blocks_detect_missing_starts_and_ambiguous_anchors():
    from white_list_archive.acquisition.new_authority_archive_probe import forli_pdf_line_profile

    class Page:
        width, height = 595, 842

        def extract_text(self, **_):
            return ("PRIVATE UNATTRIBUTED Provv. n. 1 del 01/01/2020 Scadenza 01/01/2021\n"
                    "Sezioni: I\n"
                    "12345678901 PRIVATE START IN AGGIORNAMENTO\n"
                    "PRIVATE ADDRESS Provv. n. 2 del 01/01/2020 Scadenza 01/01/2021\n"
                    "Sezioni: I\n"
                    "PRIVATE NONNUMERIC START\n"
                    "PRIVATE ADDRESS Provv. n. 3 del 01/01/2020 Scadenza 01/01/2021\n"
                    "Sezioni: I\n"
                    "AVVIO ISTRUTTORIA\n"
                    "1234567890 PRIVATE OTHER\n"
                    "PRIVATE ADDRESS Provv. n. 4 del 01/01/2020 Scadenza 01/01/2021\n"
                    "Sezioni: I\n"
                    "lunedì 23 novembre 2026 Pagina 1 di 1\n")

    result = forli_pdf_line_profile([Page()])
    profile = result["numeric_block_diagnostic"]
    counts = profile["counts"]
    assert profile["diagnostic_only"]
    assert counts["numeric_start_blocks"] == 2
    assert counts["blocks_single_anchor_pair"] == 1
    assert counts["blocks_missing_or_multiple_anchors"] == 1
    assert counts["blocks_multiple_provvedimento"] == counts["blocks_multiple_section"] == 1
    assert counts["unassigned_provvedimento_lines"] == counts["unassigned_section_lines"] == 1
    assert counts["assigned_provvedimento_lines"] == counts["assigned_section_lines"] == 3
    assert counts["blocks_multiple_status_markers"] == 1
    assert counts["pages_with_unbalanced_anchors"] == 1
    assert not result["logical_record_census_approved"]
    assert "PRIVATE" not in json.dumps(result)
    assert "12345678901" not in json.dumps(result)


def test_december_candidates_pin_both_pairs_and_preserve_unresolved_nuoro(monkeypatch):
    from white_list_archive.acquisition import new_authority_archive_probe as qa
    calls = []

    def fake_audit(store, pins):
        calls.append(pins)
        # A geometry rejection in the first pair must not prevent the second.
        return {"originals_expected": 2, "originals_verified": 0 if "brescia" in pins else 2,
                "source_edition_approved": False, "public_release_eligible": False}

    def fake_nuoro(store, *, pin):
        calls.append(pin)
        return {"originals_expected": 1, "physical_profiles_completed": 1,
                "applicant_population": "UNRESOLVED_REQUIRES_REVIEW",
                "population_complete": False, "source_edition_approved": False,
                "official_edition_date_approved": False,
                "public_release_eligible": False, "postgresql_writes": 0, "public_promotions": 0}

    monkeypatch.setattr(qa, "audit", fake_audit)
    monkeypatch.setattr(qa, "audit_nuoro_listed", fake_nuoro)
    reports = qa.audit_december_candidates(object())
    assert calls == [{"brescia": qa.DECEMBER_WORKBOOK_PINS["brescia"]},
                     {"vicenza": qa.DECEMBER_WORKBOOK_PINS["vicenza"]},
                     qa.DECEMBER_NUORO_PIN]
    assert len(reports) == 3
    assert reports[0]["originals_verified"] == 0
    assert reports[1]["originals_verified"] == 2
    assert reports[2]["applicant_population"] == "UNRESOLVED_REQUIRES_REVIEW"
    for report in reports:
        assert report["robot_revision"] == qa.DECEMBER_ROBOT_REVISION
        assert not report["official_edition_date_approved"]
        assert not report["public_release_eligible"]
        assert report["postgresql_writes"] == report["public_promotions"] == 0
    for authority, pair in qa.DECEMBER_WORKBOOK_PINS.items():
        assert {p[0] for p in pair} == {"listed", "applicant"}
        previous = qa.BRESCIA_CURRENT_PINS[authority] if authority == "brescia" else qa.PINS[authority]
        assert {p[1] for p in pair}.isdisjoint({p[1] for p in previous})
    assert qa.DECEMBER_NUORO_PIN[1] != qa.NUORO_LISTED_PIN[1]


def test_coordinate_review_partitions_tail_rows_without_approving_them():
    from zipfile import ZipFile
    from white_list_archive.acquisition.new_authority_archive_probe import (
        workbook_coordinate_diagnostic,
    )
    # One empty format-only tail row and a separate tail row with a cell.
    # An unrecognised attribute and a non-cell feature must stay review clues.
    xml = (
        b'<worksheet><dimension ref="A1:B1048576"/><sheetData>'
        b'<row r="1"><c r="A1"><v>PRIVATE</v></c><c r="B1" s="1"/></row>'
        b'<row r="1048575" ht="15" customHeight="1"/>'
        b'<row r="1048576" unknown="PRIVATE-ATTRIBUTE">'
        b'<c r="A1048576"><f>PRIVATE-FORMULA</f><v>PRIVATE-CACHE</v></c>'
        b'</row></sheetData><hyperlinks><hyperlink ref="A1" location="PRIVATE-LINK"/>'
        b'</hyperlinks></worksheet>'
    )
    out = BytesIO()
    with ZipFile(BytesIO(sample_workbook())) as source, ZipFile(out, "w") as target:
        for info in source.infolist():
            target.writestr(info, xml if info.filename == "xl/worksheets/sheet1.xml"
                            else source.read(info.filename))
    report = workbook_coordinate_diagnostic(out.getvalue())
    part = report["xml_parts"][0]
    assert part["encoded_cells_with_payload_marker"] == 2
    assert part["encoded_cells_without_payload_marker"] == 1
    assert part["explicit_tail_rows_without_cells"] == 1
    assert part["explicit_tail_rows_with_cells"] == 1
    assert part["explicit_tail_rows_with_unrecognised_attributes"] == 1
    assert part["out_of_policy_cell_with_payload_marker"] == 1
    assert part["out_of_policy_formula_cell_elements"] == 1
    assert part["noncell_feature_clues"] == {"hyperlink": 1}
    assert part["cell_row_coordinate_conflicts"] == part["cells_outside_row"] == 0
    assert not report["record_census"] and not report["source_edition_approved"]
    assert "PRIVATE" not in json.dumps(report)


def test_brescia_family_content_review_reconciles_distinct_row_roles():
    from white_list_archive.acquisition.new_authority_archive_probe import (
        brescia_family_content_review,
    )
    from white_list_archive.parsers.brescia_openxml import _EXPECTED_SECTIONS
    book = Workbook()
    ws = book.active
    ws.title = "Foglio1"
    book.create_sheet("Foglio3")
    book.create_sheet("Foglio2")
    ws.append(["PRIVATE TITLE"])
    ws.append(["Sezione I"])
    ws.append([_EXPECTED_SECTIONS["I"]])
    ws.append(["Ragione sociale", "Sede legale", "Codice fiscale",
               "Data iscrizione", "Data scadenza", "Aggiornamento"])
    ws.append(["PRIVATE BUSINESS", "PRIVATE ADDRESS", "12345678901",
               date(2026, 11, 1), date(2027, 11, 1), ""])
    ws.append(["PRIVATE BUSINESS 2", "PRIVATE ADDRESS", None,
               date(2026, 11, 1), date(2027, 11, 1), ""])
    ws.append([None, "PRIVATE ADDRESS", "09876543210"])
    ws.append(["Sezione II"])
    ws.append([_EXPECTED_SECTIONS["II"]])
    # Two name labels create an ambiguous header; no inherited column binding.
    ws.append(["Ragione sociale", "Ragione sociale", "Sede legale", "Codice fiscale",
               "Data iscrizione", "Data scadenza", "Aggiornamento"])
    ws.append(["PRIVATE UNBOUND", "12345678901"])
    out = BytesIO()
    book.save(out)
    book.close()
    report = brescia_family_content_review(out.getvalue(), "listed")
    assert report["sheet_order_matches_reviewed_family"]
    assert report["zero_row_cell_auxiliary_parts"] == 2
    assert report["section_marker_counts"] == {"I": 1, "II": 1}
    assert report["exact_activity_heading_counts"] == {"I": 1, "II": 1}
    assert report["unique_family_header_counts"] == {"I": 1}
    assert report["anchored_complete_field_presence_by_scope"] == {"I": 1}
    assert report["row_partition"]["anchored_incomplete_fields"] == 1
    assert report["row_partition"]["anchored_missing_name"] == 1
    assert report["row_partition"]["header_requires_review"] == 1
    assert report["row_partition"]["unbound_nonempty"] == 2
    assert sum(report["row_partition"].values()) == report["physical_rows"] == 11
    assert not report["record_census_approved"] and not report["public_release_eligible"]
    assert not report["official_edition_date_approved"] and not report["privacy_approved"]
    for token in ("PRIVATE", "12345678901", "09876543210", "Foglio1"):
        assert token not in json.dumps(report)


def test_brescia_applicant_missing_date_is_counted_without_invention():
    from white_list_archive.acquisition.new_authority_archive_probe import (
        brescia_family_content_review,
    )
    book = Workbook()
    ws = book.active
    ws.title = "Foglio1"
    book.create_sheet("Foglio2")
    book.create_sheet("Foglio3")
    ws.append(["Ragione sociale", "Sede", "Partita IVA", "Attività",
               "Data presentazione istanza"])
    ws.append(["PRIVATE BUSINESS", "PRIVATE ADDRESS", "12345678901", "PRIVATE ACTIVITY", None])
    ws.append(["PRIVATE BUSINESS", "PRIVATE ADDRESS", "12345678901", None, None])
    out = BytesIO()
    book.save(out)
    book.close()
    report = brescia_family_content_review(out.getvalue(), "applicant")
    assert report["unique_family_header_counts"] == {"applicant": 1}
    assert report["anchored_complete_field_presence_by_scope"] == {"applicant": 1}
    assert report["anchored_field_presence"]["application_date:blank"] == 2
    assert report["row_partition"]["anchored_incomplete_fields"] == 1
    assert not report["official_edition_date_approved"]
    assert "PRIVATE" not in json.dumps(report)
    # The same bytes must not be reinterpreted as the other population.
    wrong_population = brescia_family_content_review(out.getvalue(), "listed")
    assert not wrong_population["sheet_order_matches_reviewed_family"]
    assert "row_partition" not in wrong_population


def test_brescia_residual_layout_and_field_clues_do_not_promote_or_disclose():
    from white_list_archive.acquisition.new_authority_archive_probe import brescia_family_content_review
    from white_list_archive.parsers.brescia_openxml import _EXPECTED_SECTIONS
    book = Workbook()
    ws = book.active
    ws.title = "Foglio1"
    book.create_sheet("Foglio3")
    book.create_sheet("Foglio2")
    ws.append(["Sezione I"])
    ws.append([_EXPECTED_SECTIONS["I"]])
    ws.append([None, None, "Ragione sociale", "Sede legale", "Codice fiscale",
               "Data iscrizione", "Data scadenza", "Aggiornamento"])
    ws.append(["PRIVATE NAME", None, None, "PRIVATE ADDRESS", "01234567890",
               date(2026, 11, 1), date(2027, 11, 1), "PRIVATE STATUS"])
    ws.append(["PRIVATE NOTE"])
    ws.append(["01234567890"])
    ws.append(["PRIVATE NAME", "PRIVATE SECOND", None, None, "01234567890",
               date(2026, 11, 1), date(2027, 11, 1)])
    ws.append([None, None, "PRIVATE NAME", None, None, "31/02/2026",
               date(2027, 11, 1)])
    out = BytesIO()
    book.save(out)
    book.close()
    report = brescia_family_content_review(out.getvalue(), "listed")
    assert report["residual_layout_clues_not_dispositions"] == {
        "missing_name:family_shift_shape": 1, "missing_name:no_company_signal": 1,
        "missing_name:other_requires_review": 2, "incomplete:identifier": 1}
    counts = report["anchored_semantic_clues_not_approval"]
    assert counts["identifier:single_exact_token"] == 2
    assert counts["listing_date:requires_review"] == 1
    assert counts["update:unrecognised"] == 1
    assert not report["privacy_approved"] and not report["record_census_approved"]
    for token in ("PRIVATE", "01234567890", "31/02/2026"):
        assert token not in json.dumps(report)


def test_merge_geometry_review_is_bounded_and_never_approves():
    from zipfile import ZipFile
    from white_list_archive.acquisition.new_authority_archive_probe import workbook_coordinate_diagnostic
    xml = (
        b'<worksheet><dimension ref="A1:B1048576"/><sheetData>'
        b'<row r="1"><c r="A1"><v>PRIVATE</v></c><c r="B1"><v>PRIVATE</v></c></row>'
        b'<row r="1048576" ht="15"/></sheetData><mergeCells>'
        b'<mergeCell ref="A1:B1"/><mergeCell ref="A2:B2"/>'
        b'<mergeCell ref="A1:A1048576"/><mergeCell ref="PRIVATE"/>'
        b'</mergeCells></worksheet>'
    )
    out = BytesIO()
    with ZipFile(BytesIO(sample_workbook())) as source, ZipFile(out, "w") as target:
        for info in source.infolist():
            target.writestr(info, xml if info.filename == "xl/worksheets/sheet1.xml"
                            else source.read(info.filename))
    report = workbook_coordinate_diagnostic(out.getvalue())
    part = report["xml_parts"][0]
    assert part["merge_range_review"] == {
        "within_payload_extent": 1, "within_policy_beyond_payload_extent": 1,
        "outside_policy": 1, "malformed": 1}
    assert part["explicit_tail_rows_without_cells"] == 1
    assert not report["record_census"] and not report["source_edition_approved"]
    assert "PRIVATE" not in json.dumps(report)
    assert "A1:A1048576" not in json.dumps(report)


def test_rovigo_docbook_profile_is_physical_and_redacted():
    import pytest
    from white_list_archive.acquisition.new_authority_archive_probe import rovigo_docbook_profile
    xml = b"""<?xml version="1.0"?>
    <!DOCTYPE book PUBLIC "-//OASIS//DTD DocBook XML V4.1.2//EN" "http://www.oasis-open.org/docbook/xml/4.1.2/docbookx.dtd">
    <book><title>Prefettura di Rovigo - Imprese iscritte aggiornato al 30/11/2026</title>
    <informaltable><tgroup cols="2"><tbody>
    <row><entry>Ragione sociale</entry><entry>Codice fiscale</entry></row>
    <row><entry>PRIVATE NAME</entry><entry>PRIVATE ID</entry></row>
    <row><entry/><entry/></row>
    <row><entry>PRIVATE NOTE</entry><entry/></row>
    </tbody></tgroup></informaltable></book>"""
    report = rovigo_docbook_profile(xml, "listed")
    assert report["physical_counts"]["physical_rows"] == 4
    assert report["physical_counts"]["physical_cells"] == 8
    assert report["physical_counts"]["multicell_rows"] + report["physical_counts"].get("recognised_header_rows", 0) == 2
    assert report["authority_heading_cue"] and report["population_heading_cue"]
    assert report["labelled_heading_date_clues"] == ["2026-11-30"]
    assert not report["official_edition_date_approved"] and not report["privacy_approved"]
    assert "PRIVATE" not in json.dumps(report)
    with pytest.raises(ValueError, match="Prohibited"):
        rovigo_docbook_profile(b'<!DOCTYPE book [<!ENTITY x "PRIVATE">]><book/>', "listed")


def test_rovigo_pair_keeps_other_population_when_one_readback_fails():
    from hashlib import sha256
    from white_list_archive.acquisition.new_authority_archive_probe import audit_rovigo_docs
    first, second = b"first", b"second"
    pins = (("listed", sha256(first).hexdigest(), len(first)),
            ("applicant", sha256(second).hexdigest(), len(second)))

    class Store:
        def read_digest_verified(self, digest):
            if digest == pins[0][1]:
                return b"wrong bytes"
            return second

    report = audit_rovigo_docs(Store(), pins=pins,
                              scanner=lambda raw, population: {"physical_rows": 1})
    assert report["originals_sha_verified"] == report["physical_profiles_completed"] == 1
    assert report["results"][0]["review_code"] == "source_only_review_incomplete"
    assert report["results"][1]["source_bytes_verified"]
    assert not report["population_complete"] and not report["public_release_eligible"]


def test_brescia_residual_fingerprint_is_ordered_aggregate_and_suppresses_singletons():
    from white_list_archive.acquisition.new_authority_archive_probe import brescia_family_content_review
    from white_list_archive.parsers.brescia_openxml import _EXPECTED_SECTIONS

    def make(names):
        book = Workbook()
        ws = book.active
        ws.title = "Foglio1"
        book.create_sheet("Foglio3")
        book.create_sheet("Foglio2")
        ws.append(["Sezione I"])
        ws.append([_EXPECTED_SECTIONS["I"]])
        ws.append([None, None, "Ragione sociale", "Sede legale", "Codice fiscale",
                   "Data iscrizione", "Data scadenza", "Aggiornamento"])
        for name in names:
            ws.append([name, None, None, "PRIVATE ADDRESS", "01234567890",
                       date(2026, 11, 1), date(2027, 11, 1)])
        output = BytesIO()
        book.save(output)
        book.close()
        return output.getvalue()

    original = make(["PRIVATE A", "PRIVATE B"])
    first = brescia_family_content_review(original, "listed")
    assert first == brescia_family_content_review(original, "listed")
    assert len(first["ordered_family_shift_review_sha256"]) == 64
    assert len(first["ordered_residual_review_sha256"]) == 64
    reversed_report = brescia_family_content_review(make(["PRIVATE B", "PRIVATE A"]), "listed")
    assert reversed_report["ordered_family_shift_review_sha256"] != first["ordered_family_shift_review_sha256"]
    assert not first["record_census_approved"] and not first["privacy_approved"]
    assert "PRIVATE" not in json.dumps(first) and "01234567890" not in json.dumps(first)
    single = brescia_family_content_review(make(["PRIVATE A"]), "listed")
    assert single["ordered_family_shift_review_sha256"] is None
    assert single["ordered_residual_review_sha256"] is None


def test_dec03_candidates_are_separate_exact_readbacks_not_approvals():
    from white_list_archive.acquisition.new_authority_archive_probe import (
        DEC03_PDF_PINS, DEC03_RIETI_PINS, DEC03_ROBOT_REVISION,
        audit_dec03_candidates,
    )
    old_pins = PINS["rieti"]
    assert old_pins != DEC03_RIETI_PINS
    assert {key for key in DEC03_PDF_PINS} == {"reggio-calabria", "catanzaro"}
    assert all(len(pair) == 2 and {p[0] for p in pair} == {"listed", "applicant"}
               for pair in DEC03_PDF_PINS.values())
    book = sample_workbook()
    blobs = {sha256(book).hexdigest(): book}
    calls = []
    pins = {}
    for authority in DEC03_PDF_PINS:
        pair = []
        for population in ("listed", "applicant"):
            raw = (authority + population).encode()
            digest = sha256(raw).hexdigest()
            blobs[digest] = raw
            pair.append((population, digest, len(raw)))
        pins[authority] = tuple(pair)
    # Exact SHA failure for one Reggio population cannot stop the independent
    # applicant, Catanzaro pair or Rieti workbook census.
    blobs[pins["reggio-calabria"][0][1]] = b"wrong bytes"

    class Store:
        def read_digest_verified(self, digest):
            return blobs[digest]

    def scanner(raw, population, *, authority):
        calls.append((authority, population))
        return {"physical_count": 1, "logical_record_census_approved": False}

    workbook_pins = tuple((population, sha256(book).hexdigest(), len(book))
                          for population in ("listed", "applicant"))
    reports = audit_dec03_candidates(
        Store(), pdf_pins=pins, rieti_pins=workbook_pins, scanner=scanner,
    )
    assert [r["scope"] for r in reports] == [
        "reggio-calabria_december_03_capture_source_only",
        "catanzaro_december_03_capture_source_only",
        "rieti_december_03_capture_source_only",
    ]
    assert reports[0]["originals_sha_verified"] == 1
    assert reports[1]["physical_profiles_completed"] == 2
    assert reports[2]["originals_verified"] == 2
    assert calls == [("reggio calabria", "applicant"),
                     ("catanzaro", "listed"), ("catanzaro", "applicant")]
    for report in reports:
        assert report["robot_revision"] == DEC03_ROBOT_REVISION
        assert report["review_only"]
        assert not report["source_edition_approved"]
        assert not report["official_edition_date_approved"]
        assert not report["privacy_approved"]
        assert not report["public_release_eligible"]
        assert not report["population_complete"]
        assert report["postgresql_writes"] == report["public_promotions"] == 0
    assert "PRIVATE NAME" not in json.dumps(reports)
    assert "wrong bytes" not in json.dumps(reports)



def test_dec03_family_census_reconstructs_ordinals_without_inheriting_changed_header():
    from white_list_archive.acquisition.dec03_family_census import family_census, prior_headers

    class Page:
        width, height = 600, 800
        def __init__(self, rows): self.rows = rows
        def find_tables(self): return [self]
        def extract(self): return self.rows
        def close(self): pass

    header = ["N.", "Ragione Sociale", "Sede legale", "Sede secondaria",
              "Codice fiscale", "Data iscrizione", "Scadenza", "Attività", "Esito"]
    data = ["1", "PRIVATE ENTITY", "PRIVATE OFFICE", "", "01234567890",
            "01/12/2026", "01/12/2027", "attività", ""]
    second = ["2", "PRIVATE SECOND", "", "", "RSSMRA85M01H501Z",
              "01/12/2026", "01/12/2027", "", "istruttoria"]
    headers = prior_headers([Page([header])], "reggio-calabria", "listed")
    result = family_census([Page([header, data]), Page([second, ["3"] + [""] * 8])],
                           "reggio-calabria", "listed", headers, "a" * 64)
    assert result["provisional_family_count"] == 2
    assert result["ordinal_sequence_complete"] and result["structural_reconciliation_complete"]
    assert result["counts"]["number_only_rows"] == 1
    assert result["counts"]["physical_rows"] == 4
    assert not result["logical_record_census_approved"] and not result["privacy_approved"]
    assert "PRIVATE" not in json.dumps(result) and "01234567890" not in json.dumps(result)
    changed = header[:]
    changed[2] = "Different field"
    result = family_census([Page([header, data]), Page([changed, second])],
                           "reggio-calabria", "listed", headers, "a" * 64)
    assert result["provisional_family_count"] is None
    assert result["counts"]["unresolved_rows"] == 2
    assert not result["structural_reconciliation_complete"]
    # A missing ordinal cannot be hidden by a physical count.
    result = family_census([Page([header, data, ["3"] + second[1:]])],
                           "reggio-calabria", "listed", headers, "a" * 64)
    assert result["ordinal_sequence_complete"] is False
    assert result["provisional_family_count"] is None


def test_dec03_catanzaro_reconstructs_source_grouping_without_discarding_duplicates():
    from white_list_archive.acquisition.dec03_family_census import family_census, prior_headers

    class Page:
        width, height = 600, 800
        def __init__(self, rows, section):
            self.rows, self.section = rows, section
        def find_tables(self): return [self]
        def extract(self): return self.rows
        def crop(self, _): return self
        def extract_text(self): return "Sezione " + self.section
        def close(self): pass

    header = ["Ragione Sociale", "Sede legale", "Sede secondaria", "Codice fiscale",
              "Data iscrizione", "Scadenza", "Note"]
    data = ["PRIVATE ENTITY", "PRIVATE OFFICE", "", "*01234567890",
            "01/12/2026", "malformed", ""]
    headers = prior_headers([Page([header], "I")], "catanzaro", "listed")
    result = family_census([Page([header, data], "I"), Page([header, data], "II")],
                           "catanzaro", "listed", headers, "b" * 64)
    assert result["provisional_family_count"] == 1
    assert result["section_rows_not_entities"] == {"1": 1, "2": 1}
    assert result["field_review_counts"]["expiry_date:unresolved"] == 2
    assert not result["logical_record_census_approved"]
    assert "PRIVATE" not in json.dumps(result) and "01234567890" not in json.dumps(result)
    duplicate = family_census([Page([header, data, data], "I")],
                              "catanzaro", "listed", headers, "b" * 64)
    assert duplicate["counts"]["duplicate_source_keys_or_ordinals"] == 1
    assert duplicate["provisional_family_count"] is None


def test_dec03_family_audit_isolates_failed_exact_readback():
    from white_list_archive.acquisition.dec03_family_census import audit as family_audit

    pins = {}
    blobs = {}
    for authority in ("reggio-calabria", "catanzaro"):
        pair = []
        for population in ("listed", "applicant"):
            raw = ("%PDF-" + authority + population).encode()
            digest = sha256(raw).hexdigest()
            blobs[digest] = raw
            pair.append((population, digest, len(raw)))
        pins[authority] = tuple(pair)

    class Store:
        def read_digest_verified(self, digest):
            if digest == pins["reggio-calabria"][0][1]:
                raise RuntimeError("PRIVATE SOURCE VALUE")
            return blobs[digest]

    expected = {(a, p): (1, 2) for a in pins for p in ("listed", "applicant")}
    result = family_audit(Store(), pins, prior_pins=pins, expected_physical=expected,
                          scanner=lambda *_: {"structural_reconciliation_complete": True,
                                              "counts": {"pages": 1, "physical_rows": 2}})
    assert result["family_reviews_completed"] == result["structural_reconciliations_completed"] == 3
    assert result["originals_verified"] == 6 and result["originals_expected"] == 8
    assert not result["source_edition_approved"] and not result["public_release_eligible"]
    assert "PRIVATE SOURCE VALUE" not in json.dumps(result)


def test_dec03_family_independent_physical_denominator_mismatch_fails_closed():
    from white_list_archive.acquisition.dec03_family_census import audit as family_audit, CURRENT_PHYSICAL_COUNTS
    assert CURRENT_PHYSICAL_COUNTS[("catanzaro", "listed")] == (86, 1682)
    pins = {}
    blobs = {}
    for authority in ("reggio-calabria", "catanzaro"):
        pair = []
        for population in ("listed", "applicant"):
            raw = ("%PDF-" + authority + population).encode()
            digest = sha256(raw).hexdigest()
            blobs[digest] = raw
            pair.append((population, digest, len(raw)))
        pins[authority] = tuple(pair)
    class Store:
        def read_digest_verified(self, digest):
            return blobs[digest]
    result = family_audit(Store(), pins, prior_pins=pins,
                          scanner=lambda *_: {"structural_reconciliation_complete": True,
                                              "provisional_family_count": 1,
                                              "counts": {"pages": 1, "physical_rows": 2}})
    assert result["originals_verified"] == 8 and result["family_reviews_completed"] == 4
    assert result["structural_reconciliations_completed"] == 0
    assert all(x["family_review"]["provisional_family_count"] is None for x in result["results"])


def test_novara_cross_format_exact_pair_multiplicity_and_residual_privacy():
    from white_list_archive.acquisition.new_authority_archive_probe import _novara_cross_format_summary
    header = ["Ragione sociale", "Codice fiscale", "Sede legale"]
    a = ["PRIVATE A", "01234567890", "PRIVATE STREET"]
    b = ["PRIVATE B", "12345678901", "PRIVATE STREET"]
    c = ["PRIVATE C", "", "PRIVATE STREET"]
    result = _novara_cross_format_summary(
        [[header, a, a, b, c, ["", "", "continuation"]], [a]],
        [[header, a, ["PRIVATE B", "12345678901", "changed"], ["PRIVATE C", "", "PRIVATE STREET"]]])
    assert result["matching_name_identifier_pair_occurrences"] == 3
    assert result["pdf_only_pair_occurrences"] == 1
    assert result["xlsx_only_pair_occurrences"] == 0
    assert result["pdf_repeated_pair_occurrences"] == 2
    assert result["unique_exact_pairs_compared_for_other_fields"] == 2
    assert result["aligned_other_field_equality_counts"] == {"address:equal": 1, "address:different": 1}
    assert result["pdf_physical_review"]["unbound_rows"] == 1
    assert result["pdf_physical_review"]["nameless_rows"] == 1
    assert result["pdf_physical_review"]["compared_named_rows_without_identifier"] == 1
    assert not result["comparison_is_logical_census_approval"]
    assert "PRIVATE" not in json.dumps(result) and "01234567890" not in json.dumps(result)


def test_novara_cross_format_does_not_infer_leading_zeroes_or_duplicate_headers():
    from white_list_archive.acquisition.new_authority_archive_probe import _novara_cross_format_summary
    h = ["Ragione sociale", "Codice fiscale", "Sede legale"]
    ambiguous = ["Ragione sociale", "Codice fiscale", "Partita IVA", "Sede legale"]
    result = _novara_cross_format_summary(
        [[h, ["A", "01234567890", "X"], ambiguous, ["B", "1", "2", "X"]]],
        [[h, ["A", 1234567890, "X"], ["=formula", "1", "X"]]])
    assert result["matching_name_identifier_pair_occurrences"] == 0
    assert result["pdf_physical_review"]["ambiguous_header_rows"] == 1
    assert result["pdf_physical_review"]["unbound_rows"] == 1
    assert result["xlsx_physical_review"]["formula_rows"] == 1


def test_novara_cross_format_exact_hash_failure_isolated_without_raw_error():
    from white_list_archive.acquisition.new_authority_archive_probe import audit_novara_cross_format
    pdfs, books, data = [], [], {}
    for population in ("listed", "applicant"):
        for prefix, pins in (("pdf", pdfs), ("xlsx", books)):
            raw = (prefix + population).encode()
            digest = sha256(raw).hexdigest()
            pins.append((population, digest, len(raw)))
            data[digest] = raw

    class Store:
        def read_digest_verified(self, digest):
            if digest == pdfs[0][1]:
                raise RuntimeError("PRIVATE SOURCE VALUE")
            return data[digest]

    result = audit_novara_cross_format(Store(), pdf_pins=pdfs, workbook_pins=books,
                                      scanner=lambda *_: {"synthetic": True})
    assert result["originals_verified"] == 2
    assert result["comparisons_completed"] == 1
    assert not result["strict_workbook_quarantine_relaxed"]
    assert not result["public_release_eligible"]
    assert "PRIVATE" not in json.dumps(result)

def test_novara_date_discrepancies_keep_format_calendar_and_unknown_separate():
    from white_list_archive.acquisition.new_authority_archive_probe import _novara_cross_format_summary

    h = ["Ragione sociale", "Codice fiscale", "Data iscrizione", "Data scadenza"]
    pdf = [h, ["PRIVATE A", "00000000001", "5/3/2026", "31.1.2027"],
           ["PRIVATE B", "00000000002", "31/2/2026", "13-04-2026"],
           ["PRIVATE C", "00000000003", "5/3/26", ""],
           ["PRIVATE D", "00000000004", "2026-03-05", "4/5/2026"],
           ["PRIVATE E", "00000000005", "2026-03-05", "4/5/2026"]]
    workbook = [h, ["PRIVATE A", "00000000001", "2026-03-05 00:00:00", "2027-01-30"],
                ["PRIVATE B", "00000000002", "2026-02-28", "2026-04-13T00:00:00"],
                ["PRIVATE C", "00000000003", "2026-03-05", "2027-01-30"],
                ["PRIVATE D", "00000000004", "2026-03-05", "2026-05-04 12:00:00"],
                ["PRIVATE E", "00000000005", "2026-03-05", "4/5-2026"]]
    result = _novara_cross_format_summary([pdf], [workbook])
    assert result["aligned_other_field_equality_counts"] == {
        "expiry_date:different": 5, "listing_date:different": 3, "listing_date:equal": 2,
    }
    assert result["aligned_date_text_difference_counts"] == {
        "expiry_date:different_calendar_date": 1, "expiry_date:same_calendar_date": 1,
        "expiry_date:one_blank": 1, "expiry_date:unresolved_calendar": 2,
        "listing_date:same_calendar_date": 1, "listing_date:unresolved_calendar": 2,
    }
    serialized = json.dumps(result)
    assert all(value not in serialized for value in ("PRIVATE", "00000000001", "2026-03-05", "31.1.2027"))
    assert not result["comparison_is_logical_census_approval"]


def test_dec04_vicenza_pair_preserves_prior_pins_and_approval_boundary(monkeypatch):
    from white_list_archive.acquisition import new_authority_archive_probe as qa
    assert {p[0] for p in qa.DEC04_VICENZA_PINS} == {"listed", "applicant"}
    assert {p[1] for p in qa.DEC04_VICENZA_PINS}.isdisjoint(
        p[1] for p in qa.DECEMBER_WORKBOOK_PINS["vicenza"])
    calls = []

    def fake_audit(store, pins):
        calls.append(pins)
        return {"originals_expected": 2, "originals_verified": 0,
                "source_edition_approved": False, "privacy_approved": False,
                "public_release_eligible": False}

    monkeypatch.setattr(qa, "audit", fake_audit)
    report = qa.audit_current_vicenza(object())
    assert calls == [{"vicenza": qa.DEC04_VICENZA_PINS}]
    assert report["robot_revision"] == qa.DEC04_VICENZA_ROBOT_REVISION
    assert report["originals_verified"] == 0
    assert not report["official_edition_date_approved"]
    assert not report["source_edition_approved"] and not report["privacy_approved"]
    assert report["postgresql_writes"] == report["public_promotions"] == 0


def test_explicit_tail_distinguishes_empty_formatting_from_uninterpreted_content():
    from zipfile import ZipFile

    import pytest

    from white_list_archive.acquisition.new_authority_archive_probe import (
        _sparse_review_geometry, workbook_coordinate_diagnostic,
    )

    xml = (
        b'<worksheet><dimension ref="A1:A1048576"/><sheetData>'
        b'<row r="1"><c r="A1"><v>1</v></c></row>'
        b'<row r="50001" ht="15"> \n </row>'
        b'<row r="50002"><uninterpreted/></row>'
        b'<row r="50003">source text</row>'
        b'<row r="50004" other="source attribute"/>'
        b'<row r="1048576"><c r="A1048576"/></row>'
        b'</sheetData></worksheet>'
    )
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        archive.writestr("xl/worksheets/sheet1.xml", xml)
    report = workbook_coordinate_diagnostic(out.getvalue())
    part = report["xml_parts"][0]
    assert part["out_of_policy_explicit_row_elements"] == 5
    assert part["explicit_tail_rows_without_cells"] == 4
    assert part["explicit_tail_rows_format_only"] == 1
    assert report["diagnostic_only"] and not report["source_edition_approved"]
    assert "source text" not in json.dumps(report)
    assert "source attribute" not in json.dumps(report)
    with pytest.raises(ValueError, match="Sparse review coordinates exceed safe bounds"):
        _sparse_review_geometry(out.getvalue())


def _vicenza_bounded_sample(tail=b'<row r="1048576" ht="15"/>'):
    from zipfile import ZipFile

    book = Workbook()
    sheet = book.active
    sheet.append(["azienda", "codice", "sede", "data"])
    sheet.cell(88, 6, "PRIVATE ROW CONTENT")
    sheet.cell(88, 5, "shape")
    book.create_sheet()
    raw = BytesIO()
    book.save(raw)
    book.close()
    out = BytesIO()
    with ZipFile(raw) as before, ZipFile(out, "w") as after:
        for name in before.namelist():
            content = before.read(name)
            if name == "xl/worksheets/sheet1.xml":
                content = content.replace(b'A1:F88', b'A1:F1048576')
                content = content.replace(b'</sheetData>', tail + b'</sheetData>')
            after.writestr(name, content)
    return out.getvalue()


def test_vicenza_bounded_review_only_after_formatting_proof():
    import pytest
    from white_list_archive.acquisition.new_authority_archive_probe import (
        _vicenza_applicant_bounded_profile, _vicenza_current_applicant_readback,
    )

    raw = _vicenza_bounded_sample()
    report = _vicenza_applicant_bounded_profile(raw)
    assert report["physical_rows"] == 88 and report["columns_examined"] == 6
    assert report["row_shapes"]["multi_cell"] == 2
    assert "PRIVATE ROW CONTENT" not in repr(report)
    assert not report["record_census"] and not report["public_release_eligible"]
    with pytest.raises(ValueError, match="exact size or digest"):
        _vicenza_current_applicant_readback(raw)
    with pytest.raises(ValueError, match="Declared worksheet dimensions"):
        workbook_structure(raw)
    with pytest.raises(ValueError, match="Sparse review coordinates"):
        workbook_structure(raw, _review_sparse=True)


def test_vicenza_bounded_review_refuses_text_or_rows_after_expected_extent():
    import pytest
    from white_list_archive.acquisition.new_authority_archive_probe import (
        _vicenza_applicant_bounded_profile,
    )

    for tail in (b'<row r="1048576">notes</row>',
                 b'<row r="1048576"/><row r="89"/>',
                 b'<row r="89"/><row r="1048576"/>'):
        with pytest.raises(ValueError, match="layout unresolved"):
            _vicenza_applicant_bounded_profile(_vicenza_bounded_sample(tail))


def test_dec10_exact_push_gate():
    from white_list_archive.acquisition import dec10_candidate_readback as qa
    revision = "a" * 40
    event = {"ref": "refs/heads/main", "after": revision,
             "repository": {"full_name": qa.REPOSITORY},
             "head_commit": {"id": revision, "message": qa.MARKER + "\n\nReview only."}}
    assert qa.selected_push(event, github_sha=revision, checkout_sha=revision)
    assert not qa.selected_push(event, github_sha=revision, checkout_sha="b" * 40)
    assert not qa.selected_push({**event, "ref": "refs/heads/other"},
                                github_sha=revision, checkout_sha=revision)
    assert not qa.selected_push({**event, "head_commit": {"id": revision, "message": "Other " + qa.MARKER}},
                                github_sha=revision, checkout_sha=revision)
    assert not qa.selected_push({**event, "repository": {"full_name": "other/repo"}},
                                github_sha=revision, checkout_sha=revision)


def test_dec10_agrigento_reads_each_exact_original_once_and_fails_closed():
    from hashlib import sha256
    import json
    from white_list_archive.acquisition import dec10_candidate_readback as qa
    html = b'<a href="/a.pdf">Elenco imprese iscritte</a><a href="/b.pdf">Elenco imprese richiedenti</a>'
    docs = (b"private test listed", b"private test applicants")
    digest = lambda raw: sha256(raw).hexdigest()
    landing = (qa.HOST + "/", digest(html), len(html))
    pins = tuple((population, qa.HOST + "/" + filename, digest(raw), len(raw), "2026-12-04")
                 for population, filename, raw in zip(("listed", "applicant"),
                                                     ("a.pdf", "b.pdf"), docs, strict=True))
    blobs = {digest(raw): raw for raw in (html, *docs)}
    calls = []

    class Store:
        def read_digest_verified(self, key):
            calls.append(key)
            return blobs[key]

    def scanner(raw, population, *, authority):
        assert authority == "agrigento"
        return {"physical_rows": 1, "logical_record_census_approved": False}

    report = qa.audit_agrigento(Store(), scanner, landing=landing, pins=pins)
    assert len(calls) == len(set(calls)) == 3
    assert report["attachment_readbacks_verified"] == report["physical_profiles_completed"] == 2
    assert report["landing_diagnostic_completed"]
    assert not report["official_edition_date_approved"] and not report["public_release_eligible"]
    assert "private test" not in json.dumps(report)
    blobs[pins[0][2]] = b"x" * pins[0][3]
    report = qa.audit_agrigento(Store(), scanner, landing=landing, pins=pins)
    assert report["attachment_readbacks_verified"] == report["physical_profiles_completed"] == 1
    assert not report["results"][0]["attachment_readback_verified"]
    assert report["results"][1]["attachment_readback_verified"]


def test_dec10_unselected_no_read_and_independent_failure(monkeypatch):
    from white_list_archive.acquisition import dec10_candidate_readback as qa
    calls = []

    def fail(store):
        calls.append("novara")
        raise ValueError("private diagnostic detail")

    def succeed(store, scanner):
        calls.append("agrigento")
        return {"landing_diagnostic_completed": True, "attachment_readbacks_verified": 2,
                "physical_profiles_completed": 2}

    monkeypatch.setattr(qa, "audit_novara_landings", fail)
    monkeypatch.setattr(qa, "audit_agrigento", succeed)
    monkeypatch.setattr(qa, "selected_from_environment", lambda: False)
    assert qa.run_selected(None, None) == ([], False)
    assert calls == []
    monkeypatch.setattr(qa, "selected_from_environment", lambda: True)
    reports, failed = qa.run_selected(None, None)
    assert failed and calls == ["novara", "agrigento"]
    assert reports[0]["diagnostic_error_type"] == "ValueError"
    assert "private diagnostic detail" not in str(reports)


def test_dec10_replacement_landing_does_not_repeat_attachment_reads(monkeypatch):
    from hashlib import sha256
    from white_list_archive.acquisition import dec10_candidate_readback as qa
    html = b'<div>Elenco imprese iscritte <a href="/a.pdf">file</a></div>'
    digest = sha256(html).hexdigest()
    monkeypatch.setattr(qa, "NOVARA_NEW_LANDING", (qa.HOST + "/", digest, len(html)))
    monkeypatch.setattr(qa.novara, "audit", lambda store: {"attachment_readbacks_verified": 4,
                                                         "context_diagnostic_completed": True})
    calls = []

    class Store:
        def read_digest_verified(self, key):
            calls.append(key)
            return html

    previous, current = qa.audit_novara_landings(Store())
    assert calls == [digest]
    assert current["attachment_readbacks_from_same_batch"] == 4
    assert current["context_diagnostic_completed"]
    assert not current["population_binding_approved"]


def test_dec10_followup_exact_gate_is_separate():
    from white_list_archive.acquisition import dec10_candidate_readback as original
    from white_list_archive.acquisition import dec10_followup_review as qa
    revision = "a" * 40
    event = {"ref": "refs/heads/main", "after": revision,
             "repository": {"full_name": original.REPOSITORY},
             "head_commit": {"id": revision, "message": qa.MARKER}}
    assert original.selected_push(event, github_sha=revision, checkout_sha=revision, marker=qa.MARKER)
    assert not original.selected_push(event, github_sha=revision, checkout_sha=revision)
    assert not original.selected_push(event, github_sha=revision, checkout_sha="b" * 40, marker=qa.MARKER)


def test_dec10_followup_uses_new_novara_pins():
    from white_list_archive.acquisition import dec10_followup_review as qa

    def compare(store, *, pdf_pins, workbook_pins):
        assert {p[1] for p in pdf_pins} == {
            "ebf27fcc5022d7f4128a3240d8248f1605beb5e0a17a583260981a114b760a01",
            "2e851d79af7606dbd15e517425772e8b2be033b660d3137820972d22ad7259dd"}
        assert {p[1] for p in workbook_pins} == {
            "15a8f758981156b42202eb5824fffdfb6e52d2948b642a95942eac68326bc358",
            "252381e2561634ff37d47953b5ffc6c88faff777761bffa8a53bbe3a7b624904"}
        return {"originals_verified": 4, "comparisons_completed": 2}

    report = qa.audit_novara_current(None, compare)
    assert report["comparisons_completed"] == 2
    assert not report["format_equivalence_approved"]
    assert not report["public_release_eligible"]


def test_dec10_followup_docx_counts_and_privacy():
    import pytest
    from io import BytesIO
    from zipfile import ZipFile
    from white_list_archive.acquisition import dec10_followup_review as qa
    import json

    def package(rows):
        xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:tbl>'
        xml += rows + '</w:tbl></w:body></w:document>'
        buf = BytesIO()
        with ZipFile(buf, "w") as archive:
            archive.writestr("word/document.xml", xml)
        return buf.getvalue()

    def row(value):
        return '<w:tr><w:tc><w:p><w:r><w:t>' + value + '</w:t></w:r></w:p></w:tc></w:tr>'

    raw = package(row("Heading") + row("private synthetic name") + row("Heading") + row(""))
    report = qa.docx_table_profile(raw)
    assert report["counts"]["physical_rows"] == 4
    assert report["counts"]["exact_first_row_repetitions"] == 1
    assert report["counts"]["other_nonblank_rows"] == 1
    assert report["counts"]["blank_other_rows"] == 1
    assert "private synthetic name" not in json.dumps(report)
    assert not report["logical_record_census_approved"]
    with pytest.raises(ValueError):
        qa.docx_table_profile(package('<w:tr><w:tc><w:tbl>' + row("nested") + '</w:tbl></w:tc></w:tr>'))


def test_dec10_followup_campobasso_independent_readbacks():
    from hashlib import sha256
    from white_list_archive.acquisition import dec10_followup_review as qa
    import json
    html = b'<a href="/a.xlsx">Elenco imprese iscritte del 23 novembre 2026</a><a href="/b.docx">Elenco imprese richiedenti del 23 novembre 2026</a>'
    docs = (b"private synthetic listed", b"private synthetic applicant")
    digest = lambda raw: sha256(raw).hexdigest()
    landing = (qa.HOST + "/", digest(html), len(html))
    pins = tuple((population, qa.HOST + "/" + filename, digest(raw), len(raw), "2026-11-23")
                 for population, filename, raw in zip(("listed", "applicant"), ("a.xlsx", "b.docx"), docs, strict=True))
    blobs = {digest(raw): raw for raw in (html, *docs)}
    calls = []

    class Store:
        def read_digest_verified(self, key):
            calls.append(key)
            return blobs[key]

    def scanner(raw):
        return {"physical_rows": 1}

    report = qa.audit_campobasso(Store(), scanner, landing=landing, pins=pins, docx_scanner=scanner)
    assert len(calls) == len(set(calls)) == 3
    assert report["attachment_readbacks_verified"] == report["physical_profiles_completed"] == 2
    assert all(r["explicit_candidate_date_label_matches"] == 1 for r in report["results"])
    assert not report["source_edition_approved"]
    assert "private synthetic" not in json.dumps(report)
    blobs[pins[0][2]] = b"x" * pins[0][3]
    report = qa.audit_campobasso(Store(), scanner, landing=landing, pins=pins, docx_scanner=scanner)
    assert report["attachment_readbacks_verified"] == report["physical_profiles_completed"] == 1
    assert report["results"][1]["attachment_readback_verified"]


def test_dec10_followup_independent_failures(monkeypatch):
    from white_list_archive.acquisition import dec10_followup_review as qa
    calls = []

    def fail(store, compare):
        calls.append("novara")
        raise ValueError("private diagnostic detail")

    def succeed(store, scanner):
        calls.append("campobasso")
        return {"landing_diagnostic_completed": True, "attachment_readbacks_verified": 2,
                "physical_profiles_completed": 2}

    monkeypatch.setattr(qa, "audit_novara_current", fail)
    monkeypatch.setattr(qa, "audit_campobasso", succeed)
    monkeypatch.setattr(qa, "selected_from_environment", lambda **kw: False)
    assert qa.run_selected(None, None, None) == ([], False)
    assert not calls
    monkeypatch.setattr(qa, "selected_from_environment", lambda **kw: True)
    reports, failed = qa.run_selected(None, None, None)
    assert failed and calls == ["novara", "campobasso"]
    assert reports[0]["diagnostic_error_type"] == "ValueError"
    assert "private diagnostic detail" not in str(reports)


def test_campobasso_listed_followup_reports_strict_and_sparse_separately():
    from white_list_archive.acquisition import dec10_followup_review as qa
    from white_list_archive.acquisition.new_authority_archive_probe import (
        SAFE_STRUCTURE_ERROR_CODES, workbook_coordinate_diagnostic,
    )
    from zipfile import ZipFile
    import re
    book = Workbook()
    ws = book.active
    ws.title = "PRIVATE SHEET"
    ws.append(["denominazione", "codice fiscale", "sede legale"])
    ws.append(["PRIVATE NAME", "12345678901", "PRIVATE ADDRESS"])
    original = BytesIO()
    book.save(original)
    book.close()
    out = BytesIO()
    with ZipFile(BytesIO(original.getvalue())) as source, ZipFile(out, "w") as target:
        for item in source.infolist():
            content = source.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                content, substitutions = re.subn(
                    rb'<dimension ref="[^"]+"\s*/>', b'<dimension ref="A1:AMJ2"/>', content)
                assert substitutions == 1
            target.writestr(item, content)
    raw = out.getvalue()
    pin = ("listed", "unused", sha256(raw).hexdigest(), len(raw), "2026-11-23")

    class Store:
        def read_digest_verified(self, key):
            assert key == pin[2]
            return raw

    result = qa.audit_campobasso_workbook(
        Store(), workbook_structure, workbook_coordinate_diagnostic, SAFE_STRUCTURE_ERROR_CODES, pin=pin)
    assert result["archive_readback_verified"] and result["diagnostic_completed"]
    assert not result["strict_structure_passed"]
    assert result["strict_review_code"] == "declared_dimensions_out_of_bounds"
    assert result["redacted_sparse_shape_review"]["worksheets"][0]["physical_rows"] == 2
    assert not result["public_release_eligible"] and not result["privacy_approved"]
    for secret in ("PRIVATE SHEET", "PRIVATE NAME", "12345678901", "PRIVATE ADDRESS"):
        assert secret not in json.dumps(result)


def test_campobasso_listed_followup_never_logs_unknown_errors_or_reads_on_other_push(monkeypatch):
    from white_list_archive.acquisition import dec10_followup_review as qa
    raw = b"synthetic"
    pin = ("listed", "unused", sha256(raw).hexdigest(), len(raw), "2026-11-23")

    def unexpected_stage(*args, **kwargs):
        raise AssertionError("This stage must not execute")

    class Store:
        def read_digest_verified(self, key):
            return raw

    def unexpected_error(_):
        raise ValueError("PRIVATE SOURCE DETAIL")

    result = qa.audit_campobasso_workbook(Store(), unexpected_error, unexpected_stage, {}, pin=pin)
    assert result["strict_review_code"] == "unclassified_library_failure"
    assert not result["diagnostic_completed"] and "PRIVATE SOURCE DETAIL" not in repr(result)
    monkeypatch.setattr(qa, "selected_from_environment", lambda *, marker: marker == qa.MARKER)
    assert qa.run_selected_campobasso_workbook(None, unexpected_stage, unexpected_stage, {}) == (None, False)
