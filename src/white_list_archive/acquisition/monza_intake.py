"""Private replay of one combined register. Counts only. Never assign current status."""
from collections import Counter
from contextlib import closing
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import re

from .first_edition import _PDFIUM
from .replacement_evidence import _MONZA_SECTIONS
from ..publishing.companies import valid_number

PAGE = "https://prefettura.interno.gov.it/it/prefetture/monza-e-brianza/evidenza/white-list"
URL = "https://prefettura.interno.gov.it/sites/default/files/105/2026-10/white-list-del-27.10.2026.pdf"
FIRST = "2026-11-13T22:59:37.438118+00:00"
SIZE = 1_017_279


def _compact(value):
    if not isinstance(value, str) or len(value) > 10_000:
        raise ValueError("Invalid cell")
    return "".join(value.split())


def _pairs(raw):
    import pdfplumber
    import pypdfium2

    pairs = []
    with _PDFIUM, pdfplumber.open(BytesIO(raw)) as pdf, closing(pypdfium2.PdfDocument(raw)) as document:
        if len(pdf.pages) != 220 or len(document) != 220:
            raise ValueError("Unexpected pages")
        for i, page in enumerate(pdf.pages):
            with closing(document[i]) as rendered, closing(rendered.get_textpage()) as text:
                width, height = rendered.get_size()
                if (page.rotation or rendered.get_rotation() or not 0 < width <= 5000 or not 0 < height <= 5000
                        or tuple(page.bbox) != (0, 0, page.width, page.height)
                        or abs(width - page.width) > .25 or abs(height - page.height) > .25
                        or not 0 < text.count_chars() <= 150_000):
                    raise ValueError("Unknown page geometry")
                table, = page.find_tables()
                if not 1 <= len(table.rows) <= 16:
                    raise ValueError("Unexpected grid")
                cells = []
                for row, grid in zip(table.extract(), table.rows, strict=True):
                    if len(row) != 7 or len(grid.cells) != 7:
                        raise ValueError("Unknown columns")
                    second = []
                    for x0, top, x1, bottom in grid.cells:
                        if not (0 <= x0 < x1 <= width + .25 and 0 <= top < bottom <= height + .25):
                            raise ValueError("Unknown cell geometry")
                        second.append(_compact(text.get_text_bounded(x0, height - bottom, x1,
                                                                     height - top, errors="strict")))
                    cells.append((tuple(map(_compact, row)), tuple(second)))
                pairs.append(cells)
            page.close()
    return pairs


def _header(row):
    initial, renewal, listed = (v.casefold() for v in row[4:])
    return ("istanz" in initial and "iscrizion" in initial and "permanenz" in renewal
            and "iscrizion" in listed and "istanz" not in listed and "permanenz" not in listed)


def _day(value):
    if not re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}", value):
        return False
    try:
        return "2012-01-01" <= datetime.strptime(value, "%d/%m/%Y").date().isoformat() <= FIRST[:10]
    except ValueError:
        return False


def _summary(pages):
    codes, names, candidates = Counter(), Counter(), []
    rows = headers = aligned = primary = 0
    for page in pages:
        left, right = page[0]
        verified = left == right and _header(left)
        headers += verified
        for a, b in page[1:]:
            rows += 1
            # Count a physical row once, even if the two readers agree. Rows
            # outside the candidate population can veto a name or number.
            def name(r):
                return re.sub(r"[\W_]", "", r[0].casefold())

            names.update({name(a), name(b)})
            codes.update({r[2].lstrip("0") for r in (a, b)})
            if a[4] and not a[5] and not a[6]:
                primary += 1
                if verified and a == b:
                    aligned += 1
                    if all(a[:4]) and name(a) and valid_number(a[2]) and _day(a[4]):
                        candidates.append((name(a), a[2].lstrip("0")))
    count = sum(names[n] == codes[c] == 1 for n, c in candidates)
    # The independent grid and pixel review established this exact census.
    agree = len(pages) == headers == 220 and rows == 421 and primary == aligned == 56
    result = dict(status="diagnostic_only", pages=len(pages), headers=headers, rows=rows,
                  population_reproduced=agree, threshold_met=agree and count >= 10)
    if result["threshold_met"]:
        result["candidate_keys"] = count
    return result


def profile(raw):
    if len(raw) != SIZE or sha256(raw).hexdigest() != _MONZA_SECTIONS or not raw.startswith(b"%PDF-"):
        raise ValueError("Unknown Monza original")
    return _summary(_pairs(raw))


def review(report, pages, url, receipt, raw):
    obs = report["document_observations"][url]
    if (url != URL or report["authority_key"] != "monza-e-della-brianza"
            or set(pages) != {PAGE} or url not in pages[PAGE] or obs.get("landing_page") != PAGE
            or obs.get("first_seen_at") != FIRST or obs.get("last_seen_at") != report["checked_at"]
            or receipt.get("sha256") != _MONZA_SECTIONS or receipt.get("byte_size") != SIZE):
        raise ValueError("Unbound Monza original")
    return profile(raw)
