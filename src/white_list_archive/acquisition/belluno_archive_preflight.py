"""Read-only, aggregate evidence for one archived Belluno candidate.

The pinned September parser stays immutable. Only its row rules are probed.
No originals, rows, identifiers, exceptions or release approvals are emitted.
"""
from collections import Counter
from io import BytesIO
import json
import re

import pdfplumber

from white_list_archive.acquisition.dec03_landing_review import _Anchors, _date_label, _read
from white_list_archive.parsers.belluno_combined import _HEADER, _fold_row, _parse_row
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

SCOPE = "belluno_2026_12_01_filename_source_only"
ROBOT_REVISION = "27fb75ad1750f7d7f5211344fe3dcdc910d6be89"
URL = "https://prefettura.interno.gov.it/sites/default/files/29/2026-12/white_list_01_12_2026.pdf"
PIN = ("cb429eab2c6e1314c9e485446a2e837d11bf585cd93c1b6e00c5e27af2e72478", 70396)
LANDINGS = (
    ("https://prefettura.interno.gov.it/it/prefetture/belluno/evidenza/white-list",
     "9f0a0ef9f393a1b5a69120f297dffb50cf4ca2610dabda43172ef97c9b41b1e6", 109568),
    ("https://prefettura.interno.gov.it/it/prefetture/belluno/white-list-provinciale",
     "f13d0f866d039cfe620d4b75dd9134e49aec12c38bf84c4e8e6264504a7f5d8b", 104261),
)
MAX_ROWS = 4000
DATE_CLUE = "2026-12-01"
FILE_LABEL = re.compile(r"\.pdf\s*$", re.I)
LITERAL_DATE = r"(?:0?1\s*[/.-]\s*12\s*[/.-]\s*2026|0?1\s+dicembre\s+2026)"
EDITION_LINE = re.compile(
    r"\b(?:aggiornat[oaie]\s+al|aggiornamento\s*(?:al|del|:)|"
    r"(?:elenco|white\s*list)\s+(?:al|del)|edizione\s*(?:del|:))\s*"
    + LITERAL_DATE + r"(?!\d)", re.I
)
BARE_DATE = re.compile(r"^\s*" + LITERAL_DATE + r"\s*$", re.I)
PLACE_DATE = re.compile(
    r"^\s*Belluno(?:\s*[,.:]\s*|\s+)(?:l[iì]\s+|il\s+)?"
    + LITERAL_DATE + r"\s*$", re.I
)
ROW_FAILURES = (
    (("Belluno source row must have eight columns",), "width"),
    (("Belluno source row lacks a company name",), "missing_name"),
    (("Missing Belluno White List section code", "Unsupported Belluno section-cell"), "section"),
    (("Missing required Belluno date token",), "missing_required_date"),
    (("Expected exactly one Belluno date token", "Invalid Belluno date token"), "ambiguous_or_invalid_date"),
    (("Belluno applicant row unexpectedly", "Belluno applicant row has unsupported"), "applicant_date_layout"),
    (("Unsupported Belluno listed-row note", "Belluno applicant row lacks"), "unrecognized_outcome"),
)
# Probe row rules without asserting an edition or creating a SourceSeries.
ROW_CONTEXT = dict.fromkeys(("source_key", "authority_key", "authority_name", "register_key",
                            "register_name", "population_scope", "reference_date",
                            "source_page_url", "resource_url", "sha256"), "")


def landing_profile(raw, base):
    p = _Anchors(base, [URL])
    p.feed(raw.decode("utf-8", errors="strict"))
    p.close()
    if p.current is not None:
        raise ValueError("Unclosed attachment anchor")
    labels = p.labels[URL]
    return {"exact_anchors": len(labels), "candidate_date_labels": sum(
        not FILE_LABEL.search(label) and _date_label(label, DATE_CLUE) for label in labels
    )}


def profile_pages(pages):
    if not 1 <= len(pages) <= 100:
        raise ValueError("Page bound")
    totals = Counter(dict.fromkeys(("pages_with_exact_header", "pages_with_other_tables",
        "pages_with_multiple_tables", "pages_with_explicit_date_clue", "rows_under_exact_header",
        "unresolved_rows", "listed_rule_matches", "applicant_rule_matches",
        "nonblank_rows_without_exact_header"), 0))
    statuses = Counter()
    unresolved_kinds = Counter()
    outside_widths = Counter()
    no_table_dates = Counter(dict.fromkeys(("bare_date_pages", "belluno_place_date_pages",
                                           "explicit_edition_date_pages"), 0))
    table_rows_seen = 0
    for page in pages:
        if not 0 < page.width <= 5000 or not 0 < page.height <= 5000:
            raise ValueError("Page geometry bound")
        # Parse only leading or trailing document margins for explicit date cues,
        # not dates in company rows.
        header = page.crop((0, 0, page.width, page.height * .18)).extract_text() or ""
        footer = page.crop((0, page.height * .87, page.width, page.height)).extract_text() or ""
        if len(header) + len(footer) > 16000:
            raise ValueError("Page margin bound")
        totals["pages_with_explicit_date_clue"] += any(
            EDITION_LINE.search(line) for part in (header, footer) for line in part.splitlines()
        )
        tables = page.extract_tables()
        if len(tables) > 40:
            raise ValueError("Page table bound")
        totals["pages_with_multiple_tables"] += len(tables) > 1
        # The previous edition had a non-table cover and ending page. Look for
        # document-level evidence on table-free pages only; a bare date alone
        # remains weaker than a labelled edition even when it matches the pin.
        if not tables:
            text = page.extract_text() or ""
            if len(text) > 32000:
                raise ValueError("Text-only page bound")
            lines = text.splitlines()
            no_table_dates["bare_date_pages"] += any(BARE_DATE.fullmatch(line) for line in lines)
            no_table_dates["belluno_place_date_pages"] += any(PLACE_DATE.fullmatch(line) for line in lines)
            no_table_dates["explicit_edition_date_pages"] += any(EDITION_LINE.search(line) for line in lines)
        exact = other = False
        for table in tables:
            table_rows_seen += len(table)
            if table_rows_seen > MAX_ROWS:
                raise ValueError("Document physical table row bound")
            under_header = False
            for raw in table:
                if len(raw) > 40:
                    raise ValueError("Table width bound")
                row = [_clean(x) for x in raw]
                if not any(row):
                    continue
                if _fold_row(row) == _HEADER:
                    exact = under_header = True
                    continue
                if not under_header:
                    totals["nonblank_rows_without_exact_header"] += 1
                    outside_widths[str(sum(bool(value) for value in row))] += 1
                    other = True
                    continue
                totals["rows_under_exact_header"] += 1
                try:
                    record, applicant = _parse_row(row, ROW_CONTEXT, totals["rows_under_exact_header"])
                except ValueError as exc:
                    totals["unresolved_rows"] += 1
                    # Never serialize messages carrying cells; only known
                    # fixed prefixes are mapped to fixed diagnostic categories.
                    category = next((name for prefixes, name in ROW_FAILURES
                                     if str(exc).startswith(prefixes)), "unknown")
                    unresolved_kinds[category] += 1
                    continue
                totals["applicant_rule_matches" if applicant else "listed_rule_matches"] += 1
                statuses[record["source_status"]] += 1
        totals["pages_with_exact_header"] += exact
        totals["pages_with_other_tables"] += other
        page.close()
    return {"pages": len(pages), **totals, "row_rule_status_counts": dict(sorted(statuses.items())),
            "table_free_date_clues": dict(no_table_dates),
            "unresolved_row_rule_categories": dict(sorted(unresolved_kinds.items())),
            "nonblank_cell_counts_without_exact_header": dict(sorted(outside_widths.items()))}


def pdf_profile(raw):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Wrong document type")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return profile_pages(pdf.pages)


def audit(store, *, scanner=pdf_profile):
    receipt = {"scope": SCOPE, "robot_revision": ROBOT_REVISION, "pdf_sha_verified": False,
               "landing_readbacks": 0, "landing_exact_anchors": 0, "landing_candidate_date_labels": 0,
               "official_edition_date_approved": False, "privacy_approved": False,
               "publication_eligible": False, "source_writes": 0, "rows_released": 0}
    for base, digest, size in LANDINGS:
        try:
            raw = _read(store, digest, size, 300000)
            receipt["landing_readbacks"] += 1
            links = landing_profile(raw, base)
            receipt["landing_exact_anchors"] += links["exact_anchors"]
            receipt["landing_candidate_date_labels"] += links["candidate_date_labels"]
        except Exception:
            receipt["landing_profile_unverified"] = True
    try:
        raw = _read(store, *PIN, 150000)
        receipt["pdf_sha_verified"] = True
        receipt["pdf_profile"] = scanner(raw)
    except Exception:
        receipt["pdf_profile_unverified"] = True
    return receipt


def main():
    try:
        config = StoreConfig.from_env()
        report = audit(EvidenceStore(client_for(config), config))
    except Exception:
        report = {"scope": SCOPE, "protected_readback_unavailable": True, "publication_eligible": False}
    print(json.dumps(report, sort_keys=True))
    return 0 if "pdf_profile" in report and report["landing_exact_anchors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
