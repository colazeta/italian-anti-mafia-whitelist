"""Reproduce the exact trial metadata for review from a protected census log.

This command cannot publish, grant an approval or stand in for the trusted replay.
"""
from pathlib import Path
import argparse
import json

from white_list_archive.acquisition import capture_bindings, first_delivery, intake_evidence
from white_list_archive.acquisition.archive_delivery import frozen_state
from white_list_archive.acquisition.rotating_coverage import _scope


def metadata(log, key):
    def read(path):
        return json.loads(Path(path).read_bytes())
    # Read only one protected job, allowing the Actions timestamp prefix.
    rows, summaries = [], []
    for line in log.splitlines():
        try:
            obj = json.loads(line[line.index('{'):])
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        if obj.get('coverage_result', {}).get('authority') == key:
            rows.append(obj['coverage_result'])
        if obj.get('scope') == 'coverage_census' and obj.get('report_verified') is True:
            summaries.append(obj)
    row, = rows
    summary, = summaries
    revision = summary['revision']
    selector = read('data/publication/public_snapshot.json')
    ledger = read('data/monitoring/national_coverage.json')
    catalog = read('data/source_registry/prefecture_robots.json')
    if (key not in _scope(ledger,selector,catalog) or summary['selector'] != selector['release_tag']
            or summary['approvals'] != 0 or summary['publications'] != 0):
        raise ValueError('Different selector or scope')
    robot, = [r for r in capture_bindings.enrol(catalog)['robots'] if r['authority_key'] == key]
    intake_evidence.indexed_pair(robot, frozen_state(revision)['robots'][key])
    action, packet = first_delivery.route(row, robot, revision, selector,
                                         read('data/publication/multi_prefecture_pilot.json'))
    if action != row['delivery'] or not packet or 'request' not in packet:
        raise ValueError('No matching trial draft')
    return packet['request']


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('log',type=Path)
    cli.add_argument('authority')
    cli.add_argument('output',type=Path)
    args = cli.parse_args()
    request = metadata(args.log.read_text(), args.authority)
    with args.output.open('x',encoding='utf-8') as out:
        print(json.dumps(request, ensure_ascii=False, indent=2),file=out)
    print(first_delivery.trial_path(request),first_delivery.digest(request))
