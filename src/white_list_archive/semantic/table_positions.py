"""Private replay of pinned PDF editions. The original reader must pass first.

Page anchors describe the page of each block or sector start. A grid coordinate
includes headers and blank rows in its numbering, as in pdfplumber.
"""

from .position_contract import Edition, _pages


EDITIONS = {
    "ascoli-piceno-applicants": Edition(
        "ascoli-piceno", "ascoli-piceno-ordinary", "applicant",
        "ascoli_piceno_applicants", "2026-08-11", 57,
        "b278d9eeb3c387ea6b8eb67f5da74a1918eecdac720a400b34e29b626e962453",
    ),
    "ascoli-piceno-listed": Edition(
        "ascoli-piceno", "ascoli-piceno-ordinary", "listed",
        "ascoli_piceno_listed", "2026-08-11", 544,
        "5c1e7e6145929162207721d79302a5267524e5b35429234a961eee504b75c43b",
    ),
    "asti-listed": Edition(
        "asti", "asti-ordinary", "listed",
        "asti_listed", "2026-08-03", 284,
        "8c26313c57588745e92600961e7071d4ff2246ab86555e39500f17f59c41c128",
    ),
    "barletta-andria-trani-applicants": Edition(
        "barletta-andria-trani", "barletta-andria-trani-ordinary", "applicant",
        "barletta_andria_trani_applicants", "2026-09-11", 81,
        "ce460ca66f2d996784ac28d559af5fe702ae8a1d72ed80affeb70a0cb36b0d57",
    ),
    "barletta-andria-trani-listed": Edition(
        "barletta-andria-trani", "barletta-andria-trani-ordinary", "listed",
        "barletta_andria_trani_listed", "2026-09-11", 493,
        "d3c0e61942cbdefd03cfa7d99f71b2abbfc430f25ff86b8693d44ef14de07e13",
    ),
    "belluno-combined": Edition(
        "belluno", "belluno-ordinary", "listed_and_applicant",
        "belluno_combined", "2026-09-02", 402,
        "65203c633f261deec31bba00be6c4893f90c8a40cd293b832066d20520ff8b58",
    ),
    "brindisi-applicants": Edition(
        "brindisi", "brindisi-ordinary", "applicant",
        "brindisi_applicants", "2026-09-08", 26,
        "1153781d3bf17b6cfc6513c90f8e083edf3a432fe6be382c4a1ffde9845f9e1b",
    ),
    "brindisi-listed": Edition(
        "brindisi", "brindisi-ordinary", "listed",
        "brindisi_listed", "2026-09-08", 385,
        "11d33d62f5e40139d4869e5f39752b1a69686bb064e46446161929fd84eeb06a",
    ),
    "cremona-combined": Edition(
        "cremona", "cremona-ordinary", "listed_and_applicant",
        "cremona_combined", "2026-09-18", 187,
        "55a9498a76120f0b781f9c7ae8da7144c141551598b63a98b0bc52caac79a550",
    ),
    "crotone-applicants": Edition(
        "crotone", "crotone-ordinary", "applicant",
        "crotone_applicants", "2026-09-11", 180,
        "af66ff6bf6a173c4156fef3e7741ca26956769e399285764123ef8405097e6d1",
    ),
    "crotone-listed": Edition(
        "crotone", "crotone-ordinary", "listed",
        "crotone_listed", "2026-09-11", 325,
        "c9a2774c5842b895cd0bb18be3fe30a0c8858b2d67e985a993983e1834f0d511",
    ),
    "firenze-applicants": Edition(
        "firenze", "firenze-ordinary", "applicant",
        "firenze_applicants", "2026-09-09", 125,
        "6a6eb981f3476b67c4344067a82b14295076cb1c35a557337aecb8bc38a7d695",
    ),
    "trapani-applicants": Edition(
        "trapani", "trapani-ordinary", "applicant",
        "trapani_applicants", "2026-09-11", 222,
        "d42720c3ebf9c24055371fc42b1de89060604fc98d60861ec72a54e650412ae9",
    ),
    "trapani-listed": Edition(
        "trapani", "trapani-ordinary", "listed",
        "trapani_listed", "2026-09-11", 333,
        "060c5ddb20b24f733066b59f27aa1ea98a8fdc04d22b0196b90c9e383253b476",
    ),
}


MULTI_PAGE = frozenset({"asti-listed", "barletta-andria-trani-listed", "brindisi-listed"})
TABLE_PAGE_ONLY = MULTI_PAGE | {
    "ascoli-piceno-listed", "ascoli-piceno-applicants",
    "cremona-combined", "firenze-applicants", "brindisi-applicants",
}


def _ascoli(path, batch, listed):
    from white_list_archive.parsers.ascoli_piceno_labels import pdfplumber

    marker = "Ragione Sociale:" if listed else "Azienda:"
    lines, anchors = [], []
    with pdfplumber.open(path) as pdf:
        for p, page in enumerate(pdf.pages, 1):
            text = page.extract_text(x_tolerance=2, y_tolerance=3) or ""
            lines.append(len(text.splitlines()))
            anchors.extend([f"p{p}"] for _ in range(text.count(marker)))
    if lines != batch.diagnostics["page_line_counts"] or len(anchors) != len(batch.records):
        raise ValueError("Ascoli marker drift")
    return anchors


def _asti(path, batch):
    from white_list_archive.parsers import asti_positioned as reader

    rows, counts, _ = reader._listed_sector_rows(path)
    if (counts != batch.diagnostics["page_rows"] or len(rows) != batch.diagnostics["sector_rows"]
            or [int(row["source_page"]) for row in rows] != [
                p for p, n in enumerate(counts, 1) for _ in range(n)]):
        raise ValueError("Asti positioned sector drift")
    groups = {}
    for row in rows:
        groups.setdefault(reader._identity_key(row), {})[f'p{row["source_page"]}'] = None
    result = []
    for group, record in zip(reader._group_listed(rows), batch.records, strict=True):
        if (reader._clean(group["name"]) != record["name"]
                or reader._clean(group["identifier"]) != record["identifier_field_raw"]
                or group["sections"] != record["source_fields"]["sections"]):
            raise ValueError("Asti group drift")
        result.append(list(groups[reader._identity_key(group)]))
    return result


def _sector_pages(reader, path, batch, source):
    """Match the two original section readers, including their different note rules."""
    rows, markers = reader._listed_sector_rows(path, source)
    if markers != reader._EXPECTED_SECTION_MARKERS or len(rows) != batch.diagnostics["sector_rows"]:
        raise ValueError("Section count drift")
    groups = {}
    for item in rows:
        if source == "brindisi-listed":
            name, raw = item["name"], item["identifier_raw"]
            start, end = item["listing_raw"], item["expiry_raw"]
            note = item["note_raw"].casefold()
            renewal = "rinnovo" in note or "aggiornamento" in note
        else:
            parts = [item["base"], *item["continuations"]]
            dates = list(dict.fromkeys(d for row in parts for d in reader._date_fields(row)))
            start, end = dates[0], dates[1] if len(dates) > 1 else ""
            note = reader._clean(parts[0][-1]).casefold() if len(parts[0]) >= 8 else ""
            text = reader._clean(" ".join(" ".join(row) for row in parts)).casefold()
            renewal = "aggiornamento" in text or "aggiornament o" in text
            name, raw = reader._row_name(item), reader._identifier_raw(parts)
        ids = reader._strict_identifiers(raw)
        identity = ("id", *sorted(ids)) if ids else ("name", name.casefold())
        loc = dict(source_key=source, page=item["page"], row=item["row"])
        dates = (reader._semantic_date_key(start, **loc),
                 reader._semantic_date_key(end, **loc) if end or source == "brindisi-listed" else "")
        status = "renewal_update_in_progress" if renewal else "listed"
        groups.setdefault((identity, dates, status, note), []).append(
            (name, raw, item["section"], item["page"]))
    result = []
    for (key, members), record in zip(groups.items(), batch.records, strict=True):
        names, ids, sections, pages = zip(*members, strict=True)
        labels = [f"Sezione {reader._ROMAN_TO_NUMBER[s]}" for s in dict.fromkeys(sections)]
        if (reader._clean(max(names, key=len)) != record["name"]
                or reader._clean(max(ids, key=len)) != record["identifier_field_raw"]
                or labels != record["source_fields"]["sections"]
                or key[2] != record["source_status"]):
            raise ValueError("Section membership drift")
        result.append([f"p{p}" for p in dict.fromkeys(pages)])
    return result


def _grid(path, reader, *, listed_trapani=False, belluno=False):
    with reader.pdfplumber.open(path) as pdf:
        for p, page in enumerate(pdf.pages, 1):
            if belluno and not 2 <= p <= 43:
                continue
            tables = page.find_tables()
            if listed_trapani:
                tables = sorted(tables, key=lambda table: float(table.bbox[1]))
            for t, table in enumerate(tables, 1):
                for r, raw in enumerate(table.extract() or [], 1):
                    cells = (reader._normalise_listed_row(raw) if listed_trapani
                             else [reader._clean(cell) for cell in raw])
                    if any(cells):
                        yield (p, t, r), f"p{p}:t{t}:r{r}", cells


def _belluno(path, batch, cfg):
    from white_list_archive.parsers import belluno_combined as reader

    data = ((pos, row) for _, pos, row in _grid(path, reader, belluno=True)
            if reader._fold_row(row) != reader._HEADER)
    result = []
    for i, ((pos, cells), record) in enumerate(zip(data, batch.records, strict=True), 1):
        if reader._parse_row(cells, cfg, i)[0] != record:
            raise ValueError("Belluno row drift")
        result.append([pos])
    return result


def _trapani(path, batch, listed):
    from white_list_archive.parsers import trapani_tables as reader

    continuations = reader._LISTED_CONTINUATIONS if listed else reader._APPLICANT_CONTINUATIONS
    seen, groups = set(), {}
    previous = None
    total = 0
    for coord, pos, cells in _grid(path, reader, listed_trapani=listed):
        if reader._is_header(cells):
            continue
        if listed and coord == reader._LISTED_HEADER_FRAGMENT[0]:
            if cells != reader._LISTED_HEADER_FRAGMENT[1]:
                raise ValueError("Trapani split header drift")
            continue
        if coord in continuations:
            rule = continuations[coord]
            if (previous is None or cells != rule["row"]
                    or previous != (rule["previous"]["page"], rule["previous"]["identifier"])):
                raise ValueError("Trapani split row drift")
            groups[previous[1]].append(pos)
            seen.add(coord)
            continue
        identifier = cells[3].upper()
        if not reader._ID_RE.fullmatch(cells[3]) or (not listed and identifier in groups):
            raise ValueError("Trapani anchor drift")
        previous = coord[0], identifier
        groups.setdefault(identifier, []).append(pos)
        total += 1
    if seen != set(continuations) or total != batch.diagnostics["sector_rows"]:
        raise ValueError("Trapani denominator drift")
    for identifier, record in zip(groups, batch.records, strict=True):
        if record["identifier_field_raw"] != identifier:
            raise ValueError("Trapani group drift")
    return list(groups.values())


def _crotone_listed(path, batch):
    from white_list_archive.parsers import crotone_tables as reader

    previous = table = None
    groups = {}
    carries = 0
    for coord, pos, cells in _grid(path, reader):
        if reader._is_header(cells):
            continue
        if not cells[0]:
            if table != coord[:2] or any(cells[:3]):
                raise ValueError("Crotone structural carry drift")
            cells = previous[:3] + cells[3:]
            carries += 1
        table, previous = coord[:2], cells
        listing = reader._parse_date(cells[3], allow_blank=True)
        expiry, tail = reader._parse_expiry(cells[4])
        key = (reader._normalise_text(cells[0]), reader._normalise_text(cells[1]),
               reader._normalise_address(cells[2]), reader._date_key(cells[3], listing),
               reader._date_key(cells[4], expiry), reader._status(tail, cells[5]))
        groups.setdefault(key, (cells[:3], []))[1].append(pos)
    if carries != 1 or sum(len(v[1]) for v in groups.values()) != batch.diagnostics["sector_rows"]:
        raise ValueError("Crotone denominator drift")
    result = []
    for (identity, anchors), record in zip(groups.values(), batch.records, strict=True):
        if identity != [record["name"], record["identifier_field_raw"], record["registered_office"]]:
            raise ValueError("Crotone group drift")
        result.append(anchors)
    return result


def _applicant_grid(path, batch, reader, crotone):
    """Retain physical continuations without counting them as applicants."""
    names, positions, seen = [], [], set()
    last = None
    for (page, _, _), pos, cells in _grid(path, reader):
        if crotone:
            if "codice fiscale" in cells[0].casefold() or cells[1].casefold() == "ragione sociale":
                continue
            if cells[0]:
                names.append(cells[1])
                positions.append([pos])
            elif positions and page != last:
                names[-1] = reader._clean(f"{names[-1]} {cells[1]}")
                positions[-1].append(pos)
            else:
                raise ValueError("Crotone orphan continuation")
        elif reader._applicant_candidate(cells):
            names.append(cells[0])
            positions.append([pos])
        elif (positions and page != last and cells[0] and not reader._is_admin(cells)):
            key = page, cells[0]
            if key not in reader._REVIEWED_APPLICANT_LEADING_CONTINUATIONS or key in seen:
                raise ValueError("Barletta continuation drift")
            seen.add(key)
            names[-1] = reader._clean(f"{names[-1]} {cells[0]}")
            positions[-1].append(pos)
            continue
        else:
            continue
        last = page
    if crotone:
        if sum(len(group) - 1 for group in positions) != batch.diagnostics["continuation_fragments"]:
            raise ValueError("Crotone split count drift")
    elif seen != reader._REVIEWED_APPLICANT_LEADING_CONTINUATIONS:
        raise ValueError("Barletta missing continuation")
    if names != [record["name"] for record in batch.records]:
        raise ValueError("Applicant anchor drift")
    return positions


def evidence(path, cfg):
    """Called after central SHA and edition checks, before full observation comparison."""
    from white_list_archive.parsers import (
        ascoli_piceno_labels, asti_positioned, barletta_andria_trani_tables,
        belluno_combined, brindisi_tables, cremona_combined, crotone_tables,
        firenze_sources, trapani_tables,
    )

    source = cfg["source_key"]
    pin = EDITIONS.get(source)
    if pin is None or not pin.matches(cfg):
        raise ValueError("Unreviewed table edition")
    reader = {
        "ascoli-piceno": ascoli_piceno_labels, "asti": asti_positioned,
        "barletta-andria-trani": barletta_andria_trani_tables, "belluno": belluno_combined,
        "brindisi": brindisi_tables, "cremona": cremona_combined, "crotone": crotone_tables,
        "trapani": trapani_tables,
    }
    if pin.authority == "firenze":
        batch = firenze_sources.parse_firenze_applicants(path, cfg)
        return batch, _pages(batch, cfg, "page_rows", 9)
    module = reader[pin.authority]
    batch = module.PARSERS[pin.parser](path, cfg)
    listed = pin.role == "listed"
    if pin.authority == "cremona":
        return batch, _pages(batch, cfg, "page_rows", 6)
    if pin.authority == "ascoli-piceno":
        return batch, _ascoli(path, batch, listed)
    if pin.authority == "asti":
        return batch, _asti(path, batch)
    if pin.authority == "belluno":
        return batch, _belluno(path, batch, cfg)
    if pin.authority == "trapani":
        return batch, _trapani(path, batch, listed)
    if source == "crotone-listed":
        return batch, _crotone_listed(path, batch)
    if source == "brindisi-applicants":
        rows = module._applicant_rows(path, source)
        for row, record in zip(rows, batch.records, strict=True):
            if (row["name"] != record["name"] or row["identifier"] != record["identifier_field_raw"]
                    or row["office"] != record["registered_office"]):
                raise ValueError("Brindisi applicant drift")
        return batch, [[f'p{item["page"]}'] for item in rows]
    if source in {"brindisi-listed", "barletta-andria-trani-listed"}:
        return batch, _sector_pages(module, path, batch, source)
    if source in {"crotone-applicants", "barletta-andria-trani-applicants"}:
        return batch, _applicant_grid(path, batch, module, pin.authority == "crotone")
    raise ValueError("Unreviewed table source")
