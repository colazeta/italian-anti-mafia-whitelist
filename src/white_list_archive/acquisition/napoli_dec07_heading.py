"""Private first-page edition check for the exact Napoli pair, never row extraction."""
from io import BytesIO
import json
import re

import pdfplumber

from .dec03_landing_review import _date_label, _population_label, _read
from .napoli_dec07_source import DAY, MAX_NAPOLI_BYTES, REVISION, SOURCES

# A simple local geometry guard. Applicant September had 215 pages, but
# only the first page of either exact December document is inspected.
MAX_PAGES = 260
MAX_HEADER_CHARS = 2200
MAX_HEADER_HEIGHT = 180
DATES = re.compile(
    r"(?<!\d)\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*(?:\d{4}|\d{2})(?!\d)"
    r"|(?<!\d)\d{1,2}\s+(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|"
    r"settembre|ottobre|novembre|dicembre)\s+\d{4}(?!\d)"
)


def heading_evidence(text, population):
    text = " ".join((text or "").casefold().split())
    if not text or len(text) > MAX_HEADER_CHARS:
        return {"role_and_authority_in_title": False, "date_tokens_in_title": 0,
                "explicit_edition_heading": False}
    same_role = _population_label(text) == population
    authority = (
        bool(re.search(r"\bnapoli\b", text))
        and bool(re.search(r"\bprefettura\b|\bwhite\s+list\s+(?:di\s+)?napoli\b", text))
    )
    count = len(DATES.findall(text))
    ordered_title = re.fullmatch(
        r"(?:prefettura\s+di\s+napoli\s+)?elenco\s+(?:ditte|imprese)\s+"
        r"(?:iscritt[ei]|richiedent[ie](?:\s+(?:l['’]\s*)?iscrizion[ei])?)\s+"
        r"(?:alla\s+|in\s+)?white list\s+(?:di\s+)?napoli\s+(?:del\s+)?"
        r"(?:0?7 dicembre 2026|0?7[./-]12[./-]2026)", text
    )
    return {"role_and_authority_in_title": same_role and authority,
            "date_tokens_in_title": count,
            "explicit_edition_heading": same_role and authority and count == 1
            and (ordered_title is not None or (
                bool(re.search(r"\b(?:aggiornat[oaie]\s+al|aggiornamento\s*(?:al|del|:)|"
                               r"edizione\s*(?:del|:)|iscritt[ei]\s+al|"
                               r"richiedent[ie]\s+al)\s+\d", text)) and _date_label(text, DAY)
            ))}


def inspect_heading(raw, population, *, matcher=heading_evidence):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Not a PDF")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= MAX_PAGES:
            raise ValueError("Page count outside bounds")
        page = pdf.pages[0]
        if not (0 < page.width <= 3000 and 0 < page.height <= 3000):
            raise ValueError("Page geometry outside bounds")
        tables = page.find_tables()
        if not tables or len(tables) > 16:
            return {"safe_heading_crop_available": False}
        top = min(MAX_HEADER_HEIGHT, min(table.bbox[1] for table in tables))
        if not 0 < top <= page.height:
            return {"safe_heading_crop_available": False}
        text = page.crop((0, 0, page.width, top)).extract_text()
        return {"safe_heading_crop_available": True, **matcher(text, population)}


def audit(store, sources=SOURCES, inspect=inspect_heading):
    rows = []
    for _, pin in sources:
        population, _, digest, size, _ = pin
        row = {"population": population, "attachment_sha256": digest,
               "attachment_readback_verified": False, "explicit_edition_heading": False}
        try:
            raw = _read(store, digest, size, MAX_NAPOLI_BYTES)
            row["attachment_readback_verified"] = raw.startswith(b"%PDF-")
            row.update(inspect(raw, population))
        except Exception:
            row["inspection_failed"] = True
        rows.append(row)
    return {"scope": "napoli_december_07_two_exact_pdf_headings_source_only",
            "robot_revision": REVISION, "results": rows, "source_edition_approved": False,
            "population_complete": False, "public_release_eligible": False,
            "public_promotions": 0, "postgresql_writes": 0}


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    report = audit(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return int(not all(row["attachment_readback_verified"] and not row.get("inspection_failed")
                       for row in report["results"]))


if __name__ == "__main__":
    raise SystemExit(main())
