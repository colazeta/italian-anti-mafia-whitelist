"""Private Office replay. Worksheet/table and row numbers start at one."""
from collections import Counter
from contextlib import closing

from .position_contract import Edition

EDITIONS = {
    "arezzo-applicants": Edition(
        "arezzo", "arezzo-ordinary", "applicant",
        "arezzo_applicants", "2026-09-10", 32,
        "e12d9eb42894f90a4c7e40501006e36af14264ad34ce10cdee6c37e604bb15e7",
    ),
    "arezzo-listed": Edition(
        "arezzo", "arezzo-ordinary", "listed",
        "arezzo_listed", "2026-09-10", 332,
        "9543260b49417fc8b223dc88a5838cd2cf4ef182fe4d3b690e4f5dbd5f6afd5f",
    ),
    "campobasso-applicants": Edition(
        "campobasso", "campobasso-ordinary", "applicant",
        "campobasso_applicants", "2026-08-11", 19,
        "6b1b1f877a0ae5fe68d2472034975914723626a553257d4978296b3632a635ba",
    ),
    "campobasso-listed": Edition(
        "campobasso", "campobasso-ordinary", "listed",
        "campobasso_listed", "2026-08-11", 323,
        "9d07423eb023025e1dd318c610a205f287a4bee165e4f7fe34e2448f8d91d2a1",
    ),
    "fermo-applicants": Edition(
        "fermo", "fermo-ordinary", "applicant",
        "fermo_applicants", "2026-05-22", 75,
        "fa17e1f6676f84dc51e8abd1fd6e7627a1a2ed684a55c490708a06990e48676f",
    ),
    "fermo-listed": Edition(
        "fermo", "fermo-ordinary", "listed",
        "fermo_listed", "2026-05-22", 174,
        "2ed8f867c6ee477ec0af22a827ac0ccf54e4d483eec5de5fc27c812a0c31c6dd",
    ),
    "firenze-listed": Edition(
        "firenze", "firenze-ordinary", "listed",
        "firenze_listed", "2026-09-09", 539,
        "bc23303a5c9f398c4749def1178057f8d938644fe6f2b3745c8a8112901f17f0",
    ),
    "gorizia-listed": Edition(
        "gorizia", "gorizia-ordinary", "listed",
        "gorizia_listed", "2026-09-13", 117,
        "680f0822f56ce7499a5d3f6c9e524d3d33b631feca51886e57e70fdf9e5fbd6d",
    ),
    "grosseto-applicants": Edition(
        "grosseto", "grosseto-ordinary", "applicant",
        "grosseto_applicants", "2026-09-19", 12,
        "814b53753a5ec3cb962d63564b24d0f0b5104f47213d160dca8218a102028248",
    ),
    "grosseto-listed": Edition(
        "grosseto", "grosseto-ordinary", "listed",
        "grosseto_listed", "2026-09-19", 406,
        "4e5221c25c669c062dd8512ea77bdf5760130bc8f1c2bcdb9ef456b66f5f6c18",
    ),
}

# Physical rows before grouping across activities, not distinct observations.
_SECTORS = {
    "arezzo-listed": 616, "campobasso-listed": 882, "firenze-listed": 989,
    "gorizia-listed": 186, "grosseto-listed": 762, "grosseto-applicants": 35,
}


def _identity(record):
    return tuple(record[k] for k in ("name", "registered_office", "secondary_office", "identifier_field_raw"))


def _word_applicants(path, batch, reader, repeated):
    from docx import Document
    from white_list_archive.parsers.multi_prefecture_tables import _clean

    table, = Document(path).tables
    anchors = []
    headers = 0
    for i, row in enumerate(table.rows, 1):
        values = tuple(_clean(cell.text) for cell in row.cells[:6])
        joined = " | ".join(values).casefold()
        if "ragione sociale" in joined and "data di presentazione" in joined:
            headers += 1
        elif any(values):
            anchors.append((i, values))
    if headers != (2 if repeated else 1):
        raise ValueError("Applicant headers changed")
    result = []
    for record, (i, values) in zip(batch.records, anchors, strict=True):
        if (len(values) != 6 or values[:4] != _identity(record)
                or values[4] != record["source_fields"]["requested_activities_source"]
                or not record["application_date"] or reader._source_date(values[5]) != record["application_date"]):
            raise ValueError("Word applicant mismatch")
        result.append([f"t1:r{i}"])
    return result


def _gorizia(batch):
    result = []
    counts = Counter()
    for record in batch.records:
        fields = record["source_fields"]
        rows = fields["source_rows"]
        if sorted({t for t, r in rows}) != fields["sections"]:
            raise ValueError("Word sections changed")
        locators = []
        for t, r in rows:
            if type(t) is not int or not 1 <= t <= 10 or type(r) is not int or r < 2:
                raise ValueError("Invalid Word anchor")
            counts[t] += 1
            locators.append(f"t{t}:r{r}")
        result.append(locators)
    if {t: counts[t] for t in range(1, 11)} != batch.diagnostics["section_rows"]:
        raise ValueError("Word denominator changed")
    return result


def _arezzo_rows(sheets):
    """Firenze uses the same reviewed grouping, including malformed listing text."""
    from white_list_archive.parsers.arezzo_openxml import _source_date
    from white_list_archive.parsers.multi_prefecture_tables import _clean

    for sheet, worksheet in enumerate(sheets, 1):
        rows = list(worksheet.iter_rows(values_only=True))
        section = _clean(rows[3][0])
        for number, row in enumerate(rows[5:], 6):
            fields = tuple(_clean(v) for v in row[:7])
            if not any(fields):
                continue
            if len(fields) != 7 or not all(fields[k] for k in (0, 3, 4, 5)) or not _source_date(row[5]):
                raise ValueError("Incomplete sector observation")
            key = (*fields[:4], _source_date(row[4]) or "RAW:" + fields[4], _source_date(row[5]), fields[6])
            yield key, section, f"s{sheet}:r{number}", fields[6]


def _campobasso_rows(sheets):
    """B:I. The parser groups across province placeholders and update variants."""
    from white_list_archive.parsers.campobasso_openxml import _normalise_section, _source_date
    from white_list_archive.parsers.multi_prefecture_tables import _clean

    worksheet, = sheets
    section = None
    active = False
    for i, row in enumerate(worksheet.iter_rows(values_only=True), 1):
        values = [_clean(v) for v in row]
        markers = {s for v in values if (s := _normalise_section(v))}
        if markers:
            section, = markers
            active = False
            continue
        header = " | ".join(values).casefold()
        if all(token in header for token in ("ragione sociale", "codice fiscale", "data di iscrizione",
                                              "aggiornamento in corso")):
            active = True
            continue
        if not active or not section or len(values) < 8 or not all(values[k] for k in (1, 6, 7)):
            continue
        key = (values[1], values[2], values[4], values[5], _source_date(row[6]), _source_date(row[7]))
        yield key, section, f"s1:r{i}", values[8] if len(values) > 8 else ""


def _sector_positions(batch, rows, campobasso):
    groups = {}
    for key, section, position, update in rows:
        positions, sections, updates = groups.setdefault(key, ([], [], []))
        positions.append(position)
        if section not in sections:
            sections.append(section)
        if update and update not in updates:
            updates.append(update)
    result = []
    for record, (key, (positions, sections, updates)) in zip(batch.records, groups.items(), strict=True):
        fields = record["source_fields"]
        listing = record["observed_listing_date"]
        if not listing and not campobasso:
            raw, = fields["listing_date_raw_variants"]
            listing = "RAW:" + raw
        expected = (*_identity(record), listing, record["observed_expiry_date"])
        if not campobasso:
            expected += (record["outcome_raw"],)
        if key != expected or sections != fields["sections"] or " | ".join(updates) != record["outcome_raw"]:
            raise ValueError("Workbooks disagree with sector observations")
        result.append(positions)
    return result


def _fermo(path, batch, role, reader):
    rows, _ = reader._workbook_rows(path, population=role)
    extracted = reader._extract(rows, population=role)
    result = []
    for record, row in zip(batch.records, extracted, strict=True):
        if (type(row["source_row"]) is not int or row["source_row"] < 10
                or (row["name"], row["office"], "", row["identifier_raw"]) != _identity(record)
                or row["activities"] != record["requested_activities"] or row["note"] != record["outcome_raw"]
                or row.get("listing_date", "") != record["observed_listing_date"]
                or row.get("expiry_date", "") != record["observed_expiry_date"]
                or row.get("application_date", "") != record["application_date"]):
            raise ValueError("Fermo worksheet mismatch")
        result.append([f's1:r{row["source_row"]}'])
    return result


def _grosseto_key(values, dates, status):
    return tuple(v.casefold() for v in values) + dates + status


def _grosseto(path, batch, role, reader):
    rows, _ = reader._workbook(path, population=role)
    listed = role == "listed"
    extracted = reader._listed_sector_rows(rows) if listed else reader._applicant_sector_rows(rows)
    groups = {}
    for row in extracted:
        values = row["name"], row["office"], row["secondary"], row["identifier_raw"]
        dates = (row["listing_date"], row["expiry_date"]) if listed else (row["application_date"],)
        status = (row["status"], row["note"].casefold()) if listed else ()
        key = _grosseto_key(values, dates, status)
        groups.setdefault(key, []).append((row["section"], row["row"]))
    result = []
    for record, (key, members) in zip(batch.records, groups.items(), strict=True):
        dates = ((record["observed_listing_date"], record["observed_expiry_date"]) if listed
                 else (record["application_date"],))
        status = (record["source_status"], record["outcome_raw"].casefold()) if listed else ()
        sections = sorted({s for s, _ in members})
        if (key != _grosseto_key(_identity(record), dates, status) or len(sections) != len(members)
                or [f"Sezione {s}" for s in sections] != record["requested_activities"]):
            raise ValueError("Grosseto sector mismatch")
        result.append([f"s1:r{n}" for _, n in members])
    return result


def evidence(path, cfg):
    """Selected bytes are authenticated by locator_replay before invoking this reader."""
    pin = EDITIONS.get(cfg["source_key"])
    if pin is None or not pin.matches(cfg):
        raise ValueError("Unreviewed Office edition")
    if pin.authority == "gorizia":
        from white_list_archive.parsers.gorizia_tables import parse_gorizia_listed
        batch = parse_gorizia_listed(path, cfg)
        positions = _gorizia(batch)
    elif pin.authority == "fermo":
        from white_list_archive.parsers import fermo_openxml as reader
        batch = reader.PARSERS[pin.parser](path, cfg)
        positions = _fermo(path, batch, pin.role, reader)
    elif pin.authority == "grosseto":
        from white_list_archive.parsers import grosseto_openxml as reader
        batch = reader.PARSERS[pin.parser](path, cfg)
        positions = _grosseto(path, batch, pin.role, reader)
    else:
        import openpyxl
        from white_list_archive.parsers import arezzo_openxml, campobasso_openxml
        from white_list_archive.parsers.firenze_sources import parse_firenze_listed

        campobasso = pin.authority == "campobasso"
        reader = campobasso_openxml if campobasso else arezzo_openxml
        parse = parse_firenze_listed if pin.authority == "firenze" else reader.PARSERS[pin.parser]
        batch = parse(path, cfg)
        if batch.diagnostics.get("dropped_date_rows"):
            raise ValueError("Dropped Office rows")
        if pin.role == "applicant":
            positions = _word_applicants(path, batch, reader, campobasso)
        else:
            rows = _campobasso_rows if campobasso else _arezzo_rows
            with closing(openpyxl.load_workbook(path, data_only=True, read_only=True)) as book:
                positions = _sector_positions(batch, rows(book.worksheets), campobasso)
    expected = _SECTORS.get(cfg["source_key"], pin.count)
    if (batch.diagnostics["parser"] != pin.parser or len(batch.records) != pin.count
            or len(positions) != pin.count or any(not p for p in positions)
            or sum(map(len, positions)) != expected or len(set().union(*positions)) != expected
            or batch.diagnostics.get("sector_rows", pin.count) != expected):
        raise ValueError("Office denominator mismatch")
    return batch, positions
