"""Private structural evidence on the two Cuneo PDFs. Never transfer an activity by page order."""

from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys


# Install the existing resource limits before importing either document engine.
if __name__ == "__main__" and sys.argv[1:] == ["--read"]:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from fiscal_cuneo_roles import _child

    def _isolated(blobs):
        from fiscal_cuneo_continuations import _measure
        return _measure(blobs)

    try:
        _child(reader=_isolated)
    except (Exception, SystemExit):
        raise SystemExit(1) from None
    raise SystemExit(0)


import fiscal_cuneo_roles as old
if __name__ != "__main__":
    import fiscal_cuneo_fields as f

MARKER = "[cuneo-continuations]"
METHOD = "cuneo_opening_fragments_v1"
JOB = 162312285455
REVISION = "4a87231c871f8f7a1d6b9767b3d7a2109727c343"
PROFILE = "0b73b8dcb4d7f93d7fe841041a40923b21aeb69e8fc59cd3472f9dd1bf5eed11"
ZERO = dict(dates_assigned=0, approvals=0, publications=0, archive_writes=0, quarantine_changes=0)
BAD = re.compile(r"[\x00-\x1f\ufffd\ue000-\uf8ff]|\(cid:\d+\)")
KINDS = {"text_tail", "dated_sectors", "combined", "caption", "other", "mixed", "review"}
OPENING_STAGES = {"readers", "geometry", "glyph", "glyph_ink", "glyph_interior", "literal", "word_boxes", "complete"}
DATE_STAGES = {"missing", "tokenization", "word_match", "calendar", "columns", "pairing", "complete"}
LINE_FAILURES = ("no_text", "intrusion", "glyph", "missing", "repeated", "displaced", "readback",
                 "left_intrusion")
MARKER_STAGES = {"missing", "single_reader", "page_profile", "prefix", "notation", "dates", "description", "complete"}
METRICS = {"lead_readback", "edge_anchors", "isolated_sectors", "date_context", "tail_template", "text_link"}


def _require(ok):
    if not ok:
        raise ValueError("Unverified Cuneo comparison")


@dataclass(frozen=True)
class Page:
    width: float
    height: float
    intro: tuple
    body: tuple
    flagged: bool


class Capture:
    """Hold references to the original page streams in the credential-free process only."""

    def __init__(self):
        self.by_role = defaultdict(dict)

    def __call__(self, doc, width, height, intro, body, flagged):
        _, pages = self.by_role[doc.role].setdefault(id(doc), (doc, {}))
        _require(doc.pages == len(pages)+1)
        pages[doc.pages] = Page(width, height, intro, body, flagged)

    def pair(self, role):
        (a, left), (b, right) = self.by_role[role].values()
        _require(a is not b and a.original == b.original == old.BLOBS[role][1]
                 and a.role == b.role == role and a.pages == b.pages == old.GRIDS[role][0]
                 and len(left) == len(right) == a.pages and left.keys() == right.keys())
        return (a, b), (left, right)


def _same(lines, peers):
    """Reciprocal singletons for lines AND individual word rectangles."""
    if not lines or not f._aligned(lines, peers):
        return False
    for a, b in zip(lines, peers, strict=True):
        if not f._literal(a, b) or BAD.search(a.text):
            return False
        x, y = ([f.Line(line.page, (w,)) for w in line.words] for line in (a, b))
        if not f._aligned(x, y) or not all(f._literal(i, j) for i, j in zip(x, y, strict=True)):
            return False
    return True


def _days(line, role):
    """Separate the two date bands, without using a section heading to select a day."""
    dates = [f.Line(line.page, (w,)) for w in line.words if f.DATES.search(w["text"])]
    if not dates or any(not f.DATES.fullmatch(d.text) for d in dates):
        return ()
    listed = role == "listed"
    bands = ((550, 680), (680, 900)) if listed else ((700, 900),)
    if len(dates) > len(bands):
        return ()
    for word, (lo, hi) in zip(dates, bands):
        if (not lo <= word.box[0] < word.box[2] <= hi
                or not f._calendar(word.text, "/" if listed else "-")):
            return ()
    return tuple(dates)


def _audit(doc, pages):
    """An independent physical ledger for all date words, including unowned ones."""
    words, rows, markers = [], [], []
    for page in pages.values():
        for line in (*page.intro, *page.body):
            words.extend(f.Line(line.page, (w,)) for w in line.words if f.DATES.fullmatch(w["text"]))
            days = _days(line, doc.role)
            if days:
                rows.append((line, days))
            if f.PREFIX.match(f._activity(line, doc.role)):
                markers.append(line)
    count = Counter((w.page, w.text) for w in words)
    _require(len(markers) == len(doc.starts) and all(a is b for a, b in zip(markers, doc.starts, strict=True)))
    return words, rows, count == doc.dates, [id(line) for line in markers] == [id(line) for line, _ in rows]


def _date_stage(a, b, role):
    if not a[2] or not b[2]:
        return "tokenization"
    if not a[0] or not b[0]:
        return "missing"
    if not _same(a[0], b[0]):
        return "word_match"
    if any(not f._calendar(w.text, "/" if role == "listed" else "-") for w in a[0]):
        return "calendar"
    if any(len(w) != sum(len(v) for _, v in groups) for w, groups, _, _ in (a, b)):
        return "columns"
    if len(a[1]) != len(b[1]) or not all(_same(x, y) for (_, x), (_, y) in zip(a[1], b[1])):
        return "pairing"
    return "complete"


def _tokens(doc, notation):
    # The marker is an independent physical anchor. A different final word
    # can spoil the full-line rectangles without affecting the two anchors.
    lo, hi = (40, 570) if doc.role == "listed" else (190, 700)
    found = []
    for line in doc.starts:
        words = []
        for word in line.words:
            if not lo <= f._x(word) < hi:
                continue
            if (not lo <= word["x0"] < word["x1"] <= hi or BAD.search(word["text"])
                    or f.DATES.search(word["text"])):
                return []
            words.append(word)
            part = f.Line(line.page, tuple(words))
            if notation.match(part.text):
                found.append(part)
                break
        else:
            return []
    return found


def _marker_stage(readings, paired):
    a, b = readings
    if not a.starts and not b.starts:
        return "missing"
    if not a.starts or not b.starts:
        return "single_reader"
    if Counter(l.page for l in a.starts) != Counter(l.page for l in b.starts):
        return "page_profile"
    if not _same(_tokens(a, f.PREFIX), _tokens(b, f.PREFIX)):
        return "prefix"
    if not _same(_tokens(a, f.SECTION), _tokens(b, f.SECTION)):
        return "notation"
    if not paired:
        return "dates"
    return "complete" if _same(a.starts, b.starts) else "description"


def _left_intrusion(pair, lo, hi):
    """Require two identical physical readings, including the excluded margin."""
    lines = []
    for line, days in pair:
        day = days[0].box
        words = [w for w in line.words if not f.DATES.fullmatch(w["text"])]
        margin = [w for w in words if 0 <= w["x0"] < w["x1"] <= lo]
        activity = [w for w in words if lo <= w["x0"] < w["x1"] <= min(hi, day[0])]
        if (not margin or not activity or margin + activity != words
                or any(w["top"] >= day[3] or w["bottom"] <= day[1] for w in words)
                or [w for w in words if f.PREFIX.match(w["text"])] != activity[:1]):
            return False
        lines.append(line)
    return _same([lines[0]], [lines[1]])


def _date_line(audit, peer, role):
    """Start from the date rectangles, independently of the original SEZ census."""
    lo, hi = (40, 570) if role == "listed" else (190, 700)
    failures = set()
    for pair in zip(audit[1], peer[1], strict=True):
        if _left_intrusion(pair, lo, hi):
            failures.add("left_intrusion")
            continue
        markers = []
        for line, days in pair:
            day = days[0].box
            words = [w for w in line.words if not f.DATES.fullmatch(w["text"])]
            if not words:
                failures.add("no_text")
            elif any(not lo <= w["x0"] < w["x1"] <= min(hi, day[0]) or w["top"] >= day[3]
                     or w["bottom"] <= day[1] for w in words):
                failures.add("intrusion")
            elif BAD.search(line.text):
                failures.add("glyph")
            else:
                found = [w for w in words if f.PREFIX.match(w["text"])]
                if not found:
                    failures.add("missing")
                elif len(found) > 1:
                    failures.add("repeated")
                elif found[0] is not words[0]:
                    failures.add("displaced")
                else:
                    markers.append(f.Line(line.page, (found[0],)))
        if len(markers) == 2 and not f._literal(*markers):
            failures.add("readback")
    return next((k for k in LINE_FAILURES if k in failures), "complete")


def _ledger(readings, pages):
    a, b = [_audit(doc, stream) for doc, stream in zip(readings, pages, strict=True)]
    day = _date_stage(a, b, readings[0].role)
    marker = _marker_stage(readings, day == "complete" and a[3] and b[3])
    line = _date_line(a, b, readings[0].role) if day == "complete" else "unread"
    return dict(date_stage=day, marker_stage=marker, date_line=line)


def _shape(sector):
    """The literal activity only, preserving every word, physical line and horizontal extent."""
    if not (sector.confined and sector.notation and sector.dated and sector.expiry_read
            and _days(sector.line, sector.role)):
        return None
    lo, hi = (40, 570) if sector.role == "listed" else (190, 700)
    form = []
    for line in (sector.line, *sector.rest):
        words = tuple((w["text"], w["x0"], w["x1"]) for w in line.words if not f.DATES.fullmatch(w["text"]))
        if (not words or BAD.search(line.text) or not all(lo <= left < right <= hi for _, left, right in words)
                or any(a["x1"] > b["x0"] for a, b in zip(line.words, line.words[1:]))):
            return None
        form.append(words)
    return tuple(form)


def _compatible(shape, template):
    return bool(shape and len(shape) == len(template) and all(
        len(a) == len(b) and all(t == u and abs(x-l) <= 3 and abs(y-r) <= 3
                                 for (t, x, y), (u, l, r) in zip(a, b))
        for a, b in zip(shape, template)))


def _split(role, lines):
    """Describe the page opening only. A complete new sector is never part of a text tail."""
    starts = [i for i, line in enumerate(lines) if f.PREFIX.match(f._activity(line, role))]
    tail = lines[:starts[0]] if starts else lines
    parts = tuple(f._sector(role, lines[i:j]) for i, j in zip(starts, starts[1:]+[len(lines)]))
    return tail, parts


def _typed(role, lines):
    if not lines or any(f._codes(line.text) or f._anchor(line) or BAD.search(line.text) for line in lines):
        return "other"
    if all(f._heading(line) or f._fold(line.text) == "attivita" for line in lines):
        return "caption"
    tail, parts = _split(role, lines)
    lo, hi = (40, 570) if role == "listed" else (190, 700)
    if (any(line.band(lo, hi) != line.text or f._heading(line) or f.DATES.search(line.text)
            or f._fold(line.text) == "attivita" or re.search(r"prefettura|ministero|elenco|white\s*list",
                                                           line.text, re.I) for line in tail)
            or any(not _shape(s) for s in parts)):
        return "other"
    return "combined" if tail and parts else "text_tail" if tail else "dated_sectors"


def _positions(readings):
    """Only physically paired and formally unambiguous blocks can supply a reference."""
    a, b = readings
    _require(a is not b and a.original == b.original and a.role == b.role and a.pages == b.pages)
    hits = [Counter(code.upper() for p in doc.positions for code in p.codes) for doc in readings]
    pairs = f._matching([p.marker for p in a.positions], [q.marker for q in b.positions])
    _require(len(pairs) == len(a.positions) == len(b.positions) and f._census(a, "codes") and f._census(b, "codes"))
    by_page, templates = defaultdict(list), defaultdict(list)
    for i, j in pairs:
        x, y = a.positions[i], b.positions[j]
        _require(f._literal(x.marker, y.marker) and f._located(x, y, "codes"))
        valid = (hits[0][x.fiscal.upper()] == hits[1][y.fiscal.upper()] == 1
                 and f._field_results(x, y)["verified_position"]
                 and _same((x.anchor, *x.body), (y.anchor, *y.body)))
        by_page[x.anchor.page].append((x, y, valid))
    for group in by_page.values():
        group.sort(key=lambda pair: pair[0].marker.box[1])
        for (x, y, valid), (next_x, next_y, _) in zip(group, group[1:]):
            # Only blocks closed by another anchor ON THE SAME PAGE can witness a split.
            closed = valid and all(p.body and p.body[-1].box[3] < q.anchor.box[1]
                                   for p, q in ((x, next_x), (y, next_y)))
            for index, p in enumerate((x, y)):
                for sector in p.sectors:
                    # Even a defective block can veto a conflicting ending.
                    templates[sector.notation].append((index, p.fiscal, _shape(sector),
                                                        f._activity(sector.line, p.role), closed))
    return by_page, templates


def _template(previous, tails, templates):
    """Two other distinct positions must support one unambiguous complete printed form."""
    x, y = previous
    a, b = x.sectors[-1], y.sectors[-1]
    shapes = []
    for sector, tail in zip((a, b), tails, strict=True):
        original = _shape(sector)
        extended = f._sector(sector.role, (sector.line, *sector.rest, *tail))
        candidate = _shape(extended)
        if not original or not candidate or len(candidate) <= len(original):
            return False
        shapes.append((original, candidate))
    support = (set(), set())
    for index, code, ref, caption, valid in templates[a.notation]:
        prefix, full = shapes[index]
        if caption != f._activity(a.line, a.role):
            continue
        if not ref or not _compatible(prefix, ref[:len(prefix)]) or not _compatible(full, ref):
            return False
        if valid and code != x.fiscal:
            support[index].add(code)
    return len(support[0] & support[1]) >= 2


def _edge(pages, n, before, following):
    """Both ends are independently visible, including the last printed activity."""
    if (n <= 1 or not before.body or not before.sectors or not before.single or not following.single
            or before.fiscal.upper() == following.fiscal.upper()):
        return False
    prev, now = pages[n-1], pages[n]
    last = before.sectors[-1]
    end = last.rest[-1] if last.rest else last.line
    lines = (*now.intro, following.anchor)
    return bool(prev.body and now.intro and now.body and end is prev.body[-1] is before.body[-1]
                and now.body[0] is following.anchor and before.anchor.page == n-1 and following.anchor.page == n
                and abs(prev.width-now.width) <= .5 and abs(prev.height-now.height) <= .5
                and prev.height * .68 <= end.box[1] < end.box[3] <= prev.height
                and all(0 <= l.box[1] < l.box[3] <= now.height * .32 for l in now.intro)
                and all(a.box[3] < b.box[1] for a, b in zip(lines, lines[1:])))


def _recheck(readings, previous, tails):
    """Verify a counterfactual description. Never add a date, section or position."""
    trials = []
    for doc, p, tail in zip(readings, previous, tails, strict=True):
        t = f._position(doc, (p.anchor, *p.body, *tail))
        if (not tail or not p.sectors or len(t.sectors) != len(p.sectors)
                or (t.locator, t.name, t.office, t.fiscal, t.status, t.status_line)
                != (p.locator, p.name, p.office, p.fiscal, p.status, p.status_line)
                or t.sectors[:-1] != p.sectors[:-1]
                or t.sectors[-1].rest != (*p.sectors[-1].rest, *tail)
                or t.sectors[-1].line is not p.sectors[-1].line):
            return False
        trials.append(t)
    return f._field_results(*trials)["verified_position"]


def _opening(readings, pages, n, blocks, templates):
    role = readings[0].role
    a, b = [s[n] for s in pages]
    same = a.flagged and b.flagged and _same(a.intro, b.intro)
    kind = _typed(role, a.intro) if same else "review"
    if kind != _typed(role, b.intro):
        kind = "review"
    result = dict.fromkeys(METRICS, False)
    result["lead_readback"] = same
    if not same:
        return kind, result

    tails, parts = zip(_split(role, a.intro), _split(role, b.intro), strict=True)
    if kind in {"combined", "dated_sectors"}:
        # A complete dated sector at the top of a page may be perfectly
        # legible and still lack any independent evidence of an owner.
        result["isolated_sectors"] = (
            len(parts[0]) == len(parts[1]) == len({s.notation for s in parts[0]})
            and all(_compatible(_shape(s), _shape(t)) and (s.primary, s.expiry) == (t.primary, t.expiry)
                    for s, t in zip(*parts)))
    if not blocks.get(n-1) or not blocks.get(n):
        return kind, result
    x, y, valid = blocks[n-1][-1]
    u, v, _ = blocks[n][0]
    result["edge_anchors"] = (_edge(pages[0], n, x, u) and _edge(pages[1], n, y, v)
                              and _same([x.body[-1]], [y.body[-1]]) and _same([u.marker], [v.marker]))
    if not result["edge_anchors"]:
        return kind, result
    if result["isolated_sectors"]:
        result["date_context"] = all(
            p.consistent and _shape(p.sectors[-1])
            and {(s.primary, s.expiry) for s in group} == {(p.sectors[-1].primary, p.sectors[-1].expiry)}
            and {s.notation for s in group}.isdisjoint(s.notation for s in p.sectors)
            for p, group in zip((x, y), parts, strict=True))
    if (kind == "text_tail" or kind == "combined" and result["isolated_sectors"]) and valid:
        result["tail_template"] = _template((x, y), tails, templates)
        result["text_link"] = (result["tail_template"] and _recheck(readings, (x, y), tails))
    return kind, result


def _summary(openings):
    """Every field uses the same denominator, the union of flagged page openings."""
    counts = Counter(k for k, _ in openings)
    _require(counts)
    if len(counts) == 1:
        kind, = counts
    else:
        kind = "mixed" if "review" not in counts and min(counts.values()) >= f.MIN_GROUP else "review"
    result = {"kind": kind}
    for key in METRICS:
        n = sum(row[key] for _, row in openings)
        result[key] = ("checked" if n == len(openings) else
                       "partial" if min(n, len(openings)-n) >= f.MIN_GROUP else "review")
    return result


def _opening_stage(pages, flagged, complete):
    pairs = [(pages[0][n], pages[1][n]) for n in flagged]
    if not all(a.flagged and b.flagged for a, b in pairs):
        return "readers"
    if not all(f._aligned(a.intro, b.intro) for a, b in pairs):
        return "geometry"
    if any(BAD.search(l.text) for a, b in pairs for l in (*a.intro, *b.intro)):
        return "glyph"
    if not all(l.text == r.text for a, b in pairs for l, r in zip(a.intro, b.intro)):
        return "literal"
    return "complete" if complete else "word_boxes"


def _interior_mark(pixels, stride, x0, y0, x1, y1):
    """Require an isolated, non-linear dark component, never infer its meaning."""
    width, height = x1 - x0, y1 - y0
    if min(width, height) < 5 or width * height > 4096:
        return False
    dark = {(x, y) for y in range(height) for x in range(width)
            if pixels[(y0 + y) * stride + x0 + x] < 128}
    while dark:
        stack = [dark.pop()]
        component = []
        edge = False
        while stack:
            x, y = stack.pop()
            component.append((x, y))
            edge |= x in (0, width - 1) or y in (0, height - 1)
            for i in range(x - 1, x + 2):
                for j in range(y - 1, y + 2):
                    if (i, j) in dark:
                        dark.remove((i, j))
                        stack.append((i, j))
        if edge or len(component) < 5:
            continue
        xs, ys = zip(*component)
        if max(xs) - min(xs) < 2 or max(ys) - min(ys) < 2:
            continue
        (a, b), (c, d) = component[:2]
        if any((x - a) * (d - b) != (y - b) * (c - a) for x, y in component[2:]):
            return True
    return False


def _glyph_stage(raw, pages, flagged):
    """Inspect shared word boxes without identifying a character."""
    import math
    import pymupdf

    seen = False
    interior = True
    with pymupdf.open(stream=raw, filetype="pdf") as pdf:
        if len(pdf) != len(pages[0]) or len(pdf) != len(pages[1]):
            return "glyph"
        for n in flagged:
            a, b = (stream[n] for stream in pages)
            page = pdf[n-1]
            if (not a.flagged or not b.flagged or not a.intro or not f._aligned(a.intro, b.intro)
                    or any(abs(page.rect.width - p.width) > .5 or abs(page.rect.height - p.height) > .5
                           for p in (a, b))):
                return "glyph"
            pix = None
            for left, right in zip(a.intro, b.intro, strict=True):
                if left.page != n or right.page != n:
                    return "glyph"
                words, peers = ([f.Line(n, (w,)) for w in line.words] for line in (left, right))
                if not f._aligned(words, peers):
                    return "glyph"
                for x, y in zip(words, peers, strict=True):
                    if not (BAD.search(x.text) or BAD.search(y.text)):
                        continue
                    shared = pymupdf.Rect(x.box) & pymupdf.Rect(y.box)
                    # Sample only whole pixels inside both top-left origin boxes.
                    x0, y0 = math.ceil(shared.x0), math.ceil(shared.y0)
                    x1, y1 = math.floor(shared.x1), math.floor(shared.y1)
                    if not (0 <= x0 < x1 <= page.rect.width and 0 <= y0 < y1 <= page.rect.height):
                        return "glyph"
                    if pix is None:
                        pix = page.get_pixmap(colorspace=pymupdf.csGRAY, alpha=False, annots=False)
                    pixels = pix.samples_mv
                    if not any(min(pixels[j*pix.stride+x0:j*pix.stride+x1]) < 128 for j in range(y0, y1)):
                        return "glyph"
                    interior &= _interior_mark(pixels, pix.stride, x0, y0, x1, y1)
                    seen = True
    if not seen:
        return "glyph"
    return "glyph_interior" if interior else "glyph_ink"


def _role(readings, pages, raw=None):
    blocks, templates = _positions(readings)
    flagged = sorted({n for stream in pages for n, page in stream.items() if page.flagged})
    openings = [_opening(readings, pages, n, blocks, templates) for n in flagged]
    summary = _summary(openings)
    stage = _opening_stage(pages, flagged, summary["lead_readback"] == "checked")
    if stage == "glyph" and raw is not None:
        stage = _glyph_stage(raw, pages, flagged)
    return dict(**_ledger(readings, pages), **summary, opening_stage=stage,
                ownership="review", verified_position="review")


def _measure(blobs):
    capture = Capture()
    initial = old._measure(blobs, observer=capture)
    previous = dict(scope="cuneo_162065571803", state_revision=old.STATE, results=initial, **ZERO)
    _require(old._complete(previous) and old.digest(previous) == PROFILE)
    results = {role: _role(*capture.pair(role), raw=blobs[role]) for role in old.ROLES}
    return _validate(dict(method=METHOD, previous_job=JOB, previous_revision=REVISION, previous=previous,
                          results=results, **ZERO))


def _validate(report):
    from white_list_archive.acquisition.reuse_evidence import MIN_GROUP

    _require(type(report) is dict and report.keys() == ZERO.keys() | {
        "method", "previous_job", "previous_revision", "previous", "results"})
    _require(report["method"] == METHOD and type(report["previous_job"]) is int and report["previous_job"] == JOB
             and report["previous_revision"] == REVISION
             and all(type(report[k]) is int and report[k] == 0 for k in ZERO))
    prior = report["previous"]
    _require(type(prior) is dict and old._complete(prior) and old.digest(prior) == PROFILE)
    rows = report["results"]
    _require(type(rows) is dict and rows.keys() == set(old.ROLES))
    for role, row in rows.items():
        _require(type(row) is dict and row.keys() == METRICS | {
            "date_stage", "date_line", "marker_stage", "opening_stage", "kind", "ownership", "verified_position"})
        _require(all(type(v) is str for v in row.values()) and row["date_stage"] in DATE_STAGES
                 and row["date_line"] in {*LINE_FAILURES, "complete", "unread"}
                 and (row["date_line"] != "unread") == (row["date_stage"] == "complete")
                 and row["marker_stage"] in MARKER_STAGES and row["kind"] in KINDS
                 and row["opening_stage"] in OPENING_STAGES
                 and (row["opening_stage"] == "complete") == (row["lead_readback"] == "checked")
                 and row["ownership"] == row["verified_position"] == "review")
        allowed = {"checked", "review"}
        if old.GRIDS[role][0] >= 2*MIN_GROUP:
            allowed.add("partial")
        _require(all(row[k] in allowed for k in METRICS))
        _require(row["marker_stage"] not in {"description", "complete"} or row["date_stage"] == "complete")
        _require(row["marker_stage"] != "complete" or prior["results"][role]["sector_anchors"] == "checked")
        for key, prerequisite in (("text_link", "tail_template"), ("tail_template", "edge_anchors"),
                                  ("date_context", "isolated_sectors"), ("date_context", "edge_anchors"),
                                  ("edge_anchors", "lead_readback"), ("isolated_sectors", "lead_readback")):
            _require(row[key] != "checked" or row[prerequisite] == "checked")
        _require(row["kind"] == "review" or row["lead_readback"] == "checked")
        _require(row["kind"] != "mixed" or "partial" in allowed)
        _require(row["tail_template"] == "review" or row["kind"] in {"combined", "text_tail", "mixed", "review"})
        _require(row["isolated_sectors"] == "review" or row["kind"] in {"combined", "dated_sectors", "mixed", "review"})
    return report


def _closed_object(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs))
    return result


def _compare(blobs):
    from fiscal_pdf_dates import SAFE_ENV

    old._check(blobs)
    done = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "--read"],
                          input=b"".join(blobs[k] for k in old.BLOBS), env=SAFE_ENV, timeout=215,
                          check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    _require(len(done.stdout) <= 4096)
    return _validate(json.loads(done.stdout, object_pairs_hook=_closed_object))


def run(store):
    from fiscal_pdf_dates import _read

    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            entries = old.frozen_inputs()
            blobs = {k: _read(store, entries[k]) for k in old.BLOBS}
            old._check(blobs)
            return _validate(_compare(blobs))
    finally:
        logging.disable(previous)


def main():
    from review_current_holds import _trusted
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        if os.getenv("GITHUB_REPOSITORY") != old.REPOSITORY or not _trusted(MARKER):
            return 1
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        msg = event["head_commit"]["message"]
        if (event["repository"]["full_name"] != old.REPOSITORY or event["ref"] != "refs/heads/main"
                or event["after"] != os.environ["GITHUB_SHA"] or event["head_commit"]["id"] != event["after"]
                or msg.split().count(MARKER) != 1
                or msg.casefold().count(MARKER) != 1 or old.MARKER in msg.casefold()
                or subprocess.check_output(["git", "rev-parse", "HEAD"], timeout=10).decode().strip() != event["after"]):
            return 1
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            cfg = StoreConfig.from_env()
            result = _validate(run(EvidenceStore(client_for(cfg), cfg)))
            message = json.dumps(result, sort_keys=True, separators=(",", ":"))
        print("cuneo_continuations_review", message)
        return 0
    except (Exception, SystemExit):
        print("cuneo_continuations_review unavailable")
        return 1
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    raise SystemExit(main() if len(sys.argv) == 1 else 1)
