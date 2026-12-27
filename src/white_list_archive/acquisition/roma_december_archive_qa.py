"""Finite source-only landing and printed date checks for the Roma PDF pair."""
from collections import Counter
from io import BytesIO
import json
import re
import sys

import pdfplumber

from .dec03_landing_review import HOST, MAX_ATTACHMENT, MAX_HTML, _read, review_html
from ..parsers.roma_positioned import _row_starts
from ..storage.evidence import EvidenceStore, StoreConfig, client_for

SCOPE = "roma_december_pinned_pair_source_only"
ROBOT_REVISION = "f060de76b79d97c80f936dc14d4270c891e162b9"
CANDIDATE_DATE = "2026-12-04"
MAX_PAGES = 250
FOOTER_SCOPE = "roma_december_compared_to_reviewed_september_source_only"
# The public-source review pins both September editions and documents the
# printed footer date, not the legal publication date of the landing page.
BASELINE_PDFS = {
    "listed": ("8a2bbdb210757a8e7bf1da74db4bd7440c4fc45b3198b09e225c0aee2e6ef4af",
               498_221, 168, 2169),
    "applicant": ("9bf34641f92b7480492646f0ab442b47305438a06547e1739dafd324c2b1b32a",
                  405_505, 142, 2259),
}
FOOTER_DATES = (re.compile(r"14/09/2026"), re.compile(r"0?4[/.-]12[/.-]2026"))
CLOCK_TOKEN = re.compile(r"(?:[01]?[0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]")
PINS = (
    (
        "listed",
        (HOST + "/it/prefetture/roma/white-list-elenco-imprese-iscritte",
         "fe850c3b3fbd74788982b814c076188bc439a7c9965cf4490a2f4c67a8ce1eb5", 81411),
        (HOST + "/sites/default/files/57/2026-12/elenco-white-list-iscritte_0.pdf",
         "a183b6bf1f396b934f9fe2b0a6aa2180fbcad576846ff05860777c896eb00b7d", 504079),
    ),
    (
        "applicant",
        (HOST + "/it/prefetture/roma/white-list-elenco-imprese-richiedenti-iscrizione",
         "aee6df310fce9ca94814e22b590ace023f4ef09c608a67755328d38b4d1425e2", 87103),
        (HOST + "/sites/default/files/57/2026-12/elenco-white-list-richiedenti_0.pdf",
         "d583b340d002edba2c19f983c27c76a9c56d774c3b78450fd063bff8b5e98fde", 419283),
    ),
)

DATE = re.compile(
    r"(?<!\d)0?4\s*[/.-]\s*0?12\s*[/.-]\s*(?:2026|26)(?!\d)"
    r"|\b0?4\s+(?:dicembre|dic\.?)\s+2026\b"
)
ADJACENT = re.compile(
    r"^(?:aggiornat[oaie]\s+(?:al|il)|data\s+(?:di\s+)?aggiornamento\s*:?"
    r"|(?:aggiornamento|edizione)\s*(?:al|del|:)|al|del)\s+"
)
TITLE_START = re.compile(r"\b(?:elenco|lista)\b")
LISTED = re.compile(r"\biscritt[ei]\b")
APPLICANT = re.compile(r"\brichiedent[ie]\b|\brichiest[ae]\s+(?:di\s+)?iscrizion[ei]\b")
FIELDS = (
    "rome_authority_header_pages",
    "expected_population_title_pages",
    "other_population_title_pages",
    "candidate_date_on_title_or_labeled_following_line_pages",
    "candidate_date_elsewhere_in_margin_pages",
)


def _role(line):
    if not TITLE_START.search(line):
        return None
    applicant, listed = bool(APPLICANT.search(line)), bool(LISTED.search(line))
    if applicant and listed:
        return "ambiguous"
    return "applicant" if applicant else "listed" if listed else None


def printed_flags(upper, lower, population):
    lines = [" ".join(line.casefold().split()) for line in upper.splitlines()]
    lines = [line for line in lines if line]
    roles = tuple(_role(line) for line in lines)
    expected = [i for i, role in enumerate(roles) if role == population]
    conflict = any(role not in {None, population} for role in roles)
    qualified = not conflict and any(
        # Require a printed title/date relationship, not date-shaped text from
        # a table row, generic footer, file metadata, or attachment URL.
        DATE.search(lines[i]) or (
            i + 1 < len(lines)
            and ADJACENT.search(lines[i + 1])
            and DATE.search(lines[i + 1])
        ) for i in expected
    )
    present = any(DATE.search(line) for line in lines) or bool(DATE.search(lower.casefold()))
    return dict(zip(FIELDS, (
        bool(re.search(r"\bprefettura\b.{0,70}\broma\b", " ".join(lines))),
        bool(expected), conflict, qualified, present and not qualified,
    ), strict=True))


def _printed_pdf(raw, population):
    counts = Counter({field: 0 for field in FIELDS})
    with pdfplumber.open(BytesIO(raw)) as pdf:
        pages = len(pdf.pages)
        if not 0 < pages <= MAX_PAGES:
            raise ValueError("PDF page bound")
        for page in pdf.pages:
            # Work with just the top/bottom margins, do not extract table rows.
            x0, y0, x1, y1 = page.bbox
            height = y1 - y0
            if height <= 0 or x1 <= x0:
                raise ValueError("PDF page geometry")
            upper = page.crop((x0, y0, x1, y0 + height * .16))
            lower = page.crop((x0, y1 - height * .12, x1, y1))
            for field, value in printed_flags(
                upper.extract_text() or "", lower.extract_text() or "", population
            ).items():
                counts[field] += int(value)
            page.close()
    return {"pdf_pages": pages, **counts}


def audit(store, pins=PINS, printed_pdf=_printed_pdf):
    results = []
    for population, (landing_url, landing_sha, landing_bytes), (pdf_url, pdf_sha, pdf_bytes) in pins:
        row = {
            "population": population, "landing_sha256": landing_sha, "landing_bytes": landing_bytes,
            "attachment_sha256": pdf_sha, "attachment_bytes": pdf_bytes,
            "landing_readback_verified": False, "attachment_readback_verified": False,
        }
        try:
            html = _read(store, landing_sha, landing_bytes, MAX_HTML)
            row["landing_readback_verified"] = True
            pins_for_landing = [(population, pdf_url, pdf_sha, pdf_bytes, CANDIDATE_DATE)]
            row.update(review_html(html, landing_url, pins_for_landing)[0])
        except Exception as exc:
            row["landing_error_type"] = type(exc).__name__
        try:
            pdf = _read(store, pdf_sha, pdf_bytes, MAX_ATTACHMENT)
            row["attachment_readback_verified"] = True
            row["printed_evidence"] = printed_pdf(pdf, population)
        except Exception as exc:
            row["attachment_error_type"] = type(exc).__name__
        row["matching_landing_role_verified"] = (
            row["landing_readback_verified"] and row["attachment_readback_verified"]
            and row.get("matched_exact_attachment_anchors") == 1
            and row.get("population_label_matches") == 1
            and row.get("conflicting_population_labels") == 0
        )
        results.append(row)
    return {
        "scope": SCOPE,
        "robot_revision": ROBOT_REVISION,
        "candidate_date_not_approved": CANDIDATE_DATE,
        "review_only": True, "edition_reference_date_approved": False,
        "privacy_approved": False, "publication_approved": False, "results": results,
    }



def _footer_point(words, bbox, date_pattern):
    x0, y0, x1, y1 = map(float, bbox)
    width, height = x1 - x0, y1 - y0
    if width <= 0 or height <= 0:
        raise ValueError("PDF page geometry")
    tokens = [
        ((float(w["x0"]) - x0) / width, (float(w["top"]) - y0) / height, w["text"])
        for w in words if float(w["top"]) >= y1 - .12 * height
    ]
    dates = [(x, y) for x, y, token in tokens if date_pattern.fullmatch(token)]
    if len(dates) != 1:
        return None, False
    x, y = dates[0]
    nearby_clock = any(
        abs(dx - x) <= .15 and abs(dy - y) <= .025 and CLOCK_TOKEN.fullmatch(token)
        for dx, dy, token in tokens
    )
    return (x, y), nearby_clock


def _footer_census(raw, role, date_pattern):
    # Raw words and derived row keys never leave this function.
    points = []
    rows = excluded = clock_pages = single_date_pages = rows_missing = 0
    with pdfplumber.open(BytesIO(raw)) as pdf:
        pages = len(pdf.pages)
        if not 0 < pages <= MAX_PAGES:
            raise ValueError("PDF page bound")
        for page in pdf.pages:
            words = page.extract_words(x_tolerance=1, y_tolerance=2,
                                       keep_blank_chars=False, use_text_flow=False)
            point, clock = _footer_point(words, page.bbox, date_pattern)
            if point is not None:
                points.append(point)
                single_date_pages += 1
            clock_pages += int(clock)
            starts, pseudo = _row_starts(words, listed=(role == "listed"))
            rows += len(starts)
            excluded += sum(pseudo.values())
            rows_missing += int(not starts)
            page.close()
    return ({
        "pages": pages, "single_footer_date_pages": single_date_pages,
        "nearby_clock_pages": clock_pages, "row_signature_starts": rows,
        "reviewed_header_shape_matches": excluded, "no_row_signature_pages": rows_missing,
    }, points)


def _same_footer_slot(baseline, candidate, baseline_pages, candidate_pages):
    if not baseline or not candidate or len(baseline) != baseline_pages or len(candidate) != candidate_pages:
        return False
    # Compare every point, not just averages: moved or duplicated dates fail.
    xs, ys = zip(*(baseline + candidate), strict=True)
    return max(xs) - min(xs) <= .015 and max(ys) - min(ys) <= .01


def audit_footer(store, pins=PINS, baselines=BASELINE_PDFS, census=_footer_census):
    out = []
    for role, _, (_, sha, size) in pins:
        old_sha, old_size, pages, rows = baselines[role]
        item = {"population": role, "baseline_sha256": old_sha, "candidate_sha256": sha,
                "same_footer_slot": False, "baseline_geometry_reproduced": False}
        coordinates = {}
        for label, digest, byte_count, date_pattern in (
            ("september", old_sha, old_size, FOOTER_DATES[0]),
            ("december", sha, size, FOOTER_DATES[1]),
        ):
            try:
                raw = _read(store, digest, byte_count, MAX_ATTACHMENT)
                item[f"{label}_readback_verified"] = True
                item[label], coordinates[label] = census(raw, role, date_pattern)
            except Exception as exc:
                item[f"{label}_error_type"] = type(exc).__name__
        if "september" in item and "december" in item:
            old, new = item["september"], item["december"]
            item["baseline_geometry_reproduced"] = (
                old["pages"] == pages and old["row_signature_starts"] == rows
                and old["no_row_signature_pages"] == 0
            )
            item["same_footer_slot"] = (
                old["pages"] == pages and _same_footer_slot(
                    coordinates["september"], coordinates["december"], pages, new["pages"])
            )
            item["both_have_sibling_footer_clock_on_all_pages"] = all(
                report["pages"] == report["nearby_clock_pages"] for report in (old, new)
            )
        out.append(item)
    return {
        "scope": FOOTER_SCOPE, "review_only": True, "edition_reference_date_approved": False,
        "logical_population_census_approved": False, "privacy_approved": False,
        "publication_approved": False, "results": out,
    }


def main():
    args = sys.argv[1:]
    if args not in ([], ["--compare-september"]):
        return 2
    compare = bool(args)
    scope = FOOTER_SCOPE if compare else SCOPE
    try:
        config = StoreConfig.from_env()
        store = EvidenceStore(client_for(config), config)
        report = audit_footer(store) if compare else audit(store)
    except Exception as exc:
        print(json.dumps({"scope": scope, "review_only": True,
                          "error_type": type(exc).__name__}, sort_keys=True))
        return 1
    print(json.dumps(report, sort_keys=True))
    if compare:
        return int(any(not row.get("baseline_geometry_reproduced") or not row.get("same_footer_slot")
                       or not row.get("both_have_sibling_footer_clock_on_all_pages")
                       for row in report["results"]))
    return int(any("printed_evidence" not in row or "landing_error_type" in row
                   for row in report["results"]))


if __name__ == "__main__":
    raise SystemExit(main())
