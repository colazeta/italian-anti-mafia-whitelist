"""Finite source and table-shape review for the 7 December Caserta originals."""
from collections import Counter
from io import BytesIO
import json
import re

import pdfplumber

from .dec03_landing_review import MAX_HTML, _date_label, _read, review_html

REVISION = "b78d66562504a2907a221a39eaf475c12e708799"
HOST = "https://prefettura.interno.gov.it"
LANDING = (HOST + "/it/prefetture/caserta/elenco-white-list",
           "ae6e8454f18736c9a33add9b1880682edcb0778e3c9757435db812f15ff9b52f", 81442)
ROOT = HOST + "/sites/default/files/30/2026-12/"
PINS = (
    ("listed", ROOT + "elenco-iscritti-07122026_white-list.pdf",
     "5708cafa028937b1dcba92131bc8944f6f54cfb38362c560bd257afdacb6e48b", 2595587, "2026-12-07"),
    ("applicant", ROOT + "elenco_imprese_richiedenti_iscrizione_white_list-al-07.12.2026.pdf",
     "e8357d86c91c57ad392d9dfaac51807b9894e3dec9118a3e4283df8f7dcd233b", 2575562, "2026-12-07"),
)
MAX_CASERTA_PDF = 2_600_000
_WIDTH = {"listed": 9, "applicant": 8}
_DATE_SHAPE = re.compile(r"(?<!\d)\d{1,2}(?:[./-]\d{1,2}[./-]|\s+[a-zà]+\s+)\d{4}(?!\d)")


def _collapse(value):
    return " ".join((value or "").casefold().split())


def header_evidence(header, population, target):
    text = _collapse(header)
    if len(text) > 2500:
        raise ValueError("Oversized heading")
    authority = bool(re.search(r"\bprefettura\b.{0,100}\bcaserta\b", text))
    applicant = bool(re.search(r"\brichiedent[ie]\b|\brichieste?\s+(?:di\s+)?iscrizion[ei]\b", text))
    listed = bool(re.search(r"\biscritt[ei]\b", text))
    role = (listed and not applicant) if population == "listed" else (applicant and not listed)
    dates = _DATE_SHAPE.findall(text)
    explicit = len(dates) == 1 and _date_label(text, target)
    return {
        "authority_and_population": authority and role,
        "explicit_candidate_date": authority and role and explicit,
        "other_or_conflicting_date": bool(dates) and not explicit,
    }


def table_profile(pages, population, target):
    width = _WIDTH[population]
    counts = Counter()
    seen = set()
    order_drift = False
    for page in pages:
        counts["pages"] += 1
        if counts["pages"] > 160 or not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("PDF geometry outside limits")
        tables = page.find_tables()
        if len(tables) > 32:
            raise ValueError("Table count outside limits")
        counts["pages_not_one_table"] += len(tables) != 1
        header_count = 0
        if tables and all(0 < table.bbox[1] <= page.height for table in tables):
            top = min(220, min(table.bbox[1] for table in tables))
            header = header_evidence(page.crop((0, 0, page.width, top)).extract_text(), population, target)
            counts["bounded_pages"] += 1
            counts.update({f"bounded_heading_{k}": int(value) for k, value in header.items()})
        for table in tables:
            for row in table.extract():
                cells = [_collapse(v) for v in row]
                counts["physical_rows"] += 1
                if counts["physical_rows"] > 12000:
                    raise ValueError("PDF row count outside limits")
                if not any(cells):
                    counts["blank_rows"] += 1
                elif len(cells) != width:
                    counts["irregular_width"] += 1
                elif re.fullmatch(r"[0-9]{1,6}", cells[0]) and cells[1]:
                    ordinal = int(cells[0])
                    counts["ordinal_shaped_rows"] += 1
                    order_drift |= ordinal != counts["ordinal_shaped_rows"]
                    counts["duplicate_ordinals"] += ordinal in seen
                    seen.add(ordinal)
                else:
                    joined = " ".join(cells)
                    if re.search(r"\b(?:denominazione|ragione sociale|impresa|ditta)\b", joined) and re.search(
                        r"\b(?:partita iva|codice fiscale|p\.?\s*iva|sede)\b", joined
                    ):
                        header_count += 1
                        counts["recognized_headers"] += 1
                    else:
                        counts["unclassified_rows"] += 1
        counts["pages_not_one_header"] += header_count != 1
    return {
        "counts": dict(counts),
        "ordinal_sequence_contiguous": bool(seen) and not order_drift,
        "logical_population_approved": False,
    }


def _scan(raw, population, target):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Expected PDF")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= 160:
            raise ValueError("Unexpected page count")
        return table_profile(pdf.pages, population, target)


def audit(store, *, landing=LANDING, pins=PINS, scan=_scan):
    if len(pins) != 2 or {p[0] for p in pins} != set(_WIDTH) or any(
        len({p[i] for p in pins}) != 2 for i in [1, 2]
    ):
        raise ValueError("Two distinct official attachment pins required")
    links = None
    try:
        page_url, page_digest, page_size = landing
        raw_html = _read(store, page_digest, page_size, MAX_HTML)
        links = review_html(raw_html, page_url, pins)
    except Exception:
        pass
    results = []
    for i, (population, _, digest, size, target) in enumerate(pins):
        item = {"population": population, "attachment_sha256": digest,
                "attachment_readback_verified": False}
        if links is not None:
            item.update(links[i])
        try:
            raw = _read(store, digest, size, MAX_CASERTA_PDF)
            item["attachment_readback_verified"] = True
            profile = scan(raw, population, target)
            item["physical_profile"] = profile
            count = profile["counts"]
            if (item.get("matched_exact_attachment_anchors") == 1 and
                item.get("conflicting_population_labels") == 0 and
                not count.get("bounded_heading_other_or_conflicting_date") and (
                    count.get("bounded_heading_explicit_candidate_date", 0) > 0 or
                    (item.get("population_label_matches") == 1 and item.get("explicit_candidate_date_label_matches") == 1)
                )):
                item["candidate_edition_source_evidence"] = target
        except Exception as exc:
            item["error_type"] = type(exc).__name__
        results.append(item)
    return {
        "scope": "caserta_december_07_exact_two_pdfs_source_only", "robot_revision": REVISION,
        "official_landing_sha256": landing[1], "official_landing_verified": links is not None,
        "review_only": True, "population_complete": False, "source_edition_approved": False,
        "privacy_approved": False, "public_release_eligible": False, "public_promotions": 0,
        "postgresql_writes": 0, "results": results,
    }


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    report = audit(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return int(not report["official_landing_verified"] or
               any("physical_profile" not in row for row in report["results"]))


if __name__ == "__main__":
    raise SystemExit(main())
