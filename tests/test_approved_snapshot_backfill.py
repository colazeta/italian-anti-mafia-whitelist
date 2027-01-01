from copy import deepcopy

import pytest

from test_auto_transform import _scalar, H1, H2
from white_list_archive.acquisition.auto_transform import select_reviewed_jobs, _parse_config
from white_list_archive.acquisition.approved_snapshot_backfill import backfill, existing_snapshot


def approved_job():
    state, cfg = _scalar()
    jobs, _ = select_reviewed_jobs(state, cfg, approved_only=True)
    return jobs[0]


def test_approved_backfill_selects_exact_older_bytes_without_relabelling_discovery():
    state, cfg = _scalar()
    jobs, _ = select_reviewed_jobs(state, cfg, approved_only=True)
    assert jobs[0]['captures']['primary']['state']['sha256'] == H1
    assert _parse_config(jobs[0]) == cfg['sources'][0]
    normal, _ = select_reviewed_jobs(state, cfg)
    assert normal[0]['captures']['primary']['state']['sha256'] == H2
    assert _parse_config(normal[0])['reference_date'] == ''
    history = state['robots']['sample']['resources'][cfg['sources'][0]['resource_url']]['capture_history']
    history[0]['source_key'] = 'sample-robot-discovery'
    jobs, deferred = select_reviewed_jobs(state, cfg, approved_only=True)
    assert not jobs and deferred[0]['reason'] == 'missing_verified_capture'


def test_changed_bundle_member_cannot_inherit_approved_date():
    job = approved_job()
    cfg = job['config']
    cfg['resources'] = {'a': {'sha256': H1, 'resource_url': 'https://example.org/a'},
                        'b': {'sha256': H1, 'resource_url': 'https://example.org/b'}}
    member = job['captures']['primary']
    job['captures'] = {'a': deepcopy(member), 'b': deepcopy(member)}
    job['captures']['b']['state']['sha256'] = H2
    assert _parse_config(job)['reference_date'] == ''
    assert cfg['reference_date'] == '2026-10-01'


def test_missing_snapshot_work_is_bounded_and_newest_first_and_existing_is_not_reparsed():
    jobs = []
    for day in range(1, 7):
        job = deepcopy(approved_job())
        job['source_key'] = f'source-{day}'
        job['config']['reference_date'] = f'2026-11-0{day}'
        jobs.append(job)
    processed = []
    def materialise(job):
        processed.append(job['source_key'])
        return {'database_readback': 'verified', 'qa_flags': [], 'publication_approved': False}
    result = backfill(jobs, limit=2, lookup=lambda j: j['source_key'] == 'source-6', materialise=materialise)
    assert processed == ['source-5', 'source-4']
    assert result['existing_verified'] == 1
    assert result['deferred'] == 3
    assert result['materialised'] == 2
    assert result['publications'] == result['quarantined'] == 0


def test_changed_input_or_failed_readback_never_counts_as_materialised():
    job = approved_job()
    job['captures']['primary']['state']['sha256'] = H2
    def forbidden(_):
        pytest.fail('Changed bytes must not be processed by approved backfill')
    assert backfill([job], limit=1, lookup=forbidden, materialise=forbidden)['quarantined'] == 1
    result = backfill([approved_job()], limit=1, lookup=lambda _: False,
                      materialise=lambda _: {'database_readback': 'unverified'})
    assert result['materialised'] == 0 and result['quarantined'] == 1


def test_existing_lookup_compares_complete_labels_and_rehashes_matching_snapshot(monkeypatch):
    job = approved_job()
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def execute(self, sql, args):
            assert 'configuration_hash' in sql
            assert args[0] == job['config']['parser']
        def fetchall(self):
            return [('wrong-label', {'other': H1}), ('exact', {'primary': H1})]
    class Connection:
        def cursor(self): return Cursor()
    read = []
    def verify(conn, identity):
        read.append(identity)
        return [{'source_status': 'listed'}], {}
    monkeypatch.setattr('white_list_archive.acquisition.auto_transform.read_snapshot_verified', verify)
    assert existing_snapshot(Connection(), job)
    assert read == ['exact']


def test_budget_deferral_does_not_count_as_verified_or_block_missing_work():
    from white_list_archive.acquisition.snapshot_recheck import RecheckDeferred
    first = approved_job()
    other = deepcopy(first)
    other['source_key'] = 'another'
    def lookup(job):
        if job is first:
            raise RecheckDeferred()
        return False
    result = backfill([first, other], limit=1, lookup=lookup,
                      materialise=lambda j: dict(database_readback='verified', qa_flags=[],
                                                 publication_approved=False))
    assert result['existing_verified'] == result['quarantined'] == result['publications'] == 0
    assert result['materialised'] == result['deferred'] == 1


def test_recheck_budget_is_persistent_per_utc_shard_and_never_marks_a_partial_claim(monkeypatch):
    from test_candidate_extract import _store
    from white_list_archive.acquisition import snapshot_recheck as check

    store = _store()
    monkeypatch.setattr(check, 'DAILY_BYTES', 100)
    first = check.SnapshotRecheck(store, 0)
    first._reserve('2027-01-01', 67)
    with pytest.raises(check.RecheckDeferred):
        first._reserve('2027-01-01', 34)
    first._reserve('2027-01-01', 33)
    assert first.remaining == 0
    with pytest.raises(check.RecheckDeferred):
        check.SnapshotRecheck(store, 0)._reserve('2027-01-01', 1)
    check.SnapshotRecheck(store, 1)._reserve('2027-01-01', 1)
    first._reserve('2027-01-02', 100)
    with pytest.raises(ValueError, match='daily'):
        first._reserve('2027-01-02', 101)
    assert first.metrics['recheck_body_bytes'] == 200
    assert first.metrics['recheck_oversize'] == 1
    with pytest.raises(ValueError, match='shard'):
        check.SnapshotRecheck(store, 4)
    monkeypatch.setattr(check, '_get', lambda *args: b'wrong')
    with pytest.raises(RuntimeError, match='allowance'):
        first._reserve('2027-01-03', 1)
    assert first.remaining == 0


def test_locked_duplicate_defers_only_when_the_claim_exists_and_store_faults_fail_closed(monkeypatch):
    from test_candidate_extract import _store
    from white_list_archive.acquisition import snapshot_recheck as check

    class Locked(Exception):
        response = {"Error": {"Code": "10069"}}

    class Denied(Exception):
        response = {"Error": {"Code": "AccessDenied"}}

    def locked(**kwargs):
        raise Locked()

    def denied(**kwargs):
        raise Denied()

    store = _store()
    check.SnapshotRecheck(store, 0)._reserve('2027-01-01', 1)
    monkeypatch.setattr(store.client, "put_object", locked)
    with pytest.raises(check.RecheckDeferred):
        check.SnapshotRecheck(store, 0)._reserve('2027-01-01', 1)
    with pytest.raises(RuntimeError, match="no existing"):
        check.SnapshotRecheck(store, 0)._reserve('2027-01-02', 1)
    store.client.objects["oversize"] = b"x" * 1025
    with pytest.raises(ValueError, match="size"):
        check._get(store, "oversize")
    monkeypatch.setattr(store.client, "get_object", denied)
    with pytest.raises(Denied):
        check._get(store, "unreadable")
    monkeypatch.setattr(store.client, "put_object", denied)
    with pytest.raises(Denied):
        check.SnapshotRecheck(store, 0)._reserve('2027-01-03', 1)


def test_quarantine_stages_separate_ambiguous_errors_from_budget_deferrals():
    from white_list_archive.acquisition.snapshot_recheck import RecheckDeferred

    jobs = []
    for key in ('changed', 'lookup', 'write', 'read', 'guard', 'later', 'lookup2'):
        job = deepcopy(approved_job())
        job['source_key'] = key
        jobs.append(job)
    jobs[0]['captures']['primary']['state']['sha256'] = H2

    def lookup(job):
        if job['source_key'].startswith('lookup'):
            raise ValueError('private detail')
        if job['source_key'] == 'later':
            raise RecheckDeferred()
        return False

    def materialise(job):
        if job['source_key'] == 'write':
            raise ValueError('private detail')
        return {'database_readback': 'verified', 'qa_flags': job['source_key'] == 'read',
                'publication_approved': True}

    result = backfill(jobs, limit=3, lookup=lookup, materialise=materialise)
    assert result['quarantine_stages'] == {
        'input_identity': 1, 'existing_snapshot': 2, 'materialise': 1,
        'readback_qa': 1, 'publication_guard': 1,
    }
    assert sum(result['quarantine_stages'].values()) == result['quarantined'] == 6
    assert result['deferred'] == 1
    assert result['materialised'] == result['publications'] == 0


def test_materialise_failures_are_bounded_and_isolated_per_attempt():
    from white_list_archive.acquisition.snapshot_recheck import RecheckDeferred

    progress = {}
    phases = iter(['capture_readback', None, 'parsing', 'private detail',
                   'snapshot_readback', 'parsing', 'defer', 'success'])

    def materialise(job):
        assert not progress
        phase = next(phases)
        progress['structural_inspection'] = 'private detail'
        if phase:
            progress['stage'] = phase
        if phase == 'defer':
            raise RecheckDeferred()
        if phase == 'success':
            return {'database_readback': 'verified', 'publication_approved': False}
        raise ValueError('private detail')

    result = backfill([approved_job() for _ in range(8)], limit=8, lookup=lambda job: False,
                      materialise=materialise, progress=progress)
    assert result['materialise_failures'] == {
        'capture_readback': 1, 'unknown': 2, 'parsing': 2, 'snapshot_readback': 1,
    }
    assert sum(result['materialise_failures'].values()) == result['quarantine_stages']['materialise'] == 6
    assert result['quarantined'] == 6
    assert result['deferred'] == result['materialised'] == 1
    assert 'private detail' not in repr(result)


def test_capture_failure_steps_use_persistence_sites_not_exception_messages():
    from white_list_archive.persistence import archived_capture as capture

    class Cursor:
        def execute(self, *args):
            pass

        def fetchone(self):
            return None

    progress = {}
    cases = iter(['metadata', 'series', 'capture', 'unknown', 'other'])

    def materialise(job):
        case = next(cases)
        progress['stage'] = 'capture_persistence' if case != 'other' else 'capture_readback'
        if case == 'metadata':
            capture._required_code({}, 'origin_type')
        if case == 'series':
            capture._series_id(Cursor(), 'private detail')
        if case == 'capture':
            capture._capture_id(Cursor(), manifest={}, series_id=None, resource_id=None,
                                content_object_id=None, origin_type='', authority_rank_code='')
        raise ValueError('Archive-first database persistence requires explicit origin_type')

    result = backfill([approved_job() for _ in range(5)], limit=5, lookup=lambda job: False,
                      materialise=materialise, progress=progress)
    assert result['capture_failure_steps'] == {
        'required_metadata': 1, 'series_lookup': 1, 'capture_identity': 1, 'unknown': 1,
    }
    assert sum(result['capture_failure_steps'].values()) == result['materialise_failures']['capture_persistence'] == 4
    assert result['quarantined'] == 5 and result['materialised'] == result['publications'] == 0
    assert 'private detail' not in repr(result)
