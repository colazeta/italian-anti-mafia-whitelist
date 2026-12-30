"""Private evidence for the six Parma headings. Never inherit a heading between tables."""
from collections import defaultdict
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from hashlib import sha256
import json
import logging
from math import isfinite
import os
from pathlib import Path
import re
import subprocess
import sys


if __name__ == "__main__" and sys.argv[1:] == ["--read"]:
    import resource

    folder = Path(__file__).resolve().parent
    sys.path[:0] = [str(folder.parent / "src"), str(folder)]
    resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (300, 300))
    resource.setrlimit(resource.RLIMIT_FSIZE, (50_000_000,)*2)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

import fiscal_parma_columns as old
from white_list_archive.acquisition.reuse_evidence import MIN_GROUP

original = old.original
require = old.require
MARKER = "[parma-headings]"
PROFILE = "837fe254df0f565163d0c6efa67001811c89b4a31fb8df51dd1b2806f8ba70fb"
INPUTS = "b98ff162528d86efa15dbfbfed1b7ea0a76d2d113366fcecb077c910f2792308"
FIXED = dict(method="parma_heading_cells_v1", previous_job=162312285455,
             previous_revision="4a87231c871f8f7a1d6b9767b3d7a2109727c343",
             previous_digest=PROFILE, verified_objects=6, inspected=4,
             bindings=0, official_date=None, source_edition_approved=False, population_complete=False,
             archive_writes=0, postgresql_writes=0, publications=0)
BAD = re.compile(r"[\x00-\x1f\ufffd\ue000-\uf8ff]|\(cid:\d+\)", re.I)
DAY = re.compile(r"\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}-\d{1,2}-\d{1,2}")
# A closed vocabulary of literal labels. Do not remove notes, footnotes,
# values, numbers, formula markers or the name of an adjacent column.
EXTENDED = {
    "registration": re.compile(r"(?:data )?(?:di )?(?:scadenza|fine validità) "
                               r"(?:(?:dell['’]|della )?iscrizione )?(?:in |nella )?white list"),
    "application": re.compile(r"(?:esito|stato) (?:del procedimento|dell['’]istruttoria) "
                              r"(?:di iscrizione|relativ[oa] all['’]istanza)"),
}
LABELS = tuple(f"label_{i}" for i in range(1, 7))
BODY = ("physical_rows", "document_axes", "local_axes", "local_labels", "compatible_rows")
LEVELS = {"checked", "partial", "review"}
VOCABULARY = {
    "sixth_term": {"expiry", "outcome", "procedure", "annotation", "compound", "empty", "unknown", "damaged"},
    "sixth_form": {"plain", "wrapped", "marked", "numbered", "empty", "damaged", "unread"},
    "sixth_edges": {"aligned", "spanning", "subdivided", "shifted", "unpaired"},
    "sixth_readback": {"match", "boundary", "spacing", "different", "damaged"},
    "extension": {"none", "separate", "blank", "open", "other_label"},
    "sixth_type": {"expiry", "outcome", "unverified"},
    "fifth_type": {"registration", "application", "unverified"},
    "labels_profile": {"registration", "application", "unverified"},
    "body_form": {"date_date", "date_text"},
    "block_source": {"single", "stacked", "disjoint_fragments", "spanning", "subdivided", "outside", "partial_labels",
                     "no_local_labels", "unread", "ambiguous"},
    "outside_band": {"empty", "unrelated", "six_labels", "partial_labels", "unread"},
}


def _uniform(values):
    seen = set(values)
    return seen.pop() if len(seen) == 1 else "review"


def _coverage(values):
    total = len(values)
    hits = sum(values)
    if total and hits == total:
        return "checked"
    return "partial" if min(hits, total-hits) >= MIN_GROUP else "review"


@dataclass(frozen=True, repr=False)
class Row:
    boxes: tuple
    cells: tuple

    @property
    def body(self):
        return (len(self.cells) >= 6 and self.cells[0].casefold().startswith("sezione ")
                and bool(original._DMY_SLASH.fullmatch(self.cells[4])))

    @property
    def heading(self):
        kind, columns = old.profile(self.cells)
        return bool(kind or (sum(columns) >= 2 and not any(original._DMY_SLASH.fullmatch(v) for v in self.cells)))


class Words:
    """Bounded, line-ordered Poppler words. A crossing word cannot witness a cell."""

    def __init__(self, page, rect):
        require(abs(page.width-rect.width) <= .5 and abs(page.height-rect.height) <= .5)
        self.width, self.height = page.width, page.height
        self.bands = defaultdict(list)
        for word in page.words:
            x, y, z, t = (word[k] for k in ("x0", "top", "x1", "bottom"))
            require(all(isfinite(v) for v in (x, y, z, t)) and x < z and y < t and len(word["text"]) <= 2048)
            # PDF margins can contain off-page text. Never index a large, unbounded range.
            for band in range(max(0, int(y//16)), int(min(t, self.height)//16)+1):
                self.bands[band].append(word)

    def read(self, box):
        x, y, z, t = box
        if not (0 <= x < z <= self.width+.5 and 0 <= y < t <= self.height+.5):
            return None
        found = {}
        for band in range(int(y//16), int(t//16)+1):
            for word in self.bands[band]:
                a, b, d, e = (word[k] for k in ("x0", "top", "x1", "bottom"))
                if not (a < z and x < d and b < t and y < e):
                    continue
                if a < x-.5 or d > z+.5 or b < y-.5 or e > t+.5 or not word["text"]:
                    return None
                found[id(word)] = word
        rows = []
        for word in sorted(found.values(), key=lambda w: (w["top"], w["x0"])):
            if not rows or word["top"]-rows[-1][0]["top"] > 2:
                rows.append([])
            rows[-1].append(word)
        chunks = []
        for line in rows:
            line.sort(key=lambda w: w["x0"])
            if any(l["x1"] > r["x0"]+.5 for l, r in zip(line, line[1:])):
                return None
            chunks.append(" ".join(w["text"] for w in line))
        return "\n".join(chunks)


def _body_form(row):
    primary, last = row.cells[4:6]
    if not original._valid_date(primary) or not last or BAD.search(last):
        return "review"
    if original._valid_date(last):
        return "date_date"
    if any(c.isalpha() for c in last) and not DAY.search(last):
        return "date_text"
    return "review"


def _term(value):
    """Only classify words. A mention, even unambiguous, does not establish a label."""
    if not value:
        return "empty"
    if BAD.search(value):
        return "damaged"
    s = value.casefold()
    mentions = {k for k, pattern in (
        ("expiry", r"\b(?:scadenza|validità|validita)\b"),
        ("outcome", r"\b(?:esito|stato)\b"),
        ("procedure", r"\b(?:provvedimento|decisione|procedimento|istruttoria)\b"),
        ("annotation", r"\b(?:nota|note|annotazioni|annotazione|osservazioni)\b"),
    ) if re.search(pattern, s)}
    if "outcome" in mentions:
        mentions.discard("procedure")
    return "compound" if len(mentions) > 1 else next(iter(mentions), "unknown")


def _form(value, lines):
    if not value:
        return "empty"
    if BAD.search(value):
        return "damaged"
    if any(c.isdigit() for c in value):
        return "numbered"
    if not old.label(value):
        return "marked"
    return "wrapped" if sum(bool(original._clean(s)) for s in lines.splitlines()) > 1 else "plain"


def _type(value, index):
    text = value.casefold()
    if not re.fullmatch(r"[a-zàèéìòù '‘’]+", text):
        return "unverified"
    labels = (("iscrizione", "presentazione|domanda|istanza|richiesta"), ("scadenza|validit[àa]", "esito|stato"))
    types = []
    for kind, grammar in (("registration", old.REGISTRATION), ("application", old.APPLICATION)):
        keyword = labels[index][int(kind == "application")]
        if (re.search(r"\b(?:" + keyword + r")\b", text) and
                (re.fullmatch(grammar[index], old.label(value)) or index == 1 and EXTENDED[kind].fullmatch(text))):
            types.append(kind)
    return types[0] if len(types) == 1 else "unverified"


def _extension(row):
    if len(row.boxes) == 6:
        return "none"
    if any(_type(v, 1) != "unverified" for v in row.cells[6:]):
        return "other_label"
    if any(row.cells[6:]):
        return "separate"
    return "open" if any(not b for b in row.boxes[6:]) else "blank"


def _following(rows, index):
    # A later row with similar column widths does not pair across a new heading.
    previous = rows[index]
    for row in rows[index+1:index+4]:
        if (row.heading or not any(row.cells) or len(row.boxes) < 6
                or not previous.boxes[5] or not row.boxes[5]
                or abs(previous.boxes[5][3]-row.boxes[5][1]) > .5):
            return None
        if row.body:
            return row
        previous = row
    return None


def _edges(row, follower):
    if not follower or len(row.boxes) < 6 or not row.boxes[5] or not follower.boxes[5]:
        return "unpaired"
    x, _, z, _ = row.boxes[5]
    left, _, right, _ = follower.boxes[5]
    if abs(x-left) > .5:
        return "shifted"
    if abs(z-right) <= .5:
        return "aligned"
    if z > right and any(b and abs(z-b[2]) <= .5 for b in follower.boxes[6:]):
        return "spanning"
    if z < right and any(b and abs(right-b[2]) <= .5 for b in row.boxes[6:]):
        return "subdivided"
    return "shifted"


@dataclass(frozen=True, repr=False)
class Face:
    flags: tuple
    fifth: str
    sixth: str
    profile: str
    form: str
    term: str
    geometry: str
    verified: bool
    readback: str
    extension: str


def _face(row, follower, second, words):
    checks, lines, native = [], [], []
    for box, value in zip(row.boxes[:6], row.cells[:6], strict=True):
        line = words.read(box) if box else None
        observed = second(box) if box else None
        checks.append(line is not None and not BAD.search(value) and observed is not None
                      and original._clean(line) == value == original._clean(observed))
        native.append(observed)
        lines.append(line)
    require(len(checks) == 6)
    value = row.cells[5]
    paired = native[5] is not None and original._clean(native[5]) == value
    readback = ("damaged" if BAD.search(value) else "different" if not paired else
                "boundary" if lines[5] is None else "match" if checks[5] else
                "spacing" if original._clean(lines[5]).replace(" ", "") == value.replace(" ", "") else "different")
    # MuPDF can emit empty runs for other columns on this baseline. Only
    # Poppler's independently grouped nonempty lines establish wrapping.
    if checks[5]:
        native[5] = lines[5]
    return _labels(row.cells, checks, native, _edges(row, follower), paired, readback, _extension(row))


def _labels(cells, checks, lines, geometry, paired=True, readback="match", extension="none"):
    fifth = _type(cells[4], 0) if checks[4] else "unverified"
    tail = _type(cells[5], 1) if checks[5] else "unverified"
    sixth = {"application": "outcome", "registration": "expiry"}.get(tail, "unverified")
    flags = tuple(checked and bool(re.fullmatch(pattern, old.label(value))) for checked, pattern, value in
                  zip(checks[:4], old.HEADINGS, cells[:4], strict=True))
    flags += (fifth != "unverified", sixth != "unverified")
    profile = fifth if all(flags) and fifth == tail else "unverified"
    return Face(flags, fifth, sixth, profile, _form(cells[5], lines[5]) if paired else "unread",
                _term(cells[5]) if paired else "review", geometry, all(checks), readback, extension)


def _join(rows, follower, second, words):
    """Only independent, whole words in contiguous ruled rectangles can form a stacked label."""
    if len(rows) not in (2, 3) or any(row.body or not any(row.cells[:6]) for row in rows):
        return None
    if any(old.witness(r.cells, r.boxes, second) != "agreed" or not old.aligned(r.boxes, follower.boxes)
           or old.profile(r.cells)[0] or not _face(r, follower, second, words).verified for r in rows):
        return None
    if any(abs(a.boxes[0][3]-b.boxes[0][1]) > .5 for a, b in zip(rows, [*rows[1:], follower])):
        return None
    pieces = list(zip(*(r.cells[:6] for r in rows), strict=True))
    terms = set(("sezione sezioni di attività attivita settore denominazione sociale impresa ragione ditta "
                 "sede legale indirizzo comune codice fiscale partita iva data prima scadenza iscrizione "
                 "presentazione domanda istanza richiesta esito stato della dell del in nella white list "
                 "fine validità validita procedimento istruttoria").split())
    split = False
    for parts in pieces:
        if sum(bool(p) for p in parts) > 1:
            split = True
            if any(t not in terms for p in parts for t in re.findall(r"[a-zàèéìòù]+", p.casefold())):
                return None
    cells = tuple(original._clean(" ".join(parts)) for parts in pieces)
    face = _labels(cells, (True,)*6, cells, "aligned")
    if face.profile != "unverified":
        return Block("stacked", rows[-1].boxes, face.profile) if split else Block("disjoint_fragments")
    return None


def _outside(follower, lower, second, words):
    """An unruled caption outside a table can never authorize a row heading."""
    upper = follower.boxes[0][1]
    lower = max(lower, upper-60)
    if upper <= lower:
        return "unread"
    cells = []
    for left, _, right, _ in follower.boxes[:6]:
        box = (left, lower, right, upper)
        raw = words.read(box)
        if raw is None or BAD.search(original._clean(raw)) or original._clean(raw) != original._clean(second(box)):
            return "unread"
        cells.append(original._clean(raw))
    if not any(cells):
        return "empty"
    face = _labels(cells, (True,)*6, cells, "unpaired")
    if face.profile != "unverified":
        return "six_labels"
    return "partial_labels" if sum(face.flags) >= 2 else "unrelated"


@dataclass(frozen=True, repr=False)
class Block:
    source: str
    boxes: tuple = ()
    profile: str = "unverified"


def _block(prefix, follower, second, words):
    """Interpret only the preceding local band. Multiple possible readings veto it."""
    if not prefix:
        return Block("no_local_labels")
    row = prefix[-1]
    if len(row.cells) < 6 or old.witness(row.cells, row.boxes, second) != "agreed":
        return Block("unread")
    if abs(row.boxes[0][3]-follower.boxes[0][1]) > .5:
        return Block("no_local_labels")
    direct = _face(row, follower, second, words)
    if direct.geometry in ("spanning", "subdivided"):
        return Block(direct.geometry)
    if not direct.verified or not old.aligned(row.boxes, follower.boxes):
        return Block("unread")
    if direct.profile != "unverified":
        if len(prefix) > 1 and prefix[-2].heading:
            other = prefix[-2]
            if (not other.boxes[0] or abs(other.boxes[0][3]-row.boxes[0][1]) <= .5
                    and (_face(other, row, second, words).profile != direct.profile
                         or old.witness(other.cells, other.boxes, second) != "agreed"
                         or not old.aligned(row.boxes, other.boxes))):
                return Block("ambiguous")
        return Block("single", row.boxes, direct.profile)
    joined = [face for size in (2, 3) if len(prefix) >= size
              and (face := _join(prefix[-size:], follower, second, words))]
    if len(joined) > 1:
        return Block("ambiguous")
    if joined:
        return joined[0]
    return Block("partial_labels", row.boxes) if sum(direct.flags) >= 2 else Block("no_local_labels")


class Probe:
    """Private, one-document evidence. No state or reference boxes are shared between PDFs."""

    def __init__(self):
        self.heads, self.unresolved, self.axes = [], [], []
        self.rows, self.sources, self.margins = [], [], []

    def table(self, rows, lower, second, words):
        active, prefix, last = None, [], None
        for index, row in enumerate(rows):
            require(len(row.cells) == len(row.boxes))
            if row.heading:
                follower = _following(rows, index)
                face = _face(row, follower, second, words)
                self.heads.append(face)
                if not old.profile(row.cells)[1][5]:
                    self.unresolved.append(face)
                if face.verified and all(face.flags[:5]) and old.witness(row.cells, row.boxes, second) == "agreed":
                    self.axes.append(row.boxes)
            if not row.body:
                active = None
                prefix = [*prefix[-2:], row]
                continue
            # The frozen report already checked every cell of each such row in
            # MuPDF. Verify its geometry before consulting the third reader.
            require(all(b and len(b) == 4 and all(isfinite(v) for v in b)
                        and b[0] < b[2] and b[1] < b[3] for b in row.boxes[:6]))
            require(all(abs(a[2]-b[0]) <= .5 and abs(a[1]-b[1]) <= .5 and abs(a[3]-b[3]) <= .5
                        for a, b in zip(row.boxes[:5], row.boxes[1:6])))
            if active and abs(last.boxes[0][3]-row.boxes[0][1]) > .5:
                active = None
            if not active:
                active = _block(prefix, row, second, words)
                if not index:
                    margin = _outside(row, lower, second, words)
                    self.margins.append(margin)
                    if margin in {"six_labels", "partial_labels"}:
                        active = Block("outside")
                self.sources.append(active.source)
            # A displaced body row also interrupts the claim for subsequent rows.
            if active.boxes and not old.aligned(active.boxes, row.boxes):
                active = Block("unread")
            form = _body_form(row)
            aligned = bool(active.boxes)
            labelled = aligned and active.profile != "unverified"
            literal = all(row.cells[:6]) and bool(old.SECT.match(row.cells[0]))
            # Check Poppler's independent word rectangles in both relevant columns.
            physical = all((value := words.read(row.boxes[i])) is not None
                           and original._clean(value) == row.cells[i] and not BAD.search(row.cells[i]) for i in (4, 5))
            matching = (labelled and physical and literal and (active.profile, form) in {
                ("registration", "date_date"), ("application", "date_text")})
            self.rows.append((row.boxes, form, physical, aligned, labelled, matching))
            last, prefix = row, []

    def summary(self, prior):
        require(len(self.heads) == prior["header_like"] and len(self.rows) == prior["examined"]
                and len(self.unresolved) == prior["header_like"] - prior["label_6"])
        references = [all(old.aligned(head, row[0]) for head in self.axes) and bool(self.axes) for row in self.rows]
        measures = ([row[2] for row in self.rows], references, *([row[i] for row in self.rows] for i in (3, 4, 5)))
        return dict(
            **{name: _coverage([h.flags[i] for h in self.heads]) for i, name in enumerate(LABELS)},
            **{name: _coverage(values) for name, values in zip(BODY, measures, strict=True)},
            fifth_type=_uniform(h.fifth for h in self.heads),
            labels_profile=_uniform(h.profile for h in self.heads),
            sixth_type=_uniform(h.sixth for h in self.unresolved),
            sixth_form=_uniform(h.form for h in self.unresolved),
            sixth_term=_uniform(h.term for h in self.unresolved),
            sixth_edges=_uniform(h.geometry for h in self.unresolved),
            sixth_readback=_uniform(h.readback for h in self.unresolved),
            extension=_uniform(h.extension for h in self.unresolved),
            block_source=_uniform(self.sources), outside_band=_uniform(self.margins),
            body_form=_uniform(row[1] for row in self.rows),
        )


def _document(raw, grid, prior):
    import pymupdf
    from recover_current_holds import _poppler

    require(prior["row_geometry"] == prior["row_different_text"] == 0
            and prior["examined"] == sum(prior[k] for k in ("registration_aligned", "application_aligned",
                                                            "without_header", "column_shift")))
    pages = _poppler(raw, prior["pages"])
    tables = defaultdict(list)
    for page, table, boxes, cells in grid.physical:
        tables[page, table].append(Row(boxes, cells))
    require(len(tables) == prior["tables"] and len(grid.physical) == prior["grid"]
            and {p for p, _ in tables} == set(range(len(pages))))
    result = Probe()
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        require(len(doc) == len(pages))
        for i, page in enumerate(pages):
            sheet = doc[i]
            require(not sheet.rotation)
            words = Words(page, sheet.rect)
            second = original._reader(sheet)
            lower = 0
            for key in sorted(k for k in tables if k[0] == i):
                rows = tables[key]
                result.table(rows, lower, second, words)
                lower = max(lower, max(b[3] for r in rows for b in r.boxes if b))
    return result.summary(prior)


def _pins():
    require(original._digest(original._PAIRS) == INPUTS)
    result = {}
    for _, _, landing, size, pair in original._PAIRS:
        result[landing] = (size, original.MAX_HTML)
        for _, _, digest, length, _ in pair:
            result[digest] = (length, 1_500_000)
    require(len(result) == 6 and all(0 < size <= limit for size, limit in result.values()))
    return result


class _Memory:
    def __init__(self, blobs):
        self.remaining = dict(blobs)

    def read_digest_verified(self, key):
        return self.remaining.pop(key)


def _measure(blobs):
    saved = {}

    def capture(label, role, raw, grid):
        key = label, role
        require(key in old.PINS and key not in saved)
        saved[key] = raw, grid

    store = _Memory(blobs)
    previous = old.run(store, observer=capture)
    require(not store.remaining and saved.keys() == old.PINS.keys()
            and previous["inspected"] == 4 and previous["failed"] == 0
            and original._digest(previous) == PROFILE)
    documents = {}
    for key in old.PINS:
        name = "_".join(key)
        documents[name] = _document(*saved.pop(key), previous["documents"][name])
    return _validate(dict(FIXED, documents=documents))


def _validate(report):
    require(type(report) is dict and report.keys() == FIXED.keys() | {"documents"})
    require(all(type(report[k]) is type(v) and report[k] == v for k, v in FIXED.items()))
    documents = report["documents"]
    require(type(documents) is dict and documents.keys() == {"_".join(k) for k in old.PINS})
    for key, row in documents.items():
        require(type(row) is dict and row.keys() == VOCABULARY.keys() | set(LABELS) | set(BODY)
                and all(type(v) is str for v in row.values()))
        require(all(row[k] in LEVELS for k in LABELS+BODY))
        require(all(row[k] in allowed | {"review"} for k, allowed in VOCABULARY.items()))
        require(key == "candidate_listed" or all(row[k] != "partial" for k in LABELS))
        if row["labels_profile"] in {"registration", "application"}:
            require(all(row[k] == "checked" for k in LABELS) and row["fifth_type"] == row["labels_profile"])
            tail = "expiry" if row["labels_profile"] == "registration" else "outcome"
            require(row["sixth_type"] in {"review", tail})
        if row["sixth_type"] in {"expiry", "outcome"}:
            require(row["sixth_readback"] == "match" and row["sixth_term"] == row["sixth_type"])
        if row["fifth_type"] in {"registration", "application"}:
            require(row["label_5"] == "checked")
        if row["local_labels"] == "checked":
            require(row["local_axes"] == "checked")
        if row["compatible_rows"] == "checked":
            require(row["local_labels"] == row["physical_rows"] == "checked")
    return report


def _child():
    logging.disable(logging.CRITICAL)
    with open(os.devnull, "w") as stream, redirect_stderr(stream), redirect_stdout(stream):
        blobs = {}
        for key, (size, _) in _pins().items():
            data = sys.stdin.buffer.read(size)
            require(len(data) == size and sha256(data).hexdigest() == key)
            blobs[key] = data
        require(not sys.stdin.buffer.read(1))
        value = _measure(blobs)
    print(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False))


def _object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def run(store):
    from fiscal_pdf_dates import SAFE_ENV

    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            data = b"".join(original._read(store, key, size, limit) for key, (size, limit) in _pins().items())
            completed = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "--read"],
                                       input=data, env=SAFE_ENV, timeout=360, check=True,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            require(len(completed.stdout) <= 6000)
            return _validate(json.loads(completed.stdout, object_pairs_hook=_object))
    finally:
        logging.disable(previous)


def _trusted():
    from review_current_holds import _trusted as trust
    if os.getenv("GITHUB_REPOSITORY") != old.REPOSITORY or not trust(MARKER):
        return False
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    msg = event["head_commit"]["message"]
    return (event["repository"]["full_name"] == old.REPOSITORY and event["ref"] == "refs/heads/main"
            and event["after"] == event["head_commit"]["id"] == os.environ["GITHUB_SHA"]
            and msg.split().count(MARKER) == msg.casefold().count(MARKER) == 1
            and not any(m in msg.casefold() for m in (old.MARKER, "[population-links]"))
            and subprocess.check_output(["git", "rev-parse", "HEAD"], timeout=10).decode().strip() == event["after"])


def main(args):
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        if args or not _trusted():
            return 1
        from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            config = StoreConfig.from_env()
            result = _validate(run(EvidenceStore(client_for(config), config)))
            text = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
            require(len(text) <= 6000)
        print("parma_headings", text)
        return 0
    except (Exception, SystemExit):
        print("parma_headings unavailable")
        return 1
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    if sys.argv[1:] == ["--read"]:
        try:
            _child()
        except (Exception, SystemExit):
            raise SystemExit(1) from None
    else:
        raise SystemExit(main(sys.argv[1:]))
