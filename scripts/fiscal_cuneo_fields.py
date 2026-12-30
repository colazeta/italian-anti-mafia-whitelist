"""Ephemeral Cuneo word bands. Original words and locators never cross the review boundary."""
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256
from io import BytesIO
import math
import re
import unicodedata

import pdfplumber

from recover_current_holds import _poppler
from white_list_archive.acquisition import replacement_evidence as evidence
from white_list_archive.acquisition.reuse_evidence import MIN_GROUP
from white_list_archive.publishing.companies import valid_number
from white_list_archive.publishing.source_positions import PERSONAL
from white_list_archive.semantic.fiscal_audit import valid_cf


CODE = re.compile(r"(?<!\w)([0-9]{9,14}|[A-Z0-9]{16})(?!\w)", re.I | re.ASCII)
DATES = re.compile(r"(?<!\w)[0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{4}(?!\w)")
PREFIX = re.compile(r"^sez(?:ione)?(?=[^a-z]|$)", re.I)
SECTION = re.compile(r"^sez(?:ione)?\.?\s*[-:]?\s*(I{1,3}|IV|VI{0,3}|IX|X|10|[1-9])\b", re.I)
WEEK = "lunedì martedì mercoledì giovedì venerdì sabato domenica".split()
PRINT = re.compile(r"(" + "|".join(WEEK) + r"),? (.+)")
MARGIN = re.compile(r"(?:(?:ultimo )?aggiornamento (?:al|del)|aggiornat[oaie] al|edizione del)\s*:?\s*(.+)")
PAGE = re.compile(r"pag(?:ina|\.)?\s*[0-9]+(?:\s*(?:di|/)\s*[0-9]+)?", re.I)


def _fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if c.isalnum())


def _codes(text):
    # Include wrong-length numerics and even an entirely alphabetic omocodia.
    return tuple(s for s in CODE.findall(text) if any(c.isdigit() for c in s) or PERSONAL.fullmatch(s))


def _x(word):
    return (word["x0"] + word["x1"]) / 2


@dataclass(frozen=True)
class Line:
    page: int
    words: tuple

    @property
    def box(self):
        return (min(w["x0"] for w in self.words), min(w["top"] for w in self.words),
                max(w["x1"] for w in self.words), max(w["bottom"] for w in self.words))

    @property
    def text(self):
        return " ".join(w["text"] for w in self.words).strip()

    def band(self, lo, hi):
        return " ".join(w["text"] for w in self.words if lo <= _x(w) < hi).strip()


def _lines(words, page, width, height):
    if len(words) >= 20_000:
        raise ValueError("Page word bound")
    groups = []
    for w in sorted(words, key=lambda a: (a["top"], a["x0"])):
        x, y, z, t = (w[k] for k in ("x0", "top", "x1", "bottom"))
        if (not all(math.isfinite(a) for a in (x, y, z, t)) or not 0 <= x < z <= width + 1
                or not 0 <= y < t <= height + 1 or len(w["text"]) > 2048):
            raise ValueError("Word outside page")
        if not groups or y - groups[-1][0]["top"] > 3:
            groups.append([])
        groups[-1].append(w)
    return [Line(page, tuple(sorted(g, key=_x))) for g in groups]


def _anchor(line):
    s = _fold(line.text)
    listed = all(k in s for k in ("ragionesociale", "sedelegale", "codicefiscale"))
    applicant = "datapresentazione" in s and "istanza" in s
    if listed and applicant:
        return "mixed"
    return "listed" if listed else "applicant" if applicant else None


def _heading(line):
    s = _fold(line.text)
    return "attivita" in s and "datadiiscrizione" in s


def _activity(line, role):
    if role == "applicant":
        return line.band(190, 700)
    # The historic bands overlap by 20 points. A date in the overlap is
    # excluded from text exactly once, only when in the listing column.
    return " ".join(w["text"] for w in line.words if 40 <= _x(w) < 570
                    and not (_x(w) >= 550 and DATES.fullmatch(w["text"]))).strip()


def _calendar(text, separator):
    if not re.fullmatch(r"[0-9]{2}" + separator + r"[0-9]{2}" + separator + r"[0-9]{4}", text):
        return None
    d, m, y = text.split(separator)
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


@dataclass(frozen=True)
class Sector:
    line: Line
    rest: tuple
    text: str
    primary: str
    expiry: str
    role: str
    confined: bool

    @property
    def notation(self):
        match = SECTION.match(_activity(self.line, self.role))
        return match[1].upper() if match else None

    @property
    def dated(self):
        return _calendar(self.primary, "/" if self.role == "listed" else "-") is not None

    @property
    def expiry_read(self):
        return not self.expiry or _calendar(self.expiry, "/") is not None


def _sector(role, lines):
    head = lines[0]
    listed = role == "listed"
    lo = 40 if listed else 190
    chunks = [_activity(line, role) for line in lines]
    text = " ".join(chunks).strip()
    if listed:
        first = " ".join(w["text"] for w in head.words if 550 <= _x(w) < 680
                         and (_x(w) >= 570 or DATES.fullmatch(w["text"])))
        expiry = head.band(680, 900)
    else:
        first, expiry = head.band(700, 900), ""
    confined = (not head.band(0, lo) and not _codes(text) and not DATES.search(text)
                and all(part == line.text for part, line in zip(chunks[1:], lines[1:], strict=True))
                and not any(_anchor(line) or _heading(line) for line in lines[1:]))
    return Sector(head, tuple(lines[1:]), text, first, expiry, role, confined)


@dataclass(frozen=True)
class Position:
    original: str
    role: str
    anchor: Line
    body: tuple
    name: str
    office: str
    fiscal: str
    status: str
    status_line: Line | None
    sectors: tuple
    heading: bool
    fiscal_heading: bool
    expiry_heading: bool
    residual: bool

    @property
    def locator(self):
        return self.original, self.role, self.anchor.page, self.anchor.box

    @property
    def marker(self):
        # The applicant caption can share its physical line with the name
        # and identifier. A caption match cannot confirm any of those cells.
        if self.role == "applicant" and self.heading:
            return Line(self.anchor.page, tuple(w for w in self.anchor.words if _x(w) >= 600))
        return self.anchor

    @property
    def codes(self):
        return _codes(self.fiscal)

    @property
    def single(self):
        return len(self.codes) == 1 and self.codes[0] == self.fiscal

    @property
    def formal(self):
        return self.single and (valid_number(self.fiscal) or valid_cf(self.fiscal.upper()))

    @property
    def consistent(self):
        return (bool(self.sectors) and all(s.dated and s.expiry_read for s in self.sectors)
                and len({(s.primary, s.expiry) for s in self.sectors}) == 1)


def _position(doc, lines):
    role = doc.role
    listed = role == "listed"
    starts = [i for i, line in enumerate(lines) if PREFIX.match(_activity(line, role))]
    first = starts[0] if starts else len(lines)
    statuses = [i for i, line in enumerate(lines) if _heading(line)]
    status_idx = statuses[0] if len(statuses) == 1 and statuses[0] < first else None
    status_line = lines[status_idx] if status_idx is not None else None
    if listed:
        identity = lines[1:status_idx if status_line else first]
        limits = (0, 340, 630, 900)
        fiscal_heading = "codicefiscale" in _fold(lines[0].band(630, 900))
        heading = bool(status_line and "datadiiscrizione" in _fold(status_line.band(550, 690)))
        expiry_heading = bool(status_line and "scadenz" in _fold(status_line.band(680, 900)))
        status = status_line.band(280, 575) if status_line else ""
        residual = not status_line or status_idx + 1 != first
    else:
        identity = [l for l in lines[:first] if _fold(l.text) != "attivita"]
        limits = (0, 196, 420, 600)
        fiscal_heading = any("codicefiscale" in _fold(l.band(420, 600)) for l in lines[:first])
        heading = "datapresentazioneistanza" in _fold(lines[0].band(600, 900))
        expiry_heading, status = False, ""
        residual = bool(statuses or any(l.band(600, 900) for l in lines[1:first] if _fold(l.text) != "attivita"))
    cells = tuple(" ".join(s for line in identity if (s := line.band(x, y)))
                  for x, y in zip(limits, limits[1:]))
    sectors = tuple(_sector(role, lines[start:end]) for start, end in zip(starts, starts[1:] + [len(lines)]))
    return Position(doc.original, role, lines[0], tuple(lines[1:]), *cells, status, status_line, sectors,
                    heading, fiscal_heading, expiry_heading, residual)


def _margin(text):
    """Distinguish a weekday print marker from explicit edition wording."""
    text = " ".join(text.casefold().split())
    text = re.sub(r"^pag(?:ina|\.)?\s*[0-9]+(?:\s*(?:di|/)\s*[0-9]+)?\s+", "", text)
    text = re.sub(r"\s+pag(?:ina|\.)?\s*[0-9]+(?:\s*(?:di|/)\s*[0-9]+)?$", "", text)
    cue = MARGIN.fullmatch(text)
    rest = cue[1] if cue else text
    day = PRINT.fullmatch(rest)
    if not cue and not day:
        return None
    match = evidence.DAY.fullmatch(day[2] if day else rest)
    if match:
        try:
            iso = evidence._day(match)
            if not day or date.fromisoformat(iso).weekday() == WEEK.index(day[1]):
                return ("edition" if cue else "print", iso)
        except ValueError:
            pass
    return ("ambiguous", None)


@dataclass
class Reading:
    original: str
    role: str
    positions: list = field(default_factory=list)
    titles: list = field(default_factory=list)
    margins: list = field(default_factory=list)
    concerns: set = field(default_factory=set)
    codes: Counter = field(default_factory=Counter)
    dates: Counter = field(default_factory=Counter)
    starts: list = field(default_factory=list)
    pages: int = 0


def _page(doc, words, width, height, *, observer=None):
    doc.pages += 1
    page = doc.pages
    lines = _lines(words, page, width, height)
    if not lines:
        doc.concerns.add("textless")
    for line in lines:
        doc.codes.update((page, v) for v in _codes(line.text))
        doc.dates.update((page, v) for v in DATES.findall(line.text))
    starts = [line for line in lines if PREFIX.match(_activity(line, doc.role))]
    doc.starts.extend(starts)
    heads = [i for i, line in enumerate(lines) if _anchor(line)]
    if not heads or len(heads) > 24 or len(starts) > 120:
        doc.concerns.add("headings")
    if len(heads) > 24 or len(starts) > 120:
        raise ValueError("Position bound")
    first = heads[0] if heads else len(lines)
    intro, body = [], []
    for i, line in enumerate(lines):
        edge = (i < first and line.box[1] <= height * .32) or line.box[1] >= height * .82
        if edge and (signal := _margin(line.text)):
            doc.margins.append((line, signal))
            # Exclude only the exact, bounded marker from the individual date ledger.
            if signal[1]:
                doc.dates.subtract((page, v) for v in DATES.findall(line.text))
            continue
        if edge and PAGE.fullmatch(line.text):
            continue
        if i < first:
            intro.append(line)
        else:
            body.append(line)
    continuation = False
    if intro:
        title = _fold(" ".join(l.text for l in intro))
        if "elenco" in title and "whitelist" in title:
            labels = []
            if re.search(r"iscritt[ei]", title):
                labels.append("listed")
            if "richiedent" in title:
                labels.append("applicant")
            doc.titles.append((page, tuple(labels), tuple(intro)))
        # A leading continuation has no owner solely by document order.
        if (any(PREFIX.match(_activity(l, doc.role)) or _heading(l) or _codes(l.text)
                or DATES.search(l.text) for l in intro)
                or page > 1 and not re.search("prefettura|ministero|elenco", title)):
            doc.concerns.add("continuation")
            continuation = True
    heads = [i for i, line in enumerate(body) if _anchor(line)]
    for start, end in zip(heads, heads[1:] + [len(body)]):
        if _anchor(body[start]) != doc.role:
            doc.concerns.add("foreign")
            continue
        doc.positions.append(_position(doc, body[start:end]))
    if observer is not None:
        observer(doc, width, height, tuple(intro), tuple(body), continuation)


def extract(raw, role, count, *, observer=None):
    if role not in {"applicant", "listed"} or type(count) is not int or not 1 <= count <= 146:
        raise ValueError("Unknown format")
    first, other = (Reading(sha256(raw).hexdigest(), role) for _ in range(2))
    peers, rows, widths = _poppler(raw, count), [], Counter()
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if len(pdf.pages) != count:
            raise ValueError("Page count")
        for page, peer in zip(pdf.pages, peers, strict=True):
            if (not 839 <= page.width <= 845 or not 300 <= page.height < page.width or page.rotation not in (0, 90, 270)
                    or page.bbox[:2] != (0, 0) or abs(page.width - peer.width) > .5 or abs(page.height - peer.height) > .5):
                raise ValueError("Page coordinates")
            # This census checks the known physical fingerprint only. Neither
            # positioned reading uses table rectangles, the peer's words or its anchors.
            grid = [len(row.cells) for table in page.find_tables() for row in table.rows]
            rows.append(len(grid))
            widths.update(str(n) for n in grid)
            _page(first, page.extract_words(x_tolerance=2, y_tolerance=3), page.width, page.height, observer=observer)
            _page(other, peer.words, peer.width, peer.height, observer=observer)
            page.close()
    return (first, other), [rows, dict(widths)]


def _near(a, b):
    return a.page == b.page and max(abs(x - y) for x, y in zip(a.box, b.box, strict=True)) <= 3


def _matching(left, right):
    """Match only reciprocal singletons, by page and rectangle in each reading."""
    pages = {}
    for i, line in enumerate(right):
        pages.setdefault(line.page, []).append((i, line))
    edges = [(i, j) for i, a in enumerate(left) for j, b in pages.get(a.page, ()) if _near(a, b)]
    first = Counter(i for i, _ in edges)
    other = Counter(j for _, j in edges)
    return [(i, j) for i, j in edges if first[i] == other[j] == 1]


def _aligned(left, right):
    return len(left) == len(right) and _matching(left, right) == [(i, i) for i in range(len(left))]


def _literal(a, b):
    return _near(a, b) and a.text == b.text


def _census(doc, kind):
    if kind == "codes":
        return Counter((p.anchor.page, value) for p in doc.positions for value in p.codes) == doc.codes
    actual = Counter((s.line.page, v) for p in doc.positions for s in p.sectors
                     for v in (s.primary, s.expiry) if DATES.fullmatch(v))
    return actual == doc.dates


def _occurrences(position, kind):
    """Keep the original word and box even for two tokens with the same spelling."""
    extract = _codes if kind == "codes" else DATES.findall
    return [(v, Line(line.page, (w,))) for line in (position.anchor, *position.body)
            for w in line.words for v in extract(w["text"])]


def _located(a, b, kind):
    left, right = _occurrences(a, kind), _occurrences(b, kind)
    assigned = (list(a.codes) if kind == "codes" else
                [v for s in a.sectors for v in (s.primary, s.expiry) if DATES.fullmatch(v)])
    return ([v for v, _ in left] == assigned == [v for v, _ in right]
            and _aligned([l for _, l in left], [r for _, r in right]))


def _date_signals(a, b, label, selected, observed):
    left, right = a.margins, b.margins
    source = evidence.labelled(label) if label else None
    if (source == "ambiguous" or not _aligned([l for l, _ in left], [r for r, _ in right])
            or any(x != y or not x[1] or not _literal(l, r) for (l, x), (r, y) in zip(left, right))):
        return "review", "review", None
    days = {signal[1] for _, signal in left}
    if source:
        days.add(source)
    if len(days) > 1:
        return "conflict", "review", None
    if not days:
        return "absent", "observation_only", None
    day, = days
    cues = {signal[0] for _, signal in left}
    if "edition" in cues:
        kind = "label_and_update" if source else "update"
    elif source:
        kind = "label_and_print" if cues else "label"
    elif {l.page for l, _ in left} == set(range(1, a.pages + 1)) and len(left) == a.pages:
        kind = "print_every_page"
    else:
        kind = "print_only"
    relation = ("before_selected" if day < selected else "selected" if day == selected
                else "between" if day < observed else "first_observation" if day == observed else "later")
    return kind, relation, day


def _field_results(a, b):
    """Field concordance is separate from row completeness and formal checks."""
    listed = a.role == "listed"
    same_body = (_literal(a.anchor, b.anchor) and len(a.body) == len(b.body)
                 and all(_literal(x, y) for x, y in zip(a.body, b.body)))
    name = bool(a.name and a.name == b.name and any(c.isalpha() for c in a.name)
                and _fold(a.name) not in {"ragionesociale", "denominazione"})
    office = bool(a.office and a.office == b.office and any(c.isalpha() for c in a.office)
                  and _fold(a.office) != "sedelegale")
    code = bool(a.codes and a.codes == b.codes and a.fiscal == b.fiscal and _located(a, b, "codes"))
    single = code and a.single and b.single
    heading = a.heading and b.heading and (not listed or _near(a.status_line, b.status_line)
              and a.status_line.band(550, 690) == b.status_line.band(550, 690))
    status = (not listed or heading and a.status == b.status and
              a.status.casefold() in {"iscritta", "iscritto", "aggiornamento in corso"})
    sectors = bool(a.sectors and _aligned([s.line for s in a.sectors], [s.line for s in b.sectors]))
    pairs = list(zip(a.sectors, b.sectors))
    texts = sectors and all(x.text == y.text and x.confined and y.confined and _literal(x.line, y.line)
                            and len(x.rest) == len(y.rest) and all(_literal(m, n) for m, n in zip(x.rest, y.rest))
                            for x, y in pairs)
    numbers = [s.notation for s in a.sectors]
    notation = sectors and all(numbers) and numbers == [s.notation for s in b.sectors] and len(set(numbers)) == len(numbers)
    dates = (sectors and all(x.primary == y.primary and x.dated and y.dated for x, y in pairs)
             and _located(a, b, "dates"))
    expiry = sectors and all(x.expiry == y.expiry and x.expiry_read and y.expiry_read for x, y in pairs)
    variants = dates and expiry and a.consistent and b.consistent
    expiry_label = not listed or not any(s.expiry for s in a.sectors) or a.expiry_heading and b.expiry_heading
    raw = (same_body and name and office and single and heading and status and texts and dates and expiry
           and expiry_label and notation and not a.residual and not b.residual)
    return dict(name=name, office=office, fiscal_cell=code, fiscal_heading=a.fiscal_heading and b.fiscal_heading,
                name_code=single and name, formal=single and a.formal and b.formal, status=status,
                sector_heading=heading, sector_text=texts, notation=notation, sector_dates=dates, expiry=expiry and expiry_label,
                uniform_dates=variants, raw_position=raw, verified_position=raw and variants and a.formal and b.formal,
                all_fields=same_body)


def _result(ok):
    return "checked" if ok else "review"


def _measurements(rows, denominator):
    def measure(key):
        n = sum(row[key] for row in rows)
        if n == denominator and n:
            return "checked"
        return "partial" if min(n, denominator - n) >= MIN_GROUP else "review"

    return {k: measure(k) for k in (
        "name", "office", "fiscal_cell", "fiscal_heading", "name_code", "formal", "status",
        "sector_heading", "sector_text", "notation", "sector_dates", "expiry", "uniform_dates", "raw_position", "verified_position", "all_fields")}


def _summary(readings, label, selected, observed):
    a, b = readings
    if a.original != b.original or a.role != b.role or a.pages != b.pages or not a.pages:
        raise ValueError("Unbound readings")
    flags = a.concerns | b.concerns
    heads = _matching([p.marker for p in a.positions], [p.marker for p in b.positions])
    pairs = [(a.positions[i], b.positions[j]) for i, j in heads
             if _literal(a.positions[i].marker, b.positions[j].marker)]
    total = max(len(a.positions), len(b.positions))
    anchors = bool(total and len(pairs) == total and heads == [(i, i) for i in range(total)])
    starts = bool(a.starts and _aligned(a.starts, b.starts))
    assigned = starts and all(len(doc.starts) == sum(len(p.sectors) for p in doc.positions) for doc in readings)
    census = {kind: (anchors and all(_census(doc, kind) for doc in readings)
                     and getattr(a, kind) == getattr(b, kind) and all(_located(x, y, kind) for x, y in pairs))
              for kind in ("codes", "dates")}
    problems = [
        ("textless", "textless" in flags), ("other_role", "foreign" in flags),
        ("header_absent", "headings" in flags), ("header_readback", not anchors),
        ("continuation", "continuation" in flags), ("sector_readback", not starts),
        ("sector_unassigned", not assigned or any(not p.sectors for d in readings for p in d.positions)),
        ("body_residual", any(p.residual for d in readings for p in d.positions)),
        ("identifier_locator", not census["codes"]), ("date_locator", not census["dates"]),
    ]
    residue = next((name for name, found in problems if found), "none")
    balanced = residue == "none"
    titles = bool(a.titles and len(a.titles) == len(b.titles) and all(
        i == j and x == y == (a.role,) and len(first) == len(second)
        and all(_literal(l, r) for l, r in zip(first, second))
        for (i, x, first), (j, y, second) in zip(a.titles, b.titles)))
    title = "matching" if titles else "conflict" if a.titles or b.titles else "absent"
    signal, relation, day = _date_signals(a, b, label, selected, observed)
    rows = [_field_results(x, y) for x, y in pairs]
    metrics = _measurements(rows, total)
    if not (balanced and label and titles):
        metrics["verified_position"] = "review"
    if a.role == "applicant":
        metrics["status"] = metrics["expiry"] = "not_applicable"
    original_codes = {p.fiscal for p in a.positions}
    # A complete documentary partition remains distinct from a decision
    # to use a code, infer a state or attach one date to all the sectors.
    usable = bool(balanced and label and titles and all(metrics[key] == "checked"
                  for key in ("name_code", "office", "formal", "all_fields")))
    distinct = usable and len(original_codes) == total
    visible = balanced and total >= MIN_GROUP and not 0 < len(a.starts) - total < MIN_GROUP
    result = dict(anchor=_result(label), title=title, margin=signal, day_relation=relation,
                  partition="balanced" if balanced else "partial" if pairs else "unread", residue=residue,
                  headers=_result(anchors and not flags & {"headings", "foreign", "textless"}),
                  sector_anchors=_result(starts), ownership=_result(assigned and "continuation" not in flags),
                  identifier_census=_result(census["codes"] and anchors),
                  date_census=_result(census["dates"] and starts), distinct=_result(distinct),
                  positions=total if visible else None,
                  sectors=len(a.starts) if visible else None,
                  **metrics)
    return result, day, original_codes if distinct else None


def _label(html, links, role):
    from fiscal_notice_links import _Target
    from fiscal_pdf_dates import _link
    from white_list_archive.acquisition.capture_bindings import _role

    try:
        label = _link(html, links, "cuneo", role)
        visible = _Target(links[0], links[2])
        visible.feed(html.decode("utf-8", errors="strict"))
        visible.close()
        if len(visible.attributes) == 1 and all(_role(s, "cuneo") in {None, role} for s in visible.attributes[0]):
            return label
    except (ValueError, KeyError, UnicodeError):
        pass
    return None


def compare(docs, html, urls, selected, observed):
    results, days, codes = {}, {}, {}
    for role in ("listed", "applicant"):
        if any(doc.role != role for doc in docs[role]):
            raise ValueError("Role mismatch")
        label = _label(html, urls(role), role)
        results[role], days[role], codes[role] = _summary(docs[role], label, selected, observed)
    results["role_dates"] = ("review" if not all(days.values()) else "agree"
                             if days["listed"] == days["applicant"] else "different")
    results["role_separation"] = "review"
    if all(codes.values()):
        overlap = codes["listed"] & codes["applicant"]
        if not overlap:
            results["role_separation"] = "disjoint"
        elif min(len(overlap), *(len(v - overlap) for v in codes.values())) >= MIN_GROUP:
            results["role_separation"] = "overlap"
    return results
