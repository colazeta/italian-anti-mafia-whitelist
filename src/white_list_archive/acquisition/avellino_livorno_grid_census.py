"""Independent ruled-grid diagnostics on the three previously read-back pins.

A grid row or date-shaped token is not an approved observation or edition.
No source cells, positions, identifiers or exception text leave the scanner.
"""
from collections import Counter
from io import BytesIO
import json
import os
from pathlib import Path
import re

import pdfplumber

from . import avellino_livorno_review as prior
from . import auto_transform as transform
from white_list_archive.parsers import avellino_positioned as positioned

MARKER = "Census pinned Avellino and Livorno physical grids"
SCOPE = "avellino_livorno_ruled_grid_census"
MAX_TABLES = 300
MAX_CELLS = 100_000

_HEADER_GROUPS = (
    r"\b(?:denominazione|ragione sociale|impresa|ditta)\b",
    r"\b(?:partita iva|codice fiscale|p\.?\s*iva|c\.?\s*f\.?)\b",
    r"\b(?:sede|indirizzo)\b",
    r"\b(?:attivit[aà]|settore|sezione)\b",
    r"\b(?:data|scadenza|istanza|rinnovo|aggiornamento)\b",
)
_DATE_SHAPE = re.compile(r"\d{1,2}[./-]\d{1,2}[./-]\d{4}")
_TOKEN16 = re.compile(r"(?<![A-Z0-9])[A-Z0-9]{16}(?![A-Z0-9])", re.I)


def grid_page(page, layout):
    """Count physical grid rows, then compare legacy anchors to those rows.

    Only line-based tables count as physical grid evidence. Failure to detect
    a table must not be interpreted as absence of rows or a population.
    """
    counts = Counter()
    widths = Counter()
    rows_geometry = []
    tables = page.find_tables()
    if len(tables) > MAX_TABLES:
        raise ValueError("table bound")
    counts["tables"] = len(tables)
    for table in tables:
        values = table.extract()
        if len(values) != len(table.rows):
            raise ValueError("row geometry mismatch")
        for cells, row in zip(values, table.rows, strict=True):
            counts["cells"] += len(cells)
            if counts["cells"] > MAX_CELLS or len(cells) != len(row.cells):
                raise ValueError("cell bound or mismatch")
            counts["physical_rows"] += 1
            widths[str(len(cells))] += 1
            text = [" ".join((cell or "").split()) for cell in cells]
            joined = " ".join(text).strip()
            counts["text_chars"] += len(joined)
            if counts["text_chars"] > prior.MAX_TEXT:
                raise ValueError("text bound")
            if not joined:
                counts["blank_rows"] += 1
                continue
            header = sum(bool(re.search(pattern, joined.casefold()))
                         for pattern in _HEADER_GROUPS) >= 3
            if header:
                counts["header_shaped_rows"] += 1
            else:
                counts["other_nonblank_rows"] += 1
                counts["other_rows_with_date_shape"] += int(bool(_DATE_SHAPE.search(joined)))
                counts["other_rows_with_16char_token"] += int(bool(_TOKEN16.search(joined)))
                if row.bbox is None:
                    raise ValueError("missing row bbox")
                rows_geometry.append(row.bbox)
    if layout is not None:
        words = page.extract_words(use_text_flow=False, keep_blank_chars=False,
                                   x_tolerance=2, y_tolerance=3)
        counts["words"] = len(words)
        if len(words) > prior.MAX_WORDS:
            raise ValueError("word bound")
        anchors = [a for a in positioned._date_spans(words)
                   if layout.anchor_x_min <= float(a["x0"]) < layout.anchor_x_max]
        counts["legacy_anchors"] = len(anchors)
        hits = Counter()
        for a in anchors:
            x = (float(a["x0"]) + float(a["x1"])) / 2
            y = (float(a["top"]) + float(a["bottom"])) / 2
            matches = [i for i, (x0, y0, x1, y1) in enumerate(rows_geometry)
                       if x0 <= x < x1 and y0 <= y < y1]
            if len(matches) == 1:
                counts["anchors_in_one_other_row"] += 1
                hits[matches[0]] += 1
            elif matches:
                counts["anchors_in_multiple_other_rows"] += 1
            else:
                counts["anchors_outside_other_rows"] += 1
        counts["other_rows_without_anchor"] = len(rows_geometry) - len(hits)
        counts["other_rows_with_multiple_anchors"] = sum(n > 1 for n in hits.values())
    return counts, widths


def profile_pdf(raw, authority, role):
    if len(raw) > prior.MAX_ATTACHMENT or not raw.startswith(b"%PDF-"):
        raise ValueError("invalid bounded PDF")
    layout = None
    if authority == "avellino":
        layout = positioned._LISTED if role == "listed" else positioned._APPLICANTS
    totals, widths = Counter(), Counter()
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= prior.MAX_PAGES:
            raise ValueError("page bound")
        totals["pages"] = len(pdf.pages)
        for page in pdf.pages:
            try:
                counts, page_widths = grid_page(page, layout)
                totals.update(counts)
                widths.update(page_widths)
                totals["pages_with_grid"] += int(counts["tables"] > 0)
                for key, bound in (("tables", MAX_TABLES), ("cells", MAX_CELLS),
                                   ("text_chars", prior.MAX_TEXT), ("words", prior.MAX_WORDS)):
                    if totals[key] > bound:
                        raise ValueError("document bound")
            finally:
                page.close()
    keys = ("pages", "pages_with_grid", "tables", "physical_rows", "blank_rows",
            "header_shaped_rows", "other_nonblank_rows", "other_rows_with_date_shape",
            "other_rows_with_16char_token")
    if layout is not None:
        keys += ("legacy_anchors", "anchors_in_one_other_row",
                 "anchors_in_multiple_other_rows", "anchors_outside_other_rows",
                 "other_rows_without_anchor", "other_rows_with_multiple_anchors")
    return {**{key: totals[key] for key in keys}, "column_width_counts": dict(widths),
            "grid_detected_on_all_pages": totals["pages_with_grid"] == totals["pages"],
            "logical_census_approved": False}


def run_if_selected(state, store, revision, event, selected_push):
    if (os.environ.get("GITHUB_JOB") != "transform" or event != "push"
            or not selected_push(marker=MARKER)):
        return None
    if revision != prior.REVISION:
        return {"scope": SCOPE, "report_verified": False,
                "status": "frozen_revision_mismatch", "approvals": 0,
                "publications": 0, "database_writes": 0}
    try:
        catalog = json.loads(Path("data/source_registry/prefecture_robots.json").read_text(encoding="utf-8"))
        proofs, result = prior.audit(state, store, catalog, scanner=profile_pdf)
        result.update(scope=SCOPE, robot_revision=revision)
        transform.persist_operational_report(store, {"summary": result, "proofs": proofs})
        return {**result, "report_verified": True}
    except Exception:
        return {"scope": SCOPE, "report_verified": False,
                "status": "review_or_readback_failed", "approvals": 0,
                "publications": 0, "database_writes": 0}
