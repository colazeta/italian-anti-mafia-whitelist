"""Read-only, finite structural QA for the two archived Oristano ODS originals.

Only aggregate counts and known identity pins leave the routine. Physical rows
are not firms or valid administrative observations. This does not approve any
mapping, source date, edition, privacy review, or publication.
"""
import io
import json
import re
from collections import Counter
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

LITERAL_ID_SHAPE = re.compile(r"(?:[0-9]{11}|[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{2}[A-Z][0-9LMNPQRSTUV]{3}[A-Z])")
REFERENCE_COLUMN_LIMIT = 32
IDENTIFIER_TOKEN = re.compile(rf"(?<!\w){LITERAL_ID_SHAPE.pattern}(?!\w)")
SECTION_LABEL = re.compile(r"(?:SEZ(?:IONE|\.)|CATEGORIA)\s*(?:[IVX]{1,6}|[0-9]{1,2})\b", re.I)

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


def _leading_sheet_clues(leading_rows, population, candidate_date=None):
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
    expected_date = candidate_date or DATE_CLUES[population]
    return {
        "expected_population_title_found": population in roles,
        "other_population_title_found": bool(roles - {population}),
        "candidate_edition_date_qualified_in_title": expected_date in labeled_dates,
        "different_edition_date_qualified_in_title": bool(labeled_dates - {expected_date}),
        "identity_header_row_found": header_row is not None,
        "nonempty_slots_before_identity_header": header_row,
    }



def _cell_identifier_state(cell, literal, *, repeated, has_value, formula):
    """Classify the representation only; never repair or validate identifiers."""
    if cell.tag == TABLE + "covered-table-cell":
        return "covered_cell"
    if formula:
        return "formula_cell"
    if repeated and (literal or has_value):
        return "nonempty_repeated_cell"
    if not literal:
        return "typed_value_without_literal" if has_value else "blank_cell"
    if LITERAL_ID_SHAPE.fullmatch(literal.upper()):
        return "literal_identifier_shape"
    if re.fullmatch(r"[0-9]+", literal):
        return "short_digits" if len(literal) < 11 else "long_digits"
    if re.fullmatch(r"[0-9][0-9 .,/\-]*[0-9]", literal):
        return "separated_digits"
    return "other_literal"


def _residual_literal_profile(literal, state):
    """Report only lexical clues; never split or assign identifiers."""
    if state == "separated_digits":
        return "has_eleven_digit_total" if sum(c in "0123456789" for c in literal) == 11 else "different_digit_total"
    if state != "other_literal":
        return None
    n = sum(1 for _ in IDENTIFIER_TOKEN.finditer(literal.upper()))
    if n > 1:
        return "contains_multiple_identifier_shaped_tokens"
    if n == 1:
        return "contains_one_identifier_shaped_token"
    if re.fullmatch(r"[–—-]+", literal) or literal.casefold() in {"n.d.", "n/d", "non disponibile"}:
        return "explicit_placeholder_shape"
    if SECTION_LABEL.match(literal):
        return "starts_with_section_label"
    if not any(c.isdigit() for c in literal):
        return "text_without_digits"
    return "other_without_identifier_shaped_token"



_CF_CUE = re.compile(r"(?:\bC\s*\.?\s*F\.?|\bCOD(?:ICE)?\.?\s+FISCALE)\s*[:=]?\s*$")
_VAT_CUE = re.compile(r"(?:\bP\s*\.?\s*IVA|\bPARTITA\s+IVA)\s*[:=]?\s*$")


def _multi_identifier_clues(literal):
    text = literal.upper()
    tokens = list(IDENTIFIER_TOKEN.finditer(text))
    if len(tokens) < 2:
        return ()
    values = {token.group() for token in tokens}
    numbers = sum(token.group().isascii() and token.group().isdigit() for token in tokens)
    if len(tokens) != 2:
        pattern = "three_or_more_tokens"
    elif numbers == 1:
        pattern = "one_numeric_and_one_alphanumeric"
    elif numbers == 2:
        pattern = "two_numeric"
    else:
        pattern = "two_alphanumeric"
    hits = [pattern]
    hits.append("repeated_token_in_cell" if len(values) != len(tokens) else "distinct_tokens_in_cell")
    if len(tokens) == 2:
        roles = []
        end = 0
        for token in tokens:
            prefix = text[end:token.start()]
            roles.append("cf" if _CF_CUE.search(prefix) else "vat" if _VAT_CUE.search(prefix) else None)
            end = token.end()
        if set(roles) == {"cf", "vat"}:
            hits.append("both_tokens_have_distinct_explicit_cf_and_vat_labels")
        elif any(roles):
            hits.append("some_explicit_cf_or_vat_label_without_distinct_pair")
    return tuple(hits)

def _second_sheet_reference_diagnostic(peer_layouts, candidate_rows):
    """Compare only structural flags; no text, row mappings, or values leave."""
    votes = Counter(peer_layouts)
    # With no peer agreement, identifier shapes elsewhere remain clues only.
    usable = len(peer_layouts) >= 2 and len(votes) == 1
    counts = {
        "peer_sheets_with_unambiguous_identity_columns": len(peer_layouts),
        "peer_identity_column_layout_variants": len(votes),
        "unanimous_reference_identity_layout": usable,
        "single_literal_rows_examined": len(candidate_rows),
        "rows_with_identifier_shape_in_any_literal_cell": sum(bool(ids) for _, ids, _, _, _, _ in candidate_rows),
        "rows_with_reference_name_and_identifier_shape": 0,
        "rows_with_reference_name_without_reference_identifier_shape": 0,
        "rows_with_identifier_shape_only_outside_reference_column": 0,
    }
    missing = Counter()
    lexical = Counter()
    multi_clue_counts = Counter()
    covered_by_name = 0
    if usable:
        name_col, id_col = next(iter(votes))
        for text_cols, id_cols, cell_states, literal_classes, spans, multi_clues in candidate_rows:
            counts["rows_with_reference_name_and_identifier_shape"] += name_col in text_cols and id_col in id_cols
            counts["rows_with_reference_name_without_reference_identifier_shape"] += name_col in text_cols and id_col not in id_cols
            counts["rows_with_identifier_shape_only_outside_reference_column"] += bool(id_cols) and id_col not in id_cols
            if name_col in text_cols and id_col not in id_cols:
                state = cell_states.get(id_col, "missing_column_slot")
                missing[state] += 1
                if id_col in literal_classes:
                    lexical[literal_classes[id_col]] += 1
                multi_clue_counts.update(multi_clues.get(id_col, ()))
                if state == "covered_cell" and name_col < id_col <= spans.get(name_col, name_col):
                    covered_by_name += 1
    counts["residual_literal_clue_counts"] = dict(sorted(lexical.items()))
    counts["multi_identifier_clue_counts"] = dict(sorted(multi_clue_counts.items()))
    counts["residual_covered_cells_spanned_from_name_column"] = covered_by_name
    counts["reference_identifier_shape_residual_states"] = dict(sorted(missing.items()))
    return counts


def profile_ods(raw, *, population=None, candidate_date=None, legacy_exception=True):
    if candidate_date is not None and date.fromisoformat(candidate_date).isoformat() != candidate_date:
        raise ValueError("Invalid candidate date clue")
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
    peer_layouts = []
    exception_literal_rows = []
    for sheet_index, sheet in enumerate(sheets):
        rows = nonempty = repeated = max_populated = formulas = physical = 0
        leading_rows = []
        inspect_exception = legacy_exception and population == "listed" and sheet_index == EXCEPTION_SHEET_INDEX
        diagnostic_rows = full_width_rows = ordinal_rows = adjacent_ordinal_steps = 0
        previous_ordinal = None
        first_exact_header = None
        seen_peer_identity_header = False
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
            track_peer = (legacy_exception and population == "listed" and not inspect_exception and inspect
                          and not seen_peer_identity_header and r == 1)
            track_exception = diagnose and r == 1
            header_name_cols, header_id_cols, text_cols, id_cols = set(), set(), set(), set()
            literal_outside_bound = False
            cell_states = {}
            literal_classes = {}
            multi_clues = {}
            spans = {}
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
                    if c == 1 and not f and cell.tag == TABLE + "table-cell" and (track_peer or track_exception):
                        if cols > REFERENCE_COLUMN_LIMIT:
                            literal_outside_bound = True
                        elif track_peer:
                            key = _header_key(visible_value)
                            if key in NAME_HEADERS:
                                header_name_cols.add(cols)
                            if key in ID_HEADERS:
                                header_id_cols.add(cols)
                        else:
                            is_id = LITERAL_ID_SHAPE.fullmatch(visible_value.upper()) is not None
                            if is_id:
                                id_cols.add(cols)
                            elif any(char.isalpha() for char in visible_value):
                                text_cols.add(cols)
                    if diagnose and cols == c and c == 1 and not f:
                        first_visible_value = visible_value
                value = any(cell.get(key, "").strip() for key in VALUE_ATTRS)
                if track_exception and cols - c < REFERENCE_COLUMN_LIMIT:
                    literal = " ".join(paragraphs).strip()
                    state = _cell_identifier_state(cell, literal, repeated=c > 1, has_value=value, formula=f)
                    clue = _residual_literal_profile(literal, state)
                    if c == 1 and literal and cell.tag == TABLE + "table-cell" and not f:
                        span = _repeat(cell, "number-columns-spanned", MAX_COLS)
                        if cols + span - 1 > MAX_COLS:
                            raise ValueError("Invalid column span")
                        if span > 1:
                            spans[cols] = cols + span - 1
                    for col in range(cols - c + 1, min(cols, REFERENCE_COLUMN_LIMIT) + 1):
                        cell_states[col] = state
                        if clue is not None:
                            literal_classes[col] = clue
                            if state in {"other_literal", "separated_digits"}:
                                multi_clues[col] = _multi_identifier_clues(literal)
                if visible or value or f:
                    populated += c
                if f:
                    formula_cols += c
            if populated:
                if inspect:
                    leading_rows.append((nonempty, values))
                if track_peer and header_name_cols and header_id_cols:
                    seen_peer_identity_header = True
                    if not literal_outside_bound and len(header_name_cols) == len(header_id_cols) == 1:
                        peer_layouts.append((next(iter(header_name_cols)), next(iter(header_id_cols))))
                if track_exception and not literal_outside_bound:
                    exception_literal_rows.append((text_cols, id_cols, cell_states, literal_classes, spans, multi_clues))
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
            result[-1]["leading_clues"] = _leading_sheet_clues(leading_rows, population, candidate_date)
        if inspect_exception:
            result[-1]["bounded_layout_diagnostic"] = {
                "nonempty_slots_examined": diagnostic_rows,
                "covers_all_nonempty_slots": diagnostic_rows == nonempty,
                "seven_populated_slots_rows": full_width_rows,
                "literal_first_column_integer_rows": ordinal_rows,
                "consecutive_integer_steps": adjacent_ordinal_steps,
                "nonempty_slots_before_exact_header": first_exact_header,
            }
    if legacy_exception and population == "listed" and len(sheets) > EXCEPTION_SHEET_INDEX:
        result[EXCEPTION_SHEET_INDEX]["peer_identity_layout_diagnostic"] = _second_sheet_reference_diagnostic(
            peer_layouts, exception_literal_rows
        )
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
    return {"scope": "oristano_exact_ods_pair_second_sheet_multi_identifier_source_only", "robot_revision": ROBOT_REVISION,
            "originals_sha_verified": sum(r["source_bytes_verified"] for r in reports),
            "physical_profiles_completed": sum("physical_profile" in r for r in reports),
            "edition_approved": False, "privacy_approved": False, "publication_eligible": False,
            "rows_released": 0, "source_writes": 0, "results": reports}



SUCCESSOR_REVISION = "00bc2f89347b9c59c87f027a4b02838af1281fe0"
SUCCESSOR_DATE_CLUE = "2026-12-09"
SUCCESSOR_PINS = {
    "listed": ("https://prefettura.interno.gov.it/sites/default/files/69/2026-12/iscritti_white_list_al-09.12.2026.ods",
               "ba2ff1df3201e92d3785a6d85815af4bacfe20fead56bd80ffb0c368a3e46880", 50719),
    "applicant": ("https://prefettura.interno.gov.it/sites/default/files/69/2026-12/richiedenti_iscrizione_alle_white-list_al-09.12.2026.ods",
                  "ae36c6de4d7aff793955996d1ccec36444c285373be787d42ea11edada9d0e36", 27926),
}


def audit_successor(state, store, revision):
    """Verify the two role-linked original captures independently of old sheet assumptions."""
    from .asti_oristano_review import ORISTANO_LANDINGS, read_current, oristano_links
    from .auto_transform import persist_operational_report
    result = {"scope": "oristano_december_ods_successor_source_only", "robot_revision": revision,
              "report_verified": False, "originals_sha_verified": 0, "physical_profiles_completed": 0,
              "edition_approved": False, "privacy_approved": False, "publication_eligible": False,
              "rows_released": 0, "source_writes": 0, "results": []}
    if revision != SUCCESSOR_REVISION or state.get("schema_version") != 1:
        result["review_status"] = "frozen_revision_mismatch"
        return result
    proofs = {}
    for population, landing in zip(("listed", "applicant"), ORISTANO_LANDINGS[1:], strict=True):
        pin = SUCCESSOR_PINS[population]
        row = {"population": population, "role_link_verified": False, "source_bytes_verified": False}
        result["results"].append(row)
        try:
            page, proof = read_current(state, store, "oristano", "landing", landing)
            evidence, _ = oristano_links(page, landing[0])
            matching = [x for x in evidence if x["official_url"] == pin[0]]
            if len(matching) != 1 or matching[0]["roles"] != [population]:
                raise ValueError("Unresolved exact role link")
            row["role_link_verified"] = True
            proofs[population + "_landing"] = proof
            raw, proof = read_current(state, store, "oristano", "candidate", pin)
            if len(raw) != pin[2] or sha256(raw).hexdigest() != pin[1]:
                raise ValueError("Original differs from pin")
            row["source_bytes_verified"] = True
            proofs[population + "_original"] = proof
            row["physical_profile"] = profile_ods(raw, population=population,
                                                   candidate_date=SUCCESSOR_DATE_CLUE, legacy_exception=False)
        except Exception:
            row["review_status"] = "successor_review_incomplete"
    result["originals_sha_verified"] = sum(r["source_bytes_verified"] for r in result["results"])
    result["physical_profiles_completed"] = sum("physical_profile" in r for r in result["results"])
    # Persist even a bounded partial outcome; successful readback does not approve any source.
    try:
        persist_operational_report(store, {"summary": {k: v for k, v in result.items() if k != "report_verified"},
                                           "proofs": proofs})
        result["report_verified"] = True
    except Exception:
        result["review_status"] = "receipt_readback_failed"
    return result


def main():
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--successor-state', type=Path)
    parser.add_argument('--robot-revision')
    args = parser.parse_args()
    try:
        config = StoreConfig.from_env()
        store = EvidenceStore(client_for(config), config)
        receipt = (audit_successor(json.loads(args.successor_state.read_bytes()), store, args.robot_revision)
                   if args.successor_state else audit(store))
    except Exception:
        receipt = {"scope": ("oristano_december_ods_successor_source_only" if args.successor_state
                             else "oristano_exact_ods_pair_second_sheet_multi_identifier_source_only"),
                   "report_verified": False,
                   "review_status": "protected_readback_unavailable", "publication_eligible": False}
    print(json.dumps(receipt, sort_keys=True))
    return 0 if (receipt.get("physical_profiles_completed") == 2 and
                 (not args.successor_state or receipt.get("report_verified") is True)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
