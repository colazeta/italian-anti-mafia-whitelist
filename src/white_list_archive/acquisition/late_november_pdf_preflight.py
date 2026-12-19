"""Finite late-November PDF readback and physical census, not source approval.

Use only the existing protected evidence-archive worker. No live acquisition,
source/semantic writes, raw rows, locators, provider details or promotion.
"""
from __future__ import annotations

from collections import Counter
from contextlib import closing
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
import math
import os
import re
import subprocess

import pdfplumber
import pypdfium2

from white_list_archive.acquisition.dec03_landing_review import (
    ALESSANDRIA_LANDING_PINS, HOST, audit as audit_landings,
)
from white_list_archive.acquisition.verona_archive_preflight import audit_pair, row_shape_clues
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
# Same frozen robot-state and PDF digests as the existing Reggio candidate.
# Only role-labelled text on the matching attachment can corroborate an edition.
REGGIO_LANDING_SCOPE = "reggio_calabria_exact_november_landing_role_date_review"
REGGIO_CANDIDATE_DATE = "2026-11-24"
REGGIO_LANDING = (
    HOST + "/it/prefetture/reggio-calabria/evidenza/white-list",
    "802c1f242b93f0615b426a363b2c2f5c6797447927abe4e9bf9d15971e6b464e",
    133302,
)
_REGGIO_TARGETS = {
    "listed": HOST + "/sites/default/files/0/2026-11/white-list-foglio-unico-nuove-attivita-24-nov-2026.pdf",
    "applicant": HOST + "/sites/default/files/0/2026-11/elenco-richieste-iscrizioni-white-list-foglio-del-24-nov-2026.pdf",
}


# Exact candidates from the independent existing Genova backlog lane.
# Robot receipt and filename date do not authenticate the document edition.
GENOVA_REVISION = "45f954a104059e12906f28b78a747597db38d6d3"
GENOVA_PINS = (
    ("listed", "f0ec14e666044c35b5edcc6981bac215a0b333d4ee1a1a6e3b85594847a1c64d", 1031388),
    ("applicant", "08017a8da23704f548fe52e68a9613c77ff69dcf6882a158f9333ece09fc3b11", 341102),
)
GENOVA_SCOPE = "genova_2026_12_03_exact_pair_source_only"
MAX_BYTES = 3_000_000
MAX_PAGES = 300
MAX_ROWS = 20_000
MAX_CELLS = 200_000
MAX_TEXT = 250_000
_DATE_CLUES = {
    "genova": re.compile(
        r"(?<!\d)0?3\s*[/.-]\s*12\s*[/.-]\s*(?:2026|26)(?!\d)|"
        r"\b0?3\s+dicembre\s+2026\b",
        re.I,
    ),
    "perugia": re.compile(r"(?<!\d)26\s*[/.-]\s*11\s*[/.-]\s*2026(?!\d)|\b26\s+novembre\s+2026\b", re.I),
    "reggio-calabria": re.compile(r"(?<!\d)24\s*[/.-]\s*11\s*[/.-]\s*2026(?!\d)|\b24\s+novembre\s+2026\b", re.I),
}
_POPULATION = {
    "listed": re.compile(r"\b(?:elenco|imprese|ditte)\b.{0,100}\biscritt[ei]\b", re.I),
    "applicant": re.compile(r"\b(?:richiedenti|richieste|istanze)\b", re.I),
}
_LABEL = re.compile(r"\b(?:aggiornat[oaie]|aggiornamento|situazione)\s+(?:al|del|alla data del)\b", re.I)


_GENOVA_SECTION_CLUE = re.compile(r"\bsez\.?\s+(?:X|IX|VIII|VII|VI|V|IV|III|II|I)\b", re.I)
_GENOVA_DATE_FIELD_CLUE = re.compile(r"(?<!\d)\d{1,2}/\d{1,2}/\d{4}(?!\d)")
_GENOVA_PROCEDURE_CLUE = re.compile(r"\b(?:in fase di rinnovo|aggiornamento in corso)\b", re.I)
_GENOVA_LEGEND_CLUE = re.compile(r"^legenda\s+sez\.", re.I)
_GENOVA_PAGE_MARKER = re.compile(r"^(?:pag\.?|pagina)\s+\d{1,3}\s+(?:di|/)\s+\d{1,3}$", re.I)


def _genova_unanchored_class(cells):
    """Classify physical clues only; never infer or reconstruct an observation."""
    nonblank = [" ".join(cell.split()) for cell in cells if cell]
    if len(nonblank) == 1 and _GENOVA_PAGE_MARKER.fullmatch(nonblank[0]):
        return "page_marker_clue"
    if (len(nonblank) == 1 and _GENOVA_LEGEND_CLUE.match(nonblank[0])
            and len(_GENOVA_SECTION_CLUE.findall(nonblank[0])) >= 2):
        return "section_legend_clue"
    if any(_GENOVA_DATE_FIELD_CLUE.search(cell) or _GENOVA_SECTION_CLUE.search(cell)
           or _GENOVA_PROCEDURE_CLUE.search(cell) for cell in nonblank):
        return ("field_clue_blank_first_cell" if not cells[0]
                else "field_clue_nonblank_first_cell")
    return "unclassified_single_cell" if len(nonblank) == 1 else "unclassified_multicell"


def _genova_row_slots(layout, cells):
    """Finite column geometry; a physical slot is not a semantic field."""
    if len(layout) != len(cells):
        return None
    slots = {}
    for value, bbox in zip(cells, layout, strict=True):
        if bbox is None:
            if value:
                return None
            continue
        x0, top, x1, bottom = bbox
        if not (x0 < x1 and top < bottom):
            return None
        slot = (round(x0, 1), round(x1, 1))
        if slot in slots:
            return None
        slots[slot] = bool(value)
    return slots or None


def _genova_same_table_candidate(rows, layouts, index):
    """Aggregate only exact-column complementary-neighbour clues.

    Do not look beyond immediate adjacent physical rows, infer cross-page
    joins, accept records, or return source values/coordinates.
    """
    cells = rows[index]
    kind = _genova_unanchored_class(cells)
    if kind == "section_legend_clue":
        return "legend_clue_separate"
    if kind == "page_marker_clue":
        return "page_marker_clue_separate"
    if kind != "field_clue_blank_first_cell":
        return "no_eligible_blank_first_field_clue"
    if layouts is None or len(layouts) != len(rows):
        return "geometry_unavailable"
    residual_layout = layouts[index]
    residual = _genova_row_slots(residual_layout, cells)
    if not residual or residual_layout[0] is None:
        return "geometry_unavailable"
    occupied = {slot for slot, has_value in residual.items() if has_value}
    if not occupied:
        return "geometry_unavailable"
    candidates = 0
    for neighbour in (index - 1, index + 1):
        if not 0 <= neighbour < len(rows):
            continue
        anchor = rows[neighbour]
        if not anchor or not anchor[0]:
            continue
        flags = row_shape_clues(anchor)
        if flags["header_like_rows"] or not (
            flags["eleven_digit_whole_cell_rows"] or flags["sixteen_character_whole_cell_rows"]
        ):
            continue
        donor_layout = layouts[neighbour]
        donor = _genova_row_slots(donor_layout, anchor)
        if not donor or donor_layout[0] is None:
            continue
        donor_cells = {(round(b[0], 1), round(b[2], 1)): b for b in donor_layout if b}
        target_cells = {(round(b[0], 1), round(b[2], 1)): b for b in residual_layout if b}
        if not all(slot in donor and not donor[slot] for slot in occupied):
            continue
        gaps = [target_cells[slot][1] - donor_cells[slot][3] if neighbour < index
                else donor_cells[slot][1] - target_cells[slot][3] for slot in occupied]
        if all(0 <= gap <= 1 for gap in gaps):
            candidates += 1
    return ("no_compatible_neighbour", "one_compatible_neighbour_clue",
            "competing_compatible_neighbour_clues")[candidates]


_FOGGIA_HEADER_CUES = {
    "name": re.compile(r"\b(?:ragione sociale|denominazione)\b"),
    "identity": re.compile(r"\b(?:codice fiscale|partita\s+i\.?\s*v\.?\s*a)\b"),
    "expiry": re.compile(r"\bscadenza\b"),
    "application": re.compile(r"\b(?:presentazione|istanza|domanda)\b"),
    "listing": re.compile(r"\b(?:iscrizione|inserimento)\b"),
    "outcome": re.compile(r"\b(?:esito|stato|istruttoria|annotazioni|note)\b"),
    "activity": re.compile(r"\b(?:attivit[aà]|settore|sezione)\b"),
}
_FOGGIA_ID_SHAPE = re.compile(r"(?<![A-Z0-9])(?:[0-9]{11}|[A-Z]{6}[0-9]{2}[A-Z][0-9]{2}[A-Z][0-9]{3}[A-Z])(?![A-Z0-9])")
_FOGGIA_DATE_SHAPE = re.compile(r"(?<![0-9])[0-3]?[0-9]\s*[/.-]\s*[01]?[0-9]\s*[/.-]\s*(?:20[0-9]{2}|[0-9]{2})(?![0-9])")


def _foggia_grid_slots(counts, cells, is_header):
    """Report only fixed semantic labels and counts; do not recover record values."""
    if len(cells) not in {7, 9}:
        counts["unexpected_width_rows"] += 1
        return
    for i, cell in enumerate(cells, start=1):
        if not cell:
            continue
        slot = f"w{len(cells)}c{i}"
        if is_header:
            words = " ".join(cell.casefold().split())
            for key, pattern in _FOGGIA_HEADER_CUES.items():
                if pattern.search(words):
                    counts[f"{slot}_header_{key}"] += 1
        else:
            counts[f"{slot}_body_nonempty"] += 1
            if _FOGGIA_ID_SHAPE.search(cell.upper()):
                counts[f"{slot}_body_identifier_shape"] += 1
            if _FOGGIA_DATE_SHAPE.search(cell):
                counts[f"{slot}_body_date_shape"] += 1



def _foggia_applicant_partition(cells, flags):
    """Classify a physical row; no row values, repaired fields or inferred status."""
    from white_list_archive.parsers.foggia_tables import _clean, _parse_date, _strict_identifiers

    if flags["empty_table_rows"]:
        return "blank"
    if flags["header_like_rows"]:
        return "header"
    if len(cells) != 7:
        return "unexpected_width"
    name, _, _, identity, activity, application, outcome = map(_clean, cells)
    if flags["single_nonblank_cell_rows"]:
        return "single_cell_unassigned"
    if not name or not activity or not outcome:
        return "required_field_missing"
    if outcome != "ISTRUTTORIA":
        return "unreviewed_outcome"
    day = _parse_date(application)
    if not day:
        return "missing_or_invalid_application_date"
    if day > "2026-12-16":
        return "application_after_edition"
    identifiers = _strict_identifiers(identity)
    if len(identifiers) == 0:
        return "pending_without_identifier_shape"
    if len(identifiers) > 1:
        return "pending_with_multiple_identifier_shapes"
    return "pending_with_one_identifier_shape"



def profile_pages(pages, authority, population):
    """Count all physical rows, including unresolved shapes; never stitch rows."""
    if (authority not in PINS and authority not in {"foggia", "genova", "teramo", "treviso"}) or population not in _POPULATION:
        raise ValueError("Unreviewed candidate scope")
    counts, widths, shapes, positional = Counter(), Counter(), Counter(), Counter()
    genova_unanchored, genova_adjacency = Counter(), Counter()
    foggia_slots, foggia_applicants = Counter(), Counter()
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
            extracted = table.extract() or []
            genova_cells, layouts = None, None
            if authority == "genova":
                if len(extracted) > MAX_ROWS - counts["physical_rows"]:
                    raise ValueError("PDF census bounds")
                genova_cells = [[str(cell or "").strip() for cell in row] for row in extracted]
                geometry = getattr(table, "rows", ())
                if len(geometry) == len(extracted) and all(hasattr(row, "cells") for row in geometry):
                    layouts = [row.cells for row in geometry]
            for index, row in enumerate(extracted):
                counts["physical_rows"] += 1
                counts["physical_cells"] += len(row)
                if counts["physical_rows"] > MAX_ROWS or counts["physical_cells"] > MAX_CELLS:
                    raise ValueError("PDF census bounds")
                widths[str(len(row))] += 1
                flags = row_shape_clues(row)
                shapes.update(key for key, flag in flags.items() if flag)
                cells = [str(cell or "").strip() for cell in row]
                if authority == "foggia":
                    _foggia_grid_slots(foggia_slots, cells, flags["header_like_rows"])
                    if population == "applicant":
                        foggia_applicants[_foggia_applicant_partition(cells, flags)] += 1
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
                if authority == "genova" and flags["unanchored_nonheader_nonblank_rows"]:
                    genova_unanchored[_genova_unanchored_class(cells)] += 1
                    genova_adjacency[_genova_same_table_candidate(genova_cells, layouts, index)] += 1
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
    foggia_check = {}
    if authority == "foggia" and population == "applicant":
        if sum(foggia_applicants.values()) != counts["physical_rows"]:
            raise ValueError("Unreconciled Foggia applicant physical partition")
        foggia_check["foggia_applicant_partition_not_record_dispositions"] = dict(foggia_applicants)
    genova_check = {}
    if authority == "genova":
        if (sum(genova_unanchored.values()) != shapes["unanchored_nonheader_nonblank_rows"]
                or sum(genova_adjacency.values()) != shapes["unanchored_nonheader_nonblank_rows"]):
            raise ValueError("Unreconciled Genova unanchored census")
        genova_check = {"genova_unanchored_shape_clues_not_record_dispositions":
                        dict(genova_unanchored),
                        "genova_same_table_geometry_clues_not_record_dispositions":
                        dict(genova_adjacency)}
    return {"counts": dict(counts), "physical_widths": dict(widths),
            "row_shape_clues": dict(shapes), "positional_clues_not_logical_rows": dict(positional),
            "logical_record_census_approved": False, "official_edition_date_approved": False,
            **genova_check, **foggia_check,
            **({"foggia_grid_clues_not_record_dispositions": dict(foggia_slots)}
               if authority == "foggia" else {})}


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



# Separate frozen current-delta pair; previous six inputs/receipts are unchanged.
ALESSANDRIA_REVISION = "0cb71f05ec1dacc83441fcc0a680980f2c29751a"
ALESSANDRIA_PINS = (
    ("listed", "99267e31da086c128faacd681d60491668f6dfb23dc1888a5d83ce01a804380d", 1322794),
    ("applicant", "8fe9a58c82e54b4ea9dc1ede9740f3bae4736d247dbee8629eee295c583f193b", 159812),
)
_ALESSANDRIA_DATE = re.compile(r"\b30\s+novembre\s+2026\b|(?<!\d)30[./-]11[./-]2026(?!\d)", re.I)


def _alessandria_date_pair_review(rows):
    """Check each incomplete date's surviving component against the sole donor.

    Exact source identity/outcome groups only; no row repair or donor selection.
    This is an independent guard on the existing family's incomplete-date rule.
    """
    from white_list_archive.parsers.multi_prefecture_tables import _alessandria_source_date
    groups = {}
    for cells in rows:
        if len(cells) != 7 or not cells[0] or not cells[3]:
            raise ValueError("Invalid date-pair review row shape")
        pair = tuple(_alessandria_source_date(cells[i]) for i in (4, 5))
        groups.setdefault((cells[0], cells[3], cells[6]), []).append(pair)
    counts = Counter({"incomplete_rows": 0, "compatible_unique_donor_rows": 0,
                      "contradictory_unique_donor_rows": 0, "no_unique_donor_rows": 0,
                      "conflicting_complete_pair_groups": 0})
    for pairs in groups.values():
        complete = {p for p in pairs if all(p)}
        counts["conflicting_complete_pair_groups"] += len(complete) > 1
        for pair in pairs:
            if all(pair):
                continue
            counts["incomplete_rows"] += 1
            if len(complete) != 1 or not any(pair):
                counts["no_unique_donor_rows"] += 1
                continue
            donor = next(iter(complete))
            compatible = all(not v or v == expected for v, expected in zip(pair, donor))
            counts["compatible_unique_donor_rows" if compatible else
                   "contradictory_unique_donor_rows"] += 1
    return dict(counts)


def _alessandria_residual_shape(cells, population):
    """Disjoint field-presence evidence, not a row disposition or a parser."""
    expected, identifier = (7, 3) if population == "listed" else (6, 2)
    if len(cells) != expected:
        return "unexpected_width"
    date_indices = (4, 5) if population == "listed" else (4,)
    if any(re.search(r"(?<!\d)(?:19|20)\d{2}(?!\d)", cells[i]) for i in date_indices):
        return "date_field_year_present"
    if cells[identifier]:
        return "identifier_field_present_without_date_year"
    if cells[0]:
        return "first_field_present_without_identifier_or_date_year"
    if any(cells[i] for i in date_indices):
        return "date_field_text_without_year"
    if cells[-1]:
        return "outcome_field_present_without_identity_or_date"
    return "other_nonidentity_fields_only"


def alessandria_physical_profile(pages, population, *, private_residuals=None, private_prefix=None,
                                date_pattern=_ALESSANDRIA_DATE):
    """Independent full-row digest and denominator, matching October's census basis."""
    from white_list_archive.parsers.multi_prefecture_tables import _clean
    if population not in _POPULATION:
        raise ValueError("Unrecognised population")
    width, index = (7, 3) if population == "listed" else (6, 2)
    counts, widths, digest = Counter(), Counter(), sha256()
    residual_shapes, residual_positions, identity_rows = Counter(), Counter(), []
    current_section = False
    for pno, page in enumerate(pages, 1):
        counts["pages"] += 1
        if pno > MAX_PAGES or not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("PDF page bounds")
        header = page.crop((0, 0, page.width, page.height * .25)).extract_text() or ""
        if len(header) > MAX_TEXT:
            raise ValueError("PDF header bounds")
        counts["header_date_clue_pages"] += bool(date_pattern.search(header))
        counts["labelled_header_date_clue_pages"] += any(
            date_pattern.search(line) and
            (_LABEL.search(line) or re.search(r"\bwhite\s*list\b", line, re.I))
            for line in header.splitlines())
        tables = page.find_tables()
        counts["pages_not_one_table"] += len(tables) != 1
        for tno, table in enumerate(tables, 1):
            for rno, raw in enumerate(table.extract() or [], 1):
                cells = [_clean(v) for v in raw]
                if private_prefix is not None and (pno, tno) == (1, 1):
                    # Only the exact previously reviewed pre-company header envelope.
                    if rno <= (10 if population == "listed" else 2):
                        private_prefix.append(tuple(cells))
                counts["physical_rows"] += 1
                counts["physical_cells"] += len(cells)
                if counts["physical_rows"] > MAX_ROWS or counts["physical_cells"] > MAX_CELLS:
                    raise ValueError("PDF census bounds")
                widths[str(len(cells))] += 1
                digest.update(json.dumps([pno, tno, rno, cells], ensure_ascii=False,
                                         separators=(",", ":")).encode())
                if len(cells) != width:
                    counts["unexpected_width_rows"] += 1
                if not any(cells):
                    counts["blank_rows"] += 1
                elif (len(cells) > index and cells[0] and
                        len(re.sub(r"[^A-Za-z0-9]", "", cells[index])) >= 8 and
                        re.search(r"\d", cells[index])):
                    counts["identity_bearing_rows"] += 1
                    if population == "listed" and len(cells) == width:
                        identity_rows.append(cells)
                        counts["identity_rows_without_preceding_section"] += not current_section
                else:
                    # No inference that a non-identity-bearing row is a heading.
                    # Structural cues are separate; all other rows remain unresolved.
                    if (cells and cells[0].upper().startswith("SEZIONE")
                            and not any(cells[1:])):
                        counts["section_heading_shape_rows"] += 1
                        current_section = True
                    elif any(re.search(r"\b(?:ragione sociale|codice fiscale|partita iva)\b", cell, re.I)
                             for cell in cells):
                        counts["column_heading_shape_rows"] += 1
                    elif any(date_pattern.search(cell) and re.search(r"\bwhite\s*list\b", cell, re.I)
                             for cell in cells):
                        counts["dated_title_shape_rows"] += 1
                    else:
                        counts["unresolved_nonidentity_rows"] += 1
                        residual_shapes[_alessandria_residual_shape(cells, population)] += 1
                        residual_positions["table_leading" if rno == 1 else "within_table"] += 1
                        if private_residuals is not None:
                            private_residuals.append(tuple(cells))
        page.close()
    buckets = ("blank_rows", "identity_bearing_rows", "section_heading_shape_rows",
               "column_heading_shape_rows", "dated_title_shape_rows", "unresolved_nonidentity_rows")
    if not counts["physical_rows"] or sum(counts[k] for k in buckets) != counts["physical_rows"]:
        raise ValueError("Unreconciled physical census")
    for key in buckets:
        counts.setdefault(key, 0)
    if sum(residual_shapes.values()) != counts["unresolved_nonidentity_rows"]:
        raise ValueError("Unreconciled residual-shape census")
    return {"counts": dict(counts), "widths": dict(widths),
            "all_physical_rows_sha256": digest.hexdigest(),
            "residual_shapes_not_dispositions": dict(residual_shapes),
            "residual_positions": dict(residual_positions),
            "incomplete_date_pair_review": (_alessandria_date_pair_review(identity_rows)
                                            if population == "listed" else None)}


def _alessandria_candidate_config(population, digest):
    label = "listed" if population == "listed" else "applicants"
    filename = ("white-list" if population == "listed" else
                "elenco-imprese-richiedenti-iscrizione-in-white-list")
    return dict(source_key="alessandria-" + label, authority_key="alessandria",
                authority_name="Prefettura di Alessandria", register_key="alessandria-ordinary",
                register_name="White List ordinaria", population_scope=population,
                reference_date="2026-11-30", sha256=digest,
                source_page_url="https://prefettura.interno.gov.it/it/prefetture/alessandria/evidenza/white-list",
                resource_url="https://prefettura.interno.gov.it/sites/default/files/14/2026-11/" +
                             filename + "-30-novembre-2026.pdf")


def alessandria_candidate_review(raw, population, digest):
    """Run the existing conflict-preserving family on exact candidate bytes only.

    The reference date is a hypothesis used for candidate locators. A digest
    under that hypothesis is not an approved intent or a privacy determination.
    """
    from datetime import date
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from white_list_archive.parsers import multi_prefecture_tables as family
    from white_list_archive.publishing.public_contract import public_record
    from white_list_archive.publishing.publication_handoff import records_digest

    if (population not in _POPULATION or not isinstance(raw, bytes) or
            not raw.startswith(b"%PDF-") or len(raw) > MAX_BYTES or sha256(raw).hexdigest() != digest):
        raise ValueError("Invalid exact bounded PDF")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        physical = alessandria_physical_profile(pdf.pages, population)
    result = {"physical_profile": physical, "family_extraction_completed": False,
              "candidate_contract_passed": False, "reference_date_hypothesis": "2026-11-30",
              "candidate_digest_is_not_intent": True}
    try:
        with TemporaryDirectory(prefix="alessandria-current-private-") as directory:
            path = Path(directory) / "original.pdf"
            path.write_bytes(raw)
            cfg = _alessandria_candidate_config(population, digest)
            parser = family.parse_alessandria_listed if population == "listed" else family.parse_alessandria_applicants
            batch = parser(path, cfg)
        d = batch.diagnostics
        result["family_extraction_completed"] = True
        result["candidate_counts"] = {
            k: d[k] for k in ("date_rows", "sector_rows", "public_records", "dropped_date_rows",
                              "date_conflict_identity_groups", "reconciled_malformed_date_rows",
                              "identifier_coverage", "raw_identifier_only") if k in d
        }
        result["candidate_status_counts"] = dict(Counter(r["source_status"] for r in batch.records))
        result["independent_identity_minus_parser_date_rows"] = (
            physical["counts"].get("identity_bearing_rows", 0) - d["date_rows"])
        result["candidate_blank_names"] = sum(not r["name"] for r in batch.records)
        invalid_calendar = 0
        for row in batch.records:
            fields = ("observed_listing_date", "observed_expiry_date") if population == "listed" else ("application_date",)
            for field in fields:
                try:
                    date.fromisoformat(row[field])
                except (ValueError, TypeError):
                    invalid_calendar += 1
        result["candidate_invalid_calendar_fields"] = invalid_calendar
        if len(batch.records) != d["public_records"] or not batch.records:
            raise ValueError("Empty or unreconciled candidate records")
        records = [public_record(row) for row in batch.records]
        result["candidate_contract_passed"] = True
        result["candidate_records_sha256"] = records_digest(records)
        result["identity_date_denominator_agrees_without_detected_drops"] = (
            physical["counts"].get("identity_bearing_rows", 0) == d["date_rows"]
            and d["dropped_date_rows"] == 0
            and not physical["counts"].get("unexpected_width_rows", 0)
            and not physical["counts"].get("pages_not_one_table", 0)
            and not invalid_calendar and not result["candidate_blank_names"])
        result["unresolved_nonidentity_rows"] = physical["counts"].get("unresolved_nonidentity_rows", 0)
        result["logical_record_census_approved"] = False
    except Exception as exc:
        # Never emit exception messages or partially extracted individual values.
        result["family_review_error_type"] = type(exc).__name__
    return result


def audit_alessandria_current(store, *, pins=ALESSANDRIA_PINS, scanner=alessandria_candidate_review):
    if len(pins) != 2 or {p[0] for p in pins} != set(_POPULATION):
        raise ValueError("Both exact population originals required")
    results = []
    for population, digest, size in pins:
        entry = {"population": population, "original_sha256": digest, "expected_bytes": size,
                 "source_bytes_verified": False}
        try:
            raw = store.read_digest_verified(digest)
            if len(raw) != size or sha256(raw).hexdigest() != digest:
                raise ValueError("Original identity mismatch")
            entry["source_bytes_verified"] = True
            entry["candidate_review"] = scanner(raw, population, digest)
        except Exception as exc:
            entry["error_type"] = type(exc).__name__
        results.append(entry)
    return {"scope": "alessandria_30_november_candidate_family_review",
            "robot_revision": ALESSANDRIA_REVISION, "review_only": True, "originals_expected": 2,
            "originals_sha_verified": sum(x["source_bytes_verified"] for x in results),
            "candidate_contracts_passed": sum(x.get("candidate_review", {}).get("candidate_contract_passed", False)
                                              for x in results),
            "source_edition_approved": False, "official_edition_date_approved": False,
            "privacy_approved": False, "public_release_eligible": False,
            "postgresql_writes": 0, "public_promotions": 0, "results": results}



_OCTOBER_DATE = re.compile(r"\b28\s+ottobre\s+2026\b|(?<!\d)28[./-]10[./-]2026(?!\d)", re.I)


def _alessandria_title_template(cells, pattern):
    """Compare only an explicit White List/edition-labelled title date."""
    joined = " ".join(cells)
    if not re.search(r"\bwhite\s*list\b", joined, re.I) or not any(pattern.search(v) for v in cells):
        return None
    if sum(len(pattern.findall(v)) for v in cells) != 1:
        return None
    return tuple(pattern.sub("<edition-date>", v) for v in cells)


def _alessandria_residual_continuity(current_rows, prior_residuals, reviewed_prefix):
    """Disjoint exact tuple evidence, never automatic header exclusion.

    Only the pinned October pre-company prefix is previously reviewed as a
    header envelope. Other October residual matches remain separate clues.
    No source values, individual locations or per-row hashes are returned.
    """
    prefix = set(reviewed_prefix)
    other = set(prior_residuals) - prefix
    templates = {_alessandria_title_template(row, _OCTOBER_DATE) for row in prefix}
    templates.discard(None)
    counts = Counter({"exact_reviewed_header_tuple": 0,
                      "reviewed_title_template_date_only_change": 0,
                      "exact_prior_other_residual_tuple": 0,
                      "not_matched": 0})
    for row in current_rows:
        if row in prefix:
            counts["exact_reviewed_header_tuple"] += 1
        elif _alessandria_title_template(row, _ALESSANDRIA_DATE) in templates:
            counts["reviewed_title_template_date_only_change"] += 1
        elif row in other:
            counts["exact_prior_other_residual_tuple"] += 1
        else:
            counts["not_matched"] += 1
    return dict(counts)


def audit_alessandria_residual_continuity(store):
    """Verify both frozen October and November originals before comparison."""
    from white_list_archive.parsers.alessandria_october import PROFILES

    # Independently recorded current physical digests, protected #46631989640.
    current_profiles = {
        "listed": (768, 731, "e66b4e2e515f66ada3d1fbd619c71aecd5f19b1735225064a93d663367616384"),
        "applicant": (66, 64, "05f91ccc3147546038d34a9d1377d6a37f95eb99139c96b702877905270824f1"),
    }
    results = []
    for population, digest, size in ALESSANDRIA_PINS:
        old = PROFILES["listed" if population == "listed" else "applicants"]
        item = {"population": population, "current_sha256": digest,
                "prior_sha256": old["sha256"], "originals_verified": 0,
                "physical_profiles_verified": 0, "dispositions_approved": False}
        try:
            current_rows, prior_rows, prefix = [], [], []
            inputs = ((old["sha256"], old["bytes"], prior_rows, prefix,
                       (old["physical_rows"], old["source_rows"], old["row_digest"])),
                      (digest, size, current_rows, None, current_profiles[population]))
            for expected_sha, expected_size, residuals, header, expected_profile in inputs:
                raw = store.read_digest_verified(expected_sha)
                if (not isinstance(raw, bytes) or len(raw) != expected_size or
                        len(raw) > MAX_BYTES or not raw.startswith(b"%PDF-") or
                        sha256(raw).hexdigest() != expected_sha):
                    raise ValueError("Original identity mismatch")
                item["originals_verified"] += 1
                with pdfplumber.open(BytesIO(raw)) as pdf:
                    prof = alessandria_physical_profile(
                        pdf.pages, population, private_residuals=residuals, private_prefix=header)
                counts = prof["counts"]
                if ((counts["physical_rows"], counts["identity_bearing_rows"],
                     prof["all_physical_rows_sha256"]) != expected_profile or
                        len(residuals) != counts["unresolved_nonidentity_rows"] or
                        counts.get("unexpected_width_rows", 0) or
                        counts.get("pages_not_one_table", 0)):
                    raise ValueError("Exact reviewed physical profile drift")
                item["physical_profiles_verified"] += 1
            if (len(prefix) != (10 if population == "listed" else 2) or
                    not any(re.search(r"\b(?:ragione sociale|codice fiscale|partita iva)\b", v, re.I)
                            for v in prefix[-1])):
                raise ValueError("Previously reviewed pre-company header boundary drift")
            item["current_residual_rows"] = len(current_rows)
            item["comparison"] = _alessandria_residual_continuity(current_rows, prior_rows, prefix)
            if sum(item["comparison"].values()) != len(current_rows):
                raise ValueError("Residual comparison denominator drift")
        except Exception as exc:
            item["error_type"] = type(exc).__name__
        results.append(item)
    return {"scope": "alessandria_exact_october_november_residual_continuity",
            "review_only": True, "originals_expected": 4,
            "originals_verified": sum(x["originals_verified"] for x in results),
            "physical_profiles_verified": sum(x["physical_profiles_verified"] for x in results),
            "comparisons_completed": sum("comparison" in x and "error_type" not in x for x in results),
            "source_edition_approved": False, "privacy_approved": False,
            "public_release_eligible": False, "postgresql_writes": 0,
            "public_promotions": 0, "results": results}


ALESSANDRIA_DECEMBER_SCOPE = "alessandria_04_december_printed_title_and_physical_review"
_ALESSANDRIA_DECEMBER_DATE = re.compile(
    r"(?<![0-9])0?4\s+dicembre\s+2026\b|(?<![0-9])0?4[./-]12[./-]2026(?![0-9])", re.I,
)


def _alessandria_prefix_templates(prefix, population, date_pattern):
    from white_list_archive.parsers.multi_prefecture_tables import _clean
    limit = 10 if population == "listed" else 2
    if len(prefix) != limit:
        return None
    prepared = [tuple(_clean(v) for v in row) for row in prefix]
    header = " ".join(prepared[-1])
    if not (re.search(r"\bragione sociale\b|\bdenominazione\b", header, re.I)
            and re.search(r"\bcodice fiscale\b|\bpartita iva\b", header, re.I)):
        return None
    return tuple(template for row in prepared[:-1]
                 if (template := _alessandria_title_template(row, date_pattern)) is not None)


def _alessandria_december_title_evidence(previous, current, population):
    prior = _alessandria_prefix_templates(previous, population, _OCTOBER_DATE)
    candidate = _alessandria_prefix_templates(current, population, _ALESSANDRIA_DECEMBER_DATE)
    return {
        "previous_prefix_boundary_recognised": prior is not None,
        "december_prefix_boundary_recognised": candidate is not None,
        "previous_printed_candidate_title_rows": len(prior or ()),
        "december_printed_candidate_title_rows": len(candidate or ()),
        "single_printed_title_matches_reviewed_template": bool(
            prior is not None and candidate is not None and len(prior) == len(candidate) == 1
            and prior == candidate
        ),
        "date_clue_only": True,
    }


_AL_EDITION_LINE = re.compile(r"\bwhite\s*list\b", re.I)


def _alessandria_first_page_row_boundaries(tables, population, page_height):
    """Only use single-table, unambiguous heading/identity geometry."""
    from white_list_archive.parsers.multi_prefecture_tables import _clean
    if len(tables) != 1 or population not in _POPULATION:
        return None
    table = tables[0]
    rows = table.extract() or []
    if not (0 < len(rows) <= MAX_ROWS and len(table.rows) == len(rows)):
        return None
    width, index = (7, 3) if population == "listed" else (6, 2)
    headings, identities = [], []
    previous_top, previous_bottom = -1, 0
    for raw, row in zip(rows, table.rows, strict=True):
        top, bottom = row.bbox[1], row.bbox[3]
        if not (previous_top < top and previous_bottom <= top < bottom <= page_height):
            return None
        previous_top, previous_bottom = top, bottom
        cells = [_clean(v) for v in raw]
        if len(cells) != width:
            return None
        is_identity = (cells[0] and len(re.sub(r"[^A-Za-z0-9]", "", cells[index])) >= 8
                       and re.search(r"\d", cells[index]))
        if is_identity:
            identities.append(top)
            continue
        header = " ".join(cells)
        if (re.search(r"\bragione sociale\b|\bdenominazione\b", header, re.I)
                and re.search(r"\bcodice fiscale\b|\bpartita iva\b|\bp\.?\s*iva\b", header, re.I)):
            headings.append((top, bottom))
    if not identities:
        return None
    first_identity = identities[0]
    eligible = [bounds for bounds in headings if bounds[1] <= first_identity]
    return (eligible[0] if len(eligible) == 1 else None), first_identity


def _alessandria_row_placement(top, bottom, boundaries):
    if boundaries is None:
        return "identity_boundary_unresolved"
    heading, first_identity = boundaries
    if bottom > first_identity:
        return "not_above_first_identity_row"
    if heading is None:
        return "above_first_identity_heading_unresolved"
    if bottom <= heading[0]:
        return "above_heading_and_first_identity"
    if top >= heading[1]:
        return "between_heading_and_first_identity"
    return "overlaps_heading_above_first_identity"


def _alessandria_first_page_margin_clues(page, date_pattern, *, population=None):
    """Collect private templates; any possible table overlap stays unresolved."""
    if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
        raise ValueError("Alessandria first page dimensions")
    maximum_y = page.height * .25
    tables = page.find_tables()
    first_table_top = min((table.bbox[1] for table in tables), default=None)
    boundaries = _alessandria_first_page_row_boundaries(tables, population, page.height) if population else None
    if first_table_top is not None and not 0 <= first_table_top <= page.height:
        raise ValueError("Alessandria table coordinates outside page")
    lines = page.crop((0, 0, page.width, maximum_y)).extract_text_lines(return_chars=False)
    if sum(len(line.get("text", "")) for line in lines) > MAX_TEXT:
        raise ValueError("Alessandria margin text bounds")
    clues = []
    for line in lines:
        text = " ".join(line.get("text", "").casefold().split())
        if len(date_pattern.findall(text)) != 1:
            continue
        label = "explicit_update" if _LABEL.search(text) else "white_list_title" if _AL_EDITION_LINE.search(text) else None
        if label is None:
            continue
        top, bottom = line.get("top"), line.get("bottom")
        if not (isinstance(top, (int, float)) and isinstance(bottom, (int, float))
                and 0 <= top < bottom <= maximum_y):
            placement = "coordinates_unresolved"
        elif first_table_top is None:
            placement = "table_boundary_unresolved"
        elif bottom <= first_table_top:
            placement = "strictly_above_first_table"
        else:
            placement = "inside_or_overlapping_table_band"
        # This intermediate is used only in-memory and never goes into a receipt.
        clue = (label, placement, date_pattern.sub("<edition-date>", text))
        if population:
            row_placement = (_alessandria_row_placement(top, bottom, boundaries)
                             if placement != "coordinates_unresolved" else placement)
            clue += (row_placement,)
        clues.append(clue)
    return clues


def _alessandria_compare_margin_clues(prior, current):
    def safe_counts(clues):
        labels = Counter(clue[0] for clue in clues)
        geometry = Counter(clue[1] for clue in clues)
        row_geometry = Counter(clue[3] for clue in clues if len(clue) == 4)
        counts = {"label_counts": dict(sorted(labels.items())),
                  "placement_counts": dict(sorted(geometry.items()))}
        if row_geometry:
            counts["row_placement_counts"] = dict(sorted(row_geometry.items()))
        return counts

    match = len(prior) == len(current) == 1 and prior[0] == current[0]
    return {"october": safe_counts(prior), "december": safe_counts(current),
            "single_date_masked_template_and_placement_match": bool(match),
            "single_template_match_strictly_outside_table": bool(match and
                current[0][1] == "strictly_above_first_table"),
            "same_explicit_update_template_above_heading_and_first_identity": bool(
                len(prior) == len(current) == 1 and len(prior[0]) == len(current[0]) == 4
                and prior[0][2] == current[0][2]
                and all(clue[0] == "explicit_update" and clue[3] == "above_heading_and_first_identity"
                        for clue in (prior[0], current[0]))
            ),
            "date_clue_only": True}


def _alessandria_verified_pdf(store, expected_sha, size):
    raw = store.read_digest_verified(expected_sha)
    if (not isinstance(raw, bytes) or len(raw) != size or len(raw) > MAX_BYTES or
            not raw.startswith(b"%PDF-") or sha256(raw).hexdigest() != expected_sha):
        raise ValueError("Alessandria original identity mismatch")
    return raw


_AL_DECEMBER_PHYSICAL_PINS = {
    "listed": (768, 731, "4ec2c9d90a9a5dbfb22ca72492214e66e1a12b0aa5cb9f4f4423a423b768ca41"),
    "applicant": (67, 65, "d8adb0099086e06f32d72684a4d81a2f58854340d9cba26c84ed3ef781a32e8d"),
}
_AL_NOVEMBER_PHYSICAL_PINS = {
    "listed": (768, 731, "e66b4e2e515f66ada3d1fbd619c71aecd5f19b1735225064a93d663367616384"),
    "applicant": (66, 64, "05f91ccc3147546038d34a9d1377d6a37f95eb99139c96b702877905270824f1"),
}


def _alessandria_require_residual_profile(profile, rows, pin):
    counts = profile["counts"]
    actual = (counts["physical_rows"], counts["identity_bearing_rows"],
              profile["all_physical_rows_sha256"])
    if (actual != pin or len(rows) != counts["unresolved_nonidentity_rows"]
            or counts.get("pages_not_one_table", 0) or counts.get("unexpected_width_rows", 0)):
        raise ValueError("Alessandria residual census drift")


def _alessandria_december_residual_comparison(current, oct_residuals, nov_residuals, oct_prefix, population):
    # The prefix must reproduce the prior accepted header envelope; otherwise
    # compare only exact residual tuples. Consume exact occurrences as multisets.
    limit = 10 if population == "listed" else 2
    prefix_ok = (len(oct_prefix) == limit and any(
        re.search(r"\b(?:ragione sociale|codice fiscale|partita iva)\b", cell, re.I)
        for cell in oct_prefix[-1]
    ))
    oct_counts = Counter(oct_residuals)
    nov_counts = Counter(nov_residuals)
    prefix_counts = Counter(oct_prefix if prefix_ok else [])
    categories = Counter()
    for row in current:
        oct_match, nov_match, prefix_match = (counter[row] > 0 for counter in
                                               (oct_counts, nov_counts, prefix_counts))
        for counter, match in ((oct_counts, oct_match), (nov_counts, nov_match),
                               (prefix_counts, prefix_match)):
            if match:
                counter[row] -= 1
        if prefix_match:
            category = "exact_october_header_envelope_tuple"
        elif oct_match and nov_match:
            category = "exact_residual_in_both_priors"
        elif oct_match:
            category = "exact_residual_in_october_only"
        elif nov_match:
            category = "exact_residual_in_november_only"
        else:
            category = "no_exact_prior_tuple"
        categories[category] += 1
    return {"october_header_envelope_recognised": bool(prefix_ok),
            "october_residual_count": len(oct_residuals), "november_residual_count": len(nov_residuals),
            "december_residual_count": len(current), "december_tuple_continuity": dict(sorted(categories.items())),
            "dispositions_approved": False}


def audit_alessandria_december(store):
    """Review the newly archived PDFs, never transfer November approval or rows."""
    from white_list_archive.parsers.alessandria_october import PROFILES

    revision, _, landing_pins = ALESSANDRIA_LANDING_PINS[1]
    attachments = landing_pins["alessandria"][1]
    november_pins = {role: (digest, size) for role, digest, size in ALESSANDRIA_PINS}
    results = []
    for population, _, digest, size, _ in attachments:
        old = PROFILES["listed" if population == "listed" else "applicants"]
        item = {"population": population, "candidate_sha256": digest, "candidate_bytes": size,
                "reviewed_october_sha256": old["sha256"],
                "candidate_source_bytes_verified": False, "october_source_bytes_verified": False}
        december_rows = []
        try:
            raw = _alessandria_verified_pdf(store, digest, size)
            item["candidate_source_bytes_verified"] = True
            candidate_prefix = []
            with pdfplumber.open(BytesIO(raw)) as pdf:
                item["candidate_physical_profile"] = alessandria_physical_profile(
                    pdf.pages, population, private_prefix=candidate_prefix, private_residuals=december_rows,
                    date_pattern=_ALESSANDRIA_DECEMBER_DATE,
                )
                try:
                    candidate_margin = _alessandria_first_page_margin_clues(pdf.pages[0], _ALESSANDRIA_DECEMBER_DATE, population=population)
                except Exception as exc:
                    candidate_margin = None
                    item["december_margin_review_error_type"] = type(exc).__name__
        except Exception as exc:
            item["candidate_review_error_type"] = type(exc).__name__
        else:
            try:
                raw = _alessandria_verified_pdf(store, old["sha256"], old["bytes"])
                item["october_source_bytes_verified"] = True
                with pdfplumber.open(BytesIO(raw)) as pdf:
                    first = pdf.pages[0]
                    if not (0 < first.width <= 5000 and 0 < first.height <= 5000):
                        raise ValueError("Alessandria prior first page dimensions")
                    tables = first.find_tables()
                    previous_prefix = (tables[0].extract() or [])[:(10 if population == "listed" else 2)] if len(tables) == 1 else []
                    if candidate_margin is not None:
                        try:
                            previous_margin = _alessandria_first_page_margin_clues(first, _OCTOBER_DATE, population=population)
                            item["printed_margin_review"] = _alessandria_compare_margin_clues(
                                previous_margin, candidate_margin,
                            )
                        except Exception as exc:
                            item["october_margin_review_error_type"] = type(exc).__name__
                item["printed_title_review"] = _alessandria_december_title_evidence(
                    previous_prefix, candidate_prefix, population,
                )
                try:
                    _alessandria_require_residual_profile(item["candidate_physical_profile"], december_rows,
                                                          _AL_DECEMBER_PHYSICAL_PINS[population])
                    oct_rows, nov_rows, prefix = [], [], []
                    with pdfplumber.open(BytesIO(raw)) as oct_pdf:
                        october_profile = alessandria_physical_profile(
                            oct_pdf.pages, population, private_residuals=oct_rows,
                            private_prefix=prefix, date_pattern=_OCTOBER_DATE,
                        )
                    _alessandria_require_residual_profile(october_profile, oct_rows, (
                        old["physical_rows"], old["source_rows"], old["row_digest"],
                    ))
                    november_raw = _alessandria_verified_pdf(store, *november_pins[population])
                    with pdfplumber.open(BytesIO(november_raw)) as nov_pdf:
                        november_profile = alessandria_physical_profile(
                            nov_pdf.pages, population, private_residuals=nov_rows,
                        )
                    _alessandria_require_residual_profile(november_profile, nov_rows,
                                                          _AL_NOVEMBER_PHYSICAL_PINS[population])
                    item["residual_continuity"] = _alessandria_december_residual_comparison(
                        december_rows, oct_rows, nov_rows, prefix, population,
                    )
                except Exception as exc:
                    item["residual_continuity_error_type"] = type(exc).__name__
            except Exception as exc:
                item["printed_title_review_error_type"] = type(exc).__name__
        results.append(item)
    return {"scope": ALESSANDRIA_DECEMBER_SCOPE, "robot_revision": revision, "review_only": True,
            "originals_expected": 2, "originals_sha_verified": sum(x["candidate_source_bytes_verified"] for x in results),
            "physical_profiles_completed": sum("candidate_physical_profile" in x for x in results),
            "single_printed_titles_matching_template": sum(
                x.get("printed_title_review", {}).get("single_printed_title_matches_reviewed_template", False)
                for x in results),
            "strictly_outside_table_matching_templates": sum(
                x.get("printed_margin_review", {}).get("single_template_match_strictly_outside_table", False)
                for x in results),
            "matching_update_templates_above_heading_and_first_identity": sum(
                x.get("printed_margin_review", {}).get(
                    "same_explicit_update_template_above_heading_and_first_identity", False
                ) for x in results),
            "residual_continuity_comparisons_completed": sum("residual_continuity" in x for x in results),
            "source_edition_approved": False, "official_edition_date_approved": False,
            "logical_record_count_approved": False, "privacy_approved": False, "public_release_eligible": False,
            "postgresql_writes": 0, "public_promotions": 0, "results": results}


# Two exact archived pairs; basename numbers and capture order are not editions.
SAVONA_MARGIN_SCOPE = "savona_two_archived_pairs_printed_update_margins"
SAVONA_SECOND_REVISION = "0cb71f05ec1dacc83441fcc0a680980f2c29751a"
SAVONA_SECOND_PINS = (
    ("listed", "b2c846fbdb086d4eb88a84c2ee57757a0332db3b8fb082986f500157c92cdf9a", 346576),
    ("applicant", "b48663717526cd97266e082533280f4df6877c4e1d0828c77c70c025fb2ee6cf", 27478),
)
SAVONA_LANDING_SCOPE = "savona_two_archived_pairs_exact_role_links"
_SAVONA_LANDING = HOST + "/it/prefetture/savona/evidenza/white-list"
_SAVONA_ATTACHMENT_ROOT = HOST + "/sites/default/files/0/2026-11/"
_SAVONA_LANDING_VARIANTS = (
    (ROBOT_REVISION, "502", "2026-11-24",
     "d76de941a61f0d2030a6b60ec1e0c896cdb375ae913d4cb40fe36bf7007970ac", 108269, PINS["savona"]),
    (SAVONA_SECOND_REVISION, "485", "2026-11-30",
     "2e990bca48a64b86da9cba99c7c487092c2f2ad3bee0c74aad5cc30822068f95", 108268, SAVONA_SECOND_PINS),
)
_SAVONA_MONTHS = tuple("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split())
_SAVONA_WEEKDAYS = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")
_SAVONA_UPDATE = re.compile(
    r"aggiornato (?:a|al) (?:(?P<weekday>" + "|".join(_SAVONA_WEEKDAYS) + r") )?"
    r"(?P<day>[0-9]{1,2}) (?P<month>" + "|".join(_SAVONA_MONTHS) + r") (?P<year>20[0-9]{2})"
    r"(?: pagina [0-9]{1,3} di [0-9]{1,3})?$"
)
_SAVONA_TITLES = {
    "listed": re.compile(r"\belenco (?:ditte|imprese) iscritt[ei]\b"),
    "applicant": re.compile(r"\belenco (?:delle )?(?:(?:ditte|imprese) (?:che hanno presentato |che hanno )?)?(?:richiedenti|richieste|richiesto|istanze)\b"),
}


def _savona_update_date(line, *, latest_date=date(2026, 11, 30)):
    """Recognise only a complete labelled footer; never dates within table rows."""
    text = " ".join(line.casefold().split())
    match = _SAVONA_UPDATE.fullmatch(text)
    if not match:
        return None
    d = date(int(match["year"]), _SAVONA_MONTHS.index(match["month"]) + 1, int(match["day"]))
    if not date(2026, 1, 1) <= d <= latest_date:
        raise ValueError("Printed date outside frozen capture year")
    if match["weekday"] and _SAVONA_WEEKDAYS[d.weekday()] != match["weekday"]:
        raise ValueError("Printed weekday/date mismatch")
    return d.isoformat()


def _savona_first_preheader_bottom(page, population):
    """Use only the first-page prefix ahead of the unique column heading."""
    tables = page.find_tables()
    if len(tables) != 1:
        return None
    table = tables[0]
    rows = table.extract() or []
    if not 2 <= len(rows) <= 24 or len(table.rows) != len(rows):
        return None
    headings = [
        i for i, row in enumerate(rows)
        if len(row) <= 20 and _savona_header_slots([str(cell or "") for cell in row], population)
    ]
    if headings != [1] or sum(bool(str(cell or "").strip()) for cell in rows[0]) != 1:
        return None
    top = table.rows[1].bbox[1]
    if not 0 < top <= page.height * .45:
        return None
    return top


def _savona_first_preheader(page, population):
    top = _savona_first_preheader_bottom(page, population)
    if top is None:
        return ""
    text = page.crop((0, 0, page.width, top)).extract_text() or ""
    if len(text) > 4000:
        raise ValueError("Savona preheader outside bounds")
    return " ".join(text.casefold().split())


def savona_margin_pages(pages, population, *, latest_date=date(2026, 11, 30),
                        try_first_preheader=False):
    """Aggregate only role-title and labelled update margins, never row text."""
    title = _SAVONA_TITLES[population]
    opposite = _SAVONA_TITLES["applicant" if population == "listed" else "listed"]
    counts = Counter()
    printed = Counter()
    if not 1 <= len(pages) <= MAX_PAGES:
        raise ValueError("Savona PDF page count outside bounds")
    first_header = None
    for page in pages:
        if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("Savona PDF dimensions outside bounds")
        header = page.crop((0, 0, page.width, page.height * .18)).extract_text() or ""
        footer = page.crop((0, page.height * .84, page.width, page.height)).extract_text() or ""
        if max(len(header), len(footer)) > MAX_TEXT:
            raise ValueError("Savona margin outside bounds")
        header = " ".join(header.casefold().split())
        title_matches = bool(title.search(header))
        authority = bool(re.search(r"\bprefettura di savona\b", header))
        conflict = bool(opposite.search(header))
        if first_header is None:
            if try_first_preheader and not conflict and not (title_matches and authority):
                prefix = _savona_first_preheader(page, population)
                if prefix:
                    title_matches = bool(title.search(prefix))
                    authority = bool(re.search(r"\bprefettura di savona\b", prefix))
                    conflict = bool(opposite.search(prefix))
                    counts["bounded_preheader_pages"] += 1
            first_header = title_matches and authority and not conflict
        counts["title_pages"] += title_matches
        counts["authority_pages"] += authority
        counts["opposite_title_pages"] += conflict
        dates = set()
        for line in footer.splitlines():
            try:
                d = _savona_update_date(line, latest_date=latest_date)
            except ValueError:
                counts["invalid_labelled_date_lines"] += 1
                continue
            if d:
                dates.add(d)
            elif " ".join(line.casefold().split()).startswith(("aggiornato al ", "aggiornato a ")):
                counts["unresolved_update_label_lines"] += 1
        counts["labelled_update_pages"] += bool(dates)
        counts["contradictory_update_pages"] += len(dates) > 1
        printed.update(dates)
        page.close()
    # A missing or ambiguous label never borrows a date from the other PDF.
    unanimous = bool(first_header and counts["opposite_title_pages"] == 0
                     and counts["invalid_labelled_date_lines"] == 0
                     and counts["unresolved_update_label_lines"] == 0
                     and counts["contradictory_update_pages"] == 0
                     and len(printed) == 1 and counts["labelled_update_pages"] == len(pages))
    return {"pages": len(pages), "first_page_title_and_authority_match": first_header,
            "margin_counts": dict(sorted(counts.items())), "labelled_dates": dict(sorted(printed.items())),
            "unanimous_printed_update_date": next(iter(printed)) if unanimous else None,
            "binding_or_date_approved": False}


def audit_savona_printed_dates(store):
    def margins(raw, population):
        if not (isinstance(raw, bytes) and raw.startswith(b"%PDF-") and len(raw) <= MAX_BYTES):
            raise ValueError("Savona original is not a bounded PDF")
        with pdfplumber.open(BytesIO(raw)) as pdf:
            return savona_margin_pages(pdf.pages, population)

    pairs = [audit_pair(store, pins=pins, scanner=margins, scope=SAVONA_MARGIN_SCOPE, robot_revision=revision)
             for revision, pins in ((ROBOT_REVISION, PINS["savona"]),
                                    (SAVONA_SECOND_REVISION, SAVONA_SECOND_PINS))]
    return {"scope": SAVONA_MARGIN_SCOPE, "review_only": True, "originals_expected": 4,
            "originals_sha_verified": sum(p["originals_sha_verified"] for p in pairs),
            "margin_profiles_completed": sum(p["physical_profiles_completed"] for p in pairs),
            "source_edition_approved": False, "privacy_approved": False,
            "public_release_eligible": False, "postgresql_writes": 0, "public_promotions": 0,
            "pairs": pairs}


def savona_landing_pair(suffix, printed_date, digest, size, pins):
    """Reuse the role URLs and originals from an exact reviewed page variant."""
    paths = {"listed": "whitelist", "applicant": "richieste"}
    attachments = tuple(
        (role, f"{_SAVONA_ATTACHMENT_ROOT}{paths[role]}-{suffix}.pdf",
         sha, bytes_, printed_date)
        for role, sha, bytes_ in pins
    )
    return (_SAVONA_LANDING, digest, size), attachments


def audit_savona_landings(store, variants=_SAVONA_LANDING_VARIANTS):
    """Match each exact archived page only to its own role-labelled pair."""
    pairs = []
    for revision, suffix, printed_date, digest, size, pins in variants:
        pair = savona_landing_pair(suffix, printed_date, digest, size, pins)
        report = audit_landings(store, {"savona": pair})
        rows = report["results"][0]["results"]
        strict_role_links = (
            report["exact_pairs_linked"] == 1
            and all(row.get("matched_exact_attachment_anchors") == 1
                    and row.get("population_label_matches") == 1
                    and not row.get("conflicting_population_labels") for row in rows)
        )
        pairs.append({"robot_revision": revision, "variant": suffix,
                      "printed_update_date_from_pdf_receipt": printed_date,
                      "strict_role_links": strict_role_links, "provenance": report})
    return {"scope": SAVONA_LANDING_SCOPE, "review_only": True, "pairs": pairs,
            "strict_role_pairs": sum(item["strict_role_links"] for item in pairs),
            "source_edition_approved": False, "privacy_approved": False,
            "public_release_eligible": False, "postgresql_writes": 0, "public_promotions": 0}


SAVONA_LOGICAL_SCOPE = "savona_november_30_identifier_expiry_review"

# Explicit strings from the prior official PDF, not statuses inferred from dates.
_SAVONA_OUTCOMES = {
    "nulla osta": "nulla_osta",
    "nulla osta scaduto": "nulla_osta_scaduto",
    "rinnovo": "rinnovo",
    "rinnovo scaduto": "rinnovo_scaduto",
    "in fase di rinnovo": "in_fase_di_rinnovo",
    "in aggiornamento": "in_aggiornamento",
}


def _savona_header_slots(cells, population):
    labels = [re.sub(r"[^a-z0-9]+", " ", cell.casefold()).strip() for cell in cells]
    specs = {
        "ordinal": lambda label: label in {"n", "num", "numero", "n ordine"},
        "name": lambda label: label in {"ragione sociale", "denominazione", "ditta ragione sociale"},
        "identifier": lambda label: bool(re.search(r"\b(?:fiscale|partita iva|p iva)\b", label)),
    }
    if population == "listed":
        specs["outcome"] = lambda label: label == "esito"
    hits = {key: [i for i, label in enumerate(labels) if match(label)] for key, match in specs.items()}
    if not all(len(indices) == 1 for indices in hits.values()):
        return None
    slots = {key: indices[0] for key, indices in hits.items()}
    return slots if len(set(slots.values())) == len(slots) else None


def _savona_identifier_shape(identifier):
    """Shape only; never validate or collapse legal identifiers."""
    cf = r"[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z]"
    if not identifier:
        return "blank"
    if re.fullmatch(r"[0-9]{11}", identifier):
        return "eleven_digits"
    if re.fullmatch(cf, identifier):
        return "personal_tax_code_shape"
    vat = r"(?:IT ?)?[0-9]{11}"
    sep = r"(?: *[;/,-] *| +)"
    if re.fullmatch(rf"(?:{cf}{sep}{vat}|{vat}{sep}{cf})", identifier):
        return "tax_code_and_vat_shape"
    if re.fullmatch(r"(?:CHE[- ]?[0-9]{3}(?:[. ]?[0-9]{3}){2}|CH[0-9]{9})", identifier):
        return "swiss_identifier_shape"
    if re.fullmatch(r"IT ?[0-9]{11}", identifier):
        return "italian_prefix_and_eleven_digits"
    if re.fullmatch(r"[0-9]+(?:[ .-][0-9]+)+", identifier) and len(re.sub(r"[^0-9]", "", identifier)) == 11:
        return "grouped_eleven_digits"
    return "unclassified"


def _savona_expiry_slots(cells, standard_slots):
    # Accept only labels that identify both the expiry/end and its type.
    labels = [re.sub(r"[^a-z0-9]+", " ", cell.casefold()).split() for cell in cells]
    specs = {"first_inscription_end": {"prima", "iscrizione"}, "renewal_expiry": {"rinnovo"}}
    return {
        key: hits[0] for key, keywords in specs.items()
        if len(hits := [i for i, words in enumerate(labels)
                        if i not in standard_slots.values() and keywords.issubset(words)
                        and set(words) & {"scadenza", "fine", "termine"}]) == 1
        and not (key == "renewal_expiry" and "iscrizione" in labels[hits[0]])
    }


def _savona_expiry_date(value):
    match = re.fullmatch(r"([0-9]{1,2})([/.-])([0-9]{1,2})\2(20[0-9]{2})", value)
    if not match:
        return None
    try:
        return date(int(match[4]), int(match[3]), int(match[1]))
    except ValueError:
        return None


def _savona_expiry_relation(value):
    if not value:
        return "blank"
    expiry = _savona_expiry_date(value)
    if expiry is None:
        return "unparsed"
    edition = date(2026, 11, 30)
    return "before" if expiry < edition else "after" if expiry > edition else "on"


def _savona_compare_expiries(previous, current):
    # None signals unresolved header, distinct from a resolved blank cell.
    if tuple(text is not None for text in previous) != tuple(text is not None for text in current):
        return "not_comparable"
    if not any(previous) or not any(current):
        return "not_comparable"
    left = tuple(_savona_expiry_date(text) if text else text for text in previous)
    right = tuple(_savona_expiry_date(text) if text else text for text in current)
    if any(raw and parsed is None for raw, parsed in zip(previous + current, left + right)):
        return "not_comparable"
    return "same" if left == right else "different"


def savona_logical_candidate_pages(pages, population, *, private_names_by_id=None):
    """Bounded header-local reconciliation. No row dispositions or raw output."""
    if population not in {"listed", "applicant"} or not 1 <= len(pages) <= MAX_PAGES:
        raise ValueError("Unsupported Savona review scope")
    counts, widths, layout_shapes, outcomes, identifiers, ordinal_counts = (Counter() for _ in range(6))
    id_shapes, repeated_names, repeated_outcomes, repeated_expiries, expiry_slot_presence = (Counter() for _ in range(5))
    expiry_by_outcome = {}
    seen_id_fields = {}
    for page in pages:
        counts["pages"] += 1
        if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("Savona PDF dimensions outside bounds")
        tables = page.find_tables()
        counts["tables"] += len(tables)
        counts["tableless_pages"] += not tables
        for table in tables:
            rows = table.extract() or []
            headers = {}
            prepared = []
            for index, row in enumerate(rows):
                cells = [" ".join(str(cell or "").split()) for cell in row]
                counts["physical_rows"] += 1
                counts["physical_cells"] += len(cells)
                if counts["physical_rows"] > MAX_ROWS or counts["physical_cells"] > MAX_CELLS:
                    raise ValueError("Savona census exceeds bounds")
                widths[len(cells)] += 1
                prepared.append(cells)
                header = _savona_header_slots(cells, population)
                if header is not None:
                    headers[index] = (len(cells), header)
            if len(headers) != 1:
                counts["tables_without_one_exact_header"] += 1
            else:
                counts["tables_with_one_exact_header"] += 1
                header_index = next(iter(headers))
                width, header = headers[header_index]
                expiry_slots = _savona_expiry_slots(prepared[header_index], header) if population == "listed" else {}
                expiry_slot_presence.update(expiry_slots.keys())
                layout_shapes["/".join(str(header[ch]) for ch in header) + ":" + str(width)] += 1
            for index, cells in enumerate(prepared):
                if not any(cells):
                    counts["blank_rows"] += 1
                elif index in headers:
                    counts["header_rows"] += 1
                elif len(headers) != 1:
                    counts["unresolved_without_unique_header"] += 1
                elif index < next(iter(headers)):
                    counts["before_header_nonblank_rows"] += 1
                elif len(cells) != width:
                    counts["unresolved_width_rows"] += 1
                elif not re.fullmatch(r"[1-9][0-9]{0,4}", cells[header["ordinal"]]) or not cells[header["name"]]:
                    counts["unresolved_ordinal_or_name_rows"] += 1
                else:
                    counts["ordinal_name_candidate_rows"] += 1
                    ordinal_counts[int(cells[header["ordinal"]])] += 1
                    ident = cells[header["identifier"]].upper()
                    # Never synthesize IDs, strip punctuation or discard an unusual format.
                    if re.fullmatch(r"[0-9]{11}", ident):
                        counts["id_eleven_digit_candidates"] += 1
                    elif re.fullmatch(r"[A-Z0-9]{16}", ident):
                        counts["id_sixteen_alphanumeric_candidates"] += 1
                    else:
                        counts["id_other_candidates" if ident else "id_blank_candidates"] += 1
                    id_shapes[_savona_identifier_shape(ident)] += 1
                    if private_names_by_id is not None:
                        name = cells[header["name"]].casefold()
                        private_names_by_id.setdefault(ident, Counter())[name] += 1
                    outcome = cells[header["outcome"]].casefold() if population == "listed" else ""
                    expiries = tuple(cells[expiry_slots[key]] if key in expiry_slots else None
                                     for key in ("first_inscription_end", "renewal_expiry"))
                    if ident:
                        identifiers[ident] += 1
                        name = cells[header["name"]].casefold()
                        previous = seen_id_fields.setdefault(ident, (name, outcome, expiries))
                        if identifiers[ident] > 1:
                            repeated_names["same" if previous[0] == name else "different"] += 1
                            if population == "listed":
                                repeated_outcomes[("not_comparable" if not previous[1] or not outcome else
                                                   "same" if previous[1] == outcome else "different")] += 1
                                repeated_expiries[_savona_compare_expiries(previous[2], expiries)] += 1
                    if population == "listed":
                        label = _SAVONA_OUTCOMES.get(outcome, "other" if outcome else "blank")
                        outcomes[label] += 1
                        for key, value in zip(("first_inscription_end", "renewal_expiry"), expiries):
                            expiry_by_outcome.setdefault(key, {}).setdefault(label, Counter())[
                                _savona_expiry_relation(value) if value is not None else "header_unresolved"] += 1
        page.close()
    maximum = max(ordinal_counts, default=0)
    return {
        "counts": dict(sorted(counts.items())), "physical_widths": dict(sorted(widths.items())),
        "header_slot_shape_counts": dict(sorted(layout_shapes.items())),
        "explicit_listed_outcome_wording_counts": dict(sorted(outcomes.items())),
        "candidate_ordinal_gaps": maximum - len(ordinal_counts),
        "candidate_ordinal_duplicates": sum(n - 1 for n in ordinal_counts.values()),
        "repeated_nonblank_identifier_occurrences": sum(n - 1 for n in identifiers.values()),
        "identifier_shape_counts": dict(sorted(id_shapes.items())),
        "repeated_identifier_name_comparison": dict(sorted(repeated_names.items())),
        "repeated_identifier_listed_outcome_comparison": dict(sorted(repeated_outcomes.items())),
        "repeated_identifier_listed_expiry_comparison": dict(sorted(repeated_expiries.items())),
        "listed_expiry_header_table_counts": dict(sorted(expiry_slot_presence.items())),
        "listed_expiry_relation_by_explicit_outcome": expiry_by_outcome,
        "candidate_profiles_only": True, "logical_record_count_approved": False,
        "identifier_privacy_approved": False, "status_approved": False,
    }


SAVONA_CONTINUITY_SCOPE = "savona_november_30_repeated_identifier_prior_edition_review"


def _savona_repeated_id_continuity(previous, current):
    current_groups = {identifier: names for identifier, names in current.items()
                      if identifier and sum(names.values()) > 1}
    name_clues = Counter()
    groups = Counter()
    previous_ids_by_name = {}
    for previous_id, previous_names in previous.items():
        for name in previous_names:
            previous_ids_by_name.setdefault(name, set()).add(previous_id)
    for identifier, names in current_groups.items():
        previous_names = previous.get(identifier, {})
        shared_exact = previous_names.keys() & names.keys()
        groups["same_id_seen" if previous_names else "same_id_absent"] += 1
        groups["prior_id_has_other_names"] += bool(previous_names.keys() - names.keys())
        groups["prior_id_has_multiple_names"] += len(previous_names) > 1
        for name in names:
            prior_ids = previous_ids_by_name.get(name, set())
            other_id_seen = bool(prior_ids - {identifier, ""})
            if name in shared_exact:
                name_clues["same_id_and_name_also_other_id" if other_id_seen else "same_id_and_name_only"] += 1
            elif other_id_seen:
                name_clues["name_only_with_other_nonblank_ids"] += 1
            elif "" in prior_ids:
                name_clues["name_only_without_identifier"] += 1
            else:
                name_clues["name_not_seen"] += 1
    return {"current_repeated_identifier_groups": len(current_groups),
            "group_evidence": dict(sorted(groups.items())),
            "current_distinct_name_evidence": dict(sorted(name_clues.items()))}


def _savona_complete_candidate_scan(profile):
    counts = profile.get("counts", {})
    unresolved = ("tableless_pages", "tables_without_one_exact_header", "unresolved_without_unique_header",
                  "unresolved_width_rows", "unresolved_ordinal_or_name_rows")
    return (counts.get("ordinal_name_candidate_rows", 0) > 0
            and not any(counts.get(key, 0) for key in unresolved)
            and not profile.get("candidate_ordinal_gaps", 0)
            and not profile.get("candidate_ordinal_duplicates", 0))


def audit_savona_485_candidate_census(store):
    current_names = {}

    def census(raw, population, *, names=None):
        if not (isinstance(raw, bytes) and raw.startswith(b"%PDF-") and len(raw) <= MAX_BYTES):
            raise ValueError("Savona original is not a bounded PDF")
        with pdfplumber.open(BytesIO(raw)) as pdf:
            return savona_logical_candidate_pages(pdf.pages, population, private_names_by_id=names)

    current = audit_pair(
        store, pins=SAVONA_SECOND_PINS,
        scanner=lambda raw, role: census(raw, role, names=current_names if role == "listed" else None),
        scope=SAVONA_LOGICAL_SCOPE, robot_revision=SAVONA_SECOND_REVISION,
    )
    _, prior_sha, prior_size = PINS["savona"][0]
    comparison = {
        "scope": SAVONA_CONTINUITY_SCOPE, "review_only": True, "current_revision": SAVONA_SECOND_REVISION,
        "previous_revision": ROBOT_REVISION, "previous_listed_original_sha256": prior_sha,
        "previous_source_bytes_verified": False, "continuity_completed": False,
        "source_edition_approved": False, "identifier_disposition_approved": False,
        "privacy_approved": False, "public_promotions": 0, "postgresql_writes": 0,
    }
    current_profile = current["results"][0].get("physical_pdf_profile", {})
    if not (_savona_complete_candidate_scan(current_profile)
            and current_profile.get("repeated_nonblank_identifier_occurrences", 0)):
        comparison["review_code"] = "current_listed_pair_comparison_not_applicable"
    else:
        try:
            previous = store.read_digest_verified(prior_sha)
            if len(previous) != prior_size or sha256(previous).hexdigest() != prior_sha:
                raise ValueError("Savona prior listed original failed identity")
            comparison["previous_source_bytes_verified"] = True
            previous_names = {}
            profile = census(previous, "listed", names=previous_names)
            comparison["prior_listed_candidate_rows"] = profile["counts"].get("ordinal_name_candidate_rows", 0)
            if _savona_complete_candidate_scan(profile):
                comparison.update(_savona_repeated_id_continuity(previous_names, current_names))
                comparison["continuity_completed"] = True
            else:
                comparison["review_code"] = "previous_header_bound_scan_incomplete"
        except Exception as exc:
            comparison["review_code"] = "prior_listed_source_only_review_failed"
            comparison["error_type"] = type(exc).__name__
    return current, comparison



SAVONA_DECEMBER_SCOPE = "savona_december_new_pair_conflict_reconciliation"
SAVONA_DECEMBER_REVISION = "f060de76b79d97c80f936dc14d4270c891e162b9"
SAVONA_DECEMBER_SOURCES = (
    ("listed", "whitelist-240-3.pdf", "89dc78d39dfcfef55e3315dae81fdcf70709e646ddffbb09c2c918da6cfb8bdc", 346635),
    ("applicant", "richieste-240-2.pdf", "a939bca02ba3be0df4bdfce0e71f404f2a69fd69ecb4a8e24f02356081bf8056", 27467),
)


def _savona_newer_shared_printed_date(results, older_date):
    if len(results) != 2 or {item["population"] for item in results} != set(_POPULATION):
        return None
    dates = [item["margins"]["unanimous_printed_update_date"] for item in results]
    if not dates[0] or dates[0] != dates[1]:
        return None
    return dates[0] if date.fromisoformat(dates[0]) > date.fromisoformat(older_date) else None


def _savona_december_header_image(raw, page, population):
    """Render a physically bounded first-page strip, excluding every table heading/body."""
    top = _savona_first_preheader_bottom(page, population)
    x0, y0, x1, y1 = page.bbox
    if (top is None or x0 != 0 or y0 != 0 or not 100 <= x1 <= 1000
            or not 100 <= y1 <= 1400 or not 18 <= top <= 450 or len(raw) > MAX_BYTES):
        return None
    with pypdfium2.PdfDocument(raw) as document:
        with closing(document[0]) as rendered:
            if (rendered.get_rotation() != 0 or
                    any(abs(a - b) > .25 for a, b in zip(rendered.get_size(), (x1, y1), strict=True))):
                return None
            # Round inward and keep another 2 pt before the column header.
            bound = math.floor(top) - 2
            with closing(rendered.render(scale=3, crop=(0, y1 - bound, 0, 0), may_draw_forms=False)) as bitmap:
                if not (0 < bitmap.width <= 3000 and 0 < bitmap.height <= bound * 3):
                    return None
                with BytesIO() as output:
                    bitmap.to_pil().save(output, format="PNG")
                    return output.getvalue()


_SAVONA_OPTICAL_AUTHORITY = re.compile(
    r"\bprefettura (?:di savona|[-–—]? ?ufficio territoriale del governo di savona)\b"
)


def _savona_december_optical_authority(raw, page, population):
    """A positive clue is not proof of binding or a change to the edition gate."""
    if not raw.startswith(b"%PDF-"):
        return "not_eligible"
    try:
        png = _savona_december_header_image(raw, page, population)
        if not png or len(png) > 2_500_000:
            return "not_eligible"
        proc = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "11", "--dpi", "216"],
            input=png, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=8, check=True, env={"PATH": os.defpath, "LANG": "C.UTF-8", "OMP_THREAD_LIMIT": "1"},
        )
        if len(proc.stdout) > 4000:
            return "unavailable"
        text = " ".join(proc.stdout.decode("utf-8").casefold().split())
        opposite = _SAVONA_TITLES["applicant" if population == "listed" else "listed"]
        if opposite.search(text):
            return "conflicting_role_clue"
        return "exact_authority_clue" if _SAVONA_OPTICAL_AUTHORITY.search(text) else "not_found"
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError, pypdfium2.PdfiumError):
        return "unavailable"


SAVONA_DECEMBER_OPTICAL_SCOPE = "savona_december_first_preheader_optical_authority_only"


def audit_savona_december_optical_authority(store):
    """Use the same two originals as the strict approved-link *diagnostic* receipt."""
    report = {"scope": SAVONA_DECEMBER_OPTICAL_SCOPE, "review_only": True, "sources": {},
              "source_edition_approved": False, "identifier_disposition_approved": False,
              "privacy_approved": False, "postgresql_writes": 0, "public_promotions": 0}
    for role, _, digest, size in SAVONA_DECEMBER_SOURCES:
        try:
            raw = store.read_digest_verified(digest)
            if len(raw) != size or sha256(raw).hexdigest() != digest or not raw.startswith(b"%PDF-"):
                raise ValueError("Savona original identity mismatch")
        except Exception:
            report["sources"][role] = {"original_verified": False, "visual_result": "unavailable"}
            continue
        try:
            with pdfplumber.open(BytesIO(raw)) as pdf:
                outcome = _savona_december_optical_authority(raw, pdf.pages[0], role)
        except Exception:
            outcome = "unavailable"
        report["sources"][role] = {"original_verified": True, "visual_result": outcome}
    return report


def audit_savona_december_reconciliation(store):
    """Test whether a different archived edition independently resolves the older conflict."""
    try:
        # No expected edition is taken from HTTP metadata or the link basename.
        attachments = tuple((role, f"{HOST}/sites/default/files/0/2026-12/{file}", digest, size, None)
                            for role, file, digest, size in SAVONA_DECEMBER_SOURCES)
        landing = audit_landings(store, {"savona": ((
            _SAVONA_LANDING, "99fecf548d6735704d116de8a3cfec35fda1fe8575a1358bd3c846e58ac72611", 108276,
        ), attachments)})
        links = landing["results"][0]["results"]
        strict_links = (len(links) == 2 and landing["exact_pairs_linked"] == 1
                        and all(link.get("matched_exact_attachment_anchors") == 1
                                and link.get("population_label_matches") == 1
                                and not link.get("conflicting_population_labels") for link in links))
        result = {"scope": SAVONA_DECEMBER_SCOPE, "robot_revision": SAVONA_DECEMBER_REVISION,
                  "review_only": True, "strict_role_links": strict_links, "sources": [],
                  "source_edition_approved": False, "identifier_disposition_approved": False,
                  "privacy_approved": False, "postgresql_writes": 0, "public_promotions": 0}
        if not strict_links:
            return result
        new_names = {}
        for role, _, digest, size in SAVONA_DECEMBER_SOURCES:
            raw = store.read_digest_verified(digest)
            if len(raw) != size or sha256(raw).hexdigest() != digest or not raw.startswith(b"%PDF-"):
                raise ValueError("Savona December PDF identity mismatch")
            with pdfplumber.open(BytesIO(raw)) as pdf:
                margins = savona_margin_pages(pdf.pages, role, latest_date=date(2026, 12, 5),
                                              try_first_preheader=True)
            with pdfplumber.open(BytesIO(raw)) as pdf:
                profile = savona_logical_candidate_pages(
                    pdf.pages, role, private_names_by_id=new_names if role == "listed" else None)
            result["sources"].append({"population": role, "original_sha256": digest, "margins": margins,
                                      "candidate_profile": {k: v for k, v in profile.items()
                                                            if k != "listed_expiry_relation_by_explicit_outcome"}})
        result["shared_newer_printed_date"] = _savona_newer_shared_printed_date(result["sources"], "2026-11-30")
        if not result["shared_newer_printed_date"] or not all(
                _savona_complete_candidate_scan(item["candidate_profile"]) for item in result["sources"]):
            return result
        _, digest, size = SAVONA_SECOND_PINS[0]
        raw = store.read_digest_verified(digest)
        if len(raw) != size or sha256(raw).hexdigest() != digest or not raw.startswith(b"%PDF-"):
            raise ValueError("Savona prior PDF identity mismatch")
        old_names = {}
        with pdfplumber.open(BytesIO(raw)) as pdf:
            prior = savona_logical_candidate_pages(pdf.pages, "listed", private_names_by_id=old_names)
        if _savona_complete_candidate_scan(prior):
            # Invert the chronological direction: locate each *older* repeated-ID
            # pair in the independently dated newer document, even if it is now unique.
            result["older_conflict_in_newer_original"] = _savona_repeated_id_continuity(new_names, old_names)
        return result
    except Exception as exc:
        return {"scope": SAVONA_DECEMBER_SCOPE, "robot_revision": SAVONA_DECEMBER_REVISION, "review_only": True,
                "error_type": type(exc).__name__, "source_edition_approved": False,
                "identifier_disposition_approved": False, "privacy_approved": False,
                "postgresql_writes": 0, "public_promotions": 0}


def audit_genova(store):
    """Check only the two exact current originals; never run the old parser."""
    return audit_pair(
        store,
        pins=GENOVA_PINS,
        scanner=lambda raw, population: scan_pdf(raw, "genova", population),
        scope=GENOVA_SCOPE,
        robot_revision=GENOVA_REVISION,
    )


def audit_reggio_landing(store):
    """Corroborate each role independently; no edition or logical-row approval."""
    attachments = tuple(
        (population, _REGGIO_TARGETS[population], digest, size, REGGIO_CANDIDATE_DATE)
        for population, digest, size in PINS["reggio-calabria"]
    )
    report = audit_landings(store, {"reggio-calabria": (REGGIO_LANDING, attachments)})
    rows = report["results"][0]["results"]
    both_roles_dated = (
        report["exact_pairs_linked"] == 1
        and len(rows) == 2
        and all(row.get("population_label_matches") == 1
                and row.get("explicit_candidate_date_label_matches") == 1
                and not row.get("conflicting_population_labels") for row in rows)
    )
    return {**report, "scope": REGGIO_LANDING_SCOPE, "robot_revision": ROBOT_REVISION,
            "both_roles_explicitly_date_labelled": both_roles_dated}


def main():
    try:
        cfg = StoreConfig.from_env()
        store = EvidenceStore(client_for(cfg), cfg)
    except Exception:
        report = {"scope": "late_november_three_finite_pdf_pairs_source_only",
                  "review_only": True, "originals_expected": 6,
                  "originals_sha_verified": 0, "physical_profiles_completed": 0,
                  "review_code": "protected_source_read_unavailable",
                  "source_edition_approved": False, "privacy_approved": False,
                  "public_release_eligible": False, "postgresql_writes": 0,
                  "public_promotions": 0}
        print(json.dumps(report, sort_keys=True))
        return 1
    if os.environ.get("REVIEW_SAVONA_DECEMBER_AUTHORITY_STRIP") == "true":
        report = audit_savona_december_optical_authority(store)
        print(json.dumps(report, sort_keys=True))
        return int(not all(item["original_verified"] and item["visual_result"] != "unavailable"
                           for item in report["sources"].values()))
    # Keep the existing six-source receipt and the current-delta outcome
    # independent; a failure in one lane cannot suppress the other's attempt.
    old_ok = current_ok = False
    try:
        report = audit(store)
        print(json.dumps(report, sort_keys=True))
        old_ok = report["physical_profiles_completed"] == report["originals_expected"]
    except Exception as exc:
        print(json.dumps({"scope": "late_november_three_finite_pdf_pairs_source_only",
                          "review_only": True, "error_type": type(exc).__name__}))
    try:
        current = audit_alessandria_current(store)
        print(json.dumps(current, sort_keys=True))
        current_ok = current["candidate_contracts_passed"] == current["originals_expected"]
    except Exception as exc:
        print(json.dumps({"scope": "alessandria_30_november_candidate_family_review",
                          "review_only": True, "error_type": type(exc).__name__}))
    continuity_ok = False
    try:
        continuity = audit_alessandria_residual_continuity(store)
        print(json.dumps(continuity, sort_keys=True))
        continuity_ok = continuity["comparisons_completed"] == 2
    except Exception as exc:
        print(json.dumps({"scope": "alessandria_exact_october_november_residual_continuity",
                          "review_only": True, "error_type": type(exc).__name__}))
    genova_ok = False
    try:
        genova = audit_genova(store)
        print(json.dumps(genova, sort_keys=True))
        genova_ok = genova["physical_profiles_completed"] == genova["originals_expected"]
    except Exception as exc:
        print(json.dumps({"scope": GENOVA_SCOPE, "review_only": True,
                          "error_type": type(exc).__name__}))
    # This additional provenance receipt is independent of the existing PDF results.
    try:
        print(json.dumps(audit_reggio_landing(store), sort_keys=True))
    except Exception as exc:
        print(json.dumps({"scope": REGGIO_LANDING_SCOPE, "review_only": True,
                          "error_type": type(exc).__name__}))
    try:
        print(json.dumps(audit_alessandria_december(store), sort_keys=True))
    except Exception as exc:
        print(json.dumps({"scope": ALESSANDRIA_DECEMBER_SCOPE,
                          "review_only": True, "error_type": type(exc).__name__}))
    # Savona is a separate aggregate receipt. Do not change the legacy return
    # value or gate other protected lanes on either unreviewed Savona variant.
    try:
        print(json.dumps(audit_savona_printed_dates(store), sort_keys=True))
    except Exception as exc:
        print(json.dumps({"scope": SAVONA_MARGIN_SCOPE,
                          "review_only": True, "error_type": type(exc).__name__}))
    try:
        print(json.dumps(audit_savona_landings(store), sort_keys=True))
    except Exception as exc:
        print(json.dumps({"scope": SAVONA_LANDING_SCOPE,
                          "review_only": True, "error_type": type(exc).__name__}))
    try:
        for review in audit_savona_485_candidate_census(store):
            print(json.dumps(review, sort_keys=True))
    except Exception as exc:
        print(json.dumps({"scope": SAVONA_LOGICAL_SCOPE,
                          "review_only": True, "error_type": type(exc).__name__}))
    if os.environ.get("REVIEW_SAVONA_DECEMBER_EXACT_PAIR") == "true":
        print(json.dumps(audit_savona_december_reconciliation(store), sort_keys=True))
    return int(not (old_ok and current_ok and continuity_ok and genova_ok))


if __name__ == "__main__":
    raise SystemExit(main())
