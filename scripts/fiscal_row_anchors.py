"""Private, additive evidence. Only a physical table row or a measured anchor may refine a page."""
from collections import Counter
import math

from white_list_archive.parsers.multi_prefecture_tables import _clean

SOURCES = {"napoli-listed", "napoli-applicants", "agrigento-listed", "cosenza-combined",
           "forli-cesena-combined", "genova-applicants", "gorizia-applicants",
           "cagliari-applicants", "ancona-combined", "pesaro-urbino-combined"}
LITERALS = ("name", "registered_office", "secondary_office", "identifier_field_raw")
BLOCK = (*LITERALS, "requested_activities_raw", "source_status", "outcome_raw",
         "observed_listing_date", "observed_expiry_date")
ENTRY = (*BLOCK, "application_date", "decision_date", "registration_date")


def _check(predicate):
    if not predicate:
        raise ValueError("Physical source evidence differs")


def _identity(record, fields):
    values = tuple(record[k] for k in fields)
    _check(all(isinstance(x, str) for x in values) and values[0])
    return values


def _rectangle(x0, top, x1, bottom):
    if not all(type(v) in (float, int) and math.isfinite(v) and 0 <= v < 10000
               for v in (x0, top, x1, bottom)):
        return None
    a, b, c, d = (round(1000 * v) for v in (x0, top, x1, bottom))
    if a < c and b < d:
        return f"x{a}-{c}:y{b}-{d}"


def _promote(old, page, location, level, rule):
    _check(type(page) is int and page > 0 and old["precision"] == "page"
           and old["positions"] == [f"p{page}"])
    if location is None:
        return old
    return dict(old, positions=[f"p{page}:{location}"], precision=level, rule=rule)


def _napoli(path, listed, selected, existing):
    """Match the printed ordinal plus literal cells, including reviewed table exceptions."""
    from white_list_archive.parsers import napoli_tables as reader
    pages, width, n = ((reader._LISTED_PAGES, 9, reader._EXPECTED_LISTED_RECORDS) if listed
                       else (reader._APPLICANT_PAGES, 8, reader._EXPECTED_APPLICANT_RECORDS))
    rows = reader._physical_rows(path, pages=pages, terminal=n, width=width,
                                 population="listed" if listed else "applicants")
    _check(len(rows) == len(selected) == n)
    # Retain the physical anchor separately from the reviewed logical row. A
    # page-bottom recovery or a continuation does not prove a separate cell.
    exception = set(reader._LISTED_PAGE_BOTTOM_RECOVERY) if listed else set()
    if not listed:
        for rules in (reader._APPLICANT_OUTCOME_CONTINUATIONS, reader._APPLICANT_NAME_BOUNDARIES):
            for parent, (_, child, *_) in rules.items():
                exception.update((parent, child))
    prepare = reader._prepare_listed_rows if listed else reader._prepare_applicant_rows
    prepare(rows)
    result = {}
    seen = set()
    for record in selected:
        key = record["record_locator"]
        ordinal = record["source_row_ordinal"]
        _check(type(ordinal) is int and 1 <= ordinal <= n and ordinal not in seen)
        seen.add(ordinal)
        physical = rows[ordinal]
        page, line, cells = physical["page"], physical["row"], physical["cells"]
        _check(1 <= page <= pages and type(line) is int and line >= 1 and len(cells) == width
               and cells[0].isdigit() and int(cells[0]) == ordinal
               and tuple(map(_clean, cells[1:5])) == _identity(record, LITERALS)
               and _clean(cells[-1]) == record["outcome_raw"])
        rule = "napoli-printed-and-reviewed-v1" if ordinal in exception else "napoli-printed-row-v1"
        result[key] = _promote(existing[key], page, f"t1:r{line}", "row", rule)
    return result


def _join(selected, existing, anchors, fields, level, rule):
    """Physical signatures are a multiset. Never use iteration order to break ties."""
    anchors = list(anchors)
    by_value = {signature: (page, loc) for signature, page, loc in anchors}
    counts = Counter(signature for signature, _, _ in anchors)
    _check(counts == Counter(_identity(row, fields) for row in selected))
    # A duplicate physical anchor cannot support two refinements.
    spots = [(page, loc) for _, page, loc in anchors if loc is not None]
    _check(len(set(spots)) == len(spots))
    result = {}
    for row in selected:
        key, signature = row["record_locator"], _identity(row, fields)
        if counts[signature] != 1:
            result[key] = existing[key]
            continue
        page, loc = by_value[signature]
        result[key] = _promote(existing[key], page, loc, level, rule)
    return result


def _agrigento(path):
    """Locate the original ruled row including all ignored rows of the single full-width table."""
    import pdfplumber
    from white_list_archive.parsers import agrigento_positioned as reader

    with pdfplumber.open(path) as pdf:
        _check(len(pdf.pages) == reader._LISTED_PAGE_COUNT)
        for number, page in enumerate(pdf.pages, 1):
            if number == 1:
                continue
            words = page.extract_words(use_text_flow=False, keep_blank_chars=False, x_tolerance=1, y_tolerance=2)
            tables = page.find_tables()
            (index, table), = [(i, t) for i, t in enumerate(tables, 1)
                               if float(t.bbox[0]) < 65 and float(t.bbox[2]) > 800]
            for i, physical in enumerate(table.rows, 1):
                bounds = reader._row_vertical_bounds(physical)
                if bounds is None:
                    continue
                values = reader._values(words, reader._LISTED_BANDS, *bounds)
                if (not values["name"] or "ragione sociale" in values["name"].casefold()
                        or not values["office"] or not values["activity"]):
                    continue
                fields = (_clean(values["name"]), _clean(values["office"]), _clean(values["secondary"]),
                          _clean(values["identifier"]), " · ".join(reader._section_labels(values["activity"])),
                          "listed", "", reader._safe_source_date(values["listing"]),
                          reader._safe_source_date(values["expiry"]))
                _check(0 <= bounds[0] < bounds[1] <= page.height)
                yield fields, number, f"t{index}:r{i}"
            page.close()


def _cosenza(path):
    """Use the glyph rectangle on the starting line, even when a block spans pages."""
    from white_list_archive.parsers import cosenza_combined_v2 as reader
    lines = reader._lines(reader._bbox_words(path))
    starts = [i for i, line in enumerate(lines) if reader._is_row_start(line)]
    for start, end in zip(starts, starts[1:] + [len(lines)], strict=True):
        segment = lines[start:end]
        first = lines[start]
        columns = {name: reader._field_lines(segment, name) for name in reader.COLUMN_RANGES}
        def literal(name):
            return reader._normalise_ws(" ".join(columns[name]))
        identifier, _ = reader._parse_identifiers(columns["identifier"])
        raw = literal("outcome")
        outcome = reader._parse_outcome(raw)
        fields = (literal("operator_name"), literal("registered_office"), literal("secondary_office"),
                  identifier, literal("requested_activities"), outcome["status"] or "other_or_unknown", raw,
                  outcome["observed_listing_date"] or "", outcome["observed_expiry_date"] or "")
        anchor = [w for w in first["words"] if reader._column_for(w["xc"]) == "operator_name"]
        _check(anchor and all(word["page"] == first["page"] for word in anchor))
        box = _rectangle(min(w["x0"] for w in anchor), min(w["y0"] for w in anchor),
                         max(w["x1"] for w in anchor), max(w["y1"] for w in anchor))
        yield fields, first["page"], box


def _forli(path, cfg):
    """Match the text and bounding box in the same fixed-width text map."""
    import pdfplumber
    from white_list_archive.parsers import forli_cesena_combined as reader
    with pdfplumber.open(path) as pdf:
        _check(len(pdf.pages) == reader._EXPECTED_PAGES)
        sequence = 0
        for number, page in enumerate(pdf.pages, 1):
            textmap = page.get_textmap(layout=True, x_tolerance=1, y_tolerance=3)
            lines = textmap.extract_text_lines(strip=False, return_chars=False)
            _check([r["text"] for r in lines] == [v for v in textmap.as_string.splitlines() if v.strip()])
            starts = [(i, start) for i, line in enumerate(lines)
                      if (start := reader._record_start(line["text"])) is not None]
            for idx, (start, token) in enumerate(starts, 1):
                end = starts[idx][0] if idx < len(starts) else len(lines)
                block = [line["text"] for line in lines[start:end]]
                sequence += 1
                row, _ = reader._parse_record_block(number, idx, *token, block, cfg, sequence)
                line = lines[start]
                box = _rectangle(line["x0"], line["top"], line["x1"], line["bottom"])
                yield _identity(row, ENTRY), number, box
            page.close()


def _ancona_field(page, number, t, physical, before, cells):
    """A name/office adjustment cannot provide a missing identifier or date."""
    import fiscal_grid_anchors as grid
    from white_list_archive.parsers.multi_prefecture_tables import _iso_date

    if before[3:] != cells[3:] or not grid.bat._STRICT_IDENTIFIER.fullmatch(cells[3]):
        return None
    dates = [i for i in (4, 5, 8) if cells[i]]
    if not dates or not all(_iso_date(cells[i]) for i in dates):
        return None
    return grid.measured_field(page, number, t, physical.cells, before, [3, *dates])


def _combined(path, cfg, evidence=None):
    """Match the actual table to the pinned reader, including earlier tables, headers and blanks."""
    import pdfplumber
    from white_list_archive.parsers import ancona_combined as ancona, pesaro_urbino_combined as pesaro
    is_ancona = cfg["authority_key"] == "ancona"
    reader = ancona if is_ancona else pesaro
    sequence = 0
    with pdfplumber.open(path) as pdf:
        _check(len(pdf.pages) == reader._EXPECTED_PAGES)
        for number, page in enumerate(pdf.pages, 1):
            table = reader._company_table(page, number)
            (t, physical), = [(j, tb) for j, tb in enumerate(page.find_tables(), 1) if tb.extract() == table]
            _check(len(physical.rows) == len(table))
            start = 1 if is_ancona else 3
            indexed = [(i, list(map(_clean, row))) for i, row in enumerate(table, 1)
                       if i > start and (not is_ancona or any(map(_clean, row)))]
            rows = [cells for _, cells in indexed]
            resolved = ancona._repair_reviewed_extraction(number, rows) if is_ancona else rows
            for (i, before), cells in zip(indexed, resolved, strict=True):
                sequence += 1
                row = reader._record_from_cells(cells, cfg, sequence)
                # Changes at adjacent boundaries were manually reviewed. Proving
                # a physical row for every field requires a separate check.
                loc = f"t{t}:r{i}" if before == cells else None
                if is_ancona and loc is None and evidence is not None:
                    field = _ancona_field(page, number, t, physical.rows[i - 1], before, cells)
                    if field:
                        evidence[_identity(row, ENTRY)] = [field._replace(physical_row=f"p{number}:t{t}:r{i}")]
                yield _identity(row, ENTRY), number, loc
            page.close()
        _check(sequence == reader._EXPECTED_ROWS)


def _cagliari(path):
    import pdfplumber
    from white_list_archive.parsers import cagliari_tables as reader
    seen = set()
    with pdfplumber.open(path) as pdf:
        _check(len(pdf.pages) == reader._APPLICANT_PAGES)
        for number, page in enumerate(pdf.pages, 1):
            for t, table in enumerate(page.find_tables(), 1):
                for i, row in enumerate(table.extract(), 1):
                    cells = list(map(_clean, row))
                    if len(cells) == 7:
                        cells.insert(3, "")
                    if len(cells) != 8 or not cells[0].isdigit() or "istruttoria" not in cells[-1].casefold():
                        continue
                    printed = int(cells[0])
                    _check(printed not in seen and reader._DATE.fullmatch(cells[6]))
                    seen.add(printed)
                    fields = (*cells[1:5], " · ".join(reader._requested_sections(cells[5])),
                              "pending", cells[7], "", "", reader._parse_source_date(cells[6]), "", "")
                    yield fields, number, f"t{t}:r{i}"
            page.close()


def _gorizia(path, selected, existing):
    """Only an isolated, literal, unique fiscal word can improve an applicant's page."""
    import pdfplumber
    from white_list_archive.parsers.gorizia_tables import _EXPECTED_APPLICANT_IDENTIFIERS as expected
    expected = frozenset(expected)
    _check(len(expected) == len(selected) and {r["identifier_field_raw"] for r in selected} == expected)
    anchors = {}
    with pdfplumber.open(path) as pdf:
        _check(len(pdf.pages) == 2)
        for number, page in enumerate(pdf.pages, 1):
            for w in page.extract_words(use_text_flow=True, keep_blank_chars=False):
                content = _clean(w["text"])
                matches = [ident for ident in expected if ident in content]
                if not matches:
                    continue
                token, = matches
                _check(token not in anchors)
                anchors[token] = (number, _rectangle(w["x0"], w["top"], w["x1"], w["bottom"])
                                  if token == content else None)
            page.close()
    _check(anchors.keys() == expected)
    return {r["record_locator"]: _promote(existing[r["record_locator"]], *anchors[r["identifier_field_raw"]],
                                        "geometry", "gorizia-fiscal-glyph-v1") for r in selected}


def _row_extents(table):
    rows = table.extract()
    for i, (row, boxes) in enumerate(zip(rows, table.rows, strict=True), 1):
        values = list(map(_clean, row))
        if not any(values):
            continue
        _check(len(values) == 3)
        visible = [rect for rect in boxes.cells if rect]
        heights = {(r[1], r[3]) for r in visible}
        band = next(iter(heights)) if len(heights) == 1 and len(visible) == 3 else None
        yield i, values, band


def _genova(path, selected, existing):
    """Six virtual rows. Require a common vertical band and the fiscal word between the grids."""
    import pdfplumber
    from white_list_archive.parsers import genova_tables as reader
    chosen = [r for r in selected if existing[r["record_locator"]]["precision"] == "page"]
    lookup = {r["name"]: r for r in chosen}
    _check(len(lookup) == len(chosen) == reader._EXPECTED_APPLICANT_SPLIT_ROWS
           and lookup.keys() == reader._REVIEWED_APPLICANT_PAGE7_IDS.keys())
    result = dict(existing)
    with pdfplumber.open(path) as pdf:
        page = pdf.pages[6]
        left, right = page.find_tables()
        rows = list(_row_extents(left))
        targets = list(_row_extents(right))
        _check(len(rows) == len(targets) == len(chosen)
               and {c[0] for _, c, _ in rows} == lookup.keys())
        words = page.extract_words()
        used = set()
        for i, cells, band in rows:
            name, office, _ = cells
            record = lookup[name]
            key = record["record_locator"]
            code = record["identifier_field_raw"]
            _check(office == record["registered_office"] and reader._REVIEWED_APPLICANT_PAGE7_IDS[name] == code)
            if band is None or left.bbox[2] >= right.bbox[0]:
                continue
            hits = [(j, values) for j, values, other in targets
                    if other and max(abs(a - b) for a, b in zip(band, other, strict=True)) <= 1]
            if len(hits) != 1:
                continue
            j, values = hits[0]
            _check(j not in used)
            used.add(j)
            candidates = [w for w in words if band[0] <= w["top"] < w["bottom"] <= band[1]
                          and left.bbox[2] <= w["x0"] < w["x1"] <= right.bbox[0]]
            if len(candidates) != 1 or _clean(candidates[0]["text"]) != code:
                continue
            activity = " · ".join(reader._sections(values[0], scope="applicant", name=name))
            day = reader._parse_observed_date(values[1], scope="applicant", name=name, field="application")
            _check(activity == record["requested_activities_raw"] and day == record["application_date"]
                   and reader._applicant_outcome(values[2]) == record["outcome_raw"])
            word = candidates[0]
            box = _rectangle(word["x0"], word["top"], word["x1"], word["bottom"])
            if box:
                result[key] = dict(existing[key], precision="geometry", rule="genova-split-grids-v1",
                                   positions=[f"p7:t1:r{i}", f"p7:{box}", f"p7:t2:r{j}"])
    return result


def refine(path, cfg, selected, existing, *, evidence=None):
    from hashlib import sha256
    _check(sha256(path.read_bytes()).hexdigest() == cfg["sha256"])
    source = cfg["source_key"]
    _check(evidence is None or (not evidence and source == "ancona-combined"))
    _check(source in SOURCES and len(selected) == len(existing) == cfg["expected_source_rows"]
           and {row["record_locator"] for row in selected} == existing.keys()
           and all(row["source_key"] == source and row["capture_sha256"] == cfg["sha256"]
                   for row in selected))
    if source in {"ancona-combined", "pesaro-urbino-combined"}:
        return _join(selected, existing, _combined(path, cfg, evidence), ENTRY, "row", "combined-grid-v1")
    if source == "cagliari-applicants":
        return _join(selected, existing, _cagliari(path), ENTRY, "row", "cagliari-application-grid-v1")
    if source == "genova-applicants":
        return _genova(path, selected, existing)
    if source == "gorizia-applicants":
        return _gorizia(path, selected, existing)
    if source.startswith("napoli-"):
        return _napoli(path, source == "napoli-listed", selected, existing)
    if source == "agrigento-listed":
        return _join(selected, existing, _agrigento(path), BLOCK, "row", "agrigento-grid-v1")
    if source == "cosenza-combined":
        return _join(selected, existing, _cosenza(path), BLOCK, "geometry", "cosenza-name-start-v1")
    return _join(selected, existing, _forli(path, cfg), ENTRY, "geometry", "forli-record-start-v1")
