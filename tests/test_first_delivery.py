"""Private handoff from reviewed receipts, no promotion or authority guesses."""
import json
from pathlib import Path
import pytest

from test_reviewed_publication_isolation import script
from white_list_archive.acquisition import first_delivery as d, first_edition
from white_list_archive.parsers.oristano_ods import config


def fixture():
    sources = [config(role) for role in d.ROLES]
    pins = [dict(authority_key='oristano', population_scope=s['population_scope'], source_key=s['source_key'],
                 sha256=s['sha256'], url=s['resource_url']) for s in sources]
    physical = dict(state='diagnostic_only',pages={})
    verified = {}
    for src in sources:
        role = src['population_scope']
        verified[role] = [src['sha256']]
        physical['pages'][role] = dict(dec09_notice_and_anchor_agree=True)
        physical[role] = dict(trial_reconciled=True, trial_records_sha256='a'*64, trial_unknown_status=1,
                              trial_records=src['expected_source_rows'], nonempty_accounted=True,
                              trial_context_unresolved=0)
    row = dict(authority='oristano', status='distinct_labelled_pair',verified=verified,
               intake=dict(status='receipts_verified',physical=physical))
    robot = dict(authority_key='oristano',capture_bindings=pins)
    return row, robot, 'c'*40, dict(release_tag='selected'), dict(sources=[])


def test_executable_expansion_is_bound_to_the_actual_national_candidate():
    args = fixture()
    action, packet = d.route(*args)
    assert 'https' not in str(action) and packet['publication_approved'] is False
    request = packet['request']
    assert request['trial']['expansion_authorities'] == ['oristano'] and 'publication' not in request
    assert action['trial_sha256'] == d.digest(request)
    assert action['packet_sha256'] == d.digest(packet)
    stage = script('stage_reviewed_national_candidate')
    candidate, updates = stage.reviewed_config(args[-1], dict(request, publication=request['trial']),
        dict(prefectures=[dict(authority_key='oristano')]))
    assert d.digest(candidate) == request['trial']['source_config_sha256']
    assert set(updates) == {'oristano-listed','oristano-applicants'}
    assert sum(sum(x['statuses'].values()) for x in request['changes'].values()) == 372
    assert Path(request['trial']['review_document']).is_file()


@pytest.mark.parametrize('bad', ['source','duplicate','hash','wrong_reader','count','boolean','unresolved','selected'])
def test_invalid_packet_cannot_be_replayed(bad):
    args = fixture()
    spec = args[0]['intake']['physical']['listed']
    pin = args[1]['capture_bindings'][0]
    if bad == 'source':
        pin['url'] += 'changed'
    if bad == 'duplicate':
        args[1]['capture_bindings'].append(pin)
    if bad == 'hash':
        args[0]['verified']['listed'] = ['b'*64]
    if bad == 'wrong_reader':
        spec['trial_records_sha256'] = 'private'
    if bad == 'count':
        spec['trial_records'] -= 1
    if bad == 'boolean':
        spec['trial_unknown_status'] = True
    if bad == 'unresolved':
        spec['trial_context_unresolved'] = 1
    if bad == 'selected':
        args[-1]['sources'].append(config('listed'))
    with pytest.raises(ValueError):
        d.route(*args)


@pytest.mark.parametrize('case', ['unbound','no_reader','notice','partial','held','stop'])
def test_blockers_are_not_interpreted_as_empty_series(case):
    args = fixture()
    row,robot = args[:2]
    physical = row['intake']['physical']
    if case == 'unbound':
        row['intake'] = dict(status='not_enrolled')
    if case == 'no_reader':
        physical['state'] = 'no_reader'
    if case == 'notice':
        physical['pages']['applicant'] = {}
    if case == 'partial':
        physical['state'] = 'partial'
    if case == 'held':
        physical['listed']['trial_reconciled'] = False
    if case == 'stop':
        robot['authority_key'] = row['authority'] = 'reggio-calabria'
        for p in robot['capture_bindings']:
            p['authority_key'] = 'reggio-calabria'
    action, packet = d.route(*args)
    assert 'request' not in (packet or {}) and 'trial_sha256' not in action
    assert (packet is None) == (case == 'unbound')
    if case == 'stop':
        assert 'hold_219' in action['next_action']


def test_rehearsal_never_replaces_tracked_metadata_or_leaves_provisional_files(tmp_path, monkeypatch):
    monkeypatch.setattr(d, 'TRIALS', tmp_path)
    request = d.route(*fixture())[1]['request']
    path = d.trial_path(request)
    def runner(paths):
        assert paths == [path] and json.loads(path.read_bytes()) == request
        return []
    assert d.rehearse(request, runner) == 'review_trial_for_tracking'
    assert not path.exists()
    assert d.rehearse(request, lambda _: ['blocked']) == 'national_replay_blocked'
    assert not path.exists()
    path.write_text(json.dumps(request))
    assert d.rehearse(request, lambda _: pytest.fail()) == 'check_tracked_receipt'
    path.write_text('{}')
    assert d.rehearse(request, lambda _: pytest.fail()) == 'review_trial_conflict'
    assert path.read_text() == '{}'


def test_only_verified_edition_digests_leave_the_reader():
    row = dict(trial_records=58, trial_records_sha256='private')
    assert first_edition._population(row) == dict(trial_records=58)
    with pytest.raises(ValueError):
        first_edition._population(dict(row, trial_reconciled=True))


def test_automatic_entry_is_single_shard_and_requires_a_frozen_main_sweep():
    c = script('coverage_census')
    env = dict(GITHUB_JOB='transform', GITHUB_EVENT_NAME='workflow_run', GITHUB_REF='refs/heads/main',
               ROBOT_STATE_REVISION='a'*40)
    assert c.trusted(env)
    for k in env:
        assert not c.trusted(dict(env, **{k:'other'}))
    workflow = Path('.github/workflows/transform-reviewed-captures.yml').read_text()
    assert workflow.count('python scripts/coverage_census.py') == 1
    step = workflow.split('id: first-editions')[1].split('python scripts/coverage_census.py')[0]
    assert "github.event_name == 'workflow_run' && matrix.shard == 0" in step
    assert "EVIDENCE_DATABASE_URL: ''" in step and 'db-preflight' not in step


def _rovigo_args():
    pins = [dict(authority_key='rovigo', population_scope=role,
                 source_key='rovigo-' + role, sha256=value[0],
                 byte_size=value[1], url='https://example.test/' + role)
            for role, value in d._ROVIGO_REVIEWED_PAIR.items()]
    row = dict(authority='rovigo', status='distinct_labelled_pair',
               verified={p['population_scope']: [p['sha256']] for p in pins},
               intake=dict(status='receipts_verified', physical=dict(state='partial')))
    robot = dict(authority_key='rovigo', capture_bindings=pins)
    return row, robot, 'c'*40, dict(release_tag='selected'), dict(sources=[])


def test_rovigo_exact_prior_review_moves_only_nonpromoting_work_order():
    action, packet = d.route(*_rovigo_args())
    assert action['next_action'] == 'review_listing_residual_and_applicant_identifier_holds'
    assert packet['next_action'] == action['next_action']
    assert packet['prior_applicant_grid_review'] == d._ROVIGO_PROOF
    assert packet['publication_approved'] is False
    assert 'request' not in packet and 'trial_sha256' not in action
    assert action['packet_sha256'] == d.digest(packet)
    assert 'https' not in str(action)


@pytest.mark.parametrize('bad', ['sha', 'size', 'wrong_verified', 'extra_verified',
                                  'different_pair', 'unverified', 'missing_reader',
                                  'unverified_receipts', 'wrong_role'])
def test_rovigo_prior_review_never_transfers_to_changed_or_unverified_inputs(bad):
    row, robot, *_ = args = _rovigo_args()
    pin = robot['capture_bindings'][0]
    if bad == 'sha':
        pin['sha256'] = 'a'*64
    elif bad == 'size':
        pin['byte_size'] += 1
    elif bad == 'wrong_verified':
        row['verified']['listed'] = ['b'*64]
    elif bad == 'extra_verified':
        row['verified']['listed'].append('b'*64)
    elif bad == 'different_pair':
        pin['sha256'] = 'a'*64
        row['verified']['listed'] = ['a'*64]
    elif bad == 'unverified':
        row['intake']['physical']['state'] = 'unverified'
    elif bad == 'missing_reader':
        row['intake']['physical']['state'] = 'no_reader'
    elif bad == 'unverified_receipts':
        row['intake']['status'] = 'review_pins'
    elif bad == 'wrong_role':
        row['status'] = 'partial_or_multiple'
    action, packet = d.route(*args)
    assert action['next_action'] != 'review_listing_residual_and_applicant_identifier_holds'
    assert 'request' not in (packet or {})
    assert 'prior_applicant_grid_review' not in (packet or {})
    assert 'trial_sha256' not in action
    if packet:
        assert packet['publication_approved'] is False
