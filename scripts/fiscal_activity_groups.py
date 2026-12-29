"""Private, reversible comparison of the activity stratum of job 162259293496."""
from collections import Counter, defaultdict
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import dataclass
from io import BytesIO
from itertools import combinations, groupby
import logging
import os
import re
import unicodedata
from zipfile import ZipFile

import fiscal_partial_sources as prior
from white_list_archive.acquisition import oristano_intake as oi, savona_intake as sv
from white_list_archive.parsers import venezia_selective as vs

vi = vs.vi
_require, key = prior._require, prior.key
# Only public digests. The baseline binds the suppressed values as JSON null.
PROFILE = "20c9899e7f2cf9d497fb0c32b09e6fb203f9a0d2d70c0f50d1199e6886a2a9be"
TARGETS = "9f93570d4e902666dfb1d6c6e5aa0bdd172ea2e8b48242b5b56e8714c22795d4"
TOTAL = 483
FIXED = dict(publication_approved=False, recoverable_cards=None, decision_only_cards=None,
             administrative_positions=None, companies=None, writes=0, approvals=0, publications=0)
EXPECTED = dict(FIXED, status="compared", previous_job=162259293496, detailed=85088, series=6,
                selected=2518, cards=921, minimal=1597, repeated=521, activity=TOTAL, round_trip=TOTAL)
OUTCOMES = ("heading_review", "activity_review", "outside_evidence", "multiple_references",
            "calendar_review", "different_calendars", "different_attributes",
            "one_reference_calendar_hold", "one_reference_other_hold", "one_reference_role",
            "same_attributes_calendar_hold", "same_attributes_other_hold", "same_attributes_role")
# Previously disclosed margins for the partial and mixed-access reviews and
# the documentary trials. No reclassification of the other suppressed groups.
ANCHORS = (0, 11, 29, 34, 43, 57, 85, 104, 112, 166, 177, 192, 281, 319, 321, 332, 412, 479, TOTAL, 509, 521)


def _digest(obj):
    return prior.companies.digest(prior.companies.encode(obj))


def _select(targets, repeated, fields):
    """Use only the one disclosed outcome, after the national and card-overlap vetoes."""
    batches, needed, seen = [], defaultdict(dict), set()
    for cohort in repeated:
        if prior._split([fields[prior._position(row)] for row in cohort]) != "activity":
            continue
        first = cohort[0]
        scope, sha, _ = prior._position(first)
        area, _, source, role, day = scope
        pair = prior._pair(first)
        cfg = prior.mixed.selective.config(area, role, day)
        _require(source != "savona-applicants" and key(targets[source]) == key(cfg) == scope
                 and sha == targets[source]["sha256"] == cfg["sha256"]
                 and len(cohort) > 1 and pair not in seen and pair[0] and prior.companies.valid_number(pair[1]))
        seen.add(pair)
        allowed = {"listed", "renewal_update_in_progress"} if role == "listed" else {"pending"}
        for row in cohort:
            loc = prior._locator(row)
            _require(key(row) == scope and row["capture_sha256"] == sha and prior._pair(row) == pair
                     and row["parser_name"] == cfg["parser"] and row["parser_version"] == prior.mixed.selective.version(cfg)
                     and row["source_status"] in allowed | {"other_or_unknown"} and not row.get("reader_review")
                     and re.fullmatch(prior.mixed.LOCATORS[area], loc) and loc not in needed[source])
            needed[source][loc] = row
        batches.append(tuple(map(prior._position, cohort)))
    _require(sum(map(len, batches)) == TOTAL)
    return batches, needed


@dataclass(frozen=True, repr=False)
class _Attributes:
    # Entire non-activity transcription, including blank cells, labels and
    # notes. A protocol is a literal documentary reference within this file.
    scope: tuple
    header: tuple
    values: tuple
    dates: tuple
    status: str
    hold: str
    reference: str
    bound: bool


@dataclass(frozen=True, repr=False)
class _Link:
    locus: str
    ordinal: tuple
    slot: int
    activity: str


def _reference(header, values):
    slots = [i for i, label in enumerate(header) if re.fullmatch(
        r"(?:n|nr|numero)?(?:prot|protocollo|fascicolo)(?:istanza|domanda)?",
        re.sub(r"[\s._°-]", "", (label or "").casefold()))]
    if len(slots) == 1:
        token = values[slots[0]] or ""
        if vi._REF.fullmatch(token) and not vi._DATE.fullmatch(token):
            return token
    return ""


def _observation(row, name, code, heading, activity, dates, *, header, values, slot,
                 bound, reason="", ordinal=(), reference=""):
    """Independently attest exactly the three fields bound by the first check."""
    pos = prior._position(row)
    result = {}
    prior._bind(result, {pos[2]: row}, pos[2], name, code, heading, activity, dates)
    projected = result[pos[2]]
    _require(projected[1] and reason in {"", "calendar", "status", "identity"})
    unknown = row["source_status"] == "other_or_unknown"
    _require(not reason or unknown)
    hold = "calendar_hold" if reason == "calendar" else "other_hold" if unknown else "role"
    attrs = _Attributes(pos[:2], header, values, dates, row["source_status"], hold, reference,
                        bound and projected[0] != "heading_review")
    return projected, attrs, _Link(pos[2], ordinal, slot, activity)


def _venezia(body, role, wanted):
    pages, n, _ = vs.PROFILE[role]
    with vs.pdfplumber.open(BytesIO(body)) as pdf:
        _require(len(pdf.pages) == pages)
        grid, counts, day = vi._read_pages(pdf.pages, role)
        _require(len(grid) == n and day.isoformat() == vs.DAY and grid[0].page == 1
                 and all(counts[k] == pages for k in ("grid_pages", "title_pages", "grid_tables", "dated_pages"))
                 and counts["column_headers"] == 1 and not any(counts[k] for k in (
                     "opposite_title_pages", "outside_grid_identifiers", "conflicting_header_pages",
                     "conflicting_page_numbers", "continuation_blocked_rows")))
        header = grid[0].header
        heading = vs._header_row(pdf.pages[0], header)
    (name,), (code,) = vi._field_slots(header)
    activity, = [i for i, label in enumerate(vi._labels(header))
                 if label.startswith(("attivit", "categoria", "settore", "sezione"))]
    with vs.pypdfium2.PdfDocument(body) as pdf:
        _require(len(pdf) == pages)
        for page_no, group in groupby(grid, key=lambda r: r.page):
            with closing(pdf[page_no-1]) as page, closing(page.get_textpage()) as layer:
                _require(page.get_rotation() == 0)
                if page_no == 1:
                    bound = bool(heading and vs._agrees(heading, layer, *page.get_size()))
                for r in group:
                    loc = f"page-{r.page}!group-{r.ordinal}"
                    if loc not in wanted:
                        # Non-target rows are vetoes only. Never count them.
                        yield loc, r.cells, None
                        continue
                    _require(r.ruled and r.header == header and r.inherited == (page_no > 1)
                             and vs._agrees(r, layer, *page.get_size()))
                    _, _, _, status, reason, _ = vs._item(r, role, day, True)
                    _require(wanted[loc]["source_status"] in {"other_or_unknown", status})
                    ident, slots = vi._witness(r, role)
                    _require(ident == code and activity not in (*slots, name, code))
                    dates = tuple(r.cells[i] for i in slots)
                    values = r.cells[:activity] + r.cells[activity+1:]
                    result = _observation(wanted[loc], r.cells[name], r.cells[code], header[code],
                                          r.cells[activity], dates, header=header, values=values,
                                          slot=activity, bound=bound, reason=reason,
                                          reference=_reference(header, r.cells) if bound else "")
                    yield loc, r.cells, result


def _ods_view(raw):
    """Second XML traversal. Respect expanded positions and explicit ODF whitespace."""
    from lxml import etree

    table, office, text = oi.TABLE, oi.OFFICE, oi.TEXT
    with ZipFile(BytesIO(raw)) as z:
        xml = oi.ods._entry(z, "content.xml", oi.ods.MAX_CONTENT)
    _require(b"<!DOCTYPE" not in xml and b"<!ENTITY" not in xml)
    root = etree.fromstring(xml, etree.XMLParser(resolve_entities=False, no_network=True))

    def literal(node):
        parts = [node.text or ""]
        for child in node:
            parts.extend((" " if child.tag in {text+"s", text+"tab", text+"line-break"}
                          else literal(child), child.tail or ""))
        return "".join(parts)

    result = {}
    for i, sheet in enumerate(root.findall(f"./{office}body/{office}spreadsheet/{table}table"), 1):
        section = oi._section(sheet.get(table+"name", ""))
        hidden = sheet.get(table+"display", "true") != "true" or any(
            col.get(table+"visibility", "visible") != "visible" for col in sheet.iter(table+"table-column"))
        y = 0
        for line in sheet.iter(table+"table-row"):
            y += oi.ods._repeat(line, "number-rows-repeated", oi.ods.MAX_ROWS)
            _require(y <= oi.ods.MAX_ROWS)
            x, values = 0, {}
            visible = not hidden and line.get(table+"visibility", "visible") == "visible"
            for c in line:
                if c.tag not in {table+"table-cell", table+"covered-table-cell"}:
                    continue
                x += oi.ods._repeat(c, "number-columns-repeated", oi.ods.MAX_COLS)
                s = vs._text(" ".join(literal(node) for node in c.findall(text+"p")))
                if s:
                    values[x] = (s, c.get(office+"date-value", ""))
            if len(values) == 1:
                section = oi._section(next(iter(values.values()))[0]) or section
            if values:
                result[i, y] = (section, visible, values)
    return result


def _oristano(body, role, wanted):
    book = oi._read_book(body, role)
    headers = {}
    for slots, labels, _ in oi._sheets(body, role):
        if len(labels) == 1 and labels[0][0] < oi.ods.LEADING_NONEMPTY_ROWS:
            index, layout = labels[0]
            headers[slots[index].sheet] = (slots[index], layout)
    witness = _ods_view(body)
    for r in book.records:
        s = r.slot
        loc = f"sheet-{s.sheet}!{s.row}"
        cells = tuple(v.text for v in s.cells.values())
        if loc not in wanted:
            yield loc, cells, None
            continue
        header, cols = headers[s.sheet]
        _require(r.population == role and r.header_bound and header.row < s.row and r.section
                 and not (s.sheet == 2 and role == "listed"))
        section, visible, check = witness[s.sheet, s.row]
        _, titled, labels = witness[s.sheet, header.row]
        def compare(slot):
            return {i: (c.text, c.iso) for i, c in slot.cells.items()}
        bound = (section == r.section and visible and titled and check == compare(s)
                 and labels == compare(header) and all(c.usable for slot in (s, header) for c in slot.cells.values()))
        fields, titles = s.plain(), header.plain()
        names = ("listing", "expiry") if role == "listed" else ("application",)
        dates = tuple(fields.get(cols.get(k)) for k in names)
        ordinal = tuple((i, fields[i]) for i in fields if i == 1 and not s.cells[i].iso
                        and oi.ods.ASCII_ORDINAL.fullmatch(fields[i])
                        and oi.ods._header_key(titles.get(i, "")) in {"n", "nr", "progressivo", "n progressivo"})
        indexes = {i for i, _ in ordinal}
        values = tuple(sorted((i, v) for i, v in compare(s).items() if i not in indexes))
        if wanted[loc]["source_status"] != "other_or_unknown":
            _require(wanted[loc]["requested_activities"] == ["Sezione "+r.section])
        result = _observation(wanted[loc], fields[cols["name"]], fields[cols["id"]], titles[cols["id"]],
                              r.section, dates, header=tuple(sorted(compare(header).items())), values=values,
                              slot=-1, bound=bound, ordinal=ordinal)
        yield loc, cells, result


def _savona(body, role, wanted):
    _require(role == "listed")
    grid, signals = sv._read(body, role, sv.DEC23)
    _require(signals.get("footer_update_date") == sv.DEC23.day.isoformat()
             and signals["counts"]["role_in_title_rows"] == sv.DEC23.profile[role][0]
             and sv._confirmed_wording(grid, signals["pdfium_comparison"], sv.DEC23))
    selected = [r for r in grid if f"page-{r.page}!{r.row}" in wanted]
    _require(sv._cross_check(body, selected)["all_cells_match"] == len(selected))
    with sv.pdfplumber.open(BytesIO(body)) as pdf, sv.pypdfium2.PdfDocument(body) as other:
        for page_no, rows in groupby(grid, key=lambda r: r.page):
            for r in rows:
                loc = f"page-{r.page}!{r.row}"
                if loc not in wanted:
                    yield loc, r.cells, None
                    continue
                _require(r.role == role and wanted[loc]["source_status"] in {"other_or_unknown", r.status_candidate})
                heading = vs._header_row(pdf.pages[page_no-1], r.header)
                with closing(other[page_no-1]) as page, closing(page.get_textpage()) as layer:
                    bound = bool(heading and not page.get_rotation() and vs._agrees(heading, layer, *page.get_size()))
                _require(sv._label(r.header[3]).startswith("attivit"))
                result = _observation(wanted[loc], r.cells[1], r.cells[4], r.header[4], r.cells[3],
                                      tuple(r.cells[i] for _, i, _ in r.dates), header=r.header,
                                      values=r.cells[1:3]+r.cells[4:], slot=3, bound=bound,
                                      ordinal=((0, r.cells[0]),))
                yield loc, r.cells, result


def _restore(attr, link):
    """Reinsert printed ordinals and activity cells at their original column positions."""
    if link.slot == -1:
        # An ODS section is outside the data row. Retain all occupied, expanded slots.
        _require(attr.scope[0][0] == "oristano")
        cells = [(i, s) for i, (s, _) in attr.values] + list(link.ordinal)
        _require(len(cells) == len(dict(cells)))
        return tuple(v for _, v in sorted(cells))
    added = (*link.ordinal, (link.slot, link.activity))
    _require(len(added) == len(dict(added)) and len(attr.header) == len(attr.values)+len(added))
    cells = list(attr.values)
    for i, value in sorted(added):
        _require(0 <= i <= len(cells))
        cells.insert(i, value)
    return tuple(cells)


def _read(cache, targets, needed, fields):
    """No client. Reuse exactly the byte strings which passed the previous controlled read."""
    records, veto = {}, set()
    for source, wanted in needed.items():
        area, _, _, role, _ = key(targets[source])
        sha = targets[source]["sha256"]
        body = cache[sha]
        _require(isinstance(body, bytes) and prior.companies.digest(body) == sha)
        read = {"venezia": _venezia, "oristano": _oristano, "savona": _savona}[area]
        index, found, scanned = defaultdict(set), {}, set()
        for loc, cells, result in read(body, role, wanted):
            _require(loc not in scanned)
            scanned.add(loc)
            # A match outside this exact pair, including on an unheaded or
            # withheld row of this document, can only withhold credit.
            for cell in cells:
                if cell:
                    index["name", prior.mixed.national._label(cell)].add(loc)
                    for token in prior.mixed.national._ids(cell):
                        index["number", token].add(loc)
                    for token in vi._REF.findall(cell) + vi._REF.findall("".join(cell.split())):
                        index["ref", token.upper()].add(loc)
            if result is not None:
                pos = prior._position(wanted[loc])
                projected, attrs, link = result
                _require(projected == fields[pos] and link.locus == loc and attrs.scope == pos[:2]
                         and _restore(attrs, link) == cells)
                found[loc] = (attrs, link)
                records[pos] = (attrs, link)
        _require(found.keys() == wanted.keys())
        locations = defaultdict(set)
        for loc, row in wanted.items():
            locations[prior._pair(row)].add(loc)
        for loc, row in wanted.items():
            name, number = prior._pair(row)
            here = locations[name, number]
            ref = found[loc][0].reference
            if (index["name", prior.mixed.national._label(name)] - here
                    or index["number", number.lstrip("0")] - here
                    or ref and index["ref", ref.upper()] - here):
                veto.add(prior._position(row))
    _require(len(records) == TOTAL)
    return records, veto


def _activity_key(text):
    """Possible aliases only veto an activity distinction. Keep the literal evidence intact."""
    roman = prior.companies._sections([text])
    section = oi._section(text) or (roman[0] if roman else None)
    if re.fullmatch(r"[1-9]|10", text.strip()):
        section = oi.SECTIONS[int(text)-1]
    if section:
        return section
    return "".join(c for c in unicodedata.normalize("NFKC", text).upper() if c.isalnum())


def _factor(records):
    """Keep one exact attribute tuple with child links, then verify every occurrence anew."""
    blocks = defaultdict(list)
    for position, (attributes, link) in records.items():
        _require(position == (*attributes.scope, link.locus))
        blocks[attributes].append(link)
    expanded = [((*attr.scope, item.locus), (attr, item)) for attr, links in blocks.items() for item in links]
    _require(len(expanded) == len(records) and dict(expanded) == records)
    return blocks


def _classify(batch, records, veto):
    part = {pos: records[pos] for pos in batch}
    _require(len(part) == len(batch) > 1 and len({pos[:2] for pos in batch}) == 1)
    blocks = _factor(part)
    if not all(attr.bound for attr in blocks):
        return "heading_review"
    distinct = {_activity_key(link.activity) for _, link in part.values()}
    if not all(distinct) or len(distinct) != len(part):
        return "activity_review"
    if veto.intersection(part):
        return "outside_evidence"
    refs = {a.reference for a in blocks}
    if all(refs) and len(refs) > 1:
        return "multiple_references"
    if any(not a.dates or not all(a.dates) for a in blocks):
        return "calendar_review"
    if len({a.dates for a in blocks}) != 1:
        return "different_calendars"
    if len(blocks) != 1:
        return "different_attributes"
    attr, = blocks
    return ("one_reference_" if attr.reference else "same_attributes_") + attr.hold


def _safe(values):
    """All unions and subtractable complements, including those from previous reports."""
    totals = {0}
    for n in values:
        totals |= {s+n for s in totals}
    totals |= {TOTAL-s for s in totals}
    return not any(0 < abs(n-a) < 10 for n in totals if n not in (0, TOTAL) for a in ANCHORS)


def _group_count(n):
    # This is the one overall literal-pair count, never a second breakdown.
    # Do not expose a small excess over two observations per pair.
    if n < 10 or TOTAL-2*n < 10 or any(0 < abs(n-ref) < 10 for ref in (48, 125)):
        return None
    return n


def _summary(sizes):
    """A single disjoint partition of observations, with a second threshold on pair counts."""
    _require(sizes.keys() <= set(OUTCOMES) and all(type(n) is int and n >= 2
             for items in sizes.values() for n in items))
    counts = {k: sum(sizes.get(k, ())) for k in OUTCOMES}
    groups = {k: len(sizes.get(k, ())) for k in OUTCOMES}
    total = sum(groups.values())
    _require(sum(counts.values()) == TOTAL)
    positive = tuple(k for k in OUTCOMES if counts[k])
    eligible = tuple(k for k in positive if groups[k] >= 10 and _safe([counts[k]]))
    visible = ()
    for n in reversed(range(1, len(eligible)+1)):
        if len(positive)-n == 1:
            continue
        options = [v for v in combinations(eligible, n)
                   if not 0 < total-sum(groups[k] for k in v) < 10 and _safe(counts[k] for k in v)]
        if options:
            visible = max(options, key=lambda v: sum(counts[k] for k in v))
            break
    return dict(EXPECTED, literal_pairs=_group_count(total),
                outcomes={k: counts[k] if total >= 10 and (k in visible or not counts[k]) else None
                          for k in OUTCOMES})


def complete(activity):
    """Fail closed on stale populations, unexpected fields, incomplete or unsafe margins."""
    if (type(activity) is not dict or set(activity) != EXPECTED.keys() | {"outcomes", "literal_pairs"}
            or any(type(activity[k]) is not type(v) or activity[k] != v for k, v in EXPECTED.items())):
        return False
    table = activity["outcomes"]
    if type(table) is not dict or set(table) != set(OUTCOMES):
        return False
    visible = [v for v in table.values() if v is not None]
    if any(type(n) is not int or n != 0 and not 20 <= n <= TOTAL for n in visible):
        return False
    pairs, hidden, rest = activity["literal_pairs"], len(table)-len(visible), TOTAL-sum(visible)
    if pairs is not None and (type(pairs) is not int or _group_count(pairs) != pairs
                              or pairs < 10*(sum(n > 0 for n in visible)+bool(hidden))
                              or pairs > sum(n//2 for n in visible)+rest//2):
        return False
    return (hidden != 1 and (rest == 0 if not hidden else rest >= max(20, 2*hidden))
            and _safe(visible))


def run(report, copies, targets, repeated, fields):
    """Use only the completed partial-sources replay. Return no locators, text or private hashes."""
    previous = logging.root.manager.disable
    stage = "baseline"
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as stream, redirect_stdout(stream), redirect_stderr(stream):
            _require(_digest(report) == PROFILE and _digest(targets) == TARGETS)
            stage = "selection"
            batches, needed = _select(targets, repeated, fields)
            stage = "cells"
            records, veto = _read(copies.cache, targets, needed, fields)
            stage = "attributes"
            sizes = defaultdict(list)
            for batch in batches:
                sizes[_classify(batch, records, veto)].append(len(batch))
            stage = "summary"
            result = _summary(sizes)
            _require(complete(result))
            return result
    except (Exception, SystemExit):
        return dict(FIXED, status="held_"+stage)
    finally:
        logging.disable(previous)
