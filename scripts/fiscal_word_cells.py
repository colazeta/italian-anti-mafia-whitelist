"""Protected comparison of the six selected Word series. Never return rows or field values."""
from bisect import bisect_right
from collections import Counter
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import logging
import os
from pathlib import Path
import re
from struct import unpack_from
import subprocess
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

if __name__ == "__main__":
    # The isolated interpreter receives no inherited Python path.
    ROOT = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import fiscal_residue_map as mapping
from white_list_archive.acquisition import rovigo_intake as doc
from white_list_archive.acquisition.reuse_evidence import MIN_GROUP
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing import companies
from white_list_archive.semantic import edition_positions as positions, fiscal_audit as fiscal


MARKER = "[word-cells]"
CONFIG = "3b9fd4fc292e0a9a3aec81c571e18337915ac2553720eb4de6941ce2650e80af"
# Number of physical members (including the non-fiscal continuation) and
# SHA-256 of each entire ordered public projection. No private field hashes.
PINS = {
    "chieti-listed": (1352, "716726eadd135cbcc6c6165c11d060810f7613b60826882c87eba804a2b2a21f"),
    "chieti-applicants": (177, "40f6b51350eae32bcc5b5b12a1330d3646f95369ab8c50c027cc268b89bf1083"),
    "pescara-listed": (1060, "0b2f0849f3a51dabfe06f71667db412f11ba4cf07f3aee099ba7b291fbee35df"),
    "pescara-applicants": (36, "a6da21a7af460788aaf7c37428b33254d28edf1789b6f5ab9be7fa90eb1f5ea4"),
    "bolzano-bozen-listed": (1706, "fb3d926fd252d5646e4779d63db410496f290f6919e3b4ef607d7169ce6a01e1"),
    "bolzano-bozen-applicants": (351, "4a0ea9ef836deb6dd7343792e3b36f7756299dbdc938ffd54b90253a93e0cb40"),
}
SIZES = {"chieti-listed": 2552320, "pescara-listed": 1967616, "pescara-applicants": 350720}
MAX_BYTES = 4 * 1024 * 1024
PRIOR = dict(short_digits=36, long_digits=12, split_review=13, other_format=37)
FIXED = dict(prior_job=162264947051, series=6, rows=2800, members=4682, unresolved=98,
             corrections=0, writes=0, approvals=0, publication_approved=False)
OUTCOMES = ("same_text", "run_spacing", "layout_review", "anchor_review",
            "reader_disagreement", "repeat_disagreement")
HOLDS = ("archive_review", "projection_review", "native_review", "worker_review")
WIRE = tuple((cause, outcome) for cause in PRIOR for outcome in OUTCOMES)


def _require(ok):
    if not ok:
        raise ValueError("Unverified Word comparison")


def _sources():
    data = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())
    configs = sorted((s for s in data["sources"] if s["source_key"] in PINS), key=lambda s: s["source_key"])
    _require(mapping._digest(configs) == CONFIG and len(configs) == len(PINS) == FIXED["series"]
             and len({cfg["sha256"] for cfg in configs}) == len(configs)
             and sum(cfg["expected_source_rows"] for cfg in configs) == FIXED["rows"]
             and sum(n for n, _ in PINS.values()) == FIXED["members"])
    return configs


def _targets(cfg, rows):
    source = cfg["source_key"]
    _require(len(rows) == cfg["expected_source_rows"] and mapping._digest(rows) == PINS[source][1])
    targets = {}
    for i, row in enumerate(rows):
        _require(fiscal.key(row) == fiscal.key(cfg) and row["capture_sha256"] == cfg["sha256"]
                 and row["source_row_ordinal"] == i + 1)
        if fiscal.measure([row])["unresolved"]:
            cause = mapping._cause(row)
            _require(mapping._previous(row) is None and cause in PRIOR and not row["identifiers"])
            targets[i] = cause
    return targets


def _population(current, groups, report):
    _require(mapping.complete(report) and report["remaining"]["word"] == dict(PRIOR, pooled=0))
    families = mapping._families(current)
    selected = {fiscal.key(s): s for s in current}
    _require(groups.keys() == selected.keys())
    result = []
    counts = Counter()
    for cfg in _sources():
        key = fiscal.key(cfg)
        _require(key in selected and families[key[2]] == "word"
                 and selected[key]["sha256"] == cfg["sha256"]
                 and selected[key]["presences"] == cfg["expected_source_rows"])
        subset = Counter(_targets(cfg, groups[key]).values())
        counts.update(subset)
        result.append((cfg, subset))
    _require(counts == PRIOR and counts.total() == mapping.REMAINING["word"] == FIXED["unresolved"])
    return result


def _bytes(cfg, raw):
    source = cfg["source_key"]
    signature = b"PK\x03\x04" if cfg["authority_key"] == "bolzano-bozen" else bytes.fromhex("d0cf11e0a1b11ae1")
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES and source in PINS
             and raw.startswith(signature) and len(raw) == SIZES.get(source, len(raw))
             and companies.digest(raw) == cfg["sha256"])


@contextmanager
def _memory_path(raw):
    """The reviewed parsers and antiword need a path. No persistent copy or named temporary file."""
    fd = os.memfd_create("word", os.MFD_CLOEXEC)
    with os.fdopen(fd, "wb") as stream:
        _require(stream.write(raw) == len(raw))
        stream.flush()
        yield Path(f"/proc/{os.getpid()}/fd/{fd}")


def _projection(path, cfg):
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.publishing.public_contract import public_record

    if cfg["authority_key"] == "pescara":
        batch = registry._parse_source(path, cfg)
        listed = cfg["population_scope"] == "listed"
        coordinates = []
        for i, row in enumerate(batch.records, 1):
            fields = row["source_fields"]
            if listed:
                coordinates.append(fields["physical_locators"])
            else:
                _require(fields["physical_locator"] == f"logical-row:{i}")
                coordinates.append([fields["physical_locator"]])
    else:
        _require(positions.reviewed(cfg))
        batch, coordinates = positions._evidence(path, cfg)
        if cfg["authority_key"] == "bolzano-bozen":
            batch = registry._adapt_bolzano_public_fields(batch, cfg["parser"])
        batch = registry._apply_parser_lineage(batch, cfg["parser"], "1")
    registry._validate_batch(cfg, batch)
    rows = [public_record(r) for r in batch.records]
    targets = _targets(cfg, rows)
    _require(len(coordinates) == len(rows) and all(coordinates))
    members = [(pos, i) for i, locations in enumerate(coordinates) for pos in locations]
    _require(len(members) == len({p for p, _ in members}) ==
             PINS[cfg["source_key"]][0] - int(cfg["source_key"] == "pescara-applicants"))
    return rows, targets, dict(members)


def _expected(row):
    """Replay the exact historical physical fields needed for independent row anchors."""
    fields = row["source_fields"]
    cells = [row["name"], row["registered_office"]]
    if row["source_key"] != "chieti-listed":
        cells.append(row["secondary_office"])
    column = len(cells)
    cells.append(row["identifier_field_raw"])
    if row["population_scope"] == "listed":
        for key in ("listing_date_raw_variants", "expiry_date_raw_variants"):
            variants = fields[key]
            _require(len(variants) <= 1)
            cells.append(variants[0] if variants else "")
    else:
        cells.extend([fields["requested_activities_source"], *(fields["application_date_raw_variants"] or [""])])
    if row["source_key"] not in ("pescara-applicants", "bolzano-bozen-listed"):
        cells.append(row["outcome_raw"])
    return tuple(cells), column


def _comparison(row, cells, safe, *, runs=None):
    """Only original text and boundaries count. The second component stays in the child."""
    expected, column = _expected(row)
    if not safe or len(cells) != len(expected):
        return "layout_review", None
    if (not any(c.isalnum() for c in expected[0]) or not any(c.isalnum() for c in expected[1])
            or any(_clean(value) != expected[i] for i, value in enumerate(cells) if i != column)):
        return "anchor_review", None
    text, projected = cells[column], expected[column]
    if not text or re.search(r"[\x00-\x1f\x7f-\x9f\ufffd\u200b-\u200f\u202a-\u202e\ufeff]|[^\S ]", text):
        return "layout_review", None
    if runs is not None and ("".join(runs) != text or _clean(" ".join(runs)) != projected):
        return "reader_disagreement", None
    if text.strip(" ") == projected:
        return "same_text", text
    # Detect a space added by the historical join only if both readers
    # independently see a single continuous run of actual characters.
    if (runs is not None and len(runs) > 1 and all(re.fullmatch(r"[a-zA-Z0-9]+", run) for run in runs)
            and " ".join(runs) == projected):
        return "run_spacing", text
    return "reader_disagreement", None


def _properties(block, data, trail=()):
    """Bounded PAPX operands. Never search arbitrary payloads for a cell flag."""
    pos = 2
    while pos < len(block):
        opcode = doc._word(block, pos)
        pos += 2
        size = (1, 1, 2, 4, 2, 2, None, 3)[opcode >> 13]
        if opcode in (0xD608, 0xD606):
            size = doc._word(block, pos) - 1
            pos += 2
        elif size is None:
            size = block[pos]
            pos += 1
        value = doc._span(block, pos, size)
        pos += size
        # Keep the link visible as well as its validated operands. A referenced
        # sprmPFInTable cannot establish a direct paragraph boundary.
        yield opcode, value
        if opcode in (0x6645, 0x6646, 0x646B):
            offset = doc._long(value, 0)
            _require(offset not in trail and len(trail) < 4)
            nested = doc._span(data, offset + 2, doc._word(data, offset))
            yield from _properties(b"\0\0" + nested, data, (*trail, offset))


def _first_break(properties, data):
    """Classify a first-cell CR as inside, outside, or ambiguous."""
    ops = list(_properties(properties, data))
    flags = [value for op, value in ops if op == 0x2416]
    if any(op in (0x6645, 0x6646, 0x646B, 0x244B, 0x244C, 0x2417)
           or (op == 0x6649 and doc._long(value, 0) != 1) for op, value in ops):
        return None
    if not flags or flags == [b"\0"]:
        return False
    return True if flags == [b"\1"] else None


def _plain_grid(properties, data, width):
    """Require one explicit TDefTable, all TC80s and no merge or split instructions."""
    ops = list(_properties(properties, data))
    grids = [v for op, v in ops if op == 0xD608]
    if (len(grids) != 1 or any(op in (0xD606, 0x5624, 0x5625, 0xD62B) for op, _ in ops)):
        return False
    grid, = grids
    offset = 1 + 2 * (width + 1)
    if len(grid) != offset + 20 * width or grid[0] != width:
        return False
    edges = unpack_from(f"<{width + 1}h", grid, 1)
    # FirstMerged, Merged, VertMerge, VertRestart.
    return (all(a < b for a, b in zip(edges, edges[1:]))
            and all(not doc._word(grid, offset + 20 * i) & 0x63 for i in range(width)))


def _doc_rows(raw):
    """Main story only. Preserve the legacy reader's limits outside the six pinned inputs."""
    from xlrd.compdoc import CompDoc

    if len(raw) <= 1_000_000:
        word, table, data = doc._streams(raw)
    else:
        _require(len(raw) <= MAX_BYTES)
        digest = companies.digest(raw)
        cfg, = (s for s in _sources() if s["authority_key"] in ("chieti", "pescara") and s["sha256"] == digest)
        _bytes(cfg, raw)
        compound = CompDoc(raw, logfile=StringIO())
        word = compound.get_named_stream("WordDocument")
        table = compound.get_named_stream("1Table" if doc._word(word, 10) & 0x200 else "0Table")
        data = compound.get_named_stream("Data") or b""
    rows, _ = doc._read_streams(word, table, data)
    # Bind the actual PAPX grid to each row end in logical CLX order, not
    # the physical order of the file offsets. Check a paragraph before the
    # first cell too, as the generic reader removes out-of-table headings.
    index = 34 + 2 * doc._word(word, 32)
    count = doc._long(word, index + 14)
    index += 2 + 4 * doc._word(word, index)
    runs = doc._paragraphs(word, table, *unpack_from("<II", word, index + 2 + 8 * 13))
    starts = [run[0] for run in runs]
    result = []
    pieces = list(doc._pieces(word, table, *unpack_from("<II", word, index + 2 + 8 * 33), count))
    story = "".join(text for _, _, text in pieces)
    position = left = 0
    first, safe, split = True, True, False
    for start, stride, text in pieces:
        for mark in re.finditer(r"[\r\x07]", text):
            if mark[0] == "\r" and not first:
                continue
            offset = start + stride * mark.start()
            n = bisect_right(starts, offset) - 1
            _require(n >= 0 and offset < runs[n][1])
            properties = runs[n][2]
            if mark[0] == "\r":
                inside = _first_break(properties, data)
                if not inside:
                    safe = safe and inside is False and not split
                    left = position + mark.end()
                split = inside is True
            elif doc._row_flag(properties, data):
                row = rows[len(result)]
                if split:
                    # _read_streams keeps just the suffix after the last CR.
                    # Recover the complete heading only. A multiline name is
                    # still withheld, even when its suffix matches antiword.
                    label = story[left:right]
                    _require(label.rpartition("\r")[2] == row[0])
                    if safe and _clean(label).casefold().startswith("ragione sociale"):
                        row = (label, *row[1:])
                    else:
                        safe = False
                result.append((row, safe and _plain_grid(properties, data, len(row))))
                first, safe, split = True, True, False
                left = position + mark.end()
            elif first:
                right = position + mark.start()
                first = False
        position += len(text)
    _require(len(result) == len(rows) and first)
    return result


def _header(cells, column):
    label = _clean(cells[column]).casefold()
    return (_clean(cells[0]).casefold().startswith("ragione sociale")
            and "sede legale" in _clean(cells[1]).casefold()
            and ("codice fiscale" in label or "partita iva" in label))


def _doc_checks(cfg, physical, rows, members):
    """Use the verified DOC table, BEL or paragraph locators and independent native anchors."""
    source = cfg["source_key"]
    patterns = {
        "chieti-listed": r"t(\d+):r(\d+)", "chieti-applicants": r"para(\d+):bel(\d+)",
        "pescara-listed": r"p(\d+):t(\d+):r(\d+)", "pescara-applicants": r"logical-row:(\d+)",
    }
    locations = [(tuple(map(int, re.fullmatch(patterns[source], pos).groups())), i)
                 for pos, i in members.items()]
    _require(len(locations) == len({p for p, _ in locations}))
    expected, column = _expected(rows[0])
    records = []
    header = None
    for cells, safe in physical:
        if not any(map(_clean, cells)):
            continue
        _require(len(cells) == len(expected))
        if _clean(cells[0]).casefold().startswith("ragione sociale"):
            header = safe and _header(cells, column)
            continue
        _require(header is not None)
        records.append((cells, header and safe))
    _require(len(records) == PINS[source][0])
    if source == "pescara-applicants":
        from white_list_archive.parsers.pescara_legacy_doc import _REVIEWED_APPLICANT_CONTINUATION_ORDINAL

        n = _REVIEWED_APPLICANT_CONTINUATION_ORDINAL - 1
        more, _ = records.pop(n)
        owner, _ = records[n - 1]
        _require(tuple(map(_clean, more[:4])) == ("", "", "//", "") and all(map(_clean, more[4:]))
                 and not any(map(_clean, owner[4:])))
        # Neither the continuation nor the preceding incomplete line can
        # supply a fiscal confirmation. Only the original parser can join them.
        records[n - 1] = (owner, False)
    return [(i, _comparison(rows[i], cells, safe))
            for (_, i), (cells, safe) in zip(sorted(locations), records, strict=True)]


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
REVIEW = {W + name for name in (
    "vMerge", "hMerge", "tcPrChange", "pPrChange", "rPrChange", "trPrChange", "cellMerge",
    "vanish", "webHidden", "specVanish", "fldSimple", "fldChar", "instrText", "delInstrText",
    "ins", "del", "delText", "moveFrom", "moveTo", "drawing", "object", "pict", "tbl", "sdt",
)}


def _grid(line, width):
    """Match physical spans to header edges. A Word grid column need not equal one cell."""
    if any(n.tag in {W + x for x in ("gridBefore", "gridAfter", "trPrChange", "ins", "del", "hidden")}
           for p in line.findall(W + "trPr") for n in p.iter()):
        return ()
    edges = [0]
    for tc in line.findall(W + "tc"):
        span = tc.find(W + "tcPr/" + W + "gridSpan")
        size = int(span.get(W + "val")) if span is not None else 1
        if size < 1:
            return ()
        edges.append(edges[-1] + size)
    return tuple(edges) if edges[-1] == width else ()


def _xml_cell(tc):
    """Only direct, ordinary text. No invented separators between consecutive w:t runs."""
    parts = []
    plain = (all(n.tag in (W + "tcPr", W + "p") for n in tc)
             and not any(n.tag in REVIEW for n in tc.iter()))
    paragraphs = tc.findall(W + "p")
    markers = {W + x for x in ("pPr", "proofErr", "bookmarkStart", "bookmarkEnd")}
    for p in paragraphs:
        pieces = []
        for run in p:
            if run.tag in markers:
                continue
            if run.tag != W + "r":
                plain = False
                continue
            for item in run:
                if item.tag == W + "t":
                    pieces.append(item.text or "")
                elif item.tag in (W + "br", W + "cr", W + "tab"):
                    pieces.append("\t" if item.tag == W + "tab" else "\n")
                elif item.tag != W + "rPr":
                    plain = False
        parts.append("".join(pieces))
    return "\n".join(parts), plain


def _xml_checks(raw, rows, members):
    from docx import Document
    from docx.table import _Cell
    from white_list_archive.parsers.bolzano_docx import _physical_cells

    with ZipFile(BytesIO(raw)) as archive:
        target, = (i for i in archive.infolist() if i.filename == "word/document.xml")
        _require(target.file_size < 48 * 1024 * 1024)
        xml = archive.read(target)
    _require(b"<!DOCTYPE" not in xml and b"<!ENTITY" not in xml)
    body = ET.fromstring(xml).find(W + "body")
    tables = body.findall(W + "tbl")
    _require(len(tables) == len(list(body.iter(W + "tbl"))))
    checks = []
    seen = set()
    for t, (table, other) in enumerate(zip(tables, Document(BytesIO(raw)).tables, strict=True), 1):
        width = len(table.findall(W + "tblGrid/" + W + "gridCol"))
        lines = table.findall(W + "tr")
        _require(len(lines) >= 3 and len(lines) == len(list(table.iter(W + "tr"))))
        header = [_xml_cell(tc) for tc in lines[0].findall(W + "tc")]
        edges = _grid(lines[0], width)
        verified = (len(header) == 7 and all(ok for _, ok in header[:4])
                    and _header([v for v, _ in header], 3) and len(edges) == 8)
        for r, (line, primary) in enumerate(zip(lines, other.rows, strict=True), 1):
            if r < 3:
                continue
            key = f"t{t}:r{r}"
            actual = _physical_cells(primary)
            if not any(actual):
                _require(key not in members and not any((_clean(s) for s in line.itertext())))
                continue
            index = members[key]
            _require(key not in seen)
            seen.add(key)
            row = rows[index]
            expected, column = _expected(row)
            cells = line.findall(W + "tc")
            _require(len(cells) == len(actual) >= 7 and tuple(actual[:len(expected)]) == expected)
            grid = _grid(line, width)
            native = [_xml_cell(tc) for tc in cells[:len(expected)]]
            safe = verified and grid[:len(expected) + 1] == edges[:len(expected) + 1] and all(ok for _, ok in native)
            values = tuple(value for value, _ in native)
            field = cells[column]
            runs = [n.text or "" for n in field.iter(W + "t")]
            safe = safe and len(field.findall(W + "p")) == 1
            if safe and _Cell(primary._tr.tc_lst[column], other).text != values[column]:
                finding = "reader_disagreement", None
            else:
                finding = _comparison(row, values, safe, runs=runs)
            checks.append((index, finding))
    _require(seen == members.keys())
    return checks


def _tally(members, checks, targets):
    """Never use a favourable first occurrence if another copy is uncertain."""
    _require(Counter(members.values()) == Counter(i for i, _ in checks))
    evidence = {i: set() for i in targets}
    for i, finding in checks:
        if i in evidence:
            evidence[i].add(finding)
    result = Counter()
    for i, cause in targets.items():
        seen = evidence[i]
        _require(seen and all(k in OUTCOMES for k, _ in seen))
        outcome = next(iter(seen))[0] if len(seen) == 1 else "repeat_disagreement"
        result[cause, outcome] += 1
    return result


class _ProjectionError(ValueError):
    pass


def _inspect(raw):
    try:
        digest = companies.digest(raw)
        cfg, = (s for s in _sources() if s["sha256"] == digest)
        _bytes(cfg, raw)
        with _memory_path(raw) as path:
            rows, targets, members = _projection(path, cfg)
    except (Exception, SystemExit):
        raise _ProjectionError from None
    if cfg["authority_key"] == "bolzano-bozen":
        checks = _xml_checks(raw, rows, members)
    else:
        checks = _doc_checks(cfg, _doc_rows(raw), rows, members)
    return _tally(members, checks, targets)


def _worker():
    import resource
    import stat

    fd = int(sys.argv[1])
    _require(fd > 2 and stat.S_ISFIFO(os.fstat(fd).st_mode))
    os.set_inheritable(fd, False)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CPU, (90, 90))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_BYTES, MAX_BYTES))
    try:
        counts = _inspect(sys.stdin.buffer.read(MAX_BYTES + 1))
    except _ProjectionError:
        return 3
    except (Exception, SystemExit):
        return 4
    _require(counts.keys() <= set(WIRE))
    _require(os.write(fd, bytes(counts[key] for key in WIRE)) == len(WIRE))
    return 0


def _isolated(raw):
    # The only result channel is a fixed-width, anonymous pipe of counts.
    # No parser output, input identifiers, inherited credentials or filenames.
    read, write = os.pipe()
    try:
        with os.fdopen(write, "wb"):
            task = subprocess.run(
                [sys.executable, "-IB", str(Path(__file__).resolve()), str(write)],
                input=raw, pass_fds=(write,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1"},
                timeout=110, check=False,
            )
        if task.returncode in (3, 4):
            return "projection_review" if task.returncode == 3 else "native_review"
        _require(task.returncode == 0)
        data = os.read(read, len(WIRE) + 1)
        return Counter(dict(zip(WIRE, data, strict=True)))
    finally:
        os.close(read)


def _one(store, cfg, counts):
    hold = "archive_review"
    try:
        raw = store.read_digest_verified(cfg["sha256"])
        _bytes(cfg, raw)
        hold = "worker_review"
        proof = _isolated(raw)
        if isinstance(proof, Counter):
            _require(proof.keys() <= set(WIRE) and all(type(n) is int and n >= 0 for n in proof.values())
                     and all(sum(proof[cause, k] for k in OUTCOMES) == counts[cause] for cause in PRIOR))
            return proof, True
        if proof in HOLDS:
            hold = proof
    except (Exception, SystemExit):
        pass
    return Counter({(cause, hold): n for cause, n in counts.items()}), False


def _protect(counts, all_read):
    """Withhold a whole previously released class when a new subdivision would be small."""
    _require(all(cause in PRIOR and outcome in OUTCOMES + HOLDS and type(n) is int and n >= 0
                 for (cause, outcome), n in counts.items()))
    safe = Counter(pooled=0)
    for cause, total in PRIOR.items():
        parts = {k: counts[cause, k] for k in OUTCOMES + HOLDS if counts[cause, k]}
        _require(sum(parts.values()) == total)
        if min(parts.values()) < MIN_GROUP:
            safe["pooled"] += total
        else:
            safe.update(parts)
    return dict(FIXED, status="compared" if all_read else "partial", evidence=dict(safe))


def valid(report):
    """A closed, safe aggregate can describe a partial replay. The completion gate is stricter."""
    if (type(report) is not dict or report.keys() != FIXED.keys() | {"status", "evidence"}
            or any(type(report[k]) is not type(v) or report[k] != v for k, v in FIXED.items())
            or report["status"] not in ("compared", "partial")):
        return False
    counts = report["evidence"]
    possible = {0}
    for size in PRIOR.values():
        possible |= {n + size for n in possible}
    return (type(counts) is dict and counts.keys() <= {*OUTCOMES, *HOLDS, "pooled"}
            and all(type(n) is int and (n >= MIN_GROUP or (k == "pooled" and n == 0)) for k, n in counts.items())
            and counts.get("pooled") in possible and sum(counts.values()) == FIXED["unresolved"]
            and (report["status"] == "partial" or counts.keys().isdisjoint(HOLDS)))


def complete(report):
    return valid(report) and report["status"] == "compared"


def run(store, current, groups, report):
    """Called within the verified residue-map observer, with borrowed, read-only groups."""
    previous = logging.root.manager.disable
    stage = "population"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            population = _population(current, groups, report)
            stage = "evidence"
            results = Counter()
            all_read = True
            for cfg, counts in population:
                proof, checked = _one(store, cfg, counts)
                results.update(proof)
                all_read &= checked
            stage = "privacy"
            outcome = _protect(results, all_read)
            _require(valid(outcome))
            return outcome
    except (Exception, SystemExit):
        return dict(FIXED, status="held_" + stage)
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    try:
        code = _worker()
    except (Exception, SystemExit):
        code = 2
    raise SystemExit(code)
