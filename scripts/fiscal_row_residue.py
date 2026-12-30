"""Third, opt-in measurement on the unmodified #1038 maps, inside the offline worker."""

from collections import Counter, defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re

import pdfplumber

import fiscal_grid_anchors as grid
import fiscal_page_profiles as profiles
import fiscal_row_anchors as fields
from white_list_archive.parsers import ancona_combined as ancona
from white_list_archive.parsers.multi_prefecture_tables import _clean, _iso_date


# Run 52446782109, attempt 1, job 162242835016. SERIES commits to *all* 25
# dictionaries, including counts, rules, the 25 whole-map digests and both vetoes.
SERIES = "3ca305ac055d9b4fc95b58bafca6dfe200023c4ed395c5b0b1f80fe358034dcf"
RESIDUE = {
    "ancona-combined": (4, "1a23f374938e6576a74f127df993c1c54baa0ad090df67d88ea02d9090ab21e6"),
    "ascoli-piceno-applicants": (4, "5c511072736b1d282ac66b34dac48b2a7d372011e3606f446ca0193edc6ab76e"),
    "ascoli-piceno-listed": (76, "018584fbec6b61243843b712b0464a13d26439c7ac3fbe3f255aae39da53693c"),
    "asti-listed": (14, "37f89f92e7368a8803314c7aa7ef531f9f6ce4495c7a6f0a97b5aa740c53fe67"),
    "avellino-listed": (3, "27bd076f9eef9bebc85dd982423297adbccce810e2163e0a07e78e7183f829d5"),
    "barletta-andria-trani-listed": (27, "1a7c28292f5b538470b3101bca4859196743a9b5beb84bfde5d271327f118373"),
    "brindisi-listed": (2, "f388de588c9ab3645f32fb47de94a9cca524f95f7374e7f924ba33f04766588d"),
    "gorizia-applicants": (1, "cb2cea0a8b12ea83abfd06eea09582b0e0a16f5ea2132da7c35fc3cabcf02f14"),
}
ASTI = "asti-listed"
BAT = "barletta-andria-trani-listed"
BRINDISI = "brindisi-listed"
ANCONA = "ancona-combined"
GORIZIA = "gorizia-applicants"
RULES = {ASTI: "asti-aligned-dates-v3", BAT: "sector-aligned-dates-v3",
         BRINDISI: "sector-aligned-dates-v3", ANCONA: "combined-stable-date-v3",
         GORIZIA: "gorizia-isolated-token-v3"}
HELD = {"repeated_signature", "repeated_section", "ambiguous_key", "incomplete_key", "unbound_member", "prior_decline",
        "changed_field", "literal_geometry", "secondary_disagreement", "index_veto", "document_veto"}
INDEX = {"missing_trailer", "bad_pointer", "object_at_xref", "multiple_indexes", "unreadable",
         "irregular_entries", "bad_object_offset", "offsets_match"}
BOX = re.compile(r"p([1-9][0-9]*)(?::t[1-9][0-9]*)?:x([0-9]+)-([0-9]+):y([0-9]+)-([0-9]+)")


def _require(ok):
    if not ok:
        raise ValueError("Unverified third position measurement")


def _digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode()).hexdigest()


def _index_status(body):
    """Inspect only the declared classical xref. No search for missing objects or fallback."""
    from pdfminer.pdfdocument import PDFXRef
    from pdfminer.pdfparser import PDFParser

    match = re.search(rb"startxref\s+([0-9]{1,10})\s+%%EOF\s*\Z", body[-1024:])
    if not match:
        return "missing_trailer"
    start = int(match[1])
    if not body.startswith(b"xref", start):
        return "object_at_xref" if re.match(rb"\d+\s+\d+\s+obj\b", body[start:start+48]) else "bad_pointer"
    try:
        # Calling PDFDocument would permit recovery from a broken xref. Instead
        # hand the original table directly to the native pdfminer table reader.
        parser = PDFParser(BytesIO(body))
        parser.seek(start)
        if parser.nextline()[1].strip() != b"xref":
            return "bad_pointer"
        index = PDFXRef()
        index.load(parser)
        trailer = index.get_trailer()
        if "Prev" in trailer or "XRefStm" in trailer:
            return "multiple_indexes"
        if not index.offsets or "Root" not in trailer or "Encrypt" in trailer:
            return "unreadable"
        # A tolerant table reader may accept truncated records or skip malformed
        # fields. Cross-check all declared entries directly, with no offset search.
        lines = iter(body[start:].splitlines(keepends=True))
        next(lines)
        declared, active = set(), {}
        for line in lines:
            if line.startswith(b"trailer"):
                break
            section = re.fullmatch(rb"(\d{1,8}) (\d{1,8})\s*", line)
            if not section:
                return "irregular_entries"
            first, count = map(int, section.groups())
            if not 0 < count <= len(body)//20:
                return "irregular_entries"
            for number in range(first, first+count):
                entry = next(lines)
                item = re.fullmatch(rb"(\d{10}) (\d{5}) ([nf])(?:\r\n| [\r\n])", entry)
                if not item or number in declared:
                    return "irregular_entries"
                declared.add(number)
                if item[3] == b"n":
                    active[number] = (None, int(item[1]), int(item[2]))
        if (active != index.offsets or 0 in active or len(declared) != trailer.get("Size")
                or declared != set(range(len(declared)))):
            return "irregular_entries"
        for number, (_, offset, generation) in index.offsets.items():
            direct = rb"%d\s+%d\s+obj\b" % (number, generation)
            if not (0 < offset < start and re.match(direct, body[offset:offset+64])):
                return "bad_object_offset"
        return "offsets_match"
    except Exception:
        return "unreadable"


def _words(page):
    # Unlike the original PDF text-flow segmentation, use only spatially
    # contiguous characters on one printed baseline. Keep the actual glyphs.
    return page.extract_words(use_text_flow=False, keep_blank_chars=False, return_chars=True,
                              x_tolerance=1.5, y_tolerance=.1, expand_ligatures=False)


def _token(page, words, literal, region, *, fiscal=False, baseline=None):
    """A complete token with no intruding glyph, measured from the unmodified characters."""
    left, top, right, bottom = region
    if not (literal and 0 <= left < right <= page.width and 0 <= top < bottom <= page.height):
        return None
    pattern = (r"(?<!\w)" + re.escape(literal) + r"(?!\w)") if fiscal else r"\A" + re.escape(literal) + r"\Z"
    found = []
    for word in words:
        for m in re.finditer(pattern, word["text"]):
            if "".join(c["text"] for c in word["chars"]) != word["text"]:
                return None
            chars = word["chars"][m.start():m.end()]
            if len(chars) != len(literal) or any(
                    not (left <= c["x0"] < c["x1"] <= right and top <= c["top"] < c["bottom"] <= bottom)
                    for c in chars):
                continue
            if baseline is not None and any(abs(page.height-c["matrix"][5]-baseline) > .1 for c in chars):
                continue
            glyphs = grid._literal(page, chars, literal, [literal])
            if not glyphs:
                return None
            x0, x1 = min(c["x0"] for c in chars), max(c["x1"] for c in chars)
            y0, y1 = min(c["top"] for c in chars), max(c["bottom"] for c in chars)
            interior = [c for c in page.chars if not c["text"].isspace() and c["x0"] < x1
                        and c["x1"] > x0 and c["top"] < y1 and c["bottom"] > y0]
            if len(interior) != len(chars) or {id(c) for c in interior} != {id(c) for c in chars}:
                return None
            found.append((dict(x0=x0, x1=x1, top=y0, bottom=y1), glyphs))
    return found[0] if len(found) == 1 else None


def _aligned(page, p, words, literals, regions, *, physical=None):
    """One explicit fiscal token and the unaltered dates on exactly the same visual line."""
    if not grid.bat._STRICT_IDENTIFIER.fullmatch(literals[0]) or not all(regions):
        return None
    code = _token(page, words, literals[0], regions[0], fiscal=True)
    if not code:
        return None
    matches = [code, *[_token(page, words, text, bounds, baseline=code[1][0][2])
                       for text, bounds in zip(literals[1:], regions[1:], strict=True)]]
    if not all(matches):
        return None
    boxes, traces = zip(*matches, strict=True)
    glyphs = tuple(c for trace in traces for c in trace)
    baselines = [y for _, _, y, _ in glyphs]
    if (max(baselines) - min(baselines) > .1
            or any(a["x1"] >= b["x0"] for a, b in zip(boxes, boxes[1:]))):
        return None
    # The first date alone is the new anchor. Only Gorizia has a token-only rule.
    rect = grid._box(page, f"p{p}", boxes[1] if len(boxes) > 1 else boxes[0])
    if rect:
        return grid.Field(p, page.width, page.height, rect, glyphs, physical)


def _gorizia(pdf, records, targets):
    ids = {r["identifier_field_raw"] for r in records}
    _require(len(ids) == len(records) == 10 and len(pdf.pages) == 2)
    options = defaultdict(list)
    seen = Counter()
    for p, page in enumerate(pdf.pages, 1):
        words = _words(page)
        for loc, record in targets.items():
            token = record["identifier_field_raw"]
            seen[loc] += sum(word["text"].count(token) for word in words)
            region = (0, 0, page.width, page.height)
            field = _aligned(page, p, words, [token], [region])
            if field:
                options[loc].append(field)
        page.close()
    return {loc: options[loc] if seen[loc] == len(options[loc]) == 1 else "literal_geometry" for loc in targets}


def _procedure(row):
    return tuple(row[k] for k in ("observed_listing_date", "observed_expiry_date", "application_date",
                                  "outcome_raw", "requested_activities_raw"))


def _ancona_procedure(page, p, words, text, boxes, fiscal, days, physical):
    """Prove an intact, unique procedure where a fiscal cell spanned multiple rows.

    The glyphs of the reviewed identifier must be inside this row and inside the
    fiscal column. Every unchanged cell, even a blank one, must be intact.
    """
    if (not all(boxes[4:]) or len({(b[1], b[3]) for b in boxes[4:]}) != 1
            or any(a[2] > b[0] for a, b in zip([fiscal, *boxes[4:]], boxes[4:]))):
        return None
    token = _token(page, words, text[3], fiscal, fiscal=True)
    if not token:
        return None
    trace = list(token[1])
    anchor = None
    for j in range(4, 9):
        left, top, right, bottom = boxes[j]
        chars = [c for c in page.chars if not c["text"].isspace() and c["x0"] < right
                 and c["x1"] > left and c["top"] < bottom and c["bottom"] > top]
        if not chars and not text[j]:
            continue
        if not chars or not text[j] or any(c["x0"] < left or c["x1"] > right or c["top"] < top
                                          or c["bottom"] > bottom for c in chars):
            return None
        glyphs = grid._literal(page, chars, text[j], text[j].split())
        if not glyphs:
            return None
        trace.extend(glyphs)
        if j in days:
            date = _token(page, words, text[j], boxes[j])
            if not date:
                return None
            if j == days[0]:
                anchor = grid._box(page, f"p{p}", date[0])
    if anchor:
        return grid.Field(p, page.width, page.height, anchor, tuple(trace), physical)


def _ancona(pdf, cfg, records, targets):
    """Require the printed identifier even when the approved text reader moved it between rows."""
    table_reader = ancona._company_table
    projected = Counter(fields._identity(r, fields.ENTRY) for r in records)
    codes = Counter(r["identifier_field_raw"].upper() for r in records)
    procedures = Counter(_procedure(r) for r in records)
    wanted = {fields._identity(row, fields.ENTRY): loc for loc, row in targets.items()}
    _require(len(wanted) == len(targets) and all(projected[k] == 1 for k in wanted))
    result = {}
    for page in pdf.pages:
        p = page.page_number
        table = table_reader(page, p)
        (t, physical), = [(i, tab) for i, tab in enumerate(page.find_tables(), 1) if tab.extract() == table]
        entries = [(i, list(map(_clean, row))) for i, row in enumerate(table) if i and any(map(_clean, row))]
        _require(len(entries) == ancona._EXPECTED_PAGE_ROWS[p-1])
        reviewed = ancona._repair_reviewed_extraction(p, [row for _, row in entries])
        words = _words(page)
        for (i, before), row in zip(entries, reviewed, strict=True):
            record = ancona._record_from_cells(row, cfg, 0)
            loc = wanted.get(fields._identity(record, fields.ENTRY))
            if loc is None:
                continue
            _require(loc not in result and row != before)
            day = [j for j in (4, 5, 8) if row[j]]
            if codes[row[3].upper()] != 1:
                result[loc] = "ambiguous_key"
            elif (not day or row[4:] != before[4:] or not all(_iso_date(row[j]) for j in day)
                  or not grid.bat._STRICT_IDENTIFIER.fullmatch(row[3])):
                result[loc] = "changed_field"
            else:
                date_boxes = [physical.rows[i].cells[j] for j in day]
                column = physical.rows[0].cells[3]
                if not column or not all(date_boxes) or len({(b[1], b[3]) for b in date_boxes}) != 1:
                    result[loc] = "literal_geometry"
                    continue
                fiscal = (column[0], date_boxes[0][1], column[2], date_boxes[0][3])
                address = f"p{p}:t{t}:r{i+1}"
                if before[3] != row[3]:
                    if procedures[_procedure(record)] != 1:
                        result[loc] = "ambiguous_key"
                        continue
                    field = _ancona_procedure(page, p, words, row, physical.rows[i].cells, fiscal, day, address)
                else:
                    field = _aligned(page, p, words, [row[3], *[row[j] for j in day]], [fiscal, *date_boxes],
                                     physical=address)
                result[loc] = [field] if field else "literal_geometry"
        page.close()
    _require(result.keys() == targets.keys())
    return result


def _key(source, identifier, start, end):
    return tuple(sorted(grid.bat._strict_identifiers(identifier))), start, end if source != ASTI else ""


def _record_key(source, row):
    return _key(source, row["identifier_field_raw"], row["observed_listing_date"], row["observed_expiry_date"])


def _members_ok(row, members):
    labels = [r["section"] for r in members]
    if len(set(labels)) != len(labels):
        return "repeated_section"
    if not labels or labels != row["source_fields"]["sections"]:
        return "unbound_member"


def _asti_members(pdf):
    groups = defaultdict(list)
    for p, page in enumerate(pdf.pages, 1):
        for cells, _ in grid._asti_page(page, p):
            start = _iso_date(cells["listing_date"])
            groups[_key(ASTI, cells["identifier"], start, "")].append(dict(cells, page=p))
        page.close()
    _require(sum(map(len, groups.values())) == 521)
    return groups


def _asti_anchor(page, tables, words, item, record):
    if (item["source_status"] != record["source_status"] or item["name"] != record["name"]
            or item["office"] != record["registered_office"] or item["secondary"] != record["secondary_office"]
            or item["identifier"] != record["identifier_field_raw"] or item["update"] != record["outcome_raw"]
            or _iso_date(item["expiry"]) != record["observed_expiry_date"]
            or item["activity"] not in record["requested_activities"]):
        return "changed_field"
    found = []
    for table in tables:
        info = grid.asti._section_info(table)
        if info != (item["section"], item["activity"]):
            continue
        x0, _, x1, bottom = table.bbox
        top = grid.asti._header_bottom(table)
        regions = [(max(a, x0), top, min(b, x1), bottom)
                   for name, a, b in grid.asti._LISTED_COLUMNS if name in {"identifier", "listing_date", "expiry"}]
        field = _aligned(page, item["page"], words, [item["identifier"], item["listing_date"], item["expiry"]],
                         regions)
        if field:
            found.append(field)
    return found[0] if len(found) == 1 else "literal_geometry"


def _sector_members(pdf, source):
    """Reuse the frozen sector reader, including BAT continuations and physical indices."""
    reader = grid.bat if source == BAT else grid.brindisi
    groups = defaultdict(list)
    for item in grid._sector_rows(pdf, reader):
        if source == BAT:
            parts = [item["base"], *item["continuations"]]
            dates = list(dict.fromkeys(d for part in parts for d in reader._date_fields(part)))
            first, last = dates[0], dates[1] if len(dates) > 1 else ""
            raw = reader._identifier_raw(parts)
        else:
            raw, first, last = item["base"][3:6]
        loc = dict(source_key=source, page=item["page"], row=item["row"])
        days = [reader._semantic_date_key(day, **loc).removeprefix("ISO:") if day else "" for day in (first, last)]
        label = "Sezione " + str(reader._ROMAN_TO_NUMBER[item["section"]])
        groups[_key(source, raw, *days)].append(dict(item, raw=raw, first=first, last=last, section=label))
    return groups


def _sector_anchor(page, tables, words, item, record):
    source = record["source_key"]
    reader = grid.bat if source == BAT else grid.brindisi
    if not item["position"]:
        return "unbound_member"
    raw, start, end = item["raw"], item["first"], item["last"]
    cells = item["base"]
    identifiers = list(reader._STRICT_IDENTIFIER.finditer(raw))
    date_columns = [j for j in range(3, len(cells)) if reader._VALID_DATE.fullmatch(cells[j])]
    id_columns = [j for j in range(2, len(cells)) if reader._strict_identifiers(cells[j])]
    if (len(identifiers) != 1 or len(id_columns) != 1 or len(date_columns) != 2
            or id_columns[0] >= date_columns[0] or cells[id_columns[0]] != raw
            or [cells[j] for j in date_columns] != [start, end]
            or (source == BRINDISI and id_columns + date_columns != [3, 4, 5])):
        return "changed_field"
    p = item["page"]
    t = int(item["position"].split(":t")[1].split(":")[0])
    table, i = tables[t-1], item["row"] - 1
    _require(item["position"] == f"p{p}:t{t}:r{i+1}" and list(map(_clean, table.extract()[i])) == cells)
    rects = [table.rows[i].cells[j] for j in id_columns + date_columns]
    if (not all(rects) or len({(b[1], b[3]) for b in rects}) != 1
            or any(a[2] > b[0] for a, b in zip(rects, rects[1:]))):
        return "literal_geometry"
    field = _aligned(page, p, words, [identifiers[0][0], start, end], rects, physical=item["position"])
    if not field:
        return "literal_geometry"
    # Same veto as v2 on continuation tokens, other dates or changes of status.
    if not grid._same_field(dict(item, field=field), reader, raw, start, end, record["source_status"]):
        return "changed_field"
    return field


def _sector_checks(pdf, source, records, targets, *, members_out=None):
    """Account for all members, not just the first occurrence of an identifier."""
    keys = Counter(_record_key(source, r) for r in records)
    groups = _asti_members(pdf) if source == ASTI else _sector_members(pdf, source)
    if members_out is not None:
        members_out.extend(item for members in groups.values() for item in members)
    result, pages = {}, defaultdict(list)
    for loc, record in targets.items():
        key = _record_key(source, record)
        if len(key[0]) != 1 or not record["observed_listing_date"] or not record["observed_expiry_date"]:
            result[loc] = "incomplete_key"
            continue
        if keys[key] != 1:
            result[loc] = "ambiguous_key"
            continue
        members = groups.get(key, [])
        reason = _members_ok(record, members)
        if reason:
            result[loc] = reason
            continue
        result[loc] = []
        for item in members:
            pages[item["page"]].append((loc, item))
    for p in sorted(pages):
        page = pdf.pages[p-1]
        tables = page.find_tables()
        words = _words(page)
        for loc, item in pages[p]:
            if isinstance(result[loc], str):
                continue
            check = _asti_anchor if source == ASTI else _sector_anchor
            field = check(page, tables, words, item, targets[loc])
            if isinstance(field, str):
                result[loc] = field
            else:
                result[loc].append(field)
        page.close()
    return result


def _proposals(body, cfg, records, mapping, targets, attempted, *, members_out=None):
    key = cfg["source_key"]
    signature = (lambda r: fields._identity(r, fields.ENTRY)) if key == ANCONA else (
        lambda r: grid._signature(key, r))
    # A previous secondary disagreement is not a new opportunity to substitute a reader.
    declined = {loc: "prior_decline" for loc, row in targets.items()
                if attempted and signature(row) in attempted}
    targets = {loc: row for loc, row in targets.items() if loc not in declined}
    if not targets:
        return declined
    if key == ANCONA:
        pages = sorted({int(p[1:]) for loc in targets for p in mapping[loc]["positions"]})
        with pdfplumber.open(BytesIO(body), pages=pages) as pdf:
            result = _ancona(pdf, cfg, records, targets)
    else:
        with pdfplumber.open(BytesIO(body)) as pdf:
            if key == GORIZIA:
                result = _gorizia(pdf, records, targets)
            else:
                _require(len(pdf.pages) == grid.SOURCES[key].pages)
                options = {} if members_out is None else dict(members_out=members_out)
                result = _sector_checks(pdf, key, records, targets, **options)
    return {**declined, **result}


def _rectangle(position):
    match = BOX.fullmatch(position)
    _require(match)
    p, left, right, top, bottom = map(int, match.groups())
    _require(0 <= left < right < 10_000_000 and 0 <= top < bottom < 10_000_000)
    return p, left, right, top, bottom


def _check_positions(mapping, candidates):
    occupied = {value for item in mapping.values() if item["precision"] != "page" for value in item["positions"]}
    rectangles = [_rectangle(v) for v in occupied if ":x" in v]
    for loc, anchors in candidates.items():
        old = mapping[loc]
        _require(old["precision"] == "page" and old["rule"] == "source-replay-v1" and anchors
                 and list(dict.fromkeys(f"p{a.page}" for a in anchors)) == old["positions"])
        for a in anchors:
            p, left, right, top, bottom = _rectangle(a.position)
            _require(p == a.page and a.glyphs and right <= round(1000*a.width) and bottom <= round(1000*a.height))
            _require(not any(p == q and l < right and left < r and t < bottom and top < b
                             for q, l, r, t, b in rectangles))
            rectangles.append((p, left, right, top, bottom))
            if a.physical_row:
                _require(re.fullmatch(rf"p{p}:t[1-9][0-9]*:r[1-9][0-9]*", a.physical_row)
                         and a.physical_row not in occupied)
                occupied.add(a.physical_row)


def _confirm(body, key, proposals, mapping):
    _require(key in RULES)
    candidates = {loc: anchors for loc, anchors in proposals.items() if isinstance(anchors, list)}
    held = Counter(value for value in proposals.values() if isinstance(value, str))
    _require(held.keys() <= HELD and held.total() + len(candidates) == len(proposals))
    if not candidates:
        return mapping, held
    _check_positions(mapping, candidates)
    pages = ancona._EXPECTED_PAGES if key == ANCONA else 2 if key == GORIZIA else grid.SOURCES[key].pages
    structure = grid.inspect_structure(body, pages)
    if not structure["pdfium_xref_valid"] or structure["poppler_warnings"]:
        held["document_veto"] += len(candidates)
        return mapping, held
    accepted = grid.confirm_pdf(body, pages, candidates)
    _require(accepted <= candidates.keys())
    if len(accepted) != len(candidates):
        held["secondary_disagreement"] += len(candidates) - len(accepted)
    improved = dict(mapping)
    for loc in accepted:
        improved[loc] = dict(mapping[loc], precision="geometry", rule=RULES[key],
                             positions=[a.position for a in candidates[loc]])
    return improved, held


def measure(path, cfg, records, mapping, report, attempted, *, sections=False):
    """No map crosses the worker boundary. No third pass before the complete v2 commitment."""
    key = cfg["source_key"]
    n, prior = RESIDUE[key]
    _require(report["status"] == "checked" and n == report["remaining_pages"]
             and prior == report["mapping_sha256"] == _digest(mapping))
    targets = {r["record_locator"]: r for r in records if mapping[r["record_locator"]]["precision"] == "page"}
    _require(len(targets) == n)
    body = Path(path).read_bytes()
    _require(sha256(body).hexdigest() == cfg["sha256"])
    if key.startswith("ascoli-piceno-"):
        _require(report["supplement_veto"] == dict(pdfium_xref_valid=False, poppler_warnings=False,
                 reason="pymupdf_repair", added=0, pages_confirmed=grid.SOURCES[key].pages))
        return dict(added=0, held={"index_veto": n}, mapping_sha256=prior, native_index=_index_status(body))
    if key == "avellino-listed":
        count = Counter(profiles._selected(r) for r in records)
        _require(all(count[profiles._selected(r)] == n for r in targets.values()))
        return dict(added=0, held={"repeated_signature": n}, mapping_sha256=prior)
    options = {}
    if sections:
        import fiscal_row_sections as sets
        if key in sets.SCOPE:
            options["members_out"] = []
    proposals = _proposals(body, cfg, records, mapping, targets, attempted, **options)
    _require(proposals.keys() == targets.keys())
    improved, held = _confirm(body, key, proposals, mapping)
    changes = {loc for loc, item in improved.items() if mapping[loc] != item}
    _require(improved.keys() == mapping.keys() and changes <= targets.keys() and _digest(mapping) == prior)
    _require(len(changes) + held.total() == n)
    delta = dict(added=len(changes), held=dict(held), mapping_sha256=_digest(improved))
    if options:
        delta["sections"] = sets.measure(body, key, records, improved, proposals, options["members_out"])
    return delta


def finish(reports, validate):
    """Verify all 25 results of #1038 first. Then apply the five permitted deltas at most."""
    old = {key: {k: v for k, v in report.items() if k != "extension"} for key, report in reports.items()}
    result = validate(old)
    _require(_digest(old) == SERIES and result["summary"] == dict(
        checked=25, prior_rows=104, rows=8465, geometry=4678, remaining_pages=131))
    extensions = {k: v["extension"] for k, v in reports.items() if "extension" in v}
    _require(extensions.keys() == RESIDUE.keys())
    vetoes, reasons, added = {}, Counter(), 0
    for key, delta in extensions.items():
        base = old[key]
        n, prior = RESIDUE[key]
        _require(base["remaining_pages"] == n and base["mapping_sha256"] == prior)
        count = delta["added"]
        digest = delta["mapping_sha256"]
        held = delta["held"]
        _require(type(count) is int and 0 <= count <= n and (not count or key in RULES)
                 and re.fullmatch("[a-f0-9]{64}", digest) and (count == 0) == (prior == digest)
                 and isinstance(held, dict) and held.keys() <= HELD
                 and all(type(v) is int and v > 0 for v in held.values()) and count + sum(held.values()) == n)
        allowed = {"added", "held", "mapping_sha256"}
        if key.startswith("ascoli-piceno-"):
            allowed.add("native_index")
            _require(held == {"index_veto": n} and delta["native_index"] in INDEX)
            vetoes[key] = delta["native_index"]
        elif key == "avellino-listed":
            _require(held == {"repeated_signature": n})
        else:
            _require(not (held.keys() & {"repeated_signature", "index_veto"}))
        _require(delta.keys() == allowed)
        if count:
            rules = {**base["rules"], RULES[key]: count}
            _require(sum(rules.values()) == base["rows"] + base["geometry"] + count)
            result["series"][key] = dict(base, geometry=base["geometry"]+count, remaining_pages=n-count,
                                         mapping_sha256=digest, rules=rules)
        reasons.update(held)
        added += count
    _require(reasons.total() + added == 131 and reasons.pop("index_veto") == 80)
    result["summary"].update(geometry=4678+added, remaining_pages=131-added)
    # Technical reasons pooled across six sources. No page, locator, individual key or field value.
    result["residue"] = dict(previous_job=162242835016, previous_series_sha256=SERIES,
                             reviewed=51, added=added, held=dict(reasons), unchanged_veto=80, native_indexes=vetoes)
    return result
