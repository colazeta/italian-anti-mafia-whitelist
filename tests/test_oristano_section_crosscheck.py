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
