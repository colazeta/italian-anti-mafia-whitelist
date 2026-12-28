"""Venezia, 18 December. A closed physical partition, never a full-register parser."""
from contextlib import closing
from datetime import date
from hashlib import sha256
from io import BytesIO
from itertools import groupby
import re

import pdfplumber
import pypdfium2

from ..acquisition import venezia_intake as vi

DAY = "2026-12-18"
HUB = "https://prefettura.interno.gov.it/it/prefetture/venezia/evidenza/white-list"
# Pages, observed groups, structurally unresolved groups.
PROFILE = {"listed": (20, 1615, 116), "applicant": (7, 307, 45)}
_CONFLICT = re.compile(
    r"\b(?:revoc\w*|cancellat\w*|cancellazion\w*|sospes\w*|sospension\w*|dinieg\w*|"
    r"respint\w*|negat\w*|archiviat\w*|scadut\w*|rigett\w*|rinunc\w*|interditt\w*|"
    r"esclus\w*|decadut\w*|non iscritt\w*|rinnov\w*|aggiornament\w*)\b", re.I)


def source(role, day):
    if day is not None and day != DAY:
        raise ValueError("Unreviewed Venezia edition")
    _, url, digest, _, _ = next(pin for pin in vi._DEC18 if pin[0] == role)
    return dict(source_key="venezia-" + ("listed" if role == "listed" else "applicants"),
                authority_key="venezia", authority_name="Prefettura di Venezia",
                register_key="venezia-ordinary", register_name="White List ordinaria",
                population_scope=role, reference_date=DAY, last_source_update=DAY,
                last_source_update_basis="Date printed with the role title on every PDF page. No event date inferred.",
                source_page_url=HUB, resource_url=url, sha256=digest, approval_mode="raw_sha256")


def documentary_date(row, pins):
    """No transfer of dates between populations, captures or editions."""
    physical = row["intake"].get("physical", {})
    if (row.get("authority") != "venezia" or row.get("status") != "distinct_labelled_pair"
            or row.get("pages") != 3 or row.get("expected") != 3
            or row["intake"].get("status") != "receipts_verified"
            or physical.get("state") != "diagnostic_only" or physical.get("same_header_date") is not True):
        return None
    for role, url, digest, size, _ in vi._DEC18:
        p = pins.get(role, {})
        item = physical.get(role, {})
        c = item.get("counts", {})
        pages, groups, unresolved = PROFILE[role]
        if (p.get("landing_url") != HUB or p.get("url") != url or p.get("byte_size") != size
                or p.get("sha256") != digest or row.get("verified", {}).get(role) != [digest]
                or row.get("links", {}).get(role) != 1 or item.get("header_date") != DAY
                or item.get("header_within_capture") is not True or item.get("pages") != pages
                or any(c.get(k) != pages for k in ("grid_pages", "title_pages", "grid_tables"))
                or any(c.get(k) != 0 for k in ("opposite_title_pages", "conflicting_header_pages",
                       "conflicting_page_numbers", "continuation_blocked_rows", "outside_grid_identifiers"))
                or c.get("observed_rows") != groups or c.get("unresolved_rows") != unresolved
                or c.get("reconciled_rows") != groups-unresolved or c.get("column_headers") != 1):
            return None
    return DAY


def _text(cell):
    return " ".join((cell or "").split())


def _agrees(row, layer, width, height):
    """Reread the complete physical row. Never fill gaps using the other reader."""
    if (not row.bounds or len(row.bounds) != len(row.cells)
            or abs(row.layout[0]-width) > .25 or abs(row.layout[1]-height) > .25):
        return False
    for bounds, value in zip(row.bounds, row.cells, strict=True):
        if bounds is None or value is None:
            return False
        x0, top, x1, bottom = bounds
        if not (0 <= x0 < x1 <= width and 0 <= top < bottom <= height):
            return False
        other = layer.get_text_bounded(x0, height-bottom, x1, height-top, errors="strict")
        if _text(other) != _text(value):
            return False
    return True


def _calendar_hold_reason(row, role, day, witness):
    """Disjoint non-semantic reasons, after a valid ordered date witness."""
    cells = tuple((v or "").strip() for v in row.cells)
    stamps = [vi._parse(vi._DATE.fullmatch(cells[i])) for i in witness[1]]
    if stamps[0] < date(2000, 1, 1):
        return "first_date_before_supported_window"
    if stamps[0] > day:
        return "first_date_after_document"
    if role == "listed" and stamps[1] < day:
        return "both_dates_before_document"
    if role == "applicant" and not vi._bound_dates(row, role, witness[1]):
        return "applicant_date_label_unbound"
    return None



def _header_row(page, expected):
    """Retain only the unique first-page heading geometry for independent replay."""
    matches = []
    for table in page.find_tables():
        if len(table.columns) < 4:
            continue
        layout = (page.width, page.height, *(c.bbox[0] for c in table.columns), table.bbox[2])
        for cells, geometry in zip(table.extract(x_tolerance=2, y_tolerance=2), table.rows, strict=True):
            if tuple(cells) == expected and vi._is_header(cells):
                matches.append(vi._Row(1, 0, tuple(cells), True, expected, layout,
                                       bounds=tuple(geometry.cells)))
    return matches[0] if len(matches) == 1 else None


def _calendar_hold_context(row, witness, header_agreed):
    """Closed aggregate categories; neither labels nor notes assert an administrative state."""
    cells = tuple((v or "").strip() for v in row.cells)
    stamps = [vi._parse(vi._DATE.fullmatch(cells[i])) for i in witness[1]]
    span = "365_or_366_days" if (stamps[1] - stamps[0]).days in (365, 366) else "other_span"
    if not header_agreed:
        return "header_unverified|note_unverified|" + span
    labels = vi._labels(row.header)
    first, second = (labels[i] for i in witness[1])
    date_labels = "date_labels_unbound"
    if first in {"dataiscrizione", "iscrizione"}:
        if second in {"datavalidita", "datavalidit", "validita", "validit"}:
            date_labels = "iscrizione_validita"
        elif second in {"datascadenza", "scadenza"}:
            date_labels = "iscrizione_scadenza"
    notes = [i for i, label in enumerate(labels)
             if label.startswith(("note", "annotazion", "stato", "esito", "rinnovo", "aggiornament"))]
    note = "note_column_unbound"
    if len(notes) == 1 and notes[0] not in witness[1] and notes[0] != witness[0]:
        literal = _text(cells[notes[0]]).casefold()
        if not literal:
            note = "note_blank"
        elif literal in {"in aggiornamento", "aggiornamento in corso"}:
            note = "explicit_update_marker"
        else:
            note = "note_other"
    return "|".join((date_labels, note, span))


def _item(row, role, day, agreed):
    locator = f"page-{row.page}!group-{row.ordinal}"
    cells = tuple((v or "").strip() for v in row.cells)
    labels = vi._labels(row.header)
    names, ids = vi._field_slots(row.header)
    if len(cells) != len(labels) or len(names) != 1 or len(ids) != 1 or names == ids:
        return locator, "", "", "", "header", ""
    name = _text(cells[names[0]])
    number = vi._compact(cells[ids[0]])

    def hold(reason):
        # Include the potential identity in conflict detection even when held.
        return locator, name, number, "", reason, ""

    if not row.ruled or not name or None in row.cells:
        return hold("structure")
    witness = vi._witness(row, role)
    if (not witness or witness[0] != ids[0] or names[0] in witness[1]
            or (row.inherited and witness[1] != row.expected_dates)):
        return hold("fields")
    if not agreed:
        return hold("reader")
    # Use the two ordered dates as an exclusion test only. The listed
    # headings cannot support attributing individual event dates.
    if _calendar_hold_reason(row, role, day, witness):
        return hold("calendar")
    if not re.fullmatch(r"[0-9]{11}", cells[ids[0]]) or not vi.valid_number(number):
        return hold("identity")
    if any(label.startswith(("note", "annotazion", "stato", "esito", "rinnovo", "aggiornament"))
           and cells[i] for i, label in enumerate(labels)):
        return hold("status")
    if _CONFLICT.search(" ".join(_text(cell) for cell in cells)):
        return hold("status")
    return locator, name, number, "listed" if role == "listed" else "pending", "", ""


def _items(raw, role, pages, total, day, calendar_counts=None, calendar_context_counts=None, *, source_cells=None):
    if calendar_context_counts is not None and (role != "listed" or calendar_counts is None):
        raise ValueError("Calendar context requires listed hold reasons")
    heading = None
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if len(pdf.pages) != pages:
            raise ValueError("Venezia PDF page count changed")
        rows, counts, candidate = vi._read_pages(pdf.pages, role)
        if calendar_context_counts is not None and rows and rows[0].page == 1:
            heading = _header_row(pdf.pages[0], rows[0].header)
    if (candidate != day or len(rows) != total or counts["column_headers"] != 1
            or counts["outside_grid_identifiers"] or counts["conflicting_page_numbers"]
            or counts["opposite_title_pages"] or counts["continuation_blocked_rows"]
            or any(counts[key] != pages for key in ("grid_pages", "grid_tables", "title_pages", "dated_pages"))
            or {row.page for row in rows} != set(range(1, pages+1))
            or not all(row.ruled and row.header for row in rows)):
        raise ValueError("Incomplete Venezia grid or date evidence")
    result = []
    header_agreed = False
    with pypdfium2.PdfDocument(raw) as pdf:
        if len(pdf) != pages:
            raise ValueError("Venezia page count disagreement")
        for index, group in groupby(rows, key=lambda r: r.page):
            with closing(pdf[index-1]) as page, closing(page.get_textpage()) as layer:
                w, h = page.get_size()
                if index == 1 and heading is not None:
                    header_agreed = page.get_rotation() == 0 and _agrees(heading, layer, w, h)
                for row in group:
                    agreed = page.get_rotation() == 0 and _agrees(row, layer, w, h)
                    item = _item(row, role, day, agreed)
                    if calendar_counts is not None and item[4] == "calendar":
                        witness = vi._witness(row, role)
                        reason = _calendar_hold_reason(row, role, day, witness)
                        if not reason:
                            raise ValueError("Unclassified Venezia calendar hold")
                        calendar_counts[reason] += 1
                        if calendar_context_counts is not None and reason == "both_dates_before_document":
                            context = _calendar_hold_context(row, witness, header_agreed)
                            calendar_context_counts[context] += 1
                    if source_cells is not None and item[4] in {"", "calendar", "identity", "status"}:
                        name_slots, id_slots = vi._field_slots(row.header)
                        if not agreed or item[0] in source_cells:
                            raise ValueError("Unverified Venezia locator")
                        source_cells[item[0]] = (row.cells[name_slots[0]], row.cells[id_slots[0]])
                    result.append(item)
    return result


def read(raw, cfg, *, calendar_counts=None, calendar_context_counts=None, source_cells=None):
    from .selective import partition
    role = cfg["population_scope"]
    _, _, digest, size, _ = next(pin for pin in vi._DEC18 if pin[0] == role)
    if len(raw) != size or sha256(raw).hexdigest() != digest or cfg["reference_date"] != DAY:
        raise ValueError("Unverified Venezia original")
    pages, total, _ = PROFILE[role]
    return partition(cfg, _items(raw, role, pages, total, date.fromisoformat(DAY),
                                 calendar_counts, calendar_context_counts, source_cells=source_cells))
