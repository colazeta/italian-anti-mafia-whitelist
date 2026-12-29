"""Read-only, two-engine glyph audit of the six frozen fiscal residual cohorts."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import traceback

import documentary_fiscal as documentary
import fiscal_residual as prior
from white_list_archive.parsers import caserta_tables as ca, pordenone_tables as pn, roma_positioned as rm
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing import companies, structural_rows
from white_list_archive.semantic import fiscal_audit as fiscal


@dataclass(frozen=True)
class Pin:
    rows: int
    # Short numeric strings, long numeric strings, other unresolved fields.
    shapes: tuple[int, int, int]
    pages: int
    sizes: tuple[int, ...]
    config: str


LIVORNO = prior.LIVORNO
PORDENONE = structural_rows.SOURCE
SHAPES = ("short_digits", "long_digits", "other")
PINS = {
    "roma-listed": Pin(2169, (154, 0, 6), 168, (498221,),
                       "9d41550ec99f2efd5259eee0de9ac45c8ab68ba6afbc8fd14e07e5a58ef3cdba"),
    "roma-applicants": Pin(2259, (193, 6, 8), 142, (405505,),
                           "ad9e30c44b94d2216c72c1d480e90a5ed9f900cd80a0cd12bbccd2c775af320e"),
    "caserta-listed": Pin(950, (41, 2, 0), 89, (2396300,),
                          "b6cb08318c2a059cef22035b8e5191d35981895c457f004871002f5d0fbda37e"),
    "caserta-applicants": Pin(1208, (118, 6, 0), 68, (2624153,),
                              "7865973062e79b0bcbbd063b220b7190f255c8dc855974972c0c80271e8cb396"),
    PORDENONE: Pin(399, (153, 4, 4), 32,
                   (198281, 178786, 213419, 123264, 215658, 190667, 171259, 116387, 168305, 179332),
                   "518d639cd6a7f5508fcc776161e504dd4bba7575d91b5388d5967de83a1d6086"),
    LIVORNO: Pin(155, (126, 0, 0), 8, (103326,), documentary.PINS["livorno"][4]),
}


def _require(ok):
    if not ok:
        raise ValueError("Unbound PDF literal evidence")


def _selection(source, current):
    item, = (r for r in current if r["source_key"] == source)
    pin = PINS[source]
    _require(prior._digest(item) == prior.FOCUS[source][0] and item["presences"] == pin.rows)
    if source == LIVORNO:
        _require(item == documentary.scope("livorno", current))
    else:
        configs = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
        cfg, = (r for r in configs if r["source_key"] == source)
        prefix = "bundle:" if source == PORDENONE else ""
        _require(prior._digest(cfg) == pin.config and fiscal.key(cfg) == fiscal.key(item)
                 and cfg["sha256"] == prefix + item["sha256"])
        if source == PORDENONE:
            _require(set(cfg["resources"]) == set(pn._LISTED_SECTIONS)
                     and sum(pn._LISTED_SECTIONS.values()) == pin.pages)
            return item, [(s, cfg["resources"][s]["sha256"], size, n)
                          for (s, n), size in zip(pn._LISTED_SECTIONS.items(), pin.sizes, strict=True)]
    return item, [("", item["sha256"], pin.sizes[0], pin.pages)]


def _shape(row):
    shape = prior._shape(row["identifier_field_raw"])
    return shape if shape in SHAPES else "other"


def _population(item, groups, supplement):
    source = item["source_key"]
    if source == LIVORNO:
        rows = [r for r in supplement if r["source_key"] == source]
        for i, row in enumerate(rows, 1):
            occ, = row["occurrences"]
            _require(row["record_locator"] == f"{source}/{item['reference_date']}/{i}"
                     and occ["table"] == 1 and len(occ["cells"]) == 4
                     and row["name"] == occ["cells"][1]
                     and row["identifier_field_raw"] == occ["cells"][0])
    else:
        rows = groups[source]
        digest = ("bundle:" if source == PORDENONE else "") + item["sha256"]
        _require(prior._digest(rows) == prior.FOCUS[source][1]
                 and all(r["capture_sha256"] == digest for r in rows))
    _require(len(rows) == len({r["record_locator"] for r in rows}) == item["presences"]
             and all(fiscal.key(r) == fiscal.key(item) for r in rows))
    pending = {r["record_locator"]: _shape(r) for r in prior._unresolved(rows)}
    counts = Counter(pending.values())
    _require(tuple(counts[s] for s in SHAPES) == PINS[source].shapes)
    return rows, pending


def _addresses(source, row):
    """Match by non-fiscal fields or an existing explicit physical link. Never zip observations to rows."""
    if source == LIVORNO:
        occ, = row["occurrences"]
        return [(occ["page"], occ["row"])]
    fields = row["source_fields"]
    if source == PORDENONE:
        refs = fields["physical_locators"]
        _require(refs and {s.split(":")[0] for s in refs} == set(fields["sections"]))
        return refs
    day = "listing" if source.endswith("-listed") else "application"
    dates = [fields.get(k + "_date_raw_variants", []) for k in (day, "expiry")]
    _require(all(len(d) <= 1 for d in dates))
    signature = (row["name"], row["registered_office"], row["secondary_office"],
                 *(d[0] if d else "" for d in dates))
    return [(row["source_row_ordinal"], *signature) if source.startswith("caserta-") else signature]


@dataclass(frozen=True)
class Cell:
    address: object
    place: str
    field: tuple
    # Mandatory name, then date (office when missing), plus the printed number for Caserta.
    anchors: tuple


def _roma(page, p, listed):
    words = page.extract_words(x_tolerance=1, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
    starts, _ = rm._row_starts(words, listed=listed)
    for i, top in enumerate(starts):
        lo = top - 3
        hi = starts[i + 1] - 3 if i + 1 < len(starts) else 540

        def band(a, b):
            return rm._text_in_band(words, a, b, lo, hi), (a, lo, b, hi)

        name, seat, other = band(0, 168), band(168, 264), band(264, 325)
        field, day = band(325, 426), band(426, 486 if listed else 492)
        expiry = band(582, 648) if listed else ("", None)
        address = (name[0], seat[0], other[0], day[0], expiry[0])
        _require(name[0] and field[0] and hi > lo)
        yield Cell(address, f"p{p}:y{lo:.3f}-{hi:.3f}", field,
                   (name, day if day[0] else expiry if expiry[0] else seat))


def _caserta(table, p, listed):
    headers = 0
    for r, (grid, raw) in enumerate(zip(table.rows, table.extract(), strict=True), 1):
        values = list(map(_clean, raw))
        if not any(values):
            continue
        _require(len(values) == len(grid.cells) == (9 if listed else 8))
        if not values[0].isdigit():
            headers += 1
            continue
        index = int(values[0])
        cells = list(zip(values, grid.cells, strict=True))
        number, name, seat, secondary, field = cells[:5]
        if listed and index in ca._REVIEWED_LISTED_IDENTIFIER_SHIFT:
            # The sole reviewed shift is not in this cohort. Do not treat it as a fiscal column.
            _require(not field[0] and secondary[0] == ca._REVIEWED_LISTED_IDENTIFIER_SHIFT[index])
            secondary = ("", None)
        day = cells[5 if listed else 6]
        address = (index, name[0], seat[0], secondary[0], day[0], values[6] if listed else "")
        yield Cell(address, f"p{p}:t1:r{r}:c5", field, (name, day if day[0] else seat, number))
    _require(headers == 1)


def _pordenone(table, section, p, headers):
    for r, (grid, raw) in enumerate(zip(table.rows, table.extract(), strict=True), 1):
        values = list(map(_clean, raw))
        if pn._is_structural(values):
            continue
        address = f"{section}:p{p}:r{r}"
        _require(len(values) == len(grid.cells) and len(values) in (7, 8))
        if address in structural_rows.HEADERS.values():
            _require(pn._party_fields(values)[0] == "Ragione Sociale"
                     and values[-3:-1] == ["Data di iscrizione", "Data scadenza iscrizione"])
            headers.add(address)
            continue
        cells = list(zip(values, grid.cells, strict=True))
        name = cells[1 if not values[0] or values[0].isdigit() else 0]
        yield Cell(address, f"{address}:t1:c{len(values)-3}", cells[-4], (name, cells[-3], cells[-2]))


def _livorno(tables, p, archive):
    archive.append([table.extract() for table in tables])
    if tables:
        for r, (grid, raw) in enumerate(zip(tables[0].rows, archive[-1][0], strict=True), 1):
            if len(raw) == 4:
                cells = list(zip(raw, grid.cells, strict=True))
                yield Cell((p, r), f"p{p}:t1:r{r}:c1", cells[0], (cells[1], cells[3]))


def _check_livorno(archive, rows):
    # Reconstruct the documentary ledger from the frozen four-column grid in memory.
    accepted = []
    for row in rows:
        occ, = row["occurrences"]
        p, r = occ["page"] - 1, occ["row"] - 1
        _require(0 <= p < len(archive) and 0 <= r < len(archive[p][0])
                 and archive[p][0][r] == occ["cells"])
        day = documentary.source.clean(occ["cells"][3])
        if re.fullmatch(r"\d{1,2}-[A-Z]{3}-\d{2}", day):
            d, m, y = day.split("-")
            month = "GEN FEB MAR APR MAG GIU LUG AGO SET OTT NOV DIC".split().index(m) + 1
            day = f"{d}/{month}/20{y}"
        accepted.append((p, r, occ["cells"], datetime.strptime(re.sub("[.-]", "/", day), "%d/%m/%Y")))
    meta = documentary.source.OBSERVATIONS["livorno"]
    links, (_, layout) = documentary.checked_grid("livorno", meta, archive, accepted)
    _require(len(links) == len(rows) and len(layout) == 1 and layout[0][0] == 0)
    for row in rows:
        projection, _ = documentary.project(row["occurrences"], layout)
        _require(all(row[k] == v for k, v in projection.items()))


def _glyphs(page, other):
    """Page coordinates in points after rotation. Never count invisible or generated characters."""
    import pymupdf as fitz
    first = [(c["text"], (c["x0"], c["top"], c["x1"], c["bottom"]), True)
             for c in page.chars if not c["text"].isspace()]
    second = []
    matrix = other.rotation_matrix
    expected = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}[other.rotation]
    flags = fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES
    for block in other.get_text("rawdict", flags=flags)["blocks"]:
        for line in block.get("lines", []):
            horizontal = all(abs(a - b) < 0.02 for a, b in zip(line["dir"], expected, strict=True))
            for span in line["spans"]:
                visible = horizontal and span["alpha"] > 0 and bool(span["char_flags"] & 24)
                for c in span["chars"]:
                    if not c["c"].isspace():
                        box = tuple(fitz.Rect(c["bbox"]) * matrix) if other.rotation else c["bbox"]
                        second.append((c["c"], box, visible and not c["synthetic"]))
    return first, second


def _letters(value):
    # This is a glyph inventory, never a reconstructed token.
    return "".join((value or "").split())


def _read(chars, box, *, strict=False):
    left, top, right, bottom = box
    selected = []
    for value, (a, b, c, d), visible in chars:
        x, y = (a + c) / 2, (b + d) / 2
        if strict and top <= y < bottom and min(c, right) - max(a, left) > 0.5:
            if a < left - 0.5 or c > right + 0.5:
                return None
        # Font ascenders/descenders can differ. Reject an actual intrusion from the next row.
        if strict and left <= x < right and min(d, bottom) - max(b, top) > 1.5:
            if b < top - 2 or d > bottom + 2:
                return None
        if left <= x < right and top <= y < bottom:
            if (not visible or not value.isprintable() or "\ufffd" in value or a >= c or b >= d
                    or (strict and (len(value) != 1 or min(y - top, bottom - y) < 1))):
                return None
            selected.append((value, (a, b, c, d), x, y))
    lines = []
    for glyph in sorted(selected, key=lambda g: g[3]):
        if not lines or glyph[3] - lines[-1][0][3] > 2:
            lines.append([])
        lines[-1].append(glyph)
    for line in lines:
        line.sort(key=lambda g: g[2])
    return lines


def _string(lines):
    return "".join(g[0] for line in lines for g in line)


def _classify(raw, field, lines):
    a, b = lines
    first, second = _string(a), _string(b)
    if first != second or not first:
        return "reader_disagreement"
    if list(map(len, a)) != list(map(len, b)):
        return "line_review"
    for line_a, line_b in zip(a, b, strict=True):
        if any(abs(x[2] - y[2]) > 1.5 or abs(x[3] - y[3]) > 3
               for x, y in zip(line_a, line_b, strict=True)):
            return "geometry_review"
        for line in (line_a, line_b):
            if any(g[2] - f[2] < 0.5 or g[1][0] - f[1][2] > 2.5 for f, g in zip(line, line[1:])):
                return "line_review"
    if len(a) != 1:
        return "line_review"
    original = _letters(raw)
    if len(first) > len(original) and original in first:
        return "extra_glyph_review"
    if _clean(field) != _clean(raw) or first != original:
        return "literal_review"
    return "same_glyphs"


def _proof(source, row, cell, readings):
    value, box = cell.field
    if not box or box[0] >= box[2] or box[1] >= box[3]:
        return "boundary_review", ()
    lines = [_read(chars, box, strict=True) for chars in readings]
    if any(v is None for v in lines):
        return "boundary_review", lines
    for text, pos in cell.anchors:
        if (not pos or pos[0] >= pos[2] or any(abs(pos[i] - box[i]) > 0.5 for i in (1, 3))
                or max(box[0], pos[0]) < min(box[2], pos[2])):
            return "boundary_review", ()
        for chars in readings:
            anchor = _read(chars, pos)
            if not anchor or _string(anchor) != _letters(text):
                return "anchor_review", ()
    if source == PORDENONE:
        fields = row["source_fields"]
        name, start, end = [text for text, _ in cell.anchors]
        if (row["name"] != name or fields["listing_date_raw_variants"] != [start]
                or fields["expiry_date_raw_variants"] != [end]):
            return "anchor_review", ()
    if source == LIVORNO and not row["occurrences"][0]["name_agrees"]:
        return "anchor_review", ()
    return _classify(row["identifier_field_raw"], value, lines), lines


def _scan(source, documents, rows, pending):
    import pdfplumber
    import pymupdf
    wanted, seen, headers, archive = {}, set(), set(), []
    for row in rows:
        for address in _addresses(source, row):
            _require(address not in wanted)
            wanted[address] = row
    if source == PORDENONE:
        _require(len(wanted) == 593)
    result = defaultdict(list)
    listed = source.endswith("-listed")
    for section, raw, pages in documents:
        with pdfplumber.open(BytesIO(raw)) as pdf, pymupdf.open(stream=raw, filetype="pdf") as doc:
            _require(len(pdf.pages) == len(doc) == pages)
            for p, page in enumerate(pdf.pages, 1):
                other = doc[p - 1]
                _require(page.rotation == other.rotation and abs(page.width - other.rect.width) <= 0.5
                         and abs(page.height - other.rect.height) <= 0.5)
                if source.startswith("roma-"):
                    cells = _roma(page, p, listed)
                elif source == LIVORNO:
                    cells = _livorno(page.find_tables(), p, archive)
                else:
                    table, = page.find_tables()
                    cells = (_pordenone(table, section, p, headers) if source == PORDENONE
                             else _caserta(table, p, listed))
                readings = None
                for cell in cells:
                    if source == LIVORNO and cell.address not in wanted:
                        # The complete grid and ledger, including the header, are checked below.
                        continue
                    _require(cell.address in wanted and cell.address not in seen)
                    seen.add(cell.address)
                    row = wanted[cell.address]
                    ref = row["record_locator"]
                    if ref not in pending:
                        continue
                    if readings is None:
                        readings = _glyphs(page, other)
                    label, lines = _proof(source, row, cell, readings)
                    result[ref].append((label, cell.place, cell.field, cell.anchors, lines))
                page.close()
    _require(seen == set(wanted) and set(result) == set(pending))
    if source == LIVORNO:
        _check_livorno(archive, rows)
    if source == PORDENONE:
        _require(headers == set(structural_rows.HEADERS.values()))
    return result


def _balance(source, pending, result):
    pin = PINS[source]
    per_shape = {shape: Counter() for shape in SHAPES}
    confirmed_characters = dict.fromkeys(SHAPES, 0)
    physical = Counter()
    seen = set()
    for ref, shape in pending.items():
        labels = set()
        confirmed = set()
        for label, place, *_ in result[ref]:
            _require(place not in seen)
            seen.add(place)
            labels.add(label)
            physical[label] += 1
        _require(labels)
        outcome = next(iter(labels)) if len(labels) == 1 else "membership_review"
        if outcome == "same_glyphs":
            # Repeated sectors must agree on every character. Count the observation once.
            for _, _, (value, _), _, (first, second) in result[ref]:
                literal = _letters(value)
                _require(literal and _string(first) == _string(second) == literal)
                confirmed.add(literal)
            literal, = confirmed
            confirmed_characters[shape] += len(literal)
        per_shape[shape][outcome] += 1
    _require(len(seen) == (210 if source == PORDENONE else len(pending))
             and tuple(sum(v.values()) for v in per_shape.values()) == pin.shapes)
    # A single digest for the entire cohort. No reversible per-cell evidence in logs.
    ledger = prior._digest([prior.FOCUS[source], pin.config, pending, result])
    same = sum(v["same_glyphs"] for v in per_shape.values())
    return dict(observations=pin.rows, documents=len(pin.sizes), pages=pin.pages,
                unresolved=len(pending), same_glyphs=same, review=len(pending) - same,
                by_shape={k: dict(v) for k, v in per_shape.items()},
                confirmed_characters=confirmed_characters,
                occurrences=len(seen), physical_outcomes=dict(physical), evidence_sha256=ledger)


def _audit(store, path, current, supplement):
    try:
        groups = prior._registry(path) if path is not None else {}
    except (Exception, SystemExit):
        groups = {}
    series = {}
    for source in PINS:
        stage = "selection"
        try:
            item, documents = _selection(source, current)
            stage = "supplement" if source == LIVORNO else "registry"
            rows, pending = _population(item, groups, supplement)
            stage = "original"
            inputs = []
            for section, sha, size, pages in documents:
                raw = store.read_digest_verified(sha)
                _require(len(raw) == size and companies.digest(raw) == sha)
                inputs.append((section, raw, pages))
            stage = "readers"
            result = _scan(source, inputs, rows, pending)
            stage = "balance"
            series[source] = _balance(source, pending, result)
        except (Exception, SystemExit) as exc:
            series[source] = dict(unverified=True, gate=stage)
            if stage == "readers":
                # Only this script's line numbers, never exception messages, input or paths.
                series[source]["check_lines"] = [n for frame, n in traceback.walk_tb(exc.__traceback__)
                                                 if frame.f_code.co_filename == __file__]
    complete = [s for s in series.values() if not s.get("unverified")]
    totals = {k: sum(s[k] for s in complete) for k in ("observations", "documents", "pages", "unresolved",
                                                        "same_glyphs", "review", "occurrences")}
    by_shape = {k: sum((Counter(s["by_shape"][k]) for s in complete), Counter()) for k in SHAPES}
    chars = {k: sum(s["confirmed_characters"][k] for s in complete) for k in SHAPES}
    return dict(series=series, unverified_series=len(series) - len(complete),
                unverified_cases=sum(sum(p.shapes) for p in PINS.values()) - totals["unresolved"],
                by_shape={k: dict(v) for k, v in by_shape.items()}, confirmed_characters=chars, **totals,
                census_changed=False, publication_approved=False)


def run(store, path, current, supplement):
    """Return bounded aggregates only, with each series atomic and independent."""
    previous = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            return _audit(store, path, current, supplement)
    finally:
        logging.disable(previous)
