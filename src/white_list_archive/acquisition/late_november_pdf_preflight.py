"""Finite late-November PDF readback and physical census, not source approval.

Use only the existing protected evidence-archive worker. No live acquisition,
source/semantic writes, raw rows, locators, provider details or promotion.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import re

import pdfplumber

from white_list_archive.acquisition.verona_archive_preflight import row_shape_clues
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

ROBOT_REVISION = "44ccc0dd504c65a449bca3a3b7168b870e6a4b23"
PINS = {
    "perugia": (
        ("listed", "4c0274951f6bc4297fe98180e30e3d801e4a3a2e2e46f31b740984d5059635f2", 2294329),
        ("applicant", "db4c88c0ed01e440e4493c44e2c2716e1280a1b2241a587bcee6c604fd5a694b", 1910724),
    ),
    "reggio-calabria": (
        ("listed", "fc352ed3f4a6ee958645841824c25f732e2287c52f70347b014515bc624eeb07", 282567),
        ("applicant", "89bb717ac3daf9e3ebd86d4f58dce3b14f99cd280a0307a55e1718abe5327ee9", 357400),
    ),
    "savona": (
        ("listed", "74946127c33e51387dc6c23f930a0dfe4f241c4b5d0c4f87741a79987d7d8a5b", 344257),
        ("applicant", "cf6c63dafa855ae964546c70540aef2f34ab47c3b062eea46e25f379dd0f8709", 29559),
    ),
}
MAX_BYTES = 3_000_000
MAX_PAGES = 300
MAX_ROWS = 20_000
MAX_CELLS = 200_000
MAX_TEXT = 250_000
_DATE_CLUES = {
    "perugia": re.compile(r"(?<!\d)26\s*[/.-]\s*11\s*[/.-]\s*2026(?!\d)|\b26\s+novembre\s+2026\b", re.I),
    "reggio-calabria": re.compile(r"(?<!\d)24\s*[/.-]\s*11\s*[/.-]\s*2026(?!\d)|\b24\s+novembre\s+2026\b", re.I),
}
_POPULATION = {
    "listed": re.compile(r"\b(?:elenco|imprese|ditte)\b.{0,100}\biscritt[ei]\b", re.I),
    "applicant": re.compile(r"\b(?:richiedenti|richieste|istanze)\b", re.I),
}
_LABEL = re.compile(r"\b(?:aggiornat[oaie]|aggiornamento|situazione)\s+(?:al|del|alla data del)\b", re.I)


def profile_pages(pages, authority, population):
    """Count all physical rows, including unresolved shapes; never stitch rows."""
    if authority not in PINS or population not in _POPULATION:
        raise ValueError("Unreviewed candidate scope")
    counts, widths, shapes, positional = Counter(), Counter(), Counter(), Counter()
    date_cue = _DATE_CLUES.get(authority)
    authority_pattern = re.compile(r"\bprefettura\s+(?:di\s+)?" +
                                   re.escape(authority.replace("-", " ")) + r"\b", re.I)
    for page in pages:
        counts["pages"] += 1
        if counts["pages"] > MAX_PAGES or not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("PDF page bounds")
        header = page.crop((0, 0, page.width, page.height * .18)).extract_text() or ""
        footer = page.crop((0, page.height * .84, page.width, page.height)).extract_text() or ""
        if max(len(header), len(footer)) > MAX_TEXT:
            raise ValueError("PDF margin bounds")
        counts["authority_header_clue_pages"] += bool(authority_pattern.search(header))
        counts["population_header_clue_pages"] += bool(_POPULATION[population].search(header))
        if date_cue:
            counts["candidate_date_margin_clue_pages"] += bool(date_cue.search(header) or date_cue.search(footer))
            counts["labelled_candidate_date_clue_pages"] += any(
                date_cue.search(line) and (_LABEL.search(line) or _POPULATION[population].search(line))
                for line in (header + "\n" + footer).splitlines()
            )
        tables = page.find_tables()
        counts["tables"] += len(tables)
        counts["tableless_pages"] += not tables
        counts["multiple_table_pages"] += len(tables) > 1
        for table in tables:
            for index, row in enumerate(table.extract() or []):
                counts["physical_rows"] += 1
                counts["physical_cells"] += len(row)
                if counts["physical_rows"] > MAX_ROWS or counts["physical_cells"] > MAX_CELLS:
                    raise ValueError("PDF census bounds")
                widths[str(len(row))] += 1
                flags = row_shape_clues(row)
                shapes.update(key for key, flag in flags.items() if flag)
                cells = [str(cell or "").strip() for cell in row]
                # Mutually exclusive physical buckets, not logical records.
                if flags["empty_table_rows"]:
                    counts["blank_rows"] += 1
                elif flags["header_like_rows"]:
                    counts["header_shape_rows"] += 1
                elif flags["single_nonblank_cell_rows"]:
                    counts["single_cell_rows"] += 1
                elif flags["eleven_digit_whole_cell_rows"] or flags["sixteen_character_whole_cell_rows"]:
                    counts["multicell_identifier_shape_rows"] += 1
                else:
                    counts["unresolved_multicell_rows"] += 1
                # Prior Perugia has seven cells and explicit continuation sets.
                # This is only compatibility evidence, not the old parser reused.
                if authority == "perugia" and len(cells) == 7 and any(cells):
                    if cells[0].casefold() == "ragione sociale":
                        positional["seven_cell_exact_header"] += 1
                    else:
                        positional["seven_cell_nonheader"] += 1
                        if not cells[0]:
                            positional["nonheader_blank_first_cell"] += 1
                        if not cells[3]:
                            positional["nonheader_blank_fourth_cell"] += 1
                        if index == 0:
                            positional["table_leading_nonheader"] += 1
                # A numbered shape does not establish a record or ordinal validity.
                if authority == "reggio-calabria" and cells and re.fullmatch(r"[0-9]+", cells[0]):
                    positional["numeric_first_cell_rows"] += 1
                    positional["numeric_only_rows" if not any(cells[1:]) else "numeric_with_other_cells_rows"] += 1
        page.close()
    buckets = ("blank_rows", "header_shape_rows", "single_cell_rows",
               "multicell_identifier_shape_rows", "unresolved_multicell_rows")
    if not counts["pages"] or not counts["physical_rows"] or sum(counts[k] for k in buckets) != counts["physical_rows"]:
        raise ValueError("Unreconciled physical census")
    return {"counts": dict(counts), "physical_widths": dict(widths),
            "row_shape_clues": dict(shapes), "positional_clues_not_logical_rows": dict(positional),
            "logical_record_census_approved": False, "official_edition_date_approved": False}


def scan_pdf(raw, authority, population):
    if not isinstance(raw, bytes) or not raw.startswith(b"%PDF-") or len(raw) > MAX_BYTES:
        raise ValueError("Invalid bounded PDF")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return profile_pages(pdf.pages, authority, population)


def audit(store, *, scanner=scan_pdf):
    results = []
    for authority, pair in PINS.items():
        if len(pair) != 2 or {p[0] for p in pair} != set(_POPULATION):
            raise ValueError("Complete finite candidate pair required")
        for population, digest, size in pair:
            entry = {"authority": authority, "population_hypothesis": population,
                     "original_sha256": digest, "expected_bytes": size,
                     "source_bytes_verified": False}
            try:
                raw = store.read_digest_verified(digest)
                if len(raw) != size or sha256(raw).hexdigest() != digest:
                    raise ValueError("Original identity mismatch")
                entry["source_bytes_verified"] = True
                entry["physical_profile"] = scanner(raw, authority, population)
            except Exception as exc:
                # The exception text may itself contain sensitive source data.
                entry["error_type"] = type(exc).__name__
                entry["review_code"] = "source_only_review_incomplete"
            results.append(entry)
    return {"scope": "late_november_three_finite_pdf_pairs_source_only",
            "robot_revision": ROBOT_REVISION, "review_only": True,
            "originals_expected": 6,
            "originals_sha_verified": sum(e["source_bytes_verified"] for e in results),
            "physical_profiles_completed": sum("physical_profile" in e for e in results),
            "population_binding_approved": False, "official_edition_date_approved": False,
            "source_edition_approved": False, "privacy_approved": False,
            "public_release_eligible": False, "postgresql_writes": 0,
            "public_promotions": 0, "results": results}


def main():
    try:
        cfg = StoreConfig.from_env()
        report = audit(EvidenceStore(client_for(cfg), cfg))
    except Exception:
        report = {"scope": "late_november_three_finite_pdf_pairs_source_only",
                  "review_only": True, "originals_expected": 6,
                  "originals_sha_verified": 0, "physical_profiles_completed": 0,
                  "review_code": "protected_source_read_unavailable",
                  "source_edition_approved": False, "privacy_approved": False,
                  "public_release_eligible": False, "postgresql_writes": 0,
                  "public_promotions": 0}
    print(json.dumps(report, sort_keys=True))
    return int(report["physical_profiles_completed"] != report["originals_expected"])


if __name__ == "__main__":
    raise SystemExit(main())
