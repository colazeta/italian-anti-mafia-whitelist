"""Undated, private candidates from a closed set of reviewed PDF table layouts.

An occurrence is a physical row, including possible repetitions across sections.
Neither a document's name nor an old edition is evidence for a new legal status.
No registry parser imports or registers this reader.
"""
from collections import Counter
from datetime import date
from hashlib import sha256
from pathlib import Path
import re

import pdfplumber

from .multi_prefecture_tables import ParsedBatch, _clean, _record

NAME = "private_pdf_table_candidate"
VERSION = "2"
# Exact predecessor column positions, zero based, from the respective *_tables
# readers. Each layout is (width, name, identifier, primary date, optional expiry).
# Never infer a different shape from a neighbouring document or population.
LAYOUTS = {
    "lecce-listed":          ((7, 0, 3, 4, 5),),
    "lecce-applicants":      ((4, 0, 2, 3, None),),
    "messina-listed":        ((8, 0, 3, 4, 5),),
    "torino-listed":         ((10, 0, 3, 7, 8),),
    "torino-applicants":     ((7, 0, 3, 5, None),),
    "pisa-listed":           ((10, 3, 2, 8, 9),),
    "pisa-applicants":       ((7, 3, 2, 1, None),),
    "brindisi-listed":       ((7, 0, 3, 4, 5),),
    "cagliari-listed":       ((9, 2, 5, 6, 7),),
    "cagliari-applicants":   ((8, 1, 4, 6, None), (7, 1, 3, 5, None)),
    "caltanissetta-listed":  ((8, 0, 3, 4, 5),),
    "caltanissetta-applicants": ((6, 0, 3, 5, None),),
    "caserta-listed":        ((9, 1, 4, 5, 6),),
    "caserta-applicants":    ((8, 1, 4, 6, None),),
    "catanzaro-listed":      ((7, 0, 3, 4, 5),),
    "catanzaro-applicants":  ((5, 0, 2, 4, None),),
    "crotone-listed":        ((6, 0, 1, 3, 4),),
    "crotone-applicants":    ((6, 1, 0, 5, None),),
    "foggia-listed":         ((7, 0, 3, 4, 5),),
    "foggia-applicants":     ((7, 0, 3, 5, None),),
    "laquila-listed":        ((8, 0, 3, 5, 6),),
    "laquila-applicants":    ((7, 0, 3, 5, None),),
    "lucca-listed":          ((6, 0, 2, 4, 5),),
    "lucca-applicants":      ((5, 0, 2, 4, None),),
    "siracusa-applicants":   ((6, 0, 3, 5, None),),
}
MAX_BYTES = 2_500_000
MAX_PAGES = 150


def matches(cfg):
    key = cfg["source_key"]
    if key not in LAYOUTS:
        return False
    authority, population = key.split("-")
    register = "pisa-white-list" if authority == "pisa" else authority + "-ordinary"
    return (cfg.get("authority_key") == authority and cfg.get("register_key") == register
            and cfg.get("population_scope") == ("listed" if population == "listed" else "applicant")
            and cfg.get("parser") == key.replace("-", "_"))


_MONTHS = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()


def _calendar(text, authority):
    if authority == "crotone":
        named = re.fullmatch(r"([0-9]{1,2})(?:°)? ([a-z]+) ([0-9]{4})", text.casefold())
        if named:
            day, month, year = named.groups()
            try:
                return date(int(year), _MONTHS.index(month) + 1, int(day))
            except ValueError:
                return None
    m = re.fullmatch(r"([0-9]{1,2})[./-]([0-9]{1,2})[./-]([0-9]{4})", text)
    if m:
        d, month, year = map(int, m.groups())
        try:
            return date(year, month, d)
        except ValueError:
            pass
    return None


def _heading(row, layout):
    _, name, identifier, primary, expiry = layout
    labels = [re.sub("[^a-z]", "", cell.casefold()) for cell in row]
    if not any(w in labels[name] for w in ("ragionesociale", "denominazione")):
        return False
    if not any(w in labels[identifier] for w in ("codicefiscale", "partitaiva", "cfpi", "cfiva")):
        return False
    if expiry is not None:
        return "iscriz" in labels[primary] and "scadenz" in labels[expiry]
    return any(s in labels[primary] for s in ("istanza", "presentaz", "domanda", "richiesta"))


def eligible_header_review(cfg):
    """Only a single ordinary predecessor, never a combined or special register."""
    authority = cfg.get("authority_key")
    role = cfg.get("population_scope")
    if not authority or role not in ("listed", "applicant"):
        return False
    expected = authority + ("-listed" if role == "listed" else "-applicants")
    return (cfg.get("register_key") == authority + "-ordinary"
            and cfg.get("source_key") == expected and expected not in LAYOUTS)


def explicit_header(row, role):
    """Require one distinct, explicit label per field on the same ruled table."""
    if not 3 <= len(row) <= 24 or role not in ("listed", "applicant"):
        return None
    labels = [re.sub(r"[\s./’'():_-]", "", cell.casefold()) for cell in row]

    def slots(pattern):
        return [i for i, label in enumerate(labels) if re.fullmatch(pattern, label)]

    names = slots(r"ragionesociale(?:dellimpresa)?|denominazione(?:sociale|impresa|dellimpresa)?|ditta|impresa|denominazioneragionesociale|ragionesocialedenominazione|denominazioneditta|denominazioneaziendale")
    fiscal = r"(?:codicefiscale|codfiscale|codfisc|cf|partitaiva|piva|pi)"
    ids = slots(fiscal + "(?:(?:o|e|eo|oppure|&)?" + fiscal + ")?")
    starts = slots(r"data(?:di|d)?(?:prima)?iscrizione(?:inwhitelist|nellawhitelist|nellelenco|allelenco)?")
    ends = slots(r"(?:data)?(?:di)?scadenza(?:dell|della|di|d)?(?:iscrizione|validita|validità)?")
    requests = slots(r"data(?:di)?(?:presentazione|ricezione|prima|presentazionedella)?(?:dell|della|di)?(?:istanza|domanda|richiesta)(?:diiscrizione|diiscrizioneinwhitelist)?")
    if len(names) != 1 or len(ids) != 1:
        return None
    if role == "listed" and not requests and len(starts) == len(ends) == 1:
        return len(row), names[0], ids[0], starts[0], ends[0]
    if role == "applicant" and len(requests) == 1 and not starts and not ends:
        return len(row), names[0], ids[0], requests[0], None
    return None


def _expiry(text, authority):
    """Recognise an explicit renewal annotation only in the expiry column."""
    value = _calendar(text, authority)
    if value:
        return value
    match = re.fullmatch(r"(.+?)\s+(?:richiesta (?:di )?rinnovo|rinnovo in corso|in aggiornamento)",
                         text, re.I)
    return _calendar(match[1], authority) if match else None


def _continuation(table, layout, authority):
    """Corroborate the previous page's header with three distinct full rows."""
    from .successor_candidates import checked_cell
    width, name, fiscal, primary, expiry = layout
    seen = set()
    for raw in table[:10]:
        if len(raw) != width:
            return False
        cells = [_clean(x) for x in raw]
        if any(re.search(r"ragione sociale|denominazione|codice fiscale|data iscrizione", c, re.I) for c in cells):
            return False
        token = checked_cell(cells[fiscal])
        start = _calendar(cells[primary], authority)
        end = _expiry(cells[expiry], authority) if expiry is not None else start
        if not (token and start and end and end >= start and any(c.isalpha() for c in cells[name])):
            continue
        seen.add(token)
    return len(seen) >= 3


def _read(pages, cfg, *, by_header=False):
    from white_list_archive.semantic.fiscal_audit import valid_cf
    if not 0 < len(pages) <= MAX_PAGES:
        raise ValueError("Page bound")
    shapes = {} if by_header else {s[0]:s for s in LAYOUTS[cfg["source_key"]]}
    records, held = [], []
    counts = Counter(pages=len(pages))
    previous = None
    anchored = set()
    for page_no, page in enumerate(pages, 1):
        try:
            if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                raise ValueError("Page dimensions")
            from .successor_candidates import checked_cell
            tables = page.extract_tables()
            prior, previous = previous, None
            if not tables:
                anchored.clear()
            counts["tableless_pages"] += int(not tables)
            for table_no, table in enumerate(tables, 1):
                counts["tables"] += 1
                active = None
                if (prior and len(tables) == 1 and table and prior[:2] == (page.width, page.height)
                        and _continuation(table, prior[2], cfg["authority_key"])):
                    active = prior[2]
                    counts["corroborated_pages"] += 1
                if (not active and table and cfg["source_key"] == "crotone-listed"
                        and (page.width, page.height) in anchored):
                    # Repeated sector tables can restart within a page. Prove
                    # the six-column signature anew, never carry an identity.
                    shape = shapes[6]
                    if _continuation(table, shape, "crotone"):
                        active = shape
                        counts["corroborated_sector_tables"] += 1
                for row_no, raw in enumerate(table or [], 1):
                    counts["physical_rows"] += 1
                    counts["physical_cells"] += len(raw)
                    if counts["physical_rows"] > 12000 or counts["physical_cells"] > 120000:
                        raise ValueError("Grid bounds")
                    row = [_clean(x) for x in raw]
                    if not any(row):
                        counts["blank"] += 1
                        continue
                    layout = shapes.get(len(row))
                    loc = [page_no, table_no, row_no]
                    if by_header:
                        header = explicit_header(row, cfg["population_scope"])
                        if header:
                            active = header
                            counts["headers"] += 1
                            continue
                        layout = active if active and active[0] == len(row) else None
                        if any(re.search(r"codicefiscale|partitaiva|dataiscrizione|ragionesociale|denominazione",
                                         re.sub("[^a-z]", "", cell.casefold())) for cell in row):
                            layout = None
                    elif layout and _heading(row, layout):
                        anchored.add((page.width, page.height))
                        active = layout
                        counts["headers"] += 1
                        continue
                    if (not layout or active != layout or
                            any(re.search(r"\b(?:ragione sociale|codice fiscale|denominazione)\b",
                                          cell, re.I) for cell in row)):
                        # A changed or unrecognised header cannot carry forward.
                        active = None
                        if any(re.search(r"ragione sociale|codice fiscale|denominazione|partita iva",
                                         cell, re.I) for cell in row):
                            anchored.clear()
                        if (cfg["source_key"] == "crotone-listed" and layout
                                and (page.width, page.height) in anchored
                                and _continuation(table[row_no:row_no+10], layout, "crotone")
                                and not any(re.search(r"ragione sociale|codice fiscale|denominazione|partita iva",
                                                      cell, re.I) for cell in row)):
                            active = layout
                        held.append((loc, "unconfirmed_layout"))
                        continue
                    _, name, identifier, primary, expiry = layout
                    stamp = _calendar(row[primary], cfg["authority_key"])
                    end = _expiry(row[expiry], cfg["authority_key"]) if expiry is not None else None
                    # Retain literal evidence for one missing date only. No repair
                    # of malformed dates and no administrative interpretation.
                    partial = (expiry is not None and bool(checked_cell(row[identifier]))
                               and ((stamp and not row[expiry]) or (end and not row[primary])))
                    if (end and _calendar(row[expiry], cfg["authority_key"]) is None
                            and not checked_cell(row[identifier])):
                        held.append((loc, "calendar"))
                        continue
                    if not partial and (not stamp or (expiry is not None and (not end or end < stamp))):
                        held.append((loc, "calendar"))
                        continue
                    code = row[identifier]
                    token = code.removeprefix("*").strip() if cfg["authority_key"] == "catanzaro" else code
                    token = checked_cell(token) or token
                    if (not (re.fullmatch(r"[0-9]{11}", token) or (token.isascii() and valid_cf(token.upper())))
                            or not 1 <= len(row[name]) <= 500
                            or not any(c.isalpha() for c in row[name]) or "@" in row[name]):
                        held.append((loc, "identity"))
                        continue
                    # Keep only literal evidence in the protected store. Do not repair
                    # identities, group sector repetitions or decide a status or date.
                    record = _record(cfg, len(records)+1, name=row[name], identifier_raw=code,
                                     status="other_or_unknown", source_fields={
                                         "physical_position": loc, "column_count": len(row),
                                         "primary_date_raw": row[primary], "partial_calendar": bool(partial),
                                         "expiry_raw": row[expiry] if expiry is not None else ""})
                    record.update(parser_name=NAME, parser_version="3" if by_header else VERSION, identifiers=[])
                    records.append(record)
                if active and len(tables) == 1:
                    previous = (page.width, page.height, active)
        finally:
            page.close()
    if (not records or len(records) + len(held) + counts["headers"] + counts["blank"]
            != counts["physical_rows"]):
        raise ValueError("No verifiable private grid rows")
    flags = ["physical_candidates_only"]
    if by_header:
        flags.append("explicit_header_review")
    if held or counts["tableless_pages"]:
        flags.append("incomplete_physical_coverage")
    return ParsedBatch(records, dict(counts, held_positions=held, candidate_quality_flags=flags,
                                     publication_approved=False, edition_verified=False))


def parse(path: Path, cfg, *, by_header=False):
    eligible = eligible_header_review(cfg) if by_header else matches(cfg)
    if (not eligible or cfg.get("reference_date") != "" or path.suffix != ".pdf"
            or not 0 < path.stat().st_size <= MAX_BYTES):
        raise ValueError("Unsupported private PDF hypothesis")
    raw = path.read_bytes()
    if not raw.startswith(b"%PDF-") or sha256(raw).hexdigest() != cfg["sha256"]:
        raise ValueError("Original PDF differs from capture")
    with pdfplumber.open(path) as pdf:
        return _read(pdf.pages, cfg, by_header=by_header)
