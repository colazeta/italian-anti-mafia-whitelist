"""Private cross-reader counts for two individually labelled originals.

These are incomplete populations. No paired receipt, edition, business status
or public position can be inferred from this diagnostic.
"""
from collections import Counter
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import re

from .first_edition import _PDFIUM
from .rovigo_intake import _columns, _dates, _IDS

HOST = "https://prefettura.interno.gov.it"
# Robot-state baab1ea5b6373919326ecb2a1b2a49f72af80d97. The date is a
# calendar ceiling from the first observed link, never an edition date.
PINS = {
    "trieste": ("applicant",
        HOST + "/it/prefetture/trieste/elenco-imprese-richiedenti-iscrizione-white-list-29-dl-240614-n",
        HOST + "/sites/default/files/99/2026-12/elenco-ditte-richiedenti-l-iscrizione_3.pdf",
        "0817116de8a8cfcba7c685799b2fa3d4ee015d3d9bafc7afa6bab4fc23fad1be", 160737,
        "2026-12-23T11:42:42.060599+00:00"),
    "isernia": ("listed",
        HOST + "/it/prefetture/isernia/elenco-imprese-iscritte",
        HOST + "/sites/default/files/11/2026-11/elenco_ditte_iscritte_alla_w-25.11.2026.pdf",
        "5f4272d304079c9cb81dce645aa8e0ff95e564f08c31a11fe476ccb8612dd57b", 2428389,
        "2026-11-26T14:05:56.619678+00:00"),
}


def review(report, links, raw, receipt, captured):
    """Call only after the census has verified every landing and labelled target."""
    key = report["authority_key"]
    role, page, url, digest, size, first = PINS[key]
    obs = report["document_observations"][url]
    meta = report["resources"][url]
    if (links != [(page, url, role)] or obs.get("landing_page") != page
            or obs.get("first_seen_at") != first or obs.get("last_seen_at") != report["checked_at"]
            or url not in report["discovered_documents"] or url not in report["captured_urls"]
            or meta.get("resolved_url") != url or receipt.get("sha256") != digest
            or receipt.get("byte_size") != size
            or any(str(source.get("content_type", "")).split(";")[0].strip().lower() != "application/pdf"
                   for source in (meta, captured))):
        raise ValueError("Unbound PDF")
    return profile(key, raw)


def _clean(value):
    if len(value or "") > 10_000:
        raise ValueError("Oversized PDF cell")
    return " ".join((value or "").casefold().split())


def _treviso_name_alias(value):
    # This two-word heading already occurs in the Treviso vocabulary.
    # No inference from a generic cell, column ordinal or identifier shape.
    return re.sub(r"\s*/\s*", "/", value) == "ragione/denominazione sociale"


def _treviso_columns(row):
    columns = _columns(row)
    for i, cell in enumerate(row):
        if _treviso_name_alias(cell):
            if i not in columns.get("name", []):
                columns.setdefault("name", []).append(i)
    return columns


def _treviso_nonrecord_clue(row, page_number):
    """Only exact closed labels or a matching physical page marker are non-record clues."""
    from .paired_intake import _TREVISO_LABELS, _TREVISO_PAGE
    filled = [cell for cell in row if cell]
    if not filled:
        return "blank"
    if len(filled) == 1 and page_number is not None:
        marker = _TREVISO_PAGE.fullmatch(filled[0])
        if marker and int(marker[1]) == page_number:
            return "page_number"
    if all(cell in _TREVISO_LABELS for cell in filled):
        return "known_labels"
    return None


def _treviso_bound_key_evidence(row, cols, ceiling, reason):
    """Private, exact-header key alternatives; never assign an invalid or absent field."""
    def value(role):
        positions = cols.get(role, [])
        if len(positions) != 1 or positions[0] >= len(row):
            return ""
        return row[positions[0]]
    name, code, address, stamp = (value(role) for role in
                                   ("name", "identifier", "address", "listing_date"))
    name = "".join(name.split()) if any(c.isalpha() for c in name) else ""
    address = "".join(address.split()) if any(c.isalpha() for c in address) else ""
    code = ("".join(code.split()) if _IDS.fullmatch(code) and not code.isalpha() else "")
    day = (next(_dates(stamp), (None,))[0]
           if re.fullmatch(r"\d{1,2}[./-]\d{1,2}[./-]\d{4}", stamp) else None)
    if not day or not "2012-01-01" <= day <= ceiling:
        day = None
    return name, code, address, day, reason


def _treviso_alternative_summary(evidence, bound_total):
    """Only anonymous counts leave this private, in-memory comparison."""
    counts = Counter()
    if len(evidence) != bound_total:
        return {"incomplete_bound_comparison": 1}
    names = Counter(r[0] for r in evidence if r[0])
    ids = Counter(r[1] for r in evidence if r[1])
    addresses = Counter((r[0], r[2]) for r in evidence if r[0] and r[2])
    for name, code, address, day, reason in evidence:
        if reason == "date_range":
            if name and code and address and not day and ids[code] == 1 and addresses[(name, address)] == 1:
                counts["date_unresolved_unique_documentary_key_clue"] += 1
            else:
                counts["date_unresolved_held"] += 1
        elif reason == "identifier_shape":
            if name and address and day and not code and names[name] == 1 and addresses[(name, address)] == 1:
                counts["identifier_unresolved_unique_documentary_key_clue"] += 1
            else:
                counts["identifier_unresolved_held"] += 1
    return dict(counts)


def _treviso_whole_row_clue(value, page_number):
    """Recognize only bounded institutional wording or an isolated calendar shape."""
    from .treviso_archive_preflight import role as title_role
    from .treviso_edition_evidence import _DATE
    if not value:
        return "blank"
    clue = _treviso_nonrecord_clue((value,), page_number)
    if clue:
        return clue
    if _DATE.fullmatch(value):
        return "calendar_only"
    if (len(value) <= 256 and title_role(value) in {"listed", "applicant"}
            and "treviso" in value and "white list" in value
            and not re.search(r"\b[0-9]{11}\b|\b[A-Za-z0-9]{16}\b", value)):
        return "institutional_title"
    return None


def _table(rows, geometry, width, height, text, role, ceiling, counts, occurrences, verified, *, strict_headers=False, visual_rows=None, visual_verified=None, matched=None, include_identifier=False, column_reader=_columns, header_diagnostics=None, residual_diagnostics=None, exact_payloads=None, page_number=None, alternate_evidence=None, margin_diagnostics=None):
    def diagnose(key):
        if header_diagnostics is not None:
            header_diagnostics[key] += 1
    def residual(key):
        if residual_diagnostics is not None:
            residual_diagnostics[key] += 1

    original_rows = rows
    rows = [tuple(map(_clean, row)) for row in rows]

    def independently_read(i):
        row = rows[i]
        if i >= len(geometry) or len(geometry[i].cells) != len(row):
            return ()
        other = []
        for box in geometry[i].cells:
            if box is None:
                break
            x0, top, x1, bottom = box
            if not (0 <= x0 < x1 <= width and 0 <= top < bottom <= height):
                break
            other.append(_clean(text.get_text_bounded(x0, height-bottom, x1, height-top,
                                                      errors="strict")))
        return tuple(other)

    def unbound(indices):
        if residual_diagnostics is None:
            return
        for i in indices:
            if rows[i] != independently_read(i):
                residual("unbound_unaligned")
            else:
                clue = _treviso_nonrecord_clue(rows[i], page_number)
                residual("unbound_clue_" + clue if clue else "unbound_unresolved")
            if margin_diagnostics is None:
                continue
            box = getattr(geometry[i], "bbox", None) if i < len(geometry) else None
            if box is None or len(box) != 4:
                margin_diagnostics["row_rectangle_unavailable"] += 1
                continue
            x0, top, x1, bottom = box
            if not (0 <= x0 < x1 <= width and 0 <= top < bottom <= height):
                margin_diagnostics["row_rectangle_unavailable"] += 1
                continue
            source = _clean(" ".join(cell for cell in rows[i] if cell))
            second = _clean(text.get_text_bounded(x0, height-bottom, x1, height-top,
                                                  errors="strict"))
            if source != second:
                margin_diagnostics["whole_row_unaligned"] += 1
                continue
            region = "top" if bottom <= height * .25 else ("bottom" if top >= height * .75 else "middle")
            margin_diagnostics["whole_row_aligned_" + region] += 1
            clue = _treviso_whole_row_clue(source, page_number)
            margin_diagnostics["whole_row_clue_" + clue if clue else "whole_row_unresolved"] += 1

    day, opposite = (("application_date", "listing_date") if role == "applicant"
                     else ("listing_date", "application_date"))
    if header_diagnostics is not None:
        from .verona_archive_preflight import row_shape_clues
        for row in rows:
            if row_shape_clues(row)["header_like_rows"]:
                diagnose("shape_header_rows")
                mapped = column_reader(row)
                for key in ("name", day):
                    if key not in mapped:
                        diagnose("shape_missing_" + key)
                if not ({"identifier", "address"} & set(mapped)):
                    diagnose("shape_missing_identifier_or_address")
                if opposite in mapped:
                    diagnose("shape_opposite_role")
                if any(_treviso_name_alias(cell) for cell in row):
                    diagnose("shape_exact_name_alias")
    headers = [(i, cols) for i, row in enumerate(rows)
               if "name" in (cols := column_reader(row)) and day in cols]
    if len(geometry) != len(rows):
        diagnose("table_geometry_mismatch")
        unbound(range(len(rows)))
        return
    if len(headers) != 1:
        diagnose("table_missing_candidate_header" if not headers else "table_multiple_candidate_headers")
        unbound(range(len(rows)))
        return
    start, cols = headers[0]
    def heading_clue(row):
        return bool(set(column_reader(row)) & {"name", "application_date", "listing_date", "expiry_date"})
    # The scoped Siena reader must not attribute rows under a second header
    # to the first population. Keep earlier pinned replays unchanged.
    if strict_headers and any(i != start and heading_clue(row) for i, row in enumerate(rows)):
        diagnose("table_other_heading_clue")
        unbound(range(len(rows)))
        return
    secondary = "identifier" if "identifier" in cols else "address"
    fields = ("name", secondary, day)
    if opposite in cols or any(len(cols.get(k, [])) != 1 for k in fields):
        diagnose("table_ambiguous_or_opposite_roles")
        unbound(range(len(rows)))
        return
    indices = tuple(cols[k][0] for k in fields)
    if len(set(indices)) != 3:
        diagnose("table_overlapping_roles")
        unbound(range(len(rows)))
        return

    def identity_reason(row):
        if len(row) != len(rows[start]):
            return None, "width"
        name, code, stamp = (row[i] for i in indices)
        if not name or not code:
            return None, "missing_name_or_key"
        if secondary == "identifier" and (not _IDS.fullmatch(code) or code.isalpha()):
            return None, "identifier_shape"
        if not re.fullmatch(r"\d{1,2}[./-]\d{1,2}[./-]\d{4}", stamp):
            return None, "date_shape"
        value = next(_dates(stamp), (None,))[0]
        if not value or not "2012-01-01" <= value <= ceiling:
            return None, "date_range"
        return ("".join(name.split()), secondary, "".join(code.split()), value), None

    # Stage counts for the whole grid, so a contradictory independent
    # heading cannot leave already-counted rows behind.
    delta, seen, exact, visible = Counter(), Counter(), set(), set()
    local_residual, local_payloads, local_alternates = Counter(), {}, []
    for i in range(start, len(rows)):
        row = rows[i]
        other = independently_read(i) if len(row) == len(rows[start]) else ()
        if i == start:
            if row != other:
                diagnose("table_independent_header_mismatch")
                unbound(range(len(rows)))
                return
            delta["verified_headers"] += 1
            continue
        if strict_headers and heading_clue(other):
            diagnose("table_independent_later_heading")
            unbound(range(len(rows)))
            return
        delta["bound_rows"] += 1
        (left, reason), (right, _) = identity_reason(row), identity_reason(other)
        seen.update({k for k in (left, right) if k is not None})
        if row == other:
            delta["aligned_rows"] += 1
            if alternate_evidence is not None:
                local_alternates.append(_treviso_bound_key_evidence(row, cols, ceiling, reason))
            if left:
                exact.add(left)
                if residual_diagnostics is not None:
                    local_payloads.setdefault(left, Counter())[row] += 1
                    local_residual["bound_exact_candidate_rows"] += 1
                if matched is not None:
                    entry = (left, original_rows[i][indices[0]])
                    if include_identifier:
                        entry += (original_rows[i][indices[1]] if secondary == "identifier" else None,)
                    matched.append(entry)
                if visual_rows is not None and i in visual_rows:
                    visible.add(left)
            elif residual_diagnostics is not None:
                clue = _treviso_nonrecord_clue(row, page_number)
                local_residual["bound_clue_" + clue if clue else "bound_invalid_" + reason] += 1
        elif residual_diagnostics is not None:
            local_residual["bound_unaligned"] += 1
    unbound(range(start))
    if residual_diagnostics is not None:
        residual_diagnostics.update(local_residual)
        for key, payloads in local_payloads.items():
            exact_payloads.setdefault(key, Counter()).update(payloads)
    if alternate_evidence is not None:
        alternate_evidence.extend(local_alternates)
    diagnose("table_verified")
    if any(_treviso_name_alias(cell) for cell in rows[start]):
        diagnose("verified_exact_name_alias")
    for k, n in delta.items():
        counts[k] += n
    occurrences.update(seen)
    verified.update(exact)
    if visual_verified is not None:
        visual_verified.update(visible)


def profile(key, raw):
    role, _, _, digest, size, first = PINS[key]
    return profile_pinned(role, raw, digest, size, first)


def profile_treviso_listed(raw, digest, size, first):
    """Use only the current already reviewed Treviso listed original."""
    from .paired_intake import PAIRS
    if ((digest, size) != PAIRS["treviso"]["listed"]
            or first != "2026-12-28T13:35:44.017242+00:00"):
        raise ValueError("Unbound Treviso header scope")
    return profile_pinned("listed", raw, digest, size, first, strict_headers=True,
                          _column_reader=_treviso_columns, _diagnose_headers=True)


# Only these exact archived successors may use the Teramo-specific larger
# listed-page bound. The previous listed original had 105 pages; never raise
# the general bound or accept a later wrapper/digest under this exception.
TERAMO_CURRENT = {
    "listed": ("eec9927475bde7b8978cd9ccd016574dbdd573eca892a1105a90b4fa8efb01ed",
               2602949, "2026-12-22T15:59:25.748378+00:00"),
    "applicant": ("989640d835b79a8ba8272cdec00249735386fae5b1a80a23422a75f710b8c271",
                  1181900, "2026-12-22T15:59:21.433039+00:00"),
}


def profile_teramo_current(role, raw, digest, size, first):
    """Diagnostic full-cell screen; no inherited record or edition approval."""
    if TERAMO_CURRENT.get(role) != (digest, size, first):
        raise ValueError("Unbound Teramo successor")
    return profile_pinned(role, raw, digest, size, first, strict_headers=True,
                          _max_pages=120 if role == "listed" else 64)


def profile_pinned(role, raw, digest, size, first, *, strict_headers=False, selected=None, research=None, _column_reader=_columns, _diagnose_headers=False, _max_pages=64):
    matched = [] if selected is not None or research is not None else None
    """Reuse the private reader for an independently reviewed, exact source pin."""
    import pdfplumber
    import pypdfium2

    if role not in {"listed", "applicant"}:
        raise ValueError("Unsupported population")
    if _max_pages != 64 and not (
            _max_pages == 120 and role == "listed" and strict_headers
            and selected is None and research is None
            and TERAMO_CURRENT[role] == (digest, size, first)):
        raise ValueError("Unbound PDF page limit")
    if len(raw) != size or sha256(raw).hexdigest() != digest or not raw.startswith(b"%PDF-"):
        raise ValueError("Unsupported original")
    counts = dict.fromkeys(("tables", "physical_rows", "physical_cells", "unavailable_pages",
                            "verified_headers", "bound_rows", "aligned_rows"), 0)
    occurrences, verified = Counter(), set()
    header_diagnostics = Counter() if _diagnose_headers else None
    residual_diagnostics = Counter() if _diagnose_headers else None
    exact_payloads = {} if _diagnose_headers else None
    alternate_evidence = [] if _diagnose_headers else None
    margin_diagnostics = Counter() if _diagnose_headers else None
    with _PDFIUM, pdfplumber.open(BytesIO(raw)) as pdf, closing(pypdfium2.PdfDocument(raw)) as document:
        if not 1 <= len(pdf.pages) == len(document) <= _max_pages:
            raise ValueError("PDF page count")
        for i, page in enumerate(pdf.pages):
            with closing(document[i]) as rendered, closing(rendered.get_textpage()) as text:
                width, height = rendered.get_size()
                if not (0 < width <= 5000 and 0 < height <= 5000 and 0 <= text.count_chars() <= 250_000):
                    raise ValueError("PDF page bounds")
                if (page.rotation or rendered.get_rotation()
                        or tuple(page.bbox) != (0, 0, page.width, page.height)
                        or abs(width - page.width) > .25 or abs(height - page.height) > .25):
                    counts["unavailable_pages"] += 1
                    continue
                for table in page.find_tables():
                    rows = table.extract()
                    counts["tables"] += 1
                    counts["physical_rows"] += len(rows)
                    counts["physical_cells"] += sum(map(len, rows))
                    if counts["physical_rows"] > 20_000 or counts["physical_cells"] > 200_000:
                        raise ValueError("PDF grid bounds")
                    _table(rows, table.rows, width, height, text, role, first[:10],
                           counts, occurrences, verified, strict_headers=strict_headers, matched=matched,
                           include_identifier=research is not None, column_reader=_column_reader,
                           header_diagnostics=header_diagnostics,
                           residual_diagnostics=residual_diagnostics, exact_payloads=exact_payloads,
                           page_number=i + 1, alternate_evidence=alternate_evidence,
                           margin_diagnostics=margin_diagnostics)
        counts["pages"] = len(pdf.pages)
    if selected is not None:
        selected.extend((r[1], r[0][3]) for r in matched if r[0] in verified and occurrences[r[0]] == 1)
    if research is not None:
        research.extend((name, k[3], cell) for k, name, cell in matched
                        if k in verified and occurrences[k] == 1)
    n = sum(occurrences[k] == 1 for k in verified)
    result = dict(status="diagnostic_only", role=role, **counts,
                  threshold_met=n >= 10 and not counts["unavailable_pages"])
    if result["threshold_met"]:
        result.update(candidate_keys=n, held_bound_rows=counts["bound_rows"] - n)
    if header_diagnostics is not None:
        result["header_diagnostics"] = dict(header_diagnostics)
        for key, payloads in exact_payloads.items():
            if occurrences[key] <= 1:
                continue
            number = sum(payloads.values())
            if len(payloads) == 1 and number == occurrences[key]:
                residual_diagnostics["repeated_exact_payload_groups"] += 1
                residual_diagnostics["repeated_exact_payload_rows"] += number
            else:
                residual_diagnostics["repeated_unresolved_payload_groups"] += 1
                residual_diagnostics["repeated_unresolved_payload_rows"] += number
        result["residual_diagnostics"] = dict(residual_diagnostics)
        result["alternative_key_diagnostics"] = _treviso_alternative_summary(
            alternate_evidence, counts["bound_rows"])
        result["unbound_whole_row_diagnostics"] = dict(margin_diagnostics)
    return result
