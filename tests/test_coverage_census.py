import json
import pytest
from test_reviewed_publication_isolation import script
from test_rotating_coverage import _fixture, RIGHT, LEFT, PAGE

c = script('coverage_census')


@pytest.mark.parametrize('split', [True,False])
def test_review_does_not_promote_a_pair_or_leak_data(tmp_path, monkeypatch, split):
    args, reads = _fixture(monkeypatch,second_page=split)
    proofs, result = c.census(*args,root=tmp_path)
    assert result['gaps'] == 1 and result['publications'] == result['approvals'] == 0
    assert result['results'][0]['status'] == 'distinct_labelled_pair'
    assert len(proofs['prova']) == len(reads) == 3+split
    assert not any(x in json.dumps(result) for x in [PAGE, LEFT, RIGHT, 'capture_id','private source row'])


@pytest.mark.parametrize('case',['incomplete','unbound','same','filename','unavailable'])
def test_unqualified_evidence_is_never_a_pair(tmp_path,monkeypatch,case):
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
    _, result = c.census(*args,root=tmp_path)
    assert result['results'][0]['status']!='distinct_labelled_pair'
    assert 'secret' not in json.dumps(result)


@pytest.mark.parametrize('bad', ['none', 'orphan', 'reused', 'stale', 'missing', 'changed_page', 'store'])
def test_private_intake_requires_both_current_independent_receipts(tmp_path, monkeypatch, bad):
    from test_capture_bindings import case, run, store, bindings
    from white_list_archive.acquisition import intake_evidence

    catalog, pins, payload = case(tmp_path, 'html' if bad == 'changed_page' else 'pdf')
    if bad == 'changed_page':
        from hashlib import sha256
        for pin in pins:
            key = pin['url']
            payload[key] = payload[key].replace(b'<table>', b'<table><tr><td>test</td></tr>')
            pin.update(byte_size=len(payload[key]), sha256=sha256(payload[key]).hexdigest())
        (tmp_path / bindings.BINDINGS).write_text(json.dumps(dict(schema_version=1, bindings=pins)))
    robot = bindings.enrol(catalog, tmp_path)['robots'][0]
    evidence = store()
    old = run(tmp_path, evidence, robot, payload)
    url = pins[0]['url']
    if bad == 'changed_page':
        payload[url] = payload[url].replace(b'<table>', b'<!-- fresh token --><table>')
    report = run(tmp_path, evidence, robot, payload, old)
    res = report['resources'][url]
    if bad == 'orphan':
        res.pop('reviewed_capture_history')
    if bad == 'stale':
        res['reviewed_capture_history'][0]['checked_at'] = old['checked_at']
    if bad == 'reused':
        res['reviewed_capture_history'][0]['capture_id'] = res['capture_ids'][0]
    if bad == 'missing':
        res['capture_ids'] = []
    if bad == 'store':
        evidence = None
    private = {}
    out = intake_evidence.readback(robot, report, evidence, private)
    if bad == 'none':
        assert out == {'status': 'receipts_verified'}
        assert len({p['capture_id'] for p in private.values()}) == 4
    elif bad == 'changed_page':
        assert out['status'] == 'html_changed' and out['comparison']['listed']['tables_equal']
    else:
        assert out == {'status': 'readback_unverified'}
    assert not any(word in json.dumps(out) for word in ('capture_id','sha256','http','token','Imprese'))


def test_html_equality_is_separate_from_a_physical_review():
    from white_list_archive.acquisition.intake_evidence import _table_review
    from white_list_archive.acquisition.la_spezia_archive_preflight import _HEADER_CONTRACTS
    head = ''.join(f'<td>{x}</td>' for x in _HEADER_CONTRACTS['applicant'])
    body = ('<html>Ultimo aggiornamento 3 dicembre 2026<table><tr>' +head+
            '</tr><tr><td>private text</td><td>address</td><td></td><td>00000000000</td>'
            '<td>Sez. 1</td><td>08/11/2026</td><td>unknown</td></tr></table></html>').encode()
    report = _table_review(body, 'applicant', '2026-12-13T00:00:00Z', 2)
    assert report['page_update_marker'] == '2026-12-03' and not report['edition_approved']
    assert report['attributable'] == report['outcomes'] == 1
    assert 'private' not in str(report) and 'unknown' not in str(report)
    assert _table_review(body, 'applicant', '2026-12-13T00:00:00Z', 3) == {'status': 'inconsistent_row_count'}

@pytest.mark.parametrize('authority,label,expected', [
    ('treviso', 'elenco delle imprese in attesa di iscrizione nella white list', 'applicant'),
    ('latina', 'elenco generale dei fornitori', 'listed'),
    ('treviso', 'elenco generale dei fornitori', None),
    ('latina', 'elenco delle imprese in attesa di iscrizione nella white list', None),
    (None, 'elenco generale dei fornitori', None),
    (None, 'elenco delle imprese in attesa di iscrizione nella white list', None),
    ('treviso', 'elenco delle imprese in attesa di iscrizione nella white list.pdf', None),
    ('treviso', 'modello per imprese in attesa di iscrizione nella white list', None),
    ('latina', 'elenco generale dei fornitori.pdf', None),
])
def test_exact_authority_attachment_label_aliases(authority, label, expected):
    assert c.classify(label, authority) == expected
