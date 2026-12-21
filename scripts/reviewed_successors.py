"""Prepare review metadata for a pair of archived replacements.

Only the protected archive worker reads documents. Never print a parser
exception, filename, URL, row, credential, or a full draft.
"""
from __future__ import annotations

from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
import json
import logging
import os
from pathlib import Path
import tempfile

from white_list_archive.acquisition import capture_bindings
from white_list_archive.acquisition.archive_delivery import frozen_state
from white_list_archive.acquisition.archive_selection import _indexed_capture
from white_list_archive.acquisition.auto_transform import _verified_capture
from white_list_archive.publishing import public_national_registry as registry
from white_list_archive.publishing.frozen_release import configuration_sha256 as digest
from white_list_archive.publishing.public_contract import public_record
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for



def draft(national, selector, revision, sources, changes, versions):
    """Apply one complete register to the reviewed baseline, never to main."""
    keys = {s['source_key'] for s in sources}
    if not sources or len(keys) != len(sources) or keys != set(changes) or keys != set(versions):
        raise ValueError('Missing source metadata')
    scope, = {(s['authority_key'], s['register_key']) for s in sources}
    old = [s for s in national['sources'] if (s['authority_key'], s['register_key']) == scope]
    roles = {s['population_scope'] for s in sources}
    if (len(roles) != len(sources) or roles not in ({'listed', 'applicant'}, {'listed_and_applicant'})
            or {s['source_key'] for s in old} != keys or len(old) != len(keys)):
        raise ValueError('Incomplete selected register')
    updates = {s['source_key']: s for s in sources}
    for prior in old:
        key = prior['source_key']
        item, change = updates[key], changes[key]
        if (item['population_scope'] != prior['population_scope']
                or date.fromisoformat(item['reference_date']) < date.fromisoformat(prior['reference_date'])
                or any(item[k] != change[k] for k in ('parser', 'reference_date', 'sha256'))
                or change['count'] != item['expected_source_rows'] or change['count'] <= 0
                or sum(change['statuses'].values()) != change['count']):
            raise ValueError('Inconsistent comparison')
    if all(s['sha256'] == updates[s['source_key']]['sha256'] for s in old):
        raise ValueError('No new originals')
    stamp = max(s['reference_date'] for s in sources)
    name = f'{scope[0]}-{stamp}-' + digest({s['source_key']:s['sha256'] for s in sources})[:16]
    doc = 'docs/sources/' + name + '.md'
    target = dict(national, sources=[updates.get(s['source_key'], s) for s in national['sources']])
    review = dict(schema_version=1, review_document=doc, baseline_manifest_sha256=digest(selector),
                  source_config_sha256=digest(target))
    request = dict(config=dict(national, sources=[updates[s['source_key']] for s in old]),
                   changes=changes, parser_versions=versions, trial=review, robot_revision=revision)
    return request


def profile(source, raw):
    from white_list_archive.parsers import brescia_openxml as reader
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / 'source.xlsx'
        path.write_bytes(raw)
        batch = reader.measure(path, source)
        registry._apply_parser_lineage(batch, source['parser'], '2')
    records = [public_record(r) for r in batch.records]
    n = len(records)
    if (len({r['record_locator'] for r in records}) != n or
            any(r['source_key'] != source['source_key'] or r['reference_date'] != source['reference_date']
                or r['capture_sha256'] != source['sha256'] or not r['name'] for r in records)):
        raise ValueError('Record boundary mismatch')
    source['expected_source_rows'] = n
    if 'sector_rows' in batch.diagnostics:
        source['expected_sector_rows'] = batch.diagnostics['sector_rows']
    registry._validate_batch(source, batch)
    change = dict(count=n, statuses=dict(Counter(r['source_status'] for r in records)),
                  reference_date=source['reference_date'], sha256=source['sha256'],
                  parser=source['parser'], records_sha256=records_digest(records))
    return (dict(profile_sha256=reader.profile_digest(batch), diagnostics=batch.diagnostics,
                 ambiguous_identifiers=sum(len(r['identifiers']) != 1 for r in records)),
            change, str(batch.diagnostics['parser_version']))


def compare(robot, snapshot, store, national, selector, revision, out):
    import coverage_census
    import refresh_queue
    key = robot['authority_key']
    pair = [s for s in national['sources'] if s['authority_key'] == key]
    pins = {row['source_key']:row for row in robot['capture_bindings']}
    if (len(pair) != 2 or set(pins) != {s['source_key'] for s in pair}
            or not snapshot.get('population_mapping_reviewed')):
        raise ValueError('No closed acquisition pair')
    selected = {s['sha256'] for s in national['sources']}
    selected.update(r['sha256'] for s in national['sources'] for r in s.get('resources', {}).values())
    out['step'] = 'documentary_role'
    proof, evidence = refresh_queue._linked_pair(pair, robot, snapshot, store, selected, coverage_census.classify)
    if evidence['state'] != 'review_replacement_pair' or not proof:
        raise ValueError('No documentary proof')
    sources, changes, versions, profiles = [], {}, {}, {}
    out['profiles'], out['checks'] = profiles, {}
    for previous in pair:
        series, role = previous['source_key'], previous['population_scope']
        pin = pins[series]
        checks = evidence['document_checks'][role]
        day = checks['candidate_date']
        out['step'] = 'dates_' + role
        if (evidence['originals'][role] != pin['sha256'] or pin['replaces_sha256'] != previous['sha256']
                or checks['date_signal'] not in {'label_only', 'concordant', 'margin_only'}
                or checks['comparison'] != 'different_tokens'):
            raise ValueError('Unverified change')
        out['step'] = 'receipt_' + role
        item = dict(previous, reference_date=day, last_source_update=day,
                    resource_url=pin['url'], sha256=pin['sha256'],
                    last_source_update_basis='Explicit date on the reviewed official attachment label.',
                    notes='Archive comparison. Keep the two source populations and all source exceptions separate.')
        entry = _indexed_capture(snapshot, series, item, day)
        manifest, _, raw = _verified_capture(store, dict(url=pin['url'], state=entry))
        if (manifest['http_status'] != 200 or len(raw) != pin['byte_size']
                or manifest['source_key'] != series or checks['date_signal'] == 'margin_only'):
            raise ValueError('Unverified receipt or date label')
        out['step'] = 'workbook_' + role
        try:
            profiles[series], changes[series], versions[series] = profile(item, raw)
            sources.append(item)
        except Exception as exc:
            out['checks'][role] = safe_reason(exc)
    if out['checks']:
        out['step'] = 'review_layout'
        raise ValueError('review_required')
    out['step'] = 'assemble'
    req = draft(national, selector, revision, sources, changes, versions)
    out.update(step='review_private_draft', changes=changes, versions=versions,
               trial=req['trial'], draft_sha256=digest(req))


def safe_reason(exc):
    # Static categories only. Messages from the readers can include source cells.
    text = str(exc)
    for token in ('worksheet', 'layout', 'header', 'date', 'status', 'section', 'incomplete',
                  'duplicate', 'company name', 'Unbound workbook', 'Record boundary'):
        if token in text:
            return token.lower().replace(' ', '_')
    return 'review_required'


def main():
    if (os.getenv('GITHUB_REF') != 'refs/heads/main'
            or os.getenv('GITHUB_JOB') != 'transform'
            or os.getenv('GITHUB_EVENT_NAME') not in ('push', 'workflow_run')):
        raise SystemExit('Protected worker only')
    logging.disable(logging.CRITICAL)
    result = dict(scope='reviewed_successors', sources=[], distribution=False)
    try:
        with open(os.devnull, 'w') as stream, redirect_stdout(stream), redirect_stderr(stream):
            revision = os.environ['ROBOT_STATE_REVISION']
            state = frozen_state(revision)
            cfg = StoreConfig.from_env()
            store = EvidenceStore(client_for(cfg), cfg)
            national = json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())
            selector = json.loads(Path('data/publication/public_snapshot.json').read_bytes())
            catalog = capture_bindings.enrol(json.loads(Path('data/source_registry/prefecture_robots.json').read_bytes()))
            result.update(revision=revision, selector=selector['release_tag'])
            for robot in catalog['robots']:
                if not any('replaces_sha256' in p for p in robot.get('capture_bindings', [])):
                    continue
                key = robot['authority_key']
                if any(set(s['sha256'] for s in json.loads(p.read_bytes())['config']['sources'])
                       == {pin['sha256'] for pin in robot['capture_bindings']}
                       for p in Path('data/publication/archive_trials').glob(key + '-*.json')):
                    result['sources'].append(dict(authority=key, step='resume_tracked_review'))
                    continue
                out = dict(authority=key, step='check_receipts')
                result['sources'].append(out)
                try:
                    compare(robot, state['robots'][key], store, national, selector, revision, out)
                except Exception as exc:
                    out['hold'] = safe_reason(exc)
    except Exception:
        raise SystemExit('Private successor inputs unavailable') from None
    print(json.dumps(result, sort_keys=True))
    return int(any('hold' in item for item in result['sources']))


if __name__ == '__main__':
    raise SystemExit(main())
