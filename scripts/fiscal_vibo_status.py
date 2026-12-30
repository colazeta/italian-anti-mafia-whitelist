"""Vibo, 14 December 2026. Private corroboration only, no new observations."""
from collections import Counter, defaultdict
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


def _outcome(row, counts, index):
    """One primary cause per selected request. Ambiguity precedes cell differences."""
    code = row[3]
    left, right = (c[code] for c in counts)
    if max(left, right) > 1:
        return "repeated"
    if left != right:
        return "reader_difference"
    if not left:
        return "no_exact_code"
    if len(index[code]) != 1:
        return "reader_difference"
    first, second = index[code][0]
    if first != second:
        return "reader_difference"
    if len(first) == 11 and any(first[6:8]):
        return "listing_fields"
    if first[:6] != row[:6]:
        return "request_fields"
    if first[-3] != row[-3]:
        return "wording"
    if any(first[-2:]) or any(row[-2:]):
        return "additional_fields"
    return "agreed"


def _compare(applications, combined):
    selected = []
    review = vibo._applicant_review(applications, HEADER, date(2026, 12, 14), fiscal=selected)
    _require(review.get("candidate_keys") == len(selected) == 218)
    # Count every occurrence independently, including disputed and merged rows.
    bodies = [pair for page in combined for pair in page[1:]]
    counts = [Counter("".join((pair[i][3] or "").split()) for pair in bodies) for i in (0, 1)]
    index = defaultdict(list)
    for first, second in bodies:
        for code in {"".join((r[3] or "").split()) for r in (first, second)}:
            if code:
                index[code].append((first, second))
    keys = set(selected)
    outcomes = Counter()
    for page in applications:
        for row, peer in page[1:]:
            if row != peer or ("".join(row[0].split()), row[3]) not in keys:
                continue
            outcomes[_outcome(row, counts, index)] += 1
    _require(outcomes.total() == len(keys) == 218)
    matched = outcomes.pop("agreed", 0)
    # Suppress small groups and their complements.
    result = dict(scope=218, publications=0, agreement_complete=matched == 218)
    if matched in (0, 218) or 10 <= matched <= 208:
        result.update(agreed=matched, held=218 - matched)
        if outcomes and min(outcomes.values()) >= 10:
            result["held_by_reason"] = dict(sorted(outcomes.items()))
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
