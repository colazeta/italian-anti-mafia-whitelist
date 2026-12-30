"""Ephemeral documentary positions. This module has no storage or publication API."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256
from io import BytesIO
import re
import unicodedata

import pdfplumber

from recover_current_holds import _poppler
from white_list_archive.acquisition import replacement_evidence as evidence
from white_list_archive.acquisition.reuse_evidence import MIN_GROUP
from white_list_archive.acquisition.messina_archive_preflight import _DATE_COLUMN_LABEL
from white_list_archive.publishing.companies import valid_number
from white_list_archive.publishing.source_positions import PERSONAL
from white_list_archive.semantic.fiscal_audit import TOKEN, valid_cf


ROMAN = "I II III IV V VI VII VIII IX X".split()
SECTORAL = {"foggia", "catanzaro"}
DATE = re.compile(r"([0-9]{1,2})([./-])([0-9]{1,2})\2([0-9]{4})")
WORDS = {
    "name": ("ragionesociale",),
    "office": ("sedelegale",),
    "secondary": ("sedesecondaria",),
    "identifier": ("codicefiscale", "partitaiva"),
    "listing": ("datadiiscriz", "dataiscriz", "dataprimaiscriz"),
    "expiry": ("scadenz",),
    "application": ("presentaz", "dataistanza", "datarichiesta", "datadomanda"),
    "activity": ("sezion", "attivita"),
    "status": ("aggiornamento", "note", "esito", "rinnovo", "stato"),
}


def _text(x):
    return " ".join((x or "").split())


def _fold(x):
    return "".join(c for c in unicodedata.normalize("NFD", _text(x).casefold()) if c.isalnum())


def _literal(x):
    return "".join((x or "").split())


def _calendar(raw):
    match = DATE.fullmatch(_text(raw))
    if match:
        try:
            return date(int(match[4]), int(match[3]), int(match[1]))
        except ValueError:
            pass
    return None


def _tokens(text):
    # Maintain all occurrences, including repeated values and invalid checksums.
    # All seven numeric slots of a personal code can carry substitution letters.
    return tuple(v for v in TOKEN.findall((text or "").upper()) if re.search("[0-9]", v) or PERSONAL.fullmatch(v))


def _fields(owner, role, cells, issues=None):
    """Only explicit headings on the same table can supply a column."""
    expect = {"name", "office", "identifier"}
    if (owner, role) != ("catanzaro", "applicant"):
        expect.add("secondary")
    if role == "listed":
        expect.update(("expiry", "status"))
        if owner != "siracusa":
            expect.add("listing")
        if owner not in SECTORAL:
            expect.add("activity")
    else:
        expect.add("activity")
        if owner != "messina":
            expect.add("application")
        if owner in {"foggia", "genova"}:
            expect.add("status")
    missing = set()
    result = {}
    for key in sorted(expect):
        matches = [i for i, v in enumerate(cells) if any(w in _fold(v) for w in WORDS[key])]
        if len(matches) != 1:
            missing.add(key)
            continue
        result[key], = matches
    if issues is not None:
        issues.update("header_" + key for key in missing)
    # A missing ancillary heading leaves that column untyped and the table under
    # review. Identity and role-specific columns must still be explicit.
    if missing - {"secondary", "status"} or len(set(result.values())) != len(result):
        return None
    return result


@dataclass(frozen=True)
class Row:
    locator: tuple
    cells: tuple
    boxes: tuple
    second: tuple
    bounds: tuple
    table: tuple

    def agrees(self, indexes):
        return all(self.boxes[i] is not None and _literal(self.cells[i]) == _literal(self.second[i])
                   for i in indexes)

    @property
    def equal(self):
        return all(_literal(x) == _literal(y) for x, y in zip(self.cells, self.second, strict=True))


@dataclass
class Position:
    source: str
    role: str
    row: Row
    header: Row
    columns: dict
    original_sha256: str
    section: str | None = None
    side: tuple | None = None

    def cell(self, key):
        return self.row.cells[self.columns[key]]

    @property
    def identifiers(self):
        return _tokens(self.cell("identifier"))

    @property
    def dates(self):
        return {key: (_text(self.cell(key)), _calendar(self.cell(key)))
                for key in ("listing", "expiry", "application") if key in self.columns} | (
                    {"application": (self.side[0], _calendar(self.side[0]))} if self.side else {})

    @property
    def identity(self):
        keys = ("name", "office", "identifier")
        return (all(_text(self.cell(k)) for k in keys)
                and self.row.agrees(self.columns[k] for k in keys)
                and self.identifiers == _tokens(self.row.second[self.columns["identifier"]]))

    @property
    def formal(self):
        raw = _text(self.cell("identifier"))
        if self.source in {"catanzaro-listed", "catanzaro-applicants"}:
            if not raw.startswith("*"):
                return False
            raw = raw[1:].strip()
        return (self.identity and len(self.identifiers) == 1 and raw.upper() == self.identifiers[0]
                and (valid_number(raw) or valid_cf(raw.upper())))


@dataclass
class Document:
    owner: str
    role: str
    original_sha256: str = ""
    pages: list = field(default_factory=list)
    widths: Counter = field(default_factory=Counter)
    ledger: dict = field(default_factory=dict)
    positions: list = field(default_factory=list)
    concerns: set = field(default_factory=set)
    margins: set = field(default_factory=set)
    headings: set = field(default_factory=set)

    def mark(self, row, kind):
        if row.locator in self.ledger:
            raise ValueError("Locator reused")
        self.ledger[row.locator] = kind
        self.widths[str(len(row.cells))] += 1

    def close(self):
        if (len(self.ledger) != sum(self.pages) or self.widths.total() != len(self.ledger)
                or len(self.positions) != list(self.ledger.values()).count("position")
                or {p.row.locator for p in self.positions} != {k for k, v in self.ledger.items() if v == "position"}
                or any(self.ledger.get(p.header.locator) != "header"
                       or p.header.locator[:2] != p.row.locator[:2] or p.header.locator >= p.row.locator
                       or p.role != self.role or p.source != _key(self.owner, self.role)
                       or p.original_sha256 != self.original_sha256 for p in self.positions)):
            raise ValueError("Incomplete partition")
        return [self.pages, dict(self.widths)]


def _key(owner, role):
    return owner + ("-listed" if role == "listed" else "-applicants")


def _xy(w):
    return (w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2


def _inside(box, x, y):
    return box and box[0] <= x < box[2] and box[1] <= y < box[3]


def _lines(words):
    rows = []
    for w in sorted(words, key=lambda a: (_xy(a)[1], a["x0"])):
        if not rows or abs(_xy(w)[1] - _xy(rows[-1][0])[1]) > 1.5:
            rows.append([])
        rows[-1].append(w)
    return [_text(" ".join(w["text"] for w in sorted(row, key=lambda a: a["x0"]))) for row in rows]


def _rows(page, page_no, words):
    centers = [(*_xy(w), w) for w in words]
    result = []
    for number, table in enumerate(page.find_tables(), 1):
        for index, (cells, geometry) in enumerate(zip(table.extract(), table.rows, strict=True), 1):
            boxes = tuple(geometry.cells)
            if len(boxes) != len(cells) or len(result) >= 150 or not 1 <= len(boxes) <= 9:
                raise ValueError("Unexpected grid")
            band = [(x, y, w) for x, y, w in centers if _inside(geometry.bbox, x, y)]
            second = tuple("\n".join(_lines([w for x, y, w in band if _inside(b, x, y)])) for b in boxes)
            result.append(Row((page_no, number, index), tuple(cells), boxes, second,
                              tuple(geometry.bbox), tuple(table.bbox)))
    return result


def _margin(words, top, bottom):
    """Inspect only non-row bands. Never use a filename or an individual date."""
    days, headings, sections = set(), set(), set()
    for before, band in ((True, [w for w in words if _xy(w)[1] < top]),
                         (False, [w for w in words if _xy(w)[1] >= bottom])):
        lines = _lines(band)
        for line in lines:
            if _tokens(line):
                continue
            clue = evidence.labelled(line)
            if clue:
                days.add(clue)
            if before:
                folded = _fold(line)
                if re.search(r"impreseiscritte|operatoriiscritti|elencodegliiscritti|elencoiscritt[ei]", folded):
                    headings.add("listed")
                if re.search(r"richiedent[ei]|hannorichiesto|presentat[oa](?:la)?(?:domanda|istanza)", folded):
                    headings.add("applicant")
                for hit in re.findall(r"\bsezione\s+([IVX]+|[0-9]+)\b", line, re.I):
                    sections.add(hit.upper())
    return days, headings, sections


def _side_dates(words, header, positions):
    """Match dates by document coordinates. A hit must be exclusive in all three bands."""
    start = max(540.0, header.table[2] - 1)
    right = [w for w in words if w["x0"] >= start]
    caption = " ".join(_lines([w for w in right if header.bounds[1] <= _xy(w)[1] < header.bounds[3]]))
    concerns = set()
    if not _DATE_COLUMN_LABEL.fullmatch(caption):
        concerns.add("side_title")
    hits = defaultdict(list)
    for w in right:
        raw = _text(w["text"])
        if not re.search(r"[0-9][./-][0-9]", raw):
            continue
        x, y = _xy(w)
        valid = _calendar(raw)
        if not valid:
            concerns.add("side_calendar")
        bands = []
        for field in (None, "name", "office"):
            candidates = set()
            for p in positions:
                box = p.row.bounds if field is None else p.row.boxes[p.columns[field]]
                if box and box[1] < y < box[3]:
                    candidates.add(p.row.locator)
            bands.append(candidates)
        if len(bands[0]) == 1 and bands[0] == bands[1] == bands[2]:
            locator, = bands[0]
            hits[locator].append((raw, x, y) if valid else None)
        else:
            concerns.add("side_bands")
            # An ambiguous second date must also invalidate any previous singleton.
            for locator in set.union(*bands):
                hits[locator].append(None)
    return hits, concerns


def _attach_dates(doc, words, other, headers, positions):
    if len(headers) != 1 or not positions:
        doc.concerns.add("side_bands")
        return
    a, left = _side_dates(words, headers[0], positions)
    b, right = _side_dates(other, headers[0], positions)
    doc.concerns.update(left | right)
    if "side_title" in left | right:
        return
    for p in positions:
        first, second = a[p.row.locator], b[p.row.locator]
        if len(first) != 1 or len(second) != 1 or not first[0] or not second[0]:
            doc.concerns.add("side_bands")
        elif first[0][0] != second[0][0] or max(abs(x-y) for x, y in zip(first[0][1:], second[0][1:])) > 2:
            doc.concerns.add("side_readers")
        else:
            p.side = (first[0][0], first[0][1:], second[0][1:])


def _ancillary(row, positions):
    """A second PDF grid over an already counted identifier is not another position."""
    occupied = [i for i, v in enumerate(row.cells) if _text(v)]
    if not row.equal or len(row.cells) != 2 or len(occupied) != 1:
        return False
    i, = occupied
    raw, box = _text(row.cells[i]), row.boxes[i]
    if not box or _tokens(raw) != (raw.upper(),):
        return False
    candidates = [p for p in positions if p.identifiers == (raw.upper(),) and p.identity]
    if len(candidates) != 1:
        return False
    p, = candidates
    other = p.row.boxes[p.columns["identifier"]]
    return (p.row.locator[0] == row.locator[0] and p.row.locator[1] != row.locator[1]
            and _text(p.cell("identifier")) == raw
            and other[0] <= box[0] < box[2] <= other[2]
            and other[1] <= box[1] < box[3] <= other[3])


def _administrative(row):
    values = [_text(c) for c in row.cells if _text(c)]
    return (row.equal and len(values) == 1 and not _tokens(values[0]) and not evidence.DAY.search(values[0])
            and bool(re.fullmatch(r"\*\*DATI NON ORDINATI\*\*|LEGENDA\s*:?|"
                                  r"PREFETTURA(?:\s+DI)?\s+MESSINA|Sezione\s+[IVX]+\s*[:.-]\s*[^\d]+",
                                  values[0], re.I)))


def _positions(doc, rows, section):
    owner, role = doc.owner, doc.role
    active = {}
    headers, positions, ancillary = [], [], []
    for row in rows:
        number = row.locator[1]
        if not any(map(_text, row.cells)) and row.equal:
            doc.mark(row, "blank")
            continue
        if any("ragionesociale" in _fold(c) for c in row.cells + row.second):
            columns = _fields(owner, role, row.cells, doc.concerns)
            if (columns and row.equal and columns == _fields(owner, role, row.second)
                    and row.agrees(columns.values()) and not any(map(_tokens, row.cells))):
                if any(_text(v) for i, v in enumerate(row.cells) if i not in columns.values()):
                    doc.concerns.add("unmapped")
                active[number] = row, columns
                headers.append(row)
                doc.mark(row, "header")
            else:
                active.pop(number, None)
                doc.mark(row, "unresolved")
                doc.concerns.add("header")
            continue
        if _administrative(row):
            doc.mark(row, "administrative")
            continue
        if owner == "messina" and role == "applicant" and len(row.cells) == 2:
            ancillary.append(row)
            continue
        if number not in active:
            doc.mark(row, "unresolved")
            continue
        header, columns = active[number]
        if len(row.cells) != len(header.cells):
            raise ValueError("Inconsistent table width")
        if (owner == "catanzaro" and role == "applicant" and row.equal
                and [_text(c) for c in row.cells] == ["", "", "*", "", ""]):
            doc.mark(row, "marker")
            continue
        # A nonempty body row without a second identity field could be a caption or continuation.
        if not _text(row.cells[columns["name"]]) or not any(
                _text(row.cells[columns[k]]) for k in ("office", "identifier")):
            doc.mark(row, "unresolved")
            continue
        p = Position(_key(owner, role), role, row, header, columns, doc.original_sha256, section)
        positions.append(p)
        doc.mark(row, "position")
        if not row.equal or not row.agrees(columns.values()):
            doc.concerns.add("readback")
        if any(_text(v) for i, v in enumerate(row.cells) if i not in columns.values()):
            doc.concerns.add("unmapped")
    for row in ancillary:
        doc.mark(row, "overlay" if _ancillary(row, positions) else "unresolved")
    doc.positions.extend(positions)
    return headers, positions


def _page_tokens(words, positions):
    """Independent whole-page census, with a second per-locator ownership test."""
    physical = Counter()
    seen = defaultdict(list)
    for w in words:
        tokens = _tokens(w["text"])
        if tokens:
            physical.update(tokens)
            matches = [p for p in positions if _inside(p.row.boxes[p.columns["identifier"]], *_xy(w))]
            if len(matches) != 1:
                return False
            seen[matches[0].row.locator].extend(tokens)
    return (physical == Counter(v for p in positions for v in p.identifiers)
            and all(Counter(seen[p.row.locator]) == Counter(p.identifiers) for p in positions))


def _page(doc, rows, words, other):
    doc.pages.append(len(rows))
    first = next((r for r in rows if any("ragionesociale" in _fold(c) for c in r.cells)), None)
    if first is None:
        doc.concerns.add("header")
    top = first.bounds[1] if first else 0
    bottom = max((r.table[3] for r in rows), default=float("inf"))
    cues = _margin(words, top, bottom)
    peer = _margin(other, top, bottom)
    if cues[0] != peer[0]:
        doc.concerns.add("margins")
    if cues[1] != peer[1]:
        doc.concerns.add("titles")
    doc.margins.update(cues[0] | peer[0])
    doc.headings.update(cues[1] | peer[1])
    section = None
    if doc.owner in SECTORAL and doc.role == "listed":
        if (len(cues[2]) == 1 and cues[2] == peer[2]
                and next(iter(cues[2])) in {*ROMAN, *map(str, range(1, 11))}):
            section, = cues[2]
        else:
            doc.concerns.add("section")
    headers, positions = _positions(doc, rows, section)
    if not positions:
        doc.concerns.add("empty_page")
    if (doc.owner, doc.role) == ("messina", "applicant"):
        _attach_dates(doc, words, other, headers, positions)
    if not _page_tokens(other, positions) or not _page_tokens(words, positions):
        doc.concerns.add("token_census")


def extract(owner, role, raw, *, observer=None):
    doc = Document(owner, role, sha256(raw).hexdigest())
    with pdfplumber.open(BytesIO(raw)) as pdf:
        peers = _poppler(raw, len(pdf.pages))
        for index, (page, peer) in enumerate(zip(pdf.pages, peers, strict=True), 1):
            if (abs(page.width - peer.width) > 0.5 or abs(page.height - peer.height) > 0.5
                    or page.rotation != 0 or page.bbox[:2] != (0, 0)):
                raise ValueError("Page coordinate systems differ")
            words = page.extract_words()
            if len(words) >= 20000:
                raise ValueError("Page word bound")
            rows = _rows(page, index, peer.words)
            _page(doc, rows, words, peer.words)
            if observer is not None:
                observer(doc, page, rows, words, peer.words)
            page.close()
    doc.close()
    return doc


def _label(owner, role, meta, html):
    from coverage_census import classify
    from fiscal_notice_links import _Target
    from white_list_archive.acquisition import prefecture_robots
    from white_list_archive.acquisition.dec03_landing_review import _Anchors

    page, _, _, previous, target, _, _ = meta
    attachments, _, _ = prefecture_robots.discover_links(html, page, ["prefettura.interno.gov.it"], owner)
    original, visible = _Anchors(page, attachments), _Target(page, target)
    for parser in (original, visible):
        parser.feed(html.decode("utf-8", errors="strict"))
        parser.close()
    hits = [(url, text) for url, labels in original.labels.items() for text in labels
            if classify(text, owner) == role]
    if (original.current or visible.current or visible.blocked or len(hits) != 1
            or hits[0][0] != target or previous in original.labels or original.labels[target] != [hits[0][1]]
            or visible.labels[target] != [hits[0][1]] or len(visible.attributes) != 1
            or any(classify(v, owner) not in {None, role} for v in visible.attributes[0])):
        return None
    return hits[0][1]


def _edition(doc, observed, label):
    days, day = set(doc.margins), None
    if label:
        day = evidence.labelled(label)
        if not day:
            # Messina sometimes puts "tutte le sezioni al ..." on the visible link.
            cue = re.search(r"\biscritt[ei]\s+white\s+list\s*[-–:]\s*tutte\s+le\s+sezioni\s+al\s+", label)
            if doc.owner == "messina" and doc.role == "listed" and cue:
                found = list(evidence.DAY.finditer(label))
                day = "ambiguous"
                if len(found) == 1 and found[0].start() == cue.end():
                    try:
                        day = evidence._day(found[0])
                    except ValueError:
                        pass
        if day:
            days.add(day)
    if "margins" in doc.concerns or len(days) > 1 or "ambiguous" in days:
        return "review"
    if (doc.owner, doc.role) == ("foggia", "applicant") and not doc.margins:
        return "margin_not_reconfirmed"
    if not days:
        return "observation_only"
    if observed not in days:
        return "different_day"
    return "label_and_margin" if doc.margins and day else "margin" if doc.margins else "label"


def _activity(p):
    if "activity" not in p.columns:
        return bool(p.section)
    raw = _text(p.cell("activity"))
    if p.source.startswith("messina-"):
        parts = [v.strip() for v in raw.split("-")]
        return len(parts) == len(set(parts)) and all(v in ROMAN for v in parts)
    return bool(raw)


def _literal_status(p):
    if "status" not in p.columns:
        return p.role == "applicant" and p.source not in {"genova-applicants", "foggia-applicants"}
    raw = _text(p.cell("status"))
    if p.source == "messina-listed":
        return raw in {"", "SI"}
    return p.row.agrees([p.columns["status"]])


def _unique(doc):
    """Distinguish repeated sector observations from conflicting or duplicated rows."""
    by_value = defaultdict(list)
    for p in doc.positions:
        if not p.formal:
            return "review"
        by_value[p.identifiers[0]].append(p)
    repeated = 0
    for group in by_value.values():
        if len(group) < 2:
            continue
        sections = {p.section for p in group}
        if (len(sections) != len(group) or None in sections
                or len({p.row.cells for p in group}) != 1 or not all(p.row.equal for p in group)):
            return "review"
        repeated += 1
    if not repeated:
        return "distinct"
    if min(repeated, len(by_value) - repeated) < MIN_GROUP:
        return "review"
    return "sector_repetitions"


def summary(doc, label, observed):
    """No row, document text, digest of an individual, or new numeric count leaves this function."""
    rows, flags = doc.positions, doc.concerns
    applicable = doc.owner == "messina" and doc.role == "applicant"
    missing = sorted(f for f in flags if f.startswith("header_"))

    def result(ok):
        return "checked" if rows and ok else "review"

    def side():
        if not applicable:
            return "inside"
        for key in ("side_bands", "side_readers", "side_calendar", "side_title"):
            if key in flags:
                return key
        return "checked" if rows and all(p.side for p in rows) else "review"

    return dict(
        anchor="checked" if label else "review",
        title="matching" if doc.headings == {doc.role} and "titles" not in flags
              else "conflict" if doc.headings else "absent",
        edition=_edition(doc, observed, label),
        partition="unread" if not rows else "partial" if "unresolved" in doc.ledger.values()
                  or missing or flags & {"empty_page", "header"} else "balanced",
        header=missing[0] if len(missing) == 1 else "multiple" if missing else result("header" not in flags),
        cells=result(not flags & {"readback", "unmapped"}),
        identity=result(all(p.identity for p in rows)),
        identifiers=result("token_census" not in flags),
        formal=result(all(p.formal for p in rows)),
        dates=result(all(p.dates and all(iso for _, iso in p.dates.values()) for p in rows)),
        application_column=side(),
        activities=result(all(_activity(p) for p in rows)),
        literal_status=result(all(_literal_status(p) for p in rows)),
        multiplicity=_unique(doc) if rows else "review",
    )


def compare(owner, observed, meta, chunks, *, observer=None):
    docs, results = {}, {}
    for role, (html, pdf) in chunks.items():
        doc = extract(owner, role, pdf, observer=observer) if observer is not None else extract(owner, role, pdf)
        docs[role] = doc
        results[role] = summary(doc, _label(owner, role, meta[role], html), observed)
    # This is a clash check between exact typed occurrences, never a cross-role merge.
    populations = [{v for p in doc.positions for v in p.identifiers} for doc in docs.values()]
    complete = all(all(report[k] == "checked" for k in ("anchor", "identity", "cells", "identifiers", "formal"))
                   and report["partition"] == "balanced" for report in results.values())
    if not complete:
        results["role_separation"] = "review"
    else:
        shared = set.intersection(*populations)
        if shared and min(len(shared), *(len(p - shared) for p in populations)) < MIN_GROUP:
            results["role_separation"] = "review"
        else:
            results["role_separation"] = "overlap" if shared else "disjoint"
    return {role: doc.close() for role, doc in docs.items()}, results
