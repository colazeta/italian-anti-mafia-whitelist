"""Private, read-only PDF field and anchor comparison on the frozen fiscal selection."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from io import BytesIO
import json
import logging
import math
import os
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

if __name__ == "__main__":
    ROOT = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import fiscal_page_profiles as profiles
import fiscal_pdf_literals as glyphs
import fiscal_residue_map as mapping
from white_list_archive.acquisition.reuse_evidence import MIN_GROUP
from white_list_archive.parsers import (
    agrigento_positioned as ag, benevento_positioned as bn, genova_tables as ge,
    laquila_tables as aq, multi_prefecture_tables as tables, palermo_positioned as pa,
)
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.publishing import companies
from white_list_archive.semantic import fiscal_audit as fiscal, legacy_positions


MARKER = "[pdf-fields]"
MAP = "3859a3fd19b37ce2f6aece64b4f751fd7e1bddb7c837365f5ac1ff6550a996c4"
CONFIG = "35d49e2ff76ddd080a14b21134e3700db8f0f16377dbb920ac427230e95fc657"
# Historical pages and bytes where pinned, plus entire ordered public series.
PINS = {
    "agrigento-listed": (63, 858929, "6ca72a954985fcc7602059073f9939ecc719b180c67c0cae1ae7f418601b7c52"),
    "benevento-applicants": (16, 347366, "a41d9212130c771a3e91bce266591376fceb8dde7eb1d9fc5cc2da2452baf999"),
    "genova-listed": (114, None, "8ef5347ae5f8c479916cf197d4085f70d35ecf1cf20b65f0648bc4bf449e771b"),
    "laquila-applicants": (46, 532439, "ca4749d450bba772a5f650252d497d84d44530d2193b0a7b3e6eaa5af10119a0"),
    "palermo-listed": (55, 1558757, "7ec4f2932b4a29dda84412f1a6637d225726ef3a8d9574b4aa613a37e6fc9ddb"),
    "pistoia-listed": (None, None, "b1da9dd68fe0defb491591e806f8835c86f4928879da78d0abc53343d626d3b6"),
}
READERS = {
    "agrigento-listed": ag.parse_agrigento_listed, "benevento-applicants": bn.parse_applicants,
    "genova-listed": ge.parse_genova_listed, "laquila-applicants": aq.parse_laquila_applicants,
    "palermo-listed": pa.parse_listed, "pistoia-listed": tables.parse_pistoia_listed,
}
MAX_BYTES = 8 * 1024 * 1024
FIXED = dict(prior_job=162322410518, pdf_residue=538, series=6, rows=3188, members=3430,
             unresolved=31, corrections=0, writes=0, approvals=0, publication_approved=False)


def _require(ok):
    if not ok:
        raise ValueError("Unverified PDF field comparison")


def _sources():
    data = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())
    configs = sorted((s for s in data["sources"] if s["source_key"] in PINS), key=lambda s: s["source_key"])
    _require(mapping._digest(configs) == CONFIG and len(configs) == len(PINS) == FIXED["series"]
             and len({cfg["sha256"] for cfg in configs}) == len(configs)
             and sum(cfg["expected_source_rows"] for cfg in configs) == FIXED["rows"]
             and sum(_members(cfg) for cfg in configs) == FIXED["members"])
    return configs


def _members(cfg):
    return cfg.get("expected_sector_rows") or cfg["expected_source_rows"]


def _potential(row):
    """Test the entire projected field only. Do not retain, label or apply any token."""
    raw = row["identifier_field_raw"]
    if (row.get("identifiers") or row.get("verified_fiscal_columns") or row.get("fiscal_hold")
            or row.get("reader_review") or row.get("review") or row.get("fiscal_cells")
            or (row.get("source_fields") or {}).get("fiscal_cells")
            or not re.fullmatch(r"[A-Z0-9]+(?: [A-Z0-9]+)+", raw)):
        return False
    whole = raw.replace(" ", "")
    return companies.valid_number(whole) or fiscal.valid_cf(whole)


def _targets(cfg, rows):
    source = cfg["source_key"]
    _require(len(rows) == cfg["expected_source_rows"] and mapping._digest(rows) == PINS[source][2])
    ordinals = pa._LISTED_SOURCE_NUMBERS if source == "palermo-listed" else range(1, len(rows) + 1)
    result = {}
    for i, (row, ordinal) in enumerate(zip(rows, ordinals, strict=True)):
        _require(fiscal.key(row) == fiscal.key(cfg) and row["capture_sha256"] == cfg["sha256"]
                 and row["source_row_ordinal"] == ordinal)
        if fiscal.measure([row])["unresolved"]:
            _require(mapping._previous(row) is None and not row["identifiers"])
            result[i] = _potential(row)
    return result


def _population(current, groups, report):
    _require(mapping.complete(report) and mapping._digest(report) == MAP)
    families = mapping._families(current)
    selected = {fiscal.key(s): s for s in current}
    _require(groups.keys() == selected.keys())
    # Reconstruct the prior PDF partition, including the supplements and
    # already applied reviews. Do not treat other roles as blank groups.
    prior, outside = Counter(), Counter()
    for key, rows in groups.items():
        source = key[2]
        if families[source] != "pdf":
            continue
        _require(len(rows) == selected[key]["presences"])
        for row in rows:
            if fiscal.measure([row])["unresolved"] and not mapping._previous(row):
                cause = mapping._cause(row)
                prior[cause] += 1
                if (source not in mapping.display.PINS and source not in mapping.residual.PINS
                        and source != mapping.spacing.SOURCE):
                    outside[cause] += 1
    _require(prior.total() == mapping.REMAINING["pdf"] == FIXED["pdf_residue"]
             and mapping._suppress(prior, outside) == report["remaining"]["pdf"])
    population = []
    for cfg in _sources():
        key = fiscal.key(cfg)
        _require(key in selected and families[key[2]] == "pdf"
                 and selected[key]["sha256"] == cfg["sha256"]
                 and key[2] not in mapping.READBACK and key[2] not in mapping.residual.PINS
                 and key[2] not in mapping.residual.FOCUS and key[2] != mapping.spacing.SOURCE)
        targets = _targets(cfg, groups[key])
        _require(targets)
        population.append((cfg, len(targets), sum(targets.values())))
    _require(sum(n for _, n, _ in population) == FIXED["unresolved"]
             and sum(n for _, _, n in population) < MIN_GROUP)
    return population


def _bytes(cfg, raw):
    _, size, _ = PINS[cfg["source_key"]]
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES and raw.startswith(b"%PDF-")
             and (size is None or len(raw) == size) and companies.digest(raw) == cfg["sha256"])


def _projection(raw, cfg):
    from white_list_archive.publishing import public_national_registry as registry
    from white_list_archive.publishing.public_contract import public_record

    source = cfg["source_key"]
    batch = READERS[source](BytesIO(raw), cfg)
    locations = {}
    if source == "genova-listed":
        locations = {row["source_fields"]["source_locator"]: i for i, row in enumerate(batch.records)}
        _require(len(locations) == len(batch.records))
        batch = registry._adapt_genova_public_fields(batch, cfg["parser"])
    registry._validate_batch(cfg, batch)
    batch = registry._apply_parser_lineage(batch, cfg["parser"], "1")
    rows = [public_record(row) for row in batch.records]
    return rows, _targets(cfg, rows), locations


@dataclass(frozen=True)
class Physical:
    page: int
    position: str
    anchors: tuple
    fields: tuple
    suspended: bool = False


def _band(value, horizontal, vertical):
    return value, (horizontal[0], vertical[0], horizontal[1], vertical[1])


def _key(row):
    return (row["name"], row["registered_office"], row["identifier_field_raw"],
            row["application_date"] if row["population_scope"] == "applicant" else row["observed_listing_date"])


def _lookup(rows):
    by_content = {_key(row): i for i, row in enumerate(rows)}
    _require(len(by_content) == len(rows))
    return by_content


def _grid_rows(pdf):
    for p, page in enumerate(pdf.pages, 1):
        try:
            for t, table in enumerate(page.find_tables(), 1):
                for r, (values, row) in enumerate(zip(table.extract(), table.rows, strict=True), 1):
                    _require(len(values) == len(row.cells))
                    yield p, f"p{p}:t{t}:r{r}", tuple(_clean(v) for v in values), row.cells
        finally:
            page.close()


def _grids(pdf, cfg, rows, locations):
    source = cfg["source_key"]
    if source == "pistoia-listed":
        # Reuse the reviewed exact membership proof (including variant
        # offices and every sector occurrence), without re-reading the PDF.
        grid = list(_grid_rows(pdf))
        data = ((pos, values) for _, pos, values, _ in grid)
        batch = tables.ParsedBatch(rows, dict(sector_rows=_members(cfg)))
        memberships = legacy_positions._listed(data, batch, False)
        locations = {pos: i for i, labels in enumerate(memberships) for pos in labels}
        _require(len(locations) == _members(cfg))
    else:
        grid = _grid_rows(pdf)
    lookup = _lookup(rows) if source == "laquila-applicants" else {}
    for page, pos, cells, boxes in grid:
        if source == "laquila-applicants":
            _require(len(cells) == 7)
            if (cells[0].casefold() == "ragione sociale" or not all((cells[0], cells[1], cells[3]))
                    or not aq._DATE_LIKE.fullmatch(cells[5])):
                continue
            i = lookup[cells[0], cells[1], cells[3], tables._iso_date(cells[5])]
            _require(rows[i]["source_fields"]["application_date_raw_variants"] == [cells[5]])
        else:
            if pos not in locations:
                continue
            i = locations[pos]
        day = 4 if source == "pistoia-listed" else 5
        row = rows[i]
        if source == "genova-listed":
            if len(cells) == 9:
                _require(not cells[0])
                cells, boxes = cells[1:], boxes[1:]
            if len(cells) == 5:
                # The historic parser supplements a reviewed date from page
                # text. This row can never attest a fiscal cell by this rule.
                _require(pos == "p47:t1:r1")
                yield i, Physical(page, pos, (), (), True)
                continue
            _require(len(cells) == 8 and row["source_fields"]["listing_date_raw_variants"] ==
                     ([cells[day]] if cells[day] else []))
        _require(cells[0] == row["name"] and cells[3] == row["identifier_field_raw"])
        if source != "pistoia-listed":
            _require(cells[1] == row["registered_office"])
        anchors = tuple((cells[j], boxes[j]) for j in (0, 1, day))
        yield i, Physical(page, pos, anchors, ((cells[3], boxes[3]),))


def _positioned(pdf, cfg, rows):
    lookup = _lookup(rows)
    agrigento = cfg["source_key"] == "agrigento-listed"
    for p, page in enumerate(pdf.pages, 1):
        try:
            if agrigento and p == 1:
                continue
            words = page.extract_words(use_text_flow=False, keep_blank_chars=False, x_tolerance=1, y_tolerance=2)
            if agrigento:
                table = ag._main_table(page, page_number=p, population="listed")
                bands = ag._LISTED_BANDS
                for r, physical in enumerate(table.rows, 1):
                    y = ag._row_vertical_bounds(physical)
                    if y is None:
                        continue
                    v = ag._values(words, bands, *y)
                    if (not v["name"] or "ragione sociale" in v["name"].casefold()
                            or not v["office"] or not v["activity"]):
                        continue
                    i = lookup[v["name"], v["office"], v["identifier"], ag._safe_source_date(v["listing"])]
                    _require(v["activity"] == rows[i]["source_fields"]["requested_activities_source"]
                             and v["secondary"] == rows[i]["secondary_office"])
                    anchors = tuple(_band(v[k], bands[k], y) for k in ("name", "office", "listing"))
                    fields = (_band(v["identifier"], bands["identifier"], y),)
                    yield i, Physical(p, f"p{p}:r{r}", anchors, fields)
            else:
                layout = bn._APPLICANTS
                bands = {name: (x0, x1) for name, x0, x1 in layout.columns}
                dates = sorted((a for a in bn._date_spans(words)
                                if layout.anchor_x_min <= a["x0"] < layout.anchor_x_max),
                               key=lambda a: (a["top"], a["x0"]))
                for table, (left, right), members, spans in profiles._regions(page, dates, bn):
                    x0, x1 = bands["application_date"]
                    for n, (date, y) in enumerate(zip(members, spans, strict=True), 1):
                        v = {k: bn._text_in_band(words, *x, *y) for k, x in bands.items()}
                        i = lookup[v["name"], v["office"], v["identifier"], tables._iso_date(date["value"])]
                        geometry = profiles._geometry(page, p, table, date, y, (max(left, x0), min(right, x1)),
                                                      v["application_date"], bn)
                        anchors = tuple(_band(v[k], bands[k], y) for k in ("name", "office", "application_date"))
                        fields = (_band(v["identifier"], bands["identifier"], y),)
                        yield i, Physical(p, f"p{p}{table}:d{n}", anchors, fields, not geometry)
        finally:
            page.close()


def _palermo(pdf, rows):
    """Preserve both physical columns. Never validate the historical join as a single value."""
    ordinals = {row["source_row_ordinal"]: i for i, row in enumerate(rows)}
    all_numbers = []
    for p, page in enumerate(pdf.pages, 1):
        try:
            words = page.extract_words(use_text_flow=False, keep_blank_chars=False, x_tolerance=1, y_tolerance=2)
            anchors = [w for w in words if 150 <= pa._centre(w) < 180 and re.fullmatch(r"\d{1,4}", w["text"])]
            _require(len(anchors) == pa._LISTED_PAGE_ROWS[p-1])
            centres = [(w["top"] + w["bottom"]) / 2 for w in anchors]
            gaps = [b - a for a, b in zip(centres, centres[1:])]
            _require(gaps and min(gaps) > 5)
            half = median(gaps) / 2
            # Clip unbounded edge rows to this page. Any difference from
            # the historical cross-page text stays under review.
            edges = [max(0, centres[0] - half), *((a + b) / 2 for a, b in zip(centres, centres[1:])),
                     min(float(page.height), centres[-1] + half)]
            for j, anchor in enumerate(anchors):
                ordinal = int(anchor["text"])
                all_numbers.append(ordinal)
                i = ordinals[ordinal]
                y = edges[j], edges[j+1]
                band = sorted((w for w in words if w is not anchor and y[0] <= (w["top"] + w["bottom"]) / 2 < y[1]),
                              key=lambda w: (w["top"] + w["bottom"], w["x0"]))
                text = {k: _clean(" ".join(w["text"] for w in band if bounds[0] <= pa._centre(w) < bounds[1]))
                        for k, bounds in pa._LISTED_BANDS.items()}
                record = rows[i]
                locator = f"page {p}; source N° {ordinal}"
                _require(record["source_fields"]["physical_locators"] == [locator])
                suspended = (record["name"] != text["name"]
                             or record["registered_office"] != pa._registered_office(text)
                             or record["source_fields"]["listing_date_raw_variants"] != [text["listing"]]
                             or record["identifier_field_raw"] != _clean(text["cf"] + " " + text["vat"]))
                proof = tuple(_band(text[k], pa._LISTED_BANDS[k], y) for k in ("name", "listing", "office", "address")
                              if k in ("name", "listing") or text[k])
                fields = tuple(_band(text[k], pa._LISTED_BANDS[k], y) for k in ("cf", "vat"))
                yield i, Physical(p, locator, proof, fields, suspended or len(proof) < 3)
        finally:
            page.close()
    _require(tuple(all_numbers) == pa._LISTED_SOURCE_NUMBERS)


def _memberships(pdf, cfg, rows, positions):
    source = cfg["source_key"]
    if source == "palermo-listed":
        physical = _palermo(pdf, rows)
    elif source in {"agrigento-listed", "benevento-applicants"}:
        physical = _positioned(pdf, cfg, rows)
    else:
        physical = _grids(pdf, cfg, rows, positions)
    found = defaultdict(list)
    used = set()
    for i, evidence in physical:
        _require(evidence.position not in used)
        used.add(evidence.position)
        found[i].append(evidence)
    _require(len(used) == _members(cfg) and found.keys() == set(range(len(rows))))
    return found


def _inside(box, x, y):
    return box[0] <= x < box[2] and box[1] <= y < box[3]


def _page(page, other):
    """Reuse the two visible glyph inventories. Also check actual whitespace and obstructions."""
    import pymupdf

    _require(page.rotation == other.rotation and abs(page.width - other.rect.width) <= 0.5
             and abs(page.height - other.rect.height) <= 0.5)
    spaces = [((c["x0"] + c["x1"]) / 2, (c["top"] + c["bottom"]) / 2)
              for c in page.chars if c["text"].isspace()]
    flags = pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    for block in other.get_text("rawdict", flags=flags)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for char in span["chars"]:
                    if char["c"].isspace() and not char["synthetic"]:
                        a, b, c, d = pymupdf.Rect(char["bbox"]) * other.rotation_matrix
                        spaces.append(((a + c) / 2, (b + d) / 2))
    obstacles = [(v["x0"], v["top"], v["x1"], v["bottom"])
                 for group in (page.images, page.annots, page.edges) for v in group]
    return glyphs._glyphs(page, other), spaces, obstacles, (float(page.width), float(page.height))


def _bounds(item, extent, obstacles):
    boxes = []
    for _, box in item.fields + item.anchors:
        if not box or not all(math.isfinite(x) for x in box):
            return False
        left, top, right, bottom = box
        if not (0 <= left < right <= extent[0] and 0 <= top < bottom <= extent[1]):
            return False
        if any(abs(top - b) > .5 or abs(bottom - d) > .5 or min(c, right) > max(a, left)
               for a, b, c, d in boxes):
            return False
        if any(a < right - 1 and c > left + 1 and b < bottom - 1 and d > top + 1
               for a, b, c, d in obstacles):
            return False
        boxes.append(box)
    return True


def _agree(first, second, *, field=False):
    """Compare every glyph and line. Do not silently drop overlaps, intrusions or extra marks."""
    if first is None or second is None or list(map(len, first)) != list(map(len, second)):
        return False
    for a, b in zip(first, second, strict=True):
        if any(g[0] != h[0] or abs(g[2] - h[2]) > 1.5 or abs(g[3] - h[3]) > 3
               for g, h in zip(a, b, strict=True)):
            return False
        for line in (a, b):
            for prev, current in zip(line, line[1:]):
                if current[2] - prev[2] < .5:
                    return False
                if field and current[1][0] - prev[1][2] > 2.5:
                    return False
    return True


def _aligned(lines, box):
    """A wrap requires adjacent aligned lines and a full preceding line."""
    for line, following in zip(lines, lines[1:]):
        left, right = line[0][1][0], line[-1][1][2]
        next_left, next_right = following[0][1][0], following[-1][1][2]
        height = median(g[1][3] - g[1][1] for g in line)
        width = median(g[1][2] - g[1][0] for g in line)
        delta = following[0][3] - line[0][3]
        if (not .55 * height <= delta <= 1.8 * height or box[2] - right > width + 2.5
                or min(abs(left - next_left), abs((left + right - next_left - next_right) / 2)) > 2):
            return False
    return True


def _proof(raw, item, readings):
    """All comparisons are local. Never emit a reconstructed value or assign a scheme."""
    engines, spaces, obstacles, extent = readings
    if item.suspended or not _bounds(item, extent, obstacles):
        return "boundary_review"
    if len(item.anchors) < 3:
        return "anchor_review"
    for text, box in item.anchors:
        lines = [glyphs._read(chars, box, strict=True) for chars in engines]
        if (not any(c.isalnum() for c in text) or not _agree(*lines)
                or glyphs._string(lines[0]) != glyphs._letters(text)):
            return "anchor_review"
    present = []
    for text, box in item.fields:
        lines = [glyphs._read(chars, box, strict=True) for chars in engines]
        if not _agree(*lines, field=True):
            return "glyph_review"
        value = glyphs._string(lines[0])
        if value != glyphs._letters(text):
            return "glyph_review"
        if value:
            present.append((text, box, lines))
    if len(present) != 1:
        return "column_review"
    text, box, lines = present[0]
    if text != raw:
        return "projection_review"
    parts = tuple("".join(g[0] for g in line) for line in lines[0])
    if len(parts) == 1:
        if any(_inside(box, x, y) for x, y in spaces):
            return "spacing_review"
        return "continuous"
    if (any(_inside(box, x, y) for x, y in spaces) or parts != tuple(raw.split(" "))
            or not all(_aligned(engine, box) for engine in lines)):
        return "spacing_review"
    return "wrapped"


def _compare(raw, cfg, rows, targets, positions):
    import pdfplumber
    import pymupdf

    pages = PINS[cfg["source_key"]][0]
    with pdfplumber.open(BytesIO(raw)) as pdf, pymupdf.open(stream=raw, filetype="pdf") as doc:
        _require(0 < len(pdf.pages) == len(doc) <= 180 and (pages is None or len(doc) == pages))
        found = _memberships(pdf, cfg, rows, positions)
        pending = defaultdict(list)
        for i in targets:
            for item in found[i]:
                pending[item.page].append((i, item))
        evidence = defaultdict(list)
        for page_number, physical in pending.items():
            _require(1 <= page_number <= len(doc))
            page = pdf.pages[page_number - 1]
            readings = _page(page, doc[page_number - 1])
            for i, item in physical:
                status = _proof(rows[i]["identifier_field_raw"], item, readings)
                evidence[i].append(status)
            page.close()
    _require(targets.keys() == evidence.keys() and all(len(evidence[i]) == len(found[i]) for i in targets))
    result = Counter()
    for i, potential in targets.items():
        statuses = set(evidence[i])
        outcome = statuses.pop() if len(statuses) == 1 else "repeat_review"
        result[potential, outcome] += 1
    return result


AGREEMENT = ("continuous", "wrapped")
REVIEW = ("boundary_review", "anchor_review", "glyph_review", "column_review", "projection_review",
          "spacing_review", "repeat_review")
WIRE = tuple((potential, outcome) for potential in (False, True) for outcome in AGREEMENT + REVIEW)


def _inspect(raw):
    digest = companies.digest(raw)
    cfg, = (s for s in _sources() if s["sha256"] == digest)
    _bytes(cfg, raw)
    return _compare(raw, cfg, *_projection(raw, cfg))


def _worker():
    import resource
    import stat

    fd = int(sys.argv[1])
    _require(fd > 2 and stat.S_ISFIFO(os.fstat(fd).st_mode))
    os.set_inheritable(fd, False)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_AS, (1536 * 1024**2, 1536 * 1024**2))
    resource.setrlimit(resource.RLIMIT_CPU, (150, 150))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    counts = _inspect(sys.stdin.buffer.read(MAX_BYTES + 1))
    _require(counts.keys() <= set(WIRE))
    _require(os.write(fd, bytes(counts[key] for key in WIRE)) == len(WIRE))


def _isolated(raw):
    # No parser messages, document labels, credentials or file paths
    # on the result channel. The entire result fits a single pipe write.
    read, write = os.pipe()
    try:
        with os.fdopen(write, "wb"):
            task = subprocess.run(
                [sys.executable, "-IB", str(Path(__file__).resolve()), str(write)],
                input=raw, pass_fds=(write,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1"},
                timeout=180, check=False,
            )
        _require(task.returncode == 0)
        data = os.read(read, len(WIRE) + 1)
        return Counter(dict(zip(WIRE, data, strict=True)))
    finally:
        os.close(read)


def _one(store, originals, cfg, n, candidates):
    try:
        digest = cfg["sha256"]
        raw = originals[digest] if digest in originals else store.read_digest_verified(digest)
        _bytes(cfg, raw)
        result = _isolated(raw)
        _require(isinstance(result, Counter) and result.keys() <= set(WIRE)
                 and all(type(count) is int and count >= 0 for count in result.values())
                 and result.total() == n and sum(result[True, k] for k in AGREEMENT + REVIEW) == candidates)
        return result, True
    except (Exception, SystemExit):
        return Counter({(False, "input_review"): n - candidates, (True, "input_review"): candidates}), False


def _evidence(agreed):
    """Two conservative lower bounds. Always keep eleven unallocated, even at either extreme."""
    if agreed >= 20:
        return dict(text_minimum=20, pooled=11)
    if FIXED["unresolved"] - agreed >= 20:
        return dict(review_minimum=20, pooled=11)
    return dict(text_minimum=10, review_minimum=10, pooled=11)


def _protect(results, all_read):
    _require(results.total() == FIXED["unresolved"] and all(
        type(n) is int and n >= 0 and type(potential) is bool and k in AGREEMENT + REVIEW + ("input_review",)
        for (potential, k), n in results.items()))
    blocked = sum(results[p, "input_review"] for p in (False, True))
    _require(all_read == (blocked == 0))
    candidates = sum(n for (p, _), n in results.items() if p)
    supported = sum(results[True, k] for k in AGREEMENT)
    # This entire subpopulation is below the release threshold. Even a
    # zero confirmation must be indistinguishable from a positive result.
    _require(0 <= supported <= candidates < MIN_GROUP == 10)
    agreed = sum(results[p, k] for p in (False, True) for k in AGREEMENT)
    return dict(FIXED, status="compared" if all_read else "partial",
                literal_support=None, evidence=_evidence(agreed))


def valid(report):
    if (type(report) is not dict or report.keys() != FIXED.keys() | {"status", "evidence", "literal_support"}
            or any(type(report[k]) is not type(v) or report[k] != v for k, v in FIXED.items())
            or report["status"] not in ("compared", "partial") or report["literal_support"] is not None):
        return False
    counts = report["evidence"]
    return (type(counts) is dict and counts in [_evidence(n) for n in (0, 15, 31)]
            and all(type(n) is int and n >= MIN_GROUP for n in counts.values())
            and sum(counts.values()) == FIXED["unresolved"])


def complete(report):
    return valid(report) and report["status"] == "compared"


def run(store, current, groups, report, *, originals=None):
    """Borrow the verified groups read-only. Reuse an optional digest-to-bytes cache, never populate it."""
    previous = logging.root.manager.disable
    stage = "population"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            population = _population(current, groups, report)
            stage = "evidence"
            copies = {} if originals is None else originals
            results = Counter()
            all_read = True
            for cfg, n, candidates in population:
                proof, checked = _one(store, copies, cfg, n, candidates)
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
        _worker()
    except (Exception, SystemExit):
        raise SystemExit(2) from None
