"""Private follow-up to 162200227218. No repair, candidate name or recorded row."""
from bisect import bisect_right
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import logging
import os
from pathlib import Path
import re
import shutil
from struct import unpack_from
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

if __name__ == "__main__" and sys.flags.isolated:
    scripts = Path(__file__).resolve().parent
    sys.path[:0] = [str(scripts.parent / "src"), str(scripts)]

import fiscal_display as excel
import fiscal_residual_names as prior
from white_list_archive.acquisition import rovigo_intake as legacy
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing import companies, source_positions
from white_list_archive.publishing.public_contract import public_record
from white_list_archive.semantic.fiscal_audit import key
from white_list_archive.semantic.fiscal_pairs import compact

WORD = "chieti-listed"
SHEET = "catania-listed"
# Configuration and *entire* replayed series, in historical order.
PINS = {
    WORD: ("e46fd4638a0c1416992454feb45aec75fb0e20a797ec954d699c8874cd1eff77",
           "716726eadd135cbcc6c6165c11d060810f7613b60826882c87eba804a2b2a21f", 759),
    SHEET: (excel.PINS[SHEET].config, excel.PINS[SHEET].records, 1864),
}
DOC = "09c9b3ae1b1f4145c2a3795738a8d80d872c9816752cedb31b34cd730d801ddd"
BASELINE = {WORD: "anchor_disagreement", SHEET: "address_clue", prior.RIMINI: "syntax_hold"}
CLOSED = dict(approvals=0, publications=0, writes=0, corrections=0, publication_approved=False)


def _require(ok):
    if not ok:
        raise ValueError("Unbound selected-name comparison")


def _config(configs, source):
    cfg, = (r for r in configs if r["source_key"] == source)
    _require(prior._digest(cfg) == PINS[source][0])
    return cfg


def _check_rows(cfg, rows):
    source = cfg["source_key"]
    _, digest, count = PINS[source]
    _require(len(rows) == count and prior._digest(rows) == digest
             and all(key(row) == key(cfg) and row["capture_sha256"] == cfg["sha256"]
                     and row["source_row_ordinal"] == i for i, row in enumerate(rows, 1)))
    target, = (r for r in rows if prior._vacant(r))
    _require(target["identifier_field_raw"] and (not target["name"] if source == WORD
             else prior._reason(target["name"]) == BASELINE[SHEET]))
    return target


def _selection(source, current, records, configs):
    item, = (r for r in current if r["source_key"] == source)
    cfg = _config(configs, source)
    _require(prior._digest(item) == prior.PINS[source][2] and item["presences"] == PINS[source][2]
             and key(cfg) == key(item) and cfg["sha256"] == item["sha256"])
    _check_rows(cfg, [r for r in records if r["source_key"] == source])
    return cfg


def _check_raw(raw, cfg):
    source = cfg["source_key"]
    _require(len(raw) == prior.PINS[source][0] and companies.digest(raw) == cfg["sha256"])
    if source == WORD:
        _require(cfg["sha256"] == DOC and raw.startswith(bytes.fromhex("d0cf11e0a1b11ae1")))
    else:
        _require(source == SHEET and raw.startswith(b"PK\x03\x04"))


def _anchors(record):
    fields = record["source_fields"]

    def literal(k):
        variants = fields[k]
        _require(len(variants) <= 1)
        return variants[0] if variants else ""

    return (record["registered_office"], record["identifier_field_raw"], literal("listing_date_raw_variants"),
            literal("expiry_date_raw_variants"), record["outcome_raw"])


def _compact(values):
    return tuple(map(compact, values))


def _reference(rows, target):
    # The historical projection collapses duplicates in a single sector.
    # These are lower bounds. They are never substituted for physical counts.
    lower = Counter()
    for row in rows:
        sectors = row["source_fields"]["sections"]
        _require(sectors and len(set(sectors)) == len(sectors))
        lower[_anchors(row)] += len(sectors)
    expected = _anchors(target)
    _require(lower.total() == 1333 and len(lower) == 752 and len(set(map(_compact, lower))) == 738
             and sum(compact(_anchors(r)[1]) == compact(expected[1]) for r in rows) == 1)
    return lower, expected


def _native_rows(word, table, data):
    """Use MS-DOC cell marks and PAPX terminators. Never collect column one."""
    _require(legacy._word(word, 0) == 0xa5ec and legacy._word(word, 2) >= 0xc1
             and not legacy._word(word, 10) & 0x8100)
    offset = 34 + 2 * legacy._word(word, 32)
    count = legacy._long(word, offset + 14)
    index = offset + 2 + 4 * legacy._word(word, offset)
    _require(legacy._word(word, index) >= 34)
    runs = legacy._paragraphs(word, table, *unpack_from("<II", word, index + 2 + 13*8))
    starts = [run[0] for run in runs]
    clx = unpack_from("<II", word, index + 2 + 33*8)
    anchors, fragment = [], []
    column, marks, n = 0, 0, 0
    boundary = True
    for start, stride, piece in legacy._pieces(word, table, *clx, count):
        for i, char in enumerate(piece):
            if char != "\x07":
                if column == 0:
                    boundary |= char == "\r"
                else:
                    _require(column <= 5 and len(fragment) < 20_000)
                    fragment.append(char)
                continue
            marks += 1
            fc = start + i * stride
            run = bisect_right(starts, fc) - 1
            _require(0 <= run and fc < runs[run][1] and marks <= 20_000)
            if legacy._row_flag(runs[run][2], data):
                _require(column == 6 and not fragment and len(anchors) == 5)
                yield boundary, tuple(anchors)
                n += 1
                anchors, column, boundary = [], 0, False
            else:
                _require(column < 6)
                if column:
                    anchors.append(_clean("".join(fragment)))
                    fragment = []
                column += 1
    _require(not column and not fragment and marks == 7*n and n)


def _native(raw):
    from xlrd.compdoc import CompDoc

    # Larger than the generic reader cap. This exception is local to these
    # exact September bytes. The December candidate has different geometry.
    _require(len(raw) == 2_552_320 and companies.digest(raw) == DOC)
    doc = CompDoc(raw, logfile=StringIO())
    word = doc.get_named_stream("WordDocument")
    table = doc.get_named_stream("1Table" if legacy._word(word, 10) & 0x200 else "0Table")
    return _native_rows(word, table, doc.get_named_stream("Data") or b"")


def _writer_cell_text(cell):
    """Read visible run text in order; run boundaries are not spaces.

    Explicit line/tab and paragraph boundaries remain separators. Unsupported
    run content is a layout hold, never silently dropped or reconstructed.
    """
    paragraphs = cell.findall("{*}p")
    if len(paragraphs) != len(cell.findall(".//{*}p")) or not paragraphs:
        return None
    parts, seen = [], 0
    for paragraph in paragraphs:
        runs = paragraph.findall(".//{*}r")
        if any(run.findall(".//{*}r") for run in runs):
            return None
        text = []
        for run in runs:
            for node in run:
                tag = node.tag.rsplit("}", 1)[-1]
                if tag == "rPr":
                    continue
                if tag == "t":
                    if len(node):
                        return None
                    text.append(node.text or "")
                    seen += 1
                elif tag in {"tab", "cr", "br"}:
                    if tag == "br" and any(
                        k.rsplit("}", 1)[-1] == "type" and v != "textWrapping"
                        for k, v in node.attrib.items()
                    ):
                        return None
                    text.append(" ")
                else:
                    return None
        parts.append("".join(text))
    if seen != len(cell.findall(".//{*}t")):
        return None
    return _clean(" ".join(parts))


def _writer_anchors(root):
    # Reject uncertain geometry before visiting text. Do not query column one,
    # even on a well formed row. Keep table breaks for local header checks.
    forbidden = ("gridSpan", "vMerge", "hMerge", "gridBefore", "gridAfter", "vanish", "webHidden",
                 "del", "delText", "ins", "moveFrom", "moveTo", "instrText", "fldSimple", "fldChar",
                 "drawing", "object", "altChunk")
    tables = root.findall(".//{*}tbl")
    _require(tables and not any(t.findall(".//{*}tbl") for t in tables))
    for table in tables:
        grid = table.findall("{*}tblGrid/{*}gridCol")
        if grid and len(grid) != 6:
            yield True, None
            continue
        boundary = True
        for row in table.findall("{*}tr"):
            cells = row.findall("{*}tc")
            if len(cells) != 6 or any(row.find(".//{*}" + tag) is not None for tag in forbidden):
                yield True, None
                boundary = True
                continue
            anchors = tuple(_writer_cell_text(c) for c in cells[1:])
            if any(value is None for value in anchors):
                yield True, None
                boundary = True
                continue
            yield boundary, anchors
            boundary = False


def _writer(path):
    # Same disposable profile and conversion as #1019. The original helper
    # extracts names before checking merged cells, so use a narrower XML walk.
    from depth_siena import _SECURITY

    binary = shutil.which("libreoffice") or shutil.which("soffice")
    _require(binary)
    with TemporaryDirectory() as root:
        base = Path(root)
        profile = base / "profile"
        (profile / "user").mkdir(parents=True)
        (profile / "user/registrymodifications.xcu").write_text(_SECURITY, encoding="utf-8")
        subprocess.run(
            [binary, "-env:UserInstallation=" + profile.as_uri(), "--headless", "--norestore",
             "--nologo", "--nodefault", "--nofirststartwizard", "--convert-to", "docx:Office Open XML Text",
             "--outdir", root, str(path)], cwd=root, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=True,
            env={"HOME": root, "PATH": "/usr/bin:/bin", "TMPDIR": root, "LANG": "C.UTF-8",
                 "SAL_USE_VCLPLUGIN": "svp"})
        target = base / (path.stem + ".docx")
        _require(not target.is_symlink() and target.is_file() and 0 < target.stat().st_size <= 4_000_000)
        with ZipFile(target) as archive:
            document = prior._xml(archive, "word/document.xml")
    return _writer_anchors(document)


def _header(fields):
    office, code, listed, expiry, _ = [re.sub(r"[^a-z]", "", s.casefold()) for s in fields]
    return (office.startswith("sede") and ("partitaiva" in code or "piva" in code or "codicefiscale" in code)
            and "iscrizione" in listed and "scadenz" in expiry)


def _census(physical, lower, expected):
    counts, matches = Counter(), []
    labelled, context, blocked = False, True, False
    for boundary, fields in physical:
        if boundary:
            labelled = False
        if fields is None:
            blocked = True
            labelled = False
            continue
        if not any(fields):
            labelled = False
            continue
        if _header(fields):
            labelled = True
            continue
        if not fields[1] or any("\ufffd" in s for s in fields):
            blocked = True
            labelled = False
            continue
        counts[fields] += 1
        if compact(fields[1]) == compact(expected[1]):
            matches.append(fields)
            context &= labelled
    coverage = "incomplete"
    if blocked:
        coverage = "layout_review"
    elif counts.total() == 1352:
        if counts.keys() == lower.keys() and lower <= counts:
            coverage = "literal_cover"
        else:
            def folded(counter):
                out = Counter()
                for k, n in counter.items():
                    out[_compact(k)] += n
                return out
            got, base = folded(counts), folded(lower)
            coverage = "compacted_only" if got.keys() == base.keys() and base <= got else "other_fields"
    if not matches:
        relation = "no_key"
    elif not context:
        relation = "header_review"
    elif any(row[1] != expected[1] for row in matches):
        relation = "key_variant"
    elif len(matches) < lower[expected]:
        relation = "below_minimum"
    elif all(row == expected for row in matches):
        relation = "literal"
    elif all(_compact(row) == _compact(expected) for row in matches):
        relation = "compacted_only"
    else:
        relation = "other_fields"
    return dict(coverage=coverage, anchors=relation,
                header="local" if matches and context else "review"), matches


def _chieti(raw, path, rows, target):
    lower, expected = _reference(rows, target)

    def read(reader, source):
        try:
            return _census(reader(source), lower, expected)
        except (Exception, SystemExit):
            return "reader_hold", []

    first, a = read(_native, raw)
    second, b = read(_writer, path)
    if not a or not b or any(d["coverage"] == "layout_review" or d["header"] != "local" for d in (first, second)):
        relation = "review"
    elif len(a) != len(b):
        relation = "multiplicity"
    elif a == b:
        relation = "literal"
    elif list(map(_compact, a)) == list(map(_compact, b)):
        relation = "compacted_only"
    else:
        relation = "other_fields"
    return dict(native=first, writer=second, comparison=relation)


def _excel_cells(sheet, n, styles):
    from openpyxl.utils.cell import range_boundaries

    def flag(node, attr="hidden"):
        return node.get(attr, "0").lower() not in ("0", "false", "off")

    def hits(ref):
        left, top, right, bottom = range_boundaries(ref)
        return any((left or 1) <= c <= (right or 16_384) and (top or 1) <= r <= (bottom or 1_048_576)
                   for c in (1, 5) for r in (2, n))

    if (any(flag(v, "zeroHeight") for v in sheet.findall("{*}sheetFormatPr"))
            or any((flag(c) or float(c.get("width", "1")) <= 0) and
                   any(int(c.get("min")) <= j <= int(c.get("max")) for j in (1, 5))
                   for c in sheet.findall("{*}cols/{*}col"))
            or any(hits(v.get("ref")) for v in sheet.findall("{*}mergeCells/{*}mergeCell"))
            or any(hits(v.get("ref")) for v in sheet.findall("{*}hyperlinks/{*}hyperlink"))
            or any(hits(ref) for v in sheet.findall("{*}conditionalFormatting") for ref in v.get("sqref").split())):
        return None
    data, = sheet.findall("{*}sheetData")
    selected = []
    for i in (2, n):
        row, = (r for r in data.findall("{*}row") if r.get("r") == str(i))
        if flag(row) or float(row.get("ht", "1")) <= 0:
            return None
        for col in ("A", "E"):
            value, = (v for v in row.findall("{*}c") if v.get("r") == f"{col}{i}")
            idx = int(value.get("s", "0"))
            _require(0 <= idx < len(styles))
            if value.find("{*}f") is not None or styles[idx][0] == ";;;":
                return None
            selected.append(value)
    return selected


def _catania(raw, target):
    from white_list_archive.parsers.catania_openxml_november import _HEADERS

    n = target["source_row_ordinal"] + 2
    _require(3 <= n <= 1866)
    with ZipFile(BytesIO(raw)) as archive:
        names = archive.namelist()
        _require(len(set(names)) == len(names) <= 500 and sum(i.file_size for i in archive.infolist()) < 40_000_000)
        path, = excel._paths(archive, ["Foglio1"])
        _require(path == "xl/worksheets/sheet1.xml")
        book = excel._xml(archive, "xl/workbook.xml")
        label, = book.findall("{*}sheets/{*}sheet")
        sheet = excel._xml(archive, path)
        nodes = _excel_cells(sheet, n, excel._styles(archive))
        if nodes is None or label.get("state", "visible") != "visible":
            return "layout_review"
        shared = (excel._xml(archive, "xl/sharedStrings.xml").findall("{*}si")
                  if "xl/sharedStrings.xml" in names else [])
    heading, fiscal, name, anchor = nodes
    if (any(c.get("t") not in {"inlineStr", "s"} for c in nodes[:3])
            or anchor.get("t", "n") not in {"inlineStr", "s", "n"}):
        return "type_review"
    for column, cell in ((0, heading), (4, fiscal)):
        _require(_clean(excel._value(cell, shared)) == _HEADERS["listed"][column])
    # Names are never consulted to find a row. Check the original locator,
    # typed headings and full fiscal anchor before inspecting cell A.
    if _clean(excel._value(anchor, shared)) != target["identifier_field_raw"]:
        return "anchor_review"
    raw_name = excel._value(name, shared)
    if _clean(raw_name) != target["name"] or prior._reason(raw_name) != BASELINE[SHEET]:
        return "literal_disagreement"
    item = shared[int(name.findtext("{*}v"))] if name.get("t") == "s" else name.find("{*}is")
    if any(ord(c) < 32 for c in raw_name) or re.search(r"_x[0-9a-f]{4}_", raw_name, re.I):
        return "control_or_break"
    if item.findall("{*}r"):
        return "rich_text"
    if raw_name != target["name"]:
        return "spacing_only"
    return "continuous_text"


def _syntax(value):
    # Only the existing supplement. Never split the value, propose a
    # replacement character, normalise punctuation or validate a name.
    _require(prior._reason(value) == BASELINE[prior.RIMINI])
    if not value.isprintable():
        return "nonprintable"
    if not 2 <= len(value) <= 300:
        return "length"
    if not source_positions.NAME.fullmatch(value):
        return "character_class"
    if not re.search("[A-Z]", companies._fold(value)):
        return "alphabet"
    return "other_syntax"


def _rimini(current, supplement):
    from documentary_fiscal import scope

    item = scope("rimini", current)
    _require(prior._digest(item) == prior.PINS[prior.RIMINI][2])
    selected = [r for r in supplement if r["source_key"] == prior.RIMINI]
    targets = prior._documentary_targets(item, selected)
    (value, _), = targets.values()
    return _syntax(value)


def _review(source, raw):
    from white_list_archive.publishing import public_national_registry as registry

    configs = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    cfg = _config(configs, source)
    _check_raw(raw, cfg)
    with TemporaryDirectory() as root:
        path = Path(root) / ("source.doc" if source == WORD else "source.xlsx")
        path.write_bytes(raw)
        batch = registry._parse_source(path, cfg)
        registry._validate_batch(cfg, batch)
        rows = [public_record(r) for r in batch.records]
        target = _check_rows(cfg, rows)
        if source == WORD:
            _require(batch.diagnostics["sector_rows"] == 1352)
            return _chieti(raw, path, rows, target)
        return _catania(raw, target)


SYNTAX = {"nonprintable", "length", "character_class", "alphabet", "other_syntax"}
SHEET_RESULTS = {"layout_review", "type_review", "anchor_review", "literal_disagreement",
                 "control_or_break", "rich_text", "spacing_only", "continuous_text"}
STATES = {
    "coverage": {"literal_cover", "compacted_only", "other_fields", "layout_review", "incomplete"},
    "anchors": {"no_key", "header_review", "key_variant", "below_minimum", "literal", "compacted_only", "other_fields"},
    "header": {"local", "review"},
}


def _validate(source, data):
    if source == SHEET:
        _require(type(data) is str and data in SHEET_RESULTS)
    else:
        _require(source == WORD and type(data) is dict and set(data) == {"native", "writer", "comparison"}
                 and data["comparison"] in {"review", "multiplicity", "literal", "compacted_only", "other_fields"})
        for reader in ("native", "writer"):
            row = data[reader]
            if row == "reader_hold":
                _require(data["comparison"] == "review")
                continue
            _require(type(row) is dict and row.keys() == STATES.keys()
                     and all(type(row[k]) is str and row[k] in states for k, states in STATES.items()))
    return data


def _child(source):
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (4 * 1024**3,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (150, 150))
    resource.setrlimit(resource.RLIMIT_FSIZE, (50_000_000, 50_000_000))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    logging.disable(logging.CRITICAL)
    raw = sys.stdin.buffer.read(prior.PINS[source][0] + 1)
    with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
        report = _validate(source, _review(source, raw))
    print(json.dumps(report, sort_keys=True))


def _compare(raw, cfg):
    _check_raw(raw, cfg)
    source = cfg["source_key"]
    child = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--read", source],
                           input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}, timeout=195, check=True)
    _require(len(child.stdout) <= 1024)
    return _validate(source, json.loads(child.stdout))


def _checked(report, *, partial=False):
    """Report only closed outcomes, including separate, incomplete reader results."""
    try:
        if (report.keys() != {*CLOSED, "originals", "supplement"}
                or any(type(report[k]) is not type(v) or report[k] != v for k, v in CLOSED.items())):
            return False
        originals, extra = report["originals"], report["supplement"]
        if (originals.keys() != PINS.keys() or extra.keys() != {"syntax", "name_validated", "original_reads"}
                or extra["syntax"] not in (SYNTAX | ({"unverified"} if partial else set()))
                or extra["name_validated"] is not False
                or type(extra["original_reads"]) is not int or extra["original_reads"] != 0):
            return False
        for source in PINS:
            if partial and originals[source] in ("selection_hold", "original_hold", "reader_hold"):
                continue
            _validate(source, originals[source])
        return partial or "reader_hold" not in originals[WORD].values()
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def complete(report):
    """True only for a complete measurement, including substantive holds."""
    return _checked(report)


def for_log(report):
    _require(_checked(report, partial=True))
    return report


def run(store, path, current, supplement):
    """Called only by protected-pairs. The two originals and supplement fail separately."""
    originals, syntax = {}, "unverified"
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            try:
                records, configs = prior._registry(path)
            except (Exception, SystemExit):
                records, configs = [], []
            for source in PINS:
                stage = "selection_hold"
                try:
                    cfg = _selection(source, current, records, configs)
                    stage = "original_hold"
                    raw = store.read_digest_verified(cfg["sha256"])
                    _check_raw(raw, cfg)
                    stage = "reader_hold"
                    originals[source] = _validate(source, _compare(raw, cfg))
                except (Exception, SystemExit):
                    originals[source] = stage
            try:
                code = _rimini(current, supplement)
                _require(type(code) is str and code in SYNTAX)
                syntax = code
            except (Exception, SystemExit):
                pass
    finally:
        logging.disable(previous)
    return dict(CLOSED, originals=originals,
                supplement=dict(syntax=syntax, name_validated=False, original_reads=0))


if __name__ == "__main__":
    if not sys.flags.isolated or len(sys.argv) != 3 or sys.argv[1] != "--read" or sys.argv[2] not in PINS:
        raise SystemExit(1)
    try:
        _child(sys.argv[2])
    except (Exception, SystemExit):
        raise SystemExit(1) from None
