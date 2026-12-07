"""Look for documentary corroboration of unqualified identifiers, never infer them."""
import io
import json
from collections import Counter, defaultdict
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from white_list_archive.acquisition.oristano_ods_preflight import (
    ASCII_ORDINAL, EXCEPTION_SHEET_INDEX, ID_HEADERS, IDENTIFIER_TOKEN, LEADING_NONEMPTY_ROWS,
    LITERAL_ID_SHAPE, MAX_COLS, MAX_CONTENT, MAX_PACKAGE, MIME, NAME_HEADERS, OFFICE, PINS,
    REFERENCE_COLUMN_LIMIT, ROBOT_REVISION, TABLE, TEXT, _entry, _header_key, _repeat, _rows,
)
from white_list_archive.acquisition.dec03_landing_review import _read

SCOPE = "oristano_listed_headerless_identifier_corroboration_source_only"
LIMIT_ROWS = 1500


def _literal_rows(sheet):
    """Sparse fixed layout; never promote covered, merged, formula or typed-only cells."""
    result = []
    for row in _rows(sheet):
        col, items = 0, {}
        for cell in row:
            if cell.tag not in {TABLE + "table-cell", TABLE + "covered-table-cell"}:
                continue
            repeat = _repeat(cell, "number-columns-repeated", MAX_COLS)
            col += repeat
            if col > MAX_COLS:
                raise ValueError("Too many columns")
            if col > REFERENCE_COLUMN_LIMIT:
                continue
            if (repeat != 1 or cell.tag != TABLE + "table-cell" or TABLE + "formula" in cell.attrib
                    or any(_repeat(cell, f"number-{dim}-spanned", MAX_COLS) != 1 for dim in ("columns", "rows"))):
                continue
            text = " ".join(" ".join("".join(p.itertext()).split()) for p in cell.findall(TEXT + "p")).strip()
            if text:
                items[col] = text
        if items:
            if _repeat(row, "number-rows-repeated", 1048576) != 1 or len(result) >= LIMIT_ROWS:
                raise ValueError("Repeated or excessive literal source rows")
            result.append(items)
    return result


def compare_sheets(sheets):
    layouts = Counter()
    peers = []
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
    counts = dict.fromkeys((
        "consenting_peer_sheet_count", "peer_layout_variants", "exception_ordinal_rows",
        "exception_ordinal_rows_without_literal_name", "residual_ordinal_rows",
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
    for cells in sheets[EXCEPTION_SHEET_INDEX]:
        if not ASCII_ORDINAL.fullmatch(cells.get(1, "")):
            continue
        counts["exception_ordinal_rows"] += 1
        key = cells.get(name)
        if not key:
            counts["exception_ordinal_rows_without_literal_name"] += 1
            continue
        raw = cells.get(ident, "")
        if LITERAL_ID_SHAPE.fullmatch(raw.upper()):
            continue
        counts["residual_ordinal_rows"] += 1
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
    return compare_sheets([_literal_rows(sheet) for sheet in sheets])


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
