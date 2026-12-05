"""Read-only, finite structural QA for the two archived Oristano ODS originals.

Only aggregate counts and known identity pins leave the routine. Physical rows
are not firms or valid administrative observations. This does not approve any
mapping, source date, edition, privacy review, or publication.
"""
import io
import json
import re
from datetime import date
from hashlib import sha256
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

ROBOT_REVISION = "27fb75ad1750f7d7f5211344fe3dcdc910d6be89"
PINS = {
    "listed": ("e6dad5c8f08500a59015cc98f8f9006fd1f940ee420586e16d0b40fcccef8e24", 57762),
    "applicant": ("21a91128b29c04e93395358afb58798083bc023133af4f5520583104236b8499", 23330),
}
DATE_CLUES = {"listed": "2026-11-24", "applicant": "2026-11-30"}
LEADING_NONEMPTY_ROWS = 12
EXCEPTION_SHEET_INDEX = 1  # Second listed sheet, zero-based.
EXCEPTION_NONEMPTY_ROWS = 96
ASCII_ORDINAL = re.compile(r'[1-9][0-9]{0,5}')
DATE_LABEL = re.compile(
    r"\b(?:aggiornato|aggiornata|aggiornati|aggiornate|aggiornamento|situazione|elenco)\s+al\s+"
    r"(?:(\d{1,2})[./-](\d{1,2})[./-](\d{4})|(\d{4})-(\d{2})-(\d{2}))"
    r"(?!\d)"
)
POPULATION_TITLE = {
    "listed": re.compile(r"\b(?:imprese\s+iscritte|operatori\s+iscritti|elenco\s+(?:degli\s+)?iscritti)\b"),
    "applicant": re.compile(r"\b(?:richiedenti\s+(?:l[’']\s*)?iscrizione|domande\s+di\s+iscrizione)\b"),
}
NAME_HEADERS = {"impresa", "denominazione", "denominazione impresa", "ragione sociale", "denominazione sociale"}
ID_HEADERS = {"codice fiscale", "c f", "cf", "partita iva", "p iva", "piva", "codice fiscale partita iva"}

MIME = b"application/vnd.oasis.opendocument.spreadsheet"
OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
MAX_PACKAGE = 128 * 1024
MAX_CONTENT = 2 * 1024 * 1024
MAX_ROWS = 1048576
MAX_COLS = 16384
ROW_TAGS = {TABLE + "table-row", TABLE + "table-header-rows",
            TABLE + "table-rows", TABLE + "table-row-group"}
VALUE_ATTRS = {OFFICE + field for field in ("value", "date-value", "time-value",
                                           "boolean-value", "string-value")}


def _entry(bundle, name, limit):
    entries = [item for item in bundle.infolist() if item.filename == name]
    if len(entries) != 1 or entries[0].file_size > limit:
        raise ValueError("Invalid ODS part")
    with bundle.open(entries[0]) as source:
        data = source.read(limit + 1)
    if len(data) > limit or len(data) != entries[0].file_size:
        raise ValueError("Invalid ODS part length")
    return data


def _repeat(element, marker, limit):
    n = int(element.get(TABLE + marker, "1"))
    if not 1 <= n <= limit:
        raise ValueError("Invalid repetition")
    return n


def _rows(sheet):
    for node in sheet:
        if node.tag == TABLE + "table-row":
            yield node
        elif node.tag in ROW_TAGS:
            yield from _rows(node)


def _header_key(value):
    return " ".join(re.sub(r"[^\w]+", " ", value.casefold()).split())


def _leading_sheet_clues(leading_rows, population):
    roles = set()
    labeled_dates = set()
    header_row = None
    for ordinal, values in leading_rows:
        keys = {_header_key(value) for value in values}
        if keys & NAME_HEADERS and keys & ID_HEADERS:
            header_row = ordinal
            break
        for value in values:
            folded = " ".join(value.casefold().split())
            found = {kind for kind, pattern in POPULATION_TITLE.items() if pattern.search(folded)}
            roles.update(found)
            # Ignore dates in ordinary observation rows. Only the expected
            # population title with its own explicit qualifier may give a clue.
            if found != {population}:
                continue
            for match in DATE_LABEL.finditer(folded):
                day, month, year, iso_year, iso_month, iso_day = match.groups()
                try:
                    labeled_dates.add(date(int(year or iso_year), int(month or iso_month),
                                           int(day or iso_day)).isoformat())
                except ValueError:
                    pass
    expected_date = DATE_CLUES[population]
    return {
        "expected_population_title_found": population in roles,
        "other_population_title_found": bool(roles - {population}),
        "candidate_edition_date_qualified_in_title": expected_date in labeled_dates,
        "different_edition_date_qualified_in_title": bool(labeled_dates - {expected_date}),
        "identity_header_row_found": header_row is not None,
        "nonempty_slots_before_identity_header": header_row,
    }


def profile_ods(raw, *, population=None):
    if population is not None and population not in DATE_CLUES:
        raise ValueError("Unexpected population")
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_PACKAGE:
        raise ValueError("Invalid ODS package size")
    with ZipFile(io.BytesIO(raw)) as bundle:
        if len(bundle.infolist()) > 64 or _entry(bundle, "mimetype", 128) != MIME:
            raise ValueError("Invalid ODS package type")
        xml = _entry(bundle, "content.xml", MAX_CONTENT).decode("utf-8-sig")
    if "<!DOCTYPE" in xml.upper() or "<!ENTITY" in xml.upper():
        raise ValueError("Unexpected XML declarations")
    doc = ET.fromstring(xml)
    sheets = doc.findall(f"./{OFFICE}body/{OFFICE}spreadsheet/{TABLE}table")
    if doc.tag != OFFICE + "document-content" or not 1 <= len(sheets) <= 16:
        raise ValueError("Invalid sheet layout")
    result = []
    for sheet_index, sheet in enumerate(sheets):
        rows = nonempty = repeated = max_populated = formulas = physical = 0
        leading_rows = []
        inspect_exception = population == "listed" and sheet_index == EXCEPTION_SHEET_INDEX
        diagnostic_rows = full_width_rows = ordinal_rows = adjacent_ordinal_steps = 0
        previous_ordinal = None
        first_exact_header = None
        for row in _rows(sheet):
            physical += 1
            r = _repeat(row, "number-rows-repeated", MAX_ROWS)
            rows += r
            if rows > MAX_ROWS:
                raise ValueError("Too many rows")
            cols = populated = formula_cols = 0
            values = []
            inspect = population is not None and len(leading_rows) < LEADING_NONEMPTY_ROWS
            diagnose = inspect_exception and nonempty + r <= EXCEPTION_NONEMPTY_ROWS
            first_visible_value = ""
            for cell in row:
                if cell.tag not in {TABLE + "table-cell", TABLE + "covered-table-cell"}:
                    continue
                c = _repeat(cell, "number-columns-repeated", MAX_COLS)
                cols += c
                if cols > MAX_COLS:
                    raise ValueError("Too many columns")
                f = TABLE + "formula" in cell.attrib
                paragraphs = ["".join(p.itertext()).strip() for p in cell.findall(TEXT + "p")]
                visible = any(paragraphs)
                if (inspect or diagnose) and visible:
                    visible_value = " ".join(paragraphs)
                    values.append(visible_value)
                    if diagnose and cols == c and c == 1 and not f:
                        first_visible_value = visible_value
                value = any(cell.get(key, "").strip() for key in VALUE_ATTRS)
                if visible or value or f:
                    populated += c
                if f:
                    formula_cols += c
            if populated:
                if inspect:
                    leading_rows.append((nonempty, values))
                if diagnose:
                    diagnostic_rows += r
                    full_width_rows += r if populated == 7 else 0
                    keys = {_header_key(value) for value in values}
                    if first_exact_header is None and keys & NAME_HEADERS and keys & ID_HEADERS:
                        first_exact_header = nonempty
                    # Only single physical rows with a literal first-column integer
                    # are candidates for the shape probe. Not an identifier check.
                    ordinal = (int(first_visible_value)
                               if r == 1 and ASCII_ORDINAL.fullmatch(first_visible_value)
                               else None)
                    if ordinal is not None:
                        ordinal_rows += 1
                        if previous_ordinal is not None and ordinal == previous_ordinal + 1:
                            adjacent_ordinal_steps += 1
                    previous_ordinal = ordinal
                nonempty += r
                repeated += int(r > 1)
            formulas += formula_cols * r
            max_populated = max(max_populated, populated)
        result.append({"physical_xml_rows": physical, "expanded_row_slots": rows,
                       "nonempty_row_slots": nonempty, "repeated_nonempty_runs": repeated,
                       "max_populated_columns": max_populated, "formula_slots": formulas})
        if population is not None:
            result[-1]["leading_clues"] = _leading_sheet_clues(leading_rows, population)
        if inspect_exception:
            result[-1]["bounded_layout_diagnostic"] = {
                "nonempty_slots_examined": diagnostic_rows,
                "covers_all_nonempty_slots": diagnostic_rows == nonempty,
                "seven_populated_slots_rows": full_width_rows,
                "literal_first_column_integer_rows": ordinal_rows,
                "consecutive_integer_steps": adjacent_ordinal_steps,
                "nonempty_slots_before_exact_header": first_exact_header,
            }
    return {"sheet_count": len(sheets), "sheet_profiles": result}


def audit(store, pins=PINS):
    if set(pins) != {"listed", "applicant"}:
        raise ValueError("Exact population pair required")
    reports = []
    for pop, (digest, expected_bytes) in pins.items():
        report = {"population": pop, "source_bytes_verified": False}
        try:
            if not 0 < expected_bytes <= MAX_PACKAGE:
                raise ValueError("Invalid pinned package size")
            raw = store.read_digest_verified(digest)
            if not isinstance(raw, bytes) or len(raw) != expected_bytes or sha256(raw).hexdigest() != digest:
                raise ValueError("Original differs from pin")
            report["source_bytes_verified"] = True
            report["physical_profile"] = profile_ods(raw, population=pop)
        except Exception:
            report["review_status"] = ("ods_structure_unverified" if report["source_bytes_verified"]
                                       else "original_readback_unverified")
        reports.append(report)
    return {"scope": "oristano_exact_ods_pair_source_only", "robot_revision": ROBOT_REVISION,
            "originals_sha_verified": sum(r["source_bytes_verified"] for r in reports),
            "physical_profiles_completed": sum("physical_profile" in r for r in reports),
            "edition_approved": False, "privacy_approved": False, "publication_eligible": False,
            "rows_released": 0, "source_writes": 0, "results": reports}


def main():
    try:
        config = StoreConfig.from_env()
        store = EvidenceStore(client_for(config), config)
        receipt = audit(store)
    except Exception:
        receipt = {"scope": "oristano_exact_ods_pair_source_only",
                   "review_status": "protected_readback_unavailable", "publication_eligible": False}
    print(json.dumps(receipt, sort_keys=True))
    return 0 if receipt.get("physical_profiles_completed") == 2 else 1


if __name__ == "__main__":
    raise SystemExit(main())
