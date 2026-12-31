from dataclasses import replace
import json
from pathlib import Path

import pytest

from white_list_archive.publishing import edition_manifest as versions, presences


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/publication'


@pytest.fixture
def pilot():
    old, new = versions.BRESCIA_15, versions.BRESCIA_22

    def document(pin):
        return json.loads((DATA / 'archive_trials' / (pin.stem + '.json')).read_bytes())

    receipt = ROOT / 'docs/operations/edition-progress' / (new.stem + '.json')
    return dict(edition=versions.V1, raw=presences.exports(DATA)['presenze.json'],
                previous=old, current_doc=document(old), candidate=new,
                next_doc=document(new), receipt=json.loads(receipt.read_bytes()))


def test_pilot_without_promotion(pilot):
    pins = presences.SELECTION.copy()
    assert versions.compare_pair(**pilot) == dict(
        version=1, selected='brescia-2026-12-15', candidate='brescia-2026-12-22',
        delta=dict(listed=37, renewal_update_in_progress=-24, pending=-26),
        simulated_total=85075, unchanged_series=186, publication_approved=False)
    assert pins == presences.SELECTION == versions.V1.selection()
    assert len(pins) == 8 and versions.BRESCIA_22.stem not in pins
    assert versions.V1.read(pilot['raw'])['total'] == 85088


def test_mixed_versions(pilot):
    with pytest.raises(ValueError, match='National edition mismatch'):
        versions.compare_pair(**dict(pilot, raw=pilot['raw'] + b' '))
    with pytest.raises(ValueError, match='Wrong transition base'):
        versions.compare_pair(**dict(pilot, previous=versions.BRESCIA_22))
    with pytest.raises(ValueError, match='Trial version mismatch'):
        versions.compare_pair(**dict(pilot, next_doc=pilot['current_doc']))
    receipt = pilot['receipt']
    aggregate = receipt['products']['aggregates']['aggregate']
    aggregate['pending'] -= 1
    aggregate['listed'] += 1
    with pytest.raises(ValueError, match='Unbalanced aggregate receipt'):
        versions.compare_pair(**pilot)
    receipt['trial_sha256'] = versions.BRESCIA_15.digest
    with pytest.raises(ValueError, match='Wrong aggregate version'):
        versions.compare_pair(**pilot)


def test_manifest_invariants(pilot):
    v = versions.V1
    with pytest.raises(ValueError, match='Duplicate edition entry'):
        replace(v, trials=v.trials + (versions.BRESCIA_15,)).selection()
    for field in ('total', 'authorities', 'series'):
        with pytest.raises(ValueError, match='National edition balance'):
            replace(v, **{field: 0}).read(pilot['raw'])
