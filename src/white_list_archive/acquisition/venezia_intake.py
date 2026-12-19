"""Private, read-only measurement of exact Venezia PDF pairs.

Physical grid cells take precedence. Unruled pages retain aligned word bands
as provisional rows only. No row, row digest or free text leaves inspect_pair.
"""
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date
from hashlib import sha256
from io import BytesIO
import re

import pdfplumber

from .venezia_december_archive_qa import MAX_PAGES, MONTHS, PAIRS, TITLES
from .reuse_profile import _CONTACT, _SHAPE
from ..publishing.companies import valid_number

_ID = re.compile(r"(?:[0-9]{11}|[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z])")
_DATE = re.compile(r"(?<!\w)(\d{1,2})\s*[-./ ]\s*(\d{1,2}|[a-z]{3,9})\s*[-./ ]\s*(\d{4}|\d{2})(?!\w)", re.I)
_PAGE = re.compile(r"\b(?:pag(?:ina)?\.?\s*:?\s*)?(\d{1,3})\s*(?:di|/)\s*(\d{1,3})\b(?![/.-]\d)", re.I)
_LABEL = re.compile(r"\b(?:data(?: di stampa)?|aggiornat[oa] al|aggiornamento al)\s*:?\s*$", re.I)
_FIELDS = re.compile(r"\b(?:indirizzo|partita|codice fiscale|attività|denominazione|scadenza|ragione sociale)\b", re.I)
_REF = re.compile(r"\b\d{1,8}/[A-Za-z]{1,6}/\d{4}\b")
_MONTH = {variant: n for n, name in enumerate(MONTHS, 1) for variant in (name, name[:3])}


@dataclass(frozen=True, repr=False)
class _Row:
    page: int
    ordinal: int
    cells: tuple[str | None, ...]
    ruled: bool
    header: tuple[str | None, ...] = ()
    layout: tuple[float, ...] = ()
    inherited: bool = False
    expected_dates: tuple[int, ...] = ()
    bounds: tuple = ()


def _parse(m):
    day, month, year = m.groups()
    try:
        return date(int(year) + (2000 if len(year) == 2 else 0),
                    int(month) if month.isdigit() else _MONTH[month.lower()], int(day))
    except (ValueError, KeyError):
        return None


def _compact(value):
    return "".join(value.upper().split())


def _lines(words):
    lines = []
    for word in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if not lines or word["top"] - lines[-1][0]["top"] > 2:
            lines.append([])
        lines[-1].append(word)
    return [" ".join(w["text"] for w in sorted(line, key=lambda w: w["x0"])) for line in lines]


def _header(lines, role, number, total, counts):
    title = " ".join(lines).casefold()
    good = bool(TITLES[role].search(title))
    opposite = any(p.search(title) for key, p in TITLES.items() if key != role)
    counts["title_pages"] += good
    counts["opposite_title_pages"] += opposite
    dates, pages = set(), set()
    for line in lines:
        # Remove calendar expressions first so 04/12/2026 cannot become page 12/2026.
        plain = _DATE.sub(" ", line)
        pages.update((int(m[1]), int(m[2])) for m in _PAGE.finditer(plain))
        for m in _DATE.finditer(line):
            before = line[:m.start()]
            labelled = bool(_LABEL.search(before))
            # Bare dates are admissible only on a standalone line or beside the title.
            residue = _PAGE.sub("", plain).strip(" :-|")
            if not (labelled or not residue or TITLES[role].search(residue.casefold())):
                counts["other_margin_dates"] += 1
                continue
            parsed = _parse(m)
            if parsed:
                dates.add(parsed)
                counts["labelled_header_dates" if labelled else "bare_header_dates"] += 1
            else:
                counts["invalid_header_dates"] += 1
    counts["matching_page_numbers"] += pages == {(number, total)}
    counts["conflicting_page_numbers"] += bool(pages and pages != {(number, total)})
    counts["conflicting_header_pages"] += len(dates) > 1
    if len(dates) == 1 and good and not opposite:
        return next(iter(dates))
    return None


def _labels(cells):
    return [re.sub("[^a-z]", "", (c or "").lower()) for c in cells]


def _is_header(cells):
    labels = _labels(cells)
    return sum(bool(re.search(
        r"^(?:impresa|azienda|denominazione|ragionesociale|indirizzo|sede|codicefiscale|partitaiva|"
        r"attivit|categoria|scadenza|data|stato|protocollo|annotazioni|note)", label))
               for label in labels) >= 3


def _bound_dates(row, role, slots):
    """Distinguish physically aligned dates from explicit semantic labels."""
    if not row.header or not slots:
        return False
    labels = _labels(row.header)
    if role == "listed" and len(slots) == 2:
        return bool("iscriz" in labels[slots[0]] and "scadenz" in labels[slots[1]])
    if role == "applicant" and len(slots) == 1:
        return bool(re.search("domanda|presentazione|richiest|istanza", labels[slots[0]]))
    return False


def _grid(page, number, counts):
    rows = []
    boxes = []
    for table in page.find_tables():
        if len(table.columns) < 4:
            continue
        boxes.append(table.bbox)
        # Compare absolute vertical rulings (both outside edges and every
        # interior boundary), including page geometry. Never infer by width.
        layout = (page.width, page.height, *(c.bbox[0] for c in table.columns), table.bbox[2])
        header = ()
        for raw, geometry in zip(table.extract(x_tolerance=2, y_tolerance=2), table.rows, strict=True):
            cells = tuple((v or "").strip() for v in raw)
            line = " ".join(" ".join(cells).split()).casefold()
            if not line:
                counts["empty_grid_rows"] += 1
            elif (TITLES["applicant"].search(line) or TITLES["listed"].search(line)) and not any(
                    _ID.fullmatch(_compact(c)) for c in cells):
                counts["embedded_titles"] += 1
            elif _is_header(cells) and not any(_ID.fullmatch(_compact(c)) for c in cells):
                counts["column_headers"] += 1
                header = tuple(raw)
            else:
                rows.append(_Row(number, len(rows) + 1, tuple(raw), True, header, layout,
                                 bounds=tuple(geometry.cells)))
    return rows, boxes


def _bands(words, number, anchors):
    # No grid: the midpoint between successive identifier baselines is a
    # provisional boundary. Keep geometry-derived fragments out of grid totals.
    rows = []
    for index, anchor in enumerate(anchors):
        low = (anchors[index - 1]["top"] + anchor["top"]) / 2 if index else 0
        high = ((anchor["top"] + anchors[index + 1]["top"]) / 2
                if index + 1 < len(anchors) else float("inf"))
        band = [w for w in words if low <= w["top"] < high]
        left = _lines([w for w in band if w["x0"] < anchor["x0"]])
        right = _lines([w for w in band if w["x0"] > anchor["x0"]])
        cells = ("\n".join(left), anchor["text"], "\n".join(right))
        rows.append(_Row(number, index + 1, cells, False))
    return rows


def _field_slots(header):
    labels = _labels(header)
    names = [i for i, label in enumerate(labels)
             if re.match("impresa|azienda|denominazione|ragionesociale", label)]
    identifiers = [i for i, label in enumerate(labels)
                   if re.search("codicefiscale|partitaiva|piva|^cf$", label)]
    return names, identifiers


def _witness(row, role):
    """Independent structural witness for a page, before transferring any field."""
    cells = tuple((c or "").strip() for c in row.cells)
    ids = tuple(i for i, value in enumerate(cells) if _ID.fullmatch(_compact(value)))
    slots = tuple(i for i, value in enumerate(cells) if _DATE.fullmatch(value))
    if (None in row.cells or len(ids) != 1 or len(slots) != (2 if role == "listed" else 1)
            or sum(len(_DATE.findall(c)) for c in cells) != len(slots)):
        return None
    dates = [_parse(_DATE.fullmatch(cells[i])) for i in slots]
    if not all(dates) or sorted(dates) != dates:
        return None
    return ids[0], slots


def _continue_grid(rows, counts, candidate, role, total):
    """Bind the sole first-page heading to one uninterrupted physical grid.

    Printed numbering is measured separately. An absent printed sequence is
    never manufactured from PDF order. Even with identical column geometry
    every page must independently corroborate the identifier and date slots.
    """
    by_page = {}
    for row in rows:
        by_page.setdefault(row.page, []).append(row)
    first = by_page.get(1, [])
    counts["headerless_grid_rows"] = sum(r.ruled and not r.header for r in rows)
    seed = first[0] if first else None
    eligible = (candidate and seed and seed.header and counts["column_headers"] == 1
                and counts["grid_pages"] == total and counts["title_pages"] == total
                and not counts["opposite_title_pages"] and not counts["conflicting_page_numbers"]
                and counts["matching_page_numbers"] in (0, total)
                and counts["grid_tables"] == total)
    witnesses = set()
    if eligible:
        names, ids = _field_slots(seed.header)
        eligible = (len(names) == len(ids) == 1 and names != ids
                    and all(r.header == seed.header for r in first))
        if eligible:
            witnesses = {value for r in first if (value := _witness(r, role)) is not None}
            eligible = len(witnesses) == 1 and next(iter(witnesses))[0] == ids[0]
    counts["continuation_seed_blocked"] = int(bool(counts["headerless_grid_rows"] and not eligible))
    if not eligible:
        counts["continuation_blocked_rows"] = counts["headerless_grid_rows"]
        return rows
    signature, = witnesses
    result = list(first)
    contiguous = True
    for page in range(2, total + 1):
        block = by_page[page]
        # A quarter of a PDF point accommodates coordinate rounding only.
        geometry = all(len(r.layout) == len(seed.layout)
                       and all(abs(x-y) <= .25 for x, y in zip(r.layout, seed.layout))
                       for r in block)
        if not geometry:
            counts["geometry_mismatch_rows"] += len(block)
        observed = {value for r in block if (value := _witness(r, role)) is not None}
        if observed != witnesses:
            counts["continuation_disagreement_rows"] += len(block)
        contiguous = contiguous and geometry and observed == witnesses and not any(r.header for r in block)
        if contiguous:
            result.extend(replace(r, header=seed.header, inherited=True, expected_dates=signature[1])
                          for r in block)
            counts["inherited_header_rows"] += len(block)
        else:
            counts["continuation_blocked_rows"] += len(block)
            result.extend(block)
    return result


def _read_pages(pages, role):
    if not 1 <= len(pages) <= MAX_PAGES:
        raise ValueError("Unexpected number of pages")
    counts, dates, rows = Counter(), [], []
    for number, page in enumerate(pages, 1):
        try:
            if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                raise ValueError("Unexpected page geometry")
            words = page.extract_words(x_tolerance=2, y_tolerance=2)
            if len(words) > 30000:
                raise ValueError("Unexpected word count")
            anchors = sorted((w for w in words if _ID.fullmatch(_compact(w["text"]))),
                             key=lambda w: (w["top"], w["x0"]))
            counts["identifier_words"] += len(anchors)
            counts["ambiguous_baselines"] += sum(
                b["top"] - a["top"] <= 2 for a, b in zip(anchors, anchors[1:]))
            counts["protocol_words"] += sum(bool(_REF.fullmatch(w["text"])) for w in words)
            counts["date_words"] += sum(bool(_DATE.fullmatch(w["text"])) for w in words)
            limit = min(page.height * .2, anchors[0]["top"] - 2 if anchors else page.height)
            lines = _lines([w for w in words if w["top"] < limit])
            margin = []
            for line in lines:
                if _FIELDS.search(line):
                    break
                margin.append(line)
            dates.append(_header(margin, role, number, len(pages), counts))
            physical, boxes = _grid(page, number, counts)
            counts["grid_tables"] += len(boxes)
            if physical:
                counts["grid_pages"] += 1
                counts["outside_grid_identifiers"] += sum(
                    not any(x0 <= w["x0"] <= x1 and y0 <= w["top"] <= y1 for x0, y0, x1, y1 in boxes)
                    for w in anchors)
                rows.extend(physical)
            elif anchors:
                counts["provisional_pages"] += 1
                # Do not let the title date become the first row's issue date.
                body = [w for w in words if w["top"] >= limit or not _DATE.fullmatch(w["text"])]
                rows.extend(_bands(body, number, anchors))
            else:
                counts["unresolved_pages"] += 1
        finally:
            page.close()
    counts["dated_pages"] = sum(d is not None for d in dates)
    counts["distinct_header_dates"] = len(set(dates) - {None})
    candidate = dates[0] if len(set(dates)) == 1 and not counts["invalid_header_dates"] else None
    return _continue_grid(rows, counts, candidate, role, len(pages)), counts, candidate


def _profile(pages, role, bound):
    rows, counts, candidate = _read_pages(pages, role)
    seen, seen_ids = set(), set()
    observed_names, observed_activities = {}, {}
    earliest = date(2000, 1, 1)
    for row in rows:
        counts["grid_rows" if row.ruled else "provisional_rows"] += 1
        counts["exact_repetitions"] += row.cells in seen
        seen.add(row.cells)
        cells = tuple((c or "").strip() for c in row.cells)
        id_slots = [i for i, c in enumerate(cells) if _ID.fullmatch(_compact(c))]
        ids = [_compact(cells[i]) for i in id_slots]
        counts["contact_clue_rows"] += any(_CONTACT.search(c) for c in cells)
        counts["other_field_shape_rows"] += any(
            _SHAPE.search(c) for i, c in enumerate(cells) if i not in id_slots)
        counts["labelled_rows"] += bool(row.header)
        counts["merged_cell_rows"] += None in row.cells
        counts["multiline_rows"] += any("\n" in c for c in cells)
        counts["missing_or_malformed_identifier_rows"] += not ids
        counts["multiple_identifier_rows"] += len(ids) > 1
        if len(ids) == 1:
            counts["numeric_identifier_rows" if len(ids[0]) == 11 else "personal_identifier_rows"] += 1
            counts["repeated_identifier_rows"] += ids[0] in seen_ids
            counts["numeric_check_failures"] += len(ids[0]) == 11 and not valid_number(ids[0])
            seen_ids.add(ids[0])
        date_slots = [i for i, c in enumerate(cells) if _DATE.fullmatch(c)]
        bound_dates = _bound_dates(row, role, date_slots)
        counts["labelled_date_rows"] += bound_dates
        events = [_parse(m) for cell in cells for m in _DATE.finditer(cell)]
        counts["invalid_cell_dates"] += events.count(None)
        counts["invalid_date_field_rows"] += any(
            _parse(_DATE.fullmatch(cells[i])) is None for i in date_slots)
        counts["incidental_date_rows"] += len(date_slots) != len(events)
        # A short protocol number can lexically resemble dd/mmm/yyyy. An
        # unrecognised month remains a failure, even in a protocol-shaped cell.
        counts["protocol_like_date_rows"] += any(
            _REF.fullmatch(cells[i]) and _DATE.fullmatch(cells[i])[2].lower() not in _MONTH
            for i in date_slots)
        counts["cell_dates"] += len(events)
        counts["dates_after_header"] += sum(bool(candidate and e and e > candidate) for e in events)
        ordered = len(events) == (2 if role == "listed" else 1) and all(events)
        if ordered and role == "listed" and events[1] < events[0]:
            counts["inverted_dates"] += 1
            ordered = False
        counts["unexpected_date_rows"] += not ordered
        if ordered and bound_dates and candidate:
            counts["start_after_header"] += events[0] > candidate
            if role == "listed":
                counts["expiry_before_header"] += events[1] < candidate
                counts["expiry_after_header"] += events[1] > candidate
        if any(_REF.search(cell) for cell in cells):
            counts["protocol_rows"] += 1
        # A complete ruled row requires a name, an unambiguous identifier
        # and the role-specific date cells. Keep every failure in accounting.
        names, identifiers = _field_slots(row.header)
        note_slots = [i for i, label in enumerate(_labels(row.header))
                      if label in {"note", "annotazioni", "stato", "esito"}]
        if len(note_slots) == 1:
            wording = " ".join(cells[note_slots[0]].lower().split())
            counts["update_wording_rows"] += wording == "in aggiornamento"
            counts["other_wording_rows"] += wording not in {"", "in aggiornamento"}
        # First failed invariant gives a disjoint partition of unresolved
        # observations. The separate anomaly counts above may overlap.
        failure = None
        if not row.ruled or None in row.cells:
            failure = "failed_structure"
        elif len(names) != 1 or len(identifiers) != 1:
            failure = "failed_header"
        elif len(ids) != 1 or id_slots != identifiers:
            failure = "failed_identifier"
        elif not cells[names[0]]:
            failure = "failed_name"
        elif (not ordered or any(e < earliest for e in events) or len(date_slots) != len(events)
              or (row.inherited and tuple(date_slots) != row.expected_dates)):
            failure = "failed_dates"
        elif (set(date_slots) & set(names + identifiers)) or (set(names) & set(identifiers)):
            failure = "failed_overlap"
        valid = failure is None
        if failure:
            counts[failure] += 1
        counts["inherited_reconciled_rows"] += valid and row.inherited
        if valid:
            # Compare literal occurrences privately. Grouping by field value
            # never erases a row or establishes the identity of a business.
            name = cells[names[0]]
            prior = observed_names.setdefault(ids[0], set())
            counts["repeated_changed_name_rows"] += bool(prior and name not in prior)
            prior.add(name)
            activity = [i for i, label in enumerate(_labels(row.header))
                        if label.startswith(("attivit", "categoria", "settore", "sezione"))]
            if len(activity) == 1 and cells[activity[0]]:
                previous = observed_activities.setdefault((ids[0], name), set())
                value = cells[activity[0]]
                counts["repeated_other_activity_rows"] += bool(previous and value not in previous)
                previous.add(value)
        counts["aligned_rows"] += bool(len(ids) == 1 and ordered)
        counts["unmapped_header_rows"] += not (len(names) == 1 and len(identifiers) == 1)
        counts["reconciled_rows" if valid else "unresolved_rows"] += 1
    for key in ("continuation_disagreement_rows", "repeated_other_activity_rows",
                "repeated_changed_name_rows", "protocol_like_date_rows", "inherited_header_rows", "inherited_reconciled_rows", "geometry_mismatch_rows",
                "continuation_blocked_rows", "failed_header", "failed_structure", "failed_identifier",
                "failed_name", "failed_dates", "failed_overlap", "grid_rows", "provisional_rows", "reconciled_rows", "unresolved_rows",
                "grid_pages", "provisional_pages", "unresolved_pages", "outside_grid_identifiers"):
        counts.setdefault(key, 0)
    counts["observed_rows"] = len(rows)
    counts["distinct_identifiers"] = len(seen_ids)
    return {
        "pages": len(pages),
        "header_date": candidate.isoformat() if candidate else None,
        "header_within_capture": bool(candidate and candidate <= date.fromisoformat(bound)),
        "pagination_matches": counts["matching_page_numbers"] == len(pages),
        "grid_reconciled": bool(rows and counts["grid_pages"] == len(pages)
                                and not counts["unresolved_rows"] and not counts["outside_grid_identifiers"]
                                and counts["identifier_words"] == len(rows)),
        "counts": dict(sorted(counts.items())),
    }


# First verified captures, not inferred edition dates. Never mix pairs.
_DEC18 = (
    ("listed", "https://prefettura.interno.gov.it/sites/default/files/101/2026-12/whitelist_2.pdf",
     "c27afbd0209b87e69158c39c8119fecb5222e20083d86e29b14c2184ada9e87d", 1506676, "2026-12-18"),
    ("applicant", "https://prefettura.interno.gov.it/sites/default/files/101/2026-12/requestlist_2.pdf",
     "900b3aad8cca3ad4b3efa919f3d5a72b2bd9ac5bb8997763b1c07af4c25c6194", 471659, "2026-12-18"),
)


def inspect_pair(originals: dict[str, bytes]) -> dict:
    """Return bounded aggregate evidence only, without an edition or reuse decision."""
    if not isinstance(originals, dict) or set(originals) != {"listed", "applicant"}:
        raise ValueError("Expected the two Venezia roles")
    if not all(isinstance(raw, bytes) for raw in originals.values()):
        raise ValueError("Unexpected Venezia source")
    pair = {role: (sha256(raw).hexdigest(), len(raw)) for role, raw in originals.items()}
    for pins in (PAIRS["december"], _DEC18):
        if pair == {role: (digest, size) for role, _, digest, size, _ in pins}:
            break
    else:
        raise ValueError("Unexpected Venezia source")
    result = {}
    for role, _, _, _, bound in pins:
        try:
            with pdfplumber.open(BytesIO(originals[role])) as document:
                result[role] = _profile(document.pages, role, bound)
        except Exception:
            raise ValueError("Venezia PDF inspection failed") from None
    result["same_header_date"] = bool(result["listed"]["header_date"] and
                                      result["listed"]["header_date"] == result["applicant"]["header_date"])
    return result
