"""Private, read-only refinement of the seven reviewed PDF page profiles."""

from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
import re
from typing import NamedTuple

import pdfplumber

from white_list_archive.parsers import (
    asti_positioned, avellino_positioned, benevento_positioned, laquila_tables,
)
from white_list_archive.parsers.multi_prefecture_tables import _activities, _clean, _iso_date
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.semantic.locator_replay import PAGE_PROFILES, ReplayMismatch, replay_module


class Profile(NamedTuple):
    day: str
    count: int
    pages: int
    sha: str
    records_sha: str


# Both the original and the complete released series are immutable inputs.
PROFILES = {
    "asti-applicants": Profile(
        "2026-08-03", 17, 6,
        "ae5d69a85541dae61ffd67f4983a78831f2a97d096bd752aeb8b93c9a88943a5",
        "dc4aeb5f0a3a304b37f9c0c82db1b00edb9c4d8c813b051324a25fe2710010e4",
    ),
    "avellino-applicants": Profile(
        "2026-09-01", 244, 5,
        "b541e057787e9d26982eb1e87c1233002e88a376e865b637d223c027a6b210be",
        "ec931a51d33362bc15b5690c588e15575bc8b458b62ed7a99bbb9b502a1d54dc",
    ),
    "avellino-listed": Profile(
        "2026-09-01", 383, 9,
        "9ada9195d72ba3b773448df0f0f46bab5efdd72ad7da35236bad389ad860eaf0",
        "dd290d0f26a51b91e7885befa2082b8b5523a20e42df4454caea80ef39b1203d",
    ),
    "benevento-applicants": Profile(
        "2026-08-31", 204, 16,
        "7e7333af70cef53e10e8c9d269cb6d5a70a88f33871630606b6cd06b1c2f5cac",
        "16f537e46df8a4687328e1959006e76494fa0092093ca338fd2aa1bafab26c5a",
    ),
    "benevento-listed": Profile(
        "2026-08-31", 734, 64,
        "a0e260f748d3447cf17378e15e3466ec93ca72b7da1f6a7b1e1144c11ba28c01",
        "d3c4940d7639702712db4de1627b09b4454627ce5a219e0390ad18c234a64d99",
    ),
    "laquila-applicants": Profile(
        "2026-09-11", 276, 46,
        "dd3c9bdd8304bb610aa941a7eed6593c9b7feea171136960a3db6f628b1e7081",
        "652756d0341fff29eb1c568228f03740ee85b5778edab3a542160005968b2b27",
    ),
    "laquila-listed": Profile(
        "2026-09-11", 419, 24,
        "15636d4d353f41f35e3c755fb4c671f3f9d5f1e03ffed32b639b9a804796c453",
        "d7705365a5b9218c0557dad79356984f0e3116dd87820468f50578d9b28ca7a3",
    ),
}


class _Content(NamedTuple):
    """Match literal evidence across the whole edition without any row ordering."""

    name: str
    office: str
    secondary: str
    identifier: str
    activities: tuple
    status: str
    outcome: str = ""
    application: str = ""
    listing: str = ""
    expiry: str = ""
    raw_expiry: tuple = ()
    raw_activities: str = ""


def _selected(row):
    fields = row["source_fields"]
    return _Content(
        row["name"], row["registered_office"], row["secondary_office"],
        row["identifier_field_raw"], tuple(row["requested_activities"]),
        row["source_status"], row["outcome_raw"], row["application_date"],
        row["observed_listing_date"], row["observed_expiry_date"],
        tuple(fields.get("expiry_date_raw_variants", [])),
        fields.get("requested_activities_source", ""),
    )


def _baseline(cfg, selected, existing):
    key = cfg["source_key"]
    pin = PROFILES.get(key)
    if (pin is None or replay_module(cfg) != PAGE_PROFILES[key][0]
            or PAGE_PROFILES[key][2] != pin.pages or cfg["reference_date"] != pin.day
            or cfg["sha256"] != pin.sha or type(cfg["expected_source_rows"]) is not int
            or cfg["expected_source_rows"] != pin.count or len(selected) != pin.count
            or records_digest(selected) != pin.records_sha):
        raise ReplayMismatch("Unexpected page profile selection")
    lookup = {}
    for row in selected:
        locator = row["record_locator"]
        if (not locator or locator in lookup or locator not in existing
                or any(row[k] != cfg[k] for k in ("source_key", "authority_key", "register_key",
                                                  "reference_date", "population_scope"))
                or row["capture_sha256"] != pin.sha
                or (row["parser_name"], row["parser_version"]) != (cfg["parser"], "1")):
            raise ReplayMismatch("Unbound page profile observation")
        evidence = existing[locator]
        positions = evidence["positions"]
        if (evidence["capture_sha256"] != pin.sha or evidence["parser"] != cfg["parser"]
                or evidence["version"] != "1" or evidence["precision"] != "page"
                or evidence["rule"] != "source-replay-v1" or type(positions) is not list
                or len(positions) != 1 or not re.fullmatch(r"p[1-9][0-9]*", positions[0])
                or int(positions[0][1:]) > pin.pages):
            raise ReplayMismatch("Invalid previous page evidence")
        lookup[locator] = int(positions[0][1:]), _selected(row)
    if len(lookup) != len(existing):
        raise ReplayMismatch("Different page evidence denominator")
    return pin, lookup


def _asti(page, number):
    tables = page.extract_tables()
    if len(tables) != 1 or any(len(row) != 7 for row in tables[0]):
        raise ReplayMismatch("Unexpected Asti grid")
    # Keep header and blank rows in the physical coordinate.
    for index, row in enumerate(tables[0], 1):
        cells = [_clean(x) for x in row]
        if index == 1 or not any(cells):
            continue
        name, office, secondary, identifier, raw, day, outcome = cells
        content = _Content(
            name, office, secondary, identifier, tuple(asti_positioned._activity_parts(raw)[0]),
            asti_positioned._status_applicant(outcome), outcome,
            application=_iso_date(day), raw_activities=raw,
        )
        yield number, content, f"p{number}:t1:r{index}"


def _laquila(stream, key, pages):
    listed = key == "laquila-listed"
    rows, _ = laquila_tables._table_rows(stream, key, pages=pages, listed=listed)
    for row in rows:
        day = _iso_date(row["primary_date_raw"])
        note, activity = row["note_raw"], row["activity_raw"]
        status = "listed" if listed else "pending"
        if listed and note.casefold() == "aggiornamento in corso":
            status = "renewal_update_in_progress"
        content = _Content(
            row["name"], row["office"], row["secondary"], row["identifier_raw"],
            (activity,) if activity else (), status, note,
            application="" if listed else day, listing=day if listed else "",
            expiry=_iso_date(row["expiry_raw"]),
            raw_expiry=(row["expiry_raw"],) if listed else (),
            raw_activities="" if listed else activity,
        )
        yield row["page"], content, f'p{row["page"]}:t1:r{row["row"]}'


def _regions(page, anchors, reader):
    """Recover the same reviewed bands, without assigning positions by sequence."""
    if reader is avellino_positioned:
        yield "", (0, float(page.width)), anchors, reader._row_bounds(anchors, float(page.height))
        return
    used = set()
    for number, table in enumerate(page.find_tables(), 1):
        left, top, right, bottom = map(float, table.bbox)
        members = []
        for anchor in anchors:
            centre = (anchor["top"] + anchor["bottom"]) / 2
            if left <= anchor["x0"] <= right and top <= centre <= bottom:
                box = tuple(anchor[k] for k in ("x0", "x1", "top", "bottom"))
                if box in used:
                    raise ReplayMismatch("Date anchor in multiple tables")
                used.add(box)
                members.append(anchor)
        if members:
            bounds = reader._row_bounds(members, reader._header_bottom(table), bottom)
            yield f":t{number}", (left, right), members, bounds


def _geometry(page, number, table, anchor, bounds, date_column, cell, reader):
    """Locate only the date text itself, in thousandths of a point from top left."""
    x0, x1, top, bottom = (anchor[k] for k in ("x0", "x1", "top", "bottom"))
    if not (0 <= x0 < x1 <= float(page.width) and 0 <= top < bottom <= float(page.height)):
        raise ReplayMismatch("Invalid date bounding box")
    if (not date_column[0] <= x0 < x1 <= date_column[1]
            or not bounds[0] <= top < bottom <= bounds[1]
            or reader._compact(cell) != anchor["value"]):
        return None
    a, b, c, d = (round(n * 1000) for n in (x0, x1, top, bottom))
    if a >= b or c >= d:
        return None
    return f"p{number}{table}:x{a}-{b}:y{c}-{d}"


def _positioned(page, number, cfg):
    avellino = cfg["authority_key"] == "avellino"
    listed = cfg["population_scope"] == "listed"
    reader = avellino_positioned if avellino else benevento_positioned
    layout = reader._LISTED if listed else reader._APPLICANTS
    words = page.extract_words(
        use_text_flow=False, keep_blank_chars=False,
        x_tolerance=2 if avellino else 1, y_tolerance=3 if avellino else 2,
    )
    anchors = sorted(
        (a for a in reader._date_spans(words) if layout.anchor_x_min <= a["x0"] < layout.anchor_x_max),
        key=lambda a: (a["top"], a["x0"]),
    )
    date_field = "date" if avellino else ("listing_date" if listed else "application_date")
    columns = {name: (x0, x1) for name, x0, x1 in layout.columns}
    for table, (left, right), members, bands in _regions(page, anchors, reader):
        x0, x1 = columns[date_field]
        date_column = max(left, x0), min(right, x1)
        if any(b["top"] - a["top"] < (4 if avellino else 5)
               for a, b in zip(members, members[1:])):
            raise ReplayMismatch("Ambiguous date bands")
        for anchor, band in zip(members, bands, strict=True):
            cells = {k: reader._text_in_band(words, *column, *band)
                     for k, column in columns.items()}
            position = _geometry(
                page, number, table, anchor, band,
                date_column, cells[date_field], reader,
            )
            day = _iso_date(anchor["value"])
            raw_expiry = cells.get("expiry", "")
            content = _Content(
                cells["name"], cells["office"], cells.get("secondary", ""),
                cells["identifier"], tuple(_activities(cells["activities"])),
                "listed" if listed else "pending", cells.get("update", ""),
                application="" if listed else day, listing=day if listed and not avellino else "",
                expiry=day if listed and avellino else _iso_date(raw_expiry),
                raw_expiry=(raw_expiry,) if raw_expiry and not _iso_date(raw_expiry) else (),
            )
            yield number, content, position


def _read(stream, cfg, pages):
    area = cfg["authority_key"]
    if area == "laquila":
        yield from _laquila(stream, cfg["source_key"], pages)
        return
    with pdfplumber.open(stream) as pdf:
        if len(pdf.pages) != pages:
            raise ReplayMismatch("Different page count")
        for number, page in enumerate(pdf.pages, 1):
            if area == "asti":
                yield from _asti(page, number)
            else:
                yield from _positioned(page, number, cfg)
            page.close()


def _join(lookup, evidence, existing, table):
    """Require the full page-specific multiset, then refine only unique content."""
    expected = Counter(lookup.values())
    count = Counter(content for _, content in lookup.values())
    matched, positions = {}, set()
    for page, content, position in evidence:
        if expected[page, content] < 1:
            raise ReplayMismatch("Changed physical page or content")
        expected[page, content] -= 1
        if position is None:
            continue
        pattern = rf"p{page}:t1:r[1-9][0-9]*" if table else (
            rf"p{page}(?::t[1-9][0-9]*)?:x[0-9]+-[0-9]+:y[0-9]+-[0-9]+"
        )
        if position in positions or not re.fullmatch(pattern, position):
            raise ReplayMismatch("Invalid or repeated physical coordinate")
        positions.add(position)
        if count[content] == 1 and content.name and content.office:
            matched[content] = position
    if any(expected.values()):
        raise ReplayMismatch("Incomplete physical page census")
    result = dict(existing)
    for locator, (_, content) in lookup.items():
        if content in matched:
            result[locator] = dict(
                existing[locator], positions=[matched[content]],
                precision="row" if table else "geometry",
                rule="profile-table-row-v1" if table else "profile-date-anchor-v1",
            )
    return result


def refine(path, cfg, selected, existing):
    """Refine a successful locator_replay.replay result, never replacing its page."""
    with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
        try:
            pin, lookup = _baseline(cfg, selected, existing)
            body = Path(path).read_bytes()
            if sha256(body).hexdigest() != pin.sha:
                raise ReplayMismatch("Different page profile capture")
            evidence = _read(BytesIO(body), cfg, pin.pages)
            return _join(lookup, evidence, existing, cfg["authority_key"] in {"asti", "laquila"})
        except ReplayMismatch:
            raise
        except Exception:
            # Reader exceptions may include literal source values.
            raise ReplayMismatch("Page profile evidence failed") from None
