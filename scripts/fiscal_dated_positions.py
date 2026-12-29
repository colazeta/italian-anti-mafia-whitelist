"""Ephemeral documentary observations from the two #1039 layouts."""
from collections import Counter
from dataclasses import dataclass
from datetime import date
from io import BytesIO
import re

import pdfplumber

from fiscal_pdf_dates import _clock_date, _label_day, _link
from recover_current_holds import _poppler
from white_list_archive.acquisition import roma_december_field_qa as fields
from white_list_archive.acquisition.reuse_evidence import MIN_GROUP
from white_list_archive.parsers import benevento_positioned as bn, roma_positioned as rm
from white_list_archive.publishing.companies import valid_number
from white_list_archive.publishing.source_positions import PERSONAL
from white_list_archive.semantic.fiscal_audit import TOKEN, valid_cf


ROMA = (("name", 0, 168), ("office", 168, 264), ("secondary", 264, 325), ("identifier", 325, 426))
ROMA_LISTED = ROMA + (("listing_date", 426, 486), ("protocol", 486, 582), ("expiry", 582, 648),
                      ("activities", 648, 723), ("notes", 723, 850))
ROMA_APPLICANTS = ROMA + (("application_date", 426, 492), ("activities", 492, 564), ("notes", 564, 850))
GROUPS = {
    "identity": {"name", "office", "secondary", "identifier"},
    "dates": {"listing_date", "application_date", "expiry"},
    "activities": {"activities"},
    "other": {"notes", "protocol", "update"},
}


@dataclass
class Position:
    location: tuple
    anchor: float
    bounds: tuple
    values: dict
    raw_day: str

    @property
    def identifiers(self):
        return _tokens(self.values["identifier"])


def _literal(v):
    return "".join(v.split())


def _tokens(v):
    # All seven numeric slots of a personal code can carry substitution letters.
    return tuple(s for s in TOKEN.findall(v.upper()) if re.search("[0-9]", s) or PERSONAL.fullmatch(s))


def _independent_rome(words, listed):
    """Start in the identifier column, independently of the parser's name-led scan."""
    pseudo = rm._LISTED_PSEUDO_IDS if listed else rm._APPLICANT_PSEUDO_IDS
    candidates = []
    left = [w["top"] for w in words if 0 <= w["x0"] < 168 and 55 < w["top"] < 540]
    identifiers = [w for w in words if 325 <= w["x0"] < 426 and 55 < w["top"] < 540]
    for w in identifiers:
        line = sorted((s for s in identifiers if abs(w["top"] - s["top"]) <= 1.6), key=lambda s: s["x0"])
        token = " ".join(s["text"] for s in line).upper()
        if token in pseudo or token.startswith("C.F"):
            continue
        names = [y for y in left if abs(w["top"] - y) <= 1.6]
        if names:
            candidates.append(min(names))
    starts = []
    for y in sorted(candidates):
        if not starts or y - starts[-1] > 2:
            starts.append(y)
    return starts


def _rome(words, page_no, listed, peer, flags):
    columns = ROMA_LISTED if listed else ROMA_APPLICANTS
    starts = _independent_rome(words, listed) if peer else rm._row_starts(words, listed=listed)[0]
    # Check independently for dates on a name line without an identified position.
    left = [w["top"] for w in words if 0 <= w["x0"] < 168 and 55 < w["top"] < 540]
    for w in words:
        if (426 <= w["x0"] < (486 if listed else 492) and fields._day(w["text"]) == "calendar"
                and any(abs(w["top"] - top) <= 1.6 for top in left)
                and all(abs(w["top"] - top) > 2 for top in starts)):
            flags.add("unanchored")
    positions = []
    for i, y in enumerate(starts):
        bottom = starts[i+1] - 3 if i+1 < len(starts) else 540
        values = {k: rm._text_in_band(words, x0, x1, y - 3, bottom) for k, x0, x1 in columns}
        day = values["listing_date" if listed else "application_date"]
        positions.append(Position((page_no, 1, i+1), y, (y-3, bottom), values, day))
    return positions


def _independent_dates(words, layout):
    """Date column only. Join physically contiguous printed parts without changing digits."""
    parts = sorted((w for w in words if layout.anchor_x_min <= w["x0"] < layout.anchor_x_max),
                   key=lambda w: (w["top"], w["x0"]))
    lines = []
    for w in parts:
        if not lines or w["top"] - lines[-1][0]["top"] > 1.5:
            lines.append([])
        lines[-1].append(w)
    spans = []
    for line in lines:
        ordered = sorted(line, key=lambda w: w["x0"])
        joined = "".join(_literal(w["text"]) for w in ordered)
        if bn._DATE.fullmatch(joined) and all(b["x0"] - a["x1"] <= 5 for a, b in zip(ordered, ordered[1:])):
            spans.append(dict(value=joined, top=min(w["top"] for w in line), bottom=max(w["bottom"] for w in line),
                              x0=ordered[0]["x0"]))
    return spans


def _centre(span):
    return (span["top"] + span["bottom"]) / 2


def _benevento(words, page_no, listed, peer, tables, flags):
    layout = bn._LISTED if listed else bn._APPLICANTS
    spans = _independent_dates(words, layout) if peer else [
        s for s in bn._date_spans(words) if layout.anchor_x_min <= s["x0"] < layout.anchor_x_max]
    assigned = [[] for _ in tables]
    for span in spans:
        hits = [i for i, (box, _) in enumerate(tables)
                if box[0] <= span["x0"] <= box[2] and box[1] <= _centre(span) <= box[3]]
        if len(hits) == 1:
            assigned[hits[0]].append(span)
        elif hits:
            flags.add("unanchored")
    positions = []
    key = "listing_date" if listed else "application_date"
    for index, ((box, top), anchors) in enumerate(zip(tables, assigned, strict=True), 1):
        anchors.sort(key=lambda v: (v["top"], v["x0"]))
        if not anchors:
            continue
        if (top >= _centre(anchors[0]) or _centre(anchors[-1]) >= box[3]
                or any(b["top"] - a["top"] < 5 for a, b in zip(anchors, anchors[1:]))):
            flags.add("unanchored")
            continue
        bands = bn._row_bounds(anchors, top, box[3])
        for i, (anchor, (y0, y1)) in enumerate(zip(anchors, bands, strict=True), 1):
            values = {k: bn._text_in_band(words, x0, x1, y0, y1) for k, x0, x1 in layout.columns}
            if _literal(values[key]) != anchor["value"]:
                flags.add("unanchored")
            positions.append(Position((page_no, index, i), _centre(anchor), (y0, y1), values, anchor["value"]))
    # The reviewed parser requires non-empty names, offices and valid primary dates.
    if positions:
        try:
            bn._validate_identity([dict(p.values, **{key: p.raw_day}) for p in positions], layout)
        except RuntimeError:
            flags.add("parser_identity")
    return positions


def _match(left, right, flags):
    """Injective reciprocal geometric hits. Repeated text or equal totals do not pair rows."""
    used = set()
    for a in left:
        peers = [b for b in right if b.location[:2] == a.location[:2] and abs(a.anchor - b.anchor) < 3]
        if len(peers) != 1:
            flags.add("alignment")
            continue
        b, = peers
        if (b.location in used or sum(c.location[:2] == b.location[:2] and abs(b.anchor - c.anchor) < 3
                                      for c in left) != 1):
            flags.add("alignment")
            continue
        used.add(b.location)
        if set(a.values) != set(b.values):
            raise ValueError("Field set drift")
        for group, keys in GROUPS.items():
            if any(_literal(a.values[k]) != _literal(b.values[k]) for k in keys.intersection(a.values)):
                flags.add(group)
        if _literal(a.raw_day) != _literal(b.raw_day):
            flags.add("dates")
        if a.identifiers != b.identifiers:
            flags.add("identity")
    if len(used) != len(left) or len(used) != len(right):
        flags.add("alignment")


def _page_tokens(owner, listed, positions, words):
    """Every whole-page fiscal token must belong to exactly one physical position."""
    if owner == "benevento":
        layout = bn._LISTED if listed else bn._APPLICANTS
        lower, upper = next((lo, hi) for k, lo, hi in layout.columns if k == "identifier")
    else:
        lower, upper = 325, 426
    seen = Counter()
    for w in words:
        tokens = _tokens(w["text"])
        if not tokens:
            continue
        x, y = ((w["x0"], w["top"]) if owner == "roma" else ((w["x0"]+w["x1"])/2, _centre(w)))
        owners = [p for p in positions if lower <= x < upper and p.bounds[0] <= y < p.bounds[1]]
        if len(owners) != 1:
            return False
        seen.update((owners[0].location, t) for t in tokens)
    return seen == Counter((p.location, t) for p in positions for t in p.identifiers)


FLAGS = {"empty_page", "unanchored", "alignment", "parser_identity", "token_census", "position_geometry",
         "reader_hold", *GROUPS}
COUNTS = {
    "positions", "incomplete_identity", "unconfirmed_fiscal_cell", "repeated_fiscal_cell", "primary_date",
    "expiry_date", "unrecognised_activity", "unreviewed_note",
}


def _calendar(raw):
    try:
        return bool(date.fromisoformat(bn._iso_date(raw)))
    except ValueError:
        return False


def _row_concerns(owner, listed, p, totals, occurrences):
    row = p.values
    if not row["name"] or not row["office"]:
        totals["incomplete_identity"] += 1
    identifier = row["identifier"].upper()
    if (p.identifiers != (identifier,) or not (valid_number(identifier) or valid_cf(identifier))):
        totals["unconfirmed_fiscal_cell"] += 1
    else:
        occurrences[identifier] += 1
    if owner == "roma":
        day_ok = fields._day(p.raw_day) == "calendar"
        expiry_ok = not listed or fields._day(row["expiry"]) == "calendar"
        activity_ok = bool(rm._sections(row["activities"]))
        note_ok = fields._note(row["notes"], listed) != "unclassified"
    else:
        day_ok = _calendar(p.raw_day)
        expiry_ok = not listed or _calendar(row["expiry"])
        activity_ok = bool(row["activities"])
        # Preserve text verbatim. Benevento's parser does not derive outcomes from free text.
        note_ok = True
    totals["primary_date"] += int(not day_ok)
    totals["expiry_date"] += int(not expiry_ok)
    totals["unrecognised_activity"] += int(not activity_ok)
    totals["unreviewed_note"] += int(not note_ok)


def _protected(totals, baseline, prior):
    """Mask small counts, complements and differences before the child can return anything."""
    n = totals["positions"]
    if set(totals) != COUNTS or not all(type(v) is int and 0 <= v <= n for v in totals.values()):
        raise ValueError("Invalid denominators")
    cuts = {0, *baseline, *prior, *totals.values()}
    return {k: None if v and any(0 < abs(v - m) < MIN_GROUP for m in cuts) else v
            for k, v in totals.items()}


def _shape(page, peer):
    if (page.bbox[:2] != (0, 0) or abs(page.width - peer.width) > .5 or abs(page.height - peer.height) > .5):
        raise ValueError("Different page geometry")
    words = page.extract_words(x_tolerance=1, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
    if max(len(words), len(peer.words)) > 20_000:
        raise ValueError("Word limit")
    return words


def _scan(owner, role, data, page_count, *, inspect_page=None):
    from white_list_archive.acquisition.roma_december_archive_qa import _same_footer_slot

    listed = role == "listed"
    flags, footers, points = set(), set(), []
    positions, independent = [], []
    with pdfplumber.open(BytesIO(data)) as doc:
        if len(doc.pages) != page_count:
            raise ValueError("Unexpected document length")
        for number, (page, peer) in enumerate(zip(doc.pages, _poppler(data, page_count), strict=True), 1):
            words = _shape(page, peer)
            if owner == "roma":
                for view in (words, peer.words):
                    day, point = _clock_date(view, page.bbox)
                    footers.add(day)
                    if point:
                        points.append(point)
            try:
                if owner == "roma":
                    a = _rome(words, number, listed, False, flags)
                    b = _rome(peer.words, number, listed, True, flags)
                else:
                    tables = [(table.bbox, bn._header_bottom(table)) for table in page.find_tables()]
                    a = _benevento(words, number, listed, False, tables, flags)
                    b = _benevento(peer.words, number, listed, True, tables, flags)
            except (ValueError, RuntimeError, IndexError):
                flags.add("position_geometry")
                page.close()
                continue
            if not a or not b:
                flags.add("empty_page")
            if max(len(a), len(b)) > 100:
                raise ValueError("Position bound")
            _match(a, b, flags)
            if not _page_tokens(owner, listed, a, words) or not _page_tokens(owner, listed, b, peer.words):
                flags.add("token_census")
            if inspect_page is not None:
                inspect_page(page, words, peer, tuple(a), tuple(b))
            positions.extend(a)
            independent.extend(b)
            page.close()
    if any(len({p.location for p in rows}) != len(rows) for rows in (positions, independent)):
        raise ValueError("Duplicate physical locator")
    day = None
    if owner == "roma" and len(footers) == 1 and _same_footer_slot(points, points, 2*page_count, 2*page_count):
        day, = footers
    return positions, flags, day


def compare(owner, role, meta, html, raw, expected, baseline, *, inspect_page=None):
    """Read the exact candidate once per engine. No access to the selected PDF is needed."""
    urls = [row[0] for row in meta]
    label = _link(html, urls, owner, role)
    syntax, anchor = _label_day(label, owner, role)
    rows, flags, footer_day = _scan(owner, role, raw, expected, inspect_page=inspect_page)
    if owner == "benevento":
        day = anchor if syntax == "al_giorno" else None
    else:
        day = footer_day if syntax == "none" and anchor is None else None
    totals, occurrences = Counter(dict.fromkeys(COUNTS, 0)), Counter()
    totals["positions"] = len(rows)
    for position in rows:
        _row_concerns(owner, role == "listed", position, totals, occurrences)
    totals["repeated_fiscal_cell"] = sum(v - 1 for v in occurrences.values())
    prev = tuple(n for _, n in fields.DECEMBER_GEOMETRY.values()) if owner == "roma" else ()
    counts = dict.fromkeys(COUNTS) if "position_geometry" in flags else _protected(totals, baseline, prev)
    return day, dict(checks=sorted(flags), counts=counts)
