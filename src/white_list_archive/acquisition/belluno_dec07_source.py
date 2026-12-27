"""Read-only edition evidence on the distinct Belluno December capture."""
from io import BytesIO
import json
import re

import pdfplumber

from .belluno_archive_preflight import FILE_LABEL
from .caserta_current_preflight import _DATE_SHAPE, _collapse
from .dec03_landing_review import HOST, MAX_HTML, _Anchors, _population_label, _read

REVISION = "b78d66562504a2907a221a39eaf475c12e708799"
LANDING = (HOST + "/it/prefetture/belluno/evidenza/white-list",
           "1d76d7f290ccaaff87727758f535a193fe577cf157407b942c170ad22d5fcc3d", 109567)
URL = HOST + "/sites/default/files/29/2026-12/white_list_07_12_2026.pdf"
PIN = ("0fc1866e9c5c630dbc4189f49c89d0fe69a6a8a25aa27ad1d029b42eb4d20652", 70640)
EDITION = re.compile(
    r"\b(?:aggiornat[oaie]\s+al|aggiornamento\s*(?:al|del|:)|"
    r"(?:elenco|white\s*list)\s+(?:al|del)|edizione\s*(?:del|:))\s*"
    r"(?<!\d)(?:0?7\s*[/.-]\s*12\s*[/.-]\s*2026|0?7\s+dicembre\s+2026)(?!\d)"
)


def edition_line(text):
    label = _collapse(text)
    return (len(label) <= 1500 and not FILE_LABEL.search(label)
            and len(_DATE_SHAPE.findall(label)) == 1 and bool(EDITION.search(label)))


def landing_profile(raw):
    parser = _Anchors(LANDING[0], [URL])
    parser.feed(raw.decode("utf-8", errors="strict"))
    parser.close()
    if parser.current is not None:
        raise ValueError("Unclosed target anchor")
    labels = parser.labels[URL]
    roles = [_population_label(label) for label in labels]
    return {"exact_anchors": len(labels), "combined_role_labels": roles.count("ambiguous_combined"),
            "conflicting_single_role_labels": sum(role in {"listed", "applicant"} for role in roles),
            "explicit_combined_edition_labels": sum(
                role == "ambiguous_combined" and edition_line(label) for label, role in zip(labels, roles)
            )}


def profile_pages(pages):
    if not 1 <= len(pages) <= 100:
        raise ValueError("Page count outside bounds")
    result = {"table_free_pages": 0, "table_free_explicit_edition_pages": 0,
              "pre_table_header_pages": 0, "pre_table_explicit_edition_pages": 0}
    for page in pages:
        if not (0 < page.width <= 3000 and 0 < page.height <= 3000):
            raise ValueError("Page geometry outside bounds")
        tables = page.find_tables()
        if len(tables) > 16:
            raise ValueError("Table count outside bounds")
        if not tables:
            text = page.extract_text() or ""
            category = "table_free"
        else:
            top = min(170, min(table.bbox[1] for table in tables))
            if not 0 < top <= page.height:
                page.close()
                continue
            text = page.crop((0, 0, page.width, top)).extract_text() or ""
            category = "pre_table"
        if len(text) > 16_000:
            raise ValueError("Document heading outside bounds")
        result["table_free_pages" if category == "table_free" else "pre_table_header_pages"] += 1
        result[f"{category}_explicit_edition_pages"] += any(map(edition_line, text.splitlines()))
        page.close()
    return result


def pdf_profile(raw):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Unexpected content type")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return profile_pages(pdf.pages)


def audit(store, *, inspect=pdf_profile):
    report = {"scope": "belluno_dec07_exact_combined_source_only", "robot_revision": REVISION,
              "landing_sha_verified": False, "pdf_sha_verified": False,
              "explicit_edition_evidence": False, "source_edition_approved": False,
              "population_complete": False, "privacy_approved": False, "publication_eligible": False,
              "source_writes": 0, "rows_released": 0}
    try:
        report.update(landing_profile(_read(store, LANDING[1], LANDING[2], MAX_HTML)))
        report["landing_sha_verified"] = True
    except Exception:
        report["landing_unavailable"] = True
    try:
        raw = _read(store, *PIN, 150_000)
        report["heading_profile"] = inspect(raw)
        report["pdf_sha_verified"] = True
    except Exception:
        report["pdf_unavailable"] = True
    profile = report.get("heading_profile", {})
    report["explicit_edition_evidence"] = (
        report.get("exact_anchors") == 1 and report.get("conflicting_single_role_labels") == 0
        and report["pdf_sha_verified"] and (
            report.get("explicit_combined_edition_labels") == 1
            or profile.get("table_free_explicit_edition_pages", 0) > 0
            or profile.get("pre_table_explicit_edition_pages", 0) > 0
        )
    )
    return report


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    try:
        cfg = StoreConfig.from_env()
        report = audit(EvidenceStore(client_for(cfg), cfg))
    except Exception:
        report = {"scope": "belluno_dec07_exact_combined_source_only", "protected_readback_unavailable": True}
    print(json.dumps(report, sort_keys=True))
    return int(not report.get("pdf_sha_verified") or report.get("exact_anchors") != 1)


if __name__ == "__main__":
    raise SystemExit(main())
