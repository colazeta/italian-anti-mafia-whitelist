"""Read-only Matera review. Keep attachment labels, row status and procedure evidence separate."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

import openpyxl

import matera_timeline as history
from white_list_archive.acquisition import (
    capture_bindings, dec03_landing_review as landing, novara_dec08_local_context as context,
    paired_discovery, population_scope, replacement_evidence as dates,
)
from white_list_archive.parsers import matera_openxml as july


mt = history.mt
MARKER = "[matera-scope]"
REPO = "colazeta/italian-anti-mafia-whitelist"
STATE = "506e681e4b7ac85ac57ede4c2845612c982216d1"
INDEX = "1748adb3402d2cf4ac8ec3fd0cbee5206526f29a91ea378f95abb7090cbd594f"
REVIEW = "cb062930ac4cc383b712c575e8dc77d53c0a708e"
PROFILE = "c146d8eeb907f923d2a69e6995b2a306dc6eda341c5a2223cb1d156b5a49f29d"
# Indices within the frozen HTML history, not dates attributed to the workbooks.
PAGES = {"2026-10-15": 18, "2026-10-16": 19, "2026-10-17": 20, "2026-12-29": 104}
FIRST = "2026-10-16"
SHAPES = {"listed": (288, 10), "applicant": (101, 6)}
STATUSES = {"listed": {"listed": 254, "request": 33}, "applicant": {"request": 33, "update": 67}}
PREVIOUS = {"listed": history.HISTORY["listed_2"][1], "applicant": history.HISTORY["requests"][1]}


def _require(ok):
    if not ok:
        raise ValueError("Frozen Matera evidence differs")


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode()).hexdigest()


def _index():
    from review_quarantines_914 import read
    snapshot = read(STATE, "state.json")["robots"]["matera"]
    _require(_digest(snapshot) == INDEX and snapshot["authority_key"] == "matera"
             and not snapshot["errors"] and not snapshot["pending_urls"] and not snapshot["pending_queue"])
    resources = snapshot["resources"]
    pages = {}
    for day, slot in PAGES.items():
        row = resources[mt.PAGE]["capture_history"][slot]
        _require(row["captured_at"][:10] == day and row["content_type"].startswith("text/html")
                 and 0 < row["byte_size"] <= landing.MAX_HTML)
        pages[day] = dict(url=mt.PAGE, state=row)

    originals, receipts = {}, {}
    for role, (url, capture, size, digest) in mt.PINS.items():
        entries = resources[url]["capture_history"]
        review, = [e for e in entries if e["capture_id"] == capture]
        _require(review["sha256"] == digest and review["byte_size"] == size)
        receipts[role] = dict(url=url, capture_id=capture, byte_size=size, sha256=digest,
                              source_key=review["source_key"], captured_at=review["captured_at"])
        if role == "page":
            continue
        _require(len(entries) == len({e["capture_id"] for e in entries}) == 100
                 and entries[0]["captured_at"][:10] == FIRST and entries[-1]["captured_at"][:10] == "2026-12-29"
                 and all(e["sha256"] == digest and e["byte_size"] == size for e in entries))
        originals[role] = dict(url=url, state=entries[0])
        before_url, uid, length, old_sha = PREVIOUS[role]
        old = resources[before_url]["capture_history"][-1]
        _require((old["capture_id"], old["byte_size"], old["sha256"]) == (uid, length, old_sha))
        for day, doc in (("2026-10-15", old), (FIRST, entries[0])):
            start = datetime.fromisoformat(pages[day]["state"]["captured_at"])
            _require(start < datetime.fromisoformat(doc["captured_at"]) <= start + timedelta(seconds=15))
    for entry in (*pages.values(), *originals.values()):
        row = entry["state"]
        _require(row["source_key"] == "matera-robot-discovery" and row["http_status"] == 200
                 and row["reference_date"] is None)
    _require(population_scope.needs_review({k: mt.PINS[k][3] for k in SHAPES}))
    return pages, originals, receipts


class _Links(context._Probe):
    """Use the bounded local-context reader without attributing the surrounding page date."""
    def handle_starttag(self, tag, attrs):
        if tag == "base" and "href" in dict(attrs):
            raise ValueError("Unexpected base")
        if tag == "a":
            _require(sum(k == "href" for k, _ in attrs) <= 1)
        super().handle_starttag(tag, attrs)


_PUBLISHED = re.compile(r"\b(?:pubblicat[oaie]\s+(?:il|in data)|data\s+(?:di\s+)?pubblicazione)"
                        r"\s*[:\-]?\s*")
_EDITION = re.compile(r"\b(?:aggiornat[oaie]\s+(?:al\b|all['’]|alla data del\b)|"
                      r"aggiornamento\s+(?:al|del)\b|edizione\s+del\b|"
                      r"(?:elenco|situazione|iscritt[ei]|richiedent[ie])\s+al\b)\s*[:\-]?\s*")
_UNBOUND = re.compile(r"\b(?:pagina|ultimo aggiornamento|sito web|copyright)\b|@|\.(?:pdf|xlsx?|docx?)\b")


def _clue(labels, pattern, observed):
    found = set()
    for label in labels:
        if _UNBOUND.search(label) or dates.TOKEN.search(label) or len(label) > 400:
            continue
        for cue in pattern.finditer(label):
            stamp = dates.DAY.match(label, cue.end())
            if stamp is None:
                continue
            anchors = {m.end() for matcher in (_EDITION, _PUBLISHED) for m in matcher.finditer(label)}
            if any(day.start() not in anchors for day in dates.DAY.finditer(label)):
                return "ambiguous"
            try:
                found.add(dates._day(stamp))
            except ValueError:
                return "ambiguous"
    if not found:
        return None
    if len(found) != 1:
        return "ambiguous"
    value, = found
    return value if value <= observed else "after_capture"


def _signal(link, observed):
    label = context._normalise(link.parts)
    blocks = {context._normalise(c.parts) for c in link.contexts
              if not c.overflow and not c.unrelated_links and c.links == 1 and len(c.roles) == 1}
    labels = [label, *blocks]
    roles = {capture_bindings._role(x, "matera") for x in labels}
    roles.discard(None)
    indicator = next(iter(roles)) if len(roles) == 1 else "conflict" if roles else "undetermined"
    _require(indicator in {"listed", "applicant", "ambiguous_combined", "conflict", "undetermined"})
    update = any(re.search(r"\b(?:in aggiornamento|richieste? di aggiornamento|rinnovo)\b", s)
                 for s in labels if not _UNBOUND.search(s))
    result = dict(wording=indicator, update_wording=update, local_context=any(blocks))
    for kind, pattern in (("edition", _EDITION), ("publication", _PUBLISHED)):
        result[kind+"_clue"] = _clue(labels, pattern, observed)
        result[kind+"_locations"] = [where for where, texts in (("anchor", [label]), ("context", blocks))
                                    if _clue(texts, pattern, observed)]
    return result


def _page(raw, day):
    _require(0 < len(raw) <= landing.MAX_HTML)
    targets = {mt.PINS[k][0]: k for k in SHAPES}
    targets.update({p[0]: "previous_" + k for k, p in PREVIOUS.items()})
    visible = _Links(mt.PAGE, targets)
    direct = landing._Anchors(mt.PAGE, targets)
    for parser in (visible, direct):
        parser.feed(raw.decode("utf-8-sig"))
        parser.close()
    _require(direct.current is None)
    observed = {}
    for url, key in targets.items():
        links = visible.links[url]
        if (len(links) > 1 or any(not link.closed for link in links)
                or [context._normalise(link.parts) for link in links] != direct.labels[url]):
            observed[key] = {"anchor": "ambiguous"}
        elif not links:
            observed[key] = {"anchor": "absent"}
        else:
            observed[key] = dict(anchor="unique", **_signal(links[0], day))
    return observed


def _links(store, pages):
    results = {}
    for day, entry in pages.items():
        try:
            body, _ = paired_discovery._verify(store, entry)
            results[day] = _page(body, day)
        except Exception:
            results[day] = None
    def transition(day, current):
        prefix, opposite = ("", "previous_") if current else ("previous_", "")
        return bool(results[day] and all(results[day][prefix+k]["anchor"] == "unique"
                    and results[day][opposite+k]["anchor"] == "absent" for k in SHAPES))
    return dict(pages=results, verified_pages=sum(bool(v) for v in results.values()),
                previous_pair_only=transition("2026-10-15", False),
                current_pair_only=all(transition(day, True) for day in PAGES if day >= FIRST))


# Only fields bearing their own unambiguous heading may support a procedure.
# The historical spelling "inizo" is preserved in the selected July reader.
FIELDS = {
    "start": {"datainizoiscrizione", "datainizioiscrizione", "dataiscrizione", "datadiiscrizione"},
    "expiry": {"datascadenza", "datadiscadenza"},
    "application": {"datapresentazioneistanza", "datadipresentazioneistanza",
                    "datapresentazionedellistanza", "datapresentazionedomanda"},
    "protocol": {"protocollorichiesta", "protocolloistanza"},
    "sectors": {"settoridiiscrizione", "settoririchiesti"},
}


def _literal(cell, grid):
    text = mt.prior.reader.literal(cell)
    if text or cell.data_type in {"s", "f"}:
        _require(text == grid.get(cell.coordinate, ""))
    return text


CALENDAR = ("start", "expiry", "application")
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]{1,3})?")
_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T00:00:00(?:\.0{1,6})?)?")
_ERRORS = {"xml_disagreement", "formula_disagreement", "style_disagreement", "epoch_disagreement",
           "serial_disagreement", "fractional_serial", "unsupported_serial", "iso_disagreement",
           "unsupported_format", "unsupported_iso", "reader_failure"}


class _CalendarError(ValueError):
    """Only these fixed categories can be propagated to the diagnostic."""
    def __init__(self, code):
        super().__init__("Unverified date cell")
        self.code = code if code in _ERRORS else "reader_failure"


def _check(test, reason):
    if not test:
        raise _CalendarError(reason)


def _date_format(code):
    """A time, duration or isolated month is not a displayed calendar date."""
    from openpyxl.styles.numbers import is_date_format, is_timedelta_format

    if not code or not is_date_format(code) or is_timedelta_format(code):
        return False
    first = code.split(";", 1)[0].casefold()
    visible = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", first)
    return all(token in visible for token in ("y", "m", "d"))


def _calendar(cell, grid, epoch):
    """Use only the original coordinate, a complete calendar and exact decimal days."""
    value = cell.value
    if not isinstance(value, date):
        return july._source_date(_literal(cell, grid))
    if isinstance(value, datetime) and (value.tzinfo or value.time() != datetime.min.time()):
        return ""
    raw = grid.get(cell.coordinate, "")
    day = value.date() if isinstance(value, datetime) else value
    if _NUMBER.fullmatch(raw):
        _check(_date_format(cell.number_format), "unsupported_format")
        _check(len(raw) <= 64, "unsupported_serial")
        serial = Decimal(raw)
        _check(serial == serial.to_integral_value(), "fractional_serial")
        excel = openpyxl.utils.datetime
        _check(epoch in (excel.WINDOWS_EPOCH, excel.MAC_EPOCH), "epoch_disagreement")
        windows = epoch == excel.WINDOWS_EPOCH
        _check(0 < serial <= (date.max - epoch.date()).days and not (windows and serial == 60),
               "unsupported_serial")
        # The Windows system inserts a fictitious 29 February at serial 60.
        offset = int(windows and serial < 60)
        _check(epoch.date() + timedelta(days=int(serial) + offset) == day
               and excel.to_excel(day, epoch) == int(serial), "serial_disagreement")
    else:
        _check(bool(_ISO.fullmatch(raw)), "unsupported_iso")
        _check(raw[:10] == day.isoformat(), "iso_disagreement")
    return day.isoformat()


def _date_parts(raw, sheet, grid, epoch, phase):
    """Cross-check the source type, style and date system lost in the legacy text grid."""
    from fiscal_display import _paths, _styles, _xml

    with ZipFile(BytesIO(raw)) as archive:
        path, = _paths(archive, [sheet.title])
        phase["check"] = "date_epoch"
        workbook = _xml(archive, "xl/workbook.xml")
        options = workbook.findall("{*}workbookPr")
        _require(len(options) <= 1)
        switch = options[0].get("date1904", "0") if options else "0"
        excel = openpyxl.utils.datetime
        _check(switch in {"1", "true", "0", "false"} and epoch == (
            excel.MAC_EPOCH if switch in {"1", "true"} else excel.WINDOWS_EPOCH), "epoch_disagreement")
        phase["check"] = "date_styles"
        styles = _styles(archive) if "xl/styles.xml" in archive.namelist() else [("General", False)]
        phase["check"] = "date_strings"
        shared = (_xml(archive, "xl/sharedStrings.xml").findall("{*}si")
                  if "xl/sharedStrings.xml" in archive.namelist() else [])
        phase["check"] = "date_addresses"
        nodes = {}
        for row in _xml(archive, path).findall("{*}sheetData/{*}row"):
            for node in row.findall("{*}c"):
                address = node.get("r")
                _require(address in grid and address not in nodes
                         and str(openpyxl.utils.cell.coordinate_to_tuple(address)[0]) == row.get("r"))
                nodes[address] = node
        _require(nodes.keys() == grid.keys())
    return nodes, styles, shared


_INDIRECT = {"shared_literal", "shared_expression", "shared_member", "shared_malformed",
             "array_literal", "array_expression", "data_table", "other_indirect"}


def _indirect_shape(node):
    """Describe storage only. Never resolve references or use the cached value."""
    formula = node.find("{*}f")
    kind = formula.get("t")
    text = formula.text or ""
    literal = bool(re.fullmatch(r'"[^"]*"', text))
    if kind == "shared":
        if not re.fullmatch(r"[0-9]+", formula.get("si", "")):
            return "shared_malformed"
        if not text:
            return "shared_malformed" if "ref" in formula.attrib else "shared_member"
        if not formula.get("ref"):
            return "shared_malformed"
        return "shared_literal" if literal else "shared_expression"
    if kind == "array":
        return "array_literal" if literal else "array_expression"
    if kind == "dataTable":
        return "data_table"
    return "other_indirect"


def _source(cell, node):
    if node is None:
        return "absent"
    formula = node.find("{*}f")
    if formula is not None:
        if formula.get("t", "normal") != "normal":
            return "indirect_formula"
        return "literal_formula" if re.fullmatch(r'"[^"]*"', formula.text or "") else "computed_formula"
    kind = node.get("t", "n")
    value = node.findtext("{*}v")
    if not value and node.find("{*}is") is None:
        return "blank"
    if kind == "d":
        return "iso"
    if kind == "n":
        if cell.data_type != "d":
            return "raw_number"
        return "exponential_serial" if "e" in value.casefold() else "serial"
    return "text" if kind in {"inlineStr", "s", "str"} else "other"


def _readback(cell, grid, parts, kind):
    """Check physical storage without taking a formula result from the cache."""
    from fiscal_display import _value

    nodes, styles, shared = parts
    node = nodes.get(cell.coordinate)
    if node is None:
        _check(cell.value is None and cell.coordinate not in grid, "xml_disagreement")
        return "absent"
    address = cell.coordinate
    _check(len(node.findall("{*}f")) <= 1 and len(node.findall("{*}v")) <= 1
           and len(node.findall("{*}is")) <= 1, "xml_disagreement")
    if "formula" in kind:
        formula = node.find("{*}f")
        _check(cell.data_type == "f" and node.find("{*}is") is None, "formula_disagreement")
        _check(kind != "indirect_formula" and isinstance(cell.value, str)
               and cell.value == "=" + (formula.text or ""), "formula_disagreement")
        _check(mt.prior.reader.literal(cell) == grid[address], "formula_disagreement")
        return "formula"
    _check(cell.data_type != "f", "formula_disagreement")
    _check(node.find("{*}is") is None or (
        node.get("t") == "inlineStr" and node.find("{*}v") is None), "xml_disagreement")
    if kind == "blank":
        _check(cell.value is None and not grid[address], "xml_disagreement")
        return "blank"
    raw = _value(node, shared)
    clean = mt.prior.reader._clean
    _check(clean(raw) == grid[address], "xml_disagreement")
    if kind == "text":
        _check(cell.data_type == "s" and mt.prior.reader.literal(cell) == grid[address], "xml_disagreement")
        return "text"
    if kind == "iso":
        _check(cell.data_type == "d" and isinstance(cell.value, date), "iso_disagreement")
        return "explicit_iso"
    if kind == "other":
        return "unsupported"
    _check(raw and raw == grid[address] and len(raw) <= 64 and _NUMBER.fullmatch(raw), "xml_disagreement")
    index = node.get("s", "0")
    _check(index.isascii() and index.isdigit() and int(index) < len(styles), "style_disagreement")
    fmt, disabled = styles[int(index)]
    _check(fmt and cell.number_format == fmt, "style_disagreement")
    if kind == "raw_number":
        _check(type(cell.value) in (float, int) and Decimal(raw) == Decimal(str(cell.value)),
               "serial_disagreement")
        return "not_calendar"
    _check(not disabled and _date_format(fmt), "unsupported_format")
    return "calendar"


def _shared_day(cell, grid, nodes):
    """Accept only a complete vertical group repeating one quoted calendar literal."""
    fail = "formula_disagreement"
    formula = nodes[cell.coordinate].find("{*}f")
    index = formula.get("si", "")
    _check(formula.get("t") == "shared" and re.fullmatch(r"0|[1-9][0-9]{0,9}", index)
           and int(index) <= 4294967295, fail)
    members, other_spans = {}, []
    for address, node in nodes.items():
        for item in node.findall("{*}f"):
            token = item.get("si", "")
            if not token or token.lstrip("0") != index.lstrip("0"):
                if "ref" in item.attrib:
                    other_spans.append(item.get("ref"))
                continue
            _check(token == index and item.get("t") == "shared"
                   and len(node.findall("{*}f")) == 1 and len(node.findall("{*}v")) <= 1
                   and node.find("{*}is") is None and not len(item), fail)
            members[address] = item
    roots = [addr for addr, item in members.items() if item.get("ref") or item.text]
    _check(len(roots) == 1, fail)
    root = roots[0]
    master = members[root]
    match = re.fullmatch(r'"([0-9]{1,2}/[0-9]{1,2}/[0-9]{4})"', master.text or "")
    _check(match and july._source_date(match[1]), fail)
    column = cell.column_letter
    span = re.fullmatch(rf"{column}([1-9][0-9]{{0,5}}):{column}([1-9][0-9]{{0,5}})", master.get("ref", ""))
    _check(span, fail)
    first, last = int(span[1]), int(span[2])
    _check(2 <= first < last <= cell.parent.max_row and root == f"{column}{first}"
           and len(members) == last - first + 1, fail)
    for other in other_spans:
        left, top, right, bottom = openpyxl.utils.range_boundaries(other)
        _check(left <= right and top <= bottom and
               (cell.column < left or cell.column > right or bottom < first or top > last), fail)
    for row in range(first, last + 1):
        addr = f"{column}{row}"
        _check(addr in members, fail)
        item = members[addr]
        allowed = {"t", "si", "ref"} if addr == root else {"t", "si"}
        _check(set(item.attrib) == allowed and (addr == root or not item.text), fail)
        _check(grid.get(addr) == (match[1] if addr == root else ""), fail)
        observed = cell.parent[addr]
        _check(observed.data_type == "f" and observed.value == "=" + master.text
               and mt.prior.reader.literal(observed) == match[1], fail)
    return july._source_date(match[1])


class _Dates:
    """Only document/column categories, never locators, values or subgroup sizes."""
    def __init__(self, headings):
        self.headings = headings
        self.signals = {key: defaultdict(set) for key in CALENDAR}
        self.visits = Counter()
        self.order = set()
        self.failed = False

    def inspect(self, key, cell, grid, epoch, parts):
        report = self.signals[key]
        self.visits[key] += 1
        try:
            kind = _source(cell, parts[0].get(cell.coordinate))
            if kind == "indirect_formula":
                try:
                    value = _shared_day(cell, grid, parts[0])
                except (Exception, SystemExit):
                    report["source"].update({kind, _indirect_shape(parts[0][cell.coordinate])})
                    raise
                kind = "verified_shared_literal"
                report["source"].add(kind)
                report["format"].add("formula")
            else:
                report["source"].add(kind)
                report["format"].add(_readback(cell, grid, parts, kind))
                value = _calendar(cell, grid, epoch)
            if value:
                _check(kind in {"literal_formula", "verified_shared_literal", "text", "iso", "exponential_serial", "serial"},
                       "xml_disagreement")
                _check(date.fromisoformat(value).isoformat() == value, "xml_disagreement")
                report["timing"].add("before" if value < FIRST else "same_day" if value == FIRST else "after")
                report["validation"].add("after_capture" if key != "expiry" and value > FIRST else "explicit")
            elif kind in {"absent", "blank"}:
                report["validation"].add("missing")
            elif kind in {"computed_formula", "raw_number", "other"}:
                report["validation"].add("excluded")
            elif isinstance(cell.value, (datetime, time)):
                report["validation"].add("time_component")
            else:
                report["validation"].add("invalid" if grid.get(cell.coordinate) else "missing")
            return value
        except (Exception, SystemExit) as exc:
            self.failed = True
            if not isinstance(exc, _CalendarError) or exc.code not in _ERRORS:
                report["validation"].add("reader_failure")
            else:
                report["validation"].add(exc.code)
            return ""

    def report(self, expected):
        details = {}
        for key in CALENDAR:
            used = self.headings[key] == "unique"
            _require(self.visits[key] == (expected if used else 0))
            fields = self.signals[key]
            details[key] = {k: sorted(fields[k]) for k in ("source", "format", "validation", "timing")}
        return dict(headings=self.headings, calendar=details, order=sorted(self.order),
                    scan="review" if self.failed else "finished")


def _journal(store, receipts):
    data = history.review(store)
    _require(data["revision"] == REVIEW and data["edition_verified"] is False
             and _digest(data["counts"]) == PROFILE and data["originals"] == receipts)
    by_address = {role: {} for role in SHAPES}
    for item in data["journal"]:
        row = item["row"]
        fields = row["source_fields"]
        facts = fields["confirmed"]
        position = (facts["sheet"], facts["row"])
        target = by_address[item["role"]]
        _require(position == tuple(fields["physical_position"]) and position not in target
                 and fields["fiscal_cells"] == [facts["fiscal"]] and facts["scheme"] == "cf"
                 and row["name"] == facts["name"] and facts["status"] in STATUSES[item["role"]])
        target[position] = row
    return by_address


def _extent(raw, role, sheet, grid):
    """Distinguish a declared, empty right margin from a change of physical cells."""
    n, width = SHAPES[role]
    # The last three columns of the July listing can contain repeated notes.
    # A missing physical column is never assumed to exist, even if it is in
    # dimension.ref. All six columns of the other file are mandatory.
    minimum = len(july._LISTED_HEADER) if role == "listed" else width
    _require(sheet.sheet_state == "visible" and sheet.max_row == n
             and minimum <= sheet.max_column <= width and grid)
    cells = [openpyxl.utils.cell.coordinate_to_tuple(address) for address in grid]
    _require(all(1 <= i <= n and 1 <= j <= sheet.max_column for i, j in cells)
             and max(i for i, _ in cells) == n and max(j for _, j in cells) == sheet.max_column)
    reference = openpyxl.load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        frozen, = reference.worksheets
        _require(frozen.sheet_state == "visible" and (frozen.max_row, frozen.max_column) == (n, width)
                 and frozen.title == sheet.title)
    finally:
        reference.close()


def _workbook(raw, role, journal, *, phase=None):
    """Report only the type of check in progress, never a row, value or exception."""
    if phase is None:
        phase = {}
    phase["check"] = "journal_positions"
    n = SHAPES[role][0]
    _require(set(journal) == {(1, i) for i in range(2, n+1)})
    phase["check"] = "zip_bounds"
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        _require(len({m.filename for m in members}) == len(members) <= 500
                 and sum(m.file_size for m in members) <= 40_000_000
                 and not any(m.flag_bits & 1 or m.filename.startswith("xl/externalLinks/") for m in members))
    phase["check"] = "xml_addresses"
    (index, grid), = mt.xml_sheets(raw)
    phase["check"] = "workbook_reader"
    book = openpyxl.load_workbook(BytesIO(raw), read_only=False, data_only=False, keep_links=False)
    records, unique, physical = {}, set(), {}
    try:
        phase["check"] = "sheet_count"
        sheet, = book.worksheets
        phase["check"] = "sheet_extent"
        _require(index == 1)
        _extent(raw, role, sheet, grid)
        phase["check"] = "heading_literals"
        labels = [re.sub(r"[\s_'’.-]", "", _literal(c, grid).casefold()) for c in sheet[1]]
        phase["check"] = "layout"
        authority, fiscal, company = mt.prior.reader.matera_layout(labels)
        phase["check"] = "status_column"
        status, = [j for j, v in enumerate(labels) if v in {"statoiscrizione", "stato", "statoistanza"}]
        phase["check"] = "scheme"
        _require(labels[fiscal] in {"codicefiscale", "cf"})
        columns = [authority, fiscal, company, status]
        head = [openpyxl.utils.get_column_letter(i+1) for i in columns]
        fields, headings = {}, {}
        for key, names in FIELDS.items():
            hits = [j for j, label in enumerate(labels) if label in names]
            headings[key] = "absent" if not hits else "unique" if len(hits) == 1 else "ambiguous"
            if len(hits) == 1:
                fields[key] = hits[0]
        phase["headings"] = headings
        used = {j+1 for j in (*columns, *fields.values())}
        phase["check"] = "visibility"
        _require(not any(d.hidden and any(d.min <= j <= d.max for j in used)
                         for d in sheet.column_dimensions.values()))
        phase["check"] = "row_visibility"
        _require(not any(r.hidden for r in sheet.row_dimensions.values()))
        phase["check"] = "cell_merges"
        _require(not any(any(r.min_col <= j <= r.max_col for j in used) for r in sheet.merged_cells.ranges))
        for i, line in enumerate(sheet.iter_rows(min_row=2), 2):
            row = journal[1, i]
            facts = row["source_fields"]["confirmed"]
            phase["check"] = "anchor_literals"
            owner, code, name, state = [_literal(line[j], grid) for j in columns]
            phase["check"] = "authority"
            _require(owner.casefold() in {"mt", "matera", "prefettura di matera"})
            phase["check"] = "journal_literals"
            _require(name == facts["name"] and code == facts["fiscal"] and facts["columns"] == head)
            phase["check"] = "status_literal"
            _require(re.fullmatch(r"[A-Za-z_ ]+", state) and mt.STATUSES.get(mt.normal(state)) == facts["status"])
            phase["check"] = "identity"
            identity = history.identity(row)
            phase["check"] = "uniqueness"
            _require(identity not in records and identity[0] not in unique)
            unique.add(identity[0])
            physical[i] = identity
            records[identity] = dict(status=facts["status"], literal=(code, name, state))
        phase["check"] = "status_counts"
        _require(Counter(r["status"] for r in records.values()) == STATUSES[role])
        # Only enter the second pass after the original anchors and partition close.
        phase["check"] = "date_metadata"
        parts = _date_parts(raw, sheet, grid, book.epoch, phase)
        proof = _Dates(headings)
        bad_procedure = False
        for i, identity in physical.items():
            values = records[identity]
            for key, j in fields.items():
                cell = sheet.cell(row=i, column=j + 1)
                if key in CALENDAR:
                    phase["check"] = "calendar"
                    values[key] = proof.inspect(key, cell, grid, book.epoch, parts)
                    continue
                phase["check"] = "procedure_literal"
                try:
                    value = _literal(cell, grid)
                except (Exception, SystemExit):
                    bad_procedure = True
                    continue
                if key == "sectors":
                    try:
                        values[key] = tuple(july._sections(value))
                    except RuntimeError:
                        values[key] = ()
                elif re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{2,99}", value) and re.search(r"[1-9]", value):
                    values[key] = value
            phase["check"] = "date_order"
            start, end = values.get("start"), values.get("expiry")
            values["listing_pair"] = bool(start and end and start <= FIRST and start <= end)
            if "start" in fields and "expiry" in fields:
                proof.order.add("incomplete" if not start or not end else "reversed" if start > end
                                else "after_capture" if start > FIRST else "ordered")
            if start and start > FIRST:
                values["start"] = ""
            if values.get("application", "") > FIRST:
                values["application"] = ""
        phase["diagnostic"] = proof.report(n - 1)
        phase["check"] = "calendar"
        _require(not proof.failed)
        phase["check"] = "procedure_literal"
        _require(not bad_procedure)
    finally:
        book.close()
    phase["check"] = "fields_checked"
    return records, sorted(fields)


def _counts(total, **values):
    """Only disclose complete or empty coverage on the frozen denominators.

    The sheets and their intersections share rows. Even widely spaced counts
    could expose a small residual by inclusion-exclusion across three reports.
    """
    _require(total in {254, 67, 33, 21} and all(type(v) is int and 0 <= v <= total for v in values.values()))
    return dict(rows=total, **{k: "partial" if 0 < v < total else v for k, v in values.items()})


def _coverage(records):
    summary = {}
    for status in sorted({v["status"] for v in records.values()}):
        group = [v for v in records.values() if v["status"] == status]
        summary[status] = _counts(len(group), **{
            k: sum(bool(v.get(k)) for v in group)
            for k in ("start", "expiry", "listing_pair", "application", "protocol", "sectors")})
    return summary


def _overlap(first, second, *, diagnostic=None):
    """Compare procedure fields only within the already reviewed, unique name/code pairs."""
    if diagnostic is None:
        diagnostic = {}
    diagnostic["check"] = "identity_intersection"
    shared = first.keys() & second.keys()
    _require(len(shared) == 54)
    diagnostic["check"] = "status_pairs"
    requests = [k for k in shared if first[k]["status"] == second[k]["status"] == "request"]
    updates = [k for k in shared if first[k]["status"] == "listed" and second[k]["status"] == "update"]
    _require(len(shared) == 54 and len(requests) == 33 and len(updates) == 21)
    diagnostic["check"] = "request_fields"
    frequencies = [Counter(v.get("protocol") for v in group.values()) for group in (first, second)]
    matched = Counter()
    for k in requests:
        a, b = first[k], second[k]
        same = a["literal"] == b["literal"]
        matched["literal_fields"] += same
        complete = same
        for field in ("application", "protocol", "sectors"):
            value = a.get(field)
            comparable = bool(value and b.get(field))
            equal = comparable and value == b[field]
            matched[field + "_comparable"] += comparable
            matched[field + "_conflicting"] += comparable and not equal
            if field == "protocol":
                equal = equal and all(counts[value] == 1 for counts in frequencies)
            matched[field + "_confirmed"] += equal
            complete = complete and equal
        matched["all_fields"] += complete
    diagnostic["check"] = "distinct_statuses"
    timing = set()
    for k in updates:
        application = second[k].get("application")
        a = first[k]
        timing.add("unavailable" if not a["listing_pair"] or not application
                   else "before_start" if application < a["start"]
                   else "after_expiry" if application > a["expiry"] else "within_interval")
    result = dict(requests=_counts(len(requests), **matched),
                  distinct_statuses=_counts(len(updates), both_dated=sum(
                      bool(first[k]["listing_pair"] and second[k].get("application")) for k in updates)))
    diagnostic.update(check="measured", timing=sorted(timing))
    return result


def _replay(raw, role, journal):
    """An independent reproduction of the pinned result, never a field-check fallback."""
    try:
        config = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
        cfg, = [s for s in config if s["sha256"] == mt.BASE[role]]
        rows, proof = mt.inspect(raw, role, cfg)
        evidence = {}
        for row in rows:
            address = tuple(row["source_fields"]["physical_position"])
            _require(address not in evidence)
            evidence[address] = row["source_fields"]["confirmed"]
        expected = {key: row["source_fields"]["confirmed"] for key, row in journal.items()}
        _require(proof["held"] == 0 and len(rows) == SHAPES[role][0] - 1
                 and evidence == expected and proof["cf_valid"] == len(rows))
        return "confirmed"
    except (Exception, SystemExit):
        return "unverified"


_CHECKS = {
    "journal_unverified", "original_unverified", "journal_positions", "zip_bounds", "xml_addresses",
    "workbook_reader", "sheet_count", "sheet_extent", "heading_literals", "layout", "status_column",
    "scheme", "visibility", "row_visibility", "cell_merges", "anchor_literals", "authority",
    "journal_literals", "status_literal", "identity", "uniqueness", "date_metadata", "calendar",
    "procedure_literal", "date_order", "status_counts", "fields_checked", "previous_reader", "heading_scope",
    "coverage", "measured", "unverified", "date_epoch", "date_styles", "date_strings", "date_addresses",
}
_SIGNALS = {
    "source": _INDIRECT | {"verified_shared_literal", "absent", "blank", "text", "literal_formula", "computed_formula", "indirect_formula",
               "raw_number", "serial", "exponential_serial", "iso", "other"},
    "format": {"absent", "blank", "text", "formula", "calendar", "not_calendar", "explicit_iso", "unsupported"},
    "validation": _ERRORS | {"explicit", "after_capture", "missing", "excluded", "invalid", "time_component"},
    "timing": {"before", "same_day", "after"},
}


def _categories(values, allowed):
    _require(type(values) is list and all(type(v) is str and v in allowed for v in values)
             and values == sorted(set(values)))


def _diagnostics(files, comparison):
    """Fixed vocabulary only. Never return the underlying XML or cell objects."""
    _require(files.keys() == SHAPES.keys())
    for item in files.values():
        required = {"check", "previous_reader", "scan", "headings"}
        _require(item["check"] in _CHECKS and item["previous_reader"] in {"confirmed", "unverified"}
                 and item["scan"] in {"finished", "review", "unverified"})
        heads = item["headings"]
        _require(type(heads) is dict and (not heads or heads.keys() == FIELDS.keys())
                 and set(heads.values()) <= {"unique", "ambiguous", "absent"})
        if "reason" in item:
            required.add("reason")
            _require(item["reason"] in _ERRORS)
        if item["scan"] != "unverified":
            required.update(("order", "calendar"))
            _require(heads and item["calendar"].keys() == set(CALENDAR))
            _categories(item["order"], {"incomplete", "reversed", "after_capture", "ordered"})
            failed = False
            _require(bool(item["order"]) == (heads["start"] == heads["expiry"] == "unique"))
            for field, measured in item["calendar"].items():
                _require(measured.keys() == _SIGNALS.keys())
                for key, options in _SIGNALS.items():
                    _categories(measured[key], options)
                sources = set(measured["source"])
                _require(bool(sources & _INDIRECT) == ("indirect_formula" in sources))
                verdicts = set(measured["validation"])
                if "indirect_formula" in sources:
                    _require(bool(verdicts & _ERRORS))
                failed |= bool(verdicts & _ERRORS)
                _require(bool(verdicts) == (heads[field] == "unique")
                         and bool(measured["timing"]) == bool(verdicts & {"explicit", "after_capture"}))
                if not verdicts:
                    _require(not any(measured.values()))
            _require(failed == (item["scan"] == "review"))
        _require(item.keys() == required)
        if item["check"] == "measured":
            _require(item["scan"] == "finished" and item["previous_reader"] == "confirmed"
                     and "ambiguous" not in heads.values())
    step = comparison["check"]
    _require(step in {"blocked", "identity_intersection", "status_pairs", "request_fields",
                      "distinct_statuses", "measured"})
    if step == "measured":
        _require(all(d["check"] == "measured" for d in files.values())
                 and comparison.keys() == {"check", "timing"} and comparison["timing"])
        _categories(comparison["timing"], {"unavailable", "before_start", "within_interval", "after_expiry"})
    else:
        _require(comparison.keys() == {"check"})
    return dict(files=files, overlap=comparison)


def _procedures(store, originals, receipts):
    try:
        journal = _journal(store, receipts)
    except (Exception, SystemExit):
        detail = {k: dict(check="journal_unverified", previous_reader="unverified",
                          scan="unverified", headings={}) for k in SHAPES}
        return dict(previous_verified=False, files={}, overlap=None,
                    diagnostics=_diagnostics(detail, dict(check="blocked")))
    records, reports, detail = {}, {}, {}
    for role in SHAPES:
        entry = originals.get(role)
        stage, phase, replay = "original_unverified", {}, "unverified"
        try:
            _require(entry is not None)
            raw, _ = paired_discovery._verify(store, entry)
            stage = "fields_unverified"
            phase["check"] = "previous_reader"
            replay = _replay(raw, role, journal[role])
            group, headings = _workbook(raw, role, journal[role], phase=phase)
            phase["check"] = "previous_reader"
            _require(replay == "confirmed")
            phase["check"] = "heading_scope"
            _require("ambiguous" not in phase["headings"].values())
            phase["check"] = "coverage"
            reports[role] = dict(state="measured", fields=headings, by_status=_coverage(group))
            records[role] = group
            phase["check"] = "measured"
        except (Exception, SystemExit) as exc:
            if isinstance(exc, _CalendarError):
                phase["reason"] = exc.code
            reports[role] = dict(state=stage)
            if stage == "fields_unverified":
                reports[role].update(previous_reader=replay, check=phase.get("check", "unverified"))
        detail[role] = dict(phase.get("diagnostic", {"headings": phase.get("headings", {}), "scan": "unverified"}),
                            check=phase.get("check", "original_unverified"), previous_reader=replay)
        if "reason" in phase:
            detail[role]["reason"] = phase["reason"]
    overlap = None
    comparison = dict(check="blocked")
    if records.keys() == SHAPES.keys():
        try:
            overlap = _overlap(records["listed"], records["applicant"], diagnostic=comparison)
        except (Exception, SystemExit):
            pass  # The two independent sheet measurements remain available.
    return dict(previous_verified=True, files=reports, overlap=overlap,
                diagnostics=_diagnostics(detail, comparison))


def run(store):
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            pages, originals, receipts = _index()
            links = _links(store, pages)
            procedures = _procedures(store, originals, receipts)
    finally:
        logging.disable(previous)
    return dict(scope="matera_mixed_attachment", state_revision=STATE, previous_job=161914527451,
                previous_receipt=history.REVIEW, links=links, procedures=procedures,
                complete=(links["verified_pages"] == len(PAGES) and procedures["previous_verified"] is True
                          and procedures["files"].keys() == SHAPES.keys()
                          and all(d["state"] == "measured" for d in procedures["files"].values())
                          and procedures["diagnostics"]["overlap"]["check"] == "measured"
                          and procedures["overlap"] is not None),
                edition_verified=False, publication_approved=False, bindings=0, promotions=0, writes=0)


def _revision():
    from review_current_holds import _trusted
    sha = os.environ["GITHUB_SHA"]
    _require(_trusted(MARKER) and os.environ["GITHUB_REPOSITORY"] == REPO)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    _require(event["ref"] == "refs/heads/main" and event["repository"]["full_name"] == REPO
             and event["after"] == sha and event["head_commit"]["message"].split().count(MARKER) == 1)
    revisions = subprocess.check_output(["git", "rev-parse", "HEAD", "refs/remotes/origin/main"],
                                        timeout=10, stderr=subprocess.DEVNULL,
                                        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"})
    _require(revisions.decode("ascii").splitlines() == [sha, sha])
    return sha


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    label = "matera_scope_161914527451"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            revision = _revision()
            cfg = StoreConfig.from_env()
            result = run(EvidenceStore(client_for(cfg), cfg))
            message = json.dumps(dict(result, revision=revision), sort_keys=True)
            _require(len(message) <= 16000)
    except Exception:
        print(label, "unavailable")
        return 1
    finally:
        logging.disable(previous)
    print(label, message)
    return int(not result["complete"])


if __name__ == "__main__":
    raise SystemExit(main() if not sys.argv[1:] else 1)
