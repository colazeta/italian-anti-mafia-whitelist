"""Reproduce a private HTML refresh draft from two protected jobs on one robot revision.

No network reads, public approval, automatic tracking or row data. A local draft still
requires a documentary review and a successful national replay on the protected branch.
"""
import argparse
from datetime import date
import json
from pathlib import Path
import re

import refresh_queue as queue
from white_list_archive.acquisition.archive_delivery import frozen_state
from white_list_archive.acquisition.archive_selection import _indexed_capture
from white_list_archive.publishing.frozen_release import configuration_sha256 as digest


def _lines(log):
    for line in log.splitlines():
        # Actions timestamps and the metadata-only JSON lines are both accepted.
        yield re.sub(r'^\d{4}-\d\d-\d\dT[0-9:.]+Z\s+', '', line).strip()


def _one(log, field, kind):
    matches = []
    for line in _lines(log):
        if line.startswith('{'):
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if item.get(field) == kind:
                matches.append(item)
    report, = matches
    if any(type(report[k]) is not int or report[k] != 0 for k in ('approvals', 'publications')):
        raise ValueError('Not a diagnostic report')
    return report


def evidence(census_log, readiness_log):
    summary = _one(census_log, 'scope', 'coverage_census')
    report = _one(readiness_log, 'kind', 'archived-release-readiness')
    # The readiness payload itself lacks the revision. Require the exact worker's
    # logged environment value, including when both logs come from one workflow.
    revisions = {m[1] for line in _lines(readiness_log)
                 if (m := re.fullmatch(r'ROBOT_STATE_REVISION:\s*([0-9a-f]{40})', line))}
    selector = json.loads(Path('data/publication/public_snapshot.json').read_bytes())
    if (revisions != {summary['revision']} or summary['report_verified'] is not True
            or summary['selector'] != selector['release_tag']
            or type(report['schema_version']) is not int or report['schema_version'] != 1):
        raise ValueError('Different selector, revision or incomplete readback')
    state = frozen_state(summary['revision'])
    national = json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())
    ledger = json.loads(Path('data/monitoring/national_coverage.json').read_bytes())
    queue.plan(ledger, national['sources'], state['robots'], {})
    return report, summary['revision'], state, national, selector


def _check(row, source, baseline, robot, version):
    key, day = source['source_key'], row['reference_date']
    n, physical = row['records'], row['physical_rows']
    counts, quality = row['status_counts'], row['quality_counts']
    if (row['status'] != 'source_candidate_requires_review'
            or row['original_and_capture_provenance_verified'] is not True
            or row['publication_approved'] is not False
            or row['date_basis'] != 'explicit_official_page_update_not_administrative_event'
            or row['previous_reference_date'] != source['reference_date']
            or date.fromisoformat(day).isoformat() != day or day < baseline['reference_date']
            or row['parser'] != source['parser'] or row['parser_revision'] != source['parser'] + '@' + version
            or any(not re.fullmatch('[a-f0-9]{64}', row[k]) for k in (
                'sha256', 'semantic_sha256', 'public_records_sha256'))
            or type(n) is not int or n <= 0 or type(physical) is not int
            or any(type(v) is not int or v < 0 for v in counts.values())
            or set(counts) - {'listed', 'pending', 'renewal_update_in_progress'} or sum(counts.values()) != n
            or type(quality['public_records']) is not int or quality['public_records'] != n
            or any(type(row[k]) is not int or row[k] != 0 for k in ('blank_activities', 'blank_names'))):
        raise ValueError('Incomplete HTML evidence')
    if source['authority_key'] == 'biella':
        grouped = quality.get('grouped_sector_repetitions', 0)
        if (type(quality['sector_rows']) is not int or physical != quality['sector_rows']
                or type(grouped) is not int or grouped < 0 or physical != n + grouped
                or type(quality['dropped_date_rows']) is not int or quality['dropped_date_rows'] != 0):
            raise ValueError('Unreconciled sector census')
    elif type(quality['source_rows']) is not int or physical != n or quality['source_rows'] != n:
        raise ValueError('Unreconciled physical census')
    if (queue.classify(source, robot, None) != 'inspect_changed_original'
            or robot['resources'][source['resource_url']]['sha256'] != row['sha256']):
        raise ValueError('No matching current capture')
    item = _indexed_capture(robot, key, dict(source, sha256=row['sha256']), day)
    if type(row['bytes']) is not int or item['byte_size'] != row['bytes']:
        raise ValueError('Unbound source size')


def prepare(authority, report, revision, state, national, selector):
    if authority not in queue.HTML_PAIRS:
        raise ValueError('Outside reviewed HTML pairs')
    group, = [g for g in report['results'] if g['authority_key'] == authority]
    rows = {r['source_key']: r for r in group['sources']}
    old = queue.comparison_trial(authority)
    pair = [s for s in national['sources'] if s['authority_key'] == authority]
    if (group['status'] != 'review_metadata_ready' or len(group['sources']) != 2 or len(pair) != 2
            or {s['source_key'] for s in pair} != set(rows) or set(rows) != set(old['changes'])):
        raise ValueError('Unverified or incomplete pair')
    versions = old['parser_versions']
    updates, changes = {}, {}
    stamp = max(r['reference_date'] for r in rows.values())
    # A corrected table can retain its page date. Keep the existing trial and
    # its documentary review intact. The suffix conveys identity, never chronology.
    if stamp == max(c['reference_date'] for c in old['changes'].values()):
        fingerprint = digest({k: r['sha256'] for k, r in rows.items()})
        stamp += '-r' + fingerprint[:16]
    document = f'docs/sources/{authority}-private-trial-{stamp}.md'
    changed = False
    for source in pair:
        key = source['source_key']
        row, baseline = rows[key], queue.comparable(source, old)
        _check(row, source, baseline, state['robots'][authority], versions[key])
        day, n = row['reference_date'], row['records']
        same = row['semantic_sha256'] == baseline['semantic_sha256']
        if same and (n != baseline['expected_source_rows'] or row['status_counts'] != old['changes'][key]['statuses']):
            raise ValueError('Inconsistent comparison')
        if row['sha256'] == baseline['sha256'] and (not same or day != baseline['reference_date']):
            raise ValueError('Same original has different interpretation')
        changed |= not same or day != baseline['reference_date']
        # _check requires the same explicit official page method. Keep the
        # reviewed per-series wording in the source scope across releases.
        updates[key] = dict(baseline, reference_date=day, last_source_update=day,
                            notes=f'Private comparison only. Keep source exceptions for review. See {document}.',
                            sha256=row['sha256'], semantic_sha256=row['semantic_sha256'], expected_source_rows=n)
        if authority == 'biella':
            updates[key]['expected_sector_rows'] = row['physical_rows']
        changes[key] = dict(count=n, statuses=row['status_counts'], reference_date=day, sha256=row['sha256'],
                            parser=source['parser'], records_sha256=row['public_records_sha256'])
    if not changed:
        return None
    target = dict(national, sources=[updates.get(s['source_key'], s) for s in national['sources']])
    return dict(config=dict(national, sources=list(updates.values())), changes=changes, parser_versions=versions,
                trial=dict(schema_version=1, baseline_manifest_sha256=digest(selector),
                           source_config_sha256=digest(target), review_document=document), robot_revision=revision)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('census_log', type=Path)
    parser.add_argument('readiness_log', type=Path)
    parser.add_argument('--authority', choices=queue.HTML_PAIRS)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if bool(args.authority) != bool(args.output):
        parser.error('Supply both --authority and --output to write a private draft')
    inputs = evidence(args.census_log.read_text(), args.readiness_log.read_text())
    for name in (args.authority,) if args.authority else queue.HTML_PAIRS:
        try:
            draft = prepare(name, *inputs)
        except (KeyError, ValueError, TypeError, AttributeError):
            if args.authority:
                parser.error('Evidence requires review')
            print(name, 'hold_for_review')
            continue
        if not draft:
            print(name, 'already_compared')
            continue
        print(name, 'private_draft_for_review', digest(draft))
        if args.output:
            with args.output.open('x', encoding='utf-8') as out:
                print(json.dumps(draft, indent=2, ensure_ascii=False), file=out)


if __name__ == '__main__':
    main()
