"""Bounded redacted PDF preflight for the archived Verona listed/applicant pair.

A capture and physical-page audit is neither a SourceEdition nor publication.
Run only in the existing protected evidence-archive worker; never log source text.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import re

import pdfplumber

from white_list_archive.acquisition.dec03_landing_review import MAX_HTML, _read, review_html
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for


# Frozen from robot-state@7ec6f97, captured by run 45080425727.
# Filename 19 November is a clue, not an authenticated reference date.
PINS = (
    ("listed", "d443032c6db23c38b0e81e0d4aacdb6bc10a2e54696f4acdf9d0f031cb89416b", 300988),
    ("applicant", "1124adc25205aaafa0e8e69c0ca536b136667b201064c8fc9f15fb388c7c260e", 167332),
)
ROBOT_REVISION = "7ec6f97"
NOV27_PINS = (
    ("listed", "0c2a597825c15ecd3e5cfe711bc9414ae9be511721680b1ee7ed537e00638be6", 1052047),
    ("applicant", "267001344513f602bec6d5b36cbff8aeed3cb4851f3dc55c28514fa7e6b64c06", 325364),
)
NOV27_REVISION = "0cb71f05ec1dacc83441fcc0a680980f2c29751a"
# Independent edition candidate; frozen robot receipt 47499041142.
DEC04_PINS = (
    ("listed", "75db8555f5c7a18f14f79448eac1fa9926cb1927ae21123cf393950bc612b315", 1052111),
    ("applicant", "58553572741d3ba6b5f8e0183fabdb0a5c8232c47b27edbd055067dcf2992bd0", 333514),
)
DEC04_REVISION = "27fb75ad1750f7d7f5211344fe3dcdc910d6be89"
DEC04_SCOPE = "verona_2026_12_04_filename_pair_source_only"
PREFETTURA_HOST = "https://prefettura.interno.gov.it"
# Listed and applicant links are on different exact, archived official pages.
DEC04_LANDINGS = {
    "listed": (
        PREFETTURA_HOST + "/it/prefetture/verona/white-list-elenco-imprese-iscritte",
        "e007b344cb80bbc9c065163c6d348932c130c89df9e79d5fd09d2764d841c56c",
        78633,
        PREFETTURA_HOST + "/sites/default/files/89/2026-12/iscritte-4-12-2026.pdf",
    ),
    "applicant": (
        PREFETTURA_HOST + "/it/prefetture/verona/white-list-elenco-imprese-richiedenti-iscrizione",
        "b2b7c33bf502f7cf67d3039bdaf7fa38b36046248bb39c9a43ed6c45a76b3cba",
        78263,
        PREFETTURA_HOST + "/sites/default/files/89/2026-12/richiedenti-4-12-2026.xls_.pdf",
    ),
}

MAX_PDF_BYTES = 2_000_000
MAX_PAGES = 250
MAX_TEXT_PER_PAGE = 250_000
MAX_TABLE_ROWS_PER_PAGE = 20_000
MAX_TABLE_CELLS_PER_PAGE = 200_000
_DATE = re.compile(r"(?<!\d)(?:19\s*[/.-]\s*11\s*[/.-]\s*2026|19\s+novembre\s+2026)(?!\d)", re.I)
_DATE_27 = re.compile(r"(?<!\d)(?:27\s*[/.-]\s*11\s*[/.-]\s*2026|27\s+novembre\s+2026)(?!\d)", re.I)
_DATE_DEC04 = re.compile(r"(?<!\d)(?:0?4\s*[/.-]\s*12\s*[/.-]\s*2026|0?4\s+dicembre\s+2026)(?!\d)", re.I)
_TITLE = {
    "listed": re.compile(r"\b(?:elenco|white\s*list)\b.{0,120}\b(?:iscritte|iscritti)\b", re.I),
    "applicant": re.compile(r"\b(?:elenco|white\s*list)\b.{0,120}\b(?:richiedenti|richieste|istanze)\b", re.I),
}



def row_shape_clues(row) -> dict[str, bool]:
    """Unapproved syntactic clues only; no record, identity or legal inference.

    Only whole-cell shapes count as possible identifiers. All observations are
    aggregate flags; no original string or locator is returned.
    """
    values = [str(cell or "").strip() for cell in row]
    if any(len(value) > 10_000 for value in values):
        raise ValueError("PDF table cell exceeds bounded review")
    eleven = any(re.fullmatch(r"[0-9]{11}", value) for value in values)
    sixteen = any(
        re.fullmatch(r"[A-Za-z0-9]{16}", value) and re.search(r"[A-Za-z]", value)
        for value in values
    )
    header_text = " ".join(value.casefold() for value in values)
    header_patterns = (
        r"\b(?:ragione\s+sociale|denominazione)\b",
        r"\b(?:codice\s+fiscale|partita\s+iva|p\s*\.?\s*iva)\b",
        r"\b(?:settore|sezione|categoria|attivit[aà])\b",
    )
    header_like = sum(bool(re.search(p, header_text)) for p in header_patterns) >= 2
    nonblank = sum(bool(value) for value in values)
    return {
        "eleven_digit_whole_cell_rows": bool(eleven),
        "sixteen_character_whole_cell_rows": bool(sixteen),
        "both_syntactic_shapes_rows": bool(eleven and sixteen),
        "header_like_rows": header_like,
        "unanchored_nonheader_nonblank_rows": bool(nonblank and not eleven and not sixteen and not header_like),
        "empty_table_rows": nonblank == 0,
        "single_nonblank_cell_rows": nonblank == 1,
    }


def page_profile(page, population: str, *, filename_date_pattern=_DATE) -> dict:
    """Only bounded page-level structure and aggregate source-layout clues."""
    if population not in _TITLE:
        raise ValueError("Unknown population")
    if not 0 < page.width <= 5000 or not 0 < page.height <= 5000:
        raise ValueError("Invalid PDF page geometry")
    content = page.extract_text() or ""
    if len(content) > MAX_TEXT_PER_PAGE:
        raise ValueError("PDF text exceeds bounded review")
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    header = page.crop((0, 0, page.width, page.height * .18)).extract_text() or ""
    if len(header) > MAX_TEXT_PER_PAGE:
        raise ValueError("PDF header exceeds bounded review")
    title_lines = [line for line in header.splitlines() if _TITLE[population].search(line)]
    # A same-line 19 November clue is not automatically an official edition date.
    title_date_cue = any(filename_date_pattern.search(line) for line in title_lines)
    table_rows = 0
    table_cells = 0
    table_widths = Counter()
    nonempty_multicell_rows = 0
    row_shapes = Counter()
    tables = page.find_tables()
    for table in tables:
        for row in table.extract():
            table_rows += 1
            table_cells += len(row)
            if table_rows > MAX_TABLE_ROWS_PER_PAGE or table_cells > MAX_TABLE_CELLS_PER_PAGE:
                raise ValueError("PDF tables exceed bounded review")
            present = sum(bool(str(cell or "").strip()) for cell in row)
            if present >= 2:
                nonempty_multicell_rows += 1
            table_widths[str(len(row))] += 1
            row_shapes.update(key for key, flag in row_shape_clues(row).items() if flag)
    return {
        "nonblank_text_lines": len(lines),
        "table_count": len(tables),
        "physical_table_rows": table_rows,
        "nonblank_multicell_table_rows": nonempty_multicell_rows,
        "table_widths": dict(sorted(table_widths.items())),
        "unapproved_row_shape_counts": dict(sorted(row_shapes.items())),
        "verona_authority_header_cue": bool(re.search(
            r"\bprefettura\s+(?:di\s+)?verona\b", header, re.I)),
        "population_title_header_cue": bool(title_lines),
        "filename_date_in_title_line_cue": bool(title_date_cue),
        "filename_date_anywhere_in_page_text_cue": bool(filename_date_pattern.search(content)),
    }


def census_pdf(raw: bytes, population: str, *, filename_date_pattern=_DATE) -> dict:
    if not isinstance(raw, bytes) or not raw.startswith(b"%PDF-") or len(raw) > MAX_PDF_BYTES:
        raise ValueError("Original is not a bounded PDF")
    pages = []
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 1 <= len(pdf.pages) <= MAX_PAGES:
            raise ValueError("Unexpected PDF page count")
        for page in pdf.pages:
            pages.append(page_profile(page, population, filename_date_pattern=filename_date_pattern))
            page.close()
    totals = Counter()
    widths = Counter()
    row_shapes = Counter()
    for item in pages:
        for key in ("nonblank_text_lines", "table_count", "physical_table_rows",
                    "nonblank_multicell_table_rows"):
            totals[key] += item[key]
        for key in ("verona_authority_header_cue", "population_title_header_cue",
                    "filename_date_in_title_line_cue",
                    "filename_date_anywhere_in_page_text_cue"):
            totals[key + "_pages"] += int(item[key])
        widths.update(item["table_widths"])
        row_shapes.update(item["unapproved_row_shape_counts"])
    return {"pages": len(pages), "aggregate_counts": dict(totals),
            "unapproved_row_shape_counts": dict(sorted(row_shapes.items())),
            "physical_table_row_widths": dict(sorted(widths.items())),
            "tableless_pages": sum(not p["table_count"] for p in pages),
            "physical_census_only": True, "logical_record_census": False,
            "identifier_syntax_only_not_validated": True,
            "official_document_date_authenticated": False}


def audit_pair(store: EvidenceStore, *, pins=PINS, scanner=census_pdf,
               scope="verona_2026_11_19_filename_pair_source_only", robot_revision=ROBOT_REVISION) -> dict:
    if len(pins) != 2 or {x[0] for x in pins} != {"listed", "applicant"}:
        raise ValueError("Full listed/applicant original pair required")
    results = []
    for population, digest, size in pins:
        item = {"population": population, "original_sha256": digest,
                "expected_bytes": size, "source_bytes_verified": False}
        try:
            raw = store.read_digest_verified(digest)
            if len(raw) != size or sha256(raw).hexdigest() != digest:
                raise ValueError("Original size or digest mismatch")
            item["source_bytes_verified"] = True
            item["physical_pdf_profile"] = scanner(raw, population)
        except Exception as exc:
            # Never output provider exceptions, source text, raw PDF, URL, or locators.
            item["review_code"] = (
                "byte_identity_mismatch" if str(exc) == "Original size or digest mismatch"
                else "source_only_review_failed")
            item["error_type"] = type(exc).__name__
        results.append(item)
    return {
        "scope": scope,
        "robot_revision": robot_revision, "review_only": True,
        "originals_expected": 2,
        "originals_sha_verified": sum(x["source_bytes_verified"] for x in results),
        "physical_profiles_completed": sum("physical_pdf_profile" in x for x in results),
        "official_edition_date_approved": False,
        "source_edition_approved": False,
        "parser_or_logical_record_count_approved": False,
        "privacy_approved": False,
        "public_release_eligible": False,
        "postgresql_writes": 0, "public_promotions": 0, "results": results,
    }


def _unavailable_pair(scope, revision, pins, *, review_code):
    """Complete, redacted denominator even when the protected store is unavailable."""
    return {
        "scope": scope, "robot_revision": revision, "review_only": True,
        "originals_expected": len(pins),
        "originals_sha_verified": 0, "physical_profiles_completed": 0,
        "official_edition_date_approved": False,
        "source_edition_approved": False,
        "parser_or_logical_record_count_approved": False,
        "privacy_approved": False, "public_release_eligible": False,
        "postgresql_writes": 0, "public_promotions": 0,
        "review_code": review_code,
        "results": [
            {"population": population, "original_sha256": digest,
             "expected_bytes": size, "source_bytes_verified": False,
             "review_code": review_code}
            for population, digest, size in pins
        ],
    }


def review_dec04_landings(store, *, pages=DEC04_LANDINGS) -> dict:
    """Strict role-specific HTML linkage, not an edition or public approval."""
    scoped = []
    for population, pdf_digest, pdf_size in DEC04_PINS:
        url, digest, size, target = pages[population]
        result = {
            "population": population,
            "landing_sha256": digest,
            "landing_readback_verified": False,
            "matched_exact_attachment_anchors": 0,
            "population_label_matches": 0,
            "conflicting_population_labels": 0,
            "explicit_candidate_date_label_matches": 0,
        }
        try:
            raw = _read(store, digest, size, MAX_HTML)
            result["landing_readback_verified"] = True
            [checked] = review_html(
                raw, url, ((population, target, pdf_digest, pdf_size, "2026-12-04"),)
            )
            result.update(checked)
        except Exception:
            # No exception, page text or observed href is exposed.
            result["review_code"] = "landing_readback_or_link_review_failed"
        scoped.append(result)
    return {
        "scope": "verona_2026_12_04_role_specific_landing_linkage",
        "landings_verified": sum(rec["landing_readback_verified"] for rec in scoped),
        "roles_with_exact_nonconflicting_link": sum(
            rec["matched_exact_attachment_anchors"] > 0
            and not rec["conflicting_population_labels"] for rec in scoped
        ),
        "roles_with_explicit_date_in_link": sum(
            rec["explicit_candidate_date_label_matches"] > 0
            and not rec["conflicting_population_labels"] for rec in scoped
        ),
        "official_edition_date_approved": False,
        "public_release_eligible": False,
        "results": scoped,
    }


def main() -> int:
    pairs = (
        ("verona_2026_11_19_filename_pair_source_only", ROBOT_REVISION, PINS, _DATE),
        ("verona_2026_11_27_filename_pair_source_only", NOV27_REVISION, NOV27_PINS, _DATE_27),
        (DEC04_SCOPE, DEC04_REVISION, DEC04_PINS, _DATE_DEC04),
    )
    try:
        config = StoreConfig.from_env()
        store = EvidenceStore(client_for(config), config)
    except Exception:
        for scope, revision, pins, _ in pairs:
            print(json.dumps(_unavailable_pair(
                scope, revision, pins, review_code="protected_source_read_unavailable"),
                sort_keys=True))
        return 0
    for scope, revision, pins, pattern in pairs:
        try:
            report = audit_pair(
                store, pins=pins,
                scanner=lambda raw, population: census_pdf(
                    raw, population, filename_date_pattern=pattern),
                scope=scope, robot_revision=revision)
        except Exception:
            report = _unavailable_pair(
                scope, revision, pins, review_code="source_only_review_failed")
        if scope == DEC04_SCOPE:
            report["landing_linkage"] = review_dec04_landings(store)
        print(json.dumps(report, sort_keys=True))
    return 0  # Source-only errors remain explicit within the receipt, never approvals.


if __name__ == "__main__":
    raise SystemExit(main())
