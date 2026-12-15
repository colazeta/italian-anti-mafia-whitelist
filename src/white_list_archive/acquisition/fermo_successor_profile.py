"""Bounded aggregate-only Fermo successor diagnosis, not a production parser."""
from collections import Counter
from io import BytesIO
from zipfile import ZipFile

from openpyxl import load_workbook
from white_list_archive.acquisition.worksheet_titles import _settings
from white_list_archive.parsers import fermo_openxml as old

MAX_ROWS, MAX_COLS = 2000, 64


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
        formulas = 0
        for number, cells in enumerate(ws.iter_rows(min_row=1, max_row=height,
                                                      max_col=width), 1):
            values = [cell.value for cell in cells]
            formulas += sum(cell.data_type == "f" for cell in cells)
            rows.append((number, values))
            if number < 10:
                continue
            padded = values + [None] * max(0, width_expected - len(values))
            ordinal, name = (old._clean(padded[i]) for i in (0, 1))
            tail = any(old._clean(value) for value in padded[2:width_expected])
            outside = any(old._clean(value) for value in padded[width_expected:])
            if outside:
                physical["outside_contract"] += 1
            elif not ordinal and not name and not tail:
                physical["blank"] += 1
            elif ordinal.isdigit() and name:
                physical["candidate"] += 1
            elif ordinal.isdigit() and not name and not tail:
                physical["ordinal_only"] += 1
            else:
                physical["unresolved"] += 1
        result = {"state": "diagnostic_only", "declared_rows": height,
                  "declared_columns": width, "body_slots": max(0, height - 9),
                  "physical": {k: physical[k] for k in ("blank", "candidate", "ordinal_only",
                                                        "outside_contract", "unresolved")},
                  "formula_cells": formulas, "production_approved": False,
                  "title_header_match": False, "extraction_reconciled": False}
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
