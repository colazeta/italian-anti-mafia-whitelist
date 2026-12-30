"""Compare two frozen Parma pairs privately. No row, identifier or date promotion."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, field
from datetime import datetime
from io import BytesIO
import logging
import os
import re

from white_list_archive.acquisition import parma_nov13_source as november
from white_list_archive.acquisition.dec03_landing_review import (
    HOST, MAX_HTML, _Anchors, _date_label, _population_label, _read,
)
from white_list_archive.acquisition.napoli_dec07_heading import (
    DATES, MAX_HEADER_CHARS, MAX_HEADER_HEIGHT, MAX_PAGES,
)
from white_list_archive.parsers.multi_prefecture_tables import (
    _DMY_SLASH, _clean, _iso_date, _status_parma,
)
from white_list_archive.publishing.publication_handoff import _digest


# Last public state with the selected originals and landing checked together.
_ROOT = HOST + "/sites/default/files/0/2026-09/"
_SEPTEMBER = (
    ("listed", _ROOT + "elenco-white-list-iscritte-5-settembre-2026-1.pdf",
     "f433f212755b91762b0ca75f5e2677c36e0a3b316c507a834e642b51b4260bec", 1476569, "2026-09-05"),
    ("applicant", _ROOT + "elenco-imprese-richiedenti-white-list-5-settembre-2026-1.pdf",
     "7b9b3b21d34467c67c461858e888a83e2a54fc982a1d73711f428175ac518be0", 1476569, "2026-09-05"),
)
_PAIRS = (
    ("selected", "44a68d9c0982a3f930c86a213d8ebb4d07534bde",
     "de12d7dd678258734d9952a1b1c9f1be92b84e8cd12a50394bbc1d5a51e28aa8", 129216, _SEPTEMBER),
    ("candidate", "506e681e4b7ac85ac57ede4c2845612c982216d1",
     "aaa5f6cc5b79e8f1c4a4374632a1478512e2262571f3517487d595d17b9f3963", 129702, november.PINS),
)
# One aggregate digest, in source ordinal order. See docs/operations/parma-population.md.
_SELECTED = (1893, 1036, 1886, "53ea856389a937956c5ac9c76326f77a0b0015db2ebefd4cceda2234cb1e76a6")


def _explicit(text, role, day):
    text = _clean(text).casefold()
    if len(text) > MAX_HEADER_CHARS or _population_label(text) != role:
        return False
    dates = list(DATES.finditer(text))
    return (len(dates) == 1 and _date_label(text, day)
            and bool(re.search(r"\b(?:aggiornat[oaie]\s+al|aggiornamento\s*(?:al|del|:)|"
                               r"edizione\s*(?:del|:)|iscritt[ei]\s+al|richiedent[ie]\s+al)\s*$",
                               text[:dates[0].start()])))


def _anchors(raw, pins):
    parser = _Anchors(november.LANDING[0], [p[1] for p in pins])
    parser.feed(raw.decode("utf-8", errors="strict"))
    parser.close()
    if parser.current is not None:
        raise ValueError("Unclosed Parma anchor")
    result = {}
    for role, url, _, _, day in pins:
        labels = parser.labels[url]
        matched = len(labels) == 1 and _population_label(labels[0]) == role
        result[role] = dict(exact_role_anchor=matched,
                            explicit_date_on_anchor=matched and _explicit(labels[0], role, day))
    return result


def _header(cells):
    """Only labelled columns within the same table can support a cross-role check."""
    if len(cells) < 6:
        return None
    labels = [re.sub("[^a-z0-9]", "", v.casefold()) for v in cells[:6]]
    if not (labels[0].startswith("sezione")
            and re.search("denominazione|ragionesociale|impresa|ditta", labels[1])
            and re.search("sede|indirizzo", labels[2])
            and re.search("codicefiscale|partitaiva|cfpiva|pivacf|^cf$|^piva$", labels[3])):
        return None
    if re.search("istanza|domanda|presentazione", labels[4]) and re.search("esito|stato", labels[5]):
        return "application"
    if "iscrizione" in labels[4] and re.search("scadenza|validita", labels[5]):
        return "registration"
    return None


def _valid_date(value):
    if not _DMY_SLASH.fullmatch(value):
        return False
    try:
        datetime.strptime(value, "%d/%m/%Y")
        return True
    except ValueError:
        return False


@dataclass(repr=False)
class _Grid:
    """Ephemeral evidence only. None of these text-bearing fields leaves run()."""

    text: list = field(default_factory=list)
    physical: list = field(default_factory=list)
    memberships: list = field(default_factory=list)
    composite: Counter = field(default_factory=Counter)
    outcome_classes: set = field(default_factory=set)
    counts: Counter = field(default_factory=Counter)
    dated_heading: bool = False

    def observe(self, page, table, cells, boxes, second, profile):
        self.physical.append((page, table, tuple(boxes), cells))
        exact = True
        last = None
        for box, value in zip(boxes, cells, strict=True):
            if (not box or box[0] >= box[2] or box[1] >= box[3] or
                    (last and (last[2] > box[0] + .5 or abs(last[1] - box[1]) > .5
                               or abs(last[3] - box[3]) > .5))):
                self.counts["uncertain_cells"] += 1
                exact = False
                continue
            last = box
            again = _clean(second(box))
            if again != value:
                reason = ("spacing_differences" if again.replace(" ", "") == value.replace(" ", "")
                          else "text_differences")
                self.counts[reason] += 1
                exact = False
        self.counts["agreed_grid_rows"] += exact
        header = _header(cells)
        if header:
            if exact:
                self.counts[header + "_headers"] += 1
            else:
                self.counts["header_reading_holds"] += 1
            return header if exact else None
        if not cells or not cells[0].casefold().startswith("sezione "):
            self.counts["other_grid_rows"] += 1
            # Never carry a column interpretation through an unrecognised header.
            return None if any(cells) else profile
        self.counts["sector_rows"] += 1
        if len(cells) < 6 or not _DMY_SLASH.fullmatch(cells[4]):
            self.counts["outside_selected_shape"] += 1
            return profile
        # Preserve the selected parse_parma predicate even for an impossible date.
        # Do not interpret the second date of a listing as an application outcome.
        self.memberships.append(cells[:6])
        self.counts["two_date_rows"] += bool(_DMY_SLASH.fullmatch(cells[5]))
        if any(cells[6:]):
            self.counts["nonempty_tail_rows"] += 1
        if not exact:
            self.counts["sector_reading_holds"] += 1
        elif not profile:
            self.counts["sector_header_holds"] += 1
        elif not all(cells[1:6]) or not _valid_date(cells[4]):
            self.counts["sector_value_holds"] += 1
        elif ((profile == "registration" and not _valid_date(cells[5]))
              or (profile == "application" and _DMY_SLASH.fullmatch(cells[5]))):
            self.counts["sector_value_holds"] += 1
        else:
            self.counts[profile + "_memberships"] += 1
            if profile == "application":
                self.outcome_classes.add(_status_parma(cells[5]))
            # A repeated literal tuple is not a resolved business identity.
            self.composite[cells[:4]] += 1
        return profile

    def projection(self):
        groups = {}
        for section, *values in self.memberships:
            sections = groups.setdefault(tuple(values), [])
            if section not in sections:
                sections.append(section)
        rows = [[name, office, raw, _iso_date(day), outcome, _status_parma(outcome), sections]
                for (name, office, raw, day, outcome), sections in groups.items()]
        return len(self.memberships), len(rows), sum(len(row[-1]) for row in rows), _digest(rows)


def _reader(page):
    """Read the second engine's character boxes once per page, preserving line order."""
    lines = []
    for block in page.get_textpage().extractRAWDICT()["blocks"]:
        if block["type"] != 0:
            continue
        for line in block["lines"]:
            glyphs = [(char["bbox"], char["c"]) for span in line["spans"] for char in span["chars"]]
            if glyphs:
                lines.append((min(b[1] for b, _ in glyphs), max(b[3] for b, _ in glyphs), glyphs))

    def read(box):
        x0, y0, x1, y1 = box
        return "\n".join(
            "".join(c for (a, b, d, e), c in glyphs if x0 < d and x1 > a and y0 < e and y1 > b)
            for top, bottom, glyphs in lines if y0 < bottom and y1 > top
        )

    return read


def _inspect(raw, role, day):
    import pdfplumber
    import pymupdf

    grid = _Grid()
    with pdfplumber.open(BytesIO(raw)) as first, pymupdf.open(stream=raw, filetype="pdf") as second:
        if not 0 < len(first.pages) == len(second) <= MAX_PAGES:
            raise ValueError("Parma page count")
        for i, page in enumerate(first.pages):
            other = second[i]
            if (other.rotation or not 0 < page.width <= 3000 or not 0 < page.height <= 3000
                    or abs(float(page.width) - other.rect.width) > .5
                    or abs(float(page.height) - other.rect.height) > .5):
                raise ValueError("Parma coordinate spaces")
            second_read = _reader(other)
            grid.text.append(_clean(page.extract_text()))
            tables = page.find_tables()
            if len(tables) > 16:
                raise ValueError("Parma table limit")
            grid.counts["pages_without_tables"] += not tables
            grid.counts["tables"] += len(tables)
            if not i and tables:
                top = min(MAX_HEADER_HEIGHT, min(t.bbox[1] for t in tables))
                if 0 < top <= page.height:
                    box = (0, 0, page.width, top)
                    title = _clean(page.crop(box).extract_text())
                    grid.dated_heading = (title == _clean(second_read(box))
                                          and bool(re.search(r"\bprefettura di parma\b", title.casefold()))
                                          and _explicit(title, role, day))
            for j, table in enumerate(tables):
                profile = None
                for row, values in zip(table.rows, table.extract(), strict=True):
                    if len(values) > 32 or len(grid.physical) >= 8000:
                        raise ValueError("Parma grid limit")
                    cells = tuple(_clean(v) for v in values)
                    profile = grid.observe(i, j, cells, row.cells, second_read, profile)
            page.close()
    return grid


def _compare(left, right, selected):
    shared = left.composite & right.composite if left.composite and right.composite else None
    result = dict(
        same_page_text=bool(any(left.text)) and left.text == right.text,
        same_physical_grid=bool(left.physical) and left.physical == right.physical,
        both_grid_readings_exact=all(g.physical and g.counts["agreed_grid_rows"] == len(g.physical)
                                     and not g.counts["pages_without_tables"] for g in (left, right)),
        same_ordered_memberships=bool(left.memberships) and left.memberships == right.memberships,
        shared_exact_sector_tuples=len(shared) if shared is not None else None,
        shared_exact_memberships=sum(shared.values()) if shared is not None else None,
    )
    if selected:
        same = (result["same_ordered_memberships"] and left.projection() == _SELECTED
                and right.projection() == _SELECTED)
        result.update(selected_projection_reproduced=same,
                      selected_groups_counted_once=_SELECTED[1] if same else None)
    return result


def _pair(store, label, revision, digest, size, pins, *, observer=None):
    result = {"robot_revision": revision, "landing_verified": False, "comparison": None}
    try:
        anchors = _anchors(_read(store, digest, size, MAX_HTML), pins)
        result["landing_verified"] = True
    except (Exception, SystemExit):
        anchors = {}
    grids = {}
    for role, _, sha, length, day in pins:
        item = result[role] = dict(anchors.get(role, {}), pdf_verified=False, inspected=False)
        try:
            raw = _read(store, sha, length, 1_500_000)
            if not raw.startswith(b"%PDF-"):
                continue
            item["pdf_verified"] = True
            grid = _inspect(raw, role, day)
            item.update(inspected=True, pages=len(grid.text), grid_rows=len(grid.physical),
                        confirmed_memberships=sum(grid.composite.values()),
                        distinct_sector_tuples=len(grid.composite),
                        observed_outcome_classes=len(grid.outcome_classes),
                        explicit_pdf_heading=grid.dated_heading, **grid.counts)
            if label == "selected":
                members, groups, sections, fingerprint = grid.projection()
                item.update(parser_memberships=members, parser_groups=groups,
                            distinct_group_sections=sections,
                            selected_fields_match=fingerprint == _SELECTED[3])
            grids[role] = grid
            if observer is not None:
                observer(label, role, raw, grid)
        except (Exception, SystemExit):
            # Never include provider or PDF exceptions, labels or partial cells.
            continue
    if set(grids) == {"listed", "applicant"}:
        result["comparison"] = _compare(grids["listed"], grids["applicant"], label == "selected")
    result["verified_role_anchors"] = sum(bool(result[p].get("exact_role_anchor")
                                               and result[p]["pdf_verified"])
                                          for p in ("listed", "applicant"))
    if result["comparison"] is not None:
        check = result["comparison"]
        if label == "selected":
            check["selected_pair_crosschecked"] = (
                check["selected_projection_reproduced"] and check["same_page_text"]
                and check["same_physical_grid"] and check["both_grid_readings_exact"]
                and result["verified_role_anchors"] == 2
                and all(not g.counts["outside_selected_shape"] and not g.counts["nonempty_tail_rows"]
                        for g in grids.values())
            )
        else:
            check["separate_column_profiles"] = (
                result["verified_role_anchors"] == 2
                and bool(grids["listed"].counts["registration_memberships"])
                and bool(grids["applicant"].counts["application_memberships"])
                and not grids["listed"].counts["application_headers"]
                and not grids["applicant"].counts["registration_headers"]
            )
    return result


def run(store, *, observer=None):
    """Six bounded, read-only object lookups. Report aggregate checks only."""
    result = {"source_edition_approved": False, "population_complete": False,
              "publications": 0, "postgresql_writes": 0, "archive_writes": 0}
    prior = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            for pair in _PAIRS:
                result[pair[0]] = _pair(store, *pair, observer=observer)
    finally:
        logging.disable(prior)
    return result
