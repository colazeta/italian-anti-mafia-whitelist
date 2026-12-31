"""Private, read-only corroboration of two frozen review queues. No individual output."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime
from hashlib import file_digest
from io import BytesIO
import logging
import os
from pathlib import Path
import re
from typing import NamedTuple
from xml.etree import ElementTree
from zipfile import ZipFile

import fiscal_access_residue as residue
from fiscal_access_residue import mixed, national, receipts
from white_list_archive.acquisition import reuse_profile
from white_list_archive.publishing import access_audit, companies, official_names, source_positions
from white_list_archive.semantic import fiscal_audit as fiscal


# Job 162217903079. Digests cover only the previously disclosed aggregate
# tables. No hash of a private selection, individual or small cell is exported.
BASE_FISCAL = "79e4b17a96ab5cdd9656e7ce899da06166b8ddb88b9366b3e85791da56722333"
BASE_RESIDUE = "d9e4ec91107f6b319400279822d570ed7bd9454e3db2e27d0635506e919ea395"
PINS = "ecd3acc3a6f36f44cf18a3017e63c831759ffc1bab93ececafa6b773186a64a9"
QUEUES = {"dossier_review": 70, "source_review": 198}
OUTCOMES = ("physical_review", "literal_review", "semantic_review", "conflict_review",
            "personal_review", "small_group_review", "privacy_review")


def _require(ok):
    if not ok:
        raise ValueError("Unverified access dossier")


def _digest(obj):
    return companies.digest(companies.encode(obj))


def _products(path, current):
    path = Path(path)
    _require(_digest((national.REGISTRY, national.SELECTION, mixed.FILES)) ==
             "06b2758cb815c539be5c7c0b188a71f75e2f2648bc846649dd1b5c5ddf7d8144")
    _require(path.name == "registry.json" and path.is_file() and not path.is_symlink()
             and path.stat().st_size == 113124950)
    with path.open("rb") as stream:
        _require(file_digest(stream, "sha256").hexdigest() == national.REGISTRY)
    selected, minimal, index = (mixed._load(path.with_name(k))
                                for k in ("presenze.json", "minime.json", "companies.json"))
    _require(_digest(selected["series"]) == _digest(current) == national.SELECTION)
    balance, _ = access_audit.partition(selected, index, minimal)
    _require((balance["total"], balance["corporate"], balance["minimal"]) == (85088, 79728, 5360))
    return index


def _baseline(groups):
    # Compare both accepted Verona representations with the *prior* aggregate.
    # This view is never used for conflicts, dates or evidence.
    for key, rows in groups.items():
        for row in rows:
            if key[2] == "verona-observed-20261226" and "identifiers" in row:
                yield dict(row, identifiers=[])
            else:
                yield row


def _selection(path, current, supplement):
    groups = national._groups(path, current, supplement)
    targets = residue._scope(path, current, groups)
    residue._check_fields(targets, groups)
    _require(_digest(fiscal.measure(_baseline(groups))) == BASE_FISCAL
             and _digest(receipts.PINS) == PINS)
    reviews = []
    counts = residue._classify(targets, groups, reviews=reviews)
    _require(counts.total() == 2401 and _digest(residue._summary(counts)) == BASE_RESIDUE
             and Counter(q for *_, q in reviews) == QUEUES
             and len({code for _, _, code, _ in reviews}) == len(reviews))
    for source, _, _, queue in reviews:
        item = targets[source]
        _require(bool(fiscal.receipt(item)[0]) == (queue == "dossier_review")
                 and item["authority_key"] not in ("rieti", "vicenza"))
    return targets, groups, reviews


def _dates(store, targets, groups):
    """Require the date on the very same research record as the literal pair."""
    result = {}
    seen = set()
    for item in targets.values():
        if not fiscal.receipt(item)[0]:
            continue
        area = item["authority_key"]
        meta = receipts.six.OBSERVATIONS[area]
        _require(area not in seen and item["source_url"] == meta["url"] and item["sha256"] == meta["sha256"]
                 and item["population_scope"] == meta["role"] and item["reference_date"] == meta["observed_on"])
        seen.add(area)
        data = receipts._read(store, area)
        projected = receipts._rows(area, item, data)
        _require(Counter(map(companies.encode, projected)) ==
                 Counter(map(companies.encode, groups[fiscal.key(item)])))
        listed = item["population_scope"] == "listed"
        field = "data_iscrizione" if listed else "data_domanda"
        for row in data["iscrizioni" if listed else "domande"]:
            k = item["source_key"], row["denominazione"], row["campo_originale"]
            result.setdefault(k, []).append(row[field])
    _require(seen == receipts.PINS.keys() and sum(map(len, result.values())) == 266)
    return result


def _stamp(value):
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == datetime.min.time() else None
    if not isinstance(value, str):
        return None
    try:
        if re.fullmatch(r"[0-9]{1,2}([./-])[0-9]{1,2}\1[0-9]{4}", value):
            return datetime.strptime(re.sub("[.-]", "/", value), "%d/%m/%Y").date().isoformat()
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return date.fromisoformat(value).isoformat()
    except ValueError:
        pass
    return None


def _stem(name):
    """An extra veto even where the legal forms differ. Never supply a name."""
    folded = companies._fold(name or "")
    suffix = companies._FORM.search(folded)
    return folded[:suffix.start() if suffix else None].replace(" ", "")


def _privacy(name):
    # Require the entire text from both name filters. Isolated initials,
    # annotations and unclassified names remain for individual scrutiny.
    form = companies.corporate_name(name)
    parsed = official_names.parse(name, companies.FORMS)
    if (not form or form[1] != name or not parsed or parsed["name"] != name
            or parsed["form"] != form[0] or parsed["form"] != source_positions.literal(name, companies)
            or parsed["annotation"] or parsed["abbreviation"] or parsed["single_member"]
            or reuse_profile._SHAPE.search(name) or reuse_profile._CONTACT.search(name)
            or source_positions.BLOCK.search(name) or residue.STATUS_OR_HEADER.search(companies._fold(name))):
        return False
    folded = companies._fold(name)
    words = folded[:companies._FORM.search(folded).start()].split()
    return (any(word in companies._BUSINESS and len(word) > 2 for word in words)
            and all(len(word) > 1 or word in companies._BUSINESS for word in words))


class _Field(NamedTuple):
    location: tuple
    name: str
    number: str
    day: str | None
    corroborated: bool
    semantic: bool


class _Review:
    """Track only in-memory vetoes and actual document coordinates, never selection ordinals."""

    def __init__(self, targets, reviews):
        self.targets = targets
        self.pairs = {code: (source, name, queue) for source, name, code, queue in reviews}
        self.signals = {code.lstrip("0"): code for code in self.pairs}
        self.stems = defaultdict(set)
        self.names = defaultdict(set)
        for code, (_, name, _) in self.pairs.items():
            self.stems[_stem(name)].add(code)
            self.names[national._label(name)].add(code)
        self.veto = set()
        self.places = defaultdict(set)
        self.fields = defaultdict(list)
        self.layout = {}

    def compare(self, groups, index):
        # The frozen residue pass has already checked labels, raw cells and
        # structured identifiers nationwide. Compare stems and the actual
        # final index too, including former names, aliases and source codes.
        stems = Counter()
        for rows in groups.values():
            for row in rows:
                stem = _stem(row.get("name"))
                if stem in self.stems:
                    stems[stem] += 1
        for stem, codes in self.stems.items():
            if stems[stem] != 1:
                self.veto.update(codes)
        for series in index["series"]:
            for row in series["rows"]:
                for k in ("name", "source_name", "previous_name", "abbreviation"):
                    if row.get(k):
                        self.veto.update(self.stems.get(_stem(row[k]), ()))
                        self.veto.update(self.names.get(national._label(row[k]), ()))
                values = [row["identifier"], *(e["value"] for e in row.get("source_codes", []))]
                for value in values:
                    for signal in national._ids(value):
                        if signal in self.signals:
                            self.veto.add(self.signals[signal])

    def observe(self, location, cells):
        """Unbound or rejected rows can veto, but can never corroborate."""
        seen = Counter()
        for cell in cells:
            if not isinstance(cell, (str, int, float)):
                continue
            text = str(cell)
            for value in national._ids(text):
                if value in self.signals:
                    code = self.signals[value]
                    self.places[code].add(location)
                    seen[code] += 1
            if isinstance(cell, str):
                for code in self.names.get(national._label(cell), ()):
                    self.places[code].add(location)
        self.veto.update(k for k, n in seen.items() if n > 1)

    def wanted(self, source, value):
        return isinstance(value, str) and value in self.pairs and self.pairs[value][0] == source

    def add(self, source, location, row, columns, agreed, semantic):
        _require(len(columns) == len(set(columns)) == 3 and all(0 <= j < len(row) for j in columns))
        name, code, day = (row[j] for j in columns)
        if self.wanted(source, code):
            self.fields[code].append(_Field((location, columns), name, code, _stamp(day), agreed, semantic))

    def reason(self, code, dates):
        source, name, queue = self.pairs[code]
        hits = self.fields[code]
        if len(hits) != 1:
            return "physical_review"
        row, = hits
        if row.name != name or row.number != code or not row.corroborated:
            return "literal_review"
        if (not row.semantic or not row.day or not "2012-01-01" <= row.day <= self.targets[source]["reference_date"]
                or queue == "dossier_review" and dates.get((source, name, code)) != [row.day]):
            return "semantic_review"
        if code in self.veto or self.places[code] != {row.location[0]}:
            return "conflict_review"
        if not _privacy(name):
            return "personal_review"
        return "privacy_review"

    def classify(self, dates):
        by_source = Counter()
        counts = Counter()
        for code, (source, _, _) in self.pairs.items():
            outcome = self.reason(code, dates)
            if outcome == "privacy_review":
                by_source[source] += 1
            else:
                counts[outcome] += 1
        for source, n in by_source.items():
            total = self.targets[source]["presences"]
            _require(0 < n <= total)
            counts["privacy_review" if national._safe(n, total) else "small_group_review"] += n
        _require(counts.total() == len(self.pairs) and counts.keys() <= set(OUTCOMES))
        return counts


def _pins(item):
    """Use only the selected role. The list order is part of the Ragusa bundle."""
    import depth_workbooks
    import vibo_successor_review as vibo

    area, role = item["authority_key"], item["population_scope"]
    if area in receipts.PINS or area == "verona":
        meta = receipts.six.OBSERVATIONS[area]
        _require((role, item["reference_date"], item["presences"]) ==
                 (meta["role"], meta["observed_on"], meta["count"]))
        pins = [meta]
    elif area == "vibo-valentia":
        url, digest, size = vibo.PINS[role][1]
        pins = [dict(url=vibo.HOST + url, sha256=digest, byte_size=size)]
    else:
        _require(area in {"terni", "novara", "rovigo", "ragusa"})
        docs = depth_workbooks.pins(area)
        if area == "ragusa" and role == "listed":
            pins = docs[:-1]
            _require(len(pins) == 10 and item["digest_basis"] == "bundle"
                     and companies.digest("".join(p["sha256"] for p in pins).encode("ascii")) == item["sha256"])
            return pins
        pins = [docs[0 if role == "listed" else -1]]
    _require(item["digest_basis"] == "raw" and item["sha256"] == pins[0]["sha256"]
             and item["source_url"] == pins[0]["url"])
    return pins


def _original(store, pin):
    size, digest = pin["byte_size"], pin["sha256"]
    _require(type(size) is int and 0 < size <= 3_000_000 and re.fullmatch("[0-9a-f]{64}", digest))
    raw = store.read_verified(dict(byte_size=size, sha256=digest))
    _require(type(raw) is bytes and len(raw) == size and companies.digest(raw) == digest)
    return raw


def _html(raw, item, review):
    from white_list_archive.acquisition import la_spezia_applicant as html

    digest = item["sha256"]
    report = html.inspect_applicant(raw, digest=digest, size=len(raw), observed=item["reference_date"])
    _require(report["physical_rows"] == 14 and report["unique_dated_documentary_candidates"] == 13)
    for i, (table, _, row) in enumerate(html._table_identity(raw, "applicant")[2], 1):
        loc = digest, table, i
        review.observe(loc, row)
        if i > 1:
            review.add(item["source_key"], loc, row, (0, 3, 5), True, not row[6])


def _header(rows, role):
    from white_list_archive.acquisition.rovigo_intake import _columns

    day, opposite = (("listing_date", "application_date") if role == "listed"
                     else ("application_date", "listing_date"))
    heads = []
    for i, row in enumerate(rows):
        cols = _columns([str(c or "") for c in row])
        if "name" in cols and day in cols:
            heads.append((i, cols))
    if len(heads) == 1:
        start, cols = heads[0]
        fields = ("name", "identifier", day)
        if opposite not in cols and all(len(cols.get(k, ())) == 1 for k in fields):
            indices = tuple(cols[k][0] for k in fields)
            if len(set(indices)) == 3:
                return start, indices


def _pdf_columns(area, role, row, index, headed):
    """Fixed layouts only under the exact upstream replay and source digest."""
    if area in ("siena", "isernia"):
        return headed[1] if headed and index > headed[0] else None
    if area == "verona" and len(row) in (5, 6):
        return len(row)-5, len(row)-3, len(row)-1
    if area == "ragusa" and len(row) in (7, 9):
        return 0, len(row)-4, len(row)-(3 if role == "listed" else 2)
    if area == "vibo-valentia":
        if len(row) == (11 if role == "listed" else 9):
            return 0, 3, 6 if role == "listed" else 5
    else:
        layout = {"trieste": (7, 4), "vercelli": (10, 6), "verbano-cusio-ossola": (7, 5)}
        if area in layout and len(row) == layout[area][0]:
            return 0, 3, layout[area][1]


def _display(value):
    # Only horizontal padding and soft line breaks in one name cell.
    return re.sub(r"[ \r\n\x0b]+", " ", value).strip(" ")


def _pdf_agreement(page, boxes, row, cols, *, layout=False):
    """Exact second reading of three whole, distinct, same-row cell rectangles."""
    import fitz

    cells = [boxes[j] for j in cols]
    if any(box is None for box in cells) or page.first_annot or page.first_widget:
        return False
    last = -1
    top, bottom = cells[0][1::2]
    for j, (x, y, u, v) in zip(cols, cells, strict=True):
        if not (0 <= x < u <= page.rect.width and 0 <= y < v <= page.rect.height
                and x >= last and abs(y-top) <= 0.5 and abs(v-bottom) <= 0.5):
            return False
        last = u
        other = page.get_textbox(fitz.Rect(x, y, u, v) * page.derotation_matrix)
        if layout and j == cols[0] and row[j] and _display(other) == _display(row[j]):
            continue
        if not row[j] or other.rstrip("\r\n") != row[j]:
            return False
    return True


def _pdf_semantic(area, role, row, cols, heading=None):
    if heading:
        from white_list_archive.acquisition.rovigo_intake import _columns

        labels = _columns([str(c or "") for c in heading])
        if any(row[k] for k in labels.get("status", ())):
            return False
        for k in labels.get("expiry_date", ()):
            if row[k] and (not _stamp(row[k]) or not _stamp(row[cols[2]]) or _stamp(row[k]) < _stamp(row[cols[2]])):
                return False
    if area == "vibo-valentia":
        status = companies._fold(row[-3] or "")
        ordinary = {"ISCRITTA", "ISCRITTO"} if role == "listed" else {"IN ISTRUTTORIA", "RICHIEDENTE"}
        if status not in ordinary or any(row[-2:]):
            return False
    if area == "ragusa" and row[-1]:
        return False
    if area == "vercelli" and (row[5] or row[9]):
        return False
    if area in ("trieste", "verbano-cusio-ossola") and row[6]:
        return False
    if role == "listed" and area in ("trieste", "ragusa", "vercelli", "vibo-valentia"):
        end = row[8 if area == "vercelli" else cols[2]+1]
        if end and (not _stamp(end) or not _stamp(row[cols[2]]) or _stamp(end) < _stamp(row[cols[2]])):
            return False
    return True


def _pdf(raw, pin, item, review):
    import fitz
    import pdfplumber

    area, role, source = (item[k] for k in ("authority_key", "population_scope", "source_key"))
    options = dict(x_tolerance=1, y_tolerance=0.8) if area == "vercelli" else {}
    tables_seen = 0
    ragusa_bound = area != "ragusa"
    with pdfplumber.open(BytesIO(raw)) as doc, fitz.open(stream=raw, filetype="pdf") as other:
        _require(0 < len(doc.pages) == len(other) <= 150)
        for p, page in enumerate(doc.pages, 1):
            second = other[p-1]
            _require(0 < page.width <= 5000 and 0 < page.height <= 5000
                     and abs(page.width-second.rect.width) < 1 and abs(page.height-second.rect.height) < 1)
            parallel = None
            if area == "verona" and hasattr(review, "parallel_row"):
                table2, = second.find_tables().tables
                parallel = table2.extract()
            for t, table in enumerate(page.find_tables(), 1):
                tables_seen += 1
                rows = table.extract(**options)
                headed = _header(rows, role) if area in ("isernia", "siena") else None
                if area == "ragusa" and p == t == 1 and rows:
                    import depth_ragusa as ragusa

                    if role == "listed":
                        first = 5 if len(rows[0]) == 9 else 2
                        if first < len(rows) and len(rows[first]) in (7, 9):
                            boxes = table.rows[first].cells
                            if ragusa._geometry(boxes, page.width, page.height, False):
                                ragusa_bound = all(ragusa._columns(page, second, boxes, boxes[0][1]))
                    else:
                        heading = _header(rows[:2], role)
                        ragusa_bound = bool(heading and heading[1] == (0, 3, 5))
                for i, (grid, row) in enumerate(zip(table.rows, rows, strict=True)):
                    loc = pin["sha256"], p, t, i+1
                    review.observe(loc, row)
                    cols = _pdf_columns(area, role, row, i, headed)
                    if not cols or not review.wanted(source, row[cols[1]]):
                        continue
                    _require(len(grid.cells) == len(row))
                    agreed = _pdf_agreement(second, grid.cells, row, cols)
                    if parallel is not None and t == 1 and i < len(parallel):
                        agreed = agreed or review.parallel_row(row, parallel[i])
                    header = rows[headed[0]] if headed else None
                    semantic = ragusa_bound and _pdf_semantic(area, role, row, cols, header)
                    review.add(source, loc, row, cols, agreed, semantic)
                    if row[cols[0]] and _pdf_agreement(second, grid.cells, row, cols, layout=True):
                        review.layout[loc] = _display(row[cols[0]])
            page.close()
    _require(tables_seen > 0)


def _terni_hidden(raw, *, last=794):
    """The two existing readers already bind cell values. Check visibility separately."""
    from openpyxl.utils import range_boundaries

    with ZipFile(BytesIO(raw)) as book:
        sheet = ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
    hidden = set()
    for col in sheet.iterfind(".//{*}col"):
        if (int(col.get("min")) <= 7 and (col.get("hidden", "0") not in ("0", "false")
                                          or float(col.get("width", "1")) <= 0)):
            return set(range(1, last+1))
    for merge in sheet.iterfind(".//{*}mergeCell"):
        x, y, _, bottom = range_boundaries(merge.get("ref"))
        if x <= 7:
            hidden.update(range(y, min(last, bottom)+1))
    for row in sheet.iterfind("{*}sheetData/{*}row"):
        if row.get("hidden", "0") not in ("0", "false") or float(row.get("ht", "1")) <= 0:
            hidden.add(int(row.get("r")))
    return hidden


def _workbook(raw, item, review, *, membership=None):
    import depth_novara as novara
    import depth_terni as terni

    area, role, source = (item[k] for k in ("authority_key", "population_scope", "source_key"))
    if area == "terni":
        rows, formulas, physical = terni._grid(raw)
        terni._legacy(rows, physical)
        first = [tuple(physical.get((i, j)) for j in range(1, 8)) for i in range(1, 12)]
        header = _header(first, role)
        hidden = _terni_hidden(raw) | {i for i, _ in formulas}
        if membership is not None:
            membership.append((rows, formulas, physical, hidden))
        bound = header is not None and header[1] == (0, 3, 4) and header[0]+1 not in hidden
        if not bound and header is None and 11 not in hidden and hasattr(review, "terni_header"):
            bound = review.terni_header(first)
        for i, row in rows.items():
            loc = item["sha256"], 1, i
            review.observe(loc, row)
            if i in hidden or not review.wanted(source, row[3]):
                continue
            end = terni._day(row[5])
            clean = (bound and not row[6] and type(row[4]) is datetime and end is not None
                     and terni._FIRST <= row[4] <= terni._DAY and row[4] <= end)
            review.add(source, loc, row, (0, 3, 4), True, clean)
        return

    rows, hidden, formulas, _ = novara._grid(raw, role)
    fields = novara._LISTING if role == "listed" else novara._APPLICATION
    current = None
    for i, row in enumerate(rows, 1):
        loc = item["sha256"], 1, i
        review.observe(loc, row)
        header = novara._header(row, fields)
        if header is not None:
            _require(i not in hidden | formulas and current in (None, header))
            current = header
            continue
        if current is None or i in hidden | formulas or not review.wanted(source, row[current[2]]):
            continue
        name, seat, number, stamp, last = current
        day = novara._date(row[stamp])
        if role == "listed":
            expiry = novara._date(row[last])
            clean = bool(day and expiry and day <= expiry)
        else:
            clean = not row[last] or companies._fold(str(row[last])) in {"IN ISTRUTTORIA", "RICHIEDENTE"}
        review.add(source, loc, row, (name, number, stamp), True, clean and bool(row[seat]))
    _require(current is not None)


def _word_field(review, source, digest, native, converted, i, j, row, cols, clean):
    loc = digest, i+1
    agreed = all(native[0][i][k] == converted[0][j][k] == row[k] for k in cols)
    review.add(source, loc, row, cols, agreed, clean)
    if hasattr(review, "padding"):
        review.padding(source, loc, native[0][i], converted[0][j], row, cols)
    name = cols[0]
    if (review.wanted(source, row[cols[1]])
            and _display(native[0][i][name]) == _display(converted[0][j][name]) == row[name]
            and all(native[0][i][k] == converted[0][j][k] == row[k] for k in cols[1:])):
        review.layout[loc] = row[name]


def _word(raw, item, review):
    import depth_rovigo as rov

    word = rov.word
    role, source, digest = item["population_scope"], item["source_key"], item["sha256"]
    _require((digest, len(raw)) == word._DEC21_PINS[role])
    native = word._native(raw)
    for i, row in enumerate(native[0], 1):
        review.observe((digest, i), row)
    if role == "applicant":
        left = rov._layout(*native)
        converted = rov._writer(raw)
        right = rov._layout(*converted)
        _require(left and left == right)
        columns, table, okay = left
        _require(okay and len(table) == 43 and sum(rov._identifier(r[columns["identifier"]]) for r in table[1:]) == 37)
        cols = tuple(columns[k] for k in ("name", "identifier", "application_date"))
        for offset, row in enumerate(table[1:], 1):
            i = len(native[0])-len(table)+offset
            j = len(converted[0])-len(table)+offset
            clean = (rov._day(row[cols[2]]) and not row[columns["status"]]
                     and not any(rov._HOLD.search(rov._token(v)) for v in row))
            _word_field(review, source, digest, native, converted, i, j, row, cols, clean)
        return

    # Reuse the exact one-gap, whole-table comparison, including the veto
    # from the unmatched native row. Do not locate a row by the sorted keys.
    physical, readings, reports = {}, {}, {}
    converted = word._docbook(raw)
    for kind, (rows, outside) in (("native", native), ("docbook", converted)):
        reports[kind], readings[kind], _ = word._reconcile(rows, outside, role)
        physical[kind] = [tuple(map(word._normal, row)) for row in rows]
    matches = word._listed_reviews(physical, readings, reports)["rovigo_ordered_review"]
    _require(matches["order_verified"] and not matches["ambiguous_gap"] and matches["candidate_keys"] == 285)
    gap = matches["prefix_matches"]
    left, right = readings["native"], readings["docbook"]
    _require(len(left) == len(right)+1 == matches["aligned_rows"]+1)
    for (i, _, columns), (j, _, _) in zip(left[:gap]+left[gap+1:], right, strict=True):
        row = physical["native"][i]
        _require(row == physical["docbook"][j])
        cols = tuple(columns[k][0] for k in ("name", "identifier", "listing_date"))
        day = _stamp(row[cols[2]])
        clean = bool(day and day <= "2026-12-21" and not any(row[k] for k in columns.get("status", ()))
                     and not any(rov._HOLD.search(rov._token(v)) for v in row))
        for k in columns.get("expiry_date", ()):
            if row[k] and (not day or not _stamp(row[k]) or _stamp(row[k]) < day):
                clean = False
        _word_field(review, source, digest, native, converted, i, j, row, cols, clean)


def _plan(targets):
    # All potential reads are bound before opening the archive. Rieti and
    # Vicenza have no eligible literal under the frozen triage.
    plan = {key: _pins(item) for key, item in targets.items()
            if item["authority_key"] not in ("rieti", "vicenza")}
    pins = [(p["url"], p["sha256"], p["byte_size"]) for docs in plan.values() for p in docs]
    _require(len(plan) == 16 and len(pins) == len({p[1] for p in pins}) == 25
             and _digest(pins) == "28c85ff1824e9f9a6ccdd08bbe3203a0f6fc4e2d0550e3aa32dc19689dfd43d9")
    return plan


def _physical(store, plan, review, *, terni=None):
    # Read a counterpart from the same 18-series selection only as a veto.
    areas = {review.targets[k]["authority_key"] for k, _, _ in review.pairs.values()}
    for key, pins in plan.items():
        item = review.targets[key]
        area = item["authority_key"]
        if area not in areas and not (area == "terni" and terni is not None):
            continue
        for pin in pins:
            raw = _original(store, pin)
            if area == "terni" and terni is not None:
                _workbook(raw, item, review, membership=terni)
            elif area == "la-spezia":
                _html(raw, item, review)
            elif area in ("novara", "terni"):
                _workbook(raw, item, review)
            elif area == "rovigo":
                _word(raw, item, review)
            else:
                _pdf(raw, pin, item, review)


def _summary(counts):
    """One national partition. Suppress small cells and derivable differences."""
    from itertools import combinations

    total = counts.total()
    _require(total == sum(QUEUES.values()) and counts.keys() <= set(OUTCOMES)
             and all(type(n) is int and n >= 0 for n in counts.values()))
    positive = tuple(k for k in OUTCOMES if counts[k])
    anchors = (0, *QUEUES.values(), 266, total)

    def safe(visible):
        if len(positive) - len(visible) == 1:
            return False
        # Every union of released cells and its complement must also be
        # safe against the previous totals, including the two known queues.
        sums = {0}
        for key in visible:
            sums |= {s + counts[key] for s in sums}
        sums |= {total-s for s in sums}
        return not any(0 < abs(s-a) < 10 for s in sums if s not in (0, total) for a in anchors)

    choices = (v for n in range(len(positive)+1) for v in combinations(positive, n) if safe(v))
    visible = max(choices, key=lambda v: ("privacy_review" in v, len(v)), default=())
    return {k: counts[k] if k in visible or not counts[k] else None for k in OUTCOMES}


def _projection(store, review, dates, current, membership):
    from copy import copy
    import fiscal_access_eligibility as proof
    import fiscal_terni_literals as terni
    from recover_five_cells import _read
    from white_list_archive.publishing import consultation
    import json

    _require(_read(store, terni.MEMBERSHIP) == companies.encode(membership))
    raw = _read(store, "fb64f8c64f8ce8a7d19803f2aaf07f65ecdce24c7e25460a0137bf9c2150fb64")
    rows = json.loads(raw)["observations"]
    _require(len(rows) == 182 and len(raw) == 40759)
    previous = {_stem(r["name"]) for r in rows}
    permitted = {companies.encode(r) for r in membership["private_review"]}
    origins = Counter(companies.encode(proof._origin(s)) for s in current)
    # Compare layout evidence separately. Never mutate the frozen review,
    # relax the multiplicity veto or replace the stored spelling.
    view = copy(review)
    view.fields = review.fields.copy()
    selected = defaultdict(list)
    for code, (key, name, _) in review.pairs.items():
        fields = review.fields[code]
        if len(fields) == 1 and review.layout.get(fields[0].location[0]) == name:
            view.fields[code] = [fields[0]._replace(name=name, corroborated=True)]
        if (view.reason(code, dates) != "privacy_review" or _stem(name) in previous
                or proof._RESTRICTION.search(companies._fold(name))):
            continue
        source = review.targets[key]
        origin = proof._origin(source)
        _require(source in current and origins[companies.encode(origin)] == 1
                 and source["source_url"].startswith("https://prefettura.interno.gov.it/"))
        row = dict(origin, name=name)
        if key != terni.members.SOURCE or companies.encode(row) in permitted:
            selected[key].append(row)
    for key, batch in selected.items():
        total = review.targets[key]["presences"]
        if len(batch) <= total and national._safe(len(batch), total):
            rows.extend(batch)
    payload = dict(schema_version=1, observations=sorted(rows, key=companies.encode))
    _require(len(set(map(companies.encode, rows))) == len(rows)
             and len(companies.encode(payload)) <= consultation.LIMIT)
    return payload


def retain_sheets(store, payload):
    from recover_five_cells import _retain

    count = len(payload["observations"])
    if count == 182:
        return dict(status="held", publications=0)
    _require(192 <= count <= 450)
    body = companies.encode(payload)
    digest, reused = _retain(store, payload)
    _require(companies.digest(body) == digest and type(reused) is bool)
    return dict(status="private", count=count, bytes=len(body), sha256=digest, reused=reused, publications=0)


def run(store, path, current, supplement, *, terni_transfer=None, sheets=None):
    """Called after the same protected replay. Never expose a row or a partial result."""
    fixed = dict(publication_approved=False, decision_only_cards=None, recoverable_cards=None, writes=0)
    previous = logging.root.manager.disable
    stage = "products"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            index = _products(path, current)
            stage = "selection"
            targets, groups, reviews = _selection(path, current, supplement)
            plan = _plan(targets)
            stage = "comparison"
            review = _Review(targets, reviews)
            review.compare(groups, index)
            del index
            stage = "receipts"
            dates = _dates(store, targets, groups)
            stage = "sources"
            if terni_transfer is None and sheets is None:
                del groups
                _physical(store, plan, review)
            else:
                grids = []
                _physical(store, plan, review, terni=grids)
            stage = "assessment"
            outcomes = _summary(review.classify(dates))
            if terni_transfer is not None or sheets is not None:
                import terni_members
                stage = "members"
                grid, = grids
                membership = terni_members.recover(grid, review, groups, current)
                if sheets is not None:
                    stage = "projection"
                    sheets.append(_projection(store, review, dates, current, membership))
                else:
                    terni_transfer.append(membership)
            return dict(fixed, status="compared", rows=len(reviews), selected=2401, series=len(targets),
                        national_series=188, detailed=85088, receipt_rows=266, **QUEUES, outcomes=outcomes)
    except (Exception, SystemExit):
        return dict(fixed, status="held_"+stage)
    finally:
        logging.disable(previous)
