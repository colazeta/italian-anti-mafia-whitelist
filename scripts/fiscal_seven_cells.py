"""In-memory witness on the five documents with open cells or identity in #1043."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
import json
import math
import re

import fiscal_seven_rows as prior


# Unmodified seven_positions_review from job 162273700320, including controls.
PIN = "e0e87c175ec7989ffb65f1b3439264aeb5820d36dc583d6e68aff729774676dc"
TARGETS = {"messina": {"applicant"}, "foggia": {"listed", "applicant"},
           "catanzaro": {"listed", "applicant"}}
IDENTITY = ("name", "office", "identifier")
CAT = ("catanzaro", "applicant")
DATE_CAPTION = re.compile(
    r"data(?:(?:di)?(?:invio|inoltro|ricezione|protocollazione))?"
    r"(?:di|dell|della)?(?:istanza|domanda|richiesta)(?:diiscrizione|iscrizione)?"
)
FIRST = {"unread", "checked", "blank", "bounds", "text", "tokens", "mixed"}
THIRD = {"unread", "literal", "spacing", "first_only", "second_only", "third_differs",
         "all_differ", "tokens", "blank", "bounds", "overlap", "crossing", "heading", "mixed"}
CENSUS = {"unread", "checked", "outside", "overlap", "multiplicity", "locator", "mixed"}
STATES = {
    "untyped": {"neither", "heading", "body", "both", "unread"},
    "readback": {"checked", "text", "bounds", "both", "unread"},
    "basis": {"positions", "four_columns", "date_caption", "mixed", "unread"},
    "coverage": {"enumerated", "partial", "unread"},
    "geometry": {"bounded", "bounds", "crossing", "overlap", "mixed", "unread"},
    "transcripts": THIRD - {"bounds", "crossing", "overlap"},
    **{key: FIRST for key in IDENTITY},
    **{"third_" + key: THIRD for key in (*IDENTITY, "other")},
    **{key: CENSUS for key in ("miner_census", "poppler_census", "third_census")},
}


def _require(test):
    if not test:
        raise ValueError("Incomplete witness")


def _json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def checked_pair(owner, data, primary):
    """Repeat the closed vocabulary and prior tests at both process boundaries."""
    try:
        _require(type(data) is dict and data.keys() == TARGETS[owner])
        for role, row in data.items():
            _require(type(row) is dict and row.keys() == STATES.keys()
                     and all(type(row[k]) is str and row[k] in states for k, states in STATES.items()))
            old = primary[role]
            unread = old["partition"] == "unread"
            _require(all((row[k] == "unread") == unread for k in ("untyped", "readback", *IDENTITY)))
            _require((old["cells"] == "checked") == (row["untyped"] == "neither" and row["readback"] == "checked"))
            _require((old["identity"] == "checked") == all(row[k] == "checked" for k in IDENTITY))
            if unread:
                _require((owner, role) == CAT and row["basis"] != "positions")
            else:
                _require(row["basis"] == "positions")
                _require((old["identifiers"] == "checked") ==
                         (row["miner_census"] == row["poppler_census"] == "checked"))
            _require((row["basis"] == "unread") == (row["coverage"] == "unread") == (row["geometry"] == "unread"))
            if row["basis"] == "unread":
                _require(row["transcripts"] == "unread")
            if row["geometry"] == "bounded":
                _require(row["transcripts"] != "unread")
            _require(all((row[k] == "unread") == (row["basis"] == "unread")
                         for k in STATES if k.startswith("third_") or k.endswith("_census")))
        return data
    except (ValueError, KeyError, TypeError):
        return None


def supplement(report, extra):
    """No partial supplement, including if just a control document has drifted."""
    try:
        _require(sha256(_json(report).encode()).hexdigest() == PIN)
        _require(type(extra) is dict and extra.keys() == TARGETS.keys())
        _require(all(checked_pair(owner, extra[owner], report["results"][owner]) for owner in TARGETS))
        return dict(scope="cells_162273700320", previous="matched", results=extra,
                    dates_assigned=0, approvals=0, publications=0, archive_writes=0, quarantine_changes=0)
    except (ValueError, KeyError, TypeError):
        return None


def encode(report, data):
    if type(data) is dict:
        expected = supplement(report, data.get("results"))
        if expected and data.keys() == expected.keys() and all(
            type(data[k]) is type(v) and data[k] == v for k, v in expected.items()
        ):
            payload = _json(expected)
            if len(payload) <= 4096:
                return payload
    return None


def _reduce(outcomes, default="checked"):
    if not outcomes:
        return "unread"
    bad = outcomes - {default}
    if not bad:
        return default
    if default == "literal" and len(bad) > 1:
        bad.discard("spacing")
    return next(iter(bad)) if len(bad) == 1 else "mixed"


def _identity(p, key):
    i = p.columns[key]
    if p.row.boxes[i] is None:
        return "bounds"
    if not prior._text(p.row.cells[i]):
        return "blank"
    if not p.row.agrees([i]):
        return "text"
    if key == "identifier" and p.identifiers != prior._tokens(p.row.second[i]):
        return "tokens"
    return "checked"


def _caption(row):
    """Test only the four explicitly labelled columns on an unread Catanzaro table."""
    if (len(row.cells) != 5 or not row.equal or not all(row.boxes)
            or any(prior._tokens(v) or prior.evidence.DAY.search(v or "") for v in row.cells)):
        return None
    cols = {}
    for key in (*IDENTITY, "activity"):
        hits = [i for i, v in enumerate(row.cells) if any(w in prior._fold(v) for w in prior.WORDS[key])]
        if len(hits) != 1:
            return None
        cols[key], = hits
    if len(set(cols.values())) != 4:
        return None
    # The other column can remain untyped. Never map it by elimination.
    i, = set(range(5)) - set(cols.values())
    title = prior._fold(row.cells[i])
    if DATE_CAPTION.fullmatch(title):
        cols["application"] = i
    return cols


def _probe(rows, doc):
    """A separate comparison set, with no writes to the population or ledger."""
    active, probes, structural = {}, [], set()
    for row in rows:
        number = row.locator[1]
        if any("ragionesociale" in prior._fold(c) for c in row.cells + row.second):
            active.pop(number, None)
            cols = _caption(row)
            if cols:
                active[number] = row, cols
                structural.add(row.locator)
            continue
        if number not in active or len(row.cells) != 5 or doc.ledger[row.locator] != "unresolved":
            continue
        header, cols = active[number]
        if row.table != header.table or row.locator <= header.locator:
            continue
        if (cols["identifier"] == 2 and row.equal and all(row.boxes)
                and [prior._text(c) for c in row.cells] == ["", "", "*", "", ""]
                and row.boxes[2][::2] == header.boxes[2][::2]):
            structural.add(row.locator)
            continue
        if (not prior._text(row.cells[cols["name"]])
                or not any(prior._text(row.cells[cols[k]]) for k in ("office", "identifier"))):
            continue
        probes.append(prior.Position(prior._key(*CAT), doc.role, row, header, cols, doc.original_sha256))
    return probes, structural


def _census(words, positions):
    """Keep location and multiplicity distinct even if whole-page totals agree."""
    seen, physical, failures = defaultdict(Counter), Counter(), set()
    for word in words:
        tokens = prior._tokens(word["text"])
        if not tokens:
            continue
        physical.update(tokens)
        owners = [p for p in positions if prior._inside(p.row.boxes[p.columns["identifier"]], *prior._xy(word))]
        if len(owners) != 1:
            failures.add("outside" if not owners else "overlap")
        else:
            seen[owners[0].row.locator].update(tokens)
    if failures:
        return _reduce(failures)
    if physical != Counter(v for p in positions for v in p.identifiers):
        return "multiplicity"
    if any(seen[p.row.locator] != Counter(p.identifiers) for p in positions):
        return "locator"
    return "checked"


def _touch(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _contains(a, b):
    return a[0] <= b[0] < b[2] <= a[2] and a[1] <= b[1] < b[3] <= a[3]


def _third(page, pdf, count):
    peer = pdf[count - 1]
    _require(peer.number == page.page_number - 1 == count - 1 and not peer.rotation
             and tuple(peer.rect[:2]) == (0, 0) and tuple(peer.cropbox) == tuple(peer.mediabox)
             and abs(peer.rect.width - page.width) <= .5 and abs(peer.rect.height - page.height) <= .5)
    words = peer.get_text("words", sort=True)
    _require(len(words) < 20000)
    return [dict(x0=x, top=y, x1=r, bottom=b, text=text) for x, y, r, b, text, *_ in words]


class _Page:
    """Verify ownership before interpreting a third reader's text as a field."""

    def __init__(self, rows, page, words, other, third):
        self.bounds = page.bbox
        self.boxes = [b for row in rows for b in row.boxes if b is not None]
        _require(all(len(b) == 4 and all(map(math.isfinite, b)) for b in self.boxes))
        self.readers = []
        self.cache = {}
        for source in (words, other, third):
            items = [((w["x0"], w["top"], w["x1"], w["bottom"]), w) for w in source]
            _require(all(all(map(math.isfinite, b)) and b[0] <= b[2] and b[1] <= b[3] for b, _ in items))
            self.readers.append(items)

    def reading(self, row, i):
        area = row.boxes[i]
        if (not area or not _contains(self.bounds, area) or not _contains(row.table, area)
                or area[1::2] != row.bounds[1::2]):
            return "bounds", None
        if area not in self.cache:
            if sum(_touch(area, box) for box in self.boxes) != 1:
                return "overlap", None
            for source in self.readers:
                if any(_touch(area, b) and not _contains(area, b) for b, _ in source):
                    return "crossing", None
            self.cache[area] = " ".join(w["text"] for b, w in self.readers[2] if _contains(area, b))
        return None, self.cache[area]

    def compare(self, p, key):
        i = p.columns[key]
        a, b = p.header.boxes[i], p.row.boxes[i]
        if (not a or not b or p.header.table != p.row.table or a[::2] != b[::2] or a[3] > b[1]):
            return "bounds"
        issue, label = self.reading(p.header, i)
        if issue:
            return issue
        if not label or prior._literal(label) != prior._literal(p.header.cells[i]):
            return "heading"
        issue, third = self.reading(p.row, i)
        if issue:
            return issue
        values = (p.row.cells[i] or "", p.row.second[i] or "", third)
        compact = tuple(map(prior._literal, values))
        if key in IDENTITY and not all(compact):
            return "blank"
        if len(set(compact)) == 1:
            if key == "identifier" and len(set(map(prior._tokens, values))) != 1:
                return "tokens"
            return "literal" if len(set(values)) == 1 else "spacing"
        if compact[0] == compact[1]:
            return "third_differs"
        if compact[0] == compact[2]:
            return "first_only"
        if compact[1] == compact[2]:
            return "second_only"
        return "all_differ"


@dataclass
class _Findings:
    pages: list = field(default_factory=list)
    flags: set = field(default_factory=set)
    readings: dict = field(default_factory=lambda: defaultdict(set))

    def observe(self, doc, rows, page, words, other, third):
        n = len(self.pages) + 1
        self.pages.append(len(rows))
        _require(self.pages == doc.pages and n == page.page_number and len(doc.ledger) == sum(self.pages)
                 and all(r.locator[0] == n and r.locator in doc.ledger for r in rows))
        current = [p for p in doc.positions if p.row.locator[0] == n]
        original = {p.row.locator for p in current}
        _require(original == {r.locator for r in rows if doc.ledger[r.locator] == "position"})
        for row in rows:
            if doc.ledger[row.locator] == "header":
                columns = prior._fields(doc.owner, doc.role, row.cells)
                if any(prior._text(v) for i, v in enumerate(row.cells) if i not in columns.values()):
                    self.flags.add("heading")
        for p in current:
            if any(prior._text(v) for i, v in enumerate(p.row.cells) if i not in p.columns.values()):
                self.flags.add("body")
            if not p.row.equal:
                self.flags.add("text")
            if any(p.row.boxes[i] is None for i in p.columns.values()):
                self.flags.add("bounds")
            for key in IDENTITY:
                self.readings[key].add(_identity(p, key))

        # In #1043 only the Catanzaro application PDF had no positions.
        probe = (doc.owner, doc.role) == CAT and not current
        subjects, structural = _probe(rows, doc) if probe else (current, set())
        covered = {p.row.locator for p in subjects}
        _require(len(subjects) == len(covered))
        covered.update(structural)
        if not subjects or any(doc.ledger[r.locator] == "unresolved" and r.locator not in covered for r in rows):
            self.flags.add("partial")
        frame = _Page(rows, page, words, other, third)
        for p in subjects:
            self.readings["basis"].add(
                "positions" if not probe else "date_caption" if "application" in p.columns else "four_columns"
            )
            for key in p.columns:
                slot = "third_" + (key if key in IDENTITY else "other")
                finding = frame.compare(p, key)
                self.readings[slot].add(finding)
                if finding in {"bounds", "overlap", "crossing"}:
                    self.readings["geometry"].add(finding)
                else:
                    self.readings["geometry"].add("bounded")
                    self.readings["transcripts"].add(finding)
        for kind, source in (("miner", words), ("poppler", other), ("third", third)):
            self.readings[kind + "_census"].add(_census(source, subjects))

    def result(self):
        def joint(a, b, default):
            return "both" if {a, b} <= self.flags else a if a in self.flags else b if b in self.flags else default

        out = dict.fromkeys(STATES, "unread")
        if self.readings["name"]:
            out.update(untyped=joint("heading", "body", "neither"), readback=joint("text", "bounds", "checked"))
            for key in IDENTITY:
                out[key] = _reduce(self.readings[key])
        if self.readings["basis"]:
            out.update(basis=_reduce(self.readings["basis"]),
                       geometry=_reduce(self.readings["geometry"], "bounded"),
                       transcripts=_reduce(self.readings["transcripts"], "literal"),
                       coverage="partial" if "partial" in self.flags else "enumerated")
            for key in STATES:
                if key.endswith("_census") or key.startswith("third_"):
                    out[key] = _reduce(self.readings[key], "literal" if key.startswith("third_") and
                                      not key.endswith("_census") else "checked")
        return out


class Observer:
    """Consume each already extracted page once. Failure cannot rewrite #1043."""

    def __init__(self, owner, chunks):
        self.owner = owner
        self.chunks = chunks
        self.docs = {}
        self.findings = {role: _Findings() for role in TARGETS[owner]}
        self.failed = False
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        for pdf in self.docs.values():
            try:
                pdf.close()
            except (Exception, SystemExit):
                self.failed = True
        self.closed = True

    def __call__(self, doc, page, rows, words, other):
        if self.failed or doc.role not in self.findings:
            return
        try:
            import pymupdf

            role = doc.role
            _require(doc.owner == self.owner and not self.closed)
            if role not in self.docs:
                raw = self.chunks[role][1]
                _require(doc.original_sha256 == sha256(raw).hexdigest())
                self.docs[role] = pymupdf.open(stream=raw, filetype="pdf")
            pdf = self.docs[role]
            _require(len(pdf) == len(page.pdf.pages))
            third = _third(page, pdf, len(doc.pages))
            self.findings[role].observe(doc, rows, page, words, other, third)
        except (Exception, SystemExit):
            self.failed = True

    def report(self, layouts, primary):
        if (self.failed or not self.closed or self.docs.keys() != self.findings.keys()
                or any(not f.pages or f.pages != layouts[role][0] for role, f in self.findings.items())):
            return None
        return checked_pair(self.owner, {r: f.result() for r, f in self.findings.items()}, primary)
