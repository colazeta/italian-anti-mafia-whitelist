"""Public series evidence and counts must agree across both national exports."""
import csv
import io
import json
from pathlib import Path

import pytest

from white_list_archive.publishing import presences


PUBLICATION = Path(__file__).resolve().parents[1] / 'data/publication'


def _read(name):
    return json.loads((PUBLICATION / name).read_bytes())


def test_national_exports_share_the_selected_source_and_population():
    files = presences.exports(PUBLICATION)
    data = json.loads(files['presenze.json'])
    flat = list(csv.DictReader(io.StringIO(files['presenze.csv'].decode())))
    assert len(flat) == len(data['series'])
    assert len({r['source_key'] for r in flat}) == len(flat)
    assert sum(int(r['presences']) for r in flat) == data['total']
    assert len({r['authority_key'] for r in flat}) == data['authorities']
    assert data['latest'] == max(r['reference_date'] for r in flat if r['date_basis'] == 'source_reference')

    selected = {s['source_key']: s for s in _read('multi_prefecture_pilot.json')['sources']}
    for stem in (*presences.SELECTION, *presences.PARTIAL):
        trial = _read('archive_trials/' + stem + '.json')
        selected.update({s['source_key']: s for s in trial['config']['sources']})
    for row, exported in zip(data['series'], flat, strict=True):
        assert exported == {'coverage': 'national', **{k: str(v) for k, v in row.items()}}
        assert set(row) <= {*presences.FIELDS, 'coverage', 'source_url', 'sha256', 'digest_basis', 'date_basis'}
        assert row['date_basis'] in {'observation', 'source_reference'}
        if row['authority_key'] == 'savona':
            from white_list_archive.publishing.documentary_depth import savona_source
            assert row == savona_source(row['source_key'])
            selected.pop(row['source_key'])
            continue
        if row['authority_key'] == 'oristano':
            from white_list_archive.publishing.documentary_depth import oristano_source
            assert row == oristano_source(row['source_key'])
            selected.pop(row['source_key'])
            continue
        if row['authority_key'] == 'venezia':
            from white_list_archive.publishing.documentary_depth import venezia_source
            assert row == venezia_source(row['source_key'])
            selected.pop(row['source_key'])
            continue
        if row.get('coverage') == 'documentary_only':
            assert row['date_basis'] == 'observation'
            if row['authority_key'] == 'varese':
                assert row['digest_basis'] == 'semantic'
                assert row['sha256'] == '887fc1b34da457f43db23409250e9e3c4e228e5e3065435eac119b572886a2b0'
            elif row['authority_key'] == 'salerno' or row['source_key'] == 'ragusa-listed-observed-20261226':
                assert row['digest_basis'] == 'bundle'
            else:
                assert row['digest_basis'] == 'raw'
            continue
        source = selected.pop(row['source_key'])
        assert row['reference_date'] == source['reference_date']
        assert row['source_url'] == source['source_page_url']
        if source.get('approval_mode') == 'semantic_sha256':
            assert row['digest_basis'] == 'semantic'
            assert row['sha256'] == source['semantic_sha256']
        elif 'resources' in source:
            assert row['digest_basis'] == 'bundle'
            assert 'bundle:' + row['sha256'] == source['sha256']
        else:
            assert row['digest_basis'] == 'raw'
            assert row['sha256'] == source['sha256']
    assert not selected


def test_observation_date_does_not_become_a_successor_rule():
    source = dict(source_key='lodi-listed', reference_date='2026-09-27',
                  source_page_url='https://prefettura.interno.gov.it/it/prefetture/lodi/white-list',
                  sha256='a'*64, notes='not public', resource_url='not a stable landing page')
    assert presences._provenance(source) == dict(
        source_url=source['source_page_url'], date_basis='observation', digest_basis='raw', sha256='a'*64)
    assert presences._provenance(dict(source, reference_date='2027-01-10'))['date_basis'] == 'source_reference'


def test_invalid_approval_keys_never_fall_back_to_raw_hashes():
    source = dict(source_key='example', reference_date='2026-09-10', source_page_url='unused',
                  sha256='a'*64)
    with pytest.raises(ValueError, match='Invalid source digest'):
        presences._provenance(dict(source, approval_mode='semantic_sha256'))
    with pytest.raises(ValueError, match='Source bundle mismatch'):
        presences._provenance(dict(source, resources={'I': {'sha256': 'b'*64}}))
    with pytest.raises(ValueError, match='Unknown approval mode'):
        presences._provenance(dict(source, approval_mode='unverified'))


@pytest.mark.parametrize('bad_url', [
    'https://prefettura.interno.gov.it@elsewhere.example/it/prefetture/como/white-list',
    'https://prefettura.interno.gov.it/it/prefetture/lucca/white-list',
    'https://prefettura.interno.gov.it/it/prefetture/como/white-list?token=private',
    'https://prefettura.interno.gov.it/it/prefetture/como/../lucca/white-list',
])
def test_wrong_or_unsafe_public_source_stops_export(bad_url):
    data = json.loads(presences.exports(PUBLICATION)['presenze.json'])
    row = next(r for r in data['series'] if r['source_key'] == 'como-listed')
    row['source_url'] = bad_url
    with pytest.raises(ValueError, match='Unexpected public source URL'):
        presences._check_selection(data)


def test_duplicate_mixed_projections_and_miscalculated_totals_stop_export():
    data = json.loads(presences.exports(PUBLICATION)['presenze.json'])
    data['series'].append(data['series'][0])
    with pytest.raises(ValueError, match='Duplicate national series'):
        presences._check_selection(data)
    data['series'].pop()
    data['total'] += 1
    with pytest.raises(ValueError, match='National totals mismatch'):
        presences._check_selection(data)


def test_pordenone_remove_headers_only_for_reviewed_bundle():
    from white_list_archive.publishing.structural_rows import SOURCE, DAY, BUNDLE, excluded, adjust_selection
    series = dict(source_key=SOURCE, reference_date=DAY, sha256=BUNDLE, presences=401)
    data = dict(series=[series], total=401)
    adjust_selection(data)
    assert data["total"] == series["presences"] == 399
    with pytest.raises(ValueError):
        adjust_selection(data)
    row = dict(source_key=SOURCE, reference_date=DAY, capture_sha256="bundle:"+BUNDLE,
               source_row_ordinal=139, name="Ragione Sociale", identifiers=[],
               source_fields=dict(physical_locators=["V:p1:r2"],
                                  listing_date_raw_variants=["Data di iscrizione"],
                                  expiry_date_raw_variants=["Data scadenza iscrizione"]))
    assert excluded(row)
    assert not excluded(dict(row,reference_date="2026-12-01"))
    with pytest.raises(ValueError):
        excluded(dict(row,name="ALFA SRL"))
    assert not excluded(dict(row,source_row_ordinal=138))
