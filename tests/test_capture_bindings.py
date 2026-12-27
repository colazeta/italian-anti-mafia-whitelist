"""Re-enrol two reviewed originals without recasting their discovery records."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from test_archive_first_replay import store
from white_list_archive.acquisition import archive_selection as selector
from white_list_archive.acquisition import capture_bindings as bindings
from white_list_archive.acquisition import prefecture_robots as robots
from white_list_archive.acquisition import rotating_coverage as rotation
from white_list_archive.acquisition.auto_transform import select_reviewed_jobs
from white_list_archive.acquisition.candidate_extract import select_candidate_jobs

HOST = 'prefettura.interno.gov.it'
BASE = 'https://' + HOST
PAGE = BASE+'/it/prefetture/oristano/'
INDEX = PAGE+'white-list'
PAGES = list(robots._ORISTANO_ROLE_PAGES)
FILES = BASE+'/sites/default/files/69/2026-12/'
REVIEW = 'https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/10/job/12'


def case(tmp_path, kind='pdf'):
    data = tmp_path / bindings.BINDINGS
    data.parent.mkdir(parents=True,exist_ok=True)
    (data.parent/'verified_primary_pages.csv').write_text(
        f'authority_key,landing_url,verification_status\noristano,{INDEX},verified\n')
    (data.parent/'source_series_inventory.csv').write_text(
        'source_series_key,authority_key,regime_code,population_scope,sector_scope,series_url\n'
        f'oristano-listed,oristano,WL-REGIME-L190-2012,listed,all,{INDEX}\n'
        f'oristano-applicants,oristano,WL-REGIME-L190-2012,applicant,all,{INDEX}\n')
    robot = dict(authority_key='oristano',landing_pages=[INDEX,*PAGES],allowed_hosts=[HOST],
                 max_depth=2,max_requests=10,time_budget_seconds=150,population_mapping_reviewed=False,sources=[])
    payload = {INDEX:b'<h1>White List</h1>'}
    pins = []
    for i, scope in enumerate(('listed','applicant')):
        title = ('Imprese iscritte','Imprese richiedenti')[i]
        url = FILES+f'elenco-{i}.{kind}'
        if kind == 'html':
            url = PAGES[i]
            payload[url] = f'<h1>{title}</h1><table></table>'.encode()
        else:
            payload[PAGES[i]] = f'<a href="{url}">{title}</a>'.encode()
            payload[url] = f'%test-{kind}-{i}'.encode()
        pins.append(dict(authority_key='oristano',source_key='oristano-'+('listed','applicants')[i],
                         population_scope=scope,landing_url=INDEX,url=url,byte_size=len(payload[url]),
                         sha256=robots.digest(payload[url]),review_url=REVIEW))
    data.write_text(json.dumps(dict(schema_version=1,bindings=pins)))
    return dict(schema_version=1,robots=[robot]), pins, payload


def run(tmp_path,evidence,robot,payload,old=None,redirect=False):
    urls = []
    def fetch(url,*args,**kwargs):
        urls.append(url)
        return dict(body=payload[url],resolved_url=url+('-other' if redirect else ''),status=200,
                    content_type='text/html' if url in robot['landing_pages'] else 'application/octet-stream')
    report = robots.run_robot(robot, old, store=evidence, work_dir=tmp_path, fetch=fetch,pause=0)
    assert len(set(urls)) == len(urls) == report['requests']
    return report


def select(tmp_path,monkeypatch,report,pins,evidence):
    monkeypatch.setattr(selector,'SERIES', (tmp_path/bindings.BINDINGS).parent/'source_series_inventory.csv')
    sources = [{k:r[k] for k in ('authority_key','population_scope','source_key','sha256')}
               | dict(resource_url=r['url'],reference_date='2020-01-01',parser='synthetic') for r in pins]
    req = dict(config=dict(sources=sources),parser_versions={s['source_key']:'1' for s in sources},
               changes={s['source_key']:{f:s[f] for f in ('parser','sha256','reference_date')} for s in sources})
    return selector.select_archive_inputs(req,dict(schema_version=1,robots={'oristano':report}),evidence)


@pytest.mark.parametrize('kind',['pdf','ods','html'])
def test_fresh_independent_receipts_are_replayable_but_are_not_parser_jobs(tmp_path,monkeypatch,kind):
    catalog,pins,payload = case(tmp_path,kind)
    evidence = store()
    base = catalog['robots'][0]
    enrolled = bindings.enrol(catalog,tmp_path)['robots'][0]
    assert 'capture_bindings' not in base and not enrolled['sources']
    old = run(tmp_path,evidence,enrolled,payload)
    assert not old['population_mapping_reviewed']
    original = deepcopy(old)
    new = run(tmp_path,evidence,enrolled,payload,old)
    assert new['population_mapping_reviewed'] and not new['publication_approved']
    assert old == original
    assert old['requests'] == new['requests']
    proof = select(tmp_path,monkeypatch,new,pins,evidence)
    assert len(proof) == 2
    for pin, binding in zip(pins,proof,strict=True):
        url = pin['url']
        item = new['resources'][url]
        assert item['role'] == ('landing' if kind == 'html' else 'candidate')
        assert item['source_keys'] == []
        assert item['capture_history'][:-1] == old['resources'][url]['capture_history']
        assert all(r['source_key']=='oristano-robot-discovery' for r in item['capture_history'])
        event, = item['reviewed_capture_history']
        assert event['source_key']==pin['source_key'] and event['reference_date'] is None
        assert event['capture_id'] not in {e['capture_id'] for e in item['capture_history']}
        assert event['capture_id']==binding['resources'][0]['capture']['capture_id']
        assert rotation._entry(new,url,item['role'],rotation.transform._capture_timestamp_utc(new['checked_at']))
    state = dict(schema_version=1,robots={'oristano':new})
    assert select_reviewed_jobs(state,{'sources':[]}) == ([],[])
    assert select_candidate_jobs(state,{'sources':[]},catalog) == ([],[])
    retired = run(tmp_path,evidence,base,payload,new)
    assert not retired['population_mapping_reviewed']
    for pin in pins:
        url = pin['url']
        assert retired['resources'][url]['reviewed_capture_history']==new['resources'][url]['reviewed_capture_history']


@pytest.mark.parametrize('bad',['changed','redirect','conflicting_link','wrong_population','discovery_id',
                               'false_key','stale','absent_history','duplicate_event','swapped_url'])
def test_replay_rejects_drift_reused_discoveries_and_cross_binding(tmp_path,monkeypatch,bad):
    catalog,pins,payload = case(tmp_path)
    robot = bindings.enrol(catalog,tmp_path)['robots'][0]
    evidence = store()
    first = run(tmp_path,evidence,robot,payload)
    url = pins[0]['url']
    if bad == 'changed':
        payload[url] += b'changed'
    if bad == 'conflicting_link':
        payload[PAGES[0]] += f'<a href="{url}">Imprese richiedenti</a>'.encode()
    report = run(tmp_path,evidence,robot,payload,first,redirect=(bad=='redirect'))
    item = report['resources'][url]
    if bad in ('changed','redirect','conflicting_link'):
        assert not report['population_mapping_reviewed'] and not item.get('reviewed_capture_history')
    else:
        event = item['reviewed_capture_history'][0]
        if bad=='wrong_population':
            event['population_scope']='applicant'
        elif bad=='discovery_id':
            event['capture_id']=item['capture_ids'][0]
        elif bad=='false_key':
            event['source_key']='oristano-applicants'
        elif bad=='stale':
            event['captured_at']='2023-01-01T10:00:00+00:00'
        elif bad=='absent_history':
            item.pop('reviewed_capture_history')
        elif bad=='duplicate_event':
            item['reviewed_capture_history'].append(deepcopy(event))
        elif bad=='swapped_url':
            pins[1]['url']=url
    with pytest.raises(ValueError):
        select(tmp_path,monkeypatch,report,pins,evidence)


@pytest.mark.parametrize('bad',['missing','authority','source_key','population_scope','review_url',
                                'byte_size','sha256','url','landing_url','parser','duplicate','shared','configured'])
def test_only_exact_closed_reviewed_pairs_enter_queue(tmp_path,bad):
    catalog,pins,_ = case(tmp_path)
    if bad=='missing':
        pins.pop()
    elif bad=='configured':
        catalog['robots'][0]['population_mapping_reviewed']=True
    elif bad=='duplicate':
        pins.append(pins[0])
    elif bad=='shared':
        pins[1]['url']=pins[0]['url']
    elif bad=='authority':
        pins[0]['authority_key']='unrelated'
    else:
        pins[0][bad] = {'url':BASE+'/it/prefetture/another/white-list','byte_size':True}.get(bad,'bad')
    (tmp_path/bindings.BINDINGS).write_text(json.dumps(dict(schema_version=1,bindings=pins)))
    with pytest.raises(ValueError):
        bindings.enrol(catalog,tmp_path)


def test_current_review_registry_is_compatible_with_approved_catalogue():
    root = Path(__file__).resolve().parents[1]
    catalog = json.loads((root / robots.CATALOG).read_bytes())
    original = deepcopy(catalog)
    enrolled = bindings.enrol(catalog,root)
    assert catalog == original
    for before, after in zip(catalog['robots'],enrolled['robots'],strict=True):
        assert before['sources']==after['sources']
        assert before['landing_pages']==after['landing_pages']
        if 'capture_bindings' in after:
            pins = after['capture_bindings']
            assert len(pins) == 2
            if before['sources']:
                assert {r['source_key']: r['replaces_sha256'] for r in pins} == {
                    s['source_key']: s['approved_sha256'] for s in before['sources']}
                assert not {p['url'] for p in pins} & {s['url'] for s in before['sources']}
            else:
                assert all('replaces_sha256' not in p for p in pins)


def publish_pair(tmp_path, catalog, pins):
    target = tmp_path/'data/publication/multi_prefecture_pilot.json'
    target.parent.mkdir()
    sources = [{k: p[k] for k in ('authority_key','source_key','population_scope')}
               | dict(register_key='oristano-ordinary') for p in pins]
    robot = catalog['robots'][0]
    robot['population_mapping_reviewed'] = True
    robot['sources'] = [dict(source_key=p['source_key'],population_scope=p['population_scope'],
                             url=p['url'],approved_sha256=p['sha256']) for p in pins]
    target.write_text(json.dumps(dict(sources=sources)))
    return target, sources


def test_new_versions_retire_only_the_matching_pair_before_selector_moves(tmp_path):
    catalog,pins,_ = case(tmp_path)
    publish_pair(tmp_path,catalog,pins)
    assert bindings.enrol(catalog,tmp_path) == catalog
    source = catalog['robots'][0]['sources'][1]
    source.update(url=FILES+'replacement.pdf',approved_sha256='e'*64)
    assert bindings.enrol(catalog,tmp_path) == catalog


@pytest.mark.parametrize('bad',['partial','role','different_owner','collision','regime','catalogue_role'])
def test_publication_conflicts_cannot_retire_a_binding(tmp_path,bad):
    catalog,pins,_ = case(tmp_path)
    target,sources = publish_pair(tmp_path,catalog,pins)
    if bad == 'partial':
        sources.pop()
    elif bad == 'role':
        sources[0]['population_scope']='applicant'
    elif bad == 'different_owner':
        sources[0]['authority_key']='other'
    elif bad == 'regime':
        for s in sources:
            s['register_key']='oristano-reconstruction'
    elif bad == 'collision':
        catalog['robots'].append(dict(authority_key='elsewhere',sources=[catalog['robots'][0]['sources'][0]]))
    elif bad == 'catalogue_role':
        catalog['robots'][0]['sources'][0]['population_scope']='applicant'
    target.write_text(json.dumps(dict(sources=sources)))
    with pytest.raises(ValueError):
        bindings.enrol(catalog,tmp_path)


@pytest.mark.parametrize('key,role,label', [
    ('latina','listed','elenco generale dei fornitori'),
    ('teramo','listed','elenco dei fornitori'),
    ('siena','listed','elenco dei fornitori, prestatori di servizi ed esecutori di lavori '
                      'non soggetti a tentativo di infiltrazione mafiosa'),
    ('treviso','applicant','elenco delle imprese in attesa di iscrizione nella white list'),
])
def test_reviewed_attachment_labels_match_in_acquisition_and_census(key, role, label):
    from test_reviewed_publication_isolation import script
    classify = script('coverage_census').classify
    assert classify(label, key) == bindings._role(label, key) == role
    assert not bindings._role(label, 'other')
    if key == 'siena':
        assert not bindings._role('elenco dei fornitori', key)
    assert not bindings._role(label+'.pdf', key)
    robot = dict(authority_key=key, landing_pages=[INDEX],
                 capture_bindings=[dict(url=FILES+'x.pdf', population_scope=role)])
    url = FILES+'x.pdf'
    one = f'<a href="{url}">{label}</a>'.encode()
    assert bindings.linked_documents(robot, one, INDEX, [url]) == {url}
    assert not bindings.linked_documents(robot, one+f'<a href="{url}">Modulo</a>'.encode(), INDEX, [url])


def test_oversize_exception_is_bound_to_one_exact_teramo_pdf():
    pin = dict(authority_key='teramo', source_key='teramo-listed', population_scope='listed',
               url=rotation.TERAMO_LISTED_URL, sha256=rotation.TERAMO_LISTED_SHA256,
               byte_size=rotation.TERAMO_LISTED_BYTES)
    assert bindings._within_bound(pin)
    for field in pin:
        assert not bindings._within_bound(dict(pin, **{field: 2_607_558 if field == 'byte_size' else 'other'}))
    previous = dict(authority_key='teramo', resources={pin['url']: dict(capture_history=[
        dict(source_key='teramo-robot-discovery', sha256=pin['sha256'], byte_size=pin['byte_size'],
             captured_at='2026-12-17T00:00:00Z', content_type='text/plain', http_status=200,
             capture_id='00112233-0000-0000-0000-000000000001')])})
    response = dict(status=200, resolved_url=pin['url'], content_type='text/plain', body=bytes(pin['byte_size']))
    assert not bindings.eligible(pin, previous, response, pin['sha256'], {pin['url']}, False)


def successor(tmp_path):
    catalog, pins, payload = case(tmp_path, 'xlsx')
    target, sources = publish_pair(tmp_path, catalog, pins)
    robot = catalog['robots'][0]
    for i, (src, current, pin) in enumerate(zip(sources, robot['sources'], pins, strict=True)):
        url = FILES + f'old-{i}.xlsx'
        payload[url] = f'old file {i}'.encode()
        digest = robots.digest(payload[url])
        pin['replaces_sha256'] = digest
        current.update(url=url, approved_sha256=digest)
        src.update(resource_url=url, sha256=digest, source_page_url=INDEX)
        payload[INDEX] += payload[PAGES[i]]
    target.write_text(json.dumps(dict(sources=sources)))
    (tmp_path / bindings.BINDINGS).write_text(json.dumps(dict(schema_version=1, bindings=pins)))
    return catalog, pins, payload


def test_separate_series_receipts_without_moving_selected_urls(tmp_path, monkeypatch):
    catalog, pins, payload = successor(tmp_path)
    base = catalog['robots'][0]
    evidence = store()
    old = run(tmp_path, evidence, base, payload)
    enrolled = bindings.enrol(catalog, tmp_path)['robots'][0]
    assert enrolled['sources'] == base['sources'] and 'capture_bindings' not in base
    new = run(tmp_path, evidence, enrolled, payload, old)
    assert new['population_mapping_reviewed'] and not new['publication_approved']
    assert len(select(tmp_path, monkeypatch, new, pins, evidence)) == 2
    for p in pins:
        doc = new['resources'][p['url']]
        assert doc['role'] == 'candidate' and doc['source_keys'] == []
        assert doc['reviewed_capture_history'][0]['source_key'] == p['source_key']
        assert doc['capture_history'][:1] == old['resources'][p['url']]['capture_history']
    assert all(new['resources'][s['url']]['role'] == 'source' for s in base['sources'])


def test_successors_expire_as_a_pair_and_reject_mixed_or_repeated_pins(tmp_path):
    catalog, pins, payload = successor(tmp_path)
    robot = bindings.enrol(catalog, tmp_path)['robots'][0]
    targets = [p['url'] for p in pins]
    assert bindings.linked_documents(robot, payload[INDEX] * 2, INDEX, targets) == set()
    assert not bindings.linked_documents(robot, payload[INDEX], PAGES[0], targets)
    pins[0]['replaces_sha256'] = 'a' * 64
    path = tmp_path / bindings.BINDINGS
    path.write_text(json.dumps(dict(schema_version=1, bindings=pins)))
    assert bindings.enrol(catalog, tmp_path) == catalog
    del pins[1]['replaces_sha256']
    path.write_text(json.dumps(dict(schema_version=1, bindings=pins)))
    with pytest.raises(ValueError):
        bindings.enrol(catalog, tmp_path)


@pytest.mark.parametrize('sha', sorted(bindings.MIXED_REGGIO))
def test_mixed_reggio_files_cannot_be_relabelled(sha):
    robot = {'allowed_hosts': ['prefettura.interno.gov.it']}
    with pytest.raises(ValueError, match='Mixed ordinary'):
        bindings._validate_pair(robot, [{'population_scope': 'listed', 'sha256': sha},
                                        {'population_scope': 'applicant'}])
    for role in ('iscritte','richiedenti'):
        assert bindings._role('elenco ditte '+role+' (naz+ricostruzione)', 'reggio-emilia') is None
