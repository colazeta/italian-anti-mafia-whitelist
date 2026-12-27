"""Finite official edition evidence for the 7 December Catanzaro pair."""
from io import BytesIO
import json

import pdfplumber

from .caserta_current_preflight import _DATE_SHAPE, _collapse
from .dec03_landing_review import HOST, MAX_HTML, _date_label, _population_label, _read, review_html

REVISION = "b78d66562504a2907a221a39eaf475c12e708799"
DAY = "2026-12-07"
LANDING = (HOST + "/it/prefetture/catanzaro/provvedimenti-whitelist-elenchi",
           "60cf212b11e4a661ef04a45a0d24500e85bab530f4e8b56a893cd32478444471", 85542)
ROOT = HOST + "/sites/default/files/0/2026-12/"
PINS = (
    ("listed", ROOT + "elencoditteiscritteinwhitelistal07122026.pdf",
     "9203ce6f6ec09e05db3c9146b1379c9b74b6e6d423bc129e079cdcf13e989017", 632251, DAY),
    ("applicant", ROOT + "elencoditterichiedentiiscrizioneinwhitelistal07122026.pdf",
     "bd66e52609ce5455f64acb4b958d6792029eae51a31d0cd85a92c15cf631403f", 329231, DAY),
)


def heading_attests(text, population):
    normalized = _collapse(text)
    return (len(normalized) <= 2500 and "prefettura" in normalized and "catanzaro" in normalized
            and _population_label(normalized) == population
            and len(_DATE_SHAPE.findall(normalized)) == 1 and _date_label(normalized, DAY))


def pdf_heading(raw, population):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Not a PDF")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= 100:
            raise ValueError("Page count outside bounds")
        page = pdf.pages[0]
        if not (0 < page.width <= 3000 and 0 < page.height <= 3000):
            raise ValueError("Page geometry outside bounds")
        tables = page.find_tables()
        if not tables or len(tables) > 16:
            return False
        top = min(170, min(table.bbox[1] for table in tables))
        return 0 < top <= page.height and heading_attests(
            page.crop((0, 0, page.width, top)).extract_text(), population
        )


def audit(store, *, landing=LANDING, pins=PINS, inspect=pdf_heading):
    try:
        labels = review_html(_read(store, landing[1], landing[2], MAX_HTML), landing[0], pins)
    except Exception:
        labels = None
    results = []
    for index, (population, _, digest, size, _) in enumerate(pins):
        record = {"population": population, "attachment_sha256": digest,
                  "attachment_readback_verified": False}
        if labels is not None:
            record.update(labels[index])
        try:
            raw = _read(store, digest, size, 640_000)
            record["attachment_readback_verified"] = raw.startswith(b"%PDF-")
            record["explicit_first_page_heading"] = bool(inspect(raw, population))
        except Exception as exc:
            record["error_type"] = type(exc).__name__
        record["explicit_edition_evidence"] = (
            record["attachment_readback_verified"] and "error_type" not in record
            and record.get("matched_exact_attachment_anchors") == 1
            and record.get("conflicting_population_labels") == 0
            and (record.get("explicit_candidate_date_label_matches") == 1
                 or record.get("explicit_first_page_heading", False))
        )
        results.append(record)
    return {"scope": "catanzaro_december_07_exact_two_editions_source_only",
            "robot_revision": REVISION, "landing_sha256": landing[1],
            "official_landing_verified": labels is not None, "results": results,
            "source_edition_approved": False, "population_complete": False,
            "privacy_approved": False, "public_release_eligible": False,
            "public_promotions": 0, "postgresql_writes": 0}


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    report = audit(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return int(not report["official_landing_verified"] or
               not all(row["attachment_readback_verified"] and "error_type" not in row
                       for row in report["results"]))


if __name__ == "__main__":
    raise SystemExit(main())
