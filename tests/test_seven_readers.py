"""Frozen count contracts and synthetic examples only. Never read an original."""
from collections import Counter
from datetime import date
import hashlib
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import openpyxl
import pytest

from test_venezia_intake import _pdf


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(Path('scripts').resolve()))
    import seven_readers
    return seven_readers


def _source(review, key):
    from edition_pipeline import OBSERVATION_BASIS
    baseline = json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']
    pins = json.loads(Path('data/source_registry/reviewed_capture_bindings.json').read_bytes())['bindings']
    old, = [v for v in baseline if v['source_key'] == key]
    binding, = [v for v in pins if v['source_key'] == key]
    pin = review.PINS[key]
    margin = key == 'foggia-applicants'
    basis = 'Explicit date in the margin of the reviewed attachment.' if margin else OBSERVATION_BASIS
    return dict(old, reference_date=pin.observed, last_source_update_basis=basis,
                resource_url=binding['url'], source_page_url=binding['landing_url'],
                last_source_update=pin.observed if margin else None, sha256=pin.sha256)


def test_closed_seven_pairs_and_physical_denominators(review):
    assert set(review.PINS) == {owner + '-' + role for owner in
        ('catanzaro', 'cuneo', 'foggia', 'genova', 'messina', 'prato', 'siracusa')
        for role in ('applicants', 'listed')}
    assert len({p.sha256 for p in review.PINS.values()}) == 14
    assert sum(len(p.rows_per_page) for p in review.PINS.values()) == 604
    assert sum(sum(p.rows_per_page) for p in review.PINS.values()) == 6266
    for key, pin in review.PINS.items():
        assert sum(pin.widths.values()) == sum(pin.rows_per_page)
        assert bool(pin.rows_per_page) == (not key.startswith('prato-'))
        source = _source(review, key)
        assert review.matches(source)
        assert not review.matches(dict(source, sha256='0'*64))
        with pytest.raises(ValueError):
            review.measure(source, b'unbound')


def _bind(monkeypatch, review, key, raw):
    source = _source(review, key)
    sha = hashlib.sha256(raw).hexdigest()
    pin = review.PINS[key]._replace(sha256=sha, size=len(raw), rows_per_page=(2,), widths={6: 2})
    monkeypatch.setitem(review.PINS, key, pin)
    binding = dict(sha256=sha, byte_size=len(raw), authority_key=source['authority_key'],
                   source_key=key, population_scope=source['population_scope'],
                   landing_url=source['source_page_url'], url=source['resource_url'])
    original = Path.read_bytes
    monkeypatch.setattr(Path, 'read_bytes', lambda p: json.dumps(dict(bindings=[binding])).encode()
                        if p.name == 'reviewed_capture_bindings.json' else original(p))
    return dict(source, sha256=sha)


@pytest.mark.parametrize('key', ['foggia-applicants', 'foggia-listed'])
def test_margin_never_transfers_and_immutable_contract(review, monkeypatch, key):
    source = _bind(monkeypatch, review, key, b'synthetic')
    assert review._require_binding(source, b'synthetic') == review.PINS[key]
    for field in ('source_key', 'authority_key', 'register_key', 'population_scope', 'parser',
                  'reference_date', 'last_source_update', 'last_source_update_basis', 'resource_url',
                  'source_page_url', 'sha256', 'approval_mode', 'resources'):
        with pytest.raises(ValueError):
            review._require_binding(dict(source, **{field: 'different'}), b'synthetic')
    with pytest.raises(ValueError):
        review._require_binding(source, b'Synthetic')


def test_two_pass_pdf_geometry_and_privacy(review, monkeypatch):
    second = SimpleNamespace(_poppler=lambda _: [dict(width=840, height=580)], _words=lambda _: words)
    monkeypatch.setitem(sys.modules, 'paired_pdf_review', second)
    header = ('Ragione Sociale', 'Sede Legale', 'Altra', 'Codice fiscale', 'Sezioni', 'Data presentazione')
    row = ('CONFIDENZIALE', 'LUOGO', '', '00000000001', 'III', '31.02.2026')
    raw = _pdf('applicant', header=header, rows=[row])
    source = _bind(monkeypatch, review, 'siracusa-applicants', raw)
    words = [dict(x0=12 + i*100, x1=40 + i*100, text=value, top=60 + j*25)
             for j, cells in enumerate((header, row)) for i, value in enumerate(cells) if value]
    result = review.measure(source, raw)
    assert result['diagnostics']['agree_all_cells'] == result['grid_rows'] == 2
    assert result['diagnostics']['header_and_row_agree'] == 1
    assert result['structure'] == {'header_anchor': 1, 'under_header': 1}
    assert result['diagnostics']['application_review'] == result['diagnostics']['identifier_failed'] == 1
    assert result['qualified'] is result['distribution'] is False
    assert result['edition'] is None
    assert result.pop('diagnostic_sha256') == review.digest(result)
    assert not any(token in json.dumps(result) for token in ('LUOGO', 'CONFIDENZIALE', '00000000001', '31.02.2026'))
    words[-1]['top'] = 999
    assert review.measure(source, raw)['diagnostics']['cell_disagreement'] == 1
    pin = review.PINS[source['source_key']]
    for drift in (dict(rows_per_page=(1, 1)), dict(rows_per_page=(3,)), dict(widths={7: 2})):
        monkeypatch.setitem(review.PINS, source['source_key'], pin._replace(**drift))
        with pytest.raises(ValueError, match='Private geometry unavailable'):
            review.measure(source, raw)
    monkeypatch.setitem(review.PINS, source['source_key'], pin)
    for secondary in ([], [dict(width=580, height=840)]):
        monkeypatch.setattr(second, '_poppler', lambda _: secondary)
        with pytest.raises(ValueError, match='Private geometry unavailable'):
            review.measure(source, raw)


def test_changed_width_and_duplicate_header_never_shift_by_ordinal(review):
    cells = ['', 'Ragione Sociale', 'Sede Legale', '', 'Partita IVA',
             'Data iscrizione', 'Data scadenza', 'Stato', '']
    assert review._columns(cells, 'foggia', 'listed') == dict(name=1, office=2, identifier=4,
                                                              listing=5, expiry=6)
    assert review._columns(cells, 'foggia', 'applicant') is None
    cells[3] = 'Codice fiscale'
    assert review._columns(cells, 'foggia', 'listed') is None


def test_messina_external_date_must_intersect_this_row(review):
    words = [dict(x0=x, top=y, bottom=y+3, text='18/12/2026') for x, y in ((541, 3), (540, 15), (50, 3))]
    assert review._outside_dates(words, (0, 0, 540, 10)) == ['18/12/2026']
    assert review._outside_dates(words, (0, 0, 550, 10)) == []


def test_messina_overlapping_grid_bands_do_not_establish_a_unique_date(review):
    from test_messina_archive_preflight import Page, Table, check
    table = Table([check._APPLICANT_HEADER] + [['PRIVATE', 'LUOGO', '', '', 'III']] * 2)
    for row in table.rows:
        row.cells = [row.bbox] * 5
    table.rows[2].bbox = (50, 10, 539, 30)
    words = [dict(x0=552, x1=578, top=13, bottom=17, text='18/12/2026')]
    counts = Counter()
    review._grid(Page([table], words), words, 'messina', 'applicant', counts, Counter(), Counter(), {})
    assert counts['matching_row_band_date_valid'] == 2
    assert counts['date_tokens'] == counts['date_tokens_in_ambiguous_bands'] == 1
    assert counts['rows_with_exactly_one_date_token'] == 0
    assert 'PRIVATE' not in json.dumps(counts)


def test_cuneo_uses_visible_anchors_and_sector_bands(review):
    words = [dict(x0=5, x1=25, top=10, text='Ragione Sociale Sede legale Codice fiscale'),
             dict(x0=600, x1=620, top=30, text='18/12/2026')]
    counts = Counter()
    review._positioned(words, [words[0], dict(words[1], top=60)], 'listed', counts)
    assert counts['shared_anchor_bands'] == counts['sector_date_band'] == 1
    assert counts['shared_sector_dates'] == 0
    counts.clear()
    review._positioned(words, words, 'applicant', counts)
    assert not counts['identity_anchors'] and not counts['sector_date_band']


def test_prato_formula_and_extra_columns_stay_out_of_identity_slots(review):
    wb = openpyxl.Workbook()
    sheet = wb.active
    sheet.title = 'SEZ. I'
    sheet['A4'] = 'SEZIONE I - TEST'
    sheet.append(review.prato_sources._LISTED_HEADER)
    row = ['CONFIDENZIALE', 'LUOGO', '', '00000000001', date(2026, 12, 12), '12/12/2027', '']
    sheet.append(row)
    sheet.append(row + ['extra'])
    sheet.append(['=A6'] + row[1:])
    stream = io.BytesIO()
    wb.save(stream)
    result = review._workbook(stream.getvalue())
    assert result['rows_per_sheet'] == [8] and result['structure']['review_other'] == 2
    assert result['diagnostics']['formula_rows'] == result['diagnostics']['identity_slots'] == 1
    assert result['diagnostics']['sheet_set_drift'] == result['diagnostics']['rows_extra_values'] == 1
    assert 'CONFIDENZIALE' not in json.dumps(result)


def test_prato_doc_reports_only_logical_slots_and_unassigned_tail(review, monkeypatch):
    tokens = [*review.prato_sources._APPLICANT_HEADER, '', 'CONFIDENZIALE', 'LUOGO', '', '00000000001',
              'III', '15/12/2026', '', '', 'truncated']
    monkeypatch.setattr(review.prato_sources, '_antiword_paragraphs', lambda _: ['header', '|'.join(tokens)])
    results = review._document(b'fixture')
    assert results['unit'] == 'pipe_token'
    assert results['diagnostics']['seven_token_groups'] == results['diagnostics']['unassigned_tokens'] == 1
    assert 'CONFIDENZIALE' not in json.dumps(results)
    tokens[1] = 'Different'
    assert review._document(b'fixture')['diagnostics']['header_drift'] == 1


def test_reviewed_successors_dispatches_only_the_frozen_documents(review, monkeypatch):
    import reviewed_successors
    token = object()
    monkeypatch.setattr(review, 'measure', lambda source, raw: token)
    for key in review.PINS:
        source = _source(review, key)
        assert reviewed_successors.layout(source, b'synthetic') is token
        assert reviewed_successors.layout(dict(source, sha256="0" * 64), b'synthetic') is None
