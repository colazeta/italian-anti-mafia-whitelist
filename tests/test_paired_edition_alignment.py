from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from uuid import UUID

import pytest

from test_reviewed_publication_isolation import script
from white_list_archive.acquisition import paired_discovery, replacement_evidence as reader

q = script('paired_edition_alignment')
KEY = 'viterbo-listed'
WHEN = '2026-12-28T13:32:53+00:00'
HOST = 'https://prefettura.interno.gov.it/'
OLD = b'%PDF-1.4 display only old'
NEW = b'%PDF-1.4 display only new'


def pin(monkeypatch, old=OLD, new=NEW):
    monkeypatch.setitem(q.PINS, KEY, (181, len(old), len(new), sha256(old).hexdigest(), sha256(new).hexdigest()))


def sample(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(q.__file__).parent))
    from edition_pipeline import edition_key
    pin(monkeypatch)
    pair, entries, targets = [], {}, {}
    register = 'viterbo-ordinary'
    snapshot = dict(authority_key='viterbo', status='changed', population_mapping_reviewed=True,
                    checked_at=WHEN, last_successful_check_at=WHEN, captured_urls=[], discovered_documents=[],
                    resources=entries, mode='capture', errors=[], pending_urls=[], pending_queue=[])

    def add(url, role, content, key='viterbo-robot-discovery'):
        item = dict(source_key=key, sha256=sha256(content).hexdigest(), byte_size=len(content), http_status=200,
                    captured_at=WHEN, capture_id=str(UUID(int=len(entries)+1)), reference_date=None,
                    content_type='text/html' if role == 'landing' else 'application/pdf')
        entries[url] = dict(role=role, source_keys=[key] if role == 'source' else [], resolved_url=url,
                            last_checked_at=WHEN, sha256=item['sha256'], byte_size=item['byte_size'],
                            archived_sha256=item['sha256'], capture_history=[item], capture_ids=[item['capture_id']])
        snapshot['captured_urls'].append(url)
        if role == 'candidate':
            snapshot['discovered_documents'].append(url)
        return item['sha256']

    add(HOST+'page', 'landing', b'page')
    for role, name in [('listed', KEY), ('applicant', 'viterbo-applicants')]:
        url = HOST+'previous-'+role
        prior = add(url, 'source', OLD if role == 'listed' else b'old peer', name)
        targets[role] = add(HOST+'current-'+role, 'candidate', NEW if role == 'listed' else b'new peer')
        pair.append(dict(authority_key='viterbo', population_scope=role, source_key=name, register_key=register,
                         source_page_url=HOST+'page', resource_url=url, reference_date='2026-09-02', sha256=prior))
    version = edition_key('viterbo', register, targets)
    monkeypatch.setitem(q.PAIRS, 'viterbo', ('2026-12-21', version))
    return 'viterbo', pair, snapshot, dict(editions=[dict(authority='viterbo', register=register, originals=targets)])


def test_pinned_pair_keeps_both_roles_but_reads_only_the_blocked_target(monkeypatch):
    args = sample(monkeypatch)
    before = deepcopy(args)
    jobs = q._inputs(*args)
    assert args == before and list(jobs) == [KEY]
    assert [row['state']['source_key'] for row in jobs[KEY]] == [KEY, 'viterbo-robot-discovery']
    assert [row['state']['sha256'] for row in jobs[KEY]] == [sha256(body).hexdigest() for body in (OLD, NEW)]


@pytest.mark.parametrize('bad', [
    'partial', 'pending', 'stale', 'missing_role', 'receipt', 'archive', 'host', 'different_pair',
    'prior_role', 'prior_pin', 'current_pin', 'same_id', 'wrong_key', 'wrong_type', 'absent_link', 'ambiguous',
])
def test_one_missing_or_conflicting_proof_keeps_the_pair_unverified(monkeypatch, bad):
    args = sample(monkeypatch)
    _, pair, snapshot, batch = args
    prior, current, peer = [snapshot['resources'][HOST+p] for p in ('previous-listed','current-listed','current-applicant')]
    if bad == 'partial':
        snapshot['status'] = 'partial'
    elif bad == 'pending':
        snapshot['pending_urls'].append(HOST)
    elif bad == 'stale':
        snapshot['last_successful_check_at'] = None
    elif bad == 'missing_role':
        pair.pop()
    elif bad == 'receipt':
        peer['capture_history'][0]['captured_at'] = '2026-12-28T13:40:00Z'
    elif bad == 'archive':
        current['archived_sha256'] = 'f' * 64
    elif bad == 'host':
        current['resolved_url'] = 'https://example.org/other'
    elif bad == 'different_pair':
        batch['editions'][0]['originals']['applicant'] = 'f' * 64
    elif bad == 'prior_role':
        prior['capture_history'][0]['source_key'] = 'viterbo-applicants'
    elif bad == 'prior_pin':
        pin(monkeypatch, old=b'not the same body')
    elif bad == 'current_pin':
        pin(monkeypatch, new=b'not the same body')
    elif bad == 'same_id':
        current['capture_ids'][0] = current['capture_history'][0]['capture_id'] = prior['capture_ids'][0]
    elif bad == 'wrong_key':
        current['source_keys'] = [KEY]
    elif bad == 'wrong_type':
        current['capture_history'][0]['content_type'] = 'text/plain'
    elif bad == 'absent_link':
        snapshot['discovered_documents'].remove(HOST+'current-listed')
    elif bad == 'ambiguous':
        snapshot['discovered_documents'].append(HOST+'current-listed')
    with pytest.raises(ValueError):
        q._inputs(*args)


def document(size, first):
    """One synthetic token per PDF page, no external fixtures."""
    pages = ' '.join(f'{4+i*2} 0 R' for i in range(size))
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               f'<< /Type /Pages /Count {size} /Kids [{pages}] >>'.encode(),
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    for i in range(size):
        text = f'BT /F1 10 Tf 40 780 Td (synthetic {first+i:011d}) Tj ET'.encode()
        objects.extend([(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {5+2*i} 0 R '
                         '/Resources << /Font << /F1 3 0 R >> >> >>').encode(),
                        b'<< /Length %d >>\nstream\n' % len(text) + text + b'\nendstream'])
    body = bytearray(b'%PDF-1.4\n')
    xref = f'xref\n0 {len(objects)+1}\n0000000000 65535 f \n'
    for i, obj in enumerate(objects,1):
        xref += f'{len(body):010d} 00000 n \n'
        body.extend(b'%d 0 obj\n' % i + obj + b'\nendobj\n')
    return bytes(body) + (xref+f'trailer << /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{len(body)}\n%%EOF\n').encode()


def test_only_the_frozen_diagnostic_can_compare_beyond_180_pages(monkeypatch):
    old, new = document(181, 10), document(182, 11)
    with pytest.raises(ValueError):
        list(reader._pages(old, 'pdf'))
    with pytest.raises(ValueError):
        q.compare(KEY, old, new)
    # Isolate the PDFium test from availability of the secondary OS package.
    other = {old:[[f'{10+i:011d}'] for i in range(181)], new:[[f'{11+i:011d}'] for i in range(182)]}
    monkeypatch.setattr(q, '_poppler', lambda raw: other[raw])
    pin(monkeypatch, old, new)
    summary = q._measure(KEY, old, new)
    assert summary == dict(prior_pages=181, candidate_pages=182, prior_held_pages=0, candidate_held_pages=0,
                           comparison='different_tokens', margin_review=False)
    other[new][0], other[new][1] = other[new][1], other[new][0]
    result = q._measure(KEY, old, new)
    assert result['candidate_held_pages'] == 2 and result['comparison'] == 'unverified'
    other[new].pop()
    with pytest.raises(ValueError):
        q._measure(KEY, old, new)
    with pytest.raises(ValueError):
        list(reader._pages(old, 'pdf'))


def test_second_reader_requires_complete_utf8_pages(monkeypatch):
    def run(command, **kwargs):
        assert command[0] == 'pdftotext' and kwargs['input'] == OLD and kwargs['env'] == q.SAFE_ENV
        return SimpleNamespace(stdout=output)
    monkeypatch.setattr(subprocess, 'run', run)
    output = b'first\nline\fsecond\f'
    assert q._poppler(OLD) == [['first', 'line'], ['second']]
    for output in (b'missing final separator', b'invalid encoding\xff\f'):
        with pytest.raises(ValueError):
            q._poppler(OLD)


def test_isolated_worker_rejects_unpinned_input_without_excerpts():
    refused = subprocess.run([sys.executable, '-I', q.__file__, KEY], input=OLD + NEW,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=q.SAFE_ENV, timeout=10)
    assert refused.returncode == 1 and refused.stdout == refused.stderr == b''


@pytest.mark.parametrize('bad', [dict(secret='do not disclose'), dict(candidate_pages=301),
                                 dict(candidate_held_pages=1), dict(prior_pages=182),
                                 dict(comparison='approved'), dict(margin_review=1)])
def test_child_result_is_closed_and_child_does_not_inherit_credentials(monkeypatch, bad):
    pin(monkeypatch)
    def isolated(command, **kwargs):
        assert command[1] == '-I' and kwargs['input'] == OLD + NEW
        assert set(kwargs['env']) == {'PATH', 'LC_ALL'}
        data = dict(prior_pages=181,candidate_pages=181,prior_held_pages=0,candidate_held_pages=0,
                    comparison='different_tokens',margin_review=False)
        return SimpleNamespace(stdout=json.dumps(dict(data, **bad)))
    monkeypatch.setattr(subprocess, 'run', isolated)
    with pytest.raises(ValueError):
        q.compare(KEY, OLD, NEW)


def test_unverified_prior_never_falls_back_to_another_capture(monkeypatch):
    store = object()
    seen = []
    def verify(client, row):
        assert client is store
        seen.append(row)
        if row == 'missing':
            raise ValueError('private exception')
        return row, {}
    monkeypatch.setattr(paired_discovery, '_verify', verify)
    jobs = {KEY: ('missing', 'never read'), 'perugia-listed': (OLD, NEW)}
    monkeypatch.setattr(q, 'frozen_inputs', lambda: jobs)
    monkeypatch.setattr(q, 'compare', lambda k, a, b: dict(comparison='same_tokens'))
    result = q.run(store)
    assert seen == ['missing', OLD, NEW] and result['completed_reads'] == 1
    assert result['approvals'] == result['publications'] == 0
    assert result['results'][KEY] == {'state':'prior_unverified'}
    assert result['results']['perugia-listed']['state'] == 'review_required'
    assert result['results']['perugia-applicants']['state'] == 'index_unverified'
    assert 'private' not in json.dumps(result) and 'http' not in json.dumps(result)
