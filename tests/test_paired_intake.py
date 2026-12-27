from hashlib import sha256
from types import SimpleNamespace
import json

import pytest

from white_list_archive.acquisition import first_edition, paired_intake as paired


def test_only_bound_bytes_for_their_own_population(monkeypatch):
    matched = {'listed': b'one', 'applicant': b'two'}
    monkeypatch.setitem(paired.PAIRS, 'treviso', {
        k: (sha256(v).hexdigest(), len(v)) for k, v in matched.items()})
    calls = []
    monkeypatch.setattr(paired, '_pdf', lambda raw, key, role: calls.append((key, role)))
    for bad in ({'listed': b'one'}, dict(matched, applicant=b'bad'),
                {'listed': b'two', 'applicant': b'one'}):
        with pytest.raises(ValueError):
            paired.inspect_pair(bad, 'treviso')
    assert not calls
    assert set(paired.inspect_pair(matched, 'treviso')) == set(matched)
    assert calls == [('treviso', 'listed'), ('treviso', 'applicant')]


def test_margin_census_excludes_table_values_and_accounts_for_every_position():
    class Page:
        width, height = 600, 800
        def find_tables(self):
            return [SimpleNamespace(bbox=(1, 120, 599, 760), extract=lambda: [
                ['', ''], ['Ragione sociale', 'Codice fiscale'], ['SYNTHETIC', '12345678901'],
                ['SYNTHETIC', 'aggiornato al 02/12/2026'], ['unresolved', None]])]
        def crop(self, box):
            assert box[3] <= 120 or box[1] >= 760
            text = ('Prefettura di Treviso\nElenco delle imprese iscritte' if box[1] == 0
                    else 'Aggiornato al 18/12/2026')
            return SimpleNamespace(extract_text=lambda: text)
        def close(self):
            pass
    grid = paired._grid([Page()], 'treviso', 'listed')
    assert grid['physical_rows'] == 5 and grid['physical_cells'] == 10
    assert all(grid[k] == 1 for k in ('blank_rows', 'header_shape_rows', 'multicell_identifier_shape_rows',
               'single_cell_rows', 'unresolved_multicell_rows', 'authority_margin_pages', 'population_margin_pages',
               'labelled_margin_dates', 'distinct_labelled_dates'))
    assert 'SYNTHETIC' not in str(grid) and '2026' not in str(grid) and '12345678901' not in str(grid)
    with pytest.raises(ValueError):
        paired._grid([], 'teramo', 'listed')


def test_latina_drops_location_and_date_hypotheses_from_other_documents(monkeypatch):
    from white_list_archive.acquisition import rovigo_intake
    seen = dict(physical_rows=17, authority_cue=True, outside_place_date=1, header_footer_dec07=1,
                labelled_document_dates=['2026-12-07'], residual_single=1, extra='private')
    monkeypatch.setattr(rovigo_intake, '_inspect', lambda *args: dict(native=seen, docbook_unresolved=True))
    result = first_edition._population(paired._word(b'opaque', 'listed'))
    assert result == dict(native=dict(physical_rows=17, residual_single=1, labelled_document_dates=[]), docbook_unresolved=True)


def test_reviewed_diagnostic_is_partial_when_tables_are_missing(monkeypatch):
    def inspect(*args):
        return {r: dict(grid=dict(pages=5, tableless_pages=1, multicell_identifier_shape_rows=22,
                                  secret='do not project')) for r in ('listed','applicant')}
    monkeypatch.setattr(paired,'inspect_pair',inspect)
    result = first_edition.inspect(dict(authority_key='treviso'),{},None,{},dict(listed=b'1',applicant=b'2'))
    assert result['state'] == 'partial'
    assert 'secret' not in json.dumps(result) and 'trial' not in json.dumps(result)


def test_treviso_residual_partition_and_date_context_are_diagnostic_only():
    class Page:
        width, height = 600, 800
        def find_tables(self):
            return [SimpleNamespace(bbox=(1, 120, 599, 760), extract=lambda: [
                ["Ragione sociale", "Codice fiscale"],
                ["1", None],
                ["SYNTHETIC", "12345678901"],
                [None, "Data iscrizione"],
                ["other", "private"],
                ["protocollo del 15/12/2026", None],
            ])]
        def crop(self, box):
            text = ("Elenco imprese iscritte\nAggiornamento al 15/12/2026"
                    if box[1] == 0 else "Pubblicazione del 15/12/2026")
            return SimpleNamespace(extract_text=lambda: text)
        def close(self):
            pass

    grid = paired._grid([Page()], "treviso", "listed")
    assert grid["single_cell_rows"] == 3
    assert grid["unresolved_multicell_rows"] == 1
    assert grid["residual_page_number_clue"] == 1
    assert grid["residual_column_or_status_label_clue"] == 1
    assert grid["residual_calendar_shape_clue"] == 1
    assert grid["residual_unclassified"] == 1
    assert grid["residual_position_interior"] == 3
    assert grid["residual_position_trailing"] == 1
    assert grid["above_role_clue"] == 1
    assert grid["above_expected_long_edition_wording"] == 1
    assert grid["below_expected_administrative_or_publication"] == 1
    assert grid["table_header_expected_long_edition_wording"] == 0
    projected = first_edition._population(dict(grid=grid))
    assert projected["grid"]["residual_unclassified"] == 1
    assert projected["grid"]["above_expected_long_edition_wording"] == 1
    assert not any(value in json.dumps(projected) for value in ("SYNTHETIC", "private", "15/12/2026", "12345678901"))


def test_treviso_date_hypotheses_do_not_transfer_across_populations():
    counts = paired.Counter()
    paired._treviso_date_context(counts, "Imprese in attesa di iscrizione\nAggiornato al 19/11/2026",
                                "above", "applicant")
    assert counts["above_role_clue"] == 1
    assert counts["above_expected_long_edition_wording"] == 1
    counts = paired.Counter()
    paired._treviso_date_context(counts, "Imprese iscritte\nAggiornato al 15/12/2026",
                                "above", "applicant")
    assert counts["above_role_conflict"] == 1
    assert counts["above_other_edition_wording"] == 1
    assert counts["above_expected_long_edition_wording"] == 0
    assert paired._treviso_residual_class(["2", None], 1) == "unclassified"


def test_latina_dated_intersection_deduplicates_and_fails_closed():
    fields = {"name": [0], "identifier": [1], "application_date": [2]}
    def row(pos, name, ident, day, note=""):
        return pos, (name, ident, day, note), fields
    good = [row(0, "SYNTHETIC-A", "12345678901", "1/12/2026"),
            row(1, "SYNTHETIC-A", "12345678901", "01-12-2026"),
            row(2, "SYNTHETIC-B", "12345678902", ""),
            row(3, "SYNTHETIC-C", "12345678903", "31/02/2026"),
            row(4, "SYNTHETIC-D", "12345678904", "02/12/2026"),
            row(5, "SYNTHETIC-E", "12345678905", "01/12/2026", "one"),
            row(6, "SYNTHETIC-E", "12345678905", "01/12/2026", "two"),
            row(7, "SYNTHETIC-F", "12345678906", "01/12/2026"),
            row(8, "SYNTHETIC-G", "12345678907", "01/12/2026")]
    other = list(good)
    other[0] = row(0, "SYNTHETIC-A", "12345678901", "01.12.2026")
    other[4] = row(4, "SYNTHETIC-D", "12345678904", "03/12/2026")
    other[7] = row(9, "SYNTHETIC-F", "12345678906", "01/12/2026")
    other[8] = row(8, "SYNTHETIC-G", "12345678907", "01/12/2026", "diff")
    result = paired._dated_word_intersection(good, other, "applicant")
    assert result == {"native_eligible_rows": 7, "docbook_eligible_rows": 7,
        "native_unique_keys": 5, "docbook_unique_keys": 5,
        "native_duplicate_rows": 2, "docbook_duplicate_rows": 2,
        "conflicting_keys": 2, "common_dated_keys": 1,
        "shared_variants": 1, "divergent_variants": 1, "one_reader_variants": 0,
        "same_position_date_disagreements": 1}
    projected = first_edition._population(dict(dated_intersection=dict(result, secret="raw")))
    assert projected == {"dated_intersection": result}
    assert all(v not in json.dumps(projected) for v in ("SYNTHETIC", "12345678901", "2026", "raw"))


def test_latina_dated_intersection_blocks_ambiguous_columns_and_missing_minimum():
    fields = {"name": [0], "address": [1], "listing_date": [2]}
    rows = [(0, ("A|B", "C", "01/12/2026"), fields),
            (1, ("A", "B|C", "01/12/2026"), fields),
            (2, ("D", "", "01/12/2026"), fields),
            (3, ("E", "F", "not a date 01/12/2026"), fields),
            (4, ("G", "H", "01/12/2026"), dict(fields, listing_date=[1, 2]))]
    result = paired._dated_word_intersection(rows, rows, "listed")
    assert result["common_dated_keys"] == 2  # no delimiter-based collision
    assert result["native_eligible_rows"] == result["docbook_eligible_rows"] == 2
    assert paired._dated_word_intersection([], rows, "listed")["common_dated_keys"] == 0
    assert paired._dated_word_intersection(rows, rows, "applicant")["common_dated_keys"] == 0


def test_latina_requires_exact_both_source_bytes_before_two_readers(monkeypatch):
    from white_list_archive.acquisition import rovigo_intake as word
    matched = {'listed': b'one', 'applicant': b'two'}
    monkeypatch.setitem(paired.PAIRS, 'latina', {
        k: (sha256(v).hexdigest(), len(v)) for k, v in matched.items()})
    calls = []
    monkeypatch.setattr(word, '_inspect', lambda *args: calls.append(args) or {})
    for wrong in ({'listed': b'one'}, dict(matched, applicant=b'bad'),
                  {'listed': b'two', 'applicant': b'one'}):
        with pytest.raises(ValueError):
            paired.inspect_pair(wrong, 'latina')
    assert not calls
    assert paired.inspect_pair(matched, 'latina') == {'listed': {}, 'applicant': {}}
    assert [call[:2] for call in calls] == [(b'one', 'listed'), (b'two', 'applicant')]
    assert all(call[2] is paired._dated_word_intersection for call in calls)


def test_latina_diagnostic_only_after_both_existing_readers(monkeypatch):
    from white_list_archive.acquisition import rovigo_intake as word
    rows = [('Ragione sociale', 'Codice fiscale', 'Data richiesta iscrizione'),
            ('SYNTHETIC', '12345678901', '01/12/2026')]
    calls = []
    def reader(raw):
        calls.append(raw)
        return rows, []
    monkeypatch.setattr(word, '_native', reader)
    monkeypatch.setattr(word, '_docbook', reader)
    fields = {'name': [0], 'identifier': [1], 'application_date': [2]}
    monkeypatch.setattr(word, '_reconcile', lambda *args: ({}, [(1, rows[1], fields)], []))
    result = paired._word(b'opaque', 'applicant')
    assert calls == [b'opaque', b'opaque']
    assert result['dated_intersection']['common_dated_keys'] == 1
    assert 'SYNTHETIC' not in json.dumps(result)
    def fail(raw):
        raise ValueError('private')
    monkeypatch.setattr(word, '_docbook', fail)
    result = paired._word(b'opaque', 'applicant')
    assert result['docbook_unresolved'] is True and 'dated_intersection' not in result
    assert 'private' not in json.dumps(result)


def test_latina_conflict_causes_partition_keys_without_recovering_any():
    fields = {"name": [0], "identifier": [1], "listing_date": [2]}
    def item(pos, suffix, detail):
        return pos, ("PRIVATE", "1000000000" + suffix, "01/12/2026", detail), fields
    native = [item(0, "0", "A"), item(1, "0", "B"), item(2, "1", "C"),
              item(3, "2", "D"), item(4, "2", "E")]
    docbook = [item(0, "0", "A"), item(1, "0", "B"), item(2, "1", "changed")]
    result = paired._dated_word_intersection(native, docbook, "listed")
    assert result["conflicting_keys"] == 3
    assert result["common_dated_keys"] == 0
    assert result["shared_variants"] == result["divergent_variants"] == result["one_reader_variants"] == 1
    assert result["same_position_date_disagreements"] == 0
    assert set(result.values()) <= set(range(6))


def test_rovigo_exact_december_pair_compares_flat_text_but_keeps_grid_hold(monkeypatch):
    from white_list_archive.acquisition import rovigo_intake as ri
    pair = {"listed": b"paired listing", "applicant": b"paired requests"}
    pins = {k: (sha256(v).hexdigest(), len(v)) for k, v in pair.items()}
    monkeypatch.setattr(ri, "_DEC21_PINS", pins)
    header = ("Denominazione", "Codice fiscale", "Data presentazione istanza")
    row = ("PRIVATE COMPANY", "12345678901", "01/12/2026")
    xml = b"<book><row><entry>heading</entry></row><para>PRIVATE  COMPANY 12345678901 01/12/2026</para></book>"
    monkeypatch.setattr(ri, "_native", lambda _: ([header, row], []))
    monkeypatch.setattr(ri, "_docbook", lambda _: ri._docbook_rows(xml))
    result = first_edition.inspect({"authority_key": "rovigo"}, {}, None, {}, pair)
    assert result["state"] == "partial"
    assert result["applicant"]["same_geometry"] is False
    assert result["applicant"]["exact_rows_same_position"] == 0
    assert result["applicant"]["docbook"]["candidate_rows"] == 0
    assert result["applicant"]["flat_applicant_text"] == dict(
        native_candidates=1, eligible_rows=1, unique_anchors=1, literal_rows=1,
        overlaps=0, all_text_in_order=True)
    assert "flat_applicant_text" not in result["listed"]
    assert not any(token in json.dumps(result) for token in ("PRIVATE", "12345678901", "2026"))
    changed = dict(pair, listed=b"different")
    assert first_edition.inspect({"authority_key": "rovigo"}, {}, None, {}, changed) == {"state": "unverified"}
    monkeypatch.setattr(ri, "_SUCCESSOR_PINS", pins)
    monkeypatch.setattr(ri, "_DEC21_PINS", {**pins, "applicant": ("a" * 64, 1)})
    assert "flat_applicant_text" not in ri.inspect_pair(pair)["applicant"]


def test_rovigo_flat_text_never_repairs_cell_boundaries_or_deduplicates():
    from white_list_archive.acquisition import rovigo_intake as ri
    fields = {"name": [0], "identifier": [1], "application_date": [2]}
    first = ("PRIVATE", "12345678901", "30/11/2026")
    second = ("OTHER", "12345678902", "01/12/2026")
    left, right = " ".join(first), " ".join(second)
    rows = [(0, first, fields), (1, second, fields)]
    compare = ri._flat_applicant_text
    assert compare(rows, [left + " " + right])["all_text_in_order"]
    for paragraphs in ([right, left], [left, right, right], [left, "OTHER", "12345678902 01/12/2026"],
                       [left, right.replace("OTHER", "OTHER2")], [left, right.replace("01/", "02/")], []):
        assert not compare(rows, paragraphs)["all_text_in_order"]
    assert compare(rows, [left, right, right])["unique_anchors"] == 1
    assert compare(rows, [left, right, "(12345678902)"])["unique_anchors"] == 1
    assert compare(rows + [rows[1]], [left, right])["unique_anchors"] == 1
    bad = ("PRIVATE", "12345678901", "31/11/2026")
    assert compare([(0, bad, fields)], [" ".join(bad)])["eligible_rows"] == 0
    clash = [(0, first, dict(fields, application_date=[1, 2]))]
    assert compare(clash, [left])["eligible_rows"] == 0
    overlapping = [(0, first + ("OTHER",), fields), (1, second, fields)]
    overlap = compare(overlapping, [left + " " + right])
    assert overlap["overlaps"] == 1 and not overlap["all_text_in_order"]
    report = first_edition._population({"flat_applicant_text": dict(overlap, raw="PRIVATE")})
    assert report == {"flat_applicant_text": overlap}
