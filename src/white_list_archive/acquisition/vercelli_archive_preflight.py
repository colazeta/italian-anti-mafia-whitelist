"""Read one immutable Vercelli PDF and emit physical-source evidence only."""
from io import BytesIO
import json
import re

import pdfplumber

from white_list_archive.acquisition.dec03_landing_review import _read
from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

SCOPE = "vercelli_2026_11_27_pinned_source_only"
ROBOT_REVISION = "f060de76b79d97c80f936dc14d4270c891e162b9"
PIN = ("c27ada21c2173e915c3bcd0a926aecbce306d2797ba968c1cc96152c4f3acf36", 446225)
# Require explicit population words near the beginning of a document heading;
# a statute mentioning the register is not an applicant population.
HEADING = {
    "listed": re.compile(r"^(?:elenco\s+(?:delle\s+|dei\s+)?|white\s*list\s*[-:–]?\s*)?(?:imprese|ditte|operatori\s+economici)\s+(?:gi[àa]\s+)?iscritt[ei]\b", re.I),
    "applicant": re.compile(r"^(?:elenco\s+(?:delle\s+|dei\s+)?|white\s*list\s*[-:–]?\s*)?(?:(?:imprese|ditte|operatori\s+economici)\s+(?:richiedenti\b|che\s+hanno\s+(?:richiesto|presentato)\b)|(?:richiedenti|richieste\s+di\s+iscrizione)\b)", re.I),
}
FIELD = {
    "listed": re.compile(r"^(?:data\s+(?:(?:di|della)\s+)?iscrizione|data\s+(?:di\s+)?scadenza|scadenza\s+iscrizione)(?:\b|$)", re.I),
    "applicant": re.compile(r"^data\s+(?:(?:di|della)\s+)?(?:presentazione|richiesta|istanza|domanda)(?:\b|$)", re.I),
}
DATE = re.compile(
    r"^(?:aggiornat[oaie]\s+al|aggiornamento\s*(?:al|del|:)|"
    r"(?:elenco|white\s*list)\s+(?:al|del)|edizione\s*(?:del|:))\s*"
    r"(?:27\s*[/.-]\s*11\s*[/.-]\s*2026|27\s+novembre\s+2026)(?!\d)", re.I
)


def normalized(text):
    return " ".join((text or "").split())


def profile_pages(pages):
    if not 1 <= len(pages) <= 120:
        raise ValueError("Page count outside bounds")
    counts = dict.fromkeys(("pages_with_text", "pages_with_ruled_tables", "physical_nonblank_rows",
        "pages_with_explicit_date", "pages_with_both_heading_signals", "tables_with_both_field_signals"), 0)
    headings = dict.fromkeys(HEADING, 0)
    fields = dict.fromkeys(FIELD, 0)
    total_rows = 0
    for page in pages:
        if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
            raise ValueError("Page geometry outside bounds")
        try:
            margin = page.crop((0, 0, page.width, page.height * .25)).extract_text() or ""
            if len(margin) > 16000:
                raise ValueError("Margin text outside bounds")
            lines = [normalized(line) for line in margin.splitlines()]
            counts["pages_with_text"] += any(lines)
            # Some redacted/rotated PDFs give useful table fields without
            # matching these specific headings. Keep the two signals separate.
            fragments = lines + [" ".join(lines[i:i + 2]) for i in range(len(lines) - 1)]
            present = {role for role, p in HEADING.items() if any(p.search(x) for x in fragments)}
            for role in present:
                headings[role] += 1
            counts["pages_with_both_heading_signals"] += len(present) == 2
            counts["pages_with_explicit_date"] += any(DATE.search(x) for x in fragments)
            tables = page.extract_tables()
            if len(tables) > 40:
                raise ValueError("Tables outside bounds")
            counts["pages_with_ruled_tables"] += bool(tables)
            for table in tables:
                total_rows += len(table)
                if total_rows > 6000:
                    raise ValueError("Rows outside bounds")
                header_signals = set()
                leading_nonblank = 0
                for row in table:
                    if len(row) > 40:
                        raise ValueError("Columns outside bounds")
                    if not any(normalized(cell) for cell in row):
                        continue
                    counts["physical_nonblank_rows"] += 1
                    leading_nonblank += 1
                    if leading_nonblank <= 4:
                        header_signals.update(role for role, pattern in FIELD.items()
                                              if any(pattern.search(normalized(cell)) for cell in row))
                for role in header_signals:
                    fields[role] += 1
                counts["tables_with_both_field_signals"] += len(header_signals) == 2
        finally:
            page.close()
    return {"pages": len(pages), **counts, "heading_signal_pages": headings,
            "field_signal_tables": fields}


def pdf_profile(raw):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Wrong document type")
    with pdfplumber.open(BytesIO(raw)) as pdf:
        return profile_pages(pdf.pages)


def audit(store, *, scanner=pdf_profile):
    receipt = {"scope": SCOPE, "robot_revision": ROBOT_REVISION, "pdf_sha_verified": False,
               "population_approval": False, "official_edition_date_approved": False,
               "publication_eligible": False, "source_writes": 0, "rows_released": 0}
    try:
        raw = _read(store, *PIN, 500000)
        receipt["pdf_sha_verified"] = True
        receipt["pdf_profile"] = scanner(raw)
    except Exception:
        receipt["profile_unverified"] = True
    return receipt


def main():
    try:
        config = StoreConfig.from_env()
        report = audit(EvidenceStore(client_for(config), config))
    except Exception:
        report = {"scope": SCOPE, "protected_readback_unavailable": True, "publication_eligible": False}
    print(json.dumps(report, sort_keys=True))
    return 0 if "pdf_profile" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
