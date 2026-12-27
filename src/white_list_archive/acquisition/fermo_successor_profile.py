"""Bounded aggregate-only Fermo successor diagnosis, not a production parser."""
from collections import Counter
from io import BytesIO
from zipfile import ZipFile

from openpyxl import load_workbook
from white_list_archive.acquisition.worksheet_titles import _settings
from white_list_archive.parsers import fermo_openxml as old

MAX_ROWS, MAX_COLS = 2000, 64

def _row_class(values, width_expected):
    padded = values + [None] * max(0, width_expected - len(values))
    ordinal, name = (old._clean(padded[i]) for i in (0, 1))
    tail = any(old._clean(value) for value in padded[2:width_expected])
    outside = any(old._clean(value) for value in padded[width_expected:])
    if outside:
        return "outside_contract"
    if not ordinal and not name and not tail:
        return "blank"
    if ordinal.isdigit() and name:
        return "candidate"
    if ordinal.isdigit() and not name and not tail:
        return "ordinal_only"
    return "unresolved"


def _cached_profile(stream, rows, formula_positions, height, width, role):
    """Read stored values independently; do not evaluate or trust formula caches."""
    stream.seek(0)
    workbook = load_workbook(stream, read_only=True, data_only=True, keep_links=False)
    try:
        if workbook.sheetnames != ["Foglio1"]:
            return {"state": "sheet_contract_changed"}
        ws = workbook["Foglio1"]
        if ws.sheet_state != "visible" or (ws.max_row, ws.max_column) != (height, width):
            return {"state": "dimension_unverified"}
        expected = 8 if role == "listed" else 7
        physical, formula_counts = Counter(), Counter()
        cached_rows = []
        literal_mismatches = 0
        for number, cells in enumerate(ws.iter_rows(min_row=1, max_row=height,
                                                      max_col=width), 1):
            values = [cell.value for cell in cells]
            cached_rows.append((number, values))
            for col, cell in enumerate(cells, 1):
                if (number, col) in formula_positions:
                    scope = ("heading" if number < 10 else
                             "body_contract" if col <= expected else "body_outside_contract")
                    formula_counts[scope] += 1
                    if cell.data_type == "e":
                        formula_counts["cached_errors"] += 1
                    elif cell.value is None or cell.value == "":
                        formula_counts["cached_missing"] += 1
                    else:
                        formula_counts["cached_present"] += 1
                elif cell.value != rows[number - 1][1][col - 1]:
                    literal_mismatches += 1
            if number >= 10:
                physical[_row_class(values, expected)] += 1
        if len(cached_rows) != len(rows):
            return {"state": "row_count_unverified"}
        out = {"state": "stored_values_diagnostic_only",
               "formula_counts": {k: formula_counts[k] for k in (
                   "heading", "body_contract", "body_outside_contract",
                   "cached_present", "cached_missing", "cached_errors")},
               "literal_mismatches": literal_mismatches,
               "physical": {k: physical[k] for k in (
                   "blank", "candidate", "ordinal_only", "outside_contract", "unresolved")},
               "cached_title_header_match": False,
               "cached_extraction_count_agrees": False,
               "formula_results_authenticated": False}
        try:
            old._validate_title_and_header(cached_rows, population=role)
            out["cached_title_header_match"] = True
        except Exception:
            return out
        # A separate, non-promotable diagnostic: a blank cached formula strictly
        # outside the field contract need not prevent counting the literal fields.
        # Do not change the ordinary gate, trust its cache, or discard the formula.
        if (not literal_mismatches and not formula_counts["heading"]
                and not formula_counts["body_contract"]
                and formula_counts["body_outside_contract"] == 1
                and formula_counts["cached_missing"] == 1
                and not formula_counts["cached_errors"]
                and not physical["outside_contract"] and not physical["unresolved"]):
            try:
                literal_records = old._extract(cached_rows, population=role)
                literal_status = Counter(old._listed_status(r["note"]) if role == "listed" else "pending"
                                         for r in literal_records)
                out["conditional_literal_contract"] = {
                    "records": len(literal_records), "status_counts": dict(literal_status),
                    "count_agrees": len(literal_records) == physical["candidate"],
                    "duplicate_ordinals": len(literal_records)-len({r["source_ordinal"] for r in literal_records}),
                    "unstructured_identifiers": sum(not old._structured_identifier(r["identifier_raw"])
                                                    for r in literal_records),
                    "malformed_primary_dates": sum(not r["listing_date" if role == "listed" else "application_date"]
                                                   for r in literal_records),
                    "production_approved": False,
                }
            except Exception:
                out["conditional_literal_contract"] = {"state": "unresolved", "production_approved": False}
        if (literal_mismatches or formula_counts["cached_missing"]
                or formula_counts["cached_errors"] or physical["outside_contract"]
                or physical["unresolved"]):
            return out
        try:
            records = old._extract(cached_rows, population=role)
            statuses = Counter(old._listed_status(r["note"]) if role == "listed" else "pending"
                               for r in records)
        except Exception:
            return out
        out.update(cached_extracted=len(records), cached_status_counts=dict(statuses),
                   cached_extraction_count_agrees=len(records) == physical["candidate"],
                   cached_duplicate_ordinals=len(records)-len({r["source_ordinal"] for r in records}),
                   cached_unstructured_identifiers=sum(
                       not old._structured_identifier(r["identifier_raw"]) for r in records),
                   cached_malformed_primary_dates=sum(
                       not r["listing_date" if role == "listed" else "application_date"]
                       for r in records))
        if role == "listed":
            out["cached_malformed_expiry_dates"] = sum(not r["expiry_date"] for r in records)
        return out
    finally:
        workbook.close()



def profile(raw, role):
    """Compare physical row classes with the old extraction contract.

    No names, identifiers, notes, cell contents or exception strings are returned.
    The existing production parser and its edition-specific gates stay untouched.
    """
    if role not in ("listed", "applicant") or not 0 < len(raw) <= 100_000:
        raise ValueError("Unsupported Fermo input")
    stream = BytesIO()
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        if (len(members) > 150 or len({m.filename for m in members}) != len(members)
                or sum(m.file_size for m in members) > 8_000_000
                or any(m.flag_bits & 1 or (m.filename.casefold().endswith(".bin") and not _settings(m))
                       for m in members)):
            raise ValueError("Unsupported Fermo workbook")
        with ZipFile(stream, "w") as clean:
            for member in members:
                if not _settings(member):
                    clean.writestr(member.filename, archive.read(member))
    stream.seek(0)
    workbook = load_workbook(stream, read_only=True, data_only=False, keep_links=False)
    try:
        if workbook.sheetnames != ["Foglio1"] or workbook["Foglio1"].sheet_state != "visible":
            return {"state": "sheet_contract_changed"}
        ws = workbook["Foglio1"]
        height, width = ws.max_row, ws.max_column
        if not (isinstance(height, int) and isinstance(width, int)
                and 9 <= height <= MAX_ROWS and 1 <= width <= MAX_COLS):
            return {"state": "dimension_unverified"}
        rows = []
        physical = Counter()
        width_expected = 8 if role == "listed" else 7
        formula_positions = set()
        for number, cells in enumerate(ws.iter_rows(min_row=1, max_row=height,
                                                      max_col=width), 1):
            values = [cell.value for cell in cells]
            formula_positions.update((number, col) for col, cell in enumerate(cells, 1)
                                     if cell.data_type == "f")
            rows.append((number, values))
            if number < 10:
                continue
            physical[_row_class(values, width_expected)] += 1
        formulas = len(formula_positions)
        result = {"state": "diagnostic_only", "declared_rows": height,
                  "declared_columns": width, "body_slots": max(0, height - 9),
                  "physical": {k: physical[k] for k in ("blank", "candidate", "ordinal_only",
                                                        "outside_contract", "unresolved")},
                  "formula_cells": formulas, "production_approved": False,
                  "title_header_match": False, "extraction_reconciled": False}
        # A cache is a source artefact, not independent evidence of correctness.
        try:
            result["cached_readback"] = _cached_profile(
                stream, rows, formula_positions, height, width, role)
        except Exception:
            result["cached_readback"] = {"state": "unverified"}
        try:
            old._validate_title_and_header(rows, population=role)
            result["title_header_match"] = True
        except Exception:
            return result
        if formulas or physical["outside_contract"] or physical["unresolved"]:
            return result
        try:
            records = old._extract(rows, population=role)
            counts = Counter(old._listed_status(r["note"]) if role == "listed" else "pending"
                             for r in records)
        except Exception:
            # Existing parser exceptions may contain values; never propagate them.
            return result
        result.update(extracted=len(records), status_counts=dict(counts),
                      duplicate_ordinals=len(records)-len({r["source_ordinal"] for r in records}),
                      unstructured_identifiers=sum(not old._structured_identifier(r["identifier_raw"])
                                                   for r in records),
                      malformed_primary_dates=sum(not r["listing_date" if role == "listed"
                                                        else "application_date"] for r in records),
                      extraction_reconciled=len(records) == physical["candidate"])
        if role == "listed":
            result["malformed_expiry_dates"] = sum(not r["expiry_date"] for r in records)
        return result
    finally:
        workbook.close()
