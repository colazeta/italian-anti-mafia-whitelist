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
