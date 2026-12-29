"""Synthetic, fully local image diagnostics. No network, archive, or original."""
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from PIL import Image
import pytest


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(Path('scripts').resolve()))
    import image_candidate_evidence
    return image_candidate_evidence


def _cases(review):
    result = []
    for key, pin in review.PINS.items():
        owner = key.split('-')[0]
        job = dict(authority_key=owner, config=dict(source_key=key,
                   register_key=owner + '-ordinary', population_scope=pin.population))
        identity = dict(source_series_hypothesis=key, document_sha256=pin.digest,
                        document_bytes=pin.size, source_reference_date=None,
                        capture_source_key=owner + '-robot-discovery', publication_approved=False)
        result.append((pin.shard, job, identity, pin.stage, pin.error))
    return result + [(0, {}, dict(source_series_hypothesis='unrelated'), '', '')] * 12


def test_two_frozen_hypotheses_only(review):
    valid = _cases(review)
    assert set(review._cases(valid)) == {'parma-operational', 'pordenone-provincial-applicants'}
    assert sum(pin.size for pin in review.PINS.values()) == 1_528_437
    for invalid in [valid[:-1], [valid[1]] + valid[1:], [valid[-1]] + valid[1:]]:
        with pytest.raises(ValueError):
            review._cases(invalid)
    for field in ('document_sha256', 'document_bytes', 'publication_approved', 'source_reference_date',
                  'capture_source_key'):
        drift = _cases(review)
        drift[0][2][field] = 'different'
        with pytest.raises(ValueError):
            review._cases(drift)
    valid[1][1]['config']['population_scope'] = 'applicant'
    with pytest.raises(ValueError):
        review._cases(valid)


def test_refusal_or_byte_drift_never_leaks_or_stops_second_document(review, monkeypatch, capsys):
    for key, pin in review.PINS.items():
        monkeypatch.setitem(review.PINS, key, pin._replace(size=8, digest=sha256(b'%PDF-abc').hexdigest()))
    seen = []
    def read(store, shard, *_):
        seen.append(shard)
        if shard == 2:
            raise ValueError('PRIVATE receipt')
        return b'%PDF-abc', {}
    monkeypatch.setattr(review.prior, 'verified_input', read)
    monkeypatch.setattr(review, '_inspect', lambda *args: dict(pages=3))
    result = review.audit(None, _cases(review))
    assert seen == [2, 3] and result['measured'] == result['verified'] == 1
    assert result['outcomes'][0]['blocked'] == 'receipt_or_original'
    assert result['promotions'] == result['retained_pairs'] == 0
    assert not any(result[k] for k in ('publication_approved', 'binding_approved', 'edition_verified'))
    assert 'PRIVATE' not in json.dumps(result) and capsys.readouterr().out == ''
    monkeypatch.setattr(review.prior, 'verified_input', lambda *args: (b'%PDF-ABC', {}))
    monkeypatch.setattr(review, '_inspect', lambda *args: pytest.fail('unbound bytes'))
    assert review.audit(None, _cases(review))['verified'] == 0


def _word(review, text, x=10, y=10, score=96, width=60):
    return review.Word(text, (x, y, x + width, y + 20), (1, 1, y), score)


def _row(review):
    return [_word(review, 'Ragione'), _word(review, 'Sociale', 80),
            _word(review, 'Codice', 190), _word(review, 'Fiscale', 260),
            _word(review, 'RISERVATO', 10, 52), _word(review, '12345678903', 201, 52, width=111)]


def test_counterproof_requires_confidence_exact_glyphs_and_unique_overlap(review):
    row = _row(review)
    counts = review._classify(row, row)
    assert counts['shared_words'] == len(row)
    assert counts['agreed_heading_pairs'] == counts['agreed_formal_tokens_in_band'] == 1
    for variant in (row[:-1], row + [row[-1]], row[:-1] + [row[-1]._replace(confidence=84.99)],
                    row[:-1] + [_word(review, '12345678903', 201, 80, width=111)],
                    row[:-1] + [row[-1]._replace(text='123456789O3')]):
        result = review._classify(row, variant)
        assert result['agreed_formal_tokens_in_band'] == 0
        assert result['observed_formal_tokens_in_band'] == 1
        assert result['high_without_match'] == 1
        assert 'RISERVATO' not in json.dumps(result) and '12345678903' not in json.dumps(result)
    assert review._classify(row + [row[-1]], row)['shared_words'] == len(row) - 1
    assert review._classify(row, [])['unreadable_pages'] == 1


def test_notice_conflict_ambiguous_headers_and_unknown_cells_stay_on_hold(review):
    row = _row(review) + [_word(review, 'Circolare', 0, 100)]
    assert review._classify(row, row)['agreed_mixed_clue_pages'] == 1
    row.append(_word(review, 'Ditta', 145, width=32))
    result = review._classify(row, row)
    assert result['agreed_ambiguous_heading_pages'] == 1
    assert not result['agreed_formal_tokens_in_band']
    low = [w._replace(confidence=70) for w in row]
    result = review._classify(low, row)
    assert result['low_confidence'] == len(low) and not result['agreed_heading_pairs']
    assert result['observed_notice_pages'] == 1 and not result['agreed_notice_pages']


def test_native_matches_need_shared_coordinates_and_lexical_agreement(review):
    native = dict(text='RISERVATO', x0=5, top=5, x1=35, bottom=15)
    page = SimpleNamespace(width=300, height=400, extract_words=lambda: [native])
    assert review._native(page, 600, 800, [_word(review, 'RISERVATO')])['native_matches'] == 1
    assert not review._native(page, 600, 800, [_word(review, 'RISERVATO', 22, 52)])['native_matches']


def _tsv(review, w=100, h=90, token='5 1 1 1 1 1 5 5 20 25 91.9 RISERVATO'):
    return ('\n'.join((review._TSV_HEADER, f'1 1 0 0 0 0 0 0 {w} {h} -1 ', token))).replace(' ', '\t')


@pytest.mark.parametrize('bad', [
    '5 1 1 1 1 1 -1 5 20 25 91 TEST', '5 1 1 1 1 1 0 5 101 25 91 TEST',
    '5 1 1 1 1 1 0 5 20 25 nan TEST', '5 2 1 1 1 1 0 5 20 25 91 TEST',
    '5 1 1 1 1 1 0 5 20 25 101 TEST', '5 1 1 1 1 1 0 5 20 25 91 TEST EXTRA',
])
def test_malformed_tsv_rejected(review, bad):
    with pytest.raises(ValueError):
        review._words(_tsv(review, token=bad), 100, 90)


def test_ocr_process_has_no_credentials_and_bounds_output(review, monkeypatch):
    popen = review.subprocess.Popen
    def stub(args, **kw):
        assert args[1:5] == ['stdin', 'stdout', '-l', 'ita']
        assert set(kw['env']) == {'PATH', 'LANG', 'OMP_THREAD_LIMIT'}
        return popen([sys.executable, '-c', 'print("x"*256)'], **kw)
    monkeypatch.setattr(review.subprocess, 'Popen', stub)
    monkeypatch.setitem(review.os.environ, 'AWS_ACCESS_KEY_ID', 'NOT-A-CREDENTIAL')
    monkeypatch.setattr(review, 'MAX_TSV', 80)
    with pytest.raises(ValueError, match='output bound'):
        review._ocr(b'synthetic', 'ita', 6, 216)
    with pytest.raises(ValueError, match='OCR limits'):
        review._ocr(b'synthetic', 'unknown', 6, 216)


def test_ocr_timeout_terminates_stalled_reader(review, monkeypatch):
    popen = review.subprocess.Popen
    children = []
    def stub(args, **kw):
        child = popen([sys.executable, '-c', 'import time; time.sleep(20)'], **kw)
        children.append(child)
        return child
    monkeypatch.setattr(review.subprocess, 'Popen', stub)
    monkeypatch.setattr(review, 'TIMEOUT', 0.1)
    with pytest.raises(TimeoutError):
        review._ocr(b'synthetic', 'eng', 11, 216)
    assert children[0].poll() is not None


def test_geometry_and_byte_bounds_stop_before_rendering(review, monkeypatch):
    page = SimpleNamespace(width=600, height=800, images=[dict(srcsize=(10000, 10000))])
    view = SimpleNamespace(get_size=lambda: (600, 800))
    with pytest.raises(ValueError, match='Frozen image geometry'):
        review._render(page, view)
    monkeypatch.setattr(review, 'MAX_PNG', 10)
    with pytest.raises(ValueError, match='OCR limits'):
        review._ocr(b'x' * 11, 'ita', 6, 216)


def _pdf(pages=3):
    image = Image.new('RGB', (400, 600), 'white')
    buffer = io.BytesIO()
    image.save(buffer, 'PDF', resolution=90, save_all=True, append_images=[image.copy() for _ in range(pages-1)])
    return buffer.getvalue()


def test_pdfium_measures_every_page_and_enforces_original_text_layer(review, monkeypatch):
    calls = []
    def fake(png, language, mode, dpi):
        calls.append((language, mode))
        with Image.open(io.BytesIO(png)) as image:
            assert image.mode == 'L' and image.width * image.height <= 6_000_000
            return _tsv(review, *image.size)
    monkeypatch.setattr(review, '_ocr', fake)
    pin = review.PINS['pordenone-provincial-applicants']
    measured = review._inspect(_pdf(), pin)
    assert calls == [('ita', 6), ('eng', 11)] * 3
    assert measured['pages'] == measured['shared_words'] == 3
    assert 'RISERVATO' not in json.dumps(measured)
    with pytest.raises(ValueError, match='Page count'):
        review._inspect(_pdf(2), pin)
    with pytest.raises(ValueError, match='Incomplete image review'):
        review._inspect(_pdf(), pin._replace(text_pages=1))


def test_untrusted_event_cannot_access_archive(review, monkeypatch):
    monkeypatch.setenv('GITHUB_EVENT_NAME', 'pull_request')
    monkeypatch.setattr(review.prior, 'cohort', lambda: pytest.fail('untrusted worker'))
    with pytest.raises(SystemExit, match='Protected worker'):
        review.main()


def test_worker_suppresses_reader_text_and_signals_failed_hold(review, monkeypatch, capsys):
    for key, pin in review.PINS.items():
        monkeypatch.setitem(review.PINS, key, pin._replace(size=8, digest=sha256(b'%PDF-abc').hexdigest()))
    for name, value in dict(GITHUB_JOB='replay-916', GITHUB_EVENT_NAME='push',
                            GITHUB_REF='refs/heads/main', GITHUB_SHA='1'*40).items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(review.logging, 'disable', lambda *_: None)
    monkeypatch.setattr(review.prior, 'cohort', lambda: _cases(review))
    monkeypatch.setattr(review.prior.StoreConfig, 'from_env', lambda: None)
    monkeypatch.setattr(review.prior, 'client_for', lambda _: None)
    monkeypatch.setattr(review.prior, 'EvidenceStore', lambda *args: None)
    monkeypatch.setattr(review.prior, 'verified_input', lambda *args: (b'%PDF-abc', {}))
    def inspect(content, pin):
        print('OCR PRIVATE')
        if pin.shard == 3:
            raise RuntimeError('PRIVATE CELL')
        return dict(pages=3)
    monkeypatch.setattr(review, '_inspect', inspect)
    assert review.main() == 1
    output = capsys.readouterr()
    assert output.err == '' and 'PRIVATE' not in output.out
    result = json.loads(output.out.removeprefix('candidate_image_evidence '))
    assert result['verified'] == 2 and result['measured'] == 1
    assert result['outcomes'][1]['blocked'] == 'geometry_or_optical_reader'


def test_optical_review_is_restricted_to_explicit_protected_push():
    from pathlib import Path
    flow = Path('.github/workflows/national-fiscal-audit.yml').read_text()
    assert flow.count("      - 'scripts/image_candidate_evidence.py'") == 2
    assert flow.count("python scripts/image_candidate_evidence.py") == 1
    replay = flow.split('  replay-916:')[1].split('  balance-922:')[0]
    assert "github.event_name == 'push' && github.ref == 'refs/heads/main'" in replay
    assert "environment: evidence-archive" in replay and "fetch-depth: 0" in replay
    assert replay.count("[images-52385071265]") == 3
    assert "dpkg-query -W tesseract-ocr tesseract-ocr-ita tesseract-ocr-eng" in replay
    assert replay.index("dpkg-query") < replay.index("EVIDENCE_BUCKET:")
    assert replay.index("python scripts/image_candidate_evidence.py") < replay.index("elif [[")
    assert "python scripts/recover_candidate_cells.py" in replay
    assert "python scripts/replay_structural_candidates.py" in replay
