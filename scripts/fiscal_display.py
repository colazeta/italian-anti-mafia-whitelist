"""Read-only comparison of selected short fiscal fields, XLSX storage and display metadata."""
from collections import Counter, defaultdict
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import openpyxl
from openpyxl.styles.numbers import BUILTIN_FORMATS
from openpyxl.utils.cell import column_index_from_string

from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing import companies
from white_list_archive.semantic import fiscal_audit as fiscal, locator_replay, office_positions


@dataclass(frozen=True)
class Pin:
    size: int
    short: int
    name: str
    field: str
    selection: str
    config: str
    records: str


REGISTRY = "c1f935b54d1cd49729ce7b6b81824af9379e1fc674c0ae52ac144867072225b7"
# Size of the selected original, number of short fields, approved anchor columns,
# SHA-256 of aggregate selection, reader configuration and complete historical series.
PINS = {
    "arezzo-listed": Pin(
        72001, 17, "A", "D",
        "2e92ed9aa598eb1806bc9e61153604556861499ab60b59f3a7eceace9c671de7",
        "6b81cca8435e018d72a1dbffb9b34479967780bab7c913be6277cc72e00c666d",
        "b200df377d37b8135d158db1ed03d712c779ed5fad17806263604a210f73df16"),
    "campobasso-listed": Pin(
        380550, 26, "B", "F",
        "359f7b3bbc6b9e104e017d5f129c324b1564df6a9330f275d9453486023f8884",
        "7f64ee81bbec1f36dd76dae1482bd4cb407d90ab296f58f2940fbbc371ec9bbf",
        "1a745183ac6e4e1b50553216ff1214980c696498f7f1139da5aefe2d812ac346"),
    "catania-listed": Pin(
        210966, 41, "A", "E",
        "f5a0797030ad14c20a1cc1d846974b1996a8a17f3d8f9486d44b67d78c3337f8",
        "bfe5444fe3cd87406d5020cf204f223237a786d67aaa1bf81ca1bea21bf55cf2",
        "90b921db0c7cef38c856ff26853b24dd82dcd4a6e644c63e7982735286b0187e"),
    "sassari-combined": Pin(
        123745, 4, "A", "C",
        "6b29a764ee25c6813e84abb8d090e809a801066fe152a709ec6ef70d282d77c8",
        "ea3e59ac5c663e634036bc27f87b2e7239d9e635e30c5c50ee02b3e8a6dc8c60",
        "bcb8bf5ecc85e2d4949b1c9b67e8cd1a2ba6333b7150683b539c09703eee93ac"),
    "firenze-listed": Pin(
        74031, 1, "A", "D",
        "20f94652752bb42df3e5f0a55271eb6fa3ceabb6a649ef02c6ba9588114c3138",
        "bc8ff7c3327bf881169e6211bf601a4bb5d146e82d4cf9966201be17e0e9a022",
        "7e66cdb6ca333d6a686ddd123cba9351101a52d9ded435e743321635e3f644e9"),
    "fermo-listed": Pin(
        86108, 6, "B", "D",
        "1e9edc4cd185080498785eefefd2e015c19ce85fb6b67ce34d9341bcd03fab1c",
        "a02392ea11ff5effb1594f4b73ded863c245b92fcdfafff23f8287b5c2141dac",
        "e7f1c866ffeb34d0b3c789536c55526f88b8377534548b39847b8f64705453ff"),
    "fermo-applicants": Pin(
        78339, 5, "B", "D",
        "ee963402655f674cb69ab81fa4420556348a177564298b3db73889f17ed3670f",
        "632bc7277b4b57444a81b9f20a5de3f97b2c25d119846d821533ca6be6b3eed3",
        "1c5df0a38c0397b9a3149fd6b82710e2800e0337854dad11f4c7ac845bd97f61"),
    "grosseto-listed": Pin(
        61019, 28, "A", "D",
        "5f73fe7af6ce037e201afe3902010944ca21cdf7d99250bc7cd738c4ca5b816b",
        "05e35e980d22105b9246e87fabc4ae885f6bcab2676bb00190024ebc50f5140c",
        "0530193580514d564ccd937d6cac2cd341e0ae12a03486602efb531fe5cdd3ec"),
    "imperia-listed": Pin(
        86337, 9, "A", "D",
        "01d9e04943ea854f76a5321437bb25fec75b090bb490b6799165ebe5c4c4a4ce",
        "d9f70121d087e822783418003b63dd17b119847920071286100267a5a8808d9b",
        "4364ab13ccf6415e697fe774bb84e228182c0d3e688cd42f5ea579c8e12cfb17"),
}


def _require(ok):
    if not ok:
        raise ValueError("Unbound workbook evidence")


def _digest(obj):
    return companies.digest(companies.encode(obj))


def _registry(path):
    body = Path(path).read_bytes()
    _require(companies.digest(body) == REGISTRY)
    groups = defaultdict(list)
    for row in json.loads(body)["records"]:
        if row["source_key"] in PINS:
            groups[row["source_key"]].append(row)
    return groups


def _scope(source, current, groups):
    pin = PINS[source]
    item, = (r for r in current if r["source_key"] == source)
    configs = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    cfg, = (r for r in configs if r["source_key"] == source)
    _require(_digest(item) == pin.selection and _digest(cfg) == pin.config
             and fiscal.key(cfg) == fiscal.key(item) and cfg["sha256"] == item["sha256"])
    rows = groups[source]
    _require(len(rows) == item["presences"] and _digest(rows) == pin.records
             and all(fiscal.key(r) == fiscal.key(item) and r["capture_sha256"] == item["sha256"] for r in rows))
    targets = [r for r in rows if re.fullmatch(r"[0-9]{1,10}", r["identifier_field_raw"])
               and fiscal.measure([r])["unresolved"]]
    _require(len(targets) == pin.short)
    return cfg, rows, targets


def _positions(path, cfg, rows, names):
    """Reuse the reviewed sector groupings. Never locate a value by searching for its digits."""
    source = cfg["source_key"]
    if source in office_positions.EDITIONS:
        links = locator_replay.replay(path, cfg, rows)
        result = {}
        for record in rows:
            key = record["record_locator"]
            positions = []
            for loc in links[key]["positions"]:
                match = re.fullmatch(r"s([1-9]\d*):r([1-9]\d*)", loc)
                _require(match)
                positions.append(tuple(map(int, match.groups())))
            result[key] = positions
        return result

    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.publishing.public_contract import public_record

    batch = registry._parse_source(path, cfg)
    registry._validate_batch(cfg, batch)
    _require([public_record(r) for r in batch.records] == rows)
    result = {}
    for i, record in enumerate(rows, 1):
        fields = record["source_fields"]
        if source == "catania-listed":
            # The pinned reader validates this single sheet, header, rows 3..1866 and footer.
            _require(len(names) == 1 and len(rows) == 1864 and record["source_row_ordinal"] == i)
            positions = [(1, i + 2)]
        elif source == "sassari-combined":
            sheet, number = fields["physical_locator"].rsplit("!", 1)
            positions = [(names.index(sheet) + 1, int(number))]
        elif source == "imperia-listed":
            positions = []
            for loc in fields["physical_locators"]:
                sheet, number = loc.rsplit(":r", 1)
                positions.append((names.index(sheet) + 1, int(number)))
        else:
            raise ValueError("Unsupported workbook")
        result[record["record_locator"]] = positions
    return result


def _xml(archive, name):
    _require(archive.namelist().count(name) == 1 and archive.getinfo(name).file_size <= 16_000_000)
    body = archive.read(name)
    _require(not re.search(rb"<!\s*(DOCTYPE|ENTITY)", body, re.I))
    return ET.fromstring(body)


def _paths(archive, names):
    sheets = _xml(archive, "xl/workbook.xml").findall("{*}sheets/{*}sheet")
    _require([s.get("name") for s in sheets] == names and len(names) == len(set(names)))
    rels = _xml(archive, "xl/_rels/workbook.xml.rels")
    paths = []
    for sheet in sheets:
        link, = [v for k, v in sheet.attrib.items() if k.endswith("}id")]
        rel, = (v for v in rels if v.get("Id") == link)
        _require(rel.get("Type", "").endswith("/worksheet") and rel.get("TargetMode", "Internal") == "Internal")
        path = rel.get("Target", "")
        path = path[1:] if path.startswith("/") else "xl/" + path
        _require(re.fullmatch(r"xl/worksheets/sheet[1-9]\d*\.xml", path) and path not in paths)
        paths.append(path)
    return paths


def _styles(archive):
    styles = _xml(archive, "xl/styles.xml")
    custom = {}
    for f in styles.findall("{*}numFmts/{*}numFmt"):
        i = int(f.get("numFmtId"))
        _require(i not in custom and f.get("formatCode") is not None)
        custom[i] = f.get("formatCode")
    result = []
    for xf in styles.find("{*}cellXfs"):
        i = int(xf.get("numFmtId", "0"))
        code = custom.get(i, BUILTIN_FORMATS.get(i))
        result.append((code, xf.get("applyNumberFormat") in ("0", "false")))
    return result


def _format(styles, node, cell):
    i = int(node.get("s", "0"))
    _require(0 <= i < len(styles))
    code, disabled = styles[i]
    if code is None or code != cell.number_format:
        return "format_disagreement"
    if disabled:
        return "format_disabled"
    if code in ("General", "0", "@"):
        return {"General": "general", "0": "integer", "@": "text_style"}[code]
    if code == "00000000000":
        return "eleven_zero_mask"
    if re.fullmatch("0+", code):
        return "other_zero_mask"
    if code == ";;;":
        return "suppressed"
    return "other_format"


def _value(node, shared):
    kind = node.get("t", "n")
    value = node.findtext("{*}v")
    if kind == "s":
        _require(value and value.isdigit() and int(value) < len(shared))
        text = shared[int(value)]
    elif kind == "inlineStr":
        text, = node.findall("{*}is")
    else:
        return value
    _require(text.find(".//{*}rPh") is None)
    return "".join(t.text or "" for t in text.findall(".//{*}t"))


def _storage(node, value, cell, cached, expected):
    formula = node.find("{*}f") is not None
    if formula != (cell.data_type == "f"):
        return "reader_disagreement"
    if formula and value in (None, ""):
        return "formula_uncached" if cached.value is None else "reader_disagreement"
    if not formula and (cell.value != cached.value or cell.data_type != cached.data_type):
        return "reader_disagreement"
    if _clean(cached.value) != expected:
        return "record_disagreement"
    kind = node.get("t", "n")
    if kind == "n" and type(cached.value) is int and re.fullmatch(r"[0-9]+", value or ""):
        if int(value) != cached.value:
            return "reader_disagreement"
        if formula:
            return "formula_cached_number"
        return "short_number" if value == expected else "xml_leading_zero_review"
    if kind in ("s", "str", "inlineStr") and isinstance(cached.value, str) and value == cached.value:
        return "formula_cached_text" if formula else "short_text"
    return "other_storage"


def _visibility(sheet, coordinate):
    cell = sheet[coordinate]
    if coordinate in sheet.merged_cells:
        return "merged"
    row = sheet.row_dimensions.get(cell.row)
    cols = [c for c in sheet.column_dimensions.values()
            if (c.min or column_index_from_string(c.index)) <= cell.column <= (c.max or column_index_from_string(c.index))]
    if (sheet.sheet_state != "visible" or (row and (row.hidden or row.height == 0))
            or any(c.hidden or c.width == 0 for c in cols)):
        return "hidden"
    if any(coordinate in block.sqref for block in sheet.conditional_formatting):
        return "conditional"
    if (row and row.has_style) or any(c.has_style for c in cols):
        return "inherited_style"
    return "ordinary"


def _outcome(storage, style, visibility):
    if storage.startswith("formula_") or storage not in ("short_number", "short_text"):
        return storage
    if visibility != "ordinary":
        return visibility
    if style in {"format_disagreement", "format_disabled", "suppressed"}:
        return style
    if storage == "short_text":
        return "text_even_with_mask" if style == "eleven_zero_mask" else "short_text"
    if style == "eleven_zero_mask":
        return "explicit_mask_requires_display"
    return "plain_short_number" if style in ("general", "integer", "text_style") else "format_review"


def _fact(sheet, saved, row_node, record, pin, shared, styles):
    r = row_node.get("r")
    name, field = pin.name + r, pin.field + r
    nodes = row_node.findall("{*}c")
    anchor, = (c for c in nodes if c.get("r") == name)
    node, = (c for c in nodes if c.get("r") == field)
    cell = sheet[field]
    value = _value(node, shared)
    style = _format(styles, node, cell)
    visibility = _visibility(sheet, field)
    if (anchor.find("{*}f") is not None or not record["name"] or name in sheet.merged_cells
            or _clean(_value(anchor, shared)) != record["name"]
            or _clean(sheet[name].value) != record["name"] or _clean(saved[name].value) != record["name"]):
        storage = "anchor_disagreement"
    else:
        storage = _storage(node, value, cell, saved[field], record["identifier_field_raw"])
    # The last tuple is private. Compare repetitions exactly and discard after aggregation.
    return storage, style, visibility, (node.get("t", "n"), cell.number_format, value, node.findtext("{*}f"))


def _summarize(facts, expected):
    _require(len(facts) == expected and all(facts.values()))
    types, formats, visibility, outcomes = Counter(), Counter(), Counter(), Counter()
    for readings in facts.values():
        for storage, style, visible, _ in readings:
            types[storage] += 1
            formats[style] += 1
            visibility[visible] += 1
        reason = "repeat_disagreement" if len(set(readings)) != 1 else _outcome(*readings[0][:3])
        outcomes[reason] += 1
    _require(types.total() == formats.total() == visibility.total() and outcomes.total() == expected)
    return dict(observations=expected, occurrences=types.total(), outcomes=dict(outcomes),
                storage=dict(types), formats=dict(formats), visibility=dict(visibility))


def _read(path, cfg, rows, targets, *, observe=None):
    pin = PINS[cfg["source_key"]]
    facts, requested = defaultdict(list), defaultdict(dict)
    physical = {}
    with closing(openpyxl.load_workbook(path, keep_links=False)) as book, \
            closing(openpyxl.load_workbook(path, data_only=True, keep_links=False)) as cache, ZipFile(path) as archive:
        _require(book.sheetnames == cache.sheetnames)
        positions = _positions(path, cfg, rows, book.sheetnames)
        _require(len(positions) == len(rows))
        paths = _paths(archive, book.sheetnames)
        styles = _styles(archive)
        shared = (_xml(archive, "xl/sharedStrings.xml").findall("{*}si")
                  if "xl/sharedStrings.xml" in archive.namelist() else [])
        for record in targets:
            for index, n in positions[record["record_locator"]]:
                _require(1 <= index <= len(paths) and n > 0 and n not in requested[index])
                requested[index][n] = record
        for index, wanted in requested.items():
            xml_sheet = _xml(archive, paths[index - 1])
            sheet, saved = book.worksheets[index - 1], cache.worksheets[index - 1]
            seen = set()
            for row in xml_sheet.findall("{*}sheetData/{*}row"):
                n = int(row.get("r"))
                if n not in wanted:
                    continue
                _require(n not in seen)
                seen.add(n)
                record = wanted[n]
                fact = _fact(sheet, saved, row, record, pin, shared, styles)
                facts[record["record_locator"]].append(fact)
                if observe is not None:
                    physical[index, n] = record, fact
            _require(seen == wanted.keys())
        summary = _summarize(facts, pin.short)
        if observe is not None:
            observe(cfg["source_key"], archive, book, cache, physical)
    return summary


def review(store, current, *, path, observe=None):
    """Diagnose storage only. Never render, pad, substitute, evaluate formulas or release values."""
    prior = logging.root.manager.disable
    series = {}
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            try:
                groups = _registry(path)
            except (Exception, SystemExit):
                groups = {}
            for source, pin in PINS.items():
                stage = "selection"
                try:
                    cfg, rows, targets = _scope(source, current, groups)
                    stage = "original"
                    raw = store.read_digest_verified(cfg["sha256"])
                    _require(len(raw) == pin.size and companies.digest(raw) == cfg["sha256"])
                    stage = "workbook"
                    with TemporaryDirectory() as root:
                        original = Path(root) / "source.xlsx"
                        original.write_bytes(raw)
                        extra = {} if observe is None else {"observe": observe}
                        evidence = _read(original, cfg, rows, targets, **extra)
                    series[source] = dict(rows=len(rows), unresolved=fiscal.measure(rows)["unresolved"], **evidence)
                except (Exception, SystemExit):
                    series[source] = dict(unverified=True, gate=stage, expected=pin.short)
    finally:
        logging.disable(prior)
    expected = sum(pin.short for pin in PINS.values())
    checked = sum(item.get("observations", 0) for item in series.values())
    return dict(expected=expected, reviewed=checked, unverified=expected - checked, series=series,
                display_verified=0, corrections=0, publication_approved=False)
