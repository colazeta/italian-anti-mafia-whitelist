"""Private Prato cell comparisons. Return closed states and optionally observe the views in memory."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import BytesIO
import re
from struct import unpack_from
from zipfile import ZipFile

import openpyxl
from openpyxl.utils.cell import range_boundaries

from fiscal_display import _paths, _styles, _xml
from white_list_archive.acquisition import replacement_evidence as evidence, rovigo_intake as legacy
from white_list_archive.acquisition.reuse_evidence import MIN_GROUP
from white_list_archive.parsers import prato_sources as prato
from white_list_archive.publishing.companies import valid_number
from white_list_archive.publishing.source_positions import PERSONAL
from white_list_archive.semantic.fiscal_audit import TOKEN, valid_cf


# Never coerce a numeric field, cached formula or error into text.
INVALID = object()


@dataclass
class Reading:
    rows: dict = field(default_factory=dict)
    margins: list = field(default_factory=list)
    headers: list = field(default_factory=list)
    blocked: bool = False
    flattened: bool = False


def _text(x):
    return " ".join(x.split()) if isinstance(x, str) else ""


def _tokens(x):
    return tuple(s for s in TOKEN.findall(_text(x).upper()) if re.search("[0-9]", s) or PERSONAL.fullmatch(s))


def _xml_value(node, shared, styles, epoch):
    if node.find("{*}f") is not None:
        return INVALID
    kind = node.get("t", "n")
    values = node.findall("{*}v")
    inline = node.findall("{*}is")
    if len(values) > 1 or len(inline) > 1 or (values and inline):
        raise ValueError("Ambiguous cell")
    raw = values[0].text if values else None
    if not raw and not inline:
        return ""
    style = int(node.get("s", "0"))
    if not 0 <= style < len(styles):
        raise ValueError("Unknown format")
    fmt, disabled = styles[style]
    if fmt == ";;;":
        return INVALID
    if kind in {"inlineStr", "s"}:
        if kind == "s":
            if not raw or not raw.isascii() or not raw.isdigit() or int(raw) >= len(shared):
                raise ValueError("Shared string index")
            text = shared[int(raw)]
        else:
            text, = inline
        if text.find(".//{*}rPh") is not None:
            return INVALID
        return "".join(t.text or "" for t in text.findall(".//{*}t"))
    if kind == "d" and raw and re.fullmatch(r"\d{4}-\d\d-\d\d(?:T00:00:00(?:\.0+)?)?", raw):
        return date.fromisoformat(raw[:10])
    if kind != "n" or not raw or not re.fullmatch(r"-?[0-9]{1,14}(?:\.[0-9]{1,14})?", raw):
        return INVALID
    number = Decimal(raw)
    # Excel's documented 1900 leap-year exception makes serial 60 ambiguous.
    code = re.sub(r"\[\$-[^]]+\]|\\", "", (fmt or "").lower())
    day_format = (r"(?:(?:d{1,2}[/.-]m{1,3}|m{1,3}[/.-]d{1,2})[/.-](?:yy|yyyy)"
                  r"|yyyy[/.-]m{1,2}[/.-]d{1,2})(?:;@)?")
    if not disabled and re.fullmatch(day_format, code):
        if not 0 < number <= 2_900_000 or int(number) != number or (not epoch and number == 60):
            return INVALID
        base = date(1904, 1, 1) if epoch else date(1899, 12, 31)
        return base + timedelta(days=int(number) - int(not epoch and number > 60))
    return number


def _add_sheet(reading, index, cells):
    for n, positions in cells.items():
        if not positions:
            continue
        if max(positions) > 7:
            reading.blocked = True
        row = tuple(positions.get(col, "") for col in range(1, max(7, max(positions)) + 1))
        reading.rows[index, n] = row
        if n < 4:
            reading.margins.extend(v for v in row if _text(v))


def _xml_book(raw):
    """Resolve physical OOXML relationships, addresses, text and serial dates."""
    def hidden(node, attr="hidden"):
        return node.get(attr, "0").lower() not in ("0", "false", "off")

    result = Reading()
    with ZipFile(BytesIO(raw)) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names) or len(names) > 500 or sum(v.file_size for v in archive.infolist()) > 40_000_000:
            raise ValueError("Package boundary")
        book = _xml(archive, "xl/workbook.xml")
        sheets = book.findall("{*}sheets/{*}sheet")
        labels = [s.get("name") for s in sheets]
        paths = _paths(archive, labels)
        if tuple(labels) != prato._LISTED_SHEETS or any(s.get("state", "visible") != "visible" for s in sheets):
            result.blocked = True
        if {n for n in names if re.fullmatch(r"xl/worksheets/[^/]+\.xml", n)} != set(paths):
            raise ValueError("Unassigned sheet")
        epoch = any(hidden(p, "date1904") for p in book.findall("{*}workbookPr"))
        styles = _styles(archive)
        shared = (_xml(archive, "xl/sharedStrings.xml").findall("{*}si")
                  if "xl/sharedStrings.xml" in names else [])
        for i, path in enumerate(paths, 1):
            root = _xml(archive, path)
            if (any(hidden(v, "zeroHeight") for v in root.findall("{*}sheetFormatPr"))
                    or any(hidden(v) and int(v.get("min")) <= 7 for v in root.findall("{*}cols/{*}col"))
                    or any(range_boundaries(v.get("ref"))[3] >= 5 for v in root.findall("{*}mergeCells/{*}mergeCell"))):
                result.blocked = True
            cells, previous = defaultdict(dict), 0
            data, = root.findall("{*}sheetData")
            for row in data.findall("{*}row"):
                n = int(row.get("r"))
                if not previous < n <= 12000:
                    raise ValueError("Unexpected row")
                previous, seen = n, set()
                for node in row.findall("{*}c"):
                    ref = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]*)", node.get("r", ""))
                    if not ref or int(ref[2]) != n or ref[1] in seen:
                        raise ValueError("Ambiguous coordinate")
                    seen.add(ref[1])
                    col = 0
                    for letter in ref[1]:
                        col = 26 * col + ord(letter) - 64
                    value = _xml_value(node, shared, styles, epoch)
                    if value != "":
                        cells[n][col] = value
                        if hidden(row) or value is INVALID:
                            result.blocked = True
            _add_sheet(result, i, cells)
            result.headers.extend(t.text for t in root.findall("{*}headerFooter/*") if t.text)
    return result


def _open_book(raw):
    result = Reading()
    with closing(openpyxl.load_workbook(BytesIO(raw), data_only=False, keep_links=False)) as book:
        if tuple(book.sheetnames) != prato._LISTED_SHEETS:
            result.blocked = True
        for i, sheet in enumerate(book, 1):
            if sheet.max_row > 12000 or sheet.max_row * sheet.max_column > 1_000_000:
                raise ValueError("Unexpected sheet size")
            cells = defaultdict(dict)
            for row in sheet.iter_rows():
                for cell in row:
                    value = cell.value
                    if value is None or value == "":
                        continue
                    if cell.data_type in {"f", "e", "b"}:
                        value = INVALID
                    elif isinstance(value, datetime):
                        value = value.date() if value.time() == time.min and value.tzinfo is None else INVALID
                    elif isinstance(value, (int, float)):
                        value = Decimal(str(value))
                    if value is INVALID or not isinstance(value, (date, str, Decimal)):
                        result.blocked = True
                    cells[cell.row][cell.column] = value
            _add_sheet(result, i, cells)
    return result


def _word_rows(rows, margins, headers=()):
    # Preserve all cells, including empty Esito. Antiword can render the same
    # table as a DocBook table or as pipe-delimited paragraphs.
    return Reading({(1, i): tuple(map(_text, row)) for i, row in enumerate(rows, 1)},
                   [v for v in map(_text, margins) if v], list(headers),
                   any("\ufffd" in v or "|" in v for row in rows for v in row)
                   or any("|" in p for p in margins))


def _converted(rows, paragraphs):
    if rows:
        return _word_rows(rows, paragraphs)
    # Parse delimiters independently of the native width and row count.
    text = " ".join(_text(p) for p in paragraphs if _text(p))
    header = list(re.finditer(r"\bragione\s+sociale\s*\|", text, re.I))
    if len(header) != 1:
        return Reading(blocked=True)
    prefix = text[:header[0].start()].rstrip().removesuffix("|")
    parts = [_text(v) for v in text[header[0].start():].split("|")]
    if len(parts) % 8 == 1 and not parts[-1]:
        parts.pop()
    if len(parts) % 8 or any(parts[7::8]):
        return Reading(blocked=True)
    reading = _word_rows([parts[i:i+7] for i in range(0, len(parts), 8)], [prefix])
    reading.flattened = True
    return reading


def _continuous(word, table, rows):
    """Do not carry an applicant header across an intervening paragraph."""
    offset = 34 + 2 * legacy._word(word, 32)
    count = legacy._long(word, offset + 14)
    index = offset + 2 + 4 * legacy._word(word, offset)
    clx = unpack_from("<II", word, index + 2 + 8 * 33)
    body = "".join(t for _, _, t in legacy._pieces(word, table, *clx, count))
    parts = body.split("\x07")
    cursor = 0
    for row in rows:
        end = cursor + len(row)
        if end >= len(parts) or parts[end] or (cursor and "\r" in parts[cursor]):
            return False
        cursor = end + 1
    return cursor + 1 == len(parts)


def _word(raw):
    word, table, data = legacy._streams(raw)
    rows, margins = legacy._read_streams(word, table, data)
    native = _word_rows(rows, margins, legacy._header_footer(word, table))
    native.blocked |= not _continuous(word, table, rows)
    return native, _converted(*legacy._docbook(raw))


def _label(role, meta, html):
    from coverage_census import classify
    from fiscal_notice_links import _Target
    from white_list_archive.acquisition import prefecture_robots
    from white_list_archive.acquisition.dec03_landing_review import _Anchors

    page, _, _, previous, target, _, _ = meta
    attachments, _, _ = prefecture_robots.discover_links(html, page, ["prefettura.interno.gov.it"], "prato")
    original, visible = _Anchors(page, attachments), _Target(page, target)
    for parser in (original, visible):
        parser.feed(html.decode("utf-8", errors="strict"))
        parser.close()
    hits = [(url, text) for url, labels in original.labels.items() for text in labels
            if classify(text, "prato") == role]
    if (original.current or visible.current or visible.blocked or len(hits) != 1
            or hits[0][0] != target or previous in original.labels or original.labels[target] != [hits[0][1]]
            or visible.labels[target] != [hits[0][1]] or len(visible.attributes) != 1
            or any(classify(v, "prato") not in {None, role} for v in visible.attributes[0])):
        return None
    return hits[0][1]


def _edition(a, b, label, observed):
    def days(values):
        return {day for line in values if (day := evidence.labelled(line))}

    left, right = days(a.margins), days(b.margins)
    # Headers and footers may be fields or invisible. They can flag a
    # disagreement, never attest a date by themselves.
    loose = days(a.headers + b.headers)
    link = days([label]) if label else set()
    union = left | right | link | loose
    if len(union) > 1 or "ambiguous" in union:
        return "review", None
    if left != right or loose - left or (left and (a.blocked or b.blocked)):
        return "margin_not_reconfirmed", None
    if not union:
        return "observation_only", None
    day, = union
    if day != observed:
        return "different_day", day
    return ("label_and_margin" if link and left else "label" if link else "margin"), day


def _title(role, a, b):
    from coverage_census import classify

    cues = [{r for s in view.margins if (r := classify(_text(s).casefold(), "prato"))} for view in (a, b)]
    if not any(cues):
        return "absent"
    return "matching" if all(c == {role} for c in cues) else "conflict"


def _calendar(value):
    return type(value) is date or isinstance(value, str) and bool(prato._source_date(value)[0])


def _header(role, a, b):
    if role == "applicant":
        return a.rows.get((1, 1)) == b.rows.get((1, 1)) == prato._APPLICANT_HEADER
    for i, roman in enumerate(prato._ROMAN, 1):
        for view in (a, b):
            if tuple(map(_text, view.rows.get((i, 5), ()))) != prato._LISTED_HEADER:
                return False
            section = view.rows.get((i, 4))
            if not section or any(v != "" for v in section[1:]) or section != a.rows.get((i, 4)):
                return False
            try:
                prato._section_activity(_text(section[0]), roman)
            except ValueError:
                return False
    return True


def _reconcile(role, rows, other):
    """Expand literal seven-field groups back to their own positions."""
    groups = defaultdict(list)
    by_token = defaultdict(set)
    for pos, cells in rows.items():
        groups[cells].append(pos)
        for token in _tokens(cells[3]):
            by_token[token].add(cells)
    repeated = 0
    restored = {}
    for cells, positions in groups.items():
        if len(positions) > 1:
            if role != "listed" or len({i for i, _ in positions}) != len(positions):
                return False, "review"
            repeated += 1
        for pos in positions:
            restored[pos] = cells
    # A conflict identifies a review need. No fiscal token is a grouping key.
    if restored != other or any(len(values) != 1 for values in by_token.values()):
        return False, "review"
    if len(groups) < MIN_GROUP or (repeated and min(repeated, len(groups) - repeated) < MIN_GROUP):
        return True, "review"
    return True, "sector_repetitions" if repeated else "distinct"


def _readback(role, a, b):
    if not a.rows or not b.rows:
        return "unread"
    if a.rows.keys() != b.rows.keys() or any(len(row) != len(b.rows[p]) for p, row in a.rows.items()):
        return "different_boundaries"
    if any(v is INVALID for view in (a, b) for row in view.rows.values() for v in row):
        return "unsupported"
    if a.rows != b.rows:
        return "different_literals"
    if role == "listed":
        return "openxml_cells"
    return "native_and_pipes" if b.flattened else "native_and_docbook"


def _summary(role, a, b, label, observed):
    listed = role == "listed"
    header = _header(role, a, b)
    start = 6 if listed else 2
    rows, other = [{k: row for k, row in view.rows.items() if k[1] >= start} for view in (a, b)]
    boundary = (header and rows and rows.keys() == other.keys() and not a.blocked and not b.blocked
                and all(len(row) == 7 for view in (rows, other) for row in view.values()))
    positions = [pos for pos, row in rows.items() if any(v != "" for v in row)]
    matched = bool(boundary and positions and a.rows == b.rows)
    aligned = bool(boundary and positions and positions == [pos for pos, row in other.items() if any(v != "" for v in row)])

    def status(ok):
        return "checked" if ok else "review"

    def agree(cols, predicate):
        return aligned and all(all(rows[p][i] == other[p][i] for i in cols) and predicate(rows[p]) for p in positions)

    identity = agree((0, 1, 2, 3), lambda r: all(_text(r[i]) for i in (0, 1, 3)) and isinstance(r[2], str))
    # Preserve repetitions and cell boundaries, including stray tokens in
    # other columns and outside the table, before checking the check digits.
    inventory = {p: _tokens(rows[p][3]) for p in positions} if aligned else {}
    ids = bool(inventory and all(inventory.values()) and all(
        not any(_tokens(t) for t in view.margins + view.headers)
        and {(p, i): tokens for p, row in view.rows.items() for i, v in enumerate(row)
             if (tokens := _tokens(v))} == {(p, 3): tokens for p, tokens in inventory.items()} for view in (a, b)))
    literal = identity and ids and all(
        tuple(_text(rows[p][3]).upper().split()) == tokens and len(tokens) == len(set(tokens))
        for p, tokens in inventory.items())
    checksums = literal and all(valid_number(v) or valid_cf(v) for tokens in inventory.values() for v in tokens)
    formal = checksums and all(len(tokens) == 1 for tokens in inventory.values())
    dates = (4, 5) if listed else (5,)
    activity = header if listed else agree((4,), lambda r: bool(_text(r[4]).strip("-– ")))
    markers = {"", prato._UPDATE_RENEWAL} if listed else {""}
    edition, day = _edition(a, b, label, observed)
    reconciled, multiplicity = False, "review"
    if matched and identity and ids:
        reconciled, multiplicity = _reconcile(role, {p: rows[p] for p in positions}, {p: other[p] for p in positions})
    result = dict(
        anchor=status(label), title=_title(role, a, b), edition=edition, header=status(header),
        partition="unread" if not rows or not other else "balanced" if aligned else "partial",
        readback=_readback(role, a, b), cells=status(matched), identity=status(identity), identifiers=status(ids),
        fiscal_literals=status(literal), checksums=status(checksums), formal=status(formal),
        dates=status(agree(dates, lambda r: all(_calendar(r[i]) for i in dates))),
        activities=status(aligned and activity),
        literal_status=status(agree((6,), lambda r: isinstance(r[6], str) and _text(r[6]) in markers)),
        reconciliation=status(reconciled), multiplicity=multiplicity if formal else "review")
    return result, day, {token for values in inventory.values() for token in values}


def compare(meta, chunks, observed, *, observer=None):
    result = dict(role_separation="review", edition_alignment="review")
    days, populations = [], []
    for role in ("listed", "applicant"):
        try:
            html, raw = chunks[role]
            label = _label(role, meta[role], html)
            pair = (_xml_book(raw), _open_book(raw)) if role == "listed" else _word(raw)
            row, day, tokens = _summary(role, *pair, label, observed)
            result[role] = row
            if label and row["title"] != "conflict" and row["header"] == "checked":
                if day:
                    days.append(day)
                if (row["partition"] == "balanced" and len(tokens) >= MIN_GROUP
                        and all(row[k] == "checked" for k in ("cells", "identity", "identifiers",
                                                              "formal", "reconciliation"))):
                    populations.append(tokens)
        except Exception:
            # One conversion failure must not discard the other source's proof.
            result[role] = "reader_hold"
        else:
            if observer is not None:
                observer(role, *pair)
    if len(days) == 2:
        result["edition_alignment"] = "same_explicit" if days[0] == days[1] else "different_explicit"
    if len(populations) == 2:
        shared = set.intersection(*populations)
        if not shared or min(len(shared), *(len(p - shared) for p in populations)) >= MIN_GROUP:
            result["role_separation"] = "overlap" if shared else "disjoint"
    return result
