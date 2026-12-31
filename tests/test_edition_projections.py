import json
from pathlib import Path

import pytest

from white_list_archive.publishing import edition_manifest as versions
from white_list_archive.publishing import edition_projections as projections
from white_list_archive.publishing import presences

DATA = Path(__file__).resolve().parents[1] / 'data/publication'


def test_selected_readback():
    files = presences.exports(DATA)
    assert projections.read_exports(files) == versions.CURRENT.read(files['presenze.json'])
    files['presenze.csv'] = files['presenze.csv'].replace(b'2026-12-15', b'2026-12-22', 1)
    with pytest.raises(ValueError, match='Inconsistent presence exports'):
        projections.read_exports(files)


@pytest.mark.parametrize('pin', [versions.BRESCIA_15, versions.BRESCIA_22])
def test_private_pipeline(pin):
    trial = json.loads((DATA / 'archive_trials' / (pin.stem + '.json')).read_bytes())
    # Only the corporate parser is stubbed. Real counts, synthetic observations.
    records, groups = [], []
    for source in trial['config']['sources']:
        key = source['source_key']
        change = trial['changes'][key]
        for status, count in change['statuses'].items():
            records.extend(dict(source, source_status=status) for _ in range(count))
        groups.append(dict(key=key, date=source['reference_date'], register=source['register_key'],
                           population=source['population_scope'], authority=source['authority_key'],
                           total=change['count'], rows=[dict(status=next(iter(change['statuses'])),
                                                            identifier='synthetic')]))
    def project(registry, changes):
        return dict(series=groups)

    registry = dict(records=records)
    build = projections.candidate(pin, trial, registry, project=project)
    assert build.residual['corporate'] == 2
    assert build.residual['minimal'] == len(records) - 2
    assert len(build.identifiers['synthetic']) == 2
    assert set(build.exports) == set(presences.FILES)
    assert 'synthetic' not in json.dumps(build.residual)
    assert all(b'synthetic' not in raw for raw in build.exports.values())
    groups[0]['date'] = '2026-01-01'
    with pytest.raises(ValueError, match='out of sync'):
        projections.candidate(pin, trial, registry, project=project)
    records[0]['source_status'] = 'invalid'
    with pytest.raises(ValueError, match='status mismatch'):
        projections.candidate(pin, trial, registry, project=project)


def test_missing_identifiers_are_not_join_keys():
    row = dict(key='a', rows=[{'identifier': ''}])
    assert not projections.identifier_index(dict(series=[row]))
    with pytest.raises(ValueError, match='Duplicate'):
        projections.identifier_index(dict(series=[row, row]))
