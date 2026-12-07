"""Read-only, bounded proof for Treviso's two independently dated PDFs."""
from io import BytesIO
import json
import re

import pdfplumber

from .dec03_landing_review import MAX_ATTACHMENT, MAX_HTML, _Anchors, _date_label, _read

REVISION = "fe60f6317d10a29722459a1a541702230d7b421b"
SITE = "https://prefettura.interno.gov.it"
LANDING = (
    SITE + "/it/prefetture/treviso/evidenza/white-list",
    "1ba0b191bdc5b265a47932cb916c99d9fdf069e430c7ff857c83207f46d97cea",
    127385,
)
DIR = SITE + "/sites/default/files/95/2026-11/"
PINS = (
    ("listed", DIR + "imprese-iscritte-nella-white-list-27.11.26.pdf",
     "fd5ab29945edd60933c16e50146b5fa70ac08a3fb489b4463f940a98efb49bb8", 837882, "2026-11-27"),
    ("applicant", DIR + "imprese-in-attesa-d-iscrizione-nella-white-list-19.11.26.pdf",
     "0c6a6caa39ea0d4f954d3855ea5ae4aff87be4e51f27aa87a07b490c530ab20d", 220111, "2026-11-19"),
)
_LISTED = re.compile(r"\bimprese\s+iscritte\b")
_APPLICANT = re.compile(r"\bimprese\s+(?:in\s+attesa\s+(?:di\s+|d['’]\s*)iscrizion[ei]|richiedenti)\b")
_AUTHORITY = re.compile(r"\bprefettura\b.{0,100}\btreviso\b")
_TITLE = re.compile(r"\bwhite[ -]?list\b")
# Role-attached full dates only. Capture and response dates never qualify.
_AS_OF = re.compile(r"\b(?:iscritte|in\s+attesa\s+(?:di\s+|d['’]\s*)iscrizion[ei])"
                    r"(?:\s+nella\s+white\s+list)?\s+al\s+(\d{1,2})\s+novembre\s+2026\b")
_FULL_DATE = re.compile(
    r"(?<!\d)\d{1,2}(?:\s+(?:gennaio|febbraio|marzo|aprile|maggio|giugno|"
    r"luglio|agosto|settembre|ottobre|novembre|dicembre)\s+|"
    r"\s*[./-]\s*\d{1,2}\s*[./-]\s*)\d{4}(?!\d)"
)


def role(text):
    if re.search(r"\.pdf(?:\s*[-–]?\s*[\d.,]+\s*(?:[km]b))?\s*$", text):
        return None
    listed = bool(_LISTED.search(text))
    applicant = bool(_APPLICANT.search(text))
    return "ambiguous" if listed and applicant else "listed" if listed else "applicant" if applicant else None


def labelled_date(text, expected):
    # A second full date in a bounded heading or anchor can be a
    # conflicting edition. Do not select one by position.
    if len(_FULL_DATE.findall(text)) != 1:
        return False
    days = set(_AS_OF.findall(text))
    if days:
        return len(days) == 1 and int(next(iter(days))) == int(expected[-2:])
    return _date_label(text, expected)


def first_header(raw, population, expected):
    if not raw.startswith(b"%PDF-"):
        return "not_pdf", False, False
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= 150:
            return "page_count_outside_bound", False, False
        page = pdf.pages[0]
        if not 0 < page.width <= 5000 or not 0 < page.height <= 5000:
            return "invalid_geometry", False, False
        boxes = [table.bbox for table in page.find_tables()]
        if not boxes or any(not 0 < box[1] <= page.height for box in boxes):
            return "no_bounded_header", False, False
        top = min(240, min(box[1] for box in boxes))
        raw_text = page.crop((0, 0, page.width, top)).extract_text() or ""
    text = " ".join(raw_text.casefold().split())
    if not text or len(text) > 2048:
        return "empty_or_oversized_header", False, False
    has_prefecture_heading = bool(_AUTHORITY.search(text) and _TITLE.search(text))
    declared_role = role(text) if has_prefecture_heading else None
    if declared_role not in {None, population}:
        return "header_role_conflicts", False, False
    role_ok = declared_role == population
    edition_seen = role_ok and labelled_date(text, expected)
    if has_prefecture_heading and _FULL_DATE.search(text) and not labelled_date(text, expected):
        return "header_date_not_reconciled", role_ok, False
    return "bounded_header_checked", role_ok, edition_seen


def audit(store, *, landing=LANDING, pins=PINS, scan=first_header):
    links = None
    try:
        page_url, page_sha, page_size = landing
        raw = _read(store, page_sha, page_size, MAX_HTML)
        parser = _Anchors(page_url, [p[1] for p in pins])
        parser.feed(raw.decode("utf-8", errors="strict"))
        parser.close()
        if parser.current is None:
            links = parser.labels
    except Exception:
        pass
    results = []
    for population, url, sha, size, expected in pins:
        labels = (links or {}).get(url, ())
        matching = [label for label in labels if role(label) == population]
        conflicts = sum(role(label) not in {None, population} for label in labels)
        item = {
            "population": population, "attachment_sha256": sha,
            "attachment_readback_verified": False, "exact_anchor_count": len(labels),
            "correct_role_label_count": len(matching), "conflicting_role_label_count": conflicts,
            "matching_explicit_anchor_date_count": sum(labelled_date(label, expected) for label in matching),
        }
        try:
            raw = _read(store, sha, size, MAX_ATTACHMENT)
            item["attachment_readback_verified"] = True
            finding, title_role, title_date = scan(raw, population, expected)
        except Exception:
            finding, title_role, title_date = "bounded_source_check_failed", False, False
        item["anchor_date_not_reconciled"] = any(
            _FULL_DATE.search(label) and not labelled_date(label, expected) for label in labels
        )
        item["header_check"] = finding
        item["header_authority_and_role_attested"] = title_role
        item["header_explicit_candidate_date_attested"] = title_date
        # A document header cannot substitute for the exact official link.
        proof = (links is not None and len(labels) == 1 and not conflicts and
                 not item["anchor_date_not_reconciled"] and finding not in {"header_date_not_reconciled", "header_role_conflicts"} and
                 item["attachment_readback_verified"] and
                 ((matching and item["matching_explicit_anchor_date_count"] == 1) or
                  (title_role and title_date)))
        item["official_edition_date_evidence"] = expected if proof else None
        results.append(item)
    return {
        "scope": "treviso_exact_current_two_pdfs_source_only", "robot_state_pin_origin": REVISION,
        "official_landing_sha256": landing[1], "official_landing_verified": links is not None,
        "review_only": True, "population_complete": False, "source_edition_approved": False,
        "privacy_approved": False, "public_release_eligible": False, "public_promotions": 0,
        "postgresql_writes": 0, "results": results,
    }


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    cfg = StoreConfig.from_env()
    print(json.dumps(audit(EvidenceStore(client_for(cfg), cfg)), sort_keys=True))


if __name__ == "__main__":
    main()
