"""Reconcile every gap against one immutable sweep. No live traffic or SQL."""
from __future__ import annotations

from collections import defaultdict
from contextlib import redirect_stdout, redirect_stderr
from html.parser import HTMLParser
import json
import logging
import os
from pathlib import Path
import re
import subprocess

from white_list_archive.acquisition import capture_bindings, intake_evidence, worksheet_titles
from white_list_archive.acquisition import rotating_coverage as rotation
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


def classify(label):
    if rotation.robots.EXCLUDE.search(label) or re.search(r'\b(?:modul[oi]|facsimile|come iscriversi|domanda di iscrizione)\b',label):
        return None
    if re.search(r'\.(?:pdf|docx?|xlsx?|ods|zip)(?:\b|$)', label):
        return None
    normal = re.sub(r'\bhanno richiesto (?:la |l[’\x27])?iscrizione\b', 'richiedenti', label)
    return _population_label(normal)


def inspect(report, robot, store, private):
    k = robot['authority_key']
    item = {'authority':k, 'pages':0, 'expected':len(robot['landing_pages']), 'links':{},
            'tables':{}, 'verified':{}, 'status':'incomplete_check'}
    start = rotation.transform._capture_timestamp_utc(report.get('checked_at'))
    if (report.get('authority_key') != k or report.get('status') not in ('baseline','changed','unchanged')
            or start is None or report.get('last_successful_check_at') != report['checked_at']):
        return item
    roles = defaultdict(set)
    ambiguous = False
    for i, url in enumerate(robot['landing_pages'][:MAX_PAGES]):
        entry = rotation._entry(report,url,'landing',start)
        if not entry:
            continue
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
            hints = {classify(label) for label in labels}
            if hints == {None} or not hints:
                continue
            if len(hints) != 1 or not hints.issubset(ROLES):
                ambiguous = True
                continue
            roles[next(iter(hints))].add(target)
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
            _, proof = rotation._verify(store,entry)
            private[role+'_'+str(i)] = proof
            item['verified'][role].append(proof['sha256'])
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


def census(state, store, ledger, selector, catalog, revision, *, root=Path(".")):
    gaps = rotation._scope(ledger, selector, catalog)
    scoped = capture_bindings.enrol(catalog, root)
    robots = {r['authority_key']:r for r in scoped['robots']}
    if (set(state['robots']) != set(robots) or state['schema_version'] != 1
            or not re.fullmatch('[a-f0-9]{40}',revision)):
        raise ValueError('Missing territorial evidence')
    proofs, results = {}, []
    for key in gaps:
        proofs[key] = {}
        try:
            item = inspect(state['robots'][key], robots[key], store, proofs[key])
        except Exception:
            item = {'authority':key,'status':'archive_or_page_unverified'}
        item['intake'] = intake_evidence.readback(robots[key], state['robots'][key], store, proofs[key], measure=True)
        if key in worksheet_titles.ORIGINALS:
            item['workbooks'] = worksheet_titles.inspect_titles(robots[key], state['robots'][key], store, proofs[key])
        results.append(item)
    physical = [row['intake']['physical'] for row in results if 'physical' in row['intake']]
    workbooks = [r['workbooks'] for r in results if 'workbooks' in r]
    return proofs, dict(scope='coverage_census',revision=revision,roster=len(robots),gaps=len(gaps),
                        pairs_profiled=sum(x['state'] == 'diagnostic_only' for x in physical),
                        partial_profiles=sum(x['state'] == 'partial' for x in physical),
                        unresolved_profiles=sum(x['state'] in ('unverified', 'no_reader') for x in physical),
                        workbook_checks=len(workbooks),
                        workbook_checks_unverified=sum(w['status'] != 'diagnostic_only' for w in workbooks),
                        pairs_read_back=sum(x['intake']['status'] == 'receipts_verified' for x in results),
                        results=results,approvals=0,publications=0)


def run():
    def read(path):
        return json.loads(Path(path).read_bytes())
    revision = subprocess.check_output(['git','rev-parse','refs/remotes/origin/robot-state'],text=True).strip()
    state = frozen_state(revision)
    cfg = StoreConfig.from_env()
    store = EvidenceStore(client_for(cfg),cfg)
    proofs, result = census(state, store, read('data/monitoring/national_coverage.json'),
                            read('data/publication/public_snapshot.json'),
                            read('data/source_registry/prefecture_robots.json'), revision)
    # Keep the refresh review independent of the territorial census.
    try:
        from refresh_queue import inspect_refresh
        proofs['selected_refresh'], result['selected_refresh'] = inspect_refresh(
            read('data/monitoring/national_coverage.json'), state, store)
    except Exception:
        result['selected_refresh'] = dict(state='unverified', approvals=0, publications=0)
    rotation.transform.persist_operational_report(store, {'summary':result, 'proofs':proofs})
    return result


if __name__ == '__main__':
    if os.environ.get('GITHUB_REF') != 'refs/heads/main' or os.environ.get('GITHUB_EVENT_NAME') not in ('push','workflow_dispatch'):
        raise SystemExit('Protected main only')
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull,'w') as stream,redirect_stdout(stream),redirect_stderr(stream):
            summary = run()
    except Exception:
        raise SystemExit('Protected census unavailable') from None
    for row in summary.pop('results'):
        print(json.dumps({'coverage_result':row},sort_keys=True))
    print(json.dumps(dict(summary, report_verified=True),sort_keys=True))
