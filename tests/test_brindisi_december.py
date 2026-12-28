import json
from pathlib import Path
import pytest
from white_list_archive.parsers import brindisi_tables as reader, brindisi_december as pinned
from white_list_archive.publishing.frozen_release import configuration_sha256


def test_december_request_and_role_boundaries(tmp_path):
    trial = json.loads(Path('data/publication/archive_trials/brindisi-2026-12-18.json').read_bytes())
    assert configuration_sha256(trial) == 'd0755f8ab2aa98ee39c9837401c4913c28dd3ca9cf9ee432828e1b09a5628a04'
    source = tmp_path / 'different.pdf'
    source.write_bytes(b'%PDF-other')
    for cfg in trial['config']['sources']:
        assert pinned.PINS[cfg['source_key']][2] == cfg['sha256']
        with pytest.raises(ValueError, match='Unbound PDF'):
            reader.PARSERS[cfg['parser']](source, cfg)
        with pytest.raises(ValueError, match='Unexpected role'):
            reader.PARSERS[cfg['parser']](source, dict(cfg, source_key='other'))


def test_later_private_trial_cannot_change_or_reuse_selected_december_profile(tmp_path):
    folder = Path('data/publication/archive_trials')
    old = json.loads((folder / 'brindisi-2026-12-18.json').read_bytes())
    trial = json.loads((folder / 'brindisi-2026-12-23.json').read_bytes())
    assert all('publication' not in item and 'trial' in item for item in (old, trial))
    assert old['robot_revision'] != trial['robot_revision']
    assert configuration_sha256(trial) == 'bb1c1d28dd1b0015c3a8d46f4e8ea8b7d3ce68023b888640fb0bed943fd09af0'
    assert set(trial['changes']) == set(pinned.BRINDISI_23) == set(pinned.PROFILES_23)
    diagnostics = {'brindisi-applicants': {'administrative_exceptions': {'applicant_labels': 3},
                             'dropped_date_rows': 0,
                             'identifier_coverage': 25,
                             'missing_application_dates': 1,
                             'missing_expiries': 0,
                             'parser': 'brindisi_applicants',
                             'parser_version': '2',
                             'physical_rows': 66,
                             'public_records': 32,
                             'source_rows': 32,
                             'status_counts': {'pending': 32},
                             'unresolved_short_identifiers': 1},
     'brindisi-listed': {'administrative_exceptions': {'listed_footer_pages': 1},
                         'dropped_date_rows': 0,
                         'identifier_coverage': 416,
                         'missing_application_dates': 0,
                         'missing_expiries': 0,
                         'parser': 'brindisi_listed',
                         'parser_version': '2',
                         'physical_rows': 856,
                         'public_records': 418,
                         'section_counts': {'1': 112,
                                            '10': 122,
                                            '2': 55,
                                            '3': 139,
                                            '4': 56,
                                            '5': 150,
                                            '6': 163,
                                            '7': 4,
                                            '8': 14,
                                            '9': 30},
                         'sector_rows': 845,
                         'source_rows': 845,
                         'status_counts': {'listed': 328, 'renewal_update_in_progress': 90}}}
    source = tmp_path / 'different.pdf'
    source.write_bytes(b'%PDF-other')
    for cfg in trial['config']['sources']:
        key = cfg['source_key']
        day, _, digest, pages, shapes = pinned.BRINDISI_23[key]
        assert day == cfg['reference_date'] == '2026-12-23' and digest == cfg['sha256']
        assert digest != pinned.PINS[key][2]
        assert sum(pages) == sum(shapes.values())
        assert pinned.PROFILES_23[key] == configuration_sha256({
            'source_sha256': digest, 'reference_date': day, 'role': cfg['population_scope'],
            'records_sha256': trial['changes'][key]['records_sha256'],
            'diagnostics': diagnostics[key], 'measurement_code': pinned.MEASUREMENT_23})
        with pytest.raises(ValueError, match='Unbound PDF'):
            reader.PARSERS[cfg['parser']](source, cfg)

        with pytest.raises(ValueError, match='Unexpected role'):
            reader.PARSERS[cfg['parser']](source, dict(cfg, source_key='other'))


def test_december_footer_is_specific_to_original_and_cannot_consume_data():
    footer = 'Prefettura -Ufficio territoriale del Governo di Brindisi Aggiornamento al 23/12/2026 40'
    assert pinned.december_label('listed', 40, 0, [footer], '2026-12-23')
    assert not pinned.december_label('listed', 40, 0, [footer], '2026-12-18')
    assert not pinned.december_label('listed', 40, 0, [footer + ' 000000000'], '2026-12-23')
    assert not pinned.december_label('listed', 40, 0, [footer], '2026-12-24')
    assert not pinned.december_label('listed', 39, 0, [footer], '2026-12-23')
