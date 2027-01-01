"""Pinned Reggio Emilia applicant census. Not a production binding or release.

The November 2026 comprehensive applicant PDF is already a robot-state
candidate. This reader verifies those exact bytes, counts physical rows and
reports date/identifier coverage. It does not approve the source, split the
ordinary and reconstruction regimes, or publish observations.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
from hashlib import sha256
from io import BytesIO
import re

PARSER_VERSION = "1"
PARSER_NAME = "reggio_emilia_applicants_candidate"
SOURCE_KEY = "reggio-emilia-applicants-comprehensive"
LANDING = "https://prefettura.interno.gov.it/it/prefetture/reggio-emilia/white-list-elenco-imprese-richiedenti"
RESOURCE = "https://prefettura.interno.gov.it/sites/default/files/0/2026-11/elenco-completo.pdf"
SHA256 = "e2779f5876c3523e32be3b456a8e34391190aac5bfc296ac55d2ebafc1699eba"
BYTE_SIZE = 1407182
PAGES = 40
COLUMNS = 8
# Live read of the same public bytes on 1 January 2027. Robot-state
# 55c80f8a already holds this digest. These counts are not a publication.
EXPECTED = dict(headers=40, data_rows=871, blank_name=0, blank_identifier=0,
                blank_date=2, unparsed_date=2, parsed_date=867)

_DATE = re.compile(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{2}|\d{4})$")
_TITLE = "elenco ditte richiedenti iscrizione"


def _clean(value) -> str:
    return " ".join(str(value or "").replace("\n", " ").split())


def _is_header(cells: list[str]) -> bool:
    folded = " ".join(cells).casefold()
    return "denominazione" in folded and ("p.i" in folded or "c.f" in folded)


def _parse_date(raw: str) -> str:
    match = _DATE.fullmatch(raw.replace(" ", ""))
    if not match:
        return ""
    day, month, year = (int(part) for part in match.groups())
    if year < 100:
        year += 2000
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return ""


def verify_bytes(raw: bytes) -> None:
    if len(raw) != BYTE_SIZE or sha256(raw).hexdigest() != SHA256:
        raise ValueError("Reggio Emilia applicant input mismatch")


def census_tables(pages: list[list[list[str]]], *, title_ok: bool) -> dict:
    """Count a physical applicant grid. Never returns row values."""
    if not title_ok:
        raise ValueError("Reggio Emilia applicant title missing")
    if len(pages) != PAGES:
        raise ValueError("Reggio Emilia applicant page-count drift")
    headers = data = blank_name = blank_identifier = blank_date = unparsed = parsed = 0
    widths = Counter()
    for page_number, rows in enumerate(pages, 1):
        page_headers = 0
        for row in rows:
            cells = [_clean(cell) for cell in row]
            if not any(cells):
                continue
            widths[len(cells)] += 1
            if len(cells) != COLUMNS:
                raise ValueError(f"Reggio Emilia applicant column drift page={page_number}")
            if _is_header(cells):
                headers += 1
                page_headers += 1
                continue
            data += 1
            if not cells[1]:
                blank_name += 1
            if not cells[5]:
                blank_identifier += 1
            if not cells[6]:
                blank_date += 1
            elif _parse_date(cells[6]):
                parsed += 1
            else:
                unparsed += 1
        if page_headers != 1:
            raise ValueError(f"Reggio Emilia applicant header drift page={page_number}")
    report = dict(headers=headers, data_rows=data, blank_name=blank_name,
                  blank_identifier=blank_identifier, blank_date=blank_date,
                  unparsed_date=unparsed, parsed_date=parsed)
    if report != EXPECTED or set(widths) != {COLUMNS}:
        raise ValueError(f"Reggio Emilia applicant census drift: {report}")
    return dict(report, parser=PARSER_NAME, parser_version=PARSER_VERSION,
                pages=PAGES, publication_approved=False, regime_split=False)


def read_pdf(raw: bytes) -> dict:
    """Verify the pinned original and return the aggregate census only."""
    verify_bytes(raw)
    import pdfplumber

    pages = []
    title_ok = False
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if len(pdf.pages) != PAGES:
            raise ValueError("Reggio Emilia applicant page-count drift")
        first = (pdf.pages[0].extract_text() or "").casefold()
        title_ok = _TITLE in first
        for page in pdf.pages:
            tables = page.find_tables() or []
            if len(tables) != 1:
                raise ValueError("Reggio Emilia applicant table-count drift")
            pages.append(tables[0].extract() or [])
    return census_tables(pages, title_ok=title_ok)
