"""Physical diagnostics for three finite pairs. No status, edition or release decision."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import re

# Exact candidate digests from the 18 December state. Keep the two roles inseparable and
# reject new bytes even if a future operator changes the robot bindings.
PAIRS = {
    "latina": {
        "listed": ("d9adc0f12df6ae0426b59768548bba1d7a7c9be976472393dfe9d94eee957d64", 1154048),
        "applicant": ("46d88a802bac3664f30bcff6f714f02420cdd987523db03517a480561ca9f764", 400896),
    },
    "teramo": {
        "listed": ("de0cc88bb21704dca4ba0fde3f0012483271377a3c23a02920f683f1cf4799b5", 2607559),
        "applicant": ("d497292647e2e7d70efe94362243daa1c5bf9624643773917f96f515879ae39e", 1191065),
    },
    "treviso": {
        "listed": ("a5927f45ab686a07a51e78ce23c3db76a8e3b0da51bd6050872d0d84be3ad3f8", 812364),
        "applicant": ("0c6a6caa39ea0d4f954d3855ea5ae4aff87be4e51f27aa87a07b490c530ab20d", 220111),
    },
}


def _word(raw, role):
    from . import rovigo_intake as word
    result = word._inspect(raw, role)
    # Keep only structural counts. The reusable reader also contains hard-coded
    # Rovigo location and December 7/11 hypotheses, inapplicable to Latina.
    for name in ("native", "docbook"):
        for key in list(result.get(name, {})):
            if (key in {"authority_cue", "outside_place_date", "labelled_document_dates"}
                    or key.endswith(("_dec07", "_dec11"))):
                del result[name][key]
    return result


def _grid(pages, authority, role):
    """Count every grid position and examine only margins fully outside tables."""
    from . import late_november_pdf_preflight as pdf
    from .rovigo_intake import _dates
    if not 0 < len(pages) <= pdf.MAX_PAGES:
        raise ValueError("Unexpected page count")
    counts = Counter(pages=len(pages))
    dates = set()
    for page in pages:
        if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("Invalid page size")
        tables = page.find_tables()
        counts["tables"] += len(tables)
        counts["tableless_pages"] += not tables
        counts["multiple_table_pages"] += len(tables) > 1
        if tables:
            top = min(t.bbox[1] for t in tables)
            bottom = max(t.bbox[3] for t in tables)
            if not 0 <= top < bottom <= page.height:
                raise ValueError("Invalid table geometry")
            margins = [page.crop((0, a, page.width, b)).extract_text() or ""
                       for a, b in ((0, top), (bottom, page.height)) if b > a]
            text = "\n".join(margins).casefold()
            if len(text) > pdf.MAX_TEXT:
                raise ValueError("Margin size")
            counts["authority_margin_pages"] += bool(re.search(r"\bprefettura\s+(?:di\s+)?" + authority + r"\b", text))
            counts["population_margin_pages"] += bool(pdf._POPULATION[role].search(text))
            for line in text.splitlines():
                for day, labelled in _dates(line):
                    if day and labelled:
                        dates.add(day)
                        counts["labelled_margin_dates"] += 1
                    else:
                        counts["other_margin_dates"] += 1
        for table in tables:
            for row in table.extract() or []:
                counts["physical_rows"] += 1
                counts["physical_cells"] += len(row)
                if counts["physical_rows"] > pdf.MAX_ROWS or counts["physical_cells"] > pdf.MAX_CELLS:
                    raise ValueError("Grid limits")
                flags = pdf.row_shape_clues(row)
                bucket = ("blank_rows" if flags["empty_table_rows"] else
                          "header_shape_rows" if flags["header_like_rows"] else
                          "single_cell_rows" if flags["single_nonblank_cell_rows"] else
                          "unresolved_multicell_rows" if flags["unanchored_nonheader_nonblank_rows"] else
                          "multicell_identifier_shape_rows")
                counts[bucket] += 1
        page.close()
    counts["distinct_labelled_dates"] = len(dates)
    return dict(counts)


def _pdf(raw, authority, role):
    import pdfplumber
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Unexpected format")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return {"grid": _grid(pdf.pages, authority, role)}


def inspect_pair(originals, authority):
    pins = PAIRS[authority]
    if set(originals) != set(pins) or any(
            type(originals[r]) is not bytes or len(originals[r]) != size
            or sha256(originals[r]).hexdigest() != hashed for r, (hashed, size) in pins.items()):
        raise ValueError("Unexpected document pair")
    if authority == "latina":
        return {r: _word(originals[r], r) for r in pins}
    return {r: _pdf(originals[r], authority, r) for r in pins}
