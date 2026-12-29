"""Private, read-only optical diagnostics for two exact holds of 52385071265-1."""
from collections import Counter, defaultdict
from contextlib import closing, redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
import logging
import math
import os
import re
import selectors
import subprocess
import time
from typing import NamedTuple

import pdfplumber
import pypdfium2

import review_candidate_receipts as prior
from white_list_archive.publishing.companies import valid_number
from white_list_archive.semantic.fiscal_audit import valid_cf


# Exact discovery hypotheses from prior.cohort(), never an assignment of population.
# PDF image/text/table observations from job 162057742269.
class Pin(NamedTuple):
    shard: int
    stage: str
    error: str
    population: str
    size: int
    digest: str
    text_pages: int


PINS = {
    'pordenone-provincial-applicants': Pin(2, 'registered_reader', 'RuntimeError', 'applicant',
        138387, '60c1dcffc2e28a8e6ab898010920a8c4fa404febe24cc0b9c38a0754798f7d6d', 0),
    'parma-operational': Pin(3, 'record_contract', 'ValueError', 'operational_mixed',
        1390050, '6464d51a9ca2cb5bb940c24811244189d7e8bf363a17a21d4724f64c28bccea1', 1),
}
MAX_TSV = 384_000
MAX_PNG = 6_000_000
MAX_WORDS = 2_500
CONFIDENCE = 85
TIMEOUT = 22
_TSV_HEADER = 'level page_num block_num par_num line_num word_num left top width height conf text'


class Word(NamedTuple):
    text: str
    box: tuple
    line: tuple
    confidence: float


def _ocr(png, language, mode, dpi):
    """Linux Actions only. No path, inherited credentials, disk output or unbounded pipe."""
    if not 0 < len(png) <= MAX_PNG or (language, mode) not in {('ita', 6), ('eng', 11)}:
        raise ValueError('OCR limits')
    args = ['tesseract', 'stdin', 'stdout', '-l', language, '--psm', str(mode),
            '--dpi', str(dpi), '-c', 'tessedit_create_tsv=1']
    env = {'PATH': os.defpath, 'LANG': 'C.UTF-8', 'OMP_THREAD_LIMIT': '1'}
    # An anonymous input prevents a writer/reader deadlock on multi-megabyte PNGs.
    with os.fdopen(os.memfd_create('ocr'), 'w+b') as source, selectors.DefaultSelector() as selector:
        source.write(png)
        source.seek(0)
        data = bytearray()
        deadline = time.monotonic() + TIMEOUT
        with subprocess.Popen(args, stdin=source, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, env=env) as process:
            try:
                selector.register(process.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise TimeoutError('OCR timeout')
                    block = os.read(process.stdout.fileno(), min(MAX_TSV + 1 - len(data), 65536))
                    if not block:
                        break
                    data.extend(block)
                    if len(data) > MAX_TSV:
                        raise ValueError('OCR output bound')
                if process.wait(timeout=max(0, deadline - time.monotonic())):
                    raise ValueError('OCR unavailable')
            finally:
                if process.poll() is None:
                    process.kill()
    return data.decode('utf-8')


def _words(tsv, width, height):
    lines = tsv.splitlines()
    if (not lines or len(lines) > 6000 or lines[0].split() != _TSV_HEADER.split()
            or len(tsv) > MAX_TSV):
        raise ValueError('TSV structure')
    seen = set()
    words = []
    pages = 0
    for line in lines[1:]:
        cells = line.split('\t')
        if len(cells) != 12:
            raise ValueError('TSV columns')
        level, page, block, para, line_no, index, left, top, w, h = map(int, cells[:10])
        if page != 1 or level not in range(1, 6):
            raise ValueError('TSV page')
        if level == 1:
            if (left, top, w, h) != (0, 0, width, height):
                raise ValueError('TSV dimensions')
            pages += 1
        if level != 5:
            continue
        confidence = float(cells[10])
        key = (block, para, line_no, index)
        if (min(key) < 1 or key in seen or len(seen) >= MAX_WORDS or not 0 <= confidence <= 100
                or min(left, top) < 0 or min(w, h) <= 0 or left + w > width or top + h > height
                or len(cells[11]) > 200):
            raise ValueError('TSV position')
        seen.add(key)
        if cells[11].strip():
            words.append(Word(cells[11], (left, top, left+w, top+h), key[:3], confidence))
    if pages != 1:
        raise ValueError('TSV page count')
    return words


def _overlap(a, b):
    """Intersection over union in the same raster coordinates."""
    l, t, r, d = a
    x, y, z, w = b
    area = max(0, min(r, z) - max(l, x)) * max(0, min(d, w) - max(t, y))
    return area / ((r-l)*(d-t) + (z-x)*(w-y) - area)


def _shared(primary, other):
    """One-to-one matches. A single counterpart cannot support two readings."""
    by_text = defaultdict(list)
    for i, word in enumerate(other):
        if word.confidence >= CONFIDENCE:
            by_text[word.text.casefold()].append(i)
    matches = {}
    uses = Counter()
    for i, word in enumerate(primary):
        if word.confidence < CONFIDENCE:
            continue
        hits = [j for j in by_text[word.text.casefold()] if _overlap(word.box, other[j].box) >= .6]
        uses.update(hits)
        if len(hits) == 1:
            matches[i] = hits[0]
    return {i for i, j in matches.items() if uses[j] == 1}


def _signals(words, selected):
    """Use only contiguous words from the same line. Never reconstruct split identifiers."""
    result = defaultdict(list)
    for i, word in enumerate(words):
        if i not in selected:
            continue
        single = word.text.casefold().strip(".,:;()")
        if single in {'circolare', 'oggetto', 'modulo', 'dichiarazione', 'istruzioni',
                      'prefettura', 'elenco', 'iscritte', 'richiedenti', 'istanza'}:
            result[single].append(word.box)
        if single in {'denominazione', 'impresa', 'ditta'}:
            result['name_label'].append(word.box)
        if i == 0 or i-1 not in selected or words[i-1].line != word.line:
            continue
        previous = words[i-1]
        l, t, r, d = previous.box
        x, y, z, w = word.box
        if x < l or x-r > 2 * max(d-t, w-y) or min(d, w) <= max(t, y):
            continue
        pair = (previous.text.casefold().strip('.,:;()'), single)
        kind = {('white', 'list'): 'white_list', ('ragione', 'sociale'): 'name_label',
                ('codice', 'fiscale'): 'fiscal_label', ('partita', 'iva'): 'fiscal_label'}.get(pair)
        if kind:
            result[kind].append((l, min(t, y), z, max(d, w)))
    return result


def _classify(primary, other):
    shared = _shared(primary, other)
    high = {i for i, word in enumerate(primary) if word.confidence >= CONFIDENCE}
    counts = Counter(italian_words=len(primary), comparison_words=len(other),
                     low_confidence=len(primary)-len(high), high_without_match=len(high)-len(shared),
                     shared_words=len(shared), unreadable_pages=int(not primary or not other))
    # A low score or disagreement remains visible as uncertainty, never as absence.
    for prefix, selected in (('observed_', range(len(primary))), ('agreed_', shared)):
        cues = _signals(primary, selected)
        for key in cues:
            counts[prefix + key + '_pages'] += 1
        notice = any(k in cues for k in ('circolare', 'oggetto', 'modulo', 'dichiarazione', 'istruzioni'))
        counts[prefix + 'notice_pages'] += int(notice)
        pairs = 0
        for a in cues['name_label']:
            for b in cues['fiscal_label']:
                if a[2] <= b[0] and min(a[3], b[3]) > max(a[1], b[1]):
                    pairs += 1
                    fiscal = b
        counts[prefix + 'heading_pairs'] += pairs
        counts[prefix + 'ambiguous_heading_pages'] += int(pairs > 1)
        counts[prefix + 'mixed_clue_pages'] += int(notice and bool(pairs))
        if pairs == 1:
            l, _, r, d = fiscal
            # This is only a count of formally plausible tokens in a vertical
            # band. Never pair a name, assign an identifier type or expose a value.
            counts[prefix + 'formal_tokens_in_band'] += sum(
                word.box[1] >= d and l <= (word.box[0]+word.box[2])/2 < r
                and (valid_number(word.text) or valid_cf(word.text.upper()))
                for i, word in enumerate(primary) if i in selected)
    return counts


def _native(page, width, height, primary):
    """The presence of PDF characters does not prove that they are visible."""
    layer = []
    sx, sy = width / page.width, height / page.height
    for word in page.extract_words():
        if len(layer) >= MAX_WORDS:
            raise ValueError('Native text bound')
        box = word['x0']*sx, word['top']*sy, word['x1']*sx, word['bottom']*sy
        if box[2] > box[0] and box[3] > box[1]:
            layer.append(Word(word['text'], box, (), 100))
    return Counter(native_words=len(layer), native_matches=len(_shared(primary, layer)))


def _render(page, view):
    width, height = page.width, page.height
    if (not 180 <= width <= 1500 or not 180 <= height <= 1500
            or any(abs(float(a) - float(b)) > 1 for a, b in zip(view.get_size(), (width, height), strict=True))
            or not 1 <= len(page.images) <= 64
            or sum(w*h for w, h in (image['srcsize'] for image in page.images)) > 32_000_000
            or len(page.chars) > 16000 or page.find_tables()):
        raise ValueError('Frozen image geometry')
    scale = min(3, 3000 / max(width, height), math.sqrt(5_900_000 / (width * height)))
    with closing(view.render(scale=scale, grayscale=True, may_draw_forms=False)) as bitmap:
        w, h = bitmap.width, bitmap.height
        if not (0 < w <= 3000 and 0 < h <= 3000 and w*h <= 6_000_000):
            raise ValueError('Raster geometry')
        with bitmap.to_pil() as image, io.BytesIO() as data:
            image.save(data, format='PNG')
            if not 0 < data.tell() <= MAX_PNG:
                raise ValueError('Raster size')
            return data.getvalue(), w, h, round(scale*72)


def _inspect(content, pin):
    counts = Counter()
    with pdfplumber.open(io.BytesIO(content)) as pages, pypdfium2.PdfDocument(content) as views:
        if len(pages.pages) != 3 or len(views) != 3:
            raise ValueError('Page count')
        for n, page in enumerate(pages.pages):
            with closing(views[n]) as view:
                png, w, h, dpi = _render(page, view)
                counts['rotation_pages'] += int(view.get_rotation() != 0)
            counts['text_pages'] += int(bool(page.chars))
            primary = _words(_ocr(png, 'ita', 6, dpi), w, h)
            other = _words(_ocr(png, 'eng', 11, dpi), w, h)
            if page.chars:
                counts.update(_native(page, w, h, primary))
            page.close()
            counts.update(_classify(primary, other))
            counts['pages'] += 1
    if (counts['text_pages'] != pin.text_pages or counts['pages'] != 3 or
            counts['italian_words'] != sum(counts[k] for k in
                ('low_confidence', 'high_without_match', 'shared_words'))):
        raise ValueError('Incomplete image review')
    return dict(counts)


def _cases(cohort):
    if len(cohort) != 14:
        raise ValueError('Incomplete frozen cohort')
    selected = {}
    for case in cohort:
        shard, job, identity, stage, error = case
        key = identity['source_series_hypothesis']
        if key not in PINS:
            continue
        pin = PINS[key]
        owner = key.split('-')[0]
        if (key in selected or (shard, stage, error) != (pin.shard, pin.stage, pin.error)
                or job['authority_key'] != owner or job['config']['source_key'] != key
                or job['config']['register_key'] != owner + '-ordinary'
                or job['config']['population_scope'] != pin.population
                or identity['document_sha256'] != pin.digest or identity['document_bytes'] != pin.size
                or identity['capture_source_key'] != owner + '-robot-discovery'
                or identity['source_reference_date'] is not None or identity['publication_approved'] is not False):
            raise ValueError('Cohort drift')
        selected[key] = case
    if selected.keys() != PINS.keys():
        raise ValueError('Missing image hold')
    return selected


def audit(store, cohort):
    """No new captures, persisted output, SQL, registration or publication decisions."""
    selected = _cases(cohort)
    outcomes = []
    verified = measured = 0
    for key, case in selected.items():
        pin = PINS[key]
        row = dict(hypothesis=key, job=prior.WINDOWS[pin.shard][0], review_required=True)
        outcomes.append(row)
        stage = 'receipt_or_original'
        try:
            content, _ = prior.verified_input(store, *case)
            if (len(content) != pin.size or sha256(content).hexdigest() != pin.digest
                    or not content.startswith(b'%PDF-')):
                raise ValueError('Different original')
            verified += 1
            stage = 'geometry_or_optical_reader'
            row['counts'] = _inspect(content, pin)
            measured += 1
        except Exception:
            # Never include parser, OCR, archive or subprocess error strings.
            row['blocked'] = stage
    return dict(scope='candidate_image_evidence_52385071265_1', verified=verified,
                measured=measured, outcomes=outcomes, promotions=0, retained_pairs=0,
                binding_approved=False, edition_verified=False, publication_approved=False)


def main():
    if (os.getenv('GITHUB_JOB') != 'replay-916' or os.getenv('GITHUB_REF') != 'refs/heads/main'
            or os.getenv('GITHUB_EVENT_NAME') != 'push'
            or not re.fullmatch('[0-9a-f]{40}', os.getenv('GITHUB_SHA', ''))):
        raise SystemExit('Protected worker only')
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, 'w') as stream, redirect_stdout(stream), redirect_stderr(stream):
            cohort = prior.cohort()
            cfg = prior.StoreConfig.from_env()
            result = audit(prior.EvidenceStore(prior.client_for(cfg), cfg), cohort)
            message = json.dumps(result, sort_keys=True)
            if len(message) > 6000:
                raise ValueError('Aggregate bound')
    except Exception:
        print('candidate_image_evidence unavailable')
        return 1
    print('candidate_image_evidence', message)
    return int(result['measured'] != 2)


if __name__ == '__main__':
    raise SystemExit(main())
