"""Preserved derivative builds use the authenticated directory, never mutable discovery."""
import json

import pytest

from white_list_archive.publishing import public_national_build as build
from white_list_archive.publishing import public_national_registry as registry


DATA = build.SOURCE_REGISTRY
ALIASES = DATA / 'national_index_authority_aliases.csv'


def directory():
    # Deliberately stale publication flags must never drive candidate status.
    aliases = {r['catalog_authority_key']: r['national_index_key'] for r in build._read_rows(ALIASES)}
    rows = []
    for authority in build._read_rows(DATA / 'territorial_authorities.csv'):
        key = authority['authority_key']
        slug = aliases.get(key, key)
        rows.append(dict(authority_key=slug if key in {'la-spezia', 'monza-e-della-brianza'} else key,
                         jurisdiction_name=authority['jurisdiction_name'], national_index_title='White list',
                         official_white_list_urls=[f'https://prefettura.interno.gov.it/it/prefetture/{slug}/fixture'],
                         mapped=True, published=True, last_source_update='2099-12-31'))
        if key == 'bolzano-bozen':
            rows[-1]['official_white_list_urls'].append('https://prefettura.interno.gov.it/de/prefetture/bolzano/fixture')
    return {'meta': {'national_index_url': build.NATIONAL_INDEX_URL, 'authority_count': len(rows)},
            'prefectures': rows}


def test_directory_replays_identity_and_recomputes_publication_fields(tmp_path, monkeypatch):
    def offline(**kwargs):
        pytest.fail('A preserved build tried mutable index discovery')
    monkeypatch.setattr(registry, 'discover_national_index', offline)
    verified, series = build._alias_inputs(DATA/'verified_primary_pages.csv', DATA/'source_series_inventory.csv',
                                           ALIASES, tmp_path)
    config = json.loads((DATA.parent/'publication/multi_prefecture_pilot.json').read_bytes())
    index = registry.build_prefecture_index(build._alias_publication_config(config, ALIASES), verified, series,
                                             entries=build._selected_index_entries(directory(), ALIASES))
    projected = build._canonicalise_prefecture_authority_keys(index, ALIASES)
    rows = {r['authority_key']: r for r in projected['prefectures']}
    assert set(rows) == {a['authority_key'] for a in build._read_rows(DATA/'territorial_authorities.csv')}
    assert {k for k, v in rows.items() if v['mapped']} == {
        a['authority_key'] for a in build._read_rows(DATA/'verified_primary_pages.csv')}
    assert {k for k, v in rows.items() if v['published']} == {s['authority_key'] for s in config['sources']}
    assert len(rows['bolzano-bozen']['official_white_list_urls']) == 2
    assert all(v['last_source_update'] != '2099-12-31' for v in rows.values())


@pytest.mark.parametrize('bad', ['origin', 'missing', 'duplicate', 'unknown', 'empty', 'host', 'swap'])
def test_invalid_pinned_directory_cannot_trigger_live_fallback(bad):
    snapshot = directory()
    rows = snapshot['prefectures']
    if bad == 'origin':
        snapshot['meta']['national_index_url'] = 'https://example.test/'
    elif bad == 'missing':
        rows.pop()
        snapshot['meta']['authority_count'] = len(rows)
    elif bad == 'duplicate':
        rows[1] = rows[0]
    elif bad == 'unknown':
        rows[0]['authority_key'] = 'unknown'
    elif bad == 'empty':
        rows[0]['official_white_list_urls'] = []
    elif bad == 'host':
        rows[0]['official_white_list_urls'] = ['https://example.test/it/prefetture/agrigento/fixture']
    elif bad == 'swap':
        rows[0]['official_white_list_urls'] = rows[1]['official_white_list_urls']
    with pytest.raises(ValueError):
        build._selected_index_entries(snapshot, ALIASES)
