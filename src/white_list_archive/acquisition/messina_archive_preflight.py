"""Aggregate-only preflight of the exact archived 27 November Messina pair."""
from collections import Counter, defaultdict
from io import BytesIO
import json
import re

import pdfplumber

from white_list_archive.acquisition.dec03_landing_review import (
    _Anchors, _date_label, _population_label, _read,
)
from white_list_archive.parsers.messina_tables import (
    _APPLICANT_HEADER, _DATE, _LISTED_HEADER, _iso_if_valid, _listed_status,
    _sections, _strict_identifiers,
)
from white_list_archive.parsers.multi_prefecture_tables import _clean
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

SCOPE = "messina_2026_11_27_pinned_pair_ancillary_identity_source_only"
ROBOT_REVISION = "f060de76b79d97c80f936dc14d4270c891e162b9"
LANDING = "https://prefettura.interno.gov.it/it/prefetture/messina/evidenza/white-list"
LANDING_PIN = ("b9fca53e1f674c36912d17199cbcdca98bc95cea92301a818027aeb4359bfac6", 121977)
BASE = "https://prefettura.interno.gov.it/sites/default/files/0/2026-11/"
PINS = {
    "listed": (BASE + "elenco-whitelist-iscritte-tutte-le-sezioni-online-27.11.2026.pdf",
               "3d86ac9de3c4d7831bc52dca6a8b3c29094051fd9453b35d9ac7ff1d44416c2c", 1040309),
    "applicant": (BASE + "richieste-iscrizione-white-list-27.11.2026.pdf",
                  "176a7ec99ddc502ae81f192a652ceb3b46e855e04c317411090f4f49041695c1", 876324),
}
DATE = "2026-11-27"
LISTED_LABEL_DATE = re.compile(r"\biscritt[ei]\s+white\s+list\s*[-–:]\s*tutte\s+le\s+sezioni\s+al\s+27\s*[/.-]\s*11\s*[/.-]\s*2026(?!\d)", re.I)
UPDATE = re.compile(r"\bULTIMO\s+AGGIORNAMENTO\s*(?:AL\s+|:\s*)?(\d{2}/\d{2}/\d{4})\b", re.I)


def landing_profile(raw):
    parser = _Anchors(LANDING, [url for url, _, _ in PINS.values()])
    parser.feed(raw.decode("utf-8", errors="strict"))
    parser.close()
    if parser.current is not None:
        raise ValueError("Unclosed source anchor")
    out = {}
    for role, (url, _, _) in PINS.items():
        labels = parser.labels[url]
        matches = [label for label in labels if _population_label(label) == role]
        conflicts = sum(_population_label(label) not in {None, role} for label in labels)
        out[role] = {"exact_anchors": len(labels), "role_labels": len(matches),
                     "conflicting_labels": conflicts,
                     "exact_date_labels": sum(bool(_date_label(label, DATE) or (
                         role == "listed" and LISTED_LABEL_DATE.search(label))) for label in matches)}
    return out


def _identity_cell_date_profile(geometries, row_indices, date_positions, row_hits):
    """Report a second, independent geometric criterion; do not assign dates."""
    columns = []
    for col in (0, 1):
        intervals = {}
        for idx in row_indices:
            cells = getattr(geometries[idx], "cells", ())
            if len(cells) <= col or cells[col] is None:
                return {"pages_with_unavailable_identity_cell_geometry": 1}
            _, top, _, bottom = cells[col]
            if not (0 <= top < bottom):
                return {"pages_with_unavailable_identity_cell_geometry": 1}
            intervals[idx] = (top, bottom)
        columns.append(intervals)
    agreed = Counter()
    comparable = Counter()
    residual = []
    for (top, bottom, valid), hits in zip(date_positions, row_hits, strict=True):
        center = (top + bottom) / 2
        by_col = [[idx for idx, (start, end) in col.items() if start <= center < end]
                  for col in columns]
        both = valid and len(by_col[0]) == 1 and by_col[0] == by_col[1]
        if both:
            agreed[by_col[0][0]] += 1
        if len(hits) == 1 and both and hits == by_col[0]:
            comparable[hits[0]] += 1
        elif len(hits) > 1:
            residual.append(by_col[0][0] if both and by_col[0][0] in hits else None)
    unmatched = set(row_indices) - set(comparable)
    # Require complete agreement on all other rows on the same page, and an
    # exact bijection in the alternative geometry. Nothing leaves as a mapping.
    candidate = (
        len(row_indices) == len(date_positions) and len(residual) == len(unmatched) == 1
        and residual[0] in unmatched and len(agreed) == len(row_indices)
        and all(n == 1 for n in agreed.values())
        and all(n == 1 for n in comparable.values())
    )
    return {"rows_with_one_date_in_both_identity_cells": sum(n == 1 for n in agreed.values()),
            "rows_with_identity_cell_and_row_band_agreement": sum(n == 1 for n in comparable.values()),
            "pages_with_single_ambiguous_band_supported_by_both_identity_cells": int(candidate)}


def applicant_date_profile(page, table, row_indices):
    date_positions = []
    malformed = 0
    words = page.extract_words()
    if len(words) > 16000:
        raise ValueError("Page word bound")
    for word in words:
        text = _clean(word.get("text"))
        if float(word["x0"]) >= max(540.0, float(table.bbox[2]) - 1) and _DATE.fullmatch(text):
            valid = bool(_iso_if_valid(text))
            malformed += not valid
            date_positions.append((float(word["top"]), float(word["bottom"]), valid))
    geometries = table.rows
    if len(geometries) <= max(row_indices, default=-1):
        raise ValueError("Unaligned table geometry")
    bands = {idx: (geometries[idx].bbox[1], geometries[idx].bbox[3]) for idx in row_indices}
    occupancy = Counter()
    unmatched = []
    ambiguous = 0
    row_hits = []
    for top, bottom, valid in date_positions:
        center = (top + bottom) / 2
        hits = [idx for idx, (start, end) in bands.items() if start <= center < end]
        row_hits.append(hits)
        if len(hits) == 1:
            occupancy[hits[0]] += 1
        elif hits:
            ambiguous += 1
        else:
            unmatched.append((top, bottom, valid))
    missing = {idx for idx in bands if not occupancy[idx]}
    candidates = []
    for top, bottom, valid in unmatched:
        # Count only a unique positive glyph/row overlap, not proximity or equal
        # denominators. A candidate is evidence for review, never a reassignment.
        overlaps = [idx for idx, (start, end) in bands.items()
                    if max(start, top) < min(end, bottom)]
        if valid and len(overlaps) == 1 and overlaps[0] in missing:
            candidates.append(overlaps[0])
    unique_reviewable = (
        len(unmatched) == len(missing) == len(candidates) == 1
        and not ambiguous and not malformed
        and all(n == 1 for n in occupancy.values())
    )
    return {"date_tokens": len(date_positions), "invalid_date_tokens": malformed,
            "rows_with_exactly_one_date_token": sum(n == 1 for n in occupancy.values()),
            "date_tokens_outside_expected_row_bands": len(unmatched) + ambiguous,
            "rows_without_center_date": len(missing),
            "rows_with_multiple_center_dates": sum(n > 1 for n in occupancy.values()),
            "date_tokens_in_ambiguous_bands": ambiguous,
            "pages_with_single_unique_date_glyph_overlap": int(unique_reviewable),
            **_identity_cell_date_profile(geometries, row_indices, date_positions, row_hits)}


def _malformed_shape(value):
    compact = re.sub(r"\s+", "", value)
    if re.fullmatch(r"[0-9]+", compact):
        return "digits_short" if len(compact) < 11 else "digits_long" if len(compact) > 11 else "digits_split"
    return "alphanumeric" if re.fullmatch(r"[A-Za-z0-9]+", compact) else "other"


def _explicit_legend(rows):
    nonempty = [row for row in rows if any(row)]
    if not nonempty or len(nonempty) > 15:
        return False
    heading = " ".join(cell for cell in nonempty[0] if cell)
    return bool(re.fullmatch(r"LEGENDA\s*:?", heading, re.I) and all(
        sum(bool(cell) for cell in row) <= 2 for row in nonempty
    ))


_DATE_COLUMN_LABEL = re.compile(
    r"DATA\s+(?:(?:DI\s+)?PRESENTAZIONE\s+(?:(?:DELL['’]\s*)|(?:DEL(?:LA)?\s+))?)?"
    r"(?:ISTANZA|DOMANDA|RICHIESTA)", re.I,
)
_SECTION_KEY = re.compile(r"(?:SEZ(?:IONE|\.)\s*)?(I{1,3}|IV|VI{0,3}|IX|X)\s*[.)]?", re.I)


def _other_applicant_table(rows, box, main_box):
    data = [[cell for cell in row if cell] for row in rows if any(row)]
    if not data:
        return {}
    shape = Counter(ancillary_nonempty_rows=len(data))
    shape["ancillary_rows_with_at_least_three_cells"] = sum(len(row) >= 3 for row in data)
    shape["ancillary_rows_with_standalone_date"] = sum(
        any(_DATE.fullmatch(cell) and _iso_if_valid(cell) for cell in row) for row in data
    )
    shape["ancillary_rows_with_identifier"] = sum(
        any(_strict_identifiers(cell) for cell in row) for row in data
    )
    if main_box is not None:
        shape["ancillary_tables_right_of_data"] = int(box[0] >= main_box[2] - 1)
        shape["ancillary_tables_below_data"] = int(box[1] >= main_box[3] - 1)
        vertically_overlaps = max(box[1], main_box[1]) < min(box[3], main_box[3])
        shape["ancillary_tables_date_column_candidate"] = int(
            shape["ancillary_tables_right_of_data"] and vertically_overlaps
            and len(data) >= 2 and all(len(row) == 1 for row in data)
            and _DATE_COLUMN_LABEL.fullmatch(data[0][0]) is not None
            and shape["ancillary_rows_with_standalone_date"] == len(data) - 1
        )
    pairs = [row for row in data if len(row) == 2 and _SECTION_KEY.fullmatch(row[0])]
    keys = {_SECTION_KEY.fullmatch(row[0]).group(1).upper() for row in pairs}
    shape["ancillary_section_key_pairs"] = len(pairs)
    shape["ancillary_tables_section_key_candidate"] = int(
        len(pairs) == len(keys) >= 3
        and len(data) - len(pairs) <= 1
        and (len(pairs) == len(data) or re.fullmatch(r"LEGENDA\s*:?", " ".join(data[0]), re.I))
        and not shape["ancillary_rows_with_standalone_date"]
        and not shape["ancillary_rows_with_identifier"]
    )
    return shape



def _positive_overlap(a, b):
    return (
        a is not None and b is not None
        and max(a[0], b[0]) < min(a[2], b[2])
        and max(a[1], b[1]) < min(a[3], b[3])
    )


def _ancillary_identity_summary(ancillary, main_by_identifier):
    """Compare exact identifiers privately; geometry is evidence, not a row disposition."""
    counts = Counter(dict.fromkeys((
        "ancillary_identifier_only_rows",
        "ancillary_identifier_rows_all_tokens_in_main",
        "ancillary_identifier_rows_any_token_missing_from_main",
        "ancillary_identifier_only_rows_unique_single_id_main_match",
        "ancillary_identifier_only_rows_unique_match_same_page",
        "ancillary_identifier_only_rows_unique_match_overlaps_main_id_cell",
    ), 0))
    for page_no, row, box in ancillary:
        cells = [cell for cell in row if cell]
        ids = {value for cell in cells for value in _strict_identifiers(cell)}
        if not ids:
            continue
        all_matched = all(value in main_by_identifier for value in ids)
        counts["ancillary_identifier_rows_all_tokens_in_main"] += all_matched
        counts["ancillary_identifier_rows_any_token_missing_from_main"] += not all_matched
        identifier_only = len(cells) == len(ids) == 1 and cells[0].upper() in ids
        counts["ancillary_identifier_only_rows"] += identifier_only
        if not identifier_only:
            continue
        matches = main_by_identifier.get(next(iter(ids)), ())
        if len(matches) != 1 or not matches[0][1]:
            continue
        counts["ancillary_identifier_only_rows_unique_single_id_main_match"] += 1
        other_page, _, other_box = matches[0]
        if page_no == other_page:
            counts["ancillary_identifier_only_rows_unique_match_same_page"] += 1
            counts["ancillary_identifier_only_rows_unique_match_overlaps_main_id_cell"] += _positive_overlap(
                box, other_box
            )
    return counts

def profile_pages(pages, role):
    if role not in PINS or not (1 <= len(pages) <= 35):
        raise ValueError("Population or page bound")
    totals = Counter(dict.fromkeys(("pages_with_one_exact_header_table", "other_nonempty_tables",
        "shaped_rows", "unclassified_rows", "blank_identifier_rows", "malformed_identifier_rows",
        "multiple_identifier_rows", "invalid_section_rows", "invalid_listed_date_rows",
        "unrecognized_listed_marker_rows", "date_tokens", "invalid_date_tokens",
        "rows_with_exactly_one_date_token", "date_tokens_outside_expected_row_bands"), 0))
    id_counts, known_statuses, update_dates = Counter(), Counter(), Counter()
    page_rows = []
    malformed_shapes = Counter()
    width = 8 if role == "listed" else 5
    header = _LISTED_HEADER if role == "listed" else _APPLICANT_HEADER
    row_bound = 0
    main_by_identifier = defaultdict(list)
    ancillary_identity_rows = []
    for page_no, page in enumerate(pages):
        if not (0 < page.width <= 2500 and 0 < page.height <= 2500):
            raise ValueError("Page geometry bound")
        count = 0
        try:
            if role == "listed":
                margin = page.crop((0, 0, page.width, page.height * .25)).extract_text() or ""
                if len(margin) > 18000:
                    raise ValueError("Margin text bound")
                update_dates.update(set(filter(None, (_iso_if_valid(s) for s in UPDATE.findall(margin)))))
            candidates = 0
            tables = page.find_tables()
            if len(tables) > 25:
                raise ValueError("Page table bound")
            other_tables = []
            data_boxes = []
            for table in tables:
                rows = [[_clean(cell) for cell in row] for row in table.extract()]
                row_bound += len(rows)
                if row_bound > 7000 or any(len(row) > 35 for row in rows):
                    raise ValueError("Document row or column bound")
                if not any(any(row) for row in rows):
                    continue
                headers = [i for i, row in enumerate(rows) if row == header]
                if not headers:
                    totals["other_nonempty_tables"] += 1
                    if role == "applicant":
                        totals["other_tables_with_explicit_legend_shape"] += _explicit_legend(rows)
                        other_tables.append((rows, table.bbox))
                        for i, row in enumerate(rows):
                            if any(row):
                                box = table.rows[i].bbox if i < len(table.rows) else None
                                ancillary_identity_rows.append((page_no, row, box))
                    continue
                candidates += 1
                data_boxes.append(table.bbox)
                indices = []
                for i, row in enumerate(rows):
                    if not any(row) or i in headers:
                        continue
                    if role == "listed" and (row[0].startswith(("PREFETTURA", "Sezione ")) or row[0] == "**DATI NON ORDINATI**"):
                        continue
                    if i < headers[0] or len(row) != width or not row[0] or (role == "applicant" and not row[1]):
                        totals["unclassified_rows"] += 1
                        continue
                    count += 1
                    indices.append(i)
                    identifiers = _strict_identifiers(row[3])
                    id_counts.update(identifiers)
                    if role == "applicant" and identifiers:
                        cells = getattr(table.rows[i], "cells", ()) if i < len(table.rows) else ()
                        identifier_cell = cells[3] if len(cells) > 3 else None
                        for identifier in identifiers:
                            main_by_identifier[identifier].append((page_no, len(identifiers) == 1, identifier_cell))
                    totals["blank_identifier_rows"] += not row[3]
                    totals["malformed_identifier_rows"] += bool(row[3] and not identifiers)
                    totals["multiple_identifier_rows"] += len(identifiers) > 1
                    if role == "applicant" and row[3] and not identifiers:
                        malformed_shapes[_malformed_shape(row[3])] += 1
                    try:
                        _sections(row[-1])
                    except RuntimeError:
                        totals["invalid_section_rows"] += 1
                    if role == "listed":
                        totals["invalid_listed_date_rows"] += not (_iso_if_valid(row[4]) and _iso_if_valid(row[5]))
                        try:
                            known_statuses[_listed_status(row[6])] += 1
                        except RuntimeError:
                            totals["unrecognized_listed_marker_rows"] += 1
                if role == "applicant":
                    totals.update(applicant_date_profile(page, table, indices))
            for rows, box in other_tables:
                totals.update(_other_applicant_table(rows, box, data_boxes[0] if candidates == 1 else None))
            totals["pages_with_one_exact_header_table"] += candidates == 1
        finally:
            page.close()
        page_rows.append(count)
    if role == "applicant":
        totals.update(_ancillary_identity_summary(ancillary_identity_rows, main_by_identifier))
    totals["shaped_rows"] = sum(page_rows)
    return {"pages": len(pages), "page_shaped_rows": page_rows, **totals,
            "repeated_identifier_values": sum(n > 1 for n in id_counts.values()),
            "malformed_identifier_shapes": dict(sorted(malformed_shapes.items())),
            "listed_status_signal_counts": dict(sorted(known_statuses.items())),
            "listed_margin_update_date_pages": dict(sorted(update_dates.items()))}


def pdf_profile(raw, role):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Wrong document type")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return profile_pages(pdf.pages, role)


def audit(store, *, scanner=pdf_profile):
    report = {"scope": SCOPE, "robot_revision": ROBOT_REVISION, "landing_sha_verified": False,
              "official_edition_date_approved": False, "publication_eligible": False,
              "rows_released": 0, "source_writes": 0, "pdfs": {}}
    try:
        raw = _read(store, *LANDING_PIN, 300000)
        report["landing_sha_verified"] = True
        report["official_attachment_labels"] = landing_profile(raw)
    except Exception:
        report["landing_profile_unverified"] = True
    for role, (_, digest, size) in PINS.items():
        item = report["pdfs"][role] = {"pdf_sha_verified": False}
        try:
            raw = _read(store, digest, size, 1200000)
            item["pdf_sha_verified"] = True
            item["profile"] = scanner(raw, role)
        except Exception:
            item["profile_unverified"] = True
    return report


def main():
    try:
        cfg = StoreConfig.from_env()
        report = audit(EvidenceStore(client_for(cfg), cfg))
    except Exception:
        report = {"scope": SCOPE, "protected_readback_unavailable": True, "publication_eligible": False}
    print(json.dumps(report, sort_keys=True))
    return 0 if "official_attachment_labels" in report and all(
        "profile" in report["pdfs"][role] for role in PINS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
