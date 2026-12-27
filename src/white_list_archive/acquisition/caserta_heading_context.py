"""Disambiguate the prior bounded Caserta applicant heading cue."""
from collections import Counter
from io import BytesIO
import json
import re

import pdfplumber

from .caserta_current_preflight import MAX_CASERTA_PDF, PINS, REVISION, _DATE_SHAPE, _collapse
from .dec03_landing_review import _date_label, _read

APPLICANT = PINS[1]
_EXPECTED = re.compile(r"(?<!\d)0?7\s*(?:[./-]\s*12\s*[./-]\s*2026|\s+dicembre\s+2026)(?!\d)")
_CUE = re.compile(r"\b(?:aggiornat[oaie]|aggiornamento|situazione|edizione|alla data del)\b")


def heading_context(raw_text):
    heading = _collapse(raw_text)
    if len(heading) > 2500:
        raise ValueError("Oversized heading")
    dates = _DATE_SHAPE.findall(heading)
    if not dates:
        return None
    match = sum(bool(_EXPECTED.fullmatch(value)) for value in dates)
    return {
        "candidate_date_occurrences": match,
        "other_date_occurrences": len(dates) - match,
        "candidate_date_labelled_as_edition": bool(match == 1 and len(dates) == 1 and _date_label(heading, APPLICANT[4])),
        "mentions_edition_context": bool(_CUE.search(heading)),
        "mentions_authority": bool(re.search(r"\bprefettura\b.{0,100}\bcaserta\b", heading)),
        "mentions_applicant_role": bool(re.search(r"\b(?:richiedent[ie]|domande\s+di\s+iscrizione)\b", heading)),
    }


def scan(raw):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Expected PDF")
    contexts = []
    counts = Counter()
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if len(pdf.pages) != 67:
            raise ValueError("Unexpected reviewed page count")
        for page in pdf.pages:
            if not (0 < page.width <= 5000 and 0 < page.height <= 5000):
                raise ValueError("Unexpected page geometry")
            tables = page.find_tables()
            if len(tables) != 1 or not 0 < tables[0].bbox[1] <= page.height:
                raise ValueError("Missing prior bounded geometry")
            max_top = min(220, tables[0].bbox[1])
            counts["bounded_pages"] += 1
            hint = heading_context(page.crop((0, 0, page.width, max_top)).extract_text())
            if hint is not None:
                contexts.append(hint)
                if len(contexts) > 1:
                    raise ValueError("Prior one-cue model changed")
    if len(contexts) != 1:
        raise ValueError("Could not reconcile prior one-cue observation")
    return {"bounded_pages": counts["bounded_pages"], "date_context": contexts[0]}


def audit(store, *, scanner=scan):
    _, _, digest, size, _ = APPLICANT
    report = {
        "scope": "caserta_exact_applicant_header_context_source_only",
        "robot_revision": REVISION, "attachment_sha256": digest,
        "attachment_readback_verified": False, "source_edition_approved": False,
        "privacy_approved": False, "population_complete": False, "public_promotions": 0,
        "public_release_eligible": False, "postgresql_writes": 0,
    }
    try:
        raw = _read(store, digest, size, MAX_CASERTA_PDF)
        report["attachment_readback_verified"] = True
        report.update(scanner(raw))
    except Exception as exc:
        report["error_type"] = type(exc).__name__
    return report


def main():
    from white_list_archive.storage.evidence import EvidenceStore, StoreConfig, client_for

    cfg = StoreConfig.from_env()
    report = audit(EvidenceStore(client_for(cfg), cfg))
    print(json.dumps(report, sort_keys=True))
    return int("date_context" not in report)


if __name__ == "__main__":
    raise SystemExit(main())
