"""Second reading of unbound ordinary XLSX candidates. No publication parser."""
from datetime import date
from hashlib import sha256
from zipfile import ZipFile
import re

from .multi_prefecture_tables import ParsedBatch, _clean, _record
from .candidate_pdf_tables import explicit_header, eligible_header_review, _calendar
from white_list_archive.semantic.fiscal_audit import valid_cf
from .successor_candidates import valid_number, checked_cell

NAME = "private_sheet_header_candidate"


def _literal_token(value):
    """Keep the original cell separately. Never infer padding or join fragments."""
    if type(value) is int:
        return str(value) if valid_number(str(value)) else ""
    if not isinstance(value, str):
        return ""
    text = _clean(value).upper()
    match = re.fullmatch(
        r"(?:C\.?\s*F\.?|CODICE FISCALE|P\.?\s*I\.?\s*(?:VA)?|PARTITA IVA)"
        r"\s*[:=-]?\s*([0-9]{11}|[A-Z0-9]{16})", text)
    if match:
        token = match[1]
        return token if valid_number(token) or valid_cf(token) else ""
    return checked_cell(text) or text


def stamp(value, authority):
    if isinstance(value, date):
        return date(value.year, value.month, value.day)
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return _calendar(_clean(value), authority) if isinstance(value, str) else None


def _single_application_table(sheet):
    """Prove one five-field layout before carrying it across breaks."""
    match = None
    for index, row in enumerate(sheet.iter_rows(), 1):
        labels = [_clean(c.value) if c.data_type == "s" else "" for c in row]
        heading = explicit_header(labels, "applicant")
        if heading:
            if any(c.data_type in ("f", "e") for c in row):
                return None
            if match is not None:
                return None
            offices = [i for i, v in enumerate(labels) if re.fullmatch(r"sede(?: legale)?", v, re.I)]
            activities = [i for i, v in enumerate(labels) if re.match(r"^(attivit|settore)", v, re.I)]
            if len(offices) != 1 or len(activities) != 1:
                return None
            match = (index, activities[0], offices[0])
        elif match and any(re.match(r"^(ragione sociale|denominazione|data (?:di )?iscrizione|"
                                    r"data (?:di )?presentazione|sede legale$|codice fiscale$)", v, re.I)
                           for v in labels):
            return None
    return match


def parse(path, cfg):
    from openpyxl import load_workbook
    if (path.suffix != ".xlsx" or not eligible_header_review(cfg) or cfg["reference_date"]
            or not 0 < path.stat().st_size <= 5000000
            or sha256(path.read_bytes()).hexdigest() != cfg["sha256"]):
        raise ValueError("Unverified sheet input")
    with ZipFile(path) as archive:
        members = archive.infolist()
        if len(members) > 500 or sum(m.file_size for m in members) > 40000000:
            raise ValueError("Workbook bound")
    book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    rows, held = [], []
    visited = 0
    try:
        if not 1 <= len(book.worksheets) <= 24:
            raise ValueError("Sheet count")
        for sheet_no, sheet in enumerate(book.worksheets, 1):
            if (sheet.sheet_state != "visible" or not sheet.max_column
                    or sheet.max_column > 24 or not sheet.max_row or sheet.max_row > 12000):
                raise ValueError("Unverified sheet dimensions")
            single = (_single_application_table(sheet)
                      if cfg["population_scope"] == "applicant"
                      and sheet.max_row * sheet.max_column <= 150000 - visited else None)
            active = None
            after_break = False
            for index, cells in enumerate(sheet.iter_rows(), 1):
                visited += len(cells)
                if visited > 150000:
                    raise ValueError("Sheet cell bound")
                loc = [sheet_no, index]
                values = [c.value for c in cells]
                if not any(v is not None for v in values):
                    after_break = True
                    if not single:
                        active = None
                    continue
                if any(c.data_type in ("f", "e") for c in cells):
                    after_break = True
                    if not single:
                        active = None
                    held.append((loc, "formula_or_error"))
                    continue
                labels = [_clean(v) if isinstance(v, str) else "" for v in values]
                header = explicit_header(labels, cfg["population_scope"])
                if header:
                    active = header
                    after_break = False
                    continue
                if active and single and after_break and not _clean(values[single[1]]):
                    held.append((loc, "missing_activity"))
                    continue
                if active:
                    _, name, fiscal, primary, expiry = active
                    token = _literal_token(values[fiscal])
                if not active or any(
                    re.search("ragione sociale|denominazione|codice fiscale|partita iva", v, re.I)
                    and not (i == fiscal and token and token != v.upper())
                    for i, v in enumerate(labels)
                ):
                    active = None
                    held.append((loc, "header"))
                    continue
                start = stamp(values[primary], cfg["authority_key"])
                end = stamp(values[expiry], cfg["authority_key"]) if expiry is not None else None
                undated = (single is not None and expiry is None and values[primary] in (None, "")
                           and bool(labels[single[2]]) and bool(_clean(values[single[1]]))
                           and bool(checked_cell(token)))
                if ((not start and not undated) or (expiry is not None and (not end or end < start))
                        or not (re.fullmatch("[0-9]{11}", token) or (token.isascii() and valid_cf(token)))
                        or not 1 <= len(labels[name]) <= 500 or "@" in labels[name]
                        or not any(c.isalpha() for c in labels[name])):
                    reason = "date" if not start else "fields"
                    held.append((loc, reason))
                    continue
                row = _record(cfg, len(rows)+1, name=labels[name], identifier_raw=_clean(str(values[fiscal])),
                              status="other_or_unknown", source_fields={
                                  "physical_position": loc, "primary_date_raw": "" if undated else str(values[primary]),
                                  "missing_application_date": undated,
                                  "expiry_raw": str(values[expiry]) if expiry is not None else ""})
                row.update(parser_name=NAME, parser_version="4", identifiers=[])
                rows.append(row)
    finally:
        book.close()
    if not rows:
        raise ValueError("No verifiable sheet observations")
    flags = ["physical_candidates_only", "explicit_sheet_review"]
    if held:
        flags.append("incomplete_physical_coverage")
    return ParsedBatch(rows, dict(held_positions=held, candidate_quality_flags=flags,
                                  publication_approved=False, edition_verified=False))
