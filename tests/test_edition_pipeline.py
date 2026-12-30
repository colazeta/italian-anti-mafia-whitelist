from copy import deepcopy
import json
from pathlib import Path
import pytest
from test_reviewed_publication_isolation import script

pipeline = script('edition_pipeline')
review = 'https://github.com/colazeta/italian-anti-mafia-whitelist/actions/runs/30/job/42'


def test_conversion_unique_versions_not_rechecks():
    sample = dict(authority='sample', register='ordinary', originals={'listed':'a'*64, 'applicant':'b'*64},
                  stages=['verified','acquired'])
    done = dict(sample, stages=['live','approved','validated'])
    other = dict(sample, originals={'applicant':'d'*64,'listed':'a'*64})
    result = pipeline.metrics([sample,sample,other,done,done])
    assert [result[k] for k in ('acquired','verified','validated','approved','live','backlog')] == [2,2,1,1,1,1]
    assert result['validation']['ratio'] == 0.5 and result['publication']['ratio'] == 1
    assert pipeline.metrics([])['publication']['ratio'] is None
    with pytest.raises(ValueError):
        pipeline.metrics([done])
    with pytest.raises(ValueError):
        pipeline.metrics([dict(sample,stages=['acquired','live'])])


def test_registers_and_branches_are_independent():
    scope = dict(source_key='s', population_scope='listed_and_applicant')
    assert pipeline.selected_route([scope],{'s':'inspect_changed_original'}) == 'review_combined'
    assert pipeline.selected_route([dict(scope,resources={'one':{}})],{'s':'check_bundle'}) == 'verify_bundle_members'
    assert pipeline.selected_route([scope],{}) == 'recover_original_check'
    assert pipeline.selected_route([dict(scope,population_scope='listed')],{}) == 'review_population_scope'
    assert pipeline.edition_key('a','reg1',{'listed_and_applicant':'d'*64}) != (
        pipeline.edition_key('a','reg2',{'listed_and_applicant':'d'*64}))


def test_pinned_sheet_route_never_opens_attachment_review_or_credits_an_edition():
    pair = [s for s in json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']
            if s['authority_key'] == 'lodi']
    checks = [dict(source=s['source_key'], check='review_pinned_csv_redirect') for s in pair]
    census = dict(report_verified=True, selector='s', revision='rev', roster=1, gaps=0,
                  selected_refresh=dict(series_checks=checks),
                  replacements=dict(results={'lodi': dict(state='review_replacement_pair')}))
    result, packets = pipeline.plan(census, 'rev', dict(release_tag='s'), dict(sources=pair),
                                    dict(robots={'lodi': {}}), dict(robots=[dict(authority_key='lodi')]), [], review)
    item, = result['work']
    assert item['action'] == 'review_pinned_csv_redirect' and not packets
    assert item['reconciliation']['distribution'] is False
    assert all(f not in item for f in ('version', 'originals', 'verified', 'binding_sha256'))
    states = {r['source']:r['check'] for r in checks}
    for wrong in ('authority_key', 'register_key', 'resources'):
        assert pipeline.selected_route([dict(s, **{wrong: 'other'}) for s in pair], states) == 'recover_original_check'
    states['lodi-listed'] = 'check_redirect'
    assert pipeline.selected_route(pair, states) == 'recover_original_check'


def fixture():
    sources = json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']
    robots = json.loads(Path('data/source_registry/prefecture_robots.json').read_bytes())['robots']
    pair = [s for s in sources if s['authority_key'] == 'brescia']
    robot, = [r for r in robots if r['authority_key']=='brescia']
    now = '2099-12-02T13:00:00+00:00'
    snapshot = dict(authority_key='brescia', status='changed', checked_at=now,
                    last_successful_check_at=now, captured_urls=[], discovered_documents=[], resources={})
    hint = dict(state='review_replacement_pair', originals={}, document_checks={})
    for i,src in enumerate(pair):
        sha = ('ab'[i])*64
        role = src['population_scope']
        url = f'https://prefettura.interno.gov.it/sites/default/files/0/2099-12/test-{i}.xlsx'
        hint['originals'][role] = sha
        hint['document_checks'][role] = dict(candidate_date='2099-12-01',
                                               date_signal='concordant',comparison='different_tokens')
        snapshot['captured_urls'].append(url)
        snapshot['discovered_documents'].append(url)
        snapshot['resources'][url] = dict(role='candidate', resolved_url=url, sha256=sha, byte_size=100,
            last_checked_at=now, archived_sha256=sha, source_keys=[],capture_ids=[str(i)],
            capture_history=[dict(source_key='brescia-robot-discovery',sha256=sha,byte_size=100,
                             http_status=200,capture_id=str(i))])
    return pair, hint, snapshot, robot


def test_binding_proposal_does_not_change_selection(tmp_path):
    pair, candidate, state, robot = fixture()
    before = deepcopy(robot)
    rows = pipeline.binding_packet(pair,candidate,state,robot,review)
    assert robot == before
    assert len(rows)==2 and all(r['review_url']==review for r in rows)
    out = tmp_path/'pins.json'
    packets = dict(brescia=rows)
    with pytest.raises(ValueError):
        pipeline.write_review_packet('0'*64,'brescia',packets,out)
    pipeline.write_review_packet(pipeline.digest(rows),'brescia',packets,out)
    assert json.loads(out.read_bytes())==rows
    with pytest.raises(FileExistsError):
        pipeline.write_review_packet(pipeline.digest(rows),'brescia',packets,out)


@pytest.mark.parametrize('bad',['shared','unread','date','role','ambiguous','redirect','stale','prior'])
def test_binding_proposal_rejects_mixed_inputs(bad):
    pair, hint, state, robot = fixture()
    url = state['captured_urls'][0]
    if bad == 'shared':
        hint['originals']['listed'] = hint['originals']['applicant']
    elif bad == 'unread':
        state['resources'][url]['capture_history'].clear()
    elif bad == 'date':
        hint['document_checks']['listed']['candidate_date']='2020-01-02'
    elif bad == 'role':
        state['resources'][url]['source_keys']=['different']
    elif bad == 'ambiguous':
        state['discovered_documents'].append(url)
    elif bad == 'redirect':
        state['resources'][url]['resolved_url'] = url+'2'
    elif bad == 'stale':
        state['last_successful_check_at'] = None
    elif bad == 'prior':
        pair[0]['sha256']='e'*64
    with pytest.raises(ValueError):
        pipeline.binding_packet(pair,hint,state,robot,review)


def test_all_territories_receive_one_or_more_scoped_routes_without_writes():
    national = json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())
    catalog = json.loads(Path('data/source_registry/prefecture_robots.json').read_bytes())
    keys = {r['authority_key'] for r in catalog['robots']}
    covered = {s['authority_key'] for s in national['sources']}
    missing = [dict(authority=k,action='resolve_population_roles') for k in keys-covered]
    checks = [dict(source=s['source_key'],check='same_bytes_at_selected_url') for s in national['sources']]
    census = dict(report_verified=True,selector='s',revision='rev',roster=len(keys),gaps=len(missing),
                  selected_refresh=dict(series_checks=checks),replacements=dict(results={}))
    args = ('rev',dict(release_tag='s'),national,dict(robots=dict.fromkeys(keys)),catalog,missing,review)
    result, packets = pipeline.plan(census,*args)
    assert not packets and {w['authority'] for w in result['work']} == keys and len(keys)==106
    assert len(result['work']) == result['selected_registers'] + len(missing)
    assert all(w['reconciliation']['distribution'] is False for w in result['work'])
    assert {w['authority'] for w in result['work']
            if w['reconciliation']['next_action'] == 'verify_partitions'} == keys-covered
    for change in (dict(report_verified=False),dict(revision='wrong'),dict(selector='old')):
        with pytest.raises(ValueError):
            pipeline.plan(dict(census,**change),*args)


def test_sector_scope_is_kept_for_cagliari_successor_only():
    scope = dict(sector_scope='requested_sectors',series_url='https://example.org/a')
    pin = dict(authority_key='cagliari',source_key='cagliari-applicants',population_scope='applicant',
               replaces_sha256='1'*64,landing_url=scope['series_url'])
    check = pipeline.bindings._scope_matches
    assert check(scope,pin)
    for wrong in [dict(authority_key='other'),dict(source_key='other'),dict(landing_url='https://example.org/b'),
                  dict(population_scope='listed')]:
        assert not check(scope,dict(pin,**wrong))
    del pin['replaces_sha256']
    assert not check(scope,pin)


def test_cohort_and_credit_are_separate_for_each_product():
    history = pipeline.load_cohorts()
    docs = [x for x in pipeline.load_progress() if x['trial']=='brescia-2026-12-15']
    assert len(docs) == 1
    cohort = [x for x in history if x['version']==docs[0]['version']]
    assert cohort and cohort[0]['verified']
    progress = pipeline.progress(cohort+cohort,docs)
    for name in ('companies','aggregates','register'):
        assert progress[name]['acquired'] == progress[name]['validated'] == 1
    for name in ('companies','aggregates'):
        assert progress[name]['approved'] == progress[name]['live'] == 1
    if not docs[0]['products'].get('register'):
        assert progress['register']['live'] == progress['register']['approved'] == 0
    before = deepcopy(docs)
    decision = before[0]['products']['companies']
    del decision['verified_files'], decision['live_job']
    partial = pipeline.progress(cohort,before)['companies']
    assert partial['approved'] == 1 and partial['live'] == 0


@pytest.mark.parametrize('bad',['version','trial_hash','files','aggregate','companies','trial_job','decision'])
def test_forged_or_incomplete_credit_is_rejected(bad):
    doc, = [x for x in pipeline.load_progress() if x['trial']=='brescia-2026-12-15']
    aggregate = doc['products']['aggregates']
    if bad == 'version':
        doc['version'] = 'f'*64
    if bad == 'trial_hash':
        doc['trial_sha256'] = 'f'*64
    if bad == 'files':
        aggregate['verified_files'] = 4
    if bad == 'aggregate':
        aggregate['aggregate']['pending'] += 1
    if bad == 'companies':
        doc['products']['companies']['sha256'] = '1'*64
    if bad == 'trial_job':
        aggregate['live_job'] = doc['trial_job']
    if bad == 'decision':
        aggregate['decision'] = 'a'
    with pytest.raises(ValueError):
        pipeline.progress([], [doc])

def test_exact_draft_metadata_roundtrip():
    group, hint, state, robot = fixture()
    pins = pipeline.binding_packet(group,hint,state,robot,review)
    authority = 'brescia'
    item = dict(authority=authority,register=group[0]['register_key'],originals=hint['originals'],
                action='review_physical_profile')
    national, selector = dict(sources=group),dict(release_tag='test')
    profiles = {s['source_key']:dict(diagnostics={}) for s in group}
    versions = {s['source_key']:'2' for s in group}
    edits,changes = [],{}
    for old,pin in zip(group,pins,strict=True):
        day='2099-12-01'
        edits.append(dict(old,sha256=pin['sha256'],resource_url=pin['url'],last_source_update=day,
            reference_date=day,expected_source_rows=42,
            notes='Archive comparison. Keep the two source populations and all source exceptions separate.',
            last_source_update_basis='Explicit date on the reviewed official attachment label.'))
        status = 'listed' if old['population_scope']=='listed' else 'pending'
        changes[old['source_key']] = dict(parser=old['parser'],reference_date=day,sha256=pin['sha256'],
            count=42,statuses={status:42},records_sha256='1'*64)
    expected = script('reviewed_successors').draft(national,selector,'c'*40,edits,changes,versions)
    m = dict(authority=authority,step='review_private_draft',checks={},profiles=profiles,
             changes=changes,versions=versions,trial=expected['trial'],draft_sha256=pipeline.digest(expected))
    args = (item,group,pins,national,selector,'c'*40,hint['document_checks'])
    assert pipeline.reproduce(m,*args)==expected
    for tampered in (dict(hold='date'),dict(draft_sha256='f'*64),dict(step='review_layout')):
        with pytest.raises(ValueError):
            pipeline.reproduce(dict(m,**tampered),*args)


def test_partial_review_binds_edition_and_keeps_structural_holds():
    item = dict(authority='sample', version='a'*64)
    reasons = {'unclassified_text': 2}
    counts = dict(version=item['version'], aggregate='partial_review', distribution=False,
                  unit='physical_grid_row', companies='hold', register='hold',
                  slots=12, parsed=9, non_record_slots=1, quarantined_rows=2,
                  quarantined_pages=0, reasons=reasons)
    data = dict(authority='sample', step='review_layout', hold='review_required',
                residuals={'listed': reasons}, layout={'listed': {'grid_rows': 12}},
                partial_reconciliation={'listed': counts})
    route = pipeline.partial_route(item, data)
    assert route['roles']['listed']['denominator'] == 11 and not route['distribution']
    for change in (dict(version='b'*64), dict(slots=13), dict(distribution=True),
                   dict(parsed=True), dict(reasons={'row_reconciliation': 2})):
        modified = dict(data, partial_reconciliation={'listed': dict(counts, **change)})
        assert pipeline.partial_route(item, modified) is None


def _unlinked_case():
    page = 'https://example.org/white-list'
    source = dict(authority_key='sample', register_key='sample-ordinary', source_key='sample-combined',
                  population_scope='listed_and_applicant', sha256='1'*64, source_page_url=page,
                  resource_url='https://example.org/old.pdf', reference_date='2026-09-07')
    robot = dict(authority_key='sample', landing_pages=[page])
    snapshot = dict(authority_key='sample', status='changed', checked_at='2026-12-22T11:44:00+00:00',
                    last_successful_check_at='2026-12-22T11:44:00+00:00',
                    captured_urls=[page, source['resource_url'], 'https://example.org/new.pdf'],
                    discovered_documents=['https://example.org/new.pdf'])
    census = dict(report_verified=True, selector='s', revision='rev', roster=1, gaps=0,
                  selected_refresh=dict(series_checks=[
                      dict(source='sample-combined', check='same_bytes_at_selected_url')]),
                  replacements=dict(results={}))
    return source, robot, snapshot, census


def _only_action(source, robot, snapshot, census):
    result, packets = pipeline.plan(census, 'rev', dict(release_tag='s'), dict(sources=[source]),
                                    dict(robots={'sample': snapshot}), dict(robots=[robot]), [], review)
    assert not packets
    item, = result['work']
    return item


def test_combined_list_removed_from_its_page_is_not_reported_as_settled():
    # The superseded file still answers with the approved bytes at its old address.
    source, robot, snapshot, census = _unlinked_case()
    item = _only_action(source, robot, snapshot, census)
    assert item['action'] == 'review_unlinked_selection'
    assert item['unlinked'] == ['listed_and_applicant']
    assert item['reconciliation']['distribution'] is False
    assert 'originals' not in item and 'version' not in item
    snapshot['discovered_documents'].append(source['resource_url'])
    assert _only_action(source, robot, snapshot, census)['action'] == 'watch_selected'


@pytest.mark.parametrize('url', ['https://example.org/white-list', 'https://example.org/elenco.php',
                                 'https://sheets.example.org/pub?gid=0&output=csv'])
def test_a_source_updated_in_place_needs_no_attachment_link(url):
    source, robot, snapshot, census = _unlinked_case()
    source['resource_url'] = url
    assert _only_action(source, robot, snapshot, census)['action'] == 'watch_selected'


@pytest.mark.parametrize('bad', [dict(status='partial'), dict(status='error'), dict(checked_at=None),
                                 dict(last_successful_check_at='2026-12-21T11:44:00+00:00'),
                                 dict(captured_urls=[]), dict(authority_key='other')])
def test_incomplete_page_check_never_rests(bad):
    source, robot, snapshot, census = _unlinked_case()
    snapshot.update(bad)
    assert _only_action(source, robot, snapshot, census)['action'] == 'recover_original_check'


def test_published_december_pairs_are_credited_once_with_their_live_jobs():
    docs = pipeline.load_progress()
    live = {product: {d['trial'] for d in docs if 'live_job' in d['products'].get(product, {})}
            for product in ('companies', 'aggregates', 'register')}
    assert {'brescia-2026-12-15', 'brindisi-2026-12-18',
            'cagliari-2026-12-13', 'lucca-2026-12-15'} <= live['companies'] & live['aggregates']
    cohort = [dict(authority=c['authority'], register=c['register'], originals=c['originals'],
                   version=c['version'], verified=c['verified']) for c in pipeline.load_cohorts()]
    counts = pipeline.progress(cohort, docs)
    for product, trials in live.items():
        assert counts[product]['live'] == len(trials)
    assert counts['register']['live'] == 0


def test_product_receipts_do_not_transfer_across_channels():
    docs = [doc for doc in pipeline.load_progress() if doc['trial'] in {
        'biella-2026-12-21', 'como-2026-12-24', 'potenza-2026-12-25', 'taranto-2026-12-23'}]
    assert len(docs) == 4
    counts = pipeline.progress([], [dict(doc, products={}) for doc in docs])
    for product in ('companies', 'register', 'aggregates'):
        assert counts[product]['validated'] == 4
        assert counts[product]['approved'] == counts[product]['live'] == 0


def test_undated_pair_only_from_matching_receipts():
    pair, hint, snapshot, robot = fixture()
    for doc in snapshot['resources'].values():
        event, = doc['capture_history']
        event['captured_at'] = '2099-12-01T10:00:00Z'
        doc['capture_history'].append(dict(event, captured_at='2099-11-30T09:00:00Z'))
    for role in hint['document_checks']:
        hint['document_checks'][role] = dict(comparison='different_tokens', date_signal='no_explicit_date')
    checks = pipeline.observation_checks(pair, hint, snapshot)
    assert checks['listed']['candidate_date'] == '2099-11-30'
    assert checks['applicant']['date_signal'] == 'observation'
    assert len(pipeline.binding_packet(pair, hint, snapshot, robot, review)) == 2
    assert 'candidate_date' not in hint['document_checks']['listed']
    with pytest.raises(ValueError):
        pipeline.observation_checks(pair, hint, dict(snapshot, status='partial'))
    for field, value in [('date_signal','review_dates'), ('comparison','unverified'),
                         ('date_signal','observation'), ('candidate_date','2099-11-28')]:
        bad = deepcopy(hint)
        bad['document_checks']['listed'][field] = value
        with pytest.raises(ValueError):
            pipeline.observation_checks(pair, bad, snapshot)
    next(iter(snapshot['resources'].values()))['capture_history'] = []
    with pytest.raises(ValueError):
        pipeline.observation_checks(pair, hint, snapshot)


def test_mixed_attachment_cannot_be_proposed_as_one_population():
    pair, candidate, state, robot = fixture()
    old = candidate['originals']['listed']
    mixed = '466a6c87f281dd8f98935dcd563c7085ac14793bc62ac5b037590f7f782fec70'
    candidate['originals']['listed'] = mixed
    with pytest.raises(ValueError,match='Mixed attachment'):
        pipeline.binding_packet(pair,candidate,state,robot,review)
    checks = [dict(source=s['source_key'],check='same_bytes_at_selected_url') for s in pair]
    census = dict(report_verified=True,selector='s',revision='rev',roster=1,gaps=0,
                  selected_refresh=dict(series_checks=checks),replacements=dict(results={'brescia':candidate}))
    args = ('rev',dict(release_tag='s'),dict(sources=pair),dict(robots={'brescia':state}),
            dict(robots=[robot]),[],review)
    decision, proposals = pipeline.plan(census,*args)
    item, = decision['work']
    assert not proposals and item['action'] == 'review_population_scope'
    assert item['reason'] == 'mixed_attachment' and not item['verified']
    assert not item['reconciliation']['distribution']
    candidate['originals']['listed'] = old
    assert pipeline.plan(census,*args)[1]['brescia']


def test_mixed_attachment_cannot_be_restored_from_earlier_proposal(tmp_path):
    pair, candidate, state, robot = fixture()
    pins = pipeline.binding_packet(pair,candidate,state,robot,review)
    pins[0]['sha256'] = '466a6c87f281dd8f98935dcd563c7085ac14793bc62ac5b037590f7f782fec70'
    out = tmp_path/'pins.json'
    with pytest.raises(ValueError,match='Mixed attachment'):
        pipeline.write_review_packet(pipeline.digest(pins),'brescia',dict(brescia=pins),out)
    assert not out.exists()
    with pytest.raises(ValueError,match='Mixed attachment'):
        script('reviewed_successors').draft({}, {}, 'c'*40, pins, {}, {})


def test_past_measurement_does_not_override_population_review(monkeypatch):
    doc, = [x for x in pipeline.load_progress() if x['trial']=='brescia-2026-12-15']
    path = Path('data/publication/archive_trials')/(doc['trial']+'.json')
    source = json.loads(path.read_bytes())['config']['sources'][0]
    monkeypatch.setitem(pipeline.population_scope.EXCLUDED_ROLES,source['sha256'],{source['population_scope']})
    with pytest.raises(ValueError,match='Mixed attachment'):
        pipeline.progress([], [doc])


def test_matera_population_scope_includes_applications_and_updates():
    scope = pipeline.population_scope
    mixed = '466a6c87f281dd8f98935dcd563c7085ac14793bc62ac5b037590f7f782fec70'
    requests = 'd9eaa4e4a46d479bad8a04346a092a89b0208b12773e58095226cfc0d54649fb'
    assert scope.needs_review(dict(listed=mixed, applicant=requests))
    assert scope.needs_review(dict(listed='a'*64, applicant=mixed))
    assert scope.needs_review(dict(listed=requests, applicant='b'*64))
    assert not scope.needs_review(dict(listed='a'*64, applicant=requests))
    assert not scope.needs_review(dict(listed_and_applicant=mixed))
    with pytest.raises(ValueError,match='Mixed attachment'):
        scope.require_compatible([dict(population_scope='listed',resources={'part':dict(sha256=mixed)})])


def test_reviewed_populations_in_bindings_trials_and_selection():
    check = pipeline.population_scope.require_compatible
    check(json.loads(pipeline.bindings.BINDINGS.read_bytes())['bindings'])
    path = Path('data/publication')
    check(json.loads((path/'multi_prefecture_pilot.json').read_bytes())['sources'])
    for trial in (path/'archive_trials').glob('*.json'):
        check(json.loads(trial.read_bytes())['config']['sources'])


def test_december_29_pairs_keep_both_roles_without_inheriting_product_credit():
    batch = json.loads(Path('docs/operations/edition-cohorts/2026-12-29.json').read_bytes())
    expected = {
        'catanzaro': '7d711c5751623d9f2f48626a2ba158a46c1bfadd8283e8a2af008fb8b08b4559',
        'lucca': '20e96621d432fce15427bef9b171637e38bc1e32f092d99505962263cf3f20d4',
        'roma': '05929f78cccbad00a70bd3775bd01b615d5197a6169f28e00b68386cf5b6394d',
        'siracusa': 'c055704799166673962e15d0116faeabb2e986ebf24082c9d7334a1302fb120a',
        'viterbo': '750da2016ac8aa29e1b34e7f9687591fc503e1b3b8598c9ee8f0eb648d03d3e3',
    }
    rows = batch['editions']
    assert len(rows) == len(expected)
    assert {r['authority']: pipeline.edition_key(r['authority'], r['register'], r['originals'])
            for r in rows} == expected
    assert all(r['verified'] is (r['authority'] == 'lucca') for r in rows)
    entries = [dict(r, version=expected[r['authority']]) for r in rows]
    for product in pipeline.progress(entries + entries, []).values():
        assert (product['acquired'], product['verified']) == (5, 1)
        assert (product['validated'], product['approved'], product['live']) == (0, 0, 0)


def test_catanzaro_december_30_is_distinct_without_product_credit():
    folder = Path('docs/operations/edition-cohorts')
    previous = json.loads((folder / '2026-12-29.json').read_bytes())
    old = next(r for r in previous['editions'] if r['authority'] == 'catanzaro')
    batch = json.loads((folder / '2026-12-30.json').read_bytes())
    row, = batch['editions']
    assert row['authority'] == old['authority']
    assert row['register'] == old['register']
    assert set(row['originals']) == {'applicant', 'listed'}
    assert all(value != old['originals'][role] for role, value in row['originals'].items())
    assert row['verified'] is False
    entries = [dict(r, version=pipeline.edition_key(r['authority'], r['register'], r['originals']))
               for r in (old, row)]
    assert entries[1]['version'] == 'd747da1275fbcc2b4d9bde0d162f563e616609e88c48a3aa82b9ddaab61be732'
    for product in pipeline.progress(entries + entries, []).values():
        assert (product['acquired'], product['verified']) == (2, 0)
        assert (product['validated'], product['approved'], product['live']) == (0, 0, 0)
