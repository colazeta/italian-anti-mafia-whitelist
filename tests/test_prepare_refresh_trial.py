from copy import deepcopy
import json
from pathlib import Path

import pytest

from test_reviewed_publication_isolation import script


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path('scripts').resolve()))
    return script('prepare_refresh_trial')


def read(path):
    return json.loads(Path(path).read_bytes())


@pytest.fixture
def case(tool, monkeypatch):
    old = read('data/publication/archive_trials/taranto-2026-12-16.json')
    expected = read('data/publication/archive_trials/taranto-2026-12-18.json')
    national = read('data/publication/multi_prefecture_pilot.json')
    selector = read('data/publication/public_snapshot.json')
    robot = {'resources': {}}
    rows = []
    for cfg in expected['config']['sources']:
        key = cfg['source_key']
        change = expected['changes'][key]
        original, = [s for s in national['sources'] if s['source_key'] == key]
        robot['resources'][cfg['resource_url']] = dict(sha256=cfg['sha256'])
        rows.append(dict(source_key=key, status='source_candidate_requires_review',
                         reference_date=cfg['reference_date'], previous_reference_date=original['reference_date'],
                         date_basis='explicit_official_page_update_not_administrative_event',
                         original_and_capture_provenance_verified=True, publication_approved=False,
                         parser=cfg['parser'], parser_revision=cfg['parser']+'@1',
                         records=change['count'], physical_rows=change['count'], status_counts=change['statuses'],
                         blank_names=0, blank_activities=0, bytes=234,
                         quality_counts=dict(source_rows=change['count'], public_records=change['count']),
                         sha256=change['sha256'], semantic_sha256=cfg['semantic_sha256'],
                         public_records_sha256=change['records_sha256']))
    group = dict(authority_key='taranto', status='review_metadata_ready', sources=rows[::-1])
    monkeypatch.setattr(tool.queue, 'comparison_trial', lambda _: old)
    monkeypatch.setattr(tool.queue, 'classify', lambda *_: 'inspect_changed_original')
    monkeypatch.setattr(tool, '_indexed_capture', lambda *_: dict(byte_size=234))
    return (dict(results=[group]), expected['robot_revision'], dict(robots={'taranto': robot}), national, selector)


def test_draft_reproduces_separate_population_dates_and_national_substitution(tool, case):
    actual = tool.prepare('taranto', *case)
    expected = read('data/publication/archive_trials/taranto-2026-12-18.json')
    assert actual['changes'] == expected['changes']
    assert actual['config']['sources'] == expected['config']['sources']
    if tool.digest(case[-1]) == expected['trial']['baseline_manifest_sha256']:
        assert actual == expected
    assert 'publication' not in actual and 'archive_delivery' not in actual
    assert len(actual['changes']) == 2


def test_wrapper_only_and_repeated_drafts_do_not_advance_the_queue(tool, case, monkeypatch):
    latest = read('data/publication/archive_trials/taranto-2026-12-18.json')
    monkeypatch.setattr(tool.queue, 'comparison_trial', lambda _: latest)
    assert tool.prepare('taranto', *case) is None
    for row in case[0]['results'][0]['sources']:
        cfg, = [s for s in latest['config']['sources'] if s['source_key'] == row['source_key']]
        row['sha256'] = 'f' * 64
        case[2]['robots']['taranto']['resources'][cfg['resource_url']]['sha256'] = row['sha256']
    assert tool.prepare('taranto', *case) is None
    case[0]['results'][0]['sources'][0]['semantic_sha256'] = 'd' * 64
    assert tool.prepare('taranto', *case) is not None


@pytest.mark.parametrize('bad', [
    dict(status='failed'), dict(records=True), dict(bytes=235), dict(physical_rows=228),
    dict(status_counts={'pending': True}), dict(status_counts={'other_or_unknown': 227}),
    dict(publication_approved=True), dict(original_and_capture_provenance_verified=False),
    dict(reference_date='2026-12-15'), dict(date_basis='capture'), dict(public_records_sha256=''),
    dict(sha256='f'*64), dict(parser_revision='taranto_html_applicants@2'), dict(blank_names=1),
])
def test_unbound_or_partial_evidence_is_never_a_draft(tool, case, bad):
    case[0]['results'][0]['sources'][0].update(bad)
    with pytest.raises(ValueError):
        tool.prepare('taranto', *case)


def test_no_mixed_or_duplicate_roles(tool, case):
    rows = case[0]['results'][0]['sources']
    rows[1] = deepcopy(rows[0])
    with pytest.raises(ValueError):
        tool.prepare('taranto', *case)


def test_two_jobs_must_share_verified_revision_and_active_selector(tool, monkeypatch):
    tag = read('data/publication/public_snapshot.json')['release_tag']
    rev = 'a' * 40
    summary = dict(scope='coverage_census', approvals=0, publications=0,
                   report_verified=True, revision=rev, selector=tag)
    report = dict(kind='archived-release-readiness', schema_version=1, approvals=0, publications=0)
    stamp = '2026-12-18T10:56:54.7418617Z '
    env = stamp + '  ROBOT_STATE_REVISION: ' + rev + '\n'
    log = env + env + stamp + json.dumps(report)
    monkeypatch.setattr(tool, 'frozen_state', lambda _: dict(robots={}))
    monkeypatch.setattr(tool.queue, 'plan', lambda *_: {})
    assert tool.evidence(json.dumps(summary), log)[1] == rev
    for invalid in [dict(selector='other'), dict(report_verified=False), dict(revision='c'*40),
                    dict(publications=1), dict(approvals=False)]:
        with pytest.raises(ValueError):
            tool.evidence(json.dumps(dict(summary, **invalid)), log)
    for invalid in [log + '\n' + env.replace('a'*40, 'b'*40), json.dumps(report), log+'\n'+log]:
        with pytest.raises(ValueError):
            tool.evidence(json.dumps(summary), invalid)


def test_same_day_corrections_have_distinct_reproducible_reviews(tool, case, monkeypatch):
    prior = read('data/publication/archive_trials/taranto-2026-12-18.json')
    monkeypatch.setattr(tool.queue, 'comparison_trial', lambda _: prior)
    rows = case[0]['results'][0]['sources']
    row = rows[0]
    cfg, = [s for s in prior['config']['sources'] if s['source_key'] == row['source_key']]
    row['semantic_sha256'] = 'd' * 64
    reviews = set()
    for digit in ('e', 'f'):
        row['sha256'] = digit * 64
        case[2]['robots']['taranto']['resources'][cfg['resource_url']]['sha256'] = row['sha256']
        actual = tool.prepare('taranto', *case)
        document = actual['trial']['review_document']
        assert document.startswith('docs/sources/taranto-private-trial-2026-12-18-r')
        assert all(document in s['notes'] for s in actual['config']['sources'])
        assert actual['changes'][row['source_key']]['reference_date'] == cfg['reference_date']
        rows.reverse()
        assert tool.prepare('taranto', *case) == actual
        reviews.add(document)
    assert len(reviews) == 2
