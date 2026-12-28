"""Private observations on individually checked CSV and HTML bodies.

The approved September parsers, their expected values and the public export
remain unchanged. No source date is copied from them. Every new body needs
explicit compatibility review, even if its layout appears identical.
"""
from collections import Counter, defaultdict
import csv
from datetime import datetime
import hashlib
import io
import re

from . import lodi_sheets as sheets, milano_webapp as web
from .multi_prefecture_tables import ParsedBatch, _clean, _record

VERSION = "7-private.1"
PINS = {
    "lodi_listed": ("lodi-listed", "listed", 33431,
                    "60652c72bcaf9a184075c7e57eb9aef555a92f24cafdce1d0f26e0cb3a3b0cd1"),
    "lodi_applicants": ("lodi-applicants", "applicant", 2509,
                        "44e3c62fd5a5369a06ddeebc4dff72a60eb7ed16caf9dfbc12211eb8bb4724d7"),
    "milano_combined": ("milano-combined", "listed_and_applicant", 992522,
                        "aeeaf45f41c3e0f208d2f8c81f68de367f83e78ad4a1e605391d62ba84d7518d"),
}


def eligible(cfg):
    name = cfg.get("parser")
    if name not in PINS:
        return False
    source, role, _, digest = PINS[name]
    return (cfg.get("source_key") == source and cfg.get("population_scope") == role
            and cfg.get("authority_key") == source.split("-")[0]
            and cfg.get("register_key") == cfg.get("authority_key")+"-ordinary"
            and cfg.get("sha256") == digest and cfg.get("reference_date") == "")


def require(ok):
    if not ok:
        raise ValueError("Unverified mutable-source evidence")


def _day(value):
    sheets._calendar_date(value, context="private observation")
    return datetime.strptime(value, "%d/%m/%Y").date()


def _csv_rows(raw, listed):
    text = raw.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    require(len(rows) == (302 if listed else 12) and all(len(r) == 7 for r in rows))
    require(all(r[0].strip() and not any(map(str.strip, r[1:])) for r in rows[:2]))
    positions = dict(zip((3,49,74,123,143,199,248,255,259,266), sheets._SECTION_ACTIVITY))
    section = None
    headers = {}
    seen = Counter()
    for i, raw_cells in enumerate(rows, 1):
        cells = tuple(map(_clean, raw_cells))
        if i <= 2:
            continue
        if i == (265 if listed else 3):
            require(not any(cells))
            continue
        if listed and i in positions:
            section = positions[i]
            require(list(filter(bool, cells)) == ["Sezione "+section])
            continue
        if listed and i-1 in positions:
            require(list(filter(bool, cells)) == [sheets._SECTION_ACTIVITY[section]])
            continue
        if (listed and i-2 in positions) or (not listed and i == 4):
            expected = ("RAGIONE SOCIALE", "SEDE LEGALE",
                        "SEDE SECONDARIA CON RAPPRESENTANZA IN ITALIA",
                        "PARTITA IVA" if section == "VIII" else "CODICE FISCALE/PARTITA IVA",
                        "DATA DI ISCRIZIONE","DATA SCADENZA ISCRIZIONE","AGGIORNAMENTO IN CORSO")
            if not listed:
                expected = ("Ragione sociale", "Sede Legale",
                            "Sede secondaria con rappresentanza stabile in Italia",
                            "Codice Fiscale/Partita IVA", "Attività per cui è richiesta l'iscrizione",
                            "Data di presentazione dell'istanza", "Esito")
            require(cells == expected)
            headers[section] = (i, raw_cells)
            continue
        require(section in headers and cells[0] and cells[1])
        ids = sheets._positive_identifiers(cells[3])
        require(len(ids)==1)
        seen[section] += 1
        yield cells, ids[0], dict(row=i, section=section, cells=raw_cells,
                                  header_row=headers[section][0], header=headers[section][1])
    require(list(seen.values()) == ([43,22,46,17,53,46,4,1,3,34] if listed else [8]))


def _lodi(raw, cfg):
    listed = cfg["parser"] == "lodi_listed"
    groups = defaultdict(list)
    for cells, code, physical in _csv_rows(raw, listed):
        # Do not group different names or offices on the sole basis of a code.
        key = (cells[0].casefold(),cells[1].casefold(),cells[2].casefold(),cells[3].upper(),*cells[4:])
        groups[key].append((cells,code,physical))
    records = []
    for group in groups.values():
        cells, code, _ = group[0]
        evidence = [r[2] for r in group]
        require(len({x["section"] for x in evidence}) == len(group))
        if listed:
            require(_day(cells[4]) <= _day(cells[5]))
            require(not cells[6] or cells[6].casefold().startswith("in aggiornamento"))
            status = "renewal_update_in_progress" if cells[6] else "listed"
            details = dict(listing_date=cells[4], expiry_date=cells[5], primary_date_label="Data iscrizione",
                           activities=[sheets._SECTION_ACTIVITY[x["section"]] for x in evidence])
        else:
            decision = ""
            date = _day(cells[5])
            if cells[6].casefold() == "in istruttoria":
                status = "pending"
            else:
                denial = sheets._DENIAL.fullmatch(cells[6])
                require(denial and _day(denial[1]) >= date)
                status, decision = "rejected_or_denied", denial[1]
            details = dict(application_date=cells[5],decision_date=decision,activities=[cells[4]],
                           primary_date_label="Data presentazione istanza")
        rec = _record(cfg,len(records)+1,name=cells[0],office=cells[1],secondary=cells[2],
                      identifier_raw=cells[3],status=status,outcome_raw=cells[6],
                      source_fields=dict(physical_rows=evidence),**details)
        rec["identifiers"] = [code]
        records.append(rec)
    counts = dict(Counter(r["source_status"] for r in records))
    require(counts == ({"listed":154, "renewal_update_in_progress":15} if listed else
                       {"pending":6, "rejected_or_denied":2}))
    return records, dict(physical_rows=302 if listed else 12, status_counts=counts,
                         data_rows=sum(map(len,groups.values())), held=[])


def _isolate(tables):
    """Retain the actual section/row numbering through a local decoding defect."""
    held = []
    for section, table in enumerate(tables, 1):
        for row, cells in enumerate(table, 1):
            affected = [j for j,c in enumerate(cells) if re.search(r"[\udc80-\udcff]", c)]
            if affected:
                require(row > 2 and len(cells)==6 and affected == [0])
                held.append(dict(section=section, row=row, column=1, reason="undefined_cp1252_byte"))
                # Leave a hole. The original, including every byte, remains in the archive.
                table[row-1] = []
    return held


def _milano(raw, cfg):
    from lxml import etree

    text = raw.decode("cp1252", errors="surrogateescape")
    require(text.encode("cp1252", errors="surrogateescape") == raw)
    require(len(re.findall(r"[\udc80-\udcff]", text)) == 1)
    tables = web._parse_tables(text)
    # Independent reader. Replacement is used solely to validate the coordinates,
    # never as a correction to a company name.
    view = raw.decode("cp1252",errors="replace")
    parser = etree.HTMLParser(encoding="UTF-8", no_network=True, recover=False, huge_tree=False)
    tree = etree.fromstring(view.encode("utf-8"), parser)
    other = tree.findall(".//table")
    require(len(other) == len(tables) == 10 and not parser.error_log)
    require(sum(len(t) for t in tables) == 4312)
    for i, table in enumerate(other):
        rows = table.findall(".//tr")
        require(len(rows) == len(tables[i]))
        require(_clean(" ".join(rows[0].itertext())) == web._EXPECTED_SECTION_PREFIXES[i])
        for n, row in enumerate(rows[1:], 1):
            cells = []
            for cell in row:
                if cell.tag in {"th","td"}:
                    width = int(cell.get("colspan","1"))
                    require(1 <= width <= 6)
                    cells.extend([_clean("".join(cell.itertext()))]+[""]*(width-1))
            require(cells == [re.sub(r"[\udc80-\udcff]", "\ufffd", v) for v in tables[i][n]])
    held = _isolate(tables)
    require([(r["section"],r["row"]) for r in held] == [(4,127)])
    batch = web._group_tables(tables, cfg, 4291, 2665,
                              {"listed":1029, "renewal_update_in_progress":503, "pending":1133},
                              2665, 1)
    require(sum(len(r["source_fields"]["physical_locators"]) for r in batch.records)==4291)
    require(all(not r["observed_listing_date"] or r["observed_listing_date"] <= r["observed_expiry_date"]
                for r in batch.records))
    diag = dict(batch.diagnostics, held=held, data_rows=4292, physical_rows=4312)
    diag.pop("public_records")
    return batch.records, diag


def parse(path, cfg):
    require(eligible(cfg))
    raw = path.read_bytes()
    require(len(raw) == PINS[cfg["parser"]][2] and hashlib.sha256(raw).hexdigest() == cfg["sha256"])
    records, diag = (_lodi if cfg["authority_key"]=="lodi" else _milano)(raw, cfg)
    for i, record in enumerate(records,1):
        record.update(parser_name=cfg["parser"], parser_version=VERSION,
                      record_locator=f"{cfg['source_key']}:{cfg['sha256']}:{i}")
    diag.update(parser=cfg["parser"],parser_version=VERSION,private_records=len(records),
                publication_approved=False, edition_verified=False)
    return ParsedBatch(records,diag)
