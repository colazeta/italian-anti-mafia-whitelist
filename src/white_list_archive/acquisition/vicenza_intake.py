"""Private, bounded row reconciliation for the Vicenza originals in #528/#531.

Only inspect_pair crosses the worker boundary. No edition, person, status
change, publication or binding is inferred from position or the capture date.
"""
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO
import re
import warnings
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import load_workbook

from . import new_authority_archive_probe as probe
from .trento_vicenza_review import PINS
from .worksheet_titles import _hint, _settings

_PINS = {role: (digest, size) for role, _, digest, size, _ in PINS["vicenza"][1]}
# Per-role, closed limits, independent of worksheet dimension metadata.
_LAYOUT = {"listed": (1242, 10, 3), "applicant": (92, 6, 2)}
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_DATE_FIELDS = ("application_date", "listing_date", "expiry_date")
_MONTHS = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
           "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre")
_CAPTION = re.compile(
    r"\b(?:aggiornat[oaie]|aggiornamento)\s+al\s+"
    r"(\d{1,2}(?:[/.-]\d{1,2}[/.-]|\s+[a-z]+\s+)\d{4})\b", re.I)
_EXTRA = {
    "name": r"(?:denominazione|ragione sociale)(?: (?:della |dell )?(?:impresa|ditta|societa|società|ragione sociale))?|ditta|azienda|denominazione sociale",
    "identifier": r"(?:c f|cf|cod fisc|codice fiscale|partita iva|p iva|piva)(?: (?:e |o )?(?:c f|cf|cod fisc|codice fiscale|partita iva|p iva|piva))?",
    "address": r"(?:comune|provincia|indirizzo)(?: (?:della )?sede legale)?|sede legale(?: e operativa)?",
    "sector": r"(?:sezion[ei]|settor[ei]|attività)(?: di (?:attività|iscrizione))?",
    "application_date": r"data (?:di )?(?:(?:presentazione|ricezione|inoltro) (?:dell |della )?)?(?:domanda|richiesta|istanza)(?: di iscrizione)?",
    "listing_date": r"data (?:di )?(?:prima )?iscrizione(?: in white list)?",
    "expiry_date": r"(?:data )?(?:di )?scadenza(?: (?:dell )?iscrizione)?|valida fino al",
    "status": r"stato(?: (?:della )?(?:pratica|domanda|richiesta|iscrizione))?|note|annotazioni|aggiornamento|rinnovo",
}


@dataclass(frozen=True, repr=False)
class _PrivateRow:
    number: int
    values: tuple = field(repr=False)
    kind: str
    hidden: bool


def _physical(raw, role):
    height, width, sheets = _LAYOUT[role]
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        if (len(members) > 150 or len(set(archive.namelist())) != len(members)
                or sum(m.file_size for m in members) > 8_000_000):
            raise ValueError
        relationships = Counter()
        for member in members:
            if member.flag_bits & 1:
                raise ValueError
            if _settings(member) or member.is_dir():
                continue
            if not member.filename.lower().endswith((".xml", ".rels")):
                raise ValueError
            content = archive.read(member)
            if b"\x00" in content or re.search(br"<!DOCTYPE|<!ENTITY", content, re.I):
                raise ValueError
            if member.filename.lower().endswith(".rels"):
                for rel in ET.fromstring(content):
                    if rel.get("TargetMode", "").casefold() == "external":
                        relationships["external"] += 1
                    elif rel.get("Type", "").endswith("/worksheet"):
                        relationships["worksheets"] += 1
                    elif rel.get("Type", "").endswith("/printerSettings"):
                        relationships["printer_settings"] += 1
                    elif member.filename.startswith("xl/worksheets/"):
                        relationships["other_sheet_relationships"] += 1
        parts = probe.workbook_coordinate_diagnostic(raw)["xml_parts"]
        paths = [m.filename for m in members if re.fullmatch(r"xl/worksheets/sheet[0-9]+\.xml", m.filename)]
        active = [(p, d) for p, d in zip(paths, parts, strict=True)
                  if d["encoded_row_elements"] or d["encoded_cell_elements"]]
        if len(paths) != sheets or len(active) != 1 or relationships["worksheets"] != sheets:
            raise ValueError
        path, part = active[0]
        if any(d["noncell_feature_clues"] for d in parts if d is not part):
            raise ValueError
        bad = ("cells_without_coordinates", "rows_without_coordinates",
               "unlocated_cell_with_payload_marker", "cell_row_coordinate_conflicts",
               "cells_outside_row", "out_of_policy_cell_elements")
        tail = int(role == "applicant")
        if (any(part[k] for k in bad) or part["out_of_policy_explicit_row_elements"] != tail
                or part["explicit_tail_rows_format_only"] != tail
                or not 1 <= part["greatest_payload_marker_row"] <= height
                or (tail and part["greatest_payload_marker_row"] != height)
                or (not tail and part["greatest_encoded_row"] != height)
                or part["greatest_encoded_column"] > width):
            raise ValueError
        part["relationships"] = dict(relationships)
        # Independently enumerate the actual OOXML rows and cells. No expansion
        # of sparse dimensions and no trust in worksheet.max_row or max_column.
        root = ET.fromstring(archive.read(path))
        rows = root.findall(f"./{_NS}sheetData/{_NS}row")
        numbers = [int(r.attrib["r"]) for r in rows]
        if (numbers != sorted(set(numbers)) or len(rows) != part["encoded_row_elements"]
                or (tail and numbers[-1] != 1048576)):
            raise ValueError
        markers, populated, hidden = set(), set(), set()
        cell_count = 0
        for n, row in zip(numbers, rows, strict=True):
            if n == 1048576 and tail and not len(row) and not (row.text or "").strip():
                continue
            if not 1 <= n <= height:
                raise ValueError
            if row.get("hidden") in ("true", "1"):
                hidden.add(n)
            previous = 0
            for cell in row.findall(_NS + "c"):
                r, c = probe._coordinate_numbers(cell.attrib["r"])
                if r != n or not previous < c <= width:
                    raise ValueError
                previous = c
                cell_count += 1
                children = set()
                for item in cell:
                    if item.tag in {_NS+"v", _NS+"is", _NS+"f"}:
                        if item.tag in children:
                            raise ValueError
                        children.add(item.tag)
                        markers.add((n, c))
                        if item.tag == _NS+"f" or any(item.itertext()):
                            populated.add((n, c))
                if _NS+"is" in children and len(children) > 1:
                    raise ValueError
        if (cell_count != part["encoded_cell_elements"]
                or len(markers) != part["encoded_cells_with_payload_marker"]):
            raise ValueError
    return path, paths, part, markers, populated, hidden


def _headers(values):
    result = probe._header_role_columns(values)
    for i, v in enumerate(values):
        if not isinstance(v, str) or v.startswith("=") or len(v) > 200:
            continue
        token = re.sub(r"[\W_]+", " ", v.casefold()).strip()
        for key, pattern in _EXTRA.items():
            if re.fullmatch(pattern, token) and i not in result.get(key, ()):
                result.setdefault(key, []).append(i)
    return result


def _date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        token = value.strip()
        parts = token.casefold().split()
        if len(parts) == 3 and parts[1] in _MONTHS:
            token = f"{parts[0]}/{_MONTHS.index(parts[1])+1}/{parts[2]}"
        for fmt in ("%d/%m/%Y", "%d.%m.%Y", "%d-%m-%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(token, fmt).date()
            except ValueError:
                continue
    return None


def _shape(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 10**10 <= value < 10**11 and int(value) == value:
            return "eleven_digit_numeric_shape"
        return "numeric"
    if isinstance(value, str) and re.fullmatch(r"\s*[0-9./-]{8,10}\s*", value) and _date(value):
        return "date_text"
    return probe.cell_shape(value)


def _status(value):
    if not isinstance(value, str):
        return "other"
    token = " ".join(value.casefold().split())
    if re.fullmatch(r"(?:in (?:fase di |corso di )?)?(?:aggiornamento|rinnovo)(?: in corso)?", token):
        return "renewal_or_update"
    if token in {"in istruttoria", "in attesa", "richiedente"}:
        return "pending"
    if token in {"iscritta", "iscritto"}:
        return "listed"
    return "other"


def _census(rows, hidden, role):
    private, identifiers, captions = [], Counter(), set()
    shape_counts = [Counter() for _ in range(_LAYOUT[role][1])]
    counts, dates, statuses, hints = Counter(), Counter(), Counter(), Counter()
    signals, singles, header_signals = Counter(), Counter(), Counter()
    id_shapes = {"eleven_digit_numeric_shape", "eleven_digit_shape",
                 "sixteen_character_shape_privacy_review"}
    bindings = None
    for n, values in enumerate(rows, 1):
        shapes = tuple(map(_shape, values))
        populated = [i for i, shape in enumerate(shapes) if shape != "blank"]
        for col, shape in enumerate(shapes):
            shape_counts[col][shape] += 1
        headings = _headers(values)
        if len(populated) == 1:
            singles[shapes[populated[0]]] += 1
        if len(populated) >= 2:
            signals["multi_cell"] += 1
            signals["with_identifier_shape"] += int(bool(set(shapes) & id_shapes))
            signals["with_date_shape"] += int(bool(set(shapes) & {"date_typed_cell", "date_text"}))
            signals["with_update_marker"] += int(any(
                _status(values[i]) == "renewal_or_update" for i in populated))
        if headings:
            header_signals["+".join(sorted(headings))] += 1
        if not populated:
            kind = "blank"
        elif len(headings) >= 2 and ("name" in headings or "identifier" in headings):
            kind = "header"
            if bindings is None:
                bindings = headings
            elif bindings != headings:
                counts["conflicting_headers"] += 1
                bindings = {}  # never reuse an obsolete mapping
        elif bindings is None and len(populated) == 1:
            value = values[populated[0]]
            hint = _hint(value)
            matches = (_CAPTION.findall(value) if isinstance(value, str)
                       and len(value) <= 1024 and not value.startswith("=") else [])
            for candidate in matches:
                if parsed := _date(candidate):
                    captions.add(parsed)
                    if hint == role:
                        counts["role_bound_caption_dates"] += 1
                else:
                    counts["invalid_caption_dates"] += 1
            if hint in {"applicant", "listed", "ambiguous_combined"}:
                hints[hint] += 1
            kind = "caption_candidate" if hint or matches else "unresolved_single"
        elif len(populated) == 1:
            kind = "unresolved_single"
        elif not bindings:
            kind = "unresolved_multi"
        else:
            fields = {k: [values[i] for i in cols if i in populated] for k, cols in bindings.items()}
            names, ids = fields.get("name", []), fields.get("identifier", [])
            kind = "record_candidate" if len(names) == 1 and ids else "unresolved_multi"
            if len(names) != 1:
                counts["missing_or_ambiguous_name"] += 1
            if not ids:
                counts["missing_identifier"] += 1
            if len(ids) > 1:
                counts["multiple_identifiers"] += 1
            if not fields.get("sector"):
                counts["no_bound_sector_value"] += 1
            if not fields.get("status"):
                counts["no_bound_status_value"] += 1
            if role == "listed" and "listing_date" not in fields:
                counts["no_bound_listing_date_column"] += 1
            if role == "applicant" and "application_date" not in fields:
                counts["no_bound_application_date_column"] += 1
            for ident in ids:
                shape = _shape(ident)
                counts["identifier_" + shape] += 1
                if shape in {"eleven_digit_shape", "sixteen_character_shape_privacy_review"}:
                    identifiers[ident.strip().upper()] += 1
            valid = {}
            for key in _DATE_FIELDS:
                if key not in fields:
                    continue
                entries = fields[key]
                if not entries:
                    dates[key + "_missing"] += 1
                elif len(entries) != 1:
                    dates[key + "_ambiguous"] += 1
                elif (d := _date(entries[0])) is not None:
                    valid[key] = d
                    dates[key + "_valid"] += 1
                else:
                    dates[key + "_unparsed"] += 1
                    statuses[_status(entries[0]) + "_in_date_field"] += 1
            ordered = [valid[k] for k in _DATE_FIELDS if k in valid]
            if ordered != sorted(ordered):
                dates["out_of_order"] += 1
            for value in fields.get("status", []):
                statuses[_status(value)] += 1
        private.append(_PrivateRow(n, values, kind, n in hidden))
    partition = Counter(row.kind for row in private)
    summary = {
        "row_partition": dict(partition), "physical_rows": len(private),
        "header_role_signals": dict(header_signals),
        "multicell_signals": dict(signals), "single_cell_shapes": dict(singles),
        "unresolved_rows": partition["unresolved_multi"] + partition["unresolved_single"],
        "identifier_shape_rows_without_candidate": sum(
            row.kind != "record_candidate" and any(_shape(v) in id_shapes for v in row.values)
            for row in private),
        "header_columns": {k: [i+1 for i in v] for k, v in sorted((bindings or {}).items())},
        "column_shapes": [dict(c) for c in shape_counts],
        "field_counts": dict(counts), "dates": dict(dates), "statuses": dict(statuses),
        "caption_role_hints": dict(hints), "distinct_caption_date_candidates": len(captions),
        "caption_role_conflicts": sum(count for key, count in hints.items() if key != role),
        "caption_date_candidate": (next(iter(captions)).isoformat() if len(captions) == 1
                                   and counts["role_bound_caption_dates"] and len(hints) == 1
                                   and not counts["invalid_caption_dates"] else None),
        "duplicate_identifier_occurrences": sum(v-1 for v in identifiers.values()),
        "hidden_rows": len(hidden), "row_partition_reconciled": sum(partition.values()) == _LAYOUT[role][0],
    }
    return summary, private, identifiers, captions


def _read(raw, role):
    path, paths, part, markers, populated, hidden = _physical(raw, role)
    height, width, _ = _LAYOUT[role]
    book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        by_path = {ws._worksheet_path: ws for ws in book.worksheets}
        if len(book.worksheets) != len(paths) or set(by_path) != set(paths):
            raise ValueError
        ws = by_path[path]
        matrix, seen = [], set()
        kinds = Counter()
        for n, row in enumerate(ws.iter_rows(min_row=1, max_row=height, min_col=1, max_col=width), 1):
            if len(row) != width:
                raise ValueError
            for c, cell in enumerate(row, 1):
                if cell.value is not None:
                    if (cell.row, cell.column) != (n, c) or (n, c) not in markers:
                        raise ValueError
                    seen.add((n, c))
                    if cell.data_type in {"f", "e"}:
                        kinds["formula" if cell.data_type == "f" else "error"] += 1
            matrix.append(tuple(cell.value for cell in row))
        if len(matrix) != height or not populated.issubset(seen):
            raise ValueError
        summary, private, identifiers, captions = _census(matrix, hidden, role)
        summary.update({
            "xml_reconciled": True, "empty_worksheets": len(paths)-1,
            "active_sheet_visible": ws.sheet_state == "visible",
            "physical_columns": width,
            "implicit_blank_rows": height - part["encoded_row_elements"] + part["explicit_tail_rows_format_only"],
            "decoded_cells": len(seen), "empty_payload_markers": len(markers-seen),
            "effective_cells": sum(v for col in summary["column_shapes"] for k, v in col.items() if k != "blank"),
            "formula_cells": kinds["formula"], "error_cells": kinds["error"],
            **{k: part[k] for k in ("declared_rows", "declared_columns", "encoded_row_elements",
                                   "encoded_cell_elements", "explicit_tail_rows_format_only",
                                   "encoded_cells_with_payload_marker", "greatest_payload_marker_row",
                                   "greatest_payload_marker_column", "noncell_feature_clues",
                                   "merge_range_review", "relationships")},
        })
        return summary, private, identifiers, captions
    finally:
        book.close()


def inspect_pair(originals: dict[str, bytes]) -> dict:
    """Aggregate only. Both role-specific byte identities precede interpretation."""
    result = {"pair_reconciled": False, "source_edition_approved": False,
              "privacy_approved": False, "publication_approved": False,
              "logical_record_census_approved": False, "status": "unverified"}
    if not isinstance(originals, dict) or set(originals) != set(_PINS):
        return {**result, "failure": "pair_shape"}
    for role, (digest, size) in _PINS.items():
        raw = originals[role]
        if not isinstance(raw, bytes) or len(raw) != size or sha256(raw).hexdigest() != digest:
            return {**result, "failure": "original_identity"}
    identities = {}
    for role in _PINS:
        try:
            # Even library warnings can contain a cell value or locator.
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                result[role], _, identities[role], _ = _read(originals[role], role)
        except Exception:
            result[role] = {"failure": "bounded_read_failed"}
    if len(identities) == 2:
        result["status"] = "diagnostic_only"
        result["pair_reconciled"] = all(result[r]["row_partition_reconciled"] for r in _PINS)
        result["cross_role_identifier_overlap"] = len(set(identities["listed"]) & set(identities["applicant"]))
        result["one_common_caption_date"] = bool(
            result["listed"]["caption_date_candidate"]
            and result["listed"]["caption_date_candidate"] == result["applicant"]["caption_date_candidate"])
    return result
