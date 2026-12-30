"""Read-only, complete-cell recheck of the public 252-word-disagreement stratum in #1039."""
from collections import Counter, defaultdict
from contextlib import closing, redirect_stderr, redirect_stdout
from ctypes import c_double
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
import logging
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryFile
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pdfplumber
import pypdfium2 as pdfium

import fiscal_udine_grid as grid
from white_list_archive.parsers.multi_prefecture_tables import _clean


MARKER = "[udine-terms]"
METHOD = "udine_whole_cells_52421045221_v1"
REVIEW = "b3c62f86ab5ccf3021fc8e4d44e86f96dfe91230"
JOB = 162251667501
# Run 52449446110, attempt 1. Bind the complete published summary, including
# the prior measurement, the zero result, the grouped remainder and all vetoes.
PROFILE = "6d2835d9ca201c1c7e1a2431e56ef3f6bd2c0cd23b020d735ff98600e33d22df"
MEASURED = "dbcd56de09e55f5c0020084115db25ac6b69e973790871064487c3c5c5ed05d2"
STRATUM = ("other_name_text", "ambiguous")
_require = grid._require
prior = grid.prior
ud = grid.ud
_digest = prior.review.queue._digest
LIGATURE = re.compile(r"[\ufb00-\ufb06]")
ENCODING = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffd\ue000-\uf8ff]|\(cid:\d+\)")
CAUSES = {"ligature", "unmapped_character", "next_row_overlap", "appended_text", "shorter_text",
          "extra_word", "missing_word", "different_text"}
DECISIONS = {"primary_context", "primary_shared_word", "primary_column_overlap", "primary_adjacent_text",
             "primary_vertical_edge", "primary_calendar", "primary_non_unique", "primary_overlap",
             "repeated_signature", "literal_or_formal", "ligature", "unmapped_character", "source_glyph",
             "mupdf_glyph", "pdfium_glyph", "mupdf_cell", "pdfium_cell", "pdfium_field",
             "native_only_poppler", "native_only_raw", "unverified_neighbour", "exact"}


def _replay(store, case):
    """Reuse the one verified GET made by #1039. No second archived copy or write client."""
    saved = []
    pin = prior.PINS[case[:2]]

    def read(manifest):
        raw = store.read_verified(manifest)
        _require(not saved and len(raw) == pin.size and sha256(raw).hexdigest() == pin.sha)
        saved.append(raw)
        return raw

    client = SimpleNamespace(get_object=store.client.get_object, head_object=store.client.head_object)
    view = SimpleNamespace(config=store.config, client=client, read_verified=read)
    previous = grid._document(view, case)
    raw, = saved
    return previous, raw


def _targets(previous):
    report = dict(grid._report(previous), revision=REVIEW)
    _require(_digest(report) == PROFILE and report["measurement_sha256"] == MEASURED
             and report["breakdown"] == {"exact": {}, "pending": {"other_name_text/ambiguous": 252, "pooled": 111}})
    # Only the one previously disclosed class enters the new measurement.
    selected = {k: {r[0]: r[3:] for r in rows if r[1:3] == STRATUM} for k, rows in previous.items()}
    _require(sum(map(len, selected.values())) == 252)
    return selected


def _raw_poppler(raw, pages):
    """Poppler in content order. A segmentation control, not a second independent engine."""
    _require(raw.startswith(b"%PDF-") and len(raw) <= 8_000_000 and 0 < pages <= 400)
    with TemporaryFile() as out:
        subprocess.run(["pdftotext", "-raw", "-bbox", "-enc", "UTF-8", "-", "-"],
                       input=raw, stdout=out, stderr=subprocess.DEVNULL,
                       env=prior.SAFE_ENV, check=True, timeout=60)
        _require(0 < out.tell() <= 50_000_000)
        out.seek(0)
        data = out.read()
    _require(b"<!ENTITY" not in data)
    result = []
    for node in ET.fromstring(data).findall(".//{*}page"):
        width, height = float(node.get("width")), float(node.get("height"))
        _require(0 < width <= 5000 and 0 < height <= 5000)
        words = []
        for word in node.findall(".//{*}word"):
            box = [float(word.get(k)) for k in ("xMin", "yMin", "xMax", "yMax")]
            _require(len(words) < 20000 and all(math.isfinite(v) for v in box))
            words.append(dict(text=word.text or "", x0=box[0], top=box[1], x1=box[2], bottom=box[3]))
        result.append(prior.Page(width, height, words))
    _require(len(result) == pages)
    return result


@dataclass
class Band:
    top: float
    low: float
    high: float
    original_high: float
    groups: tuple
    values: tuple
    boxes: tuple
    edge: float
    valid: bool
    block: str
    spill: tuple

    @property
    def signature(self):
        return self.values[0], self.values[2]


def _bands(page):
    """Reserve the next row's full opening band. Never enlarge an old interval."""
    anchors = ud._listed_identifier_anchors(page.words)
    headings = ud._section_headings(page.words)
    rows = []
    for i, top in enumerate(anchors):
        lo, stop = ud._row_bounds(top, anchors, i, headings, page.height)
        hi = min(stop, anchors[i+1]-3.5) if i+1 < len(anchors) else stop
        included = [w for w in page.words if lo <= w["top"] < hi]
        def band(a, b):
            return [w for w in included if a <= ud._centre(w) < b]
        names, seat, column = band(45, 235), band(235, 470), band(490, 605)
        dates = sorted((w for w in band(590, 790) if ud._DATE_TOKEN.fullmatch(w["text"])), key=ud._centre)
        code = column[0]["text"] if len(column) == 1 else ""
        groups = (names, seat, column, *([d] for d in dates))
        values = (ud._text_in_band(included, 45, 235, lo, hi), ud._text_in_band(included, 235, 470, lo, hi),
                  code, *(w["text"] for w in dates))
        boxes = tuple(prior._rectangle(g, page) for g in groups)
        owned = {id(w) for group in groups for w in group}
        edge = min((w["x0"] for w in included if id(w) not in owned), default=page.width)
        block = ""
        if not (0 <= lo < top < hi <= page.height and len(dates) == 2 and values[0] and values[1]
                and ud._VALID_IDENTIFIER.fullmatch(code) and not any(lo <= y < hi for y, _ in headings)):
            block = "context"
        elif len(owned) != sum(map(len, groups)) or not all(boxes):
            block = "shared_word"
        elif any(a[2] >= b[0] for a, b in zip(boxes, boxes[1:])):
            block = "column_overlap"
        elif boxes[-1][2] + 3000 > round(edge*1000):
            block = "adjacent_text"
        elif not all(round(lo*1000) <= b[1] < b[3] <= round(hi*1000) for b in boxes):
            block = "vertical_edge"
        else:
            a, b = [prior.review.pdf._calendar(d["text"], "udine") for d in dates]
            if not (a and b and a <= b):
                block = "calendar"
        spill = tuple(w for w in page.words if hi <= w["top"] < stop and 45 <= ud._centre(w) < 235)
        rows.append(Band(top, lo, hi, stop, groups, values, boxes, edge, not block, block, spill))
    hits = Counter(row.signature for row in rows)
    uses = Counter(id(w) for row in rows for group in row.groups for w in group)
    rects = Counter(tuple(box) for row in rows for box in row.boxes if box)
    for row in rows:
        if row.valid and (hits[row.signature] != 1
                          or any(uses[id(w)] != 1 for group in row.groups for w in group)
                          or any(rects[tuple(b)] != 1 for b in row.boxes)):
            row.valid, row.block = False, "non_unique"
    return rows


def _near(row, source, other):
    """A two-way position match independent of row ordinal and text."""
    hits = [b for b in other if abs(b.top - row.top) <= 3]
    if len(hits) == 1 and sum(abs(a.top - hits[0].top) <= 3 for a in source) == 1:
        return hits[0]


def _same(a, b):
    return bool(a and b and a.valid and b.valid and a.values == b.values
                and all(prior._overlap(x, y) for x, y in zip(a.boxes, b.boxes, strict=True)))


def _cause(old, other, strict, source):
    """Differences are descriptive. No edited or reconstructed value can enter an agreement."""
    a, b = old.name, other.name
    glyphs = "".join(c["text"] for w in (*source.groups[0], *source.spill) for c in w["chars"])
    if LIGATURE.search(a+b+glyphs):
        return "ligature"
    if ENCODING.search(a+b+glyphs):
        return "unmapped_character"
    if strict.values[0] == a and strict.spill:
        return "next_row_overlap"
    if b.split()[:len(a.split())] == a.split():
        return "appended_text"
    if a.split()[:len(b.split())] == b.split():
        return "shorter_text"
    if Counter(a.split()) < Counter(b.split()):
        return "extra_word"
    if Counter(b.split()) < Counter(a.split()):
        return "missing_word"
    return "different_text"


def _cells(row):
    """Entire uninterrupted name-to-date strip, with dividers only inside measured gaps."""
    boundaries = [0]
    boundaries.extend((a[2]+b[0])//2 for a, b in zip(row.boxes, row.boxes[1:]))
    boundaries.append((row.boxes[-1][2] + round(row.edge*1000))//2)
    return tuple((left, round(row.low*1000), right, round(row.high*1000))
                 for left, right in zip(boundaries, boundaries[1:]))


def _mu_trace(page):
    result = defaultdict(list)
    for span in page.get_texttrace():
        dx, dy = span["dir"]
        visible = (span["type"] in (0, 1) and span["opacity"] > 0 and not span["wmode"]
                   and abs(dx-1) < .001 and abs(dy) < .001)
        for code, glyph, (x, y), _ in span["chars"]:
            _require(math.isfinite(x) and math.isfinite(y))
            if 0 <= code <= 0x10ffff and chr(code).isspace():
                continue
            result[round(y)].append((code if visible and glyph > 0 else None, x, y))
    _require(sum(map(len, result.values())) <= 250000)
    return result


def _pdfium_trace(layer, height):
    raw = pdfium.raw
    result = defaultdict(list)
    n = layer.count_chars()
    _require(0 < n <= 250000)
    for i in range(n):
        code = raw.FPDFText_GetUnicode(layer, i)
        if 0 <= code <= 0x10ffff and chr(code).isspace():
            continue
        x, y = c_double(), c_double()
        _require(raw.FPDFText_GetCharOrigin(layer, i, x, y))
        x, y = x.value, height - y.value
        _require(math.isfinite(x) and math.isfinite(y))
        valid = (code > 0 and raw.FPDFText_IsGenerated(layer, i) == 0
                 and raw.FPDFText_HasUnicodeMapError(layer, i) == 0)
        result[round(y)].append((code if valid else None, x, y))
    return result


def _glyphs(words, height):
    found = []
    for word in words:
        if "".join(c["text"] for c in word["chars"]) != word["text"]:
            return None
        for char in word["chars"]:
            token = char["text"]
            a, b, _, d, x, y = char["matrix"]
            if (len(token) != 1 or LIGATURE.search(token) or ENCODING.search(token) or token.isspace()
                    or a <= 0 or d <= 0 or abs(b) > .001 or not (math.isfinite(x) and math.isfinite(y))):
                return None
            found.append((ord(token), x, height-y))
    return found


def _agrees(glyphs, trace, box):
    """A bijection for all non-white glyphs in the whole cell, at 0.1 point per axis."""
    x0, y0, x1, y1 = (v/1000 for v in box)
    inside = [g for k in range(round(y0)-1, round(y1)+2)
              for g in trace.get(k, ()) if x0 <= g[1] < x1 and y0 <= g[2] < y1]
    if not glyphs or len(inside) != len(glyphs):
        return False
    used = set()
    for c, x, y in glyphs:
        matches = [i for i, (_, u, v) in enumerate(inside) if abs(x-u) <= .1 and abs(y-v) <= .1]
        if len(matches) != 1 or matches[0] in used or inside[matches[0]][0] != c:
            return False
        used.add(matches[0])
    return True


def _native(row, layer, textpage, traces, height, others=()):
    """Literal text on the full partition, plus every original tight rectangle."""
    cells = _cells(row)
    alternatives = [_cells(r) for r in others]
    for i, (words, value, box) in enumerate(zip(row.groups, row.values, cells, strict=True)):
        if LIGATURE.search(value) or any(LIGATURE.search(c["text"]) for w in words for c in w["chars"]):
            return "ligature"
        if ENCODING.search(value):
            return "unmapped_character"
        expected = _glyphs(words, height)
        if not expected:
            return "source_glyph"
        for k, trace in traces.items():
            if not _agrees(expected, trace, box):
                return k + "_glyph"
        for area in dict.fromkeys((box, *(r[i] for r in alternatives))):
            literal = grid._bounded(layer, height, area)
            extracted = textpage.extractTextbox(tuple(v/1000 for v in area))
            _require(len(extracted) <= 10000)
            if LIGATURE.search(literal + extracted):
                return "ligature"
            if ENCODING.search(literal + extracted):
                return "unmapped_character"
            if literal != value:
                return "pdfium_cell"
            if _clean(extracted) != value:
                return "mupdf_cell"
        for candidate in (row, *others):
            if grid._bounded(layer, height, candidate.boxes[i]) != value:
                return "pdfium_field"
    return None


def _neighbour(index, original, alternate, raw, native):
    """The old extra words must all belong to one explicitly confirmed adjacent opening."""
    b = alternate[index]
    if not b.spill or b.original_high <= b.high or index+1 == len(alternate):
        return False
    neighbour = alternate[index+1]
    if neighbour.low != b.high:
        return False
    first = _near(neighbour, alternate, original)
    third = _near(neighbour, alternate, raw)
    if not first or first.spill or not (
            _same(first, neighbour) and _same(first, third) and _same(neighbour, third)):
        return False
    def rect(word):
        return tuple(round(word[k]*1000) for k in ("x0", "top", "x1", "bottom"))
    for word in b.spill:
        if sum(item is word for item in neighbour.groups[0]) != 1:
            return False
        for independent in (first, third):
            if sum(item["text"] == word["text"] and prior._overlap(rect(item), rect(word))
                   for item in independent.groups[0]) != 1:
                return False
    return native(first, (neighbour, third)) is None


def _judge(position, source, logged, line, index, aligned, native):
    primary, secondary, raw = aligned
    if not line.valid:
        return "primary_" + line.block
    if line.values != source.values or line.boxes != source.boxes:
        return "primary_overlap"
    if (source.code != logged.code or line.signature != (source.name, source.code)
            or not prior._cell(position, *line.signature)):
        return "literal_or_formal"
    if (sum(row.signature == line.signature for row in primary) != 1
            or sum(row.signature == line.signature for row in secondary) > 1):
        return "repeated_signature"
    b = secondary[index]
    third = _near(line, primary, raw)
    matches = _same(line, b) and _same(line, third) and _same(b, third)
    barrier = native(line, (b, third) if matches else ())
    if barrier:
        return barrier
    if not _same(line, b):
        return "native_only_poppler"
    if not matches:
        return "native_only_raw"
    if not _neighbour(index, primary, secondary, raw, native):
        return "unverified_neighbour"
    return "exact"


def _page(p, page, other, raw, selected, layer, rendered, height):
    first, second = grid._rows(page), grid._rows(other)
    streams = tuple(_bands(data) for data in (page, other, raw))
    _require(len(first) == len(streams[0]) and len(second) == len(streams[1]))
    traces = dict(mupdf=_mu_trace(rendered), pdfium=_pdfium_trace(layer, height))
    textpage = rendered.get_textpage()
    def native(row, others):
        return _native(row, layer, textpage, traces, height, others)
    for pos in sorted(selected):
        i = pos[1]-1
        _require(pos[0] == p and 0 <= i < len(first))
        left = first[i]
        right = _near(left, first, second)
        _require(right and tuple(selected[pos]) == (left.boxes, right.boxes)
                 and grid._diagnose(left, right, other, False) == STRATUM[0])
        j, = [idx for idx, row in enumerate(second) if row is right]
        a, b = streams[0][i], streams[1][j]
        _require(_near(a, streams[0], streams[1]) is b)
        cause = _cause(left, right, b, a)
        repeated = any(sum(getattr(candidate, label) == getattr(row, label) and candidate.code == row.code
                           for candidate in rows) != 1
                       for row, rows in ((left, first), (right, second)) for label in ("name", "legacy_name"))
        decision = "repeated_signature" if repeated else _judge(pos, left, right, a, j, streams, native)
        if decision == "exact":
            _require(cause == "next_row_overlap")
        yield pos, cause, decision, _cells(a) if a.valid else (), b.boxes


def _document(body, key, targets):
    import pymupdf as fitz

    old, pin = prior.PINS[key], grid.PINS[key]
    _require(fitz.VersionBind == "1.26.6" and len(body) == old.size and sha256(body).hexdigest() == old.sha)
    pages = sorted({pos[0] for pos in targets})
    _require(all(1 <= p <= pin.pages for p in pages))
    if not pages:
        return []
    other, raw = prior._poppler(body, pin.pages), _raw_poppler(body, pin.pages)
    outcomes = []
    with (grid._PDFIUM, closing(pdfium.PdfDocument(body)) as document,
          fitz.open(stream=body, filetype="pdf") as native,
          pdfplumber.open(BytesIO(body), pages=pages) as pdf):
        _require(len(document) == len(native) == pin.pages and not native.is_repaired and not native.needs_pass
                 and pdfium.raw.FPDF_DocumentHasValidCrossReferenceTable(document) == 1
                 and pdfium.raw.FPDF_GetSecurityHandlerRevision(document) == -1)
        for p, page in zip(pages, pdf.pages, strict=True):
            _require(page.page_number == p and not page.rotation and len(page.chars) <= 250000)
            words = page.extract_words(x_tolerance=1, y_tolerance=2, use_text_flow=False,
                                       keep_blank_chars=False, return_chars=True)
            _require(len(words) <= 20000)
            source = prior.Page(page.width, page.height, words)
            selected = {pos: boxes for pos, boxes in targets.items() if pos[0] == p}
            mu = native[p-1]
            with closing(document[p-1]) as pdfpage, closing(pdfpage.get_textpage()) as layer:
                w, h = pdfpage.get_size()
                _require(not pdfpage.get_rotation() and not mu.rotation and 0 < w <= 5000 and 0 < h <= 5000
                         and all(abs(width-w) <= .25 and abs(height-h) <= .25 for width, height in (
                             (page.width, page.height), (mu.rect.width, mu.rect.height),
                             other[p-1][:2], raw[p-1][:2])))
                outcomes.extend(_page(p, source, other[p-1], raw[p-1], selected, layer, mu, h))
            page.close()
        _require(not native.is_repaired)
    _require(len(outcomes) == len(targets) and {r[0] for r in outcomes} == targets.keys())
    return outcomes


def _report(results):
    _require(results.keys() == grid.PINS.keys())
    rows = [r for key in grid.PINS for r in results[key]]
    _require(len(rows) == 252 and all(len({r[0] for r in group}) == len(group) for group in results.values())
             and all(r[1] in CAUSES and r[2] in DECISIONS and
                     (r[2] != "exact" or r[1] == "next_row_overlap") for r in rows))
    exact = sum(r[2] == "exact" for r in rows)
    pending = len(rows)-exact
    if (0 < pending < 10) or (0 < exact < 10):
        exact = pending = None
        breakdown = {"combined": grid._group(Counter(r[1] for r in rows))}
    else:
        breakdown = {"exact": grid._group(Counter(r[1] for r in rows if r[2] == "exact")),
                     "pending": grid._group(Counter(r[1]+"/"+r[2] for r in rows if r[2] != "exact"))}
    _require(sum(sum(v.values()) for v in breakdown.values()) == 252)
    digest = _digest([METHOD, PROFILE, JOB, [(grid.PINS[k].snapshot, results[k]) for k in grid.PINS]])
    return dict(method=METHOD, previous_revision=REVIEW, previous_job=JOB, previous_measurement=MEASURED,
                previous_verified=2520, original_holds=17, disputed=363, carried_pooled=111, inspected=252,
                exact=exact, pending=pending, breakdown=breakdown, measurement_sha256=digest, writes=0,
                promotions=0, bindings=0, approvals=0)


def run(store):
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            replay = {case[:2]: _replay(store, case) for case in grid._cohort()}
            targets = _targets({k: v[0] for k, v in replay.items()})
            return _report({k: _document(replay[k][1], k, targets[k]) for k in grid.PINS})
    finally:
        logging.disable(previous)


def _revision():
    sha = os.environ["GITHUB_SHA"]
    _require(prior.review._trusted(MARKER) and os.environ["GITHUB_REPOSITORY"] == prior.REPOSITORY)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    message = event["head_commit"]["message"]
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == prior.REPOSITORY
             and event["after"] == sha and message.split().count(MARKER) == message.count(MARKER) == 1)
    revisions = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                        timeout=10, stderr=subprocess.DEVNULL, env=prior.SAFE_ENV)
    _require(revisions.decode("ascii").splitlines() == [sha, sha])
    return sha


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    label = "udine_terms_52421045221"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            revision = _revision()
            cfg = StoreConfig.from_env()
            report = run(EvidenceStore(client_for(cfg), cfg))
            message = json.dumps(dict(report, revision=revision), sort_keys=True)
            _require(len(message) <= 16000)
    except Exception:
        print(label, "unavailable")
        return 1
    finally:
        logging.disable(previous)
    print(label, message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main() if not sys.argv[1:] else 1)
