"""Synthetic landing pages with real capture invariants. No live requests."""
from copy import deepcopy
import json

import pytest

from test_reviewed_publication_isolation import script
from test_rotating_coverage import _fixture, LEFT, RIGHT, PAGE

q = script('refresh_queue')
c = script('coverage_census')


def example(monkeypatch, **kw):
    (state, store, _, _, catalog, _), reads = _fixture(monkeypatch, **kw)
    report = state['robots']['prova']
    report['discovered_documents'] = [LEFT, RIGHT]
    pages = catalog['robots'][0]['landing_pages']
    sources = [dict(source_key=role, authority_key='prova', register_key='ordinary',
                    source_page_url=pages[0 if role == 'listed' else -1],
                    resource_url=PAGE + '/' + role + '.pdf', sha256=digit*64,
                    population_scope=role) for role, digit in [('listed','a'), ('applicant','b')]]
    refresh = dict(series_checks=[dict(check='same_bytes_at_selected_url', source=s['source_key'])
                                  for s in sources])
    return (sources, refresh, catalog, state, store, c.classify), report, reads


@pytest.mark.parametrize('split', [True, False])
def test_both_unchanged_files_can_have_a_new_pair(monkeypatch, split):
    args, report, reads = example(monkeypatch, second_page=split)
    before = deepcopy(report)
    private, summary = q.replacements(*args)
    assert len(private['prova']) == len(reads) == 3 + split
    assert summary['approvals'] == summary['publications'] == 0
    assert summary['checked_pairs'] == summary['pairs_for_review'] == 1
    assert summary['results']['prova'] == dict(state='review_replacement_pair', originals={
        k:report['resources'][url]['sha256'] for k,url in [('listed',LEFT), ('applicant',RIGHT)]})
    assert report == before
    assert all(v not in json.dumps(summary) for v in (LEFT, RIGHT, PAGE, 'capture_id', 'private source'))


@pytest.mark.parametrize('issue', [
    'same', 'old', 'changed', 'combined', 'bundle', 'split_register', 'redirect', 'unverified',
    'conflict', 'missing', 'unlinked', 'missing_page', 'ambiguous', 'stale', 'filename', 'duplicate',
    'oversized', 'repeated', 'wrong_page', 'shared'])
def test_replacement_does_not_inherit_publication(monkeypatch, issue):
    options = dict(filename=dict(applicant='Richiedenti.pdf'),
                   ambiguous=dict(listed='Elenco iscritti e richiedenti'),
                   repeated=dict(extra=f'<a href="{LEFT}">Elenco iscritti</a>'),
                   wrong_page=dict(second_page=True))
    args, report, reads = example(monkeypatch, **options.get(issue, {}))
    sources, refresh, cat, state = args[:4]
    item = report['resources'][LEFT]
    if issue == 'same':
        sources[0]['sha256'] = item['sha256']
    elif issue == 'old':
        sources[0]['resource_url'] = LEFT
    elif issue == 'changed':
        refresh['series_checks'][0]['check'] = 'inspect_changed_original'
    elif issue == 'combined':
        sources[0]['population_scope'] = 'listed_and_applicant'
    elif issue == 'bundle':
        sources[0]['resources'] = dict(x=dict(sha256='f'*64))
    elif issue == 'split_register':
        sources[1]['register_key'] = 'special'
    elif issue == 'redirect':
        item['resolved_url'] = RIGHT
    elif issue == 'unverified':
        monkeypatch.setattr(c.rotation, '_verify', lambda *a: (_ for _ in ()).throw(ValueError('secret')))
    elif issue == 'conflict':
        item['sha256'] = item['archived_sha256'] = item['capture_history'][0]['sha256'] = report['resources'][RIGHT]['sha256']
    elif issue == 'missing':
        report['status'] = 'partial'
    elif issue == 'unlinked':
        report['discovered_documents'].remove(LEFT)
    elif issue == 'missing_page':
        report['resources'].pop(PAGE)
    elif issue == 'stale':
        item['last_checked_at'] = '2026-07-01T10:00:00Z'
    elif issue == 'duplicate':
        item['capture_history'].append(deepcopy(item['capture_history'][0]))
    elif issue == 'oversized':
        item['byte_size'] = item['capture_history'][0]['byte_size'] = 3000000
    elif issue == 'wrong_page':
        sources[0]['source_page_url'], sources[1]['source_page_url'] = (sources[1]['source_page_url'], PAGE)
    elif issue == 'shared':
        sources.extend([dict(s,authority_key='altro',source_key='altro-'+s['source_key']) for s in sources])
        refresh['series_checks'].extend([dict(row,source='altro-'+row['source']) for row in refresh['series_checks']])
        cat['robots'].append(dict(cat['robots'][0],authority_key='altro'))
        state['robots']['altro'] = clone = deepcopy(report)
        clone['authority_key'] = 'altro'
        for node in clone['resources'].values():
            node['capture_history'][0]['source_key'] = 'altro-robot-discovery'
    private, summary = q.replacements(*args)
    assert not private and summary['pairs_for_review'] == 0
    assert 'secret' not in json.dumps(summary) and 'originals' not in json.dumps(summary)
    if issue == 'shared':
        assert summary['outcomes'] == {'shared_attachment': 2}
    if issue in {'split_register', 'bundle', 'changed', 'combined'}:
        assert not reads and not summary['checked_pairs']


@pytest.mark.parametrize('issue', [None, 'stale', 'duplicate', 'redirect', 'selected', 'repeated', 'shared_bytes'])
def test_unassigned_candidates_are_metadata_only(monkeypatch, issue):
    options = dict(applicant='Richiedenti.pdf')
    if issue == 'repeated':
        options['extra'] = f'<a href="{RIGHT}">Richiedenti.pdf</a>'
    args, report, reads = example(monkeypatch, **options)
    item = report['resources'][RIGHT]
    if issue == 'stale':
        item['last_checked_at'] = '2026-07-01T10:00:00Z'
    elif issue == 'duplicate':
        item['capture_history'].append(deepcopy(item['capture_history'][0]))
    elif issue == 'redirect':
        item['resolved_url'] = LEFT
    elif issue == 'selected':
        args[0][0]['sha256'] = item['sha256']
    elif issue == 'shared_bytes':
        item['sha256'] = item['archived_sha256'] = item['capture_history'][0]['sha256'] = report['resources'][LEFT]['sha256']
    before = deepcopy(report)
    private, summary = q.replacements(*args)
    assert not private and summary['pairs_for_review'] == 0
    assert summary['approvals'] == summary['publications'] == 0
    result = summary['results']['prova']
    assert result['state'] == 'review_link_labels'
    if issue is None:
        assert result['unassigned_candidate_metadata'] == sorted([
            dict(sha256=report['resources'][url]['sha256'], byte_size=120)
            for url in (LEFT, RIGHT)], key=lambda s: s['sha256'])
    else:
        assert 'unassigned_candidate_metadata' not in result
    assert reads == [PAGE]
    assert report == before
    assert all(v not in json.dumps(summary) for v in (LEFT, RIGHT, 'capture_id', 'richiedenti', 'originals'))
