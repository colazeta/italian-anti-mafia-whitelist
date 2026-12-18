"""Redacted read-only R2 workbook preflight for three unpublished White List authorities.

Original-byte SHA pins are frozen robot-discovery candidates, not source approvals.
No individual values, worksheet titles, URLs, source locators or storage coordinates
leave this protected step. This module never writes, publishes or infers dates.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO
import json
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
import xml.etree.ElementTree as ET
from xml.parsers import expat
from zipfile import ZipFile

from openpyxl import load_workbook
import pdfplumber

from white_list_archive.acquisition.verona_archive_preflight import row_shape_clues

from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for


# Exact candidate metadata from 21 November (Novara) and 23 November
# robot-state@d59c67677586b0b6cb373d69bcdcb1713fc0d1bd (Rieti/Vicenza).
# Earlier exact pins and receipts remain in Git history and the immutable archive.
# The November filename, HTTP Last-Modified or discovery timestamp is NOT an
# approved document edition date. Alternative Novara PDFs are separate evidence.
PINS = {
    "novara": (
        ("listed", "27a4514dcb0ddb77786c64faf186b7b855d9f616389ec8c3d4bec504bea771a2", 37187),
        ("applicant", "ef0486870ddb136fdf2e876a563e1b3c91e814bfcaf27a1d3a9baf10dd76cdcf", 32038),
    ),
    "rieti": (
        ("listed", "9ca5fcf9be4e7447c197f3dd94ba5b7f4a8b7656853aca0a7f2837159a4892f7", 50306),
        ("applicant", "8eed8bfc3b094c3750a5410063e9142365945e1a56a939177849e07f51c55b03", 46364),
    ),
    "vicenza": (
        ("listed", "f1af1fe0a99c8fafcf05537721b39a80c2072a4ea524f2c61b4b9f5466c43f50", 68748),
        ("applicant", "624d3b2214b3afae309d1f12787dc4957093d96e7bf0ccf3ff5c952ceb7385f4", 14695),
    ),
}

MAX_SHEETS = 25
MAX_COLUMNS = 120
MAX_ROWS = 50000
MAX_CELLS = 500000
MAX_BYTES = 2500000


def cell_shape(value: object) -> str:
    """Only non-identifying shapes: no raw value or inferred entity type."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return "blank"
    if isinstance(value, (datetime, date)):
        return "date_typed_cell"
    if isinstance(value, str) and value.startswith("="):
        return "formula"
    if isinstance(value, str):
        val = value.strip()
        if re.fullmatch(r"[0-9]{11}", val):
            return "eleven_digit_shape"
        if re.fullmatch(r"[A-Za-z0-9]{16}", val):
            return "sixteen_character_shape_privacy_review"
    return "other_nonblank"



# Finite vocabulary for header clues; exact whole-cell matches only.
# This is not a parser binding and never returns raw cell text.
_HEADER_ALIASES = {
    "name": {"denominazione", "ragione sociale", "denominazione impresa", "impresa",
             "denominazione/ragione sociale", "denominazione / ragione sociale",
             "denominazione ditta", "ragione sociale / denominazione"},
    "identifier": {"codice fiscale", "partita iva", "codice fiscale partita iva",
                   "codice fiscale / partita iva", "c.f.", "p.iva", "c.f./p.iva",
                   "c.f. / p. iva", "codice fiscale/partita iva", "partita iva/codice fiscale",
                   "codice fiscale e partita iva", "c.f. e p.iva", "p. iva"},
    "address": {"sede legale", "indirizzo", "sede"},
    "sector": {"sezione", "settore", "settori", "attività"},
    "application_date": {"data istanza", "data richiesta", "data presentazione istanza",
                         "data di presentazione dell'istanza"},
    "listing_date": {"data iscrizione", "data di iscrizione"},
    "expiry_date": {"data scadenza", "data scadenza iscrizione"},
    "status": {"stato", "esito", "note", "annotazioni"},
}


def header_clues(row):
    clues = set()
    for value in row:
        if isinstance(value, str):
            token = " ".join(value.casefold().split())
            for role, labels in _HEADER_ALIASES.items():
                if token in labels:
                    clues.add(role)
    return clues


def _header_role_columns(row):
    roles = {}
    for i, value in enumerate(row):
        for role in header_clues((value,)):
            roles.setdefault(role, []).append(i)
    return roles


# Preserve the broad legacy role vocabulary. These exact label subtypes
# are independent evidence only: generic address and combined identifiers
# are never assigned a narrower role by position or shape.
_HEADER_SUBTYPES = {
    "registered_office": {"sede legale"},
    "generic_address": {"indirizzo", "sede"},
    "tax_code": {"codice fiscale", "c.f."},
    "vat_number": {"partita iva", "p.iva", "p. iva"},
    "combined_identifier": _HEADER_ALIASES["identifier"] - {
        "codice fiscale", "c.f.", "partita iva", "p.iva", "p. iva"},
}


def header_subtype_columns(row):
    result = {}
    for col, value in enumerate(row):
        if isinstance(value, str):
            token = " ".join(value.casefold().split())
            for subtype, aliases in _HEADER_SUBTYPES.items():
                if token in aliases:
                    result.setdefault(subtype, []).append(col)
    return result


def aligned_header_columns(row):
    """Finite column-role clues, never an approved logical schema."""
    roles = _header_role_columns(row)
    keys = set(roles)
    # The exact Rieti partial role combination was observed in the protected
    # 25-Nov run. Name remains unbound when it has no recognised header.
    partial = {"address", "expiry_date", "identifier", "listing_date", "status"}
    if not (header_row_role(row) or keys == partial):
        return {}
    # Duplicate roles remain explicitly unbound. This diagnostic can count
    # uniquely aligned fields without resolving the repeated header labels.
    return {role: columns[0] for role, columns in roles.items()
            if len(columns) == 1}


def header_row_role(row):
    clues = header_clues(row)
    # A single coincidental word never creates a header.
    return len(clues) >= 3 and "name" in clues and "identifier" in clues


def cached_shape(value):
    if isinstance(value, bool):
        return "other_nonblank"
    if isinstance(value, (int, float)) and 10**10 <= value < 10**11 and value == int(value):
        return "eleven_digit_numeric_shape"
    return cell_shape(value)


def workbook_structure(raw: bytes, *, _review_sparse: bool = False) -> dict:
    """Bound all *actual* worksheet rows/cells even if XLSX dimension tags are absent.

    A missing or misleading declared dimension is a review flag, not licence
    to skip the physical maximum. A declared dimension exceeding a limit still
    fails closed. No worksheet titles, cell values or private locators leave QA.
    """
    if not isinstance(raw, bytes) or not raw.startswith(b"PK") or len(raw) > MAX_BYTES:
        raise ValueError("Not a bounded original XLSX")
    # This alternative is a shape-only diagnostic, not the strict acceptance path.
    geometry = _sparse_review_geometry(raw) if _review_sparse else None
    workbook = load_workbook(BytesIO(raw), read_only=True, data_only=False)
    cached_workbook = None
    try:
        # Excel's data_only view reads stored cached outcomes; it does not
        # evaluate formulae. Never log either formula text or cached values.
        cached_workbook = load_workbook(BytesIO(raw), read_only=True, data_only=True)
        if len(cached_workbook.worksheets) != len(workbook.worksheets):
            raise ValueError("Formula/cache worksheet geometry mismatch")
        if not 1 <= len(workbook.worksheets) <= MAX_SHEETS:
            raise ValueError("Unexpected number of XLSX worksheets")
        if geometry is not None:
            paths = [getattr(ws, '_worksheet_path', None) for ws in workbook.worksheets]
            cached_paths = [getattr(ws, '_worksheet_path', None) for ws in cached_workbook.worksheets]
            if len(set(paths)) != len(paths) or set(paths) != set(geometry) or paths != cached_paths:
                raise ValueError('Sparse review worksheet mapping mismatch')
        sheets = []
        total_cells = 0
        for index, (ws, cached_ws) in enumerate(
                zip(workbook.worksheets, cached_workbook.worksheets), 1):
            declared_rows, declared_cols = ws.max_row, ws.max_column
            if geometry is not None:
                part = geometry[ws._worksheet_path]
                # Ignore dimension hints only for this separate diagnostic, after
                # bounding every encoded coordinate and total rectangular extent.
                ws.reset_dimensions()
                cached_ws.reset_dimensions()
                declared_rows = declared_cols = None
            if ((declared_rows is not None and
                 (not isinstance(declared_rows, int) or declared_rows < 0 or declared_rows > MAX_ROWS))
                    or (declared_cols is not None and
                        (not isinstance(declared_cols, int) or declared_cols < 0 or declared_cols > MAX_COLUMNS))
                    or (declared_rows is not None and declared_cols is not None
                        and declared_rows * declared_cols > MAX_CELLS)):
                raise ValueError("Declared worksheet dimensions exceed safe limits")
            if ws.sheet_state not in ("visible", "hidden", "veryHidden"):
                raise ValueError("Unknown worksheet visibility")
            row_kinds = Counter()
            shapes = Counter()
            row_signals = Counter()
            header_roles = Counter()
            partial_header_combinations = Counter()
            unresolved_multicell_shapes = Counter()
            candidate_row_roles = Counter()
            cached_formula_shapes = Counter()
            header_seen = False
            alignment = {}
            aligned_rows = Counter()
            aligned_field_shapes = Counter()
            ambiguous_header_roles = Counter()
            ambiguous_header_rows = 0
            subtype_alignment = {}
            subtype_column_counts = Counter()
            repeated_subtype_counts = Counter()
            subtype_field_shapes = Counter()
            formula_cache_counts = Counter({
                "formula_cells": 0,
                "formula_cells_with_cache": 0,
                "formula_cells_without_cache": 0,
                "rows_with_cached_formula": 0,
                "rows_with_uncached_formula": 0,
            })
            cached_rows = iter(cached_ws.iter_rows(values_only=True))
            observed_rows = 0
            observed_columns = 0
            for row in ws.iter_rows(values_only=True):
                cached_row = next(cached_rows, None)
                if cached_row is None or len(cached_row) != len(row):
                    raise ValueError("Formula/cache worksheet geometry mismatch")
                observed_rows += 1
                observed_columns = max(observed_columns, len(row))
                total_cells += len(row)
                if (observed_rows > MAX_ROWS or observed_columns > MAX_COLUMNS
                        or total_cells > MAX_CELLS):
                    raise ValueError("Observed worksheet dimensions exceed safe limits")
                present = 0
                row_shape_counts = Counter()
                row_has_cached_formula = False
                row_has_uncached_formula = False
                for value, cached_value in zip(row, cached_row):
                    kind = cell_shape(value)
                    shapes[kind] += 1
                    row_shape_counts[kind] += 1
                    if kind == "formula":
                        formula_cache_counts["formula_cells"] += 1
                        # A value's mere presence is not evidence that Excel
                        # recalculated it, nor that it is semantically correct.
                        has_cache = (cached_value is not None and
                                     (not isinstance(cached_value, str) or
                                      bool(cached_value.strip())))
                        formula_cache_counts[
                            "formula_cells_with_cache" if has_cache
                            else "formula_cells_without_cache"] += 1
                        cached_formula_shapes[cached_shape(cached_value)] += 1
                        row_has_cached_formula |= has_cache
                        row_has_uncached_formula |= not has_cache
                    if kind != "blank":
                        present += 1
                row_kinds["empty" if present == 0 else "single_cell" if present == 1 else "multi_cell"] += 1
                # Separate diagnostic partition; do not change the existing
                # recognised-header or row-role census. Never emit column
                # locators, formula text, cached values or field contents.
                new_alignment = aligned_header_columns(row)
                roles = _header_role_columns(row)
                strong_partial = {"address", "expiry_date", "identifier", "listing_date", "status"}
                candidate_anchor = header_row_role(row) or set(roles) == strong_partial
                if candidate_anchor:
                    alignment = new_alignment
                    subtypes = header_subtype_columns(row)
                    subtype_column_counts.update({k: len(v) for k, v in subtypes.items()})
                    repeated_subtype_counts.update({k: len(v) for k, v in subtypes.items() if len(v) > 1})
                    subtype_alignment = {k: v[0] for k, v in subtypes.items() if len(v) == 1}
                    repeated = {role: len(cols) for role, cols in roles.items() if len(cols) > 1}
                    if repeated:
                        ambiguous_header_rows += 1
                        ambiguous_header_roles.update(repeated)
                    aligned_rows["header_anchor"] += 1
                elif not present:
                    aligned_rows["empty"] += 1
                elif not alignment:
                    aligned_rows["before_anchor"] += 1
                else:
                    aligned_rows["after_anchor"] += 1
                    for role, col in alignment.items():
                        if col >= len(row):
                            aligned_field_shapes[role + ":missing_column"] += 1
                            continue
                        value = cached_row[col] if cell_shape(row[col]) == "formula" else row[col]
                        aligned_field_shapes[role + ":" + cached_shape(value)] += 1
                    for subtype, col in subtype_alignment.items():
                        if col >= len(row):
                            subtype_field_shapes[subtype + ":missing_column"] += 1
                            continue
                        value = cached_row[col] if cell_shape(row[col]) == "formula" else row[col]
                        subtype_field_shapes[subtype + ":" + cached_shape(value)] += 1
                clues = header_clues(row)
                if clues and not header_row_role(row):
                    # Finite vocabulary only: no raw heading, value or row locator.
                    partial_header_combinations["+".join(sorted(clues))] += 1
                if present == 0:
                    candidate_row_roles["empty"] += 1
                elif header_row_role(row):
                    header_seen = True
                    candidate_row_roles["header_clue"] += 1
                    header_roles.update(header_clues(row))
                elif not header_seen:
                    candidate_row_roles["before_recognised_header"] += 1
                    if present >= 2:
                        effective = [cached if cell_shape(v) == "formula" else v
                                     for v, cached in zip(row, cached_row)]
                        unresolved_multicell_shapes["before_header_with_identifier_clue" if any(
                            cached_shape(v) in {"eleven_digit_shape", "eleven_digit_numeric_shape",
                                                "sixteen_character_shape_privacy_review"}
                            for v in effective) else "before_header_without_identifier_clue"] += 1
                elif present < 2:
                    candidate_row_roles["post_header_single_cell"] += 1
                else:
                    effective = [cached if cell_shape(v) == "formula" else v
                                 for v, cached in zip(row, cached_row)]
                    identifier_clue = any(cached_shape(v) in {
                        "eleven_digit_shape", "eleven_digit_numeric_shape",
                        "sixteen_character_shape_privacy_review"} for v in effective)
                    candidate_row_roles[
                        "post_header_multicell_with_identifier_clue" if identifier_clue
                        else "post_header_multicell_without_identifier_clue"] += 1
                    if not identifier_clue:
                        unresolved_multicell_shapes["after_header_without_identifier_clue"] += 1
                formula_cache_counts["rows_with_cached_formula"] += int(row_has_cached_formula)
                formula_cache_counts["rows_with_uncached_formula"] += int(row_has_uncached_formula)
                if present >= 2:
                    # Shape-only evidence for future physical-to-logical review.
                    # These text patterns are NOT confirmed company identifiers
                    # or record boundaries; Excel numeric/formula cells differ.
                    has_11 = row_shape_counts["eleven_digit_shape"] > 0
                    has_16 = row_shape_counts["sixteen_character_shape_privacy_review"] > 0
                    row_signals["multi_cell_with_11_digit_text"] += int(has_11)
                    row_signals["multi_cell_with_16_char_text"] += int(has_16)
                    row_signals["multi_cell_with_both_text_shapes"] += int(has_11 and has_16)
                    row_signals["multi_cell_with_neither_text_shape"] += int(not (has_11 or has_16))
                    row_signals["multi_cell_with_formula"] += int(row_shape_counts["formula"] > 0)
            if next(cached_rows, None) is not None:
                raise ValueError("Formula/cache worksheet geometry mismatch")
            if (formula_cache_counts["formula_cells_with_cache"] +
                    formula_cache_counts["formula_cells_without_cache"] !=
                    formula_cache_counts["formula_cells"]):
                raise ValueError("Formula/cache worksheet geometry mismatch")
            if not observed_rows or not observed_columns:
                if (geometry is not None and observed_rows == 0 and observed_columns == 0
                        and part['encoded_row_elements'] == part['encoded_cell_elements'] == 0):
                    sheets.append({'sheet_index': index, 'visibility': ws.sheet_state,
                                   'physical_rows': 0, 'physical_columns': 0,
                                   'row_shapes': {}, 'empty_encoded_part': True})
                    continue
                raise ValueError("Empty physical worksheet")
            if geometry is not None and (observed_rows != part['greatest_encoded_row'] or
                                         observed_columns != part['greatest_encoded_column']):
                raise ValueError('Sparse review physical extent mismatch')
            if declared_rows is not None and observed_rows != declared_rows:
                raise ValueError("Declared worksheet row count mismatch")
            if declared_cols is not None and observed_columns > declared_cols:
                raise ValueError("Observed worksheet exceeds declared columns")
            if sum(aligned_rows.values()) != observed_rows:
                raise ValueError("Unreconciled aligned header diagnostic")
            if sum(candidate_row_roles.values()) != observed_rows:
                raise ValueError("Unreconciled row-role clues")
            sheets.append({
                "sheet_index": index,
                "visibility": ws.sheet_state,
                "physical_rows": observed_rows,
                "physical_columns": observed_columns,
                "declared_dimensions_present": declared_rows is not None and declared_cols is not None,
                "row_shapes": dict(row_kinds),
                "row_signals": dict(row_signals),
                "row_role_clues_not_record_census": dict(candidate_row_roles),
                "recognised_header_role_counts": dict(header_roles),
                "aligned_rows_not_record_census": dict(aligned_rows),
                "aligned_field_shapes_not_values": dict(aligned_field_shapes),
                "ambiguous_header_rows": ambiguous_header_rows,
                "header_subtype_column_clues": dict(subtype_column_counts),
                "repeated_header_subtype_columns_unbound": dict(repeated_subtype_counts),
                "header_subtype_field_shapes_not_values": dict(subtype_field_shapes),
                "ambiguous_header_role_column_occurrences": dict(ambiguous_header_roles),
                "partial_header_role_combinations": dict(partial_header_combinations),
                "unresolved_multicell_shape_counts": dict(unresolved_multicell_shapes),
                "cached_formula_value_shapes": dict(cached_formula_shapes),
                "formula_cache_counts": dict(formula_cache_counts),
                "cell_shapes": dict(shapes),
            })
        if not any(s["row_shapes"].get("multi_cell", 0) for s in sheets):
            raise ValueError("No multi-cell rows for source census")
        result = {"worksheets": sheets, "sheet_count": len(sheets),
                  "physically_scanned_cells": total_cells}
        if geometry is not None:
            result.update(diagnostic_only=True, record_census=False,
                          source_edition_approved=False, privacy_approved=False,
                          public_release_eligible=False)
        return result
    finally:
        workbook.close()
        if cached_workbook is not None:
            cached_workbook.close()



# Diagnostic-only limits, independent of the release parser's stricter
# physical worksheet acceptance bounds. Never use these to approve a source.
MAX_COORDINATE_XML_BYTES = 24_000_000
MAX_TOTAL_COORDINATE_XML_BYTES = 48_000_000
MAX_COORDINATE_CELL_ELEMENTS = 600_000
MAX_COORDINATE_ROW_ELEMENTS = 150_000
_CELL_REFERENCE = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,6})\Z")


def _coordinate_numbers(value: str) -> tuple[int, int]:
    """Decode a cell reference, without returning or logging the locator."""
    match = _CELL_REFERENCE.fullmatch(value)
    if match is None:
        raise ValueError("Invalid worksheet coordinate metadata")
    column = 0
    for letter in match.group(1):
        column = column * 26 + ord(letter) - ord("A") + 1
    row = int(match.group(2))
    if not 1 <= column <= 16384 or not 1 <= row <= 1048576:
        raise ValueError("Invalid worksheet coordinate metadata")
    return row, column


def workbook_coordinate_diagnostic(raw: bytes) -> dict:
    """Inspect only bounded XLSX worksheet XML *geometry*, not its values.

    This is for reviewing unexpectedly large declared XLSX dimensions: XML
    encoded cell/row tags are not business records, and sparse formatting can
    make worksheet declared dimensions larger than actual semantic content.
    No source cell strings, individual coordinates, sheet names or XML paths
    are included in output. No published/source approval can result.
    """
    if not isinstance(raw, bytes) or not raw.startswith(b"PK") or len(raw) > MAX_BYTES:
        raise ValueError("Not a bounded original XLSX")
    parts = []
    total_xml_bytes = 0
    with ZipFile(BytesIO(raw)) as archive:
        sheet_members = [item for item in archive.infolist()
                         if re.fullmatch(r"xl/worksheets/sheet[0-9]+\.xml", item.filename)]
        if not 1 <= len(sheet_members) <= MAX_SHEETS:
            raise ValueError("Unexpected worksheet XML part count")
        for item in sheet_members:
            total_xml_bytes += item.file_size
            if (item.file_size > MAX_COORDINATE_XML_BYTES or
                    total_xml_bytes > MAX_TOTAL_COORDINATE_XML_BYTES):
                raise ValueError("Worksheet XML exceeds diagnostic limits")
            counters = {"encoded_row_elements": 0, "encoded_cell_elements": 0,
                        "cells_without_coordinates": 0, "rows_without_coordinates": 0,
                        "greatest_encoded_row": 0, "greatest_encoded_column": 0,
                        "declared_rows": None, "declared_columns": None,
                        "out_of_policy_explicit_row_elements": 0,
                        "out_of_policy_cell_elements": 0,
                        "out_of_policy_cell_with_payload_marker": 0,
                        "out_of_policy_cell_without_payload_marker": 0,
                        "out_of_policy_formula_cell_elements": 0,
                        "unlocated_cell_with_payload_marker": 0,
                        "greatest_payload_marker_row": 0,
                        "greatest_payload_marker_column": 0,
                        "encoded_cells_with_payload_marker": 0,
                        "encoded_cells_without_payload_marker": 0,
                        "explicit_tail_rows_without_cells": 0,
                        "explicit_tail_rows_format_only": 0,
                        "explicit_tail_rows_with_cells": 0,
                        "explicit_tail_rows_with_unrecognised_attributes": 0,
                        "cells_outside_row": 0,
                        "cell_row_coordinate_conflicts": 0}
            feature_counts = Counter()
            merge_ranges = []
            # Finite feature names only; XML attributes/values and unknown tag
            # names are never emitted. Presence requires a separate review.
            noncell_features = {"mergeCell", "drawing", "legacyDrawing",
                                "legacyDrawingHF", "hyperlink", "tablePart",
                                "oleObject", "control", "extLst",
                                "dataValidation", "conditionalFormatting"}
            row_format_attributes = {"r", "s", "customFormat", "ht", "customHeight",
                                     "hidden", "outlineLevel", "collapsed", "thickTop",
                                     "thickBot", "spans", "ph"}
            current_row = None
            parser = expat.ParserCreate(namespace_separator="}")
            # Presence of an XLSX value/formula/inline-string XML element is
            # only a *potential* data marker, not an interpreted cell value.
            # Keep no cell strings, references or individual locations.
            current_cell = None

            def prohibit_doctype(*_args):
                raise ValueError("Prohibited worksheet XML doctype")

            def start_element(name, attributes):
                nonlocal current_cell, current_row
                tag = name.rsplit("}", 1)[-1]
                if current_row is not None and tag != "row":
                    current_row["has_child_elements"] = True
                if tag in noncell_features:
                    feature_counts[tag] += 1
                if tag == "mergeCell":
                    # Retain geometry only in memory; no range is emitted.
                    reference = attributes.get("ref", "")
                    try:
                        endpoints = reference.split(":")
                        if len(reference) > 30 or len(endpoints) != 2:
                            raise ValueError("Invalid merge range")
                        first, last = map(_coordinate_numbers, endpoints)
                        if first[0] > last[0] or first[1] > last[1]:
                            raise ValueError("Invalid merge range")
                        merge_ranges.append((first, last))
                    except ValueError:
                        merge_ranges.append(None)
                    if len(merge_ranges) > MAX_COORDINATE_ROW_ELEMENTS:
                        raise ValueError("Worksheet XML exceeds diagnostic limits")
                if tag == "dimension":
                    reference = attributes.get("ref", "")
                    if len(reference) > 30:
                        raise ValueError("Invalid worksheet coordinate metadata")
                    declared_row, declared_column = _coordinate_numbers(
                        reference.split(":")[-1])
                    counters["declared_rows"] = declared_row
                    counters["declared_columns"] = declared_column
                elif tag == "row":
                    if current_row is not None:
                        raise ValueError("Invalid worksheet coordinate metadata")
                    current_row = {"row": None, "cells": 0,
                                   "has_child_elements": False,
                                   "has_nonwhitespace_text": False,
                                   "unrecognised_attributes": bool(
                                       set(attributes) - row_format_attributes)}
                    counters["encoded_row_elements"] += 1
                    if counters["encoded_row_elements"] > MAX_COORDINATE_ROW_ELEMENTS:
                        raise ValueError("Worksheet XML exceeds diagnostic limits")
                    explicit_row = attributes.get("r")
                    if explicit_row is None:
                        counters["rows_without_coordinates"] += 1
                    else:
                        if not re.fullmatch(r"[1-9][0-9]{0,6}", explicit_row):
                            raise ValueError("Invalid worksheet coordinate metadata")
                        row_number = int(explicit_row)
                        current_row["row"] = row_number
                        if row_number > 1048576:
                            raise ValueError("Invalid worksheet coordinate metadata")
                        counters["greatest_encoded_row"] = max(
                            counters["greatest_encoded_row"], row_number)
                        if row_number > MAX_ROWS:
                            counters["out_of_policy_explicit_row_elements"] += 1
                elif tag == "c":
                    if current_cell is not None:
                        raise ValueError("Invalid worksheet coordinate metadata")
                    counters["encoded_cell_elements"] += 1
                    if counters["encoded_cell_elements"] > MAX_COORDINATE_CELL_ELEMENTS:
                        raise ValueError("Worksheet XML exceeds diagnostic limits")
                    reference = attributes.get("r")
                    coordinates = None
                    if reference is None:
                        counters["cells_without_coordinates"] += 1
                    else:
                        row, column = _coordinate_numbers(reference)
                        coordinates = (row, column)
                        if (current_row is not None and current_row["row"] is not None
                                and current_row["row"] != row):
                            counters["cell_row_coordinate_conflicts"] += 1
                        counters["greatest_encoded_row"] = max(
                            counters["greatest_encoded_row"], row)
                        counters["greatest_encoded_column"] = max(
                            counters["greatest_encoded_column"], column)
                    if current_row is None:
                        counters["cells_outside_row"] += 1
                    else:
                        current_row["cells"] += 1
                    current_cell = {"coordinates": coordinates,
                                    "potential_payload_marker": False,
                                    "formula_marker": False}
                elif current_cell is not None and tag in ("v", "f", "is"):
                    # Never inspect, retain or print element text or values.
                    current_cell["potential_payload_marker"] = True
                    if tag == "f":
                        current_cell["formula_marker"] = True

            def end_element(name):
                nonlocal current_cell, current_row
                tag = name.rsplit("}", 1)[-1]
                if tag == "row":
                    if current_row is None or current_cell is not None:
                        raise ValueError("Invalid worksheet coordinate metadata")
                    if current_row["row"] is not None and current_row["row"] > MAX_ROWS:
                        counters["explicit_tail_rows_with_cells" if current_row["cells"]
                                 else "explicit_tail_rows_without_cells"] += 1
                        counters["explicit_tail_rows_with_unrecognised_attributes"] += int(
                            current_row["unrecognised_attributes"])
                        # A cell-free row is not necessarily a formatting
                        # marker: establish absence of other elements and text.
                        if (not current_row["cells"] and
                                not current_row["has_child_elements"] and
                                not current_row["has_nonwhitespace_text"] and
                                not current_row["unrecognised_attributes"]):
                            counters["explicit_tail_rows_format_only"] += 1
                    current_row = None
                    return
                if tag != "c":
                    return
                if current_cell is None:
                    raise ValueError("Invalid worksheet coordinate metadata")
                coordinates = current_cell["coordinates"]
                marked = current_cell["potential_payload_marker"]
                counters["encoded_cells_with_payload_marker" if marked
                         else "encoded_cells_without_payload_marker"] += 1
                if coordinates is None:
                    if marked:
                        counters["unlocated_cell_with_payload_marker"] += 1
                else:
                    row, column = coordinates
                    if marked:
                        counters["greatest_payload_marker_row"] = max(
                            counters["greatest_payload_marker_row"], row)
                        counters["greatest_payload_marker_column"] = max(
                            counters["greatest_payload_marker_column"], column)
                    if row > MAX_ROWS or column > MAX_COLUMNS:
                        counters["out_of_policy_cell_elements"] += 1
                        counters["out_of_policy_cell_with_payload_marker" if marked
                                 else "out_of_policy_cell_without_payload_marker"] += 1
                        if current_cell["formula_marker"]:
                            counters["out_of_policy_formula_cell_elements"] += 1
                current_cell = None

            def character_data(data):
                if (current_row is not None and current_row["row"] is not None and
                        current_row["row"] > MAX_ROWS and data.strip()):
                    current_row["has_nonwhitespace_text"] = True

            parser.StartElementHandler = start_element
            parser.EndElementHandler = end_element
            parser.CharacterDataHandler = character_data
            parser.StartDoctypeDeclHandler = prohibit_doctype
            consumed = 0
            with archive.open(item, "r") as stream:
                while True:
                    chunk = stream.read(65536)
                    if not chunk:
                        break
                    consumed += len(chunk)
                    if consumed > MAX_COORDINATE_XML_BYTES:
                        raise ValueError("Worksheet XML exceeds diagnostic limits")
                    parser.Parse(chunk, False)
                parser.Parse(b"", True)
            if (counters["encoded_cells_with_payload_marker"] +
                    counters["encoded_cells_without_payload_marker"] !=
                    counters["encoded_cell_elements"] or
                    counters["explicit_tail_rows_with_cells"] +
                    counters["explicit_tail_rows_without_cells"] !=
                    counters["out_of_policy_explicit_row_elements"]):
                raise ValueError("Invalid worksheet coordinate metadata")
            merge_review = Counter()
            for bounds in merge_ranges:
                if bounds is None:
                    merge_review["malformed"] += 1
                    continue
                _, last = bounds
                if last[0] > MAX_ROWS or last[1] > MAX_COLUMNS:
                    merge_review["outside_policy"] += 1
                elif (last[0] > counters["greatest_payload_marker_row"] or
                      last[1] > counters["greatest_payload_marker_column"]):
                    merge_review["within_policy_beyond_payload_extent"] += 1
                else:
                    merge_review["within_payload_extent"] += 1
            if sum(merge_review.values()) != feature_counts["mergeCell"]:
                raise ValueError("Invalid worksheet coordinate metadata")
            parts.append({"xml_part_index": len(parts) + 1, **counters,
                          "noncell_feature_clues": dict(feature_counts),
                          "merge_range_review": dict(merge_review)})
    return {"diagnostic_only": True, "record_census": False,
            "source_edition_approved": False, "privacy_approved": False,
            "xml_parts": parts}


def _sparse_review_geometry(raw: bytes) -> dict:
    """Prove bounded actual coordinates before the alternative shape-only scan."""
    report = workbook_coordinate_diagnostic(raw)
    with ZipFile(BytesIO(raw)) as archive:
        names = [i.filename for i in archive.infolist()
                 if re.fullmatch(r"xl/worksheets/sheet[0-9]+\.xml", i.filename)]
    parts = report["xml_parts"]
    if len(names) != len(parts) or len(set(names)) != len(names):
        raise ValueError("Sparse review worksheet mapping mismatch")
    total_extent = 0
    for part in parts:
        if any(part[k] for k in ("cells_without_coordinates", "rows_without_coordinates",
                                 "out_of_policy_explicit_row_elements",
                                 "out_of_policy_cell_elements", "unlocated_cell_with_payload_marker")):
            raise ValueError("Sparse review coordinates exceed safe bounds")
        total_extent += part["greatest_encoded_row"] * part["greatest_encoded_column"]
        if (part["greatest_encoded_row"] > MAX_ROWS or
                part["greatest_encoded_column"] > MAX_COLUMNS or total_extent > MAX_CELLS):
            raise ValueError("Sparse review coordinates exceed safe bounds")
    return dict(zip(names, parts))


# Whitelist error text from this module only; never output library exception
# strings, potentially containing source cells or archive coordinates.
SAFE_STRUCTURE_ERROR_CODES = {
    "Not a bounded original XLSX": "invalid_or_oversized_xlsx",
    "Unexpected number of XLSX worksheets": "unexpected_sheet_count",
    "Declared worksheet dimensions exceed safe limits": "declared_dimensions_out_of_bounds",
    "Observed worksheet dimensions exceed safe limits": "physical_scan_bounds_exceeded",
    "Unknown worksheet visibility": "unexpected_visibility",
    "Empty physical worksheet": "empty_sheet",
    "Declared worksheet row count mismatch": "dimension_row_conflict",
    "Observed worksheet exceeds declared columns": "dimension_column_conflict",
    "No multi-cell rows for source census": "no_multi_cell_rows",
    "Formula/cache worksheet geometry mismatch": "formula_cache_geometry_mismatch",
    "Original failed exact size or digest check": "remote_byte_identity_mismatch",
    "Unexpected worksheet XML part count": "unexpected_worksheet_xml_parts",
    "Worksheet XML exceeds diagnostic limits": "diagnostic_xml_bounds_exceeded",
    "Invalid worksheet coordinate metadata": "invalid_coordinate_metadata",
    "Prohibited worksheet XML doctype": "prohibited_xml_doctype",
    "Sparse review worksheet mapping mismatch": "sparse_review_mapping_mismatch",
    "Sparse review coordinates exceed safe bounds": "sparse_review_bounds_exceeded",
    "Sparse review physical extent mismatch": "sparse_review_extent_mismatch",
}


def brescia_family_content_review(raw: bytes, population: str) -> dict:
    """Independent finite row-role census for the current rejected Brescia pair.

    Compare the already-reviewed family layout, without running its frozen
    September parser or transferring its old counts, dates or row exceptions.
    A census clue never approves a record, a date, an identity or privacy.
    """
    from white_list_archive.parsers.brescia_openxml import (
        _EXPECTED_SECTIONS, _EXPECTED_LISTED_SHEETS, _EXPECTED_APPLICANT_SHEETS,
        _listed_company_signal, _strict_identifiers, _source_date,
        _STANDARD_UPDATE, _REVIEWED_NEUTRAL_UPDATE,
    )

    if population not in {"listed", "applicant"}:
        raise ValueError("Unknown population")
    geometry = _sparse_review_geometry(raw)
    book = load_workbook(BytesIO(raw), read_only=True, data_only=False)
    try:
        paths = [getattr(ws, "_worksheet_path", None) for ws in book.worksheets]
        if len(set(paths)) != len(paths) or set(paths) != set(geometry):
            raise ValueError("Sparse review worksheet mapping mismatch")
        expected = (_EXPECTED_LISTED_SHEETS if population == "listed"
                    else _EXPECTED_APPLICANT_SHEETS)
        result = {
            "diagnostic_only": True, "record_census_approved": False,
            "official_edition_date_approved": False, "privacy_approved": False,
            "public_release_eligible": False,
            "sheet_order_matches_reviewed_family": book.sheetnames == expected,
            "zero_row_cell_auxiliary_parts": sum(
                geometry[p]["encoded_row_elements"] ==
                geometry[p]["encoded_cell_elements"] == 0 for p in paths[1:]),
        }
        if not result["sheet_order_matches_reviewed_family"]:
            return result
        ws = book.worksheets[0]
        part = geometry[paths[0]]
        ws.reset_dimensions()
        section_re = re.compile(r"sezione\s*(i{1,3}|iv|v|vi{0,3}|ix|x)", re.I)
        sections, headers, activity_matches = Counter(), Counter(), Counter()
        partition, candidate_by_section, fields = Counter(), Counter(), Counter()
        residuals, semantic_clues = Counter(), Counter()
        residual_signatures, name_shift_signatures = [], []
        section = None
        columns = {}
        activity_seen = False
        physical_rows, physical_cols, scanned_cells = 0, 0, 0
        for row in ws.iter_rows(values_only=True):
            physical_rows += 1
            physical_cols = max(physical_cols, len(row))
            scanned_cells += len(row)
            if (physical_rows > MAX_ROWS or physical_cols > MAX_COLUMNS or
                    scanned_cells > MAX_CELLS):
                raise ValueError("Observed worksheet dimensions exceed safe limits")
            values = ["" if v is None else " ".join(str(v).split()) for v in row]
            folded = [v.casefold() for v in values]

            def remember_residual(kind):
                residuals[kind] += 1
                # Ordered aggregate only; never return a row, its locator or a
                # per-row hash. Keep the candidate's actual values in memory.
                signature = [physical_rows, section, kind, values]
                residual_signatures.append(signature)
                if kind == "missing_name:family_shift_shape":
                    name_shift_signatures.append(signature)

            if not any(values):
                partition["empty"] += 1
                continue
            if any(cell_shape(v) == "formula" for v in row):
                partition["formula_row_requires_review"] += 1
                # A formula in a possible heading cannot establish an anchor.
                columns = {}
                continue
            markers = [m.group(1).upper() for v in values
                       if (m := section_re.fullmatch(v))]
            if population == "listed" and markers:
                columns = {}
                activity_seen = False
                if len(markers) == 1 and markers[0] in _EXPECTED_SECTIONS:
                    section = markers[0]
                    sections[section] += 1
                    partition["section_marker"] += 1
                else:
                    section = None
                    partition["ambiguous_section_marker"] += 1
                continue
            if any("ragione sociale" in v for v in folded):
                predicates = {
                    "name": lambda v: "ragione sociale" in v,
                    "office": lambda v: "sede legale" in v or (
                        population == "applicant" and v == "sede"),
                    "identifier": lambda v: "codice fiscale" in v or "partita iva" in v,
                }
                if population == "listed":
                    predicates.update({
                        "listing_date": lambda v: "data iscrizione" in v or "data di iscrizione" in v,
                        "expiry_date": lambda v: "data scadenza" in v or "data di scadenza" in v,
                        "update": lambda v: "aggiornamento" in v,
                    })
                else:
                    predicates.update({
                        "activity": lambda v: "attivit" in v or "settore" in v,
                        "application_date": lambda v: "data" in v and any(
                            t in v for t in ("istanza", "presentazione", "richiesta")),
                    })
                hits = {k: [i for i, v in enumerate(folded) if pred(v)]
                        for k, pred in predicates.items()}
                columns = {}
                if (all(len(v) == 1 for v in hits.values()) and
                        len({v[0] for v in hits.values()}) == len(hits) and
                        (population == "applicant" or (section and activity_seen))):
                    columns = {k: v[0] for k, v in hits.items()}
                    headers[section if population == "listed" else "applicant"] += 1
                    partition["unambiguous_family_header"] += 1
                else:
                    partition["header_requires_review"] += 1
                continue
            if not columns:
                if (population == "listed" and section and
                        _EXPECTED_SECTIONS[section].casefold() in folded):
                    activity_seen = True
                    activity_matches[section] += 1
                    partition["exact_activity_heading"] += 1
                else:
                    partition["unbound_nonempty"] += 1
                    remember_residual("unbound:company_signal" if _listed_company_signal(values)
                                      else "unbound:no_company_signal")
                continue
            present = {role: bool(values[i]) if i < len(values) else False
                       for role, i in columns.items()}
            for role, value in present.items():
                fields[role + (":present" if value else ":blank")] += 1
            # Field-level review is source-only. The previous edition's
            # approved exceptions and status assignments do not transfer.
            def role_value(role):
                index = columns[role]
                return row[index] if index < len(row) else None

            raw_identifier = values[columns["identifier"]] if present["identifier"] else ""
            identifiers = _strict_identifiers(raw_identifier)
            semantic_clues["identifier:" + ("blank" if not raw_identifier else
                            "raw_only" if not identifiers else
                            "single_exact_token" if len(identifiers) == 1 else
                            "multiple_exact_tokens")] += 1
            date_roles = ("listing_date", "expiry_date") if population == "listed" else ("application_date",)
            for role in date_roles:
                if not present[role]:
                    semantic_clues[role + ":blank"] += 1
                    continue
                try:
                    _source_date(role_value(role), reviewed_malformed=frozenset(), allow_blank=False)
                    semantic_clues[role + ":calendar_valid"] += 1
                except (RuntimeError, ValueError, TypeError):
                    semantic_clues[role + ":requires_review"] += 1
            if population == "listed":
                update = values[columns["update"]] if present["update"] else ""
                semantic_clues["update:" + ("blank" if not update else
                                "reviewed_family_phrase" if update.casefold() == _STANDARD_UPDATE.casefold() else
                                "reviewed_family_neutral_marker" if update == _REVIEWED_NEUTRAL_UPDATE else
                                "unrecognised")] += 1
            if not present["name"]:
                partition["anchored_missing_name"] += 1
                fields["missing_name:first_column_present"] += int(bool(values[0]))
                if population == "listed" and not _listed_company_signal(values):
                    remember_residual("missing_name:no_company_signal")
                elif (population == "listed" and columns["name"] == 2 and
                      bool(values[0]) and (len(values) < 2 or not values[1]) and
                      present["identifier"] and present["listing_date"] and
                      present["expiry_date"]):
                    remember_residual("missing_name:family_shift_shape")
                else:
                    remember_residual("missing_name:other_requires_review")
            elif not present["identifier"] or (
                    population == "listed" and not (
                        present["listing_date"] and present["expiry_date"])) or (
                    population == "applicant" and not present["activity"]):
                partition["anchored_incomplete_fields"] += 1
                required = (("identifier", "listing_date", "expiry_date") if population == "listed"
                            else ("identifier", "activity"))
                remember_residual("incomplete:" + "+".join(role for role in required
                                                           if not present[role]))
            else:
                partition["anchored_complete_field_presence"] += 1
                candidate_by_section[section if population == "listed" else "applicant"] += 1
        if (physical_rows != part["greatest_encoded_row"] or
                physical_cols != part["greatest_encoded_column"] or
                sum(partition.values()) != physical_rows):
            raise ValueError("Sparse review physical extent mismatch")
        if sum(residuals.values()) != sum(partition[k] for k in (
                "anchored_missing_name", "anchored_incomplete_fields", "unbound_nonempty")):
            raise ValueError("Sparse review physical extent mismatch")
        if len(residual_signatures) != sum(residuals.values()):
            raise ValueError("Sparse review physical extent mismatch")
        if len(name_shift_signatures) != residuals["missing_name:family_shift_shape"]:
            raise ValueError("Sparse review physical extent mismatch")
        # These are new diagnostic fingerprints, not the September parser's
        # reviewed exception signatures or a basis for automatic approval.
        # Suppress single-row hashes, and bind the digest to the source bytes.
        def aggregate_signature(rows, kind):
            if len(rows) < 2:
                return None
            payload = ["brescia-residual-review-v1", sha256(raw).hexdigest(),
                       population, kind, rows]
            return sha256(json.dumps(payload, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()

        result.update(
            physical_rows=physical_rows, physical_columns=physical_cols,
            ordered_residual_review_sha256=aggregate_signature(residual_signatures, "all"),
            ordered_family_shift_review_sha256=aggregate_signature(name_shift_signatures, "shift"),
            residual_layout_clues_not_dispositions=dict(residuals),
            anchored_semantic_clues_not_approval=dict(semantic_clues),
            row_partition=dict(partition), section_marker_counts=dict(sections),
            exact_activity_heading_counts=dict(activity_matches),
            unique_family_header_counts=dict(headers),
            anchored_complete_field_presence_by_scope=dict(candidate_by_section),
            anchored_field_presence=dict(fields),
        )
        return result
    finally:
        book.close()


def audit(store: EvidenceStore, pins: dict = PINS) -> dict:
    results = []
    for authority, pair in pins.items():
        if {p for p, _, _ in pair} != {"listed", "applicant"}:
            raise ValueError("Source pair completeness required")
        for population, digest, expected_bytes in pair:
            entry = {"authority": authority, "population": population,
                     "original_sha256": digest, "expected_bytes": expected_bytes}
            try:
                raw = store.read_digest_verified(digest)
                if len(raw) != expected_bytes or sha256(raw).hexdigest() != digest:
                    raise ValueError("Original failed exact size or digest check")
                entry["original_bytes_readback_verified"] = True
                entry["physical_workbook_structure"] = workbook_structure(raw)
            except Exception as exc:
                entry["error_type"] = type(exc).__name__
                entry["review_code"] = SAFE_STRUCTURE_ERROR_CODES.get(
                    str(exc), "unclassified_library_or_archive_failure")
                # Diagnostic is read-only and cannot override rejected structure.
                # Attempt only on exact R2 originals with a structural geometry
                # rejection. Empty auxiliary sheets are a possibility, not a
                # conclusion: diagnose all XML parts without accepting any.
                if (entry.get("original_bytes_readback_verified") is True and
                        entry["review_code"] in {"declared_dimensions_out_of_bounds", "empty_sheet"}):
                    try:
                        entry["redacted_coordinate_diagnostic"] = (
                            workbook_coordinate_diagnostic(raw))
                        try:
                            entry["redacted_sparse_shape_review"] = workbook_structure(
                                raw, _review_sparse=True)
                            # Do not transfer a prior edition's census. This
                            # follow-up is restricted to the exact December pair.
                            if (authority == "brescia" and
                                    (population, digest, expected_bytes) in
                                    DECEMBER_WORKBOOK_PINS["brescia"]):
                                try:
                                    entry["redacted_brescia_family_content_review"] = (
                                        brescia_family_content_review(raw, population))
                                except Exception as family_exc:
                                    entry["brescia_family_review_code"] = SAFE_STRUCTURE_ERROR_CODES.get(
                                        str(family_exc), "unclassified_family_review_failure")
                        except Exception as sparse_exc:
                            entry["sparse_review_code"] = SAFE_STRUCTURE_ERROR_CODES.get(
                                str(sparse_exc), "unclassified_sparse_review_failure")
                            if (authority == "vicenza" and population == "applicant" and
                                    (population, digest, expected_bytes) == DEC04_VICENZA_PINS[1]):
                                try:
                                    entry["redacted_vicenza_bounded_applicant_review"] = (
                                        _vicenza_current_applicant_readback(raw))
                                except Exception:
                                    entry["vicenza_bounded_applicant_review_code"] = (
                                        "pinned_applicant_geometry_not_reconciled")
                    except Exception as diagnostic_exc:
                        entry["coordinate_diagnostic_code"] = SAFE_STRUCTURE_ERROR_CODES.get(
                            str(diagnostic_exc), "unclassified_diagnostic_failure")
            results.append(entry)
    return {"review_only": True, "source_edition_approved": False,
            "listed_applicant_semantics_approved": False,
            "privacy_approved": False, "public_release_eligible": False,
            "source_bytes_verified": sum(r.get("original_bytes_readback_verified") is True for r in results),
            "originals_verified": sum("physical_workbook_structure" in r for r in results),
            "originals_expected": len(results), "results": results}


# Separate exact PDF alternatives; preserve the old workbook audit and bounds.
NOVARA_PDF_PINS = (
    ("listed", "68bf14d684b39e04a434b56fbab239ad43de7a25f1ebc3113d04be4838c1d315", 1071220),
    ("applicant", "48a287404d1a4cd9824c5b7b2d4f9f9f460719df39d9e0339db2f6b203a8f4c7", 875632),
)
NOVARA_PDF_ROBOT_REVISION = "29c42da64d4d4f97725da4c2509ed8fafd08b981"
_PDF_EDITION_CUE = re.compile(
    r"\b(?:aggiornat[oaie]|aggiornamento|situazione)\s+(?:al|del|alla data del)\s+"
    r"(\d{1,2}[/.-]\d{1,2}[/.-]20\d{2})\b", re.I)
_PDF_POPULATION_CUES = {
    "listed": re.compile(r"\b(?:imprese|ditte|elenco)\b.{0,100}\biscritt[ei]\b", re.I),
    "applicant": re.compile(r"\b(?:richiest[ae]|richiedenti|istanze)\b", re.I),
}


def novara_pdf_pages(pages, population, *, authority="novara"):
    """Independent physical PDF census; date labels only, never record values."""
    if population not in _PDF_POPULATION_CUES:
        raise ValueError("Unknown population")
    if authority not in {"novara", "nuoro", "reggio calabria", "catanzaro", "agrigento"}:
        raise ValueError("Unknown reviewed authority")
    counts, widths, shapes, dates = Counter(), Counter(), Counter(), Counter()
    anchor_counts, aligned_shapes, residual_alignment = Counter(), Counter(), Counter()
    for page in pages:
        counts["pages"] += 1
        if counts["pages"] > 250 or not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("PDF page bounds")
        header = page.crop((0, 0, page.width, page.height * .18)).extract_text() or ""
        if len(header) > 250000:
            raise ValueError("PDF header bounds")
        counts["authority_header_cue_pages"] += bool(re.search(r"\bprefettura\s+(?:di\s+)?" + re.escape(authority) + r"\b", header, re.I))
        counts["population_header_cue_pages"] += bool(_PDF_POPULATION_CUES[population].search(header))
        page_dates = set()
        for match in _PDF_EDITION_CUE.finditer(header):
            try:
                day, month, year = map(int, re.split(r"[/.-]", match.group(1)))
                page_dates.add(date(year, month, day).isoformat())
            except ValueError:
                counts["invalid_labelled_date_clues"] += 1
        dates.update(page_dates)
        tables = page.find_tables()
        counts["tables"] += len(tables)
        counts["tableless_pages"] += not tables
        for table in tables:
            # Never inherit a guessed layout across table boundaries.
            alignment = {}
            for row in table.extract():
                counts["physical_rows"] += 1
                counts["physical_cells"] += len(row)
                if counts["physical_rows"] > 20000 or counts["physical_cells"] > 200000:
                    raise ValueError("PDF census bounds")
                widths[str(len(row))] += 1
                flags = row_shape_clues(row)
                shapes.update(key for key, flag in flags.items() if flag)
                if flags["header_like_rows"] or header_row_role(row):
                    alignment = aligned_header_columns(row) if header_row_role(row) else {}
                    anchor_counts["header_rows"] += 1
                    if {"name", "identifier"} <= alignment.keys():
                        anchor_counts["name_identifier_bound_headers"] += 1
                    else:
                        anchor_counts["unbound_headers"] += 1
                elif not flags["empty_table_rows"]:
                    if not {"name", "identifier"} <= alignment.keys() or max(alignment.values()) >= len(row):
                        residual_alignment["no_complete_table_local_anchor"] += 1
                    else:
                        residual_alignment["aligned_nonheader_rows"] += 1
                        for role, column in alignment.items():
                            aligned_shapes[f"{role}:{cell_shape(row[column])}"] += 1
                        name_present = cell_shape(row[alignment["name"]]) != "blank"
                        identifier_shape = cell_shape(row[alignment["identifier"]])
                        if name_present and identifier_shape in {"eleven_digit_shape", "sixteen_character_shape_privacy_review"}:
                            residual_alignment["name_and_identifier_shape"] += 1
                        elif name_present:
                            residual_alignment["name_without_standard_identifier_shape"] += 1
                        else:
                            residual_alignment["missing_name_in_aligned_row"] += 1
                # Mutually exclusive physical categories; never imply logical records.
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
    if not counts["pages"] or not counts["physical_rows"]:
        raise ValueError("No physical census")
    buckets = ("blank_rows", "header_shape_rows", "single_cell_rows",
               "multicell_identifier_shape_rows", "unresolved_multicell_rows")
    if sum(counts[k] for k in buckets) != counts["physical_rows"]:
        raise ValueError("Unreconciled census")
    return {"counts": dict(counts), "widths": dict(widths),
            "row_shape_clues": dict(shapes), "labelled_header_date_clues": dict(dates),
            "table_local_header_alignment_counts": dict(anchor_counts),
            "aligned_field_shapes_not_values": dict(aligned_shapes),
            "aligned_row_review_counts_not_logical_census": dict(residual_alignment),
            "logical_record_census_approved": False, "official_edition_date_approved": False}


def novara_pdf_profile(raw, population, *, authority="novara"):
    if not isinstance(raw, bytes) or not raw.startswith(b"%PDF-") or len(raw) > 2000000:
        raise ValueError("Invalid bounded PDF")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return novara_pdf_pages(pdf.pages, population, authority=authority)


def audit_novara_pdfs(store, *, pins=NOVARA_PDF_PINS, scanner=novara_pdf_profile):
    if len(pins) != 2 or {p[0] for p in pins} != {"listed", "applicant"}:
        raise ValueError("Exact pair required")
    results = []
    for population, digest, size in pins:
        entry = {"population": population, "original_sha256": digest,
                 "expected_bytes": size, "source_bytes_verified": False}
        try:
            raw = store.read_digest_verified(digest)
            if len(raw) != size or sha256(raw).hexdigest() != digest:
                raise ValueError("Original identity mismatch")
            entry["source_bytes_verified"] = True
            entry["physical_pdf_profile"] = scanner(raw, population)
        except Exception as exc:
            entry["error_type"] = type(exc).__name__
            entry["review_code"] = "source_only_review_incomplete"
        results.append(entry)
    return {"scope": "novara_pdf_alternatives_source_only", "robot_revision": NOVARA_PDF_ROBOT_REVISION,
            "originals_expected": 2, "originals_sha_verified": sum(x["source_bytes_verified"] for x in results),
            "physical_profiles_completed": sum("physical_pdf_profile" in x for x in results),
            "source_edition_approved": False, "official_edition_date_approved": False,
            "privacy_approved": False, "public_release_eligible": False,
            "postgresql_writes": 0, "public_promotions": 0, "results": results}


# Frozen robot-state e8898f4db6d266436fff08b64072e354cdce0990.
# Filename dates are clues, never authenticated edition dates.
NUORO_LISTED_PIN = ("listed", "0b0182d31ace7b7c8ad20268d5eb0efe3f77281994816b7a8b3a7dd87d3327fa", 319097)
BRESCIA_CURRENT_PINS = {
    "brescia": (
        ("listed", "5dd616b3ed60daa03ab74690992fe7f26a2256b8dc3ec91c9a8205d638c0fc61", 295547),
        ("applicant", "cca55fc9573e242691feeb6b111814d6fad3e2af1546ef50f0ee767e6af9e259", 111605),
    ),
}


def audit_nuoro_listed(store, *, pin=NUORO_LISTED_PIN):
    """Single-population preflight only: no fabricated applicant completeness."""
    population, digest, size = pin
    if population != "listed":
        raise ValueError("Only the exact listed discovery scope is available")
    entry = {"population": population, "original_sha256": digest,
             "expected_bytes": size, "source_bytes_verified": False}
    try:
        raw = store.read_digest_verified(digest)
        if len(raw) != size or sha256(raw).hexdigest() != digest:
            raise ValueError("Original identity mismatch")
        entry["source_bytes_verified"] = True
        entry["physical_pdf_profile"] = novara_pdf_profile(raw, population, authority="nuoro")
    except Exception as exc:
        entry["error_type"] = type(exc).__name__
        entry["review_code"] = "source_only_review_incomplete"
    return {"scope": "nuoro_listed_source_only",
            "robot_revision": "e8898f4db6d266436fff08b64072e354cdce0990",
            "review_only": True, "originals_expected": 1,
            "originals_sha_verified": int(entry["source_bytes_verified"]),
            "physical_profiles_completed": int("physical_pdf_profile" in entry),
            "applicant_population": "UNRESOLVED_REQUIRES_REVIEW",
            "population_complete": False, "source_edition_approved": False,
            "official_edition_date_approved": False, "privacy_approved": False,
            "public_release_eligible": False, "postgresql_writes": 0,
            "public_promotions": 0, "results": [entry]}


def audit_current_brescia(store):
    report = audit(store, BRESCIA_CURRENT_PINS)
    return {**report, "scope": "brescia_current_delta_source_only",
            "robot_revision": "e8898f4db6d266436fff08b64072e354cdce0990",
            "official_edition_date_approved": False, "postgresql_writes": 0,
            "public_promotions": 0}


# Additional exact pair, not a replacement of previously frozen review inputs.
NOVARA_CURRENT_WORKBOOK_PINS = {
    "novara": (
        ("listed", "6749d8c1b9e5f9ec5bcd6c15a7bbc7b84d17cc6502ff135e4447a37c88eee5b2", 37006),
        ("applicant", "f1f0976ae3c10226cd4973eb7786e48070c1d63c6eb8a6483b42106434f5689d", 32214),
    ),
}


def audit_current_novara_workbooks(store):
    report = audit(store, NOVARA_CURRENT_WORKBOOK_PINS)
    return {**report, "scope": "novara_current_workbook_source_only",
            "robot_revision": "fc1de2663233ae3f6e119768fa1454c4ce43aa6b",
            "official_edition_date_approved": False, "postgresql_writes": 0,
            "public_promotions": 0}


# Exact combined-register discovery input, not an approved source binding.
FORLI_CURRENT_PIN = ("d103a497fd5b824d50ce266982dd64e9a735a782388f8c2e07a327d2d7198886", 485823)
_FORLI_MONTHS = {name: i for i, name in enumerate(
    "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split(), 1)}
_FORLI_FOOTER = re.compile(
    r"^(?:luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)\s+"
    r"(\d{1,2})\s+([a-z]+)\s+(20\d{2})\s+pagina\s+(\d+)\s+di\s+(\d+)$", re.I)


def _forli_numeric_block_profile(lines):
    """Count numeric-start blocks and anchor ambiguity without extracting records."""
    counts = Counter()
    block = None

    def finish():
        if block is None:
            return
        counts["numeric_start_blocks"] += 1
        if block["provvedimento"] == block["section"] == 1:
            counts["blocks_single_anchor_pair"] += 1
        else:
            counts["blocks_missing_or_multiple_anchors"] += 1
        for kind in ("provvedimento", "section"):
            counts[f"assigned_{kind}_lines"] += block[kind]
            counts[f"blocks_without_{kind}"] += block[kind] == 0
            counts[f"blocks_multiple_{kind}"] += block[kind] > 1
        counts["blocks_multiple_status_markers"] += block["status"] > 1

    for raw_line in lines:
        line = raw_line.strip()
        if not line or _FORLI_FOOTER.fullmatch(line):
            continue
        if re.match(r"^\d{10,11}\s+\S", line):
            finish()
            block = Counter(status=len(re.findall(r"\b(?:IN\s+AGGIORNAMENTO|AVVIO\s+ISTRUTTORIA)\b", line, re.I)))
            continue
        kind = ("provvedimento" if "Provv." in line and "Scadenza" in line else
                "section" if re.match(r"^Sezioni?\.?:", line, re.I) else None)
        if block is None:
            counts["nonblank_before_first_numeric_start"] += 1
            if kind:
                counts[f"unassigned_{kind}_lines"] += 1
        else:
            if kind:
                block[kind] += 1
            block["status"] += len(re.findall(r"\b(?:IN\s+AGGIORNAMENTO|AVVIO\s+ISTRUTTORIA)\b", line, re.I))
    finish()
    counts["pages_with_unbalanced_anchors"] += bool(
        counts["unassigned_provvedimento_lines"] or counts["unassigned_section_lines"] or
        counts["blocks_missing_or_multiple_anchors"])
    return counts


def forli_pdf_line_profile(pages):
    """Bounded physical text-line census, not the September parser or a record census."""
    counts, dates = Counter(), Counter()
    block_counts = Counter()
    page_count = len(pages)
    if not 0 < page_count <= 250:
        raise ValueError("PDF page bounds")
    for number, page in enumerate(pages, 1):
        if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("PDF page bounds")
        counts["pages"] += 1
        body = page.extract_text(layout=True, x_tolerance=1, y_tolerance=3) or ""
        if len(body) > 250000:
            raise ValueError("PDF text bounds")
        footer_count = 0
        block_counts.update(_forli_numeric_block_profile(body.splitlines()))
        for raw_line in body.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            counts["nonblank_lines"] += 1
            if counts["nonblank_lines"] > 50000:
                raise ValueError("PDF line bounds")
            match = _FORLI_FOOTER.fullmatch(line)
            if match:
                counts["footer_shape_lines"] += 1
                footer_count += 1
                day, month, year, printed_page, printed_total = match.groups()
                if int(printed_page) == number and int(printed_total) == page_count:
                    counts["footer_page_number_match"] += 1
                else:
                    counts["footer_page_number_mismatch"] += 1
                try:
                    dates[date(int(year), _FORLI_MONTHS[month.lower()], int(day)).isoformat()] += 1
                except (ValueError, KeyError):
                    counts["invalid_footer_date_clues"] += 1
            elif re.match(r"^\d{11}\s+\S", line):
                counts["eleven_digit_start_shape_lines"] += 1
            elif re.match(r"^\d{10}\s+\S", line):
                counts["ten_digit_start_shape_lines"] += 1
            elif "Provv." in line and "Scadenza" in line:
                counts["provvedimento_shape_lines"] += 1
            elif re.match(r"^Sezioni?\.?:", line, re.I):
                counts["section_shape_lines"] += 1
            else:
                counts["other_nonblank_lines"] += 1
            # Status markers may overlap physical categories: not status counts per record.
            counts["renewal_marker_lines"] += bool(re.search(r"\bIN\s+AGGIORNAMENTO\b", line, re.I))
            counts["applicant_marker_lines"] += bool(re.search(r"\bAVVIO\s+ISTRUTTORIA\b", line, re.I))
        counts["pages_without_single_footer"] += footer_count != 1
    buckets = ("footer_shape_lines", "eleven_digit_start_shape_lines",
               "ten_digit_start_shape_lines", "provvedimento_shape_lines",
               "section_shape_lines", "other_nonblank_lines")
    if not counts["nonblank_lines"] or sum(counts[k] for k in buckets) != counts["nonblank_lines"]:
        raise ValueError("Unreconciled physical line census")
    if (block_counts["numeric_start_blocks"] !=
            counts["eleven_digit_start_shape_lines"] + counts["ten_digit_start_shape_lines"] or
            block_counts["numeric_start_blocks"] !=
            block_counts["blocks_single_anchor_pair"] + block_counts["blocks_missing_or_multiple_anchors"]):
        raise ValueError("Unreconciled numeric block diagnostic")
    for kind in ("provvedimento", "section"):
        if (block_counts[f"assigned_{kind}_lines"] + block_counts[f"unassigned_{kind}_lines"] !=
                counts[f"{kind}_shape_lines"]):
            raise ValueError("Unreconciled anchor diagnostic")
    return {"physical_counts": dict(counts), "footer_date_clues": dict(dates),
            "numeric_block_diagnostic": {"diagnostic_only": True,
                                         "counts": dict(block_counts)},
            "logical_record_census_approved": False, "official_edition_date_approved": False}


def _forli_pdf_profile(raw):
    if not isinstance(raw, bytes) or not raw.startswith(b"%PDF-") or len(raw) > 2000000:
        raise ValueError("Invalid bounded PDF")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return forli_pdf_line_profile(pdf.pages)


def audit_forli_current(store, *, pin=FORLI_CURRENT_PIN, scanner=_forli_pdf_profile):
    """One exact archived original; both logical populations remain unapproved."""
    digest, size = pin
    entry = {"original_sha256": digest, "expected_bytes": size, "source_bytes_verified": False}
    try:
        raw = store.read_digest_verified(digest)
        if len(raw) != size or sha256(raw).hexdigest() != digest:
            raise ValueError("Original identity mismatch")
        entry["source_bytes_verified"] = True
        entry["physical_pdf_line_profile"] = scanner(raw)
    except Exception as exc:
        entry["error_type"] = type(exc).__name__
        entry["review_code"] = "source_only_review_incomplete"
    return {"scope": "forli_cesena_current_combined_source_only",
            "robot_revision": "44ccc0dd504c65a449bca3a3b7168b870e6a4b23",
            "review_only": True, "originals_expected": 1,
            "originals_sha_verified": int(entry["source_bytes_verified"]),
            "physical_profiles_completed": int("physical_pdf_line_profile" in entry),
            "population_complete": False, "source_edition_approved": False,
            "official_edition_date_approved": False, "privacy_approved": False,
            "public_release_eligible": False, "postgresql_writes": 0,
            "public_promotions": 0, "results": [entry]}



# Frozen discovery inputs from robot-state e3f44ac9646a97cabf78b62cf60492e4e7bca3f2.
# Do not transfer a prior workbook's geometry, schema or date approval.
DECEMBER_ROBOT_REVISION = "e3f44ac9646a97cabf78b62cf60492e4e7bca3f2"
DECEMBER_WORKBOOK_PINS = {
    "brescia": (
        ("listed", "d68034d2ab2f689d44463a7ad48b14741d1db9bac55239bdc8f8e81eed0b41b9", 296743),
        ("applicant", "4657a7d722ac08b3ab101bb4edeb254c388e43480aaa8aba47d2ea30255ea7ad", 110141),
    ),
    "vicenza": (
        ("listed", "7e0df9b9e2cd0292d0337e7751baf1ea000ba18e17d0eaec5687abb187144467", 68165),
        ("applicant", "18ec6ea3ec8461c5516c8ac7cab8bf0bea16c56356ba4cdc58ca4df37f0b9eff", 10823),
    ),
}
DECEMBER_NUORO_PIN = ("listed", "eaf9eb34aaa39808a6632f8ae70544e4154a51898b11ff8c3bdb5c80a705c3a8", 319534)


# Separate current capture pair: never replace the earlier pinned evidence.
DEC04_VICENZA_ROBOT_REVISION = "45f954a104059e12906f28b78a747597db38d6d3"
DEC04_VICENZA_PINS = (
    ("listed", "a1855d994e1ca2928a1cf585f1d3f337d31eb316f5fd2bc60c0cd2ae0195b9bd", 67572),
    ("applicant", "772b1093ad414f4e3bab2afca4cd9a8c85deb7279bf937b268ce56d005b07da7", 10931),
)


def _vicenza_current_applicant_readback(raw):
    """Fixed-original, read-only shape inspection; never a release input."""
    _, digest, size = DEC04_VICENZA_PINS[1]
    if len(raw) != size or sha256(raw).hexdigest() != digest:
        raise ValueError("Original failed exact size or digest check")
    return _vicenza_applicant_bounded_profile(raw)


def _vicenza_applicant_bounded_profile(raw):
    """Inspect only the proven 88-by-6 rectangle; leave strict geometry rejected."""
    parts = workbook_coordinate_diagnostic(raw)["xml_parts"]
    with ZipFile(BytesIO(raw)) as archive:
        names = [i.filename for i in archive.infolist()
                 if re.fullmatch(r"xl/worksheets/sheet[0-9]+\.xml", i.filename)]
        if len(parts) != 2 or len(names) != 2 or len(set(names)) != 2:
            raise ValueError("Vicenza applicant worksheet mapping incomplete")
        active = [(name, part) for name, part in zip(names, parts)
                  if part["encoded_cell_elements"] or part["encoded_row_elements"]]
        if len(active) != 1:
            raise ValueError("Vicenza applicant worksheet layout unresolved")
        sheet_name, part = active[0]
        other = next(p for p in parts if p is not part)
        bad = ("cells_without_coordinates", "rows_without_coordinates",
               "unlocated_cell_with_payload_marker", "cell_row_coordinate_conflicts",
               "cells_outside_row", "out_of_policy_cell_elements")
        if (other["noncell_feature_clues"] or any(part[k] for k in bad) or
                part["out_of_policy_explicit_row_elements"] != 1 or
                part["explicit_tail_rows_format_only"] != 1 or
                part["greatest_encoded_row"] != 1048576 or
                part["declared_rows"] != 1048576 or part["declared_columns"] != 6 or
                part["greatest_payload_marker_row"] != 88 or
                part["greatest_encoded_column"] != 6 or
                set(part["noncell_feature_clues"]) - {"mergeCell"} or
                set(part["merge_range_review"]) - {"within_payload_extent"}):
            raise ValueError("Vicenza applicant worksheet layout unresolved")
        # A second geometry pass checks that *all* in-sheet rows and cell
        # coordinates are inside the observed rectangle or the one proven
        # formatting-only tail. The previous bounded pass already checked XML.
        namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        sheet = ET.fromstring(archive.read(sheet_name))
        rows = sheet.findall(f"./{namespace}sheetData/{namespace}row")
        numbers = [int(row.attrib["r"]) for row in rows]
        if (len(rows) != part["encoded_row_elements"] or not numbers or
                numbers[-1] != 1048576 or numbers != sorted(set(numbers)) or
                any(not 1 <= number <= 88 for number in numbers[:-1])):
            raise ValueError("Vicenza applicant worksheet layout unresolved")
        if sum(len(row.findall(f"./{namespace}c")) for row in rows) != part["encoded_cell_elements"]:
            raise ValueError("Vicenza applicant worksheet layout unresolved")

    book = load_workbook(BytesIO(raw), read_only=True, data_only=False)
    try:
        by_path = {getattr(ws, "_worksheet_path", None): ws for ws in book.worksheets}
        if len(book.worksheets) != 2 or set(by_path) != set(names):
            raise ValueError("Vicenza applicant worksheet mapping incomplete")
        sheet = by_path[sheet_name]
        shapes, headers = Counter(), Counter()
        for row in sheet.iter_rows(max_row=88, max_col=6, values_only=True):
            if len(row) != 6:
                raise ValueError("Vicenza applicant worksheet layout unresolved")
            n = sum(cell_shape(v) != "blank" for v in row)
            shapes["empty" if n == 0 else "single_cell" if n == 1 else "multi_cell"] += 1
            roles = _header_role_columns(row)
            if len(roles) >= 3:
                headers["+".join(sorted(roles))] += 1
        if sum(shapes.values()) != 88 or not shapes["multi_cell"]:
            raise ValueError("Vicenza applicant worksheet layout unresolved")
        return {
            "diagnostic_only": True, "record_census": False, "physical_rows": 88,
            "columns_examined": 6, "row_shapes": dict(shapes),
            "header_role_clues_not_bindings": dict(headers),
            "source_edition_approved": False, "privacy_approved": False,
            "public_release_eligible": False,
        }
    finally:
        book.close()


def audit_current_vicenza(store):
    """Review exact current workbook bytes, with the original strict limits."""
    return {
        **audit(store, {"vicenza": DEC04_VICENZA_PINS}),
        "scope": "vicenza_december_04_capture_source_only",
        "robot_revision": DEC04_VICENZA_ROBOT_REVISION,
        "official_edition_date_approved": False,
        "postgresql_writes": 0, "public_promotions": 0,
    }


def audit_december_candidates(store):
    """Separate exact readbacks; strict geometry and both-population gates remain."""
    reports = []
    for authority, pair in DECEMBER_WORKBOOK_PINS.items():
        report = audit(store, {authority: pair})
        reports.append({
            **report, "scope": authority + "_december_01_capture_source_only",
            "robot_revision": DECEMBER_ROBOT_REVISION,
            "official_edition_date_approved": False,
            "postgresql_writes": 0, "public_promotions": 0,
        })
    nuoro = audit_nuoro_listed(store, pin=DECEMBER_NUORO_PIN)
    reports.append({
        **nuoro, "scope": "nuoro_december_01_listed_source_only",
        "robot_revision": DECEMBER_ROBOT_REVISION,
    })
    return reports


# Exact discovery candidates, not an edition or population approval. Both
# current and archived digests match robot-state e3f44ac...; the HTTP times
# are technical observations, not the official list's reference date.
ROVIGO_DOC_PINS = (
    ("listed", "d7aceb212d54ce17511d1a50a81233688e9b834a9107f7047c29366212d71acf", 486400),
    ("applicant", "30dd29db04f8a80530682fb29ff767e07c709e8723b8fdd8f9c935a3101d0387", 109056),
)
MAX_DOCBOOK_BYTES = 8_000_000


def rovigo_docbook_profile(docbook: bytes, population: str) -> dict:
    """Bounded, redacted table census of antiword's intermediate representation."""
    if population not in _PDF_POPULATION_CUES:
        raise ValueError("Unknown population")
    if not isinstance(docbook, bytes) or not 0 < len(docbook) <= MAX_DOCBOOK_BYTES:
        raise ValueError("DocBook size bounds")
    # Strip only antiword's ordinary DocBook external declaration; never
    # resolve DTDs or permit internal subsets or entity declarations.
    xml = re.sub(
        rb'<!DOCTYPE book PUBLIC\s+"-//OASIS//DTD DocBook XML V4\.1\.2//EN"\s+"http://www\.oasis-open\.org/docbook/xml/4\.1\.2/docbookx\.dtd"\s*>',
        b"", docbook, count=1,
    )
    if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)\b", xml, re.I):
        raise ValueError("Prohibited DocBook declaration")
    root = ET.fromstring(xml)

    def tag(element):
        return element.tag.rsplit("}", 1)[-1]

    counts, widths, roles = Counter(), Counter(), Counter()
    # Read pre-table labels only, not row text as possible edition evidence.
    heading = []
    for element in root.iter():
        if tag(element) in {"table", "informaltable"}:
            break
        if tag(element) in {"title", "para"}:
            value = " ".join(" ".join(element.itertext()).split())
            heading.append(value)
            if sum(map(len, heading)) > 250000:
                raise ValueError("DocBook heading bounds")
    heading = " ".join(heading)
    date_clues = set()
    for match in _PDF_EDITION_CUE.finditer(heading):
        try:
            day, month, year = map(int, re.split(r"[/.-]", match.group(1)))
            date_clues.add(date(year, month, day).isoformat())
        except ValueError:
            counts["invalid_labelled_date_clues"] += 1

    for element in root.iter():
        kind = tag(element)
        if kind in {"table", "informaltable"}:
            counts["table_elements"] += 1
        if kind != "row":
            continue
        row = [" ".join(" ".join(cell.itertext()).split())
               for cell in element if tag(cell) == "entry"]
        counts["physical_rows"] += 1
        counts["physical_cells"] += len(row)
        if (counts["physical_rows"] > 20000 or counts["physical_cells"] > 200000
                or len(row) > MAX_COLUMNS):
            raise ValueError("DocBook census bounds")
        widths[str(len(row))] += 1
        nonempty = sum(bool(value) for value in row)
        if not row:
            counts["rows_without_entries"] += 1
        elif not nonempty:
            counts["blank_rows"] += 1
        elif header_row_role(row):
            counts["recognised_header_rows"] += 1
            roles.update(header_clues(row))
        elif nonempty == 1:
            counts["single_cell_rows"] += 1
        else:
            counts["multicell_rows"] += 1
    buckets = ("rows_without_entries", "blank_rows", "recognised_header_rows",
               "single_cell_rows", "multicell_rows")
    if (not counts["table_elements"] or not counts["physical_rows"]
            or sum(counts[k] for k in buckets) != counts["physical_rows"]):
        raise ValueError("Unreconciled DocBook census")
    return {"physical_counts": dict(counts), "entry_widths": dict(widths),
            "header_role_clues": dict(roles),
            "authority_heading_cue": bool(re.search(r"\bprefettura\s+(?:di\s+)?rovigo\b", heading, re.I)),
            "population_heading_cue": bool(_PDF_POPULATION_CUES[population].search(heading)),
            "labelled_heading_date_clues": sorted(date_clues),
            "logical_record_census_approved": False,
            "official_edition_date_approved": False, "privacy_approved": False}


def _rovigo_doc_profile(raw: bytes, population: str) -> dict:
    if (not isinstance(raw, bytes) or not raw.startswith(bytes.fromhex("d0cf11e0a1b11ae1"))
            or len(raw) > MAX_BYTES):
        raise ValueError("Invalid bounded legacy DOC")
    executable = shutil.which("antiword")
    if executable is None:
        raise RuntimeError("antiword unavailable")
    # The existing protected environment already installs antiword. The
    # exact original is temporary and no stdout/stderr is emitted to logs.
    with TemporaryDirectory() as directory, TemporaryFile() as output:
        path = Path(directory) / "source.doc"
        path.write_bytes(raw)
        completed = subprocess.run([executable, "-x", "db", str(path)],
                                   stdout=output, stderr=subprocess.DEVNULL,
                                   timeout=30, check=False)
        if completed.returncode or not 0 < output.tell() <= MAX_DOCBOOK_BYTES:
            raise ValueError("Legacy DOC conversion incomplete")
        output.seek(0)
        return rovigo_docbook_profile(output.read(MAX_DOCBOOK_BYTES + 1), population)


def audit_rovigo_docs(store, *, pins=ROVIGO_DOC_PINS, scanner=_rovigo_doc_profile):
    """Two independent exact readbacks; never treat a DOC census as approval."""
    if len(pins) != 2 or {p[0] for p in pins} != {"listed", "applicant"}:
        raise ValueError("Exact pair required")
    results = []
    for population, digest, size in pins:
        entry = {"population": population, "original_sha256": digest,
                 "expected_bytes": size, "source_bytes_verified": False}
        try:
            raw = store.read_digest_verified(digest)
            if len(raw) != size or sha256(raw).hexdigest() != digest:
                raise ValueError("Original identity mismatch")
            entry["source_bytes_verified"] = True
            entry["physical_docbook_profile"] = scanner(raw, population)
        except Exception as exc:
            entry["error_type"] = type(exc).__name__
            entry["review_code"] = "source_only_review_incomplete"
        results.append(entry)
    return {"scope": "rovigo_november_30_capture_source_only",
            "robot_revision": DECEMBER_ROBOT_REVISION,
            "review_only": True, "originals_expected": 2,
            "originals_sha_verified": sum(x["source_bytes_verified"] for x in results),
            "physical_profiles_completed": sum("physical_docbook_profile" in x for x in results),
            "population_complete": False, "source_edition_approved": False,
            "official_edition_date_approved": False, "privacy_approved": False,
            "public_release_eligible": False, "postgresql_writes": 0,
            "public_promotions": 0, "results": results}


# New robot-state observations, not approved editions. The older exact pins
# and their review receipts remain independent and unchanged.
DEC03_ROBOT_REVISION = "e46bcf647ea5ce660c978b2d64dbc9a5ed8a1680"
DEC03_PDF_PINS = {
    "reggio-calabria": (
        ("listed", "446975a169f90c9d0200be0eaa73965e4d8cec0a4cbef3a40a2f96491c12893b", 283916),
        ("applicant", "d559adfd3b22549b9f617186f7e8b7330af15ae243c86b31180d969ba7e4374c", 351388),
    ),
    "catanzaro": (
        ("listed", "3d49fab86c02f2fb1919bdff6face3ba38915e6c63ed931545902616dfdf6a5b", 639327),
        ("applicant", "9b2dd56852019eeaca5d68365ecb0953b893d909792a871b6a573efbf0c4bd31", 327878),
    ),
}
DEC03_RIETI_PINS = (
    ("listed", "ac66f4ef718f630bf4467714845d94c32d4f5bdbb39027b64ac6395ad2553105", 50427),
    ("applicant", "0e1d6ea01ae0e9d2e5daeaac0d74f870675692a46d05ba7c3ea937e4bf125443", 46469),
)


def audit_dec03_candidates(store, *, pdf_pins=DEC03_PDF_PINS,
                           rieti_pins=DEC03_RIETI_PINS, scanner=novara_pdf_profile):
    """Reuse bounded physical census without transferring edition approvals."""
    if set(pdf_pins) != {"reggio-calabria", "catanzaro"}:
        raise ValueError("Exact reviewed authority set required")
    reports = []
    for authority, pair in pdf_pins.items():
        name = authority.replace("-", " ")

        def scan(raw, population):
            return scanner(raw, population, authority=name)

        result = audit_novara_pdfs(store, pins=pair, scanner=scan)
        reports.append({
            **result, "scope": authority + "_december_03_capture_source_only",
            "robot_revision": DEC03_ROBOT_REVISION, "review_only": True,
            "population_complete": False, "listed_applicant_semantics_approved": False,
        })
    rieti = audit(store, {"rieti": rieti_pins})
    reports.append({
        **rieti, "scope": "rieti_december_03_capture_source_only",
        "robot_revision": DEC03_ROBOT_REVISION,
        "official_edition_date_approved": False, "population_complete": False,
        "postgresql_writes": 0, "public_promotions": 0,
    })
    return reports



def _novara_comparison_text(value):
    # Compare source text conservatively; never invent leading zeroes, strip
    # punctuation, resolve identities or interpret dates across formats.
    return "" if value is None else " ".join(str(value).split())


def _novara_aligned_review(row_groups):
    """Private, bounded comparison of explicitly aligned fields, not records.

    A row group is one physical table or worksheet. No header inheritance
    across groups; duplicate roles remain unbound. Retain all other rows in
    aggregate residual buckets. The private return must not be logged.
    """
    pairs, profiles, counts = Counter(), {}, Counter()
    cells = 0
    for rows in row_groups:
        alignment = {}
        counts["physical_groups"] += 1
        for row in rows:
            counts["physical_rows"] += 1
            cells += len(row)
            if counts["physical_rows"] > MAX_ROWS or cells > MAX_CELLS or len(row) > MAX_COLUMNS:
                raise ValueError("Cross-format physical bounds exceeded")
            if all(cell_shape(value) == "blank" for value in row):
                counts["blank_rows"] += 1
                continue
            if header_row_role(row):
                alignment = aligned_header_columns(row)
                counts["header_rows"] += 1
                if not {"name", "identifier"} <= alignment.keys():
                    counts["ambiguous_header_rows"] += 1
                continue
            if not {"name", "identifier"} <= alignment.keys() or max(alignment.values()) >= len(row):
                counts["unbound_rows"] += 1
                continue
            if any(cell_shape(value) == "formula" for value in row):
                counts["formula_rows"] += 1
                continue
            profile = {role: _novara_comparison_text(row[col])
                       for role, col in alignment.items()}
            if not profile["name"]:
                counts["nameless_rows"] += 1
                continue
            if sum(cell_shape(value) != "blank" for value in row) < 2:
                counts["single_cell_named_rows"] += 1
                continue
            key = (profile["name"], profile["identifier"])
            counts["compared_named_rows"] += 1
            counts["compared_named_rows_without_identifier"] += not bool(key[1])
            pairs[key] += 1
            # Only unique pairs are compared for field equality; repeated
            # pairs remain a multiplicity signal, not a joined entity.
            if pairs[key] == 1:
                profiles[key] = profile
            else:
                profiles.pop(key, None)
    partition = ("blank_rows", "header_rows", "unbound_rows", "formula_rows",
                 "nameless_rows", "single_cell_named_rows", "compared_named_rows")
    if sum(counts[k] for k in partition) != counts["physical_rows"]:
        raise ValueError("Unreconciled comparison census")
    return pairs, profiles, counts


_NOVARA_DATE_ROLES = {"listing_date", "expiry_date", "application_date"}


def _novara_calendar_clue(text):
    """Recognise only date-only ISO and full-year Italian numeric spelling."""
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[ T]00:00:00)?", text):
            return date.fromisoformat(text[:10])
        match = re.fullmatch(r"([0-9]{1,2})([./-])([0-9]{1,2})\2([0-9]{4})", text)
        if match:
            return date(int(match[4]), int(match[3]), int(match[1]))
    except ValueError:
        pass
    return None


def _novara_cross_format_summary(pdf_groups, workbook_groups):
    left, lp, lc = _novara_aligned_review(pdf_groups)
    right, rp, rc = _novara_aligned_review(workbook_groups)
    field_counts, date_difference_counts = Counter(), Counter()
    unique = set(lp) & set(rp)
    for key in unique:
        for role in sorted(set(lp[key]) | set(rp[key])):
            if role in {"name", "identifier"}:
                continue
            outcome = ("role_unavailable" if role not in lp[key] or role not in rp[key]
                       else "equal" if lp[key][role] == rp[key][role] else "different")
            field_counts[role + ":" + outcome] += 1
            if role in _NOVARA_DATE_ROLES and outcome == "different":
                left_text, right_text = lp[key][role], rp[key][role]
                if not left_text or not right_text:
                    date_outcome = "one_blank"
                else:
                    left_date, right_date = map(_novara_calendar_clue, (left_text, right_text))
                    date_outcome = ("unresolved_calendar" if left_date is None or right_date is None
                                    else "same_calendar_date" if left_date == right_date
                                    else "different_calendar_date")
                date_difference_counts[role + ":" + date_outcome] += 1
    return {
        "pdf_physical_review": dict(lc), "xlsx_physical_review": dict(rc),
        "matching_name_identifier_pair_occurrences": sum((left & right).values()),
        "pdf_only_pair_occurrences": sum((left - right).values()),
        "xlsx_only_pair_occurrences": sum((right - left).values()),
        "pdf_repeated_pair_occurrences": sum(n for n in left.values() if n > 1),
        "xlsx_repeated_pair_occurrences": sum(n for n in right.values() if n > 1),
        "unique_exact_pairs_compared_for_other_fields": len(unique),
        "aligned_other_field_equality_counts": dict(field_counts),
        # Partition textual differences, never alter/reclassify source fields.
        "aligned_date_text_difference_counts": dict(date_difference_counts),
        "comparison_is_identity_resolution": False,
        "comparison_is_logical_census_approval": False,
    }


def _novara_cross_format_scan(pdf_raw, xlsx_raw):
    if not pdf_raw.startswith(b"%PDF-") or len(pdf_raw) > 2000000:
        raise ValueError("Invalid bounded PDF")
    # Keep the strict workbook quarantine intact. The separate sparse
    # diagnostic verifies actual coordinates before reading any cells here.
    geometry = _sparse_review_geometry(xlsx_raw)
    workbook = load_workbook(BytesIO(xlsx_raw), read_only=True, data_only=False)
    try:
        paths = [getattr(ws, "_worksheet_path", None) for ws in workbook.worksheets]
        if not 1 <= len(paths) <= MAX_SHEETS or len(set(paths)) != len(paths) or set(paths) != set(geometry):
            raise ValueError("Cross-format worksheet mapping mismatch")
        with pdfplumber.open(BytesIO(pdf_raw)) as pdf:
            if not 1 <= len(pdf.pages) <= 250:
                raise ValueError("PDF page bounds")
            def pdf_groups():
                for page in pdf.pages:
                    if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                        raise ValueError("PDF page bounds")
                    for table in page.find_tables():
                        yield table.extract()
            def workbook_groups():
                for ws in workbook.worksheets:
                    part = geometry[ws._worksheet_path]
                    ws.reset_dimensions()
                    if part["greatest_encoded_row"] and part["greatest_encoded_column"]:
                        yield ws.iter_rows(min_row=1, min_col=1,
                                           max_row=part["greatest_encoded_row"],
                                           max_col=part["greatest_encoded_column"],
                                           values_only=True)
                    else:
                        yield ()
            return _novara_cross_format_summary(pdf_groups(), workbook_groups())
    finally:
        workbook.close()


def audit_novara_cross_format(store, *, pdf_pins=NOVARA_PDF_PINS,
                              workbook_pins=NOVARA_CURRENT_WORKBOOK_PINS["novara"],
                              scanner=_novara_cross_format_scan):
    """Compare only the four exact archived alternatives, emit counts only."""
    if any(len(pins) != 2 or {p[0] for p in pins} != {"listed", "applicant"}
           for pins in (pdf_pins, workbook_pins)):
        raise ValueError("Exact paired populations required")
    results = []
    for population in ("listed", "applicant"):
        entry = {"population": population, "verified_originals": 0}
        try:
            originals = []
            for label, pins in (("pdf", pdf_pins), ("xlsx", workbook_pins)):
                _, digest, size = next(p for p in pins if p[0] == population)
                entry[label + "_sha256"] = digest
                raw = store.read_digest_verified(digest)
                if len(raw) != size or sha256(raw).hexdigest() != digest:
                    raise ValueError("Original identity mismatch")
                entry["verified_originals"] += 1
                originals.append(raw)
            entry["comparison"] = scanner(*originals)
        except Exception as exc:
            entry["error_type"] = type(exc).__name__
            entry["review_code"] = "cross_format_review_incomplete"
        results.append(entry)
    return {"scope": "novara_exact_cross_format_source_only",
            "results": results, "originals_expected": 4,
            "originals_verified": sum(e["verified_originals"] for e in results),
            "comparisons_completed": sum("comparison" in e for e in results),
            "strict_workbook_quarantine_relaxed": False,
            "source_edition_approved": False, "privacy_approved": False,
            "public_release_eligible": False, "postgresql_writes": 0,
            "public_promotions": 0}


def main() -> int:
    config = StoreConfig.from_env()
    store = EvidenceStore(client_for(config), config)
    # Finite push-selected continuation; the existing shared workflow remains unchanged.
    from white_list_archive.acquisition.dec10_candidate_readback import run_selected
    finite_reports, finite_failed = run_selected(store, novara_pdf_profile)
    for report in finite_reports:
        print(json.dumps(report, sort_keys=True))
    from white_list_archive.acquisition.dec10_followup_review import run_selected as followup
    followup_reports, followup_failed = followup(store, audit_novara_cross_format, workbook_structure)
    for report in followup_reports:
        print(json.dumps(report, sort_keys=True))
    from white_list_archive.acquisition.dec10_followup_review import run_selected_campobasso_workbook
    camp_workbook, camp_workbook_failed = run_selected_campobasso_workbook(
        store, workbook_structure, workbook_coordinate_diagnostic, SAFE_STRUCTURE_ERROR_CODES)
    if camp_workbook is not None:
        print(json.dumps(camp_workbook, sort_keys=True))
    december = audit_december_candidates(store)
    for report in december:
        print(json.dumps(report, sort_keys=True))
    dec03 = audit_dec03_candidates(store)
    for report in dec03:
        print(json.dumps(report, sort_keys=True))
    from white_list_archive.acquisition.dec03_family_census import audit as audit_family
    family = audit_family(store, DEC03_PDF_PINS)
    print(json.dumps(family, sort_keys=True))
    from white_list_archive.acquisition.dec03_landing_review import audit as audit_landings
    print(json.dumps(audit_landings(store), sort_keys=True))
    from white_list_archive.acquisition.dec03_landing_review import audit_current as audit_current_landings
    print(json.dumps(audit_current_landings(store), sort_keys=True))
    from white_list_archive.acquisition.dec03_landing_review import audit_alessandria_landings
    alessandria_landings = audit_alessandria_landings(store)
    for report in alessandria_landings:
        print(json.dumps(report, sort_keys=True))
    vicenza_current = audit_current_vicenza(store)
    print(json.dumps(vicenza_current, sort_keys=True))
    rovigo = audit_rovigo_docs(store)
    print(json.dumps(rovigo, sort_keys=True))
    result = audit(store)
    print(json.dumps(result, sort_keys=True))
    pdf_result = audit_novara_pdfs(store)
    print(json.dumps(pdf_result, sort_keys=True))
    nuoro = audit_nuoro_listed(store)
    print(json.dumps(nuoro, sort_keys=True))
    brescia = audit_current_brescia(store)
    print(json.dumps(brescia, sort_keys=True))
    novara_current = audit_current_novara_workbooks(store)
    print(json.dumps(novara_current, sort_keys=True))
    novara_comparison = audit_novara_cross_format(store)
    print(json.dumps(novara_comparison, sort_keys=True))
    forli_current = audit_forli_current(store)
    print(json.dumps(forli_current, sort_keys=True))
    december_incomplete = any(
        report.get("originals_verified", report.get("physical_profiles_completed", 0))
        != report["originals_expected"] for report in december)
    dec03_incomplete = any(
        report.get("originals_verified", report.get("physical_profiles_completed", 0))
        != report["originals_expected"] for report in dec03)
    return int(finite_failed or followup_failed or camp_workbook_failed or
               december_incomplete or dec03_incomplete or
               any(report["landing_readbacks_verified"] != 1 or
                   report["attachment_readbacks_verified"] != 2
                   for report in alessandria_landings) or
               family["structural_reconciliations_completed"] != 4 or
               vicenza_current["originals_verified"] != vicenza_current["originals_expected"] or
               rovigo["physical_profiles_completed"] != rovigo["originals_expected"] or
               result["originals_verified"] != result["originals_expected"] or
               pdf_result["physical_profiles_completed"] != pdf_result["originals_expected"] or
               nuoro["physical_profiles_completed"] != nuoro["originals_expected"] or
               brescia["originals_verified"] != brescia["originals_expected"] or
               novara_current["originals_verified"] != novara_current["originals_expected"] or
               novara_comparison["comparisons_completed"] != 2 or
               forli_current["physical_profiles_completed"] != forli_current["originals_expected"])


if __name__ == "__main__":
    raise SystemExit(main())
