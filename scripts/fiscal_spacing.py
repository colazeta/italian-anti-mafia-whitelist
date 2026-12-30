"""Private, two-reader verification of wrapped cells in the Pesaro-Urbino edition."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import logging
import os
from pathlib import Path
import re

from white_list_archive.parsers import pesaro_urbino_combined as parser
from white_list_archive.publishing import companies
from white_list_archive.semantic import edition_positions, fiscal_audit as fiscal
from white_list_archive.semantic.fiscal_pairs import compact, inside

SOURCE = "pesaro-urbino-combined"
SIZE = 685269
PAGE_ROWS = (10,) + (24,) * 19 + (18,)
SELECTION = "3a134507e41e9b1dfb07d35fe0fc086ed08a2d1f01bfcee51be549fbf92a892d"
CONFIG = "9710ef5c9b5c41dda8780fe7296e3585cc0574da69f51d8ca12b4bc16f23631a"
# All 484 complete records including historical identifiers, in original ordinal
# order, from the approved historical registry c1f935b5…225b7.
RECORDS = "b447b91e0a1f026ca82917228289d1a6310124dfc64f45543c3e3c856b8b9e14"


def _digest(data):
    return companies.digest(companies.encode(data))


def _settings(current):
    item, = (r for r in current if r["source_key"] == SOURCE)
    sources = json.loads(Path("data/publication/multi_prefecture_pilot.json").read_bytes())["sources"]
    cfg, = (r for r in sources if r["source_key"] == SOURCE)
    if (_digest(item) != SELECTION or _digest(cfg) != CONFIG or not edition_positions.reviewed(cfg)
            or fiscal.key(item) != fiscal.key(cfg) or item["sha256"] != cfg["sha256"]):
        raise ValueError("Selection changed")
    return cfg


def _reading(box, text, words):
    return bool(box and compact(text) and inside(box, words) == compact(text))


def _cell(value, box, header, words):
    """Match the full two lines by value and physical order. Never join separate cells."""
    if (not box or not header or any(abs(box[i] - header[i]) > 0.5 for i in (0, 2))
            or not re.fullmatch(r"[A-Z0-9]+\n[A-Z0-9]+", value)):
        return None
    x0, y0, x1, y1 = box
    parts = [w for w in words if x0 <= (w[0] + w[2])/2 < x1 and y0 <= (w[1] + w[3])/2 < y1]
    if len(parts) != 2:
        return None
    first, second = sorted(parts, key=lambda w: w[1] + w[3])
    if (any(w[0] < x0 - 0.5 or w[2] > x1 + 0.5 or w[0] >= w[2] or w[1] >= w[3] for w in parts)
            or first[5:7] == second[5:7] or (first[1] + first[3])/2 >= second[1]
            or value.split("\n") != [first[4], second[4]]):
        return None
    token = first[4] + second[4]
    return token if fiscal.valid_cf(token) else None


def _page(page, other, index, cfg, records, verified, counts):
    if (page.rotation or other.rotation or abs(page.width - other.rect.width) > 0.5
            or abs(page.height - other.rect.height) > 0.5):
        raise ValueError("Unbound page")
    grid = parser._company_table(page, index)
    if len(grid) != PAGE_ROWS[index-1] + 3:
        raise ValueError("Page profile changed")
    (table_index, table), = ((i, t) for i, t in enumerate(page.find_tables(), 1) if t.extract() == grid)
    words = other.get_text("words", sort=True)
    header = table.rows[0].cells
    headings = all(_reading(header[i], grid[0][i], words) for i in (0, 2))
    for i, (values, row) in enumerate(zip(grid[3:], table.rows[3:], strict=True), 4):
        record = parser._record_from_cells(values, cfg, len(records) + 1)
        records.append(dict(record, parser_name=parser.PARSER_NAME, parser_version=parser.PARSER_VERSION))
        raw = record["identifier_field_raw"]
        if (record["identifiers"] or not re.fullmatch(r"[A-Z0-9]+ [A-Z0-9]+", raw)
                or not fiscal.valid_cf(raw.replace(" ", ""))):
            continue
        if not headings:
            counts["heading"] += 1
            continue
        name, _, box = row.cells[:3]
        if (not _reading(name, values[0], words) or not box
                or any(abs(name[j] - box[j]) > 0.5 for j in (1, 3))):
            counts["row"] += 1
            continue
        token = _cell(values[2], box, header[2], words)
        if not token or raw.replace(" ", "") != token:
            counts["cell"] += 1
            continue
        # The locator is only an index into the already bound edition.
        # Page, table, row and column come from the physical grid.
        verified[record["record_locator"]] = (token, (index, table_index, i, 3))
        counts["verified"] += 1


def _read(raw, cfg):
    import fitz
    import pdfplumber

    records, verified, counts = [], {}, Counter()
    with pdfplumber.open(io.BytesIO(raw)) as pdf, fitz.open(stream=raw, filetype="pdf") as doc:
        if len(pdf.pages) != len(PAGE_ROWS) or len(doc) != len(PAGE_ROWS):
            raise ValueError("Page count changed")
        for index, page in enumerate(pdf.pages, 1):
            _page(page, doc[index-1], index, cfg, records, verified, counts)
            page.close()
    if (len(verified) != counts["verified"]
            or len({position for _, position in verified.values()}) != len(verified)):
        raise ValueError("Nonunique cell")
    return records, verified, counts


def _overlay(scope, verified):
    """Return a private copy for the selected audit only. Reject any other edition or order."""
    def apply(groups):
        rows = groups.get(scope)
        if not rows or _digest(rows) != RECORDS:
            raise ValueError("Fiscal spacing edition changed")
        updated = []
        for row in rows:
            evidence = verified.get(row["record_locator"])
            if evidence:
                token, _ = evidence
                if (row["identifiers"] or not fiscal.valid_cf(token)
                        or row["identifier_field_raw"].replace(" ", "") != token):
                    raise ValueError("Fiscal spacing row changed")
                row = dict(row, identifiers=[token])
            updated.append(row)
        result = groups.copy()
        result[scope] = updated
        return result

    return apply


def review(store, current):
    """Return a private callback and a separate log-safe report. No writes or new acquisition."""
    stage = "selection"
    previous = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            cfg = _settings(current)
            stage = "original"
            raw = store.read_digest_verified(cfg["sha256"])
            if len(raw) != SIZE or companies.digest(raw) != cfg["sha256"]:
                raise ValueError("Original changed")
            stage = "readers"
            records, verified, counts = _read(raw, cfg)
            stage = "binding"
            scope = fiscal.key(cfg)
            apply = _overlay(scope, verified)
            enriched = apply({scope: records})[scope]
            before, after = fiscal.measure(records), fiscal.measure(enriched)
            n = len(verified)
            if (before["unresolved"] - after["unresolved"] != n
                    or after["cf_valid"] - before["cf_valid"] != n
                    or after["valid_rows"] - before["valid_rows"] != n
                    or any(before[k] != after[k] for k in ("rows", "confirmed_single", "vat", "numeric"))):
                raise ValueError("Unbalanced fiscal evidence")
            report = dict(status="checked", rows=len(records), candidates=counts.total(),
                          verified=n, publication_approved=False)
            if not n and counts:
                report["first_check"] = counts.most_common(1)[0][0]
            return apply if n else None, report
    except Exception:
        return None, dict(status="held_" + stage, publication_approved=False)
    finally:
        logging.disable(previous)
