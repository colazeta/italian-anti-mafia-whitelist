"""Private replay of Verona's numbered applicant grid on one exact PDF."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
import re
import unicodedata


URL = ("https://prefettura.interno.gov.it/sites/default/files/89/2026-12/"
       "richiedenti-21-12-2026ori.xls_.pdf")
SIZE = 334446
DIGEST = "774a31905ccbd3b009020e7652e372be46af216f7dc77d6400d6a053d7db935c"
OBSERVED = "2026-12-26"
_FIRST_SEEN = date(2026, 12, 22)
_ROWS = (14, 18, 16, 17, 16, 17, 17, 16, 16, 17, 17, 17, 16, 16, 16, 15, 8)
_X = (23.5, 56.82, 165.2, 296.51, 383.77, 526.24, 571.7)
_HEADER = ("NUMEROPROGRESSIVO", "RAGIONESOCIALE", "SEDELEGALE",
           "CODICEFISCALE/PARTITAIVA", "ATTIVITÀPERCUIÈRICHIESTAL'ISCRIZIONE",
           "DATADIPRESENTAZIONEDELL'ISTANZA")


def _compact(value):
    return "".join(unicodedata.normalize("NFC", value or "").split())


def _name(value):
    return re.sub(r"[\W_]", "", _compact(value).casefold())


def _keys(value):
    # For vetoes only. Include embedded keys and possible dropped leading zeroes.
    return {digits[i:i+11].lstrip("0") for digits in re.findall("[0-9]{10,}", _compact(value))
            for i in range(max(1, len(digits) - 10))}


def _candidate(values):
    name, seat, identifier, activity, applied = values
    if (not all(_name(x) for x in (name, seat, activity))
            or not re.fullmatch(r"(?:IT)?[0-9]{11}", identifier)
            or not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", applied)):
        return False
    digits = list(map(int, identifier[-11:]))
    checksum = sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])
    if not any(digits) or checksum % 10:
        return False
    try:
        return date(2012, 1, 1) <= datetime.strptime(applied, "%d/%m/%Y").date() <= _FIRST_SEEN
    except ValueError:
        return False


def _match(a, b):
    if not all(abs(v - w) <= 0.5 for v, w in zip(a, b, strict=True)):
        raise ValueError()


def _geometry(left, right, top):
    if len(left) != 5 or len(right) != 6 or None in right:
        raise ValueError()
    bottom = right[0][3]
    if not top + 20 <= bottom <= 818:
        raise ValueError()
    for j, box in enumerate(right):
        _match(box, (_X[j], top, _X[j + 1], bottom))
        if j and left[j - 1] is not None:
            _match(left[j - 1], box)
    return bottom


def _sequence(words, box, number, expected):
    # pdfplumber does not recognise the number column as separate cells.
    x0, y0, x1, y1 = box
    inside = [text for x, y, text in words if x0 < x < x1 and y0 < y < y1]
    if inside != [str(expected)] or number != str(expected):
        raise ValueError()


def _ink(image, box):
    x, y, u, v = box
    # Ignore the grid lines. Require visible marks inside each cell at 144 dpi.
    area = image.crop((round(2*x)+3, round(2*y)+3, round(2*u)-3, round(2*v)-3))
    return area.getextrema()[0] < 128


def _page(source, page, index, *, literals=None):
    import fitz

    _match((source.width, source.height, page.rect.width, page.rect.height), (595.3, 841.9) * 2)
    if source.rotation or page.rotation or page.get_images():
        raise ValueError()
    left, *extra = source.find_tables()
    right, = page.find_tables().tables
    size = _ROWS[index] + (index == 0)
    a, b = left.extract(), right.extract()
    if len(a) != size or len(left.rows) != size or len(b) != len(right.rows):
        raise ValueError()
    if index == len(_ROWS) - 1:
        # A separate narrow legend is included in PyMuPDF's last table.
        legend, = extra
        _match(legend.bbox, (23.58, 569.29, 56.82, 640.12))
        if (len(legend.rows) != 10 or len(b) != size + 30
                or any(any(map(_compact, row[1:])) for row in b[size:])):
            raise ValueError()
    elif extra or len(b) != size:
        raise ValueError()

    words = [((w["x0"]+w["x1"])/2, (w["top"]+w["bottom"])/2, w["text"])
             for w in source.extract_words()]
    top = 108.3 if index else 205.6
    margins = [w for _, y, w in words if y < top or y > left.bbox[3]]
    outside = _compact("".join(margins)).upper()
    if ("ISCRITTE" in outside or "RAGIONESOCIALE" in outside
            or any(re.search("[0-9]{10}", w) for w in margins)
            or ("RICHIEDENTI" in outside) != (index == 0)):
        raise ValueError()
    image = page.get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY, alpha=False).pil_image()
    for j, row in enumerate(a):
        lboxes, rboxes = left.rows[j].cells, right.rows[j].cells
        if len(row) != (5 if index else 6) or len(b[j]) != 6:
            raise ValueError()
        top = _geometry(lboxes[-5:], rboxes, top)
        if not index and not j:
            _match(lboxes[0], rboxes[0])
            if any(tuple(_compact(v).upper() for v in header) != _HEADER for header in (row, b[j])):
                raise ValueError()
            continue
        _sequence(words, rboxes[0], b[j][0], sum(_ROWS[:index]) + j + bool(index))
        one, two = row[-5:], b[j][1:]
        absent = tuple(k for k, box in enumerate(lboxes[-5:]) if box is None)
        diff = tuple(k for k, (v, w) in enumerate(zip(one, two)) if _compact(v) != _compact(w))
        if diff != absent or None in two:
            raise ValueError()
        names = {_name(one[0]), _name(two[0])}
        keys = _keys(one[2]) | _keys(two[2])
        eligible = (not absent and None not in one and one[2] == two[2] and one[4] == two[4]
                    and _candidate(one) and all(_ink(image, box) for box in rboxes))
        if literals is not None:
            literals.append((one[0], one[2]))
        yield names, keys, eligible, absent


def _count(rows):
    names, keys = Counter(), Counter()
    for labels, ids, *_ in rows:
        names.update(labels)
        keys.update(ids)
    return sum(1 for labels, ids, ok, _ in rows if ok and len(labels) == len(ids) == 1
               and names[next(iter(labels))] == keys[next(iter(ids))] == 1)


def _read(doc, other, *, fiscal=None):
    literals = []
    if len(doc) != len(_ROWS) or len(other.pages) != len(_ROWS):
        raise ValueError()
    rows = []
    for index, source in enumerate(other.pages):
        current = list(_page(source, doc[index], index, literals=literals))
        if len(current) != _ROWS[index] or not any(row[2] for row in current):
            raise ValueError()
        rows.extend(current)
        source.close()
    if Counter(row[3] for row in rows) != Counter({(): 266, (2,): 2, (3,): 1}):
        raise ValueError()
    if fiscal is not None:
        names = Counter(n for labels, *_ in rows for n in labels)
        codes = Counter(c for _, ids, *_ in rows for c in ids)
        for (labels, ids, ok, _), pair in zip(rows, literals, strict=True):
            if ok and len(labels) == len(ids) == 1 and names[next(iter(labels))] == codes[next(iter(ids))] == 1:
                fiscal.append(pair)
    return _count(rows)


def verify(path, expected):
    """Return one aggregate or fail without exposing cells or parser output."""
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
                if _read(doc, other) != expected:
                    raise ValueError()
        return expected
    except Exception:
        raise ValueError("Verona aggregate verification failed") from None
