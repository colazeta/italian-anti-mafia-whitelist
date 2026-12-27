from xml.etree import ElementTree as ET

from white_list_archive.acquisition import oristano_section_crosscheck as o

_HEADER = {2: "Ragione sociale", 4: "Partita Iva"}


def test_only_exact_name_and_explicitly_headed_peer_identifiers_can_corroborate():
    first = [_HEADER, {2: "Same", 4: "two tokens"}, {2: "Other", 4: "00001234567"}]
    second = [_HEADER, {2: "Other", 4: "00001234567"}, {2: "Multiple", 4: "00001234567"},
              {2: "Multiple", 4: "00001234568"}]
    exception = [{2: "Same", 4: "two tokens"}, {2: "Other", 4: "CF 00001234567 other"},
                 {2: "Multiple", 4: "00001234567 / 00001234568"},
                 {2: "Same", 4: "never matched"}, {2: "other", 4: "CF 00001234567"},
                 {4: "unknown"}, {2: "Other", 4: "00001234567"},
                 {2: "Normal", 4: "00001234567"}]
    finding, info = o.compare_sheets([first, exception, second])
    assert finding == "documentary_comparison_only"
    assert info["exception_literal_rows"] == 8
    assert info["exception_rows_without_plain_name"] == 1
    assert info["residual_rows"] == 6
    assert info["residual_rows_eligible_for_literal_comparison"] == 5
    assert info["residual_exact_labelled_peer_cell_rows"] == 1
    assert info["residual_name_only_labelled_peer_rows"] == 3
    assert info["residual_single_peer_literal_and_token_rows"] == 1
    assert info["residual_conflicting_peer_token_rows"] == 1
    assert "00001234567" not in repr(info) and "Same" not in repr(info)


def test_disagreement_between_peer_headers_fails_closed():
    status, info = o.compare_sheets([[_HEADER], [{2: "Fixture"}],
                                     [{2: "Ragione sociale", 3: "Codice fiscale"}]])
    assert status == "insufficient_consistent_peer_headers"
    assert info["peer_layout_variants"] == 2 and info["residual_rows"] == 0


def test_literal_reader_does_not_infer_values_from_formulas_spans_or_covered_cells():
    xml = ET.fromstring(f"""
      <table:table xmlns:table="{o.TABLE[1:-1]}" xmlns:text="{o.TEXT[1:-1]}">
        <table:table-row>
          <table:table-cell><text:p>value 1</text:p></table:table-cell>
          <table:table-cell table:number-columns-spanned="2"><text:p>merged</text:p></table:table-cell>
          <table:covered-table-cell><text:p>covered</text:p></table:covered-table-cell>
          <table:table-cell table:formula="cached"><text:p>cached</text:p></table:table-cell>
          <table:table-cell><text:p>value 5</text:p></table:table-cell>
        </table:table-row>
        <table:table-row>
          <table:table-cell table:number-columns-spanned="2"><text:p>merged only</text:p></table:table-cell>
          <table:covered-table-cell/>
        </table:table-row>
        <table:table-row table:number-rows-repeated="1000"><table:table-cell/></table:table-row>
      </table:table>""")
    assert o._literal_rows(xml) == [{1: "value 1", 5: "value 5"}, {}]



def test_small_or_wrongly_shaped_scope_cannot_return_zero_matches_as_a_complete_check():
    a = [_HEADER, {2: "Fixture", 4: "00001234567"}]
    exception = [{2: "Fixture", 4: "CF 00001234567"}]
    status, info = o.compare_sheets([a, exception, a], expected_layout=(2, 0, 2))
    assert status == "exception_population_unreconciled"
    assert info["exception_literal_rows"] == 1
    assert info["residual_rows_eligible_for_literal_comparison"] == 0
    status, info = o.compare_sheets([a, exception, a], expected_layout=(1, 0, 1))
    assert status == "documentary_comparison_only"
    assert info["residual_single_peer_literal_and_token_rows"] == 1


def test_slot_treatment_keeps_unqualified_identity_unresolved_and_does_not_exclude_merge_by_shape():
    a = [_HEADER, {2: "Fixture", 4: "ambiguous token pair"}]
    exception = [{2: "Fixture", 4: "ambiguous token pair"}, {}, {}, {2: "Other", 4: "00001234567"}]
    finding, info = o.compare_sheets(
        [a, exception, a], expected_layout=(4, 1, 3),
        section_spans=[None, (2, 4), (2, 3), None],
    )
    assert finding == "documentary_comparison_only"
    assert info["slot_treatment"] == {
        "rule": o.SLOT_TREATMENT, "ordinary_identity_shape_unreviewed": 1,
        "retain_as_identifier_unresolved": 1, "explicit_merged_section_non_record": 1,
        "retain_as_unclassified_slot": 1,
    }
    assert info["residual_exact_labelled_peer_cell_rows"] == 1
    assert "Fixture" not in repr(info) and "ambiguous token pair" not in repr(info)


def test_merge_as_header_requires_single_plain_section_code_and_no_second_payload():
    xml = ET.fromstring(f"""
      <table:table xmlns:table="{o.TABLE[1:-1]}" xmlns:text="{o.TEXT[1:-1]}">
        <table:table-row>
          <table:table-cell/>
          <table:table-cell table:number-columns-spanned="3"><text:p>Sezione IV</text:p></table:table-cell>
          <table:covered-table-cell table:number-columns-repeated="2"/>
        </table:table-row>
        <table:table-row>
          <table:table-cell table:number-columns-spanned="4"><text:p>Sezione II Fixture SA</text:p></table:table-cell>
          <table:covered-table-cell table:number-columns-repeated="3"/>
        </table:table-row>
        <table:table-row>
          <table:table-cell table:number-columns-spanned="4"><text:p>Sezione II</text:p></table:table-cell>
          <table:covered-table-cell><text:p>other literal</text:p></table:covered-table-cell>
        </table:table-row>
        <table:table-row>
          <table:table-cell table:number-columns-spanned="4" table:formula="cached"><text:p>Sezione II</text:p></table:table-cell>
        </table:table-row>
      </table:table>""")
    spans = []
    assert o._literal_rows(xml, section_spans=spans) == [{}, {}, {}, {}]
    assert spans == [(2, 4), None, None, None]


def test_slot_treatment_does_not_run_on_unreconciled_population():
    a = [_HEADER, {2: "Fixture", 4: "ambiguous"}]
    finding, info = o.compare_sheets([a, [{}], a], expected_layout=(2, 0, 2),
                                    section_spans=[(2, 4)])
    assert finding == "exception_population_unreconciled"
    assert "slot_treatment" not in info


def test_only_independent_peer_titles_before_real_headers_can_exclude_a_slot():
    t = (1, 5, "Elenco delle imprese iscritte – WHITE LIST")
    arbitrary = (1, 5, "MYSTERY-LABEL")
    other_span = (1, 6, t[2])
    peer = [{}, {}, _HEADER, {2: "Private record", 4: "00001234567"}]
    exception = [{}, {}, {}, {2: "Private record", 4: "00001234567"}, {}]
    headings = [[t, arbitrary, None, None], [t, other_span, arbitrary, None, t],
                [t, arbitrary, None, None]]
    finding, info = o.compare_sheets(
        [peer, exception, peer], section_spans=[None] * 5, heading_slots=headings,
        expected_layout=(5, 1, 4),
    )
    assert finding == "documentary_comparison_only"
    r = info["slot_treatment"]
    assert r["peer_confirmed_list_title_non_record"] == 1
    assert r["retain_as_unclassified_slot"] == 3
    assert "WHITE LIST" not in repr(info) and "MYSTERY" not in repr(info) and "Private" not in repr(info)


def test_one_peer_with_two_repetitions_is_not_two_independent_votes():
    t = (1, 5, "Elenco delle imprese iscritte – WHITE LIST")
    peer = [{}, {}, _HEADER]
    _result, info = o.compare_sheets(
        [peer, [{}], peer], section_spans=[None],
        heading_slots=[[t, t, None], [t], [None, None, None]],
    )
    assert info["slot_treatment"]["peer_confirmed_list_title_non_record"] == 0
    assert info["slot_treatment"]["retain_as_unclassified_slot"] == 1
