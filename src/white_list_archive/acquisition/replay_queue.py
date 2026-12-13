"""Retire only exact, independently live-verified requests from routine replay.

The original request remains immutable and available to deliberate recovery.
Receipt enrolment is a reviewed change, never a side effect of a worker.
"""
from collections import Counter
import argparse
import json
from pathlib import Path
import re

from white_list_archive.publishing.public_snapshot import validate_manifest, verify
from white_list_archive.publishing.publication_handoff import _digest, _groups, records_digest

ROOT = Path('data/publication')
LEDGER = 'fulfilled_replays.json'


def completion(request, manifest, live, registry_bytes, job):
    """Match both the complete published files and every requested observation."""
    validate_manifest(manifest)
    if (live['release_tag'] != manifest['release_tag'] or live['live_files_verified'] != manifest['files']
            or live.get('state') == 'regression' or type(job) is not int or job <= 0):
        raise ValueError('Missing successful five-file deployment evidence')
    verify(registry_bytes, manifest['files']['registry.json'], 'registry.json')
    rows, reports = _groups(json.loads(registry_bytes))
    keys = [r['source_key'] for r in request['config']['sources']]
    if not keys or len(keys) != len(set(keys)) or set(keys) != set(request['changes']):
        raise ValueError('Inconsistent reviewed scopes')
    for source in request['config']['sources']:
        key = source['source_key']
        spec = request['changes'][key]
        if (key not in rows or len(rows[key]) != spec['count']
                or Counter(r['source_status'] for r in rows[key]) != spec['statuses']
                or any(reports[key][f] != source[f] for f in ('authority_key', 'register_key', 'population_scope'))
                or any(reports[key][f] != spec[f] or spec[f] != source[f]
                       for f in ('reference_date', 'parser', 'sha256'))
                or records_digest(rows[key]) != spec['records_sha256']):
            raise ValueError('Live selection does not fulfil the exact replay request')
    return dict(request_sha256=_digest(request), selector_sha256=_digest(manifest),
                release_tag=manifest['release_tag'], verification_job=job)


def fulfilled(root=ROOT):
    """Do not repeat full national downloads or private SQL for completed work."""
    paths = {p.name: p for p in (root/'archive_replay_requests').glob('*.json')}
    completed = json.loads((root/LEDGER).read_bytes())
    for name, receipt in completed.items():
        if (name not in paths or set(receipt) != {'request_sha256', 'selector_sha256', 'release_tag', 'verification_job'}
                or receipt['request_sha256'] != _digest(json.loads(paths[name].read_bytes()))
                or not re.fullmatch('[a-f0-9]{64}', receipt['selector_sha256'])
                or not re.fullmatch('public-data-[0-9]+-[0-9]+', receipt['release_tag'])
                or type(receipt['verification_job']) is not int or receipt['verification_job'] <= 0):
            raise ValueError('Missing or inconsistent delivery receipt')
    return completed


def pending(root=ROOT):
    completed = fulfilled(root)
    return sorted(p for p in (root/'archive_replay_requests').glob('*.json') if p.name not in completed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('request', type=Path)
    parser.add_argument('--manifest', type=Path, default=ROOT/'public_snapshot.json')
    parser.add_argument('--live', type=Path, required=True)
    parser.add_argument('--registry', type=Path, required=True)
    parser.add_argument('--job', type=int, required=True)
    args = parser.parse_args()
    receipt = completion(json.loads(args.request.read_bytes()), json.loads(args.manifest.read_bytes()),
                         json.loads(args.live.read_bytes()), args.registry.read_bytes(), args.job)
    print(json.dumps({args.request.name: receipt}, indent=2))


if __name__ == '__main__':
    main()
