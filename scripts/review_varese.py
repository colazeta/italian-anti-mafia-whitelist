"""One reviewed Varese sector only. Never sum sector counts or infer current status."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO, StringIO
import json
import re
import unicodedata


# The two links that open the suspension modal are inside an HTML comment.
# The live menu points to the tables. Any changed index needs a fresh review.
INDEX_SHA256 = "07364191f42c8f8c1828f70486301d079e20e2bee668206fd631af6f5de70894"
OBSERVED = date(2026, 12, 26)
_TITLE = ("Elenco dei fornitori e di prestatori di servizi non soggetti a rischio di inquinamento "
          "mafioso della provincia di Varese previsto dalla legge 6 novembre 2012 "
          "Sezione I - Estrazione, fornitura e trasporto di terra e materiali inerti")
_HEADER = ("numero", "Ragione sociale", "Sede Legale", "Sede Secondaria",
           "Cod. fisc", "iscrizione", "scadenza", "iscrizione")
_X = (38.27, 66.615, 236.69, 392.6, 548.505, 633.54, 676.06, 718.58, 803.62)


def _require(test):
    if not test:
        raise ValueError()


def check_index(raw: bytes) -> None:
    """Bind the interpretation of the inactive warning to this exact public page."""
    _require(sha256(raw).hexdigest() == INDEX_SHA256)


def _text(value):
    return " ".join(unicodedata.normalize("NFC", value).split())


def _name(value):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", value).casefold())


def _keys(value):
    # Even broken and shortened references can block a matching candidate.
    return {token[i:i + 11].lstrip("0") for token in re.findall("[0-9]{10,}", re.sub(r"[\s.\-/]", "", value))
            for i in range(max(1, len(token) - 10))}


def _candidate(row):
    number, name, seat, secondary, identifier, start, end, status = row
    if (not re.fullmatch("[1-9][0-9]*", number) or not _name(name) or not _name(seat)
            or secondary or status != "Iscritta" or not re.fullmatch("[0-9]{11}", identifier)
            or not all(re.fullmatch(r"[0-9]{1,2}-[0-9]{1,2}-[0-9]{4}", s) for s in (start, end))):
        return False
    digits = list(map(int, identifier))
    check = sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])
    if not any(digits) or check % 10:
        return False
    try:
        start, end = [datetime.strptime(s, "%d-%m-%Y").date() for s in (start, end)]
        return start.year == 2026 and start <= OBSERVED < end == start.replace(year=2027)
    except ValueError:
        return False


def _match(a, b):
    _require(all(abs(x - y) < 0.1 for x, y in zip(a, b, strict=True)))


def _lines(page, top, bottom):
    # A long name can overprint a neighbouring cell even when both readers
    # return the same clipped text. Keep the uncut spans for collision checks.
    fields = [[] for _ in range(8)]
    clear = True
    for span in page:
        x, y, right, base = span["bbox"]
        if not (top <= (y + base) / 2 < bottom):
            continue
        col, = [j for j in range(8) if _X[j] <= x < _X[j + 1]]
        fields[col].append(span["text"])
        if (len(fields[col]) != 1 or right >= _X[col + 1] or y < top or base >= bottom
                or span["alpha"] != 255 or span["color"] != 0 or span["font"] != "Helvetica"):
            clear = False
    return tuple(_text(" ".join(field)) for field in fields), clear


def _page(source, page):
    import fitz

    _match((source.width, source.height, page.rect.width, page.rect.height), (841.89, 595.28) * 2)
    _require(not (source.rotation or page.rotation or page.get_images() or page.first_annot or page.first_widget))
    left, = source.find_tables()
    right, = page.find_tables().tables
    _require(len(left.rows) == len(right.rows) == 30)
    _match(left.bbox, (_X[0], 102.05, _X[-1], 530.08))
    stamp = _text(page.get_text(clip=fitz.Rect(0, 0, page.rect.width, left.bbox[1])))
    independently = " ".join(w["text"] for w in source.extract_words() if w["bottom"] < left.bbox[1])
    _require(stamp == _text(independently))
    time = datetime.strptime(stamp.removeprefix(_TITLE), " (elab. del %d/%m/%Y %H:%M:%S)")
    _require(stamp.startswith(_TITLE) and time.date() == OBSERVED)
    spans = [s for block in page.get_text("dict")["blocks"] for line in block["lines"] for s in line["spans"]]
    _require(all(s["bbox"][3] <= left.bbox[3] for s in spans))
    draws = page.get_drawings()
    _require(len(draws) == 240)
    body = []
    top = left.bbox[1]
    for j, (one, two, a, b) in enumerate(zip(left.rows, right.rows, left.extract(), right.extract(), strict=True)):
        _require(len(one.cells) == len(two.cells) == len(a) == len(b) == 8)
        bottom = top + (17.01 if j == 0 else 14.17323)
        for k, (u, v) in enumerate(zip(one.cells, two.cells, strict=True)):
            drawing = draws[j * 8 + k]
            _require(drawing["type"] == "fs" and min(drawing["fill"]) > 0.89)
            _match(u, (_X[k], top, _X[k + 1], bottom))
            _match(u, v)
            _match(u, drawing["rect"])
        if j == 0:
            _require(tuple(a) == tuple(b) == _HEADER)
        else:
            uncut, clear = _lines(spans, top, bottom)
            body.append((tuple(a), tuple(b), uncut, clear))
        top = bottom
    return time, body


def _read(raw):
    import fitz
    import pdfplumber

    _require(type(raw) is bytes and 0 < len(raw) <= 8 * 1024 * 1024 and raw.startswith(b"%PDF-"))
    with fitz.open(stream=raw, filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
        _require(len(doc) == len(other.pages) == 4)
        rows = []
        stamps = set()
        for i, source in enumerate(other.pages):
            stamp, body = _page(source, doc[i])
            stamps.add(stamp)
            rows.extend(body)
            source.close()
        _require(len(stamps) == 1 and len(rows) == 116)
        return stamps.pop(), rows


def _count(rows):
    names, identifiers, numbers = Counter(), Counter(), Counter()
    candidates = []
    for left, right, uncut, clear in rows:
        views = (left, right, uncut)
        names.update({_name(row[1]) for row in views})
        identifiers.update(set().union(*(_keys(row[4]) for row in views)))
        numbers.update({row[0].strip().lstrip("0") for row in views})
        if clear and left == right and tuple(map(_text, left)) == uncut and _candidate(left):
            candidates.append((_name(left[1]), left[4].lstrip("0"), left[0]))
    return sum(names[name] == identifiers[key] == numbers[num] == 1 for name, key, num in candidates)


def review(payloads: list[bytes]) -> dict:
    """Require both separately acquired PDFs. Return only aggregate proof."""
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            first, second = payloads
            before, rows = _read(first)
            after, again = _read(second)
            _require(before < after and rows == again)
            count = _count(rows)
            _require(10 <= count <= len(rows))
            canonical = json.dumps([_TITLE, _HEADER, rows], ensure_ascii=False, separators=(",", ":"))
            return {"count": count, "rows": len(rows), "sha256": sha256(canonical.encode()).hexdigest()}
    except Exception:
        raise ValueError("Varese section I verification failed") from None
