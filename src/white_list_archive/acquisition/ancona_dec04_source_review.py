"""Read-only qualification of the exact archived December Ancona combined PDF."""

from io import BytesIO
import json
import re

from .dec03_landing_review import (
    HOST, MAX_ATTACHMENT, MAX_HTML, _date_label, _read, review_html,
)

LANDING = (
    HOST + "/it/prefetture/ancona/evidenza/white-list",
    "1d3094e5a6ffffac5c5606a3420435051fcf2cb17553e0282b5edfd42a967aa7",
    135076,
)
DOCUMENT = (
    "ambiguous_combined",  # Existing review helper's label for both populations.
    HOST + "/sites/default/files/0/2026-12/elenco_imprese_wl-04-12-2026.pdf",
    "3225a1f04571b172d2b76a6cc6719a48f9f6d0d0a8370a572b6b0878109fff06",
    1465276, "2026-12-04",
)


def _pdf_headings(raw: bytes, expected: str) -> dict:
    import pdfplumber

    if not raw.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF signature")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 1 <= len(pdf.pages) <= 150:
            raise ValueError("PDF page bound")
        # Only the title area on the first page. Row dates, file metadata and
        # later-page headers cannot establish a document-level edition.
        first = pdf.pages[0]
        x0, top, x1, bottom = first.bbox
        if not (x1 > x0 and bottom > top):
            raise ValueError("Invalid PDF geometry")
        header = first.crop(
            (x0, top, x1, top + (bottom - top) / 4)
        ).extract_text() or ""
        if len(header) > 4000:
            raise ValueError("PDF title bound")
        lines = [" ".join(line.casefold().split()) for line in header.splitlines()[:8]]
        title = " ".join(lines).replace("-", " ")
        issuer_and_register = (
            "prefettura" in title and "ancona" in title and "white list" in title
        )
        candidates = [
            " ".join(lines[i:i + 2]) for i, line in enumerate(lines)
            if re.search(r"\b(?:aggiornat[oaie]|aggiornamento|edizione)\b", line)
        ]
        explicit_matches = [
            _date_label(match.group(), expected)
            for candidate in candidates
            for match in re.finditer(
                r"\b(?:aggiornat[oaie]\s+al|aggiornamento\s*(?:al|del|:)|"
                r"edizione\s*(?:del|:))\s*\d{1,2}(?:\s*[./-]\s*\d{1,2}\s*[./-]\s*|"
                r"\s+[a-zà]+\s+)\d{4}(?!\d)", candidate,
            )
        ]
        return {
            "pages": len(pdf.pages),
            # One matching heading is not enough if another explicit edition
            # date contradicts it. Equivalent repeated formats are harmless.
            "candidate_date_in_prefecture_title": (
                issuer_and_register and bool(explicit_matches) and all(explicit_matches)
            ),
        }


def audit(store, *, landing=LANDING, document=DOCUMENT, scan_pdf=_pdf_headings):
    """Emit identity and evidence flags only. Never return document text."""
    result = {
        "scope": "ancona_dec04_combined_source_only",
        "frozen_robot_revision": "b78d66562504a2907a221a39eaf475c12e708799",
        "landing_sha256": landing[1],
        "attachment_sha256": document[2],
        "landing_bytes_verified": False,
        "attachment_bytes_verified": False,
        "official_edition_date_approved": False,
        "population_complete": False,
        "privacy_approved": False,
        "public_release_eligible": False,
        "postgresql_writes": 0,
        "public_promotions": 0,
    }
    try:
        html = _read(store, landing[1], landing[2], MAX_HTML)
        result["landing_bytes_verified"] = True
        [link] = review_html(html, landing[0], (document,))
        result["role_link_verified"] = (
            link["matched_exact_attachment_anchors"] == link["population_label_matches"] == 1
            and not link["conflicting_population_labels"]
        )
        result["candidate_date_in_exact_role_link"] = (
            result["role_link_verified"] and link["explicit_candidate_date_label_matches"] == 1
        )
    except Exception as exc:
        result["landing_error_type"] = type(exc).__name__

    try:
        raw = _read(store, document[2], document[3], MAX_ATTACHMENT)
        result["attachment_bytes_verified"] = True
        pdf = scan_pdf(raw, document[4])
        result["pdf_pages"] = pdf["pages"]
        result["candidate_date_in_prefecture_title"] = pdf["candidate_date_in_prefecture_title"]
    except Exception as exc:
        result["attachment_error_type"] = type(exc).__name__
    return result


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    report = audit(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return 0 if all(report.get(key) for key in (
        "landing_bytes_verified", "attachment_bytes_verified", "role_link_verified", "pdf_pages",
    )) else 2


if __name__ == "__main__":
    raise SystemExit(main())
