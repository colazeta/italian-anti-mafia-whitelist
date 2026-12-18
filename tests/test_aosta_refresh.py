from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from white_list_archive.acquisition import aosta_refresh as a
from white_list_archive.acquisition import milano_refresh
from test_reviewed_publication_isolation import script


def selected():
    data = json.loads(Path('data/publication/multi_prefecture_pilot.json').read_bytes())
    return {s['source_key']: s for s in data['sources'] if s['authority_key'] == 'aosta'}


def test_pins_match_selected_roles_and_milano_reader():
    for key, s in selected().items():
        assert a.PINS[key][:3] == (s['population_scope'], s['parser'], s['resource_url'])
    assert script('refresh_queue').PROFILES['milano-combined'] == ('milano', milano_refresh._PIN[1])


class Page:
    width, height = 1200, 800
    def __init__(self, rows):
        self.rows = rows
    def find_tables(self):
        return [SimpleNamespace(extract=lambda: self.rows)] if self.rows else []
    def close(self):
        pass


def test_physical_census_does_not_drop_unparsed_or_reversed_rows():
    row = ['SYNTHETIC', '', '', '01234567890', 'I', '1/1/2026', '1/1/2027', '']
    rows = [row, ['Ragione sociale','Codice fiscale'], [''], ['outside'], ['']+row[1:],
            row[:5]+['31/2/2026']+row[6:], row[:5]+['1/1/2028']+row[6:]]
    counts = a._grid([Page(rows), Page([])], 'listed')
    assert counts['physical_rows'] == 7 and counts['dated_rows'] == 2
    assert all(counts[k] == 1 for k in ('header_rows','blank_rows','unexpected_width',
               'incomplete_identity','invalid_calendar','reversed_dates','tableless_pages'))
    assert 'SYNTHETIC' not in repr(counts) and '01234567890' not in repr(counts)


@pytest.mark.parametrize('bad', [None, 'wrong_url', 'missing', 'reused', 'wrong_hash', 'stale',
                                'corrupt', 'mismatched_receipt', 'wrong_role'])
def test_all_four_receipts_or_no_pair(monkeypatch, bad):
    pins, sources, bodies = {}, selected(), {}
    robot = dict(authority_key='aosta', resources={})
    for key, (role, parser, url, _, _, prior, current) in a.PINS.items():
        raw = b'%PDF-' + role.encode()
        bodies[url] = raw
        digest = sha256(raw).hexdigest()
        pins[key] = (role, parser, url, digest, len(raw), prior, current)
        history = [dict(source_key=key, sha256=digest, byte_size=len(raw), content_type='application/pdf',
                        capture_id=str(uuid4()), reference_date=None, http_status=200, captured_at=stamp)
                   for stamp in (prior,current)]
        robot['resources'][url] = dict(role='source', source_keys=[key], sha256=digest, resolved_url=url,
                                       capture_history=history)
    monkeypatch.setattr(a,'PINS',pins)
    resource = robot['resources'][pins['aosta-applicants'][2]]
    earlier, latest = resource['capture_history']
    if bad == 'wrong_url':
        resource['resolved_url'] += 'x'
    if bad == 'missing':
        resource['capture_history'].pop(0)
    if bad == 'reused':
        earlier['capture_id'] = latest['capture_id']
    if bad == 'wrong_hash':
        earlier['sha256'] = '0'*64
    if bad == 'stale':
        latest['captured_at'] = earlier['captured_at']
    if bad == 'wrong_role':
        sources['aosta-applicants']['population_scope'] = 'listed'
    def verify(store, entry):
        raw = bodies[entry['url']]
        event = entry['state']
        proof = {k:event[k] for k in ('sha256','byte_size','capture_id')}
        if event == latest:
            if bad == 'corrupt':
                raw = raw[:-1]+b'x'
            if bad == 'mismatched_receipt':
                proof['capture_id'] = str(uuid4())
        return raw, proof
    monkeypatch.setattr(a.paired_discovery, '_verify', verify)
    monkeypatch.setattr(a, '_profile', lambda raw, src: dict(reconciled=True, observed_on=src['reference_date']))
    if bad:
        with pytest.raises(ValueError):
            a.inspect(sources, robot, None)
        return
    receipts, result = a.inspect(sources, robot, None)
    assert result['receipts'] == 4 and len(receipts) == 2 and 'capture_id' not in repr(result)
    assert all(s['observed_on']=='2026-12-18' for s in result['sources'].values())
    assert result['official_edition_verified'] is result['publication_approved'] is False


@pytest.mark.parametrize('key', ['aosta-listed','aosta-applicants'])
def test_actual_parser_lineage_and_aggregate_only(monkeypatch, key):
    import pdfplumber
    from contextlib import nullcontext
    row = (['SYNTHETIC', 'office', '', '01234567890', 'I', '1/1/2026', '1/1/2027', '']
           if key == 'aosta-listed' else
           ['SYNTHETIC','office','','','','01234567890','I','','','1/1/2026','','','istruttoria'])
    page = Page([row])
    page.extract_tables = lambda: [[row]]
    monkeypatch.setattr(pdfplumber,'open',lambda *args, **kw: nullcontext(SimpleNamespace(pages=[page])))
    raw = b'%PDF-synthetic'
    src = dict(selected()[key], reference_date='2026-12-18', sha256=sha256(raw).hexdigest())
    report = a._profile(raw,src)
    assert report['reconciled'] and report['records'] == 1 and report['statuses'] == {}
    assert report['status_review_required'] and 'SYNTHETIC' not in repr(report)
    assert len(report['public_records_sha256']) == len(report['semantic_sha256']) == 64
