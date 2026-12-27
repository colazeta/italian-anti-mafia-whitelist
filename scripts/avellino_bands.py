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
