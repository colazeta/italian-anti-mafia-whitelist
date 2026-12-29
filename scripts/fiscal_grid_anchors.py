"""Private refinements of approved PDF page evidence. No network or row output."""

from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
import re
from typing import NamedTuple

import pdfplumber

from white_list_archive.parsers import (
    ascoli_piceno_labels as ascoli,
    asti_positioned as asti,
    barletta_andria_trani_tables as bat,
    brindisi_tables as brindisi,
    cremona_combined as cremona,
    firenze_sources as firenze,
)
from white_list_archive.parsers.multi_prefecture_tables import _clean, _iso_date
from white_list_archive.publishing.publication_handoff import records_digest
from white_list_archive.semantic import table_positions
from white_list_archive.semantic.locator_replay import ReplayMismatch


class Profile(NamedTuple):
    pages: int
    rule: str
    records_sha: str


_LABEL = "grid-label-anchor-v1"
_DATE = "grid-date-anchor-v1"
_ROW = "grid-table-row-v1"

# The approved Edition pins the source bytes and scope. Pin the full projection
# separately, including source-specific fields excluded from a literal match.
SOURCES = {
    "ascoli-piceno-applicants": Profile(
        9, _LABEL, "232fdcd8c785214afc68331a2e119e4ddb7fdc74a262c116b528a2cf27235e54",
    ),
    "ascoli-piceno-listed": Profile(
        110, _LABEL, "1bbe3f58ae9a01c2dab09b435d1198d92b57f63e0fb1c65435b0d4431d57bcb8",
    ),
    "asti-listed": Profile(
        39, _DATE, "0a1f2776c6395f5211565afe265b50f9a48d89ab41ec7ede325661b2eefa0acc",
    ),
    "barletta-andria-trani-listed": Profile(
        211, _ROW, "1a35b62ab0f00d06548d63f9f238e561692b2e8132bef5932cfa6d6f486e3e43",
    ),
    "brindisi-applicants": Profile(
        3, _ROW, "7447e942e3cbb0a47958189a908c6271e16f4bf7dc3176eec9e448634a20aba1",
    ),
    "brindisi-listed": Profile(
        39, _ROW, "94a013758ea8f4311e7d28144e95764afd79d718775a29272b6d421145f4ab05",
    ),
    "cremona-combined": Profile(
        6, _ROW, "dac3aca5e19158c99cb60421bdf504e35dcc63c8b4cd6403d228eccde8757676",
    ),
    "firenze-applicants": Profile(
        9, _DATE, "0c2fd4b2c0590ac3035039ba9b6ede1d468efef2e92be77a676c712f2ae996b3",
    ),
}


def _signature(key, row):
    """No locator, page, order or observation ordinal contributes to a match."""
    fields = row["source_fields"]
    base = row["name"], row["registered_office"], row["identifier_field_raw"]
    if key.startswith("ascoli-piceno-"):
        return (*base, row["source_status"], row["outcome_raw"], row["decision_date"],
                row["observed_expiry_date"], row["application_date"],
                tuple(row["requested_activities"]), fields["requested_activities_source"])
    if key == "firenze-applicants":
        return (*base, fields["application_date_raw"], row["outcome_raw"])
    if key == "brindisi-applicants":
        return (*base, fields["requested_activities_source"],
                tuple(fields["application_date_raw_variants"]), row["outcome_raw"])
    status, note = row["source_status"], row["outcome_raw"]
    sections = tuple(fields["sections"])
    expiry = tuple(fields.get("expiry_date_raw_variants", []))
    if key == "asti-listed":
        return (*base, row["secondary_office"], status, note, sections, expiry,
                row["observed_listing_date"], row["observed_expiry_date"],
                tuple(row["requested_activities"]))
    listing = tuple(fields["listing_date_raw_variants"])
    if key == "cremona-combined":
        return (*base, status, note, sections, expiry, listing, fields["requested_activities_source"])
    return (*base, row["secondary_office"], status, note, sections, expiry, listing)


def _baseline(cfg, selected, existing):
    key = cfg["source_key"]
    if key not in SOURCES or key not in table_positions.TABLE_PAGE_ONLY:
        raise ReplayMismatch("Unreviewed grid")
    pin = table_positions.EDITIONS[key]
    profile = SOURCES[key]
    if (not pin.matches(cfg) or len(selected) != pin.count
            or records_digest(selected) != profile.records_sha):
        raise ReplayMismatch("Different grid selection")
    lookup = {}
    for row in selected:
        locator = row["record_locator"]
        if (not locator or locator in lookup or locator not in existing
                or any(row[k] != cfg[k] for k in ("source_key", "authority_key", "register_key",
                                                  "reference_date", "population_scope"))
                or row["capture_sha256"] != pin.sha
                or (row["parser_name"], row["parser_version"]) != (pin.parser, "1")):
            raise ReplayMismatch("Grid observation mismatch")
        item = existing[locator]
        pages = item["positions"]
        if (item["precision"] != "page" or item["rule"] != "source-replay-v1"
                or item["capture_sha256"] != pin.sha or item["parser"] != pin.parser
                or item["version"] != "1" or type(pages) is not list or not pages
                or (key not in table_positions.MULTI_PAGE and len(pages) != 1)
                or len(set(pages)) != len(pages)
                or any(not re.fullmatch(r"p[1-9][0-9]*", p) or int(p[1:]) > profile.pages
                       for p in pages)):
            raise ReplayMismatch("Invalid grid baseline")
        lookup[locator] = _signature(key, row), tuple(pages)
    if len(lookup) != len(existing):
        raise ReplayMismatch("Grid denominator mismatch")
    return profile, lookup


def _box(page, prefix, anchor):
    # PDF points from the top left. The label/date itself, not the whole block.
    x0, x1, top, bottom = (float(anchor[k]) for k in ("x0", "x1", "top", "bottom"))
    if not (0 <= x0 < x1 <= float(page.width) and 0 <= top < bottom <= float(page.height)):
        raise ReplayMismatch("Invalid anchor bounds")
    a, b, c, d = (round(n * 1000) for n in (x0, x1, top, bottom))
    if a >= b or c >= d:
        return None
    return f"{prefix}:x{a}-{b}:y{c}-{d}"


def _ascoli(pdf, cfg):
    listed = cfg["population_scope"] == "listed"
    marker = "Ragione Sociale:" if listed else "Azienda:"
    parse = ascoli._parse_listed_block if listed else ascoli._parse_applicant_block
    starts, pages = [], []
    offset = 0
    for p, page in enumerate(pdf.pages, 1):
        textmap = page.get_textmap(x_tolerance=2, y_tolerance=3)
        text = textmap.as_string
        for match in re.finditer(re.escape(marker), text):
            box = textmap.match_to_dict(match, return_chars=False, return_groups=False)
            coordinate = _box(page, f"p{p}", box)
            starts.append((offset + match.start(), offset + len(text), p, coordinate))
        pages.append(text)
        offset += len(text) + 1
        page.close()
    document = "\n".join(pages)
    if document.count("Aggiornato al " + ascoli._REFERENCE_DATE) != 1:
        raise ReplayMismatch("Ascoli publication marker mismatch")
    for i, (start, page_end, p, coordinate) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(document)
        # Reconstruct the approved literal block, including cross-page text.
        # The parser requires a diagnostic ordinal. Discard its locator entirely.
        row = parse(document[start:end], cfg, ordinal=0)
        if document[page_end:end].strip():
            coordinate = None
        yield _signature(cfg["source_key"], row), [(p, coordinate)]


def _firenze(page, p):
    words = page.extract_words(x_tolerance=2, y_tolerance=2, keep_blank_chars=False)
    office, code, day, outcome = firenze._header_x(words, p)
    for word in words:
        if not (firenze._DATE.fullmatch(word["text"]) and day - 5 <= word["x0"] < outcome):
            continue
        band = firenze._words_in_source_row(words, word)
        edges = (0, office, code, day, outcome, 10000)
        cells = tuple(firenze._column_text(band, a, b) for a, b in zip(edges, edges[1:]))
        if not cells[0] or not cells[2] or cells[3] != word["text"] or cells[4]:
            raise ReplayMismatch("Firenze date column mismatch")
        inside = day <= word["x0"] and word["x1"] <= outcome
        position = _box(page, f"p{p}", word) if inside else None
        yield cells, [(p, position)]


def _cremona(page, p):
    tables = page.extract_tables()
    if len(tables) != 1:
        raise ReplayMismatch("Unexpected Cremona grid")
    table = tables[0]
    if p == 1 and (len(table) < 2 or _clean(table[0][1]) != "Ragione Sociale"
                   or _clean(table[1][3]) != "Partita IVA"):
        raise ReplayMismatch("Different Cremona header")
    for r, raw in enumerate(table, 1):
        cells = [_clean(x) for x in raw]
        if (p == 1 and r <= 2) or not any(cells):
            continue
        if len(cells) != 17 or not cells[0].isdigit():
            raise ReplayMismatch("Unexpected Cremona row")
        _, name, office, identifier, start, end, note, *flags = cells
        status = cremona._status(note, start, end, r)[0]
        sections = tuple(s.removeprefix("Sezione ") for s in cremona._sections(flags, r))
        source = " ".join(f"{n}:{flag or '-'}" for n, flag in enumerate(flags, 1))
        content = (name, office, identifier, status, note, sections,
                   (end,) if end else (), (start,) if start else (), source)
        yield content, [(p, f"p{p}:t1:r{r}")]


def _brindisi_applicants(page, p):
    if not 840 <= float(page.width) <= 843:
        raise ReplayMismatch("Unexpected Brindisi applicant page")
    words = page.extract_words(x_tolerance=1, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
    if p == 1:
        brindisi._validate_applicant_header(page, "brindisi-applicants")
    for t, table in enumerate(page.find_tables(), 1):
        for r, (cells, row) in enumerate(zip(table.extract(), table.rows, strict=True), 1):
            literal = _clean(" ".join(_clean(c) for c in cells))
            tokens = brindisi._IDENTIFIER_LIKE.findall(literal)
            if not tokens:
                continue
            _, y0, _, y1 = row.bbox
            values = {k: brindisi._band_text(words, *bounds, y0, y1)
                      for k, bounds in brindisi._APPLICANT_BANDS.items()}
            if values["secondary_office"] or not all(values[k] for k in ("name", "office", "identifier")):
                raise ReplayMismatch("Brindisi applicant columns changed")
            day = values["application"]
            content = (values["name"], values["office"], values["identifier"], values["activity"],
                       (day,) if day else (), values["outcome"] or "richiedente iscrizione")
            # A matching vertical band cannot identify a side-by-side grid.
            # Require the same tokens in the physical row and the identifier band.
            aligned = tokens == brindisi._IDENTIFIER_LIKE.findall(values["identifier"])
            yield content, [(p, f"p{p}:t{t}:r{r}" if aligned else None)]


def _asti_page(page, p):
    words = page.extract_words(use_text_flow=False, keep_blank_chars=False, x_tolerance=1, y_tolerance=2)
    primary = [a for a in asti._date_spans(words) if 510 <= a["x0"] < 610]
    matched, tables = set(), 0
    for t, table in enumerate(page.find_tables(), 1):
        info = asti._section_info(table)
        if info is None:
            continue
        tables += 1
        left, top, right, bottom = map(float, table.bbox)
        anchors = [a for a in primary if top <= (a["top"] + a["bottom"]) / 2 <= bottom]
        for a in anchors:
            token = a["top"], a["x0"]
            if token in matched:
                raise ReplayMismatch("Reused Asti date anchor")
            matched.add(token)
        anchors.extend(asti._pending_anchors(table, words))
        if not anchors:
            continue
        anchors.sort(key=lambda a: (a["top"], a["x0"]))
        if any(b["top"] - a["top"] < 4 for a, b in zip(anchors, anchors[1:])):
            raise ReplayMismatch("Overlapping Asti anchors")
        bands = asti._row_bounds(anchors, asti._header_bottom(table), bottom)
        for anchor, (lo, hi) in zip(anchors, bands, strict=True):
            cells = {name: asti._text_in_band(words, x0, x1, lo, hi)
                     for name, x0, x1 in asti._LISTED_COLUMNS}
            dated = anchor["kind"] == "dated"
            position = None
            if (dated and asti._compact(cells["listing_date"]) == anchor["value"]
                    and left <= anchor["x0"] and anchor["x1"] <= min(right, 610)
                    and lo <= anchor["top"] and anchor["bottom"] <= hi):
                position = _box(page, f"p{p}:t{t}", anchor)
            cells.update(listing_date=anchor["value"] if dated else "",
                         source_status="listed" if dated else "pending",
                         section=info[0], activity=info[1], source_page=str(p))
            yield cells, position
    if not tables or len(matched) != len(primary):
        raise ReplayMismatch("Unaccounted Asti date")


def _asti(pdf):
    rows, groups = [], defaultdict(list)
    for p, page in enumerate(pdf.pages, 1):
        for cells, position in _asti_page(page, p):
            rows.append(cells)
            groups[asti._identity_key(cells)].append((p, position))
        page.close()
    if len(rows) != 521:
        raise ReplayMismatch("Asti sector denominator mismatch")
    asti._validate_listed_sector_rows(rows)
    for item in asti._group_listed(rows):
        members = groups[asti._identity_key(item)]
        end = _clean(item["expiry"])
        content = (item["name"], item["office"], item["identifier"], item["secondary"],
                   item["source_status"], item["update"], tuple(item["sections"]),
                   (end,) if end and not _iso_date(end) else (),
                   _iso_date(item["listing_date"]), _iso_date(end), tuple(item["activities"]))
        if len(item["sections"]) != len(members):
            members = [(p, None) for p, _ in members]
        yield content, members


def _sector_rows(pdf, reader):
    """Keep the original table/row before any filtering or BAT continuation join."""
    logical, markers, section = [], [], None
    for p, page in enumerate(pdf.pages, 1):
        text = page.extract_text() or ""
        match = reader._SECTION_RE.search(_clean(text) if reader is bat else text)
        new = match.group(1).upper() if match else None
        grid = [(t, r, [_clean(x) for x in raw])
                for t, table in enumerate(page.find_tables(), 1)
                for r, raw in enumerate(table.extract(), 1)]
        target = None
        if (reader is bat and logical and new in (None, section)
                and any(bat._listed_candidate(row) for _, _, row in grid)):
            target = logical[-1]
        if new:
            section = new
            markers.append((p, section))
        for t, r, row in grid:
            if reader is bat:
                if not bat._listed_candidate(row):
                    if target and bat._continuation_allowed(row):
                        target["continuations"].append(row)
                    continue
            elif (len(row) < 7 or not row[0] or not brindisi._VALID_DATE.fullmatch(row[4])
                  or any(token in " | ".join(row).casefold() for token in brindisi._ADMIN_TOKENS)):
                continue
            if not section:
                raise ReplayMismatch("Missing sector header")
            admin = reader is bat and (bat._is_admin(row) or bat._is_repeated_artifact(row))
            target = dict(base=row, continuations=[], page=p, row=r, section=section,
                          position=None if admin else f"p{p}:t{t}:r{r}")
            logical.append(target)
        page.close()
    if (tuple(markers) != reader._EXPECTED_SECTION_MARKERS
            or len(logical) != reader._EXPECTED_SECTOR_ROWS
            or Counter(item["section"] for item in logical) != reader._EXPECTED_SECTOR_COUNTS):
        raise ReplayMismatch("Section grid mismatch")
    return logical


def _sectors(pdf, key):
    reader = bat if key == "barletta-andria-trani-listed" else brindisi
    groups, statuses = defaultdict(list), Counter()
    for item in _sector_rows(pdf, reader):
        if reader is bat:
            parts = [item["base"], *item["continuations"]]
            dates = list(dict.fromkeys(d for row in parts for d in bat._date_fields(row)))
            start, end = dates[0], dates[1] if len(dates) > 1 else ""
            note = parts[0][-1] if len(parts[0]) >= 8 else ""
            if any(d not in note for d in dates[2:]):
                raise ReplayMismatch("Unexpected sector dates")
            text = _clean(" ".join(" ".join(row) for row in parts)).casefold()
            renewal = "aggiornamento" in text or "aggiornament o" in text
            name, office, raw = bat._row_name(item), bat._row_office(item), bat._identifier_raw(parts)
            secondary = ""
        else:
            name, office, secondary, raw, start, end, note = item["base"][:7]
            renewal = "rinnovo" in note.casefold() or "aggiornamento" in note.casefold()
        ids = reader._strict_identifiers(raw)
        identity = ("id", *sorted(ids)) if ids else ("name", name.casefold())
        loc = dict(source_key=key, page=item["page"], row=item["row"])
        dates = (reader._semantic_date_key(start, **loc),
                 reader._semantic_date_key(end, **loc) if end or reader is brindisi else "")
        status = "renewal_update_in_progress" if renewal else "listed"
        statuses[status] += 1
        groups[identity, dates, status, note.casefold()].append(
            (name, office, raw, secondary, start, end, note, item))
    if statuses != reader._EXPECTED_SECTOR_STATUS_COUNTS:
        raise ReplayMismatch("Sector status mismatch")
    for (identity, _, status, _), group in groups.items():
        names, offices, raws, secondaries, starts, ends, notes, rows = zip(*group, strict=True)
        sections = tuple(dict.fromkeys(row["section"] for row in rows))
        labels = tuple(f"Sezione {reader._ROMAN_TO_NUMBER[s]}" for s in sections)
        content = (max(names, key=len), max(offices, key=len), max(raws, key=len),
                   max(secondaries, key=len), status, notes[0], labels,
                   tuple(dict.fromkeys(d for d in ends if d)), tuple(dict.fromkeys(starts)))
        # Reproduce the historical grouping for comparison only. A group built
        # on name alone or spanning uncertain fragments cannot gain precision.
        ambiguous = (len(sections) != len(group) or any(row["continuations"] for row in rows)
                     or (identity[0] == "name" and (len(group) > 1 or not offices[0]))
                     or any(len({s.casefold() for s in values}) > 1 for values in (names, offices)))
        yield content, [(row["page"], None if ambiguous else row["position"]) for row in rows]


def _read(body, cfg, profile):
    key = cfg["source_key"]
    with pdfplumber.open(BytesIO(body)) as pdf:
        if len(pdf.pages) != profile.pages:
            raise ReplayMismatch("Grid page count mismatch")
        if key.startswith("ascoli-piceno-"):
            yield from _ascoli(pdf, cfg)
        elif key == "asti-listed":
            yield from _asti(pdf)
        elif key in ("barletta-andria-trani-listed", "brindisi-listed"):
            yield from _sectors(pdf, key)
        else:
            read = {"firenze-applicants": _firenze, "brindisi-applicants": _brindisi_applicants,
                    "cremona-combined": _cremona}[key]
            for p, page in enumerate(pdf.pages, 1):
                yield from read(page, p)
                page.close()


def _join(lookup, evidence, existing, rule):
    # Reconcile multisets. Neither page nor iteration order resolves a collision.
    expected = Counter(lookup.values())
    counts = Counter(signature for signature, _ in lookup.values())
    resolved, used = {}, set()
    for signature, members in evidence:
        pages = tuple(dict.fromkeys(f"p{p}" for p, _ in members))
        if not pages or expected[signature, pages] < 1:
            raise ReplayMismatch("Unexpected grid content or page")
        expected[signature, pages] -= 1
        positions = []
        for p, pos in members:
            if pos is None:
                continue
            pattern = (r":t[1-9][0-9]*:r[1-9][0-9]*" if rule == _ROW
                       else r"(?::t[1-9][0-9]*)?:x[0-9]+-[0-9]+:y[0-9]+-[0-9]+")
            if not re.fullmatch(f"p{p}" + pattern, pos) or pos in used:
                raise ReplayMismatch("Invalid or reused grid coordinate")
            used.add(pos)
            positions.append(pos)
        if counts[signature] == 1 and len(positions) == len(members):
            resolved[signature] = positions
    if any(expected.values()):
        raise ReplayMismatch("Missing grid content")
    result = dict(existing)
    for locator, (signature, _) in lookup.items():
        if signature in resolved:
            result[locator] = dict(existing[locator], positions=resolved[signature],
                                   precision="row" if rule == _ROW else "geometry", rule=rule)
    return result


def refine(path, cfg, selected, existing):
    """Use only the bytes and complete page replay of a reviewed historical edition."""
    with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
        try:
            profile, lookup = _baseline(cfg, selected, existing)
            body = Path(path).read_bytes()
            if sha256(body).hexdigest() != cfg["sha256"]:
                raise ReplayMismatch("Grid capture mismatch")
            return _join(lookup, _read(body, cfg, profile), existing, profile.rule)
        except ReplayMismatch:
            raise
        except Exception:
            raise ReplayMismatch("Private grid verification failed") from None
