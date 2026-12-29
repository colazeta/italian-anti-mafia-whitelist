"""Private field evidence only, from the frozen 52385071265-1 candidate cohort."""
from collections import Counter
from contextlib import ExitStack, closing, redirect_stderr, redirect_stdout
from hashlib import sha256
import gzip
import io
import json
import logging
import os
from pathlib import Path
import re
import traceback
from zipfile import ZipFile

import pdfplumber

import review_candidate_receipts as prior
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing import companies, official_names, source_positions
from white_list_archive.publishing.companies import valid_number
from white_list_archive.semantic.fiscal_audit import valid_cf
from white_list_archive.storage.private_observations import save_snapshot

# Exact PDF page/grid counts measured on the same bytes in job 162057742269.
GRIDS = {
    "ascoli-piceno-listed": (41, 1578, 3156),
    "gorizia-applicants": (2, 72, 478),
    "laquila-listed": (24, 420, 3360),
    "cremona-combined": (5, 190, 3230),
    "foggia-listed": (24, 486, 4374),
    "udine-listed": (2, 40, 237),
    "siracusa-listed": (91, 450, 3150),
}
IMAGE_REVIEW = {"pordenone-provincial-applicants", "parma-operational"}
# These require a separate bounded pass, never increase the live parser limit.
LONG = {"viterbo-listed", "roma-listed", "perugia-applicants"}

# Private snapshot digests from run 52411527115 / job 162124489362.
# A replay must read these immutable objects, never create new copies for them.
FIRST_REVISION = "39daee3ecd640c0b4fe31a53e10f4b855bac4a84"
# Additional private digests from run 52423436679 / job 162164909847.
SECOND_REVISION = "2f36555eeb6a5a239881a1d5bed852e5b877f544"
SECOND = {
    "sassari-combined": ("9f9a6330ee7318e475fd4723c0110893cda4abed74c8588b40c3448b5a2bd72e", 512, 9),
    "ascoli-piceno-listed": ("6d728c273ddfad549953e845dbc38f6b9ee2dbb91ca9094218020d099a72ca6e", 256, 7),
}
RETAINED = {
    **SECOND,
    "viterbo-listed": ("a0306c1beb3f7f70f62c2fa46265b441075155999b6fcb1fc8cd9b42956f133f", 255, 2),
    "arezzo-applicants": ("ae37c0bb5dc9d620f80292d6b7c4133190f4cdc02ae85e7a6eef0c8ee199941b", 16, 5),
    "laquila-listed": ("a77e600a0fdf550347d7f17519332a86abee0b09aea11bdef988495348c8c864", 408, 11),
    "perugia-applicants": ("88b992ecf231a3678df7740f8c06c66cf9faf78c76b079e3fa0707de3cff6e31", 1035, 236),
    "roma-listed": ("a353114ae7d4884b0a9137b3c5ed77b5ab162a83ea9da3f7acfde2a95fc05d17", 1844, 363),
    "cremona-combined": ("d94b4d74277937a5e871ef94b4b0aa42ef95b465c9486e980aa4e0ec4179b2f7", 165, 23),
    "udine-listed": ("5cbcc71755065cdc1f2a711014ab2be9612ab1834af4dbcbf941559587dcb9ad", 17, 20),
    "siracusa-listed": ("995d0ec6b840421f4167b429f7a1fb5e309c4db556c71449cfad494384120e96", 356, 3),
}
RETRY = {"gorizia-applicants", "foggia-listed"}


def retained(store, source, identity, receipt, job):
    digest, pairs, holds = RETAINED[source]
    response = store.client.get_object(
        Bucket=store.config.bucket, Key=f"history/v1/observations/{digest}.json.gz")
    with closing(response["Body"]) as stream:
        with gzip.GzipFile(fileobj=stream) as f:
            raw = f.read(10_000_001)
    if len(raw) > 10_000_000 or sha256(raw).hexdigest() != digest:
        raise ValueError("Invalid private object")
    obj = json.loads(raw)
    version, revision = (2, SECOND_REVISION) if source in SECOND else (1, FIRST_REVISION)
    expected = dict(schema_version=1, method=f"physical_cell_review_52385071265_v{version}",
                    revision=revision, prior_revision=prior.CODE, job=job,
                    hypothesis=source, refusal=receipt["payload_sha256"],
                    capture_manifest_sha256=receipt["capture_manifest_sha256"],
                    capture_id=receipt["capture_id"], document_sha256=identity["document_sha256"])
    if (any(type(obj[k]) is not type(v) or obj[k] != v for k, v in expected.items())
            or any(obj[k] is not False for k in ("publication_approved", "edition_verified", "binding_approved"))
            or type(obj["cells"]) is not list or type(obj["held"]) is not list
            or len(obj["cells"]) != pairs or len(obj["held"]) != holds):
        raise ValueError("Different receipt or snapshot")
    return dict(hypothesis=source, retained_pairs=pairs, held_fields=holds, snapshot=digest, reused=True)


class Evidence:
    """One literal pair per physical anchor. No inference across rows or fields."""
    def __init__(self):
        self.seen = set()
        self.rows = []
        self.held = []
        self.counts = Counter()

    def add(self, loc, name, code, reason=None):
        if (len(self.seen) >= 12000 or not loc
                or any(type(n) is not int or n <= 0 for n in loc) or loc in self.seen):
            raise ValueError("Invalid physical position")
        self.seen.add(loc)
        if not reason:
            if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 500
                    or "@" in name or not any(c.isalpha() for c in name)
                    or _clean(name).casefold() in {"ragione sociale", "denominazione", "impresa"}):
                reason = "name"
            elif (not isinstance(code, str) or not code.isascii()
                  or not (valid_number(code.strip()) or valid_cf(code.strip().upper()))):
                reason = "fiscal"
        if reason:
            self.held.append((loc, reason))
        else:
            self.rows.append(dict(position=loc, name_cell=name, fiscal_cell=code))


def columns(row):
    """Two distinct explicit labels, even when the administrative dates are absent."""
    labels = [re.sub(r"[\s.’'/:_-]", "", _clean(cell).casefold()) for cell in row]
    names = [i for i, v in enumerate(labels) if v in
             {"ragionesociale", "denominazione", "denominazionesociale", "impresa", "ditta"}]
    fiscal = [i for i, v in enumerate(labels) if re.fullmatch(
        r"(?:codicefiscale|cf|partitaiva|piva)(?:(?:o|e|eo)?(?:codicefiscale|cf|partitaiva|piva))?", v)]
    if len(names) == len(fiscal) == 1 and names[0] != fiscal[0]:
        return len(row), names[0], fiscal[0]
    return None


def label(value):
    return re.sub(r"[\s.:/'’_\-]", "", _clean(value).casefold())


def vertical_labels(evidence, page, table_no, rows):
    """Two-column forms. Require labelled cells in one physically adjacent group."""
    if any(len(row) != 2 for row in rows):
        raise ValueError("Unexpected form")
    names = {"ragionesociale", "azienda", "denominazione", "denominazionesociale", "impresa"}
    fiscal = {"codicefiscale", "cf", "codicefiscalepartitaiva", "cfpiva"}
    roles = [label(row[0]) for row in rows]
    for row in rows:
        for value in row:
            key = label(value)
            if key.startswith(("ragionesociale", "azienda", "denominazione")):
                evidence.counts["name_prefix_cells"] += 1
            if key.startswith("codicefiscale"):
                evidence.counts["fiscal_prefix_cells"] += 1
    for i, role in enumerate(roles):
        if role in fiscal:
            evidence.counts["fiscal_labels"] += 1
        if role not in names:
            continue
        evidence.counts["name_labels"] += 1
        j = i + 1
        if j < len(rows) and roles[j] in {"sedelegale", "indirizzo"}:
            j += 1
        if j == len(rows) or roles[j] not in fiscal or (j+1 < len(rows) and roles[j+1] in fiscal):
            evidence.add((page, table_no, i+1, 2), None, None, "adjacent_labels")
        else:
            evidence.add((page, table_no, i+1, 2, j+1, 2), rows[i][1], rows[j][1])


# Only in the two frozen grids. A full fiscal token must be read as such,
# not composed from spaces, separate cells, name matches or previous editions.
_FISCAL_LABEL = r"(?:codicefiscale|codfiscale|codfisc|cf|partitaiva|piva|pi)"
_FISCAL_HEADER = re.compile(_FISCAL_LABEL + r"(?:(?:o|e|eo|oppure|&)?" + _FISCAL_LABEL + r")?")
_NAME_HEADER = re.compile(r"ragionesociale(?:dellimpresa)?|denominazione(?:sociale|impresa|dellimpresa|ditta|aziendale)?|ditta|impresa")
_TOKEN = re.compile(r"[0-9]{11}|" + source_positions.PERSONAL.pattern, re.I | re.ASCII)
_FORMS = re.compile(r"\b(?:" + "|".join((companies.FORMS | official_names.PARTNERS).values()) + r")\b")
_STATUS = re.compile(
    r"\b(?:I?IN *CORSO|ISCRIZIONE|ISCRITT[IAOE]|DOMAND[AE]|ISTANZ[AE]|RINNOV[OA]|RINNOVAT[AO]|"
    r"AGGIORNAMENTO|ISTRUTTORIA|IN ATTESA|IN VERIFICA|SOSPENSIONE|SOSPES[AO]|REVOC[AO]|CANCELLAT[AO]|"
    r"SCADUT[AO]|CESSAT[AO]|LIQUIDAZIONE|FALLIMENTO|CONCORDATO|RICHIEDENTE|SEZIONE|PAGINA|STATO|"
    r"SEDE|NOTE|PREFETTURA|NOMINATIVO|ATTIVITA|DENOMINAZIONE|RAGIONE SOCIALE)\b")


def _name_check(raw, other):
    name = _clean(raw)
    if name != _clean(other):
        return "readers"
    if not name:
        return "absent"
    folded = companies._fold(name)
    if (_STATUS.search(folded) or source_positions.OUTCOME.fullmatch(name)
            or _NAME_HEADER.fullmatch(label(name)) or _FISCAL_HEADER.fullmatch(label(name))):
        return "label_or_status"
    if "/" in name or len(_FORMS.findall(folded)) > 1:
        return "multiple"
    form = source_positions.literal(name, companies)
    if (source_positions.MIXED.search(folded) or official_names.MIXED.search(folded)
            or form is None or (_FORMS.search(folded) and not form)):
        return "mixed_or_unreadable"
    return "literal"


def _fiscal_check(raw, other):
    value = _clean(raw)
    if value != _clean(other):
        return "readers", None
    if not value:
        return "absent", None
    tokens = _TOKEN.findall(value)
    if len(tokens) > 1:
        return "multiple", None
    if not tokens:
        return ("interrupted" if _TOKEN.fullmatch(value.replace(" ", "")) else "shape"), None
    token, = tokens
    prefix = value.removesuffix(token)
    if prefix and (prefix[-1] not in " .:" or not _FISCAL_HEADER.fullmatch(label(prefix))):
        return "mixed", None
    if not (valid_number(token) or valid_cf(token.upper())):
        return "checksum", None
    return ("labelled" if value != token else "literal"), token


def _header(cells, listed):
    if listed:
        return prior.pdf.explicit_header(cells, "listed")
    # Two field labels are enough for a private pair. Never infer the
    # administrative date, or borrow the heading of a different table.
    labels = [re.sub(r"[()]", "", label(c)) for c in cells]
    names = [i for i, t in enumerate(labels) if _NAME_HEADER.fullmatch(t)]
    ids = [i for i, t in enumerate(labels) if _FISCAL_HEADER.fullmatch(t)]
    if (len(names) == len(ids) == 1 and not any(
            "scadenz" in t or re.match(r"data(?:di|d)?(?:prima)?iscriz", t) for t in labels)):
        return len(cells), names[0], ids[0]


def _headers(rows, listed):
    for i, row in enumerate(rows):
        if not any(map(_clean, row)):
            continue
        direct = _header([_clean(c) for c in row], listed)
        if direct:
            yield i, 1, direct
        elif not listed and i < 5 and i + 1 < len(rows):
            joined = [_clean(_clean(a) + " " + _clean(b)) for a, b in zip(row, rows[i+1], strict=True)]
            combined = _header(joined, False)
            if combined and any(_clean(row[j]) and _clean(rows[i+1][j]) for j in combined[1:]):
                yield i, 2, combined


def _same_columns(boxes, header, height, index, slots):
    """Both cells must match the labelled spans and occupy just one physical row."""
    name, code = (boxes[index][j] for j in slots)
    if not name or not code or name[1::2] != code[1::2] or min(name[2], code[2]) > max(name[0], code[0]):
        return False
    if index+1 < len(boxes) and any(b and b[1] < name[3] for b in boxes[index+1]):
        return False
    for j in slots:
        for h in range(header, header+height):
            anchor = boxes[h][j]
            if not anchor or anchor[::2] != boxes[index][j][::2] or anchor[3] > name[1]:
                return False
    return True


def _intersection(boxes, start, i, layout, row, second, reread):
    """Foggia only. A snapped grid can report the same physical field at two indexes.

    Check the entire horizontal partition, both labelled dates and a fresh
    reading strictly inside the common width. Never select by token content.
    """
    top, body = ([(j, box) for j, box in enumerate(boxes[k]) if box] for k in (start, i))
    if not reread or len(top) != len(body) or not top or not all(
            b[1::2] == line[0][1][1::2] and (k == 0 or line[k-1][1][2] == b[0])
            for line in (top, body) for k, (_, b) in enumerate(line)):
        return "geometry", None
    if top[0][1][3] > body[0][1][1] or (
            i+1 < len(boxes) and any(b and b[1] < body[0][1][3] for b in boxes[i+1])):
        return "geometry", None
    mapped, common = {}, {}
    for (j, a), (k, b) in zip(top, body, strict=True):
        left, right = max(a[0], b[0]), min(a[2], b[2])
        if (max(abs(a[0]-b[0]), abs(a[2]-b[2])) > 6
                or right-left < .9 * max(a[2]-a[0], b[2]-b[0])
                or (j != k and (boxes[i][j] or boxes[start][k]))):
            return "geometry", None
        mapped[j], common[j] = k, (left, b[1], right, b[3])
    if not all(j in mapped for j in layout[1:]):
        return "geometry", None
    n, f, begin, end = (mapped[j] for j in layout[1:])
    dates = [prior.pdf._calendar(_clean(row[j]), "foggia") for j in (begin, end)]
    if (not all(dates) or dates[1] < dates[0]
            or any(_clean(row[j]) != _clean(second[j]) for j in (begin, end))):
        return "geometry_dates", None
    bounds = [common[j] for j in layout[1:3]]
    for rect, col in zip(bounds, (n, f), strict=True):
        readings = reread(rect)
        if (len(readings) != 2 or not _clean(row[col])
                or any(_clean(v) != _clean(row[col]) for v in readings)):
            return "geometry_intersection", None
    return None, (n, f, bounds)


def checked_grid(evidence, key, page, table_no, rows, other, boxes, reread=None):
    """Count all rows and independently check each rectangle before retaining text."""
    counts = evidence.counts
    listed = key == "foggia-listed"
    if (not rows or len({len(r) for r in rows}) != 1 or not 1 <= len(rows[0]) <= 24
            or [len(r) for r in rows] != [len(r) for r in other]
            or [len(r) for r in rows] != [len(r) for r in boxes]):
        raise ValueError("Unexpected grid shape")
    candidates = list(_headers(rows, listed))
    if listed and (len(candidates) != 1 or len(rows[0]) != 9):
        raise ValueError("Foggia header")
    start, height, layout = candidates[0] if len(candidates) == 1 else (0, 0, None)
    if listed:
        if getattr(evidence, "foggia_columns", layout) != layout:
            raise ValueError("Foggia header")
        evidence.foggia_columns = layout
        counts["prefix_rows"] += start
    counts["headers"] += height
    blocked = None
    if not layout:
        blocked = "ambiguous_header" if candidates else "missing_header"
    elif (list(_headers(other, listed)) != candidates or any(
            "".join(_clean(rows[h][j]).split()) != "".join(_clean(other[h][j]).split())
            for h in range(start, start + height) for j in layout[1:] if j is not None)):
        blocked = "header_readers"
    else:
        counts["confirmed_headers"] += 1
        counts[f"name_column_{layout[1]+1}"] += 1
        counts[f"fiscal_column_{layout[2]+1}"] += 1
    for i, (row, second) in enumerate(zip(rows, other, strict=True)):
        counts[f"width_{len(row)}"] += 1
        counts["primary_blank"] += int(not any(map(_clean, row)))
        for j, cell in enumerate(row, 1):
            if _NAME_HEADER.fullmatch(label(cell)):
                counts[f"name_label_{j}"] += 1
            if _FISCAL_HEADER.fullmatch(label(cell)):
                counts[f"fiscal_label_{j}"] += 1
            elif re.search("codicefisc|partitaiva|piva|cfpi", label(cell)):
                counts[f"partial_fiscal_label_{j}"] += 1
            if valid_number(_clean(cell)):
                counts[f"valid_number_{j}"] += 1
                counts["valid_number_confirmed"] += int(_clean(cell) == _clean(second[j-1]))
            elif _clean(cell).isascii() and valid_cf(_clean(cell).upper()):
                counts[f"valid_alpha_{j}"] += 1
            elif _TOKEN.search(_clean(cell)):
                counts[f"other_token_{j}"] += 1
        if start <= i < start + height:
            continue
        if not any(map(_clean, row)) and not any(map(_clean, second)):
            counts["blank"] += 1
            continue
        loc = page, table_no, i+1
        if i < start or blocked:
            evidence.add(loc, None, None, "prefix" if i < start else blocked)
            continue
        n, f = layout[1:3]
        geometry = bounds = None
        if not _same_columns(boxes, start, height, i, (n, f)):
            geometry = "geometry"
            if listed:
                geometry, result = _intersection(boxes, start, i, layout, row, second, reread)
                if result:
                    n, f, bounds = result
                    counts["confirmed_intersections"] += 1
        name_state = _name_check(row[n], second[n])
        fiscal_state, token = _fiscal_check(row[f], second[f])
        counts["name_" + name_state] += 1
        counts["fiscal_" + fiscal_state] += 1
        if any(_NAME_HEADER.fullmatch(label(source[j])) or _FISCAL_HEADER.fullmatch(label(source[j]))
               for source in (row, second) for j in (n, f)):
            blocked = "unexpected_heading"
        if blocked:
            reason = blocked
        elif geometry:
            reason = geometry
        elif any(_TOKEN.search(_clean(c)) for source in (row, second) for j, c in enumerate(source) if j != f):
            reason = "additional_identifier"
        elif name_state != "literal":
            reason = "name_" + name_state
        elif token is None:
            reason = "fiscal_" + fiscal_state
        else:
            reason = None
        evidence.add(loc, row[n], token, reason)
        if evidence.rows and evidence.rows[-1]["position"] == loc:
            evidence.rows[-1].update(header=[start+1, height], columns=[n+1, f+1],
                                     rectangles=[boxes[i][n], boxes[i][f]], fiscal_cell_raw=row[f])
            if bounds:
                evidence.rows[-1].update(header_columns=[j+1 for j in layout[1:3]], intersections=bounds)
                counts["retained_intersections"] += 1


def _countercheck(table, text, width, height):
    def bounded(box):
        left, top, right, bottom = box
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise ValueError("Rectangle bounds")
        value = text.get_text_bounded(left, height-bottom, right, height-top, errors="strict")
        if len(value) > 10_000:
            raise ValueError("Text bounds")
        return value

    def reread(box):
        return table.page.crop(box).extract_text(), bounded(box)

    boxes = [row.cells for row in table.rows]
    other = [[bounded(b) if b else None for b in row] for row in boxes]
    return other, boxes, reread


def grid(evidence, key, page, table, table_no=1):
    """Check every header. Carry across pages only for the two pinned continuous tables."""
    active = None
    if key == "cremona-combined":
        if page == 1:
            if (len(table) < 2 or [_clean(c) for c in table[0][:7]] !=
                    ["N.", "Ragione Sociale", "Sede legale", "Codice Fiscale", "Data iscrizione", "", "N O T E"]
                    or [_clean(c) for c in table[1][:7]] != ["", "", "", "Partita IVA", "", "", ""]):
                raise ValueError("Cremona header")
            evidence.counts["headers"] += 2
        active = (17, 1, 3)
    elif key == "siracusa-listed":
        from white_list_archive.parsers.siracusa_tables import _validate_header
        _validate_header([_clean(c) for c in table[0]], population="listed")
        active = (7, 0, 3)
        evidence.counts["headers"] += 1
    elif key == "perugia-applicants" and page > 1 and evidence.counts["headers"] == 1:
        active = (7, 0, 3)
    elif key == "laquila-listed" and page > 1 and evidence.counts["headers"] == 1:
        active = (8, 0, 3)
    skip = 2 if key == "cremona-combined" and page == 1 else int(key == "siracusa-listed")
    if key == "ascoli-piceno-listed":
        vertical_labels(evidence, page, table_no, table)
        return
    if key in RETRY:
        raise ValueError("Independent grid required")
    for number, row in enumerate(table[skip:], skip + 1):
        if not any(_clean(c) for c in row):
            evidence.counts["blank"] += 1
            continue
        header = columns(row)
        if key == "laquila-listed":
            full = prior.pdf.explicit_header([_clean(c) for c in row], "listed")
            if full:
                header = full[:3]
            elif header:
                raise ValueError("Incomplete header")
        if header:
            if key == "perugia-applicants" and (page != 1 or number != 1 or header != (7, 0, 3)):
                raise ValueError("Perugia header")
            if key == "laquila-listed" and (page != 1 or number != 1 or header != (8, 0, 3)):
                raise ValueError("L'Aquila header")
            if key in {"cremona-combined", "siracusa-listed"}:
                raise ValueError("Additional header")
            active = header
            evidence.counts["headers"] += 1
            continue
        if key == "cremona-combined" and _clean(row[0]) != str(len(evidence.seen) + 1):
            raise ValueError("Cremona sequence")
        if not active or len(row) != active[0]:
            active = None
            evidence.add((page, table_no, number), None, None, "layout")
        else:
            # For continuous tables also require a populated seat and a
            # calendar anchor in the expected column. Never join fragments.
            if key in {"laquila-listed", "perugia-applicants"} and (
                    not _clean(row[1]) or not prior.pdf._calendar(_clean(row[5]), key.split("-")[0])):
                evidence.add((page, table_no, number), None, None, "anchor")
            else:
                evidence.add((page, table_no, number), row[active[1]], row[active[2]])


def text_page(evidence, key, page, p, pages):
    if key == "viterbo-listed":
        from white_list_archive.parsers import viterbo_pages as v
        text = page.extract_text(layout=True, x_tolerance=1, y_tolerance=2) or ""
        words = v._words(page)
        codes = re.findall(r"Codice\s+Fiscale(?:\s+o\s+P\.I:|/pIVA)\s+([A-Z0-9]+)\b", text, re.I)
        if text.count(f"Ditta/Società {p} di {pages}") != 1 or len(codes) != 1:
            evidence.add((p,), None, None, "labels")
            return
        start = v._unique(words, "RagioneSociale", p)
        end = v._unique(words, "Indirizzo", p)
        name = v._band(words, x_min=start["x1"] + 5, x_max=450,
                       y_min=start["top"] - 4, y_max=end["top"] - 5)
        evidence.add((p,), name, codes[0])
    elif key == "roma-listed":
        from white_list_archive.parsers import roma_positioned as r
        words = page.extract_words(x_tolerance=1, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
        starts, _ = r._row_starts(words, listed=True)
        for i, top in enumerate(starts):
            end = starts[i+1] - 3 if i+1 < len(starts) else 540
            name = r._text_in_band(words, 0, 168, top-3, end)
            code = r._text_in_band(words, 325, 426, top-3, end)
            office = r._text_in_band(words, 168, 264, top-3, end)
            dated = r._text_in_band(words, 426, 486, top-3, end)
            valid = office and code == r._aligned_identifier(words, top) and prior.pdf._calendar(dated, "roma")
            evidence.add((p, i+1), name, code, None if valid else "anchor")


def _grids(evidence, key, page, p, reference):
    with ExitStack() as stack:
        if reference is not None:
            rendered = stack.enter_context(closing(reference[p-1]))
            text = stack.enter_context(closing(rendered.get_textpage()))
            width, height = rendered.get_size()
            if (page.rotation != 0 or rendered.get_rotation() != 0
                    or tuple(page.bbox) != (0, 0, page.width, page.height)
                    or abs(width-page.width) > .25 or abs(height-page.height) > .25
                    or not 0 <= text.count_chars() <= 250_000):
                raise ValueError("Independent page bounds")
        tables = page.find_tables()
        if len(tables) != 1 and not (key in {"gorizia-applicants", "udine-listed", "ascoli-piceno-listed"} and 1 < len(tables) <= 32):
            if key == "perugia-applicants" and not tables:
                evidence.counts["tableless"] += 1
            else:
                raise ValueError("Table count")
        for table_no, table in enumerate(tables, 1):
            rows = table.extract()
            evidence.counts["physical"] += len(rows)
            evidence.counts["cells"] += sum(map(len, rows))
            if evidence.counts["physical"] > 12000 or evidence.counts["cells"] > 120000:
                raise ValueError("Grid bounds")
            if reference is None:
                grid(evidence, key, p, rows, table_no)
                continue
            if (evidence.counts["physical"] > GRIDS[key][1] or evidence.counts["cells"] > GRIDS[key][2]
                    or any(len(c or "") > 10_000 for row in rows for c in row)):
                raise ValueError("Independent grid bounds")
            checked_grid(evidence, key, p, table_no, rows, *_countercheck(table, text, width, height))


def pdf_evidence(key, content, evidence):
    if key in RETRY and len(content) > prior.pdf.MAX_BYTES:
        raise ValueError("Byte bounds")
    with ExitStack() as stack, pdfplumber.open(io.BytesIO(content)) as doc:
        pages = len(doc.pages)
        if key in LONG:
            if not 150 < pages <= 400:
                raise ValueError("Large PDF bounds")
        elif key not in GRIDS or pages != GRIDS[key][0]:
            raise ValueError("PDF bounds")
        reference = None
        if key in RETRY:
            import pypdfium2
            from white_list_archive.acquisition.first_edition import _PDFIUM
            stack.enter_context(_PDFIUM)
            reference = stack.enter_context(closing(pypdfium2.PdfDocument(content)))
            if len(reference) != pages:
                raise ValueError("Page count")
        evidence.counts["pages"] = pages
        for p, page in enumerate(doc.pages, 1):
            if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                raise ValueError("Page bounds")
            if key in {"viterbo-listed", "roma-listed"}:
                text_page(evidence, key, page, p, pages)
            else:
                _grids(evidence, key, page, p, reference)
            page.close()
        if key == "foggia-listed" and evidence.counts["headers"] != pages:
            raise ValueError("Foggia header denominator")
        if key in GRIDS:
            if (pages, evidence.counts["physical"], evidence.counts["cells"]) != GRIDS[key]:
                raise ValueError("Frozen grid changed")
        if key in RETRY:
            c = evidence.counts
            if (len(evidence.rows) + len(evidence.held) + c["headers"] + c["blank"] != c["physical"]
                    or (key == "foggia-listed" and (c["prefix_rows"], c["primary_blank"]) != (120, 0))
                    or (key == "gorizia-applicants" and
                        (c["width_6"], c["width_7"], c["primary_blank"]) != (26, 46, 17))):
                raise ValueError("Frozen row balance")
            c.update("held_" + reason for _, reason in evidence.held)


def bounded_sheet(sheet):
    """Ignore formatting-only extents, never populated cells outside the limits.

    OpenPyXL's bounded iter_rows by itself would silently clip actual cells.
    Read the physical row stream first, using the same read-only decoding.
    """
    from openpyxl.worksheet._reader import WorkSheetParser
    from white_list_archive.parsers import sassari_openxml as s
    previous = 0
    last = 0
    prefix = []
    with sheet._get_source() as stream:
        parser = WorkSheetParser(stream, sheet._shared_strings, data_only=False, epoch=sheet.parent.epoch)
        for i, row in parser.parse():
            if i <= previous:
                raise ValueError("Invalid row order")
            previous = i
            active = [c for c in row if c["value"] is not None]
            if not active:
                continue
            cols = [c["column"] for c in active]
            if (i > 12000 or min(cols) < 1 or max(cols) > 64 or cols != sorted(set(cols))
                    or any(c["row"] != i for c in active)):
                raise ValueError("Cell outside table bounds")
            last = i
            if i <= 25:
                values = [None] * 18
                for c in active:
                    if c["column"] <= 18 and c["data_type"] == "s":
                        values[c["column"]-1] = c["value"]
                prefix.extend([()] * (i - 1 - len(prefix)))
                prefix.append(tuple(values))
    try:
        index, _ = s._find_header(prefix)
    except ValueError:
        return None
    return index+1, last


def workbook_cells(book, evidence):
    if not 1 <= len(book.worksheets) <= 10:
        raise ValueError("Workbook bounds")
    matches = []
    for number, sheet in enumerate(book.worksheets, 1):
        region = bounded_sheet(sheet)
        if region:
            matches.append((number, sheet, *region))
    if len(matches) != 1 or matches[0][1].sheet_state != "visible":
        raise ValueError("Missing or ambiguous visible sheet")
    number, sheet, header, last = matches[0]
    evidence.counts["sheets"] = len(book.worksheets)
    evidence.counts["headers"] = 1
    sheet.reset_dimensions()
    rows = sheet.iter_rows(min_row=header+1, max_row=last, max_col=18)
    for i, row in enumerate(rows, header+1):
        if not any(c.value is not None for c in row):
            continue
        if any(c.data_type != "s" for c in row[:3]) or not _clean(row[1].value):
            evidence.add((number, i), None, None, "nonliteral_or_missing")
        else:
            evidence.add((number, i), row[0].value, row[2].value)


def office_evidence(key, content, evidence):
    with ZipFile(io.BytesIO(content)) as book:
        if len(book.infolist()) > 500 or sum(x.file_size for x in book.infolist()) > 40_000_000:
            raise ValueError("Office bounds")
    if key == "arezzo-applicants":
        from white_list_archive.parsers import arezzo_openxml as a
        doc = a.Document(io.BytesIO(content))
        if len(doc.tables) != 1 or not 1 < len(doc.tables[0].rows) <= 12000:
            raise ValueError("DOCX table count")
        table = doc.tables[0]
        labels = [_clean(c.text).casefold() for c in table.rows[0].cells]
        if len(labels) != 6 or not all(token in labels[i] for i, token in (
                (0, "ragione sociale"), (1, "sede legale"), (3, "codice fiscale"),
                (4, "attività"), (5, "data di presentazione"))):
            raise ValueError("DOCX columns")
        for i, row in enumerate(table.rows[1:], 2):
            cells = row.cells
            if (len(cells) != 6 or len({c._tc for c in cells}) != 6
                    or not _clean(cells[1].text) or not a._source_date(cells[5].text)):
                evidence.add((1, i), None, None, "structure")
                continue
            try:
                a._applicant_activities(cells[4].text)
            except ValueError:
                evidence.counts["unclassified_activities"] += 1
            evidence.add((1, i), cells[0].text, cells[3].text)
    elif key == "sassari-combined":
        from white_list_archive.parsers import sassari_openxml as s
        book = s.openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=False, keep_links=False)
        try:
            workbook_cells(book, evidence)
        finally:
            book.close()
    else:
        raise ValueError("Unexpected Office input")


def extract(key, content):
    evidence = Evidence()
    if key in IMAGE_REVIEW:
        evidence.counts["image_review_required"] = 1
    elif key in GRIDS or key in LONG:
        if not content.startswith(b"%PDF-"):
            raise ValueError("Not a PDF")
        pdf_evidence(key, content, evidence)
    else:
        office_evidence(key, content, evidence)
    return evidence


def recover(store, case, revision):
    shard, job, identity, stage, error = case
    source = identity["source_series_hypothesis"]
    content, receipt = prior.verified_input(store, *case)
    if (len(content) != identity["document_bytes"]
            or sha256(content).hexdigest() != identity["document_sha256"]):
        raise ValueError("Different capture")
    if source in RETAINED:
        return retained(store, source, identity, receipt, prior.WINDOWS[shard][0])
    if source not in RETRY | IMAGE_REVIEW:
        raise ValueError("Unrecognised document")
    evidence = extract(source, content)
    result = dict(hypothesis=source, counts=dict(evidence.counts),
                  held_fields=len(evidence.held), retained_pairs=0)
    if evidence.rows:
        snapshot = dict(schema_version=1, method="physical_cell_review_52385071265_v3",
                        revision=revision, prior_revision=prior.CODE, job=prior.WINDOWS[shard][0],
                        hypothesis=source, refusal=receipt["payload_sha256"],
                        capture_manifest_sha256=receipt["capture_manifest_sha256"],
                        capture_id=receipt["capture_id"], document_sha256=identity["document_sha256"],
                        counts=dict(evidence.counts), cells=evidence.rows, held=evidence.held,
                        publication_approved=False, edition_verified=False, binding_approved=False)
        if len(json.dumps(snapshot, ensure_ascii=False).encode()) > 10_000_000:
            raise ValueError("Evidence bound")
        result["snapshot"] = save_snapshot(store, snapshot)
        result["retained_pairs"] = len(evidence.rows)
    return result


def main():
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        return _approved_replay()
    finally:
        logging.disable(previous)


def _approved_replay():
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            revision = os.environ["GITHUB_SHA"]
            if (not re.fullmatch("[a-f0-9]{40}", revision) or os.getenv("GITHUB_JOB") != "replay-916"
                    or os.getenv("GITHUB_REF") != "refs/heads/main" or os.getenv("GITHUB_EVENT_NAME") != "push"):
                raise ValueError("Untrusted revision")
            head = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())["head_commit"]
            if head["id"] != revision or "[recover-52385071265]" not in head["message"]:
                raise ValueError("Not requested")
            cfg = prior.StoreConfig.from_env()
            store = prior.EvidenceStore(prior.client_for(cfg), cfg)
            cases = prior.cohort()
            if (len(cases) != 14 or {c[2]["source_series_hypothesis"] for c in cases}
                    != RETAINED.keys() | RETRY | IMAGE_REVIEW):
                raise ValueError("Unexpected cohort")
    except Exception:
        print("candidate_cells unavailable")
        return 1
    failures = reused = added = 0
    for case in cases:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                result = recover(store, case, revision)
                if result.get("reused"):
                    reused += result["retained_pairs"]
                else:
                    added += result["retained_pairs"]
        except Exception as exc:
            failures += 1
            frames = traceback.extract_tb(exc.__traceback__)
            result = dict(job=prior.WINDOWS[case[0]][0], blocked=True,
                          hypothesis=case[2]["source_series_hypothesis"],
                          local_lines=[f.lineno for f in frames if f.filename == __file__],
                          location=prior.refusal(exc)["at"])
        print("candidate_cells", json.dumps(result, sort_keys=True), flush=True)
    print("candidate_cells_summary", json.dumps(dict(attempted=len(cases), failures=failures, promotions=0,
                                                     reused_pairs=reused, new_pairs=added)))
    return int(bool(failures) or reused != 4864)


if __name__ == "__main__":
    raise SystemExit(main())
