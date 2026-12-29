"""Private replay of two PDF pairs and three legacy Word documents.

Grid or delimited source positions are reconstructed before comparing the
selected observations. Only signed-off series and byte identities are routed.
"""
import html
import re
from collections import defaultdict
from xml.etree import ElementTree

from .position_contract import Edition


EDITIONS = {
    "pistoia-listed": Edition(
        "pistoia", "pistoia-ordinary", "listed",
        "pistoia_listed", "2026-08-21", 272,
        "f26819f1ebe6b3217a2055d793b5cfdc60380c8ed4d17fe8097fdab356de8c86",
    ),
    "pistoia-applicants": Edition(
        "pistoia", "pistoia-ordinary", "applicant",
        "pistoia_applicants", "2026-08-21", 45,
        "4045086a335fd80e4f493c9a0e6aca73fa58ca491e5c04a42f007879661bd965",
    ),
    "alessandria-listed": Edition(
        "alessandria", "alessandria-ordinary", "listed",
        "alessandria_listed_2026_10", "2026-10-28", 390,
        "7081de5f4bd1a583abc2a9024396857db3717e2ed6d1ad0f5a4d6e30dc7152cf",
    ),
    "alessandria-applicants": Edition(
        "alessandria", "alessandria-ordinary", "applicant",
        "alessandria_applicants_2026_10", "2026-10-28", 65,
        "b10733818c5e7f04b40c3b7d76da837acbe12e300e2d2e9b79f249bd48837b34",
    ),
    "chieti-listed": Edition(
        "chieti", "chieti-ordinary", "listed",
        "chieti_legacy_listed", "2026-09-18", 759,
        "09c9b3ae1b1f4145c2a3795738a8d80d872c9816752cedb31b34cd730d801ddd",
    ),
    "chieti-applicants": Edition(
        "chieti", "chieti-ordinary", "applicant",
        "chieti_legacy_applicants", "2026-09-18", 177,
        "2628230c417cf7b961d4a22490ba04f1b548c512782bd19a211890e11df54dc1",
    ),
    "prato-applicants": Edition(
        "prato", "prato-ordinary", "applicant",
        "prato_legacy_applicants", "2026-09-21", 23,
        "cbf5c84522db544adb495272ebe170d105d35a9131e1853396b0584b7865a27d",
    ),
}
DOC = {"chieti-listed", "chieti-applicants", "prato-applicants"}


def _chieti_listed(xml, batch, reader):
    """Match all six columns and every occurrence, even across sectors."""
    from white_list_archive.parsers.multi_prefecture_tables import _clean
    doc = ElementTree.fromstring(re.sub(r'<!DOCTYPE book PUBLIC.*?docbookx\.dtd">\s*', "", xml, flags=re.S))
    physical = []
    for t, table in enumerate(doc.findall(".//informaltable"), 1):
        for r, line in enumerate(table.findall(".//row"), 1):
            cells = [_clean("".join(c.itertext())) for c in line.findall("./entry")]
            if len(cells) != 6:
                raise ValueError("Invalid Word grid")
            if any(cells) and not cells[0].casefold().startswith("ragione sociale"):
                physical.append((f"t{t}:r{r}", cells))
    groups = {}
    for (pos, row), (section, expected) in zip(physical, reader._listed_rows(xml), strict=True):
        if row != expected:
            raise ValueError("Word grid drift")
        locs, sections = groups.setdefault(tuple(row), ([], []))
        locs.append(pos)
        if section not in sections:
            sections.append(section)
    result = []
    for rec, (values, (locs, sections)) in zip(batch.records, groups.items(), strict=True):
        fields = rec["source_fields"]
        if (values[:3] != (rec["name"], rec["registered_office"], rec["identifier_field_raw"])
                or fields["listing_date_raw_variants"] != ([values[3]] if values[3] else [])
                or fields["expiry_date_raw_variants"] != ([values[4]] if values[4] else [])
                or values[5] != rec["outcome_raw"] or sections != fields["sections"]):
            raise ValueError("Word group drift")
        result.append(locs)
    if sum(map(len, result)) != batch.diagnostics["sector_rows"]:
        raise ValueError("Missing sector row")
    return result


def _chieti_forms(xml, reader):
    """Offset of the first physical BEL-delimited cell after the header."""
    from white_list_archive.parsers.multi_prefecture_tables import _clean
    blocks = [(i, s) for i, s in enumerate(re.findall(r"<para>(.*?)</para>", xml, re.S), 1)
              if "\x07" in s]
    (number, block), = blocks
    text = html.unescape(re.sub(r"<[^>]+>", "", block))
    cells = [_clean(x) for x in text.split("\x07")]
    if cells[-1] == "" and len(cells) % 8 == 1:
        cells.pop()
    if len(cells) % 8 or cells[7] or cells[0] != "Ragione Sociale":
        raise ValueError("Invalid Word field boundaries")
    for start, row in zip(range(8, len(cells), 8), reader._applicant_rows(xml), strict=True):
        if cells[start:start+8] != [*row, ""]:
            raise ValueError("Ambiguous Word field group")
        yield f"para{number}:bel{start+1}", row


def _prato_forms(path, reader):
    """Cell index in the pipe-delimited table, counting the header and blanks."""
    from white_list_archive.parsers.multi_prefecture_tables import _clean
    blocks = reader._antiword_paragraphs(path)
    text = " ".join(blocks[5:])
    start = text.casefold().index("ragione sociale")
    cells = [_clean(x) for x in text[start:].split("|")]
    if len(blocks) != 21 or len(cells) != 193 or tuple(cells[:7]) != reader._APPLICANT_HEADER:
        raise ValueError("Invalid Word header")
    index = 7
    for row in reader._applicant_rows(path):
        while index < len(cells) and not cells[index]:
            index += 1
        if (cells[index:index+7] != row or index + 7 >= len(cells) or cells[index+7]):
            raise ValueError("Invalid pipe group")
        yield f"pipe{index+1}", row
        index += 8
    if any(cells[index:]):
        raise ValueError("Unassigned Word cells")


def _forms(physical, batch, prato):
    result = []
    for (pos, row), rec in zip(physical, batch.records, strict=True):
        fields = rec["source_fields"]
        date = fields["application_date_raw"] if prato else (fields["application_date_raw_variants"] or [""])[0]
        if row != [rec["name"], rec["registered_office"], rec["secondary_office"],
                   rec["identifier_field_raw"], fields["requested_activities_source"], date, rec["outcome_raw"]]:
            raise ValueError("Word application drift")
        result.append([pos])
    return result


def _listed(physical, batch, alessandria):
    """Match complete sector memberships and every variation of both offices."""
    from white_list_archive.parsers import multi_prefecture_tables as f
    observed = defaultdict(list)
    by_identity = defaultdict(list)
    for i, record in enumerate(batch.records):
        by_identity[record["name"], record["identifier_field_raw"], record["outcome_raw"]].append(i)
    current = ""
    for pos, row in physical:
        if row and row[0].upper().startswith("SEZIONE") and not any(row[1:]):
            current = row[0]
            continue
        if alessandria:
            if len(row) < 6 or not any(f._AL_YEAR.search(c) for c in row[4:6]):
                continue
            if len(row) != 7:
                raise ValueError("Malformed dated sector row")
            dates = tuple(map(f._alessandria_source_date, row[4:6]))
        else:
            if len(row) < 7 or not f._DMY_DOT.fullmatch(row[4]):
                continue
            dates = tuple(map(f._iso_date, row[4:6]))
        matches = []
        candidates = by_identity[row[0], row[3], row[6]]
        for i in candidates:
            rec = batch.records[i]
            fields = rec["source_fields"]
            if alessandria and not all(dates):
                # The October reader retains two malformed inputs only within
                # an unambiguous date group. Do not repair or invent their dates.
                if (len(candidates) != 1 or not any(dates)
                        or " | ".join(row[4:6]) not in fields["malformed_date_pairs"]):
                    continue
            elif dates != (rec["observed_listing_date"], rec["observed_expiry_date"]):
                continue
            if alessandria and (row[4] not in fields["listing_date_raw_variants"]
                                or row[5] not in fields["expiry_date_raw_variants"]):
                continue
            matches.append(i)
        if len(matches) != 1:
            raise ValueError("Ambiguous sector membership")
        observed[matches[0]].append((pos, current, row[1], row[2]))
    if (sum(map(len, observed.values())) != batch.diagnostics["sector_rows"]
            or len(observed) != len(batch.records) or batch.diagnostics.get("dropped_date_rows", 0)):
        raise ValueError("Sector denominator mismatch")
    result = []
    for i, rec in enumerate(batch.records):
        for j, field in enumerate(("sections", "registered_office_variants", "secondary_office_variants"), 1):
            values = {row[j] for row in observed[i] if row[j]}
            if values != set(rec["source_fields"][field]):
                raise ValueError("Sector evidence mismatch")
        result.append([row[0] for row in observed[i]])
    return result


def _applicants(physical, batch, alessandria):
    from white_list_archive.parsers import multi_prefecture_tables as f
    rows = []
    for pos, row in physical:
        if alessandria:
            if len(row) >= 5 and f._DMY_FLEX.fullmatch(row[4]):
                if len(row) != 6:
                    raise ValueError("Invalid application width")
                rows.append((pos, (*row[:2], "", *row[2:])))
        else:
            dates = [i for i, cell in enumerate(row) if f._DMY_DOT.fullmatch(cell)]
            if dates:
                if len(dates) != 1 or dates[0] < 5 or dates[0]+1 >= len(row):
                    raise ValueError("Application date is not a unique anchor")
                j = dates[0]
                rows.append((pos, row[j-5:j+2]))
    if len(rows) != batch.diagnostics["date_rows"] or batch.diagnostics["dropped_date_rows"]:
        raise ValueError("Application denominator mismatch")
    result = []
    recovered = 0
    for (pos, row), rec in zip(rows, batch.records, strict=True):
        name, office, secondary, number, activity, day, outcome = row
        # The Pistoia reader can recover a blank first cell from text outside
        # the grid. The pointer covers the observation, not that field.
        if not name and not alessandria:
            recovered += 1
        elif not name or name != rec["name"]:
            raise ValueError("Application name mismatch")
        if (not number or not rec["name"]
                or (office, secondary, number, f._iso_date(day), outcome)
                != (rec["registered_office"], rec["secondary_office"], rec["identifier_field_raw"],
                    rec["application_date"], rec["outcome_raw"])
                or (alessandria and activity != rec["source_fields"]["requested_activities_source"])
                or (not alessandria and f._activities(activity) != rec["requested_activities"])):
            raise ValueError("Changed application row")
        result.append([pos])
    if recovered != batch.diagnostics.get("recovered_names", 0):
        raise ValueError("Name recovery denominator mismatch")
    return result


def evidence(path, cfg, tables):
    from white_list_archive.parsers import alessandria_october as a
    from white_list_archive.parsers import chieti_legacy_doc as c
    from white_list_archive.parsers import multi_prefecture_tables as f
    from white_list_archive.parsers import prato_sources as p

    source = cfg["source_key"]
    if source not in EDITIONS or not EDITIONS[source].matches(cfg):
        raise ValueError("Unexpected edition")
    if source == "chieti-listed":
        batch = c.parse_chieti_listed(path, cfg)
        return batch, _chieti_listed(c._antiword_docbook(path), batch, c)
    if source == "chieti-applicants":
        batch = c.parse_chieti_applicants(path, cfg)
        return batch, _forms(_chieti_forms(c._antiword_docbook(path), c), batch, False)
    if source == "prato-applicants":
        batch = p.parse_prato_applicants(path, cfg)
        return batch, _forms(_prato_forms(path, p), batch, True)
    readers = {"alessandria-listed": a.parse_listed, "alessandria-applicants": a.parse_applicants,
               "pistoia-listed": f.parse_pistoia_listed, "pistoia-applicants": f.parse_pistoia_applicants}
    batch = readers[source](path, cfg)
    check = _listed if cfg["population_scope"] == "listed" else _applicants
    return batch, check(tables(path), batch, cfg["authority_key"] == "alessandria")
