"""Private Ragusa replay. Ten pinned sections followed by the original applications."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from hashlib import sha256
from io import BytesIO, StringIO
import re
from unicodedata import normalize

import check_first_observations as prior
import check_ragusa_occurrences as census


# Earliest timestamped capture of each exact attachment in robot-report-3,
# run 51868871577. These limits are not administrative edition dates.
_FIRST = ("2026-12-14", "2026-11-25", "2026-12-14", "2026-11-30", "2026-12-14",
          "2026-12-14", "2026-09-29", "2026-12-14", "2026-12-14", "2026-12-14")
_PREVIOUS = 42
_BASE = 14
_ROLES = ("name", "seat", "code", "start", "expiry")
_POSITIONS = (0, 1, -4, -3, -2)


def _check(ok):
    if not ok:
        raise ValueError()


def _text(cell):
    return "".join(normalize("NFC", cell or "").split())


def _name(value):
    return re.sub(r"[\W_]", "", normalize("NFKC", value or "").casefold())


def _keys(value):
    return {s[i:i+11].lstrip("0") for s in re.findall("[0-9]{9,}", _name(value))
            for i in range(max(1, len(s) - 10))}


def _valid(code):
    if not re.fullmatch("[0-9]{11}", code) or code[:7] == "0000000":
        return False
    digits = list(map(int, code))
    return (sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])) % 10 == 0


def _date(value):
    if re.fullmatch("[0-9]{2}/[0-9]{2}/[0-9]{4}", value):
        try:
            return datetime.strptime(value, "%d/%m/%Y").date().isoformat()
        except ValueError:
            pass
    return None


def _inside(words, box):
    if box is None:
        return ""
    left, top, right, bottom = box
    return "".join(value for x, y, value in words if left < x < right and top < y < bottom)


def _geometry(boxes, width, height, applicant):
    # A missing split point may produce extra empty columns in nine-cell
    # tables. Only use ordinary, single-row boxes on the five critical fields.
    indices = (0, 1, -4, -2) if applicant else (0, 1, -4, -3, -2, -1)
    if any(boxes[i] is None for i in indices):
        return False
    top, bottom = boxes[-4][1::2]
    right = -1
    for box in boxes:
        if box is None:
            continue
        x, y, u, v = box
        if not (0 <= x < u <= width and 0 <= y < v <= height and right <= x + 0.5
                and abs(y - top) <= 0.5 and abs(v - bottom) <= 0.5):
            return False
        right = u
    return bottom - top >= 5


def _visible(image, boxes):
    def dark(box):
        x, y, u, v = box
        if u - x < 5 or v - y < 5:
            return None
        return image.crop((round(2*x)+3, round(2*y)+3, round(2*u)-3, round(2*v)-3)).getextrema()[0]
    return (all(dark(boxes[i]) is not None and dark(boxes[i]) < 160 for i in (0, 1, -4, -3, -2))
            and (dark(boxes[-1]) or 0) > 200)


def _header(text):
    folded = _name(text)
    return (("ragione" in folded or "denomina" in folded) and "sede" in folded
            and "iscriz" in folded and "scadenz" in folded)


def _bands(chars, boxes, top):
    """Recover letters in the header strip of each actual body column.

    Join physically consecutive lines in reading order within one column,
    never across a column boundary or into the first company's row.
    """
    result = []
    for position in _POSITIONS:
        x0, _, x1, _ = boxes[position]
        letters = sorted((y, x, t) for x, y, t in chars if x0 < x < x1 and 0 <= y < top)
        lines = []
        for y, x, text in letters:
            if not lines or y - lines[-1][0] > 2:
                lines.append((y, []))
            lines[-1][1].append((x, text))
        result.append(_name("".join(t for _, values in lines for _, t in sorted(values))))
    return result


def _signals(labels):
    name, seat, code, start, end = labels
    return ("ragione" in name or "denomina" in name, "sede" in seat,
            any(s in code for s in ("fisc", "partitaiva", "piva", "cfiva")),
            "iscriz" in start and "scadenz" not in start, "scadenz" in end)


def _columns(source, page, boxes, top):
    import fitz

    # Read unboxed headings as well as merged table headings. The engines
    # supply their own positions and glyphs. Do not mix partial matches.
    a = [((c["x0"] + c["x1"])/2, (c["top"] + c["bottom"])/2, c["text"])
         for c in source.chars if c["top"] < top]
    b = []
    for block in page.get_text("rawdict", flags=fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for c in span["chars"]:
                    x, y, u, v = fitz.Rect(c["bbox"]) * page.rotation_matrix
                    if y < top:
                        b.append(((x+u)/2, (y+v)/2, c["c"]))
    left = _signals(_bands(a, boxes, top))
    right = _signals(_bands(b, boxes, top))
    return tuple(x and y for x, y in zip(left, right, strict=True))


def _page(source, page, first, applicant):
    import fitz

    width, height = source.width, source.height
    _check(0 < width < 5000 and 0 < height < 5000
           and abs(width - page.rect.width) < 1 and abs(height - page.rect.height) < 1)
    matrix = page.rotation_matrix
    words = []
    for item in page.get_text("words"):
        x, y, u, v = fitz.Rect(item[:4]) * matrix
        words.append(((x+u)/2, (y+v)/2, item[4]))
    img = None
    if not applicant:
        img = page.get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY, alpha=False).pil_image()
    result, starts, sample = [], [], None
    for j, table in enumerate(source.find_tables()):
        for k, (grid, left) in enumerate(zip(table.rows, table.extract(), strict=True)):
            if len(left) == 1 or (first and j == 0 and (k < 2 or (len(left) == 9 and k < 5))):
                continue
            boxes = grid.cells
            _check(len(left) == len(boxes) and len(left) in (7, 9))
            right = tuple(_inside(words, box) for box in boxes)
            left = tuple((v or "").strip() for v in left)
            geometry = _geometry(boxes, width, height, applicant)
            starts.extend(box[1] for box in boxes if box)
            if sample is None and geometry:
                sample = boxes
            agreed = geometry and tuple(map(_text, left)) == tuple(map(_text, right))
            clear = (agreed and (applicant or (not page.first_annot and not page.first_widget
                                                and _visible(img, boxes))))
            result.append((left, right, geometry, agreed, clear))
    header = False
    if first and not applicant and starts:
        top = min(starts)
        stamp = source.crop((0, 0, width, top)).extract_text() or ""
        header = _header(stamp) and _header(" ".join(w for _, y, w in words if y < top))
    signals = (False,) * len(_ROLES)
    if first and not applicant and sample is not None:
        signals = _columns(source, page, sample, top)
    return result, header, signals


def _document(section, raw):
    import fitz
    import pdfplumber

    # Includes the page-local date column, physical margins and every header
    # exclusion, plus each immutable byte pin and the original row totals.
    checked = census.check(section, raw)
    records, header = [], False
    applicant = section == "applicant"
    with fitz.open(stream=raw, filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
        _check(0 < len(doc) == len(other.pages) <= 150)
        for i, source in enumerate(other.pages):
            rows, marked, signals = _page(source, doc[i], not i, applicant)
            if not i:
                columns = signals
            records.extend(rows)
            header |= marked
            source.close()
    _check(len(records) == checked["occurrences"] == census.COUNTS[section])
    return records, header, columns


def _prior(applications):
    # Exact check_first_observations.pdf_rows projection on the same seven
    # columns. No new applicant inferred from a registration or an expiry.
    keys = set()
    for left, right, _, _, _ in applications:
        _check(len(left) == 7 and all(prior.clean(s) for s in (left[0], left[1], right[0]))
               and prior.clean(left[5]) == prior.clean(right[5]))
        day = _date(prior.clean(left[5]))
        _check(day is not None and "2012-01-01" <= day <= "2026-12-21")
        keys.add((prior.clean(left[0]), prior.clean(left[1]), day))
    _check(len(keys) == len(applications) == _PREVIOUS)
    return len(keys)


def _counts(sections, applications, accepted_keys=None):
    names, codes = Counter(), Counter()
    groups = defaultdict(list)
    counts = dict(listed_rows=sum(len(rows) for rows, _ in sections), applicant_rows=len(applications),
                  applicant=_prior(applications), sections=len(sections),
                  header_sections=sum(header for _, header in sections), aligned_geometry=0,
                  applicant_agree_rows=sum(r[3] for r in applications), listed_agree_rows=0,
                  valid_code=0, complete_dates=0, no_note=0, named=0)
    # Both readings of all physical rows, including excluded ones, can veto
    # a key. Names are vetoes only. Never merge by a common name or address.
    for left, right, *_ in applications:
        names.update({_name(left[0]), _name(right[0])})
        codes.update(_keys(left[-4]) | _keys(right[-4]))
    for section, (rows, header) in enumerate(sections):
        for left, right, geometry, agreed, clear in rows:
            names.update({_name(left[0]), _name(right[0])})
            codes.update(_keys(left[-4]) | _keys(right[-4]))
            counts["aligned_geometry"] += int(geometry)
            counts["listed_agree_rows"] += int(agreed)
            if not header or not agreed:
                continue
            name, seat = left[:2]
            code, start, end, status = left[-4:]
            if not _valid(code) or code != right[-4]:
                continue
            counts["valid_code"] += 1
            if left[-3:-1] != right[-3:-1]:
                continue
            when, expiry = _date(start), _date(end)
            if (not when or not expiry or not "2012-01-01" <= when <= _FIRST[section]
                    or not "2026-12-26" <= expiry <= "2028-12-26"):
                continue
            counts["complete_dates"] += 1
            if status or right[-1] or any(left[2:-4]):
                continue
            counts["no_note"] += 1
            if not all(sum(c.isalpha() for c in value) >= 2 for value in (name, seat)):
                continue
            counts["named"] += 1
            if clear:
                groups[(_text(name), _text(seat), code, start, end)].append(section)
    selected = accepted = 0
    for identity, occurrences in groups.items():
        name, _, code, _, _ = identity
        n = len(occurrences)
        if n == len(set(occurrences)) == names[_name(name)] == codes[code.lstrip("0")]:
            if accepted_keys is not None:
                accepted_keys.add(identity)
            accepted += n
            selected += 1
    counts.update(listed=selected, listed_repetitions=accepted-selected,
                  listed_excluded_rows=counts["listed_rows"]-accepted)
    return counts


def _expanded(groups, applications):
    baseline, expanded = set(), set()
    old = _counts([(rows, legacy) for rows, legacy, _ in groups], applications, baseline)
    new = _counts([(rows, legacy or all(signals)) for rows, legacy, signals in groups], applications, expanded)
    _check(len(baseline) == old["listed"] == _BASE and baseline <= expanded and len(expanded) == new["listed"])
    new.update(legacy_listed=len(baseline), legacy_headers=old["header_sections"],
               column_headers=sum(all(signals) for _, _, signals in groups))
    for j, field in enumerate(_ROLES):
        new[field + "_headers"] = sum(signals[j] for _, _, signals in groups)
    return new


def diagnostics(*docs: bytes) -> dict:
    try:
        _check(len(docs) == len(census.PINS) == 11)
        _check([key for key, *_ in census.PINS] == list(census.COUNTS))
        for raw, (_, _, digest, size) in zip(docs, census.PINS, strict=True):
            _check(type(raw) is bytes and len(raw) == size and sha256(raw).hexdigest() == digest)
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            groups = [_document(k, raw) for k, raw in zip(census.COUNTS, docs, strict=True)]
            return _expanded(groups[:-1], groups[-1][0])
    except Exception:
        raise ValueError("Ragusa private review failed") from None


def review(*docs: bytes) -> dict:
    result = diagnostics(*docs)
    if result["listed"] < 10:
        raise ValueError("Ragusa private review failed")
    return {k: result[k] for k in ("listed", "applicant", "listed_rows", "applicant_rows")}
