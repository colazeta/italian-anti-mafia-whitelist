"""Plan work for the selected series using exact resource identities. No delivery credit."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta
import json
from pathlib import Path
import re

from white_list_archive.acquisition.archive_selection import _indexed_capture, _capture_timestamp_utc


def corporate_decisions():
    from company_index import reviews
    decisions = {}
    for trial, _ in reviews().values():
        for key, change in json.loads(trial.read_bytes())['changes'].items():
            decisions[key] = (change['reference_date'], change['sha256'])
    return decisions


def classify(source, robot, approved):
    """Check a fixed URL only. Discovery of replacement URLs remains separate."""
    if len(source['sha256']) != 64 or source.get('resources'):
        return 'check_bundle'
    when = robot.get('checked_at')
    if (robot.get('authority_key') != source['authority_key'] or not _capture_timestamp_utc(when)
            or robot.get('last_successful_check_at') != when
            or robot.get('status') not in ('baseline', 'changed', 'unchanged')):
        return 'incomplete_check'
    url, key = source['resource_url'], source['source_key']
    entry = robot.get('resources', {}).get(url)
    if not entry or entry.get('last_checked_at') != when or entry.get('role') != 'source':
        return 'check_current_route'
    if entry.get('resolved_url') != url:
        return 'check_redirect'
    sha = entry.get('sha256')
    if not isinstance(sha, str) or not re.fullmatch('[a-f0-9]{64}',sha) or entry.get('archived_sha256') != sha:
        return 'check_archive'
    if sha == source['sha256']:
        if approved and approved[0] > source['reference_date'] and approved[1] != sha:
            return 'inspect_possible_reversion'
        return 'same_bytes_at_selected_url'
    if url not in robot.get('captured_urls', []):
        return 'check_archive'
    # Look up the exact source-keyed capture, never a discovery from another series.
    try:
        item = _indexed_capture(robot, key, dict(source, sha256=sha), source['reference_date'])
    except (KeyError, AttributeError, TypeError, ValueError):
        return 'check_archive'
    start = _capture_timestamp_utc(when)
    # A shared HTML page can have a separate current receipt per selected role.
    ids = entry.get('capture_ids')
    def mime(value):
        return str(value or '').split(';',1)[0].strip().lower()
    if (not isinstance(ids,list) or ids.count(item['capture_id']) != 1
            or item['byte_size'] != entry.get('byte_size')
            or mime(item['content_type']) != mime(entry.get('content_type'))
            or not start <= _capture_timestamp_utc(item['captured_at']) <= start + timedelta(seconds=150)):
        return 'check_archive'
    if approved and approved[0] > source['reference_date'] and approved[1] == sha:
        return 'company_decision_exists'
    return 'inspect_changed_original'


def plan(ledger, sources, robots, decisions):
    selected = {s['source_key']:(row['authority_key'],s) for row in ledger['prefectures']
                for s in row['selected_public_sources']}
    if len(sources) != len(selected) or set(selected) != {s['source_key'] for s in sources}:
        raise ValueError('Selected series changed')
    counts, groups = Counter(), defaultdict(list)
    for source in sources:
        key = source['source_key']
        authority, prior = selected[key]
        if authority != source['authority_key'] or any(source[f] != prior[f] for f in prior):
            raise ValueError('Selected metadata changed')
        decision = decisions.get(key)
        status = classify(source, robots[authority], decision)
        counts[status] += 1
        day = date.fromisoformat(prior['reference_date']).isoformat()
        groups[authority].append(dict(source=key, selected_date=day, check=status))
    # Keep every related population and register together even for a one-sided change.
    targets = [dict(authority=k, series=sorted(v,key=lambda row:row['source']))
               for k,v in groups.items() if any(s['check']=='inspect_changed_original' for s in v)]
    targets.sort(key=lambda r:(min(s['selected_date'] for s in r['series']
                 if s['check']=='inspect_changed_original'),r['authority']))
    exceptions = {key:sorted(row['source'] for rows in groups.values() for row in rows if row['check']==key)
                  for key in sorted(counts) if key not in ('inspect_changed_original','same_bytes_at_selected_url')}
    return dict(authorities=len(groups),series=len(sources),checks=dict(sorted(counts.items())),
                inspect=targets, other_checks=exceptions, updates_verified=0)


def current(ledger,state):
    sources = json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']
    return plan(ledger,sources,state['robots'],corporate_decisions())


# Each assessment is finite. A new body, URL or unselected authority cannot enter it.
PROFILES = {
    'milano-combined': ('milano', '15538e78c56d9f79de96cc5eb76b3c9cd19b8b06a65cc69bc0b6dd9844c6a35e'),
    'potenza-combined': ('potenza', 'c0281d46110c697f723d30497180333d7ee37ed0f651fb05b11662699e639061'),
}
TOTALS = set("""identity_verified read_ok structure_verified census_reconciled tables physical_rows
sector_rows blank_rows header_errors width_errors identity_errors status_date_errors reversed_dates
observations listed renewal_update_in_progress pending distinct_identifiers duplicate_sections
conflicting_identifiers sector_repetitions nonblank_notes caption_date_candidates well_formed_json
result_ok declared_total total_available total_matches page_limit_reached distinct_source_ids
duplicate_source_ids invalid_source_ids schema_drift_rows blank_names blank_identifiers
malformed_date_cells unclassified_rows complete""".split())


def profile(key, raw):
    if key == 'milano-combined':
        from white_list_archive.acquisition import milano_refresh as reader
    elif key == 'potenza-combined':
        from white_list_archive.acquisition import potenza_refresh as reader
    else:
        raise ValueError('Unknown profile')
    data = reader.inspect(raw)
    out = {k:v for k,v in data.items() if k in TOTALS}
    if not out or any(type(v) not in (int,bool) or not 0 <= v <= 2_000_000 for v in out.values()):
        raise ValueError('Invalid profile')
    return out


def inspect_refresh(ledger, state, store):
    """Two aggregate inspections. A changed document alone proves no edition or update."""
    from hashlib import sha256
    from white_list_archive.acquisition import paired_discovery
    queue = current(ledger,state)
    by_key = {s['source_key']:s for s in json.loads(
        Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']}
    checks, private = {}, {}
    for group in queue['inspect']:
        for row in group['series']:
            key = row['source']
            if row['check'] != 'inspect_changed_original' or key not in PROFILES:
                continue
            authority, digest = PROFILES[key]
            if authority != group['authority']:
                continue
            try:
                source, robot = by_key[key], state['robots'][authority]
                url = source['resource_url']
                if robot['resources'][url]['sha256'] != digest:
                    checks[key] = dict(state='different_original')
                    continue
                metadata = _indexed_capture(robot,key,dict(source,sha256=digest),source['reference_date'])
                raw, proof = paired_discovery._verify(store,dict(url=url,state=metadata))
                if sha256(raw).hexdigest() != digest or proof['sha256'] != digest:
                    raise ValueError('Unexpected archive response')
                private[key] = proof
                checks[key] = dict(state='diagnostic_only',counts=profile(key, raw))
            except Exception:
                checks[key] = dict(state='unverified')
    return private, dict(checked_series=queue['series'], routing=queue['checks'], profiles=checks,
                         approvals=0, publications=0)
