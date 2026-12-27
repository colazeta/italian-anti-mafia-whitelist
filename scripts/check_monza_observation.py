"""Private replay of one Monza PDF. Return only a conservative application count."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
import re
import unicodedata


URL = ("https://prefettura.interno.gov.it/sites/default/files/105/2026-10/"
       "white-list-del-27.10.2026.pdf")
SIZE = 1017279
DIGEST = "6a5c9797f790d41fca983bf7fd65e74deec18ea77f6efa0329f70275e94c8090"
OBSERVED = "2026-12-26"
_AS_OF = date(2026, 10, 27)
_PAGES, _ROWS = 220, 421
# The third heading is blank. The value is a collision and quality check only.
_HEADER = ("RagioneSociale", "Sedelegale", "", "Attivitàpercuièrichiestal'iscrizione",
           "Dataistanzaiscrizione", "Dataistanzapermanenza", "Dataiscrizione")
_X = (43.5, 175.8, 268.0, 400.2, 526.3, 604.6, 708.7, 797.1)
# Four bottom rows have incomplete rules in pdfplumber. Three also disagree
# with PyMuPDF on text. None of these rows may supply a candidate.
_MISSING = Counter({(6, 7): 2, (2,): 1, (4,): 1})
_CONFLICTS = Counter({(7,): 1, (2,): 1, (4,): 1})


def _compact(value):
    return "".join(unicodedata.normalize("NFC", value or "").split())


def _name(value):
    return re.sub(r"[\W_]", "", _compact(value).casefold())


def _key(value):
    # Only for blocking collisions. A candidate always needs the literal digits.
    return _compact(value).lstrip("0")


def _identifier(value):
    if not re.fullmatch(r"[0-9]{11}", value) or value == "0" * 11:
        return False
    digits = list(map(int, value))
    return (sum(digits[::2]) + sum(2 * n - (9 if n >= 5 else 0) for n in digits[1::2])) % 10 == 0


def _candidate(values):
    name, seat, key, activity, applied, retained, listed = values
    if (not all(_name(v) for v in (name, seat, activity)) or not _identifier(key)
            or retained != "" or listed != "" or not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", applied)):
        return False
    try:
        return date(2012, 1, 1) <= datetime.strptime(applied, "%d/%m/%Y").date() <= _AS_OF
    except ValueError:
        return False


def _blank(page, box):
    import fitz

    # Drop only the ruling, render at 144 dpi and reject even faint marks.
    x0, y0, x1, y1 = box
    inside = fitz.Rect(x0 + 0.75, y0 + 0.75, x1 - 0.75, y1 - 0.75)
    image = page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=inside, colorspace=fitz.csGRAY, alpha=False)
    return (image.width >= inside.width * 2 and image.height >= inside.height * 2
            and min(image.samples) == 255)


def _geometry(left, right, top):
    if len(left) != 7 or len(right) != 7 or None in right:
        raise ValueError()
    bottom = right[0][3]
    if not top + 20 <= bottom <= 595.2:
        raise ValueError()
    for j, (a, b) in enumerate(zip(left, right)):
        target = (_X[j], top, _X[j + 1], bottom)
        if not all(abs(v - w) <= 0.5 for v, w in zip(b, target, strict=True)):
            raise ValueError()
        if a is not None and not all(abs(v - w) <= 0.5 for v, w in zip(a, b, strict=True)):
            raise ValueError()
    return bottom


def _read(doc, other, *, inspect_row=None):
    if len(doc) != _PAGES or len(other.pages) != _PAGES:
        raise ValueError()
    rows = []
    missing, conflicts = Counter(), Counter()
    for i, source in enumerate(other.pages):
        page = doc[i]
        left, = source.find_tables()
        right, = page.find_tables().tables
        top = 147.6
        if not 2 <= len(left.rows) <= 9:
            raise ValueError()
        aligned = zip(left.rows, right.rows, left.extract(), right.extract(), strict=True)
        for j, (one, two, a, b) in enumerate(aligned):
            top = _geometry(one.cells, two.cells, top)
            if len(a) != 7 or len(b) != 7:
                raise ValueError()
            absent = tuple(k for k, box in enumerate(one.cells, 1) if box is None)
            diff = tuple(k for k, (v, w) in enumerate(zip(a, b), 1) if _compact(v) != _compact(w))
            if not j:
                if absent or diff or tuple(map(_compact, a)) != _HEADER:
                    raise ValueError()
                continue
            if absent:
                if j != len(left.rows) - 1:
                    raise ValueError()
                missing[absent] += 1
            if diff:
                if not set(diff) <= set(absent):
                    raise ValueError()
                conflicts[diff] += 1
            # Keep all keys and names, including those from excluded rows.
            # Never mistake an absent box or a null reader value for empty text.
            if a[0] is None or b[0] is None or a[2] is None or b[2] is None:
                raise ValueError()
            aligned_values = not absent and not diff and None not in a and None not in b
            if inspect_row is not None:
                inspect_row(page, one.cells, a, b, aligned_values)
            eligible = (aligned_values and a[2] == b[2] and a[4:] == b[4:] and _candidate(a))
            rows.append((_name(a[0]), _key(a[2]), i, one.cells[5:] if eligible else None))
        source.close()
    if len(rows) != _ROWS or missing != _MISSING or conflicts != _CONFLICTS:
        raise ValueError()
    return rows


def _count(doc, rows):
    names = Counter(r[0] for r in rows)
    keys = Counter(r[1] for r in rows)
    return sum(1 for name, key, i, boxes in rows
               if boxes and names[name] == keys[key] == 1
               and all(_blank(doc[i], box) for box in boxes))


def verify(path, expected):
    """Check exact bytes and the complete two-reader comparison without exposing cells."""
    try:
        if type(expected) is not int or expected < 10:
            raise ValueError()
        with Path(path).open("rb") as source:
            raw = source.read(SIZE + 1)
        if len(raw) != SIZE or sha256(raw).hexdigest() != DIGEST:
            raise ValueError()
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            import fitz
            import pdfplumber

            with fitz.open(stream=raw, filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
                if _count(doc, _read(doc, other)) != expected:
                    raise ValueError()
        return expected
    except Exception:
        raise ValueError("Monza aggregate verification failed") from None
