"""Private XLSX style corroboration. Never render, infer, validate or supply missing digits."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
import math
import re

from lxml import etree
from openpyxl.styles.stylesheet import Stylesheet
from openpyxl.worksheet.cell_range import MultiCellRange

import fiscal_display as prior

_require = prior._require
# Full public Fiscal display JSON, 52453476519, job 162264947051, commit 425bc659.
PROFILE = "847ab8cf1fcacb92716c9c0003a4d0c5bb09c9ce1e4b7cb9c9138fafb42196ad"
BASE = dict(inherited_style=111, repeat_disagreement=2, plain_short_number=18, short_text=6)
TOTAL = 113
FIXED = dict(corrections=0, display_verified=0, writes=0, census_changed=False,
             publication_approved=False, recovered_identifiers=0)
EXPECTED = dict(FIXED, status="compared", previous_job=162264947051, series=9, reviewed=137,
                occurrences=195, inherited_style=111, repeat_disagreement=2, controls=24, inspected=TOTAL)
OUTCOMES = ("numeric_cell_plain", "numeric_default_plain", "literal_text_plain", "mixed_storage_plain",
            "literal_review", "visibility_review", "hierarchy_review", "literal_format_review",
            "mask_review", "format_review")
PLAIN = {"General", "@", "0"}
MASK = "00000000000"
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _uint(value):
    _require(re.fullmatch("[0-9]{1,10}", value or "") and int(value) <= 4294967295)
    return int(value)


def _bool(value):
    return {None: None, "true": True, "false": False, "1": True, "0": False}[value]


def _part(archive, name):
    """Independent lxml reading within the same bounded archive. No DTD or external resolution."""
    _require(archive.namelist().count(name) == 1 and archive.getinfo(name).file_size <= 16_000_000)
    raw = archive.read(name)
    _require(not re.search(rb"<!\s*(DOCTYPE|ENTITY)", raw, re.I))
    result = etree.fromstring(raw, etree.XMLParser(resolve_entities=False, no_network=True))
    _require(not result.getroottree().docinfo.doctype)
    return result


def _items(root, group, item):
    parent, = root.findall(MAIN+group)
    rows = parent.findall(MAIN+item)
    _require(len(rows) == _uint(parent.get("count", str(len(rows)))) <= 65536)
    return rows


@dataclass(frozen=True, repr=False)
class _XF:
    code: str | None
    parent: int | None
    apply: bool | None


class _Styles:
    """Compare raw OOXML IDs before openpyxl renumbers custom number formats."""
    def __init__(self, archive):
        root = prior._xml(archive, "xl/styles.xml")
        other = Stylesheet.from_tree(_part(archive, "xl/styles.xml"))
        _require(root.tag == MAIN+"styleSheet")
        custom = {}
        if root.find(MAIN+"numFmts") is not None:
            for node in _items(root, "numFmts", "numFmt"):
                i = _uint(node.get("numFmtId"))
                _require(i not in custom and node.get("formatCode") is not None)
                custom[i] = node.get("formatCode")
        _require(custom == other.custom_formats)

        def parse(nodes, peers):
            result = []
            for xf, peer in zip(nodes, peers, strict=True):
                i = _uint(xf.get("numFmtId", "0"))
                parent = _uint(xf.get("xfId")) if "xfId" in xf.attrib else None
                applies = _bool(xf.get("applyNumberFormat"))
                _require(i == peer.numFmtId and peer.xfId == parent and peer.applyNumberFormat is applies)
                code = custom.get(i, prior.BUILTIN_FORMATS.get(i))
                if i < 164 and i in custom and code != prior.BUILTIN_FORMATS.get(i):
                    code = None
                result.append(_XF(code, parent, applies))
            return result

        self.cells = parse(_items(root, "cellXfs", "xf"), other.cellXfs.xf)
        self.bases = parse(_items(root, "cellStyleXfs", "xf"), other.cellStyleXfs.xf)
        _require(self.cells and self.bases)

    def declarations(self, index):
        """Keep all declared alternatives. An inactive or uncertain mask cannot confer credit."""
        direct = self.cells[index]
        if direct.parent is not None and not 0 <= direct.parent < len(self.bases):
            return None
        base = self.bases[direct.parent if direct.parent is not None else 0]
        if (base.parent is not None or not direct.code or not base.code
                or direct.apply is False and direct.parent is None):
            return None
        # OOXML may explicitly apply a cell format, defer to the style XF,
        # or omit the flag. Even an overridden declaration is a veto here.
        active = direct.code if direct.apply is True else None
        if direct.apply is False and base.apply is not False:
            active = base.code
        return (active, frozenset((direct.code, base.code)))

    def matches(self, index, dimension, book):
        if not 0 <= index < len(self.cells) or self.declarations(index) is None:
            return False
        # Reading style_id can add a new style. Compare the already-loaded arrays instead.
        if dimension is None or dimension._style is None:
            return index == 0 and not any(book._cell_styles[0]) and self.cells[0].code == "General"
        return (tuple(dimension._style) == tuple(book._cell_styles[index])
                and dimension.number_format == self.cells[index].code)


@dataclass(frozen=True, repr=False)
class _Reading:
    fact: tuple
    literal: str
    explicit: bool
    formats: frozenset
    gate: str

    def __repr__(self):
        # Keep both the source fields and variable memory addresses out of diagnostics.
        return "<_Reading redacted>"


def _literal(node, shared, cell, cached, expected):
    """Only unedited ASCII digits in one literal text node or in the numeric XML value."""
    if (node.find(MAIN+"f") is not None or any(k in node.attrib for k in ("cm", "vm"))
            or cell.value != cached.value or cell.data_type != cached.data_type
            or not re.fullmatch("[0-9]{1,10}", expected)):
        return None
    kind = node.get("t", "n")
    value = node.findall(MAIN+"v")
    inline = node.findall(MAIN+"is")
    if kind == "n":
        if (len(value) == 1 and not inline and value[0].text == expected and not len(value[0])
                and type(cell.value) is int and cell.data_type == "n" and str(cell.value) == expected):
            return expected
        return None
    if kind == "s" and len(value) == 1 and not inline and not len(value[0]):
        origin = shared[_uint(value[0].text)]
    elif kind == "inlineStr" and not value and len(inline) == 1:
        origin = inline[0]
    else:
        return None
    if (len(origin) == 1 and origin[0].tag == MAIN+"t" and not len(origin[0])
            and origin[0].text == cell.value == expected and cell.data_type == "s"):
        return expected


def _dimensions(root, row, cell, sheets):
    """Find every column range covering the target, including grouped column dimensions."""
    address, col = cell.coordinate, cell.column
    flags = root.find(MAIN+"sheetFormatPr")
    if flags is not None and _bool(flags.get("zeroHeight")):
        return "visibility_review", []
    sizes = [row.get("ht", "1")]
    if flags is not None:
        sizes.extend(flags.get(k, "1") for k in ("defaultRowHeight", "defaultColWidth"))
    if (_bool(row.get("hidden")) or not all(0 < float(size) < math.inf for size in sizes)
            or any(_bool(v.get("showZeros")) is False and cell.value == 0
                   for v in root.findall(MAIN+"sheetViews/"+MAIN+"sheetView"))):
        return "visibility_review", []
    for rule in root.findall(".//{*}conditionalFormatting"):
        area = rule.get("sqref") or rule.findtext(".//{*}sqref")
        if not area or address in MultiCellRange(area):
            return "visibility_review", []
    if any(address in MultiCellRange(table.ref) for table in sheets[0].tables.values()):
        return "visibility_review", []
    scopes = []
    active = _bool(row.get("customFormat"))
    if active and "s" not in row.attrib:
        return "hierarchy_review", []
    peer_rows = [s.row_dimensions.get(cell.row) for s in sheets]
    if "s" in row.attrib:
        scopes.append((_uint(row.get("s")), peer_rows, active is not False))
    elif any(r is not None and r.has_style for r in peer_rows):
        return "hierarchy_review", []

    columns = []
    for node in root.findall(MAIN+"cols/"+MAIN+"col"):
        left, right = _uint(node.get("min")), _uint(node.get("max"))
        _require(1 <= left <= right <= 16384)
        if left <= col <= right:
            columns.append((node, left, right))
    if len(columns) > 1:
        return "hierarchy_review", []
    if columns:
        node, left, right = columns[0]
        width = float(node.get("width", "1"))
        if _bool(node.get("hidden")) or not math.isfinite(width) or width <= 0:
            return "visibility_review", []
        peers = []
        for sheet in sheets:
            found = [dim for dim in sheet.column_dimensions.values()
                     if dim.min == left and dim.max == right]
            if len(found) != 1:
                return "hierarchy_review", []
            peers.append(found[0])
        if "style" in node.attrib:
            scopes.append((_uint(node.get("style")), peers, True))
        elif any(p.has_style for p in peers):
            return "hierarchy_review", []
    return "", scopes


def _inspect(styles, sheets, root, row, field, shared, record, fact):
    node, = row.findall(MAIN+"c[@r='"+field+"']")
    cells = [sheet[field] for sheet in sheets]
    explicit = "s" in node.attrib

    def stop(reason):
        return _Reading(fact, "", explicit, frozenset(), reason)

    literal = _literal(node, shared, *cells, record["identifier_field_raw"])
    if (not literal or fact[0] not in {"short_number", "short_text"}
            or fact[3] != (node.get("t", "n"), cells[0].number_format, literal, None)):
        return stop("literal_review")
    if (fact[2] not in {"ordinary", "inherited_style"}
            or any(prior._visibility(sheet, field) != fact[2] for sheet in sheets)):
        return stop("visibility_review")
    gate, scopes = _dimensions(root, row, cells[0], sheets)
    if gate:
        return stop(gate)
    index = _uint(node.get("s", "0"))
    scopes.append((index, cells, True))
    formats, possible = set(), set()
    for i, peers, enabled in scopes:
        if not all(styles.matches(i, peer, sheet.parent) for peer, sheet in zip(peers, sheets, strict=True)):
            return stop("hierarchy_review")
        active, alternatives = styles.declarations(i)
        formats.update(alternatives)
        if enabled:
            possible.update((active,) if active is not None else alternatives)
    # Index zero is also a fallback. Never decide a conflict by a preference
    # between row and column defaults, or by selecting the most useful mask.
    default = styles.declarations(0)
    if not default:
        return stop("hierarchy_review")
    formats.update(default[1])
    # A fully quoted constant belongs to the format, not to the underlying
    # identifier. Never extract it, concatenate fragments or evaluate sections.
    if any(re.fullmatch(r'"[0-9]{11}"', code) for code in formats):
        return stop("literal_format_review")
    if MASK in formats:
        return stop("mask_review" if MASK in possible else "hierarchy_review")
    if fact[1] in {"format_disagreement", "format_disabled"}:
        return stop("hierarchy_review")
    if not formats <= PLAIN:
        return stop("format_review")
    return _Reading(fact, literal, explicit, frozenset(formats), "")


def _repeat(readings):
    """Distinguish literal, storage and metadata differences privately. No small breakdown."""
    if len({r.fact[3][2] for r in readings}) > 1:
        return "value"
    if len({r.fact[0] for r in readings}) > 1:
        return "storage"
    if len({r.fact[3][0] for r in readings}) > 1:
        return "encoding"
    if len({(r.fact[1], r.fact[3][1]) for r in readings}) > 1:
        return "format"
    if len({r.fact[2] for r in readings}) > 1:
        return "dimension"
    return "same"


def _judge(readings):
    """One result per prior observation. An occurrence cannot supply another one's digits."""
    if (_repeat(readings) == "value"
            or len({r.literal for r in readings if not r.gate}) > 1):
        return "literal_review"
    for gate in OUTCOMES[4:]:
        if any(r.gate == gate for r in readings):
            return gate
    _require(all(not r.gate and r.literal and r.formats and r.formats <= PLAIN for r in readings))
    if _repeat(readings) == "storage":
        return "mixed_storage_plain"
    if readings[0].fact[0] == "short_text":
        return "literal_text_plain"
    return "numeric_cell_plain" if all(r.explicit for r in readings) else "numeric_default_plain"


def _workbook(source, archive, book, cache, physical):
    """Use the verified physical coordinates in the two already open views of each original."""
    pin = prior.PINS[source]
    styles = _Styles(archive)
    paths = prior._paths(archive, book.sheetnames)
    shared = (_part(archive, "xl/sharedStrings.xml").findall(MAIN+"si")
              if "xl/sharedStrings.xml" in archive.namelist() else [])
    by_record, seen = defaultdict(list), set()
    for i in sorted({i for i, _ in physical}):
        sheets = book.worksheets[i-1], cache.worksheets[i-1]
        root = _part(archive, paths[i-1])
        _require(root.tag == MAIN+"worksheet")
        for row in root.findall(MAIN+"sheetData/"+MAIN+"row"):
            n = _uint(row.get("r"))
            if (i, n) not in physical:
                continue
            _require((i, n) not in seen)
            seen.add((i, n))
            record, fact = physical[i, n]
            reading = _inspect(styles, sheets, root, row, pin.field+str(n), shared, record, fact)
            by_record[record["record_locator"]].append(reading)
    _require(seen == physical.keys())
    original = prior._summarize({k: [r.fact for r in group] for k, group in by_record.items()}, pin.short)
    outcomes = Counter()
    for group in by_record.values():
        first = group[0].fact
        if len({r.fact for r in group}) != 1:
            _require(_repeat(group) != "same")
            reason = "repeat_disagreement"
        else:
            reason = prior._outcome(*first[:3])
        _require(reason in BASE)
        decision = _judge(group)
        if reason in {"inherited_style", "repeat_disagreement"}:
            outcomes[decision] += 1
        else:
            # Previously ordinary observations are controls, not additional recoveries.
            _require(reason == "short_text" and decision == "literal_text_plain"
                     or reason == "plain_short_number" and decision in OUTCOMES[:2])
    return original, outcomes


def _safe(visible):
    """Test every union and its complement against the published XLSX margins."""
    totals = {0}
    for v in visible:
        totals |= {s+v for s in totals}
    totals |= {TOTAL-s for s in totals}
    old = (0, 2, 4, 6, 8, 14, 16, 18, 24, 28, 31, 39, 41, 111, TOTAL)
    return not any(0 < abs(n-s) < 10 for s in totals if s not in (0, TOTAL) for n in old)


def _redact(counts, labels):
    positive = tuple(k for k in labels if counts[k])
    for n in reversed(range(len(positive)+1)):
        if len(positive)-n == 1:
            continue
        choices = [keys for keys in combinations(positive, n) if _safe(counts[k] for k in keys)]
        if choices:
            keep = max(choices, key=lambda keys: sum(counts[k] for k in keys))
            return {k: counts[k] if k in keep or not counts[k] else None for k in labels}
    return dict.fromkeys(labels)


COARSE = ("no_padding_instruction", "presentation_review")


def _summary(counts):
    _require(counts.total() == TOTAL and counts.keys() <= set(OUTCOMES)
             and all(type(n) is int and n >= 0 for n in counts.values())
             and counts["mixed_storage_plain"] <= BASE["repeat_disagreement"]
             and counts["literal_text_plain"] <= 31 - BASE["short_text"])
    detail = _redact(counts, OUTCOMES)
    # Use one coarser partition when the finer split would reveal small differences.
    # Never release the two tables alongside each other.
    if any(v is None for v in detail.values()):
        plain = sum(counts[k] for k in OUTCOMES[:4])
        coarse = _redact(Counter(no_padding_instruction=plain, presentation_review=TOTAL-plain), COARSE)
        if None not in coarse.values():
            return dict(EXPECTED, partition="format", outcomes=coarse)
    return dict(EXPECTED, partition="storage", outcomes=detail)


def complete(result):
    if (type(result) is not dict or set(result) != EXPECTED.keys() | {"outcomes", "partition"}
            or any(type(result[k]) is not type(v) or result[k] != v for k, v in EXPECTED.items())
            or result["partition"] not in ("format", "storage")):
        return False
    table = result["outcomes"]
    keys = COARSE if result["partition"] == "format" else OUTCOMES
    if type(table) is not dict or set(table) != set(keys):
        return False
    if keys == OUTCOMES and (table["mixed_storage_plain"] not in (0, None)
                            or table["literal_text_plain"] not in (0, None)):
        # At most 25 literal-text observations and two mixed repetitions are
        # possible. Neither is separately releasable against previous margins.
        return False
    values = [n for n in table.values() if n is not None]
    if any(type(n) is not int or n < 0 or n > TOTAL for n in values):
        return False
    hidden, rest = len(keys)-len(values), TOTAL-sum(values)
    return ((rest == 0 if not hidden else keys == OUTCOMES and hidden >= 2 and rest >= 10)
            and _safe(values))


def review(store, current, *, path):
    """Return the unchanged #1028 report and one independently gated aggregate."""
    collected = {}

    def observe(source, archive, book, cache, physical):
        try:
            _require(source not in collected)
            collected[source] = _workbook(source, archive, book, cache, physical)
        except (Exception, SystemExit):
            # A failure here must not change the pre-existing display result.
            collected[source] = None

    report = prior.review(store, current, path=path, observe=observe)
    stage = "baseline"
    try:
        _require(prior._digest(report) == PROFILE)
        stage = "hierarchy"
        _require(collected.keys() == prior.PINS.keys() == report["series"].keys())
        observed, outcomes = Counter(), Counter()
        for source, (original, measured) in collected.items():
            _require(all(report["series"][source][k] == v for k, v in original.items()))
            observed.update(original["outcomes"])
            outcomes.update(measured)
        stage = "balance"
        _require(observed == BASE)
        result = _summary(outcomes)
        _require(complete(result))
    except (Exception, SystemExit):
        result = dict(FIXED, status="held_"+stage)
    return report, result
