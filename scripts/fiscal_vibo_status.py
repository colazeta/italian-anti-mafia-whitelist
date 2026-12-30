"""Vibo, 14 December 2026. Private corroboration only, no new observations."""
from collections import Counter
from contextlib import closing
from datetime import date
from io import BytesIO

import pdfplumber
import pypdfium2 as pdfium

import vibo_successor_review as vibo
from fiscal_access_dossier import _original, _require

COMBINED = "combined_check_only"
HEADER = ["ragione sociale", "sede legale", "sede secondaria", "cfis-piva",
          "sezione", "data richiesta", "stato", "nun trib", "data provv"]
WIDE = HEADER[:6] + ["data iscrizione", "data scadenza"] + HEADER[6:]


def _pages(raw, role):
    profile = vibo.document_profile(raw, role)
    _require(profile["population_heading_agreement"] is True
             and profile["explicit_update_date_clue"] == "2026-12-14")
    pages = []
    total = 0
    header = None
    with pdfplumber.open(BytesIO(raw)) as doc, closing(pdfium.PdfDocument(raw)) as peer:
        for i, page in enumerate(doc.pages):
            table, = page.find_tables()
            rows = table.extract()
            total += len(rows)
            _require(rows and total <= 20000)
            if header is None:
                header = list(map(vibo.normal, rows[0]))
                _require(header == HEADER or (role == COMBINED and header == WIDE))
            with closing(peer[i]) as rendered, closing(rendered.get_textpage()) as text:
                pairs = vibo._applicant_cells(page, rendered, text, table, rows, width_cols=len(header))
            _require(pairs and pairs[0] == (header, header))
            pages.append(pairs)
    return pages


def _compare(applications, combined):
    selected = []
    review = vibo._applicant_review(applications, HEADER, date(2026, 12, 14), fiscal=selected)
    _require(review.get("candidate_keys") == len(selected) == 218)
    # Count every occurrence independently, including disputed and merged rows.
    bodies = [pair for page in combined for pair in page[1:]]
    counts = [Counter("".join((pair[i][3] or "").split()) for pair in bodies) for i in (0, 1)]
    candidates = {}
    for first, second in bodies:
        if first != second or not first[3] or any(c[first[3]] != 1 for c in counts):
            continue
        if len(first) == 11 and any(first[6:8]):
            continue
        candidates[first[3]] = first[:6] + first[-3:]
    keys = set(selected)
    matched = 0
    for page in applications:
        for row, peer in page[1:]:
            if row != peer or ("".join(row[0].split()), row[3]) not in keys:
                continue
            if row == candidates.get(row[3]) and not any(row[-2:]):
                matched += 1
    # Suppress small groups and their complements.
    result = dict(scope=218, publications=0, agreement_complete=matched == 218)
    if matched in (0, 218) or 10 <= matched <= 208:
        result.update(agreed=matched, held=218 - matched)
    return result


def retain(store, path, current, supplement):
    """Read only the four pinned archive objects. Return aggregate diagnostics."""
    pages = {}
    for role in ("applicant", COMBINED):
        landing, original = vibo.PINS[role]
        html, raw = [_original(store, dict(sha256=digest, byte_size=size))
                     for _, digest, size in (landing, original)]
        links = vibo.landing_clues(html, vibo.HOST + landing[0], vibo.HOST + original[0], role)
        _require(links["role_association"] is True)
        pages[role] = _pages(raw, role)
    return _compare(pages["applicant"], pages[COMBINED])
