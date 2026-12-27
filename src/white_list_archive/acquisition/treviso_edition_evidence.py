"""Finite diagnosis of Treviso date wording before rendering any source data.

The scope uses the same pinned archives as the positive-evidence gate, but
answers a different question: whether a date is absent, unlabelled, short,
long, or associated with an administrative action instead of an edition.
No source text, rows or unrelated dates may leave the check.
"""
from io import BytesIO
import json
import re

import pdfplumber

from .dec03_landing_review import MAX_ATTACHMENT, _read
from .treviso_archive_preflight import PINS, REVISION

_MONTHS = (
    "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
)
_DATE = re.compile(
    r"(?<!\d)(?P<day>\d{1,2})(?:\s*[/.-]\s*(?P<month_number>\d{1,2})\s*[/.-]\s*|"
    r"\s+(?P<month_word>" + "|".join(_MONTHS) + r")\s+)"
    r"(?P<year>\d{4}|\d{2})(?!\d)"
)
_EDITION = re.compile(
    r"(?:\baggiornat[oaie]\s+al|\baggiornamento\s*(?:al|del|:)|"
    r"\bedizione\s*(?:del|:)|\bsituazione\s*(?:al|alla data del))\s*:?\s*$"
)
_ADMIN = re.compile(
    r"\b(?:protocoll[oa]|decret[oa]|presentazion[ei]|scadenz[ae]|provvediment[oi]|"
    r"istanz[ae]|rilascio|rinnovo|pubblicazion[ei])\b"
)


def classify_header(text, expected):
    counts = {
        "expected_long_edition_wording": 0,
        "expected_short_edition_wording": 0,
        "expected_unlabelled": 0,
        "expected_administrative_or_publication": 0,
        "other_edition_wording": 0,
        "other_unlabelled_or_administrative": 0,
        "unparsed_date_shapes": 0,
    }
    text = text.casefold()
    if len(text) > 2048:
        return {"finding": "header_too_large"}
    if not text.strip():
        return {"finding": "header_empty"}
    expected_year, expected_month, expected_day = map(int, expected.split("-"))
    previous_line = ""
    for line in text.splitlines():
        stripped = " ".join(line.split())
        for marker in _DATE.finditer(stripped):
            day = int(marker["day"])
            month = int(marker["month_number"]) if marker["month_number"] else _MONTHS.index(marker["month_word"]) + 1
            if not (1 <= day <= 31 and 1 <= month <= 12):
                counts["unparsed_date_shapes"] += 1
                continue
            year = marker["year"]
            is_long = len(year) == 4
            matches = (day == expected_day and month == expected_month and
                       int(year) == (expected_year if is_long else expected_year % 100))
            # Only link the immediately preceding dedicated marker if the date
            # occupies an otherwise empty statement. Do not retain source text.
            left = stripped[:marker.start()].strip()
            trailing = stripped[marker.end():].strip(" .:-")
            previous_marker = _EDITION.fullmatch(previous_line)
            context = left if left or trailing or not previous_marker else previous_line
            administrative = bool(_ADMIN.search(context))
            edition = not administrative and bool(_EDITION.search(context))
            if not matches:
                key = "other_edition_wording" if edition else "other_unlabelled_or_administrative"
            elif edition:
                key = "expected_long_edition_wording" if is_long else "expected_short_edition_wording"
            elif administrative:
                key = "expected_administrative_or_publication"
            else:
                key = "expected_unlabelled"
            counts[key] += 1
        previous_line = stripped
    return {"finding": "date_context_checked", **counts}


def classify_page(page, expected):
    if not 0 < page.width <= 5000 or not 0 < page.height <= 5000:
        return {"finding": "page_geometry_invalid"}
    boxes = [table.bbox for table in page.find_tables()]
    if not boxes or any(not 0 < box[1] <= page.height for box in boxes):
        return {"finding": "no_verified_header_geometry"}
    top = min(240, min(box[1] for box in boxes))
    return classify_header(page.crop((0, 0, page.width, top)).extract_text() or "", expected)


def inspect_pdf(raw, expected):
    if not raw.startswith(b"%PDF-"):
        return {"finding": "not_pdf"}
    with pdfplumber.open(BytesIO(raw)) as pdf:
        pages = len(pdf.pages)
        if not 0 < pages <= 150:
            return {"finding": "page_count_outside_bound"}
        edge = {"first": classify_page(pdf.pages[0], expected)}
        if pages > 1:
            edge["last"] = classify_page(pdf.pages[-1], expected)
        return {"pages": pages, "header_positions": edge}


def audit(store, *, pins=PINS, scanner=inspect_pdf):
    results = []
    for population, _url, digest, size, expected in pins:
        try:
            raw = _read(store, digest, size, MAX_ATTACHMENT)
        except Exception:
            findings = {"finding": "source_readback_failed"}
        else:
            try:
                findings = scanner(raw, expected)
            except Exception:
                findings = {"finding": "bounded_date_context_check_failed"}
        results.append({"population": population, "attachment_sha256": digest, **findings})
    return {"scope": "treviso_exact_header_date_context_source_only", "robot_state_pin_origin": REVISION,
            "review_only": True, "source_edition_approved": False,
            "population_complete": False, "postgresql_writes": 0, "public_promotions": 0,
            "results": results}


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    cfg = StoreConfig.from_env()
    print(json.dumps(audit(EvidenceStore(client_for(cfg), cfg)), sort_keys=True))


if __name__ == "__main__":
    main()
