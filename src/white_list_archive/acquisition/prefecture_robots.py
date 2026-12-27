"""One independently runnable robot per authority; shared discovery and capture engine.

Checks compare bytes/links, not administrative editions. New observations are
quarantined until the existing source/parser/publication review has accepted them.
Only safe acquisition metadata belongs in the public robot-state branch.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import csv
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from http.client import IncompleteRead
from urllib.parse import parse_qs, urldefrag, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from white_list_archive.acquisition import capture_bindings
from white_list_archive.acquisition.dec03_landing_review import _population_label
from white_list_archive.acquisition.archive_first import archive_payload

ROOT = Path(__file__).resolve().parents[3]
CATALOG = Path('data/source_registry/prefecture_robots.json')
USER_AGENT = 'WhiteListResearchRobot/1.0 (+https://github.com/colazeta/italian-anti-mafia-whitelist)'
# Finite ODS routes independently observed in the two pinned Oristano pages.
# Acquisition only: no generic ODS parser, binding or date inference.
DOCUMENT = re.compile(
    r'\.(pdf|xlsx?|docx?|csv|zip)(?:$|\?)|/allegato\.aspx?(?:$|\?)'
    r'|^https://prefettura\.interno\.gov\.it/sites/default/files/69/'
    r'(?:2026-11/iscritti_white_list_al-24\.11\.2026_0'
    r'|2026-12/richiedenti_iscrizione_alle_white-list_al-30\.11\.2026)\.ods$',
    re.I,
)
RELEVANT = re.compile(r'white[ _-]*list|elenc|iscritt|richied|istanze|imprese|sezion|aggiornat', re.I)
EXCLUDE = re.compile(r'modulistica|modello|fac.?simile|informativa|privacy|autocertific|istruzioni', re.I)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def generate_catalog(root=Path('.')):
    def csv_rows(name):
        with (root / 'data/source_registry' / name).open() as f:
            return list(csv.DictReader(f))
    authorities = csv_rows('territorial_authorities.csv')
    verified = csv_rows('verified_primary_pages.csv')
    series = csv_rows('source_series_inventory.csv')
    ledger = {x['authority_key']: x for x in json.loads((root/'data/monitoring/national_coverage.json').read_text())['prefectures']}
    publication = json.loads((root/'data/publication/multi_prefecture_pilot.json').read_text())['sources']
    # Candidate official-page hints can improve bounded discovery without
    # assigning any source population, parser, date or approval.
    hints = csv_rows('unreviewed_official_pages.csv')
    hinted_by_authority = {}
    authority_keys = {a['authority_key'] for a in authorities}
    selected_keys = {s['authority_key'] for s in publication}
    seen_hints = set()
    for hint in hints:
        key, url = hint['authority_key'], hint['page_url']
        if (key not in authority_keys or key in selected_keys
                or hint['evidence_state'] != 'indexed_official_page_unverified_bytes'
                or not re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}', hint['observed_on'])
                or (key, url) in seen_hints):
            raise ValueError('Invalid unreviewed official page hint')
        # The official baseline determines the territorial slug; never crawl
        # another Prefecture merely because it shares the ministry's host.
        base = urlsplit(ledger[key]['official_landing_page'])
        candidate = urlsplit(url)
        prefix = re.match(r'^/it/prefetture/[^/]+/', base.path)
        if (not prefix or not allowed(url, ['prefettura.interno.gov.it'])
                or candidate.path == base.path
                or not candidate.path.startswith(prefix.group(0))
                or candidate.query or candidate.fragment):
            raise ValueError('Unreviewed page hint outside territorial official origin')
        seen_hints.add((key, url))
        hinted_by_authority.setdefault(key, set()).add(url)
    robots = []
    for authority in authorities:
        key = authority['authority_key']
        # Distinct shards. Keep the existing depth, host list and request spacing.
        limit, seconds = {'campobasso': (112, 420), 'cosenza': (264, 960)}.get(key, (60, 150))
        approved = [x for x in publication if x['authority_key'] == key]
        pages = {ledger[key]['official_landing_page']}
        pages.update(x['landing_url'] for x in verified if x['authority_key'] == key)
        pages.update(x['series_url'] for x in series if x['authority_key'] == key)
        pages.update(hinted_by_authority.get(key, set()))
        pages.update(x['source_page_url'] for x in approved)
        resources = []
        for source in approved:
            parts = source.get('resources') or {'main': source}
            for part, item in parts.items():
                resources.append({'source_key': source['source_key'], 'part': part,
                    'population_scope': source['population_scope'], 'parser': source['parser'],
                    'url': item['resource_url'], 'approved_sha256': item['sha256']})
        robots.append({'authority_key': key, 'name': authority['jurisdiction_name'],
            'region': authority['region'], 'landing_pages': sorted(pages),
            'allowed_hosts': sorted({urlsplit(u).hostname for u in pages | {x['url'] for x in resources}}),
            'sources': resources, 'population_mapping_reviewed': bool(approved),
            'discovery_source': 'data/monitoring/national_coverage.json',
            'max_depth': 2, 'max_requests': limit,
            'time_budget_seconds': seconds})
    return {'schema_version': 1, 'robots': robots}


def validate_catalog(catalog, authorities):
    robots = catalog['robots']
    keys = [r['authority_key'] for r in robots]
    if catalog['schema_version'] != 1 or len(keys) != len(set(keys)) or set(keys) != set(authorities):
        raise ValueError('Every canonical authority must have exactly one robot')
    for robot in robots:
        if 'capture_bindings' in robot:
            raise ValueError('Acquisition pins must come from the separate review registry')
        if not robot['landing_pages'] or not re.fullmatch('[a-z0-9-]+', robot['authority_key']):
            raise ValueError('Robot needs a safe identity and a recorded landing page')
        for url in robot['landing_pages'] + [s['url'] for s in robot['sources']]:
            if not allowed(url, robot['allowed_hosts']):
                raise ValueError('Robot URL outside the configured HTTPS origins')


def allowed(url, hosts):
    p = urlsplit(url)
    return p.scheme == 'https' and p.hostname in hosts and not p.username and not p.password and p.port in (None, 443)


class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []; self.current = None
    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.current = [dict(attrs).get('href', ''), '']
    def handle_data(self, value):
        if self.current is not None:
            self.current[1] += value
    def handle_endtag(self, tag):
        if tag == 'a' and self.current is not None:
            self.links.append(self.current); self.current = None


_ORISTANO_ROLE_PAGES = {
    'https://prefettura.interno.gov.it/it/prefetture/oristano/white-list-elenco-imprese-iscritte': 'listed',
    'https://prefettura.interno.gov.it/it/prefetture/oristano/white-list-elenco-imprese-richiedenti-iscrizione': 'applicant',
}
_ORISTANO_ODS_PATH = re.compile(
    r'/sites/default/files/69/20[0-9]{2}-(?:0[1-9]|1[0-2])/[A-Za-z0-9][A-Za-z0-9_.-]*\.ods', re.I)


def oristano_role_document(links, page_url, hosts, authority_key):
    """Bound a successor to its exact official role-specific landing.

    The December archive review (#509) established a separate human-readable
    ODS link on each of these pages. An arbitrary ODS suffix, filename role or
    cross-authority path is not a discovery rule. No population binding follows.
    """
    expected = _ORISTANO_ROLE_PAGES.get(page_url)
    if authority_key != 'oristano' or not expected or not allowed(page_url, hosts):
        return None
    candidates = set()
    for href, text in links:
        url = urljoin(page_url, href)
        p = urlsplit(url)
        if (p.netloc != 'prefettura.interno.gov.it'
                or not p.path.startswith('/sites/default/files/69/')
                or not p.path.lower().endswith('.ods')):
            continue
        if (not allowed(url, hosts) or p.query or p.fragment
                or not _ORISTANO_ODS_PATH.fullmatch(p.path)):
            return None
        label = ' '.join(text.casefold().split())
        role = _population_label(label)
        if (EXCLUDE.search(label) or re.search(r'\.(?:pdf|xlsx?|docx?|ods)\s*$', label)
                or role != expected):
            return None
        candidates.add(url)
    return next(iter(candidates)) if len(candidates) == 1 else None


# The shared ministry menu exposes unrelated "elenco" pages on multiple
# prefectures. Never delete existing evidence or override a configured source.
_VEHICLE_REGISTER = re.compile(
    r"/it/prefetture/[a-z0-9-]+/(?:elenco-dei-veicoli-sottoposti-fermo-o-sequestro-amministrativo"
    r"|elenco-veicoli-sottoposti-sequestrofermo-affidati-custodeacquirente)/?"
)
_VERCELLI = "https://prefettura.interno.gov.it/it/prefetture/vercelli/evidenza/"
_VERCELLI_NEWS = re.compile(
    re.escape(_VERCELLI) + r"aggiornamento-wl-[0-9]{1,2}-"
    r"(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)"
    r"-20[0-9]{2}"
)


def _vehicle_register(url):
    parsed = urlsplit(url)
    return (parsed.hostname == "prefettura.interno.gov.it"
            and _VEHICLE_REGISTER.fullmatch(parsed.path) is not None)


def vercelli_landing(authority, page, destination):
    """Recognise only this institutional redirect, without dating any attachment."""
    return (authority == "vercelli" and page == _VERCELLI + "white-list"
            and isinstance(destination, str) and _VERCELLI_NEWS.fullmatch(destination) is not None)


# The indexed Vercelli landing of 15 December uses abbreviated W.L.
# labels, including a typo in the latest one. These are discovery hints,
# not a population or date assertion. Only follow links actually present
# on the authority's recognised landing and in its attachment directory.
_VERCELLI_SHORT_LABELS = {
    'agigiornamento w.l. al 15 dicembre 2026',
    'aggiornamento w.l. al 25 novembre 2026',
    'aggiornamento w.l. al 23/11/26',
    'aggiornamento w.l. 18.11.2026',
}


def vercelli_document(url, label, page_url, hosts, authority_key):
    if (authority_key != 'vercelli' or not allowed(page_url, hosts)
            or not (page_url == _VERCELLI + 'white-list'
                    or _VERCELLI_NEWS.fullmatch(page_url))):
        return False
    return (allowed(url, hosts)
            and ' '.join(label.casefold().split()) in _VERCELLI_SHORT_LABELS
            and re.fullmatch(
                r'https://prefettura\.interno\.gov\.it/sites/default/files/15/'
                r'2026-(?:11|12)/[A-Za-z0-9][A-Za-z0-9_.-]*\.pdf', url) is not None)


# The two Vibo attachments have official labels without the generic White List
# vocabulary. Limit this discovery exception to links on the corresponding
# institutional pages and the authority's observed attachment directory.
_VIBO_PAGES = {
    'https://prefettura.interno.gov.it/it/prefetture/vibo-valentia/elenco-aziende-richiedenti-liscrizione-white-list':
        'aziende_che_hanno_fatto_richiesta_di_iscrizione',
    'https://prefettura.interno.gov.it/it/prefetture/vibo-valentia/stampa-generica-white-list':
        'stampa_generica',
}


def vibo_document(url, page_url, hosts, authority_key):
    """Recognise discovery candidates only; never bind populations or dates."""
    stem = _VIBO_PAGES.get(page_url)
    if authority_key != 'vibo-valentia' or not stem or not allowed(page_url, hosts):
        return False
    return (allowed(url, hosts) and re.fullmatch(
        r'https://prefettura\.interno\.gov\.it/sites/default/files/17/'
        r'20[0-9]{2}-(?:0[1-9]|1[0-2])/' + re.escape(stem)
        + r'_20[0-9]{2}-[0-9]{2}-[0-9]{2}\.pdf', url) is not None)


def mantova_document(url, label, page_url, hosts, authority_key):
    """Only discover an actual link. Neither date nor population is assigned."""
    if (authority_key != 'mantova' or page_url !=
            'https://prefettura.interno.gov.it/it/prefetture/mantova/evidenza/white-list'
            or not allowed(page_url, hosts)):
        return False
    return (re.fullmatch(r'wl[ _-]+mn[ _-]+agg\.? [0-9]{1,2} [a-z]+ 20[0-9]{2}',
                         ' '.join(label.casefold().split())) is not None
            and re.fullmatch(
                r'https://prefettura\.interno\.gov\.it/sites/default/files/53/'
                r'20[0-9]{2}-(?:0[1-9]|1[0-2])/wl[-_]mn[-_]agg[-_.a-z0-9]+\.xlsx',
                url, re.I) is not None)


def discover_links(data, page_url, hosts, authority_key=None):
    parser = Links(); parser.feed(data.decode('utf-8', errors='replace'))
    documents, pages, external = set(), set(), set()
    successor = oristano_role_document(parser.links, page_url, hosts, authority_key)
    for href, label in parser.links:
        url = urldefrag(urljoin(page_url, href))[0]
        text = label + ' ' + urlsplit(url).path
        if (_vehicle_register(url) or EXCLUDE.search(text)
                or (url != successor and not RELEVANT.search(text)
                    and not mantova_document(url, label, page_url, hosts, authority_key)
                    and not vibo_document(url, page_url, hosts, authority_key)
                    and not vercelli_document(url, label, page_url, hosts, authority_key))):
            continue
        if not allowed(url, hosts):
            if urlsplit(url).scheme in ('http', 'https'):
                external.add(url)
        elif DOCUMENT.search(url) or url == successor:
            documents.add(url)
        elif url != page_url:
            # The Ministry shares an origin across all authorities. Do not let
            # its national menu make one robot crawl another Prefecture.
            local = re.match(r'(/it/prefetture/[^/]+/)', urlsplit(page_url).path)
            local = local or re.match(r'(.*/white[ _-]*list/)', urlsplit(page_url).path, re.I)
            if local and not urlsplit(url).path.lower().startswith(local.group(1).lower()):
                continue
            pages.add(url)
    return sorted(documents), sorted(pages), sorted(external)


class ReviewedRedirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl, self.hosts) and not published_sheet_redirect(req.full_url, newurl, self.hosts):
            raise ValueError('Redirect outside configured HTTPS origins; review required')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def published_sheet_redirect(source, destination, hosts):
    """Allow the observed Google Sheets CSV export hop, not arbitrary Google URLs.

    Lodi's reviewed CSV publications return 307 to rotating doc-*-sheets hosts.
    This rule applies only to a configured docs.google.com publication export
    and its HTTPS /pub/ download; discovery still uses the exact origin list.
    """
    old, new = urlsplit(source), urlsplit(destination)
    return bool(allowed(source, hosts) and old.hostname == 'docs.google.com'
                and re.fullmatch(r'/spreadsheets/d/e/[A-Za-z0-9_-]+/pub', old.path)
                and parse_qs(old.query).get('output') == ['csv']
                and re.fullmatch(r'doc-[a-z0-9-]+-sheets\.googleusercontent\.com', new.hostname or '')
                and allowed(destination, [new.hostname]) and new.path.startswith('/pub/'))


def fetch_url(url, previous, hosts, force=False):
    if not allowed(url, hosts):
        raise ValueError('URL outside configured HTTPS origins')
    headers = {'User-Agent': USER_AGENT, 'Accept': '*/*'}
    if previous.get('sha256') and not force:
        if previous.get('etag'):
            headers['If-None-Match'] = previous['etag']
        elif previous.get('last_modified'):
            headers['If-Modified-Since'] = previous['last_modified']
    opener = build_opener(ReviewedRedirect(hosts))
    for attempt in range(2):
        try:
            with opener.open(Request(url, headers=headers), timeout=20) as response:
                body = response.read(32 * 1024 * 1024 + 1)
                if not body or len(body) > 32 * 1024 * 1024:
                    raise ValueError('Empty resource or 32 MiB limit exceeded')
                return {'status': response.status, 'body': body, 'resolved_url': response.geturl(),
                    'content_type': response.headers.get('Content-Type', 'application/octet-stream'),
                    'etag': response.headers.get('ETag'), 'last_modified': response.headers.get('Last-Modified')}
        except HTTPError as error:
            if error.code == 304:
                return {'status': 304}
            if attempt or error.code not in (408, 429, 500, 502, 503, 504):
                raise
            delay = (error.headers or {}).get('Retry-After', '2')
            # Leave HTTP dates and longer waits to the next scheduled cycle.
            if not re.fullmatch(r'[0-9]{1,2}', delay) or int(delay) > 10:
                raise
            error.close()
            time.sleep(max(2, int(delay)))
        except (URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            reason = error.reason if isinstance(error, URLError) else error
            if attempt or not isinstance(reason, (TimeoutError, ConnectionError, IncompleteRead)):
                raise
            time.sleep(2)


def _capture_history(robot, old):
    """Retain every known immutable capture identity for one resource.

    Older robot-state snapshots predate append-only capture history and retain only
    the capture ids from the most recent archived payload. Preserve those identities
    explicitly without inventing acquisition timestamps or other provenance that the
    historical state did not record.
    """
    history = old.get('capture_history')
    if history is not None:
        if not isinstance(history, list):
            raise ValueError('capture_history must be a list')
        return deepcopy(history)

    capture_ids = old.get('capture_ids', [])
    if not capture_ids:
        return []
    source_keys = old.get('source_keys') or [robot['authority_key'] + '-robot-discovery']
    exact_key_alignment = len(source_keys) == len(capture_ids)
    return [{
        'capture_id': capture_id,
        'source_key': source_keys[index] if exact_key_alignment else None,
        'sha256': old.get('archived_sha256'),
        'byte_size': None,
        'content_type': None,
        'captured_at': None,
        'reference_date': None,
        'http_status': None,
    } for index, capture_id in enumerate(capture_ids)]


def pistoia_pdf_check(robot, resources, captured, at, errors, pending):
    """Report the selected PDFs independently. Never suppress the HTML failures."""
    if robot['authority_key'] != 'pistoia':
        return None
    hub = 'https://prefettura.interno.gov.it/it/prefetture/pistoia/evidenza/white-list'
    def archived(url):
        item = resources.get(url, {})
        return bool(url in captured and item.get('last_checked_at') == at
                    and item.get('resolved_url') == url and item.get('sha256')
                    and item.get('sha256') == item.get('archived_sha256')
                    and any(e.get('http_status') == 200 and e.get('sha256') == item['sha256']
                            and e.get('capture_id') in item.get('capture_ids', [])
                            for e in item.get('capture_history', [])))
    selected = robot['sources']
    verified = [s['population_scope'] for s in selected if archived(s['url'])
                and resources[s['url']]['sha256'] == s['approved_sha256']]
    return dict(hub_archived=archived(hub), verified_selected_roles=sorted(verified),
                selected_pair_verified=(len(selected) == 2 and len({s['url'] for s in selected}) == 2
                                        and sorted(verified) == ['applicant', 'listed']),
                html_forbidden=sum(e.get('http_status') == 403 and e['url'] in robot['landing_pages']
                                   and e['url'] != hub for e in errors),
                pending=len(pending))


def run_robot(robot, previous=None, *, mode='capture', store=None, work_dir=Path('/tmp/white-list-robots'),
              fetch=fetch_url, force=False, pause=0.4, clock=time.monotonic):
    if mode not in ('check', 'capture') or store is None:
        raise ValueError('Every robot acquisition requires the designated evidence store')
    # Explicit compatibility migration: the old "check" spelling remains accepted,
    # but is no longer a path that downloads and then discards source evidence.
    previous = previous or {}
    at = datetime.now(timezone.utc).isoformat()
    resources = deepcopy(previous.get('resources', {}))
    document_observations = deepcopy(previous.get('document_observations', {}))
    approved = {}
    for item in robot['sources']:
        approved.setdefault(item['url'], []).append(item)
    # A bounded scan can span several runs. Preserve its frontier and skip
    # documents already checked in this cycle, while rereading current sources.
    continuing = bool(previous.get('pending_urls'))
    cycle_started_at = (previous.get('cycle_started_at') or previous.get('checked_at') or at) if continuing else at
    pins = {row['url']: row for row in robot.get('capture_bindings', [])}
    linked, bound = set(), set()
    # Do not request extra URLs. Only prioritise reviewed documents that
    # current official pages actually expose in the normal discovery queue.
    current = set(robot['landing_pages']) | set(approved) | set(pins)
    def needs_visit(url):
        old = resources.get(url, {})
        return (url in current or not continuing or old.get('last_checked_at', '') < cycle_started_at
                or old.get('archived_sha256') != old.get('sha256'))

    queue = [(url, 0, 'landing') for url in robot['landing_pages']]
    queue.extend((url, 0, 'source') for url in sorted(approved))
    # pending_urls is retained for public consumers and older state files.
    frontier = {item['url']: item for item in previous.get('pending_queue', [])}
    for url in previous.get('pending_urls', []):
        if url not in current and _vehicle_register(url):
            continue
        item = frontier.get(url, {})
        queue.append((url, item.get('depth', robot['max_depth']),
                      item.get('role', 'candidate' if DOCUMENT.search(url) else 'landing')))
    seen, errors, changed, new, external, captures = set(), [], [], [], set(), []
    discovered = set(); start = clock()
    while queue and len(seen) < robot['max_requests'] and clock() - start < robot['time_budget_seconds']:
        # New/oldest observations first; reverse URL order favours dated recent
        # attachments without interpreting filenames as administrative dates.
        queue.sort(key=lambda item: item[0], reverse=True)
        queue.sort(key=lambda item: (
            0 if item[0] in robot['landing_pages'] else 1 if item[0] in approved or item[0] in pins else 2 if item[2] == 'landing' else 3,
            resources.get(item[0], {}).get('last_checked_at', '')))
        url, depth, role = queue.pop(0)
        if url in seen or not needs_visit(url):
            continue
        seen.add(url)
        if url in approved:
            role = 'source'
        old = resources.get(url, {})
        receipts = []
        stage = 'state_validation'
        try:
            history = _capture_history(robot, old)
            stage = 'acquisition'
            # Pages are read every time so a 304 never prevents link discovery.
            page = (role == 'landing' or url in robot['landing_pages'] or
                    old.get('content_type') in ('text/html', 'application/xhtml+xml'))
            temporal_capture = role in ('source', 'candidate')
            # A new capture needs exact bytes. Avoid a conditional request followed
            # by an unnecessary second request to the same official endpoint.
            response = fetch(url, old, robot['allowed_hosts'], force=force or page or temporal_capture)
            if response['status'] == 304:
                if not old.get('sha256'):
                    raise ValueError('304 without a preceding content identity')
                if temporal_capture or old.get('archived_sha256') != old['sha256']:
                    response = fetch(url, {}, robot['allowed_hosts'], force=True)
                else:
                    old['last_checked_at'] = at; resources[url] = old; continue
            body = response['body']; sha = digest(body)
            mime = response['content_type'].split(';')[0].lower()
            item = {'sha256': sha, 'byte_size': len(body), 'content_type': mime,
                'resolved_url': response['resolved_url'], 'etag': response.get('etag'),
                'last_modified': response.get('last_modified'), 'last_checked_at': at, 'role': role,
                'source_keys': sorted({s['source_key'] for s in approved.get(url, [])}),
                'archived_sha256': old.get('archived_sha256'), 'capture_ids': old.get('capture_ids', []),
                'capture_history': history}
            # Keep the existing discovery catalogue and temporal records
            # untouched. A matching pin gets a separate fresh receipt.
            if 'reviewed_capture_history' in old:
                item['reviewed_capture_history'] = list(old['reviewed_capture_history'])
            pin = pins.get(url)
            matched = capture_bindings.eligible(
                pin, previous, response, sha, linked, url in robot['landing_pages'])
            should_archive = matched or temporal_capture or item['archived_sha256'] != sha
            if should_archive:
                stage = 'archive'
                # Unbound discovery captures are explicitly quarantined, never bound
                # to an applicant/listed SourceSeries by a filename heuristic.
                capture_keys = item['source_keys'] or [robot['authority_key'] + '-robot-discovery']
                if matched:
                    capture_keys = [*capture_keys, pin['source_key']]
                for key in capture_keys:
                    result = archive_payload(data=body, source_key=key, resource_url=url,
                        reference_date=None, content_type=response['content_type'], store=store,
                        work_dir=work_dir, resolved_url=response['resolved_url'], http_status=response['status'],
                        etag=response.get('etag'), last_modified=response.get('last_modified'),
                        origin_type='official_current', authority_rank_code='primary_official',
                        resource_type_code='html' if mime in ('text/html', 'application/xhtml+xml') else 'other')
                    receipts.append(result.manifest['capture_id'])
                    event = {
                        'capture_id': result.manifest['capture_id'],
                        'source_key': result.manifest['source_key'],
                        'sha256': result.manifest['sha256'],
                        'byte_size': result.manifest['byte_size'],
                        'content_type': result.manifest['content_type'],
                        'captured_at': result.manifest['captured_at'],
                        'reference_date': result.manifest['reference_date'],
                        'http_status': result.manifest['http_status'],
                    }
                    if matched and key == pin['source_key']:
                        separate = item.setdefault('reviewed_capture_history', [])
                        separate.append(dict(event, checked_at=at, population_scope=pin['population_scope']))
                        resources[url] = {**old, 'capture_history': history, 'reviewed_capture_history': separate}
                        bound.add(url)
                    else:
                        history.append(event)
                        resources[url] = {**old, 'capture_history': history}
                    if url not in captures:
                        captures.append(url)
                    result.path.unlink(missing_ok=True)
                item['archived_sha256'] = sha
                item['capture_ids'] = receipts[:-1] if matched else receipts
            stage = 'response_validation'
            if (role == 'candidate' or DOCUMENT.search(url)) and mime in ('text/html', 'application/xhtml+xml'):
                raise ValueError('Document endpoint returned HTML; source access requires review')
            baseline = old.get('sha256') or next((s['approved_sha256'] for s in approved.get(url, [])), None)
            if baseline is None:
                new.append(url)
            elif sha != baseline:
                changed.append(url)
            resources[url] = item
            if mime in ('text/html', 'application/xhtml+xml'):
                stage = 'discovery'
                docs, pages, elsewhere = discover_links(
                    body, response['resolved_url'], robot['allowed_hosts'], robot['authority_key'])
                if pins and response['resolved_url'] == url and response['status'] == 200:
                    linked.update(capture_bindings.linked_documents(robot, body, url, docs))
                external.update(elsewhere); discovered.update(docs)
                # Link discovery is independent of document download and parsing.
                for document_url in docs:
                    observation = document_observations.setdefault(document_url,
                        {'first_seen_at': at, 'landing_page': response['resolved_url']})
                    observation['last_seen_at'] = at
                queue.extend((u, depth, 'candidate') for u in docs if u not in seen)
                if depth < robot['max_depth']:
                    # Record the canonical fetch unchanged. The dated hub must
                    # earn a separate, direct landing receipt within this budget.
                    destination = response['resolved_url']
                    if (url in robot['landing_pages'] and response['status'] == 200
                            and vercelli_landing(robot['authority_key'], url, destination)
                            and allowed(destination, robot['allowed_hosts'])):
                        current.add(destination)
                        queue.append((destination, depth + 1, 'landing'))
                    queue.extend((u, depth + 1, 'landing') for u in pages if u not in seen)
        except Exception as error:
            # Keep the previous valid resource state; never make a partial failure
            # erase the preceding byte identity or durable capture evidence.
            errors.append({'url': url, 'error': type(error).__name__,
                           'http_status': error.code if isinstance(error, HTTPError) else None,
                           'stage': stage, 'verified_capture_ids': list(receipts)})
        if pause:
            time.sleep(pause)
    frontier = {}
    for url, depth, role in queue:
        if url not in seen and needs_visit(url):
            if url not in frontier or depth < frontier[url]['depth']:
                frontier[url] = {'url': url, 'depth': depth, 'role': role}
    pending = sorted(frontier)
    status = 'partial' if errors or pending else 'changed' if changed else 'baseline' if not previous else 'unchanged'
    if previous and new and status == 'unchanged':
        status = 'changed'
    check = pistoia_pdf_check(robot, resources, captures, at, errors, pending)
    return {**({'selected_pdf_check': check} if check is not None else {}),
        'authority_key': robot['authority_key'], 'checked_at': at, 'status': status,
        'mode': 'capture', 'requested_mode': mode,
        'last_successful_check_at': at if status != 'partial' else previous.get('last_successful_check_at'),
        'requests': len(seen), 'changed_urls': changed, 'new_urls': new, 'captured_urls': captures,
        'document_observations': document_observations,
        'discovered_documents': sorted(discovered), 'external_links_for_review': sorted(external),
        'pending_urls': pending, 'pending_queue': [frontier[url] for url in pending],
        'cycle_started_at': cycle_started_at, 'errors': errors, 'resources': resources,
        'population_mapping_reviewed': (bool(pins) and bound == set(pins) and status != 'partial')
            if pins else robot['population_mapping_reviewed'],
        'publication_approved': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', type=Path, default=CATALOG)
    parser.add_argument('--generate-catalog', action='store_true')
    parser.add_argument('--authority', default='all')
    parser.add_argument('--shard', type=int, default=0)
    parser.add_argument('--shards', type=int, default=1)
    parser.add_argument('--mode', choices=('check', 'capture'), default='capture',
                        help='Both modes preserve evidence; check is a legacy alias for capture')
    parser.add_argument('--state', type=Path)
    parser.add_argument('--output', type=Path, default=Path('robot-report.json'))
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    if args.generate_catalog:
        data = generate_catalog(); args.catalog.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n'); return
    catalog = json.loads(args.catalog.read_text())
    with open('data/source_registry/territorial_authorities.csv') as handle:
        validate_catalog(catalog, [r['authority_key'] for r in csv.DictReader(handle)])
    catalog = capture_bindings.enrol(catalog)
    if args.shards < 1 or not 0 <= args.shard < args.shards:
        parser.error('invalid shard')
    robots = [r for i, r in enumerate(catalog['robots']) if (args.authority == 'all' or r['authority_key'] == args.authority) and i % args.shards == args.shard]
    if not robots:
        parser.error('unknown authority or empty shard')
    old = json.loads(args.state.read_text()) if args.state and args.state.exists() else {'robots': {}}
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    config = StoreConfig.from_env(); store = EvidenceStore(client_for(config), config)
    result = {'schema_version': 1, 'robots': {}}
    for robot in robots:
        report = run_robot(robot, old.get('robots', {}).get(robot['authority_key']), mode=args.mode, store=store, force=args.force)
        result['robots'][robot['authority_key']] = report
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
        if 'selected_pdf_check' in report:
            print('pistoia_pdf_check', json.dumps(report['selected_pdf_check'], sort_keys=True))
        if robot['authority_key'] == 'cosenza':
            print('cosenza_frontier', len(report['pending_urls']), 'pending', len(report['errors']), 'errors')
        print(robot['authority_key'], report['status'], report['requests'], 'requests', len(report['captured_urls']), 'captures')


if __name__ == '__main__':
    main()
