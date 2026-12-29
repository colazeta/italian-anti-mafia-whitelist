"""Private checks on two selected PDFs. No transfer from peers or previous editions."""
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO
import json
import logging
import math
import os
from pathlib import Path
import re
from typing import NamedTuple

from residual_review import detail
from white_list_archive.parsers import cagliari_tables, december_pairs, macerata_tables
from white_list_archive.parsers.multi_prefecture_tables import _clean, _iso_date
from white_list_archive.publishing import companies, presences, small_positions, source_positions
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.publishing.source_positions import literal

FOLDER = Path("data/publication")
MACERATA = "macerata-listed"
CAGLIARI = "cagliari-listed"
MC_SHA = "7b1518847ea0bcc6bd76bd354ded1ae0e0cc7e7092cb9b7077dbcc689bfe1bce"


class _Hold(ValueError):
    """Fixed, nonidentifying labels only. Never include a parser or provider message."""


def _target(record):
    """Reconstruct only the vacant card and bind its complete approved fingerprint."""
    key, day, ordinal = (record[k] for k in ("source_key", "reference_date", "source_row_ordinal"))
    status, listed, expiry, application, sections = detail(record)
    card = dict(position=f"{key}/{day}/{ordinal}", name="", form="", identifier="", source_codes=[],
                status=status, status_text=status, listed=listed, expiry=expiry,
                application=application, sections=list(sections))
    if key == CAGLIARI:
        return small_positions.confirmed_cagliari(key, day, card, companies)
    if key == MACERATA:
        pin = small_positions.APPROVED.get((key, day, ordinal))
        return bool(pin and companies.digest(companies.encode(dict(card, form=pin[0]))) == pin[1])
    return False


def _literal_result(value):
    if not value:
        return "blank_both"
    if literal(value, companies) is None:
        return "field_hold"
    return "literal_agreement"


def _reading(second, boxes, cells, name, anchors):
    """Use a second text engine within the original grid, rejecting merged row boundaries."""
    anchor = boxes[anchors[-1]]
    if not anchor or not boxes[name]:
        return "missing_boundary"
    for column in (name, *anchors):
        box = boxes[column]
        if (not box or box[0] >= box[2] or box[1] >= box[3]
                or abs(box[1] - anchor[1]) > 0.5 or abs(box[3] - anchor[3]) > 0.5):
            return "unequal_boundary"
        if _clean(second.get_textbox(box)) != cells[column]:
            return "name_disagreement" if column == name else "anchor_disagreement"
    return _literal_result(cells[name])


class _Reading(NamedTuple):
    outcome: str
    diagnostic: str
    perimeter: str


def _segments(page):
    """Only drawn lines, stroked rectangles and thin filled rules. No extrapolation."""
    for path in page.get_drawings():
        stroke = "s" in path["type"] and path.get("stroke_opacity", 1)
        fill = "f" in path["type"] and path.get("fill_opacity", 1)
        for item in path["items"]:
            if item[0] == "l" and stroke:
                yield (*item[1], *item[2])
            elif item[0] == "re":
                x, y, right, bottom = item[1]
                if stroke:
                    yield x, y, right, y
                    yield x, bottom, right, bottom
                    yield x, y, x, bottom
                    yield right, y, right, bottom
                elif fill and 0 < bottom - y <= 1:
                    yield x, (y + bottom) / 2, right, (y + bottom) / 2
                elif fill and 0 < right - x <= 1:
                    yield (x + right) / 2, y, (x + right) / 2, bottom


def _perimeter(page, band):
    """Diagnostic only. A compatible outline cannot create a missing name cell."""
    left, top, right, bottom = band
    horizontal, vertical = [], []
    for x, y, u, v in _segments(page):
        if y == v:
            horizontal.append((min(x, u), max(x, u), y))
        elif x == u:
            vertical.append((min(y, v), max(y, v), x))

    def covered(lines, start, end, position):
        for a, b, where in sorted(lines):
            if abs(position - where) <= 0.5 and a <= start + 0.5:
                start = max(start, b)
        return start >= end - 0.5

    if not all(covered(vertical, top, bottom, x) for x in (left, right)):
        return "side_unproven"
    upper, lower = (covered(horizontal, left, right, y) for y in (top, bottom))
    if upper and lower:
        return "four_rules"
    if not upper and not lower:
        return "both_rules_unproven"
    return "bottom_unproven" if upper else "top_unproven"


def _field_reason(value):
    """Never split an ambiguous field or change the spelling."""
    if value.startswith(("-", "+", "=", "@")):
        return "csv_prefix"
    if source_positions.BLOCK.search(value):
        return "embedded_value"
    folded = companies._fold(value)
    if re.search(r"\bVIA\b", folded):
        return "address_clue"
    if value.isprintable() and source_positions.edition_form(value, companies) is not None:
        return "whole_form_review"
    if source_positions.MIXED.search(folded):
        return "mixed_field"
    return "syntax_hold"


def _blank_reason(page, box):
    """Image signal only, within a proven exclusive rectangle."""
    import fitz
    clip = fitz.Rect(box) + (2, 2, -2, -2)
    if clip.is_empty or clip.width * clip.height > 250_000:
        return "blank_unverified"
    image = page.get_pixmap(clip=clip, dpi=144, colorspace=fitz.csGRAY, alpha=False)
    return "blank_ink_review" if min(image.samples) < 160 else "blank_no_dark_marks"


def _diagnose(second, boxes, cells, name, anchors, table):
    """Only read an exclusive name rectangle. Never crop text from a shared area."""
    edges = sorted({box[0] for box in table.cells}) + [table.bbox[2]]
    if (len(edges) != len(cells) + 1 or len(boxes) != len(cells)
            or any(not math.isfinite(x) or x < 0 or x > second.rect.width for x in edges)
            or any(b - a <= 1 for a, b in zip(edges, edges[1:]))):
        raise _Hold("Column geometry")
    if not all(boxes[c] for c in anchors):
        return _Reading("missing_boundary", "anchor_open", "unverified")
    _, top, _, bottom = boxes[anchors[-1]]
    if not (0 <= top and top + 1 < bottom <= second.rect.height):
        raise _Hold("Row geometry")

    def aligned(box, c):
        target = (edges[c], top, edges[c + 1], bottom)
        return all(abs(a - b) <= 0.5 for a, b in zip(box, target, strict=True))

    for c in anchors:
        if not aligned(boxes[c], c) or boxes[c] not in table.cells:
            return _Reading("unequal_boundary", "anchor_span", "unverified")
        if not cells[c] or _clean(second.get_textbox(boxes[c])) != cells[c]:
            return _Reading("anchor_disagreement", "anchor_unconfirmed", "unverified")

    left, right = edges[name:name + 2]
    perimeter = _perimeter(second, (left, top, right, bottom))
    overlaps = [box for box in table.cells if min(right, box[2]) - max(left, box[0]) > 0.5
                and min(bottom, box[3]) - max(top, box[1]) > 0.5]
    outcome = "unequal_boundary" if boxes[name] else "missing_boundary"
    if not overlaps:
        return _Reading(outcome, "no_enclosure", perimeter)
    if len(overlaps) != 1:
        return _Reading(outcome, "multiple_boxes", perimeter)
    box, = overlaps
    if box[0] < left - 0.5 or box[2] > right + 0.5:
        return _Reading(outcome, "column_span", perimeter)
    if box[1] < top - 0.5 or box[3] > bottom + 0.5:
        # A tall box alone is not evidence that it covers a second record.
        a = boxes[anchors[-1]]
        shared = (box[1] <= top and box[3] >= bottom and box[0] == left and box[2] == right
                  and any(x == a[0] and u == a[2] and (v <= top or y >= bottom)
                          and box[1] <= y < v <= box[3] for x, y, u, v in table.cells))
        return _Reading(outcome, "multiple_bands" if shared else "vertical_offset", perimeter)
    if box != boxes[name] or not aligned(box, name):
        return _Reading(outcome, "incomplete_box", perimeter)
    if _clean(second.get_textbox(box)) != cells[name]:
        return _Reading("name_disagreement", "name_disagreement", perimeter)
    outcome = _literal_result(cells[name])
    diagnostic = outcome
    if outcome == "field_hold":
        diagnostic = _field_reason(cells[name])
    elif outcome == "blank_both" and perimeter == "four_rules":
        diagnostic = _blank_reason(second, box)
    return _Reading(outcome, diagnostic, perimeter)


def _pdf(store, digest):
    try:
        return store.read_digest_verified(digest)
    except Exception:
        raise _Hold("Archive readback") from None


def _facts(raw, expected, single_table=False):
    import fitz
    import pdfplumber
    with pdfplumber.open(BytesIO(raw)) as first, fitz.open(stream=raw, filetype="pdf") as second:
        if len(first.pages) != len(expected) or len(second) != len(expected):
            raise _Hold("Page count")
        for i, page in enumerate(first.pages):
            other = second[i]
            if (other.rotation or abs(other.rect.width - float(page.width)) > 0.5
                    or abs(other.rect.height - float(page.height)) > 0.5):
                raise _Hold("Coordinate space")
            count = 0
            tables = page.find_tables()
            if single_table and len(tables) != 1:
                raise _Hold("Table count")
            for table in tables:
                for cells, row in zip(table.extract(), table.rows, strict=True):
                    count += 1
                    yield i + 1, [_clean(c) for c in cells], row.cells, other, table
            if count != expected[i] and expected[i] is not None:
                raise _Hold("Grid count")
            page.close()


def _summarise(groups, expected):
    if len(groups) != expected or any(not results for results in groups.values()):
        raise _Hold("Incomplete name evidence")
    counts, checks, perimeters = Counter(), Counter(), Counter()
    for readings in groups.values():
        outcomes = {r.outcome for r in readings}
        counts[readings[0].outcome if len(outcomes) == 1 else "repeat_disagreement"] += 1
        checks.update(r.diagnostic for r in readings)
        perimeters.update(r.perimeter for r in readings)
    return dict(cards=expected, occurrences=sum(map(len, groups.values())), outcomes=dict(counts),
                occurrence_checks=dict(checks), vector_perimeters=dict(perimeters))


def _cagliari(store, records):
    day, size, sha, pages, _ = december_pairs.PINS[CAGLIARI]
    stem = "cagliari-" + day
    trial = json.loads((FOLDER / "archive_trials" / (stem + ".json")).read_bytes())
    listed = [r for r in records if r["source_key"] == CAGLIARI]
    if (presences.fingerprint(trial) != presences.SELECTION[stem] or len(listed) != 806
            or records_digest(listed) != trial["changes"][CAGLIARI]["records_sha256"]):
        raise _Hold("Unbound selected records")
    vacant = [r for r in listed if _target(r)]
    if len(vacant) != 1:
        raise _Hold("Cagliari vacancy count")
    target = vacant[0]
    if (target["capture_sha256"] != sha or target["reference_date"] != day
            or not companies._identifier(target)):
        raise _Hold("Unbound target")
    raw = _pdf(store, sha)
    if len(raw) != size or companies.digest(raw) != sha:
        raise _Hold("Cagliari PDF")
    readings, sectors, sequence = [], [], []
    fields = target["source_fields"]
    for _, cells, boxes, second, table in _facts(raw, pages):
        if not cells[0].isdigit():
            continue
        if len(cells) != 9:
            raise _Hold("Cagliari columns")
        section = cagliari_tables._section_number(cells[1])
        sequence.append((section, int(cells[0])))
        if cells[5] != target["identifier_field_raw"]:
            continue
        if (cells[2:5] != [target[k] for k in ("name", "registered_office", "secondary_office")]
                or _iso_date(cells[6]) != target["observed_listing_date"]
                or _iso_date(cells[7]) != target["observed_expiry_date"]
                or [cells[6]] != fields["listing_date_raw_variants"]
                or [cells[7]] != fields["expiry_date_raw_variants"]
                or cells[8] != target["outcome_raw"]):
            raise _Hold("Ambiguous same-edition observation")
        sectors.append(f"Sezione {section}")
        readings.append(_diagnose(second, boxes, cells, 2, (5, 6, 7), table))
    expected = [(s, i) for s, n in enumerate(december_pairs.SECTORS, 1) for i in range(1, n + 1)]
    if (len(sequence) != 1913 or sequence != expected or len(readings) != 1
            or sectors != target["requested_activities"] or sectors != fields["sections"]):
        raise _Hold("Cagliari section coverage")
    return _summarise({0: readings}, 1)


def _macerata(store, path):
    from company_index import REVIEWED_REGISTRY
    body = Path(path).read_bytes()
    if companies.digest(body) != REVIEWED_REGISTRY:
        raise _Hold("Registry changed")
    records = [r for r in json.loads(body)["records"] if r["source_key"] == MACERATA]
    selected, = (s for s in json.loads(presences.exports(FOLDER)["presenze.json"])["series"]
                 if s["source_key"] == MACERATA)
    if (selected["sha256"] != MC_SHA or selected["reference_date"] != "2026-08-21"
            or selected["presences"] != 1274 or len(records) != 1274):
        raise _Hold("Macerata selection")
    targets = {r["source_row_ordinal"]: r for r in records if _target(r)}
    if len(targets) != 8 or any(r["name"] for r in targets.values()):
        raise _Hold("Unexpected Macerata vacancies")
    raw = _pdf(store, MC_SHA)
    if len(raw) != 1733039 or companies.digest(raw) != MC_SHA:
        raise _Hold("Macerata PDF")
    ordinals, sections = {}, []
    locators = defaultdict(list)
    counts = Counter()
    results = defaultdict(list)
    for page, cells, boxes, second, table in _facts(raw, [None] * 50, True):
        if len(cells) != 8:
            raise _Hold("Macerata columns")
        if cells[0].upper().startswith("SEZIONE ") and not any(cells[1:]):
            sections.append(cells[0])
            continue
        if not macerata_tables._DATE.fullmatch(cells[5]):
            continue
        if not sections:
            raise _Hold("Macerata heading")
        counts[page] += 1
        ordinal = ordinals.setdefault(tuple(cells), len(ordinals) + 1)
        locators[ordinal].append(f"page {page}; {sections[-1]}")
        if ordinal not in targets:
            continue
        record = targets[ordinal]
        fields = record["source_fields"]
        if (record["capture_sha256"] != MC_SHA or cells[0] != record["name"]
                or cells[4] != record["identifier_field_raw"]
                or _iso_date(cells[5]) != record["observed_listing_date"]
                or _iso_date(cells[6]) != record["observed_expiry_date"]
                or [cells[5]] != fields["listing_date_raw_variants"]
                or [cells[6]] != fields["expiry_date_raw_variants"]
                or cells[1] != record["registered_office"] or cells[3] != record["secondary_office"]
                or cells[7] != record["outcome_raw"] or cells[7] != fields["in_aggiornamento"]):
            raise _Hold("Macerata observation")
        results[ordinal].append(_diagnose(second, boxes, cells, 0, (4, 5, 6), table))
    if (len(ordinals) != 1274 or tuple(counts[i] for i in range(1, 51)) != macerata_tables._EXPECTED_LISTED_PAGE_ROWS
            or tuple(sections) != macerata_tables._EXPECTED_SECTIONS or sum(map(len, results.values())) != 13
            or any(i != r["source_row_ordinal"] or locators[i] != r["source_fields"]["physical_locators"]
                   for i, r in enumerate(records, 1))):
        raise _Hold("Macerata section coverage")
    return _summarise(results, 8)


def run(store, path, cagliari):
    report = dict(approvals=0, publications=0)
    prior = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            for area, check, source in (("cagliari", _cagliari, cagliari), ("macerata", _macerata, path)):
                try:
                    report[area] = check(store, source)
                except _Hold as hold:
                    report[area] = {"unverified": True, "gate": str(hold)}
                except (Exception, SystemExit):
                    report[area] = {"unverified": True}
    finally:
        logging.disable(prior)
    return report
