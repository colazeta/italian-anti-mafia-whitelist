"""Finite Ragusa PDF heading check, with no row output or publication."""
from io import BytesIO
import json
import re

import pdfplumber

from white_list_archive.acquisition.dec03_landing_review import MAX_ATTACHMENT, _read
from white_list_archive.acquisition.ragusa_archive_preflight import (
    PINS, STATE_REVISION, _DATES, _SECTIONS, _explicit_dates, _role,
)

SCOPE = "ragusa_exact_eleven_pdf_headers_only"
_MAX_HEADER_PT = 240
_MAX_HEADER_CHARS = 2048
_EDITION_LINE = re.compile(
    r"^(?:aggiornat[oaie]\s+al|aggiornamento\s*(?:al|del|:)|"
    r"edizione\s*(?:del|:))\s*(" + _DATES.pattern + r")\s*[.)]?$"
)
_WHITE_LIST = re.compile(r"\bwhite\s*list\b")
_AUTHORITY = re.compile(r"\bprefettura\b.{0,110}\bragusa\b")


def inspect_header(text, section):
    lines = [" ".join(line.casefold().split()) for line in text.splitlines()]
    normal = " ".join(lines)
    if len(normal) > _MAX_HEADER_CHARS:
        return "header_text_out_of_bounds", None
    if not normal:
        return "no_extractable_header_text", None
    if not _AUTHORITY.search(normal) or not _WHITE_LIST.search(normal):
        return "missing_authority_or_title", None
    if section == "applicant":
        if not any(_role(line) == "applicant" for line in lines):
            return "section_or_role_not_attested", None
    elif set(_SECTIONS.findall(normal)) != {section} or any(_role(line) == "applicant" for line in lines):
        return "section_or_role_not_attested", None

    dates = set()
    for line in lines:
        if _EDITION_LINE.fullmatch(line) or (
            (_WHITE_LIST.match(line) or _SECTIONS.match(line))
            and re.search(_DATES.pattern + r"\s*[.)]?$", line)
        ):
            dates.update(_explicit_dates(line))
    if len(dates) > 1:
        return "conflicting_explicit_header_dates", None
    if not dates:
        return "no_explicit_header_edition_date", None
    return "explicit_header_edition_date_observed", next(iter(dates))


def scan_first_page(page, section):
    width, height = page.width, page.height
    if not 0 < width <= 5000 or not 0 < height <= 5000:
        return "invalid_page_dimensions", None
    tables = page.find_tables()
    tops = [getattr(table, "bbox", None) for table in tables]
    if not tops or any(not box or len(box) != 4 or not 0 < box[1] <= height for box in tops):
        return "no_verified_header_geometry", None
    # Crop strictly above the earliest table. No fallback to full-page text.
    top = min(min(box[1] for box in tops), _MAX_HEADER_PT)
    return inspect_header(page.crop((0, 0, width, top)).extract_text() or "", section)


def scan_pdf(raw, section):
    if not raw.startswith(b"%PDF-"):
        return "not_a_pdf", None
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= 150:
            return "page_count_out_of_bounds", None
        return scan_first_page(pdf.pages[0], section)


def labelled_dates(page, tables):
    """Independent signals only. Never assign an edition from this scan."""
    if not tables or any(not t.bbox or len(t.bbox) != 4
                         or not 0 < t.bbox[1] <= page.height for t in tables):
        return None
    top = min(_MAX_HEADER_PT, min(t.bbox[1] for t in tables))
    text = page.within_bbox((0, 0, page.width, top)).extract_text() or ""
    if len(text) > _MAX_HEADER_CHARS:
        return None
    dates = set()
    for line in text.splitlines():
        normal = " ".join(line.casefold().split())
        if _EDITION_LINE.fullmatch(normal):
            dates.update(_explicit_dates(normal))
    return dates


def geometry_profile(raw):
    """Count physical table row slots only, without extracting cell values."""
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Not a PDF")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= 150:
            raise ValueError("Page count out of bounds")
        pages_with_tables, table_count, slots = 0, 0, 0
        scanned = signals = 0
        observed = set()
        for page in pdf.pages:
            if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                raise ValueError("Page dimensions out of bounds")
            tables = page.find_tables()
            pages_with_tables += bool(tables)
            table_count += len(tables)
            slots += sum(len(table.rows) for table in tables)
            try:
                labels = labelled_dates(page, tables)
            except Exception:
                labels = None
            if labels is not None:
                scanned += 1
                signals += bool(labels)
                observed.update(labels)
            page.close()
        return {"state": "geometry_only", "pages": len(pdf.pages),
                "pages_with_tables": pages_with_tables, "tables": table_count,
                "physical_table_row_slots": slots,
                "header_pages_checked": scanned,
                "header_pages_unverified": len(pdf.pages) - scanned,
                "pages_with_labelled_dates": signals,
                "distinct_labelled_dates": len(observed)}


def audit(store, *, pins=PINS, scanner=scan_pdf):
    results = []
    for section, _, digest, size in pins:
        try:
            raw = _read(store, digest, size, MAX_ATTACHMENT)
        except Exception:
            findings = ("source_readback_failed", None)
        else:
            try:
                findings = scanner(raw, section)
            except Exception:
                findings = ("bounded_pdf_heading_scan_failed", None)
        code, observed_date = findings
        result = {"section": section, "attachment_sha256": digest,
                  "finding": code, "explicit_header_date": observed_date}
        if code != "source_readback_failed" and scanner is scan_pdf:
            try:
                result["geometry"] = geometry_profile(raw)
            except Exception:
                result["geometry"] = {"state": "unverified"}
        results.append(result)
    return {"scope": SCOPE, "robot_state_pin_origin": STATE_REVISION, "review_only": True,
            "originals_expected": len(pins), "results": results,
            "originals_with_explicit_date": sum(x["explicit_header_date"] is not None for x in results),
            "source_edition_approved": False, "completeness_approved": False,
            "privacy_approved": False, "public_release_eligible": False, "public_promotions": 0}


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    cfg = StoreConfig.from_env()
    print(json.dumps(audit(EvidenceStore(client_for(cfg), cfg)), sort_keys=True))


if __name__ == "__main__":
    main()
