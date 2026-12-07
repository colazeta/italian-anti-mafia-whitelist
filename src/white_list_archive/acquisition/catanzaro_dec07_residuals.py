"""Finite diagnosis of the exact 7 December residuals reported by #473."""
from collections import Counter
from io import BytesIO
import json
import re

import pdfplumber

from .catanzaro_dec07_layout import AUTHORITY, PINS, PRIOR, REVISION
from .dec03_family_census import _bounded_rows, _header, _header_key, _verified, _width, prior_headers
from white_list_archive.parsers import catanzaro_tables as cz

_COUNTERS = {"listed": (1684, 1, 1), "applicant": (301, 1, 0)}


def residual_shape(cells, *, width, detail_role, header_present):
    if _header(cells):
        return "header_variant" if len(cells) == width else "header_width_changed"
    nonempty = [cell for cell in cells if cell]
    joined = " ".join(nonempty).casefold()
    if len(nonempty) == 1 and re.fullmatch(r"(?:pag(?:ina)?\.?\s*\d+(?:\s*[/−-]\s*\d+)?|\*+)", joined):
        return "explicit_layout_marker"
    if detail_role:
        return "detail_shape_without_section" if header_present else "detail_shape_without_matched_header"
    return "nonstandard_single_cell" if len(nonempty) == 1 else "unresolved_multicell_shape"


def section_above_table(page):
    tables = page.find_tables()
    if len(tables) != 1:
        return "table_boundary_unavailable"
    top = min(tables[0].bbox[1], 230)
    if not 0 < top <= page.height:
        return "table_boundary_unavailable"
    heading = page.crop((0, 0, page.width, top)).extract_text() or ""
    if len(heading) > 2500:
        return "heading_exceeds_bound"
    hits = cz._SECTION.findall(heading)
    codes = {int(hit) if hit.isdigit() else cz._ROMAN[hit.upper()] for hit in hits}
    if not codes:
        return "no_section_code_above_table"
    return "one_section_code_above_table" if len(codes) == 1 else "multiple_section_codes_above_table"


def _scan(previous, raw, role):
    with pdfplumber.open(BytesIO(previous)) as pdf:
        headers = prior_headers(pdf.pages, AUTHORITY, role)
    width = _width(AUTHORITY, role)
    idcol = 3 if role == "listed" else 2
    physical = 0
    anomalies = []
    sections = []
    last_page = None
    local_anchor = False
    section = None
    with pdfplumber.open(BytesIO(raw)) as pdf:
        for pno, _, page, cells in _bounded_rows(pdf.pages):
            physical += 1
            if pno != last_page:
                last_page, local_anchor, section = pno, False, None
                if role == "listed":
                    try:
                        section = cz._section_from_page(page, page_number=pno)
                    except (ValueError, RuntimeError):
                        if sections:
                            raise ValueError("Section anomaly count drift")
                        sections.append(section_above_table(page))
            exact_width = len(cells) == width
            header = exact_width and _header(cells)
            if header:
                local_anchor = _header_key(cells) in headers
                if local_anchor:
                    continue
            if exact_width and not any(cells):
                continue
            if role == "applicant" and local_anchor and cells == ("", "", "*", "", ""):
                continue
            detail_shape = exact_width and bool(cells[0]) and cells[idcol].startswith("*")
            if not header and detail_shape and local_anchor and (role == "applicant" or section is not None):
                continue
            if anomalies:
                raise ValueError("Residual count drift")
            anomalies.append(residual_shape(cells, width=width, detail_role=detail_shape,
                                            header_present=local_anchor))
    if (physical, len(anomalies), len(sections)) != _COUNTERS[role]:
        raise ValueError("Protected baseline drift")
    return {"residual_shape_counts": dict(Counter(anomalies)),
            "section_heading_shape_counts": dict(Counter(sections))}


def audit(store, *, inspect=_scan):
    results = []
    for role, _, digest, size, _ in PINS:
        item = {"population": role, "current_sha256": digest, "verified": False}
        try:
            raw = _verified(store, (role, digest, size))
            previous = _verified(store, PRIOR[role])
            item.update(inspect(previous, raw, role))
            item["verified"] = True
        except Exception as exc:
            item["error_type"] = type(exc).__name__
        results.append(item)
    return {"scope": "catanzaro_december_07_exact_residual_shapes",
            "results": results, "robot_revision": REVISION,
            "logical_population_approved": False, "privacy_approved": False,
            "public_release_eligible": False, "public_promotions": 0, "postgresql_writes": 0}


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    report = audit(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return int(any(not item["verified"] for item in report["results"]))


if __name__ == "__main__":
    raise SystemExit(main())
