import csv
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from urllib.error import HTTPError

import pytest

from white_list_archive.acquisition.prefecture_robots import (
    digest, discover_links, generate_catalog, published_sheet_redirect, run_robot, validate_catalog,
)
from test_archive_first_replay import store

ROOT = Path(__file__).resolve().parents[1]
PAGE = 'https://prefettura.example/white-list'
PDF = 'https://prefettura.example/elenco.pdf'


def _configured_sources():
    return json.loads((ROOT / 'data/publication/multi_prefecture_pilot.json').read_bytes())['sources']


def robot():
    return {'authority_key': 'fixture', 'name': 'Fixture', 'landing_pages': [PAGE],
            'allowed_hosts': ['prefettura.example'], 'max_depth': 2, 'max_requests': 10,
            'time_budget_seconds': 10, 'population_mapping_reviewed': True,
            'sources': [{'source_key': 'fixture-listed', 'url': PDF,
                         'approved_sha256': digest(b'%PDF-original')} ]}


def response(url, body=b'%PDF-original'):
    return {'status': 200, 'body': body, 'resolved_url': url,
            'content_type': 'text/html' if url == PAGE else 'application/pdf', 'etag': 'v1'}


def fetch(url, *args, **kwargs):
    return response(url, b'<a href="/elenco.pdf">Elenco iscritti</a>' if url == PAGE else b'%PDF-original')


@pytest.fixture
def run(tmp_path):
    evidence = store()
    def invoke(*args, **kwargs):
        kwargs.setdefault('store', evidence)
        kwargs.setdefault('work_dir', tmp_path)
        return run_robot(*args, **kwargs)
    return invoke


def test_every_authority_has_a_reproducible_dedicated_robot():
    catalog = json.loads((ROOT/'data/source_registry/prefecture_robots.json').read_text())
    with (ROOT/'data/source_registry/territorial_authorities.csv').open() as f:
        keys = [r['authority_key'] for r in csv.DictReader(f)]
    validate_catalog(catalog, keys)
    assert len(catalog['robots']) == 106
    assert catalog == generate_catalog(ROOT)
    # A configuration may contain a reviewed expansion before the selector moves.
    # Check every binding, including multipart sources and shared resource URLs.
    configured = _configured_sources()
    expected = Counter(
        (s['authority_key'], s['source_key'], part, item['resource_url'], item['sha256'])
        for s in configured
        for part, item in (s.get('resources') or {'main': s}).items()
    )
    bound = Counter(
        (r['authority_key'], s['source_key'], s['part'], s['url'], s['approved_sha256'])
        for r in catalog['robots'] for s in r['sources']
    )
    assert bound == expected
    assert len({s['source_key'] for s in configured}) == len(configured)
    assert all(r['population_mapping_reviewed'] is bool(r['sources']) for r in catalog['robots'])
    ledger = json.loads((ROOT / 'data/monitoring/national_coverage.json').read_bytes())
    selected = {(r['authority_key'], s['source_key'])
                for r in ledger['prefectures'] for s in r['selected_public_sources']}
    assert selected <= {(s['authority_key'], s['source_key']) for s in configured}


def test_deduplicate_pages_and_resources_and_detect_same_url_change(run):
    r = robot(); r['landing_pages'].append(PDF)
    first = run(r, fetch=fetch, pause=0)
    assert first['requests'] == 2
    assert first['status'] == 'baseline'
    assert first['resources'][PDF]['role'] == 'source'
    second = run(r, first, fetch=lambda u, *a, **k: fetch(u) if u == PAGE else response(u, b'%PDF-new'), pause=0)
    assert second['status'] == 'changed'
    assert second['changed_urls'] == [PDF]
    assert second['publication_approved'] is False


def test_failure_preserves_previous_identity_and_success_time(run):
    first = run(robot(), fetch=fetch, pause=0)
    def failing(url, *a, **k):
        if url == PDF: raise HTTPError(url, 503, 'unavailable', {}, None)
        return fetch(url)
    second = run(robot(), first, fetch=failing, pause=0)
    assert second['status'] == 'partial'
    assert second['resources'][PDF] == first['resources'][PDF]
    assert second['last_successful_check_at'] == first['last_successful_check_at']
    assert second['errors'][0]['http_status'] == 503


def test_capture_after_legacy_check_refetches_304_and_keeps_separate_temporal_checks(tmp_path, run):
    evidence = store()
    first = run(robot(), fetch=fetch, pause=0)
    for item in first['resources'].values():
        item.pop('capture_history')
        item['capture_ids'] = []
        item['archived_sha256'] = None
    calls = []
    def conditional(url, old, hosts, force=False):
        calls.append((url, force))
        return fetch(url) if force or url == PAGE else {'status': 304}
    captured = run(robot(), first, mode='capture', store=evidence, work_dir=tmp_path,
                         fetch=conditional, pause=0)
    assert captured['status'] == 'unchanged'
    assert (PDF, True) in calls
    resource = captured['resources'][PDF]
    assert resource['archived_sha256'] == digest(b'%PDF-original')
    assert len(resource['capture_ids']) == 1
    assert len(resource['capture_history']) == 1

    first_capture_id = resource['capture_ids'][0]
    again = run(robot(), captured, mode='capture', store=evidence, work_dir=tmp_path,
                      fetch=conditional, pause=0)
    assert again['captured_urls'] == [PDF]
    resource = again['resources'][PDF]
    assert len(resource['capture_ids']) == 1
    assert resource['capture_ids'][0] != first_capture_id
    assert len(resource['capture_history']) == 2
    assert [item['sha256'] for item in resource['capture_history']] == [
        digest(b'%PDF-original'), digest(b'%PDF-original')
    ]
    assert len({item['capture_id'] for item in resource['capture_history']}) == 2
    assert {item['source_key'] for item in resource['capture_history']} == {'fixture-listed'}
    assert all(item['captured_at'] for item in resource['capture_history'])


def test_capture_history_retains_changed_bytes_and_reappearance(tmp_path, run):
    evidence = store()
    def with_pdf(body):
        def _fetch(url, *args, **kwargs):
            if url == PAGE:
                return response(url, b'<a href="/elenco.pdf">Elenco iscritti</a>')
            return response(url, body)
        return _fetch

    first = run(robot(), mode='capture', store=evidence, work_dir=tmp_path,
                      fetch=with_pdf(b'%PDF-original'), pause=0)
    second = run(robot(), first, mode='capture', store=evidence, work_dir=tmp_path,
                       fetch=with_pdf(b'%PDF-new'), pause=0)
    third = run(robot(), second, mode='capture', store=evidence, work_dir=tmp_path,
                      fetch=with_pdf(b'%PDF-original'), pause=0)

    history = third['resources'][PDF]['capture_history']
    assert [item['sha256'] for item in history] == [
        digest(b'%PDF-original'), digest(b'%PDF-new'), digest(b'%PDF-original')
    ]
    assert len({item['capture_id'] for item in history}) == 3
    assert history[0]['capture_id'] != history[2]['capture_id']
    assert third['resources'][PDF]['archived_sha256'] == digest(b'%PDF-original')


def test_legacy_capture_ids_are_retained_without_inventing_old_timestamps(tmp_path, run):
    evidence = store()
    first = run(robot(), mode='capture', store=evidence, work_dir=tmp_path,
                      fetch=fetch, pause=0)
    legacy = deepcopy(first)
    legacy_resource = legacy['resources'][PDF]
    original_capture_id = legacy_resource['capture_ids'][0]
    legacy_resource.pop('capture_history')

    second = run(robot(), legacy, mode='capture', store=evidence, work_dir=tmp_path,
                       fetch=fetch, pause=0)
    history = second['resources'][PDF]['capture_history']
    assert history[0]['capture_id'] == original_capture_id
    assert history[0]['source_key'] == 'fixture-listed'
    assert history[0]['sha256'] == digest(b'%PDF-original')
    assert history[0]['captured_at'] is None
    assert history[0]['reference_date'] is None
    assert history[1]['capture_id'] != original_capture_id
    assert history[1]['captured_at'] is not None


def test_new_document_is_discovered_without_guessing_population_binding(run):
    def updated(url, *a, **k):
        return response(url, b'<a href="/elenco-nuovo.pdf">Elenco iscritti aggiornato</a>') if url == PAGE else fetch(url)
    report = run(robot(), fetch=updated, pause=0)
    new = 'https://prefettura.example/elenco-nuovo.pdf'
    assert new in report['discovered_documents']
    assert report['resources'][new]['source_keys'] == []
    assert report['resources'][new]['role'] == 'candidate'


def test_bounds_and_rejected_document_response_do_not_claim_success(run):
    r = robot(); r['max_requests'] = 1
    report = run(r, fetch=fetch, pause=0)
    assert report['status'] == 'partial' and PDF in report['pending_urls']
    report = run(robot(), fetch=lambda u, *a, **k: {**fetch(u), 'content_type': 'text/html'}, pause=0)
    assert report['status'] == 'partial'
    assert 'sha256' not in report['resources'][PDF]
    assert report['resources'][PDF]['capture_history']


def test_discovery_leaves_external_origins_for_review():
    docs, pages, external = discover_links(b'<a href="https://other.example/list.pdf">Elenco</a><a href="/modello.pdf">Modulo istanza</a><a href="/listed.pdf">Elenco</a>', PAGE, ['prefettura.example'])
    assert docs == ['https://prefettura.example/listed.pdf']
    assert external == ['https://other.example/list.pdf']


@pytest.mark.parametrize('mode', ['check', 'capture'])
def test_capture_requires_configured_store_before_any_fetch(mode):
    calls = []
    with pytest.raises(ValueError, match='store'):
        run_robot(robot(), mode=mode, fetch=lambda *a, **k: calls.append(a))
    assert calls == []


def test_legacy_check_mode_cannot_discard_acquired_evidence(tmp_path, run):
    evidence = store()
    first = run(robot(), mode='check', store=evidence, fetch=fetch, pause=0)
    second = run(robot(), first, mode='check', store=evidence, fetch=fetch, pause=0)
    assert second['mode'] == 'capture'
    assert second['requested_mode'] == 'check'
    history = second['resources'][PDF]['capture_history']
    assert len(history) == 2
    assert len({item['capture_id'] for item in history}) == 2
    assert len([key for key in evidence.client.objects if key.startswith('sha256/')]) == 2
    assert len([key for key in evidence.client.objects if key.startswith('captures/')]) == 3


@pytest.mark.parametrize('mime', ['text/html', 'application/xhtml+xml'])
def test_rejected_document_keeps_exact_evidence_and_previous_accepted_state(mime, run):
    evidence = store()
    first = run(robot(), store=evidence, fetch=fetch, pause=0)
    original = deepcopy(first)
    rejected = b'<html>Access check, not a PDF</html>'
    def changed(url, *a, **k):
        return fetch(url) if url == PAGE else {**response(url, rejected), 'content_type': mime}
    second = run(robot(), first, store=evidence, fetch=changed, pause=0)
    assert first == original
    assert second['status'] == 'partial'
    assert second['last_successful_check_at'] == first['last_successful_check_at']
    resource = second['resources'][PDF]
    for key, value in first['resources'][PDF].items():
        if key != 'capture_history':
            assert resource[key] == value
    capture = resource['capture_history'][-1]
    assert capture['sha256'] == digest(rejected)
    assert capture['content_type'] == mime
    assert capture['reference_date'] is None
    assert capture['captured_at']
    records = [json.loads(body) for key, body in evidence.client.objects.items() if key.startswith('captures/')]
    record = next(item for item in records if item['capture_id'] == capture['capture_id'])
    assert evidence.read_verified(record['capture_manifest']) == rejected
    assert second['errors'][0]['stage'] == 'response_validation'
    assert second['errors'][0]['verified_capture_ids'] == [capture['capture_id']]
    assert PDF in second['captured_urls']
    assert PDF not in second['changed_urls']
    assert second['publication_approved'] is False


def test_partial_multi_scope_archive_retains_completed_capture(monkeypatch, run):
    from white_list_archive.acquisition import prefecture_robots as module
    evidence = store()
    first = run(robot(), store=evidence, fetch=fetch, pause=0)
    r = robot()
    r['sources'].append({**r['sources'][0], 'source_key': 'fixture-other'})
    real_archive = module.archive_payload
    def failing_archive(**kwargs):
        if kwargs['source_key'] == 'fixture-other':
            raise RuntimeError('private provider coordinates must not escape')
        return real_archive(**kwargs)
    monkeypatch.setattr(module, 'archive_payload', failing_archive)
    second = run(r, first, store=evidence, fetch=fetch, pause=0)
    history = second['resources'][PDF]['capture_history']
    assert len(history) == 2
    assert history[-1]['capture_id'] != history[0]['capture_id']
    assert second['resources'][PDF]['capture_ids'] == first['resources'][PDF]['capture_ids']
    assert second['resources'][PDF]['last_checked_at'] == first['resources'][PDF]['last_checked_at']
    assert second['status'] == 'partial'
    assert second['errors'][0]['stage'] == 'archive'
    assert second['errors'][0]['verified_capture_ids'] == [history[-1]['capture_id']]
    assert 'private provider' not in json.dumps(second)


def test_unexpected_304_is_refetched_once_for_new_temporal_capture(run):
    first = run(robot(), fetch=fetch, pause=0)
    calls = []
    def conditional(url, old, hosts, force=False):
        if url == PDF:
            calls.append(force)
            if len(calls) == 1:
                return {'status': 304}
        return fetch(url)
    second = run(robot(), first, fetch=conditional, pause=0)
    assert calls == [True, True]
    assert second['status'] == 'unchanged'
    assert len(second['resources'][PDF]['capture_history']) == 2


def test_html_table_also_used_as_landing_page_is_reread_for_new_links(run):
    r = robot()
    r['sources'].append({'source_key': 'fixture-combined', 'url': PAGE,
                         'approved_sha256': digest(b'old HTML')})
    seen = []
    def conditional(url, old, hosts, force=False):
        seen.append((url, force))
        return fetch(url) if force or not old else {'status': 304}
    first = run(r, fetch=conditional, pause=0)
    run(r, first, fetch=conditional, pause=0)
    assert [force for url, force in seen if url == PAGE] == [True, True]


def test_large_scan_resumes_until_complete_without_starving_documents(run):
    r = robot(); r['max_requests'] = 4
    docs = [f'https://prefettura.example/elenco-{i}.pdf' for i in range(7)]
    calls = []
    def many(url, *a, **k):
        calls.append(url)
        return response(url, ''.join(f'<a href="{u}">Elenco</a>' for u in docs).encode()) if url == PAGE else fetch(url)
    report = None
    remaining = []
    for index in range(4):
        report = run(r, report, fetch=many, pause=0)
        remaining.append(len(report['pending_urls']))
        assert report['requests'] <= 4
        if index == 0:
            started = report['cycle_started_at']
        assert report['cycle_started_at'] == started
    assert remaining == [5, 3, 1, 0]
    assert report['status'] != 'partial'
    assert report['last_successful_check_at'] == report['checked_at']
    assert all(calls.count(url) == 1 for url in docs)
    assert calls.count(PAGE) == calls.count(PDF) == 4
    assert calls.index(docs[-1]) < calls.index(docs[0])
    again = run(r, report, fetch=many, pause=0)
    assert again['cycle_started_at'] != started
    assert len(again['pending_urls']) == 5


def test_legacy_frontier_resumes_and_new_links_are_not_skipped(run):
    r = robot(); r['max_requests'] = 3
    docs = [f'https://prefettura.example/elenco-{i}.pdf' for i in range(3)]
    def many(url, *a, **k):
        return response(url, ''.join(f'<a href="{u}">Elenco</a>' for u in docs).encode()) if url == PAGE else fetch(url)
    first = run(r, fetch=many, pause=0)
    first.pop('pending_queue'); first.pop('cycle_started_at')
    docs.append('https://prefettura.example/elenco-9.pdf')
    second = run(r, first, fetch=many, pause=0)
    assert docs[-1] in second['resources']
    assert second['cycle_started_at'] == first['checked_at']
    assert len(second['pending_urls']) == 2


def test_pending_page_preserves_depth_across_runs(run):
    r = robot(); r['max_requests'] = 3
    pages = [f'https://prefettura.example/white-list-{i}' for i in range(3)]
    called = []
    def nested(url, *a, **k):
        called.append(url)
        if url == PDF: return fetch(url)
        target = pages[0] if url == PAGE else pages[pages.index(url)+1]
        return {**response(url, f'<a href="{target}">White list</a>'.encode()), 'content_type': 'text/html'}
    first = run(r, fetch=nested, pause=0)
    assert first['pending_queue'] == [{'url': pages[1], 'depth': 2, 'role': 'landing'}]
    second = run(r, first, fetch=nested, pause=0)
    assert second['pending_urls'] == []
    assert pages[2] not in called


def test_regional_site_navigation_does_not_leave_white_list_section():
    page = 'https://www.regione.vda.it/prefettura/Antimafia/white_list/default_i.aspx'
    html = b'<a href="/Portale_imprese/default_i.asp">Imprese</a><a href="/sanita/elenco_i.asp">Elenco allerte</a><a href="/allegato.aspx?pk=123">Elenco imprese</a><a href="elenco_imprese_white_list_i.aspx">Iscritti</a>'
    docs, pages, external = discover_links(html, page, ['www.regione.vda.it'])
    assert docs == ['https://www.regione.vda.it/allegato.aspx?pk=123']
    assert pages == ['https://www.regione.vda.it/prefettura/Antimafia/white_list/elenco_imprese_white_list_i.aspx']
    assert external == []


def test_published_sheet_export_redirect_is_narrowly_scoped():
    source = 'https://docs.google.com/spreadsheets/d/e/reviewed-publication/pub?gid=0&output=csv'
    target = 'https://doc-10-c0-sheets.googleusercontent.com/pub/export'
    assert published_sheet_redirect(source, target, ['docs.google.com'])
    assert not published_sheet_redirect(source, target, ['prefettura.example'])
    assert not published_sheet_redirect(source.replace('output=csv', 'output=html'), target, ['docs.google.com'])
    assert not published_sheet_redirect(source.replace('/pub?', '/edit?'), target, ['docs.google.com'])
    for bad in [target.replace('https:', 'http:'), target.replace('.com/', '.com.evil.example/'),
                target.replace('/pub/', '/other/'), target.replace('https://', 'https://user@'),
                target.replace('doc-10-c0-sheets', 'other')]:
        assert not published_sheet_redirect(source, bad, ['docs.google.com'])

def test_candidate_official_pages_are_landing_hints_not_approved_sources():
    with (ROOT/'data/source_registry/unreviewed_official_pages.csv').open(encoding='utf-8') as f:
        hints = list(csv.DictReader(f))
    # Preserve the dated discovery baseline until the respective authority
    # is configured. A configured authority must have no unreviewed hints.
    original = {'la-spezia': 2, 'oristano': 2, 'verona': 2, 'nuoro': 1,
                'reggio-emilia': 4, 'pavia': 1, 'livorno': 1, 'venezia': 2, 'trieste': 1, 'siena': 2, 'ragusa': 2,
                'isernia': 1}
    configured = {s['authority_key'] for s in _configured_sources()}
    counts = Counter(h['authority_key'] for h in hints)
    assert configured.isdisjoint(counts)
    assert all(counts[key] >= minimum for key, minimum in original.items() if key not in configured)
    assert all(h['evidence_state'] == 'indexed_official_page_unverified_bytes' for h in hints)
    by_key = {r['authority_key']: r for r in generate_catalog(ROOT)['robots']}
    for hint in hints:
        candidate = by_key[hint['authority_key']]
        assert hint['page_url'] in candidate['landing_pages']
        assert candidate['sources'] == []
        assert candidate['population_mapping_reviewed'] is False
    assert {r['authority_key'] for r in by_key.values() if r['sources']} == configured
    if 'isernia' not in configured:
        assert 'https://prefettura.interno.gov.it/it/prefetture/isernia/elenco-imprese-iscritte' in (
            by_key['isernia']['landing_pages']
        )
        assert by_key['isernia']['allowed_hosts'] == ['prefettura.interno.gov.it']
    if 'siena' not in configured:
        assert {
            'https://prefettura.interno.gov.it/it/prefetture/siena/evidenza/white-list',
            'https://prefettura.interno.gov.it/it/prefetture/siena/elenco-ditte-white-list',
            'https://prefettura.interno.gov.it/it/prefetture/siena/imprese-richiedenti-iscrizione-white-list-0',
        } <= set(by_key['siena']['landing_pages'])
        assert by_key['siena']['allowed_hosts'] == ['prefettura.interno.gov.it']
    if 'ragusa' not in configured:
        assert {
            'https://prefettura.interno.gov.it/it/prefetture/ragusa/elenco-imprese-hanno-chiesto-liscrizione-white-list',
            'https://prefettura.interno.gov.it/it/prefetture/ragusa/evidenza/white-list',
            'https://prefettura.interno.gov.it/it/prefetture/ragusa/white-list-elenco-imprese-iscritte',
        } <= set(by_key['ragusa']['landing_pages'])
        assert by_key['ragusa']['allowed_hosts'] == ['prefettura.interno.gov.it']


@pytest.mark.parametrize('bad_url', [
    'http://prefettura.interno.gov.it/it/prefetture/spezia/white-list',
    'https://prefettura.interno.gov.it/it/prefetture/roma/white-list',
    'https://wrong.example/it/prefetture/spezia/white-list',
])
def test_unreviewed_discovery_hints_fail_closed_on_bad_origins(tmp_path, bad_url):
    import shutil
    for file in ('territorial_authorities.csv', 'verified_primary_pages.csv',
                 'source_series_inventory.csv', 'unreviewed_official_pages.csv'):
        directory = tmp_path/'data'/'source_registry'
        directory.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT/'data'/'source_registry'/file, directory/file)
    for file in ('data/monitoring/national_coverage.json',
                 'data/publication/multi_prefecture_pilot.json'):
        dest = tmp_path/file
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT/file, dest)
    # Keep the original negative case executable after La Spezia is configured.
    config = tmp_path/'data'/'publication'/'multi_prefecture_pilot.json'
    config.write_text(json.dumps({'sources': [
        s for s in _configured_sources() if s['authority_key'] != 'la-spezia'
    ]}), encoding='utf-8')
    candidate_file = tmp_path/'data'/'source_registry'/'unreviewed_official_pages.csv'
    candidate_file.write_text(
        'authority_key,page_url,observed_on,evidence_state\n'
        f'la-spezia,{bad_url},2026-11-22,indexed_official_page_unverified_bytes\n',
        encoding='utf-8')
    with pytest.raises(ValueError, match='official origin'):
        generate_catalog(tmp_path)


def test_oristano_exact_ods_routes_are_acquired_as_unbound_candidates(run):
    host = 'prefettura.interno.gov.it'
    page = f'https://{host}/it/prefetture/oristano/white-list-elenco-imprese-iscritte'
    listed = f'https://{host}/sites/default/files/69/2026-11/iscritti_white_list_al-24.11.2026_0.ods'
    applicant = f'https://{host}/sites/default/files/69/2026-12/richiedenti_iscrizione_alle_white-list_al-30.11.2026.ods'
    other = listed.replace('/69/', '/70/')
    external = listed.replace(host, 'outside.example')
    html = ''.join(f'<a href="{u}">Elenco white list</a>' for u in
                   (listed, applicant, other, external, listed + '?token=unexpected')).encode()
    r = robot()
    r.update(authority_key='oristano', landing_pages=[page], allowed_hosts=[host],
             sources=[], population_mapping_reviewed=False)
    def get(url, *args, **kwargs):
        assert url in (page, listed, applicant)
        return {**response(url, html if url == page else b'fixture-ods'),
                'content_type': 'text/html' if url == page else
                'application/vnd.oasis.opendocument.spreadsheet'}
    report = run(r, fetch=get, pause=0)
    assert report['discovered_documents'] == sorted([listed, applicant])
    assert external in report['external_links_for_review']
    assert report['requests'] == 3
    assert report['publication_approved'] is False
    for url in (listed, applicant):
        item = report['resources'][url]
        assert item['role'] == 'candidate'
        assert item['source_keys'] == []
        assert item['archived_sha256'] == digest(b'fixture-ods')
        assert item['capture_history'][0]['reference_date'] is None
        assert item['capture_history'][0]['source_key'] == 'oristano-robot-discovery'


def test_exact_oristano_ods_rejects_html_as_document_response(run):
    host = 'prefettura.interno.gov.it'
    page = f'https://{host}/it/prefetture/oristano/white-list-elenco-imprese-iscritte'
    url = f'https://{host}/sites/default/files/69/2026-11/iscritti_white_list_al-24.11.2026_0.ods'
    r = robot()
    r.update(authority_key='oristano', landing_pages=[page], allowed_hosts=[host],
             sources=[], population_mapping_reviewed=False)
    def get(u, *args, **kwargs):
        body = f'<a href="{url}">Elenco iscritte</a>'.encode() if u == page else b'<html>Access denied</html>'
        return {**response(u, body), 'content_type': 'text/html'}
    report = run(r, fetch=get, pause=0)
    assert report['status'] == 'partial'
    assert report['errors'][0]['stage'] == 'response_validation'
    assert 'sha256' not in report['resources'][url]
    assert report['resources'][url]['capture_history']


@pytest.mark.parametrize('suffix,label,page_tail', [
    ('listed-dec13.ods', 'Elenco imprese iscritte', 'iscritte'),
    ('applicants-dec13.ods', 'Elenco imprese richiedenti iscrizione', 'richiedenti-iscrizione'),
])
def test_oristano_role_scoped_successor_archives_unbound_and_preserves_history(run, suffix, label, page_tail):
    host = 'prefettura.interno.gov.it'
    page = f'https://{host}/it/prefetture/oristano/white-list-elenco-imprese-{page_tail}'
    target = f'https://{host}/sites/default/files/69/2026-12/{suffix}'
    r = robot()
    r.update(authority_key='oristano', landing_pages=[page], allowed_hosts=[host],
             sources=[], population_mapping_reviewed=False)
    def get(body):
        def fetch_one(url, *args, **kwargs):
            assert url in (page, target)
            return {**response(url, f'<a href="{target}">{label}</a>'.encode() if url == page else body),
                    'content_type': 'text/html' if url == page else
                    'application/vnd.oasis.opendocument.spreadsheet'}
        return fetch_one
    first = run(r, fetch=get(b'ods-first'), pause=0)
    second = run(r, first, fetch=get(b'ods-second'), pause=0)
    assert first['discovered_documents'] == second['discovered_documents'] == [target]
    item = second['resources'][target]
    assert item['role'] == 'candidate' and item['source_keys'] == []
    assert [c['sha256'] for c in item['capture_history']] == [digest(b'ods-first'), digest(b'ods-second')]
    assert all(c['reference_date'] is None for c in item['capture_history'])
    assert not second['publication_approved']
    assert not second['population_mapping_reviewed']


def test_oristano_successor_is_role_origin_and_uniqueness_bounded():
    host = 'prefettura.interno.gov.it'
    page = f'https://{host}/it/prefetture/oristano/white-list-elenco-imprese-iscritte'
    new = f'https://{host}/sites/default/files/69/2026-12/new.ods'
    def anchor(url, label='Elenco imprese iscritte'):
        return f'<a href="{url}">{label}</a>'
    def docs(raw, source=page, authority='oristano'):
        return discover_links(raw.encode(), source, [host], authority)[0]
    assert docs(anchor(new, "Elenco dei fornitori")) == []
    assert docs(anchor(new, "Elenchi dei fornitori")) == [new]
    assert docs(anchor(new, "Elenco dei fornitori richiedenti")) == []
    assert docs(anchor(new, "Elenco dei fornitori.ods")) == []
    assert docs(anchor(new, "Elenco dei fornitori"), authority="siena") == []
    assert docs(anchor(new)) == [new]
    assert docs(anchor(new) + anchor(new)) == [new]
    assert docs(anchor(new), authority='asti') == []
    assert docs(anchor(new), source=page.replace('/oristano/', '/asti/')) == []
    assert docs(anchor(new), source=page.replace('white-list-elenco-imprese-iscritte', 'evidenza/white-list')) == []
    for bad in (new + '?token=unexpected', new + '#fragment', new.replace('/69/', '/70/'),
                new.replace(host, 'outside.example'), new.replace('https://', 'http://'),
                new.replace('2026-12', '2026-99'), new.replace('/new.ods', '/nested/new.ods')):
        assert docs(anchor(bad)) == []
    for label in ('Elenco imprese richiedenti', 'Elenco iscritte e richiedenti', 'white-list-iscritti.ods',
                  'Modello imprese iscritte', 'Documento'):
        assert docs(anchor(new, label)) == []
    assert docs(anchor(new) + anchor(new.replace('new.ods', 'second.ods'))) == []
    assert docs(anchor(new) + anchor(new, 'Imprese richiedenti')) == []


def test_oristano_successor_html_response_preserves_rejection_evidence(run):
    host = 'prefettura.interno.gov.it'
    page = f'https://{host}/it/prefetture/oristano/white-list-elenco-imprese-iscritte'
    target = f'https://{host}/sites/default/files/69/2026-12/new.ods'
    r = robot()
    r.update(authority_key='oristano', landing_pages=[page], allowed_hosts=[host],
             sources=[], population_mapping_reviewed=False)
    def get(url, *args, **kwargs):
        assert url in (page, target)
        body = f'<a href="{target}">Elenco imprese iscritte</a>'.encode() if url == page else b'<html>Access denied</html>'
        return {**response(url, body), 'content_type': 'text/html'}
    report = run(r, fetch=get, pause=0)
    assert report['status'] == 'partial'
    assert report['errors'][0]['stage'] == 'response_validation'
    assert 'sha256' not in report['resources'][target]
    assert len(report['resources'][target]['capture_history']) == 1


def test_oristano_successor_explicit_applicant_label_does_not_depend_on_filename():
    host = 'prefettura.interno.gov.it'
    page = f'https://{host}/it/prefetture/oristano/white-list-elenco-imprese-richiedenti-iscrizione'
    target = f'https://{host}/sites/default/files/69/2026-12/new.ods'
    raw = f'<a href="{target}">Richieste di iscrizione</a>'.encode()
    assert discover_links(raw, page, [host], 'oristano')[0] == [target]


@pytest.mark.parametrize("slug", ["massa-carrara", "monza-e-brianza", "ascoli-piceno", "asti"])
def test_navigation_does_not_enrol_the_ministry_vehicle_register(slug):
    base = f"https://prefettura.interno.gov.it/it/prefetture/{slug}/"
    vehicle = base + "elenco-dei-veicoli-sottoposti-fermo-o-sequestro-amministrativo"
    listed = base + "white-list-elenco-imprese-iscritte"
    seizure = base + "elenco-veicoli-sottoposti-sequestrofermo-affidati-custodeacquirente"
    content = (f'<a href="{vehicle}">Elenco veicoli</a><a href="{listed}">Elenco</a>'
               f'<a href="{seizure}">Elenco</a>').encode()
    assert discover_links(content, base + "evidenza/white-list", ["prefettura.interno.gov.it"]) == (
        [], [listed], [])


def test_vercelli_redirect_is_closed_to_one_authority_and_route():
    from white_list_archive.acquisition.prefecture_robots import vercelli_landing
    prefix = "https://prefettura.interno.gov.it/it/prefetture/vercelli/evidenza/"
    hub = prefix + "white-list"
    news = prefix + "aggiornamento-wl-15-dicembre-2026"
    assert vercelli_landing("vercelli", hub, news)
    assert not vercelli_landing("verona", hub, news)
    assert not vercelli_landing("vercelli", news, hub)
    for wrong in (news + "?track", news + "/alt", news.replace("vercelli", "verona"),
                  news.replace("https:", "http:"), news.replace("dicembre", "extra"), None):
        assert not vercelli_landing("vercelli", hub, wrong)


@pytest.mark.parametrize("slug,stem", [
    ("elenco-aziende-richiedenti-liscrizione-white-list",
     "aziende_che_hanno_fatto_richiesta_di_iscrizione"),
    ("stampa-generica-white-list", "stampa_generica"),
])
def test_vibo_role_pages_discover_exact_pdf_label_without_generic_vocabulary(slug, stem):
    host = "prefettura.interno.gov.it"
    base = f"https://{host}/it/prefetture/vibo-valentia/"
    page = base + slug
    name = stem + "_2026-12-14.pdf"
    target = f"https://{host}/sites/default/files/17/2026-12/{name}"
    anchor = f'<a href="{target}">{name}</a>'.encode()
    assert discover_links(anchor, page, [host], "vibo-valentia") == ([target], [], [])
    assert discover_links(anchor, base + "evidenza/white-list", [host], "vibo-valentia") == ([], [], [])
    assert discover_links(anchor, page, [host], "catanzaro") == ([], [], [])
    for other in (target.replace("/17/", "/18/"), target + "?download=1",
                  target.replace(".pdf", ".doc"), target.replace("https:", "http:")):
        raw = f'<a href="{other}">{name}</a>'.encode()
        assert discover_links(raw, page, [host], "vibo-valentia") == ([], [], [])
    excluded = f'<a href="{target}">modulistica {name}</a>'.encode()
    assert discover_links(excluded, page, [host], "vibo-valentia") == ([], [], [])


def test_vibo_discovery_exception_does_not_cross_the_two_role_pages():
    host = "prefettura.interno.gov.it"
    base = f"https://{host}/it/prefetture/vibo-valentia/"
    target = f"https://{host}/sites/default/files/17/2026-12/stampa_generica_2026-12-14.pdf"
    raw = f'<a href="{target}">stampa_generica_2026-12-14.pdf</a>'.encode()
    assert discover_links(raw, base + "elenco-aziende-richiedenti-liscrizione-white-list",
                          [host], "vibo-valentia") == ([], [], [])


@pytest.mark.parametrize("label", [
    "AGIGIORNAMENTO W.L. AL 15 DICEMBRE 2026",
    "AGGIORNAMENTO W.L. AL 25 NOVEMBRE 2026",
    "AGGIORNAMENTO W.L. al 23/11/26",
    "AGGIORNAMENTO W.L. 18.11.2026",
])
def test_vercelli_abbreviated_labels_are_discovery_only(label):
    host = "prefettura.interno.gov.it"
    base = f"https://{host}/it/prefetture/vercelli/evidenza/"
    page = base + "aggiornamento-wl-15-dicembre-2026"
    # Synthetic filename: the rule must depend on the observed anchor, not
    # a guessed filename or a date assigned to a source population.
    target = f"https://{host}/sites/default/files/15/2026-12/wl-sample.pdf"
    raw = f'<a href="{target}">{label}</a>'.encode()
    assert discover_links(raw, page, [host], "vercelli") == ([target], [], [])
    assert discover_links(raw, base + "white-list", [host], "vercelli") == ([target], [], [])
    assert discover_links(raw, page, [host], "verona") == ([], [], [])
    assert discover_links(raw, base + "other", [host], "vercelli") == ([], [], [])
    assert discover_links(raw, page, [], "vercelli") == ([], [], [])
    for other in (target.replace("/15/", "/16/"), target + "?download=1",
                  target.replace(".pdf", ".doc"), target.replace("https:", "http:")):
        bad = f'<a href="{other}">{label}</a>'.encode()
        assert discover_links(bad, page, [host], "vercelli") == ([], [], [])
    assert discover_links(f'<a href="{target}">modulistica {label}</a>'.encode(),
                          page, [host], "vercelli") == ([], [], [])
    assert discover_links(f'<a href="{target}">W.L. altro</a>'.encode(),
                          page, [host], "vercelli") == ([], [], [])


def test_pistoia_separates_selected_pdf_receipts_from_html_access_errors():
    from white_list_archive.acquisition.prefecture_robots import pistoia_pdf_check
    catalog = json.loads((ROOT/'data/source_registry/prefecture_robots.json').read_bytes())['robots']
    cfg, = [r for r in catalog if r['authority_key'] == 'pistoia']
    sources = cfg['sources']
    resources = {s['url']: dict(last_checked_at='now', resolved_url=s['url'], sha256=s['approved_sha256'],
        archived_sha256=s['approved_sha256'], capture_ids=['id'],
        capture_history=[dict(http_status=200, capture_id='id', sha256=s['approved_sha256'])]) for s in sources}
    errors = [dict(url=u, http_status=403) for u in cfg['landing_pages'][1:]]
    check = pistoia_pdf_check(cfg, resources, list(resources), 'now', errors, [])
    assert check['selected_pair_verified'] and check['html_forbidden'] == 2 and not check['hub_archived']
    assert len(errors) == 2
    resources[sources[0]['url']]['last_checked_at'] = 'yesterday'
    assert not pistoia_pdf_check(cfg, resources, list(resources), 'now', errors, [])['selected_pair_verified']


@pytest.mark.parametrize("key, size", [("campobasso", 102), ("cosenza", 254)])
def test_large_official_archives_fit_one_cycle_with_bounded_resume(run, key, size):
    catalog = {r["authority_key"]: r for r in generate_catalog(ROOT)["robots"]}
    assert {k for k, r in catalog.items() if r["max_requests"] != 60
            or r["time_budget_seconds"] != 150} == {"campobasso", "cosenza"}
    r = robot()
    for field in ("max_requests", "time_budget_seconds"):
        r[field] = catalog[key][field]
    assert r["time_budget_seconds"] < 35 * 60
    assert r["max_requests"] <= size + 10
    for extra in (0, 15):
        docs = [f"https://prefettura.example/elenco-{i}.pdf" for i in range(size - 2 + extra)]
        def many(url, *args, **kwargs):
            if url == PAGE:
                return response(url, ''.join(f'<a href="{u}">Elenco</a>' for u in docs).encode())
            return fetch(url)
        result = run(r, fetch=many, pause=0)
        if not extra:
            assert result["requests"] == size and not result["pending_urls"]
            assert result["last_successful_check_at"] == result["checked_at"]
        else:
            assert result["status"] == "partial"
            assert result["requests"] == r["max_requests"]
            assert len(result["pending_urls"]) == size + extra - r["max_requests"]
            resumed = run(r, result, fetch=many, pause=0)
            assert not resumed["pending_urls"] and resumed["status"] != "partial"
            assert resumed["cycle_started_at"] == result["cycle_started_at"]
