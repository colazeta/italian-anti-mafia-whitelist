import json
import pytest
from test_reviewed_publication_isolation import script
from test_rotating_coverage import _fixture, RIGHT, LEFT, PAGE

c = script('coverage_census')


@pytest.mark.parametrize('split', [True,False])
def test_review_does_not_promote_a_pair_or_leak_data(monkeypatch, split):
    args, reads = _fixture(monkeypatch,second_page=split)
    proofs, result = c.census(*args)
    assert result['gaps'] == 1 and result['publications'] == result['approvals'] == 0
    assert result['results'][0]['status'] == 'distinct_labelled_pair'
    assert len(proofs['prova']) == len(reads) == 3+split
    assert not any(x in json.dumps(result) for x in [PAGE, LEFT, RIGHT, 'capture_id','private source row'])


@pytest.mark.parametrize('case',['incomplete','unbound','same','filename','unavailable'])
def test_unqualified_evidence_is_never_a_pair(monkeypatch,case):
    args, reads = _fixture(monkeypatch,applicant='richiedenti.pdf' if case=='filename' else 'Elenco richiedenti')
    report = args[0]['robots']['prova']
    if case=='incomplete':
        report['status']='partial'
    if case=='unbound':
        report['resources'][LEFT]['resolved_url']=RIGHT
    if case=='same':
        old=report['resources'][LEFT]
        new=report['resources'][RIGHT]
        new['sha256']=new['archived_sha256']=new['capture_history'][0]['sha256']=old['sha256']
    if case=='unavailable':
        monkeypatch.setattr(c.rotation,'_verify',lambda *a: (_ for _ in ()).throw(ValueError('secret')))
    _, result = c.census(*args)
    assert result['results'][0]['status']!='distinct_labelled_pair'
    assert 'secret' not in json.dumps(result)
