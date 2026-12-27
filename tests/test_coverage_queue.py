import hashlib

import pytest

from test_published_monitoring import fixture, synchronise
from test_reviewed_publication_isolation import script

q = script('coverage_queue')


def make(root, *, directory=b'alias-a,published\nb,source_mapped\n', status='changed'):
    state, selector, registry = fixture()
    directory = b'authority_key,mapping_status\n'+directory
    selector.update(schema_version=1, release_tag='public-data-1', repository=q.public_snapshot.REPOSITORY)
    for name in q.public_snapshot.FILES-{'registry.json'}:
        selector['files'][name] = dict(bytes=len(directory), sha256=hashlib.sha256(directory).hexdigest())
    ledger = synchronise(state, selector, registry)
    catalog = dict(schema_version=1, robots=[dict(authority_key=k, sources=[], allowed_hosts=['agency.it'],
        landing_pages=['https://agency.it/wl']) for k in ('a','b')])
    stamp = '2026-12-13T12:31:00+00:00'
    robots = dict(schema_version=1, robots={k:dict(authority_key=k, status=status,
                  checked_at=stamp, last_successful_check_at=stamp) for k in ('a','b')})
    path = root/'data/source_registry/national_index_authority_aliases.csv'
    path.parent.mkdir(parents=True)
    path.write_text('national_index_key,catalog_authority_key\nalias-a,a\n')
    return [ledger, selector, catalog, robots, registry, directory, root]


def test_reconcile_one_authority_per_key(tmp_path):
    result = q.reconcile(*make(tmp_path))
    assert result['mapped'] == result['authorities'] == 2 and result['selected'] == result['missing'] == 1
    assert result['queue'] == [dict(authority='b', mapped=True, action='qualify_mapped_sources')]
    assert result['scope_exceptions'][0]['register'] == 'a-ordinary'
    assert not result['approvals'] and not result['online_verification']


@pytest.mark.parametrize('bad', ['extra_alias', 'directory', 'registry', 'robot', 'monitor', 'wrong_selection'])
def test_untrusted_or_partial_roster_is_not_a_coverage_result(tmp_path, bad):
    directory = {'extra_alias':b'a,published\nalias-a,published\nb,discovered\n',
                 'wrong_selection':b'a,discovered\nb,published\n'}.get(bad,b'a,published\nb,discovered\n')
    args = make(tmp_path, directory=directory)
    if bad == 'directory':
        args[5] += b' '
    if bad == 'registry':
        args[4] += b' '
    if bad == 'robot':
        args[3]['robots'].pop('b')
    if bad == 'monitor':
        args[0]['prefectures'][0]['selected_public_sources'][0]['population_scope'] = 'applicant'
    with pytest.raises(ValueError):
        q.reconcile(*args)


@pytest.mark.parametrize('status,action', [('partial','recover_incomplete_check'),
                                            ('unchanged','resolve_population_roles')])
def test_unresolved_is_not_an_empty_register(tmp_path,status,action):
    result = q.reconcile(*make(tmp_path, directory=b'a,published\nb,discovered\n',status=status))
    assert result['mapped'] == 1
    assert result['queue'] == [dict(authority='b', mapped=False, action=action)]


def test_roles_must_cover_the_same_register():
    row = dict(authority_key='x', selected_public_sources=[
        dict(register_key=k, population_scope=s) for k,s in [('x-1','listed'),('x-2','applicant'),
        ('x-3','operational_mixed'),('x-4','listed_and_applicant'),('x-5','listed'),('x-5','applicant')]])
    assert [r['register'] for r in q.list_exceptions([row])] == ['x-1','x-2','x-3']
