"""Only the pinned December PDF is eligible at Vercelli, with no row export."""
import hashlib
import json
from types import SimpleNamespace

import pytest

from test_coverage_census import c
from test_rotating_coverage import _fixture, LEFT, RIGHT, PAGE
from white_list_archive.acquisition import replacement_evidence as reader


def test_larger_section_diagnostic_requires_exact_bytes(monkeypatch):
    example = b'%PDF-1.6 test'
    assert reader._section_limit(example) == 180
    monkeypatch.setattr(reader, '_MONZA_SECTIONS', hashlib.sha256(example).hexdigest())
    assert reader._section_limit(example) == 540
    assert reader._section_limit(example + b' ') == 180
    counts = reader.section_counts([[]] * 181, max_parts=reader._section_limit(example))
    with pytest.raises(ValueError):
        reader.section_counts([[]] * 541, max_parts=reader._section_limit(example))
    monkeypatch.setattr(reader.subprocess, 'run', lambda *args, **kw: SimpleNamespace(stdout=json.dumps(counts)))
    assert reader.section_profile(example)['parts'] == 181
    with pytest.raises(ValueError):
        reader.section_profile(example + b' ')


@pytest.mark.parametrize('bad', ['', 'old', 'reader'])
def test_exact_proof_survives_failed_reader(monkeypatch, bad):
    args, reads = _fixture(monkeypatch)
    robot = args[4]['robots'][0]
    report = args[0]['robots']['prova']
    report['discovered_documents'] = [LEFT, RIGHT]
    for url in (LEFT, RIGHT):
        report['resources'][url]['content_type'] = 'application/pdf'
    old = 'c27ada21c2173e915c3bcd0a926aecbce306d2797ba968c1cc96152c4f3acf36'
    assert c.SPECIAL['vercelli'] == '33862dbee87e6855998f05520cfe268b46661dc1144e6971ae11872a23898e43'
    assert old != c.SPECIAL['vercelli']
    monkeypatch.setattr(c, 'SPECIAL', {'prova': report['resources'][LEFT]['sha256']})

    def read(raw):
        if bad == 'reader':
            raise RuntimeError('private text')
        return reader.section_counts([['Data iscrizione']])

    monkeypatch.setattr(reader, 'section_profile', read)
    proof = {}
    links = [RIGHT] if bad == 'old' else [LEFT, RIGHT]
    result = c.inspect_sections(robot, report, None, proof, {PAGE: links})
    assert 'private' not in json.dumps(result)
    if bad == 'old':
        assert reads == [] and not proof and result['status'] == 'review_document_links'
    else:
        assert reads == [LEFT] and result['original'] == proof['section_document']['sha256']
        if bad == 'reader':
            assert result['status'] == 'unverified' and result['stage'] == 'section_reader'
            assert 'page_signals' not in result
        else:
            assert result['page_signals']['listing_field'] == 1
            assert not result['historical_control']
