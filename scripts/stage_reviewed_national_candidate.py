"""Build a finite national candidate on trusted main, exporting only public derivatives."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import subprocess
from collections import Counter, defaultdict

from white_list_archive.acquisition.archive_delivery import TRIAL, complete_trial, recover_archive
from white_list_archive.publishing import public_national_build, publication_handoff, public_snapshot
from white_list_archive.publishing.frozen_release import configuration_sha256
from white_list_archive.publishing.public_candidate_gate import validate_public_candidate
from white_list_archive.storage.evidence import StoreConfig, EvidenceStore, client_for


def baseline_revision(digest):
    path = publication_handoff.SELECTOR
    commits = subprocess.check_output(['git', 'log', '--format=%H', '--', path], text=True)
    for revision in commits.splitlines():
        manifest = tracked_json(revision, path)
        if configuration_sha256(manifest) == digest:
            return revision, manifest
    raise ValueError('Reviewed selector missing from version history')


def tracked_json(revision, path):
    return json.loads(subprocess.check_output(['git', 'show', f'{revision}:{path}']))


def reviewed_config(national, request, monitoring):
    """Apply substitutions in place or append an explicitly reviewed expansion."""
    current = {s['source_key']: s for s in national['sources']}
    sources = request['config']['sources']
    updates = {s['source_key']: s for s in sources}
    if (len(current) != len(national['sources']) or not sources or len(updates) != len(sources)
            or set(updates) != set(request['changes']) or set(updates) != set(request['parser_versions'])
            or any(not isinstance(k, str) or not k or Path(k).name != k or k == '..' for k in updates)):
        raise ValueError('Missing, duplicate or inconsistent reviewed source keys')

    if 'expansion_authorities' not in request['publication']:
        if not updates.keys() <= current.keys():
            raise ValueError('New sources require an explicit authority expansion')
        return {**national, 'sources': [updates.get(k, s) for k, s in current.items()]}, updates

    authorities = {s['authority_key'] for s in sources}
    monitored = {row['authority_key'] for row in monitoring['prefectures']}
    if (request['publication']['expansion_authorities'] != sorted(authorities)
            or not authorities <= monitored):
        raise ValueError('Expansion must name exactly the reviewed monitored authorities')
    scopes = defaultdict(set)
    for source in sources:
        scopes[source['authority_key'], source['register_key']].add(source['population_scope'])
    if any(roles not in ({'listed_and_applicant'}, {'listed', 'applicant'}) for roles in scopes.values()):
        raise ValueError('Incomplete or ambiguous expansion population coverage')

    existing = [s for s in national['sources'] if s['authority_key'] in authorities]
    if existing or current.keys() & updates.keys():
        # A later config PR can already contain the complete, unchanged expansion.
        if existing != sources:
            raise ValueError('Expansion cannot update or extend an existing authority')
        candidate = national
    else:
        candidate = {**national, 'sources': national['sources'] + sources}
    if configuration_sha256({**candidate, 'sources': sources}) != configuration_sha256(request['config']):
        raise ValueError('Frozen expansion metadata differs from national configuration')
    return candidate, updates


def reconcile(request, selected, national, updates):
    intent = {**request['publication'], 'changes': request['changes']}
    if configuration_sha256(selected) == intent['baseline_manifest_sha256']:
        return intent
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        public_snapshot.restore(selected, root/'current')
        rows, reports = publication_handoff._groups(json.loads((root/'current/registry.json').read_bytes()))
        if all(k in rows and publication_handoff.records_digest(rows[k]) == spec['records_sha256']
               and len(rows[k]) == spec['count']
               and Counter(r['source_status'] for r in rows[k]) == spec['statuses']
               and all(reports[k].get(f) == spec[f] for f in ('parser', 'sha256', 'reference_date'))
               for k, spec in intent['changes'].items()):
            print('Reviewed edition already selected', flush=True)
            return None
        if 'expansion_authorities' in intent:
            raise ValueError('Selected baseline changed. Review the expansion against the new selector')
        revision, original = baseline_revision(intent['baseline_manifest_sha256'])
        previous = tracked_json(revision, 'data/publication/multi_prefecture_pilot.json')
        previous['sources'] = [updates.get(s['source_key'], s) for s in previous['sources']]
        if configuration_sha256(previous) != intent['source_config_sha256']:
            raise ValueError('Original reviewed configuration mismatch')
        public_snapshot.restore(original, root/'original')
        old, old_reports = publication_handoff._groups(json.loads((root/'original/registry.json').read_bytes()))
        for key in updates:
            if (publication_handoff.records_digest(old[key]) != publication_handoff.records_digest(rows[key])
                    or publication_handoff._without_check_time(old_reports[key]) !=
                    publication_handoff._without_check_time(reports[key])):
                print('Conflicting selected edition for ' + key, flush=True)
                raise ValueError('Concurrent change to reviewed source')
    return {**intent, 'baseline_manifest_sha256': configuration_sha256(selected),
            'source_config_sha256': configuration_sha256(national)}


def companion_files(national, intent, preserved, root=Path('.')):
    """Prepare reviewed bindings in isolation. Never edit the robot branch or selector."""
    import csv
    import io
    import shutil
    from white_list_archive.acquisition.prefecture_robots import generate_catalog

    def csv_text(rows, columns):
        stream = io.StringIO(newline='')
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
        return stream.getvalue()

    expansion = set(intent.get('expansion_authorities', []))
    data = root/'data'
    sources = data/'source_registry'
    result = {}
    with tempfile.TemporaryDirectory() as folder:
        scratch = Path(folder)
        for name in ('source_registry', 'monitoring', 'publication'):
            (scratch/'data'/name).mkdir(parents=True)
        for name in ('territorial_authorities.csv', 'source_series_inventory.csv', 'verified_primary_pages.csv'):
            shutil.copyfile(sources/name, scratch/'data/source_registry'/name)
        shutil.copyfile(root/publication_handoff.MONITORING, scratch/publication_handoff.MONITORING)
        (scratch/'data/publication/multi_prefecture_pilot.json').write_text(json.dumps(national))
        hints_name = 'unreviewed_official_pages.csv'
        with (sources/hints_name).open(encoding='utf-8', newline='') as stream:
            reader = csv.DictReader(stream)
            original = list(reader)
            hints = [row for row in original if row['authority_key'] not in expansion]
            text = csv_text(hints, reader.fieldnames)
            if hints != original:
                result[hints_name] = text
        (scratch/'data/source_registry'/hints_name).write_text(text)
        result['prefecture_robots.json'] = json.dumps(generate_catalog(scratch), ensure_ascii=False, indent=2)+'\n'

    updates = {'multi-prefecture-publication-pilot': len(national['sources']),
               'preserved-public-source-selection': len(preserved),
               'incremental-release-intent': len(intent['changes'])}
    if hints != original:
        updates['unreviewed-official-pages'] = len(hints)
    with (data/'catalog.csv').open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream)
        catalog = list(reader)
        for row in catalog:
            key = row['dataset_id']
            if key in updates:
                row['record_count'] = str(updates.pop(key))
                if key in ('incremental-release-intent', 'unreviewed-official-pages'):
                    row['scope'] = 'national'
        if updates:
            raise ValueError('Missing catalogue entry for proposal')
        result['catalog.csv'] = csv_text(catalog, reader.fieldnames)
    return result


def propose_review_inputs(output, intent, national, preserved):
    """Offer exactly the inputs missing from main, never write the checkout."""
    inputs = {
        'incremental_release_intent.json': intent,
        'multi_prefecture_pilot.json': national,
        'preserved_public_sources.json': preserved,
    }
    current = Path('data/publication')
    if all((current/name).is_file() and json.loads((current/name).read_bytes()) == value
           for name, value in inputs.items()):
        return
    inputs = {name: json.dumps(value, ensure_ascii=False, indent=2) + '\n' for name, value in inputs.items()}
    inputs.update(companion_files(national, intent, preserved))
    directory = output.with_name(output.name + '-proposals')
    proposal = directory / configuration_sha256(intent)
    if proposal.exists():
        if (set(p.name for p in proposal.iterdir()) != set(inputs)
                or any((proposal/name).read_bytes() != value.encode() for name, value in inputs.items())):
            raise ValueError('Conflicting review inputs for the same intent')
        return
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory.parent) as temporary:
        staging = Path(temporary)/'inputs'
        staging.mkdir()
        for name, value in inputs.items():
            (staging/name).write_text(value, encoding='utf-8')
        staging.rename(proposal)


def stage(request_path, output, *, trial_only=False):
    request = json.loads(request_path.read_text())
    if trial_only:
        if output is not None or not TRIAL.fullmatch(str(request_path)) or 'publication' in request:
            raise ValueError('Private trials cannot authorise distribution')
        request = {**request, 'publication': request['trial']}
    if not trial_only and any(s['parser'].startswith('selective_') for s in request['config']['sources']):
        raise ValueError('Quarantine ledgers cannot be distributed as registry data')
    intent = {**request['publication'], 'changes': request['changes']}
    selected = json.loads(Path(publication_handoff.SELECTOR).read_text())
    if not Path(intent['review_document']).is_file():
        raise ValueError('Publication review document missing')
    national = json.loads(Path('data/publication/multi_prefecture_pilot.json').read_text())
    monitoring = json.loads(Path(publication_handoff.MONITORING).read_text())
    national, updates = reviewed_config(national, request, monitoring)
    if trial_only and intent['baseline_manifest_sha256'] != configuration_sha256(selected):
        raise ValueError('Review the trial against the latest selection')
    intent = reconcile(request, selected, national, updates)
    if intent is None:
        return
    if configuration_sha256(national) != intent['source_config_sha256']:
        raise ValueError('Reconstructed national configuration differs from the reviewed intent')
    preserved = [s['source_key'] for s in national['sources'] if s['source_key'] not in updates]
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        national_path = root/'national.json'
        national_path.write_text(json.dumps(national))
        keys = root/'preserved.json'
        keys.write_text(json.dumps(preserved))
        private = root/'private'
        private.mkdir()
        cfg = StoreConfig.from_env()
        store = EvidenceStore(client_for(cfg), cfg)
        receipt = recover_archive(request_path, private, store, trial_only=trial_only)
        # Consume the durable private handoff, independent of the producer's local file.
        digest = receipt['private_manifest_sha256']
        stream = store.client.get_object(Bucket=cfg.bucket,
            Key=f'operations/v1/reviewed-replay/manifests/{digest}.json')['Body']
        try:
            payload = stream.read(2_000_001)
        finally:
            stream.close()
        if len(payload) > 2_000_000 or hashlib.sha256(payload).hexdigest() != digest:
            raise ValueError('Private manifest readback mismatch')
        manifest = root/'verified.json'
        manifest.write_bytes(payload)
        data = root/'data'
        work = root/'work'
        public_national_build.main([
            '--require-archived-changes', '--source-config', str(national_path),
            '--release-manifest', str(manifest), '--runtime-code-revision', receipt['code_revision'],
            '--preserved-public-sources', str(keys), '--public-snapshot-manifest', publication_handoff.SELECTOR,
            '--verified-pages', 'data/source_registry/verified_primary_pages.csv',
            '--source-series', 'data/source_registry/source_series_inventory.csv',
            '--authority-aliases', 'data/source_registry/national_index_authority_aliases.csv',
            '--work-dir', str(work), '--registry-json', str(data/'registry.json'),
            '--registry-csv', str(data/'registry.csv'), '--prefectures-json', str(data/'prefectures.json'),
            '--prefectures-csv', str(data/'prefectures.csv')])
        registry = json.loads((data/'registry.json').read_text())
        validate_public_candidate(registry, json.loads((data/'prefectures.json').read_text()), national_path)
        bundle = root/'packed'
        packed = public_snapshot.pack(data, bundle, 'public-data-review-' + os.environ['GITHUB_RUN_ID'])
        before = root/'before'
        public_snapshot.restore(selected, before)
        approved, _ = publication_handoff.prepare_proposal(selected_manifest=selected, candidate_manifest=packed,
            selected_bytes=(before/'registry.json').read_bytes(), candidate_bytes=publication_handoff.verify_candidate_files(packed, data),
            config=national, monitoring=monitoring, intent=intent)
        if approved['state'] != 'selector_proposal_ready':
            raise ValueError('Full national comparison did not validate the intended changes')
        diagnostics = {}
        for key in updates:
            diagnostic = json.loads((work/f'{key}.diagnostics.json').read_text())
            diagnostics[key] = {k: diagnostic[k] for k in ('public_records', 'dropped_date_rows') if k in diagnostic}
            if diagnostics[key]['public_records'] != intent['changes'][key]['count'] or diagnostics[key].get('dropped_date_rows', 0):
                raise ValueError('Incomplete source diagnostics')
        if trial_only:
            # The bundle exists only in this temporary directory. Re-read the
            # committed private result and emit a small, closed review summary.
            from white_list_archive.acquisition.reuse_evidence import build_evidence, validate_evidence
            evidence = build_evidence(registry, request)
            validate_evidence(evidence, request['changes'])
            from white_list_archive.acquisition.reuse_sheet import RUN, draft
            run_id = os.environ['GITHUB_RUN_ID']
            if not run_id.isascii() or not run_id.isdigit():
                raise ValueError('Missing bounded run identity')
            factual, _ = draft(json.loads(request_path.read_bytes()), {
                'verification_url': RUN+run_id, 'code_revision': receipt['code_revision'],
                'trial_sha256': receipt['completion']['trial_sha256'],
                'reuse_evidence': evidence, 'reuse_sha256': configuration_sha256(evidence)})
            # The evidence describes a projection, never its individual rows.
            # An unsupported corporate layout must not break other trials.
            from white_list_archive.publishing.companies import project, summary as corporate_summary
            try:
                companies = corporate_summary(project(registry, request['changes']))
            except (TypeError, KeyError, ValueError):
                companies = None
            complete_trial(store, receipt['completion'])
            if os.environ.get('GITHUB_STEP_SUMMARY'):
                with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as summary:
                    summary.write(factual+'\n')
            print(json.dumps(dict(private_trial_verified=True, private_readback=True,
                approved=False, publications=0, hosted_database_used=False, corporate_projection=companies,
                reuse_evidence=evidence, reuse_sha256=configuration_sha256(evidence),
                sources=receipt['sources_verified'], records=receipt['records_verified'],
                trial_sha256=receipt['completion']['trial_sha256'],
                code_revision=receipt['code_revision'], national_records=registry['meta']['record_count'],
                unchanged_sources=len(preserved), comparison=receipt['evidence']), sort_keys=True), flush=True)
            return
        (bundle/'source-qa.json').write_text(json.dumps(diagnostics))
        output.mkdir(parents=True, exist_ok=True)
        import shutil
        destination = output/configuration_sha256(intent)
        if not destination.exists():
            with tempfile.TemporaryDirectory(dir=output.parent) as staging:
                complete = Path(staging)/'bundle'
                shutil.copytree(bundle, complete)
                complete.rename(destination)
        # A same-baseline refresh also needs a configuration PR. The build
        # otherwise restores every preserved key and sees no release delta.
        propose_review_inputs(output, intent, national, preserved)
        print(json.dumps(approved), flush=True)


def stage_requests(requests, output):
    blocked = []
    for path in sorted(requests):
        try:
            if 'publication' in json.loads(path.read_text()):
                stage(path, output)
        except Exception as error:
            # Private errors can include source rows or provider details.
            blocked.append(path.name)
            print(f'::warning::Blocked {path.name} ({type(error).__name__})', flush=True)
    return blocked


def changed_trials(previous, head):
    import re
    if not all(re.fullmatch('[a-f0-9]{40}', ref) for ref in (previous, head)):
        raise ValueError('Missing revision for archive trial')
    names = subprocess.check_output(['git', 'diff', '--name-only', '--no-renames',
        '--diff-filter=AM', '-z', previous, head, '--', 'data/publication/archive_trials/'])
    paths = [name.decode() for name in names.split(b'\x00') if name]
    if not all(TRIAL.fullmatch(name) for name in paths):
        raise ValueError('Invalid private trial filename')
    return [Path(name) for name in paths]


def corporate_rechecks(previous, head):
    import re
    if not all(re.fullmatch('[a-f0-9]{40}', ref) for ref in (previous, head)):
        raise ValueError('Missing revision for corporate review')
    folder = Path('docs/publication/societa/checks')
    names = subprocess.check_output(['git', 'diff', '--name-only', '--no-renames',
        '--diff-filter=AM', '-z', previous, head, '--', str(folder)+'/'])
    paths = []
    for name in names.split(b'\x00'):
        if not name:
            continue
        pin = Path(name.decode())
        trial = requested_trial(pin.stem)
        expected = dict(schema_version=1, trial_sha256=configuration_sha256(json.loads(trial.read_bytes())),
                        filter_sha256=hashlib.sha256(Path('src/white_list_archive/publishing/companies.py').read_bytes()).hexdigest())
        if (pin.parent != folder or pin.suffix != '.json' or pin.is_symlink()
                or configuration_sha256(json.loads(pin.read_bytes())) != configuration_sha256(expected)):
            raise ValueError('Corporate check does not match the evidence or filter')
        paths.append(trial)
    return paths


def requested_trial(name):
    path = f'data/publication/archive_trials/{name}.json'
    if not TRIAL.fullmatch(path) or not Path(path).is_file() or Path(path).is_symlink():
        raise ValueError('Expected exactly one tracked private trial')
    return Path(path)


def run_private_trials(paths):
    import contextlib
    import io
    blocked = []
    for path in paths:
        try:
            # Only the final aggregate may leave the private comparison.
            with contextlib.redirect_stdout(io.StringIO()) as capture:
                stage(path, None, trial_only=True)
            summary = json.loads(capture.getvalue().splitlines()[-1])
            if summary.get('private_trial_verified') is not True:
                raise ValueError('Missing private trial proof')
            print(json.dumps(summary, sort_keys=True), flush=True)
        except Exception as error:
            import traceback
            frames = [(Path(f.filename).name, f.lineno) for f in traceback.extract_tb(error.__traceback__)
                      if f.filename.endswith('.py') and 'site-packages' not in f.filename]
            print(f'::warning::Private trial blocked ({type(error).__name__}) {frames[-4:]}', flush=True)
            blocked.append(path.name)
    return blocked


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    from white_list_archive.acquisition.replay_queue import pending
    if any(os.getenv(name) for name in ('EVIDENCE_DATABASE_URL', 'DATABASE_URL', 'PGHOST', 'PGSERVICE')):
        raise SystemExit('Remove hosted database configuration from publication staging')
    blocked = stage_requests(pending(), args.output)
    if os.getenv('GITHUB_EVENT_NAME') == 'push':
        from white_list_archive.acquisition.reuse_evidence import requested_rechecks
        revisions = os.environ['PREVIOUS_REVISION'], os.environ['GITHUB_SHA']
        trials = set(changed_trials(*revisions)) | set(requested_rechecks(*revisions)) | set(corporate_rechecks(*revisions))
        blocked += run_private_trials(sorted(trials))
    elif os.getenv('GITHUB_EVENT_NAME') == 'workflow_dispatch' and os.getenv('ARCHIVE_TRIAL'):
        blocked += run_private_trials([requested_trial(os.environ['ARCHIVE_TRIAL'])])
    if 'GITHUB_OUTPUT' in os.environ:
        with open(os.environ['GITHUB_OUTPUT'], 'a') as target:
            target.write(f'blocked={len(blocked)}\n')
    elif blocked:
        raise SystemExit(1)
