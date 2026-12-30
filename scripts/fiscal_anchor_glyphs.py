"""One-shot private glyph witness for the already bounded anchors of #1044.

No archive, document-opening or name API. The caller retains its original
diagnosis regardless of the outcome of this optional comparison.
"""
from collections import Counter
from ctypes import byref, c_double
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
import math
import re

import fiscal_name_boundaries as previous


SCOPE = "name_anchors_162269279655"
PIN = "2a81257f9ce678e4d071b47717eebff8c6ce2b53fe24b570136efc00209455ef"
AV = previous.prior.avellino
LAYOUTS = {"avellino-listed": AV._LISTED, "avellino-applicants": AV._APPLICANTS}
REGGIO = previous.RE
SOURCES = {*LAYOUTS, REGGIO}
MAX_CHARS = 96


class _Hold(Exception):
    """Known limitation of a bounded comparison. Never retain document text."""


def _check(test, reason="boundary_review"):
    if not test:
        raise _Hold(reason)


def _box(box):
    _check(box and len(box) == 4 and all(math.isfinite(x) for x in box))
    x, y, z, t = box
    _check(x < z and y < t)
    return tuple(box)


def _touches(box, area):
    x, y, z, t = box
    _check(all(math.isfinite(v) for v in box) and x <= z and y <= t)
    l, u, r, b = area
    return x < r and z > l and y < b and t > u


def _inside(box, area):
    x, y, z, t = box
    l, u, r, b = area
    return l < x <= z < r and u < y <= t < b


def _coords(word):
    return tuple(word[k] for k in ("x0", "top", "x1", "bottom"))


def _field_boxes(source, page, other, third, readings, table):
    """Restrict the observer to fiscal and date slots before accessing any words."""
    previous._frame(other, third)
    x0, y0, x1, y1 = third.get_bbox()
    _check(not page.rotation and page.page_number == other.number + 1 and page.bbox[:2] == (0, 0)
           and other.rect.x0 == other.rect.y0 == 0
           and abs(page.width - other.rect.width) <= .5 and abs(page.height - other.rect.height) <= .5)
    width = min(page.width, other.rect.width, x1 - x0)
    height = min(page.height, other.rect.height, y1 - y0)
    boxes = tuple(_box(row[1]) for row in readings)
    _check(all(0 <= l < r <= width and 0 <= t < b <= height for l, t, r, b in boxes))
    if source == REGGIO:
        _check(len(boxes) == 1 and table is not None and table.page is page)
        expected = previous.prior.DOCUMENTARY[REGGIO][0]
        matches = [(r, j) for r, row in enumerate(table.rows, 1) for j, cell in enumerate(row.cells)
                   if cell and _touches(cell, boxes[0])]
        _check(len(matches) == 1)
        row, col = matches[0]
        _check((page.page_number, row) in expected and col == 4)
        cells = table.rows[row - 1].cells
        _check(len(cells) == 9 and cells[4] == boxes[0] and all(cells[j] for j in (3, 5)))
        # Require the date cell to have its own row and column boundaries.
        l, top, r, bottom = boxes[0]
        _check(abs(cells[3][2] - l) <= .5 and abs(cells[5][0] - r) <= .5
               and all(abs(cells[j][1] - top) <= .5 and abs(cells[j][3] - bottom) <= .5 for j in (3, 5)))
    else:
        layout = LAYOUTS[source]
        _check(table is None and len(boxes) == 2 and boxes[0][1::2] == boxes[1][1::2])
        for col, box in zip((1, -2 if layout is AV._LISTED else -1), boxes, strict=True):
            _, left, right = layout.columns[col]
            if col == -1:
                right = min(right, width)
            _check(box[::2] == (left, right))
    return boxes


@dataclass(frozen=True)
class _View:
    # Each entry is (literal code point, horizontal and vertical text origin).
    glyphs: tuple
    rendered: str
    synthetic: bool = False
    terminal: bool = False

    @property
    def printed(self):
        return "".join(g[0] for g in self.glyphs)


def _selected(items, area):
    """Use only the geometry of external or intersecting items."""
    result = []
    for item in items:
        box = _coords(item)
        if _touches(box, area):
            _check(_inside(box, area))
            result.append(item)
    return result


def _miner(page, area, documentary):
    from pdfplumber import utils

    chars = _selected(page.chars, area)
    _check(0 < len(chars) <= MAX_CHARS, "glyph_review")
    glyphs = []
    for c in chars:
        xx, xy, yx, yy, x, y = c["matrix"]
        _check(c["upright"] and xx > 0 and yy > 0 and xy == yx == 0
               and c["x1"] > c["x0"] and c["bottom"] > c["top"], "glyph_review")
        glyphs.append((c["text"], x, page.height - y))
    if documentary:
        rendered = utils.extract_text(chars)
    else:
        words = utils.extract_words(chars, use_text_flow=False, keep_blank_chars=False, x_tolerance=2, y_tolerance=3)
        l, top, r, bottom = area
        rendered = AV._text_in_band(words, l, r, top, bottom)
    return _View(tuple(glyphs), rendered)


def _mupdf(other, area):
    import fitz

    flags = fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES
    raw = other.get_text("rawdict", clip=area, flags=flags, sort=False)
    glyphs, lines, synthetic = [], [], False
    for block in raw["blocks"]:
        _check(block["type"] == 0, "glyph_review")
        for line in block["lines"]:
            _check(tuple(line["dir"]) == (1, 0) and line["wmode"] == 0, "glyph_review")
            chars = []
            for span in line["spans"]:
                for char in span["chars"]:
                    _check(_inside(char["bbox"], area))
                    value = char["c"]
                    chars.append(value)
                    if char.get("synthetic") is True:
                        _check(value == " ", "glyph_review")
                        synthetic = True
                    else:
                        _check(char.get("synthetic") is False, "glyph_review")
                        glyphs.append((value, *char["origin"]))
            if chars:
                lines.append("".join(chars))
    return _View(tuple(glyphs), "\n".join(lines), synthetic)


def _pdfium(third, text, area):
    import pypdfium2 as pdfium

    raw = pdfium.raw
    x0, _, _, y1 = third.get_bbox()
    glyphs, chars, marks, synthetic = [], [], [], False
    count = text.count_chars()
    _check(0 < count <= 200_000, "glyph_review")
    for i in range(count):
        x, y, u, v = text.get_charbox(i)
        box = (x - x0, y1 - v, u - x0, y1 - y)
        if not _touches(box, area):
            continue
        _check(_inside(box, area))
        _check(raw.FPDFText_HasUnicodeMapError(text, i) == 0 and raw.FPDFText_IsHyphen(text, i) == 0,
               "glyph_review")
        value = chr(raw.FPDFText_GetUnicode(text, i))
        generated = raw.FPDFText_IsGenerated(text, i)
        chars.append(value)
        marks.append((i, box, generated))
        if generated == 1:
            _check(x == u and y == v and value in (" ", "\r", "\n"), "glyph_review")
            synthetic |= value == " "
        else:
            # Encoded spaces can be flat. Width and the engine's provenance
            # bit distinguish them from invented point-size separators.
            _check(generated == 0 and x < u and (y < v or value == " "), "glyph_review")
            cx, cy = c_double(), c_double()
            _check(raw.FPDFText_GetCharOrigin(text, i, byref(cx), byref(cy)) == 1, "origin_review")
            glyphs.append((value, cx.value - x0, y1 - cy.value))
    # PDFium can expose an end-of-line token only in its character stream.
    # Prove both generated points, their common location and the exact range.
    # Never trim either transcript or accept a missing printed mark.
    terminal = False
    if len(marks) >= 3 and chars[-2:] == ["\r", "\n"]:
        n, point, generated = marks[-2]
        terminal = (generated == 1 and marks[-1] == (n + 1, point, 1)
                    and marks[-3][0] == n - 1 and marks[-3][2] == 0
                    and text.get_text_range(n, count=2, errors="strict") == "\r\n")
    return _View(tuple(glyphs), "".join(chars), synthetic, terminal)


def _shape(value, kind):
    if kind == "code":
        # The previous Avellino check requires a single literal checked number.
        return previous.companies.valid_number(value)
    match = re.fullmatch(r"([0-9]{1,2})([./-])([0-9]{1,2})\2([0-9]{4})", value)
    if not match:
        return False
    try:
        date(int(match[4]), int(match[3]), int(match[1]))
    except ValueError:
        return False
    return True


def _word_order(value):
    # Comparison only, after reproducing the complete strings. Never use
    # this subsequence as evidence of literal agreement or as a field value.
    return tuple(c for c in value if c not in " \r\n")


def _diagnose(kind, readings, views, words):
    """Require the three full projections as well as an ordered origin-by-origin witness."""
    physical = views[0].printed
    _check(0 < len(physical) <= MAX_CHARS and all(v.glyphs for v in views), "glyph_review")
    _check(all(len(c) == 1 and c.isascii() and c.isprintable() for v in views for c, _, _ in v.glyphs),
           "glyph_review")
    if any(v.printed != physical for v in views):
        return ("space_disagreement" if all(_word_order(v.printed) == _word_order(physical) for v in views)
                else "different_glyphs")
    for group in zip(*(v.glyphs for v in views), strict=True):
        for coordinates in zip(*(g[1:] for g in group), strict=True):
            _check(all(math.isfinite(x) for x in coordinates) and max(coordinates) - min(coordinates) <= .5,
                   "origin_review")
    for view in views:
        for i, (_, x, y) in enumerate(view.glyphs):
            _check(not any(abs(x - u) <= .5 and abs(y - v) <= .5 for _, u, v in view.glyphs[:i]),
                   "origin_review")
    terminal = views[2].terminal and views[2].rendered == readings[2] + "\r\n"
    _check(views[0].rendered == readings[0] and views[1].rendered == readings[1]
           and (views[2].rendered == readings[2] or terminal), "projection_review")
    _check(all(_word_order(v) == _word_order(physical) for v in (*readings, words)), "projection_review")
    # Keep an explicit space even if one of the historical word readers
    # discarded it. It is not a valid token after any hypothetical repair.
    if " " in physical:
        return "encoded_space"
    if not _shape(physical, kind):
        return "shape_review"
    if any("\n" in v or "\r" in v for v in readings):
        return "generated_break"
    if any(v.synthetic for v in views) or words != physical or any(v != physical for v in readings):
        return "generated_spacing"
    return "stream_break" if terminal else "literal"


def _probe(page, other, third, text, reading, alternate, kind):
    first, area, second, last = reading
    _check(all(isinstance(s, str) and 0 < len(s) <= MAX_CHARS for s in (first, second, last)), "projection_review")
    # The historic Avellino gate used the separate MuPDF word path. Replay
    # just that bounded projection from its in-memory words, without reading names.
    words = second
    if alternate is not None:
        l, top, r, bottom = area
        words = AV._text_in_band(_selected(alternate, area), l, r, top, bottom)
    views = (_miner(page, area, alternate is None), _mupdf(other, area), _pdfium(third, text, area))
    return _diagnose(kind, (first, second, last), views, words), words


def _group(source, page, other, third, text, readings, alternate, table, baseline):
    _field_boxes(source, page, other, third, readings, table)
    _check((alternate is None) == (source == REGGIO))
    kinds = ("date",) if source == REGGIO else ("code", "date")
    outcomes, secondary = set(), []
    for kind, reading in zip(kinds, readings, strict=True):
        try:
            result, words = _probe(page, other, third, text, reading, alternate, kind)
            outcomes.add(result)
            secondary.append(words)
        except _Hold as hold:
            outcomes.add(hold.args[0])
    if len(secondary) == len(kinds):
        # Reproduce the old *decision* exactly. The old date compaction
        # never enters the glyph comparison and never supplies a value.
        if source == REGGIO:
            match = previous._clean(readings[0][0]) == previous._clean(secondary[0])
        else:
            match = readings[0][0] == secondary[0] and readings[1][0] == AV._compact(secondary[1])
        _check(match == (baseline != "anchor_disagreement"), "baseline_review")
    return outcomes


# A single predeclared precedence over the complete group. No per-field
# marginal, no row order, no counts or individual decisions leave the process.
REASONS = (
    "boundary_review", "glyph_review", "different_glyphs", "space_disagreement", "origin_review", "projection_review",
    "baseline_review", "shape_review", "encoded_space", "generated_break", "generated_spacing", "stream_break", "literal",
)


def _report(reason=None):
    return dict(scope=SCOPE, status="compared" if reason else "unverified", evidence=reason,
                holds_preserved=True, names_recovered=0, approvals=0, publications=0)


def complete(result):
    if (type(result) is not dict or result.keys() != _report().keys()
            or any(type(result[k]) is not int for k in ("names_recovered", "approvals", "publications"))
            or result["holds_preserved"] is not True):
        return False
    return any(result == _report(reason) for reason in REASONS if reason != "literal")


class Witness:
    """Bound to a single run of fiscal_name_boundaries. No retained text or page objects."""

    def __init__(self):
        self._seen = set()
        self._baseline = {s: Counter() for s in SOURCES}
        self._outcomes = set()
        self._failed = self._closed = False
        self._pending = 0

    def bind(self, source, page, baseline, *, table=None, alternate=None):
        self._pending += 1
        used = False

        def observe(other, third, text, readings):
            nonlocal used
            if (used or self._closed or source not in SOURCES
                    or baseline not in previous.BASELINE[source]):
                self._failed = True
                return
            used = True
            try:
                # The upper gate has already matched this exact position
                # against the reference index and verified the source bytes.
                location = source, page.page_number, tuple(tuple(item[1]) for item in readings)
                if location in self._seen:
                    self._failed = True
                    return
                self._seen.add(location)
                self._baseline[source][baseline] += 1
                try:
                    self._outcomes.update(_group(source, page, other, third, text, readings, alternate, table, baseline))
                except _Hold as hold:
                    self._outcomes.add(hold.args[0])
                self._pending -= 1
            except (Exception, SystemExit):
                self._failed = True

        return observe

    def finish(self, report):
        """Suppress everything on a missing callback, stale baseline or changed #1044 report."""
        try:
            exact = sha256(json.dumps(report, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            if (self._closed or self._failed or self._pending or exact != PIN or len(self._seen) != 7
                    or not self._outcomes - {"literal"} or not self._outcomes.issubset(REASONS)
                    or any(self._baseline[s] != previous.BASELINE[s] for s in SOURCES)):
                return _report()
            return _report(next(reason for reason in REASONS if reason in self._outcomes))
        except (Exception, SystemExit):
            return _report()
        finally:
            self._closed = True
            self._seen.clear()
            self._outcomes.clear()
            self._baseline.clear()
