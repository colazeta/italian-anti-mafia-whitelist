"""Private replay of one Vercelli PDF. Return only the conservative listing count."""
from bisect import bisect_right
from collections import Counter
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import unicodedata


URL = ("https://prefettura.interno.gov.it/sites/default/files/15/2026-12/"
       "aggiornamento-w.l-al-21-dicembre-2026.pdf")
SIZE = 446523
DIGEST = "33862dbee87e6855998f05520cfe268b46661dc1144e6971ae11872a23898e43"
OBSERVED = "2026-12-26"
_AS_OF = date(2026, 12, 21)
_HEADER = ("RAGIONESOCIALE", "SEDELEGALE", "SedesecondariaconrappresentanzastabileinItalia",
           "CODICEFISCALE/PARTITAIVA", "ATTIVITA'PERCUIE'RICHIESTAL'ISCRIZIONE", "ESITO",
           "DATAISCRIZIONE", "DATARINNOVOISCRIZIONE", "DATASCADENZA", "ANNOTAZIONI")
# Physical bands per page, including header on p. 1, empty bands and legend on p. 3.
# The legend continues on p. 4 without another company grid.
_BANDS = (55, 31, 68, 0)
_BODY = (54, 31, 56, 0)
_SECTORS = frozenset("I II III IV V VI VII VIII IX X".split())


def _plumber(raw):
    import pdfplumber

    with pdfplumber.open(BytesIO(raw)) as doc:
        pages = []
        for page, bands in zip(doc.pages, _BANDS, strict=True):
            tables = page.find_tables()
            if len(tables) != int(bool(bands)):
                raise ValueError()
            pages.append(tables[0].extract(x_tolerance=1, y_tolerance=0.8) if tables else [])
        return pages


def _drawn_grid(page):
    # Reconstruct the physical grid from filled rules independently of pdfplumber.
    boxes = [item[1] for drawing in page.get_drawings()
             for item in drawing["items"] if item[0] == "re"]
    xs = sorted({round((r.x0 + r.x1) / 2, 1) for r in boxes if r.width < 1 and r.height > 14})
    # Each row has a rule crossing the centre of SEDE LEGALE, even when
    # ANNOTAZIONI is merged across rows on the third page.
    ys = sorted({round((r.y0 + r.y1) / 2, 1) for r in boxes
                 if r.height < 1 and r.width > 80 and r.x0 < 182 < r.x1})
    if not xs and len(ys) == 1:
        return []
    if len(xs) != 11:
        raise ValueError()
    grid = [[[] for _ in range(10)] for _ in ys[:-1]]
    for x0, y0, x1, y1, word, *_ in page.get_text("words"):
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        i, j = bisect_right(ys, y) - 1, bisect_right(xs, x) - 1
        if 0 <= i < len(grid) and 0 <= j < 10:
            grid[i][j].append((round(y, 1), x0, word))
    return [[" ".join(w for _, _, w in sorted(cell)) for cell in row] for row in grid]


def _mupdf(raw):
    import fitz

    with fitz.open(stream=raw, filetype="pdf") as doc:
        return [_drawn_grid(page) for page in doc]


def _table(pages):
    rows = []
    for i, (page, bands, body) in enumerate(zip(pages, _BANDS, _BODY, strict=True)):
        if len(page) != bands or any(len(row) != 10 for row in page):
            raise ValueError()
        if i == 0:
            if tuple("".join(cell.split()) for cell in page[0]) != _HEADER:
                raise ValueError()
            page = page[1:]
        if any(row[3] for row in page[body:]):
            raise ValueError()
        for row in page[:body]:
            # Keep identifiers and dates literal. Never repair missing zeroes.
            rows.append(tuple((cell or "") if k in (3, 6, 7, 8)
                              else "".join(unicodedata.normalize("NFC", cell or "").split())
                              for k, cell in enumerate(row)))
    return rows


def _identifier(value):
    if not re.fullmatch(r"[0-9]{11}", value) or value == "0" * 11:
        return False
    digits = list(map(int, value))
    # Italian 11-digit numeric identifier check, including the final check digit.
    return (sum(digits[::2]) + sum(2 * n - (9 if n >= 5 else 0) for n in digits[1::2])) % 10 == 0


def _day(value):
    if not re.fullmatch(r"[0-9]{2}([./])[0-9]{2}\1[0-9]{4}", value):
        raise ValueError()
    return datetime.strptime(value.replace(".", "/"), "%d/%m/%Y").date()


def _name(value):
    return re.sub(r"[\W_]", "", value.casefold())


def _key(value):
    # Stripped forms can block a selection but never supply an identifier.
    return "".join(value.split()).lstrip("0")


def _count(rows, *, selected=None, positions=None):
    keys = Counter(_key(r[3]) for r in rows)
    names = Counter(_name(r[0]) for r in rows)
    count = 0
    for index, row in enumerate(rows):
        name, seat, secondary, key, sectors, outcome, listed, renewed, expiry, note = row
        if (note or outcome or secondary or not _name(name) or not _name(seat)
                or not all(s in _SECTORS for s in sectors.split("-"))
                or not _identifier(key) or keys[_key(key)] != 1 or names[_name(name)] != 1):
            continue
        try:
            start, end = _day(listed), _day(expiry)
            renewal = _day(renewed) if renewed else None
        except ValueError:
            continue
        if not date(2012, 1, 1) <= start <= _AS_OF <= date.fromisoformat(OBSERVED) <= end:
            continue
        if renewal is not None and not start < renewal <= _AS_OF:
            continue
        if selected is not None:
            selected.append((name, start.isoformat()))
        if positions is not None:
            positions.append(index)
        count += 1
    return count


def verify(path, expected):
    """Pin the original, reconcile every body cell, then count unambiguous rows."""
    try:
        if type(expected) is not int or expected < 10:
            raise ValueError()
        with Path(path).open("rb") as source:
            raw = source.read(SIZE + 1)
        if len(raw) != SIZE or sha256(raw).hexdigest() != DIGEST:
            raise ValueError()
        table = _table(_plumber(raw))
        if table != _table(_mupdf(raw)) or _count(table) != expected:
            raise ValueError()
        return expected
    except Exception:
        raise ValueError("Vercelli aggregate verification failed") from None
