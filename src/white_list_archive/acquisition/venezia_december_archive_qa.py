"""Archived Venezia edition and pagination evidence, without row extraction."""
from collections import Counter
from datetime import date
from io import BytesIO
import json
import re

import pdfplumber

from white_list_archive.acquisition.dec03_landing_review import MAX_HTML, _read, review_html
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

SCOPE = "venezia_two_archived_pairs_role_edition_review"
ROBOT_REVISION = "f060de76b79d97c80f936dc14d4270c891e162b9"
HOST = "https://prefettura.interno.gov.it"
SOURCE = HOST + "/sites/default/files/101/"
LANDINGS = {
    "listed": (HOST + "/it/prefetture/venezia/white-list-elenco-imprese-iscritte",
               "0d22de21101114a0f913850d94fa5ad95a49131c069db4501f5a834ad439fafd", 86938),
    "applicant": (HOST + "/it/prefetture/venezia/white-list-elenco-richiedenti",
                  "7d5dd16f6be5147c57989bb30266e61dbd1b0deb3aff3a741fc169adc976fc6e", 86929),
}
PAIRS = {
    "november": (
        ("listed", SOURCE + "2026-11/whitelist-28-11-2026.pdf",
         "0b0d9ad7c1620aae90e4a94ba291a2440b4a7239a5116dd518e600da3a2baf81", 170631, "2026-11-28"),
        ("applicant", SOURCE + "2026-11/requestlist-28-11-2026.pdf",
         "2db393e05141a71d808e6258f45313b3ddbeb1f73f12f549dced8908d69a5ad5", 61147, "2026-11-28"),
    ),
    "december": (
        ("listed", SOURCE + "2026-12/whitelist_0.pdf",
         "75d9d6b9ae9be4a73384c5850fa0791bcafcdb5c7b99c2e7016ed2fe242db7df", 1505969, "2026-12-04"),
        ("applicant", SOURCE + "2026-12/requestlist_1.pdf",
         "56b607cfc4c6ac054655e1fa9bb281ecf4fd20ec03c713d9a7895ce50b396f34", 453969, "2026-12-04"),
    ),
}
MAX_PDF = 2_000_000
MAX_PAGES = 250
MONTHS = tuple("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split())
DATE_LABEL = re.compile(
    r"\b(?:aggiornat[oaie]\s+(?:a|al|alla data del)|aggiornamento\s+(?:al|del)|edizione\s+(?:al|del))\s+"
    r"(?:(?:lunedì|martedì|mercoledì|giovedì|venerdì|sabato|domenica)\s+)?")
CALENDAR = re.compile(r"(\d{1,2})(?:\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*|\s+(" + "|".join(MONTHS)
                      + r")\s+)(20\d{2})(?!\d)")
PAGE_NUMBER = re.compile(r"\b(?:pag\.?|pagina)\s*(\d{1,3})\s*(?:di|/)\s*(\d{1,3})\b")
TITLES = {
    "listed": re.compile(r"\belenco\b.{0,100}\b(?:imprese|ditte)\s+iscritt[ei]\b"),
    "applicant": re.compile(r"\belenco\b.{0,100}\b(?:richiedenti|richieste\s+(?:di\s+)?iscrizione)\b"),
}


def _margin_dates(text):
    seen = set()
    invalid = 0
    for line in text.casefold().splitlines():
        for label in DATE_LABEL.finditer(line):
            m = CALENDAR.match(line, label.end())
            if not m:
                invalid += 1
                continue
            try:
                month = int(m[2]) if m[2] else MONTHS.index(m[3]) + 1
                parsed = date(int(m[4]), month, int(m[1]))
                if not date(2026, 1, 1) <= parsed <= date(2026, 12, 5):
                    raise ValueError("outside evidence bound")
                seen.add(parsed.isoformat())
            except ValueError:
                invalid += 1
    return seen, invalid


def profile_margins(pages, role):
    if not 1 <= len(pages) <= MAX_PAGES:
        raise ValueError("PDF page count outside bound")
    other = "listed" if role == "applicant" else "applicant"
    dates, counts = Counter(), Counter()
    numbered = {}
    for i, page in enumerate(pages, start=1):
        if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("PDF geometry outside bound")
        h = page.crop((0, 0, page.width, page.height * .20)).extract_text() or ""
        f = page.crop((0, page.height * .86, page.width, page.height)).extract_text() or ""
        if max(len(h), len(f)) > 15000:
            raise ValueError("Margin text size outside bound")
        title = " ".join(h.casefold().split())
        counts["title_pages"] += bool(TITLES[role].search(title))
        counts["opposite_title_pages"] += bool(TITLES[other].search(title))
        counts["authority_pages"] += bool(re.search(r"\bprefettura\b.{0,100}\bvenezia\b", title))
        printed, invalid = _margin_dates(h + "\n" + f)
        dates.update(printed)
        counts["invalid_date_labels"] += invalid
        counts["labelled_date_pages"] += bool(printed)
        counts["conflicting_date_pages"] += len(printed) > 1
        found = set(PAGE_NUMBER.findall(f.casefold()))
        if len(found) == 1:
            numbered[i] = tuple(map(int, next(iter(found))))
        elif found:
            counts["conflicting_page_labels"] += 1
        page.close()
    unanimous = (len(dates) == 1 and counts["labelled_date_pages"] == len(pages)
                 and not counts["invalid_date_labels"] and not counts["conflicting_date_pages"]
                 and not counts["opposite_title_pages"])
    return {"pages": len(pages), "margin_counts": dict(sorted(counts.items())),
            "labelled_dates": dict(sorted(dates.items())), "fully_labelled_date": next(iter(dates)) if unanimous else None,
            "printed_pagination_matches_file": not counts["conflicting_page_labels"] and
            len(numbered) == len(pages) and all(ordinal == physical and total == len(pages)
                                               for physical, (ordinal, total) in numbered.items())}


def _margins(raw, role):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Invalid archive PDF signature")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return profile_margins(pdf.pages, role)


def audit(store, *, pairs=PAIRS, landings=LANDINGS, scanner=_margins):
    receipt = {"scope": SCOPE, "robot_revision": ROBOT_REVISION, "review_only": True, "pairs": {},
               "logical_completeness_approved": False, "source_edition_approved": False,
               "privacy_approved": False, "public_promotions": 0, "postgresql_writes": 0}
    landing_html = {}
    for role, (_, digest, size) in landings.items():
        try:
            landing_html[role] = _read(store, digest, size, MAX_HTML)
        except Exception:
            pass
    for key, originals in pairs.items():
        rows = []
        for source in originals:
            role, _, digest, size, _ = source
            row = {"role": role, "original_sha256": digest, "source_bytes_verified": False,
                   "role_landing_verified": role in landing_html}
            rows.append(row)
            try:
                raw = _read(store, digest, size, MAX_PDF)
                row["source_bytes_verified"] = True
                if role in landing_html:
                    row["exact_role_page_anchor"] = review_html(landing_html[role], landings[role][0], (source,))[0]
                row["printed_margins"] = scanner(raw, role)
            except Exception as exc:
                row["error_type"] = type(exc).__name__
        receipt["pairs"][key] = rows
    return receipt


def main():
    try:
        cfg = StoreConfig.from_env()
        out = audit(EvidenceStore(client_for(cfg), cfg))
    except Exception as exc:
        out = {"scope": SCOPE, "review_only": True, "public_promotions": 0, "postgresql_writes": 0,
               "source_edition_approved": False, "error_type": type(exc).__name__}
    print(json.dumps(out, sort_keys=True))
    return int(not bool(out.get("pairs")))


if __name__ == "__main__":
    raise SystemExit(main())
