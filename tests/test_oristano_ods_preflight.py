from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest

from white_list_archive.acquisition.oristano_ods_preflight import MIME, audit, profile_ods

SAMPLE = """<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">
<office:body><office:spreadsheet><table:table table:name="private-sheet"><table:table-header-rows>
<table:table-row><table:table-cell><text:p>private-source-value</text:p></table:table-cell></table:table-row>
</table:table-header-rows>
<table:table-row table:number-rows-repeated="2"><table:table-cell table:number-columns-repeated="3"
table:formula="private-formula" office:value="78"/></table:table-row>
<table:table-row table:number-rows-repeated="7"><table:table-cell/></table:table-row>
</table:table></office:spreadsheet></office:body></office:document-content>"""


def ods(xml=SAMPLE, mime=MIME, duplicate=False):
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        archive.writestr("mimetype", mime)
        archive.writestr("content.xml", xml)
        if duplicate:
            with pytest.warns(UserWarning):
                archive.writestr("content.xml", xml)
    return out.getvalue()


def test_physical_slots_are_bounded_and_no_cell_values_leave():
    result = profile_ods(ods())
    assert result == {"sheet_count": 1, "sheet_profiles": [{
        "physical_xml_rows": 3, "expanded_row_slots": 10, "nonempty_row_slots": 3,
        "repeated_nonempty_runs": 1, "max_populated_columns": 3, "formula_slots": 6,
    }]}
    assert "private" not in repr(result)


@pytest.mark.parametrize("pack", [b"not-ods", ods(mime=b"text/plain"), ods(duplicate=True),
                                  ods(xml='<!DOCTYPE root>' + SAMPLE),
                                  ods(xml=SAMPLE.replace('repeated="7"', 'repeated="1048577"')),
                                  ods(xml=SAMPLE.replace('repeated="3"', 'repeated="16385"'))])
def test_bad_structure_refused(pack):
    with pytest.raises(Exception):
        profile_ods(pack)


def test_one_missing_pair_does_not_verify_or_approve_the_other_edition():
    raw = ods()
    pins = {"listed": (sha256(raw).hexdigest(), len(raw)), "applicant": ("0" * 64, len(raw))}
    class Store:
        def read_digest_verified(self, key):
            return raw
    report = audit(Store(), pins)
    assert report["originals_sha_verified"] == report["physical_profiles_completed"] == 1
    assert report["results"][1]["review_status"] == "original_readback_unverified"
    assert report["publication_eligible"] is report["edition_approved"] is report["privacy_approved"] is False


def _labeled_sample(rows):
    from xml.sax.saxutils import escape

    def row(values):
        return "<table:table-row>" + "".join(
            "<table:table-cell><text:p>" + escape(value) + "</text:p></table:table-cell>"
            for value in values
        ) + "</table:table-row>"

    start = SAMPLE.partition("<table:table-header-rows>")[0]
    return ods(start + "".join(row(values) for values in rows) +
               "</table:table></office:spreadsheet></office:body></office:document-content>")


def test_labeled_edition_and_header_are_clues_not_source_rows():
    raw = _labeled_sample([
        ["Elenco imprese iscritte aggiornato al 24/11/2026"],
        ["Denominazione", "Codice fiscale", "Settore"],
        ["PRIVATE-RECORD", "PRIVATE-ID", "Elenco imprese iscritte aggiornato al 22/11/2026"],
    ])
    report = profile_ods(raw, population="listed")
    assert report["sheet_profiles"][0]["leading_clues"] == {
        "expected_population_title_found": True,
        "other_population_title_found": False,
        "candidate_edition_date_qualified_in_title": True,
        "different_edition_date_qualified_in_title": False,
        "identity_header_row_found": True,
        "nonempty_slots_before_identity_header": 1,
    }
    assert "PRIVATE" not in repr(report)


def test_wrong_population_and_date_unqualified_or_impossible_are_not_exact():
    raw = _labeled_sample([
        ["Elenco imprese iscritte aggiornato al 30/11/2026"],
        ["Elenco richiedenti iscrizione 30/11/2026"],
        ["Elenco richiedenti iscrizione aggiornato al 31/11/2026"],
        ["Elenco richiedenti iscrizione aggiornato al 2026-11-29"],
    ])
    clues = profile_ods(raw, population="applicant")["sheet_profiles"][0]["leading_clues"]
    assert clues["expected_population_title_found"] and clues["other_population_title_found"]
    assert clues["different_edition_date_qualified_in_title"]
    assert not clues["candidate_edition_date_qualified_in_title"]
    assert not clues["identity_header_row_found"]
    assert clues["nonempty_slots_before_identity_header"] is None


def test_late_rows_do_not_supply_leading_clues():
    raw = _labeled_sample([["unrecognized"]] * 12 + [
        ["Elenco richiedenti iscrizione aggiornato al 30.11.2026"],
        ["Ragione sociale", "Partita IVA"],
    ])
    clues = profile_ods(raw, population="applicant")["sheet_profiles"][0]["leading_clues"]
    assert not any(clues.values())


def _two_sheets(second_rows):
    header = SAMPLE.partition("<table:table-header-rows>")[0]
    with ZipFile(BytesIO(_labeled_sample(second_rows))) as bundle:
        second = bundle.read("content.xml").decode().split("<office:spreadsheet>", 1)[1]
    return ods(header + "</table:table>" + second)


def test_second_listed_sheet_reports_continuation_clues_without_cell_values():
    seven = ["private company", "private ID", "x", "y", "z", "w"]
    raw = _two_sheets([["59381", *seven], ["59382", *seven], ["legend"],
                       ["59383", *seven]])
    report = profile_ods(raw, population="listed")
    first, second = report["sheet_profiles"]
    assert "bounded_layout_diagnostic" not in first
    assert second["bounded_layout_diagnostic"] == {
        "nonempty_slots_examined": 4,
        "covers_all_nonempty_slots": True,
        "seven_populated_slots_rows": 3,
        "literal_first_column_integer_rows": 3,
        "consecutive_integer_steps": 1,
        "nonempty_slots_before_exact_header": None,
    }
    assert "private" not in repr(report)
    assert "59381" not in repr(report)
    assert "bounded_layout_diagnostic" not in profile_ods(
        raw, population="applicant")["sheet_profiles"][1]


def test_bounded_layout_finds_later_exact_header_without_relabeling_title_clues():
    raw = _two_sheets([["unrecognized"]] * 13 + [
        ["Denominazione", "Codice fiscale"], *([["other"]] * 84)
    ])
    report = profile_ods(raw, population="listed")["sheet_profiles"][1]
    assert not report["leading_clues"]["identity_header_row_found"]
    diag = report["bounded_layout_diagnostic"]
    assert diag["nonempty_slots_before_exact_header"] == 13
    assert diag["nonempty_slots_examined"] == 96
    assert not diag["covers_all_nonempty_slots"]


def _sheets(*row_groups):
    opening = SAMPLE.partition("<table:table-header-rows>")[0]
    opening = opening.split("<table:table ", 1)[0]
    body = []
    for group in row_groups:
        with ZipFile(BytesIO(_labeled_sample(group))) as bundle:
            document = bundle.read("content.xml").decode()
        body.append(document.split("<office:spreadsheet>", 1)[1].split("</office:spreadsheet>", 1)[0])
    return ods(opening + "".join(body) + "</office:spreadsheet></office:body></office:document-content>")


def test_second_sheet_compares_literal_identity_shapes_only_with_peer_consensus():
    reference = [["Ordinale", "Denominazione", "Partita IVA"]]
    candidate = [
        ["metadata", "Private firm", "00000000001"],
        ["metadata", "Private firm incomplete", "0000000002"],
        ["00000000003", "Private firm moved", ""],
        ["", "", "RSSMRA80A01H501U"],
    ]
    got = profile_ods(_sheets(reference, candidate, reference), population="listed")
    diag = got["sheet_profiles"][1]["peer_identity_layout_diagnostic"]
    assert diag == {
        "peer_sheets_with_unambiguous_identity_columns": 2,
        "peer_identity_column_layout_variants": 1,
        "unanimous_reference_identity_layout": True,
        "single_literal_rows_examined": 4,
        "rows_with_identifier_shape_in_any_literal_cell": 3,
        "rows_with_reference_name_and_identifier_shape": 1,
        "rows_with_reference_name_without_reference_identifier_shape": 2,
        "rows_with_identifier_shape_only_outside_reference_column": 1,
        "reference_identifier_shape_residual_states": {"blank_cell": 1, "short_digits": 1},
        "residual_literal_clue_counts": {},
        "multi_identifier_clue_counts": {},
        "residual_covered_cells_spanned_from_name_column": 0,
    }
    assert not any(token in repr(got) for token in ("Private firm", "00000000001", "RSSMRA80A01H501U"))
    conflict = [["Partita IVA", "Denominazione", "Ordinale"]]
    got = profile_ods(_sheets(reference, candidate, conflict), population="listed")
    diag = got["sheet_profiles"][1]["peer_identity_layout_diagnostic"]
    assert not diag["unanimous_reference_identity_layout"]
    assert diag["peer_identity_column_layout_variants"] == 2
    assert diag["rows_with_reference_name_and_identifier_shape"] == 0
    assert diag["rows_with_identifier_shape_in_any_literal_cell"] == 3
    assert diag["reference_identifier_shape_residual_states"] == {}


def test_second_sheet_residual_representation_never_infers_missing_digits():
    reference = [["Ordinale", "Denominazione", "Partita IVA"]]
    sample = _sheets(reference, [["", "private name A", "token-a"], ["", "private name B", "token-b"],
                                 ["", "private name C", "000 000 000 01"],
                                 ["", "private name D"]], reference)
    with ZipFile(BytesIO(sample)) as bundle:
        doc = bundle.read("content.xml").decode()
    doc = doc.replace("<table:table-cell><text:p>token-a</text:p></table:table-cell>",
                      '<table:table-cell office:value-type="float" office:value="12345678901"/>')
    doc = doc.replace("<table:table-cell><text:p>token-b</text:p></table:table-cell>", "<table:covered-table-cell/>")
    report = profile_ods(ods(doc), population="listed")
    diag = report["sheet_profiles"][1]["peer_identity_layout_diagnostic"]
    assert diag["rows_with_reference_name_without_reference_identifier_shape"] == 4
    assert diag["reference_identifier_shape_residual_states"] == {
        "covered_cell": 1, "typed_value_without_literal": 1, "separated_digits": 1, "missing_column_slot": 1,
    }
    assert not any(token in repr(report) for token in ("12345678901", "private name", "000 000 000 01"))


def test_residual_clues_are_lexical_and_count_only_covered_name_span():
    reference = [["Ordinale", "Denominazione", "Partita IVA"]]
    sample = _sheets(reference, [
        ["", "private cell name", "C.F. 00000000001 / P.IVA 00000000002"],
        ["", "private cell name", "IT00000000003"],  # not a bounded standalone token
        ["", "private cell name", "000 000 000 04"],
        ["", "private spanning name", "covered first"],
        ["", "private unmerged", "covered second"],
        ["", "private cell name", "Sezione VII"],
    ], reference)
    with ZipFile(BytesIO(sample)) as bundle:
        doc = bundle.read("content.xml").decode()
    doc = doc.replace("<table:table-cell><text:p>private spanning name</text:p>",
                      '<table:table-cell table:number-columns-spanned="2"><text:p>private spanning name</text:p>')
    for label in ("first", "second"):
        doc = doc.replace(f"<table:table-cell><text:p>covered {label}</text:p></table:table-cell>",
                          "<table:covered-table-cell/>")
    report = profile_ods(ods(doc), population="listed")
    diag = report["sheet_profiles"][1]["peer_identity_layout_diagnostic"]
    assert diag["residual_covered_cells_spanned_from_name_column"] == 1
    assert diag["residual_literal_clue_counts"] == {
        "contains_multiple_identifier_shaped_tokens": 1,
        "has_eleven_digit_total": 1,
        "other_without_identifier_shaped_token": 1,
        "starts_with_section_label": 1,
    }
    assert not any(token in repr(report) for token in ("00000000001", "000 000 000 04", "private spanning name"))


def test_multi_identifier_probe_distinguishes_distinct_pair_labels_from_repeats_and_bare_tokens():
    reference = [["Ordinale", "Denominazione", "Partita IVA"]]
    sample = _sheets(reference, [
        ["", "private cell name", "C.F. RSSMRA80A01H501U / P.IVA 00000000002"],
        ["", "private cell name", "00000000003 / 00000000004"],
        ["", "private cell name", "C.F. 00000000005, 00000000005"],
        ["", "private cell name", "00000000006 / 00000000006 / 00000000007"],
    ], reference)
    report = profile_ods(sample, population="listed")
    diag = report["sheet_profiles"][1]["peer_identity_layout_diagnostic"]
    assert diag["multi_identifier_clue_counts"] == {
        "both_tokens_have_distinct_explicit_cf_and_vat_labels": 1,
        "distinct_tokens_in_cell": 2,
        "one_numeric_and_one_alphanumeric": 1,
        "repeated_token_in_cell": 2,
        "some_explicit_cf_or_vat_label_without_distinct_pair": 1,
        "three_or_more_tokens": 1,
        "two_numeric": 2,
    }
    assert not any(token in repr(report) for token in ("00000000002", "RSSMRA80A01H501U", "private cell name"))


def test_successor_date_is_independent_of_old_layout():
    raw = _two_sheets([["Elenco imprese iscritte aggiornato al 09/12/2026"],
                       ["Denominazione", "Codice fiscale"], ["PRIVATE", "PRIVATE"]])
    report = profile_ods(raw, population="listed", candidate_date="2026-12-09", legacy_exception=False)
    assert report["sheet_profiles"][1]["leading_clues"]["candidate_edition_date_qualified_in_title"]
    assert not report["sheet_profiles"][1]["leading_clues"]["different_edition_date_qualified_in_title"]
    assert "bounded_layout_diagnostic" not in repr(report)
    assert "peer_identity_layout_diagnostic" not in repr(report)
    assert "PRIVATE" not in repr(report)


def test_successor_requires_exact_revision_and_role_links(monkeypatch):
    from white_list_archive.acquisition import oristano_ods_preflight as module
    from white_list_archive.acquisition import asti_oristano_review as roles
    from white_list_archive.acquisition import auto_transform
    called = []
    def read(*args):
        called.append(args[3])
        return b"page", {"verified": True}
    monkeypatch.setattr(roles, "read_current", read)
    monkeypatch.setattr(roles, "oristano_links", lambda *args: ([], {}))
    monkeypatch.setattr(auto_transform, "persist_operational_report", lambda *args: None)
    assert module.audit_successor({"schema_version": 1}, object(), "0"*40)["report_verified"] is False
    assert not called
    report = module.audit_successor({"schema_version": 1}, object(), module.SUCCESSOR_REVISION)
    assert report["report_verified"] is True
    assert called == ["landing", "landing"]
    assert report["originals_sha_verified"] == report["physical_profiles_completed"] == 0
    assert report["publication_eligible"] is False
