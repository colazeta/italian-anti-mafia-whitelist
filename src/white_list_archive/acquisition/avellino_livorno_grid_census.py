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



# Independent identifier-shaped visual lines, not date-derived row boundaries.
BAND_MARKER = "Profile pinned Avellino identifier bands and Livorno columns"
BAND_SCOPE = "avellino_livorno_identifier_column_review"
_ID_SHAPE = re.compile(r"(?:[0-9]{11}|[A-Z]{6}[0-9A-Z]{2}[A-Z][0-9A-Z]{2}[A-Z][0-9A-Z]{3}[A-Z])", re.I)
_ROLE_CLUES = {
    "application": r"\b(?:presentazione (?:dell['’ ]?)?istanza|domanda di iscrizione|richiesta di iscrizione)\b",
    "renewal": r"\b(?:rinnovo|aggiornamento)\b",
    "expiry": r"\b(?:scadenza|validit[aà])\b",
    "listing": r"\b(?:data (?:di )?iscrizione|iscritt[ei])\b",
}
_MATCH_RADII = (3, 6, 12)
_MAX_LINES = 2000


def identifier_lines(words, x_min, x_max):
    """Return visual-line centres of identifier-shaped material, not identities."""
    selected = sorted(
        (w for w in words if x_min <= (float(w["x0"]) + float(w["x1"])) / 2 < x_max),
        key=lambda w: (float(w["top"]), float(w["x0"])),
    )
    lines = []
    for word in selected:
        top = float(word["top"])
        if not lines or top - float(lines[-1][0]["top"]) > 2:
            lines.append([])
        lines[-1].append(word)
    if len(lines) > _MAX_LINES:
        raise ValueError("line bound")
    centres = []
    for line in lines:
        # Keep whole words; joining adjacent fragments is a clue only.
        tokens = [re.sub(r"\s+", "", str(w["text"])) for w in sorted(line, key=lambda w: float(w["x0"]))]
        if any(_ID_SHAPE.fullmatch(t) for t in tokens) or _ID_SHAPE.fullmatch("".join(tokens)):
            centres.append(sum((float(w["top"]) + float(w["bottom"])) / 2 for w in line) / len(line))
    return centres, len(lines)


def alignment_counts(left, right, radius):
    """Degree-one correspondence in both directions; no greedy matches."""
    if len(left) > _MAX_LINES or len(right) > _MAX_LINES:
        raise ValueError("alignment bound")
    edges = [[j for j, b in enumerate(right) if abs(a - b) <= radius] for a in left]
    degrees = Counter(j for matches in edges for j in matches)
    return {
        "mutual_unique": sum(len(matches) == 1 and degrees[matches[0]] == 1 for matches in edges),
        "identifier_unmatched": sum(not matches for matches in edges),
        "identifier_multiple_dates": sum(len(matches) > 1 for matches in edges),
        "date_unmatched": len(right) - len(degrees),
        "date_multiple_identifiers": sum(n > 1 for n in degrees.values()),
    }


def band_page(page, layout):
    words = page.extract_words(use_text_flow=False, keep_blank_chars=False,
                               x_tolerance=2, y_tolerance=3)
    if len(words) > prior.MAX_WORDS:
        raise ValueError("word bound")
    _, x_min, x_max = next(c for c in layout.columns if c[0] == "identifier")
    ids, lines = identifier_lines(words, x_min, x_max)
    dates = [(float(a["top"]) + float(a["bottom"])) / 2
             for a in positioned._date_spans(words)
             if layout.anchor_x_min <= float(a["x0"]) < layout.anchor_x_max]
    counts = Counter(words=len(words), identifier_band_lines=lines,
                     identifier_shaped_lines=len(ids), legacy_date_anchors=len(dates))
    for radius in _MATCH_RADII:
        counts.update({f"within_{radius}pt_{key}": val
                       for key, val in alignment_counts(ids, dates, radius).items()})
    return counts


def column_page(page):
    """Report only closed header/role clues per physical column; no raw values."""
    counts = Counter()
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
            if len(cells) != 4:
                counts["non_four_column_rows"] += 1
                continue
            cleaned = [" ".join((cell or "").casefold().split()) for cell in cells]
            joined = " ".join(cleaned).strip()
            counts["text_chars"] += len(joined)
            if counts["text_chars"] > prior.MAX_TEXT:
                raise ValueError("text bound")
            if not joined:
                counts["blank_rows"] += 1
                continue
            header = sum(bool(re.search(p, joined)) for p in _HEADER_GROUPS) >= 3
            counts["header_shaped_rows" if header else "other_nonblank_rows"] += 1
            for i, cell in enumerate(cleaned, 1):
                prefix = f"column_{i}_"
                if header:
                    for k, pattern in enumerate(_HEADER_GROUPS):
                        counts[prefix + f"header_group_{k+1}"] += int(bool(re.search(pattern, cell)))
                else:
                    counts[prefix + "nonblank"] += int(bool(cell))
                    counts[prefix + "date_shape"] += int(bool(_DATE_SHAPE.search(cell)))
                    counts[prefix + "token16"] += int(bool(_TOKEN16.search(cell)))
                for key, pattern in _ROLE_CLUES.items():
                    kind = "header" if header else "other"
                    counts[prefix + kind + "_" + key + "_clue"] += int(bool(re.search(pattern, cell)))
    return counts


def profile_bands_and_columns(raw, authority, role):
    if len(raw) > prior.MAX_ATTACHMENT or not raw.startswith(b"%PDF-"):
        raise ValueError("invalid bounded PDF")
    if authority == "avellino" and role in {"listed", "applicant"}:
        layout = positioned._LISTED if role == "listed" else positioned._APPLICANTS
        scanner = lambda page: band_page(page, layout)
    elif authority == "livorno" and role == "listed":
        scanner = column_page
    else:
        raise ValueError("unexpected review scope")
    totals = Counter()
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if not 0 < len(pdf.pages) <= prior.MAX_PAGES:
            raise ValueError("page bound")
        totals["pages"] = len(pdf.pages)
        for page in pdf.pages:
            try:
                totals.update(scanner(page))
                for key, bound in (("tables", MAX_TABLES), ("cells", MAX_CELLS),
                                   ("text_chars", prior.MAX_TEXT), ("words", prior.MAX_WORDS)):
                    if totals[key] > bound:
                        raise ValueError("document bound")
            finally:
                page.close()
    # Sparse counters are diagnostic only. A missing clue never proves absence.
    return {"aggregate_clues": dict(totals), "logical_census_approved": False,
            "population_approved": False, "privacy_approved": False}


def band_review_complete(result):
    """Receipt persistence alone is not successful completion of all profiles."""
    expected = sum(len(entries) for entries in prior.PINS.values())
    return (result.get("scope") == BAND_SCOPE and result.get("report_verified") is True
            and result.get("originals_expected") == expected
            and result.get("originals_verified") == expected
            and result.get("profiles_completed") == expected)


def run_if_selected(state, store, revision, event, selected_push):
    if os.environ.get("GITHUB_JOB") != "transform" or event != "push":
        return None
    band_selected = selected_push(marker=BAND_MARKER)
    grid_selected = selected_push(marker=MARKER)
    if not band_selected and not grid_selected:
        return None
    if band_selected and grid_selected:
        return {"scope": BAND_SCOPE, "report_verified": False,
                "status": "ambiguous_review_marker", "approvals": 0,
                "publications": 0, "database_writes": 0}
    scope = BAND_SCOPE if band_selected else SCOPE
    scanner = profile_bands_and_columns if band_selected else profile_pdf
    if revision != prior.REVISION:
        return {"scope": scope, "report_verified": False,
                "status": "frozen_revision_mismatch", "approvals": 0,
                "publications": 0, "database_writes": 0}
    try:
        catalog = json.loads(Path("data/source_registry/prefecture_robots.json").read_text(encoding="utf-8"))
        proofs, result = prior.audit(state, store, catalog, scanner=scanner)
        result.update(scope=scope, robot_revision=revision)
        transform.persist_operational_report(store, {"summary": result, "proofs": proofs})
        return {**result, "report_verified": True}
    except Exception:
        return {"scope": scope, "report_verified": False,
                "status": "review_or_readback_failed", "approvals": 0,
                "publications": 0, "database_writes": 0}
