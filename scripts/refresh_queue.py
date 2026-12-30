"""Plan work for the selected series using exact resource identities. No delivery credit."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from white_list_archive.acquisition.archive_selection import _indexed_capture, _capture_timestamp_utc


def corporate_decisions():
    from company_index import reviews
    decisions = {}
    for trial, _ in reviews().values():
        for key, change in json.loads(trial.read_bytes())['changes'].items():
            decisions[key] = (change['reference_date'], change['sha256'])
    return decisions


def _mime(value):
    return str(value or '').split(';', 1)[0].strip().lower()


def _same_csv_export(url, destination, hosts):
    """Keep the robot's HTTPS rule and bind the rotating hop to this exact sheet."""
    from white_list_archive.acquisition.prefecture_robots import published_sheet_redirect
    if not isinstance(destination, str) or not published_sheet_redirect(url, destination, hosts):
        return False
    requested, resolved = urlsplit(url), urlsplit(destination)
    sheet = re.escape(requested.path.split('/')[-2])
    return (destination == resolved.geturl() and not resolved.fragment
            and resolved.netloc in (resolved.hostname, f'{resolved.hostname}:443')
            and requested.query == resolved.query
            and re.fullmatch(r'/pub/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+/[0-9]+/[0-9]+/\*/e@' + sheet,
                             resolved.path) is not None)


def _csv_receipt(member, robot, authority, start, end):
    """Match one pinned, undated observation. Never copy a public date to it."""
    from white_list_archive.parsers import reviewed_mutable
    url, key = member['resource_url'], member['source_key']
    binding, = [s for s in authority['sources'] if s['source_key'] == key]
    entry = robot['resources'][url]
    if (member.get('resources') or binding['part'] != 'main' or binding['url'] != url
            or binding['approved_sha256'] != member['sha256']
            or any(binding[f] != member[f] for f in ('parser', 'population_scope'))
            or member['source_page_url'] not in authority['landing_pages']
            or not _same_csv_export(url, entry['resolved_url'], authority['allowed_hosts'])):
        return None

    size, digest = reviewed_mutable.PINS[member['parser']][2:]
    if (member['sha256'] == digest or entry['archived_sha256'] != digest
            or not reviewed_mutable.eligible(dict(member, sha256=entry['sha256'], reference_date=''))
            or entry['role'] != 'source' or entry['source_keys'] != [key]
            or entry['last_checked_at'] != robot['checked_at'] or robot['captured_urls'].count(url) != 1
            or type(entry['byte_size']) is not int or entry['byte_size'] != size or _mime(entry['content_type']) != 'text/csv'):
        return None

    item = _indexed_capture(robot, key, dict(member, sha256=digest, byte_size=size), member['reference_date'])
    # Multiple past captures of the same bytes are normal. The current
    # receipt must be unique and fall within this successful robot check.
    history = entry['capture_history']
    times = (_capture_timestamp_utc(row.get('captured_at')) for row in history)
    if (entry['capture_ids'] != [item['capture_id']] or item['reference_date'] is not None
            or type(item['http_status']) is not int or _mime(item['content_type']) != 'text/csv'
            or not start <= _capture_timestamp_utc(item['captured_at']) <= end
            or sum(row['capture_id'] == item['capture_id'] for row in history) != 1
            or sum(start <= t <= end for t in times if t is not None) != 1):
        return None
    return item['capture_id']


def _pinned_csv_pair(source, robot, undecided):
    """Metadata only. Require both fresh Lodi receipts, never infer an edition."""
    from white_list_archive.acquisition.prefecture_robots import CATALOG
    if undecided is None:
        undecided = json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']
    pair = [s for s in undecided if s['authority_key'] == 'lodi']
    if (len(pair) != 2 or source not in pair
            or {s['parser'] for s in pair} != {'lodi_listed', 'lodi_applicants'}
            or robot['population_mapping_reviewed'] is not True or robot['mode'] != 'capture'
            or any(robot[f] != [] for f in ('pending_urls', 'pending_queue', 'errors'))):
        return False
    catalog = json.loads(CATALOG.read_bytes())
    authority, = [r for r in catalog['robots'] if r['authority_key'] == 'lodi']
    if (catalog['schema_version'] != 1 or authority['population_mapping_reviewed'] is not True
            or len(authority['sources']) != 2 or not isinstance(authority['allowed_hosts'], list)
            or not isinstance(robot['captured_urls'], list)):
        return False
    start = _capture_timestamp_utc(robot['checked_at'])
    end = start + timedelta(seconds=min(authority['time_budget_seconds'], 150))
    ids = {_csv_receipt(s, robot, authority, start, end) for s in pair}
    return None not in ids and len(ids) == 2


def classify(source, robot, approved, *, undecided=None):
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
        if source['authority_key'] == 'lodi' and not approved:
            try:
                if _pinned_csv_pair(source, robot, undecided):
                    return 'review_pinned_csv_redirect'
            except (KeyError, AttributeError, OSError, OverflowError, TypeError, ValueError):
                pass  # Missing or ambiguous evidence keeps the ordinary redirect check.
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
    if (not isinstance(ids,list) or ids.count(item['capture_id']) != 1
            or item['byte_size'] != entry.get('byte_size')
            or _mime(item['content_type']) != _mime(entry.get('content_type'))
            or not start <= _capture_timestamp_utc(item['captured_at']) <= start + timedelta(seconds=150)):
        return 'check_archive'
    if approved and approved[0] > source['reference_date'] and approved[1] == sha:
        return 'company_decision_exists'
    return 'inspect_changed_original'


def _check_times(source, robot, check):
    """Expose check metadata, never an inferred edition or a verified original."""
    def stamp(value):
        return _capture_timestamp_utc(value)

    def format_stamp(value):
        return value.isoformat() if value is not None else None

    matches = robot.get('authority_key') == source['authority_key']
    attempt = stamp(robot.get('checked_at')) if matches else None
    successful = stamp(robot.get('last_successful_check_at')) if matches else None
    # A successful time cannot be later than the attempt on this frozen state.
    if attempt is None or (successful is not None and successful > attempt):
        successful = None
    resource = None
    # A bundle needs its own component-wise review. Do not copy the authority
    # timestamp onto a source that was not actually checked.
    if attempt is not None and not source.get('resources') and len(source['sha256']) == 64:
        url = source.get('resource_url')
        entry = robot.get('resources', {}).get(url, {})
        keys = entry.get('source_keys')
        if (entry.get('role') == 'source'
                and (entry.get('resolved_url') == url or check == 'review_pinned_csv_redirect')
                and isinstance(keys, list) and keys.count(source['source_key']) == 1):
            resource = stamp(entry.get('last_checked_at'))
            if resource is not None and resource > attempt:
                resource = None
    status = robot.get('status') if matches else None
    return dict(authority_status=status if status in ('baseline', 'changed', 'unchanged', 'partial') else None,
                authority_checked_at=format_stamp(attempt),
                authority_last_successful_check_at=format_stamp(successful),
                resource_last_checked_at=format_stamp(resource))


def plan(ledger, sources, robots, decisions):
    selected = {s['source_key']:(row['authority_key'],s) for row in ledger['prefectures']
                for s in row['selected_public_sources']}
    if len(sources) != len(selected) or set(selected) != {s['source_key'] for s in sources}:
        raise ValueError('Selected series changed')
    counts, groups = Counter(), defaultdict(list)
    series_checks = []
    undecided = [s for s in sources if not decisions.get(s['source_key'])]
    for source in sources:
        key = source['source_key']
        authority, prior = selected[key]
        if authority != source['authority_key'] or any(source[f] != prior[f] for f in prior):
            raise ValueError('Selected metadata changed')
        decision = decisions.get(key)
        status = classify(source, robots[authority], decision, undecided=undecided)
        counts[status] += 1
        day = date.fromisoformat(prior['reference_date']).isoformat()
        groups[authority].append(dict(source=key, selected_date=day, check=status))
        series_checks.append(dict(authority=authority, source=key, selected_date=day, check=status,
                                  **_check_times(source, robots[authority], status)))
    # Keep every related population and register together even for a one-sided change.
    targets = [dict(authority=k, series=sorted(v,key=lambda row:row['source']))
               for k,v in groups.items() if any(s['check']=='inspect_changed_original' for s in v)]
    targets.sort(key=lambda r:(min(s['selected_date'] for s in r['series']
                 if s['check']=='inspect_changed_original'),r['authority']))
    exceptions = {key:sorted(row['source'] for rows in groups.values() for row in rows if row['check']==key)
                  for key in sorted(counts) if key not in ('inspect_changed_original','same_bytes_at_selected_url')}
    return dict(authorities=len(groups),series=len(sources),checks=dict(sorted(counts.items())),
                inspect=targets, other_checks=exceptions,
                series_checks=sorted(series_checks, key=lambda row: (row['authority'], row['source'])),
                updates_verified=0)


def current(ledger,state):
    sources = json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']
    return plan(ledger,sources,state['robots'],corporate_decisions())


# Each assessment is finite. A new body, URL or unselected authority cannot enter it.
PROFILES = {
    'milano-combined': ('milano', '07912e8129ebc47116d41a81610c8b327b48813fa1e888acc17ddbc9757c2c9a'),
    'potenza-combined': ('potenza', 'c0281d46110c697f723d30497180333d7ee37ed0f651fb05b11662699e639061'),
}
TOTALS = set("""identity_verified read_ok structure_verified census_reconciled tables physical_rows
sector_rows blank_rows header_errors width_errors identity_errors status_date_errors reversed_dates
observations listed renewal_update_in_progress pending distinct_identifiers duplicate_sections
conflicting_identifiers sector_repetitions nonblank_notes caption_date_candidates well_formed_json
result_ok declared_total total_available total_matches page_limit_reached distinct_source_ids
duplicate_source_ids invalid_source_ids schema_drift_rows blank_names blank_identifiers
malformed_date_cells unclassified_rows complete
strict_decode_error strict_html_error strict_closure_error strict_census_error recovery_read_ok localization_ok
undefined_cp1252_bytes recovery_tables recovery_titles recovery_headers recovery_physical_rows
recovery_sector_rows recovery_html_errors affected_name affected_office affected_identifier
affected_status_or_start affected_expiry affected_note quarantined_rows unlocated_bytes
intact_sector_rows intact_observations intact_width_errors intact_identity_errors
intact_status_date_errors intact_duplicate_sections intact_reversed_dates
intact_conflicting_identifiers intact_sector_repetitions""".split())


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


def _potenza_signatures(source, metadata, raw, counts, *, boundary=None):
    """Only whole-edition comparisons. Use the existing observation-day convention."""
    from hashlib import sha256
    from tempfile import TemporaryDirectory
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.publishing.public_contract import public_record
    from white_list_archive.publishing.publication_handoff import records_digest
    from white_list_archive.acquisition.auto_transform import _parser_revision
    if boundary is None:
        digest, day, expected = (PROFILES['potenza-combined'][1], '2026-12-13',
                                 dict(listed=272, pending=376, renewal_update_in_progress=410))
    else:
        digest, day, expected = boundary
    count = sum(expected.values())
    if (source['source_key']!='potenza-combined' or source['authority_key']!='potenza'
            or source['population_scope']!='listed_and_applicant' or source['parser']!='potenza_combined'
            or metadata['sha256']!=digest or sha256(raw).hexdigest()!=digest
            or _capture_timestamp_utc(metadata['captured_at']).date().isoformat()!=day
            or not counts.get('complete') or counts.get('physical_rows')!=count
            or any(counts.get(k)!=v for k,v in expected.items())):
        raise ValueError('Different observation boundary')
    cfg = dict(source,reference_date=day,sha256=digest,expected_source_rows=count)
    with TemporaryDirectory(prefix='verified-observation-') as tmp:
        path = Path(tmp)/'snapshot.json'
        path.write_bytes(raw)
        batch = registry._parse_source(path,cfg)
    # The semantic pin covers the parser output before the approved public adapter.
    semantic = registry._semantic_digest(batch.records)
    projected = registry._adapt_potenza_public_fields(batch,source['parser'])
    records = [public_record(row) for row in projected.records]
    if (len(records)!=count or len({r['record_locator'] for r in records})!=count
            or any(r['source_key']!=source['source_key'] or r['reference_date']!=day
                   or r['capture_sha256']!=digest or not r['name'] for r in records)
            or Counter(r['source_status'] for r in records)!=expected
            or _parser_revision(batch,cfg['parser'])!='potenza_combined@2'):
        raise ValueError('Potenza parser census differs')
    return dict(observed_on=day, parser_revision='potenza_combined@2', source_sha256=digest,
                semantic_sha256=semantic,
                public_records_sha256=records_digest(records), publication_approved=False)


def _potenza_repeat(robot, source, metadata, raw, store, private):
    from white_list_archive.acquisition import paired_discovery
    url = source['resource_url']
    previous, = [e for e in robot['resources'][url]['capture_history']
                 if e['source_key']==source['source_key'] and e['sha256']==metadata['sha256']
                 and e['http_status']==200 and e['byte_size']==len(raw)
                 and _capture_timestamp_utc(e['captured_at']).date().isoformat()=='2026-12-12']
    if previous['capture_id']==metadata['capture_id']:
        raise ValueError('Duplicate receipt')
    earlier, proof = paired_discovery._verify(store,dict(url=url,state=previous))
    if earlier!=raw:
        raise ValueError('Changed original')
    private['potenza_previous'] = proof



# Exact new boundary: the current original and two frozen metadata receipts
# are already identified by the census. The 16 December day is an observation,
# not an official edition date. Keep the 13 December comparison baseline.
POTENZA_NEXT = (
    '559a7ac1728be403369afe74d344fbaf65b3a76f836cc62604dbebaeec27a431',
    450312, '2026-12-15T17:21:12.731103+00:00', '2026-12-16T15:30:24.995889+00:00',
    dict(listed=271, pending=381, renewal_update_in_progress=411),
)


def _successor_boundary(source, robot, entry, physical, after):
    """Two distinct dated captures of one body. The second day is observational only."""
    from datetime import date
    key, digest = source['source_key'], entry['sha256']
    rows = robot['resources'][source['resource_url']]['capture_history']
    days = {}
    seen = set()
    for item in rows:
        if (item.get('source_key') != key or item.get('sha256') != digest
                or item.get('byte_size') != entry['byte_size'] or item.get('http_status') != 200
                or item.get('reference_date') is not None):
            continue
        stamp = _capture_timestamp_utc(item['captured_at'])
        if not stamp or stamp.date() <= date.fromisoformat(after):
            continue
        if not item['capture_id'] or item['capture_id'] in seen:
            raise ValueError('Ambiguous observation receipt')
        seen.add(item['capture_id'])
        days.setdefault(stamp.date(), []).append((stamp, item['captured_at']))
    if len(days) < 2:
        raise ValueError('Two independent observation days required')
    first, second = [min(days[d])[1] for d in sorted(days)[:2]]
    expected = {k: physical[k] for k in ('listed', 'pending', 'renewal_update_in_progress')}
    return digest, entry['byte_size'], first, second, expected


def _potenza_next_comparison(source, robot, entry, raw, proof, store, physical, *, boundary=None):
    from hashlib import sha256
    from white_list_archive.acquisition import paired_discovery
    digest, size, prior_at, observed_at, expected = boundary or POTENZA_NEXT
    if (source['source_key'] != 'potenza-combined' or source['authority_key'] != 'potenza'
            or entry['sha256'] != digest or len(raw) != size or sha256(raw).hexdigest() != digest
            or proof['sha256'] != digest or proof['byte_size'] != size
            or proof['capture_id'] != entry['capture_id']):
        raise ValueError('Different Potenza original')
    url = source['resource_url']
    receipts = []
    for stamp in (prior_at, observed_at):
        selected, = [e for e in robot['resources'][url]['capture_history']
                     if e['source_key'] == source['source_key'] and e['sha256'] == digest
                     and e['captured_at'] == stamp and e['http_status'] == 200
                     and e['byte_size'] == size and e['reference_date'] is None]
        if selected == entry:
            checked = proof
        else:
            body, checked = paired_discovery._verify(store, dict(url=url, state=selected))
            if body != raw:
                raise ValueError('Different Potenza receipt body')
        if (checked['capture_id'] != selected['capture_id'] or checked['sha256'] != digest
                or checked['byte_size'] != size):
            raise ValueError('Different Potenza receipt identity')
        receipts.append((selected, checked))
    if receipts[0][0]['capture_id'] == receipts[1][0]['capture_id']:
        raise ValueError('Duplicate Potenza receipt')
    day = _capture_timestamp_utc(observed_at).date().isoformat()
    signatures = _potenza_signatures(source, receipts[1][0], raw, physical,
                                     boundary=(digest, day, expected))
    return dict(signatures, independently_verified_receipts=2,
                official_edition_date_verified=False), [item[1] for item in receipts]


# Compare at a fixed trial date so record locators do not drift with capture time.
# Never reuse that date as the edition of a replacement document.
HTML_PAIRS = ('biella', 'como', 'taranto')
BASELINES = (*HTML_PAIRS, 'potenza')


def comparison_trial(authority):
    """Use a bound corporate pair solely to compare records, never to grant reuse."""
    if authority == 'potenza':
        from company_index import reviews
        key = 'potenza-combined'
        trial, = [t for path, _ in reviews().values()
                  if set((t := json.loads(path.read_bytes()))['changes']) == {key}]
        series, = trial['config']['sources']
        if (series['authority_key'] != authority or series['register_key'] != 'potenza-ordinary'
                or series['source_key'] != key or series['population_scope'] != 'listed_and_applicant'
                or trial['parser_versions'] != {key: '2'} or series['parser'] != 'potenza_combined'):
            raise ValueError('Different Potenza comparison contract')
        return trial
    if authority not in HTML_PAIRS:
        raise ValueError('Unreviewed comparison')
    from company_index import reviews
    keys = {authority + '-listed', authority + '-applicants'}
    trial, = [t for path, _ in reviews().values()
              if set((t := json.loads(path.read_bytes()))['changes']) == keys]
    sources = trial['config']['sources']
    if (len(sources) != 2 or set(trial['parser_versions']) != keys
            or {s['source_key'] for s in sources} != keys
            or {s['population_scope'] for s in sources} != {'listed', 'applicant'}
            or any(s['authority_key'] != authority or s['register_key'] != authority + '-ordinary'
                   for s in sources)):
        raise ValueError('Incomplete comparison pair')
    return trial


def comparable(source, trial):
    key = source['source_key']
    baseline, = [s for s in trial['config']['sources'] if s['source_key'] == key]
    change = trial['changes'][key]
    if (any(baseline[k] != source[k] for k in (
            'authority_key', 'population_scope', 'register_key', 'parser', 'resource_url', 'source_page_url'))
            or any(baseline[k] != change[k] for k in ('sha256', 'reference_date', 'parser'))
            or baseline['expected_source_rows'] != change['count']
            or not re.fullmatch('[a-f0-9]{64}', baseline['semantic_sha256'])
            or baseline['reference_date'] <= source['reference_date']):
        raise ValueError('Trial no longer comparable')
    return baseline


def _trial_source(source):
    return comparable(source, comparison_trial(source['authority_key']))


def _compare_trial(source, robot, store):
    from hashlib import sha256
    from tempfile import TemporaryDirectory
    from white_list_archive.acquisition import paired_discovery
    from white_list_archive.acquisition.release_readiness import explicit_update_date
    from white_list_archive.publishing import public_national_registry as registry

    baseline = _trial_source(source)
    key, url = source['source_key'], source['resource_url']
    digest = robot['resources'][url]['sha256']
    entry = _indexed_capture(robot, key, dict(source, sha256=digest), source['reference_date'])
    if entry['byte_size'] > 2_000_000:
        raise ValueError('Review size limit')
    raw, proof = paired_discovery._verify(store, dict(url=url, state=entry))
    if (len(raw) != entry['byte_size'] or sha256(raw).hexdigest() != digest
            or proof['sha256'] != digest):
        raise ValueError('Original differs')
    result = dict(state='parser_review_required', baseline_date=baseline['reference_date'],
                  same_original=digest == baseline['sha256'], publication_approved=False)
    if baseline['parser'] == 'potenza_combined':
        # The same authenticated original already in memory can supply the
        # independent physical census. No second archive fetch and no inherited
        # edition date; an observation day is not an official reference date.
        result['physical_census'] = profile(key, raw)
        result['physical_reconciled'] = False
        result['reference_date_verified'] = False
    else:
        try:
            result['page_update_marker'] = explicit_update_date(raw, entry['captured_at'])
        except ValueError:
            result['page_update_marker'] = None
    try:
        with TemporaryDirectory(prefix='refresh-review-') as tmp:
            path = Path(tmp) / ('source.json' if baseline['parser'] == 'potenza_combined' else 'source.html')
            path.write_bytes(raw)
            batch = registry._parse_source(path, dict(baseline, sha256=digest))
        if batch.records:
            matches = (len(batch.records) == baseline['expected_source_rows']
                       and registry._semantic_digest(batch.records) == baseline['semantic_sha256'])
            result.update(state='same_trial_records' if matches else 'review_changed_records',
                          observations=len(batch.records), trial_observations=baseline['expected_source_rows'])
            if baseline['parser'] == 'potenza_combined':
                from white_list_archive.publishing.public_contract import public_record
                projected = registry._adapt_potenza_public_fields(batch, baseline['parser'])
                status_counts = Counter(public_record(row)['source_status'] for row in projected.records)
                physical = result['physical_census']
                expected = {name: physical.get(name, 0) for name in (
                    'listed', 'pending', 'renewal_update_in_progress')}
                result['physical_reconciled'] = bool(
                    physical.get('complete') is True
                    and physical.get('physical_rows') == physical.get('observations') == len(batch.records)
                    and len(projected.records) == len(batch.records)
                    and status_counts == Counter(expected))
    except Exception:
        # Parser messages can contain cell values. Retain the verified receipt only.
        pass
    if (key == 'potenza-combined' and digest != baseline['sha256']
            and result.get('physical_reconciled') is True
            and result['state'] == 'review_changed_records'):
        try:
            signatures, receipts = _potenza_next_comparison(
                source, robot, entry, raw, proof, store, result['physical_census'],
                boundary=_successor_boundary(source, robot, entry, result['physical_census'],
                                             baseline['reference_date']))
            result['next_trial_signatures'] = signatures
            proof = dict(proof, next_trial_receipts=receipts)
        except Exception:
            result['next_trial_signatures'] = dict(state='unverified')
    return proof, result


def inspect_refresh(ledger, state, store):
    """Bounded archive comparisons. A changed document alone proves no edition or update."""
    from hashlib import sha256
    from white_list_archive.acquisition import paired_discovery
    queue = current(ledger,state)
    by_key = {s['source_key']:s for s in json.loads(
        Path('data/publication/multi_prefecture_pilot.json').read_bytes())['sources']}
    checks, private, comparisons = {}, {}, {}
    for group in queue['inspect']:
        if group['authority'] == 'aosta':
            try:
                from white_list_archive.acquisition import aosta_refresh
                pair = {r['source']: by_key[r['source']] for r in group['series']
                        if r['check'] == 'inspect_changed_original'}
                if len(group['series']) != 2 or set(pair) != set(aosta_refresh.PINS):
                    raise ValueError('Both populations required')
                private['aosta'], checks['aosta'] = aosta_refresh.inspect(pair, state['robots']['aosta'], store)
            except Exception:
                checks['aosta'] = dict(state='unverified', publication_approved=False)
            continue
        for row in group['series']:
            key = row['source']
            if row['check'] != 'inspect_changed_original':
                continue
            name = group['authority']
            if name in BASELINES:
                try:
                    proof, comparisons[key] = _compare_trial(by_key[key], state['robots'][name], store)
                    private.setdefault('trial_comparisons', {})[key] = proof
                except Exception:
                    comparisons[key] = dict(state='unverified')
            if key not in PROFILES:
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
                counts = profile(key,raw)
                checks[key] = dict(state='diagnostic_only', counts=counts)
                if counts.get('read_ok') is False:
                    checks[key]['state'] = 'strict_read_failed'
                if key == 'potenza-combined' and counts.get('complete') is True:
                    try:
                        _potenza_repeat(robot,source,metadata,raw,store,private)
                        checks[key]['comparison'] = _potenza_signatures(source,metadata,raw,counts)
                    except Exception:
                        checks[key]['comparison'] = dict(state='unverified')
            except Exception:
                checks[key] = dict(state='unverified')
    return private, dict(checked_series=queue['series'], routing=queue['checks'], profiles=checks,
                         trial_comparisons=comparisons,
                         series_checks=queue['series_checks'],
                         review_targets=[group['authority'] for group in queue['inspect']],
                         approvals=0, publications=0)


# The old file can still be accessible after its official page switches to
# another attachment. This is separate from checking the fixed URL above.
def _linked_pair(pair, robot, snapshot, store, selected, classify_label):
    from white_list_archive.acquisition import rotating_coverage as rotation
    from white_list_archive.acquisition.dec03_landing_review import _Anchors

    def stop(reason):
        return {}, dict(state=reason)

    key = robot['authority_key']
    when = _capture_timestamp_utc(snapshot['checked_at'])
    roles = {s['population_scope']: s for s in pair}
    pages = sorted({s['source_page_url'] for s in pair})
    if (snapshot['authority_key'] != key or not when
            or snapshot.get('last_successful_check_at') != snapshot['checked_at']
            or snapshot.get('status') not in ('baseline', 'unchanged', 'changed')
            or not set(pages) <= set(robot['landing_pages'])):
        return stop('check_pages')
    links, evidence, labels_by_role = {}, {}, {}
    linked_targets = []
    for i, url in enumerate(pages):
        page = rotation._entry(snapshot, url, 'landing', when)
        if not page or not rotation.robots.allowed(url, robot['allowed_hosts']):
            return stop('check_pages')
        raw, evidence['page_' + str(i)] = rotation._verify(store, page)
        documents, _, _ = rotation.robots.discover_links(raw, url, robot['allowed_hosts'], key)
        anchors = _Anchors(url, documents)
        anchors.feed(raw.decode('utf-8', errors='strict'))
        anchors.close()
        if anchors.current is not None:
            return stop('ambiguous_links')
        for target, labels in anchors.labels.items():
            linked_targets.extend([target] * len(labels))
            hints = [classify_label(label, key) for label in labels]
            if not any(hints):
                continue
            role = hints[0]
            if (len(labels) != 1 or role not in roles or role in links
                    or roles[role]['source_page_url'] != url):
                return stop('ambiguous_links')
            links[role] = target
            labels_by_role[role] = labels[0]
    if set(links) != set(roles) or len(set(links.values())) != 2:
        # Preserve only unassigned discovery metadata for remote documentary
        # review; never infer roles from filenames or read candidate bodies here.
        summary = dict(state='review_link_labels')
        if len(linked_targets) == 2 and len(set(linked_targets)) == 2:
            candidates = []
            old_urls = {s['resource_url'] for s in pair}
            for url in linked_targets:
                doc = rotation._entry(snapshot, url, 'candidate', when)
                if (not doc or url in old_urls
                        or snapshot['resources'][url].get('resolved_url') != url
                        or url not in snapshot['discovered_documents']
                        or url not in snapshot['captured_urls']
                        or doc['state']['sha256'] in selected):
                    break
                candidates.append(doc['state'])
            all_items = list(evidence.values()) + candidates
            if len(candidates) == 2 and all(
                    len({s[k] for s in all_items}) == len(all_items)
                    for k in ('capture_id', 'sha256')):
                summary['unassigned_candidate_metadata'] = sorted(
                    (dict(sha256=s['sha256'], byte_size=s['byte_size']) for s in candidates),
                    key=lambda s: s['sha256'])
        return {}, summary
    if set(links.values()) & {s['resource_url'] for s in pair}:
        return stop('selected_link_present')
    inputs = {}
    for role, url in links.items():
        doc = rotation._entry(snapshot, url, 'candidate', when)
        if (not doc or snapshot['resources'][url].get('resolved_url') != url
                or url not in snapshot['discovered_documents']
                or url not in snapshot['captured_urls']):
            return stop('check_attachment')
        if doc['state']['sha256'] in selected:
            return stop('selected_content')
        inputs[role] = doc
    all_items = list(evidence.values()) + [doc['state'] for doc in inputs.values()]
    if any(len({s[k] for s in all_items}) != len(all_items) for k in ('capture_id', 'sha256')):
        return stop('conflicting_evidence')
    review = {}
    for role, entry in inputs.items():
        raw, evidence[role] = rotation._verify(store, entry)
        if roles[role].get('reference_date'):
            from white_list_archive.acquisition import replacement_evidence
            previous, review[role] = replacement_evidence.inspect(
                store, snapshot, roles[role], links[role], raw, labels_by_role[role], when)
            if previous:
                evidence['previous_' + role] = previous
    # Receipts and row data never enter the console. The original fingerprints
    # permit exact recovery from the same frozen robot revision for review.
    result = dict(state='review_replacement_pair',
                  originals={role: evidence[role]['sha256'] for role in sorted(roles)})
    if review:
        result['document_checks'] = review
    return evidence, result


def replacements(sources, refresh, catalog, state, store, classify_label):
    """Check up to two reviewed pages and two changed attachments per eligible register."""
    from concurrent.futures import ThreadPoolExecutor
    groups = defaultdict(list)
    selected = set()
    for source in sources:
        groups[source['authority_key']].append(source)
        selected.add(source['sha256'])
        selected.update(r['sha256'] for r in (source.get('resources') or {}).values())
    fixed = {row['source'] for row in refresh['series_checks']
             if row['check'] in ('same_bytes_at_selected_url', 'inspect_possible_reversion')}
    robots = {r['authority_key']: r for r in catalog['robots']}
    targets = [k for k, pair in sorted(groups.items()) if len(pair) == 2
               and len({s['register_key'] for s in pair}) == 1
               and {s['population_scope'] for s in pair} == {'listed', 'applicant'}
               and all(s['source_key'] in fixed and not s.get('resources') for s in pair)]
    if not set(targets) <= set(robots) or len(targets) > 106:
        raise ValueError('Invalid refresh roster')

    def check(key):
        try:
            return _linked_pair(groups[key], robots[key], state['robots'][key],
                                store, selected, classify_label)
        except Exception:
            return {}, dict(state='readback_unverified')

    private, results = {}, {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for key, (proof, row) in zip(targets, pool.map(check, targets), strict=True):
            if proof:
                private[key] = proof
            results[key] = row
    # A shared document cannot be assigned to different territorial pairs.
    seen = Counter(h for row in results.values() for h in row.get('originals', {}).values())
    for key, row in results.items():
        if any(seen[h] > 1 for h in row.get('originals', {}).values()):
            private.pop(key)
            results[key] = dict(state='shared_attachment')
    return private, dict(checked_pairs=len(targets), pairs_for_review=len(private),
                         outcomes=dict(Counter(r['state'] for r in results.values())),
                         results=results, approvals=0, publications=0)
