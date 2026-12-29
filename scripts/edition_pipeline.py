"""One plan per authority and register. No writes to the approved catalogue.

The protected census authenticates the original bytes. Only identifiers of
whole editions, review metadata and aggregate counts may leave this module.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re

from white_list_archive.acquisition import capture_bindings as bindings, changed_pins, population_scope
from white_list_archive.acquisition.archive_selection import _indexed_capture
from white_list_archive.publishing.frozen_release import configuration_sha256 as digest


def edition_key(authority, register, originals):
    """Same input under a new selector, wrapper or check time counts once."""
    if (not all(isinstance(s,str) and re.fullmatch('[a-z0-9][a-z0-9_-]*',s)
                for s in (authority, register)) or set(originals) not in ({'listed','applicant'}, {'listed_and_applicant'})
            or not all(isinstance(v, str) and re.fullmatch('[a-f0-9]{64}', v)
                       for v in originals.values())):
        raise ValueError('Missing population or document identity')
    return digest(dict(authority=authority, register=register, originals=originals))


OBSERVATION_BASIS = 'First recorded acquisition of the exact document. Official edition date unknown.'


def observation_checks(pair, evidence, snapshot):
    """No fallback for conflicting dates, stale receipts or unverified content."""
    checks = evidence['document_checks']
    if any(v.get('date_signal') == 'observation' for v in checks.values()):
        raise ValueError('Observation must be derived from the archive')
    if not any(v.get('date_signal') == 'no_explicit_date' for v in checks.values()):
        return checks
    if (snapshot['status'] not in ('changed', 'unchanged', 'baseline')
            or snapshot['checked_at'] != snapshot['last_successful_check_at']
            or set(checks) != {'listed', 'applicant'} or len(pair) != 2):
        raise ValueError('Partial check')
    result = {}
    for src in pair:
        role = src['population_scope']
        check = checks[role]
        if check.get('comparison') != 'different_tokens':
            raise ValueError('Content not confirmed')
        if check['date_signal'] != 'no_explicit_date':
            if check['date_signal'] not in ('concordant', 'label_only', 'margin_only') or not check.get('candidate_date'):
                raise ValueError('Conflicting date')
            result[role] = check
            continue
        if check.get('candidate_date') is not None:
            raise ValueError('Conflicting date')
        sha = evidence['originals'][role]
        url, = [u for u in snapshot['discovered_documents'] if u in snapshot['captured_urls']
                and snapshot['resources'][u]['sha256'] == sha]
        doc = snapshot['resources'][url]
        if (doc['archived_sha256'] != sha or doc['last_checked_at'] != snapshot['checked_at']
                or doc['resolved_url'] != url or snapshot['authority_key'] != src['authority_key']):
            raise ValueError('Missing current evidence')
        times = []
        for event in doc['capture_history']:
            if (event['sha256'] != sha or event['source_key'] != src['authority_key'] + '-robot-discovery'
                    or event['http_status'] != 200 or event['byte_size'] != doc['byte_size']
                    or not event.get('capture_id') or not event.get('captured_at')):
                continue
            at = datetime.fromisoformat(event['captured_at'])
            if at.tzinfo is None:
                raise ValueError('Missing timezone')
            times.append(at.astimezone(timezone.utc))
        day = min(times).date()
        if not date.fromisoformat(src['reference_date']) < day <= date.fromisoformat(snapshot['checked_at'][:10]):
            raise ValueError('Observation outside review window')
        result[role] = dict(check, date_signal='observation', candidate_date=day.isoformat())
    return result


def binding_packet(pair, candidate, snapshot, robot, review_url):
    """Only propose metadata for a replacement already attributed by the census."""
    if (len(pair) != 2 or {s['population_scope'] for s in pair} != {'listed', 'applicant'}
            or len({s['register_key'] for s in pair}) != 1
            or candidate['state'] != 'review_replacement_pair'
            or not bindings._REVIEW.fullmatch(review_url)):
        raise ValueError('Missing evidence')
    if population_scope.needs_review(candidate['originals']):
        raise ValueError('Mixed attachment requires population review')
    owner = robot['authority_key']
    if (snapshot['authority_key'] != owner or snapshot.get('status') not in {'baseline','changed','unchanged'}
            or snapshot['checked_at'] != snapshot['last_successful_check_at']
            or len(set(candidate['originals'].values())) != 2):
        raise ValueError('Review acquisition')
    resolved = observation_checks(pair, candidate, snapshot)
    rows = []
    for src in pair:
        role = src['population_scope']
        check = resolved[role]
        sha = candidate['originals'][role]
        if (src['authority_key'] != owner or src.get('resources')
                or check['comparison'] != 'different_tokens'
                or check['date_signal'] not in {'label_only', 'margin_only', 'concordant', 'observation'}
                or not date.fromisoformat(src['reference_date']) < date.fromisoformat(check['candidate_date'])
                <= date.fromisoformat(snapshot['checked_at'][:10])):
            raise ValueError('Review source or date')
        url, = [u for u in snapshot['discovered_documents']
                if u in snapshot['captured_urls'] and snapshot['resources'].get(u, {}).get('sha256') == sha]
        doc = snapshot['resources'][url]
        if (doc['role'] != 'candidate' or doc['resolved_url'] != url or doc['archived_sha256'] != sha
                or doc['last_checked_at'] != snapshot['checked_at'] or doc['source_keys']
                or not re.fullmatch('[a-f0-9]{64}', sha)
                or not any(c['source_key'] == owner + '-robot-discovery' and c['sha256'] == sha
                           and c['byte_size'] == doc['byte_size'] and c['http_status'] == 200
                           and c['capture_id'] in doc['capture_ids'] for c in doc['capture_history'])):
            raise ValueError('Review discovery receipt')
        row = dict(authority_key=owner, source_key=src['source_key'], population_scope=role,
                   landing_url=src['source_page_url'], url=url, sha256=sha, byte_size=doc['byte_size'],
                   review_url=review_url, replaces_sha256=src['sha256'])
        if type(row['byte_size']) is not int or row['byte_size'] <= 0 or not bindings._within_bound(row):
            raise ValueError('Review file size')
        rows.append(row)
    bindings._validate_pair(robot, rows)
    if not bindings._needs_capture(robot, rows, pair):
        raise ValueError('Superseded baseline')
    return rows


def metrics(events):
    """A cohort is a set of unique complete versions, never a sum of job counters."""
    states = defaultdict(set)
    for event in events:
        key = edition_key(event['authority'], event['register'], event['originals'])
        states[key].update(event['stages'])
    counts = Counter()
    for steps in states.values():
        if 'acquired' not in steps or not steps <= {'acquired','verified','validated','approved','live'}:
            raise ValueError('Invalid cohort')
        for downstream, upstream in [('live','approved'),('approved','validated'),
                                     ('validated','verified'),('verified','acquired')]:
            if downstream in steps and upstream not in steps:
                raise ValueError('Unsupported stage')
        counts.update(steps)
    def rate(a,b):
        return dict(numerator=counts[a], denominator=counts[b],
                    ratio=round(counts[a]/counts[b],6) if counts[b] else None)
    return dict(acquired=counts['acquired'], verified=counts['verified'], validated=counts['validated'],
                approved=counts['approved'], live=counts['live'], backlog=counts['acquired']-counts['live'],
                validation=rate('validated','acquired'), publication=rate('live','validated'))


def selected_route(group, checks):
    roles = {s['population_scope'] for s in group}
    if len(roles) != len(group) or roles not in ({'listed', 'applicant'}, {'listed_and_applicant'}):
        return 'review_population_scope'
    states = {checks.get(s['source_key']) for s in group}
    if (states == {'review_pinned_csv_redirect'}
            and {(s['source_key'], s['population_scope']) for s in group}
            == {('lodi-listed', 'listed'), ('lodi-applicants', 'applicant')}
            and all(s.get('authority_key') == 'lodi' and s.get('register_key') == 'lodi-ordinary'
                    and not s.get('resources') for s in group)):
        # A reviewed download route does not establish a new edition.
        return 'review_pinned_csv_redirect'
    if ('inspect_possible_reversion' in states and
            states <= {'same_bytes_at_selected_url','inspect_possible_reversion'}):
        return 'recheck_current_links'
    if not states <= {'same_bytes_at_selected_url', 'inspect_changed_original', 'company_decision_exists',
                      'check_bundle'}:
        return 'recover_original_check'
    if any(s.get('resources') for s in group) or 'check_bundle' in states:
        return 'verify_bundle_members'
    if 'inspect_changed_original' in states:
        return 'review_combined' if 'listed_and_applicant' in roles else 'review_changed_population'
    if 'company_decision_exists' in states:
        return 'resume_register_review'
    return 'watch_selected'


_ATTACHMENT = re.compile(r'\.(?:pdf|docx?|xlsx?|ods|zip)\Z', re.I)


def unlinked_selection(group, robot, snapshot):
    """Populations whose selected attachment has left its own official page.

    The old address usually keeps answering with the approved bytes, so the
    fixed-URL check alone cannot support `watch_selected`. Return None when the
    page check is incomplete. No replacement, role or edition date is inferred.
    """
    pages = {s['source_page_url'] for s in group}
    if (not isinstance(snapshot, dict) or snapshot.get('authority_key') != robot['authority_key']
            or snapshot.get('status') not in {'baseline', 'changed', 'unchanged'}
            or not snapshot.get('checked_at')
            or snapshot['checked_at'] != snapshot.get('last_successful_check_at')
            or not pages <= set(robot['landing_pages'])
            or not pages <= set(snapshot['captured_urls'])):
        return None
    # A web table or shared sheet is updated in place and has no link to lose.
    current = set(snapshot['discovered_documents']) | set(robot['landing_pages'])
    return sorted({s['population_scope'] for s in group
                   if _ATTACHMENT.search(s['resource_url']) and s['resource_url'] not in current})


def plan(census, revision, selector, national, state, catalog, gaps, review_url, trials=()):
    robots = {r['authority_key']: r for r in catalog['robots']}
    if (census.get('report_verified') is not True or census['selector'] != selector['release_tag']
            or census['revision'] != revision or set(robots) != set(state['robots'])
            or len(robots) != len(catalog['robots']) or census['roster'] != len(robots)):
        raise ValueError('Unverified national inputs')
    groups = defaultdict(list)
    for s in national['sources']:
        groups[s['authority_key'],s['register_key']].append(s)
    missing = {r['authority']:r['action'] for r in gaps}
    selected = {k for k,_ in groups}
    if (set(missing) != set(robots) - selected or len(missing) != len(gaps)
            or not selected <= robots.keys() or census['gaps'] != len(missing)):
        raise ValueError('Incomplete national plan')
    checks = {s['source']:s['check'] for s in census['selected_refresh']['series_checks']}
    if (len(checks) != len(census['selected_refresh']['series_checks']) or
            set(checks) != {s['source_key'] for s in national['sources']}):
        raise ValueError('Incomplete selected series')
    tracked = {}
    for stem, trial in trials:
        srcs = trial['config']['sources']
        if any(s['parser'].startswith('selective_') or s.get('resources') for s in srcs):
            continue
        by_register = defaultdict(dict)
        for s in srcs:
            by_register[s['authority_key'],s['register_key']][s['population_scope']] = s['sha256']
        for (k, reg), ids in by_register.items():
            if set(ids) in ({'listed','applicant'}, {'listed_and_applicant'}):
                tracked[edition_key(k,reg,ids)] = stem
    first = census.get('first_delivery')
    if first is not None and set(first) != set(missing):
        raise ValueError('Mismatched first edition evidence')
    work = []
    proposals = {}
    for key, route in sorted(missing.items()):
        delivery = (first or {}).get(key, {})
        item = dict(authority=key, register=None, intake=route, action=delivery.get('next_action',route))
        for field in ('packet_sha256','trial_sha256'):
            if field in delivery:
                if not re.fullmatch('[a-f0-9]{64}',delivery[field]):
                    raise ValueError('Invalid first delivery reference')
                item[field] = delivery[field]
        if 'pin_review_sha256' in delivery:
            if item['action'] != 'review_changed_inputs':
                raise ValueError('Unexpected acquisition review')
            rows = changed_pins.reproduce(robots[key], state['robots'][key], revision,
                                          delivery['pin_review_sha256'], review_url, digest)
            population_scope.require_compatible(rows)
            proposals[key] = rows
            item['binding_sha256'] = digest(rows)
        work.append(item)
    for (key, register), group in sorted(groups.items()):
        robot = robots[key]
        item = dict(authority=key, register=register, action=selected_route(group, checks))
        work.append(item)
        if item['action'] in ('review_combined', 'review_changed_population', 'resume_register_review'):
            comparisons = census['selected_refresh'].get('trial_comparisons', {})
            states = [comparisons.get(s['source_key'],{}).get('state') for s in group]
            if states and all(x == 'same_trial_records' for x in states):
                item['action'] = 'resume_register_review'
        # The replacement census covers one ordinary pair per authority. Combined
        # lists and multiple regimes need this check before they can rest.
        if item['action'] == 'watch_selected' and key not in census['replacements']['results']:
            unlinked = unlinked_selection(group, robot, state['robots'][key])
            if unlinked is None:
                item['action'] = 'recover_original_check'
            elif unlinked:
                item.update(action='review_unlinked_selection', unlinked=unlinked)
            continue
        if item['action'] not in ('watch_selected','recheck_current_links') or len(group) != 2:
            continue
        if item['action'] == 'recheck_current_links':
            item['selected_url_signal'] = 'inspect_possible_reversion'
        hint = census['replacements']['results'].get(key)
        if not hint:
            continue
        if hint['state'] != 'review_replacement_pair':
            item['action'] = hint['state']
            continue
        item['version'] = version = edition_key(key, register, hint['originals'])
        item['originals'] = hint['originals']
        item['verified'] = all(c.get('candidate_date') and c.get('comparison') == 'different_tokens'
                               and c.get('date_signal') in {'concordant','label_only','margin_only'}
                               for c in (hint.get('document_checks', {}).get(r, {}) for r in ('listed','applicant')))
        if population_scope.needs_review(item['originals']):
            item.update(action='review_population_scope', reason='mixed_attachment', verified=False)
            continue
        if version in tracked:
            item.update(action='resume_tracked_review', trial=tracked[version])
            continue
        snapshot = state['robots'][key]
        try:
            resolved = observation_checks(group, hint, snapshot)
            if not item['verified']:
                observed = {k:v['candidate_date'] for k,v in resolved.items() if v['date_signal']=='observation'}
                if not observed:
                    raise ValueError('Unverified change')
                item['observed_on'] = observed
        except (KeyError, ValueError, TypeError):
            item['action'] = 'review_dates_or_contents'
            continue
        try:
            rows = binding_packet(group, hint, snapshot, robot, review_url)
        except (ValueError, KeyError, TypeError):
            item['action'] = 'review_capture_contract'
            continue
        enrolled = {p['source_key']: p['sha256'] for p in robot.get('capture_bindings', [])}
        if enrolled != {p['source_key']:p['sha256'] for p in rows}:
            proposals[key] = rows
            item.update(action='review_binding_packet', binding_sha256=digest(rows))
            continue
        try:
            for p in rows:
                _indexed_capture(snapshot, p['source_key'], dict(resource_url=p['url'],
                    sha256=p['sha256'], byte_size=p['byte_size'], population_scope=p['population_scope']),
                    resolved[p['population_scope']]['candidate_date'])
        except (KeyError, TypeError, ValueError):
            item['action'] = 'recover_series_receipt'
        else:
            item['action'] = 'review_physical_profile'
    for item in work:
        item['reconciliation'] = dict(next_action=(
            'verify_partitions' if item['register'] is None else
            'verify_physical_counts' if item['action'] == 'review_physical_profile' else
            'follow_edition_route'), distribution=False)
    priority = ('resume_tracked_review','review_physical_profile','review_binding_packet',
                'recover_series_receipt','review_changed_population','review_combined')
    work.sort(key=lambda i: (priority.index(i['action']) if i['action'] in priority else len(priority),
                             i['authority'], i['register'] or ''))
    return (dict(authorities=len(robots), selected_registers=len(groups), missing=len(gaps),
                 actions=dict(Counter(i['action'] for i in work)), work=work), proposals)



def prepare_all(report, inputs, summary, review_url, root=Path('.')):
    """Prepare binding drafts and record the next operation for every scope."""
    _, revision, state, national, selector = inputs
    if report['robot_revision'] != revision or report['selector'] != selector['release_tag']:
        raise ValueError('Coverage report has moved')
    base = root/'data'
    catalog = bindings.enrol(json.loads((base/'source_registry/prefecture_robots.json').read_bytes()), root)
    trials = [(p.stem,json.loads(p.read_bytes())) for p in (base/'publication/archive_trials').glob('*.json')]
    return plan(summary, revision, selector, national, state, catalog, report['queue'], review_url, trials)


def write_review_packet(sha, key, proposals, path):
    """Materialise only one independently reviewed public binding pair."""
    if not re.fullmatch('[a-z0-9-]+', key) or digest(proposals[key]) != sha:
        raise ValueError('Wrong acquisition packet')
    population_scope.require_compatible(proposals[key])
    with path.open('x', encoding='utf-8') as stream:
        json.dump(proposals[key], stream, indent=2, ensure_ascii=False)
        stream.write('\n')


def progress(work, documents, root=Path('.')):
    """Use a stable, named cohort. Keep selected, company and aggregate credit separate."""
    products = ('register', 'companies', 'aggregates')
    current = [dict(authority=i['authority'], register=i['register'], originals=i['originals'],
                    stages=['acquired','verified'] if i.get('verified') else ['acquired'])
               for i in work if 'version' in i]
    events = {product:list(current) for product in products}
    proofs = set()
    jobs = re.compile(r'https://github\.com/colazeta/italian-anti-mafia-whitelist/actions/runs/[1-9]\d*/job/[1-9]\d*')
    for doc in documents:
        stem = doc['trial']
        if not re.fullmatch('[a-z0-9][a-z0-9_-]{0,100}',stem):
            raise ValueError('Unsafe trial')
        trial = json.loads((root/'data/publication/archive_trials'/(stem+'.json')).read_bytes())
        sources = trial['config']['sources']
        population_scope.require_compatible(sources)
        scope, = {(s['authority_key'],s['register_key']) for s in sources}
        originals = {s['population_scope']:s['sha256'] for s in sources}
        identity = edition_key(*scope, originals)
        if (len(sources) != len(originals) or doc['trial_sha256'] != digest(trial)
                or any(s['parser'].startswith('selective_') for s in sources)
                or not jobs.fullmatch(doc['trial_job']) or doc['version'] != identity):
            raise ValueError('Invalid trial proof')
        if set(doc['products']) - set(products):
            raise ValueError('Unexpected product')
        for product in products:
            stages = ['acquired','verified','validated']
            detail = doc['products'].get(product, {})
            if detail:
                if (not re.fullmatch('[a-f0-9]{64}',detail['sha256'])
                        or not re.fullmatch(r'https://github\.com/colazeta/italian-anti-mafia-whitelist/pull/[1-9]\d*',
                                            detail['decision'])):
                    raise ValueError('Missing approved decision')
                live = 'live_job' in detail
                if live:
                    if not jobs.fullmatch(detail['live_job']) or detail['live_job'] == doc['trial_job']:
                        raise ValueError('No live verification')
                    proof = (product, detail['live_job'], detail['sha256'])
                    if (proof in proofs or detail['verified_files'] != 5 or
                            not re.fullmatch('public-data-[0-9]+-[0-9]+',doc['release_tag'])):
                        raise ValueError('Missing or repeated proof')
                    proofs.add(proof)
                elif 'verified_files' in detail:
                    raise ValueError('Unverified files')
                if product == 'companies':
                    receipt = root/'docs/publication/societa/review_receipts'/(stem+'.json')
                    result = json.loads(receipt.read_bytes())
                    if (result['trial_sha256'] != digest(trial)
                            or result['private_trial_verified'] is not True
                            or result['private_readback'] is not True
                            or result['corporate_projection']['sha256'] != detail['sha256']):
                        raise ValueError('Wrong corporate projection')
                elif product == 'aggregates':
                    row = detail['aggregate']
                    expected = Counter()
                    for c in trial['changes'].values():
                        expected.update(c['statuses'])
                    if (row['authority'] != scope[0] or row['proof'] != doc['trial_job']
                            or row['total'] != sum(expected.values())
                            or any(row[k] != n for k,n in expected.items())
                            or set(expected) != {'pending','listed','renewal_update_in_progress'}
                            or min(expected.values()) < 10
                            or digest({k:v for k,v in row.items() if k != 'proof'}) != detail['sha256']):
                        raise ValueError('Wrong aggregate comparison')
                elif live:
                    fulfilled = json.loads((root/'data/publication/fulfilled_replays.json').read_bytes())
                    if not any(r['release_tag'] == doc['release_tag']
                               and str(r['verification_job']) == detail['live_job'].split('/')[-1]
                               and r['selector_sha256'] == detail['sha256']
                               and name == stem+'.json' for name,r in fulfilled.items()):
                        raise ValueError('No matching national receipt')
                else:
                    req = json.loads((root/'data/publication/archive_replay_requests'/(stem+'.json')).read_bytes())
                    if req['archive_delivery']['trial_file'] != 'data/publication/archive_trials/'+stem+'.json' or digest(req) != detail['sha256']:
                        raise ValueError('No reviewed delivery request')
                stages.append('approved')
                if live:
                    stages.append('live')
            events[product].append(dict(authority=scope[0], register=scope[1],
                                        originals=originals, stages=stages))
    return {k:metrics(rows) for k,rows in events.items()}


def load_progress(root=Path('.')):
    return [json.loads(p.read_bytes()) for p in
            sorted((root/'docs/operations/edition-progress').glob('*.json'))]


def load_cohorts(root=Path('.')):
    history = []
    for path in sorted((root/'docs/operations/edition-cohorts').glob('*.json')):
        batch = json.loads(path.read_bytes())
        if (not re.fullmatch('[a-f0-9]{40}',batch['revision'])
                or not re.fullmatch('public-data-[0-9]+-[0-9]+',batch['release_tag'])
                or not bindings._REVIEW.fullmatch(batch['review_url'])):
            raise ValueError('Missing cohort evidence')
        for row in batch['editions']:
            identity = edition_key(row['authority'],row['register'],row['originals'])
            if type(row['verified']) is not bool:
                raise ValueError('Invalid review state')
            history.append(dict(row,version=identity))
    return history


def acquisition_time(robot, originals, as_of):
    """Earliest complete discovery of these exact bytes, independent of later checks."""
    owner = robot['authority_key']
    if (set(originals) != {'listed', 'applicant'} or len(set(originals.values())) != 2
            or not all(re.fullmatch('[a-f0-9]{64}', sha) for sha in originals.values())):
        return None
    earliest = {}
    for resource in robot.get('resources', {}).values():
        for event in resource.get('capture_history', ()):
            sha = event.get('sha256')
            if (sha not in originals.values() or event.get('source_key') != owner + '-robot-discovery'
                    or event.get('http_status') != 200 or type(event.get('byte_size')) is not int
                    or event['byte_size'] <= 0):
                continue
            try:
                when = datetime.fromisoformat(event['captured_at'])
            except (KeyError, TypeError, ValueError):
                continue
            if when.tzinfo is None or when > as_of:
                continue
            earliest[sha] = min(when, earliest.get(sha, when))
    return max(earliest.values()).astimezone(timezone.utc) if len(earliest) == 2 else None


def prioritise_waiting(work, robots, as_of):
    """Keep approved handoffs first. Compare ages only within an operational stage."""
    waiting = []
    for item in work:
        if 'version' not in item or item['action'] == 'watch_selected':
            continue
        robot = robots.get(item['authority'], {})
        start = (acquisition_time(robot, item['originals'], as_of)
                 if robot.get('authority_key') == item['authority'] else None)
        item['acquired_pair_at'] = start.isoformat() if start else None
        item['waiting_hours'] = int((as_of - start).total_seconds() // 3600) if start else None
        waiting.append(item)

    def priority(item):
        if 'approved' in item.get('products', {}).values():
            return 0
        if item['action'] in ('resume_tracked_review', 'resume_product_review'):
            return 1
        if item['action'] in ('review_physical_profile', 'review_binding_packet', 'recover_series_receipt'):
            return 2
        return 3

    # Preserve the other queues in their original slots, except for an
    # already approved handoff which takes precedence over new research.
    waiting.sort(key=lambda i: (priority(i), i['acquired_pair_at'] is None,
                                i['acquired_pair_at'] or '', i['version']))
    work.sort(key=lambda i: priority(i) != 0)
    positions = iter(waiting)
    work[:] = [next(positions) if 'waiting_hours' in i else i for i in work]
    return dict(as_of=as_of.isoformat(), pending_pairs=len(waiting),
                age_unknown=sum(i['waiting_hours'] is None for i in waiting),
                at_least_48h_from_discovery=sum((i['waiting_hours'] or 0) >= 48 for i in waiting),
                approved_pending=sum(priority(i) == 0 for i in waiting))


def review(report, inputs, summary, review_url, root=Path('.')):
    national_plan, packets = prepare_all(report, inputs, summary, review_url, root)
    docs = load_progress(root)
    cohorts = load_cohorts(root)
    national_plan['conversion'] = progress(national_plan['work'] + cohorts,docs,root)
    national_plan['cohort_versions'] = len({c['version'] for c in cohorts})
    known = {doc['version']:doc for doc in docs}
    for item in national_plan['work']:
        doc = known.get(item.get('version'))
        if doc is None:
            continue
        item['products'] = {key:('live' if 'live_job' in doc['products'].get(key, {}) else
                                  'approved' if doc['products'].get(key) else 'validated')
                            for key in ('register','companies','aggregates')}
        item['action'] = ('watch_selected' if item['products']['register'] == 'live'
                          else 'resume_product_review')
    national_plan['actions'] = dict(Counter(i['action'] for i in national_plan['work']))
    national_plan['acquisition_wait'] = prioritise_waiting(
        national_plan['work'], inputs[2]['robots'], datetime.now(timezone.utc))
    national_plan['cohort'] = 'documented_replacement_pairs_and_tracked_progress'
    return national_plan, packets

def reproduce(measurement, item, group, pins, national, selector, revision, checks):
    """Rebuild the exact trial from known metadata. No document, record or URL from logs."""
    if (item['action'] != 'review_physical_profile'
            or measurement['authority'] != item['authority']
            or measurement['step'] != 'review_private_draft' or 'hold' in measurement
            or measurement['checks'] or len(group) != 2 or len(pins) != 2):
        raise ValueError('Unverified replacement')
    population_scope.require_compatible(pins)
    edits = {}
    for previous in group:
        key, role = previous['source_key'],previous['population_scope']
        change = measurement['changes'][key]
        pin, = [p for p in pins if p['source_key']==key]
        observed = item.get('observed_on', {}).get(role)
        day = observed or checks[role]['candidate_date']
        if (previous['authority_key'] != item['authority'] or previous['register_key'] != item['register']
                or pin['replaces_sha256'] != previous['sha256'] or pin['population_scope'] != role
                or pin['sha256'] != item['originals'][role] or change['sha256'] != pin['sha256']
                or change['reference_date'] != day or change['parser'] != previous['parser']
                or type(change['count']) is not int or change['count'] <= 0
                or set(change['statuses']) - {'listed','pending','renewal_update_in_progress'}
                or sum(change['statuses'].values()) != change['count']
                or not re.fullmatch('[a-f0-9]{64}',change['records_sha256'])):
            raise ValueError('Wrong source evidence')
        row = dict(previous,reference_date=day,last_source_update=day,
                   resource_url=pin['url'],sha256=pin['sha256'],expected_source_rows=change['count'],
                   last_source_update_basis=('Explicit date in the margin of the reviewed attachment.'
                     if checks[role]['date_signal']=='margin_only' else
                     'Explicit date on the reviewed official attachment label.'),
                   notes='Archive comparison. Keep the two source populations and all source exceptions separate.')
        if observed:
            row.update(last_source_update=None, last_source_update_basis=OBSERVATION_BASIS)
        diagnostics = measurement['profiles'][key]['diagnostics']
        if 'sector_rows' in diagnostics:
            row['expected_sector_rows'] = diagnostics['sector_rows']
        edits[key] = row
    if (set(edits) != measurement['changes'].keys() or set(edits) != measurement['versions'].keys()
            or {s['population_scope'] for s in edits.values()} != {'listed','applicant'}):
        raise ValueError('Inconsistent population')
    after = dict(national,sources=[edits.get(s['source_key'],s) for s in national['sources']])
    trial = measurement['trial']
    if (trial['source_config_sha256'] != digest(after)
            or trial['baseline_manifest_sha256'] != digest(selector)
            or not re.fullmatch(r'docs/sources/[a-z0-9-]+\.md',trial['review_document'])):
        raise ValueError('Stale trial')
    proposal = dict(trial=trial,robot_revision=revision,parser_versions=measurement['versions'],
                    changes=measurement['changes'],config=dict(national,sources=list(edits.values())))
    if digest(proposal) != measurement['draft_sha256']:
        raise ValueError('Inconsistent draft')
    return proposal


def partial_route(item, measured):
    """Use only matching aggregate measurements. Never promote a held trial."""
    from white_list_archive.acquisition.partial_reconciliation import LOCAL
    pending = measured.get('partial_reconciliation', {})
    if not pending or measured.get('step') != 'review_layout' or 'hold' not in measured:
        return None
    if item.get('authority') != measured.get('authority') or not item.get('version'):
        return None
    if not set(pending) <= {'listed', 'applicant', 'listed_and_applicant'}:
        return None
    roles = {}
    for role, row in pending.items():
        if (row.get('version') != item['version'] or row.get('aggregate') != 'partial_review'
                or row.get('distribution') is not False or row.get('unit') != 'physical_grid_row'
                or row.get('companies') != 'hold' or row.get('register') != 'hold'):
            return None
        reasons = row.get('reasons', {})
        if (not reasons or set(reasons) - LOCAL or reasons != measured.get('residuals', {}).get(role)
                or any(type(n) is not int or n <= 0 for n in reasons.values())):
            return None
        keys = ('slots', 'parsed', 'non_record_slots', 'quarantined_rows', 'quarantined_pages')
        if any(type(row.get(k)) is not int or row[k] < 0 for k in keys):
            return None
        slots, parsed, excluded, held, pages = (row[k] for k in keys)
        if (not parsed or slots != parsed + excluded + held or held + pages != sum(reasons.values())
                or pages != reasons.get('unclassified_page', 0)
                or slots != measured.get('layout', {}).get(role, {}).get('grid_rows')):
            return None
        roles[role] = dict(parsed=parsed, suspended=held, denominator=parsed+held,
                           suspended_pages=pages, excluded=excluded)
    return dict(next_action='review_partial_counts', roles=roles, distribution=False)


def follow_measurement(work, result, summary, inputs, destination, root=Path('.')):
    _, revision, _, national, selector = inputs
    if (result['revision'] != revision or result['selector'] != selector['release_tag']
            or result['distribution'] is not False or result['scope'] != 'reviewed_successors'):
        raise ValueError('Unmatched preparation inputs')
    evidence = {m['authority']:m for m in result['sources']}
    if len(evidence) != len(result['sources']):
        raise ValueError('Ambiguous preparation')
    catalog = bindings.enrol(json.loads((root/'data/source_registry/prefecture_robots.json').read_bytes()), root)
    robots = {r['authority_key']:r for r in catalog['robots']}
    for item in work:
        key = item['authority']
        if item['action'] != 'review_physical_profile' or key not in evidence:
            continue
        measured = evidence[key]
        if 'hold' in measured:
            partial = partial_route(item, measured)
            item['reconciliation'] = partial or dict(next_action='repair_source_reader', distribution=False)
            item.update(action='repair_source_reader',step=measured['step'],checks=measured.get('checks',{}))
            continue
        try:
            proposal = reproduce(measured,item,[s for s in national['sources'] if s['authority_key']==key],
                robots[key]['capture_bindings'],national,selector,revision,
                summary['replacements']['results'][key]['document_checks'])
        except (ValueError,TypeError,KeyError):
            item.update(action='review_draft_mismatch')
            continue
        with (destination / (key+'-successor.json')).open('x') as out:
            json.dump(proposal,out)
        action = ('review_reader_contract' if measured.get('requires_production_reader_review')
                  else 'review_national_trial')
        item.update(action=action,draft_sha256=digest(proposal))
