"""Reconcile every gap against one immutable sweep. No live traffic or SQL."""
from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout, redirect_stderr
from html.parser import HTMLParser
import json
import logging
import os
from pathlib import Path
import re
import subprocess

from white_list_archive.acquisition import changed_pins
from white_list_archive.acquisition import capture_bindings, intake_evidence, worksheet_titles, first_delivery
from white_list_archive.acquisition import rotating_coverage as rotation
from white_list_archive.acquisition import single_pdf_intake
from white_list_archive.acquisition.archive_delivery import frozen_state
from white_list_archive.acquisition.dec03_landing_review import _Anchors, _population_label
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

MAX_PAGES = 6
MAX_FILES = 4
ROLES = ('listed', 'applicant')


class Headings(HTMLParser):
    """Bound the interpretation to visible page titles, never table text."""
    def __init__(self):
        super().__init__()
        self.titles = []
        self.table = False
        self.title = None

    def handle_starttag(self, tag, attrs):
        if tag == 'h1':
            self.title = []
        if tag == 'table':
            self.table = True

    def handle_endtag(self, tag):
        if tag == 'h1' and self.title is not None:
            self.titles.append(' '.join(' '.join(self.title).lower().split()))
            self.title = None

    def handle_data(self, data):
        if self.title is not None:
            self.title.append(data)


def classify(label, authority=None):
    if rotation.robots.EXCLUDE.search(label) or re.search(r'\b(?:modul[oi]|facsimile|come iscriversi|domanda di iscrizione)\b',label):
        return None
    if re.search(r'\.(?:pdf|docx?|xlsx?|ods|zip)(?:\b|$)', label):
        return None
    normal = re.sub(r'\bhanno richiesto (?:la |l[’\x27])?iscrizione\b', 'richiedenti', label)
    return capture_bindings.reviewed_label(authority, normal) or _population_label(normal)


def inspect(report, robot, store, private, *, verified_pages=None, unique_links=None):
    k = robot['authority_key']
    item = {'authority':k, 'pages':0, 'expected':len(robot['landing_pages']), 'links':{},
            'tables':{}, 'verified':{}, 'status':'incomplete_check'}
    start = rotation.transform._capture_timestamp_utc(report.get('checked_at'))
    if (report.get('authority_key') != k or report.get('status') not in ('baseline','changed','unchanged')
            or start is None or report.get('last_successful_check_at') != report['checked_at']):
        return item
    roles = defaultdict(set)
    single_links = []
    ambiguous = False
    for i, url in enumerate(robot['landing_pages'][:MAX_PAGES]):
        entry = rotation._entry(report,url,'landing',start)
        if not entry:
            # One explicit territorial redirect. The direct original must
            # independently pass the standard landing and archive checks.
            origin = report['resources'].get(url, {})
            direct = origin.get('resolved_url')
            if not (rotation.robots.vercelli_landing(k, url, direct)
                    and rotation.robots.allowed(direct, robot['allowed_hosts'])
                    and direct not in robot['landing_pages']
                    and len(origin.get('capture_ids', [])) == 1
                    and origin.get('role') == 'landing'
                    and origin.get('last_checked_at') == report['checked_at']
                    and origin.get('archived_sha256') == origin.get('sha256')):
                continue
            entry = rotation._entry(report, direct, 'landing', start)
            if (not entry or origin.get('sha256') != entry['state']['sha256']
                    or origin.get('byte_size') != entry['state']['byte_size']
                    or entry['state']['capture_id'] in origin.get('capture_ids', [])):
                continue
            url = direct
            item['direct_landing_verified'] = True
        raw, proof = rotation._verify(store,entry)
        private['page_'+str(i)] = proof
        item['pages'] += 1
        docs, _, _ = rotation.robots.discover_links(raw,url,robot['allowed_hosts'],k)
        anchors = _Anchors(url,docs)
        page = Headings()
        for parser in (anchors,page):
            parser.feed(raw.decode('utf-8'))
            parser.close()
        if anchors.current is not None:
            raise ValueError('Unclosed link')
        if page.table and len(page.titles) == 1:
            role = classify(page.titles[0])
            if role in ROLES:
                item['tables'].setdefault(role,[]).append(proof['sha256'])
        for target, labels in anchors.labels.items():
            if k in single_pdf_intake.PINS and target == single_pdf_intake.PINS[k][2]:
                single_links.extend((url, target, classify(label, k)) for label in labels)
            hints = {classify(label, k) for label in labels}
            if hints == {None} or not hints:
                continue
            if len(hints) != 1 or not hints.issubset(ROLES):
                ambiguous = True
                continue
            role = next(iter(hints))
            roles[role].add(target)
            if unique_links is not None and len(labels) == 1:
                unique_links[target] = role
        if verified_pages is not None:
            verified_pages[url] = docs
    item['links'] = {r:len(roles[r]) for r in ROLES}
    if item['pages'] != item['expected']:
        item['status'] = 'incomplete_page_evidence'
        return item
    if ambiguous or roles['listed'] & roles['applicant']:
        item['status'] = 'ambiguous'
        return item
    for role in ROLES:
        item['verified'][role] = []
        for i,url in enumerate(sorted(roles[role])[:MAX_FILES//2]):
            entry = rotation._entry(report,url,'candidate',start)
            if not entry or report['resources'][url].get('resolved_url') != url:
                continue
            original, proof = rotation._verify(store,entry)
            private[role+'_'+str(i)] = proof
            item['verified'][role].append(proof['sha256'])
            if (k in single_pdf_intake.PINS and len(roles[role]) == 1
                    and role == single_pdf_intake.PINS[k][0] and url == single_pdf_intake.PINS[k][2]):
                try:
                    item["single_pdf"] = single_pdf_intake.review(
                        report, single_links, original, proof, entry["state"])
                except Exception:
                    item["single_pdf"] = {"status": "unverified"}
    pair = [sha for group in item['verified'].values() for sha in group]
    if all(item['links'][r] == len(item['verified'][r]) == 1 for r in ROLES) and len(set(pair)) == 2:
        item['status'] = 'distinct_labelled_pair'
    elif any(item['links'].values()):
        item['status'] = 'partial_or_multiple'
    elif item['tables']:
        item['status'] = 'html_table_review'
    else:
        item['status'] = 'layout_review'
    return item


# Authorities with no verified applicant series. Only a single eligible document
# is examined per authority, independent of the population classifier above.
SINGLE = {"isernia", "livorno", "massa-carrara", "nuoro", "pavia"}
SPECIAL = {
    # Monza also links an unrelated user manual. Rimini has ten section copies.
    "monza-e-della-brianza": "6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090",
    "rimini": "f87ace18361a4e2b00565eb6fb0c36c4928c5f6fa115ea5706c09f0db33bf2b8",
    # The PDF linked on the December landing is distinct from the November control.
    "vercelli": "33862dbee87e6855998f05520cfe268b46661dc1144e6971ae11872a23898e43",
}


def inspect_sections(robot, report, store, proof, verified_pages):
    from urllib.parse import urlsplit
    from white_list_archive.acquisition import replacement_evidence as reader

    key = robot["authority_key"]
    if ((key not in SINGLE and key not in SPECIAL) or report["authority_key"] != key
            or report["status"] not in ("baseline", "changed", "unchanged")
            or report["checked_at"] != report["last_successful_check_at"]
            or not verified_pages or len(verified_pages) != len(robot["landing_pages"])):
        return {"status": "incomplete_check"}
    start = rotation.transform._capture_timestamp_utc(report["checked_at"])
    if start is None:
        return {"status": "incomplete_check"}
    urls = {u for u in set().union(*verified_pages.values()) if urlsplit(u).path.lower().endswith(".pdf")}
    if key in SPECIAL:
        urls = {u for u in urls if report["resources"].get(u, {}).get("sha256") == SPECIAL[key]}
    if len(urls) != 1:
        return {"status": "review_document_links"}
    url, = urls
    meta = report["resources"][url]
    entry = rotation._entry(report, url, "candidate", start)
    if (not entry or not rotation.robots.allowed(url, robot["allowed_hosts"])
            or meta.get("resolved_url") != url or url not in report["discovered_documents"]
            or url not in report["captured_urls"] or not 0 < entry["state"]["byte_size"] <= reader.MAX_BYTES
            or any(str(x.get("content_type", "")).split(";")[0].strip().lower() != "application/pdf"
                   for x in (entry["state"], meta))
            or entry["state"]["sha256"] != meta["sha256"]):
        return {"status": "check_original"}
    raw, receipt = rotation._verify(store, entry)
    proof["section_document"] = receipt
    # Preserve the verified receipt even if the bounded text reader cannot finish.
    try:
        signals = reader.section_profile(raw)
    except Exception:
        return {"status": "unverified", "stage": "section_reader", "original": receipt["sha256"]}
    return {"status": "diagnostic_only", "original": receipt["sha256"],
            "historical_control": False, "page_signals": signals}


def census(state, store, ledger, selector, catalog, revision, *, root=Path(".")):
    gaps = rotation._scope(ledger, selector, catalog)
    scoped = capture_bindings.enrol(catalog, root)
    robots = {r['authority_key']:r for r in scoped['robots']}
    if (set(state['robots']) != set(robots) or state['schema_version'] != 1
            or not re.fullmatch('[a-f0-9]{40}',revision)):
        raise ValueError('Missing territorial evidence')
    national = root/'data/publication/multi_prefecture_pilot.json'
    config = json.loads(national.read_bytes()) if national.is_file() else None

    def prepare(key):
        proof = {}
        robot, report = robots[key], state['robots'][key]
        # A later failure reading a labelled attachment cannot invalidate
        # independently verified landing pages or the other linked workbooks.
        verified_pages, unique_links = {}, {}
        try:
            item = inspect(report, robot, store, proof, verified_pages=verified_pages,
                           unique_links=unique_links)
        except Exception:
            item = {'authority':key,'status':'archive_or_page_unverified'}
        try:
            item['intake'] = intake_evidence.readback(robot, report, store, proof, measure=True)
            action, packet = first_delivery.route(item, robot, revision, selector, config)
            if packet:
                proof['first_delivery'] = packet
            if action['next_action'] == 'review_changed_inputs':
                fingerprint = changed_pins.review(item, robot, report, unique_links, revision, first_delivery.digest)
                if fingerprint:
                    action['pin_review_sha256'] = fingerprint
            item['delivery'] = action
        except Exception:
            item.setdefault('intake', {'status':'readback_unverified'})
            item['delivery'] = {'next_action':'routing_unverified'}
        if key in SINGLE or key in SPECIAL:
            try:
                item["sections"] = inspect_sections(robot, report, store, proof, verified_pages)
            except Exception:
                item["sections"] = {"status": "unverified"}
        if key in worksheet_titles.ORIGINALS:
            try:
                if not verified_pages or len(verified_pages) != len(robot['landing_pages']):
                    item['workbooks'] = {'status':'unverified', 'stage':'landing'}
                else:
                    item['workbooks'] = worksheet_titles.inspect_titles(
                        robot, report, store, proof, linked_documents=set().union(*verified_pages.values()))
            except Exception:
                item['workbooks'] = {'status':'unverified'}
        if key in {"mantova", "terni"}:
            try:
                from white_list_archive.acquisition.worksheet_labels import inspect_labels
                item["worksheet_labels"] = inspect_labels(robot, report, store, proof, verified_pages)
            except Exception:
                item["worksheet_labels"] = {"status": "unverified"}
        return key, proof, item

    # No writes or shared mutable ledgers in workers. Retain the deterministic order.
    proofs, results = {}, []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for key, proof, item in pool.map(prepare, gaps):
            proofs[key] = proof
            results.append(item)
    physical = [row['intake']['physical'] for row in results if 'physical' in row['intake']]
    workbooks = [r['workbooks'] for r in results if 'workbooks' in r]
    files = [source for w in workbooks for source in w.get('originals', {}).values()]
    actions = Counter(r['delivery']['next_action'] for r in results)
    return proofs, dict(scope='coverage_census',revision=revision,roster=len(robots),gaps=len(gaps),
                        selector=selector['release_tag'], next_actions=dict(actions),
                        private_packets=sum('first_delivery' in proof for proof in proofs.values()),
                        pairs_profiled=sum(x['state'] == 'diagnostic_only' for x in physical),
                        partial_profiles=sum(x['state'] == 'partial' for x in physical),
                        unresolved_profiles=sum(x['state'] in ('unverified', 'no_reader') for x in physical),
                        workbook_checks=len(workbooks),
                        workbook_grid_errors=dict(Counter(f['grid_error'] for f in files if 'grid_error' in f)),
                        workbook_sparse_diagnostics=sum('sparse_grids' in f for f in files),
                        workbook_checks_unverified=sum(w['status'] != 'diagnostic_only' for w in workbooks),
                        pairs_read_back=sum(x['intake']['status'] == 'receipts_verified' for x in results),
                        results=results,approvals=0,publications=0)


def run():
    def read(path):
        return json.loads(Path(path).read_bytes())
    if os.environ.get('GITHUB_EVENT_NAME') == 'workflow_run':
        revision = os.environ['ROBOT_STATE_REVISION']
    else:
        revision = subprocess.check_output(['git','rev-parse','refs/remotes/origin/robot-state'],text=True).strip()
    state = frozen_state(revision)
    cfg = StoreConfig.from_env()
    store = EvidenceStore(client_for(cfg),cfg)
    proofs, result = census(state, store, read('data/monitoring/national_coverage.json'),
                            read('data/publication/public_snapshot.json'),
                            read('data/source_registry/prefecture_robots.json'), revision)
    # Keep the evidence history independent from publication decisions.
    try:
        from observation_history import run as retain_history
        from white_list_archive.publishing.presences import exports
        result["observation_history"] = retain_history(
            store, state, revision, read('data/publication/public_snapshot.json'),
            json.loads(exports(Path('data/publication'))['presenze.json']))
    except Exception:
        result["observation_history"] = {"unverified": True}
    # Keep the refresh review independent of the territorial census.
    try:
        from refresh_queue import inspect_refresh
        proofs['selected_refresh'], result['selected_refresh'] = inspect_refresh(
            read('data/monitoring/national_coverage.json'), state, store)
    except Exception:
        result['selected_refresh'] = dict(state='unverified', approvals=0, publications=0)
    # Verify the active links even if the old attachments still return the same bytes.
    try:
        from refresh_queue import replacements
        proofs['replacements'], result['replacements'] = replacements(
            read('data/publication/multi_prefecture_pilot.json')['sources'],
            result['selected_refresh'], read('data/source_registry/prefecture_robots.json'),
            state, store, classify)
    except Exception:
        result['replacements'] = dict(state='unverified', approvals=0, publications=0)
    # Exact pinned replacements and role-specific hubs retain their deeper review.
    try:
        from successor_review import inspect as inspect_successors
        proofs['successors'], result['successors'] = inspect_successors(
            read('data/monitoring/national_coverage.json'), state, store)
    except Exception:
        result['successors'] = dict(state='unverified', approvals=0, publications=0)
    # Inspect documented decisions every sweep, independently of SQL or live acquisition.
    try:
        from white_list_archive.acquisition.reuse_queue import inspect_queue
        result['reuse_queue'] = inspect_queue()
    except Exception:
        result['reuse_queue'] = dict(state='unverified', approvals=0, publications=0)
    rotation.transform.persist_operational_report(store, {'summary':result, 'proofs':proofs})
    # No trial may start from a failed report or unverified packet.
    return result, [p['first_delivery']['request'] for p in proofs.values()
                    if 'request' in p.get('first_delivery', {})]


def trusted(env):
    if env.get('GITHUB_REF') != 'refs/heads/main':
        return False
    if env.get('GITHUB_EVENT_NAME') == 'workflow_run':
        return (env.get('GITHUB_JOB') == 'transform' and
                bool(re.fullmatch('[a-f0-9]{40}', env.get('ROBOT_STATE_REVISION',''))))
    return env.get('GITHUB_EVENT_NAME') in ('push', 'workflow_dispatch')


if __name__ == '__main__':
    if not trusted(os.environ):
        raise SystemExit('Protected main only')
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull,'w') as stream,redirect_stdout(stream),redirect_stderr(stream):
            summary, requests = run()
    except Exception:
        raise SystemExit('Protected census unavailable') from None
    from white_list_archive.publishing.presences import PARTIAL
    from white_list_archive.publishing.observations import OBSERVATIONS
    partial = set(OBSERVATIONS) | {stem.split('-2026-')[0] for stem in PARTIAL}
    gaps = summary.pop('results')
    outstanding = [row for row in gaps if row['authority'] not in partial]
    print(json.dumps(dict(first_edition_queue={
        'absent': sorted(row['authority'] for row in outstanding),
        'partial_review': sorted(row['authority'] for row in gaps if row['authority'] in partial),
        'actions': dict(Counter(row['delivery']['next_action'] for row in outstanding)),
        'publications': 0}), sort_keys=True))
    for row in gaps:
        print(json.dumps({'coverage_result':row},sort_keys=True))
    print(json.dumps(dict(summary, report_verified=True),sort_keys=True), flush=True)
    from stage_reviewed_national_candidate import run_private_trials
    for request in requests:
        try:
            action = first_delivery.rehearse(request, run_private_trials)
        except Exception:
            action = 'national_replay_blocked'
        print(json.dumps(dict(provisional_trial=first_delivery.digest(request),
                              next_action=action, publications=0, approvals=0),sort_keys=True))
    if summary['next_actions'].get('routing_unverified'):
        raise SystemExit('One or more delivery routes could not be verified')
