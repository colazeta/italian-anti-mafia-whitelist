"""Reconcile both roles inside the same private grid. No persistent row data."""
from collections import Counter
from datetime import date, datetime
from hashlib import sha256
from io import BytesIO
import re

import check_monza_observation as grid


def _date(value):
    if not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", value or ""):
        return None
    try:
        stamp = datetime.strptime(value, "%d/%m/%Y").date()
    except ValueError:
        return None
    return stamp if date(2012, 1, 1) <= stamp <= grid._AS_OF else None


def _listing(page, boxes, left, right, aligned):
    if not aligned or left[2] != right[2] or left[4:] != right[4:]:
        return False
    name, seat, key, work, first, renewal, listed = left
    end = _date(listed)
    if not end or not grid._identifier(key):
        return False
    if not all(grid._name(v) for v in (name, seat, work)):
        return False
    if first and (not (start := _date(first)) or start > end):
        return False
    # A separately dated permanence request does not erase the earlier
    # documented listing. Never count that request as a second observation.
    if renewal and (not (later := _date(renewal)) or later <= end):
        return False
    # Check ink and empty cells on the original at 144 dpi, not just text.
    return all(grid._blank(page, boxes[i]) == (not left[i]) for i in (4, 5, 6))


def _compare(doc, other, *, fiscal=None):
    literals = []
    eligible = []
    counts = Counter()

    def observe(page, boxes, left, right, aligned):
        counts["combined_rows"] += 1
        if aligned:
            counts["aligned_geometry"] += 1
            counts["dated_listing_rows"] += int(bool(_date(left[6])))
            counts["renewal_rows"] += int(bool(left[5]))
        literals.append((left[0], left[2]))
        eligible.append((_listing(page, boxes, left, right, aligned), bool(left[5])))

    # The unmodified application test also vetoes repetition anywhere on
    # the 220 pages. A key from an incomplete box still blocks an addition.
    rows = grid._read(doc, other, inspect_row=observe)
    applicants = grid._count(doc, rows)
    names = Counter(r[0] for r in rows)
    codes = Counter(r[1] for r in rows)
    listed = legacy = 0
    for (name, code, page_index, application), (selected, renewal), raw in zip(rows, eligible, literals, strict=True):
        if selected and application is not None:
            raise ValueError("Overlapping roles")
        if (fiscal is not None and application and names[name] == codes[code] == 1
                and all(grid._blank(doc[page_index], box) for box in application)):
            fiscal["applicant"].append(raw)
        if selected and names[name] == codes[code] == 1:
            if fiscal is not None:
                fiscal["listed"].append(raw)
            listed += 1
            legacy += int(not renewal)
    if applicants != 49 or len(rows) != grid._ROWS:
        raise ValueError("Baseline mismatch")
    return dict(counts, listed=listed, legacy_retained=legacy, applicant=applicants,
                listed_rows=counts["dated_listing_rows"], applicant_rows=applicants,
                held_rows=len(rows) - listed - applicants)


def diagnostics(raw, *, fiscal=None):
    import fitz
    import pdfplumber

    if len(raw) != grid.SIZE or sha256(raw).hexdigest() != grid.DIGEST:
        raise ValueError("Unexpected Monza PDF")
    with fitz.open(stream=raw, filetype="pdf") as doc, pdfplumber.open(BytesIO(raw)) as other:
        return _compare(doc, other, fiscal=fiscal)


def review_metrics(counts):
    if (counts["legacy_retained"] != 106 or counts["listed"] < 106 or counts["applicant"] != 49 or counts["held_rows"] < 10
            or counts["listed"] + counts["applicant"] + counts["held_rows"] != grid._ROWS):
        raise ValueError("No releasable pair")
    return counts
