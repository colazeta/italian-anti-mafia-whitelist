"""Read one immutable Vercelli PDF and emit physical-source evidence only."""
import argparse
from io import BytesIO
from pathlib import Path
import json
import re

import pdfplumber

from white_list_archive.acquisition.dec03_landing_review import MAX_HTML, _Anchors, _read
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

SCOPE = "vercelli_2026_11_27_pinned_source_only"
ROBOT_REVISION = "f060de76b79d97c80f936dc14d4270c891e162b9"
PIN = ("c27ada21c2173e915c3bcd0a926aecbce306d2797ba968c1cc96152c4f3acf36", 446225)
# Require explicit population words near the beginning of a document heading;
# a statute mentioning the register is not an applicant population.
HEADING = {
    "listed": re.compile(r"^(?:elenco\s+(?:delle\s+|dei\s+)?|white\s*list\s*[-:–]?\s*)?(?:imprese|ditte|operatori\s+economici)\s+(?:gi[àa]\s+)?iscritt[ei]\b", re.I),
    "applicant": re.compile(r"^(?:elenco\s+(?:delle\s+|dei\s+)?|white\s*list\s*[-:–]?\s*)?(?:(?:imprese|ditte|operatori\s+economici)\s+(?:richiedenti\b|che\s+hanno\s+(?:richiesto|presentato)\b)|(?:richiedenti|richieste\s+di\s+iscrizione)\b)", re.I),
}
FIELD = {
    "listed": re.compile(r"^(?:data\s+(?:(?:di|della)\s+)?iscrizione|data\s+(?:di\s+)?scadenza|scadenza\s+iscrizione)(?:\b|$)", re.I),
    "applicant": re.compile(r"^data\s+(?:(?:di|della)\s+)?(?:presentazione|richiesta|istanza|domanda)(?:\b|$)", re.I),
}
DATE = re.compile(
    r"^(?:aggiornat[oaie]\s+al|aggiornamento\s*(?:al|del|:)|"
    r"(?:elenco|white\s*list)\s+(?:al|del)|edizione\s*(?:del|:))\s*"
    r"(?:27\s*[/.-]\s*11\s*[/.-]\s*2026|27\s+novembre\s+2026)(?!\d)", re.I
)


def normalized(text):
    return " ".join((text or "").split())


def profile_pages(pages, *, date_pattern=DATE):
    if not 1 <= len(pages) <= 120:
        raise ValueError("Page count outside bounds")
    counts = dict.fromkeys(("pages_with_text", "pages_with_ruled_tables", "physical_nonblank_rows",
        "pages_with_explicit_date", "pages_with_both_heading_signals", "tables_with_both_field_signals"), 0)
    headings = dict.fromkeys(HEADING, 0)
    fields = dict.fromkeys(FIELD, 0)
    total_rows = 0
    for page in pages:
        if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("Page geometry outside bounds")
        try:
            margin = page.crop((0, 0, page.width, page.height * .25)).extract_text() or ""
            if len(margin) > 16000:
                raise ValueError("Margin text outside bounds")
            lines = [normalized(line) for line in margin.splitlines()]
            counts["pages_with_text"] += any(lines)
            # Some redacted/rotated PDFs give useful table fields without
            # matching these specific headings. Keep the two signals separate.
            fragments = lines + [" ".join(lines[i:i + 2]) for i in range(len(lines) - 1)]
            present = {role for role, p in HEADING.items() if any(p.search(x) for x in fragments)}
            for role in present:
                headings[role] += 1
            counts["pages_with_both_heading_signals"] += len(present) == 2
            counts["pages_with_explicit_date"] += any(date_pattern.search(x) for x in fragments)
            tables = page.extract_tables()
            if len(tables) > 40:
                raise ValueError("Tables outside bounds")
            counts["pages_with_ruled_tables"] += bool(tables)
            for table in tables:
                total_rows += len(table)
                if total_rows > 6000:
                    raise ValueError("Rows outside bounds")
                header_signals = set()
                leading_nonblank = 0
                for row in table:
                    if len(row) > 40:
                        raise ValueError("Columns outside bounds")
                    if not any(normalized(cell) for cell in row):
                        continue
                    counts["physical_nonblank_rows"] += 1
                    leading_nonblank += 1
                    if leading_nonblank <= 4:
                        header_signals.update(role for role, pattern in FIELD.items()
                                              if any(pattern.search(normalized(cell)) for cell in row))
                for role in header_signals:
                    fields[role] += 1
                counts["tables_with_both_field_signals"] += len(header_signals) == 2
        finally:
            page.close()
    return {"pages": len(pages), **counts, "heading_signal_pages": headings,
            "field_signal_tables": fields}


def pdf_profile(raw, *, date_pattern=DATE):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Wrong document type")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return profile_pages(pdf.pages, date_pattern=date_pattern)


def audit(store, *, scanner=pdf_profile):
    receipt = {"scope": SCOPE, "robot_revision": ROBOT_REVISION, "pdf_sha_verified": False,
               "population_approval": False, "official_edition_date_approved": False,
               "publication_eligible": False, "source_writes": 0, "rows_released": 0}
    try:
        raw = _read(store, *PIN, 500000)
        receipt["pdf_sha_verified"] = True
        receipt["pdf_profile"] = scanner(raw)
    except Exception:
        receipt["profile_unverified"] = True
    return receipt



# Successor captured after #624; the November pin and its legacy audit remain unchanged.
SUCCESSOR_REVISION = "38b6e223748d0fb7f49cd65f611dd636cd770a6b"
SUCCESSOR_LANDING = (
    "https://prefettura.interno.gov.it/it/prefetture/vercelli/evidenza/aggiornamento-wl-15-dicembre-2026",
    "434193b6afa6077bad1eea1c917f5eea1d555b7a8f5c3ea69f04aa93cd5e135e", 151739,
)
SUCCESSOR_PDF = (
    "https://prefettura.interno.gov.it/sites/default/files/15/2026-12/aggiornamento-w.l-al-15-dicembre-2026.pdf",
    "aef41bd9af55680b1bc18b7a3edc843422216c771c76c8bc8effb53079b40dfc", 446478,
)
SUCCESSOR_DATE = re.compile(
    r"^(?:aggiornat[oaie]\s+al|aggiornamento\s*(?:al|del|:)|"
    r"(?:elenco|white\s*list)\s+(?:al|del)|edizione\s*(?:del|:))\s*"
    r"(?:15\s*[/.-]\s*12\s*[/.-]\s*2026|15\s+dicembre\s+2026)(?!\d)", re.I
)


def discovery_receipts(state, pin, content_type):
    """Count matching indexed discovery receipts; not independent series receipts."""
    url, digest, size = pin
    resource = state["robots"]["vercelli"]["resources"][url]
    if (resource.get("sha256") != digest or resource.get("archived_sha256") != digest
            or resource.get("byte_size") != size or resource.get("content_type") != content_type
            or resource.get("source_keys") != []):
        raise ValueError("Frozen resource identity mismatch")
    ids = {receipt["capture_id"] for receipt in resource.get("capture_history", [])
           if receipt.get("source_key") == "vercelli-robot-discovery"
           and receipt.get("sha256") == digest and receipt.get("byte_size") == size
           and (receipt.get("content_type") or "").split(";", 1)[0].strip().lower() == content_type
           and receipt.get("http_status") == 200
           and receipt.get("reference_date") is None and receipt.get("capture_id")}
    if not ids:
        raise ValueError("No matching indexed discovery receipt")
    return len(ids)


def audit_successor(store, state, *, scanner=None):
    """Read exactly two pinned originals, emitting no raw labels, rows or locators."""
    report = {
        "scope": "vercelli_2026_12_15_pinned_source_only",
        "robot_revision": SUCCESSOR_REVISION, "review_only": True,
        "landing_sha_verified": False, "pdf_sha_verified": False,
        "population_approval": False, "official_edition_date_approved": False,
        "privacy_approved": False, "publication_eligible": False,
        "source_writes": 0, "rows_released": 0,
    }
    try:
        report["landing_discovery_receipts"] = discovery_receipts(
            state, SUCCESSOR_LANDING, "text/html")
        report["pdf_discovery_receipts"] = discovery_receipts(
            state, SUCCESSOR_PDF, "application/pdf")
        landing_url, landing_sha, landing_size = SUCCESSOR_LANDING
        pdf_url, pdf_sha, pdf_size = SUCCESSOR_PDF
        landing = _read(store, landing_sha, landing_size, MAX_HTML)
        report["landing_sha_verified"] = True
        parser = _Anchors(landing_url, [pdf_url])
        parser.feed(landing.decode("utf-8", errors="strict"))
        parser.close()
        if parser.current is not None or parser.hidden:
            raise ValueError("Incomplete HTML")
        labels = parser.labels[pdf_url]
        report["exact_target_anchors"] = len(labels)
        report["candidate_label_anchors"] = sum(
            label in {"agigiornamento w.l. al 15 dicembre 2026",
                      "aggiornamento w.l. al 15 dicembre 2026"} for label in labels)
        if not report["candidate_label_anchors"]:
            raise ValueError("Expected attachment label not verified")
        raw = _read(store, pdf_sha, pdf_size, 500000)
        report["pdf_sha_verified"] = True
        if scanner is None:
            report["pdf_profile"] = pdf_profile(raw, date_pattern=SUCCESSOR_DATE)
        else:
            report["pdf_profile"] = scanner(raw)
    except Exception:
        report["profile_unverified"] = True
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--successor-state", type=Path)
    args = parser.parse_args()
    try:
        config = StoreConfig.from_env()
        store = EvidenceStore(client_for(config), config)
        if args.successor_state is not None:
            if args.successor_state.stat().st_size > 100_000_000:
                raise ValueError("Frozen state size outside bound")
            report = audit_successor(store, json.loads(args.successor_state.read_text(encoding="utf-8")))
        else:
            report = audit(store)
    except Exception:
        report = {"scope": SCOPE if args.successor_state is None else "vercelli_2026_12_15_pinned_source_only",
                  "protected_readback_unavailable": True, "publication_eligible": False}
    print(json.dumps(report, sort_keys=True))
    return 0 if "pdf_profile" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
