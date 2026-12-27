import json
from pathlib import Path

import pytest

from white_list_archive.acquisition import first_delivery as delivery


@pytest.mark.parametrize('stem', ['oristano-2026-12-09', 'venezia-2026-12-18'])
def test_partial_replay_keeps_the_existing_release(stem):
    folder = Path('data/publication')
    path = folder / 'archive_trials' / (stem + '.json')
    before = path.read_bytes()
    request = json.loads(before)
    request['robot_revision'] = 'a' * 40
    selector = json.loads((folder / 'public_snapshot.json').read_bytes())
    request['trial']['baseline_manifest_sha256'] = delivery.digest(selector)
    blocked = lambda _: pytest.fail('must not release or restage')
    expected = ('check_tracked_receipt' if request['trial'] == json.loads(before)['trial']
                else 'review_remaining_partition')
    assert delivery.rehearse(request, blocked) == expected
    request['trial']['baseline_manifest_sha256'] = 'f' * 64
    assert delivery.rehearse(request, blocked) == 'review_trial_conflict'
    request['trial']['baseline_manifest_sha256'] = delivery.digest(selector)
    next(iter(request['changes'].values()))['count'] += 1
    assert delivery.rehearse(request, blocked) == 'review_trial_conflict'
    assert path.read_bytes() == before
