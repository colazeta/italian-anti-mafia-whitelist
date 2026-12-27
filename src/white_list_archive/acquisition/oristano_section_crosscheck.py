"""Look for documentary corroboration of unqualified identifiers, never infer them."""
import io
import json
import re
from collections import Counter, defaultdict
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from white_list_archive.acquisition.oristano_ods_preflight import (
    EXCEPTION_SHEET_INDEX, ID_HEADERS, IDENTIFIER_TOKEN, LEADING_NONEMPTY_ROWS,
    LITERAL_ID_SHAPE, MAX_COLS, MAX_CONTENT, MAX_PACKAGE, MIME, NAME_HEADERS, OFFICE, PINS,
    REFERENCE_COLUMN_LIMIT, ROBOT_REVISION, TABLE, TEXT, VALUE_ATTRS, _entry, _header_key, _repeat, _rows,
)
from white_list_archive.acquisition.dec03_landing_review import _read

SCOPE = "oristano_listed_headerless_physical_slot_corroboration_source_only"
EXPECTED_EXCEPTION_LAYOUT = (74, 48, 26)
LIMIT_ROWS = 1500
SLOT_TREATMENT = "no_identifier_projection_pending_source_review"
# A name or an arbitrary line starting with a section word is not a header.
_SECTION_CODE = re.compile(r"(?:SEZIONE|SEZ\.|CATEGORIA)\s+(?:I|II|III|IV|V|VI|VII|VIII|IX|X|10|[1-9])", re.I)


def _merged_heading(occupied, covered):
    if len(occupied) != 1:
        return None
    col, end, rows, plain, label = occupied[0]
    if (plain and rows == 1 and col < end <= REFERENCE_COLUMN_LIMIT
            and all(i in covered for i in range(col + 1, end + 1)) and 0 < len(label) <= 180):
        return (col, end, label)
    return None


def _literal_rows(sheet, *, section_spans=None, heading_slots=None):
    """Sparse fixed layout; never promote covered, merged, formula or typed-only cells."""
    result = []
    for row in _rows(sheet):
        col, items, occupied, covered = 0, {}, [], set()
        for cell in row:
            if cell.tag not in {TABLE + "table-cell", TABLE + "covered-table-cell"}:
                continue
            repeat = _repeat(cell, "number-columns-repeated", MAX_COLS)
            col += repeat
            if col > MAX_COLS:
                raise ValueError("Too many columns")
            paragraphs = ["".join(p.itertext()).strip() for p in cell.findall(TEXT + "p")]
            formula = TABLE + "formula" in cell.attrib
            typed = any(cell.get(key, "").strip() for key in VALUE_ATTRS)
            if not (any(paragraphs) or formula or typed):
                if (section_spans is not None or heading_slots is not None) and cell.tag == TABLE + "covered-table-cell":
                    covered.update(range(col - repeat + 1, min(col, REFERENCE_COLUMN_LIMIT) + 1))
                continue
            plain = repeat == 1 and cell.tag == TABLE + "table-cell" and not formula
            columns, rows = (_repeat(cell, f"number-{dim}-spanned", MAX_COLS) for dim in ("columns", "rows"))
            text = " ".join(" ".join(paragraph.split()) for paragraph in paragraphs).strip()
            occupied.append((col, col + columns - 1, rows, plain and not typed, text))
            if col <= REFERENCE_COLUMN_LIMIT and plain and columns == rows == 1 and text:
                items[col] = text
        # A nonempty excluded cell contributes to the denominator only.
        if occupied:
            if _repeat(row, "number-rows-repeated", 1048576) != 1 or len(result) >= LIMIT_ROWS:
                raise ValueError("Repeated or excessive literal source rows")
            result.append(items)
            if section_spans is not None or heading_slots is not None:
                heading = _merged_heading(occupied, covered)
                if section_spans is not None:
                    section_spans.append(heading[:2] if heading and _SECTION_CODE.fullmatch(heading[2]) else None)
                if heading_slots is not None:
                    heading_slots.append(heading)
    return result


_LISTED_TITLE = re.compile(
    r"^(?:elenco|lista)\s+(?:(?:delle|degli)\s+)?(?:(?:imprese|ditte|operatori)\s+)?iscritt[ei]\b",
    re.I,
)


def _peer_title_votes(heading_slots, peer_headers, name, ident):
    # At most one vote per labelled sheet. Only identical text, span, and
    # position before a verified peer header can establish document metadata.
    votes = Counter()
    for i, pos in peer_headers:
        votes.update({
            heading for heading in heading_slots[i][:pos]
            if heading and heading[0] <= min(name, ident) <= max(name, ident) <= heading[1]
            and _LISTED_TITLE.match(heading[2]) and not IDENTIFIER_TOKEN.search(heading[2].upper())
        })
    return votes


def compare_sheets(sheets, *, expected_layout=None, section_spans=None, heading_slots=None):
    layouts = Counter()
    peers = []
    peer_headers = []
    if heading_slots is not None and (
        len(heading_slots) != len(sheets) or any(len(a) != len(b) for a, b in zip(heading_slots, sheets, strict=True))
    ):
        raise ValueError("Merged heading rows are not aligned")
    for i, rows in enumerate(sheets):
        if i == EXCEPTION_SHEET_INDEX:
            continue
        headers = []
        for pos, row in enumerate(rows[:LEADING_NONEMPTY_ROWS]):
            name = [i for i, value in row.items() if _header_key(value) in NAME_HEADERS]
            ident = [i for i, value in row.items() if _header_key(value) in ID_HEADERS]
            if len(name) == len(ident) == 1 and name[0] != ident[0]:
                headers.append((pos, name[0], ident[0]))
        if len(headers) == 1:
            pos, name, ident = headers[0]
            layouts[(name, ident)] += 1
            peers.append(rows[pos+1:])
            peer_headers.append((i, pos))
    counts = dict.fromkeys((
        "consenting_peer_sheet_count", "peer_layout_variants", "exception_literal_rows",
        "exception_rows_without_plain_name", "exception_rows_with_plain_name_and_id_shape",
        "residual_rows", "residual_rows_eligible_for_literal_comparison",
        "residual_exact_labelled_peer_cell_rows", "residual_name_only_labelled_peer_rows",
        "residual_token_matches_labelled_peer_identifier_rows",
        "residual_single_peer_literal_and_token_rows", "residual_conflicting_peer_token_rows",
    ), 0)
    counts["consenting_peer_sheet_count"] = sum(layouts.values())
    counts["peer_layout_variants"] = len(layouts)
    if len(layouts) != 1 or len(peers) < 2:
        return "insufficient_consistent_peer_headers", counts
    name, ident = next(iter(layouts))
    documents = defaultdict(set)
    for rows in peers:
        for cells in rows:
            if cells.get(name) and cells.get(ident):
                documents[cells[name]].add(cells[ident])
    # The pinned sheet has no ordinal column. Reconcile all literal row
    # slots to the separate shape census before interpreting any comparisons.
    exception = sheets[EXCEPTION_SHEET_INDEX]
    counts["exception_literal_rows"] = len(exception)
    counts["exception_rows_without_plain_name"] = sum(not row.get(name) for row in exception)
    counts["exception_rows_with_plain_name_and_id_shape"] = sum(
        bool(row.get(name)) and bool(LITERAL_ID_SHAPE.fullmatch(row.get(ident, "").upper()))
        for row in exception
    )
    counts["residual_rows"] = len(exception) - counts["exception_rows_with_plain_name_and_id_shape"]
    if expected_layout is not None and tuple(counts[k] for k in (
            "exception_literal_rows", "exception_rows_with_plain_name_and_id_shape", "residual_rows"
    )) != expected_layout:
        return "exception_population_unreconciled", counts
    if section_spans is not None:
        if len(section_spans) != len(exception):
            raise ValueError("Physical section slots are not aligned")
        dispositions = Counter()
        peer_titles = _peer_title_votes(heading_slots, peer_headers, name, ident) if heading_slots is not None else Counter()
        seen_named_row = False
        for i, (cells, span) in enumerate(zip(exception, section_spans, strict=True)):
            if cells.get(name):
                seen_named_row = True
                dispositions["ordinary_identity_shape_unreviewed" if
                             LITERAL_ID_SHAPE.fullmatch(cells.get(ident, "").upper()) else
                             "retain_as_identifier_unresolved"] += 1
            elif span and not cells and span[0] <= min(name, ident) <= max(name, ident) <= span[1]:
                dispositions["explicit_merged_section_non_record"] += 1
            elif (heading_slots is not None and not seen_named_row and not cells
                  and peer_titles[heading_slots[EXCEPTION_SHEET_INDEX][i]] >= 2):
                dispositions["peer_confirmed_list_title_non_record"] += 1
            else:
                dispositions["retain_as_unclassified_slot"] += 1
        counts["slot_treatment"] = {
            "rule": SLOT_TREATMENT,
            "ordinary_identity_shape_unreviewed": dispositions["ordinary_identity_shape_unreviewed"],
            "retain_as_identifier_unresolved": dispositions["retain_as_identifier_unresolved"],
            "explicit_merged_section_non_record": dispositions["explicit_merged_section_non_record"],
            "retain_as_unclassified_slot": dispositions["retain_as_unclassified_slot"],
        }
        if heading_slots is not None:
            counts["slot_treatment"]["peer_confirmed_list_title_non_record"] = dispositions["peer_confirmed_list_title_non_record"]
    for cells in exception:
        key = cells.get(name)
        raw = cells.get(ident, "")
        if not key or LITERAL_ID_SHAPE.fullmatch(raw.upper()):
            continue
        counts["residual_rows_eligible_for_literal_comparison"] += 1
        candidates = documents.get(key, set())
        if not candidates:
            continue
        exact = bool(raw) and raw in candidates
        counts["residual_exact_labelled_peer_cell_rows"] += exact
        counts["residual_name_only_labelled_peer_rows"] += not exact
        matches = {m.group() for m in IDENTIFIER_TOKEN.finditer(raw.upper())} & {
            c.upper() for c in candidates if LITERAL_ID_SHAPE.fullmatch(c.upper())
        }
        counts["residual_token_matches_labelled_peer_identifier_rows"] += bool(matches)
        counts["residual_single_peer_literal_and_token_rows"] += len(candidates) == len(matches) == 1
        counts["residual_conflicting_peer_token_rows"] += len(matches) > 1
    return "documentary_comparison_only", counts


def inspect(raw):
    if not 0 < len(raw) <= MAX_PACKAGE:
        raise ValueError("Invalid ODS length")
    with ZipFile(io.BytesIO(raw)) as bundle:
        if len(bundle.infolist()) > 64 or _entry(bundle, "mimetype", 128) != MIME:
            raise ValueError("Invalid ODS package")
        xml = _entry(bundle, "content.xml", MAX_CONTENT).decode("utf-8-sig")
    if "<!DOCTYPE" in xml.upper() or "<!ENTITY" in xml.upper():
        raise ValueError("Unexpected XML declarations")
    doc = ET.fromstring(xml)
    sheets = doc.findall(f"./{OFFICE}body/{OFFICE}spreadsheet/{TABLE}table")
    if doc.tag != OFFICE + "document-content" or not 3 <= len(sheets) <= 16:
        raise ValueError("Invalid ODS sheet structure")
    spans, headings = [], [[] for _ in sheets]
    literal_sheets = [
        _literal_rows(sheet, section_spans=spans if index == EXCEPTION_SHEET_INDEX else None,
                      heading_slots=headings[index])
        for index, sheet in enumerate(sheets)
    ]
    return compare_sheets(literal_sheets, expected_layout=EXPECTED_EXCEPTION_LAYOUT,
                          section_spans=spans, heading_slots=headings)


def audit(store):
    digest, size = PINS["listed"]
    out = {"scope": SCOPE, "robot_revision": ROBOT_REVISION, "listed_sha256": digest,
           "original_verified": False, "source_edition_approved": False,
           "privacy_approved": False, "public_promotions": 0}
    try:
        raw = _read(store, digest, size, MAX_PACKAGE)
    except Exception:
        return {**out, "finding": "listed_readback_unverified"}
    out["original_verified"] = True
    try:
        finding, counts = inspect(raw)
        return {**out, "finding": finding, "counts": counts}
    except Exception:
        return {**out, "finding": "crosscheck_layout_unverified"}


if __name__ == "__main__":
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for
    cfg = StoreConfig.from_env()
    print(json.dumps(audit(EvidenceStore(client_for(cfg), cfg)), sort_keys=True))
