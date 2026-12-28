"""Private, exact-pin Siena evidence: no public disposition or raw cell output."""
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
from math import ceil, floor

from . import single_pdf_intake as pdf

HOST = "https://prefettura.interno.gov.it"
FIRST = "2026-12-18T10:42:39.338661+00:00"
PINS = {
    "listed": (HOST + "/sites/default/files/94/2026-12/white-nuova-28.pdf",
        "219f281e59707e60301674589ded240346e462fd5b016a06b77288c07bbc6dc7",
        951475, "application/pdf", b"%PDF-"),
    "applicant": (HOST + "/sites/default/files/94/2026-12/white-list-iscrizione-22.doc",
        "39903b29dcbfc39319002a146048e84bc5c2853b44406e0c7d9f3682c0b2d693",
        356864, "application/msword", bytes.fromhex("d0cf11e0a1b11ae1")),
}


def direct_comparison(role, raw, *, fetch=None):
    """Compare one independently fetched official original with its archived bytes.

    A changed response is a distinct, unarchived observation; the normal
    acquisition worker must capture it. This read never writes or approves it.
    """
    from urllib.error import HTTPError
    from .prefecture_robots import fetch_url

    try:
        url, digest, size, mime, magic = PINS[role]
        if len(raw) != size or sha256(raw).hexdigest() != digest or not raw.startswith(magic):
            return {"state": "archive_pin_mismatch"}
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            response = (fetch or fetch_url)(url, {}, ["prefettura.interno.gov.it"], force=True)
        if (response.get("status") != 200 or response.get("resolved_url") != url
                or str(response.get("content_type", "")).split(";")[0].strip().lower() != mime):
            return {"state": "official_response_unverified"}
        current = response.get("body")
        if not isinstance(current, bytes) or not current.startswith(magic) or len(current) > 32*1024*1024:
            return {"state": "official_response_unverified"}
        current_digest = sha256(current).hexdigest()
        if current == raw and current_digest == digest and len(current) == size:
            return {"state": "matching_original", "sha256": digest, "byte_size": size}
        return {"state": "distinct_unarchived_original", "sha256": current_digest,
                "byte_size": len(current)}
    except HTTPError as error:
        return {"state": "forbidden" if error.code == 403 else "official_response_unverified"}
    except Exception:
        return {"state": "official_response_unverified"}


def _compact(value):
    return "".join((value or "").casefold().split())


def _inside(box, width, height):
    return box is not None and (0 <= box[0] < box[2] <= width
                                 and 0 <= box[1] < box[3] <= height)


def _ink_matches(image, box, width, height, value):
    """Compare cell interior pixels to the presence/absence of extracted text.

    The one-point rim excludes the ruling only. Unmeasurable interiors,
    shading, blank cells with marks, and invisible text do not pass.
    """
    if not _inside(box, width, height):
        return False
    x0, top, x1, bottom = box
    sx, sy = image.width / width, image.height / height
    bounds = (ceil((x0+1)*sx), ceil((top+1)*sy),
              floor((x1-1)*sx), floor((bottom-1)*sy))
    if bounds[2]-bounds[0] < 2 or bounds[3]-bounds[1] < 2:
        return False
    with image.crop(bounds) as interior:
        lo, _ = interior.getextrema()
    return lo < 245 if _compact(value) else lo == 255


def _margins(tables, width, height):
    """Disjoint complement of the individual grids, including inter-table gaps."""
    regions = [(0, 0, width, height)]
    for table in tables:
        box = table.bbox
        if not _inside(box, width, height):
            raise ValueError("Invalid table boundary")
        next_regions = []
        for left, top, right, bottom in regions:
            x0, y0 = max(left, box[0]), max(top, box[1])
            x1, y1 = min(right, box[2]), min(bottom, box[3])
            if x0 >= x1 or y0 >= y1:
                next_regions.append((left, top, right, bottom))
                continue
            next_regions.extend(
                r for r in ((left, top, right, y0), (left, y1, right, bottom),
                            (left, y0, x0, y1), (x1, y0, right, y1))
                if _inside(r, width, height))
        if len(next_regions) > 1024:
            raise ValueError("Margin region bound")
        regions = next_regions
    return regions


class _MarginReadbackError(ValueError):
    """Fixed diagnostic category; never export the underlying exception."""


def _margin_readback(page, text, image, tables, width, height, audit):
    # PDFium exposes float-sized pages while PDFPlumber uses the source
    # coordinates. Even an allowed sub-point size difference can put a crop
    # outside PDFPlumber's strict page bbox. Partition in its own coordinate
    # system and map the entire complement (including outer edges) to PDFium.
    pw, ph = page.width, page.height
    clean = True
    try:
        if not (pw > 0 and ph > 0 and abs(width-pw) <= .25 and abs(height-ph) <= .25):
            raise ValueError("Page geometry")
        for box in _margins(tables, pw, ph):
            x0, top, x1, bottom = box
            a = page.crop(box).extract_text()
            b = text.get_text_bounded(x0*width/pw, (ph-bottom)*height/ph,
                                      x1*width/pw, (ph-top)*height/ph, errors="strict")
            audit["margin_regions"] += 1
            if _compact(a) != _compact(b):
                audit["margin_text_disagreements"] += 1
                clean = False
            if not _ink_matches(image, box, pw, ph, b):
                audit["margin_pixel_disagreements"] += 1
                clean = False
        return clean
    except Exception:
        raise _MarginReadbackError("margin_readback") from None


def _audit(raw, digest, size, first, *, selected=None, research=None):
    matched = [] if selected is not None or research is not None else None
    import pdfplumber
    import pypdfium2

    if len(raw) != size or sha256(raw).hexdigest() != digest or not raw.startswith(b"%PDF-"):
        raise ValueError("Original mismatch")
    counts = dict.fromkeys(("tables", "physical_rows", "physical_cells", "unavailable_pages",
                            "verified_headers", "bound_rows", "aligned_rows"), 0)
    audit = Counter()
    seen, verified, visible = Counter(), set(), set()
    left_text, right_text = [], []
    with pdf._PDFIUM, pdfplumber.open(BytesIO(raw)) as doc, closing(pypdfium2.PdfDocument(raw)) as other:
        if not 1 <= len(doc.pages) == len(other) <= 64:
            raise ValueError("PDF page count")
        for i, page in enumerate(doc.pages):
            with closing(other[i]) as rendered, closing(rendered.get_textpage()) as text:
                width, height = rendered.get_size()
                if (page.rotation or rendered.get_rotation()
                        or tuple(page.bbox) != (0, 0, page.width, page.height)
                        or abs(width-page.width) > .25 or abs(height-page.height) > .25
                        or not (0 < width <= 5000 and 0 < height <= 5000)
                        or 4*width*height > 20_000_000 or text.count_chars() > 250_000):
                    counts["unavailable_pages"] += 1
                    continue
                left_text.append(_compact(page.extract_text()))
                right_text.append(_compact(text.get_text_bounded(0, 0, width, height, errors="strict")))
                with closing(rendered.render(scale=2, grayscale=True)) as bitmap:
                    image = bitmap.to_pil().convert("L")
                with image:
                    audit["rendered_pages"] += 1
                    tables = page.find_tables()
                    margin_ok = _margin_readback(page, text, image, tables, width, height, audit)
                    if not margin_ok:
                        audit["margin_held_pages"] += 1
                    for table in tables:
                        rows = table.extract()
                        counts["tables"] += 1
                        counts["physical_rows"] += len(rows)
                        counts["physical_cells"] += sum(map(len, rows))
                        if counts["physical_rows"] > 20_000 or counts["physical_cells"] > 200_000:
                            raise ValueError("PDF grid bounds")
                        visual_rows = set()
                        for j, (row, grid) in enumerate(zip(rows, table.rows, strict=True)):
                            if len(row) != len(grid.cells):
                                raise ValueError("PDF grid mismatch")
                            cell_matches = [_ink_matches(image, box, width, height, value)
                                            for value, box in zip(row, grid.cells, strict=True)]
                            audit["image_checked_cells"] += len(cell_matches)
                            audit["image_disagreeing_cells"] += cell_matches.count(False)
                            if cell_matches and all(cell_matches):
                                visual_rows.add(j)
                            else:
                                audit["image_held_rows"] += 1
                        pdf._table(rows, table.rows, width, height, text, "listed", first[:10],
                                   counts, seen, verified, strict_headers=True,
                                   visual_rows=visual_rows if margin_ok else set(), visual_verified=visible, matched=matched, include_identifier=research is not None)
        counts["pages"] = len(doc.pages)
    # A key seen only once in the attributed tables is not necessarily unique
    # in the excluded tables. Require both full-document readers to see its
    # name once (and identifier once where present). Fail conservatively.
    joined = ("|".join(left_text), "|".join(right_text))
    candidate = {k for k in verified if seen[k] == 1}
    unique = {k for k in candidate & visible if all(
        body.count(k[0]) == 1 and (k[1] != "identifier" or body.count(k[2]) == 1)
        for body in joined)}
    if selected is not None:
        selected.extend((row[1], row[0][3]) for row in matched if row[0] in unique)
    if research is not None:
        research.extend((name, key[3], cell) for key, name, cell in matched if key in unique)
    n = len(unique)
    result = dict(state="diagnostic_only", **counts, **audit,
                  threshold_met=(n >= 10 and counts["bound_rows"]-n >= 10
                                 and not counts["unavailable_pages"]))
    if result["threshold_met"]:
        result.update(candidate_keys=n, held_bound_rows=counts["bound_rows"]-n)
    return result


def audit(raw):
    """Replay only the exact listed pin, never make an admission decision."""
    _, digest, size, _, _ = PINS["listed"]
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return _audit(raw, digest, size, FIRST)
    except _MarginReadbackError:
        return {"state": "unverified", "failure_stage": "margin_readback"}
    except Exception:
        return {"state": "unverified"}
