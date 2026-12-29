from hashlib import sha256
from copy import deepcopy
from urllib.parse import urlsplit
from uuid import UUID

import pytest

from test_reviewed_publication_isolation import script

q=script('refresh_queue')
BEFORE='2026-09-27'
WHEN='2026-12-13T04:30:45+00:00'
URL='https://agency.it/list'
SOURCE='potenza-combined'
RAW=b'private original'
SHA=sha256(RAW).hexdigest()


def example():
    s=dict(source_key=SOURCE,sha256='a'*64,reference_date=BEFORE)
    old=dict(prefectures=[dict(authority_key='potenza',selected_public_sources=[s])])
    cfg=dict(s,authority_key='potenza',resource_url=URL)
    body=dict(capture_id=str(UUID(int=4)),sha256=SHA,byte_size=len(RAW),captured_at=WHEN,
              source_key=SOURCE,reference_date=None,content_type='application/json',http_status=200)
    entry=dict(role='source',resolved_url=URL,source_keys=[SOURCE],sha256=SHA,archived_sha256=SHA,
               byte_size=len(RAW),content_type=body['content_type'],last_checked_at=WHEN,
               capture_ids=[body['capture_id']],capture_history=[body])
    robot=dict(authority_key='potenza',status='unchanged',checked_at=WHEN,last_successful_check_at=WHEN,
               resources={URL:entry},captured_urls=[URL])
    return old,[cfg],dict(potenza=robot),{}


def test_current_unchanged_check_can_still_differ_from_selected_registry():
    args=example()
    result=q.plan(*args)
    assert result['inspect'][0]['authority']=='potenza' and result['updates_verified']==0
    assert URL not in str(result) and SHA not in str(result) and 'capture_id' not in str(result)
    args[3][SOURCE]=('2026-12-01',SHA)
    assert q.plan(*args)['checks']==dict(company_decision_exists=1)
    args[3][SOURCE]=('2026-12-01','b'*64)
    assert q.plan(*args)==result
    args[1][0]['reference_date']='2026-11-03'
    with pytest.raises(ValueError):
        q.plan(*args)


@pytest.mark.parametrize('bad,status',[
    ('redirect','check_redirect'),('partial','incomplete_check'),('archive','check_archive'),
    ('another_key','check_archive'),('old','check_archive'),('missing','check_current_route'),
    ('duplicate','check_archive'),('stale','check_archive')])
def test_unqualified_check_never_enters_inspection(bad,status):
    args=example()
    robot=args[2]['potenza']
    r=robot['resources'][URL]
    if bad=='redirect':r['resolved_url']=URL+'?new'
    if bad=='partial':robot['status']='partial'
    if bad=='archive':r['archived_sha256']='a'*64
    if bad=='another_key':r['capture_history'][0]['source_key']='another'
    if bad=='old':r['capture_history'][0]['captured_at']='2026-10-12T00:00:00Z'
    if bad=='missing':robot['resources'].clear()
    if bad=='duplicate':r['capture_history']*=2
    if bad=='stale':r['capture_ids']=[]
    result=q.plan(*args)
    assert not result['inspect'] and result['checks']=={status:1}


def test_route_related_populations_together_without_claiming_an_update():
    args=example()
    other=deepcopy(args[1][0])
    other.update(resource_url=URL+'-old',source_key='paired')
    args[1].append(other)
    args[0]['prefectures'][0]['selected_public_sources'].append(other)
    row,=q.plan(*args)['inspect']
    assert {s['check'] for s in row['series']}=={'inspect_changed_original','check_current_route'}


def test_profile_never_leaks_extra_fields_or_approves_a_probe(monkeypatch):
    from white_list_archive.acquisition import potenza_refresh
    monkeypatch.setattr(potenza_refresh,'inspect',lambda _:dict(listed=2,unknown="secret",publication_approved=True))
    assert q.profile(SOURCE,RAW)==dict(listed=2)
    monkeypatch.setattr(potenza_refresh,'inspect',lambda _:dict(listed='secret'))
    with pytest.raises(ValueError,match='Invalid profile'):
        q.profile(SOURCE,RAW)


def test_mime_parameters_and_two_source_keys_do_not_hide_an_edition():
    args=example()
    r=args[2]['potenza']['resources'][URL]
    r['source_keys'].append('another')
    r['capture_ids'].append(str(UUID(int=5)))
    body=r['capture_history'][0]
    body['content_type']='application/json; charset=UTF-8'
    r['capture_history'].append(dict(body,capture_id=str(UUID(int=5)),source_key='another'))
    assert q.plan(*args)['checks']==dict(inspect_changed_original=1)
    r['content_type']='text/html'
    assert q.plan(*args)['checks']==dict(check_archive=1)


def test_pinned_refresh_rechecks_bytes_and_retains_only_private_receipts(monkeypatch):
    from white_list_archive.acquisition import paired_discovery
    args=example()
    monkeypatch.setattr(q,'current',lambda *_:q.plan(*args))
    monkeypatch.setattr(q,'PROFILES',{SOURCE:('potenza',SHA)})
    monkeypatch.setattr(q.Path,'read_bytes',lambda _:q.json.dumps(dict(sources=args[1])).encode())
    monkeypatch.setattr(q,'profile',lambda key,raw:dict(observations=5))
    monkeypatch.setattr(paired_discovery,'_verify',lambda *a:(RAW,dict(sha256=SHA,secret='private')))
    state=dict(robots=args[2])
    private,out=q.inspect_refresh(args[0],state,None)
    assert private[SOURCE]['secret']=='private' and 'private' not in str(out)
    assert out['profiles'][SOURCE]==dict(state='diagnostic_only',counts=dict(observations=5))
    assert out['approvals']==out['publications']==0
    monkeypatch.setattr(paired_discovery,'_verify',lambda *a:(RAW+b'!',dict(sha256=SHA)))
    private,out=q.inspect_refresh(args[0],state,None)
    assert private=={} and out['profiles'][SOURCE]==dict(state='unverified')


def test_potenza_signatures_are_bound_to_counts_dates_and_entire_response(monkeypatch):
    from test_potenza_refresh import row
    statuses = dict(listed=272,pending=376,renewal_update_in_progress=410)
    rows = [row(i+1, stato_richiesta="1" if i<376 else "2",agg_incorso="1" if i>=648 else "0")
            for i in range(1058)]
    raw = q.json.dumps(dict(Result="OK",Records=rows,TotalRecordCount=1058)).encode()
    digest = sha256(raw).hexdigest()
    monkeypatch.setitem(q.PROFILES,'potenza-combined',('potenza',digest))
    counts = q.profile(SOURCE,raw)
    assert counts['complete'] and all(counts[k]==v for k,v in statuses.items())
    source=next(s for s in q.json.loads(q.Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']
                if s['source_key']==SOURCE)
    meta=dict(sha256=digest,captured_at=WHEN)
    out=q._potenza_signatures(source,meta,raw,counts)
    assert len(out['public_records_sha256']) == len(out['semantic_sha256']) == 64
    assert b'PRIVATE' not in str(out).encode() and not out['publication_approved']
    for changed, body, totals in [(meta,raw+b' ',counts),(meta,raw,dict(counts,listed=270)),
                                 (dict(meta,captured_at='2026-12-12T12:00:00Z'),raw,counts)]:
        with pytest.raises(ValueError):
            q._potenza_signatures(source,changed,body,totals)


def test_potenza_requires_prior_independent_body(monkeypatch):
    from white_list_archive.acquisition import paired_discovery
    args=example()
    src=args[1][0]
    robot=args[2]['potenza']
    previous=robot['resources'][URL]['capture_history'][0]
    previous['captured_at']='2026-12-12T12:00:00Z'
    other=dict(previous,captured_at=WHEN,capture_id=str(UUID(int=100)))
    monkeypatch.setattr(paired_discovery,'_verify',lambda *a:(RAW,{'receipt':True}))
    private={}
    q._potenza_repeat(robot,src,other,RAW,None,private)
    assert private['potenza_previous']=={'receipt':True}
    with pytest.raises(ValueError):
        q._potenza_repeat(robot,src,previous,RAW,None,{})
    with pytest.raises(ValueError):
        q._potenza_repeat(robot,src,other,RAW+b'!',None,{})


def test_series_check_queue_distinguishes_check_time_from_edition():
    args = example()
    row, = q.plan(*args)['series_checks']
    assert row == dict(authority='potenza', source=SOURCE, selected_date=BEFORE,
                       check='inspect_changed_original', authority_status='unchanged',
                       authority_checked_at=WHEN, authority_last_successful_check_at=WHEN,
                       resource_last_checked_at=WHEN)
    assert URL not in str(row) and SHA not in str(row) and 'capture_id' not in str(row)


def test_partial_authority_does_not_refresh_a_stale_resource():
    args = example()
    robot = args[2]['potenza']
    earlier = '2026-12-12T04:30:45+00:00'
    robot.update(status='partial', last_successful_check_at=earlier)
    robot['resources'][URL]['last_checked_at'] = earlier
    row, = q.plan(*args)['series_checks']
    assert row['check'] == 'incomplete_check'
    assert row['authority_checked_at'] == WHEN
    assert row['authority_last_successful_check_at'] == earlier
    assert row['resource_last_checked_at'] == earlier
    assert row['selected_date'] == BEFORE


@pytest.mark.parametrize('bad', ['redirect', 'wrong_key', 'bundle', 'future', 'naive', 'unknown_authority'])
def test_resource_check_time_is_never_imputed(bad):
    args = example()
    robot = args[2]['potenza']
    entry = robot['resources'][URL]
    if bad == 'redirect':
        entry['resolved_url'] = URL + '?new'
    if bad == 'wrong_key':
        entry['source_keys'] = ['unrelated']
    if bad == 'bundle':
        args[1][0]['resources'] = {'component': {}}
    if bad == 'future':
        entry['last_checked_at'] = '2026-12-14T04:30:45+00:00'
    if bad == 'naive':
        entry['last_checked_at'] = '2026-12-13T04:30:45'
    if bad == 'unknown_authority':
        robot['authority_key'] = 'other'
    row, = q.plan(*args)['series_checks']
    assert row['resource_last_checked_at'] is None
    assert row['selected_date'] == BEFORE
    assert URL not in str(row)


def lodi_pair():
    from white_list_archive.parsers.reviewed_mutable import PINS
    sources = [s for s in q.json.loads(q.Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']
               if s['authority_key'] == 'lodi']
    ledger = dict(prefectures=[dict(authority_key='lodi', selected_public_sources=[
        {f: s[f] for f in ('source_key', 'reference_date', 'sha256')} for s in sources])])
    robot = dict(authority_key='lodi', mode='capture', population_mapping_reviewed=True,
                 status='changed', checked_at=WHEN, last_successful_check_at=WHEN, resources={},
                 captured_urls=[], errors=[], pending_urls=[], pending_queue=[])
    for i, s in enumerate(sources):
        key, _, size, sha = PINS[s['parser']]
        url = s['resource_url']
        requested = urlsplit(url)
        destination = ('https://doc-aa-42-sheets.googleusercontent.com/pub/test/token/123/456/*/e@'
                       + requested.path.split('/')[-2] + '?' + requested.query)
        item = dict(source_key=key, sha256=sha, byte_size=size, capture_id=str(UUID(int=i+1)),
                    captured_at=WHEN, http_status=200, reference_date=None, content_type='text/csv; charset=utf-8')
        older = dict(item, capture_id=str(UUID(int=i+8)), captured_at='2026-12-01T04:30:45Z')
        robot['captured_urls'].append(url)
        robot['resources'][url] = dict(role='source', source_keys=[key], resolved_url=destination, sha256=sha,
            archived_sha256=sha, byte_size=size, content_type='text/csv', last_checked_at=WHEN,
            capture_ids=[item['capture_id']], capture_history=[item, older])
    return ledger, sources, {'lodi': robot}, {}


def test_pinned_lodi_exports_only_attribute_checks_without_disclosing_urls_or_receipts():
    args = lodi_pair()
    before = deepcopy(args)
    result = q.plan(*args)
    assert args == before
    assert result['checks'] == {'review_pinned_csv_redirect': 2}
    assert result['other_checks'] == {'review_pinned_csv_redirect': ['lodi-applicants', 'lodi-listed']}
    assert not result['inspect'] and result['updates_verified'] == 0
    for row in result['series_checks']:
        s = next(s for s in args[1] if s['source_key'] == row['source'])
        assert row['selected_date'] == s['reference_date'] and row['resource_last_checked_at'] == WHEN
        assert q.classify(s, args[2]['lodi'], None) == row['check']
    result_text = str(result)
    assert not any(token in result_text for token in ('https://', 'capture_id', 'sha256', 'charset'))
    for r in args[2]['lodi']['resources'].values():
        assert r['sha256'] not in result_text and r['capture_ids'][0] not in result_text
    private, out = q.replacements(args[1], result, {'robots': []}, {}, None, None)
    assert not private and out['checked_pairs'] == out['approvals'] == out['publications'] == 0


def require_redirect_review(args):
    result = q.plan(*args)
    assert result['checks'] == {'check_redirect': len(args[1])}
    assert not result['inspect'] and not result['updates_verified']
    assert all(r['resource_last_checked_at'] is None for r in result['series_checks'])


@pytest.mark.parametrize('target,change', [
    ('robot', dict(population_mapping_reviewed=False)), ('robot', dict(mode='review')),
    ('robot', dict(errors=[{}])), ('robot', dict(pending_queue=[{}])), ('robot', dict(captured_urls=[])),
    ('source', dict(population_scope='wrong')), ('source', dict(register_key='wrong')),
    ('source', dict(parser='wrong')), ('source', dict(source_page_url='https://example.org/other')),
    ('entry', dict(source_keys=['lodi-listed', 'lodi-applicants'])), ('entry', dict(resolved_url=None)),
    ('entry', dict(archived_sha256='f' * 64)), ('entry', dict(content_type='text/html')),
    ('receipt', dict(http_status=307)), ('receipt', dict(content_type='text/html')),
    ('receipt', dict(captured_at='2026-12-13T04:33:16Z')), ('receipt', dict(captured_at=WHEN[:19])),
    ('receipt', dict(source_key='other')), ('receipt', dict(capture_id='malformed')),
    ('older', dict(captured_at=WHEN)),
])
def test_an_unproven_export_never_qualifies_either_redirect(target, change):
    args = lodi_pair()
    source, robot = args[1][0], args[2]['lodi']
    entry = robot['resources'][source['resource_url']]
    receipt, older = entry['capture_history']
    dict(source=source, robot=robot, entry=entry, receipt=receipt, older=older)[target].update(change)
    require_redirect_review(args)


@pytest.mark.parametrize('old,new', [
    ('.com/', '.com.invalid/'), ('.com/', '.com:8080/'), ('https:', 'http:'), ('://', '://user@'),
    ('/pub/', '/pub/../'), ('/e@', '/e@other'), ('?', '?extra=1&'), ('?', '#fragment?'),
])
def test_pinned_csv_requires_the_reviewed_hop_sheet_and_exact_query(old, new):
    args = lodi_pair()
    entry = args[2]['lodi']['resources'][args[1][1]['resource_url']]
    entry['resolved_url'] = entry['resolved_url'].replace(old, new)
    require_redirect_review(args)


@pytest.mark.parametrize('bad', ['one_role', 'decision', 'wrong_request', 'other_sheet', 'wrong_pin',
                                 'size', 'reference_date', 'old_id', 'reused_id', 'duplicate'])
def test_unrelated_or_ambiguous_sheet_receipts_cannot_be_substituted(bad):
    args = lodi_pair()
    source, peer = args[1]
    robot = args[2]['lodi']
    url = source['resource_url']
    entry, other = (robot['resources'][s['resource_url']] for s in args[1])
    item, older = entry['capture_history']
    if bad == 'one_role':
        args[1].pop()
        args[0]['prefectures'][0]['selected_public_sources'].pop()
    elif bad == 'decision':
        args[3][peer['source_key']] = ('2026-12-01', other['sha256'])
    elif bad == 'wrong_request':
        source['resource_url'] = url + '&extra=1'
        robot['resources'][source['resource_url']] = robot['resources'].pop(url)
        robot['captured_urls'][0] = source['resource_url']
        entry['resolved_url'] += '&extra=1'
    elif bad == 'other_sheet':
        entry['resolved_url'] = other['resolved_url']
    elif bad == 'wrong_pin':
        entry['archived_sha256'] = entry['sha256'] = item['sha256'] = 'f' * 64
    elif bad == 'size':
        entry['byte_size'] = item['byte_size'] = 1
    elif bad == 'reference_date':
        item['reference_date'] = source['reference_date']
    elif bad == 'old_id':
        entry['capture_ids'] = [older['capture_id']]
    elif bad == 'reused_id':
        item['capture_id'] = entry['capture_ids'][0] = other['capture_ids'][0]
    elif bad == 'duplicate':
        older['capture_id'] = item['capture_id']
    require_redirect_review(args)


@pytest.mark.parametrize('bad', ['missing', 'duplicate', 'mapping', 'hosts', 'selected_digest', 'part'])
def test_pinned_csv_requires_reviewed_catalog_bindings(tmp_path, monkeypatch, bad):
    from white_list_archive.acquisition import prefecture_robots
    args = lodi_pair()
    catalog = q.json.loads(prefecture_robots.CATALOG.read_bytes())
    authority, = [r for r in catalog['robots'] if r['authority_key'] == 'lodi']
    if bad == 'duplicate':
        catalog['robots'].append(authority)
    elif bad == 'mapping':
        authority['population_mapping_reviewed'] = False
    elif bad == 'hosts':
        authority['allowed_hosts'] = []
    elif bad == 'selected_digest':
        authority['sources'][1]['approved_sha256'] = 'f' * 64
    elif bad == 'part':
        authority['sources'][1]['part'] = 'other'
    monkeypatch.setattr(prefecture_robots, 'CATALOG', tmp_path / 'catalog.json')
    if bad != 'missing':
        prefecture_robots.CATALOG.write_text(q.json.dumps(catalog))
    require_redirect_review(args)


def test_protected_refresh_summary_exposes_queue_without_originals(monkeypatch):
    args = example()
    monkeypatch.setattr(q, 'current', lambda *_: q.plan(*args))
    monkeypatch.setattr(q, 'PROFILES', {})
    monkeypatch.setattr(q.Path, 'read_bytes', lambda _: q.json.dumps(dict(sources=args[1])).encode())
    private, out = q.inspect_refresh(args[0], dict(robots=args[2]), None)
    assert private == {}
    assert out['review_targets'] == ['potenza']
    assert len(out['series_checks']) == out['checked_series'] == 1
    assert out['series_checks'] == q.plan(*args)['series_checks']
    assert out['approvals'] == out['publications'] == 0
    assert URL not in str(out) and SHA not in str(out) and 'capture_id' not in str(out)


def test_current_trial_bindings_and_siena_pair(monkeypatch):
    monkeypatch.syspath_prepend(str(q.Path(q.__file__).parent))
    sources = q.json.loads(q.Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']
    matched = [q._trial_source(s) for s in sources if s['authority_key'] in q.BASELINES]
    assert len(matched) == 7
    decisions = q.corporate_decisions()
    for source in matched:
        if source['authority_key'] in q.HTML_PAIRS:
            assert decisions[source['source_key']] == (source['reference_date'], source['sha256'])
    with pytest.raises(ValueError):
        q._trial_source(dict(matched[0], resource_url='https://invalid.example'))
    when, day, purpose, pins = script('successor_review').PINS['siena']
    assert day is None and purpose == 'expansion'
    assert pins[0][4].endswith('white-nuova-27.pdf') and pins[0][6] == 947909
    assert pins[1][4].endswith('white-list-iscrizione-19.doc')


def test_archive_only_comparison_without_sql(monkeypatch):
    from test_potenza_refresh import row
    from white_list_archive.acquisition import paired_discovery
    from white_list_archive.publishing import public_national_registry as registry
    monkeypatch.delenv('EVIDENCE_DATABASE_URL', raising=False)
    args = example()
    source, robot = args[1][0], args[2]['potenza']
    baseline = q.json.loads(q.Path('data/publication/archive_trials/potenza-2026-12-13.json')
                            .read_bytes())['config']['sources'][0]
    monkeypatch.setattr(q, '_trial_source', lambda _: baseline)
    raw = q.json.dumps(dict(Result='OK', Records=[row(1)], TotalRecordCount='1')).encode()
    entry = robot['resources'][URL]
    digest = sha256(raw).hexdigest()
    entry.update(sha256=digest, archived_sha256=digest, byte_size=len(raw))
    entry['capture_history'][0].update(sha256=digest, byte_size=len(raw))
    monkeypatch.setattr(paired_discovery, '_verify', lambda *_: (raw, dict(sha256=digest)))
    assert q.plan(*args)['checks'] == {'inspect_changed_original': 1}
    _, result = q._compare_trial(source, robot, None)
    assert result['state'] == 'review_changed_records' and result['observations'] == 1
    assert result['physical_census']['physical_rows'] == 1
    assert result['physical_reconciled'] and not result['reference_date_verified']
    assert 'PRIVATE' not in str(result) and not result['publication_approved']
    baseline.update(expected_source_rows=1)
    monkeypatch.setattr(registry, '_semantic_digest', lambda _: baseline['semantic_sha256'])
    assert q._compare_trial(source, robot, None)[1]['state'] == 'same_trial_records'
    original_profile = q.profile
    monkeypatch.setattr(q, 'profile', lambda key, raw: dict(original_profile(key, raw), physical_rows=2))
    mismatch = q._compare_trial(source, robot, None)[1]
    assert not mismatch['physical_reconciled'] and not mismatch['publication_approved']
    monkeypatch.setattr(q, 'profile', original_profile)
    def fail(*args):
        raise ValueError('PRIVATE')
    monkeypatch.setattr(registry, '_parse_source', fail)
    result = q._compare_trial(source, robot, None)[1]
    assert result['state'] == 'parser_review_required' and 'PRIVATE' not in str(result)
    monkeypatch.setattr(paired_discovery, '_verify', lambda *_: (raw+b'!', dict(sha256=digest)))
    with pytest.raises(ValueError):
        q._compare_trial(source, robot, None)



def test_potenza_next_boundary_authenticates_two_exact_receipts(monkeypatch):
    from white_list_archive.acquisition import paired_discovery
    args = example()
    source, robot = args[1][0], args[2]['potenza']
    source.update(authority_key='potenza')
    current = robot['resources'][URL]['capture_history'][0]
    prior = dict(current, captured_at='2026-12-12T12:00:00Z', capture_id=str(UUID(int=5)))
    robot['resources'][URL]['capture_history'].insert(0, prior)
    expected = dict(listed=1, pending=0, renewal_update_in_progress=0)
    monkeypatch.setattr(q, 'POTENZA_NEXT', (SHA, len(RAW), prior['captured_at'], WHEN, expected))
    def receipt(item):
        return dict(capture_id=item['capture_id'], sha256=SHA, byte_size=len(RAW))
    calls = []
    def verify(store, item):
        calls.append(item['state']['capture_id'])
        return RAW, receipt(item['state'])
    monkeypatch.setattr(paired_discovery, '_verify', verify)
    def sign(source, meta, raw, physical, *, boundary):
        assert meta == current and raw == RAW
        assert boundary == (SHA, '2026-12-13', expected)
        return dict(observed_on=boundary[1], publication_approved=False)
    monkeypatch.setattr(q, '_potenza_signatures', sign)
    result, proofs = q._potenza_next_comparison(source, robot, current, RAW,
                                                receipt(current), None, {})
    assert calls == [prior['capture_id']] and len(proofs) == 2
    assert result['independently_verified_receipts'] == 2
    assert not result['official_edition_date_verified'] and not result['publication_approved']
    assert 'capture_id' not in str(result) and 'private original' not in str(result)
    prior['capture_id'] = current['capture_id']
    with pytest.raises(ValueError):
        q._potenza_next_comparison(source, robot, current, RAW, receipt(current), None, {})
    prior['capture_id'] = str(UUID(int=5))
    monkeypatch.setattr(paired_discovery, '_verify', lambda *_: (b'wrong', receipt(prior)))
    with pytest.raises(ValueError):
        q._potenza_next_comparison(source, robot, current, RAW, receipt(current), None, {})


def test_potenza_uses_active_company_trial():
    reviewed = q.comparison_trial('potenza')
    assert set(reviewed['changes']) == {SOURCE}
    assert reviewed['changes'][SOURCE]['reference_date'] >= '2026-12-16'
    assert reviewed['config']['sources'][0]['population_scope'] == 'listed_and_applicant'


def test_successor_requires_two_distinct_later_days():
    src = dict(source_key=SOURCE, resource_url=URL)
    def capture(i, day):
        return dict(capture_id=str(UUID(int=i)), captured_at=f'2026-12-{day}T08:00:00Z',
                    source_key=SOURCE, sha256=SHA, byte_size=16, http_status=200, reference_date=None)
    rows = [capture(1, 16), capture(2, 17), capture(3, 17)]
    robot = dict(resources={URL: dict(capture_history=rows)})
    def boundary():
        return q._successor_boundary(src, robot, rows[1], dict(
            listed=1, pending=2, renewal_update_in_progress=3), '2026-12-16')
    with pytest.raises(ValueError):
        boundary()
    rows.append(dict(capture(4, 18), sha256='0'*64))
    with pytest.raises(ValueError):
        boundary()
    rows.extend([capture(5, 19), capture(6, 18)])
    assert boundary()[2:4] == (rows[1]['captured_at'], rows[-1]['captured_at'])
    rows.append(capture(6, 20))
    with pytest.raises(ValueError):
        boundary()
