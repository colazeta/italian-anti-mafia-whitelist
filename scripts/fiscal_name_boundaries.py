"""Read-only perimeter and anchor checks for existing holds. Never produce a name or a release."""
from collections import Counter, defaultdict
from contextlib import closing, redirect_stderr, redirect_stdout
from io import BytesIO
import json
import logging
import math
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import fiscal_name_evidence as selected
import fiscal_residual_names as prior
from white_list_archive.parsers.multi_prefecture_tables import _clean, _iso_date
from white_list_archive.publishing import companies
from white_list_archive.publishing.public_contract import public_record
from white_list_archive.semantic.fiscal_audit import key

MC = selected.MACERATA
BA = "bari-applicants"
RE = prior.REGGIO
PINS = {
    MC: (1733039, 8, "8cdde537291dfbf2203a49ab21a6a4ba1f31526104d7bd152b02213f6ccced8e"),
    **{k: prior.PINS[k] for k in (BA, "avellino-listed", "avellino-applicants", RE)},
}
CONFIGS = {
    MC: "2943d83d599395d80040c9821a7bfef0dcb91fb14fc3b82579d197757b33f3af",
    BA: "9c306c19df50339bf148206b3cd37fc113521217a6227f70def0593269c7cca9",
    "avellino-listed": "ff845bf72f31279bcf99062fddc0275836b81181719ba17f7e9437878376a6b8",
    "avellino-applicants": "98e99bad90465b760e5d8333fb778e01387ddde44478274a87a5230136813c14",
}
# Baseline from protected job 162200227218. No outcome is a release decision.
BASELINE = {
    MC: {"missing_boundary": 8},
    BA: {"missing_boundary": 1},
    "avellino-listed": {"csv_prefix": 1, "anchor_disagreement": 1},
    "avellino-applicants": {"csv_prefix": 2},
    RE: {"embedded_value": 2, "anchor_disagreement": 1},
}


def _require(ok):
    if not ok:
        raise ValueError("Unbound name geometry")


def _frame(other, third):
    left, bottom, right, top = third.get_bbox()
    _require(not other.rotation and not third.get_rotation()
             and abs(right - left - other.rect.width) <= 0.5
             and abs(top - bottom - other.rect.height) <= 0.5)


def _vector(segments, vertical, position, start, end):
    """Cover the actual interval with collinear rules. No help from neighbouring rows."""
    pieces = []
    for x, y, right, bottom in segments:
        a, b, low, high = (x, right, y, bottom) if vertical else (y, bottom, x, right)
        if a == b and abs(a - position) <= 0.5:
            low, high = sorted((low, high))
            if min(end, high) > max(start, low):
                pieces.append((low, high))
    if not pieces:
        return "clear"
    cursor = start
    for a, b in sorted(pieces):
        if a > cursor + 0.5:
            break
        cursor = max(cursor, b)
    return "continuous" if cursor >= end - 0.5 else "partial"


def _pixels(samples, width, height, vertical):
    # A border requires dark ink throughout its length. An isolated mark cannot close it.
    _require(width > 0 and height > 0 and len(samples) == width * height)
    if vertical:
        ink = [min(samples[i:i+width]) < 160 for i in range(0, len(samples), width)]
    else:
        ink = [min(samples[i::width]) < 160 for i in range(width)]
    return "continuous" if all(ink) else "partial" if any(ink) else "clear"


def _render(other, third, vertical, position, start, end):
    """Two independent rasterizers. Render only a 1 pt strip, excluding 2 pt at the corners."""
    import fitz
    start += 2
    end -= 2
    a, b = position - 0.5, position + 0.5
    x, y, right, bottom = (a, start, b, end) if vertical else (start, a, end, b)
    width, height = third.get_size()
    _require(0 <= x < right <= min(width, other.rect.width)
             and 0 <= y < bottom <= min(height, other.rect.height) and 1 < end-start < 2000)
    pix = other.get_pixmap(clip=fitz.Rect(x, y, right, bottom), dpi=576, colorspace=fitz.csGRAY,
                           alpha=False, annots=False)
    mu = _pixels(pix.samples, pix.width, pix.height, vertical)
    crop = x, height - bottom, width - right, y
    with closing(third.render(scale=8, crop=crop, grayscale=True, draw_annots=False, may_draw_forms=False)) as bmp:
        with bmp.to_pil() as image:
            _require(image.mode == "L")
            independent = _pixels(image.tobytes(), image.width, image.height, vertical)
    return mu, independent


def _side(vectors, rasters):
    if rasters[0] != rasters[1]:
        return "render_disagreement"
    if rasters[0] == "continuous":
        return "supported" if set(vectors) == {"continuous"} else "raster_only"
    if rasters[0] == "clear":
        return "gap" if set(vectors) == {"clear"} else "vector_only"
    return "interrupted"


def _opening(sides):
    missing = [i for i, status in enumerate(sides) if status == "gap"]
    if len(missing) > 1:
        return "multiple_open_edges"
    if missing:
        return ("outside_open", "inside_open", "horizontal_open", "horizontal_open")[missing[0]]
    if "render_disagreement" in sides or "vector_only" in sides:
        return "render_review"
    if "interrupted" in sides:
        return "interrupted_rule"
    return "raster_outline" if "raster_only" in sides else "grid_disagreement"


def _perimeter(table, other, third, band):
    left, top, right, bottom = band
    # PDFMiner geometry is a separate signal, not proof of actual paint.
    miner = [(e["x0"], e["top"], e["x1"], e["bottom"]) for e in table.page.edges
             if e["orientation"] in ("v", "h")]
    mu = list(selected._segments(other))
    sides = []
    for edge in ((True, left, top, bottom), (True, right, top, bottom),
                 (False, top, left, right), (False, bottom, left, right)):
        vectors = [_vector(segments, *edge) for segments in (miner, mu)]
        sides.append(_side(vectors, _render(other, third, *edge)))
    return _opening(sides), sides


def _boundary(source, table, boxes, cells, other, third):
    """Only the physical anchors may be read. An open or shared area is never a text source."""
    anchors = (4, 5, 6) if source == MC else (4, 16)
    _require(not cells[0] and (not boxes[0] or not boxes[anchors[-1]]))
    _frame(other, third)
    if not all(boxes[i] for i in anchors):
        _require(source == BA)
        return "anchor_open", []
    reading = selected._diagnose(other, boxes, cells, 0, anchors, table)
    if source == MC:
        _require(reading == ("missing_boundary", "no_enclosure", "side_unproven"))
    if reading.diagnostic != "no_enclosure":
        if reading.diagnostic in {"multiple_bands", "multiple_boxes", "column_span", "vertical_offset",
                                  "incomplete_box"}:
            return "shared_or_offset", []
        return "anchor_review", []
    edges = sorted({cell[0] for cell in table.cells})
    _, top, _, bottom = boxes[anchors[-1]]
    left, right = edges[:2]
    _require(all(math.isfinite(x) for x in (left, top, right, bottom)))
    if left < 0.5 or top < 0.5 or right-left <= 5 or bottom-top <= 5:
        return "margin_review", []
    return _perimeter(table, other, third, (left, top, right, bottom))


def _reference(row, locator):
    fields = row["source_fields"]
    return (locator, row["registered_office"], row["secondary_office"], row["identifier_field_raw"],
            tuple(fields["listing_date_raw_variants"]), tuple(fields["expiry_date_raw_variants"]),
            row["outcome_raw"])


def _macerata_index(rows, targets):
    """A code, dates, offices and status can still recur. Require exact page AND section."""
    references = Counter()
    wanted = {}
    for row in rows:
        for location in row["source_fields"]["physical_locators"]:
            address = _reference(row, location)
            references[address] += 1
            if row["source_row_ordinal"] in targets:
                _require(not row["name"] and row["capture_sha256"] == selected.MC_SHA
                         and row["outcome_raw"] == row["source_fields"]["in_aggiornamento"])
                wanted[address] = row
    _require(references.total() == 2150 and len(wanted) == 13
             and all(references[address] == 1 for address in wanted))
    return wanted


def _macerata(raw, rows, targets, pdfium):
    wanted = _macerata_index(rows, targets)
    sections, counts, checks = [], Counter(), defaultdict(list)
    _require(len(pdfium) == 50)
    for p, cells, boxes, other, table in selected._facts(raw, [None] * 50, True):
        _require(len(cells) == 8)
        if cells[0].upper().startswith("SEZIONE ") and not any(cells[1:]):
            sections.append(cells[0])
            continue
        if not selected.macerata_tables._DATE.fullmatch(cells[5]):
            continue
        counts[p] += 1
        ref = (f"page {p}; {sections[-1]}", cells[1], cells[3], cells[4], (cells[5],),
               (cells[6],) if cells[6] else (), cells[7])
        if ref not in wanted:
            continue
        row = wanted.pop(ref)
        _require(not cells[0] and _iso_date(cells[5]) == row["observed_listing_date"]
                 and _iso_date(cells[6]) == row["observed_expiry_date"])
        with closing(pdfium[p-1]) as third:
            checks[row["record_locator"]].append(_boundary(MC, table, boxes, cells, other, third))
    _require(not wanted and len(checks) == 8 and tuple(sections) == selected.macerata_tables._EXPECTED_SECTIONS
             and tuple(counts[i] for i in range(1, 51)) == selected.macerata_tables._EXPECTED_LISTED_PAGE_ROWS)
    return checks


def _bari(raw, targets, pdfium):
    row, = targets.values()
    _require(row["source_row_ordinal"] == 1 and not row["name"] and len(pdfium) == 14)
    results = []
    for p, cells, boxes, other, table in selected._facts(raw, [None] * 14, True):
        if (len(cells) != 18 or cells[4] != row["identifier_field_raw"]
                or [cells[16]] != row["source_fields"]["application_date_raw_variants"]):
            continue
        _require(p == 1 and cells[2] == row["registered_office"]
                 and _iso_date(cells[16]) == row["application_date"] and cells[17] == row["outcome_raw"])
        with closing(pdfium[p-1]) as third:
            results.append(_boundary(BA, table, boxes, cells, other, third))
    _require(len(results) == 1)
    return {row["record_locator"]: results}


def _generated_separator(text, box, first, last):
    """Detect PDFium-inserted spacing, with no removal of anything printed in the PDF."""
    import pypdfium2 as pdfium
    if not hasattr(pdfium.raw, "FPDFText_IsGenerated") or len(last) <= len(first):
        return False
    left, bottom, right, top = box
    complete, physical = [], []
    for i in range(text.count_chars()):
        x, y, u, v = text.get_charbox(i)
        if not (left <= (x+u)/2 < right and bottom <= (y+v)/2 < top):
            continue
        token = chr(pdfium.raw.FPDFText_GetUnicode(text, i))
        generated = pdfium.raw.FPDFText_IsGenerated(text, i)
        if generated == 1 and token.isspace() and x == u and y == v:
            complete.append(token)
        elif generated == 0 and left <= x < u <= right and bottom <= y < v <= top:
            complete.append(token)
            physical.append(token)
        else:
            return False
    return "".join(complete) == last and "".join(physical) == first


def _callback(witness, *args, **kwargs):
    if witness is not None:
        try:
            return witness.bind(*args, **kwargs)
        except (Exception, SystemExit):
            # A missing callback invalidates the optional evidence only.
            return None


def _compare(other, third, fields, callback=None):
    """Third literal reading of anchors only. Do not trim, reformat or select a winner."""
    _frame(other, third)
    x0, _, _, y1 = third.get_bbox()
    diagnoses, readings = set(), []
    with closing(third.get_textpage()) as text:
        for first, box in fields:
            if not first or not box:
                return "anchor_unproved"
            left, top, right, bottom = box
            _require(0 <= left < right <= other.rect.width and 0 <= top < bottom <= other.rect.height)
            second = other.get_textbox(box)
            clip = x0 + left, y1 - bottom, x0 + right, y1 - top
            last = text.get_text_bounded(*clip, errors="strict")
            if callback is not None:
                readings.append((first, box, second, last))
            if not second or not last:
                diagnoses.add("empty_view")
            elif first == second == last:
                continue
            elif first == last:
                diagnoses.add("third_matches_first")
            elif second == last:
                diagnoses.add("third_matches_second")
            elif _generated_separator(text, clip, first, last):
                diagnoses.add("generated_spacing" if first == second else "glyphs_only_review")
            elif first == second:
                diagnoses.add("third_disagrees")
            else:
                diagnoses.add("three_different")
        if callback is not None:
            try:
                callback(other, third, text, tuple(readings))
            except (Exception, SystemExit):
                # Never replace the original diagnosis with a callback error.
                pass
    if len(diagnoses) > 1:
        return "multiple_anchor_issues"
    return next(iter(diagnoses), "three_exact")


def _terminal_edge(other, third, span, start, end, page_width):
    """Only exterior whitespace may extend past the applicants' last column."""
    _frame(other, third)
    x0, _, x1, _ = third.get_bbox()
    widths = (other.rect.width, x1 - x0, page_width)
    _require(all(math.isfinite(width) and width > start for width in widths)
             and max(widths) - min(widths) <= 0.5)
    physical = min(end, *widths)
    # A date touching or crossing the end is not a complete anchor.
    if not start <= span["x0"] < span["x1"] < physical:
        return None
    return physical


def _avellino_probe(layout, words, other, third, codes, dates, day, bounds, row, page_width=None, geometry=None,
                    callback=None):
    index = prior.aligned_index(codes, dates, day)
    if index is None:
        return "alignment_ambiguous"
    code = codes[index]
    if code["text"] != companies._identifier(row) or row["identifier_field_raw"] != code["text"]:
        return "anchor_unproved"
    low, high = bounds
    fields = []
    for span, column, expected in ((code, 1, code["text"]),
                                    (day, -2 if layout is prior.avellino._LISTED else -1, day["value"])):
        _, start, end = layout.columns[column]
        if not (start <= span["x0"] < span["x1"] <= end and low <= span["top"] < span["bottom"] <= high):
            return "band_edge"
        literal = prior.avellino._text_in_band(words, start, end, low, high)
        if literal != expected:
            return "full_band_differs"
        if layout is prior.avellino._APPLICANTS and column == -1:
            # First read the *whole configured band* above. Do not lose a
            # second token by intersecting the nominal box with the page.
            width = other.rect.width if page_width is None else page_width
            nominal = end
            end = _terminal_edge(other, third, span, start, end, width)
            if end is None:
                return "band_edge"
            if prior.avellino._text_in_band(words, start, end, low, high) != literal:
                return "full_band_differs"
            if geometry is not None and nominal > other.rect.width:
                geometry.add("outside_page")
        fields.append((literal, (start, low, end, high)))
    return _compare(other, third, fields, callback)


def _avellino(raw, source, rows, targets, pdfium, geometry, witness=None):
    import fitz
    import pdfplumber
    av = prior.avellino
    listed = source == "avellino-listed"
    layout = av._LISTED if listed else av._APPLICANTS
    stamp = "observed_expiry_date" if listed else "application_date"
    addresses = Counter((r["identifier_field_raw"], r[stamp]) for r in rows)
    _, left, right = layout.columns[1]
    result, ordinal = {}, 0
    with pdfplumber.open(BytesIO(raw)) as pdf, fitz.open(stream=raw, filetype="pdf") as doc:
        _require(len(pdf.pages) == len(doc) == len(pdfium) == layout.page_count)
        for p, page in enumerate(pdf.pages):
            other = doc[p]
            prior._space(page, other)
            words = page.extract_words(use_text_flow=False, keep_blank_chars=False, x_tolerance=2, y_tolerance=3)
            dates = sorted((d for d in av._date_spans(words) if layout.anchor_x_min <= d["x0"] < layout.anchor_x_max),
                           key=lambda d: d["top"])
            codes = [w for w in words if left <= w["x0"] < right
                     and re.fullmatch(r"[0-9]{11}|[A-Z0-9]{16}", w["text"])]
            for day, bounds in zip(dates, av._row_bounds(dates, page.height), strict=True):
                ordinal += 1
                if ordinal not in targets:
                    continue
                row = targets[ordinal]
                address = av._text_in_band(words, left, right, *bounds), _iso_date(day["value"])
                _require(address == (row["identifier_field_raw"], row[stamp]) and addresses[address] == 1)
                alternate = [dict(x0=x, top=y, x1=u, bottom=v, text=t)
                             for x, y, u, v, t, *_ in other.get_text("words", sort=True)]
                baseline = prior._avellino_line(row, layout, words, alternate, codes, dates, day, bounds)
                callback = _callback(witness, source, page, baseline, alternate=alternate)
                with closing(pdfium[p]) as third:
                    control = _avellino_probe(layout, words, other, third, codes, dates, day,
                                              bounds, row, page.width, geometry, callback)
                result[row["record_locator"]] = (baseline, control)
            page.close()
    _require(ordinal == len(rows))
    return result


def _reggio(raw, targets, pdfium, witness=None):
    import fitz
    import pdfplumber
    result = {}
    with pdfplumber.open(BytesIO(raw)) as pdf, fitz.open(stream=raw, filetype="pdf") as doc:
        _require(len(pdf.pages) == len(doc) == len(pdfium) == 47)
        for (p, r), (name, stamp) in targets.items():
            page, other = pdf.pages[p-1], doc[p-1]
            prior._space(page, other)
            table = page.find_tables()[0]
            raw_row = table.extract()[r-1]
            cells, boxes = list(map(_clean, raw_row)), table.rows[r-1].cells
            _require(len(cells) == len(boxes) == 9 and cells[0] == name and name and prior._date(cells[4]) == stamp)
            baseline = prior._documentary_read(other, boxes, cells, 4)
            callback = _callback(witness, RE, page, baseline, table=table)
            with closing(pdfium[p-1]) as third:
                control = _compare(other, third, [(raw_row[4], boxes[4])], callback)
            result[p, r] = (baseline, control)
            page.close()
    return result


def _registry(path):
    body = Path(path).read_bytes()
    _require(companies.digest(body) == prior.REGISTRY)
    rows = defaultdict(list)
    for r in json.loads(body)["records"]:
        if r["source_key"] in CONFIGS:
            rows[r["source_key"]].append(r)
    return rows


def _historic(item, rows):
    source = item["source_key"]
    configs = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    cfg, = (s for s in configs if s["source_key"] == source)
    _require(prior._digest(cfg) == CONFIGS[source] and key(cfg) == key(item) and cfg["sha256"] == item["sha256"]
             and len(rows) == item["presences"]
             and all(key(r) == key(item) and r["capture_sha256"] == item["sha256"] for r in rows))
    vacant = selected._target if source == MC else prior._vacant
    targets = {r["source_row_ordinal"]: r for r in rows if vacant(r)}
    _require(len(targets) == PINS[source][1])
    return cfg, targets


def _replay(raw, cfg, rows):
    from white_list_archive.publishing import public_national_registry as registry
    # The reviewed parser requires a filesystem Path. No file survives the protected read.
    with TemporaryDirectory() as root:
        path = Path(root) / "document.pdf"
        path.write_bytes(raw)
        batch = registry._parse_source(path, cfg)
        registry._validate_batch(cfg, batch)
        _require([public_record(r) for r in batch.records] == rows)


def _review(source, raw, rows, targets, geometry=None, witness=None):
    import pypdfium2 as pdfium
    with closing(pdfium.PdfDocument(raw)) as doc:
        if source == MC:
            checks = _macerata(raw, rows, targets, doc)
        elif source == BA:
            checks = _bari(raw, targets, doc)
        else:
            anchors = (_reggio(raw, targets, doc, witness) if source == RE
                       else _avellino(raw, source, rows, targets, doc, geometry, witness))
            _require(len(anchors) == PINS[source][1] and Counter(v[0] for v in anchors.values()) == BASELINE[source])
            return dict(anchors=Counter(c for _, c in anchors.values()),
                        disagreements=Counter(c for b, c in anchors.values() if b == "anchor_disagreement"))
    cards, occurrences, sides = Counter(), Counter(), Counter()
    for probes in checks.values():
        codes = set()
        for code, edges in probes:
            _require(len(edges) in (0, 4))
            codes.add(code)
            occurrences[code] += 1
            sides.update(edges)
        _require(codes)
        cards[next(iter(codes)) if len(codes) == 1 else "repeat_disagreement"] += 1
    _require(cards.total() == PINS[source][1] and occurrences.total() == (13 if source == MC else 1))
    return dict(boundary_cards=cards, boundary_occurrences=occurrences, sides=sides)


def _audit(store, path, current, supplement, witness=None):
    try:
        groups = _registry(path)
    except (Exception, SystemExit):
        groups = {}
    totals = defaultdict(Counter)
    unverified, geometry = {}, set()
    for source, (size, _, digest) in PINS.items():
        gate = "selection"
        try:
            item, = (s for s in current if s["source_key"] == source)
            _require(prior._digest(item) == digest)
            if source == RE:
                gate = "documentary_link"
                rows = [r for r in supplement if r["source_key"] == RE]
                targets = prior._documentary_targets(item, rows)
            else:
                gate = "registry"
                rows = groups[source]
                cfg, targets = _historic(item, rows)
            gate = "original"
            raw = store.read_digest_verified(item["sha256"])
            _require(len(raw) == size and companies.digest(raw) == item["sha256"])
            if source != RE:
                gate = "replay"
                _replay(raw, cfg, rows)
            gate = "physical"
            report = _review(source, raw, rows, targets, geometry, witness)
            for k, values in report.items():
                totals[k].update(values)
        except (Exception, SystemExit):
            unverified[source] = gate
    missing = sum(PINS[k][1] for k in unverified)
    expected = sum(n for _, n, _ in PINS.values())
    reviewed = totals["boundary_cards"].total() + totals["anchors"].total()
    _require(reviewed + missing == expected)
    if unverified.keys() & {MC, BA}:
        for key_name in ("boundary_cards", "boundary_occurrences", "sides"):
            totals[key_name].clear()
    if unverified.keys() - {MC, BA}:
        totals["anchors"].clear()
        totals["disagreements"].clear()
    # Pool results by method. Never emit a row, authority-level diagnostic, glyph, location or digest.
    return dict(expected=expected, reviewed=reviewed, unverified=missing, blocked=unverified,
                boundary_cards=dict(totals["boundary_cards"]), boundary_occurrences=dict(totals["boundary_occurrences"]),
                sides=dict(totals["sides"]), anchors=dict(totals["anchors"]),
                disagreements=dict(totals["disagreements"]), approvals=0, publications=0,
                terminal_margin_outside_page="outside_page" in geometry if totals["anchors"] else None)


def run(store, path, current, supplement, *, witness=None):
    previous = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            return _audit(store, path, current, supplement, witness)
    finally:
        logging.disable(previous)
