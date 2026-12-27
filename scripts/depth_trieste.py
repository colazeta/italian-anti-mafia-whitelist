"""Private, aggregate-only replay of Trieste's ten separately archived sections.

Section I remains pinned to the original decision. Names and identifiers in
held rows can block additions. Repeated rows need identical seven-cell
contents in distinct sections. There is no applicant input or status inference.
"""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO, StringIO
import re
import warnings

import check_trieste_observation as base


# robot-state@baab1ea5b6373919326ecb2a1b2a49f72af80d97, 26 December.
_PREFIX = "https://prefettura.interno.gov.it/sites/default/files/99/"
PINS = (
    dict(url=_PREFIX + "2026-12/sezione-i-estrazione-fornitura-e-trasporto-di-terra-e-materiali-inerti_4.pdf",
         sha256="a3dcb7c53d445acccdd5aea389f170d376be327257f16588de8a80b03f9ecfeb", byte_size=260114),
    dict(url=_PREFIX + "2026-12/sezione-ii-confezionamento-fornitura-trasporto-calcestruzzo-e-bitume_0.pdf",
         sha256="512b75fefa329163a68ee3143a54179ec5a27e9ab89e95b407ed8636ecd4b5da", byte_size=221449),
    dict(url=_PREFIX + "2026-12/sezione-iii-noli-a-freddo-di-macchinari_4.pdf",
         sha256="5e64fd3c8fc6cdc826377a781041e4db2a6d34e75c22828e3f0f6bf20a93234a", byte_size=224649),
    dict(url=_PREFIX + "2026-12/sezione-iv-fornitura-di-ferro-lavorato_0.pdf",
         sha256="c4645e374d1ff23ddebc01bec5529c34285ee51026cb95f7fc06395971693d0d", byte_size=211248),
    dict(url=_PREFIX + "2026-12/sezione-v-noli-a-caldo_4.pdf",
         sha256="34de7bb9a50157e9a63265e5dfd3219ecd8400bbd8f6bbb8e27ee5e89338da3a", byte_size=254450),
    dict(url=_PREFIX + "2026-12/sezione-vi-autotrasporto-per-conto-terzi_6.pdf",
         sha256="7dacfec8c44c33fcd10702b460c80a0392afd97a45954a0151cbae50fc94de04", byte_size=350032),
    dict(url=_PREFIX + "2026-11/sezione-vii-guardiania-ai-cantieri.pdf",
         sha256="486782fd451f04cb32a9399a2c34439cf0090df81175ce2b591706f73d14dded", byte_size=80763),
    dict(url=_PREFIX + "2026-12/sezione-viii-servizi-funerari-e-cimiteriali_2.pdf",
         sha256="97d710ca3c1fd84104f8e0d12d1659fd8db6faa180a7cfcd57b178b440e75f33", byte_size=162296),
    dict(url=_PREFIX + "2026-12/sezione-ix-ristorazione-gestione-delle-mense-e-catering_4.pdf",
         sha256="246fa805a558837e6f325634d742a1204653863a3d1d43c362bc3bd3052da4a2", byte_size=239259),
    dict(url=_PREFIX + "2026-12/sezione-x-servizi-ambientali-comprese-le-attivita-di-raccolta-di-trasporto-nazionale-e-transfrontaliero_5.pdf",
         sha256="24f30f6e00f6d617984e7cff17b248e86d2fd595b5b5ce4d29c06f3a392e9d00", byte_size=340391),
)
_PAGES = (10, 7, 10, 5, 14, 14, 1, 2, 7, 13)
_FIRST = ("2026-12-23", "2026-12-23", "2026-12-23", "2026-12-21", "2026-12-23",
          "2026-12-23", "2026-11-26", "2026-12-16", "2026-12-23", "2026-12-23")
_PRIOR = 39


def _require(test):
    if not test:
        raise ValueError()


def _valid(code):
    if not re.fullmatch("[0-9]{11}", code) or code == "0" * 11:
        return False
    digits = list(map(int, code))
    return (sum(digits[::2]) + sum(2 * d - (9 if d >= 5 else 0) for d in digits[1::2])) % 10 == 0


def _dates(start, expiry, sector):
    end = base._compact(expiry).upper()
    if not re.fullmatch(base._DAY, start) or not re.fullmatch("(?:CONFERMATAISCRIZIONEFINOAL)?" + base._DAY, end):
        return False
    try:
        listed = datetime.strptime(start, "%d.%m.%Y").date()
        expires = datetime.strptime(end[-10:], "%d.%m.%Y").date()
    except ValueError:
        return False
    return (date(2012, 1, 1) <= listed <= date.fromisoformat(_FIRST[sector])
            and date.fromisoformat(base.OBSERVED) <= expires <= date(2028, 12, 23))


def _identity(values):
    # Preserve punctuation, case, secondary seat, identifier and date wording.
    return tuple(map(base._compact, values))


def _codes(row):
    # Only the literal identifier cell may authorise an addition. A damaged
    # row can veto it, even with no reliable column boundaries.
    return set().union(*(base._keys(re.sub(r"[./-]", "", v or "")) | base._keys(v or "") for v in row))


def _header(row):
    expected = tuple(map(base._name, base._HEADER))
    return len(row) == 7 and tuple(map(base._name, row)) == expected


def _match(a, b):
    return len(a) == len(b) and all(abs(x-y) <= 0.6 for x, y in zip(a, b, strict=True))


def _aligned(left, right, width, height):
    if len(left) != 7 or len(right) != 7 or None in left or None in right:
        return False
    top, bottom = left[0][1::2]
    start = left[0][0]
    for a, b in zip(left, right, strict=True):
        x, y, u, v = a
        if not (0 <= x < u <= width and 0 <= y < v <= height and u-x >= 6 and v-y >= 6
                and _match(a, b) and _match((x, y, v), (start, top, bottom))):
            return False
        start = u
    return True


def _edges(cells):
    return tuple(c[0] for c in cells) + (cells[-1][2],)


def _legacy(source, page, index):
    # Run the old page check itself, including both PDF engines, each cell
    # boundary, and the 144 dpi image. Retain its exact selection by position.
    decisions = list(base._page(source, page, index))
    table, = source.find_tables()
    rows = table.extract()[int(index == 0):]
    _require(len(decisions) == len(rows) == base._ROWS[index])
    result = []
    for row, (name, keys, ok) in zip(rows, decisions, strict=True):
        _require(name == base._name(row[0]) and keys == base._keys(row[3]))
        result.append((tuple(row), tuple(row), True, True, ok))
    return result


def _extract(tables):
    rows = []
    for table in tables:
        for cells, values in zip(table.rows, table.extract(), strict=True):
            _require(len(cells.cells) == len(values))
            rows.append((tuple(cells.cells), tuple(v or "" for v in values)))
    return rows


_BASELINE = 47
_FIELDS = ("name", "seat", "secondary", "code", "start", "expiry", "update")


def _labels(chars, boxes, top):
    labels = []
    for left, _, right, _ in boxes:
        lines = []
        for y, x, text in sorted((y, x, t) for x, y, t in chars if left < x < right and y < top):
            if not lines or y - lines[-1][0] > 2:
                lines.append((y, []))
            lines[-1][1].append((x, text))
        labels.append(base._name("".join(t for _, line in lines for _, t in sorted(line))))
    return labels


def _signals(labels):
    name, seat, secondary, code, start, end, update = labels
    return (any(word in name for word in ("ragionesociale", "denominazione")),
            "sedelegale" in seat, "sedesecondaria" in secondary,
            any(word in code for word in ("codfisc", "codicefiscale", "partitaiva", "cfpiva")),
            "iscrizion" in start and "data" in start and "scadenz" not in start,
            "scadenz" in end, "aggiornament" in update and "corso" in update)


def _heading(source, page, left, right):
    import fitz

    # An aligned row supplies only the column edges. Require literal heading
    # evidence from both engines in all seven distinct bands above it.
    a = [((c["x0"]+c["x1"])/2, (c["top"]+c["bottom"])/2, c["text"]) for c in source.chars]
    b = []
    for block in page.get_text("rawdict", flags=fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for c in span["chars"]:
                    x, y, u, v = c["bbox"]
                    b.append(((x+u)/2, (y+v)/2, c["c"]))
    best = (False,) * 7
    for boxes, values in left[:6]:
        if len(values) != 7 or None in boxes:
            continue
        top = boxes[0][1]
        if top > source.height * 0.48:
            continue
        for other, _ in right[:6]:
            if not _aligned(boxes, other, source.width, source.height):
                continue
            one = _signals(_labels(a, boxes, top))
            two = _signals(_labels(b, other, other[0][1]))
            matches = tuple(x and y for x, y in zip(one, two, strict=True))
            if all(matches):
                return _edges(boxes), matches, top
            if sum(matches) > sum(best):
                best = matches
    return (), best, 0


def _expanded_page(source, page, left, right, state, first):
    import fitz

    if first:
        state["edges"], state["signals"], state["top"] = _heading(source, page, left, right)
    edges = state["edges"]
    if not edges:
        return
    safe = (not source.rotation and not page.rotation and not page.first_annot and not page.first_widget
            and _match((source.width, source.height), (page.rect.width, page.rect.height)))
    images = [fitz.Rect(info["bbox"]) for info in page.get_image_info()]
    image = page.get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY, alpha=False).pil_image()
    result = state["rows"]
    start_size = len(result)
    used = set()
    for boxes, a in left:
        if _header(a):
            state["header_rows"] += 1
            continue
        # A multi-line or unboxed header can shift the row indices. Pair
        # strictly by all seven rectangles, never by textual resemblance.
        possible = [(j, b) for j, (other, b) in enumerate(right) if j not in used
                    and _aligned(boxes, other, source.width, source.height)]
        bound = bool(safe and len(possible) == 1 and _match(_edges(boxes), edges)
                     and not any(rect.intersects(fitz.Rect(cell)) for rect in images for cell in boxes))
        if first and boxes and boxes[0] and boxes[0][3] <= state["top"] + 0.6:
            state["header_rows"] += 1
            # Keep all preamble values for collision screening.
            bound = False
        b = ()
        if len(possible) == 1:
            j, b = possible[0]
            used.add(j)
        agreed = bound and _identity(a) == _identity(b)
        visible = agreed and a[3:] == b[3:] and base._visible(image, boxes)
        result.append((a, b, bound, agreed, visible))
    for j, (_, b) in enumerate(right):
        if j not in used and not _header(b):
            result.append(((), b, False, False, False))
    state["issues"] += int(len(result) == start_size or any(not r[2] for r in result[start_size:]))


def _page(source, page, expected, first, state=None):
    import fitz

    width, height = source.width, source.height
    _require(0 < width < 2000 and 0 < height < 2000)
    left = _extract(source.find_tables())
    right = _extract(page.find_tables().tables)
    if state is not None:
        _expanded_page(source, page, left, right, state, first)
    safe = (not source.rotation and not page.rotation and not page.first_annot
            and not page.first_widget and not page.get_images()
            and _match((width, height), (page.rect.width, page.rect.height)))
    # An unmatched page is held as a whole. Preserve both sets of readings
    # for the collision check rather than guessing an offset or borrowing a row.
    aligned = safe and len(left) == len(right) and bool(left)
    image = (page.get_pixmap(matrix=fitz.Matrix(2, 2), colorspace=fitz.csGRAY, alpha=False).pil_image()
             if aligned else None)
    result, blocked = [], set()
    issues = not aligned
    for j in range(max(len(left), len(right))):
        one, a = left[j] if j < len(left) else ((), ())
        two, b = right[j] if j < len(right) else ((), ())
        geometry = aligned and _aligned(one, two, width, height)
        if _header(a) or _header(b):
            if not (geometry and _header(a) and _header(b)):
                issues = True
                expected = ()
            elif first and expected is None and not result:
                expected = _edges(one)
            elif not expected or not _match(_edges(one), expected):
                issues = True
                expected = ()
            continue
        geometry = bool(geometry and expected and _match(_edges(one), expected))
        agreed = geometry and _identity(a) == _identity(b)
        visible = agreed and a[3:] == b[3:] and base._visible(image, one)
        result.append((a, b, geometry, agreed, visible))
        issues |= not geometry
    # Residual identifiers outside recognised tables must also veto a key.
    # Per-word matches cannot supply a missing or repaired identifier.
    for words, grid in (([(w["x0"], w["top"], w["x1"], w["bottom"], w["text"])
                          for w in source.extract_words()], left), (page.get_text("words"), right)):
        boxes = [cell for cells, _ in grid for cell in cells if cell]
        for x, y, u, v, value, *_ in words:
            if not any(a <= (x+u)/2 <= c and b <= (y+v)/2 <= d for a, b, c, d in boxes):
                blocked.update(base._keys(value))
    return result, expected, blocked, int(issues)


def _document(raw, sector):
    import fitz
    import pdfplumber

    with fitz.open(stream=raw, filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
        _require(len(doc) == len(other.pages) == _PAGES[sector])
        rows, blocked, issues = [], set(), 0
        state = dict(edges=(), signals=(True,) * 7, header_rows=0, rows=[], issues=0)
        expected = base._X if sector == 0 else None
        for index, source in enumerate(other.pages):
            if sector == 0:
                rows.extend(_legacy(source, doc[index], index))
            else:
                body, expected, veto, problem = _page(source, doc[index], expected, index == 0, state)
                rows.extend(body)
                blocked.update(veto)
                issues += problem
            source.close()
        original = (rows, bool(expected), blocked, issues)
        alternate = original
        if not expected and state["edges"]:
            alternate = (state["rows"], True, blocked, state["issues"])
        return original, alternate, state["signals"], state["header_rows"]


def _previous(rows):
    votes = [(base._name(a[0]), base._keys(a[3]), ok) for a, _, _, _, ok in rows]
    names = Counter(n for n, _, _ in votes)
    codes = Counter(k for _, keys, _ in votes for k in keys)
    prior = {_identity(a) for (a, *_), (name, keys, ok) in zip(rows, votes, strict=True)
             if ok and len(keys) == 1 and names[name] == codes[next(iter(keys))] == 1}
    _require(len(rows) == sum(base._ROWS) and len(prior) == base._count(votes) == _PRIOR)
    return prior


def _counts(groups, accepted=None):
    _require(len(groups) == 10)
    prior = _previous(groups[0][0])
    names, codes = Counter(), Counter()
    legacy_names, legacy_codes = set(), set()
    candidates = defaultdict(list)
    result = dict(legacy_listed=len(prior), applicant=0, applicant_rows=0,
                  listed_rows=sum(len(rows) for rows, *_ in groups),
                  sections=len(groups), pages=sum(_PAGES), header_sections=sum(g[1] for g in groups),
                  layout_issues=sum(g[3] for g in groups), listed_agree_rows=0, aligned_geometry=0,
                  legacy_overlap=0, valid_code=0, complete_dates=0, named=0, no_note=0)
    for sector, (rows, header, blocked, _) in enumerate(groups):
        codes.update(blocked)
        for a, b, geometry, agreed, visible in rows:
            identifiers = _codes(a) | _codes(b)
            names_here = {base._name(v[0]) for v in (a, b) if v}
            codes.update(identifiers)
            names.update(names_here)
            result["aligned_geometry"] += int(geometry)
            result["listed_agree_rows"] += int(agreed)
            if not sector:
                legacy_names.update(names_here)
                legacy_codes.update(identifiers)
            if not (header and agreed and geometry and len(a) == len(b) == 7 and a[3:] == b[3:]):
                continue
            if not _valid(a[3]):
                continue
            result["valid_code"] += 1
            if not _dates(a[4], a[5], sector):
                continue
            result["complete_dates"] += 1
            if a[6]:
                continue
            result["no_note"] += 1
            if not base._candidate(a):
                continue
            result["named"] += 1
            if not sector or not visible:
                continue
            if names_here & legacy_names or identifiers & legacy_codes:
                result["legacy_overlap"] += 1
            candidates[_identity(a)].append(sector)

    # A previous observation is retained only once. An exact literal copy
    # in another section may confirm it. A changed, ambiguous or incomplete
    # occurrence in later sections cannot add or replace an earlier record.
    selected, active = set(prior), {0}
    repeats = 0
    for identity, occurrences in candidates.items():
        name, code = base._name(identity[0]), identity[3].lstrip("0")
        n = len(occurrences)
        combined = n + int(identity in prior)
        if (len(set(occurrences)) != n or combined != names[name] or combined != codes[code]):
            continue
        repeats += combined - 1
        selected.add(identity)
        active.update(occurrences)
    _require(prior <= selected)
    if accepted is not None:
        accepted.update(selected)
    result.update(listed=len(selected), listed_repetitions=repeats, active_sections=len(active),
                  legacy_retained=len(prior & selected),
                  listed_excluded_rows=result["listed_rows"] - len(selected) - repeats)
    _require(result["listed_excluded_rows"] >= 0)
    return result


def _expanded(documents):
    before, after = set(), set()
    initial = _counts([d[0] for d in documents], before)
    groups = [d[1] for d in documents]
    result = _counts(groups, after)
    _require(len(before) == initial["listed"] == _BASELINE and before <= after and len(after) == result["listed"])
    result.update(prior_listed=len(before), prior_retained=len(before & after),
                  alternate_headers=result["header_sections"]-initial["header_sections"],
                  header_rows=sum(d[3] for d in documents),
                  geometry_rejected=result["listed_rows"]-result["aligned_geometry"],
                  reader_rejected=result["aligned_geometry"]-result["listed_agree_rows"],
                  pixels_rejected=sum(int(agreed and a[3:] == b[3:] and base._candidate(a) and not visible)
                                      for rows, _, _, _ in groups for a, b, _, agreed, visible in rows))
    for i, label in enumerate(_FIELDS):
        result[label + "_headers"] = sum(d[2][i] for d in documents)
    return result


def diagnostics(*docs: bytes) -> dict:
    try:
        _require(len(docs) == len(PINS) == 10)
        _require((PINS[0]["url"], PINS[0]["sha256"], PINS[0]["byte_size"]) == (base.URL, base.DIGEST, base.SIZE))
        for raw, pin in zip(docs, PINS, strict=True):
            _require(type(raw) is bytes and len(raw) == pin["byte_size"] and sha256(raw).hexdigest() == pin["sha256"])
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return _expanded([_document(raw, i) for i, raw in enumerate(docs)])
    except Exception:
        raise ValueError("Trieste private review failed") from None


def review(*docs: bytes) -> dict:
    counts = diagnostics(*docs)
    if counts["legacy_retained"] != _PRIOR or counts["listed"] <= _PRIOR:
        raise ValueError("Trieste private review failed")
    return {k: counts[k] for k in ("listed", "applicant", "listed_rows", "applicant_rows")}
