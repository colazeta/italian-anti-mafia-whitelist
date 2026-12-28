"""Private replay of the Verbano Cusio Ossola applicant PDF. Return one count."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
import re
import unicodedata


URL = ("https://prefettura.interno.gov.it/sites/default/files/102/2025-08/"
       "elencorichiedentiscrizionewhitelist-12ago25.pdf")
SIZE = 427560
DIGEST = "b4b778d73dc4c9fe785af68b48317b3a18397302b02020f0d52abe642a1890e5"
OBSERVED = "2026-12-26"
_TITLE = ("ELENCODELLEIMPRESERICHIEDENTIL’ISCRIZIONENELL’ELENCODEIFORNITORI,"
          "PRESTATORIDISERVIZIEDESECUTORIDILAVORINONSOGGETTIATENTATIVIDIINFILTRAZIONEMAFIOSA")
_HEADER = ("RAGIONESOCIALE", "SEDELEGALE", "SEDESECONDARIACONRAPPRESENTANZASTABILEINITALIA",
           "CODICEFISCALE/PARTITAIVA", "ATTIVITA’PERCUIE’RICHIESTAL’ISCRIZIONE",
           "DATADIPRESENTAZIONEDELL’ISTANZA", "")
_X = (4.8, 107.54, 202.10, 292.01, 405.05, 591.79, 672.82, 766.78)
_ROWS = (9, 6, 9, 6, 6, 7, 9, 6, 9, 7, 8, 8, 7, 7, 10, 7, 10, 22,
         11, 4, 16, 6, 6, 1, 2, 9, 3, 5, 6, 3, 6, 3, 6, 9, 9, 1)
# One-based page numbers. Never interpret the split grids or the trailing empty form.
_SPLIT = {17: 9, 18: 11, 19: 8, 21: 8, 34: 8}


def _compact(value):
    return "".join(unicodedata.normalize("NFC", value or "").split())


def _token(value):
    return re.sub(r"[\W_]", "", _compact(value).casefold())


def _columns(glyphs):
    # Read the WHOLE document independently of the grids, even on excluded pages.
    columns = ([], [])
    for x, text in glyphs:
        if _X[0] <= x < _X[1]:
            columns[0].append(text)
        if _X[3] <= x < _X[4]:
            columns[1].append(text)
    return tuple(_token("".join(c)) for c in columns)


def _streams(source, page):
    left = _columns(((c["x0"] + c["x1"]) / 2, c["text"]) for c in source.chars)
    right = _columns(((c["bbox"][0] + c["bbox"][2]) / 2, c["c"])
                     for block in page.get_text("rawdict")["blocks"]
                     for line in block.get("lines", []) for span in line["spans"] for c in span["chars"])
    if left != right:
        raise ValueError()
    return left


def _aligned(left, right, top, merged):
    if len(left) != 7 or len(right) != 7 or not left[0]:
        raise ValueError()
    bottom = left[0][3]
    if not top + 15 <= bottom <= 525:
        raise ValueError()
    for j, (one, two) in enumerate(zip(left, right)):
        if merged and j:
            if one is not None or two is not None:
                raise ValueError()
            continue
        target = (_X[j], top, _X[-1] if merged else _X[j + 1], bottom)
        for box in (one, two):
            if box is None or any(abs(x - y) > 0.5 for x, y in zip(box, target, strict=True)):
                raise ValueError()
    return bottom


def _read(doc, other):
    if len(doc) != len(_ROWS) or len(other.pages) != len(_ROWS):
        raise ValueError()
    rows, names, keys = [], [], []
    for i, source in enumerate(other.pages):
        page = doc[i]
        name, key = _streams(source, page)
        names.append(name)
        keys.append(key)
        left, = source.find_tables()
        matches = page.find_tables().tables
        width = _SPLIT.get(i + 1, 7)
        if len(left.rows) != _ROWS[i] or len(left.rows[0].cells) != width:
            raise ValueError()
        if i == len(_ROWS) - 1:
            if matches or left.extract() != [[""] * 7]:
                raise ValueError()
            source.close()
            break
        right, = matches
        if len(right.rows) != _ROWS[i] or len(right.rows[0].cells) != width:
            raise ValueError()
        if width != 7:
            rows.append(None)
            source.close()
            continue
        top = 117.5
        for j, (a, b, u, v) in enumerate(zip(left.rows, right.rows, left.extract(), right.extract(), strict=True)):
            top = _aligned(a.cells, b.cells, top, i == 0 and j < 2)
            values = tuple(map(_compact, u))
            if len(values) != 7 or values != tuple(map(_compact, v)):
                raise ValueError()
            if i == 0 and j < 3:
                if values != ((_TITLE,) + ("",) * 6, ("",) * 7, _HEADER)[j]:
                    raise ValueError()
                continue
            if None in u or None in v or u[3] != v[3] or u[5:] != v[5:]:
                raise ValueError()
            rows.append((i, u, a.cells))
        source.close()
    return rows, "".join(names), "".join(keys)


def _candidate(values):
    name, seat, secondary, key, activity, applied, notes = values
    if (not all(_token(v) for v in (name, seat, activity)) or secondary != "" or notes != ""
            or not re.fullmatch(r"[0-9]{11}", key) or key == "0" * 11
            or not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", applied)):
        return False
    digits = list(map(int, key))
    if (sum(digits[::2]) + sum(2 * n - (9 if n >= 5 else 0) for n in digits[1::2])) % 10:
        return False
    try:
        # The attachment label supplies only a conservative upper bound.
        return date(2012, 1, 1) <= datetime.strptime(applied, "%d/%m/%Y").date() <= date(2025, 8, 12)
    except ValueError:
        return False


def _blank(page, box):
    import fitz

    x, y, a, b = box
    inside = fitz.Rect(x + 0.75, y + 0.75, a - 0.75, b - 0.75)
    image = page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=inside, colorspace=fitz.csGRAY, alpha=False)
    return (image.width >= inside.width * 2 and image.height >= inside.height * 2
            and min(image.samples) == 255)


def _unique(stream, token):
    return stream.find(token) >= 0 and stream.find(token) == stream.rfind(token)


def _count(doc, rows, names, keys, *, selected=None, research=None):
    result = 0
    for row, following in zip(rows, rows[1:]):
        # A fresh name and key in the next physical row rule out a continuation.
        if not row or not following or not all(_token(following[1][j]) for j in (0, 3)):
            continue
        i, values, boxes = row
        if (_candidate(values) and _unique(names, _token(values[0]))
                and _unique(keys, values[3].lstrip("0"))
                and all(_blank(doc[i], boxes[j]) for j in (2, 6))):
            stamp = datetime.strptime(values[5], "%d/%m/%Y").date().isoformat()
            if selected is not None:
                selected.append((values[0], stamp))
            if research is not None:
                research.append((values[0], stamp, values[3]))
            result += 1
    return result


def verify(path, expected):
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
                if _count(doc, *_read(doc, other)) != expected:
                    raise ValueError()
        return expected
    except Exception:
        raise ValueError("Verbano aggregate verification failed") from None
