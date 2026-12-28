"""Private replay of one numbered sector in Trieste. Never add sector totals."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
import re
import unicodedata


URL = ("https://prefettura.interno.gov.it/sites/default/files/99/2026-12/"
       "sezione-i-estrazione-fornitura-e-trasporto-di-terra-e-materiali-inerti_4.pdf")
SIZE = 260114
DIGEST = "a3dcb7c53d445acccdd5aea389f170d376be327257f16588de8a80b03f9ecfeb"
OBSERVED = "2026-12-26"
_FIRST_SEEN = date(2026, 12, 23)
_SECTOR = "SEZIONEI-ESTRAZIONE,FORNITURAETRASPORTOTERRAEMATERIALIINERTI"
_HEADER = ("RAGIONESOCIALE", "SEDELEGALE", "SEDESECONDARIACONRAPPRESENTANZASTABILEINITALIA",
           "COD.FISC.PARTITAIVA", "DATADIISCRIZIONE", "DATASCADENZAISCRIZIONE", "AGGIORNAMENTOINCORSO")
_X = (57.64, 171.92, 241.97, 313.56, 407.41, 461.20, 527.92, 591.08)
_ROWS = (9, 8, 9, 9, 10, 9, 9, 9, 8, 5)
_DAY = r"[0-9]{2}\.[0-9]{2}\.[0-9]{4}"


def _compact(value):
    return "".join(unicodedata.normalize("NFC", value or "").split())


def _name(value):
    return re.sub(r"[\W_]", "", _compact(value).casefold())


def _keys(value):
    # Embedded and shortened identifiers can only block a candidate.
    return {token[i:i+11].lstrip("0") for token in re.findall("[0-9]{10,}", _compact(value))
            for i in range(max(1, len(token) - 10))}


def _candidate(values):
    name, seat, _, identifier, listed, expiry, update = values
    end = _compact(expiry).upper()
    if (not _name(name) or not _name(seat) or update != ""
            or not re.fullmatch("[0-9]{11}", identifier)
            or not re.fullmatch(_DAY, listed)
            or not re.fullmatch("(?:CONFERMATAISCRIZIONEFINOAL)?" + _DAY, end)):
        return False
    digits = list(map(int, identifier))
    check = sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])
    if not any(digits) or check % 10:
        return False
    try:
        start = datetime.strptime(listed, "%d.%m.%Y").date()
        end = datetime.strptime(end[-10:], "%d.%m.%Y").date()
    except ValueError:
        return False
    return (date(2012, 1, 1) <= start <= _FIRST_SEEN
            and date.fromisoformat(OBSERVED) <= end <= date(2028, 12, 23))


def _match(a, b):
    if not all(abs(v - w) <= 0.5 for v, w in zip(a, b, strict=True)):
        raise ValueError()


def _geometry(left, right, top):
    if len(left) != 7 or len(right) != 7 or None in left or None in right:
        raise ValueError()
    bottom = left[0][3]
    if not top + 20 <= bottom <= 780:
        raise ValueError()
    for j, (a, b) in enumerate(zip(left, right)):
        _match(a, (_X[j], top, _X[j + 1], bottom))
        _match(a, b)
    return bottom


def _visible(image, boxes):
    # Exclude two points of linework. No ink may remain inside the update cell.
    def darkest(box):
        x, y, u, v = box
        return image.crop((round(2*x)+4, round(2*y)+4,
                           round(2*u)-4, round(2*v)-4)).getextrema()[0]
    return darkest(boxes[-1]) == 255 and all(darkest(boxes[j]) < 128 for j in (0, 1, 3, 4, 5))


def _page(source, page, index, *, cells=None):
    import fitz

    _match((source.width, source.height, page.rect.width, page.rect.height), (595.32, 841.92) * 2)
    if source.rotation or page.rotation or page.get_images():
        raise ValueError()
    left, = source.find_tables()
    right, = page.find_tables().tables
    top = 71.94 if index else 92.72
    for words in ((w["text"] for w in source.extract_words()
                   if w["bottom"] < left.bbox[1] or w["top"] > left.bbox[3]),
                  (w[4] for w in page.get_text("words") if w[3] < left.bbox[1] or w[1] > left.bbox[3])):
        if _compact("".join(words)).upper().replace("–", "-") != _SECTOR * (1 if index else 2):
            raise ValueError()
    image = page.get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY, alpha=False).pil_image()
    grid = zip(left.rows, right.rows, left.extract(), right.extract(), strict=True)
    for j, (one, two, a, b) in enumerate(grid):
        top = _geometry(one.cells, two.cells, top)
        if (len(a) != 7 or len(b) != 7 or None in a or None in b
                or list(map(_compact, a)) != list(map(_compact, b))):
            raise ValueError()
        if not index and not j:
            if tuple(_compact(v).upper() for v in a) != _HEADER:
                raise ValueError()
            continue
        if _compact(a[0]).upper() == _HEADER[0]:
            raise ValueError()
        eligible = a[3:] == b[3:] and _candidate(a) and _visible(image, one.cells)
        if cells is not None:
            cells.append((a[0], a[4], a[3]))
        yield _name(a[0]), _keys(a[3]), eligible


def _count(rows):
    names = Counter(name for name, _, _ in rows)
    keys = Counter(key for _, ids, _ in rows for key in ids)
    return sum(1 for name, ids, ok in rows if ok and len(ids) == 1
               and names[name] == keys[next(iter(ids))] == 1)


def _read(doc, other):
    if len(doc) != len(_ROWS) or len(other.pages) != len(_ROWS):
        raise ValueError()
    rows = []
    for index, source in enumerate(other.pages):
        current = list(_page(source, doc[index], index))
        if len(current) != _ROWS[index]:
            raise ValueError()
        rows.extend(current)
        source.close()
    return _count(rows)


def verify(path, expected):
    """Report one aggregate or fail without disclosing any cells."""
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
        raise ValueError("Trieste aggregate verification failed") from None
