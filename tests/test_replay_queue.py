import json
from pathlib import Path

import pytest

from test_publication_handoff import fixture
from white_list_archive.acquisition import replay_queue as queue


def delivery():
    args = fixture()
    config = {'sources': [s for s in args['config']['sources'] if s['source_key'] in args['intent']['changes']]}
    request = dict(config=config, changes=args['intent']['changes'])
    manifest = args['candidate_manifest']
    manifest['release_tag'] = 'public-data-123-1'
    live = dict(release_tag=manifest['release_tag'], live_files_verified=manifest['files'].copy())
    return request, manifest, live, args['candidate_bytes'], 999


def test_only_exact_verified_request_is_retired(tmp_path):
    request, *args = delivery()
    folder = tmp_path / 'archive_replay_requests'
    folder.mkdir()
    prior = folder/'verified.json'
    prior.write_text(json.dumps(request))
    next_one = folder/'next.json'
    next_one.write_text('{}')
    receipt = queue.completion(request, *args)
    (tmp_path/queue.LEDGER).write_text(json.dumps({prior.name: receipt}))
    assert queue.pending(tmp_path) == [next_one]
    assert queue.pending(tmp_path) == [next_one]
    prior.write_text('{}')
    with pytest.raises(ValueError):
        queue.pending(tmp_path)


@pytest.mark.parametrize('bad', ['regressed', 'incomplete', 'wrong_release', 'tampered', 'wrong_digest', 'wrong_scope'])
def test_bad_proof_never_closes_work(bad):
    request, manifest, live, body, job = delivery()
    if bad == 'regressed':
        live['state'] = 'regression'
    elif bad == 'incomplete':
        live['live_files_verified'].pop('registry.csv')
    elif bad == 'wrong_release':
        live['release_tag'] += '0'
    elif bad == 'tampered':
        body += b' '
    elif bad == 'wrong_digest':
        next(iter(request['changes'].values()))['records_sha256'] = 'f'*64
    else:
        request['config']['sources'][0]['population_scope'] = 'unreviewed'
    with pytest.raises(ValueError):
        queue.completion(request, manifest, live, body, job)


def test_historical_files_stay_accessible_and_off_the_active_queue():
    root = Path(__file__).resolve().parents[1] / 'data/publication'
    prior = root/'archive_replay_requests/taranto-2026-11-06.json'
    assert prior.is_file() and prior not in queue.pending(root)
    assert json.loads((root/queue.LEDGER).read_text())[prior.name] == dict(
        request_sha256='54c217289f386dc9080dc026adce89182ccac0f5af03ec79f75863ebd1b2d9b1',
        selector_sha256='0a68128a622d14fd351ac6794c4340e61de3ef4484daaf21e491102c4c430377',
        release_tag='public-data-44159882124-1', verification_job=134319694108)


def test_nothing_pending_never_opens_database(monkeypatch):
    from white_list_archive.acquisition import recover_reviewed_manifest as recover
    monkeypatch.setattr(queue, 'pending', lambda: [])
    monkeypatch.setattr(recover, 'private_connection', lambda *args: pytest.fail('SQL read'))
    recover.main()
