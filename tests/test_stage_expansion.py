"""Finite expansion and refresh staging with synthetic observations and fake private I/O."""
from contextlib import nullcontext
from copy import deepcopy
import hashlib
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_publication_handoff import expansion_fixture, fixture
from test_reviewed_publication_isolation import script
from white_list_archive.publishing.frozen_release import configuration_sha256


def example():
    args = expansion_fixture()
    for source in args['config']['sources']:
        source['expected_source_rows'] = 2
    args['intent']['source_config_sha256'] = configuration_sha256(args['config'])
    base = {'sources': args['config']['sources'][:-1]}
    request = {'config': {'sources': args['config']['sources'][-1:]},
               'publication': {k: v for k, v in args['intent'].items() if k != 'changes'},
               'changes': args['intent']['changes'], 'parser_versions': {'new-combined': '1'}}
    return args, base, request


def refresh_example():
    args = fixture()
    before = json.loads(args['selected_bytes'])
    base = {'sources': before['meta']['sources']}
    for source in base['sources']:
        source['expected_source_rows'] = 2
    for source in args['config']['sources']:
        source['expected_source_rows'] = 3 if source['source_key'] == 'fixture-combined' else 2
    args['intent']['source_config_sha256'] = configuration_sha256(args['config'])
    request = {'config': {'sources': args['config']['sources'][:1]},
               'publication': {k: v for k, v in args['intent'].items() if k != 'changes'},
               'changes': args['intent']['changes'], 'parser_versions': {'fixture-combined': '1'}}
    return args, base, request


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


@pytest.mark.parametrize('case', [example, refresh_example], ids=['expansion', 'same-baseline-refresh'])
def test_reviewed_change_reaches_verified_bundle_without_changing_selector(tmp_path, monkeypatch, case):
    stage = script('stage_reviewed_national_candidate')
    # The tiny fixture has no national CSV inventory. Exercise that boundary
    # separately below against the actual 106-key roster.
    monkeypatch.setattr(stage, 'companion_files', lambda *args: {})
    consumer = script('restore_protected_candidate')
    args, base, request = case()
    key, change = next(iter(request['changes'].items()))
    preserved = [s['source_key'] for s in base['sources'] if s['source_key'] != key]
    authorities = {s['authority_key'] for s in args['config']['sources']}
    monkeypatch.chdir(tmp_path)
    write_json(stage.publication_handoff.SELECTOR, args['selected_manifest'])
    write_json(stage.publication_handoff.MONITORING, args['monitoring'])
    write_json('data/publication/multi_prefecture_pilot.json', base)
    write_json('data/publication/preserved_public_sources.json', [s['source_key'] for s in base['sources']])
    write_json(stage.publication_handoff.INTENT, {'previous': True})
    write_json(request['publication']['review_document'], {})
    write_json('request.json', request)
    monkeypatch.setenv('GITHUB_RUN_ID', '123')
    monkeypatch.setenv('EVIDENCE_DATABASE_URL', 'fixture')
    monkeypatch.setattr(stage, 'private_connection', lambda url: nullcontext(None))
    monkeypatch.setattr(stage, 'StoreConfig', SimpleNamespace(from_env=lambda: SimpleNamespace(bucket='fixture')))
    monkeypatch.setattr(stage, 'client_for', lambda cfg: None)
    payload = b'{"test":true}'
    client = SimpleNamespace(get_object=lambda **kw: {'Body': BytesIO(payload)})
    monkeypatch.setattr(stage, 'EvidenceStore', lambda *args: SimpleNamespace(client=client))
    monkeypatch.setattr(stage, 'recover', lambda *a: {
        'private_manifest_sha256': hashlib.sha256(payload).hexdigest(), 'code_revision': 'a'*40})

    def restore(manifest, dest):
        assert manifest == args['selected_manifest']
        dest.mkdir()
        (dest/'registry.json').write_bytes(args['selected_bytes'])

    def project(argv):
        def arg(flag):
            return Path(argv[argv.index(flag) + 1])
        assert '--require-archived-changes' in argv
        assert arg('--release-manifest').read_bytes() == payload
        assert json.loads(arg('--source-config').read_text()) == args['config']
        assert json.loads(arg('--preserved-public-sources').read_text()) == preserved
        directory = arg('--registry-json').parent
        directory.mkdir()
        for name in stage.public_snapshot.FILES:
            (directory/name).write_bytes(name.encode())
        (directory/'registry.json').write_bytes(args['candidate_bytes'])
        write_json(directory/'prefectures.json', {
            'prefectures': [dict(r, published=r['authority_key'] in authorities)
                            for r in args['monitoring']['prefectures']],
            'meta': dict(authority_count=3, mapped_count=3, published_count=len(authorities))})
        write_json(arg('--work-dir')/f'{key}.diagnostics.json', {'public_records': change['count']})

    monkeypatch.setattr(stage.public_snapshot, 'restore', restore)
    monkeypatch.setattr(stage.public_national_build, 'main', project)
    output = tmp_path/'bundles'
    stage.stage(Path('request.json'), output)
    bundle = output/configuration_sha256(args['intent'])
    target = tmp_path/'review'
    target.mkdir()
    consumer.restore(bundle, request['changes'], target, tmp_path/'work')
    assert (target/'registry.json').read_bytes() == args['candidate_bytes']
    assert json.loads(Path(stage.publication_handoff.SELECTOR).read_text()) == args['selected_manifest']
    assert json.loads(Path('data/publication/multi_prefecture_pilot.json').read_text()) == base
    assert len(list(output.iterdir())) == 1
    proposal = tmp_path/'bundles-proposals'/bundle.name
    assert json.loads((proposal/'multi_prefecture_pilot.json').read_text()) == args['config']
    assert json.loads((proposal/'incremental_release_intent.json').read_text()) == args['intent']
    assert json.loads((proposal/'preserved_public_sources.json').read_text()) == preserved
    assert json.loads(Path(stage.publication_handoff.INTENT).read_text()) == {'previous': True}
    assert {p.name for p in proposal.iterdir()} == {
        'preserved_public_sources.json', 'multi_prefecture_pilot.json', 'incremental_release_intent.json'}
    # An identical request produces just one handoff. Once applied by the
    # configuration PR, a new main run must still verify the bundle.
    stage.stage(Path('request.json'), output)
    assert len(list(output.iterdir())) == 1
    assert list(proposal.parent.iterdir()) == [proposal]
    for path in proposal.iterdir():
        write_json(Path('data/publication')/path.name, json.loads(path.read_text()))
    stage.stage(Path('request.json'), tmp_path/'next')
    assert (tmp_path/'next'/bundle.name).is_dir()
    assert not (tmp_path/'next-proposals').exists()


def test_conflicting_input_proposal_is_not_overwritten(tmp_path):
    stage = script('stage_reviewed_national_candidate')
    args, _, _ = refresh_example()
    output = tmp_path/'review'
    proposal = tmp_path/'review-proposals'/configuration_sha256(args['intent'])
    write_json(proposal/'preserved_public_sources.json', ['wrong-scope'])
    with pytest.raises(ValueError, match='Conflicting review inputs'):
        stage.propose_review_inputs(output, args['intent'], args['config'], ['other-combined'])
    assert json.loads((proposal/'preserved_public_sources.json').read_text()) == ['wrong-scope']


def test_split_populations_and_repeated_config_preserve_source_order():
    args, base, request = example()
    stage = script('stage_reviewed_national_candidate')
    combined = request['config']['sources'][0]
    split = [dict(combined, source_key='new-' + role, population_scope=role) for role in ('listed', 'applicant')]
    request['config']['sources'] = split
    request['parser_versions'] = {s['source_key']: '1' for s in split}
    request['changes'] = {s['source_key']: {} for s in split}
    original = deepcopy(base)
    proposed, updates = stage.reviewed_config(base, request, args['monitoring'])
    assert base == original
    assert proposed['sources'] == base['sources'] + split
    assert list(updates) == ['new-listed', 'new-applicant']
    assert stage.reviewed_config(proposed, request, args['monitoring']) == (proposed, updates)


@pytest.mark.parametrize('bad', [
    'undeclared', 'wrong', 'duplicate_authority', 'duplicate_key', 'unknown', 'incomplete', 'mixed',
    'collision', 'extended', 'edited', 'metadata', 'unreviewed', 'missing_version', 'different_registers',
])
def test_expansion_stops_before_private_io_for_invalid_scope(bad):
    stage = script('stage_reviewed_national_candidate')
    args, base, request = example()
    sources = request['config']['sources']
    if bad == 'undeclared':
        del request['publication']['expansion_authorities']
    elif bad == 'wrong':
        request['publication']['expansion_authorities'] = ['fixture']
    elif bad == 'duplicate_authority':
        request['publication']['expansion_authorities'] *= 2
    elif bad == 'duplicate_key':
        sources *= 2
    elif bad == 'unknown':
        args['monitoring']['prefectures'].pop()
    elif bad == 'incomplete':
        sources[0]['population_scope'] = 'listed'
    elif bad == 'mixed':
        sources.append(base['sources'][0])
        request['publication']['expansion_authorities'] = ['fixture', 'unpublished']
        request['changes']['fixture-combined'] = {}
        request['parser_versions']['fixture-combined'] = '1'
    elif bad == 'collision':
        base['sources'][0]['source_key'] = 'new-combined'
    elif bad == 'extended':
        base['sources'].append(dict(sources[0], source_key='earlier'))
    elif bad == 'edited':
        base['sources'].append(dict(sources[0], parser='earlier'))
    elif bad == 'metadata':
        request['config']['verified_at'] = '2026-12-01'
    elif bad == 'unreviewed':
        request['changes'] = {}
    elif bad == 'missing_version':
        request['parser_versions'] = {}
    elif bad == 'different_registers':
        sources[0]['population_scope'] = 'listed'
        sources.append(dict(sources[0], source_key='second', register_key='different', population_scope='applicant'))
        request['changes']['second'] = {}
        request['parser_versions']['second'] = '1'
    with pytest.raises(ValueError):
        stage.reviewed_config(base, request, args['monitoring'])


@pytest.mark.parametrize('selected', [False, True])
def test_expansions_cannot_silently_rebase(monkeypatch, selected):
    stage = script('stage_reviewed_national_candidate')
    args, base, request = example()
    national, updates = stage.reviewed_config(base, request, args['monitoring'])
    def restore(manifest, dest):
        dest.mkdir()
        (dest/'registry.json').write_bytes(args['candidate_bytes' if selected else 'selected_bytes'])
    monkeypatch.setattr(stage.public_snapshot, 'restore', restore)
    inputs = request, args['candidate_manifest'], national, updates
    if selected:
        assert stage.reconcile(*inputs) is None
    else:
        with pytest.raises(ValueError, match='baseline changed'):
            stage.reconcile(*inputs)


def test_already_selected_expansion_replay_has_no_second_proposal():
    args = expansion_fixture()
    args.update(selected_bytes=args['candidate_bytes'], selected_manifest=args['candidate_manifest'])
    stage = script('stage_reviewed_national_candidate')
    receipt, files = stage.publication_handoff.prepare_proposal(**args)
    assert receipt['state'] == 'no_release_delta' and receipt['changed_sources'] == []
    assert files == {} and not receipt['approval_granted'] and receipt['publications'] == 0
    args['intent']['changes']['new-combined']['count'] += 1
    with pytest.raises(ValueError):
        stage.publication_handoff.prepare_proposal(**args)


@pytest.mark.parametrize('bad', ['config', 'same_base', 'unrelated', 'wrong_authority', 'missing', 'changed_bytes'])
def test_repeated_expansion_requires_exact_previous_review(bad):
    from test_publication_handoff import _manifest
    args = expansion_fixture()
    args.update(selected_bytes=args['candidate_bytes'], selected_manifest=args['candidate_manifest'])
    intent = args['intent']
    if bad == 'config':
        intent['source_config_sha256'] = '0'*64
    elif bad == 'same_base':
        intent['baseline_manifest_sha256'] = configuration_sha256(args['selected_manifest'])
    elif bad == 'unrelated':
        intent['changes']['other-combined'] = intent['changes']['new-combined']
    elif bad == 'wrong_authority':
        intent['expansion_authorities'] = ['other']
    elif bad == 'missing':
        intent['changes'] = {}
    elif bad == 'changed_bytes':
        registry = json.loads(args['candidate_bytes'])
        registry['meta']['sources'][0]['document_checked_at'] = '2026-12-10T12:00:00Z'
        manifest, files = _manifest(registry, 'public-data-different')
        args.update(candidate_manifest=manifest, candidate_bytes=files['registry.json'])
    stage = script('stage_reviewed_national_candidate')
    with pytest.raises(ValueError):
        stage.publication_handoff.prepare_proposal(**args)


def test_configuration_proposal_includes_matching_robot_and_catalogue_without_touching_checkout():
    import csv
    from io import StringIO
    stage = script('stage_reviewed_national_candidate')
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root/'data/publication/multi_prefecture_pilot.json').read_bytes())
    original = (root/'data/source_registry/prefecture_robots.json').read_bytes()
    preserved = [s['source_key'] for s in config['sources']]
    source = next(s for s in config['sources'] if s['source_key'] == 'taranto-listed')
    source['sha256'] = 'e'*64
    preserved.remove(source['source_key'])
    result = stage.companion_files(config, {'changes': {source['source_key']: {}}}, preserved, root)
    robots = json.loads(result['prefecture_robots.json'])['robots']
    binding, = [s for row in robots for s in row['sources'] if s['source_key'] == source['source_key']]
    assert binding['approved_sha256'] == 'e'*64
    entries = {row['dataset_id']: row for row in csv.DictReader(StringIO(result['catalog.csv']))}
    assert int(entries['preserved-public-source-selection']['record_count']) == len(preserved)
    assert 'unreviewed_official_pages.csv' not in result
    assert (root/'data/source_registry/prefecture_robots.json').read_bytes() == original
