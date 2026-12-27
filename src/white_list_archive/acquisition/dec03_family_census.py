"""Exact December Reggio/Catanzaro family reconstruction; review only.

Compare current headers with the earlier exact original, never with inferred
column roles. Counts and whole-document digests are not an approved census,
edition, public intent or privacy decision. Never emit source rows or locators.
"""
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
import re

import pdfplumber

from white_list_archive.acquisition.reggio_archive_census import (
    PINS as REGGIO_PRIOR_PINS, content_profile, source_identifier_shape,
)
from white_list_archive.parsers import catanzaro_tables as cz
from white_list_archive.parsers.multi_prefecture_tables import _clean

PRIOR_PINS = {
    "reggio-calabria": REGGIO_PRIOR_PINS,
    "catanzaro": (
        ("listed", cz._LISTED_SHA256, cz._LISTED_BYTES),
        ("applicant", cz._APPLICANT_SHA256, cz._APPLICANT_BYTES),
    ),
}
MAX_BYTES = 2_000_000
MAX_PAGES = 250
MAX_ROWS = 20_000
MAX_CELLS = 200_000
MAX_CELL_TEXT = 250_000
# Independently observed all-page physical totals, protected #390 shard 0.
CURRENT_PHYSICAL_COUNTS = {
    ("reggio-calabria", "listed"): (72, 556),
    ("reggio-calabria", "applicant"): (77, 758),
    ("catanzaro", "listed"): (86, 1682),
    ("catanzaro", "applicant"): (39, 302),
}


def _header(cells):
    # The reviewed predecessor families use the same explicit name/id heading.
    return cz._is_header(cells)


def _header_key(cells):
    return tuple(cz._normalise_text(value) for value in cells)


def _width(authority, population):
    return (9 if population == "listed" else 8) if authority == "reggio-calabria" else (
        7 if population == "listed" else 5)


def _bounded_rows(pages, *, observe=None):
    """Keep the original table/page boundary, with independent hard bounds."""
    nr = nc = 0
    for pno, page in enumerate(pages, 1):
        if pno > MAX_PAGES or not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("PDF page bounds")
        tables = page.find_tables()
        if len(tables) != 1:
            raise ValueError("Family table boundary differs")
        rows = tables[0].extract() or []
        if not rows:
            raise ValueError("Empty table cannot be reconciled")
        for rno, row in enumerate(rows, 1):
            nr += 1
            nc += len(row)
            if nr > MAX_ROWS or nc > MAX_CELLS:
                raise ValueError("PDF row/cell bounds")
            cells = tuple(_clean(value) for value in row)
            if sum(map(len, cells)) > MAX_CELL_TEXT:
                raise ValueError("PDF text bounds")
            yield pno, rno, page, cells
        if observe is not None:
            observe(pno, page, tables[0], rows)
        page.close()
    if not nr:
        raise ValueError("No physical rows")


def prior_headers(pages, authority, population, *, observe=None):
    keys = set()
    for _, _, _, cells in _bounded_rows(pages, observe=observe):
        if len(cells) == _width(authority, population) and _header(cells):
            keys.add(_header_key(cells))
    if not keys:
        raise ValueError("No exact predecessor header")
    return keys


def _calendar(raw):
    if not re.fullmatch(r"\d{2}/\d{2}/\d{4}", raw):
        return ""
    try:
        return datetime.strptime(raw, "%d/%m/%Y").date().isoformat()
    except ValueError:
        return ""


def family_census(pages, authority, population, headers, original_sha, *, include_projection_review=True,
                  comparison=None):
    """Provisional reconstruction with disjoint physical roles and no silent drops."""
    if authority not in PRIOR_PINS or population not in {"listed", "applicant"} or not headers:
        raise ValueError("Unsupported family boundary")
    if not re.fullmatch(r"[a-f0-9]{64}", original_sha):
        raise ValueError("Invalid original pin")
    reggio = authority == "reggio-calabria"
    listed = population == "listed"
    width = _width(authority, population)
    counts, sections, fields, ordinals = Counter(), Counter(), Counter(), Counter()
    groups = defaultdict(Counter)
    applicant_keys = Counter()
    candidate_rows = []
    digest = sha256()
    digest.update(json.dumps([authority, population, original_sha]).encode())
    last_page = None
    local_anchor = document_anchor = False
    section = None

    observe = comparison.current_table if comparison is not None else None
    for pno, rno, page, cells in _bounded_rows(pages, observe=observe):
        if pno != last_page:
            counts["pages"] += 1
            last_page = pno
            local_anchor = False
            section = None
            if not reggio and listed:
                try:
                    section = cz._section_from_page(page, page_number=pno)
                except (ValueError, RuntimeError):
                    counts["section_heading_unresolved_pages"] += 1
        counts["physical_rows"] += 1
        digest.update(json.dumps([pno, rno, cells], ensure_ascii=False,
                                 separators=(",", ":")).encode())
        digest.update(b"\n")
        if len(cells) != width:
            counts["unresolved_rows"] += 1
            continue
        if not any(cells):
            counts["blank_rows"] += 1
            continue
        if _header(cells):
            local_anchor = _header_key(cells) in headers
            document_anchor = local_anchor
            counts["matched_header_rows" if local_anchor else "unresolved_rows"] += 1
            continue
        # The predecessor Reggio listed document has a single global header;
        # never inherit it in the other three population/family combinations.
        if not (local_anchor or (reggio and listed and document_anchor)):
            counts["unresolved_rows"] += 1
            continue
        if reggio:
            if not re.fullmatch(r"[0-9]+", cells[0]) or len(cells[0]) > 8:
                counts["unresolved_rows"] += 1
                continue
            ordinal = int(cells[0])
            ordinals[ordinal] += 1
            if not any(cells[1:]):
                counts["number_only_rows"] += 1
                continue
            if not cells[1]:
                counts["unresolved_rows"] += 1
                continue
            counts["family_data_rows"] += 1
            fields["identifier:" + source_identifier_shape(cells[4])] += 1
            content_profile(cells, population, fields)
            candidate_rows.append((pno, rno, section, cells))
        else:
            if not listed and cells == ("", "", "*", "", ""):
                counts["layout_marker_rows"] += 1
                continue
            idcol = 3 if listed else 2
            if not cells[0] or not cells[idcol].startswith("*") or (listed and section is None):
                counts["unresolved_rows"] += 1
                continue
            counts["family_data_rows"] += 1
            candidate_rows.append((pno, rno, section, cells))
            fields["strict_identifier_rows" if cz._strict_identifiers(cells[idcol])
                   else "identifier_requires_review_rows"] += 1
            for col, field in ((4, "listing_date"), (5, "expiry_date")) if listed else ((4, "application_date"),):
                value = cells[col]
                fields[field + (":calendar" if _calendar(value) else
                                ":unresolved" if value else ":blank")] += 1
            if listed:
                sections[str(section)] += 1
                # Prior source-observation key only; this does not establish
                # canonical identity or approve an outcome on current bytes.
                key = (cz._normalise_text(cells[0]), cz._normalise_address(cells[1]),
                       cz._normalise_address(cells[2]), cz._normalise_text(cells[3]),
                       cz._date_key(cells[4], _calendar(cells[4])),
                       cz._date_key(cells[5], _calendar(cells[5])), cz._status(cells[6]))
                groups[key][section] += 1
                if cells[6] and cz._status(cells[6]) == "listed":
                    fields["nonempty_other_note_requires_review"] += 1
            else:
                applicant_keys[tuple(cz._normalise_text(v) for v in cells)] += 1
    roles = ("blank_rows", "matched_header_rows", "unresolved_rows", "number_only_rows",
             "layout_marker_rows", "family_data_rows")
    if sum(counts[k] for k in roles) != counts["physical_rows"]:
        raise ValueError("Physical denominator mismatch")
    duplicates = (sum(n - 1 for n in ordinals.values()) if reggio else
                  sum(n - 1 for g in groups.values() for n in g.values()) if listed else
                  sum(n - 1 for n in applicant_keys.values()))
    ordinal_complete = (bool(ordinals) and min(ordinals) == 1 and
                        max(ordinals) == len(ordinals) and duplicates == 0) if reggio else None
    structural_complete = (bool(counts["family_data_rows"]) and bool(counts["matched_header_rows"])
                           and not counts["unresolved_rows"] and not duplicates
                           and not counts["section_heading_unresolved_pages"]
                           and (not reggio or ordinal_complete))
    provisional_count = (counts["family_data_rows"] if reggio or not listed else len(groups))
    result = {
        "counts": {**dict(counts), "duplicate_source_keys_or_ordinals": duplicates},
        "section_rows_not_entities": dict(sections), "field_review_counts": dict(fields),
        "ordinal_sequence_complete": ordinal_complete,
        "provisional_family_count": provisional_count if structural_complete else None,
        "structural_reconciliation_complete": bool(structural_complete),
        "whole_physical_profile_sha256": digest.hexdigest() if counts["family_data_rows"] >= 2 else None,
        "logical_record_census_approved": False, "official_edition_date_approved": False,
        "privacy_approved": False, "public_release_eligible": False,
    }
    if (include_projection_review and structural_complete
            and (counts["pages"], counts["physical_rows"]) == CURRENT_PHYSICAL_COUNTS.get((authority, population))):
        from white_list_archive.acquisition.dec03_projection_review import review_projection
        try:
            projection = review_projection(authority, population, original_sha,
                                           result["whole_physical_profile_sha256"], candidate_rows)
            if projection is not None:
                result["candidate_projection_review"] = projection
        except Exception as exc:
            # Raw values may occur in parser exceptions: only the type leaves this scope.
            result["candidate_projection_error_type"] = type(exc).__name__
    if comparison is not None:
        if "candidate_projection_review" not in result:
            raise ValueError("Reggio comparison requires an intact physical profile and projection")
        result["reggio_comparison"] = comparison.finish(
            candidate_rows, result["candidate_projection_review"], counts["pages"])
    return result


def _verified(store, pin):
    _, digest, size = pin
    raw = store.read_digest_verified(digest)
    if (not isinstance(raw, bytes) or len(raw) != size or len(raw) > MAX_BYTES
            or not raw.startswith(b"%PDF-") or sha256(raw).hexdigest() != digest):
        raise ValueError("Original identity mismatch")
    return raw


def _scan(previous, current, authority, population, digest):
    comparison = None
    if authority == "reggio-calabria":
        from .dec10_candidate_readback import selected_from_environment
        from .reggio_december_comparison import Comparison, MARKER
        if selected_from_environment(marker=MARKER):
            comparison = Comparison(population, previous, current, digest)
    with pdfplumber.open(BytesIO(previous)) as pdf:
        headers = prior_headers(pdf.pages, authority, population,
                                observe=comparison.prior_table if comparison is not None else None)
    with pdfplumber.open(BytesIO(current)) as pdf:
        return family_census(pdf.pages, authority, population, headers, digest, comparison=comparison)


def audit(store, current_pins, *, prior_pins=PRIOR_PINS, scanner=_scan,
          expected_physical=CURRENT_PHYSICAL_COUNTS):
    """Separate exact predecessor/current readbacks for each population."""
    if set(current_pins) != set(prior_pins) or set(current_pins) != set(PRIOR_PINS):
        raise ValueError("Exact authority set required")
    results = []
    for authority, pair in current_pins.items():
        old = {pin[0]: pin for pin in prior_pins[authority]}
        if len(pair) != 2 or {pin[0] for pin in pair} != {"listed", "applicant"} or set(old) != {"listed", "applicant"}:
            raise ValueError("Exact population pairs required")
        for pin in pair:
            population, digest, size = pin
            item = {"authority": authority, "population": population,
                    "prior_sha256": old[population][1], "current_sha256": digest,
                    "current_bytes": size, "originals_verified": 0}
            verified = {}
            for label, original_pin in (("prior", old[population]), ("current", pin)):
                try:
                    verified[label] = _verified(store, original_pin)
                    item["originals_verified"] += 1
                except Exception as exc:
                    item[label + "_error_type"] = type(exc).__name__
            if len(verified) == 2:
                try:
                    review = scanner(verified["prior"], verified["current"], authority, population, digest)
                    observed = review["counts"]
                    matches = (observed["pages"], observed["physical_rows"]) == expected_physical[(authority, population)]
                    review["independent_physical_denominator_matches"] = matches
                    if not matches:
                        review["structural_reconciliation_complete"] = False
                        review["provisional_family_count"] = None
                        review.pop("candidate_projection_review", None)
                        review.pop("reggio_comparison", None)
                    item["family_review"] = review
                except Exception as exc:
                    item["error_type"] = type(exc).__name__
            results.append(item)
    return {
        "scope": "dec03_exact_predecessor_family_reconstruction",
        "review_only": True, "originals_expected": 8,
        "originals_verified": sum(x["originals_verified"] for x in results),
        "family_reviews_completed": sum("family_review" in x for x in results),
        "structural_reconciliations_completed": sum(
            bool(x.get("family_review", {}).get("structural_reconciliation_complete")) for x in results),
        "source_edition_approved": False, "privacy_approved": False,
        "public_release_eligible": False, "postgresql_writes": 0, "public_promotions": 0,
        "results": results,
    }
