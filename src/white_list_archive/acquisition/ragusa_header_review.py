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


def bounded_internal_dates(page, tables, section):
    """Independent clues from whole labels; never scan row dates as editions."""
    if not tables:
        value = page.extract_text() or ""
        if len(value) > _MAX_HEADER_CHARS:
            return set(), False
        finding, date = inspect_header(value, section)
        # Entire tableless page must be institutional text, not a row.
        lines = [" ".join(x.casefold().split()) for x in value.splitlines() if x.strip()]
        allowed = all(_EDITION_LINE.fullmatch(x) or
                      re.fullmatch(r"prefettura(?:\s+di)?\s+ragusa", x) or
                      re.fullmatch(r"white\s*list", x) or
                      re.fullmatch(r"sezione\s+(?:viii|vii|iii|vi|iv|ix|ii|v|x|i)", x) or
                      re.fullmatch(r"elenco (?:delle )?imprese (?:iscritte|richiedenti)", x) or
                      re.fullmatch(r"(?:pag(?:ina)?\.?\s*)?\d+(?:\s*(?:/|di)\s*\d+)?", x)
                      for x in lines)
        return ({date} if allowed and date else set()), bool(allowed and lines)
    dates = set()
    for table in tables:
        # Only the very first physical row, and only a whole, singleton
        # edition label. Never scan data rows or assume a document date.
        rows = table.extract() or []
        if rows:
            nonempty = [" ".join(str(x).casefold().split()) for x in rows[0] if x and str(x).strip()]
            if len(nonempty) == 1 and _EDITION_LINE.fullmatch(nonempty[0]):
                dates.update(_explicit_dates(nonempty[0]))
    return dates, True


def geometry_profile(raw, section=None):
    """Count physical table row slots only, without extracting cell values."""
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Not a PDF")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= 150:
            raise ValueError("Page count out of bounds")
        pages_with_tables, table_count, slots = 0, 0, 0
        scanned = signals = 0
        internal_signals = tableless_reviewed = 0
        internal_observed = set()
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
            if section is not None:
                internal, reviewed = bounded_internal_dates(page, tables, section)
                internal_signals += bool(internal)
                internal_observed.update(internal)
                tableless_reviewed += bool(not tables and reviewed)
            page.close()
        result = {"state": "geometry_only", "pages": len(pdf.pages),
                "pages_with_tables": pages_with_tables, "tables": table_count,
                "physical_table_row_slots": slots,
                "header_pages_checked": scanned,
                "header_pages_unverified": len(pdf.pages) - scanned,
                "pages_with_labelled_dates": signals,
                "distinct_labelled_dates": len(observed)}
        if section is not None:
            result.update(internal_label_pages=internal_signals,
                          distinct_internal_label_dates=len(internal_observed),
                          tableless_closed_label_pages=tableless_reviewed)
        return result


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
                result["geometry"] = geometry_profile(raw, section)
            except Exception:
                result["geometry"] = {"state": "unverified"}
        results.append(result)
    report = {"scope": SCOPE, "robot_state_pin_origin": STATE_REVISION, "review_only": True,
            "originals_expected": len(pins), "results": results,
            "originals_with_explicit_date": sum(x["explicit_header_date"] is not None for x in results),
            "source_edition_approved": False, "completeness_approved": False,
            "privacy_approved": False, "public_release_eligible": False, "public_promotions": 0}

    if pins == PINS and scanner is scan_pdf:
        from white_list_archive.acquisition.partial_reconciliation import document_only
        try:
            report["partial_reconciliation"] = document_only(
                results, [(section, digest) for section, _, digest, _ in PINS])
        except ValueError:
            report["partial_reconciliation"] = {"aggregate": "hold", "distribution": False}
    return report


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    cfg = StoreConfig.from_env()
    print(json.dumps(audit(EvidenceStore(client_for(cfg), cfg)), sort_keys=True))


if __name__ == "__main__":
    main()
