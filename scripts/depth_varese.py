"""One documentary group for the ten Varese listed sections of 26 December.

The same registration appears in several sections. Keep every occurrence for
comparison, including illegible ones, and count only unambiguous registrations.
No current-status or applicant inference. This module has no network access.
"""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from hashlib import sha256
from io import BytesIO, StringIO
import json

import review_varese as base


# Literal headings from the reviewed PDFs, including the punctuation of X.
_HEAD = base._TITLE.partition("Sezione I - ")[0] + "Sezione "
_TITLES = (base._TITLE, *(_HEAD + title for title in (
    "II - Confezionamento, fornitura e trasporto di calcestruzzo e di bitume",
    "III - Noli a freddo di macchinari",
    "IV - Fornitura di ferro lavorato",
    "V - Noli a caldo",
    "VI - Autotrasporti per conto di terzi",
    "VII - Guardiania dei cantieri",
    "VIII - Servizi funerari e cimiteriali",
    "IX - Ristorazione, gestione delle mense e catering",
    "X - Servizi ambientali, comprese le attività di raccolta, di trasporto nazionale e "
    "transfrontaliero,anche per conto terzi, di trattamento e di smaltimento dei rifiuti,nonchè "
    "le attività di risanamento e bonifica e gli altri servizi connessi alla gestione dei rifiuti",
)))
_SIZES = ((29, 29, 29, 29), (29, 27), (29, 29, 29, 2), (29, 12), (29, 29, 29, 29, 8),
          (29, 29, 29, 5), (7,), (9,), (12,), (28, 28, 26))
_PREVIOUS = "48de2eebe40eaf0611e12b24b549fbd49d1751e3c0e91ee07092273b9559bf6a"


def _digest(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def _page(source, page, index, size):
    import fitz

    # As in review_varese._page, match the borders to the drawn rectangles
    # as well as both grids. Section X has a longer heading and fewer rows.
    base._match((source.width, source.height, page.rect.width, page.rect.height), (841.89, 595.28) * 2)
    base._require(not (source.rotation or page.rotation or page.get_images() or page.first_annot or page.first_widget))
    left, = source.find_tables()
    right, = page.find_tables().tables
    top = 113.39 if index == 9 else 102.05
    base._require(len(left.rows) == len(right.rows) == size + 1)
    base._match(left.bbox, (base._X[0], top, base._X[-1], top + 17.01 + 14.17323 * size))
    stamp = base._text(page.get_text(clip=fitz.Rect(0, 0, page.rect.width, left.bbox[1])))
    independently = " ".join(w["text"] for w in source.extract_words() if w["bottom"] < left.bbox[1])
    base._require(stamp == base._text(independently) and stamp.startswith(_TITLES[index]))
    when = datetime.strptime(stamp.removeprefix(_TITLES[index]), " (elab. del %d/%m/%Y %H:%M:%S)")
    base._require(when.date() == base.OBSERVED)
    spans = [s for block in page.get_text("dict")["blocks"] for line in block["lines"] for s in line["spans"]]
    base._require(all(s["bbox"][3] <= left.bbox[3] for s in spans))
    draws = page.get_drawings()
    base._require(len(draws) == 8 * (size + 1))
    body = []
    top = left.bbox[1]
    for j, (one, two, a, b) in enumerate(zip(left.rows, right.rows, left.extract(), right.extract(), strict=True)):
        base._require(len(one.cells) == len(two.cells) == len(a) == len(b) == 8)
        bottom = top + (17.01 if j == 0 else 14.17323)
        for k, (u, v) in enumerate(zip(one.cells, two.cells, strict=True)):
            drawing = draws[j * 8 + k]
            base._require(drawing["type"] == "fs" and min(drawing["fill"]) > 0.89)
            base._match(u, (base._X[k], top, base._X[k + 1], bottom))
            base._match(u, v)
            base._match(u, drawing["rect"])
        if j == 0:
            base._require(tuple(a) == tuple(b) == base._HEADER)
        else:
            uncut, clear = base._lines(spans, top, bottom)
            body.append((tuple(a), tuple(b), uncut, clear))
        top = bottom
    return when, body


def _read(raw, index):
    import fitz
    import pdfplumber

    base._require(type(raw) is bytes and 0 < len(raw) <= 8 * 1024 * 1024 and raw.startswith(b"%PDF-"))
    sizes = _SIZES[index]
    with fitz.open(stream=raw, filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
        base._require(len(doc) == len(other.pages) == len(sizes))
        rows, stamps = [], set()
        for i, (source, size) in enumerate(zip(other.pages, sizes, strict=True)):
            when, body = _page(source, doc[i], index, size)
            stamps.add(when)
            rows.extend(body)
            source.close()
        base._require(len(stamps) == 1 and len(rows) == sum(sizes))
        return stamps.pop(), rows


def _reconcile(grids):
    # A name alone can veto, never merge. Each counter includes all views
    # of each physical row exactly once per possible key, including vetoes.
    names, codes, numbers = Counter(), Counter(), Counter()
    groups = defaultdict(list)
    for section, grid in enumerate(grids):
        for left, right, uncut, clear in grid:
            views = (left, right, uncut)
            names.update({base._name(r[1]) for r in views})
            codes.update(set().union(*(base._keys(r[4]) for r in views)))
            numbers.update({r[0].strip().lstrip("0") for r in views})
            if clear and left == right and tuple(map(base._text, left)) == uncut and base._candidate(left):
                # Full literal tuple includes number, identifier, name, seat,
                # dates and status. Disagreements are never resolved by majority.
                groups[left].append(section)
    admitted = {}
    for row, occurrences in groups.items():
        n = len(occurrences)
        if (len(set(occurrences)) == n == names[base._name(row[1])]
                == codes[row[4].lstrip("0")] == numbers[row[0]]):
            admitted[row] = occurrences
    return admitted


def _compare(first, second):
    base._require(len(first) == len(second) == 10)
    grids, early, late = [], [], []
    for index, (one, two) in enumerate(zip(first, second, strict=True)):
        base._require(one != two)
        a, rows = _read(one, index)
        b, again = _read(two, index)
        base._require(a < b and rows == again)
        grids.append(rows)
        early.append(a)
        late.append(b)
    base._require(max(early) < min(late))
    # Replacement is permitted only with exact continuity of the first
    # reviewed group. Vetoes in the new sectors must never hide a loss.
    base._require(_digest([base._TITLE, base._HEADER, grids[0]]) == _PREVIOUS)
    previous = _reconcile(grids[:1])
    admitted = _reconcile(grids)
    base._require(len(previous) == base._count(grids[0]) == 79)
    base._require(previous.keys() <= admitted.keys() and len(admitted) > len(previous))
    physical = sum(map(len, grids))
    accepted = sum(map(len, admitted.values()))
    return dict(listed=len(admitted), listed_rows=physical, accepted_rows=accepted,
                excluded_rows=physical - accepted, repeated_rows=accepted - len(admitted),
                sha256=_digest([_TITLES, base._HEADER, grids]))


def review(first: list[bytes], second: list[bytes]) -> dict:
    """Compare two ordered, separately archived passes. Return totals only."""
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return _compare(first, second)
    except Exception:
        raise ValueError("Varese listed sections verification failed") from None
