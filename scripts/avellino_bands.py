"""Aggregate layout diagnostics only. Never return names, codes, dates or raw errors."""
from io import BytesIO
import re

PINS = {
    "listed": ("9ada9195d72ba3b773448df0f0f46bab5efdd72ad7da35236bad389ad860eaf0", 9, 260, 320, 600, 675),
    "applicants": ("b541e057787e9d26982eb1e87c1233002e88a376e865b637d223c027a6b210be", 5, 278, 348, 680, 780),
}


def counts(words, left, right, start, stop):
    codes = [w for w in words if left <= w["x0"] < right
             and re.fullmatch(r"[0-9]{11}|[A-Z0-9]{16}", w["text"])]
    dates = [w for w in words if start <= w["x0"] < stop
             and re.fullmatch(r"\d{1,2}[./-]\d{1,2}[./-]\d{4}", w["text"])]
    return dict(codes=len(codes), dates=len(dates),
                aligned=sum(any(abs(d["top"]-c["top"]) < 4 for d in dates) for c in codes))


def survey(store):
    out = {}
    for key, (sha, pages, *bounds) in PINS.items():
        try:
            raw = store.read_digest_verified(sha)
        except Exception:
            out[key] = "unverified"
            continue
        try:
            import pdfplumber
            with pdfplumber.open(BytesIO(raw)) as doc:
                if len(doc.pages) != pages:
                    raise ValueError()
                out[key] = [counts(page.extract_words(), *bounds) for page in doc.pages]
        except Exception:
            out[key] = "layout_unverified"
    return out


def aligned_index(codes, dates, anchor):
    matches = [i for i,c in enumerate(codes) if abs(c["top"]-anchor["top"]) < 4]
    if len(matches) != 1:
        return None
    i = matches[0]
    if sum(abs(d["top"]-codes[i]["top"]) < 4 for d in dates) != 1:
        return None
    return i


def verify_anchors(store):
    """Cross-check selected historical anchors by both ordinal and expiry."""
    import pdfplumber
    from white_list_archive.parsers.avellino_positioned import _date_spans, _text_in_band, _iso_date
    from hashlib import sha256
    selected = {19:"2026-09-15", 80:"2027-05-28", 87:"2026-12-22",
                150:"2027-06-16", 183:"2027-03-26"}
    results = {}
    holds = {}
    total = aligned = 0
    with pdfplumber.open(BytesIO(store.read_digest_verified(PINS["listed"][0]))) as pdf:
        for page in pdf.pages:
            words = page.extract_words(use_text_flow=False,keep_blank_chars=False,x_tolerance=2,y_tolerance=3)
            dates = sorted((d for d in _date_spans(words) if 600 <= d["x0"] < 675),key=lambda d:d["top"])
            codes = sorted((w for w in words if 260 <= w["x0"] < 320 and
                            re.fullmatch(r"[0-9]{11}|[A-Z0-9]{16}",w["text"])),key=lambda w:w["top"])
            for anchor in dates:
                total += 1
                if total in selected:
                    holds[total] = "alignment"
                i = aligned_index(codes,dates,anchor)
                if i is None:
                    continue
                aligned += 1
                if total not in selected:
                    continue
                holds[total] = "expiry"
                if _iso_date(anchor["value"]) != selected[total]:
                    continue
                y = codes[i]["top"]
                before = y-codes[i-1]["top"] if i else 1000
                after = codes[i+1]["top"]-y if i+1<len(codes) else 1000
                holds[total] = "spacing"
                radius = min(4, before / 2, after / 2)
                if radius <= abs(y-anchor["top"]) or radius < 2:
                    continue
                band = [w for w in words if abs(w["top"]-y)<radius]
                name = _text_in_band(band,100,260,0,page.height)
                del holds[total]
                results[total] = dict(page=page.page_number, line=i+1,
                    spelling=sha256(name.encode()).hexdigest(), words=len(name.split()))
    if total != 383:
        raise ValueError()
    return dict(unique_alignment=aligned, anchors=results, holds=holds)
