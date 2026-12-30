"""Private, read-only replay on selected editions with non-uniform source keys.

Each edition is independently pinned. No region-wide fallback, grouping across
registers or export of coordinates. The existing readers remain authoritative.
"""
import re
from collections import Counter

from . import legacy_positions, office_positions, table_positions
from .position_contract import Edition, _pages


EDITIONS = {
    **legacy_positions.EDITIONS,
    **office_positions.EDITIONS,
    **table_positions.EDITIONS,
    "ancona-combined": Edition(
        "ancona", "ancona-ordinary", "listed_and_applicant",
        "ancona_combined", "2026-09-07", 577,
        "09d5ba7264ee6f0c6170273713881273c5d5a045cc9a4a49de3dd36c3860f88d",
    ),
    "bologna-post-sisma-applicants": Edition(
        "bologna", "bologna-post-sisma", "applicant",
        "bologna_applicants", "2026-08-14", 167,
        "a4f13eed748040e4aa524b969ec27752065373544064bd5687c8389567509409",
    ),
    "bologna-post-sisma-listed": Edition(
        "bologna", "bologna-post-sisma", "listed",
        "bologna_listed", "2026-08-14", 626,
        "2a615ccb14807b295762fe63ed39f7cc3c9c00353fe8af044324e561f85fb40e",
    ),
    "bologna-provincial-applicants": Edition(
        "bologna", "bologna-provincial", "applicant",
        "bologna_applicants", "2026-08-14", 312,
        "bfa91cd9b4d3f802b71ae569c3dc9d9169924b3793bfb79c87f2b7b6a946046c",
    ),
    "bologna-provincial-listed": Edition(
        "bologna", "bologna-provincial", "listed",
        "bologna_listed", "2026-08-14", 1260,
        "50dd5d2a02089c58a09a646e889fdc030b978ddc9a257238a86426fc2691f87c",
    ),
    "bolzano-bozen-applicants": Edition(
        "bolzano-bozen", "bolzano-bozen-ordinary", "applicant",
        "bolzano_applicants", "2026-09-11", 351,
        "8b7321745edb19db688a001b9a1a706e84bee95cb457f9fdca1af144521ef3ae",
    ),
    "bolzano-bozen-listed": Edition(
        "bolzano-bozen", "bolzano-bozen-ordinary", "listed",
        "bolzano_listed", "2026-09-11", 871,
        "96992db4caac16200fbebfa573bb602e1e396961ff854bbf006cb42e011c1e04",
    ),
    "cagliari-applicants": Edition(
        "cagliari", "cagliari-ordinary", "applicant",
        "cagliari_applicants", "2026-09-06", 51,
        "7429040f5945ecb72cc7b152dbd8aaeee0e0a5df9bb7414e951a4cec4a4f50f7",
    ),
    "cagliari-listed": Edition(
        "cagliari", "cagliari-ordinary", "listed",
        "cagliari_listed", "2026-09-06", 750,
        "dfbc00403ee287511a48df5314c663f5a1c6173803d87c4ce27b1d80e2c13114",
    ),
    "caltanissetta-applicants": Edition(
        "caltanissetta", "caltanissetta-ordinary", "applicant",
        "caltanissetta_applicants", "2026-09-09", 288,
        "7c8b43dee53dc478d4a59d7e3d60763155814551cfc88811a398d82433d84954",
    ),
    "caltanissetta-listed": Edition(
        "caltanissetta", "caltanissetta-ordinary", "listed",
        "caltanissetta_listed", "2026-09-09", 518,
        "539285d8096c25c3f1d38ba7bb0d4cc33eb10e6de5ca24b268b1c7d2f31abb74",
    ),
    "cosenza-combined": Edition(
        "cosenza", "cosenza-ordinary", "listed_and_applicant",
        "cosenza_combined_v2", "2026-08-03", 1334,
        "0d1ebcdaec25ea5a9f9dc859e2c68bea3ac72ceb988fed4eed4f8ba2ce338202",
    ),
    "forli-cesena-combined": Edition(
        "forli-cesena", "forli-cesena-ordinary", "listed_and_applicant",
        "forli_cesena_combined", "2026-09-11", 749,
        "f18e1980e6f7f5bc2ac55a55926ab7a221f290fc7a40f5d0781eef4885455468",
    ),
    "parma-operational": Edition(
        "parma", "parma-ordinary", "operational_mixed",
        "parma_operational", "2026-09-05", 1036,
        "f433f212755b91762b0ca75f5e2677c36e0a3b316c507a834e642b51b4260bec",
    ),
    "pesaro-urbino-combined": Edition(
        "pesaro-e-urbino", "pesaro-urbino-ordinary", "listed_and_applicant",
        "pesaro_urbino_combined", "2026-08-31", 484,
        "7cadfb4d4473f9100691793b0b695d0c71bf93eebf7b7351060b28196dbe149a",
    ),
    "pisa-applicants": Edition(
        "pisa", "pisa-white-list", "applicant",
        "pisa_applicants", "2026-09-08", 18,
        "ed3bbf19670dbed899f6386836f4723898e4c20f9315e4d4297156fd1dcd6b12",
    ),
    "pisa-listed": Edition(
        "pisa", "pisa-white-list", "listed",
        "pisa_listed", "2026-09-08", 398,
        "30eea93e542aea6ceb13bcfd4e3f1358e1c3f9cfb274b23e738dfb304b1dea23",
    ),
    "pisa-renewal-update": Edition(
        "pisa", "pisa-white-list", "listed",
        "pisa_renewal_update", "2026-09-08", 33,
        "8658cd2e6048c44de18687b3933980778dd36bbf3721cd944063f61c0e2ceedb",
    ),
}


DOCX = frozenset({
    "bolzano-bozen-listed", "bolzano-bozen-applicants", "arezzo-applicants",
    "campobasso-applicants", "gorizia-listed",
})


def suffix(source_key):
    if source_key in legacy_positions.DOC:
        return ".doc"
    if source_key in DOCX:
        return ".docx"
    if source_key in office_positions.EDITIONS:
        return ".xlsx"
    return ".pdf"


def reviewed(cfg):
    pin = EDITIONS.get(cfg["source_key"])
    return pin is not None and pin.matches(cfg)


def _word_rows(batch, listed):
    """Bolzano keeps both membership vectors in physical table order."""
    result = []
    counts = Counter()
    seen = set()
    for row in batch.records:
        fields = row["source_fields"]
        if listed:
            tables, rows = fields["listed_sections"], fields["listed_source_rows"]
        else:
            tables, rows = [1], [fields["source_row"]]
        if (not isinstance(tables, list) or not isinstance(rows, list) or not rows
                or len(tables) != len(rows) or tables != sorted(set(tables))):
            raise ValueError("Invalid Word membership")
        positions = []
        for t, r in zip(tables, rows, strict=True):
            if (type(t) is not int or not 1 <= t <= 10 or type(r) is not int
                    or r < 3 or (t, r) in seen):
                raise ValueError("Invalid Word coordinate")
            seen.add((t, r))
            counts[t] += 1
            positions.append(f"t{t}:r{r}")
        result.append(positions)
    expected = batch.diagnostics["section_rows"] if listed else {1: batch.diagnostics["source_rows"]}
    if dict(counts) != expected:
        raise ValueError("Word membership count mismatch")
    return result


def _tables(path):
    from white_list_archive.parsers.multi_prefecture_tables import _clean, pdfplumber

    with pdfplumber.open(path) as pdf:
        for p, page in enumerate(pdf.pages, 1):
            for t, table in enumerate(page.extract_tables(), 1):
                for r, raw in enumerate(table, 1):
                    yield f"p{p}:t{t}:r{r}", tuple(_clean(v) for v in raw)


def _bologna(path, batch, listed):
    """Use the first ISO date in each row, keeping the two registers separate."""
    from white_list_archive.parsers.multi_prefecture_tables import _ISO_DATE

    anchors = []
    for pos, cells in _tables(path):
        i = next((k for k, v in enumerate(cells) if _ISO_DATE.fullmatch(v)), None)
        if i is None:
            continue
        left, right = (4, 3) if listed else (3, 1)
        if i < left or i + right >= len(cells):
            raise ValueError("Incomplete date anchor")
        anchors.append((pos, cells[i-left:i-left+3], cells[i]))
    if (batch.diagnostics["dropped_date_rows"] or len(anchors) != batch.diagnostics["date_rows"]):
        raise ValueError("Bologna denominator mismatch")
    result = []
    for record, (position, values, date) in zip(batch.records, anchors, strict=True):
        if (values != (record["name"], record["identifier_field_raw"], record["registered_office"])
                or record["decision_date" if listed else "registration_date"] != date):
            raise ValueError("Bologna anchor mismatch")
        result.append([position])
    return result


def _sector_rows(path, batch, parma):
    """Rebuild the parser's *whole observation* grouping, including all offices."""
    from white_list_archive.parsers import cagliari_tables as ca
    from white_list_archive.parsers.multi_prefecture_tables import _DMY_SLASH, _iso_date

    groups = {}
    for pos, cols in _tables(path):
        if parma:
            if len(cols) < 6 or not cols[0].casefold().startswith("sezione ") or not _DMY_SLASH.fullmatch(cols[4]):
                continue
            key, label = cols[1:6], cols[0]
        else:
            if (len(cols) != 9 or not cols[0].isdigit() or ca._section_number(cols[1]) is None
                    or not ca._DATE.fullmatch(cols[6]) or not ca._DATE.fullmatch(cols[7])):
                continue
            key = (cols[2].casefold(), cols[5].casefold(), cols[3].casefold(), cols[4].casefold(),
                   cols[6], cols[7], ca._listed_status(cols[8]), cols[8].casefold())
            label = ca._section_number(cols[1])
        positions, sections = groups.setdefault(key, ([], []))
        positions.append(pos)
        if label not in sections:
            sections.append(label)
    result = []
    for record, (key, (positions, sections)) in zip(batch.records, groups.items(), strict=True):
        fields = record["source_fields"]
        if parma:
            same = (key[:3] == (record["name"], record["registered_office"], record["identifier_field_raw"])
                    and _iso_date(key[3]) == record["application_date"] and key[4] == record["outcome_raw"]
                    and sections == fields["sections"])
        else:
            same = (key == (record["name"].casefold(), record["identifier_field_raw"].casefold(),
                            record["registered_office"].casefold(), record["secondary_office"].casefold(),
                            fields["listing_date_raw_variants"][0], fields["expiry_date_raw_variants"][0],
                            record["source_status"], record["outcome_raw"].casefold())
                    and [f"Sezione {n}" for n in sorted(sections)] == fields["sections"])
        if not same:
            raise ValueError("Sector observation mismatch")
        result.append(positions)
    if sum(map(len, result)) != batch.diagnostics["sector_rows"]:
        raise ValueError("Sector denominator mismatch")
    return result


def _caltanissetta(path, batch, listed):
    from white_list_archive.parsers import caltanissetta_tables as ct

    anchors = []
    for pos, row in _tables(path):
        if len(row) != (8 if listed else 6) or "ragione sociale" in row[0].casefold():
            continue
        if listed:
            if not (ct._DATE.fullmatch(row[4]) and ct._DATE.fullmatch(row[5])):
                continue
        elif not ct._APPLICATION_DATE.fullmatch(row[5]):
            continue
        anchors.append((pos, row))
    result = []
    for record, (position, cells) in zip(batch.records, anchors, strict=True):
        fields = record["source_fields"]
        core = (record["name"], record["registered_office"], record["secondary_office"],
                record["identifier_field_raw"])
        activities = fields["requested_activities_source"]
        tail = ((fields["listing_date_raw_variants"][0], fields["expiry_date_raw_variants"][0],
                 activities, record["outcome_raw"]) if listed
                else (activities, fields["application_date_raw_variants"][0]))
        if core + tail != cells:
            raise ValueError("Caltanissetta anchor mismatch")
        result.append([position])
    return result


def _pisa(path, cfg, batch):
    from white_list_archive.parsers import pisa_tables

    pages, width = {"pisa-listed": (6, 10), "pisa-applicants": (1, 7),
                    "pisa-renewal-update": (1, 8)}[cfg["source_key"]]
    anchors = pisa_tables._rows(path, pages=pages, width=width,
                                expected_records=cfg["expected_source_rows"], source_key=cfg["source_key"])
    result = []
    for record, item in zip(batch.records, anchors, strict=True):
        if item["cells"][2:4] != [record["identifier_field_raw"], record["name"]]:
            raise ValueError("Pisa anchor mismatch")
        result.append([item["locator"]])
    return result


def _evidence(path, cfg):
    """Return original records alongside coordinates, never modifying the records."""
    from white_list_archive.parsers import multi_prefecture_tables as tables

    if cfg["source_key"] in legacy_positions.EDITIONS:
        return legacy_positions.evidence(path, cfg, _tables)
    if cfg["source_key"] in office_positions.EDITIONS:
        return office_positions.evidence(path, cfg)
    if cfg["source_key"] in table_positions.EDITIONS:
        return table_positions.evidence(path, cfg)
    area = cfg["authority_key"]
    listed = cfg["population_scope"] == "listed"
    if area == "cosenza":
        from white_list_archive.parsers import cosenza_combined_v2 as cs
        from white_list_archive.publishing.public_national_registry import _adapt_cosenza

        batch = _adapt_cosenza(path, cfg)
        lines = cs._lines(cs._bbox_words(path))
        # Page of the starting anchor only. A multi-line block can span pages.
        return batch, [[f'p{line["page"]}'] for line in lines if cs._is_row_start(line)]
    if area == "bolzano-bozen":
        from white_list_archive.parsers import bolzano_docx as bz

        reader = bz.parse_bolzano_listed if listed else bz.parse_bolzano_applicants
        batch = reader(path, cfg)
        return batch, _word_rows(batch, listed)
    if area == "bologna":
        batch = tables.PARSERS[cfg["parser"]](path, cfg)
        return batch, _bologna(path, batch, listed)
    if area == "parma":
        batch = tables.parse_parma(path, cfg)
        return batch, _sector_rows(path, batch, True)
    if area == "pisa":
        from white_list_archive.parsers import pisa_tables

        batch = pisa_tables.PARSERS[cfg["parser"]](path, cfg)
        return batch, _pisa(path, cfg, batch)
    if area == "caltanissetta":
        from white_list_archive.parsers import caltanissetta_tables

        batch = caltanissetta_tables.PARSERS[cfg["parser"]](path, cfg)
        return batch, _caltanissetta(path, batch, listed)
    if area == "cagliari":
        from white_list_archive.parsers import cagliari_tables

        batch = cagliari_tables.PARSERS[cfg["parser"]](path, cfg)
        if listed:
            return batch, _sector_rows(path, batch, False)
        return batch, _pages(batch, cfg, "page_row_counts", 2)
    if area == "forli-cesena":
        from white_list_archive.parsers.forli_cesena_combined import parse_forli_cesena_combined

        batch = parse_forli_cesena_combined(path, cfg)
        return batch, _pages(batch, cfg, "page_record_counts", 69)
    if area == "pesaro-e-urbino":
        from white_list_archive.parsers.pesaro_urbino_combined import parse_combined

        batch = parse_combined(path, cfg)
        return batch, _pages(batch, cfg, "page_rows", 21)
    if area == "ancona":
        from white_list_archive.parsers.ancona_combined import parse_ancona_combined

        batch = parse_ancona_combined(path, cfg)
        return batch, _pages(batch, cfg, "page_rows", 23)
    raise ValueError("Unreviewed source")


def positions(path, cfg, selected):
    """Bind exact observations by edition and ordinal. Input bytes checked by replay()."""
    if not reviewed(cfg) or len(selected) != cfg["expected_source_rows"]:
        raise ValueError("Unexpected edition")
    batch, coordinates = _evidence(path, cfg)
    if len(batch.records) != len(selected) or len(coordinates) != len(selected):
        raise ValueError("Position denominator mismatch")
    if cfg["authority_key"] == "cosenza":
        signature = ("white_list_archive.parsers.cosenza_combined_v2", "2")
    else:
        signature = (cfg["parser"], "1")
    source = cfg["source_key"]
    page_only = source in table_positions.TABLE_PAGE_ONLY or source in {
        "ancona-combined", "pesaro-urbino-combined", "forli-cesena-combined",
        "cosenza-combined", "cagliari-applicants",
    }
    if page_only:
        pattern = r"p[1-9]\d*"
    elif suffix(source) == ".xlsx":
        pattern = r"s[1-9]\d*:r[1-9]\d*"
    elif source == "prato-applicants":
        pattern = r"pipe[1-9]\d*"
    elif source == "chieti-applicants":
        pattern = r"para[1-9]\d*:bel[1-9]\d*"
    elif suffix(source) in {".docx", ".doc"}:
        pattern = r"t[1-9]\d*:r[1-9]\d*"
    elif cfg["authority_key"] == "pisa":
        pattern = r"p[1-9]\d*:r[1-9]\d*"
    else:
        pattern = r"p[1-9]\d*:t[1-9]\d*:r[1-9]\d*"
    lookup = {row["record_locator"]: row for row in selected}
    result = {}
    seen = set()
    for i, (row, locators) in enumerate(zip(batch.records, coordinates, strict=True), 1):
        key = row["record_locator"]
        if (key in result or key not in lookup or row["source_row_ordinal"] != i
                or key != f'{cfg["source_key"]}:{cfg["reference_date"]}:{i}'):
            raise ValueError("Ambiguous observation")
        other = lookup[key]
        if (any(row[k] != cfg[k] for k in (
                "source_key", "authority_key", "register_key", "reference_date", "population_scope"))
                or row["capture_sha256"] != cfg["sha256"]
                or (other["parser_name"], other["parser_version"]) != signature
                or any(row[k] != other[k] for k in (
                    "source_key", "authority_key", "register_key", "reference_date",
                    "capture_sha256", "population_scope", "source_row_ordinal", "name",
                    "identifier_field_raw", "source_status", "observed_listing_date",
                    "observed_expiry_date", "application_date", "decision_date",
                    "registration_date", "registered_office", "secondary_office",
                    "requested_activities", "outcome_raw"))):
            raise ValueError("Changed observation")
        if (not isinstance(locators, list) or not locators
                or (page_only and source not in table_positions.MULTI_PAGE and len(locators) != 1)
                or any(not isinstance(p, str) or not re.fullmatch(pattern, p) for p in locators)
                or len(set(locators)) != len(locators)
                or (not page_only and seen.intersection(locators))):
            raise ValueError("Invalid physical coordinate")
        seen.update(locators)
        result[key] = dict(capture_sha256=cfg["sha256"], positions=locators,
                           precision="page" if page_only else "row",
                           parser=signature[0], version=signature[1], rule="source-replay-v1")
    return result
