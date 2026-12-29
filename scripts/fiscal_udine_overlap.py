"""Read-only Udine check. Reproduce #1048 before testing visible row separation."""
from collections import Counter, defaultdict
from contextlib import closing, redirect_stderr, redirect_stdout
from ctypes import c_double
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from itertools import combinations
import json
import logging
from math import ceil, floor, isfinite
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

from PIL import Image, ImageDraw

import fiscal_udine_terms as old

MARKER = "[udine-overlap]"
METHOD = "udine_visible_separation_52421045221_v1"
REVIEW = "237951c047428ea4a8c0e305ef1388351d5664cf"
JOB = 162297685826
PROFILE = "2f2c35558fe336ac80feff350ad2cd8ac2b3911fd349081e7dd161f54e3dc766"
MEASURED = "81c69ab1e0bdd09c4b7eed710bb76b239f1dd66b71d70e43ba9531acbf489d19"
SCALE = 8
DOCUMENT_SECONDS = 60
TOTAL_SECONDS = 900
grid, prior, pdfium = old.grid, old.prior, old.pdfium
_require, _digest = old._require, old._digest


class _Hold(Exception):
    """Missing local evidence leaves the whole position pending."""


def _check(ok):
    if not ok:
        raise _Hold


def _previous(results):
    report = dict(old._report(results), revision=REVIEW)
    _require(_digest(report) == PROFILE and report["measurement_sha256"] == MEASURED
             and report["exact"] == 0 and report["pending"] == report["inspected"] == 252
             and all(report[k] == 0 for k in ("approvals", "writes", "bindings", "promotions")))
    return report


def _unique(rows):
    """Recheck the conditions that follow the vertical-edge veto in #1048."""
    signatures = Counter(r.signature for r in rows)
    words = Counter(id(w) for r in rows for g in r.groups for w in g)
    boxes = Counter(tuple(box) for r in rows for box in r.boxes if box)
    def valid(row):
        if row.block not in ("", "vertical_edge") or len(row.groups) != 5:
            return False
        start, end = [prior.review.pdf._calendar(value, "udine") for value in row.values[-2:]]
        return (start and end and start <= end and signatures[row.signature] == 1
                and all(words[id(w)] == 1 for g in row.groups for w in g)
                and all(boxes[tuple(b)] == 1 for b in row.boxes))
    return valid


def _rows(position, streams, originals, eligible):
    """Find both adjacent anchors in every stream. No assignment by Poppler ordinal."""
    p, n = position
    first = streams[0]
    _check(n < len(first))
    i = n - 1
    pairs = []
    for rows, source, valid in zip(streams, originals, eligible, strict=True):
        a = old._near(first[i], first, rows)
        b = old._near(first[i+1], first, rows)
        _check(a and b and valid(a) and valid(b))
        j, = [j for j, r in enumerate(rows) if r is a]
        _check(j+1 < len(rows) and rows[j+1] is b and a.high == b.low)
        for k, band in enumerate((a, b), j):
            row = source[k]
            _check(row.top == band.top and row.code == band.values[2] and not row.extra
                   and row.values[1:] == band.values[1:] and row.boxes[1:] == band.boxes[1:]
                   and (band.spill or row.name == band.values[0]))
            for label in ("name", "legacy_name"):
                _check(sum(getattr(candidate, label) == getattr(row, label) and candidate.code == row.code
                           for candidate in source) == 1)
        pairs.append((a, b))

    for offset, line in enumerate(zip(*pairs, strict=True)):
        source = originals[0][i+offset]
        main = line[0]
        _check(not main.spill and main.values == source.values and main.boxes == source.boxes
               and prior._cell((p, n+offset), *main.signature))
        for j, k in combinations(range(3), 2):
            a, b = line[j], line[k]
            _check(old._near(a, streams[j], streams[k]) is b and a.values == b.values
                   and all(prior._overlap(x, y) for x, y in zip(a.boxes, b.boxes, strict=True)))

    def rect(word):
        return tuple(round(word[k]*1000) for k in ("x0", "top", "x1", "bottom"))
    _check(pairs[1][0].spill)
    for j, (a, b) in enumerate(pairs):
        for word in a.spill:
            _check(sum(w is word for w in b.groups[0]) == 1)
            for k, (_, neighbour) in enumerate(pairs):
                if j != k:
                    _check(sum(w["text"] == word["text"] and prior._overlap(rect(w), rect(word))
                               for w in neighbour.groups[0]) == 1)
    return tuple(zip(*pairs, strict=True))


def _contours(layer, textpage, height):
    """Independent tight character extents in page coordinates, indexed by origin."""
    left, right = defaultdict(list), defaultdict(list)
    raw = pdfium.raw
    _require(0 < layer.count_chars() <= 250000)
    for i in range(layer.count_chars()):
        code = raw.FPDFText_GetUnicode(layer, i)
        if 0 <= code <= 0x10ffff and chr(code).isspace():
            continue
        x, y = c_double(), c_double()
        _require(raw.FPDFText_GetCharOrigin(layer, i, x, y))
        x, y = x.value, height - y.value
        x0, y0, x1, y1 = layer.get_charbox(i)
        left[round(y)].append((code, x, y, (x0, height-y1, x1, height-y0)))
    for block in textpage.extractRAWDICT()["blocks"]:
        for line in block.get("lines", ()):
            for span in line["spans"]:
                for char in span["chars"]:
                    if char["c"].isspace():
                        continue
                    x, y = char["origin"]
                    code = ord(char["c"]) if len(char["c"]) == 1 and not char.get("synthetic") else None
                    right[round(y)].append((code, x, y, char["bbox"]))
    _require(sum(map(len, right.values())) <= 250000)
    return left, right


def _ink(line, contours, height):
    """Every source character must fit its own column in every partition."""
    cells = tuple(old._cells(row) for row in line)
    found = []
    for i, words in enumerate(line[0].groups):
        glyphs = old._glyphs(words, height)
        _check(glyphs)
        for code, x, y in glyphs:
            boxes = []
            for engine in contours:
                matches = [(c, box) for k in range(round(y)-1, round(y)+2)
                           for c, u, v, box in engine.get(k, ()) if abs(x-u) <= .1 and abs(y-v) <= .1]
                _check(len(matches) == 1 and matches[0][0] == code)
                box = matches[0][1]
                _check(all(isfinite(v) for v in box) and 0 <= box[1] < box[3] <= height
                       and all(s[i][0]/1000 < box[0] < box[2] < s[i][2]/1000 for s in cells))
                boxes.append(box)
            _check(prior._overlap(*(tuple(round(v*1000) for v in b) for b in boxes)))
            found.append(tuple(boxes))
    return found


def _seam(lo, hi):
    """One deterministic cut. Never search for a cut that produces preferred text."""
    cut = round((lo+hi)*SCALE/2)/SCALE
    _check(lo+.25 <= cut <= hi-.25)
    return cut


def _partition(lines, ink, pages):
    """Use only the original common interval. No word can change owner."""
    a, b = lines
    def top(line):
        return min(w["top"] for row in line for g in row.groups for w in g)
    def bottom(line):
        return max(w["top"] for row in line for g in row.groups for w in g)
    def limits(glyphs):
        return min(t[1] for g in glyphs for t in g), max(t[3] for g in glyphs for t in g)
    (start, end), (next_start, next_end) = map(limits, ink)
    y0 = _seam(max(r.low for r in a), min(start, top(a)))
    y1 = _seam(max(end, bottom(a), *(r.low for r in b)),
               min(next_start, top(b), *(r.original_high for r in a)))
    last = min(r.original_high for r in b)
    for row, page in zip(b, pages, strict=True):
        last = min(last, min((w["top"] for w in page.words if row.high <= w["top"] < last), default=last))
    y2 = _seam(max(next_end, bottom(b), min(r.high for r in b)-.75), last)
    _check(y0 < y1 < y2)
    result = []
    for line, lo, hi in ((a, y0, y1), (b, y1, y2)):
        current = []
        for row, page in zip(line, pages, strict=True):
            new = replace(row, low=lo, high=hi)
            edge = old._cells(new)[-1][2]/1000
            included = {id(w) for w in page.words if lo <= w["top"] < hi and w["x0"] < edge}
            _check(included == {id(w) for group in row.groups for w in group}
                   and not any(lo <= y < hi for y, _ in old.ud._section_headings(page.words)))
            current.append(new)
        result.append(tuple(current))
    return result


def _renders(pdfpage, mu, top, bottom):
    """Align the two pixel grids. Render a bounded strip, never the whole document."""
    import pymupdf as fitz

    width, height = pdfpage.get_size()
    w, h = ceil(width*SCALE), (bottom-top)*SCALE
    _require(0 <= top < bottom <= height and 0 < w*h <= 10_000_000)
    crop = (0, (ceil(height*SCALE)-bottom*SCALE)/SCALE, 0, top)
    with closing(pdfpage.render(scale=SCALE, crop=crop, grayscale=True, draw_annots=False,
                                may_draw_forms=False)) as bitmap:
        left = bitmap.to_pil().copy()
    pix = mu.get_pixmap(clip=fitz.Rect(0, top, width, bottom), dpi=72*SCALE,
                        colorspace=fitz.csGRAY, alpha=False, annots=False)
    _require(pix.x == 0 and pix.y == top*SCALE and pix.height == h and left.mode == "L"
             and left.size == (w, h) and abs(pix.width-w) <= 2)
    return left, Image.frombytes("L", (pix.width, pix.height), pix.samples)


def _visible(image, top, rows, ink, engine):
    """Reject any nonwhite separator pixel and any ink unaccounted for by a glyph."""
    def white(area):
        return image.crop(area).getextrema() == (255, 255)
    for line, glyphs in zip(rows, ink, strict=True):
        y0, y1 = [round((v-top)*SCALE) for v in (line[0].low, line[0].high)]
        dividers = {right*SCALE/1000 for row in line for _, _, right, _ in old._cells(row)}
        edge = ceil(max(dividers))+2
        _check(0 <= y0-2 < y1+2 <= image.height and 0 < edge <= image.width)
        _check(all(white((0, y-2, edge, y+2)) for y in (y0, y1)))
        _check(all(white((floor(x)-2, y0, ceil(x)+2, y1)) for x in dividers))
        strip = image.crop((0, y0, edge, y1))
        draw = ImageDraw.Draw(strip)
        for boxes in glyphs:
            x0, a, x1, b = boxes[engine]
            l, u, r, d = (floor(x0*SCALE), floor((a-top)*SCALE), ceil(x1*SCALE), ceil((b-top)*SCALE))
            _check(0 <= l < r <= edge and y0 <= u < d <= y1 and not white((l, u, r, d)))
            draw.rectangle((l-2, u-y0-2, r+1, d-y0+1), fill=255)
        _check(strip.getextrema() == (255, 255))


def _graphics(mu, rows):
    """Pixel evidence cannot exclude e.g. white paint hiding only half a letter."""
    def overlaps(a, b):
        return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])
    field = (0, rows[0][0].low, max(old._cells(row)[-1][2] for line in rows for row in line)/1000,
             rows[1][0].high)
    _check(not any(overlaps(annot.rect, field) for annot in mu.annots()))
    _check(not any(overlaps(widget.rect, field) for widget in mu.widgets()))
    painted = []
    for kind, rect in mu.get_bboxlog():
        if not overlaps(rect, field):
            continue
        if kind in ("fill-text", "stroke-text"):
            painted.append(rect)
        else:
            _check(kind == "fill-path" and not any(overlaps(rect, ink) for ink in painted))


def _prove(lines, pages, layer, pdfpage, mu, flags, traces, contours, height):
    import pymupdf as fitz

    ink = [_ink(line, contours, height) for line in lines]
    rows = _partition(lines, ink, pages)
    _graphics(mu, rows)
    # Full-page contours guard against a foreign character extending into
    # either row, even when its origin is outside the region read below.
    for line, glyphs in zip(rows, ink, strict=True):
        edge = max(old._cells(row)[-1][2] for row in line)/1000
        for engine, trace in enumerate(contours):
            touching = Counter(tuple(box) for items in trace.values() for _, _, _, box in items
                               if box[0] < edge and box[2] > 0 and box[1] < line[0].high and box[3] > line[0].low)
            _check(touching == Counter(tuple(g[engine]) for g in glyphs))
    # extractTextbox scans its whole text page for each cell. Keep a margin
    # beyond both certified white separators, with no clipping between cells.
    area = fitz.Rect(0, max(0, rows[0][0].low-3), mu.rect.width, min(height, rows[1][0].high+3))
    textpage = mu.get_textpage(clip=area, flags=flags)
    for line in rows:
        _check(old._native(line[0], layer, textpage, traces, height, line[1:]) is None)
        for alt in line[1:]:
            for words, cell in zip(line[0].groups, old._cells(alt), strict=True):
                glyphs = old._glyphs(words, height)
                _check(all(old._agrees(glyphs, trace, cell) for trace in traces.values()))
    top, bottom = floor(rows[0][0].low)-1, ceil(rows[1][0].high)+1
    _check(0 <= top < bottom <= height)
    for engine, image in enumerate(_renders(pdfpage, mu, top, bottom)):
        _visible(image, top, rows, ink, engine)
    return tuple(tuple(old._cells(row) for row in line) for line in rows)


def _page(p, pages, selected, layer, pdfpage, mu, height):
    import pymupdf as fitz

    streams = tuple(map(old._bands, pages))
    originals = tuple(map(grid._rows, pages))
    eligible = tuple(map(_unique, streams))
    _require(all(len(a) == len(b) for a, b in zip(streams, originals, strict=True)))
    traces = dict(mupdf=old._mu_trace(mu), pdfium=old._pdfium_trace(layer, height))
    flags = fitz.TEXTFLAGS_TEXT | fitz.TEXT_ACCURATE_BBOXES | fitz.TEXT_ACCURATE_ASCENDERS
    contours = _contours(layer, mu.get_textpage(flags=flags), height)
    first, second, _ = originals
    for pos in sorted(selected):
        i = pos[1]-1
        _require(pos[0] == p and 0 <= i < len(first))
        left = first[i]
        right = old._near(left, first, second)
        _require(right and tuple(selected[pos]) == (left.boxes, right.boxes)
                 and grid._diagnose(left, right, pages[1], False) == old.STRATUM[0])
        try:
            lines = _rows(pos, streams, originals, eligible)
            cells = _prove(lines, pages, layer, pdfpage, mu, flags, traces, contours, height)
        except _Hold:
            cells = ()
        yield pos, cells


def _document(body, key, targets):
    import pymupdf as fitz

    deadline = monotonic()+DOCUMENT_SECONDS
    old_pin, pin = prior.PINS[key], grid.PINS[key]
    _require(fitz.VersionBind == "1.26.6" and len(body) == old_pin.size and sha256(body).hexdigest() == old_pin.sha)
    pages = sorted({pos[0] for pos in targets})
    _require(all(1 <= p <= pin.pages for p in pages))
    if not pages:
        return []
    other = prior._poppler(body, pin.pages)
    _require(monotonic() < deadline)
    raw = old._raw_poppler(body, pin.pages)
    _require(monotonic() < deadline)
    outcomes = []
    with (grid._PDFIUM, closing(pdfium.PdfDocument(body)) as document,
          fitz.open(stream=body, filetype="pdf") as native,
          old.pdfplumber.open(BytesIO(body), pages=pages) as pdf):
        _require(len(document) == len(native) == pin.pages and not native.is_repaired and not native.needs_pass
                 and pdfium.raw.FPDF_DocumentHasValidCrossReferenceTable(document) == 1
                 and pdfium.raw.FPDF_GetSecurityHandlerRevision(document) == -1)
        for p, page in zip(pages, pdf.pages, strict=True):
            _require(monotonic() < deadline and page.page_number == p and not page.rotation
                     and len(page.chars) <= 250000)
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
                sources = (source, other[p-1], raw[p-1])
                for result in _page(p, sources, selected, layer, pdfpage, mu, h):
                    _require(monotonic() < deadline)
                    outcomes.append(result)
            page.close()
        _require(not native.is_repaired)
    _require(monotonic() < deadline and len(outcomes) == len(targets)
             and {r[0] for r in outcomes} == targets.keys())
    return outcomes


def _verify_cells(cells):
    """Only two contiguous five-cell rows witnessed in all three partitions."""
    _require(isinstance(cells, tuple) and len(cells) == 2)
    last = None
    for line in cells:
        _require(isinstance(line, tuple) and len(line) == 3)
        levels = set()
        for group in line:
            _require(isinstance(group, tuple) and len(group) == 5)
            edge = 0
            for box in group:
                _require(isinstance(box, tuple) and len(box) == 4 and all(type(v) is int for v in box))
                x0, y0, x1, y1 = box
                _require(edge == x0 < x1 <= 5_000_000 and 0 <= y0 < y1 <= 5_000_000)
                levels.add((y0, y1))
                edge = x1
        _require(len(levels) == 1)
        lo, hi = levels.pop()
        _require(last is None or lo == last)
        last = hi


def _report(previous, targets, results):
    _require(_digest(previous) == PROFILE and targets.keys() == results.keys() == grid.PINS.keys())
    exact = 0
    for key, rows in results.items():
        _require(len(rows) == len(targets[key]) and {pos for pos, _ in rows} == targets[key].keys())
        for _, cells in rows:
            if cells:
                _verify_cells(cells)
                exact += 1
            else:
                _require(cells == ())
    _require(sum(map(len, results.values())) == 252)
    pending = 252-exact
    # A total above the previously visible 235 would necessarily disclose
    # participation of the pooled remainder. Also suppress a small difference.
    if 0 < exact < 10 or exact > 235 or 0 < 235-exact < 10:
        exact = pending = None
    digest = _digest([METHOD, PROFILE, JOB, [(grid.PINS[k].snapshot, results[k]) for k in grid.PINS]])
    return dict(method=METHOD, previous_job=JOB, previous=previous, inspected=252, exact=exact,
                pending=pending, measurement_sha256=digest, writes=0, promotions=0, bindings=0, approvals=0)


def run(store):
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    deadline = monotonic()+TOTAL_SECONDS
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            replay = {}
            for case in grid._cohort():
                _require(monotonic() < deadline and case[:2] not in replay)
                replay[case[:2]] = old._replay(store, case)
            targets = old._targets({k: v[0] for k, v in replay.items()})
            original = {}
            for k in grid.PINS:
                _require(monotonic() < deadline)
                original[k] = old._document(replay[k][1], k, targets[k])
            before = _previous(original)
            results = {}
            for k in grid.PINS:
                _require(monotonic() < deadline)
                results[k] = _document(replay[k][1], k, targets[k])
            _require(monotonic() < deadline)
            return _report(before, targets, results)
    finally:
        logging.disable(previous)


def _revision():
    sha = os.environ["GITHUB_SHA"]
    _require(prior.review._trusted(MARKER) and os.environ["GITHUB_REPOSITORY"] == prior.REPOSITORY)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    message = event["head_commit"]["message"]
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == prior.REPOSITORY
             and event["after"] == sha and message.split().count(MARKER) == message.count(MARKER) == 1
             and old.MARKER not in message and grid.MARKER not in message)
    revisions = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                        timeout=10, stderr=subprocess.DEVNULL, env=prior.SAFE_ENV)
    _require(revisions.decode("ascii").splitlines() == [sha, sha])
    return sha


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    label = "udine_overlap_52421045221"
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
